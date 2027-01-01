"""翼龍ホロのモデルと骨を最初から作り直す。

  blender --background --factory-startup --python build_yokuryu.py [-- 出力先]

出力: yokuryu.blend（このファイルと同じフォルダ）。FBX は続けて anim_yokuryu.py を動かして作る
単位は cm、Z-up。Blender では -Y を向く（UE では +Y、標準のマネキンと同じ）。キャラクターの左は +X。

作り方は幼龍（../youryu/build_youryu.py）と同じ:
  1. 胴、首、脚、尾は、楕円体と円柱をつないだ距離関数から一つながりの体を作り、平らな面にまとめる
  2. 頭は断面を並べて面を直に置く。翼の骨、角、破片、刃、爪は、道に沿って断面を並べる
  3. 面の境目に細い面取りを入れる。ひびは、面の境目を彫った V 字の溝にする

頂点カラー "Col"（マスク。色ではない）:
  R = 面ごとの乱数、G = 虹色の出やすさ、B = ひびの光、A = 1
  目の材質だけは RGB がそのまま色
  M_WingFire は R = 膜ごとの乱数（折れた角の火だけは R = 1）、B = 縁に近いほど 1
M_WingFire の UV: U = 根元 0 から外の縁 1、V = 膜ごとに前の骨 0 から後ろの骨 1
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
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE      # 試し書き出しの先
SEED = 7
rng = np.random.default_rng(SEED)
T0 = time.time()


def clock(s):
    print(f"[{time.time() - T0:6.1f}s] {s}", flush=True)


random.seed(SEED)
V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)

MATS = ["M_Obsidian", "M_Ember", "M_WingFire", "M_HornFracture", "M_EyeIris", "M_EyePupil", "M_Fang"]
BODY, EMBER, FIRE, FRACTURE, IRIS, PUPIL, FANG = range(7)

# ---------------------------------------------------------------- 骨
BONES = {}  # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(names, pts, parent):
    for i, n in enumerate(names):
        bone(n, pts[i], pts[i + 1], parent if i == 0 else names[i - 1])


# 頭の座標 (横, 前, 上) から全体の座標へ。頭は首の先で 18 度うつむく
HO, HA = V(0, -155, 287), math.radians(18)


def H3(x, s, t):
    s = min(s, 34) + max(0, s - 34) * .86                  # 鼻先はやや短く
    return HO + V(x, -s * math.cos(HA) - t * math.sin(HA), -s * math.sin(HA) + t * math.cos(HA))


bone("root", (0, 0, 0), (0, 40, 0), None)
chain(["pelvis", "spine_01", "spine_02", "spine_03"],
      [(0, 72, 140), (0, 30, 143), (0, -8, 144), (0, -46, 148), (0, -88, 160)], "root")
NECK = [(0, -88, 160), (0, -114, 190), (0, -124, 222), (0, -128, 250), (0, -132, 274), (0, -146, 293)]
chain([f"neck_0{i+1}" for i in range(5)], NECK, "spine_03")
bone("head", NECK[5], H3(0, 70, 6), "neck_05")
bone("jaw", H3(0, 6, -7), H3(0, 70, -12), "head")
TAIL = [(0, 80, 124), (0, 110, 98), (0, 139, 78), (0, 172, 63), (0, 205, 55), (0, 237, 58), (0, 267, 71), (0, 290, 88), (0, 304, 103)]
chain([f"tail_0{i+1}" for i in range(8)], TAIL, "pelvis")
SHO, ELB, WRI, BAL = (24, -72, 130), (28, -56, 90), (25, -86, 33), (25, -98, 11)
HIP, KNE, HOC, BAH = (19, 60, 132), (27, 38, 73), (25, 88, 42), (25, 75, 11)
FING = [(-9.5, "index"), (0.0, "middle"), (9.5, "pinky")]
# 翼: 肩、肘、手首、指先。設定画と同じ、半ば開いて立てた形を基準にする
WSH, WEL, WWR = V(19, -52, 168), V(66, 12, 258), V(56, -14, 370)
WTIP = [V(170, 168, 392), V(176, 212, 302), V(142, 190, 212), V(104, 128, 150)]
WARC = [22, 20, 18, 16]                   # 指の反り（上へふくらむ量）
WFLANK = V(20, -22, 176)                   # 膜の後ろが体に付く所


def finger(i, u):
    """指 i の u（0=手首、1=先）の点"""
    a, b = WWR, WTIP[i]
    d = norm(b - a)
    up = norm(V(0, 0, 1) * .9 + V(0, .45, 0) - d * (d @ (V(0, 0, 1) * .9 + V(0, .45, 0))))
    return a + (b - a) * u + up * WARC[i] * 4 * u * (1 - u) * (1.25 - .5 * u)


SW = lambda p, m: V(p[0] * m, p[1], p[2])
EYE_C, EYE_R = H3(5.4, 34, 11.6), 6.6      # 目の玉。頭の前後の軸のまわりに丸い
for s, m in (("l", 1), ("r", -1)):
    q = lambda p: tuple(SW(p, m))
    bone(f"clavicle_{s}", q((8, -72, 162)), q(SHO), "spine_03")
    bone(f"upperarm_{s}", q(SHO), q(ELB), f"clavicle_{s}")
    bone(f"lowerarm_{s}", q(ELB), q(WRI), f"upperarm_{s}")
    bone(f"hand_{s}", q(WRI), q(BAL), f"lowerarm_{s}")
    for dx, n in FING:
        bone(f"{n}_{s}", q((25 + dx * .8, BAL[1] - 2, 9)), q((25 + dx * 1.5, BAL[1] - 37, 3)), f"hand_{s}")
    bone(f"thumb_{s}", q((22, -81, 22)), q((19, -65, 12)), f"hand_{s}")
    bone(f"thigh_{s}", q(HIP), q(KNE), "pelvis")
    bone(f"calf_{s}", q(KNE), q(HOC), f"thigh_{s}")
    bone(f"foot_{s}", q(HOC), q(BAH), f"calf_{s}")
    bone(f"toes_{s}", q(BAH), q((25, 42, 4)), f"foot_{s}")
    bone(f"eyelid_{s}", q(EYE_C), q(EYE_C + H3(0, 8, 0) - H3(0, 0, 0)), "head")
    bone(f"wing_upperarm_{s}", q(WSH), q(WEL), "spine_03")
    bone(f"wing_lowerarm_{s}", q(WEL), q(WWR), f"wing_upperarm_{s}")
    bone(f"wing_hand_{s}", q(WWR), q(WWR + V(5, -12, 16)), f"wing_lowerarm_{s}")
    for i in range(4):
        chain([f"wing_finger{i+1}_0{k+1}_{s}" for k in range(3)], [q(finger(i, u)) for u in (0, .34, .67, 1)], f"wing_hand_{s}")

# ---------------------------------------------------------------- 距離関数
BODY_PRIMS = []  # (骨, 種類, 引数, つなぎの太さ)。左半分だけ置き、x は絶対値で見る


def slab(b, a, c, mid, ru, rv, ea=.5, ec=.5, sides=6, up=(1, 0, 0), k=3.0, ext=(0, 0)):
    """角ばった筋肉。a から c へ、断面が角柱の紡錘。面が骨の流れに沿った細長い台形になる。
    mid: いちばん太い所（0〜1）、rv: up の向きの半径、ru: それと直交する向き、ea / ec: 両端の太さの割合、ext: 両端を延ばす長さ"""
    a, c = V(*a), V(*c)
    t = norm(c - a)
    u = norm(np.cross(np.array(up, float), t))
    w = np.cross(t, u)
    ring = lambda f, r: [a + (c - a) * f + (u * math.cos(q) * ru + w * math.sin(q) * rv) * r for q in [math.pi / 2 + 2 * math.pi * i / sides for i in range(sides)]]
    R = [ring(0, ea)] + ([ring(mid, 1)] if 0 < mid < 1 else []) + [ring(1, ec)]
    N, D = [-t, t], [-t @ a + ext[0], t @ c + ext[1]]
    for p, q in zip(R, R[1:]):
        for i in range(sides):
            n = norm(np.cross(p[(i + 1) % sides] - p[i], q[i] - p[i]))
            n = n if n @ (p[i] - a - t * ((p[i] - a) @ t)) > 0 else -n
            N.append(n)
            D.append(n @ p[i])
    BODY_PRIMS.append((b, "p", (np.array(N), np.array(D)), k))


# 胴
slab("spine_02", (0, -122, 152), (0, 14, 148), .40, 45, 29, .55, .5, 8, k=0)                 # 肋骨
slab("spine_03", (0, -120, 216), (0, -80, 84), .54, 45, 27, .72, .20, 8, k=8)                # 前へ張り出す深い胸
slab("spine_01", (0, -56, 146), (0, 50, 148), 0, 22.5, 16.5, 1, 1, 8, k=8)                    # 絞った腰
slab("pelvis", (0, -14, 150), (0, 108, 116), .56, 30, 21, .5, .55, 8, k=10)


def miter(P, i, r):
    """折れ目の外側に、すき間ができないだけ延ばす長さ"""
    if i <= 0 or i >= len(P) - 1:
        return 0
    a, b = norm(V(*P[i]) - V(*P[i - 1])), norm(V(*P[i + 1]) - V(*P[i]))
    return r * math.tan(math.acos(min(1, a @ b)) / 2) + .5


NR = [42, 36, 28.5, 22.5, 17.5, 15]                       # 首は、あごの下で細く、根元へ広がる
for i in range(5):
    slab(f"neck_0{i+1}", NECK[i], NECK[i + 1], 1, NR[i], NR[i] * .70, 1, NR[i + 1] / NR[i], 8, k=8 if i == 0 else 4, ext=(miter(NECK, i, NR[i]), miter(NECK, i + 1, NR[i + 1])))
TR = [26, 23, 20, 16.5, 13.2, 10.8, 8.8, 7.4, 6.4]
for i in range(8):
    slab(f"tail_0{i+1}", TAIL[i], TAIL[i + 1], 1, TR[i], TR[i] * .86, 1, TR[i + 1] / TR[i], 8, k=8 if i == 0 else 2, ext=(miter(TAIL, i, TR[i]), miter(TAIL, i + 1, TR[i + 1])))
slab("neck_02", (11, -142, 280), (27, -84, 148), .62, 14, 10, .45, .4, k=3)                   # あごの奥から肩へ走る筋
slab("spine_03", (15, -132, 178), (22, -72, 102), .5, 20, 13, .3, .3, k=3)                    # 胸の横
slab("spine_03", (13, -86, 162), (16, -2, 168), .42, 17, 13, .4, .25, k=4)                    # 翼の付け根
# 前足: 肩甲、上腕、とがった肘、上だけ太い前腕、細い手首
slab("clavicle_l", (17, -46, 178), (28, -66, 92), .5, 25, 14.5, .22, .5, k=3)
slab("upperarm_l", (24, -98, 146), (28, -62, 84), .42, 16, 13, .3, .55, k=2)
slab("lowerarm_l", (28, -54, 98), WRI, .28, 16, 12.5, .7, .55, k=2)
slab("hand_l", (25, -81, 43), (25, -90, 20), .5, 10.5, 9.5, .75, .85, k=2)
slab("hand_l", WRI, (25, -98, 9), 1, 9, 9, 1, 1.35, k=2)
# 後ろ足: 大きなもも、とがった膝、ふくらはぎ、とがったかかと、細い足首
slab("thigh_l", (12, 66, 158), (27, 38, 70), .38, 35, 18.5, .42, .36, k=3)
slab("thigh_l", (18, 92, 132), (27, 48, 74), .4, 17, 13, .35, .5, k=3)
slab("calf_l", (27, 38, 88), (27, 33, 61), .5, 12, 11, .7, .7, k=2)
slab("calf_l", (27, 38, 75), HOC, .30, 15, 11.5, .8, .5, k=2)
slab("foot_l", (25, 86, 55), (25, 89, 29), .4, 10.5, 8.5, .5, .8, k=2)
slab("foot_l", HOC, (25, 76, 9), 1, 8, 8, 1, 1.4, k=2)


# ひびの通る所。このまわりの面を細かくする
CRACK_AREA = [
    ([(-142, 266), (-134, 222), (-130, 196), (-118, 181), (-99, 158), (-90, 138), (-80, 122), (-72, 109), (-66, 92), (-68, 74), (-76, 54), (-86, 32)],),
    ([(-98, 158), (-93, 171), (-95, 192)],),
    ([(-93, 172), (-83, 183), (-72, 190)],),
    ([(-94, 182), (-104, 193), (-110, 203)],),
    ([(-90, 138), (-97, 122), (-97, 106)],),
    ([(-72, 109), (-57, 136), (-42, 148), (-16, 164)],),
    ([(-54, 140), (-58, 158), (-50, 170)],),
    ([(-68, 80), (-58, 70), (-60, 58)],),
    ([(-36, 116), (-12, 130), (22, 144), (50, 132), (60, 108), (58, 86), (68, 62), (86, 44), (83, 20)],),
    ([(50, 132), (76, 138)],),
    ([(84, 106), (116, 84), (145, 68), (174, 58), (206, 50), (238, 55)],),
    ([(-134, 152), (-139, 138), (-142, 122)],),
]
# ひびの線。[(前後, 高さ)] をなめらかにつなぐ。幅（始め, 終わり）, 明るさ（始め, 終わり）, 枝の割合, 幹から出る枝か
CRACKS = [
    ([(-143, 268), (-136, 240), (-134, 212), (-120, 182), (-99, 158), (-84, 128), (-70, 104), (-67, 80), (-76, 54), (-87, 28)], 1.45, .42, 1, .9, .30, False),
    ([(-99, 158), (-95, 172), (-92, 186), (-97, 200)], .75, .14, 1, .6, 0, True),
    ([(-94, 176), (-84, 186), (-70, 191)], .5, .12, .95, .5, 0, True),
    ([(-91, 142), (-96, 126), (-94, 106)], .6, .12, .95, .5, 0, True),
    ([(-70, 104), (-62, 126), (-46, 144), (-22, 160), (2, 166)], 1.1, .16, 1, .6, .35, True),
    ([(-52, 138), (-52, 154), (-44, 170)], .5, .12, .95, .5, 0, True),
    ([(-68, 84), (-58, 72), (-57, 54)], .5, .12, .95, .5, 0, True),
    ([(-32, 122), (-6, 134), (22, 146), (48, 138), (62, 112), (61, 80)], .7, .42, .9, .85, .30, False),
    ([(68, 66), (80, 52), (88, 38), (84, 16)], .42, .14, .85, .5, 0, False),
    ([(46, 138), (62, 144), (78, 140)], .5, .12, .95, .5, 0, True),
    ([(84, 108), (114, 86), (145, 68), (176, 57), (208, 51), (240, 56)], .8, .2, 1, .7, .45, False),
    ([(-135, 156), (-141, 140), (-140, 120)], .34, .12, .8, .5, 0, False),
]
# 面の流れ。面はこの線に沿って長くなる
FLOW = [
    [(13, -146, 290), (18, -128, 250), (23, -120, 215), (27, -106, 178), (30, -92, 145), (31, -76, 116), ELB, WRI, BAL],
    [(0, -150, 272), (0, -154, 240), (0, -158, 205), (0, -152, 160), (0, -136, 112), (0, -96, 90), (0, -40, 108), (0, 10, 124), (0, 60, 110)],
    [(0, -106, 262), (0, -96, 220), (0, -72, 190), (0, -30, 178), (0, 10, 170), (0, 60, 168), (0, 90, 145)],
    [(24, -50, 168), (27, -70, 145), (31, -76, 116)],
    [(28, -56, 132), (22, -10, 146), (24, 40, 146), (30, 52, 116), KNE, HOC, BAH],
    [(22, 70, 140), (18, 90, 118)] + TAIL[2:],
]


def sd(kind, a, P, grow=0.0):
    N, D = a                                     # 平面で囲んだ角ばった形
    out = np.full(P.shape[:-1], -1e9)
    for n, d in zip(N, D):
        out = np.maximum(out, P @ n - d)
    return out - grow


def union(prims, P, grow=0.0):
    P = np.abs(P * V(1, 0, 0)) + P * V(0, 1, 1)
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


def f_body(P):
    return np.maximum(union(BODY_PRIMS, P), 1.0 - P[..., 2])          # 足の裏は平ら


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
def seg_dist(P, a, b):
    d = b - a
    t = np.clip((P - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * d, axis=1)


def facet_size(C):
    """場所ごとの面の大きさ（cm）。胸、肩、もも、首の横は大きく、関節、足先、尾の先、ひびの近くだけ細かい。"""
    s = np.full(len(C), 18.5)

    def spot(c, r, v):
        w = np.exp(-(((C - V(*c)) / r) ** 2).sum(1))
        s[:] = s * (1 - w) + v * w
    spot((30, -80, 120), (20, 26, 30), 21)       # 肩
    spot((30, 52, 112), (20, 30, 30), 23)        # もも
    spot((20, -115, 200), (16, 26, 40), 19)      # 首の横
    spot((0, -135, 135), (30, 30, 40), 17)       # 胸
    spot(ELB, 17, 11)
    spot(WRI, 14, 8.5)
    spot(BAL, 16, 8.5)
    spot(KNE, 17, 12)
    spot(HOC, 14, 8.5)
    spot(BAH, 16, 8.5)
    spot((0, 270, 80), (40, 60, 40), 10.0)       # 尾の先
    spot((0, 170, 62), (40, 50, 40), 15.0)
    spot((0, -145, 290), (30, 26, 18), 11.0)     # あごの奥
    d = np.full(len(C), 1e9)
    Q = C * V(0, 1, 1)
    for (pts,) in CRACK_AREA:
        for a, b in zip(pts, pts[1:]):
            d = np.minimum(d, seg_dist(Q, V(0, *a), V(0, *b)))
    d = np.where(C[:, 0] > 6, d, 1e9)
    return np.minimum(s, 9.5 + 1.0 * np.maximum(0, d - 4))


AXIS = None                                            # 三角形ごとの、体の流れの向き。面はこの向きに長くなる
LONG = .15


def flow_field(C, N):
    """FLOW の線の向きを、近いものほど強く混ぜる。前後の区別のない向きとして平均する"""
    M = np.zeros((len(C), 3, 3))
    for l in FLOW:
        l = [V(*p) for p in l]
        for a, b in zip(l, l[1:]):
            t = norm(b - a)
            w = np.linalg.norm(b - a) / (seg_dist(C, a, b) + 5) ** 4
            M += w[:, None, None] * np.outer(t, t)
    P = np.eye(3) - N[:, :, None] * N[:, None, :]
    return np.linalg.eigh(P @ M @ P)[1][:, :, 2]


def cluster(X, T, scale=1.0, iters=12):
    A, B, Cc = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    N = np.cross(B - A, Cc - A)
    area = np.linalg.norm(N, axis=1) / 2
    N /= 2 * area[:, None] + 1e-12
    C = (A + B + Cc) / 3
    S = facet_size(C) * scale
    Al = AXIS.tolist()
    nb = neighbors(T)
    seeds, sc = [], np.zeros((0, 3))
    for t in rng.permutation(len(T)):
        q = sc - C[t]
        if not len(sc) or ((q ** 2).sum(1) - (1 - LONG) * (q @ AXIS[t]) ** 2).min() > (S[t] * .66) ** 2:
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
            d, e, f = d - u, e - v, f - w
            i, j, k = Al[t]
            return (a - x) ** 2 + (b - y) ** 2 + (c - z) ** 2 + .16 * (d * d + e * e + f * f - (1 - LONG) * (d * i + e * j + f * k) ** 2) / (ps_[r] * Sl[t])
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
    bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], dist=.2, plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
    bmesh.ops.triangulate(b, faces=b.faces[:])
    b.verts.index_update()
    P = np.array([v.co for v in b.verts])
    P[P[:, 0] < .21, 0] = 0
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


def split_facets(X, polys, sizes):
    """反りの大きい面と、辺の多すぎる面だけを対角線で割る。残る反りがいちばん小さい対角線を選ぶ"""
    def bend(P):
        n = newell(P)
        return np.abs((P - P.mean(0)) @ n).max()
    out = []
    for l in polys:
        todo = [l]
        while todo:
            q = todo.pop()
            k = len(q)
            P = X[q]
            sz = sizes[q].mean()
            b0 = bend(P)
            if k < 4 or (k < 8 and b0 < .085 * sz):
                out.append(q)
                continue
            n = newell(P)
            best = None
            for i in range(k):
                for j in range(i + 2, k):
                    if i == 0 and j == k - 1:
                        continue
                    d = P[j] - P[i]
                    L = np.linalg.norm(d) + 1e-9
                    ok, mn = True, 9
                    for a, b, sgn in ((i, j, 1), (j, i, -1)):   # 両側に面が残る対角線だけ
                        ids = [(a + x) % k for x in range(1, (b - a) % k)]
                        h = [np.cross(d, P[x] - P[i]) @ n / L * -sgn for x in ids]
                        mn = min(mn, max(h) / L)
                        ok &= min(h) > .03 * L
                    if ok and mn > .08:
                        sc = max(bend(P[i:j + 1]), bend(np.vstack([P[j:], P[:i + 1]]))) - .25 * sz * min(mn, .3)
                        if best is None or sc < best[0]:
                            best = (sc, i, j)
            if best is None:
                out.append(q)
                continue
            _, i, j = best
            todo += [q[i:j + 1], q[j:] + q[:i + 1]]
    return out


def chamfer(X, polys, W, width, mats=None, glow=None, irid=.30, shade=1.0, look=None):
    """面を少し縮め、間を細い面取りで埋める。
    glow: {(a,b) a<b: (a での半分の幅, b での半分の幅, a の明るさ, b の明るさ)}。その辺は V 字の溝に彫り、底が光る"""
    glow = glow or {}
    K = lambda a, b: (min(a, b), max(a, b))

    def ew(a, b):                                           # a の側の幅
        g = glow.get(K(a, b))
        return width if g is None else (g[0] if a < b else g[1])
    vb, vw = {}, {}
    for (a, b), g in glow.items():
        for v, w_, b_ in ((a, g[0], g[2]), (b, g[1], g[3])):
            vb[v], vw[v] = max(vb.get(v, 0), b_), max(vw.get(v, 0), w_)
    vn = {}
    for l in polys:
        if any(v in vb for v in l):
            n = newell(X[l])
            for v in l:
                vn[v] = vn.get(v, 0) + n
    deep = {v: OUT.vert(X[v] - norm(vn[v]) * (vw[v] * 1.5 + .25), W[v]) for v in vb}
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
            if l[i] in vb and s > -.2:                      # ひびの縁は、短い辺の所でも幅を細らせない
                if s >= .2:
                    o = e2 * min(w1 / s, .42 * l2) + e1 * min(w2 / s, .42 * l1)
                L, m = np.linalg.norm(o), 2.6 * max(w1, w2)
            ids.append(OUT.vert(v + o * min(1, m / (L + 1e-9)), W[l[i]]))
        if look:                                            # 面ごとの (R, G) が決まっているとき
            r, g = look[fi]
        else:
            r = rng.random()
            g = (.35 + .65 * rng.random() if rng.random() < irid else rng.random() * .05) * shade
        mat = mats[fi] if mats else BODY
        OUT.face(ids, mat, n, [(r, g, vb.get(v, 0) * .07, 1) for v in l])
        for i in range(k):
            a, b = l[i], l[(i + 1) % k]
            edge[(a, b)] = (ids[i], ids[(i + 1) % k], n, mat)
            vmat[ids[i]] = mat
            start[(a, b)] = (ids[i], l[i - 1])     # a の角: 次の頂点 b, 前の頂点
    pt = lambda ids: newell(np.array([OUT.v[i] for i in ids]))
    for (a, b), (i, j, n, mat) in edge.items():
        if a < b and (b, a) in edge:
            i2, j2, n2, m2 = edge[(b, a)]
            g = glow.get((a, b))
            if g is None:
                OUT.face([j, i, j2, i2], min(mat, m2), norm(n + n2), [(.95, .12, 0, 1)] * 4)
            else:
                fa, fb = deep[a], deep[b]
                ca, cb = g[2], g[3]
                for f, c in (([j, i, fa, fb], (cb * .5, ca * .5, ca, cb)), ([fb, fa, j2, i2], (cb, ca, ca * .5, cb * .5))):
                    OUT.face(f, EMBER, pt(f), [(1, .12, x, 1) for x in c])
    # 角の小さな面
    done = set()
    for (a, b) in start:
        if (a, b) in done:
            continue
        ring, nxt, cur = [], [], b
        while (a, cur) in start and (a, cur) not in done:
            done.add((a, cur))
            i, prev = start[(a, cur)]
            ring.append(i)
            nxt.append(prev)
            cur = prev
        if len(ring) >= 2 and cur == b:
            if a in deep:
                g = vb[a]
                for k in range(len(ring)):
                    if K(a, nxt[k]) not in glow:
                        f = [ring[k], ring[(k + 1) % len(ring)], deep[a]]
                        OUT.face(f, EMBER, pt(f), [(1, .12, g * x, 1) for x in (.25, .25, 1)])
            elif len(ring) >= 3:
                OUT.face(ring, min(vmat[i] for i in ring), pt(ring), [(.95, .12, 0, 1)] * len(ring))


def spline(A, t):
    A = np.array(A, float)
    i = min(int(t), len(A) - 2)
    f = t - i
    a, b, c, d = A[max(i - 1, 0)], A[i], A[i + 1], A[min(i + 2, len(A) - 1)]
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)


def frame_sweep(path, rings, sides, tip=None, up=(0, 0, 1), jit=.07, jag=0.0, smooth=0, phase=.5, cap=None, split=.8, lean=(0, 0, 0)):
    """道に沿って断面を並べた閉じた形。rings: [(ru, rv)]（u は up と道に直交する向き、v は up の側）。
    tip があれば先をとがらせる。cap は折れた断面のぎざぎざの高さ。"""
    if smooth:
        q = list(path) + ([tip] if tip is not None else [])
        rr = list(rings) + ([(0, 0)] if tip is not None else [])
        ts = np.linspace(0, len(q) - 1, smooth + (1 if tip is not None else 0))
        if tip is not None:
            ts = ts[:-1]
        path = [spline(q, t) for t in ts]
        rings = [np.maximum(spline(rr, t), .4) for t in ts]
    path = [V(*p) for p in path]
    X, polys = [], []
    n = len(path)
    for i, p in enumerate(path):
        t = norm(path[min(i + 1, n - 1)] - path[max(i - 1, 0)])
        u = norm(np.cross(np.array(up, float), t))
        w = np.cross(t, u)
        ru, rv = rings[i]
        for s in range(sides):
            a = 2 * math.pi * (s + phase) / sides
            j = 1 + rng.uniform(-jit, jit)
            q = p + u * math.cos(a) * ru * j + w * math.sin(a) * rv * j
            if cap and i == n - 1:                  # ふちが細かく欠けた断面
                q = q + t * cap * ((.55 if s % 3 == 0 else -.25) + rng.uniform(-.3, .3)) + t * ((q - p) @ V(*lean))
            elif 0 < i:
                q = q + t * rng.uniform(-jag, jag)
            X.append(q)
    for i in range(n - 1):
        for s in range(sides):
            a, b = i * sides + s, i * sides + (s + 1) % sides
            q = [a, b, b + sides, a + sides]
            if rng.random() < split:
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
        c0 = np.mean(X[top:top + sides], 0)
        inner = len(X)
        for s in range(sides):                       # 断面の内側の、くぼんだ輪
            X.append(c0 + (X[top + s] - c0) * rng.uniform(.62, .78) - t * rng.uniform(.8, 1.6) * (cap or 1))
        for s in range(sides):
            a, b = top + s, top + (s + 1) % sides
            c, d = inner + (s + 1) % sides, inner + s
            polys += [[a, b, c], [a, c, d]]
            mats += [FRACTURE] * 2
        X.append(c0 - t * 1.2 * (cap or 1))
        for s in range(sides):
            polys.append([inner + s, inner + (s + 1) % sides, len(X) - 1])
            mats.append(FRACTURE)
    return closed(np.array(X), polys) + (mats,)


def closed(X, polys):
    """向きが裏返っていたら直す"""
    vol = sum(X[l[0]] @ np.cross(X[l[i]], X[l[i + 1]]) for l in polys for i in range(1, len(l) - 1))
    return X, ([l[::-1] for l in polys] if vol < 0 else polys)


def piece(res, w, width=.35, irid=.35, shade=1.0, mat=None, m=1):
    """w は骨の重み（dict）か、左側の点から重みを返す関数。m=-1 で右へ写す"""
    X, polys, mats = res
    W = [w(p) for p in X] if callable(w) else [w] * len(X)
    if m < 0:
        X, polys = X * V(-1, 1, 1), [l[::-1] for l in polys]
        W = [{(k[:-2] + "_r" if k.endswith("_l") else k): v for k, v in x.items()} for x in W]
    chamfer(X, polys, W, width, [mat] * len(polys) if mat is not None else mats, irid=irid, shade=shade)


# ---------------------------------------------------------------- 体
def weights_at(P):
    P = np.abs(P * V(1, 0, 0)) + P * V(0, 1, 1)
    names = sorted({p[0] for p in BODY_PRIMS})
    D = np.full((len(P), len(names)), 1e9)
    for b, kind, a, k in BODY_PRIMS:
        i = names.index(b)
        D[:, i] = np.minimum(D[:, i], sd(kind, a, P))
    D -= D.min(1)[:, None]
    W = np.exp(-(D / 5) ** 1.5)
    return names, W / W.sum(1)[:, None]


def to_dicts(names, W):
    out = []
    for row in W:
        o = np.argsort(-row)[:4]
        o = [i for i in o if row[i] > .02]
        s = sum(row[i] for i in o)
        out.append({names[i]: float(row[i] / s) for i in o})
    return out


X, T = surface(f_body, (-5, -200, -3.0), (52, 300, 320), 2.0)
X, T = cut_half(smooth_values(X, T, 2, .5), T)
clock(f"dense tris {len(T)}")
names, W = weights_at(X)
W = smooth_values(W, T, 8, .6)
TC, TN = X[T].mean(1), np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
AXIS = flow_field(TC, TN / (np.linalg.norm(TN, axis=1)[:, None] + 1e-12))
PX, polys, src, SZ = polygonize(X, T)
PW = to_dicts(names, W[src])
polys = split_facets(PX, polys, SZ)
# 大きな面は、中に一点を軽く盛り上げて、細長い三角の扇に割る。割れたガラスの大きな面に見える
def fans(X, polys, W, amin=150, p=.7, lift=.055):
    out = []
    for l in polys:
        P = X[l]
        n = newell(P)
        c = P.mean(0)
        ar = sum(np.linalg.norm(np.cross(P[i] - c, P[i - 1] - c)) for i in range(len(l))) / 2
        q = P - c
        d = np.linalg.svd(q, full_matrices=False)[2][0]
        L = (q @ d).max() - (q @ d).min()
        o = c + d * L * rng.uniform(.05, .16) * rng.choice([-1, 1])
        inside = min(np.cross(P[(i + 1) % len(l)] - P[i], o - P[i]) @ n / (np.linalg.norm(P[(i + 1) % len(l)] - P[i]) + 1e-9) for i in range(len(l)))
        if ar < amin or len(l) < 4 or inside < 2.5 or rng.random() > p:
            out.append(l)
            continue
        v = len(X)
        X = np.vstack([X, o + n * lift * math.sqrt(ar)])
        W.append(dict(W[l[int(np.argmin(np.linalg.norm(P - o, axis=1)))]]))
        ks = list(range(len(l)))
        for i in ks:
            out.append([l[i], l[(i + 1) % len(l)], v])
    return X, out, W


PX, polys, PW = fans(PX, polys, PW)
PX, polys, PW = mirror(PX, polys, PW)
clock(f"body facets {len(polys)}")

# 決まった形と色を保つため、ここから先の乱数はひびの作り方に左右されない所から始める
def keep_look(state):
    g = np.random.default_rng(SEED)
    q = g.bit_generator.state
    q["state"]["state"] = state
    g.bit_generator.state = q
    return g


rng = keep_look(336840214532713515754641629458420727286)
LOOK = []
for _ in polys:
    r = rng.random()
    LOOK.append((r, .35 + .65 * rng.random() if rng.random() < .13 else rng.random() * .05))

# ひび: 体を横から見た線で面を切り分け、切り口を光る溝にする
crng = np.random.default_rng(5)
FN = [newell(PX[l]) for l in polys]
v2f = {}
for f, l in enumerate(polys):
    for v in l:
        v2f.setdefault(v, set()).add(f)
glow = {}
KEY = lambda a, b: (min(a, b), max(a, b))
SNAP = 2.2
cross2 = lambda a, b: a[0] * b[1] - a[1] * b[0]


def put(a, b, wa, wb, ba, bb):
    if a > b:
        a, b, wa, wb, ba, bb = b, a, wb, wa, bb, ba
    o = glow.get((a, b), (0, 0, 0, 0))
    glow[(a, b)] = tuple(max(x, y) for x, y in zip(o, (wa, wb, ba, bb)))


def mix_w(vs, ks):
    w = {}
    for v, k in zip(vs, ks):
        for x, y in PW[v].items():
            w[x] = w.get(x, 0) + y * k
    top = sorted(w.items(), key=lambda x: -x[1])[:4]
    return {x: y / sum(t[1] for t in top) for x, y in top}


def new_vert(p, w):
    global PX
    PX = np.vstack([PX, p])
    PW.append(w)
    v2f[len(PX) - 1] = set()
    return len(PX) - 1


def on_edge(a, b, t):
    """辺 a-b の途中に点を足す。端に近ければ端を使う"""
    L = np.linalg.norm(PX[b] - PX[a])
    if t * L < SNAP or (1 - t) * L < SNAP:
        return a if t < .5 else b
    v = new_vert(PX[a] + (PX[b] - PX[a]) * t, mix_w((a, b), (1 - t, t)))
    for f in v2f[a] & v2f[b]:
        l = polys[f]
        for i in range(len(l)):
            if KEY(l[i], l[(i + 1) % len(l)]) == KEY(a, b):
                l.insert(i + 1, v)
                v2f[v].add(f)
                break
    g = glow.pop(KEY(a, b), None)
    if g:
        ga, gb = ((g[0], g[2]), (g[1], g[3])) if a < b else ((g[1], g[3]), (g[0], g[2]))
        m_ = [x + (y - x) * t for x, y in zip(ga, gb)]
        put(a, v, ga[0], m_[0], ga[1], m_[1])
        put(v, b, m_[0], gb[0], m_[1], gb[1])
    return v


def in_face(f, p):
    """横から見て、面 f の中に p があるか"""
    P = PX[polys[f]][:, 1:]
    c = False
    for a, b in zip(P, np.roll(P, -1, 0)):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            c = not c
    return c


def cut(f, a, b, kinks):
    """面 f を、頂点 a から kinks を通り b へ抜ける線で二つに分ける。線の頂点の列を返す"""
    l = polys[f]
    i, j = l.index(a), l.index(b)
    if not kinks and (abs(i - j) in (1, len(l) - 1)):
        return [a, b]
    ks = []
    for p in kinks:
        c, n = PX[l].mean(0), FN[f]
        x = c[0] - ((p[0] - c[1]) * n[1] + (p[1] - c[2]) * n[2]) / n[0]
        q = V(x, *p)
        d = 1 / (np.linalg.norm(PX[l] - q, axis=1) + .5) ** 2
        ks.append(new_vert(q, mix_w(l, d / d.sum())))
    r = l[i:] + l[:i]
    j = r.index(b)
    one, two = r[:j + 1] + ks[::-1], r[j:] + [a] + ks
    polys[f] = one
    g = len(polys)
    polys.append(two)
    FN.append(FN[f])
    LOOK.append(LOOK[f])
    for v in set(l):
        v2f[v].discard(f)
    for v in one:
        v2f[v].add(f)
    for v in two:
        v2f[v].add(g)
    return [a] + ks + [b]


def walk(m, line, start=None, steep=.10):
    """横から見た折れ線 line を、外から見える面の上でたどって切る"""
    face_ok = lambda f: FN[f][0] * m > steep
    out, v, k = [], start, 1 if start is None else 0
    p = np.array(line[0], float)
    f, kinks = None, []
    if start is None:
        c = [g for g in range(len(polys)) if face_ok(g) and in_face(g, p)]
        if not c:
            return []
        f = max(c, key=lambda g: PX[polys[g]][:, 0].mean() * m)
    for _ in range(400):
        if k >= len(line):
            break
        q = np.array(line[k], float)
        D = q - p
        L = np.linalg.norm(D)
        if L < 1.0:
            k += 1
            continue
        if f is None:                                     # 頂点 v から、q のある側の面へ入る
            u = D / L
            along = [(o, (PX[o][1:] - p)) for g in v2f[v] for l in [polys[g]] for i in [l.index(v)] for o in (l[i - 1], l[(i + 1) % len(l)])]
            hit = [o for o, d in along if np.linalg.norm(d) > .5 and d @ u / np.linalg.norm(d) > .990 and np.linalg.norm(d) < L + 3 and abs(PX[o][0]) > 1]
            if hit:                                       # ほぼ同じ向きの辺があれば、それを使う
                o = hit[0]
                out += [o] if out else [v, o]
                v, p = o, PX[o][1:].copy()
                continue
            for a in (0, 12, -12, 25, -25):
                c_, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
                w = np.array((u[0] * c_ - u[1] * s_, u[0] * s_ + u[1] * c_))
                c = [g for g in v2f[v] if face_ok(g) and in_face(g, p + w * .25)]
                if c:
                    f, D = max(c, key=lambda g: abs(FN[g][0])), w * L
                    break
            else:
                break
            q = p + D
        l = polys[f]
        best = None
        for i in range(len(l)):
            a, b = l[i], l[(i + 1) % len(l)]
            if not kinks and v in (a, b):
                continue
            A, E = PX[a][1:], PX[b][1:] - PX[a][1:]
            den = cross2(D, E)
            if abs(den) < 1e-9:
                continue
            t, h = cross2(A - p, E) / den, cross2(A - p, D) / den
            if 1e-4 < t <= 1 and -1e-6 <= h <= 1 + 1e-6 and (best is None or t < best[0]):
                best = (t, a, b, min(1, max(0, h)))
        if best is None:                                  # 曲がり角は面の中にある
            kinks.append(q)
            p = q
            k += 1
            continue
        o = on_edge(*best[1:])
        if v is not None and o != v:
            seg = cut(f, v, o, [x for x in kinks if np.linalg.norm(x - PX[v][1:]) > SNAP and np.linalg.norm(x - PX[o][1:]) > SNAP])
            out += seg[1:] if out else seg
        v, p, f, kinks = o, PX[o][1:].copy(), None, []
    return out


def paint(path, w0, w1, b0, b1):
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(PX[path], axis=0), axis=1))])
    t = d / max(d[-1], 1e-6)
    W_, B_ = w1 + (w0 - w1) * (1 - t) ** 1.15, b0 + (b1 - b0) * t
    for i in range(len(path) - 1):
        put(path[i], path[i + 1], W_[i], W_[i + 1], B_[i], B_[i + 1])
    return W_, B_


def bolt(pts, step, amp):
    """点をなめらかにつなぎ、間を空けて少しだけ左右に振る"""
    C = np.array([spline(pts, t) for t in np.linspace(0, len(pts) - 1, 40 * len(pts))])
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    n = max(2, round(d[-1] / step))
    at = np.linspace(0, d[-1], n + 1)
    at[1:-1] += crng.uniform(-.22, .22, n - 1) * step
    P = np.stack([np.interp(at, d, C[:, i]) for i in (0, 1)], 1)
    T_ = np.gradient(P, axis=0)
    T_ /= np.linalg.norm(T_, axis=1)[:, None]
    sg = crng.choice([-1, 1])
    for i in range(1, n):
        P[i] += np.array((-T_[i][1], T_[i][0])) * sg * amp * crng.uniform(.5, 1)
        sg = -sg if crng.random() < .75 else sg
    return P


for m in (1, -1):
    for pts, w0, w1, b0, b1, twig, join in CRACKS:
        line, start = bolt(pts, 17 if w0 > .7 else 13, 2.0), None
        if join:
            on = {v for g_ in glow for v in g_ if PX[v][0] * m > 0}
            start = min(on, key=lambda v: np.linalg.norm(PX[v][1:] - line[0]))
            line[0] = PX[start][1:]
        path = walk(m, line[1:] if join else line, start) if not join else walk(m, line, start)
        print("crack", m, pts[0], "vertices", len(path), "reach", np.round(PX[path[-1]][1:]) if path else None, "goal", pts[-1])
        if len(path) < 2:
            continue
        W_, B_ = paint(path, w0, w1, b0, b1)
        # 細い枝。幹の流れに沿って斜めに出る
        gap = 0
        for i in range(2, len(path) - 2):
            gap += np.linalg.norm(PX[path[i]] - PX[path[i - 1]])
            if gap > 16 and crng.random() < twig:
                gap = 0
                t = PX[path[i + 1]][1:] - PX[path[i - 1]][1:]
                a = math.atan2(t[1], t[0]) + crng.choice([-1, 1]) * crng.uniform(.6, .95)
                L = crng.uniform(15, 26)
                c = PX[path[i]][1:]
                e = c + L * .5 * np.array((math.cos(a), math.sin(a)))
                a -= crng.uniform(-.1, .45) * np.sign(a - math.atan2(t[1], t[0]))
                far = [PX[v][1:] for g_ in glow for v in g_ if PX[v][0] * m > 0 and np.linalg.norm(PX[v][1:] - c) > 9]
                if min((np.linalg.norm(x - c - (e - c) * k_) for x in far for k_ in (.7, 1.2, 2)), default=99) < 9:
                    continue                                # ほかのひびに近すぎる枝は出さない
                tw = walk(m, [c, e, e + L * .5 * np.array((math.cos(a), math.sin(a)))], path[i], .35)
                if len(tw) > 1:
                    paint(tw, W_[i] * .55, .10, B_[i] * .95, .5)
chamfer(PX, polys, PW, .33, glow=glow, look=LOOK)
clock(f"cracks {len(glow)}")

# ---------------------------------------------------------------- 頭。断面を前後に並べて面を直に置く
H = {"head": 1.0}
SEC = {  # 前後の位置: 正中、額のふち、眉の稜線、目の高さ、頬の稜線、上唇、口の天井
    -8: [(0, 21), (6, 20.5), (11, 15), (13, 8), (13, 0), (9.5, -8), (0, -8)],
    9: [(0, 27.5), (7, 26.5), (13.5, 20.5), (15.8, 12), (17.5, 3), (13.5, -7), (0, -8)],
    22: [(0, 30), (7.5, 28), (15.3, 21.5), (15.6, 13.5), (18, 4.5), (13.6, -7), (0, -8)],
    33: [(0, 29.3), (6.4, 26), (16.0, 18.2), (12.8, 12), (16.0, 4.6), (12.6, -6.5), (0, -7)],
    45: [(0, 25), (4.8, 22.6), (12.4, 14.0), (10.6, 9.2), (12.6, 3.4), (11, -6.3), (0, -7)],
    57: [(0, 18.8), (4.4, 17.0, 2), (8.4, 11.6, -3), (9.2, 7.0, 3), (9.8, 1.6, -3), (9.5, -6.2, 2), (0, -7)],
    68: [(0, 14.2), (4.4, 13.2, -2), (7.7, 10.0, 3), (8.7, 5.4, -4), (8.9, .6, 4), (8.7, -6.8, -3), (0, -7)],
    76: [(0, 12.2), (4.7, 12.3, 1), (7.8, 9.6, -2), (8.4, 4.6, 2), (8.3, -1.0, -2), (7.9, -8.4, 1), (0, -8)],
    82: [(0, 12.0), (4.2, 12.0), (7.0, 8.8), (7.6, 4.0), (7.4, -2), (6.9, -9.2), (0, -9)],
    88: [(0, 5.4), (3.0, 5.2), (5.2, 3.2), (5.7, .2, -.6), (5.5, -3.8, -1.6), (5.0, -9.0, -3.2), (0, -9.4, -2.8)],
}


def loft(sec, skip=(), extra=None, jit=.2):
    """左半分の断面をつなぎ、右へ写す。skip は開けておく四角 (何番目の間, 何番目の列)"""
    ss = sorted(sec)
    n = len(sec[ss[0]])
    X, polys = [], []
    for s in ss:
        for k, (x, t, *ds) in enumerate(sec[s]):
            j = rng.uniform(-jit, jit, 3) if x > 0 else rng.uniform(-jit, jit, 3) * V(0, 1, 1)
            X.append(V(x, s + (ds[0] if ds else 0), t) + j)
    for i in range(len(ss) - 1):
        for k in range(n - 1):
            if (i, k) in skip:
                continue
            q = [i * n + k, (i + 1) * n + k, (i + 1) * n + k + 1, i * n + k + 1]
            P = [X[v] for v in q]
            d = int(np.linalg.norm(P[0] - P[2]) > np.linalg.norm(P[1] - P[3]))
            if abs(newell(np.array(P)) @ (P[2] - P[0])) + abs(np.cross(P[1] - P[0], P[2] - P[0]) @ (P[3] - P[0])) / (np.linalg.norm(np.cross(P[1] - P[0], P[2] - P[0])) + 1e-6) < 1.3:
                polys.append(q)                       # ほぼ平らなら、大きな四角のまま置く
                continue
            polys += [[q[d], q[d + 1], q[d + 2]], [q[d], q[d + 2], q[(d + 3) % 4]]]
    if extra:
        extra(X, polys, lambda i, k: i * n + k)
    X = np.array([H3(*p) for p in X])
    X[np.abs(X[:, 0]) < 1e-6, 0] = 0
    X, polys, _ = mirror(X, polys, [dict(H)] * len(X))
    polys += [[k for k in range(n)][::-1] + [v for v in mirror_ids(X, range(1, n - 1))], ]
    e = (len(ss) - 1) * n
    polys += [[e + k for k in range(n)] + [v for v in mirror_ids(X, range(e + n - 2, e, -1))]]
    return X, polys


def mirror_ids(X, ids):
    return [int(np.argmin(((X - X[i] * V(-1, 1, 1)) ** 2).sum(1))) for i in ids]


EYE_RIM = [(13.2, 25.5, 14.6), (13.4, 31, 15.6), (11.9, 37, 13.6), (10.7, 42.6, 8.6), (12.6, 36.5, 7.7), (13.6, 30, 10.2)]


def eye_hole(X, polys, g):
    r = len(X)
    X.extend(V(*p) for p in EYE_RIM)
    bk, t1, t2, fr, b1, b2 = range(r, r + 6)
    A, B, C = (lambda i: g(i, 2)), (lambda i: g(i, 3)), (lambda i: g(i, 4))
    polys += [[A(2), A(3), t1, bk], [A(3), t2, t1], [A(3), A(4), t2], [A(4), B(4), fr, t2], [B(4), C(4), fr], [C(4), b1, fr],
              [C(4), C(3), b1], [C(3), b2, b1], [C(3), C(2), b2], [C(2), bk, b2], [C(2), B(2), bk], [B(2), A(2), bk]]
    c = np.mean(EYE_RIM, 0) - V(3.2, 0, 0)                 # まぶたの厚み。内側へ落ちる壁
    q = len(X)
    X.extend(c + (V(*p) - V(0, 0, 0) - c) * V(1, .97, .97) - V(2.6, 0, 0) for p in EYE_RIM)
    for i in range(6):
        polys.append([r + (i + 1) % 6, q + (i + 1) % 6, q + i, r + i][::-1])


HX_, HP = loft(SEC, {(2, 2), (2, 3), (3, 2), (3, 3)}, eye_hole)


def outward(X, polys):
    """左右を写した開いた形の向きを、体積の符号でそろえる"""
    c = X.mean(0)
    vol = sum((X[l[0]] - c) @ np.cross(X[l[i]] - c, X[l[i + 1]] - c) for l in polys for i in range(1, len(l) - 1))
    return [l[::-1] for l in polys] if vol < 0 else polys


chamfer(HX_, outward(HX_, HP), [H] * len(HX_), .28, irid=.06)
# 下あご
JAW = {
    2: [(0, -4), (12.0, -6), (11.0, -12.5), (0, -15)],
    20: [(0, -5), (11.8, -8.4), (9.6, -13), (0, -14.6)],
    36: [(0, -5), (10.4, -8.7), (7.6, -12.2), (0, -13)],
    50: [(0, -5), (9.0, -8.2), (6.8, -12.8), (0, -13.8)],
    62: [(0, -5), (8.0, -8.1), (6.2, -14.2), (0, -15.6)],
    74: [(0, -8), (7.0, -9.4), (4.6, -17.6), (0, -20)],
    83: [(0, -9), (5.0, -10), (3.6, -15.6), (0, -17)],
}
JP_X, JP = loft(JAW, jit=.12)
chamfer(JP_X, outward(JP_X, JP), [{"jaw": 1.0}] * len(JP_X), .26, irid=.08)

rng = keep_look(115595687958645943604359311426242022026)

# ---------------------------------------------------------------- 角、破片、爪、刃
HORN = [(10, -170, 300), (13.4, -162, 316), (18, -147, 328), (24, -129, 337), (29.5, -112, 348), (33, -100, 362)]
piece(frame_sweep(HORN, [(12, 13.5), (10, 11), (8, 8.6), (6.2, 6.4), (4.6, 4.8), (2.8, 2.9)], 6, (34.5, -93, 384), up=(1, 0, 0), smooth=8, jag=1.0, jit=.08),
      H, .3, .08, m=-1)
piece(frame_sweep([(10, -170, 299), (12.2, -166, 311), (13.6, -160, 321), (14.6, -154, 329)], [(12.5, 14.5), (11.6, 13), (10.8, 12), (10.4, 11.4)], 7, None, up=(1, 0, 0), jag=.8, jit=.07, cap=4.0, lean=(.55, .25, 0)),
      H, .3, .08)
HTOP, HDIR = V(14.6, -154, 329), norm(V(.10, .10, 1))


def ray(o, d):
    """外から体の表面までの点"""
    o, d = V(*o), norm(V(*d))
    t = 0
    for _ in range(80):
        s = float(union(BODY_PRIMS, (o + d * t)[None])[0])
        t += s * .8
        if s < .05:
            break
    return o + d * t


def body_w(p):
    n, w = weights_at(p[None])
    return to_dicts(n, w)[0]


def shard(base, tip, wide, thick, w=None, up=(1, 0, 0), irid=.45, m=1, sides=6):
    """根元から少し太り、先のとがった結晶。wide は up に直交する幅、thick は up の側の厚み（どちらも半分）"""
    b, t = V(*base), V(*tip)
    d = t - b
    path = [b - d * .22, b + d * .02, b + d * .34, b + d * .62]
    piece(frame_sweep(path, [(wide * .8, thick * .8), (wide * .95, thick * .95), (wide, thick), (wide * .56, thick * .56)], sides, t, up=up, jit=.12, jag=np.linalg.norm(d) * .035, phase=.5, split=.6),
          w or body_w(b), .3, irid, m=m)


PY = lambda x: -(x - 640) * .563                      # 設定画の横の画素から前後の位置へ
PZ = lambda y: (835 - y) * .51
for bx, by, tx, ty, wpx in ((622, 504, 552, 432, 26), (546, 514, 440, 424, 31), (470, 566, 384, 498, 28), (414, 612, 350, 553, 24),
                            (362, 652, 311, 607, 20), (315, 682, 275, 639, 17), (272, 702, 243, 667, 13), (228, 696, 200, 655, 12)):
    o = V(0, PY(bx), PZ(by))                           # 背から尾へ
    t = V(rng.uniform(-1, 1), PY(tx), PZ(ty))
    b = ray(o + (t - o) * 3, o - t)
    shard(b, t + (t - b) * .05, wpx * .5, wpx * .27, irid=.6)
for bx, by, tx, ty, wpx in ((882, 250, 838, 217, 14), (858, 286, 804, 260, 15), (840, 324, 796, 304, 12)):       # 首の後ろ。付け根はユウが座るので空ける
    o, t = V(0, PY(bx), PZ(by)), V(0, PY(tx), PZ(ty))
    b = ray(o + (t - o) * 3, o - t)
    shard(b, b + (t - o) * 1.02, wpx * .5, wpx * .36)
for m in (1, -1):
    # 眉、頬、あごに重なる板。後ろへ流れて、先がとがる
    plate = lambda pts, rs, tip, ir, w=H, mm=m: piece(frame_sweep([H3(*p) for p in pts], rs, 4, H3(*tip), up=(1, 0, 0), jit=.05, jag=.5, phase=0, split=1), w, .22, ir, m=mm)
    plate([(9.6, 53, 14.2), (13.4, 43, 17.0), (15.8, 31, 20.6), (16.2, 18, 23.0)], [(1.2, 1.0), (3.4, 2.4), (4.8, 2.8), (4.4, 2.6)], (18.5, -7, 27.5), .35)   # 眉
    plate([(14.2, 27, 9.0), (16.6, 18, 11.0), (18.0, 8, 13.0)], [(1.6, 1.4), (4.6, 2.6), (4.4, 2.4)], (23.5, -17, 18.5), .55)                               # 目の後ろ
    plate([(11.2, 46, 3.4), (15.0, 35, 3.6), (17.0, 22, 3.6), (18.0, 9, 2.6)], [(1.0, .8), (2.6, 2.0), (4.2, 2.6), (3.8, 2.4)], (22.5, -14, 1.5), .45)      # 頬
    plate([(4.6, 82, 11.4), (5.6, 76, 12.2)], [(1.6, 1.5), (2.9, 2.5)], (5.6, 63, 13.6), .3)                                                                   # 鼻の穴の上
    piece(frame_sweep([H3(6.9, 84.0, 5.2), H3(7.5, 81.2, 6.8)], [(.6, .5), (1.4, .8)], 4, H3(7.8, 76.5, 8.4), up=(1, 0, 0), jit=.03, phase=0), H, .08, mat=PUPIL, m=m)   # 鼻の穴
    shard(H3(10.5, 12, -11), H3(12, -4, -18), 3.6, 2.2, {"jaw": 1.0}, irid=.2, m=m)  # あごの角
    shard((28, -46, 93), (30, -20, 108), 8, 5.5, {"lowerarm_l": .7, "upperarm_l": .3}, irid=.5, m=m)   # 肘
    shard((25, -79, 31), (24, -61, 14), 5, 3.6, {"thumb_l": 1.0}, irid=.2, m=m)      # 手首の後ろの爪
# 尾の刃: 上へ反った平たい刃と、後ろと前のかえし
TW = {"tail_08": 1.0}
piece(frame_sweep([(0, 296, 92), (0, 313, 115), (0, 328, 142), (0, 338, 172)], [(7, 6), (15, 5.5), (18, 5), (11.5, 3.6)], 4, (0, 346, 214), up=(1, 0, 0), jit=.05, jag=2, phase=0, split=1), TW, .3, .55)
shard((0, 311, 105), (0, 359, 127), 8, 4, TW, irid=.5, sides=4)
shard((0, 299, 106), (0, 301, 138), 5, 3, TW, irid=.3, sides=4)


def digit(base, tip, r, w, m):
    """指。角ばった太い石で、先はそのまま爪になる"""
    b, t = V(*base), V(*tip)
    d = t - b
    piece(frame_sweep([b - d * .25 + V(0, 0, 1), b + d * .2 + V(0, 0, 2.2), b + d * .55 + V(0, 0, 1.6)],
                      [(r * .85, r * .9), (r, r * 1.05), (r * .8, r * .85)], 6, t, jit=.06, jag=.4, phase=0), w, .25, .10, m=m)


for m in (1, -1):
    for dx, n in FING:
        k = 1.1 if dx == 0 else 1.0
        digit((25 + dx * .85, BAL[1] - 1, 7.5), (25 + dx * 1.75, BAL[1] - 1 - 37 * k, .8), 6.6, {f"{n}_l": 1.0}, m)
        digit((25 + dx * .85, 74, 7.5), (25 + dx * 1.7, 74 - 34 * k, .8), 6.4, {"toes_l": 1.0}, m)
    q = [(8.5, 64, -5.6), (8.4, 64.2, -7.4)]
    piece(frame_sweep([H3(*q[0]), H3(*q[1])], [(1.2, 1.1), (.9, .8)], 5, H3(8.1, 63.6, -9.8), up=(0, 1, 0), jit=.04), H, .12, mat=FANG, m=m)   # 牙

# ---------------------------------------------------------------- 翼の骨組み
WA, WB, WH = {"wing_upperarm_l": 1.0}, {"wing_lowerarm_l": 1.0}, {"wing_hand_l": 1.0}


def finger_w(i):
    def f(p):
        a, b = WWR, WTIP[i]
        u = float(np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1))
        return along(i, u)
    return f


def along(i, u, s="l"):
    """指 i の u の所の重み。節の境目だけなめらかに混ぜる"""
    n = [f"wing_finger{i+1}_0{k+1}_{s}" for k in range(3)]
    a, b = np.clip((u - .34) / .10 + .5, 0, 1), np.clip((u - .67) / .10 + .5, 0, 1)
    return {k: float(v) for k, v in zip(n, (1 - a, a * (1 - b), a * b)) if v > .001}


for m in (1, -1):
    d = WEL - WSH
    piece(frame_sweep([WSH - d * .22 + V(0, -4, -6), WSH + d * .12, WSH + d * .42, WSH + d * .75, WEL + V(0, 2, 2)], [(13, 25), (12, 21), (9.5, 15.5), (8, 11.5), (7.5, 10)], 6, None, up=(0, 1, .2), jag=5, jit=.10, smooth=7),
          lambda p: (lambda k: {"wing_upperarm_l": k, "spine_03": 1 - k} if k < 1 else dict(WA))(float(np.clip((p - WSH) @ norm(d) / 18 + .5, .15, 1))), .33, .16, mat=BODY, m=m)
    e = WWR - WEL
    piece(frame_sweep([WEL - e * .06 + V(0, 4, 0), WEL + e * .06, WEL + e * .35, WEL + e * .7, WWR], [(6, 7), (8, 11), (6.6, 8.5), (5.6, 6.6), (6.4, 7.4)], 6, None, up=(0, 1, 0), jag=4, jit=.09, smooth=7), WB, .33, .12, mat=BODY, m=m)
    shard(WEL - V(0, 6, 4), WEL + V(3, 13, -2), 8, 6, WB, irid=.2, m=m)                 # 肘の角
    piece(frame_sweep([WWR + V(0, 10, -8), WWR + V(0, 1, 0), WWR + V(1, -9, 9)], [(5, 6), (8, 9.5), (6, 7)], 6, WWR + V(4, -24, 34), up=(1, 0, 0), jag=1, jit=.08), WH, .33, .2, m=m)
    for i in range(4):
        us = [.0, .12, .28, .45, .62, .79, .92]
        r = [5.4, 4.6, 4.0, 3.4, 2.7, 1.9, 1.1] if i else [5.8, 5.2, 4.4, 3.7, 2.9, 2.0, 1.1]
        piece(frame_sweep([finger(i, u) for u in us], [(x * .85, x) for x in r], 5, finger(i, 1.0) + norm(finger(i, 1) - finger(i, .92)) * 6, up=(1, 0, .2), jit=.07, jag=1), finger_w(i), .22, .05, m=m)
clock("bones of wings")

# ---------------------------------------------------------------- 炎の膜
NU, NV = 32, 14
UVS = {}                                               # 頂点 -> (U, V)


def lerp_w(a, b, t):
    w = {k: a.get(k, 0) * (1 - t) + b.get(k, 0) * t for k in {**a, **b}}
    top = sorted(w.items(), key=lambda x: -x[1])[:4]
    s = sum(x[1] for x in top)
    return {k: v / s for k, v in top if v / s > .002}


def arm_line(u):
    """手首から肘、肩、わき腹へ"""
    P = [WWR, WEL, WSH + V(0, 12, -2), WFLANK]
    W = [{"wing_hand_l": .3, "wing_lowerarm_l": .7}, {"wing_lowerarm_l": .5, "wing_upperarm_l": .5}, {"wing_upperarm_l": .5, "spine_03": .5}, {"spine_02": .6, "spine_01": .4}]
    t = [0, .42, .80, 1.0]
    k = next(i for i in range(3) if u <= t[i + 1] + 1e-9)
    f = (u - t[k]) / (t[k + 1] - t[k])
    if k == 0:
        w = {"wing_lowerarm_l": 1.0} if f < .85 else lerp_w({"wing_lowerarm_l": 1.0}, W[1], (f - .85) / .15)
    elif k == 1:
        w = lerp_w(W[1], WA, f / .15) if f < .15 else (dict(WA) if f < .8 else lerp_w(WA, W[2], (f - .8) / .2))
    else:
        w = lerp_w(W[2], W[3], f)
    return P[k] + (P[k + 1] - P[k]) * f, w


def sheet(top, bot, cut, puff, rnd, m, tongue=0.0):
    """二つの線の間に張る膜。cut は外の縁のえぐれの深さ、puff はふくらみ"""
    grid = []
    for i in range(NU + 1):
        row = []
        for j in range(NV + 1):
            v = j / NV
            e = 1 - cut * (4 * v * (1 - v)) ** .8
            u = i / NU
            ue = u * e
            (a, wa), (b, wb) = top(ue), bot(ue)
            p = a + (b - a) * v
            n = norm(np.cross(top(.5)[0] - top(0)[0], bot(.5)[0] - top(.5)[0]))
            p = p + n * puff * math.sin(math.pi * v) * math.sin(math.pi * min(1, u * .9 + .1)) * u
            k = OUT.vert(p * V(m, 1, 1), sw(lerp_w(wa, wb, v), m))
            UVS[k] = (u, v)
            row.append((k, min(1.0, max(0.0, (u - .45) / .55) ** 1.3)))
        grid.append(row)
    for i in range(NU):
        for j in range(NV):
            q = [grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]][::m]
            f = [x[0] for x in q]
            P = np.array([OUT.v[x] for x in f])
            OUT.face(f, FIRE, newell(P), [(rnd, 0, x[1], 1) for x in q])


def sw(w, m):
    return w if m > 0 else {(k[:-2] + "_r" if k.endswith("_l") else k): v for k, v in w.items()}


for m in (1, -1):
    F = [lambda u, i=i: (finger(i, u), along(i, u)) for i in range(4)]
    for i in range(3):
        sheet(F[i], F[i + 1], (.20, .24, .26)[i], -8, float(rng.uniform(.05, .85)), m)
    sheet(F[3], arm_line, .42, -6, float(rng.uniform(.05, .85)), m)


# 折れた角の火。先の細い、うねる帯を三枚重ねる（R = 1）
def horn_fire():
    n, k = 14, 4
    for a in range(3):
        side = V(math.cos(a * math.pi / 3), math.sin(a * math.pi / 3), 0)
        rows = []
        for i in range(n + 1):
            u = i / n
            w = 6.5 * (1 - u) ** .8 * (.75 + .5 * math.sin(u * 2.4)) + .15
            c = HTOP + V(0, 0, -3) + HDIR * 44 * u + V(math.sin(u * 7) * 3.0 * u, math.sin(u * 9 + 1) * 5.5 * u, 0)
            row = []
            for j in range(k + 1):
                v = j / k
                x = OUT.vert(c + side * w * (v * 2 - 1), H)
                UVS[x] = (u, v)
                row.append((x, min(1, max(abs(v * 2 - 1) ** 2 * .7, u ** 1.5))))
            rows.append(row)
        for i in range(n):
            for j in range(k):
                q = [rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]]
                f = [x[0] for x in q]
                OUT.face(f, FIRE, newell(np.array([OUT.v[x] for x in f])), [(1, 0, x[1], 1) for x in q])


horn_fire()


# ---------------------------------------------------------------- 目とまぶた
def eye(m, s):
    """頭の前後の軸のまわりに回る玉。見える所だけ細かく作る。瞳は縦に細い"""
    ax, up0, out0 = H3(0, 1, 0) - H3(0, 0, 0), H3(0, 0, 1) - H3(0, 0, 0), V(1, 0, 0)
    f = norm(out0 * .98 + ax * .10 - up0 * .02)
    side = norm(ax - f * (ax @ f))
    up = np.cross(f, side)
    up = up if up @ up0 > 0 else -up
    n = 28
    LONG = V(1.0, 1.5)[1]                                   # 前後に長い

    def pt(u, v):
        r = math.hypot(u, v)
        a = r * math.radians(80)
        d = f * math.cos(a) + (side * u + up * v) / (r + 1e-9) * math.sin(a)
        d = d + side * (d @ side) * (LONG - 1)
        p = EYE_C + d * EYE_R
        return p * V(m, 1, 1), norm(d) * V(m, 1, 1)
    ang = [2 * math.pi * i / n for i in range(n)]
    slit = lambda a: (.02 + math.copysign((1 - abs(math.sin(a)) ** 1.5) * .070, math.cos(a)), math.sin(a) * .54)
    rings = [[slit(a) for a in ang]]
    for q in (.30, .62, 1.0):
        rings.append([tuple(np.array(slit(a)) * (1 - q) + np.array((math.cos(a), math.sin(a))) * .80 * q) for a in ang])
    rings.append([(math.cos(a), math.sin(a)) for a in ang])
    cols = [(1.0, .50, .05, 1), (1.0, .36, .02, 1), (.85, .17, .008, 1), (.45, .05, .003, 1), (.03, .008, .002, 1)]
    w = {"head": 1.0}
    shared = {}

    def add(mat, pts, cs):
        P = [pt(*q) for q in pts]
        f_ = []
        for q in P:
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
        add(PUPIL, [(.02, rings[0][i][1] * .6), rings[0][i], rings[0][j], (.02, rings[0][j][1] * .6)], [(0, 0, 0, 1)] * 4)
        for k in range(len(rings) - 1):
            t = [[tuple(np.array(cols[q][:3]) * (1 + (.25 * math.sin(x * 2.4) if q in (1, 2) else 0))) + (1,) for x in (i, i + 1)] for q in (k, k + 1)]
            add(IRIS if k < 3 else PUPIL, [rings[k][i], rings[k + 1][i], rings[k + 1][j], rings[k][j]], [t[0][0], t[1][0], t[1][1], t[0][1]])
    # 上まぶた: ふだんは眉の奥にあり、eyelid を頭の前後の軸で回すと下りる
    na, nb_ = 5, 6
    X, polys = [], []
    for sh in (.55, .15):
        for i in range(na):
            for k in range(nb_):
                be = math.radians(-70 + 140 * k / (nb_ - 1))
                al = math.radians(48 + 95 * i / (na - 1))
                d = (out0 * math.cos(al) + up0 * math.sin(al)) * math.cos(be) + ax * math.sin(be) * LONG
                X.append(EYE_C + d * (EYE_R + sh))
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
    piece((X, outward(X, polys), [BODY] * len(polys)), {"eyelid_l": 1.0}, .12, .1, m=m)


eye(1, "l")
eye(-1, "r")
clock("parts")


# ---------------------------------------------------------------- Blender の物にする
def fire_nodes(nt, R, B):
    """見本用の炎。根元から縁へ流れる筋と、縁の千切れ。UE の材質は別に作る"""
    N, L = nt.nodes.new, nt.links.new

    def mth(op, a, c):
        q = N("ShaderNodeMath")
        q.operation = op
        for i, x in enumerate((a, c)):
            if isinstance(x, (int, float)):
                q.inputs[i].default_value = x
            else:
                L(x, q.inputs[i])
        return q.outputs[0]
    uv = N("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    sx = N("ShaderNodeSeparateXYZ")
    L(uv.outputs[0], sx.inputs[0])
    U, V_ = sx.outputs[0], sx.outputs[1]

    def noise(su, sv, detail, dist, off):
        c = N("ShaderNodeCombineXYZ")
        L(mth("MULTIPLY", U, su), c.inputs[0])
        L(mth("MULTIPLY", mth("SUBTRACT", V_, .5), mth("MULTIPLY", mth("ADD", U, .25), sv)), c.inputs[1])
        L(mth("ADD", mth("MULTIPLY", R, 37.0), off), c.inputs[2])
        n = N("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 1
        n.inputs["Detail"].default_value = detail
        n.inputs["Distortion"].default_value = dist
        L(c.outputs[0], n.inputs["Vector"])
        return n.outputs[0]
    a, b_ = noise(3.2, 6.5, 5, 1.6, 0), noise(5.0, 5.0, 6, .8, 9)
    ridge = mth("POWER", mth("MAXIMUM", mth("SUBTRACT", 1.0, mth("MULTIPLY", mth("ABSOLUTE", mth("SUBTRACT", noise(2.4, 5.0, 3, 2.2, 21), .5), 0), 7.0)), 0), 2.0)
    heat = mth("ADD", mth("ADD", mth("MULTIPLY", mth("SUBTRACT", a, .5), 2.2), mth("MULTIPLY", ridge, .42)), .30)
    ramp = N("ShaderNodeValToRGB")
    L(heat, ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0, (.36, .035, .003, 1)
    e[1].position, e[1].color = 1, (1, .62, .13, 1)
    for p, c in ((.38, (.72, .085, .006, 1)), (.62, (1, .20, .012, 1)), (.82, (1, .38, .035, 1))):
        e.new(p).color = c
    em = N("ShaderNodeEmission")
    L(ramp.outputs[0], em.inputs[0])
    L(mth("ADD", mth("MULTIPLY", heat, 1.1), .75), em.inputs[1])
    alpha = N("ShaderNodeMapRange")
    L(mth("SUBTRACT", mth("ADD", b_, .42), mth("MULTIPLY", B, .70)), alpha.inputs[0])
    alpha.inputs[1].default_value, alpha.inputs[2].default_value = .26, .38
    tr, mx = N("ShaderNodeBsdfTransparent"), N("ShaderNodeMixShader")
    L(alpha.outputs[0], mx.inputs[0])
    L(tr.outputs[0], mx.inputs[1])
    L(em.outputs[0], mx.inputs[2])
    L(mx.outputs[0], next(x for x in nt.nodes if x.type == "OUTPUT_MATERIAL").inputs[0])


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
            noi.inputs["Scale"].default_value = .07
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
            patch.inputs["Scale"].default_value = .10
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
            L(math_("MULTIPLY", math_("POWER", B, 1.5), .6), b.inputs["Emission Strength"])
        elif n == "M_Ember":
            b.inputs["Base Color"].default_value = (.02, .008, .004, 1)
            b.inputs["Emission Color"].default_value = (1, .24, .022, 1)
            L(math_("MULTIPLY", math_("POWER", B, 2.6), 6.0), b.inputs["Emission Strength"])
        elif n == "M_EyeIris":
            L(att.outputs[0], b.inputs["Base Color"])
            L(att.outputs[0], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 1.6
            b.inputs["Roughness"].default_value = .06
            b.inputs["Coat Weight"].default_value = 1
        elif n == "M_EyePupil":
            b.inputs["Base Color"].default_value = (.002, .001, .001, 1)
            b.inputs["Roughness"].default_value = .06
        elif n == "M_HornFracture":
            b.inputs["Base Color"].default_value = (.05, .02, .01, 1)
            b.inputs["Emission Color"].default_value = (1, .30, .03, 1)
            b.inputs["Emission Strength"].default_value = 5
        elif n == "M_WingFire":
            fire_nodes(nt, R, B)
        elif n == "M_Fang":
            b.inputs["Base Color"].default_value = (.72, .60, .44, 1)
            b.inputs["Roughness"].default_value = .3
        m.diffuse_color = {"M_Obsidian": (.02, .02, .03, 1), "M_WingFire": (1, .4, .05, 1), "M_EyePupil": (0, 0, 0, 1), "M_Fang": (.8, .7, .5, 1)}.get(n, (1, .5, .1, 1))
        ms.append(m)
    return ms


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"
sc.unit_settings.scale_length = .01     # 1単位 = 1cm
sc.unit_settings.length_unit = "CENTIMETERS"
sc.render.fps = 30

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
bm.verts.index_update()
fn = bm.faces.layers.int.new("src")
for i, (f, mat, c) in enumerate(zip(OUT.f, OUT.m, OUT.c)):
    if len(set(f)) != len(f):
        continue
    try:
        x = bm.faces.new([bv[j] for j in f])
    except ValueError:
        continue
    x.material_index = mat
    x[fn] = i
    for l, cc in zip(x.loops, c):
        l[lc] = cc
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-5], context="FACES_ONLY")
# 面ごとに平らな向きを持たせる。UVは箱投影（20cmで1周）。膜だけは根元から縁への座標
bm.normal_update()
loopn = []
fv = {}                                                # 膜はなめらかにつなぐ
for x in bm.faces:
    if x.material_index == FIRE:
        for v in x.verts:
            fv[v.index] = fv.get(v.index, Vector()) + x.normal * x.calc_area()
for x in bm.faces:
    i = x[fn]
    n, sm, f = OUT.n[i], OUT.sm[i], OUT.f[i]
    a = int(np.argmax(np.abs(np.array(x.normal))))
    for l in x.loops:
        co, k = l.vert.co, l.vert.index
        l[uv].uv = UVS[k] if x.material_index == FIRE else (co[(a + 1) % 3] / 20, co[(a + 2) % 3] / 20)
        if x.material_index == FIRE:
            loopn.append(tuple(fv[k].normalized()))
        elif sm:
            loopn.append(tuple(n[f.index(k)]))
        else:
            nn = Vector(n)
            loopn.append(tuple(nn if nn.dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Horo_Yokuryu")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Horo_Yokuryu", me)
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
    e.head, e.tail = h, t
    if p:
        e.parent = arm.edit_bones[p]
    e.align_roll(Vector((0, 0, 1)) if abs((t - h)[2]) < .9 * np.linalg.norm(t - h) else Vector((0, -1, 0)))
bpy.ops.object.mode_set(mode="OBJECT")
arm.display_type = "STICK"
ob.parent = rig
ob.modifiers.new("Armature", "ARMATURE").object = rig

# ---------------------------------------------------------------- 姿勢（動きではなく、止まった姿だけ）
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"
RX = lambda a: Matrix.Rotation(a, 3, "X")
RD = lambda x=0, y=0, z=0: (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y") @ Matrix.Rotation(math.radians(x), 3, "X"))


def pose(name, world=None, rel=None, off=(0, 0, 0)):
    """world: 骨の全体での回転（基準の姿から）、rel: 親に対する回転。どちらも全体の軸で書く"""
    world, rel = world or {}, rel or {}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    done = {}
    for n, (h, t, p) in BONES.items():
        b, pb = arm.bones[n], rig.pose.bones[n]
        par = done.get(p, Matrix.Identity(3))
        done[n] = world.get(n, par @ rel.get(n, Matrix.Identity(3)))
        r = b.matrix_local.to_3x3()
        pb.rotation_quaternion = (r.inverted() @ par.inverted() @ done[n] @ r).to_quaternion()
        pb.location = r.inverted() @ Vector(off) if n == "pelvis" else (0, 0, 0)
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


def leg(world, up, lo, end, tip, target, ball, bend):
    """横から見た二本の骨で、手首（かかと）を target に置く。bend: 曲がる向き"""
    A, B, C = BONES[up][0][1:], BONES[lo][0][1:], BONES[end][0][1:]
    l1, l2 = np.linalg.norm(B - A), np.linalg.norm(C - B)
    d = np.array(target, float) - A
    D = min(np.linalg.norm(d), (l1 + l2) * .999)
    a = math.acos((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D)) * bend
    th = math.atan2(d[1], d[0]) + a
    K = A + l1 * np.array((math.cos(th), math.sin(th)))
    an = lambda v: math.atan2(v[1], v[0])
    world[up] = RX(th - an(B - A))
    W_ = A + d / np.linalg.norm(d) * D
    world[lo] = RX(an(W_ - K) - an(C - B))
    e = BONES[end][1][1:] - C
    world[end] = RX(an(np.array(ball, float) - W_) - an(e))
    for t in tip:
        world[t] = Matrix.Identity(3)


FR = lambda s: [f"{n}_{s}" for _, n in FING]
stand = {}
leg(stand, "upperarm_r", "lowerarm_r", "hand_r", FR("r"), (-74, 35), (-86, 12.2), 1)
leg(stand, "upperarm_l", "lowerarm_l", "hand_l", FR("l"), (-104, 35), (-117, 12.2), 1)
leg(stand, "thigh_r", "calf_r", "foot_r", ["toes_r"], (105, 42), (97, 12.2), -1)
leg(stand, "thigh_l", "calf_l", "foot_l", ["toes_l"], (66, 44), (54, 12.2), -1)
STAND = pose("Stand", stand)

tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
assert all(0 < len(v.groups) <= 4 for v in me.vertices)
sc.frame_start, sc.frame_end = 0, 1
sc.frame_set(0)
# FBX は、動きを付けてから anim_yokuryu.py が書き出す


# 崩れないかを確かめる姿勢。FBX には入れない
def frame(d, n):
    d = Vector(d).normalized()
    n = Vector(n)
    n = (n - d * n.dot(d)).normalized()
    return Matrix((d, n, d.cross(n))).transposed()


def wings(up, lo, fs, nrm):
    """翼の骨の向きと、膜の面の向きから回転を作る（左を決めて右へ写す）"""
    out = {}
    n0 = Vector(np.cross(WTIP[0] - WWR, WTIP[3] - WWR))
    src = {"wing_upperarm": WEL - WSH, "wing_lowerarm": WWR - WEL, "wing_hand": WTIP[1] - WWR}
    dst = {"wing_upperarm": up, "wing_lowerarm": lo, "wing_hand": fs[1]}
    for i in range(4):
        src[f"wing_finger{i+1}_01"], dst[f"wing_finger{i+1}_01"] = WTIP[i] - WWR, fs[i]
    for k in src:
        r = frame(dst[k], nrm) @ frame(src[k], n0).transposed()
        out[k + "_l"] = r
        M = Matrix.Diagonal((-1, 1, 1))
        out[k + "_r"] = M @ r @ M
    return out


FOLD = wings((.22, .80, .56), (.10, -.93, .36), [(.10, .97, -.20), (.09, .96, -.27), (.08, .94, -.34), (.07, .91, -.41)], (-1, 0, 0))
SPREAD = wings((.80, .30, .52), (.82, -.54, .16), [(.72, .69, .05), (.45, .89, -.02), (.15, .98, -.07), (-.12, .98, -.12)], (0, .1, 1))
pose("TestFold", {**stand, **FOLD})
pose("TestSpread", {**SPREAD}, {"neck_01": RD(14), "neck_02": RD(12), "neck_03": RD(8), "head": RD(-22)})
bent = dict(stand)
leg(bent, "upperarm_r", "lowerarm_r", "hand_r", [], (-120, 78), (-112, 52), 1)
leg(bent, "thigh_r", "calf_r", "foot_r", [], (70, 62), (46, 42), -1)
pose("TestBend", {**bent, **FOLD}, {**{f"neck_0{i}": RD(-4 if i < 3 else 16, 0, 10) for i in range(1, 6)}, "head": RD(8, 0, 10), "jaw": RD(-18),
                                    **{f"tail_0{i}": RD(-4, 0, -11) for i in range(1, 9)}, "eyelid_l": RD(), "spine_02": RD(0, 0, 6)})
rig.animation_data.action = STAND
sc.frame_set(0)
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "yokuryu.blend"))
clock("DONE")
