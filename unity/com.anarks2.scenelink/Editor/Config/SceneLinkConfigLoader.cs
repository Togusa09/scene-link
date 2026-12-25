using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace SceneLink.Editor
{
    /// <summary>
    /// Reads <c>scenelink.config.json</c> with plain file IO (never through the AssetDatabase,
    /// so it works during an import on a fresh <c>Library/</c>), and validates it.
    /// </summary>
    public static class SceneLinkConfigLoader
    {
        public const string ConfigFileName = "scenelink.config.json";

        // Newtonsoft's message for DuplicatePropertyNameHandling.Error.
        static readonly Regex DuplicateKey = new Regex(@"^Property with the name '(.*)' already exists", RegexOptions.CultureInvariant);

        static readonly Dictionary<string, CacheEntry> Cache = new Dictionary<string, CacheEntry>(StringComparer.OrdinalIgnoreCase);

        sealed class CacheEntry
        {
            public DateTime WriteTimeUtc;
            public long Length;
            public SceneLinkConfig Config;
        }

        /// <summary>
        /// Reads, parses and validates a config file. Throws <see cref="SceneLinkConfigException"/>
        /// listing every problem found; there is no fallback to defaults.
        /// A file that hasn't changed since the last load is not read again.
        /// </summary>
        public static SceneLinkConfig Load(string filePath)
        {
            if (string.IsNullOrWhiteSpace(filePath))
                throw new SceneLinkConfigException(new[] { new ConfigError(JsonPath.Root, "no config file path is set") }, string.Empty);

            string fullPath = Path.GetFullPath(filePath);
            var info = new FileInfo(fullPath);
            if (!info.Exists)
                throw new SceneLinkConfigException(new[] { new ConfigError(JsonPath.Root, "cannot read file: file not found") }, fullPath);

            lock (Cache)
            {
                if (Cache.TryGetValue(fullPath, out var cached) && cached.WriteTimeUtc == info.LastWriteTimeUtc && cached.Length == info.Length)
                    return cached.Config;
            }

            string text;
            try
            {
                text = File.ReadAllText(fullPath);
            }
            catch (Exception exception) when (exception is IOException || exception is UnauthorizedAccessException)
            {
                throw new SceneLinkConfigException(new[] { new ConfigError(JsonPath.Root, "cannot read file: " + exception.Message) }, fullPath);
            }

            var config = Parse(text, fullPath);
            lock (Cache)
                Cache[fullPath] = new CacheEntry { WriteTimeUtc = info.LastWriteTimeUtc, Length = info.Length, Config = config };
            return config;
        }

        /// <summary>Parses and validates config JSON text. See <see cref="Load"/>.</summary>
        public static SceneLinkConfig Parse(string text, string source = "")
        {
            var data = ParseJson(text, source);
            var errors = SceneLinkConfigValidator.Validate(data);
            if (errors.Count > 0)
                throw new SceneLinkConfigException(errors, source);
            return new SceneLinkConfig((JObject)data, source);
        }

        /// <summary>Validates a config file without throwing. Returns the config, or null and the errors.</summary>
        public static SceneLinkConfig TryLoad(string filePath, out IReadOnlyList<ConfigError> errors)
        {
            try
            {
                var config = Load(filePath);
                errors = Array.Empty<ConfigError>();
                return config;
            }
            catch (SceneLinkConfigException exception)
            {
                errors = exception.Errors;
                return null;
            }
        }

        /// <summary>Searches <paramref name="startDirectory"/> and its parents for <c>scenelink.config.json</c>.</summary>
        public static string FindConfigFile(string startDirectory)
        {
            if (string.IsNullOrEmpty(startDirectory))
                return null;
            var current = new DirectoryInfo(Path.GetFullPath(startDirectory));
            while (current != null)
            {
                string candidate = Path.Combine(current.FullName, ConfigFileName);
                if (File.Exists(candidate))
                    return candidate;
                current = current.Parent;
            }
            return null;
        }

        /// <summary>Forgets every cached config, so the next load reads the file again.</summary>
        public static void ClearCache()
        {
            lock (Cache)
                Cache.Clear();
        }

        /// <summary>
        /// Parses JSON as the config format expects it: strings stay strings (no date
        /// conversion), duplicate keys and comments are errors. Errors have the root path.
        /// </summary>
        internal static JToken ParseJson(string text, string source)
        {
            try
            {
                RejectNonStandardJson(text, source);
                using (var reader = CreateReader(text))
                {
                    var settings = new JsonLoadSettings
                    {
                        CommentHandling = CommentHandling.Ignore,
                        DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error,
                        LineInfoHandling = LineInfoHandling.Load,
                    };
                    return JToken.ReadFrom(reader, settings);
                }
            }
            catch (JsonReaderException exception) when (DuplicateKey.IsMatch(exception.Message))
            {
                string key = DuplicateKey.Match(exception.Message).Groups[1].Value;
                throw Error(source, "duplicate key " + SceneLinkConfigValidator.Repr(key));
            }
            catch (JsonReaderException exception)
            {
                throw Error(source, $"invalid JSON at line {exception.LineNumber}, column {exception.LinePosition}: {FirstSentence(exception.Message)}");
            }
        }

        static JsonTextReader CreateReader(string text)
        {
            return new JsonTextReader(new StringReader(text))
            {
                DateParseHandling = DateParseHandling.None,
                FloatParseHandling = FloatParseHandling.Double,
            };
        }

        /// <summary>
        /// Newtonsoft accepts more than JSON: comments, single quotes, unquoted keys and
        /// content after the document. The Blender side rejects those, so this side does too.
        /// </summary>
        static void RejectNonStandardJson(string text, string source)
        {
            using (var reader = CreateReader(text))
            {
                int depth = 0;
                bool done = false;
                while (reader.Read())
                {
                    if (reader.TokenType == JsonToken.Comment)
                        throw Error(source, $"invalid JSON at line {reader.LineNumber}: comments are not allowed");
                    if (done)
                        throw Error(source, $"invalid JSON at line {reader.LineNumber}, column {reader.LinePosition}: extra data after the document");
                    if ((reader.TokenType == JsonToken.PropertyName || reader.TokenType == JsonToken.String) && reader.QuoteChar != '"')
                        throw Error(source, $"invalid JSON at line {reader.LineNumber}, column {reader.LinePosition}: keys and strings need double quotes");
                    if (reader.TokenType == JsonToken.Float && reader.Value is double number && (double.IsNaN(number) || double.IsInfinity(number)))
                        throw Error(source, $"invalid JSON at line {reader.LineNumber}, column {reader.LinePosition}: {number} is not a JSON number");
                    if (reader.TokenType == JsonToken.Undefined)
                        throw Error(source, $"invalid JSON at line {reader.LineNumber}, column {reader.LinePosition}: undefined is not a JSON value");
                    if (reader.TokenType == JsonToken.StartObject || reader.TokenType == JsonToken.StartArray)
                        depth++;
                    else if (reader.TokenType == JsonToken.EndObject || reader.TokenType == JsonToken.EndArray)
                        depth--;
                    done = depth == 0;
                }
            }
            RejectTrailingCommas(text, source);
        }

        /// <summary>A comma before a closing bracket or brace, outside strings.</summary>
        static void RejectTrailingCommas(string text, string source)
        {
            int line = 1;
            bool inString = false;
            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];
                if (c == '\n')
                    line++;
                if (inString)
                {
                    if (c == '\\')
                        i++;
                    else if (c == '"')
                        inString = false;
                    continue;
                }
                if (c == '"')
                {
                    inString = true;
                }
                else if (c == ',')
                {
                    int next = i + 1;
                    int nextLine = line;
                    while (next < text.Length && char.IsWhiteSpace(text[next]))
                    {
                        if (text[next] == '\n')
                            nextLine++;
                        next++;
                    }
                    if (next < text.Length && (text[next] == ']' || text[next] == '}'))
                        throw Error(source, $"invalid JSON at line {nextLine}: trailing comma before '{text[next]}'");
                }
            }
        }

        static SceneLinkConfigException Error(string source, string message)
        {
            return new SceneLinkConfigException(new[] { new ConfigError(JsonPath.Root, message) }, source);
        }

        static string FirstSentence(string message)
        {
            // Newtonsoft appends "Path '...', line L, position P." — the line and column are reported separately.
            int cut = message.IndexOf(" Path '", StringComparison.Ordinal);
            return (cut > 0 ? message.Substring(0, cut) : message).TrimEnd('.', ' ');
        }
    }
}
