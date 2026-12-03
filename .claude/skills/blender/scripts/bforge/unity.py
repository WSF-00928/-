"""Unity 연동 익스포트.

- prepare(): LOD 체인(_LOD0.._LODn, Unity 가 LODGroup 자동 생성) + 콜라이더 메쉬(_Collider) 를 루트 Empty 아래 구성
- humanoid_names(): bforge biped 본 이름 → Unity Mecanim 자동 매핑 이름 (Hips/Spine/LeftUpperLeg ...)
- export(): Unity 좌표계(Y-up, -Z forward) FBX — 회전 0·스케일 1 로 임포트되도록 변환 굽기
- bake_variant(): 특정 프레임 상태(찢어짐 등)를 스킨드 정적 메쉬로 굽기 (Unity 메쉬 교체용)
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


def _limit_hull(bm, max_tris=255):
    """볼록 헐 삼각형 수를 Unity 한도(255) 이하로: 최원점 샘플링(극점 보존)으로 정점을 줄여 다시 hull.
    삼각 볼록다면체는 F = 2V − 4 → V ≤ (max_tris + 4) / 2."""
    bmesh.ops.triangulate(bm, faces=bm.faces)
    if len(bm.faces) <= max_tris:
        return
    pts = [v.co.copy() for v in bm.verts]
    n_keep = (max_tris + 4) // 2
    # 최원점 샘플링: 축 극점 6개로 시작 → 남은 점 중 선택 집합과 가장 먼 점을 반복 추가
    chosen = []
    for axis in range(3):
        chosen.append(min(range(len(pts)), key=lambda i: pts[i][axis]))
        chosen.append(max(range(len(pts)), key=lambda i: pts[i][axis]))
    chosen = list(dict.fromkeys(chosen))
    dmin = [min((p - pts[c]).length_squared for c in chosen) for p in pts]
    while len(chosen) < n_keep:
        i = max(range(len(pts)), key=dmin.__getitem__)
        chosen.append(i)
        pi = pts[i]
        dmin = [min(dv, (p - pi).length_squared) for dv, p in zip(dmin, pts)]
    bm.clear()
    for i in chosen:
        bm.verts.new(pts[i])
    res = bmesh.ops.convex_hull(bm, input=list(bm.verts))
    bmesh.ops.delete(bm, geom=res["geom_interior"] + res["geom_unused"], context="VERTS")
    bmesh.ops.triangulate(bm, faces=bm.faces)


def prepare(obj, lods=(1.0, 0.5, 0.2), collider: str | None = "convex", root_name: str | None = None,
            max_tris: int = 255):
    """obj → Root(Empty){ name_LOD0, name_LOD1, ..., name_Collider }.

    lods     : 각 LOD 의 삼각형 비율 (Decimate COLLAPSE, LOD0 은 원본)
    collider : 'convex' | 'box' | 'mesh' | None
    max_tris : convex 콜라이더 삼각형 상한 (Unity PhysX 한도 255)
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
            _limit_hull(bm, max_tris)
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


def _deep_copy(objs):
    """오브젝트+데이터 복제 후 부모·모디파이어·제약(IK/pole 포함) 참조를 복제본으로 재연결."""
    m = {}
    for o in objs:
        c = o.copy()
        if o.data is not None:
            c.data = o.data.copy()
        for coll in o.users_collection:
            coll.objects.link(c)
        m[o] = c
    for o, c in m.items():
        if o.parent in m:   # parent 대입은 matrix_parent_inverse 를 단위행렬로 초기화 → 원본 값 복원
            pinv = o.matrix_parent_inverse.copy()   # (본 부착 머리 메쉬가 1.5 m 앞으로 밀렸던 원인)
            c.parent = m[o.parent]
            c.parent_type, c.parent_bone = o.parent_type, o.parent_bone
            c.matrix_parent_inverse = pinv
        for md in c.modifiers:     # Armature.object, Shrinkwrap.target, Mirror.mirror_object 등 모든 오브젝트 참조
            for attr in ("object", "target", "auxiliary_target", "mirror_object", "offset_object", "origin",
                         "start_cap", "end_cap", "texture_coords_object"):
                ref = getattr(md, attr, None)
                if ref in m:
                    setattr(md, attr, m[ref])
        cons = list(c.constraints)
        if c.type == "ARMATURE":
            for pb in c.pose.bones:
                cons.extend(pb.constraints)
        for cn in cons:
            for attr in ("target", "pole_target"):
                if getattr(cn, attr, None) in m:
                    setattr(cn, attr, m[getattr(cn, attr)])
    return [m[o] for o in objs]


# Unity Humanoid 는 체인이 끊기면(예: 다리 IK 가 발을 foot_ctrl 아래로 옮김) 필수 본을 못 찾아 isHuman=False
HUMAN_PARENT = {
    "LeftFoot": "LeftLowerLeg", "RightFoot": "RightLowerLeg",
    "LeftLowerLeg": "LeftUpperLeg", "RightLowerLeg": "RightUpperLeg",
    "LeftLowerArm": "LeftUpperArm", "RightLowerArm": "RightUpperArm",
    "LeftHand": "LeftLowerArm", "RightHand": "RightLowerArm",
}


def _human_chain_breaks(arm) -> dict:
    bones = arm.data.bones
    return {c: p for c, p in HUMAN_PARENT.items()
            if c in bones and p in bones and (bones[c].parent is None or bones[c].parent.name != p)}


def _fk_humanoid(arm):
    """(익스포트 복제본 전용) 제약(IK 등) 포함 평가 포즈를 FK 키로 굽고, 끊긴 Humanoid 체인을 다시 잇고,
    아마추어 오브젝트·Hips 위 본(root 등)의 이동을 Hips 로 옮기고(루트 모션), 쓰이지 않는 비변형 컨트롤 본(foot_ctrl/knee_pole 등)을
    제거. 생성한 액션을 반환 (해당 사항이 없으면 None)."""
    from mathutils import Quaternion
    breaks = _human_chain_breaks(arm)
    if not breaks and "Hips" not in arm.data.bones:
        return None
    sc = bpy.context.scene
    frames = range(sc.frame_start, sc.frame_end + 1)
    cur = sc.frame_current
    targets = {cn.subtarget for pb in arm.pose.bones for cn in pb.constraints if getattr(cn, "subtarget", "")}
    targets |= {cn.pole_subtarget for pb in arm.pose.bones for cn in pb.constraints
                if getattr(cn, "pole_subtarget", "")}
    poses = []
    m0 = None
    for f in frames:
        sc.frame_set(f)
        if m0 is None:
            m0 = arm.matrix_world.copy()
        mo = m0.inverted() @ arm.matrix_world          # 오브젝트 이동(보행 전진 등)을 본 포즈에 합침
        poses.append({pb.name: mo @ pb.matrix for pb in arm.pose.bones})
    sc.frame_set(cur)
    # Humanoid 는 Hips 위(비휴머노이드) 본의 움직임을 버림 → 그 이동/회전을 Hips 로 옮겨야 루트 모션이 남음
    if "Hips" in arm.pose.bones:
        for anc in arm.pose.bones["Hips"].parent_recursive:
            rest = anc.bone.matrix_local.copy()
            for pose in poses:
                pose[anc.name] = rest
    for pb in arm.pose.bones:
        for cn in list(pb.constraints):
            pb.constraints.remove(cn)
    bone_parented = {o.parent_bone for o in bpy.data.objects if o.parent == arm and o.parent_type == "BONE"}
    select_only([arm])
    with bpy.context.temp_override(**override(arm)):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.data.edit_bones
        for c, p in breaks.items():
            eb[c].use_connect = False
            eb[c].parent = eb[p]
        for name in targets:
            b = eb.get(name)
            if b is not None and not b.use_deform and not b.children and name not in bone_parented:
                eb.remove(b)
        bpy.ops.object.mode_set(mode="OBJECT")
    act = bpy.data.actions.new(arm.name + "_FK")
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = act
    arm.matrix_world = m0                               # 오브젝트는 시작 위치에 고정 (이동은 Hips 키로)
    order = sorted(arm.pose.bones, key=lambda pb: len(pb.parent_recursive))
    prev = {}
    for f, pose in zip(frames, poses):
        for pb in order:
            if pb.name not in pose:
                continue
            m = pb.bone.matrix_local.inverted() @ pose[pb.name]
            if pb.parent is not None and pb.parent.name in pose:
                rest = pb.parent.bone.matrix_local.inverted() @ pb.bone.matrix_local
                m = rest.inverted() @ pose[pb.parent.name].inverted() @ pose[pb.name]
            loc, rot, scl = m.decompose()
            if pb.name in prev:
                rot.make_compatible(prev[pb.name])
            prev[pb.name] = rot
            pb.rotation_mode = "QUATERNION"
            pb.location, pb.rotation_quaternion, pb.scale = loc, Quaternion(rot), scl
            for path in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(path, frame=f)
    sc.frame_set(cur)
    return act


def _bake_modifiers(objs, armatures) -> list:
    """(익스포트 복제본 전용) Armature 를 제외한 모디파이어를 메쉬로 굽기 — FBX 익스포터의 use_mesh_modifiers 와
    같은 결과(아마추어 REST 포즈로 평가)를 축 변환 '전'에 만든다. GN·Shrinkwrap 은 오브젝트 로컬 축으로 계산되므로
    축 변환 뒤 평가하면 모양이 달라짐 (바람 흔들림 머리카락이 ~1 m 옆으로 밀렸음). 새로 만든 메쉬 목록 반환."""
    made = []
    prev = [(a, a.data.pose_position) for a in armatures]
    for a, _ in prev:
        a.data.pose_position = "REST"
    dg = bpy.context.evaluated_depsgraph_get()
    meshes = [bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
              for o in objs]
    for a, pp in prev:
        a.data.pose_position = pp
    for o, me in zip(objs, meshes):
        old = o.data
        o.data = me
        made.append(me)
        if old.users == 0:
            bpy.data.meshes.remove(old)
        for m in [m for m in o.modifiers if m.type != "ARMATURE"]:
            o.modifiers.remove(m)
    return made


def export(path: str, objects=None, animation=True, apply_modifiers=True, humanoid: bool | None = None,
           rig_mode: str = "baked", clips: bool | None = None) -> str:
    """Unity 용 FBX. objects=None 이면 씬 전체.

    humanoid=True(또는 None 이면 'Hips' 본 자동 감지) → 파일명에 '_Humanoid' 를 붙여 임포터가 첫 임포트부터
    Humanoid 리그로 설정 (Unity 의 transformPaths 는 첫 임포트 시 비어 있어 본 이름 감지가 불가).

    rig_mode (아마추어/애니메이션 포함 시)
      'baked'  : 복제본에서 X −90° 회전을 데이터에 굽고 오브젝트는 +90° → 익스포터 축 변환과 상쇄되어
                 FBX 루트 회전 0, 데이터는 Y-up·정면 +Z. (Unity 측 bakeAxisConversion 은 끔 — 임포터가 처리)
      'classic': 이전 방식 (루트에 X 90° 가 남고, bakeAxisConversion 시 정면이 −Z 로 뒤집히는 것이 실측됨)
    정적 메쉬는 bake_space_transform(Apply Transform) 사용 — 실측 정상.
    애니메이션: 활성 액션 1개, 키 단순화 0 (단순화는 접지 발 미끄러짐을 유발).
    clips (None=자동): 아마추어에 arm['bforge_clips'] (creature.* 가 기록) 가 2개 이상이면 클립마다 NLA 스트립을 만들어
      FBX 테이크 N개(idle·move·attack…)로 내보냄. 비-휴머노이드 리그는 '_Generic' 접미사 → Unity Generic + 축 변환 중복 방지.
    """
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cand = objects if objects is not None else list(bpy.context.scene.objects)
    if humanoid is None:
        humanoid = any(o.type == "ARMATURE" and "Hips" in o.data.bones for o in cand)
    if objects is not None:
        sel = []
        for o in objects:
            for x in [o, *o.children_recursive]:
                if x not in sel:
                    sel.append(x)
    else:
        sel = [o for o in bpy.context.scene.objects if o.type in ("MESH", "ARMATURE", "EMPTY")]
    rigged = any(o.type == "ARMATURE" or (o.animation_data and o.animation_data.action) for o in sel)
    has_arm = any(o.type == "ARMATURE" for o in sel)
    stem, ext = os.path.splitext(path)
    if humanoid and not stem.endswith("_Humanoid"):
        path = f"{stem}_Humanoid{ext}"
    elif has_arm and not humanoid and rig_mode == "baked" and not stem.endswith("_Generic"):
        path = f"{stem}_Generic{ext}"
    clip_arms = [o for o in sel if o.type == "ARMATURE" and len(o.get("bforge_clips", {})) > 1]
    use_clips = animation and (bool(clip_arms) if clips is None else bool(clips))
    kw = dict(filepath=path, use_selection=True, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
              axis_forward="-Z", axis_up="Y", use_mesh_modifiers=apply_modifiers, mesh_smooth_type="FACE",
              use_tspace=True, add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
              bake_anim=animation, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
              bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0,
              path_mode="COPY", embed_textures=True, object_types={"MESH", "ARMATURE", "EMPTY"})
    if not rigged:
        select_only(sel)
        with bpy.context.temp_override(**override(objects=sel)):
            bpy.ops.export_scene.fbx(bake_space_transform=True, **kw)
        return path
    if rig_mode == "classic":
        select_only(sel)
        with bpy.context.temp_override(**override(objects=sel)):
            bpy.ops.export_scene.fbx(bake_space_transform=False, **kw)
        return path
    # --- baked: 복제본에 Unity 공간 회전을 굽고 내보낸 뒤 삭제 (원본 씬 불변)
    renamed = {}
    for o in sel:                                   # 복제본이 원래 이름(=FBX 노드명)을 갖도록 원본 이름을 잠시 변경
        renamed[o] = o.name
        o.name = o.name + "__bfsrc"
    dups = _deep_copy(sel)
    fk_actions, baked_meshes = [], []
    try:
        for d, o in zip(dups, sel):
            d.name = renamed[o]
        # 본과 같은 이름의 오브젝트(예: 머리 메쉬 'Head')는 Unity 가 Jaw 등에 잘못 매핑 → "duplicate transform" 리그 오류
        bone_names = {b.name for d in dups if d.type == "ARMATURE" for b in d.data.bones}
        for d in dups:
            if d.type != "ARMATURE" and d.name in bone_names:
                d.name = d.name + "_Mesh"
        if use_clips:                               # 클립별 NLA 스트립 → FBX 테이크
            for d in dups:
                info = d.get("bforge_clips")
                if d.type != "ARMATURE" or not info:
                    continue
                ad = d.animation_data_create()
                ad.action = None
                for name, ci in info.items():
                    act = bpy.data.actions.get(ci["action"])
                    if act is None:
                        continue
                    tr = ad.nla_tracks.new()
                    tr.name = name
                    st = tr.strips.new(name, int(ci["frames"][0]), act)
                    st.name = name
                    if hasattr(st, "action_slot") and st.action_slot is None and len(getattr(act, "slots", [])):
                        st.action_slot = act.slots[0]
            kw["bake_anim_use_nla_strips"] = True
        elif humanoid and animation:
            for d in dups:
                if d.type == "ARMATURE":
                    act = _fk_humanoid(d)
                    if act is not None:
                        fk_actions.append(act)
        if apply_modifiers:
            baked_meshes = _bake_modifiers([d for d in dups if d.type == "MESH" and
                                            any(m.type != "ARMATURE" for m in d.modifiers)],
                                           [d for d in dups if d.type == "ARMATURE"])
        tops = [d for d in dups if d.parent not in dups]
        import math
        for t in tops:
            t.rotation_mode = "XYZ"
            t.rotation_euler.x -= math.radians(90)
        select_only(dups)
        with bpy.context.temp_override(**override(dups[0], dups)):
            kw_apply = {"isolate_users": True} if "isolate_users" in \
                bpy.ops.object.transform_apply.get_rna_type().properties else {}
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False, **kw_apply)
        for t in tops:
            t.rotation_euler.x += math.radians(90)
        bpy.context.view_layer.update()
        select_only(dups)
        with bpy.context.temp_override(**override(objects=dups)):
            bpy.ops.export_scene.fbx(bake_space_transform=False, **kw)
    finally:
        bpy.data.batch_remove([d for d in dups if d.name in bpy.data.objects])
        for act in fk_actions:
            bpy.data.actions.remove(act)
        for me in baked_meshes:
            if me.name in bpy.data.meshes and me.users == 0:
                bpy.data.meshes.remove(me)
        for o, n in renamed.items():
            o.name = n
    return path


def bake_variant(src, frame: int, name: str | None = None, armature=None, materials=None):
    """src 의 특정 프레임 상태(찢어짐·디졸브 등 모디파이어/GN 결과)를 스킨드 정적 메쉬로 굽기 — Unity 에서
    그 시각에 메쉬를 교체하는 용도 (BforgeTearSwap). 아마추어 REST 포즈로 평가해야 함: 포즈 상태로 구우면
    Shrinkwrap 대상 몸의 그 프레임 자세가 메쉬에 남고 Unity 스키닝이 한 번 더 적용돼 판처럼 펼쳐짐.
    정점 그룹(스킨 웨이트)은 유지, Armature 모디파이어·부모 재설정. 반환: 새 오브젝트(<src>_Torn)."""
    arm = armature or next((m.object for m in src.modifiers if m.type == "ARMATURE" and m.object), None)
    sc = bpy.context.scene
    keep = sc.frame_current
    prev = arm.data.pose_position if arm else None
    if arm:
        arm.data.pose_position = "REST"
    sc.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    if arm:
        arm.data.pose_position = prev
    sc.frame_set(keep)
    o = bpy.data.objects.new(name or src.name + "_Torn", me)
    for c in src.users_collection:
        c.objects.link(o)
    o.parent, o.parent_type, o.parent_bone = src.parent, src.parent_type, src.parent_bone
    o.matrix_parent_inverse = src.matrix_parent_inverse.copy()
    o.matrix_basis = src.matrix_basis.copy()
    if arm:
        o.modifiers.new("Armature", "ARMATURE").object = arm
    if materials is not None:
        me.materials.clear()
        for m in materials:
            me.materials.append(m)
    return o


def _ensure_uv(o, margin=0.02):
    if o.data.uv_layers:
        return
    select_only([o])
    with bpy.context.temp_override(**override(o, [o])):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=margin)
        bpy.ops.object.mode_set(mode="OBJECT")


_SOCKETS = {"albedo": "Base Color", "metallic": "Metallic", "roughness": "Roughness", "emission": "Emission Color",
            "emstr": "Emission Strength"}
EMISSION_NORM = 10.0   # 발광 세기 정규화: 텍스처 = 색 × (세기 / 10), Unity 재질 _EmissionColor = 흰색 × 10


def _bake_pass(o, img, kind: str, margin: int):
    """kind: albedo|metallic|roughness|emission (Principled 입력을 Emission 으로 잠시 연결해 EMIT 베이크) | normal."""
    restore = []
    for slot in o.material_slots:
        m = slot.material
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.nodes.active = tex
        rec = {"nt": nt, "tmp": [tex], "links": []}
        if kind != "normal":
            out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.is_active_output), None)
            bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
            em = nt.nodes.new("ShaderNodeEmission")
            rec["tmp"].append(em)
            src = bsdf.inputs.get(_SOCKETS[kind]) if bsdf else None
            if src is None:   # Principled 이 없는 재질: 대표값
                from .unity_kit import material_info
                mi = material_info(m)
                v = {"albedo": mi["base_color"][:3], "metallic": [mi["metallic"]] * 3,
                     "roughness": [mi["roughness"]] * 3, "emission": mi["emission"],
                     "emstr": [min(1.0, mi["emission_strength"] / EMISSION_NORM)] * 3}[kind]
                em.inputs["Color"].default_value = (*v, 1)
            elif src.is_linked:
                nt.links.new(src.links[0].from_socket, em.inputs["Color"])
            else:
                dv = src.default_value
                if kind == "emstr":
                    dv = dv / EMISSION_NORM
                em.inputs["Color"].default_value = tuple(dv) if hasattr(dv, "__len__") else (dv, dv, dv, 1)
            em.inputs["Strength"].default_value = 1.0 / EMISSION_NORM if (kind == "emstr" and src is not None and src.is_linked) else 1.0
            if out is not None:
                old = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
                rec["links"].append((out, old))
                nt.links.new(em.outputs[0], out.inputs["Surface"])
        restore.append(rec)
    select_only([o])
    with bpy.context.temp_override(**override(o, [o])):
        bpy.ops.object.bake(type="NORMAL" if kind == "normal" else "EMIT", margin=margin, use_clear=True,
                            normal_space="TANGENT")
    for rec in restore:
        nt = rec["nt"]
        for out, old in rec["links"]:
            if old is not None:
                nt.links.new(old, out.inputs["Surface"])
        for n in rec["tmp"]:
            nt.nodes.remove(n)


def bake_textures(objs, out_dir: str, size: int = 1024, margin: int = 8, assign: bool = True) -> dict:
    """절차적 재질 → 게임 텍스처 (오브젝트별 아틀라스 1장): <obj>_albedo.png(sRGB), _normal.png(탄젠트),
    _ms.png(R=metallic, A=smoothness — Unity MetallicGlossMap), 발광이 있으면 _emission.png.
    UV 가 없으면 Smart UV Project. assign=True 면 오브젝트 재질을 굽힌 재질 '<obj>_Baked' 하나로 교체
    (material['bforge_tex'] → unity_kit 매니페스트 → BforgeKit 이 Unity 재질에 연결). 반환 {obj: {pass: 파일명}}.
    out_dir 은 FBX 와 같은 폴더로 (매니페스트의 파일명이 FBX 폴더 기준)."""
    import numpy as np
    sc = bpy.context.scene
    os.makedirs(out_dir, exist_ok=True)
    prev = {"engine": sc.render.engine, "samples": sc.cycles.samples}
    arms = {m.object for o in objs for m in o.modifiers if m.type == "ARMATURE" and m.object}
    poses = [(a, a.data.pose_position) for a in arms]
    for a, _ in poses:
        a.data.pose_position = "REST"
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 4
    result = {}

    def save(img, fname):
        img.filepath_raw = os.path.join(out_dir, fname)
        img.file_format = "PNG"
        img.save()
        return fname
    try:
        for o in objs:
            if o.type != "MESH" or not o.material_slots:
                continue
            _ensure_uv(o)
            has_em = False
            for slot in o.material_slots:
                m = slot.material
                b = next((n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None) \
                    if m and m.use_nodes else None
                es = b.inputs.get("Emission Strength") if b else None
                if es is not None and (es.is_linked or es.default_value > 0):
                    has_em = True
            imgs, files = {}, {}
            for kind in ("albedo", "normal", "metallic", "roughness") + (("emission", "emstr") if has_em else ()):
                img = bpy.data.images.new(f"{o.name}_{kind}", size, size, alpha=False, float_buffer=kind == "emission")
                img.colorspace_settings.name = "sRGB" if kind == "albedo" else "Non-Color"
                _bake_pass(o, img, kind, margin)
                imgs[kind] = img
            files["tex_albedo"] = save(imgs["albedo"], f"{o.name}_albedo.png")
            files["tex_normal"] = save(imgs["normal"], f"{o.name}_normal.png")
            px = lambda im: np.array(im.pixels[:], dtype=np.float32).reshape(size, size, 4)  # noqa: E731
            if has_em:   # 색(선형, float) × 세기/10 → sRGB 8비트
                col, st = px(imgs.pop("emission")), px(imgs.pop("emstr"))
                lin = np.clip(col[..., :3] * st[..., :1], 0, 1)
                srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
                ei = bpy.data.images.new(f"{o.name}_emission", size, size, alpha=False)
                ei.pixels.foreach_set(np.concatenate([srgb, np.ones((size, size, 1))], -1).astype(np.float32).ravel())
                files["tex_emission"] = save(ei, f"{o.name}_emission.png")
                ei.colorspace_settings.name = "sRGB"
                imgs["emission"] = ei
            met, rough = px(imgs["metallic"]), px(imgs["roughness"])
            ms = bpy.data.images.new(f"{o.name}_ms", size, size, alpha=True)
            ms.colorspace_settings.name = "Non-Color"
            arr = np.zeros((size, size, 4), np.float32)
            arr[..., 0] = arr[..., 1] = arr[..., 2] = met[..., 0]
            arr[..., 3] = 1.0 - rough[..., 0]
            ms.pixels.foreach_set(arr.ravel())
            files["tex_metal_smooth"] = save(ms, f"{o.name}_ms.png")
            for im in (imgs.pop("metallic"), imgs.pop("roughness")):
                bpy.data.images.remove(im)
            imgs["ms"] = ms
            if assign:
                _assign_baked(o, imgs, files, has_em)
            result[o.name] = files
    finally:
        for a, pp in poses:
            a.data.pose_position = pp
        sc.render.engine, sc.cycles.samples = prev["engine"], prev["samples"]
    return result


def _assign_baked(o, imgs, files, has_em):
    m = bpy.data.materials.new(f"{o.name}_Baked")
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")

    def tex(img, loc):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        n.location = loc
        return n
    ta = tex(imgs["albedo"], (-600, 300))
    nt.links.new(ta.outputs["Color"], b.inputs["Base Color"])
    tm = tex(imgs["ms"], (-600, 0))
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tm.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[0], b.inputs["Metallic"])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(tm.outputs["Alpha"], inv.inputs[1])
    nt.links.new(inv.outputs[0], b.inputs["Roughness"])
    tn = tex(imgs["normal"], (-600, -300))
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if has_em:
        te = tex(imgs["emission"], (-600, -600))
        nt.links.new(te.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = EMISSION_NORM
    m["bforge_tex"] = dict(files)
    m["bforge_emission_strength"] = float(EMISSION_NORM if has_em else 0.0)
    o.data.materials.clear()
    o.data.materials.append(m)
    o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))


def install_editor_script(unity_project: str) -> str:
    """<project>/Assets/Editor/BforgeImportPostprocessor.cs 설치."""
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                       "unity", "BforgeImportPostprocessor.cs")
    dst_dir = os.path.join(unity_project, "Assets", "Editor")
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, "BforgeImportPostprocessor.cs")
    shutil.copyfile(src, dst)
    return dst
