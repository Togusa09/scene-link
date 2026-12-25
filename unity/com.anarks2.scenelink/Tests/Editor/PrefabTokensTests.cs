using System;
using System.Collections.Generic;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    /// <summary>Moved from Space1's SpacecraftNamingTests, with the prefixes now passed in from the config.</summary>
    public class PrefabTokensTests
    {
        static readonly PrefabTokens Tokens = new PrefabTokens("Prefab_", "Module_");

        [Test]
        public void MarkerName_WithCorrectPrefix_ResolvesToken()
        {
            Assert.IsTrue(Tokens.TryResolveMarkerToken("Prefab_Module_Airlock_Main", out string token));
            Assert.AreEqual("Module_Airlock_Main", token);
        }

        [Test]
        public void MarkerName_WithIndex_IgnoresIndexForToken()
        {
            Assert.IsTrue(Tokens.TryResolveMarkerToken("Prefab_Deck_01_Bridge_02", out string token));
            Assert.AreEqual("Deck_01_Bridge", token);
        }

        [Test]
        public void MarkerName_IgnoresCase_AndRejectsOtherNames()
        {
            Assert.IsTrue(Tokens.TryResolveMarkerToken("prefab_Hull", out string token));
            Assert.AreEqual("Hull", token);
            Assert.IsFalse(Tokens.TryResolveMarkerToken("Pin_Hull", out _));
            Assert.IsFalse(Tokens.TryResolveMarkerToken("Prefab_", out _));
            Assert.IsTrue(Tokens.IsMarker("PREFAB_Hull"));
            Assert.IsFalse(Tokens.IsMarker("Hull"));
        }

        [Test]
        public void MarkerPrefix_ComesFromTheConfig()
        {
            var tokens = new PrefabTokens("Spawn.", null);
            Assert.IsTrue(tokens.TryResolveMarkerToken("Spawn.Crate_3", out string token));
            Assert.AreEqual("Crate", token);
            Assert.IsFalse(tokens.TryResolveMarkerToken("SpawnXCrate", out _));
        }

        [TestCase("Model_Shared_Module_DockingPort_Standard", "Module_DockingPort_Standard")]
        [TestCase("Model_Module_DockingPort_Standard", "Module_DockingPort_Standard")]
        [TestCase("Model_EscapePod_Module_Airlock", "Module_Airlock")]
        [TestCase("Model_EscapePod_Hull", "Model_EscapePod_Hull")]
        [TestCase("  Hull  ", "Hull")]
        [TestCase("Module_Airlock", "Module_Airlock")]
        public void CanonicalizeMarkerToken_NormalizesModuleTokens(string raw, string expected)
        {
            Assert.AreEqual(expected, Tokens.CanonicalizeMarkerToken(raw));
        }

        [Test]
        public void WithoutModulePrefix_TokensAreOnlyTrimmed()
        {
            var tokens = new PrefabTokens("Prefab_", null);
            Assert.AreEqual("Model_Shared_Module_X", tokens.CanonicalizeMarkerToken("Model_Shared_Module_X"));
            Assert.AreEqual("DockingPort", tokens.CanonicalizeSharedToken("DockingPort"));
            Assert.IsFalse(tokens.IsModuleToken("Module_X", "Ship"));
        }

        [Test]
        public void CanonicalizeSharedToken_AddsModulePrefixWhenMissing()
        {
            Assert.AreEqual("Module_DockingPort_Standard", Tokens.CanonicalizeSharedToken("DockingPort_Standard"));
            Assert.AreEqual("Module_DockingPort_Standard", Tokens.CanonicalizeSharedToken("Model_Shared_Module_DockingPort_Standard"));
        }

        [Test]
        public void PartNames_GiveTokens()
        {
            Assert.AreEqual("Hull", PrefabTokens.TokenFromPartName("EscapePod", "Model_EscapePod_Hull"));
            Assert.AreEqual("Deck_Alpha", PrefabTokens.TokenFromPartName("EscapePod", "model_escapepod_Deck_Alpha"));
            Assert.IsNull(PrefabTokens.TokenFromPartName("EscapePod", "Model_EscapePod_"));
            Assert.IsNull(PrefabTokens.TokenFromPartName("EscapePod", "Model_Other_Hull"));
            Assert.IsTrue(Tokens.IsModuleToken("Module_Airlock", "EscapePod"));
            Assert.IsTrue(Tokens.IsModuleToken("Model_EscapePod_Module_Airlock", "EscapePod"));
            Assert.IsFalse(Tokens.IsModuleToken("Hull", "EscapePod"));
        }

        [Test]
        public void ResolvePrefabPath_PrefersAssetScope_WhenTokenExistsInBothScopes()
        {
            var asset = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                ["Module_DockingPort_Standard"] = "Assets/_Game/Spacecraft/EscapePod/Prefabs/Model_EscapePod_Module_DockingPort_Standard.prefab",
            };
            var shared = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                ["Module_DockingPort_Standard"] = "Assets/_Game/Spacecraft/Shared/Prefabs/Model_Shared_Module_DockingPort_Standard.prefab",
            };

            bool found = Tokens.TryResolvePrefabPath("Module_DockingPort_Standard", asset, shared,
                out string canonicalToken, out string resolvedPath, out PrefabLookupScope scope, out bool hasCollision);

            Assert.IsTrue(found);
            Assert.AreEqual("Module_DockingPort_Standard", canonicalToken);
            Assert.AreEqual(PrefabLookupScope.Asset, scope);
            Assert.IsTrue(hasCollision);
            Assert.AreEqual(asset["Module_DockingPort_Standard"], resolvedPath);
        }

        [Test]
        public void ResolvePrefabPath_FallsBackToSharedScope_WhenAssetMisses()
        {
            var asset = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            var shared = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                ["Module_DockingPort_Standard"] = "Assets/_Game/Spacecraft/Shared/Prefabs/Model_Shared_Module_DockingPort_Standard.prefab",
            };

            bool found = Tokens.TryResolvePrefabPath("Model_Shared_Module_DockingPort_Standard", asset, shared,
                out string canonicalToken, out string resolvedPath, out PrefabLookupScope scope, out bool hasCollision);

            Assert.IsTrue(found);
            Assert.AreEqual("Module_DockingPort_Standard", canonicalToken);
            Assert.AreEqual(PrefabLookupScope.Shared, scope);
            Assert.IsFalse(hasCollision);
            Assert.AreEqual(shared["Module_DockingPort_Standard"], resolvedPath);
        }

        [Test]
        public void ResolvePrefabPath_FailsForUnknownTokens()
        {
            var empty = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            Assert.IsFalse(Tokens.TryResolvePrefabPath("Hull", empty, empty, out _, out _, out PrefabLookupScope scope, out _));
            Assert.AreEqual(PrefabLookupScope.None, scope);
        }
    }
}
