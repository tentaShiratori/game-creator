"""書き出した犬モデルの向き・足元原点・アニメーションを確認する。"""

from __future__ import annotations

import os
import sys

import bpy
from mathutils import Vector


OUT_DIR = os.path.dirname(os.path.abspath(__file__))
BLEND_PATH = os.path.join(OUT_DIR, "dog.blend")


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
    meshes = [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name != "PreviewGround"]
    mins, maxs = world_bounds(meshes)
    nose = bpy.data.objects.get("Nose")
    tail = bpy.data.objects.get("Tail.02")
    arm = bpy.data.objects.get("DogArmature")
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
    print(f"NOSE_Y={round(nose.matrix_world.translation.y, 4) if nose else None}")
    print(f"TAIL_Y={round(tail.matrix_world.translation.y, 4) if tail else None}")
    print(f"ARMATURE={arm.name if arm else None}")

    errors = []
    if mins.z < -0.01 or mins.z > 0.02:
        errors.append(f"feet origin expected near z=0, got min z={mins.z}")
    if nose and tail and not (nose.matrix_world.translation.y < tail.matrix_world.translation.y):
        errors.append("dog should face -Y (nose in front of tail)")
    if "Idle" not in actions or "Walk" not in actions:
        errors.append(f"missing Idle/Walk actions: {actions}")
    if tris < 500 or tris > 8000:
        errors.append(f"unexpected triangle count: {tris}")

    for name in ("dog.fbx", "dog.glb"):
        path = os.path.join(OUT_DIR, name)
        if not os.path.isfile(path) or os.path.getsize(path) < 1000:
            errors.append(f"missing or tiny export: {name}")

    if errors:
        print("VERIFY_FAIL")
        for err in errors:
            print(err)
        sys.exit(1)
    print("VERIFY_OK")


if __name__ == "__main__":
    main()
