# 애니메이션 & 리깅

## 키프레임
```python
anim.key(obj, "location", {1: (0,0,0), 24: (0,0,2)}, interp="BACK", easing="EASE_OUT")
anim.key(obj, "rotation_euler", {1: (0,0,0), 48: (0,0,90)})        # 도 단위
anim.key(lamp, "data.energy", {1: 0, 10: 800}, interp="CONSTANT")   # 데이터 블록 속성
anim.key(obj, 'pose.bones["head"].rotation_euler', {...})
anim.key(obj, '["dissolve"]', {...})                                  # 커스텀 속성
```
보간: CONSTANT · LINEAR · BEZIER · SINE · QUAD · CUBIC · EXPO · CIRC · BACK(오버슈트) · BOUNCE · ELASTIC
easing: EASE_IN(가속) · EASE_OUT(감속) · EASE_IN_OUT

## 12원칙 대응
| 원칙 | 구현 |
|---|---|
| Squash & Stretch | `anim.bounce(squash=.25)` (부피 보존 스케일) |
| Anticipation | 본동작 반대방향 소량 키 4–6f 선행 |
| Slow in/out | SINE/EASE_IN_OUT |
| Overshoot/Follow-through | BACK·ELASTIC + EASE_OUT, 또는 soft_body/cloth 부속 |
| Arcs | 경로 커브 `follow_path` |
| Secondary | `anim.noise` 미세 흔들림, 머리카락/옷 물리 |

## 루프·절차적 모션
- `anim.loop(id, path)` Cycles 모디파이어 (첫/끝 키 값 동일하게), `offset=True` 누적 (전진 이동)
- `anim.noise(id, path, strength, scale)` 둥실/떨림, `camera_shake`, `flicker`
- `anim.driver(obj, path, "frame*0.1", index=2)` — 간단 수식은 Python 자동실행 없이 평가됨
- `anim.turntable`, `anim.orbit(cam, radius, height, turns, target)`, `anim.follow_path`
- `anim.visibility(obj, {f: bool})` 등장/퇴장, `anim.nla_push(obj)` 액션 레이어링

## 리깅
- `rig.biped(height)` — root/hips/spine/chest/neck/head + shoulder/upper_arm/forearm/hand/thigh/shin/foot (.L/.R), A-pose
- 포즈 규약: 팔·다리 X 회전 **음수 = 앞으로**, shin X **양수 = 무릎 굽힘**
- `rig.skin(mesh, arm, "auto"|"distance"|"envelope")` — 유기체 auto(heat), 하드서피스 distance
- `rig.ik(arm, "shin.L", target_empty, chain=2, pole=…)`
- `rig.pose(arm, frame, rotations={bone:(x,y,z)}, locations={...})` 임의 포즈 키
- `rig.walk_cycle(arm, period=32, stride_deg, knee_deg, arm_swing, forward_speed=m/cycle)`
- 커스텀 스켈레톤: `rig.armature(name, [(bone, head, tail, parent), ...])`

## 셰이프키
`geo.shape_key(obj, "Smile", lambda co: new_co)` → `anim.shape_key_anim(obj, "Smile", {1:0, 12:1})`
