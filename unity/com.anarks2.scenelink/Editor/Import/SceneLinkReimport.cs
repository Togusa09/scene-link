using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// <b>Reimport Affected Assets</b>: imports every model in the settings' <see cref="ModelScope"/> again.
    /// </summary>
    /// <remarks>
    /// A model that SceneLink has processed is reimported on its own when the config changes
    /// (<see cref="SceneLinkConfigDependency"/>). This is for the rest: models imported before a settings
    /// asset was chosen or while it couldn't be loaded, which don't depend on the config yet, and forcing
    /// an import after a project's hooks change.
    /// </remarks>
    public static class SceneLinkReimport
    {
        /// <summary>Asset paths of the models that SceneLink processes with these settings and config.</summary>
        public static IReadOnlyList<string> FindAffected(SceneLinkUnitySettings settings, SceneLinkConfig config)
        {
            return AssetDatabase.FindAssets("t:Model")
                .Select(AssetDatabase.GUIDToAssetPath)
                .Where(path => SceneLinkImportCache.IsInScope(settings.ModelScope, config, path))
                .Distinct()
                .OrderBy(path => path, StringComparer.Ordinal)
                .ToList();
        }

        /// <summary>
        /// Imports the affected models again, without asking, and returns their paths. Throws when the
        /// settings or the config can't be loaded.
        /// </summary>
        public static IReadOnlyList<string> Run()
        {
            var settings = SceneLinkSettingsLocator.Load();
            var paths = FindAffected(settings, settings.LoadConfig());

            // Registered first, so these imports already use the new hash and aren't repeated by the refresh.
            SceneLinkConfigDependency.Register();
            AssetDatabase.StartAssetEditing();
            try
            {
                foreach (string path in paths)
                    AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate);
            }
            finally
            {
                AssetDatabase.StopAssetEditing();
            }
            AssetDatabase.Refresh(); // Models that only an older config covered.
            return paths;
        }

        [MenuItem("Tools/SceneLink/Reimport Affected Assets")]
        internal static void RunWithDialog()
        {
            const string title = "Reimport Affected Assets";
            try
            {
                var settings = SceneLinkSettingsLocator.Load();
                int count = FindAffected(settings, settings.LoadConfig()).Count;
                if (count == 0)
                {
                    EditorUtility.DisplayDialog(title, "No imported model is in the settings' Model Scope.", "OK");
                    return;
                }
                string models = count == 1 ? "1 model" : count + " models";
                if (!EditorUtility.DisplayDialog(title, $"Reimport {models}? Part and assembly prefabs are regenerated too.", "Reimport", "Cancel"))
                    return;
                Run();
                Debug.Log($"[SceneLink] Reimported {models}.");
            }
            catch (Exception exception) when (exception is SceneLinkSettingsException || exception is SceneLinkConfigException)
            {
                EditorUtility.DisplayDialog(title, exception.Message, "OK");
            }
        }
    }
}
