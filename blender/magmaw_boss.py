"""보스 'Magmaw' — 페르소나 + 레퍼런스 사진 → 측정 일치 → Unity 실사용 에셋 (bforge 통합 예제).

입력:  docs/reference/magmaw_persona.json (페르소나), 정면 레퍼런스 (persona.reference.front)
과정:  ① persona.design → 측정 목표(체급·실루엣·60-30-10 팔레트·텔레그래프 시간·지형)
       ② 형태 파라미터 자동 보정: 빌드 → 정면 스냅샷 → ref.compare → 좌표 하강 (점수 최대화)
       ②-b 질감 보정: 균열 폭·균열 셀 크기를 사진의 질감·색 배치 지표(세부 에너지·윤곽선 밀도·무늬 크기)로 좌표 하강
       ③ 사족 리그 + 접지 보행 + 6 클립 (페르소나 템포) → persona.check
       ④ 텍스처 베이크 → Generic FBX(클립 6개) + 매니페스트
       ⑤ 화산 칼데라 아레나 지형 (평탄 반경·고저차·소품) → Unity Terrain 데이터
출력:  out/magmaw_unity/ (Unity 용), out/magmaw/ (비교·검사·프리뷰)
"""
import json
import math
import os

from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REF_DIR = os.path.join(ROOT, "docs", "reference")
OUT = os.path.join(ROOT, "out", "magmaw")
OUT_U = os.path.join(ROOT, "out", "magmaw_unity")
os.makedirs(OUT, exist_ok=True)
os.makedirs(OUT_U, exist_ok=True)

with open(os.path.join(REF_DIR, "magmaw_persona.json"), encoding="utf-8") as f:
    P = json.load(f)
REF_FRONT = os.path.join(REF_DIR, P["reference"]["front"])
ref_a = ref.analyze(REF_FRONT)
REF_SIDE = os.path.join(REF_DIR, P["reference"]["side"]) if P["reference"].get("side") else None
ref_s = ref.analyze(REF_SIDE) if REF_SIDE else None        # 측면: 몸 길이·머리/꼬리 비율 (정면에선 안 보임)
spec = persona.design(P, reference=ref_a)             # 사진 = 팔레트·실루엣 우선, 페르소나 = 크기·템포·지형
PAL = {c["role"]: c["hex"] for c in spec["palette"]}
set_frames(1, 120, fps=30)


# ------------------------------------------------------------------ 재질 (페르소나 60-30-10)
def shell_material():
    m = bpy.data.materials.new("MagmawShell")
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.5
    mix = nt.nodes.new("ShaderNodeVectorMath")
    mix.operation = "MULTIPLY_ADD"
    mix.inputs[1].default_value = (0.35, 0.35, 0.35)
    nt.links.new(nz.outputs["Color"], mix.inputs[0])
    nt.links.new(tc.outputs["Object"], mix.inputs[2])
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.feature = "DISTANCE_TO_EDGE"
    vo.inputs["Scale"].default_value = 2.2
    nt.links.new(mix.outputs[0], vo.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")                  # 경계 0.035 이내 = 균열
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 0.035
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    nt.links.new(vo.outputs["Distance"], mr.inputs["Value"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")                  # 몸체 색 + 미세 얼룩
    ramp.color_ramp.elements[0].color = (*core.hex_color(PAL["primary"])[:3], 1)
    ramp.color_ramp.elements[1].color = tuple(min(1, c * 1.6) for c in ramp.color_ramp.elements[0].color[:3]) + (1,)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    b.inputs["Emission Color"].default_value = (*core.hex_color(PAL["accent"])[:3], 1)
    em = nt.nodes.new("ShaderNodeMath")
    em.operation = "MULTIPLY"
    em.inputs[1].default_value = 8.0
    nt.links.new(mr.outputs["Result"], em.inputs[0])
    nt.links.new(em.outputs[0], b.inputs["Emission Strength"])
    return m


SHELL = shell_material()
SKIN = mat.principled("MagmawSkin", PAL["secondary"], roughness=0.75)
EYE = mat.principled("MagmawEye", PAL["accent"], roughness=0.3)
EYE.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (*core.hex_color(PAL["accent"])[:3], 1)
EYE.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 10.0


# ------------------------------------------------------------------ 형태 (파라미터화)
def build(wx=1.0, sh=1.0, head=1.0, ln=1.0, name="MagmawBody"):        # 메쉬 이름 ≠ 아마추어 이름 (FBX 노드명 충돌 → .001)
    parts = []
    shell = geo.sphere("Shell", radius=1.0, segments=40, rings=20)
    geo.deform_verts(shell, lambda v: Vector((v.x * 1.32 * wx, v.y * 1.5 * ln, (v.z if v.z > 0 else v.z * 0.55) * 0.78 * sh + 1.25)))
    mat.assign(shell, SHELL)
    parts.append(shell)
    import math
    for row_y in (-0.35, 0.45):
        for cx in (-0.8, -0.4, 0.0, 0.4, 0.8):
            x = cx * wx
            top = 1.25 + 0.78 * sh * math.sqrt(max(0.0, 1 - (x / (1.32 * wx)) ** 2 - (row_y / (1.5 * ln)) ** 2))
            sp = geo.cone("Spike", r1=0.16, r2=0.0, depth=0.5, segments=8, loc=(x, row_y, top + 0.15))
            mat.assign(sp, SHELL)
            parts.append(sp)
    belly = geo.sphere("Belly", radius=1.0, segments=32, rings=16, loc=(0, 0.1, 0.95), scale=(1.05 * wx, 1.35 * ln, 0.42))
    mat.assign(belly, SKIN)
    neck = geo.tube_along("Neck", [(0, -0.9, 1.05), (0, -1.3, 1.02)], [0.34, 0.3], segments=16)
    hd = geo.sphere("Head", radius=0.44 * head, segments=24, rings=14, loc=(0, -1.5, 1.0), scale=(1.0, 1.1, 0.86))
    jaw = geo.sphere("Jaw", radius=1.0, segments=20, rings=10, loc=(0, -1.55, 0.72), scale=(0.36 * head, 0.45 * head, 0.14))
    for o in (neck, hd, jaw):
        mat.assign(o, SKIN)
    parts += [belly, neck, hd, jaw]
    for ex in (-0.17, 0.17):
        e = geo.sphere("Eye", radius=0.055, segments=12, rings=8, loc=(ex * head, -1.5 - 0.44 * head * 1.05, 1.1))
        mat.assign(e, EYE)
        parts.append(e)
    for x in (-0.98 * wx, 0.98 * wx):
        for y in (-1.0, 1.0):
            leg = geo.tube_along("Leg", [(x, y, 1.0), (x, y - 0.05, 0.5), (x, y, 0.12)], [0.26, 0.22, 0.24], segments=14)
            foot = geo.sphere("Foot", radius=0.27, segments=16, rings=8, loc=(x, y - 0.06, 0.1), scale=(1.0, 1.2, 0.45))
            mat.assign(leg, SKIN)
            mat.assign(foot, SKIN)
            parts += [leg, foot]
    tail = geo.tube_along("Tail", [(0, 1.4, 1.0), (0, 1.95, 0.75), (0, 2.45, 0.42)], [0.26, 0.15, 0.04], segments=12)
    mat.assign(tail, SKIN)
    parts.append(tail)
    return geo.join(parts, name)


def clear(o):
    me = o.data
    bpy.data.objects.remove(o)
    if me.users == 0:
        bpy.data.meshes.remove(me)


# ------------------------------------------------------------------ ② 레퍼런스 일치 자동 보정
log = []


def evaluate(p, tag):
    """정면(+측면) 스냅샷 → 비교. 점수 = 뷰 평균, metrics 는 뷰별."""
    o = build(**p)
    path = os.path.join(OUT, f"fit_{tag}.png")
    ref.snapshot([o], path, view="front", res=192, samples=8)
    c = ref.compare(ref_a, path)
    if ref_s is not None:
        ps = os.path.join(OUT, f"fit_{tag}_side.png")
        ref.snapshot([o], ps, view="side", res=192, samples=8)
        cs = ref.compare(ref_s, ps)
        c = {**c, "score": (c["score"] + cs["score"]) / 2, "side": cs["metrics"]}
    clear(o)
    log.append({"tag": tag, "params": dict(p), "score": c["score"], "front": c["metrics"], "side": c.get("side")})
    return c


params = {"wx": 1.0, "sh": 1.0, "head": 1.0, "ln": 1.0}
best = evaluate(params, "start")
start_metrics = {"front": dict(best["metrics"]), "side": best.get("side")}
for rnd in range(2):
    for k in params:
        for f in ((0.85, 1.15) if rnd == 0 else (0.93, 1.07)):
            trial = {**params, k: round(params[k] * f, 3)}
            c = evaluate(trial, f"r{rnd}_{k}_{f}")
            if c["score"] > best["score"] + 1e-4:
                best, params = c, trial
print("FIT start", start_metrics, "→ best", best["metrics"], best.get("side"), "score", round(best["score"], 3), "params", params)

# ------------------------------------------------------------------ ③ 최종 형태 + 리그 + 클립
body = build(**params)
# 절대 크기는 페르소나(체급)가 결정: 사진에서 맞춘 비율은 유지하고 균일 스케일로 목표 높이 중앙에 맞춤
bpy.context.view_layer.update()
top = max((body.matrix_world @ v.co).z for v in body.data.vertices)
K = sum(spec["targets"]["height_m"]) / 2 / top
geo.deform_verts(body, lambda v: v * K)
print("SCALE", round(top, 3), "->", round(top * K, 3), "k", round(K, 3))


# ②-b 질감 보정 (최종 크기에서: 무늬는 오브젝트 좌표 기준이라 스케일 후에 맞춤)
def shell_nodes():
    nt = SHELL.node_tree
    return (next(n for n in nt.nodes if n.bl_idname == "ShaderNodeMapRange"),
            next(n for n in nt.nodes if n.bl_idname == "ShaderNodeTexVoronoi"))


def set_pattern(crack, cell, glow=1.0):
    mr, vo = shell_nodes()
    next(n for n in SHELL.node_tree.nodes if n.bl_idname == "ShaderNodeMath").inputs[1].default_value = 8.0 * glow   # 발광 세기
    mr.inputs["From Max"].default_value = 0.035 * crack     # 균열 폭
    vo.inputs["Scale"].default_value = 2.2 * cell / K        # 균열 셀 밀도 (스케일 보정)


def eval_pattern(tp, tag):
    set_pattern(**tp)
    path = os.path.join(OUT, f"tex_{tag}.png")
    ref.snapshot([body], path, view="front", res=384, samples=8)      # 질감은 최종과 같은 해상도로 (가는 균열이 뭉개지지 않게)
    c = ref.compare(ref_a, path)
    # 강조색(발광) 면적도 사진과 같게: 사진 비중 대비 |ln 비| 를 감점 (과노출되면 다른 색으로 측정됨)
    acc_ref = ref.color_share(REF_FRONT, PAL["accent"], glow=True)
    acc_got = ref.color_share(path, PAL["accent"], glow=True)
    c = {**c, "score": c["score"] - 0.1 * min(1.0, abs(math.log((acc_got + 0.003) / (acc_ref + 0.003))))}
    if ref_s is not None:
        ps = os.path.join(OUT, f"tex_{tag}_side.png")
        ref.snapshot([body], ps, view="side", res=384, samples=8)
        c = {**c, "score": (c["score"] + ref.compare(ref_s, ps)["score"]) / 2}
    tex_log.append({"tag": tag, "params": dict(tp), "score": round(c["score"], 4), "accent": round(acc_got, 4),
                    **{k: c["metrics"].get(k) for k in ("layout_de", "detail_err", "edge_err", "pattern_err")}})
    return c


tex_log = []
tparams = {"crack": 1.0, "cell": 1.0, "glow": 1.0}
tbest = eval_pattern(tparams, "start")
for rnd, fs in enumerate(((0.3, 0.5, 0.7, 1.4), (0.6, 0.8, 1.25), (0.9, 1.1))):
    for k in tparams:
        for f in fs:
            trial = {**tparams, k: round(tparams[k] * f, 3)}
            c = eval_pattern(trial, f"r{rnd}_{k}_{f}")
            if c["score"] > tbest["score"] + 1e-4:
                tbest, tparams = c, trial
set_pattern(**tparams)
print("TEX", tex_log[0], "->", tparams, round(tbest["score"], 3), tbest["metrics"])
front = os.path.join(OUT, "front_final.png")
ref.snapshot([body], front, view="front", res=384, samples=16)
final_cmp = ref.compare(ref_a, front, diff_path=os.path.join(OUT, "front_diff.png"))


# ③-b 색 보정 루프: 사진의 역할 색(primary/secondary)과 렌더의 가장 가까운 색 비교 → 재질 색에 선형 배율
def shell_ramp():
    return next(n for n in SHELL.node_tree.nodes if n.bl_idname == "ShaderNodeValToRGB").color_ramp.elements


def skin_bsdf():
    return SKIN.node_tree.nodes["Principled BSDF"].inputs["Base Color"]


color_log = []
for it in range(3):
    if final_cmp["pass"]["palette_de"] and final_cmp["pass"].get("layout_de", True):
        break
    g = ref.color_gains(ref_a, front, [PAL["primary"], PAL["secondary"]])
    color_log.append({"iter": it, "palette_de": final_cmp["metrics"]["palette_de"], "gains": g})
    gp, gs = g[PAL["primary"]]["gain"], g[PAL["secondary"]]["gain"]
    for el in shell_ramp():
        el.color = tuple(min(1.0, c * k) for c, k in zip(el.color[:3], gp)) + (1,)
    skin_bsdf().default_value = tuple(min(1.0, c * k) for c, k in zip(skin_bsdf().default_value[:3], gs)) + (1,)
    ref.snapshot([body], front, view="front", res=384, samples=16)
    final_cmp = ref.compare(ref_a, front, diff_path=os.path.join(OUT, "front_diff.png"))
print("COLOR", [(c["iter"], c["palette_de"]) for c in color_log], "->", final_cmp["metrics"]["palette_de"], final_cmp["all_pass"])
side_cmp = None
if ref_s is not None:
    side = os.path.join(OUT, "side_final.png")
    ref.snapshot([body], side, view="side", res=384, samples=16)
    side_cmp = ref.compare(ref_s, side, diff_path=os.path.join(OUT, "side_diff.png"))
    print("SIDE", side_cmp["metrics"], side_cmp["all_pass"])
arm = creature.quadruped("Magmaw", shoulder_h=1.0 * K, body_len=2.0 * K, width=1.96 * params["wx"] * K, neck_len=0.55 * K,
                         head_len=0.5 * K, tail_len=1.2 * K, tail_segments=4)
rig.skin(body, arm, "distance")
clips = creature.all_clips(arm, spec["clips"])
check = persona.check(spec, [arm], snapshot=front, clips=clips)
print(persona.table(check))

# ------------------------------------------------------------------ ④ Unity 에셋
tex = unity.bake_textures([body], OUT_U, size=1024)
scene().frame_set(1)
fbx = unity.export(os.path.join(OUT_U, "Magmaw.fbx"), [arm], rig_mode="baked")
manifest = unity_kit.write_manifest(fbx, arm, extra={
    "expected": {"speed_mps": clips["move"]["speed_mps"], "clip_s": clips["move"]["seconds"], "forward": "+Z",
                 "min_bones": 0, "max_tris": 60000},
    "persona": {"name": P["name"], "rules": spec["rules"]}})

# ------------------------------------------------------------------ ⑤ 아레나 지형
ts = spec["terrain"]
t = terrain.generate("MagmawCaldera", size=120, res=257, relief=ts["relief_m"], style="volcanic", seed=3,
                     arena_radius=ts["arena_radius_m"], palette=ts["palette"])
terrain.scatter(t, "spire", per_100m2=ts["vegetation_per_100m2"], seed=5)
tstats = terrain.stats(t)
tcheck = persona.check(spec, terrain=tstats)
print(persona.table(tcheck))
tfiles = terrain.export_unity(t, OUT_U)

# ------------------------------------------------------------------ 프리뷰 (칼데라 위의 보스)
floor = terrain._height_at(t, 0, 0)
arm.location.z = floor
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene().collection.objects.link(sun)
sun.data.energy = 3.0
sun.data.color = (1.0, 0.85, 0.7)
sun.rotation_euler = (0.9, 0.2, 2.4)
w = bpy.data.worlds.new("Ash")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.08, 0.04, 0.03, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.6
scene().world = w
cam = render.camera("Cam", loc=(-6.5, -9.5, floor + 4.0), target=(0, 0, floor + 1.2), lens=32)
scene().frame_set(1)
arm.animation_data.action = bpy.data.actions[clips["roar"]["action"]]
scene().frame_set(28)
render.setup("CYCLES", 48, (1280, 720), fps=30, view="AgX")

report = {"persona": P["name"], "rules": spec["rules"], "fit": {"start": start_metrics, "final": final_cmp["metrics"],
          "score_start": log[0]["score"], "score_final": final_cmp["score"], "params": params, "passes": final_cmp["pass"],
          "hints": final_cmp["hints"], "iterations": log, "color_correction": color_log,
          "texture": {"params": tparams, "start": tex_log[0], "iterations": tex_log},
                  "side": side_cmp and {"final": side_cmp["metrics"], "passes": side_cmp["pass"], "score": side_cmp["score"],
                                        "hints": side_cmp["hints"]}},
          "persona_check": check, "terrain_check": tcheck, "terrain": tstats, "clips": clips,
          "textures": tex, "fbx": fbx, "manifest": manifest, "terrain_manifest": tfiles["manifest"]}
with open(os.path.join(OUT, "magmaw_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1, default=str)
RESULT = {k: report[k] for k in ("fit", "terrain", "fbx", "manifest", "terrain_manifest")}
RESULT["persona_pass"] = check["all_pass"]
RESULT["terrain_pass"] = tcheck["all_pass"]
