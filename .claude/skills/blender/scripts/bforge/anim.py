"""애니메이션: 키프레임, 보간, F-Curve 모디파이어(루프/노이즈), 경로, 드라이버, 프리셋 모션."""
from __future__ import annotations

import math
from typing import Any, Mapping

import bpy
from mathutils import Vector

from .compat import fcurves_of
from .core import Vec3, scene


def _resolve(obj, path: str):
    """'location' / 'data.energy' / 'pose.bones["Arm"].rotation_euler' → (owner, prop)."""
    if "." in path and not path.startswith("pose.bones") and not path.startswith('["'):
        head, prop = path.rsplit(".", 1)
        return obj.path_resolve(head), prop
    if path.startswith("pose.bones"):
        head, prop = path.rsplit(".", 1)
        return obj.path_resolve(head), prop
    return obj, path


def key(obj, path: str, frames: Mapping[int, Any], interp: str = "BEZIER", easing: str = "AUTO",
        index: int = -1, degrees: bool | None = None):
    """frame→값 딕셔너리로 키프레임 일괄 설정.

    key(o, "location", {1:(0,0,0), 48:(0,0,3)})
    key(o, "rotation_euler", {1:(0,0,0), 96:(0,0,360)})   # 회전은 도 단위 자동 변환
    key(light, "data.energy", {1:100, 12:800}, interp="CONSTANT")
    key(o, 'data.shape_keys.key_blocks["Smile"].value', {...})
    interp: CONSTANT|LINEAR|BEZIER|SINE|QUAD|CUBIC|QUART|QUINT|EXPO|CIRC|BACK|BOUNCE|ELASTIC
    easing: AUTO|EASE_IN|EASE_OUT|EASE_IN_OUT
    """
    owner, prop = _resolve(obj, path)
    is_rot = degrees if degrees is not None else ("rotation_euler" in prop)
    for f, v in frames.items():
        if is_rot:
            v = tuple(math.radians(a) for a in v) if isinstance(v, (tuple, list)) else math.radians(v)
        if index >= 0:
            getattr(owner, prop)[index] = v
        else:
            setattr(owner, prop, v)
        owner.keyframe_insert(prop, frame=f, index=index)
    id_data = owner.id_data
    set_interp(id_data, interp, easing, path_filter=owner.path_from_id(prop))
    return id_data


def set_interp(id_data, interp="BEZIER", easing="AUTO", path_filter: str | None = None) -> None:
    """path_filter: id_data 기준 전체 data_path (예: 'location', 'pose.bones["hips"].location')."""
    for fc in fcurves_of(id_data):
        if path_filter and fc.data_path != path_filter:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = interp
            kp.easing = easing
        fc.update()


def loop(id_data, path_filter: str | None = None, offset: bool = False) -> None:
    """F-Curve Cycles 모디파이어 → 무한 루프 (걷기/회전/깜빡임). offset=True 면 누적 반복."""
    for fc in fcurves_of(id_data):
        if path_filter and fc.data_path != path_filter:
            continue
        if any(m.type == "CYCLES" for m in fc.modifiers):
            continue
        m = fc.modifiers.new("CYCLES")
        if offset:
            m.mode_before = m.mode_after = "REPEAT_OFFSET"


def noise(id_data, path: str, strength=0.1, scale=10.0, index: int = -1, phase=0.0):
    """Noise 모디파이어 (카메라 흔들림, 조명 깜빡임, 둥실거림). 키가 없으면 현재값으로 키 생성."""
    owner, prop = _resolve(id_data, path)
    owner.keyframe_insert(prop, frame=scene().frame_start, index=index)
    full = owner.path_from_id(prop)
    for fc in fcurves_of(owner.id_data):
        if fc.data_path == full and (index < 0 or fc.array_index == index):
            m = fc.modifiers.new("NOISE")
            m.strength, m.scale, m.phase = strength, scale, phase + fc.array_index * 13.7


def turntable(obj, start=1, end=None, turns=1.0, axis="Z"):
    end = end or scene().frame_end
    i = "XYZ".index(axis)
    r0 = list(obj.rotation_euler)
    r1 = list(r0)
    r1[i] += math.tau * turns
    obj.rotation_euler = r0
    obj.keyframe_insert("rotation_euler", frame=start, index=i)
    obj.rotation_euler = r1
    obj.keyframe_insert("rotation_euler", frame=end + 1, index=i)
    set_interp(obj, "LINEAR", path_filter="rotation_euler")
    loop(obj, "rotation_euler", offset=True)


def bounce(obj, height=2.0, period=24, start=1, cycles: int | None = None, squash=0.25,
           ground_z: float | None = None):
    """스쿼시&스트레치 바운스 (애니메이션 12원칙). cycles=None 이면 무한 루프."""
    z0 = obj.location.z if ground_z is None else ground_z
    half = period // 2
    # 부피 보존: x*y*z == 1  (원점이 바닥에 있으면 지면 관통 없음)
    s, k = 1.0 + squash, 1.0 + squash * 0.5
    sq = (s, s, 1 / (s * s))
    st = (k ** -0.5, k ** -0.5, k)
    n = cycles or 1
    for c in range(n):
        f = start + c * period
        key(obj, "location", {f: (obj.location.x, obj.location.y, z0)}, "QUAD", "EASE_IN")
        key(obj, "scale", {f: sq, f + 2: (1, 1, 1), f + 4: st, f + half: (1, 1, 1),
                           f + period - 3: st}, "BEZIER")
        key(obj, "location", {f + half: (obj.location.x, obj.location.y, z0 + height)}, "QUAD", "EASE_OUT")
    key(obj, "location", {start + n * period: (obj.location.x, obj.location.y, z0)}, "QUAD", "EASE_IN")
    key(obj, "scale", {start + n * period: sq}, "BEZIER")
    # 상승은 EASE_OUT, 하강은 EASE_IN 으로 보정
    for fc in fcurves_of(obj):
        if fc.data_path == "location" and fc.array_index == 2:
            for kp in fc.keyframe_points:
                kp.interpolation = "QUAD"
                kp.easing = "EASE_OUT" if abs(kp.co.y - z0) < 1e-4 else "EASE_IN"
    if cycles is None:
        loop(obj)


def follow_path(obj, path_curve, start=1, end=None, follow=True, axis="FORWARD_Y", up="UP_Z"):
    """경로 따라 이동 (Follow Path 제약 + offset_factor 키)."""
    end = end or scene().frame_end
    obj.location = (0, 0, 0)
    c = obj.constraints.new("FOLLOW_PATH")
    c.target, c.use_curve_follow, c.use_fixed_location = path_curve, follow, True
    c.forward_axis, c.up_axis = axis, up
    c.offset_factor = 0.0
    c.keyframe_insert("offset_factor", frame=start)
    c.offset_factor = 1.0
    c.keyframe_insert("offset_factor", frame=end)
    set_interp(obj, "LINEAR", path_filter=c.path_from_id("offset_factor"))
    return c


def track_to(obj, target, up="UP_Y"):
    c = obj.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = target, "TRACK_NEGATIVE_Z", up
    return c


def orbit(obj, center: Vec3 = (0, 0, 0), radius=6.0, height=2.0, start=1, end=None, turns=1.0,
          target=None):
    """오브젝트(주로 카메라)를 center 주위로 공전. target 지정 시 Track To."""
    from .geo import empty
    end = end or scene().frame_end
    pivot = empty(f"{obj.name}_Orbit", loc=center)
    obj.parent = pivot
    obj.location = (radius, 0, height)
    turntable(pivot, start, end, turns)
    if target is not None:
        track_to(obj, target)
    return pivot


def driver(obj, path: str, expr: str, variables: Mapping[str, tuple] | None = None, index: int = -1):
    """드라이버. variables={'t':('SINGLE_PROP', target_obj, 'location.z')}.
    scene 프레임은 expr 에서 'frame' 으로 바로 사용 가능.
    driver(o, "rotation_euler", "frame*0.05", index=2)
    """
    owner, prop = _resolve(obj, path)
    fc = owner.driver_add(prop, index) if index >= 0 else owner.driver_add(prop)
    fcs = fc if isinstance(fc, list) else [fc]
    for f in fcs:
        d = f.driver
        d.type, d.expression = "SCRIPTED", expr
        for name, (vtype, target, data_path) in (variables or {}).items():
            v = d.variables.new()
            v.name, v.type = name, vtype
            v.targets[0].id = target
            v.targets[0].data_path = data_path
    return fcs


def shape_key_anim(obj, name: str, frames: Mapping[int, float], interp="BEZIER"):
    return key(obj, f'data.shape_keys.key_blocks["{name}"].value', frames, interp)


def visibility(obj, frames: Mapping[int, bool]):
    """등장/퇴장 (hide_render + hide_viewport 동시)."""
    for f, vis in frames.items():
        obj.hide_render = obj.hide_viewport = not vis
        obj.keyframe_insert("hide_render", frame=f)
        obj.keyframe_insert("hide_viewport", frame=f)


def flicker(light_obj, base=None, amount=0.5, speed=4.0):
    """광원 깜빡임 (횃불/형광등/공포 연출)."""
    base = base if base is not None else light_obj.data.energy
    light_obj.data.energy = base
    noise(light_obj.data, "energy", strength=base * amount, scale=speed)


def camera_shake(cam, strength=0.03, speed=6.0):
    noise(cam, "location", strength, speed)
    noise(cam, "rotation_euler", strength * 0.5, speed)


def nla_push(obj, track_name: str | None = None):
    """현재 액션을 NLA 스트립으로 푸시 (여러 동작 레이어링/블렌딩)."""
    ad = obj.animation_data
    if not ad or not ad.action:
        return None
    tr = ad.nla_tracks.new()
    tr.name = track_name or ad.action.name
    strip = tr.strips.new(ad.action.name, int(ad.action.frame_range[0]), ad.action)
    ad.action = None
    return strip
