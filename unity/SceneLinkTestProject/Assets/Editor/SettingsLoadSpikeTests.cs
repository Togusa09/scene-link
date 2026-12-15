using System.IO;
using System.Linq;
using NUnit.Framework;

namespace SceneLink.TestProject
{
    /// <summary>
    /// The spike's verdict: the last import of each model found the settings asset and its config.
    /// Meaningful on a clean Library/ (CI, or after deleting it), where the model and the settings
    /// asset are imported in the same pass.
    /// </summary>
    public class SettingsLoadSpikeTests
    {
        [Test]
        public void ModelImportLoadsSettingsAndConfig()
        {
            if (!File.Exists(SettingsLoadSpike.RecordPath))
                Assert.Inconclusive("No model import was recorded in this Library/. Delete Library/ and run again.");

            var records = File.ReadAllLines(SettingsLoadSpike.RecordPath)
                .Select(line => line.Split('\t'))
                .Where(fields => fields.Length == 3)
                .ToList();
            var history = string.Join("\n", records.Select(r => string.Join("  ", r)));

            var lastPerAsset = records.GroupBy(r => r[1]).Select(g => g.Last()).ToList();
            Assert.That(lastPerAsset, Is.Not.Empty, history);
            foreach (var record in lastPerAsset)
                Assert.That(record[2], Does.StartWith("ok "), history);
            Assert.That(records.Where(r => r[2].StartsWith("failed")), Is.Empty, history);
        }
    }
}
