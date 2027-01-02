"""動きの絵と動画を作る。

  blender --background kogitsune_anim.blend --python preview_anim.py -- <動き> [<動き> ...] [コマ,コマ,...] [movie] [face] [still] [join]

コマを並べた絵 preview_anim_<動き>.png（上の段がユウの目の高さ、下の段が斜め前。Walk、Run、JumpDown、Dodge、WindSickle の上の段は横）
face: 顔に寄った絵 preview_anim_<動き>_face.png　still: 斜め前の大きな1枚 preview_anim_<動き>_still.png（コマを1つ渡す）　movie: preview_anim_<動き>.mp4　join: 渡した動きを全部つないだ preview_anim_all.mp4
環境変数: PREVIEW_OUT（出力先）、ZOOM（絵の大きさ）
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
FR = next(([int(x) for x in a.split(",")] for a in args if a[0].isdigit()), None)
OPT = {"movie", "face", "still", "join"} & set(args)
NAMES = [a for a in args if a not in OPT and not a[0].isdigit()]
os.environ["PREVIEW_OUT"] = OUTD
sys.argv = ["x", "--", "nothing"]                      # 照明と空は、止まった姿の絵と同じものを使う
exec(compile(open(os.path.join(HERE, "preview_kogitsune.py"), encoding="utf-8").read(), os.path.join(HERE, "preview_kogitsune.py"), "exec"))
look("color")
sc.view_settings.exposure = 0
bg2.inputs[0].default_value = (.045, .049, .064, 1)       # 動きが読めるよう、少し明るくする
ZOOM = float(os.environ.get("ZOOM", 1))
TMP = os.path.join(bpy.app.tempdir, "f.png")
SPEED = {"Walk": 50, "Run": 300}
# つないだ動画で、くり返す所
LOOP = (104, 144)


def actor(name, f):
    """アクターが動く分の見本。(前, 上)"""
    if name == "JumpDown":
        u = min(1, max(0, (f - 15) / 15))
        return 0, 150 * (1 - 1.18 * u * u + .18 * u)
    if name == "Dodge":
        return 70 * min(1, max(0, (f - 19) / 11)) - 35, 0
    return 0, 0


# 床の目盛り（20cm）。足がすべっていないかを見る
g = bpy.data.meshes.new("grid")
vs, fs = [], []
for i in range(-20, 21):
    for a in ((i * 20 - .25, i * 20 + .25, -400, 400), (-400, 400, i * 20 - .25, i * 20 + .25)):
        k = len(vs)
        vs += [(a[0], a[2], .03), (a[1], a[2], .03), (a[1], a[3], .03), (a[0], a[3], .03)]
        fs.append((k, k + 1, k + 2, k + 3))
g.from_pydata(vs, [], fs)
grid = bpy.data.objects.new("grid", g)
g.materials.append(mat("grid", (.16, .16, .2), .9))
sc.collection.objects.link(grid)


def view(name, f, az, el, width, res, to, dist=600):
    rig.animation_data.action = bpy.data.actions[name]
    sc.frame_set(f)
    fw, up = actor(name, f)
    rig.location = (0, -fw, up)
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.data.lens = 36 * dist / width
    cam.location = Vector(to) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    piv.rotation_euler = (0, 0, a)
    grid.location.y = (SPEED.get(name, 0) / 30 * f) % 20
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = TMP
    bpy.ops.render.render(write_still=True)
    return px(TMP)


def two(name, f, k):
    res = (int(440 * k), int(330 * k))
    side = name in ("Walk", "Run", "JumpDown", "Dodge", "WindSickle")
    w = {"JumpDown": 190, "Dodge": 220, "WindSickle": 170, "Run": 170}.get(name, 150)
    z = {"JumpDown": 50 + .85 * actor(name, f)[1], "Dodge": 50, "WindSickle": 46}.get(name, 42)
    a = view(name, f, 90, 3, w, res, (0, 12, z)) if side else view(name, f, 32, 33, 128, res, (2, 0, 40), 300)
    return [a, view(name, f, 48, 8, w if side else 138, res, (0, 6, z + 2))]


def face(name, f, k):
    """顔の寄り"""
    z = {"EarsUpWave": 66}.get(name, 60)
    return [view(name, f, 34, 8, 76 if name == "EarsUpWave" else 70, (int(440 * k), int(330 * k)), (5, -19, z), 260)]


def sheet(name, fn, frames, out, cols):
    rows = [fn(name, f, ZOOM) for f in frames]
    lines = []
    for i in range(0, len(rows), cols):
        r = rows[i:i + cols]
        r += [[np.zeros_like(r[0][0])] * len(r[0])] * (cols - len(r))
        lines += [np.concatenate([x[j] for x in r], 1) for j in range(len(r[0]))]
    save(np.concatenate(lines[::-1], 0), out)
    print("SHEET", out, frames, flush=True)


DIR = os.path.join(bpy.app.tempdir, "mv")
os.makedirs(DIR, exist_ok=True)
DONE = {}


def clip(parts):
    """(動き, コマの列) の並び → 絵のファイル名の並び"""
    global OUTD
    seq = []
    for a, frames in parts:
        for f in frames:
            if (a, f) not in DONE:
                im = np.concatenate(two(a, f, 1.25), 1)
                old, OUTD = OUTD, DIR
                save(im, f"{a}_{f:04d}")
                OUTD = old
                DONE[a, f] = im.shape[:2]
            seq.append((a, f))
    return seq


def movie(seq, out):
    h, w = DONE[seq[0]]
    ms = bpy.data.scenes.new(out)
    se = ms.sequence_editor_create()
    file = lambda x: f"preview_{x[0]}_{x[1]:04d}.png"
    st = se.strips.new_image("v", os.path.join(DIR, file(seq[0])), 1, 1)
    for x in seq[1:]:
        st.elements.append(file(x))
    st.frame_final_duration = len(seq)
    i = 0
    while i < len(seq):                                  # 左上に動きの名前を出す
        j = i
        while j < len(seq) and seq[j][0] == seq[i][0]:
            j += 1
        t = se.strips.new_effect(name=f"t{i}", type="TEXT", channel=2, frame_start=i + 1, length=j - i)
        t.text, t.font_size, t.location = seq[i][0], 26, (.02, .95)
        t.anchor_x, t.anchor_y, t.blend_type = "LEFT", "TOP", "ALPHA_OVER"
        i = j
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
    ms.render.filepath = os.path.join(OUTD, f"preview_anim_{out}.mp4")
    bpy.ops.render.render(animation=True, scene=out)
    print("MOVIE", ms.render.filepath, len(seq), flush=True)


def frames_of(n, times=1):
    act = bpy.data.actions[n]
    N = int(act.frame_range[1])
    if n == "EarsUpWave":
        return [(n, range(LOOP[1]))] + [(n, range(*LOOP))] * (times - 1) + [(n, range(LOOP[1], N + 1))]
    return [(n, range(N))] * {"Walk": 5, "Run": 7}.get(n, 1) if act.use_cyclic else [(n, range(N + 1))]


PICK = {"JumpDown": [0, 9, 13, 16, 20, 25, 29, 31, 34, 40, 45, 52, 60, 74, 96, 110], "Dodge": [0, 5, 8, 12, 17, 20, 23, 26, 29, 31, 34, 38, 50, 66, 78, 92],
        "WindSickle": [0, 6, 11, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24, 26, 30, 42], "EarsUpWave": [0, 10, 13, 15, 18, 40, 66, 77, 86, 94, 104, 109, 119, 156, 170, 184], "Talk": [0, 12, 16, 24, 34, 41, 50, 59, 63, 68, 78, 86, 92, 104, 115, 124]}
FACE = {"EarsUpWave": [0, 10, 15, 20, 44, 62, 68, 77, 90, 100, 109, 119, 129, 150, 160, 174], "Talk": [5, 12, 18, 26, 36, 44, 52, 62, 70, 78, 86, 92, 100, 106, 115, 124]}
for n in NAMES:
    act = bpy.data.actions[n]
    N = int(act.frame_range[1])
    sc.cycles.samples = 24
    if "face" in OPT:
        sheet(n, face, FR or FACE.get(n) or [round(i * N / 11) for i in range(12)], f"anim_{n}_face", 4)
    elif "still" in OPT:
        sc.cycles.samples = 64
        sheet(n, lambda a, f, k: [view(a, f, 48, 8, 140, (1280, 860), (0, 4, 44))], FR, f"anim_{n}_still", 1)
    elif not OPT or FR:
        sheet(n, two, FR or PICK.get(n) or [round(i * N / (12 if act.use_cyclic else 11)) for i in range(12)], f"anim_{n}", 4)
    if "movie" in OPT:
        sc.cycles.samples = 12
        s = clip(frames_of(n))
        movie(s + [s[-1]] * (0 if act.use_cyclic else 20), n)
if "join" in OPT:
    sc.cycles.samples = 12
    s = []
    for n in NAMES:
        s += clip(frames_of(n, 2))
        if not bpy.data.actions[n].use_cyclic:
            s += [s[-1]] * (30 if n == "Sad" else 6)
    movie(s, "all")
