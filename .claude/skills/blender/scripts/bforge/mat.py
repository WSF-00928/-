"""셰이더/재질.

- Shader: 노드 트리 빌더 (임의의 재질을 코드로 구성하는 핵심 도구)
- principled(): Principled BSDF 단일 재질
- 프리셋: skin, stocking(나일론/망사), latex, satin, velvet, leather, metal, glass, water,
          emission, toon, 프로시저럴(wood/marble/rust/concrete/ground)
모든 색상 인자는 (r,g,b) linear 또는 '#RRGGBB' (sRGB → 자동 변환).
"""
from __future__ import annotations

import bpy

from .compat import set_input, socket
from .core import hex_color

Color = tuple | str


def rgba(c: Color) -> tuple:
    if isinstance(c, str):
        return hex_color(c)
    return (*c, 1.0) if len(c) == 3 else tuple(c)


class Shader:
    """머티리얼 노드 빌더.

    sh = Shader("Rust")
    noise = sh.node("ShaderNodeTexNoise", Scale=8, Detail=6)
    bsdf  = sh.bsdf(base="#884422", roughness=.7)
    sh.link(noise, "Fac", bsdf, "Roughness")
    sh.output(bsdf)
    mat = sh.mat
    """

    def __init__(self, name: str, reuse: bool = False):
        mat = bpy.data.materials.get(name) if reuse else None
        if mat is None:
            mat = bpy.data.materials.new(name)
        if hasattr(mat, "use_nodes") and not mat.use_nodes:
            mat.use_nodes = True
        self.mat = mat
        self.tree = mat.node_tree
        self.nodes, self.links = self.tree.nodes, self.tree.links
        self.nodes.clear()
        self.out = self.nodes.new("ShaderNodeOutputMaterial")
        self.out.location = (1200, 0)
        self._x = -800

    # -- building blocks
    def node(self, bl_idname: str, loc=None, **inputs):
        n = self.nodes.new(bl_idname)
        n.location = loc or (self._x, len(self.nodes) * -40)
        self._x += 180
        for k, v in inputs.items():
            key = k.replace("_", " ")
            if key in n.inputs or k in n.inputs:
                set_input(n, k if k in n.inputs else key, rgba(v) if _is_color_sock(n, k, key) else v)
            elif hasattr(n, k):
                setattr(n, k, v)
            else:
                set_input(n, key, v)  # 별칭 처리 (KeyError 로 오타 조기 발견)
        return n

    def link(self, a, a_sock, b, b_sock):
        out = a.outputs[a_sock] if isinstance(a_sock, int) else socket(a, a_sock, output=True)
        inp = b.inputs[b_sock] if isinstance(b_sock, int) else socket(b, b_sock)
        self.links.new(out, inp)
        return b

    def bsdf(self, base: Color = (0.8, 0.8, 0.8), roughness=0.5, metallic=0.0, **extra):
        """Principled BSDF. extra 키는 소켓 이름 (공백 대신 _ 허용, 구버전 별칭 허용)."""
        n = self.node("ShaderNodeBsdfPrincipled", loc=(700, 0))
        set_input(n, "Base Color", rgba(base))
        set_input(n, "Roughness", roughness)
        set_input(n, "Metallic", metallic)
        for k, v in extra.items():
            key = k.replace("_", " ")
            set_input(n, key, rgba(v) if _is_color_sock(n, key, key) else v)
        return n

    def ramp(self, stops: list[tuple[float, Color]], interpolation="LINEAR"):
        n = self.node("ShaderNodeValToRGB")
        cr = n.color_ramp
        cr.interpolation = interpolation
        while len(cr.elements) > 1:
            cr.elements.remove(cr.elements[-1])
        cr.elements[0].position, cr.elements[0].color = stops[0][0], rgba(stops[0][1])
        for pos, col in stops[1:]:
            e = cr.elements.new(pos)
            e.color = rgba(col)
        return n

    def math(self, op: str, a=None, b=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        if a is not None and not isinstance(a, tuple):
            n.inputs[0].default_value = a
        if b is not None and not isinstance(b, tuple):
            n.inputs[1].default_value = b
        if isinstance(a, tuple):
            self.link(a[0], a[1], n, 0)
        if isinstance(b, tuple):
            self.link(b[0], b[1], n, 1)
        return n

    def coords(self, kind="Object", scale=(1, 1, 1), rotation=(0, 0, 0)):
        """텍스처 좌표 + Mapping. kind: Object|Generated|UV. 반환: mapping 노드 (출력 'Vector')."""
        tc = self.node("ShaderNodeTexCoord")
        mp = self.node("ShaderNodeMapping", Scale=scale, Rotation=rotation)
        self.link(tc, kind, mp, "Vector")
        return mp

    def bump(self, height_node, height_sock="Fac", strength=0.2, distance=0.02, target=None):
        b = self.node("ShaderNodeBump", Strength=strength, Distance=distance)
        self.link(height_node, height_sock, b, "Height")
        if target is not None:
            self.link(b, "Normal", target, "Normal")
        return b

    def output(self, shader_node, sock: str | int = 0, volume=None, displacement=None):
        self.links.new(shader_node.outputs[sock] if isinstance(sock, int) else shader_node.outputs[sock],
                       self.out.inputs["Surface"])
        if volume is not None:
            self.links.new(volume.outputs[0], self.out.inputs["Volume"])
        if displacement is not None:
            self.links.new(displacement.outputs[0], self.out.inputs["Displacement"])
            if hasattr(self.mat, "displacement_method"):
                self.mat.displacement_method = "BOTH"
        return self.mat

    def transparent(self, blended=False):
        """EEVEE 투명 처리 (Cycles 는 자동). 4.2+ / 구버전 모두."""
        m = self.mat
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED" if blended else "DITHERED"
        if hasattr(m, "blend_method"):
            try:
                m.blend_method = "BLEND" if blended else "HASHED"
            except TypeError:
                pass
        if hasattr(m, "use_transparency_overlap"):
            m.use_transparency_overlap = True
        return self


def _is_color_sock(node, *names) -> bool:
    for n in names:
        if n in node.inputs:
            return node.inputs[n].type == "RGBA"
    return False


def assign(obj, *mats, slot: int | None = None):
    """재질 할당. 여러 개면 슬롯 순서대로 추가."""
    for m in mats:
        if slot is not None and slot < len(obj.data.materials):
            obj.data.materials[slot] = m
        else:
            obj.data.materials.append(m)
    return obj


def assign_by_faces(obj, mat, predicate) -> None:
    """predicate(polygon)->bool 인 면에만 mat 적용 (슬롯 자동 추가)."""
    if mat.name not in [m.name for m in obj.data.materials if m]:
        obj.data.materials.append(mat)
    idx = [m.name for m in obj.data.materials].index(mat.name)
    for p in obj.data.polygons:
        if predicate(p):
            p.material_index = idx


# ================================================================ presets
def principled(name: str, base: Color = (0.8, 0.8, 0.8), roughness=0.5, metallic=0.0, **extra):
    sh = Shader(name)
    return sh.output(sh.bsdf(base, roughness, metallic, **extra))


def plastic(name="Plastic", color: Color = "#d03030", roughness=0.35):
    return principled(name, color, roughness, Specular=0.5)


def rubber(name="Rubber", color: Color = "#202020"):
    return principled(name, color, 0.75, Specular=0.3)


def ceramic(name="Ceramic", color: Color = "#f0ece4"):
    return principled(name, color, 0.15, Coat=1.0, Coat_Roughness=0.03)


_METALS = {
    "gold": "#ffc356", "silver": "#fafaf5", "copper": "#f9a083", "iron": "#c4c7c7",
    "chrome": "#dfe2e4", "brass": "#e3c47a", "aluminum": "#f5f6f6", "steel": "#b0b3b6",
}


def metal(name="Metal", kind="steel", roughness=0.25, brushed=False):
    sh = Shader(name)
    b = sh.bsdf(_METALS.get(kind, kind), roughness, 1.0)
    if brushed:
        set_input(b, "Anisotropic", 0.8)
        n = sh.node("ShaderNodeTexNoise", Scale=(400.0), Detail=2.0)
        sh.link(sh.coords("Object", scale=(1, 1, 60)), "Vector", n, "Vector")
        sh.bump(n, "Fac", 0.05, target=b)
    return sh.output(b)


def glass(name="Glass", color: Color = (1, 1, 1), roughness=0.0, ior=1.45):
    return principled(name, color, roughness, Transmission=1.0, IOR=ior)


def water(name="Water", color: Color = "#cfe8ff", ripple=0.15):
    sh = Shader(name)
    b = sh.bsdf(color, 0.02, Transmission=1.0, IOR=1.333)
    n = sh.node("ShaderNodeTexNoise", Scale=6.0, Detail=4.0)
    sh.link(sh.coords("Object"), "Vector", n, "Vector")
    sh.bump(n, "Fac", ripple, target=b)
    return sh.output(b)


def emission(name="Emission", color: Color = (1, 0.5, 0.1), strength=10.0):
    sh = Shader(name)
    e = sh.node("ShaderNodeEmission", Color=color, Strength=strength)
    return sh.output(e)


def skin(name="Skin", tone: Color = "#e0ac8f", sss=0.25, roughness=0.45, pores=0.05):
    """SSS 피부. tone 은 피부 기본색, pores 는 미세 요철 강도."""
    sh = Shader(name)
    b = sh.bsdf(tone, roughness, Subsurface=sss, Subsurface_Radius=(1.0, 0.35, 0.2),
                Subsurface_Scale=0.03, Specular=0.5)
    if pores > 0:
        n = sh.node("ShaderNodeTexVoronoi", Scale=180.0)
        sh.link(sh.coords("Object"), "Vector", n, "Vector")
        sh.bump(n, "Distance", pores, target=b)
    return sh.output(b)


def stocking(name="Stocking", color: Color = "#14110f", denier: float = 20, sheen=0.6,
             pattern="plain", pattern_scale=40.0, gloss=0.35, edge_power=2.2, dynamic=False,
             nominal_stretch=2.2, stretch_gamma=0.8, edge_width=0.003, course_density=400.0,
             run_width=0.0018):
    """스타킹/타이츠 (반투명 나일론·망사·리브) + 늘어남/찢어짐 반응.

    광학 모델
    - 원단 피복률(yarn coverage) c: 정면에서 실 사이 틈으로 피부가 비침, 곡면 가장자리(grazing)는
      실이 겹쳐 짙음 → opacity = lerp(c, 1, facing^(1/edge_power))
    - 데니어 → 명목 피복률 c0 = 0.15 + 0.0085·D  (5D≈0.19 · 15D≈0.28 · 40D≈0.49 · 80D≈0.83)
    dynamic=True (garment.stretch_fx / tear 필요)
    - 늘어남: 니트 루프가 벌어져 피복률 감소  c = c0 · (s_nom / s)^γ   (s = 면적 연신비 속성 'stretch')
      → 허벅지·굽힌 무릎이 더 비침, 실 두께가 얇아져 색도 옅어짐
    - 찢어짐('tear'<0): 완전 투명 / 가장자리 링: 말린 실이 뭉쳐 불투명·진함 + 실밥(fray) 노이즈
    - 구멍 주변은 원단이 수축(recoil)해 stretch 완화 → 링 바깥이 약간 더 짙어짐
    - 올 나감('run'<0): 세로 띠 안은 루프가 풀려 가로 실(rung)만 남은 사다리 무늬
    - 패턴 좌표는 rest_pos (원단에 고정 → 늘어나면 무늬 간격도 실제로 벌어짐)

    pattern: 'plain' | 'fishnet' | 'rib' | 'sheer_shine'
    """
    from .nodes import NodeExpr

    sh = Shader(name)
    sh.transparent()
    X = NodeExpr(sh.tree, -1600, 400)
    c0 = max(0.08, min(0.97, 0.15 + 0.0085 * denier))

    def attr(n, kind="GEOMETRY"):
        a = X.new("ShaderNodeAttribute", attribute_type=kind, attribute_name=n)
        return X.out(a, "Fac"), X.out(a, "Vector")

    # 좌표계: dynamic → rest_pos (원단 고정), 아니면 Object
    if dynamic:
        _, coord = attr("rest_pos")
    else:
        coord = X.out(X.new("ShaderNodeTexCoord"), "Object")

    # 1) 피복률
    if dynamic:
        stretch, _ = attr("stretch")
        tear, _ = attr("tear")
        run_s, _ = attr("run_s")
        run_a, _ = attr("run_a")
        relax = X.smoothstep(0.0, 0.03, tear)                     # 구멍 주변 수축
        s_eff = 1.0 + (stretch.max(0.05) - 1.0) * relax
        cov = (c0 * ((nominal_stretch / s_eff.max(0.05)) ** stretch_gamma)).clamp(0.03, 0.98)
    else:
        cov = X.value(c0)
    facing = X.out(_layer_weight(X), "Facing")
    graze = facing ** (1.0 / edge_power)
    opacity = cov + (1.0 - cov) * graze

    # 2) 직조 패턴
    pc = coord * pattern_scale
    knit_h = None
    if pattern == "fishnet":
        # 45° 마름모 격자: 둘레(x+y) ± 높이(z) 대각선
        u = (pc.x + pc.y + pc.z) * 0.7071
        v = (pc.x + pc.y - pc.z) * 0.7071
        lu = ((u.fract() - 0.5).abs() > 0.42)
        lv = ((v.fract() - 0.5).abs() > 0.42)
        mesh_mask = lu.max(lv)
        opacity = mesh_mask * (0.6 + 0.4 * graze)
        knit_h = mesh_mask
    elif pattern == "rib":
        rib = ((pc.x * 9.42).sin() + (pc.y * 9.42).sin()) * 0.25 + 0.5
        opacity = opacity * (rib * 0.15 + 0.85)
        knit_h = rib
    else:  # 미세 니트(~25 코스/cm): 원거리에선 평균화되어 보이지 않을 정도의 약한 범프
        knit_h = ((pc.z * 200.0).sin() * 0.5 + 0.5)

    base_col = rgba(color)
    col = X.vec(base_col[0], base_col[1], base_col[2])

    # 3) 찢어짐 / 올 나감 / 실밥
    if dynamic:
        ring = X.smoothstep(edge_width, 0.0, tear) * (tear > -0.0005)      # 가장자리 말림 링
        fray_n, _ = X.noise(coord * 2500.0, scale=1.0, detail=1.0)
        fray = ((fray_n > 0.45) * ring)                                     # 끊어진 실밥
        in_run = (run_s.abs() < run_width) * (run_a < 0.0)
        rung = (((coord.z * course_density).fract() - 0.5).abs() > 0.38)    # 남은 가로 실
        opacity = opacity * (1.0 - in_run) + in_run * rung * (0.55 + 0.45 * graze)
        opacity = opacity.max(ring * 0.92) * (1.0 - fray * 0.85)
        opacity = opacity * (tear > 0.0)                                    # 구멍 = 투명
        thin = ((s_eff.max(0.05) / nominal_stretch) ** 0.35).clamp(0.7, 1.6)  # 늘어나면 색 옅어짐
        col = col * (thin * (1.0 - ring * 0.4))                              # 링은 실이 뭉쳐 진함
    opacity = opacity.clamp(0.0, 1.0)

    # 4) 원단 표면
    rough = 0.75 - 0.5 * gloss
    b = sh.bsdf(color, rough, Sheen=sheen, Sheen_Roughness=0.35, Sheen_Tint=(1, 1, 1),
                Specular=0.25 + 0.5 * gloss, Anisotropic=0.4 if pattern == "sheer_shine" else 0.0)
    X.link(col, b, "Base Color")
    bump = sh.node("ShaderNodeBump", Strength=0.02 if pattern in ("plain", "sheer_shine") else 0.08,
                   Distance=0.002)
    X.link(knit_h, bump, "Height")
    sh.links.new(bump.outputs["Normal"], b.inputs["Normal"])

    tr = sh.node("ShaderNodeBsdfTransparent")
    mix = sh.node("ShaderNodeMixShader")
    X.link(opacity, mix, "Fac")
    sh.link(tr, 0, mix, 1)
    sh.link(b, 0, mix, 2)
    sh.mat["bforge_denier"] = denier
    sh.mat["bforge_dynamic"] = int(dynamic)
    sh.mat["bforge_color"] = list(rgba(color)[:3])          # 노드로 연결돼 FBX/추출에서 사라지는 원색 보존
    return sh.output(mix)


def _layer_weight(X):
    n = X.new("ShaderNodeLayerWeight")
    n.inputs["Blend"].default_value = 0.5
    return n


def latex(name="Latex", color: Color = "#0a0a0a", gloss=0.95):
    """라텍스/에나멜/PVC: 강한 클리어코트 + 낮은 러프니스."""
    return principled(name, color, 0.35 - 0.3 * gloss, Coat=gloss, Coat_Roughness=0.03,
                      Specular=0.6)


def satin(name="Satin", color: Color = "#8a1030"):
    """새틴/실크: 이방성 반사 + 쉰."""
    return principled(name, color, 0.3, Anisotropic=0.8, Sheen=0.4, Specular=0.5)


def velvet(name="Velvet", color: Color = "#3a0820"):
    return principled(name, color, 0.9, Sheen=1.0, Sheen_Roughness=0.3, Sheen_Tint=color)


def fabric(name="Fabric", color: Color = "#556677", weave_scale=200.0, roughness=0.85):
    """면/데님/울 등 일반 직물: 직조 범프 + 약한 쉰."""
    sh = Shader(name)
    b = sh.bsdf(color, roughness, Sheen=0.3)
    wv = sh.node("ShaderNodeTexWave", wave_type="BANDS", bands_direction="DIAGONAL", Scale=weave_scale)
    sh.link(sh.coords("Object"), "Vector", wv, "Vector")
    sh.bump(wv, "Fac", 0.15, target=b)
    return sh.output(b)


def leather(name="Leather", color: Color = "#4a2a18"):
    sh = Shader(name)
    b = sh.bsdf(color, 0.55, Coat=0.2)
    v = sh.node("ShaderNodeTexVoronoi", Scale=60.0)
    sh.link(sh.coords("Object"), "Vector", v, "Vector")
    sh.bump(v, "Distance", 0.25, target=b)
    return sh.output(b)


def toon(name="Toon", color: Color = "#ff6688", steps=3, shadow: Color | None = None, light_dir=None,
         rim=0.0, standard_view=True):
    """셀 셰이딩 — Cycles·EEVEE 공용.

    음영 단계 = 램프(CONSTANT)로 양자화한 램버트 항 N·L.
    light_dir: 빛이 '향하는' 방향 벡터(월드). None 이면 씬의 첫 SUN 라이트 방향, 없으면 위쪽 비스듬히.
      (이전 구현의 Shader to RGB 는 EEVEE 전용이라 Cycles 에서 검게/일반 디퓨즈로 렌더되던 문제 수정.
       또한 알베도가 곱해진 밝기로 단계를 나눠 색마다 경계가 달라지던 문제 수정 — N·L 만 양자화)
    rim: 가장자리 하이라이트 강도 (0~1)
    standard_view: 씬 뷰 변환을 Standard 로 (AgX/Filmic 은 채도 높은 발광색을 탈색 → 툰 색이 회색/파스텔로 보임)
    """
    from mathutils import Vector
    from .nodes import NodeExpr
    if light_dir is None:
        sun = next((o for o in bpy.context.scene.objects if o.type == "LIGHT" and o.data.type == "SUN"), None)
        ld = (sun.matrix_world.to_3x3() @ Vector((0, 0, -1))) if sun else Vector((-0.4, 0.5, -0.75))
    else:
        ld = Vector(light_dir)
    to_light = (-ld).normalized()
    sh = Shader(name)
    X = NodeExpr(sh.tree)
    geo_n = X.out(X.new("ShaderNodeNewGeometry"), "Normal")
    ndl = geo_n.dot(tuple(to_light)) * 0.5 + 0.5                 # half-Lambert 0~1
    c = rgba(color)
    sd = rgba(shadow) if shadow else (c[0] * .35, c[1] * .35, c[2] * .45, 1)
    stops = [(i / steps, tuple(sd[k] + (c[k] - sd[k]) * i / max(steps - 1, 1) for k in range(3)))
             for i in range(steps)]
    r = sh.ramp(stops, "CONSTANT")
    X.link(ndl, r, "Fac")
    col = X.out(r, "Color")
    if rim:
        lw = X.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.5
        # 실루엣 근처(시선과 거의 수직)만 얇게 — 넓게 잡으면 전체가 탈색됨
        rim_m = X.smoothstep(0.86, 0.9, X.out(lw, "Facing")) * (ndl * 0.5 + 0.5) * rim
        col = col + X.vec(1.0, 1.0, 1.0) * rim_m
    em = sh.node("ShaderNodeEmission", Strength=1.0)
    X.link(col, em, "Color")
    sh.mat["bforge_toon_light"] = tuple(to_light)
    vs = bpy.context.scene.view_settings
    if standard_view and vs.view_transform in ("AgX", "Filmic"):
        vs.view_transform = "Standard"
    return sh.output(em)


def outline(obj, thickness=0.01, color: Color = (0, 0, 0)):
    """잉크 외곽선: 반전 헐(solidify flip). Cycles·EEVEE 공용.

    머티리얼 backface culling 은 Cycles 렌더에서 무시되어 헐이 물체 전체를 검게 덮던 문제 수정:
    셰이더에서 Backfacing 이면 투명, 아니면 잉크색 → 실루엣 뒤쪽 헐만 보임.
    """
    from .nodes import NodeExpr
    sh = Shader(f"{obj.name}_Outline")
    X = NodeExpr(sh.tree)
    em = sh.node("ShaderNodeEmission", Color=color)
    tr = sh.node("ShaderNodeBsdfTransparent")
    mix = sh.node("ShaderNodeMixShader")
    X.link(X.out(X.new("ShaderNodeNewGeometry"), "Backfacing"), mix, "Fac")
    sh.links.new(em.outputs[0], mix.inputs[1])
    sh.links.new(tr.outputs[0], mix.inputs[2])
    m = sh.output(mix)
    m.use_backface_culling = True
    sh.transparent()
    if hasattr(m, "use_transparent_shadow"):
        m.use_transparent_shadow = True
    obj.data.materials.append(m)
    sol = obj.modifiers.new("Outline", "SOLIDIFY")
    sol.thickness, sol.offset = thickness, 1.0
    sol.use_flip_normals = True
    sol.material_offset = len(obj.data.materials) - 1
    return m


# ---------------------------------------------------------------- procedural
def wood(name="Wood", light: Color = "#c89a64", dark: Color = "#6b4226", ring_scale=4.0):
    sh = Shader(name)
    co = sh.coords("Object", scale=(1, 1, 0.15))
    n = sh.node("ShaderNodeTexNoise", Scale=3.0, Detail=6.0, Distortion=2.0)
    sh.link(co, "Vector", n, "Vector")
    wv = sh.node("ShaderNodeTexWave", wave_type="RINGS", Scale=ring_scale, Distortion=6.0, Detail=3.0)
    sh.link(co, "Vector", wv, "Vector")
    r = sh.ramp([(0.0, dark), (0.6, light), (1.0, light)])
    sh.link(wv, "Fac", r, "Fac")
    b = sh.bsdf(roughness=0.55, Coat=0.15)
    sh.link(r, "Color", b, "Base Color")
    sh.bump(wv, "Fac", 0.1, target=b)
    return sh.output(b)


def marble(name="Marble", base: Color = "#efefea", vein: Color = "#3d3d42"):
    sh = Shader(name)
    wv = sh.node("ShaderNodeTexWave", Scale=2.0, Distortion=12.0, Detail=8.0, Detail_Scale=2.0)
    sh.link(sh.coords("Object"), "Vector", wv, "Vector")
    r = sh.ramp([(0.0, vein), (0.12, base), (1.0, base)])
    sh.link(wv, "Fac", r, "Fac")
    b = sh.bsdf(roughness=0.12, Coat=0.4)
    sh.link(r, "Color", b, "Base Color")
    return sh.output(b)


def rust(name="Rust", metal_kind="steel", rust_color: Color = "#7a3a16", amount=0.5):
    """녹슨 금속: 노이즈 마스크로 금속/녹 혼합 (metallic·roughness 동시 변화)."""
    sh = Shader(name)
    n = sh.node("ShaderNodeTexNoise", Scale=5.0, Detail=10.0, Roughness=0.7)
    sh.link(sh.coords("Object"), "Vector", n, "Vector")
    edge = 1.0 - amount
    mask = sh.ramp([(max(0, edge - 0.08), (0, 0, 0)), (edge + 0.08, (1, 1, 1))])
    sh.link(n, "Fac", mask, "Fac")
    m1 = sh.bsdf(_METALS.get(metal_kind, metal_kind), 0.3, 1.0)
    m2 = sh.bsdf(rust_color, 0.9, 0.0)
    mix = sh.node("ShaderNodeMixShader")
    sh.link(mask, "Color", mix, "Fac")
    sh.link(m1, 0, mix, 1)
    sh.link(m2, 0, mix, 2)
    sh.bump(n, "Fac", 0.3, target=m2)
    return sh.output(mix)


def concrete(name="Concrete", color: Color = "#8c8a85"):
    sh = Shader(name)
    n = sh.node("ShaderNodeTexNoise", Scale=12.0, Detail=12.0)
    sh.link(sh.coords("Object"), "Vector", n, "Vector")
    r = sh.ramp([(0.3, tuple(c * 0.7 for c in rgba(color)[:3])), (0.7, color)])
    sh.link(n, "Fac", r, "Fac")
    b = sh.bsdf(roughness=0.9)
    sh.link(r, "Color", b, "Base Color")
    sh.bump(n, "Fac", 0.3, target=b)
    return sh.output(b)


def ground(name="Ground", a: Color = "#4f3b2a", b: Color = "#5f6b3a", scale=3.0):
    """흙/잔디 혼합 지면."""
    sh = Shader(name)
    n = sh.node("ShaderNodeTexNoise", Scale=scale, Detail=8.0)
    sh.link(sh.coords("Object"), "Vector", n, "Vector")
    r = sh.ramp([(0.4, a), (0.6, b)])
    sh.link(n, "Fac", r, "Fac")
    bs = sh.bsdf(roughness=0.95)
    sh.link(r, "Color", bs, "Base Color")
    sh.bump(n, "Fac", 0.5, target=bs)
    return sh.output(bs)


def image(name: str, color_path: str, normal_path: str | None = None, roughness_path: str | None = None,
          roughness=0.5):
    """이미지 텍스처 PBR (UV 필요)."""
    sh = Shader(name)
    b = sh.bsdf(roughness=roughness)
    t = sh.node("ShaderNodeTexImage")
    t.image = bpy.data.images.load(color_path, check_existing=True)
    sh.link(t, "Color", b, "Base Color")
    if roughness_path:
        tr = sh.node("ShaderNodeTexImage")
        tr.image = bpy.data.images.load(roughness_path, check_existing=True)
        tr.image.colorspace_settings.name = "Non-Color"
        sh.link(tr, "Color", b, "Roughness")
    if normal_path:
        tn = sh.node("ShaderNodeTexImage")
        tn.image = bpy.data.images.load(normal_path, check_existing=True)
        tn.image.colorspace_settings.name = "Non-Color"
        nm = sh.node("ShaderNodeNormalMap")
        sh.link(tn, "Color", nm, "Color")
        sh.link(nm, "Normal", b, "Normal")
    return sh.output(b)
