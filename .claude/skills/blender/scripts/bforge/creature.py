"""비인간형 크리처 (사족 보스·짐승): 리그 + 접지 고정 보행 + 게임 액션 클립(대기·이동·공격·포효·피격·사망).

- quadruped(): 정면 −Y, Z-up. root(루트 모션) → pelvis → spine → chest → neck1·2 → head → jaw, 꼬리 n 마디,
  뒷다리 thigh/shin/foot, 앞다리 upperarm/forearm/hand (.L/.R). Unity 는 Generic 리그 (본 이름 자유).
- 모든 클립은 같은 방식으로 굽는다: 프레임마다 몸통 포즈 → 다리는 해석적 2본 IK 로 발목을 목표 지점에 정확히 둠
  (접지 중 발 월드 좌표 고정 → 미끄러짐 0, 액션 중에도 발이 땅에 붙음). 결과는 FK 쿼터니언 키 (제약 없음 → FBX 안전).
- 보행: 스트라이드 = 속도 × 주기, 접지 중 발의 몸 기준 후퇴 속도 = 속도 (구성상 미끄러짐 0). walk(측대보 순서
  LH→LF→RH→RF, 듀티 0.65) / trot(대각 쌍, 듀티 0.5).
- 각 클립은 별도 액션 '<Rig>|<clip>' — arm['bforge_clips'] 에 프레임·루프·측정값(예비동작 s 등) 기록 → unity.export
  (clips=...) 와 페르소나 검사(persona.check(clips=...)) 가 그대로 사용.
"""
from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector

from .core import scene
from .motion import _key_bone, _min_jerk, _rot_local, _smooth, _to_local

LEGS = {"hind.L": ("thigh.L", "shin.L", "foot.L", Vector((0, -1, 0))),
        "hind.R": ("thigh.R", "shin.R", "foot.R", Vector((0, -1, 0))),
        "front.L": ("upperarm.L", "forearm.L", "hand.L", Vector((0, 1, 0))),
        "front.R": ("upperarm.R", "forearm.R", "hand.R", Vector((0, 1, 0)))}   # 마지막 = 무릎/팔꿈치 굽는 방향


def quadruped(name="Beast", shoulder_h=1.4, body_len=1.8, width=0.7, neck_len=0.7, head_len=0.55,
              tail_len=1.4, tail_segments=4, loc=(0, 0, 0)):
    from .rig import armature
    L, Hs, Hh, w = body_len, shoulder_h, shoulder_h * 0.92, width / 2
    yb, yf = L / 2, -L / 2                                   # 골반(뒤) / 가슴(앞)
    # root 는 위(+Z)를 향하게: FBX(Y-up) 에서 본 프레임 = Unity 월드 축 → Generic 루트모션 방향이 그대로 (앞 = +Z).
    # (+Y 로 누우면 Unity 에서 root 회전 −90° X → 앞으로 내딛기가 런타임에 '아래로' 적용됨)
    b = [("root", (0, 0, 0), (0, 0, 0.3 * Hs), None),
         ("pelvis", (0, yb, Hh), (0, yb - L / 3, Hh), "root"),
         ("spine", (0, yb - L / 3, Hh), (0, yf + L / 3, (Hh + Hs) / 2 + 0.04 * Hs), "pelvis"),
         ("chest", (0, yf + L / 3, (Hh + Hs) / 2 + 0.04 * Hs), (0, yf, Hs), "spine"),
         ("neck1", (0, yf, Hs), (0, yf - neck_len * 0.5, Hs + neck_len * 0.35), "chest"),
         ("neck2", (0, yf - neck_len * 0.5, Hs + neck_len * 0.35), (0, yf - neck_len, Hs + neck_len * 0.55), "neck1"),
         ("head", (0, yf - neck_len, Hs + neck_len * 0.55), (0, yf - neck_len - head_len, Hs + neck_len * 0.45), "neck2"),
         ("jaw", (0, yf - neck_len - head_len * 0.2, Hs + neck_len * 0.42),
          (0, yf - neck_len - head_len * 0.95, Hs + neck_len * 0.3), "head")]
    seg = tail_len / max(1, tail_segments)
    prev, p0 = "pelvis", Vector((0, yb, Hh))
    for i in range(tail_segments):
        p1 = p0 + Vector((0, seg * 0.95, -seg * 0.3 * (1 - i / tail_segments)))
        b.append((f"tail{i + 1}", tuple(p0), tuple(p1), prev))
        prev, p0 = f"tail{i + 1}", p1
    for s, x in (("L", w), ("R", -w)):
        kz = Hh * 0.5
        b += [(f"thigh.{s}", (x, yb, Hh), (x, yb - 0.18 * Hh, kz), "pelvis"),
              (f"shin.{s}", (x, yb - 0.18 * Hh, kz), (x, yb + 0.06 * Hh, 0.12 * Hh), f"thigh.{s}"),
              (f"foot.{s}", (x, yb + 0.06 * Hh, 0.12 * Hh), (x, yb - 0.12 * Hh, 0.0), f"shin.{s}"),
              (f"upperarm.{s}", (x * 0.9, yf, Hs * 0.9), (x * 0.95, yf + 0.12 * Hs, Hs * 0.48), "chest"),
              (f"forearm.{s}", (x * 0.95, yf + 0.12 * Hs, Hs * 0.48), (x, yf, 0.1 * Hs), f"upperarm.{s}"),
              (f"hand.{s}", (x, yf, 0.1 * Hs), (x, yf - 0.16 * Hs, 0.0), f"forearm.{s}")]
    arm = armature(name, b, loc)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    arm["bforge_creature"] = {"kind": "quadruped", "shoulder_h": Hs, "body_len": L}
    return arm


# ------------------------------------------------------------------ 포즈 도구
def _aim(arm, bone: str, point: Vector):
    """본의 Y축(머리→꼬리)이 point 를 향하도록 회전 (부모 포즈 반영, 최소 회전)."""
    pb = arm.pose.bones[bone]
    rest = pb.bone.matrix_local
    base = (pb.parent.matrix @ pb.parent.bone.matrix_local.inverted() @ rest) if pb.parent else rest
    head = base.translation
    ydir = base.col[1].xyz.normalized()
    want = (point - head)
    if want.length < 1e-6:
        return
    q = ydir.rotation_difference(want.normalized())
    pb.matrix = Matrix.Translation(head) @ q.to_matrix().to_4x4() @ base.to_3x3().normalized().to_4x4()
    bpy.context.view_layer.update()


def _solve_leg(arm, leg: str, ankle: Vector):
    up, lo, ft, pole = LEGS[leg]
    a = arm.data.bones[up].length
    b = arm.data.bones[lo].length
    hip = arm.pose.bones[up].head.copy()
    d = ankle - hip
    dist = max(abs(a - b) + 1e-4, min(a + b - 1e-4, d.length))
    dn = d.normalized()
    cos_a = (a * a + dist * dist - b * b) / (2 * a * dist)
    al = math.acos(max(-1.0, min(1.0, cos_a)))
    n = (pole - dn * pole.dot(dn))
    n = n.normalized() if n.length > 1e-6 else Vector((0, 0, 1))
    knee = hip + dn * (math.cos(al) * a) + n * (math.sin(al) * a)
    _aim(arm, up, knee)
    _aim(arm, lo, hip + dn * dist)
    rest_dir = arm.data.bones[ft].matrix_local.col[1].xyz          # 발은 휴지 방향 유지 (땅에 평평)
    _aim(arm, ft, arm.pose.bones[ft].head + rest_dir * arm.data.bones[ft].length)


def _rest_ankles(arm) -> dict:
    return {leg: arm.data.bones[lo].tail_local.copy() for leg, (_, lo, _, _) in LEGS.items()}


def clip_info(arm) -> dict:
    """arm['bforge_clips'] → 순수 파이썬 dict (JSON 직렬화 가능)."""
    c = arm.get("bforge_clips")
    return c.to_dict() if hasattr(c, "to_dict") else dict(c or {})


def _new_action(arm, clip: str):
    arm.animation_data_create()
    for pb in arm.pose.bones:
        pb.location, pb.rotation_quaternion = Vector(), (1, 0, 0, 0)
    act = bpy.data.actions.new(f"{arm.name}|{clip}")
    act.use_fake_user = True
    arm.animation_data.action = act
    return act


def bake_clip(arm, clip: str, frames: int, fn, loop=False, meta: dict | None = None):
    """frames 개 프레임을 fn(t)->{'root':Vector,'pelvis':Vector,'rot':{bone:[(axis,deg)...]},'feet':{leg:Vector}} 로 굽기.
    다리는 항상 IK 로 발목 = 휴지 발목 + root + feet[leg]."""
    sc = scene()
    fps = sc.render.fps
    act = _new_action(arm, clip)
    rest = _rest_ankles(arm)
    bones_keyed = set()
    for f in range(1, frames + 1):
        t = (f - 1) / fps
        p = fn(t)
        root = Vector(p.get("root", (0, 0, 0)))
        _key_bone(arm, "root", f, _to_local(arm, "root", root))
        _key_bone(arm, "pelvis", f, _to_local(arm, "pelvis", Vector(p.get("pelvis", (0, 0, 0)))),
                  _rot_local(arm, "pelvis", *p.get("rot", {}).get("pelvis", [])))
        for bone, rots in p.get("rot", {}).items():
            if bone != "pelvis" and bone in arm.pose.bones:
                _key_bone(arm, bone, f, None, _rot_local(arm, bone, *rots))
                bones_keyed.add(bone)
        bpy.context.view_layer.update()
        for leg in LEGS:
            _solve_leg(arm, leg, rest[leg] + root + Vector(p.get("feet", {}).get(leg, (0, 0, 0))))
            for bn in LEGS[leg][:3]:
                _key_bone(arm, bn, f, None, arm.pose.bones[bn].rotation_quaternion.copy())
    info = {"action": act.name, "frames": [1, frames], "loop": loop, "seconds": round((frames - 1) / fps, 3),
            **(meta or {})}
    clips = clip_info(arm)
    clips[clip] = info
    arm["bforge_clips"] = clips
    return act


# ------------------------------------------------------------------ 클립
def gait(arm, speed=1.5, gait_kind="walk", cycles=1, lift=None) -> dict:
    """한 주기(루프) 보행. 반환: 측정값(stride, period, foot_slide_m)."""
    fps = scene().render.fps
    Hs = arm["bforge_creature"]["shoulder_h"]
    leg = Hs
    stride_target = (0.75 if gait_kind == "walk" else 1.0) * leg   # 다리 도달 한계 내 (실측: 1.1 → 2.3 cm 미끄럼, 0.75 → 0)
    n = max(8, round(stride_target / speed * fps))      # 주기 프레임 (정수) → 스트라이드 = 속도 × 주기
    T = n / fps
    stride = speed * T
    duty = 0.65 if gait_kind == "walk" else 0.5
    phase = ({"hind.L": 0.0, "front.L": 0.25, "hind.R": 0.5, "front.R": 0.75} if gait_kind == "walk" else
             {"hind.L": 0.0, "front.R": 0.0, "hind.R": 0.5, "front.L": 0.5})
    lift = lift if lift is not None else 0.12 * leg

    def fn(t):
        feet = {}
        for lg, ph in phase.items():
            u = (t / T + ph) % 1.0
            if u < duty:                                   # 접지: 몸 기준으로 속도만큼 뒤로 (월드 고정)
                feet[lg] = (0, stride * (u - duty / 2), 0)
            else:                                          # 스윙: 최소 저크로 앞으로 + 아치
                s = (u - duty) / (1 - duty)
                y = stride * (duty / 2) + (-stride * duty) * _min_jerk(s)
                feet[lg] = (0, y, lift * math.sin(math.pi * s))
        w = 2 * math.pi * t / T
        return {"root": (0, -speed * t, 0),
                "pelvis": (0, 0, -0.015 * leg * math.cos(2 * w)),
                "rot": {"pelvis": [("Z", 3 * math.sin(w))], "chest": [("Z", -3 * math.sin(w))],
                        "neck1": [("X", 2 * math.sin(2 * w))], "head": [("X", -2 * math.sin(2 * w))],
                        "tail1": [("Z", 8 * math.sin(w))], "tail2": [("Z", 10 * math.sin(w - 0.6))],
                        "tail3": [("Z", 12 * math.sin(w - 1.2))], "tail4": [("Z", 14 * math.sin(w - 1.8))]},
                "feet": feet}
    frames = n * cycles + 1
    bake_clip(arm, "move", frames, fn, loop=True,
              meta={"speed_mps": speed, "stride_m": round(stride, 3), "period_s": round(T, 3), "gait": gait_kind,
                    "leg_m": round(leg, 3)})
    slide = foot_slide(arm, "move", duty, phase, T)
    clips = clip_info(arm)
    clips["move"] = {**clips["move"], "foot_slide_m": slide}
    arm["bforge_clips"] = clips
    return clips["move"]


def foot_slide(arm, clip, duty, phase, T) -> float:
    """접지 구간 동안 발목 월드 위치 최대 이동 (m)."""
    sc = scene()
    fps = sc.render.fps
    info = arm["bforge_clips"][clip]
    arm.animation_data.action = bpy.data.actions[info["action"]]
    worst = 0.0
    for lg, ph in phase.items():
        lo = LEGS[lg][1]
        anchor = None
        for f in range(info["frames"][0], info["frames"][1] + 1):
            t = (f - 1) / fps
            u = (t / T + ph) % 1.0
            if 0.05 < u < duty - 0.05:
                sc.frame_set(f)
                p = arm.matrix_world @ arm.pose.bones[lo].tail
                if anchor is None:
                    anchor = p
                worst = max(worst, (p - anchor).xy.length)
            else:
                anchor = None
    return round(worst, 4)


def idle(arm, seconds=3.0, breath_hz=0.33):
    fps = scene().render.fps
    n = round(seconds * fps) + 1
    T = (n - 1) / fps
    hz = round(breath_hz * T) / T                          # 루프 이음새가 맞도록 정수 주기

    def fn(t):
        b = math.sin(2 * math.pi * hz * t)
        return {"pelvis": (0, 0, -0.01 * b), "rot": {"chest": [("X", 1.5 * b)], "neck1": [("X", -1.5 * b)],
                "head": [("Z", 4 * math.sin(2 * math.pi * t / T))], "jaw": [("X", 2 + 2 * b)],
                "tail2": [("Z", 6 * math.sin(2 * math.pi * t / T))], "tail3": [("Z", 9 * math.sin(2 * math.pi * t / T - 0.8))]}}
    bake_clip(arm, "idle", n, fn, loop=True, meta={"breath_hz": round(hz, 3)})


def attack(arm, windup_s=1.0, strike_s=0.2, recover_s=0.8, lunge=None):
    """앞발 내려찍기 + 물기. 예비동작(windup) 동안 상체를 들어 올려 텔레그래프 → 짧은 타격 → 회복.
    제자리 동작: root 는 고정, 내딛기(lunge)는 골반(몸통)이 심어 둔 발 위로 이동 + 내려찍는 앞발만 앞으로.
    (root 에 넣으면 Unity Animator 전이 블렌드가 복귀 구간을 잘라 공격마다 ~0.3 m 씩 앞으로 밀림 — 실측)"""
    fps = scene().render.fps
    Hs = arm["bforge_creature"]["shoulder_h"]
    lunge = lunge if lunge is not None else 0.25 * Hs
    t1, t2, t3 = windup_s, windup_s + strike_s, windup_s + strike_s + recover_s
    n = round(t3 * fps) + 1

    def fn(t):
        if t <= t1:
            k, s = _smooth(t / t1), 0.0
        elif t <= t2:
            k, s = 1 - _min_jerk((t - t1) / strike_s), _min_jerk((t - t1) / strike_s)
        else:
            k, s = 0.0, 1 - _smooth((t - t2) / recover_s)
        rear = 18 * k - 6 * s                              # 들어 올림(+) / 내려찍음(−)
        return {"pelvis": (0, 0.05 * Hs * k - lunge * s, -0.08 * Hs * k),
                "rot": {"pelvis": [("X", rear * 0.6)], "spine": [("X", rear * 0.5)], "chest": [("X", rear * 0.4)],
                        "neck1": [("X", 10 * k - 25 * s)], "head": [("X", 12 * k - 10 * s)], "jaw": [("X", 25 * k + 35 * s)],
                        "tail1": [("X", -8 * k)], "tail2": [("X", -6 * k)]},
                "feet": {"front.L": (0, -0.1 * Hs * k - 0.15 * Hs * s - lunge * s, 0.45 * Hs * k),
                         "front.R": (0, -0.05 * Hs * k, 0.05 * Hs * k)}}
    bake_clip(arm, "attack", n, fn, meta={"windup_s": round(windup_s, 3), "strike_s": strike_s, "recover_s": round(recover_s, 3),
                                          "hit_frame": round(t2 * fps) + 1})


def roar(arm, seconds=1.8):
    fps = scene().render.fps
    n = round(seconds * fps) + 1

    def fn(t):
        k = math.sin(math.pi * min(1.0, t / seconds)) ** 0.6
        shake = 3 * math.sin(2 * math.pi * 9 * t) * k
        return {"pelvis": (0, 0.04, -0.05 * k), "rot": {"chest": [("X", 10 * k)], "neck1": [("X", 20 * k)],
                "neck2": [("X", 12 * k), ("Z", shake)], "head": [("X", 15 * k)], "jaw": [("X", 45 * k)],
                "tail1": [("X", 10 * k)], "tail2": [("X", 8 * k)]}}
    bake_clip(arm, "roar", n, fn, meta={"duration_s": round((n - 1) / fps, 3)})


def hit(arm, seconds=0.4):
    fps = scene().render.fps
    n = round(seconds * fps) + 1

    def fn(t):
        k = math.exp(-t / (seconds * 0.35)) * math.sin(math.pi * min(1.0, t / (seconds * 0.25)))
        return {"pelvis": (0, 0.06 * k, 0), "rot": {"chest": [("Z", 8 * k), ("X", -6 * k)], "neck1": [("Z", 14 * k)],
                                                     "head": [("Z", 10 * k)], "jaw": [("X", 15 * k)]}}
    bake_clip(arm, "hit", n, fn, meta={"duration_s": round((n - 1) / fps, 3)})


def death(arm, seconds=2.4):
    fps = scene().render.fps
    Hs = arm["bforge_creature"]["shoulder_h"]
    n = round(seconds * fps) + 1

    def fn(t):
        k = _smooth(min(1.0, t / (seconds * 0.75)))
        return {"pelvis": (0.1 * Hs * k, 0, -0.42 * Hs * k),
                "rot": {"pelvis": [("Y", 35 * k)], "spine": [("Y", 10 * k)], "chest": [("Y", 15 * k), ("X", -10 * k)],
                        "neck1": [("X", -25 * k)], "head": [("X", -15 * k), ("Y", 10 * k)], "jaw": [("X", 20 * k)],
                        "tail1": [("X", -10 * k)], "tail2": [("Z", 20 * k)]},
                "feet": {"front.R": (0.15 * Hs * k, 0, 0.1 * Hs * k), "hind.R": (0.15 * Hs * k, 0, 0.05 * Hs * k)}}
    bake_clip(arm, "death", n, fn, meta={"duration_s": round((n - 1) / fps, 3)})


def all_clips(arm, spec_clips: dict | None = None, speed=None) -> dict:
    """페르소나 스펙의 clips 목표(예비동작·속도·길이)대로 6개 클립 생성. 반환: persona.check 용 측정값."""
    c = spec_clips or {}
    mid = lambda r, d: (r[0] + r[1]) / 2 if isinstance(r, (tuple, list)) else d  # noqa: E731
    idle(arm)
    gait(arm, speed or c.get("move", {}).get("speed_mps", 1.5))
    attack(arm, windup_s=mid(c.get("attack", {}).get("windup_s"), 1.0), recover_s=mid(c.get("attack", {}).get("recover_s"), 0.8))
    roar(arm, mid(c.get("roar", {}).get("duration_s"), 1.8))
    hit(arm, mid(c.get("hit", {}).get("duration_s"), 0.4))
    death(arm, mid(c.get("death", {}).get("duration_s"), 2.4))
    arm.animation_data.action = bpy.data.actions[arm["bforge_clips"]["idle"]["action"]]
    return clip_info(arm)
