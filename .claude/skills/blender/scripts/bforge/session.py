"""빌드 스크립트 실행/후처리 — 헤드리스 러너와 라이브 브리지가 공유."""
from __future__ import annotations

import contextlib
import io
import os
import time
import traceback

import bpy


def exec_build(path: str | None = None, code: str | None = None, reset: bool = True,
               namespace: dict | None = None) -> dict:
    """빌드 스크립트(파일 또는 코드 문자열) 실행. stdout/에러를 캡처해 dict 반환."""
    import bforge
    ns = namespace if namespace is not None else {}
    ns.setdefault("__name__", "__bforge_build__")
    if path:
        ns["__file__"] = os.path.abspath(path)
        with open(path, encoding="utf-8") as f:
            code = f.read()
    exec("import bpy, math, random\nfrom mathutils import Vector, Euler, Matrix, Color\nfrom bforge import *", ns)
    if reset:
        bforge.reset()
    buf = io.StringIO()
    t0 = time.time()
    ok, err = True, None
    with contextlib.redirect_stdout(buf):
        try:
            exec(compile(code, ns.get("__file__", "<bforge>"), "exec"), ns)
        except Exception:  # noqa: BLE001 - 빌드 오류는 그대로 보고
            ok, err = False, traceback.format_exc()
    return {"ok": ok, "error": err, "stdout": buf.getvalue()[-8000:], "seconds": round(time.time() - t0, 2),
            "result": _jsonable(ns.get("RESULT"))}


def _jsonable(v):
    import json
    try:
        json.dumps(v)
        return v
    except TypeError:
        return repr(v)


def preview(out_dir: str, frames: list[int], engine="CYCLES", samples=16, pct=50,
            res: tuple[int, int] | None = None) -> list[str]:
    """검증용 저해상도 스틸. 씬 렌더 설정은 렌더 후 원복."""
    from . import render
    from .compat import eevee_id
    sc = bpy.context.scene
    r = sc.render
    saved = (r.engine, r.resolution_percentage, r.resolution_x, r.resolution_y,
             sc.cycles.samples, sc.cycles.use_adaptive_sampling, r.filepath, sc.frame_current)
    r.engine = {"CYCLES": "CYCLES", "EEVEE": eevee_id(), "WORKBENCH": "BLENDER_WORKBENCH"}[engine.upper()]
    r.resolution_percentage = pct
    if hasattr(r, "compositor_device"):
        r.compositor_device = "CPU"  # 프리뷰는 항상 안전 모드
    if res:
        r.resolution_x, r.resolution_y = res
    if r.engine == "CYCLES":
        sc.cycles.samples = samples
        sc.cycles.use_adaptive_sampling = True
        sc.cycles.use_denoising = True
    else:
        sc.eevee.taa_render_samples = samples
    if sc.camera is None:
        render.camera("PreviewCam", (6, -6, 4), (0, 0, 1))
    paths = []
    try:
        for f in frames:
            paths.append(render.still(os.path.join(out_dir, f"preview_f{f:04d}.png"), f))
    finally:
        (r.engine, r.resolution_percentage, r.resolution_x, r.resolution_y, sc.cycles.samples,
         sc.cycles.use_adaptive_sampling, r.filepath, cur) = saved
        sc.frame_set(cur)
    if len(paths) > 1:
        paths.append(contact_sheet(paths, os.path.join(out_dir, "preview_sheet.png")))
    return paths


def contact_sheet(paths: list[str], out: str, cols: int = 3) -> str:
    """여러 프리뷰를 격자 한 장으로 합침 (검토 시 이미지 1회 열람으로 전체 프레임 확인)."""
    import numpy as np
    imgs = [bpy.data.images.load(p) for p in paths]
    w, h = imgs[0].size
    cols = min(cols, len(imgs))
    rows = (len(imgs) + cols - 1) // cols
    sheet = np.zeros((rows * h, cols * w, 4), dtype=np.float32)
    for i, im in enumerate(imgs):
        if tuple(im.size) != (w, h):  # 해상도/종횡비가 다른 이미지는 첫 장 크기로 맞춤
            im.scale(w, h)
        r, c = divmod(i, cols)
        px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)
        y0 = (rows - 1 - r) * h  # Blender 픽셀은 아래→위
        sheet[y0:y0 + h, c * w:(c + 1) * w] = px
        bpy.data.images.remove(im)
    img = bpy.data.images.new("bforge_sheet", cols * w, rows * h, alpha=True)
    img.pixels.foreach_set(sheet.ravel())
    img.filepath_raw, img.file_format = out, "PNG"
    img.save()
    bpy.data.images.remove(img)
    return out
