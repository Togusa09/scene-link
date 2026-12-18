using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// Regenerates part and assembly prefabs (<see cref="AssemblyBuilder"/>) when a part file of an
    /// asset type with an enabled <c>assembly</c> block is imported.
    /// </summary>
    /// <remarks>
    /// It runs late (<see cref="SceneLinkUnitySettings.AssemblyPostprocessOrder"/>, default 200). Prefabs
    /// can't be saved during an import, so the import only queues the asset; generation runs once the
    /// import finishes, for every queued asset at once.
    /// </remarks>
    public sealed class SceneLinkAssemblyPostprocessor : AssetPostprocessor
    {
        const int DefaultOrder = 200;

        static readonly HashSet<AssemblyTarget> Pending = new HashSet<AssemblyTarget>();
        static bool generationScheduled;

        public override int GetPostprocessOrder()
        {
            var settings = SceneLinkSettingsLocator.TryLoad(out _);
            return settings != null ? settings.AssemblyPostprocessOrder : DefaultOrder;
        }

        void OnPostprocessModel(GameObject root)
        {
            if (!assetPath.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase))
                return;

            AssemblyTarget target;
            try
            {
                if (!SceneLinkSettingsLocator.TryLoadForImport(context, out var settings))
                    return; // Unity imports this model again once the settings asset is imported.
                context.DependsOnCustomDependency(SceneLinkConfigDependency.Name);
                target = AssemblyBuilder.FindTarget(SceneLinkImportCache.Matcher(settings.LoadConfig()), assetPath);
            }
            catch (Exception exception) when (exception is SceneLinkSettingsException || exception is SceneLinkConfigException)
            {
                // SceneLinkModelPostprocessor has already logged this error on the same import.
                return;
            }

            if (target == null)
                return;

            Pending.Add(target);
            if (generationScheduled)
                return;
            generationScheduled = true;
            EditorApplication.delayCall += GeneratePending;
        }

        /// <summary>Regenerates the prefabs of every asset that has exported part files.</summary>
        [MenuItem("Tools/SceneLink/Regenerate All Assembly Prefabs")]
        public static void RegenerateAll()
        {
            var settings = SceneLinkSettingsLocator.Load();
            var targets = AssemblyBuilder.FindTargets(settings.LoadConfig());
            if (targets.Count == 0)
            {
                Debug.LogWarning("[SceneLink] No exported part files of an asset type with an assembly were found.");
                return;
            }
            foreach (var target in targets)
                Pending.Add(target);
            GeneratePending();
        }

        static void GeneratePending()
        {
            generationScheduled = false;
            if (Pending.Count == 0)
                return;

            var targets = Pending.OrderBy(target => target.Root, StringComparer.OrdinalIgnoreCase).ToList();
            Pending.Clear();

            AssemblyBuilder builder;
            try
            {
                var settings = SceneLinkSettingsLocator.Load();
                builder = new AssemblyBuilder(settings, settings.LoadConfig());
            }
            catch (Exception exception) when (exception is SceneLinkSettingsException || exception is SceneLinkConfigException)
            {
                Debug.LogError(exception.Message);
                return;
            }

            foreach (var target in targets)
            {
                try
                {
                    builder.Generate(target);
                }
                catch (Exception exception)
                {
                    Debug.LogError($"[SceneLink] Prefab generation failed for '{target.Root}': {exception}");
                }
            }

            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
        }
    }
}
