using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Newtonsoft.Json.Linq;

namespace SceneLink.Editor
{
    /// <summary>
    /// Validates a parsed config in two layers, as the Python reference validator
    /// (<c>scene_link/project_config.py</c>) does:
    /// <list type="bullet">
    /// <item>structural checks, which mirror <c>schema/scenelink.config.schema.json</c> exactly;</item>
    /// <item>semantic checks, cross-references the schema can't express. They run only on a structurally valid config.</item>
    /// </list>
    /// Errors come in the same order and at the same JSON paths as the Python validator's.
    /// The fixture <c>validation-cases.json</c> holds the Python verdicts the tests replay.
    /// </summary>
    public static class SceneLinkConfigValidator
    {
        public static readonly IReadOnlyList<string> SupportedSchemaVersions = new[] { "1.0" };

        /// <summary>Built-in free-text fields: allowed in requiredMetadata and path templates, never as definitions.</summary>
        public static readonly IReadOnlyList<string> BuiltinFields = new[] { "name", "section" };

        /// <summary>
        /// Placeholders only file-name templates have: <c>{part}</c> is the part kind's label, <c>{collection}</c>
        /// the export collection's name. Never definitions either.
        /// </summary>
        public static readonly IReadOnlyList<string> FileNameFields = new[] { "part", "collection" };

        static readonly IReadOnlyList<string> ReservedDefinitionKeys = BuiltinFields.Concat(FileNameFields).ToArray();

        public const string DefaultPropertyPrefix = "scenelink_";

        internal static readonly Regex PlaceholderRegex = new Regex(@"\{([a-z][a-z0-9_]*)\}", RegexOptions.CultureInvariant);

        // Patterns: keep in step with the schema's $defs.
        const string ValueKey = @"^[A-Z][A-Z0-9_]*$";
        const string FieldKey = @"^[a-z][a-z0-9_]*$";
        const string PropertyPrefix = @"^[a-z][a-z0-9]*_$";
        const string NamePrefix = @"^[A-Za-z][A-Za-z0-9]*_$";
        const string NameSuffix = @"^_[A-Za-z0-9_]+$";
        const string Engine = @"^[a-z][a-z0-9_-]*$";
        const string EngineRoot = @"^(?![/\\])(?![A-Za-z]:)[^\\]+$";
        const string PathTemplate =
            @"^(?![/.])(?![A-Za-z]:)(?!.*//)(?!.*/$)(?!(?:.*/)?\.\.(?:/|$))" +
            @"(?:[^{}\\]|\{[a-z][a-z0-9_]*\})+$";
        const string CollectionPath = @"^[^/]+(?:/[^/]+)*$";
        const string FileNameTemplate =
            @"^(?:[A-Za-z0-9_-]|\{[a-z][a-z0-9_]*\}" +
            @"|\[(?:[A-Za-z0-9_-]|\{[a-z][a-z0-9_]*\})*\{[a-z][a-z0-9_]*\}(?:[A-Za-z0-9_-]|\{[a-z][a-z0-9_]*\})*\])+$";
        static readonly string[] UpAxes = { "X", "Y", "Z", "-X", "-Y", "-Z" };

        delegate void Checker(JToken value, string path, List<ConfigError> errors);

        /// <summary>Every problem with <paramref name="data"/>; an empty list means it is valid.</summary>
        public static List<ConfigError> Validate(JToken data)
        {
            var errors = ValidateStructure(data);
            return errors.Count > 0 ? errors : ValidateSemantics((JObject)data);
        }

        /// <summary>Checks <paramref name="data"/> against the rules of the JSON Schema, and nothing more.</summary>
        public static List<ConfigError> ValidateStructure(JToken data)
        {
            var errors = new List<ConfigError>();
            ConfigChecker(data, JsonPath.Root, errors);
            return errors;
        }

        // ------------------------------------------------------------------
        // Structural checks: one checker per schema $def
        // ------------------------------------------------------------------

        internal static string TypeName(JToken value)
        {
            switch (value?.Type ?? JTokenType.Null)
            {
                case JTokenType.Null:
                case JTokenType.Undefined:
                    return "null";
                case JTokenType.Boolean: return "boolean";
                case JTokenType.Integer:
                case JTokenType.Float:
                    return "number";
                case JTokenType.String: return "string";
                case JTokenType.Array: return "array";
                case JTokenType.Object: return "object";
                default: return value.Type.ToString().ToLowerInvariant();
            }
        }

        internal static string Repr(string value) => "'" + value.Replace("\\", "\\\\").Replace("'", "\\'") + "'";

        static Checker StringOf(string pattern = null, int minLength = 0, IEnumerable<string> exclude = null)
        {
            var regex = pattern == null ? null : new Regex(pattern, RegexOptions.CultureInvariant);
            var excluded = exclude?.ToArray() ?? System.Array.Empty<string>();
            return (value, path, errors) =>
            {
                if (value == null || value.Type != JTokenType.String)
                {
                    errors.Add(new ConfigError(path, $"must be a string, not {TypeName(value)}"));
                    return;
                }
                string text = (string)value;
                if (text.Length < minLength)
                    errors.Add(new ConfigError(path, "must not be empty"));
                else if (regex != null && !regex.IsMatch(text))
                    errors.Add(new ConfigError(path, $"{Repr(text)} does not match {pattern}"));
                if (excluded.Contains(text))
                    errors.Add(new ConfigError(path, $"{Repr(text)} is reserved"));
            };
        }

        static Checker StringEnum(params string[] allowed)
        {
            return (value, path, errors) =>
            {
                // JSON Schema enum compares by type as well as value.
                if (value == null || value.Type != JTokenType.String || !allowed.Contains((string)value))
                {
                    string choices = string.Join(", ", allowed.Select(JsonPath.Quote));
                    errors.Add(new ConfigError(path, $"must be one of {choices}"));
                }
            };
        }

        static void BooleanCheck(JToken value, string path, List<ConfigError> errors)
        {
            if (value == null || value.Type != JTokenType.Boolean)
                errors.Add(new ConfigError(path, $"must be a boolean, not {TypeName(value)}"));
        }

        static Checker ArrayOf(Checker items, bool unique = false)
        {
            return (value, path, errors) =>
            {
                if (!(value is JArray array))
                {
                    errors.Add(new ConfigError(path, $"must be an array, not {TypeName(value)}"));
                    return;
                }
                var seen = new List<JToken>();
                for (int index = 0; index < array.Count; index++)
                {
                    var item = array[index];
                    items(item, JsonPath.Child(path, index), errors);
                    if (unique)
                    {
                        if (seen.Any(other => JToken.DeepEquals(item, other)))
                            errors.Add(new ConfigError(JsonPath.Child(path, index), "duplicates an earlier item"));
                        seen.Add(item);
                    }
                }
            };
        }

        /// <summary>
        /// An object with fixed <paramref name="properties"/>, or a map checked by
        /// <paramref name="keys"/> and <paramref name="values"/>. Keys not in
        /// <paramref name="properties"/> are rejected unless <paramref name="values"/> is given.
        /// </summary>
        static Checker ObjectOf(
            Dictionary<string, Checker> properties = null,
            string[] required = null,
            Checker keys = null,
            Checker values = null,
            int minProperties = 0,
            string[][] anyOfRequired = null)
        {
            var fixedProperties = properties ?? new Dictionary<string, Checker>();
            var requiredNames = required ?? System.Array.Empty<string>();
            var anyOf = anyOfRequired ?? System.Array.Empty<string[]>();
            return (value, path, errors) =>
            {
                if (!(value is JObject obj))
                {
                    errors.Add(new ConfigError(path, $"must be an object, not {TypeName(value)}"));
                    return;
                }
                if (obj.Count < minProperties)
                    errors.Add(new ConfigError(path, $"must have at least {minProperties} entr{(minProperties == 1 ? "y" : "ies")}"));
                foreach (string name in requiredNames)
                {
                    if (!obj.ContainsKey(name))
                        errors.Add(new ConfigError(JsonPath.Child(path, name), "is required"));
                }
                if (anyOf.Length > 0 && !anyOf.Any(group => group.All(obj.ContainsKey)))
                {
                    string options = string.Join(" or ", anyOf.Select(group => string.Join("/", group)));
                    errors.Add(new ConfigError(path, $"must have {options}"));
                }
                foreach (var property in obj.Properties())
                {
                    string itemPath = JsonPath.Child(path, property.Name);
                    if (fixedProperties.TryGetValue(property.Name, out var checker))
                    {
                        checker(property.Value, itemPath, errors);
                    }
                    else if (values != null)
                    {
                        if (keys != null)
                        {
                            var keyErrors = new List<ConfigError>();
                            keys(new JValue(property.Name), itemPath, keyErrors);
                            errors.AddRange(keyErrors.Select(e => new ConfigError(e.Path, "key " + e.Message)));
                        }
                        values(property.Value, itemPath, errors);
                    }
                    else
                    {
                        errors.Add(new ConfigError(itemPath, "is not an allowed key"));
                    }
                }
            };
        }

        static readonly Checker Label = StringOf(minLength: 1);
        static readonly Checker ValueKeyCheck = StringOf(ValueKey);
        static readonly Checker DefinitionKeyCheck = StringOf(FieldKey, exclude: ReservedDefinitionKeys);
        static readonly Checker FieldKeyCheck = StringOf(FieldKey);
        static readonly Checker PropertyPrefixCheck = StringOf(PropertyPrefix);
        static readonly Checker NamePrefixCheck = StringOf(NamePrefix);
        static readonly Checker NamePrefixList = ArrayOf(NamePrefixCheck, unique: true);
        static readonly Checker NameSuffixCheck = StringOf(NameSuffix);
        static readonly Checker PathTemplateCheck = StringOf(PathTemplate);
        static readonly Checker CollectionPathCheck = StringOf(CollectionPath);
        static readonly Checker FileNameTemplateCheck = StringOf(FileNameTemplate);
        static readonly Checker Description = StringOf();

        static readonly Checker Condition = ObjectOf(keys: DefinitionKeyCheck, values: ValueKeyCheck, minProperties: 1);

        static readonly Checker PathTemplateOverrides = ArrayOf(ObjectOf(
            new Dictionary<string, Checker> { ["when"] = Condition, ["pathTemplate"] = PathTemplateCheck },
            required: new[] { "when", "pathTemplate" }));

        static readonly Checker MetadataDefinition = ObjectOf(
            new Dictionary<string, Checker>
            {
                ["label"] = Label,
                ["description"] = Description,
                ["values"] = ObjectOf(keys: ValueKeyCheck, values: Label, minProperties: 1),
                ["aliases"] = ObjectOf(keys: ValueKeyCheck, values: ValueKeyCheck),
                ["nameTokens"] = ObjectOf(keys: ValueKeyCheck, values: NameSuffixCheck),
            },
            required: new[] { "label", "values" });

        static readonly Checker PartKind = ObjectOf(
            new Dictionary<string, Checker>
            {
                ["label"] = Label,
                ["collectionPath"] = CollectionPathCheck,
                ["pathTemplate"] = PathTemplateCheck,
                ["pathTemplateOverrides"] = PathTemplateOverrides,
                ["fileNameTemplate"] = FileNameTemplateCheck,
                ["requiresSection"] = BooleanCheck,
                ["exportChildren"] = BooleanCheck,
                ["includeLooseObjects"] = BooleanCheck,
            },
            required: new[] { "collectionPath", "pathTemplate" });

        static readonly Checker AssetType = ObjectOf(
            new Dictionary<string, Checker>
            {
                ["label"] = Label,
                ["requiredMetadata"] = ArrayOf(FieldKeyCheck, unique: true),
                ["conditionalMetadata"] = ObjectOf(
                    keys: FieldKeyCheck,
                    values: ObjectOf(new Dictionary<string, Checker> { ["when"] = Condition }, required: new[] { "when" })),
                ["pathTemplate"] = PathTemplateCheck,
                ["pathTemplateOverrides"] = PathTemplateOverrides,
                ["fileNameTemplate"] = FileNameTemplateCheck,
                ["requiresPartKind"] = BooleanCheck,
                ["partKinds"] = ObjectOf(keys: ValueKeyCheck, values: PartKind, minProperties: 1),
                ["assembly"] = ObjectOf(new Dictionary<string, Checker> { ["enabled"] = BooleanCheck, ["modulePrefix"] = NamePrefixCheck }),
            },
            required: new[] { "label" },
            anyOfRequired: new[] { new[] { "pathTemplate" }, new[] { "partKinds" } });

        static readonly Checker CustomProperty = ObjectOf(new Dictionary<string, Checker>
        {
            ["definition"] = DefinitionKeyCheck,
            ["description"] = Description,
        });

        static readonly Checker ConfigChecker = ObjectOf(
            new Dictionary<string, Checker>
            {
                ["$schema"] = StringOf(),
                ["schemaVersion"] = StringEnum(SupportedSchemaVersions.ToArray()),
                ["project"] = ObjectOf(
                    new Dictionary<string, Checker>
                    {
                        ["name"] = Label,
                        ["engine"] = StringOf(Engine),
                        ["engineRoot"] = StringOf(EngineRoot),
                    },
                    required: new[] { "name" }),
                ["metadata"] = ObjectOf(new Dictionary<string, Checker>
                {
                    ["propertyPrefix"] = PropertyPrefixCheck,
                    ["legacyPrefixes"] = ArrayOf(PropertyPrefixCheck, unique: true),
                    ["definitions"] = ObjectOf(keys: DefinitionKeyCheck, values: MetadataDefinition),
                }),
                ["assetTypes"] = ObjectOf(keys: ValueKeyCheck, values: AssetType, minProperties: 1),
                ["conventions"] = ObjectOf(new Dictionary<string, Checker>
                {
                    ["prefabMarkerPrefix"] = NamePrefixCheck,
                    ["pinMarkerPrefix"] = NamePrefixCheck,
                    ["colliders"] = ObjectOf(new Dictionary<string, Checker>
                    {
                        ["mesh"] = NamePrefixList,
                        ["box"] = NamePrefixList,
                        ["sphere"] = NamePrefixList,
                        ["capsule"] = NamePrefixList,
                    }),
                    ["textureSuffixes"] = ObjectOf(new Dictionary<string, Checker>
                    {
                        ["albedo"] = NameSuffixCheck,
                        ["normal"] = NameSuffixCheck,
                        ["mask"] = NameSuffixCheck,
                    }),
                    ["upAxis"] = StringEnum(UpAxes),
                }),
                ["customProperties"] = ObjectOf(keys: DefinitionKeyCheck, values: CustomProperty),
            },
            required: new[] { "schemaVersion", "project", "assetTypes" });

        // ------------------------------------------------------------------
        // Semantic checks
        // ------------------------------------------------------------------

        /// <summary>Cross-reference checks. <paramref name="config"/> must be structurally valid.</summary>
        public static List<ConfigError> ValidateSemantics(JObject config)
        {
            var errors = new List<ConfigError>();
            var metadata = config["metadata"] as JObject ?? new JObject();
            var definitions = metadata["definitions"] as JObject ?? new JObject();
            var knownFields = new HashSet<string>(definitions.Properties().Select(p => p.Name).Concat(BuiltinFields));
            var fileNameFields = new HashSet<string>(knownFields.Concat(FileNameFields));

            string prefix = (string)metadata["propertyPrefix"] ?? DefaultPropertyPrefix;
            if (metadata["legacyPrefixes"] is JArray legacyPrefixes)
            {
                for (int index = 0; index < legacyPrefixes.Count; index++)
                {
                    string legacy = (string)legacyPrefixes[index];
                    if (legacy == prefix)
                        errors.Add(new ConfigError($"$.metadata.legacyPrefixes[{index}]", $"{Repr(legacy)} is also the propertyPrefix"));
                }
            }

            foreach (var definitionProperty in definitions.Properties())
            {
                string path = JsonPath.Child("$.metadata.definitions", definitionProperty.Name);
                var definition = (JObject)definitionProperty.Value;
                var values = (JObject)definition["values"];
                foreach (var alias in Entries(definition["aliases"]))
                {
                    string aliasPath = JsonPath.Child(JsonPath.Child(path, "aliases"), alias.Name);
                    string target = (string)alias.Value;
                    if (values.ContainsKey(alias.Name))
                        errors.Add(new ConfigError(aliasPath, $"alias {Repr(alias.Name)} is also a value key"));
                    if (!values.ContainsKey(target))
                        errors.Add(new ConfigError(aliasPath, $"refers to unknown value {Repr(target)}"));
                }
                foreach (var token in Entries(definition["nameTokens"]))
                {
                    if (!values.ContainsKey(token.Name))
                    {
                        errors.Add(new ConfigError(
                            JsonPath.Child(JsonPath.Child(path, "nameTokens"), token.Name),
                            $"{Repr(token.Name)} is not a value of {Repr(definitionProperty.Name)}"));
                    }
                }
            }

            void CheckCondition(JObject condition, string path)
            {
                foreach (var entry in condition.Properties())
                {
                    string fieldPath = JsonPath.Child(path, entry.Name);
                    string valueKey = (string)entry.Value;
                    if (!(definitions[entry.Name] is JObject definition))
                        errors.Add(new ConfigError(fieldPath, $"unknown metadata definition {Repr(entry.Name)}"));
                    else if (!((JObject)definition["values"]).ContainsKey(valueKey))
                        errors.Add(new ConfigError(fieldPath, $"{Repr(valueKey)} is not a value of {Repr(entry.Name)}"));
                }
            }

            void CheckTemplate(string template, string path, HashSet<string> fields = null)
            {
                foreach (Match match in PlaceholderRegex.Matches(template))
                {
                    string placeholder = match.Groups[1].Value;
                    if (!(fields ?? knownFields).Contains(placeholder))
                        errors.Add(new ConfigError(path, $"unknown placeholder {{{placeholder}}}"));
                }
            }

            void CheckTemplates(JObject owner, string path)
            {
                if (owner["pathTemplate"] != null)
                    CheckTemplate((string)owner["pathTemplate"], JsonPath.Child(path, "pathTemplate"));
                if (owner["pathTemplateOverrides"] is JArray overrides)
                {
                    for (int index = 0; index < overrides.Count; index++)
                    {
                        string overridePath = JsonPath.Child(JsonPath.Child(path, "pathTemplateOverrides"), index);
                        var entry = (JObject)overrides[index];
                        CheckCondition((JObject)entry["when"], JsonPath.Child(overridePath, "when"));
                        CheckTemplate((string)entry["pathTemplate"], JsonPath.Child(overridePath, "pathTemplate"));
                    }
                }
                if (owner["fileNameTemplate"] != null)
                    CheckTemplate((string)owner["fileNameTemplate"], JsonPath.Child(path, "fileNameTemplate"), fileNameFields);
            }

            foreach (var typeProperty in ((JObject)config["assetTypes"]).Properties())
            {
                string typePath = JsonPath.Child("$.assetTypes", typeProperty.Name);
                var assetType = (JObject)typeProperty.Value;
                if (assetType["requiredMetadata"] is JArray required)
                {
                    for (int index = 0; index < required.Count; index++)
                    {
                        string field = (string)required[index];
                        if (!knownFields.Contains(field))
                        {
                            errors.Add(new ConfigError(
                                JsonPath.Child(JsonPath.Child(typePath, "requiredMetadata"), index),
                                $"unknown metadata field {Repr(field)}"));
                        }
                    }
                }
                foreach (var rule in Entries(assetType["conditionalMetadata"]))
                {
                    string rulePath = JsonPath.Child(JsonPath.Child(typePath, "conditionalMetadata"), rule.Name);
                    if (!knownFields.Contains(rule.Name))
                        errors.Add(new ConfigError(rulePath, $"unknown metadata field {Repr(rule.Name)}"));
                    CheckCondition((JObject)rule.Value["when"], JsonPath.Child(rulePath, "when"));
                }
                CheckTemplates(assetType, typePath);
                foreach (var kind in Entries(assetType["partKinds"]))
                    CheckTemplates((JObject)kind.Value, JsonPath.Child(JsonPath.Child(typePath, "partKinds"), kind.Name));
            }

            foreach (var property in Entries(config["customProperties"]))
            {
                var definition = property.Value["definition"];
                if (definition != null && !definitions.ContainsKey((string)definition))
                {
                    string path = JsonPath.Child(JsonPath.Child("$.customProperties", property.Name), "definition");
                    errors.Add(new ConfigError(path, $"unknown metadata definition {Repr((string)definition)}"));
                }
            }

            return errors;
        }

        static IEnumerable<JProperty> Entries(JToken map)
        {
            return map is JObject obj ? obj.Properties() : Enumerable.Empty<JProperty>();
        }
    }
}
