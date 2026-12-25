using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    public class ConfigLoaderTests
    {
        string tempFolder;

        [SetUp]
        public void SetUp()
        {
            tempFolder = Path.Combine(Path.GetTempPath(), "SceneLinkTests_" + System.Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempFolder);
            SceneLinkConfigLoader.ClearCache();
        }

        [TearDown]
        public void TearDown()
        {
            SceneLinkConfigLoader.ClearCache();
            if (Directory.Exists(tempFolder))
                Directory.Delete(tempFolder, true);
        }

        static ConfigError SingleError(string text)
        {
            var exception = Assert.Throws<SceneLinkConfigException>(() => SceneLinkConfigLoader.Parse(text, "test.json"));
            Assert.That(exception.Errors.Count, Is.EqualTo(1), exception.Message);
            return exception.Errors[0];
        }

        [Test]
        public void InvalidJsonReportsLine()
        {
            var error = SingleError("{\n  \"schemaVersion\": \"1.0\",\n  \"project\": oops\n}");
            Assert.That(error.Path, Is.EqualTo("$"));
            StringAssert.Contains("line 3", error.Message);
        }

        [Test]
        public void DuplicateKeysAreRejected()
        {
            var error = SingleError("{\"schemaVersion\": \"1.0\", \"schemaVersion\": \"1.0\"}");
            StringAssert.Contains("duplicate key 'schemaVersion'", error.Message);
        }

        [Test]
        public void CommentsAreRejected()
        {
            var error = SingleError(Fixtures.Text("minimal.json").Replace("\"project\"", "// note\n  \"project\""));
            StringAssert.Contains("comments are not allowed", error.Message);
        }

        [TestCase("{'schemaVersion': \"1.0\"}", TestName = "SingleQuotedKeysAreRejected")]
        [TestCase("{\"schemaVersion\": '1.0'}", TestName = "SingleQuotedStringsAreRejected")]
        [TestCase("{schemaVersion: \"1.0\"}", TestName = "UnquotedKeysAreRejected")]
        [TestCase("{\"schemaVersion\": NaN}", TestName = "NaNIsRejected")]
        [TestCase("{\"schemaVersion\": \"1.0\"} {}", TestName = "ExtraDataIsRejected")]
        [TestCase("{\"assetTypes\": [1, 2,]}", TestName = "TrailingCommasAreRejected")]
        public void NonStandardJsonIsRejected(string text)
        {
            var error = SingleError(text);
            Assert.That(error.Path, Is.EqualTo("$"));
            StringAssert.StartsWith("invalid JSON", error.Message);
        }

        [Test]
        public void DateLikeStringsStayStrings()
        {
            var text = Fixtures.Text("minimal.json").Replace("\"Minimal\"", "\"2026-12-16\"");
            var config = SceneLinkConfigLoader.Parse(text);
            Assert.That(config.ProjectName, Is.EqualTo("2026-12-16"));
        }

        [Test]
        public void MissingFileIsAnError()
        {
            var exception = Assert.Throws<SceneLinkConfigException>(() => SceneLinkConfigLoader.Load(Path.Combine(tempFolder, "missing.json")));
            StringAssert.Contains("cannot read file", exception.Errors[0].Message);
        }

        [Test]
        public void EmptyPathIsAnError()
        {
            Assert.Throws<SceneLinkConfigException>(() => SceneLinkConfigLoader.Load(" "));
        }

        [Test]
        public void RootMustBeObject()
        {
            Assert.That(
                SceneLinkConfigValidator.Validate(new JArray()),
                Is.EqualTo(new[] { new ConfigError("$", "must be an object, not array") }));
        }

        [Test]
        public void MessageListsEveryError()
        {
            var data = JObject.Parse("{\"schemaVersion\": \"1.0\", \"project\": {}, \"assetTypes\": {}}");
            var errors = SceneLinkConfigValidator.Validate(data);
            Assert.That(errors.Select(e => e.Path), Is.EqualTo(new[] { "$.project.name", "$.assetTypes" }));
            var text = new SceneLinkConfigException(errors, "cfg.json").Message;
            StringAssert.Contains("cfg.json", text);
            StringAssert.Contains("$.project.name: is required", text);
        }

        [Test]
        public void UnusualKeysUseBracketPaths()
        {
            var data = Fixtures.Json("minimal.json");
            data["assetTypes"]["GENERAL"]["my key"] = 1;
            data["assetTypes"]["GENERAL"]["\u00e9"] = 1;
            var errors = SceneLinkConfigValidator.ValidateStructure(data);
            Assert.That(errors.Select(e => e.Path), Is.EqualTo(new[]
            {
                "$.assetTypes.GENERAL[\"my key\"]",
                "$.assetTypes.GENERAL[\"\\u00e9\"]",
            }));
        }

        [Test]
        public void SemanticChecksWaitForValidStructure()
        {
            var data = Fixtures.Json("invalid-unknown-placeholder.json");
            data["project"] = "not an object";
            Assert.That(SceneLinkConfigValidator.Validate(data).Select(e => e.Path), Is.EqualTo(new[] { "$.project" }));
        }

        [TestCase("Assets/_Game/Models")]
        [TestCase("Assets/{faction}/{name}/Models")]
        [TestCase("Models")]
        [TestCase("Assets/v1.2/x")]
        public void AcceptsFolderTemplates(string template)
        {
            Assert.That(TemplateErrors(template), Is.Empty);
        }

        [TestCase("")]
        [TestCase("/Assets")]
        [TestCase("Assets/")]
        [TestCase("Assets//Models")]
        [TestCase("../Assets")]
        [TestCase("Assets/..")]
        [TestCase("Assets/../x")]
        [TestCase("./Assets")]
        [TestCase("C:/Assets")]
        [TestCase("Assets\\Models")]
        [TestCase("Assets/{Faction}")]
        [TestCase("Assets/{faction")]
        [TestCase("Assets/faction}")]
        [TestCase("Assets/{}")]
        public void RejectsUnsafeOrMalformedTemplates(string template)
        {
            Assert.That(TemplateErrors(template), Is.Not.Empty);
        }

        static System.Collections.Generic.List<ConfigError> TemplateErrors(string template)
        {
            var data = Fixtures.Json("minimal.json");
            data["assetTypes"]["GENERAL"]["pathTemplate"] = template;
            return SceneLinkConfigValidator.ValidateStructure(data);
        }

        [Test]
        public void LoadRereadsAChangedFile()
        {
            string path = Path.Combine(tempFolder, SceneLinkConfigLoader.ConfigFileName);
            File.WriteAllText(path, Fixtures.Text("minimal.json"));
            Assert.That(SceneLinkConfigLoader.Load(path).ProjectName, Is.EqualTo("Minimal"));
            Assert.That(SceneLinkConfigLoader.Load(path), Is.SameAs(SceneLinkConfigLoader.Load(path)));

            File.WriteAllText(path, Fixtures.Text("minimal.json").Replace("\"Minimal\"", "\"Changed name\""));
            File.SetLastWriteTimeUtc(path, File.GetLastWriteTimeUtc(path).AddSeconds(5));
            Assert.That(SceneLinkConfigLoader.Load(path).ProjectName, Is.EqualTo("Changed name"));
        }

        [Test]
        public void FindConfigFileSearchesParentFolders()
        {
            string nested = Path.Combine(tempFolder, "a", "b");
            Directory.CreateDirectory(nested);
            string path = Path.Combine(tempFolder, SceneLinkConfigLoader.ConfigFileName);
            File.WriteAllText(path, "{}");
            Assert.That(SceneLinkConfigLoader.FindConfigFile(nested), Is.EqualTo(Path.GetFullPath(path)));
        }
    }
}
