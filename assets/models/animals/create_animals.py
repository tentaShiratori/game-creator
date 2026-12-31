"""コンセプトの立体ラフから、ゲーム用の動物モデルを作る。

  blender -b --factory-startup --python assets/models/animals/create_animals.py -- fox deer ...

名前を省くと全種。--draft でテクスチャ 1024、--no-render でプレビュー省略。
形と毛色は ../concepts/creatures.py が元。ここでは軽いメッシュ、テクスチャ、骨、動き、書き出しを受け持つ。
"""

from __future__ import annotations

import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "concepts"))
sys.dont_write_bytecode = True
import creatures  # noqa: E402
import sculpt  # noqa: E402
from sculpt import col, unit, vnoise  # noqa: E402

FPS = 30
BODY_TRIS = 10500
FUR_TRIS = 8000
SWATCH = 0.125                 # テクスチャ下端の、部品用の色見本の高さ

# 胴の骨の通り道: 腰の後ろ, 腰, 背, 胸, 首の付け根, 首の中, 頭の付け根, 鼻先
SPINE = {
    "fox": [(.27, .40), (.12, .39), (-.06, .385), (-.21, .41), (-.27, .47), (-.335, .56), (-.56, .55)],
    "deer": [(.48, 1.04), (.22, 1.0), (-.10, .98), (-.38, 1.04), (-.52, 1.21), (-.68, 1.47), (-.97, 1.43)],
    "bear": [(.60, .86), (.25, .84), (-.12, .84), (-.45, .92), (-.62, .99), (-.80, 1.04), (-1.25, 1.0)],
    "rabbit": [(.13, .135), (.08, .135), (0, .13), (-.07, .135), (-.095, .165), (-.125, .21), (-.225, .225)],
    "boar": [(.46, .56), (.20, .55), (-.08, .58), (-.36, .62), (-.46, .60), (-.58, .575), (-.96, .43)],
    "tiger": [(.62, .78), (.28, .75), (-.12, .76), (-.46, .82), (-.60, .90), (-.76, .99), (-1.07, .99)],
    "owl": [(.04, .17), (.02, .25), (0, .33), (-.01, .42), (-.015, .45), (-.02, .48), (-.03, .61)],
    "croc": [(.55, .30), (.25, .30), (-.15, .30), (-.50, .31), (-.65, .32), (-.82, .34), (-1.48, .34)],
}
TAIL = {
    "fox": [(0, .27, .41), (0, .40, .37), (0, .56, .29), (0, .70, .25), (0, .80, .27)],
    "deer": [(0, .53, 1.08), (0, .60, .97), (0, .615, .90)],
    "bear": [(0, .74, .92), (0, .86, .92)],
    "rabbit": [(0, .145, .15), (0, .19, .16)],
    "boar": [(0, .51, .60), (0, .57, .55), (.02, .60, .46), (.02, .61, .40)],
    "tiger": [(0, .62, .80), (0, .80, .66), (0, .96, .42), (0, 1.12, .32), (0, 1.27, .40), (0, 1.31, .50)],
    "owl": [(0, .09, .19), (0, .135, .04)],
    "croc": [(0, .55, .30), (0, .90, .24), (0, 1.32, .15), (.10, 1.72, .09), (.28, 2.0, .05)],
}
LEGS = {                       # 自動で決められない脚だけ手で指定。(前後, 点, 左右のずれ)
    "rabbit": [("F", [(.040, -.07, .12), (.040, -.060, .075), (.040, -.105, .022), (.040, -.145, .012)], -.03),
               ("H", [(.055, .10, .12), (.066, .02, .075), (.066, .105, .022), (.066, -.03, .015)], 0)],
    "owl": [("H", [(.052, 0, .17), (.052, -.03, .10), (.052, 0, .03), (.052, -.09, .015)], 0)],
    "croc": [("F", [(.17, -.42, .29), (.33, -.38, .19), (.35, -.47, .06), (.36, -.66, .02)], -.10),
             ("H", [(.17, .42, .29), (.35, .36, .20), (.35, .50, .06), (.36, .32, .02)], .12)],
}
# 歩き: 周期コマ, 歩幅, 接地の割合, 位相(左後,左前,右後,右前), 足上げ, 腰を下げる量, 足首のロール
LATERAL, TROT = (0, .25, .5, .75), (0, .5, .5, 0)
GAIT = {
    "fox": (26, .18, .60, LATERAL, .045, .017, .42), "deer": (34, .46, .62, LATERAL, .11, .046, .42),
    "bear": (40, .34, .66, LATERAL, .09, .042, .34), "rabbit": (24, .080, .42, (0, .68, 0, .71), .030, .008, .0),
    "boar": (26, .22, .60, LATERAL, .055, .020, .36), "tiger": (36, .36, .64, LATERAL, .09, .046, .42),
    "owl": (24, .065, .60, (0, 0, .5, .5), .025, .004, .0), "croc": (40, .20, .62, TROT, .05, .0, .0),
}
VIEW = {"fox": (50, 12), "deer": (50, 9), "bear": (47, 11), "rabbit": (50, 13), "boar": (52, 11), "tiger": (50, 11), "owl": (33, 8), "croc": (40, 20)}


class GameCreature(sculpt.Creature):
    """部品を少ないポリゴンで作る版。"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.dome = (14, 8)

    def tube(self, pts, c, m=False, n=6, seg=8, tip=None, line=True, flat=False, s=1.0):
        big = max(p[3] for p in pts)
        if big < 0.0022 * self.size:
            n, seg = min(n, 2), 3 if n > 1 else 4
        else:
            n, seg = min(n, 3 if line else 2), min(seg, 6 if line else 5)
        super().tube(pts, c, m, n, seg, tip, line, flat, s)

    def _both(self, V, F, C, N, line, flat, m):
        """左右を別々の島として持つ（骨への割り当てのため）。"""
        super()._both(V, F, C, N, line, flat, m)

    def ear(self, base, tip, w, *a, **k):
        base, tip = np.array(base, float), np.array(tip, float)
        super().ear(base - (tip - base) * .10, tip, w, *a, **k)     # 付け根を頭に少し埋める

    def color_at(self, P, N, best=None):
        D = np.stack([np.abs(self._dist(k, d, P)) for k, d, *_ in self.prims])
        W = np.exp(-(D - D.min(0)) / (0.004 * self.size))
        C = (W.T @ np.array([p[2] for p in self.prims])) / W.sum(0)[:, None]
        for fn, c in self.paints:
            a = np.clip(np.asarray(fn(P, N), float), 0, 1)[:, None]
            C = C * (1 - a) + c * a
        return C


def simplify(V, F, tris):
    me = bpy.data.meshes.new("hi")
    me.from_pydata(V.tolist(), [], F.tolist())
    ob = bpy.data.objects.new("hi", me)
    bpy.context.scene.collection.objects.link(ob)
    m = ob.modifiers.new("d", "DECIMATE")
    m.ratio = min(1.0, tris / len(F))
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    q = bpy.data.meshes.new_from_object(ev)
    bpy.data.objects.remove(ob)
    q.calc_loop_triangles()
    v = np.zeros(len(q.vertices) * 3)
    q.vertices.foreach_get("co", v)
    f = np.zeros(len(q.loop_triangles) * 3, int)
    q.loop_triangles.foreach_get("vertices", f)
    return v.reshape(-1, 3), f.reshape(-1, 3)


def plant(c, V, C, N):
    """毛房。上限に収まるまで間隔を広げる。戻り値: 房ごとの (頂点, 面, 法線, 根元色, 根元, 毛先側の割合)"""
    grow = 1.0
    while True:
        rng = np.random.default_rng(11)
        out, tris = [], 0
        for mask, gap, length, width, flow, lift, colr, blunt, var in c.furs:
            idx = np.flatnonzero(mask(V, N) > 0.5)
            rng.shuffle(idx)
            g, cells = gap * grow, {}
            for i in idx:
                k = tuple(np.floor(V[i] / g).astype(int))
                near = [j for a in (-1, 0, 1) for b in (-1, 0, 1) for e in (-1, 0, 1) for j in cells.get((k[0] + a, k[1] + b, k[2] + e), ())]
                if near and (np.linalg.norm(V[near] - V[i], axis=1) < g).any():
                    continue
                cells.setdefault(k, []).append(i)
                p, n = V[i], N[i]
                fl = np.array(flow(p) if callable(flow) else flow, float) + rng.normal(0, .11, 3)
                t = unit(fl - n * (fl @ n))
                s = np.cross(n, t)
                L, w = length * rng.uniform(.8, 1.2) * grow ** .5, width * rng.uniform(.9, 1.15) * grow
                rows = ((-.18, .75), (.42, 1.0), (.80, .72)) if blunt else ((-.18, .8), (.45, .88))
                vv, nn, uu = [], [], []
                for u, q in rows:
                    o = p + t * u * L + n * (lift * L * max(u, 0) * (1 - .35 * u) - (.12 * w if u < 0 else 0))
                    for x, y in ((-1, 0), (0, .36), (1, 0)):
                        vv.append(o + s * x * w * q / 2 + n * y * w * q / 2)
                        nn.append(unit(n + s * x * .22 - t * lift * .6))
                        uu.append(max(u, 0))
                vv.append(p + t * L + n * lift * L * .62)
                nn.append(n)
                uu.append(1)
                R = len(rows)
                f = []
                for r in range(R - 1):
                    a = r * 3
                    f += [(a, a + 1, a + 4), (a, a + 4, a + 3), (a + 1, a + 2, a + 5), (a + 1, a + 5, a + 4), (a + 2, a, a + 3), (a + 2, a + 3, a + 5)]
                a = (R - 1) * 3
                f += [(a, a + 1, a + 3), (a + 1, a + 2, a + 3), (a + 2, a, a + 3)]
                base = (C[i] if colr is None else col(colr)) * rng.uniform(1 - var, 1 + var)
                # 裏面は頂点を分ける（表と共有すると法線が混ざって白く光る）
                under = {r * 6 + j for r in range(R - 1) for j in (4, 5)} | {(R - 1) * 6 + 2}
                k0 = len(vv)
                f = [tuple(q + k0 for q in tri) if j in under else tri for j, tri in enumerate(f)]
                vv, uu, nn = vv * 2, uu * 2, nn + [unit(t - n * .35)] * k0
                f = np.array(f)
                ids, f = np.unique(f, return_inverse=True)
                out.append((np.array(vv)[ids], f.reshape(-1, 3), np.array(nn)[ids], base, p, np.array(uu)[ids], n))
                tris += len(f)
        if tris <= FUR_TRIS:
            # 面の向き: 上の稜線側が外を向くように
            for v, f, *_, n in out:
                q = np.cross(v[f[0][1]] - v[f[0][0]], v[f[0][2]] - v[f[0][0]])
                if q @ n < 0:
                    f[:] = f[:, ::-1].copy()
            return out, tris, grow
        grow *= max(1.03, (tris / FUR_TRIS) ** .4)


class Palette:
    """部品の色見本。1 マスが c0→c1 のグラデーション。
    遠くや斜めから見て縮小されても隣の色が混ざらないよう、マスを大きくして中央だけを使う。"""
    ROW, COLS = 60, 16

    def __init__(self, size):
        self.size, self.strips = size, []
        self.row = max(4, self.ROW * size // 2048)

    def slot(self, c0, c1, tol=0.0):
        for i, (a, b) in enumerate(self.strips):
            if np.abs(a - c0).max() <= max(tol, 1e-3) and np.abs(b - c1).max() <= max(tol, 1e-3):
                return i
        self.strips.append((np.array(c0), np.array(c1)))
        return len(self.strips) - 1

    def uv(self, i, t):
        w = 1 / self.COLS
        x = (i % self.COLS + .30 + .40 * np.clip(t, 0, 1)) * w
        y = (i // self.COLS + .5) * self.row / self.size
        assert (i // self.COLS + 1) * self.row / self.size <= SWATCH, "色見本があふれた"
        return np.stack([x, np.full_like(x, y)], -1)

    def draw(self, img):
        W = self.size // self.COLS
        t = np.clip((np.arange(W) / W - .30) / .40, 0, 1)[:, None]
        for i, (a, b) in enumerate(self.strips):
            y, x = i // self.COLS * self.row, i % self.COLS * W
            img[y:y + self.row, x:x + W] = a * (1 - t) + b * t


def bake(c, V, F, N, uv, size):
    """体の色を、テクスチャの各点の 3D 位置から直接計算する。"""
    img = np.zeros((size, size, 3), np.float32)
    P = np.zeros((size, size, 3), np.float32)
    Q = np.zeros((size, size, 3), np.float32)
    done = np.zeros((size, size), bool)
    T = uv * size - .5
    for k in range(len(F)):
        a, b, d = T[k]
        det = (b[0] - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-9:
            continue
        lo = np.maximum(np.floor(T[k].min(0)).astype(int) - 1, 0)
        hi = np.minimum(np.ceil(T[k].max(0)).astype(int) + 2, size)
        x, y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
        w1 = ((x - a[0]) * (d[1] - a[1]) - (d[0] - a[0]) * (y - a[1])) / det
        w2 = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / det
        e = 1.2 / math.sqrt(abs(det))
        m = (w1 >= -e) & (w2 >= -e) & (w1 + w2 <= 1 + e)
        strict = (w1 >= 0) & (w2 >= 0) & (w1 + w2 <= 1)
        yy, xx = y[m], x[m]
        ok = strict[m] | ~done[yy, xx]
        yy, xx = yy[ok], xx[ok]
        q = np.stack([1 - w1[m][ok] - w2[m][ok], w1[m][ok], w2[m][ok]], -1)
        P[yy, xx], Q[yy, xx] = q @ V[F[k]], q @ N[F[k]]
        done[yy, xx] = True
    yy, xx = np.nonzero(done)
    pts, nrm = P[yy, xx].astype(float), unit(Q[yy, xx].astype(float))

    def work(s):
        p, n = pts[s], nrm[s]
        p = p - c.sdf(p)[:, None] * n
        q = c.color_at(p, n)
        z = c.size
        strand = vnoise(p * np.array([1.0, .16, .22]) * 330 / z, 3) * .075 + vnoise(p * np.array([1, .3, .4]) * 90 / z, 5) * .035
        ao = np.ones(len(p))
        for e in (.03, .09):
            ao -= .5 * np.clip(1 - c.sdf(p + n * e * z) / (e * z), 0, 1)
        return q * (1 + strand)[:, None] * (.74 + .26 * np.clip(ao, 0, 1))[:, None] ** np.array([1, 1.04, .92])

    sl = [slice(i, i + 60000) for i in range(0, len(pts), 60000)]
    with ThreadPoolExecutor(4) as ex:
        img[yy, xx] = np.clip(np.concatenate(list(ex.map(work, sl))), 0, 1)
    for _ in range(5):                                   # 島の外へ色を延ばす
        s, n = np.zeros_like(img), np.zeros((size, size), np.float32)
        for ax, d in ((0, 1), (0, -1), (1, 1), (1, -1)):
            r = np.roll(done, d, ax)
            s += np.roll(img, d, ax) * r[..., None]
            n += r
        new = ~done & (n > 0)
        img[new] = s[new] / n[new][:, None]
        done |= new
    img[~done] = img[yy, xx].mean(0)
    return img


# ---------------------------------------------------------------- 骨
def leg_points(name, c):
    """{"FL": [点...], ...}。右側は x を反転し、足先ほど前後にずらす。"""
    out = {}
    for kind, pts, step in LEGS.get(name) or c.legs:
        P = np.array(pts, float)
        out[kind + "L"] = P
        R = P * [-1, 1, 1]
        R[:, 1] += step * np.maximum(0, 1 - R[:, 2] / P[0, 2])
        if kind + "R" == "FR" or kind + "R" == "HR":
            out[kind + "R"] = R
    return out


LEGNAMES = {"F": ("UpperArm", "Forearm", "Hand", "FrontToe"), "H": ("Thigh", "Shin", "Foot", "HindToe")}


def make_armature(name, c, legs):
    data = bpy.data.armatures.new(name.capitalize() + "Armature")
    arm = bpy.data.objects.new(data.name, data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(n, parent, a, b, deform=True):
        e = data.edit_bones.new(n)
        e.head, e.tail = Vector(a), Vector(b)
        e.align_roll(Vector((1, 0, 0)))
        e.parent = data.edit_bones[parent] if parent else None
        e.use_deform = deform

    S = [(0, y, z) for y, z in SPINE[name]]
    bone("Root", None, (0, 0, 0), (0, 0, .15 * c.size), False)
    prev = "Root"
    for i, n in enumerate(("Hips", "Spine", "Chest", "Neck1", "Neck2", "Head")):
        bone(n, prev, S[i], S[i + 1])
        prev = n
    prev = "Hips"
    for i, (a, b) in enumerate(zip(TAIL[name][:-1], TAIL[name][1:])):
        bone(f"Tail{i + 1}", prev, a, b)
        prev = f"Tail{i + 1}"
    for s, sx in (("L", 1), ("R", -1)):
        for a, b in c.ears[:1]:
            bone(f"Ear.{s}", "Head", a * [sx, 1, 1], b * [sx, 1, 1])
        if name == "owl":
            bone(f"Wing.{s}", "Chest", (.095 * sx, .02, .42), (.125 * sx, .05, .16))
    for key, P in legs.items():
        kind, s = key
        if kind == "F":
            top = P[0] + np.array([-P[0][0] * .25, 0, .24 * P[0][2]])
            bone(f"Shoulder.{s}", "Chest", top, P[0])
            prev = f"Shoulder.{s}"
        else:
            prev = "Hips"
        names = LEGNAMES[kind] if len(P) == 5 else (*LEGNAMES[kind][:2], LEGNAMES[kind][3])
        for i, n in enumerate(names):
            bone(f"{n}.{s}", prev, P[i], P[i + 1])
            prev = f"{n}.{s}"
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm


def body_weights(arm, V, F):
    """体は Blender の自動ウェイト。頭は硬く保つ。"""
    me = bpy.data.meshes.new("w")
    me.from_pydata(V.tolist(), [], F.tolist())
    ob = bpy.data.objects.new("w", me)
    bpy.context.scene.collection.objects.link(ob)
    ears = [b for b in arm.data.bones if b.name.startswith("Ear")]
    for b in ears:
        b.use_deform = False
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    for b in ears:
        b.use_deform = True
    names = [b.name for b in arm.data.bones]
    W = np.zeros((len(V), len(names)))
    g = {q.index: names.index(q.name) for q in ob.vertex_groups if q.name in names}
    for v in me.vertices:
        for q in v.groups:
            W[v.index, g[q.group]] = q.weight
    empty = W.sum(1) < 1e-4
    print(f"HEAT_EMPTY={int(empty.sum())}")
    if empty.any():
        full = np.flatnonzero(~empty)
        if len(full) < len(V) * .5:
            raise RuntimeError("自動ウェイトに失敗")
        kd = KDTree(len(full))
        for i in full:
            kd.insert(V[i], i)
        kd.balance()
        for i in np.flatnonzero(empty):
            W[i] = W[kd.find(V[i])[1]]
    W /= W.sum(1, keepdims=True)
    h = names.index("Head")
    a = sculpt.smooth(.30, .75, W[:, h])
    rest = W.copy()
    rest[:, h] = 0
    rs = rest.sum(1, keepdims=True)
    W = np.where(rs > 1e-6, rest / np.maximum(rs, 1e-6) * (1 - a[:, None]), 0)
    W[:, h] = 1 - W.sum(1)
    # なじませる
    E = np.unique(np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)
    deg = np.bincount(E.ravel(), minlength=len(V))[:, None]
    for _ in range(2):
        S = np.zeros_like(W)
        np.add.at(S, E[:, 0], W[E[:, 1]])
        np.add.at(S, E[:, 1], W[E[:, 0]])
        W = W * .5 + S / np.maximum(deg, 1) * .5
    bpy.data.objects.remove(ob)
    return limit(W), names


def limit(W):
    cut = np.sort(W, 1)[:, -4][:, None]
    W = np.where((W >= cut) & (W > .01), W, 0)
    order = np.argsort(-W, 1)[:, 4:]
    np.put_along_axis(W, order, 0, 1)
    return W / W.sum(1, keepdims=True)


# ---------------------------------------------------------------- 動き
def rx(a):
    return Matrix.Rotation(a, 3, "X")


class Poser:
    def __init__(self, arm, legs):
        self.arm, self.legs = arm, legs
        self.rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in arm.data.bones}
        self.order = [b.name for b in arm.data.bones]
        self.last = {}
        self.err, self.worst = 0.0, ""

    def pose(self, frame, rot, hips=(0, 0, 0), feet=None):
        """rot[骨] = [(軸, 角度)...]（世界軸）。feet[脚] = (足首の移動, 足首のロール, つま先の角度, 接地中か)"""
        W, B = {}, {}
        ik = {}
        for key, P in self.legs.items():
            kind, s = key
            names = LEGNAMES[kind] if len(P) == 5 else (*LEGNAMES[kind][:2], LEGNAMES[kind][3])
            for i, n in enumerate(names):
                ik[f"{n}.{s}"] = (key, i)
        goal = {}
        for b in self.order:
            p, M = self.parent[b], self.rest[b]
            base = W[p] @ self.rest[p].inverted() @ M if p else M.copy()
            if b in ik and feet is not None:
                key, i = ik[b]
                P = [Vector(q) for q in self.legs[key]]
                mv, roll, toe, down = feet[key]
                if i == 0:
                    ankle = P[-2] + Vector(mv)
                    T = ankle + rx(roll) @ (P[2] - P[-2]) if len(P) == 5 else ankle
                    H = base.translation
                    l1, l2 = (P[1] - P[0]).length, (P[2] - P[1]).length
                    v = T - H
                    d = v.length
                    lim = (l1 + l2) * .9995
                    if d > lim:
                        if down:
                            self.err = max(self.err, d - lim)
                            self.worst = f"{key}@{frame}"
                        d = lim
                    d = max(d, abs(l1 - l2) * 1.01)
                    e = v.normalized()
                    r0 = (P[2] - P[0]).normalized()
                    bend = (P[1] - P[0]) - r0 * (P[1] - P[0]).dot(r0)
                    bend = r0.rotation_difference(e) @ bend
                    bend = (bend - e * bend.dot(e)).normalized()
                    x = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
                    K = H + e * x + bend * math.sqrt(max(l1 * l1 - x * x, 0))
                    goal[key] = (K - H, H + e * d - K, ankle - (H + e * d), rx(toe))
                rd = P[i + 1] - P[i]
                last = i == len(P) - 2
                R = goal[key][3] if last else rd.rotation_difference(goal[key][i]).to_matrix()
                want = (R @ M.to_3x3()).to_4x4()
                want.translation = base.translation
                q = (base.inverted() @ want).to_quaternion()
            else:
                r = Matrix.Identity(3)
                for ax, a in rot.get(b, ()):
                    r = Matrix.Rotation(a, 3, ax) @ r
                m3 = M.to_3x3()
                q = (m3.inverted() @ r @ m3).to_quaternion()
            loc = M.to_3x3().inverted() @ Vector(hips) if b == "Hips" else Vector()
            B[b] = Matrix.LocRotScale(loc, q, None)
            W[b] = base @ B[b]
            if b in self.last and self.last[b].dot(q) < 0:
                q.negate()
            self.last[b] = q
            pb = self.arm.pose.bones[b]
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            if b == "Hips":
                pb.location = loc
                pb.keyframe_insert("location", frame=frame)


def new_action(arm, name, end):
    arm.animation_data_create()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    act.use_cyclic = act.use_frame_range = True
    act.frame_start, act.frame_end = 1, end
    return act


def tails(ps):
    return [b for b in ps.order if b.startswith("Tail")]


def make_idle(ps, name):
    act = new_action(ps.arm, "Idle", 121)
    ps.last = {}
    tl = tails(ps)
    still = {k: ((0, 0, 0), 0, 0, True) for k in ps.legs}
    for f in range(1, 122, 2):
        t = (f - 1) / 120
        s = lambda k, p=0.0: math.sin(2 * math.pi * (k * t + p))
        br = s(2)                                          # 4 秒で 2 呼吸
        calm = {"owl": 0, "croc": .5}.get(name, 1)
        rot = {"Spine": [("X", .008 * br)], "Chest": [("X", -.014 * br)],
               "Neck1": [("X", .018 * br), ("Z", .05 * s(1) * calm)],
               "Neck2": [("X", .02 * s(1, .2)), ("Z", .06 * s(1, -.05) * calm)],
               "Head": [("X", .03 * s(1, .35)), ("Z", .06 * s(1, -.1) * calm), ("Y", .02 * s(1, .1))]}
        amp = {"fox": .10, "tiger": .13, "croc": .05, "boar": .16, "deer": .12}.get(name, .06)
        for i, b in enumerate(tl):
            rot[b] = [("Z", amp * s(1, -.10 * i)), ("X", 0 if name == "croc" else amp * .35 * s(2, -.08 * i))]
        for q, at in (("L", .30), ("R", .68)):
            k = math.exp(-((t - at) / .018) ** 2) - .7 * math.exp(-((t - at - .045) / .018) ** 2)
            if f"Ear.{q}" in ps.rest:
                rot[f"Ear.{q}"] = [("Z", (.30 if q == "L" else -.30) * k), ("X", .16 * k)]
            if f"Wing.{q}" in ps.rest:
                rot[f"Wing.{q}"] = [("Y", (-1 if q == "L" else 1) * (.03 * (1 + br) / 2 + .10 * k * k))]
        if name == "owl":                                  # ゆっくり首を回し、止まって見る
            sm = sculpt.smooth
            turn = .95 * (sm(.10, .20, t) - sm(.38, .52, t)) - .80 * (sm(.52, .62, t) - sm(.84, .95, t))
            tilt = .22 * (sm(.24, .29, t) - sm(.33, .38, t))
            rot["Neck2"].append(("Z", float(turn) * .35))
            rot["Head"] += [("Y", float(tilt)), ("Z", float(turn) * .65)]
        if name == "rabbit":                               # 鼻をひくつかせる小刻みな動き
            rot["Head"].append(("X", .018 * s(16) * max(0, s(1, .1))))
        ps.pose(f, rot, (0, 0, 0), still)
    return act


def make_walk(ps, name):
    T, S, duty, ph, lift, drop, roll = GAIT[name]
    act = new_action(ps.arm, "Walk", T + 1)
    ps.last = {}
    tl = tails(ps)
    home = {}
    for k in "FH":
        if k + "L" in ps.legs:
            a, b = ps.legs[k + "L"][-2], ps.legs[k + "R"][-2]
            home[k] = (a[1] + b[1]) / 2
    phase = dict(zip(("HL", "FL", "HR", "FR"), ph))
    for f in range(1, T + 2):
        t = (f - 1) / T
        s = lambda k, p=0.0: math.sin(2 * math.pi * (k * t + p))
        feet = {}
        for key, P in ps.legs.items():
            u = (t - phase[key]) % 1.0
            d = duty
            if u < d:
                q = u / d
                y, z, r, toe = -S / 2 + S * q, 0.0, roll * (2 * q - 1), 0.0
            else:
                w = (u - d) / (1 - d)
                m = (1 - d) / d                            # 接地側の速さとつなげる
                h = (2 * w ** 3 - 3 * w ** 2 + 1) + (w ** 3 - 2 * w ** 2 + w) * m * 1 - (-2 * w ** 3 + 3 * w ** 2) + (w ** 3 - w ** 2) * m * 1
                y, z = S / 2 * h, lift * math.sin(math.pi * w) ** 1.3
                r = roll * (1 - 2 * sculpt.smooth(0, 1, w)) + roll * 1.3 * math.sin(math.pi * w)
                toe = min(.45, .5 * lift / np.linalg.norm(P[-1] - P[-2])) * math.sin(math.pi * min(1, w * 1.15)) ** 2 if w < .87 else 0
            if name == "rabbit" and key[0] == "F" and u >= d:      # 前足は浮いている間、だらりと下げる
                toe, z = 1.1 * math.sin(math.pi * w) ** 2, .045 * math.sin(math.pi * w)
            feet[key] = ((0, home[key[0]] - P[-2][1] + y, z), float(r), toe, u < d)
        up, hips = 0.0, (0, 0, -drop)
        L = ps.legs["HL"][0][2]
        rot = {}
        if name == "rabbit":                               # 両足で跳ねる
            air = max(0.0, math.sin(math.pi * min(1, max(0, (t - .34) / .36)))) ** 1.2
            hips = (0, 0, -drop + .040 * air)
            pit = .20 * math.sin(2 * math.pi * (t - .20))
            rot = {"Hips": [("X", -pit * .6)], "Spine": [("X", .10 * s(1, -.05))], "Chest": [("X", -.10 * s(1, -.05))],
                   "Neck1": [("X", pit * .35)], "Neck2": [("X", pit * .25)],
                   "Ear.L": [("X", -.25 * s(1, -.30))], "Ear.R": [("X", -.25 * s(1, -.33))]}
        elif name == "owl":                                # よちよち歩き
            hips = (.010 * s(1, -.05), 0, -drop + .004 * s(2, .2))
            rot = {"Hips": [("Y", .10 * s(1, -.05))], "Spine": [("Y", -.05 * s(1, -.05))], "Chest": [("X", .05)],
                   "Neck1": [("Y", -.04 * s(1, -.05)), ("X", .04 * s(2))], "Head": [("X", -.05 - .04 * s(2))],
                   "Wing.L": [("Y", -.10 - .06 * s(1))], "Wing.R": [("Y", .10 - .06 * s(1))]}
        elif name == "croc":                               # 胴を左右にくねらせる
            rot = {"Hips": [("Z", .10 * s(1, .05))], "Spine": [("Z", -.10 * s(1, .05))], "Chest": [("Z", -.10 * s(1, .05))],
                   "Neck1": [("Z", .06 * s(1))], "Neck2": [("Z", .05 * s(1))]}
        else:
            hips = (0, 0, -drop + .010 * L * s(2, .12))
            rot = {"Hips": [("Z", .035 * s(1)), ("Y", .025 * s(1, .05))], "Spine": [("Z", -.04 * s(1))],
                   "Chest": [("Z", -.03 * s(1)), ("Y", -.03 * s(1, .05))],
                   "Neck1": [("X", .035 * s(2, .10)), ("Z", .02 * s(1))], "Neck2": [("X", -.015 * s(2, .10))],
                   "Head": [("X", -.03 * s(2, .06)), ("Z", .015 * s(1))]}
            for q in "LR":                                 # 肩甲骨は足に付いて前後する
                rot[f"Shoulder.{q}"] = [("X", .9 * feet["F" + q][0][1] / ps.legs["F" + q][0][2]
                                         - .9 * (home["F"] - ps.legs["F" + q][-2][1]) / ps.legs["F" + q][0][2])]
                e = .05 if q == "L" else -.05
                if f"Ear.{q}" in ps.rest:
                    rot[f"Ear.{q}"] = [("X", .05 * s(2, .3)), ("Z", e * s(1))]
        amp = {"croc": .20, "fox": .11, "tiger": .12, "boar": .18}.get(name, .07)
        for i, b in enumerate(tl):
            rot[b] = [("Z", amp * s(1, .05 - .14 * i)), ("X", 0 if name == "croc" else amp * .3 * s(2, -.10 * i))]
        ps.pose(f, rot, hips, feet)
    return act, S / (duty * T / FPS)


# ---------------------------------------------------------------- 組み立て
def build(name, size):
    creatures.Creature = GameCreature
    c = dict(creatures.ANIMALS)[name]()[0]
    HV, HF, HC, HN = c._body()
    V, F = simplify(HV, HF, BODY_TRIS)
    N = c.grad(V)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    if np.einsum("ij,ij->i", fn, N[F[:, 0]]).mean() < 0:
        F = F[:, ::-1]

    legs = leg_points(name, c)
    arm = make_armature(name, c, legs)
    W, names = body_weights(arm, V, F)
    head = names.index("Head")
    if name == "rabbit":                                   # 丸い腰まわりは体側に残し、跳ねても地面へ回り込ませない
        for s in "LR":
            q = W[:, names.index(f"Thigh.{s}")]
            W[:, names.index("Hips")] += q * .7
            W[:, names.index(f"Thigh.{s}")] = q * .3
    for key, P in legs.items():                            # 足裏はつま先の骨に固定し、足首が回っても地面に残す
        a, b = P[-2], P[-1]
        L2 = np.linalg.norm(b - a)
        q = a + np.clip((V - a) @ (b - a) / L2 ** 2, 0, 1)[:, None] * (b - a)
        k = sculpt.smooth(2.3 * a[2], 1.3 * a[2], V[:, 2]) * sculpt.smooth(1.15 * L2, .85 * L2, np.linalg.norm(V - q, axis=1))
        W = W * (1 - k[:, None])
        W[:, names.index(f"{LEGNAMES[key[0]][3]}.{key[1]}")] += k
    W = limit(W)

    # 体の UV
    me = bpy.data.meshes.new("uv")
    me.from_pydata(V.tolist(), [], F.tolist())
    ob = bpy.data.objects.new("uv", me)
    bpy.context.scene.collection.objects.link(ob)
    me.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.004, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.zeros(len(me.loops) * 2)
    me.uv_layers[0].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 3, 2)
    lo, hi = uv.min((0, 1)), uv.max((0, 1))
    uv = (uv - lo) / (hi - lo)
    uv = uv * [.992, 1 - SWATCH - .008] + [.004, SWATCH + .004]
    bpy.data.objects.remove(ob)

    pal = Palette(size)
    AV, AF, AN, AU, AW = [V], [F], [N], [uv], [W]
    off = len(V)
    bvh = BVHTree.FromPolygons(V.tolist(), F.tolist())

    def near(p):
        q, _, i, _ = bvh.find_nearest(Vector(p))
        w = 1 / np.maximum(np.linalg.norm(V[F[i]] - np.array(q), axis=1), 1e-6)
        return limit(((w[:, None] * W[F[i]]).sum(0) / w.sum())[None])[0]

    def add(v, f, n, t, slot, w):
        nonlocal off
        AV.append(v)
        AF.append(np.asarray(f) + off)
        AN.append(n)
        AU.append(pal.uv(slot, t[np.asarray(f).ravel()]).reshape(-1, 3, 2))
        AW.append(w if w.ndim == 2 else np.tile(w, (len(v), 1)))
        off += len(v)

    ear_ids = {s: names.index(f"Ear.{s}") for s in "LR" if f"Ear.{s}" in names}
    for v, f, C, n, line, flat in c.parts:
        used = np.unique(f)
        re = np.full(len(v), -1)
        re[used] = np.arange(len(used))
        v, C, n, f = v[used], C[used], n[used], re[f]
        a = f[:, 0]
        bad = np.linalg.norm(np.cross(v[f[:, 1]] - v[a], v[f[:, 2]] - v[a]), axis=1) < 1e-12
        f = f[~bad]
        c0 = C[np.argmax(np.linalg.norm(C - C.mean(0), axis=1))]
        c1 = C[np.argmax(np.linalg.norm(C - c0, axis=1))]
        d = c1 - c0
        t = np.clip((C - c0) @ d / max(d @ d, 1e-9), 0, 1) if d @ d > 1e-6 else np.full(len(v), .5)
        is_ear = any(len(v) in (56,) and np.linalg.norm(v[:7].mean(0) * [np.sign(v[:, 0].mean()), 1, 1] - b) < np.linalg.norm(e - b) * .4 for b, e in c.ears)
        if is_ear:
            w = np.zeros(len(names))
            w[ear_ids["L" if v[:, 0].mean() > 0 else "R"]] = 1
        else:
            w = near(v[:4].mean(0) if len(v) < 60 else v.mean(0))
            if w[head] > .5:
                w = np.eye(len(names))[head]
            for key, P in legs.items():                    # 爪・ひづめ・足指はつま先の骨に固定
                a, b = P[-2], P[-1]
                m = v.mean(0)
                q = a + (b - a) * np.clip((m - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
                if v[:, 2].max() < max(1.5 * a[2], .05 * c.size) and np.linalg.norm(m - q) < 1.2 * np.linalg.norm(b - a):
                    w = np.eye(len(names))[names.index(f"{LEGNAMES[key[0]][3]}.{key[1]}")]
        add(v, f, n, t, pal.slot(c0, c1), w)
    fur, fur_tris, grow = plant(c, HV, HC, HN)
    for v, f, n, base, root, u, _ in fur:
        q = np.clip(base, 0, .96)
        add(v, f, n, u, pal.slot(q * .87, np.clip(q * 1.05, 0, 1), .022), near(root))

    img = bake(c, V, F, N, uv, size)
    img[:int(size * SWATCH) - 1] = 0
    pal.draw(img)
    image = bpy.data.images.new(name + "_basecolor", size, size, alpha=False)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set(np.concatenate([img, np.ones((size, size, 1), np.float32)], -1).astype(np.float32).ravel())
    out = os.path.join(HERE, name)
    image.filepath_raw = os.path.join(out, name + "_basecolor.png")
    image.file_format = "PNG"
    image.save()
    image.pack()

    mat = bpy.data.materials.new(name.capitalize() + "Fur")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .9
    bsdf.inputs["Specular IOR Level"].default_value = .08
    mat.use_backface_culling = True

    V, F, N, U, W = np.vstack(AV) * 1.0, np.vstack(AF), np.vstack(AN), np.vstack(AU), np.vstack(AW)
    V[:, 2] = np.maximum(V[:, 2], 0)                       # 足裏は平らに接地
    me = bpy.data.meshes.new(name.capitalize())
    me.from_pydata(V.tolist(), [], F.tolist())
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", U.reshape(-1))
    me.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
    me.materials.append(mat)
    me.normals_split_custom_set_from_vertices(unit(N).tolist())
    obj = bpy.data.objects.new(name.capitalize(), me)
    bpy.context.scene.collection.objects.link(obj)
    groups = [obj.vertex_groups.new(name=n) for n in names]
    for i, j in zip(*np.nonzero(W > 0)):
        groups[j].add([int(i)], float(W[i, j]), "REPLACE")
    obj.parent = arm
    obj.modifiers.new("Armature", "ARMATURE").object = arm
    print(f"TRIANGLES={len(F)} FUR={fur_tris} TUFTS={len(fur)} GROW={grow:.2f} STRIPS={len(pal.strips)} VERTS={len(V)} BONES={len(names)}")
    return obj, arm, legs


# ---------------------------------------------------------------- プレビュー
def posed(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.to_mesh()
    a = np.zeros(len(m.vertices) * 3)
    m.vertices.foreach_get("co", a)
    ev.to_mesh_clear()
    return a.reshape(-1, 3)


def use(arm, act, frame):
    ad = arm.animation_data
    ad.action = act
    if act.slots:
        ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(frame)


def previews(name, obj, arm, idle, walk):
    import OpenImageIO as oiio
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 24
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    wd = bpy.data.worlds.new("PreviewWorld")
    sc.world = wd
    wd.use_nodes = True
    wd.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    wd.node_tree.nodes["Background"].inputs[1].default_value = .62
    for nm, e, r in (("KeySun", 1.35, (50, 0, 35)), ("SideSun", .55, (65, 0, 100)), ("BackSun", .7, (55, 0, 200))):
        l = bpy.data.objects.new(nm, bpy.data.lights.new(nm, "SUN"))
        l.data.energy, l.data.angle = e, .3
        l.rotation_euler = [math.radians(q) for q in r]
        sc.collection.objects.link(l)
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    pre = os.path.join(HERE, name, "preview")
    os.makedirs(pre, exist_ok=True)
    tmp = os.path.join(pre, "_tmp.png")

    def shoot(res):
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        a = oiio.ImageBuf(tmp).get_pixels(oiio.FLOAT)
        return a[..., :3] + (1 - a[..., 3:4])

    def save(n, arr):
        b = oiio.ImageBuf(oiio.ImageSpec(arr.shape[1], arr.shape[0], 3, oiio.UINT8))
        b.set_pixels(oiio.ROI(), np.ascontiguousarray(arr, np.float32))
        b.write(os.path.join(pre, n))

    use(arm, idle, 1)
    P = posed(obj)
    az, el = VIEW[name]
    sculpt.aim(cam, P, az, el, (1200, 1080), 1.08)
    save("three_quarter.png", shoot((1200, 1080)))
    sculpt.aim(cam, P, 180 - az, el, (1200, 1080), 1.08)
    save("three_quarter_back.png", shoot((1200, 1080)))
    H = P[(P[:, 1] < SPINE[name][4][0]) & (P[:, 2] > min(SPINE[name][4][1], SPINE[name][6][1]) - .02 * np.ptp(P[:, 1]))]
    if name == "owl":
        H = P[P[:, 2] > .44]
    sculpt.aim(cam, H, 32, 6, (900, 810), 1.1)
    save("head.png", shoot((900, 810)))
    span = max(np.ptp(P[:, 1]), np.ptp(P[:, 2])) * 1.06
    ppm = 700 / span
    tiles = []
    for a in (0, 90, 180):
        w = int((np.ptp(P[:, 1]) if a == 90 else np.ptp(P[:, 0])) * ppm * 1.06) + 30
        h = int(np.ptp(P[:, 2]) * ppm * 1.05) + 10
        sculpt.aim(cam, P, a, 0, (w, h), persp=False, ppm=ppm)
        tiles.append(shoot((w, h)))
    save("turnaround.png", np.concatenate(tiles, 1))
    T = GAIT[name][0]
    tiles = []
    box = np.array([[0, P[:, 1].min(), -.03 * span], [0, P[:, 1].max(), P[:, 2].max() + .03 * span]])
    r = (480, max(160, int(480 * np.ptp(box[:, 2]) / np.ptp(box[:, 1]) / 1.06)) if np.ptp(box[:, 1]) > np.ptp(box[:, 2]) * .8 else 560)
    for i in range(8):
        use(arm, walk, 1 + round(i * T / 8))
        sculpt.aim(cam, box, 90, 0, r, persp=False, ppm=min(r[0] / np.ptp(box[:, 1]), r[1] / np.ptp(box[:, 2])) * .95)
        tiles.append(shoot(r))
    save("walk_frames.png", np.concatenate([np.concatenate(tiles[:4], 1), np.concatenate(tiles[4:], 1)]))
    os.remove(tmp)
    use(arm, idle, 1)


def export(name, obj, arm, idle, walk):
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
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = arm
    p = os.path.join(HERE, name, name)
    bpy.ops.export_scene.gltf(filepath=p + ".glb", export_format="GLB", use_selection=True, export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_yup=True)
    for tr in ad.nla_tracks:
        tr.mute = True
    bpy.ops.export_scene.fbx(filepath=p + ".fbx", use_selection=True, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
                             bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0.0,
                             axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL", mesh_smooth_type="FACE",
                             path_mode="COPY", embed_textures=True)
    use(arm, idle, 1)
    bpy.ops.wm.save_as_mainfile(filepath=p + ".blend")


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    want = [a for a in args if not a.startswith("--")] or [n for n, _ in creatures.ANIMALS]
    for name in want:
        t0 = time.time()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.preferences.filepaths.save_version = 0
        sc = bpy.context.scene
        sc.unit_settings.system = "METRIC"
        sc.render.fps = FPS
        sc.frame_start, sc.frame_end = 1, 121
        os.makedirs(os.path.join(HERE, name), exist_ok=True)
        print("=====", name)
        obj, arm, legs = build(name, 1024 if "--draft" in args else 2048)
        print(f"BUILD {time.time() - t0:.1f}s", flush=True)
        ps = Poser(arm, legs)
        idle = make_idle(ps, name)
        e0, ps.err = ps.err, 0.0
        walk, speed = make_walk(ps, name)
        print(f"IK_ERR idle={e0:.4f} walk={ps.err:.4f} {ps.worst} SPEED={speed:.2f}m/s")
        if "--no-render" not in args:
            previews(name, obj, arm, idle, walk)
        export(name, obj, arm, idle, walk)
        print(f"DONE {name} {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
