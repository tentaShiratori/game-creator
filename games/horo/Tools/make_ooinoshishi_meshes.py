"""大猪の効果に使う石。Blender で動かす: blender -b --factory-startup -P make_ooinoshishi_meshes.py

meshes/SM_BoarStone.fbx  鼻ではね上げる石（半径およそ48cm）
meshes/SM_BoarChip.fbx   飛び散るかけら（長さおよそ100cm。使うときに縮める）
頂点カラーと UV は大猪の体と同じ決まり（R=面ごとの乱数、欠けた縁は1。UV は箱投影で100cmが1周）なので、材質 M_Boar_Stone がそのまま使える。
"""
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np

OUT = Path(__file__).resolve().parent / "meshes"


def stone(name, count, size, chip, seed):
    rng = np.random.default_rng(seed)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system, sc.unit_settings.scale_length = "METRIC", .01
    bm = bmesh.new()
    for i in range(count):
        z, a = 1-2*(i+.5)/count, i*2.39996+rng.uniform(-.35, .35)
        r = math.sqrt(1-z*z)
        bm.verts.new(np.array((r*math.cos(a), r*math.sin(a), z))*size*rng.uniform(.86, 1.06))
    bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(17), verts=bm.verts, edges=bm.edges)
    worn = set(bmesh.ops.bevel(bm, geom=list(bm.edges), offset=chip, segments=1, affect="EDGES")["faces"])
    col, uv = bm.loops.layers.float_color.new("Col"), bm.loops.layers.uv.new("UVMap")
    bm.normal_update()
    for f in bm.faces:
        t = rng.random()*.9
        a = max(range(3), key=lambda k: abs(f.normal[k]))
        for q in f.loops:
            q[col] = (1. if f in worn else t, 0, 0, 1)
            q[uv].uv = (q.vert.co[(a+1) % 3]/100+t*7.3, q.vert.co[(a+2) % 3]/100+t*2.7)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    me.materials.append(bpy.data.materials.new("M_Boar_Stone"))
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=str(OUT / (name + ".fbx")), use_selection=True, object_types={"MESH"}, axis_forward="Y", axis_up="Z",
                             apply_unit_scale=True, global_scale=1., mesh_smooth_type="FACE", colors_type="LINEAR")
    print("MESH", name, len(me.polygons), [round(x) for x in ob.dimensions])


stone("SM_BoarStone", 34, np.array((50, 47, 46)), 1.5, 5)
stone("SM_BoarChip", 13, np.array((52, 34, 25)), 2.2, 8)
