"""물: 파동 방정식 시뮬(GN Simulation Zone) · 흐름(flow map) · 깊이 흡수 · Mantaflow 액체.

1) ripple_surface — 감쇠 파동 방정식  ∂²h/∂t² = c²∇²h − γ∂h/∂t  를 격자에서 수치적분
   - c 는 실제 분산관계  ω² = (gk + σk³/ρ)·tanh(kd)  에서 목표 파장 λ 의 위상속도로 결정
     (λ=2cm 모세관파 ≈0.24 m/s, λ=10cm ≈0.4 m/s, λ=1m ≈1.25 m/s, 얕은 물 c≈√(gd))
   - CFL 안정 조건 c·dt/dx ≤ 0.5 를 만족하도록 서브스텝 자동 결정 (Repeat Zone)
   - 경계: 스펀지층(흡수) 또는 반사벽
   - 파원: ① 물체(컬렉션)가 수면을 관통·이동하면 배수 → 항적(wake)·동심원
           ② 빗방울: 강우강도(mm/h)로부터 단위면적·시간당 충돌 수 → 랜덤 충격
           ③ 점 충격 이벤트 (프레임, 위치, 세기) — 돌 던지기 등
2) flow_material — 강/개울: 2-위상 flow-map 이류(맥동 없는 흐름), 속도장 방향/속력, 장애물 주변 거품
3) deep_material — Beer–Lambert 흡수 (깊을수록 청록→암청) + IOR 1.333 굴절 + 커스틱 플래그
4) liquid — Mantaflow FLIP 액체 (유입구 속도, 장애물, 스프레이/거품/기포) — 정식 Blender 설치본 권장
"""
from __future__ import annotations

import math
from typing import Sequence

import bpy
from mathutils import Vector

from .core import Vec3, new_object, scene
from .geo import GN
from .mat import Shader, rgba
from .nodes import NodeExpr

G, RHO, SIGMA = 9.81, 1000.0, 0.0728


def phase_speed(wavelength: float, depth: float = 10.0) -> float:
    """중력-모세관파 위상속도 (m/s)."""
    k = 2 * math.pi / wavelength
    return math.sqrt((G / k + SIGMA * k / RHO) * math.tanh(k * depth))


# ================================================================ 1) ripple sim
def ripple_surface(name="Water", size=(4.0, 4.0), resolution=0.02, loc: Vec3 = (0, 0, 0),
                   wavelength=0.08, depth=1.0, damping=0.6, boundary="absorb", sponge=0.25,
                   objects: bpy.types.Collection | None = None, object_strength=1.0,
                   rain_mm_h: float = 0.0, drop_impulse=0.6, events: Sequence[tuple] = (), restore=0.5,
                   amplitude_scale=1.0, material=True):
    """파동 시뮬레이션 수면. resolution = 격자 간격(m).

    objects : 수면과 상호작용할 오브젝트 컬렉션 (보트/손/떨어지는 공 등 → 항적/튐)
    rain_mm_h: 강우강도 (가랑비 1, 보통 5, 강한 비 20, 폭우 50) — 빗방울 충돌 파문
    events  : [(frame, (x,y), strength), ...] 점 충격 (돌 던짐 등)
    렌더/프리뷰 전 프레임 순차 진행 필요 (forge --bake).
    """
    nx = max(8, int(size[0] / resolution) + 1)
    ny = max(8, int(size[1] / resolution) + 1)
    dx = size[0] / (nx - 1)
    dy = size[1] / (ny - 1)
    verts = [(-size[0] / 2 + i * dx, -size[1] / 2 + j * dy, 0.0) for j in range(ny) for i in range(nx)]
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i)
             for j in range(ny - 1) for i in range(nx - 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    # 스펀지 가중치 (경계에서 1)
    sp = []
    for j in range(ny):
        for i in range(nx):
            e = min(i * dx, (nx - 1 - i) * dx, j * dy, (ny - 1 - j) * dy)
            sp.append(max(0.0, 1.0 - e / sponge) ** 2 if boundary == "absorb" else 0.0)
    a = me.attributes.new("sponge", "FLOAT", "POINT")
    a.data.foreach_set("value", sp)
    obj = new_object(name, me, loc=loc)

    c = phase_speed(wavelength, depth)
    fps = scene().render.fps
    h_min = min(dx, dy)
    substeps = max(1, math.ceil(c * (1.0 / fps) / (0.45 * h_min)))
    obj["bforge_ripple"] = {"c_mps": round(c, 4), "wavelength": wavelength, "dx": round(dx, 4),
                            "grid": [nx, ny], "substeps": substeps, "damping": damping}

    g = GN(f"{name}_RippleSim")
    X = NodeExpr(g.tree)
    tree = g.tree
    si = X.new("GeometryNodeSimulationInput")
    so = X.new("GeometryNodeSimulationOutput")
    si.pair_with_output(so)
    tree.links.new(g.input.outputs["Geometry"], si.inputs["Geometry"])
    dt_frame = X.out(si, "Delta Time")

    ri = X.new("GeometryNodeRepeatInput")
    ro = X.new("GeometryNodeRepeatOutput")
    ri.pair_with_output(ro)
    ri.inputs["Iterations"].default_value = substeps
    tree.links.new(si.outputs["Geometry"], ri.inputs["Geometry"])
    geo_in = ri.outputs["Geometry"]
    dt = dt_frame * (1.0 / substeps)

    def attr(nm):
        n = X.new("GeometryNodeInputNamedAttribute", data_type="FLOAT")
        n.inputs["Name"].default_value = nm
        return X.out(n, "Attribute")

    h, v, spg = attr("h"), attr("v"), attr("sponge")
    idx = X.out(X.new("GeometryNodeInputIndex"), "Index")
    col_i = idx - (idx / nx).floor() * nx
    row_j = (idx / nx).floor()

    def sample(off_idx):
        s = X.new("GeometryNodeSampleIndex", data_type="FLOAT", domain="POINT", clamp=True)
        tree.links.new(geo_in, s.inputs["Geometry"])
        X.link(attr("h"), s, "Value")
        X.link(off_idx, s, "Index")
        return X.out(s, "Value")

    # 경계 반사: 격자 밖 이웃은 자기 자신 (Neumann)
    right = idx + (col_i < (nx - 1))
    left = idx - (col_i > 0.0)
    up = idx + (row_j < (ny - 1)) * nx
    down = idx - (row_j > 0.0) * nx
    lap = (sample(right) + sample(left) - h * 2.0) * (1.0 / (dx * dx)) + \
          (sample(up) + sample(down) - h * 2.0) * (1.0 / (dy * dy))
    gamma = damping + spg * 40.0
    # 약한 복원 항(-ω₀²h): 국소 질량 손실(충격·배수)로 생긴 평균 수위 편차가 서서히 0 으로 회복
    accel = lap * (c * c) - v * gamma - h * restore

    # 파원 ① 물체: 수면 아래로 들어간 깊이만큼 배수 → 수면 강제 하강
    force = None   # 가속도 항 (m/s²). 프레임당 속도 충격 Δv 는 Δv·fps 로 환산해 서브스텝에 분산
    if objects is not None:
        ci = X.new("GeometryNodeCollectionInfo", transform_space="RELATIVE")
        ci.inputs["Collection"].default_value = objects
        ci.inputs["Separate Children"].default_value = False
        rl = X.new("GeometryNodeRealizeInstances")
        tree.links.new(ci.outputs[0], rl.inputs["Geometry"])
        prox = X.new("GeometryNodeProximity", target_element="FACES")
        tree.links.new(rl.outputs["Geometry"], prox.inputs[0])
        dist = X.out(prox, "Distance")
        near = X.smoothstep(0.06, 0.0, dist)
        # 물체 점유 영역: 수면을 −depth 로 끌어내리는 강한 스프링(디리클레 근사) → 이동 시 항적
        force = (h * -1.0 - 0.02 * object_strength) * (near * 400.0) - near * v * 20.0
    # 파원 ② 빗방울: 점당 확률 p = (강우 충돌률·면적)·dt
    if rain_mm_h > 0:
        # 빗방울 지름 ~2mm(부피 4.2e-9 m³) → 충돌 수/㎡/s = (mm/h→m/s)/부피
        rate = (rain_mm_h / 1000 / 3600) / 4.2e-9
        p_cell = rate * dx * dy
        tsec = X.out(X.new("GeometryNodeInputSceneTime"), "Seconds")
        seed = (tsec * 9973.0).floor()

        def hit(id_expr):
            rnd = X.new("FunctionNodeRandomValue", data_type="FLOAT")
            X.link(id_expr, rnd, "ID")
            X.link(seed, rnd, "Seed")
            return X.math("LESS_THAN", X.out(rnd, "Value"), p_cell / fps)

        # 부피 보존 충격(이산 라플라시안 형태): 충돌점 함몰 + 주변 4점 융기(크라운) → 실제 파문 링
        hz = hit(idx) - (hit(right) + hit(left) + hit(up) + hit(down)) * 0.25
        rain_f = hz * (-drop_impulse * fps)
        force = rain_f if force is None else force + rain_f
    # 파원 ③ 이벤트
    if events:
        pos = X.out(X.new("GeometryNodeInputPosition"), "Position")
        frame = X.out(X.new("GeometryNodeInputSceneTime"), "Frame")
        for (fr, (ex, ey), st) in events:
            # 리커(LoG) 충격 (2−r²/σ²)·e^(−r²/2σ²): 적분 0 → 중심 크레이터 + 크라운 링, 질량 보존
            sig = 0.025 * math.sqrt(st) + dx
            r2 = (pos - (ex - loc[0], ey - loc[1], 0.0)).length() ** 2.0 * (1.0 / (sig * sig))
            bump = (2.0 - r2) * (r2 * -0.5).exp()
            on = X.math("COMPARE", frame, float(fr), 0.5)
            ev_f = bump * on * (-0.5 * st * fps)
            force = ev_f if force is None else force + ev_f

    v_new = v + (accel if force is None else accel + force) * dt

    # 동시 갱신(symplectic Euler): v2 ← v_new  →  h ← h + v2·dt  →  v ← v2
    # (Store 노드는 직전 출력 기하에서 필드를 재평가하므로 순서를 분리해야 이중 적용이 없음)
    def store(geo_sock, nm, val):
        n = X.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
        tree.links.new(geo_sock, n.inputs["Geometry"])
        n.inputs["Name"].default_value = nm
        X.link(val, n, "Value")
        return n.outputs["Geometry"]

    g1 = store(geo_in, "v2", v_new)
    g2 = store(g1, "h", attr("h") + attr("v2") * dt)
    st2_out = store(g2, "v", attr("v2"))
    tree.links.new(st2_out, ro.inputs["Geometry"])
    tree.links.new(ro.outputs["Geometry"], so.inputs["Geometry"])

    # 시각화: 높이 → Z 변위 (amplitude_scale 로 과장 가능), 경사 → 'slope' (거품/반짝임용)
    spos = X.new("GeometryNodeSetPosition")
    tree.links.new(so.outputs["Geometry"], spos.inputs["Geometry"])
    hh = X.new("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    hh.inputs["Name"].default_value = "h"
    X.link(X.vec(0.0, 0.0, 1.0) * (X.out(hh, "Attribute") * amplitude_scale), spos, "Offset")
    tree.links.new(spos.outputs["Geometry"], g.output.inputs["Geometry"])
    g.attach(obj, "RippleSim")
    if material:
        obj.data.materials.append(deep_material(f"{name}_Mat") if material is True else material)
    return obj


# ================================================================ 1b) Kelvin wake
def kelvin_wake(surface, boat, speed: float | None = None, forward="-Y", amplitude=0.012,
                start_frame: int | None = None, foam_width=0.04, name="KelvinWake"):
    """선박 항적(켈빈 파형) — 깊은 물 분산 ω²=gk 의 정위상(stationary-phase) 해를 닫힌 형태로 계산.

    선체 기준 하류거리 x, 횡거리 y, r=y/x 에서 파 성분 방향 t=tanθ 는
        2r·t² − t + r = 0  →  t₁ = 2r/(1+√(1−8r²)) (횡파),  t₂ = (1+√(1−8r²))/(4r) (발산파)
    위상  φᵢ = (g/U²)·√(1+tᵢ²)·(x + y·tᵢ),   실근 조건 |r| ≤ 1/(2√2) → 쐐기 반각 19.47° (속도 무관)
    횡파 파장 λ₀ = 2πU²/g, 진폭 ∝ (1−8r²)^(−1/4) (쐐기선 집중, 상한 3) · 1/√(1+x/λ₀) (거리 감쇠)
    speed=None 이면 boat 위치 키프레임에서 평균 속도 산출. 등속 직진 가정(곡선 경로는 현재 진행방향 사용).
    속성: 'wake_h'(항적 높이), 'wake'(선미 난류 거품 띠 0~1)
    """
    from .compat import fcurves_of
    sc = scene()
    fps = sc.render.fps
    if speed is None:
        fcs = [fc for fc in fcurves_of(boat) if fc.data_path == "location"]
        if not fcs:
            raise ValueError("speed 미지정 + boat 위치 애니메이션 없음")
        f0 = min(kp.co.x for fc in fcs for kp in fc.keyframe_points)
        f1 = max(kp.co.x for fc in fcs for kp in fc.keyframe_points)
        p0 = Vector([next((fc.evaluate(f0) for fc in fcs if fc.array_index == i), 0.0) for i in range(3)])
        p1 = Vector([next((fc.evaluate(f1) for fc in fcs if fc.array_index == i), 0.0) for i in range(3)])
        speed = (p1 - p0).length / max((f1 - f0) / fps, 1e-6)
        start_frame = start_frame or int(f0)
        heading = (p1 - p0).normalized()
    else:
        heading = None
    start_frame = start_frame or sc.frame_start
    U = max(speed, 0.05)
    k = G / (U * U)
    lam0 = 2 * math.pi / k
    surface["bforge_kelvin"] = {"speed_mps": round(U, 4), "lambda0_m": round(lam0, 4), "wedge_deg": 19.47}

    g = GN(f"{surface.name}_{name}")
    X = NodeExpr(g.tree)
    oi = X.new("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    oi.inputs["Object"].default_value = boat
    bl = X.out(oi, "Location")
    pos = X.out(X.new("GeometryNodeInputPosition"), "Position")
    sl = tuple(surface.location)
    d = pos + sl - bl
    if heading is not None:   # 경로 기반 진행방향 (등속 직진)
        fx, fy = heading.x, heading.y
        fwd = (fx, fy, 0.0)
        fwdE = None
    else:                      # 보트 Z 회전 기반
        rot = X.out(oi, "Rotation")                              # Rotation → Vector(오일러) 암시 변환
        ax = {"-Y": (0, -1), "Y": (0, 1), "X": (1, 0), "-X": (-1, 0)}[forward]
        sep = X.new("ShaderNodeSeparateXYZ")
        X.link(rot, sep, 0)
        rzz = X.out(sep, 2)
        c, sn = rzz.cos(), rzz.sin()
        fwdE = X.vec(c * ax[0] - sn * ax[1], sn * ax[0] + c * ax[1], 0.0)
    if fwdE is None:
        xb = d.dot((-fwd[0], -fwd[1], 0.0))                    # 하류(선미 뒤) 거리
        yb = d.dot((-fwd[1], fwd[0], 0.0))                     # 횡거리
    else:
        xb = d.dot(fwdE * -1.0)
        perp = X.vec(fwdE.y * -1.0, fwdE.x, 0.0)
        yb = d.dot(perp)
    xs = xb.max(1e-3)
    r = yb / xs
    sdisc = 1.0 - r * r * 8.0
    valid = (sdisc > 0.0) * (xb > 0.0)
    sq = sdisc.max(0.0).sqrt()
    t1 = (r * 2.0) / (1.0 + sq)
    r_abs = r.abs().max(1e-4)
    r_sgn = X.math("SIGN", r)
    t2 = (1.0 + sq) / (r_abs * 4.0) * _signed(X, r_sgn)
    ph1 = (1.0 + t1 * t1).sqrt() * (xb + yb * t1) * k
    ph2 = (1.0 + t2 * t2).sqrt() * (xb + yb * t2) * k
    cusp = (sdisc.max(1e-3) ** -0.25).min(3.0)
    w2 = X.smoothstep(0.06, 0.2, r.abs()) * 0.8
    decay = (1.0 + xb * (1.0 / lam0)) ** -0.5
    # 항적 길이: 출발 이후 이동 거리까지만 (출발점에서 부드럽게 소멸)
    tsec = X.out(X.new("GeometryNodeInputSceneTime"), "Seconds")
    travelled = ((tsec - start_frame / fps) * U).max(0.0)
    reach = X.smoothstep(travelled, travelled - lam0 * 1.5, xb)
    near = X.smoothstep(0.0, lam0 * 0.25, xb)                   # 선체 직후 완만한 시작
    h = ((ph1 + math.pi / 4).cos() + w2 * (ph2 - math.pi / 4).cos()) * cusp * decay * valid * reach * near
    h = h * amplitude
    foam = (yb * yb * (-1.0 / (foam_width * foam_width))).exp() * valid * reach * 0.7 * \
        X.smoothstep(lam0 * 3, 0.0, xb)
    sp = X.new("GeometryNodeSetPosition")
    g.tree.links.new(g.input.outputs["Geometry"], sp.inputs["Geometry"])
    X.link(X.vec(0.0, 0.0, 1.0) * h, sp, "Offset")
    st1 = X.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    g.tree.links.new(sp.outputs["Geometry"], st1.inputs["Geometry"])
    st1.inputs["Name"].default_value = "wake"
    X.link(foam, st1, "Value")
    st2 = X.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    g.tree.links.new(st1.outputs["Geometry"], st2.inputs["Geometry"])
    st2.inputs["Name"].default_value = "wake_h"
    X.link(h, st2, "Value")
    g.tree.links.new(st2.outputs["Geometry"], g.output.inputs["Geometry"])
    return g.attach(surface, name)


def _signed(X, sgn):
    """sign 값(−1/0/1)에서 0 을 +1 로 치환."""
    return sgn + X.math("COMPARE", sgn, 0.0, 0.0)


# ================================================================ 2) flowing water
def flow_material(name="River", direction_deg=0.0, speed=0.8, color: str | tuple = "#2f6f73",
                  ripple_scale=6.0, ripple_strength=0.25, foam_attr: str | None = "obstacle_d",
                  foam_radius=0.25, cycle_s=1.6):
    """흐르는 물 셰이더 (2-위상 flow-map 이류).

    phase1 = fract(t/cycle), phase2 = fract(t/cycle + ½)
    uvₖ = p − v·phaseₖ·cycle  (속도 v 로 이류), 가중치 w = |1 − 2·phase1| → 위상 재시작이 보이지 않음
    foam_attr: 장애물 거리 속성 (flow_obstacles() 로 생성) → 바위 주변·하류 거품 줄무늬
    """
    sh = Shader(name)
    X = NodeExpr(sh.tree)
    fps = scene().render.fps
    tn = sh.node("ShaderNodeValue")
    d = tn.outputs[0].driver_add("default_value")
    d.driver.expression = f"frame/{fps}"
    t = X.out(tn, 0)
    a = math.radians(direction_deg)
    vel = (math.sin(a) * speed, -math.cos(a) * speed, 0.0)   # 0° = -Y 방향 흐름
    p = X.out(sh.node("ShaderNodeTexCoord"), "Object")
    ph1 = (t * (1.0 / cycle_s)).fract()
    ph2 = (t * (1.0 / cycle_s) + 0.5).fract()
    w = (1.0 - ph1 * 2.0).abs()
    # 흐름 방향으로 늘어난 노이즈 (난류 줄무늬)
    uv1 = p - X.vec(vel[0], vel[1], 0.0) * (ph1 * cycle_s)
    uv2 = p - X.vec(vel[0], vel[1], 0.0) * (ph2 * cycle_s) + (0.37, 0.71, 0.0)
    n1, _ = X.noise(uv1 * ripple_scale, scale=1.0, detail=6.0, roughness=0.55)
    n2, _ = X.noise(uv2 * ripple_scale, scale=1.0, detail=6.0, roughness=0.55)
    hgt = n1 * (1.0 - w) + n2 * w
    b = sh.bsdf(color, 0.03, Transmission=0.85, IOR=1.333, Specular=0.5)
    bump = sh.node("ShaderNodeBump", Strength=ripple_strength, Distance=0.05)
    X.link(hgt, bump, "Height")
    sh.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    if foam_attr:
        at = X.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=foam_attr)
        dist = X.out(at, "Fac")
        f1, _ = X.noise(uv1 * (ripple_scale * 3), scale=1.0, detail=4.0)
        f2, _ = X.noise(uv2 * (ripple_scale * 3), scale=1.0, detail=4.0)
        fn = f1 * (1.0 - w) + f2 * w
        foam = X.smoothstep(foam_radius, 0.0, dist) * X.smoothstep(0.45, 0.65, fn)
        fb = sh.bsdf((0.92, 0.94, 0.95), 0.6, Subsurface=0.2)
        mix = sh.node("ShaderNodeMixShader")
        X.link(foam, mix, "Fac")
        sh.links.new(b.outputs[0], mix.inputs[1])
        sh.links.new(fb.outputs[0], mix.inputs[2])
        return sh.output(mix)
    return sh.output(b)


def flow_obstacles(surface, obstacles: bpy.types.Collection, direction_deg=0.0, trail=2.0, name="obstacle_d"):
    """수면 정점 → 장애물까지 거리(하류 방향으로 늘린 타원 거리) 속성. 거품 꼬리 생성용."""
    g = GN(f"{surface.name}_Obstacles")
    X = NodeExpr(g.tree)
    ci = X.new("GeometryNodeCollectionInfo", transform_space="RELATIVE")
    ci.inputs["Collection"].default_value = obstacles
    rl = X.new("GeometryNodeRealizeInstances")
    g.tree.links.new(ci.outputs[0], rl.inputs["Geometry"])
    a = math.radians(direction_deg)
    fwd = (math.sin(a), -math.cos(a), 0.0)
    pos = X.out(X.new("GeometryNodeInputPosition"), "Position")
    # 하류 쪽으로 샘플 위치를 당겨 '꼬리' 형성: 거리 = min_k dist(p − fwd·k)
    best = None
    for k in (0.0, trail * 0.33, trail * 0.66, trail):
        prox = X.new("GeometryNodeProximity", target_element="FACES")
        g.tree.links.new(rl.outputs["Geometry"], prox.inputs[0])
        X.link(pos - (fwd[0] * k, fwd[1] * k, 0.0), prox, "Sample Position")
        dk = X.out(prox, "Distance") + k * 0.08
        best = dk if best is None else best.min(dk)
    stn = X.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    g.tree.links.new(g.input.outputs["Geometry"], stn.inputs["Geometry"])
    stn.inputs["Name"].default_value = name
    X.link(best, stn, "Value")
    g.tree.links.new(stn.outputs["Geometry"], g.output.inputs["Geometry"])
    return g.attach(surface)


# ================================================================ 3) deep water material
def deep_material(name="Water", shallow: str | tuple = "#9fd8d0", deep: str | tuple = "#0b3a4a",
                  absorption=0.6, roughness=0.02, caustics=True, foam_attr: str | None = "wake"):
    """굴절(IOR 1.333) + Beer–Lambert 흡수 볼륨. 닫힌 메쉬면 깊이에 따라 색이 짙어짐.
    foam_attr: 항적 거품 속성 (kelvin_wake 의 'wake') — 없으면 0 이라 영향 없음."""
    sh = Shader(name)
    b = sh.bsdf(shallow, roughness, Transmission=1.0, IOR=1.333, Specular=0.5)
    vol = sh.node("ShaderNodeVolumeAbsorption")
    c = rgba(deep)
    vol.inputs["Color"].default_value = c
    vol.inputs["Density"].default_value = absorption
    surf = b
    if foam_attr:
        X = NodeExpr(sh.tree)
        at = X.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=foam_attr)
        n, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object"), scale=40.0, detail=6.0)
        fm = X.smoothstep(0.25, 0.7, X.out(at, "Fac") * (n * 0.9 + 0.4))
        fb = sh.bsdf((0.92, 0.94, 0.95), 0.55, Subsurface=0.2)
        surf = sh.node("ShaderNodeMixShader")
        X.link(fm, surf, "Fac")
        sh.links.new(b.outputs[0], surf.inputs[1])
        sh.links.new(fb.outputs[0], surf.inputs[2])
    m = sh.output(surf, volume=vol)
    m["bforge_caustics"] = int(caustics)
    return m


def enable_caustics(water_obj, receivers: Sequence = (), lights: Sequence = ()):
    """Cycles MNEE 커스틱 (수면 아래 일렁이는 빛무늬)."""
    for prop, objs, val in (("is_caustics_refractive", [water_obj], True), ("is_caustics_receiver", receivers, True)):
        for o in objs:
            if hasattr(o, "cycles") and hasattr(o.cycles, prop):
                setattr(o.cycles, prop, val)
            elif hasattr(o, prop):
                setattr(o, prop, val)
    for lo in lights:
        if hasattr(lo.data, "cycles") and hasattr(lo.data.cycles, "is_caustics_light"):
            lo.data.cycles.is_caustics_light = True


def ocean_material(name="OceanWater", color="#1d4f63", foam_attr=None):
    """바다 수면 + 파고 기반 백파(whitecap).

    Ocean 모디파이어 foam 속성은 저해상도에서 사실상 coverage 상수라 쓰지 않는다.
    대신 파 마루(높이 상위 구간)에 거품 — 임계값은 calibrate_whitecaps() 가
    Monahan & O'Muircheartaigh(1980) 백파 피복률 W = 3.84e-6·U^3.41 에 맞춰 설정.
    """
    sh = Shader(name)
    X = NodeExpr(sh.tree)
    b = sh.bsdf(color, 0.03, Transmission=0.7, IOR=1.333, Specular=0.5)
    lo, hi = sh.node("ShaderNodeValue"), sh.node("ShaderNodeValue")
    lo.label, hi.label = "foam_lo", "foam_hi"
    lo.outputs[0].default_value, hi.outputs[0].default_value = 1e3, 1e3 + 1   # 보정 전: 거품 없음
    z = X.out(X.new("ShaderNodeTexCoord"), "Object").z
    n, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object"), scale=0.8, detail=8.0)
    crest = X.map_range(z + (n - 0.5) * 0.4 * (X.out(hi, 0) - X.out(lo, 0)), X.out(lo, 0), X.out(hi, 0))
    streak, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object") * (1.0, 4.0, 1.0), scale=3.0, detail=4.0)
    foam = crest * X.smoothstep(0.35, 0.6, streak + crest * 0.3)
    fb = sh.bsdf((0.9, 0.93, 0.95), 0.5, Subsurface=0.3)
    mix = sh.node("ShaderNodeMixShader")
    X.link(foam, mix, "Fac")
    sh.links.new(b.outputs[0], mix.inputs[1])
    sh.links.new(fb.outputs[0], mix.inputs[2])
    return sh.output(mix)


def whitecap_fraction(U: float) -> float:
    """Monahan & O'Muircheartaigh(1980): 해면 백파 피복률 (0~1)."""
    return min(1.0, 3.84e-6 * max(U, 0.0) ** 3.41)


def calibrate_whitecaps(ocean_obj, U: float | None = None, frame: int | None = None) -> dict:
    """평가된 파고 분포에서 상위 W 구간이 거품이 되도록 셰이더 임계값 설정."""
    sc = scene()
    m = next(m for m in ocean_obj.modifiers if m.type == "OCEAN")
    U = m.wind_velocity if U is None else U
    W = whitecap_fraction(U)
    cur = sc.frame_current
    sc.frame_set(frame if frame is not None else (sc.frame_start + sc.frame_end) // 2)
    dg = bpy.context.evaluated_depsgraph_get()
    me = ocean_obj.evaluated_get(dg).to_mesh()
    zs = sorted(v.co.z for v in me.vertices)
    ocean_obj.evaluated_get(dg).to_mesh_clear()
    sc.frame_set(cur)
    n = len(zs)
    q = lambda p: zs[min(n - 1, max(0, int(p * n)))]
    hi_v = q(1.0 - W * 0.3) if W > 0 else zs[-1] + 1
    lo_v = q(1.0 - W) if W > 0 else zs[-1] + 0.5
    for mat in ocean_obj.data.materials:
        if mat and mat.node_tree:
            for nd in mat.node_tree.nodes:
                if nd.label == "foam_lo":
                    nd.outputs[0].default_value = lo_v
                elif nd.label == "foam_hi":
                    nd.outputs[0].default_value = max(hi_v, lo_v + 1e-3)
    info = {"wind_mps": round(U, 2), "whitecap_fraction": round(W, 4), "z_lo": round(lo_v, 3), "z_hi": round(hi_v, 3)}
    ocean_obj["bforge_whitecaps"] = info
    return info


# ================================================================ 4) Mantaflow liquid
def liquid(domain_size=(4, 2, 2), domain_loc: Vec3 = (0, 0, 1), inflow=None, inflow_velocity: Vec3 = (2, 0, 0),
           initial=None, obstacles: Sequence = (), resolution=96, spray=True, foam=True, bubbles=False,
           cache_dir: str | None = None, viscosity: float | None = None):
    """Mantaflow FLIP 액체. inflow(연속 유입 메쉬) / initial(초기 물 덩어리 메쉬) / obstacles(장애물).

    viscosity: Pa·s (물 0.001, 꿀 ~10). 베이크: fx.bake_fluid(domain). pip bpy 5.3 은 Mantaflow 미동작.
    """
    import os
    from .geo import cube
    dom = cube("LiquidDomain", size=domain_size, loc=domain_loc)
    fm = dom.modifiers.new("Fluid", "FLUID")
    fm.fluid_type = "DOMAIN"
    ds = fm.domain_settings
    ds.domain_type = "LIQUID"
    ds.resolution_max = resolution
    ds.use_mesh = True
    ds.use_spray_particles, ds.use_foam_particles, ds.use_bubble_particles = spray, foam, bubbles
    if viscosity is not None and hasattr(ds, "use_viscosity"):
        ds.use_viscosity = True
        ds.viscosity_value = viscosity / 0.001 * 0.05
    ds.cache_type = "ALL"
    sc = scene()
    ds.cache_frame_start, ds.cache_frame_end = sc.frame_start, sc.frame_end
    ds.cache_directory = cache_dir or os.path.join(bpy.app.tempdir or "/tmp", "bforge_liquid")
    for src, behavior in ((inflow, "INFLOW"), (initial, "GEOMETRY")):
        if src is None:
            continue
        m = src.modifiers.new("Fluid", "FLUID")
        m.fluid_type = "FLOW"
        fs = m.flow_settings
        fs.flow_type, fs.flow_behavior = "LIQUID", behavior
        fs.use_initial_velocity = True
        fs.velocity_coord = inflow_velocity
        src.hide_render = True
    for ob in obstacles:
        m = ob.modifiers.new("Fluid", "FLUID")
        m.fluid_type = "EFFECTOR"
        m.effector_settings.effector_type = "COLLISION"
    dom.data.materials.append(deep_material("LiquidMat"))
    return dom
