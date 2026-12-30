"""
三面図の「少年」モデルを Blender で生成する。

使い方:
  blender -b --python assets/models/boy-claude/create_boy.py
  blender -b --python assets/models/boy-claude/create_boy.py -- --reference path/to/boy_turnaround.jpg

出力 (このスクリプトと同じフォルダ):
  boy.blend / boy.fbx / boy.glb / textures/boy_basecolor.png
  preview/*.png   (render_preview.py が担当)

座標の考え方:
  形はすべて「三面図のピクセル」で書く。(x, Y, y)
    x : 正面図の中心 (x=253.5px) からの距離。+ が画面右 = キャラクターの左手側 = Blender +X
    Y : 側面図の x=636px からの距離。- が前 = Blender -Y
    y : 画像の縦座標そのまま。641 が地面
  最後に 1px = S メートルで実寸へ変換する。
"""

from __future__ import annotations

import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, OUT_DIR)

GROUND = 641.0
HEIGHT_M = 1.45
S = HEIGHT_M / (GROUND - 46.0)
TEX = 2048  # 出力テクスチャの一辺。内部では 2 倍で塗って縮小する
FPS = 30


# ------------------------------------------------------------------ 数学の道具
def P(x, Y, y):
    return np.array([x, Y, GROUND - y], float)


def ss(a, b, v):
    """a から b へ 0→1 で変わる smoothstep (a > b でもよい)"""
    t = np.clip((np.asarray(v, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def pchip(xs, ys):
    """行き過ぎのない 3 次補間。寸法表 (点列) を滑らかな関数にする"""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    h, d = np.diff(xs), np.diff(ys) / np.diff(xs)
    m = np.zeros(len(xs))
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]

    def f(x):
        x = np.clip(np.asarray(x, float), xs[0], xs[-1])
        i = np.clip(np.searchsorted(xs, x, "right") - 1, 0, len(h) - 1)
        t = (x - xs[i]) / h[i]
        return ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h[i] * m[i]
                + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])
    return f


def table(d):
    k = sorted(d)
    return pchip(k, [d[i] for i in k])


def spline(pts, n):
    """制御点を通る曲線を等間隔 n 点で返す"""
    pts = np.asarray(pts, float)
    q = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
    out = []
    for i in range(1, len(q) - 2):
        for t in np.linspace(0, 1, 16, endpoint=False):
            a, b, c, d = q[i - 1:i + 3]
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                              + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(pts[-1])
    out = np.array(out)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))]
    u = np.linspace(0, L[-1], n)
    return np.stack([np.interp(u, L, out[:, k]) for k in range(out.shape[1])], 1)


def spow(v, p):
    return np.sign(v) * np.abs(v) ** p


# ------------------------------------------------------------------ メッシュ組み立て
class Builder:
    """格子状の面だけでメッシュを作る。UV は格子から直接決まる"""

    def __init__(self):
        self.v, self.w = [], []
        self.f, self.fuv, self.fisl, self.first = [], [], [], []
        self.isl, self.keys = [], {}

    def add(self, pts, wf):
        pts = np.asarray(pts, float)
        base = len(self.v)
        flat = pts.reshape(-1, 3)
        for p in flat:
            self.v.append(p)
            self.w.append(wf(p))
        return np.arange(base, base + len(flat)).reshape(pts.shape[:-1])

    def surf(self, idx, part, closed=False, skip=None, out=None, dens=1.0, key=None):
        """idx: 行×列の頂点番号。closed: 列方向に輪。out: 外向きの目安 (無ければ各行の中心から外)
        key: 同じ key の面は UV とテクスチャを共有 (左右対称の部品)"""
        idx = np.asarray(idx)
        if closed:
            idx = np.hstack([idx, idx[:, :1]])
        V = np.array(self.v)[idx]
        R, C = idx.shape
        cu = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V, axis=1), axis=2).mean(0))]
        rv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V, axis=0), axis=2).mean(1))]
        first = key is None or key not in self.keys
        if first:
            self.isl.append(dict(part=part, w=max(cu[-1], .5) * dens, h=max(rv[-1], .5) * dens))
            isl = len(self.isl) - 1
            if key is not None:
                self.keys[key] = isl
        else:
            isl = self.keys[key]
        a, b = cu / cu[-1], rv / rv[-1]
        quads, uvs, score = [], [], 0.0
        for r in range(R - 1):
            mid = V[r:r + 2, :C - 1 if closed else C].reshape(-1, 3).mean(0)
            for c in range(C - 1):
                if skip and (r, c) in skip:
                    continue
                q = [(r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c)]
                keep = [k for k in range(4) if idx[q[k]] != idx[q[k - 1]]]
                if len(keep) < 3:
                    continue
                p = [V[k] for k in q]
                n = np.cross(p[2] - p[0], p[3] - p[1])
                score += n @ ((sum(p) / 4 - mid) if out is None else np.asarray(out, float))
                quads.append([int(idx[q[k]]) for k in keep])
                uvs.append([(a[q[k][1]], b[q[k][0]]) for k in keep])
        for q, u in zip(quads, uvs):
            self.f.append(q if score > 0 else q[::-1])
            self.fuv.append(u if score > 0 else u[::-1])
            self.fisl.append(isl)
            self.first.append(first)
        return idx

    def tube(self, rings, wf, part, cap0=False, cap1=False, **kw):
        rings = np.asarray(rings, float)
        idx = self.add(rings, wf)
        n = rings.shape[1]
        if cap0:
            idx = np.vstack([np.full((1, n), self.add(rings[:1].mean(1), wf)[0]), idx])
        if cap1:
            idx = np.vstack([idx, np.full((1, n), self.add(rings[-1:].mean(1), wf)[0])])
        self.surf(idx, part, closed=True, **kw)
        return idx

    def prune(self):
        """どの面にも使われていない頂点 (袖ぐりの内側など) を捨てる"""
        used = sorted({i for f in self.f for i in f})
        new = {o: n for n, o in enumerate(used)}
        self.v, self.w = [self.v[i] for i in used], [self.w[i] for i in used]
        self.f = [[new[i] for i in f] for f in self.f]

    def bvh(self, parts):
        ids = {i for i, d in enumerate(self.isl) if d["part"] in parts}
        return BVHTree.FromPolygons([Vector(p) for p in self.v],
                                    [f for f, i in zip(self.f, self.fisl) if i in ids])


# ------------------------------------------------------------------ ウェイト
def mix(*pairs):
    d = {}
    for n, w in pairs:
        if w > 1e-3:
            d[n] = d.get(n, 0) + float(w)
    t = sum(d.values())
    return {k: v / t for k, v in d.items()}


def only(name):
    return lambda p: {name: 1.0}


def w_torso(p):
    x, y = p[0], GROUND - p[2]
    sp, ch = ss(345, 312, y), ss(290, 250, y)
    arm = ss(46, 74, abs(x)) * ss(278, 250, y)
    leg = 0.45 * ss(350, 372, y)
    left = ss(-18, 18, x)
    sd = "L" if x > 0 else "R"
    body = 1 - arm
    return mix(("Hips", body * (1 - sp) * (1 - leg)), ("UpperLeg.L", body * (1 - sp) * leg * left),
               ("UpperLeg.R", body * (1 - sp) * leg * (1 - left)),
               ("Spine", body * sp * (1 - ch)), ("Chest", body * ch), ("UpperArm." + sd, arm))


def w_shorts(p):
    x, y = p[0], GROUND - p[2]
    leg = ss(362, 408, y)
    left = ss(-9, 9, x)
    return mix(("Hips", 1 - leg), ("UpperLeg.L", leg * left), ("UpperLeg.R", leg * (1 - left)))


# ------------------------------------------------------------------ 骨の位置 (左側。右は反転)
J_SH = P(49, 12, 221)
J_WR = P(150.5, 10, 322)
ARM_DIR = (J_WR - J_SH) / np.linalg.norm(J_WR - J_SH)
ARM_LEN = float(np.linalg.norm(J_WR - J_SH))
ELBOW_S = 80.0
J_EL = J_SH + ARM_DIR * ELBOW_S + np.array([0, 1.5, 0])
HAND_DIR = np.array([0.70, -0.10, -0.71]); HAND_DIR /= np.linalg.norm(HAND_DIR)
FING_DIR = np.array([0.57, -0.08, -0.82]); FING_DIR /= np.linalg.norm(FING_DIR)
J_HIP, J_KNEE, J_ANK = P(30, 0, 373), P(43, 5, 477), P(51, 15, 583)
BOOT_X, BOOT_ROT = 53.5, math.radians(24)
FINGERS = [("Index", -12.0, 41), ("Middle", -4.0, 45), ("Ring", 4.0, 42), ("Pinky", 11.6, 35)]
THUMB = [P(158, 1, 336), P(163, -11, 351), P(165, -19, 364), P(165.5, -23, 376)]


def finger_pts(off, length):
    root = J_WR + HAND_DIR * (30 - abs(off + 2) * 0.35) + np.array([0, off, 0])
    d = FING_DIR + np.array([0, off * 0.006, 0])
    d /= np.linalg.norm(d)
    curl = np.array([-0.10, 0, -0.03])
    return np.array([root, root + d * length * .36, root + (d + curl * .5) * length * .7,
                     root + (d + curl) * length])


def mir(p, s):
    return np.array([p[0] * s, p[1], p[2]])


# ------------------------------------------------------------------ 胴体の断面表
T_W = table({187: 24, 191: 33, 194: 43, 197: 50, 200: 54, 204: 55.8, 212: 56.5, 230: 56, 256: 54, 284: 52.5, 300: 54.5,
             313: 58.5, 320: 57, 326: 54.5, 345: 55, 352: 58.5, 368: 59.5})
T_F = table({187: -18, 191: -22, 195: -26, 199: -29, 203: -31, 212: -32.5, 230: -35, 260: -39, 300: -43,
             316: -45, 326: -42, 345: -42, 352: -43, 368: -44})
T_B = table({187: 25, 191: 29, 195: 33, 199: 36, 203: 38, 220: 41, 240: 40.5, 260: 39, 284: 36, 306: 39,
             316: 38, 326: 33, 345: 33, 352: 38, 368: 39})
T_N = 2.6
OPEN = table({187: 14, 195: 19, 205: 18.5, 213: 18, 325: 25, 368: 29})


def ell(w, yf, yb, phi, n=2.4, yc=None):
    """前後で奥行きの違うスーパー楕円。phi=0 が +X、-90° が前"""
    c, s = np.cos(phi), np.sin(phi)
    yc = (yf + yb) / 2 + 2 if yc is None else yc
    d = np.where(s < 0, yc - yf, yb - yc)
    return w * spow(c, 2 / n), yc + d * spow(s, 2 / n)


def torso_pt(phi, y, off=0.0):
    x, Y = ell(T_W(y) + off, T_F(y) - off, T_B(y) + off, phi, T_N)
    return P(float(x), float(Y), y)


def torso_phi(x, y):
    """前面で横位置が x になる角度"""
    return -math.acos(min(.999, (min(x, T_W(y) * .8) / T_W(y)) ** (T_N / 2)))


# ------------------------------------------------------------------ 部品
def build_head(B):
    # 1 行 = 1 周。前(Y,y) 後(Y,y) 横幅 横の高さ
    rows = [
        (-14, 207, 24, 197, 18.0, 202), (-12.5, 192, 21, 184, 16.3, 189), (-12, 181, 20, 172, 16.5, 178),
        (-16, 176.5, 24, 162, 18.0, 172.5), (-27, 175.2, 30, 152, 21, 169), (-35, 174.6, 37, 142, 24.5, 164.5),
        (-39.5, 172.2, 41, 135, 28.6, 159.5), (-41, 168.5, 43, 130, 31.4, 155.5), (-41.2, 164.5, 44, 127, 33.2, 152.5),
        (-42.3, 161, 45, 124, 34.3, 150), (-44.0, 158.6, 45.5, 122, 34.9, 148), (-43.6, 156.4, 46, 120, 35.3, 146.5),
        (-44.6, 154.2, 46, 118, 35.6, 145), (-44.2, 151.5, 46, 116, 35.8, 143), (-44.0, 149, 46, 114, 36, 141),
        (-44, 146.3, 46, 112, 36.1, 139), (-44, 143.2, 46, 110, 36.2, 137), (-44, 140, 46, 108, 36.3, 135),
        (-43.7, 136.5, 46, 106, 36.4, 132.5), (-43.3, 133, 46, 104, 36.4, 130), (-43.2, 129.5, 46, 102, 36.5, 127),
        (-43.4, 126, 46, 100, 36.6, 124), (-43.9, 122.5, 46, 98, 36.7, 121), (-44.2, 118.5, 46, 96, 36.8, 117.5),
        (-44, 114, 45, 94, 37, 113.5), (-43, 108, 44, 92, 37, 108), (-41, 100, 42, 88, 36.5, 100), (-36, 90, 38, 84, 34, 90)]
    nf, nb = 30, 14
    # 顔の中央ほど列を細かく
    t = np.linspace(-1, 1, nf + 1)
    front = -math.pi / 2 + math.pi / 2 * (0.62 * t + 0.38 * t ** 3)
    phi = np.r_[front, np.linspace(0, math.pi, nb + 1)[1:-1]]
    nose_a = table({126: 0, 131: 1.6, 137: 4.6, 141: 7.6, 143.5: 8.6, 146.3: 6.6, 149: 1.6, 151.5: 0})
    nose_s = table({126: 4.2, 134: 4.4, 141: 5.6, 146: 7.0, 151: 6.5})
    pts = np.zeros((len(rows), len(phi), 3))
    for r, (yf, hf, yb, hb, w, hs) in enumerate(rows):
        x, Y = ell(w, yf, yb, phi, 2.25, -4 if r > 3 else 3)
        s = np.sin(phi)
        y = hs + np.where(s < 0, hf - hs, hb - hs) * np.abs(s) ** 1.7
        fr = np.clip(-s, 0, 1)
        if r > 3:
            sg = nose_s(y)
            Y = Y - fr * nose_a(y) * np.exp(-np.abs(x / sg) ** 2.2)
            Y = Y + fr * 1.9 * np.exp(-((np.abs(x) - 18) / 9) ** 2 - ((y - 129) / 6) ** 2)      # 眼窩
            Y = Y - fr * 0.9 * np.exp(-((np.abs(x) - 17) / 11) ** 2 - ((y - 117) / 4) ** 2)     # 眉
            Y = Y + fr * 1.0 * np.exp(-(x / 13) ** 2 - ((y - 156.4) / 1.3) ** 2)                 # 口の線
            Y = Y + fr * 0.8 * np.exp(-(x / 9) ** 2 - ((y - 163.5) / 2.0) ** 2)                  # 下唇の下
        pts[r] = np.stack([x, Y, GROUND - y], 1)
    n = len(phi)
    wr = [dict(Chest=.6, Neck=.4), dict(Neck=1.0), dict(Neck=.75, Head=.25), dict(Neck=.35, Head=.65)]
    it = iter(range(len(rows) * n))
    B.surf(B.add(pts, lambda p: (lambda r: wr[r] if r < 4 else {"Head": 1.0})(next(it) // n)),
           "head", closed=True, dens=2.3)

    # 耳: 外周→縁→くぼみ の同心リング
    for sd in (1, -1):
        out = [(0, -9), (3, -12), (7.5, -14.5), (12, -14), (15.5, -10.5), (16.6, -4.5), (15.2, 2), (12, 8), (8.5, 12.5),
               (4.5, 14.8), (1, 13.5), (-1, 9), (-1.5, 3), (-1, -4)]
        o = np.array(out, float)
        c = np.array([6.5, 0.0])
        def ring(scale, lift):
            res = []
            for q in o:
                u = c + (q - c) * scale
                flare = 0.86 * max(0, u[0])            # 後ろほど頭から離れる
                res.append([sd * (34.2 + flare + lift), 3 + u[0] * .88, GROUND - (136.5 + u[1])])
            return res
        rings = [ring(.72, -5.5), ring(.95, -2.0), ring(1.0, 0.2), ring(.93, 1.7), ring(.78, 1.2), ring(.60, -1.2), ring(.3, -2.0)]
        B.tube(rings, only("Head"), "ear", cap1=True, dens=2.0, key="ear", out=(sd, -.3, 0))


# 髪のボリューム (房の先を除いた輪郭)
H_W = table({61: 4, 64: 17, 70: 31, 78: 42, 88: 50, 98: 53, 110: 52, 122: 47, 134: 43, 146: 38.5, 156: 31, 166: 23})
H_F = table({61: 0, 64: -14, 70: -32, 80: -46, 90: -52, 100: -54, 112: -53, 122: -48, 166: -20})
H_B = table({61: 12, 64: 19, 70: 30, 78: 42, 88: 51, 98: 56, 112: 56, 124: 52, 134: 45, 146: 37, 156: 29, 166: 23})


def hair_pt(phi, y, off=0.0):
    x, Y = ell(H_W(y) + off, H_F(y) - off, H_B(y) + off, phi, 2.1, 4)
    return P(float(x), float(Y), y)


def build_hair(B):
    # 地肌を隠すキャップ
    deg = np.radians
    n = 32
    phis = np.linspace(-math.pi, math.pi, n, endpoint=False)
    bound = table({-181: 121, -165: 134, -157: 127, -148: 115, -138: 105, -120: 98, -90: 92, -60: 98, -42: 105, -32: 115, -23: 127,
                   -15: 134, 2: 119, 13: 121, 24: 141, 36: 152, 52: 160, 90: 165, 128: 160, 144: 152, 156: 141, 167: 121, 178: 119, 181: 121})
    rows = 10
    pts = np.zeros((rows, n, 3))
    for c, ph in enumerate(phis):
        yb = float(bound(math.degrees(ph)))
        for r in range(rows):
            t = r / (rows - 1)
            y = 62.5 + (yb - 62.5) * t ** 1.25
            pts[r, c] = hair_pt(ph, y, (-4.0 + 2.5 * float(ss(118, 135, y))) if r < rows - 1 else -7.0)
    B.tube(pts, only("Head"), "haircap", cap0=True, dens=.7)

    prof = pchip([0, .12, .42, .7, .88, 1], [.6, .85, 1, .78, .40, 0.02])
    thk = pchip([0, .4, .8, 1], [.5, .8, .55, .05])
    sec = np.array([(-1, 0), (-.55, .72), (0, 1), (.55, .72), (1, 0), (0, -.55)])
    ctr = P(0, 4, 112)

    def lock(ctrl, w, th=4.0, part="hair", n=9):
        path = spline([P(*c) for c in ctrl], n)
        tan = np.gradient(path, axis=0)
        rings = []
        for i in range(n):
            t = i / (n - 1)
            T = tan[i] / np.linalg.norm(tan[i])
            N = path[max(0, min(i, n - 3))] - ctr
            N -= T * (N @ T)
            N /= np.linalg.norm(N)
            Sd = np.cross(T, N)
            hw = w * 1.3 / 2 * float(prof(t))
            # 房の両縁を頭の丸みに沿って沈め、隣の房と重ねる
            rings.append([path[i] + Sd * a * hw + N * (b * th * float(thk(t)) - (a * hw) ** 2 / 95) for a, b in sec])
        B.tube(rings, only("Head"), part, cap1=True, dens=.75)

    def flow(p0, y0, p1, y1, w, flare=5, curl=2, off=-1.0, th=4.0, part="hair"):
        """髪の表面に沿って (角度 p0, 高さ y0) から (p1, y1) へ流れ、先が外へはねる房"""
        ctrl = []
        for t in (0, .33, .66, 1):
            y = y0 + (y1 - y0) * (t if t < 1 else 1)
            q = hair_pt(math.radians(p0 + (p1 - p0) * t), y, off + (flare if t == 1 else 1.5 * math.sin(math.pi * t)))
            ctrl.append((q[0], q[1], GROUND - q[2] - (curl if t == 1 else 0)))
        lock(ctrl, w, th, part)

    # 1) えり足 (いちばん下、暗い)
    for p, y1 in ((38, 150), (52, 159), (66, 164.5), (80, 166.5), (94, 165.5), (108, 166.5), (122, 160), (138, 151)):
        flow(p + (90 - p) * .1, 118, p, y1, 17, flare=-1, curl=0, off=-2, th=3.5, part="hairlow")
    # もみあげと耳の上
    for m in (0, 1):
        f = (lambda a: -180 - a) if m else (lambda a: a)
        flow(f(-24), 100, f(-13), 139.5, 13, flare=-9, curl=0, off=-3, th=3.2, part="hairlow")
        flow(f(-38), 86, f(-28), 121, 15, flare=-4, curl=0, off=-1, th=3.2)
        flow(f(-8), 96, f(-7), 125, 17, flare=-2, curl=0, off=-2, th=3.5, part="hairlow")
        flow(f(10), 96, f(13), 124, 17, flare=-1, curl=0, off=-2, th=3.5, part="hairlow")
        flow(f(20), 98, f(23), 143, 15, flare=-3, curl=0, off=-2, th=3.5, part="hairlow")
        flow(f(29), 98, f(33), 149, 17, flare=-1, curl=0, off=-2, th=3.5, part="hairlow")
    # 2) 中段: 横と後ろの外はね
    for p0, y0, p1, y1, w, fl in (
            # 隣どうしで長さと高さを変えて、松かさ状にそろわないようにする
            (-8, 78, -14, 116, 18, 4), (10, 76, 3, 119, 20, 7), (26, 76, 21, 124, 20, 5), (44, 76, 38, 137, 22, 4),
            (60, 76, 55, 147, 22, 3), (78, 76, 74, 153, 23, 2), (98, 76, 95, 151, 23, 2), (118, 76, 120, 148, 22, 3),
            (136, 76, 141, 138, 21, 4), (152, 76, 158, 125, 20, 5), (170, 76, 177, 119, 20, 7), (186, 78, 193, 116, 18, 4)):
        flow(p0, y0, p1, y1, w, flare=fl, curl=1)
    # 3) 上段: つむじ (+20, +17) から放射
    for p1, y1, w, fl, cu in ((-6, 102, 22, 10, 3), (14, 89, 20, 9, 4), (30, 112, 23, 7, 2), (50, 122, 25, 9, 2), (66, 97, 21, 11, 4),
                              (80, 131, 27, 6, 0), (100, 126, 27, 7, 1), (116, 100, 22, 11, 3), (130, 124, 26, 8, 1),
                              (152, 113, 25, 9, 2), (176, 101, 23, 12, 3), (194, 89, 21, 10, 3)):
        e = hair_pt(math.radians(p1), y1, min(fl, 6) + 2)
        m2 = hair_pt(math.radians(p1), y1 - 14, 5)
        m1 = (hair_pt(math.radians(p1), 72, 4) + P(20, 17, 64)) / 2
        lock([(20, 17, 70), (m1[0], m1[1], min(70, GROUND - m1[2])), (m2[0], m2[1], GROUND - m2[2]),
              (e[0], e[1], y1 - cu)], w, 4.5)
    # 4) 前髪 (三面図の先端位置から)
    for c, w in (
            ([(12, 0, 66), (0, -36, 73), (-15, -57, 92), (-26, -56, 115)], 21),
            ([(14, 0, 65), (8, -38, 73), (1, -59, 94), (-9, -58, 121)], 22),
            ([(16, 0, 66), (15, -38, 73), (13, -57, 91), (4, -57, 114)], 19),
            ([(10, 0, 66), (-10, -34, 73), (-27, -49, 90), (-34, -43, 111)], 21),
            ([(6, 2, 65), (-18, -26, 72), (-39, -34, 89), (-45, -20, 119)], 21),
            ([(20, 0, 68), (26, -30, 75), (32, -46, 90), (39, -31, 109)], 19),
            ([(22, 4, 69), (33, -22, 76), (41, -33, 92), (44, -19, 120)], 20),
            ([(8, 0, 64), (0, -34, 70), (-10, -56, 84), (-17, -63, 109)], 17)):
        lock(c, w, 4.2)
    # 5) 輪郭を決める大きなはね
    for c, w, th in (
            ([(21, 17, 72), (10, 6, 62), (-7, -10, 59), (-17, -20, 46)], 24, 9),
            ([(22, 15, 78), (24, 18, 67), (21, 20, 57), (12.5, 21, 50.5)], 16, 8),
            ([(21, 18, 77), (29, 28, 69), (36, 40, 66), (44, 51, 68)], 13, 5),
            ([(14, 8, 65), (-12, -12, 62), (-37, -36, 70), (-50, -48, 62.5)], 27, 10),
            ([(16, 4, 65), (4, -26, 66), (-12, -50, 79), (-20, -65, 79)], 25, 9),
            # 横のはね (正面図の左右の輪郭)。正面から太く見えるよう厚みを持たせる
            ([(0, 4, 63), (-28, 0, 69), (-49, -3, 85), (-62, -5, 88)], 24, 10),
            ([(-18, 8, 68), (-42, 8, 80), (-54, 5, 97), (-65.5, 2, 100)], 24, 11),
            ([(-34, 14, 76), (-49, 13, 92), (-53, 10, 109), (-60.5, 7, 114)], 22, 10),
            ([(-44, 8, 90), (-50, 6, 104), (-49, 4, 116), (-52, 1, 123.5)], 18, 7),
            ([(22, 10, 67), (36, 4, 73), (48, -2, 85), (58, -4, 87.5)], 22, 9),
            ([(34, 12, 73), (47, 9, 86), (54, 5, 99), (62.5, 2, 102)], 22, 10),
            ([(42, 14, 82), (50, 12, 97), (52, 9, 111), (58, 6, 117.5)], 20, 9),
            # 後ろのはね (側面図の右の輪郭)
            ([(18, 26, 68), (14, 42, 75), (8, 55, 91), (4, 66, 95.5)], 24, 9),
            ([(4, 42, 76), (0, 54, 92), (-4, 58, 109), (-6, 66, 115)], 24, 10),
            ([(10, 48, 88), (12, 54, 106), (10, 52, 124), (10, 56.5, 134.5)], 24, 8)):
        lock(c, w, th)


def arm_s(p):
    q = np.array([abs(p[0]), p[1], p[2]])
    return float((q - J_SH) @ ARM_DIR)


def build_jacket(B):
    ys = [365, 368, 359, 351, 345, 335, 326, 319, 311, 299, 286, 271, 257, 246, 235, 224, 213, 203, 197, 194, 191, 187]
    ra, rb = ys.index(257), ys.index(203)
    half = np.radians(np.r_[np.linspace(-20, 54, 5), np.linspace(54, 90, 5)[1:]])
    pts = []
    for r, y in enumerate(ys):
        p0, p1 = torso_phi(OPEN(y), y), torso_phi(OPEN(y) + 8, y)
        if y < 200:
            p1 = p0 + .12
        h = np.r_[p0, p0, p1, np.linspace(p1, half[0], 6)[1:-1], half]
        full = np.r_[h, (math.pi - h[:-1])[::-1]]
        row = [torso_pt(f, y, -3 if r == 0 else 0) for f in full]
        for k in (0, -1):                       # 前端の折り返し (厚み)
            row[k] = row[k] + np.array([0, 4.0, 0])
        pts.append(row)
    pts = np.array(pts)
    ca, cb = 7, 11
    C = pts.shape[1]
    armholes = {}
    loop = [(ra, c) for c in range(ca, cb)] + [(r, cb) for r in range(ra, rb)] + \
           [(rb, c) for c in range(cb, ca, -1)] + [(r, ca) for r in range(rb, ra, -1)]
    angs = []
    for r, c in loop:
        u, v = (c - ca) / (cb - ca) * 2 - 1, (r - ra) / (rb - ra) * 2 - 1
        a = math.atan2(v, u)
        angs.append(a)
        Y, y = 12 + 20.5 * math.cos(a), 228.3 - 28.8 * math.sin(a)
        yc = (T_F(y) + T_B(y)) / 2 + 2
        d = yc - T_F(y) if Y < yc else T_B(y) - yc
        x = float(T_W(y) * max(.05, 1 - abs((Y - yc) / d) ** T_N) ** (1 / T_N))
        pts[r, c] = P(x, Y, y)
        pts[r, C - 1 - c] = P(-x, Y, y)
    idx = B.add(pts, w_torso)
    skip = {(r, c) for r in range(ra, rb) for c in range(ca, cb)}
    skip |= {(r, C - 2 - c) for r, c in skip}
    B.surf(idx, "jacket", skip=skip, dens=1.15)

    # 袖: 胴の穴の縁とつながっている。(上端 x,y / 下端 x,y / 奥行き)
    prof = [(64, 203, 58, 261, 22), (74.5, 212, 61.5, 264, 22.5), (86, 226, 65.5, 267, 22), (95.5, 239, 70.5, 269, 21.2)]
    cuff = [(100, 241.5, 68.5, 272.5, 22.3), (102.5, 243, 70, 275, 23), (108, 249, 75.5, 281, 23.2), (113, 256.5, 81.5, 287, 23),
            (113.5, 260.5, 85, 288.5, 21.8), (110.5, 262.5, 87, 285.5, 18.5), (103, 254, 79, 278, 17.5)]
    angs = np.array(angs)
    uni = angs[0] + np.arange(18) * 2 * math.pi / 18
    d = (uni - angs + math.pi) % (2 * math.pi) - math.pi
    for sd in (1, -1):
        rows = []
        for k, (tx, ty, bx, by, ry) in enumerate(prof + cuff):
            T_, B_ = P(tx, 12, ty), P(bx, 12, by)
            a = angs + d * min(1, (k + 1) / 3)
            rows.append([mir((T_ + B_) / 2 + (T_ - B_) / 2 * math.sin(t) + np.array([0, ry * math.cos(t), 0]), sd) for t in a])
        body = B.add(rows, w_sleeve)
        hole = np.array([idx[r, c if sd > 0 else C - 1 - c] for r, c in loop])[None]
        ns = len(prof)
        B.surf(np.vstack([hole, body[:ns]]), "sleeve", closed=True, key="sleeve", dens=1.1)
        B.surf(body[ns - 1:], "cuff", closed=True, key="cuff")

    # インナーシャツ (前の見える部分だけ)
    rows = []
    for y in (187, 191, 195, 199, 204, 209, 215, 222, 230, 240, 252, 266, 282, 298, 313, 324, 336, 348):
        e = torso_phi(OPEN(y) + 10, y)
        rows.append([torso_pt(f, y, -2.6) for f in np.linspace(e, -math.pi - e, 11)])
    B.surf(B.add(rows, w_torso), "shirt", out=(0, -1, 0), dens=1.4)

    # 立ちえり: 下端の曲線と上端の曲線の間を厚みのある板でつなぐ
    def collar(bot, top, th, part, n, bulge=0.0):
        b, t = spline([P(*q) for q in bot], n), spline([P(*q) for q in top], n)
        def full(c):
            return np.vstack([c, (c[:-1] * [-1, 1, 1])[::-1]])
        b, t = full(b), full(t)
        grid = []
        for i in range(len(b)):
            tan = b[min(i + 1, len(b) - 1)] - b[max(i - 1, 0)]
            up = t[i] - b[i]
            nrm = np.cross(tan, up); nrm /= np.linalg.norm(nrm)
            if nrm @ (b[i] - P(0, 3, GROUND - b[i][2])) < 0:
                nrm = -nrm
            sec = [b[i] + nrm * th / 2, (b[i] + t[i]) / 2 + nrm * (th / 2 + bulge), t[i] + nrm * th / 2, t[i] - nrm * th / 2,
                   (b[i] + t[i]) / 2 - nrm * (th / 2 - bulge), b[i] - nrm * th / 2]
            grid.append(sec)
        B.tube(grid, only("Chest"), part, cap0=True, cap1=True, dens=1.2)
    collar([(18.5, -34, 214), (28, -28, 204), (36, -12, 196), (37, 6, 192), (30, 20, 190), (17, 29.5, 189), (0, 32.5, 189)],
           [(42, -33, 185.5), (39.5, -24, 181.5), (35, -8, 177), (32, 7, 173), (25.5, 19, 170), (14, 26.5, 169), (0, 28.5, 168.5)],
           3.6, "collar", 13, .8)


def w_sleeve(p):
    # 袖口は上腕に完全に固定し、布がつぶれないようにする
    a = ss(44, 66, abs(p[0]))
    return mix(("Chest", 1 - a), ("UpperArm." + ("L" if p[0] > 0 else "R"), a))


def build_arms(B):
    n = 14
    for sd in (1, -1):
        L = ".L" if sd > 0 else ".R"
        s_r = [(48, 13.5), (58, 14.2), (66, 14.4), (72, 14.3), (76, 14.2), (80, 14.1), (84, 14.0), (89, 13.9), (97, 13.6), (106, 13),
               (116, 12), (127, 10.8), (138, 10), (146, 9.6)]
        def warm(p):
            s = arm_s(p)
            lo, ha = ss(68, 92, s), ss(136, 150, s)
            return mix(("UpperArm" + L, 1 - lo), ("LowerArm" + L, lo * (1 - ha)), ("Hand" + L, lo * ha))
        e1 = np.array([-ARM_DIR[2], 0, ARM_DIR[0]]); e1 /= np.linalg.norm(e1)
        rows = []
        for s, r in s_r:
            c = J_SH + ARM_DIR * s + np.array([0, 1.5 * math.exp(-((s - 80) / 25) ** 2), 0])
            rows.append([mir(c + e1 * r * math.sin(a) + np.array([0, r * 1.04 * math.cos(a), 0]), sd)
                         for a in np.linspace(0, 2 * math.pi, n, endpoint=False)])
        B.tube(rows, warm, "arm", key="arm")

        def ringset(origin, axis, spec, m, nexp=2.6):
            t = np.array([-axis[2], 0, axis[0]]); t /= np.linalg.norm(t)
            wd = np.cross(axis, t)
            wd = wd if wd[1] > 0 else -wd
            res = []
            for s, rw, rt in spec:
                res.append([mir(origin + axis * s + wd * rw * spow(math.cos(a), 2 / nexp) + t * rt * spow(math.sin(a), 2 / nexp), sd)
                            for a in np.linspace(0, 2 * math.pi, m, endpoint=False)])
            return res
        B.tube(ringset(J_SH, ARM_DIR, [(137, 9.5, 9.5), (135.5, 11.6, 11.6), (137, 12.8, 12.6), (143, 12.6, 12.3), (148.5, 12.8, 12.3),
                                      (150, 11.8, 11.2), (148, 9.8, 9.4)], n, 2.1),
               lambda p: mix(("LowerArm" + L, .5), ("Hand" + L, .5)), "glovecuff", key="glovecuff")
        B.tube(ringset(J_WR, HAND_DIR, [(-1, 9.6, 9.0), (6, 11.2, 10), (13, 14, 10.8), (21, 16.6, 10.6), (28, 17.4, 9.8), (34, 17, 8.4), (38, 15, 6)], 16, 2.8),
               only("Hand" + L), "palm", cap1=True, key="palm")
        for nm, off, ln in FINGERS:
            digit(B, finger_pts(off, ln), 4.7 if nm != "Pinky" else 4.1, sd, nm, L)
        digit(B, np.array(THUMB), 5.3, sd, "Thumb", L)


def digit(B, pts, r, sd, nm, L):
    path = spline(pts, 9)
    tan = np.gradient(path, axis=0)
    rings = []
    rad = [1.05, 1.06, 1.05, 1.0, .97, .95, .92, .82, .5]
    for i, c in enumerate(path):
        T = tan[i] / np.linalg.norm(tan[i])
        e1 = np.cross(T, [1, 0, .5]); e1 /= np.linalg.norm(e1)
        e2 = np.cross(T, e1)
        rings.append([mir(c + (e1 * math.cos(a) + e2 * math.sin(a)) * r * rad[i], sd) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)])
    knuckle = np.linalg.norm(pts[1] - pts[0]); mid = np.linalg.norm(pts[2] - pts[1]) + knuckle
    ax = [np.linalg.norm(p - path[0]) for p in path]
    def wf(p):
        q = np.array([abs(p[0]), p[1], p[2]])
        s = np.interp(np.argmin(np.linalg.norm(path - q, axis=1)), range(9), ax)
        j1 = 0.0 if nm == "Thumb" else knuckle * .55
        a, b = ss(j1 - 3, j1 + 4, s), ss(mid * .72 - 4, mid * .72 + 4, s)
        return mix(("Hand" + L, 1 - a), (nm + "1" + L, a * (1 - b)), (nm + "2" + L, a * b))
    B.tube(rings, wf, "thumb" if nm == "Thumb" else "finger", cap1=True, key="d" + nm, dens=1.1)


LEG_ROWS = [  # y, 中心x, 中心Y, 半幅, 半奥行
    (398, 32, -3.5, 30, 33), (408, 33, -3, 29.5, 33), (420, 34.5, -2.5, 28.8, 32.6), (432, 36, -1.5, 28.4, 32.2), (445, 37.8, -.7, 28, 31.8)]


def build_lower(B):
    # 短パン: 骨盤の輪が股で左右の脚の輪に分かれる
    n = 32
    phis = np.linspace(-math.pi / 2, 1.5 * math.pi, n, endpoint=False)
    rows = []
    for y, w, yf, yb in ((342, 50, -37, 30), (356, 54, -39, 33), (367, 56, -39.5, 34.5), (377, 57, -39, 34), (386, 57.8, -37.5, 32.5)):
        x, Y = ell(w, yf, yb, phis, 2.5)
        up = 0 if y < 380 else 1
        yy = y + up * 3 * np.cos(phis) ** 2 * -1
        rows.append(np.stack([x, Y, GROUND - yy], 1))
    pel = B.add(rows, w_shorts)
    B.surf(pel, "shorts", closed=True, dens=1.0)
    f, b = np.array(B.v[pel[-1, 0]]), np.array(B.v[pel[-1, n // 2]])
    cr = B.add([P(0, Y, 391.5) for Y in (18, -2, -24)], w_shorts)       # 後ろ→前
    m = n // 2 + 4
    ang = np.radians(-144 + np.arange(m) * 18.0)
    for sd in (1, -1):
        L = ".L" if sd > 0 else ".R"
        outer = [pel[-1, (sd * k) % n] for k in range(n // 2 + 1)]
        loop = np.array(outer + list(cr))[None]
        rr = []
        for y, cx, cy, rx, ry in LEG_ROWS:
            rr.append([P(sd * (cx + rx * spow(math.cos(a), 2 / 2.3)), cy + ry * spow(math.sin(a), 2 / 2.3), y) for a in ang])
        ix = np.vstack([loop, B.add(rr, w_shorts)])
        B.surf(ix, "shortsleg", closed=True, key="shortsleg", dens=1.0)
        cf = []
        for y, cx, rx, ry in ((445.5, 37.8, 29.2, 33), (447, 38, 29.9, 33.6), (455, 38.6, 29.9, 33.6), (463, 39, 29.6, 33.2), (464.5, 39, 28.6, 32.2), (463, 39, 26, 29.5), (450, 38.5, 25, 28.5)):
            cf.append([P(sd * (cx + rx * spow(math.cos(a), 2 / 2.3)), -.5 + ry * spow(math.sin(a), 2 / 2.3), y) for a in ang])
        B.surf(np.vstack([ix[-1:], B.add(cf, w_shorts)]), "shortscuff", closed=True, key="shortscuff")

        # 脚 + 靴下
        def wleg(p):
            y = GROUND - p[2]
            k, a = ss(462, 492, y), ss(568, 592, y)
            return mix(("UpperLeg" + L, 1 - k), ("LowerLeg" + L, k * (1 - a)), ("Foot" + L, k * a))
        lr = [(440, 39, 1, 17.5, 20), (452, 40, 3, 17.3, 19.6), (462, 41, 4.5, 17, 19), (469, 41.6, 6, 16.8, 18.4), (475, 42.3, 7.5, 16.7, 18.0),
              (481, 43.2, 9, 16.8, 17.8), (488, 44.3, 11, 17.2, 18), (498, 45.6, 13, 17.6, 18.2), (510, 47, 14.8, 17.2, 17.8), (521, 48.6, 15.6, 16, 16.4), (534, 50, 16, 14.8, 14.8)]
        n2 = 18
        ang2 = np.linspace(0, 2 * math.pi, n2, endpoint=False)
        def rg(q):
            y, cx, cy, rx, ry = q
            return [P(sd * (cx + rx * math.cos(a)), cy + ry * math.sin(a), y) for a in ang2]
        leg = B.tube([rg(q) for q in lr], wleg, "leg", key="leg")
        sk = [(532.5, 50, 16, 15.8, 15.8), (534.5, 50, 16, 16.3, 16.3), (541.5, 50.4, 16, 16.2, 16.2), (543, 50.4, 16, 15.7, 15.7), (550, 51, 16, 15.8, 15.8), (564, 51.5, 16, 15.5, 15.5)]
        B.surf(np.vstack([leg[-1:], B.add([rg(q) for q in sk], wleg)]), "sock", closed=True, key="sock")
        build_boot(B, sd, L)


def boot_xf(xl, Yl, y, sd):
    """ブーツのローカル座標 → 全体。つま先を外へ開く"""
    c, s = math.cos(BOOT_ROT), math.sin(BOOT_ROT)
    d = Yl - 15
    return P(sd * (BOOT_X + xl * c - d * s), 15 + xl * s + d * c, y)


def boot_local(p):
    c, s = math.cos(BOOT_ROT), math.sin(BOOT_ROT)
    x, d = np.abs(p[:, 0]) - BOOT_X, p[:, 1] - 15
    return x * c + d * s, 15 - x * s + d * c


def build_boot(B, sd, L):
    def wb(p):
        y = GROUND - p[2]
        xl, Yl = boot_local(np.array([p]))
        sh = ss(592, 566, y) * .75
        toe = ss(-18, -34, Yl[0]) * ss(600, 612, y)
        return mix(("LowerLeg" + L, sh), ("Foot" + L, (1 - sh) * (1 - toe)), ("Toe" + L, (1 - sh) * toe))
    n = 24
    ph = np.linspace(-math.pi / 2, 1.5 * math.pi, n, endpoint=False)
    def ring(y, yf, yb, w, e=2.5, yc=None):
        x, Y = ell(w, yf, yb, ph, e, 14 if yc is None else yc)
        back = np.clip(np.sin(ph), 0, 1)
        return [boot_xf(a, b, y, sd) for a, b in zip(x, Y)]
    R = [ring(562, -2, 32, 15.5), ring(554, -4, 34.5, 17.2), ring(551.5, -6, 36.5, 18.6), ring(553.5, -7.5, 37.8, 19.8), ring(560, -8, 38.3, 20.3),
         ring(568, -9, 38, 20), ring(576, -11.5, 37.6, 19.4), ring(584, -15.5, 37.8, 19.3), ring(591, -21, 38.8, 19.8), ring(597, -28.5, 39.8, 20.6),
         ring(602, -38, 40.5, 21.3), ring(605.5, -46.5, 41, 21.9, 2.6, 10), ring(609, -53.5, 41.3, 22.4, 2.7, 6), ring(613.5, -58, 41.5, 22.7, 2.8, 3), ring(618, -60, 41.6, 22.8, 2.8, 2), ring(623, -60.5, 41.6, 22.8, 2.8, 2)]
    B.tube(R, wb, "boot", key="boot", dens=1.25)
    # 靴底: 接地面に刻みを入れる
    m = 44
    ps = np.linspace(-math.pi / 2, 1.5 * math.pi, m, endpoint=False)
    def sole(y, g, notch=0):
        x, Y = ell(24.6 + g, -63 - g, 43.5 + g, ps, 2.8, 2)
        out = []
        for i in range(m):
            k = notch if i % 4 == 0 else 0
            f = 1 - .10 * k
            arch = 5.0 * math.exp(-((Y[i] - 9) / 7) ** 4) if notch else 0
            out.append(boot_xf(x[i] * f, 2 + (Y[i] - 2) * f, y - (3.2 * k if notch else 0) - arch * (1 if notch else 0), sd))
        return out
    B.tube([sole(621.5, -3), sole(622.2, -.4), sole(626.5, 0), sole(627.5, .9), sole(633, 1.1), sole(640.0, .9, 1), sole(641, -.8, 1), sole(640.0, -9)],
           wb, "sole", cap1=True, key="sole")

    bvh = B.bvh({"boot"})
    def proj(xl, y, off):
        o = boot_xf(xl, -90, y, sd)
        d = boot_xf(0, 15, y, sd) - boot_xf(0, -90, y, sd); d /= np.linalg.norm(d)
        h = bvh.ray_cast(Vector(o), Vector(d))
        return np.array(h[0]) + np.array(h[1]) * off if h[0] else None

    # ベロ
    rows = []
    for y, Y, w, t in ((590, -17, 9.5, 2), (578, -13, 10.5, 3), (566, -10.5, 11, 3), (555, -10, 11, 3), (548, -10.5, 10, 3), (545.5, -10, 8.5, 1.6)):
        rows.append([boot_xf(w * spow(math.cos(a), .7), Y + 3 * abs(math.cos(a)) ** 2 + t * spow(math.sin(a), .8), y, sd) for a in np.linspace(0, 2 * math.pi, 12, endpoint=False)])
    B.tube(rows, wb, "tongue", cap1=True, key="tongue")
    # 靴ひも
    lv = [562, 573, 583, 591.5, 598.5]
    k = 0
    for i in range(4):
        for a in (1, -1):
            path = []
            for t in np.linspace(0, 1, 6):
                q = proj(a * (13 - 26 * t), lv[i] + (lv[i + 1] - lv[i]) * t, .9)
                if q is not None:
                    # ベロより前に出す
                    path.append(q + (boot_xf(0, -4.2 if lv[i] < 575 else -1.2, 0, sd) - boot_xf(0, 0, 0, sd)) * (1 - abs(2 * t - 1) ** 3))
            wire(B, path, 1.05, wb, "lace", f"lace{k}")
            k += 1
    # かかとのループと帯
    loop = [boot_xf(0, 35 + 6.5 * math.sin(a), 553 - 7 + 7 * math.cos(a) * 1.0, sd) for a in np.linspace(-.5, math.pi + .9, 8)]
    wire(B, loop, 1.7, wb, "tongue", "pull")
    patch(B, bvh, lambda a, b: boot_xf((a - .5) * 9, 90, 554 + 22 * b, sd), boot_xf(0, 0, 0, sd) - boot_xf(0, 90, 0, sd), 1.6, 2, 4, wb, "heelstrap", key="heelstrap")


def wire(B, path, r, wf, part, key):
    path = np.array(path)
    tan = np.gradient(path, axis=0)
    rings = []
    for c, T in zip(path, tan):
        T = T / np.linalg.norm(T)
        e1 = np.cross(T, [.3, 1, .2]); e1 /= np.linalg.norm(e1)
        e2 = np.cross(T, e1)
        rings.append([c + (e1 * math.cos(a) + e2 * math.sin(a)) * r for a in np.linspace(0, 2 * math.pi, 4, endpoint=False)])
    B.tube(rings, wf, part, cap0=True, cap1=True, key=key)


def patch(B, bvh, org, d, th, nx, ny, wf, part, key=None, dens=1.0):
    """服の表面に貼り付く、厚みのある板 (ポケットなど)"""
    d = np.asarray(d, float); d = d / np.linalg.norm(d)
    a = np.r_[0, np.linspace(0, 1, nx + 1), 1]
    b = np.r_[0, np.linspace(0, 1, ny + 1), 1]
    g = np.zeros((len(b), len(a), 3))
    for r, bb in enumerate(b):
        for c, aa in enumerate(a):
            h = bvh.ray_cast(Vector(org(aa, bb)), Vector(d))
            if h[0] is None:
                raise RuntimeError(f"patch {part}: 面に当たらない a={aa} b={bb}")
            edge = r in (0, len(b) - 1) or c in (0, len(a) - 1)
            g[r, c] = np.array(h[0]) + (d * 1.2 if edge else -d * th)
    ix = B.add(g, wf)
    # 四隅は 3 頂点が同じ位置になるので 1 つにまとめる (面積ゼロの面を作らない)
    for r, r1 in ((0, 1), (-1, -2)):
        for c, c1 in ((0, 1), (-1, -2)):
            ix[r, c1] = ix[r1, c] = ix[r, c]
    B.surf(ix, part, out=-d, key=key, dens=dens)


def build_accessories(B):
    # ベルト
    n = 36
    ph = np.linspace(-math.pi / 2, 1.5 * math.pi, n, endpoint=False)
    def ring(dy, off):
        res = []
        for f in ph:
            yc = 333 - 3.0 * math.sin(f) * 1.0
            q = torso_pt(f, 335, off)
            res.append(P(q[0], q[1], yc + dy))
        return res
    B.tube([ring(-9, 0), ring(-10, 2.6), ring(-9.2, 3.5), ring(0, 3.7), ring(9.2, 3.5), ring(10, 2.6), ring(9, 0)], w_belt, "belt", dens=1.1)
    bv = B.bvh({"belt"})
    fr = np.array([0, 1.0, 0])
    def front(x0, x1, y0, y1):
        return lambda a, b: P(x0 + (x1 - x0) * a, -120, y0 + (y1 - y0) * b)
    def back(x0, x1, y0, y1):
        return lambda a, b: P(x0 + (x1 - x0) * a, 120, y0 + (y1 - y0) * b)
    patch(B, bv, front(-11.5, 10.5, 327, 345), fr, 2.6, 4, 3, w_belt, "buckle", dens=1.6)
    patch(B, bv, front(12.5, 16.5, 327, 345), fr, 2.0, 1, 2, w_belt, "keeper")
    for sd in (1, -1):
        for i, (x0, x1, t) in enumerate(((26.5, 34, 2.2), (44, 53, 2.8))):
            patch(B, bv, front(sd * x0, sd * x1, 326.2, 343.8 if i else 344.6), fr, t, 2, 2, w_belt, "beltloop", key=f"bl{i}")
        patch(B, bv, back(sd * 26, sd * 33.5, 321.6, 339.0), -fr, 1.8, 2, 2, w_belt, "backloop", key="backloop")
    jk = B.bvh({"jacket"})
    patch(B, jk, front(21, 29.5, 211, 249), fr, 2.0, 2, 6, w_torso, "tab")
    sh = B.bvh({"shortsleg"})
    for sd in (1, -1):
        side = lambda x0, x1, y0, y1: (lambda a, b: P(sd * 120, x0 + (x1 - x0) * a, y0 + (y1 - y0) * b))
        patch(B, sh, side(-25, 15, 399, 441), (-sd, 0, 0), 1.9, 5, 5, w_shorts, "pocket", key="pocket")
        patch(B, sh, side(-26, 16, 393, 408), (-sd, 0, 0), 3.0, 5, 2, w_shorts, "flap", key="flap")


def w_belt(p):
    return dict(Hips=.75, Spine=.25)


# ------------------------------------------------------------------ テクスチャ
def rgb(r, g, b):
    return np.array([r, g, b], float) / 255


JK, JK_D, YOKE = rgb(112, 111, 112), rgb(82, 82, 88), rgb(65, 66, 71)
CREAM, SHIRT, SHORTS = rgb(209, 193, 177), rgb(106, 105, 107), rgb(63, 65, 71)
SKIN, SKIN_SH = rgb(231, 171, 127), rgb(186, 118, 80)
HAIR, INK = rgb(42, 42, 48), rgb(33, 32, 36)
TAUPE, CHAR, TOE, HEEL = rgb(121, 107, 93), rgb(60, 61, 67), rgb(189, 172, 153), rgb(72, 62, 56)
BELT, GLOVE = rgb(74, 62, 52), rgb(68, 61, 56)


def poly_sdf(x, y, pts, n=36):
    """閉じた滑らかな輪郭からの符号付き距離 (内側が負)"""
    p = np.array(pts, float)
    q = spline(np.vstack([p, p[:1]]), n)
    d = np.full(x.shape, 1e9)
    ins = np.zeros(x.shape, bool)
    for (x0, y0), (x1, y1) in zip(q[:-1], q[1:]):
        ex, ey = x1 - x0, y1 - y0
        t = np.clip(((x - x0) * ex + (y - y0) * ey) / (ex * ex + ey * ey + 1e-9), 0, 1)
        d = np.minimum(d, np.hypot(x - x0 - t * ex, y - y0 - t * ey))
        if y0 != y1:
            ins ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return np.where(ins, -d, d)


def line_dist(x, y, pts):
    d = np.full(x.shape, 1e9)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        ex, ey = x1 - x0, y1 - y0
        t = np.clip(((x - x0) * ex + (y - y0) * ey) / (ex * ex + ey * ey + 1e-9), 0, 1)
        d = np.minimum(d, np.hypot(x - x0 - t * ex, y - y0 - t * ey))
    return d


def paint(part, p, a, b):
    """部品ごとの色。p = (x, Y, 画像y) ピクセル単位, a/b = 部品の列/行方向 0..1"""
    x, Y, y = p[:, 0], p[:, 1], p[:, 2]
    ax = np.abs(x)
    c = np.zeros((len(x), 3))

    def base(col):
        c[:] = col

    def lay(m, col):
        m = np.asarray(m, float)[:, None]
        c[:] = c * (1 - m) + np.asarray(col) * m

    def edge(d, soft=.3):                       # d<0 が内側
        return ss(soft, -soft, d)

    def stroke(d, w, soft=.35):
        return edge(np.abs(d) - w / 2, soft)

    if part == "head":
        base(SKIN)
        front = ss(-8, -16, Y)
        lay(.45 * np.exp(-((ax - 24) / 8) ** 2 - ((y - 147) / 6) ** 2) * front, rgb(236, 150, 112))
        jaw = np.interp(Y, [-38, -14, -4, 3, 7, 10], [177, 172.5, 167, 159, 150, 140])
        lay(.62 * ss(-.8, 1.6, y - jaw), SKIN_SH)
        lay(.5 * ss(114, 104, y), SKIN_SH)
        # 鼻
        lay(.85 * edge(np.hypot(x / 6.2, (y - 147.3) / 2.3) - 1, .45) * front, rgb(204, 133, 94))
        lay(.5 * np.exp(-(x / 2.2) ** 2 - ((y - 141) / 2.2) ** 2) * front, rgb(248, 200, 158))
        for sx in (-1, 1):
            lay(.7 * edge(np.hypot((x - sx * 3.6) / 1.5, (y - 147.8) / .7) - 1, .5) * front, rgb(140, 80, 55))
        # 目
        u = ax
        eye = poly_sdf(u, y, [(29, 127.6), (25.5, 123.9), (19.5, 122.3), (13.5, 124.0), (10.2, 129), (11.5, 133.6), (16.5, 136), (22.5, 135.2), (26.8, 131.8)])
        lay(.35 * edge(eye - 2.6, 1.6) * front, rgb(196, 124, 86))
        lay(edge(eye) * front, rgb(247, 243, 238))
        lay(.35 * edge(eye) * ss(127.5, 123.5, y) * front, rgb(120, 100, 98))
        cx = 17.6
        ir = np.hypot((u - cx) / 6.5, (y - 129) / 7.3)
        inn = edge(eye) * front
        lay(edge(ir - 1, .07) * inn, rgb(38, 24, 20))
        lay(edge(ir - .84, .08) * inn, rgb(84, 50, 34))
        lay(edge(np.hypot((u - cx) / 5.0, (y - 131.8) / 3.4) - 1, .35) * inn * .6, rgb(158, 98, 60))
        lay(edge(np.hypot((u - cx) / 3.0, (y - 128.7) / 3.6) - 1, .15) * inn, rgb(24, 15, 14))
        lay(.6 * edge(ir - 1, .1) * ss(128, 124, y) * inn, rgb(24, 16, 16))
        for sx in (-1, 1):                      # ハイライトは両目とも同じ側
            lay(edge(np.hypot((x - sx * cx - 2.4) / 1.6, (y - 126.2) / 1.7) - 1, .2) * inn, rgb(255, 255, 255))
        lid = line_dist(u, y, spline([(9.6, 129.2), (11.2, 125.8), (15, 123), (20, 122), (25.5, 123.6), (29.2, 127.2), (31, 126.6)], 24))
        lw = 1.0 + 1.5 * ss(9, 22, u) - 1.0 * ss(28, 31, u)
        lay(edge(lid - lw / 2, .3) * front, rgb(30, 22, 22))
        low = line_dist(u, y, spline([(12, 134.2), (16.5, 136.2), (22.5, 135.6), (27, 132)], 14))
        lay(.55 * edge(low - .35, .3) * front, rgb(110, 62, 44))
        fold = line_dist(u, y, spline([(13, 121.6), (19, 119.7), (26, 121.4)], 12))
        lay(.45 * edge(fold - .4, .4) * front, rgb(160, 96, 66))
        brow = poly_sdf(u, y, [(7.4, 119.8), (8.2, 116.2), (14, 113.6), (21, 111.7), (27, 113), (32, 118.4), (26, 116.2), (20, 116.0), (13, 118.4)])
        lay(edge(brow) * front, rgb(40, 38, 40))
        # 口
        mo = line_dist(x, y, spline([(-13.8, 154.2), (-9, 156), (0, 156.9), (9, 156), (13.8, 154.2)], 20))
        lay(edge(mo - .45 - .25 * ss(13, 4, ax), .3) * front, rgb(136, 74, 52))
        lay(.35 * np.exp(-(x / 7) ** 2 - ((y - 163.3) / 1.3) ** 2) * front, rgb(190, 118, 82))
        lay(.25 * np.exp(-(x / 7) ** 2 - ((y - 159.4) / 1.4) ** 2) * front, rgb(246, 180, 145))
    elif part == "ear":
        base(SKIN)
        lay(.5 * stroke(b - .44, .10, .06), rgb(170, 104, 70))
        lay(.35 * ss(.5, .6, b), rgb(214, 145, 103))
        lay(.85 * ss(.60, .72, b), rgb(172, 106, 72))
    elif part in ("hair", "hairlow", "haircap"):
        base(HAIR if part == "hair" else HAIR * .66)
        if part == "haircap":
            lay(ss(100, 140, y), HAIR * .5)
        else:
            s = a * 6                            # 断面 6 辺。0..4 が表
            top = (s < 4.001)
            ridge = np.where(top, np.exp(-((s - 1.6) / .7) ** 2), 0)
            lay(.5 * ridge * np.sin(np.pi * np.clip(b * 1.1, 0, 1)), HAIR * 1.42 if part == "hair" else HAIR * .9)
            lay(.75 * np.clip(ss(.85, .25, s) + ss(3.15, 3.75, s), 0, 1), INK * .62)
            lay(.55 * ss(.25, 0, b), INK * .8)
            lay(.4 * ss(.8, 1, b), INK * .8)
    elif part == "jacket":
        base(JK)
        fr = Y < 2
        lay((~fr & (ax > 33 + (y - 228) * -.02)) | (fr & (Y > -9)), JK_D)
        lay(.9 * stroke(np.where(Y > 6, ax - 33.4, 99), .8), INK)
        lay(.9 * np.where(np.abs(ax) > 45, stroke(Y + 9, .8), 0), INK)
        lay(.35 * ss(345, 352, y), JK_D)
        # 脇腹のしわと、ベルト上のふくらみの影
        lay(.30 * ss(313, 323, y) * ss(330, 325, y), INK)
        yl = np.where(fr, 227 + np.clip(57 - ax, 0, 40) * .215, 225.5 + np.clip(35 - ax, 0, 35) * .19)
        lay(edge(y - yl), YOKE)
        lay(stroke(y - yl, 5.2), INK)
        lay(stroke(y - yl, 4.0), CREAM)
        # 斜めの切りポケット
        w1 = np.where(Y < -5, line_dist(ax, y, [(43.2, 298.5), (50.3, 315)]), 99)
        lay(edge(w1 - 2.6), INK)
        lay(edge(w1 - 1.9), CREAM)
        # 裾と前端の縁取り
        lay(edge(358.2 - y), INK)
        lay(edge(359.2 - y), CREAM)
        o = np.where(Y < -5, ax - OPEN(y), 99)
        lay(edge(o - 8.8) * (Y < 0), INK)
        lay(edge(o - 8.0) * (Y < 0), CREAM)
        for yb_ in (262, 292):                   # スナップボタン
            lay(.7 * edge(np.hypot(o - 4.5, y - yb_) - 1.2), rgb(150, 136, 122))
        lay(ss(212, 208, y) * (Y < 0) * (ax < 34), YOKE * .7)       # えりの内側に隠れる所
    elif part == "sleeve":
        base(JK)
        lay(.45 * ss(248, 268, y) * ss(74, 60, ax), JK_D)
        lay(.5 * edge(line_dist(ax, y, [(58, 252), (70, 246), (78, 248)]) - .5, .6) * (Y < 5), JK_D)
        lay(edge(b - .05, .01), JK_D * .8)
        lay(edge(b - .042, .008) * ss(238, 228, y) * ss(-14, -4, Y), CREAM)
    elif part == "cuff":
        base(CREAM)
        lay(.8 * ss(.10, .02, b), INK)
        lay(.9 * ss(.74, .82, b), rgb(120, 104, 92))
    elif part == "shirt":
        base(SHIRT)
        vh = np.clip(13.5 * (1 - (y - 204) / 32), 0, 99)
        lay(edge(ax - vh - 4.0) * (y < 238), INK)
        lay(edge(ax - vh - 3.2) * (y < 237), rgb(66, 65, 69))
        lay(edge(ax - vh + .4), rgb(212, 184, 158))
        neck = np.maximum(y - (207.5 - (x / 15) ** 2 * 7), ax - 12.5 - (207 - y) * .35)
        lay(edge(neck - .8), rgb(160, 104, 76))
        lay(edge(neck), SKIN * .93)
        lay(edge(ax - .55) * ss(286, 284, y) * (y > 236), rgb(62, 61, 65))
        z = np.maximum(ax - 3.0, np.abs(y - 244.5) - 6)
        lay(edge(z), rgb(40, 40, 43))
        lay(edge(np.maximum(ax - 1.4, np.abs(y - 247) - 2)), rgb(105, 104, 106))
        lay(.35 * ss(312, 324, y), INK)
    elif part == "collar":
        base(YOKE)
        inner = ss(.5, .55, a) * ss(.98, .93, a)
        lay(.45 * inner, INK)
        lay(np.maximum(ss(.108, .100, b), ss(.892, .900, b)), INK)
        lay(np.maximum(ss(.097, .090, b), ss(.903, .910, b)), CREAM)
    elif part == "arm":
        base(SKIN)
        s = (np.stack([ax, Y, GROUND - y], 1) - J_SH) @ ARM_DIR
        lay(.55 * ss(84, 74, s), SKIN_SH)
    elif part == "glovecuff":
        base(GLOVE)
        lay(.6 * ss(.78, .86, b), INK)
    elif part == "palm":
        base(GLOVE)
        s = (np.stack([ax, Y, GROUND - y], 1) - J_WR) @ HAND_DIR
        for off in (-8, 0, 8):
            lay(.55 * edge(np.abs(Y - 7 + s * .1 - off) - .45) * ss(24, 30, s), INK)
        lay(.4 * edge(np.abs(s - 14) - .4) * ss(9, 14, np.abs(Y - 6)), INK)
    elif part in ("finger", "thumb"):
        base(SKIN)
        k = .46 if part == "finger" else .5
        lay(edge(b - k - .02, .012), INK)
        lay(edge(b - k, .012), GLOVE)
    elif part in ("shorts", "shortsleg"):
        base(SHORTS)
        f = Y < 0
        lay(.8 * edge(ax - .45) * (y < 392), INK)
        lay(.7 * f * edge(line_dist(x, y, [(9.5, 340), (9.5, 380), (7, 385), (1, 388)]) - .4), INK)
        bk = f * edge(np.maximum(y - (368 + (ax - 35) * .8), 35 - ax))
        lay(f * edge(np.abs(y - (368 + (ax - 35) * .8)) - .6) * (ax > 35), INK)
        lay(bk, rgb(88, 73, 60))
        lay(.75 * ~f * edge(line_dist(ax, y, [(17, 360), (17.5, 380), (31, 385.5), (44, 379), (45, 360)]) - .4), INK)
        lay(.75 * ~f * edge(np.abs(y - 371.5) - .4) * edge(np.abs(ax - 31) - 14), INK)
        lay(.35 * ss(398, 390, y) * ss(16, 2, ax), INK)
        lay(.4 * ss(439, 445, y), INK)
    elif part == "shortscuff":
        base(rgb(103, 103, 105))
        lay(.9 * ss(.05, .01, b), INK)
        lay(.9 * ss(.62, .7, b), INK)
        lay(.6 * edge(np.abs(np.abs(Y) - 2.5) - .35) * (ax > 40), INK)
    elif part == "leg":
        base(SKIN)
        lay(.6 * ss(474, 462, y), SKIN_SH)
        lay(.22 * np.exp(-((ax - 42) / 9) ** 2 - ((y - 484) / 2.5) ** 2) * (Y < 5), SKIN_SH)
    elif part == "sock":
        base(rgb(57, 59, 65))
        lay(.3 * (np.sin(a * 2 * np.pi * 40) > .4), INK)
        lay(.7 * edge(np.abs(y - 542.5) - .6), INK)
    elif part == "boot":
        xl, Yl = boot_local(p)
        base(TAUPE)
        ey = np.interp(y, [552, 560, 592, 606, 612], [-2, -2, -9, -24, -31])      # 羽根の前端
        lay(edge(np.abs(Yl - ey - 6) - 6) * (y < 612), TAUPE * .86)
        lay(.8 * edge(np.abs(Yl - ey - 12) - .5) * (y < 604), INK)
        lay(edge(Yl - ey), CHAR)
        lay(.9 * edge(np.abs(Yl - ey) - .5), INK)
        q = np.hypot((Yl + 14) / 27, (y - 626) / 14) - 1
        lay(edge(q - .05, .02), INK)
        lay(edge(q, .02), CHAR)
        cl = np.maximum(12 - Yl, y - 575)
        lay(edge(cl - .8), INK)
        lay(edge(cl), CHAR)
        h = np.hypot((Yl - 42) / 24, (y - 623) / 33) - 1
        lay(edge(h - .14, .02), CHAR)
        lay(edge(h - .02, .02), INK)
        lay(edge(h, .02), HEEL)
        for ys, yy in zip((-5, -8, -13, -20), (565, 576, 587, 597)):
            r_ = np.hypot(Yl - ys - 7, y - yy)
            lay(edge(r_ - 1.9), rgb(140, 124, 104))
            lay(edge(r_ - 1.0), rgb(24, 24, 26))
        tc = Yl - (-37 + (y - 607) * .55 + (xl / 22) ** 2 * 5)
        lay(edge(tc - .8), INK)
        lay(edge(tc), TOE)
        lay(.5 * ss(612, 604, y) * edge(tc), rgb(204, 188, 170))
    elif part == "sole":
        base(rgb(62, 62, 66))
        lay(edge(y - 627.2), rgb(136, 121, 106))
        lay(edge(np.abs(y - 627.4) - .5), INK)
    elif part == "tongue":
        base(rgb(70, 71, 78))
    elif part == "heelstrap":
        base(CHAR * 1.12)
        lay(.8 * np.maximum(ss(.86, .95, np.abs(a * 2 - 1)), ss(.9, .97, np.abs(b * 2 - 1))), INK)
    elif part == "lace":
        base(rgb(112, 100, 86))
    elif part == "belt":
        base(BELT)
        cy = 333 - 3.0 * (Y + 4.5) / 40
        lay(.85 * edge(8.6 - np.abs(y - cy)), rgb(48, 40, 35))
        lay(.5 * edge(np.abs(np.abs(y - cy) - 7) - .3), rgb(48, 40, 35))
    elif part == "buckle":
        base(rgb(152, 146, 140))
        ins = np.maximum(np.abs(x + .5) - 7.6, np.abs(y - 336) - 5.8)
        lay(edge(ins - .7), INK)
        lay(edge(ins), BELT * .9)
        lay(edge(np.maximum(np.abs(x + 6) - 3.6, np.abs(y - 336) - 1.0)), rgb(172, 166, 160))
        lay(.8 * np.maximum(ss(10.6, 11, np.abs(x + .5)), ss(8.4, 8.9, np.abs(y - 336))), rgb(84, 80, 78))
    elif part == "keeper":
        base(rgb(120, 114, 110))
    elif part in ("beltloop", "backloop", "tab", "pocket", "flap"):
        base({"beltloop": rgb(78, 69, 62), "backloop": rgb(84, 85, 91), "tab": rgb(52, 55, 60),
              "pocket": rgb(60, 62, 69), "flap": rgb(66, 68, 75)}[part])
        if part == "tab":
            lay(edge(y - 222), rgb(98, 98, 101))
            lay(edge(np.abs(y - 222) - .5), INK)
        rim = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b))
        lay(.8 * ss(.10, .06, rim) if part != "pocket" else .8 * ss(.07, .045, rim), INK)
    else:
        raise KeyError(part)
    return c


def pack(isl):
    """棚詰め。長辺を横にして高さ順に並べる"""
    items = []
    for i, d in enumerate(isl):
        d["rot"] = d["h"] > d["w"]
        w, h = (d["h"], d["w"]) if d["rot"] else (d["w"], d["h"])
        items.append((h, w, i))
    items.sort(reverse=True)
    pad = 6 / TEX

    def attempt(k):
        x = y = pad
        row = 0
        for h, w, i in items:
            if w * k + 2 * pad > 1:
                return False
            if x + w * k + pad > 1:
                x, y, row = pad, y + row + pad, 0
            if y + h * k + pad > 1:
                return False
            isl[i]["pos"] = (x, y)
            x += w * k + pad
            row = max(row, h * k)
        return True
    lo, hi = 0, .05
    for _ in range(30):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if attempt(m) else (lo, m)
    attempt(lo)
    for d in isl:
        d["k"] = lo
    return lo


def island_uv(d, a, b):
    w, h, k = d["w"], d["h"], d["k"]
    u, v = (b * h, a * w) if d["rot"] else (a * w, b * h)
    return d["pos"][0] + u * k, d["pos"][1] + v * k


def ambient_occlusion(B):
    """頂点ごとの遮蔽。えりの下・袖口の中などを少し暗くする"""
    V = np.array(B.v)
    nr = np.zeros_like(V)
    for f in B.f:
        p = V[f]
        nr[f] += np.cross(p[2] - p[0], p[-1] - p[1] if len(f) == 4 else p[1] - p[0]) * (1 if len(f) == 4 else -1)
    nr /= np.linalg.norm(nr, axis=1)[:, None] + 1e-9
    tree = BVHTree.FromPolygons([Vector(p) for p in V], B.f)
    i = np.arange(28) + .5
    z, t = 1 - 2 * i / 28, i * math.pi * (1 + 5 ** .5)
    dirs = np.stack([np.sqrt(1 - z * z) * np.cos(t), np.sqrt(1 - z * z) * np.sin(t), z], 1)
    ao = np.zeros(len(V))
    for k in range(len(V)):
        o = Vector(V[k] + nr[k] * .8)
        tot = hit = 0.0
        for d in dirs:
            c = d @ nr[k]
            if c > .1:
                tot += c
                h = tree.ray_cast(o, Vector(d), 34)
                if h[0] is not None:
                    hit += c * (1 - h[3] / 34)
        ao[k] = 1 - hit / max(tot, 1e-6)
    return ao


def bake_texture(B, ao):
    R = TEX * 2
    parts = sorted({d["part"] for d in B.isl})
    pid = np.full((R, R), -1, np.int8)
    dat = np.zeros((R, R, 6), np.float32)
    V = np.array(B.v)
    for f, uv, isl, first in zip(B.f, B.fuv, B.fisl, B.first):
        if not first:
            continue
        d = B.isl[isl]
        pts = np.array([island_uv(d, *q) for q in uv]) * R - .5
        val = np.c_[V[f][:, 0], V[f][:, 1], GROUND - V[f][:, 2], np.array(uv), ao[f]]
        for t in ((0, 1, 2), (0, 2, 3))[:len(f) - 2]:
            q, w = pts[list(t)], val[list(t)]
            x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int) + 1
            den = (q[1, 1] - q[2, 1]) * (q[0, 0] - q[2, 0]) + (q[2, 0] - q[1, 0]) * (q[0, 1] - q[2, 1])
            if abs(den) < 1e-9:
                continue
            X, Y_ = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
            l0 = ((q[1, 1] - q[2, 1]) * (X - q[2, 0]) + (q[2, 0] - q[1, 0]) * (Y_ - q[2, 1])) / den
            l1 = ((q[2, 1] - q[0, 1]) * (X - q[2, 0]) + (q[0, 0] - q[2, 0]) * (Y_ - q[2, 1])) / den
            l2 = 1 - l0 - l1
            m = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            yy, xx = Y_[m], X[m]
            dat[yy, xx] = np.stack([l0[m], l1[m], l2[m]], 1) @ w
            pid[yy, xx] = parts.index(d["part"])
    img = np.zeros((R, R, 3), np.float32)
    jobs = []
    for k, nm in enumerate(parts):
        lim = {"head": .12, "hair": .30, "hairlow": .3, "haircap": .3}.get(nm, .42)
        at = np.flatnonzero(pid.ravel() == k)
        jobs += [(nm, lim, at[i:i + 120000]) for i in range(0, len(at), 120000)]
    flat, dflat = img.reshape(-1, 3), dat.reshape(-1, 6)

    def work(job):
        # 1 テクセルごとに独立な計算なので、分割しても結果は同じ
        nm, lim, at = job
        q = dflat[at].astype(float)
        col = paint(nm, q[:, :3], q[:, 3], q[:, 4])
        shade = 1 - lim * (1 - np.clip(q[:, 5], 0, 1)) ** 1.1
        flat[at] = np.clip(col * np.stack([shade ** .85, shade, shade], 1), 0, 1)
    with ThreadPoolExecutor(min(8, max(1, (os.cpu_count() or 2) // 2))) as ex:
        list(ex.map(work, jobs))
    has = (pid >= 0).astype(np.float32)
    sm = lambda z: z.reshape(TEX, 2, TEX, 2, -1).sum((1, 3))
    cnt = sm(has)
    out = sm(img) / np.maximum(cnt, 1)
    ok = cnt[..., 0] > 0
    for _ in range(6):                           # 縁のにじみ防止
        acc, num = np.zeros_like(out), np.zeros(ok.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            r = np.roll(ok, (dy, dx), (0, 1))
            acc += np.roll(out, (dy, dx), (0, 1)) * r[..., None]
            num += r
        new = ~ok & (num > 0)
        out[new] = acc[new] / num[new][:, None]
        ok |= new
    out[~ok] = HAIR
    im = bpy.data.images.new("boy_basecolor", TEX, TEX)
    im.pixels.foreach_set(np.dstack([out, np.ones((TEX, TEX))]).astype(np.float32).ravel())
    os.makedirs(os.path.join(OUT_DIR, "textures"), exist_ok=True)
    path = os.path.join(OUT_DIR, "textures", "boy_basecolor.png")
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)
    im = bpy.data.images.load(path)
    im.name = "boy_basecolor"
    im.pack()
    return im


# ------------------------------------------------------------------ Blender オブジェクト化
def make_mesh(B):
    pack(B.isl)
    ao = ambient_occlusion(B)
    im = bake_texture(B, ao)
    me = bpy.data.meshes.new("Boy")
    me.from_pydata([tuple(p * S) for p in B.v], [], B.f)
    uv = me.uv_layers.new(name="UVMap")
    co = [c for f, isl in zip(B.fuv, B.fisl) for q in f for c in island_uv(B.isl[isl], *q)]
    uv.data.foreach_set("uv", np.array(co, np.float32))
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(62))
    mat = bpy.data.materials.new("Boy")
    nt = mat.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = .85
    bs.inputs["Specular IOR Level"].default_value = .2
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = im
    tx.location = (-320, 200)
    nt.links.new(tx.outputs["Color"], bs.inputs["Base Color"])
    me.materials.append(mat)
    ob = bpy.data.objects.new("Boy", me)
    bpy.context.collection.objects.link(ob)
    if me.validate(verbose=True):
        raise RuntimeError("壊れた面があります")
    return ob


def make_armature():
    ad = bpy.data.armatures.new("BoyArmature")
    ao = bpy.data.objects.new("BoyArmature", ad)
    bpy.context.collection.objects.link(ao)
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, h, t, parent=None, connect=False):
        b = ad.edit_bones.new(name)
        b.head, b.tail = Vector(h * S), Vector(t * S)
        if parent:
            b.parent = ad.edit_bones[parent]
            b.use_connect = connect
        b.use_deform = name != "Root"
    bone("Root", P(0, 0, 641), P(0, 0, 611))
    bone("Hips", P(0, 0, 362), P(0, 0, 326), "Root")
    bone("Spine", P(0, 0, 326), P(0, 2, 268), "Hips", True)
    bone("Chest", P(0, 2, 268), P(0, 7, 194), "Spine", True)
    bone("Neck", P(0, 7, 194), P(0, 2, 170), "Chest", True)
    bone("Head", P(0, 2, 170), P(0, 2, 62), "Neck", True)
    for sd, L in ((1, ".L"), (-1, ".R")):
        m = lambda p: mir(p, sd)
        bone("Shoulder" + L, m(P(9, 9, 208)), m(J_SH), "Chest")
        bone("UpperArm" + L, m(J_SH), m(J_EL), "Shoulder" + L, True)
        bone("LowerArm" + L, m(J_EL), m(J_WR), "UpperArm" + L, True)
        bone("Hand" + L, m(J_WR), m(J_WR + HAND_DIR * 28), "LowerArm" + L, True)
        for nm, off, ln in FINGERS:
            q = finger_pts(off, ln)
            a, b_ = q[0] + (q[1] - q[0]) * .55, (q[1] + q[2]) / 2
            bone(nm + "1" + L, m(a), m(b_), "Hand" + L)
            bone(nm + "2" + L, m(b_), m(q[3]), nm + "1" + L, True)
        bone("Thumb1" + L, m(THUMB[0]), m(THUMB[2] * .7 + THUMB[1] * .3), "Hand" + L)
        bone("Thumb2" + L, m(THUMB[2] * .7 + THUMB[1] * .3), m(THUMB[3]), "Thumb1" + L, True)
        bone("UpperLeg" + L, m(J_HIP), m(J_KNEE), "Hips")
        bone("LowerLeg" + L, m(J_KNEE), m(J_ANK), "UpperLeg" + L, True)
        ball, tip = boot_xf(0, -28, 628, sd), boot_xf(0, -60, 628, sd)
        bone("Foot" + L, m(J_ANK), ball, "LowerLeg" + L, True)
        bone("Toe" + L, ball, tip, "Foot" + L, True)
    bpy.ops.object.mode_set(mode="OBJECT")
    return ao


def skin(ob, arm, B):
    groups = {b.name: ob.vertex_groups.new(name=b.name) for b in arm.data.bones if b.use_deform}
    for i, w in enumerate(B.w):
        for n, v in sorted(w.items(), key=lambda t: -t[1])[:4]:
            groups[n].add([i], v, "REPLACE")
    ob.parent = arm
    ob.modifiers.new("Armature", "ARMATURE").object = arm


# ------------------------------------------------------------------ アニメーション
def rx(d): return Matrix.Rotation(math.radians(d), 3, "X")
def ry(d): return Matrix.Rotation(math.radians(d), 3, "Y")
def rz(d): return Matrix.Rotation(math.radians(d), 3, "Z")


class Poser:
    """回転を「体の軸 (X=右左, Y=前後, Z=上下)」で指定してキーを打つ"""

    def __init__(self, arm):
        self.arm = arm
        self.rest = {b.name: b.matrix_local.to_3x3() for b in arm.data.bones}
        for b in arm.pose.bones:
            b.rotation_mode = "QUATERNION"
        self.last = {}

    def key(self, frame, rot, hips):
        for b in self.arm.pose.bones:
            M = self.rest[b.name]
            q = (M.inverted() @ rot.get(b.name, Matrix.Identity(3)) @ M).to_quaternion()
            if b.name in self.last and q.dot(self.last[b.name]) < 0:
                q.negate()
            self.last[b.name] = q
            b.rotation_quaternion = q
            b.keyframe_insert("rotation_quaternion", frame=frame, group=b.name)
        h = self.arm.pose.bones["Hips"]
        h.location = self.rest["Hips"].inverted() @ Vector([c * S for c in hips])
        h.keyframe_insert("location", frame=frame, group="Hips")


def leg_ik(hip_off, ankle, pitch):
    """横から見た 2 関節 IK。ankle: 足首の目標 (Y, 高さ)。戻り値: 腿・すね・足の X 回転 (度)"""
    H, K, A = J_HIP[1:], J_KNEE[1:], J_ANK[1:]
    th = lambda v: math.atan2(v[0], -v[1])
    L1, L2 = np.linalg.norm(K - H), np.linalg.norm(A - K)
    d = np.asarray(ankle) - (H + np.asarray(hip_off))
    D = min(np.linalg.norm(d), (L1 + L2) * .9995)
    a1 = math.acos(np.clip((L1 ** 2 + D ** 2 - L2 ** 2) / (2 * L1 * D), -1, 1))
    a2 = math.acos(np.clip((L2 ** 2 + D ** 2 - L1 ** 2) / (2 * L2 * D), -1, 1))
    g1 = math.degrees(th(d) - a1 - th(K - H))
    g2 = math.degrees(th(d) + a2 - th(A - K))
    return g1, g2 - g1, pitch - g2


def arm_pose(rot, sd, down, swing, elbow, curl=14):
    L = ".L" if sd > 0 else ".R"
    # Aポーズから腕を下ろす → 前後に振る → 肘を前へ曲げる
    rot["UpperArm" + L] = rx(swing) @ ry(sd * down)
    rot["LowerArm" + L] = rx(-elbow)
    rot["Hand" + L] = ry(sd * 6)
    for nm, k in (("Index", .8), ("Middle", 1), ("Ring", 1.1), ("Pinky", 1.2)):
        # 指は体の前後軸まわりに、手のひら側 (内側) へ曲がる
        rot[nm + "1" + L] = ry(sd * curl * k)
        rot[nm + "2" + L] = ry(sd * curl * 1.3 * k)


def new_action(arm, name, end):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    act.use_frame_range = True
    act.frame_start, act.frame_end = 1, end
    act.use_cyclic = True
    return act


def make_idle(arm):
    act = new_action(arm, "Idle", 91)
    ps = Poser(arm)
    for f in range(1, 92, 6):
        t = 2 * math.pi * (f - 1) / 90
        br, sw = math.sin(t), math.sin(t + .6)
        hips = (0, 0, -2.2 - .7 * br)
        rot = {"Spine": rx(-.5 * br) @ ry(.6 * math.sin(t)), "Chest": rx(-1.4 * br), "Neck": rx(.9 * br), "Head": rz(2.2 * math.sin(t)) @ rx(.9 * br)}
        for sd, L in ((1, ".L"), (-1, ".R")):
            rot["Shoulder" + L] = ry(-sd * 1.6 * br)
            arm_pose(rot, sd, 24 + 1.2 * br, -2 + 1.5 * sw, 10 + 1.5 * sw)
            a, b, c = leg_ik(hips[1:], J_ANK[1:], 0)
            rot["UpperLeg" + L], rot["LowerLeg" + L], rot["Foot" + L] = rx(a), rx(b), rx(c)
        ps.key(f, rot, hips)
    return act


W_PITCH = pchip([0, .10, .36, .60, .74, .90, 1.0], [-17, 0, 0, 34, 22, -10, -17])
WALK_FWD, WALK_BACK, STANCE = -74.0, 82.0, .60
BALL, HEEL_PT = np.array([boot_xf(0, -28, 628, 1)[1], 13.0]), np.array([44.5, 0.0])


def foot_path(p):
    """歩きの足首 (Y, 高さ) とつま先の傾き。接地中は地面に対して滑らない"""
    p %= 1.0

    def stance(q):
        b = float(W_PITCH(q))
        piv = BALL if b > 0 else HEEL_PT
        r = math.radians(b)
        v = J_ANK[1:] - piv
        v = np.array([v[0] * math.cos(r) - v[1] * math.sin(r), v[0] * math.sin(r) + v[1] * math.cos(r)])
        return piv + v + np.array([WALK_FWD + (WALK_BACK - WALK_FWD) * q / STANCE, 0]), b
    if p <= STANCE:
        return stance(p)
    t = (p - STANCE) / (1 - STANCE)
    a, _ = stance(STANCE)
    b, _ = stance(0.0)
    e = t * t * (3 - 2 * t)
    pos = a + (b - a) * e
    pos[1] += 13 * math.sin(math.pi * t)
    return pos, float(W_PITCH(p))


def make_walk(arm):
    N = 30
    act = new_action(arm, "Walk", N + 1)
    ps = Poser(arm)
    for f in range(1, N + 2):
        p = (f - 1) / N                          # 0 = 左足のかかとが着く
        t = 2 * math.pi * p
        hips = (2.6 * math.sin(t - .3), 0, -7.5 - 2.8 * math.cos(2 * t - .5))
        yaw = -5 * math.cos(t)                   # 前に出る脚の側の腰が前へ
        roll = 2.0 * math.sin(t)
        H = rz(yaw) @ ry(roll)
        rot = {"Hips": H, "Spine": rz(-yaw * .9) @ ry(-roll * .8) @ rx(2.5), "Chest": rz(-yaw * 1.1) @ rx(1.5 + 1.0 * math.cos(2 * t)),
               "Neck": rz(yaw * .5) @ rx(-1.5), "Head": rz(yaw * .5) @ rx(-2.0 - .8 * math.cos(2 * t))}
        for sd, L, ph in ((1, ".L", 0.0), (-1, ".R", .5)):
            ank, pit = foot_path(p + ph)
            a, b, c = leg_ik(hips[1:], ank, pit)
            rot["UpperLeg" + L] = H.inverted() @ rx(a)
            rot["LowerLeg" + L], rot["Foot" + L] = rx(b), rx(c)
            if pit > 0 and (p + ph) % 1.0 <= STANCE + .02:
                rot["Toe" + L] = rx(-pit)
            elif pit > 0:
                rot["Toe" + L] = rx(-pit * max(0, 1 - ((p + ph) % 1.0 - STANCE) / .12))
            s = math.cos(t + 2 * math.pi * ph)   # 脚が前のとき腕は後ろ
            arm_pose(rot, sd, 25, 22 * s - 2, 15 - 9 * s, 22)
        ps.key(f, rot, hips)
    return act


# ------------------------------------------------------------------ 書き出し
def export(arm, ob, acts):
    ad = arm.animation_data
    ad.action = None
    for a in acts:
        tr = ad.nla_tracks.new()
        tr.name = a.name
        st = tr.strips.new(a.name, 1, a)
        st.name = a.name
        tr.mute = False
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True); ob.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(
        filepath=os.path.join(OUT_DIR, "boy.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"},
        add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=True,
        bake_anim_simplify_factor=0.0, axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
        mesh_smooth_type="FACE", path_mode="COPY", embed_textures=True)
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(OUT_DIR, "boy.glb"), export_format="GLB", use_selection=True, export_animations=True,
        export_animation_mode="NLA_TRACKS", export_yup=True)
    for tr in ad.nla_tracks:
        tr.mute = True
    ad.action = acts[0]


def main():
    t0 = time.time()
    tick = lambda n: print(f"TIME {n} {time.time() - t0:.1f}s")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.render.fps = FPS
    bpy.context.preferences.filepaths.save_version = 0      # .blend1 を残さない
    B = Builder()
    build_head(B)
    build_hair(B)
    build_jacket(B)
    build_arms(B)
    build_lower(B)
    build_accessories(B)
    B.prune()
    # いちばん高い房の先を 1.45m、靴底を 0 に正確に合わせる
    V = np.array(B.v)
    lo, hi = V[:, 2].min(), V[:, 2].max()
    print(f"RAW_HEIGHT_PX lo={lo:.2f} hi={hi:.2f}")
    tick("geometry")
    ob = make_mesh(B)
    tick("texture")
    arm = make_armature()
    skin(ob, arm, B)
    acts = [make_idle(arm), make_walk(arm)]
    ob.data.calc_loop_triangles()
    tris = len(ob.data.loop_triangles)
    per = {}
    for f, i in zip(B.f, B.fisl):
        k = B.isl[i]["part"]
        per[k] = per.get(k, 0) + len(f) - 2
    print("BOY_TRIANGLES=%d VERTS=%d BONES=%d" % (tris, len(ob.data.vertices), len(arm.data.bones)))
    print("PARTS", dict(sorted(per.items(), key=lambda t: -t[1])))
    tick("rig")
    export(arm, ob, acts)
    tick("export")
    sc.frame_start, sc.frame_end = 1, 91
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "boy.blend"), compress=True)
    if "--no-preview" not in argv:
        import render_preview
        ref = argv[argv.index("--reference") + 1] if "--reference" in argv else render_preview.DEFAULT_REF
        render_preview.render_all(ref)
        tick("preview")


if __name__ == "__main__":
    main()
