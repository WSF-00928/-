"""프롬프트: "15데니어 스타킹을 신은 다리가 무릎을 굽히면 무릎 부분이 늘어나 더 비치고,
2초쯤 무릎 옆이 찢어지며 구멍이 벌어지고 올이 정강이 아래로 쭉 나간다"."""
from math import sin, pi
set_frames(1, 96, fps=24)

def profile(t0=0.0, t1=1.0, n=60, scale=1.0):
    pts, radii = [], []
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / n
        calf = 0.018 * max(0.0, sin((t - 0.08) / 0.45 * pi)) if t < 0.53 else 0.0
        knee = -0.004 * max(0.0, 1 - abs(t - 0.52) / 0.06)
        pts.append((0, 0.012 * sin(t * pi * 2), 0.05 + t * 0.85))
        radii.append((0.034 + 0.05 * t ** 1.3 + calf + knee) * scale)
    return pts, radii

# 다리 + 2본 아마추어 (허벅지/정강이), 무릎 굽힘 애니메이션
pts, radii = profile()
leg = geo.tube_along("Leg", pts, radii, segments=56)
geo.subsurf(leg, 1)
mat.assign(leg, mat.skin(tone="#e8b9a0"))
arm = rig.armature("LegRig", [("shin", (0, 0, 0.05), (0, 0.0, 0.49), None),
                              ("thigh", (0, 0, 0.49), (0, 0, 0.92), "shin")])
rig.skin(leg, arm, "distance")
rig.pose(arm, 1, {"thigh": (0, 0, 0)})
rig.pose(arm, 40, {"thigh": (-75, 0, 0)})        # 무릎 75° 굽힘 → 무릎 앞면 원단 연신
rig.pose(arm, 96, {"thigh": (-75, 0, 0)})

# 스타킹: 착용 전 형상(rest) → 다리와 같은 아마추어 → 밀착 → 연신 측정 → 찢어짐
sp, sr = profile(0.0, 0.86)
st = geo.tube_along("Stocking", sp, [r * 1.03 for r in sr], segments=56, cap=False)
geo.subsurf(st, 1)
garment.rest_tube(st, ratio_bottom=0.66, ratio_top=0.56, length_ratio=0.88)
st.parent = arm
mod = st.modifiers.new("Armature", "ARMATURE"); mod.object = arm
st.modifiers.move(len(st.modifiers) - 1, 0)
rig._distance_weights(st, arm)
phys.fit_garment(st, leg, offset=0.0012)
garment.stretch_fx(st)
garment.tear(st, at=(0.045, -0.035, 0.47), frame=48, radius=0.014, recoil_tau=0.1,
             run_length=0.22, run_speed=0.9, down_bias=0.85)
mat.assign(st, mat.stocking(color="#0d0b0a", denier=15, gloss=0.45, dynamic=True))

floor = geo.plane("Floor", 6); mat.assign(floor, mat.principled("FloorMat", "#bdb6ae", 0.6))
light.world_color((0.02, 0.02, 0.025))
light.three_point(target=(0, 0, 0.45), distance=2.0, key_power=160)
render.camera(loc=(0.75, -1.35, 0.55), target=(0.02, -0.1, 0.42), lens=55)
render.setup("CYCLES", samples=96, res=(1080, 1350))
RESULT = {f: garment.stretch_stats(st, f) for f in (1, 40, 60, 90)}
