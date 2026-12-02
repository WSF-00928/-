"""Blender 4.2 LTS ~ 5.x 버전 차이를 흡수하는 호환 계층.

다른 모듈은 버전 분기를 직접 하지 않고 반드시 여기 헬퍼를 사용한다.
"""
from __future__ import annotations

import bpy

VERSION = bpy.app.version  # (major, minor, patch)

# Principled BSDF 소켓 별칭: 구버전/약칭 -> 4.x+ 정식 이름
_SOCKET_ALIASES = {
    "Subsurface": "Subsurface Weight",
    "Specular": "Specular IOR Level",
    "Transmission": "Transmission Weight",
    "Clearcoat": "Coat Weight",
    "Clearcoat Roughness": "Coat Roughness",
    "Coat": "Coat Weight",
    "Sheen": "Sheen Weight",
    "Emission": "Emission Color",
}


def socket(node, name: str, output: bool = False):
    """이름(별칭 포함)으로 소켓 조회. 없으면 KeyError."""
    sockets = node.outputs if output else node.inputs
    for candidate in (name, _SOCKET_ALIASES.get(name)):
        if candidate and candidate in sockets:
            return sockets[candidate]
    raise KeyError(f"{node.bl_idname}: socket '{name}' not found "
                   f"(available: {[s.name for s in sockets]})")


def set_input(node, name: str, value) -> None:
    """노드 입력 기본값 설정. 색상은 RGB/RGBA 모두 허용."""
    sock = socket(node, name)
    if hasattr(sock, "default_value"):
        dv = sock.default_value
        if isinstance(value, (tuple, list)) and hasattr(dv, "__len__") and len(dv) == 4 and len(value) == 3:
            value = (*value, 1.0)
        sock.default_value = value


def enum_items(rna_struct, prop: str) -> list[str]:
    return [e.identifier for e in rna_struct.bl_rna.properties[prop].enum_items]


def first_enum(rna_struct, prop: str, *candidates: str) -> str:
    """후보 중 현재 버전에 존재하는 첫 enum 값."""
    items = enum_items(rna_struct, prop)
    for c in candidates:
        if c in items:
            return c
    return items[0]


# ---------------------------------------------------------------- engine
def eevee_id() -> str:
    items = enum_items(bpy.types.RenderSettings, "engine")
    return "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in items else "BLENDER_EEVEE"


# ---------------------------------------------------------------- animation
def fcurves_of(id_data) -> list:
    """오브젝트/데이터블록의 F-Curve 목록 (layered action 4.4+ / legacy 모두)."""
    ad = getattr(id_data, "animation_data", None)
    if not ad or not ad.action:
        return []
    action = ad.action
    slot = getattr(ad, "action_slot", None)
    if slot is not None:
        try:
            from bpy_extras import anim_utils
            bag = anim_utils.action_get_channelbag_for_slot(action, slot)
            return list(bag.fcurves) if bag else []
        except (ImportError, AttributeError):
            pass
    return list(getattr(action, "fcurves", []))


# ---------------------------------------------------------------- compositor
def compositor_tree(scene=None):
    """컴포지터 노드트리 반환 (5.x: node group / 4.x: scene.node_tree).

    반환: (tree, render_layers_node, output_socket_setter)
    output_socket_setter(socket) 로 최종 이미지를 연결한다.
    """
    scene = scene or bpy.context.scene
    if "compositing_node_group" in scene.bl_rna.properties:  # 5.0+
        tree = scene.compositing_node_group
        if tree is None:
            tree = bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
            tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            scene.compositing_node_group = tree
        rl = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers"), None) \
            or tree.nodes.new("CompositorNodeRLayers")
        out = next((n for n in tree.nodes if n.bl_idname == "NodeGroupOutput"), None) \
            or tree.nodes.new("NodeGroupOutput")
        out.location = (900, 0)

        def set_output(sock):
            tree.links.new(sock, out.inputs[0])
        return tree, rl, set_output

    scene.use_nodes = True  # 4.x
    tree = scene.node_tree
    rl = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeRLayers"), None) \
        or tree.nodes.new("CompositorNodeRLayers")
    comp = next((n for n in tree.nodes if n.bl_idname == "CompositorNodeComposite"), None) \
        or tree.nodes.new("CompositorNodeComposite")
    comp.location = (900, 0)

    def set_output(sock):
        tree.links.new(sock, comp.inputs["Image"])
    return tree, rl, set_output


def set_node_option(node, name: str, value) -> None:
    """5.x에서 메뉴 소켓으로 바뀐 노드 옵션(Glare Type 등)을 버전 무관하게 설정."""
    if name in node.inputs:
        node.inputs[name].default_value = value
        return
    prop = {"Type": "glare_type", "Quality": "quality"}.get(name, name.lower().replace(" ", "_"))
    setattr(node, prop, value.upper().replace(" ", "_") if isinstance(value, str) else value)


# ---------------------------------------------------------------- context
def override(obj=None, objects=None):
    """bpy.ops 호출용 컨텍스트 오버라이드 dict. with bpy.context.temp_override(**override(o)):"""
    ctx = {}
    win = bpy.context.window or (bpy.context.window_manager.windows[0]
                                 if bpy.context.window_manager and bpy.context.window_manager.windows else None)
    if win:
        ctx["window"] = win
        area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), None)
        if area:
            ctx["area"] = area
            ctx["region"] = next((r for r in area.regions if r.type == "WINDOW"), None)
    if obj is not None:
        ctx["active_object"] = obj
        ctx["object"] = obj
    # 선택 목록은 명시했을 때만 덮어씀 — 빈 목록 강제는 select_only() 로 고른 선택을 지워
    # use_selection 익스포트가 아무것도 쓰지 않는 버그였음
    if objects is not None or obj is not None:
        sel = objects if objects is not None else [obj]
        ctx["selected_objects"] = sel
        ctx["selected_editable_objects"] = sel
    return ctx


def volume_voxel_size(node, size: float) -> None:
    """Mesh/Points to Volume 해상도를 '복셀 크기' 모드로. 5.x = 메뉴 소켓, 4.x = 노드 속성."""
    if "Resolution Mode" in node.inputs:
        node.inputs["Resolution Mode"].default_value = "Size"
    elif hasattr(node, "resolution_mode"):
        node.resolution_mode = "VOXEL_SIZE"
    sock = next(s for s in node.inputs if s.name == "Voxel Size")
    sock.default_value = size
