"""yokuryu.blend を描画して preview_*.png を作る。

  blender --background yokuryu.blend --python preview_yokuryu.py -- [名前 ...]
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "../../../../design/yokuryu/grok-yokuryu-v2.jpg")
want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUTD = os.environ.get("PREVIEW_OUT", HERE)
sc = bpy.context.scene
rig = bpy.data.objects["Armature"]
sc.render.engine = "CYCLES"
sc.cycles.samples = 96
sc.cycles.use_denoising = True
sc.cycles.transparent_max_bounces = 24
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "OPTIX"
    p.get_devices()
    for d in p.devices:
        d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as e:
    print("CPU", e)
sc.view_settings.view_transform = "Standard"

# 空。地平線の桃色から、上の紺へ
w = bpy.data.worlds.new("w")
sc.world = w
if w.node_tree is None:
    w.use_nodes = True
nt = w.node_tree
bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
tc, sx, rp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(tc.outputs["Window"], sx.inputs[0])
nt.links.new(sx.outputs[1], rp.inputs[0])
nt.links.new(rp.outputs[0], bg.inputs[0])
bg2 = nt.nodes.new("ShaderNodeBackground")              # 映り込みと環境の光は、背景より暗くする
bg2.inputs[0].default_value = (.010, .009, .016, 1)
lp, mx = nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMixShader")
nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
nt.links.new(bg2.outputs[0], mx.inputs[1])
nt.links.new(bg.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_WORLD").inputs[0])
e = rp.color_ramp.elements
e[0].position, e[0].color = .05, (.170, .085, .110, 1)
e[1].position, e[1].color = 1, (.016, .015, .040, 1)
e.new(.45).color = (.055, .042, .085, 1)

fm = bpy.data.meshes.new("floor")
fm.from_pydata([(x, y, 0) for x, y in ((-9000, -3000), (9000, -3000), (9000, 95), (-9000, 95))], [], [(0, 1, 2, 3)])
floor = bpy.data.objects.new("floor", fm)
sc.collection.objects.link(floor)
m = bpy.data.materials.new("floor")
if m.node_tree is None:
    m.use_nodes = True
b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
b.inputs["Base Color"].default_value = (.022, .018, .030, 1)
b.inputs["Roughness"].default_value = .75
fm.materials.append(m)

piv = bpy.data.objects.new("lights", None)
sc.collection.objects.link(piv)
floor.parent = piv


LIGHTS = []


def light(loc, size, power, col, to=(0, 0, 160)):
    """カメラの向きに付いて回る照明。カメラは -Y 側"""
    l = bpy.data.lights.new("a", "AREA")
    l.shape = "RECTANGLE"
    l.size, l.size_y = size
    l.energy, l.color = power, col
    o = bpy.data.objects.new("a", l)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    o.parent = piv
    o.visible_camera = False
    o["power"] = power
    LIGHTS.append(o)
    sc.collection.objects.link(o)


light((-450, -600, 900), (420, 90), 1.6e6, (.95, .97, 1))
light((700, -500, 420), (60, 600), .7e6, (.70, .80, 1))
light((-800, 350, 350), (90, 700), 2.0e6, (.75, .62, 1))
light((650, 700, 600), (110, 800), 2.8e6, (.9, .78, 1))
light((0, -900, 60), (900, 60), .12e6, (1, .75, .70))

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_end = 20000
sc.collection.objects.link(cam)
sc.camera = cam


gray = bpy.data.materials.new("clay")
hid = bpy.data.materials.new("hidden")
for q in (gray, hid):
    if q.node_tree is None:
        q.use_nodes = True
b = next(n for n in gray.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (.62, .62, .63, 1), .42
b = next(n for n in hid.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
b.inputs["Alpha"].default_value = 0
body = bpy.data.objects["SK_Horo_Yokuryu"].data
color_mats = list(body.materials)


lk = nt.links
key = nt.nodes.new("ShaderNodeRGB")
key.outputs[0].default_value = (.045, .045, .048, 1)


def clay(on):
    """炎、ひび、虹色を消した灰色一色にする"""
    sc.view_settings.exposure = .55 if on else 0
    for i, l in enumerate(LIGHTS):                       # 形が読めるよう、上からの光を強く、まわりを弱くする
        l.data.energy = l["power"] * ((3.2 if i == 0 else .28) if on else 1)
    lk.new((key if on else rp).outputs[0], bg.inputs[0])
    for i, x in enumerate(color_mats):
        body.materials[i] = (hid if x.name == "M_WingFire" else gray) if on else x


def shot(name, act, az, el=3, width=596, to=(0, 31, 201), res=(1168, 880), dist=1500):
    """az: 0 = 正面、90 = キャラクターの左（+X）側。width は画面に入る幅（cm）"""
    if want and name not in want:
        return
    rig.animation_data.action = bpy.data.actions[act]
    sc.frame_set(0)
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.data.lens = 36 * dist / width
    cam.location = Vector(to) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    piv.rotation_euler = (0, 0, a)
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(OUTD, f"preview_{name}.png")
    bpy.ops.render.render(write_still=True)


def px(path):
    im = bpy.data.images.load(path, check_existing=False)
    a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(a)
    return a.reshape(im.size[1], im.size[0], 4)


def save(a, name):
    im = bpy.data.images.new(name, a.shape[1], a.shape[0])
    im.pixels.foreach_set(a.astype(np.float32).ravel())
    im.filepath_raw, im.file_format = os.path.join(OUTD, f"preview_{name}.png"), "PNG"
    im.save()


clay(True)
shot("clay_pose", "Stand", -65)
shot("clay_left", "Stand", 60, 4, 620, (0, 40, 195))
clay(False)
shot("reference_pose", "Stand", -65)
shot("face", "Stand", -62, 2, 165, (0, -190, 292), (1280, 1080))
shot("face_ref", "Stand", -65, 3, 163.3, (0, -170.2, 306.7), (1280, 1120))
shot("face_front", "Stand", -20, -4, 165, (0, -190, 292), (1280, 1080))
shot("face_left", "Stand", 58, 6, 190, (0, -180, 300), (1280, 1080))
shot("front", "Stand", 0, 3, 640, (0, 31, 195))
shot("threequarter", "Stand", 38, 5, 640, (0, 10, 195))
shot("side_left", "Stand", 90, 3, 640)
shot("back", "Stand", 205, 14, 640, (0, 40, 195))
shot("test_fold", "TestFold", -65, 5, 640)
shot("test_spread", "TestSpread", -30, 22, 860, (0, 20, 200))
shot("test_bend", "TestBend", -65, 5, 640)


def rider():
    """ユウの大きさ（120cm）の人形を、首の付け根に座らせる"""
    m = bpy.data.materials.new("rider")
    if m.node_tree is None:
        m.use_nodes = True
    next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (.75, .7, .3, 1)
    obs = []

    def limb(a, b, r):
        a, b = Vector(a), Vector(b)
        bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=(b - a).length + r, location=(a + b) / 2, rotation=(b - a).to_track_quat("Z", "Y").to_euler())
        obs.append(bpy.context.object)
    hip = Vector((0, -78, 199))
    limb(hip, hip + Vector((0, -4, 36)), 10)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=11, location=hip + Vector((0, -6, 55)))
    obs.append(bpy.context.object)
    for s in (1, -1):
        limb(hip + Vector((s * 8, 0, 0)), hip + Vector((s * 31, -20, -8)), 5.5)
        limb(hip + Vector((s * 31, -20, -8)), hip + Vector((s * 35, -12, -36)), 4.5)
        limb(hip + Vector((s * 12, -4, 32)), hip + Vector((s * 13, -32, 14)), 3.5)
    for o in obs:
        o.data.materials.append(m)
    return obs


if not want or "scale" in want:
    obs = rider()
    shot("scale", "Stand", -65, 8, 420, (0, -60, 200))
    for o in obs:
        o.hide_render = True
if not want or "clay_pose" in want:                      # 設定画も灰色にして並べる
    A, B = px(REF), px(os.path.join(OUTD, "preview_clay_pose.png"))
    g = (A[..., :3] @ np.array([.3, .59, .11], np.float32)) ** .75
    A[..., :3] = g[..., None]
    save(np.concatenate([A, B], 1), "clay")
if not want or "reference_pose" in want:
    A, B = px(REF), px(os.path.join(OUTD, "preview_reference_pose.png"))
    save(np.concatenate([A, B], 1), "compare")
    if "PREVIEW_OUT" in os.environ:
        save(A * .5 + B * .5, "overlay")
if not want or "face_ref" in want:                       # 設定画の顔だけを切り出し、同じ角度の顔と並べる
    A, B = px(REF), px(os.path.join(OUTD, "preview_face_ref.png"))
    x0, y0, w_, h_ = 780, 90, 320, 280
    A = A[::-1][y0:y0 + h_, x0:x0 + w_]
    yy, xx = (np.arange(h_ * 4) + .5) / 4 - .5, (np.arange(w_ * 4) + .5) / 4 - .5
    y1, x1 = np.clip(yy.astype(int), 0, h_ - 2), np.clip(xx.astype(int), 0, w_ - 2)
    fy, fx = (yy - y1)[:, None, None], (xx - x1)[None, :, None]
    A = (A[y1][:, x1] * (1 - fx) + A[y1][:, x1 + 1] * fx) * (1 - fy) + (A[y1 + 1][:, x1] * (1 - fx) + A[y1 + 1][:, x1 + 1] * fx) * fy
    save(np.concatenate([A[::-1], B], 1), "face_compare")
