"""
三面図をもとに、スタイライズ調の成狼モデルを Blender で生成する。

使い方:
  blender -b --factory-startup --python assets/models/wolf-claude/create_wolf.py
  （-- --no-render でプレビュー描画を省略、--draft でテクスチャを半分の解像度にして試作）

座標の考え方:
  形はすべて三面図のピクセル座標で書く。1点は (x, p, y)。
    x = 体の中心からの横幅(px) / p = 側面図の横位置(px) / y = 画像の縦位置(px, 下向き)
  最後に K (m/px) を掛けて Blender 座標 (Z 上, 前 -Y, 原点は足元) に変換する。
"""

from __future__ import annotations

import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

T_START = time.time()
OUT = os.path.dirname(os.path.abspath(__file__))
PREVIEW = os.path.join(OUT, "preview")
REFERENCE = os.environ.get("WOLF_REFERENCE", os.path.join(os.path.expanduser("~"), "wolf-reference", "wolf_turnaround.jpg"))

K = 0.8 / 366.0        # 肩の高さ(き甲) 366px = 0.8m
P0, GROUND = 705.0, 620.0
FPS = 30
rng = np.random.default_rng(7)


def world(a):
    a = np.asarray(a, float)
    return np.stack([a[..., 0] * K, (a[..., 1] - P0) * K, (GROUND - a[..., 2]) * K], -1)


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def catmull(knots, vals, t):
    """不等間隔に対応した3次エルミート補間。"""
    knots, vals, t = np.asarray(knots, float), np.asarray(vals, float), np.atleast_1d(np.asarray(t, float))
    m = np.gradient(vals, knots, axis=0)
    i = np.clip(np.searchsorted(knots, t, "right") - 1, 0, len(knots) - 2)
    h = (knots[i + 1] - knots[i])
    s = (t - knots[i]) / h
    e = (slice(None),) + (None,) * (vals.ndim - 1)
    s, h = s[e], h[e]
    return ((2 * s**3 - 3 * s**2 + 1) * vals[i] + (s**3 - 2 * s**2 + s) * h * m[i]
            + (-2 * s**3 + 3 * s**2) * vals[i + 1] + (s**3 - s**2) * h * m[i + 1])


# ---------------------------------------------------------------- 形のデータ
# 胴の断面: 上端(p,y) 下端(p,y) と、上から 7/25/50/75/93% の高さでの半幅
TRUNK = np.array([
    (380, 206, 386, 236, 8, 12, 14, 12, 7),       # 0 鼻先
    (386, 198, 393, 242, 11, 17, 20, 19, 11),
    (395, 193, 401, 245, 12, 19, 23, 22, 13),
    (405, 188, 411, 245, 12, 20, 25, 25, 15),
    (414, 180, 418, 243, 12, 20, 26, 27, 16),
    (417, 163, 424, 241, 12, 19, 27, 28, 17),     # 5 額の段差
    (424, 148, 427, 241, 13, 20, 27, 29, 18),
    (436, 135, 438, 240, 21, 32, 37, 36, 21),
    (449, 125, 448, 243, 29, 43, 48, 43, 25),
    (465, 116, 455, 262, 37, 54, 59, 52, 31),
    (482, 113, 460, 293, 42, 60, 65, 58, 34),     # 10
    (500, 115, 466, 322, 42, 59, 64, 60, 37),
    (520, 124, 476, 346, 39, 57, 64, 62, 40),
    (540, 141, 491, 368, 38, 58, 66, 66, 43),
    (560, 163, 508, 387, 38, 59, 70, 73, 47),
    (583, 192, 528, 403, 38, 61, 74, 78, 50),     # 15
    (609, 222, 553, 413, 39, 64, 77, 79, 50),
    (638, 245, 580, 417, 44, 70, 80, 77, 48),
    (665, 254, 612, 417, 44, 69, 77, 73, 45),
    (690, 257, 645, 415, 44, 67, 74, 69, 43),
    (715, 258.5, 678, 402, 44, 65, 70, 65, 40),     # 20
    (738, 258.5, 708, 388, 44, 64, 68, 60, 37),
    (760, 259, 735, 381, 45, 65, 69, 59, 35),
    (782, 260.5, 762, 385, 46, 67, 72, 62, 35),
    (805, 265.5, 790, 391, 45, 67, 74, 64, 36),
    (826, 273.5, 818, 395, 42, 64, 72, 63, 36),     # 25
    (843, 281.5, 842, 393, 37, 58, 66, 59, 35),
    (855, 288.5, 854, 380, 28, 47, 55, 48, 28),
    (867, 296.5, 858, 347, 18, 28, 31, 27, 15),     # 尾の付け根
    (884, 315, 858, 380, 20, 31, 35, 31, 18),
    (902, 344, 865, 422, 21, 34, 38, 34, 20),     # 30
    (921, 386, 882, 456, 21, 35, 39, 35, 20),
    (941, 421, 906, 480, 20, 33, 37, 33, 19),
    (960, 443, 930, 492, 16, 26, 30, 26, 15),
    (979, 462, 958, 494, 10, 17, 19, 17, 10),
    (994, 474, 988, 487, 4, 6, 7, 6, 4),          # 35
], float)
M = 20                                            # 半周の分割数
SEGS = [(0, 5, 5), (5, 10, 9), (10, 14, 5), (14, 17.4, 5), (17.4, 22.3, 5), (22.3, 27, 5), (27, 29, 3), (29, 35, 8)]
RING_T = np.concatenate([np.linspace(a, b, n, endpoint=False) for a, b, n in SEGS] + [[35.0]])
FRONT_PATCH = (19, 24, 12, 17)                    # 胴に開ける穴 (リング開始,終了, 周方向開始,終了)
HIND_PATCH = (29, 34, 12, 17)

# 脚の断面: 前端(p,y) 後端(p,y) 中心x 半幅
FRONT_LEG = [
    (524, 405, 602, 412, 47, 25), (533, 432, 598, 436, 48, 23), (542, 460, 594, 462, 45, 21),
    (551, 490, 591, 490, 42, 20), (553, 520, 589, 520, 41, 19.5), (554, 545, 588, 547, 41.5, 20),
    (552, 565, 584, 569, 43, 21), (545, 582, 579, 588, 47, 23), (533, 591, 575, 602, 52, 24.5),
    (526, 603, 571, 612, 54, 24.5), (527, 617, 567, 619.5, 54, 22)]
HIND_LEG = [
    (758, 398, 859, 404, 47, 27), (772, 413, 858, 421, 48, 25.5), (787, 430, 858, 440, 49, 23.5),
    (803, 448, 862, 455, 48, 21), (821, 467, 870, 470, 47, 18), (839, 484, 881, 483, 46, 16),
    (852, 500, 889.5, 494, 45.5, 15.5), (859, 520, 890, 513, 45.5, 15.5), (861, 545, 889, 545, 46, 16),
    (860, 568, 888, 573, 47, 17), (854, 584, 887, 592, 51, 19), (848, 592, 886, 604, 56, 21),
    (844, 604, 884, 613, 58, 21), (845, 617, 881, 619.5, 58, 19)]

# 骨: 名前, 親, 根元(x,p,y), 先端(x,p,y)。".L" は自動で左右に複製
BONES = [
    ("Root", None, (0, P0, 620), (0, P0, 585)),
    ("Hips", "Root", (0, 815, 315), (0, 760, 306)),
    ("Spine1", "Hips", (0, 760, 306), (0, 700, 305)),
    ("Spine2", "Spine1", (0, 700, 305), (0, 640, 305)),
    ("Chest", "Spine2", (0, 640, 305), (0, 575, 285)),
    ("Neck1", "Chest", (0, 575, 285), (0, 535, 235)),
    ("Neck2", "Neck1", (0, 535, 235), (0, 492, 185)),
    ("Head", "Neck2", (0, 492, 185), (0, 385, 212)),
    ("Ear.L", "Head", (46, 495, 138), (61, 479, 74)),
    ("Tail1", "Hips", (0, 850, 312), (0, 878, 360)),
    ("Tail2", "Tail1", (0, 878, 360), (0, 904, 412)),
    ("Tail3", "Tail2", (0, 904, 412), (0, 940, 456)),
    ("Tail4", "Tail3", (0, 940, 456), (0, 1000, 481)),
    ("Shoulder.L", "Chest", (40, 605, 255), (48, 535, 345)),
    ("UpperArm.L", "Shoulder.L", (48, 535, 345), (48, 588, 405)),
    ("Forearm.L", "UpperArm.L", (48, 588, 405), (42, 571, 555)),
    ("Hand.L", "Forearm.L", (42, 571, 555), (51, 558, 598)),
    ("FrontToe.L", "Hand.L", (51, 558, 598), (55, 518, 612)),
    ("Thigh.L", "Hips", (46, 815, 325), (48, 787, 412)),
    ("Shin.L", "Thigh.L", (48, 787, 412), (46, 875, 497)),
    ("Foot.L", "Shin.L", (46, 875, 497), (55, 870, 598)),
    ("HindToe.L", "Foot.L", (55, 870, 598), (58, 836, 612)),
]
BONE_PTS = {b[0]: (np.array(b[2], float), np.array(b[3], float)) for b in BONES}

# ---------------------------------------------------------------- 色 (sRGB)
PAL = {"D": (66, 69, 75), "G": (116, 116, 119), "C": (229, 215, 197), "S": (200, 185, 168),
       "N": (42, 42, 45), "E": (72, 74, 80)}
PAL = {k: np.array(v, float) / 255 for k, v in PAL.items()}
IDS = ["D", "G", "C", "S", "N", "E"]
PAL_ARR = np.array([PAL[k] for k in IDS])
D, G, C, S, N, E_ = range(6)


def ln(v, *pts):
    pts = np.array(pts, float)
    return np.interp(v, pts[:, 0], pts[:, 1])


def classify_trunk(x, p, y, t):
    """胴チューブ上の点の毛色。境界は三面図から読み取った折れ線。"""
    x = np.abs(x)
    c = np.full(p.shape, G)
    body = t > 9.5
    # 背中の鞍
    lower = ln(p, (612, 318), (616, 326), (628, 335), (655, 328), (680, 322), (705, 315), (738, 300), (760, 292),
               (790, 294), (815, 299), (835, 301), (850, 306), (870, 330))
    front = ln(y, (240, 662), (250, 658), (265, 650), (280, 640), (295, 632), (315, 621), (326, 616))
    c[body & (p > front) & (y < lower)] = D
    # たてがみの濃い帯
    f = ln(y, (195, 588), (215, 570), (235, 555), (255, 540), (275, 525), (300, 505), (320, 500), (345, 508))
    b = ln(y, (195, 600), (215, 625), (240, 637), (250, 602), (262, 590), (275, 572), (290, 560), (305, 545), (320, 530), (348, 511))
    c[body & (p > f) & (p < b) & (y < 346)] = D
    # 後頭部から背へ続く濃い線
    c[(t > 10.3) & (y < 260) & (x < 11 + np.clip(y - 112, 0, 200) * 0.24)] = D
    # 首元のクリーム、V字のグレー帯、胸のクリーム
    bib = body & (y > 222) & (x < np.clip((347 - y) / 1.5, 0, 66)) & (p < ln(y, (235, 492), (262, 487), (300, 484), (345, 490)))
    c[bib] = C
    chest = body & (y > 374 - 1.0 * x) & (p < ln(y, (300, 506), (330, 512), (355, 522), (395, 534), (430, 560)))
    c[chest] = C
    c[body & (y > 398) & (p < 620)] = C
    # 腹
    belly = ln(p, (560, 392), (600, 384), (625, 390), (650, 387), (680, 377), (700, 368), (720, 358), (740, 354), (755, 362), (770, 384), (800, 392), (850, 392))
    c[body & (p > 560) & (p < 852) & (y > belly)] = C
    c[body & (p > 590) & (p < 842) & (t < 27) & (y > belly + 18)] = S
    # 尻の後ろ側
    c[(t > 25) & (t < 28.0) & (y > 364) & (p > 846)] = C
    # 尾
    tail = t >= 28.0
    c[tail | ((t > 27.0) & (y < 364))] = D
    c[tail & (y > 397)] = G
    c[tail & (y > 451)] = C
    # 顔
    head = t <= 10.6
    edge = ln(p, (380, 209), (400, 200), (410, 196), (422, 191), (430, 193), (440, 195), (450, 193), (458, 189), (468, 185), (478, 186), (490, 192), (500, 204))
    face = head & (y > edge) & ((x > 14.5) | (y > 214) | (p > 430))
    c[face & (p < 497)] = C
    c[(t > 8.8) & (t < 10.8) & (y > 250) & (x < (312 - y) * 0.62)] = S       # あごの下の影
    bx, by = x - 23.5, y - 161
    rx, ry = bx * 0.85 + by * 0.5, -bx * 0.5 + by * 0.85
    c[head & (p < 446) & ((rx / 6.0) ** 2 + (ry / 10.5) ** 2 < 1)] = C   # 眉の斑
    return c


def classify_front(x, p, y, t):
    c = np.full(p.shape, C)
    outer = x > ln(y, (330, 20), (380, 28), (400, 32), (440, 37), (470, 41), (512, 47))
    back = ln(y, (300, 680), (380, 625), (400, 601), (420, 592), (445, 585), (470, 578), (500, 569), (514, 560))
    fr = ln(y, (300, 480), (330, 511), (355, 521), (395, 531), (420, 520), (470, 540), (488, 551), (514, 561))
    c[outer & (p < back) & (p > fr) & (y < 514)] = G
    c[(y > 392) & (y < 440) & (x < 34)] = S
    c[y > 616] = N
    return c


def classify_hind(x, p, y, t):
    c = np.full(p.shape, C)
    outer = x > ln(y, (330, 20), (395, 34), (440, 41), (480, 44), (530, 46))
    fr = ln(y, (335, 690), (360, 742), (380, 764), (400, 779), (437, 799), (475, 829), (500, 854), (530, 884))
    back = ln(y, (300, 850), (385, 850), (410, 848), (440, 853), (465, 863), (485, 878), (500, 886), (530, 886))
    c[outer & (p > fr) & (p < back) & (y < 530)] = G
    c[(x < 32) & (y < 470)] = S
    c[y > 616] = N
    return c


# ---------------------------------------------------------------- グリッドとメッシュ
def trunk_grid():
    ph = np.pi * np.arange(M + 1) / M
    ring = catmull(np.arange(len(TRUNK)), TRUNK, RING_T)
    knots = np.radians([-60, -30, 0, 30, 60, 90, 120, 150, 180, 210, 240])
    grid = np.zeros((len(ring), M + 1, 3))
    for i, r in enumerate(ring):
        w = r[4:]
        vals = np.array([-w[1], -w[0], 0, *w, 0, -w[4], -w[3]])
        s = (1 - np.cos(ph)) / 2
        grid[i, :, 0] = np.maximum(catmull(knots, vals, ph), 0)
        grid[i, :, 1] = r[0] + (r[2] - r[0]) * s
        grid[i, :, 2] = r[1] + (r[3] - r[1]) * s
    grid[:, 0, 0] = grid[:, -1, 0] = 0
    # 彫り込み: 眉の張り出し、目のくぼみ、頬骨
    def bump(center, rad, vec):
        d = np.linalg.norm((grid - center) / rad, axis=-1)
        grid[..., :] += np.exp(-d**2 * 1.5)[..., None] * np.array(vec, float)
    bump((30, 434, 163), (13, 14, 6), (1.5, -3.5, 0))
    bump((30, 436, 177), (11, 14, 6), (-1.0, 2.0, 0))
    bump((46, 455, 196), (16, 18, 14), (3.5, -1.0, 0))
    grid[:, 0, 0] = grid[:, -1, 0] = 0
    return grid


def leg_grid(trunk, patch, rings, inter=3):
    i0, i1, j0, j1 = patch
    loop = [(i, j0) for i in range(i0, i1)] + [(i1, j) for j in range(j0, j1)] \
        + [(i, j1) for i in range(i1, i0, -1)] + [(i0, j) for j in range(j1, j0, -1)]
    n = len(loop)
    al = np.radians(45) + 2 * np.pi * np.arange(n) / n
    lp = np.array([trunk[a] for a in loop])
    out = []
    for fp, fy, kp, ky, cx, hw in rings:
        ca, sa = np.cos(al), np.sin(al)
        e = 0.86
        ca, sa = np.sign(ca) * abs(ca)**e, np.sign(sa) * abs(sa)**e
        out.append(np.stack([cx + hw * sa, (fp + kp) / 2 + (fp - kp) / 2 * ca, (fy + ky) / 2 + (fy - ky) / 2 * ca], -1))
    rows = [lp] + [lp + (out[0] - lp) * f for f in np.linspace(0, 1, inter + 2)[1:-1]] + out
    g = np.array(rows)
    for _ in range(6):                            # つなぎ目だけならす
        h = g.copy()
        h[1:inter + 2] = (g[:inter + 1] + g[2:inter + 3] + np.roll(g, 1, 1)[1:inter + 2] + np.roll(g, -1, 1)[1:inter + 2]) / 4
        g[1:inter + 2] = g[1:inter + 2] * 0.45 + h[1:inter + 2] * 0.55
    return g, loop


class Half:
    """x>=0 側だけを組み立てて、最後に鏡映する。"""

    def __init__(self):
        self.v, self.f, self.uv, self.w, self.sn, self.center = [], [], [], [], [], []

    def add(self, pts, w, sn=None, center=False):
        base = len(self.v)
        for k, q in enumerate(pts):
            self.v.append(np.array(q, float))
            self.w.append(w[k] if isinstance(w, list) else w)
            self.sn.append(None if sn is None else sn)
            self.center.append(center)
        return base

    def face(self, idx, uv):
        self.f.append(tuple(idx))
        self.uv.append([tuple(q) for q in uv])


# テクスチャ配置 (0..1, 原点は左下)
CH = {"trunk": (0.004, 0.50, 0.996, 0.996), "front": (0.004, 0.27, 0.50, 0.49), "hind": (0.504, 0.27, 0.996, 0.49),
      "earF": (0.004, 0.13, 0.13, 0.26), "earB": (0.14, 0.13, 0.27, 0.26), "eye": (0.28, 0.13, 0.46, 0.26),
      "nose": (0.47, 0.13, 0.60, 0.26)}
SW = {}                                          # 毛房用の色見本: (色, 濃淡) -> rect
for _i, _c in enumerate(IDS):
    for _s in range(3):
        _k = _i * 3 + _s
        SW[_i, _s] = (0.004 + _k * 0.055, 0.01, 0.004 + _k * 0.055 + 0.048, 0.12)


def uvmap(name, a, b):
    r = CH[name] if isinstance(name, str) else SW[name]
    return (r[0] + (r[2] - r[0]) * a, r[1] + (r[3] - r[1]) * b)


class Chart:
    """位置グリッド + UV + 毛色 + ウェイト。毛房の植え付けとテクスチャ描画で共用する。"""

    def __init__(self, name, grid, a, b, classify, tvals, weights):
        self.name, self.g, self.a, self.b = name, grid, a, b
        self.classify, self.t, self.weights = classify, tvals, weights
        du, dv = np.gradient(grid, axis=0), np.gradient(grid, axis=1)
        self.du, self.dv = du, dv
        n = unit(np.cross(dv, du))
        ctr = grid.mean(1, keepdims=True).copy()
        if name == "trunk":
            ctr[..., 0] = 0
        if np.sum(n * (grid - ctr)) < 0:
            n = -n
        self.n = n

    def at(self, arr, fi, fj):
        n, m = self.g.shape[:2]
        fi, fj = np.clip(fi, 0, n - 1.0001), np.clip(fj, 0, m - 1.0001)
        i, j = np.floor(fi).astype(int), np.floor(fj).astype(int)
        u, v = (fi - i)[..., None], (fj - j)[..., None]
        return (arr[i, j] * (1 - u) * (1 - v) + arr[i + 1, j] * u * (1 - v) + arr[i, j + 1] * (1 - u) * v + arr[i + 1, j + 1] * u * v)

    def color(self, pos, fi):
        t = np.interp(fi, np.arange(len(self.t)), self.t)
        return self.classify(pos[..., 0], pos[..., 1], pos[..., 2], t)


# ---------------------------------------------------------------- ウェイト
SPINE_CENTERS = [("Head", 9.6), ("Neck2", 12.0), ("Neck1", 14.2), ("Chest", 16.6), ("Spine2", 19.5), ("Spine1", 22.0),
                 ("Hips", 25.0), ("Tail1", 28.7), ("Tail2", 30.3), ("Tail3", 32.0), ("Tail4", 33.8)]


def norm_w(w, limit=4):
    top = sorted(w.items(), key=lambda q: -q[1])[:limit]
    s = sum(q[1] for q in top)
    return {k: v / s for k, v in top if v / s > 0.01}


def mix(a, b, f):
    out = {k: v * (1 - f) for k, v in a.items()}
    for k, v in b.items():
        out[k] = out.get(k, 0) + v * f
    return out


def spine_weight(t, s):
    if 8 < t < 18:
        t = t + 1.6 * (s - 0.45) * min(1, (t - 8) / 2)
    names, cs = zip(*SPINE_CENTERS)
    if t <= cs[0]:
        return {names[0]: 1.0}
    if t >= cs[-1]:
        return {names[-1]: 1.0}
    i = int(np.searchsorted(cs, t)) - 1
    f = (t - cs[i]) / (cs[i + 1] - cs[i])
    f = f * f * (3 - 2 * f)
    return {names[i]: 1 - f, names[i + 1]: f}


def seg_dist(q, a, b):
    t = np.clip(np.dot(q - a, b - a) / np.dot(b - a, b - a), 0, 1)
    return np.linalg.norm(q - a - (b - a) * t)


def chain_weight(q, chain):
    return norm_w({b: 1 / (seg_dist(q * [0.5, 1, 1], BONE_PTS[b][0] * [0.5, 1, 1], BONE_PTS[b][1] * [0.5, 1, 1]) + 2) ** 4 for b in chain}, 3)


# ---------------------------------------------------------------- 毛房
def add_tuft(h, ch, fi, fj, length, width, lift=0.25, grav=0.3, curl=0.12, color=None, shade=None,
             direction=None, center=False, sink=0.0):
    fi, fj = np.float64(fi), np.float64(fj)
    p = ch.at(ch.g, fi, fj)
    n = unit(ch.at(ch.n, fi, fj))
    if direction is None:
        d = unit(ch.at(ch.du, fi, fj)) + np.array([0, 0, grav])
    else:
        d = np.array(direction, float)
    if center:
        p[0] = n[0] = d[0] = 0
        n = unit(n)
    d = unit(d - n * np.dot(d, n))
    side = np.cross(n, d)
    if color is None:
        color = int(ch.color(p[None], np.array([fi]))[0])
    if shade is None:
        shade = int(rng.integers(0, 3))
    w = norm_w(ch.weights[int(round(np.clip(fi, 0, len(ch.g) - 1)))][int(round(np.clip(fj, 0, ch.g.shape[1] - 1)))])
    rows, uvs = [], []
    for t, wd in ((0.0, 0.55), (0.33, 1.0), (0.68, 0.58)):
        c = p + d * length * (t - 0.12) + n * (length * (lift * t - curl * t * t) - 1.0 - sink - (3.5 if t == 0 else 0))
        hw, th = width * wd / 2, width * wd * 0.2
        rows.append([c + side * hw, c + n * th, c - side * hw, c - n * th * 0.6])
        uvs.append(t)
    tip = p + d * length * 0.88 + n * (length * (lift - curl) - 1.0 - sink)
    pts = [q for r in rows for q in r] + [tip]
    if not center and all(q[0] <= 0.3 for q in pts):
        return
    base = h.add(pts, w, sn=n, center=center)
    ac = (0.03, 0.5, 0.97, 0.5)
    for r in range(2):
        for k in range(4):
            k2 = (k + 1) % 4
            idx = (base + r * 4 + k, base + r * 4 + k2, base + r * 4 + 4 + k2, base + r * 4 + 4 + k)
            uv = [uvmap((color, shade), ac[a], b) for a, b in ((k, uvs[r]), (k2, uvs[r]), (k2, uvs[r + 1]), (k, uvs[r + 1]))]
            h.face(idx, uv)
    for k in range(4):
        k2 = (k + 1) % 4
        h.face((base + 8 + k, base + 8 + k2, base + 12),
               [uvmap((color, shade), ac[k], 0.7), uvmap((color, shade), ac[k2], 0.7), uvmap((color, shade), 0.5, 0.99)])


def t2i(t):
    return float(np.interp(t, RING_T, np.arange(len(RING_T))))


def plant(h, trunk, front, hind):
    J = lambda q: rng.uniform(-q, q)

    # たてがみ: 後ろの列ほど大きい。背の中心は左右対称の房
    for r, t in enumerate(np.arange(10.9, 17.6, 0.8)):
        lo, hi = 0.0, ln(t, (10.9, 11.5), (13, 13.5), (17.5, 10.5))
        cnt = int(round(ln(t, (10.9, 9), (13, 12), (17.5, 10))))
        size = ln(t, (10.9, 30), (13, 41), (17.5, 38))
        add_tuft(h, trunk, t2i(t + 0.25), 0, size, size * 0.52, 0.24, 0, 0.08, center=True)
        for q in range(cnt):
            fj = lo + (hi - lo) * (q + 0.75 + 0.5 * (r % 2)) / (cnt + 0.4)
            add_tuft(h, trunk, t2i(t + J(0.15)), fj + J(0.25), size * (1 + J(0.15)), size * 0.36,
                     (0.19 + J(0.03)) * ln(t, (15, 1), (17.5, 0.55)), 0.35, 0.09)
    # 首元から胸の房 (正面のV字がそろうよう下向き)
    for r, t in enumerate(np.arange(10.2, 15.6, 0.62)):
        add_tuft(h, trunk, t2i(t), M, 30, 13, 0.42, 0.6, 0.12, center=True)
        for q, fj in enumerate((18.6, 17.0, 15.4, 13.9)):
            if q == 3 and t > 13:
                continue
            add_tuft(h, trunk, t2i(t + J(0.12)) - 0.25 * q, fj + J(0.2) + 0.4 * (r % 2), 30 * (1 + J(0.15)), 12,
                     0.30, 0.6, 0.12)
    # 頬の房: グレー(上)とクリーム(下)。外・後ろ・下へ流す
    for t, fj, L, W, c, dr in [
        (9.0, 6.6, 24, 13, G, (0.55, 0.8, 0.25)), (9.3, 7.9, 28, 15, G, (0.62, 0.8, 0.32)),
        (9.5, 9.1, 31, 16, G, (0.62, 0.8, 0.45)), (9.2, 10.1, 30, 16, C, (0.6, 0.75, 0.55)),
        (9.0, 11.3, 28, 15, C, (0.45, 0.75, 0.75)), (8.9, 12.6, 25, 14, C, (0.3, 0.7, 0.9)),
        (8.9, 13.9, 22, 13, C, (0.15, 0.7, 1.0)),
        (8.3, 9.3, 20, 11, G, (0.4, 1, 0.25)), (8.3, 10.6, 20, 11, C, (0.35, 1, 0.45)), (8.3, 11.9, 19, 11, C, (0.25, 1, 0.6)),
        (8.5, 8.0, 21, 12, G, (0.45, 1, 0.2)), (10.1, 7.2, 26, 15, G, (0.4, 0.9, 0.4)),
        (10.3, 8.8, 29, 16, G, (0.45, 0.8, 0.6))]:
        add_tuft(h, trunk, t2i(t), fj, L * 1.3, W * 0.95, 0.40, 0, 0.08, color=c, shade=1, direction=dr)
    # 額の上の冠毛
    add_tuft(h, trunk, t2i(8.6), 0, 25, 11, 0.62, 0, 0.1, color=G, center=True)
    for t, fj, L in ((8.7, 1.2, 20), (8.9, 2.4, 15), (9.6, 1.0, 19)):
        add_tuft(h, trunk, t2i(t), fj, L, 9, 0.55, 0, 0.1, color=G, direction=(0.35, 1, -0.1))
    # 肩から鞍へかぶさるグレーの房
    for q, fj in enumerate(np.linspace(3.2, 9.5, 6)):
        add_tuft(h, trunk, t2i(18.0 - 0.22 * q), fj, 27, 13, 0.12, 0.25, 0.06, color=G)
    # 背の終わり
    for t in (17.9, 18.7):
        add_tuft(h, trunk, t2i(t), 0, 26, 14, 0.2, 0, 0.08, center=True)
    # 腹のふち
    for r, t in enumerate(np.arange(17.3, 21.4, 0.62)):
        add_tuft(h, trunk, t2i(t), M, 27, 13, 0.2, 0, 0.05, color=C, center=True)
        for fj in (18.3, 16.8):
            add_tuft(h, trunk, t2i(t + J(0.15)), fj + J(0.2), 25, 12, 0.18, 0.15, 0.05, color=C)
    # 尾
    for r, t in enumerate(np.arange(28.1, 34.3, 0.62)):
        size = ln(t, (28, 28), (30, 40), (32.5, 40), (34.3, 24))
        lift = ln(t, (28, 0.12), (30, 0.19), (33, 0.17), (34.3, 0.1))
        if t > 28.5:
            add_tuft(h, trunk, t2i(t), 0, size, size * 0.34, lift, 0, 0.12, center=True)
            add_tuft(h, trunk, t2i(t), M, size, size * 0.34, lift, 0, 0.12, center=True)
        for q in range(6):
            fj = M * (q + 0.6 + 0.4 * (r % 2)) / 6.4
            add_tuft(h, trunk, t2i(t + J(0.12)), fj, size * (1 + J(0.12)), size * 0.34, lift, 0, 0.12)
    # 前脚: ひじ、後ろ側の飾り毛、手首
    for row, k, L in ((3.2, 10, 22), (4.0, 9.2, 24), (4.4, 10.6, 22), (5.2, 10, 19), (6.2, 10, 16), (9.0, 10, 13), (9.35, 9.0, 10)):
        add_tuft(h, front, row, k - 2.5, L, L * 0.48, 0.24, 0, 0.05, color=C, direction=(0, 0.25, 1))
    # 後脚: もも裏とかかと上
    for row, k, L in ((1.5, 10, 22), (2.8, 9.2, 22), (4.0, 10, 21), (5.0, 9.3, 18), (6.0, 10, 16), (7.0, 9.6, 14)):
        add_tuft(h, hind, row, k - 2.5, L, L * 0.46, 0.13, 0, 0.05, color=C)


# ---------------------------------------------------------------- 部品
def add_ellipsoid(h, c, r, w, sw, seg=8, rings=6, flat=None, rot=0.0):
    pts = [(0, -1, 0)]
    for i in range(1, rings):
        a = math.pi * i / rings
        for k in range(seg):
            b = 2 * math.pi * k / seg
            pts.append((math.sin(a) * math.cos(b), -math.cos(a), math.sin(a) * math.sin(b)))
    pts.append((0, 1, 0))
    pts = np.array(pts)
    pts = np.sign(pts) * np.abs(pts) * np.array(r)
    cr, sr = math.cos(rot), math.sin(rot)
    pts = np.stack([pts[:, 0] * cr - pts[:, 1] * sr, pts[:, 0] * sr + pts[:, 1] * cr, pts[:, 2]], -1) + np.array(c)
    if flat:
        pts[:, 2] = np.minimum(pts[:, 2], flat)
    b = h.add(pts, w)
    uv = lambda n: [uvmap(sw, 0.5, 0.3)] * n
    last = b + len(pts) - 1
    for k in range(seg):
        k2 = (k + 1) % seg
        h.face((b, b + 1 + k2, b + 1 + k), uv(3))
        for i in range(rings - 2):
            q = b + 1 + i * seg
            h.face((q + k, q + k2, q + seg + k2, q + seg + k), uv(4))
        q = b + 1 + (rings - 2) * seg
        h.face((q + k, q + k2, last), uv(3))


def add_paw(h, cp, cx, w, front):
    for q, (dx, dp, tw) in enumerate(((-17.5, 6, 6.9), (-6.2, 0, 7.2), (6.4, 0, 7.2), (18, 6, 6.9))):
        rot = -dx * 0.012
        c = (cx + dx, cp + dp + 2, 604.5)
        add_ellipsoid(h, c, (tw, 15, 15.5), w, (C, 1), flat=619.6, rot=rot)
        # 爪
        tipx = c[0] + dx * 0.10
        r = 1.8
        base = [(c[0] - r, c[1] - 10.5, 611), (c[0], c[1] - 10.5, 606.5), (c[0] + r, c[1] - 10.5, 611), (c[0], c[1] - 10.5, 616)]
        mid = [(tipx - r * .8, c[1] - 14.6, 612.5), (tipx, c[1] - 15, 609.5), (tipx + r * .8, c[1] - 14.6, 612.5), (tipx, c[1] - 14, 616.5)]
        b = h.add(base + mid + [(tipx, c[1] - 16.8, 616.5)], w)
        uv = uvmap((N, 1), 0.5, 0.3)
        for k in range(4):
            k2 = (k + 1) % 4
            h.face((b + k, b + k2, b + 4 + k2, b + 4 + k), [uv] * 4)
            h.face((b + 4 + k, b + 4 + k2, b + 8), [uv] * 3)


def add_ear(h):
    """前面(くぼみ)と背面(ふくらみ)が縁を共有する閉じた耳。"""
    A, Cc, tip = np.array([19, 470, 124.]), np.array([64, 517, 164.]), np.array([61, 479, 66.])
    c1, c2 = np.array([31, 467, 82.]), np.array([81, 518, 104.])
    nt, nu = 9, 8
    face = unit(np.array([0.62, -0.78, 0.0]))
    F, B = np.zeros((nt + 1, nu + 1, 3)), np.zeros((nt + 1, nu + 1, 3))
    for i in range(nt + 1):
        t = i / nt * 0.965
        e1 = (1 - t)**2 * A + 2 * t * (1 - t) * c1 + t * t * tip
        e2 = (1 - t)**2 * Cc + 2 * t * (1 - t) * c2 + t * t * tip
        wd = np.linalg.norm(e2 - e1)
        for j in range(nu + 1):
            u = j / nu
            m = e1 * (1 - u) + e2 * u
            arch = 1 - (2 * u - 1)**2
            sag = np.array([0, 0, 10.0]) * arch * (1 - t)**3
            B[i, j] = m - face * arch * (0.34 * wd + 1.5) + sag
            F[i, j] = m - face * arch * 0.20 * wd + sag
    w = [mix({"Head": 1.0}, {"Ear.L": 1.0}, float(np.clip(i / nt * 3.0, 0, 1))) for i in range(nt + 1)]
    idx = {}
    for i in range(nt + 1):
        for j in range(nu + 1):
            idx["F", i, j] = h.add([F[i, j]], w[i])
            idx["B", i, j] = idx["F", i, j] if j in (0, nu) or i == nt else h.add([B[i, j]], w[i])
    for i in range(nt):
        for j in range(nu):
            q = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            h.face([idx["F", *z] for z in q], [uvmap("earF", z[1] / nu, z[0] / nt) for z in q])
            q = q[::-1]
            h.face([idx["B", *z] for z in q], [uvmap("earB", z[1] / nu, z[0] / nt) for z in q])
    ws = [[mix({"Head": 1.0}, {"Ear.L": 1.0}, min(1, i / nt * 3.0))] * (nu + 1) for i in range(nt + 1)]
    a, b = np.linspace(0, 1, nt + 1), np.linspace(0, 1, nu + 1)
    ef = Chart("earF", F, a, b, None, a, ws)
    ef.n = np.tile(face, (nt + 1, nu + 1, 1))
    eb = Chart("earB", B, a, b, None, a, ws)
    eb.n = -ef.n + np.array([0.3, 0, 0])
    # 耳の内側の毛 (前のふちから斜め上へ) と付け根の外側の毛
    for i, u, L, dr in ((0.8, 1.6, 27, (0.55, 0.45, -1)), (2.0, 1.7, 26, (0.5, 0.4, -1)), (3.3, 1.9, 21, (0.4, 0.3, -1)),
                        (0.6, 3.6, 26, (0.3, 0.3, -1)), (0.5, 5.6, 17, (0.15, 0.1, -1))):
        add_tuft(h, ef, i, u, L, 9, 0.12, 0, 0.05, color=C, shade=1, direction=dr, sink=-1.0)
    for i, u, L, dr in ((1.6, 7.3, 15, (0.8, 0.5, -0.25)), (0.8, 7.2, 16, (0.8, 0.6, 0.1)), (0.1, 6.8, 17, (0.7, 0.7, 0.5)),
                        (0.0, 5.0, 17, (0.4, 0.9, 0.6))):
        add_tuft(h, eb, i, u, L, 9, 0.2, 0, 0.05, color=E_, shade=1, direction=dr)
    return F, B


EYE_UP = [(17.5, 185.5), (19, 180.5), (22, 175.4), (26, 171.8), (31, 169.8), (36, 169.0), (40, 169.6), (45, 170.6)]
EYE_LO = [(17.5, 185.5), (20, 185.6), (24, 185.4), (28, 184.8), (32, 183.0), (36, 180.2), (40, 176.0), (45, 170.6)]


def add_eye(h, trunk):
    v, f = [], []
    n, m = trunk.shape[:2]
    for i in range(n - 1):
        for j in range(m - 1):
            f.append((i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j))
    bvh = BVHTree.FromPolygons([Vector(q) for q in trunk.reshape(-1, 3)], f)
    nu, nv = 12, 5
    pts = []
    for i in range(nu + 1):
        x = 17.5 + 27.5 * i / nu
        for j in range(nv + 1):
            b = j / nv
            y = ln(x, *EYE_LO) * (1 - b) + ln(x, *EYE_UP) * b
            hit = bvh.ray_cast(Vector((x, 300, y)), Vector((0, 1, 0)))
            p = hit[0][1] if hit[0] else 450
            a = i / nu
            dome = 1.6 * math.sin(math.pi * a) * math.sin(math.pi * (0.15 + 0.7 * b))
            off = 0.9 + dome
            pts.append((x + off * 0.5, p - off * 0.85, y))
    base = h.add(pts, {"Head": 1.0})
    for i in range(nu):
        for j in range(nv):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            h.face([base + a * (nv + 1) + b for a, b in q],
                   [uvmap("eye", (17.5 + 27.5 * a / nu - 16) / 31, (188 - pts[a * (nv + 1) + b][2]) / 22) for a, b in q])


def add_nose(h):
    c = np.array([0, 375.5, 213.5])
    seg, rings = 9, 9
    P = np.zeros((rings + 1, seg + 1, 3))
    for i in range(rings + 1):
        a = math.pi * i / rings
        for j in range(seg + 1):               # 前(-p) から後ろへ半周
            b = math.pi * j / seg
            q = np.array([math.sin(a) * math.sin(b), -math.sin(a) * math.cos(b), -math.cos(a)])
            q = np.sign(q) * np.abs(q)**0.82
            low = max(q[2], 0)
            P[i, j] = c + q * [15.2 * (1 - 0.38 * low**1.3), 10.5 * (1 - 0.15 * low), 12.6] + [0, 3.0 * q[2], 0]
    P[:, 0, 0] = P[:, -1, 0] = 0
    idx = np.zeros((rings + 1, seg + 1), int)
    for i in range(rings + 1):
        for j in range(seg + 1):
            idx[i, j] = idx[i, 0] if i in (0, rings) and j else h.add([P[i, j]], {"Head": 1.0})
    for i in range(rings):
        for j in range(seg):
            q = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            if i == 0:
                q = [q[0], q[2], q[3]]
            elif i == rings - 1:
                q = [q[0], q[1], q[2]]
            h.face([idx[z] for z in q][::-1], [uvmap("nose", P[z][0] / 17, (228 - P[z][2]) / 29) for z in q][::-1])


# ---------------------------------------------------------------- テクスチャ
def paint(charts, size):
    """各チャートに毛束スタンプを重ね塗りする。根元の色で塗るので、境界が自然に房状になる。"""
    img = np.tile(PAL["G"], (size, size, 1)).astype(np.float32)
    for ch, (LEN, WID, count) in charts:
        r = [int(round(q * size)) for q in CH[ch.name]]
        W, H = r[2] - r[0], r[3] - r[1]
        fi = np.interp((np.arange(W) + .5) / W, ch.a, np.arange(len(ch.a)))
        fj = np.interp((np.arange(H) + .5) / H, ch.b, np.arange(len(ch.b)))
        FI, FJ = np.meshgrid(fi, fj)
        pos = ch.at(ch.g, FI, FJ).astype(np.float32)
        ids = ch.color(pos, FI)
        tex = PAL_ARR[ids].astype(np.float32)
        # 面積に比例して根元をばらまく
        sx = np.linalg.norm(np.gradient(pos[::8, ::8], axis=1), axis=-1)
        sy = np.linalg.norm(np.gradient(pos[::8, ::8], axis=0), axis=-1)
        area = (sx * sy).ravel()
        pick = rng.choice(len(area), count, p=area / area.sum())
        ry, rx = np.unravel_index(pick, sx.shape)
        ry, rx = np.minimum(ry * 8 + rng.integers(0, 8, count), H - 1), np.minimum(rx * 8 + rng.integers(0, 8, count), W - 1)
        order = np.argsort(-rx)
        for a, b in zip(ry[order], rx[order]):
            root = pos[a, b]
            t = np.interp(FI[a, b], np.arange(len(ch.t)), ch.t)
            fine = 1.0
            if ch.name == "trunk" and t < 10.6:
                if root[1] < 455 or t < 7.8:
                    continue                      # 顔の中心は輪郭のはっきりした面のまま
                fine = 0.6
            if root[2] > 520 and ch.name != "trunk":
                continue
            n = unit(ch.at(ch.n, FI[a, b], FJ[a, b]))
            d = unit(ch.at(ch.du, FI[a, b], FJ[a, b])) + np.array([0, 0, 0.35 if ch.name == "trunk" and t < 28 else 0])
            d = unit(d - n * np.dot(d, n))
            sd = np.cross(n, d)
            L, Wd = LEN * fine * rng.uniform(.75, 1.25), WID * fine * rng.uniform(.8, 1.2)
            mx = sx[a // 8, b // 8] / 8 + 1e-6 if a // 8 < sx.shape[0] and b // 8 < sx.shape[1] else 1
            my = sy[a // 8, b // 8] / 8 + 1e-6
            # スタンプが届く範囲だけ計算する (毛流れをテクスチャの縦横へ分解)
            eu, ev = unit(ch.at(ch.du, FI[a, b], FJ[a, b])), unit(ch.at(ch.dv, FI[a, b], FJ[a, b]))
            du, dv, su, sv = d @ eu * L, d @ ev * L, abs(sd @ eu) * Wd, abs(sd @ ev) * Wd
            lim = lambda v, m: int(np.clip(v * 1.4 / m + 6, 6, 700))
            x0, x1 = max(b - lim(max(-du, 0) + su, mx), 0), min(b + lim(max(du, 0) + su, mx), W)
            y0, y1 = max(a - lim(max(-dv, 0) + sv, my), 0), min(a + lim(max(dv, 0) + sv, my), H)
            q = pos[y0:y1, x0:x1] - root
            al, ac = (q @ d) / L, np.abs(q @ sd) / Wd
            prof = np.where(al < 0.3, 0.75 + 0.25 * np.clip(al, 0, .3) / .3, np.clip((1 - al) / 0.7, 0, 1) ** 0.8)
            mask = (al > 0) & (al < 1) & (ac < prof) & (np.abs(q @ n) < L * .6)
            idc = ch.color(root[None], np.array([FI[a, b]]))[0]
            col = PAL_ARR[idc] * (1 + rng.uniform(-0.025, 0.025))
            edge = mask & (ac > prof - 0.16) & (al > 0.45)
            sub = tex[y0:y1, x0:x1]
            sub[mask] = col
            sub[edge] = col * 0.93
        x, p, y = np.abs(pos[..., 0]), pos[..., 1], pos[..., 2]
        T = np.interp(FI, np.arange(len(ch.t)), ch.t)

        def stroke(pts, w, col, proj, cond):
            m = np.zeros(p.shape, bool)
            U, V = (p, y) if proj == "side" else (x, y)
            for (a0, b0, w0), (a1, b1, w1) in zip(pts[:-1], pts[1:]):
                dd = np.array([a1 - a0, b1 - b0], float)
                tt = np.clip(((U - a0) * dd[0] + (V - b0) * dd[1]) / (dd @ dd), 0, 1)
                m |= np.hypot(U - a0 - dd[0] * tt, V - b0 - dd[1] * tt) < w * (w0 + (w1 - w0) * tt)
            tex[m & cond] = col

        if ch.name == "trunk":
            headm = T < 8.5
            stroke([(376, 232, .8), (384, 235, .8), (392, 236.3, .9), (400, 235.8, 1), (412, 231.5, 1.1), (424, 225, 1.3), (433, 219.8, 1.7), (437, 219.2, 1.2)],
                   0.95, PAL["N"], "side", headm)                                             # 口
            stroke([(24, 165.5, .4), (30, 163.3, 1), (37, 163.6, 1), (43, 167, .4)], 0.6, PAL["G"] * .72, "front", headm & (p > 420) & (p < 460))
            stroke([(20, 188.5, .4), (27, 188.6, 1), (34, 186.4, 1), (40, 181.5, .3)], 1.0, PAL["G"] * 1.22, "front", headm & (p > 420) & (p < 460))
            for a0, b0 in ((393, 219), (398, 217), (403, 216), (392, 224), (398, 222), (404, 222), (395, 228), (401, 227), (408, 219)):
                tex[headm & (x > 8) & (np.hypot(p - a0, y - b0) < .55)] = PAL["C"] * .72      # ひげの根元
        img[r[1]:r[3], r[0]:r[2]] = tex

    def rect(name):
        r = [int(round(q * size)) for q in (CH[name] if isinstance(name, str) else SW[name])]
        A, B = np.meshgrid((np.arange(r[2] - r[0]) + .5) / (r[2] - r[0]), (np.arange(r[3] - r[1]) + .5) / (r[3] - r[1]))
        return (slice(r[1], r[3]), slice(r[0], r[2])), A, B

    s, A, B = rect("earF")
    tex = np.tile(PAL["E"], (*A.shape, 1))
    inner = (A > 0.13 + 0.10 * B) & (A < 0.79 - 0.08 * B) & (B < 0.86 - 1.3 * (A - .5)**2)
    tex[inner] = PAL["C"]
    tex[inner & (A > 0.58 - 0.12 * B) & (A < 0.74 - 0.10 * B) & (B < .74)] = PAL["S"]
    img[s] = tex
    s, A, B = rect("earB")
    tex = np.tile(PAL["E"], (*A.shape, 1))
    img[s] = tex * (1 - 0.10 * np.clip(1 - B * 3, 0, 1))[..., None]

    s, A, B = rect("eye")
    X, Y = 16 + 31 * A, 188 - 22 * B
    up, lo = ln(X, *EYE_UP), ln(X, *EYE_LO)
    tex = np.tile(np.array([.035, .03, .035]), (*A.shape, 1))
    openm = (Y > up + 2.3) & (Y < lo - 1.0) & (X > 20) & (X < 42.5)
    tex[openm] = (.93, .92, .90)
    R = np.hypot(X - 28.2, Y - 176.8)
    iris = np.array([.84, .55, .13]) * (1 - .38 * np.clip((179 - Y) / 9, 0, 1))[..., None]
    tex = np.where((openm & (R < 7.3))[..., None], np.array([.24, .12, .03]), tex)
    tex = np.where((openm & (R < 6.6))[..., None], iris, tex)
    tex[openm & (np.hypot(X - 27.8, Y - 176.4) < 3.1)] = (.03, .025, .03)
    tex[openm & (np.hypot(X - 29.8, Y - 173.6) < 1.35)] = 1.0
    img[s] = tex

    s, A, B = rect("nose")
    X, Y = A * 17, 228 - 29 * B
    tex = np.tile(PAL["N"], (*A.shape, 1))
    tex[(Y < 208.5) & (Y > 204.5) & (X < 11)] = PAL["N"] * 1.75
    tex[((X - 8.2) / 3.4)**2 + ((Y - 217.5) / 2.9)**2 < 1] = (.04, .04, .045)
    tex[(X < .55) & (Y > 215)] = (.06, .06, .065)
    img[s] = tex

    for key in SW:
        s, A, B = rect(key)
        col = PAL_ARR[key[0]] * (0.965, 1.0, 1.03)[key[1]]
        k = (0.93 + 0.07 * np.clip(B / .45, 0, 1)) * np.where(np.abs(A - .5) > .43, .86, 1)
        # 縁取りが隣の見本へにじまないよう、見本の周囲も同じ色で塗っておく
        img[s] = np.clip(col * k[..., None], 0, 1)
    # ミップマップやバイリニアでにじまないよう、各領域の縁を外側へ延ばす
    pad = size // 512
    for r in list(CH.values()) + list(SW.values()):
        x0, y0, x1, y1 = (int(round(q * size)) for q in r)
        img[y0 - pad:y0, x0:x1], img[y1:y1 + pad, x0:x1] = img[y0, x0:x1], img[y1 - 1, x0:x1]
        img[y0 - pad:y1 + pad, x0 - pad:x0] = img[y0 - pad:y1 + pad, x0:x0 + 1]
        img[y0 - pad:y1 + pad, x1:x1 + pad] = img[y0 - pad:y1 + pad, x1 - 1:x1]
    return np.clip(img, 0, 1)


# ---------------------------------------------------------------- 組み立て
def build_mesh():
    trunk = trunk_grid()
    fl, floop = leg_grid(trunk, FRONT_PATCH, FRONT_LEG)
    hl, hloop = leg_grid(trunk, HIND_PATCH, HIND_LEG)
    h = Half()

    # 胴のウェイト
    front_chain = ["UpperArm.L", "Forearm.L", "Hand.L", "FrontToe.L"]
    hind_chain = ["Thigh.L", "Shin.L", "Foot.L", "HindToe.L"]
    nr = len(trunk)
    fpts, hpts = fl[0], hl[0]
    tw = []
    for i in range(nr):
        row = []
        for j in range(M + 1):
            q = trunk[i, j]
            w = spine_weight(RING_T[i], (1 - math.cos(math.pi * j / M)) / 2)
            df = np.min(np.linalg.norm(fpts - q, axis=1))
            dh = np.min(np.linalg.norm(hpts - q, axis=1))
            sf = seg_dist(q, *BONE_PTS["Shoulder.L"])
            side = min(1.0, q[0] / 30)
            if RING_T[i] < 20:
                w = mix(w, {"Shoulder.L": 1.0}, 0.55 * math.exp(-(sf / 42)**2) * side)
                w = mix(w, {"UpperArm.L": 1.0}, 0.5 * math.exp(-(df / 22)**2) * side)
            elif RING_T[i] < 28:
                w = mix(w, {"Thigh.L": 1.0}, 0.5 * math.exp(-(dh / 26)**2) * side)
            row.append(norm_w(w))
        tw.append(row)

    # 胴の UV: 頭に多めに割り当てる
    mid = trunk[:, [0, M // 2, M]]
    step = np.linalg.norm(np.diff(mid, axis=0), axis=-1).mean(1) + 0.5
    step *= np.where(RING_T[:-1] < 10.5, 3.6, 1.0)
    a = np.concatenate([[0], np.cumsum(step)])
    a = 0.012 + 0.976 * a / a[-1]
    b = np.arange(M + 1) / M
    ids = np.zeros((nr, M + 1), int)
    for i in range(nr):
        for j in range(M + 1):
            ids[i, j] = h.add([trunk[i, j]], tw[i][j])
    holes = set()
    for i0, i1, j0, j1 in (FRONT_PATCH, HIND_PATCH):
        holes |= {(i, j) for i in range(i0, i1) for j in range(j0, j1)}
    for i in range(nr - 1):
        for j in range(M):
            if (i, j) in holes:
                continue
            q = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            h.face([ids[z] for z in q], [uvmap("trunk", a[z[0]], b[z[1]]) for z in q])
    p0 = h.add([(0, 377, 221)], tw[0][0])
    p1 = h.add([(0, 1001, 481)], tw[-1][0])
    for j in range(M):
        bm = (b[j] + b[j + 1]) / 2
        h.face((p0, ids[0, j + 1], ids[0, j]), [uvmap((N if j == M - 1 else C, 1), 0.5, 0.6)] * 3)
        h.face((p1, ids[-1, j], ids[-1, j + 1]), [uvmap("trunk", 0.998, bm), uvmap("trunk", a[-1], b[j]), uvmap("trunk", a[-1], b[j + 1])])

    charts = {"trunk": Chart("trunk", trunk, a, b, classify_trunk, RING_T, tw)}

    for name, g, loop, chain, cls in (("front", fl, floop, front_chain, classify_front), ("hind", hl, hloop, hind_chain, classify_hind)):
        n, m = g.shape[:2]
        la = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(g, axis=0), axis=-1).mean(1))])
        la = 0.01 + 0.95 * la / la[-1]
        lw = []
        for i in range(n):
            f = min(1.0, 0.5 + 0.5 * i / 4)
            lw.append([norm_w(mix(tw[loop[k][0]][loop[k][1]], chain_weight(g[i, k], chain), f)) if i else tw[loop[k][0]][loop[k][1]] for k in range(m)])
        gi = np.zeros((n, m), int)
        for k in range(m):
            gi[0, k] = ids[loop[k]]
        for i in range(1, n):
            for k in range(m):
                gi[i, k] = h.add([g[i, k]], lw[i][k])
        for i in range(n - 1):
            for k in range(m):
                k2 = (k + 1) % m
                h.face((gi[i, k], gi[i, k2], gi[i + 1, k2], gi[i + 1, k]),
                       [uvmap(name, la[i], k / m), uvmap(name, la[i], (k + 1) / m), uvmap(name, la[i + 1], (k + 1) / m), uvmap(name, la[i + 1], k / m)])
        # 足裏
        ctr = g[-1].mean(0)
        inner = [h.add([ctr + (g[-1, k] - ctr) * 0.5 + [0, 0, 0.4]], lw[-1][k]) for k in range(m)]
        cv = h.add([ctr + [0, 0, 0.4]], lw[-1][0])
        su = uvmap((N, 1), 0.5, 0.3)
        for k in range(m):
            k2 = (k + 1) % m
            h.face((gi[-1, k], gi[-1, k2], inner[k2], inner[k]), [su] * 4)
            h.face((inner[k], inner[k2], cv), [su] * 3)
        gc = np.concatenate([g, g[:, :1]], 1)
        charts[name] = Chart(name, gc, la, np.arange(m + 1) / m, cls, np.arange(n), [r + r[:1] for r in lw])

    add_paw(h, 530, 54, {"FrontToe.L": 1.0}, True)
    add_paw(h, 848, 58, {"HindToe.L": 1.0}, False)
    add_ear(h)
    add_eye(h, trunk)
    add_nose(h)
    base_faces = len(h.f)
    plant(h, charts["trunk"], charts["front"], charts["hind"])
    return h, charts, base_faces


def flip_inverted_islands(me):
    """符号付き体積が負の島(裏返った部品)を反転する。根元が開いた毛房でも確実に外向きになる。"""
    par = list(range(len(me.vertices)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for e in me.edges:
        par[find(e.vertices[0])] = find(e.vertices[1])
    isl = np.array([find(i) for i in range(len(par))])
    co = np.zeros(len(par) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    cen = np.stack([np.bincount(isl, co[:, k], len(par)) for k in range(3)], -1) / np.maximum(np.bincount(isl, minlength=len(par)), 1)[:, None]
    me.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in me.loop_triangles])
    a, b, c = (co[tri[:, k]] - cen[isl[tri[:, 0]]] for k in range(3))
    vol = np.bincount(isl[tri[:, 0]], np.einsum("ij,ij->i", a, np.cross(b, c)), len(par))
    bad = [p.index for p in me.polygons if vol[isl[p.vertices[0]]] < 0]
    for i in bad:
        me.polygons[i].flip()
    me.update()


def to_object(h, base_faces, mat):
    v = [q.copy() for q in h.v]
    f, uv, w, sn, is_tuft = list(h.f), list(h.uv), list(h.w), list(h.sn), [i >= base_faces for i in range(len(h.f))]
    mp = {}
    flip = lambda d: {k.replace(".L", ".R"): q for k, q in d.items()}
    for i in range(len(h.v)):
        if h.center[i] or (abs(h.v[i][0]) < 1e-6 and h.sn[i] is None):
            mp[i] = i
            if abs(h.v[i][0]) < 1e-6:
                w[i] = norm_w(mix(h.w[i], flip(h.w[i]), 0.5))
            continue
        mp[i] = len(v)
        v.append(h.v[i] * [-1, 1, 1])
        w.append(flip(h.w[i]))
        sn.append(None if h.sn[i] is None else h.sn[i] * [-1, 1, 1])
    for k in range(len(h.f)):
        if all(h.center[i] for i in h.f[k]):
            continue
        f.append(tuple(mp[i] for i in h.f[k])[::-1])
        uv.append(h.uv[k][::-1])
        is_tuft.append(k >= base_faces)
    me = bpy.data.meshes.new("Wolf")
    me.from_pydata([tuple(q) for q in world(np.array(v))], [], f)
    lay = me.uv_layers.new(name="UVMap")
    flat = np.array([c for q in uv for c in q], np.float32)
    lay.data.foreach_set("uv", flat.ravel())
    me.materials.append(mat)
    obj = bpy.data.objects.new("Wolf", me)
    bpy.context.collection.objects.link(obj)
    # 部品(島)ごとに外向きへそろえる
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    flip_inverted_islands(me)
    # 目は開いた面なので前向きを確認
    me.update()
    eye = CH["eye"]
    luv = lay.data
    bad = []
    for p in me.polygons:
        u = luv[p.loop_start].uv
        if eye[0] <= u[0] <= eye[2] and eye[1] <= u[1] <= eye[3] and p.normal.y > 0:
            bad.append(p.index)
    for i in bad:
        me.polygons[i].flip()
    me.shade_smooth()
    me.update()
    # 毛房の法線は体の面に寄せて、陰影をなじませる
    vn = np.zeros(len(me.vertices) * 3)
    me.vertex_normals.foreach_get("vector", vn)
    vn = vn.reshape(-1, 3)
    for i, q in enumerate(sn):
        if q is not None:
            vn[i] = unit(0.72 * np.array([q[0], q[1], -q[2]]) + 0.28 * vn[i])
    me.normals_split_custom_set_from_vertices([tuple(q) for q in vn])
    for name in sorted({k for d in w for k in d}):
        obj.vertex_groups.new(name=name)
    for i, d in enumerate(w):
        for k, q in d.items():
            obj.vertex_groups[k].add([i], q, "REPLACE")
    me.validate()
    return obj


def make_material(img):
    mat = bpy.data.materials.new("WolfFur")
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Specular IOR Level"].default_value = 0.08
    mat.use_backface_culling = True
    return mat


def make_texture(charts, size=2048):
    big = paint([(charts["trunk"], (25, 5.2, 5200)), (charts["front"], (20, 3.8, 1500)), (charts["hind"], (20, 3.8, 1700))], size * 2)
    small = (big[0::2, 0::2] + big[1::2, 0::2] + big[0::2, 1::2] + big[1::2, 1::2]) / 4
    img = bpy.data.images.new("wolf_basecolor", size, size, alpha=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(np.concatenate([small, np.ones((size, size, 1))], -1).astype(np.float32).ravel())
    img.filepath_raw = os.path.join(OUT, "wolf_basecolor.png")
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img


# ---------------------------------------------------------------- 骨と動き
def make_armature():
    data = bpy.data.armatures.new("WolfArmature")
    arm = bpy.data.objects.new("WolfArmature", data)
    bpy.context.collection.objects.link(arm)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for sx, tag in ((1, ".L"), (-1, ".R")):
        for name, parent, a, b in BONES:
            if tag == ".R" and not name.endswith(".L"):
                continue
            e = data.edit_bones.new(name.replace(".L", tag))
            e.head, e.tail = world(np.array(a) * [sx, 1, 1]), world(np.array(b) * [sx, 1, 1])
            e.align_roll(Vector((1, 0, 0)))
            if parent:
                e.parent = data.edit_bones[parent.replace(".L", tag)]
            e.use_deform = name != "Root"
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm


class Poser:
    """アーマチュア空間で姿勢を決め、ローカルの matrix_basis に直してキーを打つ。"""

    def __init__(self, arm):
        self.arm = arm
        self.rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in arm.data.bones}
        self.order = [b.name for b in arm.data.bones]
        self.tail = {b.name: b.tail_local.copy() for b in arm.data.bones}
        self.max_err = 0.0
        self.prev = {}

    def begin(self):
        self.pose = {}

    def head(self, b):
        p = self.parent[b]
        return self.pose[p] @ (self.rest[p].inverted() @ self.rest[b].translation) if p else self.rest[b].translation.copy()

    def set_abs(self, b, q, offset=None):
        """q: 休止姿勢からのアーマチュア空間での回転"""
        m = (q.to_matrix() @ self.rest[b].to_3x3()).to_4x4()
        m.translation = self.head(b) + (offset or Vector())
        self.pose[b] = m

    def delta(self, b):
        return (self.pose[b].to_3x3() @ self.rest[b].to_3x3().inverted()).to_quaternion()

    def set_rel(self, b, rx=0, ry=0, rz=0, offset=None):
        q = Quaternion((0, 0, 1), rz) @ Quaternion((0, 1, 0), ry) @ Quaternion((1, 0, 0), rx)
        p = self.parent[b]
        self.set_abs(b, (self.delta(p) @ q) if p else q, offset)

    def leg(self, upper, lower, foot, toe, joint, pitch, toe_pitch):
        """joint: つま先の付け根の目標位置, pitch: 足(中足)の前後回転, toe_pitch: つま先の回転"""
        X = Vector((1, 0, 0))
        qf = Quaternion(X, pitch)
        r = lambda b: self.rest[b].translation
        ankle = joint + qf @ (r(foot) - r(toe))
        a = self.head(upper)
        v1, v2 = r(lower) - r(upper), r(foot) - r(lower)
        l1, l2 = v1.length, v2.length
        d = ankle - a
        L = min(d.length, (l1 + l2) * 0.999)
        dn = d.normalized()
        # 膝・肘の曲がる向きは休止姿勢と同じ
        n0 = v1.cross(v2).normalized()
        n = (n0 - dn * n0.dot(dn)).normalized()
        ang = math.acos(max(-1, min(1, (l1 * l1 + L * L - l2 * l2) / (2 * l1 * L))))
        d1 = Quaternion(n, -ang) @ dn
        knee = a + d1 * l1
        d2 = (a + dn * L - knee).normalized()

        def align(v0, v):
            B0 = Matrix((v0.normalized(), n0, v0.normalized().cross(n0))).transposed()
            B1 = Matrix((v.normalized(), n, v.normalized().cross(n))).transposed()
            return (B1 @ B0.inverted()).to_quaternion()

        self.set_abs(upper, align(v1, d1))
        self.set_abs(lower, align(v2, d2))
        self.set_abs(foot, qf)
        self.set_abs(toe, Quaternion(X, toe_pitch))
        self.max_err = max(self.max_err, (self.head(toe) - joint).length)

    def key(self, frame):
        for b in self.order:
            p = self.parent[b]
            if p:
                basis = self.rest[b].inverted() @ self.rest[p] @ self.pose[p].inverted() @ self.pose[b]
            else:
                basis = self.rest[b].inverted() @ self.pose[b]
            pb = self.arm.pose.bones[b]
            loc, q, _ = basis.decompose()
            if b in self.prev and self.prev[b].dot(q) < 0:
                q.negate()
            self.prev[b] = q.copy()
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame, group=b)
            if b in ("Root", "Hips"):
                pb.location = loc
                pb.keyframe_insert("location", frame=frame, group=b)


LEGS = {}
for _s in ("L", "R"):
    LEGS["F" + _s] = [f"{b}.{_s}" for b in ("UpperArm", "Forearm", "Hand", "FrontToe")]
    LEGS["H" + _s] = [f"{b}.{_s}" for b in ("Thigh", "Shin", "Foot", "HindToe")]


def new_action(arm, name):
    arm.animation_data_create()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    return act


def make_idle(ps, arm):
    act = new_action(arm, "Idle")
    ps.prev = {}
    n = 120
    # 三面図の側面と同じく、奥(右)の脚を少し前に置いた立ち姿
    offs = {"FL": 0, "FR": -16 * K, "HL": 0, "HR": -58 * K}
    for fr in range(0, n + 1, 4):
        a = 2 * math.pi * fr / n
        br = math.sin(2 * a)                      # 呼吸 (4秒に2回)
        ps.begin()
        ps.set_rel("Root")
        ps.set_rel("Hips", offset=Vector((0.004 * math.sin(a), 0, -0.003 + 0.0015 * br)))
        ps.set_rel("Spine1", rx=0.006 * br)
        ps.set_rel("Spine2", rx=0.006 * br)
        ps.set_rel("Chest", rx=-0.012 * br)
        ps.set_rel("Neck1", rx=0.010 * br, rz=0.02 * math.sin(a))
        ps.set_rel("Neck2", rx=0.012 * br, rz=0.03 * math.sin(a))
        ps.set_rel("Head", rx=-0.010 * br, rz=0.05 * math.sin(a), ry=0.012 * math.sin(a))
        flick = math.exp(-((fr - 76) / 4.0)**2)
        ps.set_rel("Ear.L", rz=0.03 * math.sin(a), rx=-0.02 * br)
        ps.set_rel("Ear.R", rz=0.28 * flick, rx=0.10 * flick)
        for i in range(4):
            ps.set_rel(f"Tail{i + 1}", rz=0.05 * math.sin(a - 0.6 * i), rx=0.010 * math.sin(2 * a - 0.5 * i))
        for s in "LR":
            ps.set_rel("Shoulder." + s)
        for k, bones in LEGS.items():
            j = ps.rest[bones[3]].translation + Vector((0, offs[k], 0))
            ps.leg(*bones, j, 0.10 if k == "HR" else 0.0, 0.0)
        ps.key(fr + 1)
    return act


def make_walk(ps, arm):
    """側対の4拍歩行 (左後→左前→右後→右前)。その場歩き。"""
    act = new_action(arm, "Walk")
    ps.prev = {}
    n, stride, duty = 32, 0.40, 0.64
    phase = {"HL": 0.0, "FL": 0.25, "HR": 0.5, "FR": 0.75}
    sm = lambda x: x * x * (3 - 2 * x)
    for fr in range(0, n + 1):
        u = fr / n
        a = 2 * math.pi * u
        ps.begin()
        ps.set_rel("Root")
        ps.set_rel("Hips", rz=0.05 * math.cos(a), ry=0.03 * math.sin(a),
                   offset=Vector((0, 0, -0.020 + 0.006 * math.cos(2 * a + 0.6))))
        ps.set_rel("Spine1", rz=-0.03 * math.cos(a), ry=-0.015 * math.sin(a))
        ps.set_rel("Spine2", rz=-0.04 * math.cos(a), ry=-0.015 * math.sin(a))
        ps.set_rel("Chest", rz=-0.02 * math.cos(a - .3), rx=0.012 * math.cos(2 * a))
        ps.set_rel("Neck1", rz=0.02 * math.cos(a), rx=0.06 + 0.025 * math.cos(2 * a + 0.8))
        ps.set_rel("Neck2", rz=0.01 * math.cos(a), rx=0.06 + 0.02 * math.cos(2 * a + 0.8))
        ps.set_rel("Head", rx=-0.11 - 0.04 * math.cos(2 * a + 0.8), rz=0.01 * math.cos(a))
        for s in "LR":
            ps.set_rel("Ear." + s, rx=0.03 * math.cos(2 * a))
        for i in range(4):
            ps.set_rel(f"Tail{i + 1}", rz=0.09 * math.sin(a - 0.7 * i), rx=0.03 * math.cos(2 * a - 0.6 * i))
        for k, bones in LEGS.items():
            f = (u - phase[k]) % 1.0
            front = k[0] == "F"
            bias = -0.03 if front else -0.045
            if f < duty:                          # 接地: 一定速度で後ろへ
                g = f / duty
                y, z = -stride / 2 + stride * g, 0.0
                push = sm(max(0.0, (g - 0.55) / 0.45))
                pitch = (-0.16 if front else -0.10) * (1 - g) + (0.75 if front else 0.55) * push
                toe = 0.0
            else:                                 # 遊脚: 持ち上げて前へ
                g = (f - duty) / (1 - duty)
                y = stride / 2 - stride * sm(g)
                z = (0.075 if front else 0.065) * math.sin(math.pi * g)**1.3
                p0, p1 = (0.75, -0.16) if front else (0.55, -0.10)
                pitch = p0 + (p1 - p0) * sm(g) + (0.55 if front else 0.30) * math.sin(math.pi * g)
                toe = 0.75 * math.sin(math.pi * min(1, g * 1.15))
            if front:
                sw = math.cos(2 * math.pi * f)
                ps.set_rel("Shoulder." + k[1], rx=-0.16 * -(y / (stride / 2)))
            j = ps.rest[bones[3]].translation + Vector((0, y + bias, z))
            ps.leg(*bones, j, pitch, toe)
        ps.key(fr + 1)
    return act


# ---------------------------------------------------------------- 描画
def composite(path):
    import OpenImageIO as oiio
    a = oiio.ImageBuf(path).get_pixels(oiio.FLOAT)
    return a[..., :3] + (1 - a[..., 3:4]), a[..., 3]


def save_png(path, arr):
    import OpenImageIO as oiio
    b = oiio.ImageBuf(oiio.ImageSpec(arr.shape[1], arr.shape[0], 3, oiio.UINT8))
    b.set_pixels(oiio.ROI(), np.ascontiguousarray(arr[..., :3], np.float32))
    b.write(path)


def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    wd = bpy.data.worlds.new("PreviewWorld")
    sc.world = wd
    bg = wd.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (1, 1, 1, 1)
    bg.inputs[1].default_value = 0.62
    for nm, e, rot in (("KeySun", 1.35, (50, 0, 35)), ("SideSun", 0.55, (65, 0, 100)), ("BackSun", 0.7, (55, 0, 200))):
        l = bpy.data.objects.new(nm, bpy.data.lights.new(nm, "SUN"))
        l.data.energy = e
        l.data.angle = 0.3
        l.rotation_euler = [math.radians(q) for q in rot]
        sc.collection.objects.link(l)


def camera(name, loc, target, ortho=None, lens=60):
    d = bpy.data.cameras.new(name)
    o = bpy.data.objects.new(name, d)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        d.type, d.ortho_scale = "ORTHO", ortho
    else:
        d.lens = lens
    return o


def shoot(cam, res, name):
    sc = bpy.context.scene
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    path = os.path.join(PREVIEW, name)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    rgb, al = composite(path)
    save_png(path, rgb)
    return rgb, al


def make_cameras():
    zc = (GROUND - 360) * K
    full = 1280 * K
    ys = (640 - P0) * K
    cams = {
        "front": camera("CamFront", ((640 - 198) * K, -6, zc), ((640 - 198) * K, 0, zc), full),
        "side": camera("CamSide", (6, ys, zc), (0, ys, zc), full),
        "back": camera("CamBack", ((1106 - 640) * K, 6, zc), ((1106 - 640) * K, 0, zc), full),
        "three_quarter": camera("CamThreeQuarter", (2.7, -3.3, 1.35), (0.0, -0.06, 0.54), lens=80),
        "three_quarter_back": camera("CamThreeQuarterBack", (2.7, 3.2, 1.45), (0.0, 0.0, 0.52), lens=80),
        "head": camera("CamHead", (1.0, -2.2, 1.15), (0.02, -0.50, 0.93), lens=95),
    }
    return cams


def previews(arm, cams, idle, walk):
    import OpenImageIO as oiio
    sc = bpy.context.scene
    ad = arm.animation_data

    def use(act, frame):
        ad.action = act
        if act.slots:
            ad.action_slot = act.slots[0]
        sc.frame_set(frame)

    use(idle, 1)
    S2 = 2
    res = (1280 * S2, 720 * S2)
    sheet, alpha = np.ones((720 * S2, 1280 * S2, 3)), np.zeros((720 * S2, 1280 * S2))
    crop = {"front": (0, 330), "side": (330, 1015), "back": (1015, 1280)}
    single = {"front": (50, 346), "side": (330, 1040), "back": (958, 1254)}
    for v, (x0, x1) in crop.items():
        rgb, al = shoot(cams[v], res, v + ".png")
        sheet[:, x0 * S2:x1 * S2], alpha[:, x0 * S2:x1 * S2] = rgb[:, x0 * S2:x1 * S2], al[:, x0 * S2:x1 * S2]
        q0, q1 = single[v]
        save_png(os.path.join(PREVIEW, v + ".png"), rgb[40 * S2:650 * S2, q0 * S2:q1 * S2])
    save_png(os.path.join(PREVIEW, "turnaround.png"), sheet)
    shoot(cams["three_quarter"], (1400, 1100), "three_quarter.png")
    shoot(cams["three_quarter_back"], (1400, 1100), "three_quarter_back.png")
    shoot(cams["head"], (1200, 1000), "head.png")
    if os.path.exists(REFERENCE):
        ref = oiio.ImageBuf(REFERENCE).get_pixels(oiio.FLOAT)[..., :3]
        small = (sheet[0::2, 0::2] + sheet[1::2, 0::2] + sheet[0::2, 1::2] + sheet[1::2, 1::2]) / 4
        save_png(os.path.join(PREVIEW, "comparison.png"), np.concatenate([ref, np.full((6, 1280, 3), .6), small]))
        # 影絵の重ね合わせ: 灰=一致 赤=参考だけ 青=モデルだけ
        rm, mm = ref.min(-1) < 0.88, alpha[::2, ::2] > 0.5
        ov = np.ones((720, 1280, 3))
        ov[rm & mm], ov[rm & ~mm], ov[~rm & mm] = (.72, .72, .72), (.9, .2, .2), (.2, .4, .95)
        save_png(os.path.join(PREVIEW, "silhouette_overlay.png"), ov)
        for v, (x0, x1) in crop.items():
            a_, b_ = rm[:, x0:x1], mm[:, x0:x1]
            print(f"IOU_{v}={(a_ & b_).sum() / (a_ | b_).sum():.3f}")
    # 歩きの連続コマ
    tiles = []
    wc = camera("CamWalk", (6, -0.03, 0.56), (0, -0.03, 0.56), 1.6)
    for f in range(1, 33, 4):
        use(walk, f)
        tiles.append(shoot(wc, (480, 400), "_tmp.png")[0])
    os.remove(os.path.join(PREVIEW, "_tmp.png"))
    save_png(os.path.join(PREVIEW, "walk_frames.png"), np.concatenate([np.concatenate(tiles[:4], 1), np.concatenate(tiles[4:], 1)]))
    use(idle, 1)


# ---------------------------------------------------------------- 書き出し
def export(obj, arm, idle, walk):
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
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "wolf.glb"), export_format="GLB", use_selection=True,
                              export_animations=True, export_animation_mode="NLA_TRACKS", export_yup=True)
    for tr in ad.nla_tracks:
        tr.mute = True
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, "wolf.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"},
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                             bake_anim_simplify_factor=0.0, axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
                             mesh_smooth_type="FACE", path_mode="COPY", embed_textures=True)
    ad.action = idle
    if idle.slots:
        ad.action_slot = idle.slots[0]
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "wolf.blend"))


def main():
    os.makedirs(PREVIEW, exist_ok=True)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    bpy.context.preferences.filepaths.save_version = 0
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, 121

    h, charts, base_faces = build_mesh()
    img = make_texture(charts, 1024 if "--draft" in sys.argv else 2048)
    obj = to_object(h, base_faces, make_material(img))
    arm = make_armature()
    obj.parent = arm
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm

    ps = Poser(arm)
    idle = make_idle(ps, arm)
    print(f"IK_ERR_IDLE={ps.max_err:.5f}")
    ps.max_err = 0
    walk = make_walk(ps, arm)
    print(f"IK_ERR_WALK={ps.max_err:.5f}")
    for act in (idle, walk):
        act.use_cyclic = True
        act.use_frame_range = True
        act.frame_start, act.frame_end = (1, 121) if act is idle else (1, 33)

    setup_render()
    cams = make_cameras()
    me = obj.data
    me.calc_loop_triangles()
    tuft = 0
    for p in me.polygons:
        u = me.uv_layers[0].data[p.loop_start].uv
        if u[1] < 0.125:
            tuft += p.loop_total - 2
    print(f"TRIANGLES={len(me.loop_triangles)} (swatch-colored parts={tuft}) VERTS={len(me.vertices)} BONES={len(arm.data.bones)}")
    if "--no-render" not in sys.argv:
        previews(arm, cams, idle, walk)
    export(obj, arm, idle, walk)
    print(f"BUILD_SECONDS={time.time() - T_START:.1f}")


if __name__ == "__main__":
    main()
