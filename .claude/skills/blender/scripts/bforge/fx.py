"""이펙트: Mantaflow 불/연기, 파티클(불꽃·비·눈·먼지), 포스필드, 폭발, 바다,
번개, 디졸브/홀로그램 셰이더, 컴포지터 블룸·비네트."""
from __future__ import annotations

import math
import os
import random

import bpy
from mathutils import Vector

from .compat import compositor_tree, set_input, set_node_option
from .core import Vec3, bounds, new_object, scene
from .mat import Shader, rgba


# ================================================================ Mantaflow (fire/smoke)
def fire_smoke(emitter, kind="FIRE", resolution=64, domain_pad=(2.0, 2.0, 4.0), cache_dir: str | None = None,
               fuel=1.0, smoke_color=(0.3, 0.3, 0.3), flame_strength=2.0, noise_upres=0,
               vorticity=0.2, dissolve: int = 0, cache_type="REPLAY"):
    """emitter 메쉬에서 불/연기 발생. 도메인 자동 생성 및 볼륨 셰이더 연결.

    kind: FIRE | SMOKE | BOTH
    cache_type: REPLAY(프레임 진행 시 자동 계산 → 프리뷰용) | ALL(bake_fluid 로 디스크 베이크 → 최종)
    반환: domain 오브젝트
    """
    flow = emitter.modifiers.new("FluidFlow", "FLUID")
    flow.fluid_type = "FLOW"
    fs = flow.flow_settings
    fs.flow_type, fs.flow_behavior, fs.flow_source = kind, "INFLOW", "MESH"
    fs.fuel_amount = fuel
    fs.smoke_color = rgba(smoke_color)[:3]
    emitter.hide_render = True

    bpy.context.view_layer.update()
    mn, mx = bounds(emitter)
    c = (mn + mx) / 2
    ext = mx - mn
    size = Vector((max(ext.x, .5) * domain_pad[0], max(ext.y, .5) * domain_pad[1], max(ext.z, .5) * domain_pad[2]))
    # 방출원 ↔ 도메인 경계 최소 4칸: Mantaflow 경계벽(1칸)+장애물 레벨셋 확장 영역 안의 방출은 0 으로 지워짐.
    # 기존 고정 0.1m 바닥 여유는 해상도 32(칸 0.0625m)에서 1.6칸 → 연기 0, 48(0.042m)에선 2.4칸 → 정상 (실측 경계와 일치)
    for _ in range(3):
        voxel = max(size) / resolution
        margin = 4.0 * voxel
        grow = max(0.0, 2.5 * voxel - min(ext.x, ext.y, ext.z))   # FlowThicken 으로 늘어날 두께
        size.x = max(size.x, ext.x + grow + 2 * margin)
        size.y = max(size.y, ext.y + grow + 2 * margin)
        size.z = max(size.z, ext.z + grow + margin + 2 * voxel)
    voxel = max(size) / resolution
    extra = max(0.0, 2.5 * voxel - min(ext.x, ext.y, ext.z))     # 아래 FlowThicken 이 위아래로 extra/2 씩 키움
    below = max(0.1, 4.0 * voxel) + extra / 2
    from .geo import cube
    dom = cube(f"{emitter.name}_Domain", size=tuple(size),
               loc=(c.x, c.y, mn.z - below + size.z / 2))
    fm = dom.modifiers.new("FluidDomain", "FLUID")
    fm.fluid_type = "DOMAIN"
    ds = fm.domain_settings
    ds.domain_type = "GAS"
    ds.resolution_max = resolution
    # 얇은 방출원 보정: 두께 < 1칸이면 메쉬 내/외부 판정이 해상도에 따라 불안정 (실측: 0.8칸@32 실패,
    # 0.4·0.6칸@16·24 는 평면 초기화로 우연히 성공, 1.2칸 이상@48·64 는 항상 성공)
    # → 렌더에 안 보이는 방출원 자체를 Solidify 로 최소 2.5칸 두께로 만들고 평면 초기화는 쓰지 않음
    t_min = min(ext.x, ext.y, ext.z)
    if t_min < 2.5 * voxel:
        sol = emitter.modifiers.new("FlowThicken", "SOLIDIFY")
        sol.thickness, sol.offset = 2.5 * voxel - t_min, 0.0
        sol.use_even_offset = True
        idx = list(emitter.modifiers).index(flow)
        emitter.modifiers.move(len(emitter.modifiers) - 1, idx)    # 유체 모디파이어보다 앞
    fs.surface_distance = max(0.05, 1.5 * voxel)
    if hasattr(fs, "use_plane_init"):
        fs.use_plane_init = False
    fs.subframes = 1 if resolution <= 48 else 0
    # 적응형 도메인은 저해상도에서 초기(연기 없는) 경계가 방출원을 잘라 연기가 시작되지 않음 → 48 이하에선 끔
    ds.use_adaptive_domain = resolution > 48
    dom["bforge_fluid"] = {"voxel_m": round(voxel, 4), "emitter_floor_cells": round((below - extra / 2) / voxel, 2),
                           "emitter_thickness_cells": round(max(t_min, 2.5 * voxel) / voxel, 2),
                           "resolution": resolution}
    ds.vorticity = vorticity
    ds.flame_vorticity = vorticity
    ds.burning_rate = 0.75
    if dissolve:
        ds.use_dissolve_smoke, ds.dissolve_speed = True, dissolve
    if noise_upres:
        ds.use_noise, ds.noise_scale = True, noise_upres
    ds.cache_type = cache_type
    sc = scene()
    ds.cache_frame_start, ds.cache_frame_end = sc.frame_start, sc.frame_end
    ds.cache_directory = cache_dir or os.path.join(bpy.app.tempdir or "/tmp", f"bforge_fluid_{dom.name}")

    sh = Shader(f"{dom.name}_Volume")
    vol = sh.node("ShaderNodeVolumePrincipled")
    set_input(vol, "Density", 5.0 if kind != "FIRE" else 2.0)
    set_input(vol, "Color", rgba(smoke_color))
    if kind in ("FIRE", "BOTH"):
        set_input(vol, "Blackbody Intensity", flame_strength)
        # 'flame' 속성으로 불꽃 강도, 'temperature' 로 흑체 색
        for sock, attr in (("Temperature Attribute", "temperature"), ("Density Attribute", "density")):
            if sock in vol.inputs:
                vol.inputs[sock].default_value = attr
        if hasattr(vol, "temperature_attribute"):
            vol.temperature_attribute = "temperature"
    m = sh.mat
    sh.links.new(vol.outputs[0], sh.out.inputs["Volume"])
    dom.data.materials.append(m)
    return dom


def bake_fluid(domain) -> None:
    """cache_type='ALL' 도메인을 디스크에 베이크 (최종 렌더 전)."""
    from .compat import override
    with bpy.context.temp_override(**override(domain)):
        bpy.ops.fluid.bake_all()


def mantaflow_available() -> bool:
    """Mantaflow 동작 여부 (pip bpy 일부 빌드는 내부 바인딩이 깨져 있음). 1프레임 시험 계산."""
    import subprocess, sys, tempfile
    code = ("import bpy,sys;sys.path.insert(0,%r);from bforge import *;reset(frames=(1,3));"
            "s=geo.cylinder('S',.2,.05);d=fx.fire_smoke(s,'SMOKE',16,cache_dir=%r);"
            "[scene().frame_set(f) for f in (1,2,3)];print('MANTA_OK')"
            % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), tempfile.mkdtemp()))
    exe = bpy.app.binary_path or sys.executable
    args = [exe, "-b", "--factory-startup", "--python-expr", code] if exe.lower().endswith(("blender", "blender.exe")) \
        else [sys.executable, "-c", code]
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=120)
        return "MANTA_OK" in out.stdout and "Error" not in out.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


def fire_volume(name="Fire", loc: Vec3 = (0, 0, 0), radius=0.35, height=1.2, speed=0.06,
                strength=25.0, turbulence=2.5, smoke=0.15, colors=None):
    """셰이더 기반 볼류메트릭 불꽃 (시뮬레이션/베이크 불필요, Cycles·EEVEE 공용).

    원뿔형 마스크 × 위로 흐르는 4D 노이즈 → 흑체 계열 램프로 발광.
    speed: 상승 속도(프레임당), turbulence: 일렁임, smoke: 상단 연기 밀도(0 이면 없음).
    촛불: radius=.03, height=.12 / 횃불: .12, .5 / 모닥불: .35, 1.2 / 화염 기둥: 1, 5
    """
    from .anim import driver
    from .geo import cube
    dom = cube(name, size=(radius * 2, radius * 2, height), loc=(loc[0], loc[1], loc[2] + height / 2))
    sh = Shader(f"{name}_Mat")
    tc = sh.node("ShaderNodeTexCoord")
    sep = sh.node("ShaderNodeSeparateXYZ")
    sh.link(tc, "Generated", sep, "Vector")
    # 원뿔 마스크: 반경 = (1 - z)^0.7, 바닥은 둥글게
    cx = sh.math("SUBTRACT", (sep, "X"), 0.5)
    cy = sh.math("SUBTRACT", (sep, "Y"), 0.5)
    rad = sh.math("MULTIPLY", (sh.math("SQRT", (sh.math("ADD", (sh.math("MULTIPLY", (cx, 0), (cx, 0)), 0),
                                                           (sh.math("MULTIPLY", (cy, 0), (cy, 0)), 0)), 0)), 0), 2.0)
    cone = sh.math("POWER", (sh.math("SUBTRACT", 1.0, (sep, "Z")), 0), 0.7)
    base = sh.math("MINIMUM", (sh.math("MULTIPLY", (sep, "Z"), 8.0), 0), 1.0)
    edge = sh.math("SUBTRACT", (sh.math("MULTIPLY", (cone, 0), (base, 0)), 0), (rad, 0))
    mask = sh.math("MULTIPLY", (edge, 0), 3.0, clamp=True)
    # 상승 노이즈 (Mapping Z 이동 + 4D W 진화 → 드라이버로 프레임 연동)
    mp = sh.node("ShaderNodeMapping", Scale=(turbulence, turbulence, turbulence * 0.6))
    sh.link(tc, "Object", mp, "Vector")
    noise = sh.node("ShaderNodeTexNoise", noise_dimensions="4D", Scale=1.6, Detail=8.0, Roughness=0.6,
                    Distortion=0.4)
    sh.link(mp, "Vector", noise, "Vector")
    driver(mp.inputs["Location"], "default_value", f"-frame*{speed}", index=2)
    driver(noise.inputs["W"], "default_value", f"frame*{speed * 0.35}")
    fire = sh.math("MULTIPLY", (mask, 0), (noise, "Fac"))
    shaped = sh.node("ShaderNodeMapRange")
    sh.link(fire, 0, shaped, "Value")
    set_input(shaped, "From Min", 0.26)
    set_input(shaped, "From Max", 0.6)
    ramp = sh.ramp(colors or [(0.0, (0, 0, 0)), (0.25, (0.6, 0.04, 0.0)), (0.55, (1.0, 0.28, 0.02)),
                              (0.85, (1.0, 0.7, 0.2)), (1.0, (1.0, 0.95, 0.8))])
    sh.link(shaped, "Result", ramp, "Fac")
    em_str = sh.math("MULTIPLY", (shaped, "Result"), strength)
    vol = sh.node("ShaderNodeVolumePrincipled", Color=(0.05, 0.05, 0.05))
    sh.link(ramp, "Color", vol, "Emission Color")
    sh.link(em_str, 0, vol, "Emission Strength")
    # 연기: 상단(z>0.6)에서만 옅은 밀도
    top = sh.math("MULTIPLY", (sh.math("SUBTRACT", (sep, "Z"), 0.55), 0), 2.0, clamp=True)
    sm = sh.math("MULTIPLY", (sh.math("MULTIPLY", (top, 0), (noise, "Fac")), 0), smoke)
    sm2 = sh.math("MULTIPLY", (sm, 0), (sh.math("MULTIPLY", (sh.math("SUBTRACT", 1.0, (rad, 0)), 0), 1.0, clamp=True), 0))
    sh.link(sm2, 0, vol, "Density")
    sh.links.new(vol.outputs[0], sh.out.inputs["Volume"])
    dom.data.materials.append(sh.mat)
    return dom


# ================================================================ particles
def particles(emitter, count=500, frames: tuple[int, int] | None = None, lifetime=50, velocity=1.0,
              velocity_vec: Vec3 = (0, 0, 0), random_vel=0.2, gravity=1.0, instance=None, size=0.05,
              size_random=0.5, emit_from="FACE", brownian=0.0, drag=0.0, align_velocity=False,
              show_emitter=False, seed=0, name="Particles"):
    """범용 파티클 시스템. instance(오브젝트)를 지정하면 그 형태로 렌더."""
    sc = scene()
    mod = emitter.modifiers.new(name, "PARTICLE_SYSTEM")
    psys = mod.particle_system
    psys.seed = seed
    ps = psys.settings
    ps.name = name
    ps.count = count
    ps.frame_start, ps.frame_end = frames or (sc.frame_start, sc.frame_end)
    ps.lifetime, ps.lifetime_random = lifetime, 0.3
    ps.emit_from = emit_from
    ps.normal_factor = velocity
    ps.object_align_factor = velocity_vec
    ps.factor_random = random_vel
    ps.brownian_factor = brownian
    ps.drag_factor = drag
    ps.effector_weights.gravity = gravity
    ps.particle_size, ps.size_random = size, size_random
    if instance is not None:
        ps.render_type, ps.instance_object = "OBJECT", instance
        instance.hide_render = False
        instance.location = (0, 0, -1000)  # 원본은 화면 밖
        if align_velocity:
            ps.use_rotations, ps.rotation_mode = True, "VEL"
    else:
        ps.render_type = "HALO" if "HALO" in [e.identifier for e in ps.bl_rna.properties["render_type"].enum_items] else "NONE"
    emitter.show_instancer_for_render = show_emitter
    emitter.show_instancer_for_viewport = True
    return psys


def _spark_instance(color, strength, name):
    from .geo import sphere
    from .mat import emission
    s = sphere(f"{name}_Inst", radius=1.0, segments=8, rings=6)
    s.data.materials.append(emission(f"{name}_Glow", color, strength))
    return s


def sparks(emitter, count=400, color=(1.0, 0.45, 0.08), strength=40, speed=6.0, gravity=1.0, **kw):
    """용접/모닥불/충돌 불티. 모션블러 함께 켜면 꼬리 생김(render.motion_blur)."""
    inst = _spark_instance(color, strength, f"{emitter.name}_Sparks")
    return particles(emitter, count, lifetime=kw.pop("lifetime", 25), velocity=speed, random_vel=0.8,
                     gravity=gravity, instance=inst, size=kw.pop("size", 0.015), drag=0.1,
                     name="Sparks", **kw)


def rain(area_obj, count=6000, speed=12.0, drop_len=0.12, **kw):
    """area_obj: 하늘 위쪽의 평면 (아래로 방출)."""
    from .geo import cylinder
    from .mat import glass
    drop = cylinder("RainDrop", radius=0.004, depth=drop_len, segments=6)
    drop.rotation_euler = (math.radians(90), 0, 0)  # Y축(속도 정렬 축)으로 길게
    drop.data.materials.append(glass("RainMat", ior=1.33))
    return particles(area_obj, count, lifetime=kw.pop("lifetime", 40), velocity=0,
                     velocity_vec=(0, 0, -speed), random_vel=0.05, gravity=0.3, instance=drop, size=1.0,
                     size_random=0.3, align_velocity=True, name="Rain", **kw)


def snow(area_obj, count=3000, fall_speed=0.6, **kw):
    from .geo import sphere
    from .mat import principled
    flake = sphere("SnowFlake", radius=1.0, ico=1)
    flake.data.materials.append(principled("SnowMat", (1, 1, 1), 0.6, Subsurface=0.5, Sheen=0.5))
    return particles(area_obj, count, lifetime=kw.pop("lifetime", 250), velocity=0,
                     velocity_vec=(0, 0, -fall_speed), gravity=0.0, instance=flake,
                     size=kw.pop("size", 0.01), brownian=0.6, name="Snow", **kw)


def dust(volume_obj, count=800, glow=0.0, **kw):
    """공기 중 떠다니는 먼지 (빛줄기와 함께 쓰면 효과적). volume_obj 내부에서 방출."""
    from .geo import sphere
    from .mat import emission, principled
    mote = sphere("DustMote", radius=1.0, ico=1)
    mote.data.materials.append(emission("DustGlow", (1, .9, .7), glow) if glow
                               else principled("DustMat", (0.9, 0.85, 0.8), 0.9))
    volume_obj.display_type = "WIRE"
    sc = scene()
    return particles(volume_obj, count, frames=(sc.frame_start - 100, sc.frame_start),
                     lifetime=sc.frame_end + 200, velocity=0, gravity=0, instance=mote,
                     size=kw.pop("size", 0.004), brownian=0.15, emit_from="VOLUME", name="Dust", **kw)


def force_field(kind="WIND", strength=1.0, loc: Vec3 = (0, 0, 0), rot: Vec3 = (0, 0, 0), noise=0.0,
                flow=0.0, name: str | None = None):
    """WIND|TURBULENCE|VORTEX|FORCE|HARMONIC|DRAG 등. 파티클·천·연기에 모두 작용."""
    from .compat import override
    with bpy.context.temp_override(**override()):
        bpy.ops.object.effector_add(type=kind, location=loc, rotation=tuple(math.radians(a) for a in rot))
    obj = bpy.context.view_layer.objects.active  # 데이터 API 로 만든 Empty 는 field 가 None 이라 op 사용
    obj.name = name or f"Field_{kind}"
    obj.field.strength, obj.field.noise, obj.field.flow = strength, noise, flow
    return obj


def explode(obj, pieces=200, start=10, duration=40, velocity=3.0, gravity=1.0):
    """메쉬를 조각내 폭발 (Particle + Explode 모디파이어)."""
    psys = particles(obj, count=pieces, frames=(start, start + 1), lifetime=duration, velocity=velocity,
                     random_vel=1.0, gravity=gravity, emit_from="FACE", show_emitter=False, name="Explode")
    psys.settings.render_type = "NONE"
    ex = obj.modifiers.new("Explode", "EXPLODE")
    ex.use_edge_cut, ex.show_unborn, ex.show_alive, ex.show_dead = True, True, True, False
    obj.show_instancer_for_render = True
    return ex


def ocean(size=50.0, resolution=12, wave_scale=1.5, choppiness=1.0, wind=10.0, frames=None,
          foam=True, name="Ocean"):
    """Ocean 모디파이어 바다 + 시간 애니메이션 + 거품 속성."""
    from .geo import plane
    from .mat import water
    obj = plane(name, size=2.0)
    m = obj.modifiers.new("Ocean", "OCEAN")
    m.geometry_mode = "GENERATE"
    m.size, m.spatial_size = 1.0, int(size)
    m.resolution, m.wave_scale, m.choppiness, m.wind_velocity = resolution, wave_scale, choppiness, wind
    m.use_normals = True
    if foam:
        m.use_foam, m.foam_layer_name = True, "foam"
    sc = scene()
    f0, f1 = frames or (sc.frame_start, sc.frame_end)
    m.time = 0
    m.keyframe_insert("time", frame=f0)
    m.time = (f1 - f0) / sc.render.fps
    m.keyframe_insert("time", frame=f1)
    from .anim import set_interp
    set_interp(obj, "LINEAR", path_filter=m.path_from_id("time"))
    from .water import calibrate_whitecaps, ocean_material
    obj.data.materials.append(ocean_material("OceanWater") if foam else water("OceanWater", "#2a6f8f", ripple=0.05))
    if foam:
        calibrate_whitecaps(obj, wind)
    return obj


def lightning(start: Vec3, end: Vec3, segments=24, jitter=0.25, branches=3, color=(0.6, 0.7, 1.0),
              strength=80, flash_frames: tuple[int, ...] = (), seed=7, name="Lightning"):
    """지그재그 번개 커브 + 발광 + 지정 프레임에서 번쩍임."""
    from .anim import visibility
    from .geo import curve
    from .mat import emission
    rnd = random.Random(seed)
    a, b = Vector(start), Vector(end)

    def bolt(p0, p1, n, j):
        pts = [p0]
        for i in range(1, n):
            t = i / n
            p = p0.lerp(p1, t)
            p += Vector((rnd.uniform(-j, j), rnd.uniform(-j, j), rnd.uniform(-j, j) * .3))
            pts.append(p)
        pts.append(p1)
        return pts

    mat = emission(f"{name}_Mat", color, strength)
    main = curve(name, [tuple(p) for p in bolt(a, b, segments, jitter)], bevel=0.015, kind="POLY")
    main.data.materials.append(mat)
    parts = [main]
    pts = [Vector(p.co[:3]) for p in main.data.splines[0].points]
    for k in range(branches):
        s = pts[rnd.randint(segments // 4, segments * 3 // 4)]
        e = s + (b - a) * rnd.uniform(.2, .4) + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), 0))
        br = curve(f"{name}_Branch{k}", [tuple(p) for p in bolt(s, e, segments // 3, jitter * .7)],
                   bevel=0.007, kind="POLY")
        br.data.materials.append(mat)
        parts.append(br)
    if flash_frames:
        for p in parts:
            vis = {}
            for f in flash_frames:
                vis.update({f - 1: False, f: True, f + 2: False, f + 3: True, f + 5: False})
            vis[min(vis) - 1] = False
            visibility(p, dict(sorted(vis.items())))
    return parts


# ================================================================ shader FX
def dissolve(obj, start=1, end=60, edge_color=(1.0, 0.35, 0.05), edge_width=0.05, edge_strength=30,
             noise_scale=4.0):
    """기존 재질 위에 디졸브(타며 사라짐) 래핑. 모든 슬롯에 적용."""
    obj["dissolve"] = 0.0
    for mat in [m for m in obj.data.materials if m]:
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        src = out.inputs["Surface"].links[0].from_socket
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_type, attr.attribute_name = "OBJECT", '["dissolve"]'
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = noise_scale, 6
        cut = nt.nodes.new("ShaderNodeMath"); cut.operation = "GREATER_THAN"
        nt.links.new(noise.outputs["Fac"], cut.inputs[0]); nt.links.new(attr.outputs["Fac"], cut.inputs[1])
        edge_th = nt.nodes.new("ShaderNodeMath"); edge_th.operation = "ADD"
        nt.links.new(attr.outputs["Fac"], edge_th.inputs[0]); edge_th.inputs[1].default_value = edge_width
        edge = nt.nodes.new("ShaderNodeMath"); edge.operation = "LESS_THAN"
        nt.links.new(noise.outputs["Fac"], edge.inputs[0]); nt.links.new(edge_th.outputs[0], edge.inputs[1])
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = rgba(edge_color); em.inputs["Strength"].default_value = edge_strength
        mix_e = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(edge.outputs[0], mix_e.inputs[0]); nt.links.new(src, mix_e.inputs[1])
        nt.links.new(em.outputs[0], mix_e.inputs[2])
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix_a = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(cut.outputs[0], mix_a.inputs[0]); nt.links.new(tr.outputs[0], mix_a.inputs[1])
        nt.links.new(mix_e.outputs[0], mix_a.inputs[2])
        nt.links.new(mix_a.outputs[0], out.inputs["Surface"])
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "DITHERED"
    # dissolve 값: 0 → 전부 보임, 1.05 → 전부 사라짐
    obj["dissolve"] = 0.0
    obj.keyframe_insert('["dissolve"]', frame=start)
    obj["dissolve"] = 1.05
    obj.keyframe_insert('["dissolve"]', frame=end)
    return obj


def hologram(name="Hologram", color=(0.1, 0.8, 1.0), strength=4.0, scan_lines=120.0, alpha=0.35):
    """프레넬 발광 + 스캔라인 + 반투명. Time 은 드라이버로 흐름."""
    sh = Shader(name)
    sh.transparent(blended=True)
    fr = sh.node("ShaderNodeLayerWeight", Blend=0.3)
    co = sh.node("ShaderNodeTexCoord")
    sep = sh.node("ShaderNodeSeparateXYZ")
    sh.link(co, "Object", sep, "Vector")
    wv = sh.math("SINE", (sh.math("MULTIPLY", (sep, "Z"), scan_lines), 0))
    lines = sh.math("MULTIPLY_ADD", (wv, 0), 0.25)
    lines.inputs[2].default_value = 0.75
    a = sh.math("ADD", (fr, "Fresnel"), alpha)
    a2 = sh.math("MULTIPLY", (a, 0), (lines, 0), clamp=True)
    em = sh.node("ShaderNodeEmission", Color=color, Strength=strength)
    tr = sh.node("ShaderNodeBsdfTransparent")
    mix = sh.node("ShaderNodeMixShader")
    sh.link(a2, 0, mix, "Fac")
    sh.link(tr, 0, mix, 1)
    sh.link(em, 0, mix, 2)
    return sh.output(mix)


# ================================================================ compositor
def bloom(threshold=0.8, size=6, strength=1.0, kind="Bloom"):
    """글로우/블룸. kind: Bloom | Fog Glow | Streaks | Ghosts | Simple Star | Sun Beams."""
    tree, rl, set_out = compositor_tree()
    g = tree.nodes.new("CompositorNodeGlare")
    g.location = (300, 0)
    try:
        set_node_option(g, "Type", kind)
    except TypeError:
        set_node_option(g, "Type", "Fog Glow")
    for k, v in (("Threshold", threshold), ("Strength", strength)):
        if k in g.inputs:
            g.inputs[k].default_value = v
        elif hasattr(g, k.lower()):
            setattr(g, k.lower(), v)
    if "Size" in g.inputs:
        g.inputs["Size"].default_value = min(1.0, size / 9) if g.inputs["Size"].type == "VALUE" else size
    elif hasattr(g, "size"):
        g.size = size
    src = _last_image(tree, rl)
    tree.links.new(src, g.inputs["Image"])
    set_out(g.outputs["Image"])
    return g


def vignette(strength=0.4, softness=0.3):
    tree, rl, set_out = compositor_tree()
    src = _last_image(tree, rl)
    mask = tree.nodes.new("CompositorNodeEllipseMask")
    for k, v in (("Size", (0.85, 0.85)), ("Width", 0.85), ("Height", 0.85)):
        if k in mask.inputs:
            mask.inputs[k].default_value = v
        elif hasattr(mask, k.lower()):
            setattr(mask, k.lower(), v if not isinstance(v, tuple) else v[0])
    blur = tree.nodes.new("CompositorNodeBlur")
    px = int(300 * softness)
    sz = blur.inputs.get("Size")
    if sz is not None and sz.type == "VECTOR":           # 5.x: 픽셀 크기 벡터 소켓
        sz.default_value = (px, px)
    else:                                                 # 4.x: size_x/size_y 속성 (+ Size 배율 소켓)
        blur.size_x = blur.size_y = px
        if sz is not None:
            sz.default_value = 1.0
    tree.links.new(mask.outputs[0], blur.inputs["Image"])
    # 5.x 컴포지터는 ShaderNodeMix 공용, 4.x 는 CompositorNodeMixRGB
    mix_id = "CompositorNodeMixRGB" if hasattr(bpy.types, "CompositorNodeMixRGB") else "ShaderNodeMix"
    mul = tree.nodes.new(mix_id)
    if mul.bl_idname == "ShaderNodeMix":
        mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
        mul.inputs["Factor"].default_value = strength
        tree.links.new(src, mul.inputs["A"])
        tree.links.new(blur.outputs[0], mul.inputs["B"])
        set_out(mul.outputs["Result"])
    else:
        mul.blend_type = "MULTIPLY"
        mul.inputs[0].default_value = strength
        tree.links.new(src, mul.inputs[1])
        tree.links.new(blur.outputs[0], mul.inputs[2])
        set_out(mul.outputs[0])
    return mul


def _last_image(tree, rl):
    """현재 최종 출력에 연결된 소켓(체인 누적용). 없으면 RenderLayers Image."""
    for n in tree.nodes:
        if n.bl_idname in ("NodeGroupOutput", "CompositorNodeComposite"):
            inp = n.inputs[0]
            if inp.links:
                return inp.links[0].from_socket
    return rl.outputs["Image"]
