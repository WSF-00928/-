// bforge runtime: demo driver for multi-clip characters (bosses) - cycles idle -> move -> attack -> roar -> hit -> fly
// through the Animator parameters BforgeKit creates (Speed float, Attack/Roar/Hit/Fly triggers, Dead bool).
// Steps whose trigger the controller lacks (e.g. Fly on a wingless creature) are skipped.
// Put it on the character in a test scene; remove it when your own AI drives the Animator.
using UnityEngine;

namespace Bforge
{
    public class BforgeStateDemo : MonoBehaviour
    {
        public float idleSeconds = 2f, moveSeconds = 3f, gapSeconds = 1.2f;
        public bool dieAtEnd = false;
        public string current;
        Animator anim;
        float t;
        int step;

        static readonly string[] Steps = { "idle", "move", "Attack", "Roar", "Hit", "Fly" };

        void Start() { anim = GetComponent<Animator>(); }

        bool Has(string p)
        {
            foreach (var x in anim.parameters) if (x.name == p) return true;
            return false;
        }

        void Update()
        {
            if (anim == null) return;
            t += Time.deltaTime;
            string s = Steps[step % Steps.Length];
            if (s == "move" && moveSeconds <= 0f) { step++; return; }   // stationary (arena): never touch Speed -> no idle->move blend drift
            if (s != "idle" && s != "move" && !Has(s)) { step++; return; }
            float dur = s == "idle" ? idleSeconds : s == "move" ? moveSeconds : gapSeconds + 1.5f;
            if (current != s)                                // entering a step
            {
                current = s;
                anim.SetFloat("Speed", s == "move" ? 1f : 0f);
                if (s != "idle" && s != "move" && Has(s)) anim.SetTrigger(s);
            }
            if (t >= dur)
            {
                t = 0f;
                step++;
                if (dieAtEnd && step == Steps.Length && Has("Dead")) { anim.SetBool("Dead", true); enabled = false; }
            }
        }
    }
}
