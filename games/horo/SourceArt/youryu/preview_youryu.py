"""youryu.blend を描画して preview_*.png を作る。

  blender --background youryu.blend --python preview_youryu.py -- [名前 ...]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(bpy.data.filepath)
want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
sc = bpy.context.scene
rig = bpy.data.objects["Armature"]
sc.render.engine = "CYCLES"
sc.cycles.samples = 96
sc.cycles.use_denoising = True
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "OPTIX"
    p.get_devices()
    for d in p.devices:
        d.use = d.type == "OPTIX"
    sc.cycles.device = "GPU"
except Exception as e:
    print("CPU", e)
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"


def mat(name, col, strength=None, rough=.6):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    nt = m.node_tree
    if strength is not None:
        nt.nodes.clear()
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*col, 1)
        e.inputs[1].default_value = strength
        nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    else:
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Roughness"].default_value = rough
    return m


# 床から壁へなめらかに続く背景
prof = [(-900, 0), (200, 0)] + [(200 + 260 * math.sin(a), 260 - 260 * math.cos(a)) for a in [i * math.pi / 32 for i in range(1, 17)]] + [(460, 1500)]
me = bpy.data.meshes.new("floor")
me.from_pydata([(x, y, z) for y, z in prof for x in (-1500, 1500)], [],
               [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof) - 1)])
me.shade_smooth()
floor = bpy.data.objects.new("floor", me)
sc.collection.objects.link(floor)
floor.data.materials.append(mat("floor", (.10, .06, .19), rough=.8))
w = bpy.data.worlds.new("w")
sc.world = w
if w.node_tree is None:
    w.use_nodes = True
nt = w.node_tree
bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
tc = nt.nodes.new("ShaderNodeTexCoord")
sx = nt.nodes.new("ShaderNodeSeparateXYZ")
rp = nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(tc.outputs["Generated"], sx.inputs[0])
nt.links.new(sx.outputs[2], rp.inputs[0])
nt.links.new(rp.outputs[0], bg.inputs[0])
rp.color_ramp.elements[0].color = (.20, .085, .26, 1)
rp.color_ramp.elements[1].color = (.012, .010, .035, 1)
rp.color_ramp.elements[1].position = .55

piv = bpy.data.objects.new("lights", None)
sc.collection.objects.link(piv)


def light(loc, size, power, col, to=(0, 0, 28)):
    l = bpy.data.lights.new("a", "AREA")
    l.shape = "RECTANGLE"
    l.size, l.size_y = size
    l.energy, l.color = power, col
    o = bpy.data.objects.new("a", l)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    o.parent = piv
    sc.collection.objects.link(o)


# カメラの向きに付いて回る照明
light((-150, -120, 190), (110, 110), 230000, (1, .97, .92))
light((170, -90, 120), (40, 170), 130000, (.75, .85, 1))
light((-150, 150, 110), (50, 180), 260000, (.80, .62, 1))
light((140, 170, 150), (60, 160), 260000, (.95, .75, .95))
floor.parent = piv
light((0, 150, 60), (300, 40), 500000, (.85, .45, .75), (0, 420, 90))      # 壁の明かり
light((0, -210, 40), (170, 30), 26000, (1, .85, .75))

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.clip_end = 5000
cam.data.lens = 70
sc.collection.objects.link(cam)
sc.camera = cam


def shot(name, act, frame, az, el=8, dist=200, to=(0, 8, 36), res=(1100, 850)):
    """az: 0 = 正面、90 = キャラクターの左（+X）側"""
    if want and not any(x in name for x in want):
        return
    rig.animation_data.action = bpy.data.actions[act]
    sc.frame_set(frame)
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.location = Vector(to) + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    piv.rotation_euler = (0, 0, a)
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(HERE, f"preview_{name}.png")
    bpy.ops.render.render(write_still=True)


shot("front", "Idle", 0, 0, 6, to=(0, 0, 31))
shot("side", "Idle", 0, 90, 5, 205, to=(0, 9, 30))
shot("threequarter", "Idle", 0, -38, 10, 205, to=(0, 6, 30))
shot("back", "Idle", 0, 205, 16, 215, to=(0, 9, 30))
shot("reference_pose", "OfferHold", 0, -24, 5, 200, to=(3, 4, 29), res=(1168, 880))
shot("face", "Idle", 0, -28, 4, 115, to=(0, -15.5, 43))
shot("broken_horn", "Idle", 0, 25, 38, 95, to=(8, -9, 50), res=(900, 700))
shot("hand", "OfferHold", 0, -36, 10, 80, to=(17, -18, 24))
shot("sit_front", "SitIdle", 0, 0, 5, 200, to=(0, 5, 28))
shot("sit_side", "SitIdle", 0, 90, 5, 200, to=(0, 10, 28))
shot("sit_threequarter", "SitIdle", 0, -35, 8, 200, to=(0, 5, 28))
shot("sit_offer_side", "OfferHold", 0, 90, 5, 200, to=(0, 8, 28))
shot("sit_offer_front", "OfferHold", 0, 0, 5, 200, to=(0, 5, 28))
for i, f in enumerate((0, 24)):
    shot(f"anim_idle_{i+1}", "Idle", f, 50, 8, to=(0, 8, 29), res=(900, 700))
for i, f in enumerate((0, 5, 10, 15)):
    shot(f"anim_walk_{i+1}", "Walk", f, 78, 6, 205, to=(0, 9, 29), res=(900, 700))
for i, f in enumerate((0, 3, 6, 9)):
    shot(f"anim_run_{i+1}", "Run", f, 78, 6, 205, to=(0, 9, 29), res=(900, 700))
for i, f in enumerate((0, 3, 6, 8)):
    shot(f"anim_trot_{i+1}", "Trot", f, 78, 6, 205, to=(0, 9, 29), res=(900, 700))
for i, f in enumerate((11, 17, 24, 36, 43)):
    shot(f"anim_scrape_{i+1}", "Scrape", f, 52, 8, to=(0, 7, 28), res=(900, 700))
for i, f in enumerate((14, 20)):
    shot(f"anim_snort_{i+1}", "Snort", f, 60, 6, to=(0, 7, 29), res=(900, 700))
shot("anim_droop_1", "Droop", 60, 55, 6, to=(0, 7, 27), res=(900, 700))
for i, f in enumerate((16, 25, 60)):
    shot(f"anim_offer_{i+1}", "OfferPaw", f, 50, 8, to=(0, 4, 29), res=(900, 700))

# 動きを確かめる連続画像。coma_動き_番号.png（名前を指定したときだけ描く）
if any(x.startswith("coma") for x in want):
    sc.cycles.samples = 24
    for act, az, n in (("Walk", 78, 10), ("Trot", 78, 11), ("Run", 78, 12), ("Scrape", 52, 16), ("OfferPaw", -35, 12), ("OfferPaw", 60, 12), ("SitIdle", -35, 10), ("OfferHold", -35, 10)):
        end = int(bpy.data.actions[act].frame_range[1])
        for i in range(n):
            f = round(i * end / n) if act != "OfferPaw" else round(i * 50 / (n - 1))
            shot(f"coma_{act}{az if act == 'OfferPaw' else ''}_{i:02d}", act, f, az, 6, 205, to=(0, 5, 28), res=(600, 470))
