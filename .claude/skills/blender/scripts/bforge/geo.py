"""지오메트리 생성 + 모디파이어 + 셰이프키 + Geometry Nodes.

bpy.ops 대신 bmesh/데이터 API 를 사용해 헤드리스/라이브 어디서든 동일 동작.
"""
from __future__ import annotations

import math
from typing import Callable, Sequence

import bmesh
import bpy
from mathutils import Matrix, Vector

from .core import Vec3, new_object, shade_smooth


def _from_bmesh(name: str, bm: bmesh.types.BMesh, coll=None, loc=(0, 0, 0), rot=(0, 0, 0),
                scale=1, smooth: bool = False) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = new_object(name, mesh, coll, loc, rot, scale)
    if smooth:
        shade_smooth(obj, angle=None)
    return obj


# ---------------------------------------------------------------- primitives
def cube(name="Cube", size: float | Vec3 = 1.0, **kw):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    s = (size,) * 3 if isinstance(size, (int, float)) else size
    bmesh.ops.scale(bm, vec=Vector(s), verts=bm.verts)
    return _from_bmesh(name, bm, **kw)


def sphere(name="Sphere", radius=1.0, segments=48, rings=24, ico: int = 0, **kw):
    """ico>0 이면 icosphere(subdiv=ico)."""
    bm = bmesh.new()
    if ico:
        bmesh.ops.create_icosphere(bm, subdivisions=ico, radius=radius)
    else:
        bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    kw.setdefault("smooth", True)
    return _from_bmesh(name, bm, **kw)


def cylinder(name="Cylinder", radius=1.0, depth=2.0, segments=32, cap=True, **kw):
    return cone(name, radius, radius, depth, segments, cap, **kw)


def cone(name="Cone", r1=1.0, r2=0.0, depth=2.0, segments=32, cap=True, **kw):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segments,
                          radius1=r1, radius2=r2, depth=depth)
    return _from_bmesh(name, bm, **kw)


def plane(name="Plane", size: float | tuple[float, float] = 2.0, subdiv: int = 0, **kw):
    sx, sy = (size, size) if isinstance(size, (int, float)) else size
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=subdiv + 1, y_segments=subdiv + 1, size=0.5)
    bmesh.ops.scale(bm, vec=(sx, sy, 1), verts=bm.verts)
    return _from_bmesh(name, bm, **kw)


def torus(name="Torus", major=1.0, minor=0.25, seg=48, ring=16, **kw):
    verts, faces = [], []
    for i in range(seg):
        u = 2 * math.pi * i / seg
        for j in range(ring):
            v = 2 * math.pi * j / ring
            r = major + minor * math.cos(v)
            verts.append((r * math.cos(u), r * math.sin(u), minor * math.sin(v)))
    for i in range(seg):
        for j in range(ring):
            a, b = i * ring + j, ((i + 1) % seg) * ring + j
            faces.append((a, b, ((i + 1) % seg) * ring + (j + 1) % ring, i * ring + (j + 1) % ring))
    kw.setdefault("smooth", True)
    return mesh(name, verts, faces, **kw)


def mesh(name: str, verts: Sequence[Vec3], faces: Sequence[Sequence[int]], edges=(),
         coll=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=1, smooth=False):
    """임의 메쉬 (from_pydata)."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(list(verts), list(edges), [list(f) for f in faces])
    me.validate()
    me.update()
    obj = new_object(name, me, coll, loc, rot, scale)
    if smooth:
        shade_smooth(obj, angle=None)
    return obj


def lathe(name: str, profile: Sequence[tuple[float, float]], segments=48, cap_bottom=True,
          cap_top=True, **kw):
    """(반지름, 높이) 프로파일을 Z축 회전 -> 꽃병/병/다리/기둥 등.

    profile 은 아래(z 작은 값)에서 위로 정렬.
    """
    verts, faces = [], []
    n = len(profile)
    for i in range(segments):
        a = 2 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        verts.extend((r * ca, r * sa, z) for r, z in profile)
    for i in range(segments):
        i2 = (i + 1) % segments
        for j in range(n - 1):
            faces.append((i * n + j, i2 * n + j, i2 * n + j + 1, i * n + j + 1))
    if cap_bottom and profile[0][0] > 1e-6:
        faces.append([i * n for i in reversed(range(segments))])
    if cap_top and profile[-1][0] > 1e-6:
        faces.append([i * n + n - 1 for i in range(segments)])
    kw.setdefault("smooth", True)
    return mesh(name, verts, faces, **kw)


def tube_along(name: str, points: Sequence[Vec3], radii: Sequence[float] | float = 0.1,
               segments=24, cap=True, **kw):
    """경로 점열을 따라 반지름이 변하는 튜브 (다리/팔/촉수/케이블/나뭇가지)."""
    pts = [Vector(p) for p in points]
    rs = [radii] * len(pts) if isinstance(radii, (int, float)) else list(radii)
    verts, faces = [], []
    prev_n = Vector((1, 0, 0))
    for k, p in enumerate(pts):
        t = (pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]).normalized()
        n = (prev_n - t * prev_n.dot(t))
        if n.length < 1e-6:
            n = t.orthogonal()
        n.normalize()
        b = t.cross(n)
        prev_n = n
        for i in range(segments):
            a = 2 * math.pi * i / segments
            verts.append(p + rs[k] * (math.cos(a) * n + math.sin(a) * b))
    for k in range(len(pts) - 1):
        for i in range(segments):
            i2 = (i + 1) % segments
            faces.append((k * segments + i, k * segments + i2, (k + 1) * segments + i2, (k + 1) * segments + i))
    if cap:
        faces.append(list(reversed(range(segments))))
        last = (len(pts) - 1) * segments
        faces.append([last + i for i in range(segments)])
    kw.setdefault("smooth", True)
    obj = mesh(name, verts, faces, **kw)
    # 경로 좌표 속성: 호 길이 s, 둘레각 θ, 반경 r (garment.rest_tube 가 정확한 착용 전 형상 계산에 사용)
    cum = [0.0]
    for k in range(1, len(pts)):
        cum.append(cum[-1] + (pts[k] - pts[k - 1]).length)
    me = obj.data
    for nm, vals in (("tube_s", [cum[k] for k in range(len(pts)) for _ in range(segments)]),
                     ("tube_theta", [2 * math.pi * i / segments for _ in range(len(pts)) for i in range(segments)]),
                     ("tube_r", [rs[k] for k in range(len(pts)) for _ in range(segments)])):
        a = me.attributes.new(nm, "FLOAT", "POINT")
        a.data.foreach_set("value", vals)
    return obj


def curve(name: str, points: Sequence[Vec3], bevel=0.0, resolution=12, cyclic=False,
          kind="BEZIER", coll=None, **kw):
    """경로 커브 (follow_path 애니메이션/케이블/파이프)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = resolution
    cu.bevel_depth = bevel
    cu.use_fill_caps = bevel > 0
    if kind == "BEZIER":
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(points) - 1)
        for bp, p in zip(sp.bezier_points, points):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
    else:
        sp = cu.splines.new("NURBS" if kind == "NURBS" else "POLY")
        sp.points.add(len(points) - 1)
        for pt, p in zip(sp.points, points):
            pt.co = (*p, 1.0)
        sp.use_endpoint_u = True
    sp.use_cyclic_u = cyclic
    return new_object(name, cu, coll, **kw)


def text(name: str, body: str, size=1.0, extrude=0.05, bevel=0.01, align="CENTER", coll=None, **kw):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body, cu.size, cu.extrude, cu.bevel_depth = body, size, extrude, bevel
    cu.align_x = align
    return new_object(name, cu, coll, **kw)


def empty(name: str, display="PLAIN_AXES", size=1.0, coll=None, **kw):
    obj = new_object(name, None, coll, **kw)
    obj.empty_display_type, obj.empty_display_size = display, size
    return obj


def join(objs, name: str | None = None):
    """여러 메쉬를 첫 오브젝트로 병합 (재질 슬롯 유지). 반환: 병합된 오브젝트."""
    from .compat import override
    from .core import select_only
    objs = list(objs)
    select_only(objs)
    with bpy.context.temp_override(**override(objs[0], objs)):
        bpy.ops.object.join()
    if name:
        objs[0].name = objs[0].data.name = name
    return objs[0]


def deform_verts(obj, fn: Callable[[Vector], Vector]) -> None:
    """모든 정점에 함수 적용 (로컬 좌표). 노이즈/벤딩/스컬프트성 변형."""
    for v in obj.data.vertices:
        v.co = fn(v.co.copy())
    obj.data.update()


# ---------------------------------------------------------------- modifiers
def mod(obj, kind: str, name: str | None = None, **props):
    """범용 모디파이어. props 는 RNA 속성 그대로. 예) mod(o,'BEVEL',width=.02,segments=3)"""
    m = obj.modifiers.new(name or kind.title(), kind)
    for k, v in props.items():
        if not hasattr(m, k):
            raise AttributeError(f"{kind} modifier has no property '{k}'")
        setattr(m, k, v)
    return m


def subsurf(obj, levels=2, render=None):
    return mod(obj, "SUBSURF", levels=levels, render_levels=render if render is not None else levels)


def bevel(obj, width=0.02, segments=3, angle=30.0):
    return mod(obj, "BEVEL", width=width, segments=segments, limit_method="ANGLE",
               angle_limit=math.radians(angle))


def solidify(obj, thickness=0.01, offset=1.0):
    return mod(obj, "SOLIDIFY", thickness=thickness, offset=offset)


def array(obj, count=5, offset=(1.0, 0, 0), relative=True):
    m = mod(obj, "ARRAY", count=count)
    m.use_relative_offset = relative
    if relative:
        m.relative_offset_displace = offset
    else:
        m.use_constant_offset = True
        m.constant_offset_displace = offset
    return m


def mirror(obj, axis=(True, False, False), bisect=False, clip=True):
    m = mod(obj, "MIRROR", use_clip=clip)
    m.use_axis = axis
    m.use_bisect_axis = (bisect and axis[0], bisect and axis[1], bisect and axis[2])
    return m


def boolean(obj, cutter, operation="DIFFERENCE", hide_cutter=True):
    m = mod(obj, "BOOLEAN", object=cutter, operation=operation, solver="EXACT")
    if hide_cutter:
        cutter.hide_render = True
        cutter.display_type = "WIRE"
    return m


def displace_noise(obj, strength=0.1, scale=0.5, kind="CLOUDS", detail=2):
    """프로시저럴 텍스처 기반 변위 (바위/지형/유기체 표면)."""
    tex = bpy.data.textures.new(f"{obj.name}_disp", kind)
    if hasattr(tex, "noise_scale"):
        tex.noise_scale = scale
    if hasattr(tex, "noise_depth"):
        tex.noise_depth = detail
    return mod(obj, "DISPLACE", texture=tex, strength=strength, texture_coords="OBJECT")


def apply_mod(obj, name: str) -> None:
    from .compat import override
    with bpy.context.temp_override(**override(obj)):
        bpy.ops.object.modifier_apply(modifier=name)


# ---------------------------------------------------------------- shape keys
def shape_key(obj, name: str, fn: Callable[[Vector], Vector] | None = None, value=0.0):
    """셰이프키 추가. fn(local_co)->new_co 로 형태 정의. Basis 자동 생성."""
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk = obj.shape_key_add(name=name, from_mix=False)
    if fn:
        for i, v in enumerate(obj.data.vertices):
            sk.data[i].co = fn(v.co.copy())
    sk.value = value
    return sk


def vertex_group(obj, name: str, weight_fn: Callable[[Vector], float]):
    """weight_fn(local_co)->0..1 로 정점그룹 생성 (핀/웨이트/파티클 밀도 마스크)."""
    vg = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
    for v in obj.data.vertices:
        w = max(0.0, min(1.0, weight_fn(v.co)))
        if w > 0:
            vg.add([v.index], w, "REPLACE")
    return vg


# ---------------------------------------------------------------- geometry nodes
class GN:
    """Geometry Nodes 트리 빌더.

    g = GN("Scatter")                       # Group Input/Output 자동
    pts = g.node("GeometryNodeDistributePointsOnFaces", Density=50)
    g.link(g.input, "Geometry", pts, "Mesh") ...
    g.attach(obj)
    """

    def __init__(self, name: str):
        self.tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
        it = self.tree.interface
        it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.input = self.tree.nodes.new("NodeGroupInput")
        self.output = self.tree.nodes.new("NodeGroupOutput")
        self.input.location, self.output.location = (-600, 0), (800, 0)
        self._x = -400

    def param(self, name: str, socket_type="NodeSocketFloat", default=None, min=None, max=None):
        """모디파이어 패널에 노출되는 입력 파라미터."""
        s = self.tree.interface.new_socket(name, in_out="INPUT", socket_type=socket_type)
        if default is not None:
            s.default_value = default
        if min is not None:
            s.min_value = min
        if max is not None:
            s.max_value = max
        return name

    def node(self, bl_idname: str, **inputs):
        n = self.tree.nodes.new(bl_idname)
        n.location = (self._x, 0)
        self._x += 200
        for k, v in inputs.items():
            if k in n.inputs:
                n.inputs[k].default_value = v
            else:
                setattr(n, k, v)
        return n

    @staticmethod
    def set(node, name: str, value) -> None:
        """동명 소켓이 타입별로 여럿인 노드(Random Value 등)에서 값 타입에 맞는 소켓 선택."""
        want = ("VECTOR",) if isinstance(value, (tuple, list)) else ("INT",) if isinstance(value, int) \
            and not isinstance(value, bool) else ("VALUE",) if isinstance(value, float) else None
        cands = [s for s in node.inputs if s.name == name and getattr(s, "enabled", True)]
        sock = next((s for s in cands if want is None or s.type in want), cands[0] if cands else None)
        if sock is None:
            raise KeyError(f"{node.bl_idname}: no input '{name}'")
        sock.default_value = value

    @staticmethod
    def out(node, name: str):
        """활성화된 동명 출력 소켓 (Random Value 'Value' 등)."""
        return next(s for s in node.outputs if s.name == name and getattr(s, "enabled", True))

    def link(self, a, a_sock, b, b_sock):
        out = a.outputs[a_sock] if isinstance(a_sock, (str, int)) else a_sock
        inp = b.inputs[b_sock] if isinstance(b_sock, (str, int)) else b_sock
        return self.tree.links.new(out, inp)

    def attach(self, obj, name: str | None = None, **params):
        m = obj.modifiers.new(name or self.tree.name, "NODES")
        m.node_group = self.tree
        for item in self.tree.interface.items_tree:
            if getattr(item, "in_out", None) == "INPUT" and item.name in params:
                m[item.identifier] = params[item.name]
        return m


def scatter(target, instance, density=10.0, scale=(0.8, 1.2), seed=0, align_normal=True,
            random_rot_z=True, density_vgroup: str | None = None):
    """target 표면에 instance(오브젝트/컬렉션) 를 GN 으로 산포 (풀/돌/나무/잔해)."""
    g = GN(f"Scatter_{target.name}")
    dist = g.node("GeometryNodeDistributePointsOnFaces", Density=density, Seed=seed)
    g.link(g.input, "Geometry", dist, "Mesh")
    if density_vgroup:
        attr = g.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
        attr.inputs["Name"].default_value = density_vgroup
        g.link(attr, "Attribute", dist, "Selection")
    is_coll = isinstance(instance, bpy.types.Collection)
    src = g.node("GeometryNodeCollectionInfo" if is_coll else "GeometryNodeObjectInfo")
    src.inputs[0].default_value = instance
    if is_coll:
        src.inputs["Separate Children"].default_value = True
        src.inputs["Reset Children"].default_value = True
    inst = g.node("GeometryNodeInstanceOnPoints")
    if is_coll:
        inst.inputs["Pick Instance"].default_value = True
    g.link(dist, "Points", inst, "Points")
    g.link(src, "Instances" if is_coll else "Geometry", inst, "Instance")
    rnd_s = g.node("FunctionNodeRandomValue", data_type="FLOAT")
    GN.set(rnd_s, "Min", float(scale[0]))
    GN.set(rnd_s, "Max", float(scale[1]))
    GN.set(rnd_s, "Seed", seed + 1)
    g.link(rnd_s, GN.out(rnd_s, "Value"), inst, "Scale")
    if align_normal or random_rot_z:
        rot = g.node("FunctionNodeAlignEulerToVector", axis="Z") if align_normal else None
        if rot:
            g.link(dist, "Normal", rot, "Vector")
        if random_rot_z:
            rnd_r = g.node("FunctionNodeRandomValue", data_type="FLOAT_VECTOR")
            GN.set(rnd_r, "Max", (0.0, 0.0, math.tau))
            GN.set(rnd_r, "Seed", seed + 2)
            rot_inst = g.node("GeometryNodeRotateInstances")
            g.link(rnd_r, GN.out(rnd_r, "Value"), rot_inst, "Rotation")
            g.link(inst, "Instances", rot_inst, "Instances")
            last = rot_inst
        else:
            last = inst
        if rot:
            g.link(rot, 0, inst, "Rotation")
    else:
        last = inst
    join = g.node("GeometryNodeJoinGeometry")
    g.link(g.input, "Geometry", join, "Geometry")
    g.link(last, "Instances", join, "Geometry")
    g.link(join, "Geometry", g.output, "Geometry")
    if isinstance(instance, bpy.types.Object):
        instance.hide_render = True
        instance.hide_viewport = True
    return g.attach(target)
