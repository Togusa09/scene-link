using System;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace SceneLink.Editor.Tests
{
    /// <summary>Moved from Space1's BlenderObbFitterTests.</summary>
    public class ObbFitterTests
    {
        [Test]
        public void TryComputeOrientedFit_EmptyVertices_ReturnsFalse()
        {
            bool ok = ObbFitter.TryComputeOrientedFit(System.Array.Empty<Vector3>(), out var fit);

            Assert.IsFalse(ok);
            Assert.AreEqual(Vector3.zero, fit.Size);
        }

        [Test]
        public void TryComputeOrientedFit_RotatedBox_ReturnsFinitePositiveValues()
        {
            Vector3 half = new Vector3(2f, 1f, 0.5f);
            Quaternion rotation = Quaternion.Euler(0f, 35f, 20f);
            Vector3[] vertices =
            {
                rotation * new Vector3(-half.x, -half.y, -half.z),
                rotation * new Vector3(-half.x, -half.y,  half.z),
                rotation * new Vector3(-half.x,  half.y, -half.z),
                rotation * new Vector3(-half.x,  half.y,  half.z),
                rotation * new Vector3( half.x, -half.y, -half.z),
                rotation * new Vector3( half.x, -half.y,  half.z),
                rotation * new Vector3( half.x,  half.y, -half.z),
                rotation * new Vector3( half.x,  half.y,  half.z),
            };

            bool ok = ObbFitter.TryComputeOrientedFit(vertices, out var fit);

            Assert.IsTrue(ok);
            Assert.Greater(fit.Size.x, 0f);
            Assert.Greater(fit.Size.y, 0f);
            Assert.Greater(fit.Size.z, 0f);
            Assert.Greater(fit.SphereRadius, 0f);
            Assert.Greater(fit.CapsuleRadius, 0f);
            Assert.GreaterOrEqual(fit.CapsuleHeight, fit.CapsuleRadius * 2f);
            Assert.False(float.IsNaN(fit.Rotation.x) || float.IsNaN(fit.Rotation.y) || float.IsNaN(fit.Rotation.z) || float.IsNaN(fit.Rotation.w));
        }

        [Test]
        public void TryComputeOrientedFit_PlanarVertices_StillProducesClampedFit()
        {
            Vector3[] vertices =
            {
                new Vector3(-2f, 0f, -1f),
                new Vector3( 2f, 0f, -1f),
                new Vector3(-2f, 0f,  1f),
                new Vector3( 2f, 0f,  1f),
                new Vector3( 0f, 0f,  0f),
            };

            bool ok = ObbFitter.TryComputeOrientedFit(vertices, out var fit);

            Assert.IsTrue(ok);
            Assert.GreaterOrEqual(fit.Size.x, 0.0001f);
            Assert.GreaterOrEqual(fit.Size.y, 0.0001f);
            Assert.GreaterOrEqual(fit.Size.z, 0.0001f);
            Assert.GreaterOrEqual(fit.SphereRadius, 0.0001f);
        }

        [Test]
        public void TryComputeOrientedFit_MultipleObjects_RotationPermutations_AreOrderIndependent()
        {
            var cases = new (string Id, Vector3 Half, Quaternion Rotation, Vector3 Center)[]
            {
                ("one_x", new Vector3(2.0f, 1.2f, 0.7f), Quaternion.Euler(33f, 0f, 0f), new Vector3(0f, 0f, 0f)),
                ("one_y", new Vector3(1.8f, 0.9f, 0.6f), Quaternion.Euler(0f, 51f, 0f), new Vector3(5f, -1f, 2f)),
                ("one_z", new Vector3(2.1f, 0.8f, 0.5f), Quaternion.Euler(0f, 0f, 67f), new Vector3(-4f, 3f, -2f)),
                ("two_xy", new Vector3(1.5f, 0.7f, 0.4f), Quaternion.Euler(29f, 42f, 0f), new Vector3(10f, -3f, 1f)),
                ("two_xz", new Vector3(1.7f, 0.6f, 0.45f), Quaternion.Euler(35f, 0f, 24f), new Vector3(-8f, 2f, 6f)),
                ("two_yz", new Vector3(1.9f, 1.1f, 0.3f), Quaternion.Euler(0f, 57f, 31f), new Vector3(3f, 4f, -7f)),
                ("three", new Vector3(2.3f, 1.0f, 0.55f), Quaternion.Euler(22f, 38f, 49f), new Vector3(-6f, -5f, 9f)),
            };

            Dictionary<string, ObbFitter.PrimitiveFitData> forward = ComputeFitsInOrder(cases);

            Array.Reverse(cases);
            Dictionary<string, ObbFitter.PrimitiveFitData> reverse = ComputeFitsInOrder(cases);

            foreach ((string id, _, _, _) in cases)
            {
                AssertFitsApproximatelyEqual(forward[id], reverse[id], id);
            }
        }

        [Test]
        public void TryComputeOrientedFit_OneAxisObjects_DoNotBleedAcrossCalls()
        {
            var targets = new (string Id, Vector3 Half, Quaternion Rotation, Vector3 Center)[]
            {
                ("tx", new Vector3(2.2f, 1.1f, 0.5f), Quaternion.Euler(41f, 0f, 0f), new Vector3(0f, 0f, 0f)),
                ("ty", new Vector3(2.0f, 1.0f, 0.7f), Quaternion.Euler(0f, 36f, 0f), new Vector3(1f, 2f, 3f)),
                ("tz", new Vector3(1.9f, 0.9f, 0.6f), Quaternion.Euler(0f, 0f, 58f), new Vector3(-3f, -2f, 4f)),
            };

            var distractors = new (Vector3 Half, Quaternion Rotation, Vector3 Center)[]
            {
                (new Vector3(1.4f, 0.8f, 0.4f), Quaternion.Euler(18f, 42f, 27f), new Vector3(4f, -1f, 0f)),
                (new Vector3(1.6f, 0.9f, 0.35f), Quaternion.Euler(31f, 17f, 53f), new Vector3(-5f, 3f, -2f)),
                (new Vector3(1.3f, 0.7f, 0.5f), Quaternion.Euler(47f, 26f, 12f), new Vector3(2f, -4f, 6f)),
            };

            foreach ((string id, Vector3 half, Quaternion rotation, Vector3 center) in targets)
            {
                Vector3[] targetVertices = BuildBoxVertices(half, rotation, center);
                Vector3 expectedMajor = (rotation * Vector3.right).normalized;

                bool baselineOk = ObbFitter.TryComputeOrientedFit(targetVertices, out var baselineFit);
                Assert.IsTrue(baselineOk, $"Baseline fit failed for {id}");
                AssertMajorAxisAligned(baselineFit, expectedMajor, id + " baseline");

                for (int i = 0; i < distractors.Length; i++)
                {
                    Vector3[] distractorVertices = BuildBoxVertices(distractors[i].Half, distractors[i].Rotation, distractors[i].Center);
                    bool distractorOk = ObbFitter.TryComputeOrientedFit(distractorVertices, out _);
                    Assert.IsTrue(distractorOk, $"Distractor fit failed at index {i} for {id}");
                }

                bool postOk = ObbFitter.TryComputeOrientedFit(targetVertices, out var postFit);
                Assert.IsTrue(postOk, $"Post-distractor fit failed for {id}");
                AssertMajorAxisAligned(postFit, expectedMajor, id + " post");
                AssertFitsApproximatelyEqual(baselineFit, postFit, id);
            }
        }

        private static void AssertMajorAxisAligned(ObbFitter.PrimitiveFitData fit, Vector3 expectedMajor, string id)
        {
            Vector3 fittedMajor = (fit.Rotation * Vector3.up).normalized;
            float alignment = Mathf.Abs(Vector3.Dot(fittedMajor, expectedMajor));
            Assert.GreaterOrEqual(alignment, 0.999f, $"Major axis alignment mismatch for {id}");
        }

        private static Dictionary<string, ObbFitter.PrimitiveFitData> ComputeFitsInOrder((string Id, Vector3 Half, Quaternion Rotation, Vector3 Center)[] cases)
        {
            Dictionary<string, ObbFitter.PrimitiveFitData> result = new Dictionary<string, ObbFitter.PrimitiveFitData>(cases.Length);
            for (int i = 0; i < cases.Length; i++)
            {
                Vector3[] vertices = BuildBoxVertices(cases[i].Half, cases[i].Rotation, cases[i].Center);
                bool ok = ObbFitter.TryComputeOrientedFit(vertices, out var fit);
                Assert.IsTrue(ok, $"Fit failed for {cases[i].Id}");
                AssertFitFiniteAndPositive(fit, cases[i].Id);
                result[cases[i].Id] = fit;
            }

            return result;
        }

        private static void AssertFitFiniteAndPositive(ObbFitter.PrimitiveFitData fit, string id)
        {
            Assert.GreaterOrEqual(fit.Size.x, 0.0001f, $"Invalid size.x for {id}");
            Assert.GreaterOrEqual(fit.Size.y, 0.0001f, $"Invalid size.y for {id}");
            Assert.GreaterOrEqual(fit.Size.z, 0.0001f, $"Invalid size.z for {id}");
            Assert.GreaterOrEqual(fit.SphereRadius, 0.0001f, $"Invalid sphere radius for {id}");
            Assert.GreaterOrEqual(fit.CapsuleRadius, 0.0001f, $"Invalid capsule radius for {id}");
            Assert.GreaterOrEqual(fit.CapsuleHeight, fit.CapsuleRadius * 2f, $"Invalid capsule height for {id}");
            Assert.IsFalse(float.IsNaN(fit.Rotation.x) || float.IsNaN(fit.Rotation.y) || float.IsNaN(fit.Rotation.z) || float.IsNaN(fit.Rotation.w), $"Rotation has NaN for {id}");
        }

        private static void AssertFitsApproximatelyEqual(ObbFitter.PrimitiveFitData a, ObbFitter.PrimitiveFitData b, string id)
        {
            const float posTol = 1e-4f;
            const float sizeTol = 1e-4f;
            const float scalarTol = 1e-4f;

            Assert.LessOrEqual(Vector3.Distance(a.Center, b.Center), posTol, $"Center mismatch for {id}");
            Assert.LessOrEqual(Vector3.Distance(a.Size, b.Size), sizeTol, $"Size mismatch for {id}");
            Assert.LessOrEqual(Mathf.Abs(a.SphereRadius - b.SphereRadius), scalarTol, $"SphereRadius mismatch for {id}");
            Assert.LessOrEqual(Mathf.Abs(a.CapsuleRadius - b.CapsuleRadius), scalarTol, $"CapsuleRadius mismatch for {id}");
            Assert.LessOrEqual(Mathf.Abs(a.CapsuleHeight - b.CapsuleHeight), scalarTol, $"CapsuleHeight mismatch for {id}");

            float dot = Mathf.Abs(Quaternion.Dot(a.Rotation, b.Rotation));
            Assert.GreaterOrEqual(dot, 0.9999f, $"Rotation mismatch for {id}");
        }

        private static Vector3[] BuildBoxVertices(Vector3 half, Quaternion rotation, Vector3 center)
        {
            return new[]
            {
                center + rotation * new Vector3(-half.x, -half.y, -half.z),
                center + rotation * new Vector3(-half.x, -half.y,  half.z),
                center + rotation * new Vector3(-half.x,  half.y, -half.z),
                center + rotation * new Vector3(-half.x,  half.y,  half.z),
                center + rotation * new Vector3( half.x, -half.y, -half.z),
                center + rotation * new Vector3( half.x, -half.y,  half.z),
                center + rotation * new Vector3( half.x,  half.y, -half.z),
                center + rotation * new Vector3( half.x,  half.y,  half.z),
            };
        }
    }
}
