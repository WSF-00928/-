"""레퍼런스 사진 ↔ 렌더 정량 비교 (사진을 '보고 비슷하게'가 아니라 숫자로 맞추기).

- analyze(path)          : 전경 마스크(알파 또는 테두리 배경색 차이) → 팔레트(Lab k-means), 종횡비, 세로 폭 프로파일
- snapshot(objs, path)   : 레퍼런스와 같은 조건의 비교용 렌더 (정사영·투명 배경·Standard 뷰, 씬 설정은 복원)
- compare(ref, cand)     : 팔레트 ΔE, 실루엣 IoU(좌우 반전 허용), 폭 프로파일 오차, 종횡비 오차,
                           색 배치(4×4 격자 Lab ΔE), 질감(고주파 세부 에너지·윤곽선 밀도·무늬 크기) → 점수·PASS·힌트
                           + 겹침 이미지(diff_path: 빨강=사진만, 초록=렌더만, 노랑=겹침)

판정 기준(기본): ΔE ≤ 12 (같은 계열 색), IoU ≥ 0.75, 프로파일 오차 ≤ 0.08, |ln 종횡비비| ≤ 0.10,
색 배치 ΔE ≤ 18 (어디에 어떤 색이 있는지), 질감 |ln 세부비| ≤ 0.6, 윤곽선 밀도 차 ≤ 0.12, 무늬 크기 |ln 비| ≤ 0.6.
질감 지표는 몸체 크기 기준으로 정규화(외곽 박스 1/64 단위)해서 해상도·거리와 무관하다.
배경이 복잡한 사진은 배경을 지운 PNG(알파) 를 쓰는 것이 정확하다.
"""
from __future__ import annotations

import math
import os

import bpy
import numpy as np

N = 64   # 실루엣 정규화 해상도

THRESH = {"palette_de": 12.0, "iou": 0.75, "profile_err": 0.08, "aspect_err": 0.10,
          "layout_de": 18.0, "detail_err": 0.6, "edge_err": 0.12, "pattern_err": 0.6}
GRID = 4   # 색 배치 격자


# ------------------------------------------------------------------ 이미지 I/O
def load(path: str, max_side: int = 384) -> np.ndarray:
    """(H, W, 4) float32, 위쪽이 0행, sRGB 값(8비트 이미지는 색 관리 없이 그대로)."""
    img = bpy.data.images.load(os.path.abspath(path), check_existing=False)
    try:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        a = px.reshape(h, w, 4)[::-1]
        if img.is_float:   # EXR/HDR 는 선형 → sRGB
            a[..., :3] = _lin_to_srgb(np.clip(a[..., :3], 0, 1))
    finally:
        bpy.data.images.remove(img)
    s = max(1, math.ceil(max(a.shape[:2]) / max_side))
    return np.ascontiguousarray(a[::s, ::s])


def save(path: str, rgb: np.ndarray) -> str:
    h, w = rgb.shape[:2]
    img = bpy.data.images.new("bf_ref_out", w, h, alpha=True)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = rgb
    img.pixels.foreach_set(rgba[::-1].ravel())
    img.filepath_raw = os.path.abspath(path)
    img.file_format = "PNG"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img.save()
    bpy.data.images.remove(img)
    return path


def _lin_to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def _srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))


def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB(0..1) → CIE Lab (D65)."""
    l = _srgb_to_lin(np.clip(rgb, 0, 1))
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = l @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _hex(rgb) -> str:
    return "#" + "".join(f"{int(round(max(0, min(1, c)) * 255)):02x}" for c in rgb[:3])


# ------------------------------------------------------------------ 분석
def mask(a: np.ndarray, bg_de: float = 14.0) -> np.ndarray:
    """전경 마스크. 알파가 있으면 알파, 없으면 테두리 중앙값 배경색과의 ΔE."""
    al = a[..., 3]
    if al.min() < 0.5:
        m = al > 0.5
    else:
        L = lab(a[..., :3])
        border = np.concatenate([L[0], L[-1], L[:, 0], L[:, -1]])
        bg = np.median(border, axis=0)
        m = np.linalg.norm(L - bg, axis=-1) > bg_de
    # 3x3 다수결로 잡티 제거
    p = np.pad(m.astype(np.int8), 1)
    s = sum(p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    return s >= 5


def _kmeans(x: np.ndarray, k: int, iters: int = 15, seed: int = 0):
    rng = np.random.default_rng(seed)
    if len(x) > 20000:
        x = x[rng.choice(len(x), 20000, replace=False)]
    c = [x[rng.integers(len(x))]]
    for _ in range(1, k):   # k-means++
        d = np.min([np.sum((x - ci) ** 2, 1) for ci in c], 0)
        c.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0 else x[rng.integers(len(x))])
    c = np.array(c)
    for _ in range(iters):
        lbl = np.argmin(((x[:, None] - c[None]) ** 2).sum(-1), 1)
        c = np.array([x[lbl == i].mean(0) if np.any(lbl == i) else c[i] for i in range(k)])
    lbl = np.argmin(((x[:, None] - c[None]) ** 2).sum(-1), 1)
    share = np.bincount(lbl, minlength=k) / len(x)
    return c, share


def _norm_sil(m: np.ndarray):
    ys, xs = np.nonzero(m)
    if len(ys) == 0:
        return np.zeros((N, N), bool), 1.0, (0, 0, 0, 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    crop = m[y0:y1, x0:x1]
    ri = (np.arange(N) * crop.shape[0] / N).astype(int)
    ci = (np.arange(N) * crop.shape[1] / N).astype(int)
    return crop[ri][:, ci], (x1 - x0) / (y1 - y0), (int(x0), int(y0), int(x1), int(y1))


def _box(x: np.ndarray, r: int) -> np.ndarray:
    """(2r+1)² 상자 평균 (가장자리 복제, 누적합)."""
    if r < 1:
        return x.copy()
    k = 2 * r + 1
    c = np.pad(np.pad(x, r, mode="edge").cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def _texture(a: np.ndarray, m: np.ndarray, bbox) -> dict:
    """몸체 내부(윤곽 제외)의 질감·무늬 + 4×4 색 배치. 반지름 단위 r = 외곽 박스 긴 변 / 64."""
    x0, y0, x1, y1 = bbox
    if x1 - x0 < 8 or y1 - y0 < 8:
        return {"detail": 0.0, "edge": 0.0, "pattern": 1.0, "layout": [[None] * GRID for _ in range(GRID)]}
    Lab = lab(a[y0:y1, x0:x1, :3])
    L = Lab[..., 0]
    mc = m[y0:y1, x0:x1].astype(np.float64)
    r = max(1, round(max(L.shape) / 64))
    inner = _box(mc, 2 * r) > 0.995                             # 실루엣 경계에서 떨어진 내부만
    if inner.sum() < 40:
        inner = mc > 0.5
    fine = L - _box(L, r)                                       # 미세 세부 (무늬 선·균열·비늘)
    coarse = _box(L, r) - _box(L, 4 * r)                        # 큰 얼룩·판
    gy, gx = np.gradient(_box(L, max(1, r // 2)))
    g = np.hypot(gx, gy) * r                                    # 몸체 크기 기준 기울기
    det = float(fine[inner].std())
    co = float(coarse[inner].std())
    lay = []
    hs, ws = np.array_split(np.arange(L.shape[0]), GRID), np.array_split(np.arange(L.shape[1]), GRID)
    for ri in hs:
        row = []
        for ci in ws:
            cm = mc[np.ix_(ri, ci)] > 0.5
            row.append([round(float(v), 1) for v in Lab[np.ix_(ri, ci)][cm].mean(0)] if cm.mean() > 0.3 else None)
        lay.append(row)
    return {"detail": round(det, 2), "edge": round(float((g[inner] > 12).mean()), 3),
            "pattern": round((det + 0.5) / (co + 0.5), 3), "layout": lay}


def analyze(path: str, k: int = 5) -> dict:
    a = load(path)
    m = mask(a)
    sil, aspect, bbox = _norm_sil(m)
    fg = a[..., :3][m]
    if len(fg) < 16:
        raise ValueError(f"전경을 찾지 못함: {path} (배경을 지운 PNG 권장)")
    c, share = _kmeans(lab(fg), k)
    order = np.argsort(-share)
    # Lab 중심 → 대표 sRGB: 가장 가까운 실제 픽셀
    L = lab(fg)
    pal = []
    for i in order:
        j = np.argmin(((L - c[i]) ** 2).sum(1))
        pal.append({"hex": _hex(fg[j]), "share": round(float(share[i]), 3), "lab": [round(float(v), 1) for v in c[i]]})
    profile = sil.mean(1)   # 세로 64줄별 채움 비율 (위→아래)
    tex = _texture(a, m, bbox)
    return {"path": path, "size": [a.shape[1], a.shape[0]], "coverage": round(float(m.mean()), 3),
            "bbox": bbox, "aspect": round(float(aspect), 3), "palette": pal,
            "profile": [round(float(v), 3) for v in profile],
            "texture": {k2: tex[k2] for k2 in ("detail", "edge", "pattern")},
            "value_contrast": round(float(np.percentile(L[:, 0], 97) - np.median(L[:, 0])), 1),
            "_layout": tex["layout"], "_sil": sil}


# ------------------------------------------------------------------ 비교용 렌더
_VIEWS = {"front": (0, -1, 0), "back": (0, 1, 0), "side": (1, 0, 0), "left": (-1, 0, 0),
          "three_quarter": (0.7071, -0.7071, 0), "top": (0, 0, 1)}


def snapshot(objs, path: str, view: str = "front", res: int = 512, samples: int = 16, lighting: str = "flat",
             frame: int | None = None) -> str:
    """레퍼런스 비교용 정사영 렌더 (투명 배경, Standard 뷰). 대상 외 오브젝트는 잠시 숨김, 씬 설정 복원.
    lighting='flat' : 균일한 흰 하늘빛만 (재질 색 그대로 비교) / 'scene': 씬 조명 유지."""
    from mathutils import Vector
    sc = bpy.context.scene
    r = sc.render
    targets = set()
    for o in objs:
        targets.add(o)
        targets.update(o.children_recursive)
    if frame is not None:
        sc.frame_set(frame)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in targets:
        if o.type == "MESH" and not o.hide_render:
            e = o.evaluated_get(dg)
            pts += [e.matrix_world @ Vector(c) for c in e.bound_box]
    if not pts:
        raise ValueError("snapshot: 렌더할 메쉬 없음")
    mn = Vector([min(p[i] for p in pts) for i in range(3)])
    mx = Vector([max(p[i] for p in pts) for i in range(3)])
    ctr, ext = (mn + mx) / 2, (mx - mn)
    d = Vector(_VIEWS[view]).normalized()
    saved = {"cam": sc.camera, "engine": r.engine, "rx": r.resolution_x, "ry": r.resolution_y, "pct": r.resolution_percentage,
             "film": r.film_transparent, "view": sc.view_settings.view_transform, "look": sc.view_settings.look,
             "world": sc.world, "fp": r.filepath}
    kinds = {"MESH", "CURVE", "VOLUME", "EMPTY"} | ({"LIGHT"} if lighting == "flat" else set())
    hidden = [(o, o.hide_render) for o in sc.objects if o not in targets and o.type in kinds]
    cam_data = bpy.data.cameras.new("bf_ref_cam")
    cam = bpy.data.objects.new("bf_ref_cam", cam_data)
    sc.collection.objects.link(cam)
    world = None
    try:
        for o, _ in hidden:
            o.hide_render = True
        if lighting == "flat":
            world = bpy.data.worlds.new("bf_ref_world")
            world.use_nodes = True
            bg = world.node_tree.nodes.get("Background")
            bg.inputs[0].default_value = (1, 1, 1, 1)
            bg.inputs[1].default_value = 1.0
            sc.world = world
        cam_data.type = "ORTHO"
        size = ext.length * 1.05
        cam_data.ortho_scale = size
        cam_data.clip_end = size * 4
        cam.location = ctr + d * size * 1.5
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()     # 카메라 로컬 Y = 화면 위 (모든 뷰)
        sc.camera = cam
        r.engine = "CYCLES"
        sc.cycles.samples = samples
        r.resolution_x = r.resolution_y = res
        r.resolution_percentage = 100
        r.film_transparent = True
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
        from .render import _output_format
        _output_format(r, "PNG")
        r.image_settings.color_mode = "RGBA"
        r.filepath = os.path.abspath(path)
        bpy.ops.render.render(write_still=True)
    finally:
        for o, h in hidden:
            o.hide_render = h
        sc.camera, r.engine = saved["cam"], saved["engine"]
        r.resolution_x, r.resolution_y, r.resolution_percentage = saved["rx"], saved["ry"], saved["pct"]
        r.film_transparent, r.filepath = saved["film"], saved["fp"]
        sc.view_settings.view_transform, sc.view_settings.look = saved["view"], saved["look"]
        sc.world = saved["world"]
        bpy.data.objects.remove(cam)
        bpy.data.cameras.remove(cam_data)
        if world:
            bpy.data.worlds.remove(world)
    return path


# ------------------------------------------------------------------ 비교
def _palette_de(pa, pb) -> float:
    """pa 의 각 색(비중 가중)이 pb 에서 가장 가까운 색까지의 ΔE76 평균 — 양방향 평균."""
    def one(x, y):
        return sum(c["share"] * min(np.linalg.norm(np.array(c["lab"]) - np.array(d["lab"])) for d in y) for c in x) / \
            max(1e-6, sum(c["share"] for c in x))
    return float((one(pa, pb) + one(pb, pa)) / 2)


def compare(ref: str | dict, cand: str | dict, diff_path: str | None = None, thresh: dict | None = None) -> dict:
    A = analyze(ref) if isinstance(ref, str) else ref
    B = analyze(cand) if isinstance(cand, str) else cand
    t = {**THRESH, **(thresh or {})}
    sa, sb = A["_sil"], B["_sil"]

    def iou(x, y):
        u = np.logical_or(x, y).sum()
        return float(np.logical_and(x, y).sum() / u) if u else 0.0
    i0, i1 = iou(sa, sb), iou(sa, sb[:, ::-1])
    mirrored = i1 > i0
    sbm = sb[:, ::-1] if mirrored else sb
    ta, tb = A.get("texture"), B.get("texture")
    la = A.get("_layout")
    lb = B.get("_layout")
    lb = [row[::-1] for row in lb] if (lb and mirrored) else lb
    cells = []
    if la and lb:
        for ri in range(GRID):
            for ci in range(GRID):
                if la[ri][ci] is not None and lb[ri][ci] is not None:
                    cells.append((ri, ci, float(np.linalg.norm(np.array(la[ri][ci]) - np.array(lb[ri][ci])))))
    m = {"palette_de": round(_palette_de(A["palette"], B["palette"]), 2),
         "iou": round(max(i0, i1), 3),
         "profile_err": round(float(np.abs(np.array(A["profile"]) - np.array(B["profile"])).mean()), 4),
         "aspect_err": round(abs(math.log(max(1e-6, B["aspect"]) / max(1e-6, A["aspect"]))), 4)}
    if cells:
        m["layout_de"] = round(float(np.mean([c[2] for c in cells])), 2)
    if ta and tb:
        m["detail_err"] = round(abs(math.log((tb["detail"] + 1) / (ta["detail"] + 1))), 3)
        m["edge_err"] = round(abs(tb["edge"] - ta["edge"]), 3)
        m["pattern_err"] = round(abs(math.log(tb["pattern"] / ta["pattern"])), 3)
    ok = {"palette_de": m["palette_de"] <= t["palette_de"], "iou": m["iou"] >= t["iou"],
          "profile_err": m["profile_err"] <= t["profile_err"], "aspect_err": m["aspect_err"] <= t["aspect_err"]}
    for key in ("layout_de", "detail_err", "edge_err", "pattern_err"):
        if key in m:
            ok[key] = m[key] <= t[key]
    tex_s = max(0.0, 1 - (m.get("detail_err", 0) + m.get("pattern_err", 0)) / 2 - m.get("edge_err", 0))
    score = (max(0.0, 1 - m["palette_de"] / 40) * 0.25 + m["iou"] * 0.3 +
             max(0.0, 1 - m["profile_err"] * 5) * 0.15 + max(0.0, 1 - m["aspect_err"] * 3) * 0.1 +
             max(0.0, 1 - m.get("layout_de", 0) / 40) * 0.1 + tex_s * 0.1)
    hints = []
    if not ok.get("layout_de", True):
        rows, cols = ["위", "위중", "아래중", "아래"], ["왼", "왼중", "오른중", "오른"]
        for ri, ci, de in sorted(cells, key=lambda c: -c[2])[:3]:
            if de > t["layout_de"]:
                hints.append(f"색 배치: {rows[ri]}-{cols[ci]} 칸 사진 L*a*b* {la[ri][ci]} vs 렌더 {lb[ri][ci]} (ΔE {de:.0f})")
    if not ok.get("detail_err", True):
        hints.append(f"질감: 렌더 세부 {tb['detail']} vs 사진 {ta['detail']} L* → "
                     f"{'무늬/요철을 강하게' if tb['detail'] < ta['detail'] else '더 매끈하게'}")
    if not ok.get("edge_err", True):
        hints.append(f"윤곽선(무늬 선) 밀도: 렌더 {tb['edge']:.0%} vs 사진 {ta['edge']:.0%}")
    if not ok.get("pattern_err", True):
        hints.append(f"무늬 크기: 렌더 미세/거친 비 {tb['pattern']} vs 사진 {ta['pattern']} → "
                     f"{'무늬를 더 잘게' if tb['pattern'] < ta['pattern'] else '무늬를 더 크게'}")
    if not ok["aspect_err"]:
        hints.append(f"종횡비: 렌더 {B['aspect']} vs 사진 {A['aspect']} → {'더 넓게/낮게' if B['aspect'] < A['aspect'] else '더 좁게/높게'}")
    if not ok["profile_err"]:
        pa, pb = np.array(A["profile"]), np.array(B["profile"])
        band = np.array_split(pb - pa, 4)
        names = ["상단(머리)", "상중단(어깨·가슴)", "하중단(몸통·허리)", "하단(다리·밑)"]
        for nme, b in zip(names, band):
            if abs(b.mean()) > t["profile_err"]:
                hints.append(f"{nme} 상대 폭(외곽 박스 대비) {'과다' if b.mean() > 0 else '부족'} {b.mean():+.2f}")
    if not ok["palette_de"]:
        for c in A["palette"][:3]:
            best = min(B["palette"], key=lambda d: np.linalg.norm(np.array(c["lab"]) - np.array(d["lab"])))
            de = np.linalg.norm(np.array(c["lab"]) - np.array(best["lab"]))
            if de > t["palette_de"]:
                hints.append(f"색 {c['hex']}({c['share']:.0%}) 에 가장 가까운 렌더 색 {best['hex']} ΔE {de:.0f}")
    if diff_path:
        img = np.zeros((N, N, 3), np.float32)
        img[sa & ~sbm] = (1, 0.15, 0.15)
        img[~sa & sbm] = (0.15, 1, 0.15)
        img[sa & sbm] = (1, 0.9, 0.2)
        save(diff_path, np.repeat(np.repeat(img, 4, 0), 4, 1))
    return {"metrics": m, "pass": ok, "all_pass": all(ok.values()), "score": round(score, 3), "mirrored": mirrored,
            "hints": hints, "ref_palette": [c["hex"] for c in A["palette"]],
            "render_palette": [c["hex"] for c in B["palette"]]}


def share_of(L: np.ndarray, hex_color: str, de: float = 18.0, glow: bool = False) -> float:
    """Lab 픽셀 배열 중 hex_color 로 보이는 비율. ΔE76 < de, glow=True 면 발광 과노출(더 밝고 색상각 ±30°,
    채도 ≥ 목표의 40 %)도 같은 색으로 셈 — 발광 강조색은 렌더에서 노랗게/하얗게 떠도 같은 '빛나는 약점'으로 읽힌다."""
    if not len(L):
        return 0.0
    tgt = lab(np.array([[int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]]))[0]
    hit = np.linalg.norm(L - tgt, axis=1) < de
    if glow:
        ct = math.hypot(tgt[1], tgt[2])
        if ct > 20:
            ch = np.hypot(L[:, 1], L[:, 2])
            dh = np.abs((np.degrees(np.arctan2(L[:, 2], L[:, 1]) - math.degrees(math.atan2(tgt[2], tgt[1])) + 180) % 360) - 180)
            hit |= (L[:, 0] >= tgt[0] - 5) & (dh < 30) & (ch >= 0.4 * ct)
    return float(hit.mean())


def color_share(path: str, hex_color: str, de: float = 18.0, glow: bool = False) -> float:
    """전경 중 hex_color 로 보이는 픽셀 비율 (강조색·발광 면적 측정; persona.check 와 같은 기준)."""
    a = load(path)
    m = mask(a)
    return share_of(lab(a[..., :3][m]), hex_color, de, glow)


def color_gains(ref: str | dict, cand: str | dict, targets: list[str]) -> dict:
    """색 보정 루프용: targets(사진의 역할 색 hex) 각각에 대해 렌더에서 가장 가까운 색을 찾아
    선형 RGB 배율(목표/현재)을 돌려줌 → 재질 색에 곱하고 다시 스냅샷. {hex: {'gain': (r,g,b), 'de': ΔE, 'render': hex}}"""
    B = analyze(cand) if isinstance(cand, str) else cand
    out = {}
    for hx in targets:
        t_rgb = np.array([int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)])
        t_lab = lab(t_rgb[None])[0]
        best = min(B["palette"], key=lambda d: np.linalg.norm(np.array(d["lab"]) - t_lab))
        g_rgb = np.array([int(best["hex"][i:i + 2], 16) / 255 for i in (1, 3, 5)])
        gain = np.clip(_srgb_to_lin(t_rgb) / np.maximum(1e-4, _srgb_to_lin(g_rgb)), 0.25, 4.0)
        out[hx] = {"gain": tuple(round(float(v), 3) for v in gain), "render": best["hex"],
                   "de": round(float(np.linalg.norm(np.array(best["lab"]) - t_lab)), 2)}
    return out


def public(d: dict) -> dict:
    """analyze 결과에서 내부 배열 제거 (JSON 출력용)."""
    return {k: v for k, v in d.items() if not k.startswith("_")}
