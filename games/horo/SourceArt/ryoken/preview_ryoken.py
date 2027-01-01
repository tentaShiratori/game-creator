"""ryoken.blend を描画して preview_*.png を作る。

  blender --background ryoken.blend --python preview_ryoken.py -- [名前 ...]

名前を分けて、いくつかの Blender で同時に描いてよい。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "../../../../design/enemies/grok-enemy-ryoken.jpg")
want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUTD = os.environ.get("PREVIEW_OUT", HERE)
sc = bpy.context.scene
sc.render.use_stamp_filename = sc.render.use_stamp_scene = False       # 絵の付帯情報に、手元のフォルダの場所を残さない
rig = bpy.data.objects["Armature"]
sc.render.engine = "CYCLES"
sc.cycles.samples = 64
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


def mat(name, color, rough=.8, emit=None):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*emit, 1), 1
        b.inputs["Specular IOR Level"].default_value = 0
    return m


# 背景は設定画と同じ、暗い紺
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
e = rp.color_ramp.elements
e[0].position, e[0].color = .1, (.030, .033, .046, 1)
e[1].position, e[1].color = 1, (.012, .013, .020, 1)
e.new(.5).color = (.026, .030, .046, 1)
bg2, lp, mx = nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeMixShader")
bg2.inputs[0].default_value = (.026, .029, .040, 1)
nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
nt.links.new(bg2.outputs[0], mx.inputs[1])
nt.links.new(bg.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_WORLD").inputs[0])

fm = bpy.data.meshes.new("floor")
fm.from_pydata([(x, y, 0) for x, y in ((-9000, -9000), (9000, -9000), (9000, 9000), (-9000, 9000))], [], [(0, 1, 2, 3)])
floor = bpy.data.objects.new("floor", fm)
sc.collection.objects.link(floor)
fm.materials.append(mat("floor", (.1, .1, .1), .9))
floor.is_shadow_catcher = True
piv = bpy.data.objects.new("lights", None)
sc.collection.objects.link(piv)
LIGHTS = []


def light(loc, size, power, col, to=(0, 0, 150)):
    """カメラの向きに付いて回る照明。カメラは -Y 側"""
    l = bpy.data.lights.new("a", "AREA")
    l.shape = "RECTANGLE"
    l.size, l.size_y = size
    l.energy, l.color = power * .42 ** 2, col
    o = bpy.data.objects.new("a", l)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    o.parent = piv
    o.visible_camera = False
    sc.collection.objects.link(o)
    LIGHTS.append(o)


K = .42                                                # 照明は大猪の大きさに合わせてあるので、縮める
piv.scale = (K, K, K)


light((-420, -560, 820), (200, 200), 13e6, (1, .93, .82))          # 左上の手前から。面の向きがよく分かる
light((620, -620, 260), (500, 400), .9e6, (.70, .80, 1))
light((700, 620, 620), (200, 500), 5.5e6, (.72, .82, 1))             # 右奥からのふち
light((-760, 420, 420), (200, 500), 3.0e6, (.80, .86, 1))

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_end = 20000
sc.collection.objects.link(cam)
sc.camera = cam
ob = bpy.data.objects["SK_Enemy_Ryoken"]
color_mats = list(ob.data.materials)
gray, black, white = mat("clay", (.42, .42, .43), .8), mat("black", (0, 0, 0), 1, (.0, .0, .0)), mat("white", (.2, .2, .2), 1, (.25, .25, .25))


def look(kind):
    for i, x in enumerate(color_mats):
        ob.data.materials[i] = {"color": x, "clay": gray if "Hole" not in x.name else black, "black": black}[kind]
    for o in LIGHTS:
        o.hide_render = kind == "black"
    floor.hide_render = kind == "black"
    bg.inputs[1].default_value = 22 if kind == "black" else 1


def shot(name, act, az, el=4, width=250, to=(0, 8, 56), res=(1152, 864), dist=700, kind="color"):
    """az: 0 = 正面、90 = キャラクターの左（+X）側。width は画面に入る幅（cm）"""
    if want and name not in want:
        return
    look(kind)
    rig.animation_data.action = bpy.data.actions[act]
    sc.frame_set(0)
    a, e_ = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e_), -math.cos(a) * math.cos(e_), math.sin(e_)))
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


def yuu(x, y, m):
    """ユウの背丈（120cm）の人形。頭の大きい7歳の体つき"""
    obs = []

    def limb(a, b, r):
        a, b = Vector(a) + Vector((x, y, 0)), Vector(b) + Vector((x, y, 0))
        bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=(b - a).length, location=(a + b) / 2, rotation=(b - a).to_track_quat("Z", "Y").to_euler())
        obs.append(bpy.context.object)
    for s in (1, -1):
        limb((s * 5, -s * 4, 0), (s * 5, -s * 4, 52), 4.5)
        limb((s * 11, -s * 8, 90), (s * 15, -s * 11, 55), 3)
    limb((0, 0, 50), (0, 0, 95), 11)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=12, location=(x, y, 108), segments=24, ring_count=16)
    obs.append(bpy.context.object)
    for o in obs:
        o.data.materials.append(m)
    return obs


REFV = dict(az=50, el=4, width=236, to=(12, 4, 56), dist=620)
shot("clay_ref", "Stand", **REFV, kind="clay")
shot("clay_side", "Stand", 90, 2, 260, (0, 6, 58), kind="clay")
shot("clay_front", "Stand", 0, 2, 180, (0, 0, 58), kind="clay")
shot("silhouette_ref", "Stand", **REFV, kind="black")
shot("silhouette_side", "Stand", 90, 2, 260, (0, 6, 58), kind="black")
shot("side_left", "Stand", 90, 3, 260, (0, 6, 58))
shot("side_right", "Stand", -90, 3, 260, (0, 6, 58))
shot("front", "Stand", 6, 4, 190, (0, 0, 58))
shot("back", "Stand", 212, 16, 260, (0, 6, 52))
shot("face", "Stand", 34, 3, 84, (4, -74, 62))
shot("leg", "Stand", -38, 8, 96, (-10, -46, 40))
shot("test_pounce", "TestPounce", 62, 5, 290, (0, 0, 60))
shot("test_spit", "TestSpit", 62, 5, 270, (0, 0, 62))
shot("test_slip", "TestSlip", 62, 5, 270, (0, 0, 52))
shot("test_collapse", "TestCollapse", 62, 8, 270, (0, 0, 46))
if not want or "reference_pose" in want:
    P = yuu(-62, -104, white)
    shot("reference_pose", "Stand", **REFV)
    for o in P:
        o.hide_render = True
    A, B = px(REF), px(os.path.join(OUTD, "preview_reference_pose.png"))
    save(np.concatenate([A, B], 1), "compare")
if not want or "head" in want:                                            # 頭だけを、真横、正面、斜め前、設定画の向きで並べる
    names = []
    for n, az, el in (("side", -90, 3), ("front", 6, 4), ("quarter", -38, 8), ("ref", 50, 4)):
        want.append("_h" + n)
        shot("_h" + n, "Stand", az, el, 104, (8, -66, 66), res=(960, 720))
        names.append(os.path.join(OUTD, f"preview__h{n}.png"))
    A = [px(n) for n in names]
    for n in names:
        os.remove(n)
    save(np.concatenate([np.concatenate(A[2:], 1), np.concatenate(A[:2], 1)], 0), "head")
    want = [n for n in want if not n.startswith("_h")]
if not want or "scale" in want:
    P = yuu(40, -150, white)
    with bpy.data.libraries.load(os.path.join(HERE, "../wakaryu/wakaryu.blend")) as (a, b):
        b.objects, b.actions = ["SK_Horo_Wakaryu", "Armature"], ["Stand"]
    dr = next(o for o in b.objects if o.type == "ARMATURE")
    for o in b.objects:
        sc.collection.objects.link(o)
    dr.animation_data_create().action = b.actions[0]
    dr.rotation_euler = (0, 0, math.pi)                                   # 若龍と向き合わせる
    dr.location = (0, -290, 0)
    shot("scale", "Stand", 90, 4, 560, (0, -130, 88), res=(1600, 640), dist=1800)
