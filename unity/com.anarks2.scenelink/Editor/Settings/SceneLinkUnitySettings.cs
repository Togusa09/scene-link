using System;
using System.IO;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;
using UnityEngine.Rendering;

namespace SceneLink.Editor
{
    /// <summary>
    /// A project's Unity-side SceneLink settings, and its extension points.
    /// </summary>
    /// <remarks>
    /// <para>Each project has one asset of this class, or of its own subclass, under <c>Assets/</c>.
    /// <b>Project Settings → SceneLink</b> picks it, and <see cref="SceneLinkSettingsLocator"/> finds it.</para>
    /// <para>The asset holds only what Unity alone uses. Data that Blender and Unity must agree on
    /// lives in the shared <c>scenelink.config.json</c>, which <see cref="ConfigPath"/> points at;
    /// it is never copied into the asset.</para>
    /// <para>A subclass overrides the virtual hooks and can add its own inspector-edited fields,
    /// e.g. a table from a custom property's values to a game enum.</para>
    /// </remarks>
    [CreateAssetMenu(fileName = "SceneLinkSettings", menuName = "SceneLink/Settings", order = 1000)]
    public class SceneLinkUnitySettings : ScriptableObject
    {
        public const string DefaultConfigPath = "../" + SceneLinkConfigLoader.ConfigFileName;

        [Tooltip("The shared scenelink.config.json, relative to the Unity project folder (the folder holding Assets/).")]
        [SerializeField] string configPath = DefaultConfigPath;

        [Header("Materials")]
        [Tooltip("Material texture properties for the Universal Render Pipeline.")]
        [SerializeField] TextureSlotNames universalTextureSlots = TextureSlotNames.Universal;

        [Tooltip("Material texture properties for the High Definition Render Pipeline.")]
        [SerializeField] TextureSlotNames highDefinitionTextureSlots = TextureSlotNames.HighDefinition;

        [Tooltip("Material texture properties for the Built-in Render Pipeline.")]
        [SerializeField] TextureSlotNames builtInTextureSlots = TextureSlotNames.BuiltIn;

        [Header("Import")]
        [Tooltip("Which imported models get SceneLink's collider, texture and custom-property processing.")]
        [SerializeField] ModelScope modelScope = ModelScope.ConfigPaths;

        [Header("Colliders")]
        [Tooltip("Layer for generated colliders. Empty keeps the layer of the imported object.")]
        [SerializeField] string colliderLayer = string.Empty;

        [Header("Prefabs")]
        [Tooltip("Folder, beside an asset's Models folder, that receives generated part and assembly prefabs.")]
        [SerializeField] string generatedPrefabFolderName = "Prefabs";

        [Tooltip("Folder, inside the generated prefab folder, whose prefabs override generated ones with the same token.")]
        [SerializeField] string authoredPrefabFolderName = "Authored";

        [Tooltip("Folder, beside an asset's own folder, of prefabs shared by the assets there (e.g. per faction). They win over the shared-module folder. Empty turns it off.")]
        [SerializeField] string groupSharedFolderName = "Shared";

        [Tooltip("Folder of prefabs shared by every asset, placed at matching Prefab_ markers. Optional.")]
        [SerializeField] DefaultAsset sharedModulesRoot;

        [Header("Import order")]
        [Tooltip("Postprocess order of custom-property, collider and texture processing. Lower runs earlier.")]
        [SerializeField] int propertyPostprocessOrder = -200;

        [Tooltip("Postprocess order of part and assembly prefab generation. Lower runs earlier.")]
        [SerializeField] int assemblyPostprocessOrder = 200;

        /// <summary>The shared config file, relative to the Unity project folder (or absolute).</summary>
        public string ConfigPath
        {
            get => configPath;
            set => configPath = value ?? string.Empty;
        }

        /// <summary>Which imported models get the collider, texture and custom-property processing.</summary>
        public ModelScope ModelScope
        {
            get => modelScope;
            set => modelScope = value;
        }

        public TextureSlotNames UniversalTextureSlots => universalTextureSlots;
        public TextureSlotNames HighDefinitionTextureSlots => highDefinitionTextureSlots;
        public TextureSlotNames BuiltInTextureSlots => builtInTextureSlots;

        /// <summary>Layer name for generated colliders; empty keeps the imported object's layer.</summary>
        public string ColliderLayer => colliderLayer;

        public string GeneratedPrefabFolderName => generatedPrefabFolderName;
        public string AuthoredPrefabFolderName => authoredPrefabFolderName;

        /// <summary>Name of the folder, beside each asset's folder, of prefabs shared by those assets; empty when off.</summary>
        public string GroupSharedFolderName => groupSharedFolderName;

        /// <summary>The shared-module folder asset, or null.</summary>
        public DefaultAsset SharedModulesRoot => sharedModulesRoot;

        /// <summary>The shared-module folder as an asset path, or null when not set.</summary>
        public string SharedModulesRootPath => sharedModulesRoot == null ? null : AssetDatabase.GetAssetPath(sharedModulesRoot);

        public int PropertyPostprocessOrder => propertyPostprocessOrder;
        public int AssemblyPostprocessOrder => assemblyPostprocessOrder;

        /// <summary>The Unity project folder: the parent of <c>Assets/</c>.</summary>
        public static string UnityProjectFolder => Path.GetDirectoryName(Application.dataPath);

        /// <summary>The full path of the shared config file, or null when <see cref="ConfigPath"/> is empty.</summary>
        public string ResolveConfigPath()
        {
            return ResolveConfigPath(configPath, UnityProjectFolder);
        }

        internal static string ResolveConfigPath(string path, string projectFolder)
        {
            if (string.IsNullOrWhiteSpace(path))
                return null;
            return Path.GetFullPath(Path.IsPathRooted(path) ? path : Path.Combine(projectFolder, path));
        }

        /// <summary>
        /// Loads and validates the shared config with plain file IO. Throws
        /// <see cref="SceneLinkConfigException"/> when it is missing or invalid: there are no silent defaults.
        /// </summary>
        public SceneLinkConfig LoadConfig()
        {
            string path = ResolveConfigPath();
            if (path == null)
            {
                throw new SceneLinkConfigException(
                    new[] { new ConfigError(JsonPath.Root, $"the settings asset '{name}' has no config path") }, string.Empty);
            }
            return SceneLinkConfigLoader.Load(path);
        }

        /// <summary>The texture properties for the active render pipeline.</summary>
        public TextureSlotNames GetTextureSlots()
        {
            var pipeline = GraphicsSettings.currentRenderPipeline;
            if (pipeline == null)
                return builtInTextureSlots;
            string typeName = pipeline.GetType().FullName ?? string.Empty;
            return typeName.IndexOf("HighDefinition", StringComparison.Ordinal) >= 0
                ? highDefinitionTextureSlots
                : universalTextureSlots;
        }

        // ------------------------------------------------------------------
        // Hooks. The defaults do nothing; a project's subclass overrides them.
        // ------------------------------------------------------------------

        /// <summary>
        /// Called for each collider the import builds from a prefixed object, after it is built and
        /// before <see cref="OnCustomProperty"/>. <see cref="ColliderBuildInfo.CustomProperties"/> holds
        /// the source object's SceneLink custom properties, e.g. to classify the collider.
        /// </summary>
        public virtual void OnColliderBuilt(ColliderBuildInfo collider)
        {
        }

        /// <summary>
        /// Called for each SceneLink custom property found on an imported object, after the
        /// generic processing. <paramref name="key"/> is the config's key, without the property prefix;
        /// <paramref name="value"/> is as written in the file.
        /// </summary>
        public virtual void OnCustomProperty(GameObject target, string key, object value)
        {
        }

        /// <summary>Called once per imported model, after the generic processing.</summary>
        public virtual void OnModelImported(GameObject root, AssetImportContext context)
        {
        }

        /// <summary>Called after an assembly prefab is built, before it is saved.</summary>
        public virtual void OnAssemblyBuilt(GameObject assemblyRoot)
        {
        }

        protected virtual void OnValidate()
        {
            configPath = configPath?.Trim() ?? string.Empty;
        }
    }

    /// <summary>Which imported models SceneLink processes.</summary>
    public enum ModelScope
    {
        /// <summary>Only models under a folder that one of the config's path templates gives.</summary>
        ConfigPaths = 0,

        /// <summary>Every imported model.</summary>
        AllModels = 1,
    }

    /// <summary>Material property names that receive the albedo, normal and mask textures.</summary>
    [Serializable]
    public struct TextureSlotNames
    {
        [Tooltip("Receives the albedo texture.")]
        public string albedo;

        [Tooltip("Receives the normal map.")]
        public string normal;

        [Tooltip("Receives the mask texture. Empty skips it.")]
        public string mask;

        [Tooltip("Also receives the mask texture, for shaders that read metallic and smoothness from a second slot. Empty skips it.")]
        public string metallicGloss;

        public TextureSlotNames(string albedo, string normal, string mask, string metallicGloss)
        {
            this.albedo = albedo;
            this.normal = normal;
            this.mask = mask;
            this.metallicGloss = metallicGloss;
        }

        public static TextureSlotNames Universal => new TextureSlotNames("_BaseMap", "_BumpMap", "_MaskMap", "_MetallicGlossMap");
        public static TextureSlotNames HighDefinition => new TextureSlotNames("_BaseColorMap", "_NormalMap", "_MaskMap", string.Empty);
        public static TextureSlotNames BuiltIn => new TextureSlotNames("_MainTex", "_BumpMap", string.Empty, "_MetallicGlossMap");
    }
}
