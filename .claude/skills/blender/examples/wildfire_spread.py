"""프롬프트: "서풍 6 m/s 가 부는 건조한 언덕 초지에 불이 붙어, 바람을 타고 오르막으로 빠르게 번지고
지나간 자리는 검게 타고 잉걸불이 남는다. 연기는 바람 방향으로 눕는다"."""
import math
set_frames(1, 120, fps=24)
wind.setup(speed=6.0, from_deg=270, gust=0.3, turbulence=0.2)      # 서풍 → +X 로 붐

# 언덕 지형: 동쪽(+X)으로 오르막
hill = geo.plane("Hill", (14, 10), subdiv=70)
geo.deform_verts(hill, lambda v: Vector((v.x, v.y, 1.2 * (1 / (1 + math.exp(-(v.x - 2) * 0.6))) +
                                          0.15 * math.sin(v.y * 0.9) * math.cos(v.x * 0.7))))
mat.assign(hill, mat.ground("DryGrass", "#8a7a45", "#a89a5a", scale=2.0))
info = fire.spread(hill, ignition=[(-5.5, 0.5, 0)], fuel="grass", moisture=0.05,
                   time_scale=25, start_frame=5, flame_scale=1.0, voxel=0.08)

light.sky(sun_elevation=18, sun_rotation=200, strength=0.25)
light.world_fog(0.004, (0.75, 0.7, 0.65))
render.camera(loc=(-1, -14, 6), target=(0.5, 0, 0.6), lens=30)
render.setup("CYCLES", samples=64, res=(1600, 900))
RESULT = info
