using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// The per-model step of a SceneLink import: reads SceneLink custom properties, builds colliders
    /// from prefixed objects, assigns textures by suffix, then calls the settings hooks
    /// (<see cref="SceneLinkUnitySettings.OnColliderBuilt"/>, <see cref="SceneLinkUnitySettings.OnCustomProperty"/>,
    /// <see cref="SceneLinkUnitySettings.OnModelImported"/>).
    /// </summary>
    /// <remarks>
    /// It runs early (<see cref="SceneLinkUnitySettings.PropertyPostprocessOrder"/>, default -200), so
    /// assembly generation and other processors see finished colliders. Which models it touches is
    /// <see cref="SceneLinkUnitySettings.ModelScope"/>. A processed model depends on the settings asset
    /// and on the config file's content (<see cref="SceneLinkConfigDependency"/>), so changing either
    /// reimports it.
    /// </remarks>
    public sealed class SceneLinkModelPostprocessor : AssetPostprocessor
    {
        const int DefaultOrder = -200;

        // Unity calls OnPostprocessGameObjectWithUserProperties for each object, then OnPostprocessModel,
        // on the same instance; the raw properties wait here until the config is known.
        readonly Dictionary<GameObject, (string[] Names, object[] Values)> userProperties =
            new Dictionary<GameObject, (string[], object[])>();

        /// <summary>
        /// Raise it when the same model would import differently: Unity then drops every earlier import result.
        /// 1: before 0.4.1, a skipped import left a result that Unity could go back to when the config changed.
        /// </summary>
        public override uint GetVersion() => 1;

        public override int GetPostprocessOrder()
        {
            var settings = SceneLinkSettingsLocator.TryLoad(out _);
            return settings != null ? settings.PropertyPostprocessOrder : DefaultOrder;
        }

        void OnPostprocessGameObjectWithUserProperties(GameObject go, string[] propertyNames, object[] values)
        {
            if (go != null && propertyNames != null && values != null)
                userProperties[go] = (propertyNames, values);
        }

        void OnPostprocessModel(GameObject root)
        {
            try
            {
                Process(root);
            }
            catch (Exception exception) when (exception is SceneLinkSettingsException || exception is SceneLinkConfigException)
            {
                context.LogImportError(exception.Message);
            }
            finally
            {
                userProperties.Clear();
            }
        }

        void Process(GameObject root)
        {
            if (!SceneLinkSettingsLocator.TryLoadForImport(context, out var settings))
                return; // Unity imports this model again once the settings asset is imported.

            context.DependsOnCustomDependency(SceneLinkConfigDependency.Name);
            SceneLinkConfig config = settings.LoadConfig();
            if (!SceneLinkImportCache.IsInScope(settings.ModelScope, config, assetPath))
                return;

            var reader = new CustomPropertyReader(config);
            var properties = new Dictionary<GameObject, IReadOnlyDictionary<string, object>>();
            foreach (var entry in userProperties)
            {
                var found = reader.Read(entry.Value.Names, entry.Value.Values);
                if (found.Count > 0)
                    properties[entry.Key] = found;
            }

            var colliders = new ColliderBuilder(config.Conventions) { ColliderLayer = settings.ColliderLayer };
            colliders.Build(root, properties, settings.OnColliderBuilt);

            new TextureAssigner(config.Conventions, settings.GetTextureSlots()).Assign(root, assetPath);

            foreach (var entry in properties)
            {
                foreach (var property in entry.Value)
                    settings.OnCustomProperty(entry.Key, property.Key, property.Value);
            }

            settings.OnModelImported(root, context);
        }
    }

    /// <summary>Path matchers kept for the config they were built from, so each import doesn't rebuild them.</summary>
    static class SceneLinkImportCache
    {
        static SceneLinkConfig matcherConfig;
        static PathTemplateMatcher matcher;

        /// <summary>Whether the per-model step processes the model at <paramref name="assetPath"/>.</summary>
        public static bool IsInScope(ModelScope scope, SceneLinkConfig config, string assetPath)
        {
            return scope == ModelScope.AllModels || Matcher(config).IsMatch(assetPath);
        }

        public static PathTemplateMatcher Matcher(SceneLinkConfig config)
        {
            lock (typeof(SceneLinkImportCache))
            {
                if (!ReferenceEquals(config, matcherConfig))
                {
                    matcher = new PathTemplateMatcher(config);
                    matcherConfig = config;
                }
                return matcher;
            }
        }
    }
}
