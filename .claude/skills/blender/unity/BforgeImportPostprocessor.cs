// bforge -> Unity import post-processor (Unity 2021.3+)
// - *_Collider / *_ColliderConvex children: add MeshCollider (convex when suffix Convex), remove renderer
// - *_LOD0.._LODn: Unity auto-creates LODGroup(s); here we only tune screen-relative heights
// - files named *_Humanoid.fbx (bforge unity.export adds the suffix when a 'Hips' bone exists) import as Humanoid,
//   *_Generic.fbx (other rigs: creatures, bosses) as Generic; both are axis-baked by bforge (rig_mode='baked')
//   (transformPaths is empty on the very first import, so bone-name detection alone cannot work)
//   and Mecanim-named bones (Hips, Chest, LeftFoot ...) are mapped by name (auto-mapping skipped Chest)
// Applies to assets whose path contains "/Bforge/" or "bforge" (case-insensitive).
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;

public class BforgeImportPostprocessor : AssetPostprocessor
{
    static bool IsBforge(string path)
    {
        var p = path.Replace('\\', '/');
        return p.Contains("/Bforge/") || p.ToLowerInvariant().Contains("bforge");
    }

    static bool IsHumanoid(string path, ModelImporter importer)
    {
        if (System.IO.Path.GetFileNameWithoutExtension(path).EndsWith("_Humanoid")) return true;
        var paths = importer.transformPaths;   // populated on re-import only
        return paths != null && paths.Any(p => p == "Hips" || p.EndsWith("/Hips"));
    }

    void OnPreprocessModel()
    {
        if (!IsBforge(assetPath)) return;
        var importer = (ModelImporter)assetImporter;
        importer.globalScale = 1f;
        // Humanoid (bforge rig_mode='baked'): data is already Y-up / +Z forward with identity root,
        // so axis conversion must NOT be baked again (it rotated characters 180 deg to face -Z).
        var stem = System.IO.Path.GetFileNameWithoutExtension(assetPath);
        importer.bakeAxisConversion = !(stem.EndsWith("_Humanoid") || stem.EndsWith("_Generic"));
        if (stem.EndsWith("_Generic"))
        {
            importer.animationType = ModelImporterAnimationType.Generic;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;   // root motion needs an avatar
        }
        importer.importBlendShapes = true;
        importer.materialImportMode = ModelImporterMaterialImportMode.ImportViaMaterialDescription;
        // animationType must be decided in OnPreprocessModel (too late in OnPreprocessAnimation)
        if (IsHumanoid(assetPath, importer))
        {
            importer.animationType = ModelImporterAnimationType.Human;
            MapHumanBonesByName(importer, assetPath);
        }
    }

    // Unity auto-mapping skips optional bones such as Chest (its rotation was discarded) and can pick meshes
    // for Jaw/Eyes. bforge names bones exactly like Mecanim (HumanTrait.BoneName), so map them by name.
    // transformPaths is empty on the first import, so node names are read from the binary FBX itself.
    static void MapHumanBonesByName(ModelImporter importer, string path)
    {
        var nodes = FbxModelNames(path);
        var bones = HumanTrait.BoneName.Where(nodes.Contains).ToList();
        bool complete = Enumerable.Range(0, HumanTrait.BoneCount)
            .Where(HumanTrait.RequiredBone).All(i => bones.Contains(HumanTrait.BoneName[i]));
        if (!complete) return;   // not a bforge-named rig: leave Unity's auto-mapping
        var hd = importer.humanDescription;
        // First import: skeleton is still empty and Unity ignores the explicit mapping (auto-maps instead),
        // so import once more after this one finishes; the skeleton exists then and the mapping sticks.
        if (hd.skeleton == null || hd.skeleton.Length == 0)
            EditorApplication.delayCall += () => AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate);
        hd.human = bones.Select(n => new HumanBone
            { humanName = n, boneName = n, limit = new HumanLimit { useDefaultValues = true } }).ToArray();
        importer.humanDescription = hd;
    }

    // Binary FBX stores each node name as "<name>\0\x01Model" preceded by its uint32 length.
    static HashSet<string> FbxModelNames(string path)
    {
        var names = new HashSet<string>();
        byte[] d;
        try { d = File.ReadAllBytes(path); }
        catch (IOException) { return names; }
        byte[] tag = { 0, 1, (byte)'M', (byte)'o', (byte)'d', (byte)'e', (byte)'l' };
        for (int p = 0; p + tag.Length <= d.Length; p++)
        {
            int k = 0;
            while (k < tag.Length && d[p + k] == tag[k]) k++;
            if (k < tag.Length) continue;
            for (int start = p; start >= 4 && p - start <= 128; start--)
            {
                if (BitConverter.ToUInt32(d, start - 4) == p + tag.Length - start)
                {
                    names.Add(Encoding.UTF8.GetString(d, start, p - start));
                    break;
                }
            }
        }
        return names;
    }

    void OnPostprocessModel(GameObject root)
    {
        if (!IsBforge(assetPath)) return;
        foreach (var t in root.GetComponentsInChildren<Transform>(true))
        {
            if (!t.name.Contains("_Collider")) continue;
            var mf = t.GetComponent<MeshFilter>();
            if (mf == null || mf.sharedMesh == null) continue;
            var mc = t.gameObject.AddComponent<MeshCollider>();
            mc.sharedMesh = mf.sharedMesh;
            mc.convex = t.name.EndsWith("Convex");
            var mr = t.GetComponent<MeshRenderer>();
            if (mr != null) UnityEngine.Object.DestroyImmediate(mr, true);
            UnityEngine.Object.DestroyImmediate(mf, true);
        }
        // LODGroup sits on the parent of the *_LODn meshes, which is usually a child of the model root
        float[] screen = { 0.5f, 0.2f, 0.06f, 0.02f };
        foreach (var lod in root.GetComponentsInChildren<LODGroup>(true))
        {
            var lods = lod.GetLODs();
            for (int i = 0; i < lods.Length; i++)
                lods[i].screenRelativeTransitionHeight = screen[Mathf.Min(i, screen.Length - 1)];
            lod.SetLODs(lods);
        }
    }
}
