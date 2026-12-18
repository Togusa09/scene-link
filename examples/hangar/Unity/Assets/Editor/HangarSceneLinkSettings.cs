using System;
using System.Collections.Generic;
using SceneLink.Editor;
using UnityEngine;

namespace Hangar.Editor
{
    /// <summary>
    /// The Hangar example's SceneLink settings: the package's settings, plus a table from the
    /// config's <c>surface</c> values to physics materials, applied to the colliders SceneLink builds.
    /// </summary>
    [CreateAssetMenu(fileName = "HangarSceneLinkSettings", menuName = "Hangar/SceneLink Settings")]
    public class HangarSceneLinkSettings : SceneLinkUnitySettings
    {
        [Serializable]
        public struct SurfaceMaterial
        {
            [Tooltip("A value key of the config's surface definition, e.g. METAL.")]
            public string surface;

            public PhysicsMaterial material;
        }

        [Header("Hangar")]
        [SerializeField] List<SurfaceMaterial> surfaceMaterials = new List<SurfaceMaterial>();

        public override void OnColliderBuilt(ColliderBuildInfo collider)
        {
            // The value is as Blender wrote it, e.g. "METAL".
            if (!collider.CustomProperties.TryGetValue("surface", out object value) || value == null)
                return;

            PhysicsMaterial material = FindMaterial(value.ToString());
            if (material == null)
            {
                Debug.LogWarning($"[Hangar] No physics material for surface '{value}' on '{collider.Source.name}'.");
                return;
            }

            foreach (Collider built in collider.ColliderObject.GetComponents<Collider>())
                built.sharedMaterial = material;
        }

        PhysicsMaterial FindMaterial(string surface)
        {
            string key = surface.Trim().ToUpperInvariant();
            foreach (SurfaceMaterial entry in surfaceMaterials)
            {
                if (string.Equals(entry.surface, key, StringComparison.Ordinal))
                    return entry.material;
            }
            return null;
        }
    }
}
