"""프롬프트: "두 캐릭터가 나란히 출발 — 한 명은 1.4 m/s 로 걷고 한 명은 3.5 m/s 로 달린다.
발이 미끄러지지 않고 실제 사람처럼 골반·팔·상체가 움직여야 하며, 카메라가 따라간다.
마지막에 Unity 용 FBX(Humanoid)로 내보낸다"."""
set_frames(1, 96, fps=24)

def mannequin(name, arm, x, color):
    parts = [geo.cube(f"{name}T", (0.32, 0.2, 0.46), loc=(x, 0, 1.24)), geo.cube(f"{name}P", (0.3, 0.19, 0.16), loc=(x, 0, 0.98)),
             geo.sphere(f"{name}H", 0.115, loc=(x, -0.01, 1.68), segments=16, rings=10)]
    for s, sx in (("L", 1), ("R", -1)):
        parts += [geo.tube_along(f"{name}Leg{s}", [(x + .1 * sx, 0, .95), (x + .1 * sx, -.02, .5), (x + .1 * sx, .02, .08)], [.075, .055, .042], 14),
                  geo.cube(f"{name}F{s}", (0.1, 0.24, 0.07), loc=(x + .1 * sx, -0.05, 0.035)),
                  geo.tube_along(f"{name}Arm{s}", [(x + .17 * sx, 0, 1.42), (x + .2 * sx, .01, 1.14), (x + .22 * sx, -.01, .8)], [.05, .042, .034], 12)]
    body = geo.join(parts, name)
    rig.skin(body, arm, "distance")   # 파츠 조립 마네킹: 파츠 인식 웨이트
    mat.assign(body, mat.plastic(f"{name}Mat", color))
    return body

walker = rig.biped("Walker", loc=(-0.7, 0, 0)); mannequin("WalkerBody", walker, -0.7, "#d8dce2")
runner = rig.biped("Runner", loc=(0.7, 0, 0)); mannequin("RunnerBody", runner, 0.7, "#e09a3a")
gw = motion.gait(walker, speed=1.4)
gr = motion.gait(runner, speed=3.5)

track = geo.plane("Track", (8, 80), loc=(0, -36, 0))
mat.assign(track, mat.principled("Asphalt", "#3c3f44", 0.8))
for i in range(0, 80, 2):                          # 거리 표식 (속도감·미끄러짐 확인용)
    m = geo.plane(f"Mark{i}", (8, 0.05), loc=(0, -i, 0.002)); mat.assign(m, mat.emission("MarkMat", (1, 1, 1), 0.6))
light.sky(sun_elevation=35)

# 카메라: 두 사람 평균 속도로 따라가는 돌리 (측면 3/4 뷰)
rig_cam = geo.empty("CamDolly", loc=(0, 0, 0))
anim.key(rig_cam, "location", {1: (0, 0, 0), 96: (0, -(1.4 + 3.5) / 2 * 4.0, 0)}, "LINEAR")
cam = render.camera(loc=(9.0, 1.0, 1.8), target=(0, -2.0, 0.9), lens=24)
parent(cam, rig_cam)
render.setup("CYCLES", samples=64, res=(1600, 900), motion_blur=True)

RESULT = {"walk": {k: gw[k] for k in ("stride", "cadence_spm", "duty", "froude", "foot_slide_max_m")},
          "run": {k: gr[k] for k in ("stride", "cadence_spm", "duty", "froude", "foot_slide_max_m")},
          "walk_ik": motion.verify_feet(walker), "run_ik": motion.verify_feet(runner)}

