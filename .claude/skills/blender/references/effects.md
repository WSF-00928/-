# 이펙트

## 불/연기
| 방식 | 함수 | 특징 |
|---|---|---|
| 셰이더 볼륨 | `fx.fire_volume(loc, radius, height, speed, strength, turbulence, smoke)` | 베이크 불필요, 즉시 렌더, 루프 가능. 촛불~화염기둥 |
| Mantaflow | `fx.fire_smoke(emitter, kind, resolution, cache_type)` | 실제 유체(바람/장애물 반응). `cache_type="ALL"` + `fx.bake_fluid(dom)` 후 렌더 |

- 불 주변 실제 조명: `light.point(color=1900, size=.3)` + `anim.flicker`.
- Mantaflow 사용 가능 여부: `fx.mantaflow_available()` (pip bpy 5.3 은 내부 오류 — troubleshooting 참고).
- 연기 기둥/폭발 구름: `fire_smoke(kind="SMOKE", noise_upres=2)`, 바람은 `fx.force_field("WIND")`.

## 파티클
`fx.particles(emitter, count, frames, lifetime, velocity, velocity_vec, gravity, instance, size, brownian, drag, align_velocity)`
프리셋: `sparks`(발광 구 + motion blur), `rain`(속도 정렬 물방울), `snow`(브라운 운동), `dust`(볼륨 방출 부유 먼지).
- emitter 는 `hide_render` 또는 `show_instancer_for_render=False` (기본).
- 힘: `fx.force_field("WIND"|"TURBULENCE"|"VORTEX", strength)` — 파티클·천·연기 공통.

## 기타
- `fx.explode(obj, pieces, start)` 메쉬 파편화
- `fx.ocean(size, resolution, wave_scale, choppiness)` 시간 키 자동
- `fx.lightning(start, end, branches, flash_frames)` + sun 에너지 CONSTANT 키로 플래시
- `fx.dissolve(obj, start, end, edge_color)` 기존 재질 래핑, 커스텀 속성 `["dissolve"]` 0→1.05
- `fx.hologram(color, scan_lines)` 프레넬+스캔라인 반투명

## 컴포지터 (5.x node group / 4.x scene.node_tree 자동)
- `fx.bloom(threshold, size, strength, kind="Bloom"|"Fog Glow"|"Streaks"|...)` — EEVEE Next 이후 블룸은 컴포지터로
- `fx.vignette(strength)` — 호출 순서대로 체인 누적
- 모션블러는 `render.setup(motion_blur=True)`
