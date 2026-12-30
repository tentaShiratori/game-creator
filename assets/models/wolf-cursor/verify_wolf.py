"""書き出した狼モデルの原点・向き・アニメーション・三角形数を確認する。"""

from __future__ import annotations

import os
import sys

import bpy
from mathutils import Vector


OUT_DIR = os.path.dirname(os.path.abspath(__file__))
BLEND_PATH = os.path.join(OUT_DIR, "wolf.blend")


def world_bounds(objects):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for obj in objects:
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            mins.x = min(mins.x, world.x)
            mins.y = min(mins.y, world.y)
            mins.z = min(mins.z, world.z)
            maxs.x = max(maxs.x, world.x)
            maxs.y = max(maxs.y, world.y)
            maxs.z = max(maxs.z, world.z)
    return mins, maxs


def main() -> None:
    bpy.ops.wm.open_mainfile(filepath=BLEND_PATH)
    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    mins, maxs = world_bounds(meshes)
    nose = bpy.data.objects.get("Nose")
    tail = bpy.data.objects.get("TailTip")

    def mesh_center_y(obj):
        if obj is None:
            return None
        ys = [(obj.matrix_world @ Vector(corner)).y for corner in obj.bound_box]
        return sum(ys) / len(ys)
    arm = bpy.data.objects.get("WolfArmature")
    actions = sorted(action.name for action in bpy.data.actions)

    tris = 0
    for obj in meshes:
        obj.data.calc_loop_triangles()
        tris += len(obj.data.loop_triangles)

    print(f"BOUNDS_MIN={tuple(round(v, 4) for v in mins)}")
    print(f"BOUNDS_MAX={tuple(round(v, 4) for v in maxs)}")
    print(f"HEIGHT={round(maxs.z - mins.z, 4)}")
    print(f"TRIANGLES={tris}")
    print(f"ACTIONS={actions}")
    nose_y = mesh_center_y(nose)
    tail_y = mesh_center_y(tail)
    print(f"NOSE_Y={round(nose_y, 4) if nose_y is not None else None}")
    print(f"TAIL_Y={round(tail_y, 4) if tail_y is not None else None}")
    print(f"ARMATURE={arm.name if arm else None}")

    errors = []
    if mins.z < -0.02 or mins.z > 0.03:
        errors.append(f"feet origin expected near z=0, got min z={mins.z}")
    if nose_y is not None and tail_y is not None and not (nose_y < tail_y):
        errors.append("wolf should face -Y (nose in front of tail)")
    if "Idle" not in actions or "Walk" not in actions:
        errors.append(f"missing Idle/Walk actions: {actions}")
    if tris < 10000 or tris > 30000:
        errors.append(f"triangle count out of 10000-30000: {tris}")
    if arm is None:
        errors.append("missing WolfArmature")
    else:
        bpy.context.view_layer.objects.active = arm
        arm.animation_data.action = bpy.data.actions.get("Walk")
        bpy.context.scene.frame_set(1)
        bpy.context.view_layer.update()
        thigh = arm.pose.bones.get("Thigh.L")
        if thigh is None:
            errors.append("missing Thigh.L")
        else:
            rot = tuple(round(v, 4) for v in thigh.rotation_euler)
            print(f"WALK_THIGH_L_ROT={rot}")
            if abs(thigh.rotation_euler.x) < 0.05:
                errors.append(f"Walk frame 1 should swing Thigh.L, got {rot}")

    for name in ("wolf.fbx", "wolf.glb"):
        path = os.path.join(OUT_DIR, name)
        if not os.path.isfile(path) or os.path.getsize(path) < 1000:
            errors.append(f"missing or tiny export: {name}")

    for name in ("front.png", "side.png", "back.png", "three_quarter.png", "compare.png"):
        path = os.path.join(OUT_DIR, "preview", name)
        if not os.path.isfile(path) or os.path.getsize(path) < 1000:
            errors.append(f"missing preview: {name}")

    if errors:
        print("VERIFY_FAIL")
        for err in errors:
            print(err)
        sys.exit(1)
    print("VERIFY_OK")


if __name__ == "__main__":
    main()
