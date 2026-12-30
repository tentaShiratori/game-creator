"""
boy.blend からプレビュー画像を作る (create_boy.py の最後にも自動で呼ばれる)。

  blender -b assets/models/boy-claude/boy.blend --python assets/models/boy-claude/render_preview.py -- [--reference 三面図.jpg]

front / side / back は三面図と同じ縮尺の平行投影。three_quarter だけ透視投影。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PREVIEW = os.path.join(OUT_DIR, "preview")
DEFAULT_REF = os.path.join(os.path.expanduser("~"), "wolf-reference", "boy_turnaround.jpg")
S = 1.45 / 595.0
K = 2                      # 三面図の何倍で描くか
# 三面図での切り出し範囲 (中心 x, 地面 y)。幅 440 x 高さ 640 px
VIEWS = {"front": (253.5, 641), "side": (636, 643), "back": (1035.5, 639)}
CW, CH = 440, 640
TOP = 30                   # 切り出しの上端は地面から CH-TOP 上


def setup():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    w = bpy.data.worlds.new("Preview")
    sc.world = w
    nt = w.node_tree
    # 背景は白、照明としては少し暗く
    bg = nt.nodes["Background"]
    bg.inputs[0].default_value = (1, 1, 1, 1)
    bg.inputs[1].default_value = .72
    b2 = nt.nodes.new("ShaderNodeBackground")
    b2.inputs[0].default_value = (1, 1, 1, 1)
    mx, lp = nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeLightPath")
    nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
    nt.links.new(bg.outputs[0], mx.inputs[1])
    nt.links.new(b2.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["World Output"].inputs[0])
    sun = bpy.data.objects.new("PreviewSun", bpy.data.lights.new("PreviewSun", "SUN"))
    sun.data.energy = 1.15
    sun.data.angle = .3
    sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam, sun


def aim(o, frm, to):
    o.location = frm
    o.rotation_euler = (Vector(to) - Vector(frm)).to_track_quat("-Z", "Y").to_euler()


def shot(sc, cam, sun, name, direction, ortho=True, size=None, target=None, scale=None, dist=6, lens=70):
    d = Vector(direction).normalized()
    target = Vector(target or (0, 0, (CH / 2 - TOP) * S))
    aim(cam, target + d * dist, target)
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.data.ortho_scale = scale or CH * S
    else:
        cam.data.lens = lens
    side = d.cross(Vector((0, 0, 1)))
    aim(sun, target + d * 3 + Vector((0, 0, 2.6)) - side * -1.6, target)
    sc.render.resolution_x, sc.render.resolution_y = size or (CW * K, CH * K)
    path = os.path.join(PREVIEW, name + ".png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def load(path):
    im = bpy.data.images.load(path, check_existing=False)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1, :, :3]


def save(a, name):
    h, w = a.shape[:2]
    im = bpy.data.images.new(name, w, h)
    im.pixels.foreach_set(np.dstack([a, np.ones((h, w))])[::-1].astype(np.float32).ravel())
    im.filepath_raw, im.file_format = os.path.join(PREVIEW, name + ".png"), "PNG"
    im.save()
    bpy.data.images.remove(im)


def ref_crop(ref, view):
    cx, gy = VIEWS[view]
    x0, y1 = int(round(cx - CW / 2)), int(gy + TOP)
    out = np.ones((CH, CW, 3), np.float32)
    X0, X1 = max(0, x0), min(ref.shape[1], x0 + CW)
    out[:, X0 - x0:X1 - x0] = ref[y1 - CH:y1, X0:X1]
    # 隣の図が入る部分を白で消す
    lim = {"side": (130, 330), "front": (0, 440), "back": (0, 440)}[view]
    out[:, :lim[0]] = 1; out[:, lim[1]:] = 1
    return out


def render_all(ref_path=DEFAULT_REF):
    os.makedirs(PREVIEW, exist_ok=True)
    sc, cam, sun = setup()
    arm = bpy.data.objects["BoyArmature"]
    arm.data.pose_position = "REST"
    dirs = {"front": (0, -1, 0), "side": (1, 0, 0), "back": (0, 1, 0)}
    imgs = {k: load(shot(sc, cam, sun, k, d)) for k, d in dirs.items()}
    shot(sc, cam, sun, "three_quarter", (.62, -1, .22), False, (1000, 1280), (0, 0, .73), dist=4.6, lens=88)
    shot(sc, cam, sun, "three_quarter_back", (-.7, 1, .25), False, (1000, 1280), (0, 0, .73), dist=4.6, lens=88)
    shot(sc, cam, sun, "face", (.45, -1, .05), False, (1000, 1000), (0, 0, 1.24), dist=2.2, lens=130)

    if os.path.exists(ref_path):
        ref = load(ref_path)
        top, bot, ov = [], [], []
        for k in VIEWS:
            r = np.repeat(np.repeat(ref_crop(ref, k), K, 0), K, 1)
            m = imgs[k]
            top.append(r); bot.append(m)
            rs, ms = r.min(2) < .9, m.min(2) < .9
            o = np.ones_like(r)
            o[rs & ms] = (.75, .75, .75); o[rs & ~ms] = (.9, .25, .2); o[ms & ~rs] = (.2, .4, .95)
            ov.append(o)
            print(f"SILHOUETTE_IOU {k} {(rs & ms).sum() / (rs | ms).sum():.3f}")
        save(np.vstack([np.hstack(top), np.hstack(bot)]), "comparison")
        save(np.hstack(ov)[::2, ::2], "silhouette_overlay")
    else:
        print("参考画像が無いので比較画像は省略:", ref_path)

    # 動きの確認用
    arm.data.pose_position = "POSE"
    frames = []
    for act, fs, dr in (("Idle", (1, 24, 68), (.5, -1, .1)), ("Walk", (1, 5, 9, 13, 16, 24), (1, -.25, .08))):
        arm.animation_data.action = bpy.data.actions[act]
        for f in fs:
            sc.frame_set(f)
            p = shot(sc, cam, sun, "_tmp", dr, size=(440, 640))
            frames.append(load(p))
    os.remove(os.path.join(PREVIEW, "_tmp.png"))
    save(np.hstack(frames), "animation")


if __name__ == "__main__":
    av = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    render_all(av[av.index("--reference") + 1] if "--reference" in av else DEFAULT_REF)
