# bforge API 요약

자동 생성 (`scripts/bforge/*.py` 시그니처 + 독스트링 첫 줄). 세부 동작은 소스 참고.

공통 규약
- geo 프리미티브 `**kw` = `coll, loc, rot(도), scale, smooth`
- 색 = `'#RRGGBB'`(sRGB) | linear `(r,g,b)` | 라이트는 K 정수(>1000) 허용
- 회전 인자/키값 = 도(degree). `anim.key` 는 `rotation_euler` 경로면 자동 라디안 변환
- 셰이더 소켓 이름은 4.x 정식명 또는 구버전 별칭(`Subsurface`, `Specular`, `Transmission`, `Coat`, `Sheen`, `Emission`) 모두 허용, 공백은 `_` 로 써도 됨

## `core` — 씬/컬렉션/오브젝트 공통 유틸.

```python
core.scene()
core.reset(fps: int=24, frames: tuple[int, int]=(1, 120))
    # 모든 오브젝트/데이터 제거 후 빈 씬으로 초기화 (factory 독립).
core.set_frames(start: int, end: int, fps: int | None=None)
core.collection(name: str, parent: bpy.types.Collection | None=None)
core.link(obj: bpy.types.Object, coll: bpy.types.Collection | str | None=None)
    # 오브젝트를 컬렉션에 단독 링크 (기존 링크 해제).
core.new_object(name: str, data=None, coll=None, loc: Vec3=(0, 0, 0), rot: Vec3=(0, 0, 0), scale: Vec3 | float=1)
    # rot 은 도(degree) 단위.
core.transform(obj, loc: Vec3 | None=None, rot: Vec3 | None=None, scale: Vec3 | float | None=None)
core.get(name: str)
core.parent(child, parent_obj, keep_transform: bool=True)
core.look_at(obj, target: Vec3 | bpy.types.Object)
    # 오브젝트(-Z 축, 카메라/라이트 기준)가 target 을 바라보도록 회전.
core.apply_transform(obj, location=False, rotation=True, scale=True)
core.shade_smooth(obj, angle: float | None=30.0)
    # 메쉬 스무스 셰이딩. angle 지정 시 해당 각도 이상 엣지는 샤프 유지.
core.select_only(objs: Iterable[bpy.types.Object])
core.bounds(obj)
    # 월드 좌표 AABB (min, max).
core.drop_to_floor(obj, floor_z: float=0.0)
core.hex_color(h: str, alpha: float=1.0)
    # '#RRGGBB' -> 선형(linear) RGBA. 셰이더 입력은 linear 이므로 sRGB 변환 필수.
```

## `geo` — 지오메트리 생성 + 모디파이어 + 셰이프키 + Geometry Nodes.

```python
geo.cube(name='Cube', size: float | Vec3=1.0, **kw)
geo.sphere(name='Sphere', radius=1.0, segments=48, rings=24, ico: int=0, **kw)
    # ico>0 이면 icosphere(subdiv=ico).
geo.cylinder(name='Cylinder', radius=1.0, depth=2.0, segments=32, cap=True, **kw)
geo.cone(name='Cone', r1=1.0, r2=0.0, depth=2.0, segments=32, cap=True, **kw)
geo.plane(name='Plane', size: float | tuple[float, float]=2.0, subdiv: int=0, **kw)
geo.torus(name='Torus', major=1.0, minor=0.25, seg=48, ring=16, **kw)
geo.mesh(name: str, verts: Sequence[Vec3], faces: Sequence[Sequence[int]], edges=(), coll=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=1, smooth=False)
    # 임의 메쉬 (from_pydata).
geo.lathe(name: str, profile: Sequence[tuple[float, float]], segments=48, cap_bottom=True, cap_top=True, **kw)
    # (반지름, 높이) 프로파일을 Z축 회전 -> 꽃병/병/다리/기둥 등.
geo.tube_along(name: str, points: Sequence[Vec3], radii: Sequence[float] | float=0.1, segments=24, cap=True, **kw)
    # 경로 점열을 따라 반지름이 변하는 튜브 (다리/팔/촉수/케이블/나뭇가지).
geo.curve(name: str, points: Sequence[Vec3], bevel=0.0, resolution=12, cyclic=False, kind='BEZIER', coll=None, **kw)
    # 경로 커브 (follow_path 애니메이션/케이블/파이프).
geo.text(name: str, body: str, size=1.0, extrude=0.05, bevel=0.01, align='CENTER', coll=None, **kw)
geo.empty(name: str, display='PLAIN_AXES', size=1.0, coll=None, **kw)
geo.join(objs, name: str | None=None)
    # 여러 메쉬를 첫 오브젝트로 병합 (재질 슬롯 유지). 반환: 병합된 오브젝트.
geo.deform_verts(obj, fn: Callable[[Vector], Vector])
    # 모든 정점에 함수 적용 (로컬 좌표). 노이즈/벤딩/스컬프트성 변형.
geo.mod(obj, kind: str, name: str | None=None, **props)
    # 범용 모디파이어. props 는 RNA 속성 그대로. 예) mod(o,'BEVEL',width=.02,segments=3)
geo.subsurf(obj, levels=2, render=None)
geo.bevel(obj, width=0.02, segments=3, angle=30.0)
geo.solidify(obj, thickness=0.01, offset=1.0)
geo.array(obj, count=5, offset=(1.0, 0, 0), relative=True)
geo.mirror(obj, axis=(True, False, False), bisect=False, clip=True)
geo.boolean(obj, cutter, operation='DIFFERENCE', hide_cutter=True)
geo.displace_noise(obj, strength=0.1, scale=0.5, kind='CLOUDS', detail=2)
    # 프로시저럴 텍스처 기반 변위 (바위/지형/유기체 표면).
geo.apply_mod(obj, name: str)
geo.shape_key(obj, name: str, fn: Callable[[Vector], Vector] | None=None, value=0.0)
    # 셰이프키 추가. fn(local_co)->new_co 로 형태 정의. Basis 자동 생성.
geo.vertex_group(obj, name: str, weight_fn: Callable[[Vector], float])
    # weight_fn(local_co)->0..1 로 정점그룹 생성 (핀/웨이트/파티클 밀도 마스크).
class GN:  # Geometry Nodes 트리 빌더.
    .param(self, name: str, socket_type='NodeSocketFloat', default=None, min=None, max=None)
    .node(self, bl_idname: str, **inputs)
    .set(node, name: str, value)
    .out(node, name: str)
    .link(self, a, a_sock, b, b_sock)
    .attach(self, obj, name: str | None=None, **params)
geo.scatter(target, instance, density=10.0, scale=(0.8, 1.2), seed=0, align_normal=True, random_rot_z=True, density_vgroup: str | None=None)
    # target 표면에 instance(오브젝트/컬렉션) 를 GN 으로 산포 (풀/돌/나무/잔해).
```

## `mat` — 셰이더/재질.

```python
mat.rgba(c: Color)
class Shader:  # 머티리얼 노드 빌더.
    .node(self, bl_idname: str, loc=None, **inputs)
    .link(self, a, a_sock, b, b_sock)
    .bsdf(self, base: Color=(0.8, 0.8, 0.8), roughness=0.5, metallic=0.0, **extra)
    .ramp(self, stops: list[tuple[float, Color]], interpolation='LINEAR')
    .math(self, op: str, a=None, b=None, clamp=False)
    .coords(self, kind='Object', scale=(1, 1, 1), rotation=(0, 0, 0))
    .bump(self, height_node, height_sock='Fac', strength=0.2, distance=0.02, target=None)
    .output(self, shader_node, sock: str | int=0, volume=None, displacement=None)
    .transparent(self, blended=False)
mat.assign(obj, *mats, slot: int | None=None)
    # 재질 할당. 여러 개면 슬롯 순서대로 추가.
mat.assign_by_faces(obj, mat, predicate)
    # predicate(polygon)->bool 인 면에만 mat 적용 (슬롯 자동 추가).
mat.principled(name: str, base: Color=(0.8, 0.8, 0.8), roughness=0.5, metallic=0.0, **extra)
mat.plastic(name='Plastic', color: Color='#d03030', roughness=0.35)
mat.rubber(name='Rubber', color: Color='#202020')
mat.ceramic(name='Ceramic', color: Color='#f0ece4')
mat.metal(name='Metal', kind='steel', roughness=0.25, brushed=False)
mat.glass(name='Glass', color: Color=(1, 1, 1), roughness=0.0, ior=1.45)
mat.water(name='Water', color: Color='#cfe8ff', ripple=0.15)
mat.emission(name='Emission', color: Color=(1, 0.5, 0.1), strength=10.0)
mat.skin(name='Skin', tone: Color='#e0ac8f', sss=0.25, roughness=0.45, pores=0.05)
    # SSS 피부. tone 은 피부 기본색, pores 는 미세 요철 강도.
mat.stocking(name='Stocking', color: Color='#14110f', denier: float=20, sheen=0.6, pattern='plain', pattern_scale=40.0, gloss=0.35, edge_power=2.2, dynamic=False, nominal_stretch=2.2, stretch_gamma=0.8, edge_width=0.003, course_density=400.0, run_width=0.0018)
    # 스타킹/타이츠 (반투명 나일론·망사·리브) + 늘어남/찢어짐 반응.
mat.latex(name='Latex', color: Color='#0a0a0a', gloss=0.95)
    # 라텍스/에나멜/PVC: 강한 클리어코트 + 낮은 러프니스.
mat.satin(name='Satin', color: Color='#8a1030')
    # 새틴/실크: 이방성 반사 + 쉰.
mat.velvet(name='Velvet', color: Color='#3a0820')
mat.fabric(name='Fabric', color: Color='#556677', weave_scale=200.0, roughness=0.85)
    # 면/데님/울 등 일반 직물: 직조 범프 + 약한 쉰.
mat.leather(name='Leather', color: Color='#4a2a18')
mat.toon(name='Toon', color: Color='#ff6688', steps=3, shadow: Color | None=None)
    # 셀 셰이딩 (EEVEE 전용: Shader to RGB). Cycles 에선 diffuse 로 보임.
mat.outline(obj, thickness=0.01, color: Color=(0, 0, 0))
    # 잉크 외곽선: 반전 헐(solidify flip) + 백페이스 컬링.
mat.wood(name='Wood', light: Color='#c89a64', dark: Color='#6b4226', ring_scale=4.0)
mat.marble(name='Marble', base: Color='#efefea', vein: Color='#3d3d42')
mat.rust(name='Rust', metal_kind='steel', rust_color: Color='#7a3a16', amount=0.5)
    # 녹슨 금속: 노이즈 마스크로 금속/녹 혼합 (metallic·roughness 동시 변화).
mat.concrete(name='Concrete', color: Color='#8c8a85')
mat.ground(name='Ground', a: Color='#4f3b2a', b: Color='#5f6b3a', scale=3.0)
    # 흙/잔디 혼합 지면.
mat.image(name: str, color_path: str, normal_path: str | None=None, roughness_path: str | None=None, roughness=0.5)
    # 이미지 텍스처 PBR (UV 필요).
```

## `nodes` — 노드 수식 빌더 — 셰이더/Geometry Nodes 공용.

```python
class E:  # 노드 출력 소켓 래퍼.
    .is_vec(self)
    .x(self)
    .y(self)
    .z(self)
    .length(self)
    .normalize(self)
    .dot(self, o)
    .cross(self, o)
    .abs(self)
    .sqrt(self)
    .sin(self)
    .cos(self)
    .exp(self)
    .fract(self)
    .floor(self)
    .clamp(self, lo=0.0, hi=1.0)
    .min(self, o)
    .max(self, o)
class NodeExpr:  # 
    .new(self, bl_idname: str, **props)
    .out(self, node, name: str | int=0)
    .feed(self, sock, v)
    .link(self, v, node, name: str | int)
    .vec_of(self, v)
    .math(self, op: str, a, b=None, c=None, clamp=False)
    .vmath(self, op: str, a, b=None, out: int=0)
    .vec(self, x, y, z)
    .value(self, v: float)
    .map_range(self, v, a0, a1, b0=0.0, b1=1.0, mode='LINEAR', clamp=True)
    .smoothstep(self, e0, e1, v)
    .mix(self, a, b, t)
    .noise(self, vector=None, scale=5.0, detail=2.0, roughness=0.5, w=None, dims='3D')
    .blackbody(self, kelvin)
```

## `anim` — 애니메이션: 키프레임, 보간, F-Curve 모디파이어(루프/노이즈), 경로, 드라이버, 프리셋 모션.

```python
anim.key(obj, path: str, frames: Mapping[int, Any], interp: str='BEZIER', easing: str='AUTO', index: int=-1, degrees: bool | None=None)
    # frame→값 딕셔너리로 키프레임 일괄 설정.
anim.set_interp(id_data, interp='BEZIER', easing='AUTO', path_filter: str | None=None)
    # path_filter: id_data 기준 전체 data_path (예: 'location', 'pose.bones["hips"].location').
anim.loop(id_data, path_filter: str | None=None, offset: bool=False)
    # F-Curve Cycles 모디파이어 → 무한 루프 (걷기/회전/깜빡임). offset=True 면 누적 반복.
anim.noise(id_data, path: str, strength=0.1, scale=10.0, index: int=-1, phase=0.0)
    # Noise 모디파이어 (카메라 흔들림, 조명 깜빡임, 둥실거림). 키가 없으면 현재값으로 키 생성.
anim.turntable(obj, start=1, end=None, turns=1.0, axis='Z')
anim.bounce(obj, height=2.0, period=24, start=1, cycles: int | None=None, squash=0.25, ground_z: float | None=None)
    # 스쿼시&스트레치 바운스 (애니메이션 12원칙). cycles=None 이면 무한 루프.
anim.follow_path(obj, path_curve, start=1, end=None, follow=True, axis='FORWARD_Y', up='UP_Z')
    # 경로 따라 이동 (Follow Path 제약 + offset_factor 키).
anim.track_to(obj, target, up='UP_Y')
anim.orbit(obj, center: Vec3=(0, 0, 0), radius=6.0, height=2.0, start=1, end=None, turns=1.0, target=None)
    # 오브젝트(주로 카메라)를 center 주위로 공전. target 지정 시 Track To.
anim.driver(obj, path: str, expr: str, variables: Mapping[str, tuple] | None=None, index: int=-1)
    # 드라이버. variables={'t':('SINGLE_PROP', target_obj, 'location.z')}.
anim.shape_key_anim(obj, name: str, frames: Mapping[int, float], interp='BEZIER')
anim.visibility(obj, frames: Mapping[int, bool])
    # 등장/퇴장 (hide_render + hide_viewport 동시).
anim.flicker(light_obj, base=None, amount=0.5, speed=4.0)
    # 광원 깜빡임 (횃불/형광등/공포 연출).
anim.camera_shake(cam, strength=0.03, speed=6.0)
anim.nla_push(obj, track_name: str | None=None)
    # 현재 액션을 NLA 스트립으로 푸시 (여러 동작 레이어링/블렌딩).
```

## `motion` — 생체역학 기반 캐릭터 모션 엔진 (rig.biped 리그 전용, IK 다리 자동 구성).

```python
motion.setup_leg_ik(arm)
    # foot_ctrl.L/R (IK 타깃·발 회전), knee_pole.L/R 본 추가 + IK 구성 + pole 각 자동 보정.
motion.gait_params(speed: float, leg: float, mode: str='auto')
motion.gait(arm, speed=1.4, start=1, end: int | None=None, mode='auto', in_place=False, direction_deg=0.0, step_width=None, arm_swing=None, lean=None, clearance=None, heel_strike=None, toe_off=None)
    # 걷기/달리기. speed m/s (걷기 1.0~1.8, 조깅 2.5~3.5, 전력질주 6~9).
motion.verify_feet(arm, start=None, end=None)
    # 평가된 포즈 기준 검증: IK 도달 오차(발목↔타깃)와 접지 중 발 미끄러짐.
motion.idle(arm, start=1, end=None, breath_hz=0.25, sway_hz=0.08, seed=0)
    # 서 있기: 호흡(흉곽 팽창·어깨 상승), 체중 이동, 머리 미세 움직임.
motion.jump(arm, height=0.5, start=1, forward=0.0, crouch=0.18)
    # 제자리/전방 점프. 체공은 실제 탄도 (v0=√(2gh), t_air=2v0/g).
```

## `light` — 조명/월드: 개별 라이트, 3점 조명, 스카이, HDRI, 볼류메트릭 포그, 무드 프리셋.

```python
light.kelvin(k: float)
    # 색온도(K) → linear RGB (Tanner Helland 근사 후 sRGB→linear).
light.add(kind: str, name: str, loc: Vec3, power: float, color=(1, 1, 1), target=None, size: float=1.0, spot_deg: float=45, blend=0.2, shadow_soft=None, coll=None)
    # kind: POINT|SUN|SPOT|AREA. power: W (SUN 은 strength). color: rgb/hex/K(int>1000).
light.point(name='Point', loc=(0, 0, 3), power=500, **kw)
light.spot(name='Spot', loc=(0, -3, 4), power=1000, target=(0, 0, 0), **kw)
light.area(name='Area', loc=(0, -3, 3), power=300, target=(0, 0, 0), **kw)
light.sun(name='Sun', elevation=45.0, azimuth=135.0, strength=3.0, color=5500, **kw)
light.three_point(target=(0, 0, 1), distance=4.0, key_power=600, ratio=3.0, warm=4500, cool=7500, coll=None)
    # Key(45°, 따뜻) / Fill(반대편, key/ratio, 차가움) / Rim(후면 역광).
light.world_color(color=(0.05, 0.05, 0.06), strength=1.0)
light.sky(sun_elevation=30.0, sun_rotation=135.0, strength=0.3, air=1.0, dust=1.0, with_sun_lamp=True)
    # 물리 기반 하늘 (Nishita/Multiple Scattering). 태양 램프 동기화.
light.hdri(path: str, strength=1.0, rotation=0.0)
light.world_fog(density=0.02, color=(0.8, 0.85, 0.9), anisotropy=0.3)
    # 월드 전체 볼류메트릭 (빛줄기/god rays). 월드 표면 노드는 유지.
light.mood(preset: str, target=(0, 0, 1))
    # 무드 프리셋: studio | golden_hour | night | horror | neon | overcast.
```

## `fx` — 이펙트: Mantaflow 불/연기, 파티클(불꽃·비·눈·먼지), 포스필드, 폭발, 바다,

```python
fx.fire_smoke(emitter, kind='FIRE', resolution=64, domain_pad=(2.0, 2.0, 4.0), cache_dir: str | None=None, fuel=1.0, smoke_color=(0.3, 0.3, 0.3), flame_strength=2.0, noise_upres=0, vorticity=0.2, dissolve: int=0, cache_type='REPLAY')
    # emitter 메쉬에서 불/연기 발생. 도메인 자동 생성 및 볼륨 셰이더 연결.
fx.bake_fluid(domain)
    # cache_type='ALL' 도메인을 디스크에 베이크 (최종 렌더 전).
fx.mantaflow_available()
    # Mantaflow 동작 여부 (pip bpy 일부 빌드는 내부 바인딩이 깨져 있음). 1프레임 시험 계산.
fx.fire_volume(name='Fire', loc: Vec3=(0, 0, 0), radius=0.35, height=1.2, speed=0.06, strength=25.0, turbulence=2.5, smoke=0.15, colors=None)
    # 셰이더 기반 볼류메트릭 불꽃 (시뮬레이션/베이크 불필요, Cycles·EEVEE 공용).
fx.particles(emitter, count=500, frames: tuple[int, int] | None=None, lifetime=50, velocity=1.0, velocity_vec: Vec3=(0, 0, 0), random_vel=0.2, gravity=1.0, instance=None, size=0.05, size_random=0.5, emit_from='FACE', brownian=0.0, drag=0.0, align_velocity=False, show_emitter=False, seed=0, name='Particles')
    # 범용 파티클 시스템. instance(오브젝트)를 지정하면 그 형태로 렌더.
fx.sparks(emitter, count=400, color=(1.0, 0.45, 0.08), strength=40, speed=6.0, gravity=1.0, **kw)
    # 용접/모닥불/충돌 불티. 모션블러 함께 켜면 꼬리 생김(render.motion_blur).
fx.rain(area_obj, count=6000, speed=12.0, drop_len=0.12, **kw)
    # area_obj: 하늘 위쪽의 평면 (아래로 방출).
fx.snow(area_obj, count=3000, fall_speed=0.6, **kw)
fx.dust(volume_obj, count=800, glow=0.0, **kw)
    # 공기 중 떠다니는 먼지 (빛줄기와 함께 쓰면 효과적). volume_obj 내부에서 방출.
fx.force_field(kind='WIND', strength=1.0, loc: Vec3=(0, 0, 0), rot: Vec3=(0, 0, 0), noise=0.0, flow=0.0, name: str | None=None)
    # WIND|TURBULENCE|VORTEX|FORCE|HARMONIC|DRAG 등. 파티클·천·연기에 모두 작용.
fx.explode(obj, pieces=200, start=10, duration=40, velocity=3.0, gravity=1.0)
    # 메쉬를 조각내 폭발 (Particle + Explode 모디파이어).
fx.ocean(size=50.0, resolution=12, wave_scale=1.5, choppiness=1.0, wind=10.0, frames=None, foam=True, name='Ocean')
    # Ocean 모디파이어 바다 + 시간 애니메이션 + 거품 속성.
fx.lightning(start: Vec3, end: Vec3, segments=24, jitter=0.25, branches=3, color=(0.6, 0.7, 1.0), strength=80, flash_frames: tuple[int, ...]=(), seed=7, name='Lightning')
    # 지그재그 번개 커브 + 발광 + 지정 프레임에서 번쩍임.
fx.dissolve(obj, start=1, end=60, edge_color=(1.0, 0.35, 0.05), edge_width=0.05, edge_strength=30, noise_scale=4.0)
    # 기존 재질 위에 디졸브(타며 사라짐) 래핑. 모든 슬롯에 적용.
fx.hologram(name='Hologram', color=(0.1, 0.8, 1.0), strength=4.0, scan_lines=120.0, alpha=0.35)
    # 프레넬 발광 + 스캔라인 + 반투명. Time 은 드라이버로 흐름.
fx.bloom(threshold=0.8, size=6, strength=1.0, kind='Bloom')
    # 글로우/블룸. kind: Bloom | Fog Glow | Streaks | Ghosts | Simple Star | Sun Beams.
fx.vignette(strength=0.4, softness=0.3)
```

## `fire` — 연소 과학 기반 불: 연료 화학·불꽃 반응 색·화염 높이·맥동·바람 기울기·확산(산불/번짐).

```python
fire.flame_height(Q_kw: float, D: float)
fire.puff_hz(D: float)
fire.wind_tilt(U: float, D: float)
    # 화염 기울기 (rad).
fire.scene_wind()
    # wind.setup() 이 저장한 씬 바람 (방향 단위벡터, 속도 m/s). 없으면 무풍.
fire.flame(name='Flame', loc: Vec3=(0, 0, 0), diameter=0.5, fuel='wood', Q_kw: float | None=None, additive: str | None=None, additive_amount=0.7, wind: Vec3 | str | None='scene', strength=1.0, light=True, smoke=1.0)
    # 과학 기반 화염 (볼륨 + 동기화 광원).
fire.fps_to_frames(hz: float)
fire.compute_spread(obj, ignition: Sequence[Vec3], fuel='grass', moisture=0.06, wind: Vec3 | str | None='scene', C=0.6, B=1.4, time_scale=1.0, start_frame=1)
    # 정점별 점화 시각(ignite_t, 초) 계산 → 메쉬 속성 저장.
fire.spread(surface, ignition: Sequence[Vec3], fuel='grass', moisture=0.06, wind: Vec3 | str | None='scene', time_scale=20.0, start_frame=1, flame_scale=1.0, voxel=0.06, char=True, light=True, smoke=True)
    # 표면 화재 확산: 점화 시각 계산 → 연소 상태 GN → 화염/연기 볼륨 전선 → 탄화 셰이더 → 추적 광원.
```

## `water` — 물: 파동 방정식 시뮬(GN Simulation Zone) · 흐름(flow map) · 깊이 흡수 · Mantaflow 액체.

```python
water.phase_speed(wavelength: float, depth: float=10.0)
    # 중력-모세관파 위상속도 (m/s).
water.ripple_surface(name='Water', size=(4.0, 4.0), resolution=0.02, loc: Vec3=(0, 0, 0), wavelength=0.08, depth=1.0, damping=0.6, boundary='absorb', sponge=0.25, objects: bpy.types.Collection | None=None, object_strength=1.0, rain_mm_h: float=0.0, drop_impulse=0.6, events: Sequence[tuple]=(), restore=0.5, amplitude_scale=1.0, material=True)
    # 파동 시뮬레이션 수면. resolution = 격자 간격(m).
water.kelvin_wake(surface, boat, speed: float | None=None, forward='-Y', amplitude=0.012, start_frame: int | None=None, foam_width=0.04, name='KelvinWake')
    # 선박 항적(켈빈 파형) — 깊은 물 분산 ω²=gk 의 정위상(stationary-phase) 해를 닫힌 형태로 계산.
water.flow_material(name='River', direction_deg=0.0, speed=0.8, color: str | tuple='#2f6f73', ripple_scale=6.0, ripple_strength=0.25, foam_attr: str | None='obstacle_d', foam_radius=0.25, cycle_s=1.6)
    # 흐르는 물 셰이더 (2-위상 flow-map 이류).
water.flow_obstacles(surface, obstacles: bpy.types.Collection, direction_deg=0.0, trail=2.0, name='obstacle_d')
    # 수면 정점 → 장애물까지 거리(하류 방향으로 늘린 타원 거리) 속성. 거품 꼬리 생성용.
water.deep_material(name='Water', shallow: str | tuple='#9fd8d0', deep: str | tuple='#0b3a4a', absorption=0.6, roughness=0.02, caustics=True, foam_attr: str | None='wake')
    # 굴절(IOR 1.333) + Beer–Lambert 흡수 볼륨. 닫힌 메쉬면 깊이에 따라 색이 짙어짐.
water.enable_caustics(water_obj, receivers: Sequence=(), lights: Sequence=())
    # Cycles MNEE 커스틱 (수면 아래 일렁이는 빛무늬).
water.ocean_material(name='OceanWater', color='#1d4f63', foam_attr='foam')
    # 바다: 굴절/반사 수면 + Ocean 모디파이어 거품 속성(백파·쇄파) → 흰 거품 (풍속에 따라 증가).
water.liquid(domain_size=(4, 2, 2), domain_loc: Vec3=(0, 0, 1), inflow=None, inflow_velocity: Vec3=(2, 0, 0), initial=None, obstacles: Sequence=(), resolution=96, spray=True, foam=True, bubbles=False, cache_dir: str | None=None, viscosity: float | None=None)
    # Mantaflow FLIP 액체. inflow(연속 유입 메쉬) / initial(초기 물 덩어리 메쉬) / obstacles(장애물).
```

## `wind` — 씬 전역 바람: 풍속(m/s)·풍향(기상 관례: 불어오는 방향)·돌풍·난류를 한 번 정의하면

```python
wind.beaufort(n: int)
wind.direction_vector(from_deg: float)
    # 기상 관례: from_deg 는 바람이 '불어오는' 방위 (0=북(+Y)에서, 90=동(+X)에서). 반환은 '불어가는' 방향.
wind.setup(speed=6.0, from_deg=270.0, gust=0.3, gust_period=4.0, turbulence=0.25, height=10.0, name='Wind')
    # 전역 바람 생성. 반환: wind empty 오브젝트. scene['bforge_wind'] 에 파라미터 저장.
wind.get()
wind.apply_ocean(ocean_obj, fetch_km: float | None=None)
    # Ocean 모디파이어를 바람에 맞춤 (JONSWAP, 풍속, 풍향, 파고/쵸피니스/거품).
wind.apply_particles(psys, fall_speed: float | None=None)
    # 빗방울/눈/먼지 파티클에 수평 풍속 이류 추가 (기존 낙하 속도 유지).
wind.sway(obj, stiffness=1.0, natural_hz=0.8, damping=0.15, height: float | None=None, seed=0)
    # 식생/깃대/전선 흔들림 (GN). stiffness 클수록 덜 휨 (풀 0.2, 관목 1, 나무 3~6, 기둥 20).
wind.flag(name='Flag', pole_loc=(0, 0, 0), pole_h=4.0, size=(1.5, 1.0), res=30, material=None)
    # 깃대 + 천 깃발 (바람 방향/세기 시각화). 반환 (pole, flag).
```

## `phys` — 물리: 천(Cloth)·탄성체(Soft Body)·강체(Rigid Body)·충돌, 밀착 의상 피팅, 베이크.

```python
phys.cloth(obj, preset='cotton', pin_group: str | None=None, quality=8, self_collision=False, pressure: float | None=None, frames: tuple[int, int] | None=None, **override)
    # 천 시뮬레이션. pressure 지정 시 풍선/쿠션처럼 내부 압력 (닫힌 메쉬).
phys.soft_body(obj, stiffness=0.5, damping=0.5, mass=1.0, goal: float | None=None, goal_group: str | None=None, frames=None)
    # 젤리/살/탄성 오브젝트. goal=1 이면 원형 유지, 0 이면 완전 흐물.
phys.collision(obj, thickness=0.005, friction=5.0, damping=0.1)
phys.rigid_body(obj, kind='ACTIVE', mass=1.0, friction=0.5, bounce=0.3, shape='CONVEX_HULL', animated=False)
    # kind ACTIVE|PASSIVE, shape BOX|SPHERE|CAPSULE|CYLINDER|CONE|CONVEX_HULL|MESH.
phys.launch(obj, velocity=(3.0, 0, 0), start: int | None=None, frames=4)
    # 강체에 초기 속도 부여 (Blender 엔 초기속도 옵션이 없어 kinematic 구간으로 밀어준 뒤 해제).
phys.fit_garment(garment, body, offset=0.002, smooth=5)
    # 시뮬 없이 몸에 밀착 (스타킹/타이츠/전신수트/스킨수트).
phys.bake(start: int | None=None, end: int | None=None)
    # 프레임을 순차 진행하며 Cloth/SoftBody/RigidBody 캐시 계산 (헤드리스 안전).
phys.bake_to_disk()
    # 모든 point cache 를 디스크 베이크 (.blend 저장 위치 기준 blendcache_*). 저장 후 호출.
```

## `garment` — 의상 물리 디테일: 원단 늘어남(stretch) 측정 · 찢어짐(tear) · 올 나감(run/ladder).

```python
garment.set_rest(obj, rest_fn)
    # rest_fn(local_co: Vector) -> Vector 로 휴지 형상 지정 (속성 rest_pos).
garment.rest_tube(obj, ratio_bottom=0.65, ratio_top=0.55, length_ratio=0.85, axis='Z', bins=48)
    # 튜브형 의상(스타킹/타이츠/소매)의 착용 전 형태.
garment.stretch_fx(obj, name='StretchFX')
    # 면적 연신비 `stretch` (POINT) 계산 + tear/run 기본값(1.0) 초기화. 변형 모디파이어들 '뒤'에 호출.
garment.tear(obj, at: Sequence[float], frame: int, radius=0.02, recoil_tau=0.12, aspect=1.6, run_length=0.2, run_speed=1.5, run_width=0.0018, down_bias=0.8, wale=(0, 0, 1), edge_noise=0.35, curl=0.0015, delete=True, seed=0, name: str | None=None)
    # 찢어짐 + 올 나감 (여러 번 호출 시 누적, 각자 시작 프레임).
garment.stretch_stats(obj, frame: int | None=None)
    # 현재(또는 지정) 프레임의 stretch 통계 — 검증용.
```

## `rig` — 리깅: 아마추어 생성, 휴머노이드 스켈레톤, 스키닝(자동/거리 기반), IK, 포즈 키, 걷기 사이클.

```python
rig.armature(name: str, bones: Sequence[BoneSpec], loc: Vec3=(0, 0, 0), coll=None, display='OCTAHEDRAL', in_front=True)
rig.biped(name='Rig', height=1.8, loc: Vec3=(0, 0, 0))
    # 표준 휴머노이드 스켈레톤 (.L/.R 대칭, Z-up, -Y 정면, A-pose).
rig.skin(mesh_obj, arm_obj, method='auto')
    # 메쉬를 아마추어에 바인딩.
rig.ik(arm_obj, bone: str, target, chain=2, pole=None, pole_angle=-90.0)
    # IK 제약. target/pole 은 오브젝트(Empty 권장).
rig.pose(arm_obj, frame: int, rotations: Mapping[str, Vec3] | None=None, locations: Mapping[str, Vec3] | None=None, interp='BEZIER')
    # 한 프레임의 포즈 키. rotations={bone:(x,y,z) 도}.
rig.walk_cycle(arm_obj, period=24, start=1, stride_deg=28.0, knee_deg=45.0, arm_swing=20.0, bob=0.03, forward_speed: float | None=None)
    # biped() 리그 전용 걷기 사이클 (루프). forward_speed(m/cycle) 지정 시 전진 이동 추가.
```

## `render` — 카메라/렌더 설정/출력.

```python
render.camera(name='Camera', loc: Vec3=(7, -7, 5), target: Vec3 | bpy.types.Object=(0, 0, 1), lens=50.0, dof_target=None, fstop=2.8, ortho_scale: float | None=None, active=True, track=False)
    # 카메라 생성. track=True 면 Track To 제약으로 target 을 계속 주시(애니메이션용).
render.frame_objects(cam, objs, margin=1.15)
    # 오브젝트들이 화면에 꽉 차도록 카메라 거리 자동 조정 (방향 유지).
render.setup(engine='CYCLES', samples=128, res=(1920, 1080), pct=100, denoise=True, fps: int | None=None, view='AgX', look: str | None=None, exposure=0.0, transparent=False, motion_blur=False, device='AUTO')
    # engine: CYCLES | EEVEE | WORKBENCH. view: AgX|Filmic|Standard. look 예: 'AgX - Punchy'.
render.still(path: str, frame: int | None=None)
render.animation(path_prefix: str, video=False, start: int | None=None, end: int | None=None, step: int=1)
    # 애니메이션 렌더. video=True 면 MP4(H.264), 아니면 PNG 시퀀스.
render.save(path: str)
render.export(path: str, selection: list | None=None, apply_modifiers=True, animation=True)
    # 확장자로 포맷 결정: .glb/.gltf/.fbx/.obj/.usd(c/z)/.abc/.stl
```

## `unity` — Unity 연동 익스포트.

```python
unity.humanoid_names(arm)
    # 본 이름 변경 (연결된 정점 그룹·제약 서브타깃은 Blender 가 자동 갱신).
unity.prepare(obj, lods=(1.0, 0.5, 0.2), collider: str | None='convex', root_name: str | None=None)
    # obj → Root(Empty){ name_LOD0, name_LOD1, ..., name_Collider }.
unity.export(path: str, objects=None, animation=True, apply_modifiers=True, humanoid: bool | None=None, rig_mode='baked')
    # Unity 용 FBX. objects=None 이면 씬 전체. Hips 본이 있으면 <name>_Humanoid.fbx (반환값이 실제 경로).
    # baked: 복제본에 축 변환을 구워 루트 회전 0·정면 +Z. 모디파이어(GN 등)는 축 변환 전 REST 포즈로 굽고,
    #        본 부모 메쉬의 parent inverse 보존, IK→FK 굽기 + 오브젝트 이동을 Hips 로 옮겨 루트 모션 보존.
unity.bake_variant(src, frame: int, name: str | None=None, armature=None, materials=None)
    # src 의 frame 상태(찢어짐 등)를 REST 포즈로 구운 스킨드 정적 메쉬 <src>_Torn (웨이트·Armature·부모 유지).
unity.bake_textures(objs, out_dir: str, size=1024, margin=8, assign=True) -> dict
    # 재질을 텍스처로 굽기 (UV 없으면 smart project): <obj>_albedo/normal(탄젠트)/ms(R=metal, A=smooth)/emission(색×세기/10).
    # assign=True 면 <obj>_Baked 재질로 교체 (material["bforge_tex"] → 매니페스트 → BforgeKit 이 URP/Built-in 재질 구성).
unity.export(..., ) 클립: 아마추어에 creature 클립(arm["bforge_clips"]) 이 2개 이상이면 클립별 NLA 스트립 → FBX 테이크,
    파일명 <name>_Generic.fbx (Hips 없음) — 루트모션 노드 = 'root' 본 (+Z 를 향해야 Unity 축과 일치).
unity.install_editor_script(unity_project: str)
    # <project>/Assets/Editor/BforgeImportPostprocessor.cs 설치.
```

## `unity_kit` — Unity 실사용 키트 (매니페스트 + 프리팹 빌드·검증).

```python
unity_kit.write_manifest(fbx_path: str, armature, extra: dict | None=None) -> str
    # <stem>.bforge.json: 재질(PBR 근사)·천(고정 그룹)·숨김 메쉬·바람(Unity 축)·extra(tear/expected/cloth_colliders).
unity_kit.install_kit(unity_project: str, fbx: str | None=None) -> dict
    # Assets/Bforge/{Runtime,Editor} 스크립트 + Assets/Editor/BforgeImportPostprocessor.cs + FBX·매니페스트 복사.
    # 이후 배치: -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildAndValidate -bforgeFbx <Assets 경로> (SKILL.md §5-1)
```

unity_kit.install_terrain(unity_project: str, terrain_manifest: str) -> dict
    # terrain.export_unity 산출물 → Assets/Bforge/Terrains/<name>/src. 반환 ['assets_manifest'] 를 BatchBuildTerrain 에 전달.
    # 매니페스트 v2(write_manifest): rig(humanoid|generic)·root_bone·clips[{name,seconds,loop,speed_mps,windup_s,hit_frame}].

## `ref` — 레퍼런스 사진 ↔ 렌더 정량 비교 (팔레트·실루엣).

```python
ref.analyze(path, k=5) -> dict      # palette[{hex,share,lab}] (Lab k-means, 배경 제외)·aspect·coverage·profile(64행 폭)·bbox
    # + texture{detail(미세 세부 L*), edge(윤곽선 밀도), pattern(미세/거친 비)}·value_contrast·_layout(4×4 격자 Lab)
    #   질감 반지름 = 외곽 박스 긴 변/64 → 해상도·거리 무관
ref.snapshot(objs, path, view="front"|"side"|"left"|"back"|"three_quarter"|"top", res=512, samples=16, lighting="flat", frame=None)
    # 정사영·투명 배경 렌더 (씬 설정 복원). lighting="flat" = 조명 영향 최소(색 비교용).
ref.compare(ref, cand, diff_path=None, thresh=None) -> dict
    # metrics{palette_de, iou(좌우 반전 허용), profile_err, aspect_err, layout_de, detail_err, edge_err, pattern_err}
    #   ·pass·all_pass·score(0~1: 팔레트 .25 IoU .3 프로파일 .15 종횡비 .1 색 배치 .1 질감 .1)·hints(한국어 수정 힌트: 칸별 색, 질감, 무늬 크기).
    # 기본 기준: ΔE ≤ 12, IoU ≥ 0.75, profile ≤ 0.08, aspect ≤ 0.10, layout ≤ 18, detail ≤ 0.6, edge ≤ 0.12, pattern ≤ 0.6.
    # diff 이미지: 노랑=겹침, 빨강=사진만, 초록=렌더만.
ref.color_share(path, hex, de=18, glow=False) -> float   # 그 색으로 보이는 전경 비율. glow=True: 발광 과노출(더 밝고 색상각 ±30°)도 포함
ref.share_of(lab_pixels, hex, de=18, glow=False)
ref.color_gains(ref, cand, targets: list[hex]) -> {hex: {gain:(r,g,b), render, de}}   # 재질 색에 곱할 선형 배율
ref.load(path) / ref.save(path, rgb) / ref.lab(rgb) / ref.mask(img) / ref.public(d)
```

## `persona` — 페르소나 → 측정 가능한 디자인 스펙 + 검사.

```python
persona.design(p: dict, reference: dict | None=None) -> spec
    # p: name, kind(boss|elite|minion), body(별칭: quadruped dragon spider insect wasp serpent wyrm gargoyle ogre …), wings(bool),
    #    tail(bool, 이족 꼬리), story, story_effects{froude, windup, scale, traits, emissive, wings, why},
    #    role(brute|skirmisher|caster|tank|...), element(fire|ice|poison|
    #    shadow|holy|earth|...), traits[...], scale(플레이어 1.8 m 배수), habitat(volcano|tundra|swamp|desert|forest|ruins|...).
    # spec: shape(circle|square|triangle), palette[primary/secondary/accent(emissive)], rules[근거 문장],
    #       clips{idle,move{speed_mps},attack{windup_s,recover_s},roar,hit,death}, targets{height_m, silhouette, accent_share,
    #       value_contrast}, terrain{palette, relief_m, vegetation_per_100m2, roughness, arena_radius_m}.
    # reference(ref.analyze) 를 주면 팔레트·실루엣·강조색 비중·(저대비 사진이면) 명도 대비 목표는 사진 값 우선 ("레퍼런스 우선" 기록).
    # spec["rig"] = {kind, wings, legs, wingspan, shoulder_h|hip_h|body_h+leg_span|radius+length} — 다리 길이 = Froude 길이.
    # story(자유 서술) → persona.parse_story 키워드 효과 (STORY_CUES 표) — spec["story"]{effects, cues}, 규칙에 근거 기록.
    # move.speed_mps = √(Fr·g·L): Fr = ROLE_FROUDE[role] × story, L = 키 × LEG_OF_HEIGHT[body]; clips.move.froude = 허용 범위.
persona.parse_story(text) -> (effects{froude, windup, scale, traits, emissive, wings}, why[])   # why 끝에 '미해석: 문장'
persona.story_report(text) -> {matched[(문장, 근거)], unmatched[문장]}    # unmatched → Claude 가 story_effects 로 지정
persona.apply_effects(effects, story_effects, why)   # EFFECT_RANGE(froude 0.3–3, windup 0.6–1.6, scale 0.5–2)로 자름
persona.check(spec, objs=None, snapshot=None, clips=None, terrain=None) -> {rows[{check,pass,detail}], all_pass, failed}
    # clips.move 에 leg_m(creature.gait 기록)이 있으면 "보행 Froude" 검사 (걸음 주기 표시).
persona.table(rep) -> str          # 마크다운 표
```

## `creature` — 사족·괴물 이족·거미/곤충·뱀 (+ 모든 체형 날개) 리그 + 접지 이동 + 보스 액션 클립 + 사진 자동 맞춤.

```python
creature.quadruped(name, shoulder_h=1.4, body_len=1.8, width=0.7, neck_len=0.7, head_len=0.55, tail_len=1.4,
                   tail_segments=4, loc=(0,0,0), wingspan=0.0) -> arm
    # 본: root(+Z) pelvis spine chest neck1 neck2 head jaw tail1..n, 다리 4개(thigh/shin/foot, upperarm/forearm/hand).
    # wingspan>0: wing1·2·3.L/.R (휴지 = 편 상태). 지상 클립은 날개를 접고, all_clips 가 'fly'(제자리 호버링, 날갯짓 2.2/√폭 Hz) 추가.
creature.biped(name, hip_h=1.0, torso=None, width=1.0, arm_len=None, neck_len=None, head_len=None, tail_len=0, loc, wingspan=0) -> arm
    # 괴물형 이족 (Generic): root pelvis spine chest neck1 head jaw, 팔 upperarm/forearm/hand(FK), 다리 thigh/shin/foot(IK, 무릎 앞), tail.
    # 보행 = 좌우 반대 위상 듀티 0.62 + 반대쪽 팔 흔들기. 공격 = 두 팔 내려찍기, 포효 = 팔 벌리기, 사망 = 무릎 꿇고 쓰러짐.
    # 사람 캐릭터(Unity Humanoid)는 rig.biped + motion 을 쓴다.
creature.arachnid(name, body_h=0.7, body_len=1.2, leg_span=3.0, legs=8|6, loc, wingspan=0) -> arm
    # 본: root pelvis(두흉부) head jaw tail1·2(복부), 다리 L1..Ln/R1..Rn = femur/tibia/tarsus.<다리> (무릎 위).
    # 보행 = 교대 군 (같은 쪽 이웃·좌우 같은 번호 반대 위상), 듀티 0.6.
creature.serpent(name, length=6, radius=0.25, segments=16, loc, wingspan=0) -> arm
    # 본: root pelvis(몸 앞) tail1..n-1, neck1 head jaw. 이동 = 측면 파동: 월드 고정 경로 x=A·sin(2πy/λ) 위를 관절마다
    # 호 길이 행진 → path_error_m (= foot_slide_m) ≤ 길이의 0.6 %. λ = 0.45·길이, A = 0.05·길이. Froude 길이 = 2.4·radius.
# 날개 뿌리: 사족·이족 = 가슴, 뱀 = 몸 앞마디, 거미/곤충 = 두흉부. creature.flap_hz(span, kind) = 2.2/√폭 (곤충 ×4, ≤ 6 Hz).
creature.legs_of(arm) / creature.kind_of(arm)          # 체형별 다리 표 (arm['bforge_creature']['legs'])
creature.blockout(arm, palette=None, name=None, shape=None, skin=True) -> mesh
    # 리그에서 튜브 몸통·팔다리·꼬리·날개막·발광 눈 → 거리 웨이트 스킨. shape = SHAPE0 배율
    # {girth, limb, head, length, width, pattern_scale, pattern_amt(0 단색 ~ 1 secondary 얼룩)}.
creature.build_from_spec(spec, name, shape=None, loc=(0,0,0), skin=True) -> (arm, body)   # spec['rig'] → 리그 + 몸체
creature.auto_fit(spec, ref_front, ref_side=None, name, work_dir=None, keys=(girth, limb, head, length, width),
                  res=192, final_res=384, loc) -> {arm, body, shape, score, front, side, start, log}
    # 형태 배율 좌표 하강(±20→10→5 %, 정면+측면 점수 평균) → 무늬 세기×크기 격자 + 다듬기(최종 해상도) → 스킨된 최종 몸체.
creature.gait(arm, speed, gait_kind="walk"|"trot")   # 루프 1주기, 지지기 발 = 스트라이드×(u−duty/2) → 미끄럼 0 (측정 foot_slide_m)
creature.idle / attack(windup_s, strike_s, recover_s) / roar / hit / death   # 액션은 제자리 (root 고정)
creature.fly(arm, seconds=None, flap_hz=None)          # 날개 있는 모든 체형 (이족 = 앞으로 기울고 다리 늘어짐, 뱀 = 몸 늘어지며 물결)
creature.all_clips(arm, spec_clips) -> {clip: {action, frames, seconds, loop, speed_mps?, windup_s?, hit_frame?, flap_hz?}}
# 포즈 부호 규약: 아마추어 축 회전. 앞(−Y)을 향한 본(척추→목→머리)은 +X = 아래, −X = 위 / 뒤(+Y)를 향한 꼬리는 +X = 위.
creature.clip_info(arm)
```

## `terrain` — 하이트필드 지형 (fBm + 열 침식 + 아레나 평탄화) → Unity Terrain.

```python
terrain.generate(name, size=120, res=257, relief=15, style="volcanic"|"alpine"|"dunes"|"hills", seed=0,
                 arena_radius=0, palette=None) -> t     # t: obj(메쉬, Splat 색 속성), h, splat(4층), props
terrain.scatter(t, kind="rock"|"tree"|"spire", per_100m2=1.0, max_slope=28, seed=0, scale=(0.7, 1.6))   # 링크 인스턴스
terrain.stats(t) -> {relief_m, vegetation_per_100m2, props, arena_flat_radius_m, splat_share}
terrain.export_unity(t, out_dir) -> {manifest, ...}
    # <n>_height.raw (uint16 LE, 행=z) · <n>_splat.raw (RGBA8 가중치, 행=z) · <n>_splat_rgb.png(미리보기) ·
    # <n>_trees.csv (u,v,scale,rot) · <n>_Prop.fbx · <n>.bforge_terrain.json (splat_share 포함 → Unity 에서 대조)
```

## `report` — 씬 리포트: 요구사항 대조 검증용 JSON 요약 (오브젝트/재질/모디파이어/애니/물리/라이트/렌더).

```python
report.collect()
report.dump(path: str | None=None)
```
