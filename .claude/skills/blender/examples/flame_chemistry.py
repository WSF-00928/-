"""프롬프트: "불꽃 반응 실험대 — 메탄 버너 청색 불꽃, 나트륨·구리·리튬·칼륨·붕소 염 첨가 불꽃,
에탄올 불, 양초. 실제 연소 화학처럼 색과 형태가 달라야 함"."""
set_frames(1, 48, fps=24)

bench = geo.cube("Bench", (4.2, 0.8, 0.05), loc=(0, 0, 0.9))
mat.assign(bench, mat.principled("Slate", "#2a2d31", 0.4))
setups = [("methane", None), ("methane", "sodium"), ("methane", "copper"), ("methane", "lithium"),
          ("methane", "potassium"), ("methane", "boron"), ("ethanol", None), ("candle", None)]
info = {}
for i, (fuel, add) in enumerate(setups):
    x = -1.75 + i * 0.5
    burner = geo.cylinder(f"Burner{i}", 0.018, 0.12, 16, loc=(x, 0, 0.985))
    mat.assign(burner, mat.metal(f"Brass{i}", "brass"))
    # 분젠 버너 ≈ 1.2 kW, 알코올 램프 ≈ 0.3 kW, 양초 ≈ 0.08 kW
    Q = {"methane": 1.2, "ethanol": 0.3, "candle": 0.08}[fuel]
    D = {"methane": 0.03, "ethanol": 0.03, "candle": 0.012}[fuel]
    r = fire.flame(f"Flame{i}", loc=(x, 0, 1.045), diameter=D, fuel=fuel, Q_kw=Q, additive=add,
                   wind=None, strength=1.0, smoke=0.0)
    info[f"{fuel}+{add}"] = {k: r[k] for k in ("height", "Q_kw", "puff_hz")}

light.world_color((0.004, 0.004, 0.006))
render.camera(loc=(0, -3.0, 1.25), target=(0, 0, 1.1), lens=26)
render.setup("CYCLES", samples=64, res=(1600, 600))
fx.bloom(threshold=0.9, strength=0.4)
RESULT = info
