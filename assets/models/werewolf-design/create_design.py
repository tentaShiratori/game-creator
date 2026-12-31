"""人狼 / サイボーグ人狼のデザイン画を描画する (デザイン確認用の立体ラフ。ゲーム用モデルではない)。

blender -b --factory-startup --python assets/models/werewolf-design/create_design.py -- [--draft] [werewolf|cyborg]
頭部は ../wolf-claude/wolf.blend のメッシュとテクスチャをそのまま流用する。
座標: メートル、Z が上、前は -Y、キャラクターの左が +X。
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

OUT = os.path.dirname(os.path.abspath(__file__))
WOLF = os.path.join(OUT, "..", "wolf-claude", "wolf.blend")
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
K = 0.8 / 366.0
HEAD_MOVE = np.array([0, 0.40, 0.74])
PAL = {"D": (66, 69, 75), "G": (116, 116, 119), "C": (229, 215, 197), "S": (200, 185, 168), "N": (38, 38, 42), "M": (31, 34, 40)}
rng = np.random.default_rng(11)


def lin(c):
    c = np.asarray(c, float) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


LIN = {k: lin(v) for k, v in PAL.items()}


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def catmull(vals, t):
    vals = np.asarray(vals, float)
    n = len(vals)
    x = np.clip(np.atleast_1d(t), 0, 1) * (n - 1)
    m = np.gradient(vals, axis=0)
    i = np.clip(x.astype(int), 0, n - 2)
    s = (x - i)[:, None]
    return ((2*s**3 - 3*s**2 + 1)*vals[i] + (s**3 - 2*s**2 + s)*m[i] + (-2*s**3 + 3*s**2)*vals[i+1] + (s**3 - s**2)*m[i+1])


class Tube:
    """rows: (x, y, z, 横半径, 前後半径)。角度は 0=外側, 90=前, -90=後ろ, 180=内側。"""
    def __init__(self, name, rows):
        self.name, self.rows = name, np.asarray(rows, float)
        self.us = np.linspace(0, 1, 60)
        self.line = catmull(self.rows, self.us)

    def frame(self, u):
        r = catmull(self.rows, u)
        t = unit(catmull(self.rows, np.asarray(u) + .01)[:, :3] - catmull(self.rows, np.asarray(u) - .01)[:, :3])
        a = unit(np.array([1.0, 0, 0]) - t * t[:, :1])
        return r, t, a, np.cross(t, a)

    def at(self, u, deg, off=0.0):
        u, deg = np.broadcast_arrays(np.asarray(u, float), np.asarray(deg, float))
        sh = u.shape
        r, t, a, b = self.frame(u.ravel())
        q = np.radians(deg.ravel())[:, None]
        return (r[:, :3] + a*np.cos(q)*(r[:, 3:4] + off) + b*np.sin(q)*(r[:, 4:5] + off)).reshape(sh + (3,))


TORSO = Tube("torso", [(0, .105, 1.60, .10, .10), (0, .080, 1.52, .205, .145), (0, .045, 1.43, .275, .190), (0, .02, 1.32, .272, .195),
                       (0, .01, 1.20, .222, .162), (0, .005, 1.09, .176, .132), (0, .015, .98, .168, .130), (0, .025, .87, .120, .100)])
ARM = Tube("arm", [(.235, .05, 1.48, .080, .085), (.322, .045, 1.40, .110, .112), (.385, .055, 1.27, .090, .096), (.436, .065, 1.14, .064, .068),
                   (.472, .030, 1.02, .082, .084), (.500, -.020, .90, .058, .058), (.514, -.050, .79, .046, .048)])
LEG = Tube("leg", [(.095, .03, .97, .090, .110), (.125, .00, .84, .108, .132), (.150, -.055, .69, .096, .110), (.166, -.095, .55, .074, .080),
                   (.170, -.02, .42, .070, .084), (.174, .085, .29, .050, .058), (.178, .070, .17, .049, .052), (.181, .025, .03, .056, .058)])
TAIL = Tube("tail", [(0, .10, 1.00, .040, .040), (0, .21, .93, .062, .062), (0, .31, .81, .082, .082), (0, .375, .67, .088, .088),
                     (0, .43, .54, .068, .068), (0, .50, .44, .012, .012)])
PARTS = [TORSO, ARM, LEG, TAIL]
# サイボーグの右腕: ひじから先を前へ曲げて槍を握る (左右反転する前の +X 側の座標で書く)
GRIP_ARM = Tube("arm", [*ARM.rows[:4], (.470, -.060, 1.10, .080, .080), (.488, -.190, 1.10, .058, .058), (.494, -.300, 1.115, .046, .048)])
POSED = True      # False にすると両腕を下ろした左右対称の姿勢になる (ゲーム用モデルの生成で使う)
SPEAR = np.array([.487, -.385])      # 槍の柄の中心 (x, y)


# ------------------------------------------------------------- メッシュの道具
def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATS.clear()


MATS = {}


def material(name):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    b = m.node_tree.nodes["Principled BSDF"]
    spec = {"fur": (None, .9, 0, 0), "ivory": (PAL["C"], .42, .05, 0), "steel": ((124, 127, 133), .40, .45, 0), "gun": ((62, 66, 74), .40, .5, 0),
            "joint": ((30, 32, 37), .5, .4, 0), "claw": ((40, 40, 45), .45, .1, 0), "blade": ((186, 194, 204), .28, .75, 0),
            "glow": ((60, 215, 255), .4, 0, 2.2)}[name]
    col, rough, metal, emit = spec
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    b.inputs["Specular IOR Level"].default_value = .08 if name == "fur" else .5
    if name == "fur":
        n = m.node_tree.nodes.new("ShaderNodeVertexColor")
        n.layer_name = "Col"
        m.node_tree.links.new(n.outputs["Color"], b.inputs["Base Color"])
    else:
        c = (*lin(col), 1)
        b.inputs["Base Color"].default_value = c
        if emit:
            b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = c, emit
    MATS[name] = m
    return m


def add_obj(name, v, f, mat, smooth=True, fix=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, q)) for q in v], [], [tuple(map(int, q)) for q in f])
    if fix:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    if mat:
        me.materials.append(material(mat))
    if smooth:
        me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def loft(rings):
    rings = np.asarray(rings)
    n, m = rings.shape[:2]
    v = list(rings.reshape(-1, 3)) + [rings[0].mean(0), rings[-1].mean(0)]
    f = [(i*m + j, i*m + (j+1) % m, (i+1)*m + (j+1) % m, (i+1)*m + j) for i in range(n-1) for j in range(m)]
    f += [(n*m, (j+1) % m, j) for j in range(m)] + [(n*m + 1, (n-1)*m + j, (n-1)*m + (j+1) % m) for j in range(m)]
    return v, f


def tube_mesh(t, n=40, m=28, u0=0., u1=1., off=0.):
    U, A = np.meshgrid(np.linspace(u0, u1, n), np.arange(m) * 360 / m, indexing="ij")
    return loft(t.at(U, A, off))


def ellipsoid(c, r, seg=20, rings=12):
    th = np.linspace(.02, math.pi - .02, rings)
    ph = np.arange(seg) * 2 * math.pi / seg
    T, P = np.meshgrid(th, ph, indexing="ij")
    return loft(np.stack([c[0] + r[0]*np.sin(T)*np.cos(P), c[1] + r[1]*np.sin(T)*np.sin(P), c[2] + r[2]*np.cos(T)], -1))


def merge(parts):
    v, f = [], []
    for a, b in parts:
        k = len(v)
        v += list(a)
        f += [tuple(i + k for i in q) for q in b]
    return v, f


def mirror(vf):
    return [np.asarray(q) * [-1, 1, 1] for q in vf[0]], [q[::-1] for q in vf[1]]


def both(name, vf, mat, sides=(1, -1), **kw):
    return [add_obj(name, *(vf if s > 0 else mirror(vf)), mat, **kw) for s in sides]


def modifier(o, kind, **kw):
    m = o.modifiers.new(kind, kind)
    for k, q in kw.items():
        setattr(m, k, q)
    return m


def apply(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    o.data = me


# ------------------------------------------------------------- 毛色
def locate(p, cyborg=False):
    """各点がどの部位のどこにあるか: 部位番号, u, 前向き度, 外向き度"""
    q = p * [1, 1, 1]
    grip = (cyborg and POSED) & (p[:, 0] < 0)
    q[:, 0] = np.abs(q[:, 0])
    best = np.full(len(q), 1e9)
    out = np.zeros((len(q), 4))
    for k, t, side in [(0, TORSO, True), (1, ARM, ~grip), (1, GRIP_ARM, grip), (2, LEG, True), (3, TAIL, True)]:
        d = np.linalg.norm(q[:, None] - t.line[None, :, :3], axis=-1) / t.line[None, :, 3:].mean(-1)
        i = d.argmin(1)
        r, _, a, b = t.frame(t.us[i])
        n = unit(q - r[:, :3])
        val = d[np.arange(len(q)), i]
        s = (val < best) & side
        best = np.where(s, val, best)
        out[s] = np.stack([np.full(len(q), k), t.us[i], (n*b).sum(1), (n*a).sum(1)], -1)[s]
    return out


def fur_color(p, loc):
    x, z = np.abs(p[:, 0]), p[:, 2]
    part, u, fr, ot = loc.T
    c = np.full(len(p), "G")
    t = part == 0
    v = z - .75 * x
    c[t & (fr > .30 + .35*(z > 1.44)) & (v > 1.225)] = "C"
    c[t & (fr > .30) & (v <= 1.135) & (x < .115)] = "C"
    c[t & (fr < -.22)] = "D"
    c[t & (np.abs(fr) < .35) & (z > 1.21 + .25*fr) & (z < 1.30 + .25*fr)] = "D"
    a = part == 1
    c[a & (fr < .25) & (u > .10) & (u < .27)] = "D"
    c[a & (u > .74 - .10*(ot < -.2))] = "C"
    g = part == 2
    c[g & (ot < -.25) & (u > .10)] = "C"
    c[g & (u > .57 + .09*(ot > .3))] = "C"
    c[g & (fr < -.55) & (u < .22)] = "D"
    l = part == 3
    c[l & (u < .52)] = "D"
    c[l & (u > .77)] = "C"
    return c


def suit_mask(p, loc):
    """サイボーグ版で機械 (毛のない所) になる範囲"""
    x, z = np.abs(p[:, 0]), p[:, 2]
    part, u, fr, ot = loc.T
    return ((part == 0) & (z < 1.475)) | ((part == 1) & (u > .43)) | ((part == 2) & (u > .37)) | ((part == 2) & (u < .12)) | (part == 3)


def rgb(c):
    return np.array([LIN[k] for k in c])


def set_col(o, cols):
    at = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    at.data.foreach_set("color", np.concatenate([cols, np.ones((len(cols), 1))], 1).astype(np.float32).ravel())


def tufts(body, count, cyborg):
    me = body.data
    me.calc_loop_triangles()
    co = np.zeros(len(me.vertices)*3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    tri = np.array([q.vertices[:] for q in me.loop_triangles])
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    cr = np.cross(b - a, c - a)
    ar = np.linalg.norm(cr, axis=1)
    pick = rng.choice(len(tri), count, p=ar/ar.sum())
    w = rng.dirichlet((1, 1, 1), count)
    P = a[pick]*w[:, :1] + b[pick]*w[:, 1:2] + c[pick]*w[:, 2:]
    N = unit(cr[pick])
    loc = locate(P.copy(), cyborg)
    C = fur_color(P, loc)
    keep = ~((loc[:, 0] == 3) & (loc[:, 1] > .93))
    # 手首・足首から先は狼と同じく短毛の滑らかな面
    keep &= ~((loc[:, 0] == 1) & (loc[:, 1] > .84)) & ~((loc[:, 0] == 2) & (loc[:, 1] > .70))
    if cyborg:
        keep &= ~suit_mask(P, loc)
    V, F, CO, NO = [], [], [], []
    for i in np.flatnonzero(keep):
        part, u, fr, ot = loc[i]
        t = GRIP_ARM if cyborg and POSED and part == 1 and P[i, 0] < 0 else PARTS[int(part)]
        fl = t.frame([u])[1][0] * [np.sign(P[i, 0]) or 1, 1, 1]
        n = N[i]
        if part == 0:
            z = P[i, 2]
            L, W = (.125, .036) if z > 1.36 else (.085, .027) if z > 1.22 else (.060, .021)
            if fr > .3 and z > 1.18:
                L *= 1.1
        elif part == 1:
            L, W = ((.090, .028) if u < .3 else (.062, .020) if u < .62 else (.075, .022))
        elif part == 2:
            L, W = ((.075, .025) if u < .35 else (.050, .017))
        else:
            L, W = (.115, .034)
        L, W = L*rng.uniform(.75, 1.25), W*rng.uniform(.8, 1.2)
        d = unit(fl + [0, 0, -.35] + rng.normal(0, .10, 3))
        d = unit(d - n*(d @ n))
        s = np.cross(n, d)
        p = P[i] + n*(.034 if cyborg and part == 0 else -.006)
        k = len(V)
        up = lambda q: n*q*L
        V += [p - s*W*.38, p + n*W*.30, p + s*W*.38,
              p + d*L*.45 - s*W*.5 + up(.10), p + d*L*.45 + n*W*.38 + up(.10), p + d*L*.45 + s*W*.5 + up(.10), p + d*L + up(.13)]
        F += [(k+3, k+4, k+1, k), (k+4, k+5, k+2, k+1), (k+6, k+4, k+3), (k+6, k+5, k+4), (k+2, k+5, k+3, k), (k+5, k+6, k+3)]
        base = LIN[C[i]] * rng.uniform(.93, 1.05)
        CO += [base*.90]*3 + [base*.94, base, base*.94, base*1.03]
        NO += [n]*3 + [unit(n - s*.35), n, unit(n + s*.35), n]
    o = add_obj("Tufts", V, F, "fur", fix=False)
    set_col(o, np.array(CO))
    o.data.normals_split_custom_set_from_vertices([tuple(q) for q in NO])
    o.visible_shadow = False    # 毛房どうしの影を消し、狼と同じ平らな塗りに見せる


# ------------------------------------------------------------- 頭 (狼から流用)
def islands(me):
    par = list(range(len(me.vertices)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for e in me.edges:
        par[find(e.vertices[0])] = find(e.vertices[1])
    return np.array([find(i) for i in range(len(par))])


def subset(src, keep, name):
    me = src.copy()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[q for q in bm.verts if not keep[q.index]], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def wolf_head(cyborg):
    with bpy.data.libraries.load(WOLF) as (src, dst):
        dst.objects = ["Wolf"]
    me = dst.objects[0].data
    co = np.zeros(len(me.vertices)*3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    p, y = co[:, 1]/K + 705, 620 - co[:, 2]/K
    isl = islands(me)
    size = np.bincount(isl, minlength=len(co))
    trunk = isl == size.argmax()
    cen = np.stack([np.bincount(isl, q, len(co))/np.maximum(size, 1) for q in (p, y, co[:, 0]/K)], -1)[isl]
    above = lambda a, b, m: b < 345 - .5*(a - 450) - m
    keep = np.where(trunk, above(p, y, -10), above(cen[:, 0], cen[:, 1], 0))
    head = subset(me, keep, "Head")
    head.location = HEAD_MOVE
    if not cyborg:
        return
    # 左目の周りの装甲: 頭の面をそのまま切り出して浮かせるので、輪郭が狼のまま残る
    for name, planes, mat, off in (
        ("BrowPlate", [((8, 0, 0), (-1, 0, 0)), ((0, 418, 0), (0, -1, 0)), ((0, 440, 187), (0, .10, 1)), ((0, 478, 0), (0, 1, 0)), ((0, 462, 150), (0, 1, -.7))], "gun", .006),
        ("CheekPlate", [((14, 0, 0), (-1, 0, 0)), ((0, 444, 205), (0, -1, -.35)), ((0, 440, 190), (0, -.10, -1)), ((0, 486, 0), (0, 1, 0)), ((0, 440, 226), (0, .3, 1))], "steel", .006),
    ):
        o = subset(me, trunk & (p < 560), name)
        o.location = HEAD_MOVE
        bm = bmesh.new()
        bm.from_mesh(o.data)
        for (x0, p0, y0), (nx, np_, ny) in planes:
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(x0*K, (p0-705)*K, (620-y0)*K),
                                   plane_no=(nx, np_, -ny), clear_outer=True)
        bm.normal_update()
        for q in bm.verts:
            q.co += q.normal * off
        bm.to_mesh(o.data)
        bm.free()
        o.data.materials.clear()
        o.data.materials.append(material(mat))
        modifier(o, "SOLIDIFY", thickness=.007, offset=1)
        modifier(o, "BEVEL", width=.0018, segments=2, limit_method="ANGLE")
    # 義眼: 目のメッシュを光る面として重ねる
    eye = (np.abs(cen[:, 0] - 432) < 16) & (np.abs(cen[:, 1] - 177) < 7) & (np.abs(cen[:, 2] - 31) < 8) & (size[isl] < 400) & (size[isl] > 8)
    print("EYE_VERTS", eye.sum())
    if eye.any():
        o = subset(me, eye, "CyberEye")
        o.location = HEAD_MOVE + [.013, -.015, 0]
        o.data.materials.clear()
        o.data.materials.append(material("glow"))
        c = co[eye].mean(0) + HEAD_MOVE + [.0165, -.0215, .001]
        add_obj("Pupil", *ellipsoid(c, (.0045, .004, .0075)), "joint")
    # 眉の斑点はセンサーとして残す
    add_obj("BrowSensor", *ellipsoid(HEAD_MOVE + [25*K + .006, (430 - 705)*K - .012, (620 - 160)*K + .004], (.012, .012, .019)), "ivory")
    # 耳の外装
    ear = (cen[:, 1] < 145) & (np.abs(cen[:, 2]) > 25) & (size[isl] > 30) & ~trunk
    print("EAR_VERTS", ear.sum())
    for s in (1, -1):
        sel = ear & (np.sign(co[:, 0]) == s)
        if not sel.any():
            continue
        o = subset(me, sel, "EarGuard")
        o.location = HEAD_MOVE
        bm = bmesh.new()
        bm.from_mesh(o.data)
        ctr = np.mean([q.co for q in bm.verts], 0)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(ctr[0], ctr[1], (620 - 118)*K), plane_no=(0, .55, 1), clear_outer=True)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(ctr[0], ctr[1] + .004, ctr[2]), plane_no=(0, -1, 0), clear_outer=True)
        for q in bm.verts:
            q.co = Vector(ctr) + (q.co - Vector(ctr)) * 1.07
        bm.to_mesh(o.data)
        bm.free()
        o.data.materials.clear()
        o.data.materials.append(material("gun"))
        modifier(o, "SOLIDIFY", thickness=.006, offset=1)


# ------------------------------------------------------------- 手足
def tube_of(pts, rad, m=10, n=12):
    rows = [(*q, r, r) for q, r in zip(pts, rad)]
    return tube_mesh(Tube("t", rows), n, m)


def extremities(cyborg):
    skin, claw = [], []
    for k, dy in enumerate((-.042, -.014, .014, .040)):
        x, y, z = .492, -.055 + dy, .775
        ln = (.90, 1.05, 1.0, .82)[k]
        x += .034
        pts = [(x - .005, y, z + .03), (x + .012, y - .006, z - .035*ln), (x + .006, y - .014, z - .078*ln), (x - .012, y - .020, z - .105*ln)]
        skin.append(tube_of(pts, (.018, .0175, .0165, .013)))
        e = np.array(pts[-1])
        g = 1.35 if cyborg else 1
        claw.append(tube_of([e + [.003, .002, .010], e + [-.006, -.005, -.018*g], e + [-.022, -.012, -.044*g]], (.010, .008, .0008), 8, 8))
    t = [(.496, -.085, .815), (.486, -.117, .785), (.474, -.131, .748)]
    skin.append(tube_of(t, (.019, .018, .013)))
    claw.append(tube_of([np.array(t[-1]) + [0, 0, .008], np.array(t[-1]) + [-.006, -.008, -.018], np.array(t[-1]) + [-.018, -.012, -.040]], (.010, .008, .0008), 8, 8))
    skin.append(ellipsoid((.519, -.055, .805), (.036, .062, .060)))
    hands = [(skin, claw, (1,) if cyborg and POSED else (1, -1))]
    if cyborg and POSED:
        hands.append((*grip_hand(), (-1,)))
    skin, claw = [], []
    # 足: 狼の前足と同じ 4 本指
    skin.append(ellipsoid((.180, -.020, .046), (.062, .085, .045)))
    for k, dx in enumerate((-.045, -.015, .015, .045)):
        fy = -.098 - .012*(abs(dx) < .03)
        skin.append(ellipsoid((.181 + dx, fy, .034), (.0185, .040, .033)))
        claw.append(tube_of([(.181 + dx, fy - .030, .030), (.181 + dx*1.05, fy - .052, .024), (.181 + dx*1.1, fy - .073*(1.12 if cyborg else 1), .004)], (.010, .009, .001), 8, 8))
    for sk, cl, sides in hands + [(skin, claw, (1, -1))]:
        for o in both("Digits", merge(sk), "joint" if cyborg else "fur", sides):
            if not cyborg:
                set_col(o, np.tile(LIN["C"], (len(o.data.vertices), 1)))
        both("Claws", merge(cl), "blade" if cyborg else "claw", sides)


def grip_hand():
    """槍の柄を握った手。手の甲が外側、指が前から内側へ回り込む。"""
    x, y = SPEAR
    skin, claw = [ellipsoid((x + .042, y + .045, 1.113), (.032, .062, .060))], []
    for z in (1.157, 1.127, 1.097, 1.069):
        pts = [(x + .045, y + .008, z), (x + .024, y - .038, z), (x - .020, y - .038, z), (x - .042, y - .002, z)]
        skin.append(tube_of(pts, (.0175, .017, .016, .013)))
        claw.append(tube_of([(x - .043, y - .008, z), (x - .046, y + .014, z), (x - .034, y + .038, z - .004)], (.0095, .008, .0008), 8, 8))
    skin.append(tube_of([(x + .030, y + .070, 1.150), (x - .010, y + .048, 1.186), (x - .040, y + .012, 1.188)], (.019, .018, .013)))
    claw.append(tube_of([(x - .038, y + .016, 1.188), (x - .048, y - .008, 1.187), (x - .050, y - .040, 1.180)], (.0095, .008, .0008), 8, 8))
    return skin, claw


def build_body(cyborg):
    pieces = [tube_mesh(TORSO), tube_mesh(TAIL)]
    half = [tube_mesh(ARM), tube_mesh(LEG),
            ellipsoid((.125, -.105, 1.375), (.135, .070, .085)),    # 胸筋
            ellipsoid((.10, .155, 1.40), (.12, .070, .11)),         # 肩甲
            ellipsoid((.055, .10, .93), (.09, .085, .09))]
    pieces = [q for q in pieces if not (cyborg and q is pieces[1])]
    o = add_obj("Body", *merge(pieces + half + [mirror(q) for q in ([tube_mesh(GRIP_ARM)] + half[1:] if cyborg and POSED else half)]), "fur")
    modifier(o, "REMESH", mode="VOXEL", voxel_size=.014 if DRAFT else .009, use_smooth_shade=True)
    modifier(o, "SMOOTH", factor=.5, iterations=8 if DRAFT else 18)
    apply(o)
    co = np.zeros(len(o.data.vertices)*3)
    o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    jag = co + rng.normal(0, .004, co.shape)
    loc = locate(jag.copy(), cyborg)
    col = rgb(fur_color(jag, loc))
    if cyborg:
        col[suit_mask(co, locate(co.copy(), cyborg))] = LIN["M"]
    set_col(o, col)
    if not o.data.materials:
        o.data.materials.append(material("fur"))
    tufts(o, 5000 if DRAFT else 9500, cyborg)


# ------------------------------------------------------------- 装甲
def plate(t, u0, u1, a0, a1, mat, off=.012, th=.012, tip=0., notch=0., taper=0., sides=(1, -1), n=14, flare=0.):
    """体の面に沿う板。tip>0 で先端が毛房のようにとがる。taper は先端側の角度の絞り。"""
    s, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n + n % 2 + 1), indexing="ij")
    c = np.abs(2*v - 1)
    U = (u0 + notch*c) + s*((u1 - tip*c) - (u0 + notch*c))
    A = (a0 + a1)/2 + (a1 - a0)*(v - .5)*(1 - taper*s)
    P = t.at(U, A, 0)
    r, _, a, b = t.frame(U.ravel())
    q = np.radians(A.ravel())[:, None]
    nrm = unit(a*np.cos(q)/r[:, 3:4] + b*np.sin(q)/r[:, 4:5]).reshape(P.shape)
    lift = (off + flare*s**2)[..., None]
    lo, hi = P + nrm*lift, P + nrm*(lift + th)
    m, w = P.shape[:2]
    V = list(lo.reshape(-1, 3)) + list(hi.reshape(-1, 3))
    k = m*w
    F = []
    for i in range(m - 1):
        for j in range(w - 1):
            e = (i*w + j, i*w + j + 1, (i+1)*w + j + 1, (i+1)*w + j)
            F += [e, tuple(z + k for z in e[::-1])]
    rim = [j for j in range(w)] + [i*w + w - 1 for i in range(1, m)] + [(m-1)*w + j for j in range(w-2, -1, -1)] + [i*w for i in range(m-2, 0, -1)]
    F += [(x, y, y + k, x + k) for x, y in zip(rim, rim[1:] + rim[:1])]
    for o in both("Plate", (V, F), mat, sides):
        modifier(o, "BEVEL", width=min(.003, th*.3), segments=2, limit_method="ANGLE", angle_limit=math.radians(50))
        modifier(o, "WEIGHTED_NORMAL", keep_sharp=True)


def rod(p, q, r, mat, sides=(1, -1), m=20):
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = unit(q - p)
    a = unit(np.cross(d, [0, 0, 1] if abs(d[2]) < .9 else [1, 0, 0]))
    b = np.cross(d, a)
    ph = np.arange(m)*2*math.pi/m
    ring = lambda c, s: c + s*(np.cos(ph)[:, None]*a + np.sin(ph)[:, None]*b)
    e = d*min(r*.18, .005)
    for o in both("Rod", loft([ring(p, r*.88), ring(p + e, r), ring(q - e, r), ring(q, r*.88)]), mat, sides):
        o.data.set_sharp_from_angle(angle=math.radians(40))


def hinge(c, r, w, sides=(1, -1)):
    c = np.array(c)
    rod(c - [w, 0, 0], c + [w, 0, 0], r, "gun", sides)
    rod(c + [w - .002, 0, 0], c + [w + .005, 0, 0], r*.62, "ivory", sides)
    rod(c + [w + .004, 0, 0], c + [w + .007, 0, 0], r*.32, "glow", sides)


def arm_armor(arm, sides):
    grip = arm is GRIP_ARM
    # 肩: 毛房のように 3 枚重ねたとがった板
    plate(arm, .28, .47, -78, 78, "steel", off=.020, th=.012, tip=.09, taper=.25, flare=.018, sides=sides)
    plate(arm, .17, .38, -86, 86, "gun", off=.034, th=.013, tip=.10, taper=.25, flare=.024, sides=sides)
    plate(arm, .04, .27, -92, 92, "ivory", off=.046, th=.014, tip=.10, taper=.20, flare=.026, sides=sides)
    plate(arm, .10, .21, -5, 5, "glow", off=.066, th=.003, tip=.02, flare=.008, sides=sides)
    # 腕
    hinge((.438, .066, 1.14), .046, .064, sides)
    plate(arm, .55, .88, -105, 105, "steel", off=.014, th=.013, notch=.04, tip=.05, n=18, sides=sides)
    plate(arm, .66, .95, -58, 58, "ivory", off=.029, th=.012, notch=.09, tip=-.05, n=16, sides=sides)
    plate(arm, .70, .87, -5, 5, "glow", off=.0415, th=.003, notch=.02, tip=.02, sides=sides)
    plate(arm, .60, .84, 120, 240, "gun", off=.010, th=.010, sides=sides)
    # 前腕の刃 (肘の毛のとがりを踏襲)
    for u, L in ((.60, .115), (.68, .095), (.76, .075)):
        b0, b1 = arm.at(u, -90, .018), arm.at(u + .07, -90, .016)
        t = b0 + [.012, L*.75, .075*L/.115]
        if grip:
            _, d, _, b = arm.frame([u])
            t = b0 - b[0]*L*.6 - d[0]*L*.7
        h = np.array([.007, 0, 0])
        both("Fin", ([b0-h, b0+h, b1+h, b1-h, t], [(0, 1, 2, 3), (0, 4, 1), (1, 4, 2), (2, 4, 3), (3, 4, 0)]), "blade", sides, smooth=False)
    # 手の甲・指の節
    x, y = SPEAR
    both("HandPlate", ellipsoid((x + .058, y + .045, 1.115) if grip else (.537, -.055, .812), (.030, .058, .050)), "ivory", sides)
    for dy, z in zip((-.042, -.014, .014, .040), (1.157, 1.127, 1.097, 1.069)):
        both("Knuckle", ellipsoid((x + .044, y - .022, z) if grip else (.547, -.060 + dy, .752), (.014, .017, .0125) if grip else (.013, .0125, .019), 12, 8), "steel", sides)


SPEAR_PARTS = []


def spear(W=np.array([-.84, .54]), D=np.array([.54, .84])):
    """機械の槍。刃は人狼の爪、左右の牙は狼の耳の形。局所座標は (幅, 厚み, 高さ)。"""
    # W, D: 刃の幅と厚みの向き。既定は設定画の斜め前から刃の面が見える向き

    def put(rows, mat, m=None):
        """rows: (高さ, 中心, 半幅, 半厚)。m=None はひし形断面の刃、数値は m 角柱"""
        n = m or 4
        a = np.arange(n)*2*math.pi/n + (math.pi/n if m else 0)
        rings = []
        for z, c, w, t in rows:
            w_, t_ = c + w*np.cos(a), t*np.sin(a)
            xy = SPEAR + w_[:, None]*W + t_[:, None]*D
            rings.append(np.column_stack([xy, np.full(n, z)]))
        for o in both("Spear", loft(rings), mat, (-1,), smooth=False):
            modifier(o, "BEVEL", width=.0015, segments=2, limit_method="ANGLE", angle_limit=math.radians(25))
            SPEAR_PARTS.append(o)

    def rod_z(z0, z1, r, mat, m=12, r1=None):
        put([(z0, 0, r, r), (z1, 0, r1 or r, r1 or r)], mat, m)

    # 柄: 継ぎ目ごとに発光する輪。握りは滑り止めの溝付き
    rod_z(.10, 1.62, .0165, "gun")
    rod_z(.96, 1.27, .0195, "joint")
    for z in np.arange(.97, 1.27, .022):
        rod_z(z, z + .009, .0215, "gun")
    for z in (.40, .68, .93, 1.29, 1.45):
        rod_z(z - .022, z + .022, .025, "ivory" if z in (.93, 1.29) else "steel", 8)
        rod_z(z - .004, z + .004, .0265, "glow", 8)
    # 石突き: 噴射口つきの重り
    put([(.02, 0, .001, .001), (.10, 0, .020, .020)], "blade", 6)
    put([(.09, 0, .022, .022), (.12, 0, .034, .034), (.22, 0, .034, .034), (.27, 0, .020, .020)], "gun", 8)
    rod_z(.145, .157, .036, "glow", 8)
    for q in (-1, 1):
        put([(.10, q*.040, .004, .004), (.17, q*.046, .014, .007), (.31, q*.022, .003, .004)], "ivory")
    # 機関部
    put([(1.56, 0, .022, .022), (1.60, 0, .042, .034), (1.76, 0, .046, .036), (1.82, 0, .030, .026)], "gun", 8)
    put([(1.615, 0, .050, .041), (1.655, 0, .052, .042)], "ivory", 8)
    put([(1.665, 0, .049, .040), (1.677, 0, .049, .040)], "glow", 8)
    put([(1.69, 0, .053, .043), (1.735, 0, .055, .044)], "steel", 8)
    for q in (-1, 1):
        # 耳形の牙、下向きの返し、油圧シリンダー
        put([(1.70, q*.052, .014, .012), (1.78, q*.082, .026, .014), (1.87, q*.106, .020, .010), (1.975, q*.112, .001, .001)], "ivory")
        put([(1.75, q*.078, .008, .0165), (1.80, q*.090, .010, .0175), (1.87, q*.106, .006, .0130)], "glow")
        put([(1.75, q*.060, .012, .010), (1.67, q*.088, .017, .009), (1.565, q*.108, .001, .001)], "steel")
        put([(1.49, q*.034, .008, .008), (1.60, q*.040, .008, .008)], "blade", 10)
        put([(1.45, q*.032, .011, .011), (1.53, q*.036, .011, .011)], "gun", 10)
    # 刃: 中央に発光する溝
    put([(1.79, 0, .030, .016), (1.85, 0, .058, .018), (1.93, 0, .050, .016), (2.12, 0, .040, .013), (2.32, 0, .001, .001)], "blade")
    put([(1.83, 0, .004, .021), (1.88, 0, .011, .0195), (2.10, 0, .007, .0155), (2.19, 0, .001, .009)], "glow")


def armor():
    one = (1,)
    # 胸: 狼の胸の「クリーム / グレーの V 帯 / クリーム」を板の重なりにする
    plate(TORSO, .32, .56, 20, 86, "steel", off=.040, th=.016, tip=.05, taper=.12)
    plate(TORSO, .47, .64, 22, 86, "ivory", off=.026, th=.014, tip=.04, taper=.15)
    # 胸の炉心
    c = TORSO.at(.475, 90, .052)
    rod(c + [0, .03, 0], c + [0, -.014, 0], .040, "gun", one)
    rod(c + [0, 0, 0], c + [0, -.019, 0], .029, "glow", one)
    rod(c + [0, 0, 0], c + [0, -.022, 0], .012, "ivory", one)
    # 腹の分割装甲
    for i, u in enumerate((.63, .69, .75)):
        plate(TORSO, u, u + .065, 58 + i*2, 122 - i*2, "ivory", off=.012, th=.012, tip=.012, sides=one)
        plate(TORSO, u, u + .058, 2, 52, "gun", off=.007, th=.010)
    # 脇腹・腰
    plate(TORSO, .44, .60, -42, 14, "gun", off=.020, th=.013, tip=.04)
    plate(TORSO, .82, 1.02, 62, 118, "steel", off=.022, th=.014, tip=.08, taper=.35, sides=one)
    plate(TORSO, .81, .845, -88, 268, "gun", off=.014, th=.016, sides=one, n=40)
    plate(LEG, .02, .30, -48, 62, "steel", off=.022, th=.013, tip=.07, taper=.25, flare=.012)
    plate(LEG, .055, .17, -3, 17, "glow", off=.040, th=.003, tip=.03)
    # 背中: 背の黒い帯と、たてがみを模した背びれ
    plate(TORSO, .30, .62, -84, -40, "gun", off=.036, th=.014, tip=.05, taper=.25)
    for i, u in enumerate(np.linspace(.32, .78, 7)):
        plate(TORSO, u, u + .072, -108, -72, "steel", off=.040 - .018*(i/6), th=.014, tip=.03, sides=one, flare=.016)
        p = TORSO.at(u + .015, -90, .058 - .018*(i/6))
        rod(p - [.017, 0, 0], p + [.017, 0, 0], .005, "glow", one)
    arm_armor(ARM, (1,))
    arm_armor(GRIP_ARM if POSED else ARM, (-1,))
    if POSED:
        spear()
    # 脚
    plate(LEG, .36, .475, 35, 145, "ivory", off=.024, th=.014, tip=.035, notch=.03, n=16)
    hinge((.162, -.075, .545), .046, .078)
    plate(LEG, .47, .72, 25, 155, "ivory", off=.013, th=.014, notch=.03, tip=.06, taper=.15, n=16)
    plate(LEG, .52, .66, 84, 96, "glow", off=.0275, th=.003, tip=.02, notch=.01)
    plate(LEG, .46, .68, -62, 20, "steel", off=.011, th=.012, tip=.05)
    rod((.168, .055, .485), (.170, .130, .335), .011, "blade")
    rod((.168, .048, .500), (.169, .092, .412), .018, "gun")
    hinge((.171, .088, .275), .036, .054)
    plate(LEG, .78, 1.0, 5, 175, "ivory", off=.012, th=.013, notch=.03, tip=-.03, n=16)
    plate(LEG, .80, .97, -140, -40, "steel", off=.010, th=.011, tip=.04)
    plate(LEG, .60, .70, -125, -55, "gun", off=.010, th=.011, tip=.03)
    both("FootShell", ellipsoid((.180, -.022, .062), (.060, .078, .040)), "ivory")
    for k, dx in enumerate((-.045, -.015, .015, .045)):
        both("ToeCap", ellipsoid((.181 + dx, -.100 - .012*(abs(dx) < .03), .042), (.0175, .034, .028), 14, 9), "steel")
    # 尾: 毛色と同じ 黒→グレー→クリーム の節
    seg = np.linspace(.10, .97, 9)
    add_obj("TailCore", *tube_mesh(TAIL, 40, 20, 0, .97, -.030), "joint")
    for i in range(8):
        u, w = seg[i], seg[i+1] - seg[i]
        mat = "gun" if i < 4 else "steel" if i < 6 else "ivory"
        for a in (90, 210, 330):
            plate(TAIL, u, u + w*1.12, a - 58, a + 58, mat, off=.002, th=.011, tip=.055, taper=.05, flare=.014, sides=one, n=10)
        if i:
            add_obj("TailRing", *tube_mesh(TAIL, 4, 28, u - .010, u + .006, -.006), "glow")
    # 首元の襟 (たてがみはこの上にかぶさる)
    plate(TORSO, .22, .30, -60, 60, "gun", off=.030, th=.012)


# ------------------------------------------------------------- 描画
def composite(path):
    import OpenImageIO as oiio
    return oiio.ImageBuf(path).get_pixels(oiio.FLOAT)


def setup():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    wd = bpy.data.worlds.new("W")
    sc.world = wd
    bg = wd.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (1, 1, 1, 1)
    bg.inputs[1].default_value = .62
    for e, rot in ((1.35, (50, 0, 35)), (.55, (65, 0, 100)), (.7, (55, 0, 200))):
        l = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
        l.data.energy, l.data.angle = e, .3
        l.rotation_euler = [math.radians(q) for q in rot]
        sc.collection.objects.link(l)


def shoot(name, loc, target, res, ortho=None, lens=85, shift=0.):
    d = bpy.data.cameras.new(name)
    o = bpy.data.objects.new(name, d)
    sc = bpy.context.scene
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        d.type, d.ortho_scale = "ORTHO", ortho
    else:
        d.lens = lens
    d.shift_y = shift
    sc.camera = o
    k = .5 if DRAFT else 1
    sc.render.resolution_x, sc.render.resolution_y = int(res[0]*k), int(res[1]*k)
    sc.render.filepath = os.path.join(OUT, "render", name + ".png")
    bpy.ops.render.render(write_still=True)


def shoot_spear():
    """槍だけを、穂先を右にした横向きで描く"""
    d = bpy.data.cameras.new("spear")
    o = bpy.data.objects.new("spear", d)
    sc = bpy.context.scene
    sc.collection.objects.link(o)
    z = Vector((.54, -.84, 0)).normalized()
    x = Vector((0, 0, 1))
    m = Matrix((x, z.cross(x), z)).transposed().to_4x4()
    m.translation = Vector((-SPEAR[0], SPEAR[1], 1.17)) + z*5
    o.matrix_world = m
    d.type, d.ortho_scale = "ORTHO", 2.36
    sc.camera = o
    sc.render.resolution_x, sc.render.resolution_y = 2400, 340
    sc.render.filepath = os.path.join(OUT, "render", "cyborg_spear.png")
    bpy.ops.render.render(write_still=True)


def main():
    os.makedirs(os.path.join(OUT, "render"), exist_ok=True)
    for kind in ("werewolf", "cyborg"):
        if any(a in ("werewolf", "cyborg") for a in ARGS) and kind not in ARGS:
            continue
        clean_scene()
        cy = kind == "cyborg"
        build_body(cy)
        extremities(cy)
        wolf_head(cy)
        if cy:
            armor()
        setup()
        # 縦の範囲: 人狼 -0.05〜2.05 m、サイボーグは槍を含めて -0.075〜2.475 m
        H, zc, res = (2.55, 1.2, (1580, 2430)) if cy else (2.10, 1.0, (1300, 2000))
        shoot(f"{kind}_front", (0, -8, zc), (0, 0, zc), res, H)
        shoot(f"{kind}_side", (8, .08, zc), (0, .08, zc), res, H)
        shoot(f"{kind}_back", (0, 8, zc), (0, 0, zc), res, H)
        hero = ((1500, 2500), 98*2100/2500, .08) if cy else ((1500, 2100), 98, 0)
        shoot(f"{kind}_hero", (3.3, -5.2, 1.45), (.02, .03, .97), hero[0], lens=hero[1], shift=hero[2])
        for o in SPEAR_PARTS if cy else ():      # 顔のアップでは端に切れて写るので隠す
            o.hide_render = True
        shoot(f"{kind}_head", (1.5, -2.9, 1.80), (.03, -.02, 1.60), (1400, 1200), lens=110)
        if cy:
            for o in bpy.context.scene.objects:
                o.hide_render = o.type == "MESH" and o not in SPEAR_PARTS
            shoot_spear()
        print("TRIS", kind, sum(len(q.loop_triangles) or len(q.polygons)*2 for q in bpy.data.meshes))


if __name__ == "__main__":
    main()
