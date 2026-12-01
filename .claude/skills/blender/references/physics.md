# 물리

## 천 프리셋 (`phys.cloth(obj, preset, pin_group, pressure)`)
| preset | 용도 | 특징 |
|---|---|---|
| silk | 스카프·커튼 | 가벼움, 굽힘 낮음 |
| cotton | 셔츠·시트 | 기본 |
| denim | 청바지 | 무겁고 뻣뻣 |
| leather | 가죽 | 높은 굽힘 |
| rubber | 고무 시트·풍선(+pressure) | 높은 질량·굽힘 |
| spandex | 스판·레깅스 | shrink .08 로 몸에 조임 |
| nylon_stretch | 스타킹·전신 타이츠 | 압축 낮고 인장 높음, shrink .15 |

- 메쉬 밀도: 천은 `plane(subdiv=20~60)`, 핀은 `geo.vertex_group(obj, "pin", fn)` → `pin_group="pin"`.
- 몸/바닥에 `phys.collision(obj, thickness)` 필수. 스타킹류 `distance_min=.002` 자동.
- **정적 밀착이면 시뮬 대신 `phys.fit_garment(garment, body, offset)`** — 빠르고 결정적 (스타킹·스킨수트 권장).
  동적(걷기 중 흔들림/주름)이 필요하면 fit_garment 로 초기 형태 → cloth 로 이어서 시뮬.

## 탄성체 (`phys.soft_body(obj, stiffness, damping, mass, goal, goal_group)`)
- goal 0.6–0.9 = 형태 복원 출렁임 (젤리·살·안테나), None = 자유 변형
- `goal_group` 으로 부위별 고정도 (예: 몸통 고정, 배·뺨만 출렁)

## 강체
- `phys.rigid_body(obj, "ACTIVE"|"PASSIVE", mass, friction, bounce, shape)` — 바닥 PASSIVE
- 초기 속도: `phys.launch(obj, velocity=(x,y,z), frames=4)` (kinematic 구간 후 해제)
- 파괴: 조각 오브젝트 여러 개 + rigid, 또는 `fx.explode`

## 베이크
- 프리뷰/렌더 전 `forge.py run ... --bake` (프레임 순차 진행으로 캐시 계산).
- 스크립트 내: `phys.bake(start, end)`. 저장 후 디스크 베이크: `phys.bake_to_disk()`.
- 프리뷰 프레임은 베이크 범위 안에서 선택 (예: 1, 중간, 끝).
