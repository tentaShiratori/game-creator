"""動きの絵と動画を作る。描くのと、まとめるのを分けてある。

  blender --background wreck_hermit_anim.blend --python preview_anim.py -- frames <作業用フォルダー> <動き>:<始め>-<終わり>[/<間>] ...
  blender --background --python preview_anim.py -- sheet <作業用フォルダー> <動き> [コマ,コマ,...]      preview_anim_<動き>.png
  blender --background --python preview_anim.py -- movie <作業用フォルダー> <動き>[:始め-終わり][*回数] ...    preview_anim_all.mp4（つないだ1本）

左（上の段）が左の横、右（下の段）が設定画と同じ斜め。白い人形はユウの背丈。床の目盛りは100cmで、Walk は進む分だけ後ろへ流れる。
ThrowShip の灰色の箱舟は、投げる船の大きさの見本。環境変数 FAST=1 で、確かめ用の速い描き方にする。出力先は環境変数 PREVIEW_OUT で変えられる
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
SRC = os.environ.get("ANIM_DIR", HERE)
INFO = json.load(open(os.path.join(SRC, "anim_wreck_hermit_events.json"), encoding="utf-8"))["animations"]
VIEWS = {"side": (90, 3), "front": (48, 7)}
if os.environ.get("FACE"):                              # 顔の寄り
    VIEWS = {"face": (30, 4)}
RES, WIDTH, TO = (600, 480), 2000, (230, -40, 470)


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
    src = os.path.join(HERE, "preview_wreck_hermit.py")
    g = {"__file__": src, "__name__": "p"}
    exec(compile(open(src, encoding="utf-8").read(), src, "exec"), g)
    sc, rig, cam, piv, Vector = (g[k] for k in ("sc", "rig", "cam", "piv", "Vector"))
    sc.cycles.samples, sc.view_settings.exposure = 10, .3
    fast = bool(os.environ.get("FAST"))
    if fast:
        sc.render.engine = "BLENDER_WORKBENCH"
        sc.display.shading.light, sc.display.shading.color_type = "STUDIO", "MATERIAL"
        sc.display.shading.show_cavity = True
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.use_persistent_data = True
    g["bg2"].inputs[0].default_value = (.045, .047, .058, 1)
    vs, fs = [], []
    for i in range(-16, 17):
        for a in ((i * 100 - 1.5, i * 100 + 1.5, -1600, 1600), (-1600, 1600, i * 100 - 1.5, i * 100 + 1.5)):
            k = len(vs)
            vs += [(a[0], a[2], .1), (a[1], a[2], .1), (a[1], a[3], .1), (a[0], a[3], .1)]
            fs.append((k, k + 1, k + 2, k + 3))
    m = bpy.data.meshes.new("grid")
    m.from_pydata(vs, [], fs)
    m.materials.append(g["mat"]("grid", (.16, .16, .2), .9))
    grid = bpy.data.objects.new("grid", m)
    sc.collection.objects.link(grid)
    white = g["mat"]("yuu2", (.75, .75, .75), .9)
    doll = g["yuu"](430, 200, white)
    L, B, H = INFO.get("ThrowShip", {}).get("ship", {}).get("size_cm", (600, 190, 130))
    vs, fs = [], []
    for x, y0, zb in ((-.5, .36, -.25), (-.2, .5, -.5), (.2, .46, -.5), (.5, .02, -.1)):
        vs += [(x * L, -y0 * B, H * .5), (x * L, y0 * B, H * .5), (x * L, y0 * B * .5, H * zb), (x * L, -y0 * B * .5, H * zb)]
    for i in range(3):
        fs += [(i * 4 + a, i * 4 + b, i * 4 + b + 4, i * 4 + a + 4) for a, b in ((1, 2), (2, 3), (3, 0))]
    fs += [(0, 1, 2, 3), (12, 13, 14, 15)]
    m = bpy.data.meshes.new("boat")
    m.from_pydata(vs, [], fs)
    m.materials.append(g["mat"]("boat", (.20, .16, .12), .9))
    boat = bpy.data.objects.new("boat", m)
    sc.collection.objects.link(boat)
    key = bpy.data.objects["SK_Boss_WreckHermit"].data.shape_keys.key_blocks["Healed"]
    for a in args:
        name, r = a.split(":")
        r, _, by = r.partition("/")
        s, e = (int(x) for x in r.split("-"))
        rig.animation_data.action = bpy.data.actions[name]
        for f in range(s, e + 1, int(by or 1)):
            sc.frame_set(f)
            I = INFO[name]
            grid.location.x = -(I.get("travel_cm", [0] * 999)[f] % 100)
            boat.hide_render = "ship" not in I
            if "ship" in I:
                boat.location = I["ship"]["center_cm"][f]
                boat.rotation_euler = [math.radians(q) for q in I["ship"]["rot_deg"][f]]
                boat.hide_render = boat.location.z < -40 or boat.location.x > 2500
            h = I.get("healed")
            key.value = min(1, max(0, (f - h[0]["frame"]) / (h[1]["frame"] - h[0]["frame"]))) if h else 0
            for v, (az, el) in VIEWS.items():
                w, to = (WIDTH, TO)
                if v == "face":
                    w, to = 420, tuple(rig.pose.bones["head"].head + Vector((70, 0, 40)))
                elif name == "Emerge":                          # 下から出てくるので、広めに見る
                    w = 1950
                az_, el_ = math.radians(az), math.radians(el)
                d = Vector((math.cos(az_) * math.cos(el_), math.sin(az_) * math.cos(el_), math.sin(el_)))
                cam.data.lens = 36 * 5000 / w
                cam.location = Vector(to) + d * 5000
                cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
                piv.rotation_euler = (0, 0, az_ + math.pi / 2)
                sc.render.filepath = os.path.join(WORK, f"{name}_{v}_{f:04d}.png")
                bpy.ops.render.render(write_still=True)
    print("FRAMES", args)


def sheet():
    name = args[0]
    first = list(VIEWS)[0]
    fr = [int(x) for x in args[1].split(",")] if len(args) > 1 else sorted({round(i * INFO[name]["frames"] / 11) for i in range(12)})
    fr = [f for f in fr if os.path.exists(os.path.join(WORK, f"{name}_{first}_{f:04d}.png"))]
    cols, lines = min(6, len(fr)), []
    for i in range(0, len(fr), cols):
        for v in VIEWS:
            r = [px(os.path.join(WORK, f"{name}_{v}_{f:04d}.png")) for f in fr[i:i + cols]]
            lines.append(np.concatenate(r + [np.zeros_like(r[0])] * (cols - len(r)), 1))
    write(np.concatenate(lines[::-1], 0), os.path.join(OUT, f"preview_anim_{name}{'_face' if first == 'face' else ''}.png"))
    print("SHEET", name, fr)


def movie():
    seq = []
    for a in args:
        a, _, k = a.partition("*")
        name, _, r = a.partition(":")
        s, e = (int(x) for x in r.split("-")) if r else (0, INFO[name]["frames"] - (1 if INFO[name]["loop"] else 0))
        seq += [(name, f) for f in range(s, e + 1)] * int(k or 1)
    seq = [(n, f if os.path.exists(os.path.join(WORK, f"{n}_side_{f:04d}.png")) else f - 1) for n, f in seq]      # 1コマおきに描いた時は、前のコマを続けて見せる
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
