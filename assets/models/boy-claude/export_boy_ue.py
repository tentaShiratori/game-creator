"""boy.blend から Unreal Engine 用の boy_ue.fbx を書き出す (boy.blend / boy.fbx は変更しない)。

boy.fbx はアーマチュアに 100 倍のスケールが入るため、UE の IK Retargeter で動きを移すと
根元のスケールが 1 に戻り、モデルが 1/100 に縮む。ここでは 1 単位 = 1cm に焼き込んで書き出す。

    blender -b --factory-startup --python-exit-code 1 --python assets/models/boy-claude/export_boy_ue.py
"""
import os

import bpy
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "boy_ue.fbx")
SCALE = 100.0

bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "boy.blend"))
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == "ARMATURE")
meshes = [o for o in scene.objects if o.type == "MESH" and o.find_armature() == arm]
assert len(meshes) == 1, meshes
for ob in [arm] + meshes:
    assert all(abs(s - 1.0) < 1e-6 for s in ob.matrix_world.to_scale()), ob.name
    ob.data.transform(Matrix.Scale(SCALE, 4))
    ob.location *= SCALE

# ボーンの移動キーは長さなので同じ倍率にする。回転はそのまま
actions = {s.action for t in arm.animation_data.nla_tracks for s in t.strips}
assert {a.name for a in actions} >= {"Idle", "Walk"}, actions
for action in actions:
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    if fc.data_path.endswith(".location"):
                        for k in fc.keyframe_points:
                            k.co.y *= SCALE
                            k.handle_left.y *= SCALE
                            k.handle_right.y *= SCALE

scene.unit_settings.scale_length = 1.0 / SCALE
arm.name = "Armature"  # UE はこの名前の空の親を骨にしないので、Root が骨の根元になる
arm.animation_data.action = None
for track in arm.animation_data.nla_tracks:
    track.mute = False

for ob in scene.objects:
    ob.select_set(ob == arm or ob in meshes)
bpy.context.view_layer.objects.active = arm
bpy.ops.export_scene.fbx(
    filepath=OUT, use_selection=True, object_types={"ARMATURE", "MESH"},
    add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=True,
    bake_anim_simplify_factor=0.0, axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_NONE",
    mesh_smooth_type="FACE", path_mode="COPY", embed_textures=True)

# 読み直して、スケールが 1 で身長が 145cm のままか確かめる
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=OUT)
bpy.context.view_layer.update()
mesh = next(o for o in bpy.data.objects if o.type == "MESH")
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
top = max((mesh.matrix_world @ v.co).z for v in mesh.data.vertices)
print("BONES", len(arm.data.bones), "HEIGHT_M", round(top, 4), "ACTIONS", [a.name for a in bpy.data.actions],
      "ARM_SCALE", tuple(round(s, 4) for s in arm.scale))
assert len(arm.data.bones) == 42 and abs(top - 1.45) < 0.01
print("EXPORT_OK")
