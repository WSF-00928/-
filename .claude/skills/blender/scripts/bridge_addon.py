"""bforge Bridge — 실행 중인 Blender GUI 를 Claude 가 조종하기 위한 로컬 소켓 서버.

설치: Edit > Preferences > Add-ons > Install from Disk… → 이 파일
     또는 `blender --python bridge_addon.py` (forge.py open)
프로토콜: 127.0.0.1:9877, 4바이트 big-endian 길이 + JSON
  {"cmd":"ping"} | {"cmd":"exec","code"|"file":..., "reset":bool} | {"cmd":"report"}
  {"cmd":"screenshot","path":...} | {"cmd":"save","path":...}
코드는 메인 스레드(bpy.app.timers)에서 실행되어 bpy 접근이 안전하다. 로컬호스트 전용.
"""
bl_info = {
    "name": "bforge Bridge",
    "author": "bforge",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "Background service (127.0.0.1:9877)",
    "description": "Local socket bridge so Claude can drive Blender via bforge",
    "category": "System",
}

import json
import os
import queue
import socket
import struct
import sys
import threading

import bpy

PORT = int(os.environ.get("BFORGE_PORT", "9877"))
def _scripts_dir() -> str:
    """bforge 위치: 환경변수 > 애드온 옆 bforge_bridge.path(install-addon 이 기록) > 이 파일 옆."""
    env = os.environ.get("BFORGE_SCRIPTS")
    if env:
        return env
    marker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bforge_bridge.path")
    if os.path.exists(marker):
        with open(marker, encoding="utf-8") as f:
            return f.read().strip()
    return os.path.dirname(os.path.abspath(__file__))


SCRIPTS_DIR = _scripts_dir()
_jobs: "queue.Queue[tuple[dict, dict, threading.Event]]" = queue.Queue()
_state = {"server": None, "thread": None, "ns": {}}


def _ensure_path(extra: str | None = None):
    """bforge 위치: 요청의 scripts_dir(forge.py 가 전송) > BFORGE_SCRIPTS > 이 파일 옆."""
    for d in (extra, SCRIPTS_DIR):
        if d and d not in sys.path and os.path.isdir(os.path.join(d, "bforge")):
            sys.path.insert(0, d)


def _handle(msg: dict) -> dict:
    _ensure_path(msg.get("scripts_dir"))
    cmd = msg.get("cmd")
    if cmd == "ping":
        return {"ok": True, "blender": bpy.app.version_string, "file": bpy.data.filepath}
    if cmd == "exec":
        from bforge import session
        return session.exec_build(msg.get("file"), msg.get("code"), reset=msg.get("reset", False),
                                  namespace=_state["ns"])
    if cmd == "report":
        from bforge import report
        return {"ok": True, "report": report.collect()}
    if cmd == "save":
        bpy.ops.wm.save_as_mainfile(filepath=msg["path"])
        return {"ok": True, "path": msg["path"]}
    if cmd == "screenshot":
        return _screenshot(msg["path"])
    return {"ok": False, "error": f"unknown cmd {cmd}"}


def _screenshot(path: str) -> dict:
    win = bpy.context.window_manager.windows[0]
    area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), None)
    if area is None:
        return {"ok": False, "error": "no 3D viewport"}
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.screen.screenshot_area(filepath=path)
    return {"ok": True, "path": path}


def _pump():
    while not _jobs.empty():
        msg, out, ev = _jobs.get_nowait()
        try:
            out.update(_handle(msg))
        except Exception as e:  # noqa: BLE001
            import traceback
            out.update({"ok": False, "error": f"{e}\n{traceback.format_exc()}"})
        ev.set()
    return 0.05


def _recv(c, n):
    buf = b""
    while len(buf) < n:
        chunk = c.recv(n - len(buf))
        if not chunk:
            raise ConnectionError
        buf += chunk
    return buf


def _serve(srv: socket.socket):
    while True:
        try:
            conn, _ = srv.accept()
        except OSError:
            return
        with conn:
            try:
                n = struct.unpack(">I", _recv(conn, 4))[0]
                msg = json.loads(_recv(conn, n).decode())
                out, ev = {}, threading.Event()
                _jobs.put((msg, out, ev))
                ev.wait(timeout=3600)
                data = json.dumps(out, default=str).encode()
                conn.sendall(struct.pack(">I", len(data)) + data)
            except (ConnectionError, OSError, ValueError):
                continue


def start():
    if _state["server"]:
        return
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != "nt":  # Windows 의 SO_REUSEADDR 는 포트 중복 점유를 허용하므로 사용하지 않음
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("127.0.0.1", PORT))
    except OSError as e:  # Blender 를 두 개 띄운 경우 등 — 애드온 활성화는 유지
        srv.close()
        print(f"[bforge] port {PORT} in use ({e}); bridge not started in this Blender instance")
        return
    srv.listen(4)
    _state["server"] = srv
    _state["thread"] = threading.Thread(target=_serve, args=(srv,), daemon=True)
    _state["thread"].start()
    if not bpy.app.timers.is_registered(_pump):
        bpy.app.timers.register(_pump, persistent=True)
    print(f"[bforge] bridge listening on 127.0.0.1:{PORT}")


def stop():
    if bpy.app.timers.is_registered(_pump):
        bpy.app.timers.unregister(_pump)
    if _state["server"]:
        _state["server"].close()
        _state["server"] = None


def register():
    start()


def unregister():
    stop()


if __name__ == "__main__":
    start()
