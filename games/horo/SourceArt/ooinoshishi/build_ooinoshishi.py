"""岩牙の大猪（1章のボス）のモデルと骨を最初から作り直す。

  blender --background --factory-startup --python build_ooinoshishi.py [-- 出力先]

出力: ooinoshishi.blend と ooinoshishi.fbx（このファイルと同じフォルダ）
単位は cm、Z-up、足元が原点。+X を向く（UE でも +X）。キャラクターの左は +Y。

作り方は翼龍（../yokuryu/build_yokuryu.py）と同じ:
  1. 胴、首、頭、脚は、角ばった塊をつないだ距離関数から一つながりの体を作り、筋肉の流れに沿った平らな面にまとめる
  2. 背の岩山、肩や腰の岩、石柱の牙、ひづめは、平面で切り出した石を埋め込む
  3. 面の境目に細い面取りを入れ、ひびは面の境目を彫った溝にする
体は左右を写さない。胸の穴は左だけにあり、岩の面も左右で違う。

頂点カラー "Col"（マスク。色ではない）:
  R = 面ごとの乱数 0〜0.9。面取り（欠けて明るい縁）だけは 1
  G = 灰に侵された度合い、B = ひび（溝の底ほど 1）、A = 1
  M_Boar_Garland は R < 0.6 が枯れ草、R > 0.6 が木の玉
UV は箱投影で、100cm で 1 周。
"""
import heapq
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE      # 試し書き出しの先
SEED = 11
rng = np.random.default_rng(SEED)
T0 = time.time()


def clock(s):
    print(f"[{time.time() - T0:6.1f}s] {s}", flush=True)


V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)
MATS = ["M_Boar_Rock", "M_Boar_Tusk", "M_Boar_Ash", "M_Boar_Hole", "M_Boar_Eye", "M_Boar_Moss", "M_Boar_Garland"]
ROCK, TUSK, ASH, HOLE, EYE, MOSS, GARLAND = range(7)
BODY = FRACTURE = ROCK

# ---------------------------------------------------------------- 骨
BONES = {}  # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(names, pts, parent):
    for i, n in enumerate(names):
        bone(n, pts[i], pts[i + 1], parent if i == 0 else names[i - 1])


# 頭の座標 (前, 左, 上) から全体の座標へ。頭は肩の塊に埋まり、16 度うつむく。HL は前後、HS は左右と上下の大きさ
HO, HA, HL, HS = V(124, 0, 232), math.radians(16), 1.20, 1.44
HF, HU = V(math.cos(HA), 0, -math.sin(HA)), V(math.sin(HA), 0, math.cos(HA))
H3 = lambda s, y, t: HO + HF * s * HL + (V(0, y, 0) + HU * t) * HS

bone("root", (0, 0, 0), (40, 0, 0), None)
chain(["pelvis", "spine_01", "spine_02", "spine_03"], [(-118, 0, 182), (-72, 0, 186), (-25, 0, 190), (25, 0, 196), (76, 0, 202)], "root")
chain(["neck_01", "neck_02"], [(76, 0, 202), (100, 0, 217), HO], "spine_03")
bone("head", HO, H3(102, 0, 0), "neck_02")
bone("snout", H3(102, 0, 0), H3(138, 0, -4), "head")            # 鼻先。石を押す、はね上げる
bone("jaw", H3(24, 0, -24), H3(110, 0, -36), "head")
chain([f"tail_0{i+1}" for i in range(4)], [(-182, 0, 172), (-207, 0, 160), (-221, 0, 138), (-229, 0, 113), (-240, 0, 88)], "pelvis")
SHO, ELB, WRI, BAL = V(60, 66, 168), V(20, 88, 122), V(40, 95, 58), V(50, 98, 19)
HIP, KNE, HOC, BAH = V(-112, 46, 184), V(-84, 66, 114), V(-150, 66, 70), V(-136, 68, 18)
TUSK_P = [H3(56, 27, -25), H3(76, 40, -29)]                       # あごの脇から出る
TUSK_P += [TUSK_P[1] + V(33, 12, 5), TUSK_P[1] + V(56, 18, 26)]     # 根元だけ少し曲がり、あとはまっすぐな石柱
TUSK_D = {1: norm(V(.35, .17, .92)), -1: norm(V(.47, .19, .86))}     # 左右で傾きを変え、横からも二本に見せる
TB = len(TUSK_P) - 1
TLEN = {1: 166, -1: 140}                                        # 左の牙が長い。右は先が折れている
SW = lambda p, m: V(p[0], p[1] * m, p[2])
for s, m in (("l", 1), ("r", -1)):
    q = lambda p: tuple(SW(V(*p), m))
    bone(f"clavicle_{s}", q((48, 26, 252)), q(SHO), "spine_03")
    bone(f"upperarm_{s}", q(SHO), q(ELB), f"clavicle_{s}")
    bone(f"lowerarm_{s}", q(ELB), q(WRI), f"upperarm_{s}")
    bone(f"hand_{s}", q(WRI), q(BAL), f"lowerarm_{s}")
    bone(f"hoof_{s}", q(BAL), q(BAL + V(34, 0, -13)), f"hand_{s}")
    bone(f"thigh_{s}", q(HIP), q(KNE), "pelvis")
    bone(f"calf_{s}", q(KNE), q(HOC), f"thigh_{s}")
    bone(f"foot_{s}", q(HOC), q(BAH), f"calf_{s}")
    bone(f"toes_{s}", q(BAH), q(BAH + V(30, 0, -13)), f"foot_{s}")
    bone(f"ear_{s}", q(H3(4, 36, 30)), q(H3(-34, 62, 52)), "head")
    bone(f"tusk_{s}", q(TUSK_P[0]), q(TUSK_P[TB] + TUSK_D[m] * TLEN[m]), "head")
    chain([f"garland_01_{s}", f"garland_02_{s}"], [q(TUSK_P[TB] + V(0, 6, -14)), q(TUSK_P[TB] + V(0, 6, -46)), q(TUSK_P[TB] + V(0, 6, -82))], f"tusk_{s}")
bone("garland_m", TUSK_P[TB] * V(1, 0, 1) + V(-4, 0, -50), TUSK_P[TB] * V(1, 0, 1) + V(-4, 0, -84), "head")
for s, m in (("l", 1), ("r", -1)):                                  # 表情。眉は目がしらの側で、まぶたは目の玉の中心で回る
    bone(f"brow_{s}", SW(H3(62, 24, 43), m), SW(H3(20, 41, 19), m), "head")
    bone(f"lid_{s}", SW(H3(44, 33, 13), m), SW(H3(44, 33, 13) + norm(V(0, 1, 0) + HF * .45) * 16, m), "head")

# ---------------------------------------------------------------- 体の形
PRIMS = []  # (骨, 平面の組, つなぎの太さ)。左だけ置き、y は絶対値で見る


def slab(b, a, c, mid, ru, rv, ea=.5, ec=.5, sides=6, up=(0, 0, 1), k=5.0):
    """角ばった筋肉。a から c へ、断面が角柱の紡錘。mid: いちばん太い所、rv: up の向きの半径、ru: それと直交する半径"""
    a, c = V(*a), V(*c)
    if b in ("head", "snout"):
        ru, rv = ru * HS, rv * HS
    t = norm(c - a)
    u = norm(np.cross(np.array(up, float), t))
    w = np.cross(t, u)
    ring = lambda f, r: [a + (c - a) * f + (u * math.cos(q) * ru + w * math.sin(q) * rv) * r for q in [math.pi / 2 + 2 * math.pi * i / sides for i in range(sides)]]
    R = [ring(0, ea)] + ([ring(mid, 1)] if 0 < mid < 1 else []) + [ring(1, ec)]
    N, D = [-t, t], [-t @ a, t @ c]
    for p, q in zip(R, R[1:]):
        for i in range(sides):
            n = norm(np.cross(p[(i + 1) % sides] - p[i], q[i] - p[i]))
            n = n if n @ (p[i] - a - t * ((p[i] - a) @ t)) > 0 else -n
            N.append(n)
            D.append(n @ p[i])
    PRIMS.append((b, (np.array(N), np.array(D)), k))


FW = (1, 0, 0)
# 胴。肩がいちばん高く、腰へ下がる
slab("spine_03", (-66, 0, 178), (176, 0, 162), .62, 88, 86, .58, .74, 8, k=0)                # 深い胸
slab("spine_03", (-92, 0, 192), (152, 0, 232), .58, 76, 82, .30, .64, 6, k=12)               # 肩の山。いちばん高く、腰へ急に下がる
slab("spine_01", (22, 0, 172), (-130, 0, 166), .2, 66, 60, 1, .84, 8, k=10)                  # 腹
slab("pelvis", (-58, 0, 168), (-204, 0, 150), .40, 51, 52, .74, .28, 8, k=10)                # 腰
slab("neck_01", (56, 0, 212), (162, 0, 224), .36, 76, 80, .9, .74, 8, k=12)                  # 首。頭と肩がじかにつながる太さ
slab("neck_01", (70, 0, 142), (178, 0, 180), .4, 58, 50, .7, .6, 6, k=8)                     # のど
slab("spine_02", (84, 34, 108), (-90, 26, 128), .2, 26, 20, .5, .5, 6, k=8)                   # 胸の底
# 前足。体の半分の重さを受ける、太い肩と前腕
slab("clavicle_l", (12, 50, 290), (56, 76, 134), .50, 52, 74, .40, .70, 6, FW, k=5)           # 肩甲
slab("upperarm_l", (56, 74, 204), (14, 92, 104), .45, 50, 59, .60, .70, 6, FW, k=4)
slab("lowerarm_l", (14, 90, 150), WRI, .30, 48, 54, .68, .80, 6, FW, k=4)
slab("lowerarm_l", (42, 108, 134), (48, 108, 66), .35, 22, 28, .4, .4, 5, FW, k=3)             # 前腕の外の筋
slab("hand_l", (39, 95, 76), (46, 97, 34), .35, 35, 35, .9, .95, 6, FW, k=3)
slab("hand_l", (41, 96, 64), (44, 98, 27), .6, 46, 41, .76, .90, 8, FW, k=3)                     # ひづめの上のふくらみ
# 後ろ足
slab("thigh_l", (-120, 38, 212), (-90, 64, 100), .42, 37, 60, .40, .42, 6, FW, k=5)
slab("thigh_l", (-172, 36, 190), (-122, 64, 100), .45, 28, 34, .3, .45, 6, FW, k=4)
slab("calf_l", (-84, 66, 130), HOC, .3, 27, 31, .7, .62, 6, FW, k=4)
slab("foot_l", (-158, 66, 84), (-142, 67, 30), .25, 23, 26, .75, .9, 6, FW, k=3)
slab("foot_l", (-145, 67, 46), (-142, 68, 17), .6, 29, 27, .74, .92, 8, FW, k=3)
# 頭。額から鼻先へまっすぐなくさび
slab("head", H3(-16, 0, 8), H3(92, 0, 5), .42, 41, 43, .82, .70, 8, HU, k=8)                    # 厚い額
slab("head", H3(-12, 0, 22), H3(70, 0, 21), .45, 29, 25, .62, .50, 7, HU, k=7)                   # 盛り上がる額
slab("head", H3(44, 0, 2), H3(138, 0, -4), .02, 33, 31, 1, .58, 8, HU, k=6)
slab("head", H3(4, 29, -14), H3(86, 24, -16), .42, 21, 34, .55, .5, 6, HU, k=5)                # 厚いほお
slab("head", H3(22, 30, 6), H3(108, 19, -4), .35, 13, 11, .5, .4, 5, HU, k=3)                  # ほおぼね
slab("head", H3(44, 24, -15), H3(90, 29, -22), .6, 17, 19, .6, .85, 6, HU, k=4)                # 牙の根元を抱く肉
slab("snout", H3(110, 0, -3), H3(146, 0, 0), .86, 26, 25, .70, .98, 10, HU, k=4)              # 平たく、少し上を向いた鼻

EYE_C, EYE_R = H3(44, 33.0, 13.0), 9.6
# 胸の穴。左の肩の前
HOLE_O, HOLE_R = V(104, 0, 131), 32.0
HOLE_D = norm(V(.52, .85, -.02))
HU1 = norm(np.cross(V(0, 0, 1), HOLE_D))
HU2 = np.cross(HOLE_D, HU1)
NOSTRIL = [H3(146, 11.5, 2), norm(HF + V(0, .12, 0))]


def sd(a, P):
    N, D = a
    out = np.full(P.shape[:-1], -1e9)
    for n, d in zip(N, D):
        out = np.maximum(out, P @ n - d)
    return out


def base(P):
    """穴を開ける前の体。左右が同じにならないよう、少しゆがめる"""
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    k = np.clip((z - 20) / 60, 0, 1) * 3.2
    Q = np.stack([x + k * np.sin(y / 31 + z / 47), np.abs(y + k * np.sin(x / 41 + z / 37 + 1)), z + k * np.sin(x / 35 + y / 29 + 2)], -1)
    out = None
    for _, a, k in PRIMS:
        d = sd(a, Q)
        if out is None:
            out = d
        elif k <= 0:
            out = np.minimum(out, d)
        else:
            h = np.clip(k - np.abs(out - d), 0, None) / k
            out = np.minimum(out, d) - h * h * k * .25
    return out


def rod(P, o, d, r, depth):
    """o から d の向きに開いた円柱のくりぬき"""
    q = P - o
    s = q @ d
    return np.maximum(np.linalg.norm(q - s[..., None] * d, axis=-1) - r, -depth - s)


def f_body(P):
    out = np.maximum(base(P), 9.0 - P[..., 2])
    out = np.maximum(out, -rod(P, HOLE_S, HOLE_D, HOLE_R + 3.5, 74))
    for m in (1, -1):
        out = np.maximum(out, -(np.linalg.norm(P - SW(EYE_C, m) - V(2, 3 * m, 0), axis=-1) - EYE_R - 2.4))
        out = np.maximum(out, -rod(P, SW(NOSTRIL[0], m), SW(NOSTRIL[1], m), 10.4, 13))
    return out


def ray(o, d, f=base):
    """外から体の表面までの点"""
    o, d = V(*o), norm(V(*d))
    t = 0
    for _ in range(120):
        s = float(f((o + d * t)[None])[0])
        t += s * .7
        if s < .05 or t > 900:
            break
    return o + d * t


HOLE_S = ray(HOLE_O + HOLE_D * 200, -HOLE_D)
print("hole at", HOLE_S.round(1))

# 面の流れ。面はこの線に沿って長くなる
FLOW = [
    [(36, 60, 268), (50, 92, 225), (60, 98, 180), (40, 100, 130), (54, 100, 90), WRI, BAL],
    [(-110, 50, 225), (-95, 85, 180), (-86, 86, 130), (-110, 84, 100), HOC, BAH],
    [(-190, 50, 190), (-150, 80, 140), HOC],
    [(130, 50, 250), (70, 40, 280), (0, 40, 270), (-80, 50, 240), (-170, 40, 215)],
    [(20, 76, 170), (-60, 66, 170), (-120, 60, 170)],
    [(150, 50, 215), (90, 66, 215)],
    [(130, 40, 130), (60, 50, 105), (-60, 50, 115)],
    [H3(-10, 30, 30), H3(50, 28, 26), H3(130, 15, 12)],
    [H3(10, 42, -10), H3(70, 36, -10), H3(130, 20, -12)],
]
FLOW += [[V(*p) * V(1, -1, 1) for p in l] for l in FLOW]


def facet_size(C):
    """場所ごとの面の大きさ（cm）"""
    s = np.full(len(C), 20.5)
    A = C * V(1, 0, 1) + np.abs(C) * V(0, 1, 0)

    def spot(c, r, v):
        w = np.exp(-(((A - V(*c)) / r) ** 2).sum(1))
        s[:] = s * (1 - w) + v * w
    spot((60, 90, 200), (50, 40, 50), 27)        # 肩
    spot((-110, 80, 180), (50, 40, 50), 27)      # もも
    for c, r, v in ((ELB, 30, 17), (WRI, 30, 14), (BAL, 26, 12), (KNE, 28, 17), (HOC, 26, 13), (BAH, 26, 11)):
        spot(c, r, v)
    q = A - HO
    hs, ht = q @ HF, q @ HU
    s = np.where((hs > -22) & (ht < 60), np.minimum(s, np.interp(hs, [-22, 15, 90, 130, 150], [20, 15, 12.5, 9.5, 8])), s)
    s = np.minimum(s, 6.5 + .55 * np.maximum(0, np.linalg.norm(A - EYE_C, axis=1) - 9))
    s = np.minimum(s, 10 + .22 * np.maximum(0, np.linalg.norm(C - HOLE_S, axis=1) - 30))
    return np.where((C[:, 2] < 125) & (A[:, 1] < 40) & (C[:, 0] < 90), 27, s)          # 腹の下は粗く


AXIS = None                                            # 三角形ごとの、体の流れの向き
LONG = .22
TRI = None


def seg_dist(P, a, b):
    d = b - a
    t = np.clip((P - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * d, axis=1)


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
    return out, [[ids[v] for v in l] for l in polys.values()], list(v2f), size_v[list(v2f)]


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


def spline(A, t):
    A = np.array(A, float)
    i = min(int(t), len(A) - 2)
    f = t - i
    a, b, c, d = A[max(i - 1, 0)], A[i], A[i + 1], A[min(i + 2, len(A) - 1)]
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)


def closed(X, polys):
    """向きが裏返っていたら直す"""
    vol = sum(X[l[0]] @ np.cross(X[l[i]], X[l[i + 1]]) for l in polys for i in range(1, len(l) - 1))
    return X, ([l[::-1] for l in polys] if vol < 0 else polys)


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

OUT = Out()

# ---------------------------------------------------------------- 灰。穴から、岩の面が白く乾いて広がる
ASH_VEINS = [  # 穴から伸びる筋 (点の並び, 太さ)
    ([HOLE_S, (150, 62, 182), H3(18, 44, 2), H3(40, 40, 20)], 17),
    ([HOLE_S, (88, 90, 176), (62, 98, 206), (46, 84, 240)], 15),
    ([HOLE_S, (84, 84, 120), (50, 100, 104), (58, 104, 70)], 13),
    ([HOLE_S, (128, 20, 112), (110, -30, 118)], 17),
]


def ash_at(p):
    d = np.linalg.norm(p - HOLE_S)
    g = 1.18 - (d - HOLE_R) / 36
    for l, w in ASH_VEINS:
        l = [V(*q) for q in l]
        tot = 0
        for a, b in zip(l, l[1:]):
            t = float(np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1))
            e = np.linalg.norm(p - a - (b - a) * t)
            far = (tot + t) / (len(l) - 1)
            g = max(g, (1.05 - .75 * far) * (1.25 - e / w))
            tot += 1
    return g


CLEAN = False                                               # 真の間は灰を付けない（目のまわり）


def look_at(P, mat=ROCK):
    """面ごとの (R, G, 材質)"""
    r = rng.random() * .9
    if mat not in (ROCK, TUSK):
        return r, (1.0 if mat == ASH else 0.0), mat
    g = float(np.clip(ash_at(P.mean(0)) + rng.normal() * .17, 0, 1)) * (not CLEAN)
    if np.linalg.norm(P.mean(0) - HOLE_S) > 66:                     # 穴から遠い所は、まだらに白むだけ
        g = min(g, .47)
    return r, g, (ASH if g > .60 and mat == ROCK else mat)


def chamfer(X, polys, W, width, mats=None, glow=None, look=None):
    """面を少し縮め、間を細い面取りで埋める。
    glow: {(a,b) a<b: (a での半分の幅, b での半分の幅, a の深さ 0〜1, b の深さ)}。その辺は V 字の溝に彫る"""
    glow = glow or {}
    K = lambda a, b: (min(a, b), max(a, b))

    def ew(a, b):
        g = glow.get(K(a, b))
        return width if g is None else (g[0] if a < b else g[1])
    vb, vw, vn = {}, {}, {}
    for (a, b), g in glow.items():
        for v, w_, b_ in ((a, g[0], g[2]), (b, g[1], g[3])):
            vb[v], vw[v] = max(vb.get(v, 0), b_), max(vw.get(v, 0), w_)
    for l in polys:
        if any(v in vb for v in l):
            n = newell(X[l])
            for v in l:
                vn[v] = vn.get(v, 0) + n
    deep = {v: OUT.vert(X[v] - norm(vn[v]) * (vw[v] * 1.9 + .3), W[v]) for v in vb}
    edge, start, vl = {}, {}, {}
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
            o = np.cross(n, e2) * (w1 + w2) / 2 if abs(s) < .2 else (e2 * w1 + e1 * w2) / s
            L = np.linalg.norm(o)
            m = min(2.6 * max(w1, w2), .34 * min(l1, l2))
            ids.append(OUT.vert(v + o * min(1, m / (L + 1e-9)), W[l[i]]))
        r, g, mat = look[fi] if look else look_at(P, mats[fi] if mats else ROCK)
        OUT.face(ids, mat, n, [(r, g, vb.get(v, 0) * .3, 1) for v in l])
        for i in range(k):
            a, b = l[i], l[(i + 1) % k]
            edge[(a, b)] = (ids[i], ids[(i + 1) % k], n, mat, g)
            vl[ids[i]] = (mat, g)
            start[(a, b)] = (ids[i], l[i - 1])
    pt = lambda ids: newell(np.array([OUT.v[i] for i in ids]))
    top = lambda a, b, n, n2, r: 1 if np.cross(n, X[b] - X[a]) @ n2 < -.16 * np.linalg.norm(X[b] - X[a]) else r        # 出っ張った角だけ、欠けて明るい
    for (a, b), (i, j, n, mat, g1) in edge.items():
        if a < b and (b, a) in edge:
            i2, j2, n2, m2, g2 = edge[(b, a)]
            g = glow.get((a, b))
            gm = (g1 + g2) / 2
            if g is None:
                OUT.face([j, i, j2, i2], min(mat, m2), norm(n + n2), [(top(a, b, n, n2, .4), gm, 0, 1)] * 4)
            else:
                fa, fb = deep[a], deep[b]
                ca, cb = g[2], g[3]
                for f, c in (([j, i, fa, fb], (cb * .4, ca * .4, ca, cb)), ([fb, fa, j2, i2], (cb, ca, ca * .4, cb * .4))):
                    OUT.face(f, min(mat, m2), pt(f), [(.3, gm, x, 1) for x in c])
    done = set()
    for (a, b) in start:                                    # 角の小さな面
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
            mt, gg = min(vl[i][0] for i in ring), float(np.mean([vl[i][1] for i in ring]))
            if a in deep:
                for k in range(len(ring)):
                    if K(a, nxt[k]) not in glow:
                        f = [ring[k], ring[(k + 1) % len(ring)], deep[a]]
                        OUT.face(f, mt, pt(f), [(.5, gg, vb[a] * x, 1) for x in (.3, .3, 1)])
            elif len(ring) >= 3:
                OUT.face(ring, mt, pt(ring), [(.5, gg, 0, 1)] * len(ring))


def piece(X, polys, w, width=.6, mat=ROCK, m=1, mats=None):
    """離れた石。w は骨の重み（dict）か、点から重みを返す関数。m=-1 で右へ写す"""
    X = np.array(X, float)
    W = [w(p) for p in X] if callable(w) else [w] * len(X)
    if m < 0:
        X, polys = X * V(1, -1, 1), [l[::-1] for l in polys]
        W = [{(k[:-2] + "_r" if k.endswith("_l") else k): v for k, v in x.items()} for x in W]
    chamfer(X, polys, W, width, mats or [mat] * len(polys))


def stone(planes, size=200, weld=1.0):
    """平面 [(外向きの法線, 距離)] で立方体を切り出した石"""
    b = bmesh.new()
    bmesh.ops.create_cube(b, size=size * 2)
    for n, d in planes:
        n = norm(V(*n))
        bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], dist=1e-4, plane_co=tuple(n * d), plane_no=tuple(n), clear_outer=True)
        e = [x for x in b.edges if x.is_boundary]
        if e:
            bmesh.ops.edgeloop_fill(b, edges=e)
    bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=weld)
    bmesh.ops.dissolve_degenerate(b, dist=weld * .5, edges=b.edges[:])
    b.verts.index_update()
    X = np.array([v.co for v in b.verts], float)
    P = [[v.index for v in f.verts] for f in b.faces]
    b.free()
    return closed(X, P)


def basis(z, x=(1, 0, 0)):
    z = norm(V(*z))
    y = norm(np.cross(z, V(*x)))
    return np.stack([np.cross(y, z), y, z], 1)              # 列が 局所 x, y, z


def weights_at(P):
    """左の骨だけの距離から重みを出し、右側の点は右の骨へ移す。まん中は両方を混ぜる"""
    Q = np.abs(P * V(0, 1, 0)) + P * V(1, 0, 1)
    names = sorted({p[0] for p in PRIMS})
    D = np.full((len(P), len(names)), 1e9)
    for b, a, _ in PRIMS:
        i = names.index(b)
        D[:, i] = np.minimum(D[:, i], sd(a, Q))
    D -= D.min(1)[:, None]
    W = np.exp(-(D / 10) ** 1.5)
    W /= W.sum(1)[:, None]
    full = list(BONES)
    O = np.zeros((len(P), len(full)))
    left = np.clip(P[:, 1] / 16 + .5, 0, 1)
    for i, n in enumerate(names):
        if n.endswith("_l"):
            O[:, full.index(n)] += W[:, i] * left
            O[:, full.index(n[:-2] + "_r")] += W[:, i] * (1 - left)
        else:
            O[:, full.index(n)] += W[:, i]
    return full, O


def to_dicts(names, W):
    out = []
    for row in W:
        o = [i for i in np.argsort(-row)[:4] if row[i] > .02]
        s = sum(row[i] for i in o)
        out.append({names[i]: float(row[i] / s) for i in o})
    return out


def body_w(p):
    return to_dicts(*weights_at(np.array(p, float)[None]))[0]


def boulder(c, n, t, r, w=None, mat=ROCK, k=15, lo=.80, width=.7):
    """体に埋まった岩。n: 外向き、t: 長い向き、r: (長さ, 幅, 厚み) の半分"""
    c, B = V(*c), basis(n, t)
    R = V(*r)
    pl = []
    for i in range(k):
        z = 1 - 2 * (i + .5) / k
        a = i * 2.39996 + rng.uniform(-.35, .35)
        q = norm(V(math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z) + rng.normal(0, .13, 3))
        nn = norm(q / R)
        pl.append((nn, np.linalg.norm(nn * R) * rng.uniform(lo, 1)))
    X, P = stone(pl, max(r) * 1.5)
    piece(c + X @ B.T, P, w or body_w(c), width, mat)


def crag(p, h, rx, ry, lean=-.25, up=(0, 0, 1), w=None, sides=6, mat=ROCK, width=.8, sink=.35, tip=(.72, .92), slope=(.62, 1.35), cliff=2.8, cut=()):
    """岩山。とがった頂から、面が折れながら下りる"""
    pl = []
    a0 = rng.uniform(0, 2)
    for i in range(sides):
        a = a0 + 2 * math.pi * (i + rng.uniform(-.25, .25)) / sides
        c, s = math.cos(a), math.sin(a)
        r = 1 / math.hypot(c / rx, s / ry)
        for g, top, d in ((1.0, rng.uniform(*slope), rng.uniform(.80, 1.08)), (1.0, cliff * rng.uniform(.8, 1.2), rng.uniform(.66, .90) if cliff > 2 else rng.uniform(.74, 1.04))):     # 上はゆるく、下は切り立つ
            n = norm(V(c * h * top, s * h * top, r * g))
            pl.append((n, n @ V(c * r * d, s * r * d, 0)))
        if sink > .8:                                                  # 大きな山は、下をすぼめて体に埋める
            n = norm(V(c, s, -.30))
            pl.append((n, n @ V(c * r * .96, s * r * .96, 0)))
        if rng.random() < .7:                                          # 稜線の欠け
            a = a0 + 2 * math.pi * (i + .5) / sides
            c, s = math.cos(a), math.sin(a)
            r = 1 / math.hypot(c / rx, s / ry)
            n = norm(V(c * h, s * h, r * rng.uniform(.55, 1.1)))
            pl.append((n, n @ V(c * r, s * r, 0) * rng.uniform(.88, .98)))
    for _ in range(2):                                                 # 折れた頂。斜めの割れ口が二つ
        q = rng.uniform(0, 2 * math.pi)
        pl.append((norm(V(math.cos(q) * rng.uniform(.3, 1.0), math.sin(q) * rng.uniform(.3, 1.0), 1)), h * rng.uniform(*tip)))
    pl += [(norm(V(*n)), norm(V(*n)) @ V(*q)) for n, q in cut]           # 大きく欠けた割れ口 (向き, 通る点)
    pl.append(((0, 0, -1), h * sink))
    X, P = stone(pl, max(h, rx, ry) * 2, 1.2)
    X[:, 0] += lean * np.maximum(X[:, 2], 0)
    piece(V(*p) + X @ basis(up).T, P, w or body_w(V(*p)), width, mat)


# ---------------------------------------------------------------- 体の面
X, T = surface(f_body, (-225, -160, 0), (404, 160, 336), 2.8)
X = smooth_values(X, T, 1, .4)
clock(f"dense tris {len(T)}")
names, W = weights_at(X)
W = smooth_values(W, T, 7, .6)
TC, TN = X[T].mean(1), np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
AXIS = flow_field(TC, TN / (np.linalg.norm(TN, axis=1)[:, None] + 1e-12))
PX, polys, src, SZ = polygonize(X, T)
PW = to_dicts(names, W[src])
polys = split_facets(PX, polys, SZ)
PX, polys, PW = fans(PX, polys, PW, amin=330, p=.45, lift=.05)
clock(f"body facets {len(polys)}")

# ひび: 面の境目をたどる。決まった道すじと、あちこちの短いひび
ADJ = {}
for l in polys:
    for a, b in zip(l, l[1:] + l[:1]):
        L = np.linalg.norm(PX[a] - PX[b])
        ADJ.setdefault(a, {})[b] = L
        ADJ.setdefault(b, {})[a] = L


def route(a, goal):
    """辺をたどる、いちばん近い道"""
    b = int(np.argmin(((PX - V(*goal)) ** 2).sum(1)))
    best, prev, heap = {a: 0}, {}, [(0, a)]
    while heap:
        d, v = heapq.heappop(heap)
        if v == b:
            break
        if d > best[v]:
            continue
        for o, L in ADJ.get(v, {}).items():
            if d + L < best.get(o, 1e9):
                best[o], prev[o] = d + L, v
                heapq.heappush(heap, (d + L, o))
    p = [b]
    while p[-1] in prev:
        p.append(prev[p[-1]])
    return p[::-1]


glow = {}


def crack(pts, w0, w1, both=True):
    for m in ((1, -1) if both else (1,)):
        q = [SW(V(*p) + rng.normal(0, 3, 3), m) for p in pts]
        path = [int(np.argmin(((PX - q[0]) ** 2).sum(1)))]
        for p in q[1:]:
            path += route(path[-1], p)[1:]
        n = len(path) - 1
        for i in range(n):
            a, b = path[i], path[i + 1]
            f = lambda t: (w0 + (w1 - w0) * t, 1 - .45 * t)
            (wa, ba), (wb, bb) = f(i / n), f((i + 1) / n)
            if a > b:
                a, b, wa, wb, ba, bb = b, a, wb, wa, bb, ba
            o = glow.get((a, b), (0, 0, 0, 0))
            glow[(a, b)] = tuple(max(x, y) for x, y in zip(o, (wa, wb, ba, bb)))


crack([(28, 62, 268), (2, 84, 225), (0, 82, 180), (8, 80, 135)], 2.0, .8)                     # 肩の後ろ
crack([(98, 62, 250), (110, 76, 205), (100, 84, 178)], 1.8, .7)                               # 肩の前
crack([(-58, 58, 228), (-62, 76, 190), (-56, 74, 150)], 1.8, .7)                              # ももの前
crack([(-160, 48, 212), (-142, 78, 170), (-134, 82, 130), (-120, 84, 105)], 1.6, .6)
crack([(70, 98, 215), (82, 104, 175), (62, 108, 138), (64, 104, 92)], 1.5, .5)
crack([(-100, 84, 200), (-88, 90, 160), (-96, 86, 126)], 1.3, .5)
crack([(8, 82, 180), (-28, 74, 172), (-58, 74, 176)], 1.2, .6)
crack([H3(-6, 36, 20), H3(10, 42, 2), H3(18, 42, -20)], 1.5, .6)                              # 首と頭の境目
crack([H3(66, 10, 30), H3(100, 12, 22), H3(118, 18, 4)], 1.0, .5)
crack([H3(64, 32, 2), H3(88, 32, -2), H3(112, 24, -6)], 1.0, .5)
for a in range(5):                                                                            # 穴から走る
    q = HOLE_S + (HU1 * math.cos(a * 1.257 + .5) + HU2 * math.sin(a * 1.257 + .5)) * 36
    crack([q, HOLE_S + (q - HOLE_S) * rng.uniform(1.8, 2.4)], 1.8, .5, False)
for v in rng.choice(len(PX), 46):
    if PX[v][2] > 30 and v in ADJ:
        d = norm(rng.normal(0, 1, 3)) * rng.uniform(22, 48)
        crack([PX[v], PX[v] + d], rng.uniform(.7, 1.3), .4, False)
LOOK = [look_at(PX[l]) for l in polys]
chamfer(PX, polys, PW, .38, glow=glow, look=LOOK)
clock(f"cracks {len(glow)}")


# ---------------------------------------------------------------- 背の岩山と、埋まった岩
def on_back(x, y=0):
    return ray((x, y, 420), (0, 0, -1))


for x, y, h, rx, ry, lean in (
        # 肩から生える、割れた峰の群れ。いちばん高い峰に、高さの違う峰が寄り添う
        (30, -4, 92, 60, 46, -.20), (-6, 20, 54, 50, 36, -.32), (66, 20, 54, 44, 34, -.16), (2, -34, 48, 46, 32, -.3), (64, -30, 42, 40, 30, -.18), (-38, -6, 44, 46, 34, -.40),
        (34, 48, 32, 28, 20, -.25), (26, -56, 30, 27, 20, -.25),
        (96, 6, 30, 27, 23, -.25), (92, -28, 22, 22, 18, -.2), (-62, 4, 30, 32, 24, -.4), (-100, -10, 20, 25, 19, -.4), (-112, 14, 16, 22, 17, -.35), (-152, 0, 15, 21, 17, -.35)):
    p = on_back(x, y)
    crag(p - V(0, 0, 5), h, rx, ry, lean, up=(0, y * .008, 1), tip=(.66, .88), slope=(.70, 1.25), cliff=2.2, sink=.9 if h < 90 else .6,
         cut=() if h < 90 else [((-.42, .30, .86), (0, 0, 46)), ((.90, -.30, .30), (27, 0, 40))])     # 主峰は、先が斜めに欠けている
for s, y, h, rx, ry in ((2, 0, 27, 20, 17), (-4, 22, 20, 15, 13), (-2, -23, 18, 15, 13), (30, 2, 15, 15, 12)):        # 頭の上
    p = ray(H3(s, y, 90), -HU)
    crag(p - HU * 3, h, rx, ry, -.55, up=HU + V(0, y * .012, 0), w={"head": 1.0}, sides=5)
k_rock = len(OUT.f)
SIDE = lambda x, z, y=170: ray((x, y, z), (0, -np.sign(y), 0))
for m in (1, -1):
    for x, z, r, t, sink in ((34, 232, (42, 30, 17), (-.5, 0, .8), 7), (70, 188, (36, 25, 14), (.2, 0, -1), 6), (18, 180, (32, 22, 13), (-.1, 0, 1), 6),
                             (46, 116, (30, 19, 12), (.15, 0, -1), 6), (-106, 192, (46, 32, 16), (.3, 0, -1), 8), (-86, 142, (34, 20, 12), (.1, 0, -1), 6),
                             (-34, 200, (38, 22, 12), (1, 0, .1), 7)):
        p = SIDE(x + rng.uniform(-4, 4), z + rng.uniform(-4, 4), 170 * m)
        if base(p[None])[0] > 1:                                        # 体に当たらなかった
            continue
        e = 3.0
        gx, gz = [(base((p + d * e)[None])[0] - base((p - d * e)[None])[0]) for d in (V(1, 0, 0), V(0, 0, 1))]
        gy = base((p + V(0, e, 0))[None])[0] - base((p - V(0, e, 0))[None])[0]
        n = norm(V(gx, gy, gz))
        if m > 0 and np.linalg.norm(p - HOLE_S) < HOLE_R + r[0] + 2:
            continue
        boulder(p - n * sink, n, t, r, lo=.86)
    k_side = len(OUT.f)
    # ひじと、かかとの、とがった岩
    crag(SW(V(0, 96, 124), m), 48, 23, 20, 0, up=SW(V(-.8, .12, .75), m), w={f"lowerarm_{'l' if m > 0 else 'r'}": .7, f"upperarm_{'l' if m > 0 else 'r'}": .3}, sides=5)
    crag(SW(V(-160, 66, 74), m), 20, 11, 10, 0, up=SW(V(-1, 0, .55), m), w={f"foot_{'l' if m > 0 else 'r'}": 1.0}, sides=5)
clock("crags")

# ---------------------------------------------------------------- 顔
HD = {"head": 1.0}
for m in (1, -1):
    BROW, LID = ({f"{k}_{'l' if m > 0 else 'r'}": 1.0} for k in ("brow", "lid"))
    # 眉の岩。目にかぶさり、目じりへ向かって下がる
    CLEAN = True
    boulder(SW(EYE_C + HU * 8.6 - HF * 2 + V(0, 2.5, 0), m), SW(HU + V(0, .9, 0), m), SW(HF + HU * .95 - V(0, .2, 0), m), (14, 6, 2.8), LID, k=12, lo=.9, width=.4)   # 目じりへ下がる、重いまぶた
    boulder(SW(EYE_C - HU * 10.5 + V(0, 1.0, 0), m), SW(V(0, 1, 0) - HU * .5, m), SW(HF + HU * .25, m), (15, 5, 3.2), HD, k=12, lo=.9, width=.4)   # 目の下のたるみ
    a, b = H3(20, 41, 19), H3(62, 24, 43)                                                           # 眉は、目がしらの側が上がる。悲しさが残る
    boulder(SW((a + b) / 2, m), SW(HU + V(0, .40, 0), m), SW(b - a, m), (33, 13, 9.5), BROW, k=14, lo=.86, width=.6)
    a, b = H3(12, 43, -5), H3(66, 34, -6)
    boulder(SW((a + b) / 2, m), SW(V(0, 1, 0) + HU * .25, m), SW(b - a, m), (28, 11, 7), HD, k=13, width=.55)      # 目の下の骨
    CLEAN = False
    # 目。黒く、つやがある
    n, c = 14, SW(EYE_C, m)
    f = norm(SW(V(0, 1, 0) + HF * .45, m))
    B = basis(f, HU)
    rows = []
    for i in range(6):
        al = math.radians(4 + 17 * i)
        rows.append([c + B @ (V(math.sin(al) * math.cos(2 * math.pi * j / n), math.sin(al) * math.sin(2 * math.pi * j / n), math.cos(al)) * EYE_R) for j in range(n)])
    ids = [[OUT.vert(p, HD) for p in r] for r in rows]
    nn = lambda p: norm(p - c)
    OUT.face(ids[0], EYE, [nn(p) for p in rows[0]], [(0, 0, 0, 1)] * n, True)
    for i in range(5):
        for j in range(n):
            j2 = (j + 1) % n
            OUT.face([ids[i][j], ids[i + 1][j], ids[i + 1][j2], ids[i][j2]], EYE, [nn(rows[i][j]), nn(rows[i + 1][j]), nn(rows[i + 1][j2]), nn(rows[i][j2])], [(i / 5, 0, 0, 1)] * 4, True)
    # 鼻の穴の底
    o, B = SW(NOSTRIL[0], m), basis(SW(NOSTRIL[1], m))
    k = [OUT.vert(o + B @ V(12 * math.cos(2 * math.pi * j / 10), 12 * math.sin(2 * math.pi * j / 10), -8.5), {"snout": 1.0}) for j in range(10)]
    OUT.face(k, HOLE, B[:, 2], [(0, 0, 1, 1)] * 10)
    # 耳。前がくぼんだ、欠けた石の板
    root, tip = H3(-6, 33, 27), H3(-30, 56, 60)
    d = tip - root
    side = norm(np.cross(d, V(.55, .25, .8)))
    fr = norm(np.cross(side, d))
    fr = fr if fr @ V(1, .4, 0) > 0 else -fr
    X_, P_ = [], []
    for u, wd in ((-.15, 10), (.12, 17), (.42, 19), (.74, 12)):
        o = root + d * u - fr * 7 * math.sin(math.pi * max(u, 0)) * .6
        for a_, b_ in ((-1, 3.5), (0, -6.5), (1, 3.5), (.45, 1.6), (0, -1.5), (-.45, 1.6)):
            X_.append(o + side * wd * a_ * rng.uniform(.9, 1.1) + fr * b_ + norm(d) * rng.uniform(-1.5, 1.5))
    for i in range(3):
        for j in range(6):
            a_, b_ = i * 6 + j, i * 6 + (j + 1) % 6
            P_ += [[a_, b_, b_ + 6], [a_, b_ + 6, a_ + 6]]
    X_.append(tip)
    P_ += [[18 + j, 18 + (j + 1) % 6, 24] for j in range(6)] + [list(range(6))[::-1]]
    X_, P_ = closed(np.array(X_), P_)
    piece(X_, P_, {"ear_l": 1.0}, .45, m=m)
# 下あご
X_, P_, _ = frame_sweep([H3(14, 0, -27), H3(44, 0, -32), H3(70, 0, -35), H3(93, 0, -31), H3(107, 0, -27)], [(33, 18), (36, 20), (29, 17), (24, 14), (20, 10)], 8, H3(114, 0, -24), up=HU, jit=.06, jag=2)
piece(X_, P_, {"jaw": 1.0}, .6)
clock("face")


# ---------------------------------------------------------------- 牙。六角の石柱を、横に割れた塊で積む
def tusk(m):
    w = {f"tusk_{'l' if m > 0 else 'r'}": 1.0}
    P = [V(*p) for p in TUSK_P]
    L = TLEN[m]
    cuts = [0, .28, .40, .74, 1.0] if m > 0 else [0, .36, .66, 1.0]
    side = rng.uniform(.93, 1.05, 6)                                # 柱の面の出入り。割れた塊どうしでそろえる
    seam = None
    P += [P[TB] + TUSK_D[m] * L * c for c in cuts[1:]]
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        d = norm(b - a)
        d0 = norm(a - P[i - 1]) if i else d
        d1 = norm(P[i + 2] - b) if i + 2 < len(P) else d
        c = (a + b) / 2
        up = V(-1, 0, 1)
        B = basis(d, up)
        t = i / (len(P) - 2)
        r = np.interp(t, [0, .2, .45, 1], [19, 22.5, 22.5, 18.5])
        pl = []
        for j in range(6):
            q = math.pi * j / 3 + .26
            n = B @ V(math.cos(q), math.sin(q), rng.uniform(-.02, .02))
            pl.append((n, r * side[j] * rng.uniform(.975, 1.02)))
        jit = lambda s: B[:, 0] * rng.normal(0, s) + B[:, 1] * rng.normal(0, s)
        last = i == len(P) - 2
        nb, nt = -norm(d0 + d), norm(d1 + d)
        nb = nb if seam is None else -seam                            # となりの塊と同じ、斜めの割れ口
        nt = norm(nt + jit(.11)) if not last else norm(d + B[:, 0] * (.30 if m > 0 else -.5) + B[:, 1] * .22)
        seam = nt
        pl += [(nb, nb @ (a - c) + (2.5 if i else -.1)), (nt, nt @ (b - c) - .1)]
        for _ in range(3 if not last else 6):                          # 角の欠け
            q = math.pi * (rng.integers(6) + .5) / 3 + .26 + rng.normal(0, .15)
            e = rng.choice([-1, 1]) if not last else 1
            n = norm(B @ V(math.cos(q), math.sin(q), e * rng.uniform(.5, 1.1)))
            crn = B @ V(math.cos(q) * r * 1.13, math.sin(q) * r * 1.13, 0) + d * e * np.linalg.norm(b - a) / 2
            pl.append((n, n @ crn - rng.uniform(2.5, 6.5) * (1.3 if last else 1)))
        X, Q = stone(pl, np.linalg.norm(b - a) + 30, .8)
        X = X + c + (jit(.4) if 2 <= i else 0)
        piece(SWX(X, m), Q if m > 0 else [l[::-1] for l in Q], w, .7, TUSK)


SWX = lambda X, m: X * V(1, m, 1)
for m in (1, -1):
    tusk(m)
    s = "l" if m > 0 else "r"
    for a in range(7):                                                # 根元を抱く岩
        q = 2 * math.pi * a / 7 + .3
        d = norm(TUSK_P[1] - TUSK_P[0])
        B = basis(d, (0, 0, 1))
        o = B @ V(math.cos(q), math.sin(q), 0)
        boulder(SWX(TUSK_P[0] + (TUSK_P[1] - TUSK_P[0]) * .5 + o * 21, m), SWX(o + d * .25, m), SWX(d, m), (14, 11, 6), HD, k=12, width=.5)


# ---------------------------------------------------------------- ひづめ
def hooves(ball, b, k, m, yaw):
    for e in (1, -1):
        w = 17.5
        pl = [((0, 0, -1), 0)]                                          # 面は、向きと、通る点で決める
        for n, q in (((1, 0, .42), (33, 0, 3)), ((.42, 0, 1), (0, 0, 30)), ((-1, 0, .1), (-24, 0, 0)), ((0, e, .10), (0, e * 17, 3)), ((0, -e, .10), (0, -e * 16.6, 3)),
                     ((.8, e * .8, .34), (24, e * 10, 2)), ((.9, -e * .55, .34), (28, -e * 9, 2)), ((.15, e * .8, .8), (0, e * 12, 25)), ((1, e * .2, 1), (24, 0, 19)), ((1, 0, -.9), (31, 0, 1))):
            n = norm(V(*n) + np.append(rng.normal(0, .035, 2), 0))
            pl.append((n, n @ V(*q) * k))
        w *= k
        X, P = stone(pl, 80, 1.0)
        a = yaw + e * .09
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        X = X @ R.T + R @ V(0, e * (w + .7), 0) + ball * V(1, 1, 0)
        piece(SWX(X, m), P if m > 0 else [q[::-1] for q in P], {b: 1.0}, .9)
        crag(SWX(ball + V(-25 * k, e * 13 * k, 12), m), 13 * k, 7.5 * k, 7 * k, 0, up=V(-.75, e * m * .25, -.55), w={b.replace("hoof", "hand").replace("toes", "foot"): 1.0}, sides=5, width=.5)   # 後ろの小さいひづめ



for m, s in ((1, "l"), (-1, "r")):
    hooves(BAL, f"hoof_{s}", 1.42, m, .10)
    hooves(BAH, f"toes_{s}", 1.0, m, .08)

# 尾。節の多い石の鞭と、先のとがった石
TP = [BONES[f"tail_0{i+1}"][0] for i in range(4)] + [BONES["tail_04"][1]]
for i in range(4):
    a, b = TP[i], TP[i + 1]
    r = (9, 7.2, 5.8, 5.6)[i]
    X_, P_, _ = frame_sweep([a - (b - a) * .18, a + (b - a) * .3, b - (b - a) * .1], [(r * .85, r * .85), (r, r), (r * .7, r * .7)], 5, b + (b - a) * (.12 if i < 3 else .6), up=(0, 1, 0), jit=.10, jag=1)
    piece(X_, P_, {f"tail_0{i+1}": 1.0}, .45)
clock("tusks, hooves")

# ---------------------------------------------------------------- 胸の穴。正円の黒い穴と、ふちで乾いてはがれる岩
CH = body_w(HOLE_S)
N = 40
ring = lambda a, r: HU1 * math.cos(a) * r + HU2 * math.sin(a) * r


def skin(q):
    p = ray(q + HOLE_S + HOLE_D * 90, -HOLE_D)
    s = (p - HOLE_S) @ HOLE_D
    return p if s > -24 else p - HOLE_D * (s + 24)


ang = [2 * math.pi * i / N for i in range(N)]
lip = [skin(ring(a, HOLE_R)) for a in ang]
outer = [skin(ring(a, HOLE_R + 3 + rng.uniform(2, 8))) + HOLE_D * .5 for a in ang]
deepz = (HOLE_S - HOLE_D * 72) @ HOLE_D
SINK = []                                                   # Healed で岩の下へ沈める物 (頂点の始め, 終わり, 縮めるか)
k0 = len(OUT.v)
lv = [OUT.vert(p + HOLE_D * 1.0, CH) for p in lip]
ov = [OUT.vert(p, CH) for p in outer]
mv = [OUT.vert(p - HOLE_D * rng.uniform(5, 12), CH) for p in lip]
dv = [OUT.vert(p + HOLE_D * (deepz - p @ HOLE_D), CH) for p in lip]
for i in range(N):
    j = (i + 1) % N
    r = rng.random() * .9
    for f, mt, b in (([lv[i], ov[i], ov[j], lv[j]], ASH, (.25, 0, 0, .25)), ([mv[i], lv[i], lv[j], mv[j]], ASH, (1, .25, .25, 1)), ([dv[i], mv[i], mv[j], dv[j]], HOLE, (1,) * 4)):
        P = np.array([OUT.v[x] for x in f])
        n = newell(P)
        want = HOLE_D if mt == ASH and f[0] == lv[i] else -(P.mean(0) - HOLE_S - HOLE_D * ((P.mean(0) - HOLE_S) @ HOLE_D))
        if n @ want < 0:
            f, n, b = f[::-1], -n, b[::-1]
        OUT.face(f, mt, n, [(r, 1, x, 1) for x in b])
OUT.face(dv, HOLE, HOLE_D, [(0, 0, 1, 1)] * N)
SINK.append((k0, len(OUT.v), False))


def flake(P, n, lift, thick, tilt, w, g):
    """岩の面からはがれかけた、うすい板"""
    c = P.mean(0)
    t = norm(P[0] - c)
    Q = c + (P - c) * rng.uniform(.72, .9)
    Q = Q + n * (lift + tilt * ((Q - c) @ t) / (np.linalg.norm(P - c, axis=1).max() + 1e-6))[:, None]
    k = len(Q)
    X = np.vstack([Q, Q - n * thick])
    F = [list(range(k)), list(range(k, 2 * k))[::-1]] + [[i, i + k, (i + 1) % k + k, (i + 1) % k] for i in range(k)]
    X, F = closed(X, F)
    piece(X, F, w, .35, ASH)


n_f = 0
for l, (r, g, mt) in list(zip(polys, LOOK)):
    P = PX[l]
    c = P.mean(0)
    q = c - HOLE_S
    if g > .5 and sum(PW[l[0]].get(b, 0) for b in ("head", "snout", "jaw")) < .4 and np.linalg.norm(q) < 74 and np.linalg.norm(q - HOLE_D * (q @ HOLE_D)) > HOLE_R + 7 and rng.random() < .55:      # 穴の中の壁には付けない
        n = newell(P)
        k0 = len(OUT.v)
        SINK.append((k0, 0, True))
        flake(P, n, rng.uniform(1.8, 3.2), rng.uniform(1.6, 2.6), rng.uniform(.5, 3.5), dict(PW[l[0]]), g)
        SINK[-1] = (k0, len(OUT.v), True)
        n_f += 1
for a in range(26):                                                     # ふちの、崩れかけた小石
    q = rng.uniform(0, 2 * math.pi)
    rr = HOLE_R + abs(rng.normal(0, 9)) + 8.5
    p = skin(ring(q, rr))
    if abs((p - HOLE_S) @ HOLE_D) > 20:                                # 胸の角から外れた所には置かない
        continue
    k0 = len(OUT.v)
    boulder(p + HOLE_D * .5, HOLE_D + norm(ring(q, 1)) * .4, HU1 * math.sin(q) - HU2 * math.cos(q), V(6.5, 4.5, 3) * rng.uniform(.6, 1.35), CH, ASH, k=9, width=.35)
    SINK.append((k0, len(OUT.v), True))
clock(f"hole, flakes {n_f}")


# ---------------------------------------------------------------- こけ。岩山の間の、上を向いた面に積もる
def spike(p, d, L, r, w, mat, R, g=0):
    """三角の葉。草、こけ、花飾りに使う"""
    B = basis(d, (.3, .8, .5))
    a0 = rng.uniform(0, 6)
    v = [OUT.vert(p + B @ V(math.cos(a0 + i * 2.094) * r, math.sin(a0 + i * 2.094) * r, 0), w) for i in range(3)]
    t = OUT.vert(p + norm(d) * L, w)
    for i in range(3):
        f = [v[i], v[(i + 1) % 3], t]
        OUT.face(f, mat, newell(np.array([OUT.v[x] for x in f])), [(R * .6, g, 0, 1), (R * .6, g, 0, 1), (R, g, 0, 1)])


MOSS_BANDS = [  # 背から肩、もも、首へ垂れる帯 (点の並び, 太さ)。左右に出す
    ([(44, 20, 296), (34, 70, 276), (20, 104, 232), (26, 112, 196)], 25),
    ([(92, 20, 280), (100, 62, 258), (106, 84, 222)], 20),
    ([(-6, 20, 286), (-20, 62, 244), (-34, 80, 206)], 20),
    ([(-80, 14, 226), (-94, 56, 212), (-104, 82, 180)], 20),
    ([(-140, 10, 204), (-150, 52, 188), (-152, 72, 160)], 15),
    ([(8, 112, 150), (22, 126, 128)], 15),
    ([(40, 128, 100), (48, 134, 76)], 12),
]


def moss_at(c, n):
    nz = math.sin(c[0] / 17 + 1) * math.sin(c[1] / 13 + .5) + .5 * math.sin(c[0] / 7 + c[1] / 9)
    s = np.exp(-(c[1] / 60) ** 2) * np.interp(c[0], [-205, -150, 60, 112, 138], [0, .8, 1, .9, 0]) * (c[2] > 190) * (.84 + .32 * nz) * np.clip(n[2] * 1.7, 0, 1)
    q = V(c[0], abs(c[1]), c[2])
    for l, w in MOSS_BANDS:
        d = min(seg_dist(q[None], V(*a), V(*b))[0] for a, b in zip(l, l[1:]))
        s = max(s, (1.15 + .25 * nz - .62 * (d / w) ** 2) * np.clip(n[2] * 1.2 + .75, 0, 1))
    return s


blades, pads = 0, 0


def moss(P, w, s, dens=21.0):
    """面 P にこけを厚くのせる。上では立ち、横では垂れる"""
    global blades, pads
    pads += 1
    n, c, k = newell(P), P.mean(0), len(P)
    h = 3 + 4.5 * min(s, 1)
    o = [OUT.vert(c + (p - c) * 1.10 - n * .8, w) for p in P]
    t = OUT.vert(c + n * h * 1.5, w)
    R = .06 + rng.random() * .3
    for a in range(k):
        b = (a + 1) % k
        f = [o[a], o[b], t]
        OUT.face(f, MOSS, newell(np.array([OUT.v[x] for x in f])), [(R * .5, 0, 0, 1), (R * .5, 0, 0, 1), (R, 0, 0, 1)])
    area = sum(np.linalg.norm(np.cross(P[i] - c, P[i - 1] - c)) for i in range(k)) / 2
    for _ in range(min(40, int(area / dens * min(1, s)) + 2)):
        a = rng.integers(k)
        u, v_ = sorted(rng.random(2))
        p = c * (1 - v_) + P[a] * u + P[a - 1] * (v_ - u)
        d = norm(n * .75 + V(-.35, 0, 1.5 * n[2] - .75) + rng.normal(0, .28, 3))
        spike(p + n * h * .5, d, rng.uniform(6, 13), rng.uniform(1.2, 2.3), w, MOSS, rng.uniform(.2, 1))
        blades += 1


for l, (r, g, mt) in zip(polys, LOOK):
    P = PX[l]
    s = moss_at(P.mean(0), newell(P))
    if s > .45 and g < .55:
        moss(P, dict(PW[l[0]]), s)
for i in range(k_rock, k_side):                                          # 埋まった岩の、帯が通る面。岩山の頂の近くは岩のまま
    if OUT.c[i][0][0] >= .95 or len(OUT.f[i]) < 3 or OUT.m[i] != ROCK:
        continue
    P = np.array([OUT.v[j] for j in OUT.f[i]])
    c, n = P.mean(0), newell(P)
    s = moss_at(c, n)
    if s > .62 and n[2] > -.1 and base(c[None])[0] < 15 and np.linalg.norm(np.cross(P[1] - P[0], P[2] - P[0])) > 60:
        moss(P, OUT.w[OUT.f[i][0]], s)
clock(f"moss pads {pads} blades {blades}")


# ---------------------------------------------------------------- 花飾り。村人が牙にかけた、枯れた草と花と木の玉
def strand(pts, ws, r, step, leaf):
    """草を束ねた縄。ws(u) は重み"""
    pts = [V(*p) for p in pts]
    L = sum(np.linalg.norm(b - a) for a, b in zip(pts, pts[1:]))
    n = max(3, int(L / step))
    C = [spline(pts, t) for t in np.linspace(0, len(pts) - 1, n + 1)]
    for i, p in enumerate(C):
        t = norm(C[min(i + 1, n)] - C[max(i - 1, 0)])
        for _ in range(3):
            d = norm(t * .75 + np.cross(t, norm(rng.normal(0, 1, 3))) * 1.0)
            spike(p - d * r * .8, d, leaf * rng.uniform(.7, 1.2), r * rng.uniform(.5, .8), ws(i / n), GARLAND, rng.uniform(.05, .55))


def bead(p, r, h, w):
    X, P, _ = frame_sweep([p + V(0, 0, h * k) for k in (.5, .28, -.15, -.45)], [(r * .5, r * .5), (r * .95, r * .95), (r, r), (r * .45, r * .45)], 7, None, up=(1, 0, 0), jit=.02, split=0)
    k0 = len(OUT.f)
    chamfer(X, P, [w] * len(X), .2, [GARLAND] * len(P))
    for i in range(k0, len(OUT.f)):
        OUT.c[i] = [(.72 + .2 * (c[0] >= 1), 0, 0, 1) for c in OUT.c[i]]


for m, s in ((1, "l"), (-1, "r")):
    tk = {f"tusk_{s}": 1.0}
    o, d = SWX(TUSK_P[TB] + TUSK_D[m] * 4, m), SWX(TUSK_D[m], m)
    B = basis(d, (0, 0, 1))
    strand([o + B @ V(math.cos(a) * 25, math.sin(a) * 25, 2 * math.sin(a * 2)) for a in np.linspace(0, 2 * math.pi, 9)], lambda u: tk, 4.6, 3.6, 11)
    for k, (dx, dy, L, bd) in enumerate(((2, 23, 80, 0), (-4, -21, 50, 1), (-26, 7, 64, 1))):
        top = o + V(dx, dy * m, -17)
        g1, g2 = f"garland_01_{s}", f"garland_02_{s}"
        def ws(u, L=L):
            z = u * L
            a, b = min(1, z / 8), float(np.clip((z - 24) / 16, 0, 1))
            w = {f"tusk_{s}": 1 - a, g1: a * (1 - b), g2: a * b}
            return {x: y for x, y in w.items() if y > .01}
        z0 = 0
        if bd:
            for j, (r, h) in enumerate(((4.4, 7), (6.6, 11), (4.2, 6))):
                bead(top - V(0, 0, 6 + j * 7.5), r, h, ws(.2))
            z0 = 24
        strand([top - V(0, 0, z0), top + V(-1, 1, -(z0 + L) / 2), top + V(1, 0, -L)], lambda u: ws((z0 + u * (L - z0)) / L), 5.8, 4.0, 15)
A_, B_ = TUSK_P[TB] + V(8, -20, -8), SWX(TUSK_P[TB], -1) + V(8, 20, -8)


def ws(u):
    k = math.sin(math.pi * u) ** .7
    w = {("tusk_l" if u < .5 else "tusk_r"): 1 - k, "garland_m": k}
    return {x: y for x, y in w.items() if y > .01}


strand([A_ * (1 - u) + B_ * u - V(0, 0, 84 * math.sin(math.pi * u) ** .62) for u in np.linspace(0, 1, 13)], ws, 5.8, 3.8, 14)
clock("garland")

# ---------------------------------------------------------------- 正気に戻った姿のための岩。ふだんは隠れている。乱数を分け、ほかの形を変えない
RNG0, rng = rng, np.random.default_rng(5)
# 目をおおう、まぶたの続き。ふだんは頭の中にあり、lid の骨を回すと目の前へ下りてくる
CLEAN = True
LID_AXIS = {}
for m, s in ((1, "l"), (-1, "r")):
    c, t = SW(EYE_C, m), norm(SW(HF + HU * .95 - V(0, .2, 0), m))
    f = SW(V(0, 1, 0) + HF * .45, m)
    u1 = norm(f - t * (f @ t))
    q = SW(HU * 8.6 - HF * 2 + V(0, 2.5, 0), m)
    u2 = norm(np.cross(t, u1))
    u2 = u2 if u2 @ q > 0 else -u2
    a0 = math.atan2(q @ u2, q @ u1) - math.radians(18)
    LID_AXIS[s] = (t, np.cross(u1, u2) @ t)
    print("lid", s, round(math.degrees(a0)), t.round(3))
    na, nb = 6, 5
    at = lambda i, j, r: c + r * ((u1 * math.cos(a0 + math.radians(140) * i / na) + u2 * math.sin(a0 + math.radians(140) * i / na)) * math.sin(math.radians(12 + 156 * j / nb)) + t * math.cos(math.radians(12 + 156 * j / nb)))
    G_ = [[OUT.vert(at(i, j, 10.9 + (.9 if i % 2 == 0 else 0) + rng.uniform(-.15, .25)), {f"lid_{s}": 1.0}) for j in range(nb + 1)] for i in range(na + 1)]
    E_ = [OUT.vert(at(-.06, j, 9.75), {f"lid_{s}": 1.0}) for j in range(nb + 1)]
    for i in range(-1, na):
        for j in range(nb):
            l = [G_[i][j], G_[i + 1][j], G_[i + 1][j + 1], G_[i][j + 1]] if i >= 0 else [E_[j], G_[0][j], G_[0][j + 1], E_[j + 1]]
            P = np.array([OUT.v[x] for x in l])
            n = newell(P)
            if n @ (P.mean(0) - c) < 0:
                l, n = l[::-1], -n
            r = rng.random() * .9
            OUT.face(l, ROCK, n, [(1.0 if i < 0 else r, 0, 0, 1)] * 4)
CLEAN = False
# 胸の穴をふさぐ岩。穴より広い範囲を、胸と同じ大きさの面でおおう。まん中に、治った傷あとの割れ目が1本
PATCH0 = len(OUT.v)
HEAL_PTS = [(-10, 36, 6), (5, 20, 8), (-7, 7, 8), (8, -9, 8), (-4, -27, 7),                    # 0-4 割れ目
            (24, 41, 4), (38, 21, 7), (29, 3, 9), (39, -15, 5), (21, -38, 6),                # 5-9 右の内側
            (-22, -31, 11), (-38, -14, 16), (-25, 5, 10), (-31, 27, 8),                         # 10-13 左の内側
            (-15, 60, -6), (26, 66, -2), (57, 36, -7), (63, -6, -7), (47, -44, -6), (6, -60, -6), (-40, -54, 0), (-63, -20, 9), (-54, 32, -6)]      # 14-22 外側。まわりの岩へもぐる
HEAL_POLY = [[0, 13, 12, 2, 1], [2, 12, 11, 10, 4, 3], [5, 0, 1, 2, 3, 7, 6], [7, 3, 4, 9, 8],
             [0, 14, 22, 13], [5, 15, 14, 0], [6, 16, 15, 5], [7, 17, 16, 6], [8, 18, 17, 7], [9, 19, 18, 8], [10, 20, 19, 9, 4], [11, 21, 20, 10], [13, 22, 21, 11, 12]]
HX = np.array([skin(HU1 * u + HU2 * v) + HOLE_D * h for u, v, h in HEAL_PTS])
o = [14, 15, 16, 17, 18, 19, 20, 21, 22]                     # 外まわりの下へ、すそを下ろす
HX = np.vstack([HX, HX[o] - HOLE_D * 16])
HEAL_POLY += [[a, 23 + i, 23 + (i + 1) % 9, o[(i + 1) % 9]] for i, a in enumerate(o)]
for i, l in enumerate(HEAL_POLY):
    P = HX[l]
    if newell(P) @ (HOLE_D if i < len(HEAL_POLY) - 9 else P.mean(0) - HOLE_S) < 0:
        HEAL_POLY[i] = l[::-1]
GROOVE = {(0, 1): (.4, 1.7, .3, 1.6), (1, 2): (1.7, 2.1, 1.6, 2), (2, 3): (2.1, 1.7, 2, 1.7), (3, 4): (1.7, .4, 1.7, .3)}
chamfer(HX, HEAL_POLY, [CH] * len(HX), .8, glow=GROOVE, look=[(rng.random() * .9, 0.0, ROCK) for _ in HEAL_POLY])
PATCH1 = len(OUT.v)
rng = RNG0
clock("healed")


# ---------------------------------------------------------------- 材質（見本）。UE の材質は別に作る
def make_materials():
    ms = []
    for name in MATS:
        m = bpy.data.materials.new(name)
        if m.node_tree is None:
            m.use_nodes = True
        nt = m.node_tree
        N, L = nt.nodes.new, nt.links.new
        bs = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
        att, sep = N("ShaderNodeVertexColor"), N("ShaderNodeSeparateColor")
        att.layer_name = "Col"
        L(att.outputs[0], sep.inputs[0])
        R, G, B = sep.outputs

        def mth(op, *a):
            q = N("ShaderNodeMath")
            q.operation = op
            for i, x in enumerate(a):
                if isinstance(x, (int, float)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[0]

        def rng_(x, a, b, c=0.0, d=1.0):
            q = N("ShaderNodeMapRange")
            L(x, q.inputs[0])
            for i, y in enumerate((a, b, c, d)):
                q.inputs[i + 1].default_value = y
            return q.outputs[0]

        def mix(f, a, b, mode="MIX"):
            q = N("ShaderNodeMix")
            q.data_type, q.blend_type = "RGBA", mode
            for i, x in ((0, f), (6, a), (7, b)):
                if isinstance(x, (int, float, tuple)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[2]
        uv, cx = N("ShaderNodeUVMap"), N("ShaderNodeCombineXYZ")
        uv.uv_map = "UVMap"
        sx = N("ShaderNodeSeparateXYZ")
        L(uv.outputs[0], sx.inputs[0])
        L(sx.outputs[0], cx.inputs[0])
        L(sx.outputs[1], cx.inputs[1])

        def noise(s, det=5, rough=.6):
            q = N("ShaderNodeTexNoise")
            L(cx.outputs[0], q.inputs["Vector"])
            q.inputs["Scale"].default_value, q.inputs["Detail"].default_value, q.inputs["Roughness"].default_value = s, det, rough
            return q.outputs[0]
        if name in ("M_Boar_Rock", "M_Boar_Tusk", "M_Boar_Ash"):
            edge = mth("GREATER_THAN", R, .96)
            big, fine = noise(2.2, 4), noise(16, 7, .7)
            vo = N("ShaderNodeTexVoronoi")
            vo.feature = "DISTANCE_TO_EDGE"
            vv = N("ShaderNodeVectorMath")
            vv.operation = "ADD"
            no = N("ShaderNodeTexNoise")
            no.inputs["Scale"].default_value = 7
            L(cx.outputs[0], no.inputs["Vector"])
            sc_ = N("ShaderNodeVectorMath")
            sc_.operation = "SCALE"
            sc_.inputs[3].default_value = .12
            L(no.outputs[1], sc_.inputs[0])
            L(cx.outputs[0], vv.inputs[0])
            L(sc_.outputs[0], vv.inputs[1])
            L(vv.outputs[0], vo.inputs["Vector"])
            vo.inputs["Scale"].default_value = 11
            vein = mth("MULTIPLY", rng_(vo.outputs[0], .05, 0), rng_(noise(3.1, 2), .42, .66, .12, 1))      # 細いひび。所々だけ
            tone = mth("ADD", mth("MULTIPLY", R, .55), mth("ADD", mth("MULTIPLY", big, .55), mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.1)))
            dark, lite = ((.018, .0135, .0095, 1), (.158, .128, .094, 1)) if name != "M_Boar_Tusk" else ((.026, .022, .018, 1), (.215, .182, .140, 1))
            col = mix(rng_(tone, .15, 1.0), dark, lite)
            col = mix(mth("MULTIPLY", edge, rng_(fine, .42, .66, 0, .6)), col, (.25, .205, .15, 1))
            col = mix(mth("MULTIPLY", vein, .5), col, (.012, .009, .007, 1))
            g2 = rng_(mth("ADD", G, mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.3)), .42, .53)
            ash = mix(rng_(tone, .2, 1.0), (.21, .195, .178, 1), (.60, .57, .53, 1))
            ash = mix(mth("MULTIPLY", vein, .6), ash, (.07, .065, .06, 1))
            col = mix(1.0 if name == "M_Boar_Ash" else g2, col, ash)
            col = mix(mth("MULTIPLY", B, .93), col, (.006, .005, .004, 1))
            L(col, bs.inputs["Base Color"])
            bs.inputs["Roughness"].default_value = .93
            bs.inputs["Specular IOR Level"].default_value = .25
            bp = N("ShaderNodeBump")
            bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .55, 1.0
            L(mth("SUBTRACT", mth("ADD", mth("MULTIPLY", fine, 1.7), mth("MULTIPLY", noise(5, 3), 1.6)), mth("MULTIPLY", vein, 1.3)), bp.inputs["Height"])
            L(bp.outputs[0], bs.inputs["Normal"])
        elif name == "M_Boar_Moss":
            L(mix(R, (.017, .017, .006, 1), (.150, .105, .034, 1)), bs.inputs["Base Color"])
            bs.inputs["Roughness"].default_value = 1
            bs.inputs["Specular IOR Level"].default_value = .1
        elif name == "M_Boar_Garland":
            straw = mix(rng_(R, 0, .55), (.045, .022, .010, 1), (.27, .155, .058, 1))
            L(mix(mth("GREATER_THAN", R, .6), straw, (.16, .085, .045, 1)), bs.inputs["Base Color"])
            bs.inputs["Roughness"].default_value = .85
        elif name == "M_Boar_Hole":
            bs.inputs["Base Color"].default_value = (0, 0, 0, 1)
            bs.inputs["Roughness"].default_value = 1
            bs.inputs["Specular IOR Level"].default_value = 0
        elif name == "M_Boar_Eye":
            L(mix(rng_(mth("ABSOLUTE", mth("SUBTRACT", R, .55)), .42, .0), (.005, .003, .002, 1), (.030, .015, .007, 1)), bs.inputs["Base Color"])      # 黒に近い茶のひとみ
            bs.inputs["Roughness"].default_value = .16
            bs.inputs["Coat Weight"].default_value = 1
        m.diffuse_color = {"M_Boar_Rock": (.18, .15, .12, 1), "M_Boar_Tusk": (.25, .22, .18, 1), "M_Boar_Ash": (.6, .58, .55, 1), "M_Boar_Moss": (.14, .14, .04, 1), "M_Boar_Garland": (.35, .2, .08, 1)}.get(name, (0, 0, 0, 1))
        ms.append(m)
    return ms


# ---------------------------------------------------------------- 胴を縮める。肩の後ろから腰までを詰め、腰と後ろ足を前へ寄せる
SHRINK, SX0, SX1 = 52, 42, -104
squeeze = lambda p: V(p[0] + SHRINK * float(np.clip((SX0 - p[0]) / (SX0 - SX1), 0, 1)), p[1], p[2])
OUT.v = [tuple(squeeze(p)) for p in OUT.v]
H_BASE, H_KEY = np.array(OUT.v), np.array(OUT.v)              # 見た目の元の形と、Healed=1 の形。岩は縮めるか、ずらすだけなので、面の向きは変わらない
H_BASE[PATCH0:PATCH1] = HOLE_S - HOLE_D * 84 + (H_BASE[PATCH0:PATCH1] - HOLE_S) * .5       # 穴の底の、さらに裏
for a, b, small in SINK:
    c = H_KEY[a:b].mean(0)
    H_KEY[a:b] = c - HOLE_D * 9 + (H_KEY[a:b] - c) * .05 if small else H_KEY[a:b] - HOLE_D * 30
ashen = {i for l, k in zip(OUT.f, OUT.m) if k == ASH for i in l}
for i in range(PATCH0):                                      # 岩の下になる灰の面の角が、つき出ないように沈める
    q = V(*OUT.v[i]) - HOLE_S
    if i in ashen and (r := math.hypot(q @ HU1, q @ HU2)) < 64 and OUT.w[i].get("spine_03", 0) > (.3 if r < 54 else .9) and not any(a <= i < b for a, b, _ in SINK):
        H_KEY[i] -= HOLE_D * 10
OUT.n = [n if s else newell(np.array([OUT.v[i] for i in f])) for f, n, s in zip(OUT.f, OUT.n, OUT.sm)]
BONES = {k: (squeeze(h), squeeze(t), p) for k, (h, t, p) in BONES.items()}

# ---------------------------------------------------------------- Blender の物にする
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
vn_ = bm.verts.layers.int.new("src_v")
gnames = list(BONES)
bv = []
for p, w in zip(OUT.v, OUT.w):
    x = bm.verts.new(p)
    for b, k in w.items():
        x[dl][gnames.index(b)] = k
    x[vn_] = len(bv)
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
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-4], context="FACES_ONLY")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.normal_update()
bm.verts.index_update()
loopn = []
for x in bm.faces:
    i = x[fn]
    n, sm = OUT.n[i], OUT.sm[i]
    nf = np.array(x.normal if sm else n)
    a = int(np.argmax(np.abs(nf)))
    off = OUT.c[i][0][0] * 7.3                           # 面ごとに模様をずらす
    for l in x.loops:
        co = l.vert.co
        l[uv].uv = (co[(a + 1) % 3] / 100 + off, co[(a + 2) % 3] / 100 + off * .37)
        if sm:
            loopn.append(tuple(norm(np.array(co) - np.array(SW(EYE_C, 1 if co[1] > 0 else -1)))))
        else:
            nn = Vector(n)
            loopn.append(tuple(nn if nn.dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Boss_Ooinoshishi")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Boss_Ooinoshishi", me)
sc.collection.objects.link(ob)
for m in make_materials():
    me.materials.append(m)
for g in gnames:
    ob.vertex_groups.new(name=g)
me.normals_split_custom_set(loopn)
src = np.empty(len(me.vertices), np.int32)
me.attributes["src_v"].data.foreach_get("value", src)
me.attributes.remove(me.attributes["src_v"])
me.vertices.foreach_set("co", H_BASE[src].astype(np.float32).ravel())
ob.shape_key_add(name="Basis")
ob.shape_key_add(name="Healed").points.foreach_set("co", H_KEY[src].astype(np.float32).ravel())
me.shape_keys.key_blocks["Healed"].value = 0
me.update()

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
    e.align_roll(Vector((0, 0, 1)) if abs((t - h)[2]) < .9 * np.linalg.norm(t - h) else Vector((1, 0, 0)))
bpy.ops.object.mode_set(mode="OBJECT")
arm.display_type = "STICK"
ob.parent = rig
ob.modifiers.new("Armature", "ARMATURE").object = rig

# ---------------------------------------------------------------- 姿勢（動きではなく、止まった姿だけ）
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"
RY = lambda a: Matrix.Rotation(a, 3, "Y")
RD = lambda x=0, y=0, z=0: (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y") @ Matrix.Rotation(math.radians(x), 3, "X"))


def pose(name, legs, rel=None, off=(0, 0, 0)):
    """rel: 親に対する回転（全体の軸。y が正なら前へうつむく）、legs: 足を置く所、off: 腰の移動"""
    rel = rel or {}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    rot, loc = {}, {}
    for n, (h, t, p) in BONES.items():
        b, pb = arm.bones[n], rig.pose.bones[n]
        par = rot.get(p, Matrix.Identity(3))
        o = Vector(off) if n == "pelvis" else Vector()
        loc[n] = (loc[p] + par @ Vector(h - BONES[p][0]) if p else Vector(h)) + o      # 動いた後の関節の位置
        for up, lo, end, tip, tgt, ball, bend in legs:
            if n == up:
                rot.update(leg(loc[n], up, lo, end, tip, tgt, ball, bend))
        if n not in rot:
            rot[n] = par @ rel.get(n, Matrix.Identity(3))
        r = b.matrix_local.to_3x3()
        pb.rotation_quaternion = (r.inverted() @ par.inverted() @ rot[n] @ r).to_quaternion()
        pb.location = r.inverted() @ o
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


def leg(at, up, lo, end, tip, target, ball, bend):
    """横から見た二本の骨で、手首（かかと）を target (x, z) に、ひづめの付け根を ball に置く。bend: 曲がる向き"""
    xz = lambda p: np.array((p[0], p[2]))
    A, B, C = xz(BONES[up][0]), xz(BONES[lo][0]), xz(BONES[end][0])
    l1, l2 = np.linalg.norm(B - A), np.linalg.norm(C - B)
    S = xz(at)
    d = np.array(target, float) - S
    D = min(np.linalg.norm(d), (l1 + l2) * .999)
    a = math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1)) * bend
    an = lambda v: math.atan2(v[1], v[0])
    th = an(d) + a
    K = S + l1 * np.array((math.cos(th), math.sin(th)))
    W_ = S + d / np.linalg.norm(d) * D
    out = {up: RY(an(B - A) - th), lo: RY(an(C - B) - an(W_ - K)), end: RY(an(xz(BONES[end][1]) - C) - an(np.array(ball, float) - W_))}
    out.update({t: Matrix.Identity(3) for t in tip})
    return out


FL = lambda s, t, b: (f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}", [f"hoof_{s}"], t, b, -1)
HL = lambda s, t, b: (f"thigh_{s}", f"calf_{s}", f"foot_{s}", [f"toes_{s}"], t, b, 1)
# 重さと踏ん張り: 胸を低く張り、設定画の画面左の前足（右の前足。左だと胸の穴を隠す）を大きく踏み出し、後ろ足を軽く曲げる
STAND_LEGS = [FL("l", (26, 57), (38, 19)), FL("r", (146, 56), (164, 19)), HL("l", (-70, 69), (-54, 18)), HL("r", (-124, 66), (-112, 18))]
STAND_REL = {"spine_01": RD(0, 1), "spine_03": RD(0, 2), "neck_01": RD(0, -1, 3), "neck_02": RD(0, -1, 3), "head": RD(2, -1, 7), "clavicle_r": RD(0, -16), "clavicle_l": RD(0, 3),
             "tail_01": RD(0, -4, 4), "tail_02": RD(0, 4, 5), "tail_03": RD(0, 6, 5), "tail_04": RD(0, 8, 0), "jaw": RD(0, 3)}
STAND = pose("Stand", STAND_LEGS, STAND_REL, (8, 0, -15))

tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
assert tri <= 60000
assert all(0 < len(v.groups) <= 4 for v in me.vertices)
sc.frame_start, sc.frame_end = 0, 1
sc.frame_set(0)
os.makedirs(DEST, exist_ok=True)


def scrub():
    """ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）"""
    for area in (a for s in bpy.data.screens for a in s.areas):
        for space in area.spaces:
            if space.type == "FILE_BROWSER" and space.params:
                space.params.directory = b"/" * 300
                space.params.directory = b"//"


# FBX には Stand だけを入れる
bpy.ops.object.select_all(action="SELECT")
tmp = os.path.join(DEST, "_new.fbx")
bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"},
                         axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False,
                         bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                         bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
os.replace(tmp, os.path.join(DEST, "ooinoshishi.fbx"))

# 骨が5つの動きに足りるかを確かめる姿勢。FBX には入れない
NEAR = [STAND_LEGS[0], FL("r", (40, 57), (52, 19)), *STAND_LEGS[2:]]          # 右の前足を体の下へ戻した足場
pose("TestDig", NEAR, {**STAND_REL, "clavicle_r": RD(0, 0), "spine_03": RD(0, 8), "neck_01": RD(0, 16), "neck_02": RD(0, 16, 4), "head": RD(0, 34, 8)}, (12, 0, -18))                # 牙で地面をけずる、刺さる
pose("TestToss", NEAR, {**STAND_REL, "clavicle_r": RD(0, 0), "spine_03": RD(0, -5), "neck_01": RD(0, -10), "neck_02": RD(0, -10), "head": RD(0, -14, 0), "snout": RD(0, -16), "jaw": RD(0, 16)}, (0, 0, -4))   # 鼻ではね上げる
pose("TestCharge", [FL("l", (90, 94), (102, 60)), FL("r", (4, 64), (-18, 34)), HL("l", (-44, 84), (-18, 42)), HL("r", (-144, 74), (-154, 26))],
     {"spine_01": RD(0, -4), "spine_02": RD(0, 3), "neck_01": RD(0, 4), "neck_02": RD(0, 3), "head": RD(0, 2), "tail_01": RD(0, 40), "tail_02": RD(0, 14)}, (0, 0, 2))
rig.animation_data.action = STAND
sc.frame_set(0)
scrub()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "ooinoshishi.blend"))
clock("DONE")
