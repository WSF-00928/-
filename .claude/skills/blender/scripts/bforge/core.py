"""씬/컬렉션/오브젝트 공통 유틸."""
from __future__ import annotations

import math
from typing import Iterable

import bpy
from mathutils import Vector

Vec3 = tuple[float, float, float]


def scene() -> bpy.types.Scene:
    return bpy.context.scene


def reset(fps: int = 24, frames: tuple[int, int] = (1, 120)) -> bpy.types.Scene:
    """모든 오브젝트/데이터 제거 후 빈 씬으로 초기화 (factory 독립)."""
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                 bpy.data.cameras, bpy.data.curves, bpy.data.armatures, bpy.data.actions,
                 bpy.data.particles, bpy.data.textures, bpy.data.images, bpy.data.node_groups,
                 bpy.data.worlds, bpy.data.volumes):
        if len(coll):
            bpy.data.batch_remove(list(coll))
    sc = scene()
    for child in list(sc.collection.children):
        bpy.data.collections.remove(child)
    if sc.rigidbody_world:
        bpy.ops.rigidbody.world_remove()
    world = bpy.data.worlds.new("World")
    sc.world = world
    set_frames(*frames, fps=fps)
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    return sc


def set_frames(start: int, end: int, fps: int | None = None) -> None:
    sc = scene()
    sc.frame_start, sc.frame_end = start, end
    if fps:
        sc.render.fps = fps
    sc.frame_set(start)


def collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    parent = parent or scene().collection
    if coll.name not in parent.children:
        parent.children.link(coll)
    return coll


def link(obj: bpy.types.Object, coll: bpy.types.Collection | str | None = None) -> bpy.types.Object:
    """오브젝트를 컬렉션에 단독 링크 (기존 링크 해제)."""
    if isinstance(coll, str):
        coll = collection(coll)
    coll = coll or scene().collection
    for c in list(obj.users_collection):
        if c != coll:
            c.objects.unlink(obj)
    if obj.name not in coll.objects:
        coll.objects.link(obj)
    return obj


def new_object(name: str, data=None, coll=None, loc: Vec3 = (0, 0, 0),
               rot: Vec3 = (0, 0, 0), scale: Vec3 | float = 1) -> bpy.types.Object:
    """rot 은 도(degree) 단위."""
    obj = bpy.data.objects.new(name, data)
    link(obj, coll)
    transform(obj, loc, rot, scale)
    return obj


def transform(obj, loc: Vec3 | None = None, rot: Vec3 | None = None,
              scale: Vec3 | float | None = None) -> bpy.types.Object:
    if loc is not None:
        obj.location = loc
    if rot is not None:
        obj.rotation_euler = tuple(math.radians(a) for a in rot)
    if scale is not None:
        obj.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    return obj


def get(name: str) -> bpy.types.Object:
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise KeyError(f"object '{name}' not found")
    return obj


def parent(child, parent_obj, keep_transform: bool = True) -> None:
    bpy.context.view_layer.update()  # 직전 회전/위치 변경을 matrix_world 에 반영
    mw = child.matrix_world.copy()
    child.parent = parent_obj
    if keep_transform:
        child.matrix_parent_inverse = parent_obj.matrix_world.inverted()
        child.matrix_world = mw


def look_at(obj, target: Vec3 | bpy.types.Object) -> None:
    """오브젝트(-Z 축, 카메라/라이트 기준)가 target 을 바라보도록 회전."""
    bpy.context.view_layer.update()  # 새로 만든 오브젝트의 matrix_world 갱신
    tgt = target.matrix_world.translation if isinstance(target, bpy.types.Object) else Vector(target)
    direction = tgt - obj.matrix_world.translation
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def apply_transform(obj, location=False, rotation=True, scale=True) -> None:
    from .compat import override
    with bpy.context.temp_override(**override(obj)):
        bpy.ops.object.transform_apply(location=location, rotation=rotation, scale=scale)


def shade_smooth(obj, angle: float | None = 30.0) -> None:
    """메쉬 스무스 셰이딩. angle 지정 시 해당 각도 이상 엣지는 샤프 유지."""
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if angle is not None:
        try:
            from .compat import override
            with bpy.context.temp_override(**override(obj)):
                bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))
        except (AttributeError, RuntimeError):
            if hasattr(mesh, "use_auto_smooth"):  # <4.1
                mesh.use_auto_smooth = True
                mesh.auto_smooth_angle = math.radians(angle)
    mesh.update()


def select_only(objs: Iterable[bpy.types.Object]) -> None:
    objs = list(objs)
    bpy.context.view_layer.update()      # 방금 링크한 오브젝트의 베이스 동기화 (미동기 시 목록에 None 이 섞임)
    for o in bpy.context.view_layer.objects:
        if o is not None:
            o.select_set(o in objs)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]


def bounds(obj) -> tuple[Vector, Vector]:
    """월드 좌표 AABB (min, max). 직전 변경이 반영되도록 view_layer 갱신 후 계산."""
    bpy.context.view_layer.update()
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def drop_to_floor(obj, floor_z: float = 0.0) -> None:
    bpy.context.view_layer.update()
    mn, _ = bounds(obj)
    obj.location.z += floor_z - mn.z


def hex_color(h: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    """'#RRGGBB' -> 선형(linear) RGBA. 셰이더 입력은 linear 이므로 sRGB 변환 필수."""
    h = h.lstrip("#")
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    return (r, g, b, alpha)
