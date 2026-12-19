using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// A custom asset-database dependency on the shared config's content, so a change to
    /// <c>scenelink.config.json</c> reimports the models SceneLink processed.
    /// </summary>
    /// <remarks>
    /// The config usually sits outside <c>Assets/</c>, where Unity doesn't watch files. So the hash is
    /// checked when the editor loads, when it regains focus (e.g. after saving the config in Blender
    /// or a text editor) and on <see cref="Refresh"/>. When it has changed, it is registered again and
    /// the asset database refreshed, which reimports every model that declared the dependency.
    /// </remarks>
    [InitializeOnLoad]
    public static class SceneLinkConfigDependency
    {
        /// <summary>The custom dependency's name.</summary>
        public const string Name = "SceneLink/Config";

        const string SessionKey = "SceneLink.ConfigDependencyHash";

        static SceneLinkConfigDependency()
        {
            EditorApplication.delayCall += () => Refresh();
            EditorApplication.focusChanged += hasFocus =>
            {
                if (hasFocus)
                    Refresh();
            };
        }

        /// <summary>
        /// Registers the config's current hash if it has changed, then refreshes the asset database.
        /// Returns true when it changed.
        /// </summary>
        public static bool Refresh()
        {
            if (!Register())
                return false;
            AssetDatabase.Refresh();
            return true;
        }

        /// <summary>Registers the config's current hash if it has changed, without refreshing. Returns true when it changed.</summary>
        internal static bool Register()
        {
            if (EditorApplication.isCompiling || EditorApplication.isUpdating)
                return false;

            Hash128 hash = ComputeHash();
            string text = hash.ToString();
            if (SessionState.GetString(SessionKey, string.Empty) == text)
                return false;

            SessionState.SetString(SessionKey, text);
            AssetDatabase.RegisterCustomDependency(Name, hash);
            return true;
        }

        /// <summary>
        /// The hash of the chosen settings' config file: its path and content. A missing settings
        /// asset or file still hashes, so choosing or creating one later changes it.
        /// </summary>
        public static Hash128 ComputeHash()
        {
            var settings = SceneLinkSettingsLocator.TryLoad(out _);
            string path = settings == null ? null : settings.ResolveConfigPath();
            return ComputeHash(path);
        }

        internal static Hash128 ComputeHash(string configPath)
        {
            var hash = new Hash128();
            hash.Append(configPath ?? "<no settings>");
            try
            {
                if (configPath != null && File.Exists(configPath))
                    hash.Append(File.ReadAllText(configPath));
                else
                    hash.Append("<missing>");
            }
            catch (Exception exception) when (exception is IOException || exception is UnauthorizedAccessException)
            {
                hash.Append("<unreadable>");
            }
            return hash;
        }
    }
}
