using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    public class ConfigEditSessionTests
    {
        string tempFolder;
        string path;

        [SetUp]
        public void SetUp()
        {
            tempFolder = Path.Combine(Path.GetTempPath(), "SceneLinkTests_" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempFolder);
            path = Path.Combine(tempFolder, SceneLinkConfigLoader.ConfigFileName);
            File.Copy(Fixtures.PathOf("space1.json"), path);
        }

        [TearDown]
        public void TearDown()
        {
            ConfigEditSession.For(path).Revert(); // Drops stored edits.
            ConfigEditSession.ForgetSessions();
            SceneLinkConfigLoader.ClearCache();
            Directory.Delete(tempFolder, true);
        }

        static ConfigSchema SchemaOf(params string[] names)
        {
            return names.Aggregate(ConfigSchema.Root, (schema, name) => schema.Kind == ConfigNodeKind.Map ? schema.Items : schema.Properties[name]);
        }

        static string[] Keys(JToken map) => ((JObject)map).Properties().Select(p => p.Name).ToArray();

        void SetProjectName(ConfigEditSession session, string name)
        {
            session.Set((JObject)session.Document["project"], SchemaOf("project"), "name", name);
        }

        [Test]
        public void SavedFormatIsTheBlenderSidesFormat()
        {
            Assert.That(ConfigEditSession.ToJson(Fixtures.Json("saved-format.json")), Is.EqualTo(Fixtures.Text("saved-format.json")));
        }

        [Test]
        public void SaveWritesTheEditsAndNothingElse()
        {
            var session = ConfigEditSession.For(path);
            Assert.That(session.IsDirty, Is.False);
            SetProjectName(session, "Renamed é");
            Assert.That(session.IsDirty, Is.True);
            Assert.That(SceneLinkConfigLoader.Load(path).ProjectName, Is.EqualTo("Space1"), "not written before saving");

            Assert.That(session.Save(), Is.EqualTo(ConfigSaveResult.Saved));
            Assert.That(session.IsDirty, Is.False);
            Assert.That(SceneLinkConfigLoader.Load(path).ProjectName, Is.EqualTo("Renamed é"));

            var expected = Fixtures.Json("space1.json");
            expected["project"]["name"] = "Renamed é";
            Assert.That(File.ReadAllBytes(path), Is.EqualTo(new System.Text.UTF8Encoding(false).GetBytes(ConfigEditSession.ToJson(expected))));
        }

        [Test]
        public void UndoingAnEditByHandIsNotDirty()
        {
            var session = ConfigEditSession.For(path);
            SetProjectName(session, "Other");
            SetProjectName(session, "Space1");
            Assert.That(session.IsDirty, Is.False);
        }

        [Test]
        public void InvalidEditsAreReportedAndNotSaved()
        {
            string before = File.ReadAllText(path);
            var session = ConfigEditSession.For(path);
            session.Set((JObject)session.Document["assetTypes"]["SPACECRAFT"], SchemaOf("assetTypes", "SPACECRAFT"), "pathTemplate", "Assets/{ship}");
            Assert.That(session.Errors.Select(e => e.Path), Is.EqualTo(new[] { "$.assetTypes.SPACECRAFT.pathTemplate" }));
            Assert.That(session.Save(), Is.EqualTo(ConfigSaveResult.Invalid));
            Assert.That(session.Save(overwrite: true), Is.EqualTo(ConfigSaveResult.Invalid));
            Assert.That(File.ReadAllText(path), Is.EqualTo(before));
        }

        [Test]
        public void AnInvalidFileCanBeRepaired()
        {
            File.Copy(Fixtures.PathOf("invalid-unknown-key.json"), path, true);
            var session = ConfigEditSession.For(path);
            session.RefreshFromDisk();
            var error = session.Errors.Single();
            string unknown = error.Path.Substring(error.Path.LastIndexOf('.') + 1);
            var owner = (JObject)session.Document.SelectToken(error.Path.Substring(0, error.Path.LastIndexOf('.')));
            session.RemoveEntry(owner, unknown);
            Assert.That(session.Errors, Is.Empty);
            Assert.That(session.Save(), Is.EqualTo(ConfigSaveResult.Saved));
            Assert.DoesNotThrow(() => SceneLinkConfigLoader.Load(path));
        }

        [Test]
        public void AFileThatIsNotJsonHasNoDocument()
        {
            File.WriteAllText(path, "{ oops");
            var session = ConfigEditSession.For(path);
            Assert.That(session.Document, Is.Null);
            StringAssert.StartsWith("invalid JSON", session.Errors.Single().Message);
            Assert.That(session.Save(overwrite: true), Is.EqualTo(ConfigSaveResult.Invalid));
            Assert.That(File.ReadAllText(path), Is.EqualTo("{ oops"));
        }

        [Test]
        public void SaveDoesNotOverwriteAChangeMadeElsewhere()
        {
            var session = ConfigEditSession.For(path);
            SetProjectName(session, "Mine");
            File.WriteAllText(path, Fixtures.Text("minimal.json"));

            session.RefreshFromDisk();
            Assert.That((string)session.Document["project"]["name"], Is.EqualTo("Mine"), "refreshing keeps unsaved edits");
            Assert.That(session.Save(), Is.EqualTo(ConfigSaveResult.ChangedOnDisk));
            Assert.That(File.ReadAllText(path), Is.EqualTo(Fixtures.Text("minimal.json")));
            Assert.That(session.IsDirty, Is.True);

            Assert.That(session.Save(overwrite: true), Is.EqualTo(ConfigSaveResult.Saved));
            Assert.That(SceneLinkConfigLoader.Load(path).ProjectName, Is.EqualTo("Mine"));
        }

        [Test]
        public void ADeletedFileCountsAsChanged()
        {
            var session = ConfigEditSession.For(path);
            SetProjectName(session, "Mine");
            File.Delete(path);
            Assert.That(session.Save(), Is.EqualTo(ConfigSaveResult.ChangedOnDisk));
            Assert.That(File.Exists(path), Is.False);
        }

        [Test]
        public void RefreshReadsAChangedFileWhenNothingIsUnsaved()
        {
            var session = ConfigEditSession.For(path);
            File.WriteAllText(path, Fixtures.Text("minimal.json"));
            session.RefreshFromDisk();
            Assert.That((string)session.Document["project"]["name"], Is.EqualTo("Minimal"));
            Assert.That(session.IsDirty, Is.False);
        }

        [Test]
        public void UnsavedEditsSurviveAScriptReload()
        {
            SetProjectName(ConfigEditSession.For(path), "Unsaved");
            Assert.That(ConfigEditSession.UnsavedPaths(), Does.Contain(Path.GetFullPath(path)));
            ConfigEditSession.ForgetSessions();

            var restored = ConfigEditSession.For(path);
            Assert.That(restored.IsDirty, Is.True);
            Assert.That((string)restored.Document["project"]["name"], Is.EqualTo("Unsaved"));

            restored.Revert();
            Assert.That(ConfigEditSession.UnsavedPaths(), Does.Not.Contain(Path.GetFullPath(path)));
            Assert.That((string)restored.Document["project"]["name"], Is.EqualTo("Space1"));
        }

        [Test]
        public void RenamingAndMovingKeepTheOtherEntriesInOrder()
        {
            var session = ConfigEditSession.For(path);
            var values = (JObject)session.Document["metadata"]["definitions"]["faction"]["values"];
            Assert.That(Keys(values), Is.EqualTo(new[] { "LEGACY", "ARES", "CORP" }));

            Assert.That(session.RenameEntry(values, "ARES", "MARS"), Is.True);
            Assert.That(Keys(values), Is.EqualTo(new[] { "LEGACY", "MARS", "CORP" }));
            Assert.That((string)values["MARS"], Is.EqualTo("Ares"));
            Assert.That(session.RenameEntry(values, "MARS", "CORP"), Is.False, "taken");
            Assert.That(session.RenameEntry(values, "MARS", ""), Is.False, "empty");

            session.MoveEntry(values, "CORP", -1);
            Assert.That(Keys(values), Is.EqualTo(new[] { "LEGACY", "CORP", "MARS" }));
            session.MoveEntry(values, "LEGACY", 1);
            Assert.That(Keys(values), Is.EqualTo(new[] { "CORP", "LEGACY", "MARS" }));
            session.MoveEntry(values, "MARS", 1);
            Assert.That(Keys(values), Is.EqualTo(new[] { "CORP", "LEGACY", "MARS" }), "already last");
        }

        [Test]
        public void RenamingAnObjectEntryKeepsItInTheDocument()
        {
            var session = ConfigEditSession.For(path);
            var types = (JObject)session.Document["assetTypes"];
            session.RenameEntry(types, "SPACECRAFT", "SHIP");
            session.Set((JObject)types["SHIP"], SchemaOf("assetTypes", "SHIP"), "label", "Ship");
            Assert.That((string)session.Document["assetTypes"]["SHIP"]["label"], Is.EqualTo("Ship"));
        }

        [Test]
        public void RenamingAUsedKeyReportsItsReferences()
        {
            var session = ConfigEditSession.For(path);
            session.RenameEntry((JObject)session.Document["metadata"]["definitions"], "faction", "team");
            Assert.That(session.Errors.Select(e => e.Message), Does.Contain("unknown placeholder {faction}"));
        }

        [Test]
        public void ItemsMove()
        {
            var session = ConfigEditSession.For(path);
            var required = (JArray)session.Document["assetTypes"]["SPACECRAFT"]["requiredMetadata"];
            var before = required.Select(item => (string)item).ToArray();
            session.MoveItem(required, 0, 1);
            Assert.That(required.Select(item => (string)item), Is.EqualTo(new[] { before[1], before[0] }.Concat(before.Skip(2))));
            session.RemoveItem(required, 0);
            Assert.That((string)required[0], Is.EqualTo(before[0]));
        }

        [Test]
        public void NewPropertiesGoInSchemaOrder()
        {
            var session = ConfigEditSession.For(path);
            var definition = (JObject)session.Document["metadata"]["definitions"]["standard"];
            session.Set(definition, null, "description", null);
            session.Set(definition, SchemaOf("metadata", "definitions", "standard"), "description", "Again");
            Assert.That(Keys(definition), Is.EqualTo(new[] { "label", "description", "values" }));
        }

        [Test]
        public void SchemaGivesKindsAndDefaults()
        {
            Assert.That(SchemaOf("assetTypes").Kind, Is.EqualTo(ConfigNodeKind.Map));
            Assert.That(SchemaOf("project").Kind, Is.EqualTo(ConfigNodeKind.Object));
            Assert.That(SchemaOf("conventions", "upAxis").Kind, Is.EqualTo(ConfigNodeKind.Enum));
            Assert.That((string)SchemaOf("conventions", "prefabMarkerPrefix").Default, Is.EqualTo("Prefab_"));
            Assert.That(SchemaOf("conventions", "colliders", "mesh").Default.Select(item => (string)item), Is.EqualTo(new[] { "UCX_", "MCDCX_" }));
            Assert.That(SchemaOf("assetTypes", "X", "requiresPartKind").Kind, Is.EqualTo(ConfigNodeKind.Boolean));
            Assert.That(ConfigSchema.Root.IsRequired("assetTypes"), Is.True);
            Assert.That(ConfigSchema.Root.IsRequired("metadata"), Is.False);
        }

        [Test]
        public void NewEntriesNeedOnlyTheirRulesFilledIn()
        {
            var session = ConfigEditSession.For(path);
            var types = (JObject)session.Document["assetTypes"];
            session.AddEntry(types, SchemaOf("assetTypes"));
            session.AddEntry(types, SchemaOf("assetTypes"));
            Assert.That(Keys(types).Reverse().Take(2), Is.EqualTo(new[] { "NEW_2", "NEW" }));
            Assert.That(session.Errors.Select(e => e.Path), Is.EqualTo(new[] { "$.assetTypes.NEW.pathTemplate", "$.assetTypes.NEW_2.pathTemplate" }));

            session.RemoveEntry(types, "NEW_2");
            session.Set((JObject)types["NEW"], SchemaOf("assetTypes", "NEW"), "pathTemplate", "Assets/New");
            Assert.That(session.Errors, Is.Empty);

            var definitions = (JObject)session.Document["metadata"]["definitions"];
            session.AddEntry(definitions, SchemaOf("metadata", "definitions"));
            Assert.That(session.Errors, Is.Empty);
            Assert.That(Keys(definitions["new"]["values"]), Is.EqualTo(new[] { "NEW" }));
        }
    }
}
