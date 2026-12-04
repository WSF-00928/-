"""비인간형 크리처 (사족·날개 달린 용·거미/곤충·뱀): 리그 + 접지 고정 이동 + 게임 액션 클립(대기·이동·공격·포효·피격·사망·비행).

- quadruped(): 정면 −Y, Z-up. root(루트 모션) → pelvis → spine → chest → neck1·2 → head → jaw, 꼬리 n 마디,
  뒷다리 thigh/shin/foot, 앞다리 upperarm/forearm/hand (.L/.R). Unity 는 Generic 리그 (본 이름 자유).
  wingspan>0 이면 가슴에 날개 3마디(wing1·2·3 .L/.R) + 'fly'(제자리 호버링) 클립 — 지상 클립에선 날개를 접는다.
- arachnid(): 다리 8(거미) 또는 6(곤충). 다리마다 femur/tibia/tarsus, 무릎은 위로. 보행 = 교대 사각/삼각 군.
- serpent(): 다리 없음. pelvis(머리 쪽 몸) → tail1..n, 앞쪽 neck1 → head → jaw. 이동 = 측면 파동
  (월드에 고정된 사인 경로를 몸이 따라감 → 경로 오차 측정 path_error_m).
- biped(): 괴물형 이족(가고일·오우거·악마 등, Generic). 다리 thigh/shin/foot(무릎 앞), 팔은 자유(FK), 꼬리 선택.
  사람 캐릭터(Unity Humanoid)는 rig.biped + motion 을 쓴다.
- 날개(wingspan>0)는 모든 체형에: 사족·이족 = 가슴, 뱀 = 몸 앞마디, 거미/곤충 = 두흉부에 wing1·2·3.L/.R.
- 다리 표는 arm['bforge_creature']['legs'] 에 저장 → IK·미끄럼 측정이 모든 체형에 공통.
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


def _store(arm, kind, Hs, L, legs: dict, **extra):
    """체형 메타 + 다리 표 저장 (IDProperty: 문자열·숫자만)."""
    arm["bforge_creature"] = {"kind": kind, "shoulder_h": Hs, "body_len": L,
                              "legs": {k: {"up": v[0], "lo": v[1], "ft": v[2], "pole": list(v[3])} for k, v in legs.items()},
                              **extra}
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"


def legs_of(arm) -> dict:
    """{다리: (위 본, 아래 본, 발 본, 무릎 방향)} — 체형별 저장값, 없으면 사족 기본."""
    c = arm.get("bforge_creature") or {}
    L = c.get("legs")
    if L is None:
        return LEGS
    return {k: (v["up"], v["lo"], v["ft"], Vector(tuple(v["pole"]))) for k, v in L.items()}


def kind_of(arm) -> str:
    return (arm.get("bforge_creature") or {}).get("kind", "quadruped")


def flap_hz(span: float, kind: str) -> float:
    """날갯짓 주파수: 2.2/√(날개폭 m) — 큰 날개일수록 느림. 곤충형(arachnid)은 ×4 (붕붕), 30 fps 에서 6 Hz 상한."""
    k = 4.0 if kind == "arachnid" else 1.0
    return max(0.4, min(6.0 if kind == "arachnid" else 4.0, k * 2.2 / max(0.3, span) ** 0.5))


def _wing_bones(p0: Vector, S: float, parent: str) -> list:
    """날개 3마디 ×2 (휴지 = 편 상태). p0 = 왼쪽 날개 뿌리 (오른쪽은 x 대칭), S = 날개 한쪽 길이."""
    b = []
    for s, sx in (("L", 1), ("R", -1)):
        q0 = Vector((sx * abs(p0.x), p0.y, p0.z))
        q1 = q0 + Vector((sx * 0.32 * S, 0.04 * S, 0.12 * S))
        q2 = q1 + Vector((sx * 0.34 * S, 0.12 * S, 0.0))
        q3 = q2 + Vector((sx * 0.34 * S, 0.26 * S, -0.08 * S))
        b += [(f"wing1.{s}", tuple(q0), tuple(q1), parent), (f"wing2.{s}", tuple(q1), tuple(q2), f"wing1.{s}"),
              (f"wing3.{s}", tuple(q2), tuple(q3), f"wing2.{s}")]
    return b


def _wings(b: list, wingspan: float, p0: Vector, parent: str):
    if wingspan <= 0:
        return None
    S = max(0.3, wingspan / 2 - abs(p0.x))
    b += _wing_bones(p0, S, parent)
    return {"span": round(wingspan, 3), "half": round(S, 3)}


def quadruped(name="Beast", shoulder_h=1.4, body_len=1.8, width=0.7, neck_len=0.7, head_len=0.55,
              tail_len=1.4, tail_segments=4, loc=(0, 0, 0), wingspan=0.0):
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
    wing = _wings(b, wingspan, Vector((w * 0.6, yf + L * 0.22, Hs * 1.02)), "chest")   # 가슴 위 → 바깥
    arm = armature(name, b, loc)
    _store(arm, "quadruped", Hs, L, LEGS, **({"wings": wing} if wing else {}))
    return arm


def biped(name="Brute", hip_h=1.0, torso=None, width=1.0, arm_len=None, neck_len=None, head_len=None,
          tail_len=0.0, tail_segments=3, loc=(0, 0, 0), wingspan=0.0):
    """괴물형 이족 (Generic). hip_h = 고관절 높이(= Froude 다리 길이). 정면 −Y, 몸통은 위(+Z)를 향함.
    본: root pelvis spine chest neck1 head jaw, upperarm/forearm/hand.L/.R(FK), thigh/shin/foot.L/.R(IK, 무릎 앞), tail1..n."""
    from .rig import armature
    H = hip_h
    T = torso or 0.75 * H
    A = arm_len or 0.9 * H
    N = neck_len or 0.16 * H
    HL = head_len or 0.3 * H
    sw, hw = 0.34 * H * width, 0.15 * H * width
    top = H + T
    b = [("root", (0, 0, 0), (0, 0, 0.3 * H), None),
         ("pelvis", (0, 0, H), (0, 0, H + 0.25 * T), "root"),
         ("spine", (0, 0, H + 0.25 * T), (0, -0.02 * H, H + 0.6 * T), "pelvis"),
         ("chest", (0, -0.02 * H, H + 0.6 * T), (0, 0, top), "spine"),
         ("neck1", (0, 0, top), (0, -0.06 * H, top + N), "chest"),
         ("head", (0, -0.06 * H, top + N), (0, -0.06 * H - HL, top + N), "neck1"),
         ("jaw", (0, -0.06 * H - 0.1 * HL, top + N - 0.08 * H), (0, -0.06 * H - 0.85 * HL, top + N - 0.14 * H), "head")]
    sh_z = H + 0.92 * T
    for s, sx in (("L", 1), ("R", -1)):
        b += [(f"upperarm.{s}", (sx * sw, 0, sh_z), (sx * sw * 1.15, 0.02 * H, sh_z - 0.48 * A), "chest"),
              (f"forearm.{s}", (sx * sw * 1.15, 0.02 * H, sh_z - 0.48 * A), (sx * sw * 1.2, -0.04 * H, sh_z - 0.9 * A), f"upperarm.{s}"),
              (f"hand.{s}", (sx * sw * 1.2, -0.04 * H, sh_z - 0.9 * A), (sx * sw * 1.2, -0.06 * H, sh_z - 1.05 * A), f"forearm.{s}"),
              (f"thigh.{s}", (sx * hw, 0, H), (sx * hw, -0.06 * H, 0.52 * H), "pelvis"),
              (f"shin.{s}", (sx * hw, -0.06 * H, 0.52 * H), (sx * hw, 0.02 * H, 0.07 * H), f"thigh.{s}"),
              (f"foot.{s}", (sx * hw, 0.02 * H, 0.07 * H), (sx * hw, -0.22 * H, 0.0), f"shin.{s}")]
    if tail_len > 0:
        seg = tail_len / tail_segments
        prev, p0 = "pelvis", Vector((0, 0.1 * H, 0.95 * H))
        for i in range(tail_segments):
            p1 = p0 + Vector((0, seg * 0.9, -seg * 0.4))
            b.append((f"tail{i + 1}", tuple(p0), tuple(p1), prev))
            prev, p0 = f"tail{i + 1}", p1
    wing = _wings(b, wingspan, Vector((sw * 0.45, 0.12 * H, H + 0.9 * T)), "chest")      # 등 → 바깥
    arm = armature(name, b, loc)
    table = {s: (f"thigh.{s}", f"shin.{s}", f"foot.{s}", Vector((0, -1, 0))) for s in ("L", "R")}   # 무릎 앞
    _store(arm, "biped", H, T, table, **({"wings": wing} if wing else {}))
    return arm


def arachnid(name="Crawler", body_h=0.7, body_len=1.2, leg_span=3.0, legs=8, loc=(0, 0, 0), wingspan=0.0):
    """거미(legs=8)·곤충(legs=6). body_h = 몸통 중심 높이(= 고관절 높이, Froude 의 다리 길이),
    leg_span = 다리 끝 좌우 폭. 다리 이름 L1..Ln/R1..Rn (1 = 맨 앞), 본 femur/tibia/tarsus.<다리>."""
    from .rig import armature
    H, L = body_h, body_len
    n = legs // 2
    R = leg_span / 2
    b = [("root", (0, 0, 0), (0, 0, 0.3 * H), None),
         ("pelvis", (0, 0.15 * L, H), (0, -0.25 * L, H), "root"),                       # 두흉부 (앞 = −Y)
         ("head", (0, -0.25 * L, H), (0, -0.42 * L, H * 0.95), "pelvis"),
         ("jaw", (0, -0.38 * L, H * 0.85), (0, -0.48 * L, H * 0.45), "head"),           # 협각/큰턱
         ("tail1", (0, 0.15 * L, H), (0, 0.6 * L, H * 1.12), "pelvis"),                 # 복부
         ("tail2", (0, 0.6 * L, H * 1.12), (0, 0.95 * L, H * 0.95), "tail1")]
    angles = [48, 16, -14, -44] if n == 4 else [40, 0, -38] if n == 3 else [30 - 60 * i / max(1, n - 1) for i in range(n)]
    table = {}
    for side, sx in (("L", 1), ("R", -1)):
        for i in range(n):
            a = math.radians(angles[i])
            leg = f"{side}{i + 1}"
            hip = Vector((sx * 0.16 * L, -0.2 * L + 0.32 * L * i / max(1, n - 1), H))
            d = Vector((sx * math.cos(a), -math.sin(a), 0))
            reach = max(0.4 * R, R * 0.88 - abs(hip.x))
            ankle = Vector((hip.x, hip.y, 0)) + d * reach + Vector((0, 0, 0.05 * H))
            knee = hip + d * (0.38 * reach) + Vector((0, 0, 0.55 * H))
            tip = Vector((ankle.x, ankle.y, 0)) + d * (0.1 * R)
            b += [(f"femur.{leg}", tuple(hip), tuple(knee), "pelvis"), (f"tibia.{leg}", tuple(knee), tuple(ankle), f"femur.{leg}"),
                  (f"tarsus.{leg}", tuple(ankle), tuple(tip), f"tibia.{leg}")]
            table[leg] = (f"femur.{leg}", f"tibia.{leg}", f"tarsus.{leg}", Vector((0, 0, 1)))   # 무릎 위
    wing = _wings(b, wingspan, Vector((0.12 * L, 0.0, H * 1.15)), "pelvis")       # 두흉부 위 → 뒤·바깥
    arm = armature(name, b, loc)
    _store(arm, "arachnid", H, L, table, n_legs=legs, leg_span=leg_span, **({"wings": wing} if wing else {}))
    return arm


def serpent(name="Serpent", length=6.0, radius=0.25, segments=16, head_len=None, loc=(0, 0, 0), wingspan=0.0):
    """뱀: 몸 길이 length(m), 굵기 radius. 몸 중심선 z = radius (바닥에 누움), 머리 = −Y."""
    from .rig import armature
    r = radius
    hl = head_len or 3.2 * r
    yf = -0.42 * length                                       # 목 시작(몸 앞 끝)
    body = length * 0.92 - hl
    seg = body / segments
    b = [("root", (0, 0, 0), (0, 0, 0.3 * max(r * 2, 0.3)), None),
         ("pelvis", (0, yf, r), (0, yf + seg, r), "root"),
         ("neck1", (0, yf, r), (0, yf - 0.08 * length, r), "pelvis"),
         ("head", (0, yf - 0.08 * length, r), (0, yf - 0.08 * length - hl, r * 0.9), "neck1"),
         ("jaw", (0, yf - 0.08 * length - 0.2 * hl, r * 0.7), (0, yf - 0.08 * length - 0.95 * hl, r * 0.45), "head")]
    prev, y = "pelvis", yf + seg
    for i in range(1, segments):
        b.append((f"tail{i}", (0, y, r), (0, y + seg, r * (1 - 0.6 * i / segments)), prev))
        prev, y = f"tail{i}", y + seg
    wing = _wings(b, wingspan, Vector((r * 0.8, yf + 0.4 * seg, r * 1.8)), "pelvis")       # 몸 앞마디 위
    arm = armature(name, b, loc)
    _store(arm, "serpent", 2 * r, length, {}, radius=r, segments=segments, seg=seg, front_y=yf,   # Froude 길이 = 2.4·r
           **({"wings": wing} if wing else {}))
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


def _solve_leg(arm, leg: str, ankle: Vector, table=None):
    up, lo, ft, pole = (table or legs_of(arm))[leg]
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
    return {leg: arm.data.bones[lo].tail_local.copy() for leg, (_, lo, _, _) in legs_of(arm).items()}


def _wing_rots(arm, fold=1.0, flap=0.0, raise_=0.0) -> dict:
    """날개 포즈: fold 0(편)~1(접음), flap = 날갯짓 각(+위), raise_ = 어깨 들기(+위). 좌우 대칭 부호 처리."""
    if not (arm.get("bforge_creature") or {}).get("wings"):
        return {}
    out = {}
    for s, m in (("L", 1), ("R", -1)):
        up = flap + raise_
        out[f"wing1.{s}"] = [("Z", m * 75 * fold), ("Y", m * (30 * fold - up))]
        out[f"wing2.{s}"] = [("Z", m * 95 * fold), ("Y", m * (-0.45 * flap))]
        out[f"wing3.{s}"] = [("Z", -m * 150 * fold), ("Y", m * (-0.3 * flap))]
    return out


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


GROUND_TOL = 0.02                                          # 본 관절이 바닥 아래로 허용되는 최대 깊이 (m)


def _lowest_bone_z(arm) -> float:
    """현재 포즈에서 모든 본 head/tail 중 가장 낮은 높이 (아마추어 공간, 바닥 = 0)."""
    return min(min(pb.head.z, pb.tail.z) for pb in arm.pose.bones)


def bake_clip(arm, clip: str, frames: int, fn, loop=False, meta: dict | None = None):
    """frames 개 프레임을 fn(t)->{'root':Vector,'pelvis':Vector,'rot':{bone:[(axis,deg)...]},'feet':{leg:Vector}} 로 굽기.
    다리는 항상 IK 로 발목 = 휴지 발목 + root + feet[leg]."""
    sc = scene()
    fps = sc.render.fps
    act = _new_action(arm, clip)
    rest = _rest_ankles(arm)
    table = legs_of(arm)
    bones_keyed = set()
    lift_max, low_min = 0.0, float("inf")
    for f in range(1, frames + 1):
        t = (f - 1) / fps
        p = fn(t)
        root = Vector(p.get("root", (0, 0, 0)))
        pelvis = Vector(p.get("pelvis", (0, 0, 0)))
        _key_bone(arm, "root", f, _to_local(arm, "root", root))
        _key_bone(arm, "pelvis", f, _to_local(arm, "pelvis", pelvis),
                  _rot_local(arm, "pelvis", *p.get("rot", {}).get("pelvis", [])))
        rots_all = dict(p.get("rot", {}))
        rots_all.update(_wing_rots(arm, **p.get("wings", {})))
        for bone, rots in rots_all.items():
            if bone != "pelvis" and bone in arm.pose.bones:
                _key_bone(arm, bone, f, None, _rot_local(arm, bone, *rots))
                bones_keyed.add(bone)

        def solve_legs():
            bpy.context.view_layer.update()
            for leg in table:
                _solve_leg(arm, leg, rest[leg] + root + Vector(p.get("feet", {}).get(leg, (0, 0, 0))), table)
                for bn in table[leg][:3]:
                    _key_bone(arm, bn, f, None, arm.pose.bones[bn].rotation_quaternion.copy())
            bpy.context.view_layer.update()

        solve_legs()
        # 지면 안전장치: 날개·꼬리·어깨가 바닥(z=0) 아래로 내려가면 몸통(pelvis)을 그만큼 들어 올린다.
        # 다리는 IK 로 다시 풀어 발은 땅에 남는다. (Unity Play 실측: 뱀 비행 꼬리 −2.9 m, 사망 날개 −0.5 m)
        for _ in range(3):
            low = _lowest_bone_z(arm)
            if low >= -GROUND_TOL:
                break
            lift = -low
            pelvis = pelvis + Vector((0, 0, lift))
            lift_max = max(lift_max, pelvis.z - Vector(p.get("pelvis", (0, 0, 0))).z)
            _key_bone(arm, "pelvis", f, _to_local(arm, "pelvis", pelvis))
            solve_legs()
        low_min = min(low_min, _lowest_bone_z(arm))
    # 이 클립이 움직이지 않는 본도 휴지 자세로 키 → 클립 하나만으로 포즈가 완전히 정해짐
    # (없으면 직전 클립의 자세가 남음: 다른 클립 뒤에 비행을 재생하면 가슴 회전이 남아 날개 끝이 땅을 뚫음)
    animated = bones_keyed | {"root", "pelvis"} | {bn for leg in table.values() for bn in leg[:3]}
    for pb in arm.pose.bones:
        if pb.name not in animated:
            pb.location, pb.rotation_quaternion = Vector(), (1, 0, 0, 0)
            _key_bone(arm, pb.name, 1, Vector(), pb.rotation_quaternion.copy())
    info ={"action": act.name, "frames": [1, frames], "loop": loop, "seconds": round((frames - 1) / fps, 3),
            "lowest_bone_z": round(low_min, 4), "ground_lift_m": round(lift_max, 4), **(meta or {})}
    clips = clip_info(arm)
    clips[clip] = info
    arm["bforge_clips"] = clips
    return act


# ------------------------------------------------------------------ 클립
def gait(arm, speed=1.5, gait_kind="walk", cycles=1, lift=None) -> dict:
    """한 주기(루프) 보행. 반환: 측정값(stride, period, foot_slide_m).
    사족: walk(측대보, 듀티 0.65)/trot. 다족: 교대 군(거미 L1·R2·L3·R4 ↔ 반대, 곤충 삼각 보행), 듀티 0.6. 뱀: slither()."""
    if kind_of(arm) == "serpent":
        return slither(arm, speed)
    fps = scene().render.fps
    Hs = arm["bforge_creature"]["shoulder_h"]
    leg = Hs
    table = legs_of(arm)
    multi = len(table) > 4
    two = len(table) == 2
    stride_target = (0.75 if gait_kind == "walk" else 1.0) * leg   # 다리 도달 한계 내 (실측: 1.1 → 2.3 cm 미끄럼, 0.75 → 0)
    n = max(8, round(stride_target / speed * fps))      # 주기 프레임 (정수) → 스트라이드 = 속도 × 주기
    T = n / fps
    stride = speed * T
    duty = 0.6 if multi else 0.62 if two else 0.65 if gait_kind == "walk" else 0.5
    if two:        # 이족: 좌우 반대 위상
        phase = {"L": 0.0, "R": 0.5}
    elif multi:      # 교대 군: 같은 쪽 이웃 다리는 반대 위상, 좌우 같은 번호도 반대 위상
        phase = {lg: 0.5 * ((int(lg[1:]) + (lg[0] == "R")) % 2) for lg in table}
    else:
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
        if two:    # 팔은 반대쪽 다리와 함께 앞으로 (t=0: 왼발 앞 → 오른팔 앞, −X = 앞)
            return {"root": (0, -speed * t, 0), "pelvis": (0, 0, -0.02 * leg * math.cos(2 * w)),
                    "wings": {"fold": 1.0, "raise_": 3 * math.sin(2 * w)},
                    "rot": {"pelvis": [("Z", 5 * math.sin(w))], "chest": [("Z", -7 * math.sin(w)), ("X", 4)],
                            "upperarm.L": [("X", 18 * math.cos(w))], "upperarm.R": [("X", -18 * math.cos(w))],
                            "forearm.L": [("X", -10)], "forearm.R": [("X", -10)], "head": [("X", -2 * math.sin(2 * w))],
                            "tail1": [("Z", 8 * math.sin(w))], "tail2": [("Z", 10 * math.sin(w - 0.6))]},
                    "feet": feet}
        return {"root": (0, -speed * t, 0),
                "pelvis": (0, 0, -0.015 * leg * math.cos(2 * w)),
                "wings": {"fold": 1.0, "raise_": 3 * math.sin(2 * w)},
                "rot": {"pelvis": [("Z", 3 * math.sin(w))], "chest": [("Z", -3 * math.sin(w))],
                        "neck1": [("X", 2 * math.sin(2 * w))], "head": [("X", -2 * math.sin(2 * w))],
                        "tail1": [("Z", 8 * math.sin(w))], "tail2": [("Z", 10 * math.sin(w - 0.6))],
                        "tail3": [("Z", 12 * math.sin(w - 1.2))], "tail4": [("Z", 14 * math.sin(w - 1.8))]},
                "feet": feet}
    frames = n * cycles + 1
    bake_clip(arm, "move", frames, fn, loop=True,
              meta={"speed_mps": speed, "stride_m": round(stride, 3), "period_s": round(T, 3),
                    "gait": "alternating" if multi else "biped_walk" if two else gait_kind, "leg_m": round(leg, 3)})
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
    table = legs_of(arm)
    for lg, ph in phase.items():
        lo = table[lg][1]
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


def _serpent_path(arm, A, lam):
    """뱀 본 체인: 각 본(머리·꼬리 끝)의 휴지 y 좌표 목록 (부모 → 자식 순)."""
    c = arm["bforge_creature"]
    chain = ["pelvis"] + [f"tail{i}" for i in range(1, c["segments"])]
    return chain, ["neck1", "head"]


def _slither_pose(arm, t, speed, A, lam, amp_scale=1.0):
    """월드 고정 사인 경로 x = A·sin(2π·y/λ) 위에 몸을 올림 (아마추어 공간, root 이동 포함).
    골반 머리 = 경로 위 y0 = 휴지 y − v·t, 이후 관절은 본 길이만큼 경로 위를 행진(이분법) → 모든 관절이 경로 위."""
    a_ = A * amp_scale

    def x(y):
        return a_ * math.sin(2 * math.pi * y / lam)

    def march(p, length, sgn):                               # 경로 위에서 p 로부터 거리 length 인 다음 점
        lo, hi = p[1], p[1] + sgn * length
        for _ in range(30):
            mid = (lo + hi) / 2
            if math.hypot(x(mid) - p[0], mid - p[1]) < length:
                lo = mid
            else:
                hi = mid
        y = (lo + hi) / 2
        return (x(y), y)

    def yaw(p0, p1):                                         # Z 회전 θ: +Y 본 → (−sinθ, cosθ), −Y 본 → (sinθ, −cosθ)
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        return math.degrees(math.atan2(-dx, dy) if dy > 0 else math.atan2(dx, -dy))

    chain, front = _serpent_path(arm, A, lam)
    bones = arm.data.bones
    y0 = bones["pelvis"].head_local.y - speed * t
    start = (x(y0), y0)
    rot = {}
    for names, sgn in ((chain, 1), (front, -1)):
        p0, prev = start, 0.0
        for bn in names:
            p1 = march(p0, bones[bn].length, sgn)
            a = yaw(p0, p1)
            rot[bn] = [("Z", a - prev)]                       # 부모 대비 상대 회전
            prev, p0 = a, p1
        if sgn == 1:
            pelvis_yaw = rot["pelvis"][0][1]
    # 앞쪽 체인의 부모는 pelvis → 첫 마디 상대 회전 보정
    rot[front[0]] = [("Z", rot[front[0]][0][1] - pelvis_yaw)]
    return {"root": (0, -speed * t, 0), "pelvis": (start[0], 0, 0), "rot": rot}


def slither(arm, speed=1.0):
    """측면 파동(lateral undulation): 파장 λ = 0.45·몸 길이, 진폭 0.05·몸 길이. 파동은 월드에 고정 → 몸 각 지점이
    같은 경로를 따라감 (미끄럼 대신 경로 오차 path_error_m 측정)."""
    c = arm["bforge_creature"]
    fps = scene().render.fps
    Lb = c["body_len"]
    lam0, A = 0.45 * Lb, 0.05 * Lb
    n = max(8, round(lam0 / speed * fps))
    lam = speed * n / fps                                    # 정수 프레임 루프 → λ = v·T 정확히
    T = n / fps
    bake_clip(arm, "move", n + 1, lambda t: _slither_pose(arm, t, speed, A, lam), loop=True,
              meta={"speed_mps": speed, "period_s": round(T, 3), "wavelength_m": round(lam, 3), "amplitude_m": round(A, 3),
                    "gait": "lateral_undulation", "leg_m": round(c["radius"] * 2.4, 3)})
    # 경로 오차: 각 몸 마디 머리의 월드 x 가 경로 A·sin(2π y/λ) 에서 벗어난 최대값
    sc = scene()
    info = arm["bforge_clips"]["move"]
    arm.animation_data.action = bpy.data.actions[info["action"]]
    chain, _ = _serpent_path(arm, A, lam)
    worst = 0.0
    for f in range(1, n + 2, 2):
        sc.frame_set(f)
        for bn in chain + ["head"]:
            pw = arm.pose.bones[bn].head                       # 아마추어 공간 (root 이동 포함)
            worst = max(worst, abs(pw.x - A * math.sin(2 * math.pi * pw.y / lam)))
    clips = clip_info(arm)
    clips["move"] = {**clips["move"], "path_error_m": round(worst, 4), "foot_slide_m": round(worst, 4)}
    arm["bforge_clips"] = clips
    return clips["move"]


def fly(arm, seconds=None, flap_hz=None):
    """날개 달린 크리처의 제자리 호버링 루프 (root 고정 → Unity 에서 위치 고정, 이동은 게임 로직).
    flap_hz 기본 = 2.2/√(날개폭 m) (큰 날개일수록 느린 날갯짓), 몸은 아래치기에 맞춰 위로 출렁."""
    c = arm["bforge_creature"]
    span = c["wings"]["span"]
    Hs = c["shoulder_h"]
    kind = c["kind"]
    fps = scene().render.fps
    hz = flap_hz or globals()["flap_hz"](span, kind)
    cycles = max(1, round((seconds or 2.0) * hz))
    n = round(cycles / hz * fps)
    T = n / fps
    hz = cycles / T
    lift = {"serpent": 2.0, "arachnid": 1.0}.get(kind, 0.55) * Hs
    segs = c.get("segments", 0)
    extra = [0.0]                                            # 날개 끝·꼬리가 땅에 닿지 않게 더하는 일정한 호버 높이

    def fn(t):
        ph = 2 * math.pi * hz * t
        flap = (35 if kind == "arachnid" else 48) * math.cos(ph)      # +위 / −아래
        bob = 0.05 * Hs * math.sin(ph)
        hang = lift + extra[0] + bob
        if kind == "biped":                                  # 앞으로 기울고 다리는 뒤로 늘어짐
            rot = {"pelvis": [("X", 12)], "chest": [("X", 10)], "neck1": [("X", -12)], "head": [("X", -10)],
                   "upperarm.L": [("Y", -15)], "upperarm.R": [("Y", 15)], "tail1": [("X", 6 * math.sin(ph))]}
            feet = {lg: (0, 0.25 * Hs, hang - 0.1 * Hs) for lg in legs_of(arm)}
        elif kind == "serpent":                              # 몸은 S 자로 위아래 물결 + 옆 물결, 꼬리 끝은 다시 수평
            rot = {"neck1": [("X", -15)], "head": [("X", 10)], "pelvis": [("X", -10)]}
            # 누적 피치 a(i) = −A·sin(2π i/segs) (+ 골반 −10° 상쇄) → 꼬리가 한 번 내려갔다 올라와 끝에서 0°.
            # (예전: 마디마다 −6° 누적 → 꼬리가 수직으로 매달려 지면 −2.9 m 관통, Unity Play 실측)
            A = 22.0
            prev = 0.0
            for i in range(1, segs):
                u = i / max(1, segs - 1)
                cum = -A * math.sin(2 * math.pi * u) * (1 + 0.15 * math.sin(ph - 2 * u)) + 10 * u   # +10u: 골반 −10° 를 끝에서 되돌림
                rot[f"tail{i}"] = [("X", cum - prev), ("Z", 10 * math.sin(ph * 0.5 - 0.5 * i))]
                prev = cum
            feet = {}
        elif kind == "arachnid":                             # 다리를 몸 쪽으로 모아 늘어뜨림 (땅 짚지 않음)
            rot = {"tail1": [("X", 5 * math.sin(ph))], "tail2": [("X", 8 * math.sin(ph - 0.7))]}
            pull = 0.3 * c.get("leg_span", 3.0)
            feet = {lg: (-pull if lg.startswith("L") else pull, 0, hang + 0.1 * Hs) for lg in legs_of(arm)}
        else:
            rot = {"pelvis": [("X", -6)], "neck1": [("X", -10)], "head": [("X", 8)], "tail1": [("X", 6 * math.sin(ph))],
                   "tail2": [("X", 8 * math.sin(ph - 0.7))]}
            feet = {lg: (0, 0.12 * Hs if lg.startswith("hind") else -0.05 * Hs, hang - 0.12 * Hs) for lg in legs_of(arm)}
        return {"pelvis": (0, 0, hang), "wings": {"fold": 0.0, "flap": flap}, "rot": rot, "feet": feet}
    # 1차로 구워 지면 안전장치가 프레임마다 들어 올린 최대량을 재고, 그만큼 호버 높이 자체를 올려 다시 굽는다
    # (프레임별 보정만 쓰면 날개를 내려칠 때마다 몸이 크게 출렁임 — 용 실측 0.9 m)
    for _ in range(3):
        bake_clip(arm, "fly", n + 1, fn, loop=True, meta={"flap_hz": round(hz, 3), "hover_m": round(lift + extra[0], 3)})
        need = clip_info(arm)["fly"]["ground_lift_m"]
        if need <= 0.01:
            break
        bpy.data.actions.remove(bpy.data.actions[clip_info(arm)["fly"]["action"]])
        extra[0] += need + 0.05


def idle(arm, seconds=3.0, breath_hz=0.33):
    fps = scene().render.fps
    n = round(seconds * fps) + 1
    T = (n - 1) / fps
    hz = round(breath_hz * T) / T                          # 루프 이음새가 맞도록 정수 주기

    kind = kind_of(arm)

    def fn(t):
        b = math.sin(2 * math.pi * hz * t)
        if kind == "serpent":                                # 느린 S 자 숨쉬기 + 머리 흔들기 (제자리)
            c = arm["bforge_creature"]
            p = _slither_pose(arm, 0.0, 0.0, 0.05 * c["body_len"], 0.45 * c["body_len"], 0.8 + 0.2 * b)
            p.pop("root")
            p["rot"]["neck1"] = p["rot"]["neck1"] + [("X", -8 - 3 * b)]
            p["rot"]["head"] = p["rot"]["head"] + [("X", 8 + 3 * b), ("Z", 6 * math.sin(2 * math.pi * t / T))]
            p["rot"]["jaw"] = [("X", 2 + 2 * b)]
            return p
        return {"pelvis": (0, 0, -0.01 * b), "wings": {"fold": 1.0, "raise_": 4 * b},
                "rot": {"chest": [("X", 1.5 * b)], "neck1": [("X", -1.5 * b)], "tail1": [("X", 2 * b)],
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

    kind = kind_of(arm)

    def phase(t):
        if t <= t1:
            return _smooth(t / t1), 0.0
        if t <= t2:
            return 1 - _min_jerk((t - t1) / strike_s), _min_jerk((t - t1) / strike_s)
        return 0.0, 1 - _smooth((t - t2) / recover_s)

    def fn(t):
        k, s = phase(t)
        if kind == "serpent":                                # S 자로 머리를 들어 감음 → 앞으로 튕겨 물기
            # 타격은 앞으로 뻗기: 목·머리를 수평 근처로 (예전 +20°/−15° 는 머리를 내려찍어 턱이 지면 −0.5 m 관통)
            # 턱은 위턱 기준 아래로 벌어지므로 머리를 살짝 들어 턱 끝이 땅 위에 남게 한다.
            return {"pelvis": (0, -lunge * 2 * s, 0.6 * Hs * k + 0.25 * Hs * s),
                    "rot": {"pelvis": [("X", -10 * k)], "tail1": [("X", 10 * k)], "neck1": [("X", -45 * k - 6 * s), ("Z", 20 * k)],
                            "head": [("X", 40 * k + 4 * s), ("Z", -20 * k)], "jaw": [("X", 15 * k + 35 * s)]}}
        if kind == "biped":                                 # 두 팔 머리 위로 → 내려찍기 (팔은 −X = 앞·위)
            return {"pelvis": (0, 0.05 * Hs * k - lunge * s, -0.08 * Hs * s), "wings": {"fold": 1 - 0.7 * k, "raise_": 25 * k},
                    "rot": {"chest": [("X", -12 * k + 30 * s)], "spine": [("X", -6 * k + 10 * s)],
                            "upperarm.L": [("X", -150 * k - 40 * s)], "upperarm.R": [("X", -150 * k - 40 * s)],
                            "forearm.L": [("X", -30 * k)], "forearm.R": [("X", -30 * k)],
                            "neck1": [("X", -8 * k)], "head": [("X", -10 * k + 8 * s)], "jaw": [("X", 20 * k + 25 * s)]}}
        if kind == "arachnid":                              # 앞다리 두 쌍 들어 위협 → 내려찍기 + 협각 물기
            n_l = arm["bforge_creature"]["n_legs"] // 2
            feet = {}
            for sd in ("L", "R"):
                feet[f"{sd}1"] = (0, -0.3 * Hs * k - 0.5 * Hs * s, 1.1 * Hs * k)
                if n_l >= 4:
                    feet[f"{sd}2"] = (0, -0.15 * Hs * k - 0.2 * Hs * s, 0.6 * Hs * k)
            return {"pelvis": (0, 0.1 * Hs * k - lunge * s, 0.15 * Hs * k - 0.1 * Hs * s),
                    "rot": {"pelvis": [("X", 12 * k - 6 * s)], "tail1": [("X", -10 * k)], "jaw": [("X", 30 * k + 25 * s)]},
                    "feet": feet}
        rear = 18 * k - 6 * s                              # 들어 올림(+) / 내려찍음(−) — 앞 향한 본은 −X 가 위
        return {"pelvis": (0, 0.05 * Hs * k - lunge * s, -0.08 * Hs * k), "wings": {"fold": 1 - 0.7 * k, "raise_": 25 * k},
                "rot": {"pelvis": [("X", -rear * 0.6)], "spine": [("X", -rear * 0.5)], "chest": [("X", -rear * 0.4)],
                        "neck1": [("X", -(10 * k - 25 * s))], "head": [("X", -(12 * k - 10 * s))], "jaw": [("X", 25 * k + 35 * s)],
                        "tail1": [("X", -8 * k)], "tail2": [("X", -6 * k)]},
                "feet": {"front.L": (0, -0.1 * Hs * k - 0.15 * Hs * s - lunge * s, 0.45 * Hs * k),
                         "front.R": (0, -0.05 * Hs * k, 0.05 * Hs * k)}}
    bake_clip(arm, "attack", n, fn, meta={"windup_s": round(windup_s, 3), "strike_s": strike_s, "recover_s": round(recover_s, 3),
                                          "hit_frame": round(t2 * fps) + 1})


def roar(arm, seconds=1.8):
    fps = scene().render.fps
    n = round(seconds * fps) + 1

    kind = kind_of(arm)
    Hs = arm["bforge_creature"]["shoulder_h"]

    def fn(t):
        k = math.sin(math.pi * min(1.0, t / seconds)) ** 0.6
        shake = 3 * math.sin(2 * math.pi * 9 * t) * k
        if kind == "serpent":                                # 쉭쉭: 머리 높이 들고 턱 벌림, 꼬리 끝 떨기
            segs = arm["bforge_creature"]["segments"]
            rot = {"neck1": [("X", -50 * k)], "head": [("X", 45 * k), ("Z", shake)], "jaw": [("X", 55 * k)],
                   "pelvis": [("X", -8 * k)], "tail1": [("X", 8 * k)]}
            for i in range(max(1, segs - 3), segs):
                rot[f"tail{i}"] = [("Z", 4 * shake)]
            return {"pelvis": (0, 0, 0.5 * Hs * k), "rot": rot}
        if kind == "biped":                                 # 가슴 펴고 팔 벌려 포효 (L 팔 바깥 = −Y 회전)
            return {"wings": {"fold": 1 - k, "raise_": 35 * k, "flap": 8 * math.sin(2 * math.pi * 2 * t) * k},
                    "rot": {"chest": [("X", -15 * k)], "upperarm.L": [("Y", -70 * k), ("X", -20 * k)],
                            "upperarm.R": [("Y", 70 * k), ("X", -20 * k)], "forearm.L": [("X", -25 * k)], "forearm.R": [("X", -25 * k)],
                            "neck1": [("X", -10 * k)], "head": [("X", -15 * k), ("Z", shake)], "jaw": [("X", 45 * k)]}}
        if kind == "arachnid":                              # 위협 자세: 앞다리 펼쳐 들고 몸 세움
            feet = {f"{sd}1": (0.3 * Hs * k * (1 if sd == "L" else -1), -0.2 * Hs * k, 1.3 * Hs * k) for sd in ("L", "R")}
            return {"pelvis": (0, 0.1 * Hs * k, 0.2 * Hs * k), "feet": feet,
                    "rot": {"pelvis": [("X", 18 * k), ("Z", shake)], "tail1": [("X", -14 * k)], "jaw": [("X", 40 * k)]}}
        return {"pelvis": (0, 0.04, -0.05 * k), "wings": {"fold": 1 - k, "raise_": 35 * k, "flap": 8 * math.sin(2 * math.pi * 2 * t) * k},
                "rot": {"chest": [("X", -10 * k)], "neck1": [("X", -20 * k)],               # 머리 들고 (−X = 위)
                "neck2": [("X", -12 * k), ("Z", shake)], "head": [("X", 10 * k)], "jaw": [("X", 45 * k)],
                "tail1": [("X", 10 * k)], "tail2": [("X", 8 * k)]}}
    bake_clip(arm, "roar", n, fn, meta={"duration_s": round((n - 1) / fps, 3)})


def hit(arm, seconds=0.4):
    fps = scene().render.fps
    n = round(seconds * fps) + 1

    kind = kind_of(arm)

    def fn(t):
        k = math.exp(-t / (seconds * 0.35)) * math.sin(math.pi * min(1.0, t / (seconds * 0.25)))
        if kind == "serpent":
            return {"pelvis": (0.1 * k, 0.05 * k, 0), "rot": {"pelvis": [("Z", 12 * k)], "tail1": [("Z", -16 * k)], "tail2": [("Z", 10 * k)],
                                                               "neck1": [("Z", -18 * k)], "head": [("Z", 12 * k)], "jaw": [("X", 20 * k)]}}
        if kind == "biped":
            return {"pelvis": (0, 0.06 * k, 0), "wings": {"fold": 1 - 0.4 * k, "raise_": 20 * k},
                    "rot": {"chest": [("X", -12 * k), ("Z", 8 * k)], "head": [("X", -10 * k), ("Z", 10 * k)],
                            "upperarm.L": [("X", 20 * k)], "upperarm.R": [("X", 25 * k)], "jaw": [("X", 15 * k)]}}
        if kind == "arachnid":
            return {"pelvis": (0, 0.08 * k, -0.06 * k), "rot": {"pelvis": [("Z", 10 * k), ("X", -8 * k)], "tail1": [("Z", -12 * k)],
                                                                 "jaw": [("X", 20 * k)]}}
        return {"pelvis": (0, 0.06 * k, 0), "wings": {"fold": 1 - 0.4 * k, "raise_": 20 * k},
                "rot": {"chest": [("Z", 8 * k), ("X", -6 * k)], "neck1": [("Z", 14 * k)],
                                                     "head": [("Z", 10 * k)], "jaw": [("X", 15 * k)]}}
    bake_clip(arm, "hit", n, fn, meta={"duration_s": round((n - 1) / fps, 3)})


def death(arm, seconds=2.4):
    fps = scene().render.fps
    Hs = arm["bforge_creature"]["shoulder_h"]
    n = round(seconds * fps) + 1

    kind = kind_of(arm)

    winged = bool((arm.get("bforge_creature") or {}).get("wings"))

    def fn(t):
        k = _smooth(min(1.0, t / (seconds * 0.75)))
        if kind == "serpent":                                # 배를 뒤집고 축 늘어짐 (날개 달린 뱀은 옆으로 — 접은 날개가 땅을 뚫지 않게)
            roll = 90 if winged else 160
            return {"rot": {"pelvis": [("Y", roll * k)], "neck1": [("X", 10 * k)], "jaw": [("X", 30 * k)],
                            "tail1": [("Z", 8 * k)], "tail2": [("Z", -6 * k)]}}
        if kind == "biped":                                 # 무릎 꿇고 앞으로 쓰러짐 (발은 IK 로 땅에)
            return {"pelvis": (0, 0.1 * Hs * k, -0.5 * Hs * k), "wings": {"fold": 1 - 0.5 * k, "raise_": 0.0},
                    "rot": {"pelvis": [("X", 20 * k)], "spine": [("X", 15 * k)], "chest": [("X", 30 * k), ("Y", 10 * k)],
                            "neck1": [("X", 20 * k)], "head": [("X", 15 * k)], "jaw": [("X", 20 * k)],
                            "upperarm.L": [("X", -25 * k)], "upperarm.R": [("X", -15 * k), ("Y", 20 * k)]}}
        if kind == "arachnid":                              # 뒤집혀 다리를 오므림 (몸 낮추고 다리 끝을 몸 쪽으로)
            feet = {}
            for lg, (up, lo, ft, _) in legs_of(arm).items():
                tip = arm.data.bones[lo].tail_local
                feet[lg] = (-tip.x * 0.55 * k, -tip.y * 0.3 * k, 0.5 * Hs * k)
            return {"pelvis": (0, 0, -0.55 * Hs * k), "feet": feet, "rot": {"pelvis": [("Y", 8 * k)], "tail1": [("X", -10 * k)],
                                                                              "jaw": [("X", 25 * k)]}}
        return {"pelvis": (0.1 * Hs * k, 0, -0.42 * Hs * k), "wings": {"fold": 1 - 0.5 * k, "raise_": 0.0},
                "rot": {"pelvis": [("Y", 35 * k)], "spine": [("Y", 10 * k)], "chest": [("Y", 15 * k), ("X", 10 * k)],
                        "neck1": [("X", 25 * k)], "head": [("X", 15 * k), ("Y", 10 * k)], "jaw": [("X", 20 * k)],
                        "tail1": [("X", -10 * k)], "tail2": [("Z", 20 * k)]},
                "feet": {"front.R": (0.15 * Hs * k, 0, 0.1 * Hs * k), "hind.R": (0.15 * Hs * k, 0, 0.05 * Hs * k)}}
    bake_clip(arm, "death", n, fn, meta={"duration_s": round((n - 1) / fps, 3)})


SHAPE0 = {"girth": 1.0, "limb": 1.0, "head": 1.0, "length": 1.0, "width": 1.0, "pattern_scale": 1.0, "pattern_amt": 0.0}


def _body_material(name, c1, c2, Hs, scale=1.0, amt=0.0):
    """몸체 재질: 노이즈 얼룩 무늬 (scale = 무늬 밀도 배율, amt = 0 단색 ~ 1 secondary 색까지). 텍스처 베이크로 Unity 에 그대로 감."""
    from .core import hex_color
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.7
    a, z = hex_color(c1)[:3], hex_color(c2)[:3]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.name = "bf_pattern"
    nz.inputs["Scale"].default_value = 2.5 * scale / max(0.2, Hs)
    nz.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.name = "bf_ramp"
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.47, 0.53   # 노이즈 Fac 은 0.5 근처 → 절반 정도 얼룩
    ramp.color_ramp.elements[0].color = (*a, 1)
    ramp.color_ramp.elements[1].color = tuple(x + (y - x) * amt for x, y in zip(a, z)) + (1,)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


def blockout(arm, palette: dict | None = None, name: str | None = None, shape: dict | None = None, skin: bool = True):
    """리그에서 바로 몸체 메쉬 (튜브 몸통·다리·꼬리·팔 + 날개막·발광 눈) → 한 오브젝트, 거리 웨이트 스킨.
    shape = SHAPE0 배율 (girth 몸 굵기, limb 팔다리 굵기, head 머리 크기, pattern_scale/amt 몸 무늬) — auto_fit 이 사진에 맞춰 찾음.
    palette = {'primary','secondary','accent'} hex. 반환: 메쉬 오브젝트."""
    from . import geo, mat, rig
    sp = {**SHAPE0, **(shape or {})}
    G, Lm, Hd = sp["girth"], sp["limb"], sp["head"]
    pal = {"primary": "#5a4a40", "secondary": "#8a6a4a", "accent": "#ffa62b", **(palette or {})}
    c = arm["bforge_creature"]
    kind, Hs = c["kind"], c["shoulder_h"]
    B = arm.data.bones
    o = arm.matrix_world

    def P(bn, end="head"):
        return o @ (B[bn].head_local if end == "head" else B[bn].tail_local)

    def chain(names):
        return [P(names[0])] + [P(n, "tail") for n in names]

    body_m = _body_material(f"{arm.name}_Body", pal["primary"], pal["secondary"], Hs, sp["pattern_scale"], sp["pattern_amt"])
    limb_m = mat.principled(f"{arm.name}_Limb", pal["secondary"], roughness=0.55)
    eye_m = mat.principled(f"{arm.name}_Eye", pal["accent"], roughness=0.3)
    bsdf = eye_m.node_tree.nodes["Principled BSDF"].inputs
    bsdf["Emission Color"].default_value = bsdf["Base Color"].default_value
    bsdf["Emission Strength"].default_value = 6.0
    parts = []

    def tube(nm, pts, radii, m, seg=16):
        t = geo.tube_along(f"{arm.name}_{nm}", pts, radii, segments=seg)
        mat.assign(t, m)
        parts.append(t)
        return t

    def legs(r0):
        for lg, (up, lo, ft, _) in legs_of(arm).items():
            tube(f"Leg{lg}", [P(up), P(up, "tail"), P(lo, "tail"), P(ft, "tail")], [r * Lm for r in r0], limb_m, 12)

    tails = sorted([b.name for b in B if b.name.startswith("tail")], key=lambda n: int(n[4:]))
    if kind == "serpent":
        r = c["radius"] * G
        pts = [P("head", "tail")] + [P("head")] + [P("pelvis")] + [P(n, "tail") for n in ["pelvis"] + tails]
        radii = [0.55 * r * Hd, 1.05 * r * Hd, 1.0 * r] + [r * (1 - 0.85 * (i + 1) / (len(tails) + 1)) for i in range(len(tails) + 1)]
        tube("Body", pts, radii, body_m, 20)
        head_r = r * 0.95 * Hd
    elif kind == "arachnid":
        L = c["body_len"]
        tube("Thorax", [P("head", "tail"), P("head"), P("pelvis")], [0.08 * L * Hd, 0.2 * L * G, 0.26 * L * G], body_m)
        tube("Abdomen", [P("pelvis"), P("tail1", "tail"), P("tail2", "tail")], [0.2 * L * G, 0.42 * L * G, 0.05 * L * G], body_m)
        legs([0.05 * L, 0.04 * L, 0.025 * L, 0.01 * L])
        head_r = 0.1 * L * Hd
    elif kind == "biped":
        H = Hs
        tube("Torso", [P("pelvis"), P("spine"), P("chest"), P("chest", "tail")],
             [0.2 * H * G, 0.19 * H * G, 0.25 * H * G, 0.2 * H * G], body_m)
        tube("Neck", [P("neck1"), P("neck1", "tail")], [0.1 * H * G, 0.09 * H * G], body_m)
        tube("Head", [P("head"), P("head").lerp(P("head", "tail"), 0.5), P("head", "tail")],
             [0.13 * H * Hd, 0.13 * H * Hd, 0.07 * H * Hd], body_m)
        tube("Jaw", [P("jaw"), P("jaw", "tail")], [0.06 * H * Hd, 0.03 * H * Hd], limb_m, 10)
        for s in ("L", "R"):
            tube(f"Arm{s}", [P(f"upperarm.{s}"), P(f"upperarm.{s}", "tail"), P(f"forearm.{s}", "tail"), P(f"hand.{s}", "tail")],
                 [0.09 * H * Lm, 0.075 * H * Lm, 0.065 * H * Lm, 0.05 * H * Lm], limb_m, 12)
        legs([0.12 * H, 0.09 * H, 0.07 * H, 0.05 * H])
        if tails:
            tube("Tail", chain(tails), [0.08 * H * G * (1 - i / (len(tails) + 1)) + 0.01 for i in range(len(tails) + 1)], body_m)
        head_r = 0.12 * H * Hd
    else:
        tube("Torso", [P("pelvis"), P("spine"), P("chest"), P("chest", "tail")],
             [0.34 * Hs * G, 0.36 * Hs * G, 0.38 * Hs * G, 0.3 * Hs * G], body_m)
        tube("Neck", [P("neck1"), P("neck2"), P("head")], [0.2 * Hs * G, 0.17 * Hs * G, 0.16 * Hs * G], body_m)
        tube("Head", [P("head"), P("head", "tail")], [0.17 * Hs * Hd, 0.07 * Hs * Hd], body_m)
        tube("Jaw", [P("jaw"), P("jaw", "tail")], [0.08 * Hs * Hd, 0.03 * Hs * Hd], limb_m, 10)
        if tails:
            tube("Tail", chain(tails), [0.2 * Hs * G * (1 - i / (len(tails) + 1)) + 0.02 for i in range(len(tails) + 1)], body_m)
        legs([0.13 * Hs, 0.1 * Hs, 0.07 * Hs, 0.05 * Hs])
        head_r = 0.12 * Hs * Hd
    if c.get("wings"):                                          # 날개막: 관절 4 + 뿌리 뒤·아래 1 → 팬 (모든 체형 공통)
        S = c["wings"]["half"]
        for sd in ("L", "R"):
            w = [P(f"wing1.{sd}")] + [P(f"wing{i}.{sd}", "tail") for i in (1, 2, 3)]
            back = w[0] + (o.to_3x3() @ Vector((0, 0.45 * S, -0.25 * S)))
            vs = [tuple(v) for v in w + [back]]
            f = [(0, 1, 4), (1, 2, 4), (2, 3, 4)] if sd == "L" else [(0, 4, 1), (1, 4, 2), (2, 4, 3)]
            memb = geo.mesh(f"{arm.name}_Wing{sd}", vs, f)
            geo.solidify(memb, 0.02 * S, 0.0)
            geo.apply_mod(memb, memb.modifiers[-1].name)
            mat.assign(memb, limb_m)
            parts.append(memb)
            tube(f"WingBone{sd}", w, [0.04 * S * Lm, 0.035 * S * Lm, 0.025 * S * Lm, 0.01 * S], limb_m, 8)
    hb = B["head"]
    for sx in (1, -1):                                          # 발광 눈 (강조색 = 약점/텔레그래프)
        e = geo.sphere(f"{arm.name}_Eye{sx}", radius=max(0.03, head_r * 0.28), segments=12, rings=8,
                       loc=tuple(o @ (hb.head_local.lerp(hb.tail_local, 0.45) + Vector((sx * head_r * 0.7, 0, head_r * 0.5)))))
        mat.assign(e, eye_m)
        parts.append(e)
    body = geo.join(parts, name or f"{arm.name}Body")
    body["bforge_shape"] = sp
    if skin:
        rig.skin(body, arm, "distance")
    return body


def build_from_spec(spec: dict, name: str, shape: dict | None = None, loc=(0, 0, 0), skin=True):
    """persona.design 의 spec['rig'] 치수 + shape 배율(length·width 는 리그, 나머지는 메쉬) → (arm, body)."""
    h = spec["rig"]
    sp = {**SHAPE0, **(shape or {})}
    pal = {c["role"]: c["hex"] for c in spec["palette"]}
    k, ws = h["kind"], h.get("wingspan", 0.0)
    if k == "quadruped":
        Hs = h["shoulder_h"]
        arm = quadruped(name, shoulder_h=Hs, body_len=1.8 * Hs * sp["length"], width=0.7 * Hs * sp["width"], neck_len=0.8 * Hs,
                        head_len=0.5 * Hs * sp["head"], tail_len=1.6 * Hs, loc=loc, wingspan=ws)
    elif k == "biped":
        H = h["hip_h"]
        arm = biped(name, hip_h=H, torso=0.75 * H * sp["length"], width=sp["width"], head_len=0.3 * H * sp["head"],
                    tail_len=h.get("tail_len", 0.0), loc=loc, wingspan=ws)
    elif k == "arachnid":
        arm = arachnid(name, body_h=h["body_h"], body_len=1.4 * h["body_h"] * sp["length"], leg_span=h["leg_span"] * sp["width"],
                       legs=h["legs"], loc=loc, wingspan=ws)
    else:
        arm = serpent(name, length=h["length"] * sp["length"], radius=h["radius"], loc=loc, wingspan=ws)
    body = blockout(arm, pal, f"{name}Body", sp, skin=skin)
    return arm, body


def _purge(objs):
    for ob in objs:
        data = ob.data
        mats = [s.material for s in getattr(ob, "material_slots", []) if s.material]
        bpy.data.objects.remove(ob)
        if data is not None and data.users == 0:
            (bpy.data.armatures if isinstance(data, bpy.types.Armature) else bpy.data.meshes).remove(data)
        for m in mats:
            if m.users == 0:
                bpy.data.materials.remove(m)


def auto_fit(spec: dict, ref_front, ref_side=None, name="Creature", work_dir=None, keys=("girth", "limb", "head", "length", "width"),
             res=192, final_res=384, loc=(0, 0, 0)) -> dict:
    """사진에 맞춘 최종 형태를 자동으로: 형태 배율 좌표 하강(정면+측면 점수 평균, ±20 % → ±10 % → ±5 %)
    → 몸 무늬(세기·크기)를 질감 지표(세부·윤곽선·무늬 크기·색 배치)로 좌표 하강 → 최종 빌드(스킨).
    ref_front/ref_side: 이미지 경로 또는 ref.analyze 결과. 반환: {arm, body, shape, front, side, log}."""
    import os
    import tempfile
    from . import ref
    wd = work_dir or tempfile.mkdtemp(prefix="bf_fit_")
    os.makedirs(wd, exist_ok=True)
    RA = ref.analyze(ref_front) if isinstance(ref_front, str) else ref_front
    RS = (ref.analyze(ref_side) if isinstance(ref_side, str) else ref_side) if ref_side is not None else None
    log = []

    def evaluate(sp, tag, r=res):
        arm, body = build_from_spec(spec, f"{name}_fit", sp, loc, skin=False)
        pf = os.path.join(wd, f"fit_{tag}.png")
        ref.snapshot([body], pf, view="front", res=r, samples=8)
        c = ref.compare(RA, pf)
        out = {"score": c["score"], "front": c}
        if RS is not None:
            ps = os.path.join(wd, f"fit_{tag}_side.png")
            ref.snapshot([body], ps, view="side", res=r, samples=8)
            cs = ref.compare(RS, ps)
            out = {"score": (c["score"] + cs["score"]) / 2, "front": c, "side": cs}
        _purge([body, arm])
        log.append({"tag": tag, "shape": dict(sp), "score": round(out["score"], 4), "front": c["metrics"],
                    "side": out.get("side", {}).get("metrics")})
        return out

    sp = dict(SHAPE0)
    best = evaluate(sp, "start")
    for rnd, fs in enumerate(((0.8, 1.2), (0.9, 1.1), (0.95, 1.05))):
        for k in keys:
            for f in fs:
                trial = {**sp, k: round(sp[k] * f, 3)}
                c = evaluate(trial, f"r{rnd}_{k}_{f}")
                if c["score"] > best["score"] + 1e-4:
                    best, sp = c, trial
    # 무늬 (최종 해상도: 가는 무늬가 뭉개지지 않게)
    best = evaluate(sp, "tex_start", final_res)
    for amt in (0.4, 0.8):                                   # 세기 × 크기 격자 (따로 찾으면 크기가 틀릴 때 세기를 못 찾음)
        for sc in (0.6, 1.0, 1.7, 2.8):
            trial = {**sp, "pattern_amt": amt, "pattern_scale": sc}
            c = evaluate(trial, f"tex_{amt}_{sc}", final_res)
            if c["score"] > best["score"] + 1e-4:
                best, sp = c, trial
    if sp["pattern_amt"] > 0:                                # 근처 다듬기
        for k, fs in (("pattern_amt", (0.8, 1.25)), ("pattern_scale", (0.8, 1.25))):
            for f in fs:
                trial = {**sp, k: round(min(1.0, sp[k] * f) if k == "pattern_amt" else sp[k] * f, 3)}
                c = evaluate(trial, f"tex_{k}_{f}", final_res)
                if c["score"] > best["score"] + 1e-4:
                    best, sp = c, trial
    arm, body = build_from_spec(spec, name, sp, loc, skin=True)
    return {"arm": arm, "body": body, "shape": sp, "score": round(best["score"], 4),
            "front": best["front"], "side": best.get("side"), "start": log[0], "log": log}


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
    if (arm.get("bforge_creature") or {}).get("wings"):
        fly(arm, flap_hz=mid(c.get("fly", {}).get("flap_hz"), None))
    arm.animation_data.action = bpy.data.actions[arm["bforge_clips"]["idle"]["action"]]
    return clip_info(arm)
