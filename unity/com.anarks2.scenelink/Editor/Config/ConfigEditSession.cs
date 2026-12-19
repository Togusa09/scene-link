using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;

namespace SceneLink.Editor
{
    enum ConfigSaveResult
    {
        Saved,

        /// <summary>Not written: the edited config has errors.</summary>
        Invalid,

        /// <summary>Not written: the file is not as it was when editing started, or is gone.</summary>
        ChangedOnDisk,
    }

    /// <summary>
    /// A working copy of one <c>scenelink.config.json</c>, edited in memory and saved back to the file.
    /// </summary>
    /// <remarks>
    /// Every view of the same file shares one session (<see cref="For"/>). Unsaved edits survive selecting
    /// something else and script reloads, but not closing the editor, which asks first. The file stays
    /// the only source: nothing here is stored in an asset, and imports read only the file.
    /// </remarks>
    sealed class ConfigEditSession
    {
        const string SessionKeyPrefix = "SceneLink.ConfigEdit:";
        const string UnsavedPathsKey = "SceneLink.ConfigEdit";

        static readonly Dictionary<string, ConfigEditSession> Sessions =
            new Dictionary<string, ConfigEditSession>(StringComparer.OrdinalIgnoreCase);

        string diskText;
        string savedJson;

        ConfigEditSession(string filePath)
        {
            FilePath = filePath;
            if (!RestoreEdits())
                Revert();
        }

        public string FilePath { get; }

        /// <summary>The edited config, or null when the file can't be read as a JSON object.</summary>
        public JObject Document { get; private set; }

        /// <summary>Why <see cref="Document"/> is null, or every problem with it as edited.</summary>
        public IReadOnlyList<ConfigError> Errors { get; private set; } = Array.Empty<ConfigError>();

        public bool IsDirty { get; private set; }

        /// <summary>JSON paths whose foldouts are open, so rebuilding a view keeps them open.</summary>
        public HashSet<string> Expanded { get; } = new HashSet<string>();

        /// <summary>Raised after each change. The argument is true when keys or items came or went, so views must rebuild.</summary>
        public event Action<bool> Changed;

        /// <summary>The session for a file, shared by every view of it.</summary>
        public static ConfigEditSession For(string filePath)
        {
            string fullPath = Path.GetFullPath(filePath);
            if (!Sessions.TryGetValue(fullPath, out var session))
                Sessions[fullPath] = session = new ConfigEditSession(fullPath);
            return session;
        }

        // ------------------------------------------------------------------
        // File
        // ------------------------------------------------------------------

        /// <summary>Whether the file differs from what this session last read or wrote.</summary>
        public bool IsChangedOnDisk() => ReadFile(out _) != diskText;

        /// <summary>Reads the file again if it changed and there are no unsaved edits to lose.</summary>
        public void RefreshFromDisk()
        {
            if (!IsDirty && IsChangedOnDisk())
                Revert();
        }

        /// <summary>Drops every edit and reads the file again.</summary>
        public void Revert()
        {
            diskText = ReadFile(out string readError);
            Document = null;
            if (diskText == null)
            {
                Errors = new[] { new ConfigError(JsonPath.Root, "cannot read file: " + readError) };
            }
            else
            {
                try
                {
                    var data = SceneLinkConfigLoader.ParseJson(diskText, FilePath);
                    Document = data as JObject;
                    Errors = SceneLinkConfigValidator.Validate(data);
                }
                catch (SceneLinkConfigException exception)
                {
                    Errors = exception.Errors;
                }
            }
            savedJson = Document == null ? null : ToJson(Document);
            IsDirty = false;
            StoreEdits();
            Changed?.Invoke(true);
        }

        /// <summary>
        /// Writes the config. An invalid config is never written, and a file that changed since it was read
        /// is replaced only with <paramref name="overwrite"/>. IO errors are thrown, and the edits kept.
        /// </summary>
        public ConfigSaveResult Save(bool overwrite = false)
        {
            if (Document == null || Errors.Count > 0)
                return ConfigSaveResult.Invalid;
            if (!overwrite && IsChangedOnDisk())
                return ConfigSaveResult.ChangedOnDisk;

            string text = ToJson(Document);
            File.WriteAllText(FilePath, text, new UTF8Encoding(false));
            diskText = text;
            savedJson = text;
            IsDirty = false;
            StoreEdits();
            SceneLinkConfigLoader.ClearCache();
            Changed?.Invoke(false);
            return ConfigSaveResult.Saved;
        }

        /// <summary>
        /// The file format both sides write: two-space indent, LF, non-ASCII text as it is, key order kept.
        /// It gives the same bytes as <c>write_config_file</c> in <c>scene_link/project_config.py</c>, so
        /// saving from Unity and from Blender in turn doesn't reformat the file.
        /// </summary>
        internal static string ToJson(JObject document)
        {
            using (var writer = new StringWriter { NewLine = "\n" })
            {
                using (var json = new JsonTextWriter(writer) { Formatting = Formatting.Indented, Indentation = 2 })
                    document.WriteTo(json);
                return writer + "\n";
            }
        }

        string ReadFile(out string error)
        {
            error = null;
            try
            {
                if (File.Exists(FilePath))
                    return File.ReadAllText(FilePath);
                error = "file not found";
            }
            catch (Exception exception) when (exception is IOException || exception is UnauthorizedAccessException)
            {
                error = exception.Message;
            }
            return null;
        }

        // ------------------------------------------------------------------
        // Edits. The owners passed in are objects or arrays inside Document.
        // ------------------------------------------------------------------

        /// <summary>Sets a property, adding it in schema order if it is new. Null removes it, so the default applies.</summary>
        public void Set(JObject owner, ConfigSchema ownerSchema, string key, JToken value)
        {
            var old = owner[key];
            if (value == null)
                owner.Remove(key);
            else if (old != null)
                owner[key] = value;
            else
                Insert(owner, ownerSchema, key, value);
            OnEdited((value ?? old) is JContainer);
        }

        public void SetEntry(JObject map, string key, JToken value)
        {
            map[key] = value;
            OnEdited(false);
        }

        public void SetItem(JArray array, int index, JToken value)
        {
            array[index] = value;
            OnEdited(false);
        }

        /// <summary>Adds a map entry with an unused key (<see cref="ConfigSchema.NewKey"/>).</summary>
        public void AddEntry(JObject map, ConfigSchema schema)
        {
            map.Add(schema.NewKey(map), schema.Items.CreateValue());
            OnEdited(true);
        }

        public void AddItem(JArray array, ConfigSchema schema)
        {
            array.Add(schema.Items.CreateValue());
            OnEdited(true);
        }

        public void RemoveEntry(JObject map, string key)
        {
            map.Remove(key);
            OnEdited(true);
        }

        public void RemoveItem(JArray array, int index)
        {
            array.RemoveAt(index);
            OnEdited(true);
        }

        /// <summary>
        /// Renames a map key in place. False, changing nothing, when the new key is empty or taken.
        /// References to the old key are not renamed; validation lists them.
        /// </summary>
        public bool RenameEntry(JObject map, string key, string newKey)
        {
            if (string.IsNullOrEmpty(newKey) || map.ContainsKey(newKey))
                return false;
            var property = map.Property(key);
            property.Replace(new JProperty(newKey, property.Value));
            OnEdited(true);
            return true;
        }

        /// <summary>Moves a map entry up (-1) or down (1). The order in the file is the menu order in Blender.</summary>
        public void MoveEntry(JObject map, string key, int offset)
        {
            var property = map.Property(key);
            int target = map.Properties().ToList().IndexOf(property) + offset;
            if (target < 0 || target >= map.Count)
                return;
            property.Remove();
            InsertAt(map, target, property);
            OnEdited(true);
        }

        /// <summary>Moves an array item up (-1) or down (1). Path-template overrides are tried in order.</summary>
        public void MoveItem(JArray array, int index, int offset)
        {
            int target = index + offset;
            if (target < 0 || target >= array.Count)
                return;
            var item = array[index];
            array.RemoveAt(index);
            array.Insert(target, item);
            OnEdited(true);
        }

        static void Insert(JObject owner, ConfigSchema schema, string key, JToken value)
        {
            var order = schema.PropertyNames.ToList();
            int position = order.IndexOf(key);
            int index = owner.Properties().ToList().FindIndex(p => order.IndexOf(p.Name) > position);
            InsertAt(owner, index < 0 ? owner.Count : index, new JProperty(key, value));
        }

        static void InsertAt(JObject owner, int index, JProperty property)
        {
            if (index >= owner.Count)
                owner.Add(property);
            else
                owner.Properties().ElementAt(index).AddBeforeSelf(property);
        }

        void OnEdited(bool structural)
        {
            Errors = SceneLinkConfigValidator.Validate(Document);
            IsDirty = ToJson(Document) != savedJson;
            StoreEdits();
            Changed?.Invoke(structural);
        }

        // ------------------------------------------------------------------
        // Unsaved edits across script reloads
        // ------------------------------------------------------------------

        void StoreEdits()
        {
            var unsaved = UnsavedPaths();
            unsaved.Remove(FilePath);
            if (IsDirty)
            {
                unsaved.Add(FilePath);
                var stored = new JObject { ["disk"] = diskText, ["edited"] = ToJson(Document) };
                SessionState.SetString(SessionKeyPrefix + FilePath, stored.ToString(Formatting.None));
            }
            else
            {
                SessionState.EraseString(SessionKeyPrefix + FilePath);
            }
            SessionState.SetString(UnsavedPathsKey, string.Join("\n", unsaved));
        }

        bool RestoreEdits()
        {
            string stored = SessionState.GetString(SessionKeyPrefix + FilePath, string.Empty);
            if (stored.Length == 0)
                return false;
            var data = (JObject)SceneLinkConfigLoader.ParseJson(stored, FilePath);
            diskText = (string)data["disk"];
            savedJson = ToJson((JObject)SceneLinkConfigLoader.ParseJson(diskText, FilePath));
            Document = (JObject)SceneLinkConfigLoader.ParseJson((string)data["edited"], FilePath);
            Errors = SceneLinkConfigValidator.Validate(Document);
            IsDirty = true;
            return true;
        }

        /// <summary>Files with unsaved edits, including those not opened again since a script reload.</summary>
        internal static List<string> UnsavedPaths()
        {
            return SessionState.GetString(UnsavedPathsKey, string.Empty)
                .Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries)
                .ToList();
        }

        /// <summary>Forgets the sessions in memory but not their stored edits, as a script reload does. For tests.</summary>
        internal static void ForgetSessions() => Sessions.Clear();

        [InitializeOnLoadMethod]
        static void AskBeforeQuitting()
        {
            EditorApplication.wantsToQuit += () =>
            {
                var unsaved = UnsavedPaths();
                return unsaved.Count == 0 || UnityEngine.Application.isBatchMode || EditorUtility.DisplayDialog(
                    "Unsaved SceneLink config",
                    "The shared config has edits that haven't been saved in Project Settings > SceneLink:\n\n" + string.Join("\n", unsaved),
                    "Quit Without Saving", "Cancel");
            };
        }
    }
}
