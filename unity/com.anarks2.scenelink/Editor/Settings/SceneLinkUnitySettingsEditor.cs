using System.IO;
using UnityEditor;
using UnityEditor.UIElements;
using UnityEngine;
using UnityEngine.UIElements;

namespace SceneLink.Editor
{
    /// <summary>
    /// Inspector for <see cref="SceneLinkUnitySettings"/> and its subclasses: the Unity settings,
    /// a file picker for the config path, the shared config's validation result, and its editor.
    /// </summary>
    [CustomEditor(typeof(SceneLinkUnitySettings), true)]
    public class SceneLinkUnitySettingsEditor : UnityEditor.Editor
    {
        const string ConfigPathProperty = "configPath";

        public override VisualElement CreateInspectorGUI()
        {
            var root = new VisualElement();
            var status = new ConfigStatusView();
            var configEditor = new ConfigEditorView(status);

            var iterator = serializedObject.GetIterator();
            for (bool enter = true; iterator.NextVisible(enter); enter = false)
            {
                if (iterator.propertyPath == "m_Script")
                {
                    var scriptField = new PropertyField(iterator.Copy());
                    scriptField.SetEnabled(false);
                    root.Add(scriptField);
                }
                else if (iterator.propertyPath == ConfigPathProperty)
                {
                    root.Add(CreateConfigPathRow(iterator.Copy(), status, configEditor));
                    root.Add(status);
                    root.Add(configEditor);
                }
                else
                {
                    root.Add(new PropertyField(iterator.Copy()));
                }
            }

            status.Refresh(target as SceneLinkUnitySettings);
            configEditor.Show(status.ConfigPath);
            return root;
        }

        VisualElement CreateConfigPathRow(SerializedProperty property, ConfigStatusView status, ConfigEditorView configEditor)
        {
            var row = new VisualElement { style = { flexDirection = FlexDirection.Row } };
            var field = new PropertyField(property, "Shared Config") { style = { flexGrow = 1 } };
            field.RegisterValueChangeCallback(_ =>
            {
                status.Refresh(target as SceneLinkUnitySettings);
                configEditor.Show(status.ConfigPath);
            });
            row.Add(field);
            row.Add(new Button(() => BrowseForConfig(property)) { text = "Browse…" });
            return row;
        }

        void BrowseForConfig(SerializedProperty property)
        {
            var settings = (SceneLinkUnitySettings)target;
            string projectFolder = SceneLinkUnitySettings.UnityProjectFolder;
            string current = settings.ResolveConfigPath();
            string folder = current != null && Directory.Exists(Path.GetDirectoryName(current))
                ? Path.GetDirectoryName(current)
                : projectFolder;
            string chosen = EditorUtility.OpenFilePanel("SceneLink project config", folder, "json");
            if (string.IsNullOrEmpty(chosen))
                return;
            property.serializedObject.Update();
            property.stringValue = MakeRelative(chosen, projectFolder);
            property.serializedObject.ApplyModifiedProperties();
        }

        /// <summary>A path relative to <paramref name="folder"/>, with forward slashes; absolute on another drive.</summary>
        internal static string MakeRelative(string path, string folder)
        {
            string full = Path.GetFullPath(path);
            string baseFolder = Path.GetFullPath(folder);
            if (!baseFolder.EndsWith(Path.DirectorySeparatorChar.ToString()))
                baseFolder += Path.DirectorySeparatorChar;
            if (!string.Equals(Path.GetPathRoot(full), Path.GetPathRoot(baseFolder), System.StringComparison.OrdinalIgnoreCase))
                return full.Replace('\\', '/');
            var relative = new System.Uri(baseFolder).MakeRelativeUri(new System.Uri(full)).ToString();
            return System.Uri.UnescapeDataString(relative).Replace('\\', '/');
        }
    }

    /// <summary>Shows whether the shared config, as saved, loads, with a summary or every error and its JSON path.</summary>
    public sealed class ConfigStatusView : VisualElement
    {
        readonly Label pathLabel = new Label();
        readonly VisualElement messages = new VisualElement();
        SceneLinkUnitySettings settings;

        public ConfigStatusView()
        {
            style.marginTop = 4;
            style.marginBottom = 8;
            pathLabel.style.whiteSpace = WhiteSpace.Normal;
            pathLabel.style.unityFontStyleAndWeight = FontStyle.Italic;
            pathLabel.style.marginLeft = 3;
            Add(pathLabel);
            Add(messages);
            var reload = new Button(() =>
            {
                SceneLinkConfigLoader.ClearCache();
                Refresh(settings);
            })
            { text = "Reload Config" };
            reload.style.alignSelf = Align.FlexStart;
            Add(reload);
        }

        /// <summary>The full path of the config this is about, or null.</summary>
        internal string ConfigPath => settings == null ? null : settings.ResolveConfigPath();

        /// <summary>Raised after each refresh, e.g. by the <b>Reload Config</b> button.</summary>
        internal event System.Action Refreshed;

        /// <summary>Checks the same settings' config again.</summary>
        internal void Refresh() => Refresh(settings);

        public void Refresh(SceneLinkUnitySettings target)
        {
            ShowStatus(target);
            Refreshed?.Invoke();
        }

        void ShowStatus(SceneLinkUnitySettings target)
        {
            settings = target;
            messages.Clear();
            if (settings == null)
            {
                pathLabel.text = string.Empty;
                return;
            }

            string path = settings.ResolveConfigPath();
            pathLabel.text = path ?? "(no config path)";
            var config = SceneLinkConfigLoader.TryLoad(path, out var errors);
            if (config == null)
            {
                messages.Add(new HelpBox($"The shared config is not valid ({errors.Count} error{(errors.Count == 1 ? "" : "s")}).", HelpBoxMessageType.Error));
                foreach (var error in errors)
                {
                    var line = new Label(error.ToString()) { selection = { isSelectable = true } };
                    line.style.whiteSpace = WhiteSpace.Normal;
                    line.style.marginLeft = 12;
                    messages.Add(line);
                }
                return;
            }

            string engineRoot = config.ResolveEngineRoot();
            string projectFolder = Path.GetFullPath(SceneLinkUnitySettings.UnityProjectFolder);
            messages.Add(new HelpBox(
                $"Project '{config.ProjectName}': {config.AssetTypes.Count} asset types, " +
                $"{config.Definitions.Count} metadata definitions, schema {config.SchemaVersion}.",
                HelpBoxMessageType.Info));
            if (engineRoot != null && !PathsEqual(engineRoot, projectFolder))
            {
                messages.Add(new HelpBox(
                    $"The config's engineRoot resolves to '{engineRoot}', not this Unity project ('{projectFolder}'). " +
                    "Blender will export somewhere else.",
                    HelpBoxMessageType.Warning));
            }
        }

        static bool PathsEqual(string a, string b)
        {
            return string.Equals(
                a.TrimEnd('/', '\\').Replace('\\', '/'),
                b.TrimEnd('/', '\\').Replace('\\', '/'),
                System.StringComparison.OrdinalIgnoreCase);
        }
    }
}
