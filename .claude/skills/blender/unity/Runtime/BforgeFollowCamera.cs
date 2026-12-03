// bforge runtime: keeps a root-motion character in frame (the walk clip travels forward forever).
// The offset is in the target's space, so the default (0, 1.35, 3.4) looks at the character's front.
using UnityEngine;

namespace Bforge
{
    public class BforgeFollowCamera : MonoBehaviour
    {
        public Transform target;
        [Tooltip("Camera position relative to the target, in the target's local space (+Z = in front).")]
        public Vector3 offset = new Vector3(0f, 1.35f, 3.4f);
        public float lookHeight = 0.95f;
        [Tooltip("Seconds to catch up (0 = rigid).")]
        public float smoothTime = 0.25f;
        Vector3 vel;

        void LateUpdate()
        {
            if (target == null) return;
            var want = target.TransformPoint(offset);
            transform.position = smoothTime > 0f ? Vector3.SmoothDamp(transform.position, want, ref vel, smoothTime) : want;
            transform.LookAt(target.position + Vector3.up * lookHeight);
        }
    }
}
