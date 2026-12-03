"""사진 → 최종 형태 자동 맞춤 예제 (creature.auto_fit): 날개 가고일 'Stoneclaw'.

입력:  정면·측면 레퍼런스 (사용자 사진이 없어 '숨긴 정답 형태' 로 그린 테스트 컨셉 → docs/reference/stoneclaw_*_TEST.png)
과정:  ① persona.design (body=gargoyle → 이족 + 날개, 리그 치수 힌트)
       ② creature.auto_fit: 기본 형태에서 출발 → 굵기·팔다리·머리·길이·폭 좌표 하강 (정면+측면 점수 평균)
          → 몸 무늬 세기·크기를 질감 지표(세부·윤곽선·무늬 크기·색 배치)로 좌표 하강 → 스킨된 최종 몸체
       ③ 클립 7종(fly 포함) → persona.check → 텍스처 베이크 → Unity Generic FBX + manifest
출력:  out/autofit/ (비교 이미지·보고서), out/autofit_unity/ (Unity 용)
정답 형태를 알기 때문에 '사진에서 형태를 얼마나 되찾는지' 를 수치로 확인할 수 있다 (실제 사진이면 reference 만 바꾸면 됨).
"""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "out", "autofit")
OUT_U = os.path.join(ROOT, "out", "autofit_unity")
REF = os.path.join(ROOT, "docs", "reference")
os.makedirs(OUT, exist_ok=True)
os.makedirs(OUT_U, exist_ok=True)
set_frames(1, 120, fps=30)

P = {"name": "Stoneclaw", "kind": "boss", "body": "gargoyle", "role": "brute", "element": "earth", "scale": 2.0,
     "story": "성당 지붕의 고대 석상, 밤이면 날개를 펴고 내려온다. 이끼 낀 돌 피부에 얼룩이 번져 있다.",
     "story_effects": {"traits": ["armored"], "froude": 0.85, "why": "돌 피부 = 단단하고 무거움 (키워드 표에 '돌 피부' 없음)"}}
spec0 = persona.design(P)

# ------------------------------------------------------------------ 테스트 레퍼런스 (숨긴 정답)
TRUTH = {"girth": 1.35, "limb": 1.2, "head": 0.85, "length": 0.9, "width": 1.15, "pattern_scale": 1.6, "pattern_amt": 0.8}
ref_spec = json.loads(json.dumps(spec0))
ref_spec["palette"][0]["hex"], ref_spec["palette"][1]["hex"] = "#4a4d48", "#7d8a5a"    # 돌 회색 + 이끼 초록
arm_t, body_t = creature.build_from_spec(ref_spec, "Truth", TRUTH, loc=(0, 40, 0), skin=False)
RF = os.path.join(REF, "stoneclaw_front_TEST.png")
RS = os.path.join(REF, "stoneclaw_side_TEST.png")
ref.snapshot([body_t], RF, view="front", res=384, samples=16)
ref.snapshot([body_t], RS, view="side", res=384, samples=16)
creature._purge([body_t, arm_t])

# ------------------------------------------------------------------ ① 사진 우선 스펙 → ② 자동 맞춤
ra = ref.analyze(RF)
spec = persona.design(P, reference=ra)                    # 팔레트·실루엣·강조색 비중은 사진, 크기·템포는 페르소나
fit = creature.auto_fit(spec, RF, RS, "Stoneclaw", work_dir=os.path.join(OUT, "fit"))
arm, body = fit["arm"], fit["body"]
print("FIT start", fit["start"]["score"], "→", fit["score"], "shape", fit["shape"], "truth", TRUTH)
front = os.path.join(OUT, "front_final.png")
side = os.path.join(OUT, "side_final.png")
ref.snapshot([body], front, view="front", res=384, samples=16)
ref.snapshot([body], side, view="side", res=384, samples=16)
cf = ref.compare(RF, front, diff_path=os.path.join(OUT, "front_diff.png"))
cs = ref.compare(RS, side, diff_path=os.path.join(OUT, "side_diff.png"))
print("FRONT", cf["metrics"], cf["all_pass"], cf["hints"])
print("SIDE", cs["metrics"], cs["all_pass"], cs["hints"])

# ------------------------------------------------------------------ ③ 클립 + 검사 + Unity
clips = creature.all_clips(arm, spec["clips"])
chk = persona.check(spec, [arm], snapshot=front, clips=clips)
print(persona.table(chk))
tex = unity.bake_textures([body], OUT_U, size=512)
scene().frame_set(1)
fbx = unity.export(os.path.join(OUT_U, "Stoneclaw.fbx"), [arm], rig_mode="baked")
mv = clips["move"]
man = unity_kit.write_manifest(fbx, arm, extra={
    "expected": {"speed_mps": mv["speed_mps"], "clip_s": mv["seconds"], "forward": "+Z", "min_bones": 0, "max_tris": 60000},
    "persona": {"name": P["name"], "rules": spec["rules"]}})

# 프리뷰: 레퍼런스 정답(왼쪽 자리) 대신 최종 몸체의 비행 자세
arm.animation_data.action = bpy.data.actions[clips["fly"]["action"]]
scene().frame_set(8)
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene().collection.objects.link(sun)
sun.data.energy = 3.5
sun.rotation_euler = (0.8, 0.1, 0.6)
ground = geo.plane("Ground", size=40)
mat.assign(ground, mat.principled("Ground", "#3a3632", roughness=0.9))
render.camera("Cam", loc=(7, -9, 4.5), target=(0, 0, 2.2), lens=30)
render.setup("CYCLES", 32, (1024, 640), fps=30, view="AgX")

report = {"persona": P, "rules": spec["rules"], "truth": TRUTH, "fit": {k: fit[k] for k in ("shape", "score", "start")},
          "front": cf, "side": cs, "persona_check": chk, "clips": clips, "textures": tex, "fbx": fbx, "manifest": man,
          "iterations": fit["log"]}
with open(os.path.join(OUT, "autofit_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1, default=str)
RESULT = {"score": [fit["start"]["score"], fit["score"]], "shape": fit["shape"], "truth": TRUTH,
          "front_pass": cf["all_pass"], "side_pass": cs["all_pass"], "persona_pass": chk["all_pass"], "fbx": fbx}
