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
using System;
using System.IO;
using System.Linq;
using System.Text;
using Bforge;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace Bforge.EditorTools
{
    [Serializable] public class BMat { public string name; public float[] base_color; public float roughness; public float metallic; public float alpha = 1f; public float[] emission; public float emission_strength; public string role; }
    [Serializable] public class BCloth { public float pin_above_y; public float mass; public float stretching_stiffness; public float bending_stiffness; public float damping; }
    [Serializable] public class BMesh { public string name; public string[] materials; public BCloth cloth; public bool hidden; }
    [Serializable] public class BWind { public float speed_mps; public float[] dir_unity; public float gust; public float gust_period_s; public float turbulence; }
    [Serializable] public class BTear { public string mesh; public string torn_mesh; public float time_s; }
    [Serializable] public class BExpected { public float speed_mps; public float clip_s; public string forward; public int min_bones; public int max_tris; }
    [Serializable] public class BManifest { public int version; public string fbx; public int fps; public BMat[] materials; public BMesh[] meshes; public BWind wind; public BTear tear; public BExpected expected; public string[] cloth_colliders; }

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
            string name = Path.GetFileNameWithoutExtension(fbx).Replace("_Humanoid", "");
            Directory.CreateDirectory($"{Root}/Materials/{name}");
            Directory.CreateDirectory($"{Root}/Prefabs");
            Directory.CreateDirectory($"{Root}/Reports");
            AssetDatabase.Refresh();   // System.IO 로 만든 폴더를 AssetDatabase 에 등록 (CreateAsset 전 필수)

            ConfigureClip(fbx);
            var clip = LoadClip(fbx);
            var mats = BuildMaterials(m, name);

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
                    anim.runtimeAnimatorController = AnimatorController.CreateAnimatorControllerAtPathWithClip(ctrlPath, clip);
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
                var saved = PrefabUtility.SaveAsPrefabAsset(inst, prefabPath);
                Debug.Log($"[Bforge] prefab saved: {prefabPath}");
                BuildDemoScene(saved, name);
                return saved;
            }
            finally { Object.DestroyImmediate(inst); }
        }

        static string DemoScenePath(string name) => $"{Root}/Scenes/{name}_Demo.unity";

        // Play-ready scene: prefab instance + long walkway (root motion walks forward forever) + sun + follow camera.
        // Created additively so the user's open scene is untouched; an existing demo scene is kept (user edits
        // survive rebuilds, the prefab instance picks up prefab changes).
        static void BuildDemoScene(GameObject prefab, string name)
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

        static void ConfigureClip(string fbx)
        {
            var mi = AssetImporter.GetAtPath(fbx) as ModelImporter;
            if (mi == null) return;
            var clips = mi.clipAnimations.Length > 0 ? mi.clipAnimations : mi.defaultClipAnimations;
            foreach (var c in clips)
            {
                c.loopTime = true;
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

        static AnimationClip LoadClip(string fbx) =>
            AssetDatabase.LoadAllAssetsAtPath(fbx).OfType<AnimationClip>().FirstOrDefault(c => !c.name.StartsWith("__preview__"));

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

        static System.Collections.Generic.Dictionary<string, Material> BuildMaterials(BManifest m, string name)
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
                Check(av != null && av.isHuman && av.isValid, "Humanoid avatar", av == null ? "no avatar" : $"isHuman={av.isHuman} isValid={av.isValid}");
                int mapped = 0;
                if (av != null && av.isHuman)
                    for (int b = 0; b < (int)HumanBodyBones.LastBone; b++)
                        if (anim.GetBoneTransform((HumanBodyBones)b) != null) mapped++;
                Check(mapped >= (m.expected?.min_bones ?? 15), "Mapped human bones", $"{mapped} (min {m.expected?.min_bones ?? 15})");

                var clip = LoadClip(fbx);
                Check(clip != null, "Animation clip", clip == null ? "none" : $"{clip.name} {clip.length:F3}s");
                if (clip != null)
                {
                    float exp = m.expected?.clip_s ?? clip.length;
                    Check(Mathf.Abs(clip.length - exp) < 0.15f, "Clip length", $"{clip.length:F3}s (expected {exp:F3}s)");
                    Check(clip.isLooping, "Clip loops", clip.isLooping.ToString());
                    Vector3 v = clip.averageSpeed;
                    float spd = new Vector2(v.x, v.z).magnitude, expS = m.expected?.speed_mps ?? spd;
                    Check(Mathf.Abs(spd - expS) <= expS * 0.15f, "Root-motion speed", $"{spd:F3} m/s (expected {expS:F2})");
                    Check(v.z > 0f && Mathf.Abs(v.x) < Mathf.Abs(v.z) * 0.2f, "Walks forward (+Z)", $"averageSpeed=({v.x:F3},{v.y:F3},{v.z:F3})");
                }
                Check(anim != null && anim.runtimeAnimatorController != null && anim.applyRootMotion, "Animator ready", "controller + root motion");
                // 루트 회전 0: 모델 루트 바로 아래의 아마추어 노드를 검사 — FBX 축 변환이 남으면 여기 X 90° 가 생김.
                // Hips 의 부모는 'root' 같은 본일 수 있고 본은 고유 방향(예: X 270°)을 가지므로 검사 대상이 아님.
                Transform armT = null;
                if (av != null && av.isHuman)
                {
                    var hips = anim.GetBoneTransform(HumanBodyBones.Hips);
                    if (hips != null)
                    {
                        armT = hips;
                        while (armT.parent != null && armT.parent != inst.transform) armT = armT.parent;
                    }
                }
                Check(armT != null && Quaternion.Angle(armT.localRotation, Quaternion.identity) < 0.5f && Vector3.Distance(armT.lossyScale, Vector3.one) < 1e-2f,
                      "Armature root clean (rot 0, scale 1)", armT == null ? "no hips parent" : $"{armT.name}: rot={armT.localEulerAngles} scale={armT.lossyScale}");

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
                var demo = DemoScenePath(Path.GetFileNameWithoutExtension(fbx).Replace("_Humanoid", ""));
                bool inBuild = EditorBuildSettings.scenes.Any(x => x.path == demo && x.enabled);
                Check(File.Exists(demo) && inBuild, "Demo scene (open + Play)", File.Exists(demo) ? $"{demo}, in build settings={inBuild}" : "missing", false);
            }
            finally { Object.DestroyImmediate(inst); }

            sb.AppendLine();
            sb.AppendLine(fail == 0 ? $"**USABLE** ({warn} warning(s))" : $"**NOT USABLE**: {fail} failure(s), {warn} warning(s)");
            var name = Path.GetFileNameWithoutExtension(fbx).Replace("_Humanoid", "");
            var rp = $"{Root}/Reports/{name}_usability.md";
            File.WriteAllText(rp, sb.ToString(), new UTF8Encoding(false));
            AssetDatabase.ImportAsset(rp);
            Debug.Log($"[Bforge] {(fail == 0 ? "USABLE" : "NOT USABLE")} - report: {rp}\n{sb}");
            if (dialog) EditorUtility.DisplayDialog("Bforge", fail == 0 ? $"USABLE ({warn} warnings)\n{rp}" : $"NOT USABLE: {fail} failures\n{rp}", "OK");
            return fail == 0;
        }
    }
}
