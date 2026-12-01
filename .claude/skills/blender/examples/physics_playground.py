"""프롬프트: "젤리 큐브가 출렁이며 떨어지고, 상자 더미가 무너지고, 실크 천이 구 위로 떨어져 감싸기"."""
set_frames(1, 80)

floor = geo.plane("Floor", 10)
mat.assign(floor, mat.concrete())
phys.rigid_body(floor, "PASSIVE", shape="BOX")
phys.collision(floor)

# 강체 상자 더미
box_mat = mat.plastic("BoxMat", "#e0a030")
for i in range(3):
    for j in range(3 - i):
        b = geo.cube(f"Box{i}{j}", 0.4, loc=(-2 + j * 0.42 + i * 0.21, 0, 0.2 + i * 0.41))
        mat.assign(b, box_mat)
        phys.rigid_body(b, mass=1, bounce=0.2, shape="BOX")
ball = geo.sphere("Ball", 0.25, loc=(-3.5, 0, 0.6))
mat.assign(ball, mat.metal(kind="chrome"))
phys.rigid_body(ball, mass=8, shape="SPHERE")
phys.launch(ball, velocity=(6, 0, 0), frames=4)   # 초기 속도로 상자 더미를 침

# 탄성 젤리 (soft body, goal 로 형태 복원)
jelly = geo.cube("Jelly", 0.6, loc=(0.5, 0, 1.8))
geo.subsurf(jelly, 2); geo.apply_mod(jelly, "Subsurf")
mat.assign(jelly, mat.principled("JellyMat", "#30d060", 0.1, Transmission=0.9, Subsurface=0.3))
phys.soft_body(jelly, stiffness=0.6, damping=0.2)   # goal 없음 → 낙하 후 출렁임

# 실크 천 + 구
sph = geo.sphere("ClothBall", 0.45, loc=(2.5, 0, 0.45))
phys.collision(sph, thickness=0.01)
mat.assign(sph, mat.marble())
silk = geo.plane("Silk", 1.6, subdiv=30, loc=(2.5, 0, 1.6))
mat.assign(silk, mat.satin(color="#b01540"))
phys.cloth(silk, "silk")
geo.subsurf(silk, 1)

light.sky(sun_elevation=35)
render.camera(loc=(0, -8, 3.2), target=(0, 0, 0.6), lens=35)
render.setup("CYCLES", samples=32, res=(1280, 720))
