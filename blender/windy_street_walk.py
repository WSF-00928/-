"""바람 부는 저녁 길가를 걷는 오리지널 캐릭터 — 무릎을 굽힐 때 가장 늘어난 지점에서 타이츠가 찢어짐.

스펙
- 캐릭터: 키 1.6 m, 생체역학 보행 1.2 m/s, 120 프레임(5 s @24fps)
- 의상: 네이비 롱코트(밑단 천 시뮬·다리 충돌) / 크림 니트 머플러(꼬리 천 시뮬) / 검은 40D 타이츠(연신 반응) / 갈색 로퍼
- 머리카락: 짙은 밤색 긴 생머리 가닥(머리 본 부착, 위 고정 바람 흔들림)
- 바람: 동풍 7 m/s(보퍼트 4), 돌풍 0.35 → 코트·머플러·머리카락·가로수·낙엽
- 찢어짐: TEAR_FRAME 에 왼쪽 타이츠의 무릎 부근 최대 연신 지점에서 시작 (구멍 반동 확장 + 아래로 올 나감)
- 출력: .blend / 프리뷰 / Unity Humanoid FBX (타이츠 찢어지기 전·후 두 메쉬)
실행: python .claude/skills/blender/scripts/forge.py run blender/windy_street_walk.py -o out/street --bake --preview 1,40,76,110
"""
import math
import os

from bforge import garment, motion, unity, wind as W

FPS, F0, F1 = 24, 1, 120
TEAR_FRAME = 76
SPEED = 1.2
H = 1.6
set_frames(F0, F1, fps=FPS)

# ------------------------------------------------------------------ 재질
SKIN = mat.skin("Skin", tone="#f1cdb8", sss=0.3)
HAIR = mat.principled("Hair", "#3b2416", 0.38, Sheen=0.4, Anisotropic=0.6, Coat=0.15)
COAT = mat.fabric("CoatWool", "#232b3d", weave_scale=900, roughness=0.9)
SCARF = mat.fabric("ScarfKnit", "#e9dfc8", weave_scale=260, roughness=0.95)
SHOE = mat.leather("Loafer", "#4a2b1a")
EYE = mat.principled("Eye", "#2a1a14", 0.2, Coat=1.0)
TIGHTS = mat.stocking("Tights40D", color="#0b0a0a", denier=40, gloss=0.35, sheen=0.45, dynamic=True)

# ------------------------------------------------------------------ 리그 + 몸
arm = rig.biped("Walker", height=H)
B = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}
s = H / 1.8


def leg_path(side, n=40):
    hip, knee = B[f"thigh.{side}"]
    _, ankle = B[f"shin.{side}"]
    pts, rad = [], []
    for i in range(n + 1):
        t = i / n                                   # 0 엉덩이 → 1 발목
        p = hip.lerp(knee, t * 2) if t < 0.5 else knee.lerp(ankle, (t - 0.5) * 2)
        thigh = 0.083 - 0.035 * t * 2 if t < 0.5 else 0.0
        calf = 0.012 * max(0.0, math.sin((t - 0.52) / 0.32 * math.pi)) if 0.52 < t < 0.84 else 0.0
        shin = 0.048 - 0.02 * (t - 0.5) * 2 + calf if t >= 0.5 else 0.0
        knee_n = -0.003 * max(0.0, 1 - abs(t - 0.5) / 0.05)
        pts.append(tuple(p))
        rad.append(((thigh if t < 0.5 else shin) + knee_n) * s / 0.889 * 0.889)
    return pts, rad


parts = []
for side in ("L", "R"):
    pts, rad = leg_path(side)
    parts.append(geo.tube_along(f"Leg{side}", pts, rad, segments=28))
    ah, at = B[f"foot.{side}"]
    shoe = geo.sphere(f"Shoe{side}", 1.0, segments=20, rings=10, loc=((ah.x + at.x) / 2, (ah.y + at.y) / 2 - 0.025, 0.035))
    shoe.scale = (0.045, 0.125, 0.04)
    core.apply_transform(shoe)
    geo.deform_verts(shoe, lambda v: Vector((v.x, v.y, max(v.z, -0.03))))   # 평평한 밑창
    mat.assign(shoe, SHOE)
    parts.append(shoe)
hips_h, _ = B["hips"]
_, neck_t = B["neck"]
torso_pts = [(0, 0, hips_h.z - 0.06 + i * (neck_t.z - hips_h.z + 0.02) / 12) for i in range(13)]
torso_r = [0.15, 0.15, 0.14, 0.125, 0.115, 0.11, 0.115, 0.125, 0.13, 0.13, 0.12, 0.08, 0.05]
torso = geo.tube_along("Torso", torso_pts, [r * s / 0.889 * 0.889 for r in torso_r], segments=28)
geo.deform_verts(torso, lambda v: Vector((v.x, v.y * 0.72, v.z)))
parts.append(torso)
for side in ("L", "R"):
    sh, _ = B[f"upper_arm.{side}"]
    el, _ = B[f"forearm.{side}"]
    _, wr = B[f"hand.{side}"]
    sleeve = geo.tube_along(f"Sleeve{side}", [tuple(sh), tuple(el), tuple(wr.lerp(el, 0.25))], [0.05, 0.045, 0.05], 16)
    mat.assign(sleeve, COAT)
    hand = geo.sphere(f"Hand{side}", 0.032, segments=12, rings=8, loc=tuple(wr))
    hand.scale = (0.8, 0.5, 1.2)
    core.apply_transform(hand)
    mat.assign(hand, SKIN)
    parts += [sleeve, hand]
for p in parts:
    if not p.data.materials:
        mat.assign(p, SKIN)
mat.assign_by_faces(torso, COAT, lambda f: True)
body = geo.join(parts, "Body")
rig.skin(body, arm, "distance")

# 머리 (머리 본에 강체 부착) + 눈 + 머리카락
hd, ht = B["head"]
head_c = hd.lerp(ht, 0.45)
head = geo.sphere("Head", 0.1, segments=32, rings=16, loc=tuple(head_c))
head.scale = (0.92, 1.0, 1.08)
mat.assign(head, SKIN)
eyes = [geo.sphere(f"Eye{i}", 0.013, segments=12, rings=8, loc=(x, head_c.y - 0.088, head_c.z + 0.005))
        for i, x in enumerate((-0.035, 0.035))]
for e in eyes:
    mat.assign(e, EYE)
hair_cap = geo.sphere("HairCap", 0.108, segments=32, rings=16, loc=(head_c.x, head_c.y + 0.008, head_c.z + 0.012))
import bmesh  # noqa: E402
_bm = bmesh.new(); _bm.from_mesh(hair_cap.data)
bmesh.ops.delete(_bm, geom=[v for v in _bm.verts if v.co.y < -0.02 and v.co.z < 0.045], context="VERTS")
_bm.to_mesh(hair_cap.data); _bm.free()
mat.assign(hair_cap, HAIR)
strands = []
for i in range(26):                                   # 뒤·옆으로 늘어진 긴 생머리 가닥
    a = math.radians(-120 + i * (240 / 25))           # 뒤쪽 반원
    r0 = 0.1
    x0, y0 = r0 * math.sin(a), r0 * math.cos(a) * 0.95 + 0.01
    top = Vector((head_c.x + x0 * 0.9, head_c.y + max(y0, -0.04), head_c.z + 0.02))
    length = 0.62 if abs(a) < math.radians(80) else 0.42
    pts = [top + Vector((x0 * 0.25 * k / 6, max(y0, 0) * 0.15 * k / 6, -length * (k / 6) ** 1.05)) for k in range(7)]
    st = geo.tube_along(f"Hair{i:02d}", [tuple(p) for p in pts], [0.022, 0.021, 0.019, 0.017, 0.014, 0.01, 0.004], 8)
    mat.assign(st, HAIR)
    strands.append(st)
bangs = geo.tube_along("Bangs", [(head_c.x - 0.07, head_c.y - 0.09, head_c.z + 0.07), (head_c.x, head_c.y - 0.105, head_c.z + 0.08),
                                 (head_c.x + 0.07, head_c.y - 0.09, head_c.z + 0.07)], 0.018, 10)
mat.assign(bangs, HAIR)
hair_all = geo.join(strands, "HairLong")
for o in (head, *eyes, hair_cap, bangs, hair_all):
    o.parent, o.parent_type, o.parent_bone = arm, "BONE", "head"
    o.matrix_parent_inverse = (arm.matrix_world @ arm.data.bones["head"].matrix_local @
                               Matrix.Translation((0, arm.data.bones["head"].length, 0))).inverted()

# ------------------------------------------------------------------ 타이츠 (연신·찢어짐)
tights = []
for side in ("L", "R"):
    pts, rad = leg_path(side)
    lo = 4                                            # 발목 위부터 (발은 신발 속)
    tg = geo.tube_along(f"Tights{side}", pts[:-lo + 1], [r * 1.04 for r in rad[:-lo + 1]], segments=40, cap=False)
    geo.subsurf(tg, 1)
    garment.rest_tube(tg, ratio_bottom=0.66, ratio_top=0.55, length_ratio=0.88)
    am = tg.modifiers.new("Armature", "ARMATURE")
    am.object = arm
    tg.modifiers.move(len(tg.modifiers) - 1, 0)
    tg.parent = arm
    rig._distance_weights(tg, arm)
    phys.fit_garment(tg, body, offset=0.0012)
    garment.stretch_fx(tg)
    mat.assign(tg, TIGHTS)
    tights.append(tg)

# ------------------------------------------------------------------ 코트 (상체 피팅 + 밑단 천 시뮬)
coat_top = hips_h.z + 0.40 * s / 0.889 * 0.889
coat_prof = [(0.255, hips_h.z - 0.36), (0.225, hips_h.z - 0.22), (0.21, hips_h.z - 0.06), (0.17, hips_h.z + 0.05),
             (0.155, hips_h.z + 0.18), (0.165, hips_h.z + 0.32), (0.16, coat_top), (0.1, coat_top + 0.06)]
coat = geo.lathe("Coat", [(r * s / 0.889 * 0.889, z) for r, z in coat_prof], segments=48, cap_bottom=False, cap_top=False)
geo.deform_verts(coat, lambda v: Vector((v.x, v.y * 0.82, v.z)))
geo.subsurf(coat, 1)
geo.apply_mod(coat, "Subsurf")
mat.assign(coat, COAT)
rig.skin(coat, arm, "distance")
pin_z = hips_h.z + 0.02
geo.vertex_group(coat, "pin", lambda co: 1.0 if co.z > pin_z else max(0.0, 1 - (pin_z - co.z) / 0.12))
phys.cloth(coat, "denim", pin_group="pin", quality=6, mass=0.05, tension=25, bending=2.0)
phys.collision(body, thickness=0.01)

# ------------------------------------------------------------------ 머플러 (목 둘레 + 늘어진 꼬리 천)
nh, nt = B["neck"]
neck_c = nh.lerp(nt, 0.4)
wrap = geo.torus("ScarfWrap", 0.085, 0.035, seg=40, ring=12, loc=tuple(neck_c))
wrap.scale = (1.0, 0.9, 0.8)
core.apply_transform(wrap)
mat.assign(wrap, SCARF)
rig.skin(wrap, arm, "distance")
tail = geo.plane("ScarfTail", (0.11, 0.42), subdiv=16, loc=(neck_c.x + 0.075, neck_c.y - 0.1, neck_c.z - 0.22), rot=(90, 0, 8))
geo.solidify(tail, 0.012)
mat.assign(tail, SCARF)
rig.skin(tail, arm, "distance")
geo.vertex_group(tail, "pin", lambda co: 1.0 if co.y > 0.17 else 0.0)   # 평면 로컬 +Y = 위쪽(회전 전)
phys.cloth(tail, "cotton", pin_group="pin", quality=6, mass=0.02, bending=1.5)

# ------------------------------------------------------------------ 보행 + 바람
gait = motion.gait(arm, speed=SPEED, start=F0, end=F1)
W.setup(speed=7.0, from_deg=90, gust=0.35, gust_period=3.0, turbulence=0.3)
W.sway(hair_all, stiffness=0.35, natural_hz=1.2, anchor="top")

# ------------------------------------------------------------------ 찢어짐: 무릎 굽힘 최대 연신 지점
scene().frame_set(TEAR_FRAME - 6)
import bpy  # noqa: E402
dg = bpy.context.evaluated_depsgraph_get()
tl = tights[0]
ev = tl.evaluated_get(dg)
me_ev = ev.to_mesh()
knee_w = arm.matrix_world @ arm.pose.bones["shin.L"].head
best, best_p = -1.0, None
for v, a in zip(me_ev.vertices, me_ev.attributes["stretch"].data):
    pw = tl.matrix_world @ v.co
    front = (pw - knee_w).dot(Vector((0, -1, 0))) > 0.0          # 무릎 앞면(진행 방향 -Y)
    if (pw - knee_w).length < 0.065 and front and a.value > best:
        best, best_p = a.value, pw.copy()
ev.to_mesh_clear()
tear_info = {"frame": TEAR_FRAME, "stretch_at_tear": round(best, 3), "at": [round(x, 3) for x in best_p]}
garment.tear(tl, at=tuple(best_p), frame=TEAR_FRAME, radius=0.016, recoil_tau=0.09, run_length=0.2,
             run_speed=0.8, down_bias=0.85)
scene().frame_set(F0)

# ------------------------------------------------------------------ 거리 환경
path_len = SPEED * (F1 - F0) / FPS + 4
road = geo.plane("Road", (7, path_len + 10), loc=(-4.6, -path_len / 2 + 2, -0.15))
mat.assign(road, mat.concrete("Asphalt", "#2b2c2e"))
walk = geo.cube("Sidewalk", (2.6, path_len + 10, 0.15), loc=(0, -path_len / 2 + 2, -0.075))
mat.assign(walk, mat.concrete("Pavers", "#8d877c"))
curb = geo.cube("Curb", (0.15, path_len + 10, 0.18), loc=(-1.35, -path_len / 2 + 2, -0.06))
mat.assign(curb, mat.concrete("CurbStone", "#a8a39a"))
win = mat.emission("Window", (1.0, 0.72, 0.42), 6)
for i in range(6):
    bld = geo.cube(f"Building{i}", (3, 3.2, 6 + (i % 3) * 2.5), loc=(3.0, 3 - i * 3.3, (6 + (i % 3) * 2.5) / 2 - 0.15))
    mat.assign(bld, mat.concrete(f"Facade{i}", ["#6e5b4e", "#5b6068", "#7a6a58"][i % 3]))
    for k in range(3):
        for j in range(2):
            w_ = geo.plane(f"Win{i}{k}{j}", (0.8, 1.1), loc=(1.49, 3 - i * 3.3 - 0.7 + j * 1.4, 1.6 + k * 1.9), rot=(90, 0, 90))
            mat.assign(w_, win)
lamp_mat = mat.emission("LampGlow", (1.0, 0.75, 0.45), 25)
for i in range(3):
    y = 1 - i * 3.2
    pole = geo.cylinder(f"Lamp{i}", 0.04, 4.0, 10, loc=(-1.1, y, 1.85))
    mat.assign(pole, mat.metal(f"LampPole{i}", "#2a2a2a", 0.5))
    bulb = geo.sphere(f"Bulb{i}", 0.12, segments=16, rings=8, loc=(-0.85, y, 3.8))
    mat.assign(bulb, lamp_mat)
    light.point(f"LampLight{i}", loc=(-0.85, y, 3.65), power=450, color=3000, size=0.15)
for i, y in enumerate((-0.5, -4.0, -7.5)):
    trunk = geo.tube_along(f"Tree{i}", [(-1.9, y, -0.15), (-1.9, y, 2.2), (-1.85, y, 3.6)], [0.12, 0.08, 0.04], 10)
    crown = geo.sphere(f"Crown{i}", 1.1, ico=3, loc=(-1.85, y, 3.7))
    geo.displace_noise(crown, 0.35, 0.7)
    mat.assign(trunk, mat.wood(f"Bark{i}", "#5a4030", "#2a1a10"))
    mat.assign(crown, mat.principled(f"Leaves{i}", "#8a5a1c", 0.75, Subsurface=0.15))   # 늦가을 단풍
    tree = geo.join([trunk, crown], f"Tree{i}")
    W.sway(tree, stiffness=3.0, natural_hz=0.4, seed=i)
leaf = geo.plane("Leaf", (0.09, 0.06))
mat.assign(leaf, mat.principled("LeafMat", "#a0621e", 0.7))
leaf_src = geo.plane("LeafSource", (3.0, path_len), loc=(1.0, -path_len / 2 + 2, 3.0))
leaf_src.hide_render = True
leaves = fx.particles(leaf_src, count=180, lifetime=90, velocity=0.0, gravity=0.25, instance=leaf, size=1.0,
                      size_random=0.4, brownian=0.8, drag=0.6, name="FallingLeaves")
leaves.settings.use_rotations = True
leaves.settings.angular_velocity_mode = "RAND"
leaves.settings.angular_velocity_factor = 4.0
W.apply_particles(leaves)

# ------------------------------------------------------------------ 조명 / 카메라
light.sky(sun_elevation=4, sun_rotation=250, strength=0.35)
light.area("CharFill", loc=(1.6, -2.4, 2.2), power=35, target=(0, 0, 1.0), size=2.0, color=6500)
anim.key(get("CharFill"), "location", {F0: (1.6, -2.4, 2.2), F1: (1.6, -2.4 - SPEED * (F1 - F0) / FPS, 2.2)}, "LINEAR")
light.world_fog(0.006, (0.7, 0.72, 0.8))
dolly = geo.empty("CamDolly")
travel = SPEED * (F1 - F0) / FPS
anim.key(dolly, "location", {F0: (0, 0, 0), F1: (0, -travel, 0)}, "LINEAR")
cam = render.camera("FollowCam", loc=(1.3, -2.9, 1.3), target=(0.0, 0.1, 0.8), lens=32)   # 캐릭터 왼쪽(+X) 3/4 앞
parent(cam, dolly)
anim.camera_shake(cam, 0.006, 10)
# 찢어지는 순간 무릎 클로즈업 (타임라인 마커로 카메라 전환)
knee_track = geo.empty("KneeTarget")                  # 왼쪽 무릎(허벅지 본 끝)에 부착 → 카메라가 계속 주시
knee_track.parent, knee_track.parent_type, knee_track.parent_bone = arm, "BONE", "thigh.L"
knee_track.location = (0, 0, 0)
cc = render.camera("KneeCam", loc=(-0.05, -0.85, 0.5), target=knee_track, lens=60, active=False, track=True,
                   dof_target=knee_track, fstop=2.8)
parent(cc, dolly)
for f, c in ((F0, cam), (TEAR_FRAME - 4, cc), (TEAR_FRAME + 30, cam)):
    m = scene().timeline_markers.new(f"cam_{f}", frame=f)
    m.camera = c
render.setup("CYCLES", samples=96, res=(1600, 900), motion_blur=True)

# ------------------------------------------------------------------ Unity 내보내기
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "street_unity")


def bake_torn_copy(src, frame):
    """찢어진 상태를 정적 메쉬로 굽기 (Unity 에서 찢어지는 순간 메쉬 교체용).
    rest 포즈로 평가: 포즈 상태로 구우면 FitShrinkwrap 대상인 몸이 그 프레임 자세로 남아 그 모양이 저장되고,
    Unity 스키닝이 한 번 더 적용되어 판처럼 펼쳐졌음. 찢어짐 GN 은 rest_pos·시간만 써서 구멍 모양은 같음."""
    arm.data.pose_position = "REST"
    scene().frame_set(frame)
    d = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(d), depsgraph=d)
    arm.data.pose_position = "POSE"
    scene().frame_set(frame)
    o = core.new_object(src.name + "_Torn", me)
    o.parent = arm
    mm = o.modifiers.new("Armature", "ARMATURE")
    mm.object = arm
    o.data.materials.clear()
    o.data.materials.append(TIGHTS)
    return o


feet_check = motion.verify_feet(arm, F0, F1)          # 본 이름 변경(humanoid) 전에 검증
stretch_check = {f: garment.stretch_stats(tights[0], f)["stretch"] for f in (F0, TEAR_FRAME - 6, F1)}
tear_state = {f: {k: v for k, v in garment.stretch_stats(tights[0], f).items() if k in ("tear", "run", "verts")}
              for f in (TEAR_FRAME - 1, TEAR_FRAME + 6, TEAR_FRAME + 30)}
torn = bake_torn_copy(tights[0], TEAR_FRAME + 30)
scene().frame_set(F0)
unity.humanoid_names(arm)
export_objs = [arm]                                   # 자식(몸·머리·머리카락·의상·찢어진 타이츠) 포함
fbx = unity.export(os.path.join(OUT, "StreetWalker.fbx"), export_objs, rig_mode="baked")
torn.hide_render = True
torn.hide_viewport = True
# Unity 실사용 매니페스트: 재질·천·찢어짐 교체 시각·바람·검증 기대값
from bforge import unity_kit  # noqa: E402
manifest = unity_kit.write_manifest(fbx, arm, extra={
    "tear": {"mesh": "TightsL", "torn_mesh": "TightsL_Torn", "time_s": round(TEAR_FRAME / FPS, 3)},
    "expected": {"speed_mps": SPEED, "clip_s": round((F1 - F0) / FPS, 3), "forward": "+Z", "min_bones": 15,
                 "max_tris": 60000},
    "cloth_colliders": ["LeftUpperLeg", "LeftLowerLeg", "RightUpperLeg", "RightLowerLeg", "Hips"]})

RESULT = {"gait": {k: gait[k] for k in ("stride", "cadence_spm", "duty", "foot_slide_max_m")},
          "feet": feet_check, "tear": tear_info, "stretch_L": stretch_check,
          "tear_state": tear_state,
          "wind": dict(scene()["bforge_wind"]), "unity_fbx": fbx, "unity_manifest": manifest}
scene().frame_set(F0)
