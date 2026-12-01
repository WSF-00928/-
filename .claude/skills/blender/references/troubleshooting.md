# 트러블슈팅 / 버전 호환

실측 기준: Blender 5.3 (pip bpy) 헤드리스, Linux, GPU 없음. 4.2 LTS–5.x 호환은 `bforge/compat.py` 가 흡수.

| 증상 | 원인 | 해결 |
|---|---|---|
| 프로세스가 `libEGL.so.1` 메시지 후 종료 | GPU 없는 환경에서 EEVEE 렌더 또는 GPU 컴포지터 | 프리뷰 엔진 cycles(기본). `render.setup` 이 GPU 없으면 `compositor_device=CPU` 자동 설정 |
| 카메라/라이트가 엉뚱한 방향 | 새 오브젝트 `matrix_world` 미갱신 | `core.look_at` 이 `view_layer.update()` 선행 (수정됨) |
| `action.fcurves` 없음 | 4.4+ layered action (5.0 에서 레거시 제거) | `compat.fcurves_of(id)` 사용 |
| `scene.node_tree` 없음 | 5.0 컴포지터 = `scene.compositing_node_group` | `compat.compositor_tree()` |
| Glare `glare_type` 없음 | 5.x 옵션이 메뉴 소켓으로 이동 | `compat.set_node_option(node, "Type", "Bloom")` |
| Principled 소켓 KeyError | 4.0 이름 변경 (Subsurface→Subsurface Weight 등) | `compat.set_input` 별칭 처리 |
| `obj.field` 가 None | 데이터 API Empty 엔 필드 없음 | `fx.force_field` 는 `effector_add` 사용 |
| Random Value 소켓 타입 오류 | 동명 소켓이 타입별로 여러 개 | `geo.GN.set(node, "Min", 0.5)` 타입 매칭 |
| Mantaflow `'LevelsetGrid' … setConst` | pip bpy 5.3 빌드 내부 바인딩 문제 (설정 무관) | `fx.fire_volume` 사용 또는 공식 Blender 설치본 + `BLENDER_BIN` |
| 툰 셰이더가 일반 디퓨즈로 보임 | Shader to RGB 는 EEVEE 전용 | GPU 있는 환경에서 `render.setup("EEVEE")` |
| 스타킹이 피부 뚫음 | subsurf 를 fit 이후 추가 / offset 너무 작음 | subsurf 먼저, offset .0012–.003 |
| 물리가 프리뷰에 반영 안 됨 | 캐시 미계산 | `--bake` 또는 `phys.bake()` |
| 드라이버가 동작 안 함 | 복잡한 Python 식은 자동실행 꺼짐 | 단순 산술식만 사용 (`frame*0.1`, `sin(frame/10)`) |
