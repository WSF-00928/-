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

**레퍼런스 일치 (정면)** — 좌표 하강 13회 + 색 보정 1회

| 지표 | 시작 | 최종 | 기준 |
|---|---|---|---|
| 팔레트 ΔE | 13.17 | **9.93** | ≤ 12 |
| 실루엣 IoU | 0.919 | **0.952** | ≥ 0.75 |
| 폭 프로파일 오차 | 0.053 | **0.030** | ≤ 0.08 |
| 종횡비 오차 | 0.008 | 0.057 | ≤ 0.10 |
| 점수 | 0.816 | **0.853** | — |

보정된 형태 파라미터: 등껍질 높이 ×1.15, 머리 ×0.85 (폭 ×1.0) → 체급 높이로 균일 스케일 0.864.

**페르소나 검사 (17/17 PASS)**: 체급 2.34 m (1.96–2.4) · 종횡비 1.05 · 상체 비중 0.93 (사진 기준 0.84–0.99) ·
primary #2f2622 / secondary #6a4a30 / 강조(약점 발광) #ffa62b 2.2 % · 명도 대비 64 L* · move 2.08 m/s ·
attack 예비동작 1.05 s / 회복 0.90 s · roar 1.87 s · hit 0.43 s · death 2.50 s ·
지형 고저차 17.9 m (18 ±40 %) · 소품 0.20/100 m² · 아레나 평탄 반경 14.1 m (≥ 13.1).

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

## 남은 한계 (다음 개선 후보)
- Unity Terrain 레이어엔 발광이 없음 → 용암은 밝은 색으로 근사 (발광 데칼/파티클 필요).
- 보행 속도 2.08 m/s 가 다리 길이(≈0.86 m)에 비해 빨라 걸음 주기 0.3 s — "느린 거대 보스" 느낌을 위해
  속도를 Froude 수(보행 ≈ 0.1–0.25)로 다리 길이에 묶는 규칙이 필요.
- 레퍼런스는 정면 1장만 비교. 측면 사진이 오면 `ref.snapshot(view="side")` 로 같은 루프를 추가.
- 페르소나 `story` 문장은 아직 해석하지 않음 (구조화 필드만 사용).

## 이미지
- Blender 최종: `docs/previews/magmaw_blender.png` · 정면 맞춤: `magmaw_front_fit.png` · 겹침(diff): `magmaw_front_diff.png`
- Unity 아레나 Play (attack): `docs/previews/magmaw_unity_arena.png`
