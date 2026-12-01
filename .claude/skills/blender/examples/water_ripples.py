"""프롬프트: "잔잔한 수영장에 가랑비가 떨어져 작은 파문이 생기고, 돌 두 개가 떨어져 동심원이 퍼지며 간섭하고,
장난감 보트가 지나가며 V자 항적(켈빈 파)을 남긴다. 실제 물리처럼"."""
set_frames(1, 72, fps=24)
movers = collection("Movers")
boat = geo.sphere("Boat", 0.07, coll=movers, loc=(-0.9, -0.2, 0.0))
boat.scale = (2.0, 0.8, 0.6)
mat.assign(boat, mat.plastic("BoatMat", "#d04020"))
anim.key(boat, "location", {1: (-0.9, -0.25, 0.0), 72: (0.9, -0.25, 0.0)}, "LINEAR")

# λ=5cm 모세관-중력파 (c≈0.3 m/s), 1.5cm 격자, 가랑비 4 mm/h, 돌 2개
pond = water.ripple_surface("Pool", size=(2.4, 2.4), resolution=0.015, wavelength=0.05, depth=0.3,
                            objects=movers, rain_mm_h=4,
                            events=[(6, (0.35, 0.45), 1.5), (20, (-0.4, 0.5), 1.0)])
# 켈빈 항적: 보트 속도(키프레임에서 자동 산출)로 λ₀=2πU²/g, 쐐기 19.47°
water.kelvin_wake(pond, boat, amplitude=0.015, foam_width=0.02)
tiles = geo.plane("PoolFloor", 3, loc=(0, 0, -0.3)); mat.assign(tiles, mat.concrete("Tiles", "#7aa7a8"))
sun = light.sky(35, strength=0.4)
water.enable_caustics(pond, receivers=[tiles], lights=[get("Sun")])
render.camera(loc=(0.4, -2.0, 1.7), target=(0.1, 0.0, 0), lens=30)
render.setup("CYCLES", 96, (1600, 900))
RESULT = {**dict(pond["bforge_ripple"]), **dict(pond["bforge_kelvin"])}
