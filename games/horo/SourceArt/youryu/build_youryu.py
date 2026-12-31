"""幼龍ホロのモデル、骨、動きを最初から作り直す。

  blender --background --factory-startup --python build_youryu.py

出力: youryu.blend, youryu.fbx（このファイルと同じフォルダ）
単位は cm、Z-up。Blender では -Y を向く（UE では +Y、標準のマネキンと同じ）。キャラクターの左は +X。

作り方:
  1. 楕円体と先細りの円柱をなめらかにつないだ距離関数から、一つながりの体を作る
  2. 表面を向きの近い所ごとにまとめ（variational shape approximation）、平らな面に置き換える
  3. 面の境目に細い面取りを入れる。角、背の破片、尾の刃、爪も同じ面取りを通す

頂点カラー "Col"（マスク。色ではない）:
  R = 面ごとの乱数、G = 虹色の出やすさ、B = 火種の光、A = 1
目の材質だけは RGB がそのまま色。
"""
import heapq
import math
import os
import random
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE      # 試し書き出しの先
SEED = 11
rng = np.random.default_rng(SEED)
T0 = time.time()


def clock(s):
    print(f"[{time.time() - T0:6.1f}s] {s}", flush=True)


random.seed(SEED)
V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)

MATS = ["M_Obsidian", "M_Ember", "M_EyeIris", "M_EyePupil", "M_HornFracture", "M_Fang"]
BODY, EMBER, IRIS, PUPIL, FRACTURE, FANG = range(6)
FPS = 30

# ---------------------------------------------------------------- 骨
BONES = {}  # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


bone("root", (0, 0, 0), (0, 8, 0), None)
bone("pelvis", (0, 15, 23), (0, 7, 24), "root")
bone("spine_01", (0, 7, 24), (0, -1, 25), "pelvis")
bone("spine_02", (0, -1, 25), (0, -9, 30), "spine_01")
HO = V(0, 2.8, -3.6)                     # 頭は首の長い形で組んだ座標から、肩の上へ寄せて置く
bone("neck_01", (0, -9, 30), (0, -10.8, 32.5), "spine_02")
bone("neck_02", (0, -10.8, 32.5), (0, -12.2, 34.9), "neck_01")
bone("head", (0, -12.2, 34.9), V(0, -29, 46) + HO, "neck_02")
bone("jaw", V(0, -18, 39) + HO, V(0, -33, 37) + HO, "head")
TAIL = [(0, 19, 22), (0, 26.5, 18.5), (0, 33.5, 15), (0, 40, 12.6), (0, 46, 12.2), (0, 51.5, 15)]
for i in range(5):
    bone(f"tail_0{i+1}", TAIL[i], TAIL[i + 1], "pelvis" if i == 0 else f"tail_0{i}")
EYE_C, EYE_R = V(8.1, -26.2, 46.8) + HO, V(3.95, 3.95, 4.15)
EYE_F = norm(V(0.46, -0.89, 0.02))
FING = [(-4.6, "index"), (0.0, "middle"), (4.6, "pinky")]
HX, FX = 13.6, 13.4                      # 前足と後ろ足の、中心からの幅
for s, m in (("l", 1), ("r", -1)):
    bone(f"clavicle_{s}", (m * 4, -6, 28), (m * 10.5, -8, 24), "spine_02")
    bone(f"upperarm_{s}", (m * 10.5, -8, 24), (m * 13, -2.0, 14), f"clavicle_{s}")
    bone(f"lowerarm_{s}", (m * 13, -2.0, 14), (m * HX, -10.5, 6), f"upperarm_{s}")
    bone(f"hand_{s}", (m * HX, -10.5, 6), (m * HX, -16, 4), f"lowerarm_{s}")
    for dx, n in FING:
        bone(f"{n}_{s}", (m * (HX + dx * .9), -16, 3.2), (m * (HX + dx * 1.1), -22, 2.6), f"hand_{s}")
    bone(f"thumb_{s}", (m * (HX - 5), -10.5, 4.6), (m * (HX - 8.4), -14.5, 3.2), f"hand_{s}")
    bone(f"thigh_{s}", (m * 10, 14, 21), (m * 13, 7.5, 12.5), "pelvis")
    bone(f"calf_{s}", (m * 13, 7.5, 12.5), (m * FX, 15.5, 6.6), f"thigh_{s}")
    bone(f"foot_{s}", (m * FX, 15.5, 6.6), (m * FX, 7.5, 3.2), f"calf_{s}")
    bone(f"toes_{s}", (m * FX, 7.5, 3.2), (m * FX, 2, 2.4), f"foot_{s}")
    c = EYE_C * V(m, 1, 1)
    bone(f"eyelid_{s}", tuple(c), tuple(c + EYE_F * V(m, 1, 1) * 4), "head")

# ---------------------------------------------------------------- 距離関数
BODY_PRIMS, JAW_PRIMS = [], []  # (骨, 種類, 引数, つなぎの太さ)


def ell(b, c, r, k=2.0, to=None):
    (BODY_PRIMS if to is None else to).append((b, "e", (V(*c), V(*r)), k))


def cone(b, a, c, ra, rc, k=2.0, to=None):
    (BODY_PRIMS if to is None else to).append((b, "c", (V(*a), V(*c), ra, rc), k))


def box(b, c, h, r, k=2.0, to=None):
    """角の丸い箱"""
    (BODY_PRIMS if to is None else to).append((b, "b", (V(*c), V(*h), r), k))


ell("spine_01", (0, 3.5, 23.6), (12.4, 12, 11.2), 0)
ell("pelvis", (0, 12.5, 22.4), (12.2, 10.5, 11.2), 3)
ell("spine_02", (0, -6, 25.0), (12.6, 11.4, 12.2), 3)
cone("neck_01", (0, -7.5, 28), (0, -10.8, 32.5), 11.8, 11.4, 4)
cone("neck_02", (0, -10.8, 32.5), (0, -12.2, 35.5), 11.4, 11.0, 3)
# 頭: 角の丸い箱に、短く幅の広い鼻先
box("head", (0, -18.0, 46.6), (14.4, 12.6, 11.6), 10.6, 1.5)
ell("head", (0, -15.5, 50), (12.6, 12.2, 9.8), 3)
box("head", (0, -30.4, 41.3), (8.4, 7.2, 4.7), 4.2, 2.2)
cone("head", (0, -28, 48.8), (0, -35.4, 44.4), 3.4, 2.0, 1.8)
for m, s in ((1, "l"), (-1, "r")):
    ell("head", (m * 9.6, -22.5, 40.6), (6.2, 7.8, 5.8), 1.8)           # ふっくらした頬
    cone("head", (m * 4.4, -29.2, 52.6), (m * 12.2, -23.5, 53.0), 2.2, 2.6, 2.6)   # なだらかな眉
    cone("head", (m * 2.6, -36.0, 44.2), (m * 3.4, -34.0, 44.4), 1.3, 1.1, .9)     # 鼻
    cone("head", (m * 8, -14, 53), (m * 10.4, -13.2, 56.6), 6.0, 4.9, 2.0)         # 角の根元
# 尾
for i, (ra, rb) in enumerate(((8.2, 7.5), (7.5, 6.5), (6.5, 5.3), (5.3, 4.2), (4.2, 3.0))):
    cone(f"tail_0{i+1}", TAIL[i], TAIL[i + 1], ra, rb, 3 if i == 0 else 1)
for m, s in ((1, "l"), (-1, "r")):
    ell(f"upperarm_{s}", (m * 11.6, -7.6, 23), (5.8, 7.4, 8.4), 1.4)
    cone(f"upperarm_{s}", (m * 12, -7.4, 21), (m * 13, -2.4, 14), 6.2, 5.6, 1.4)
    cone(f"lowerarm_{s}", (m * 13, -2.4, 14), (m * HX, -10.4, 6.4), 5.6, 5.6, 1.2)
    ell(f"hand_{s}", (m * HX, -12.6, 4.9), (7.5, 7.0, 5.3), 1.4)         # 厚い手のひら
    ell(f"thigh_{s}", (m * 11.8, 12.5, 18), (6.6, 9.4, 9.6), 1.4)
    cone(f"calf_{s}", (m * 13, 8, 12.5), (m * FX, 15, 7), 5.8, 4.6, 1.2)
    cone(f"foot_{s}", (m * FX, 15.2, 6), (m * FX, 9.5, 4.4), 4.7, 5.2, 1.2)
    ell(f"foot_{s}", (m * FX, 9.5, 4.2), (7.2, 5.8, 4.6), 1.2)
# 下あご。口の線は、両端が少し上がる
ell("jaw", (0, -26.6, 37.4), (8.9, 10.2, 3.6), 0, JAW_PRIMS)
ell("jaw", (0, -19, 38.5), (9.4, 6, 3.6), 1.5, JAW_PRIMS)
for m in (1, -1):
    cone("jaw", (m * 5.6, -34.0, 38.0), (m * 10.4, -28.2, 38.9), 1.5, 1.25, 1.0, JAW_PRIMS)
    cone("jaw", (m * 10.4, -28.2, 38.9), (m * 13.0, -25.0, 40.4), 1.25, .6, .6, JAW_PRIMS)


for q in (BODY_PRIMS, JAW_PRIMS):
    for i, (b, kind, a, k) in enumerate(q):
        if b in ("head", "jaw"):
            q[i] = (b, kind, (a[0] + HO, a[1] + HO, *a[2:]) if kind == "c" else (a[0] + HO, *a[1:]), k)


def sd(kind, a, P, grow=0.0):
    if kind == "e":
        c, r = a
        r = r + grow
        q = P - c
        k0 = np.sqrt(((q / r) ** 2).sum(-1)) + 1e-9
        k1 = np.sqrt(((q / (r * r)) ** 2).sum(-1)) + 1e-9
        return k0 * (k0 - 1) / k1
    if kind == "b":
        c, h, r = a
        q = np.abs(P - c) - (h - r)
        return np.sqrt((np.maximum(q, 0) ** 2).sum(-1)) + np.minimum(q.max(-1), 0) - r - grow
    p, q, ra, rb = a
    d = q - p
    t = np.clip(((P - p) @ d) / (d @ d), 0, 1)
    return np.sqrt(((P - p - t[..., None] * d) ** 2).sum(-1)) - (ra + (rb - ra) * t) - grow


def union(prims, P, grow=0.0):
    out = None
    for _, kind, a, k in prims:
        d = sd(kind, a, P, grow)
        if out is None:
            out = d
        elif k <= 0:
            out = np.minimum(out, d)
        else:
            h = np.clip(k - np.abs(out - d), 0, None) / k
            out = np.minimum(out, d) - h * h * k * .25
    return out


def f_jaw(P):
    return union(JAW_PRIMS, P)


def f_body(P):
    """頭は下あごの奥まで詰まった形にする。あごは上から重ねるので、口の端にすき間ができない"""
    d = union(BODY_PRIMS, P)
    for m in (1, -1):
        d = np.maximum(d, -sd("e", (EYE_C * V(m, 1, 1), EYE_R), P, .22))  # 目のくぼみ
        d = np.maximum(d, -sd("c", (V(m * 3.0, -38.2, 44.0) + HO, V(m * 2.9, -36.2, 44.4) + HO, .8, .45), P))
    return np.maximum(d, .15 - P[..., 2])                              # 足の裏は平ら


def neighbors(T):
    """三角形ごとの、3辺の隣"""
    em = {}
    nb = -np.ones((len(T), 3), int)
    for t, tri in enumerate(T.tolist()):
        for e in range(3):
            a, b = tri[e], tri[(e + 1) % 3]
            if em.get((b, a)):
                o, oe = em[(b, a)].pop()
                nb[t, e], nb[o, oe] = o, t
            else:
                em.setdefault((a, b), []).append((t, e))
    return nb


def surface(f, lo, hi, h):
    """naive surface nets。三角形の網を返す。"""
    ax = [np.arange(lo[i], hi[i] + h, h) for i in range(3)]
    P = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    F = np.empty(P.shape[:3])
    B = 10                                      # 表面から遠い塊は中心の値だけで済ませる
    blocks = [(i, j, k) for i in range(0, F.shape[0], B) for j in range(0, F.shape[1], B) for k in range(0, F.shape[2], B)]
    mid = f(np.array([np.array(lo) + (np.array(b) + B / 2) * h for b in blocks]))
    for (i, j, k), d in zip(blocks, mid):
        q = np.s_[i:i + B, j:j + B, k:k + B]
        F[q] = d if abs(d) > B * h * 1.9 else f(P[q])
    S = F < 0
    sh = [n - 1 for n in F.shape]
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    sl = lambda A, c: A[c[0]:c[0] + sh[0], c[1]:c[1] + sh[1], c[2]:c[2] + sh[2]]
    cnt = sum(sl(S, c).astype(int) for c in corners)
    act = (cnt > 0) & (cnt < 8)
    idx = -np.ones(sh, int)
    idx[act] = np.arange(act.sum())
    cell = np.argwhere(act)
    acc, n = np.zeros((len(cell), 3)), np.zeros(len(cell))
    for a in corners:
        for d in range(3):
            if a[d]:
                continue
            b = list(a)
            b[d] = 1
            fa = F[tuple((cell + a).T)]
            fb = F[tuple((cell + b).T)]
            m = (fa < 0) != (fb < 0)
            t = np.where(m, fa / np.where(m, fa - fb, 1), 0)
            p = np.tile(np.array(a, float), (len(cell), 1))
            p[:, d] = t
            acc[m] += p[m]
            n[m] += 1
    verts = np.array(lo) + (cell + acc / n[:, None]) * h
    tris = []
    for d in range(3):
        u, w = (d + 1) % 3, (d + 2) % 3
        A = np.moveaxis(S, (d, u, w), (0, 1, 2))
        I = np.moveaxis(idx, (d, u, w), (0, 1, 2))
        e = A[:-1, 1:-1, 1:-1] != A[1:, 1:-1, 1:-1]
        i, j, k = np.nonzero(e)
        ins = A[:-1, 1:-1, 1:-1][e]
        q = np.stack([I[i, j, k], I[i, j + 1, k], I[i, j + 1, k + 1], I[i, j, k + 1]], 1)
        q[~ins] = q[~ins][:, ::-1]
        tris += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    return biggest(verts, np.concatenate(tris))


def biggest(verts, T):
    """本体から切れた小さなかけらを捨てる"""
    nb = neighbors(T).tolist()
    seen, best = [False] * len(nb), []
    for t0 in range(len(nb)):
        if seen[t0]:
            continue
        seen[t0] = True
        comp = [t0]
        for t in comp:
            for o in nb[t]:
                if o >= 0 and not seen[o]:
                    seen[o] = True
                    comp.append(o)
        if len(comp) > len(best):
            best = comp
    T = T[best]
    used, inv = np.unique(T, return_inverse=True)
    return verts[used], inv.reshape(-1, 3)


def smooth_values(X, T, n, lam=.5):
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.concatenate([E, E[:, ::-1]])
    deg = np.bincount(E[:, 0], minlength=len(X))[:, None]
    for _ in range(n):
        S = np.stack([np.bincount(E[:, 0], X[E[:, 1], c], len(X)) for c in range(X.shape[1])], 1)
        X = X * (1 - lam) + lam * S / deg
    return X


# ---------------------------------------------------------------- 面へのまとめ
def facet_size(C):
    """場所ごとの面の大きさ（cm）。胸、額、肩、腿は大きく、顔先と足先は細かい。"""
    s = np.full(len(C), 5.4)

    def spot(c, r, v):
        c = V(*c)
        w = np.zeros(len(C))
        for m in (1, -1):
            w = np.maximum(w, np.exp(-(((C - c * V(m, 1, 1)) / r) ** 2).sum(1)))
        s[:] = s * (1 - w) + v * w
    spot((0, -18, 25), 8, 7.6)      # 胸
    spot((0, -8, 14), 9, 11)       # 腹
    spot(V(0, -20, 59) + HO, 9, 7.6)      # 額
    spot((17, -8, 23), 6.5, 7.6)    # 肩
    spot((18, 12, 19), 7, 8.0)      # 腿
    spot((9, 3, 33), 7, 7.0)        # 背の脇
    spot(V(0, -36, 42) + HO, 6.5, 3.4)      # 鼻先
    spot(V(9, -29, 46.6) + HO, 4.5, 2.3)  # 目の周り
    spot((HX, -14, 4), 7, 4.0)      # 前足
    spot((FX, 8, 3), 6, 3.8)        # 後ろ足
    spot((0, 48, 13), 8, 4.0)       # 尾の先
    # 場所ごとに少しだけ大小の差をつける
    cells = np.floor(C / 7.5).astype(int)
    h = (cells[:, 0] * 73856093 ^ cells[:, 1] * 19349663 ^ cells[:, 2] * 83492791) % 997 / 997
    return s * (.82 + .42 * h)


def cluster(X, T, scale=1.0, iters=12):
    A, B, Cc = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    N = np.cross(B - A, Cc - A)
    area = np.linalg.norm(N, axis=1) / 2
    N /= 2 * area[:, None] + 1e-12
    C = (A + B + Cc) / 3
    S = facet_size(C) * scale
    nb = neighbors(T)
    seeds, sc = [], np.zeros((0, 3))
    for t in rng.permutation(len(T)):
        if not len(sc) or (((sc - C[t]) ** 2).sum(1)).min() > (S[t] * .82) ** 2:
            seeds.append(t)
            sc = np.vstack([sc, C[t]])
    print("facets seeded:", len(seeds))
    px, pc, ps = N[seeds].copy(), C[seeds].copy(), S[seeds].copy()
    nbl, Nl, Cl, Sl = nb.tolist(), N.tolist(), C.tolist(), S.tolist()
    for it in range(iters):
        lab = [-1] * len(T)
        heap = []

        px_, pc_, ps_ = px.tolist(), pc.tolist(), ps.tolist()

        def cost(t, r):
            a, b, c = Nl[t]
            x, y, z = px_[r]
            d, e, f = Cl[t]
            u, v, w = pc_[r]
            return (a - x) ** 2 + (b - y) ** 2 + (c - z) ** 2 + .12 * ((d - u) ** 2 + (e - v) ** 2 + (f - w) ** 2) / (ps_[r] * Sl[t])
        for r, t in enumerate(seeds):
            heapq.heappush(heap, (-1.0, int(t), r))
        while heap:
            _, t, r = heapq.heappop(heap)
            if lab[t] >= 0:
                continue
            lab[t] = r
            for o in nbl[t]:
                if o >= 0 and lab[o] < 0:
                    heapq.heappush(heap, (cost(o, r), o, r))
        lab = np.array(lab)
        k = len(seeds)
        w = np.bincount(lab, area, k) + 1e-12
        px = np.stack([np.bincount(lab, area * N[:, i], k) for i in range(3)], 1)
        px /= np.linalg.norm(px, axis=1)[:, None] + 1e-12
        pc = np.stack([np.bincount(lab, area * C[:, i], k) for i in range(3)], 1) / w[:, None]
        if it < iters - 1:
            d = ((N - px[lab]) ** 2).sum(1) + .12 * ((C - pc[lab]) ** 2).sum(1) / S ** 2
            order = np.lexsort((d, lab))
            first = np.unique(lab[order], return_index=True)
            seeds = list(np.array(seeds))
            for r, i in zip(*first):
                seeds[r] = order[i]
    return lab, nb, N, C, area, S


def fix_regions(lab, nb, area, C, S):
    """小さすぎる面を隣へ合わせ、穴のあいた輪の面を分ける。"""
    nxt = lab.max() + 1
    for _ in range(8):
        changed = False
        a = np.bincount(lab, area, nxt)
        s = np.bincount(lab, S, nxt) / np.maximum(np.bincount(lab, minlength=nxt), 1)
        for r in np.nonzero((a > 0) & (a < .16 * s * s))[0]:
            ts = np.nonzero(lab == r)[0]
            o = nb[ts].ravel()
            o = lab[o[o >= 0]]
            o = o[o != r]
            if len(o):
                lab[ts] = np.bincount(o).argmax()
                changed = True
        ll, nl = lab.tolist(), nb.tolist()
        for r, ts in members(ll).items():
            if len(region_loops(ll, nl, r, ts)) > 1:
                ts = np.array(ts)
                q = C[ts] - C[ts].mean(0)
                u = np.linalg.svd(q, full_matrices=False)[2][0]
                side = q @ u > 0
                # 連結した部分ごとに番号を付け直す
                for sel in (ts[side], ts[~side]):
                    left = set(sel.tolist())
                    while left:
                        st = [left.pop()]
                        comp = list(st)
                        while st:
                            for o in nb[st.pop()]:
                                if o in left:
                                    left.discard(o)
                                    st.append(o)
                                    comp.append(o)
                        lab[comp] = nxt
                        nxt += 1
                changed = True
        if not changed:
            break
    return lab


TRI = None


def members(lab):
    o = {}
    for t, r in enumerate(lab):
        o.setdefault(r, []).append(t)
    return o


def region_loops(lab, nb, r, ts):
    """lab, nb は list。ts は面 r の三角形"""
    starts = [(t, e) for t in ts for e in range(3) if nb[t][e] < 0 or lab[nb[t][e]] != r]
    seen, loops = set(), []
    for s in starts:
        if s in seen:
            continue
        loop, cur = [], s
        while cur not in seen:
            seen.add(cur)
            t, e = cur
            loop.append((TRI[t][e], TRI[t][(e + 1) % 3]))
            e = (e + 1) % 3
            while nb[t][e] >= 0 and lab[nb[t][e]] == r:
                v = TRI[t][e]
                t = nb[t][e]
                e = TRI[t].index(v)
            cur = (t, e)
        loops.append(loop)
    return loops


def polygonize(X, T, scale=1.0, tol=.16):
    """一つながりの網を、平らな多角形の集まりにする。"""
    global TRI
    TRI = T.tolist()
    lab, nb, N, C, area, S = cluster(X, T, scale)
    clock("cluster")
    lab = fix_regions(lab, nb, area, C, S)
    clock("fix")
    loops = {}
    ll, nl = lab.tolist(), nb.tolist()
    for r, ts in members(ll).items():
        ls = region_loops(ll, nl, r, ts)
        loops[r] = [e[0] for e in max(ls, key=len)]
    bnd = {}
    for r, l in loops.items():
        for i, v in enumerate(l):
            bnd.setdefault(v, set()).update((l[i - 1], l[(i + 1) % len(l)]))
    keep = {v for v, o in bnd.items() if len(o) != 2}
    vs = {}
    for t, l in enumerate(lab.tolist()):
        for v in T[t].tolist():
            vs.setdefault(v, set()).add(l)
    keep |= {v for v in bnd if len(vs[v]) >= 3}
    pairs = {}

    def simplify(ch, size):
        a, b = X[ch[0]], X[ch[-1]]
        if len(ch) < 3:
            return
        q = X[ch[1:-1]] - a
        d = b - a
        L = np.linalg.norm(d)
        dist = np.linalg.norm(q - np.outer(q @ d / (L * L + 1e-9), d), axis=1) if L > .01 else np.linalg.norm(q, axis=1)
        i = int(dist.argmax()) + 1
        if dist[i - 1] > tol * size:
            keep.add(ch[i])
            simplify(ch[:i + 1], size)
            simplify(ch[i:], size)
    size_v = np.zeros(len(X))
    for i in range(3):
        size_v[T[:, i]] = S
    done = set()
    for r, l in loops.items():
        k = [i for i, v in enumerate(l) if v in keep]
        if len(k) < 2:
            for i in (0, len(l) // 3, 2 * len(l) // 3):
                keep.add(l[i])
            k = [i for i, v in enumerate(l) if v in keep]
        for a, b in zip(k, k[1:] + [k[0] + len(l)]):
            ch = [l[i % len(l)] for i in range(a, b + 1)]
            key = min(tuple(ch), tuple(ch[::-1]))
            if key in done:
                continue
            done.add(key)
            n0 = len(keep)
            simplify(list(key), size_v[key[len(key) // 2]])
            ends = tuple(sorted((key[0], key[-1])))
            if len(keep) == n0:
                if ends in pairs and len(key) > 2:
                    keep.add(key[len(key) // 2])
                pairs[ends] = 1
    polys = {r: [v for v in l if v in keep] for r, l in loops.items()}
    # 短い辺をつぶす
    for _ in range(6):
        v2f = {}
        for r, l in polys.items():
            for v in l:
                v2f.setdefault(v, set()).add(r)
        touched, n = set(), 0
        for r in list(polys):
            l = polys[r]
            for i in range(len(l)):
                a, b = l[i], l[(i + 1) % len(l)]
                if a in touched or b in touched or np.linalg.norm(X[a] - X[b]) > .24 * min(size_v[a], size_v[b]):
                    continue
                sh = v2f[a] & v2f[b]
                if (X[a][0] < 1e-6 or X[b][0] < 1e-6) and X[a][0] + X[b][0] > 0:
                    if X[b][0] < 1e-6:
                        a, b = b, a                       # 中心線の頂点を残す
                elif X[a][0] < 1e-6:
                    continue
                if len(sh) != 2 or any(len(polys[f]) <= 3 for f in sh):
                    continue
                for f in v2f[b]:
                    polys[f] = [x for x in ((a if x == b else x) for x in polys[f])]
                    polys[f] = [x for j, x in enumerate(polys[f]) if x != polys[f][j - 1]]
                for f in v2f[a] | v2f[b]:
                    touched.update(polys[f])
                touched.update((a, b))
                n += 1
                break
        if not n:
            break
    polys = {r: l for r, l in polys.items() if len(set(l)) >= 3}
    # 頂点を、まわりの平面の交わる所へ寄せる
    nr = lab.max() + 1
    w = np.bincount(lab, area, nr) + 1e-12
    PN = np.stack([np.bincount(lab, area * N[:, i], nr) for i in range(3)], 1)
    PN /= np.linalg.norm(PN, axis=1)[:, None] + 1e-12
    PC = np.stack([np.bincount(lab, area * C[:, i], nr) for i in range(3)], 1) / w[:, None]
    v2f = {}
    for r, l in polys.items():
        for v in l:
            v2f.setdefault(v, []).append(r)
    ids = {v: i for i, v in enumerate(v2f)}
    out = np.zeros((len(ids), 3))
    for v, fs in v2f.items():
        n = PN[fs]
        x0 = X[v]
        A = n.T @ n + .22 * np.eye(3)
        b = n.T @ ((n * (PC[fs] - x0)).sum(1))
        d = np.linalg.solve(A, b)
        L = np.linalg.norm(d)
        m = .4 * size_v[v]
        out[ids[v]] = x0 + d * min(1, m / (L + 1e-9))
    out[:, 2] = np.maximum(out[:, 2], .0)
    mid = np.array([X[v][0] < 1e-6 for v in v2f])
    out[:, 0] = np.where(mid, 0, np.maximum(out[:, 0], .05))
    return out, [[ids[v] for v in l] for l in polys.values()], list(v2f), size_v[list(v2f)]


# ---------------------------------------------------------------- 出力の入れ物
class Out:
    def __init__(self):
        self.v, self.w, self.f, self.m, self.n, self.c, self.sm = [], [], [], [], [], [], []

    def vert(self, p, w):
        self.v.append(tuple(p))
        self.w.append(w)
        return len(self.v) - 1

    def face(self, idx, mat, normal, cols, smooth=False):
        self.f.append(list(idx))
        self.m.append(mat)
        self.n.append(normal)
        self.c.append(cols)
        self.sm.append(smooth)


OUT = Out()


def cut_half(X, T):
    """x = 0 で切り、左（+X）だけを残す"""
    b = bmesh.new()
    vs = [b.verts.new(p) for p in X]
    for t in T.tolist():
        b.faces.new([vs[i] for i in t])
    bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], dist=.06, plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
    bmesh.ops.triangulate(b, faces=b.faces[:])
    b.verts.index_update()
    P = np.array([v.co for v in b.verts])
    P[P[:, 0] < .061, 0] = np.where(np.abs(P[P[:, 0] < .061, 0]) < .061, 0, P[P[:, 0] < .061, 0])
    F = np.array([[v.index for v in f.verts] for f in b.faces])
    b.free()
    return biggest(P, F)


def mirror(X, polys, W):
    """左半分を右へ写す。中心線の頂点は共有する"""
    n = len(X)
    ids, extra = {}, []
    for i, p in enumerate(X):
        ids[i] = i if p[0] == 0 else n + len(extra)
        if p[0] != 0:
            extra.append(i)
    sw = lambda k: k[:-2] + {"_l": "_r", "_r": "_l"}[k[-2:]] if k[-2:] in ("_l", "_r") else k
    flip = lambda w: {sw(k): v for k, v in w.items()}
    for i in range(n):
        if X[i][0] == 0:
            f = flip(W[i])
            W[i] = {k: (W[i].get(k, 0) + f.get(k, 0)) / 2 for k in {**W[i], **f}}
            top = sorted(W[i].items(), key=lambda x: -x[1])[:4]
            W[i] = {k: v / sum(x[1] for x in top) for k, v in top}
    return (np.vstack([X, X[extra] * V(-1, 1, 1)]), polys + [[ids[v] for v in l][::-1] for l in polys],
            W + [flip(W[i]) for i in extra])


def newell(P):
    Q = np.roll(P, -1, 0)
    return norm(np.array([((P[:, 1] - Q[:, 1]) * (P[:, 2] + Q[:, 2])).sum(),
                          ((P[:, 2] - Q[:, 2]) * (P[:, 0] + Q[:, 0])).sum(),
                          ((P[:, 0] - Q[:, 0]) * (P[:, 1] + Q[:, 1])).sum()]))


def split_facets(X, polys, sizes, hub=None):
    """辺の多すぎる面だけを対角線で割り、形のそろった大きな多角形にする。hub の頂点は火種のひびが集まる点"""
    out = []
    mid = X[:, 0] == 0
    X += rng.normal(0, .018, X.shape) * sizes[:, None]
    X[mid, 0] = 0
    for l in polys:
        todo = [l]
        while todo:
            q = todo.pop()
            k = len(q)
            if k < 7 and not (hub in q and k > 4):
                out.append(q)
                continue
            P = X[q]
            n = newell(P)
            best = None
            for i in range(k):
                for j in range(i + 2, k):
                    if i == 0 and j == k - 1:
                        continue
                    d = P[j] - P[i]
                    L = np.linalg.norm(d)
                    ok = True
                    mn = 9
                    for a, b, sgn in ((i, j, 1), (j, i, -1)):   # 両側に面が残る対角線だけ
                        ids = [(a + x) % k for x in range(1, (b - a) % k)]
                        h = [np.cross(d, P[x] - P[i]) @ n / L * -sgn for x in ids]
                        mn = min(mn, max(h) / L)
                        ok &= min(h) > .06 * L
                    if ok and mn > .13:
                        sc = rng.random() + (3 if hub in (q[i], q[j]) else 0)
                        if best is None or sc > best[0]:
                            best = (sc, i, j)
            if best is None:
                out.append(q)
                continue
            _, i, j = best
            todo += [q[i:j + 1], q[j:] + q[:i + 1]]
    return out


def chamfer(X, polys, W, width, mats=None, glow=None, irid=.30, shade=1.0):
    """面を少し縮め、間を細い面取りで埋める。glow: {(a,b): ({頂点: 幅}, 明るさ)}"""
    glow = glow or {}
    ew = lambda a, b: glow[(min(a, b), max(a, b))][0].get(a, width) if (min(a, b), max(a, b)) in glow else width   # a の側の幅
    eb = lambda a, b: glow.get((min(a, b), max(a, b)), (width, 0))[1]
    vb = {}
    for a, b in glow:
        vb[a], vb[b] = EMB.get(a, .06), EMB.get(b, .06)
    edge, start, vmat = {}, {}, {}
    for fi, l in enumerate(polys):
        P = X[l]
        n = newell(P)
        k = len(l)
        ids = []
        for i in range(k):
            p, v, q = P[i - 1], P[i], P[(i + 1) % k]
            e1, e2 = p - v, q - v
            l1, l2 = np.linalg.norm(e1), np.linalg.norm(e2)
            e1, e2 = e1 / (l1 + 1e-9), e2 / (l2 + 1e-9)
            w1, w2 = ew(l[i], l[i - 1]), ew(l[i], l[(i + 1) % k])
            s = n @ np.cross(e2, e1)
            if abs(s) < .2:
                o = np.cross(n, e2) * (w1 + w2) / 2
            else:
                o = (e2 * w1 + e1 * w2) / s
            L = np.linalg.norm(o)
            m = min(2.6 * max(w1, w2), .34 * min(l1, l2))
            ids.append(OUT.vert(v + o * min(1, m / (L + 1e-9)), W[l[i]]))
        r = rng.random()
        g = (rng.random() ** .6 if rng.random() < irid else rng.random() * .04) * shade
        mat = mats[fi] if mats else BODY
        OUT.face(ids, mat, n, [(r, g, vb.get(v, 0) * .35, 1) for v in l])
        for i in range(k):
            a, b = l[i], l[(i + 1) % k]
            edge[(a, b)] = (ids[i], ids[(i + 1) % k], n, mat)
            vmat[ids[i]] = mat
            start[(a, b)] = (ids[i], l[i - 1])     # a の角: 次の頂点 b, 前の頂点
    for (a, b), (i, j, n, mat) in edge.items():
        if a < b and (b, a) in edge:
            i2, j2, n2, m2 = edge[(b, a)]
            g = eb(a, b)
            nn = norm(n + n2)
            ca, cb = (vb.get(a, 0), vb.get(b, 0)) if g else (0, 0)
            OUT.face([j, i, j2, i2], EMBER if g else min(mat, m2), nn,
                     [(1, .12, x, 1) for x in (cb, ca, ca, cb)])
    # 角の小さな面
    done = set()
    for (a, b) in start:
        if (a, b) in done:
            continue
        ring, cur = [], b
        while (a, cur) in start and (a, cur) not in done:
            done.add((a, cur))
            i, prev = start[(a, cur)]
            ring.append(i)
            cur = prev
        if len(ring) >= 3 and cur == b:
            P = np.array([OUT.v[i] for i in ring])
            n = newell(P)
            g = vb.get(a, 0)
            OUT.face(ring, EMBER if g else min(vmat[i] for i in ring), n, [(1, .12, g, 1)] * len(ring))


def frame_sweep(path, rings, sides, tip, twist=0.0, jag=0.0, up=(0, 0, 1), cap=None, jit=.07, smooth=0, phase=.5):
    """道に沿って断面を並べた閉じた形。rings: [(ru, rv)]。cap は折れた断面のぎざぎざの高さ。"""
    path = [V(*p) for p in path]
    if smooth:                                      # 道と太さをなめらかに補う
        n0 = len(path)
        q = np.array(path + ([V(*tip)] if tip is not None else []))
        rr = np.array(list(rings) + ([(0, 0)] if tip is not None else []), float)

        def cr(A, t):
            i = min(int(t), len(A) - 2)
            f = t - i
            a, b, c, d = A[max(i - 1, 0)], A[i], A[i + 1], A[min(i + 2, len(A) - 1)]
            return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)
        ts = np.linspace(0, len(q) - 1, smooth + (1 if tip is not None else 0))
        if tip is not None:
            ts = ts[:-1]
        path = [cr(q, t) for t in ts]
        rings = [np.maximum(cr(rr, t), .12) for t in ts]
    X, polys = [], []
    n = len(path)
    for i, p in enumerate(path):
        t = norm(path[min(i + 1, n - 1)] - path[max(i - 1, 0)])
        u = norm(np.cross(np.array(up, float), t))
        w = np.cross(t, u)
        ru, rv = rings[i]
        for s in range(sides):
            a = 2 * math.pi * (s + phase) / sides + twist * i
            j = 1 + rng.uniform(-jit, jit)
            q = p + u * math.cos(a) * ru * j + w * math.sin(a) * rv * j
            if cap and i == n - 1:                  # 前へ傾いて割れ（正面から断面が見える）、ふちが細かく欠けた断面
                q = q + t * (cap * (1.7 * math.cos(a - 1.9) + (.3 if s % 3 == 0 else -.2) + rng.uniform(-.25, .25)))
            elif 0 < i:
                q = q + t * rng.uniform(-jag, jag)
            X.append(q)
    for i in range(n - 1):
        for s in range(sides):
            a, b = i * sides + s, i * sides + (s + 1) % sides
            q = [a, b, b + sides, a + sides]
            if sides > 5 and rng.random() < .65:        # 角の面が市松模様にならないように割る
                d = int(rng.random() < .5)
                polys += [[q[d], q[d + 1], q[d + 2]], [q[d], q[d + 2], q[(d + 3) % 4]]]
            else:
                polys.append(q)
    mats = [BODY] * len(polys)
    polys.append(list(range(sides))[::-1])
    mats.append(BODY)
    top = (n - 1) * sides
    if tip is not None:
        X.append(V(*tip))
        for s in range(sides):
            polys.append([top + s, top + (s + 1) % sides, len(X) - 1])
            mats.append(BODY)
    else:
        t = norm(path[-1] - path[-2])
        ru = rings[-1][0]
        c0 = np.mean(X[top:top + sides], 0)
        inner = len(X)
        for s in range(sides):                       # 断面の内側の、段のある輪
            X.append(c0 + (X[top + s] - c0) * rng.uniform(.30, .72) + t * (rng.uniform(.3, 1.3) if s % 2 else rng.uniform(-2.4, -1.2)) * (cap or 1))
        for s in range(sides):
            a, b = top + s, top + (s + 1) % sides
            c, d = inner + (s + 1) % sides, inner + s
            polys += [[a, b, c], [a, c, d]]
            mats += [FRACTURE] * 2
        X.append(c0 - t * .5 * (cap or 1) + V(.7, .4, 0))
        for s in range(sides):
            polys.append([inner + s, inner + (s + 1) % sides, len(X) - 1])
            mats.append(FRACTURE)
    X = np.array(X)
    # 向きが裏返っていたら直す
    vol = sum(X[l[0]] @ np.cross(X[l[i]], X[l[i + 1]]) for l in polys for i in range(1, len(l) - 1))
    if vol < 0:
        polys = [l[::-1] for l in polys]
    return X, polys, mats


def piece(res, w, width=.13, irid=.35, shade=1.0, mat=None, at=None):
    X, polys, mats = res
    if at is not None:
        X = X + at
    if mat is not None:
        mats = [mat] * len(polys)
    chamfer(X, polys, [w] * len(X), width, mats, irid=irid, shade=shade)


# ---------------------------------------------------------------- 体
def weights_at(P):
    names = sorted({p[0] for p in BODY_PRIMS})
    D = np.full((len(P), len(names)), 1e9)
    for b, kind, a, k in BODY_PRIMS:
        i = names.index(b)
        D[:, i] = np.minimum(D[:, i], sd(kind, a, P))
    D -= D.min(1)[:, None]
    W = np.exp(-(D / 1.3) ** 1.5)
    return names, W / W.sum(1)[:, None]


def to_dicts(names, W):
    out = []
    for row in W:
        o = np.argsort(-row)[:4]
        o = [i for i in o if row[i] > .02]
        s = sum(row[i] for i in o)
        out.append({names[i]: float(row[i] / s) for i in o})
    return out


print("surface...")
X, T = surface(f_body, (-23, -40, -1.0), (23, 58, 64), .5)
X, T = cut_half(smooth_values(X, T, 2, .5), T)
clock(f"dense tris {len(T)}")
names, W = weights_at(X)
W = smooth_values(W, T, 8, .6)
PX, polys, src, SZ = polygonize(X, T)
PW = to_dicts(names, W[src])
print("body facets", len(polys))

# 胸の火種: 胸の中央に近い頂点から、面の境目に沿って細く漏れる
target = V(0, -7.6, 13.6)                         # 座って体を起こすと、胸の真ん中に来る所
# 胸の中心線の上の、いちばん近い所に、ひびの集まる頂点を足す
best = None
for l in polys:
    for i in range(len(l)):
        A, B = PX[l[i]], PX[l[(i + 1) % len(l)]]
        if A[0] == 0 and B[0] == 0:
            k = min(.8, max(.2, (target - A) @ (B - A) / ((B - A) @ (B - A))))
            d = np.linalg.norm(A + (B - A) * k - target)
            if best is None or d < best[0]:
                best = (d, l, i, k)
_, l, i, k = best
a, b = l[i], l[(i + 1) % len(l)]
v0 = len(PX)
PX = np.vstack([PX, PX[a] + (PX[b] - PX[a]) * k])
SZ = np.append(SZ, SZ[a])
PW.append(dict(PW[a if k < .5 else b]))
l.insert(i + 1, v0)
polys = split_facets(PX, polys, SZ, v0)
# 火種の頂点から、向きの散らばる2本の対角線を引く（左右に写すので、中心線と合わせて6本のひびになる）
for want in (.7, 2.3):
    for n_, l in enumerate(polys):
        if v0 not in l or len(l) < 4:
            continue
        i = l.index(v0)
        q = l[i:] + l[:i]
        P = PX[q]
        nn = newell(P)
        cand = []
        for j in range(2, len(q) - 1):
            d = P[j] - P[0]
            h = [np.cross(d, P[x] - P[0]) @ nn * (1 if x > j else -1) for x in range(1, len(q)) if x != j]
            a_ = math.acos(max(-1, min(1, norm(d) @ V(0, -.93, .36))))
            if min(h) > 0:
                cand.append((abs(a_ - want), j))
        if cand and min(cand)[0] < .8:
            j = min(cand)[1]
            polys[n_:n_ + 1] = [q[:j + 1], [q[0]] + q[j:]]
            break
PX, polys, PW = mirror(PX, polys, PW)
print("facets after split", len(polys), "ember valence", sum(v0 in l for l in polys))
nbr = {}
for l in polys:
    for i in range(len(l)):
        nbr.setdefault(l[i], set()).add(l[i - 1])
        nbr.setdefault(l[i - 1], set()).add(l[i])
# 向きが散らばる5本を選び、うち2本だけ先へ延ばす
glow, rays = {}, []
EN = norm(V(0, -.36, -.93))                        # 火種の面の向き。前と下
EU = V(0, -.93, .36)
ang = lambda o, v: math.atan2((PX[o] - PX[v]) @ EU, PX[o][0] - PX[v][0])
gap = lambda a, b: abs((a - b + math.pi) % (2 * math.pi) - math.pi)
for o in sorted(nbr[v0], key=lambda o: -np.linalg.norm(PX[o] - PX[v0])):
    if len(rays) < 5 and all(gap(ang(o, v0), ang(r, v0)) > .75 for r in rays):
        rays.append(o)
        glow[(min(v0, o), max(v0, o))] = ({v0: .075, o: .03}, 1.0)
for r in rays[:3]:
    out = [o for o in nbr[r] if o != v0 and o not in nbr[v0] and gap(ang(o, r), ang(r, v0)) < 1.0]
    if out:
        o = min(out, key=lambda o: gap(ang(o, r), ang(r, v0)))
        glow[(min(r, o), max(r, o))] = ({r: .035, o: .015}, .3)
EMB = {v0: .42, **{r: .10 for r in rays}}
PX[v0] -= EN * 1.2                                  # まわりの面ごとくぼませ、火種を奥に置く
chamfer(PX, polys, PW, .085, glow=glow, irid=.25)
# 火種そのもの。くぼみの底で光る小さな結晶
c = PX[v0]
ring = [OUT.vert(c + V(1, 0, 0) * math.cos(a) * .72 + EU * math.sin(a) * .72 + EN * .05, PW[v0]) for a in [i * math.pi / 3 for i in range(6)]]
ci = OUT.vert(c + EN * .75, PW[v0])
for i in range(6):
    f = [ring[i], ring[(i + 1) % 6], ci]
    OUT.face(f, EMBER, newell(np.array([OUT.v[j] for j in f])), [(1, 0, .8, 1), (1, 0, .8, 1), (1, 0, 1, 1)])

# あご
JX, JT = surface(f_jaw, V(-17, -39, 31) + HO, V(17, -10, 46) + HO, .45)
JX, JT = cut_half(smooth_values(JX, JT, 2), JT)
jx, jp, _, jz = polygonize(JX, JT, .65)
jp = split_facets(jx, jp, jz)
jx, jp, _ = mirror(jx, jp, [{"jaw": 1.0}] * len(jx))
chamfer(jx, jp, [{"jaw": 1.0}] * len(jx), .08, irid=.25)

# ---------------------------------------------------------------- 角、破片、爪
H = {"head": 1.0}
piece(frame_sweep([(-8.2, -14, 53.5), (-12.6, -12.4, 57.6), (-16.8, -9.6, 60.6), (-19.4, -7.2, 64.6)],
                  [(5.6, 5.9), (5.0, 5.3), (4.3, 4.5), (3.1, 3.2)], 6, (-19.2, -6.2, 71.5),
                  twist=.10, jag=.3, up=(0, 1, 0), smooth=6), H, .13, .18, at=HO)
piece(frame_sweep([(8.2, -14, 53.5), (10.2, -13.4, 58.0), (11.6, -12.8, 62.0), (12.2, -12.4, 65.6)],
                  [(5.6, 5.9), (4.9, 5.2), (4.5, 4.8), (4.3, 4.6)], 8, None,
                  twist=.12, jag=.3, up=(0, 1, 0), cap=1.0, jit=.05), H, .14, .30, at=HO)


def ray(o, d):
    """外から体の表面までの点"""
    o, d = V(*o), norm(V(*d))
    t = 0
    for _ in range(80):
        s = float(union(BODY_PRIMS, (o + d * t)[None])[0])
        t += s * .8
        if s < .01:
            break
    return o + d * t


def body_w(p):
    n, w = weights_at(p[None])
    return to_dicts(n, w)[0]


def shard(p, up, back, h, lean, wide, long, sides=5):
    """後ろへ傾いた石の破片"""
    p, up, back = V(*p), norm(V(*up)), norm(V(*back))
    path = [p - up * h * .3, p + up * h * .18 + back * lean * .05, p + up * h * .55 + back * lean * .36]
    tip = p + up * h + back * lean
    piece(frame_sweep(path, [(wide * 1.25, long * 1.1), (wide * 1.2, long * 1.08), (wide * .75, long * .7)], sides, tip,
                      twist=.1, jag=.15, up=back, jit=.13), body_w(p), .11, .4)


# 背の破片: うなじから尾まで、大小をつけて後ろ向きに
for y, o, h, le, w, lg in ((-1.5, (0, .35, .93), 5.4, 4.0, 2.5, 3.0), (4.6, (0, .1, 1), 6.2, 4.6, 2.9, 3.4),
                           (11.0, (0, .1, 1), 5.6, 4.2, 2.7, 3.2), (17.2, (0, .3, 1), 4.8, 3.7, 2.4, 2.8),
                           (23.4, (0, .45, .9), 4.2, 3.2, 2.1, 2.5), (29.4, (0, .45, .9), 3.6, 2.8, 1.8, 2.2),
                           (35.2, (0, .4, .92), 3.1, 2.4, 1.6, 1.9), (40.6, (0, .25, .97), 2.6, 2.0, 1.3, 1.6)):
    o = norm(V(*o))
    p = ray(V(rng.uniform(-.2, .2), y, 28) + o * 25, -o)
    b = np.cross(o, V(-1, 0, 0))
    shard(p, o, b * np.sign(b[1]), h, le, w * .8, lg * .85)
# 後頭部から首
for z, h in ((54, 4.4), (45, 4.6)):
    p = ray((0, 14, z + HO[2]), (0, -1, 0))
    shard(p, (0, .85, .5), (0, .5, -.4), h, h * .3, 2.0, 2.3)
# 頬の後ろの破片
for m in (1, -1):
    for z, d, h, w in ((50.5, (.66, .74, .16), 7.4, 2.9), (44.6, (.68, .72, -.06), 6.0, 2.5), (39.4, (.62, .7, -.3), 4.0, 1.9)):
        d = norm(V(d[0] * m, d[1], d[2]))
        p = ray(V(m * 4, -17, z) + HO + d * 24, -d)
        base = p - d * 1.8
        piece(frame_sweep([base, p + d * h * .22, p + d * h * .6 + V(0, 0, .35)],
                          [(w * .72, w), (w * .72, w * 1.05), (w * .45, w * .62)], 5, p + d * h + V(0, 0, 1.3),
                          twist=.1, jag=.2, up=(0, 0, 1), jit=.1), H, .11, .45)
# 尾の刃: 上へ反った平たい刃と、下のかえし
TW = {"tail_05": 1.0}
piece(frame_sweep([(0, 47.5, 12.6), (0, 51.8, 15.4), (0, 54.2, 19.4), (0, 54.6, 23.4)],
                  [(3.8, 3.1), (5.0, 2.7), (4.3, 2.1), (2.7, 1.3)], 4, (0, 53.2, 28.6),
                  twist=0, jag=.2, up=(1, 0, 0), jit=.05, phase=0), TW, .13, .5)
piece(frame_sweep([(0, 49, 13.0), (0, 53.6, 12.6)], [(3.0, 2.4), (2.2, 1.6)], 4, (0, 58.2, 10.8),
                  up=(1, 0, 0), jit=.05, phase=0), TW, .11, .4)
# 指。角ばった太い石で、爪は指先の小さな面


def digit(base, tip, r, w):
    base, tip = V(*base), V(*tip)
    d = tip - base
    lift = V(0, 0, 1)
    path = [base - d * .2 + lift * .9, base + d * .32 + lift * .85, base + d * .70 + lift * .35, base + d * .95 - lift * .35]
    piece(frame_sweep(path, [(r * .78, r * .78), (r * 1.08, r * 1.04), (r, r * .95), (r * .62, r * .58)], 6,
                      tip + d * .07 - lift * r * .38, jit=.045, jag=.08, phase=0), w, .10, .22)


for s, m in (("l", 1), ("r", -1)):
    for dx, n in FING:
        k = 1.06 if dx == 0 else 1.0
        digit((m * (HX + dx * .92), -15.5, 3.5), (m * (HX + dx * 1.16), -15.5 - 7.0 * k, 2.6), 2.95 * k, {f"{n}_{s}": 1.0})
    digit((m * (HX - 5), -10.6, 4.8), (m * (HX - 9.0), -15.4, 3.5), 2.6, {f"thumb_{s}": 1.0})
    for dx in (-4.5, 0, 4.5):
        k = 1.06 if dx == 0 else 1.0
        digit((m * FX + dx * .92, 7.6, 3.3), (m * FX + dx * 1.12, 7.6 - 6.4 * k, 2.5), 2.85 * k, {f"toes_{s}": 1.0})
    # 上あごの牙
    q = ray((m * 5.0, -60, 39.0 + HO[2]), (0, 1, 0)) + V(0, -.05, .1)
    piece(frame_sweep([q + V(0, .4, .8), q], [(.6, .55), (.48, .43)], 5,
                      q + V(0, .12, -1.1), up=(0, 1, 0), jit=.04), H, .05, mat=FANG)


# ---------------------------------------------------------------- 目とまぶた
def eye(m, s):
    f = EYE_F * V(m, 1, 1)
    c = EYE_C * V(m, 1, 1)
    side = norm(np.cross(f, V(0, 0, 1)))
    up = np.cross(side, f)
    n = 28
    span = math.radians(84)

    def pt(u, v):
        r = math.hypot(u, v)
        a = r * span
        d = f * math.cos(a) + (side * u + up * v) / (r + 1e-9) * math.sin(a)
        return c + d * EYE_R, norm(d / EYE_R)
    ang = [2 * math.pi * i / n for i in range(n)]

    def slit(a):
        # 縦に細い、両端のとがった形
        v = math.sin(a) * .47
        u = math.copysign((1 - abs(math.sin(a)) ** 1.6) * .125, math.cos(a))
        return u, v
    rings = [[slit(a) for a in ang]]
    for q in (.33, .66, 1.0):
        rings.append([tuple(np.array(slit(a)) * (1 - q) + np.array((math.cos(a), math.sin(a))) * .68 * q) for a in ang])
    rings.append([(math.cos(a) * .78, math.sin(a) * .78) for a in ang])
    rings.append([(math.cos(a), math.sin(a)) for a in ang])
    cols = [(.86, .27, .012, 1), (.70, .155, .006, 1), (.42, .062, .003, 1), (.09, .012, .001, 1), (.02, .006, .002, 1), (.01, .004, .002, 1)]
    w = {"head": 1.0}
    shared = {}

    def add(mat, pts, cs):
        P = [pt(*q) for q in pts]
        f_ = []
        for q in P:                                  # 隣の面と頂点を共有する
            key = tuple(np.round(q[0], 4))
            if key not in shared:
                shared[key] = OUT.vert(q[0], w)
            f_.append(shared[key])
        nn = newell(np.array([p[0] for p in P]))
        ns = [p[1] for p in P]
        if nn @ ns[0] < 0:
            f_, ns, cs = f_[::-1], ns[::-1], cs[::-1]
        OUT.face(f_, mat, ns, cs, True)
    for i in range(n):
        j = (i + 1) % n
        add(PUPIL, [(0, rings[0][i][1] * .6), rings[0][i], rings[0][j], (0, rings[0][j][1] * .6)], [(0, 0, 0, 1)] * 4)
        for k in range(len(rings) - 1):
            t = [[tuple(np.array(cols[q][:3]) * (1 + (.42 * math.sin(x * 2.4) if q in (1, 2) else 0))) + (1,) for x in (i, i + 1)] for q in (k, k + 1)]
            add(IRIS if k < 4 else PUPIL, [rings[k][i], rings[k + 1][i], rings[k + 1][j], rings[k][j]], [t[0][0], t[1][0], t[1][1], t[0][1]])
    # 目のふち: 目を囲む角ばった輪
    k = 11
    X = []
    for a_, sc in ((60, 1.02), (72, 1.10), (90, 1.08), (90, .96)):
        for i in range(k):
            q = 2 * math.pi * (i + .5) / k
            th = math.radians(a_)
            d = f * math.cos(th) + (side * math.cos(q) + up * math.sin(q)) * math.sin(th)
            X.append(c + d * EYE_R * sc)
    polys = [[r * k + i, r * k + (i + 1) % k, ((r + 1) % 4) * k + (i + 1) % k, ((r + 1) % 4) * k + i] for r in range(4) for i in range(k)]
    X = np.array(X)
    vol = sum((X[l[0]] - c) @ np.cross(X[l[i]] - c, X[l[i + 1]] - c) for l in polys for i in (1, 2))
    chamfer(X, polys if vol > 0 else [l[::-1] for l in polys], [w] * len(X), .05, irid=.12)
    # まぶた: 目の横軸を中心に回る殻。閉じるときは eyelid を回す
    na, nb_ = 5, 6
    X, polys = [], []
    for sh in (.42, .12):
        for i in range(na):
            for k in range(nb_):
                be = math.radians(-78 + 156 * k / (nb_ - 1))
                tilt = math.radians(6) * math.sin(be) * m         # 目尻をわずかに下げ、落ち着いた目にする
                al = math.radians(47 + 93 * i / (na - 1)) + tilt * (1 - i / (na - 1)) * -1
                d = side * math.sin(be) + (f * math.cos(al) + up * math.sin(al)) * math.cos(be)
                X.append(c + d * (EYE_R + sh))
    g = lambda sh, i, k: sh * na * nb_ + i * nb_ + k
    for i in range(na - 1):
        for k in range(nb_ - 1):
            polys.append([g(0, i, k), g(0, i, k + 1), g(0, i + 1, k + 1), g(0, i + 1, k)])
            polys.append([g(1, i, k), g(1, i, k + 1), g(1, i + 1, k + 1), g(1, i + 1, k)][::-1])
    rim = [(0, k) for k in range(nb_)] + [(i, nb_ - 1) for i in range(1, na)] + \
          [(na - 1, k) for k in range(nb_ - 2, -1, -1)] + [(i, 0) for i in range(na - 2, 0, -1)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        polys.append([g(1, *a), g(1, *b), g(0, *b), g(0, *a)])
    X = np.array(X)
    vol = sum((X[l[0]] - c) @ np.cross(X[l[i]] - c, X[l[i + 1]] - c) for l in polys for i in range(1, len(l) - 1))
    if vol < 0:
        polys = [l[::-1] for l in polys]
    chamfer(X, polys, [{f"eyelid_{s}": 1.0}] * len(X), .05, irid=.2)


eye(1, "l")
eye(-1, "r")


# ---------------------------------------------------------------- 仕上がりの大きさ。角の先までで約63cm
SCALE = .885
OUT.v = [tuple(V(*p) * SCALE) for p in OUT.v]

# ---------------------------------------------------------------- Blender の物にする
def make_materials():
    ms = []
    for n in MATS:
        m = bpy.data.materials.new(n)
        nt = m.node_tree
        if nt is None:
            m.use_nodes = True
            nt = m.node_tree
        b = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
        L = nt.links.new
        node = nt.nodes.new
        att = node("ShaderNodeVertexColor")
        att.layer_name = "Col"
        sep = node("ShaderNodeSeparateColor")
        L(att.outputs[0], sep.inputs[0])

        def math_(op, a, c):
            q = node("ShaderNodeMath")
            q.operation = op
            for i, x in enumerate((a, c)):
                if isinstance(x, (int, float)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[0]
        R, G, B = sep.outputs
        if n == "M_Obsidian":
            # 光の当たる面にだけ出る虹色。面ごとの乱数で緑、青、紫に振り分ける
            geo = node("ShaderNodeTexCoord")
            noi = node("ShaderNodeTexNoise")
            noi.inputs["Scale"].default_value = .32
            noi.inputs["Detail"].default_value = 5
            L(geo.outputs["Object"], noi.inputs["Vector"])
            lw = node("ShaderNodeLayerWeight")
            hue = math_("ADD", math_("SUBTRACT", math_("MULTIPLY", R, .8), .12), math_("ADD", math_("MULTIPLY", noi.outputs[0], .55), math_("MULTIPLY", lw.outputs["Facing"], .25)))
            ramp = node("ShaderNodeValToRGB")
            L(hue, ramp.inputs[0])
            e = ramp.color_ramp.elements
            e[0].position, e[0].color = .25, (.03, .66, .32, 1)
            e[1].position, e[1].color = 1.0, (.02, .28, .20, 1)
            for p, c in ((.45, (.04, .78, .46, 1)), (.60, (.04, .24, .55, 1)), (.78, (.40, .17, .85, 1))):
                x = e.new(p)
                x.color = c
            patch = node("ShaderNodeTexNoise")
            patch.inputs["Scale"].default_value = .55
            patch.inputs["Detail"].default_value = 3
            L(geo.outputs["Object"], patch.inputs["Vector"])
            pr = node("ShaderNodeMapRange")
            pr.inputs[1].default_value, pr.inputs[2].default_value = .25, .60
            L(patch.outputs[0], pr.inputs[0])
            mask = math_("MULTIPLY", G, pr.outputs[0])
            mix = node("ShaderNodeMix")
            mix.data_type = "RGBA"
            L(mask, mix.inputs[0])
            mix.inputs[6].default_value = (.007, .007, .010, 1)
            L(ramp.outputs[0], mix.inputs[7])
            L(mix.outputs[2], b.inputs["Base Color"])
            L(math_("MULTIPLY", mask, .9), b.inputs["Metallic"])
            L(math_("ADD", math_("MULTIPLY", R, .16), .13), b.inputs["Roughness"])
            b.inputs["IOR"].default_value = 1.6
            b.inputs["Emission Color"].default_value = (1, .25, .03, 1)
            L(math_("MULTIPLY", math_("POWER", B, 2.0), .5), b.inputs["Emission Strength"])
        elif n == "M_Ember":
            b.inputs["Base Color"].default_value = (.02, .008, .004, 1)
            b.inputs["Emission Color"].default_value = (1, .15, .006, 1)
            L(math_("MULTIPLY", math_("POWER", B, 1.6), 3.2), b.inputs["Emission Strength"])
        elif n == "M_EyeIris":
            L(att.outputs[0], b.inputs["Base Color"])
            L(att.outputs[0], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = .20
            b.inputs["Roughness"].default_value = .06
            b.inputs["Coat Weight"].default_value = 1
        elif n == "M_EyePupil":
            b.inputs["Base Color"].default_value = (.002, .001, .001, 1)
            b.inputs["Roughness"].default_value = .06
        elif n == "M_HornFracture":
            b.inputs["Base Color"].default_value = (.20, .19, .23, 1)
            b.inputs["Roughness"].default_value = .38
        elif n == "M_Fang":
            b.inputs["Base Color"].default_value = (.72, .60, .44, 1)
            b.inputs["Roughness"].default_value = .3
        m.diffuse_color = ((.02, .02, .03, 1), (1, .3, .05, 1), (.9, .4, .05, 1), (0, 0, 0, 1), (.2, .2, .22, 1), (.8, .7, .5, 1))[MATS.index(n)]
        ms.append(m)
    return ms


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"
sc.unit_settings.scale_length = .01     # 1単位 = 1cm
sc.unit_settings.length_unit = "CENTIMETERS"
sc.render.fps = FPS

bm = bmesh.new()
lc = bm.loops.layers.float_color.new("Col")
uv = bm.loops.layers.uv.new("UVMap")
dl = bm.verts.layers.deform.verify()
gnames = list(BONES)
bv = []
for p, w in zip(OUT.v, OUT.w):
    x = bm.verts.new(p)
    for b, k in w.items():
        x[dl][gnames.index(b)] = k
    bv.append(x)
for f, mat, n, c, sm in zip(OUT.f, OUT.m, OUT.n, OUT.c, OUT.sm):
    if len(set(f)) != len(f):
        continue
    try:
        x = bm.faces.new([bv[i] for i in f])
    except ValueError:
        continue
    x.material_index = mat
    for l, cc in zip(x.loops, c):
        l[lc] = cc
bm.faces.ensure_lookup_table()
fn = bm.faces.layers.int.new("src")
good = [(f, n, sm) for f, n, sm in zip(OUT.f, OUT.n, OUT.sm) if len(set(f)) == len(f)]
assert len(good) == len(bm.faces), (len(good), len(bm.faces))
for i, x in enumerate(bm.faces):
    x[fn] = i
# 口の奥などに残る小さな穴をふさぐ（目の裏と火種の縁は開いたままでよい）
edges = [e for e in bm.edges if e.is_boundary and e.link_faces[0].material_index == BODY]
holes = bmesh.ops.holes_fill(bm, edges=edges, sides=16)["faces"]
for x in holes:
    x.normal_update()
    x[fn] = len(good)
    good.append((None, tuple(x.normal), False))
    for l in x.loops:
        l[lc] = (.5, 0, 0, 1)
print("holes filled:", len(holes))
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-6], context="FACES_ONLY")
# 面ごとに平らな向きを持たせる。UVは箱投影（20cmで1周）
bm.normal_update()
bm.faces.ensure_lookup_table()
loopn = []
for x in bm.faces:
    f, n, sm = good[x[fn]]
    for l in x.loops:
        a = int(np.argmax(np.abs(np.array(x.normal))))
        co = l.vert.co
        l[uv].uv = (co[(a + 1) % 3] / 20, co[(a + 2) % 3] / 20)
        if sm:
            loopn.append(None)
        else:
            nn = Vector(n)
            loopn.append(tuple(nn if nn.dot(x.normal) > .82 else x.normal))
# なめらかな面（目）は頂点の向きを使う
bm.verts.index_update()
i = 0
for x in bm.faces:
    f, n, sm = good[x[fn]]
    for l in x.loops:
        if sm:
            loopn[i] = tuple(n[f.index(l.vert.index)])
        i += 1
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Horo_Youryu")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Horo_Youryu", me)
sc.collection.objects.link(ob)
for m in make_materials():
    me.materials.append(m)
for g in gnames:
    ob.vertex_groups.new(name=g)
me.normals_split_custom_set(loopn)

arm = bpy.data.armatures.new("Armature")
rig = bpy.data.objects.new("Armature", arm)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for n, (h, t, p) in BONES.items():
    e = arm.edit_bones.new(n)
    e.head, e.tail = h * SCALE, t * SCALE
    if p:
        e.parent = arm.edit_bones[p]
    e.align_roll(Vector((0, 0, 1)) if abs((t - h)[2]) < .9 * np.linalg.norm(t - h) else Vector((0, -1, 0)))
bpy.ops.object.mode_set(mode="OBJECT")
arm.display_type = "STICK"
ob.parent = rig
ob.modifiers.new("Armature", "ARMATURE").object = rig

# ---------------------------------------------------------------- 動き
REST = {b.name: b.matrix_local.to_3x3() for b in arm.bones}
HEAD = {n: Vector(h) for n, (h, t, p) in BONES.items()}
TIP = {n: Vector(t) for n, (h, t, p) in BONES.items()}
R = lambda x=0, y=0, z=0: Euler([math.radians(a) for a in (x, y, z)], "XYZ").to_matrix()
# 角度の向き: x+ で前が下がる（うなずく）、z+ で左（+X）へ向く、y+ で左側が下がる
ORDER = list(BONES)
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"


def basis(d, n):
    d = d.normalized()
    n = (n - d * n.dot(d)).normalized()
    return Matrix((d, n, d.cross(n))).transposed()


MOVED = ("pelvis", "tail_01", "clavicle_l", "clavicle_r")      # 位置も動かす骨


def solve(p):
    """p: {'off': 腰の移動, 骨名: 回転, 'ik': {'hand_l': (位置, 手の回転), ...}, 'pole': {...}} → 骨ごとの局所回転"""
    D, H_, local, move = {}, {}, {}, {}
    off = Vector(p.get("off", (0, 0, 0)))
    ik = p.get("ik", {})
    chains = {}
    for s in "lr":
        chains[f"upperarm_{s}"] = (f"lowerarm_{s}", f"hand_{s}")
        chains[f"thigh_{s}"] = (f"calf_{s}", f"foot_{s}")
    preset = {}
    for b in ORDER:
        par = BONES[b][2]
        if par is None:
            D[b], H_[b] = Matrix.Identity(3), HEAD[b].copy()
            local[b] = Matrix.Identity(3)
            continue
        H_[b] = H_[par] + D[par] @ (HEAD[b] - HEAD[par]) + (off if b == "pelvis" else Vector(p.get("loc", {}).get(b, (0, 0, 0))))
        if b in MOVED:
            move[b] = REST[b].transposed() @ (D[par].transposed() @ Vector(p.get("loc", {}).get(b, (0, 0, 0))) if b != "pelvis" else off) * SCALE
        if b in chains and chains[b][1] in ik:
            lo, en = chains[b]
            tgt, rot = ik[en]
            tgt = Vector(tgt)
            S, E, W_ = HEAD[b], HEAD[lo], HEAD[en]
            a, c = (E - S).length, (W_ - E).length
            v = tgt - H_[b]
            L = min(max(v.length, abs(a - c) + .3), (a + c) * .998)
            dr = v.normalized()
            pole = p.get("pole", {}).get(en)
            rp = E - (S + W_) / 2
            pole = Vector(pole) if pole else D[par] @ rp
            pole = (pole - dr * pole.dot(dr)).normalized()
            ca = (a * a + L * L - c * c) / (2 * a * L)
            el = H_[b] + dr * a * ca + pole * a * math.sqrt(max(0, 1 - ca * ca))
            wr = H_[b] + dr * L
            nr = (W_ - S).cross(rp)
            nw = dr.cross(pole)
            preset[b] = basis(el - H_[b], nw) @ basis(E - S, nr).transposed()
            preset[lo] = basis(wr - el, nw) @ basis(W_ - E, nr).transposed()
            preset[en] = rot
        if b in preset:
            D[b] = preset[b]
        else:
            D[b] = D[par] @ p.get(b, Matrix.Identity(3))
        local[b] = D[par].transposed() @ D[b]
    return local, move


def action(name, frames, fn, loop=True):
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = act
    last = {}
    for f in range(frames + 1):
        loc, move = solve(fn((f % frames if loop else f) / frames, f))
        for b in rig.pose.bones:
            q = (REST[b.name].transposed() @ loc[b.name] @ REST[b.name]).to_quaternion()
            if b.name in last and last[b.name].dot(q) < 0:
                q.negate()
            last[b.name] = q
            b.rotation_quaternion = q
            b.keyframe_insert("rotation_quaternion", frame=f, group=b.name)
        for n in MOVED:
            rig.pose.bones[n].location = move[n]
            rig.pose.bones[n].keyframe_insert("location", frame=f, group=n)
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, frames
    act.use_cyclic = loop
    return act


sin = lambda t, ph=0.0: math.sin(2 * math.pi * (t + ph))


def ease(t, a, b):
    x = min(1, max(0, (t - a) / (b - a)))
    return x * x * x * (x * (6 * x - 15) + 10)


def keyed(t, ks):
    """[(時刻, 値)] をなめらかにつなぐ"""
    if t <= ks[0][0]:
        return ks[0][1]
    for (a, x), (b, y) in zip(ks, ks[1:]):
        if t <= b:
            return x + (y - x) * ease(t, a, b)
    return ks[-1][1]


I3 = Matrix.Identity(3)
FEET = ("hand_l", "hand_r", "foot_l", "foot_r")
STAND = {n: (HEAD[n].copy(), I3) for n in FEET}


def tail(t, amp=8, lift=0, cyc=1, ph=0.0, vert=2):
    return {f"tail_0{i+1}": R(lift + vert * sin(t * cyc, ph - i * .13 + .2), 0, amp * (.6 + .2 * i) * sin(t * cyc, ph - i * .12))
            for i in range(5)}


def lids(close):
    # まぶたは目の横軸で回す。0 = 開く、1 = 閉じる
    o = {}
    for s, m in (("l", 1), ("r", -1)):
        ax = Vector(np.cross(EYE_F * V(m, 1, 1), V(0, 0, 1))).normalized()
        o[f"eyelid_{s}"] = Quaternion(ax, math.radians(-98 * close)).to_matrix()
    return o


def blink(f, at):
    return max(0, 1 - abs(f - at) / 3)


def roll_foot(name, pos, pitch, toe=None):
    """つま先を支点に、かかとを上げる（pitch > 0）"""
    rot = R(pitch)
    j = HEAD[("middle_" if name.startswith("hand") else "toes_") + name[-1]]      # 指の付け根。指を逆に曲げれば床に付いたままになる
    piv = Vector((HEAD[name].x, j.y if toe is None else toe, j.z if toe is None else .6))
    return pos + piv - HEAD[name] + rot @ (HEAD[name] - piv), rot


def idle(t, f):
    br = sin(t * 2 % 1)
    p = {"off": (.35 * sin(t), 0, .28 * br - .25), "ik": dict(STAND)}
    p["spine_02"] = R(-1.4 * br)
    p["neck_01"] = R(1.0 * br, 0, 2 * sin(t))
    p["head"] = R(1.0 * sin(t, .1), 3 * sin(t, .15), 5 * sin(t, -.05))
    p.update(tail(t, 7))
    p.update(lids(max(blink(f, 34), blink(f, 78), blink(f, 84))))
    return p


def gait(t, phases, duty, stride, lift, fx=0.0, gap=3.0, wide=1.0):
    """gap: 前足を前へ、後ろ足を後ろへずらす量。wide: 後ろ足を外へ開く量（前足とぶつけない）"""
    ik, extra = {}, {}
    for n in FEET:
        u = (t + phases[n]) % 1
        front = n.startswith("hand")
        if u < duty:
            q = u / duty
            y = -stride / 2 + stride * q
            z, pitch = 0, 34 * ease(q, .68, 1.0)
        else:
            q = (u - duty) / (1 - duty)
            y = stride / 2 - stride * ease(q, 0, 1)
            z = lift * math.sin(math.pi * q) ** .9
            pitch = keyed(q, [(0, 34), (.35, 48 if front else 40), (.85, -14), (1, 0)])
        pos = HEAD[n] + Vector(((-1 if n[-1] == "l" else 1) * (fx if front else -wide), y + (-gap if front else gap), z))
        ik[n] = roll_foot(n, pos, pitch)
        curl = -pitch * (1 if u < duty else 1 - .6 * ease((u - duty) / (1 - duty), 0, .3)) if pitch > 0 else 0
        if front:
            for _, g in FING:
                extra[f"{g}_{n[-1]}"] = R(curl)
        else:
            extra[f"toes_{n[-1]}"] = R(curl)
    return ik, extra


def walk(t, f):
    ik, p = gait(t, {"hand_l": 0, "foot_r": .22, "hand_r": .5, "foot_l": .72}, .62, 14.5, 4.6, 1.0)
    p["ik"] = ik
    p["off"] = (1.0 * sin(t, -.02), 0, .7 * sin(t * 2 % 1, .05) - .9)
    p["pelvis"] = R(0, 3.5 * sin(t, .25), 4 * sin(t, .2))
    p["spine_01"] = R(0, -2 * sin(t, .25), -4 * sin(t, .2))
    p["spine_02"] = R(0, -3.5 * sin(t, .1), -4 * sin(t, .2))
    p["neck_01"] = R(-3 + 2.2 * sin(t * 2 % 1, .2), 0, 2 * sin(t, .2))
    p["head"] = R(-1 - 2.6 * sin(t * 2 % 1, .12), 3 * sin(t, .12), 2.5 * sin(t, .2))   # あごを上げて偉そうに
    p.update(tail(t, 10, 3, 1, .1))
    return p


TROT_N, TROT_DUTY, TROT_CMS = 11, .36, 110
TROT_STRIDE = TROT_CMS / SCALE / FPS * TROT_N * TROT_DUTY      # 足が滑らない歩幅


def trot(t, f):
    """早足。対角の足をそろえ、小さく弾む。ユウと並んで歩く速さ"""
    ik, p = gait(t, {"hand_l": 0, "foot_r": .03, "hand_r": .5, "foot_l": .53}, TROT_DUTY, TROT_STRIDE, 4.6, 2.2, 4.8, 3.6)
    p["ik"] = ik
    b = sin(t * 2 % 1, .02)
    p["off"] = (.5 * sin(t), 0, .9 * b - .9)
    p["pelvis"] = R(1.0 * b, 2.5 * sin(t, .25), 4 * sin(t, .2))
    p["spine_01"] = R(0, -1.5 * sin(t, .25), -4 * sin(t, .2))
    p["spine_02"] = R(-1.0 * b, -2 * sin(t, .15), -4 * sin(t, .2))
    p["neck_01"] = R(-2 + 1.6 * sin(t * 2 % 1, .2), 0, 2 * sin(t, .2))
    p["head"] = R(-1 - 2.0 * sin(t * 2 % 1, .12), 2 * sin(t, .12), 2 * sin(t, .2))
    p.update(tail(t, 8, 4, 1, .1, 3))
    return p


def run(t, f):
    ik, p = gait(t, {"foot_l": 0, "foot_r": .92, "hand_l": .50, "hand_r": .42}, .29, 22, 6.5, 3.2, 5.4, 4.4)
    p["ik"] = ik
    g = sin(t, -.10)
    p["off"] = (0, 0, 1.6 * sin(t * 2 % 1, .10) + .2)
    p["pelvis"] = R(-9 * g)
    p["spine_01"] = R(8 * g)
    p["spine_02"] = R(9 * g)
    p["neck_01"] = R(8 - 6 * g)
    p["neck_02"] = R(3 - 2 * g)
    p["head"] = R(-12 - 1.5 * g)
    p["jaw"] = R(9 + 3 * g)
    p.update(tail(t, 3, 2, 1, .3, 6))
    p["tail_01"] = R(8 * g + 3) @ p["tail_01"]       # 腰の揺れを打ち消し、尾を地面に当てない
    return p


def scrape(t, f):
    """左の前足で地面を二度かく。前へ出し、爪を立てて引く"""
    a = keyed(f, [(0, 0), (10, 1), (52, 1), (64, 0)])
    # y は前後、z は高さ、pi は手首の角度
    y = keyed(f, [(6, 0), (13, -7.5), (17, -7.5), (24, 7), (32, -8), (36, -8), (43, 8), (56, 0)])
    z = keyed(f, [(4, 0), (11, 8), (17, .5), (24, .7), (29, 8.5), (36, .5), (43, .9), (49, 4), (56, 0)])
    pi = keyed(f, [(4, 0), (10, 38), (17, 20), (24, 46), (29, 40), (36, 20), (43, 50), (50, 25), (56, 0)])
    pull = keyed(f, [(16, 0), (20, 1), (25, 0), (35, 0), (39, 1.2), (45, 0)])
    p = {"ik": dict(STAND)}
    p["ik"]["hand_l"] = roll_foot("hand_l", HEAD["hand_l"] + Vector((-1.0 * a, y, z + 1.3 * a + 1.0 * pull)), pi, -22.5)
    for _, g in FING:
        p[f"{g}_l"] = R(10 * a + 16 * pull)
    p["thumb_l"] = R(12 * a)
    p["off"] = (-2.6 * a, 1.2 * a + 1.2 * pull, -1.0 * a - .5 * pull)
    p["pelvis"] = R(1.5 * a, 2.5 * a, 0)
    p["spine_02"] = R(4 * a + 3 * pull, 2 * a, -4 * pull)
    p["neck_01"] = R(6 * a + 2 * pull, 0, 3 * a)
    p["head"] = R(6 * a - 2 * pull, -5 * a, 5 * a)
    p.update(tail(t, 9 * a, 4 * a, 2, 0, 2 * a))
    p.update(lids(.12 * a))
    return p


def snort(t, f):
    """息を吸って頭を引き、「ふん」と鼻を鳴らしてあごを上げる"""
    inh = keyed(f, [(0, 0), (13, 1), (16, 1), (20, 0)])
    out = keyed(f, [(15, 0), (19, 1), (26, .55), (36, .5), (48, 0)])
    sh = math.sin(max(0, f - 18) * 1.9) * math.exp(-max(0, f - 18) / 5) if f > 18 else 0
    p = {"ik": dict(STAND)}
    p["off"] = (0, 1.3 * inh - 1.4 * out, .7 * inh - .4 * out)
    p["spine_02"] = R(-6 * inh + 2 * out)
    p["neck_01"] = R(-8 * inh + 5 * out)
    p["neck_02"] = R(-4 * inh + 2 * out)
    p["head"] = R(11 * inh - 17 * out, 0, 3.5 * sh + 8 * keyed(f, [(24, 0), (31, 1), (37, 1), (48, 0)]))
    p["jaw"] = R(3 * inh + 9 * keyed(f, [(16, 0), (19, 1), (25, 0)]))
    p.update(tail(t, 0, 6 * inh - 3 * out, 1, 0, 0))
    p.update(lids(max(.75 * keyed(f, [(14, 0), (18, 1), (22, .4), (34, .4), (44, 0)]), 0)))
    return p


def droop(t, f):
    """うつむく。30コマ目から先は、うつむいたまま息をする"""
    a = ease(f, 0, 30)
    b = ease(f, 5, 36)
    br = math.sin(max(0, f - 30) / 60 * 2 * math.pi) if f > 30 else 0
    p = {"ik": dict(STAND)}
    p["off"] = (0, .6 * a, -2.2 * a + .25 * br)
    p["spine_02"] = R(8 * a - 1.0 * br)
    p["neck_01"] = R(17 * a - .8 * br)
    p["neck_02"] = R(12 * b)
    p["head"] = R(15 * b + .6 * br, 3 * b, -4 * b)
    p.update({f"tail_0{i+1}": R((-9, -2, 4, 5, 3)[i] * a, 0, 3 * b) for i in range(5)})
    p.update(lids(.5 * b + .5 * max(blink(f, 18), blink(f, 66))))
    return p


def seated(sit, rs, op, g, br):
    """座り姿。背中を立て、お尻を床につけ、後ろ足を体の両わきに畳む。
    sit: 座る、rs: 左の前足を上げる、op: 手のひらを開く（どれも 0〜1）、g: 3秒でひと回りする時間、br: 息"""
    p = {"ik": dict(STAND)}
    p["off"] = (-.8 * rs, 0, SIT_Z * sit + .12 * br)
    p["pelvis"] = R(-60 * sit)
    p["spine_01"] = R(-6 * sit)
    p["spine_02"] = R(4 * sit - 1.2 * br, 0, 3 * rs)
    p["neck_01"] = R(30 * sit + .8 * br)
    p["neck_02"] = R(24 * sit)
    p["head"] = R(8 * sit + .4 * br, 5 * op, 4 * rs)
    p["loc"] = {"tail_01": (0, 1.0 * sit, 4.2 * sit), "clavicle_l": (.6 * sit, 0, -2.6 * sit * (1 - rs)), "clavicle_r": (-.6 * sit, 0, -2.6 * sit)}
    p["clavicle_l"], p["clavicle_r"] = R(40 * sit * (1 - rs)), R(40 * sit)
    up = 2.2 * math.sin(math.pi * sit)                    # 床をこすらないよう、足を浮かせて運ぶ
    for s, m in (("l", 1), ("r", -1)):
        p["ik"][f"foot_{s}"] = (HEAD[f"foot_{s}"] + Vector((m * 5.4 * sit, 2.0 * sit, up)), R(0, 0, m * 16 * sit))
        p["ik"][f"hand_{s}"] = (HEAD[f"hand_{s}"] + Vector((-m * 3.4 * sit, 5.6 * sit, up * .7)), R(3 * sit, 0, m * 4 * sit))
        p.setdefault("pole", {})[f"foot_{s}"] = Vector((0, -.86, .1)) * (1 - sit) + Vector((m * .75, -.9, .8)) * sit
    if rs:
        a = p["ik"]["hand_l"][0]
        b = Vector((20.5, -14.5, 25.5 + .4 * br))
        mid = Vector((14, -18, 18))
        pos = a * (1 - rs) ** 2 + mid * 2 * rs * (1 - rs) + b * rs * rs
        rot = R(3 * sit * (1 - rs), 0, 4 * sit * (1 - rs) + 46 * rs) @ R(-14 * op + 30 * rs * (1 - op), 0, 0) @ R(0, 108 * op, 0)   # 手のひらを上へ返す
        p["ik"]["hand_l"] = (pos, rot)
        p["pole"]["hand_l"] = Vector((.9, .5, -1)) * rs + Vector((0, 1, .2)) * (1 - rs)
        for (dx, n) in FING:
            p[f"{n}_l"] = R(9 * op + 14 * rs * (1 - op), 0, dx * 1.5 * op)
        p["thumb_l"] = R(-8 * op, 0, -42 * op)
    p.update({f"tail_0{i+1}": R(TAIL_SIT[i] * sit, 0, (9 + 4 * sin(g, -i * .12)) * sit) for i in range(5)})
    return p


SIT_Z = -14.2
TAIL_SIT = (74, 14, -8, -14, -10)


def offer(t, f):
    """腰を下ろし、左の前足をユウへ差し出す。終わりの姿は OfferHold の始まりと同じ"""
    g = f / 90
    p = seated(ease(f, 0, 26), ease(f, 14, 40), ease(f, 28, 46), g, sin(g) * ease(f, 40, 62))
    p.update(lids(max(blink(f, 32), blink(f, 74)) * .95))
    return p


def offer_hold(t, f):
    """前足を差し出したまま、静かに息をする"""
    p = seated(1, 1, 1, t, sin(t))
    p.update(lids(blink(f, 52) * .95))
    return p


def sit_idle(t, f):
    """前足を下ろして座り、静かに息をする。体は OfferHold と同じ時間で揺れる"""
    p = seated(1, 0, 0, t, sin(t))
    p.update(lids(blink(f, 40) * .95))
    return p


ACTS = [("SitIdle", 90, sit_idle, True), ("OfferHold", 90, offer_hold, True), ("Trot", TROT_N, trot, True), ("Idle", 90, idle, True), ("Walk", 20, walk, True), ("Run", 12, run, True), ("Scrape", 66, scrape, False),
        ("Snort", 50, snort, False), ("Droop", 90, droop, False), ("OfferPaw", 90, offer, False)]
clock("mesh")
for a in ACTS:
    action(*a)
clock("actions")
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_start, sc.frame_end = 0, 90
sc.frame_set(0)

tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0), "max", co.max(0))
assert all(len(v.groups) for v in me.vertices)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "youryu.blend"))
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.fbx(filepath=os.path.join(DEST, "youryu.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"},
                         axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False,
                         bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                         bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
clock("DONE")
