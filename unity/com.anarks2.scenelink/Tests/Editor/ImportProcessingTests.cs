using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace SceneLink.Editor.Tests
{
    public class ColliderBuilderTests
    {
        readonly List<Object> created = new List<Object>();

        [TearDown]
        public void TearDown()
        {
            foreach (var item in created)
            {
                if (item != null)
                    Object.DestroyImmediate(item);
            }
            created.Clear();
        }

        static SceneLinkConfig Space1 => SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));

        GameObject Root()
        {
            var root = new GameObject("Model_Test_Hull");
            created.Add(root);
            return root;
        }

        GameObject MeshChild(GameObject parent, string name, Vector3 halfSize)
        {
            var mesh = new Mesh { name = name };
            var vertices = new List<Vector3>();
            for (int i = 0; i < 8; i++)
                vertices.Add(Vector3.Scale(halfSize, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1)));
            mesh.SetVertices(vertices);
            mesh.SetTriangles(new[] { 0, 1, 2, 1, 3, 2, 4, 6, 5, 5, 6, 7, 0, 4, 1, 1, 4, 5, 2, 3, 6, 3, 7, 6, 0, 2, 4, 2, 6, 4, 1, 5, 3, 3, 5, 7 }, 0);
            mesh.RecalculateBounds();
            created.Add(mesh);

            var child = new GameObject(name);
            child.transform.SetParent(parent.transform, false);
            child.AddComponent<MeshFilter>().sharedMesh = mesh;
            child.AddComponent<MeshRenderer>();
            return child;
        }

        [Test]
        public void ShapesComeFromTheConfigPrefixes_IgnoringCase()
        {
            var builder = new ColliderBuilder(Space1.Conventions);
            Assert.That(builder.ShapeFor("UCX_Hull"), Is.EqualTo(ColliderShape.Mesh));
            Assert.That(builder.ShapeFor("mcdcx_Hull"), Is.EqualTo(ColliderShape.Mesh));
            Assert.That(builder.ShapeFor("UBX_Crate"), Is.EqualTo(ColliderShape.Box));
            Assert.That(builder.ShapeFor("usp_Ball"), Is.EqualTo(ColliderShape.Sphere));
            Assert.That(builder.ShapeFor("UCP_Pipe"), Is.EqualTo(ColliderShape.Capsule));
            Assert.That(builder.ShapeFor("Hull"), Is.Null);
            Assert.That(builder.ShapeFor(null), Is.Null);
        }

        [Test]
        public void ConfigCanChangeThePrefixes()
        {
            var config = SceneLinkConfigLoader.Parse(@"{
                ""schemaVersion"": ""1.0"",
                ""project"": { ""name"": ""Custom"" },
                ""assetTypes"": { ""GENERAL"": { ""label"": ""General"", ""pathTemplate"": ""Assets/Models"" } },
                ""conventions"": { ""colliders"": { ""mesh"": [""COL_""], ""box"": [], ""sphere"": [""BALL_""], ""capsule"": [] } }
            }");
            var builder = new ColliderBuilder(config.Conventions);
            Assert.That(builder.ShapeFor("COL_Hull"), Is.EqualTo(ColliderShape.Mesh));
            Assert.That(builder.ShapeFor("UCX_Hull"), Is.Null);
            Assert.That(builder.ShapeFor("UBX_Crate"), Is.Null);
            Assert.That(builder.ShapeFor("BALL_x"), Is.EqualTo(ColliderShape.Sphere));
        }

        [Test]
        public void BuildsEachShape_HidesTheSource_AndReportsIt()
        {
            var root = Root();
            var hull = MeshChild(root, "UCX_Hull", new Vector3(2f, 1f, 1f));
            var box = MeshChild(root, "UBX_Crate", new Vector3(1f, 0.5f, 0.25f));
            var sphere = MeshChild(root, "USP_Ball", Vector3.one);
            // Long along X: ObbFitter's power iteration starts from X, so an exactly axis-aligned mesh
            // long along Y or Z keeps X as its major axis (behaviour kept from Space1's fitter).
            var capsule = MeshChild(root, "UCP_Pipe", new Vector3(2f, 0.25f, 0.25f));
            var visual = MeshChild(root, "Hull", Vector3.one);
            var properties = new Dictionary<GameObject, IReadOnlyDictionary<string, object>>
            {
                [box] = new Dictionary<string, object> { ["collision_domain"] = "MOVABLE" },
            };

            var reported = new List<ColliderBuildInfo>();
            new ColliderBuilder(Space1.Conventions).Build(root, properties, reported.Add);

            Assert.That(hull.GetComponent<MeshCollider>().convex, Is.True);
            Assert.That(hull.GetComponent<MeshRenderer>().enabled, Is.False);

            var boxHolder = box.transform.Find(ColliderBuilder.PrimitiveColliderChildName);
            Assert.That(boxHolder, Is.Not.Null);
            var boxCollider = boxHolder.GetComponent<BoxCollider>();
            Vector3 size = boxCollider.size;
            Assert.That(Mathf.Max(size.x, Mathf.Max(size.y, size.z)), Is.EqualTo(2f).Within(1e-3f));
            Assert.That(size.x * size.y * size.z, Is.EqualTo(1f).Within(1e-3f));
            Assert.That(box.GetComponent<MeshRenderer>().enabled, Is.False);

            Assert.That(sphere.transform.Find(ColliderBuilder.PrimitiveColliderChildName).GetComponent<SphereCollider>().radius,
                Is.EqualTo(Mathf.Sqrt(3f)).Within(1e-3f));
            var capsuleCollider = capsule.transform.Find(ColliderBuilder.PrimitiveColliderChildName).GetComponent<CapsuleCollider>();
            Assert.That(capsuleCollider.height, Is.EqualTo(4f).Within(1e-3f));
            Assert.That(capsuleCollider.radius, Is.EqualTo(0.25f).Within(1e-3f));

            Assert.That(visual.GetComponent<Collider>(), Is.Null);
            Assert.That(visual.GetComponent<MeshRenderer>().enabled, Is.True);

            Assert.That(reported.Count, Is.EqualTo(4));
            var hullInfo = reported.Find(info => info.Source == hull);
            Assert.That(hullInfo.Shape, Is.EqualTo(ColliderShape.Mesh));
            Assert.That(hullInfo.ColliderObject, Is.SameAs(hull));
            Assert.That(hullInfo.CustomProperties, Is.Empty);
            var boxInfo = reported.Find(info => info.Source == box);
            Assert.That(boxInfo.Shape, Is.EqualTo(ColliderShape.Box));
            Assert.That(boxInfo.ColliderObject, Is.SameAs(boxHolder.gameObject));
            Assert.That(boxInfo.CustomProperties["collision_domain"], Is.EqualTo("MOVABLE"));
        }

        [Test]
        public void ReplacesImportedCollidersOnPrimitives()
        {
            var root = Root();
            var box = MeshChild(root, "UBX_Crate", Vector3.one);
            box.AddComponent<SphereCollider>();

            new ColliderBuilder(Space1.Conventions).Build(root, null, null);

            Assert.That(box.GetComponents<Collider>(), Is.Empty);
            Assert.That(box.transform.Find(ColliderBuilder.PrimitiveColliderChildName).GetComponents<Collider>().Length, Is.EqualTo(1));
        }

        [Test]
        public void ObjectsWithoutAMeshGetNoCollider()
        {
            var root = Root();
            var empty = new GameObject("UBX_Empty");
            empty.transform.SetParent(root.transform, false);

            var reported = new List<ColliderBuildInfo>();
            new ColliderBuilder(Space1.Conventions).Build(root, null, reported.Add);

            Assert.That(reported, Is.Empty);
            Assert.That(empty.transform.childCount, Is.Zero);
        }
    }

    public class CustomPropertyReaderTests
    {
        static SceneLinkConfig Space1 => SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));

        [Test]
        public void ReadsConfiguredPropertiesByKey_IgnoringCase()
        {
            var found = new CustomPropertyReader(Space1).Read(
                new[] { "SceneLink_Collision_Domain", "scenelink_faction", "unrelated" },
                new object[] { "MOVABLE", "ARES", 3 });

            Assert.That(found.Count, Is.EqualTo(1), "only customProperties are read, not every definition");
            Assert.That(found["collision_domain"], Is.EqualTo("MOVABLE"));
        }

        [Test]
        public void ReadsLegacyPrefixes_ButTheCurrentPrefixWins()
        {
            var reader = new CustomPropertyReader(Space1);
            Assert.That(reader.Read(new[] { "space1_collision_domain" }, new object[] { "INTERNAL" })["collision_domain"], Is.EqualTo("INTERNAL"));
            Assert.That(
                reader.Read(new[] { "scenelink_collision_domain", "space1_collision_domain" }, new object[] { "MOVABLE", "INTERNAL" })["collision_domain"],
                Is.EqualTo("MOVABLE"));
        }

        [Test]
        public void ToleratesMismatchedArrays()
        {
            var reader = new CustomPropertyReader(Space1);
            Assert.That(reader.Read(null, null), Is.Empty);
            Assert.That(reader.Read(new[] { "scenelink_collision_domain" }, new object[0]), Is.Empty);
        }
    }

    public class AssemblyTargetTests
    {
        static SceneLinkConfig Space1 => SceneLinkConfigLoader.Load(Fixtures.PathOf("space1.json"));

        [Test]
        public void SpacecraftPartsBelongToTheirShipFolder()
        {
            var matcher = new PathTemplateMatcher(Space1);
            var target = AssemblyBuilder.FindTarget(matcher, "Assets/_Game/Spacecraft/Legacy/EscapePod/Models/Model_EscapePod_Hull.fbx");

            Assert.That(target, Is.Not.Null);
            Assert.That(target.AssetType.Key, Is.EqualTo("SPACECRAFT"));
            Assert.That(target.Root, Is.EqualTo("Assets/_Game/Spacecraft/Legacy/EscapePod"));
            Assert.That(target.ModelsFolder, Is.EqualTo("Assets/_Game/Spacecraft/Legacy/EscapePod/Models"));
            Assert.That(target.Name, Is.EqualTo("EscapePod"));
            Assert.That(target, Is.EqualTo(AssemblyBuilder.FindTarget(matcher, "Assets/_Game/Spacecraft/Legacy/EscapePod/Models/Sub/Model_EscapePod_Deck.fbx")));
        }

        [Test]
        public void AssetTypesWithoutAnAssemblyHaveNoTarget()
        {
            var matcher = new PathTemplateMatcher(Space1);
            Assert.That(AssemblyBuilder.FindTarget(matcher, "Assets/_Game/Splicing/Factions/Legacy/Core/Models/Model_Plug_Legacy_Core.fbx"), Is.Null);
            Assert.That(AssemblyBuilder.FindTarget(matcher, "Assets/_Game/Models/Battery.fbx"), Is.Null);
        }

        [Test]
        public void NameFallsBackToTheFolderName()
        {
            var config = SceneLinkConfigLoader.Parse(@"{
                ""schemaVersion"": ""1.0"",
                ""project"": { ""name"": ""Props"" },
                ""assetTypes"": { ""KIT"": { ""label"": ""Kit"", ""pathTemplate"": ""Assets/Kits/Crate/Models"", ""assembly"": { ""enabled"": true } } }
            }");
            var target = AssemblyBuilder.FindTarget(new PathTemplateMatcher(config), "Assets/Kits/Crate/Models/Model_Crate_Lid.fbx");
            Assert.That(target.Name, Is.EqualTo("Crate"));
            Assert.That(target.Root, Is.EqualTo("Assets/Kits/Crate"));
        }

        [TestCase("", true)]
        [TestCase(@", ""combinedPrefab"": true", true)]
        [TestCase(@", ""combinedPrefab"": false", false)]
        public void PartPrefabsAreMadeWithOrWithoutACombinedPrefab(string option, bool combined)
        {
            var config = SceneLinkConfigLoader.Parse(@"{
                ""schemaVersion"": ""1.0"",
                ""project"": { ""name"": ""Props"" },
                ""assetTypes"": { ""KIT"": { ""label"": ""Kit"", ""pathTemplate"": ""Assets/Kits/{name}/Models"", ""assembly"": { ""enabled"": true" + option + @" } } }
            }");
            var target = AssemblyBuilder.FindTarget(new PathTemplateMatcher(config), "Assets/Kits/Crate/Models/Model_Crate_Lid.fbx");
            Assert.That(target, Is.Not.Null);
            Assert.That(target.AssetType.Assembly.CombinedPrefab, Is.EqualTo(combined));
        }

        [Test]
        public void DisabledAssembliesHaveNoTarget()
        {
            var config = SceneLinkConfigLoader.Parse(@"{
                ""schemaVersion"": ""1.0"",
                ""project"": { ""name"": ""Props"" },
                ""assetTypes"": { ""KIT"": { ""label"": ""Kit"", ""pathTemplate"": ""Assets/Kits/{name}/Models"", ""assembly"": { ""enabled"": false } } }
            }");
            Assert.That(AssemblyBuilder.FindTarget(new PathTemplateMatcher(config), "Assets/Kits/Crate/Models/Model_Crate_Lid.fbx"), Is.Null);
        }

        [Test]
        public void MarkerCompensationFollowsTheUpAxis()
        {
            Assert.That(Quaternion.Angle(AssemblyBuilder.MarkerAxisCompensation("Z"), Quaternion.Euler(90f, 0f, 0f)), Is.LessThan(1e-3f));
            Assert.That(Quaternion.Angle(AssemblyBuilder.MarkerAxisCompensation("Y"), Quaternion.identity), Is.LessThan(1e-3f));
            Assert.Throws<System.NotSupportedException>(() => AssemblyBuilder.MarkerAxisCompensation("-X"));
        }
    }

    public class ConfigDependencyTests
    {
        [Test]
        public void HashFollowsTheFileContent()
        {
            string file = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "SceneLinkDependency_" + System.Guid.NewGuid().ToString("N") + ".json");
            try
            {
                System.IO.File.WriteAllText(file, "{\"a\":1}");
                var first = SceneLinkConfigDependency.ComputeHash(file);
                Assert.That(SceneLinkConfigDependency.ComputeHash(file), Is.EqualTo(first));
                System.IO.File.WriteAllText(file, "{\"a\":2}");
                Assert.That(SceneLinkConfigDependency.ComputeHash(file), Is.Not.EqualTo(first));
                System.IO.File.Delete(file);
                Assert.That(SceneLinkConfigDependency.ComputeHash(file), Is.Not.EqualTo(first));
            }
            finally
            {
                if (System.IO.File.Exists(file))
                    System.IO.File.Delete(file);
            }
        }
    }
}
