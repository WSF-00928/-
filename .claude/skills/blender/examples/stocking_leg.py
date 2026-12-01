"""프롬프트: "검은 15데니어 시어 스타킹(밴드형 니하이)을 신은 다리, 스튜디오 조명,
3초 동안 다리가 천천히 좌우로 회전"."""
from math import sin, pi

set_frames(1, 72, fps=24)

# 1) 다리: 발목→무릎→허벅지 반지름 프로파일을 경로 튜브로 (종아리 볼륨·무릎 굴곡)
def leg_profile(t0=0.0, t1=1.0, n=48, scale=1.0):
    pts, radii = [], []
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / n            # 0 = 발목, 1 = 허벅지
        y = 0.015 * sin(t * pi * 2)
        calf = 0.018 * max(0.0, sin((t - 0.08) / 0.45 * pi)) if t < 0.53 else 0.0
        knee = -0.006 * max(0.0, 1 - abs(t - 0.52) / 0.06)
        pts.append((0, y, 0.02 + t * 0.85))
        radii.append((0.034 + 0.05 * t ** 1.3 + calf + knee) * scale)
    return pts, radii

pts, radii = leg_profile()
leg = geo.tube_along("Leg", pts, radii, segments=48)
geo.subsurf(leg, 1)
mat.assign(leg, mat.skin(tone="#e8b9a0"))

# 2) 스타킹 본체(15D 시어) + 상단 밴드(70D 리브) — 탄성 원단처럼 피부에 밀착
body_pts, body_r = leg_profile(0.0, 0.84)
stock = geo.tube_along("Stocking", body_pts, [r * 1.04 for r in body_r], segments=48, cap=False)
geo.subsurf(stock, 1)
phys.fit_garment(stock, leg, offset=0.0012)
mat.assign(stock, mat.stocking(color="#0c0a09", denier=15, gloss=0.5, sheen=0.5))

band_pts, band_r = leg_profile(0.82, 0.92, n=8)
band = geo.tube_along("StockingBand", band_pts, [r * 1.04 for r in band_r], segments=48, cap=False)
geo.subsurf(band, 1)
phys.fit_garment(band, leg, offset=0.0025)
mat.assign(band, mat.stocking("StockingBandMat", color="#0c0a09", denier=70, pattern="rib",
                              pattern_scale=300))

# 3) 바닥 + 조명 + 카메라
floor = geo.plane("Floor", 6)
mat.assign(floor, mat.principled("FloorMat", "#bdb6ae", 0.6))
light.world_color((0.02, 0.02, 0.025))
light.three_point(target=(0, 0, 0.5), distance=2.2, key_power=180)
render.camera(loc=(0.0, -1.7, 0.55), target=(0, 0, 0.47), lens=50)

# 4) 애니메이션: 다리 세트 좌우 회전 (부모 Empty, SINE ease-in-out)
pivot = geo.empty("LegPivot")
for o in (leg, stock, band):
    parent(o, pivot)
anim.key(pivot, "rotation_euler", {1: (0, 0, -40), 72: (0, 0, 40)}, interp="SINE", easing="EASE_IN_OUT")

render.setup("CYCLES", samples=64, res=(1080, 1350))
RESULT = {"denier_body": 15, "denier_band": 70, "frames": 72}
