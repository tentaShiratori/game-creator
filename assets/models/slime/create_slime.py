"""
敵キャラクターのスライムを Blender で生成する。

使い方:
  blender -b --factory-startup --python-exit-code 1 --python assets/models/slime/create_slime.py

出力 (このスクリプトと同じフォルダ):
  slime.blend / slime.fbx / slime.glb / slime_basecolor.png
  preview/front.png, side.png, three_quarter.png, animations.png

原点は足元、前方向は Blender の -Y (犬モデルと同じ)。
"""

from __future__ import annotations

import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
PREVIEW_DIR = os.path.join(OUT_DIR, "preview")
TEXTURE_PATH = os.path.join(OUT_DIR, "slime_basecolor.png")
ARMATURE = "SlimeArmature"

# 体の断面 (半径, 高さ)。下から上へ。
PROFILE = [
    (0.345, 0.000), (0.392, 0.012), (0.412, 0.040), (0.408, 0.080), (0.390, 0.130),
    (0.370, 0.190), (0.345, 0.250), (0.308, 0.312), (0.255, 0.370), (0.190, 0.418),
    (0.125, 0.455), (0.078, 0.490), (0.049, 0.525), (0.029, 0.558), (0.012, 0.583),
]
HEIGHT = 0.592
SEGMENTS = 48
RINGS = 34

# テクスチャは下 7/8 が体、上 1/8 が部品用の単色。
TEX = 1024
BODY_V = 0.875
SWATCHES = {
    "eye": (0.020, 0.030, 0.075),
    "shine": (1.0, 1.0, 1.0),
    "mouth": (0.105, 0.018, 0.070),
    "tongue": (0.93, 0.33, 0.45),
    "fang": (1.0, 0.98, 0.92),
    "brow": (0.012, 0.130, 0.330),
}


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def profile_at(t: float) -> tuple[float, float]:
    """制御点を Catmull-Rom で補間する。t は 0 (下) から 1 (先端)。"""
    x = min(max(t, 0.0), 1.0) * (len(PROFILE) - 1)
    i = min(int(x), len(PROFILE) - 2)
    f = x - i
    pts = [PROFILE[min(max(i + k, 0), len(PROFILE) - 1)] for k in (-1, 0, 1, 2)]
    return tuple(
        0.5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f
               + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3)
        for p0, p1, p2, p3 in zip(*pts)
    )


def shape(radius: float, z: float, angle: float) -> Vector:
    """angle=0 が正面 (-Y)。裾のたるみと、後ろへ曲がる先端をつける。"""
    skirt = 1.0 - float(smoothstep(0.03, 0.24, z))
    lobes = 0.50 * math.cos(5 * angle + 0.5) + 0.32 * math.cos(3 * angle - 1.1) + 0.18 * math.cos(8 * angle)
    r = radius * (1.0 + 0.055 * skirt * lobes)
    tip = max(0.0, z - 0.42)
    return Vector((r * math.sin(angle), -r * math.cos(angle) + 2.6 * tip * tip, z))


def surface(angle: float, z: float) -> tuple[Vector, Vector]:
    """体の表面の位置と外向き法線。顔の部品を沿わせるのに使う。"""
    lo, hi = 0.15, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if profile_at(mid)[1] < z:
            lo = mid
        else:
            hi = mid

    def point(a, t):
        return shape(*profile_at(t), a)

    p = point(angle, lo)
    du = point(angle + 0.01, lo) - point(angle - 0.01, lo)
    dv = point(angle, lo + 0.005) - point(angle, lo - 0.005)
    return p, du.cross(dv).normalized()


class Builder:
    """1つのメッシュに頂点・面・UV・骨の重みを足していく。"""

    def __init__(self):
        self.verts, self.faces, self.uvs, self.weights = [], [], [], []

    def add(self, verts, faces, uvs, weights):
        base = len(self.verts)
        self.verts += verts
        self.faces += [tuple(base + i for i in f) for f in faces]
        self.uvs += uvs
        self.weights += weights

    def part(self, verts, faces, swatch, bone):
        u = (list(SWATCHES).index(swatch) + 0.5) / len(SWATCHES)
        v = (BODY_V + 1.0) / 2
        self.add(verts, faces, [[(u, v)] * len(f) for f in faces], [{bone: 1.0}] * len(verts))


def add_body(b: Builder) -> None:
    verts, faces, uvs, weights = [], [], [], []
    for ring in range(RINGS):
        radius, z = profile_at(ring / (RINGS - 1))
        for s in range(SEGMENTS):
            verts.append(shape(radius, z, 2 * math.pi * s / SEGMENTS - math.pi))
    body_v = lambda ring: ring / (RINGS - 1) * BODY_V * 0.985 + 0.004
    for ring in range(RINGS - 1):
        for s in range(SEGMENTS):
            n = (s + 1) % SEGMENTS
            faces.append((ring * SEGMENTS + s, ring * SEGMENTS + n, (ring + 1) * SEGMENTS + n, (ring + 1) * SEGMENTS + s))
            u0, u1 = s / SEGMENTS, (s + 1) / SEGMENTS
            uvs.append([(u0, body_v(ring)), (u1, body_v(ring)), (u1, body_v(ring + 1)), (u0, body_v(ring + 1))])
    bottom, top = len(verts), len(verts) + 1
    verts += [Vector((0, 0, 0)), shape(0.0, HEIGHT, 0.0)]
    last = (RINGS - 1) * SEGMENTS
    for s in range(SEGMENTS):
        n = (s + 1) % SEGMENTS
        u = (s + 0.5) / SEGMENTS
        faces.append((bottom, n, s))
        uvs.append([(u, 0.002)] * 3)
        faces.append((last + s, last + n, top))
        uvs.append([(u, body_v(RINGS - 1))] * 3)
    for v in verts:
        crown = float(smoothstep(0.20, 0.42, v.z))
        tip = float(smoothstep(0.43, 0.54, v.z))
        w = {"Body": 1 - crown, "Crown": crown * (1 - tip), "Tip": crown * tip}
        weights.append({k: x for k, x in w.items() if x > 0.001})
    b.add(verts, faces, uvs, weights)


def add_pebble(b, angle, z, size, swatch, bone, roll=0.0, shift=(0.0, 0.0), lift=0.0, seg=20, rings=10):
    """表面に貼りつく楕円。size は (幅, 高さ, 厚み) の半径。"""
    p, n = surface(angle, z)
    right = Vector((0, 0, 1)).cross(n).normalized()
    up = n.cross(right)
    basis = Matrix((right, up, n)).transposed()
    spin = Matrix.Rotation(roll, 3, "Z")
    center = p + right * shift[0] + up * shift[1] + n * lift
    verts, faces = [], []
    for i in range(1, rings):
        lat = math.pi * i / rings - math.pi / 2
        for s in range(seg):
            a = 2 * math.pi * s / seg
            q = Vector((math.cos(lat) * math.cos(a) * size[0], math.cos(lat) * math.sin(a) * size[1], math.sin(lat) * size[2]))
            verts.append(center + basis @ (spin @ q))
    for i in range(rings - 2):
        for s in range(seg):
            n2 = (s + 1) % seg
            faces.append((i * seg + s, i * seg + n2, (i + 1) * seg + n2, (i + 1) * seg + s))
    lo, hi = len(verts), len(verts) + 1
    verts += [center + basis @ Vector((0, 0, -size[2])), center + basis @ Vector((0, 0, size[2]))]
    for s in range(seg):
        n2 = (s + 1) % seg
        faces.append((lo, n2, s))
        faces.append(((rings - 2) * seg + s, (rings - 2) * seg + n2, hi))
    b.part(verts, faces, swatch, bone)


def add_patch(b, outline, swatch, bone, lift):
    """(左右の角度, 高さ) の上下の縁から、表面に沿った面を張る。"""
    verts, faces = [], []
    rows = 6
    for angle, low, high in outline:
        for k in range(rows + 1):
            f = k / rows
            p, n = surface(angle, low + (high - low) * f)
            verts.append(p + n * (lift * math.sin(math.pi * (0.12 + 0.76 * f))))
    for i in range(len(outline) - 1):
        for k in range(rows):
            a = i * (rows + 1) + k
            faces.append((a, a + rows + 1, a + rows + 2, a + 1))
    b.part(verts, faces, swatch, bone)


def add_face(b: Builder) -> None:
    for side, name in ((1, "L"), (-1, "R")):
        eye = f"Eye.{name}"
        angle = 0.36 * side
        add_pebble(b, angle, 0.262, (0.043, 0.060, 0.016), "eye", eye, roll=0.16 * side)
        add_pebble(b, angle, 0.262, (0.015, 0.018, 0.006), "shine", eye, shift=(0.012, 0.024), lift=0.0145, seg=12, rings=6)
        add_pebble(b, angle, 0.262, (0.007, 0.008, 0.004), "shine", eye, shift=(-0.014, -0.022), lift=0.0135, seg=10, rings=6)
        # 内側が下がった眉で、かわいいが戦う気のある顔にする。
        add_pebble(b, angle * 0.98, 0.338, (0.046, 0.0125, 0.013), "brow", "Body", roll=0.40 * side, lift=0.002, seg=16, rings=8)

    # 開いた口。上の縁はほぼ平らで両端が上がる。
    mouth, tongue = [], []
    steps = 20
    for i in range(steps + 1):
        x = 2 * i / steps - 1
        lip = 0.183 + 0.012 * x * x
        depth = 0.060 * math.sqrt(max(0.0, 1 - x ** 4)) + 0.0012
        mouth.append((x * 0.215, lip - depth, lip))
        if abs(x) <= 0.62:
            y = x / 0.62
            tongue.append((x * 0.215, lip - depth + 0.004, lip - depth + 0.005 + 0.023 * math.sqrt(max(0.0, 1 - y * y))))
    add_patch(b, mouth, "mouth", "Mouth", 0.0065)
    add_patch(b, tongue, "tongue", "Mouth", 0.0100)
    # 牙は片側だけ。
    p, n = surface(0.105, 0.183)
    right = Vector((0, 0, 1)).cross(n).normalized()
    up = n.cross(right)
    rim = [p + right * 0.0145 * c + up * 0.002 + n * (0.004 + 0.008 * s) for c, s in ((-1, 0), (0, 1), (1, 0))]
    b.part(rim + [p - up * 0.029 + n * 0.007], [(0, 3, 1), (1, 3, 2), (0, 1, 2)], "fang", "Mouth")


def make_texture() -> bpy.types.Image:
    """青いゼリー。縁を明るく、内側に泡を描いて透け感を出す。"""
    v, u = np.mgrid[0:TEX, 0:TEX] / TEX
    h = np.clip(v / BODY_V, 0, 1)
    # sRGB の見た目の色。
    stops = [(0.00, (0.36, 0.86, 0.97)), (0.14, (0.17, 0.66, 0.94)), (0.42, (0.10, 0.52, 0.90)),
             (0.72, (0.22, 0.70, 0.96)), (1.00, (0.66, 0.96, 1.00))]
    img = np.stack([np.interp(h, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], axis=-1)
    rng = np.random.default_rng(7)
    # 顔 (u=0.5 付近) を避けて泡を散らす。
    placed = 0
    while placed < 42:
        cu, ch, r = rng.random(), rng.uniform(0.18, 0.72), rng.uniform(0.007, 0.024)
        if abs(cu - 0.5) < 0.125 and 0.28 < ch < 0.70:
            continue
        du = (np.abs(u - cu + 0.5) % 1.0) - 0.5
        d = np.hypot(du * 1.55, (h - ch)) / r
        rim = np.exp(-((d - 0.86) / 0.13) ** 2) * 0.42
        fill = (1 - smoothstep(0.7, 1.0, d)) * 0.13
        spot = np.exp(-(((du * 1.55 + r * 0.34) ** 2 + (h - ch - r * 0.36) ** 2) / (r * 0.20) ** 2)) * 0.75
        amount = np.clip(rim + fill + spot, 0, 1)[..., None]
        img = img * (1 - amount) + np.array((0.80, 0.98, 1.0)) * amount
        placed += 1
    # 部品用の単色 (リニア値を sRGB にする)。
    top = v >= BODY_V
    index = np.minimum((u * len(SWATCHES)).astype(int), len(SWATCHES) - 1)
    colors = np.array(list(SWATCHES.values())) ** (1 / 2.2)
    img[top] = colors[index[top]]
    image = bpy.data.images.new("slime_basecolor", TEX, TEX, alpha=False)
    image.pixels.foreach_set(np.dstack([img, np.ones((TEX, TEX))]).astype(np.float32).ravel())
    image.filepath_raw = TEXTURE_PATH
    image.file_format = "PNG"
    image.save()
    return image


def make_material(image) -> bpy.types.Material:
    mat = bpy.data.materials.new("Slime")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.16
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = image
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_armature():
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = bpy.context.active_object
    arm.name = arm.data.name = ARMATURE
    bones = arm.data.edit_bones
    root = bones[0]
    root.name = "Root"
    root.head, root.tail = (0, 0, 0), (0, 0, 0.08)

    def bone(name, at, length, parent):
        eb = bones.new(name)
        eb.head = at
        eb.tail = Vector(at) + Vector((0, 0, length))
        eb.parent = parent
        return eb

    # どの骨も真上向き。ローカル軸は X=左右、Y=上、Z=前になる。
    body = bone("Body", (0, 0, 0), 0.22, root)
    crown = bone("Crown", (0, 0, 0.26), 0.16, body)
    bone("Tip", shape(0, 0.45, 0), 0.10, crown)
    for side, name in ((1, "L"), (-1, "R")):
        bone(f"Eye.{name}", surface(0.36 * side, 0.262)[0], 0.06, body)
    bone("Mouth", surface(0, 0.183)[0], 0.05, body)
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def make_mesh(arm, material):
    b = Builder()
    add_body(b)
    add_face(b)
    mesh = bpy.data.meshes.new("Slime")
    mesh.from_pydata(b.verts, [], b.faces)
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", [c for face in b.uvs for uv in face for c in uv])
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.materials.append(material)
    mesh.validate()
    obj = bpy.data.objects.new("Slime", mesh)
    bpy.context.collection.objects.link(obj)
    groups = {bone.name: obj.vertex_groups.new(name=bone.name) for bone in arm.data.bones}
    for i, w in enumerate(b.weights):
        for name, value in w.items():
            groups[name].add([i], value, "REPLACE")
    obj.parent = arm
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    return obj


# アニメーション。キーは (フレーム, 縦の伸び, 上下移動, 前移動, 体の前傾, 先端の前傾, 目の開き, 口の開き)。
# 横幅は体積が保たれるように縦の伸びから決める。
CLIPS = {
    "Idle": [
        (1, 1.00, 0, 0, 0, 0.00, 1, 1), (13, 0.94, 0, 0, 0, 0.07, 1, 1), (25, 1.03, 0, 0, 0, -0.05, 1, 1),
        (31, 1.01, 0, 0, 0, -0.02, 1, 1), (33, 1.00, 0, 0, 0, 0.0, 0.08, 1), (35, 0.99, 0, 0, 0, 0.02, 1, 1),
        (43, 0.95, 0, 0, 0, 0.06, 1, 1), (49, 1.00, 0, 0, 0, 0.00, 1, 1),
    ],
    "Walk": [
        (1, 0.80, 0, 0, 0.00, 0.10, 1, 1), (5, 1.16, 0.03, 0, 0.12, -0.28, 1, 1), (10, 1.06, 0.15, 0, 0.05, -0.16, 1, 1.1),
        (14, 1.10, 0.07, 0, -0.03, 0.16, 1, 1), (17, 0.74, 0, 0, 0.00, 0.34, 0.8, 0.8), (21, 1.05, 0, 0, 0, -0.10, 1, 1),
        (25, 0.80, 0, 0, 0.00, 0.10, 1, 1),
    ],
    "Attack": [
        (1, 1.00, 0, 0, 0, 0, 1, 1), (6, 0.68, 0, -0.07, -0.16, -0.25, 0.8, 0.7), (10, 1.26, 0.10, 0.10, 0.34, -0.45, 1, 1.5),
        (13, 0.82, 0.03, 0.17, 0.26, 0.55, 0.7, 1.4), (17, 1.12, 0, 0.05, 0.05, -0.20, 1, 1), (21, 0.93, 0, 0, 0, 0.12, 1, 1),
        (25, 1.00, 0, 0, 0, 0, 1, 1),
    ],
    "Spit": [
        (1, 1.00, 0, 0, 0, 0, 1, 1), (9, 1.18, 0, -0.04, -0.22, -0.30, 0.45, 0.35), (12, 1.20, 0, -0.05, -0.25, -0.34, 0.4, 0.3),
        (15, 0.78, 0, 0.06, 0.26, 0.55, 1.05, 1.9), (18, 0.86, 0, 0.04, 0.18, 0.30, 1, 1.7), (22, 1.07, 0, 0, -0.03, -0.14, 1, 1),
        (27, 1.00, 0, 0, 0, 0, 1, 1),
    ],
    "Hit": [
        (1, 1.00, 0, 0, 0, 0, 1, 1), (3, 0.70, 0, -0.09, -0.30, 0.50, 0.15, 1.5), (7, 1.20, 0.02, -0.06, -0.12, -0.40, 0.15, 1.3),
        (11, 0.86, 0, -0.02, 0.06, 0.25, 0.5, 1), (15, 1.06, 0, 0, 0, -0.10, 1, 1), (19, 1.00, 0, 0, 0, 0, 1, 1),
    ],
    "Faint": [
        (1, 1.00, 0, 0, 0, 0, 1, 1), (5, 1.22, 0.02, -0.03, -0.12, -0.30, 0.3, 1.5), (12, 0.60, 0, 0, 0.05, 0.45, 0.12, 1.1),
        (16, 0.70, 0, 0, 0, 0.25, 0.10, 0.9), (26, 0.27, 0, 0, 0, 0.70, 0.07, 0.6), (30, 0.30, 0, 0, 0, 0.62, 0.07, 0.6),
        (36, 0.24, 0, 0, 0, 0.75, 0.07, 0.6),
    ],
}


def make_actions(arm) -> None:
    arm.animation_data_create()
    pose = arm.pose.bones
    for pb in pose:
        pb.rotation_mode = "XYZ"
    for name, keys in CLIPS.items():
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        arm.animation_data.action = action
        for frame, tall, lift, ahead, lean, tip, eye, mouth in keys:
            wide = tall ** -0.5 if tall > 0.5 else tall ** -0.36
            pose["Root"].location = (0, 0, 0)
            pose["Body"].location = (0, lift, ahead)
            pose["Body"].rotation_euler = (lean, 0, 0)
            pose["Body"].scale = (wide, tall, wide)
            pose["Crown"].location = pose["Tip"].location = (0, 0, 0)
            pose["Crown"].rotation_euler = (tip * 0.45, 0, 0)
            pose["Tip"].rotation_euler = (tip * 1.3, 0, 0)
            for side in ("L", "R"):
                pose[f"Eye.{side}"].scale = (1, eye, 1)
            pose["Mouth"].scale = (1 + (mouth - 1) * 0.15, mouth, 1)
            for pb in pose:
                for path in ("location", "rotation_euler", "scale"):
                    pb.keyframe_insert(path, frame=frame)
    arm.animation_data.action = bpy.data.actions["Idle"]
    bpy.context.scene.frame_set(1)


def export(arm, obj) -> None:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "slime.blend"), relative_remap=True)
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(
        filepath=os.path.join(OUT_DIR, "slime.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"},
        add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
        bake_anim_simplify_factor=0.0, axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
        mesh_smooth_type="FACE", path_mode="STRIP",
    )
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(OUT_DIR, "slime.glb"), export_format="GLB", use_selection=True,
        export_animations=True, export_animation_mode="ACTIONS", export_yup=True,
    )


def look_at(obj, target) -> None:
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def render_previews(arm) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Preview")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs[0].default_value = (0.62, 0.78, 0.92, 1)
    sky.inputs[1].default_value = 0.6
    for kind, at, energy, size in (("SUN", (2, -3, 5), 2.2, 0), ("AREA", (-1.6, -1.6, 1.8), 30, 1.2), ("AREA", (1.5, 2, 1.4), 25, 1.0)):
        light = bpy.data.objects.new(kind, bpy.data.lights.new(kind, kind))
        scene.collection.objects.link(light)
        light.location = at
        light.data.energy = energy
        if size:
            light.data.size = size
        look_at(light, (0, 0, 0.2))
    bpy.ops.mesh.primitive_plane_add(size=12)
    ground = bpy.data.materials.new("Ground")
    ground.use_nodes = True
    ground.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.24, 0.42, 0.16, 1)
    ground.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    bpy.context.active_object.data.materials.append(ground)
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.lens = 60

    def shoot(path, at, size):
        cam.location = at
        look_at(cam, (0, 0, 0.27))
        scene.render.resolution_x, scene.render.resolution_y = size
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)

    for name, at in (("front", (0, -2.3, 0.55)), ("side", (2.3, 0, 0.55)), ("three_quarter", (1.45, -1.75, 0.85))):
        shoot(os.path.join(PREVIEW_DIR, name + ".png"), at, (960, 720))

    # 1行に1アニメーション、左から時間順の一覧。
    cell = (300, 240)
    columns = 7
    sheet = np.ones((cell[1] * len(CLIPS), cell[0] * columns, 4), np.float32)
    temp = os.path.join(bpy.app.tempdir, "cell.png")
    for row, (name, keys) in enumerate(CLIPS.items()):
        arm.animation_data.action = bpy.data.actions[name]
        for col in range(columns):
            scene.frame_set(round(1 + (keys[-1][0] - 1) * col / (columns - 1)))
            shoot(temp, (1.75, -2.1, 0.75), cell)
            image = bpy.data.images.load(temp)
            pixels = np.empty(cell[0] * cell[1] * 4, np.float32)
            image.pixels.foreach_get(pixels)
            bpy.data.images.remove(image)
            y = (len(CLIPS) - 1 - row) * cell[1]
            sheet[y:y + cell[1], col * cell[0]:(col + 1) * cell[0]] = pixels.reshape(cell[1], cell[0], 4)
    out = bpy.data.images.new("animations", sheet.shape[1], sheet.shape[0])
    out.pixels.foreach_set(sheet.ravel())
    out.filepath_raw = os.path.join(PREVIEW_DIR, "animations.png")
    out.file_format = "PNG"
    out.save()


def main() -> None:
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 24
    arm = make_armature()
    obj = make_mesh(arm, make_material(make_texture()))
    make_actions(arm)
    export(arm, obj)
    render_previews(arm)
    obj.data.calc_loop_triangles()
    print(f"TRIANGLES={len(obj.data.loop_triangles)}")


main()
