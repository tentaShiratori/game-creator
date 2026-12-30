"""
書き出したファイルを読み直して確認する。
  blender -b --factory-startup --python verify_wolf.py -- blend|fbx|glb
成功すると VERIFY_OK <形式> と出る。
"""
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
kind = sys.argv[-1] if sys.argv[-1] in ("blend", "fbx", "glb") else "blend"
path = os.path.join(HERE, "wolf." + kind)
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.context.scene.render.fps = 30          # glTF は秒で保存されるので、作成時の fps に合わせて読む
if kind == "blend":
    bpy.ops.wm.open_mainfile(filepath=path)
elif kind == "fbx":
    bpy.ops.import_scene.fbx(filepath=path)
else:
    bpy.ops.import_scene.gltf(filepath=path)

fails = []


def check(name, ok, info=""):
    print(("ok   " if ok else "FAIL ") + name, info)
    if not ok:
        fails.append(name)


arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
obj = next(o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) > 1000)
sc = bpy.context.scene
me = obj.data
me.calc_loop_triangles()
check("triangles 10k-30k", 10000 <= len(me.loop_triangles) <= 30000, len(me.loop_triangles))
check("bones", len(arm.data.bones) == 32, len(arm.data.bones))
names = [a.name for a in bpy.data.actions]
check("actions Idle/Walk", all(sum(k in n for n in names) == 1 for k in ("Idle", "Walk")), names)
nw = [sum(g.weight for g in v.groups) for v in me.vertices]
check("weights normalized", min(nw) > 0.98 and max(nw) < 1.02, (round(min(nw), 3), round(max(nw), 3)))
check("max influences <= 4", max(len(v.groups) for v in me.vertices) <= 4)
mat = me.materials[0]
imgs = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
check("texture", bool(imgs) and imgs[0].size[0] >= 1024, [tuple(i.size) for i in imgs])


def coords():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    m = ev.to_mesh()
    a = np.zeros(len(m.vertices) * 3)
    m.vertices.foreach_get("co", a)
    mw = np.array(ev.matrix_world)
    ev.to_mesh_clear()
    return a.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]


arm.data.pose_position = "REST"
bpy.context.view_layer.update()
r = coords()
print("rest bounds", r.min(0).round(3), r.max(0).round(3))
check("feet on ground", abs(r[:, 2].min()) < 0.01, round(r[:, 2].min(), 4))
withers = r[(np.abs(r[:, 0]) < 0.03) & (np.abs(r[:, 1] + 0.12) < 0.03), 2].max()
check("shoulder height ~0.8m", 0.77 < withers < 0.86, round(withers, 3))
gi = {g.name: g.index for g in obj.vertex_groups}
hv = [v.index for v in me.vertices if any(g.group == gi["Head"] and g.weight > .9 for g in v.groups)]
check("faces -Y", r[hv, 1].mean() < -0.3, round(r[hv, 1].mean(), 3))
check("centered X", abs(r[:, 0].min() + r[:, 0].max()) < 0.01)

arm.data.pose_position = "POSE"
arm.animation_data_create()
for t in arm.animation_data.nla_tracks:
    t.mute = True
foot = {k: [v.index for v in me.vertices if any(g.group in (gi[f"FrontToe.{k}"], gi[f"HindToe.{k}"]) and g.weight > .9 for g in v.groups)] for k in "LR"}
for a in bpy.data.actions:
    if not ("Idle" in a.name or "Walk" in a.name):
        continue
    arm.animation_data.action = a
    if a.slots:
        arm.animation_data.action_slot = a.slots[0]
    f0, f1 = (int(round(q)) for q in a.frame_range)
    lows, first, move = [], None, 0
    for f in np.linspace(f0, f1, 17):
        sc.frame_set(int(round(f)))
        c = coords()
        first = c if first is None else first
        lows.append(c[:, 2].min())
        move = max(move, np.abs(c - first).max())
    check(a.name + " loops", np.abs(c - first).max() < 0.002, round(float(np.abs(c - first).max()), 5))
    check(a.name + " moves", move > 0.005, round(float(move), 3))
    check(a.name + " ground contact", min(lows) > -0.02 and max(lows) < 0.01, (round(min(lows), 4), round(max(lows), 4)))

if kind == "blend":
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    nm = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    quads = sum(1 for f in bm.faces if len(f.verts) == 4) / len(bm.faces)
    zero = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    check("no edges with 3+ faces", nm == 0, nm)
    check("no zero-area faces", zero == 0, zero)
    print(f"quad ratio {quads:.2f}, open edges {sum(1 for e in bm.edges if len(e.link_faces) == 1)}")
print(("VERIFY_NG " + ", ".join(fails)) if fails else "VERIFY_OK " + kind)
sys.exit(1 if fails else 0)
