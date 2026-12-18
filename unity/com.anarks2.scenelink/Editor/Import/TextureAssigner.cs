using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// Assigns textures to an imported model's materials by name: <c>&lt;Model&gt;&lt;Suffix&gt;</c>, with the
    /// suffixes from <c>conventions.textureSuffixes</c>. Textures are looked for in the model's folder, a
    /// sibling <c>Textures</c> folder, then a child <c>Textures</c> folder.
    /// </summary>
    public sealed class TextureAssigner
    {
        /// <summary>The keyword enabled on a material that receives a mask texture.</summary>
        public const string MaskKeyword = "_METALLICSPECGLOSSMAP";

        readonly Conventions conventions;
        readonly TextureSlotNames slots;

        public TextureAssigner(Conventions conventions, TextureSlotNames slots)
        {
            this.conventions = conventions ?? throw new System.ArgumentNullException(nameof(conventions));
            this.slots = slots;
        }

        /// <summary>Assigns textures named after <paramref name="root"/> to every material under it.</summary>
        public void Assign(GameObject root, string modelAssetPath)
        {
            if (root == null || string.IsNullOrEmpty(modelAssetPath))
                return;

            string[] searchFolders = SearchFolders(Path.GetDirectoryName(modelAssetPath));
            string baseName = root.name;

            foreach (Renderer renderer in root.GetComponentsInChildren<Renderer>())
            {
                foreach (Material material in renderer.sharedMaterials)
                {
                    if (material == null)
                        continue;

                    AssignTexture(material, searchFolders, baseName + conventions.AlbedoSuffix, slots.albedo, false);
                    AssignTexture(material, searchFolders, baseName + conventions.NormalSuffix, slots.normal, false);
                    AssignTexture(material, searchFolders, baseName + conventions.MaskSuffix, slots.mask, true);
                    AssignTexture(material, searchFolders, baseName + conventions.MaskSuffix, slots.metallicGloss, true);
                }
            }
        }

        static string[] SearchFolders(string folder)
        {
            var folders = new List<string>();
            folder = (folder ?? string.Empty).Replace('\\', '/');
            folders.Add(folder);

            // Sibling: Assets/Art/Models -> Assets/Art/Textures
            string parent = Path.GetDirectoryName(folder)?.Replace('\\', '/');
            if (!string.IsNullOrEmpty(parent) && AssetDatabase.IsValidFolder(parent + "/Textures"))
                folders.Add(parent + "/Textures");

            // Child: Assets/Art/Models/Textures
            if (AssetDatabase.IsValidFolder(folder + "/Textures"))
                folders.Add(folder + "/Textures");

            return folders.ToArray();
        }

        static void AssignTexture(Material material, string[] searchFolders, string textureName, string propertyName, bool isMask)
        {
            if (string.IsNullOrEmpty(propertyName))
                return;

            string[] guids = AssetDatabase.FindAssets(textureName, searchFolders);
            if (guids.Length == 0)
                return;

            var texture = AssetDatabase.LoadAssetAtPath<Texture2D>(AssetDatabase.GUIDToAssetPath(guids[0]));
            if (texture == null)
                return;

            material.SetTexture(propertyName, texture);
            if (isMask)
                material.EnableKeyword(MaskKeyword);
        }
    }
}
