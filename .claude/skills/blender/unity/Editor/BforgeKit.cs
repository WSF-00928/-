// bforge Unity kit: turn a bforge FBX + <name>.bforge.json manifest into a ready-to-use prefab,
// then validate that it is actually usable in Unity (not just importable).
//
// Menu:  Bforge/Build Prefab From Selected FBX   (select the *_Humanoid.fbx in the Project window)
//        Bforge/Validate Selected Prefab
// Batch: Unity -batchmode -projectPath <proj> -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildAndValidate
//              -bforgeFbx Assets/Bforge/Characters/StreetWalker_Humanoid.fbx -quit
//        exit code 0 = all checks passed, 1 = failures (see Assets/Bforge/Reports/<name>_usability.md)
//
// What it rebuilds (things FBX cannot carry from Blender):
//  - materials  : URP / HDRP / Built-in Lit from manifest colors (Blender procedural shaders -> grey in FBX)
//  - clip       : loop + root motion settings, AnimatorController, applyRootMotion
//  - cloth      : Unity Cloth on coat / scarf with pinned (height-based) vertices + leg capsule colliders
//  - tear       : BforgeTearSwap (intact <-> torn mesh at manifest time)
//  - wind       : BforgeWind (speed / direction / gusts) driving Cloth
//  - demo scene : Assets/Bforge/Scenes/<name>_Demo.unity (ground, light, follow camera) - open it and press Play
//  - terrain    : -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildTerrain -bforgeTerrain <Assets/...bforge_terrain.json>
//                 [-bforgePrefab <Assets/...prefab>] -> TerrainData (heights, 4 layers, trees) + <name>_Arena.unity + report
using System;
using System.IO;
using System.Linq;
using System.Text;
using Bforge;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace Bforge.EditorTools
{
    [Serializable] public class BMat { public string name; public float[] base_color; public float roughness; public float metallic; public float alpha = 1f; public float[] emission; public float emission_strength; public string role;
                                       public string tex_albedo; public string tex_normal; public string tex_metal_smooth; public string tex_emission; }
    [Serializable] public class BClip { public string name; public float seconds; public bool loop; public float speed_mps; public float windup_s; public int hit_frame; }
    [Serializable] public class BCloth { public float pin_above_y; public float mass; public float stretching_stiffness; public float bending_stiffness; public float damping; }
    [Serializable] public class BMesh { public string name; public string[] materials; public BCloth cloth; public bool hidden; }
    [Serializable] public class BWind { public float speed_mps; public float[] dir_unity; public float gust; public float gust_period_s; public float turbulence; }
    [Serializable] public class BTear { public string mesh; public string torn_mesh; public float time_s; }
    [Serializable] public class BExpected { public float speed_mps; public float clip_s; public string forward; public int min_bones; public int max_tris; }
    [Serializable] public class BManifest { public int version; public string fbx; public int fps; public BMat[] materials; public BMesh[] meshes; public BWind wind; public BTear tear; public BExpected expected; public string[] cloth_colliders;
                                            public BClip[] clips; public string rig = "humanoid"; public string root_bone = "root"; public BTerrain terrain; }
    [Serializable] public class BTerrainLayer { public string name; public float[] color; public string texture; public float tile_m = 8f; }
    [Serializable] public class BTerrain { public string name; public int emissive_layer = -1; public float[] splat_share; public string heightmap; public int resolution; public float size_x; public float size_z; public float height;
                                           public float min_z; public string splatmap; public BTerrainLayer[] layers; public string trees_csv; public string tree_mesh;
                                           public int tree_count; public float relief_m; }

    public static class BforgeKit
    {
        const string Root = "Assets/Bforge";

        // ------------------------------------------------------------------ menu
        [MenuItem("Bforge/Build Prefab From Selected FBX")]
        static void BuildFromSelection()
        {
            var path = AssetDatabase.GetAssetPath(Selection.activeObject);
            if (string.IsNullOrEmpty(path) || !path.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase))
            { EditorUtility.DisplayDialog("Bforge", "Select a bforge .fbx in the Project window.", "OK"); return; }
            var prefab = Build(path, out var manifest);
            if (prefab != null) Validate(prefab, manifest, path, true);
        }

        [MenuItem("Bforge/Validate Selected Prefab")]
        static void ValidateSelection()
        {
            var go = Selection.activeObject as GameObject;
            var fbx = go != null ? FindFbxFor(go) : null;
            if (fbx == null) { EditorUtility.DisplayDialog("Bforge", "Select a prefab built by Bforge.", "OK"); return; }
            Validate(go, LoadManifest(fbx), fbx, true);
        }

        public static void BatchBuildAndValidate()
        {
            var args = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(args, "-bforgeFbx");
            if (i < 0 || i + 1 >= args.Length) { Debug.LogError("[Bforge] missing -bforgeFbx <Assets/...fbx>"); EditorApplication.Exit(2); return; }
            var prefab = Build(args[i + 1], out var m);
            bool ok = prefab != null && Validate(prefab, m, args[i + 1], false);
            EditorApplication.Exit(ok ? 0 : 1);
        }

        // ------------------------------------------------------------------ manifest
        static string ManifestPath(string fbx) =>
            Path.Combine(Path.GetDirectoryName(fbx) ?? "", Path.GetFileNameWithoutExtension(fbx) + ".bforge.json").Replace('\\', '/');

        public static BManifest LoadManifest(string fbx)
        {
            var mp = ManifestPath(fbx);
            if (!File.Exists(mp)) { Debug.LogError($"[Bforge] manifest not found next to FBX: {mp}"); return null; }
            return JsonUtility.FromJson<BManifest>(File.ReadAllText(mp, Encoding.UTF8));
        }

        static string FindFbxFor(GameObject prefab)
        {
            var src = PrefabUtility.GetCorrespondingObjectFromOriginalSource(prefab);
            var p = src != null ? AssetDatabase.GetAssetPath(src) : null;
            return p != null && p.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase) ? p : null;
        }

        // ------------------------------------------------------------------ build
        public static GameObject Build(string fbx, out BManifest m)
        {
            m = LoadManifest(fbx);
            if (m == null) return null;
            string name = AssetName(fbx);
            Directory.CreateDirectory($"{Root}/Materials/{name}");
            Directory.CreateDirectory($"{Root}/Prefabs");
            Directory.CreateDirectory($"{Root}/Reports");
            AssetDatabase.Refresh();   // System.IO 로 만든 폴더를 AssetDatabase 에 등록 (CreateAsset 전 필수)

            ConfigureClips(fbx, m);
            var clip = MainClip(fbx, m);
            var mats = BuildMaterials(m, name, Path.GetDirectoryName(fbx).Replace('\\', '/'));

            var model = AssetDatabase.LoadAssetAtPath<GameObject>(fbx);
            var inst = (GameObject)PrefabUtility.InstantiatePrefab(model);
            try
            {
                // 주의: 에디터의 GetComponent 는 '가짜 null' 을 반환하므로 ?? 대신 == null 비교
                var anim = inst.GetComponent<Animator>();
                if (anim == null) anim = inst.AddComponent<Animator>();
                if (clip != null)
                {
                    var ctrlPath = $"{Root}/Prefabs/{name}.controller";
                    AssetDatabase.DeleteAsset(ctrlPath);
                    anim.runtimeAnimatorController = m.clips != null && m.clips.Length > 1
                        ? BuildStateController(ctrlPath, fbx, m)
                        : AnimatorController.CreateAnimatorControllerAtPathWithClip(ctrlPath, clip);
                }
                anim.applyRootMotion = true;

                // materials by name (imported embedded materials carry the Blender names)
                foreach (var r in inst.GetComponentsInChildren<Renderer>(true))
                {
                    var arr = r.sharedMaterials;
                    for (int k = 0; k < arr.Length; k++)
                    {
                        var key = arr[k] != null ? arr[k].name.Replace(" (Instance)", "") : null;
                        if (key != null && mats.TryGetValue(key, out var nm)) arr[k] = nm;
                    }
                    r.sharedMaterials = arr;
                }
                foreach (var bm in m.meshes.Where(x => x.hidden))
                {
                    var r = FindRenderer(inst, bm.name);
                    if (r != null) r.enabled = false;
                }

                var colliders = BuildLegColliders(anim, m);
                foreach (var bm in m.meshes.Where(x => x.cloth != null && x.cloth.mass > 0f))
                    SetupCloth(inst, bm, colliders);

                if (m.tear != null && !string.IsNullOrEmpty(m.tear.mesh))
                {
                    var ts = inst.GetComponent<BforgeTearSwap>();
                    if (ts == null) ts = inst.AddComponent<BforgeTearSwap>();
                    ts.intact = FindRenderer(inst, m.tear.mesh);
                    ts.torn = FindRenderer(inst, m.tear.torn_mesh);
                    ts.tearTime = m.tear.time_s;
                    ts.animator = anim;
                    ts.clipLength = clip != null ? clip.length : 0f;
                    if (ts.torn != null) ts.torn.enabled = false;
                }
                if (m.wind != null && m.wind.speed_mps > 0f)
                {
                    var w = inst.GetComponent<BforgeWind>();
                    if (w == null) w = inst.AddComponent<BforgeWind>();
                    w.speed = m.wind.speed_mps;
                    w.direction = m.wind.dir_unity != null && m.wind.dir_unity.Length == 3
                        ? new Vector3(m.wind.dir_unity[0], m.wind.dir_unity[1], m.wind.dir_unity[2]) : Vector3.right;
                    w.gust = m.wind.gust;
                    w.gustPeriod = m.wind.gust_period_s;
                    w.turbulence = m.wind.turbulence;
                }

                var prefabPath = $"{Root}/Prefabs/{name}.prefab";
                PrefabUtility.SaveAsPrefabAsset(inst, prefabPath);
                // the controller was deleted + recreated above: if the prefab is placed in an open scene, the in-memory
                // prefab keeps the dead controller reference (runtimeAnimatorController == null) until reimported.
                AssetDatabase.ImportAsset(prefabPath, ImportAssetOptions.ForceUpdate);
                var saved = AssetDatabase.LoadAssetAtPath<GameObject>(prefabPath);
                Debug.Log($"[Bforge] prefab saved: {prefabPath}");
                BuildDemoScene(saved, name, m);
                return saved;
            }
            finally { Object.DestroyImmediate(inst); }
        }

        static string DemoScenePath(string name) => $"{Root}/Scenes/{name}_Demo.unity";

        // Play-ready scene: prefab instance + long walkway (root motion walks forward forever) + sun + follow camera.
        // Created additively so the user's open scene is untouched; an existing demo scene is kept (user edits
        // survive rebuilds, the prefab instance picks up prefab changes).
        static void BuildDemoScene(GameObject prefab, string name, BManifest m)
        {
            var path = DemoScenePath(name);
            if (!File.Exists(path))
            {
                Directory.CreateDirectory($"{Root}/Scenes");
                AssetDatabase.Refresh();
                // Additive is impossible while an untitled scene is loaded (always the case in batch mode):
                // then replace it (Single) - after offering to save it when it holds unsaved edits.
                bool Untitled() => Enumerable.Range(0, SceneManager.sceneCount)
                    .Any(k => string.IsNullOrEmpty(SceneManager.GetSceneAt(k).path));
                if (Untitled() && !Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())
                { Debug.LogWarning("[Bforge] demo scene skipped (save cancelled)"); return; }
                bool single = Untitled();
                var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, single ? NewSceneMode.Single : NewSceneMode.Additive);
                try
                {
                    var ch = (GameObject)PrefabUtility.InstantiatePrefab(prefab, scene);
                    ch.transform.position = Vector3.zero;

                    var ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
                    ground.name = "Walkway";
                    ground.transform.position = new Vector3(0f, 0f, 190f);
                    ground.transform.localScale = new Vector3(4f, 1f, 40f);      // 40 m x 400 m (~5 min of walking)
                    SceneManager.MoveGameObjectToScene(ground, scene);

                    var sun = new GameObject("Sun", typeof(Light));
                    var l = sun.GetComponent<Light>();
                    l.type = LightType.Directional; l.intensity = 1.2f; l.shadows = LightShadows.Soft;
                    sun.transform.rotation = Quaternion.Euler(45f, 150f, 0f);
                    SceneManager.MoveGameObjectToScene(sun, scene);

                    var camGo = new GameObject("Main Camera", typeof(Camera), typeof(AudioListener), typeof(BforgeFollowCamera));
                    camGo.tag = "MainCamera";
                    var cam = camGo.GetComponent<Camera>();
                    cam.fieldOfView = 40f; cam.nearClipPlane = 0.05f;
                    var follow = camGo.GetComponent<BforgeFollowCamera>();
                    follow.target = ch.transform;
                    var rb = ch.GetComponentsInChildren<Renderer>().Select(x => x.bounds).Aggregate((a, b) => { a.Encapsulate(b); return a; });
                    float k = Mathf.Max(1f, Mathf.Max(rb.size.x, rb.size.y, rb.size.z) / 1.8f);   // 1.8 m = human-size framing
                    follow.offset *= k; follow.lookHeight = rb.size.y * 0.55f;
                    if (m != null && m.clips != null && m.clips.Length > 1) ch.AddComponent<BforgeStateDemo>();
                    camGo.transform.position = ch.transform.TransformPoint(follow.offset);
                    camGo.transform.LookAt(ch.transform.position + Vector3.up * follow.lookHeight);
                    SceneManager.MoveGameObjectToScene(camGo, scene);

                    EditorSceneManager.SaveScene(scene, path);
                    Debug.Log($"[Bforge] demo scene saved: {path}");
                }
                finally { if (!single) EditorSceneManager.CloseScene(scene, true); }
            }
            var list = EditorBuildSettings.scenes.ToList();
            if (!list.Any(x => x.path == path))
            {
                list.Add(new EditorBuildSettingsScene(path, true));
                EditorBuildSettings.scenes = list.ToArray();
            }
        }

        public static string AssetName(string fbx) =>
            Path.GetFileNameWithoutExtension(fbx).Replace("_Humanoid", "").Replace("_Generic", "");

        // Blender NLA strip / action names arrive as "<Armature>|<clip>" takes; manifest clips use the short name.
        static string ShortClip(string n) => n.Contains("|") ? n.Substring(n.LastIndexOf('|') + 1) : n;

        static void ConfigureClips(string fbx, BManifest m)
        {
            var mi = AssetImporter.GetAtPath(fbx) as ModelImporter;
            if (mi == null) return;
            if (m.rig == "generic")
            {
                // Generic root motion comes from a named node (bforge 'root' bone); the path exists after the first import.
                var rootPath = mi.transformPaths.FirstOrDefault(p => p == m.root_bone || p.EndsWith("/" + m.root_bone));
                if (rootPath != null) mi.motionNodeName = rootPath;
            }
            // always start from the FBX takes: stored clipAnimations keep the OLD frame ranges after a re-export
            // (a walk re-exported from 0.3 s to 0.8 s stayed 0.3 s)
            var clips = mi.defaultClipAnimations;
            foreach (var c in clips)
            {
                var bc = m.clips?.FirstOrDefault(x => x.name == ShortClip(c.takeName) || x.name == ShortClip(c.name));
                if (bc != null) c.name = bc.name;
                c.loopTime = bc == null || bc.loop;
                c.lockRootRotation = true;          // bake Y rotation into pose (walk is straight)
                c.lockRootHeightY = true;           // bake vertical bob into pose
                c.lockRootPositionXZ = false;       // XZ travel drives root motion
                c.keepOriginalOrientation = true;
                c.keepOriginalPositionY = true;
                c.keepOriginalPositionXZ = true;
            }
            mi.clipAnimations = clips;
            mi.SaveAndReimport();
        }

        static Vector3 MotionVelocity(AnimationClip clip)
        {
            float D(string prop)
            {
                var cu = AnimationUtility.GetEditorCurve(clip, EditorCurveBinding.FloatCurve("", typeof(Animator), prop));
                return cu == null || cu.length < 2 ? 0f : cu.keys[cu.length - 1].value - cu.keys[0].value;
            }
            return clip.length > 0f ? new Vector3(D("MotionT.x"), D("MotionT.y"), D("MotionT.z")) / clip.length : Vector3.zero;
        }

        // evaluate the clip through a real Animator (manual PlayableGraph) and measure how far the transform travels.
        // lowY = lowest skinned bone joint relative to the character root (ground) over the clip.
        static (Vector3 disp, float dyMax, float xzMax, float lowY, string lowBone) RuntimeRootMotion(GameObject inst, AnimationClip clip, float seconds)
        {
            var an = inst.GetComponent<Animator>();
            if (an == null) return (Vector3.zero, 0f, 0f, 0f, "");
            var bones = inst.GetComponentsInChildren<SkinnedMeshRenderer>(true).SelectMany(r => r.bones).Where(b => b != null).Distinct().ToArray();
            float lowY = float.MaxValue; string lowBone = "";
            var t = inst.transform;
            var p0 = t.position; var r0 = t.rotation;
            bool arm = an.applyRootMotion;
            an.applyRootMotion = true;
            var g = PlayableGraph.Create("bforge-rootmotion");
            g.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var output = AnimationPlayableOutput.Create(g, "out", an);
            output.SetSourcePlayable(AnimationClipPlayable.Create(g, clip));
            g.Play();
            float dyMax = 0f, xzMax = 0f, dt = 1f / 60f;
            for (float tt = 0f; tt < seconds; tt += dt)
            {
                g.Evaluate(dt);
                dyMax = Mathf.Max(dyMax, Mathf.Abs(t.position.y - p0.y));
                xzMax = Mathf.Max(xzMax, new Vector2(t.position.x - p0.x, t.position.z - p0.z).magnitude);
                foreach (var b in bones)
                {
                    float y = b.position.y - t.position.y;
                    if (y < lowY) { lowY = y; lowBone = b.name; }
                }
            }
            if (bones.Length == 0) lowY = 0f;
            var disp = t.position - p0;
            g.Destroy();
            t.SetPositionAndRotation(p0, r0);
            an.applyRootMotion = arm;
            return (disp, dyMax, xzMax, lowY, lowBone);
        }

        static AnimationClip[] LoadClips(string fbx) =>
            AssetDatabase.LoadAllAssetsAtPath(fbx).OfType<AnimationClip>().Where(c => !c.name.StartsWith("__preview__")).ToArray();

        static AnimationClip LoadClip(string fbx) => LoadClips(fbx).FirstOrDefault();

        // locomotion clip ('move') carries the speed / direction expectations; single-clip characters use their clip
        static AnimationClip MainClip(string fbx, BManifest m)
        {
            var all = LoadClips(fbx);
            return all.FirstOrDefault(c => c.name == "move") ?? all.FirstOrDefault(c => c.name == "idle") ?? all.FirstOrDefault();
        }

        // idle <-> move by Speed, Attack/Roar/Hit triggers from Any State (back to idle), Dead bool (final state).
        static AnimatorController BuildStateController(string path, string fbx, BManifest m)
        {
            var ctrl = AnimatorController.CreateAnimatorControllerAtPath(path);
            ctrl.AddParameter("Speed", AnimatorControllerParameterType.Float);
            ctrl.AddParameter("Dead", AnimatorControllerParameterType.Bool);
            var sm = ctrl.layers[0].stateMachine;
            var clips = LoadClips(fbx).GroupBy(c => c.name).ToDictionary(g => g.Key, g => g.First());
            var states = new System.Collections.Generic.Dictionary<string, AnimatorState>();
            int i = 0;
            foreach (var bc in m.clips)
            {
                if (!clips.TryGetValue(bc.name, out var clip)) continue;
                var st = sm.AddState(bc.name, new Vector3(300, 60 * i++, 0));
                st.motion = clip;
                states[bc.name] = st;
            }
            states.TryGetValue("idle", out var idle);
            if (idle != null) sm.defaultState = idle;
            AnimatorStateTransition T(AnimatorState a, AnimatorState b)
            { var t = a.AddTransition(b); t.duration = 0.15f; t.hasExitTime = false; return t; }
            if (idle != null && states.TryGetValue("move", out var move))
            {
                T(idle, move).AddCondition(AnimatorConditionMode.Greater, 0.1f, "Speed");
                T(move, idle).AddCondition(AnimatorConditionMode.Less, 0.1f, "Speed");
            }
            foreach (var kv in states)
            {
                if (kv.Key == "idle" || kv.Key == "move") continue;
                var ta = sm.AddAnyStateTransition(kv.Value);
                ta.duration = 0.1f; ta.canTransitionToSelf = false;
                if (kv.Key == "death") { ta.AddCondition(AnimatorConditionMode.If, 0, "Dead"); continue; }
                string trig = char.ToUpperInvariant(kv.Key[0]) + kv.Key.Substring(1);
                ctrl.AddParameter(trig, AnimatorControllerParameterType.Trigger);
                ta.AddCondition(AnimatorConditionMode.If, 0, trig);
                if (idle != null) { var back = kv.Value.AddTransition(idle); back.hasExitTime = true; back.exitTime = 0.95f; back.duration = 0.15f; }
            }
            AssetDatabase.SaveAssets();
            return ctrl;
        }

        static Renderer FindRenderer(GameObject root, string name) =>
            string.IsNullOrEmpty(name) ? null : root.GetComponentsInChildren<Renderer>(true).FirstOrDefault(r => r.name == name);

        // ------------------------------------------------------------------ materials
        static string LitShader()
        {
            var rp = GraphicsSettings.currentRenderPipeline;
            var t = rp != null ? rp.GetType().Name : "";
            if (t.Contains("Universal")) return "Universal Render Pipeline/Lit";
            if (t.Contains("HDRender")) return "HDRP/Lit";
            return "Standard";
        }

        static Texture2D Tex(string dir, string file, bool normal = false, bool linear = false)
        {
            if (string.IsNullOrEmpty(file)) return null;
            var p = $"{dir}/{file}";
            if (!File.Exists(p)) { Debug.LogWarning($"[Bforge] texture missing: {p}"); return null; }
            var ti = AssetImporter.GetAtPath(p) as TextureImporter;
            if (ti != null)
            {
                bool dirty = false;
                if (normal && ti.textureType != TextureImporterType.NormalMap) { ti.textureType = TextureImporterType.NormalMap; dirty = true; }
                if (linear && ti.sRGBTexture) { ti.sRGBTexture = false; dirty = true; }
                if (dirty) ti.SaveAndReimport();
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(p);
        }

        static System.Collections.Generic.Dictionary<string, Material> BuildMaterials(BManifest m, string name, string texDir)
        {
            var shaderName = LitShader();
            var shader = Shader.Find(shaderName);
            var dict = new System.Collections.Generic.Dictionary<string, Material>();
            foreach (var bm in m.materials)
            {
                var path = $"{Root}/Materials/{name}/{bm.name}.mat";
                var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
                if (mat == null) { mat = new Material(shader); AssetDatabase.CreateAsset(mat, path); }
                else mat.shader = shader;
                var c = bm.base_color != null && bm.base_color.Length >= 3
                    ? new Color(bm.base_color[0], bm.base_color[1], bm.base_color[2], bm.alpha) : Color.gray;
                float smooth = Mathf.Clamp01(1f - bm.roughness);
                bool urp = shaderName.StartsWith("Universal"), hdrp = shaderName.StartsWith("HDRP");
                if (urp || hdrp) { mat.SetColor("_BaseColor", c); mat.SetFloat("_Smoothness", smooth); }
                else { mat.SetColor("_Color", c); mat.SetFloat("_Glossiness", smooth); }
                mat.SetFloat("_Metallic", bm.metallic);
                if (bm.emission_strength > 0f && bm.emission != null && bm.emission.Length >= 3)
                {
                    mat.EnableKeyword("_EMISSION");
                    mat.SetColor("_EmissionColor", new Color(bm.emission[0], bm.emission[1], bm.emission[2]) * bm.emission_strength);
                    mat.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
                }
                // baked textures (bforge unity.bake_textures): albedo (sRGB), normal, metallic R + smoothness A (linear), emission
                var ta = Tex(texDir, bm.tex_albedo);
                var tn = Tex(texDir, bm.tex_normal, normal: true);
                var tm = Tex(texDir, bm.tex_metal_smooth, linear: true);
                var te = Tex(texDir, bm.tex_emission);
                if (ta != null) { mat.SetTexture(urp || hdrp ? "_BaseMap" : "_MainTex", ta); mat.SetColor(urp || hdrp ? "_BaseColor" : "_Color", new Color(1, 1, 1, bm.alpha)); }
                if (tn != null) { mat.SetTexture(hdrp ? "_NormalMap" : "_BumpMap", tn); mat.EnableKeyword("_NORMALMAP"); }
                if (tm != null && !hdrp)
                {
                    mat.SetTexture("_MetallicGlossMap", tm); mat.EnableKeyword("_METALLICSPECGLOSSMAP"); mat.EnableKeyword("_METALLICGLOSSMAP");
                    mat.SetFloat(urp ? "_Smoothness" : "_GlossMapScale", 1f);
                }
                if (te != null)
                {
                    mat.SetTexture("_EmissionMap", te); mat.EnableKeyword("_EMISSION");
                    float es = Mathf.Max(1f, bm.emission_strength);
                    mat.SetColor("_EmissionColor", Color.white * es);
                    mat.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
                }
                if (bm.alpha < 0.999f && !hdrp) MakeTransparent(mat, urp);
                EditorUtility.SetDirty(mat);
                dict[bm.name] = mat;
            }
            AssetDatabase.SaveAssets();
            return dict;
        }

        static void MakeTransparent(Material mat, bool urp)
        {
            if (urp)
            {
                mat.SetFloat("_Surface", 1f);
                mat.SetFloat("_Blend", 0f);
                mat.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
                mat.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
                mat.SetFloat("_ZWrite", 0f);
                mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            }
            else
            {
                mat.SetFloat("_Mode", 2f);  // Fade
                mat.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha);
                mat.SetInt("_DstBlend", (int)BlendMode.OneMinusSrcAlpha);
                mat.SetInt("_ZWrite", 0);
                mat.EnableKeyword("_ALPHABLEND_ON");
            }
            mat.SetOverrideTag("RenderType", "Transparent");
            mat.renderQueue = (int)RenderQueue.Transparent;
        }

        // ------------------------------------------------------------------ cloth
        static CapsuleCollider[] BuildLegColliders(Animator anim, BManifest m)
        {
            var list = new System.Collections.Generic.List<CapsuleCollider>();
            if (anim == null || anim.avatar == null || !anim.avatar.isHuman || m.cloth_colliders == null) return list.ToArray();
            foreach (var bn in m.cloth_colliders)
            {
                if (!Enum.TryParse(bn, out HumanBodyBones hb)) continue;
                var b = anim.GetBoneTransform(hb);
                if (b == null) continue;
                Transform child = hb switch
                {
                    HumanBodyBones.LeftUpperLeg => anim.GetBoneTransform(HumanBodyBones.LeftLowerLeg),
                    HumanBodyBones.RightUpperLeg => anim.GetBoneTransform(HumanBodyBones.RightLowerLeg),
                    HumanBodyBones.LeftLowerLeg => anim.GetBoneTransform(HumanBodyBones.LeftFoot),
                    HumanBodyBones.RightLowerLeg => anim.GetBoneTransform(HumanBodyBones.RightFoot),
                    _ => null
                };
                var go = new GameObject($"BforgeCol_{bn}");
                go.transform.SetParent(b, false);
                var cap = go.AddComponent<CapsuleCollider>();
                if (child != null)
                {
                    Vector3 a = b.position, c = child.position;
                    go.transform.position = (a + c) * 0.5f;
                    go.transform.rotation = Quaternion.FromToRotation(Vector3.up, (c - a).normalized);
                    cap.height = (c - a).magnitude + 0.1f;
                    cap.radius = hb.ToString().Contains("Upper") ? 0.075f : 0.055f;
                }
                else { cap.radius = 0.16f; cap.height = 0.3f; cap.direction = 0; }   // hips: sideways capsule
                cap.direction = child != null ? 1 : 0;
                list.Add(cap);
            }
            return list.ToArray();
        }

        static void SetupCloth(GameObject inst, BMesh bm, CapsuleCollider[] colliders)
        {
            var smr = inst.GetComponentsInChildren<SkinnedMeshRenderer>(true).FirstOrDefault(r => r.name == bm.name);
            if (smr == null) { Debug.LogWarning($"[Bforge] cloth mesh not found: {bm.name}"); return; }
            var cloth = smr.GetComponent<Cloth>();
            if (cloth == null) cloth = smr.gameObject.AddComponent<Cloth>();
            cloth.stretchingStiffness = Mathf.Clamp01(bm.cloth.stretching_stiffness);
            cloth.bendingStiffness = Mathf.Clamp01(bm.cloth.bending_stiffness);
            cloth.damping = Mathf.Clamp01(bm.cloth.damping);
            cloth.useGravity = true;
            cloth.worldVelocityScale = 0.5f;
            cloth.worldAccelerationScale = 1f;
            cloth.friction = 0.5f;
            cloth.capsuleColliders = colliders;
            var verts = cloth.vertices;
            var co = cloth.coefficients;
            if (verts == null || co == null || verts.Length != co.Length || verts.Length == 0)
            { Debug.LogWarning($"[Bforge] cloth vertices unavailable for {bm.name} (configure pins manually)"); return; }
            float pinY = bm.cloth.pin_above_y;
            // Cloth.vertices are in the space of the SkinnedMeshRenderer's rootBone (not its own transform):
            // with bforge's 'root' bone (rot X 270) using smr.transform gave heights -0.31..0.17 -> 0 pins.
            var space = smr.rootBone != null ? smr.rootBone : smr.transform;
            for (int i = 0; i < verts.Length; i++)
            {
                float y = space.TransformPoint(verts[i]).y;                  // bind pose, prefab at origin
                float below = pinY - y;
                co[i].maxDistance = below <= 0.005f ? 0f : Mathf.Clamp(below * 1.5f, 0.02f, 0.5f);
                co[i].collisionSphereDistance = 0f;
            }
            cloth.coefficients = co;
        }

        // ------------------------------------------------------------------ terrain
        [MenuItem("Bforge/Build Terrain From Selected Manifest")]
        static void BuildTerrainFromSelection()
        {
            var path = AssetDatabase.GetAssetPath(Selection.activeObject);
            if (string.IsNullOrEmpty(path) || !path.EndsWith(".bforge_terrain.json"))
            { EditorUtility.DisplayDialog("Bforge", "Select a <name>.bforge_terrain.json in the Project window.", "OK"); return; }
            BuildTerrain(path, null, true);
        }

        public static void BatchBuildTerrain()
        {
            var args = Environment.GetCommandLineArgs();
            string Arg(string k) { int i = Array.IndexOf(args, k); return i >= 0 && i + 1 < args.Length ? args[i + 1] : null; }
            var man = Arg("-bforgeTerrain");
            if (man == null) { Debug.LogError("[Bforge] missing -bforgeTerrain <Assets/...bforge_terrain.json>"); EditorApplication.Exit(2); return; }
            bool ok = BuildTerrain(man, Arg("-bforgePrefab"), false);
            EditorApplication.Exit(ok ? 0 : 1);
        }

        static Texture2D LayerTexture(string dir, string name, Color c, int seed)
        {
            var p = $"{dir}/{name}_layer.png";
            var tex = new Texture2D(128, 128, TextureFormat.RGBA32, true);
            var rng = new System.Random(seed);
            float ox = (float)rng.NextDouble() * 100f, oy = (float)rng.NextDouble() * 100f;
            for (int y = 0; y < 128; y++)
                for (int x = 0; x < 128; x++)
                {
                    float n = Mathf.PerlinNoise(ox + x / 16f, oy + y / 16f) * 0.6f + Mathf.PerlinNoise(ox + x / 4f, oy + y / 4f) * 0.4f;
                    float k = 0.82f + 0.36f * n;    // +-18 % 밝기 변화 (타일 반복 완화)
                    tex.SetPixel(x, y, new Color(c.r * k, c.g * k, c.b * k, 1f));
                }
            File.WriteAllBytes(p, tex.EncodeToPNG());
            Object.DestroyImmediate(tex);
            AssetDatabase.ImportAsset(p);
            var ti = (TextureImporter)AssetImporter.GetAtPath(p);
            ti.wrapMode = TextureWrapMode.Repeat; ti.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2D>(p);
        }

        // additive unlit overlay: base map = layer weight (black = invisible), HDR tint = layer color -> glows with bloom
        static (int tris, float cover) BuildGlowOverlay(Terrain terr, float[,,] alpha, int layer, Color c, string outDir, string name)
        {
            var td = terr.terrainData;
            int ar = alpha.GetLength(0), g = Mathf.Min(129, ar);
            float W(float u, float v)
            {
                int x = Mathf.Clamp(Mathf.RoundToInt(u * (ar - 1)), 0, ar - 1), z = Mathf.Clamp(Mathf.RoundToInt(v * (ar - 1)), 0, ar - 1);
                return alpha[z, x, layer];
            }
            var verts = new Vector3[g * g]; var uvs = new Vector2[g * g]; var w = new float[g * g];
            for (int j = 0; j < g; j++)
                for (int i = 0; i < g; i++)
                {
                    float u = i / (g - 1f), v = j / (g - 1f);
                    verts[j * g + i] = new Vector3(u * td.size.x, td.GetInterpolatedHeight(u, v) + 0.06f, v * td.size.z);
                    uvs[j * g + i] = new Vector2(u, v);
                    w[j * g + i] = W(u, v);
                }
            var tris = new System.Collections.Generic.List<int>();
            int cellsOn = 0;
            for (int j = 0; j < g - 1; j++)
                for (int i = 0; i < g - 1; i++)
                {
                    int a = j * g + i, b = a + 1, cc = a + g, d = cc + 1;
                    if (Mathf.Max(Mathf.Max(w[a], w[b]), Mathf.Max(w[cc], w[d])) < 0.15f) continue;
                    tris.AddRange(new[] { a, cc, b, b, cc, d });
                    cellsOn++;
                }
            if (tris.Count == 0) return (0, 0f);
            var mesh = new Mesh { name = $"{name}_Glow", indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            mesh.vertices = verts; mesh.uv = uvs; mesh.triangles = tris.ToArray(); mesh.RecalculateNormals(); mesh.RecalculateBounds();
            var meshPath = $"{outDir}/{name}_Glow.asset";
            AssetDatabase.DeleteAsset(meshPath); AssetDatabase.CreateAsset(mesh, meshPath);

            var tex = new Texture2D(ar, ar, TextureFormat.RGBA32, true, true);
            for (int z = 0; z < ar; z++)
                for (int x = 0; x < ar; x++) { float k = Mathf.SmoothStep(0f, 1f, alpha[z, x, layer]); tex.SetPixel(x, z, new Color(k, k, k, k)); }
            var texPath = $"{outDir}/{name}_GlowMask.png";
            File.WriteAllBytes(texPath, tex.EncodeToPNG()); Object.DestroyImmediate(tex);
            AssetDatabase.ImportAsset(texPath);
            var ti = (TextureImporter)AssetImporter.GetAtPath(texPath);
            ti.sRGBTexture = false; ti.wrapMode = TextureWrapMode.Clamp; ti.SaveAndReimport();
            var mask = AssetDatabase.LoadAssetAtPath<Texture2D>(texPath);

            bool urp = GraphicsSettings.currentRenderPipeline != null;
            var sh = urp ? Shader.Find("Universal Render Pipeline/Particles/Unlit") : Shader.Find("Legacy Shaders/Particles/Additive");
            if (sh == null) sh = Shader.Find("Unlit/Texture");
            var m = new Material(sh) { name = $"{name}_Glow" };
            var hdr = new Color(c.r * 3f, c.g * 3f, c.b * 3f, 1f);
            if (urp)
            {
                m.SetTexture("_BaseMap", mask); m.SetColor("_BaseColor", hdr);
                m.SetFloat("_Surface", 1f); m.SetFloat("_Blend", 2f);              // transparent, additive
                m.SetFloat("_SrcBlend", (float)BlendMode.One); m.SetFloat("_DstBlend", (float)BlendMode.One);
                m.SetFloat("_ZWrite", 0f);
                m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                m.renderQueue = (int)RenderQueue.Transparent;
            }
            else
            {
                m.SetTexture("_MainTex", mask); m.SetColor("_TintColor", new Color(c.r, c.g, c.b, 1f));
            }
            var matPath = $"{outDir}/{name}_Glow.mat";
            AssetDatabase.DeleteAsset(matPath); AssetDatabase.CreateAsset(m, matPath);

            var go = new GameObject($"{name}_Glow", typeof(MeshFilter), typeof(MeshRenderer));
            go.transform.SetParent(terr.transform, false);
            go.GetComponent<MeshFilter>().sharedMesh = mesh;
            var mr = go.GetComponent<MeshRenderer>();
            mr.sharedMaterial = m; mr.shadowCastingMode = ShadowCastingMode.Off; mr.receiveShadows = false;
            // glow lights: a few point lights at the brightest lava blobs so nearby rocks / the boss pick up warm light
            int lights = 0;
            for (int j = 4; j < g - 4 && lights < 6; j += g / 4)
                for (int i = 4; i < g - 4 && lights < 6; i += g / 4)
                {
                    int bi = -1; float bw = 0.6f;
                    for (int jj = j; jj < Mathf.Min(g, j + g / 4); jj += 2)
                        for (int ii = i; ii < Mathf.Min(g, i + g / 4); ii += 2)
                            if (w[jj * g + ii] > bw) { bw = w[jj * g + ii]; bi = jj * g + ii; }
                    if (bi < 0) continue;
                    var lg = new GameObject($"{name}_GlowLight", typeof(Light));
                    lg.transform.SetParent(go.transform, false);
                    lg.transform.localPosition = verts[bi] + Vector3.up * 1.5f;
                    var l = lg.GetComponent<Light>();
                    l.type = LightType.Point; l.color = c; l.range = td.size.x / 6f; l.intensity = 2.5f; l.shadows = LightShadows.None;
                    lights++;
                }
            return (tris.Count / 3, cellsOn / (float)((g - 1) * (g - 1)));
        }

        public static bool BuildTerrain(string manifestPath, string prefabPath, bool dialog)
        {
            var t = JsonUtility.FromJson<BTerrain>(File.ReadAllText(manifestPath, Encoding.UTF8));
            string src = Path.GetDirectoryName(manifestPath).Replace('\\', '/');
            string outDir = $"{Root}/Terrains/{t.name}";
            Directory.CreateDirectory(outDir); Directory.CreateDirectory($"{Root}/Scenes"); Directory.CreateDirectory($"{Root}/Reports");
            AssetDatabase.Refresh();

            // heights: uint16 LE, row = z (Unity order, written by bforge terrain.export_unity)
            int res = t.resolution;
            var raw = File.ReadAllBytes($"{src}/{t.heightmap}");
            var heights = new float[res, res];
            for (int z = 0; z < res; z++)
                for (int x = 0; x < res; x++)
                    heights[z, x] = BitConverter.ToUInt16(raw, (z * res + x) * 2) / 65535f;
            var tdPath = $"{outDir}/{t.name}.asset";
            AssetDatabase.DeleteAsset(tdPath);
            var td = new TerrainData { heightmapResolution = res };
            AssetDatabase.CreateAsset(td, tdPath);   // persist first: alphamap (SplatAlpha) textures become sub-assets of this asset
            td.size = new Vector3(t.size_x, t.height, t.size_z);
            td.SetHeights(0, 0, heights);

            // layers + splat (alphamap must be a power of two -> bilinear resample of the RGBA control map)
            var layers = new TerrainLayer[t.layers.Length];
            for (int i = 0; i < layers.Length; i++)
            {
                var L = t.layers[i];
                var c = new Color(L.color[0], L.color[1], L.color[2]);
                var lp = $"{outDir}/{L.name}.terrainlayer";
                AssetDatabase.DeleteAsset(lp);
                layers[i] = new TerrainLayer { diffuseTexture = LayerTexture(outDir, L.name, c, i + 1), tileSize = new Vector2(L.tile_m, L.tile_m) };
                AssetDatabase.CreateAsset(layers[i], lp);
            }
            td.terrainLayers = layers;
            int ar = Mathf.ClosestPowerOfTwo(Mathf.Max(16, res - 1));
            td.alphamapResolution = ar;
            // splat: RAW RGBA8, row = z, col = x (same order as the heightmap) -> bilinear resample
            var sp = File.ReadAllBytes($"{src}/{t.splatmap}");
            float S(int zz, int xx, int l) => sp[(Mathf.Clamp(zz, 0, res - 1) * res + Mathf.Clamp(xx, 0, res - 1)) * 4 + l] / 255f;
            var alpha = new float[ar, ar, layers.Length];
            for (int z = 0; z < ar; z++)
                for (int x = 0; x < ar; x++)
                {
                    float fz = (z + 0.5f) / ar * (res - 1), fx = (x + 0.5f) / ar * (res - 1);
                    int z0 = (int)fz, x0 = (int)fx;
                    float tz = fz - z0, tx = fx - x0;
                    var w = new float[4];
                    for (int l = 0; l < 4; l++)
                        w[l] = Mathf.Lerp(Mathf.Lerp(S(z0, x0, l), S(z0, x0 + 1, l), tx), Mathf.Lerp(S(z0 + 1, x0, l), S(z0 + 1, x0 + 1, l), tx), tz);
                    float sum = 0f;
                    for (int l = 0; l < layers.Length; l++) sum += w[Mathf.Min(l, 3)];
                    for (int l = 0; l < layers.Length; l++) alpha[z, x, l] = sum > 1e-5f ? w[Mathf.Min(l, 3)] / sum : (l == 0 ? 1f : 0f);
                }
            td.SetAlphamaps(0, 0, alpha);

            // trees (props): prototype = imported prop FBX model, instances from CSV (u, v, scale, rot_deg)
            int nTrees = 0;
            if (!string.IsNullOrEmpty(t.tree_mesh) && !string.IsNullOrEmpty(t.trees_csv))
            {
                var model = AssetDatabase.LoadAssetAtPath<GameObject>($"{src}/{t.tree_mesh}");
                if (model != null)
                {
                    td.treePrototypes = new[] { new TreePrototype { prefab = model } };
                    var list = new System.Collections.Generic.List<TreeInstance>();
                    foreach (var line in File.ReadAllLines($"{src}/{t.trees_csv}"))
                    {
                        var f = line.Split(',');
                        if (f.Length < 4) continue;
                        float u = float.Parse(f[0], System.Globalization.CultureInfo.InvariantCulture);
                        float v = float.Parse(f[1], System.Globalization.CultureInfo.InvariantCulture);
                        float sc = float.Parse(f[2], System.Globalization.CultureInfo.InvariantCulture);
                        float rot = float.Parse(f[3], System.Globalization.CultureInfo.InvariantCulture);
                        list.Add(new TreeInstance { position = new Vector3(u, td.GetInterpolatedHeight(u, v) / t.height, v), prototypeIndex = 0,
                            widthScale = sc, heightScale = sc, rotation = rot * Mathf.Deg2Rad, color = Color.white, lightmapColor = Color.white });
                    }
                    td.SetTreeInstances(list.ToArray(), true);
                    nTrees = list.Count;
                }
                else Debug.LogWarning($"[Bforge] prop model not found: {src}/{t.tree_mesh}");
            }
            EditorUtility.SetDirty(td);
            AssetDatabase.SaveAssets();

            // arena scene
            var scenePath = $"{Root}/Scenes/{t.name}_Arena.unity";
            bool Untitled() => Enumerable.Range(0, SceneManager.sceneCount).Any(k => string.IsNullOrEmpty(SceneManager.GetSceneAt(k).path));
            if (Untitled() && !Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return false;
            bool single = Untitled();
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, single ? NewSceneMode.Single : NewSceneMode.Additive);
            GameObject terrainGo;
            int glowTris = 0; float glowCover = 0f;
            try
            {
                terrainGo = Terrain.CreateTerrainGameObject(td);
                terrainGo.name = t.name;
                terrainGo.transform.position = new Vector3(-t.size_x / 2f, t.min_z, -t.size_z / 2f);
                var terr = terrainGo.GetComponent<Terrain>();
                var rp = GraphicsSettings.currentRenderPipeline;
                if (rp != null && rp.defaultTerrainMaterial != null) terr.materialTemplate = rp.defaultTerrainMaterial;
                SceneManager.MoveGameObjectToScene(terrainGo, scene);
                if (t.emissive_layer >= 0 && t.emissive_layer < layers.Length)
                {
                    var L = t.layers[t.emissive_layer];
                    (glowTris, glowCover) = BuildGlowOverlay(terr, alpha, t.emissive_layer, new Color(L.color[0], L.color[1], L.color[2]), outDir, t.name);
                }
                var sun = new GameObject("Sun", typeof(Light));
                var l = sun.GetComponent<Light>();
                l.type = LightType.Directional; l.intensity = 1.1f; l.shadows = LightShadows.Soft;
                sun.transform.rotation = Quaternion.Euler(40f, 140f, 0f);
                SceneManager.MoveGameObjectToScene(sun, scene);
                float floorY = terr.SampleHeight(Vector3.zero) + terrainGo.transform.position.y;
                var camGo = new GameObject("Main Camera", typeof(Camera), typeof(AudioListener));
                camGo.tag = "MainCamera";
                var cam = camGo.GetComponent<Camera>();
                cam.fieldOfView = 50f; cam.farClipPlane = Mathf.Max(500f, t.size_x * 3f);
                GameObject ch = null;
                if (!string.IsNullOrEmpty(prefabPath))
                {
                    var pf = AssetDatabase.LoadAssetAtPath<GameObject>(prefabPath);
                    if (pf != null)
                    {
                        ch = (GameObject)PrefabUtility.InstantiatePrefab(pf, scene);
                        ch.transform.position = new Vector3(0f, floorY, 0f);
                        var an = ch.GetComponent<Animator>();
                        if (an != null && an.runtimeAnimatorController is AnimatorController ac && ac.parameters.Any(x => x.name == "Attack"))
                        {
                            var sd = ch.AddComponent<BforgeStateDemo>();
                            sd.moveSeconds = 0f;    // stay inside the arena: idle / attack / roar / hit
                        }
                    }
                }
                if (ch != null)
                {
                    var rb = ch.GetComponentsInChildren<Renderer>().Select(x => x.bounds).Aggregate((a, b) => { a.Encapsulate(b); return a; });
                    float k = Mathf.Max(rb.size.x, rb.size.y, rb.size.z);
                    camGo.transform.position = ch.transform.position + new Vector3(-0.9f * k, 0.75f * k, 2.4f * k);
                    camGo.transform.LookAt(ch.transform.position + Vector3.up * rb.size.y * 0.5f);
                }
                else
                {
                    camGo.transform.position = new Vector3(0f, floorY + t.size_x * 0.35f, t.size_z * 0.55f);
                    camGo.transform.LookAt(new Vector3(0f, floorY, 0f));
                }
                SceneManager.MoveGameObjectToScene(camGo, scene);
                EditorSceneManager.SaveScene(scene, scenePath);
            }
            finally { if (!single) EditorSceneManager.CloseScene(scene, true); }
            var bl = EditorBuildSettings.scenes.ToList();
            if (!bl.Any(x => x.path == scenePath)) { bl.Add(new EditorBuildSettingsScene(scenePath, true)); EditorBuildSettings.scenes = bl.ToArray(); }

            // validate
            var sb = new StringBuilder();
            int fail = 0;
            void Check(bool ok, string what, string detail)
            { sb.AppendLine($"| {(ok ? "PASS" : "FAIL")} | {what} | {detail} |"); if (!ok) fail++; }
            sb.AppendLine($"# Bforge terrain report: {t.name}");
            sb.AppendLine($"Unity {Application.unityVersion} / {DateTime.Now:yyyy-MM-dd HH:mm}");
            sb.AppendLine();
            sb.AppendLine("| Result | Check | Detail |");
            sb.AppendLine("|---|---|---|");
            var td2 = AssetDatabase.LoadAssetAtPath<TerrainData>(tdPath);
            Check(td2 != null && td2.heightmapResolution == res, "Heightmap resolution", td2 == null ? "missing" : $"{td2.heightmapResolution} (expected {res})");
            if (td2 != null)
            {
                Check(Vector3.Distance(td2.size, new Vector3(t.size_x, t.height, t.size_z)) < 0.01f, "Terrain size", $"{td2.size}");
                var hs = td2.GetHeights(0, 0, res, res);
                float mn = 1f, mx = 0f;
                foreach (var h in hs) { mn = Mathf.Min(mn, h); mx = Mathf.Max(mx, h); }
                float relief = (mx - mn) * td2.size.y;
                Check(Mathf.Abs(relief - t.relief_m) <= t.relief_m * 0.05f + 0.05f, "Relief (max - min)", $"{relief:F2} m (expected {t.relief_m:F2})");
                Check(td2.terrainLayers.Length == t.layers.Length && td2.terrainLayers.All(x => x != null && x.diffuseTexture != null),
                      "Terrain layers", string.Join(", ", td2.terrainLayers.Select(x => x != null ? x.name : "null")));
                var am = td2.GetAlphamaps(0, 0, td2.alphamapWidth, td2.alphamapHeight);
                float worst = 0f;
                var share = new float[td2.alphamapLayers];
                for (int z = 0; z < td2.alphamapHeight; z++)
                    for (int x = 0; x < td2.alphamapWidth; x++)
                    {
                        float s2 = 0f;
                        for (int l = 0; l < td2.alphamapLayers; l++) { s2 += am[z, x, l]; share[l] += am[z, x, l]; }
                        worst = Mathf.Max(worst, Mathf.Abs(s2 - 1f));
                    }
                int cells = td2.alphamapWidth * td2.alphamapHeight;
                Check(worst < 0.01f, "Splat weights sum to 1", $"max error {worst:F4}");
                if (t.splat_share != null && t.splat_share.Length >= share.Length)
                {
                    float dev = Enumerable.Range(0, share.Length).Max(l => Mathf.Abs(share[l] / cells - t.splat_share[l]));
                    Check(dev < 0.03f, "Layer share matches Blender", "Unity " + string.Join("/", share.Select(v => (v / cells).ToString("P0"))) +
                          " vs Blender " + string.Join("/", t.splat_share.Take(share.Length).Select(v => v.ToString("P0"))) + $" (max diff {dev:P1})");
                }
                Check(td2.treeInstanceCount == t.tree_count, "Props (tree instances)", $"{td2.treeInstanceCount} (expected {t.tree_count})");
                if (t.emissive_layer >= 0)
                {
                    // Terrain layers cannot emit -> additive emissive overlay mesh over the layer's area (weight = transparency)
                    float lavaShare = share[t.emissive_layer] / cells;
                    Check(glowTris > 0 && glowCover >= lavaShare * 0.8f && glowCover <= lavaShare * 3f + 0.02f,
                          $"Emissive layer '{t.layers[t.emissive_layer].name}' glow overlay",
                          $"{glowTris} tris, covers {glowCover:P1} of terrain (layer share {lavaShare:P1})");
                }
            }
            var sceneOk = File.Exists(scenePath);
            Check(sceneOk, "Arena scene", sceneOk ? scenePath + (string.IsNullOrEmpty(prefabPath) ? "" : $" (+ {Path.GetFileName(prefabPath)})") : "missing");
            sb.AppendLine();
            sb.AppendLine(fail == 0 ? "**USABLE**" : $"**NOT USABLE**: {fail} failure(s)");
            var rpth = $"{Root}/Reports/{t.name}_terrain.md";
            File.WriteAllText(rpth, sb.ToString(), new UTF8Encoding(false));
            AssetDatabase.ImportAsset(rpth);
            Debug.Log($"[Bforge] terrain {(fail == 0 ? "USABLE" : "NOT USABLE")} - report: {rpth}\n{sb}");
            if (dialog) EditorUtility.DisplayDialog("Bforge", fail == 0 ? $"USABLE\n{rpth}" : $"NOT USABLE: {fail} failures\n{rpth}", "OK");
            return fail == 0;
        }

        // ------------------------------------------------------------------ validate
        public static bool Validate(GameObject prefab, BManifest m, string fbx, bool dialog)
        {
            var sb = new StringBuilder();
            int fail = 0, warn = 0;
            void Check(bool ok, string what, string detail, bool critical = true)
            {
                sb.AppendLine($"| {(ok ? "PASS" : critical ? "FAIL" : "WARN")} | {what} | {detail} |");
                if (!ok) { if (critical) fail++; else warn++; }
            }
            sb.AppendLine($"# Bforge usability report: {Path.GetFileName(fbx)}");
            sb.AppendLine($"Unity {Application.unityVersion} / pipeline shader: {LitShader()} / {DateTime.Now:yyyy-MM-dd HH:mm}");
            sb.AppendLine();
            sb.AppendLine("| Result | Check | Detail |");
            sb.AppendLine("|---|---|---|");

            var inst = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
            try
            {
                var anim = inst.GetComponent<Animator>();
                var av = anim != null ? anim.avatar : null;
                bool generic = m.rig == "generic";
                if (generic)
                {
                    Check(av != null && av.isValid && !av.isHuman, "Generic avatar", av == null ? "no avatar" : $"isHuman={av.isHuman} isValid={av.isValid}");
                    var mi = AssetImporter.GetAtPath(fbx) as ModelImporter;
                    Check(mi != null && !string.IsNullOrEmpty(mi.motionNodeName), "Root-motion node", mi == null ? "-" : $"'{mi.motionNodeName}'");
                }
                else
                {
                    Check(av != null && av.isHuman && av.isValid, "Humanoid avatar", av == null ? "no avatar" : $"isHuman={av.isHuman} isValid={av.isValid}");
                    int mapped = 0;
                    if (av != null && av.isHuman)
                        for (int b = 0; b < (int)HumanBodyBones.LastBone; b++)
                            if (anim.GetBoneTransform((HumanBodyBones)b) != null) mapped++;
                    Check(mapped >= (m.expected?.min_bones ?? 15), "Mapped human bones", $"{mapped} (min {m.expected?.min_bones ?? 15})");
                }

                var all = LoadClips(fbx);
                if (m.clips != null && m.clips.Length > 0)
                {
                    foreach (var bc in m.clips)
                    {
                        var c = all.FirstOrDefault(x => x.name == bc.name);
                        Check(c != null && Mathf.Abs(c.length - bc.seconds) < 0.1f && c.isLooping == bc.loop, $"Clip '{bc.name}'",
                              c == null ? "missing" : $"{c.length:F3}s (expected {bc.seconds:F3}s), loop={c.isLooping} (expected {bc.loop})");
                    }
                    var ctrl = anim != null ? anim.runtimeAnimatorController as AnimatorController : null;
                    int nStates = ctrl != null ? ctrl.layers[0].stateMachine.states.Length : 0;
                    Check(nStates >= m.clips.Length, "Animator states", $"{nStates} states / {m.clips.Length} clips, params: " +
                          (ctrl != null ? string.Join(",", ctrl.parameters.Select(x => x.name)) : "-"));
                }
                var clip = MainClip(fbx, m);
                Check(clip != null, "Animation clip", clip == null ? "none" : $"{clip.name} {clip.length:F3}s");
                if (clip != null)
                {
                    if (m.clips == null || m.clips.Length == 0)
                    {
                        float exp = m.expected?.clip_s ?? clip.length;
                        Check(Mathf.Abs(clip.length - exp) < 0.15f, "Clip length", $"{clip.length:F3}s (expected {exp:F3}s)");
                        Check(clip.isLooping, "Clip loops", clip.isLooping.ToString());
                    }
                    var mc = m.clips?.FirstOrDefault(x => x.name == clip.name);
                    float want = mc != null && mc.speed_mps > 0 ? mc.speed_mps : m.expected?.speed_mps ?? 0f;
                    if (want > 0f)
                    {
                        // Humanoid: averageSpeed. Generic: averageSpeed is always 0 -> use the motion-node curves (MotionT.*)
                        Vector3 v = generic ? MotionVelocity(clip) : clip.averageSpeed;
                        float spd = new Vector2(v.x, v.z).magnitude;
                        Check(Mathf.Abs(spd - want) <= want * 0.15f, "Root-motion speed", $"{spd:F3} m/s (expected {want:F2}, clip '{clip.name}')");
                        Check(v.z > 0f && Mathf.Abs(v.x) < Mathf.Abs(v.z) * 0.2f, "Moves forward (+Z)", $"averageSpeed=({v.x:F3},{v.y:F3},{v.z:F3})");
                        // curves can look right while the Animator applies them in a rotated motion-node frame -> play it for real
                        var (d, dyMax, _, _, _) = RuntimeRootMotion(inst, clip, Mathf.Max(clip.length, 1f));
                        float rs = new Vector2(d.x, d.z).magnitude / Mathf.Max(clip.length, 1f);
                        Check(Mathf.Abs(rs - want) <= want * 0.15f && d.z > 0f && dyMax < 0.05f, "Runtime root motion (Animator)",
                              $"{rs:F3} m/s, displacement ({d.x:F2},{d.y:F2},{d.z:F2}), max |dy| {dyMax:F3} m");
                    }
                }
                if (generic)
                {
                    // every clip keeps every bone joint above the ground (Play-mode regression: serpent fly tail -2.9 m, death wings -0.5 m)
                    var lows = LoadClips(fbx).Select(c => (c.name, r: RuntimeRootMotion(inst, c, c.length))).ToArray();
                    var worst = lows.OrderBy(x => x.r.lowY).FirstOrDefault();
                    Check(lows.Length == 0 || worst.r.lowY >= -0.05f, "Bones stay above ground (all clips)",
                          lows.Length == 0 ? "no clips" : $"lowest {worst.r.lowY:F2} m ({worst.r.lowBone} in '{worst.name}')");
                }
                foreach (var c in LoadClips(fbx).Where(c => c != clip))
                {
                    var (d, dyMax, xzMax, _, _) = RuntimeRootMotion(inst, c, c.length);
                    // action clips must be in place: Animator transition blends cut a root 'return' short -> drift per use
                    if (dyMax >= 0.05f || xzMax > 0.05f)
                        Check(false, $"Clip '{c.name}' stays in place", $"max travel {xzMax:F2} m, max |dy| {dyMax:F3} m, end ({d.x:F2},{d.y:F2},{d.z:F2})");
                }
                Check(anim != null && anim.runtimeAnimatorController != null && anim.applyRootMotion, "Animator ready", "controller + root motion");
                // 루트 회전 0: 모델 루트 바로 아래의 아마추어 노드를 검사 — FBX 축 변환이 남으면 여기 X 90° 가 생김.
                // Hips/root 본의 부모는 고유 방향(예: X 270°)을 가진 본일 수 있으므로 본이 아니라 아마추어 노드를 본다.
                Transform armT = null;
                Transform start = null;
                if (!generic && av != null && av.isHuman) start = anim.GetBoneTransform(HumanBodyBones.Hips);
                if (generic) start = inst.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == m.root_bone);
                if (start != null)
                {
                    armT = start;
                    while (armT.parent != null && armT.parent != inst.transform) armT = armT.parent;
                }
                Check(armT != null && Quaternion.Angle(armT.localRotation, Quaternion.identity) < 0.5f && Vector3.Distance(armT.lossyScale, Vector3.one) < 1e-2f,
                      "Armature root clean (rot 0, scale 1)", armT == null ? "armature node not found" : $"{armT.name}: rot={armT.localEulerAngles} scale={armT.lossyScale}");

                var rends = inst.GetComponentsInChildren<Renderer>(true);
                int badMats = rends.SelectMany(r => r.sharedMaterials).Count(x => x == null || x.shader == null || x.shader.name.Contains("InternalError"));
                int greyDefault = rends.SelectMany(r => r.sharedMaterials).Count(x => x != null && !AssetDatabase.GetAssetPath(x).StartsWith($"{Root}/Materials"));
                Check(badMats == 0, "No missing/pink materials", $"{badMats} bad");
                Check(greyDefault == 0, "Materials rebuilt from manifest", $"{greyDefault} slot(s) still using FBX-embedded material", false);

                int tris = 0;
                foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>(true)) if (smr.sharedMesh) tris += smr.sharedMesh.triangles.Length / 3;
                foreach (var mf in inst.GetComponentsInChildren<MeshFilter>(true)) if (mf.sharedMesh) tris += mf.sharedMesh.triangles.Length / 3;
                Check(tris <= (m.expected?.max_tris ?? 100000), "Triangle budget", $"{tris} (max {m.expected?.max_tris ?? 100000})", false);

                foreach (var bm in m.meshes.Where(x => x.cloth != null && x.cloth.mass > 0f))
                {
                    var cl = inst.GetComponentsInChildren<Cloth>(true).FirstOrDefault(c => c.name == bm.name);
                    int pinned = cl != null ? cl.coefficients.Count(c => c.maxDistance == 0f) : 0;
                    int n = cl != null ? cl.coefficients.Length : 0;
                    Check(cl != null && pinned > 0 && pinned < n, $"Cloth '{bm.name}'", cl == null ? "missing" : $"{pinned}/{n} pinned, {cl.capsuleColliders.Length} colliders");
                }
                if (m.tear != null && !string.IsNullOrEmpty(m.tear.mesh))
                {
                    var ts = inst.GetComponent<BforgeTearSwap>();
                    bool has = ts != null;
                    var ri = has ? ts.intact as SkinnedMeshRenderer : null;
                    var rt = has ? ts.torn as SkinnedMeshRenderer : null;
                    int vi = ri != null && ri.sharedMesh != null ? ri.sharedMesh.vertexCount : 0;
                    int vt = rt != null && rt.sharedMesh != null ? rt.sharedMesh.vertexCount : 0;
                    bool tornHidden = rt != null && !rt.enabled;
                    bool ok = has && ri != null && rt != null && tornHidden;
                    Check(ok, "Tear swap configured", !has ? "missing" : $"t={ts.tearTime:F3}s, intact {vi} verts / torn {vt} verts, torn hidden={tornHidden}");
                    Check(vt > 0 && vt < vi, "Torn mesh has the hole", $"{vi - vt} fewer vertices");
                }
                if (m.wind != null && m.wind.speed_mps > 0f)
                {
                    var w = inst.GetComponent<BforgeWind>();
                    Check(w != null, "Wind driver", w == null ? "missing" : $"{w.speed} m/s toward {w.direction}");
                }
                int texMats = rends.SelectMany(r => r.sharedMaterials).Distinct().Count(x => x != null && x.mainTexture != null);
                int wantTex = m.materials.Count(x => !string.IsNullOrEmpty(x.tex_albedo));
                if (wantTex > 0) Check(texMats >= wantTex, "Baked textures assigned", $"{texMats} material(s) with textures / {wantTex} in manifest");
                var demo = DemoScenePath(AssetName(fbx));
                bool inBuild = EditorBuildSettings.scenes.Any(x => x.path == demo && x.enabled);
                Check(File.Exists(demo) && inBuild, "Demo scene (open + Play)", File.Exists(demo) ? $"{demo}, in build settings={inBuild}" : "missing", false);
            }
            finally { Object.DestroyImmediate(inst); }

            sb.AppendLine();
            sb.AppendLine(fail == 0 ? $"**USABLE** ({warn} warning(s))" : $"**NOT USABLE**: {fail} failure(s), {warn} warning(s)");
            var name = AssetName(fbx);
            var rp = $"{Root}/Reports/{name}_usability.md";
            File.WriteAllText(rp, sb.ToString(), new UTF8Encoding(false));
            AssetDatabase.ImportAsset(rp);
            Debug.Log($"[Bforge] {(fail == 0 ? "USABLE" : "NOT USABLE")} - report: {rp}\n{sb}");
            if (dialog) EditorUtility.DisplayDialog("Bforge", fail == 0 ? $"USABLE ({warn} warnings)\n{rp}" : $"NOT USABLE: {fail} failures\n{rp}", "OK");
            return fail == 0;
        }
    }
}
