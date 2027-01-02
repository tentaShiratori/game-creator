"""子狐（2章の仲間。出会ったときの姿）のモデルと骨を最初から作る。

  blender --background --factory-startup --python build_kogitsune.py [-- 出力先]

出力: kogitsune.blend と kogitsune.fbx（このファイルと同じフォルダ）
組むときの座標は (前, 左, 上) の cm、足元が原点。最後に回して、Blender では -Y を向く（UE では +Y。左は +X。龍と同じ）。

作り方:
  1. 体と足先は距離関数から作り、面に減らす。頭とあごは、鼻すじ、ほお、あごの面が立つよう、頂点を1つずつ決める（下地）
  2. その上に、1枚ずつ厚みのある羽を、毛の流れに沿って重ねる。折り紙に見えないよう、面の向きは下地の丸みへ寄せる
  3. 耳は、くぼんだ大きな葉の形。尾は1本で、根元の白い羽から、空色の風の帯になり、先はちぎれて離れたかけらになる

頂点カラー "Col"（マスク。色ではない）:
  R = 羽や面ごとの乱数、G = 羽の根元 0 → 先 1（目は光の粒、口は舌が 1）、B = 羽の根元や重なりの暗がり、A = 1
UV: 羽は U が幅、V が根元から先（100cm で 1 周）。下地は箱投影。
"""
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE
rng = np.random.default_rng(11)
T0 = time.time()
V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)
SW = lambda p, m: V(p[0], p[1] * m, p[2])
MATS = ["M_Fox_Fur", "M_Fox_Sky", "M_Fox_Navy", "M_Fox_Eye", "M_Fox_Mouth"]
FUR, SKY, NAVY, EYE, MOUTH = range(5)
SIDES = ((1, "l"), (-1, "r"))


def clock(s):
    print(f"[{time.time() - T0:6.1f}s] {s}", flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------------------------------------------------------------- 骨
BONES = {}                                             # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(names, pts, parent):
    for i, n in enumerate(names):
        bone(n, pts[i], pts[i + 1], parent if i == 0 else names[i - 1])


SHO, ELB, WRI, BAL = V(14.5, 5.2, 31), V(10.5, 5.6, 21.5), V(13.5, 5.6, 8.5), V(16, 5.6, 2)
HIP, KNE, HOC, BAH = V(-14.5, 5, 31), V(-10, 6, 20.5), V(-20, 5.8, 11), V(-17.5, 5.8, 2)
NB, NM, HO = V(14.5, 0, 36), V(18, 0, 42.5), V(20.5, 0, 50)
bone("root", (0, 0, 0), (0, 0, 10), None)
bone("pelvis", (-14, 0, 32.5), (-7, 0, 33), "root")
chain(["spine_01", "spine_02", "spine_03"], [(-7, 0, 33), (0, 0, 33), (7, 0, 33.5), NB], "pelvis")
chain(["neck_01", "neck_02"], [NB, NM, HO], "spine_03")
bone("head", HO, HO + V(10, 0, 1.5), "neck_02")
JAW0 = V(25.5, 0, 48.6)
bone("jaw", JAW0, (37, 0, 46.4), "head")
for m, s in SIDES:                                       # 口の角。上げると笑い、下げるとしょんぼり
    bone(f"lip_{s}", (28.4, 3.3 * m, 49.8), (26.4, 4.5 * m, 49.8), "head")
bone("tongue", (29, 0, 47.3), (35.5, 0, 46.9), "jaw")
EB, EDIR = V(18.6, 5.0, 59.2), norm(V(-.10, .30, .95))      # 耳の付け根と、のびる向き
ELEN = 27.0
for m, s in SIDES:
    chain([f"ear_{s}_01", f"ear_{s}_02", f"ear_{s}_03"], [SW(EB + EDIR * ELEN * k, m) for k in (0, .30, .62, 1)], "head")
    q = lambda p: SW(p, m)
    bone(f"clavicle_{s}", q(V(11, 2, 35)), q(SHO), "spine_03")
    chain([f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}", f"fingers_{s}"], [q(SHO), q(ELB), q(WRI), q(BAL), q(BAL + V(3.5, 0, -.6))], f"clavicle_{s}")
    chain([f"thigh_{s}", f"calf_{s}", f"foot_{s}", f"toes_{s}"], [q(HIP), q(KNE), q(HOC), q(BAH), q(BAH + V(3.5, 0, -.6))], "pelvis")
    bone(f"ruff_{s}", q(V(17, 3.5, 42)), q(V(13, 9, 34)), "neck_01")
bone("ruff_f", (21, 0, 42), (23, 0, 31), "neck_01")
# 尾は1本。main は背骨、先の3つに分かれた帯がちぎれて流れる
TP = np.array([(-20, 0, 34), (-27.5, 0, 28), (-36, .6, 24.5), (-45, 1, 26), (-52, .8, 32.5), (-53.5, .3, 41), (-49.5, 0, 48.5), (-50.5, -.5, 56), (-57.5, -.8, 60.5), (-65, -.6, 55)], float)
chain([f"tail_0{i}" for i in range(1, 7)], TP[:7], "pelvis")
chain(["wind_a_01", "wind_a_02"], [TP[6], TP[8], TP[9]], "tail_06")
WB = np.array([(-41, 1, 22), (-50, 2, 19.5), (-58, 2.6, 21), (-65, 2.4, 27)], float)
WC = np.array([(-50, 1, 30), (-58.5, -.6, 32.5), (-64, -1.6, 39), (-64.5, -1.8, 47)], float)
chain(["wind_b_01", "wind_b_02"], [WB[0], WB[2], WB[3]], "tail_04")
chain(["wind_c_01", "wind_c_02"], [WC[0], WC[2], WC[3]], "tail_05")


# ---------------------------------------------------------------- 距離関数
def ell(P, c, r, rot=None):
    q = (P - np.array(c)) @ (np.eye(3) if rot is None else rot)
    r = np.array(r, float)
    k = np.linalg.norm(q / r, axis=-1)
    return k * (k - 1) / (np.linalg.norm(q / r ** 2, axis=-1) + 1e-9)


def taper(P, a, b, ra, rb):
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    t = np.clip((P - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(P - a - t[..., None] * d, axis=-1) - (ra + (rb - ra) * t)


def smin(k, *ds):
    a = ds[0]
    for b in ds[1:]:
        h = np.maximum(k - np.abs(a - b), 0) / k
        a = np.minimum(a, b) - h * h * k * .25
    return a


AY = lambda P: np.stack([P[..., 0], np.abs(P[..., 1]), P[..., 2]], -1)     # 左右対称に作る


def f_body(P):
    Q = AY(P)
    d = smin(5, ell(P, (11.5, 0, 32.5), (9.5, 7, 9)), ell(P, (0, 0, 33), (12, 5.6, 6.2)), ell(P, (-12.5, 0, 33), (8.5, 6.3, 6.8)))
    d = smin(4, d, taper(P, (14, 0, 38), HO + V(0, 0, 1), 6.2, 4.6))
    d = smin(3, d, ell(Q, (-13.5, 4.6, 28.5), (5.4, 3.3, 7.6)), ell(Q, (13.5, 4.6, 30), (4.4, 3.2, 6.6)))
    arm = smin(1.5, taper(Q, SHO, ELB, 3.5, 2.5), taper(Q, ELB, ELB + (WRI - ELB) * .66, 2.4, 1.75))
    leg = smin(1.5, taper(Q, HIP, KNE, 4.6, 3.0), taper(Q, KNE, KNE + (HOC - KNE) * .90, 2.8, 1.55))
    return smin(2.5, d, arm, leg)


def paw(P, top, ank, ball):
    """紺の足先。4本の指に分かれる"""
    sn, tn_ = norm(V(.50, 0, .87)), norm(V(.80, 0, .60))
    box = lambda c_, b_: np.linalg.norm(np.maximum(np.abs(P - c_) - b_, 0), axis=-1) + np.minimum((np.abs(P - c_) - b_).max(-1), 0)
    main = np.maximum(box(ball + V(.2, 0, -.1), V(2.4, 2.25, 1.9)), (P - ball - V(1.0, 0, 1.35)) @ sn)
    d = smin(.9, taper(P, top, ank, 1.35, 1.75), taper(P, ank, ball + V(-.6, 0, .7), 1.8, 1.75), main)
    for y, x in ((-1.75, 2.3), (-.6, 3.3), (.6, 3.3), (1.75, 2.3)):
        d = np.minimum(d, np.maximum(box(ball + V(x, y, -.7), V(1.7, .50, 1.3)), (P - ball - V(x + .5, 0, .25)) @ tn_))
    return np.maximum(d, .0 - P[..., 2])


# 頭。左半分の頂点を1つずつ決め、面のはっきりしたくさび形にする
CG = {k: V(*p) for k, p in dict(
    M1=(35.9, 0, 51.0), M2=(30.8, 0, 52.7), M3=(27.5, 0, 55.4), M4=(25.0, 0, 59.3), M5=(19.5, 0, 62.0), M6=(13.5, 0, 59), M7=(12.5, 0, 52),          # 正中の上
    B1=(35.7, 1.0, 50.6), B2=(30.6, 1.75, 52.1), B3=(27.5, 1.75, 54.7),                                                                           # 鼻すじの角
    EI=(27.4, 2.3, 53.5), U1=(26.8, 3.65, 54.80), U2=(25.7, 5.3, 55.30), EO=(24.2, 6.75, 54.70), L3=(25.3, 5.9, 53.55), L2=(26.3, 4.7, 52.45), L1=(27.0, 3.3, 52.8),   # 目の穴
    R1=(27.5, 2.6, 56.4), R2=(25.4, 6.3, 57.0), T=(20.8, 8.0, 56.6), K1=(21.5, 5.4, 60.3), K2=(14.5, 6.0, 57.5),                                   # 眉の角、こめかみ、頭の上
    C1=(27.0, 4.3, 50.95), C2=(22.3, 8.5, 52.6), C3=(21.8, 8.6, 49.4), C4=(26.3, 4.7, 48.4), C5=(15.5, 8.2, 51.5), BK=(14.5, 5.0, 47.5),            # ほお
    L0=(35.6, .95, 48.95), LM=(32.0, 1.95, 48.9), MC=(28.4, 3.35, 49.95), P1=(35.3, 0, 49.1), P2=(28.2, 0, 50.0), W2=(27.6, 2.5, 46.9), W0=(27.6, 0, 46.6),     # くちびると口の中
    J0=(21.5, 4.8, 46.9), UC=(23.0, 0, 46.2), UB=(14.5, 0, 47)).items()}
CGF = """M1 M2 B2|M1 B2 B1|M2 M3 B3|M2 B3 B2|M3 M4 R1|M3 R1 B3|M4 R2 R1|M4 K1 R2|M4 M5 K1|M5 M6 K2|M5 K2 K1|R2 K1 T|K1 K2 T|K2 C5 T|B3 R1 EI|R1 U1 EI|R1 U2 U1|R1 R2 U2|R2 EO U2|R2 T EO
B2 B3 EI|B2 EI C1|EI L1 C1|L1 L2 C1|L2 L3 C1|L3 C2 C1|L3 EO C2|EO T C2|C1 C2 C3|C1 C3 C4|T C5 C2|C2 C5 C3|C5 BK C3|B1 B2 LM|B1 LM L0|B2 C1 MC|B2 MC LM|C1 C4 MC|M1 B1 L0|M1 L0 P1
MC C4 W2|C4 C3 J0|C4 J0 W2|W2 J0 UC|W2 UC W0|J0 C3 BK|J0 BK UB|J0 UB UC|M6 C5 K2|M6 M7 C5|M7 BK C5|M7 UB BK""".replace("\n", "|").split("|")
CGM = "P1 L0 LM|P1 LM P2|LM MC P2|P2 MC W2|P2 W2 W0".split("|")
HOLE = ["EI", "U1", "U2", "EO", "L3", "L2", "L1"]
# あご。上の縁は、くちびるの線のすぐ下
JW = {k: V(*p) for k, p in dict(A0=(25.5, 3.0, 49.2), A1=(28.4, 3.05, 49.55), A2=(32.0, 1.75, 48.55), A3=(34.5, .8, 48.6), A4=(34.9, 0, 48.6), I0=(25.5, 0, 48.2), I1=(29, 0, 47.9), I2=(33.5, 0, 48.0),
                                D0=(25.5, 2.9, 46.0), D1=(30.5, 1.7, 46.5), D2=(33.8, .7, 47.2), E0=(25.5, 0, 45.4), E1=(30.3, 0, 45.9), E2=(34.0, 0, 46.9)).items()}
JWF = "A0 A1 D0|A1 D1 D0|A1 A2 D1|A2 D2 D1|A2 A3 D2|A3 A4 E2|A3 E2 D2|D0 D1 E0|D1 E1 E0|D1 D2 E1|D2 E2 E1|A0 D0 E0|A0 E0 I0".split("|")
JWM = "A0 I0 A1|I0 I1 A1|A1 I1 A2|I1 I2 A2|I2 A3 A2|I2 A4 A3".split("|")


def cage(pts, faces, mouth, axis, hole=()):
    """半分の面を左右に写し、1枚を4枚に割って少しふくらませる。返り値は 頂点、三角形、口の中かどうか"""
    names = list(pts)
    X_ = [pts[n] for n in names]
    idx = [{n: i for i, n in enumerate(names)}]
    idx.append({})
    for n in names:
        if pts[n][1] == 0:
            idx[1][n] = idx[0][n]
        else:
            idx[1][n] = len(X_)
            X_.append(pts[n] * V(1, -1, 1))
    hs = {i[n] for i in idx for n in hole}
    T_, M_ = [], []
    for k, fs in enumerate((faces, mouth)):
        for f in fs:
            a = [pts[n] for n in f.split()]
            c, n_ = sum(a) / 3, np.cross(a[1] - a[0], a[2] - a[0])
            out = axis(c)
            flip = n_ @ out < 0
            for m in (0, 1):
                t = [idx[m][n] for n in f.split()]
                T_.append(t[::-1] if flip != bool(m) else t)
                M_.append(bool(k))
    X_ = np.array(X_)
    N_ = np.zeros_like(X_)
    for t in T_:
        for i in t:
            N_[i] += np.cross(X_[t[1]] - X_[t[0]], X_[t[2]] - X_[t[0]])
    N_ = norm(N_)
    P_, mid, T2, M2_ = list(X_), {}, [], []

    def half(a, b):
        k = (min(a, b), max(a, b))
        if k not in mid:
            c = (X_[a] + X_[b]) / 2
            if not (a in hs and b in hs):
                c = c + .30 * sum((X_[i] - c) @ N_[i] * N_[i] for i in k) / 2
            mid[k] = len(P_)
            P_.append(c)
        return mid[k]
    for t, k in zip(T_, M_):
        a, b, c = t
        d, e, f = half(a, b), half(b, c), half(c, a)
        T2 += [(a, d, f), (d, b, e), (f, e, c), (d, e, f)]
        M2_ += [k] * 4
    return np.array(P_), np.array(T2), M2_


AXZ = lambda x: np.interp(x, [14, 20, 28, 35], [53, 53.5, 51.3, 50.0])
H_AX = lambda c: V(1, 0, 0) if abs(c[0] - 28) < .7 and c[2] < 50 and abs(c[1]) < 2.5 and c[2] > 46.6 else c - V(np.clip(c[0] - 1, 15, 33), 0, AXZ(c[0]))
HX_, HT_, HM_ = cage(CG, CGF, CGM, H_AX, HOLE)
JX_, JT_, JM_ = cage(JW, JWF, JWM, lambda c: c - V(np.clip(c[0], 27, 33), 0, 47.3))
_lid = [[i for i in range(len(HX_)) if np.allclose(HX_[i], CG[n] * V(1, m, 1))][0] for m in (1, -1) for n in HOLE]
BV = BVHTree.FromPolygons([tuple(p) for p in HX_], [tuple(int(i) for i in t) for t in HT_] + [(_lid[0 + o], _lid[i + o], _lid[i + 1 + o]) for o in (0, 7) for i in range(1, 6)])


def f_face(P):
    """頭の表面までの距離。中が負"""
    P = np.asarray(P, float)
    o = []
    for p in P.reshape(-1, 3):
        q, n, _, d = BV.find_nearest(tuple(p))
        out = Vector(p) - q
        o.append(d if out.dot(Vector(H_AX(np.array(q)))) > 0 else -d)
    return np.array(o).reshape(P.shape[:-1])


def on_face(p, up=V(0, 0, 0)):
    """頭の表面の一番近い点と、そこの面の向き"""
    q, n, _, _ = BV.find_nearest(tuple(p))
    q, n = np.array(q), np.array(n)
    return q, n if n @ H_AX(q) > 0 else -n


# 目。切れ長。上の線は目がしらから目じりへまっすぐ、目じりが少し上がる
EU = norm(CG["EO"] - CG["EI"])
EYE_S = (CG["EI"] + CG["EO"]) / 2 - V(0, 0, .25)
ED = norm(np.cross(EU, CG["L2"] - CG["U1"]))
ED = ED if ED[0] > 0 else -ED
EVV = np.cross(ED, EU)
EVV = EVV if EVV[2] > 0 else -EVV
EYE_R = 4.3
EYE_C = EYE_S - ED * (EYE_R + .30)


def grad(f, P, e=.15):
    return norm(np.stack([f(P + V(*(e * (i == j) for j in range(3)))) - f(P - V(*(e * (i == j) for j in range(3)))) for i in range(3)], -1))


def surface(f, lo, hi, h, target, sym=True):
    """距離関数の表面を網にし、target 枚の三角形まで減らす"""
    ax = [np.arange(lo[i], hi[i] + h, h) for i in range(3)]
    F = f(np.stack(np.meshgrid(*ax, indexing="ij"), -1))
    S = F < 0
    sh = [n - 1 for n in F.shape]
    cs = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    cnt = sum(S[c[0]:c[0] + sh[0], c[1]:c[1] + sh[1], c[2]:c[2] + sh[2]].astype(int) for c in cs)
    act = (cnt > 0) & (cnt < 8)
    idx = -np.ones(sh, int)
    idx[act] = np.arange(act.sum())
    cell = np.argwhere(act)
    acc, n = np.zeros((len(cell), 3)), np.zeros(len(cell))
    for a in cs:
        for d in range(3):
            if not a[d]:
                b = list(a)
                b[d] = 1
                fa, fb = F[tuple((cell + a).T)], F[tuple((cell + b).T)]
                m = (fa < 0) != (fb < 0)
                p = np.tile(np.array(a, float), (len(cell), 1))
                p[:, d] = np.where(m, fa / np.where(m, fa - fb, 1), 0)
                acc[m] += p[m]
                n[m] += 1
    X = np.array(lo) + (cell + acc / n[:, None]) * h
    tris = []
    for d in range(3):
        u, w = (d + 1) % 3, (d + 2) % 3
        A_, I = np.moveaxis(S, (d, u, w), (0, 1, 2)), np.moveaxis(idx, (d, u, w), (0, 1, 2))
        e = A_[:-1, 1:-1, 1:-1] != A_[1:, 1:-1, 1:-1]
        i, j, k = np.nonzero(e)
        ins = A_[:-1, 1:-1, 1:-1][e]
        q = np.stack([I[i, j, k], I[i, j + 1, k], I[i, j + 1, k + 1], I[i, j, k + 1]], 1)
        q[~ins] = q[~ins][:, ::-1]
        tris += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    me = bpy.data.meshes.new("t")
    me.from_pydata(X.tolist(), [], np.concatenate(tris).tolist())
    o = bpy.data.objects.new("t", me)
    sc.collection.objects.link(o)
    d = o.modifiers.new("d", "DECIMATE")
    d.ratio = min(1, target / len(me.polygons))
    d.use_symmetry, d.symmetry_axis, d.use_collapse_triangulate = sym, "Y", True
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    e.calc_loop_triangles()
    X, T = np.array([v.co for v in e.vertices]), np.array([t.vertices for t in e.loop_triangles])
    bpy.data.objects.remove(o)
    return X, T


# ---------------------------------------------------------------- 網をためる所（三角形だけ）
class Out:
    v, w, f, m, n, c, uv = [], [], [], [], [], [], []

    def vert(self, p, w):
        self.v.append(np.array(p, float))
        self.w.append(w)
        return len(self.v) - 1

    def tri(self, idx, mat, ns, cs, uvs):
        a, b, c = (self.v[i] for i in idx)
        if np.linalg.norm(np.cross(b - a, c - a)) < 1e-4:
            return
        self.f.append(tuple(idx))
        self.m.append(mat)
        self.n.append(ns)
        self.c.append([(*x, 1) for x in cs])
        self.uv.append(uvs)


OUT = Out()


def skin(P, names, tau=2.0):
    """点ごとに、近い骨ほど強く。4本まで"""
    P = np.atleast_2d(P)
    D = []
    for n in names:
        h, t, _ = BONES[n]
        d = np.linalg.norm(P - h - np.clip((P - h) @ (t - h) / ((t - h) @ (t - h)), 0, 1)[:, None] * (t - h), axis=1)
        if n[-2:] in ("_l", "_r"):                       # 反対側の足につられない
            d = d + np.maximum(0, 1.2 - P[:, 1] * (1 if n[-1] == "l" else -1)) * 2.5
        D.append(d)
    D = np.array(D).T
    W = np.exp(-(D - D.min(1, keepdims=True)) / tau)
    out = []
    for w in W:
        k = [i for i in np.argsort(-w)[:4] if w[i] > .03]
        t = sum(w[i] for i in k)
        out.append({names[i]: float(w[i] / t) for i in k})
    return out


def base(f, X, T, mat, wf, soft=.35, shade=0.0):
    """下地の網を足す。mat は番号か、(中心, 向き) → 番号 の関数"""
    N, W = grad(f, X), wf(X)
    ids = [OUT.vert(p, w) for p, w in zip(X, W)]
    for t in T:
        a, b, c = X[t]
        fn = norm(np.cross(b - a, c - a))
        if fn @ N[t].mean(0) < 0:
            t, fn = t[::-1], -fn
        m = mat((a + b + c) / 3, fn) if callable(mat) else mat
        k = int(np.argmax(np.abs(fn)))
        r = rng.random()
        ns = [norm(fn * (1 - soft) + N[i] * soft) for i in t]
        OUT.tri([ids[i] for i in t], m, ns, [(r, 0, shade)] * 3, [(X[i][(k + 1) % 3] / 100 + r, X[i][(k + 2) % 3] / 100) for i in t])


def feather(p, n, d, L, W, w, mat=FUR, lift=8, bend=.12, sink=.3, ridge=.20, soft=.5, tone=None, g=(0, 1), dark=.7, wtip=None, notch=.0):
    """厚みのある羽を1枚。p: 付け根、n: 面の向き、d: 流れ。根元は下地へ沈む"""
    n = norm(n)
    d = norm(d - n * (d @ n))
    s = np.cross(n, d)
    a = math.radians(lift)
    dd, up = d * math.cos(a) + n * math.sin(a), n * math.cos(a) - d * math.sin(a)
    tone = rng.random() if tone is None else tone
    jl, jr, jk = rng.uniform(.38, .56), rng.uniform(.38, .56), rng.uniform(-.18, .18)
    P = lambda t, x, h: p - n * sink + dd * L * t - up * bend * L * t * t + s * x * W * .5 + up * h
    spec = [(.02, 0, ridge * W * .8), (.10, -.72, 0), (.10, .72, 0), (.50, jk * .6, ridge * W), (jl, -1, 0), (jr, 1, 0), (1, jk, 0)]
    ids = [OUT.vert(P(*q), wtip if wtip and q[0] > .3 else w) for q in spec]
    C0, L1, R1, C1, L2, R2, TT = range(7)
    cs = [(tone, g[0] + (g[1] - g[0]) * q[0], dark * (1 - min(q[0] / .6, 1)) ** 1.3) for q in spec]
    uvs = [(tone * 3 + q[1] * W / 200, tone * 7 + q[0] * L / 100) for q in spec]
    for t, flip in (((C0, L1, C1), 0), ((L1, L2, C1), 0), ((C0, C1, R1), 0), ((R1, C1, R2), 0), ((C1, L2, TT), 0), ((C1, TT, R2), 0), ((L1, TT, L2), 1), ((L1, R1, TT), 1), ((R1, R2, TT), 1)):
        a_, b_, c_ = (OUT.v[ids[i]] for i in t)
        fn = norm(np.cross(b_ - a_, c_ - a_))
        if (fn @ up < 0) != bool(flip):
            t, fn = t[::-1], -fn
        ref = n if not flip else norm(n * .3 - up * .7)
        nn = norm(fn * (1 - soft) + ref * soft)
        OUT.tri([ids[i] for i in t], mat, [nn] * 3, [cs[i] for i in t], [uvs[i] for i in t])


def scatter(X, T, space, count=26000, keep=None):
    """下地の上に、間隔が場所ごとに違う点をまく"""
    A_, B_, C_ = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    ar = np.linalg.norm(np.cross(B_ - A_, C_ - A_), axis=1)
    i = rng.choice(len(T), count, p=ar / ar.sum())
    u, v = rng.random(count), rng.random(count)
    k = u + v > 1
    u[k], v[k] = 1 - u[k], 1 - v[k]
    P = A_[i] + (B_[i] - A_[i]) * u[:, None] + (C_[i] - A_[i]) * v[:, None]
    if keep is not None:
        P = P[keep(P)]
    R = space(P)
    got, rad = np.empty((0, 3)), np.empty(0)
    for p, r in zip(P, R):
        if r > 0 and (len(got) == 0 or (np.linalg.norm(got - p, axis=1) > (rad + r) * .5).all()):
            got, rad = np.vstack([got, p]), np.append(rad, r)
    return got


def turn(d, n, a):
    return d * math.cos(a) + np.cross(n, d) * math.sin(a)


# ---------------------------------------------------------------- 体
LEGS = [f"{b}_{s}" for s in "lr" for b in ("upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "clavicle")]
CORE = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "neck_02"]


def body_w(P):
    return skin(P, CORE + LEGS, 2.0)


X, T = surface(f_body, (-26, -12, 3), (26, 12, 56), .85, 2200)
base(f_body, X, T, FUR, body_w, shade=.25)
clock("body")


def leg_zone(P):
    """足の、下へ行くほど 1。胴は 0"""
    return np.clip((27 - P[:, 2]) / 12, 0, 1)


def body_size(P):
    """羽の長さ"""
    x, z = P[:, 0], P[:, 2]
    L = np.full(len(P), 7.6)
    L = np.where(x < -12, 8.6, L)
    neck = np.clip((x - 9) / 5, 0, 1) * np.clip((z - 30) / 5, 0, 1)
    L = L + 5.2 * neck
    L = L * (1 - leg_zone(P)) + 3.2 * leg_zone(P)
    return np.where((np.abs(P[:, 1]) < 4) & (z < 28) & (z > 24), 4.5, L)


GUIDE = [((20, 0, 50), (-.5, 0, -.8)), ((22, 0, 42), (.25, 0, -1)), ((21, 0, 33), (-.3, 0, -1)), ((14, 7, 42), (-.5, .2, -.9)), ((8, 0, 41), (-1, 0, -.1)), ((12, 7, 33), (-.55, 0, -.8)), ((0, 0, 40), (-1, 0, 0)),
         ((0, 6, 33), (-1, 0, -.35)), ((0, 0, 27), (-1, 0, 0)), ((-13, 0, 40), (-1, 0, -.1)), ((-14, 7, 33), (-.7, 0, -.7)), ((-20, 0, 34), (-1, 0, -.4)), ((-13, 7, 25), (-.2, 0, -1)), ((-15, 6, 16), (-.7, 0, -1)),
         ((-20, 6, 9), (.1, 0, -1)), ((13, 6, 22), (-.1, 0, -1)), ((12, 6, 14), (.1, 0, -1)), ((14, 3, 24), (0, 0, -1))]
GP, GD = np.array([a for a, _ in GUIDE], float), norm(np.array([b for _, b in GUIDE], float))


def body_flow(p):
    w = np.exp(-((np.abs(p * V(1, 0, 1) + V(0, abs(p[1]), 0) - GP) ** 2).sum(1)) / 42)
    d = (w[:, None] * GD).sum(0) + 1e-6
    return norm(d * V(1, np.sign(p[1]) or 1, 1))


P = scatter(X, T, lambda P: body_size(P) * np.where(leg_zone(P) > .5, .72, .46), 9000, keep=lambda P: f_face(P) > -.3)
N, Ls, W = grad(f_body, P), body_size(P), body_w(P)
for p, n, L, w in zip(P, N, Ls, W):
    L *= rng.uniform(.94, 1.06)
    d = turn(body_flow(p), n, rng.normal(0, .04))
    ruff = p[0] > 9 and p[2] > 32 and L > 8.5
    if ruff:                                             # 首まわりの羽は、少しだけ別に揺れる
        r = skin(p, ["ruff_f", "ruff_l", "ruff_r", "neck_01", "neck_02", "spine_03"], 3)[0]
        wt = r
        w = skin(p, CORE, 2)[0]
        d = norm(d * V(1, .0, 1) + V(0, 0, -.5))
        L = min(L, 10.5)
    else:
        wt = None
    feather(p, n, d, L * (1.1 if ruff else 1), L * .42, w, soft=.38, lift=(16 if p[2] > 36 else 6) if ruff else 3 if p[2] < 23 else 9, wtip=wt, bend=.10)
print("body feathers", len(P))

# 首まわりの羽。頭の後ろから胸まで、段ごとにずらして重ねる
for k, (c, rad, num, L0) in enumerate((((13.5, 0, 35.5), 7.6, 15, 10.5), ((15.0, 0, 39.0), 7.0, 15, 10.5), ((16.8, 0, 42.6), 6.2, 14, 10.0), ((18.2, 0, 46.0), 5.4, 13, 9.0), ((19.3, 0, 48.6), 4.9, 11, 8.0))):
    ax = norm(V(.38, 0, 1))
    e1 = norm(np.cross(V(0, 1, 0), ax))                 # 前
    for i in range(num):
        an = 2 * math.pi * (i + .5 * (k % 2) + rng.uniform(-.10, .10)) / num
        n = e1 * math.cos(an) + V(0, 1, 0) * math.sin(an)
        front = .5 + .5 * math.cos(an)
        p = V(*c) + n * rad * (1 - .08 * front) + ax * rng.uniform(-.3, .3)
        d = V(-.55 * (1 - front), 0, -1) + n * .10
        L = L0 * rng.uniform(.93, 1.07) * (.85 + .3 * front)
        w_ = skin(p, ["neck_01", "neck_02", "spine_03"], 2.5)[0]
        feather(p, n, d, L, L * .40, w_, lift=21, sink=1.0, bend=.12, soft=.45, wtip=skin(p + d * 4, ["ruff_f", "ruff_l", "ruff_r", "neck_01", "spine_03"], 3)[0])

# 腰から尾の根元へ、後ろへ流れる大きな羽
for i in range(15):
    t, a = rng.uniform(-.1, 1), rng.uniform(-1.9, 1.9)
    c = V(-15, 0, 35) * (1 - t) + V(-22.5, 0, 32.5) * t
    n = V(.0, math.sin(a), math.cos(a))
    p = c + n * (5.4 - 1.4 * t)
    feather(p, n, V(-1, .1 * math.sin(a), -.45), rng.uniform(8, 11), 3.6, skin(p, ["pelvis", "tail_01"], 3)[0], lift=14, wtip=skin(p + V(-6, 0, -3), ["pelvis", "tail_01", "tail_02"], 3)[0])

# ---------------------------------------------------------------- 足先（紺）
for front, (a, b, c, tp) in ((True, (ELB, WRI, BAL, .30)), (False, (KNE, HOC, BAH, .86))):
    top = a + (b - a) * (1 - (.38 if front else .02))
    f1 = lambda P: paw(P, top, b, c)
    lo, hi = np.minimum(np.minimum(top, b), c) - V(4, 4, 3.5), np.maximum(np.maximum(top, b), c) + V(7, 4, 3)
    Xp, Tp = surface(f1, lo, hi, .25, 420, sym=False)
    Xp[:, 2] = np.maximum(Xp[:, 2], 0)
    low = Xp[:, 2].min()
    for m, s in SIDES:
        names = [f"lowerarm_{s}", f"hand_{s}", f"fingers_{s}"] if front else [f"calf_{s}", f"foot_{s}", f"toes_{s}"]
        Xm = Xp * V(1, m, 1)

        def wf(P, names=names):
            W_ = skin(P, names, 1.0)
            return [w if p[2] > 1.6 else {names[1]: 1.0} if p[0] < (c[0] + 1.6) else {names[1]: .35, names[2]: .65} for p, w in zip(P, W_)]
        base(lambda P: f1(P * V(1, m, 1)), Xm, Tp if m > 0 else Tp[:, ::-1], NAVY, wf, soft=.06)
        # さかい目の白い羽。紺の上へ、ぎざぎざに長くかぶさる
        ax = norm(b - top) if front else norm(norm(c - b) + norm(b - a) * .35)      # 後ろは、かかとの角を包んで下へ流す
        o_ = top if front else b + V(.2, 0, .9)
        for i in range(11):
            an = 2 * math.pi * (i + rng.uniform(-.25, .25)) / 11
            e1 = norm(np.cross(ax, V(0, 1, 0)))
            n = e1 * math.cos(an) + np.cross(ax, e1) * math.sin(an)
            p = o_ + n * (1.75 if front else 1.9) - ax * rng.uniform(.0, 2.4)
            feather(SW(p, m), SW(n, m), SW(ax, m), rng.uniform(4.0, 7.6) * (1 if front else .85), rng.uniform(1.6, 2.3), skin(SW(p, m), names[:2], 1)[0], lift=5, bend=.06, sink=.15)
clock("paws")


HEAD_I = len(OUT.v)


# ---------------------------------------------------------------- 頭
HDW = lambda P: [{"head": 1.0}] * len(P)


def brow_w(p):
    """目の上の面は、眉の骨についていく"""
    q = V(p[0], abs(p[1]), p[2])
    d = min(np.linalg.norm(q - (CG["R1"] * (1 - t) + CG["R2"] * t)) for t in np.linspace(0, 1, 9))
    k = .85 * max(0, 1 - d / 2.6)
    if k < .03 or abs(p[1]) < .5:
        return {"head": 1.0}
    return {"head": 1 - k, "brow_l" if p[1] > 0 else "brow_r": k}


def lip_w(p, own):
    """口の角のまわりは、上あごも下あごも口の角の骨についていく"""
    k = .9 * max(0, 1 - np.linalg.norm((V(p[0], abs(p[1]), p[2]) - V(28.4, 3.3, 49.75)) * V(.8, 1, 1)) / 2.6)
    if k < .03:
        return own
    return {**{b: w * (1 - k) for b, w in own.items()}, "lip_l" if p[1] > 0 else "lip_r": k}


def planes(X_, T_, M_, w):
    """面を立てて見せる。1枚ごとに向きをそろえる"""
    ids = [OUT.vert(p, w(p)) for p in X_]
    for k, (t, mo) in enumerate(zip(T_, M_)):
        a, b, c = X_[t]
        fn = norm(np.cross(b - a, c - a))
        j = int(np.argmax(np.abs(fn)))
        r = .55 + .25 * rng.random()
        OUT.tri([ids[i] for i in t], MOUTH if mo else FUR, [fn] * 3, [(r, 0, 0)] * 3, [(X_[i][(j + 1) % 3] / 100 + r, X_[i][(j + 2) % 3] / 100) for i in t])


planes(HX_, HT_, HM_, lambda p: lip_w(p, brow_w(p)))
planes(JX_, JT_, JM_, lambda p: lip_w(p, {"jaw": 1.0}))
# 舌
TONG = lambda P: ell(P, (31.0, 0, 48.15), (3.3, 1.35, .45))
Xt, Tt = surface(TONG, (26, -3, 47), (36, 3, 49.5), .33, 130)
i0 = len(OUT.c)
base(TONG, Xt, Tt, MOUTH, lambda P: [{"tongue": 1.0} if p[0] > 30 else {"tongue": .5, "jaw": .5} for p in P], soft=.6)
OUT.c[i0:] = [[(r, 1, b, 1) for r, _, b, _ in c] for c in OUT.c[i0:]]
# 鼻
f_nose = lambda P: smin(.6, ell(P, (36.4, 0, 50.7), (1.15, 1.3, .85)), ell(P, (36.7, 0, 50.0), (.75, .65, .8)))
Xn, Tn = surface(f_nose, (34.5, -2, 48.5), (39, 2, 52.5), .28, 60)
base(f_nose, Xn, Tn, NAVY, HDW, soft=.1)

# 顔の中央は面だけ。額の上、ほおの後ろだけに、大きさのそろった羽を後ろ向きに重ねる
NOSE = V(38, 0, 50)
rows = []
for k, (x, ys) in enumerate(((25.0, (1.1, 3.3)), (23.4, (0, 2.3, 4.6)), (21.5, (1.2, 3.5, 5.6)), (19.4, (0, 2.4)), (17.2, (1.2, 3.5)), (15.0, (0, 2.4, 4.6)))):       # 額の上
    rows += [(V(x - .15 * y, y, 64), V(-1, .10 * y / 2.4, .0), 6.0) for y in ys]
for x, zs in ((19.6, (57.6, 55.4, 53.0, 50.6, 48.4)), (17.2, (56.4, 54.2, 51.8, 49.4))):                            # ほおの後ろ
    rows += [(V(x, 11, z), V(-1, .30, (z - 52.0) * .06), 6.5) for z in zs]
for p, d, L in rows:
    q, n = on_face(p if p[2] > 60 else p - V(0, 1.5, 0))
    for m in ((1,) if p[1] == 0 else (1, -1)):
        feather(SW(q, m), SW(n, m), SW(d, m), L * rng.uniform(.95, 1.05), 2.7, {"head": 1.0}, lift=7, sink=.25, ridge=.13, soft=.4, bend=.10, dark=.5)
# ほおの大きなとがり
for z, y, x, L, W_, dz in ((57.0, 7.6, 19.0, 7.0, 3.0, .34), (55.2, 8.6, 20.0, 9.5, 3.6, .14), (53.2, 9.2, 18.5, 12.5, 4.2, .02), (51.4, 9.9, 21.0, 9.0, 3.6, -.16), (50.0, 9.4, 18.5, 12.0, 4.2, -.30), (48.4, 8.6, 20.5, 9.0, 3.6, -.55), (47.2, 7.2, 18.5, 9.5, 3.6, -.78),
                          (52.9, 9.1, 22.0, 7.0, 3.0, -.05), (50.6, 9.2, 22.0, 7.5, 3.0, -.25), (48.7, 8.4, 22.0, 7.0, 2.8, -.55), (46.8, 5.2, 20.5, 7.5, 3.0, -1.0), (58.6, 7.2, 16.5, 8.0, 3.2, .30), (54.6, 7.6, 15.0, 9.5, 3.6, -.05), (51.0, 7.8, 15.0, 10.0, 3.8, -.45)):
    for m in (1, -1):
        feather(V(x, (y - 1.2) * m, z), V(.2, .9 * m, .1), V(-.72, .80 * m, dz * .8 + .10), L * 1.05, W_, {"head": 1.0}, lift=8, bend=.10, sink=.4, soft=.35)
# 耳のあいだの毛の束。そろえて後ろ上へ流す
for y, x, L, up in ((0, 20.5, 7.5, .35), (1.9, 19.8, 7.0, .35), (.9, 17.8, 8.0, .42), (2.8, 17.2, 7.0, .36), (0, 15.5, 8.0, .25), (2.0, 15.0, 7.5, .18)):
    for m in ((1,) if y == 0 else (1, -1)):
        q, n = on_face(V(x, y, 64))
        feather(SW(q, m), SW(n, m), V(-1, .08 * m * y, up), L, 2.9, {"head": 1.0}, lift=10 + 30 * up, sink=.4, soft=.4, bend=.08)
clock("head")


# ---------------------------------------------------------------- 目
def cap(center, pts, w, mat, cf, nf):
    """球の上の格子"""
    ids = [[OUT.vert(p, w(p) if callable(w) else w) for p in r] for r in pts]
    for i in range(len(pts) - 1):
        for j in range(len(pts[0]) - 1):
            for t in (((i, j), (i + 1, j), (i + 1, j + 1)), ((i, j), (i + 1, j + 1), (i, j + 1))):
                q = [pts[a][b] for a, b in t]
                fn = np.cross(q[1] - q[0], q[2] - q[0])
                if fn @ (q[0] - center) < 0:
                    t = t[::-1]
                OUT.tri([ids[a][b] for a, b in t], mat(i) if callable(mat) else mat, [nf(pts[a][b]) for a, b in t], [cf(a, b) for a, b in t], [(a * .01, b * .01) for a, b in t])


LID_AXIS = {}
for m, s in SIDES:
    c, D, U, VV = SW(EYE_C, m), SW(ED, m), SW(EU, m), SW(EVV, m)
    R_ = EYE_R
    pts = [[c + R_ * (D * math.cos(a) + (U * math.cos(b) + VV * math.sin(b)) * math.sin(a)) for b in np.linspace(0, 2 * math.pi, 19)] for a in np.radians([.1, 11, 22, 33, 44, 52])]
    cap(c, pts, {"head": 1.0}, EYE, lambda a, b: (a / 5, 0, 0), lambda p: norm(p - c))

    def spot(u, v, r, g, k=7):
        """光の粒。左右の目で同じ側に入る"""
        d0 = norm(D * R_ + V(0, 1, 0) * u + VV * v)
        e1 = norm(np.cross(d0, VV))
        e2 = np.cross(d0, e1)
        q = [c + norm(d0 * R_ + (e1 * math.cos(t) + e2 * math.sin(t)) * r) * (R_ + .05) for t in np.linspace(0, 2 * math.pi, k + 1)[:-1]]
        i = [OUT.vert(x, {"head": 1.0}) for x in q + [c + d0 * (R_ + .07)]]
        for j in range(k):
            t = (i[j], i[(j + 1) % k], i[k])
            a_, b_, c_ = (OUT.v[x] for x in t)
            if np.cross(b_ - a_, c_ - a_) @ d0 < 0:
                t = t[::-1]
            OUT.tri(t, EYE, [d0] * 3, [(0, g, 0)] * 3, [(0, 0)] * 3)
    spot(-.68, .42, .50, 1.0, 5)
    spot(.62, -.75, .24, .5, 5)
    # ふち取り。目の形にそった紺の線
    ring, hp = [], [CG[k] for k in HOLE] + [CG[HOLE[0]]]
    for j in range(len(hp) - 1):
        for t in (0, .5):
            h0 = hp[j] * (1 - t) + hp[j + 1] * t
            e_ = h0 - EYE_S
            dr = norm(EU * (e_ @ EU) * .45 + EVV * (e_ @ EVV))
            upper = j < 3
            q, _ = on_face(h0 + dr * (.34 if upper else .13))
            ring.append([SW(x, m) for x in (q + ED * .07, h0 + ED * .09, h0 - dr * .06 - ED * 1.5)])
    ring.append(ring[0])
    cap(c - D * 3, ring, brow_w, NAVY, lambda a, b: (0, 0, 0), lambda p: D)
    LID_AXIS[s] = (U, 1.0 if np.cross(D, VV) @ U > 0 else -1.0)
    at = lambda ph, th, r: c + r * ((D * math.cos(ph) + VV * math.sin(ph)) * math.sin(th) + U * math.cos(th))
    for name, a0, a1 in (("lid", 19, 109), ("lidlow", -29, -114)):
        bone(f"{name}_{s}", c, c + D * 5, "head")
        L_ = [[at(math.radians(a0 + (a1 - a0) * (i / 7 if i != 1 else .075)), math.radians(20 + 140 * j / 9), R_ + (.17 if name == "lid" else .09) + .02 * min(i, 2)) for j in range(10)] for i in range(8)]
        cap(c, L_, {f"{name}_{s}": 1.0}, lambda i: NAVY if i == 0 and name == "lid" else FUR, lambda a, b: (.5, 0, .1), lambda p: norm(p - c))
    # 眉。目の上の面そのものを動かして、表情を助ける
    Bp = EYE_S + V(0, 0, 3.1)
    bone(f"brow_{s}", SW(Bp - ED * 1.5, m), SW(Bp - ED * 1.5 + EVV * 3, m), "head")
clock("eyes")

# ---------------------------------------------------------------- 耳。くぼんだ大きな葉
EG = V(.80, .52, .0)
EG = norm(EG - EDIR * (EG @ EDIR))                      # 耳の穴の向き
ES = np.cross(EDIR, EG)                                # 外の縁の方
ES = ES if ES[1] > 0 else -ES
PROF_O = lambda s: np.interp(s, [0, .10, .30, .55, .80, 1], [4.0, 5.8, 7.6, 6.7, 2.9, 0])       # 外の縁までの幅
PROF_I = lambda s: np.interp(s, [0, .10, .30, .55, .80, 1], [3.8, 5.2, 6.2, 4.5, 1.9, 0])
CURL = lambda s: 1.2 * s * s                            # 先は少し外へ


def ear_pt(s, t, off=0.0):
    """s: 付け根 → 先、t: -1 内の縁 〜 1 外の縁"""
    w = PROF_O(s) if t > 0 else PROF_I(s)
    depth = .52 * (PROF_O(s) + PROF_I(s)) * .5 * (1 - abs(t) ** 1.8) + .5 * (1 - s)
    return EB - EDIR * 1.2 + EDIR * (ELEN + 1.2) * s + ES * (t * w + CURL(s)) - EG * (depth + off)


def in_ear(p):
    q = p - EB
    s = float(np.clip((q @ EDIR + 1.2) / (ELEN + 1.2), 0, 1))
    x = float(q @ ES) - CURL(s)
    w = PROF_O(s) if x > 0 else PROF_I(s)
    t = float(np.clip(x / max(w, .3), -.95, .95))
    low = (ear_pt(s, t) - EB) @ EG + .12
    return p + EG * max(0, low - q @ EG)


def ear_w(s, side):
    k = [f"ear_{side}_0{i}" for i in (1, 2, 3)]
    a = np.clip((s - .24) / .14, 0, 1)
    b = np.clip((s - .56) / .14, 0, 1)
    w = {k[0]: float(1 - a), k[1]: float(a * (1 - b)), k[2]: float(a * b)}
    w = {n: x for n, x in w.items() if x > .01}
    return {n: x / sum(w.values()) for n, x in w.items()}


SS, TT_ = np.array([0, .08, .17, .27, .37, .47, .57, .67, .76, .84, .91, .96, 1]), np.linspace(-1, 1, 9)
JIT = rng.normal(0, .16, (len(SS), len(TT_)))
JIT[:, [0, -1]] = 0
for m, sd_ in SIDES:
    for inner in (False, True):
        off = 0 if inner else .75
        G_ = [[OUT.vert(SW(ear_pt(s, t, (off * (1 - abs(t) ** 4) if not inner else 0) + JIT[i, j] * (1 if inner else -1) * (s < .99)), m), ear_w(s, sd_)) for j, t in enumerate(TT_)] for i, s in enumerate(SS)]
        cen = lambda s: SW(ear_pt(s, 0, 30 if not inner else -30), m)
        for i in range(len(SS) - 1):
            for j in range(len(TT_) - 1):
                quad = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
                tr = ((0, 1, 2), (0, 2, 3)) if (i + j) % 2 else ((0, 1, 3), (1, 2, 3))
                r = rng.random()
                for t in tr:
                    q = [quad[k] for k in t]
                    P3 = [OUT.v[G_[a][b]] for a, b in q]
                    fn = norm(np.cross(P3[1] - P3[0], P3[2] - P3[0]))
                    want = SW(EG, m) * (1 if inner else -1)
                    if fn @ want < 0:
                        q, fn = q[::-1], -fn
                    rim = (not inner) or (i <= 3 and j in (0, len(TT_) - 2))   # 付け根の縁は、後ろからも見えるので白
                    nn = norm(fn * .6 + want * .4)
                    OUT.tri([G_[a][b] for a, b in q], FUR if rim else SKY, [nn] * 3, [(r, .12 + .25 * SS[a], .35 * (1 - SS[a]) * (1 - abs(TT_[b]))) for a, b in q], [(TT_[b] * .06, SS[a] * .3) for a, b in q])
    # 内がわの明るい羽と、付け根の白い羽
    for k, (s, t, L, W_, mat) in enumerate(((.10, -.45, 11, 3.4, SKY), (.12, .05, 14, 3.8, SKY), (.10, .5, 12, 3.4, SKY), (.28, -.25, 10, 2.8, SKY), (.30, .38, 11, 3.0, SKY), (.45, .1, 9, 2.4, SKY),
                                            (.02, -.75, 8.5, 2.9, FUR), (.02, -.35, 7.5, 2.7, FUR), (.02, .1, 7.0, 2.7, FUR), (.02, .5, 7.5, 2.8, FUR), (.03, .85, 8.5, 2.9, FUR), (.15, -.95, 7.5, 2.2, FUR), (.16, .97, 8, 2.3, FUR), (.30, .98, 6.5, 1.9, FUR), (.32, -.98, 6, 1.7, FUR))):
        p = ear_pt(s, t, -.05)
        e_ = .06
        d = norm(ear_pt(min(s + e_, 1), t) - ear_pt(s, t))
        n = norm(EG - ES * t * .9)
        i0 = len(OUT.v)
        feather(SW(p, m), SW(n, m), SW(d, m), L, W_, ear_w(s, sd_), mat=mat, lift=5 if mat == SKY else 9, sink=.25, wtip=ear_w(min(s + L / ELEN * .7, 1), sd_), g=(.35, .8) if mat == SKY else (0, 1), dark=.45, bend=.02)
        if mat == SKY:                                   # 空色の羽が、くぼんだ耳を突き抜けて裏へ出ないように
            OUT.v[i0:] = [SW(in_ear(SW(v, m)), m) for v in OUT.v[i0:]]
    # 耳の裏の羽
    for i in range(54):
        s, t = rng.uniform(.0, .74) ** 1.1, rng.uniform(-.92, .92)
        p = ear_pt(s, t, .75 * (1 - abs(t) ** 4))
        n = norm(-EG + ES * t * 1.1)
        L = rng.uniform(4.0, 6.0) * (1 - .35 * s)
        feather(SW(p, m), SW(n, m), SW(EDIR + ES * t * -.10 * s, m), L, L * .44, ear_w(s, sd_), lift=5, sink=.2, wtip=ear_w(min(s + L / ELEN * .6, 1), sd_))
# 頭は体に比べて少し大きい。首の付け根を中心に広げる
HK = 1.13
HX = lambda p: HO + (p - HO) * HK
OUT.v[HEAD_I:] = [HX(p) for p in OUT.v[HEAD_I:]]
for k in list(BONES):
    if k.split("_")[0] in ("jaw", "tongue", "lip", "ear", "lid", "lidlow", "brow", "head"):
        h, t, p = BONES[k]
        BONES[k] = (HX(h), HX(t), p)
clock("ears")


# ---------------------------------------------------------------- 尾
def spline(P, t):
    """点を通る曲線。t は 0〜1"""
    P = np.asarray(P, float)
    x = np.clip(t, 0, 1) * (len(P) - 1)
    i = min(int(x), len(P) - 2)
    u = x - i
    g = lambda k: P[min(max(k, 0), len(P) - 1)]
    a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
    return .5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u ** 3)


def ribbon(P, hw, ht, n, wf, g=(0, 1), jag=.16, side=V(0, 1, 0), soft=.35, mat=SKY, s0=0.0):
    """風の帯。断面は薄いひし形で、縁をぎざぎざにちぎる"""
    rows = []
    for i in range(n + 1):
        s = s0 + (1 - s0) * i / n
        c, d = spline(P, s), norm(spline(P, min(s + .02, 1)) - spline(P, max(s - .02, 0)))
        up = norm(np.cross(side, d))
        sd_ = np.cross(d, up)
        a, b = hw(s) * (1 + (rng.uniform(-jag, jag) + (jag * .8 if i % 2 else -jag * .8)) * (0 < i < n)), hw(s) * (1 + (rng.uniform(-jag, jag) + (-jag * .8 if i % 2 else jag * .8)) * (0 < i < n))
        t = ht(s)
        k = rng.uniform(-.25, .25) * hw(s)
        ring = [up * a, up * a * .35 + sd_ * t, -up * b * .4 + sd_ * t * .85 + up * k * .3, -up * b, -up * b * .4 - sd_ * t * .85, up * a * .35 - sd_ * t]
        rows.append(([c + q for q in ring], s, c))
    W_ = [wf(c[None])[0] for _, _, c in rows]
    I = [[OUT.vert(p, w) for p in r] for (r, _, _), w in zip(rows, W_)]
    k = len(I[0])
    for i in range(n):
        for j in range(k):
            j2 = (j + 1) % k
            r = rng.random()
            quad = [(i, j), (i + 1, j), (i + 1, j2), (i, j2)]
            for t in (((0, 1, 2), (0, 2, 3)) if (i + j) % 2 else ((0, 1, 3), (1, 2, 3))):
                q = [quad[x] for x in t]
                P3 = [OUT.v[I[a][b]] for a, b in q]
                cr = np.cross(P3[1] - P3[0], P3[2] - P3[0])
                if np.linalg.norm(cr) < 1e-3:
                    continue
                fn, out = norm(cr), np.mean(P3, 0) - (rows[i][2] + rows[i + 1][2]) / 2
                if fn @ out < 0:
                    q, fn = q[::-1], -fn
                nn = norm(fn * (1 - soft) + norm(out) * soft)
                OUT.tri([I[a][b] for a, b in q], mat, [nn] * 3, [(r, g[0] + (g[1] - g[0]) * rows[a][1], 0) for a, b in q], [(b * .02, rows[a][1] * .5) for a, b in q])


TB = [f"tail_0{i}" for i in range(1, 7)] + ["wind_a_01", "wind_a_02"]
TW = lambda P: skin(P, TB, 2.2)
hw_main = lambda s: float(np.interp(s, [0, .10, .22, .36, .50, .60, .68, .78, .90, 1], [3.2, 3.8, 5.4, 8.4, 8.4, 6.8, 5.0, 4.7, 3.5, 0]))
ht_main = lambda s: float(np.interp(s, [0, .22, .50, .70, 1], [3.1, 3.4, 2.9, 1.8, 0]))
i0 = len(OUT.m)
ribbon(TP, hw_main, ht_main, 20, TW, g=(.25, 1), jag=.10, soft=.2)
OUT.m[i0:i0 + 36] = [FUR] * 36                           # 付け根は白い羽の下地。すき間から空色を見せない
ribbon(WB, lambda s: float(np.interp(s, [0, .3, .7, 1], [3.6, 3.6, 2.3, 0])), lambda s: 1.7 * (1 - s) + .1, 11, lambda P: skin(P, ["tail_03", "tail_04", "wind_b_01", "wind_b_02"], 2), g=(.45, 1))
ribbon(WC, lambda s: float(np.interp(s, [0, .3, .7, 1], [3.8, 3.5, 2.5, 0])), lambda s: 1.7 * (1 - s) + .1, 11, lambda P: skin(P, ["tail_04", "tail_05", "wind_c_01", "wind_c_02"], 2), g=(.45, 1))
# 横へ流れる細い帯
for P_, h in (([(-30, 2.5, 27), (-38, 4.4, 20.5), (-46, 5, 15.5), (-53, 4.4, 14)], 2.5), ([(-32, -2.5, 28), (-41, -4.6, 31.5), (-46, -4.8, 38.5), (-45, -3.8, 45.5)], 2.3), ([(-44, -2, 27), (-52, -4.4, 26), (-60, -5, 29.5), (-66, -4.4, 35)], 2.0),
              ([(-47, 2, 30), (-46.5, 3.6, 38), (-43.5, 3.6, 45), (-43, 2.6, 52)], 2.0)):
    ribbon(np.array(P_, float), lambda s, h=h: h * float(np.interp(s, [0, .35, .8, 1], [.9, 1, .5, 0])), lambda s: .9 * (1 - s) + .1, 8, TW, g=(.5, 1))
# 根元の白い羽が、風の帯へ変わっていく
for i in range(88):
    s = rng.uniform(.0, .30) ** 1.0
    a = rng.uniform(0, 2 * math.pi)
    c, d = spline(TP, s), norm(spline(TP, s + .02) - spline(TP, max(s - .02, 0)))
    up = norm(np.cross(V(0, 1, 0), d))
    n = norm(up * math.cos(a) * 1.0 + np.cross(d, up) * math.sin(a))
    p = c + up * math.cos(a) * hw_main(s) * .85 + np.cross(d, up) * math.sin(a) * ht_main(s) * .95
    L = rng.uniform(7, 10.5) * (1 + s)
    feather(p, n, d, L, L * .36, TW(p)[0], lift=rng.uniform(8, 17), wtip=TW(p + d * L * .6)[0], soft=.45)
# 風の羽
for i in range(46):
    s = rng.uniform(.24, .66)
    a = rng.uniform(0, 2 * math.pi)
    c, d = spline(TP, s), norm(spline(TP, min(s + .02, 1)) - spline(TP, s - .02))
    up = norm(np.cross(V(0, 1, 0), d))
    k = rng.uniform(.3, 1.0)
    p = c + up * math.cos(a) * hw_main(s) * k * .9 + np.cross(d, up) * (1 if math.sin(a) > 0 else -1) * ht_main(s) * (1 - .75 * k * abs(math.cos(a))) * .9
    n = norm(up * math.cos(a) * k * .8 + np.cross(d, up) * (1 if math.sin(a) > 0 else -1) * .8)
    L = rng.uniform(8, 13) * (1 - .35 * s)
    feather(p, n, d + up * math.cos(a) * .18, L, L * .34, TW(p)[0], mat=SKY, lift=rng.uniform(5, 14), wtip=TW(p + d * L * .6)[0], g=(.35 + .4 * s, .7 + .3 * s), dark=.35, soft=.4, bend=.02)
# 離れて流れるかけら
for c, d, L, W_, b in (((-58.5, -.5, 50.5), (-1, 0, -.35), 6.2, 3.2, "wind_a_02"), ((-67.5, -.6, 51.5), (-.6, 0, -.9), 4.4, 2.0, "wind_a_02"), ((-44.5, 0, 59.5), (.5, 0, .9), 4.2, 1.8, "wind_a_01"), ((-68, 2.4, 31.5), (-.45, 0, .9), 5.0, 2.2, "wind_b_02"),
                       ((-58, 3, 14.5), (-.95, 0, .05), 4.6, 1.8, "wind_b_01"), ((-66.5, -2, 51.5), (.1, 0, 1), 4.6, 2.0, "wind_c_02"), ((-70, -3.6, 41), (-.3, 0, 1), 3.4, 1.5, "wind_c_02")):
    c, d = V(*c), norm(V(*d))
    P_ = np.array([c, c + d * L * .35 + V(0, .3, .5), c + d * L * .7 + V(0, .2, .4), c + d * L])
    ribbon(P_, lambda s: W_ * .5 * float(np.interp(s, [0, .35, 1], [0, 1, 0])), lambda s: .45 * math.sin(math.pi * min(max(s, .02), .98)) + .02, 4, lambda P: [{b: 1.0}] * len(P), g=(.7, 1), jag=.1)
clock("tail")

# 頭の後ろから首の後ろへ、下へ流れる羽。丸い下地をかくす（ほかの羽の乱数を変えないよう、最後に足す）
for k, (z, ys) in enumerate(((59.0, (0, 2.3, 4.4)), (57.0, (1.2, 3.5, 5.6)), (55.0, (0, 2.4, 4.7, 6.6)), (53.0, (1.2, 3.6, 5.8)), (51.0, (0, 2.4, 4.7, 6.6)), (49.0, (1.2, 3.5, 5.6)), (47.2, (0, 2.3, 4.4)))):
    for y in ys:
        for m in ((1,) if y == 0 else (1, -1)):
            q, n = on_face(V(4, y * 1.15, z))
            i0 = len(OUT.v)
            feather(SW(q, m), SW(n * V(1, 1, .6), m), V(-.30, .10 * m * y / 4, -1), rng.uniform(6.6, 7.8), 3.3, {"head": 1.0}, lift=11, sink=.35, ridge=.15, soft=.42, bend=.10, dark=.5)
            OUT.v[i0:] = [HX(v) for v in OUT.v[i0:]]
NA, NZ = V(14, 0, 38), HO + V(0, 0, 1)
for k, (t, L) in enumerate(((.86, 8.0), (.68, 8.5), (.50, 9.0), (.32, 9.5), (.14, 9.5), (-.04, 9.5))):
    ax = norm(NZ - NA)
    e1 = norm(np.cross(ax, V(0, 1, 0)))
    e1 = e1 if e1[0] < 0 else -e1                       # 後ろ
    for i in range(-3, 4):
        an = math.radians(33 * (i + .5 * (k % 2)) + rng.uniform(-4, 4))
        n = e1 * math.cos(an) + V(0, 1, 0) * math.sin(an)
        p = NA + (NZ - NA) * t + n * (6.2 - 1.6 * t) * .97
        w_ = skin(p, ["neck_01", "neck_02", "spine_03"], 2.5)[0]
        feather(p, n, -ax + V(-.25, 0, 0), L * rng.uniform(.94, 1.06), 3.7, w_, lift=12, sink=.7, bend=.10, soft=.42, wtip=skin(p - ax * 5, ["neck_01", "neck_02", "spine_03", "spine_02"], 3)[0])


# ---------------------------------------------------------------- 材質（見本）。UE の材質は別に作る
def make_materials():
    ms = []
    for name in MATS:
        m = bpy.data.materials.new(name)
        if m.node_tree is None:
            m.use_nodes = True
        nt = m.node_tree
        N_, L = nt.nodes.new, nt.links.new
        bs = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
        att, sep = N_("ShaderNodeVertexColor"), N_("ShaderNodeSeparateColor")
        att.layer_name = "Col"
        L(att.outputs[0], sep.inputs[0])
        R, G, B = sep.outputs

        def mth(op, *a):
            q = N_("ShaderNodeMath")
            q.operation = op
            for i, x in enumerate(a):
                if isinstance(x, (int, float)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[0]

        def mix(f, a, b):
            q = N_("ShaderNodeMix")
            q.data_type = "RGBA"
            for i, x in ((0, f), (6, a), (7, b)):
                if isinstance(x, (int, float, tuple)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[2]
        uv, mp, no = N_("ShaderNodeUVMap"), N_("ShaderNodeMapping"), N_("ShaderNodeTexNoise")
        uv.uv_map = "UVMap"
        mp.inputs["Scale"].default_value = (150, 9, 1)                # 羽の向きにのびた細い筋
        L(uv.outputs[0], mp.inputs[0])
        L(mp.outputs[0], no.inputs["Vector"])
        no.inputs["Scale"].default_value, no.inputs["Detail"].default_value = 1, 4
        streak = no.outputs[0]
        if name == "M_Fox_Fur":
            col = mix(mth("ADD", mth("MULTIPLY", R, .5), mth("MULTIPLY", streak, .55)), (.42, .44, .49, 1), (.70, .70, .69, 1))
            col = mix(mth("MULTIPLY", B, .75), col, (.22, .29, .42, 1))
            bs.inputs["Roughness"].default_value = .85
        elif name == "M_Fox_Sky":
            col = mix(mth("ADD", mth("MULTIPLY", R, .28), mth("ADD", mth("MULTIPLY", G, .55), mth("MULTIPLY", mth("SUBTRACT", streak, .5), .5))), (.085, .25, .56, 1), (.50, .76, .95, 1))
            col = mix(mth("MULTIPLY", B, .6), col, (.05, .14, .36, 1))
            bs.inputs["Roughness"].default_value = .7
        elif name == "M_Fox_Navy":
            col = mix(mth("ADD", mth("MULTIPLY", R, .6), mth("MULTIPLY", streak, .4)), (.008, .012, .045, 1), (.028, .040, .115, 1))
            bs.inputs["Roughness"].default_value = .6
        elif name == "M_Fox_Eye":
            col = mix(R, (.006, .014, .065, 1), (.022, .060, .22, 1))
            bs.inputs["Roughness"].default_value = .22
            bs.inputs["Coat Weight"].default_value = .25
            bs.inputs["Emission Color"].default_value = (.85, .93, 1, 1)
            L(mth("MULTIPLY", G, .9), bs.inputs["Emission Strength"])     # うるみの光の粒だけ
        else:
            col = mix(G, (.045, .012, .018, 1), (.42, .13, .13, 1))
            bs.inputs["Roughness"].default_value = .5
        L(col, bs.inputs["Base Color"])
        if name in ("M_Fox_Fur", "M_Fox_Sky"):
            bp = N_("ShaderNodeBump")
            bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .35, .15
            L(streak, bp.inputs["Height"])
            L(bp.outputs[0], bs.inputs["Normal"])
            bs.inputs["Specular IOR Level"].default_value = .2
        m.diffuse_color = {"M_Fox_Fur": (.85, .85, .85, 1), "M_Fox_Sky": (.4, .65, .9, 1)}.get(name, (.02, .03, .1, 1))
        ms.append(m)
    return ms


# ---------------------------------------------------------------- 向きを、龍と同じ -Y 向きへ回し、Blender の物にする
Q3 = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]], float)
AB = BONES
BONES = {k: (Q3 @ h, Q3 @ t, p) for k, (h, t, p) in AB.items()}
sc.unit_settings.system, sc.unit_settings.scale_length, sc.unit_settings.length_unit = "METRIC", .01, "CENTIMETERS"
sc.render.fps = 30
me = bpy.data.meshes.new("SK_Ally_Kogitsune")
me.from_pydata([tuple(Q3 @ p) for p in OUT.v], [], OUT.f)
ob = bpy.data.objects.new("SK_Ally_Kogitsune", me)
sc.collection.objects.link(ob)
for m in make_materials():
    me.materials.append(m)
me.polygons.foreach_set("material_index", OUT.m)
me.polygons.foreach_set("use_smooth", [True] * len(OUT.f))
me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(OUT.uv, np.float32).ravel())
me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER").data.foreach_set("color", np.array(OUT.c, np.float32).ravel())
me.normals_split_custom_set([tuple(Q3 @ n) for t in OUT.n for n in t])
for g in BONES:
    ob.vertex_groups.new(name=g)
for i, w in enumerate(OUT.w):
    for b, k in w.items():
        ob.vertex_groups[b].add([i], k, "REPLACE")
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
    e.align_roll(Vector((0, 0, 1)) if abs((t - h)[2]) < .9 * np.linalg.norm(t - h) else Vector((0, -1, 0)))
bpy.ops.object.mode_set(mode="OBJECT")
arm.display_type = "STICK"
ob.parent = rig
ob.modifiers.new("Armature", "ARMATURE").object = rig

# ---------------------------------------------------------------- 姿勢（動きではなく、止まった姿だけ）
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"
RY = lambda a: Matrix.Rotation(a, 3, "Y")
RD = lambda x=0, y=0, z=0: (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y") @ Matrix.Rotation(math.radians(x), 3, "X"))
ROT = lambda ax, a: Matrix.Rotation(math.radians(a), 3, Vector(ax))


def blink(a, side="lr", low=0, droop=0):
    """上のまぶたを a 度下ろし、下のまぶたを low 度上げる。droop: 目じりの側を下げる。閉じきりは a=35, low=9 ほど"""
    o = {}
    for s in side:
        t, sg = LID_AXIS[s]
        o[f"lid_{s}"] = ROT(SW(ED, 1 if s == "l" else -1), -droop * (1 if s == "l" else -1)) @ ROT(t, -a * sg)
        o[f"lidlow_{s}"] = ROT(t, low * sg)
    return o


def ears(side, back=0, out=0, twist=0, bend=0):
    """back: 後ろへ寝かせる、out: 外へ倒す、twist: 穴を外へ向ける、bend: 先へ行くほど曲がる"""
    m = 1 if side == "l" else -1
    R_ = RD(-out * m, -back, 0) @ ROT(SW(EDIR, m), twist * m)
    b = ROT(SW(ES, m) * V(1, 1, 1), bend * m)
    return {f"ear_{side}_01": R_, f"ear_{side}_02": b, f"ear_{side}_03": b}


def brow(up=0, sad=0):
    """sad: 目がしらを上げて八の字にする"""
    o = {}
    for m, s in SIDES:
        o[f"brow_{s}"] = ROT(SW(ED, m), -sad * m)
    return o, {f"brow_{s}": (0, 0, up) for _, s in SIDES}


def leg(at, up, lo, end, dx, dz, tilt, bend):
    """足首を、元の場所から dx 前、dz 上へ置く。tilt: 足の裏の傾き（正でかかとが上がる）"""
    xz = lambda p: np.array((p[0], p[2]))
    A_, B_, C_ = xz(AB[up][0]), xz(AB[lo][0]), xz(AB[end][0])
    l1, l2 = np.linalg.norm(B_ - A_), np.linalg.norm(C_ - B_)
    S = xz(at)
    d = C_ + np.array((dx, dz)) - S
    D = min(np.linalg.norm(d), (l1 + l2) * .999)
    an = lambda v: math.atan2(v[1], v[0])
    th = an(d) + math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1)) * bend
    K = S + l1 * np.array((math.cos(th), math.sin(th)))
    W_ = S + d / np.linalg.norm(d) * D
    return {up: RY(an(B_ - A_) - th), lo: RY(an(C_ - B_) - an(W_ - K)), end: RY(math.radians(tilt))}


def pose(name, feet=(), rel=None, mv=None):
    """feet: (足の名前, 付け根の骨の前後の移動, 上下の移動, かかとの傾き)。rel: 親に対する回転、mv: 親の向きでの骨の移動"""
    rel, mv = rel or {}, {k: Vector(v) for k, v in (mv or {}).items()}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    rot, loc = {}, {}
    q3 = Matrix(Q3.tolist())
    tn = lambda r: q3 @ r @ q3.transposed()
    for n, (h, t, p) in AB.items():
        b, pb = arm.bones[n], rig.pose.bones[n]
        par = rot.get(p, Matrix.Identity(3))
        o = mv.get(n, Vector())
        loc[n] = (loc[p] + par @ (Vector(h - AB[p][0]) + o)) if p else Vector(h) + o
        for (up, lo, end, bend), dx, dz, tilt in feet:
            if n == up:
                rot.update(leg(loc[n], up, lo, end, dx, dz, tilt, bend))
        if n not in rot:
            rot[n] = par @ rel.get(n, Matrix.Identity(3))
        r = b.matrix_local.to_3x3()
        pb.rotation_quaternion = (r.inverted() @ tn(par).inverted() @ tn(rot[n]) @ r).to_quaternion()
        pb.location = r.inverted() @ q3 @ o
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


AL, AR = (("upperarm_" + s, "lowerarm_" + s, "hand_" + s, -1) for s in "lr")
LL, LR_ = (("thigh_" + s, "calf_" + s, "foot_" + s, 1) for s in "lr")
B0, B0M = brow(.25, 12)
# 右の前足をひょいと上げ、首をかしげてこちらを見る。左の耳は立て、右の耳は外へ開いて、よその音も聞いている
STAND = pose("Stand", [(AL, 1.0, 0, 0), (AR, 3.5, 7.5, 62), (LL, -2.5, 0, 0), (LR_, 3.0, 0, 0)],
             {"pelvis": RD(0, 1, 0), "spine_02": RD(0, -1, 3), "spine_03": RD(0, -2, 4), "neck_01": RD(0, -3, 9), "neck_02": RD(0, 2, 11), "head": RD(5, 4, 16), "jaw": RD(0, 7), "fingers_r": RD(0, 12),
              **ears("l", back=2, out=-4), **ears("r", back=12, out=24, twist=14, bend=3), "tail_01": RD(0, 2, 3), "tail_03": RD(0, 0, 4), **B0}, {**B0M})
tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, OUT.m.count(i))
assert all(0 < len(w) <= 4 and abs(sum(w.values()) - 1) < 1e-3 for w in OUT.w)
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
os.replace(tmp, os.path.join(DEST, "kogitsune.fbx"))

# 骨が動きに足りるかを確かめる姿勢。FBX には入れない
FOUR = [(AL, 1.0, 0, 0), (AR, -1.5, 0, 0), (LL, -2.5, 0, 0), (LR_, 2.0, 0, 0)]
bR, mR = brow(.1, 0)
pose("TestRef", [(AL, 1.0, 0, 0), (AR, 3.5, 7.5, 62), (LL, -2.5, 0, 0), (LR_, 3.0, 0, 0)], {"spine_03": RD(0, -2, 8), "neck_01": RD(0, -3, 24), "neck_02": RD(0, 2, 26), "head": RD(-4, 6, 36), "jaw": RD(0, 11), "fingers_r": RD(0, 12),
                     **ears("r", back=0, out=0), **ears("l", back=6, out=34, twist=-10), **bR}, mR)      # 設定画と同じ向き
b1, m1 = brow(.7, -2)
pose("TestTalk", FOUR, {"neck_01": RD(0, -4, 6), "neck_02": RD(0, 0, 6), "head": RD(-6, -3, 8), "jaw": RD(0, 24), "tongue": RD(0, -6), **ears("l", back=-4, out=-4), **ears("r", back=4, out=10, twist=40), **b1, **blink(0, low=5), "tail_02": RD(0, 8), "tail_04": RD(0, 8)}, {**m1, "lip_l": (-.2, .2, .35), "lip_r": (-.2, -.2, .35)})
b2, m2 = brow(.5, 42)
pose("TestSad", FOUR, {"pelvis": RD(0, 1), "neck_01": RD(0, 15), "neck_02": RD(0, 12, 3), "head": RD(5, -23, 5), **ears("l", back=52, out=66, twist=-10, bend=-5), **ears("r", back=56, out=72, twist=-10, bend=-5), **b2, **blink(15, low=0, droop=34),
                       "tail_01": RD(0, -6), "tail_02": RD(0, 4), "tail_03": RD(0, -24), "tail_04": RD(0, -38), "tail_05": RD(0, -26), "tail_06": RD(0, -8)}, {"pelvis": (0, 0, -2.0), "lip_l": (.4, 0, -1.7), "lip_r": (.4, 0, -1.7), **m2})
b3, m3 = brow(.7, 6)
pose("TestHop", [(AL, 3, 17, 40), (AR, 6, 14, 25), (LL, 9, 7.5, 20), (LR_, 6, 6, 30)], {"pelvis": RD(0, -17), "spine_02": RD(0, 5), "spine_03": RD(0, 6), "neck_01": RD(0, 10), "neck_02": RD(0, 6), "head": RD(0, 4), "jaw": RD(0, 20), "fingers_l": RD(0, 20), "fingers_r": RD(0, 20),
                     **ears("l", back=38, out=12, twist=10), **ears("r", back=42, out=16, twist=10), **b3, **blink(-3), "tail_01": RD(0, 20), "tail_02": RD(0, 14), "tail_03": RD(0, 8)}, {"pelvis": (-4, 0, 11), **m3})
rig.animation_data.action = STAND
sc.frame_set(0)
scrub()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "kogitsune.blend"))
clock("DONE")
