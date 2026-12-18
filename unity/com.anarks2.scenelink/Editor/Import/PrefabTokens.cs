using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;

namespace SceneLink.Editor
{
    /// <summary>Where a prefab token was found.</summary>
    public enum PrefabLookupScope
    {
        None = 0,

        /// <summary>The asset's own prefabs, including authored overrides.</summary>
        Asset = 1,

        /// <summary>Shared prefabs: the group's shared folder, then the project-wide shared-module folder.</summary>
        Shared = 2,
    }

    /// <summary>
    /// Prefab tokens: the names that link a <c>Prefab_&lt;Token&gt;[_&lt;Index&gt;]</c> marker to the
    /// part prefab it places.
    /// </summary>
    /// <remarks>
    /// <para>A part file is named <c>Model_&lt;Name&gt;_&lt;Token&gt;</c> by the Blender add-on. The
    /// <c>Model_</c> prefix is a built-in file-name convention of the add-on, which schema v1 has no field for.</para>
    /// <para>With a module prefix (<c>assetTypes.*.assembly.modulePrefix</c>, e.g. <c>Module_</c>), tokens
    /// of modules are canonical: <c>Model_Shared_Module_Airlock</c> and <c>Model_Module_Airlock</c> both
    /// become <c>Module_Airlock</c>, and every shared prefab's token starts with the module prefix.</para>
    /// </remarks>
    public sealed class PrefabTokens
    {
        /// <summary>The add-on's prefix for exported part files.</summary>
        public const string PartFilePrefix = "Model_";

        readonly Regex markerName;

        /// <param name="markerPrefix">The prefab marker prefix (<c>conventions.prefabMarkerPrefix</c>).</param>
        /// <param name="modulePrefix">The module token prefix, or null when the asset type has none.</param>
        public PrefabTokens(string markerPrefix, string modulePrefix)
        {
            if (string.IsNullOrEmpty(markerPrefix))
                throw new ArgumentException("A prefab marker prefix is required.", nameof(markerPrefix));
            MarkerPrefix = markerPrefix;
            ModulePrefix = string.IsNullOrEmpty(modulePrefix) ? null : modulePrefix;
            markerName = new Regex(
                "^" + Regex.Escape(markerPrefix) + @"(?<token>.+?)(?:_(?<index>\d+))?$",
                RegexOptions.Compiled | RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        }

        public string MarkerPrefix { get; }

        /// <summary>The module token prefix, or null.</summary>
        public string ModulePrefix { get; }

        /// <summary>Whether an object name is a prefab marker.</summary>
        public bool IsMarker(string objectName)
        {
            return !string.IsNullOrWhiteSpace(objectName) && objectName.StartsWith(MarkerPrefix, StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>The token of a marker name, without the prefix and any trailing <c>_&lt;Index&gt;</c>.</summary>
        public bool TryResolveMarkerToken(string markerName, out string token)
        {
            token = null;
            if (string.IsNullOrWhiteSpace(markerName))
                return false;

            Match match = this.markerName.Match(markerName);
            if (!match.Success)
                return false;

            token = match.Groups["token"].Value;
            return !string.IsNullOrWhiteSpace(token);
        }

        /// <summary>
        /// The canonical form of a token: trimmed, and for a module, everything from the module prefix on
        /// when the token is a whole part file name (<c>Model_&lt;Anything&gt;_Module_X</c> → <c>Module_X</c>).
        /// </summary>
        public string CanonicalizeMarkerToken(string rawToken)
        {
            if (string.IsNullOrWhiteSpace(rawToken))
                return null;

            string token = rawToken.Trim();
            if (ModulePrefix == null || !token.StartsWith(PartFilePrefix, StringComparison.OrdinalIgnoreCase))
                return token;

            int moduleIndex = token.IndexOf("_" + ModulePrefix, StringComparison.OrdinalIgnoreCase);
            return moduleIndex >= 0 ? token.Substring(moduleIndex + 1) : token;
        }

        /// <summary>The token of a shared prefab, from its name: canonical, and with the module prefix added when missing.</summary>
        public string CanonicalizeSharedToken(string prefabName)
        {
            string canonical = CanonicalizeMarkerToken(prefabName);
            if (string.IsNullOrWhiteSpace(canonical))
                return null;

            if (ModulePrefix != null && !canonical.StartsWith(ModulePrefix, StringComparison.OrdinalIgnoreCase))
                canonical = ModulePrefix + canonical;

            return canonical;
        }

        /// <summary>Whether a part token is a module, which the assembly places only at markers.</summary>
        public bool IsModuleToken(string token, string assetName)
        {
            if (ModulePrefix == null || string.IsNullOrEmpty(token))
                return false;
            return token.StartsWith(ModulePrefix, StringComparison.OrdinalIgnoreCase)
                || token.StartsWith(PartFilePrefix + assetName + "_" + ModulePrefix, StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>The prefix of an asset's part files and prefabs: <c>Model_&lt;Name&gt;_</c>.</summary>
        public static string PartNamePrefix(string assetName) => PartFilePrefix + assetName + "_";

        /// <summary>The token of an asset's part prefab or file name, or null when the name isn't one of its parts.</summary>
        public static string TokenFromPartName(string assetName, string partName)
        {
            string prefix = PartNamePrefix(assetName);
            if (string.IsNullOrWhiteSpace(partName) ||
                !partName.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) ||
                partName.Length <= prefix.Length)
            {
                return null;
            }
            string token = partName.Substring(prefix.Length);
            return string.IsNullOrWhiteSpace(token) ? null : token;
        }

        /// <summary>
        /// Finds a token's prefab: in the asset's own lookup first, then the shared one.
        /// <paramref name="hasCollision"/> is true when both hold the token.
        /// </summary>
        public bool TryResolvePrefabPath(
            string token,
            IReadOnlyDictionary<string, string> assetLookup,
            IReadOnlyDictionary<string, string> sharedLookup,
            out string canonicalToken,
            out string prefabPath,
            out PrefabLookupScope resolvedScope,
            out bool hasCollision)
        {
            canonicalToken = CanonicalizeMarkerToken(token);
            prefabPath = null;
            resolvedScope = PrefabLookupScope.None;
            hasCollision = false;

            if (string.IsNullOrWhiteSpace(canonicalToken))
                return false;

            hasCollision = assetLookup.ContainsKey(canonicalToken) && sharedLookup.ContainsKey(canonicalToken);

            if (assetLookup.TryGetValue(canonicalToken, out prefabPath))
            {
                resolvedScope = PrefabLookupScope.Asset;
                return true;
            }

            if (sharedLookup.TryGetValue(canonicalToken, out prefabPath))
            {
                resolvedScope = PrefabLookupScope.Shared;
                return true;
            }

            return false;
        }
    }
}
