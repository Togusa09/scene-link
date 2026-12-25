using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace SceneLink.TestProject
{
    /// <summary>
    /// S3 spike: loads the settings asset and the shared config while a model imports, as the S4
    /// processors will, and records the outcome in Library/SceneLinkSpike/imports.log.
    /// <see cref="SettingsLoadSpikeTests"/> checks the record. Delete Library/ to rerun it on a clean import.
    /// </summary>
    sealed class SettingsLoadSpike : AssetPostprocessor
    {
        internal const string RecordPath = "Library/SceneLinkSpike/imports.log";
        const string ModelFolder = "Assets/Models/";

        public override int GetPostprocessOrder() => -200;

        void OnPostprocessModel(GameObject root)
        {
            if (!assetPath.StartsWith(ModelFolder, StringComparison.Ordinal))
                return;

            string outcome;
            try
            {
                if (SceneLink.Editor.SceneLinkSettingsLocator.TryLoadForImport(context, out var settings))
                {
                    var config = settings.LoadConfig();
                    outcome = $"ok settings={settings.GetType().Name} project={config.ProjectName}";
                }
                else
                {
                    outcome = "pending settings asset not imported yet";
                }
            }
            catch (Exception exception)
            {
                outcome = "failed " + exception.GetType().Name + ": " + exception.Message.Replace('\n', ' ');
            }

            Directory.CreateDirectory(Path.GetDirectoryName(RecordPath));
            File.AppendAllText(RecordPath, $"{DateTime.UtcNow:O}\t{assetPath}\t{outcome}\n");
            Debug.Log($"[SceneLink spike] {assetPath}: {outcome}");
        }
    }
}
