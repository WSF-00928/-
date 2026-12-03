#!/usr/bin/env python3
"""forge — Claude 가 Blender 를 조종하는 단일 CLI (표준 라이브러리만 사용, Win/macOS/Linux).

  python forge.py doctor                       실행 백엔드 탐지 (Blender 실행파일 / bpy 모듈 / 라이브 브리지)
  python forge.py setup                        Blender 가 없으면 bpy(pip) 가상환경 자동 구성
  python forge.py run build.py -o out [opts]   빌드 스크립트 헤드리스 실행 → .blend + report.json + 프리뷰
  python forge.py live build.py [--keep]       실행 중인 Blender GUI 에 브리지로 전송 (실시간 조작)
  python forge.py exec "python code"           라이브 Blender 에 코드 한 줄 실행
  python forge.py report | screenshot PATH     라이브 씬 리포트 / 뷰포트 캡처
  python forge.py open [file.blend]            Blender GUI 를 브리지 활성 상태로 실행
  python forge.py install-addon                브리지 애드온을 Blender 사용자 애드온에 설치 + 활성화 + 환경설정 저장

run 옵션:
  --preview 1,48,96    프리뷰 렌더 프레임 (기본: 시작 프레임)     --no-preview
  --engine cycles|eevee|workbench (프리뷰 엔진, 기본 cycles: GPU 없는 환경에서도 안전)
  --samples 16  --pct 50   프리뷰 품질                           --bake   물리 캐시 계산
  --anim / --video     애니메이션 PNG 시퀀스 / MP4 렌더           --final  씬 설정 그대로 최종 스틸
  --keep               reset() 생략 (기존 씬 위에 누적)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
from pathlib import Path

for _st in (sys.stdout, sys.stderr):  # Windows 콘솔/파이프에서 한글 깨짐 방지
    try:
        _st.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "_runner.py"
BRIDGE = HERE / "bridge_addon.py"
PORT = int(os.environ.get("BFORGE_PORT", "9877"))
VENV = Path(os.environ.get("BFORGE_VENV", Path.home() / ".cache" / "bforge" / "venv"))

_BLENDER_CANDIDATES = [
    # Windows
    *sorted(Path("C:/Program Files/Blender Foundation").glob("Blender*/blender.exe"), reverse=True),
    *sorted(Path(os.environ.get("LOCALAPPDATA", "C:/x")).glob("Programs/Blender Foundation/Blender*/blender.exe"),
            reverse=True),
    Path("C:/Program Files (x86)/Steam/steamapps/common/Blender/blender.exe"),
    Path("C:/Program Files/Steam/steamapps/common/Blender/blender.exe"),
    # macOS
    Path("/Applications/Blender.app/Contents/MacOS/Blender"),
    # Linux
    Path("/usr/bin/blender"), Path("/snap/bin/blender"), Path("/opt/blender/blender"),
]


# ---------------------------------------------------------------- backend discovery
def find_blender() -> str | None:
    env = os.environ.get("BLENDER_BIN")
    if env and Path(env).exists():
        return env
    which = shutil.which("blender")
    if which:
        return which
    return next((str(p) for p in _BLENDER_CANDIDATES if p.exists()), None)


def _venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def find_bpy_python() -> str | None:
    cands = [os.environ.get("BFORGE_PYTHON"), str(_venv_python()), sys.executable]
    for c in filter(None, cands):
        if Path(c).exists() and subprocess.run([c, "-c", "import bpy"], capture_output=True).returncode == 0:
            return c
    return None


def bridge_alive() -> bool:
    try:
        return _send({"cmd": "ping"}, timeout=2).get("ok", False)
    except OSError:
        return False


def backend() -> tuple[str, list[str]]:
    """(종류, 실행 커맨드 prefix). 우선순위: BLENDER_BIN/blender → bpy 파이썬."""
    b = find_blender()
    if b:
        return "blender", [b, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(RUNNER)]
    py = find_bpy_python()
    if py:
        return "bpy", [py, str(RUNNER)]
    raise SystemExit("Blender 백엔드 없음: BLENDER_BIN 지정 또는 `python forge.py setup` 실행")


# ---------------------------------------------------------------- commands
def cmd_doctor(_):
    info = {"blender_bin": find_blender(), "bpy_python": find_bpy_python(), "bridge": bridge_alive(),
            "bridge_port": PORT}
    try:
        kind, _cmd = backend()
        info["headless_backend"] = kind
    except SystemExit as e:
        info["headless_backend"] = None
        info["hint"] = str(e)
    print(json.dumps(info, ensure_ascii=False, indent=1))


def cmd_setup(args):
    """bpy 휠은 특정 파이썬 버전 전용: bpy 5.x → 3.13, 4.2~4.5 → 3.11."""
    if find_bpy_python() and not args.force:
        print("bpy 이미 사용 가능:", find_bpy_python())
        return
    want = args.bpy
    pyver = "3.11" if want.startswith("4.") else "3.13"
    base = shutil.which(f"python{pyver}") or (sys.executable if sys.version.startswith(pyver) else None)
    if os.name == "nt" and not base and shutil.which("py"):
        base = subprocess.run(["py", f"-{pyver}", "-c", "import sys;print(sys.executable)"],
                              capture_output=True, text=True).stdout.strip() or None
    if not base:
        raise SystemExit(f"Python {pyver} 필요 (bpy {want}). uv 사용 시: uv python install {pyver}")
    VENV.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([base, "-m", "venv", str(VENV)])
    subprocess.check_call([str(_venv_python()), "-m", "pip", "install", "-q", f"bpy=={want}" if want != "latest" else "bpy"])
    print("bpy 설치 완료:", _venv_python())


def cmd_run(args):
    kind, prefix = backend()
    out = Path(args.out).resolve()
    payload = {
        "build": str(Path(args.build).resolve()), "out": str(out), "reset": not args.keep,
        "preview": [] if args.no_preview else _frames(args.preview),
        "preview_engine": args.engine.upper(), "samples": args.samples, "pct": args.pct,
        "bake": args.bake, "anim": args.anim or args.video, "video": args.video, "final": args.final,
    }
    env = {**os.environ, "BFORGE_ARGS": json.dumps(payload)}
    try:
        proc = subprocess.run(prefix, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=args.timeout)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"시간 초과 ({args.timeout}s) — --timeout 증가 또는 --samples/--pct 감소, 시뮬 프레임 축소")
    summary = next((ln[len("BFORGE_SUMMARY "):] for ln in proc.stdout.splitlines()
                    if ln.startswith("BFORGE_SUMMARY ")), None)
    noise = ("Fra:", "Saved:", " | ", "Time:", "Blender quit", "Read prefs", "Warning: ")
    user_out = [ln for ln in proc.stdout.splitlines()
                if ln.strip() and not ln.startswith("BFORGE_SUMMARY")
                and (ln.lstrip().startswith("|") or not any(n in ln for n in noise))]   # 마크다운 표는 유지
    if user_out:
        print("\n".join(user_out[-60:]))
    if summary:
        print("SUMMARY", summary)
    if proc.returncode != 0:
        print(proc.stderr[-6000:], file=sys.stderr)
        raise SystemExit(proc.returncode or 1)
    if not summary:
        print(proc.stderr[-4000:], file=sys.stderr)
        raise SystemExit("러너가 요약을 출력하지 않음 (Blender 비정상 종료 — GPU 없는 환경에서 EEVEE 사용 여부 확인)")


def _frames(spec: str | None) -> list[int]:
    if not spec:
        return [1]
    return [int(x) for x in spec.split(",") if x.strip()]


# ---------------------------------------------------------------- live bridge
def _send(msg: dict, timeout: float = 600) -> dict:
    data = json.dumps({**msg, "scripts_dir": str(HERE)}).encode()
    with socket.create_connection(("127.0.0.1", PORT), timeout=timeout) as s:
        s.sendall(struct.pack(">I", len(data)) + data)
        n = struct.unpack(">I", _recv(s, 4))[0]
        return json.loads(_recv(s, n).decode())


def _recv(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("bridge closed connection")
        buf += chunk
    return buf


def _send_checked(msg: dict) -> dict:
    try:
        return _send(msg)
    except (ConnectionRefusedError, OSError) as e:
        raise SystemExit(f"브리지 연결 실패 (127.0.0.1:{PORT}): {e}\n"
                         "→ Blender 실행 여부 확인, 미설치 시 `python forge.py install-addon` 후 Blender 재시작")


def _print_live(res: dict):
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if not res.get("ok"):
        raise SystemExit(1)


def cmd_live(args):
    _print_live(_send_checked({"cmd": "exec", "file": str(Path(args.build).resolve()), "reset": not args.keep}))


def cmd_exec(args):
    _print_live(_send_checked({"cmd": "exec", "code": args.code, "reset": False}))


def cmd_report(_):
    _print_live(_send_checked({"cmd": "report"}))


def cmd_screenshot(args):
    _print_live(_send_checked({"cmd": "screenshot", "path": str(Path(args.path).resolve())}))


def cmd_open(args):
    b = find_blender()
    if not b:
        raise SystemExit("Blender 실행파일을 찾지 못함 (BLENDER_BIN 설정)")
    cmd = [b] + ([args.file] if args.file else []) + ["--python", str(BRIDGE)]
    subprocess.Popen(cmd, start_new_session=True)
    print(f"Blender 실행 + 브리지 시작 (127.0.0.1:{PORT})")


def cmd_install_addon(_):
    """bridge_addon.py → <Blender 사용자 scripts>/addons/bforge_bridge.py, 활성화 후 환경설정 저장.
    BFORGE_SCRIPTS 를 애드온 옆 설정파일로 기록해 GUI 에서도 bforge 를 찾게 함."""
    b = find_blender()
    if not b:
        raise SystemExit("Blender 실행파일을 찾지 못함 (BLENDER_BIN 설정)")
    code = (
        "import bpy, os, shutil, addon_utils;"
        "d=bpy.utils.user_resource('SCRIPTS', path='addons', create=True);"
        f"shutil.copyfile(r'{BRIDGE}', os.path.join(d,'bforge_bridge.py'));"
        f"open(os.path.join(d,'bforge_bridge.path'),'w',encoding='utf-8').write(r'{HERE}');"
        "addon_utils.modules_refresh();addon_utils.enable('bforge_bridge', default_set=True, persistent=True);"
        "bpy.ops.wm.save_userpref();print('BFORGE_ADDON_OK', d)"
    )
    out = subprocess.run([b, "--background", "--python-expr", code], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    line = next((ln for ln in out.stdout.splitlines() if ln.startswith("BFORGE_ADDON_OK")), None)
    if not line:
        print(out.stdout[-2000:], out.stderr[-2000:])
        raise SystemExit("애드온 설치 실패")
    print(line.replace("BFORGE_ADDON_OK", "설치 완료:"), "→ Blender 실행 시 127.0.0.1:%d 브리지 자동 시작" % PORT)


def cmd_ref(args):
    """레퍼런스 사진 분석/비교 (Blender 의 numpy·이미지 로더 사용). 결과 JSON 출력 + out/ref.json."""
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.action == "analyze":
        body = f"r = ref.public(ref.analyze({args.images[0]!r}))"
    else:
        if len(args.images) != 2:
            raise SystemExit("compare: <사진> <렌더> 두 개 필요")
        diff = str(out / "ref_diff.png")
        body = f"r = ref.compare({args.images[0]!r}, {args.images[1]!r}, diff_path={diff!r})"
    build = out / "_ref_build.py"
    build.write_text("\n".join([
        "import json", "from bforge import ref", body,
        f"open({str(out / 'ref.json')!r}, 'w', encoding='utf-8').write(json.dumps(r, ensure_ascii=False, indent=1))",
        "print('REF', json.dumps(r, ensure_ascii=False))", ""]), encoding="utf-8")
    ns = argparse.Namespace(build=str(build), out=str(out), keep=False, no_preview=True, preview=None, engine="cycles",
                            samples=16, pct=50, bake=False, anim=False, video=False, final=False, timeout=600)
    cmd_run(ns)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    s = sub.add_parser("setup")
    s.add_argument("--bpy", default="5.3.0")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_setup)
    r = sub.add_parser("run")
    r.add_argument("build")
    r.add_argument("-o", "--out", default="out")
    r.add_argument("--preview")
    r.add_argument("--no-preview", action="store_true")
    r.add_argument("--engine", default="cycles")
    r.add_argument("--samples", type=int, default=16)
    r.add_argument("--pct", type=int, default=50)
    r.add_argument("--bake", action="store_true")
    r.add_argument("--anim", action="store_true")
    r.add_argument("--video", action="store_true")
    r.add_argument("--final", action="store_true")
    r.add_argument("--keep", action="store_true")
    r.add_argument("--timeout", type=int, default=3600)
    r.set_defaults(fn=cmd_run)
    lv = sub.add_parser("live")
    lv.add_argument("build")
    lv.add_argument("--keep", action="store_true")
    lv.set_defaults(fn=cmd_live)
    ex = sub.add_parser("exec")
    ex.add_argument("code")
    ex.set_defaults(fn=cmd_exec)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    sc = sub.add_parser("screenshot")
    sc.add_argument("path")
    sc.set_defaults(fn=cmd_screenshot)
    sub.add_parser("install-addon").set_defaults(fn=cmd_install_addon)
    rf = sub.add_parser("ref", help="레퍼런스 사진 분석/비교: ref analyze <img> | ref compare <사진> <렌더>")
    rf.add_argument("action", choices=["analyze", "compare"])
    rf.add_argument("images", nargs="+")
    rf.add_argument("-o", "--out", default="out/ref")
    rf.set_defaults(fn=cmd_ref)
    op = sub.add_parser("open")
    op.add_argument("file", nargs="?")
    op.set_defaults(fn=cmd_open)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
