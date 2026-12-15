using System.IO;
using Newtonsoft.Json.Linq;
using UnityEditor.PackageManager;

namespace SceneLink.Editor.Tests
{
    /// <summary>
    /// The shared config fixtures. They are copies of the repository's <c>tests/fixtures/config/</c>,
    /// made by <c>build.ps1</c>; a pytest test fails if the copies drift.
    /// </summary>
    static class Fixtures
    {
        public static string ConfigFolder
        {
            get
            {
                var package = PackageInfo.FindForAssembly(typeof(Fixtures).Assembly);
                return Path.Combine(package.resolvedPath, "Tests", "Editor", "Fixtures", "config");
            }
        }

        public static string PathOf(string name) => Path.Combine(ConfigFolder, name);

        public static string Text(string name) => File.ReadAllText(PathOf(name));

        public static JObject Json(string name) => (JObject)SceneLinkConfigLoader.ParseJson(Text(name), name);
    }
}
