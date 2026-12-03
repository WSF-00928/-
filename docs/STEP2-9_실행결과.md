# STEP 2–9 실행 결과 — 레퍼런스 사진 + 페르소나 → Blender → Unity

계획: [STEP1_레퍼런스_페르소나_파이프라인_기획.md](STEP1_레퍼런스_페르소나_파이프라인_기획.md)
통합 예제: `blender/magmaw_boss.py` · 입력: `docs/reference/` (`magmaw_persona.json`, `magmaw_front_TEST.png`)

> **레퍼런스 주의**: 사용자 사진이 없어 `blender/test_reference_magmaw.py` 로 그린 **테스트용 정면 컨셉**(`_TEST`)을 사용했다.
> 실제 사진/컨셉 아트를 `docs/reference/` 에 두고 `magmaw_persona.json` 의 `reference.front` 만 바꾸면 같은 절차로 재실행된다.

## 단계별 결과

| STEP | 산출물 | 완료 기준 | 결과 |
|---|---|---|---|
| 2 | `bforge/ref.py`, `forge.py ref analyze/compare` | 같은 이미지 1.0 / 색 변경 ΔE 검출 / 실루엣 변경 검출 | 1.0 / ΔE 45.8 FAIL 검출 / IoU 0.745·종횡비 0.71 FAIL 검출 ✅ |
| 3 | `bforge/persona.py` (`design`, `check`, `table`) | 필드별 규칙 + PASS/FAIL | 규칙 10개, 사진 우선 팔레트·실루엣 규칙 포함 ✅ |
| 4 | `bforge/creature.py` (사족 리그·보행·6 클립) | 발 미끄럼 ≤ 3 cm, 클립 ≥ 4 | 미끄럼 0.0 cm, 클립 6 (idle/move/attack/roar/hit/death) ✅ |
| 5 | `unity.export` 멀티클립 `_Generic`, BforgeKit Generic·Animator | Unity 클립 N개·상태 N개·검증 PASS | 클립 6/6, 상태 6, 실제 Animator 재생 2.115 m/s +Z, 액션 제자리 ✅ |
| 6 | `unity.bake_textures` | Unity 재질에 텍스처 연결 | albedo·normal·metal/smooth·emission 연결 PASS ✅ |
| 7 | `bforge/terrain.py`, `unity_kit.install_terrain`, `BforgeKit.BuildTerrain` | 해상도·높이·레이어·소품 일치 | 257², 17.86 m, 층 비율 30/46/11/12 % (차 0.1 %), 소품 29/29 ✅ |
| 8 | Magmaw 보스 + 칼데라 아레나 | ref·페르소나 통과, Unity USABLE, Play | 아래 표 ✅ |
| 9 | SKILL.md §5-2, api.md, troubleshooting, selftest | selftest 통과 | 136 checks PASSED ✅ |

## STEP 8 — 측정값

**레퍼런스 일치 (정면 + 측면)** — 좌표 하강 17회 (뷰 평균 점수) + 색 보정 1회

| 지표 | 정면 시작 | 정면 최종 | 측면 시작 | 측면 최종 | 기준 |
|---|---|---|---|---|---|
| 팔레트 ΔE | 13.17 | **10.13** | 11.97 | **9.01** | ≤ 12 |
| 실루엣 IoU | 0.919 | **0.937** | 0.847 | **0.861** | ≥ 0.75 |
| 폭 프로파일 오차 | 0.053 | **0.040** | 0.065 | **0.059** | ≤ 0.08 |
| 종횡비 오차 | 0.008 | 0.012 | 0.024 | 0.031 | ≤ 0.10 |

보정된 형태 파라미터: 머리 ×0.909, 몸 길이 ×1.15 (폭·등껍질 높이 ×1.0) → 체급 높이로 균일 스케일 0.862.

**페르소나 검사 (18/18 PASS)**: 체급 2.35 m (1.96–2.4) · 종횡비 1.10 · 상체 비중 0.97 (사진 기준 0.84–0.99) ·
primary #2f2622 / secondary #6a4a30 / 강조(약점 발광) #ffa62b 2.5 % · 명도 대비 63 L* ·
보행 Froude 0.082 (다리 0.90 m, 걸음 주기 0.80 s) · move 0.85 m/s · attack 예비동작 1.27 s (story '신호' 반영 0.97–1.57) /
회복 0.90 s · roar 1.87 s · hit 0.43 s · death 2.50 s · 지형 고저차 17.9 m (18 ±40 %) · 소품 0.20/100 m² · 아레나 평탄 반경 14.1 m (≥ 13.1).

**Unity (6000.6.9f1, 배치)**: `Magmaw_Generic.fbx` USABLE (0 FAIL) · `MagmawCaldera` 지형 USABLE ·
회귀: 기존 `StreetWalker_Humanoid` USABLE (실제 재생 1.20 m/s 추가 검사 통과).
Play: 아레나 씬에서 idle → attack → roar → hit 순환, 위치 고정 (`out/unity_magmaw/state_log.txt`, `state_*.png`).

## 진행 중 발견·수정한 실제 결함

| 증상 | 원인 | 수정 |
|---|---|---|
| Generic 보스가 걷기 대신 2.1 m 가라앉음 (커브 검사는 PASS) | `root` 본이 +Y → Unity 에서 −90° X, 루트모션이 회전 축으로 적용 | root +Z, 검증기에 실제 Animator 재생 변위 검사 |
| 공격·데모마다 0.27–0.3 m 전진 | 상태 전이 블렌드가 root 복귀 구간을 자름 / 데모가 Speed=1 한 프레임 | 액션 제자리(골반 내딛기) + "stays in place ≤ 5 cm" 검사, 데모 move 생략 |
| Unity 지형 1층 100 % | PNG 알파 가중치 손실 + 알파맵 설정 후 CreateAsset | RAW RGBA8 + TerrainData 먼저 저장, "층 비율 Blender 일치" 검사 |
| 발광 텍스처가 하얗게 포화 | 세기 8–10 을 그대로 8비트에 굽기 | 색 × 세기/10 → sRGB, 재질 세기 10 |
| Generic `averageSpeed` 0 / 아바타 없음 / `.001` 이름 | Unity Generic 특성, 후처리기 누락, 이름 충돌 | MotionT 커브, `CreateFromThisModel`, 메쉬 이름 분리 |

## 한계 개선 (2차)

| 한계 | 개선 | 측정 |
|---|---|---|
| Terrain 발광 불가 | BuildTerrain 이 발광 층 위 가산 발광 오버레이 메쉬 + 점광원 생성 (URP/Built-in) | 8,098 tris, 덮는 면적 24.7 % (층 비율 12.3 %, 가중치 0.15 이상 셀), Play 캡처에서 용암 발광 확인 |
| 거대 보스 종종걸음 | v = √(Fr·g·다리), 역할별 Froude + story 보정, 검사 "보행 Froude" | 2.08 → **0.85 m/s**, 걸음 주기 0.30 → **0.80 s**, Fr 0.082 (0.05–0.126) PASS, Unity 실제 재생 0.864 m/s |
| 정면 1장만 비교 | 측면 레퍼런스 + 몸 길이 파라미터, 뷰 평균 점수 | 측면 IoU 0.847 → **0.861**, 종횡비 오차 0.024, 몸 길이 ×1.15 탐색 (테스트 그림의 실제 ×1.10) |
| story 미해석 | `persona.parse_story` 키워드 → Froude·예비동작·trait·발광 (근거 규칙 기록) | Magmaw: '느리'·'천 년'·'빛나'·'신호' 4개 반영, 예비동작 0.80–1.30 → 0.97–1.57 s |

함께 고친 결함: 측면 스냅샷 카메라 롤 90° 오류(`ref.snapshot`), 재내보내기 시 Unity 클립 길이가 옛 범위로 남던 문제(`ConfigureClips`).
selftest 138 checks PASS · Unity 보스/지형/StreetWalker 모두 USABLE · 아레나 Play 22 s: idle→attack→roar→hit 순환, 위치 고정 (88 샘플).

## 한계 개선 (3차) — 체형 리그 확장

| 체형 | 리그·이동 | 측정 (예제 `blender/bestiary_demo.py`) | Unity |
|---|---|---|---|
| 날개 달린 용 (`dragon`) | 사족 + 날개 3마디 ×2, 지상 클립은 날개 접기, `fly` 호버링 루프 (날갯짓 2.2/√폭 Hz) | Cinderwing: 보행 1.08 m/s, Fr 0.120, 발 미끄럼 0.14 cm, fly 0.87 Hz, 페르소나 9/9 | USABLE, 상태 7 (Fly 트리거), Play 순환 idle→attack→roar→hit→fly 위치 고정 |
| 거미/곤충 (`spider`/`insect`) | 다리 8/6 (femur/tibia/tarsus, 무릎 위), 교대 군 보행 듀티 0.6 | Silkfang(agile): 4.16 m/s, Fr 1.44, 미끄럼 0 cm, 페르소나 8/8 | USABLE, 실제 재생 4.23 m/s, Play idle→attack→roar→hit 위치 고정 |
| 뱀 (`serpent`) | 다리 없음, 월드 고정 사인 경로를 관절마다 호 길이로 따르는 측면 파동 | Mireserpent: 0.70 m/s, λ 3.5 m, 경로 오차 0.94 cm, 페르소나 8/8 | USABLE, 실제 재생 0.70 m/s, Play idle→attack→roar→hit 위치 고정 |

- `persona.design`: body 별칭(dragon·spider·insect·serpent…)과 story '날개/비행' → `spec["rig"]` 리그 치수 힌트 (다리 길이 = Froude 길이로 일관).
- `creature.blockout(arm, palette)`: 리그에서 바로 스킨된 대역 메쉬 (튜브 몸통·다리·날개막·발광 눈).
- 함께 고친 결함: 사족 attack/roar/death 의 척추·목·머리 X 회전 부호 반대 (예비동작에서 머리가 숙여짐) → 반전 후 Magmaw 재생성 (USABLE 유지, 0.864 m/s).
- selftest 139 checks PASS (체형 3종 + 예비동작 머리 상승 회귀 검사).
- 이미지: `docs/previews/bestiary_blender.png`, `cinderwing_unity_fly.png`, `cinderwing_unity_attack.png`, `silkfang_unity_roar.png`, `mireserpent_unity_attack.png`
- Magmaw 재생성 후 맞춤 수치 동일 (정면 ΔE 10.13 / IoU 0.937, 측면 9.01 / 0.861), 아레나 Play 캡처 갱신 (예비동작에서 머리 들기, 위치 고정)

## 한계 개선 (4차) — 날개·자동 맞춤·story·질감

| 한계 | 해결 | 측정 |
|---|---|---|
| 날개는 사족에만 | 날개 3마디 ×2 를 모든 체형에 (이족 = 가슴, 뱀 = 앞마디, 곤충 = 두흉부). 새 `creature.biped` (괴물형 이족, Generic). 별칭 gargoyle·demon·harpy(이족+날개), wasp·moth(곤충+날개), wyrm·coatl(뱀+날개), ogre·troll·golem(이족) | Nightwarden(가고일) 미끄럼 0.11 cm, fly 0.91 Hz · Venomwing(말벌) 미끄럼 0, 날개폭 5.2 m, fly 3.9 Hz (비행 중 다리를 모아 늘어뜨림) · Skycoil(날개 뱀) 경로 오차 3.6 cm/6.9 m · Mireserpent 는 build_from_spec 로 바꾼 뒤 4.1 cm/7.9 m (기준: 길이의 0.6 %) — 6종 모두 페르소나 PASS, Unity USABLE 상태 7 (Fly) |
| 대역 메쉬는 확인용 | `creature.auto_fit(spec, 정면, 측면)`: 몸 굵기·팔다리·머리·길이·폭 배율 좌표 하강 + 무늬 세기×크기 격자 → 스킨된 최종 몸체 (`blender/autofit_demo.py`) | Stoneclaw (숨긴 정답 시험): 점수 0.78 → 0.87, 굵기 1.32/정답 1.35, 팔다리 1.19/1.2, 머리 0.9/0.85, 길이 0.96/0.9 · 정면·측면 8개 지표 모두 PASS · Unity USABLE |
| story 는 키워드만 | 키워드 표 확장 (거대·작은·사나움·갑옷·타락·우아·매복·침착·돌진·쇠약) + 표가 못 읽은 문장은 규칙에 `미해석: '…'` → Claude 가 `story_effects` 로 의미 지정 (범위 클램프, "LLM 해석" 근거 기록), `persona.story_report` | selftest: 미해석 1문장 검출, windup 3.0 요청 → 1.6 으로 잘림·기록, '거대' → 키 ×1.25 |
| 사진 비교는 윤곽·색만 | `ref.compare` 에 색 배치(4×4 격자 ΔE)·세부 질감·윤곽선 밀도·무늬 크기 지표 추가, 발광 고려 강조색 비중 (`ref.color_share(glow=True)`) | Magmaw: 균열이 사진보다 4배 촘촘했던 것을 검출 → 질감 파라미터 맞춤 (균열 ×0.3·셀 ×0.7·발광 ×0.7), 세부 오차 0.61 → 0.31, 색 배치 23.0 → 17.3, 정면·측면 모두 PASS, 페르소나 PASS |

- 사진이 저대비(석상 등)면 명도 대비 목표도 사진 우선, 사진의 강조색 비중이 거의 0이면 최소 비중 요구를 없앰.
- selftest 142 checks PASS (날개 이족·곤충·뱀, 질감 지표 반응, auto_fit 정답 복원, story_effects).
- Unity 배치 검증: Cinderwing·Silkfang·Mireserpent·Nightwarden·Venomwing·Skycoil·Stoneclaw·Magmaw·StreetWalker 모두 USABLE, MagmawCaldera 지형 USABLE.
- 이미지: `docs/previews/bestiary_blender.png` (6종), `stoneclaw_autofit_fly.png`, `stoneclaw_front_diff.png`, 테스트 레퍼런스 `docs/reference/stoneclaw_*_TEST.png`

## 남은 한계
- auto_fit 은 리그 기반 튜브 몸체의 배율·무늬만 맞춤 — 뿔·갑각·비늘 같은 부속 형태는 전용 파라미터 모델(Magmaw 방식)이 필요. 머리 배율처럼 실루엣 기여가 작은 값은 잘 복원되지 않음.
- 무늬는 노이즈 얼룩 1종 — 줄무늬·반점처럼 종류가 다른 무늬는 지표가 차이를 보고하지만 자동으로 바꾸지는 않음.
- 비행은 제자리 호버링 클립 — 공중 이동 경로·고도는 게임 로직 몫.
- story 의 미해석 문장은 Claude 가 읽고 story_effects 로 옮겨야 반영됨 (스크립트 단독 실행 시에는 보고만).

## 이미지
- Blender 최종: `docs/previews/magmaw_blender.png` · 정면 맞춤: `magmaw_front_fit.png` · 겹침(diff): `magmaw_front_diff.png`, 측면 `magmaw_side_diff.png`
- Unity 아레나 Play (attack): `docs/previews/magmaw_unity_arena.png`
