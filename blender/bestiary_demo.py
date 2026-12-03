"""새 체형 3종 — 날개 달린 용·거미·뱀: 페르소나 → 리그 힌트 → 리그·블록아웃·클립 → 검사 → Unity Generic FBX.

각 크리처: persona.design (body 별칭 + story) → spec['rig'] 치수 → creature.quadruped(wingspan)/arachnid/serpent
→ creature.blockout (스킨된 대역 메쉬) → creature.all_clips (용은 fly 포함) → persona.check → unity.export + manifest.
출력: out/bestiary_unity/ (Unity 용 FBX·매니페스트), out/bestiary/ (보고서·프리뷰)
"""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "out", "bestiary")
OUT_U = os.path.join(ROOT, "out", "bestiary_unity")
os.makedirs(OUT, exist_ok=True)
os.makedirs(OUT_U, exist_ok=True)
set_frames(1, 120, fps=30)

PERSONAS = [
    {"name": "Cinderwing", "kind": "boss", "body": "dragon", "role": "brute", "element": "fire", "scale": 2.5,
     "traits": ["wrathful"], "story": "화산 위 하늘을 나는 분노의 용. 공격 전 날개를 펼쳐 신호한다."},
    {"name": "Silkfang", "kind": "boss", "body": "spider", "role": "agile", "element": "poison", "scale": 2.0,
     "traits": ["cunning"], "story": "어둠 속을 재빠르게 움직이는 교활한 거미."},
    {"name": "Mireserpent", "kind": "boss", "body": "serpent", "role": "guardian", "element": "water", "scale": 2.5,
     "story": "늪을 느리게 미끄러지는 고대의 뱀, 눈이 빛난다."},
]

report, rigs = {}, []
for i, P in enumerate(PERSONAS):
    spec = persona.design(P)
    h = spec["rig"]
    loc = (i * 8.0 - 8.0, 0, 0)
    if h["kind"] == "quadruped":
        Hs = h["shoulder_h"]
        arm = creature.quadruped(P["name"], shoulder_h=Hs, body_len=1.8 * Hs, width=0.7 * Hs, neck_len=0.8 * Hs,
                                 head_len=0.5 * Hs, tail_len=1.6 * Hs, loc=loc, wingspan=h["wingspan"])
    elif h["kind"] == "arachnid":
        arm = creature.arachnid(P["name"], body_h=h["body_h"], body_len=1.4 * h["body_h"], leg_span=h["leg_span"],
                                legs=h["legs"], loc=loc)
    else:
        arm = creature.serpent(P["name"], length=h["length"], radius=h["radius"], loc=loc)
    pal = {c["role"]: c["hex"] for c in spec["palette"]}
    body = creature.blockout(arm, pal)
    clips = creature.all_clips(arm, spec["clips"])
    chk = persona.check(spec, clips=clips)
    print(f"== {P['name']} ({h})")
    print(persona.table(chk))
    scene().frame_set(1)
    arm.location = (0, 0, 0)                                  # 내보내기는 원점에서 (프리뷰 배치 오프셋이 에셋에 남지 않게)
    fbx = unity.export(os.path.join(OUT_U, f"{P['name']}.fbx"), [arm], rig_mode="baked")
    arm.location = loc
    mv = clips["move"]
    man = unity_kit.write_manifest(fbx, arm, extra={
        "expected": {"speed_mps": mv["speed_mps"], "clip_s": mv["seconds"], "forward": "+Z", "min_bones": 0, "max_tris": 60000},
        "persona": {"name": P["name"], "rules": spec["rules"]}})
    rigs.append((arm, clips))
    report[P["name"]] = {"rig": h, "persona_pass": chk["all_pass"], "failed": chk["failed"], "clips": clips,
                         "fbx": fbx, "manifest": man, "tris": sum(len(p.vertices) - 2 for p in body.data.polygons)}

# ------------------------------------------------------------------ 프리뷰: 용 = 공격 텔레그래프, 거미 = 위협, 뱀 = 보행
for (arm, clips), clip in zip(rigs, ("attack", "roar", "move")):
    arm.animation_data.action = bpy.data.actions[clips[clip]["action"]]
scene().frame_set(30)
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene().collection.objects.link(sun)
sun.data.energy = 3.5
sun.rotation_euler = (0.8, 0.1, 0.6)
ground = geo.plane("Ground", size=60)
mat.assign(ground, mat.principled("Ground", "#3a3632", roughness=0.9))
render.camera("Cam", loc=(14, -16, 8), target=(0, 0, 0.8), lens=30)
render.setup("CYCLES", 32, (1280, 640), fps=30, view="AgX")

with open(os.path.join(OUT, "bestiary_report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1, default=str)
RESULT = {k: {"pass": v["persona_pass"], "failed": v["failed"], "tris": v["tris"], "fbx": v["fbx"],
              "move": {x: v["clips"]["move"].get(x) for x in ("speed_mps", "period_s", "foot_slide_m", "gait")},
              "clips": sorted(v["clips"])} for k, v in report.items()}
