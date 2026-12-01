"""프롬프트: "북동풍 14 m/s(보퍼트 7) 강풍 — 깃발이 거세게 펄럭이고, 나무와 풀이 바람 방향으로 휘며 돌풍에 흔들리고,
비는 비스듬히 내리고, 바다는 바람 방향으로 백파가 인다"."""
set_frames(1, 96, fps=24)
W = wind.setup(speed=wind.beaufort(7), from_deg=45, gust=0.35, gust_period=3.0, turbulence=0.3)

sea = fx.ocean(size=60, resolution=10, frames=(1, 96))
sea.location = (0, 40, -0.3)
wind.apply_ocean(sea)

ground = geo.plane("Shore", (30, 16), subdiv=20)
mat.assign(ground, mat.ground("Grass", "#3d5a2a", "#55703a"))
# 나무: 줄기 + 수관 (높이 6m, 강성 4) / 풀: 산포 인스턴스 (강성 0.2)
for i, (x, y) in enumerate(((-6, 2), (-2, 4), (3, 3))):
    trunk = geo.tube_along(f"Tree{i}", [(x, y, 0), (x, y, 3), (x + 0.1, y, 6)], [0.22, 0.15, 0.06], 10)
    crown = geo.sphere(f"Crown{i}", 1.6, ico=3, loc=(x + 0.1, y, 5.8))
    geo.displace_noise(crown, 0.5, 0.8)
    mat.assign(trunk, mat.wood(f"Bark{i}", "#5a4030", "#2a1a10"))
    mat.assign(crown, mat.principled(f"Leaves{i}", "#3a6a25", 0.7, Subsurface=0.1))
    tree = geo.join([trunk, crown], f"Tree{i}")
    wind.sway(tree, stiffness=4.0, natural_hz=0.35, seed=i)
blade = geo.cone("Blade", 0.015, 0.0, 0.35, 4, loc=(0, 0, 0.175))
mat.assign(blade, mat.principled("BladeMat", "#4f7a30", 0.6))
wind.sway(blade, stiffness=0.15, natural_hz=2.0)
geo.scatter(ground, blade, density=30, scale=(0.6, 1.4), seed=2)

pole, flag = wind.flag("Flag", pole_loc=(6, -1, 0), pole_h=5)
rain_area = geo.plane("RainArea", 30, loc=(0, 4, 12)); rain_area.hide_render = True
rain = fx.rain(rain_area, count=8000, speed=9.0)
wind.apply_particles(rain, fall_speed=9.0)

light.world_color((0.18, 0.2, 0.23), 1.0)
light.sun("StormSun", elevation=40, azimuth=200, strength=1.2, color=7000, shadow_soft=8)
cam = render.camera(loc=(10, -16, 3), target=(0, 3, 2.5), lens=28)
anim.camera_shake(cam, 0.015, 6)
render.setup("CYCLES", samples=64, res=(1600, 900), motion_blur=True)
RESULT = dict(scene()["bforge_wind"])
