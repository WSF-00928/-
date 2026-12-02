"""Mantaflow 연기 생성 실측 (정식 Blender 설치본에서 실행).

python forge.py run tests/manta_check.py -o out/manta --no-preview
→ RESULT: 해상도별 마지막 프레임 밀도 최대값 (0 이면 연기 없음)
"""
import os
import bpy

out = {}
for res in (16, 24, 32, 40, 48, 64):
    reset(frames=(1, 24))
    src = geo.cylinder("Src", 0.2, 0.05)
    cache = os.path.join(bpy.app.tempdir or "/tmp", f"bforge_manta_{res}")
    dom = fx.fire_smoke(src, "SMOKE", resolution=res, cache_dir=cache, cache_type="REPLAY")
    for f in range(1, 25):
        scene().frame_set(f)
    ds = dom.modifiers["FluidDomain"].domain_settings
    dens = list(ds.density_grid) if hasattr(ds, "density_grid") else []
    out[res] = {"density_max": round(max(dens), 4) if dens else None, "cells": len(dens),
                **{k: v for k, v in dom["bforge_fluid"].items()}}
RESULT = out
