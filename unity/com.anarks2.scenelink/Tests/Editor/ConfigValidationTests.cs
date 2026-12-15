using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using NUnit.Framework;

namespace SceneLink.Editor.Tests
{
    /// <summary>
    /// The validator against the shared fixtures: valid files load, each invalid file fails at its
    /// listed path and layer, and every mutation in validation-cases.json gets the same errors
    /// as the Python reference validator.
    /// </summary>
    public class ConfigValidationTests
    {
        [TestCase("minimal.json")]
        [TestCase("space1.json")]
        public void ValidFixtureLoads(string name)
        {
            var config = SceneLinkConfigLoader.Load(Fixtures.PathOf(name));
            Assert.That(config.AssetTypes.Count, Is.GreaterThan(0));
        }

        static IEnumerable<TestCaseData> InvalidCases()
        {
            var manifest = Fixtures.Json("invalid-cases.json");
            foreach (JObject entry in (JArray)manifest["cases"])
            {
                yield return new TestCaseData((string)entry["file"], (string)entry["layer"], (string)entry["errorPath"])
                    .SetName("InvalidFixture(" + (string)entry["file"] + ")");
            }
        }

        [TestCaseSource(nameof(InvalidCases))]
        public void InvalidFixtureReportsOneErrorInItsLayer(string file, string layer, string errorPath)
        {
            var data = Fixtures.Json(file);
            var structural = SceneLinkConfigValidator.ValidateStructure(data);
            if (layer == "schema")
            {
                Assert.That(structural.Select(e => e.Path), Is.EqualTo(new[] { errorPath }), string.Join("\n", structural));
            }
            else
            {
                Assert.That(structural, Is.Empty, string.Join("\n", structural));
                var semantic = SceneLinkConfigValidator.ValidateSemantics(data);
                Assert.That(semantic.Select(e => e.Path), Is.EqualTo(new[] { errorPath }), string.Join("\n", semantic));
            }

            var exception = Assert.Throws<SceneLinkConfigException>(() => SceneLinkConfigLoader.Load(Fixtures.PathOf(file)));
            Assert.That(exception.Errors.Select(e => e.Path), Is.EqualTo(new[] { errorPath }));
        }

        [Test]
        public void EveryInvalidFixtureIsInTheManifest()
        {
            var listed = ((JArray)Fixtures.Json("invalid-cases.json")["cases"]).Select(c => (string)c["file"]).OrderBy(f => f);
            var present = System.IO.Directory.GetFiles(Fixtures.ConfigFolder, "invalid-*.json")
                .Select(System.IO.Path.GetFileName)
                .Where(f => f != "invalid-cases.json")
                .OrderBy(f => f);
            Assert.That(present, Is.EqualTo(listed));
        }

        [Test]
        public void ErrorsMatchPythonValidatorOnEveryMutation()
        {
            var cases = (JArray)Fixtures.Json("validation-cases.json")["cases"];
            var bases = new Dictionary<string, JObject>();
            var disagreements = new List<string>();

            foreach (JObject entry in cases)
            {
                string baseName = (string)entry["base"];
                if (!bases.TryGetValue(baseName, out var document))
                    bases[baseName] = document = Fixtures.Json(baseName);

                var edit = (JObject)entry["edit"];
                var mutated = ApplyEdit(document, edit);
                var expected = ((JArray)entry["errorPaths"]).Select(p => (string)p).ToList();
                var actual = SceneLinkConfigValidator.Validate(mutated);
                if (!actual.Select(e => e.Path).SequenceEqual(expected))
                {
                    disagreements.Add(
                        $"{baseName} {edit.ToString(Newtonsoft.Json.Formatting.None)}\n" +
                        $"  expected: [{string.Join(", ", expected)}]\n  actual:   [{string.Join(", ", actual)}]");
                }
            }

            Assert.That(cases.Count, Is.GreaterThan(1000));
            Assert.That(disagreements, Is.Empty, $"{disagreements.Count} of {cases.Count} disagree:\n" + string.Join("\n", disagreements.Take(20)));
        }

        /// <summary>Applies one edit as tests/config_mutations.py defines it.</summary>
        static JToken ApplyEdit(JObject document, JObject edit)
        {
            var result = document.DeepClone();
            string op = (string)edit["op"];
            var path = ((JArray)edit["path"]).ToList();

            if (op == "appendCopy")
            {
                var array = (JArray)Walk(result, path);
                array.Add(array[0].DeepClone());
                return result;
            }

            var parent = Walk(result, path.Take(path.Count - 1));
            var last = path[path.Count - 1];
            switch (op)
            {
                case "remove":
                    if (last.Type == JTokenType.Integer)
                        ((JArray)parent).RemoveAt((int)last);
                    else
                        ((JObject)parent).Remove((string)last);
                    break;
                case "replace":
                case "add":
                    var value = edit["value"].DeepClone();
                    if (last.Type == JTokenType.Integer)
                        ((JArray)parent)[(int)last] = value;
                    else
                        ((JObject)parent)[(string)last] = value;
                    break;
                default:
                    Assert.Fail("unknown op " + op);
                    break;
            }
            return result;
        }

        static JToken Walk(JToken node, IEnumerable<JToken> steps)
        {
            foreach (var step in steps)
                node = step.Type == JTokenType.Integer ? node[(int)step] : node[(string)step];
            return node;
        }
    }
}
