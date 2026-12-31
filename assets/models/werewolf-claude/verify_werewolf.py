"""
書き出したファイルを読み直して確認する。
  blender -b --factory-startup --python verify_werewolf.py -- werewolf|cyborg_werewolf|mech_spear blend|fbx|glb
成功すると VERIFY_OK <名前> <形式> と出る。
"""
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
stem, kind = sys.argv[-2:]
path = os.path.join(HERE, f"{stem}.{kind}")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.context.scene.render.fps = 30
{"blend": lambda: bpy.ops.wm.open_mainfile(filepath=path), "fbx": lambda: bpy.ops.import_scene.fbx(filepath=path),
 "glb": lambda: bpy.ops.import_scene.gltf(filepath=path)}[kind]()
fails = []


def check(name, ok, info=""):
    print(("ok   " if ok else "FAIL ") + name, info)
    if not ok:
        fails.append(name)


def finish():
    print(("VERIFY_NG " + ", ".join(fails) if fails else "VERIFY_OK") + f" {stem} {kind}")
    sys.exit(1 if fails else 0)


def coords(o):
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.to_mesh()
    a = np.zeros(len(m.vertices)*3)
    m.vertices.foreach_get("co", a)
    mw = np.array(ev.matrix_world)
    ev.to_mesh_clear()
    return a.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]


def textures(o, n):
    check("one material", len(o.data.materials) == 1, len(o.data.materials))
    im = {q.image.name: tuple(q.image.size) for q in o.data.materials[0].node_tree.nodes if q.type == "TEX_IMAGE" and q.image}
    check(f"textures >= {n}", len(im) >= n and max(v[0] for v in im.values()) == 2048, im)


meshes = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) > 300]
if stem == "mech_spear":
    o = meshes[0]
    bpy.context.view_layer.update()
    c = coords(o)
    o.data.calc_loop_triangles()
    check("triangles < 3k", len(o.data.loop_triangles) < 3000, len(o.data.loop_triangles))
    check("length 2.3m, tip +Z, origin at grip", abs(c[:, 2].max() - 1.207) < .01 and abs(c[:, 2].min() + 1.093) < .01, (c.min(0).round(3), c.max(0).round(3)))
    textures(o, 1)
    finish()

cyborg = stem.startswith("cyborg")
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
obj = max((o for o in meshes if "Spear" not in o.name), key=lambda o: len(o.data.vertices))
me = obj.data
me.calc_loop_triangles()
nt = len(me.loop_triangles)
check("triangles 25k-55k", 25000 <= nt <= 55000, nt)
check("bones", len(arm.data.bones) == (60 if cyborg else 59), len(arm.data.bones))
names = [a.name for a in bpy.data.actions]
check("actions Idle/Walk", len(names) == 2 and all(sum(n.split("|")[-1] == k or n.startswith(k + "_") or n == k for n in names) == 1 for k in ("Idle", "Walk")), names)
nw = [sum(g.weight for g in v.groups) for v in me.vertices]
check("weights normalized", min(nw) > .98 and max(nw) < 1.02, (round(min(nw), 3), round(max(nw), 3)))
check("max influences <= 4", max(len(v.groups) for v in me.vertices) <= 4)
textures(obj, 3 if cyborg and kind != "fbx" else 1)

arm.data.pose_position = "REST"
bpy.context.view_layer.update()
r = coords(obj)
gi = {g.name: g.index for g in obj.vertex_groups}
part = lambda *n: [v.index for v in me.vertices if any(g.group in [gi[k] for k in n] and g.weight > .9 for g in v.groups)]
check("height ~1.95m", 1.93 < r[:, 2].max() < 1.97, round(float(r[:, 2].max()), 3))
check("feet on ground", abs(r[:, 2].min()) < .01, round(float(r[:, 2].min()), 4))
check("faces -Y", r[part("Head"), 1].mean() < -.05, round(float(r[part("Head"), 1].mean()), 3))
check("+X is left", r[part("Hand.L"), 0].mean() > .3)
check("centered X", abs(r[:, 0].min() + r[:, 0].max()) < .03, (round(float(r[:, 0].min()), 3), round(float(r[:, 0].max()), 3)))

arm.data.pose_position = "POSE"
arm.animation_data_create()
for t in arm.animation_data.nla_tracks:
    t.mute = True
feet = {k: part("Toe." + k) for k in "LR"}
tri = np.array([t.vertices[:] for t in me.loop_triangles])
elen = np.linalg.norm(r[tri[:, 0]] - r[tri[:, 1]], axis=1)
sc = bpy.context.scene
for a in [a for a in bpy.data.actions if "Idle" in a.name or "Walk" in a.name]:
    arm.animation_data.action = a
    if a.slots:
        arm.animation_data.action_slot = a.slots[0]
    f0, f1 = (int(round(q)) for q in a.frame_range)
    lows, first, move, stretch, hold, butt = [], None, 0, 0, [], []
    for f in np.linspace(f0, f1, 17):
        sc.frame_set(int(round(f)))
        c = coords(obj)
        first = c if first is None else first
        lows.append(min(c[feet["L"], 2].min(), c[feet["R"], 2].min()))
        move = max(move, np.abs(c - first).max())
        stretch = max(stretch, np.percentile(np.linalg.norm(c[tri[:, 0]] - c[tri[:, 1]], axis=1) - elen, 99.9))
        if cyborg:
            w = np.array(arm.matrix_world @ arm.pose.bones["Weapon.R"].head)
            pts = c[part("Index3.R", "Middle3.R", "Ring3.R")]
            hold.append(np.linalg.norm(pts[:, :2] - w[:2], axis=1).max())
            sp = next((o for o in bpy.data.objects if "Spear" in o.name and o.type == "MESH"), None)
            if sp:
                butt.append(coords(sp)[:, 2].min())
    n = "Walk" if "Walk" in a.name else "Idle"
    check(n + " loops", np.abs(c - first).max() < .002, round(float(np.abs(c - first).max()), 5))
    check(n + " moves", move > .005, round(float(move), 3))
    check(n + " ground contact", min(lows) > -.025 and max(lows) < .012, (round(float(min(lows)), 4), round(float(max(lows)), 4)))
    check(n + " no torn faces", stretch < .06, round(float(stretch), 4))
    if cyborg:
        check(n + " fingers around spear", max(hold) < .10, round(float(max(hold)), 3))
    if butt:
        check(n + " spear butt height", (min(butt) > .0 and max(butt) < .04) if n == "Idle" else min(butt) > .03, (round(float(min(butt)), 3), round(float(max(butt)), 3)))

if kind == "blend":
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    nm = sum(len(e.link_faces) > 2 for e in bm.edges)
    zero = sum(f.calc_area() < 1e-10 for f in bm.faces)
    check("no edges with 3+ faces", nm == 0, nm)
    check("no zero-area faces", zero == 0, zero)
finish()
