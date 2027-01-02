"""動きの絵と動画を作る。描くのと、まとめるのを分けてある。

  blender --background kurage_anim.blend --python preview_anim.py -- frames <作業用フォルダー> <動き>:<始め>-<終わり>[/<間>] ...
  blender --background --python preview_anim.py -- sheet <作業用フォルダー> <動き> [コマ,コマ,...]      preview_anim_<動き>.png
  blender --background --python preview_anim.py -- movie <作業用フォルダー> <動き>[:始め-終わり][*回数] ...    preview_anim_all.mp4（つないだ1本）

左（上の段）が横、右（下の段）が斜め前。床の目盛りは60cmで、Move は進む分だけ後ろへ流れる。出力先は環境変数 PREVIEW_OUT で変えられる
"""
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("PREVIEW_OUT", HERE)
MODE, WORK, *args = sys.argv[sys.argv.index("--") + 1:]
INFO = json.load(open(os.path.join(HERE, "anim_kurage_events.json"), encoding="utf-8"))
VIEWS = {"side": (90, 3), "front": (-28, 5)}
RES, WIDTH, TO = (560, 480), 500, (0, -8, 165)


def px(path):
    im = bpy.data.images.load(path, check_existing=False)
    a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(im.size[1], im.size[0], 4)
    bpy.data.images.remove(im)
    return a


def write(a, path):
    im = bpy.data.images.new("o", a.shape[1], a.shape[0])
    im.pixels.foreach_set(a.astype(np.float32).ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


def frames():
    sys.argv = ["x", "--", "nothing"]                   # 照明と空は、止まった姿の絵と同じものを使う
    src = os.path.join(HERE, "preview_kurage.py")
    g = {"__file__": src, "__name__": "p"}
    exec(compile(open(src, encoding="utf-8").read(), src, "exec"), g)
    sc, rig, cam, piv, Vector = (g[k] for k in ("sc", "rig", "cam", "piv", "Vector"))
    sc.cycles.samples, sc.view_settings.exposure = 12, .3
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.use_persistent_data = True
    g["bg2"].inputs[0].default_value = (.045, .049, .064, 1)
    vs, fs = [], []
    for i in range(-14, 15):
        for a in ((i * 60 - .8, i * 60 + .8, -840, 840), (-840, 840, i * 60 - .8, i * 60 + .8)):
            k = len(vs)
            vs += [(a[0], a[2], .1), (a[1], a[2], .1), (a[1], a[3], .1), (a[0], a[3], .1)]
            fs.append((k, k + 1, k + 2, k + 3))
    m = bpy.data.meshes.new("grid")
    m.from_pydata(vs, [], fs)
    m.materials.append(g["mat"]("grid", (.16, .16, .2), .9))
    grid = bpy.data.objects.new("grid", m)
    sc.collection.objects.link(grid)
    for a in args:
        name, r = a.split(":")
        r, _, by = r.partition("/")
        s, e = (int(x) for x in r.split("-"))
        rig.animation_data.action = bpy.data.actions[name]
        for f in range(s, e + 1, int(by or 1)):
            sc.frame_set(f)
            grid.location.y = INFO[name].get("travel_cm", [0] * 999)[f] % 60
            for v, (az, el) in VIEWS.items():
                az, el = math.radians(az), math.radians(el)
                d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
                cam.data.lens = 36 * 1200 / WIDTH
                cam.location = Vector(TO) + d * 1200
                cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
                piv.rotation_euler = (0, 0, az)
                sc.render.filepath = os.path.join(WORK, f"{name}_{v}_{f:04d}.png")
                bpy.ops.render.render(write_still=True)
    print("FRAMES", args)


def sheet():
    name = args[0]
    fr = [int(x) for x in args[1].split(",")] if len(args) > 1 else sorted({round(i * INFO[name]["frames"] / 11) for i in range(12)})
    fr = [f for f in fr if os.path.exists(os.path.join(WORK, f"{name}_side_{f:04d}.png"))]
    cols, lines = min(6, len(fr)), []
    for i in range(0, len(fr), cols):
        for v in VIEWS:
            r = [px(os.path.join(WORK, f"{name}_{v}_{f:04d}.png")) for f in fr[i:i + cols]]
            lines.append(np.concatenate(r + [np.zeros_like(r[0])] * (cols - len(r)), 1))
    write(np.concatenate(lines[::-1], 0), os.path.join(OUT, f"preview_anim_{name}.png"))
    print("SHEET", name, fr)


def movie():
    seq = []
    for a in args:
        a, _, k = a.partition("*")
        name, _, r = a.partition(":")
        s, e = (int(x) for x in r.split("-")) if r else (0, INFO[name]["frames"] - (1 if INFO[name]["loop"] else 0))
        seq += [(name, f) for f in range(s, e + 1)] * int(k or 1)
    seq += [seq[-1]] * 20
    for name, f in set(seq):
        p = os.path.join(WORK, f"two_{name}_{f:04d}.png")
        if not os.path.exists(p):
            write(np.concatenate([px(os.path.join(WORK, f"{name}_{v}_{f:04d}.png")) for v in VIEWS], 1), p)
    ms = bpy.data.scenes.new("movie")
    st = ms.sequence_editor_create().strips.new_image("v", os.path.join(WORK, "two_%s_%04d.png" % seq[0]), 1, 1)
    for x in seq[1:]:
        st.elements.append("two_%s_%04d.png" % x)
    st.frame_final_duration = len(seq)
    ms.frame_start, ms.frame_end, ms.render.fps = 1, len(seq), 30
    ms.render.resolution_x, ms.render.resolution_y = RES[0] * 2, RES[1]
    ms.view_settings.view_transform = "Standard"
    ms.render.image_settings.media_type = "VIDEO"
    ms.render.image_settings.file_format = "FFMPEG"
    ms.render.ffmpeg.format, ms.render.ffmpeg.codec, ms.render.ffmpeg.constant_rate_factor = "MPEG4", "H264", "HIGH"
    ms.render.use_stamp_filename = ms.render.use_stamp_scene = False
    ms.render.filepath = os.path.join(OUT, "preview_anim_all.mp4")
    bpy.ops.render.render(animation=True, scene="movie")
    print("MOVIE", len(seq))


{"frames": frames, "sheet": sheet, "movie": movie}[MODE]()
