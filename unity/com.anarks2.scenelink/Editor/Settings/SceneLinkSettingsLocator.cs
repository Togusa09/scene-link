using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>Thrown when the project's SceneLink settings asset can't be found or loaded.</summary>
    public sealed class SceneLinkSettingsException : Exception
    {
        public SceneLinkSettingsException(string message) : base(message)
        {
        }
    }

    /// <summary>
    /// Finds the project's <see cref="SceneLinkUnitySettings"/> asset.
    /// </summary>
    /// <remarks>
    /// The chosen asset's GUID is stored in <c>ProjectSettings/SceneLinkSettings.json</c>, read with
    /// plain file IO, so it is known before the asset database has imported anything. The asset itself
    /// is then loaded by path. Nothing falls back to defaults: if the asset can't be loaded, the
    /// locator throws <see cref="SceneLinkSettingsException"/>.
    /// </remarks>
    public static class SceneLinkSettingsLocator
    {
        public const string ProjectSettingsPath = "ProjectSettings/SceneLinkSettings.json";

        [Serializable]
        class StoredSettings
        {
            public string settingsAssetGuid = string.Empty;
        }

        /// <summary>The GUID of the chosen settings asset, or empty. Setting it writes the ProjectSettings file.</summary>
        public static string SettingsAssetGuid
        {
            get => ReadGuid(StoragePath);
            set => WriteGuid(StoragePath, value);
        }

        static string StoragePath => Path.Combine(SceneLinkUnitySettings.UnityProjectFolder, ProjectSettingsPath);

        /// <summary>Records <paramref name="settings"/> as the project's settings asset; null clears it.</summary>
        public static void SetSettings(SceneLinkUnitySettings settings)
        {
            if (settings == null)
            {
                SettingsAssetGuid = string.Empty;
                return;
            }
            string path = AssetDatabase.GetAssetPath(settings);
            if (string.IsNullOrEmpty(path))
                throw new ArgumentException("The settings must be saved as an asset first.", nameof(settings));
            SettingsAssetGuid = AssetDatabase.AssetPathToGUID(path);
        }

        /// <summary>
        /// The project's settings asset. Throws <see cref="SceneLinkSettingsException"/>, with a
        /// message that says what to do, when none is chosen or it can't be loaded.
        /// </summary>
        public static SceneLinkUnitySettings Load()
        {
            string guid = SettingsAssetGuid;
            string path = ResolvePath(guid);
            var settings = AssetDatabase.LoadAssetAtPath<SceneLinkUnitySettings>(path);
            if (settings == null)
            {
                throw new SceneLinkSettingsException(
                    $"SceneLink: the settings asset '{path}' could not be loaded as a {nameof(SceneLinkUnitySettings)}. " +
                    "It may not be imported yet, or its script may be missing. Check Project Settings > SceneLink.");
            }
            return settings;
        }

        /// <summary>
        /// The settings asset, for use inside an asset import (e.g. in an <c>AssetPostprocessor</c>).
        /// </summary>
        /// <remarks>
        /// <para>On a fresh <c>Library/</c>, models can import before the settings asset has been
        /// imported, so it can't be loaded yet. This method first declares an artifact dependency on the
        /// settings asset; Unity then imports the model again, in the same refresh, once the settings
        /// asset is ready, and again whenever it changes.</para>
        /// <para>In some projects Unity can't load the asset while the editor starts, even though it was imported long ago.
        /// The artifact dependency then never changes, so the skipped model is also handed to
        /// <see cref="SceneLinkConfigDependency.RetryAfter"/>, which has it imported again after startup.</para>
        /// <para>Returns false, with <paramref name="settings"/> null, only when the asset can't be loaded yet:
        /// the caller should skip its work quietly, as the reimport will follow. Every other problem
        /// (no settings asset chosen, the GUID is unknown, the asset isn't a
        /// <see cref="SceneLinkUnitySettings"/>) throws <see cref="SceneLinkSettingsException"/>.</para>
        /// </remarks>
        public static bool TryLoadForImport(AssetImportContext context, out SceneLinkUnitySettings settings)
        {
            if (context == null)
                throw new ArgumentNullException(nameof(context));
            string guid = SettingsAssetGuid;
            string path = ResolvePath(guid);
            context.DependsOnArtifact(new GUID(guid));

            settings = AssetDatabase.LoadAssetAtPath<SceneLinkUnitySettings>(path);
            if (settings != null)
                return true;
            var main = AssetDatabase.LoadMainAssetAtPath(path);
            if (main == null)
            {
                SceneLinkConfigDependency.RetryAfter(context);
                return false;
            }
            throw new SceneLinkSettingsException(
                $"SceneLink: the settings asset '{path}' is a {main.GetType().Name}, not a {nameof(SceneLinkUnitySettings)}. " +
                "Its script may be missing. Check Project Settings > SceneLink.");
        }

        /// <summary>The settings asset, or null with the reason in <paramref name="error"/>.</summary>
        public static SceneLinkUnitySettings TryLoad(out string error)
        {
            try
            {
                error = null;
                return Load();
            }
            catch (SceneLinkSettingsException exception)
            {
                error = exception.Message;
                return null;
            }
        }

        /// <summary>Every settings asset in the project, by asset path. For the settings UI, not for imports.</summary>
        public static string[] FindSettingsAssetPaths()
        {
            return AssetDatabase.FindAssets("t:" + nameof(SceneLinkUnitySettings))
                .Select(AssetDatabase.GUIDToAssetPath)
                .Where(path => !string.IsNullOrEmpty(path))
                .OrderBy(path => path, StringComparer.Ordinal)
                .ToArray();
        }

        static string ResolvePath(string guid)
        {
            if (string.IsNullOrEmpty(guid))
            {
                throw new SceneLinkSettingsException(
                    "SceneLink: no settings asset is chosen. Create or pick one in Project Settings > SceneLink.");
            }
            if (!GUID.TryParse(guid, out _))
                throw new SceneLinkSettingsException($"SceneLink: '{ProjectSettingsPath}' holds an invalid GUID '{guid}'.");
            string path = AssetDatabase.GUIDToAssetPath(guid);
            if (string.IsNullOrEmpty(path))
            {
                throw new SceneLinkSettingsException(
                    $"SceneLink: the settings asset (GUID {guid}, from {ProjectSettingsPath}) is not in the project. " +
                    "Pick another in Project Settings > SceneLink.");
            }
            return path;
        }

        internal static string ReadGuid(string file) => ReadStored(file).settingsAssetGuid ?? string.Empty;

        internal static void WriteGuid(string file, string guid) => WriteStored(file, new StoredSettings { settingsAssetGuid = guid ?? string.Empty });

        static StoredSettings ReadStored(string file)
        {
            if (!File.Exists(file))
                return new StoredSettings();
            try
            {
                return JsonUtility.FromJson<StoredSettings>(File.ReadAllText(file)) ?? new StoredSettings();
            }
            catch (ArgumentException exception)
            {
                throw new SceneLinkSettingsException($"SceneLink: '{file}' is not valid JSON: {exception.Message}");
            }
        }

        static void WriteStored(string file, StoredSettings stored)
        {
            string folder = Path.GetDirectoryName(file);
            if (!string.IsNullOrEmpty(folder))
                Directory.CreateDirectory(folder);
            File.WriteAllText(file, JsonUtility.ToJson(stored, true) + "\n");
        }
    }
}
