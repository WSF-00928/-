---
name: blender
description: >-
  Blender 를 직접 조종해 사용자 프롬프트를 그대로 3D 결과물로 만드는 자체 스킬(bforge).
  모델링·캐릭터·맵뿐 아니라 애니메이션, 리깅/걷기, 이펙트(불·연기·불티·비·눈·번개·폭발·바다·디졸브·홀로그램·블룸),
  조명/월드, 카메라, 재질(피부·스타킹/나일론·망사·라텍스·새틴·벨벳·금속·유리·프로시저럴),
  물리(천·탄성체·강체·밀착 의상), Geometry Nodes 산포, 렌더/익스포트까지 bpy 코드로 구현하고
  프리뷰 렌더 + 씬 리포트로 요구사항 일치를 검증한다. 현실 물리 디테일: 생체역학 보행/달리기/점프,
  스타킹 연신·찢어짐·올 나감, 파동방정식 수면·흐름, 풍속/풍향/돌풍, 연소 화학·불꽃 반응·화재 확산,
  Unity 익스포트(LOD·콜라이더·Humanoid/Generic 멀티클립·텍스처 베이크·Terrain).
  레퍼런스 사진 + 페르소나 → 측정 일치(팔레트·실루엣·체급·템포·지형) 보스/몬스터/아레나 생성.
  "블렌더", "Blender", "3D", "bpy", "모델링", "애니메이션", "이펙트", "렌더" 요청에 사용.
---

# Blender 스킬 (bforge)

프롬프트 → **스펙 체크리스트** → **빌드 스크립트(bpy + bforge)** → **헤드리스/라이브 실행** →
**프리뷰·리포트 검증** → 불일치 수정 반복 → 산출물 전달.

경로 기준: `SKILL_DIR` = 이 파일이 있는 폴더. CLI = `python SKILL_DIR/scripts/forge.py`.

## 0. 백엔드 확인 (세션당 1회)

> Windows 호출: `python` 대신 **`py -3`** (단독 `py forge.py` 는 shebang 때문에 MS Store 가짜 python3 를 실행할 수 있음)

```bash
python SKILL_DIR/scripts/forge.py doctor
```
- `headless_backend: blender` (설치된 Blender) 또는 `bpy` (pip 모듈) 이면 진행.
- 둘 다 없으면 `forge.py setup` (Python 3.13 + `bpy==5.3.0` venv 자동 구성, ~400MB).
- `bridge: true` 면 사용자가 연 Blender GUI 에 실시간 반영 가능 (§4 라이브 모드).

## 1. 프롬프트 → 스펙 (필수, 코드 작성 전)

[references/prompt-to-spec.md](references/prompt-to-spec.md) 의 템플릿으로 요구사항을 **측정 가능한 항목**으로 분해한다.
모호한 형용사는 수치로 변환해 스펙에 기록 (예: "천천히 회전" → 72프레임/24fps 동안 80°, SINE ease).

| 축 | 결정할 것 |
|---|---|
| 형태 | 오브젝트 목록, 실제 치수(m), 배치, 폴리 밀도 |
| 재질 | 프리셋/커스텀 셰이더, 색(hex), 거칠기·투명·발광 |
| 조명/월드 | 무드 프리셋 or 개별 라이트(W, K), 하늘/HDRI/포그 |
| 카메라 | 렌즈(mm), 위치/타깃, DOF, 카메라 모션 |
| 애니메이션 | 프레임 범위, fps, 키·보간, 루프 여부 |
| 이펙트/물리 | 종류, 강도, 시뮬 구간, 베이크 필요 여부 |
| 출력 | 엔진·샘플·해상도, 스틸/시퀀스/MP4, 익스포트 포맷 |

## 2. 빌드 스크립트 작성

프로젝트 안 `blender/<작업명>.py` 에 작성. 러너가 자동 주입: `bpy, math, random, Vector, Euler, Matrix`,
`from bforge import *` (모듈 `core geo mat anim light fx phys rig render report compat ref persona creature terrain unity unity_kit`
+ `get reset set_frames parent ...`).
러너가 실행 전 `reset()` 으로 빈 씬을 만든다 (`--keep` 으로 생략).

```python
set_frames(1, 96, fps=24)
leg = geo.tube_along("Leg", pts, radii)                 # 형태
mat.assign(leg, mat.skin("#e8b9a0"))                    # 재질
st = geo.tube_along("Stocking", pts, radii, cap=False)
geo.subsurf(st, 1); phys.fit_garment(st, leg)           # 밀착 탄성 원단
mat.assign(st, mat.stocking(denier=15, gloss=.5))
light.three_point((0, 0, .5)); render.camera((0, -1.7, .55), (0, 0, .47))
anim.key(leg, "rotation_euler", {1: (0, 0, -40), 96: (0, 0, 40)}, "SINE", "EASE_IN_OUT")
render.setup("CYCLES", 128, (1920, 1080))
RESULT = {...}   # 선택: run.json 에 기록되는 검증용 값
```

현실감 요구("실제처럼", "자연스럽게", "물리적으로") 시 **반드시 물리 모듈 사용** — 상세 모델/검증 지표: [references/realism.md](references/realism.md)

| 요구 | 모듈 | 핵심 호출 |
|---|---|---|
| 걷기·달리기·점프·호흡 | `motion` | `gait(arm, speed)` · `jump(arm, h)` · `idle(arm)` · `verify_feet(arm)` |
| 원단 늘어남·찢어짐·올 나감 | `garment` | `rest_tube` → `fit_garment` → `stretch_fx` → `tear(at, frame)` + `mat.stocking(dynamic=True)` |
| 물결·빗방울·항적 / 흐르는 물 / 바다 | `water` | `ripple_surface(...)` + `kelvin_wake(surface, boat)` / `flow_material` + `flow_obstacles` / `fx.ocean` + `wind.apply_ocean` |
| 바람(풍속·풍향·돌풍) | `wind` | `setup(speed, from_deg)` → `sway` · `flag` · `apply_particles` · `apply_ocean` |
| 불·연소 화학·확산 | `fire` | `flame(fuel, additive, diameter)` · `spread(surface, ignition, fuel, moisture)` |
| 임의 노드 수식 | `nodes` | `NodeExpr(tree)` — `+ - * / **`, `.x .length() .dot()`, `smoothstep`, `noise`, `blackbody` |
| Unity | `unity` · `unity_kit` | `prepare(obj, lods, collider)` · `humanoid_names(arm)` · `export(path, rig_mode="baked")` · `bake_variant(obj, frame)` · `unity_kit.write_manifest` / `install_kit` — §5-1 |

규칙
- **bforge 에 없는 기능은 순수 bpy 로 직접 작성** (라이브러리는 출발점일 뿐, 제한이 아님). 셰이더는 `mat.Shader`, GN 은 `geo.GN` 빌더로 임의 노드 트리 구성.
- 이름은 의미 있게 (`Leg`, `Stocking`, `FireLight`) — 리포트 검증과 후속 수정의 키.
- 단위 m, 회전 인자는 **도(degree)**, 색은 `'#RRGGBB'`(sRGB, 자동 linear 변환) 또는 linear tuple, 색온도는 K 정수.
- 랜덤은 `seed` 고정. 결과 재현성 보장.
- 데이터 API 우선, `bpy.ops` 는 `compat.override()` 와 함께만.
- 서브디비전은 `fit_garment` **전에** 추가 (후에 추가하면 곡면 수축 → 피부 관통).
- 시뮬레이션(수면·천·강체·탄성체)이 있으면 실행 시 `--bake` (프레임 순차 진행).
- 현실 모델의 검증 지표(foot_slide, stretch_stats, ripple h±, spread head_rate 등)를 `RESULT` 에 넣고 보고.

## 3. 실행 & 검증 루프

```bash
python SKILL_DIR/scripts/forge.py run blender/scene.py -o out/scene --preview 1,48,96
```
옵션: `--bake`(천/탄성/강체 캐시), `--samples 16 --pct 50`(프리뷰 품질), `--engine eevee`(GPU 있을 때만),
`--final`(씬 설정 그대로 최종 스틸), `--anim`/`--video`(시퀀스/MP4), `--keep`.

산출물 (`out/scene/`): `scene.blend`, `report.json`(씬 구조), `run.json`(stdout·에러·RESULT),
`preview_fXXXX.png`, `preview_sheet.png`(프레임 격자 1장).

**검증 절차 (매 실행 후 반드시)**
1. SUMMARY `ok:false` → `run.json.error` 트레이스백으로 수정 후 재실행.
2. `report.json` 으로 스펙 항목 대조: 오브젝트/치수(`dims`)/재질/모디파이어/애니 채널·프레임 범위/파티클/라이트/카메라.
3. `preview_sheet.png` 를 Read 로 열어 시각 확인: 구도·노출·재질 인상·애니 진행·이펙트 가시성.
4. 불일치 목록 → 코드 수정 → 재실행. **모든 스펙 항목이 통과할 때까지 반복**, 통과 근거를 사용자에게 보고.

## 4. 라이브 모드 (사용자 Blender GUI 실시간 조작)

사용자 PC 에서 `forge.py install-addon`(Windows: `scripts/setup_windows.ps1`) 1회 실행 → Blender 실행 시 127.0.0.1:9877 브리지 자동 시작.
세션이 사용자 PC 폴더에 연결돼 있으면 Bash `_host` 로 그 PC 에서 forge.py 를 직접 실행한다.
```bash
python SKILL_DIR/scripts/forge.py live blender/scene.py      # 씬 리셋 후 빌드 (--keep: 누적)
python SKILL_DIR/scripts/forge.py exec "get('Leg').scale.z = 1.1"
python SKILL_DIR/scripts/forge.py report
python SKILL_DIR/scripts/forge.py screenshot out/viewport.png
```
라이브 네임스페이스는 실행 간 유지된다 (이전 실행 변수 재사용 가능).
클라우드 세션에서는 사용자 PC 의 Blender 에 접근 불가 → 헤드리스로 만들고 `.blend` 전달.

## 5. 전달

- `.blend` + 최종 렌더(`--final` 또는 `--video`) + 필요 시 `render.export("out/x.glb")` (glb/fbx/obj/usd/abc/stl).
- 스펙 체크리스트의 각 항목이 어떤 코드/리포트 값으로 충족됐는지 요약.

### 5-1. Unity 실사용 (캐릭터·애니·천·찢어짐·바람)

"Unity 에서 쓸 수 있게" 요청이면 FBX 만 넘기지 말고 **Unity 에서 실제로 검증**까지 한다.
1. 빌드 스크립트 끝에서:
   ```python
   torn = unity.bake_variant(tights, TEAR_FRAME + 30, armature=arm)   # 교체용 상태 메쉬 (REST 포즈로 구움)
   unity.humanoid_names(arm)                                          # Mecanim 본 이름
   fbx = unity.export(os.path.join(OUT, "Name.fbx"), [arm], rig_mode="baked")   # → Name_Humanoid.fbx
   torn.hide_render = torn.hide_viewport = True
   from bforge import unity_kit
   unity_kit.write_manifest(fbx, arm, extra={"tear": {"mesh": "TightsL", "torn_mesh": "TightsL_Torn",
       "time_s": (TEAR_FRAME - F0) / FPS}, "expected": {"speed_mps": SPEED, "clip_s": (F1 - F0) / FPS, "forward": "+Z"}})
   ```
   - 머리·눈·머리카락은 본 부모(`parent_type="BONE"`) + `matrix_parent_inverse` 로 붙여도 됨 (export 가 보존).
   - GN·Shrinkwrap 등 모디파이어는 export 가 축 변환 **전에** REST 포즈로 굽는다 — 직접 적용하지 말 것.
   - 시간은 클립 기준: 클립 0초 = `F0` 프레임 → `time_s = (frame - F0) / fps`.
2. `unity_kit.install_kit("<Unity 프로젝트>", fbx)` — 런타임(TearSwap·Wind·FollowCamera)·에디터(BforgeKit)·**임포트 후처리기**·FBX·매니페스트 복사.
   (빈 새 프로젝트 Built-in / 기존 URP 프로젝트 모두 첫 실행에 USABLE 확인)
3. Unity 를 닫고 배치 검증 (종료 코드 0 = USABLE, 1 = FAIL 있음):
   ```
   Unity.exe -batchmode -projectPath <프로젝트> -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildAndValidate
             -bforgeFbx Assets/Bforge/Characters/Name_Humanoid.fbx -logFile <log> -quit
   ```
   보고서 `Assets/Bforge/Reports/<Name>_usability.md` — Humanoid·본 수·클립·루트모션 속도/방향(+Z)·루트 회전 0·
   재질·삼각형 예산·천 고정점·찢어짐 교체·바람·데모 씬을 PASS/FAIL 로 표시. FAIL 이 있으면 원인을 고쳐 재실행.
   산출물: `Assets/Bforge/Prefabs/<Name>.prefab`, **`Assets/Bforge/Scenes/<Name>_Demo.unity`** (바닥 400 m·해·따라가는 카메라,
   빌드 설정 등록 — 열고 Play 만 누르면 됨, 이미 있으면 사용자 수정 보존).
4. 가능하면 에디터(unity-mcp)에서 데모 씬을 열고 Play → Game 뷰 캡처로 걷기·천 흔들림·교체·바람 방향 육안 확인.
   찢어짐은 한 번 찢어지면 루프가 돌아도 유지된다 (원단이 다시 붙지 않음).

### 5-2. 사진 + 페르소나 → 일치 검증된 보스·몬스터·아레나 (Unity 까지)

"이 사진/컨셉 아트처럼", "이런 성격의 보스" 처럼 **레퍼런스 이미지·페르소나**가 주어지면 감으로 만들지 말고
측정 목표 → 자동 보정 → 검사표로 일치를 증명한다. 전체 예: `blender/magmaw_boss.py` (+ 입력 `docs/reference/`).

| 결정 | 출처 | 모듈 |
|---|---|---|
| 팔레트(60-30-10)·정면 실루엣(종횡비·상하 폭비) | **사진 우선** (없으면 페르소나 형태 언어) | `ref.analyze` → `persona.design(p, reference=)` |
| 체급(높이 m)·동작 템포(예비동작/회복 s)·이동 속도 | 페르소나 (사진엔 절대 크기·시간이 없음) | `persona.design` |
| 지형 고저차·식생 밀도·아레나 반경·지형 팔레트 | 페르소나 서식지 | `persona.design()["terrain"]` |

1. 입력: 정면(+가능하면 측면) 사진(단색/투명 배경 권장) + 페르소나 JSON
   `{"name","kind":"boss|elite|minion","body":"quadruped|dragon|spider|insect|wasp|serpent|wyrm|gargoyle|ogre|...","role":"brute|...","element","traits":[...],"scale","habitat",
   "story":"자유 서술","reference":{"front":"...png","side":"...png"}}`.
   `story` 는 키워드 표(STORY_CUES: 속도·크기·성격·발광·날개·갑옷·타락·매복·돌진·쇠약 …)로 해석돼 규칙에 근거가 남는다.
   **표가 못 읽은 문장은 규칙에 `미해석: '…'` 으로 남는다 → 반드시 읽고 의미를 `persona["story_effects"]` 로 지정**
   (`{"froude","windup","scale"(배율),"traits":[…],"emissive","wings","why":"근거"}` — 범위 밖 값은 잘리고 "LLM 해석" 으로 기록).
   `persona.story_report(story)` 로 문장별 해석/미해석을 먼저 볼 수 있다.
   `body` 별칭: dragon·wyvern·griffin = 사족+날개, spider·scorpion = 8다리, insect·beetle = 6다리, wasp·moth·dragonfly = 6다리+날개,
   serpent·snake·naga = 다리 없음, wyrm·coatl = 뱀+날개, ogre·troll·golem·yeti·minotaur = 괴물 이족, gargoyle·demon·harpy·angel = 이족+날개.
   날개는 어떤 체형에도 (`"wings": true` 또는 story '날개/비행').
   `spec["rig"]` = 체형별 리그 치수 힌트 (다리 길이가 Froude 보행 목표와 같은 값이 되도록 계산됨).
   사진이 없으면 사용자에게 받거나, 대체 컨셉을 만들 땐 파일명에 `_TEST` 를 붙이고 보고에 "대체 레퍼런스"라고 명시.
2. `spec = persona.design(P, reference=ref.analyze(photo))` → `spec["rules"]` (모든 결정의 근거) 를 사용자에게 공유.
3. 형태를 **파라미터 함수**로 만들고 `ref.snapshot([obj], png, view="front")` (+ 측면 사진이 있으면 `view="side"`) →
   `ref.compare` 점수(뷰 평균)로 좌표 하강 (폭·높이·머리·몸 길이 등 × ±15 % → ±7 %). 몸 길이는 측면에서만 보인다. 통과 기준: ΔE ≤ 12, IoU ≥ 0.75, 행 프로파일 ≤ 0.08, 종횡비 ≤ 0.10,
   **색 배치(4×4 격자) ΔE ≤ 18, 질감 세부 |ln비| ≤ 0.6, 윤곽선 밀도 차 ≤ 0.12, 무늬 크기 |ln비| ≤ 0.6** — 질감·무늬 파라미터(균열 폭·셀 크기·발광 등)도
   같은 방식으로 최종 해상도에서 좌표 하강 (예: Magmaw 균열 폭 ×0.3·셀 ×0.7·발광 ×0.7 → 세부 오차 0.39 → 0.15).
   **전용 모델 없이 바로 맞추려면 `creature.auto_fit(spec, 정면, 측면)`**: 리그 치수 + 몸 굵기·팔다리·머리·길이·폭 배율 + 몸 무늬(세기×크기 격자)를
   사진 점수로 찾아 스킨된 최종 몸체를 돌려준다 (숨긴 정답 시험: 굵기 1.32/1.35, 팔다리 1.19/1.2, 점수 0.78 → 0.87).
   색이 남으면 `ref.color_gains(ref_a, png, [primary, secondary])` 배율을 재질 색에 곱해 1~3회 반복.
   그 뒤 균일 스케일로 체급 높이에 맞춤 (비율 유지).
4. 리그·클립: `creature.build_from_spec(spec, name, shape)` (또는 auto_fit 결과) — 내부적으로 `spec["rig"]["kind"]` 에 맞춰
   `creature.quadruped / biped / arachnid / serpent(..., wingspan=)` + `creature.blockout` (스킨). 직접 모델링한 몸이면 리그만 만들고 `rig.skin(body, arm, "distance")`
   + `creature.all_clips(arm, spec["clips"])` (idle/move/attack/roar/hit/death, 날개 있으면 +fly 호버링 루프; 발 미끄럼 0 설계·측정,
   거미는 교대 군 보행, 뱀은 월드 고정 사인 경로를 따르는 측면 파동 — 경로 오차를 foot_slide_m 로 기록). 이동 속도는 v = √(Fr·g·다리) — 역할별 Froude 로 다리 길이에 묶어
   거대 보스가 종종걸음이 되지 않게 함 (검사 "보행 Froude"). `persona.check(spec, [arm], snapshot=, clips=)` 가 전부 PASS 여야 함.
   **지면 관통 없음:** 모든 클립은 프레임마다 가장 낮은 본 관절을 재서, 바닥(z=0) 아래면 몸통을 그만큼 들어 올린다(다리는 IK 로 땅에 남음).
   비행은 날개 끝·꼬리가 닿지 않는 높이를 계산해 호버 높이 자체를 올린다(출렁임 없음). 클립 정보의 `lowest_bone_z`·`ground_lift_m` 로 확인,
   Unity 검증의 "Bones stay above ground (all clips)" 가 같은 것을 실제 Animator 로 재검사.
   **몸 메쉬 이름 ≠ 아마추어 이름** (같으면 아마추어가 `.001` 이 되어 FBX 노드명이 바뀜).
5. `unity.bake_textures([body], OUT_U)` (albedo·normal·metal/smooth·emission PNG) → `unity.export(..., rig_mode="baked")`
   → 클립이 2개 이상인 비휴머노이드는 **`<Name>_Generic.fbx`** (클립당 FBX 테이크) → `unity_kit.write_manifest(fbx, arm)` (v2: rig·clips).
6. 지형: `t = terrain.generate(name, size, relief=spec["terrain"]["relief_m"], style="volcanic|alpine|dunes|hills",
   arena_radius=..., palette=...)`, `terrain.scatter(t, "rock|tree|spire", per_100m2=...)`, `persona.check(spec, terrain=terrain.stats(t))`,
   `terrain.export_unity(t, OUT_U)` (RAW 16bit 높이·RAW RGBA8 스플랫·소품 FBX·CSV·`<name>.bforge_terrain.json`).
7. Unity: `unity_kit.install_kit(proj, fbx)` + `unity_kit.install_terrain(proj, terrain_json)` → Unity 닫고 배치 2회:
   ```
   ... -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildAndValidate -bforgeFbx Assets/Bforge/Characters/<Name>_Generic.fbx
   ... -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildTerrain -bforgeTerrain Assets/Bforge/Terrains/<T>/src/<T>.bforge_terrain.json
                                                                    -bforgePrefab Assets/Bforge/Prefabs/<Name>.prefab
   ```
   보스 보고서: Generic 아바타·루트모션 노드·클립별 길이/루프·Animator 상태(Speed/Attack/Roar/Hit/Dead)·
   **실제 Animator 재생 변위**(이동 클립 속도·+Z, 액션 클립 제자리 ≤ 5 cm)·텍스처. 지형 보고서: 해상도·크기·고저차·
   레이어·스플랫 합 1·**층 비율 Blender 일치**·소품 수·**발광 층 글로우 오버레이**·아레나 씬 `<T>_Arena.unity` (보스 + `BforgeStateDemo`).
8. 아레나 씬 Play → idle→attack→roar→hit 순환·위치 고정 확인 (unity-mcp 캡처).
   Unity Terrain 레이어엔 발광이 없으므로 BuildTerrain 이 발광 층(용암) 위에 가산 발광 오버레이 메쉬(가중치 = 투명도, HDR 색)와
   점광원 몇 개를 자동 생성한다 (URP / Built-in 모두).

## 레퍼런스 (필요한 것만 열람)

| 파일 | 내용 |
|---|---|
| [references/api.md](references/api.md) | bforge 전체 함수 시그니처 요약 |
| [references/prompt-to-spec.md](references/prompt-to-spec.md) | 프롬프트 어휘 → 블렌더 기법 매핑, 스펙 템플릿 |
| [references/materials.md](references/materials.md) | 셰이더 레시피 (스타킹·피부·탄성 소재·커스텀 노드) |
| [references/animation-rigging.md](references/animation-rigging.md) | 키프레임·보간·루프·드라이버·NLA·리그 규약 |
| [references/effects.md](references/effects.md) | 불/연기·파티클·번개·바다·디졸브·컴포지터 |
| [references/physics.md](references/physics.md) | 천/탄성체/강체 프리셋, 베이크, 의상 피팅 |
| [references/lighting-camera.md](references/lighting-camera.md) | 조명비·색온도·렌즈·구도 |
| [references/realism.md](references/realism.md) | 현실 물리 모델(보행·원단·물·바람·연소) 수식·보정·검증 지표 |
| [references/troubleshooting.md](references/troubleshooting.md) | 버전 차이·헤드리스 크래시·알려진 문제 |

예제: `stocking_leg`, `stocking_tear`(연신·찢어짐), `gait_walk_run`(생체역학 보행), `water_ripples`(파동 시뮬),
`flame_chemistry`(불꽃 반응), `wildfire_spread`(화재 확산), `wind_storm`(바람), `fx_campfire`, `fx_showcase`,
`physics_playground`, `character_walk` — 모두 `examples/`. 사진+페르소나 보스·아레나: 프로젝트 `blender/magmaw_boss.py`.
CLI 보조: `forge.py ref analyze <사진>` / `forge.py ref compare <사진> <렌더>` (팔레트·실루엣 수치 + diff 이미지).
전 API 회귀 테스트: `forge.py run tests/selftest.py --no-preview` (143 checks, Unity FBX 왕복·Generic 멀티클립·텍스처 베이크·지형·전 클립 지면 관통 검사 포함).
