"""人狼・サイボーグ人狼・機械の槍のゲーム用モデルを Blender で生成する。

使い方 (リポジトリのルートから):
  blender -b --factory-startup --python-exit-code 1 --python assets/models/werewolf-claude/create_werewolf.py
  （-- のあとに werewolf / cyborg で片方だけ、--no-render でプレビューを省略）

形と配色の元は ../werewolf-design/create_design.py (設定画の立体ラフ)、頭は ../wolf-claude の狼。
細かい毛はラフから低ポリの体へテクスチャとして焼き込み、輪郭に出る毛房だけを立体で残す。
座標: メートル、Z が上、前は -Y、キャラクターの左が +X、原点は足元の中央。
"""
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.kdtree import KDTree

T0 = time.time()
OUT = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.dirname(OUT)
PREVIEW = os.path.join(OUT, "preview")
for d in ("werewolf-design", "wolf-claude"):
    sys.path.insert(0, os.path.join(MODELS, d))
sys.dont_write_bytecode = True
import create_design as D  # noqa: E402
import create_wolf as W  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FPS, SIZE, K = 30, 2048, W.K
HM = D.HEAD_MOVE
D.POSED, D.DRAFT = False, False
FULL = {k: getattr(D, k) for k in ("tube_mesh", "ellipsoid", "plate", "rod")}

# ---------------------------------------------------------------- テクスチャ配置
# 狼のテクスチャの頭・耳・目・鼻・毛の色見本は同じ位置のまま使い、空いた右上に体、右中段に装甲の色見本を置く
BODY = (0.560, 0.565, 0.990, 0.995)
ARMOR = {k: (0.625 + i*.046, 0.14, 0.625 + i*.046 + .036, 0.25) for i, k in enumerate(("ivory", "steel", "gun", "joint", "claw", "blade", "glow"))}
# 色, 粗さ, 金属, 発光
SURF = {"ivory": (D.PAL["C"], .42, .05, 0), "steel": ((124, 127, 133), .40, .45, 0), "gun": ((62, 66, 74), .40, .5, 0), "joint": ((30, 32, 37), .5, .4, 0),
        "claw": ((40, 40, 45), .45, .1, 0), "blade": ((186, 194, 204), .28, .75, 0), "glow": ((60, 215, 255), .4, 0, 1)}

# ---------------------------------------------------------------- 骨
wp = lambda x, p, y: tuple(W.world((x, p, y)) + HM)
FINGERS = {}
for _k, (_n, _dy) in enumerate(zip(("Index", "Middle", "Ring", "Pinky"), (-.042, -.014, .014, .040))):
    _l = (.90, 1.05, 1.0, .82)[_k]
    FINGERS[_n] = [(.521, -.055+_dy, .805), (.538, -.061+_dy, .775-.035*_l), (.532, -.069+_dy, .775-.078*_l), (.514, -.075+_dy, .775-.105*_l)]
FINGERS["Thumb"] = [(.496, -.085, .815), (.486, -.117, .785), (.474, -.131, .748)]
GRIP = (.480, -.055, .752)                     # 下ろした手の中で槍の柄が通る点
_tail = [tuple(q) for q in D.catmull(D.TAIL.rows, np.linspace(0, 1, 6))[:, :3]]
BONES = [("Root", None, (0, 0, 0), (0, 0, .12)),
         ("Hips", "Root", (0, .03, .95), (0, .01, 1.07)), ("Spine1", "Hips", (0, .01, 1.07), (0, .01, 1.20)),
         ("Spine2", "Spine1", (0, .01, 1.20), (0, .02, 1.32)), ("Chest", "Spine2", (0, .02, 1.32), wp(0, 575, 285)),
         ("Neck1", "Chest", wp(0, 575, 285), wp(0, 535, 235)), ("Neck2", "Neck1", wp(0, 535, 235), wp(0, 492, 185)),
         ("Head", "Neck2", wp(0, 492, 185), wp(0, 385, 212)), ("Ear.L", "Head", wp(46, 495, 138), wp(61, 479, 74))]
BONES += [(f"Tail{i+1}", f"Tail{i}" if i else "Hips", _tail[i], _tail[i+1]) for i in range(5)]
BONES += [("Shoulder.L", "Chest", (.06, .07, 1.46), (.285, .048, 1.42)), ("UpperArm.L", "Shoulder.L", (.285, .048, 1.42), (.436, .065, 1.14)),
          ("Forearm.L", "UpperArm.L", (.436, .065, 1.14), (.509, -.036, .845)), ("Hand.L", "Forearm.L", (.509, -.036, .845), (.521, -.055, .77))]
for _n, _q in FINGERS.items():
    BONES += [(f"{_n}{i+1}.L", f"{_n}{i}.L" if i else "Hand.L", _q[i], _q[i+1]) for i in range(len(_q) - 1)]
BONES += [("Thigh.L", "Hips", (.115, .01, .92), (.166, -.095, .55)), ("Shin.L", "Thigh.L", (.166, -.095, .55), (.174, .085, .29)),
          ("Foot.L", "Shin.L", (.174, .085, .29), (.180, .012, .045)), ("Toe.L", "Foot.L", (.180, .012, .045), (.181, -.11, .03))]
NO_HEAT = ("Root", "Head", "Neck2", "Ear", "Toe", "Weapon", *FINGERS)


def make_armature(name, cyborg):
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(arm)
    activate(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    for sx, tag in ((1, ".L"), (-1, ".R")):
        for n, parent, a, b in BONES:
            if tag == ".R" and not n.endswith(".L"):
                continue
            e = data.edit_bones.new(n.replace(".L", tag))
            e.head, e.tail = Vector(a) * 1, Vector(b) * 1
            e.head.x, e.tail.x = a[0]*sx, b[0]*sx
            e.align_roll(Vector((1, 0, 0)))
            if parent:
                e.parent = data.edit_bones[parent.replace(".L", tag)]
            e.use_deform = n != "Root"
    if cyborg:                                # 槍を付ける骨。骨の Z 軸が穂先の向き
        e = data.edit_bones.new("Weapon.R")
        e.head, e.tail = (-GRIP[0], GRIP[1], GRIP[2]), (-GRIP[0], GRIP[1], GRIP[2] - .08)
        e.align_roll(Vector((0, -1, 0)))
        e.parent = data.edit_bones["Hand.R"]
        e.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm


# ---------------------------------------------------------------- 道具
def activate(o, *more):
    bpy.ops.object.select_all(action="DESELECT")
    for q in (o, *more):
        q.select_set(True)
    bpy.context.view_layer.objects.active = o


def coords(me):
    a = np.zeros(len(me.vertices)*3)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def set_uv(o, uv):
    """uv: ループごとの (n,2)"""
    lay = o.data.uv_layers.get("UVMap") or o.data.uv_layers.new(name="UVMap")
    lay.data.foreach_set("uv", np.asarray(uv, np.float32).ravel())


def loops(me):
    a = np.zeros(len(me.loops), int)
    me.loops.foreach_get("vertex_index", a)
    return a


def set_weights(o, ws):
    """ws: 頂点ごとの {骨: 重み}。1 つの dict なら全頂点へ"""
    o.vertex_groups.clear()
    if isinstance(ws, dict):
        ws = [ws]*len(o.data.vertices)
    for n in sorted({k for d in ws for k in d}):
        o.vertex_groups.new(name=n)
    for i, d in enumerate(ws):
        for k, q in W.norm_w(d).items():
            o.vertex_groups[k].add([i], q, "REPLACE")


def get_weights(o):
    names = {g.index: g.name for g in o.vertex_groups}
    return [{names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in o.data.vertices]


def swatch(o, mat):
    r = ARMOR[mat] if mat in ARMOR else W.SW[2, 1]
    co = coords(o.data)[loops(o.data)]
    lo, sp = co.min(0), np.maximum(np.ptp(co, axis=0), 1e-6)
    q = (co - lo)/sp
    a, b = .3 + .4*q[:, 0], .55 + .3*(.5*q[:, 1] + .5*q[:, 2])
    set_uv(o, np.stack([r[0] + (r[2]-r[0])*a, r[1] + (r[3]-r[1])*b], -1))


# ---------------------------------------------------------------- 低ポリ部品 (設定画の部品関数を差し替える)
def tube_mesh(t, n=40, m=28, *a, **k):
    big = t is D.TAIL
    return FULL["tube_mesh"](t, min(n, 12 if big else 6), min(m, 12 if big else 8), *a, **k)


def ellipsoid(c, r, seg=20, rings=12):
    return FULL["ellipsoid"](c, r, min(seg, 12), min(rings, 7))


def rod(p, q, r, mat, sides=(1, -1), m=20):
    before = set(bpy.data.objects)
    FULL["rod"](p, q, r, mat, sides, 16 if r > .025 else 8)
    return [o for o in bpy.data.objects if o not in before]


CHAIN = {"torso": [("Chest", .0), ("Chest", .44), ("Spine2", .56), ("Spine1", .70), ("Hips", .84), ("Hips", 1.1)],
         "tail": [(f"Tail{i+1}", .1 + .2*i) for i in range(5)]}


def plate_bones(t, u0, u1, a0, a1, flare, off):
    """装甲 1 枚の重み。板はゆがまないよう全体で同じ重みにする"""
    u = (u0 + u1)/2
    if t.name in CHAIN:
        n, c = zip(*CHAIN[t.name])
        i = int(np.clip(np.searchsorted(c, u) - 1, 0, len(c) - 2))
        f = float(np.clip((u - c[i])/(c[i+1] - c[i]), 0, 1))
        w = {n[i]: 1 - f}
        w[n[i+1]] = w.get(n[i+1], 0) + f
        if t.name == "torso" and u0 > .8:
            w = {"Hips": 1.}
        return w
    if t.name == "arm":
        if u0 >= .5:
            return {"Forearm.L": 1.}
        top = {.04: .55, .10: .55, .17: .35, .28: .12}[round(u0, 2)]
        return {"Shoulder.L": top, "UpperArm.L": 1 - top}
    if u0 < .06:
        return {"Hips": .45, "Thigh.L": .55}
    if u0 < .4:
        return {"Thigh.L": .5, "Shin.L": .5}
    return {"Shin.L": 1.} if u0 < .77 else {"Foot.L": 1.}


def plate(t, u0, u1, a0, a1, mat, off=.012, th=.012, tip=0., notch=0., taper=0., sides=(1, -1), n=14, flare=0.):
    """設定画の plate と同じ形を、面取り 1 段つきの粗い格子で作る"""
    u1 = min(u1, .985 + min(tip, 0))          # 管の端を越えると面が折れる
    r, *_ = t.frame([(u0 + u1)/2])
    L = np.linalg.norm(t.at(u1, a0) - t.at(u0, a0)) + 1e-6
    A = math.radians(abs(a1 - a0))*r[0, 3:].mean()
    thin = th < .005
    nu = 2 if thin else int(np.clip(round(L/.055), 2, 5))
    nv = 2 if thin else 2*int(np.clip(max(round(A/.10), math.ceil(abs(a1 - a0)/46)), 1, 9))
    grid = lambda k, w: np.concatenate([[0], np.linspace(w, 1 - w, k + 1), [1]])
    s, v = np.meshgrid(grid(nu, min(.0045/L, .15)), grid(nv, min(.0045/A, .15)), indexing="ij")
    c = np.abs(2*v - 1)
    U = (u0 + notch*c) + s*((u1 - tip*c) - (u0 + notch*c))
    G = (a0 + a1)/2 + (a1 - a0)*(v - .5)*(1 - taper*s)
    P = t.at(U, G, 0)
    r, _, a, b = t.frame(U.ravel())
    q = np.radians(G.ravel())[:, None]
    N = D.unit(a*np.cos(q)/r[:, 3:4] + b*np.sin(q)/r[:, 4:5]).reshape(P.shape)
    lift = (off + flare*s**2)[..., None]
    m, w = s.shape
    edge = np.zeros((m, w), bool)
    edge[[0, -1]] = edge[:, [0, -1]] = True
    top = P + N*(lift + np.where(edge, th*.55, th)[..., None])
    V, k = list(top.reshape(-1, 3)), m*w
    F = [(i*w+j, (i+1)*w+j, (i+1)*w+j+1, i*w+j+1) for i in range(m-1) for j in range(w-1)]
    rim = [j for j in range(w)] + [i*w+w-1 for i in range(1, m)] + [(m-1)*w+j for j in range(w-2, -1, -1)] + [i*w for i in range(m-2, 0, -1)]
    low = (P + N*lift).reshape(-1, 3)
    if not thin:                              # 裏面。発光線のような薄い板には付けない
        V += list(low)
        F += [tuple(z + k for z in f[::-1]) for f in F]
        F += [(x, y, y+k, x+k) for x, y in zip(rim, rim[1:] + rim[:1])]
    else:
        V += list(low[rim])
        z = len(rim)
        F += [(rim[i], rim[(i+1) % z], k + (i+1) % z, k + i) for i in range(z)]
    # 表が外を向くようにそろえる
    x = np.array(V)
    f0 = F[(m//2)*(w-1) + w//2]
    if np.dot(np.cross(x[f0[1]] - x[f0[0]], x[f0[2]] - x[f0[0]]), N[m//2, w//2]) < 0:
        F = [f[::-1] for f in F]
    wt = plate_bones(t, u0, u1, a0, a1, flare, off)
    objs = []
    for sd in sides:
        o = D.add_obj("Plate", *((V, F) if sd > 0 else D.mirror((V, F))), mat, fix=False)
        o.data.set_sharp_from_angle(angle=math.radians(35))
        set_weights(o, {(k if sd > 0 else k.replace(".L", ".R")): q for k, q in wt.items()})
        o["done"] = 1
        objs.append(o)
    return objs


def part_bone(name, c):
    """板以外の部品がどの骨に付くか。c は部品の中心"""
    x, y, z = abs(c[0]), c[1], c[2]
    tag = ".L" if c[0] > 0 else ".R"
    if name in ("BrowPlate", "CheekPlate", "CyberEye", "Pupil", "BrowSensor"):
        return "Head"
    if name == "EarGuard":
        return "Ear" + tag
    if name in ("Fin",):
        return "Forearm" + tag
    if name == "HandPlate":
        return "Hand" + tag
    if name in ("FootShell", "ToeCap"):
        return "Toe" + tag
    if name == "Knuckle":
        return min(("Index", "Middle", "Ring", "Pinky"), key=lambda n: abs(FINGERS[n][1][1] - y)) + "1" + tag
    if name == "Rod":
        if x < .1:
            return "Hips" if z < 1.04 else "Spine1" if z < 1.16 else "Spine2" if z < 1.28 else "Chest"
        return "Forearm" + tag if z > 1 else "Foot" + tag if z < .3 else "Shin" + tag
    raise KeyError(name)


def split_digits(o):
    """手足の指・爪: 島ごとに骨を決め、指は関節で滑らかにつなぐ"""
    co = coords(o.data)
    isl = D.islands(o.data)
    ws = [None]*len(co)
    for k in np.unique(isl):
        idx = np.flatnonzero(isl == k)
        c = co[idx].mean(0)
        tag = ".L" if c[0] > 0 else ".R"
        q = co[idx]*[1 if c[0] > 0 else -1, 1, 1]
        if c[2] < .2:
            w = [{"Toe" + tag: 1.}]*len(idx)
        elif len(idx) > 60:                                  # 手のひら
            w = [{"Hand" + tag: 1.}]*len(idx)
        else:
            m = q.mean(0)
            seg = {n: min(W.seg_dist(m, np.array(p[i]), np.array(p[i+1])) for i in range(len(p)-1)) for n, p in FINGERS.items()}
            n = min(seg, key=seg.get)
            p = np.array(FINGERS[n])
            if np.ptp(q[:, 2]) < .058 and m[2] < p[-1][2] + .004:         # 爪は末節に固定
                w = [{f"{n}{len(p)-1}{tag}": 1.}]*len(idx)
            else:
                w = []
                for v in q:
                    d = np.array([W.seg_dist(v, p[i], p[i+1]) for i in range(len(p)-1)])
                    g = np.exp(-((d - d.min())/.006))
                    w.append({f"{n}{i+1}{tag}": float(x) for i, x in enumerate(g/g.sum())})
        for i, x in zip(idx, w):
            ws[i] = x
    set_weights(o, ws)
    o["done"] = 1


# ---------------------------------------------------------------- 体
def material(name, images):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value, b.inputs["Specular IOR Level"].default_value = .9, .08
    m.use_backface_culling = True

    def tex(img):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        return n
    base = tex(images["basecolor"])
    nt.links.new(base.outputs["Color"], b.inputs["Base Color"])
    if "orm" in images:
        b.inputs["Specular IOR Level"].default_value = .3
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex(images["orm"]).outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], b.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], b.inputs["Metallic"])
        nt.links.new(tex(images["emissive"]).outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 2.
    nt.nodes.active = base
    return m


def new_image(name, arr, srgb=True):
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
    img.pixels.foreach_set(np.concatenate([arr, np.ones((h, w, 1))], -1).astype(np.float32).ravel())
    img.update()
    return img


def save_image(img):
    img.filepath_raw = os.path.join(OUT, img.name + ".png")
    img.file_format = "PNG"
    img.save()
    img.pack()


def fill(arr, rect, col, pad=.004):
    h, w = arr.shape[:2]
    x0, y0, x1, y1 = rect
    arr[int((y0-pad)*h):int((y1+pad)*h), int((x0-pad)*w):int((x1+pad)*w)] = col


def make_images(stem, cyborg):
    src = bpy.data.images.load(os.path.join(MODELS, "wolf-claude", "wolf_basecolor.png"))
    a = np.zeros(SIZE*SIZE*4, np.float32)
    src.pixels.foreach_get(a)
    a = a.reshape(SIZE, SIZE, 4)[..., :3].copy()
    fill(a, BODY, W.PAL["G"])
    fill(a, (.62, .135, .99, .255), W.PAL["N"])
    for k, r in ARMOR.items():
        fill(a, r, np.array(SURF[k][0])/255)
    images = {"basecolor": new_image(stem + "_basecolor", a)}
    if cyborg:
        orm = np.tile(np.array([1, .9, 0.]), (512, 512, 1))
        em = np.zeros((512, 512, 3))
        for k, r in ARMOR.items():
            fill(orm, r, (1, SURF[k][1], SURF[k][2]))
            fill(em, r, np.array(SURF[k][0])/255*SURF[k][3])
        images["orm"], images["emissive"] = new_image(stem + "_orm", orm, False), new_image(stem + "_emissive", em)
    return images


def build_low_body(mat, cyborg):
    """設定画の体 (細かい毛つき) を高精細側として作り、半身の低ポリへ色を焼いて左右に反転する"""
    D.rng = np.random.default_rng(11)
    D.build_body(cyborg)
    high = [bpy.data.objects["Body"], bpy.data.objects["Tufts"]]
    low = bpy.data.objects.new("LowBody", high[0].data.copy())
    bpy.context.scene.collection.objects.link(low)
    low.data.materials.clear()
    low.data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(low.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(-1, 0, 0), clear_outer=True, dist=1e-5)
    bm.to_mesh(low.data)
    bm.free()
    n = len(low.data.polygons)*2
    D.modifier(low, "DECIMATE", ratio=(2300 if cyborg else 2900)/n)
    D.apply(low)
    bm = bmesh.new()
    bm.from_mesh(low.data)
    for v in bm.verts:
        if v.is_boundary:
            v.co.x = 0
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-4)
    for a in list(bm.verts.layers.float_color):
        bm.verts.layers.float_color.remove(a)
    bm.to_mesh(low.data)
    bm.free()
    activate(low)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.006, area_weight=.3)
    bpy.ops.object.mode_set(mode="OBJECT")
    lay = low.data.uv_layers[0]
    lay.name = "UVMap"
    uv = np.zeros(len(low.data.loops)*2, np.float32)
    lay.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    uv = (uv - uv.min(0))/(uv.max(0) - uv.min(0)).max()
    lay.data.foreach_set("uv", (uv*[BODY[2]-BODY[0], BODY[3]-BODY[1]] + BODY[:2]).astype(np.float32).ravel())
    low.data.shade_smooth()
    # 焼き込み
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device, sc.cycles.samples = "CPU", 8
    activate(low, *high)
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True, cage_extrusion=.05, max_ray_distance=.12, margin=6, use_clear=False)
    # 左右に反転
    m = D.modifier(low, "MIRROR", merge_threshold=1e-4)
    m.use_axis[0] = True
    D.apply(low)
    if cyborg:                                # 装甲の下の体は、動いたときに突き抜けないよう少しやせさせる
        co = coords(low.data)
        nv = np.zeros(len(co)*3)
        low.data.vertex_normals.foreach_get("vector", nv)
        loc = D.locate(co.copy(), True)
        hide = (loc[:, 0] == 0) & (co[:, 2] < 1.45)
        push = np.where(hide, np.where(co[:, 2] > 1.15, .022, .010), 0)[:, None]
        new = co - nv.reshape(-1, 3)*push
        new[np.abs(co[:, 0]) < 1e-5, 0] = 0
        low.data.vertices.foreach_set("co", new.ravel())
        low.data.update()
    dense = high[0].data
    dense.calc_loop_triangles()
    co = coords(dense)
    tri = np.array([t.vertices[:] for t in dense.loop_triangles])
    for o in high:
        bpy.data.objects.remove(o)
    return low, co, tri


def heat_weights(arm, body, cyborg):
    for b in arm.data.bones:
        b.use_deform = not b.name.startswith(NO_HEAT) and not (cyborg and b.name.startswith("Tail"))
    activate(body)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    body.parent = None
    body.modifiers.clear()
    for b in arm.data.bones:
        b.use_deform = b.name not in ("Root", "Weapon.R")
    ws = get_weights(body)
    empty = sum(not d for d in ws)
    print("HEAT_EMPTY", empty, "/", len(ws))
    assert empty == 0, "自動ウェイトに失敗"
    # 足先は足裏が地面に着いたままになるよう、つま先の骨へ
    for v, d in zip(body.data.vertices, ws):
        if v.co.z < .10:
            f = min(1, (.10 - v.co.z)/.06)
            tag = ".L" if v.co.x > 0 else ".R"
            for k in d:
                d[k] *= 1 - f
            d["Toe" + tag] = f
    set_weights(body, ws)


def tufts(co, tri, body, cyborg, count):
    """輪郭に出る毛房。色は狼と同じ色見本を使う"""
    rng = np.random.default_rng(5)
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    cr = np.cross(b - a, c - a)
    mid = (a + b + c)/3
    loc = D.locate(mid.copy(), cyborg)
    part, u, fr, ot = loc.T
    # 首・肩・背・尾は濃く、腹や脚はまばらに植える
    dens = np.select([part == 3, (part == 0) & (mid[:, 2] > 1.33), part == 0, (part == 1) & (u < .35), part == 1, (part == 2) & (u < .3)],
                     [1.7, 1.9, .7, 1.4, 1.0, .8], .8)
    dens[((part == 1) & (u > .82)) | ((part == 2) & (u > .66)) | ((part == 3) & (u > .93))] = 0
    if cyborg:
        dens[D.suit_mask(mid, loc)] = 0
    ar = np.linalg.norm(cr, axis=1)*dens
    pick = rng.choice(len(tri), count, p=ar/ar.sum())
    w = rng.dirichlet((1, 1, 1), count)
    P = a[pick]*w[:, :1] + b[pick]*w[:, 1:2] + c[pick]*w[:, 2:]
    N = D.unit(cr[pick])
    loc = D.locate(P.copy(), cyborg)
    C = D.fur_color(P, loc)
    kd = KDTree(len(body.data.vertices))
    for v in body.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    bw = get_weights(body)
    V, F, UV, NO, WT = [], [], [], [], []
    for i in range(count):
        pt, u, fr, ot = loc[i]
        t = D.PARTS[int(pt)]
        fl = t.frame([u])[1][0]*[np.sign(P[i, 0]) or 1, 1, 1]
        n, z = N[i], P[i, 2]
        L, wd = [((.130, .046) if z > 1.36 else (.095, .036) if z > 1.22 else (.070, .030)), ((.095, .036) if u < .3 else (.070, .027)),
                 ((.080, .033) if u < .35 else (.058, .024)), (.120, .042)][int(pt)]
        L, wd = L*rng.uniform(.8, 1.25), wd*rng.uniform(.85, 1.2)
        d = D.unit(fl + [0, 0, -.35] + rng.normal(0, .10, 3))
        d = D.unit(d - n*(d @ n))
        s = np.cross(n, d)
        p = P[i] + n*(.030 if cyborg and pt == 0 else -.008)
        k = len(V)
        V += [p - s*wd*.36, p + s*wd*.36, p + d*L*.42 - s*wd*.5 + n*L*.08, p + d*L*.42 + n*(wd*.30 + L*.10), p + d*L*.42 + s*wd*.5 + n*L*.08, p + d*L + n*L*.15]
        r = W.SW[W.IDS.index(C[i]), int(rng.integers(0, 3))]
        q = [(.2, .05), (.8, .05), (.08, .5), (.5, .5), (.92, .5), (.5, .97)]
        for f in ((2, 3, 0), (3, 1, 0), (3, 4, 1), (5, 3, 2), (5, 4, 3), (0, 1, 4), (0, 4, 2), (2, 4, 5)):
            F.append(tuple(k + j for j in f))
            UV += [(r[0] + (r[2]-r[0])*q[j][0], r[1] + (r[3]-r[1])*q[j][1]) for j in f]
        NO += [n, n, D.unit(n - s*.3), n, D.unit(n + s*.3), n]
        WT += [bw[kd.find(P[i])[1]]]*6
    o = D.add_obj("FurTufts", V, F, None, fix=False)
    set_uv(o, UV)
    set_weights(o, WT)
    o.data.normals_split_custom_set_from_vertices([tuple(q) for q in NO])
    o["done"] = 1
    return o


# ---------------------------------------------------------------- 組み立て
WOLF_BONE = {"Head": "Head", "Neck2": "Neck2", "Neck1": "Neck1", "Ear.L": "Ear.L", "Ear.R": "Ear.R"}


def finish_parts(objs):
    for o in objs:
        src = o.name.split(".")[0]
        if o.location.length > 0:
            o.data.transform(Matrix.Translation(o.location))
            o.location = (0, 0, 0)
        if o.modifiers:
            D.apply(o)
        if src == "Head":                                    # 狼の UV と重みを引き継ぐ
            ws = []
            for d in get_weights(o):
                q = {}
                for k, x in d.items():
                    q[WOLF_BONE.get(k, "Chest")] = q.get(WOLF_BONE.get(k, "Chest"), 0) + x
                ws.append(q)
            set_weights(o, ws)
            continue
        if o.get("done") and src == "FurTufts":
            continue
        swatch(o, o.data.materials[0].name.split(".")[0])
        if src in ("Digits", "Claws"):
            split_digits(o)
        elif src in ("TailCore", "TailRing"):
            us, co = D.TAIL.line[:, :3], coords(o.data)
            ws = []
            for v in co:
                x = np.linalg.norm(us - v, axis=1).argmin()/59
                f = np.clip((x - .1)/.2, 0, 3.999)
                i = int(f)
                ws.append({f"Tail{i+1}": 1 - (f - i), f"Tail{i+2}": f - i})
            set_weights(o, ws)
        elif not o.get("done"):
            set_weights(o, {part_bone(src, coords(o.data).mean(0)): 1.})


def build(kind):
    cyborg = kind == "cyborg"
    D.clean_scene()
    sc = bpy.context.scene
    sc.render.fps = FPS
    bpy.context.preferences.filepaths.save_version = 0
    stem = "cyborg_werewolf" if cyborg else "werewolf"
    for k, f in FULL.items():
        setattr(D, k, f)
    images = make_images(stem, cyborg)
    mat = material("CyborgWerewolf" if cyborg else "Werewolf", images)
    body, co, tri = build_low_body(mat, cyborg)
    arm = make_armature("CyborgWerewolfArmature" if cyborg else "WerewolfArmature", cyborg)
    heat_weights(arm, body, cyborg)
    for k, f in (("tube_mesh", tube_mesh), ("ellipsoid", ellipsoid), ("plate", plate), ("rod", rod)):
        setattr(D, k, f)
    keep = {body, arm}
    tufts(co, tri, body, cyborg, 800 if cyborg else 1900)
    D.extremities(cyborg)
    D.wolf_head(cyborg)
    if cyborg:
        D.armor()
    parts = [o for o in sc.objects if o not in keep]
    finish_parts(parts)
    # 頭と一緒に読み込まれた狼の本体・骨・動きを消す
    for o in [o for o in bpy.data.objects if o.name not in sc.objects]:
        bpy.data.objects.remove(o)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    for o in parts + [body]:
        o.data.materials.clear()
        o.data.materials.append(mat)
        for a in [a for a in o.data.color_attributes]:
            o.data.color_attributes.remove(a)
        for lay in list(o.data.uv_layers)[1:]:
            o.data.uv_layers.remove(lay)
        o.data.uv_layers[0].name = "UVMap"
    counts = {}
    for o in parts + [body]:
        o.data.calc_loop_triangles()
        n = o.name.split(".")[0]
        counts[n] = counts.get(n, 0) + len(o.data.loop_triangles)
    print("PARTS", kind, counts)
    activate(body, *parts)
    bpy.ops.object.join()
    body.name = body.data.name = "CyborgWerewolf" if cyborg else "Werewolf"
    # 結合後に 4 本以内・合計 1 へそろえ、面積のない面を除く
    ws = get_weights(body)
    set_weights(body, ws)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bad = [f for f in bm.faces if f.calc_area() < 1e-10]
    bmesh.ops.delete(bm, geom=bad, context="FACES_ONLY")
    bm.to_mesh(body.data)
    bm.free()
    body.parent = arm
    body.modifiers.new("Armature", "ARMATURE").object = arm
    for i in images.values():
        save_image(i)
    body.data.calc_loop_triangles()
    print(f"TRIANGLES {kind}={len(body.data.loop_triangles)} VERTS={len(body.data.vertices)} BONES={len(arm.data.bones)} REMOVED={len(bad)}")
    return stem, body, arm, mat


def build_spear(mat):
    """原点は握る位置、+Z が穂先、刃の面は X 方向。サイボーグのテクスチャを共用する"""
    D.SPEAR_PARTS.clear()
    old, D.SPEAR = D.SPEAR, np.zeros(2)
    D.spear(np.array([1., 0]), np.array([0, 1.]))
    D.SPEAR = old
    for o in D.SPEAR_PARTS:
        o.modifiers.clear()
        swatch(o, o.data.materials[0].name.split(".")[0])
        o.data.materials.clear()
        o.data.materials.append(mat)
        o.data.set_sharp_from_angle(angle=math.radians(20))
    s = D.SPEAR_PARTS[0]
    activate(s, *D.SPEAR_PARTS[1:])
    bpy.ops.object.join()
    s.data.transform(Matrix.Translation((0, 0, -1.113)))
    s.name = s.data.name = "MechSpear"
    s.data.calc_loop_triangles()
    print("TRIANGLES spear=", len(s.data.loop_triangles))
    return s


# ---------------------------------------------------------------- 動き
X = Vector((1, 0, 0))


class Poser(W.Poser):
    """狼の Poser に、腕の IK と指の曲げを足したもの"""

    def arm_ik(self, tag, wrist, q_hand):
        up, lo, hand = (b + tag for b in ("UpperArm", "Forearm", "Hand"))
        r = lambda b: self.rest[b].translation
        a = self.head(up)
        v1, v2 = r(lo) - r(up), r(hand) - r(lo)
        l1, l2, d = v1.length, v2.length, wrist - a
        L, dn = min(d.length, (v1.length + v2.length)*.999), d.normalized()
        n0 = v1.cross(v2).normalized()
        n = (n0 - dn*n0.dot(dn)).normalized()
        ang = math.acos(max(-1, min(1, (l1*l1 + L*L - l2*l2)/(2*l1*L))))
        d1 = Quaternion(n, -ang) @ dn
        d2 = (dn*L - d1*l1).normalized()
        basis = lambda v, m: Matrix((v.normalized(), m, v.normalized().cross(m))).transposed()
        for b, v, e in ((up, v1, d1), (lo, v2, d2)):
            self.set_abs(b, (basis(e, n) @ basis(v, n0).inverted()).to_quaternion())
        self.set_abs(hand, q_hand)
        self.max_err = max(self.max_err, (self.head(hand) - wrist).length)

    def fingers(self, tag, curl):
        """curl: ゆるく曲げる角度"""
        sx = 1 if tag == ".L" else -1
        for n, p in FINGERS.items():
            for i in range(len(p) - 1):
                self.set_rel(f"{n}{i+1}{tag}", ry=sx*curl*(.5 if n == "Thumb" else 1))

    def grip(self, tag):
        """槍の柄に指を巻き付ける。関節ごとに、柄の表面に触れるまで曲げる"""
        sx = 1 if tag == ".L" else -1
        qh = self.delta("Hand" + tag)
        ctr = np.array([GRIP[0], GRIP[2]])
        for n, p in FINGERS.items():
            p = np.array(p)
            if n == "Thumb":
                dirs = [(-.040, -.036, -.022), (-.030, -.002, -.036)]
            else:
                at, dirs, turn = p[0][[0, 2]], [], 0.
                for i in range(3):
                    v = p[i+1] - p[i]
                    ln, base = np.hypot(v[0], v[2]), math.atan2(-v[0], -v[2])
                    best = None
                    for t in np.arange(max(base, turn), max(base, turn) + 2.4, .02):
                        e = at + ln*np.array([-math.sin(t), -math.cos(t)])
                        q = at + (e - at)*np.clip((ctr - at) @ (e - at)/ln**2, 0, 1)
                        if np.linalg.norm(ctr - q) < .0385:
                            break
                        best = (t, e)
                    if best is None:
                        t = max(base, turn)
                        best = (t, at + ln*np.array([-math.sin(t), -math.cos(t)]))
                    turn, at = best
                    dirs.append((-math.sin(turn)*ln, v[1]*.3, -math.cos(turn)*ln))
            for i, e in enumerate(dirs):
                v = p[i+1] - p[i]
                rot = Vector((v[0]*sx, v[1], v[2])).rotation_difference(Vector((e[0]*sx, e[1], e[2])))
                self.set_abs(f"{n}{i+1}{tag}", qh @ rot)

    def hold_spear(self, at, tilt=0.):
        """槍の握りの位置と前後の傾きから右腕全体を決める"""
        q = Quaternion(X, -math.pi/2 + tilt)
        off = self.rest["Weapon.R"].translation - self.rest["Hand.R"].translation
        self.arm_ik(".R", Vector(at) - q @ off, q)
        self.grip(".R")
        self.set_rel("Weapon.R")

    def key(self, frame):
        for b in self.order:
            if b not in self.pose:
                self.set_rel(b)
        super().key(frame)


def new_action(ps, arm, name):
    ps.prev = {}
    return W.new_action(arm, name)


def make_idle(ps, arm, cyborg):
    act, n = new_action(ps, arm, "Idle"), 120
    for fr in range(0, n + 1, 4):
        a = 2*math.pi*fr/n
        br, sw = math.sin(2*a), math.sin(a)
        ps.begin()
        ps.set_rel("Root")
        ps.set_rel("Hips", rx=.03, offset=Vector((.006*sw, 0, -.022 + .003*br)))
        ps.set_rel("Spine1", rx=.03 + .006*br)
        ps.set_rel("Spine2", rx=.02 + .008*br)
        ps.set_rel("Chest", rx=-.018*br)
        ps.set_rel("Neck1", rx=-.03 + .008*br, rz=.02*sw)
        ps.set_rel("Neck2", rx=-.02 + .008*br, rz=.03*sw)
        ps.set_rel("Head", rx=-.02 - .006*br, rz=.06*sw, ry=.012*sw)
        flick = math.exp(-((fr - 76)/4.)**2)
        ps.set_rel("Ear.L", rz=.03*sw, rx=-.02*br)
        ps.set_rel("Ear.R", rz=.28*flick, rx=.10*flick)
        for i in range(5):
            ps.set_rel(f"Tail{i+1}", rz=.06*math.sin(a - .6*i), rx=.012*math.sin(2*a - .5*i))
        for tag, sx in ((".L", 1), (".R", -1)):
            ps.set_rel("Shoulder" + tag, ry=-sx*.018*br)
            if cyborg and tag == ".R":
                ps.hold_spear((-.487, -.385, 1.113))              # 石突きを地面に着けたまま
                continue
            ps.set_rel("UpperArm" + tag, rx=-.04 + .015*br, ry=-sx*(.03 + .012*br))
            ps.set_rel("Forearm" + tag, rx=-.16 + .02*br)
            ps.set_rel("Hand" + tag, rx=.04)
            ps.fingers(tag, .16 + .03*br)
        for tag, y in ((".L", 0.), (".R", -.05)):
            ps.leg("Thigh" + tag, "Shin" + tag, "Foot" + tag, "Toe" + tag, ps.rest["Toe" + tag].translation + Vector((0, y, 0)), 0., 0.)
        ps.key(fr + 1)
    return act


STRIDE, DUTY, STEPS = .56, .60, 32


def make_walk(ps, arm, cyborg):
    """その場歩き。左足の接地が 0 コマ目"""
    act = new_action(ps, arm, "Walk")
    sm = lambda x: x*x*(3 - 2*x)
    for fr in range(STEPS + 1):
        u = fr/STEPS
        a = 2*math.pi*u
        c, s, c2 = math.cos(a), math.sin(a), math.cos(2*a)
        ps.begin()
        ps.set_rel("Root")
        ps.set_rel("Hips", rx=.06, rz=-.09*c, ry=.035*s, offset=Vector((.012*s, 0, -.052 - .012*math.cos(2*a - .5))))
        ps.set_rel("Spine1", rx=.04, rz=.06*c, ry=-.02*s)
        ps.set_rel("Spine2", rx=.03, rz=.07*c, ry=-.015*s)
        ps.set_rel("Chest", rx=.02 + .012*c2, rz=.05*c)
        ps.set_rel("Neck1", rx=-.05 + .015*c2, rz=-.03*c)
        ps.set_rel("Neck2", rx=-.05 + .015*c2, rz=-.03*c)
        ps.set_rel("Head", rx=-.05 - .025*c2, rz=-.03*c)
        for tag in (".L", ".R"):
            ps.set_rel("Ear" + tag, rx=.04*math.cos(2*a - .6))
        for i in range(5):
            ps.set_rel(f"Tail{i+1}", rz=.10*math.sin(a - .7*i), rx=.03*math.cos(2*a - .6*i))
        for tag, sx in ((".L", 1), (".R", -1)):
            sw = c*sx                                           # +1: 同じ側の足が前 → 腕は後ろ
            ps.set_rel("Shoulder" + tag, rz=sx*.04*sw)
            if cyborg and tag == ".R":
                ps.hold_spear((-.500, -.385 + .035*c, 1.205 + .012*c2), .05 + .03*c)
                continue
            ps.set_rel("UpperArm" + tag, rx=.02 + .34*sw, ry=-sx*.05)
            ps.set_rel("Forearm" + tag, rx=-.26 + .12*sw)
            ps.set_rel("Hand" + tag, rx=.05 + .10*math.sin(a)*sx)
            ps.fingers(tag, .26)
        for tag, ph in ((".L", 0.), (".R", .5)):
            f = (u - ph) % 1.
            if f < DUTY:                                        # 接地: 一定の速さで後ろへ
                g = f/DUTY
                y, z = STRIDE*(g - .5), 0.
                push = sm(max(0., (g - .5)/.5))
                pitch, toe = -.12*(1 - sm(min(1, g*3))) + .62*push, 0.
            else:                                               # 遊脚: 持ち上げて前へ
                g = (f - DUTY)/(1 - DUTY)
                y, z = STRIDE*(.5 - sm(g)), .10*math.sin(math.pi*g)**1.2
                pitch = .62 - .74*sm(g) + .35*math.sin(math.pi*g)
                toe = .55*math.sin(math.pi*min(1, g*1.1))
            ps.leg("Thigh" + tag, "Shin" + tag, "Foot" + tag, "Toe" + tag, ps.rest["Toe" + tag].translation + Vector((0, y - .02, z)), pitch, toe)
        ps.key(fr + 1)
    return act


# ---------------------------------------------------------------- 書き出し
FBX = dict(use_selection=True, add_leaf_bones=False, axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
           mesh_smooth_type="FACE", path_mode="COPY", embed_textures=True)


def use(arm, act, frame=1):
    ad = arm.animation_data
    ad.action = act
    if act.slots:
        ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(frame)


def export(stem, body, arm, idle, walk):
    bpy.data.orphans_purge(do_recursive=True)
    ad = arm.animation_data
    ad.action = None
    for act in (idle, walk):
        tr = ad.nla_tracks.new()
        tr.name = act.name
        st = tr.strips.new(act.name, 1, act)
        if act.slots:
            st.action_slot = act.slots[0]
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix()
    activate(arm, body)
    path = os.path.join(OUT, stem)
    bpy.ops.export_scene.gltf(filepath=path + ".glb", export_format="GLB", use_selection=True, export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_yup=True)
    for tr in ad.nla_tracks:
        tr.mute = True
    bpy.ops.export_scene.fbx(filepath=path + ".fbx", object_types={"ARMATURE", "MESH"}, bake_anim=True, bake_anim_use_all_actions=True,
                             bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0., **FBX)
    use(arm, idle)
    bpy.ops.wm.save_as_mainfile(filepath=path + ".blend")


def export_spear(s):
    activate(s)
    path = os.path.join(OUT, "mech_spear")
    bpy.ops.export_scene.gltf(filepath=path + ".glb", export_format="GLB", use_selection=True, export_animations=False, export_yup=True)
    bpy.ops.export_scene.fbx(filepath=path + ".fbx", object_types={"MESH"}, bake_anim=False, **FBX)


# ---------------------------------------------------------------- プレビュー
def flat(path):
    rgb, _ = W.composite(path)
    return rgb


TMP = f"tmp{os.getpid()}"         # 2 体を同時に生成しても一時画像がぶつからない名前


def shot(loc, target, res, ortho=None, lens=85, shift=0.):
    D.shoot(TMP, loc, target, res, ortho, lens, shift)
    return flat(os.path.join(PREVIEW, "render", TMP + ".png"))


def previews(stem, arm, idle, walk, cyborg):
    D.OUT = PREVIEW
    os.makedirs(os.path.join(PREVIEW, "render"), exist_ok=True)
    D.setup()
    H, zc = (2.55, 1.2) if cyborg else (2.10, 1.0)
    res = (int(620*H/2.1), int(1000*H/2.1))
    use(arm, idle)
    row = [shot(p, (0, p[1] if abs(p[0]) > 1 else 0, zc), res, H) for p in ((0, -8, zc), (8, .08, zc), (0, 8, zc))]
    W.save_png(os.path.join(PREVIEW, stem + "_turnaround.png"), np.concatenate(row, 1))
    W.save_png(os.path.join(PREVIEW, stem + "_three_quarter.png"), shot((3.3, -5.2, 1.45), (-.08, .03, 1.12 if cyborg else .97), (1300, 1700), lens=78 if cyborg else 95))
    W.save_png(os.path.join(PREVIEW, stem + "_three_quarter_back.png"), shot((3.3, 5.2, 1.6), (-.05, .05, 1.12 if cyborg else .97), (1300, 1700), lens=78 if cyborg else 95))
    W.save_png(os.path.join(PREVIEW, stem + "_head.png"), shot((1.5, -2.9, 1.80), (.03, -.02, 1.58), (1300, 1100), lens=110))
    if cyborg:
        W.save_png(os.path.join(PREVIEW, stem + "_grip.png"), shot((.9, -2.0, 1.45), (-.47, -.36, 1.12), (1000, 800), lens=150))
    tiles = []
    for f in range(1, 33, 4):
        use(arm, walk, f)
        tiles.append(shot((8, .0, zc), (0, .0, zc), (400, 560 if cyborg else 470), H))
    W.save_png(os.path.join(PREVIEW, stem + "_walk_frames.png"), np.concatenate([np.concatenate(tiles[:4], 1), np.concatenate(tiles[4:], 1)]))
    use(arm, idle)
    os.remove(os.path.join(PREVIEW, "render", TMP + ".png"))
    if not os.listdir(os.path.join(PREVIEW, "render")):
        os.rmdir(os.path.join(PREVIEW, "render"))


def main():
    os.makedirs(PREVIEW, exist_ok=True)
    for kind in ("werewolf", "cyborg"):
        if any(a in ("werewolf", "cyborg") for a in ARGS) and kind not in ARGS:
            continue
        cyborg = kind == "cyborg"
        stem, body, arm, mat = build(kind)
        spear = build_spear(mat) if cyborg else None
        if spear:
            export_spear(spear)
        ps = Poser(arm)
        idle = make_idle(ps, arm, cyborg)
        print(f"IK_ERR_IDLE={ps.max_err:.5f}")
        ps.max_err = 0
        walk = make_walk(ps, arm, cyborg)
        print(f"IK_ERR_WALK={ps.max_err:.5f}")
        for act, end in ((idle, 121), (walk, STEPS + 1)):
            act.use_cyclic = act.use_frame_range = True
            act.frame_start, act.frame_end = 1, end
        bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 121
        if spear:                                            # 槍は別オブジェクトのまま骨に付ける
            spear.parent, spear.parent_type, spear.parent_bone = arm, "BONE", "Weapon.R"
            spear.matrix_parent_inverse = Matrix.Translation((0, -arm.data.bones["Weapon.R"].length, 0))
            spear.matrix_basis = Matrix()
        if "--no-render" not in ARGS:
            previews(stem, arm, idle, walk, cyborg)
        export(stem, body, arm, idle, walk)
    print(f"WALK_SPEED={STRIDE/(DUTY*STEPS/FPS):.2f} m/s BUILD_SECONDS={time.time() - T0:.1f}")


if __name__ == "__main__":
    main()
