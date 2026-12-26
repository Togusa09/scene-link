using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// One asset whose parts are assembled: the folder that holds its models folder, e.g.
    /// <c>Assets/_Game/Spacecraft/Ares/Shuttle</c> for <c>.../Shuttle/Models</c>.
    /// </summary>
    public sealed class AssemblyTarget : IEquatable<AssemblyTarget>
    {
        public AssemblyTarget(AssetType assetType, string root, string modelsFolder, string name)
        {
            AssetType = assetType ?? throw new ArgumentNullException(nameof(assetType));
            Root = root;
            ModelsFolder = modelsFolder;
            Name = name;
        }

        public AssetType AssetType { get; }

        /// <summary>The asset's folder: the parent of <see cref="ModelsFolder"/>.</summary>
        public string Root { get; }

        /// <summary>The folder the path template gives, holding the exported part files.</summary>
        public string ModelsFolder { get; }

        /// <summary>The asset's name: the template's <c>{name}</c>, or the name of <see cref="Root"/>.</summary>
        public string Name { get; }

        /// <summary>The assembly target of a matched file, or null when its asset type has no enabled assembly.</summary>
        public static AssemblyTarget From(PathTemplateMatch match)
        {
            if (match?.AssetType?.Assembly == null || !match.AssetType.Assembly.Enabled)
                return null;
            string folder = match.Folder.TrimEnd('/');
            int slash = folder.LastIndexOf('/');
            if (slash <= 0)
                return null;
            string root = folder.Substring(0, slash);
            string name = match.GetField("name");
            if (string.IsNullOrWhiteSpace(name))
                name = root.Substring(root.LastIndexOf('/') + 1);
            return new AssemblyTarget(match.AssetType, root, folder, name);
        }

        public bool Equals(AssemblyTarget other) =>
            other != null && string.Equals(Root, other.Root, StringComparison.OrdinalIgnoreCase)
            && string.Equals(ModelsFolder, other.ModelsFolder, StringComparison.OrdinalIgnoreCase);

        public override bool Equals(object obj) => Equals(obj as AssemblyTarget);

        public override int GetHashCode() =>
            StringComparer.OrdinalIgnoreCase.GetHashCode(Root ?? string.Empty) ^ StringComparer.OrdinalIgnoreCase.GetHashCode(ModelsFolder ?? string.Empty);

        public override string ToString() => Root;
    }

    /// <summary>
    /// Generates an asset's part prefabs and its assembly prefab.
    /// </summary>
    /// <remarks>
    /// <para>Each exported part file gets a prefab of the same name in the generated prefab folder,
    /// beside the models folder. A prefab with the same name in its authored folder replaces the
    /// generated one wherever it is placed. A part's token comes from its file name, by the config's
    /// <c>fileNameTemplate</c>s (<see cref="PartFileNames"/>).</para>
    /// <para>The assembly prefab <c>&lt;Name&gt;_Assembly</c> holds every part that is neither a module
    /// (<c>assembly.modulePrefix</c>) nor placed by a marker. Each <c>Prefab_&lt;Token&gt;[_&lt;Index&gt;]</c>
    /// marker in a placed part gets the token's prefab, at the marker's position and rotation
    /// (corrected for the export's up axis), recursively. A token resolves to the asset's own parts
    /// first, then to the group's shared folder beside the asset, then to the project's shared-module folder,
    /// then to a Generic part's model (<see cref="GenericPart"/>).</para>
    /// <para>With <c>assembly.combinedPrefab</c> off, only the part prefabs are made.</para>
    /// </remarks>
    public sealed class AssemblyBuilder
    {
        const string LogPrefix = "[SceneLink]";

        readonly SceneLinkUnitySettings settings;
        readonly SceneLinkConfig config;

        public AssemblyBuilder(SceneLinkUnitySettings settings, SceneLinkConfig config)
        {
            this.settings = settings ? settings : throw new ArgumentNullException(nameof(settings));
            this.config = config ?? throw new ArgumentNullException(nameof(config));
        }

        /// <summary>
        /// The rotation applied after a marker's local rotation, so a placed prefab keeps the authored
        /// orientation. Unity's FBX import converts a Z-up file with a -90° X rotation, which markers
        /// carry; +90° X undoes it. A Y-up file needs nothing. Other axes are not supported.
        /// </summary>
        public static Quaternion MarkerAxisCompensation(string upAxis)
        {
            switch ((upAxis ?? Conventions.DefaultUpAxis).Trim().ToUpperInvariant())
            {
                case "Z":
                    return Quaternion.Euler(90f, 0f, 0f);
                case "Y":
                    return Quaternion.identity;
                default:
                    throw new NotSupportedException(
                        $"SceneLink: conventions.upAxis '{upAxis}' is not supported for prefab markers yet; use Z or Y.");
            }
        }

        /// <summary>Every assembly target with exported files in the project, from the config's templates.</summary>
        public static IReadOnlyList<AssemblyTarget> FindTargets(SceneLinkConfig config)
        {
            var matcher = new PathTemplateMatcher(config);
            var targets = new List<AssemblyTarget>();
            var seen = new HashSet<AssemblyTarget>();
            foreach (string guid in AssetDatabase.FindAssets("t:Model"))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                if (!path.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase))
                    continue;
                AssemblyTarget target = FindTarget(matcher, path);
                if (target != null && seen.Add(target))
                    targets.Add(target);
            }
            targets.Sort((a, b) => StringComparer.OrdinalIgnoreCase.Compare(a.Root, b.Root));
            return targets;
        }

        /// <summary>The first assembly target among a path's template matches, or null.</summary>
        public static AssemblyTarget FindTarget(PathTemplateMatcher matcher, string assetPath)
        {
            return matcher.MatchAll(assetPath).Select(AssemblyTarget.From).FirstOrDefault(target => target != null);
        }

        /// <summary>Generates the part prefabs of <paramref name="target"/>, and its assembly prefab unless the config turns that off.</summary>
        public void Generate(AssemblyTarget target)
        {
            string assetName = target.Name;
            string modelsFolder = target.ModelsFolder;
            string prefabsFolder = $"{target.Root}/{settings.GeneratedPrefabFolderName}";
            var fileNames = new PartFileNames(config, target.AssetType);
            var tokens = new PrefabTokens(config.Conventions.PrefabMarkerPrefix, target.AssetType.Assembly.ModulePrefix, fileNames);
            Quaternion axisCompensation = MarkerAxisCompensation(config.Conventions.UpAxis);

            if (!AssetDatabase.IsValidFolder(modelsFolder))
            {
                Debug.LogWarning($"{LogPrefix} Skipping prefab generation: missing models folder '{modelsFolder}'.");
                return;
            }

            EnsureFolder(target.Root, settings.GeneratedPrefabFolderName);

            string[] modelGuids = AssetDatabase.FindAssets("t:Model", new[] { modelsFolder });
            var generatedPrefabPaths = new List<string>(modelGuids.Length);

            Debug.Log($"{LogPrefix} Prefab generation start for '{assetName}'. Models folder: '{modelsFolder}'. Model count: {modelGuids.Length}");

            foreach (string guid in modelGuids)
            {
                string modelPath = AssetDatabase.GUIDToAssetPath(guid);
                if (!modelPath.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase))
                    continue;

                string prefabPath = GeneratePrefabFromModel(modelPath, prefabsFolder);
                if (!string.IsNullOrEmpty(prefabPath))
                    generatedPrefabPaths.Add(prefabPath);
            }

            if (!target.AssetType.Assembly.CombinedPrefab)
            {
                Debug.Log($"{LogPrefix} Generated or updated {generatedPrefabPaths.Count} part prefabs for '{assetName}'.");
                return;
            }

            var generatedLookup = BuildPartLookup(tokens, fileNames, assetName, generatedPrefabPaths);
            var unrecognised = generatedPrefabPaths.Select(Path.GetFileNameWithoutExtension).Where(name => fileNames.TokenOf(assetName, name) == null).ToList();
            if (unrecognised.Count > 0)
            {
                Debug.LogWarning($"{LogPrefix} Left out of the assembly of '{assetName}', because no file name of {target.AssetType.Label} fits: " +
                    $"{string.Join(", ", unrecognised)}. Expected: {fileNames.Describe(assetName)}");
            }

            var authoredLookup = string.IsNullOrEmpty(settings.AuthoredPrefabFolderName)
                ? new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
                : BuildPartLookup(tokens, fileNames, assetName, FindPrefabs($"{prefabsFolder}/{settings.AuthoredPrefabFolderName}"));
            if (authoredLookup.Count > 0)
                Debug.Log($"{LogPrefix} Authored prefab overrides for '{assetName}': {JoinKeys(authoredLookup)}");

            var assetLookup = new Dictionary<string, string>(generatedLookup, StringComparer.OrdinalIgnoreCase);
            foreach (var authored in authoredLookup)
                assetLookup[authored.Key] = authored.Value;

            // The group's shared folder wins over the project-wide one.
            var sharedLookup = BuildSharedLookup(tokens, settings.SharedModulesRootPath);
            foreach (var groupShared in BuildSharedLookup(tokens, GroupSharedFolder(target.Root)))
                sharedLookup[groupShared.Key] = groupShared.Value;

            var genericLookup = BuildGenericLookup(config.GenericPart);

            HashSet<string> referencedTokens = FindReferencedTokens(tokens, assetLookup, sharedLookup, genericLookup);
            if (referencedTokens.Count > 0)
                Debug.Log($"{LogPrefix} Marker-referenced tokens for '{assetName}': {string.Join(", ", referencedTokens.OrderBy(t => t, StringComparer.OrdinalIgnoreCase))}");

            GenerateAssemblyPrefab(tokens, fileNames, axisCompensation, assetName, prefabsFolder, generatedPrefabPaths, assetLookup, sharedLookup, genericLookup, referencedTokens);

            Debug.Log($"{LogPrefix} Generated or updated {generatedPrefabPaths.Count} part prefabs for '{assetName}'.");
        }

        string GroupSharedFolder(string root)
        {
            string folderName = settings.GroupSharedFolderName;
            if (string.IsNullOrWhiteSpace(folderName))
                return null;
            int slash = root.LastIndexOf('/');
            return slash <= 0 ? null : $"{root.Substring(0, slash)}/{folderName}";
        }

        static string JoinKeys(IReadOnlyDictionary<string, string> lookup) =>
            string.Join(", ", lookup.Keys.OrderBy(token => token, StringComparer.OrdinalIgnoreCase));

        static IEnumerable<string> FindPrefabs(string folder)
        {
            if (string.IsNullOrEmpty(folder) || !AssetDatabase.IsValidFolder(folder))
                return Enumerable.Empty<string>();
            return AssetDatabase.FindAssets("t:Prefab", new[] { folder })
                .Select(AssetDatabase.GUIDToAssetPath)
                .Where(path => !string.IsNullOrWhiteSpace(path) && path.EndsWith(".prefab", StringComparison.OrdinalIgnoreCase));
        }

        static Dictionary<string, string> BuildPartLookup(PrefabTokens tokens, PartFileNames fileNames, string assetName, IEnumerable<string> prefabPaths)
        {
            var lookup = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (string prefabPath in prefabPaths)
            {
                string rawToken = fileNames.TokenOf(assetName, Path.GetFileNameWithoutExtension(prefabPath));
                string token = tokens.CanonicalizeMarkerToken(rawToken);
                if (!string.IsNullOrWhiteSpace(token))
                    lookup[token] = prefabPath;
            }
            return lookup;
        }

        static Dictionary<string, string> BuildSharedLookup(PrefabTokens tokens, string folder)
        {
            var lookup = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (string path in FindPrefabs(folder))
            {
                string token = tokens.CanonicalizeSharedToken(Path.GetFileNameWithoutExtension(path));
                if (!string.IsNullOrWhiteSpace(token) && !lookup.ContainsKey(token))
                    lookup[token] = path;
            }
            return lookup;
        }

        /// <summary>The models in the Generic parts' folder and its subfolders one level down, by file name.</summary>
        static Dictionary<string, string> BuildGenericLookup(GenericPart generic)
        {
            var lookup = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (!generic.Enabled || !AssetDatabase.IsValidFolder(generic.Folder))
                return lookup;
            int FolderDepth(string path) => path.Count(c => c == '/') - generic.Folder.Count(c => c == '/') - 1;
            var paths = AssetDatabase.FindAssets("t:Model", new[] { generic.Folder })
                .Select(AssetDatabase.GUIDToAssetPath)
                .Where(path => path.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase) && FolderDepth(path) <= 1)
                .OrderBy(FolderDepth).ThenBy(path => path, StringComparer.OrdinalIgnoreCase);
            foreach (string path in paths)
            {
                string token = Path.GetFileNameWithoutExtension(path);
                if (!lookup.ContainsKey(token))
                    lookup[token] = path;
            }
            return lookup;
        }

        static HashSet<string> FindReferencedTokens(
            PrefabTokens tokens,
            IReadOnlyDictionary<string, string> assetLookup,
            IReadOnlyDictionary<string, string> sharedLookup,
            IReadOnlyDictionary<string, string> genericLookup)
        {
            var referenced = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            // The asset's prefabs first, then shared prefabs whose tokens the asset doesn't have.
            var scanLookup = new Dictionary<string, string>(assetLookup, StringComparer.OrdinalIgnoreCase);
            foreach (var shared in sharedLookup)
            {
                if (!scanLookup.ContainsKey(shared.Key))
                    scanLookup[shared.Key] = shared.Value;
            }

            foreach (var entry in scanLookup)
            {
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(entry.Value);
                if (prefab == null)
                {
                    Debug.LogWarning($"{LogPrefix} Could not load prefab for token '{entry.Key}' at '{entry.Value}'.");
                    continue;
                }

                foreach (Transform marker in FindMarkers(tokens, prefab.transform))
                {
                    if (tokens.TryResolveMarkerToken(marker.name, out string token) &&
                        TryResolvePrefabPath(tokens, token, assetLookup, sharedLookup, genericLookup, out _, out string canonicalToken))
                    {
                        referenced.Add(canonicalToken);
                    }
                    else
                    {
                        Debug.LogWarning($"{LogPrefix} Marker '{GetTransformPath(marker)}' did not resolve to a part or shared prefab. Name='{marker.name}'.");
                    }
                }
            }

            return referenced;
        }

        static string GeneratePrefabFromModel(string modelPath, string prefabsFolder)
        {
            var modelAsset = AssetDatabase.LoadAssetAtPath<GameObject>(modelPath);
            if (modelAsset == null)
            {
                Debug.LogWarning($"{LogPrefix} Could not load model at path: {modelPath}");
                return null;
            }

            string modelName = Path.GetFileNameWithoutExtension(modelPath);
            string prefabPath = $"{prefabsFolder}/{modelName}.prefab";
            GameObject prefabRoot = WrapModel(modelAsset, modelName);
            PrefabUtility.SaveAsPrefabAsset(prefabRoot, prefabPath);
            UnityEngine.Object.DestroyImmediate(prefabRoot);
            return prefabPath;
        }

        /// <summary>An empty root holding an instance of the model, which keeps the transform its import gave it.</summary>
        static GameObject WrapModel(GameObject modelAsset, string name)
        {
            var root = new GameObject(name);
            var modelInstance = PrefabUtility.InstantiatePrefab(modelAsset) as GameObject;
            if (modelInstance == null)
                modelInstance = UnityEngine.Object.Instantiate(modelAsset);

            modelInstance.name = modelAsset.name;
            modelInstance.transform.SetParent(root.transform, false);
            return root;
        }

        void GenerateAssemblyPrefab(
            PrefabTokens tokens,
            PartFileNames fileNames,
            Quaternion axisCompensation,
            string assetName,
            string prefabsFolder,
            List<string> generatedPrefabPaths,
            IReadOnlyDictionary<string, string> assetLookup,
            IReadOnlyDictionary<string, string> sharedLookup,
            IReadOnlyDictionary<string, string> genericLookup,
            HashSet<string> referencedTokens)
        {
            string assemblyPath = $"{prefabsFolder}/{assetName}_Assembly.prefab";
            var assemblyRoot = new GameObject($"{assetName}_Assembly");

            try
            {
                foreach (string prefabPath in generatedPrefabPaths.OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
                {
                    string token = fileNames.TokenOf(assetName, Path.GetFileNameWithoutExtension(prefabPath));
                    if (token == null)
                        continue;

                    // Modules and marker-placed parts appear only where a marker places them.
                    if (tokens.IsModuleToken(token, assetName) || referencedTokens.Contains(token))
                        continue;

                    if (!assetLookup.TryGetValue(token, out string resolvedPrefabPath))
                        resolvedPrefabPath = prefabPath;

                    var prefabAsset = AssetDatabase.LoadAssetAtPath<GameObject>(resolvedPrefabPath);
                    if (prefabAsset == null)
                    {
                        Debug.LogWarning($"{LogPrefix} Could not load prefab for assembly placement: '{resolvedPrefabPath}'.");
                        continue;
                    }

                    var child = PrefabUtility.InstantiatePrefab(prefabAsset) as GameObject;
                    if (child == null)
                        child = UnityEngine.Object.Instantiate(prefabAsset);

                    child.transform.SetParent(assemblyRoot.transform, false);
                    ExpandMarkersRecursive(tokens, axisCompensation, child, resolvedPrefabPath, assetLookup, sharedLookup, genericLookup,
                        new HashSet<string>(StringComparer.OrdinalIgnoreCase));
                }

                settings.OnAssemblyBuilt(assemblyRoot);
                PrefabUtility.SaveAsPrefabAsset(assemblyRoot, assemblyPath);
            }
            finally
            {
                UnityEngine.Object.DestroyImmediate(assemblyRoot);
            }
        }

        static IEnumerable<Transform> FindMarkers(PrefabTokens tokens, Transform root)
        {
            if (root == null)
                return Enumerable.Empty<Transform>();
            return root.GetComponentsInChildren<Transform>(true)
                .Where(child => child != null && tokens.IsMarker(child.name))
                .ToList();
        }

        static bool TryResolvePrefabPath(
            PrefabTokens tokens,
            string token,
            IReadOnlyDictionary<string, string> assetLookup,
            IReadOnlyDictionary<string, string> sharedLookup,
            IReadOnlyDictionary<string, string> genericLookup,
            out string prefabPath,
            out string canonicalToken)
        {
            return tokens.TryResolvePrefabPath(token, assetLookup, sharedLookup, out canonicalToken, out prefabPath, out _, out _, genericLookup);
        }

        static void ExpandMarkersRecursive(
            PrefabTokens tokens,
            Quaternion axisCompensation,
            GameObject hostRoot,
            string hostPrefabPath,
            IReadOnlyDictionary<string, string> assetLookup,
            IReadOnlyDictionary<string, string> sharedLookup,
            IReadOnlyDictionary<string, string> genericLookup,
            HashSet<string> expansionStack)
        {
            if (hostRoot == null || string.IsNullOrWhiteSpace(hostPrefabPath) || !expansionStack.Add(hostPrefabPath))
                return;

            try
            {
                foreach (Transform marker in FindMarkers(tokens, hostRoot.transform))
                {
                    if (!tokens.TryResolveMarkerToken(marker.name, out string token) ||
                        !TryResolvePrefabPath(tokens, token, assetLookup, sharedLookup, genericLookup, out string targetPrefabPath, out _))
                    {
                        Debug.LogWarning($"{LogPrefix} Marker '{GetTransformPath(marker)}' could not resolve its token. Name='{marker.name}'.");
                        continue;
                    }

                    if (string.Equals(targetPrefabPath, hostPrefabPath, StringComparison.OrdinalIgnoreCase) ||
                        expansionStack.Contains(targetPrefabPath))
                    {
                        Debug.LogWarning($"{LogPrefix} Skipping recursive prefab marker '{marker.name}' in '{hostRoot.name}'.");
                        continue;
                    }

                    var targetPrefab = AssetDatabase.LoadAssetAtPath<GameObject>(targetPrefabPath);
                    if (targetPrefab == null)
                    {
                        Debug.LogWarning($"{LogPrefix} Marker '{GetTransformPath(marker)}' resolved to a missing prefab at '{targetPrefabPath}'.");
                        continue;
                    }

                    // A Generic part has no prefab of its own, so its model is placed the way a part prefab holds one.
                    var instance = targetPrefabPath.EndsWith(".prefab", StringComparison.OrdinalIgnoreCase)
                        ? PrefabUtility.InstantiatePrefab(targetPrefab) as GameObject
                        : WrapModel(targetPrefab, targetPrefab.name);
                    if (instance == null)
                        instance = UnityEngine.Object.Instantiate(targetPrefab);

                    instance.transform.SetParent(marker.parent, false);
                    instance.transform.localPosition = marker.localPosition;
                    instance.transform.localRotation = marker.localRotation * axisCompensation;
                    // A marker's scale is authoring noise: placed prefabs keep their own scale.
                    instance.transform.SetSiblingIndex(marker.GetSiblingIndex() + 1);

                    ExpandMarkersRecursive(tokens, axisCompensation, instance, targetPrefabPath, assetLookup, sharedLookup, genericLookup, expansionStack);
                }
            }
            finally
            {
                expansionStack.Remove(hostPrefabPath);
            }
        }

        static string GetTransformPath(Transform node)
        {
            var parts = new List<string>();
            for (Transform current = node; current != null; current = current.parent)
                parts.Add(current.name);
            parts.Reverse();
            return string.Join("/", parts);
        }

        static void EnsureFolder(string parent, string name)
        {
            if (!AssetDatabase.IsValidFolder($"{parent}/{name}"))
                AssetDatabase.CreateFolder(parent, name);
        }
    }
}
