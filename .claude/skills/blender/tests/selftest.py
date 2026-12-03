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
t("bake.all", lambda: phys.bake(1, 12))
t("report.final", lambda: report.collect())

print(f"SELFTEST PASSED {len(ok)} checks")
RESULT = {"passed": len(ok)}
