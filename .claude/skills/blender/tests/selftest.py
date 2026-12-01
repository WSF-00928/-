"""전 API 스모크 테스트 (렌더 없음). forge.py run tests/selftest.py --no-preview"""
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

print(f"SELFTEST PASSED {len(ok)} checks")
RESULT = {"passed": len(ok)}
