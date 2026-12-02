// bforge -> Unity import post-processor (Unity 2021.3+)
// - *_Collider / *_ColliderConvex children: add MeshCollider (convex when suffix Convex), remove renderer
// - *_LOD0.._LODn: Unity auto-creates LODGroup(s); here we only tune screen-relative heights
// - files named *_Humanoid.fbx (bforge unity.export adds the suffix when a 'Hips' bone exists) import as Humanoid
//   (transformPaths is empty on the very first import, so bone-name detection alone cannot work)
// Applies to assets whose path contains "/Bforge/" or "bforge" (case-insensitive).
using System.Linq;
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
        importer.bakeAxisConversion = !System.IO.Path.GetFileNameWithoutExtension(assetPath).EndsWith("_Humanoid");
        importer.importBlendShapes = true;
        importer.materialImportMode = ModelImporterMaterialImportMode.ImportViaMaterialDescription;
        // animationType must be decided in OnPreprocessModel (too late in OnPreprocessAnimation)
        if (IsHumanoid(assetPath, importer))
            importer.animationType = ModelImporterAnimationType.Human;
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
            if (mr != null) Object.DestroyImmediate(mr, true);
            Object.DestroyImmediate(mf, true);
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
