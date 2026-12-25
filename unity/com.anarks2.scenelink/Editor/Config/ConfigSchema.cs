using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using Newtonsoft.Json.Linq;
using UnityEditor.PackageManager;

namespace SceneLink.Editor
{
    /// <summary>What a place in the config holds, which decides the control that edits it.</summary>
    enum ConfigNodeKind
    {
        String,
        Boolean,
        Number,
        Enum,
        Array,

        /// <summary>An object with fixed properties.</summary>
        Object,

        /// <summary>An object whose keys the project chooses, e.g. asset types.</summary>
        Map,
    }

    /// <summary>
    /// One node of the config's JSON Schema, with <c>$ref</c>s resolved: what the config editor needs to
    /// build controls and new entries. Validation stays in <see cref="SceneLinkConfigValidator"/>.
    /// </summary>
    sealed class ConfigSchema
    {
        static ConfigSchema root;

        readonly JObject document;
        readonly JObject json;
        Dictionary<string, ConfigSchema> properties;
        ConfigSchema items;

        ConfigSchema(JObject document, JObject json)
        {
            this.document = document;
            this.json = Resolve(document, json);
            Kind = KindOf(this.json);
        }

        /// <summary>The schema of a whole config, from the package's copy of <c>schema/scenelink.config.schema.json</c>.</summary>
        public static ConfigSchema Root
        {
            get
            {
                if (root == null)
                {
                    var package = PackageInfo.FindForAssembly(typeof(ConfigSchema).Assembly);
                    string path = Path.Combine(package.resolvedPath, "Editor", "Config", "Schema", "scenelink.config.schema.json");
                    var document = (JObject)SceneLinkConfigLoader.ParseJson(File.ReadAllText(path), path);
                    root = new ConfigSchema(document, document);
                }
                return root;
            }
        }

        public ConfigNodeKind Kind { get; }

        public bool IsScalar => Kind == ConfigNodeKind.String || Kind == ConfigNodeKind.Boolean || Kind == ConfigNodeKind.Number || Kind == ConfigNodeKind.Enum;

        public string Description => (string)json["description"] ?? string.Empty;

        /// <summary>The value a reader uses when the property is absent, or null when the schema gives none.</summary>
        public JToken Default => json["default"];

        /// <summary>How many items an array must have, or null when that is free.</summary>
        public int? FixedLength => json["minItems"] != null && (int?)json["minItems"] == (int?)json["maxItems"] ? (int?)json["minItems"] : null;

        public IReadOnlyList<string> EnumValues => SceneLinkConfig.Strings(json["enum"]);

        /// <summary>The fixed properties of an <see cref="ConfigNodeKind.Object"/>.</summary>
        public IReadOnlyDictionary<string, ConfigSchema> Properties =>
            properties ??= SceneLinkConfig.Entries(json["properties"]).ToDictionary(p => p.Name, p => new ConfigSchema(document, (JObject)p.Value));

        /// <summary>The names of <see cref="Properties"/>, in schema order.</summary>
        public IEnumerable<string> PropertyNames => SceneLinkConfig.Entries(json["properties"]).Select(p => p.Name);

        /// <summary>The schema of an array's items or a map's values.</summary>
        public ConfigSchema Items => items ??= new ConfigSchema(document, (JObject)(json["items"] ?? json["additionalProperties"]));

        public bool IsRequired(string property) => SceneLinkConfig.Strings(json["required"]).Contains(property);

        /// <summary>Whether <paramref name="value"/> has this node's JSON type, so its control can show it.</summary>
        public bool Accepts(JToken value)
        {
            switch (Kind)
            {
                case ConfigNodeKind.Boolean: return value.Type == JTokenType.Boolean;
                case ConfigNodeKind.Number: return value.Type == JTokenType.Integer || value.Type == JTokenType.Float;
                case ConfigNodeKind.Array: return value.Type == JTokenType.Array;
                case ConfigNodeKind.Object:
                case ConfigNodeKind.Map: return value.Type == JTokenType.Object;
                default: return value.Type == JTokenType.String;
            }
        }

        /// <summary>
        /// A starting value for a new entry: required properties only. Text that has rules stays empty,
        /// so validation points at what still needs filling in.
        /// </summary>
        public JToken CreateValue()
        {
            switch (Kind)
            {
                case ConfigNodeKind.Boolean: return new JValue(false);
                case ConfigNodeKind.Number: return new JValue(0);
                case ConfigNodeKind.Enum: return new JValue(EnumValues[0]);
                case ConfigNodeKind.Array: return new JArray(Enumerable.Range(0, FixedLength ?? 0).Select(_ => Items.CreateValue()));
                case ConfigNodeKind.Map:
                    var map = new JObject();
                    if ((int?)json["minProperties"] > 0)
                        map[NewKey(map)] = Items.CreateValue();
                    return map;
                case ConfigNodeKind.Object:
                    var needed = new HashSet<string>(SceneLinkConfig.Strings(json["required"]));
                    if (json["anyOf"] is JArray alternatives)
                        needed.UnionWith(SceneLinkConfig.Strings(alternatives[0]["required"]));
                    var created = new JObject();
                    foreach (string name in PropertyNames.Where(needed.Contains))
                        created[name] = Properties[name].CreateValue();
                    return created;
                default:
                    return new JValue((int?)json["minLength"] > 0 ? "New" : string.Empty);
            }
        }

        /// <summary>An unused key for a new entry of a <see cref="ConfigNodeKind.Map"/>, in the case its keys use.</summary>
        public string NewKey(JObject map)
        {
            string pattern = json["propertyNames"] is JObject names ? (string)Resolve(document, names)["pattern"] : null;
            string stem = pattern == null || Regex.IsMatch("NEW", pattern) ? "NEW" : "new";
            string key = stem;
            for (int number = 2; map.ContainsKey(key); number++)
                key = stem + "_" + number;
            return key;
        }

        static ConfigNodeKind KindOf(JObject json)
        {
            if (json["enum"] != null)
                return ConfigNodeKind.Enum;
            switch ((string)json["type"])
            {
                case "boolean": return ConfigNodeKind.Boolean;
                case "number":
                case "integer": return ConfigNodeKind.Number;
                case "array": return ConfigNodeKind.Array;
                case "object": return json["additionalProperties"] is JObject ? ConfigNodeKind.Map : ConfigNodeKind.Object;
                default: return ConfigNodeKind.String;
            }
        }

        /// <summary>Follows <c>$ref</c>; keywords beside the reference (description, default) win over the target's.</summary>
        static JObject Resolve(JObject document, JObject json)
        {
            string reference = (string)json["$ref"];
            if (reference == null)
                return json;
            var target = (JObject)document["$defs"][reference.Substring("#/$defs/".Length)];
            var merged = (JObject)Resolve(document, target).DeepClone();
            foreach (var property in json.Properties().Where(p => p.Name != "$ref"))
                merged[property.Name] = property.Value.DeepClone();
            return merged;
        }
    }
}
