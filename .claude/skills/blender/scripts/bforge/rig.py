"""리깅: 아마추어 생성, 휴머노이드 스켈레톤, 스키닝(자동/거리 기반), IK, 포즈 키, 걷기 사이클."""
from __future__ import annotations

import math
from typing import Mapping, Sequence

import bpy
from mathutils import Vector

from .compat import override
from .core import Vec3, new_object, scene, select_only

BoneSpec = tuple[str, Vec3, Vec3, str | None]  # (name, head, tail, parent)


def armature(name: str, bones: Sequence[BoneSpec], loc: Vec3 = (0, 0, 0), coll=None,
             display="OCTAHEDRAL", in_front=True):
    arm_data = bpy.data.armatures.new(name)
    arm_data.display_type = display
    obj = new_object(name, arm_data, coll, loc)
    obj.show_in_front = in_front
    select_only([obj])
    with bpy.context.temp_override(**override(obj)):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm_data.edit_bones
        for bname, head, tail, par in bones:
            b = eb.new(bname)
            b.head, b.tail = head, tail
            if par:
                b.parent = eb[par]
                b.use_connect = (Vector(eb[par].tail) - Vector(head)).length < 1e-4
        bpy.ops.object.mode_set(mode="OBJECT")
    for pb in obj.pose.bones:
        pb.rotation_mode = "XYZ"
    return obj


def biped(name="Rig", height=1.8, loc: Vec3 = (0, 0, 0)):
    """표준 휴머노이드 스켈레톤 (.L/.R 대칭, Z-up, -Y 정면, A-pose).

    포즈 규약: 팔·다리 본 X 회전 음수 = 앞으로 들기, shin X 양수 = 무릎 굽힘.
    """
    h = height / 1.8
    def v(x, y, z):
        return (x * h, y * h, z * h)
    bones: list[BoneSpec] = [
        ("root", v(0, 0, 0), v(0, 0.3, 0), None),
        ("hips", v(0, 0, 0.95), v(0, 0, 1.1), "root"),
        ("spine", v(0, 0, 1.1), v(0, 0, 1.3), "hips"),
        ("chest", v(0, 0, 1.3), v(0, 0, 1.45), "spine"),
        ("neck", v(0, 0, 1.45), v(0, 0, 1.58), "chest"),
        ("head", v(0, 0, 1.58), v(0, 0, 1.8), "neck"),
    ]
    for s, x in (("L", 1), ("R", -1)):
        bones += [
            (f"shoulder.{s}", v(0.03 * x, 0, 1.42), v(0.17 * x, 0, 1.42), "chest"),
            # A-pose(팔 내림): 다리와 같은 축 규약 → X 회전 음수 = 앞으로
            (f"upper_arm.{s}", v(0.17 * x, 0, 1.42), v(0.20 * x, 0.01, 1.14), f"shoulder.{s}"),
            (f"forearm.{s}", v(0.20 * x, 0.01, 1.14), v(0.22 * x, -0.01, 0.88), f"upper_arm.{s}"),
            (f"hand.{s}", v(0.22 * x, -0.01, 0.88), v(0.225 * x, -0.01, 0.78), f"forearm.{s}"),
            (f"thigh.{s}", v(0.1 * x, 0, 0.95), v(0.1 * x, -0.02, 0.5), "hips"),
            (f"shin.{s}", v(0.1 * x, -0.02, 0.5), v(0.1 * x, 0.02, 0.08), f"thigh.{s}"),
            (f"foot.{s}", v(0.1 * x, 0.02, 0.08), v(0.1 * x, -0.12, 0.02), f"shin.{s}"),
        ]
    return armature(name, bones, loc)


def skin(mesh_obj, arm_obj, method="auto"):
    """메쉬를 아마추어에 바인딩.
    method: auto(히트 웨이트, 실패 시 distance 로 폴백) | distance(최근접 본 거리 기반) | envelope
    """
    if method == "auto":
        try:
            select_only([arm_obj, mesh_obj])
            bpy.context.view_layer.objects.active = arm_obj
            with bpy.context.temp_override(**override(arm_obj, [mesh_obj, arm_obj])):
                bpy.ops.object.parent_set(type="ARMATURE_AUTO")
            if any(len(v.groups) for v in mesh_obj.data.vertices):
                return mesh_obj.modifiers[-1]
        except RuntimeError:
            pass
        method = "distance"
        for m in [m for m in mesh_obj.modifiers if m.type == "ARMATURE"]:
            mesh_obj.modifiers.remove(m)
    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mesh_obj.parent = arm_obj
    mesh_obj.matrix_parent_inverse = arm_obj.matrix_world.inverted()
    if method == "envelope":
        mod.use_vertex_groups, mod.use_bone_envelopes = False, True
        return mod
    _distance_weights(mesh_obj, arm_obj)
    return mod


def _distance_weights(mesh_obj, arm_obj, falloff=4.0, max_influence=3):
    """각 정점에서 본 선분까지 거리 역수 가중치 (상위 N개 정규화)."""
    mw, aw = mesh_obj.matrix_world, arm_obj.matrix_world
    segs = []
    for b in arm_obj.data.bones:
        if not b.use_deform or b.name == "root":
            continue
        segs.append((b.name, aw @ b.head_local, aw @ b.tail_local))
        if not mesh_obj.vertex_groups.get(b.name):
            mesh_obj.vertex_groups.new(name=b.name)
    for v in mesh_obj.data.vertices:
        p = mw @ v.co
        ds = []
        for name, a, b in segs:
            ab = b - a
            t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
            ds.append(((p - (a + ab * t)).length, name))
        ds.sort()
        top = ds[:max_influence]
        ws = [1.0 / max(d, 1e-4) ** falloff for d, _ in top]
        tot = sum(ws)
        for (d, name), w in zip(top, ws):
            if w / tot > 0.01:
                mesh_obj.vertex_groups[name].add([v.index], w / tot, "REPLACE")


def ik(arm_obj, bone: str, target, chain=2, pole=None, pole_angle=-90.0):
    """IK 제약. target/pole 은 오브젝트(Empty 권장)."""
    c = arm_obj.pose.bones[bone].constraints.new("IK")
    c.target, c.chain_count = target, chain
    if pole is not None:
        c.pole_target, c.pole_angle = pole, math.radians(pole_angle)
    return c


def pose(arm_obj, frame: int, rotations: Mapping[str, Vec3] | None = None,
         locations: Mapping[str, Vec3] | None = None, interp="BEZIER"):
    """한 프레임의 포즈 키. rotations={bone:(x,y,z) 도}."""
    for bname, rot in (rotations or {}).items():
        pb = arm_obj.pose.bones[bname]
        pb.rotation_euler = tuple(math.radians(a) for a in rot)
        pb.keyframe_insert("rotation_euler", frame=frame)
    for bname, loc in (locations or {}).items():
        pb = arm_obj.pose.bones[bname]
        pb.location = loc
        pb.keyframe_insert("location", frame=frame)
    from .anim import set_interp
    set_interp(arm_obj, interp)


def walk_cycle(arm_obj, period=24, start=1, stride_deg=28.0, knee_deg=45.0, arm_swing=20.0,
               bob=0.03, forward_speed: float | None = None):
    """biped() 리그 전용 걷기 사이클 (루프). forward_speed(m/cycle) 지정 시 전진 이동 추가."""
    from .anim import loop
    p, h = period, period // 2
    q = period // 4
    keys = {
        start:     dict(L=(stride_deg, 0), R=(-stride_deg, 10)),
        start + q: dict(L=(0, 5), R=(0, knee_deg)),
        start + h: dict(L=(-stride_deg, 10), R=(stride_deg, 0)),
        start + h + q: dict(L=(0, knee_deg), R=(0, 5)),
        start + p: dict(L=(stride_deg, 0), R=(-stride_deg, 10)),
    }
    for f, d in keys.items():
        rots = {}
        for s in ("L", "R"):
            th, kn = d[s]
            rots[f"thigh.{s}"] = (-th, 0, 0)
            rots[f"shin.{s}"] = (kn, 0, 0)
        # 팔은 반대 다리와 같은 위상 (상완 X 회전)
        swing = arm_swing * (1 if d["L"][0] > 0 else -1 if d["L"][0] < 0 else 0)
        rots["upper_arm.L"] = (swing, 0, 0)
        rots["upper_arm.R"] = (-swing, 0, 0)
        rots["forearm.L"] = rots["forearm.R"] = (-12, 0, 0)
        pose(arm_obj, f, rots)
        low = d["L"][0] != 0
        pose(arm_obj, f, locations={"hips": (0, 0, -bob if low else bob * 0.5)})
    loop(arm_obj)
    if forward_speed:
        from .anim import key
        key(arm_obj, "location", {start: (0, 0, 0), start + p: (0, -forward_speed, 0)}, "LINEAR")
        loop(arm_obj, "location", offset=True)
