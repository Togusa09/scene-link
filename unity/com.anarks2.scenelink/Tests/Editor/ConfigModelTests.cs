using System.IO;
using System.Linq;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    /// <summary>The typed config view: values from the file, defaults from the schema.</summary>
    public class ConfigModelTests
    {
        [Test]
        public void MinimalConfigGetsSchemaDefaults()
        {
            var config = SceneLinkConfigLoader.Parse(Fixtures.Text("minimal.json"));
            Assert.That(config.PropertyPrefix, Is.EqualTo("scenelink_"));
            Assert.That(config.LegacyPrefixes, Is.Empty);
            Assert.That(config.EngineRoot, Is.EqualTo("."));
            Assert.That(config.Engine, Is.Null);
            Assert.That(config.Definitions, Is.Empty);
            Assert.That(config.CustomProperties, Is.Empty);

            var conventions = config.Conventions;
            Assert.That(conventions.PrefabMarkerPrefix, Is.EqualTo("Prefab_"));
            Assert.That(conventions.PinMarkerPrefix, Is.EqualTo("Pin_"));
            Assert.That(conventions.MeshColliderPrefixes, Is.EqualTo(new[] { "UCX_", "MCDCX_" }));
            Assert.That(conventions.BoxColliderPrefixes, Is.EqualTo(new[] { "UBX_" }));
            Assert.That(conventions.SphereColliderPrefixes, Is.EqualTo(new[] { "USP_" }));
            Assert.That(conventions.CapsuleColliderPrefixes, Is.EqualTo(new[] { "UCP_" }));
            Assert.That(conventions.AlbedoSuffix, Is.EqualTo("_Albedo"));
            Assert.That(conventions.NormalSuffix, Is.EqualTo("_Normal"));
            Assert.That(conventions.MaskSuffix, Is.EqualTo("_Mask"));
            Assert.That(conventions.UpAxis, Is.EqualTo("Z"));
        }

        [Test]
        public void PartialConventionsMergeWithDefaults()
        {
            var text = Fixtures.Text("minimal.json").Replace(
                "\"assetTypes\"",
                "\"conventions\": { \"colliders\": { \"box\": [\"BOX_\"] }, \"upAxis\": \"Y\" },\n  \"assetTypes\"");
            var conventions = SceneLinkConfigLoader.Parse(text).Conventions;
            Assert.That(conventions.BoxColliderPrefixes, Is.EqualTo(new[] { "BOX_" }));
            Assert.That(conventions.MeshColliderPrefixes, Is.EqualTo(new[] { "UCX_", "MCDCX_" }));
            Assert.That(conventions.UpAxis, Is.EqualTo("Y"));
        }

        [Test]
        public void Space1ConfigReadsAsWritten()
        {
            var config = SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));
            Assert.That(config.ProjectName, Is.EqualTo("Space1"));
            Assert.That(config.Engine, Is.EqualTo("unity"));
            Assert.That(config.LegacyPrefixes, Is.EqualTo(new[] { "space1_" }));
            Assert.That(config.Definitions.Keys, Is.EqualTo(new[] { "faction", "role", "standard", "collision_domain" }));

            var faction = config.Definitions["faction"];
            Assert.That(faction.ResolveValueKey("nasa"), Is.EqualTo("LEGACY"));
            Assert.That(faction.GetDisplayName("ARES"), Is.EqualTo("Ares"));
            Assert.That(faction.ResolveValueKey("UNKNOWN"), Is.Null);

            var spacecraft = config.AssetTypes["SPACECRAFT"];
            Assert.That(spacecraft.RequiresPartKind, Is.True);
            Assert.That(spacecraft.Assembly, Is.Not.Null);
            Assert.That(spacecraft.Assembly.Enabled, Is.True);
            Assert.That(spacecraft.Assembly.ModulePrefix, Is.EqualTo("Module_"));
            Assert.That(spacecraft.PartKinds["DECK"].RequiresSection, Is.True);
            Assert.That(spacecraft.FileNameTemplate, Is.EqualTo("Model_{name}_{part}"));
            Assert.That(spacecraft.PartKinds["DECK"].FileNameTemplate, Is.EqualTo("Model_{name}_{part}_{section}"));
            Assert.That(spacecraft.PartKinds["HULL"].FileNameTemplate, Is.Null);

            var connector = config.AssetTypes["SPLICING_CONNECTOR"];
            Assert.That(connector.ConditionalMetadata.Single().Field, Is.EqualTo("standard"));
            var plug = connector.PartKinds["PLUG"];
            Assert.That(plug.PathTemplateOverrides.Single().When.Fields.Single().Value, Is.EqualTo("CORP"));
            Assert.That(SceneLinkConfig.Placeholders(plug.PathTemplateOverrides[0].PathTemplate),
                Is.EqualTo(new[] { "faction", "standard", "role" }));

            Assert.That(config.CustomProperties["collision_domain"].FullKey, Is.EqualTo("scenelink_collision_domain"));
            Assert.That(config.CustomProperties["collision_domain"].Definition, Is.EqualTo("collision_domain"));
        }

        [Test]
        public void EngineRootResolvesAgainstTheConfigFolder()
        {
            var config = SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));
            string expected = Path.GetFullPath(Path.Combine(Fixtures.ConfigFolder, "Unity-Project"));
            Assert.That(config.ResolveEngineRoot(), Is.EqualTo(expected));
        }

        [Test]
        public void DocumentIsACopyOfTheFile()
        {
            var config = SceneLinkConfigLoader.Parse(Fixtures.Text("minimal.json"));
            var document = config.CloneDocument();
            document["project"]["name"] = "Edited";
            Assert.That((string)config.CloneDocument()["project"]["name"], Is.EqualTo("Minimal"));
            Assert.That(document.ContainsKey("conventions"), Is.False, "defaults are not written into the document");
        }
    }
}
