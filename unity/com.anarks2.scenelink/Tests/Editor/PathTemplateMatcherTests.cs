using System.Linq;
using Newtonsoft.Json.Linq;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    public class PathTemplateMatcherTests
    {
        static SceneLinkConfig Space1 => SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));

        /// <summary>
        /// Every file path that the add-on writes for space1.json (path-cases.json) is recognised as the
        /// asset type that wrote it, with the metadata's display names in the placeholders.
        /// </summary>
        [Test]
        public void MatchesEveryExportPathOfThePathCases()
        {
            var config = Space1;
            var matcher = new PathTemplateMatcher(config);
            int checkedCases = 0;

            foreach (JObject testCase in Fixtures.Json("path-cases.json")["cases"])
            {
                string expected = (string)testCase["expected"];
                if (expected == null || !expected.EndsWith(".fbx"))
                    continue;

                string id = (string)testCase["id"];
                string assetType = (string)testCase["assetType"];
                var matches = matcher.MatchAll(expected).Where(m => m.AssetType?.Key == assetType).ToList();
                Assert.That(matches, Is.Not.Empty, $"{id}: '{expected}' did not match {assetType}");

                var metadata = (JObject)testCase["metadata"];
                bool fieldsAgree = matches.Any(match => match.Fields.All(field =>
                {
                    if (!config.Definitions.TryGet(field.Key, out var definition))
                        return field.Value == (string)metadata[field.Key];
                    return field.Value == definition.GetDisplayName((string)metadata[field.Key]);
                }));
                Assert.That(fieldsAgree, $"{id}: no match of '{expected}' has the case's metadata");
                Assert.That(matches[0].Folder + "/" + System.IO.Path.GetFileName(expected), Is.EqualTo(expected), id);
                checkedCases++;
            }

            Assert.That(checkedCases, Is.GreaterThan(10));
        }

        [Test]
        public void GivesTheFieldsAndFolderOfASpacecraftPart()
        {
            var match = new PathTemplateMatcher(Space1)
                .Match("Assets/_Game/Spacecraft/Legacy/EscapePod/Models/Model_EscapePod_Hull.fbx");

            Assert.That(match, Is.Not.Null);
            Assert.That(match.AssetType.Key, Is.EqualTo("SPACECRAFT"));
            Assert.That(match.Folder, Is.EqualTo("Assets/_Game/Spacecraft/Legacy/EscapePod/Models"));
            Assert.That(match.GetField("faction"), Is.EqualTo("Legacy"));
            Assert.That(match.GetField("name"), Is.EqualTo("EscapePod"));
            Assert.That(match.GetField("role"), Is.Null);
        }

        [Test]
        public void AcceptsOneSubfolderBelowTheTemplateFolder()
        {
            var matcher = new PathTemplateMatcher(Space1);
            var match = matcher.Match("Assets/_Game/Spacecraft/Legacy/EscapePod/Models/Decks/Model_EscapePod_Deck_A.fbx");
            Assert.That(match, Is.Not.Null);
            Assert.That(match.Folder, Is.EqualTo("Assets/_Game/Spacecraft/Legacy/EscapePod/Models"));
            Assert.That(matcher.IsMatch("Assets/_Game/Spacecraft/Legacy/EscapePod/Models/A/B/Model_EscapePod_Deck_A.fbx"), Is.False);
        }

        [Test]
        public void IgnoresCaseAndBackslashes()
        {
            var match = new PathTemplateMatcher(Space1).Match(@"assets\_game\spacecraft\LEGACY\EscapePod\models\Model_EscapePod_Hull.FBX");
            Assert.That(match, Is.Not.Null);
            Assert.That(match.AssetType.Key, Is.EqualTo("SPACECRAFT"));
        }

        [TestCase("Assets/_Game/Spacecraft/Unknown/EscapePod/Models/Model_EscapePod_Hull.fbx", Description = "faction is not a display name")]
        [TestCase("Assets/_Game/Spacecraft/LEGACY_X/EscapePod/Models/Model_EscapePod_Hull.fbx", Description = "faction only prefixes a value")]
        [TestCase("Assets/_Game/Spacecraft/Legacy/EscapePod/Models/Model_EscapePod_Hull.obj", Description = "not an FBX file")]
        [TestCase("Assets/_Game/Spacecraft/Legacy/EscapePod/Models/", Description = "a folder")]
        [TestCase("Assets/Vendor/Models/Crate.fbx", Description = "outside every template")]
        [TestCase("Assets/_Game/Splicing/Factions/Legacy/Unknown/Models/Plug.fbx", Description = "role is not a display name")]
        public void RejectsPathsNoTemplateGives(string path)
        {
            Assert.That(new PathTemplateMatcher(Space1).Match(path), Is.Null);
        }

        [Test]
        public void UsesAnOverrideOnlyWhenItsConditionHolds()
        {
            var matcher = new PathTemplateMatcher(Space1);

            var corp = matcher.MatchAll("Assets/_Game/Splicing/Factions/Corp/SecureLink/Core/Models/Model_Plug_Corp_SecureLink_Core.fbx").First();
            Assert.That(corp.PathTemplate, Does.Contain("{standard}"));
            Assert.That(corp.GetField("standard"), Is.EqualTo("SecureLink"));

            // The CORP layout with a non-CORP faction: the override's condition fails, and the
            // base layout doesn't fit either.
            Assert.That(matcher.Match("Assets/_Game/Splicing/Factions/Legacy/SecureLink/Core/Models/Model_Plug.fbx"), Is.Null);
        }

        [Test]
        public void RepeatedPlaceholdersMustAgree()
        {
            var config = SceneLinkConfigLoader.Parse(@"{
                ""schemaVersion"": ""1.0"",
                ""project"": { ""name"": ""Repeat"" },
                ""assetTypes"": { ""PROP"": { ""label"": ""Prop"", ""pathTemplate"": ""Assets/{name}/Models/{name}"" } }
            }");
            var matcher = new PathTemplateMatcher(config);
            Assert.That(matcher.Match("Assets/Crate/Models/Crate/Crate.fbx")?.GetField("name"), Is.EqualTo("Crate"));
            Assert.That(matcher.Match("Assets/Crate/Models/Barrel/Crate.fbx"), Is.Null);
        }
    }
}
