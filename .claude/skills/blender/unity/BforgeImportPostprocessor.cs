// bforge → Unity 임포트 후처리
// - *_Collider / *_ColliderConvex 자식: MeshCollider 추가(Convex 옵션), MeshRenderer/MeshFilter 렌더 제거
// - *_LOD0.._LODn: Unity 가 LODGroup 자동 생성 (FBX 기본 동작) — 여기서는 화면 비율만 조정
// - 본 'Hips' 가 있으면 Humanoid 리그로 임포트
using System.Linq;
using UnityEditor;
using UnityEngine;

public class BforgeImportPostprocessor : AssetPostprocessor
{
    static bool IsBforge(string path) =>
        path.Replace('\\', '/').Contains("/Bforge/") || path.ToLowerInvariant().Contains("bforge");

    void OnPreprocessModel()
    {
        if (!IsBforge(assetPath)) return;
        var importer = (ModelImporter)assetImporter;
        importer.globalScale = 1f;
        importer.bakeAxisConversion = true;
        importer.importBlendShapes = true;
        importer.materialImportMode = ModelImporterMaterialImportMode.ImportViaMaterialDescription;
    }

    void OnPreprocessAnimation()
    {
        if (!IsBforge(assetPath)) return;
        var importer = (ModelImporter)assetImporter;
        // Hips 본이 있으면 Humanoid (Mecanim 자동 매핑: bforge unity.humanoid_names 규약)
        if (importer.transformPaths != null && importer.transformPaths.Any(p => p.EndsWith("/Hips") || p == "Hips"))
            importer.animationType = ModelImporterAnimationType.Human;
    }

    void OnPostprocessModel(GameObject root)
    {
        if (!IsBforge(assetPath)) return;
        foreach (var t in root.GetComponentsInChildren<Transform>(true))
        {
            if (!t.name.Contains("_Collider")) continue;
            var mf = t.GetComponent<MeshFilter>();
            if (mf == null) continue;
            var mc = t.gameObject.AddComponent<MeshCollider>();
            mc.sharedMesh = mf.sharedMesh;
            mc.convex = t.name.EndsWith("Convex");
            Object.DestroyImmediate(t.GetComponent<MeshRenderer>());
            Object.DestroyImmediate(mf);
        }
        var lod = root.GetComponent<LODGroup>();
        if (lod != null)
        {
            var lods = lod.GetLODs();
            float[] screen = { 0.5f, 0.2f, 0.06f, 0.02f };
            for (int i = 0; i < lods.Length; i++)
                lods[i].screenRelativeTransitionHeight = screen[Mathf.Min(i, screen.Length - 1)];
            lod.SetLODs(lods);
        }
    }
}
