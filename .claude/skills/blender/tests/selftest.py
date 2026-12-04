"""전 API 스모크 테스트 (렌더 없음). forge.py run tests/selftest.py --no-preview"""
import os
set_frames(1, 30)
ok = []

def t(name, fn):
    fn(); ok.append(name)

# geo
t("primitives", lambda: [geo.cube("c"), geo.sphere("s"), geo.sphere("i", ico=2), geo.cylinder("cy"),
                         geo.cone("co"), geo.plane("p", subdiv=3), geo.torus("t")])
t("lathe", lambda: geo.lathe("vase", [(0.3, 0), (0.5, 0.4), (0.2, 0.9), (0.25, 1.0)]))
t("tube", lambda: geo.tube_along("tube", [(0, 0, 0), (0, 0.5, 1), (0, 1, 1.5)], [0.1, 0.08, 0.05]))
t("curve", lambda: geo.curve("path", [(0, 0, 0), (2, 1, 0), (4, 0, 1)], bevel=0.02))
t("text", lambda: geo.text("txt", "bforge"))
c = get("c")
t("modifiers", lambda: [geo.bevel(c), geo.subsurf(c, 1), geo.solidify(get("p")), geo.array(get("cy"), 3),
                        geo.mirror(get("co")), geo.displace_noise(get("s"))])
t("boolean", lambda: geo.boolean(get("t"), get("i")))
t("shape_key", lambda: geo.shape_key(get("s"), "Squash", lambda v: Vector((v.x * 1.3, v.y * 1.3, v.z * .6))))
t("vgroup", lambda: geo.vertex_group(get("p"), "pin", lambda v: 1.0 if v.y > 0.4 else 0.0))
t("scatter", lambda: geo.scatter(get("p"), get("c"), density=5))
t("join", lambda: geo.join([geo.cube("j1"), geo.cube("j2", loc=(2, 0, 0))], "Joined"))

# mat
for fn in ("plastic", "rubber", "ceramic", "metal", "glass", "water", "emission", "skin", "latex", "satin",
           "velvet", "fabric", "leather", "toon", "wood", "marble", "rust", "concrete", "ground"):
    t(f"mat.{fn}", lambda fn=fn: getattr(mat, fn)(f"M_{fn}"))
for pat in ("plain", "fishnet", "rib", "sheer_shine"):
    t(f"stocking.{pat}", lambda pat=pat: mat.stocking(f"St_{pat}", denier=20, pattern=pat))
t("metal.brushed", lambda: mat.metal("Brushed", "aluminum", brushed=True))
t("outline", lambda: mat.outline(get("s")))
t("assign_by_faces", lambda: mat.assign_by_faces(get("c"), mat.emission("E2"), lambda p: p.normal.z > 0.5))

# anim
t("key", lambda: anim.key(c, "location", {1: (0, 0, 0), 30: (0, 0, 2)}, "BACK", "EASE_OUT"))
t("key_rot", lambda: anim.key(c, "rotation_euler", {1: (0, 0, 0), 30: (0, 0, 180)}))
t("loop", lambda: anim.loop(c))
t("noise", lambda: anim.noise(get("cy"), "location", 0.1))
t("turntable", lambda: anim.turntable(get("co")))
t("bounce", lambda: anim.bounce(geo.sphere("ball", 0.3), cycles=None))
t("follow_path", lambda: anim.follow_path(geo.cube("rider", .2), get("path")))
t("driver", lambda: anim.driver(get("t"), "rotation_euler", "frame*0.1", index=2))
t("shape_anim", lambda: anim.shape_key_anim(get("s"), "Squash", {1: 0, 15: 1, 30: 0}))
t("visibility", lambda: anim.visibility(get("txt"), {1: False, 10: True}))

# light
t("lights", lambda: [light.point(), light.spot(), light.area(), light.sun()])
t("three_point", lambda: light.three_point())
t("sky", lambda: light.sky(20))
t("fog", lambda: light.world_fog())
for m in ("studio", "golden_hour", "overcast", "night", "horror", "neon"):
    t(f"mood.{m}", lambda m=m: light.mood(m))
t("flicker", lambda: anim.flicker(light.point("Torch", power=100)))

# phys
t("cloth", lambda: phys.cloth(geo.plane("cl", subdiv=10, loc=(0, 0, 3)), "nylon_stretch", pin_group=None))
t("cloth_pressure", lambda: phys.cloth(geo.sphere("balloon", ico=2, loc=(3, 0, 3)), "rubber", pressure=5))
t("softbody", lambda: phys.soft_body(geo.cube("jelly", loc=(5, 0, 3)), goal=0.7))
t("collision", lambda: phys.collision(get("p")))
t("rigid", lambda: [phys.rigid_body(geo.cube("rb", loc=(-3, 0, 4))), phys.launch(get("rb"), (2, 0, 0))])
t("fit", lambda: phys.fit_garment(geo.sphere("garm", 1.05), get("s")))
t("bake", lambda: phys.bake(1, 10))

# fx
t("fire_volume", lambda: fx.fire_volume(loc=(8, 0, 0)))
t("particles", lambda: [fx.sparks(geo.plane("e1", loc=(10, 0, 0))), fx.snow(geo.plane("e2", loc=(10, 0, 5))),
                        fx.rain(geo.plane("e3", loc=(12, 0, 5))), fx.dust(geo.cube("e4", 2, loc=(14, 0, 1)))])
t("field", lambda: fx.force_field("TURBULENCE", 2))
t("explode", lambda: fx.explode(geo.sphere("boom", loc=(16, 0, 1))))
t("ocean", lambda: fx.ocean(resolution=6))
t("lightning", lambda: fx.lightning((0, 0, 5), (0, 0, 0), flash_frames=(5,)))
t("dissolve", lambda: fx.dissolve(get("vase")) if get("vase").data.materials else
  (mat.assign(get("vase"), mat.marble("VaseM")), fx.dissolve(get("vase"))))
t("hologram", lambda: fx.hologram())
t("bloom", lambda: fx.bloom())
t("vignette", lambda: fx.vignette())

# rig
arm = rig.biped("SelfRig")
t("skin", lambda: rig.skin(geo.cylinder("limb", .1, 1.8, loc=(0, 0, .9)), arm, "distance"))
t("ik", lambda: rig.ik(arm, "shin.L", geo.empty("foot_tgt", loc=(0.1, -0.2, 0.1))))
t("walk", lambda: rig.walk_cycle(arm, forward_speed=1.2))

# render
t("camera", lambda: render.camera(dof_target=get("c")))
t("frame_objects", lambda: render.frame_objects(scene().camera, [get("c"), get("s")]))
t("setup_cycles", lambda: render.setup("CYCLES", 8, (320, 180)))
t("setup_eevee", lambda: render.setup("EEVEE", 8, (320, 180)))
t("report", lambda: report.collect())

# ---- 현실 물리 모듈
from bforge import fire, garment, motion, nodes, unity, water, wind as wnd
t("wind.setup", lambda: wnd.setup(8, 270))
t("wind.beaufort", lambda: wnd.beaufort(6))
t("wind.sway", lambda: wnd.sway(geo.cone("tree", 0.3, 0.0, 3.0, 8, loc=(20, 0, 1.5)), stiffness=3))
t("wind.flag", lambda: wnd.flag("flagT", pole_loc=(22, 0, 0)))
t("wind.ocean", lambda: wnd.apply_ocean(get("Ocean")))
t("wind.particles", lambda: wnd.apply_particles(get("e3").particle_systems[0], 9.0))
t("water.phase_speed", lambda: water.phase_speed(0.05))
t("water.ripple", lambda: water.ripple_surface("Pond", (1, 1), 0.05, loc=(30, 0, 0), rain_mm_h=5,
                                               events=[(3, (30, 0), 1.0)]))
def _kelvin():
    b = geo.sphere("kboat", 0.05, loc=(29.5, 0, 0))
    anim.key(b, "location", {1: (29.5, 0, 0), 30: (30.5, 0, 0)}, "LINEAR")
    water.kelvin_wake(get("Pond"), b)
    assert abs(get("Pond")["bforge_kelvin"]["lambda0_m"] - 2 * math.pi * (1.0 / (29 / 24)) ** 2 / 9.81) < 1e-3
t("water.kelvin", _kelvin)
t("water.flow", lambda: water.flow_material())
t("water.obstacles", lambda: water.flow_obstacles(geo.plane("river", 4, subdiv=10, loc=(34, 0, 0)), collection("Rocks")))
t("water.deep", lambda: water.deep_material())
t("water.ocean_mat", lambda: water.ocean_material())
def _liquid():  # 구성만 검증 (pip bpy 의 Mantaflow 는 실행 시 크래시 → 베이크 전 제거)
    d = water.liquid(domain_loc=(40, 0, 1), inflow=geo.sphere("inflow", 0.2, loc=(39, 0, 1.5)))
    assert d.modifiers["Fluid"].domain_settings.domain_type == "LIQUID"
    for o in (d, get("inflow")):
        bpy.data.objects.remove(o)
t("water.liquid", _liquid)
t("fire.flame", lambda: fire.flame("FlameT", loc=(44, 0, 0), diameter=0.4, fuel="wood", additive="copper"))
for fu in fire.FUELS:
    t(f"fire.fuel.{fu}", lambda fu=fu: fire._flame_material(f"FM_{fu}", fu))
t("fire.spread", lambda: fire.spread(geo.plane("field", 4, subdiv=12, loc=(48, 0, 0)), [(47, 0, 0)], "grass",
                                      time_scale=20))
leg = geo.tube_along("gleg", [(52, 0, 0), (52, 0, 1)], [0.08, 0.1], 24)
stk = geo.tube_along("gstk", [(52, 0, 0), (52, 0, 1)], [0.085, 0.105], 24, cap=False)
t("garment.rest", lambda: garment.rest_tube(stk))
t("garment.fit", lambda: phys.fit_garment(stk, leg))
t("garment.stretch", lambda: garment.stretch_fx(stk))
t("garment.tear", lambda: garment.tear(stk, (52.1, 0, 0.5), frame=5))
t("garment.stats", lambda: garment.stretch_stats(stk, 10))
t("stocking.dynamic", lambda: [mat.stocking(f"SD_{p}", pattern=p, dynamic=True) for p in ("plain", "fishnet", "rib")])
ga = rig.biped("GaitRig", loc=(60, 0, 0))
t("motion.gait", lambda: motion.gait(ga, 1.4, start=1, end=30))
t("motion.verify", lambda: motion.verify_feet(ga, 1, 30))
t("motion.idle", lambda: motion.idle(rig.biped("IdleRig", loc=(62, 0, 0)), 1, 30))
t("motion.jump", lambda: motion.jump(rig.biped("JumpRig", loc=(64, 0, 0)), 0.4))
t("motion.inplace", lambda: motion.gait(rig.biped("LoopRig", loc=(66, 0, 0)), 3.0, in_place=True))
def _uprep():
    r = unity.prepare(geo.sphere("uni", loc=(70, 0, 0)), collider="convex")
    assert sum(len(p.vertices) - 2 for p in r["collider"].data.polygons) <= 255
t("unity.prepare", _uprep)

def _sel_export():  # 선택 익스포트가 대상+자식만 담는지 (빈 파일 버그 회귀 방지)
    a = geo.cube("selA", loc=(80, 0, 0)); ch = geo.cube("selA_ch", loc=(80, 2, 0)); ch.parent = a
    for ext in (".glb", ".fbx"):
        p = os.path.join(bpy.app.tempdir or "/tmp", "bf_sel" + ext)
        render.export(p, [a])
        before = set(bpy.data.objects.keys())
        (bpy.ops.import_scene.gltf if ext == ".glb" else bpy.ops.import_scene.fbx)(filepath=p)
        new = [o for o in bpy.data.objects if o.name not in before]
        assert len(new) == 2, (ext, [o.name for o in new])
        bpy.data.batch_remove(new)
t("export.selection", _sel_export)
t("unity.humanoid", lambda: unity.humanoid_names(rig.biped("UniRig", loc=(72, 0, 0))))
t("unity.export", lambda: unity.export(os.path.join(bpy.app.tempdir or "/tmp", "bforge_selftest.fbx"),
                                        [o for o in bpy.data.objects if o.name.startswith("uni")]))
def _ebb(o):   # 평가된 월드 AABB
    dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); m = e.to_mesh()
    vs = [o.matrix_world @ v.co for v in m.vertices]; e.to_mesh_clear()
    return [Vector([min(v[i] for v in vs) for i in range(3)]), Vector([max(v[i] for v in vs) for i in range(3)])]

def _unity_roundtrip():  # 본 부착 메쉬(머리) 위치 · 로컬 축 모디파이어 결과가 FBX 왕복 후 그대로인지
    arm = rig.biped("UniBP", loc=(74, 0, 0)); unity.humanoid_names(arm)
    bpy.context.view_layer.update()
    hb = lambda a: a.matrix_world @ a.pose.bones["Head"].head
    head = geo.sphere("UniBP_Head", loc=hb(arm), radius=0.1)   # 본 이름과 같은 메쉬 이름 충돌도 함께 확인
    hbone = arm.data.bones["Head"]   # 본 부모 + 부모 역행렬 (월드 위치 유지) — 복제 시 역행렬이 초기화되던 버그
    head.parent, head.parent_type, head.parent_bone = arm, "BONE", "Head"
    head.matrix_parent_inverse = (arm.matrix_world @ hbone.matrix_local @
                                  Matrix.Translation((0, hbone.length, 0))).inverted()
    sway = geo.cube("UniBP_Sway", loc=hb(arm), size=0.1); sway.parent = arm
    sway.matrix_parent_inverse = arm.matrix_world.inverted()
    d = sway.modifiers.new("Off", "DISPLACE"); d.direction, d.strength, d.mid_level = "Z", 0.5, 0.0
    src = {o.name: [c - hb(arm) for c in _ebb(o)] for o in (head, sway)}
    path = unity.export(os.path.join(bpy.app.tempdir or "/tmp", "bf_rt.fbx"), [arm], rig_mode="baked")
    before = set(bpy.data.objects.keys())
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o.name not in before]
    ia = next(o for o in new if o.type == "ARMATURE")
    bpy.context.view_layer.update()
    for n, (mn, mx) in src.items():
        o = next(o for o in new if o.name.startswith(n))
        imn, imx = [c - hb(ia) for c in _ebb(o)]
        err = max((imn - mn).length, (imx - mx).length)
        assert err < 0.01, (n, round(err, 3))
    bpy.data.batch_remove(new)
t("unity.roundtrip", _unity_roundtrip)

def _variant():  # bake_variant: REST 포즈로 구워 웨이트·Armature·부모 유지
    a = get("UniBP"); a.pose.bones["LeftUpperLeg"].rotation_mode = "XYZ"
    a.pose.bones["LeftUpperLeg"].rotation_euler.x = 1.0
    leg = geo.cylinder("UniBP_Leg", loc=(74, 0, 0.6), radius=0.06, depth=0.6); leg.parent = a
    leg.matrix_parent_inverse = a.matrix_world.inverted()
    vg = leg.vertex_groups.new(name="LeftUpperLeg"); vg.add(range(len(leg.data.vertices)), 1.0, "REPLACE")
    leg.modifiers.new("Armature", "ARMATURE").object = a
    leg.modifiers.new("Hole", "DECIMATE").ratio = 0.5
    v = unity.bake_variant(leg, 5)
    assert v.name == "UniBP_Leg_Torn" and v.parent == a and v.vertex_groups and v.modifiers[0].object == a
    assert a.data.pose_position == "POSE"
    bpy.data.batch_remove([leg, v])
t("unity.bake_variant", _variant)

# ---- 레퍼런스 사진 + 페르소나 파이프라인 (ref / persona / creature / bake_textures / 멀티클립 Generic / terrain)
import numpy as np
TMP = os.path.join(bpy.app.tempdir or "/tmp", "bf_selftest")
os.makedirs(TMP, exist_ok=True)

def _ref():
    img = np.ones((96, 96, 3), np.float32) * 0.85
    img[20:90, 25:70] = (0.2, 0.15, 0.12)
    img[40:50, 40:55] = (1.0, 0.65, 0.17)
    a = ref.save(os.path.join(TMP, "r.png"), img)
    same = ref.compare(a, a)
    assert same["score"] > 0.99 and same["all_pass"], same["metrics"]
    img2 = img.copy(); img2[20:90, 25:70] = (0.2, 0.5, 0.9)
    b = ref.save(os.path.join(TMP, "r2.png"), img2)
    c = ref.compare(a, b)
    assert not c["pass"]["palette_de"], c["metrics"]                 # 색 변경 검출
    img3 = img.copy(); img3[20:90, 25:70] = (0.3, 0.22, 0.18)          # 몸체가 사진보다 밝게 렌더된 경우
    g = ref.color_gains(a, ref.save(os.path.join(TMP, "r3.png"), img3), ["#33261f"])["#33261f"]["gain"]
    assert all(0.4 < k < 0.95 for k in g), g                         # 어둡게 하는 배율
t("ref.compare+color_gains", _ref)

P = {"name": "T", "kind": "boss", "body": "quadruped", "role": "brute", "element": "fire",
     "traits": ["ancient", "wrathful"], "scale": 2.0, "habitat": "volcano"}
def _persona():
    sp = persona.design(P)
    assert sp["shape"] == "square" and len(sp["palette"]) == 3 and sp["clips"]["attack"]["windup_s"]
    ra = ref.analyze(os.path.join(TMP, "r.png"))
    sr = persona.design(P, reference=ra)                             # 사진 우선 팔레트
    assert sr["palette"][2]["hex"] != sp["palette"][2]["hex"] or "레퍼런스" in " ".join(sr["rules"])
t("persona.design(+reference)", _persona)

def _story_llm():   # 키워드 표 밖 문장 → 미해석 보고, story_effects(LLM 해석) 는 범위 안으로 잘려 적용·기록
    r = persona.story_report("공격 전 날개를 펼쳐 신호한다. 어린 시절 기사에게 눈을 잃었다.")
    assert len(r["matched"]) == 1 and len(r["unmatched"]) == 1, r
    d = persona.design({**P, "story": "어린 시절 기사에게 눈을 잃었다.",
                        "story_effects": {"windup": 3.0, "traits": ["scarred"], "why": "외눈 → 신중"}})
    assert any(x.startswith("미해석") for x in d["rules"]), d["rules"]
    assert d["story"]["effects"]["windup"] == 1.6 and "scarred" in d["story"]["effects"]["traits"]
    assert any("요청 3.0 범위 밖" in x for x in d["rules"])
    big = persona.design({**P, "story": "산만한 거대 괴수"})
    assert big["targets"]["height_m"][0] > persona.design(P)["targets"]["height_m"][0] * 1.2
t("persona.story_report+story_effects", _story_llm)

def _story_froude():
    slow = persona.design({**P, "story": "천 년을 잠든 느리고 육중한 거북, 균열이 빛나면 공격 신호"})
    base = persona.design(P)
    assert slow["clips"]["move"]["speed_mps"] < base["clips"]["move"]["speed_mps"]          # 느림 → Fr ×0.7
    assert slow["clips"]["attack"]["windup_s"][0] > base["clips"]["attack"]["windup_s"][0]  # 예고 → 예비동작 ↑
    assert slow["palette"][2]["emissive"] and len(slow["story"]["cues"]) >= 3
    fast = persona.design({**P, "role": "agile", "story": "swift"})
    leg = fast["targets"]["height_m"][1] / 1.1 * 0.40
    fr = fast["clips"]["move"]["speed_mps"] ** 2 / (9.81 * leg)
    assert 0.9 < fr < 2.0, fr                                                                 # v = √(Fr·g·L)
t("persona.story+froude", _story_froude)

def _creature():
    arm = creature.quadruped("STBeast", shoulder_h=1.0, body_len=1.6, width=0.8, loc=(0, 40, 0))
    rb = arm.data.bones["root"]
    assert (rb.tail_local - rb.head_local).normalized().z > 0.99   # root 는 +Z (Unity Generic 루트모션 축)
    clips = creature.all_clips(arm, persona.design(P)["clips"])
    assert {"idle", "move", "attack", "roar", "hit", "death"} <= set(clips)
    assert clips["move"]["foot_slide_m"] <= 0.03, clips["move"]["foot_slide_m"]
    assert clips["move"]["leg_m"] > 0 and clips["move"]["period_s"] > 0.5                  # 거대 보스 = 느린 걸음 주기
    rep = persona.check(persona.design(P), clips=clips)
    assert any(r["check"].startswith("보행 Froude") and r["pass"] for r in rep["rows"]), persona.table(rep)
    assert all(r["pass"] for r in rep["rows"] if "클립" in r["check"]), persona.table(rep)
    body = geo.cube("STBeastBody", size=(0.8, 1.6, 0.6), loc=(0, 40, 0.9))
    rig.skin(body, arm, "distance")
    return arm, body
_cr = {}
t("creature.quadruped+clips", lambda: _cr.update(zip(("arm", "body"), _creature())))

def _texture_metrics():   # 질감·무늬·색 배치: 같은 실루엣이라도 무늬 유무를 잡아냄
    spec = persona.design({**P, "story": ""})
    spec["palette"][1]["hex"] = "#c8a060"                                                  # 무늬 색 대비 확보
    pa = os.path.join(TMP, "tex_plain.png")
    pb = os.path.join(TMP, "tex_pattern.png")
    for sh, pth in (({"pattern_amt": 0.0}, pa), ({"pattern_amt": 1.0, "pattern_scale": 2.0}, pb)):
        arm, body = creature.build_from_spec(spec, "STtex", sh, loc=(0, 80, 0), skin=False)
        ref.snapshot([body], pth, view="front", res=160, samples=4)
        creature._purge([body, arm])
    c = ref.compare(pa, pb)
    assert c["metrics"]["iou"] > 0.95, c["metrics"]                                       # 형태는 같음
    assert c["metrics"]["detail_err"] > 0.25 and c["metrics"]["layout_de"] > 8, c["metrics"]          # 무늬 차이에 반응
    assert ref.compare(pa, pa)["all_pass"]
t("ref.texture+layout metrics", _texture_metrics)

def _auto_fit():   # 숨긴 정답 형태로 그린 레퍼런스 → 기본 형태에서 출발해 사진 점수 상승 + 정답 쪽으로 이동
    spec = persona.design({**P, "story": ""})
    arm, body = creature.build_from_spec(spec, "STtruth", {"girth": 1.3, "length": 0.8}, loc=(0, 90, 0), skin=False)
    rf = os.path.join(TMP, "fit_ref.png")
    ref.snapshot([body], rf, view="front", res=128, samples=4)
    rs = os.path.join(TMP, "fit_ref_side.png")
    ref.snapshot([body], rs, view="side", res=128, samples=4)
    creature._purge([body, arm])
    fit = creature.auto_fit(spec, rf, rs, "STfit", work_dir=os.path.join(TMP, "fit"), keys=("girth", "length"),
                            res=96, final_res=128, loc=(0, 90, 0))
    assert fit["score"] > fit["start"]["score"] + 0.01, (fit["start"]["score"], fit["score"])
    assert fit["shape"]["girth"] > 1.1 and fit["shape"]["length"] < 0.95, fit["shape"]
    assert fit["body"].find_armature() == fit["arm"]                                       # 최종은 스킨됨
t("creature.auto_fit (synthetic truth)", _auto_fit)

def _bodies():   # 새 체형: 날개 용(fly)·거미(8다리 교대)·뱀(측면 파동) + 날개 이족·날개 곤충·날개 뱀 — 리그 힌트 → 클립 → 검사
    for body, role in (("gargoyle", "brute"), ("wasp", "agile"), ("wyrm", "guardian")):
        spec = persona.design({**P, "body": body, "role": role, "story": ""})
        assert spec["rig"]["wings"] and "fly" in spec["clips"], spec["rig"]
        arm, _ = creature.build_from_spec(spec, f"ST{body}", loc=(60, 40, 0))
        clips = creature.all_clips(arm, spec["clips"])
        lim = 0.006 * spec["rig"]["length"] if body == "wyrm" else 0.03                  # 뱀 = 경로 오차 (길이 대비)
        assert clips["move"]["foot_slide_m"] <= lim, (body, clips["move"])
        assert "fly" in clips, body
        rep = persona.check(spec, clips=clips)
        assert rep["all_pass"], (body, persona.table(rep))
        arm.animation_data.action = bpy.data.actions[clips["fly"]["action"]]
        bpy.context.scene.frame_set(1)
        assert arm.pose.bones["pelvis"].head.z > arm.data.bones["pelvis"].head_local.z + 0.2, body   # 호버링 = 몸이 뜸
    for i, (body, role) in enumerate((("dragon", "brute"), ("spider", "agile"), ("serpent", "guardian"))):
        spec = persona.design({**P, "body": body, "role": role, "story": ""})
        h = spec["rig"]
        loc = (30 + 8 * i, 40, 0)
        if body == "dragon":
            assert h["wings"] and "fly" in spec["clips"], h
            arm = creature.quadruped(f"ST{body}", shoulder_h=h["shoulder_h"], body_len=1.8 * h["shoulder_h"], loc=loc,
                                     wingspan=h["wingspan"])
        elif body == "spider":
            assert h["legs"] == 8, h
            arm = creature.arachnid(f"ST{body}", body_h=h["body_h"], leg_span=h["leg_span"], loc=loc)
        else:
            arm = creature.serpent(f"ST{body}", length=h["length"], radius=h["radius"], segments=12, loc=loc)
        creature.blockout(arm)
        clips = creature.all_clips(arm, spec["clips"])
        assert clips["move"]["foot_slide_m"] <= 0.03, (body, clips["move"])       # 거미=발 미끄럼, 뱀=경로 오차
        if body == "dragon":
            assert "fly" in clips and 0.3 < clips["fly"]["flap_hz"] < 3, clips.get("fly")
        rep = persona.check(spec, clips=clips)
        assert rep["all_pass"], (body, persona.table(rep))
    # 사족 공격 예비동작은 머리를 '들어야' 함 (앞 향한 본은 −X 가 위 — 부호 회귀 방지)
    arm = _cr["arm"]
    arm.animation_data.action = bpy.data.actions[arm["bforge_clips"]["attack"]["action"]]
    bpy.context.scene.frame_set(1); z0 = (arm.matrix_world @ arm.pose.bones["head"].head).z
    f = round(arm["bforge_clips"]["attack"]["windup_s"] * bpy.context.scene.render.fps)
    bpy.context.scene.frame_set(f); z1 = (arm.matrix_world @ arm.pose.bones["head"].head).z
    assert z1 > z0 + 0.05, (z0, z1)
t("creature.dragon/spider/serpent", _bodies)

def _ground():   # 모든 체형·모든 클립에서 본 관절이 바닥 아래로 내려가지 않음 (Unity Play 실측 회귀: 뱀 비행 꼬리 −2.9 m 등)
    n = 0
    for a in [o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("bforge_clips")]:
        for name, c in creature.clip_info(a).items():
            assert c["lowest_bone_z"] >= -creature.GROUND_TOL - 1e-3, (a.name, name, c["lowest_bone_z"])
            a.animation_data.action = bpy.data.actions[c["action"]]                       # 굽힌 키를 재생해도 지면 위
            for f in range(c["frames"][0], c["frames"][1] + 1, 4):
                bpy.context.scene.frame_set(f)
                low = creature._lowest_bone_z(a)
                assert low >= -creature.GROUND_TOL - 0.01, (a.name, name, f, low, min(a.pose.bones, key=lambda b: min(b.head.z, b.tail.z)).name, c)
            n += 1
    assert n >= 40, n
    wyrm = bpy.data.objects["STwyrm"]                                                     # 날개 뱀 비행 꼬리는 S 자 → 끝이 거의 수평
    c = creature.clip_info(wyrm)["fly"]
    wyrm.animation_data.action = bpy.data.actions[c["action"]]
    bpy.context.scene.frame_set(1)
    last = wyrm.pose.bones[f"tail{wyrm['bforge_creature']['segments'] - 1}"]
    v = (last.tail - last.head).normalized()
    assert abs(v.z) < 0.5, v
t("creature.ground clearance (all clips)", _ground)

def _side_snapshot():   # 측면 스냅샷은 위가 위 (카메라 롤): 길쭉한 몸은 가로로 길게 나와야 함
    o = geo.cube("STLong", size=(0.4, 2.0, 0.6), loc=(0, -40, 0.3))
    a = ref.analyze(ref.snapshot([o], os.path.join(TMP, "side.png"), view="side", res=128, samples=4))
    f = ref.analyze(ref.snapshot([o], os.path.join(TMP, "front.png"), view="front", res=128, samples=4))
    bpy.data.objects.remove(o)
    assert a["aspect"] > 2.5 and f["aspect"] < 1.0, (a["aspect"], f["aspect"])
t("ref.snapshot side orientation", _side_snapshot)

def _bake_tex():
    body = _cr["body"]
    m = mat.principled("STHot", "#402a20", roughness=0.6)
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 0.5, 0.1, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 5.0
    mat.assign(body, m)
    tex = unity.bake_textures([body], TMP, size=64, margin=2)[body.name]
    for k in ("tex_albedo", "tex_normal", "tex_metal_smooth", "tex_emission"):
        assert os.path.exists(os.path.join(TMP, tex[k])), k
    assert body.material_slots[0].material.get("bforge_tex")
t("unity.bake_textures", _bake_tex)

def _generic_export():
    arm = _cr["arm"]
    path = unity.export(os.path.join(TMP, "STBeast.fbx"), [arm], rig_mode="baked")
    assert path.endswith("STBeast_Generic.fbx"), path
    before = set(bpy.data.actions.keys())
    objs0 = set(bpy.data.objects.keys())
    bpy.ops.import_scene.fbx(filepath=path)
    takes = [a for a in bpy.data.actions.keys() if a not in before]
    assert len(takes) >= 6, takes                                     # 클립별 FBX 테이크
    bpy.data.batch_remove([o for o in bpy.data.objects if o.name not in objs0])
    man = unity_kit.write_manifest(path, arm)
    import json
    d = json.load(open(man, encoding="utf-8"))
    assert d["rig"] == "generic" and len(d["clips"]) >= 6 and d["root_bone"] == "root"
t("unity.export generic multi-clip", _generic_export)

def _terrain():
    tr = terrain.generate("STTerrain", size=40, res=65, relief=8, style="volcanic", seed=1, arena_radius=6)
    terrain.scatter(tr, "rock", per_100m2=1.0, seed=2)
    st = terrain.stats(tr)
    assert abs(st["relief_m"] - 8) < 3.5 and st["arena_flat_radius_m"] >= 6 - 40 / 64 and st["props"] > 0, st
    f = terrain.export_unity(tr, TMP)
    import json
    m = json.load(open(f["manifest"], encoding="utf-8"))
    assert os.path.getsize(os.path.join(TMP, m["heightmap"])) == 65 * 65 * 2
    raw = np.fromfile(os.path.join(TMP, m["splatmap"]), np.uint8).reshape(65, 65, 4) / 255
    assert np.allclose(raw.mean((0, 1)), m["splat_share"], atol=0.01)   # 가중치 무손실 전달
    assert abs(raw.sum(-1).mean() - 1) < 0.02
t("terrain.generate+export_unity", _terrain)
t("bake.all", lambda: phys.bake(1, 12))
t("report.final", lambda: report.collect())

print(f"SELFTEST PASSED {len(ok)} checks")
RESULT = {"passed": len(ok)}
