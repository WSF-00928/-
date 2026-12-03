// bforge runtime: swap intact -> torn mesh when the walk clip reaches the tear time.
// Blender's procedural tear (Geometry Nodes) cannot travel through FBX, so bforge exports
// two static skinned meshes (<mesh> and <mesh>_Torn) and this component switches them.
using UnityEngine;

namespace Bforge
{
    [DisallowMultipleComponent]
    public class BforgeTearSwap : MonoBehaviour
    {
        public Renderer intact;
        public Renderer torn;
        [Tooltip("Seconds into the clip (from the .bforge.json manifest).")]
        public float tearTime = 3.167f;
        public Animator animator;
        [Tooltip("Length of the looping clip; 0 = use time since start.")]
        public float clipLength;
        [Tooltip("Stay torn after the clip loops (a torn stocking does not repair itself).")]
        public bool persistAfterLoop = true;

        bool isTorn;

        void Start()
        {
            SetTorn(false);
        }

        void Update()
        {
            if (isTorn && persistAfterLoop) return;
            bool shouldBeTorn = CurrentTime() >= tearTime;
            if (shouldBeTorn != isTorn) SetTorn(shouldBeTorn);
        }

        float CurrentTime()
        {
            if (animator != null && clipLength > 0f && animator.runtimeAnimatorController != null)
            {
                var st = animator.GetCurrentAnimatorStateInfo(0);
                return (st.normalizedTime % 1f) * clipLength;
            }
            return Time.timeSinceLevelLoad;
        }

        public void SetTorn(bool value)
        {
            isTorn = value;
            if (intact != null) intact.enabled = !value;
            if (torn != null) torn.enabled = value;
        }
    }
}
