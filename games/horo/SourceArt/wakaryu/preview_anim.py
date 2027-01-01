"""動きの絵と動画を作る。

  blender --background wakaryu_anim.blend --python preview_anim.py -- <動き> [コマ,コマ,...] [movie]

コマを並べた絵 preview_anim_<動き>.png（上の段が横、下の段が斜め前）と、movie を付けると preview_anim_<動き>.mp4
出力先は環境変数 PREVIEW_OUT で変えられる
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.environ.get("PREVIEW_OUT", HERE)
args = sys.argv[sys.argv.index("--") + 1:]
MOVIE = "movie" in args
NAME = args[0]
FR = next(([int(x) for x in a.split(",")] for a in args[1:] if a[0].isdigit()), None)
os.environ["PREVIEW_OUT"] = OUTD
sys.argv = ["x", "--", "nothing"]                      # 照明と空は、止まった姿の絵と同じものを使う
exec(compile(open(os.path.join(HERE, "preview_wakaryu.py"), encoding="utf-8").read(), os.path.join(HERE, "preview_wakaryu.py"), "exec"))
sc.cycles.samples = 24
sc.view_settings.exposure = .9
bg2.inputs[0].default_value = (.035, .032, .05, 1)        # 動きが読めるよう、少し明るくする
ZOOM = float(os.environ.get("ZOOM", 1))
act = bpy.data.actions[NAME]
rig.animation_data.action = act
N = int(act.frame_range[1])
TMP = os.path.join(bpy.app.tempdir, "f.png")
WALK = {"Walk": 110, "Run": 800}.get(NAME, 0) / 30
# 床の目盛り。足がすべっていないかを見る
gm = bpy.data.materials.new("grid")
if gm.node_tree is None:
    gm.use_nodes = True
next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (.10, .08, .12, 1)
g = bpy.data.meshes.new("grid")
vs, fs = [], []
for i in range(-14, 15):
    for a in ((i * 60 - .8, i * 60 + .8, -1400, 1400), (-1400, 1400, i * 60 - .8, i * 60 + .8)):
        k = len(vs)
        vs += [(a[0], a[2], .08), (a[1], a[2], .08), (a[1], a[3], .08), (a[0], a[3], .08)]
        fs.append((k, k + 1, k + 2, k + 3))
g.from_pydata(vs, [], fs)
grid = bpy.data.objects.new("grid", g)
g.materials.append(gm)
sc.collection.objects.link(grid)
if True:
    fm2 = floor.data
    for v, c in zip(fm2.vertices, ((-9000, -9000), (9000, -9000), (9000, 9000), (-9000, 9000))):
        v.co = (*c, 0)


def view(f, az, el, width, res, to):
    sc.frame_set(f)
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    dist = 1500
    cam.data.lens = 36 * dist / width
    cam.location = Vector(to) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    piv.rotation_euler = (0, 0, a)
    piv.location = (0, 0, 0)
    for l in LIGHTS:
        pass
    grid.location.y = (WALK * f) % 60
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = TMP
    bpy.ops.render.render(write_still=True)
    return px(TMP)


def two(f, k):
    """横と斜め前"""
    far = NAME == "Attack"                                # 飛び込みと尾の弧が入る広さ
    w, res = (560, (int(600 * k), int(380 * k))) if far else (430 if NAME == "Run" else 370, (int(480 * k), int(360 * k)))
    v = [(90, 4), (-36, 9)]
    if "VIEWS" in os.environ:                          # 例: "0,-10;-65,5"
        v = [tuple(float(y) for y in x.split(",")) for x in os.environ["VIEWS"].split(";")]
    return [view(f, az, el, w, res, (0, -50 if far else 28 if NAME == "Run" else 8, 105 if far else 92)) for az, el in v]


LZ = [l.location.z for l in LIGHTS]
bpy.context.view_layer.update()
if FR is None:
    n = 12
    FR = [round(i * N / (n if act.use_cyclic else n - 1)) for i in range(n)]
rows = [two(f, ZOOM) for f in FR]
cols = min(6, len(FR))
lines = []
for i in range(0, len(rows), cols):
    r = rows[i:i + cols]
    r += [[np.zeros_like(r[0][0])] * 2] * (cols - len(r))
    lines += [np.concatenate([x[j] for x in r], 1) for j in (0, 1)]
save(np.concatenate(lines[::-1], 0), f"anim_{NAME}")
print("SHEET", NAME, FR)
if NAME == "Attack":                                     # 刃の通り道を帯にして、斬る線を見る
    vs, fs = [], []
    for i in range(0, 41):
        q = 25 + i * .2
        sc.frame_set(int(q), subframe=q % 1)
        vs += [tuple(rig.pose.bones[b].head) if b != "tip" else tuple(rig.pose.bones["tail_10"].tail) for b in ("tail_08", "tip")]
        if i:
            fs.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
    am, ao = bpy.data.materials.new("arc"), bpy.data.meshes.new("arc")
    if am.node_tree is None:
        am.use_nodes = True
    b = next(n for n in am.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = b.inputs["Emission Color"].default_value = (1, .25, .04, 1)
    b.inputs["Emission Strength"].default_value, b.inputs["Alpha"].default_value = 1.2, .45
    ao.from_pydata(vs, [], fs)
    ao.materials.append(am)
    arc = bpy.data.objects.new("arc", ao)
    sc.collection.objects.link(arc)
    save(np.concatenate([view(29, a, e, 620, (800, 560), (0, -80, 105)) for a, e in ((90, 4), (-30, 12), (-10, 45))], 1), "anim_Attack_arc")
    arc.hide_render = True
if MOVIE:
    sc.cycles.samples = 12
    d = os.path.join(bpy.app.tempdir, "mv")
    os.makedirs(d, exist_ok=True)
    loops = {"Idle": 2, "Walk": 5, "Run": 9}.get(NAME, 1)
    old = OUTD
    imgs = []
    for f in range(N if act.use_cyclic else N + 1):
        a = np.concatenate(two(f, 1.25), 1)
        OUTD = d
        save(a, f"{f:04d}")
        OUTD = old
        imgs.append(f"preview_{f:04d}.png")
    h, w = a.shape[:2]
    ms = bpy.data.scenes.new("movie")
    se = ms.sequence_editor_create()
    seq = imgs * loops + ([imgs[-1]] * 15 if not act.use_cyclic else [])
    st = se.strips.new_image("v", os.path.join(d, seq[0]), 1, 1)
    for x in seq[1:]:
        st.elements.append(x)
    st.frame_final_duration = len(seq)
    ms.frame_start, ms.frame_end = 1, len(seq)
    ms.render.fps = 30
    ms.render.resolution_x, ms.render.resolution_y = w // 2 * 2, h // 2 * 2
    ms.view_settings.view_transform = "Standard"
    ms.render.image_settings.media_type = "VIDEO"
    ms.render.image_settings.file_format = "FFMPEG"
    ms.render.ffmpeg.format = "MPEG4"
    ms.render.ffmpeg.codec = "H264"
    ms.render.ffmpeg.constant_rate_factor = "HIGH"
    ms.render.filepath = os.path.join(OUTD, f"preview_anim_{NAME}.mp4")
    bpy.ops.render.render(animation=True, scene="movie")
    print("MOVIE", ms.render.filepath, len(seq))
