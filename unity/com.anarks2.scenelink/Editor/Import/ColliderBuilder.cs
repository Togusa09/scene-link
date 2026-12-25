using System;
using System.Collections.Generic;
using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>The kind of collider built from a prefixed object.</summary>
    public enum ColliderShape
    {
        /// <summary>A convex <see cref="MeshCollider"/> on the object itself (<c>UCX_</c>, <c>MCDCX_</c>).</summary>
        Mesh,

        /// <summary>An oriented <see cref="BoxCollider"/> on a child object (<c>UBX_</c>).</summary>
        Box,

        /// <summary>A <see cref="SphereCollider"/> on a child object (<c>USP_</c>).</summary>
        Sphere,

        /// <summary>A <see cref="CapsuleCollider"/> along the fit's major axis, on a child object (<c>UCP_</c>).</summary>
        Capsule,
    }

    /// <summary>A collider that the import built, passed to <see cref="SceneLinkUnitySettings.OnColliderBuilt"/>.</summary>
    public sealed class ColliderBuildInfo
    {
        internal ColliderBuildInfo(GameObject source, GameObject colliderObject, ColliderShape shape, IReadOnlyDictionary<string, object> customProperties)
        {
            Source = source;
            ColliderObject = colliderObject;
            Shape = shape;
            CustomProperties = customProperties;
        }

        /// <summary>The imported object whose name has the collider prefix. Its renderers are disabled.</summary>
        public GameObject Source { get; }

        /// <summary>
        /// The object holding the collider: <see cref="Source"/> for a mesh collider, its
        /// <see cref="ColliderBuilder.PrimitiveColliderChildName"/> child for a primitive.
        /// </summary>
        public GameObject ColliderObject { get; }

        public ColliderShape Shape { get; }

        /// <summary>
        /// The SceneLink custom properties on <see cref="Source"/>, by config key (without the property
        /// prefix), with values as written in the file. Empty when it has none.
        /// </summary>
        public IReadOnlyDictionary<string, object> CustomProperties { get; }
    }

    /// <summary>
    /// Turns objects named with collider prefixes (<c>conventions.colliders</c>) into colliders:
    /// a mesh prefix gives a convex mesh collider, and the box, sphere and capsule prefixes give a
    /// primitive fitted to the object's vertices. The object's renderers are disabled.
    /// </summary>
    public sealed class ColliderBuilder
    {
        /// <summary>Name of the child that holds a primitive collider, so its fitted rotation doesn't touch the source.</summary>
        public const string PrimitiveColliderChildName = "__SL_PrimitiveCollider";

        static readonly IReadOnlyDictionary<string, object> NoProperties = new Dictionary<string, object>();
        static readonly HashSet<string> MissingLayerWarnings = new HashSet<string>(StringComparer.Ordinal);

        readonly string[] meshPrefixes;
        readonly string[] boxPrefixes;
        readonly string[] spherePrefixes;
        readonly string[] capsulePrefixes;

        public ColliderBuilder(Conventions conventions)
        {
            if (conventions == null)
                throw new ArgumentNullException(nameof(conventions));
            meshPrefixes = Upper(conventions.MeshColliderPrefixes);
            boxPrefixes = Upper(conventions.BoxColliderPrefixes);
            spherePrefixes = Upper(conventions.SphereColliderPrefixes);
            capsulePrefixes = Upper(conventions.CapsuleColliderPrefixes);
        }

        /// <summary>
        /// Layer name for every built collider object; empty or null keeps the imported layer.
        /// An unknown name is skipped with one warning.
        /// </summary>
        public string ColliderLayer { get; set; }

        /// <summary>The shape an object name asks for, or null when it has no collider prefix. Ignores case.</summary>
        public ColliderShape? ShapeFor(string objectName)
        {
            string upperName = (objectName ?? string.Empty).ToUpperInvariant();
            if (StartsWithAny(upperName, meshPrefixes))
                return ColliderShape.Mesh;
            if (StartsWithAny(upperName, boxPrefixes))
                return ColliderShape.Box;
            if (StartsWithAny(upperName, spherePrefixes))
                return ColliderShape.Sphere;
            if (StartsWithAny(upperName, capsulePrefixes))
                return ColliderShape.Capsule;
            return null;
        }

        /// <summary>
        /// Builds the colliders under <paramref name="root"/>, and calls <paramref name="onBuilt"/> for each.
        /// An object without a mesh, or with an empty one, gets no collider (its renderers are still disabled).
        /// </summary>
        /// <param name="customProperties">The SceneLink custom properties of each object, or null.</param>
        public void Build(
            GameObject root,
            IReadOnlyDictionary<GameObject, IReadOnlyDictionary<string, object>> customProperties,
            Action<ColliderBuildInfo> onBuilt)
        {
            if (root == null)
                return;

            foreach (Transform t in root.GetComponentsInChildren<Transform>(true))
            {
                if (t == null)
                    continue;

                ColliderShape? shape = ShapeFor(t.name);
                if (shape == null)
                    continue;

                GameObject colliderObject = shape == ColliderShape.Mesh
                    ? ConvertToMeshCollider(t.gameObject)
                    : ConvertToPrimitiveCollider(t.gameObject, shape.Value);
                if (colliderObject == null)
                    continue;

                ApplyLayer(t.gameObject);
                ApplyLayer(colliderObject);

                IReadOnlyDictionary<string, object> properties = null;
                if (customProperties != null)
                    customProperties.TryGetValue(t.gameObject, out properties);
                onBuilt?.Invoke(new ColliderBuildInfo(t.gameObject, colliderObject, shape.Value, properties ?? NoProperties));
            }
        }

        static string[] Upper(IReadOnlyList<string> prefixes)
        {
            var result = new string[prefixes.Count];
            for (int i = 0; i < result.Length; i++)
                result[i] = (prefixes[i] ?? string.Empty).ToUpperInvariant();
            return result;
        }

        static bool StartsWithAny(string value, string[] prefixes)
        {
            if (string.IsNullOrEmpty(value))
                return false;

            for (int i = 0; i < prefixes.Length; i++)
            {
                if (prefixes[i].Length > 0 && value.StartsWith(prefixes[i], StringComparison.Ordinal))
                    return true;
            }

            return false;
        }

        void ApplyLayer(GameObject go)
        {
            if (string.IsNullOrEmpty(ColliderLayer) || go == null)
                return;

            int layerIndex = LayerMask.NameToLayer(ColliderLayer);
            if (layerIndex >= 0)
                go.layer = layerIndex;
            else if (MissingLayerWarnings.Add(ColliderLayer))
                Debug.LogWarning($"[SceneLink] Collider layer '{ColliderLayer}' is not defined. Collider layers were left as imported.");
        }

        static void SuppressRendering(GameObject go)
        {
            foreach (Renderer renderer in go.GetComponents<Renderer>())
            {
                if (renderer != null)
                    renderer.enabled = false;
            }
        }

        static GameObject ConvertToMeshCollider(GameObject go)
        {
            SuppressRendering(go);

            MeshFilter meshFilter = go.GetComponent<MeshFilter>();
            if (meshFilter == null || meshFilter.sharedMesh == null)
                return null;

            MeshCollider meshCollider = go.GetComponent<MeshCollider>();
            if (meshCollider == null)
                meshCollider = go.AddComponent<MeshCollider>();

            meshCollider.sharedMesh = meshFilter.sharedMesh;
            meshCollider.convex = true;
            return go;
        }

        static GameObject ConvertToPrimitiveCollider(GameObject go, ColliderShape shape)
        {
            SuppressRendering(go);

            MeshFilter meshFilter = go.GetComponent<MeshFilter>();
            if (meshFilter == null || meshFilter.sharedMesh == null)
                return null;

            Vector3[] vertices = meshFilter.sharedMesh.vertices;
            if (vertices == null || vertices.Length == 0)
                return null;

            if (!ObbFitter.TryComputeOrientedFit(vertices, out ObbFitter.PrimitiveFitData fit))
            {
                Bounds fallback = meshFilter.sharedMesh.bounds;
                fit.Center = fallback.center;
                fit.Rotation = Quaternion.identity;
                fit.Size = MaxVector(fallback.size, 0.0001f);
                float fallbackRadius = Mathf.Max(fit.Size.x, Mathf.Max(fit.Size.y, fit.Size.z)) * 0.5f;
                fit.SphereRadius = Mathf.Max(0.0001f, fallbackRadius);
                fit.CapsuleRadius = fit.SphereRadius;
                fit.CapsuleHeight = Mathf.Max(2f * fit.CapsuleRadius, fit.Size.y);
            }

            Transform colliderTransform = GetOrCreatePrimitiveColliderChild(go.transform);
            RemoveColliders(go);
            RemoveColliders(colliderTransform.gameObject);

            colliderTransform.localPosition = fit.Center;
            colliderTransform.localRotation = fit.Rotation;
            colliderTransform.localScale = Vector3.one;

            GameObject holder = colliderTransform.gameObject;
            switch (shape)
            {
                case ColliderShape.Box:
                    BoxCollider box = holder.AddComponent<BoxCollider>();
                    box.center = Vector3.zero;
                    box.size = MaxVector(fit.Size, 0.0001f);
                    break;
                case ColliderShape.Sphere:
                    SphereCollider sphere = holder.AddComponent<SphereCollider>();
                    sphere.center = Vector3.zero;
                    sphere.radius = Mathf.Max(0.0001f, fit.SphereRadius);
                    break;
                default:
                    CapsuleCollider capsule = holder.AddComponent<CapsuleCollider>();
                    capsule.direction = 1;
                    capsule.center = Vector3.zero;
                    capsule.radius = Mathf.Max(0.0001f, fit.CapsuleRadius);
                    capsule.height = Mathf.Max(capsule.radius * 2f, fit.CapsuleHeight);
                    break;
            }

            return holder;
        }

        static Transform GetOrCreatePrimitiveColliderChild(Transform parent)
        {
            Transform existing = parent.Find(PrimitiveColliderChildName);
            if (existing != null)
                return existing;

            var child = new GameObject(PrimitiveColliderChildName);
            child.transform.SetParent(parent, false);
            return child.transform;
        }

        static void RemoveColliders(GameObject go)
        {
            foreach (Collider collider in go.GetComponents<Collider>())
            {
                if (collider != null)
                    UnityEngine.Object.DestroyImmediate(collider);
            }
        }

        static Vector3 MaxVector(Vector3 value, float min)
        {
            value.x = Mathf.Max(min, value.x);
            value.y = Mathf.Max(min, value.y);
            value.z = Mathf.Max(min, value.z);
            return value;
        }
    }
}
