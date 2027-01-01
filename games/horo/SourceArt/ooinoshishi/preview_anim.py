"""動きの絵と動画を作る。1回を短く分けて描けるよう、描くのと、まとめるのを別にしてある。

  blender --background ooinoshishi_anim.blend --python preview_anim.py -- frames <作業用フォルダー> <動き>:<始め>-<終わり>[/<間>] ...
  blender --background --python preview_anim.py -- sheet <作業用フォルダー> <動き> [コマ,コマ,...]
  blender --background --python preview_anim.py -- movie <作業用フォルダー> <名前> <動き>[*回数] ...
  blender --background ooinoshishi_anim.blend --python preview_anim.py -- healed <作業用フォルダー>      正気に戻る場面の寄り（preview_healed.png）

絵は上の段が横、下の段が斜め前。地面の目盛りは50cmで、進んだ長さの分だけ後ろへ流れる。
出力先は環境変数 PREVIEW_OUT、動きの記録は EVENTS で変えられる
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
INFO = json.load(open(os.environ.get("EVENTS", os.path.join(HERE, "anim_ooinoshishi_events.json")), encoding="utf-8"))["animations"]
VIEWS = {"side": (90, 4), "front": (38, 7)}
if "AZ" in os.environ:                                  # 例: "-90,4;20,10"
    VIEWS = {f"v{i}": tuple(float(y) for y in x.split(",")) for i, x in enumerate(os.environ["AZ"].split(";"))}
RES, WIDTH, TO = (640, 432), 830, (60, 0, 168)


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
    src = os.path.join(HERE, "preview_ooinoshishi.py")
    g = {"__file__": src, "__name__": "p"}
    exec(compile(open(src, encoding="utf-8").read(), src, "exec"), g)
    sc, rig, cam, piv, floor, Vector = (g[k] for k in ("sc", "rig", "cam", "piv", "floor", "Vector"))
    sc.cycles.samples = 14
    sc.view_settings.exposure = .55
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.render.use_persistent_data = True
    floor.is_shadow_catcher = False                     # 床より下に入った所は、隠れて見えない
    floor.data.materials[0] = g["mat"]("soil", (.050, .045, .042), .95)
    vs, fs = [], []
    for i in range(-40, 41):
        for a in ((i * 50 - .9, i * 50 + .9, -2000, 2000), (-2000, 2000, i * 50 - .9, i * 50 + .9)):
            k = len(vs)
            vs += [(a[0], a[2], .1), (a[1], a[2], .1), (a[1], a[3], .1), (a[0], a[3], .1)]
            fs.append((k, k + 1, k + 2, k + 3))
    m = bpy.data.meshes.new("grid")
    m.from_pydata(vs, [], fs)
    m.materials.append(g["mat"]("grid", (.13, .12, .11), .95))
    grid = bpy.data.objects.new("grid", m)
    sc.collection.objects.link(grid)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1)
    rock = bpy.context.object
    for v in rock.data.vertices:
        c = v.co.copy()
        v.co *= 1 + .07 * math.sin(c.x * 5 + 1) * math.sin(c.y * 4 + 2) + .05 * math.sin(c.z * 7)
    rock.data.materials.append(g["mat"]("rock", (.16, .15, .14), .95))
    for a in args:
        name, r = a.split(":")
        r, _, by = r.partition("/")
        s, e = (int(x) for x in r.split("-"))
        rig.animation_data.action = bpy.data.actions[name]
        X, path = INFO[name].get("travel_cm"), INFO[name].get("rock", {}).get("center_cm")
        rock.hide_render = path is None
        for f in range(s, e + 1, int(by or 1)):
            sc.frame_set(f)
            grid.location.x = -((X[f] if X else 0) % 50)
            if path:
                rock.location, rock.scale = path[f], [INFO[name]["rock"]["radius_cm"]] * 3
                rock.rotation_euler = (0, (path[f][0] - path[0][0]) / rock.scale[0], 0)
            for v, (az, el) in VIEWS.items():
                az, el = math.radians(az), math.radians(el)
                d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
                cam.data.lens = 36 * 1700 / WIDTH
                cam.location = Vector(TO) + d * 1700
                cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
                piv.rotation_euler = (0, 0, az + math.pi / 2)
                sc.render.filepath = os.path.join(WORK, f"{name}_{v}_{f:04d}.png")
                bpy.ops.render.render(write_still=True)
    print("FRAMES", args)


def healed():
    """上の段は胸の穴（Healed 0、0.5、1）、下の段は目（倒れる途中、目を閉じた時、穏やかな目）。カメラは UE の場面の最後の寄りと同じ"""
    sys.argv = ["x", "--", "nothing"]
    src = os.path.join(HERE, "preview_ooinoshishi.py")
    g = {"__file__": src, "__name__": "p"}
    exec(compile(open(src, encoding="utf-8").read(), src, "exec"), g)
    sc, rig, cam, Vector = (g[k] for k in ("sc", "rig", "cam", "Vector"))
    sc.cycles.samples, sc.view_settings.exposure = 32, .9
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    rows = []
    for row in ((("Down", 102, 0), ("Down", 102, .5), ("Awaken", 96, 1)), (("Down", 74, 0), ("Awaken", 34, 1), ("Awaken", 96, 1))):
        r = []
        for act, f, h in row:
            rig.animation_data.action = bpy.data.actions[act]
            sc.frame_set(f)
            g["ob"].data.shape_keys.key_blocks["Healed"].value = h
            cam.location = (305, 420, 178)
            to, fov = (Vector((140, -30, 138)), 40) if not rows else (rig.pose.bones["lid_l"].head, 14)
            cam.data.sensor_fit, cam.data.lens = "HORIZONTAL", 18 / math.tan(math.radians(fov / 2))
            d = to - cam.location
            cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
            g["piv"].rotation_euler = (0, 0, math.atan2(-d.y, -d.x) + math.pi / 2)
            sc.render.filepath = os.path.join(WORK, f"healed_{len(rows)}{len(r)}.png")
            bpy.ops.render.render(write_still=True)
            r.append(px(sc.render.filepath))
        rows.append(np.concatenate(r, 1))
    write(np.concatenate(rows[::-1], 0), os.path.join(OUT, "preview_healed.png"))


def sheet():
    name = args[0]
    n = INFO[name]["frames"]
    if len(args) > 1:
        fr = [int(x) for x in args[1].split(",")]
    else:
        k = 12
        fr = sorted({round(i * n / (k if INFO[name]["loop"] else k - 1)) for i in range(k)})
    fr = [f for f in fr if os.path.exists(os.path.join(WORK, f"{name}_{list(VIEWS)[0]}_{f:04d}.png"))]
    cols, lines = min(int(os.environ.get("COLS", 4)), len(fr)), []
    for i in range(0, len(fr), cols):
        for v in VIEWS:
            r = [px(os.path.join(WORK, f"{name}_{v}_{f:04d}.png")) for f in fr[i:i + cols]]
            lines.append(np.concatenate(r + [np.zeros_like(r[0])] * (cols - len(r)), 1))
    write(np.concatenate(lines[::-1], 0), os.path.join(OUT, f"preview_anim_{name}.png"))
    print("SHEET", name, fr)


def movie():
    title, seq = args[0], []
    for a in args[1:]:
        name, _, k = a.partition("*")
        n, loop = INFO[name]["frames"], INFO[name]["loop"]
        seq += [(name, f) for f in range(n if loop else n + 1)] * int(k or 1)
    if not INFO[seq[-1][0]]["loop"]:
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
    ms.render.filepath = os.path.join(OUT, f"preview_anim_{title}.mp4")
    bpy.ops.render.render(animation=True, scene="movie")
    print("MOVIE", title, len(seq))


{"frames": frames, "sheet": sheet, "movie": movie, "healed": healed}[MODE]()
