"""연소 과학 기반 불: 연료 화학·불꽃 반응 색·화염 높이·맥동·바람 기울기·확산(산불/번짐).

과학 모델 (실험식, SI 단위)
- 화염 높이  Heskestad:  L = 0.235·Q^(2/5) − 1.02·D        (Q kW, D m)
- 맥동(puffing) 주파수:   f ≈ 1.5 / √D  Hz                   (풀 화재 실측 상관식)
- 바람 기울기:           tanθ ≈ U / √(g·D)  (Froude 기반, 최대 75°)
- 색: 그을음 입자 흑체복사(Blackbody T) + 화학발광(CH*·C2 청색 기저부) + 첨가 금속 원자 방출선(불꽃 반응)
- 확산 속도 Rothermel 형태:  R = R0 · (1 + φw + φs) · ηM
    φw = C·U^B·cos⁺(바람-진행 각)   φs = 5.275·tan²(경사)·[오르막]   ηM = 1 − 2.59r + 5.11r² − 3.52r³, r = M/Mx
  메쉬 정점 그래프에서 Dijkstra (방향별 이방성 속도) → 정점별 점화 시각 ignite_t
- 연소 단계(burn = (t−ignite_t)/체류시간): 예열(갈변) → 화염 → 잉걸(800K 적열, Draper point 798K) → 탄화 → 재
"""
from __future__ import annotations

import heapq
import math
from typing import Sequence

import bpy
from mathutils import Vector

from .core import Vec3, scene
from .mat import Shader, rgba
from .nodes import NodeExpr

# 연료 물성: T=그을음 휘염 온도(K), soot=휘염 밝기(0 투명~1 강한 황색), blue=청색 기저부 비중,
# hrrpua=단위면적 열방출률(kW/m²), smoke=(색, 밀도), R0=무풍 평지 확산속도(m/s), tau=화염 체류시간(s),
# ember=잉걸 지속(τ 배수), chi_r=복사 분율
FUELS: dict[str, dict] = {
    "wood":      dict(T=1400, soot=0.9, blue=0.08, hrrpua=600, smoke=((0.22, 0.21, 0.2), 0.6), R0=0.004, tau=60, ember=12.0, chi_r=0.35),
    "paper":     dict(T=1350, soot=0.8, blue=0.10, hrrpua=300, smoke=((0.5, 0.48, 0.45), 0.4), R0=0.01, tau=8, ember=1.5, chi_r=0.3),
    "grass":     dict(T=1300, soot=0.85, blue=0.05, hrrpua=400, smoke=((0.55, 0.52, 0.46), 0.5), R0=0.03, tau=12, ember=1.8, chi_r=0.3),
    "gasoline":  dict(T=1400, soot=1.0, blue=0.03, hrrpua=2400, smoke=((0.03, 0.03, 0.03), 1.6), R0=0.8, tau=40, ember=1.2, chi_r=0.4),
    "diesel":    dict(T=1350, soot=1.0, blue=0.02, hrrpua=1800, smoke=((0.02, 0.02, 0.02), 1.8), R0=0.05, tau=60, ember=1.5, chi_r=0.4),
    "ethanol":   dict(T=1650, soot=0.06, blue=0.9, hrrpua=600, smoke=((0.6, 0.6, 0.6), 0.0), R0=0.3, tau=30, ember=1.0, chi_r=0.2),
    "methanol":  dict(T=1700, soot=0.0, blue=0.7, hrrpua=500, smoke=((0.6, 0.6, 0.6), 0.0), R0=0.3, tau=30, ember=1.0, chi_r=0.15),
    "methane":   dict(T=2200, soot=0.0, blue=1.0, hrrpua=1500, smoke=((0.6, 0.6, 0.6), 0.0), R0=1.0, tau=999, ember=1.0, chi_r=0.15),
    "propane":   dict(T=2100, soot=0.25, blue=0.85, hrrpua=1500, smoke=((0.5, 0.5, 0.5), 0.05), R0=1.0, tau=999, ember=1.0, chi_r=0.25),
    "hydrogen":  dict(T=2400, soot=0.0, blue=0.25, hrrpua=1500, smoke=((0.6, 0.6, 0.6), 0.0), R0=2.0, tau=999, ember=1.0, chi_r=0.1),
    "candle":    dict(T=1400, soot=0.75, blue=0.25, hrrpua=0, smoke=((0.15, 0.15, 0.15), 0.05), R0=0.0, tau=999, ember=1.0, chi_r=0.3),
    "magnesium": dict(T=3100, soot=1.0, blue=0.0, hrrpua=3000, smoke=((0.95, 0.95, 0.95), 0.8), R0=0.01, tau=20, ember=4.0, chi_r=0.5),
}

# 불꽃 반응(원자 방출선) 지배색 — sRGB
ADDITIVES: dict[str, str] = {
    "sodium": "#ffb400",      # Na 589 nm 황색 D선 (미량에도 지배적)
    "lithium": "#e8002a",     # Li 671 nm 진홍
    "strontium": "#ff1530",   # Sr 적색
    "calcium": "#ff6a10",     # Ca 주황-적
    "copper": "#16d0b0",      # CuCl 청록
    "boron": "#3cff3c",       # 붕산 녹색
    "barium": "#b8ff50",      # Ba 연두
    "potassium": "#c39bff",   # K 연보라 (766/404 nm)
    "cesium": "#7060ff",      # Cs 청자
    "rubidium": "#c4106a",    # Rb 적자
}


def flame_height(Q_kw: float, D: float) -> float:
    return max(0.05, 0.235 * Q_kw ** 0.4 - 1.02 * D)


def puff_hz(D: float) -> float:
    return 1.5 / math.sqrt(max(D, 0.01))


def wind_tilt(U: float, D: float) -> float:
    """화염 기울기 (rad)."""
    return min(math.radians(75), math.atan(U / math.sqrt(9.81 * max(D, 0.01))))


def scene_wind() -> tuple[Vector, float]:
    """wind.setup() 이 저장한 씬 바람 (방향 단위벡터, 속도 m/s). 없으면 무풍."""
    w = scene().get("bforge_wind")
    if not w:
        return Vector((0, 0, 0)), 0.0
    return Vector(w["dir"]), float(w["speed"])


# ================================================================ flame volume
def _flame_material(name, fuel, additive=None, additive_amount=0.7, height=1.0, D=0.5, strength=1.0,
                    tilt_vec=(0.0, 0.0), turbulence=2.5, rise=0.6, smoke_scale=1.0):
    """Generated(0~1) 좌표 기반 화염 볼륨 셰이더. tilt_vec: 도메인 높이당 xy 이동 (Generated 단위)."""
    F = FUELS[fuel]
    sh = Shader(name)
    X = NodeExpr(sh.tree)
    tc = sh.node("ShaderNodeTexCoord")
    g = X.out(tc, "Generated")
    obj_co = X.out(tc, "Object")
    fps = scene().render.fps
    tnode = sh.node("ShaderNodeValue")
    tnode.label = "time_s"
    drv = tnode.outputs[0].driver_add("default_value")
    drv.driver.expression = f"frame/{fps}"
    t = X.out(tnode, 0)

    z = g.z
    # 바람 전단: 높이에 비례해 하류로 이동 (곡선형: z^1.3)
    shear = z ** 1.3
    cx = g.x - 0.5 - shear * tilt_vec[0]
    cy = g.y - 0.5 - shear * tilt_vec[1]
    rad = (cx * cx + cy * cy).sqrt() * 2.0
    # 맥동: 화염 끝 높이가 f 로 진동 (puffing)
    f = puff_hz(D)
    puff = (t * (2 * math.pi * f)).sin() * 0.12 + 1.0
    zn = z / puff
    cone = (1.0 - zn).max(0.0) ** 0.65
    base = (z * 10.0).min(1.0)
    shape = ((cone * base - rad) * 3.0).clamp(0.0, 1.0)
    # 상승 난류: 부력 상승 속도(√(gL))로 노이즈를 위로 이동
    up = math.sqrt(9.81 * height) * rise
    flow = X.vec(0.0, 0.0, t * (-up))
    # 난류 크기는 화염 높이에 비례 (촛불 mm 스케일 ~ 화재 m 스케일 자기상사)
    ts = turbulence / max(height, 0.03)
    co_s = obj_co * ts
    flow = flow * ts
    n1, _ = X.noise(co_s + flow, scale=1.4, detail=8.0, roughness=0.6, w=t * 0.6)
    n2, _ = X.noise(co_s * 2.7 + flow * 1.6, scale=1.0, detail=4.0, w=t * 1.1)
    turb = n1 * 0.7 + n2 * 0.3
    heat = X.map_range(shape * turb, 0.22, 0.62)            # 0~1 반응 강도
    # 그을음 휘염: 흑체 T × heat (위로 갈수록 냉각)
    T = (heat * (1.0 - z * 0.35)) * F["T"] + 500.0
    soot_col = X.blackbody(T)
    soot_I = heat * heat * (F["soot"] * 40.0 * strength)
    # 청색 화학발광(CH*, C2): 기저부(z<0.25)에서 강함
    blue_zone = X.smoothstep(0.3, 0.02, z) * shape
    blue_I = blue_zone * (F["blue"] * 12.0 * strength)
    col = soot_col * soot_I + X.vec(0.12, 0.25, 1.0) * blue_I
    if additive:
        lc = rgba(ADDITIVES[additive])
        line_I = heat * (additive_amount * 25.0 * strength)
        col = col * (1.0 - additive_amount * 0.85) + X.vec(lc[0], lc[1], lc[2]) * line_I
    em_str = col.length()
    em_col = col / em_str.max(1e-4)
    # 연기: 화염 위 (z>0.55) 그을음 많은 연료일수록 진함
    smoke_col, smoke_den = F["smoke"]
    top = X.smoothstep(0.45, 0.85, z)
    n3, _ = X.noise(co_s * 0.6 + flow * 0.5, scale=1.0, detail=5.0, w=t * 0.3)
    smoke = top * X.smoothstep(0.45, 0.75, n3) * ((1.0 - rad * 0.8).clamp(0.0, 1.0)) * (smoke_den * smoke_scale)
    vol = sh.node("ShaderNodeVolumePrincipled")
    X.link(X.vec(*smoke_col[:3]), vol, "Color")
    X.link(smoke + heat * 0.02, vol, "Density")
    X.link(em_col, vol, "Emission Color")
    X.link(em_str, vol, "Emission Strength")
    sh.links.new(vol.outputs[0], sh.out.inputs["Volume"])
    return sh.mat


def flame(name="Flame", loc: Vec3 = (0, 0, 0), diameter=0.5, fuel="wood", Q_kw: float | None = None,
          additive: str | None = None, additive_amount=0.7, wind: Vec3 | str | None = "scene",
          strength=1.0, light=True, smoke=1.0):
    """과학 기반 화염 (볼륨 + 동기화 광원).

    diameter : 연료면 직경 D (m)       Q_kw : 열방출률 (없으면 연료 HRRPUA × 면적)
    additive : 불꽃 반응 금속 (sodium/copper/lithium/strontium/potassium/boron/...)
    wind     : 'scene'(wind.setup 값) | (vx,vy,vz) m/s | None
    반환: {'domain','light','height','Q_kw','puff_hz','tilt_deg'}
    """
    from .anim import noise
    from .geo import cube
    from .light import add as add_light, kelvin
    F = FUELS[fuel]
    D = diameter
    area = math.pi * D * D / 4
    Q = Q_kw if Q_kw is not None else max(0.05, F["hrrpua"] * area)
    L = flame_height(Q, D) if fuel != "candle" else 0.04 + 0.6 * D
    if wind == "scene":
        wdir, U = scene_wind()
    elif wind is None:
        wdir, U = Vector((0, 0, 0)), 0.0
    else:
        wv = Vector(wind)
        U = wv.length
        wdir = wv.normalized() if U else Vector()
    th = wind_tilt(U, D) if U else 0.0
    lean = math.tan(th) * L                                  # 화염 끝 수평 이동 (m)
    W = D * 1.15 + abs(lean) * 1.1
    H = L * 1.35 + 0.1
    off = wdir * (lean * 0.5)
    dom = cube(name, size=(W + abs(lean * wdir.x), W + abs(lean * wdir.y), H),
               loc=(loc[0] + off.x, loc[1] + off.y, loc[2] + H / 2))
    # Generated 좌표 단위로 기울기 환산
    sx = W + abs(lean * wdir.x)
    sy = W + abs(lean * wdir.y)
    tilt_vec = ((wdir.x * lean) / sx, (wdir.y * lean) / sy)
    # 도메인 중심이 하류로 이동했으므로 바닥 중심을 상류로 되돌림 → 셰이더 기준점 보정
    m = _flame_material(f"{name}_Mat", fuel, additive, additive_amount, L, D, strength,
                        tilt_vec, rise=0.5, smoke_scale=smoke)
    _shift_base(m, (off.x / sx, off.y / sy))
    dom.data.materials.append(m)
    lamp = None
    if light:
        T_light = min(F["T"], 2000) if F["soot"] > 0.3 else 2400
        power = F["chi_r"] * Q * 1000 * 0.004 * strength           # 복사 출력 → Blender W (보정 계수 0.004)
        lamp = add_light("POINT", f"{name}_Light", (loc[0] + wdir.x * lean * .4, loc[1] + wdir.y * lean * .4,
                                                   loc[2] + L * 0.35), power, kelvin(T_light),
                         size=max(0.05, D * 0.5))
        if additive:
            c0 = Vector(kelvin(T_light))
            lc = Vector(rgba(ADDITIVES[additive])[:3])
            lamp.data.color = tuple(c0.lerp(lc, additive_amount * 0.8))
        noise(lamp.data, "energy", strength=power * 0.25, scale=fps_to_frames(puff_hz(D)))
    info = {"domain": dom, "light": lamp, "height": round(L, 3), "Q_kw": round(Q, 2),
            "puff_hz": round(puff_hz(D), 2), "tilt_deg": round(math.degrees(th), 1)}
    dom["bforge_flame"] = {k: v for k, v in info.items() if not isinstance(v, bpy.types.ID) and v is not None}
    return info


def fps_to_frames(hz: float) -> float:
    return scene().render.fps / max(hz, 0.01)


def _shift_base(mat, shift_xy):
    """Generated 좌표 x,y 에 상수 오프셋 (도메인 중심 이동 보정)."""
    nt = mat.node_tree
    tc = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeTexCoord")
    links = [l for l in nt.links if l.from_node == tc and l.from_socket.name == "Generated"]
    add = nt.nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    add.inputs[1].default_value = (shift_xy[0], shift_xy[1], 0.0)
    nt.links.new(tc.outputs["Generated"], add.inputs[0])
    for l in links:
        to = l.to_socket
        nt.links.remove(l)
        nt.links.new(add.outputs[0], to)


# ================================================================ spread
def _moisture_damping(M: float, Mx: float = 0.25) -> float:
    r = min(1.0, M / Mx)
    return max(0.0, 1 - 2.59 * r + 5.11 * r * r - 3.52 * r ** 3)


def compute_spread(obj, ignition: Sequence[Vec3], fuel="grass", moisture=0.06, wind: Vec3 | str | None = "scene",
                   C=0.6, B=1.4, time_scale=1.0, start_frame=1) -> dict:
    """정점별 점화 시각(ignite_t, 초) 계산 → 메쉬 속성 저장.

    time_scale>1 이면 연출용 가속 (실제 시간 ÷ time_scale). 결과는 Scene Time(초) 기준.
    """
    F = FUELS[fuel]
    if wind == "scene":
        wdir, U = scene_wind()
    elif wind is None:
        wdir, U = Vector(), 0.0
    else:
        wv = Vector(wind)
        U, wdir = wv.length, (wv.normalized() if wv.length else Vector())
    eta = _moisture_damping(moisture)
    if eta <= 0:
        raise ValueError(f"moisture {moisture} ≥ 소화 수분(0.25): 불이 번지지 않음")
    mw = obj.matrix_world
    me = obj.data
    co = [mw @ v.co for v in me.vertices]
    adj: list[list[int]] = [[] for _ in co]
    for e in me.edges:
        a, b = e.vertices
        adj[a].append(b)
        adj[b].append(a)
    # 대각선 이웃 추가 (사각 격자 이방성 오차 감소)
    for p in me.polygons:
        vs = list(p.vertices)
        for i in range(len(vs)):
            for j in range(i + 2, len(vs)):
                if not (i == 0 and j == len(vs) - 1):
                    adj[vs[i]].append(vs[j])
                    adj[vs[j]].append(vs[i])
    phi_w0 = C * U ** B if U else 0.0

    def rate(a: Vector, b: Vector) -> float:
        dvec = b - a
        horiz = Vector((dvec.x, dvec.y, 0))
        hl = horiz.length
        cos_w = (horiz.normalized().dot(Vector((wdir.x, wdir.y, 0)).normalized()) if hl > 1e-9 and U else 0.0)
        phi_w = phi_w0 * max(0.0, cos_w) ** 1.5
        slope = dvec.z / max(hl, 1e-6)
        phi_s = 5.275 * slope * slope if slope > 0 else 0.0
        back = 1.0 / (1.0 + 0.4 * phi_w0 * max(0.0, -cos_w)) if U else 1.0   # 역풍(backing) 감속
        return F["R0"] * (1 + phi_w + phi_s) * eta * back

    INF = float("inf")
    tt = [INF] * len(co)
    pq = []
    for p in ignition:
        pv = Vector(p)
        i = min(range(len(co)), key=lambda k: (co[k] - pv).length_squared)
        tt[i] = 0.0
        heapq.heappush(pq, (0.0, i))
    while pq:
        t, i = heapq.heappop(pq)
        if t > tt[i]:
            continue
        for j in adj[i]:
            r = rate(co[i], co[j])
            if r <= 0:
                continue
            nt = t + (co[j] - co[i]).length / r
            if nt < tt[j]:
                tt[j] = nt
                heapq.heappush(pq, (nt, j))
    t0 = start_frame / scene().render.fps
    vals = [(x / time_scale + t0) if x < INF else 1e9 for x in tt]
    attr = me.attributes.get("ignite_t") or me.attributes.new("ignite_t", "FLOAT", "POINT")
    attr.data.foreach_set("value", vals)
    finite = [v for v in vals if v < 1e8]
    info = {"fuel": fuel, "R0": F["R0"], "eta_M": round(eta, 3), "phi_w": round(phi_w0, 2),
            "head_rate_mps": round(F["R0"] * (1 + phi_w0) * eta, 4),
            "burn_time_s": round((max(finite) - t0) if finite else 0, 2), "reached": len(finite), "total": len(vals),
            "tau_s": F["tau"] / time_scale}
    obj["bforge_spread"] = info
    return info


def spread(surface, ignition: Sequence[Vec3], fuel="grass", moisture=0.06, wind: Vec3 | str | None = "scene",
           time_scale=20.0, start_frame=1, flame_scale=1.0, voxel=0.06, char=True, light=True, smoke=True):
    """표면 화재 확산: 점화 시각 계산 → 연소 상태 GN → 화염/연기 볼륨 전선 → 탄화 셰이더 → 추적 광원.

    surface   : 연료 표면 메쉬 (지형/바닥/천). 해상도 0.05~0.2m 권장
    time_scale: 실제 확산이 느리므로 연출 가속 (20 = 20배속)
    반환: compute_spread 정보 + {'front': 화염 오브젝트, 'light': 광원}
    """
    info = compute_spread(surface, ignition, fuel, moisture, wind, time_scale=time_scale, start_frame=start_frame)
    tau = info["tau_s"]
    F = FUELS[fuel]
    _burn_gn(surface, tau)
    if char:
        _char_shader(surface, F.get("ember", 3.0))
    # 화염 전선 깊이 ≈ 확산속도 × 실제 체류시간 (Heskestad 의 D 로 사용)
    depth = max(0.3, min(3.0, info["head_rate_mps"] * F["tau"]))
    info["flame_depth_m"] = round(depth, 2)
    front = _front_object(surface, fuel, tau, flame_scale, voxel, wind, smoke, depth)
    lamp = _front_light(surface, fuel, tau, start_frame) if light else None
    info.update({"front": front.name, "light": lamp.name if lamp else None})
    return info


def _burn_gn(surface, tau):
    """burn = (t − ignite_t)/τ  저장 (<0 미연소, 0~1 화염, 1~3 잉걸, >3 재)."""
    from .garment import _named, _seconds, _store
    from .geo import GN
    g = GN("BurnState")
    X = NodeExpr(g.tree)
    ig, _ = _named(X, "ignite_t")
    burn = (_seconds(X) - ig) / tau
    cur = _store(g, X, g.input.outputs["Geometry"], "burn", burn)
    g.tree.links.new(cur, g.output.inputs["Geometry"])
    return g.attach(surface, "BurnState")


def _char_shader(surface, ember_end=3.0):
    """기존 재질을 연소 단계별로 래핑: 예열 갈변 → 화염부 → 잉걸(적열·균열) → 탄화 → 회백색 재."""
    if not surface.data.materials:
        from .mat import ground
        surface.data.materials.append(ground("Fuel"))
    for m in [m for m in surface.data.materials if m]:
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        src = out.inputs["Surface"].links[0].from_socket
        X = NodeExpr(nt, 1400, 600)
        a = X.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="burn")
        b = X.out(a, "Fac")
        n, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object"), scale=18.0, detail=6.0)
        bn = b + (n - 0.5) * 0.4
        scorch = X.smoothstep(-0.35, 0.0, bn)                       # 예열 갈변
        charred = X.smoothstep(0.2, 1.2, bn)
        ash_n, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object"), scale=7.0, detail=4.0)
        ash = X.smoothstep(3.0, 6.0, bn) * X.smoothstep(0.45, 0.7, ash_n) * 0.7   # 완전연소 부분만 회백색
        ember = X.smoothstep(0.3, 0.9, bn) * X.smoothstep(ember_end, ember_end * 0.5, bn)
        crack, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object"), scale=60.0, detail=2.0)
        ember = ember * X.smoothstep(0.52, 0.62, crack)              # 균열 사이 점점이만 적열
        char_c = X.vec(0.02, 0.018, 0.015) * (1.0 - ash) + X.vec(0.30, 0.29, 0.28) * ash
        brown = X.vec(0.18, 0.09, 0.03)
        bs = X.new("ShaderNodeBsdfPrincipled")
        X.link(brown * (scorch - charred).clamp() + char_c * charred, bs, "Base Color")
        X.link(0.95, bs, "Roughness")
        # 잉걸: 900K 흑체 (Draper point 798K 이상 가시 적열), 시간에 따라 냉각
        ek = X.blackbody(1100.0 - X.smoothstep(0.3, 3.0, bn) * 300.0)
        X.link(ek, bs, "Emission Color")
        X.link(ember * 0.8, bs, "Emission Strength")
        mix = X.new("ShaderNodeMixShader")
        X.link(scorch.max(ember), mix, "Fac")
        nt.links.new(src, mix.inputs[1])
        nt.links.new(bs.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])


def _front_object(surface, fuel, tau, flame_scale, voxel, wind, smoke, depth=0.3):
    """연소 중 정점 → 화염 원뿔(높이 L, 맥동) → 바람 기울기·난류 → Mesh to Volume → 노이즈로 화염 혀."""
    from .geo import GN
    from .core import new_object
    F = FUELS[fuel]
    if wind == "scene":
        wdir, U = scene_wind()
    elif wind is None:
        wdir, U = Vector(), 0.0
    else:
        wv = Vector(wind)
        U, wdir = wv.length, (wv.normalized() if wv.length else Vector())
    # 국소 화염: 셀 직경 ~ 0.3m 기준 화염 높이
    cell_D = depth
    Q = F["hrrpua"] * math.pi * cell_D ** 2 / 4
    L = max(0.3, flame_height(Q, cell_D)) * flame_scale
    tilt = math.tan(wind_tilt(U, cell_D)) if U else 0.0
    me = bpy.data.meshes.new("FireFront")
    obj = new_object("FireFront", me)
    g = GN("FireFrontGN")
    X = NodeExpr(g.tree)
    oi = X.new("GeometryNodeObjectInfo", transform_space="RELATIVE")
    oi.inputs["Object"].default_value = surface
    burn_n = X.new("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    burn_n.inputs["Name"].default_value = "burn"
    burn = X.out(burn_n, "Attribute")
    flaming = (burn > 0.0) * (burn < 1.0)
    pts = X.new("GeometryNodeMeshToPoints", mode="VERTICES")
    g.tree.links.new(oi.outputs["Geometry"], pts.inputs["Mesh"])
    X.link(flaming, pts, "Selection")
    # 화염 세기: 착화 직후 성장 → 정점 → 감쇠  (4u(1−u) 형태)
    intensity = (burn * (1.0 - burn) * 4.0).clamp(0.05, 1.0)
    tsec = X.out(X.new("GeometryNodeInputSceneTime"), "Seconds")
    # 연소 정점마다 화염 원뿔 (밑면 반경 ~0.18L, 높이 L) — 정점별 무작위 위상의 맥동(f=1.5/√D)으로 높이 변화
    cone = X.new("GeometryNodeMeshCone")
    cone.inputs["Vertices"].default_value = 8
    cone.inputs["Side Segments"].default_value = 6
    cone.inputs["Radius Top"].default_value = 0.0
    cone.inputs["Radius Bottom"].default_value = L * 0.18
    cone.inputs["Depth"].default_value = L
    lift = X.new("GeometryNodeTransform")
    g.tree.links.new(cone.outputs["Mesh"], lift.inputs["Geometry"])
    lift.inputs["Translation"].default_value = (0, 0, L / 2)
    cpos = X.out(X.new("GeometryNodeInputPosition"), "Position")
    st_h = X.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    g.tree.links.new(lift.outputs["Geometry"], st_h.inputs["Geometry"])
    st_h.inputs["Name"].default_value = "h01"
    X.link(cpos.z * (1.0 / L), st_h, "Value")
    rnd = X.new("FunctionNodeRandomValue", data_type="FLOAT")
    X.link(X.out(X.new("GeometryNodeInputIndex"), "Index"), rnd, "ID")
    rv = X.out(rnd, "Value")
    puff = ((tsec * (2 * math.pi * puff_hz(cell_D)) + rv * 6.283).sin() * 0.22 + 0.85) * (rv * 0.5 + 0.75)
    inst = X.new("GeometryNodeInstanceOnPoints")
    g.tree.links.new(pts.outputs["Points"], inst.inputs["Points"])
    g.tree.links.new(st_h.outputs["Geometry"], inst.inputs["Instance"])
    w_s = intensity * 0.3 + 0.7
    X.link(X.vec(w_s, w_s, intensity * puff), inst, "Scale")
    real = X.new("GeometryNodeRealizeInstances")
    g.tree.links.new(inst.outputs["Instances"], real.inputs["Geometry"])
    # 바람 기울기 + 높이^1.5 비례 난류 (바닥은 연료면에 고정)
    h_n = X.new("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    h_n.inputs["Name"].default_value = "h01"
    hgt = X.out(h_n, "Attribute")
    pos = X.out(X.new("GeometryNodeInputPosition"), "Position")
    _nz, ncol = X.noise(pos * (2.0 / L) + X.vec(0.0, 0.0, tsec * (-math.sqrt(9.81 * L) / L)), scale=1.0,
                        detail=3.0, w=tsec * 0.8)
    turb = (ncol - X.vec(0.5, 0.5, 0.5)) * ((hgt ** 1.5) * L * 0.6)
    lean = X.vec(wdir.x * tilt * L, wdir.y * tilt * L, 0.0) * (hgt ** 1.3)
    sp = X.new("GeometryNodeSetPosition")
    g.tree.links.new(real.outputs["Geometry"], sp.inputs["Geometry"])
    X.link(turb + lean, sp, "Offset")
    vol = X.new("GeometryNodeMeshToVolume")
    g.tree.links.new(sp.outputs["Geometry"], vol.inputs["Mesh"])
    if "Resolution Mode" in vol.inputs:
        vol.inputs["Resolution Mode"].default_value = "Size"
    X.link(voxel, vol, "Voxel Size")
    X.link(1.0, vol, "Density")
    fm = X.new("GeometryNodeSetMaterial")
    g.tree.links.new(vol.outputs["Volume"], fm.inputs["Geometry"])
    fm.inputs["Material"].default_value = _front_material(fuel, L)
    # Join Geometry 는 볼륨 여러 개를 합치지 못함(결과 소실) → 각 볼륨을 인스턴스로 묶음
    join = X.new("GeometryNodeGeometryToInstance")
    g.tree.links.new(fm.outputs["Geometry"], join.inputs["Geometry"])
    if smoke and F["smoke"][1] > 0:
        sm_off = X.new("GeometryNodeSetPosition")
        g.tree.links.new(pts.outputs["Points"], sm_off.inputs["Geometry"])
        X.link(X.vec(wdir.x * L * 1.2 * (tilt + 0.3), wdir.y * L * 1.2 * (tilt + 0.3), L * 1.1), sm_off, "Offset")
        sv = X.new("GeometryNodePointsToVolume")
        g.tree.links.new(sm_off.outputs["Geometry"], sv.inputs["Points"])
        if "Resolution Mode" in sv.inputs:
            sv.inputs["Resolution Mode"].default_value = "Size"
        X.link(voxel * 2, sv, "Voxel Size")
        X.link(L * 0.35, sv, "Radius")
        X.link(1.0, sv, "Density")
        smat = X.new("GeometryNodeSetMaterial")
        g.tree.links.new(sv.outputs["Volume"], smat.inputs["Geometry"])
        smat.inputs["Material"].default_value = _smoke_material(fuel)
        g.tree.links.new(smat.outputs["Geometry"], join.inputs["Geometry"])
    g.tree.links.new(join.outputs["Instances"], g.output.inputs["Geometry"])
    g.attach(obj, "FireFront")
    return obj


def _front_material(fuel, L=1.0):
    """화염 원뿔 볼륨을 상승 노이즈로 깎아 혀(tongue) 형태 + 흑체색 (노이즈 크기 ∝ 화염 높이)."""
    F = FUELS[fuel]
    sh = Shader(f"FireFront_{fuel}")
    X = NodeExpr(sh.tree)
    fps = scene().render.fps
    tn = sh.node("ShaderNodeValue")
    tn.outputs[0].driver_add("default_value").driver.expression = f"frame/{fps}"
    t = X.out(tn, 0)
    a = X.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="density")
    den = X.out(a, "Fac")
    co = X.out(X.new("ShaderNodeTexCoord"), "Object")
    up = math.sqrt(9.81 * L)                                  # 부력 상승 속도 √(gL)
    n, _ = X.noise(co * (2.5 / L) + X.vec(0.0, 0.0, t * (-up * 2.5 / L)), scale=1.0, detail=6.0,
                   roughness=0.6, w=t * 0.7)
    tongue = X.smoothstep(0.42, 0.62, n * 0.9 + den * 0.15)
    heat = X.smoothstep(0.05, 1.0, den) * tongue
    T = heat * (F["T"] + 300.0 - 900.0) + 900.0              # 가장자리 ~900K(암적) → 중심 T+300
    col = X.blackbody(T)
    vol = sh.node("ShaderNodeVolumePrincipled")
    X.link(X.vec(0.05, 0.05, 0.05), vol, "Color")
    X.link(den * tongue * 0.12, vol, "Density")
    X.link(col, vol, "Emission Color")
    # 코어는 카메라에서 포화(황백)될 만큼 밝게 — 실제 화염 사진의 노출 특성
    X.link(heat * heat * (F["soot"] * 18.0 + 2.0), vol, "Emission Strength")
    sh.links.new(vol.outputs[0], sh.out.inputs["Volume"])
    return sh.mat


def _smoke_material(fuel):
    col, den = FUELS[fuel]["smoke"]
    sh = Shader(f"Smoke_{fuel}")
    X = NodeExpr(sh.tree)
    a = X.new("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="density")
    d = X.out(a, "Fac")
    n, _ = X.noise(X.out(X.new("ShaderNodeTexCoord"), "Object"), scale=2.0, detail=6.0)
    vol = sh.node("ShaderNodeVolumePrincipled")
    X.link(X.vec(*col[:3]), vol, "Color")
    X.link(d * X.smoothstep(0.35, 0.7, n) * (den * 1.2), vol, "Density")
    X.link(0.3, vol, "Anisotropy")
    sh.links.new(vol.outputs[0], sh.out.inputs["Volume"])
    return sh.mat


def _front_light(surface, fuel, tau, start_frame):
    """연소 중 정점의 중심/개수 → 광원 위치·세기 키 (불 전선을 따라 이동)."""
    from .light import add as add_light, kelvin
    sc = scene()
    fps = sc.render.fps
    F = FUELS[fuel]
    me = surface.data
    ig = [d.value for d in me.attributes["ignite_t"].data]
    mw = surface.matrix_world
    co = [mw @ v.co for v in me.vertices]
    area_per_v = sum(p.area for p in me.polygons) / max(1, len(me.vertices))
    # 화염 광원 색: 화염 전체 복사의 유효 색온도 ~1800K (사진 기준 주황빛)
    lamp = add_light("POINT", "FireFrontLight", tuple(co[0]), 0.0, kelvin(1800), size=1.0)
    step = max(1, fps // 8)
    for f in range(sc.frame_start, sc.frame_end + 1, step):
        t = f / fps
        burning = [c for c, s in zip(co, ig) if 0 <= (t - s) / tau <= 1]
        if burning:
            cen = sum(burning, Vector()) / len(burning)
            # 복사출력(W) × 보정 0.0004 (Blender 노출 기준), 넓은 전선은 광원 크기로 부드럽게
            power = min(6000.0, F["chi_r"] * F["hrrpua"] * area_per_v * len(burning) * 1000 * 0.0001)
            lamp.location = cen + Vector((0, 0, 1.5))
            lamp.data.shadow_soft_size = max(0.3, (max((c - cen).length for c in burning)) * 0.5)
        else:
            power = 0.0
        lamp.data.energy = power
        lamp.keyframe_insert("location", frame=f)
        lamp.data.keyframe_insert("energy", frame=f)
        lamp.data.keyframe_insert("shadow_soft_size", frame=f)
    return lamp
