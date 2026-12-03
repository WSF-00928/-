// bforge runtime: the Blender scene wind (speed, direction, gusts, turbulence) applied to Unity Cloth.
// Blender WIND force fields do not export; this reproduces them as Cloth external/random acceleration.
// accelPerMps is a calibration factor (Unity Cloth units are not SI): 1.2 makes a 7 m/s wind lift a
// coat hem / scarf tail visibly without flipping it, matching the Blender preview.
using UnityEngine;

namespace Bforge
{
    public class BforgeWind : MonoBehaviour
    {
        [Tooltip("World-space direction the wind blows TOWARD (manifest wind.dir_unity).")]
        public Vector3 direction = Vector3.right;
        public float speed = 7f;
        [Range(0f, 1f)] public float gust = 0.35f;
        public float gustPeriod = 3f;
        [Range(0f, 1f)] public float turbulence = 0.3f;
        public float accelPerMps = 1.2f;
        public Cloth[] cloths;

        void Start()
        {
            if (cloths == null || cloths.Length == 0) cloths = GetComponentsInChildren<Cloth>(true);
        }

        void Update()
        {
            float t = Time.time;
            // gust: smooth noise around 1 (+/- gust), period ~ gustPeriod seconds
            float g = 1f + gust * 2f * (Mathf.PerlinNoise(t / Mathf.Max(gustPeriod, 0.1f), 0.37f) - 0.5f) * 2f;
            // direction wobble: +/- 20 deg * turbulence around the vertical axis
            float yaw = turbulence * 20f * (Mathf.PerlinNoise(t / Mathf.Max(gustPeriod * 1.5f, 0.1f), 5.1f) - 0.5f) * 2f;
            Vector3 dir = Quaternion.Euler(0f, yaw, 0f) * direction.normalized;
            Vector3 a = dir * (speed * accelPerMps * Mathf.Max(0f, g));
            foreach (var c in cloths)
            {
                if (c == null) continue;
                c.externalAcceleration = a;
                c.randomAcceleration = a * turbulence;
            }
        }
    }
}
