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
| `.claude/skills/blender/tests/selftest.py` | 전 API 회귀 테스트 (83 checks) |

## 설치
1. **이 저장소에서 바로 사용**: 프로젝트 스킬(`.claude/skills/blender`)이라 Claude Code 가 자동 인식.
2. **다른 프로젝트에서 사용 (플러그인)**: `/plugin marketplace add wsf-00928/-` → `/plugin install bforge`
3. **수동**: `.claude/skills/blender` 폴더를 `~/.claude/skills/blender` 로 복사.

Blender 백엔드 (하나만 있으면 됨)
- 설치된 Blender 4.2+ (권장, Windows/macOS/Linux 자동 탐지 또는 `BLENDER_BIN` 지정)
- 또는 `python .claude/skills/blender/scripts/forge.py setup` → Python 3.13 + `bpy` 모듈 venv 자동 구성

라이브 조작: Blender → Edit › Preferences › Add-ons › Install from Disk → `scripts/bridge_addon.py` 활성화
(또는 `forge.py open`). 이후 Claude 가 `forge.py live …` 로 열린 씬을 직접 수정.

## 빠른 확인
```bash
python .claude/skills/blender/scripts/forge.py doctor
python .claude/skills/blender/scripts/forge.py run .claude/skills/blender/examples/stocking_leg.py -o out/stocking --preview 1,36
```

## Unity 연동
`render.export("Assets/Models/x.fbx")` — FBX(add_leaf_bones 끔, 스케일 적용) 또는 `.glb`.
`.blend1` 은 기존 `.gitignore` 에서 제외됨.

## 검증 렌더 (헤드리스 Blender 5.3, Cycles 프리뷰)
| 스타킹 15D + 70D 밴드 | 로봇 걷기 + 카메라 공전 |
|---|---|
| ![](docs/previews/stocking_leg.png) | ![](docs/previews/character_walk.png) |
| 모닥불 (볼륨 불꽃·불티·깜빡임·블룸) | 폭풍 쇼케이스 (홀로그램·디졸브·번개·바다·GN 산포) |
| ![](docs/previews/fx_campfire.png) | ![](docs/previews/fx_showcase.png) |
| 물리 (강체·탄성체·실크 천) | |
| ![](docs/previews/physics_playground.png) | |
