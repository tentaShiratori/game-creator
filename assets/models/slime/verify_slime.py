"""書き出した slime.fbx を読み戻し、大きさ・向き・アニメーションを確認する。

  blender -b --factory-startup --python-exit-code 1 --python assets/models/slime/verify_slime.py
"""

import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS = {"Idle", "Walk", "Attack", "Spit", "Hit", "Faint"}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=os.path.join(HERE, "slime.fbx"))
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
mesh = next(o for o in bpy.data.objects if o.type == "MESH")
actions = {a.name.split("|")[-1]: a for a in bpy.data.actions}


def points():
    bpy.context.view_layer.update()
    evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]


assert set(actions) == CLIPS, sorted(actions)
arm.animation_data.action = actions["Idle"]
bpy.context.scene.frame_set(int(actions["Idle"].frame_range[0]))
pts = points()
size = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
assert 0.75 < size[0] < 0.95 and 0.75 < size[1] < 0.95 and 0.55 < size[2] < 0.65, size
assert abs(min(p.z for p in pts)) < 0.01, "足元が原点にない"
mouth = arm.matrix_world @ arm.data.bones["Mouth"].head_local
assert mouth.y < -0.3, f"正面が -Y ではない: {mouth}"
for v in mesh.data.vertices:
    total = sum(g.weight for g in v.groups)
    assert abs(total - 1) < 0.01, f"頂点 {v.index} の重みが {total}"

heights = {}
for name, action in actions.items():
    arm.animation_data.action = action
    tops = []
    for frame in range(int(action.frame_range[0]), int(action.frame_range[1]) + 1):
        bpy.context.scene.frame_set(frame)
        tops.append(max(p.z for p in points()))
    heights[name] = tops
for name in ("Idle", "Walk"):
    assert abs(heights[name][0] - heights[name][-1]) < 0.002, f"{name} がループしない"
assert max(heights["Walk"]) - min(heights["Walk"]) > 0.15, "Walk が動いていない"
assert heights["Faint"][-1] < 0.25, "Faint がつぶれていない"
print("SIZE", [round(s, 3) for s in size], "CLIPS", {k: len(v) for k, v in heights.items()})
print("VERIFY_OK")
