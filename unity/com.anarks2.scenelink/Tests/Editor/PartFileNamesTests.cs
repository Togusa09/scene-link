using System;
using System.Collections.Generic;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    public class PartFileNamesTests
    {
        static SceneLinkConfig Space1 => SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));

        /// <summary>An asset type KIT with the given fileNameTemplate and part kinds PANEL ("Wall Panel") and any others.</summary>
        static PartFileNames Kit(string typeTemplate, string panelTemplate = null, string otherKinds = "")
        {
            string Template(string value) => value == null ? "" : $@", ""fileNameTemplate"": ""{value}""";
            var config = SceneLinkConfigLoader.Parse($@"{{
                ""schemaVersion"": ""1.0"",
                ""project"": {{ ""name"": ""Kits"" }},
                ""metadata"": {{ ""definitions"": {{ ""faction"": {{ ""label"": ""Faction"", ""values"": {{ ""RED"": ""Red Sun"", ""BLUE"": ""Blue"" }} }} }} }},
                ""assetTypes"": {{ ""KIT"": {{
                    ""label"": ""Kit""{Template(typeTemplate)},
                    ""partKinds"": {{
                        ""PANEL"": {{ ""label"": ""Wall Panel"", ""collectionPath"": ""90_Export"", ""pathTemplate"": ""Assets/Kits/{{name}}/Models""{Template(panelTemplate)} }}
                        {otherKinds}
                    }}
                }} }}
            }}");
            return new PartFileNames(config, config.AssetTypes["KIT"]);
        }

        [TestCase("Model_EscapePod_Hull", "Hull")]
        [TestCase("model_escapepod_Deck_01_Bridge", "Deck_01_Bridge")]
        [TestCase("Model_EscapePod_Module_DockingPort_Standard", "Module_DockingPort_Standard")]
        [TestCase("Model_EscapePod_Engine", "Engine", Description = "not a part kind of the config")]
        [TestCase("Model_EscapePod_", null)]
        [TestCase("Model_Other_Hull", null)]
        [TestCase("Hull", null)]
        [TestCase("", null)]
        public void Space1_GivesTheTokensOfTheFixedForm(string fileName, string expected)
        {
            var config = Space1;
            var names = new PartFileNames(config, config.AssetTypes["SPACECRAFT"]);
            Assert.That(names.TokenOf("EscapePod", fileName), Is.EqualTo(expected));
            Assert.That(PrefabTokens.TokenFromPartName("EscapePod", fileName), Is.EqualTo(expected), "as before templates were used");
        }

        [Test]
        public void TheTemplateDecidesTheForm()
        {
            var names = Kit("SM_{name}-{part}[_{faction}]");
            Assert.That(names.TokenOf("Crate", "SM_Crate-WallPanel"), Is.EqualTo("WallPanel"));
            Assert.That(names.TokenOf("Crate", "SM_Crate-WallPanel_RedSun"), Is.EqualTo("WallPanel"));
            Assert.That(names.TokenOf("Crate", "SM_Crate-WallPanel_Green"), Is.Null, "not a faction");
            Assert.That(names.TokenOf("Crate", "SM_Box-WallPanel"), Is.Null);
            Assert.That(names.Describe("Crate"), Is.EqualTo("SM_Crate-Wall Panel[_{faction}]"));
        }

        [Test]
        public void ThePartKindsTemplateReplacesTheAssetTypes()
        {
            var names = Kit("SM_{name}_{part}", "{part}_{section}_{name}");
            Assert.That(names.TokenOf("Crate", "WallPanel_Left_Crate"), Is.EqualTo("WallPanel_Left"));
            Assert.That(names.TokenOf("Crate", "SM_Crate_WallPanel"), Is.Null);
        }

        [Test]
        public void TheTokenRunsAcrossOptionalGroups()
        {
            var names = Kit("{name}[_{section}]_{part}");
            Assert.That(names.TokenOf("Crate", "Crate_Left_WallPanel"), Is.EqualTo("Left_WallPanel"));
            Assert.That(names.TokenOf("Crate", "Crate_WallPanel"), Is.EqualTo("WallPanel"));
        }

        [Test]
        public void TheShortestTokenWins()
        {
            var names = Kit("SM_{name}_{part}", null,
                @", ""ANY"": { ""collectionPath"": ""90_Export/Any"", ""pathTemplate"": ""Assets/Kits/{name}/Models"", ""fileNameTemplate"": ""{collection}"" }");
            Assert.That(names.TokenOf("Crate", "SM_Crate_WallPanel"), Is.EqualTo("WallPanel"));
            Assert.That(names.TokenOf("Crate", "Hinge"), Is.EqualTo("Hinge"));
        }

        [Test]
        public void WithoutATemplateTheWholeNameIsTheToken()
        {
            var names = Kit(null);
            Assert.That(names.TokenOf("Crate", "Hinge"), Is.EqualTo("Hinge"));
            Assert.That(names.TokenOf("Crate", "Model_Crate_Lid"), Is.EqualTo("Lid"), "the fixed form still works");
        }

        [Test]
        public void SpacesInTheAssetNameAreOptional()
        {
            var names = Kit("SM_{name}_{part}");
            Assert.That(names.TokenOf("Big Crate", "SM_BigCrate_WallPanel"), Is.EqualTo("WallPanel"));
            Assert.That(names.TokenOf("Big Crate", "SM_Big Crate_WallPanel"), Is.EqualTo("WallPanel"));
        }

        [Test]
        public void SharedPrefabsAreRecognisedByTheTemplate()
        {
            var names = Kit("SM_{name}_{part}", "SM_{name}_{part}_{section}");
            var tokens = new PrefabTokens("Prefab_", "WallPanel_", names);
            Assert.That(tokens.CanonicalizeSharedToken("SM_Shared_WallPanel_Left"), Is.EqualTo("WallPanel_Left"));
            Assert.That(tokens.CanonicalizeSharedToken("Left"), Is.EqualTo("WallPanel_Left"));
        }
    }

    public class GenericPartTests
    {
        static Dictionary<string, string> Lookup(params string[] tokens)
        {
            var lookup = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (string token in tokens)
                lookup[token] = token + " path";
            return lookup;
        }

        [TestCase("Vent", PrefabLookupScope.Generic, "Vent path")]
        [TestCase("Hull", PrefabLookupScope.Asset, "Hull path")]
        [TestCase("Airlock", PrefabLookupScope.Shared, "Module_Airlock path")]
        [TestCase("Bay", PrefabLookupScope.Asset, "Module_Bay path")]
        [TestCase("Module_Vent", PrefabLookupScope.None, null)]
        [TestCase("Missing", PrefabLookupScope.None, null)]
        public void MarkersFindGenericPartsAfterTheAssetsOwn(string marker, PrefabLookupScope expected, string expectedPath)
        {
            var tokens = new PrefabTokens("Prefab_", "Module_");
            bool found = tokens.TryResolvePrefabPath(marker, Lookup("Hull", "Module_Bay"), Lookup("Module_Airlock"),
                out _, out string path, out PrefabLookupScope scope, out _, Lookup("Vent", "Hull"));
            Assert.That(scope, Is.EqualTo(expected));
            Assert.That(path, Is.EqualTo(expectedPath));
            Assert.That(found, Is.EqualTo(expectedPath != null));
        }

        [Test]
        public void TheGenericFolderMatchesLast()
        {
            var matcher = new PathTemplateMatcher(SceneLinkConfigLoader.Parse(@"{
                ""schemaVersion"": ""1.0"",
                ""project"": { ""name"": ""P"" },
                ""assetTypes"": { ""PROP"": { ""label"": ""Prop"", ""pathTemplate"": ""Assets/Props"" } },
                ""genericPart"": { ""folder"": ""Assets/Props/Greebles"" }
            }"));
            Assert.That(matcher.Match("Assets/Props/Greebles/Vent.fbx").AssetType.Key, Is.EqualTo("PROP"), "one subfolder below its template");
            var nested = matcher.Match("Assets/Props/Greebles/Pipes/Elbow.fbx");
            Assert.That(nested.IsGeneric, Is.True);
            Assert.That(nested.PartKind, Is.Null);
            Assert.That(AssemblyTarget.From(nested), Is.Null);
        }

        [Test]
        public void ItHasDefaultsAndCanBeTurnedOff()
        {
            const string Config = @"{ ""schemaVersion"": ""1.0"", ""project"": { ""name"": ""P"" },
                ""assetTypes"": { ""PROP"": { ""label"": ""Prop"", ""pathTemplate"": ""Assets/Props"" } }";
            var config = SceneLinkConfigLoader.Parse(Config + "}");
            Assert.That(config.GenericPart.Enabled, Is.True);
            Assert.That(new PathTemplateMatcher(config).IsMatch("Assets/Models/Generic/Vent.fbx"), Is.True);
            config = SceneLinkConfigLoader.Parse(Config + @", ""genericPart"": { ""enabled"": false } }");
            Assert.That(new PathTemplateMatcher(config).IsMatch("Assets/Models/Generic/Vent.fbx"), Is.False);
        }
    }
}
