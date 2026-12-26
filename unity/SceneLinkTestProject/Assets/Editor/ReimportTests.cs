using System.Collections.Generic;
using NUnit.Framework;
using SceneLink.Editor;
using UnityEditor;
using UnityEngine;

namespace SceneLink.TestProject
{
    /// <summary><b>Reimport Affected Assets</b> and the retry of skipped imports, against this project's own settings, config and model.</summary>
    public class ReimportTests
    {
        const string Model = "Assets/Models/SpikeCube.obj";

        sealed class ImportRecorder : AssetPostprocessor
        {
            public static readonly List<string> Imported = new List<string>();
            public static bool SkipModels;

            // What SceneLinkSettingsLocator.TryLoadForImport declares when it can't load the settings asset.
            void OnPostprocessModel(GameObject root)
            {
                if (SkipModels)
                    context.DependsOnCustomDependency(SceneLinkConfigDependency.RetryName);
            }

            static void OnPostprocessAllAssets(string[] imported, string[] deleted, string[] moved, string[] movedFrom) => Imported.AddRange(imported);
        }

        SceneLinkUnitySettings settings;

        [SetUp]
        public void SetUp()
        {
            settings = SceneLinkSettingsLocator.Load();
            ImportRecorder.Imported.Clear();
        }

        // In memory only: the asset isn't saved, and goes back to its file's value.
        [TearDown]
        public void TearDown()
        {
            settings.ModelScope = ModelScope.ConfigPaths;
            ImportRecorder.SkipModels = false;
        }

        [Test]
        public void ConfigPathsScopeLeavesOutModelsThatTemplatesDoNotCover()
        {
            settings.ModelScope = ModelScope.ConfigPaths;
            Assert.That(SceneLinkReimport.FindAffected(settings, settings.LoadConfig()), Is.Empty, "the templates match only .fbx files");
            Assert.That(SceneLinkReimport.Run(), Is.Empty);
            Assert.That(ImportRecorder.Imported, Does.Not.Contain(Model));
        }

        [Test]
        public void AffectedModelsAreImportedAgain()
        {
            settings.ModelScope = ModelScope.AllModels;
            Assert.That(SceneLinkReimport.Run(), Does.Contain(Model));
            Assert.That(ImportRecorder.Imported, Does.Contain(Model));
        }

        [Test]
        public void SkippedModelsAreImportedAgainOnce()
        {
            ImportRecorder.SkipModels = true;
            AssetDatabase.ImportAsset(Model, ImportAssetOptions.ForceUpdate);
            ImportRecorder.SkipModels = false;
            ImportRecorder.Imported.Clear();

            SceneLinkConfigDependency.RetrySkippedImports();
            Assert.That(ImportRecorder.Imported, Does.Contain(Model));

            ImportRecorder.Imported.Clear();
            SceneLinkConfigDependency.RetrySkippedImports();
            Assert.That(ImportRecorder.Imported, Does.Not.Contain(Model), "it was imported without being skipped");
        }
    }
}
