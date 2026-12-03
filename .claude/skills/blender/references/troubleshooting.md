# 트러블슈팅 / 버전 호환

실측 기준: Blender **4.2.23 LTS · 4.5.4 LTS · 5.3.0** (pip bpy) 헤드리스, Linux, GPU 없음 — 3개 버전 모두 셀프테스트 127/127, 예제 11/11 통과. 버전 차이는 `bforge/compat.py` 가 흡수.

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
| GN 속성이 이중 갱신/이전 값 대신 새 값을 읽음 | Store Named Attribute 는 **직전 출력 기하**에서 필드를 재평가 | 이전 값을 읽는 항목부터 저장 (`water`: v2→h→v, `garment`: run_s→run_a) |
| Points to Volume 결과가 빔 | 입력이 메쉬 정점 (포인트 아님) | `Mesh to Points` 후 연결 |
| 볼륨 여러 개가 Join 후 사라짐 | Join Geometry 는 다중 볼륨 미지원 | `Geometry to Instance` 로 묶기 |
| 수면 파문에 링(마루)이 없음 | 2D 파동방정식 + 단일 부호 충격은 단조 감쇠(비물리) | 부피 보존(적분 0) 충격 사용 — `ripple_surface` 기본 |
| 깃발이 축 늘어짐 | Blender 천 프리셋 정점질량이 큼 | `cloth(..., mass=0.01~0.02)` (wind.flag 보정값) |
| 부모 지정 후 카메라가 아래를 봄 | `matrix_world` 미갱신 상태로 부모 역행렬 계산 | `core.parent` 가 `view_layer.update()` 선행 (수정됨) |
| 스타킹 올 나감 띠가 끊김 | 무부호 거리의 정점 보간 오차 | 부호 횡거리 `run_s` + 범위 `run_a` (수정됨) |
| selftest/베이크 중 Manta 크래시 | pip bpy Mantaflow 미동작 | 액체/유체 도메인 제거 후 베이크, 실제 시뮬은 설치본 Blender |
| 파츠 조립 캐릭터에서 몸통/골반 박스가 휨 | 팔·허벅지 본이 인접 파츠에 영향 | `rig.skin(..., "distance")` 파츠 인식 웨이트(절반 이상 관통 본만, 1개면 강체) |
| 화재 화염이 구슬 덩어리 | Points to Volume 의 균일 밀도 구 | 원뿔 메쉬 → Mesh to Volume → 노이즈 침식 (fire.spread 기본) |
| 화염이 붉기만 함 | 낮은 방출 강도 + 흑체 저온 | 코어를 포화될 만큼 밝게(AgX 황백), 그을음 휘염 1300–1400 K |
| 애드온 enable 이 None | 복사 직후 모듈 목록 미갱신 | `addon_utils.modules_refresh()` 후 enable (install-addon 반영) |
| 4.x 에서 화재 확산이 `StopIteration` | Mesh/Points to Volume 해상도 모드가 4.x 는 노드 속성(5.x 는 메뉴 소켓) → Voxel Size 소켓 비활성 | `compat.volume_voxel_size()` (수정됨) |
| 4.2 에서 vignette `TypeError` | Blur `Size` 가 4.2 는 float 배율(5.x 는 픽셀 벡터) | 타입별 분기 (수정됨) |
| 강풍 바다 전체가 흰색 | Ocean foam 속성은 저해상도에서 coverage 상수 오프셋 | 파고 상위 W(Monahan 1980) 구간 백파 `water.calibrate_whitecaps` (수정됨) |
| 서로 다른 크기 프리뷰 합치기 크래시 | contact_sheet 가 동일 크기 가정 | 첫 장 크기로 스케일 (수정됨) |
| Windows: 한글 출력 깨짐/SUMMARY 파싱 실패 | 파이프 기본 인코딩 cp949 | `_runner.py`·`forge.py` stdout UTF-8 재설정 (수정됨) |
| Windows: setup_windows.ps1 파싱 오류 | PowerShell 5.1 은 BOM 없는 UTF-8 을 ANSI 로 읽음 | 스크립트 ASCII 전용 + BOM + CRLF (수정됨) |
| Blender 2개 실행 시 애드온 활성화 실패 | 브리지 포트 9877 중복 | 바인드 실패 시 경고 후 계속 (수정됨), Windows 에서 SO_REUSEADDR 미사용 |
| `forge.py live` 가 스택트레이스로 종료 | Blender/브리지 미실행 | 연결 실패 안내 메시지 (수정됨) |
| 툰 색이 회색/탈색, 불꽃 그을음 색이 회색 | `NodeExpr` 가 RGBA 소켓을 스칼라로 취급(휘도로 축약) | RGBA 도 벡터로 처리 (수정됨) |
| 툰이 Cycles 에서 검게/일반 디퓨즈 | Shader to RGB 는 EEVEE 전용 | N·L 직접 양자화(엔진 공용) + 툰 사용 시 Standard 뷰 (수정됨) |
| 외곽선 헐이 Cycles 에서 물체를 덮음 | 머티리얼 backface culling 은 Cycles 렌더에서 무시 | 셰이더 Backfacing → 투명 (수정됨) |
| 저해상도(≤32) Mantaflow 에서 연기 없음 | 방출원이 한 복셀보다 얇음 | surface_distance ≥ 1.5 복셀, 평면 방출원 plane init (수정됨) |
| Unity 콜라이더가 회전/스케일된 메쉬와 어긋남 | 콜라이더에 원본 회전·스케일 미적용 | 동일 변환 적용 (수정됨, 오차 0 확인) |
| Unity 리그 FBX 본 축 틀어짐 | Apply Transform(실험 기능)이 아마추어/애니에서 깨짐 | 리그·애니 포함 시 자동 비활성 (수정됨) |
| Unity 첫 임포트 때 Humanoid 아님 | transformPaths 는 재임포트부터 채워짐, animationType 은 PreprocessModel 에서 설정해야 함 | `*_Humanoid.fbx` 파일명 규칙 (export 자동 부여) (수정됨) |
| Windows: setup 이 "add-on install failed" | 단독 `py forge.py` → shebang → MS Store 가짜 python3 | `py -3` 명시, WindowsApps 스텁 제외 (수정됨) |
| 선택 익스포트가 빈 파일(FBX 0개) | `compat.override()` 가 인자 없이도 `selected_objects=[]` 를 강제 | 명시할 때만 선택 덮어쓰기 + 대상 전달 (수정됨, 회귀 테스트 추가) |
| glTF 선택 익스포트가 빈 파일 | glTF `use_selection` 은 창 없는 실행에서 선택을 못 읽음 | 임시 컬렉션 + `use_active_collection` (수정됨) |
| Unity "255 폴리곤 초과 → 잘린 헐" | 볼록 헐이 원본 정점을 모두 사용 (구 7808 삼각형) | 최원점 샘플링 후 재-hull, ≤255 (254 확인) |
| Unity 캐릭터가 −Z 를 보고 루트에 X 90° | Apply Transform 미사용 시 루트에 축 변환 회전, bakeAxisConversion 이 180° 추가 | `rig_mode="baked"`: 복제본에 X −90° 굽기 → FBX 루트 0°·정면 +Z, `_Humanoid` 는 bakeAxisConversion 끔 |
| Unity 애니 발 미끄러짐/클립 누락 위험 | 키 단순화 0.5, NLA 스트립 모드 | 단순화 0, 활성 액션 1개, 시작/끝 키 강제 |
| Mantaflow 특정 해상도(실측 32)에서 연기 0 | 방출원 두께 < 1칸 → 메쉬 내/외부 판정이 해상도별로 불안정 (0.8칸@32 실패, 평면초기화 0.4·0.6칸@16·24 는 우연히 성공, ≥1.2칸@48·64 항상 성공) | 숨겨진 방출원을 Solidify 로 ≥2.5칸 두께, 평면 초기화 미사용, 경계 여유 ≥4칸 (`dom['bforge_fluid']`), 로컬 실측(정식 Blender) 16~64 전 해상도 연기 생성 확인 — `tests/manta_check.py` |
| 새 오브젝트 bounds 가 원점 기준으로 나옴 | matrix_world 미갱신 | `core.bounds` 가 view_layer.update() 선행 (수정됨) |
| 타이츠에 주기적인 어두운 얼룩 | z 구간 기반 rest 형상: 굽은 무릎에서 기울어진 링이 인접 구간과 섞여 연신비가 0.4~0.8 로 틀어짐 | `tube_along` 이 경로 좌표(tube_s·θ·r) 저장 → `rest_tube` 정확 펼침 (최저 연신 0.89) |
| 올 나감이 위로 진행 | 튜브 경로가 엉덩이→발목이라 rest +z 가 월드 아래 | rest +z = 월드 위로 자동 정렬 |
| 찢어지는 동안 타이츠가 통째로 사라지는 프레임 | 프레임마다 정점 수가 바뀌어 Cycles 모션블러 실패 | `garment.tear(delete=True)` 시 해당 오브젝트 모션블러 자동 끔 |
| Unity 복제본 타이츠가 엉뚱한 위치로 수축 | `_deep_copy` 가 Shrinkwrap.target 을 원본에 남김 | 모디파이어의 모든 오브젝트 참조 재연결 |
| Unity 에서 머리·눈이 1.5 m 앞에 뜸 | `obj.parent` 대입이 `matrix_parent_inverse` 를 단위행렬로 초기화 (본 부모 메쉬) | `_deep_copy` 가 parent_type·parent_bone·역행렬 복원 (수정됨, selftest `unity.roundtrip`) |
| Unity 에서 바람 머리카락이 ~1 m 옆으로 밀림 | GN 은 오브젝트 로컬 축으로 계산 → 축 변환 굽기 뒤 평가되면 모양이 바뀜 | export 가 축 변환 전에 비-Armature 모디파이어를 REST 포즈로 메쉬에 굽기 (수정됨) |
| Unity 찢어진 타이츠가 판처럼 펼쳐짐 | 포즈 상태로 구워 그 프레임 자세가 메쉬에 남고 Unity 가 다시 스키닝 | `unity.bake_variant` (REST 포즈 평가) |
| Unity 천(코트)이 바닥으로 흘러내림, 고정점 0 | `Cloth.vertices` 는 SkinnedMeshRenderer.rootBone 공간 | BforgeKit 이 rootBone 기준으로 높이 판정 (수정됨) |
| 검증기 "Armature root rot 270" FAIL | Hips 부모가 자체 방향을 가진 `root` 본 | 모델 루트 바로 아래 아마추어 노드를 검사 (수정됨) |
| Unity 에서 Humanoid 아님 / Chest 미매핑 | 임포트 후처리기 미설치 (install_kit 이 키트만 복사) | `install_kit` 이 `BforgeImportPostprocessor.cs` 도 설치 (수정됨) |
| 배치에서 "Cannot create a new scene additively with an untitled scene unsaved" | 배치 모드는 항상 Untitled 씬으로 시작 | 데모 씬 생성 시 Untitled 면 Single 모드(에디터에선 저장 여부 먼저 확인) (수정됨) |
| Unity 에서 캐릭터가 화면 밖으로 걸어 나감 | 루트 모션 걷기는 계속 전진 | 데모 씬의 `BforgeFollowCamera` (정면 3.4 m 추적) |
| Unity 찢어짐 교체가 2프레임 늦음 | 교체 시각을 `frame / fps` 로 계산 (클립 0초 = 시작 프레임) | `(frame - F0) / fps` |
| Generic 보스가 Unity 에서 걷기 대신 땅으로 꺼짐 (커브 검사는 PASS) | `root` 본이 +Y 로 누워 Unity 에서 −90° X 회전 → 루트모션이 회전된 축으로 적용 | root 본 +Z (위) 방향 + 검증기에 **실제 Animator 재생 변위** 검사 추가 |
| Generic 클립의 `averageSpeed` 가 항상 0 | Unity 는 Generic 클립에 averageSpeed 를 채우지 않음 | 모션 노드 커브(MotionT.*) 로 속도 계산 |
| Generic 아바타 없음 → 루트모션 0 | `_Generic` 임포트에 avatarSetup 미지정 | 후처리기가 `CreateFromThisModel` 지정 |
| 아마추어 이름이 `<Name>.001` | 몸 메쉬를 아마추어와 같은 이름으로 먼저 만듦 | 메쉬 이름을 다르게 (`<Name>Body`) |
| 공격할 때마다 보스가 ~0.3 m 씩 전진 | 액션 클립의 root 내딛기 복귀 구간을 상태 전이 블렌드가 잘라냄 | 액션은 제자리(골반으로 내딛기), 검증기 "stays in place ≤ 5 cm" |
| 아레나에서 보스가 조금씩 앞으로 밀림 | 데모가 moveSeconds=0 인데도 Speed=1 을 한 프레임 설정 → idle→move 블렌드 | `BforgeStateDemo` 가 moveSeconds ≤ 0 이면 move 단계 생략 |
| Unity 지형이 1층 100 % | (1) PNG 알파에 가중치 → a=0 픽셀 RGB 0 저장 (2) TerrainData 를 알파맵 설정 후 CreateAsset → 알파맵 유실 | 스플랫 RAW RGBA8 + TerrainData 먼저 CreateAsset, 검증기 "층 비율 Blender 일치" |
| 새로 만든 오브젝트 join/선택 시 `NoneType.select_set` | 링크 직후 view_layer 미동기 | `core.select_only` 가 view_layer.update 후 None 건너뜀 |
| 레퍼런스 PNG 가 위아래 뒤집힘 | `ref.save` 는 위 행부터 받아 Blender 순서로 뒤집어 기록 | 위 행부터 그대로 전달 (추가 `[::-1]` 금지) |
| 측면 레퍼런스 비교가 종횡비 오차 1.2 (렌더가 90° 누움) | `ref.snapshot` 카메라 up 축을 Z 로 줘서 측면에서 롤이 틀어짐 (정면은 우연히 맞음) | up = 카메라 로컬 Y (모든 뷰), selftest `ref.snapshot side orientation` |
| 클립을 다시 내보냈는데 Unity 클립 길이가 옛 값 (걷기 0.8 s → 0.3 s) | 저장된 `clipAnimations` 가 이전 프레임 범위를 유지 | BforgeKit 이 항상 `defaultClipAnimations`(FBX 테이크)에서 시작 |
| 거대 보스가 종종걸음 (걸음 주기 0.3 s) | 이동 속도를 체급^0.5 로만 정해 다리 길이와 무관 | v = √(Fr·g·다리), 역할별 Froude + story 보정, 검사 "보행 Froude" |
| 사족 공격 예비동작에서 머리가 들리지 않고 땅으로 숙여짐 | 앞(−Y)을 향한 본은 아마추어 +X 회전이 '아래' 인데 +를 '들기'로 씀 (짧은 목의 Magmaw 에선 눈에 덜 띔) | attack/roar/death/fly 의 척추·목·머리 X 부호 반전, selftest 가 예비동작 중 머리 높이 상승 검사 |
| 뱀이 경로를 벗어나 꼬리 쪽이 최대 0.58 m 어긋남 | 본마다 현(chord) 기울기만 맞추면 곡선에서 몸이 짧아져 오차 누적 | 관절을 경로 위 호 길이로 행진(이분법)해 배치 → 경로 오차 0.9 cm |
| Unity 에서 크리처 메쉬가 화면 밖 (원점에서 8 m 옆) | 프리뷰용으로 옮긴 아마추어 위치가 FBX 에 그대로 들어감 | 내보내기 직전 `arm.location = (0,0,0)`, 끝나면 복구 |
| 에디터에서 `BforgeKit.Build` 재실행 시 "Animator states 0" | 열린 데모 씬이 쓰는 컨트롤러를 같은 경로에 다시 만들면 상태가 비어 저장됨 | 에디터를 닫고 배치(`BatchBuildAndValidate`)로 재빌드 |
| 실루엣·팔레트는 통과인데 무늬가 사진과 전혀 다름 (촘촘한 균열 vs 드문 균열) | 비교가 윤곽·색 비율만 봄 | `ref.compare` 에 색 배치(4×4)·세부·윤곽선 밀도·무늬 크기 지표 추가, 질감 파라미터 좌표 하강 |
| 저해상도(192)로 맞춘 질감이 최종(384)에서 어긋남 | 가는 균열이 저해상도에서 뭉개짐 | 질감 단계는 최종 해상도로 평가 (형태 단계만 저해상도) |
| 발광 균열을 줄였더니 "강조색 비중" FAIL | 발광이 과노출돼 노랗게 측정 → 강조색 ΔE 밖 | `ref.share_of(glow=True)`: 더 밝고 색상각 ±30° 면 같은 강조색, persona.check 와 맞춤이 같은 함수 사용 |
| 돌 석상 사진인데 "명도 대비 ≥ 25" FAIL | 보스 가독성 규칙이 무채색 사진과 충돌 | 사진 명도 대비가 25 미만이면 사진 ×0.8 을 목표로 (레퍼런스 우선) |
| 무늬 노이즈를 켜도 렌더 차이가 거의 없음 | 노이즈 Fac 이 0.5 근처에 몰림 + 1·2차 색이 비슷 | ColorRamp 0.47–0.53, 대비가 필요하면 secondary 색 확인 |
| 날개 곤충의 날개가 안 보이고 비행 중에도 다리가 땅을 짚음 | 날개폭이 높이 기준이라 다리 폭에 묻힘, fly 가 발을 몸과 같이만 올림 | 곤충 날개폭 = 높이 ×3.6, fly 에서 다리를 몸 쪽으로 모으고 몸을 1.0×높이 띄움 |
