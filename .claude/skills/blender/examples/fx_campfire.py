"""프롬프트: "밤 숲속 모닥불. 실제 불꽃과 연기, 튀는 불티, 깜빡이는 불빛, 은은한 블룸"."""
import math
set_frames(1, 60, fps=24)

# 장작: 원기둥을 원형으로 기울여 배치
logs = []
for i in range(5):
    a = i / 5 * math.tau
    lg = geo.cylinder(f"Log{i}", radius=0.06, depth=0.7, segments=12,
                      loc=(0.18 * math.cos(a), 0.18 * math.sin(a), 0.12),
                      rot=(0, 65, math.degrees(a)))
    lg.rotation_euler = (0, math.radians(65), a)
    logs.append(lg)
wood = mat.wood("Bark", light="#5a3a22", dark="#21140b")
for lg in logs:
    mat.assign(lg, wood)

# 불꽃: 셰이더 볼륨 (베이크 불필요). 실제 유체 시뮬이 필요하면:
#   dom = fx.fire_smoke(src, kind="BOTH", resolution=96, cache_type="ALL"); fx.bake_fluid(dom)
fire = fx.fire_volume("Fire", loc=(0, 0, 0.08), radius=0.32, height=1.1, strength=30)
src = geo.cylinder("SparkSource", radius=0.15, depth=0.05, loc=(0, 0, 0.25))
fx.sparks(src, count=150, speed=2.5, gravity=0.15, lifetime=30)

# 바닥/조명
ground = geo.plane("Ground", 12)
mat.assign(ground, mat.ground())
light.mood("night")
fire_light = light.point("FireLight", loc=(0, 0, 0.5), power=250, color=1900, size=0.3)
anim.flicker(fire_light, amount=0.35, speed=3)

render.camera(loc=(2.4, -2.4, 1.3), target=(0, 0, 0.45), lens=40)
render.setup("CYCLES", samples=64, res=(1280, 720), motion_blur=True)
fx.bloom(threshold=1.0, strength=0.6)
