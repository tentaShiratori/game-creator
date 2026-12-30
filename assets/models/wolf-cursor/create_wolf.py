"""
参考画像の三面図に合わせた、スタイライズ調の成狼モデルを Blender で生成する。

使い方:
  blender --background --python assets/models/wolf-cursor/create_wolf.py

出力 (このスクリプトと同じフォルダ):
  wolf.blend / wolf.fbx / wolf.glb
  preview/front.png, side.png, back.png, three_quarter.png
  preview/compare.png
"""

from __future__ import annotations

import math
import os
import time

import bmesh
import bpy
from mathutils import Euler, Vector


OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PREVIEW_DIR = os.path.join(OUT_DIR, "preview")
REF_PATH = r"C:\Users\tenta\wolf-reference\wolf_turnaround.jpg"

# 肩高 0.80m。原点は足元、前方向は Blender の -Y。
SHOULDER_Z = 0.80


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.armatures,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.actions,
        bpy.data.images,
        bpy.data.worlds,
    ):
        for item in list(block):
            block.remove(item)


def make_material(name: str, color: tuple[float, float, float], roughness: float = 0.78) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.08
    elif "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.08
    return mat


def make_vertex_color_material(name: str) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "Col"
    links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.78
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.08
    elif "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.08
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
        mesh.auto_smooth_angle = math.radians(50)


def apply_trs(obj: bpy.types.Object) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)


def mesh_from_bmesh(name: str, bm: bmesh.types.BMesh, mat: bpy.types.Material) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    assign_material(obj, mat)
    shade_smooth(obj)
    return obj


def ellipse_ring(center: Vector, axis: Vector, rx: float, rz: float, n: int, up_hint: Vector | None = None) -> list[Vector]:
    axis = axis.normalized()
    hint = up_hint if up_hint is not None else Vector((0.0, 0.0, 1.0))
    if abs(axis.dot(hint)) > 0.92:
        hint = Vector((1.0, 0.0, 0.0))
    side = axis.cross(hint).normalized()
    up = side.cross(axis).normalized()
    pts = []
    for i in range(n):
        a = (2.0 * math.pi * i) / n
        pts.append(center + side * (rx * math.cos(a)) + up * (rz * math.sin(a)))
    return pts


def loft_object(name: str, rings: list[list[Vector]], mat: bpy.types.Material) -> bpy.types.Object:
    bm = bmesh.new()
    vert_rings = [[bm.verts.new(p) for p in ring] for ring in rings]
    bm.verts.ensure_lookup_table()
    n = len(rings[0])
    for i in range(len(rings) - 1):
        for j in range(n):
            j2 = (j + 1) % n
            bm.faces.new(
                (
                    vert_rings[i][j],
                    vert_rings[i][j2],
                    vert_rings[i + 1][j2],
                    vert_rings[i + 1][j],
                )
            )
    bm.faces.new(list(reversed(vert_rings[0])))
    bm.faces.new(vert_rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_from_bmesh(name, bm, mat)


def loft_along(
    name: str,
    samples: list[tuple[Vector, float, float]],
    mat: bpy.types.Material,
    n: int = 14,
    up_hint: Vector | None = None,
) -> bpy.types.Object:
    rings = []
    for i, (center, rx, rz) in enumerate(samples):
        if i == 0:
            axis = samples[1][0] - center
        elif i == len(samples) - 1:
            axis = center - samples[i - 1][0]
        else:
            axis = samples[i + 1][0] - samples[i - 1][0]
        if axis.length < 1e-6:
            axis = Vector((0.0, -1.0, 0.0))
        rings.append(ellipse_ring(center, axis, rx, rz, n, up_hint=up_hint))
    return loft_object(name, rings, mat)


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


def make_ear_mesh(name: str, sx: float, mat: bpy.types.Material, inner: bool = False) -> bpy.types.Object:
    width = 0.048 if inner else 0.080
    depth = 0.014 if inner else 0.038
    height = 0.118 if inner else 0.158
    base = Vector((0.070 * sx, -0.505 if not inner else -0.518, 0.955 if not inner else 0.962))
    tip = Vector((0.108 * sx, -0.478 if not inner else -0.492, 0.955 + height))
    rings = []
    for t, scale in ((0.0, 1.0), (0.38, 0.82), (0.72, 0.42), (1.0, 0.08)):
        center = base.lerp(tip, t)
        rings.append(
            ellipse_ring(
                center,
                (tip - base),
                width * scale,
                depth * scale,
                10,
                up_hint=Vector((0.0, -1.0, 0.0)),
            )
        )
    return loft_object(name, rings, mat)


def make_tuft(
    name: str,
    base: Vector,
    tip: Vector,
    width: float,
    depth: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    rings = []
    axis = tip - base
    for t, scale in ((0.0, 1.0), (0.45, 0.72), (0.82, 0.28), (1.0, 0.06)):
        center = base.lerp(tip, t)
        rings.append(ellipse_ring(center, axis, width * scale, depth * scale, 8, up_hint=Vector((0.0, 0.0, 1.0))))
    return loft_object(name, rings, mat)


def look_at(obj: bpy.types.Object, target: Vector) -> None:
    direction = target - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def join_objects(name: str, objects: list[bpy.types.Object]) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = name
    joined.data.name = name
    return joined


def apply_modifier(obj: bpy.types.Object, name: str) -> None:
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=name)
    obj.select_set(False)


def remesh_body(obj: bpy.types.Object, voxel: float = 0.0125) -> None:
    remesh = obj.modifiers.new("VoxelRemesh", "REMESH")
    remesh.mode = "VOXEL"
    remesh.voxel_size = voxel
    remesh.adaptivity = 0.0
    apply_modifier(obj, "VoxelRemesh")

    smooth = obj.modifiers.new("Smooth", "SMOOTH")
    smooth.factor = 0.38
    smooth.iterations = 4
    apply_modifier(obj, "Smooth")

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.delete_loose()
    bpy.ops.mesh.dissolve_degenerate(threshold=0.0001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.data.validate(verbose=False)
    obj.select_set(False)
    shade_smooth(obj)


def world_min_z(objects: list[bpy.types.Object]) -> float:
    min_z = 1e9
    for obj in objects:
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            min_z = min(min_z, world.z)
    return min_z


def snap_objects_to_ground(objects: list[bpy.types.Object]) -> None:
    dz = world_min_z(objects)
    if abs(dz) < 1e-5:
        return
    for obj in objects:
        obj.location.z -= dz
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
        obj.select_set(False)


def create_armature() -> bpy.types.Object:
    bpy.ops.object.armature_add(enter_editmode=True, location=(0.0, 0.0, 0.0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "WolfArmature"
    arm = arm_obj.data
    arm.name = "WolfArmature"
    arm.display_type = "OCTAHEDRAL"

    bones = arm.edit_bones
    root = bones[0]
    root.name = "Root"
    root.head = (0.0, 0.0, 0.0)
    root.tail = (0.0, 0.0, 0.10)

    def bone(name, head, tail, parent, connect=False):
        b = bones.new(name)
        b.head = head
        b.tail = tail
        b.parent = parent
        b.use_connect = connect
        return b

    hips = bone("Hips", (0.0, 0.30, 0.58), (0.0, 0.14, 0.60), root)
    spine = bone("Spine", (0.0, 0.14, 0.60), (0.0, -0.04, 0.62), hips, True)
    chest = bone("Chest", (0.0, -0.04, 0.62), (0.0, -0.28, 0.64), spine, True)
    neck = bone("Neck", (0.0, -0.28, 0.64), (0.0, -0.44, 0.86), chest, True)
    head = bone("Head", (0.0, -0.44, 0.86), (0.0, -0.70, 0.84), neck, True)
    bone("Jaw", (0.0, -0.56, 0.80), (0.0, -0.76, 0.76), head)
    bone("Ear.L", (0.070, -0.50, 0.96), (0.108, -0.48, 1.12), head)
    bone("Ear.R", (-0.070, -0.50, 0.96), (-0.108, -0.48, 1.12), head)

    tail1 = bone("Tail.01", (0.0, 0.48, 0.56), (0.0, 0.60, 0.46), hips)
    tail2 = bone("Tail.02", (0.0, 0.60, 0.46), (0.0, 0.70, 0.32), tail1, True)
    bone("Tail.03", (0.0, 0.70, 0.32), (0.0, 0.76, 0.16), tail2, True)

    def front_leg(side: str, x: float):
        clav = bone(f"Shoulder.{side}", (x * 0.35, -0.26, 0.66), (x, -0.26, 0.58), chest)
        upper = bone(f"UpperArm.{side}", (x, -0.26, 0.58), (x, -0.25, 0.36), clav, True)
        lower = bone(f"LowerArm.{side}", (x, -0.25, 0.36), (x, -0.24, 0.12), upper, True)
        bone(f"PawF.{side}", (x, -0.24, 0.12), (x, -0.32, 0.03), lower, True)

    def back_leg(side: str, x: float):
        thigh = bone(f"Thigh.{side}", (x, 0.30, 0.56), (x, 0.36, 0.34), hips)
        shin = bone(f"Shin.{side}", (x, 0.36, 0.34), (x, 0.40, 0.18), thigh, True)
        foot = bone(f"Foot.{side}", (x, 0.40, 0.18), (x, 0.32, 0.06), shin, True)
        bone(f"PawB.{side}", (x, 0.32, 0.06), (x, 0.24, 0.025), foot, True)

    front_leg("L", 0.112)
    front_leg("R", -0.112)
    back_leg("L", 0.104)
    back_leg("R", -0.104)

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def bind_auto(mesh_obj: bpy.types.Object, arm_obj: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")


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


def rest_pose(pb, frame: int) -> None:
    for bone in pb:
        insert_rot(bone, frame, (0.0, 0.0, 0.0))
        insert_loc(bone, frame, (0.0, 0.0, 0.0))


def make_idle_action(arm_obj: bpy.types.Object) -> bpy.types.Action:
    action = bpy.data.actions.new("Idle")
    arm_obj.animation_data_create()
    arm_obj.animation_data.action = action
    pb = arm_obj.pose.bones

    frames = (1, 16, 32, 48, 64)
    breath = (0.0, 0.012, 0.0, -0.006, 0.0)
    tail_z = (0.0, 0.18, 0.0, -0.18, 0.0)
    head_z = (0.0, 0.035, 0.0, -0.035, 0.0)
    ear = (0.0, 0.05, 0.0, -0.04, 0.0)
    for i, frame in enumerate(frames):
        rest_pose(pb, frame)
        insert_loc(pb["Chest"], frame, (0.0, 0.0, breath[i]))
        insert_rot(pb["Spine"], frame, (breath[i] * 1.4, 0.0, 0.0))
        insert_rot(pb["Neck"], frame, (-0.02, 0.0, head_z[i] * 0.4))
        insert_rot(pb["Head"], frame, (0.015, 0.0, head_z[i]))
        insert_rot(pb["Ear.L"], frame, (0.0, ear[i], 0.0))
        insert_rot(pb["Ear.R"], frame, (0.0, -ear[i], 0.0))
        insert_rot(pb["Tail.01"], frame, (0.10, 0.0, tail_z[i]))
        insert_rot(pb["Tail.02"], frame, (0.07, 0.0, tail_z[i] * 0.7))
        insert_rot(pb["Tail.03"], frame, (0.04, 0.0, tail_z[i] * 0.45))

    set_bezier(action)
    action.use_cyclic = True
    return action


def make_walk_action(arm_obj: bpy.types.Object) -> bpy.types.Action:
    action = bpy.data.actions.new("Walk")
    arm_obj.animation_data.action = action
    pb = arm_obj.pose.bones

    keys = (
        (1, 0.38, -0.34, 0.016, 0.08),
        (9, 0.0, 0.0, 0.0, 0.0),
        (17, -0.34, 0.38, 0.016, -0.08),
        (25, 0.0, 0.0, 0.0, 0.0),
        (33, 0.38, -0.34, 0.016, 0.08),
    )
    for frame, swing_a, swing_b, bob, sway in keys:
        rest_pose(pb, frame)
        insert_rot(pb["UpperArm.L"], frame, (swing_a, 0.0, 0.0))
        insert_rot(pb["LowerArm.L"], frame, (-abs(swing_a) * 0.32, 0.0, 0.0))
        insert_rot(pb["Thigh.R"], frame, (swing_a * 0.80, 0.0, 0.0))
        insert_rot(pb["Shin.R"], frame, (-abs(swing_a) * 0.38, 0.0, 0.0))
        insert_rot(pb["UpperArm.R"], frame, (swing_b, 0.0, 0.0))
        insert_rot(pb["LowerArm.R"], frame, (-abs(swing_b) * 0.32, 0.0, 0.0))
        insert_rot(pb["Thigh.L"], frame, (swing_b * 0.80, 0.0, 0.0))
        insert_rot(pb["Shin.L"], frame, (-abs(swing_b) * 0.38, 0.0, 0.0))
        insert_loc(pb["Root"], frame, (0.0, 0.0, bob))
        insert_rot(pb["Hips"], frame, (0.025 if bob else 0.0, 0.0, sway))
        insert_rot(pb["Chest"], frame, (-0.018 if bob else 0.0, 0.0, -sway * 0.6))
        insert_rot(pb["Head"], frame, (0.025, 0.0, 0.0))
        insert_rot(pb["Tail.01"], frame, (0.14, 0.0, sway * 1.5))
        insert_rot(pb["Tail.02"], frame, (0.08, 0.0, sway))

    set_bezier(action)
    action.use_cyclic = True
    return action


def stash_action(arm_obj: bpy.types.Object, action: bpy.types.Action) -> None:
    track = arm_obj.animation_data.nla_tracks.new()
    track.name = action.name
    start = int(action.frame_range[0])
    track.strips.new(action.name, start, action)


def reset_to_rest(arm_obj: bpy.types.Object) -> None:
    if arm_obj.animation_data:
        arm_obj.animation_data.action = None
        for track in arm_obj.animation_data.nla_tracks:
            track.mute = True
    for bone in arm_obj.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location = (0.0, 0.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def count_triangles(objects) -> int:
    total = 0
    for obj in objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
    return total


def mix_color(a, b, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(a[i] * (1.0 - t) + b[i] * t for i in range(3))


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge0 == edge1:
        return 0.0 if x < edge0 else 1.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def body_color_at(co: Vector, normal: Vector) -> tuple[float, float, float]:
    gray = (0.46, 0.47, 0.50)
    charcoal = (0.11, 0.11, 0.13)
    cream = (0.90, 0.84, 0.70)
    color = gray

    saddle = smoothstep(0.68, 0.78, co.z) * smoothstep(-0.50, -0.32, co.y) * smoothstep(0.05, 0.40, normal.z)
    saddle = max(saddle, smoothstep(0.18, 0.34, co.y) * smoothstep(0.52, 0.64, co.z) * smoothstep(-0.05, 0.25, normal.z))
    saddle = max(saddle, smoothstep(-0.46, -0.34, co.y) * (1.0 - smoothstep(-0.22, -0.10, co.y)) * smoothstep(0.78, 0.90, co.z))
    saddle = max(saddle, smoothstep(0.50, 0.62, co.y) * smoothstep(0.28, 0.42, co.z))
    color = mix_color(color, charcoal, saddle)

    cream_w = 0.0
    if co.y < -0.62 and co.z < 0.87:
        cream_w = max(cream_w, smoothstep(-0.62, -0.72, co.y))
    if co.y < -0.52 and abs(co.x) > 0.048 and 0.78 < co.z < 0.90:
        cream_w = max(cream_w, 0.78)
    if co.z < 0.48 and abs(co.x) < 0.09 and -0.34 < co.y < 0.32:
        cream_w = max(cream_w, smoothstep(0.50, 0.40, co.z) * (1.0 - smoothstep(0.05, 0.45, normal.z)))
    if co.y < -0.20 and co.z < 0.62 and abs(co.x) < 0.08:
        cream_w = max(cream_w, smoothstep(-0.20, -0.32, co.y) * smoothstep(0.64, 0.48, co.z))
    if co.z < 0.20:
        cream_w = max(cream_w, smoothstep(0.20, 0.10, co.z))
    if co.y > 0.64 and co.z < 0.22:
        cream_w = max(cream_w, 0.92)
    color = mix_color(color, cream, cream_w)
    return color


def paint_body_materials(obj: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    mesh = obj.data
    mesh.materials.clear()
    mesh.materials.append(mats["BodyVC"])
    mesh.update()
    attr = mesh.color_attributes.get("Col")
    if attr is None:
        attr = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
    mesh.color_attributes.active_color = attr
    for i, vert in enumerate(mesh.vertices):
        color = body_color_at(vert.co, vert.normal)
        attr.data[i].color = (*color, 1.0)


def build_proxy(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    gray = mats["Gray"]
    parts = []

    parts.append(
        loft_along(
            "Body",
            [
                (Vector((0.0, -0.42, 0.57)), 0.136, 0.210),
                (Vector((0.0, -0.28, 0.53)), 0.152, 0.245),
                (Vector((0.0, -0.10, 0.575)), 0.122, 0.168),
                (Vector((0.0, 0.08, 0.605)), 0.104, 0.138),
                (Vector((0.0, 0.24, 0.595)), 0.120, 0.158),
                (Vector((0.0, 0.38, 0.560)), 0.136, 0.176),
                (Vector((0.0, 0.50, 0.530)), 0.098, 0.124),
            ],
            gray,
            n=16,
        )
    )
    parts.append(add_uv_sphere("ChestVol", (0.0, -0.30, 0.48), (0.146, 0.175, 0.220), gray, 16, 10))
    parts.append(add_uv_sphere("RumpVol", (0.0, 0.36, 0.55), (0.132, 0.145, 0.168), gray, 16, 10))
    parts.append(
        loft_along(
            "NeckMesh",
            [
                (Vector((0.0, -0.34, 0.66)), 0.112, 0.120),
                (Vector((0.0, -0.40, 0.76)), 0.104, 0.112),
                (Vector((0.0, -0.45, 0.84)), 0.096, 0.100),
                (Vector((0.0, -0.49, 0.90)), 0.090, 0.090),
            ],
            gray,
            n=14,
        )
    )
    parts.append(add_uv_sphere("RuffVol", (0.0, -0.40, 0.74), (0.150, 0.128, 0.138), gray, 14, 10))
    parts.append(add_uv_sphere("RuffL", (0.112, -0.42, 0.76), (0.062, 0.078, 0.088), gray, 12, 8))
    parts.append(add_uv_sphere("RuffR", (-0.112, -0.42, 0.76), (0.062, 0.078, 0.088), gray, 12, 8))
    parts.append(add_uv_sphere("CheekVol.L", (0.078, -0.54, 0.84), (0.042, 0.038, 0.044), gray, 12, 8))
    parts.append(add_uv_sphere("CheekVol.R", (-0.078, -0.54, 0.84), (0.042, 0.038, 0.044), gray, 12, 8))
    parts.append(
        loft_along(
            "Skull",
            [
                (Vector((0.0, -0.47, 0.915)), 0.108, 0.092),
                (Vector((0.0, -0.54, 0.930)), 0.116, 0.094),
                (Vector((0.0, -0.61, 0.890)), 0.090, 0.072),
                (Vector((0.0, -0.67, 0.850)), 0.062, 0.050),
            ],
            gray,
            n=14,
        )
    )
    parts.append(
        loft_along(
            "Muzzle",
            [
                (Vector((0.0, -0.66, 0.838)), 0.064, 0.048),
                (Vector((0.0, -0.72, 0.824)), 0.052, 0.038),
                (Vector((0.0, -0.78, 0.812)), 0.040, 0.030),
                (Vector((0.0, -0.84, 0.804)), 0.026, 0.020),
            ],
            gray,
            n=12,
        )
    )
    parts.append(add_uv_sphere("Brow", (0.0, -0.56, 0.948), (0.086, 0.046, 0.032), gray, 12, 8))

    def leg(name, samples):
        parts.append(loft_along(name, samples, gray, n=12))

    leg(
        "FrontLeg.L",
        [
            (Vector((0.112, -0.26, 0.60)), 0.078, 0.084),
            (Vector((0.114, -0.255, 0.46)), 0.064, 0.068),
            (Vector((0.112, -0.248, 0.32)), 0.054, 0.056),
            (Vector((0.110, -0.245, 0.18)), 0.050, 0.052),
            (Vector((0.110, -0.262, 0.08)), 0.054, 0.060),
            (Vector((0.110, -0.300, 0.028)), 0.062, 0.074),
        ],
    )
    leg(
        "FrontLeg.R",
        [
            (Vector((-0.112, -0.26, 0.60)), 0.078, 0.084),
            (Vector((-0.114, -0.255, 0.46)), 0.064, 0.068),
            (Vector((-0.112, -0.248, 0.32)), 0.054, 0.056),
            (Vector((-0.110, -0.245, 0.18)), 0.050, 0.052),
            (Vector((-0.110, -0.262, 0.08)), 0.054, 0.060),
            (Vector((-0.110, -0.300, 0.028)), 0.062, 0.074),
        ],
    )
    leg(
        "BackLeg.L",
        [
            (Vector((0.104, 0.30, 0.56)), 0.088, 0.094),
            (Vector((0.106, 0.35, 0.42)), 0.070, 0.074),
            (Vector((0.104, 0.38, 0.30)), 0.056, 0.058),
            (Vector((0.102, 0.40, 0.18)), 0.050, 0.052),
            (Vector((0.102, 0.32, 0.08)), 0.054, 0.060),
            (Vector((0.102, 0.26, 0.026)), 0.060, 0.072),
        ],
    )
    leg(
        "BackLeg.R",
        [
            (Vector((-0.104, 0.30, 0.56)), 0.088, 0.094),
            (Vector((-0.106, 0.35, 0.42)), 0.070, 0.074),
            (Vector((-0.104, 0.38, 0.30)), 0.056, 0.058),
            (Vector((-0.102, 0.40, 0.18)), 0.050, 0.052),
            (Vector((-0.102, 0.32, 0.08)), 0.054, 0.060),
            (Vector((-0.102, 0.26, 0.026)), 0.060, 0.072),
        ],
    )

    parts.append(
        loft_along(
            "TailMesh",
            [
                (Vector((0.0, 0.48, 0.55)), 0.052, 0.050),
                (Vector((0.0, 0.58, 0.47)), 0.072, 0.078),
                (Vector((0.0, 0.68, 0.34)), 0.078, 0.084),
                (Vector((0.0, 0.74, 0.22)), 0.058, 0.062),
                (Vector((0.0, 0.77, 0.14)), 0.036, 0.034),
            ],
            gray,
            n=12,
        )
    )
    parts.append(add_uv_sphere("TailFluffA", (0.0, 0.60, 0.44), (0.070, 0.078, 0.082), gray, 12, 8))
    parts.append(add_uv_sphere("TailFluffB", (0.0, 0.69, 0.30), (0.066, 0.074, 0.078), gray, 12, 8))
    parts.append(add_uv_sphere("TailFluffC", (0.0, 0.74, 0.20), (0.046, 0.050, 0.052), gray, 10, 8))

    wolf = join_objects("Wolf", parts)
    remesh_body(wolf, voxel=0.0164)
    snap_objects_to_ground([wolf])
    paint_body_materials(wolf, mats)
    return wolf


def setup_world() -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = 24
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = False

    world = bpy.data.worlds.new("WolfWorld")
    scene.world = world
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs[1].default_value = 1.0

    bpy.ops.object.light_add(type="SUN", location=(2.4, -2.8, 4.5))
    sun = bpy.context.active_object
    sun.name = "Sun"
    sun.data.energy = 0.55
    sun.data.angle = math.radians(35)
    sun.data.use_shadow = False
    sun.rotation_euler = (math.radians(52), math.radians(6), math.radians(18))

    bpy.ops.object.light_add(type="AREA", location=(-1.8, -1.8, 2.0))
    fill = bpy.context.active_object
    fill.name = "Fill"
    fill.data.energy = 18.0
    fill.data.size = 5.0
    fill.data.use_shadow = False
    look_at(fill, Vector((0.0, -0.1, 0.55)))

    bpy.ops.object.light_add(type="AREA", location=(0.2, 2.2, 1.8))
    rim = bpy.context.active_object
    rim.name = "Rim"
    rim.data.energy = 8.0
    rim.data.size = 4.0
    rim.data.use_shadow = False
    look_at(rim, Vector((0.0, 0.1, 0.55)))


def add_camera(name: str, location, target, ortho=False, ortho_scale=1.45) -> bpy.types.Object:
    bpy.ops.object.camera_add(location=location)
    cam = bpy.context.active_object
    cam.name = name
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho_scale
    else:
        cam.data.lens = 55
    look_at(cam, Vector(target))
    return cam


def render_preview(camera: bpy.types.Object, filename: str) -> None:
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.filepath = os.path.join(PREVIEW_DIR, filename)
    bpy.ops.render.render(write_still=True)


def export_assets(mesh_objects, arm_obj) -> None:
    blend_path = os.path.join(OUT_DIR, "wolf.blend")
    fbx_path = os.path.join(OUT_DIR, "wolf.fbx")
    glb_path = os.path.join(OUT_DIR, "wolf.glb")

    for obj in mesh_objects:
        if obj.type == "MESH":
            corrected = obj.data.validate(verbose=True)
            if corrected:
                print(f"MESH_VALIDATED={obj.name}")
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


def compose_compare() -> None:
    paths = {
        "ref": REF_PATH if os.path.isfile(REF_PATH) else os.path.join(PREVIEW_DIR, "reference_turnaround.jpg"),
        "front": os.path.join(PREVIEW_DIR, "front.png"),
        "side": os.path.join(PREVIEW_DIR, "side.png"),
        "back": os.path.join(PREVIEW_DIR, "back.png"),
        "tq": os.path.join(PREVIEW_DIR, "three_quarter.png"),
    }
    images = {key: bpy.data.images.load(path) for key, path in paths.items() if os.path.isfile(path)}
    if "ref" not in images:
        print("COMPARE_SKIP=missing_reference")
        return

    width, height = 2400, 1600
    canvas = bpy.data.images.new("CompareCanvas", width=width, height=height, alpha=False)
    pixels = [1.0] * (width * height * 4)

    def blit(img, x0, y0, tw, th):
        src_w, src_h = img.size
        src = list(img.pixels)
        for y in range(th):
            sy = min(src_h - 1, int(y * src_h / th))
            for x in range(tw):
                sx = min(src_w - 1, int(x * src_w / tw))
                si = (sy * src_w + sx) * 4
                di = ((y0 + y) * width + (x0 + x)) * 4
                pixels[di : di + 4] = src[si : si + 4]

    blit(images["ref"], 40, 820, 2320, 740)
    if "front" in images:
        blit(images["front"], 40, 40, 560, 740)
    if "side" in images:
        blit(images["side"], 620, 40, 560, 740)
    if "back" in images:
        blit(images["back"], 1200, 40, 560, 740)
    if "tq" in images:
        blit(images["tq"], 1780, 40, 560, 740)

    canvas.pixels = pixels
    canvas.filepath_raw = os.path.join(PREVIEW_DIR, "compare.png")
    canvas.file_format = "PNG"
    canvas.save()
    print(f"WROTE_COMPARE={canvas.filepath_raw}")


def build_wolf():
    mats = {
        "Gray": make_material("Gray", (0.46, 0.47, 0.50)),
        "Charcoal": make_material("Charcoal", (0.12, 0.12, 0.14)),
        "Cream": make_material("Cream", (0.90, 0.84, 0.70)),
        "BodyVC": make_vertex_color_material("BodyVC"),
        "Amber": make_material("Amber", (0.78, 0.46, 0.10), roughness=0.28),
        "Black": make_material("Black", (0.03, 0.03, 0.035), roughness=0.30),
        "White": make_material("White", (0.97, 0.97, 0.96), roughness=0.25),
    }

    wolf = build_proxy(mats)
    extras: list[tuple[bpy.types.Object, str]] = []

    nose = add_uv_sphere("Nose", (0.0, -0.852, 0.806), (0.030, 0.022, 0.018), mats["Black"], 12, 8)
    extras.append((nose, "Head"))

    def add_eye(side: str, x: float):
        eye = add_uv_sphere(f"Eye.{side}", (x, -0.658, 0.900), (0.026, 0.014, 0.014), mats["Amber"], 14, 8)
        pupil = add_uv_sphere(f"Pupil.{side}", (x * 0.90, -0.670, 0.900), (0.008, 0.005, 0.009), mats["Black"], 10, 6)
        extras.append((eye, "Head"))
        extras.append((pupil, "Head"))

    add_eye("L", 0.058)
    add_eye("R", -0.058)

    extras.append((make_ear_mesh("Ear.L", 1.0, mats["Charcoal"], inner=False), "Ear.L"))
    extras.append((make_ear_mesh("Ear.R", -1.0, mats["Charcoal"], inner=False), "Ear.R"))
    extras.append((make_ear_mesh("EarInner.L", 1.0, mats["Cream"], inner=True), "Ear.L"))
    extras.append((make_ear_mesh("EarInner.R", -1.0, mats["Cream"], inner=True), "Ear.R"))

    tuft_specs = [
        ("Cheek.L", Vector((0.108, -0.52, 0.83)), Vector((0.162, -0.48, 0.78)), 0.026, 0.014, mats["Cream"], "Head"),
        ("Cheek.R", Vector((-0.108, -0.52, 0.83)), Vector((-0.162, -0.48, 0.78)), 0.026, 0.014, mats["Cream"], "Head"),
        ("Ruff.L", Vector((0.090, -0.42, 0.70)), Vector((0.155, -0.46, 0.62)), 0.036, 0.018, mats["Cream"], "Neck"),
        ("Ruff.R", Vector((-0.090, -0.42, 0.70)), Vector((-0.155, -0.46, 0.62)), 0.036, 0.018, mats["Cream"], "Neck"),
        ("RuffLow.L", Vector((0.070, -0.40, 0.64)), Vector((0.120, -0.44, 0.54)), 0.030, 0.016, mats["Cream"], "Neck"),
        ("RuffLow.R", Vector((-0.070, -0.40, 0.64)), Vector((-0.120, -0.44, 0.54)), 0.030, 0.016, mats["Cream"], "Neck"),
        ("Mane.L", Vector((0.048, -0.44, 0.94)), Vector((0.078, -0.40, 1.04)), 0.028, 0.014, mats["Charcoal"], "Neck"),
        ("Mane.R", Vector((-0.048, -0.44, 0.94)), Vector((-0.078, -0.40, 1.04)), 0.028, 0.014, mats["Charcoal"], "Neck"),
        ("ManeC", Vector((0.0, -0.42, 0.96)), Vector((0.0, -0.36, 1.06)), 0.030, 0.016, mats["Charcoal"], "Neck"),
        ("ChestTuft", Vector((0.0, -0.30, 0.46)), Vector((0.0, -0.34, 0.36)), 0.040, 0.020, mats["Cream"], "Chest"),
        ("TailTip", Vector((0.0, 0.76, 0.14)), Vector((0.0, 0.80, 0.08)), 0.034, 0.022, mats["Cream"], "Tail.03"),
    ]
    for name, base, tip, width, depth, mat, bone in tuft_specs:
        extras.append((make_tuft(name, base, tip, width, depth, mat), bone))

    extra_objs = [obj for obj, _ in extras]
    snap_objects_to_ground([wolf] + extra_objs)

    arm_obj = create_armature()
    bind_auto(wolf, arm_obj)
    bpy.ops.object.select_all(action="DESELECT")
    wolf.select_set(True)
    bpy.context.view_layer.objects.active = wolf
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    wolf.select_set(False)
    for obj, bone_name in extras:
        bind_to_bone(obj, arm_obj, bone_name)

    idle = make_idle_action(arm_obj)
    walk = make_walk_action(arm_obj)
    stash_action(arm_obj, idle)
    stash_action(arm_obj, walk)
    reset_to_rest(arm_obj)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 64
    scene.frame_set(1)
    bpy.context.view_layer.update()
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    mesh_objects = [wolf] + extra_objs
    return mesh_objects, arm_obj


def main() -> None:
    started = time.time()
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    clear_scene()
    mesh_objects, arm_obj = build_wolf()
    setup_world()

    target = (0.0, -0.06, 0.58)
    cam_front = add_camera("CamFront", (0.0, -2.8, 0.62), (0.0, -0.12, 0.58), ortho=True, ortho_scale=1.70)
    # 参考の右側面図は左向きなので、+X 側から見る。
    cam_side = add_camera("CamSide", (3.0, -0.04, 0.58), (0.0, -0.04, 0.55), ortho=True, ortho_scale=2.05)
    cam_back = add_camera("CamBack", (0.0, 2.8, 0.62), (0.0, 0.06, 0.55), ortho=True, ortho_scale=1.70)
    cam_tq = add_camera("CamThreeQuarter", (1.85, -2.15, 1.02), target)

    reset_to_rest(arm_obj)
    bpy.context.scene.frame_set(1)
    render_preview(cam_front, "front.png")
    render_preview(cam_side, "side.png")
    render_preview(cam_back, "back.png")
    render_preview(cam_tq, "three_quarter.png")
    compose_compare()

    for track in arm_obj.animation_data.nla_tracks:
        track.mute = False
    export_assets(mesh_objects, arm_obj)
    reset_to_rest(arm_obj)
    arm_obj.animation_data.action = bpy.data.actions.get("Idle")
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "wolf.blend"))

    tris = count_triangles(mesh_objects)
    elapsed = time.time() - started
    print(f"WOLF_TRIANGLES={tris}")
    print(f"WOLF_MESH_OBJECTS={len(mesh_objects)}")
    print(f"WOLF_SHOULDER_Z={SHOULDER_Z}")
    print(f"WOLF_ELAPSED_SEC={elapsed:.1f}")
    print(f"WROTE={OUT_DIR}")


if __name__ == "__main__":
    main()
