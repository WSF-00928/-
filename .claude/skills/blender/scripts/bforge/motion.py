"""생체역학 기반 캐릭터 모션 엔진 (rig.biped 리그 전용, IK 다리 자동 구성).

보행/달리기 (gait)
- 보폭: Alexander(1984) 동적 상사  λ/l = 2.3 · Fr^0.3,  Fr = v²/(g·l)  (l = 다리 길이)
- 보행→달리기 전환 Fr ≈ 0.5, 듀티비 β: 걷기 0.6~0.65(양발 지지기 존재) / 달리기 0.3~0.4(체공기)
- 발 접지 고정: 접지 중 발목·발끝 월드 좌표 완전 고정 (foot slide = 0, report 로 검증)
- 힐-토 롤: 뒤꿈치 착지(발끝 들림) → 발바닥 전체 → 뒤꿈치 들림(발끝 피벗) → 토오프, 피벗점 고정
- 스윙: 최소 저크(min-jerk) 궤적 + 지면 클리어런스 아치 (달리기는 뒤꿈치가 엉덩이 쪽으로 높게)
- 골반: 수직 진동 2회/주기 (걷기 = 역진자 → 지지 중간 최고점, 달리기 = 스프링-질량 → 최저점),
  좌우 이동(지지발 쪽), 수평 회전(스윙다리 쪽 전진), 기울기(스윙측 하강), 다리 길이 도달성 자동 보정
- 상체: 흉곽 역회전, 팔 반대 위상 스윙 + 위상 지연(follow-through), 팔꿈치 굴곡(달리기 ~90°),
  속도 비례 전경사, 머리 시선 안정화(골반/흉곽 회전 상쇄)
기타: idle(호흡 0.25Hz·체중 이동·미세 흔들림), jump(예비동작 → 탄도 포물선 → 착지 충격흡수 감쇠진동)
"""
from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from .compat import override
from .core import scene, select_only

G = 9.81
AX = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0)), "Z": Vector((0, 0, 1))}


# ================================================================ rig prep
def setup_leg_ik(arm):
    """foot_ctrl.L/R (IK 타깃·발 회전), knee_pole.L/R 본 추가 + IK 구성 + pole 각 자동 보정."""
    if "foot_ctrl.L" in arm.data.bones:
        return arm
    select_only([arm])
    with bpy.context.temp_override(**override(arm)):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.data.edit_bones
        for s in ("L", "R"):
            foot, shin = eb[f"foot.{s}"], eb[f"shin.{s}"]
            c = eb.new(f"foot_ctrl.{s}")
            c.head, c.tail, c.roll = foot.head.copy(), foot.tail.copy(), foot.roll
            c.parent, c.use_deform = eb["root"], False
            foot.use_connect = False
            foot.parent = c
            p = eb.new(f"knee_pole.{s}")
            kh = shin.head.copy()
            p.head = (kh.x, kh.y - 0.6, kh.z)
            p.tail = (kh.x, kh.y - 0.7, kh.z)
            p.parent, p.use_deform = eb["root"], False
        bpy.ops.object.mode_set(mode="OBJECT")
    for s in ("L", "R"):
        ik = arm.pose.bones[f"shin.{s}"].constraints.new("IK")
        ik.target, ik.subtarget = arm, f"foot_ctrl.{s}"
        ik.pole_target, ik.pole_subtarget = arm, f"knee_pole.{s}"
        ik.chain_count = 2
        ik.pole_angle = _calibrate_pole(arm, s, ik)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm


def _calibrate_pole(arm, s, ik) -> float:
    """무릎이 정면(-Y)으로 가장 잘 굽는 pole 각 탐색."""
    ctrl = arm.pose.bones[f"foot_ctrl.{s}"]
    ctrl.location = _to_local(arm, f"foot_ctrl.{s}", Vector((0, 0.05, 0.25)))  # 발을 들어 무릎 굽힘
    best, best_a = 1e9, -math.pi / 2
    for deg in range(-180, 180, 15):
        ik.pole_angle = math.radians(deg)
        bpy.context.view_layer.update()
        knee = arm.matrix_world @ arm.pose.bones[f"shin.{s}"].head
        hip = arm.matrix_world @ arm.pose.bones[f"thigh.{s}"].head
        score = knee.y + 3 * abs(knee.x - hip.x)   # 앞(-Y)으로, 옆으로 벌어지지 않게
        if score < best:
            best, best_a = score, ik.pole_angle
    ctrl.location = (0, 0, 0)
    bpy.context.view_layer.update()
    return best_a


def _rest3(arm, bone) -> Matrix:
    return arm.data.bones[bone].matrix_local.to_3x3()


def _to_local(arm, bone, v_arm: Vector) -> Vector:
    """아마추어 공간 이동량 → 포즈 본 로컬 location."""
    return _rest3(arm, bone).inverted() @ Vector(v_arm)


def _rot_local(arm, bone, *axis_deg) -> Quaternion:
    """아마추어 공간 축 회전들(('X',deg),('Z',deg)...)을 본 로컬 쿼터니언으로 (적용 순서대로 합성)."""
    m = _rest3(arm, bone)
    q = Quaternion()
    for axis, deg in axis_deg:
        q = Quaternion(AX[axis], math.radians(deg)) @ q
    return (m.inverted().to_quaternion() @ q @ m.to_quaternion()).normalized()


def _key_bone(arm, bone, f, loc: Vector | None = None, rot: Quaternion | None = None):
    pb = arm.pose.bones[bone]
    if loc is not None:
        pb.location = loc
        pb.keyframe_insert("location", frame=f)
    if rot is not None:
        pb.rotation_mode = "QUATERNION"
        prev = pb.rotation_quaternion.copy()
        if prev.dot(rot) < 0:  # 쿼터니언 부호 연속성
            rot = -rot
        pb.rotation_quaternion = rot
        pb.keyframe_insert("rotation_quaternion", frame=f)


def _min_jerk(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u ** 3 * (10 - 15 * u + 6 * u * u)


def _smooth(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def _dims(arm) -> dict:
    b = arm.data.bones
    hip = b["thigh.L"].head_local
    knee = b["shin.L"].head_local
    ankle = b["shin.L"].tail_local
    toe = b["foot.L"].tail_local
    leg = (knee - hip).length + (ankle - knee).length
    return {"hip": hip.copy(), "ankle": ankle.copy(), "toe": toe.copy(), "leg": leg,
            "ankle_h": ankle.z, "foot_len": (toe - ankle).length, "pelvis_w": abs(hip.x)}


# ================================================================ gait
def gait_params(speed: float, leg: float, mode: str = "auto") -> dict:
    fr = speed * speed / (G * leg)
    run = (fr > 0.5) if mode == "auto" else mode == "run"
    stride = leg * 2.3 * fr ** 0.3                       # Alexander 1984
    T = stride / speed
    duty = (0.66 - 0.04 * speed) if not run else max(0.28, 0.42 - 0.025 * speed)
    return {"run": run, "froude": fr, "stride": stride, "period": T, "duty": max(0.55, duty) if not run else duty,
            "cadence_spm": 120 / T}


def gait(arm, speed=1.4, start=1, end: int | None = None, mode="auto", in_place=False,
         direction_deg=0.0, step_width=None, arm_swing=None, lean=None, clearance=None,
         heel_strike=None, toe_off=None):
    """걷기/달리기. speed m/s (걷기 1.0~1.8, 조깅 2.5~3.5, 전력질주 6~9).

    in_place=True: 제자리(게임 루프용, 주기가 정수 프레임이 되도록 속도 미세조정 + Cycles 루프)
    direction_deg: 진행 방향 (0 = -Y 정면)
    반환: 사용된 파라미터 dict (stride, period, cadence, froude ...)
    """
    setup_leg_ik(arm)
    sc = scene()
    fps = sc.render.fps
    end = end or sc.frame_end
    d = _dims(arm)
    p = gait_params(speed, d["leg"], mode)
    run, T, beta = p["run"], p["period"], p["duty"]
    if in_place:  # 정수 프레임 주기
        n = max(8, round(T * fps))
        T = n / fps
        speed = p["stride"] / T
        end = start + n
    vfac = min(1.0, speed / (6.0 if run else 1.8))
    sw = step_width if step_width is not None else (0.035 if run else 0.055)
    arm_amp = arm_swing if arm_swing is not None else (25 + 30 * vfac if run else 12 + 14 * vfac)
    lean_deg = lean if lean is not None else (6 + 8 * vfac if run else 1.5 + 2 * vfac)
    clr = clearance if clearance is not None else (0.12 + 0.25 * vfac if run else 0.03 + 0.03 * vfac)
    hs = heel_strike if heel_strike is not None else (6.0 if run else 15.0)
    to = toe_off if toe_off is not None else (30.0 if run else 22.0)
    pel_rot = 3.0 + 3.5 * vfac if not run else 5.0 + 4 * vfac
    bob = (0.02 + 0.02 * vfac) if not run else (0.04 + 0.04 * vfac)

    yaw = math.radians(direction_deg)
    R_yaw = Matrix.Rotation(yaw, 3, "Z")
    fwd = R_yaw @ Vector((0, -1, 0))
    root0 = arm.location.copy()

    # 다리 도달성: 접지 순간 엉덩이-발목 거리 ≤ 0.97·다리길이 되도록 골반 높이 보정
    half = p["stride"] * beta / 2
    hip_h = d["hip"].z
    reach = math.sqrt(max(1e-6, (0.97 * d["leg"]) ** 2 - half ** 2)) + d["ankle_h"]
    # 이중지지(골반 최저점) 시점에 요구 → 수직 진동 진폭만큼 이미 내려가 있음
    drop = max(0.0, hip_h - reach - bob) + (0.03 if run else 0.0)

    heel_back, ball_fwd = 0.25 * d["foot_len"], 0.75 * d["foot_len"]

    def pelvis(t):
        """(좌우 sway, 수직 오프셋) — 걷기=역진자(지지 중간 최고), 달리기=스프링-질량(지지 중간 최저)."""
        ph = (t / T) % 1.0
        ph2 = 4 * math.pi * (ph - beta / 2)
        z = (bob * 0.5 * (math.cos(ph2) - 1)) if not run else (-bob * 0.5 * (math.cos(ph2) + 1) + bob * 0.3)
        sway = (0.022 if not run else 0.01) * math.cos(2 * math.pi * (ph - beta / 2))
        return sway, z - drop

    def root_at(t):
        return Vector((0, 0, 0)) if in_place else fwd * (speed * t)

    def foot_state(t, side):
        """(ankle_world_offset, pitch_deg[+ = 발끝 들림], in_stance)"""
        ph0 = 0.0 if side == "L" else 0.5
        cyc = (t / T) - ph0
        k = math.floor(cyc)
        u = cyc - k                     # 0 = 착지
        x_lat = (1 if side == "L" else -1) * sw
        lat = R_yaw @ Vector((x_lat, 0, 0))

        def plant(kk):                  # kk 번째 착지의 발목(평발) 위치: 지지 중간에 엉덩이 아래
            t_mid = (kk + ph0 + beta / 2) * T
            return root_at(t_mid) + lat + Vector((0, 0, d["ankle_h"]))

        def stance_pose(kk, uu, want_contact=False):
            a = plant(kk)
            contact = ("flat", a - Vector((0, 0, d["ankle_h"])))
            heel_off = 0.55 if not run else 0.35
            if uu < 0.15:                                           # 뒤꿈치 착지 → 발바닥
                pitch = hs * (1 - _smooth(uu / 0.15))
                pivot = a + fwd * (-heel_back) - Vector((0, 0, d["ankle_h"]))
                contact = ("heel", pivot)
            elif uu < heel_off:
                pitch, pivot = 0.0, None
            else:                                                   # 뒤꿈치 들림 → 토오프
                pitch = -to * _smooth((uu - heel_off) / (1 - heel_off))
                pivot = a + fwd * ball_fwd - Vector((0, 0, d["ankle_h"]))
                contact = ("ball", pivot)
            if pivot is not None and pitch:
                rel = a - pivot
                # 축 = fwd×Z (양의 pitch = 발끝 들림), 피벗(뒤꿈치/볼) 고정 회전
                rot = Matrix.Rotation(math.radians(pitch), 3, fwd.cross(Vector((0, 0, 1))).normalized())
                a = pivot + rot @ rel
            return (a, pitch, contact) if want_contact else (a, pitch)

        if u < beta:
            a, pitch, contact = stance_pose(k, u / beta, True)
            return a, pitch, contact
        # 스윙
        s = (u - beta) / (1 - beta)
        a0, p0 = stance_pose(k, 1.0)
        a1, p1 = stance_pose(k + 1, 0.0)
        m = _min_jerk(s)
        a = a0.lerp(a1, m)
        # 들어올림: 토오프 직후 빠르게 상승(달리기는 뒤꿈치 킥, 정점 s≈0.3)
        lift = clr * math.sin(math.pi * min(1.0, s ** (0.6 if run else 0.8)))
        a.z += lift
        # 다리 길이 제약: 엉덩이-발목 거리 ≤ 0.98·l 이 되도록 발을 들어 올림 (과신전 방지)
        sway_t, pz = pelvis(t)
        hip_w = (root_at(t) + R_yaw @ Vector((sway_t + (1 if side == "L" else -1) * d["pelvis_w"], 0,
                                               hip_h + pz)))
        lim = 0.98 * d["leg"]
        dv = a - hip_w
        if dv.length > lim:
            horiz = Vector((dv.x, dv.y, 0)).length
            if horiz < lim:
                a.z = hip_w.z - math.sqrt(lim * lim - horiz * horiz)
            else:
                a = hip_w + dv.normalized() * lim
        pitch = p0 + (p1 - p0) * _smooth(s) + (8.0 if not run else 0.0) * math.sin(math.pi * s)
        return a, pitch, None

    sc.frame_set(start)
    stance_log = {"L": [], "R": []}
    for f in range(start, end + 1):
        t = (f - start) / fps
        phL = (t / T) % 1.0
        # 루트 이동
        if not in_place:
            arm.location = root0 + root_at(t)
            arm.keyframe_insert("location", frame=f)
        arm.rotation_euler.z = yaw
        rt = root_at(t)
        for s in ("L", "R"):
            a, pitch, st = foot_state(t, s)
            local = R_yaw.inverted() @ (a - rt)                  # 아마추어 공간
            rest_head = arm.data.bones[f"foot_ctrl.{s}"].head_local
            _key_bone(arm, f"foot_ctrl.{s}", f, _to_local(arm, f"foot_ctrl.{s}", local - rest_head),
                      _rot_local(arm, f"foot_ctrl.{s}", ("X", -pitch)))
            if st:
                stance_log[s].append((f, st[0], st[1].copy()))
        # 골반
        ph2 = 4 * math.pi * (phL - beta / 2)
        sway, pz = pelvis(t)
        _key_bone(arm, "hips", f, _to_local(arm, "hips", Vector((sway, 0, pz))),
                  _rot_local(arm, "hips", ("Z", -pel_rot * math.cos(2 * math.pi * phL)),
                             ("Y", -(4.0 if not run else 2.5) * math.cos(2 * math.pi * (phL - beta / 2)))))
        # 상체
        counter = 0.7 * pel_rot * math.cos(2 * math.pi * phL)
        _key_bone(arm, "spine", f, None, _rot_local(arm, "spine", ("X", lean_deg * 0.5),
                                                      ("Z", counter * 0.5)))
        _key_bone(arm, "chest", f, None, _rot_local(arm, "chest", ("X", lean_deg * 0.5 - 1.0 * math.cos(ph2)),
                                                      ("Z", counter * 0.8)))
        # 머리 안정화: 상체 회전/경사 상쇄 → 시선 수평 유지
        _key_bone(arm, "neck", f, None, _rot_local(arm, "neck", ("X", -lean_deg * 0.6),
                                                     ("Z", -counter * 0.6)))
        _key_bone(arm, "head", f, None, _rot_local(arm, "head", ("X", -lean_deg * 0.4 + 0.8 * math.cos(ph2)),
                                                     ("Z", -counter * 0.3)))
        # 팔: 반대 위상 + 지연(lag) + 팔꿈치
        lag = 0.06
        for s, sign in (("L", 1), ("R", -1)):
            ang = sign * arm_amp * math.cos(2 * math.pi * (phL - lag))   # +는 뒤로
            elbow = (-85 - 10 * math.sin(2 * math.pi * (phL - lag) * sign)) if run else \
                (-12 - 10 * max(0.0, -sign * math.cos(2 * math.pi * (phL - lag))))
            _key_bone(arm, f"upper_arm.{s}", f, None, _rot_local(arm, f"upper_arm.{s}", ("X", ang),
                                                                  ("Y", sign * -6)))
            _key_bone(arm, f"forearm.{s}", f, None, _rot_local(arm, f"forearm.{s}", ("X", elbow)))
    _linearize(arm)
    if in_place:
        from .anim import loop
        loop(arm)
    sc.frame_set(start)
    slide = {s: _slide(log) for s, log in stance_log.items()}
    info = {**p, "speed": round(speed, 3), "period_frames": round(T * fps, 2), "hip_drop": round(drop, 3),
            "foot_slide_max_m": max(slide.values()), "frames": [start, end]}
    arm["bforge_gait"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()}
    return info


def _slide(log) -> float:
    """접지 중 '접촉점'(뒤꿈치/발바닥/볼) 수평 미끄러짐 최대값. 같은 접촉 유형의 연속 프레임만 비교."""
    worst = 0.0
    for (f0, c0, p0), (f1, c1, p1) in zip(log, log[1:]):
        if f1 - f0 == 1 and c0 == c1:
            dxy = Vector((p1.x - p0.x, p1.y - p0.y)).length
            if dxy < 0.2:  # 0.2m 이상 = 다음 발자국
                worst = max(worst, dxy)
    return round(worst, 5)


def _linearize(arm):
    from .compat import fcurves_of
    for fc in fcurves_of(arm):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def verify_feet(arm, start=None, end=None) -> dict:
    """평가된 포즈 기준 검증: IK 도달 오차(발목↔타깃)와 접지 중 발 미끄러짐."""
    sc = scene()
    start = start or sc.frame_start
    end = end or sc.frame_end
    err = 0.0
    for f in range(start, end + 1, 2):
        sc.frame_set(f)
        for s in ("L", "R"):
            ankle = arm.matrix_world @ arm.pose.bones[f"shin.{s}"].tail
            tgt = arm.matrix_world @ arm.pose.bones[f"foot_ctrl.{s}"].head
            err = max(err, (ankle - tgt).length)
    sc.frame_set(start)
    return {"ik_reach_error_max_m": round(err, 4)}


# ================================================================ idle / jump
def idle(arm, start=1, end=None, breath_hz=0.25, sway_hz=0.08, seed=0):
    """서 있기: 호흡(흉곽 팽창·어깨 상승), 체중 이동, 머리 미세 움직임."""
    setup_leg_ik(arm)
    sc = scene()
    fps = sc.render.fps
    end = end or sc.frame_end
    ph = seed * 1.7
    for f in range(start, end + 1):
        t = (f - start) / fps
        b = math.sin(2 * math.pi * breath_hz * t + ph)
        w = math.sin(2 * math.pi * sway_hz * t + ph)
        _key_bone(arm, "hips", f, _to_local(arm, "hips", Vector((0.015 * w, 0, -0.01 + 0.003 * b))),
                  _rot_local(arm, "hips", ("Y", 2.0 * w)))
        _key_bone(arm, "chest", f, None, _rot_local(arm, "chest", ("X", -1.2 * b), ("Y", -1.5 * w)))
        for s, sign in (("L", 1), ("R", -1)):
            _key_bone(arm, f"shoulder.{s}", f, None, _rot_local(arm, f"shoulder.{s}", ("Y", sign * -1.5 * b)))
            _key_bone(arm, f"upper_arm.{s}", f, None, _rot_local(arm, f"upper_arm.{s}", ("X", 2 * b), ("Y", sign * -4)))
            _key_bone(arm, f"foot_ctrl.{s}", f, Vector(), Quaternion())
        _key_bone(arm, "head", f, None, _rot_local(arm, "head", ("X", 1.5 * math.sin(0.7 * t + ph)),
                                                     ("Z", 3 * math.sin(0.31 * t + 2 + ph))))
    _linearize(arm)


def jump(arm, height=0.5, start=1, forward=0.0, crouch=0.18):
    """제자리/전방 점프. 체공은 실제 탄도 (v0=√(2gh), t_air=2v0/g).

    단계: 예비 굽힘(0.25s) → 추진(0.12s, 팔 스윙 업) → 탄도 체공(다리 접음) → 착지 흡수(감쇠 진동 0.5s)
    반환: {'takeoff_frame','land_frame','air_time_s'}
    """
    setup_leg_ik(arm)
    fps = scene().render.fps
    v0 = math.sqrt(2 * G * height)
    t_air = 2 * v0 / G
    f_crouch = round(0.25 * fps)
    f_push = max(2, round(0.12 * fps))
    f_air = max(2, round(t_air * fps))
    f_land = round(0.5 * fps)
    f0 = start
    f_to = f0 + f_crouch + f_push
    f_ld = f_to + f_air
    vx = forward / max(t_air, 1e-3)
    for f in range(f0, f_ld + f_land + 1):
        if f < f0 + f_crouch:                           # 예비동작
            u = _smooth((f - f0) / f_crouch)
            hz, arms, tuck, x = -crouch * u, 35 * u, 0.0, 0.0
        elif f < f_to:                                  # 추진
            u = _smooth((f - f0 - f_crouch) / f_push)
            hz, arms, tuck, x = -crouch * (1 - u) + 0.04 * u, 35 - 190 * u, 0.0, 0.0
        elif f < f_ld:                                  # 탄도
            t = (f - f_to) / fps
            hz = 0.04 + v0 * t - 0.5 * G * t * t
            u = math.sin(math.pi * (f - f_to) / f_air)
            arms, tuck, x = -155 + 40 * u, 0.25 * u, vx * t
        else:                                           # 착지 흡수 (감쇠 진동)
            t = (f - f_ld) / fps
            hz = -crouch * 1.2 * math.exp(-6 * t) * math.cos(9 * t)   # 무릎 흡수 → 감쇠 복귀
            arms, tuck, x = -30 * math.exp(-5 * t), 0.0, forward
        foot_z = max(0.0, hz - 0.04) + tuck if f >= f_to and f < f_ld else 0.0
        _key_bone(arm, "hips", f, _to_local(arm, "hips", Vector((0, -x, hz))),
                  _rot_local(arm, "hips", ("X", 12 * max(0.0, -hz / crouch) if hz < 0 else 0)))
        _key_bone(arm, "chest", f, None, _rot_local(arm, "chest", ("X", 10 * max(0.0, -hz / crouch))))
        for s, sign in (("L", 1), ("R", -1)):
            _key_bone(arm, f"foot_ctrl.{s}", f, _to_local(arm, f"foot_ctrl.{s}", Vector((0, -x, foot_z))),
                      _rot_local(arm, f"foot_ctrl.{s}", ("X", -20 * tuck * 4)))
            _key_bone(arm, f"upper_arm.{s}", f, None, _rot_local(arm, f"upper_arm.{s}", ("X", arms)))
    _linearize(arm)
    return {"takeoff_frame": f_to, "land_frame": f_ld, "air_time_s": round(t_air, 3), "v0": round(v0, 3)}
