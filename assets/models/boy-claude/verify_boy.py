"""
書き出したファイルの検査。どれか失敗すると終了コード 1。

  blender -b --python-exit-code 1 --python assets/models/boy-claude/verify_boy.py
"""
import math
import os

import bpy
import numpy as np

D = os.path.dirname(os.path.abspath(__file__))
errs = []


def check(ok, msg):
    print(("OK   " if ok else "FAIL ") + msg)
    if not ok:
        errs.append(msg)


def world_verts(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    a = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", a)
    M = np.array(e.matrix_world)
    e.to_mesh_clear()
    return a.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]


def common(label):
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    obs = [o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)]
    ob = obs[0]
    check(len(obs) == 1, f"{label}: スキンメッシュは 1 つ")
    ob.data.calc_loop_triangles()
    t = len(ob.data.loop_triangles)
    check(10000 <= t <= 30000, f"{label}: 三角形数 {t}")
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    v = world_verts(ob)
    lo, hi = v.min(0), v.max(0)
    check(abs(hi[2] - 1.45) < .01 and abs(lo[2]) < .003, f"{label}: 高さ {lo[2]:.4f}..{hi[2]:.4f} m")
    check(abs(lo[0] + hi[0]) < .02, f"{label}: 左右の中心 {(lo[0] + hi[0]) / 2:.4f} m")
    feet = v[v[:, 2] < .05]
    check(feet[:, 1].min() < -.12 and feet[:, 1].max() < .13, f"{label}: つま先が -Y ({feet[:, 1].min():.3f}..{feet[:, 1].max():.3f})")
    names = {b.name for b in arm.data.bones}
    check({"Hips", "Head", "UpperArm.L", "LowerLeg.R", "Foot.L", "Toe.R"} <= names, f"{label}: 骨 {len(names)} 本")
    lx = (arm.matrix_world @ arm.data.bones["Hand.L"].head_local).x
    check(lx > .2, f"{label}: .L が +X 側")
    acts = {a.name.split("|")[-1].split("_BoyArm")[0]: a for a in bpy.data.actions}
    check({"Idle", "Walk"} <= set(acts), f"{label}: アクション {sorted(acts)}")
    check(any(i.size[0] == 2048 for i in bpy.data.images), f"{label}: テクスチャ入り")
    arm.data.pose_position = "POSE"
    return arm, ob, acts


bpy.ops.wm.open_mainfile(filepath=os.path.join(D, "boy.blend"))
arm, ob, acts = common("blend")
me = ob.data
ws = [[g.weight for g in v.groups] for v in me.vertices]
check(all(1 <= len(w) <= 4 and abs(sum(w) - 1) < 1e-3 for w in ws), "ウェイト: 全頂点 4 本以内・合計 1")
quads = sum(len(p.vertices) == 4 for p in me.polygons)
print(f"INFO 四角形の割合 {quads / len(me.polygons):.1%}, 頂点 {len(me.vertices)}")
area = np.empty(len(me.polygons), np.float32); me.polygons.foreach_get("area", area)
check((area < 1e-10).sum() == 0, f"面積ゼロの面 {(area < 1e-10).sum()}")

sc = bpy.context.scene
gi = {g.name: g.index for g in ob.vertex_groups}
def group_ids(n):
    return np.array([v.index for v in me.vertices if any(g.group == gi[n] and g.weight > .95 for g in v.groups)])
foot = {s: group_ids("Foot" + s) for s in (".L", ".R")}
toe = {s: group_ids("Toe" + s) for s in (".L", ".R")}
for name, end in (("Idle", 91), ("Walk", 31)):
    arm.animation_data.action = acts[name]
    pos = []
    for f in range(1, end + 1, 1 if name == "Walk" else 6):
        sc.frame_set(f)
        pos.append(world_verts(ob))
    pos = np.array(pos)
    check(np.abs(pos[0] - pos[-1]).max() < 1e-4, f"{name}: 最初と最後の姿勢が一致")
    low = pos[:, :, 2].min(1)
    check(low.min() > -.012 and low.max() < .012, f"{name}: 接地の高さ {low.min() * 1000:.1f}..{low.max() * 1000:.1f} mm")
    if name == "Idle":
        ids = np.r_[foot[".L"], foot[".R"]]
        d = np.linalg.norm(pos[:, ids] - pos[:1, ids], axis=2).max()
        check(d < .002, f"Idle: 足のずれ {d * 1000:.2f} mm")
    else:
        # かかとが着いてから離れるまで、足は一定の速さで後ろへ流れるはず (= 地面に対して滑らない)
        y = pos[3:12][:, foot[".L"], 1].mean(1)
        step = np.diff(y)
        check(step.min() > 0 and np.ptp(step) < .0015, f"Walk: 接地中の足の移動 {step.mean() * 1000:.1f} mm/フレーム (ばらつき {np.ptp(step) * 1000:.2f})")
        print(f"INFO Walk の速さの目安 {step.mean() * 30:.2f} m/s, かかと接地時の両足の間隔 {abs(pos[0][foot['.L'], 1].mean() - pos[0][foot['.R'], 1].mean()):.3f} m")

for ext, op in (("fbx", bpy.ops.import_scene.fbx), ("glb", bpy.ops.import_scene.gltf)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    op(filepath=os.path.join(D, "boy." + ext))
    common(ext)
if errs:
    raise SystemExit("VERIFY_FAILED: " + "; ".join(errs))
print("VERIFY_OK")
