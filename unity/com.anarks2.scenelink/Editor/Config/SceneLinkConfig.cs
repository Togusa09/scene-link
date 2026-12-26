using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json.Linq;

namespace SceneLink.Editor
{
    /// <summary>
    /// A validated <c>scenelink.config.json</c>: typed, read-only views with the schema's
    /// defaults filled in. Key order is the order in the file. <see cref="CloneDocument"/> gives the
    /// JSON as written, without defaults. Get one from <see cref="SceneLinkConfigLoader"/>.
    /// </summary>
    public sealed class SceneLinkConfig
    {
        internal SceneLinkConfig(JObject document, string sourcePath)
        {
            this.document = (JObject)document.DeepClone();
            SourcePath = sourcePath ?? string.Empty;

            SchemaVersion = (string)document["schemaVersion"];
            var project = (JObject)document["project"];
            ProjectName = (string)project["name"];
            Engine = (string)project["engine"];
            EngineRoot = (string)project["engineRoot"] ?? ".";

            var metadata = document["metadata"] as JObject ?? new JObject();
            PropertyPrefix = (string)metadata["propertyPrefix"] ?? SceneLinkConfigValidator.DefaultPropertyPrefix;
            LegacyPrefixes = Strings(metadata["legacyPrefixes"]);
            Definitions = new KeyedList<MetadataDefinition>(
                Entries(metadata["definitions"]).Select(p => new MetadataDefinition(p.Name, (JObject)p.Value)));
            AssetTypes = new KeyedList<AssetType>(
                Entries(document["assetTypes"]).Select(p => new AssetType(p.Name, (JObject)p.Value)));
            GenericPart = new GenericPart(document["genericPart"] as JObject ?? new JObject());
            Conventions = new Conventions(document["conventions"] as JObject ?? new JObject());
            CustomProperties = new KeyedList<CustomProperty>(
                Entries(document["customProperties"]).Select(p => new CustomProperty(p.Name, (JObject)p.Value, PropertyPrefix)));
        }

        readonly JObject document;

        /// <summary>A copy of the config as written in the file, without defaults. Changing it changes nothing here.</summary>
        public JObject CloneDocument() => (JObject)document.DeepClone();

        /// <summary>The file this config was read from, or empty.</summary>
        public string SourcePath { get; }

        public string SchemaVersion { get; }
        public string ProjectName { get; }

        /// <summary>The engine the project targets (e.g. "unity"), or null.</summary>
        public string Engine { get; }

        /// <summary>The engine project folder, relative to the folder holding the config file. Default ".".</summary>
        public string EngineRoot { get; }

        public string PropertyPrefix { get; }
        public IReadOnlyList<string> LegacyPrefixes { get; }
        public KeyedList<MetadataDefinition> Definitions { get; }
        public KeyedList<AssetType> AssetTypes { get; }

        /// <summary>The built-in part kind for reusable parts without rules of their own.</summary>
        public GenericPart GenericPart { get; }

        public Conventions Conventions { get; }
        public KeyedList<CustomProperty> CustomProperties { get; }

        /// <summary>
        /// The full path of the engine project folder, or null when the config was not read from a file.
        /// </summary>
        public string ResolveEngineRoot()
        {
            if (string.IsNullOrEmpty(SourcePath))
                return null;
            string folder = Path.GetDirectoryName(Path.GetFullPath(SourcePath));
            return Path.GetFullPath(Path.Combine(folder ?? string.Empty, EngineRoot));
        }

        /// <summary>The placeholder names in a path template, in order.</summary>
        public static IReadOnlyList<string> Placeholders(string pathTemplate)
        {
            return SceneLinkConfigValidator.PlaceholderRegex.Matches(pathTemplate ?? string.Empty)
                .Cast<System.Text.RegularExpressions.Match>()
                .Select(m => m.Groups[1].Value)
                .ToList();
        }

        internal static IEnumerable<JProperty> Entries(JToken map)
        {
            return map is JObject obj ? obj.Properties() : Enumerable.Empty<JProperty>();
        }

        internal static IReadOnlyList<string> Strings(JToken array)
        {
            return array is JArray items ? items.Select(item => (string)item).ToList() : (IReadOnlyList<string>)Array.Empty<string>();
        }

        internal static IReadOnlyList<KeyValuePair<string, string>> Pairs(JToken map)
        {
            return Entries(map).Select(p => new KeyValuePair<string, string>(p.Name, (string)p.Value)).ToList();
        }
    }

    /// <summary>An item of a JSON map, keeping its key.</summary>
    public interface IKeyed
    {
        string Key { get; }
    }

    /// <summary>The entries of a JSON map, in file order, also looked up by key.</summary>
    public sealed class KeyedList<T> : IReadOnlyList<T> where T : IKeyed
    {
        readonly List<T> items;
        readonly Dictionary<string, T> byKey;

        internal KeyedList(IEnumerable<T> entries)
        {
            items = entries.ToList();
            byKey = items.ToDictionary(item => item.Key, StringComparer.Ordinal);
        }

        public int Count => items.Count;
        public T this[int index] => items[index];
        public T this[string key] => byKey[key];
        public IEnumerable<string> Keys => items.Select(item => item.Key);
        public bool Contains(string key) => key != null && byKey.ContainsKey(key);
        public bool TryGet(string key, out T value)
        {
            if (key != null && byKey.TryGetValue(key, out value))
                return true;
            value = default;
            return false;
        }

        public IEnumerator<T> GetEnumerator() => items.GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }

    /// <summary>An enumerated metadata field, e.g. faction.</summary>
    public sealed class MetadataDefinition : IKeyed
    {
        internal MetadataDefinition(string key, JObject json)
        {
            Key = key;
            Label = (string)json["label"];
            Description = (string)json["description"] ?? string.Empty;
            Values = SceneLinkConfig.Pairs(json["values"]);
            Aliases = SceneLinkConfig.Pairs(json["aliases"]);
            NameTokens = SceneLinkConfig.Pairs(json["nameTokens"]);
        }

        public string Key { get; }
        public string Label { get; }
        public string Description { get; }

        /// <summary>Value key to display name. The display name is what path templates receive.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Values { get; }

        /// <summary>Old value key to current value key.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Aliases { get; }

        /// <summary>Value key to object-name suffix.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> NameTokens { get; }

        /// <summary>
        /// The value key for <paramref name="keyOrAlias"/>: itself if it is a value, its target if
        /// it is an alias, otherwise null. Case-insensitive, as stored values may be lower case.
        /// </summary>
        public string ResolveValueKey(string keyOrAlias)
        {
            if (string.IsNullOrEmpty(keyOrAlias))
                return null;
            string upper = keyOrAlias.Trim().ToUpperInvariant();
            foreach (var value in Values)
            {
                if (value.Key == upper)
                    return value.Key;
            }
            foreach (var alias in Aliases)
            {
                if (alias.Key == upper)
                    return alias.Value;
            }
            return null;
        }

        /// <summary>The display name of a value key or alias, or null.</summary>
        public string GetDisplayName(string keyOrAlias)
        {
            string key = ResolveValueKey(keyOrAlias);
            return key == null ? null : Values.First(value => value.Key == key).Value;
        }
    }

    /// <summary>An asset type and, for bulk export, its part kinds.</summary>
    public sealed class AssetType : IKeyed
    {
        internal AssetType(string key, JObject json)
        {
            Key = key;
            Label = (string)json["label"];
            RequiredMetadata = SceneLinkConfig.Strings(json["requiredMetadata"]);
            ConditionalMetadata = SceneLinkConfig.Entries(json["conditionalMetadata"])
                .Select(p => new ConditionalField(p.Name, new Condition(p.Value["when"] as JObject)))
                .ToList();
            PathTemplate = (string)json["pathTemplate"];
            PathTemplateOverrides = PathTemplateOverride.Read(json["pathTemplateOverrides"]);
            FileNameTemplate = (string)json["fileNameTemplate"];
            RequiresPartKind = (bool?)json["requiresPartKind"] ?? false;
            PartKinds = new KeyedList<PartKind>(
                SceneLinkConfig.Entries(json["partKinds"]).Select(p => new PartKind(p.Name, (JObject)p.Value)));
            Assembly = json["assembly"] is JObject assembly ? new AssemblySettings(assembly) : null;
        }

        public string Key { get; }
        public string Label { get; }
        public IReadOnlyList<string> RequiredMetadata { get; }
        public IReadOnlyList<ConditionalField> ConditionalMetadata { get; }

        /// <summary>Output folder for single export, or null if the type exports only as part kinds.</summary>
        public string PathTemplate { get; }

        public IReadOnlyList<PathTemplateOverride> PathTemplateOverrides { get; }

        /// <summary>
        /// The file name the Blender add-on gives an export, or null. Assembly recognises part files
        /// by it (<see cref="PartFileNames"/>).
        /// </summary>
        public string FileNameTemplate { get; }

        public bool RequiresPartKind { get; }
        public KeyedList<PartKind> PartKinds { get; }

        /// <summary>The engine-side assembly block, or null when the config has none.</summary>
        public AssemblySettings Assembly { get; }
    }

    /// <summary>A bulk-export part kind of an asset type.</summary>
    public sealed class PartKind : IKeyed
    {
        internal PartKind(string key, JObject json)
        {
            Key = key;
            Label = (string)json["label"] ?? key;
            CollectionPath = (string)json["collectionPath"];
            PathTemplate = (string)json["pathTemplate"];
            PathTemplateOverrides = PathTemplateOverride.Read(json["pathTemplateOverrides"]);
            FileNameTemplate = (string)json["fileNameTemplate"];
            RequiresSection = (bool?)json["requiresSection"] ?? false;
            ExportChildren = (bool?)json["exportChildren"] ?? false;
            IncludeLooseObjects = (bool?)json["includeLooseObjects"] ?? false;
        }

        public string Key { get; }

        /// <summary>The label, or the key when the config has none.</summary>
        public string Label { get; }

        public string CollectionPath { get; }
        public string PathTemplate { get; }
        public IReadOnlyList<PathTemplateOverride> PathTemplateOverrides { get; }

        /// <summary>The part kind's file-name template, in place of its asset type's, or null.</summary>
        public string FileNameTemplate { get; }

        public bool RequiresSection { get; }
        public bool ExportChildren { get; }

        /// <summary>With <see cref="ExportChildren"/>, objects linked directly to the collection are one more export.</summary>
        public bool IncludeLooseObjects { get; }
    }

    /// <summary>
    /// The built-in Generic part kind (<c>genericPart</c>): reusable parts, such as detail greebles, that any
    /// scene can export without metadata. Each file is named after its collection.
    /// </summary>
    public sealed class GenericPart
    {
        public const string DefaultFolder = "Assets/Models/Generic";

        internal GenericPart(JObject json)
        {
            Enabled = (bool?)json["enabled"] ?? true;
            Label = (string)json["label"] ?? "Generic";
            Folder = (string)json["folder"] ?? DefaultFolder;
        }

        public bool Enabled { get; }
        public string Label { get; }

        /// <summary>The folder the files are exported to, relative to the engine project.</summary>
        public string Folder { get; }
    }

    /// <summary>Matches when every listed metadata field has the given value key.</summary>
    public sealed class Condition
    {
        internal Condition(JObject json)
        {
            Fields = SceneLinkConfig.Pairs(json);
        }

        /// <summary>Metadata definition key to required value key.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Fields { get; }
    }

    /// <summary>A field that is required only when <see cref="When"/> holds.</summary>
    public sealed class ConditionalField
    {
        internal ConditionalField(string field, Condition when)
        {
            Field = field;
            When = when;
        }

        public string Field { get; }
        public Condition When { get; }
    }

    /// <summary>An alternative path template, used when its condition holds and its placeholders are filled.</summary>
    public sealed class PathTemplateOverride
    {
        PathTemplateOverride(JObject json)
        {
            When = new Condition((JObject)json["when"]);
            PathTemplate = (string)json["pathTemplate"];
        }

        public Condition When { get; }
        public string PathTemplate { get; }

        internal static IReadOnlyList<PathTemplateOverride> Read(JToken array)
        {
            return array is JArray items
                ? items.Select(item => new PathTemplateOverride((JObject)item)).ToList()
                : (IReadOnlyList<PathTemplateOverride>)Array.Empty<PathTemplateOverride>();
        }
    }

    /// <summary>Engine-side part prefabs, and their assembly at prefab markers.</summary>
    public sealed class AssemblySettings
    {
        internal AssemblySettings(JObject json)
        {
            Enabled = (bool?)json["enabled"] ?? true;
            CombinedPrefab = (bool?)json["combinedPrefab"] ?? true;
            ModulePrefix = (string)json["modulePrefix"];
        }

        public bool Enabled { get; }

        /// <summary>Whether an asset also gets the prefab that holds its parts together, or only a prefab per part.</summary>
        public bool CombinedPrefab { get; }

        /// <summary>Parts whose token starts with this are placed only at markers. Null when not set.</summary>
        public string ModulePrefix { get; }
    }

    /// <summary>An FBX custom property the engine side receives.</summary>
    public sealed class CustomProperty : IKeyed
    {
        internal CustomProperty(string key, JObject json, string propertyPrefix)
        {
            Key = key;
            Definition = (string)json["definition"];
            Description = (string)json["description"] ?? string.Empty;
            FullKey = propertyPrefix + key;
        }

        public string Key { get; }

        /// <summary>The metadata definition listing allowed values, or null for free text.</summary>
        public string Definition { get; }

        public string Description { get; }

        /// <summary>The key as written to FBX files: the property prefix plus <see cref="Key"/>.</summary>
        public string FullKey { get; }
    }

    /// <summary>Naming conventions shared by Blender and the engine, with the schema's defaults.</summary>
    public sealed class Conventions
    {
        public const string DefaultPrefabMarkerPrefix = "Prefab_";
        public const string DefaultPinMarkerPrefix = "Pin_";
        public const string DefaultUpAxis = "Z";

        internal Conventions(JObject json)
        {
            PrefabMarkerPrefix = (string)json["prefabMarkerPrefix"] ?? DefaultPrefabMarkerPrefix;
            PinMarkerPrefix = (string)json["pinMarkerPrefix"] ?? DefaultPinMarkerPrefix;
            var colliders = json["colliders"] as JObject ?? new JObject();
            MeshColliderPrefixes = Prefixes(colliders["mesh"], "UCX_", "MCDCX_");
            BoxColliderPrefixes = Prefixes(colliders["box"], "UBX_");
            SphereColliderPrefixes = Prefixes(colliders["sphere"], "USP_");
            CapsuleColliderPrefixes = Prefixes(colliders["capsule"], "UCP_");
            var suffixes = json["textureSuffixes"] as JObject ?? new JObject();
            AlbedoSuffix = (string)suffixes["albedo"] ?? "_Albedo";
            NormalSuffix = (string)suffixes["normal"] ?? "_Normal";
            MaskSuffix = (string)suffixes["mask"] ?? "_Mask";
            UpAxis = (string)json["upAxis"] ?? DefaultUpAxis;
        }

        public string PrefabMarkerPrefix { get; }
        public string PinMarkerPrefix { get; }
        public IReadOnlyList<string> MeshColliderPrefixes { get; }
        public IReadOnlyList<string> BoxColliderPrefixes { get; }
        public IReadOnlyList<string> SphereColliderPrefixes { get; }
        public IReadOnlyList<string> CapsuleColliderPrefixes { get; }
        public string AlbedoSuffix { get; }
        public string NormalSuffix { get; }
        public string MaskSuffix { get; }

        /// <summary>Up axis of exported files: X, Y, Z, -X, -Y or -Z.</summary>
        public string UpAxis { get; }

        static IReadOnlyList<string> Prefixes(JToken value, params string[] defaults)
        {
            return value is JArray ? SceneLinkConfig.Strings(value) : defaults;
        }
    }
}
