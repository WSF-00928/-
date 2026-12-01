# 프롬프트 → 스펙 변환

## 스펙 템플릿 (작업 시작 시 채워서 사용자에게 1~3줄로 요약 공유)

```
[목표] 한 문장
[형태]   - Name: 기법, 치수(m), 위치
[재질]   - Name: 프리셋/커스텀, 핵심 파라미터
[조명]   무드/라이트 목록 (W, K)
[카메라] 렌즈 mm, 위치→타깃, DOF, 모션
[애니]   frame a–b @fps, 채널별 키/보간/루프
[FX/물리] 종류, 구간, 베이크
[출력]   엔진/샘플/해상도, 스틸|시퀀스|MP4, 익스포트
[검증]   리포트로 확인할 값 + 프리뷰 프레임 번호
```

## 어휘 → 기법 매핑

| 프롬프트 표현 | 블렌더 구현 |
|---|---|
| 스타킹·타이츠·팬티스타킹·니하이 | `mat.stocking(denier=…)` + `phys.fit_garment` (밀착) |
| 시어/비침/얇은 | denier 5–20 / 세미 30–40 / 불투명·두꺼운 60–120 |
| 망사·피시넷 | `stocking(pattern="fishnet", pattern_scale=20~60)` |
| 광택 스타킹·유광 | `gloss=0.7~1`, `pattern="sheer_shine"` |
| 탄력·쫀쫀·스판·레깅스·수영복 | 정적: `fit_garment` / 동적: `cloth(preset="spandex"|"nylon_stretch")` |
| 출렁·말랑·젤리·푸딩 | `phys.soft_body(goal=0.6~0.9)` (형태 복원) / `goal=None` (흐물) |
| 풍선·쿠션·에어백 | `phys.cloth(preset="rubber", pressure=3~10)` |
| 라텍스·에나멜·PVC·비닐 | `mat.latex(gloss=…)` |
| 실크·새틴 / 벨벳 / 가죽 / 데님·면 | `satin` / `velvet` / `leather` / `fabric` + 필요 시 `cloth(preset)` |
| 피부·살결 | `mat.skin(tone, sss=0.2~0.35)` |
| 금·은·구리·크롬·헤어라인 | `mat.metal(kind, brushed=True)` |
| 녹슨·낡은·풍화 | `mat.rust(amount)`, `concrete`, 노이즈 범프 |
| 유리·물·얼음 | `glass(ior=1.45)`, `water()`, 얼음은 glass(roughness .15, ior 1.31) |
| 네온·발광·LED | `mat.emission(strength 10–50)` + `fx.bloom()` |
| 애니풍·셀셰이딩·툰 | `mat.toon` + `mat.outline` (EEVEE 전용) |
| 불·모닥불·횃불·촛불 | `fx.fire_volume` (즉시) / `fx.fire_smoke` (유체 시뮬) + `anim.flicker` 라이트 |
| 연기·안개·먼지·빛줄기 | `fire_smoke(kind="SMOKE")` / `light.world_fog` / `fx.dust` + spot |
| 불티·스파크·용접 | `fx.sparks` + `render.setup(motion_blur=True)` |
| 비·눈 | `fx.rain` / `fx.snow` (상공 평면을 emitter 로, hide_render) |
| 번개·전기 | `fx.lightning(flash_frames=…)` + 플래시 sun 에너지 키(CONSTANT) |
| 폭발·산산조각 | `fx.explode` / 강체 + `phys.launch` |
| 바다·파도 | `fx.ocean` |
| 사라짐·소멸·타들어감 | `fx.dissolve(start, end)` |
| 홀로그램·SF UI | `fx.hologram` |
| 숲·잔디·돌밭·군중 | `geo.scatter(target, 오브젝트|컬렉션, density)` |
| 걷기·뛰기 | `rig.biped` + `rig.walk_cycle(period 32 걷기 / 16 달리기)` |
| 통통 튀는 | `anim.bounce(squash=…)` |
| 둥실·흔들·떨림 | `anim.noise` / `anim.camera_shake` |
| 회전 전시·턴테이블 | `anim.turntable` / 카메라 `anim.orbit` |
| 경로 따라·비행 | `geo.curve` + `anim.follow_path` |
| 표정·모핑 | `geo.shape_key` + `anim.shape_key_anim` |
| 천천히 / 빠르게 | 동일 동작 2–4초 / 0.3–1초 (fps 24 기준 프레임 환산) |
| 부드럽게 / 탄성 있게 / 기계적으로 | SINE·EASE_IN_OUT / BACK·ELASTIC·EASE_OUT / LINEAR |
| 실제처럼 걷기/달리기, 발 미끄러짐 없이 | `motion.gait(arm, speed)` (속도로 보폭·케이던스 자동) + `verify_feet` |
| 점프·착지 | `motion.jump(arm, height)` (실제 탄도·체공시간) |
| 숨쉬기·대기 동작 | `motion.idle` |
| 무릎 굽히면 늘어나 비침 / 스타킹 찢어짐·올 나감 | `garment.stretch_fx` / `garment.tear(at, frame, run_length)` + `stocking(dynamic=True)` |
| 물결·파문·빗방울·지나간 자국(항적) | `water.ripple_surface(objects=, rain_mm_h=, events=)` |
| 배·보트 V자 항적, 물살 가르기 | `water.kelvin_wake(surface, boat)` (속도 자동, 쐐기 19.47°) |
| 흐르는 강·개울·바위 거품 | `water.flow_material` + `water.flow_obstacles` |
| 깊은 물 색·물속 빛무늬 | `water.deep_material` + `water.enable_caustics` |
| 바람 N m/s, ○풍, 돌풍, 강풍/태풍 | `wind.setup(speed or beaufort(n), from_deg, gust)` → 천/파티클/연기 자동 반응 |
| 나무·풀 흔들림 / 깃발 | `wind.sway(obj, stiffness)` / `wind.flag()` |
| 비스듬한 비 | `fx.rain` + `wind.apply_particles` |
| 실제 불 / 연료별 불 / 불꽃색 반응 | `fire.flame(fuel=, additive=, diameter=)` |
| 불이 번짐·산불·바람 타고 확산 | `fire.spread(surface, ignition, fuel, moisture)` |
| Unity 로 내보내기 | `unity.prepare` → `unity.humanoid_names` → `unity.export("Assets/Bforge/x.fbx")` |
| 시네마틱 | 2.39:1 또는 16:9, 35–85mm, DOF f/1.8–2.8, AgX, 비네트 |
| 공포 / 따뜻한 / 밤 / 네온 | `light.mood("horror"|"golden_hour"|"night"|"neon")` |

## 수치 기본값 (명시 없을 때)
- 사람 키 1.7–1.8m, 문 2.1m, 테이블 0.75m, 의자 좌면 0.45m
- 24fps, 스틸은 1920×1080 (세로 콘텐츠 1080×1350)
- Cycles 128샘플+디노이즈 / 프리뷰 16샘플 50%
- 회전 애니 1회전 = 4–8초, 걷기 사이클 1초(24f)~1.33초(32f)

## 검증 체크 예 (stocking_leg)
- report: `Stocking.modifiers` 에 `SHRINKWRAP`·`CORRECTIVE_SMOOTH`, `materials[].bforge_denier == 15`
- report: `LegPivot.animation.frame_range == [1, 72]`
- preview: 정면부는 피부색이 비치고 가장자리는 짙음(시어 특성), 밴드부 불투명, 피부 관통 없음
