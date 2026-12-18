using System.IO;
using NUnit.Framework;
using UnityEngine;

namespace SceneLink.Editor.Tests
{
    public class SettingsTests
    {
        string tempFolder;

        [SetUp]
        public void SetUp()
        {
            tempFolder = Path.Combine(Path.GetTempPath(), "SceneLinkTests_" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempFolder);
        }

        [TearDown]
        public void TearDown()
        {
            if (Directory.Exists(tempFolder))
                Directory.Delete(tempFolder, true);
        }

        [Test]
        public void ConfigPathResolvesAgainstTheUnityProjectFolder()
        {
            string project = Path.Combine(tempFolder, "Unity-Project");
            Assert.That(
                SceneLinkUnitySettings.ResolveConfigPath("../scenelink.config.json", project),
                Is.EqualTo(Path.GetFullPath(Path.Combine(tempFolder, "scenelink.config.json"))));
            Assert.That(SceneLinkUnitySettings.ResolveConfigPath("  ", project), Is.Null);
        }

        [Test]
        public void AbsoluteConfigPathIsKept()
        {
            string absolute = Path.Combine(tempFolder, "elsewhere", "scenelink.config.json");
            Assert.That(SceneLinkUnitySettings.ResolveConfigPath(absolute, "C:/Unrelated"), Is.EqualTo(Path.GetFullPath(absolute)));
        }

        [Test]
        public void NewSettingsHaveTodaysDefaults()
        {
            var settings = ScriptableObject.CreateInstance<SceneLinkUnitySettings>();
            try
            {
                Assert.That(settings.ConfigPath, Is.EqualTo("../scenelink.config.json"));
                Assert.That(settings.UniversalTextureSlots.albedo, Is.EqualTo("_BaseMap"));
                Assert.That(settings.UniversalTextureSlots.normal, Is.EqualTo("_BumpMap"));
                Assert.That(settings.UniversalTextureSlots.mask, Is.EqualTo("_MaskMap"));
                Assert.That(settings.UniversalTextureSlots.metallicGloss, Is.EqualTo("_MetallicGlossMap"));
                Assert.That(settings.PropertyPostprocessOrder, Is.EqualTo(-200));
                Assert.That(settings.AssemblyPostprocessOrder, Is.EqualTo(200));
                Assert.That(settings.SharedModulesRootPath, Is.Null);
                Assert.That(settings.ModelScope, Is.EqualTo(ModelScope.ConfigPaths));
                Assert.That(settings.GeneratedPrefabFolderName, Is.EqualTo("Prefabs"));
                Assert.That(settings.AuthoredPrefabFolderName, Is.EqualTo("Authored"));
                Assert.That(settings.GroupSharedFolderName, Is.EqualTo("Shared"));
            }
            finally
            {
                Object.DestroyImmediate(settings);
            }
        }

        [Test]
        public void SettingsWithoutConfigPathFailLoudly()
        {
            var settings = ScriptableObject.CreateInstance<SceneLinkUnitySettings>();
            try
            {
                settings.ConfigPath = "";
                var exception = Assert.Throws<SceneLinkConfigException>(() => settings.LoadConfig());
                StringAssert.Contains("no config path", exception.Errors[0].Message);
            }
            finally
            {
                Object.DestroyImmediate(settings);
            }
        }

        [Test]
        public void SettingsLoadTheirConfig()
        {
            var settings = ScriptableObject.CreateInstance<SceneLinkUnitySettings>();
            try
            {
                settings.ConfigPath = Fixtures.PathOf("space1.json");
                Assert.That(settings.LoadConfig().ProjectName, Is.EqualTo("Space1"));
            }
            finally
            {
                Object.DestroyImmediate(settings);
            }
        }

        [Test]
        public void DefaultHooksDoNothing()
        {
            var settings = ScriptableObject.CreateInstance<SceneLinkUnitySettings>();
            var target = new GameObject("Target");
            try
            {
                settings.OnCustomProperty(target, "collision_domain", "INTERNAL");
                settings.OnModelImported(target, null);
                settings.OnAssemblyBuilt(target);
                Assert.That(target.GetComponents<Component>().Length, Is.EqualTo(1));
            }
            finally
            {
                Object.DestroyImmediate(target);
                Object.DestroyImmediate(settings);
            }
        }

        [Test]
        public void StoredGuidRoundTrips()
        {
            string file = Path.Combine(tempFolder, "ProjectSettings", "SceneLinkSettings.json");
            Assert.That(SceneLinkSettingsLocator.ReadGuid(file), Is.Empty);
            SceneLinkSettingsLocator.WriteGuid(file, "0123456789abcdef0123456789abcdef");
            Assert.That(SceneLinkSettingsLocator.ReadGuid(file), Is.EqualTo("0123456789abcdef0123456789abcdef"));
        }

        [TestCase("C:/Repo/Unity-Project", "C:/Repo/scenelink.config.json", "../scenelink.config.json")]
        [TestCase("C:/Repo/Unity-Project", "C:/Repo/Unity-Project/Config/scenelink.config.json", "Config/scenelink.config.json")]
        [TestCase("C:/Repo/Unity-Project", "C:/My Repo/scenelink.config.json", "../../My Repo/scenelink.config.json")]
        public void PickedPathIsMadeRelative(string project, string picked, string expected)
        {
            if (Application.platform != RuntimePlatform.WindowsEditor)
                Assert.Ignore("Windows paths");
            Assert.That(SceneLinkUnitySettingsEditor.MakeRelative(picked, project), Is.EqualTo(expected));
        }
    }
}
