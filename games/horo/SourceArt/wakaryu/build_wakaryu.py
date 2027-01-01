"""若龍ホロのモデルと骨を最初から作り直す。

  blender --background --factory-startup --python build_wakaryu.py [-- 出力先]

出力: wakaryu.blend, wakaryu.fbx（このファイルと同じフォルダ）
作り方、材質の名前、頂点カラーの約束は翼龍（../yokuryu/build_yokuryu.py）と同じ。翼と炎はなく、欠けた角も光らない。
形は翼龍と同じくらいの大きさの座標で組み、最後に SCALE を掛けて、背の高さを BACK cm にする。
単位は cm、Z-up。Blender では -Y を向く（UE では +Y）。キャラクターの左は +X。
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

MATS = ["M_Obsidian", "M_Ember", "M_EyeIris", "M_EyePupil", "M_Fang"]
BODY, EMBER, IRIS, PUPIL, FANG = range(5)
FRACTURE = BODY                                        # 若龍の欠けた角は光らない
BACK = 120                                             # 背（肩の上、破片は除く）の高さ。ユウの背と同じ
SCALE = BACK / 251.6
# 設定画（1152x864、右前から見た絵）の画素から、正中の前後と高さへ
PY = lambda x: -(x - 600) * .563
PZ = lambda y: (778 - y) * .565

# ---------------------------------------------------------------- 骨
BONES = {}  # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(names, pts, parent):
    for i, n in enumerate(names):
        bone(n, pts[i], pts[i + 1], parent if i == 0 else names[i - 1])


# 頭の座標 (横, 前, 上) から全体の座標へ。若いので、体に比べて頭が大きい
HO, HA = V(0, -148, 282), math.radians(25)
HX, HT = 1.16, 1.16


def H3(x, s, t):
    s = min(s, 34) * 1.08 + max(0, s - 34) * 1.02
    x, t = x * HX, t * HT
    return HO + V(x, -s * math.cos(HA) - t * math.sin(HA), -s * math.sin(HA) + t * math.cos(HA))


bone("root", (0, 0, 0), (0, 40, 0), None)
chain(["pelvis", "spine_01", "spine_02", "spine_03"],
      [(0, 70, 202), (0, 30, 208), (0, -8, 210), (0, -46, 211), (0, -82, 214)], "root")
NECK = [(0, -82, 214), (0, -104, 228), (0, -118, 243), (0, -127, 258), (0, -133, 273), (0, -141, 289)]
chain([f"neck_0{i+1}" for i in range(5)], NECK, "spine_03")
bone("head", NECK[5], H3(0, 70, 6), "neck_05")
bone("jaw", H3(0, 6, -7), H3(0, 70, -12), "head")
TAIL = [(0, 84, 190), (0, 120, 172), (0, 155, 152), (0, 192, 143), (0, 229, 156), (0, 255, 189), (0, 269, 226), (0, 272, 266), (0, 259, 306), (0, 228, 338), (0, 190, 355)]
chain([f"tail_{i+1:02d}" for i in range(10)], TAIL, "pelvis")
SHO, ELB, WRI, BAL = (26, -86, 192), (32, -58, 142), (29, -90, 46), (29, -101, 14)
HIP, KNE, HOC, BAH = (20, 66, 192), (31, 34, 137), (27, 100, 86), (27, 84, 14)
FING = [(-13, "index"), (0.0, "middle"), (13, "pinky")]
SW = lambda p, m: V(p[0] * m, p[1], p[2])
EYE_C, EYE_R = H3(5.2, 34, 11.8), 8.6      # 目の玉。頭の前後の軸のまわりに丸い
for s, m in (("l", 1), ("r", -1)):
    q = lambda p: tuple(SW(p, m))
    bone(f"clavicle_{s}", q((8, -74, 226)), q(SHO), "spine_03")
    bone(f"upperarm_{s}", q(SHO), q(ELB), f"clavicle_{s}")
    bone(f"lowerarm_{s}", q(ELB), q(WRI), f"upperarm_{s}")
    bone(f"hand_{s}", q(WRI), q(BAL), f"lowerarm_{s}")
    for dx, n in FING:
        bone(f"{n}_{s}", q((29 + dx * .8, BAL[1] - 2, 9)), q((29 + dx * 1.4, BAL[1] - 44, 3)), f"hand_{s}")
    bone(f"thumb_{s}", q((26, -84, 24)), q((23, -70, 13)), f"hand_{s}")
    bone(f"thigh_{s}", q(HIP), q(KNE), "pelvis")
    bone(f"calf_{s}", q(KNE), q(HOC), f"thigh_{s}")
    bone(f"foot_{s}", q(HOC), q(BAH), f"calf_{s}")
    bone(f"toes_{s}", q(BAH), q((27, 50, 4)), f"foot_{s}")
    bone(f"eyelid_{s}", q(EYE_C), q(EYE_C + H3(0, 8, 0) - H3(0, 0, 0)), "head")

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


# 胴: 深い胸と、猟犬のように絞った腰
slab("spine_02", (0, -126, 206), (0, 18, 204), .36, 46, 29, .58, .46, 8, k=0)                 # 肋骨
slab("spine_03", (0, -90, 262), (0, -95, 137), .62, 45, 28, .34, .20, 8, k=12)               # 前へ張り出す胸
slab("spine_01", (0, -56, 208), (0, 52, 207), 0, 24, 18, 1, 1, 8, k=8)                         # 絞った腰
slab("pelvis", (0, -6, 211), (0, 112, 178), .52, 29, 22, .52, .60, 8, k=10)


def miter(P, i, r):
    """折れ目の外側に、すき間ができないだけ延ばす長さ"""
    if i <= 0 or i >= len(P) - 1:
        return 0
    a, b = norm(V(*P[i]) - V(*P[i - 1])), norm(V(*P[i + 1]) - V(*P[i]))
    return r * math.tan(math.acos(min(1, a @ b)) / 2) + .5


NR = [41, 34, 27, 21.5, 17, 12]                         # 首は、あごの下で細く、根元へ広がる
for i in range(5):
    slab(f"neck_0{i+1}", NECK[i], NECK[i + 1], 1, NR[i], NR[i] * .66, 1, NR[i + 1] / NR[i], 8, k=8 if i == 0 else 4, ext=(miter(NECK, i, NR[i]), miter(NECK, i + 1, NR[i + 1])))
TR = [27, 22, 18, 15.5, 14, 12.5, 10.5, 8]
for i in range(7):
    slab(f"tail_0{i+1}", TAIL[i], TAIL[i + 1], 1, TR[i], TR[i] * .80, 1, TR[i + 1] / TR[i], 8, k=8 if i == 0 else 2, ext=(miter(TAIL, i, TR[i]), miter(TAIL, i + 1, TR[i + 1])))
slab("neck_02", (9, -139, 276), (26, -88, 212), .62, 14, 10, .45, .4, k=3)                    # あごの奥から肩へ走る筋
slab("spine_03", (13, -124, 224), (22, -84, 152), .5, 20, 14, .3, .3, k=3)                    # 胸の横
slab("spine_03", (10, -92, 236), (14, 2, 224), .40, 13, 10, .4, .25, k=4)                     # 背の筋
# 前足: 肩甲、上腕、後ろへ張る肘、上だけ太い前腕と外と裏の筋、締まった手首、広がる足先
slab("clavicle_l", (14, -56, 240), (28, -86, 160), .5, 25, 14.5, .25, .55, k=3)
slab("upperarm_l", (25, -106, 204), (31, -64, 139), .42, 20, 14, .3, .58, k=2)
slab("lowerarm_l", (31, -46, 152), (31, -66, 126), .5, 10.5, 9, .48, .9, k=3)               # 肘の先
slab("lowerarm_l", (32, -66, 156), WRI, .30, 18.5, 13, .45, .40, k=2)
slab("lowerarm_l", (38, -74, 150), (31, -91, 64), .28, 10, 6.5, .35, .35, k=1.5)               # 外の筋
slab("lowerarm_l", (29, -52, 142), (28, -80, 62), .30, 9, 8, .5, .3, k=1.5)                   # 裏の筋
slab("hand_l", (29, -87, 62), (29, -98, 36), .48, 10.5, 9.8, .62, .6, k=1.5)                  # 手首の骨
slab("hand_l", (29, -92, 48), (29, -102, 9), 1, 7.4, 7.6, 1, 2.25, k=1.5)
# 後ろ足: 大きなもも、とがった膝、ふくらはぎ、後ろへ張るかかと、締まった足首
slab("thigh_l", (11, 70, 222), (30, 38, 133), .40, 38, 19, .46, .42, k=3)
slab("thigh_l", (18, 98, 186), (30, 50, 135), .4, 20, 14, .35, .55, k=3)
slab("calf_l", (30, 33, 154), (31, 30, 118), .5, 14, 12.5, .5, .6, k=2)
slab("calf_l", (31, 34, 139), HOC, .28, 18, 13, .8, .42, k=2)
slab("calf_l", (34, 52, 140), (27, 101, 96), .32, 11.5, 9.5, .4, .35, k=1.5)                   # ふくらはぎ
slab("foot_l", (27, 109, 97), (27, 95, 68), .42, 10.5, 9.2, .58, .75, k=2)                   # かかと
slab("foot_l", HOC, (27, 91, 40), .2, 10.5, 9.4, .85, .66, k=1.5)
slab("foot_l", (27, 93, 50), (27, 84, 9), 1, 7.2, 7.6, 1, 2.25, k=1.5)


# ひびの線。[(前後, 高さ)], 幅（始め, 終わり）, 明るさ（始め, 終わり）, 枝の割合, 幹から出る枝か
# 幼龍の火種のなごりが胸にあり、そこから細いひびが伸び始めている。翼龍ほどは広がっていない
STAR = (-120, 173)
SPARK = [(-116, 200), (-107, 183), (-105, 170), (-111, 160), (-120, 157), (-122.6, 169), (-122.8, 177)]   # 胸の火花の先。一点から短く広がる
CRACKS = [
    ([(-74, 230), (-68, 220), (-74, 209), (-70, 194)], .42, .10, 1, .5, 0, False),
    ([(-68, 220), (-58, 216), (-50, 208)], .30, .08, .9, .5, 0, True),
    ([(-62, 144), (-69, 125), (-75, 105), (-84, 81)], .42, .10, .95, .5, 0, False),
    ([(-20, 198), (0, 201), (20, 197), (34, 202)], .26, .10, .9, .5, 0, False),
    ([(56, 186), (47, 168), (40, 152)], .32, .10, .9, .55, 0, False),
    ([(103, 91), (100, 67), (94, 44)], .28, .10, .9, .5, 0, False),
    ([(116, 166), (144, 150), (172, 138)], .30, .10, .9, .55, 0, False),
]
CRACK_AREA = [(c[0],) for c in CRACKS]                   # このまわりの面を細かくする
# 面の流れ。面はこの線に沿って長くなる
FLOW = [
    [(12, -140, 288), (16, -124, 266), (20, -116, 241), (23, -106, 216), (25, -96, 186), (26, -76, 156), ELB, WRI, BAL],
    [(0, -152, 270), (0, -152, 241), (0, -148, 206), (0, -136, 166), (0, -96, 148), (0, -40, 166), (0, 10, 182), (0, 60, 172)],
    [(0, -106, 276), (0, -88, 254), (0, -40, 242), (0, 10, 232), (0, 60, 226), (0, 90, 206)],
    [(22, -56, 236), (28, -74, 196), (32, -80, 166)],
    [(27, -60, 202), (24, -10, 206), (24, 40, 206), (32, 50, 172), KNE, HOC, BAH],
    [(18, 78, 202), (15, 96, 176)] + TAIL[2:],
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
    spot((24, -76, 186), (20, 26, 34), 20)       # 肩
    spot((24, 56, 172), (20, 30, 34), 22)        # もも
    spot((18, -118, 248), (16, 26, 26), 17)      # 首の横
    spot((0, -135, 191), (30, 30, 40), 16)       # 胸
    spot(ELB, 17, 11)
    spot(WRI, 14, 9)
    spot((31, -78, 90), (14, 20, 34), 11)        # 前腕
    spot((28, 94, 62), (14, 20, 30), 10)         # 足の甲
    spot(BAL, 16, 8.5)
    spot(KNE, 17, 12)
    spot(HOC, 14, 9)
    spot(BAH, 16, 8.5)
    spot((0, 180, 146), (40, 40, 40), 14.0)
    spot((0, 262, 206), (40, 40, 60), 11.0)      # 尾の先
    spot((0, -142, 288), (30, 26, 18), 11.0)     # あごの奥
    d = np.full(len(C), 1e9)
    Q = C * V(0, 1, 1)
    for (pts,) in CRACK_AREA:
        for a, b in zip(pts, pts[1:]):
            d = np.minimum(d, seg_dist(Q, V(0, *a), V(0, *b)))
    d = np.where(C[:, 0] > 6, d, 1e9)
    return np.minimum(s, 11 + 1.3 * np.maximum(0, d - 4))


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
            if cap and i == n - 1:                  # ふちが大きく不ぞろいに欠けた断面
                q = q + t * cap * ((.70, -.55, .50, -.80, .62, -.30, -.95, .55, -.45)[s % 9] + rng.uniform(-.12, .12)) + t * ((q - p) @ V(*lean))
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
            X.append(c0 + (X[top + s] - c0) * rng.uniform(.50, .72) - t * rng.uniform(.1, .7) * (cap or 1))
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


X, T = surface(f_body, (-5, -210, -3.0), (46, 300, 320), 2.0)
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

rng = np.random.default_rng(SEED + 1)
LOOK = []
for _ in polys:
    r = rng.random()
    LOOK.append((r, .35 + .65 * rng.random() if rng.random() < .24 else rng.random() * .05))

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
    # 胸の火花: 1本目は中心を通して切り、その点から残りを放射に切る
    for a, b in ((0, 4), (4, 0), (1, 5), (2, 6), (3, 0)):
        path = walk(m, [SPARK[a], STAR, SPARK[b]], None, .02)
        if len(path) > 2:
            break
    c = min(range(len(path)), key=lambda i: np.linalg.norm(PX[path[i]][1:] - STAR))
    hub = path[c]
    rays = [path[c:], path[:c + 1][::-1]] + [walk(m, [STAR, q], hub, .02) for k, q in enumerate(SPARK) if k not in (a, b)]
    print("spark", m, PX[hub].round(1), [len(r) for r in rays])
    for k, r in enumerate(rays):
        if len(r) > 1:
            paint(r, 1.1, .05, 1, .35)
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
chamfer(PX, polys, PW, .36, glow=glow, look=LOOK)
clock(f"cracks {len(glow)}")

# ---------------------------------------------------------------- 頭。断面を前後に並べて面を直に置く
H = {"head": 1.0}
SEC = {  # 前後の位置: 正中、額のふち、眉の稜線、目の高さ、頬の稜線、上唇、口の天井
    -8: [(0, 21), (6, 20.5), (11, 15), (13, 8), (13, 0), (9.5, -8), (0, -8)],
    9: [(0, 27.5), (7, 26.5), (13.5, 20.5), (15.8, 12), (17.5, 3), (13.5, -7), (0, -8)],
    22: [(0, 30), (7.5, 28), (15.3, 21.5), (15.6, 13.5), (18, 4.5), (13.6, -7), (0, -8)],
    33: [(0, 29.3), (6.4, 26), (16.0, 18.2), (12.8, 12), (16.0, 4.6), (12.6, -6.5), (0, -7)],
    45: [(0, 27.5), (5.2, 25), (12.4, 14.0), (10.6, 9.2), (12.6, 3.4), (11, -6.3), (0, -7)],
    57: [(0, 20.6), (4.4, 18.6, 2), (8.2, 12.2, -3), (9.2, 7.0, 3), (9.8, 1.6, -3), (9.5, -6.2, 2), (0, -7)],
    68: [(0, 14.2), (4.4, 13.2, -2), (7.7, 10.0, 3), (8.7, 5.4, -4), (8.9, .6, 4), (8.7, -6.8, -3), (0, -7)],
    76: [(0, 10.8), (4.7, 10.9, 1), (7.8, 8.4, -2), (8.4, 4.6, 2), (8.3, -1.0, -2), (7.9, -8.4, 1), (0, -8)],
    82: [(0, 9.8), (4.2, 9.8), (7.0, 7.2), (7.6, 3.2), (7.4, -2), (6.9, -9.2), (0, -9)],
    88: [(0, 4.4), (3.0, 4.2), (5.2, 2.4), (5.7, -.2, -.6), (5.5, -3.8, -1.6), (5.0, -9.0, -3.2), (0, -9.4, -2.8)],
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


EYE_RIM = [(13.3, 24.4, 15.0), (13.4, 30.6, 16.6), (11.9, 37.4, 14.6), (10.7, 43.4, 8.2), (12.7, 36.8, 6.8), (13.8, 29.4, 9.2)]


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
    50: [(0, -5), (9.0, -8.2), (6.8, -12.0), (0, -12.8)],
    62: [(0, -5), (8.0, -8.1), (6.2, -12.6), (0, -13.4)],
    74: [(0, -8), (7.0, -9.4), (4.8, -14.4), (0, -15.6)],
    83: [(0, -9), (5.0, -10), (3.8, -13.4), (0, -14.2)],
}
JP_X, JP = loft(JAW, jit=.12)
chamfer(JP_X, outward(JP_X, JP), [{"jaw": 1.0}] * len(JP_X), .26, irid=.08)

rng = np.random.default_rng(SEED + 2)

# ---------------------------------------------------------------- 角、破片、爪、刃
HORN = [(11, -158, 298), (16, -149, 322), (23, -129, 341), (31, -102, 354), (38, -76, 371), (42, -60, 393)]
piece(frame_sweep(HORN, [(13.5, 15.5), (12, 13.2), (10, 10.6), (7.8, 8.2), (5.6, 6), (3.3, 3.5)], 6, (43, -54, 420), up=(1, 0, 0), smooth=8, jag=1.0, jit=.07),
      H, .3, .12, m=-1)
piece(frame_sweep([(11, -159, 297), (14, -159, 316), (16.5, -155, 332), (18.5, -149, 347)], [(13.5, 15.5), (12.6, 13.8), (11.4, 12.2), (11.8, 12)], 9, None, up=(1, 0, 0), jag=2.1, jit=.12, cap=7.5, lean=(.06, -.08, 0)),
      H, .3, .12)


def ray(o, d):
    """外から体の表面までの点"""
    o, d = V(*o), norm(V(*d))
    t = 0
    for _ in range(80):
        s = float(union(BODY_PRIMS, (o + d * t)[None])[0])
        t += s * .8
        if s < .05:
            break
    else:                                               # 体に当たらない向きなら、いちばん近い表面へ寄せる
        q = o
        for _ in range(30):
            s = float(union(BODY_PRIMS, q[None])[0])
            g = np.array([float(union(BODY_PRIMS, (q + h)[None])[0]) - s for h in np.eye(3) * .5])
            q = q - norm(g) * s * .7
        return q
    return o + d * t


def body_w(p):
    n, w = weights_at(p[None])
    return to_dicts(n, w)[0]


def shard(base, tip, wide, thick, w=None, up=(1, 0, 0), irid=.45, m=1, sides=6):
    """体に根元を埋めた、先のとがった結晶。wide は up に直交する幅、thick は up の側の厚み（どちらも半分）"""
    b, t = V(*base), V(*tip)
    d = t - b
    path = [b - d * .20, b + d * .05, b + d * .24, b + d * .60]
    piece(frame_sweep(path, [(wide * .96, thick * .96), (wide, thick), (wide * .90, thick * .90), (wide * .50, thick * .50)], sides, t, up=up, jit=.12, jag=np.linalg.norm(d) * .03, phase=.5, split=.6),
          w or body_w(b), .3, irid, m=m)


# 背から尾へ並ぶ破片。[根元 x, y, 先 x, y, 幅]（設定画の画素）
for bx, by, tx, ty, wpx in ((722, 356, 711, 324, 20), (698, 360, 690, 334, 15), (660, 362, 640, 288, 40), (598, 360, 570, 294, 46), (530, 372, 503, 318, 44),
                            (473, 396, 450, 357, 36), (424, 426, 406, 392, 30), (379, 464, 360, 432, 28), (335, 494, 320, 470, 22), (290, 512, 275, 490, 20),
                            (256, 518, 243, 497, 17), (222, 516, 210, 484, 18)):
    o, t = V(0, PY(bx), PZ(by)), V(rng.uniform(-1, 1), PY(tx), PZ(ty))
    b = ray(o + (t - o) * 3, o - t)
    shard(b, b + (t - o) * 1.12, wpx * .36, wpx * .22, irid=.7)
for bx, by, tx, ty, wpx in ((792, 282, 754, 254, 32), (768, 322, 747, 299, 24)):       # 首の後ろ
    o, t = V(0, PY(bx), PZ(by)), V(0, PY(tx), PZ(ty))
    b = ray(o + (t - o) * 3, o - t)
    shard(b, b + (t - o) * 1.02, wpx * .34, wpx * .24, irid=.6)
shard((0, -131, 290), (0, -101, 321), 15, 11, {"neck_05": 1.0}, irid=.6)          # 頭のすぐ後ろ
for m in (1, -1):
    # 眉、頬、あごに重なる板。後ろへ流れて、先がとがる
    plate = lambda pts, rs, tip, ir, w=H, mm=m: piece(frame_sweep([H3(*p) for p in pts], rs, 4, H3(*tip), up=(1, 0, 0), jit=.05, jag=.5, phase=0, split=1), w, .22, ir, m=mm)
    plate([(9.6, 53, 14.2), (13.4, 43, 18.6), (15.8, 31, 22.6), (16.2, 18, 24.5)], [(1.2, 1.0), (3.4, 2.4), (4.8, 2.8), (4.4, 2.6)], (18.5, -9, 30), .35)   # 眉
    plate([(14.2, 27, 9.0), (16.6, 18, 11.0), (18.0, 8, 13.0)], [(1.6, 1.4), (4.6, 2.6), (4.4, 2.4)], (23.5, -17, 18.5), .55)                               # 目の後ろ
    plate([(11.2, 46, 3.4), (15.0, 35, 3.6), (17.0, 22, 3.6), (18.0, 9, 2.6)], [(1.0, .8), (2.6, 2.0), (4.2, 2.6), (3.8, 2.4)], (22.5, -14, 1.5), .45)      # 頬
    plate([(4.6, 82, 11.4), (5.6, 76, 12.2)], [(1.6, 1.5), (2.9, 2.5)], (5.6, 63, 13.6), .3)                                                                   # 鼻の穴の上
    piece(frame_sweep([H3(6.9, 84.0, 5.2), H3(7.5, 81.2, 6.8)], [(.6, .5), (1.4, .8)], 4, H3(7.8, 76.5, 8.4), up=(1, 0, 0), jit=.03, phase=0), H, .08, mat=PUPIL, m=m)   # 鼻の穴
    shard(H3(10.5, 12, -11), H3(12, -4, -18), 3.6, 2.2, {"jaw": 1.0}, irid=.2, m=m)  # あごの角


# 尾の刃: 付け根のかえしから先が、三日月の形の一枚の刃になる
def blade_w(p):
    """刃の頂点を、いちばん近い尾の骨に付ける。骨の境目では隣とまぜる"""
    d = [np.linalg.norm(np.cross(V(*b) - V(*a), p - V(*a))) / np.linalg.norm(V(*b) - V(*a)) for a, b in zip(TAIL, TAIL[1:])]
    t = [float((p - V(*a)) @ (V(*b) - V(*a)) / ((V(*b) - V(*a)) @ (V(*b) - V(*a)))) for a, b in zip(TAIL, TAIL[1:])]
    k = min(range(5, 10), key=lambda i: d[i] + 60 * max(0, -t[i], t[i] - 1) * (i < 9))
    o = min(9, k + 1) if t[k] > .5 else max(5, k - 1)
    f = .5 - .5 * min(1, abs((1 if o > k else 0) - t[k]) / .3) if o != k else 0
    return {n: v for n, v in ((f"tail_{k+1:02d}", 1 - f), (f"tail_{o+1:02d}", f)) if v > .001}


def blade():
    """薄い三日月の刃。断面は平たい六角で、外と内の縁に研いだ細い面が付く。先へ向けて広がり、とがって終わる"""
    path = [(0, 261, 204), (0, 269, 232), (0, 272, 262), (0, 266, 292), (0, 250, 319), (0, 226, 344), (0, 196, 363), (0, 166, 377)]
    wide = [17, 30, 43, 51, 51, 43, 30, 15]                # 縁から縁まで
    thick = [7.5, 6.6, 5.8, 5.2, 4.6, 3.8, 2.8, 1.6]       # 半分の厚み
    X, polys = [], []
    n = 9
    for i in range(n):
        t = i * 7 / (n - 1)
        c, d = spline(path, t), norm(spline(path, min(7, t + .1)) - spline(path, max(0, t - .1)))
        o = np.cross(d, V(1, 0, 0))                        # 輪の外側
        o = o if o @ (c - V(0, 190, 270)) > 0 else -o
        w_, h_ = float(spline([(w,) for w in wide], t)[0]), float(spline([(h,) for h in thick], t)[0])
        slip = d * rng.uniform(-1.5, 1.5)
        for a, x in ((.56, 0), (.33, .9), (-.24, 1), (-.44, 0), (-.24, -1), (.33, -.9)):
            X.append(c + o * a * w_ + V(x * h_, 0, 0) + (slip if x else 0))
    X.append(V(0, 118, 392))
    for i in range(n - 1):
        for k in range(6):
            a, b = i * 6 + k, i * 6 + (k + 1) % 6
            q = [a, b, b + 6, a + 6]
            if k not in (1, 4) or rng.random() < .35:
                polys.append(q)                            # 研いだ縁は、切らずに通す
            else:
                d = int(rng.random() < .5)
                polys += [[q[d], q[d + 1], q[d + 2]], [q[d], q[d + 2], q[(d + 3) % 4]]]
    polys += [[(n - 1) * 6 + k, (n - 1) * 6 + (k + 1) % 6, len(X) - 1] for k in range(6)]
    polys.append(list(range(6))[::-1])
    X = np.array(X)
    vol = sum(X[l[0]] @ np.cross(X[l[i]], X[l[i + 1]]) for l in polys for i in range(1, len(l) - 1))
    return X, polys if vol > 0 else [l[::-1] for l in polys], [BODY] * len(polys)


piece(blade(), blade_w, .42, .42)
for a, b, r in (((0, 268, 216), (0, 295, 240), 11), ((0, 266, 220), (0, 284, 184), 10), ((0, 261, 222), (0, 236, 260), 12)):      # 刃の付け根のかえし
    shard(a, b, r, 6, {"tail_06": 1.0}, irid=.5, sides=4)


def digit(base, tip, r, w, m):
    """指。節の張った太い石の先に、別の石の爪が付く"""
    b, t = V(*base), V(*tip)
    d = t - b
    piece(frame_sweep([b - d * .25 + V(0, 0, .5), b + d * .20 + V(0, 0, 4.0), b + d * .50 + V(0, 0, 3.0), b + d * .66 + V(0, 0, 1.2)],
                      [(r * .85, r * .9), (r, r * 1.1), (r * .86, r * .9), (r * .58, r * .62)], 6, b + d * .72 + V(0, 0, .6), jit=.06, jag=.4, phase=0), w, .25, .15, m=m)
    piece(frame_sweep([b + d * .50 + V(0, 0, 4.6), b + d * .68 + V(0, 0, 4.4), b + d * .88 + V(0, 0, 2.4)],
                      [(r * .40, r * .42), (r * .46, r * .50), (r * .30, r * .34)], 4, b + d * 1.16 + V(0, 0, .1), jit=.03, phase=0, split=1), w, .26, .7, m=m)


for m in (1, -1):
    for dx, n in FING:
        k = 1.1 if dx == 0 else 1.0
        digit((29 + dx * .85, BAL[1] + 1, 10.5), (29 + dx * 1.45, BAL[1] - 1 - 36 * k, .8), 10.8, {f"{n}_l": 1.0}, m)
        digit((27 + dx * .85, BAH[1] + 1, 10.5), (27 + dx * 1.42, BAH[1] - 1 - 35 * k, .8), 10.6, {"toes_l": 1.0}, m)
    q = [(8.5, 64, -5.6), (8.4, 64.2, -7.4)]
    piece(frame_sweep([H3(*q[0]), H3(*q[1])], [(1.2, 1.1), (.9, .8)], 5, H3(8.1, 63.6, -9.8), up=(0, 1, 0), jit=.04), H, .12, mat=FANG, m=m)   # 牙

# ---------------------------------------------------------------- 目とまぶた
def eye(m, s):
    """頭の前後の軸のまわりに回る玉。見える所だけ細かく作る。瞳は縦に細い"""
    ax, up0, out0 = norm(H3(0, 1, 0) - H3(0, 0, 0)), norm(H3(0, 0, 1) - H3(0, 0, 0)), V(1, 0, 0)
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
        elif n == "M_Fang":
            b.inputs["Base Color"].default_value = (.72, .60, .44, 1)
            b.inputs["Roughness"].default_value = .3
        m.diffuse_color = {"M_Obsidian": (.02, .02, .03, 1), "M_EyePupil": (0, 0, 0, 1), "M_Fang": (.8, .7, .5, 1)}.get(n, (1, .5, .1, 1))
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
    x = bm.verts.new([c * SCALE for c in p])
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
for x in bm.faces:
    i = x[fn]
    n, sm, f = OUT.n[i], OUT.sm[i], OUT.f[i]
    a = int(np.argmax(np.abs(np.array(x.normal))))
    for l in x.loops:
        co, k = l.vert.co, l.vert.index
        l[uv].uv = (co[(a + 1) % 3] / 20, co[(a + 2) % 3] / 20)
        if sm:
            loopn.append(tuple(n[f.index(k)]))
        else:
            nn = Vector(n)
            loopn.append(tuple(nn if nn.dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Horo_Wakaryu")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Horo_Wakaryu", me)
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
        pb.location = r.inverted() @ Vector(off) * SCALE if n == "pelvis" else (0, 0, 0)
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


def leg(world, up, lo, end, tip, target, ball, bend, body=(0, 0, 0)):
    """横から見た二本の骨で、手首（かかと）を target に置く。bend: 曲がる向き、body: 腰の動き (傾き, 前後, 上下)"""
    A, B, C = BONES[up][0][1:], BONES[lo][0][1:], BONES[end][0][1:]
    hip, (c_, s_) = BONES["pelvis"][0][1:], (math.cos(body[0]), math.sin(body[0]))
    move = np.array([[c_, -s_], [s_, c_]]) @ (A - hip) + hip + body[1:] - A
    target, ball = np.array(target, float) - move, np.array(ball, float) - move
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
# 今にも駆け出す構え。腰を落として前へ傾け、左の前足を半歩前へ出し、頭を低く前へ伸ばす
CROUCH = (math.radians(3.5), -6, -11)
stand = {"pelvis": RX(CROUCH[0])}
leg(stand, "upperarm_r", "lowerarm_r", "hand_r", FR("r"), (-80, 46), (-92, 14), 1, CROUCH)
leg(stand, "upperarm_l", "lowerarm_l", "hand_l", FR("l"), (-137, 46), (-150, 14), 1, CROUCH)
leg(stand, "thigh_r", "calf_r", "foot_r", ["toes_r"], (138, 86), (122, 14), -1, CROUCH)
leg(stand, "thigh_l", "calf_l", "foot_l", ["toes_l"], (94, 82), (66, 14), -1, CROUCH)
STAND = pose("Stand", stand, {"neck_01": RD(6), "neck_02": RD(5), "neck_03": RD(3), "head": RD(-13), "tail_01": RD(-3), "tail_02": RD(-2), "tail_04": RD(-3)}, (0, CROUCH[1], CROUCH[2]))

tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("WITHERS", ray((0, -62, 400), (0, 0, -1))[2] * SCALE, "HIPS", ray((0, 66, 400), (0, 0, -1))[2] * SCALE)
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
assert all(0 < len(v.groups) <= 4 for v in me.vertices)
sc.frame_start, sc.frame_end = 0, 1
sc.frame_set(0)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.fbx(filepath=os.path.join(DEST, "wakaryu.fbx"), use_selection=True, object_types={"ARMATURE", "MESH"},
                         axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False,
                         bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                         bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)

# 確かめる姿勢。FBX には入れない
art = {}                                       # 設定画と同じ、左の前足を上げた歩き姿
leg(art, "upperarm_r", "lowerarm_r", "hand_r", FR("r"), (-122, 46), (-138, 14), 1)
leg(art, "upperarm_l", "lowerarm_l", "hand_l", [], (-172, 107), (-166, 76), 1)
art.update({f"{n}_l": RX(math.radians(62)) for _, n in FING})
leg(art, "thigh_r", "calf_r", "foot_r", ["toes_r"], (140, 88), (140, 14), -1)
leg(art, "thigh_l", "calf_l", "foot_l", ["toes_l"], (55, 79), (20, 14), -1)
pose("TestArt", art)
bent = dict(art)
leg(bent, "upperarm_r", "lowerarm_r", "hand_r", [], (-130, 113), (-122, 62), 1)
leg(bent, "thigh_r", "calf_r", "foot_r", [], (78, 107), (50, 58), -1)
pose("TestBend", bent, {**{f"neck_0{i}": RD(8 if i < 3 else 10, 0, 9) for i in range(1, 6)}, "head": RD(-10, 0, 8), "jaw": RD(24), "spine_02": RD(4, 0, 8),
                        **{f"tail_{i:02d}": RD(-7, 0, -9) for i in range(1, 11)}})
rig.animation_data.action = STAND
sc.frame_set(0)
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "wakaryu.blend"))
clock("DONE")
