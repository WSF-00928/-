"""씬 전역 바람: 풍속(m/s)·풍향(기상 관례: 불어오는 방향)·돌풍·난류를 한 번 정의하면
force field(천·파티클·연기), 바다 스펙트럼, 비 기울기, 식생 흔들림, 화염 기울기에 일관 적용.

물리 근거
- 동압 q = ½ρU² (ρ=1.225 kg/m³). Blender WIND strength 는 SI 가 아니므로 strength = k·q (k=0.1, 실측 보정)
- 돌풍: 강도 ±gust·U, 지속시간(gust_period s) 스케일 노이즈 / 풍향 변동 ±turbulence·20°
- 바다: Ocean 모디파이어 JONSWAP 스펙트럼 + wind_velocity=U + 풍향 정렬, 백파 피복률 W=3.84e-6·U^3.41 (Monahan 1980)
- 비: 빗방울 종단속도 ~9 m/s 낙하 + 수평 풍속 이류 → 기울기 atan(U/9)
- 식생: 외팔보 처짐 형상 (z/h)²(6−4z/h+(z/h)²)/3, 처짐 ∝ q/stiffness, 고유진동수 f_n 으로 진동
"""
from __future__ import annotations

import math

import bpy
from mathutils import Vector

from .core import scene

RHO_AIR = 1.225
K_STRENGTH = 0.1

# Beaufort 등급 → 대표 풍속 (m/s)
BEAUFORT = [0.2, 1.0, 2.5, 4.4, 6.7, 9.3, 12.3, 15.5, 18.9, 22.6, 26.4, 30.5, 34.0]


def beaufort(n: int) -> float:
    return BEAUFORT[max(0, min(12, n))]


def direction_vector(from_deg: float) -> Vector:
    """기상 관례: from_deg 는 바람이 '불어오는' 방위 (0=북(+Y)에서, 90=동(+X)에서). 반환은 '불어가는' 방향."""
    a = math.radians(from_deg)
    return Vector((-math.sin(a), -math.cos(a), 0.0))


def setup(speed=6.0, from_deg=270.0, gust=0.3, gust_period=4.0, turbulence=0.25, height=10.0,
          name="Wind"):
    """전역 바람 생성. 반환: wind empty 오브젝트. scene['bforge_wind'] 에 파라미터 저장."""
    from .anim import noise
    from .compat import override
    sc = scene()
    d = direction_vector(from_deg)
    q = 0.5 * RHO_AIR * speed * speed
    strength = K_STRENGTH * q
    with bpy.context.temp_override(**override()):
        bpy.ops.object.effector_add(type="WIND", location=(0, 0, height))
    w = bpy.context.view_layer.objects.active
    w.name = name
    # WIND 필드는 로컬 +Z 방향으로 분다 → 진행 방향 d 로 정렬
    w.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    w.field.strength = strength
    w.field.flow = 1.0                 # 연기/유체가 바람 속도로 흐르도록
    w.field.noise = turbulence * 2.0
    fps = sc.render.fps
    if gust:
        noise(w, "field.strength", strength=strength * gust * 2, scale=gust_period * fps)
    if turbulence:
        noise(w, "rotation_euler", strength=math.radians(20 * turbulence), scale=gust_period * fps * 1.5, index=2)
        with bpy.context.temp_override(**override()):
            bpy.ops.object.effector_add(type="TURBULENCE", location=(0, 0, height * 0.5))
        tb = bpy.context.view_layer.objects.active
        tb.name = f"{name}_Turbulence"
        tb.field.strength = strength * turbulence
        tb.field.size = max(0.5, speed * 0.3)
        tb.field.flow = 0.5
    sc["bforge_wind"] = {"speed": speed, "from_deg": from_deg, "dir": tuple(d), "gust": gust,
                         "gust_period": gust_period, "turbulence": turbulence, "strength": strength}
    return w


def get() -> dict | None:
    w = scene().get("bforge_wind")
    return dict(w) if w else None


# ---------------------------------------------------------------- 적용기
def apply_ocean(ocean_obj, fetch_km: float | None = None):
    """Ocean 모디파이어를 바람에 맞춤 (JONSWAP, 풍속, 풍향, 파고/쵸피니스/거품)."""
    w = get()
    if not w:
        raise RuntimeError("wind.setup() 먼저")
    U = w["speed"]
    d = Vector(w["dir"])
    m = next(m for m in ocean_obj.modifiers if m.type == "OCEAN")
    m.spectrum = "JONSWAP"
    m.wind_velocity = max(0.5, U)
    m.wave_direction = math.atan2(d.y, d.x)
    m.wave_alignment = 0.6
    if hasattr(m, "fetch_jonswap"):
        m.fetch_jonswap = fetch_km if fetch_km is not None else min(300.0, 20 * U)
    m.choppiness = min(2.0, 0.6 + U / 12)
    m.wave_scale = 1.0
    m.damping = 0.5
    # 백파: 파고 분포 상위 W(Monahan 1980) 구간에 거품 (water.calibrate_whitecaps)
    from .water import calibrate_whitecaps
    calibrate_whitecaps(ocean_obj, U)
    return m


def apply_particles(psys, fall_speed: float | None = None):
    """빗방울/눈/먼지 파티클에 수평 풍속 이류 추가 (기존 낙하 속도 유지)."""
    w = get()
    if not w:
        return psys
    s = psys.settings
    d = Vector(w["dir"]) * w["speed"]
    v = Vector(s.object_align_factor)
    if fall_speed is not None:
        v.z = -fall_speed
    s.object_align_factor = (v.x + d.x, v.y + d.y, v.z)
    s.effector_weights.wind = 0.2       # 돌풍 변동만 추가 반영
    return psys


def sway(obj, stiffness=1.0, natural_hz=0.8, damping=0.15, height: float | None = None, seed=0,
         anchor: str = "bottom"):
    """식생/깃대/전선 흔들림 (GN). stiffness 클수록 덜 휨 (풀 0.2, 관목 1, 나무 3~6, 기둥 20).

    처짐 δ(z) = (q/stiffness)·0.01 · shape(z/h) · (1 + gust·noise(t)) + 고유진동 성분
    """
    from .garment import _seconds
    from .geo import GN
    from .nodes import NodeExpr
    w = get()
    if not w:
        raise RuntimeError("wind.setup() 먼저")
    bpy.context.view_layer.update()
    zs = [v.co.z for v in obj.data.vertices] if obj.type == "MESH" else [0, 1]
    h = height or max(1e-3, max(zs) - min(zs))
    z0 = min(zs) if anchor == "bottom" else max(zs)   # anchor='top': 머리카락·리본·현수막처럼 위가 고정
    q = 0.5 * RHO_AIR * w["speed"] ** 2
    base = q / max(stiffness, 1e-3) * 0.01
    d_local = obj.matrix_world.to_3x3().inverted() @ Vector(w["dir"])
    d_local.z = 0
    if d_local.length:
        d_local.normalize()
    g = GN(f"WindSway_{obj.name}")
    X = NodeExpr(g.tree)
    pos = X.out(X.new("GeometryNodeInputPosition"), "Position")
    t = _seconds(X)
    u = (((pos.z - z0) if anchor == "bottom" else (pos.z - z0) * -1.0) / h).clamp(0.0, 1.5)
    shape = u * u * (6.0 - u * 4.0 + u * u) / 3.0
    n1, _ = X.noise(X.vec(t * (1.0 / max(w["gust_period"], 0.1)), seed * 3.1, 0.0), scale=1.0, detail=2.0)
    gust = 1.0 + (n1 - 0.5) * (2.0 * w["gust"] * 2)
    osc = (t * (2 * math.pi * natural_hz) + seed).sin() * (damping * 2.0)
    amp = shape * (base * h) * (gust + osc)
    # 수직 방향 단축 (길이 보존 근사): z' = z − ½·δ²/h
    perp_n, _ = X.noise(X.vec(t * 0.7, seed + 5.0, 1.0), scale=1.0)
    side = (perp_n - 0.5) * (w["turbulence"] * 0.6)
    lat = Vector((-d_local.y, d_local.x, 0))
    off = amp * tuple(d_local) + (amp * side) * tuple(lat) + X.vec(0.0, 0.0, 1.0) * (amp * amp * (-0.5 / h))
    sp = X.new("GeometryNodeSetPosition")
    g.tree.links.new(g.input.outputs["Geometry"], sp.inputs["Geometry"])
    X.link(off, sp, "Offset")
    g.tree.links.new(sp.outputs["Geometry"], g.output.inputs["Geometry"])
    return g.attach(obj)


def flag(name="Flag", pole_loc=(0, 0, 0), pole_h=4.0, size=(1.5, 1.0), res=30, material=None):
    """깃대 + 천 깃발 (바람 방향/세기 시각화). 반환 (pole, flag)."""
    from . import geo, mat, phys
    pole = geo.cylinder(f"{name}_Pole", 0.03, pole_h, 12, loc=(pole_loc[0], pole_loc[1], pole_loc[2] + pole_h / 2))
    mat.assign(pole, mat.metal(f"{name}_PoleMat", "aluminum"))
    fl = geo.plane(name, size, subdiv=res, loc=(pole_loc[0] + size[0] / 2 + 0.03, pole_loc[1],
                                                 pole_loc[2] + pole_h - size[1] / 2), rot=(90, 0, 0))
    geo.vertex_group(fl, "pin", lambda co: 1.0 if co.x < -size[0] / 2 + size[0] / res * 1.01 else 0.0)
    mat.assign(fl, material or mat.fabric(f"{name}_Mat", "#c01025", weave_scale=400))
    # 정점 질량 보정: 면 깃발(150 g/m²)이 12 m/s 에서 거의 수평으로 나부끼도록 실측 보정
    phys.cloth(fl, "cotton", pin_group="pin", quality=6, mass=0.012, bending=0.05)
    phys.collision(pole)
    return pole, fl
