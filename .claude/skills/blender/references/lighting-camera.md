# 조명 & 카메라

## 조명
- `light.three_point(target, distance, key_power, ratio, warm, cool)` — key:fill 비율 2(밝음)~8(드라마)
- 개별: `point/spot/area/sun(name, loc, power, target=, color=, size=)` — color 에 K 정수 허용
- 월드: `world_color`, `sky(sun_elevation, sun_rotation)`(물리 하늘 + 태양 램프 동기화), `hdri(path, strength, rotation)`, `world_fog(density)`
- 무드: `light.mood("studio"|"golden_hour"|"overcast"|"night"|"horror"|"neon", target)`

색온도: 촛불 1900K · 텅스텐 2700–3200K · 일출/일몰 3500K · 주광 5500K · 흐린 하늘 6500–7500K · 달빛/그늘 8000–10000K
파워 감각(Cycles, AgX): 인물 area key 150–600W @2m · 실내 point 50–200W · sun strength 2–5(낮) 0.2–0.4(달)

## 카메라
- `render.camera(name, loc, target, lens, dof_target, fstop, ortho_scale, track)`
- `render.frame_objects(cam, objs, margin)` — 방향 유지하며 거리 자동
- 렌즈: 18–24 광각(공간감/왜곡) · 35 내러티브 · 50 표준 · 85–135 인물/압축 · ortho 아이소메트릭
- 구도: 3분할, 시선 방향 여백, 수평 유지, 낮은 앵글=위압·높은 앵글=왜소
- 모션: `anim.orbit`, `follow_path`, `camera_shake`, DOF 포커스 오브젝트 키 애니

## 렌더
`render.setup(engine, samples, res, pct, denoise, fps, view="AgX", look, exposure, transparent, motion_blur, device)`
`render.still(path, frame)` · `render.animation(prefix, video)` · `render.save(path)` · `render.export(path)`
