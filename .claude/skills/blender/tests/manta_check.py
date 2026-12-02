"""Mantaflow 연기 생성 실측 (정식 Blender 설치본에서 실행 — pip bpy 의 Mantaflow 는 동작하지 않음).

python forge.py run tests/manta_check.py -o out/manta --no-preview
→ RESULT: 해상도별 {density_max, cells, vdb_bytes[처음,중간,끝], smoke, bforge_fluid}

측정 방식 (로컬 실측으로 확정)
- cache_type="ALL" 로 디스크 베이크(fx.bake_fluid) — REPLAY 는 재생 순서/캐시 상태에 따라 값이 흔들림
- 밀도는 '평가된' 도메인(dom.evaluated_get(depsgraph)) 의 density_grid 에서 읽음
  (원본 오브젝트의 density_grid 는 항상 비어 있어 None/0 으로 오판)
- 캐시 폴더는 실행마다 비움 (이전 실행 파일 혼입 방지)
- smoke = density_max > 1e-4 → 연기 미생성 회귀 시 False 로 드러남
"""
import glob
import os
import shutil

import bpy

FRAMES = (1, 24)
out = {}
for res in (16, 24, 32, 40, 48, 64):
    reset(frames=FRAMES)
    src = geo.cylinder("Src", 0.2, 0.05)
    cache = os.path.join(bpy.app.tempdir or "/tmp", f"bforge_manta_{res}")
    shutil.rmtree(cache, ignore_errors=True)
    dom = fx.fire_smoke(src, "SMOKE", resolution=res, cache_dir=cache, cache_type="ALL")
    fx.bake_fluid(dom)
    scene().frame_set(FRAMES[1])
    dg = bpy.context.evaluated_depsgraph_get()
    ds = dom.evaluated_get(dg).modifiers["FluidDomain"].domain_settings
    dens = list(ds.density_grid)
    vdbs = sorted(glob.glob(os.path.join(cache, "data", "*.vdb")))
    pick = [vdbs[0], vdbs[len(vdbs) // 2], vdbs[-1]] if vdbs else []
    dmax = max(dens) if dens else 0.0
    out[res] = {"density_max": round(dmax, 4), "cells": len(dens),
                "vdb_bytes": [os.path.getsize(p) for p in pick], "smoke": dmax > 1e-4,
                **{k: v for k, v in dom["bforge_fluid"].items()}}
RESULT = out
assert all(v["smoke"] for v in out.values()), {k: v["density_max"] for k, v in out.items()}
