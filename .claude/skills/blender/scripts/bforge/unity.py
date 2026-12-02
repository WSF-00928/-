"""Unity 연동 익스포트.

- prepare(): LOD 체인(_LOD0.._LODn, Unity 가 LODGroup 자동 생성) + 콜라이더 메쉬(_Collider) 를 루트 Empty 아래 구성
- humanoid_names(): bforge biped 본 이름 → Unity Mecanim 자동 매핑 이름 (Hips/Spine/LeftUpperLeg ...)
- export(): Unity 좌표계(Y-up, -Z forward) FBX — 회전 0·스케일 1 로 임포트되도록 변환 굽기
- install_editor_script(): Assets/Editor 에 임포터 후처리 스크립트 설치
  (_Collider → MeshCollider(convex 옵션) + 렌더러 제거, Hips 있으면 Humanoid 리그)
"""
from __future__ import annotations

import os
import shutil

import bmesh
import bpy

from .compat import override
from .core import select_only

HUMANOID = {
    "hips": "Hips", "spine": "Spine", "chest": "Chest", "neck": "Neck", "head": "Head",
    "shoulder.L": "LeftShoulder", "upper_arm.L": "LeftUpperArm", "forearm.L": "LeftLowerArm", "hand.L": "LeftHand",
    "shoulder.R": "RightShoulder", "upper_arm.R": "RightUpperArm", "forearm.R": "RightLowerArm", "hand.R": "RightHand",
    "thigh.L": "LeftUpperLeg", "shin.L": "LeftLowerLeg", "foot.L": "LeftFoot",
    "thigh.R": "RightUpperLeg", "shin.R": "RightLowerLeg", "foot.R": "RightFoot",
}


def humanoid_names(arm) -> dict:
    """본 이름 변경 (연결된 정점 그룹·제약 서브타깃은 Blender 가 자동 갱신)."""
    renamed = {}
    for b in arm.data.bones:
        new = HUMANOID.get(b.name)
        if new:
            renamed[b.name] = new
            b.name = new
    return renamed


def _copy(obj, name):
    c = obj.copy()
    c.data = obj.data.copy()
    c.name = name
    for coll in obj.users_collection:
        coll.objects.link(c)
    return c


def prepare(obj, lods=(1.0, 0.5, 0.2), collider: str | None = "convex", root_name: str | None = None):
    """obj → Root(Empty){ name_LOD0, name_LOD1, ..., name_Collider }.

    lods     : 각 LOD 의 삼각형 비율 (Decimate COLLAPSE, LOD0 은 원본)
    collider : 'convex' | 'box' | 'mesh' | None
    """
    from .geo import empty
    base = root_name or obj.name
    obj.name = f"{base}_LOD0"            # 루트가 기본 이름을 갖도록 먼저 비움
    root = empty(base, loc=tuple(obj.location))
    out = {"root": root, "lods": [], "collider": None}
    for i, ratio in enumerate(lods):
        o = obj if i == 0 else _copy(obj, f"{base}_LOD{i}")
        if ratio < 1.0:
            m = o.modifiers.new("LOD", "DECIMATE")
            m.ratio = ratio
            m.use_collapse_triangulate = True
        o.parent = root
        o.location = (0, 0, 0)
        out["lods"].append(o)
    if collider:
        dg = bpy.context.evaluated_depsgraph_get()
        src = obj.evaluated_get(dg).to_mesh()
        bm = bmesh.new()
        bm.from_mesh(src)
        obj.evaluated_get(dg).to_mesh_clear()
        if collider == "convex":
            res = bmesh.ops.convex_hull(bm, input=bm.verts)
            bmesh.ops.delete(bm, geom=res["geom_interior"] + res["geom_unused"], context="VERTS")
        elif collider == "box":
            xs, ys, zs = zip(*[v.co[:] for v in bm.verts])
            bm.clear()
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts:
                v.co.x = (min(xs) + max(xs)) / 2 + v.co.x * (max(xs) - min(xs))
                v.co.y = (min(ys) + max(ys)) / 2 + v.co.y * (max(ys) - min(ys))
                v.co.z = (min(zs) + max(zs)) / 2 + v.co.z * (max(zs) - min(zs))
        me = bpy.data.meshes.new(f"{base}_Collider")
        bm.to_mesh(me)
        bm.free()
        col = bpy.data.objects.new(f"{base}_Collider{'Convex' if collider == 'convex' else ''}", me)
        for coll in obj.users_collection:
            coll.objects.link(col)
        col.parent = root
        # 콜라이더 메쉬는 obj 로컬 좌표 → obj 의 회전/스케일을 그대로 적용해야 LOD 와 정렬됨
        col.rotation_mode = obj.rotation_mode
        col.rotation_euler, col.scale = obj.rotation_euler.copy(), obj.scale.copy()
        if obj.rotation_mode == "QUATERNION":
            col.rotation_quaternion = obj.rotation_quaternion.copy()
        col.display_type = "WIRE"
        col.hide_render = True
        out["collider"] = col
    return out


def export(path: str, objects=None, animation=True, apply_modifiers=True, humanoid: bool | None = None) -> str:
    """Unity 용 FBX. objects=None 이면 씬 전체.
    humanoid=True(또는 None 이면 'Hips' 본 자동 감지) → 파일명에 '_Humanoid' 를 붙여 임포터가 첫 임포트부터
    Humanoid 리그로 설정 (Unity 의 transformPaths 는 첫 임포트 시 비어 있어 본 이름 감지가 불가)."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cand = objects if objects is not None else list(bpy.context.scene.objects)
    if humanoid is None:
        humanoid = any(o.type == "ARMATURE" and "Hips" in o.data.bones for o in cand)
    stem, ext = os.path.splitext(path)
    if humanoid and not stem.endswith("_Humanoid"):
        path = f"{stem}_Humanoid{ext}"
    sel = list(bpy.context.scene.objects)
    if objects is not None:
        sel = []
        for o in objects:
            sel.append(o)
            sel.extend(o.children_recursive)
        select_only(sel)
    # 'Apply Transform'(bake_space_transform) 은 Blender 가 실험 기능으로 표시 — 아마추어/애니메이션이 있으면
    # 본 축이 틀어지는 알려진 문제가 있어 정적 메쉬에서만 사용 (리그는 Unity 가 축 변환을 처리)
    rigged = any(o.type == "ARMATURE" or (o.animation_data and o.animation_data.action) for o in sel)
    with bpy.context.temp_override(**override()):
        bpy.ops.export_scene.fbx(
            filepath=path, use_selection=objects is not None,
            apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
            axis_forward="-Z", axis_up="Y", bake_space_transform=not rigged,
            use_mesh_modifiers=apply_modifiers, mesh_smooth_type="FACE", use_tspace=True,
            add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
            bake_anim=animation, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=True,
            bake_anim_simplify_factor=0.5, path_mode="COPY", embed_textures=True,
            object_types={"MESH", "ARMATURE", "EMPTY"},
        )
    return path


def install_editor_script(unity_project: str) -> str:
    """<project>/Assets/Editor/BforgeImportPostprocessor.cs 설치."""
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                       "unity", "BforgeImportPostprocessor.cs")
    dst_dir = os.path.join(unity_project, "Assets", "Editor")
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, "BforgeImportPostprocessor.cs")
    shutil.copyfile(src, dst)
    return dst
