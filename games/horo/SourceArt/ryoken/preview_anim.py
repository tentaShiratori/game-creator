"""動きの絵と動画を作る。

  blender --background ryoken_anim.blend --python preview_anim.py -- <動き> [コマ,コマ,...] [movie]

コマを並べた絵 preview_anim_<動き>.png（上の段が横、下の段が斜め前）と、movie を付けると preview_anim_<動き>.mp4
動きに Slip と書くと、飛びかかり → すべる → もがく（2回）→ 立ち直る、をつないだ動画だけを作る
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
exec(compile(open(os.path.join(HERE, "preview_ryoken.py"), encoding="utf-8").read(), os.path.join(HERE, "preview_ryoken.py"), "exec"))
sc.cycles.samples = 24
sc.view_settings.exposure = .8
bg2.inputs[0].default_value = (.045, .049, .064, 1)       # 動きが読めるよう、少し明るくする
ZOOM = float(os.environ.get("ZOOM", 1))
SLIP = NAME.startswith("Slip")
FAR = SLIP or NAME == "Pounce"                            # 飛びかかる長さが入る広さ
SEQ = {"Slip": [("Pounce", range(0, 27)), ("SlipIn", range(0, 22)), ("SlipLoop", range(0, 38)), ("SlipLoop", range(0, 38)), ("SlipOut", range(0, 37))]}.get(NAME)
act = bpy.data.actions[SEQ[0][0] if SEQ else NAME]
rig.animation_data.action = act
N = int(act.frame_range[1])
TMP = os.path.join(bpy.app.tempdir, "f.png")
WALK = {"Walk": 90}.get(NAME, 0) / 30
# 床の目盛り（60cm）。足がすべっていないかを見る
g = bpy.data.meshes.new("grid")
vs, fs = [], []
for i in range(-14, 15):
    for a in ((i * 60 - .8, i * 60 + .8, -1400, 1400), (-1400, 1400, i * 60 - .8, i * 60 + .8)):
        k = len(vs)
        vs += [(a[0], a[2], .08), (a[1], a[2], .08), (a[1], a[3], .08), (a[0], a[3], .08)]
        fs.append((k, k + 1, k + 2, k + 3))
g.from_pydata(vs, [], fs)
grid = bpy.data.objects.new("grid", g)
g.materials.append(mat("grid", (.16, .16, .2), .9))
sc.collection.objects.link(grid)


def view(f, az, el, width, res, to):
    sc.frame_set(f)
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    dist = 1200
    cam.data.lens = 36 * dist / width
    cam.location = Vector(to) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    piv.rotation_euler = (0, 0, a)
    grid.location.y = (WALK * f) % 60
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = TMP
    bpy.ops.render.render(write_still=True)
    return px(TMP)


def two(f, k):
    """横と斜め前。Slip は、弱点の割れ目がある右から見る"""
    v = [(-90, 4), (-38, 10)] if SLIP else [(90, 4), (-36, 9)]
    if "VIEWS" in os.environ:                          # 例: "0,-10;-65,5"
        v = [tuple(float(y) for y in x.split(",")) for x in os.environ["VIEWS"].split(";")]
    w, res = (430, (int(600 * k), int(300 * k))) if FAR else (290, (int(480 * k), int(330 * k)))
    return [view(f, az, el, w, res, (0, -64 - 20 * (SLIP and abs(az) < 60) if FAR else 6, (74 - 22 * (SLIP and abs(az) < 60)) if FAR else 62)) for az, el in v]


if not SEQ:
    if FR is None:
        n = 12
        FR = [round(i * N / (n if act.use_cyclic else n - 1)) for i in range(n)]
    rows = [two(f, ZOOM) for f in FR]
    cols = min(4 if FAR else 6, len(FR))
    lines = []
    for i in range(0, len(rows), cols):
        r = rows[i:i + cols]
        r += [[np.zeros_like(r[0][0])] * 2] * (cols - len(r))
        lines += [np.concatenate([x[j] for x in r], 1) for j in (0, 1)]
    save(np.concatenate(lines[::-1], 0), f"anim_{NAME}")
    print("SHEET", NAME, FR)
if MOVIE:
    sc.cycles.samples = 12
    d = os.path.join(bpy.app.tempdir, "mv")
    os.makedirs(d, exist_ok=True)
    old, files, seq = OUTD, {}, []
    parts = SEQ or [(NAME, range(N if act.use_cyclic else N + 1))] * {"Idle": 2, "Walk": 6}.get(NAME, 1)
    for a, frames in parts:
        rig.animation_data.action = bpy.data.actions[a]
        for f in frames:
            if (a, f) not in files:
                im = np.concatenate(two(f, 1.25), 1)
                OUTD = d
                save(im, f"{a}_{f:04d}")
                OUTD = old
                files[a, f] = f"preview_{a}_{f:04d}.png"
            seq.append(files[a, f])
    if not act.use_cyclic or SEQ:
        seq += [seq[-1]] * 20
    h, w = im.shape[:2]
    ms = bpy.data.scenes.new("movie")
    se = ms.sequence_editor_create()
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
    ms.render.use_stamp_filename = ms.render.use_stamp_scene = False
    ms.render.filepath = os.path.join(OUTD, f"preview_anim_{NAME}.mp4")
    bpy.ops.render.render(animation=True, scene="movie")
    print("MOVIE", ms.render.filepath, len(seq))
