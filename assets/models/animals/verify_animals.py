"""
書き出したファイルを読み直して確認する。
  blender -b --factory-startup --python assets/models/animals/verify_animals.py -- fox [deer ...] [blend|fbx|glb]
形式を省くと 3 形式とも。成功すると VERIFY_OK <動物> <形式> と出る。
"""
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = ("fox", "deer", "bear", "rabbit", "boar", "tiger", "owl", "croc")
KINDS = ("blend", "fbx", "glb")
HEIGHT = {"fox": .80, "deer": 2.24, "bear": 1.39, "rabbit": .44, "boar": 1.07, "tiger": 1.28, "owl": .70, "croc": .56}
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
bad = []


def run(name, kind):
    path = os.path.join(HERE, name, f"{name}.{kind}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30
    if kind == "blend":
        bpy.ops.wm.open_mainfile(filepath=path)
    elif kind == "fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        bpy.ops.import_scene.gltf(filepath=path)
    fails = []

    def check(label, ok, info=""):
        print(("  ok   " if ok else "  FAIL ") + label, info)
        if not ok:
            fails.append(label)

    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    obj = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    me, sc, size = obj.data, bpy.context.scene, HEIGHT[name]
    me.calc_loop_triangles()
    check("triangles 10k-25k", 10000 <= len(me.loop_triangles) <= 25000, len(me.loop_triangles))
    check("one material", len(me.materials) == 1)
    acts = [a for a in bpy.data.actions if "Idle" in a.name or "Walk" in a.name]
    check("actions Idle/Walk", len(acts) == 2, [a.name for a in bpy.data.actions])
    sums = [sum(g.weight for g in v.groups) for v in me.vertices]
    check("weights normalized", min(sums) > .98 and max(sums) < 1.02, (round(min(sums), 3), round(max(sums), 3)))
    check("max influences <= 4", max(len(v.groups) for v in me.vertices) <= 4)
    img = [n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    check("texture 2048", bool(img) and tuple(img[0].size) == (2048, 2048), [tuple(i.size) for i in img])

    def coords():
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m = ev.to_mesh()
        a = np.zeros(len(m.vertices) * 3)
        m.vertices.foreach_get("co", a)
        w = np.array(ev.matrix_world)
        ev.to_mesh_clear()
        return a.reshape(-1, 3) @ w[:3, :3].T + w[:3, 3]

    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    r = coords()
    d = np.ptp(r, 0)
    check("height", abs(d[2] / size - 1) < .08, f"W{d[0]:.2f} L{d[1]:.2f} H{d[2]:.2f}")
    check("feet on ground", abs(r[:, 2].min()) < .012, round(float(r[:, 2].min()), 4))
    gi = {g.name: g.index for g in obj.vertex_groups}
    hv = [v.index for v in me.vertices if any(g.group == gi["Head"] and g.weight > .9 for g in v.groups)]
    check("faces -Y", r[hv, 1].mean() < r[:, 1].mean(), round(float(r[hv, 1].mean()), 3))
    arm.data.pose_position = "POSE"
    arm.animation_data_create()
    for t in arm.animation_data.nla_tracks:
        t.mute = True
    for a in acts:
        arm.animation_data.action = a
        if a.slots:
            arm.animation_data.action_slot = a.slots[0]
        f0, f1 = (int(round(q)) for q in a.frame_range)
        lows, first, move = [], None, 0
        for f in np.unique(np.linspace(f0, f1, 13).round().astype(int)):
            sc.frame_set(int(f))
            c = coords()
            first = c if first is None else first
            lows.append(c[:, 2].min())
            if lows[-1] == min(lows):
                v = me.vertices[int(c[:, 2].argmin())]
                low = (int(f), obj.vertex_groups[max(v.groups, key=lambda g: g.weight).group].name, [round(q, 3) for q in r[v.index].tolist()])
            move = max(move, np.abs(c - first).max())
        gap = np.abs(c - first).max()
        check(a.name + " loops", gap < .002, round(float(gap), 5))
        check(a.name + " moves", move > .005 * size, round(float(move), 3))
        hop = .06 if name == "rabbit" and "Walk" in a.name else .015      # ウサギは跳ねる間だけ浮く
        check(a.name + " ground contact", min(lows) > -.02 * max(1, size) and max(lows) < hop, (round(float(min(lows)), 4), round(float(max(lows)), 4), low))
    if fails:
        bad.append(f"{name}.{kind}: {', '.join(fails)}")
    print(("VERIFY_NG " if fails else "VERIFY_OK ") + name + " " + kind, flush=True)


for n in [a for a in args if a in ALL] or ALL:
    for k in [a for a in args if a in KINDS] or KINDS:
        print("==", n, k)
        run(n, k)
print("ALL_VERIFY_OK" if not bad else "NG\n" + "\n".join(bad))
sys.exit(1 if bad else 0)
