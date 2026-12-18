using UnityEngine;

namespace SceneLink.Editor
{
    /// <summary>
    /// Fits an oriented box, sphere and capsule to a mesh's vertices, for colliders built from
    /// <c>UBX_</c>, <c>USP_</c> and <c>UCP_</c> objects. The capsule's axis is the fit's local Y,
    /// which is the vertices' major axis.
    /// </summary>
    public static class ObbFitter
    {
        private struct ProjectionData
        {
            public float MinX;
            public float MinY;
            public float MinZ;
            public float MaxX;
            public float MaxY;
            public float MaxZ;
            public float MaxDistSq;

            public float SizeX => MaxX - MinX;
            public float SizeY => MaxY - MinY;
            public float SizeZ => MaxZ - MinZ;
            public float Volume => Mathf.Max(0f, SizeX) * Mathf.Max(0f, SizeY) * Mathf.Max(0f, SizeZ);
        }

        public struct PrimitiveFitData
        {
            public Vector3 Center;
            public Quaternion Rotation;
            public Vector3 Size;
            public float SphereRadius;
            public float CapsuleRadius;
            public float CapsuleHeight;
        }

        public static bool TryComputeOrientedFit(Vector3[] vertices, out PrimitiveFitData fit)
        {
            fit = default;
            if (vertices == null || vertices.Length == 0)
            {
                return false;
            }

            Vector3 mean = Vector3.zero;
            for (int i = 0; i < vertices.Length; i++)
            {
                mean += vertices[i];
            }
            mean /= Mathf.Max(1, vertices.Length);

            Matrix4x4 covariance = ComputeCovariance(vertices, mean);

            Vector3 major = PowerIteration(covariance, Vector3.right);
            if (major.sqrMagnitude < 1e-8f)
            {
                major = Vector3.right;
            }

            float lambda = Vector3.Dot(major, covariance.MultiplyVector(major));
            Matrix4x4 deflated = SubtractOuter(covariance, major, lambda);

            Vector3 bestAxisX = Vector3.right;
            Vector3 bestAxisY = major;
            Vector3 bestAxisZ = Vector3.forward;
            ProjectionData bestProjection = default;
            bool hasProjection = false;

            TryEvaluateCandidate(PowerIteration(deflated, Vector3.up), major, vertices, mean, ref hasProjection, ref bestAxisX, ref bestAxisY, ref bestAxisZ, ref bestProjection);
            TryEvaluateCandidate(PowerIteration(deflated, Vector3.right), major, vertices, mean, ref hasProjection, ref bestAxisX, ref bestAxisY, ref bestAxisZ, ref bestProjection);
            TryEvaluateCandidate(PowerIteration(deflated, Vector3.forward), major, vertices, mean, ref hasProjection, ref bestAxisX, ref bestAxisY, ref bestAxisZ, ref bestProjection);
            TryEvaluateCandidate(Vector3.right, major, vertices, mean, ref hasProjection, ref bestAxisX, ref bestAxisY, ref bestAxisZ, ref bestProjection);
            TryEvaluateCandidate(Vector3.up, major, vertices, mean, ref hasProjection, ref bestAxisX, ref bestAxisY, ref bestAxisZ, ref bestProjection);
            TryEvaluateCandidate(Vector3.forward, major, vertices, mean, ref hasProjection, ref bestAxisX, ref bestAxisY, ref bestAxisZ, ref bestProjection);

            if (!hasProjection)
            {
                return false;
            }

            Quaternion rotation = Quaternion.LookRotation(bestAxisZ, bestAxisY);
            float centerX = (bestProjection.MinX + bestProjection.MaxX) * 0.5f;
            float centerY = (bestProjection.MinY + bestProjection.MaxY) * 0.5f;
            float centerZ = (bestProjection.MinZ + bestProjection.MaxZ) * 0.5f;
            Vector3 size = new Vector3(bestProjection.SizeX, bestProjection.SizeY, bestProjection.SizeZ);

            fit.Center = mean + bestAxisX * centerX + bestAxisY * centerY + bestAxisZ * centerZ;
            fit.Rotation = rotation;
            fit.Size = MaxVector(size, 0.0001f);
            fit.SphereRadius = Mathf.Max(0.0001f, Mathf.Sqrt(bestProjection.MaxDistSq));
            fit.CapsuleRadius = Mathf.Max(0.0001f, Mathf.Max(fit.Size.x, fit.Size.z) * 0.5f);
            fit.CapsuleHeight = Mathf.Max(fit.Size.y, fit.CapsuleRadius * 2f);
            return true;
        }

        private static void TryEvaluateCandidate(
            Vector3 candidateMid,
            Vector3 major,
            Vector3[] vertices,
            Vector3 mean,
            ref bool hasProjection,
            ref Vector3 bestAxisX,
            ref Vector3 bestAxisY,
            ref Vector3 bestAxisZ,
            ref ProjectionData bestProjection)
        {
            Vector3 axisY = major.normalized;
            Vector3 axisX = Orthogonalize(axisY, candidateMid);
            if (axisX.sqrMagnitude < 1e-8f)
            {
                return;
            }

            Vector3 axisZ = Vector3.Cross(axisY, axisX).normalized;
            if (axisZ.sqrMagnitude < 1e-8f)
            {
                return;
            }

            axisX = Vector3.Cross(axisZ, axisY).normalized;
            ProjectionData projection = Project(vertices, mean, axisX, axisY, axisZ);

            if (!hasProjection || projection.Volume < bestProjection.Volume)
            {
                hasProjection = true;
                bestAxisX = axisX;
                bestAxisY = axisY;
                bestAxisZ = axisZ;
                bestProjection = projection;
            }
        }

        private static Vector3 Orthogonalize(Vector3 axis, Vector3 vector)
        {
            Vector3 o = vector - axis * Vector3.Dot(vector, axis);
            if (o.sqrMagnitude < 1e-8f)
            {
                o = Vector3.up - axis * Vector3.Dot(Vector3.up, axis);
            }
            if (o.sqrMagnitude < 1e-8f)
            {
                o = Vector3.right - axis * Vector3.Dot(Vector3.right, axis);
            }
            if (o.sqrMagnitude < 1e-8f)
            {
                o = Vector3.forward - axis * Vector3.Dot(Vector3.forward, axis);
            }

            return o.normalized;
        }

        private static ProjectionData Project(Vector3[] vertices, Vector3 mean, Vector3 axisX, Vector3 axisY, Vector3 axisZ)
        {
            ProjectionData data = new ProjectionData
            {
                MinX = float.PositiveInfinity,
                MinY = float.PositiveInfinity,
                MinZ = float.PositiveInfinity,
                MaxX = float.NegativeInfinity,
                MaxY = float.NegativeInfinity,
                MaxZ = float.NegativeInfinity,
                MaxDistSq = 0f,
            };

            for (int i = 0; i < vertices.Length; i++)
            {
                Vector3 rel = vertices[i] - mean;
                float px = Vector3.Dot(rel, axisX);
                float py = Vector3.Dot(rel, axisY);
                float pz = Vector3.Dot(rel, axisZ);

                if (px < data.MinX) data.MinX = px;
                if (py < data.MinY) data.MinY = py;
                if (pz < data.MinZ) data.MinZ = pz;
                if (px > data.MaxX) data.MaxX = px;
                if (py > data.MaxY) data.MaxY = py;
                if (pz > data.MaxZ) data.MaxZ = pz;

                float distSq = rel.sqrMagnitude;
                if (distSq > data.MaxDistSq)
                {
                    data.MaxDistSq = distSq;
                }
            }

            return data;
        }

        private static Matrix4x4 ComputeCovariance(Vector3[] vertices, Vector3 mean)
        {
            Matrix4x4 m = Matrix4x4.zero;
            float invN = 1f / Mathf.Max(1, vertices.Length);

            for (int i = 0; i < vertices.Length; i++)
            {
                Vector3 d = vertices[i] - mean;
                m.m00 += d.x * d.x;
                m.m01 += d.x * d.y;
                m.m02 += d.x * d.z;
                m.m10 += d.y * d.x;
                m.m11 += d.y * d.y;
                m.m12 += d.y * d.z;
                m.m20 += d.z * d.x;
                m.m21 += d.z * d.y;
                m.m22 += d.z * d.z;
            }

            m.m00 *= invN;
            m.m01 *= invN;
            m.m02 *= invN;
            m.m10 *= invN;
            m.m11 *= invN;
            m.m12 *= invN;
            m.m20 *= invN;
            m.m21 *= invN;
            m.m22 *= invN;
            m.m33 = 1f;
            return m;
        }

        private static Vector3 PowerIteration(Matrix4x4 m, Vector3 initial)
        {
            Vector3 v = initial.normalized;
            if (v.sqrMagnitude < 1e-8f)
            {
                v = Vector3.right;
            }

            for (int i = 0; i < 16; i++)
            {
                Vector3 next = m.MultiplyVector(v);
                if (next.sqrMagnitude < 1e-12f)
                {
                    break;
                }
                v = next.normalized;
            }

            return v;
        }

        private static Matrix4x4 SubtractOuter(Matrix4x4 matrix, Vector3 axis, float scale)
        {
            matrix.m00 -= scale * axis.x * axis.x;
            matrix.m01 -= scale * axis.x * axis.y;
            matrix.m02 -= scale * axis.x * axis.z;
            matrix.m10 -= scale * axis.y * axis.x;
            matrix.m11 -= scale * axis.y * axis.y;
            matrix.m12 -= scale * axis.y * axis.z;
            matrix.m20 -= scale * axis.z * axis.x;
            matrix.m21 -= scale * axis.z * axis.y;
            matrix.m22 -= scale * axis.z * axis.z;
            return matrix;
        }

        private static Vector3 MaxVector(Vector3 value, float min)
        {
            value.x = Mathf.Max(min, value.x);
            value.y = Mathf.Max(min, value.y);
            value.z = Mathf.Max(min, value.z);
            return value;
        }
    }
}
