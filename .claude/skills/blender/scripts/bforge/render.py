"""카메라/렌더 설정/출력."""
from __future__ import annotations

import math
import os

import bpy

from .compat import eevee_id, enum_items
from .core import Vec3, look_at, new_object, scene


def camera(name="Camera", loc: Vec3 = (7, -7, 5), target: Vec3 | bpy.types.Object = (0, 0, 1), lens=50.0,
           dof_target=None, fstop=2.8, ortho_scale: float | None = None, active=True, track=False):
    """카메라 생성. track=True 면 Track To 제약으로 target 을 계속 주시(애니메이션용)."""
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.clip_end = 1000
    if ortho_scale:
        data.type, data.ortho_scale = "ORTHO", ortho_scale
    obj = new_object(name, data, None, loc)
    if track and isinstance(target, bpy.types.Object):
        from .anim import track_to
        track_to(obj, target)
    else:
        look_at(obj, target)
    if dof_target is not None:
        data.dof.use_dof = True
        if isinstance(dof_target, bpy.types.Object):
            data.dof.focus_object = dof_target
        else:
            data.dof.focus_distance = float(dof_target)
        data.dof.aperture_fstop = fstop
    if active:
        scene().camera = obj
    return obj


def frame_objects(cam, objs, margin=1.15):
    """오브젝트들이 화면에 꽉 차도록 카메라 거리 자동 조정 (방향 유지)."""
    from mathutils import Vector
    from .core import bounds
    bpy.context.view_layer.update()
    pts = []
    for o in objs:
        mn, mx = bounds(o)
        pts += [mn, mx]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center, radius = (mn + mx) / 2, (mx - mn).length / 2
    fov = cam.data.angle
    dist = radius * margin / math.sin(fov / 2)
    direction = (cam.location - center).normalized()
    cam.location = center + direction * dist
    look_at(cam, center)
    return center


def setup(engine="CYCLES", samples=128, res=(1920, 1080), pct=100, denoise=True, fps: int | None = None,
          view="AgX", look: str | None = None, exposure=0.0, transparent=False, motion_blur=False,
          device="AUTO"):
    """engine: CYCLES | EEVEE | WORKBENCH. view: AgX|Filmic|Standard. look 예: 'AgX - Punchy'."""
    sc = scene()
    r = sc.render
    eng = engine.upper()
    r.engine = {"CYCLES": "CYCLES", "EEVEE": eevee_id(), "WORKBENCH": "BLENDER_WORKBENCH"}[eng]
    r.resolution_x, r.resolution_y = res
    r.resolution_percentage = pct
    r.film_transparent = transparent
    r.use_motion_blur = motion_blur
    if fps:
        r.fps = fps
    gpu = _has_gpu() if device == "AUTO" else device == "GPU"
    if hasattr(r, "compositor_device"):  # GPU 없는 환경에서 GPU 컴포지터는 크래시
        r.compositor_device = "GPU" if gpu else "CPU"
    if eng == "CYCLES":
        c = sc.cycles
        c.samples = samples
        c.use_denoising = denoise
        c.use_adaptive_sampling = True
        c.device = "GPU" if gpu else "CPU"
    elif eng == "EEVEE":
        e = sc.eevee
        e.taa_render_samples = samples
        for prop, val in (("use_raytracing", True), ("use_shadows", True), ("use_gtao", True),
                          ("use_bloom", True), ("use_volumetric_shadows", True)):
            if hasattr(e, prop):
                setattr(e, prop, val)
    vs = sc.view_settings
    try:
        vs.view_transform = view
        if look:
            vs.look = look
    except TypeError:
        pass
    vs.exposure = exposure


def _has_gpu() -> bool:
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dt in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            if dt in enum_items(prefs, "compute_device_type"):
                prefs.compute_device_type = dt
                prefs.get_devices()
                if any(d.type == dt for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = d.type == dt
                    return True
    except (KeyError, AttributeError, TypeError, RuntimeError):
        pass
    return False


def _output_format(r, fmt: str) -> None:
    """출력 포맷 설정. 5.x 는 media_type(IMAGE/VIDEO) 을 먼저 바꿔야 해당 포맷을 고를 수 있음
    (--video 후 --final 에서 'enum "PNG" not found in ('FFMPEG')' 오류였음)."""
    im = r.image_settings
    if hasattr(im, "media_type"):
        want = "VIDEO" if fmt == "FFMPEG" else "IMAGE"
        if im.media_type != want:
            im.media_type = want
    im.file_format = fmt


def still(path: str, frame: int | None = None) -> str:
    sc = scene()
    if frame is not None:
        sc.frame_set(frame)
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    _output_format(sc.render, "PNG")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def animation(path_prefix: str, video=False, start: int | None = None, end: int | None = None,
              step: int = 1) -> str:
    """애니메이션 렌더. video=True 면 MP4(H.264), 아니면 PNG 시퀀스."""
    sc = scene()
    r = sc.render
    if start is not None:
        sc.frame_start = start
    if end is not None:
        sc.frame_end = end
    sc.frame_step = step
    os.makedirs(os.path.dirname(os.path.abspath(path_prefix)), exist_ok=True)
    r.filepath = os.path.abspath(path_prefix)
    if video:
        _output_format(r, "FFMPEG")
        r.ffmpeg.format, r.ffmpeg.codec = "MPEG4", "H264"
        r.ffmpeg.constant_rate_factor = "HIGH"
    else:
        _output_format(r, "PNG")
    bpy.ops.render.render(animation=True)
    return r.filepath


def save(path: str) -> str:
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    return path


def export(path: str, selection: list | None = None, apply_modifiers=True, animation=True) -> str:
    """확장자로 포맷 결정: .glb/.gltf/.fbx/.obj/.usd(c/z)/.abc/.stl"""
    from .compat import override
    from .core import select_only
    ext = os.path.splitext(path)[1].lower()
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    use_sel = selection is not None
    sel = None
    if use_sel:
        sel = []
        for o in selection:
            sel.append(o)
            sel.extend(o.children_recursive)
        select_only(sel)
    with bpy.context.temp_override(**override(objects=sel)):
        if ext in (".glb", ".gltf"):
            # glTF 의 use_selection 은 창 없는(백그라운드) 실행에서 선택을 읽지 못해 빈 파일이 됨
            # → 대상만 담은 임시 컬렉션을 활성 컬렉션으로 지정해 use_active_collection 으로 내보냄
            fmt = "GLB" if ext == ".glb" else "GLTF_SEPARATE"
            if use_sel:
                vl = bpy.context.view_layer
                tmp = bpy.data.collections.new("_bforge_export")
                bpy.context.scene.collection.children.link(tmp)
                for o in sel:
                    tmp.objects.link(o)
                prev = vl.active_layer_collection
                vl.active_layer_collection = vl.layer_collection.children[tmp.name]
                try:
                    bpy.ops.export_scene.gltf(filepath=path, use_active_collection=True, export_apply=apply_modifiers,
                                              export_animations=animation, export_format=fmt)
                finally:
                    vl.active_layer_collection = prev
                    bpy.data.collections.remove(tmp)
            else:
                bpy.ops.export_scene.gltf(filepath=path, export_apply=apply_modifiers,
                                          export_animations=animation, export_format=fmt)
        elif ext == ".fbx":
            bpy.ops.export_scene.fbx(filepath=path, use_selection=use_sel, apply_unit_scale=True,
                                     use_mesh_modifiers=apply_modifiers, bake_anim=animation,
                                     add_leaf_bones=False)
        elif ext == ".obj":
            bpy.ops.wm.obj_export(filepath=path, export_selected_objects=use_sel,
                                  apply_modifiers=apply_modifiers)
        elif ext in (".usd", ".usdc", ".usda", ".usdz"):
            bpy.ops.wm.usd_export(filepath=path, selected_objects_only=use_sel)
        elif ext == ".abc":
            bpy.ops.wm.alembic_export(filepath=path, selected=use_sel)
        elif ext == ".stl":
            bpy.ops.wm.stl_export(filepath=path, export_selected_objects=use_sel)
        else:
            raise ValueError(f"unsupported export format: {ext}")
    return path
