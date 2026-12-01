"""조명/월드: 개별 라이트, 3점 조명, 스카이, HDRI, 볼류메트릭 포그, 무드 프리셋."""
from __future__ import annotations

import math

import bpy

from .compat import first_enum, set_input
from .core import Vec3, look_at, new_object, scene
from .mat import rgba


def kelvin(k: float) -> tuple[float, float, float]:
    """색온도(K) → linear RGB (Tanner Helland 근사 후 sRGB→linear)."""
    t = k / 100
    r = 255 if t <= 66 else 329.698727446 * (t - 60) ** -0.1332047592
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * (t - 60) ** -0.0755148492
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    def lin(c):
        c = max(0, min(255, c)) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b))


def add(kind: str, name: str, loc: Vec3, power: float, color=(1, 1, 1), target=None,
        size: float = 1.0, spot_deg: float = 45, blend=0.2, shadow_soft=None, coll=None):
    """kind: POINT|SUN|SPOT|AREA. power: W (SUN 은 strength). color: rgb/hex/K(int>1000)."""
    data = bpy.data.lights.new(name, kind)
    if isinstance(color, (int, float)) and color > 1000:
        color = kelvin(color)
    data.color = rgba(color)[:3]
    data.energy = power
    if kind == "AREA":
        data.size = size
    elif kind == "SPOT":
        data.spot_size, data.spot_blend = math.radians(spot_deg), blend
        data.shadow_soft_size = size if shadow_soft is None else shadow_soft
    elif kind == "SUN":
        data.angle = math.radians(shadow_soft if shadow_soft is not None else 0.5)
    else:
        data.shadow_soft_size = size if shadow_soft is None else shadow_soft
    obj = new_object(name, data, coll, loc)
    if target is not None:
        look_at(obj, target)
    return obj


def point(name="Point", loc=(0, 0, 3), power=500, **kw):
    return add("POINT", name, loc, power, **kw)


def spot(name="Spot", loc=(0, -3, 4), power=1000, target=(0, 0, 0), **kw):
    return add("SPOT", name, loc, power, target=target, **kw)


def area(name="Area", loc=(0, -3, 3), power=300, target=(0, 0, 0), **kw):
    return add("AREA", name, loc, power, target=target, **kw)


def sun(name="Sun", elevation=45.0, azimuth=135.0, strength=3.0, color=5500, **kw):
    obj = add("SUN", name, (0, 0, 10), strength, color, **kw)
    obj.rotation_euler = (math.radians(90 - elevation), 0, math.radians(azimuth))
    return obj


def three_point(target=(0, 0, 1), distance=4.0, key_power=600, ratio=3.0, warm=4500, cool=7500,
                coll=None):
    """Key(45°, 따뜻) / Fill(반대편, key/ratio, 차가움) / Rim(후면 역광)."""
    t = target.location if isinstance(target, bpy.types.Object) else target
    d = distance
    key = area("Key", (t[0] + d * .7, t[1] - d * .7, t[2] + d * .6), key_power, t, size=1.5,
               color=warm, coll=coll)
    fill = area("Fill", (t[0] - d * .8, t[1] - d * .5, t[2] + d * .2), key_power / ratio, t, size=2.5,
                color=cool, coll=coll)
    rim = area("Rim", (t[0], t[1] + d, t[2] + d * .5), key_power * .8, t, size=1.0, coll=coll)
    return key, fill, rim


# ---------------------------------------------------------------- world
def _world_tree():
    sc = scene()
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    if hasattr(w, "use_nodes") and not w.use_nodes:
        w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)
    return nt, out


def world_color(color=(0.05, 0.05, 0.06), strength=1.0):
    nt, out = _world_tree()
    bg = nt.nodes.new("ShaderNodeBackground")
    set_input(bg, "Color", rgba(color))
    set_input(bg, "Strength", strength)
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return bg


def sky(sun_elevation=30.0, sun_rotation=135.0, strength=0.3, air=1.0, dust=1.0, with_sun_lamp=True):
    """물리 기반 하늘 (Nishita/Multiple Scattering). 태양 램프 동기화."""
    nt, out = _world_tree()
    tex = nt.nodes.new("ShaderNodeTexSky")
    tex.sky_type = first_enum(tex, "sky_type", "MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE")
    for prop, val in (("sun_elevation", math.radians(sun_elevation)),
                      ("sun_rotation", math.radians(sun_rotation)),
                      ("air_density", air), ("dust_density", dust)):
        if hasattr(tex, prop):
            setattr(tex, prop, val)
    bg = nt.nodes.new("ShaderNodeBackground")
    set_input(bg, "Strength", strength)
    nt.links.new(tex.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    if with_sun_lamp:
        warm = 3000 + 3000 * min(1, sun_elevation / 45)
        # 물리 스카이는 매우 밝음 → 스카이 0.3 + 태양 램프 ≤2.5 가 AgX 기준 적정 노출
        sun("Sun", sun_elevation, sun_rotation + 180, 2.5 * min(1, sun_elevation / 20 + .1), warm)
    return tex


def hdri(path: str, strength=1.0, rotation=0.0):
    nt, out = _world_tree()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rotation))
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(path, check_existing=True)
    bg = nt.nodes.new("ShaderNodeBackground")
    set_input(bg, "Strength", strength)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], env.inputs["Vector"])
    nt.links.new(env.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return env


def world_fog(density=0.02, color=(0.8, 0.85, 0.9), anisotropy=0.3):
    """월드 전체 볼류메트릭 (빛줄기/god rays). 월드 표면 노드는 유지."""
    w = scene().world
    nt = w.node_tree
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    set_input(vol, "Color", rgba(color))
    set_input(vol, "Density", density)
    set_input(vol, "Anisotropy", anisotropy)
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return vol


def mood(preset: str, target=(0, 0, 1)):
    """무드 프리셋: studio | golden_hour | night | horror | neon | overcast."""
    p = preset.lower()
    if p == "studio":
        world_color((0.02, 0.02, 0.022), 1.0)
        return three_point(target)
    if p == "golden_hour":
        return sky(sun_elevation=6, strength=0.8)
    if p == "overcast":
        world_color((0.55, 0.6, 0.65), 1.2)
        return sun("Sun", 60, 30, 0.6, 6500, shadow_soft=15)
    if p == "night":
        world_color((0.004, 0.006, 0.015), 1.0)
        return sun("Moon", 35, 220, 0.25, 9000, shadow_soft=1.0)
    if p == "horror":
        world_color((0.002, 0.002, 0.003), 1.0)
        world_fog(0.04, (0.6, 0.65, 0.7))
        t = target
        return spot("HorrorKey", (t[0] + 1, t[1] - 1, t[2] + 4), 1500, t, color=7000, spot_deg=30, size=0.1)
    if p == "neon":
        world_color((0.005, 0.003, 0.012), 1.0)
        t = target
        return (area("NeonPink", (t[0] - 3, t[1] - 1, t[2] + 1), 400, t, color="#ff2fa0", size=0.3),
                area("NeonCyan", (t[0] + 3, t[1] - 1, t[2] + 1), 400, t, color="#20e0ff", size=0.3))
    raise ValueError(f"unknown mood '{preset}'")
