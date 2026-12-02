"""Blender 내부에서 실행되는 헤드리스 러너 (forge.py 가 호출).

인자는 환경변수 BFORGE_ARGS(JSON) 로 전달:
  build, out, reset, preview(frames), preview_engine, samples, pct, bake, anim, video, blend
"""
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _st in (sys.stdout, sys.stderr):  # Windows 파이프 기본 인코딩(cp949 등) → UTF-8 (forge.py 가 UTF-8 로 디코드)
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

import bpy  # noqa: E402

from bforge import phys, render, report, session  # noqa: E402


def main() -> int:
    a = json.loads(os.environ["BFORGE_ARGS"])
    out = os.path.abspath(a["out"])
    os.makedirs(out, exist_ok=True)
    summary = {"build": a["build"], "out": out}

    res = session.exec_build(a["build"], reset=a.get("reset", True))
    summary.update(res)
    if not res["ok"]:
        print(res["stdout"])
        print(res["error"], file=sys.stderr)
        _write(out, summary)
        return 1

    try:
        if a.get("bake"):
            phys.bake()
            summary["baked"] = True
        if a.get("blend", True):
            summary["blend"] = render.save(os.path.join(out, a.get("blend_name", "scene.blend")))
        report.dump(os.path.join(out, "report.json"))
        summary["report"] = os.path.join(out, "report.json")
        frames = a.get("preview") or []
        if frames:
            summary["previews"] = session.preview(out, frames, a.get("preview_engine", "CYCLES"),
                                                  a.get("samples", 16), a.get("pct", 50))
        if a.get("anim"):
            sc = bpy.context.scene
            summary["animation"] = render.animation(os.path.join(out, "anim", "frame_" if not a.get("video") else "anim_"),
                                                    video=a.get("video", False))
            summary["animation_frames"] = [sc.frame_start, sc.frame_end]
        if a.get("final"):
            summary["final"] = render.still(os.path.join(out, "final.png"))
    except Exception:  # noqa: BLE001
        summary["ok"] = False
        summary["error"] = traceback.format_exc()
        print(summary["error"], file=sys.stderr)
        _write(out, summary)
        return 1

    _write(out, summary)
    print(res["stdout"])
    return 0


def _write(out, summary):
    with open(os.path.join(out, "run.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1, default=str)
    print("BFORGE_SUMMARY " + json.dumps({k: summary.get(k) for k in
                                         ("ok", "seconds", "blend", "report", "previews", "animation", "final", "error")},
                                        ensure_ascii=False, default=str))


code = main()
if code:
    sys.exit(code)
