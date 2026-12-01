"""씬 리포트: 요구사항 대조 검증용 JSON 요약 (오브젝트/재질/모디파이어/애니/물리/라이트/렌더)."""
from __future__ import annotations

import json

import bpy

from .compat import fcurves_of
from .core import bounds, scene


def _r(v, n=3):
    return [round(x, n) for x in v]


def _anim(id_data) -> dict | None:
    fcs = fcurves_of(id_data)
    if not fcs:
        return None
    paths = sorted({f"{fc.data_path}[{fc.array_index}]" for fc in fcs})
    frames = [kp.co.x for fc in fcs for kp in fc.keyframe_points]
    mods = sorted({m.type for fc in fcs for m in fc.modifiers})
    return {"channels": paths[:20], "n_channels": len(paths),
            "frame_range": [min(frames), max(frames)] if frames else None, "fcurve_modifiers": mods}


def _material(m) -> dict:
    info = {"name": m.name}
    if m.node_tree:
        info["nodes"] = sorted({n.bl_idname.replace("ShaderNode", "") for n in m.node_tree.nodes})
        info["n_nodes"] = len(m.node_tree.nodes)
    for k in m.keys():
        if k.startswith("bforge_"):
            info[k] = m[k]
    return info


def collect() -> dict:
    sc = scene()
    objs = []
    for o in sc.objects:
        e = {"name": o.name, "type": o.type, "loc": _r(o.location), "rot_deg": _r([x * 57.2958 for x in o.rotation_euler], 1),
             "scale": _r(o.scale), "parent": o.parent.name if o.parent else None,
             "collections": [c.name for c in o.users_collection], "hidden_render": o.hide_render}
        if o.type == "MESH":
            me = o.data
            e["mesh"] = {"verts": len(me.vertices), "faces": len(me.polygons),
                         "shape_keys": [k.name for k in me.shape_keys.key_blocks] if me.shape_keys else [],
                         "vertex_groups": [g.name for g in o.vertex_groups][:15]}
            mn, mx = bounds(o)
            e["dims"] = _r(mx - mn)
        if o.type in ("MESH", "CURVE", "FONT") and o.data.materials:
            e["materials"] = [m.name for m in o.data.materials if m]
        if o.modifiers:
            e["modifiers"] = [f"{m.name}:{m.type}" for m in o.modifiers]
        if o.constraints:
            e["constraints"] = [c.type for c in o.constraints]
        if o.particle_systems:
            e["particles"] = [{"name": p.settings.name, "count": p.settings.count,
                               "frames": [p.settings.frame_start, p.settings.frame_end],
                               "render": p.settings.render_type} for p in o.particle_systems]
        if o.rigid_body:
            e["rigid_body"] = {"type": o.rigid_body.type, "mass": o.rigid_body.mass}
        if o.type == "LIGHT":
            e["light"] = {"type": o.data.type, "energy": o.data.energy, "color": _r(o.data.color)}
        if o.type == "CAMERA":
            e["camera"] = {"lens": o.data.lens, "dof": o.data.dof.use_dof}
        if o.type == "ARMATURE":
            e["bones"] = [b.name for b in o.data.bones]
        a = _anim(o)
        if a:
            e["animation"] = a
        if o.type in ("LIGHT", "CAMERA") and _anim(o.data):
            e["data_animation"] = _anim(o.data)
        if o.type == "MESH" and o.data.shape_keys and _anim(o.data.shape_keys):
            e["shape_key_animation"] = _anim(o.data.shape_keys)
        if o.field and o.field.type != "NONE":
            e["force_field"] = {"type": o.field.type, "strength": o.field.strength}
        objs.append(e)

    world = None
    if sc.world and sc.world.node_tree:
        world = sorted({n.bl_idname.replace("ShaderNode", "") for n in sc.world.node_tree.nodes})
    r = sc.render
    comp = None
    tree = getattr(sc, "compositing_node_group", None) or getattr(sc, "node_tree", None)
    if tree:
        comp = sorted({n.bl_idname.replace("CompositorNode", "") for n in tree.nodes})
    return {
        "blender": bpy.app.version_string,
        "frames": [sc.frame_start, sc.frame_end], "fps": r.fps,
        "render": {"engine": r.engine, "res": [r.resolution_x, r.resolution_y, r.resolution_percentage],
                   "camera": sc.camera.name if sc.camera else None,
                   "view_transform": sc.view_settings.view_transform,
                   "motion_blur": r.use_motion_blur},
        "world_nodes": world, "compositor": comp,
        "counts": {t: sum(1 for o in sc.objects if o.type == t) for t in sorted({o.type for o in sc.objects})},
        "materials": [_material(m) for m in bpy.data.materials if m.users],
        "objects": objs,
    }


def dump(path: str | None = None) -> str:
    data = json.dumps(collect(), ensure_ascii=False, indent=1, default=str)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(data)
    return data
