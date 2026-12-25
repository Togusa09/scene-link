using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace SceneLink.Editor
{
    /// <summary>An imported file's path, matched to the asset type whose path template produced it.</summary>
    public sealed class PathTemplateMatch
    {
        internal PathTemplateMatch(AssetType assetType, PartKind partKind, string pathTemplate, string folder, IReadOnlyDictionary<string, string> fields)
        {
            AssetType = assetType;
            PartKind = partKind;
            PathTemplate = pathTemplate;
            Folder = folder;
            Fields = fields;
        }

        /// <summary>The asset type whose template matched, or null for a Generic part (<see cref="IsGeneric"/>).</summary>
        public AssetType AssetType { get; }

        /// <summary>Whether the file is in the folder of Generic parts (<see cref="GenericPart"/>), which belong to no asset type.</summary>
        public bool IsGeneric => AssetType == null;

        /// <summary>The part kind whose template matched, or null for the asset type's own template or a Generic part.</summary>
        public PartKind PartKind { get; }

        /// <summary>The template that matched.</summary>
        public string PathTemplate { get; }

        /// <summary>The template's folder as it appears in the path, e.g. <c>Assets/_Game/Spacecraft/Ares/Shuttle/Models</c>.</summary>
        public string Folder { get; }

        /// <summary>
        /// Placeholder name to the text in the path: the display name for a metadata definition
        /// (<c>Ares</c>), the text itself for <c>{name}</c> and <c>{section}</c>.
        /// </summary>
        public IReadOnlyDictionary<string, string> Fields { get; }

        /// <summary>The value of a placeholder, or null when the template has none of that name.</summary>
        public string GetField(string key) => key != null && Fields.TryGetValue(key, out var value) ? value : null;
    }

    /// <summary>
    /// Recognises files that the Blender add-on exported, by turning the config's path templates into
    /// patterns. Blender writes <c>&lt;template folder&gt;/&lt;file&gt;.fbx</c>; a match also accepts one
    /// subfolder between the two. Placeholders of metadata definitions match only the definition's
    /// display names; <c>{name}</c> and <c>{section}</c> match any single folder name. Matching
    /// ignores case, as asset paths do on Windows and macOS.
    /// </summary>
    public sealed class PathTemplateMatcher
    {
        const string FolderGroup = "slFolder";
        const string FieldGroupPrefix = "sl_";

        sealed class Candidate
        {
            public AssetType AssetType;
            public PartKind PartKind;
            public string Template;
            public Condition When;
            public Regex Pattern;
            public IReadOnlyList<string> Placeholders;
        }

        readonly SceneLinkConfig config;
        readonly List<Candidate> candidates = new List<Candidate>();

        public PathTemplateMatcher(SceneLinkConfig config)
        {
            this.config = config ?? throw new ArgumentNullException(nameof(config));
            foreach (var assetType in config.AssetTypes)
            {
                AddTemplates(assetType, null, assetType.PathTemplate, assetType.PathTemplateOverrides);
                foreach (var partKind in assetType.PartKinds)
                    AddTemplates(assetType, partKind, partKind.PathTemplate, partKind.PathTemplateOverrides);
            }
            // Last: an asset type's template for the same folder says more about a file.
            if (config.GenericPart.Enabled)
                Add(null, null, config.GenericPart.Folder, null);
        }

        void AddTemplates(AssetType assetType, PartKind partKind, string template, IReadOnlyList<PathTemplateOverride> overrides)
        {
            // Overrides first: they are the more specific layouts.
            foreach (var templateOverride in overrides)
                Add(assetType, partKind, templateOverride.PathTemplate, templateOverride.When);
            if (!string.IsNullOrEmpty(template))
                Add(assetType, partKind, template, null);
        }

        void Add(AssetType assetType, PartKind partKind, string template, Condition when)
        {
            candidates.Add(new Candidate
            {
                AssetType = assetType,
                PartKind = partKind,
                Template = template,
                When = when,
                Pattern = BuildPattern(template),
                Placeholders = SceneLinkConfig.Placeholders(template),
            });
        }

        /// <summary>The first match for <paramref name="assetPath"/>, or null when no template produced it.</summary>
        public PathTemplateMatch Match(string assetPath) => MatchAll(assetPath).FirstOrDefault();

        /// <summary>Every template match for <paramref name="assetPath"/>, overrides before the templates they override, in config order, and the Generic folder last.</summary>
        public IEnumerable<PathTemplateMatch> MatchAll(string assetPath)
        {
            if (string.IsNullOrEmpty(assetPath))
                yield break;
            string path = assetPath.Replace('\\', '/');
            foreach (var candidate in candidates)
            {
                var match = candidate.Pattern.Match(path);
                if (!match.Success)
                    continue;
                var fields = new Dictionary<string, string>(StringComparer.Ordinal);
                foreach (string placeholder in candidate.Placeholders)
                    fields[placeholder] = match.Groups[FieldGroupPrefix + placeholder].Value;
                if (candidate.When != null && !ConditionHolds(candidate.When, fields))
                    continue;
                yield return new PathTemplateMatch(candidate.AssetType, candidate.PartKind, candidate.Template, match.Groups[FolderGroup].Value, fields);
            }
        }

        /// <summary>Whether <paramref name="assetPath"/> matches any template.</summary>
        public bool IsMatch(string assetPath) => Match(assetPath) != null;

        bool ConditionHolds(Condition when, IReadOnlyDictionary<string, string> fields)
        {
            foreach (var field in when.Fields)
            {
                if (!fields.TryGetValue(field.Key, out string text) || !config.Definitions.TryGet(field.Key, out var definition))
                    return false;
                string displayName = definition.GetDisplayName(field.Value);
                if (displayName == null || !string.Equals(displayName, text, StringComparison.OrdinalIgnoreCase))
                    return false;
            }
            return true;
        }

        Regex BuildPattern(string template)
        {
            var pattern = new StringBuilder("^(?<" + FolderGroup + ">");
            var seen = new HashSet<string>(StringComparer.Ordinal);
            int position = 0;
            foreach (Match placeholder in SceneLinkConfigValidator.PlaceholderRegex.Matches(template))
            {
                pattern.Append(Regex.Escape(template.Substring(position, placeholder.Index - position)));
                string key = placeholder.Groups[1].Value;
                string group = FieldGroupPrefix + key;
                if (!seen.Add(key))
                    pattern.Append(@"\k<").Append(group).Append('>');
                else
                    pattern.Append("(?<").Append(group).Append('>').Append(FieldPattern(key)).Append(')');
                position = placeholder.Index + placeholder.Length;
            }
            pattern.Append(Regex.Escape(template.Substring(position).TrimEnd('/')));
            pattern.Append(@")(?:/[^/]+)?/[^/]+\.fbx$");
            return new Regex(pattern.ToString(), RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        }

        string FieldPattern(string key)
        {
            if (config.Definitions.TryGet(key, out var definition) && definition.Values.Count > 0)
            {
                // Longest first, so a display name that prefixes another can't cut a match short.
                return string.Join("|", definition.Values
                    .Select(value => value.Value)
                    .OrderByDescending(name => name.Length)
                    .Select(Regex.Escape));
            }
            return "[^/]+";
        }
    }
}
