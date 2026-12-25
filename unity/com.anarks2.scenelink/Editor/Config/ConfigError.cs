using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace SceneLink.Editor
{
    /// <summary>One problem with a config, located by a JSON path such as <c>$.assetTypes.SPACECRAFT.label</c>.</summary>
    public readonly struct ConfigError : IEquatable<ConfigError>
    {
        public ConfigError(string path, string message)
        {
            Path = path;
            Message = message;
        }

        public string Path { get; }
        public string Message { get; }

        public override string ToString() => $"{Path}: {Message}";

        public bool Equals(ConfigError other) => Path == other.Path && Message == other.Message;
        public override bool Equals(object obj) => obj is ConfigError other && Equals(other);
        public override int GetHashCode() => (Path, Message).GetHashCode();
    }

    /// <summary>Thrown when a config file can't be read or isn't valid. Lists every problem found.</summary>
    public sealed class SceneLinkConfigException : Exception
    {
        public SceneLinkConfigException(IEnumerable<ConfigError> errors, string source)
            : this(errors.ToList(), source)
        {
        }

        SceneLinkConfigException(List<ConfigError> errors, string source)
            : base(FormatMessage(errors, source))
        {
            Errors = errors;
            FilePath = source ?? string.Empty;
        }

        public IReadOnlyList<ConfigError> Errors { get; }

        /// <summary>The file the config came from, or empty.</summary>
        public string FilePath { get; }

        static string FormatMessage(List<ConfigError> errors, string source)
        {
            var builder = new StringBuilder("Invalid SceneLink config");
            if (!string.IsNullOrEmpty(source))
                builder.Append(" in ").Append(source);
            builder.Append(':');
            foreach (var error in errors)
                builder.Append("\n  ").Append(error);
            return builder.ToString();
        }
    }

    /// <summary>
    /// JSON paths in the same spelling as the Python reference validator
    /// (<c>scene_link/project_config.py</c>), so both sides report a problem at the same path.
    /// </summary>
    public static class JsonPath
    {
        public const string Root = "$";

        static readonly Regex Identifier = new Regex(@"^[A-Za-z_$][A-Za-z0-9_$]*$", RegexOptions.CultureInvariant);

        public static string Child(string path, string key)
        {
            return Identifier.IsMatch(key) ? path + "." + key : path + "[" + Quote(key) + "]";
        }

        public static string Child(string path, int index) => path + "[" + index + "]";

        /// <summary>A JSON string literal, escaped as Python's <c>json.dumps</c> does by default (ASCII only).</summary>
        internal static string Quote(string value)
        {
            var builder = new StringBuilder(value.Length + 2);
            builder.Append('"');
            foreach (char c in value)
            {
                switch (c)
                {
                    case '"': builder.Append("\\\""); break;
                    case '\\': builder.Append("\\\\"); break;
                    case '\n': builder.Append("\\n"); break;
                    case '\r': builder.Append("\\r"); break;
                    case '\t': builder.Append("\\t"); break;
                    case '\b': builder.Append("\\b"); break;
                    case '\f': builder.Append("\\f"); break;
                    default:
                        if (c < 0x20 || c > 0x7e)
                            builder.Append("\\u").Append(((int)c).ToString("x4"));
                        else
                            builder.Append(c);
                        break;
                }
            }
            builder.Append('"');
            return builder.ToString();
        }
    }
}
