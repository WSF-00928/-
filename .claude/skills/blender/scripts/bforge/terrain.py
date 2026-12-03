"""지형 → Unity Terrain (하이트맵·스플랫맵·나무/바위 배치) + 페르소나 검사용 통계.

    t = terrain.generate("VolcanoArena", size=120, res=257, relief=18, style="volcanic", seed=3,
                         arena_radius=14, palette=spec["terrain"]["palette"])
    terrain.scatter(t, "rock", per_100m2=0.2)
    files = terrain.export_unity(t, OUT)        # RAW 16bit·splat PNG·trees CSV·prop FBX·<name>.bforge_terrain.json
    terrain.stats(t)                            # relief_m, vegetation_per_100m2, arena_flat_radius_m

높이장: numpy fBm(값 노이즈, 옥타브) + style 별 변형(volcanic: 능선형 + 중앙 칼데라, alpine: 능선, hills: 부드러움,
dunes: 방향성 사구) → 열 침식(talus 각) → 아레나 평탄화(반경 r, 가장자리 smoothstep + 낮은 둔덕).
스플랫 4층: 0 바닥(평지), 1 암반(경사 > 32°), 2 고지대(상위 30 %), 3 강조(volcanic 은 저지대 오목부 용암, 그 외 이끼/풀).
Unity 좌표: Blender (x, y) → Unity (−x, −y) 이므로 배열을 양축 반전해 기록, Terrain 은 중심이 원점이 되도록 배치.
"""
from __future__ import annotations

import json
import math
import os

import bpy
import numpy as np

from .core import new_object


def _value_noise(res, cells, rng):
    g = rng.random((cells + 1, cells + 1))
    x = np.linspace(0, cells, res, endpoint=True)
    i = np.minimum(x.astype(int), cells - 1)
    f = x - i
    f = f * f * (3 - 2 * f)
    a = g[np.ix_(i, i)]
    b = g[np.ix_(i, i + 1)]
    c = g[np.ix_(i + 1, i)]
    d = g[np.ix_(i + 1, i + 1)]
    fy, fx = f[:, None], f[None, :]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _fbm(res, rng, octaves=6, base=3, gain=0.5):
    h = np.zeros((res, res))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        h += amp * _value_noise(res, base * 2 ** o, rng)
        tot += amp
        amp *= gain
    return h / tot


def _thermal(h, cell, talus_deg=34, iters=40, k=0.25):
    t = math.tan(math.radians(talus_deg)) * cell
    for _ in range(iters):
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            n = np.roll(np.roll(h, dy, 0), dx, 1)
            d = h - n
            mv = np.where(d > t, (d - t) * k * 0.5, 0.0)
            h = h - mv + np.roll(np.roll(mv, -dy, 0), -dx, 1)
    return h


def generate(name="Terrain", size=120.0, res=257, relief=15.0, style="hills", seed=0, arena_radius=0.0,
             palette=("#5a5040", "#6e6a62", "#8a8478", "#3a5a2a")):
    """res 는 2^n+1 (Unity 하이트맵 규칙). 반환 dict: obj, h(Blender 그리드, [iy, ix]), size, res, palette, splat."""
    rng = np.random.default_rng(seed)
    xs = np.linspace(-size / 2, size / 2, res)
    X, Y = np.meshgrid(xs, xs)
    R = np.sqrt(X ** 2 + Y ** 2) / (size / 2)
    if style == "volcanic":
        n = _fbm(res, rng, 6, 3)
        ridged = 1 - np.abs(2 * _fbm(res, rng, 5, 4) - 1)
        h = 0.55 * n + 0.45 * ridged ** 2
        h += 0.9 * np.exp(-((R - 0.75) / 0.18) ** 2)          # 칼데라 벽 (아레나를 둘러싼 고리 산)
    elif style == "alpine":
        h = (1 - np.abs(2 * _fbm(res, rng, 6, 3) - 1)) ** 1.6
    elif style == "dunes":
        h = 0.6 * np.sin(X * 0.18 + 2 * _fbm(res, rng, 3, 2)) * 0.5 + 0.5 * _fbm(res, rng, 4, 3)
    else:
        h = _fbm(res, rng, 5, 2)
    h = (h - h.min()) / max(1e-9, h.max() - h.min()) * relief
    cell = size / (res - 1)
    h = _thermal(h, cell)
    if arena_radius > 0:
        r = np.sqrt(X ** 2 + Y ** 2)
        inner = r <= arena_radius
        floor = float(np.percentile(h[inner], 30)) if inner.any() else float(h.min())
        flat = arena_radius * 1.1                                    # 평탄부는 목표 반경보다 10 % 넓게 (경계 여유)
        w = np.clip((r - flat) / (arena_radius * 0.6), 0, 1)
        w = w * w * (3 - 2 * w)
        rim = 0.6 * np.exp(-((r - arena_radius * 1.22) / (arena_radius * 0.08)) ** 2)   # 낮은 둔덕 (경계 가독성)
        h = floor * (1 - w) + h * w + rim * (r > flat)
    h -= h.min()
    t = {"name": name, "h": h, "size": size, "res": res, "palette": list(palette), "style": style,
         "arena_radius": arena_radius, "seed": seed, "props": []}
    t["splat"] = _splat(t)
    t["obj"] = _mesh(t)
    return t


def _slope_deg(h, cell):
    gy, gx = np.gradient(h, cell)
    return np.degrees(np.arctan(np.sqrt(gx ** 2 + gy ** 2)))


def _blur(a, r=2, n=2):
    for _ in range(n):
        p = np.pad(a, r, mode="edge")
        a = sum(p[r + dy:r + dy + a.shape[0], r + dx:r + dx + a.shape[1]] for dy in range(-r, r + 1)
                for dx in range(-r, r + 1)) / (2 * r + 1) ** 2
    return a


def _splat(t):
    h, cell = t["h"], t["size"] / (t["res"] - 1)
    sl = _slope_deg(h, cell)
    hn = h / max(1e-6, h.max())
    lap = (np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1) - 4 * h) / cell ** 2
    rock = np.clip((sl - 26) / 12, 0, 1)
    high = np.clip((hn - np.percentile(hn, 70)) / 0.12, 0, 1) * (1 - rock)
    if t["style"] == "volcanic":
        lap_s = _blur(lap, 3, 2)                                        # 오목도(평활) → 계단 무늬 방지
        accent = np.clip((lap_s - 0.02) * 12, 0, 1) * np.clip((0.3 - hn) / 0.15, 0, 1) * (1 - rock)   # 저지대 오목부 → 용암
        if t["arena_radius"]:
            xs = np.linspace(-t["size"] / 2, t["size"] / 2, t["res"])
            X, Y = np.meshgrid(xs, xs)
            accent *= np.sqrt(X ** 2 + Y ** 2) > t["arena_radius"] * 0.9          # 아레나 바닥에는 없음
    else:
        accent = np.clip(1 - sl / 20, 0, 1) * np.clip((0.5 - hn) / 0.3, 0, 1) * 0.8
    base = np.clip(1 - rock - high - accent, 0, 1)
    s = np.stack([base, rock, high, accent], -1)
    return s / np.maximum(1e-6, s.sum(-1, keepdims=True))


def _hex_lin(hx):
    c = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


def _mesh(t):
    h, res, size = t["h"], t["res"], t["size"]
    xs = np.linspace(-size / 2, size / 2, res)
    X, Y = np.meshgrid(xs, xs)
    verts = np.stack([X.ravel(), Y.ravel(), h.ravel()], -1)
    idx = np.arange(res * res).reshape(res, res)
    quads = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], -1)
    me = bpy.data.meshes.new(t["name"])
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", (np.arange(len(quads)) * 4).astype(np.int32))
    me.update(calc_edges=True)
    me.polygons.foreach_set("use_smooth", [True] * len(quads))
    pal = np.array([_hex_lin(c) for c in t["palette"]])
    col = (t["splat"].reshape(-1, 4) @ pal)
    attr = me.color_attributes.new("Splat", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", np.concatenate([col, np.ones((len(col), 1))], 1).astype(np.float32).ravel())
    obj = new_object(t["name"], me)
    m = bpy.data.materials.new(t["name"] + "_Mat")
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "Splat"
    nt.links.new(at.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85
    if t["style"] == "volcanic":                         # 용암 층 발광 (강조 가중치 = 스플랫 4번째)
        lava = nt.nodes.new("ShaderNodeAttribute")
        lava.attribute_name = "Lava"
        nt.links.new(lava.outputs["Fac"], b.inputs["Emission Strength"])
        b.inputs["Emission Color"].default_value = (*_hex_lin(t["palette"][3]), 1)
        la = me.attributes.new("Lava", "FLOAT", "POINT")
        la.data.foreach_set("value", (t["splat"][..., 3].ravel() * 3).astype(np.float32))
    obj.data.materials.append(m)
    return obj


def _height_at(t, x, y):
    res, size = t["res"], t["size"]
    fx = (x + size / 2) / size * (res - 1)
    fy = (y + size / 2) / size * (res - 1)
    i, j = int(np.clip(fy, 0, res - 2)), int(np.clip(fx, 0, res - 2))
    u, v = fy - i, fx - j
    h = t["h"]
    return float(h[i, j] * (1 - u) * (1 - v) + h[i, j + 1] * (1 - u) * v + h[i + 1, j] * u * (1 - v) + h[i + 1, j + 1] * u * v)


def prop_mesh(kind="rock", seed=0):
    """저폴리 소품: rock(변위 이코스피어) | tree(원뿔 잎 + 줄기) | spire(용암 바위 첨탑)."""
    from . import geo, mat
    rng = np.random.default_rng(seed)
    if kind == "tree":
        trunk = geo.cylinder("PropTrunk", radius=0.18, depth=1.6, segments=8, loc=(0, 0, 0.8))
        crown = geo.cone("PropCrown", r1=1.2, r2=0.0, depth=3.2, segments=10, loc=(0, 0, 3.0))
        mat.assign(trunk, mat.principled("Bark", "#4a3424", roughness=0.9))
        mat.assign(crown, mat.principled("Needles", "#2f4a26", roughness=0.8))
        o = geo.join([trunk, crown], "Prop_tree")
    else:
        o = geo.sphere("Prop_" + kind, radius=1.0, ico=2)
        sz = 2.6 if kind == "spire" else 0.7

        def f(v):
            n = 1 + 0.25 * math.sin(v.x * 3.1 + seed) * math.cos(v.y * 2.7) + 0.15 * rng.random()
            return v.__class__((v.x * n, v.y * n, (v.z + 0.6) * n * sz))
        geo.deform_verts(o, f)
        mat.assign(o, mat.principled("Basalt" if kind == "spire" else "Stone", "#2b2624" if kind == "spire" else "#6b665e",
                                     roughness=0.9))
    o.hide_render = True
    o.hide_viewport = True
    return o


def scatter(t, kind="rock", per_100m2=1.0, max_slope=28.0, seed=0, scale=(0.7, 1.6)):
    """경사 ≤ max_slope, 아레나 밖(×1.25), 용암층 밖에 배치. Blender 에는 링크 복제 인스턴스, Unity 는 TreeInstance."""
    rng = np.random.default_rng(seed + 11)
    proto = prop_mesh(kind, seed)
    size, ar = t["size"], t["arena_radius"]
    cell = size / (t["res"] - 1)
    sl = _slope_deg(t["h"], cell)
    want = int(round(per_100m2 * size * size / 100))
    pts = []
    tries = 0
    coll = bpy.data.collections.new(t["name"] + "_Props")
    bpy.context.scene.collection.children.link(coll)
    while len(pts) < want and tries < want * 30:
        tries += 1
        x, y = rng.uniform(-size / 2 * 0.97, size / 2 * 0.97, 2)
        if ar and math.hypot(x, y) < ar * 1.25:
            continue
        i = int((y + size / 2) / size * (t["res"] - 1))
        j = int((x + size / 2) / size * (t["res"] - 1))
        if sl[i, j] > max_slope or t["splat"][i, j, 3] > 0.3:
            continue
        if any((x - p[0]) ** 2 + (y - p[1]) ** 2 < 4.0 for p in pts[-200:]):
            continue
        s = float(rng.uniform(*scale))
        rot = float(rng.uniform(0, 360))
        pts.append((x, y, _height_at(t, x, y), s, rot))
        inst = bpy.data.objects.new(f"{proto.name}_{len(pts)}", proto.data)
        inst.location = pts[-1][:3]
        inst.scale = (s, s, s)
        inst.rotation_euler = (0, 0, math.radians(rot))
        coll.objects.link(inst)
    t["props"].append({"kind": kind, "proto": proto, "points": pts, "collection": coll})
    return pts


def stats(t, flat_slope=6.0, flat_dev=0.35) -> dict:
    h, size, res = t["h"], t["size"], t["res"]
    cell = size / (res - 1)
    sl = _slope_deg(h, cell)
    xs = np.linspace(-size / 2, size / 2, res)
    X, Y = np.meshgrid(xs, xs)
    r = np.sqrt(X ** 2 + Y ** 2)
    c = float(h[res // 2, res // 2])
    flat = (sl <= flat_slope) & (np.abs(h - c) <= flat_dev)
    rad = 0.0
    for rr in np.arange(cell, size / 2, cell):          # 원판 전체가 평탄한 최대 반경
        if not flat[r <= rr].all():
            break
        rad = float(rr)
    n = sum(len(p["points"]) for p in t["props"])
    return {"relief_m": round(float(h.max() - h.min()), 2), "size_m": size, "res": res,
            "vegetation_per_100m2": round(n / (size * size / 100), 3), "props": n,
            "arena_flat_radius_m": round(rad, 2), "splat_share": [round(float(v), 3) for v in t["splat"].reshape(-1, 4).mean(0)]}


def export_unity(t, out_dir: str) -> dict:
    """<name>_height.raw (uint16 LE, Unity 순서), <name>_splat.raw (RGBA8 = 4층 가중치, 행 = z), <name>_trees.csv (u,v,scale,rot_deg),
    소품 FBX, <name>.bforge_terrain.json. 모두 out_dir 에 (BforgeKit.BuildTerrain 이 읽음)."""
    from . import ref, unity
    os.makedirs(out_dir, exist_ok=True)
    n, size, res = t["name"], t["size"], t["res"]
    h = t["h"]
    hu = h[::-1, ::-1]                                    # Unity x=−X_b, z=−Y_b → 양축 반전, 행 = z
    span = max(1e-6, float(h.max() - h.min()))
    raw = np.round((hu - h.min()) / span * 65535).astype("<u2")
    raw.tofile(os.path.join(out_dir, f"{n}_height.raw"))
    sp = t["splat"][::-1, ::-1]
    ref.save(os.path.join(out_dir, f"{n}_splat_rgb.png"), sp[::-1, ..., :3])   # 미리보기 (위 = z 최대)
    # 가중치는 RAW RGBA8 (행 = z, 열 = x, 높이맵과 같은 순서). PNG 알파에 담으면 a=0 픽셀의 RGB 가 0 으로 저장돼
    # (Blender 알파 연관) Unity 에서 1층 100 % 로 읽힘 → 무손실 바이너리로 전달
    np.round(np.clip(sp, 0, 1) * 255).astype(np.uint8).tofile(os.path.join(out_dir, f"{n}_splat.raw"))
    tree_csv, tree_fbx, count = None, None, 0
    if t["props"]:
        p = t["props"][0]
        tree_csv = f"{n}_trees.csv"
        with open(os.path.join(out_dir, tree_csv), "w", encoding="utf-8") as f:
            for (x, y, z, s, rot) in p["points"]:
                f.write(f"{(-x + size / 2) / size:.5f},{(-y + size / 2) / size:.5f},{s:.3f},{rot:.1f}\n")
        count = len(p["points"])
        proto = p["proto"]
        proto.hide_render = proto.hide_viewport = False
        proto.location = (0, 0, 0)
        tree_fbx = os.path.basename(unity.export(os.path.join(out_dir, f"{n}_Prop.fbx"), [proto], animation=False))
        proto.hide_render = proto.hide_viewport = True
    names = {"volcanic": ["Ash", "Basalt", "Scoria", "Lava"]}.get(t["style"], ["Ground", "Rock", "High", "Moss"])
    layers = [{"name": nm, "color": [round(v, 4) for v in _srgb(c)], "tile_m": tm}
              for nm, c, tm in zip(names, t["palette"], (6, 10, 8, 5))]
    man = {"version": 1, "name": n, "heightmap": f"{n}_height.raw", "resolution": res, "size_x": size, "size_z": size,
           "height": span, "min_z": float(h.min()), "splatmap": f"{n}_splat.raw", "splat_share": [round(float(v), 4) for v in t["splat"].reshape(-1, 4).mean(0)], "layers": layers,
           "trees_csv": tree_csv, "tree_mesh": tree_fbx, "tree_count": count, "relief_m": round(span, 2),
           "emissive_layer": 3 if t["style"] == "volcanic" else -1}
    path = os.path.join(out_dir, f"{n}.bforge_terrain.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    return {"manifest": path, **man}


def _srgb(hx):
    return [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
