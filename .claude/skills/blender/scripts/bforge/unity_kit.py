"""Unity 실사용 키트 — FBX 옆에 '<name>.bforge.json' 매니페스트 생성.

FBX 로는 넘어가지 않는 정보를 Unity 측 BforgeKit(에디터 스크립트)이 재구성하도록 기록한다.
- 재질: Blender 절차적 셰이더(SSS 피부·동적 타이츠·직조 범프 등)는 FBX 에서 기본색만 남거나 회색이 됨
        → 기본색(sRGB)·거칠기·금속성·투명도·발광을 추출해 URP/Built-in Lit 재질로 재생성
- 천: Blender Cloth 시뮬은 FBX 에 없음 → Unity Cloth 로 재구성 (고정 높이·질량·강성 힌트)
- 찢어짐: GN 기반 찢어짐은 정적 메쉬 2종(_Torn) → 지정 시각에 메쉬 교체
- 바람: 풍속/풍향 → Unity Cloth 외력 + 돌풍
- 검증 기대값: 보행 속도·클립 길이·본 수 (Unity 측 판정 기준)

좌표 변환 (unity.export rig_mode='baked' 기준, 실측): Blender (x, y, z) → Unity (−x, z, −y)
  (Blender −Y 정면 → Unity +Z, Blender Z 위 → Unity Y)
"""
from __future__ import annotations

import json
import os

import bpy
from mathutils import Vector


def to_unity(v) -> list[float]:
    return [round(-v[0], 5), round(v[2], 5), round(-v[1], 5)]


def _lin_to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def material_info(m) -> dict:
    """노드 트리에서 대표 PBR 값 추출 (Unity Lit 근사)."""
    info = {"name": m.name, "base_color": [0.8, 0.8, 0.8, 1.0], "roughness": 0.5, "metallic": 0.0,
            "alpha": 1.0, "emission": [0.0, 0.0, 0.0], "emission_strength": 0.0, "role": "opaque"}
    nt = m.node_tree
    if nt is None:
        return info
    nodes = list(nt.nodes)

    def val(node, name, default):
        s = next((x for x in node.inputs if x.name == name or x.identifier == name), None)
        if s is None or not hasattr(s, "default_value"):
            return default
        if s.is_linked:                       # 텍스처/노드 연결 → 기본값 유지(대표값)
            if s.type == "RGBA":
                ramp = next((n for n in nodes if n.bl_idname == "ShaderNodeValToRGB"), None)
                if ramp:                      # 램프 중간색을 대표색으로
                    els = ramp.color_ramp.elements
                    return list(els[len(els) // 2].color)
            return default
        dv = s.default_value
        return list(dv) if hasattr(dv, "__len__") else float(dv)

    bsdf = next((n for n in nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    emis = next((n for n in nodes if n.bl_idname == "ShaderNodeEmission"), None)
    if bsdf is not None:
        bc = val(bsdf, "Base Color", [0.8, 0.8, 0.8, 1.0])
        info["base_color"] = [_lin_to_srgb(c) for c in bc[:3]] + [1.0]
        info["roughness"] = float(val(bsdf, "Roughness", 0.5))
        info["metallic"] = float(val(bsdf, "Metallic", 0.0))
        tw = val(bsdf, "Transmission Weight", 0.0)
        if isinstance(tw, float) and tw > 0.5:
            info["role"], info["alpha"] = "glass", 0.35
    elif emis is not None:
        ec = val(emis, "Color", [1, 1, 1, 1])
        info["base_color"] = [_lin_to_srgb(c) for c in ec[:3]] + [1.0]
        info["emission"] = [_lin_to_srgb(c) for c in ec[:3]]
        info["emission_strength"] = float(val(emis, "Strength", 1.0))
        info["role"] = "emissive"
    if bsdf is not None:                      # Principled 자체 발광 (보스 약점 등)
        es = val(bsdf, "Emission Strength", 0.0)
        if isinstance(es, float) and es > 0:
            ec = val(bsdf, "Emission Color", [0, 0, 0, 1])
            info["emission"] = [_lin_to_srgb(c) for c in ec[:3]]
            info["emission_strength"] = es
    if "bforge_tex" in m:                     # unity.bake_textures 결과 (FBX 폴더 기준 파일명)
        t = m["bforge_tex"]
        info.update({k: str(t[k]) for k in t.keys()})
        info["base_color"] = [1.0, 1.0, 1.0, 1.0]
        info["emission_strength"] = float(m.get("bforge_emission_strength", 0.0))
    if "bforge_color" in m:                   # 셰이더 내부에서 연결된 원색(스타킹 등)
        info["base_color"] = [_lin_to_srgb(c) for c in m["bforge_color"]] + [1.0]
    if "bforge_denier" in m:                  # 스타킹/타이츠: 명목 피복률을 알파로 (시어 → 반투명)
        d = float(m["bforge_denier"])
        cov = max(0.08, min(0.97, 0.15 + 0.0085 * d))
        info["alpha"] = round(min(1.0, cov + 0.35), 3)   # 정면 피복률 + 곡면 가장자리 평균 보정
        info["role"] = "sheer_fabric"
        info["denier"] = d
    if m.name.lower().startswith("skin"):
        info["role"] = "skin"
    return info


def _cloth_info(o) -> dict | None:
    md = next((m for m in o.modifiers if m.type == "CLOTH"), None)
    if md is None:
        return None
    s = md.settings
    pin = s.vertex_group_mass
    pin_above = None
    if pin and pin in o.vertex_groups:
        gi = o.vertex_groups[pin].index
        zs = [(o.matrix_world @ v.co).z for v in o.data.vertices
              if any(g.group == gi and g.weight > 0.99 for g in v.groups)]
        if zs:
            pin_above = round(min(zs), 4)     # Blender Z == Unity Y (루트 원점·스케일 1)
    return {"pin_above_y": pin_above, "mass": s.mass, "stretching_stiffness": min(1.0, s.tension_stiffness / 40),
            "bending_stiffness": min(1.0, s.bending_stiffness / 10), "damping": 0.1}


def write_manifest(fbx_path: str, armature, extra: dict | None = None) -> str:
    """FBX 옆에 <stem>.bforge.json 기록. extra: {'tear': {...}, 'expected': {...}} 등."""
    objs = [o for o in armature.children_recursive if o.type == "MESH"]
    mats = {}
    meshes = []
    for o in objs:
        names = []
        for m in o.data.materials:
            if m is None:
                continue
            mats.setdefault(m.name, material_info(m))
            names.append(m.name)
        meshes.append({"name": o.name, "materials": names, "cloth": _cloth_info(o),
                       "hidden": bool(o.hide_render)})
    sc = bpy.context.scene
    human = "Hips" in armature.data.bones
    clips = armature.get("bforge_clips")
    clips = clips.to_dict() if hasattr(clips, "to_dict") else (clips or {})
    data = {"version": 2, "fbx": os.path.basename(fbx_path), "fps": sc.render.fps,
            "rig": "humanoid" if human else "generic", "root_bone": "root",
            "clips": [{"name": k, "seconds": v["seconds"], "loop": bool(v.get("loop")), "speed_mps": v.get("speed_mps", 0.0),
                       "windup_s": v.get("windup_s", 0.0), "hit_frame": v.get("hit_frame", 0)} for k, v in clips.items()],
            "frames": [sc.frame_start, sc.frame_end], "materials": list(mats.values()), "meshes": meshes,
            "coordinate_note": "Blender (x,y,z) -> Unity (-x, z, -y)"}
    w = sc.get("bforge_wind")
    if w:
        d = Vector(w["dir"])
        data["wind"] = {"speed_mps": w["speed"], "dir_unity": to_unity(d), "gust": w["gust"],
                        "gust_period_s": w["gust_period"], "turbulence": w["turbulence"]}
    if extra:
        data.update(extra)
    path = os.path.splitext(fbx_path)[0] + ".bforge.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return path


def install_kit(unity_project: str, fbx: str | None = None) -> dict:
    """Unity 프로젝트에 키트 설치 (+ 선택: FBX·매니페스트를 Assets/Bforge/Characters 로 복사).

    Assets/Bforge/Runtime/BforgeTearSwap.cs, BforgeWind.cs, BforgeFollowCamera.cs   (런타임)
    Assets/Bforge/Editor/BforgeKit.cs                         (프리팹 빌드·검증, 배치 모드)
    Assets/Editor/BforgeImportPostprocessor.cs                (Humanoid 판정·본 이름 매핑·축 변환 — 필수)
    """
    import shutil
    kit = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "unity")
    done = {}
    for sub, names in (("Runtime", ("BforgeTearSwap.cs", "BforgeWind.cs", "BforgeFollowCamera.cs", "BforgeStateDemo.cs")),
                       ("Editor", ("BforgeKit.cs",))):
        dst = os.path.join(unity_project, "Assets", "Bforge", sub)
        os.makedirs(dst, exist_ok=True)
        for n in names:
            shutil.copyfile(os.path.join(kit, sub, n), os.path.join(dst, n))
            done[n] = os.path.join(dst, n)
    from . import unity
    done["BforgeImportPostprocessor.cs"] = unity.install_editor_script(unity_project)
    if fbx:
        dst = os.path.join(unity_project, "Assets", "Bforge", "Characters")
        os.makedirs(dst, exist_ok=True)
        man = os.path.splitext(fbx)[0] + ".bforge.json"
        extra = []
        if os.path.exists(man):                 # 매니페스트가 참조하는 텍스처도 함께 복사
            with open(man, encoding="utf-8") as f:
                md = json.load(f)
            for mt in md.get("materials", []):
                extra += [mt[k] for k in ("tex_albedo", "tex_normal", "tex_metal_smooth", "tex_emission") if mt.get(k)]
        for src in [fbx, man] + [os.path.join(os.path.dirname(fbx), x) for x in extra]:
            shutil.copyfile(src, os.path.join(dst, os.path.basename(src)))
            done[os.path.basename(src)] = os.path.join(dst, os.path.basename(src))
    return done


def install_terrain(unity_project: str, terrain_manifest: str) -> dict:
    """terrain.export_unity 결과(<name>.bforge_terrain.json + RAW/PNG/CSV/소품 FBX)를 Assets/Bforge/Terrains/<name>/src 로 복사.
    이후 배치: -executeMethod Bforge.EditorTools.BforgeKit.BatchBuildTerrain -bforgeTerrain <복사된 json 경로>
    [-bforgePrefab Assets/Bforge/Prefabs/<보스>.prefab]  → TerrainData + <name>_Arena.unity + 보고서."""
    import shutil
    with open(terrain_manifest, encoding="utf-8") as f:
        m = json.load(f)
    src = os.path.dirname(terrain_manifest)
    dst = os.path.join(unity_project, "Assets", "Bforge", "Terrains", m["name"], "src")
    os.makedirs(dst, exist_ok=True)
    done = {}
    for fn in [os.path.basename(terrain_manifest), m["heightmap"], m["splatmap"], m.get("trees_csv"), m.get("tree_mesh")]:
        if fn:
            shutil.copyfile(os.path.join(src, fn), os.path.join(dst, fn))
            done[fn] = os.path.join(dst, fn)
    done["assets_manifest"] = f"Assets/Bforge/Terrains/{m['name']}/src/{os.path.basename(terrain_manifest)}"
    return done
