"""暁落としの効果に使う形。Blender で動かす: blender -b -P make_akatsuki_meshes.py

meshes/SM_ClawMarks.fbx  前足の爪が地面をかいた溝。動き AkatsukiOtoshi の爪先の軌跡から作る。U=かき始め0→終わり1、V=幅
meshes/SM_Foe.fbx        仮の敵。石のかけらに割ってある
meshes/SM_Rocks.fbx      着地で飛ぶ岩
割れる形は、UV1=(かけらの中心 x, y)、UV2=(中心 z, 乱数) を UE の座標(cm)で持ち、材質 M_Shards だけで砕ける。
"""
import math
import random
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Vector

HERE = Path(__file__).resolve().parent
OUT = HERE / "meshes"
OUT.mkdir(exist_ok=True)
random.seed(4)


def claw_paths():
    bpy.ops.wm.open_mainfile(filepath=str(HERE.parent / "SourceArt/yokuryu/yokuryu_anim.blend"))
    rig, sc = bpy.data.objects["Armature"], bpy.context.scene
    ad = rig.animation_data
    ad.action = bpy.data.actions["AkatsukiOtoshi"]
    ad.action_slot = ad.action.slots[0]
    paths = {}
    for i in range(25):
        f = 13 + 6*i/24                                   # かく 1回目 13〜19 コマ
        sc.frame_set(int(f), subframe=f % 1)
        for n in ("index_l", "middle_l", "pinky_l"):
            paths.setdefault(n, []).append((rig.matrix_world @ rig.pose.bones[n].tail).copy())
    return list(paths.values())


def export(name, build):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system, sc.unit_settings.scale_length = "METRIC", .01
    bm = bmesh.new()
    layers = [bm.loops.layers.uv.new(n) for n in ("UV0", "UV1", "UV2")]
    build(bm, layers)
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    print(name, len(bm.faces))
    ob = bpy.data.objects.new(name, me)
    me.materials.append(bpy.data.materials.new("M"))
    sc.collection.objects.link(ob)
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=str(OUT / (name + ".fbx")), use_selection=True, object_types={"MESH"}, axis_forward="Y",
                             axis_up="Z", apply_unit_scale=True, global_scale=1., mesh_smooth_type="FACE")


def marks(paths):
    def build(bm, uvs):
        for k, path in enumerate(paths):
            ys = [p.y for p in path]
            a, b, x0 = min(ys), max(ys), sum(p.x for p in path)/len(path)
            n, rows = 24, []
            for i in range(n+1):
                u = i/n
                y = a - 7 + (b-a+16)*u
                x = x0 + (k-1)*5*(1-u) + math.sin(u*5+k)*1.3        # 三本が先で少し開く
                w = max(.4, 7.5*max(0., math.sin(math.pi*min(1, u*1.15+.06)))**.6)
                rows.append([(bm.verts.new((x+s*w, y, 1.2)), u, .5+.5*s) for s in (-1, 1)])
            for r, q in zip(rows, rows[1:]):
                f = [r[0], r[1], q[1], q[0]]
                face = bm.faces.new([c[0] for c in f])
                for loop, c in zip(face.loops, f):
                    loop[uvs[0]].uv = (c[1], c[2])
                    loop[uvs[1]].uv = (k, 0)
                if face.normal.z < 0:
                    face.normal_flip()
    return build


def chunk(bm, uvs, verts_faces, place):
    """かけら1つ。中心を UV に書く。"""
    vs, fs = verts_faces
    vs = [place(v) for v in vs]
    c = sum(vs, Vector())/len(vs)
    r = random.random()
    new = [bm.verts.new(v) for v in vs]
    for f in fs:
        face = bm.faces.new([new[i] for i in f])
        face.normal_update()
        k = max(range(3), key=lambda i: abs(face.normal[i]))
        for loop in face.loops:
            p = loop.vert.co
            loop[uvs[0]].uv = (p[(k+1) % 3]/60, p[(k+2) % 3]/60)
            loop[uvs[1]].uv = (c.x, 1+c.y)                # FBX で V が 1-V、Y が -Y になる
            loop[uvs[2]].uv = (c.z, 1-r)


def cells(size, n, taper=0.):
    """箱を、点の縄張りで n 個の凸のかけらに割る。"""
    seeds = [Vector([(random.random()-.5)*s for s in size]) for _ in range(n)]
    for i, s in enumerate(seeds):
        b = bmesh.new()
        bmesh.ops.create_cube(b, size=1)
        for v in b.verts:
            t = 1 - taper*(.5-v.co.z)
            v.co = Vector((v.co.x*size[0]*t, v.co.y*size[1]*t, v.co.z*size[2]))
        for j, q in enumerate(seeds):
            if i != j:
                geom = b.verts[:] + b.edges[:] + b.faces[:]
                cut = bmesh.ops.bisect_plane(b, geom=geom, plane_co=(s+q)/2, plane_no=(q-s).normalized(), clear_outer=True)
                edges = [e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
                if edges:
                    bmesh.ops.contextual_create(b, geom=edges)
        b.verts.index_update()
        if len(b.faces) >= 4:
            bmesh.ops.recalc_face_normals(b, faces=b.faces)
            yield [v.co.copy() for v in b.verts], [[v.index for v in f.verts] for f in b.faces]
        b.free()


def foe(bm, uvs):
    # (大きさ, 中心, 傾き, かけらの数, すぼまり)。正面は Blender の +Y（UE の -Y、翼龍の方）
    parts = [((170, 120, 130), (0, 0, 215), (6, 0, 3), 22, .35), ((110, 90, 80), (0, 4, 125), (-4, 0, 0), 10, .1),
             ((64, 62, 58), (4, 30, 300), (12, 0, 8), 7, .2), ((84, 84, 78), (118, 6, 262), (0, 18, 4), 9, .1), ((92, 88, 84), (-122, 2, 258), (0, -16, -6), 9, .1),
             ((62, 66, 130), (140, 22, 160), (12, 6, 0), 9, -.35), ((70, 72, 140), (-146, 20, 150), (14, -5, 0), 9, -.35),
             ((74, 84, 100), (48, 0, 48), (0, 4, 6), 8, -.2), ((78, 86, 96), (-50, 4, 46), (0, -5, -4), 8, -.2)]
    for size, at, rot, n, taper in parts:
        m = Euler([math.radians(a) for a in rot]).to_matrix()
        for c in cells(size, n, taper):
            chunk(bm, uvs, c, lambda v: m @ v + Vector(at))


def rocks(bm, uvs):
    for i in range(110):
        a, d, s = random.random()*math.tau, 60+random.random()**.6*230, 5+random.random()**3*34
        pts = [Vector([(random.random()-.5) for _ in range(3)]).normalized()*s*random.uniform(.6, 1.) for _ in range(9)]
        b = bmesh.new()
        for p in pts:
            b.verts.new(p)
        bmesh.ops.convex_hull(b, input=b.verts)
        for v in [v for v in b.verts if not v.link_faces]:
            b.verts.remove(v)
        b.verts.index_update()
        data = [v.co.copy() for v in b.verts], [[v.index for v in f.verts] for f in b.faces]
        b.free()
        chunk(bm, uvs, data, lambda v: v + Vector((math.cos(a)*d, math.sin(a)*d, -s*1.2)))


paths = claw_paths()
export("SM_ClawMarks", marks(paths))
export("SM_Foe", foe)
export("SM_Rocks", rocks)
