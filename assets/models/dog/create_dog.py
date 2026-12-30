"""
簡単なローポリ犬モデルを Blender で生成する。

使い方:
  blender --background --python assets/models/dog/create_dog.py

出力 (このスクリプトと同じフォルダ):
  dog.blend / dog.fbx / dog.glb
  preview/three_quarter.png, side.png, front.png
"""

from __future__ import annotations

import math
import os
from mathutils import Euler, Vector

import bpy


OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PREVIEW_DIR = os.path.join(OUT_DIR, "preview")

# ゲーム向け: 原点は足元、前方向は Blender の -Y。
# 体長およそ 0.9m、頭頂およそ 0.62m の小型犬サイズ。


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures, bpy.data.cameras, bpy.data.lights, bpy.data.actions):
        for item in list(block):
            block.remove(item)


def make_material(name: str, color: tuple[float, float, float], roughness: float = 0.55) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    elif "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.25
    return mat


def assign_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def shade_smooth(obj: bpy.types.Object) -> None:
    mesh = obj.data
    for poly in mesh.polygons:
        poly.use_smooth = True
    if hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(60)


def apply_trs(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)


def add_uv_sphere(name: str, location, scale, mat, segments=16, rings=10) -> bpy.types.Object:
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments,
        ring_count=rings,
        radius=1.0,
        location=location,
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name
    obj.scale = scale
    apply_trs(obj)
    assign_material(obj, mat)
    shade_smooth(obj)
    return obj


def add_cylinder(name: str, location, scale, mat, vertices=10, rotation=(0.0, 0.0, 0.0)) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices,
        radius=1.0,
        depth=2.0,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name
    obj.scale = scale
    apply_trs(obj)
    assign_material(obj, mat)
    shade_smooth(obj)
    return obj


def add_cone(name: str, location, scale, mat, vertices=8, rotation=(0.0, 0.0, 0.0)) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices,
        radius1=1.0,
        radius2=0.08,
        depth=2.0,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name
    obj.scale = scale
    apply_trs(obj)
    assign_material(obj, mat)
    shade_smooth(obj)
    return obj


def look_at(obj: bpy.types.Object, target: Vector) -> None:
    direction = target - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def create_armature() -> bpy.types.Object:
    bpy.ops.object.armature_add(enter_editmode=True, location=(0.0, 0.0, 0.0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "DogArmature"
    arm = arm_obj.data
    arm.name = "DogArmature"
    arm.display_type = "OCTAHEDRAL"

    bones = arm.edit_bones
    root = bones[0]
    root.name = "Root"
    root.head = (0.0, 0.0, 0.0)
    root.tail = (0.0, 0.0, 0.08)

    def bone(name, head, tail, parent, connect=False):
        b = bones.new(name)
        b.head = head
        b.tail = tail
        b.parent = parent
        b.use_connect = connect
        return b

    spine = bone("Spine", (0.0, 0.06, 0.28), (0.0, -0.08, 0.30), root)
    chest = bone("Chest", (0.0, -0.08, 0.30), (0.0, -0.18, 0.34), spine, True)
    neck = bone("Neck", (0.0, -0.18, 0.34), (0.0, -0.28, 0.44), chest, True)
    head = bone("Head", (0.0, -0.28, 0.44), (0.0, -0.44, 0.46), neck, True)
    bone("Ear.L", (0.08, -0.28, 0.54), (0.11, -0.27, 0.68), head)
    bone("Ear.R", (-0.08, -0.28, 0.54), (-0.11, -0.27, 0.68), head)
    tail1 = bone("Tail.01", (0.0, 0.26, 0.34), (0.0, 0.34, 0.42), spine)
    bone("Tail.02", (0.0, 0.34, 0.42), (0.0, 0.38, 0.50), tail1, True)

    bone("FrontLeg.L", (0.085, -0.13, 0.24), (0.085, -0.13, 0.03), chest)
    bone("FrontLeg.R", (-0.085, -0.13, 0.24), (-0.085, -0.13, 0.03), chest)
    bone("BackLeg.L", (0.085, 0.15, 0.24), (0.085, 0.15, 0.03), spine)
    bone("BackLeg.R", (-0.085, 0.15, 0.24), (-0.085, 0.15, 0.03), spine)

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def bind_to_bone(obj: bpy.types.Object, arm_obj: bpy.types.Object, bone_name: str) -> None:
    obj.parent = arm_obj
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    vg = obj.vertex_groups.new(name=bone_name)
    vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")


def iter_action_fcurves(action: bpy.types.Action):
    if hasattr(action, "fcurves"):
        yield from action.fcurves
        return
    for layer in action.layers:
        for strip in layer.strips:
            bags = getattr(strip, "channelbags", None)
            if bags is None and hasattr(strip, "channelbag"):
                bags = [strip.channelbag]
            if not bags:
                continue
            for bag in bags:
                yield from bag.fcurves


def set_bezier(action: bpy.types.Action) -> None:
    for fcurve in iter_action_fcurves(action):
        for kp in fcurve.keyframe_points:
            kp.interpolation = "BEZIER"


def insert_rot(pose_bone, frame: int, euler_xyz) -> None:
    pose_bone.rotation_mode = "XYZ"
    pose_bone.rotation_euler = Euler(euler_xyz)
    pose_bone.keyframe_insert(data_path="rotation_euler", frame=frame)


def insert_loc(pose_bone, frame: int, loc) -> None:
    pose_bone.location = loc
    pose_bone.keyframe_insert(data_path="location", frame=frame)


def make_idle_action(arm_obj: bpy.types.Object) -> bpy.types.Action:
    action = bpy.data.actions.new("Idle")
    arm_obj.animation_data_create()
    arm_obj.animation_data.action = action
    pb = arm_obj.pose.bones

    frames = (1, 13, 25, 37, 49)
    tail_z = (0.0, 0.35, 0.0, -0.35, 0.0)
    head_z = (0.0, 0.06, 0.0, -0.06, 0.0)
    chest_z = (0.0, 0.012, 0.0, 0.012, 0.0)
    rest_bones = (
        "Root",
        "Spine",
        "Chest",
        "Neck",
        "Head",
        "Ear.L",
        "Ear.R",
        "Tail.01",
        "Tail.02",
        "FrontLeg.L",
        "FrontLeg.R",
        "BackLeg.L",
        "BackLeg.R",
    )
    for i, frame in enumerate(frames):
        for name in rest_bones:
            insert_rot(pb[name], frame, (0.0, 0.0, 0.0))
            insert_loc(pb[name], frame, (0.0, 0.0, 0.0))
        insert_rot(pb["Tail.01"], frame, (0.15, 0.0, tail_z[i]))
        insert_rot(pb["Tail.02"], frame, (0.1, 0.0, tail_z[i] * 0.6))
        insert_rot(pb["Head"], frame, (0.04, 0.0, head_z[i]))
        insert_rot(pb["Ear.L"], frame, (0.0, 0.08 if i % 2 else -0.04, 0.0))
        insert_rot(pb["Ear.R"], frame, (0.0, -0.08 if i % 2 else 0.04, 0.0))
        insert_loc(pb["Chest"], frame, (0.0, 0.0, chest_z[i]))

    set_bezier(action)
    action.use_cyclic = True
    return action


def make_walk_action(arm_obj: bpy.types.Object) -> bpy.types.Action:
    action = bpy.data.actions.new("Walk")
    arm_obj.animation_data.action = action
    pb = arm_obj.pose.bones

    # 対角の足を振る、簡単な 24 フレーム歩き。
    keys = (
        (1, 0.45, -0.45, 0.02),
        (7, 0.0, 0.0, 0.0),
        (13, -0.45, 0.45, 0.02),
        (19, 0.0, 0.0, 0.0),
        (25, 0.45, -0.45, 0.02),
    )
    for frame, swing_a, swing_b, bob in keys:
        insert_rot(pb["FrontLeg.L"], frame, (swing_a, 0.0, 0.0))
        insert_rot(pb["BackLeg.R"], frame, (swing_a, 0.0, 0.0))
        insert_rot(pb["FrontLeg.R"], frame, (swing_b, 0.0, 0.0))
        insert_rot(pb["BackLeg.L"], frame, (swing_b, 0.0, 0.0))
        insert_loc(pb["Root"], frame, (0.0, 0.0, bob))
        insert_rot(pb["Spine"], frame, (0.04 if bob else 0.0, 0.0, 0.08 if swing_a > 0 else -0.08))
        insert_rot(pb["Tail.01"], frame, (0.2, 0.0, 0.25 if swing_a > 0 else -0.25))
        insert_rot(pb["Head"], frame, (0.02, 0.0, 0.0))

    set_bezier(action)
    action.use_cyclic = True
    return action


def stash_action(arm_obj: bpy.types.Object, action: bpy.types.Action) -> None:
    track = arm_obj.animation_data.nla_tracks.new()
    track.name = action.name
    start = int(action.frame_range[0])
    track.strips.new(action.name, start, action)


def count_triangles(objects) -> int:
    total = 0
    for obj in objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
    return total


def setup_world() -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    world = bpy.data.worlds.new("DogWorld")
    scene.world = world
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.72, 0.90, 1.0)
    bg.inputs[1].default_value = 0.55

    bpy.ops.object.light_add(type="SUN", location=(2.5, -3.0, 5.0))
    sun = bpy.context.active_object
    sun.name = "Sun"
    sun.data.energy = 2.4
    sun.rotation_euler = (math.radians(45), math.radians(15), math.radians(30))

    bpy.ops.object.light_add(type="AREA", location=(-2.2, -1.4, 2.4))
    fill = bpy.context.active_object
    fill.name = "Fill"
    fill.data.energy = 40.0
    fill.data.size = 3.0
    look_at(fill, Vector((0.0, -0.1, 0.3)))

    ground_mat = make_material("Ground", (0.42, 0.62, 0.38), roughness=0.9)
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "PreviewGround"
    assign_material(ground, ground_mat)


def add_camera(name: str, location, target) -> bpy.types.Object:
    bpy.ops.object.camera_add(location=location)
    cam = bpy.context.active_object
    cam.name = name
    cam.data.lens = 50
    look_at(cam, Vector(target))
    return cam


def render_preview(camera: bpy.types.Object, filename: str) -> None:
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.filepath = os.path.join(PREVIEW_DIR, filename)
    bpy.ops.render.render(write_still=True)


def export_assets(mesh_objects, arm_obj) -> None:
    blend_path = os.path.join(OUT_DIR, "dog.blend")
    fbx_path = os.path.join(OUT_DIR, "dog.fbx")
    glb_path = os.path.join(OUT_DIR, "dog.glb")

    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    for obj in mesh_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj

    bpy.ops.export_scene.fbx(
        filepath=fbx_path,
        use_selection=True,
        object_types={"ARMATURE", "MESH"},
        add_leaf_bones=False,
        bake_anim=True,
        bake_anim_use_all_actions=True,
        bake_anim_use_nla_strips=True,
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_ALL",
        path_mode="AUTO",
    )
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_nla_strips=True,
        export_yup=True,
    )


def build_dog():
    fur = make_material("Fur", (0.90, 0.46, 0.16))
    fur_dark = make_material("FurDark", (0.55, 0.26, 0.10))
    cream = make_material("Cream", (0.96, 0.90, 0.78))
    black = make_material("Black", (0.06, 0.05, 0.05), roughness=0.35)
    white = make_material("White", (0.98, 0.98, 0.97), roughness=0.3)
    pink = make_material("Tongue", (0.90, 0.45, 0.50), roughness=0.4)
    collar = make_material("Collar", (0.18, 0.42, 0.78), roughness=0.45)

    parts = []

    body = add_uv_sphere("Body", (0.0, 0.02, 0.30), (0.158, 0.30, 0.138), fur, 16, 10)
    chest = add_uv_sphere("Chest", (0.0, -0.12, 0.30), (0.148, 0.15, 0.132), fur, 14, 10)
    belly = add_uv_sphere("Belly", (0.0, 0.00, 0.23), (0.12, 0.22, 0.08), cream, 12, 8)
    rump = add_uv_sphere("Rump", (0.0, 0.18, 0.305), (0.145, 0.14, 0.128), fur, 14, 10)
    neck = add_uv_sphere("NeckMesh", (0.0, -0.24, 0.38), (0.095, 0.09, 0.095), fur, 12, 8)
    parts += [
        (body, "Spine"),
        (chest, "Chest"),
        (belly, "Spine"),
        (rump, "Spine"),
        (neck, "Neck"),
    ]

    head = add_uv_sphere("Head", (0.0, -0.34, 0.47), (0.145, 0.14, 0.135), fur, 16, 10)
    cheek_l = add_uv_sphere("Cheek.L", (0.085, -0.38, 0.43), (0.055, 0.055, 0.05), cream, 10, 8)
    cheek_r = add_uv_sphere("Cheek.R", (-0.085, -0.38, 0.43), (0.055, 0.055, 0.05), cream, 10, 8)
    muzzle = add_uv_sphere("Muzzle", (0.0, -0.47, 0.42), (0.07, 0.085, 0.055), cream, 12, 8)
    nose = add_uv_sphere("Nose", (0.0, -0.545, 0.435), (0.026, 0.02, 0.018), black, 10, 8)
    tongue = add_uv_sphere("Tongue", (0.0, -0.505, 0.385), (0.024, 0.035, 0.01), pink, 8, 6)

    eye_l = add_uv_sphere("Eye.L", (0.052, -0.455, 0.50), (0.026, 0.016, 0.03), black, 10, 8)
    eye_r = add_uv_sphere("Eye.R", (-0.052, -0.455, 0.50), (0.026, 0.016, 0.03), black, 10, 8)
    shine_l = add_uv_sphere("EyeShine.L", (0.060, -0.466, 0.510), (0.008, 0.005, 0.008), white, 8, 6)
    shine_r = add_uv_sphere("EyeShine.R", (-0.044, -0.466, 0.510), (0.008, 0.005, 0.008), white, 8, 6)
    brow_l = add_uv_sphere("Brow.L", (0.055, -0.44, 0.535), (0.028, 0.014, 0.01), fur_dark, 8, 6)
    brow_r = add_uv_sphere("Brow.R", (-0.055, -0.44, 0.535), (0.028, 0.014, 0.01), fur_dark, 8, 6)

    ear_l = add_cone(
        "Ear.L",
        (0.095, -0.30, 0.60),
        (0.05, 0.035, 0.085),
        fur_dark,
        vertices=7,
        rotation=(math.radians(8), math.radians(-16), math.radians(-6)),
    )
    ear_r = add_cone(
        "Ear.R",
        (-0.095, -0.30, 0.60),
        (0.05, 0.035, 0.085),
        fur_dark,
        vertices=7,
        rotation=(math.radians(8), math.radians(16), math.radians(6)),
    )
    ear_in_l = add_cone(
        "EarInner.L",
        (0.092, -0.312, 0.595),
        (0.028, 0.016, 0.055),
        cream,
        vertices=6,
        rotation=(math.radians(8), math.radians(-16), math.radians(-6)),
    )
    ear_in_r = add_cone(
        "EarInner.R",
        (-0.092, -0.312, 0.595),
        (0.028, 0.016, 0.055),
        cream,
        vertices=6,
        rotation=(math.radians(8), math.radians(16), math.radians(6)),
    )

    collar_obj = add_cylinder(
        "Collar",
        (0.0, -0.25, 0.395),
        (0.10, 0.10, 0.016),
        collar,
        vertices=12,
        rotation=(math.radians(70), 0.0, 0.0),
    )

    parts += [
        (head, "Head"),
        (cheek_l, "Head"),
        (cheek_r, "Head"),
        (muzzle, "Head"),
        (nose, "Head"),
        (tongue, "Head"),
        (eye_l, "Head"),
        (eye_r, "Head"),
        (shine_l, "Head"),
        (shine_r, "Head"),
        (brow_l, "Head"),
        (brow_r, "Head"),
        (ear_l, "Ear.L"),
        (ear_r, "Ear.R"),
        (ear_in_l, "Ear.L"),
        (ear_in_r, "Ear.R"),
        (collar_obj, "Neck"),
    ]

    def add_leg(side: str, x: float, y: float, bone: str):
        upper = add_cylinder(
            f"LegUpper.{side}",
            (x, y, 0.155),
            (0.040, 0.040, 0.075),
            fur,
            vertices=8,
        )
        lower = add_cylinder(
            f"LegLower.{side}",
            (x, y, 0.065),
            (0.032, 0.032, 0.045),
            cream,
            vertices=8,
        )
        paw = add_uv_sphere(
            f"Paw.{side}",
            (x, y - 0.01, 0.026),
            (0.044, 0.052, 0.026),
            cream,
            10,
            6,
        )
        parts.append((upper, bone))
        parts.append((lower, bone))
        parts.append((paw, bone))

    add_leg("FL", 0.085, -0.13, "FrontLeg.L")
    add_leg("FR", -0.085, -0.13, "FrontLeg.R")
    add_leg("BL", 0.085, 0.15, "BackLeg.L")
    add_leg("BR", -0.085, 0.15, "BackLeg.R")

    tail1 = add_cylinder(
        "Tail.01",
        (0.0, 0.31, 0.39),
        (0.030, 0.030, 0.085),
        fur,
        vertices=8,
        rotation=(math.radians(-42), 0.0, 0.0),
    )
    tail2 = add_uv_sphere("Tail.02", (0.0, 0.368, 0.453), (0.036, 0.040, 0.036), fur_dark, 10, 8)
    tail_base = add_uv_sphere("TailBase", (0.0, 0.28, 0.345), (0.048, 0.045, 0.042), fur, 10, 8)
    parts.append((tail_base, "Tail.01"))
    parts.append((tail1, "Tail.01"))
    parts.append((tail2, "Tail.02"))

    arm_obj = create_armature()
    mesh_objects = []
    for obj, bone_name in parts:
        bind_to_bone(obj, arm_obj, bone_name)
        mesh_objects.append(obj)

    idle = make_idle_action(arm_obj)
    walk = make_walk_action(arm_obj)
    stash_action(arm_obj, idle)
    stash_action(arm_obj, walk)
    for track in arm_obj.animation_data.nla_tracks:
        track.mute = True
    arm_obj.animation_data.action = idle

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 49
    scene.frame_set(1)
    bpy.context.view_layer.update()
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    return mesh_objects, arm_obj


def main() -> None:
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    clear_scene()
    mesh_objects, arm_obj = build_dog()
    setup_world()

    target = (0.0, -0.08, 0.32)
    cam_tq = add_camera("CamThreeQuarter", (1.15, -1.35, 0.70), target)
    cam_side = add_camera("CamSide", (1.55, -0.02, 0.40), (0.0, -0.04, 0.30))
    cam_front = add_camera("CamFront", (0.0, -1.55, 0.46), (0.0, -0.22, 0.36))

    # プレビュー用カメラとライトは .blend に残すが、ゲーム用書き出しからは外す。
    for track in arm_obj.animation_data.nla_tracks:
        track.mute = False
    export_assets(mesh_objects, arm_obj)
    for track in arm_obj.animation_data.nla_tracks:
        track.mute = True
    arm_obj.animation_data.action = bpy.data.actions.get("Idle")
    bpy.context.scene.frame_set(1)

    render_preview(cam_tq, "three_quarter.png")
    render_preview(cam_side, "side.png")
    render_preview(cam_front, "front.png")

    tris = count_triangles(mesh_objects)
    print(f"DOG_TRIANGLES={tris}")
    print(f"DOG_MESH_OBJECTS={len(mesh_objects)}")
    print(f"WROTE={OUT_DIR}")


if __name__ == "__main__":
    main()
