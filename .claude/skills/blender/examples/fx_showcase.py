"""프롬프트: "폭풍우 치는 밤바다 위 홀로그램 구체, 번개, 비, 디졸브로 사라지는 석상, 바위 해안 산포"."""
set_frames(1, 60, fps=24)

sea = fx.ocean(size=40, resolution=8, wave_scale=1.2, choppiness=1.2)
sea.location.z = -0.4

# 홀로그램 구체 (프레넬 발광 + 스캔라인) + 둥실 떠다니기
orb = geo.sphere("HoloOrb", 0.6, loc=(0, 2, 2.2))
mat.assign(orb, fx.hologram(color=(0.1, 0.9, 1.0), strength=6))
anim.noise(orb, "location", strength=0.15, scale=30)
anim.turntable(orb)

# 디졸브되는 석상 (토러스 매듭 대용)
statue = geo.torus("Statue", 0.6, 0.2, loc=(-2.2, 1, 1.2), rot=(70, 0, 20))
mat.assign(statue, mat.marble())
fx.dissolve(statue, start=10, end=50, edge_color=(1.0, 0.4, 0.05))

# 바위 해안: GN 산포
shore = geo.plane("Shore", (6, 3), subdiv=20, loc=(2.5, 3, -0.2))
geo.displace_noise(shore, strength=0.4, scale=0.6)
rock = geo.sphere("Rock", 0.2, ico=2)
geo.displace_noise(rock, 0.08, 0.3)
mat.assign(rock, mat.concrete("RockMat", "#5b5852"))
mat.assign(shore, mat.ground("Sand", "#7a6a55", "#5a5045"))
geo.scatter(shore, rock, density=4, scale=(0.4, 1.6), seed=3)

# 번개 + 비 + 폭풍 조명
fx.lightning((3, 12, 9), (2, 9, 0), flash_frames=(18, 41))
sky_emitter = geo.plane("RainArea", 16, loc=(0, 4, 8))
sky_emitter.hide_render = True
fx.rain(sky_emitter, count=3000, speed=14)
light.world_color((0.01, 0.012, 0.02), 1.0)
flash = light.sun("LightningFlash", elevation=50, azimuth=200, strength=0.0, color=9000)
anim.key(flash, "data.energy", {17: 0, 18: 6, 20: 0, 21: 3, 23: 0, 40: 0, 41: 8, 43: 0}, interp="CONSTANT")
moon = light.sun("Moon", elevation=25, azimuth=160, strength=0.3, color=8000)

cam = render.camera(loc=(0, -7, 2.4), target=(0, 2, 1.4), lens=32)
anim.camera_shake(cam, 0.02, 8)
render.setup("CYCLES", samples=64, res=(1280, 720), motion_blur=True)
fx.bloom(threshold=1.0, strength=0.5)
fx.vignette(0.35)
