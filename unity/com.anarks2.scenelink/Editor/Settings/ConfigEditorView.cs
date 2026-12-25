using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.UIElements;

namespace SceneLink.Editor
{
    /// <summary>
    /// Edits the shared config and saves it back to its JSON file. The controls are built from the config's
    /// JSON Schema (<see cref="ConfigSchema"/>), and the edits are held by a <see cref="ConfigEditSession"/>.
    /// </summary>
    /// <remarks>
    /// Optional properties that the file leaves out show their default, and stay out of the file until edited.
    /// Every edit is validated; errors show beside their control and in a list, and block saving.
    /// </remarks>
    sealed class ConfigEditorView : VisualElement
    {
        const string RootFoldoutPath = "";

        readonly ConfigStatusView status;
        readonly Foldout foldout = new Foldout { text = "Edit Shared Config", value = false, name = "config-editor" };
        readonly VisualElement notices = new VisualElement { name = "config-notices" };
        readonly VisualElement fields = new VisualElement { name = "config-fields" };
        readonly Dictionary<string, Label> errorLabels = new Dictionary<string, Label>();
        readonly Button saveButton;
        readonly Button revertButton;
        readonly Button reimportButton;

        ConfigEditSession session;
        bool attached;
        bool editingValue;

        public ConfigEditorView(ConfigStatusView status)
        {
            this.status = status;
            style.marginBottom = 8;

            var toolbar = new VisualElement { style = { flexDirection = FlexDirection.Row, flexWrap = Wrap.Wrap } };
            saveButton = new Button(Save) { text = "Save Config", name = "config-save" };
            revertButton = new Button(Revert) { text = "Revert", name = "config-revert", tooltip = "Drops the unsaved edits and reads the file again." };
            reimportButton = new Button(SceneLinkReimport.RunWithDialog)
            {
                text = "Reimport Affected Assets",
                name = "config-reimport",
                tooltip = "Imports every model in the Model Scope of the project's settings asset again.",
            };
            toolbar.Add(saveButton);
            toolbar.Add(revertButton);
            toolbar.Add(reimportButton);

            Add(foldout);
            foldout.Add(fields);
            Add(notices);
            Add(toolbar);

            OnToggled(foldout, open =>
            {
                SetExpanded(RootFoldoutPath, open);
                Rebuild();
            });
            RegisterCallback<AttachToPanelEvent>(_ => Attach());
            RegisterCallback<DetachFromPanelEvent>(_ => Detach());
        }

        /// <summary>Edits the config at <paramref name="configPath"/>; null shows nothing.</summary>
        public void Show(string configPath)
        {
            var next = string.IsNullOrEmpty(configPath) ? null : ConfigEditSession.For(configPath);
            if (!ReferenceEquals(next, session))
            {
                if (attached && session != null)
                    session.Changed -= OnSessionChanged;
                session = next;
                if (attached && session != null)
                    session.Changed += OnSessionChanged;
            }
            style.display = session == null ? DisplayStyle.None : DisplayStyle.Flex;
            if (session == null)
                return;
            session.RefreshFromDisk();
            foldout.SetValueWithoutNotify(session.Expanded.Contains(RootFoldoutPath));
            Rebuild();
        }

        void Attach()
        {
            if (attached)
                return;
            attached = true;
            EditorApplication.focusChanged += OnEditorFocusChanged;
            status.Refreshed += OnStatusRefreshed;
            if (session == null)
                return;
            session.Changed += OnSessionChanged;
            Rebuild();
        }

        void Detach()
        {
            if (!attached)
                return;
            attached = false;
            EditorApplication.focusChanged -= OnEditorFocusChanged;
            status.Refreshed -= OnStatusRefreshed;
            if (session != null)
                session.Changed -= OnSessionChanged;
        }

        void OnEditorFocusChanged(bool hasFocus)
        {
            if (hasFocus)
                status.Refresh();
        }

        void OnStatusRefreshed()
        {
            if (session == null)
                return;
            session.RefreshFromDisk();
            ShowState();
        }

        void OnSessionChanged(bool structural)
        {
            // A value typed in this view is already on screen; rebuilding would take the focus from its field.
            if (structural || !editingValue)
                Rebuild();
            else
                ShowState();
        }

        // ------------------------------------------------------------------
        // Saving
        // ------------------------------------------------------------------

        void Save()
        {
            const string title = "Save SceneLink config";
            try
            {
                var result = session.Save();
                if (result == ConfigSaveResult.ChangedOnDisk)
                {
                    if (!EditorUtility.DisplayDialog(
                            title,
                            $"'{session.FilePath}' has changed since you started editing, e.g. in Blender or by a git checkout. " +
                            "Overwrite it with your edits?",
                            "Overwrite", "Cancel"))
                        return;
                    result = session.Save(overwrite: true);
                }
                if (result != ConfigSaveResult.Saved)
                    return;
            }
            catch (Exception exception) when (exception is IOException || exception is UnauthorizedAccessException)
            {
                EditorUtility.DisplayDialog(title, "The config could not be saved. Your edits are kept.\n\n" + exception.Message, "OK");
                return;
            }
            status.Refresh();
            // Reimports the models that depend on the config, as a change made outside Unity does on focus.
            SceneLinkConfigDependency.Refresh();
        }

        void Revert()
        {
            session.Revert();
            status.Refresh();
        }

        /// <summary>Updates everything an edit can change without rebuilding the fields.</summary>
        void ShowState()
        {
            bool valid = session.Document != null && session.Errors.Count == 0;
            foldout.text = session.IsDirty ? "Edit Shared Config (unsaved changes)" : "Edit Shared Config";
            saveButton.SetEnabled(session.IsDirty && valid);
            revertButton.SetEnabled(session.IsDirty);
            reimportButton.SetEnabled(!session.IsDirty);

            notices.Clear();
            if (session.IsDirty && session.IsChangedOnDisk())
            {
                notices.Add(new HelpBox(
                    "The file has changed since you started editing. Revert drops your edits and reads it; saving asks before overwriting it.",
                    HelpBoxMessageType.Warning));
            }
            // Without edits, the status view above already lists the file's errors.
            if (session.IsDirty && !valid)
            {
                string count = session.Errors.Count == 1 ? "1 error" : session.Errors.Count + " errors";
                notices.Add(new HelpBox($"The edited config has {count}, so it can't be saved yet.", HelpBoxMessageType.Error));
                foreach (var error in session.Errors)
                    notices.Add(ErrorLabel(error.ToString()));
            }

            var messages = session.Errors.ToLookup(error => error.Path, error => error.Message);
            foreach (var label in errorLabels)
            {
                label.Value.text = string.Join("\n", messages[label.Key]);
                label.Value.style.display = messages.Contains(label.Key) ? DisplayStyle.Flex : DisplayStyle.None;
            }
        }

        // ------------------------------------------------------------------
        // Fields
        // ------------------------------------------------------------------

        void Rebuild()
        {
            if (session == null)
                return;
            fields.Clear();
            errorLabels.Clear();
            if (foldout.value)
            {
                if (session.Document == null)
                    fields.Add(new HelpBox("The file can't be edited here until it is readable as a JSON object. Fix it in a text editor.", HelpBoxMessageType.Info));
                else
                    AddProperties(fields, session.Document, ConfigSchema.Root, JsonPath.Root);
            }
            ShowState();
        }

        void AddProperties(VisualElement parent, JObject owner, ConfigSchema schema, string path)
        {
            foreach (string name in schema.PropertyNames)
            {
                var property = schema.Properties[name];
                string propertyPath = JsonPath.Child(path, name);
                var value = owner[name];
                if (value != null && !property.Accepts(value))
                    AddUnusable(parent, owner, name, propertyPath, "has the wrong type");
                else
                    AddProperty(parent, owner, schema, name, property, propertyPath);
            }
            foreach (var unknown in owner.Properties().Where(p => !schema.Properties.ContainsKey(p.Name)).ToList())
                AddUnusable(parent, owner, unknown.Name, JsonPath.Child(path, unknown.Name), "is not part of the format");
        }

        void AddProperty(VisualElement parent, JObject owner, ConfigSchema ownerSchema, string name, ConfigSchema schema, string path)
        {
            var value = owner[name];
            bool required = ownerSchema.IsRequired(name);
            string label = ObjectNames.NicifyVariableName(name.TrimStart('$'));
            var row = Row(parent);

            if (schema.IsScalar)
            {
                row.Add(Scalar(label, value, schema, required, path, edited => session.Set(owner, ownerSchema, name, edited)));
            }
            else if (value == null)
            {
                string fallback = schema.Default is JArray items && items.Count > 0
                    ? "default: " + string.Join(", ", items.Select(item => (string)item))
                    : "not set";
                row.Add(new Label($"{label} ({fallback})") { tooltip = schema.Description, style = { flexGrow = 1, flexShrink = 1, marginLeft = 3, marginTop = 2 } });
                row.Add(SmallButton("Add", $"Adds {name} to the config.", path + ":add", () =>
                {
                    Expand(path);
                    session.Set(owner, ownerSchema, name, schema.Kind == ConfigNodeKind.Array && schema.Default != null ? schema.Default.DeepClone() : schema.CreateValue());
                }));
            }
            else
            {
                AddFoldout(row, label, path, schema.Description, content => AddContainer(content, (JContainer)value, schema, path));
                if (!required)
                    HeaderButtons(row).Add(SmallButton("✕", $"Removes {name} from the config, so its default applies.", path + ":remove", () => session.Set(owner, ownerSchema, name, null)));
            }
            AddErrorLabel(parent, path);
        }

        void AddContainer(VisualElement parent, JContainer value, ConfigSchema schema, string path)
        {
            switch (schema.Kind)
            {
                case ConfigNodeKind.Object:
                    AddProperties(parent, (JObject)value, schema, path);
                    break;
                case ConfigNodeKind.Map:
                    AddEntries(parent, (JObject)value, schema, path);
                    break;
                case ConfigNodeKind.Array:
                    AddItems(parent, (JArray)value, schema, path);
                    break;
            }
        }

        void AddEntries(VisualElement parent, JObject map, ConfigSchema schema, string path)
        {
            foreach (var entry in map.Properties().ToList())
            {
                string key = entry.Name;
                string entryPath = JsonPath.Child(path, key);
                if (!schema.Items.Accepts(entry.Value))
                {
                    AddUnusable(parent, map, key, entryPath, "has the wrong type");
                    continue;
                }

                var row = Row(parent);
                var buttons = row;
                if (entry.Value is JContainer container)
                {
                    AddFoldout(row, key, entryPath, schema.Items.Description, content =>
                    {
                        Row(content).Add(KeyField("Key", map, key, path));
                        AddContainer(content, container, schema.Items, entryPath);
                    });
                    buttons = HeaderButtons(row);
                }
                else
                {
                    row.Add(KeyField(null, map, key, path));
                    row.Add(Scalar(null, entry.Value, schema.Items, true, entryPath, edited => session.SetEntry(map, key, edited)));
                }
                AddOrderButtons(buttons, entryPath, offset => session.MoveEntry(map, key, offset), () => session.RemoveEntry(map, key));
                AddErrorLabel(parent, entryPath);
            }
            parent.Add(SmallButton("Add Entry", "Adds an entry with a new key.", path + ":new", () =>
            {
                // Opened before the edit, because adding rebuilds the view.
                Expand(JsonPath.Child(path, schema.NewKey(map)));
                session.AddEntry(map, schema);
            }));
        }

        void AddItems(VisualElement parent, JArray array, ConfigSchema schema, string path)
        {
            for (int i = 0; i < array.Count; i++)
            {
                int index = i;
                var item = array[index];
                string itemPath = JsonPath.Child(path, index);
                var row = Row(parent);
                var buttons = row;
                if (!schema.Items.Accepts(item))
                {
                    row.Add(RawText(item.ToString(Formatting.None) + " has the wrong type"));
                }
                else if (item is JContainer container)
                {
                    AddFoldout(row, (index + 1).ToString(), itemPath, schema.Items.Description, content => AddContainer(content, container, schema.Items, itemPath));
                    buttons = HeaderButtons(row);
                }
                else
                {
                    row.Add(Scalar(null, item, schema.Items, true, itemPath, edited => session.SetItem(array, index, edited)));
                }
                if (schema.FixedLength != array.Count)
                    AddOrderButtons(buttons, itemPath, offset => session.MoveItem(array, index, offset), () => session.RemoveItem(array, index));
                AddErrorLabel(parent, itemPath);
            }
            if (schema.FixedLength == array.Count)
                return;
            parent.Add(SmallButton("Add Item", "Adds an item to the end of the list.", path + ":new", () =>
            {
                Expand(JsonPath.Child(path, array.Count));
                session.AddItem(array, schema);
            }));
        }

        /// <summary>A value the format doesn't allow here: shown as JSON, with a way to remove it.</summary>
        void AddUnusable(VisualElement parent, JObject owner, string key, string path, string problem)
        {
            var row = Row(parent);
            row.Add(RawText($"{key} {problem}: {owner[key].ToString(Formatting.None)}"));
            row.Add(SmallButton("✕", $"Removes {key} from the config.", path + ":remove", () => session.RemoveEntry(owner, key)));
            AddErrorLabel(parent, path);
        }

        /// <summary>A control for one value. Emptying or resetting an optional one passes null to <paramref name="apply"/>.</summary>
        VisualElement Scalar(string label, JToken value, ConfigSchema schema, bool required, string path, Action<JToken> apply)
        {
            void Apply(JToken edited)
            {
                editingValue = true;
                try
                {
                    apply(edited);
                }
                finally
                {
                    editingValue = false;
                }
            }

            VisualElement control;
            switch (schema.Kind)
            {
                case ConfigNodeKind.Boolean:
                    var toggle = new Toggle(label) { value = (bool?)(value ?? schema.Default) ?? false };
                    toggle.RegisterValueChangedCallback(change => Apply(change.newValue));
                    control = toggle;
                    break;

                case ConfigNodeKind.Enum:
                    string unset = required ? null : $"Default ({(string)schema.Default})";
                    var choices = schema.EnumValues.ToList();
                    if (unset != null)
                        choices.Insert(0, unset);
                    // A value outside the list is shown as it is, with its error beside it.
                    var dropdown = new DropdownField(label) { choices = choices, value = (string)value ?? unset ?? string.Empty };
                    dropdown.RegisterValueChangedCallback(change => Apply(change.newValue == unset ? null : new JValue(change.newValue)));
                    control = dropdown;
                    break;

                case ConfigNodeKind.Number:
                    var number = new TextField(label) { value = NumberText(value) };
                    number.textEdition.placeholder = schema.Default != null ? NumberText(schema.Default) : required ? "required" : string.Empty;
                    number.RegisterValueChangedCallback(change =>
                        Apply(change.newValue.Length == 0 && !required ? null : ParseNumber(change.newValue)));
                    control = number;
                    break;

                default:
                    var text = new TextField(label) { value = (string)value ?? string.Empty };
                    text.textEdition.placeholder = (string)schema.Default ?? (required ? "required" : string.Empty);
                    text.RegisterValueChangedCallback(change =>
                        Apply(change.newValue.Length == 0 && !required ? null : new JValue(change.newValue)));
                    control = text;
                    break;
            }
            control.tooltip = schema.Description;
            return Fill(control, path);
        }

        static string NumberText(JToken value) => value == null ? string.Empty : value.ToString(Formatting.None);

        /// <summary>The number typed, whole ones without a decimal point; anything else stays text, which validation reports.</summary>
        static JValue ParseNumber(string text)
        {
            if (long.TryParse(text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long whole))
                return new JValue(whole);
            if (double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double number) && !double.IsNaN(number) && !double.IsInfinity(number))
                return new JValue(number);
            return new JValue(text);
        }

        VisualElement KeyField(string label, JObject map, string key, string mapPath)
        {
            string path = JsonPath.Child(mapPath, key);
            // Delayed, because each rename rebuilds the fields.
            var field = new TextField(label) { value = key, isDelayed = true, tooltip = "The key, as other parts of the config refer to it." };
            field.RegisterValueChangedCallback(change =>
            {
                string newKey = change.newValue.Trim();
                // Set before renaming, which rebuilds the view. A refused rename opens nothing.
                if (newKey.Length > 0 && !map.ContainsKey(newKey))
                    KeepExpanded(path, JsonPath.Child(mapPath, newKey));
                if (!session.RenameEntry(map, key, newKey))
                    field.SetValueWithoutNotify(key);
            });
            return Fill(field, path + ":key");
        }

        /// <summary>Open foldouts of a renamed entry stay open under its new path.</summary>
        void KeepExpanded(string path, string newPath)
        {
            foreach (string opened in session.Expanded.ToList())
            {
                if (opened == path || opened.StartsWith(path + ".", StringComparison.Ordinal) || opened.StartsWith(path + "[", StringComparison.Ordinal))
                    session.Expanded.Add(newPath + opened.Substring(path.Length));
            }
        }

        void AddFoldout(VisualElement row, string label, string path, string description, Action<VisualElement> build)
        {
            var section = new Foldout { text = label, value = session.Expanded.Contains(path), name = path, style = { flexGrow = 1, flexShrink = 1, flexBasis = 0 } };
            section.Q<Toggle>().tooltip = description;
            bool built = section.value;
            if (built)
                build(section);
            OnToggled(section, open =>
            {
                SetExpanded(path, open);
                if (!open || built)
                    return;
                // Built on first opening: a project's config can hold hundreds of fields.
                built = true;
                build(section);
                ShowState();
            });
            row.Add(section);
        }

        static void AddOrderButtons(VisualElement row, string path, Action<int> move, Action remove)
        {
            row.Add(SmallButton("▲", "Moves it up. The file keeps this order.", path + ":up", () => move(-1)));
            row.Add(SmallButton("▼", "Moves it down. The file keeps this order.", path + ":down", () => move(1)));
            row.Add(SmallButton("✕", "Removes it.", path + ":remove", remove));
        }

        void AddErrorLabel(VisualElement parent, string path)
        {
            var label = ErrorLabel(string.Empty);
            label.name = path + ":error";
            label.style.display = DisplayStyle.None;
            errorLabels[path] = label;
            parent.Add(label);
        }

        void Expand(string path) => session.Expanded.Add(path);

        void SetExpanded(string path, bool open)
        {
            if (open)
                session.Expanded.Add(path);
            else
                session.Expanded.Remove(path);
        }

        /// <summary>Calls back for the foldout's own toggle only: change events of toggles inside it bubble up too.</summary>
        static void OnToggled(Foldout foldout, Action<bool> toggled)
        {
            foldout.RegisterValueChangedCallback(change =>
            {
                if (change.target == foldout)
                    toggled(change.newValue);
            });
        }

        static VisualElement Fill(VisualElement control, string name)
        {
            control.name = name;
            control.style.flexGrow = 1;
            control.style.flexShrink = 1;
            control.style.flexBasis = 0;
            return control;
        }

        static VisualElement Row(VisualElement parent)
        {
            var row = new VisualElement { style = { flexDirection = FlexDirection.Row, alignItems = Align.FlexStart } };
            parent.Add(row);
            return row;
        }

        /// <summary>A place for buttons on a foldout's header line, laid over it so its contents keep the full width.</summary>
        static VisualElement HeaderButtons(VisualElement row)
        {
            var buttons = new VisualElement { style = { flexDirection = FlexDirection.Row, position = Position.Absolute, right = 0, top = 0 } };
            row.Add(buttons);
            return buttons;
        }

        static Button SmallButton(string text, string tooltip, string name, Action clicked)
        {
            return new Button(clicked) { text = text, tooltip = tooltip, name = name, style = { flexShrink = 0, alignSelf = Align.FlexStart } };
        }

        static Label RawText(string text)
        {
            return new Label(text) { selection = { isSelectable = true }, style = { flexGrow = 1, flexShrink = 1, whiteSpace = WhiteSpace.Normal, marginLeft = 3 } };
        }

        static Label ErrorLabel(string text)
        {
            var label = new Label(text) { selection = { isSelectable = true } };
            label.style.whiteSpace = WhiteSpace.Normal;
            label.style.marginLeft = 12;
            label.style.color = EditorGUIUtility.isProSkin ? new Color(1f, 0.5f, 0.45f) : new Color(0.7f, 0.1f, 0.05f);
            return label;
        }
    }
}
