using System.Collections.Generic;
using UnityEditor;
using UnityEditor.UIElements;
using UnityEngine;
using UnityEngine.UIElements;

namespace SceneLink.Editor
{
    /// <summary>
    /// <b>Project Settings → SceneLink</b>: chooses the project's settings asset and shows its inspector,
    /// including the shared config's validation result.
    /// </summary>
    static class SceneLinkSettingsProvider
    {
        const string SettingsPath = "Project/SceneLink";

        [SettingsProvider]
        static SettingsProvider Create()
        {
            return new SettingsProvider(SettingsPath, SettingsScope.Project)
            {
                label = "SceneLink",
                activateHandler = (_, root) => Build(root),
                keywords = new HashSet<string> { "SceneLink", "Blender", "FBX", "config", "import" },
            };
        }

        static void Build(VisualElement root)
        {
            root.Clear();
            var page = new ScrollView { style = { paddingLeft = 10, paddingRight = 10, paddingTop = 2 } };
            root.Add(page);

            var title = new Label("SceneLink") { style = { fontSize = 19, unityFontStyleAndWeight = FontStyle.Bold, marginBottom = 8 } };
            page.Add(title);

            var settings = SceneLinkSettingsLocator.TryLoad(out string error);
            var picker = new ObjectField("Settings Asset")
            {
                objectType = typeof(SceneLinkUnitySettings),
                allowSceneObjects = false,
                value = settings,
                tooltip = "The project's SceneLink settings asset. Its GUID is stored in " + SceneLinkSettingsLocator.ProjectSettingsPath + ".",
            };
            picker.RegisterValueChangedCallback(change =>
            {
                SceneLinkSettingsLocator.SetSettings(change.newValue as SceneLinkUnitySettings);
                Build(root);
            });
            page.Add(picker);

            if (settings == null)
            {
                AddSetupHelp(page, root, error);
                return;
            }

            var inspector = new InspectorElement(settings) { style = { marginTop = 6, paddingLeft = 0 } };
            page.Add(inspector);
        }

        static void AddSetupHelp(VisualElement page, VisualElement root, string error)
        {
            page.Add(new HelpBox(error, HelpBoxMessageType.Warning));

            foreach (string path in SceneLinkSettingsLocator.FindSettingsAssetPaths())
            {
                string assetPath = path;
                page.Add(new Button(() =>
                {
                    SceneLinkSettingsLocator.SetSettings(AssetDatabase.LoadAssetAtPath<SceneLinkUnitySettings>(assetPath));
                    Build(root);
                })
                { text = "Use " + assetPath });
            }

            page.Add(new Button(() =>
            {
                if (CreateSettingsAsset() != null)
                    Build(root);
            })
            {
                text = "Create Settings Asset…",
                tooltip = "Creates a SceneLinkUnitySettings asset. A project with its own hooks creates an asset of its subclass instead " +
                          "(Assets > Create), then picks it above.",
            });
        }

        static SceneLinkUnitySettings CreateSettingsAsset()
        {
            string path = EditorUtility.SaveFilePanelInProject(
                "Create SceneLink settings", "SceneLinkSettings", "asset", "Choose where to save the SceneLink settings asset.");
            if (string.IsNullOrEmpty(path))
                return null;
            var settings = ScriptableObject.CreateInstance<SceneLinkUnitySettings>();
            AssetDatabase.CreateAsset(settings, path);
            AssetDatabase.SaveAssets();
            SceneLinkSettingsLocator.SetSettings(settings);
            return settings;
        }
    }
}
