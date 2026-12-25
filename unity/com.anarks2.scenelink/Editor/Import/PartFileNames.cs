using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace SceneLink.Editor
{
    /// <summary>
    /// Finds the token in a part's file name, by the config's <c>fileNameTemplate</c>s: the text from the
    /// first to the last of <c>{part}</c>, <c>{section}</c> and <c>{collection}</c>. For
    /// <c>Model_{name}_{part}_{section}</c>, <c>Model_Shuttle_Deck_01_Bridge</c> has the token
    /// <c>Deck_01_Bridge</c>.
    /// </summary>
    /// <remarks>
    /// The Blender add-on names its prefab markers with the same rule (<c>part_token</c> in
    /// <c>scene_link/path_utils.py</c>), so change both together. When several part kinds' templates fit
    /// a name, the shortest token wins: <c>{collection}</c> fits any name. A name in the fixed form
    /// <c>Model_&lt;Name&gt;_&lt;Token&gt;</c> is recognised whatever the templates are.
    /// </remarks>
    public sealed class PartFileNames
    {
        const string TokenGroup = "slToken";
        const string NameGroup = "slName";
        const string AnyName = ".+?";

        static readonly string[] TokenFields = { "part", "section", "collection" };

        /// <summary>A template and the part kind it is for; null for the asset type's own export.</summary>
        readonly struct Source
        {
            public Source(string template, PartKind partKind)
            {
                Template = template;
                PartKind = partKind;
            }

            public string Template { get; }
            public PartKind PartKind { get; }
        }

        readonly SceneLinkConfig config;
        readonly List<Source> sources = new List<Source>();
        readonly bool hasPlainNames;
        readonly Dictionary<string, List<Regex>> patterns = new Dictionary<string, List<Regex>>(StringComparer.Ordinal);

        public PartFileNames(SceneLinkConfig config, AssetType assetType)
        {
            this.config = config ?? throw new ArgumentNullException(nameof(config));
            if (assetType == null)
                throw new ArgumentNullException(nameof(assetType));

            var all = assetType.PartKinds.Select(kind => new Source(kind.FileNameTemplate ?? assetType.FileNameTemplate, kind)).ToList();
            if (assetType.PathTemplate != null)
                all.Add(new Source(assetType.FileNameTemplate, null));
            foreach (var source in all)
            {
                // Without a template, a file is named after its collection, and that whole name is the token.
                if (string.IsNullOrEmpty(source.Template))
                    hasPlainNames = true;
                else
                    sources.Add(source);
            }
        }

        /// <summary>The token of one of <paramref name="assetName"/>'s part files or prefabs, or null when the name isn't one of its parts.</summary>
        public string TokenOf(string assetName, string partName)
        {
            if (string.IsNullOrWhiteSpace(partName))
                return null;
            return ShortestToken(assetName, partName)
                ?? PrefabTokens.TokenFromPartName(assetName, partName)
                ?? (hasPlainNames ? partName : null);
        }

        /// <summary>The token of a part file of any asset, by the templates only, or null.</summary>
        public string TokenOfAnyAsset(string partName) => string.IsNullOrWhiteSpace(partName) ? null : ShortestToken(null, partName);

        /// <summary>The file names that are recognised, for a message.</summary>
        public string Describe(string assetName)
        {
            return string.Join(", ", sources
                .Select(source => source.Template.Replace("{name}", assetName).Replace("{part}", source.PartKind?.Label ?? "{part}"))
                .Distinct()
                .DefaultIfEmpty($"Model_{assetName}_<Token>"));
        }

        string ShortestToken(string assetName, string partName)
        {
            string shortest = null;
            foreach (var pattern in PatternsFor(assetName))
            {
                var match = pattern.Match(partName);
                var captures = match.Groups[TokenGroup].Captures;
                if (!match.Success || captures.Count == 0)
                    continue;
                int start = captures.Cast<Capture>().Min(capture => capture.Index);
                int end = captures.Cast<Capture>().Max(capture => capture.Index + capture.Length);
                if (shortest == null || end - start < shortest.Length)
                    shortest = partName.Substring(start, end - start);
            }
            return shortest;
        }

        List<Regex> PatternsFor(string assetName)
        {
            string key = assetName ?? string.Empty;
            if (!patterns.TryGetValue(key, out var built))
            {
                string name = assetName == null ? null : NamePattern(assetName);
                built = sources.Select(source => new Regex(
                    "^" + BuildPattern(source, name) + "$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)).ToList();
                patterns[key] = built;
            }
            return built;
        }

        /// <summary>The add-on takes the spaces out of a name in a file name; a file named by hand may have them.</summary>
        static string NamePattern(string name) =>
            string.Join(" *", name.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries).Select(Regex.Escape));

        string BuildPattern(Source source, string namePattern)
        {
            var pattern = new StringBuilder();
            bool nameSeen = false;
            int position = 0;
            void Literal(int end)
            {
                foreach (char c in source.Template.Substring(position, end - position))
                    pattern.Append(c == '[' ? "(?:" : c == ']' ? ")?" : Regex.Escape(c.ToString()));
            }

            foreach (Match placeholder in SceneLinkConfigValidator.PlaceholderRegex.Matches(source.Template))
            {
                Literal(placeholder.Index);
                position = placeholder.Index + placeholder.Length;
                string field = placeholder.Groups[1].Value;
                if (Array.IndexOf(TokenFields, field) >= 0)
                {
                    string value = field == "part" && source.PartKind != null ? Regex.Escape(WithoutSpaces(source.PartKind.Label)) : ".+";
                    pattern.Append("(?<" + TokenGroup + ">" + value + ")");
                }
                else if (field != "name")
                    pattern.Append(ValuePattern(field));
                else if (nameSeen && namePattern == null)
                    pattern.Append(@"\k<" + NameGroup + ">");
                else
                    pattern.Append("(?<" + NameGroup + ">" + (namePattern ?? AnyName) + ")");
                nameSeen |= field == "name";
            }
            Literal(source.Template.Length);
            return pattern.ToString();
        }

        /// <summary>A metadata definition's display names, and its label, which stands for a value not filled in.</summary>
        string ValuePattern(string field)
        {
            if (!config.Definitions.TryGet(field, out var definition))
                return AnyName;
            var names = definition.Values.Select(value => value.Value).Append(definition.Label)
                .Select(WithoutSpaces)
                .Where(name => name.Length > 0)
                .OrderByDescending(name => name.Length)
                .Select(Regex.Escape);
            return "(?:" + string.Join("|", names) + ")";
        }

        static string WithoutSpaces(string text) => (text ?? string.Empty).Replace(" ", string.Empty);
    }
}
