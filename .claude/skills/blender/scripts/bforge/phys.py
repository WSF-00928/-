"""물리: 천(Cloth)·탄성체(Soft Body)·강체(Rigid Body)·충돌, 밀착 의상 피팅, 베이크.

탄성 소재 가이드 (cloth 프리셋):
  nylon_stretch : 스타킹/레깅스/수영복 — 매우 높은 인장 강도 + 음의 shrink 로 몸에 밀착
  spandex       : 스판 — 밀착 + 약간의 탄성 출렁임
  rubber        : 고무 시트/풍선막 — 높은 압축/인장, 높은 굽힘
  silk / cotton / denim / leather : 일반 의복
"""
from __future__ import annotations

import bpy

from .core import scene

CLOTH_PRESETS: dict[str, dict] = {
    #               질량   인장   압축   전단   굽힘   감쇠(인장)  shrink
    "silk":          dict(mass=0.15, tension=5, compression=5, shear=5, bending=0.05, tension_damping=0, shrink=0),
    "cotton":        dict(mass=0.3, tension=15, compression=15, shear=15, bending=0.5, tension_damping=5, shrink=0),
    "denim":         dict(mass=1.0, tension=40, compression=40, shear=40, bending=10, tension_damping=25, shrink=0),
    "leather":       dict(mass=0.4, tension=80, compression=80, shear=80, bending=150, tension_damping=25, shrink=0),
    "rubber":        dict(mass=3.0, tension=15, compression=15, shear=15, bending=25, tension_damping=25, shrink=0),
    "spandex":       dict(mass=0.2, tension=25, compression=8, shear=10, bending=0.1, tension_damping=10, shrink=0.08),
    "nylon_stretch": dict(mass=0.08, tension=35, compression=3, shear=8, bending=0.02, tension_damping=15, shrink=0.15),
}


def cloth(obj, preset="cotton", pin_group: str | None = None, quality=8, self_collision=False,
          pressure: float | None = None, frames: tuple[int, int] | None = None, **override):
    """천 시뮬레이션. pressure 지정 시 풍선/쿠션처럼 내부 압력 (닫힌 메쉬)."""
    m = obj.modifiers.new("Cloth", "CLOTH")
    s, c = m.settings, m.collision_settings
    p = {**CLOTH_PRESETS[preset], **override}
    s.quality = quality
    s.mass = p["mass"]
    s.tension_stiffness, s.compression_stiffness = p["tension"], p["compression"]
    s.shear_stiffness, s.bending_stiffness = p["shear"], p["bending"]
    s.tension_damping = p["tension_damping"]
    s.shrink_min = p["shrink"]  # >0 : 원단이 수축 → 몸에 조임
    if pin_group:
        s.vertex_group_mass = pin_group
    if pressure is not None:
        s.use_pressure, s.uniform_pressure_force = True, pressure
    c.use_self_collision = self_collision
    c.distance_min = 0.002 if preset in ("nylon_stretch", "spandex") else 0.005
    c.collision_quality = 4
    _cache_range(m.point_cache, frames)
    return m


def soft_body(obj, stiffness=0.5, damping=0.5, mass=1.0, goal: float | None = None,
              goal_group: str | None = None, frames=None):
    """젤리/살/탄성 오브젝트. goal=1 이면 원형 유지, 0 이면 완전 흐물.

    stiffness 0..1 → 엣지 스프링 강도 매핑. 원형 출렁임(jiggle)은 goal=0.6~0.9 권장.
    내부 압력(풍선)은 cloth(..., pressure=값) 사용.
    """
    m = obj.modifiers.new("Softbody", "SOFT_BODY")
    s = m.settings
    s.mass, s.friction = mass, damping * 10
    s.use_goal = goal is not None or goal_group is not None
    if s.use_goal:
        s.goal_default = goal if goal is not None else 0.7
        s.goal_spring, s.goal_friction = 0.3 + stiffness * 0.6, damping * 5
        if goal_group:
            s.vertex_group_goal = goal_group
    s.use_edges = True
    s.pull, s.push = 0.3 + stiffness * 0.69, 0.3 + stiffness * 0.69
    s.damping, s.bend = damping * 10, stiffness * 5
    s.use_stiff_quads = True
    s.shear = stiffness
    s.use_self_collision = False
    _cache_range(m.point_cache, frames)
    return m


def collision(obj, thickness=0.005, friction=5.0, damping=0.1):
    m = obj.modifiers.new("Collision", "COLLISION")
    cs = obj.collision
    cs.thickness_outer, cs.cloth_friction, cs.damping = thickness, friction, damping
    return m


def rigid_body(obj, kind="ACTIVE", mass=1.0, friction=0.5, bounce=0.3, shape="CONVEX_HULL",
               animated=False):
    """kind ACTIVE|PASSIVE, shape BOX|SPHERE|CAPSULE|CYLINDER|CONE|CONVEX_HULL|MESH."""
    sc = scene()
    if sc.rigidbody_world is None:
        from .compat import override
        with bpy.context.temp_override(**override()):
            bpy.ops.rigidbody.world_add()
    world = sc.rigidbody_world
    if world.collection is None:
        world.collection = bpy.data.collections.new("RigidBodyWorld")
    if obj.name not in world.collection.objects:
        world.collection.objects.link(obj)
    rb = obj.rigid_body
    rb.type, rb.mass, rb.friction, rb.restitution = kind, mass, friction, bounce
    rb.collision_shape, rb.kinematic = shape, animated
    world.point_cache.frame_start, world.point_cache.frame_end = sc.frame_start, sc.frame_end
    return rb


def launch(obj, velocity=(3.0, 0, 0), start: int | None = None, frames=4):
    """강체에 초기 속도 부여 (Blender 엔 초기속도 옵션이 없어 kinematic 구간으로 밀어준 뒤 해제)."""
    sc = scene()
    start = sc.frame_start if start is None else start
    rb = obj.rigid_body
    p0 = obj.location.copy()
    dt = frames / sc.render.fps
    p1 = (p0.x + velocity[0] * dt, p0.y + velocity[1] * dt, p0.z + velocity[2] * dt)
    for f, loc, kin in ((start, tuple(p0), True), (start + frames, p1, True)):
        obj.location = loc
        obj.keyframe_insert("location", frame=f)
        rb.kinematic = kin
        rb.keyframe_insert("kinematic", frame=f)
    rb.kinematic = False
    rb.keyframe_insert("kinematic", frame=start + frames + 1)
    from .anim import set_interp
    set_interp(obj, "LINEAR", path_filter="location")
    return rb


def fit_garment(garment, body, offset=0.002, smooth=5):
    """시뮬 없이 몸에 밀착 (스타킹/타이츠/전신수트/스킨수트).

    Shrinkwrap(최근접 표면 투영) → Corrective Smooth(뭉침 제거)
    → Shrinkwrap(ABOVE_SURFACE, 관통 방지 최종 보정).
    - Subdivision 은 fit_garment 호출 '전'에 추가할 것 (이후 추가 시 곡면 수축으로 피부 관통).
    - 바디가 아마추어로 변형되면 garment 에도 동일 아마추어를 먼저 걸 것.
    """
    sw = garment.modifiers.new("FitShrinkwrap", "SHRINKWRAP")
    sw.target, sw.offset = body, offset
    sw.wrap_method, sw.wrap_mode = "NEAREST_SURFACEPOINT", "OUTSIDE_SURFACE"
    cs = garment.modifiers.new("FitSmooth", "CORRECTIVE_SMOOTH")
    cs.iterations, cs.factor = smooth, 0.5
    cs.use_only_smooth = True
    guard = garment.modifiers.new("FitGuard", "SHRINKWRAP")
    guard.target, guard.offset = body, offset
    guard.wrap_method, guard.wrap_mode = "NEAREST_SURFACEPOINT", "ABOVE_SURFACE"
    return sw


def _cache_range(cache, frames):
    sc = scene()
    f0, f1 = frames or (sc.frame_start, sc.frame_end)
    cache.frame_start, cache.frame_end = f0, f1


def bake(start: int | None = None, end: int | None = None) -> None:
    """프레임을 순차 진행하며 Cloth/SoftBody/RigidBody 캐시 계산 (헤드리스 안전).

    ※ 렌더 직전 반드시 호출. 파일 저장 후에도 캐시 유지하려면 bake_to_disk 사용.
    """
    sc = scene()
    start = sc.frame_start if start is None else start
    end = sc.frame_end if end is None else end
    for f in range(start, end + 1):
        sc.frame_set(f)
    sc.frame_set(start)


def bake_to_disk() -> None:
    """모든 point cache 를 디스크 베이크 (.blend 저장 위치 기준 blendcache_*). 저장 후 호출."""
    from .compat import override
    with bpy.context.temp_override(**override()):
        bpy.ops.ptcache.bake_all(bake=True)
