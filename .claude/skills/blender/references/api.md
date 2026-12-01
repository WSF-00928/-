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
mat.stocking(name='Stocking', color: Color='#14110f', denier: float=20, sheen=0.6, pattern='plain', pattern_scale=40.0, gloss=0.35, edge_power=2.2)
    # 스타킹/타이츠 (반투명 나일론·망사·리브).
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

## `report` — 씬 리포트: 요구사항 대조 검증용 JSON 요약 (오브젝트/재질/모디파이어/애니/물리/라이트/렌더).

```python
report.collect()
report.dump(path: str | None=None)
```
