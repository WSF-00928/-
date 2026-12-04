"""플러그인 아이콘(1024² PNG) — Cinderwing 이 비행 포즈로 어두운 배경 위에. 출력: .claude-plugin/icon.png"""
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
set_frames(1, 120, fps=30)
P = {"name": "Cinderwing", "kind": "boss", "body": "dragon", "role": "brute", "element": "fire", "scale": 2.5,
     "traits": ["wrathful"], "story": "화산 위 하늘을 나는 분노의 용."}
spec = persona.design(P)
arm, body = creature.build_from_spec(spec, P["name"], loc=(0, 0, 0))
clips = creature.all_clips(arm, spec["clips"])
arm.animation_data.action = bpy.data.actions[clips["fly"]["action"]]
scene().frame_set(6)
key = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN"))
scene().collection.objects.link(key); key.data.energy = 5.5; key.rotation_euler = (0.7, 0.2, 0.9)
rim = bpy.data.objects.new("Rim", bpy.data.lights.new("Rim", "AREA"))
scene().collection.objects.link(rim); rim.data.energy = 3000; rim.data.size = 6
rim.data.color = (1.0, 0.45, 0.15); rim.location = (-6, 8, 6); rim.rotation_euler = (-0.9, 0, 3.6)
w = scene().world or bpy.data.worlds.new("W"); scene().world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.09, 0.05, 0.05, 1)
from mathutils import Vector
dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg)
pts = [ev.matrix_world @ v.co for v in ev.to_mesh().vertices]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
c = (lo + hi) / 2; r = (hi - lo).length / 2
d = Vector((-0.55, -0.75, 0.35)).normalized()                 # 정면 3/4 (몸 앞 = -Y), 살짝 위에서
render.camera("Cam", loc=tuple(c + d * r * 2.6), target=tuple(c), lens=50)
rim.location = tuple(c + Vector((4, 7, 5)))
render.setup("CYCLES", 64, (1024, 1024), fps=30, view="AgX")
scene().render.filepath = os.path.join(ROOT, ".claude-plugin", "icon.png")
bpy.ops.render.render(write_still=True)
RESULT = {"icon": scene().render.filepath}
