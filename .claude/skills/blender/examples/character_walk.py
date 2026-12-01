"""프롬프트: "로우폴리 로봇 캐릭터가 걸어가고(루프), 카메라가 캐릭터 주위를 반 바퀴 돈다"."""
set_frames(1, 96, fps=24)

arm = rig.biped("Rig", height=1.8)

# 본 길이에 맞춘 파츠 메쉬 → 하나로 합쳐 스키닝
body_mat = mat.metal("RobotBody", kind="#d8dde3", roughness=0.35)
accent = mat.emission("RobotEye", (0.1, 0.8, 1.0), 15)
parts = [
    geo.cube("Torso", (0.34, 0.22, 0.5), loc=(0, 0, 1.25)),
    geo.cube("Pelvis", (0.3, 0.2, 0.15), loc=(0, 0, 0.98)),
    geo.sphere("Head", 0.13, loc=(0, 0, 1.68), segments=16, rings=8),
]
for s, x in (("L", 1), ("R", -1)):
    parts += [
        geo.cylinder(f"UpperArm{s}", 0.05, 0.28, 12, loc=(0.24 * x, 0.01, 1.28)),
        geo.cylinder(f"Forearm{s}", 0.045, 0.26, 12, loc=(0.25 * x, 0.0, 1.0)),
        geo.cylinder(f"Thigh{s}", 0.07, 0.45, 12, loc=(0.1 * x, -0.01, 0.725)),
        geo.cylinder(f"Shin{s}", 0.06, 0.42, 12, loc=(0.1 * x, 0.0, 0.29)),
        geo.cube(f"Foot{s}", (0.12, 0.22, 0.07), loc=(0.1 * x, -0.05, 0.035)),
    ]
for p in parts:
    mat.assign(p, body_mat)
visor = geo.cube("Visor", (0.18, 0.04, 0.05), loc=(0, -0.115, 1.7))
mat.assign(visor, accent)
parts.append(visor)

robot = geo.join(parts, "Robot")
rig.skin(robot, arm, method="distance")   # 하드서피스는 거리 기반이 깔끔 (유기체는 auto)
rig.walk_cycle(arm, period=32, stride_deg=26, knee_deg=40, arm_swing=22)

floor = geo.plane("Floor", 20)
mat.assign(floor, mat.principled("Grid", "#30343a", 0.5))
light.mood("studio", target=(0, 0, 1))
cam = render.camera(loc=(0, -4.5, 1.6), target=(0, 0, 1.0), lens=40)
anim.orbit(cam, center=(0, 0, 0), radius=4.5, height=1.6, turns=0.5, target=geo.empty("Look", loc=(0, 0, 1.0)))
render.setup("CYCLES", samples=48, res=(1280, 720))
