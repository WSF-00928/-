"""의상 물리 디테일: 원단 늘어남(stretch) 측정 · 찢어짐(tear) · 올 나감(run/ladder).

원리
- 휴지(rest) 형상: 착용 전 원단 형태를 정점 속성 `rest_pos` 로 저장 (모디파이어를 거쳐도 보간 전달).
- 늘어남: Geometry Nodes 에서 매 프레임 (변형 후 면적 / rest 면적) = 면적 연신비 → 속성 `stretch`.
  아마추어로 무릎을 굽히면 무릎 부위 stretch 가 실시간 증가 → 셰이더가 더 비치게 렌더.
- 찢어짐: rest 공간 기준 SDF 로 구멍(`tear`<0)과 올 나감 띠(`run`<0)를 시간 함수로 생성.
  · 구멍 반경  r(t) = r_max · (1 − e^{−(t−t0)/τ})  — 탄성 에너지 방출로 순간 확장 후 감속(recoil)
  · 니트 구멍은 웨일(wale, 세로) 방향으로 길쭉 (aspect)
  · 올 나감 길이 L(t) = min(L_max, v_run·(t−t0)), 주로 아래로 진행(down_bias)
  · 가장자리 불규칙(노이즈) + 말림(rolled edge) 변위 + 실제 메쉬 삭제(진짜 구멍)
- 셰이더 `mat.stocking(dynamic=True)` 가 stretch/tear/run/rest_pos 를 읽어 비침·올·실밥 표현.

사용
    garment.rest_tube(stock, ratio_bottom=.65, ratio_top=.55, length_ratio=.85)
    garment.stretch_fx(stock)                              # fit_garment/armature 뒤에 호출
    garment.tear(stock, at=(0.04,-0.06,0.45), frame=30, radius=.02, run_length=.25)
    mat.assign(stock, mat.stocking(denier=15, dynamic=True))
"""
from __future__ import annotations

import math
from typing import Sequence

import bpy
from mathutils import Vector

from .geo import GN
from .nodes import E, NodeExpr


# ================================================================ rest shape
def set_rest(obj, rest_fn) -> None:
    """rest_fn(local_co: Vector) -> Vector 로 휴지 형상 지정 (속성 rest_pos)."""
    me = obj.data
    attr = me.attributes.get("rest_pos") or me.attributes.new("rest_pos", "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set("vector", [c for v in me.vertices for c in rest_fn(v.co.copy())])


def rest_tube(obj, ratio_bottom=0.65, ratio_top=0.55, length_ratio=0.85, axis="Z", bins=48):
    """튜브형 의상(스타킹/타이츠/소매)의 착용 전 형태 — 경로를 따라 곧게 편 원통.

    실제 스타킹은 다리보다 훨씬 가늘고 테이퍼가 완만하게 짜여 있어
    허벅지(굵은 곳)가 발목보다 더 많이 늘어난다 → 허벅지가 더 비쳐 보이는 현상 재현.
    ratio_*: (착용 전 둘레 / 현재 메쉬 둘레) — 발목 0.6~0.7, 허벅지 0.5~0.6
    length_ratio: 길이 방향 착용 전 비율 (올려 신으며 늘어나는 양)

    geo.tube_along 으로 만든 메쉬는 정점별 경로 길이 'tube_s'·둘레각 'tube_theta' 속성이 있어
    (s, θ) → (r_rest(s)·cosθ, r_rest(s)·sinθ, s·length_ratio) 로 정확히 펼친다 (굽은 무릎에서도 링이 섞이지 않음).
    속성이 없는 일반 메쉬는 높이 구간 근사(_rest_tube_bins)를 사용.
    """
    me = obj.data
    if "tube_s" not in me.attributes or "tube_theta" not in me.attributes:
        return _rest_tube_bins(obj, ratio_bottom, ratio_top, length_ratio, axis, bins)
    S = [d.value for d in me.attributes["tube_s"].data]
    TH = [d.value for d in me.attributes["tube_theta"].data]
    R = [d.value for d in me.attributes["tube_r"].data] if "tube_r" in me.attributes else None
    total = max(max(S), 1e-6)
    n = len(S)
    order = sorted(range(n), key=S.__getitem__)
    m = max(1, n // 8)
    if R is not None:
        r_first = sum(R[k] for k in order[:m]) / m
        r_last = sum(R[k] for k in order[-m:]) / m
    else:
        r_first = r_last = 0.05
    zs0 = [v.co.z for v in me.vertices]
    if sum(zs0[k] for k in order[:m]) > sum(zs0[k] for k in order[-m:]):   # 경로 시작이 위(엉덩이)
        r_bot, r_top = r_last, r_first
    else:
        r_bot, r_top = r_first, r_last
    # rest +z 는 항상 '월드 위쪽' (wale/올 나감 방향 규약). 경로가 위→아래로 만들어졌으면 뒤집음
    zs = [v.co.z for v in me.vertices]
    k_lo, k_hi = order[:m], order[-m:]
    downward = sum(zs[k] for k in k_lo) / m > sum(zs[k] for k in k_hi) / m
    out = []
    for s_, th in zip(S, TH):
        if downward:
            s_ = total - s_
            th = -th                                   # 뒤집을 때 거울상 방지 (회전 방향 유지)
        u = s_ / total
        r_rest = (r_bot * ratio_bottom) * (1 - u) + (r_top * ratio_top) * u
        out += [math.cos(th) * r_rest, math.sin(th) * r_rest, s_ * length_ratio]
    attr = me.attributes.get("rest_pos") or me.attributes.new("rest_pos", "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set("vector", out)


def _rest_tube_bins(obj, ratio_bottom=0.65, ratio_top=0.55, length_ratio=0.85, axis="Z", bins=48) -> None:
    """튜브형 의상(스타킹/타이츠/소매)의 착용 전 형태.

    실제 스타킹은 다리보다 훨씬 가늘고 테이퍼가 완만하게 짜여 있어
    허벅지(굵은 곳)가 발목보다 더 많이 늘어난다 → 허벅지가 더 비쳐 보이는 현상 재현.
    ratio_*: (착용 전 둘레 / 현재 메쉬 둘레) — 발목 0.6~0.7, 허벅지 0.5~0.6
    length_ratio: 길이 방향 착용 전 비율 (올려 신으며 늘어나는 양)
    """
    ai = "XYZ".index(axis)
    vs = obj.data.vertices
    hs = [v.co[ai] for v in vs]
    h0, h1 = min(hs), max(hs)
    span = max(h1 - h0, 1e-6)
    # 높이 구간별 중심선/평균 반경
    acc = [[Vector(), 0, 0.0] for _ in range(bins)]
    for v in vs:
        b = min(bins - 1, int((v.co[ai] - h0) / span * bins))
        acc[b][0] += v.co
        acc[b][1] += 1
    centers = [a[0] / a[1] if a[1] else None for a in acc]
    for i in range(bins):  # 빈 구간 보간
        if centers[i] is None:
            centers[i] = next((c for c in centers[i:] + centers[:i][::-1] if c is not None), Vector())
    for v in vs:
        b = min(bins - 1, int((v.co[ai] - h0) / span * bins))
        acc[b][2] += (v.co - centers[b]).length
    radii = [a[2] / a[1] if a[1] else 0 for a in acc]

    def fn(co: Vector) -> Vector:
        t = (co[ai] - h0) / span
        b = min(bins - 1, int(t * bins))
        c = centers[b]
        radial = co - c
        radial[ai] = 0.0
        r_now = max(radial.length, 1e-6)
        # 완만한 테이퍼: 하단/상단 평균 반경 사이 선형 → 실제 니트 형상
        r_bot = sum(radii[:max(1, bins // 8)]) / max(1, bins // 8)
        r_top = sum(radii[-max(1, bins // 8):]) / max(1, bins // 8)
        r_rest = (r_bot * ratio_bottom) * (1 - t) + (r_top * ratio_top) * t
        out = c + radial * (r_rest / r_now)
        out[ai] = h0 + (co[ai] - h0) * length_ratio
        return out

    set_rest(obj, fn)


# ================================================================ GN helpers
def _named(X: NodeExpr, name: str, dtype="FLOAT") -> tuple[E, E]:
    n = X.new("GeometryNodeInputNamedAttribute", data_type=dtype)
    n.inputs["Name"].default_value = name
    return X.out(n, "Attribute"), X.out(n, "Exists")


def _store(g: GN, X: NodeExpr, geo_sock, name: str, value, dtype="FLOAT", domain="POINT"):
    n = X.new("GeometryNodeStoreNamedAttribute", data_type=dtype, domain=domain)
    g.tree.links.new(geo_sock, n.inputs["Geometry"])
    n.inputs["Name"].default_value = name
    X.link(value, n, "Value")
    return n.outputs["Geometry"]


def _seconds(X: NodeExpr) -> E:
    return X.out(X.new("GeometryNodeInputSceneTime"), "Seconds")


def _switch_float(X: NodeExpr, cond: E, a, b) -> E:
    """cond ? b : a"""
    n = X.new("GeometryNodeSwitch", input_type="FLOAT")
    X.link(cond, n, "Switch")
    X.link(a, n, "False")
    X.link(b, n, "True")
    return X.out(n, "Output")


# ================================================================ stretch
def stretch_fx(obj, name="StretchFX"):
    """면적 연신비 `stretch` (POINT) 계산 + tear/run 기본값(1.0) 초기화. 변형 모디파이어들 '뒤'에 호출."""
    if "rest_pos" not in obj.data.attributes:
        raise RuntimeError(f"{obj.name}: rest_pos 없음 → garment.rest_tube/set_rest 먼저 호출")
    g = GN(name)
    X = NodeExpr(g.tree)
    geo = g.input.outputs["Geometry"]

    # rest 형상 복제본
    rest_pos, _ = _named(X, "rest_pos", "FLOAT_VECTOR")
    sp = X.new("GeometryNodeSetPosition")
    g.tree.links.new(geo, sp.inputs["Geometry"])
    X.link(rest_pos, sp, "Position")
    # rest 면 면적을 현재 기하 면 인덱스로 샘플 (FACE 컨텍스트에서 저장해야 인덱스 일치)
    area = X.out(X.new("GeometryNodeInputMeshFaceArea"), "Area")
    si = X.new("GeometryNodeSampleIndex", data_type="FLOAT", domain="FACE")
    g.tree.links.new(sp.outputs["Geometry"], si.inputs["Geometry"])
    X.link(area, si, "Value")
    X.link(X.out(X.new("GeometryNodeInputIndex"), "Index"), si, "Index")
    rest_area = X.out(si, "Value")
    ratio = X.out(X.new("GeometryNodeInputMeshFaceArea"), "Area") / rest_area.max(1e-12)
    cur = _store(g, X, geo, "stretch_face", ratio, domain="FACE")
    sf, _ = _named(X, "stretch_face")
    cur = _store(g, X, cur, "stretch", sf, domain="POINT")        # face→point 평균 보간
    cur = _store(g, X, cur, "tear", 1.0)
    cur = _store(g, X, cur, "run", 1.0)
    cur = _store(g, X, cur, "run_a", 1.0)
    cur = _store(g, X, cur, "run_s", 1.0)
    g.tree.links.new(cur, g.output.inputs["Geometry"])
    return g.attach(obj, name)


# ================================================================ tear
def tear(obj, at: Sequence[float], frame: int, radius=0.02, recoil_tau=0.12, aspect=1.6,
         run_length=0.2, run_speed=1.5, run_width=0.0018, down_bias=0.8, wale=(0, 0, 1),
         edge_noise=0.35, curl=0.0015, delete=True, seed=0, name: str | None = None):
    """찢어짐 + 올 나감 (여러 번 호출 시 누적, 각자 시작 프레임).

    at        : 찢어질 위치 (월드 좌표, 착용 상태) → rest 공간 좌표로 자동 변환
    frame     : 찢어지기 시작하는 프레임
    radius    : 최종 구멍 반경 (m)        recoil_tau : 반경 확장 시간상수 (s)
    aspect    : 웨일 방향 늘어짐 (니트 특성, 1.3~2)
    run_length: 올 나감 최대 길이 (m), run_speed: 진행 속도 (m/s, 실제 나일론 0.5~3)
    down_bias : 올 나감 아래쪽 비중 (0.5 양방향, 1 아래로만)
    wale      : rest 공간 세로(웨일) 방향 벡터
    curl      : 구멍 가장자리 말림 변위 (m)
    """
    if "rest_pos" not in obj.data.attributes:
        raise RuntimeError("garment.rest_tube / set_rest 먼저")
    center, n_c = _rest_point(obj, Vector(at))
    w0 = Vector(wale).normalized()
    lat_v = w0.cross(n_c)
    lat_v = lat_v.normalized() if lat_v.length > 1e-6 else w0.orthogonal().normalized()
    fps = bpy.context.scene.render.fps
    t0 = frame / fps  # Scene Time.Seconds = frame / fps
    g = GN(name or f"Tear_{len([m for m in obj.modifiers if m.name.startswith('Tear')])}")
    X = NodeExpr(g.tree)
    geo = g.input.outputs["Geometry"]

    p, _ = _named(X, "rest_pos", "FLOAT_VECTOR")
    w = Vector(wale).normalized()
    d = p - tuple(center)
    along = d.dot(tuple(w))
    perp = (d - along * tuple(w)).length()

    tau = (_seconds(X) - t0).max(0.0)
    started = X.math("GREATER_THAN", tau, 0.0)
    r_t = (1.0 - (tau * (-1.0 / recoil_tau)).exp()) * radius * started
    L_t = (tau * run_speed).min(run_length) * started

    # 구멍 SDF (타원 + 가장자리 노이즈, rest 공간 고정 → 원단에 붙어 다님)
    fac, _c = X.noise(p, scale=900.0 / max(radius * 100, 1), detail=3.0, w=None)
    ell = (perp * perp + (along / aspect) * (along / aspect)).sqrt()
    hole = ell - r_t * (1.0 + (fac - 0.5) * (2 * edge_noise))
    hole = _switch_float(X, started, 1.0, hole)

    # 올 나감: 부호 있는 횡거리 run_s (정점 간 선형보간이 정확 → 얇은 띠도 끊김 없음)
    #          + 길이/표면 범위 SDF run_a (<0 이면 진행 구간 안). 셰이더: |run_s|<폭 & run_a<0
    run_s = d.dot(tuple(lat_v))
    lo = (along * -1.0) - L_t * down_bias
    hi = along - L_t * (1.0 - down_bias)
    off_surf = d.dot(tuple(n_c)).abs() - 0.02          # 튜브 반대편 배제
    run_a = lo.max(hi).max(off_surf)
    run_a = _switch_float(X, started, 1.0, run_a)

    prev_t, prev_ok = _named(X, "tear")
    prev_s, _ = _named(X, "run_s")
    prev_a, _ = _named(X, "run_a")
    tear_v = _switch_float(X, prev_ok, hole, hole.min(prev_t))
    newer = X.math("LESS_THAN", run_a, prev_a)          # 진행 중인(더 안쪽) 올 나감 우선
    run_a_v = _switch_float(X, prev_ok, run_a, run_a.min(prev_a))
    run_s_v = _switch_float(X, prev_ok, run_s, _switch_float(X, newer, prev_s, run_s))
    # ※ Store 는 직전 출력 기하에서 필드를 재평가 → 이전 값(prev_*)을 읽는 항목부터 저장 (run_s → run_a)
    #   'run' 표시값은 새로 저장된 속성을 다시 읽어 계산
    cur = _store(g, X, geo, "run_s", run_s_v)
    cur = _store(g, X, cur, "run_a", run_a_v)
    cur = _store(g, X, cur, "tear", tear_v)
    rs, _ = _named(X, "run_s")
    ra, _ = _named(X, "run_a")
    cur = _store(g, X, cur, "run", (rs.abs() - run_width).max(ra))

    # 가장자리 말림: 구멍 밖 0~3mm 링을 법선 방향으로 살짝 들어올림
    if curl:
        ring = X.smoothstep(0.004, 0.0, hole.max(0.0)) * started
        nrm = X.out(X.new("GeometryNodeInputNormal"), "Normal")
        sp = X.new("GeometryNodeSetPosition")
        g.tree.links.new(cur, sp.inputs["Geometry"])
        X.link(nrm * (ring * curl), sp, "Offset")
        cur = sp.outputs["Geometry"]
    if delete:  # 실제 구멍: 가장자리보다 1mm 안쪽 정점 삭제 (나머지는 셰이더 알파로 정밀 처리)
        dg = X.new("GeometryNodeDeleteGeometry", domain="POINT")
        g.tree.links.new(cur, dg.inputs["Geometry"])
        X.link(X.math("LESS_THAN", hole, -0.001), dg, "Selection")
        cur = dg.outputs["Geometry"]
    g.tree.links.new(cur, g.output.inputs["Geometry"])
    m = g.attach(obj)
    if delete:  # 찢어지는 동안 프레임마다 정점 수가 바뀜 → Cycles 모션블러가 이 오브젝트를 깨뜨림(통째로 사라짐)
        if hasattr(obj, "cycles") and hasattr(obj.cycles, "use_motion_blur"):
            obj.cycles.use_motion_blur = False
        elif hasattr(obj, "use_motion_blur"):
            obj.use_motion_blur = False
    obj[f"bforge_{m.name}"] = {"frame": frame, "radius": radius, "run_length": run_length}
    return m


def _rest_point(obj, world_pt: Vector) -> tuple[Vector, Vector]:
    """월드 좌표 → 가장 가까운 '평가된(착용) 정점'의 (rest_pos, 원본 메쉬 법선)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    local = obj.matrix_world.inverted() @ world_pt
    attr = me.attributes.get("rest_pos")
    best, bi = 1e9, 0
    for v in me.vertices:
        dd = (v.co - local).length_squared
        if dd < best:
            best, bi = dd, v.index
    rp = Vector(attr.data[bi].vector) if attr else Vector(obj.data.vertices[bi].co)
    # 평가 메쉬 인덱스 → 원본 최근접 정점 법선 (rest 는 원본의 방사 스케일이라 법선 방향 동일)
    base = obj.data
    bj = min(range(len(base.vertices)), key=lambda k: (Vector(base.attributes["rest_pos"].data[k].vector) - rp).length_squared)
    nrm = base.vertices[bj].normal.copy()
    ev.to_mesh_clear()
    return rp, nrm


def stretch_stats(obj, frame: int | None = None) -> dict:
    """현재(또는 지정) 프레임의 stretch 통계 — 검증용."""
    sc = bpy.context.scene
    if frame is not None:
        sc.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    out = {}
    for nm in ("stretch", "tear", "run"):
        a = me.attributes.get(nm)
        if a:
            vals = [d.value for d in a.data]
            out[nm] = {"min": round(min(vals), 4), "max": round(max(vals), 4),
                       "mean": round(sum(vals) / len(vals), 4)}
    out["verts"] = len(me.vertices)
    ev.to_mesh_clear()
    return out
