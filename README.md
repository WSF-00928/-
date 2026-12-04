# bforge — Claude 전용 Blender 제어 스킬

프롬프트 한 줄을 Blender 결과물(.blend / 렌더 / 애니메이션 / 게임 에셋)로 만드는 자체 스킬.
Claude 가 **bpy 코드를 작성 → Blender 를 직접 실행/조종 → 프리뷰 렌더와 씬 리포트로 요구사항 일치를 검증**한다.

```
프롬프트 ─▶ 스펙 체크리스트 ─▶ build.py (bpy + bforge) ─▶ forge.py run | live
                                                         │
                     ┌───────────────────────────────────┴────────────┐
             헤드리스 Blender / pip bpy                   실행 중인 Blender GUI (bridge 애드온 :9877)
                     └──────▶ scene.blend · report.json · preview_sheet.png ──▶ 검증 → 수정 반복
```

## 구성
| 경로 | 역할 |
|---|---|
| `.claude/skills/blender/SKILL.md` | 스킬 본체 (워크플로·규칙) |
| `.claude/skills/blender/scripts/forge.py` | CLI: doctor / setup / run / live / exec / report / screenshot / open |
| `.claude/skills/blender/scripts/bforge/` | bpy 라이브러리: core·geo·mat·anim·light·fx·phys·rig·render·report·compat |
| `.claude/skills/blender/scripts/bridge_addon.py` | Blender GUI 실시간 조작용 로컬 소켓 애드온 |
| `.claude/skills/blender/references/` | 프롬프트→기법 매핑, 재질/애니/이펙트/물리/조명 레시피, 트러블슈팅 |
| `.claude/skills/blender/examples/` | 스타킹 다리, 모닥불, 폭풍 쇼케이스, 물리 놀이터, 로봇 걷기 |
| `.claude/skills/blender/tests/selftest.py` | 전 API 회귀 테스트 (127 checks) |
| `.claude/skills/blender/unity/` | Unity 임포트 후처리 스크립트 (콜라이더·LOD·Humanoid) |

## 설치
1. **이 저장소에서 바로 사용**: 프로젝트 스킬(`.claude/skills/blender`)이라 Claude Code 가 자동 인식.
2. **다른 프로젝트에서 사용 (플러그인)**: `/plugin install bforge --marketplace WSF-00928/-` (또는 로컬: `claude plugin marketplace add <bforge 경로>` → `claude plugin install bforge@bforge-marketplace`). 설치하면 `/plugin` → bforge 상세의 Skills 칸에 `blender` 가 표시된다.
3. **수동**: `.claude/skills/blender` 폴더를 `~/.claude/skills/blender` 로 복사.

검증 버전: Blender 4.2 LTS · 4.5 LTS · 5.3 (셀프테스트 127/127, 예제 11/11)

Blender 백엔드 (하나만 있으면 됨)
- 설치된 Blender 4.2+ (권장, Windows/macOS/Linux 자동 탐지 또는 `BLENDER_BIN` 지정)
- 또는 `python .claude/skills/blender/scripts/forge.py setup` → Python 3.13 + `bpy` 모듈 venv 자동 구성

라이브 조작: `python .claude/skills/blender/scripts/forge.py install-addon` (브리지 애드온 설치·활성화·저장)
→ Blender 를 열면 127.0.0.1:9877 브리지 자동 시작 → Claude 가 `forge.py live …` 로 열린 씬을 직접 수정.

Windows 한 번에 설치 (프로젝트 폴더에서):
```powershell
powershell -ExecutionPolicy Bypass -File .claude\skills\blender\scripts\setup_windows.ps1
```

## 빠른 확인

Windows 는 `python` 대신 `py -3` 로 실행.
```bash
python .claude/skills/blender/scripts/forge.py doctor
python .claude/skills/blender/scripts/forge.py run .claude/skills/blender/examples/stocking_leg.py -o out/stocking --preview 1,36
```

## 현실 물리 모듈 (v2)
| 모듈 | 내용 | 검증 지표 |
|---|---|---|
| `motion` | Alexander 보폭식·Froude 전환·힐-토 롤·역진자/스프링 골반·팔 위상지연·탄도 점프·호흡 | 발 미끄러짐 0 m, IK 오차 ≤0.1 mm |
| `garment` | 착용 전 형상 → GN 면적 연신비 → 비침 변화, 탄성 반동 구멍·올 나감 사다리·실밥·말림 | 연신비(굽힘 시 2.67→3.05), 삭제 정점 수 |
| `water` | 중력-모세관 분산 파속, 감쇠 파동방정식(GN 시뮬), 부피 보존 충격, 빗방울, 켈빈 항적(정위상 해), flow-map 흐름 | 파속 c, h± 존재, 쐐기각 19.47° |
| `wind` | 풍속/풍향/돌풍/난류 → 천·파티클·연기·바다(JONSWAP)·식생·화염 일괄 적용 | Beaufort, strength |
| `fire` | Heskestad 화염 높이, 1.5/√D 맥동, 흑체+화학발광+불꽃 반응, Rothermel 확산 | 높이·Q·주파수·확산 속도 |

수식·보정 계수: `.claude/skills/blender/references/realism.md`

## Unity 실사용 키트
FBX 로 넘어가지 않는 것(절차적 재질·천 시뮬·찢어짐·바람)을 `<name>.bforge.json` 매니페스트로 기록하고 Unity 에서 재구성.
```python
from bforge import unity_kit
unity_kit.write_manifest(fbx, armature, extra={...})           # Blender: FBX 옆에 매니페스트
unity_kit.install_kit("<UnityProject>", fbx)                   # 키트 + FBX/매니페스트를 Assets/Bforge 로
```
Unity: `Bforge ▸ Build Prefab From Selected FBX` → 재질(URP/HDRP/Built-in)·Animator(루프·루트모션)·Cloth(고정점·다리 콜라이더)·
`BforgeTearSwap`·`BforgeWind` 구성된 프리팹 + `Assets/Bforge/Reports/<name>_usability.md` 판정 (USABLE / NOT USABLE).
배치: `Unity -batchmode -projectPath <proj> -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildAndValidate -bforgeFbx Assets/Bforge/Characters/X_Humanoid.fbx -quit`

## Unity 연동
```python
r = unity.prepare(obj, lods=(1, .5, .2), collider="convex")   # name_LOD0..2 + name_ColliderConvex
unity.humanoid_names(rig)                                     # Mecanim 자동 매핑 본 이름
unity.export("Assets/Bforge/Hero.fbx", [r["root"]])            # Y-up / -Z forward, 변환 굽기
unity.install_editor_script("<UnityProject>")                  # 임포트 시 MeshCollider·LOD·Humanoid 자동
```
`.blend1` 은 기존 `.gitignore` 에서 제외됨.

## 검증 렌더 (헤드리스 Blender 5.3, Cycles 프리뷰)
| 스타킹 15D + 70D 밴드 | 로봇 걷기 + 카메라 공전 |
|---|---|
| ![](docs/previews/stocking_leg.png) | ![](docs/previews/character_walk.png) |
| 모닥불 (볼륨 불꽃·불티·깜빡임·블룸) | 폭풍 쇼케이스 (홀로그램·디졸브·번개·바다·GN 산포) |
| ![](docs/previews/fx_campfire.png) | ![](docs/previews/fx_showcase.png) |
| 물리 (강체·탄성체·실크 천) | 파동 시뮬 (빗방울·돌·보트 항적) |
| ![](docs/previews/physics_playground.png) | ![](docs/previews/water_ripples.png) |
| 스타킹 연신 → 찢어짐 → 올 나감 | 찢어짐 근접 (실밥·말림·사다리) |
| ![](docs/previews/stocking_tear.png) | ![](docs/previews/stocking_tear_closeup.png) |
| 불꽃 반응 (CH₄·Na·Cu·Li·K·B·에탄올·양초) | 화재 확산 (서풍 6 m/s, 오르막) |
| ![](docs/previews/flame_chemistry.png) | ![](docs/previews/wildfire_spread.png) |
| 산불 근접 (바람에 기운 화염 혀) | 파츠 인식 스키닝 (달리기 중 몸통 강체 유지) |
| ![](docs/previews/wildfire_closeup.png) | ![](docs/previews/run_skinning.png) |
| 켈빈 항적 높이맵 (19.47° 가이드선) | 수영장 보트 항적 + 파문 |
| ![](docs/previews/kelvin_wake_heightmap.png) | ![](docs/previews/water_ripples_kelvin.png) |
| 제작: 바람 부는 길가 보행 → 무릎 타이츠 찢어짐 (`blender/windy_street_walk.py`) | |
| ![](docs/previews/windy_street_walk.png) | |
| 강풍 (보퍼트 7: 나무·깃발·바다) | 생체역학 걷기 1.4 m/s · 달리기 3.5 m/s |
| ![](docs/previews/wind_storm.png) | ![](docs/previews/gait_walk_run.png) |
