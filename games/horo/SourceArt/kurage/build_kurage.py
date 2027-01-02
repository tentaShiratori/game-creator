"""霧のクラゲ（2章の敵）のモデルと骨を最初から作り直す。

  blender --background --factory-startup --python build_kurage.py [-- 出力先]

出力: kurage.blend と kurage.fbx（このファイルと同じフォルダ）。続けて anim_kurage.py を動かすと、動きの入った kurage.fbx になる。
単位は cm、床の上の、体の真下が原点。Blender では -Y を向く（UE では +Y。左は +X。猟犬と同じ）。

形: 細長い石の板11枚が、とがった頂の下のちょうつがいから下がる。閉じる（開き25度）と、すき間なく並んで、まっすぐな円すいになる。
  板のまん中より下に、正円の穴が1つずつ。全部同じ高さ。穴は先細りの暗いくぼみで、板の裏では、石が不ぞろいに浅く盛り上がる
  板と板の間には、霧の膜が張る（板の動きで伸び縮みする。閉じると、内側へたたまれる）
  傘の内側に、大きく割れた石のつぼみ（core、弱点）。閉じている間は見えない
  触手7本は、先の刃までつながった固い石の帯（M_Kurage_Ash）。縁だけに、霧に溶ける薄いひれ（M_Kurage_Mist）が付く。奥の細い3本（wisp）は、先へ行くほど全体が霧に溶ける

材質: M_Kurage_Ash（石と灰）、M_Kurage_Hole（穴の中）、M_Kurage_Crack（弱点の割れ目の黒）、M_Kurage_Mist（触手の縁、細い触手、膜。両面、透ける）
頂点カラー "Col"（マスク。色ではない。猟犬と同じ約束）:
  R = 面ごとの乱数 0〜0.9。面取り（欠けて明るい縁）だけは 1。穴の底だけは 0
  G = 灰に乾いた度合い、B = ひびと、体の中の暗がり
  A = 濃さ。1 = 固い石、0 = 霧に溶けきった所（M_Kurage_Mist だけが 1 より小さい）
UV:
  UVMap  箱投影で、100cm で 1 周
  Thin   U = 板のふちの薄さ（0 = 厚い、1 = ふち。1 に近いほど透けさせる）、V = 触手の付け根 0 → 先 1
  Part   U = (部分の番号 + 0.5) / 16、V = その部分の中で崩れる順（0 が先）。番号: 0 芯と頂、1〜11 板、12 触手、13 膜
"""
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
rng = np.random.default_rng(11)
V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)
smooth = lambda x: (lambda t: t * t * (3 - 2 * t))(min(1, max(0, x)))
MATS = ["M_Kurage_Ash", "M_Kurage_Hole", "M_Kurage_Crack", "M_Kurage_Mist"]
ASH, HOLE, CRACK, MIST = range(4)
CORE_, TENT_, FILM_ = 0, 12, 13

# ---------------------------------------------------------------- 大きさと骨
APEX = V(0, 0, 262)                     # ちょうつがいの高さ
HINGE_R = 2.5
BIND = 25.0                             # 組むときの、板の開き（軸からの角度）。閉じた姿と同じ。この角度で、板がすき間なく並ぶ
OPEN = 33.0                             # 漂うときの開き。幅が約1.5mになる
NP, NT = 11, 7                          # 板、触手の数
LEN = [149, 142, 147, 140, 150, 143, 146, 141, 148, 142, 145]                  # 板の長さ。先だけ、少し不ぞろい
WS = 117                                # いちばん広い所
HS, HR, HDEP = 97.0, 7.1, 5.2                             # 穴の場所（ちょうつがいから）、半径、深さ
BONES = {}


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def frame(phi, th=BIND):
    """板の向き。(下へ, 横, 外向き, ちょうつがい)"""
    r, t, z = V(math.sin(phi), -math.cos(phi), 0), V(math.cos(phi), math.sin(phi), 0), V(0, 0, 1)
    a = math.radians(th)
    return -z * math.cos(a) + r * math.sin(a), t, r * math.cos(a) + z * math.sin(a), APEX + r * HINGE_R


PHI = [2 * math.pi * i / NP for i in range(NP)]
bone("root", (0, 0, 0), (0, 0, 20), None)
bone("pelvis", (0, 0, 202), (0, 0, 227), "root")
bone("crown", APEX + V(0, 0, -14), APEX + V(0, 0, 6), "pelvis")
bone("core", APEX + V(0, 0, -16), APEX + V(0, 0, -58), "crown")
for i, f in enumerate(PHI):
    s, t, n, o = frame(f)
    bone(f"plate_{i + 1}", o, o + s * 115, "crown")
    bone(f"plate_tip_{i + 1}", o + s * 115, o + s * LEN[i], f"plate_{i + 1}")
    bone(f"film_{i + 1}", o, o + s * 40, f"plate_{i + 1}")                     # 霧の膜。板といっしょに動く。大きさを 0 にすると、膜が頂へ縮んで消える
ROOT_Z = APEX[2] - 60
TENT = []                               # (名前, 向き, 付け根, 節の数, 節の長さ, 半分の幅, 先のかけら)
for i in range(NT):
    TENT.append((f"tentacle_{i + 1}", 2 * math.pi * (i + .5) / NT, 14.5, 6, (30.5, 28.5, 30, 27.5, 31, 28, 29.5)[i], (6.4, 5.7, 6.6, 5.8, 6.3, 5.6, 6.1)[i], True))
for i in range(3):
    TENT.append((f"wisp_{i + 1}", 2 * math.pi * (i + .3) / 3, 4.0, 5, 29, 5.2, False))
for name, f, r0, k, L, *_ in TENT:
    r = V(math.sin(f), -math.cos(f), 0)
    d = norm(V(0, 0, -1) + r * .14)
    p = V(0, 0, ROOT_Z) + r * r0
    for j in range(k):
        bone(f"{name}_{j + 1:02d}", p + d * L * j, p + d * L * (j + 1), "core" if j == 0 else f"{name}_{j:02d}")


# ---------------------------------------------------------------- 面をためる所
class Out:
    def __init__(s):
        s.v, s.w, s.f, s.m, s.n, s.c, s.u, s.p = [], [], [], [], [], [], [], []

    def vert(s, p, w):
        s.v.append(tuple(p))
        s.w.append({k: x for k, x in w.items() if x > .004})
        return len(s.v) - 1

    def face(s, ids, mat, want, cols, thin=None, part=(0, .5)):
        """want: 外向き。cols: 頂点ごとの色。thin: 頂点ごとの (薄さ, 触手の長さ)。part: (番号, 崩れる順) か、頂点ごとの列"""
        cols = [cols] * len(ids) if isinstance(cols[0], (int, float)) else list(cols)
        thin = [(0, 0)] * len(ids) if thin is None else list(thin)
        part = [part] * len(ids) if isinstance(part[0], (int, float)) else list(part)
        n = newell(np.array([s.v[i] for i in ids]))
        if n @ want < 0:
            ids, cols, thin, part, n = ids[::-1], cols[::-1], thin[::-1], part[::-1], -n
        s.f.append(list(ids)), s.m.append(mat), s.n.append(n), s.c.append(cols), s.u.append(thin), s.p.append(part)


def newell(P):
    Q = np.roll(P, -1, 0)
    return norm(np.cross(P, Q).sum(0))


OUT = Out()


# ---------------------------------------------------------------- 板。平らな面に割り、面の間を欠けた縁でつなぐ
def clip(poly, p, n):
    """凸多角形の、(x-p)·n <= 0 の側"""
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        da, db = (a - p) @ n, (b - p) @ n
        if da <= 0:
            out.append(a)
        if da * db < 0:
            out.append(a + (b - a) * da / (da - db))
    return out


def cells(outline, sites, merge=1.5):
    polys = []
    for i, s in enumerate(sites):
        P = [np.array(q) for q in outline]
        for j, t in enumerate(sites):
            if i != j and len(P):
                P = clip(P, (s + t) / 2, norm(t - s))
        polys.append(P)
    X, out = [], []
    for P in polys:
        ids = []
        for q in P:
            k = next((k for k, x in enumerate(X) if np.linalg.norm(x - q) < merge), None)
            if k is None:
                X.append(q)
                k = len(X) - 1
            if k not in ids:
                ids.append(k)
        out.append(ids)
    return np.array(X), out


def inset(P, w):
    """凸多角形を w だけ内へ縮める"""
    k, out = len(P), []
    c = P.mean(0)
    for i in range(k):
        a, b, d = P[i - 1], P[i], P[(i + 1) % k]
        e1, e2 = norm(a - b), norm(d - b)
        s = abs(e1[0] * e2[1] - e1[1] * e2[0])
        o = (e1 + e2) * w / max(s, .35)
        out.append(b + o * min(1, .42 * min(np.linalg.norm(a - b), np.linalg.norm(d - b), 2 * np.linalg.norm(c - b)) / (np.linalg.norm(o) + 1e-9)))
    return np.array(out)


def tile(s):
    """閉じたときに、となりとちょうど並ぶ、板の半分の幅"""
    return max(.8, (HINGE_R + s * math.sin(math.radians(BIND)) - 2.6 * smooth(s / 90)) * math.tan(math.pi / NP) - .38)


def plate(i):
    S, T, N_, O = frame(PHI[i])
    L, W, W0 = LEN[i], tile(WS), .8
    side = 1 if i % 2 else -1
    outline = [V(-W0, -2), V(W0, -2), V(tile(60), 60), V(W, WS), V(W * .93, WS + 5), V(W * .50 + side * .5, L - 11), V(side * .8 + .35, L), V(side * .8 - .35, L), V(-W * .50 + side * .5, L - 11), V(-W * .93, WS + 5), V(-W, WS), V(-tile(60), 60)]
    no = len(outline)
    hc = V(0, HS)
    R7 = HR + 2.3
    st = [hc] + [hc + V(math.cos(q), math.sin(q)) * 2 * R7 * rng.uniform(1, 1.05) for q in (np.arange(7) / 7 * 2 * math.pi + math.pi / 2 + rng.uniform(-.3, .3))]
    s, odd = 4.0, i % 2
    while s < L:
        wd = tile(s) if s < WS else W * (L - s) / (L - WS)
        n = 1 if wd < 4.2 else 2
        for m in range(n):
            q = V(((m + .5) / n * 2 - 1) * wd + rng.normal(0, .12 * wd), s + (2.6 if (m + odd) % 2 else -2.6) * (n > 1) + rng.uniform(-2, 2))
            if np.linalg.norm(q - hc) > R7 * 2.25:
                st.append(q)
        s += 9.5 if s < 60 else 10.5
        odd += 1
    X, C = cells(outline, st, .7)
    C = [c for c in C if len(c) > 2]
    edge = lambda q: min(abs((q - outline[k]) @ norm(V(-(outline[(k + 1) % no] - outline[k])[1], (outline[(k + 1) % no] - outline[k])[0]))) for k in range(no))
    rim = {k for k, x in enumerate(X) if edge(x) < 1e-3}
    for k in rim:                                                       # 欠けたふち
        if 20 < X[k][1] < L - 3:
            X[k] = X[k] + V(-np.sign(X[k][0]) * min(1.6, abs(rng.normal(0, .16 if X[k][1] < WS else .7))), rng.normal(0, .5))
    bow = lambda q: .9 - .20 * abs(q[0]) - .013 * q[0] ** 2                                    # まっすぐな板。まん中に低い稜線、両わきは溝へ落ちる
    thick = lambda q, e: (.9 + (1.0 + 1.8 * smooth(e / 5)) * smooth(q[1] / 50)) * (1 - .6 * smooth((q[1] - WS + 4) / 22))
    P3 = lambda q, h: O + S * q[1] + T * q[0] + N_ * h
    bend = lambda s: smooth((s - 112) / 9)
    wt = lambda s: {f"plate_{i + 1}": 1 - bend(s), f"plate_tip_{i + 1}": bend(s)}
    dry = lambda q: float(np.clip(1.0 - (np.linalg.norm(q - hc) - HR - 1) / 9, 0, 1)) * .16 + .52 * max(0, (q[1] - 62) / (L - 62)) ** 1.3 + .12        # 穴のまわりと、板の先ほど、なだらかに白く乾く
    th = lambda q: ((1 - smooth((edge(q) - .1) / 4.5)) * smooth((q[1] - WS + 12) / 16), 0)        # 薄くて透けるのは、下のとがった先のふち
    pt = lambda q: (i + 1, float(np.clip(1 - (q[1] + 8) / (L + 8), 0, 1)))
    hold = {}
    for face in (1, -1):                                                # 表と裏
        IN, look = {}, {}
        for c, ids in enumerate(C):
            P = X[ids]
            A = np.stack([P[:, 0], P[:, 1], np.ones(len(P))], 1)
            co = np.linalg.lstsq(A, np.array([bow(q) for q in P]), rcond=None)[0]                  # 面ごとに平らにする
            lift = rng.normal(0, .17) if c else 0
            Q = inset(P, .22)
            r, g = rng.random() * .9, min(1, dry(P.mean(0) + (0 if c else V(0, 9))) * rng.uniform(.92, 1.08))
            look[c] = (r, g)
            ids3 = []
            for v, q in zip(ids, Q):
                h = (float(co @ V(q[0], q[1], 1)) * .45 + bow(q) * .55 if c else float(co @ V(q[0], q[1], 1))) + lift        # となりの面との段が、大きくならないように
                h = h if face > 0 else bow(q) - thick(q, edge(q)) - abs(lift) * .6
                ids3.append(OUT.vert(P3(q, h), wt(q[1])))
                IN[c, v] = (ids3[-1], q)
            if c:
                OUT.face(ids3, ASH, N_ * face, [(r, g, 0 if face > 0 else .25, 1)] * len(ids3), [th(q) for q in Q], [pt(q) for q in Q])
            else:
                hold[face] = (ids3, Q, co, lift)
        own = {}
        for c, ids in enumerate(C):
            for k in range(len(ids)):
                own[ids[k], ids[(k + 1) % len(ids)]] = c
        for (a_, b_), c in own.items():
            c2 = own.get((b_, a_))
            if c2 is not None and a_ < b_:
                e = [IN[c, a_], IN[c, b_], IN[c2, b_], IN[c2, a_]]
                n1, n2 = (np.array([OUT.v[IN[k, v][0]] for v in C[k]]) for k in (c, c2))
                up = (newell(n1) * np.sign(newell(n1) @ N_) @ (n2.mean(0) - n1.mean(0))) < .12                     # 出っ張った角だけ、欠けて明るい
                up = up and rng.random() < .8
                OUT.face([x[0] for x in e], ASH, N_ * face, [(1 if up and face > 0 else .4, (look[c][1] + look[c2][1]) / 2, 0 if up or face < 0 or not (c and c2) else .35, 1)] * 4, [th(x[1]) for x in e], [pt(x[1]) for x in e])
        hold[face, "in"], hold[face, "own"] = IN, own
        for v in range(len(X)):                                          # 角
            cs = [c for c, ids in enumerate(C) if v in ids]
            if len(cs) >= 3:
                cs.sort(key=lambda c: math.atan2(*(X[C[c]].mean(0) - X[v])[::-1]))
                e = [IN[c, v] for c in cs]
                OUT.face([x[0] for x in e], ASH, N_ * face, [(.5, float(np.mean([look[c][1] for c in cs])), .1, 1)] * len(e), [th(x[1]) for x in e], [pt(x[1]) for x in e])
    A, B, own = hold[1, "in"], hold[-1, "in"], hold[1, "own"]
    mid = V(0, 50)
    for (a_, b_), c in own.items():                                      # 板の厚み。薄い、欠けたふち
        if (b_, a_) in own:
            continue
        e = [A[c, a_], A[c, b_], B[c, b_], B[c, a_]]
        q = (X[a_] + X[b_]) / 2
        d = X[b_] - X[a_]
        nn = norm(V(d[1], -d[0]))
        nn = nn if nn @ (q - V(0, q[1])) + 1e-6 * (q - mid)[1] > 0 else -nn
        low_ = q[1] > WS - 2                                              # 上は、となりの板との間の黒い溝。下は、欠けて明るいふち
        OUT.face([x[0] for x in e], ASH, T * nn[0] + S * nn[1], (1, .5, 0, 1) if low_ else [(.3, .1, b, 1) for b in (.55, .55, 1, 1)], [(.9 if low_ else 0, 0)] * 4, [pt(x[1]) for x in e])
        for v in (b_,):
            c2 = next((k for (p, q_), k in own.items() if p == v and (q_, p) not in own), c)
            if c2 != c:
                e = [A[c, v], A[c2, v], B[c2, v], B[c, v]]
                OUT.face([x[0] for x in e], ASH, T * np.sign(X[v][0] + 1e-6) + S * .1, (1, .5, 0, 1) if low_ else (.3, .1, .8, 1), [(.9 if low_ else 0, 0)] * 4, [pt(x[1]) for x in e])
    # 穴。正円。ふちは欠けた石、奥は先細りの真っ暗なくぼみ
    N = 32
    ang = np.arange(N) * 2 * math.pi / N
    w1 = {f"plate_{i + 1}": 1.0}
    ids3, Q, co, lift = hold[1]
    hz = lambda q: float(co @ V(q[0], q[1], 1)) + lift
    at = lambda r, k: hc + V(math.cos(ang[k]), math.sin(ang[k])) * r
    chip = np.repeat(rng.uniform(-.3, .25, N // 2), 2)
    lip = [OUT.vert(P3(at(HR + .8 + chip[k] * .8, k), hz(at(HR + 1, k)) + .15 + chip[k] * .6), w1) for k in range(N)]
    inn = [OUT.vert(P3(at(HR, k), hz(at(HR, k)) + .1 + chip[k] * .5), w1) for k in range(N)]
    wal = [OUT.vert(P3(at(HR, k), hz(at(HR, k)) - .9), w1) for k in range(N)]
    bot = [OUT.vert(P3(at(HR * .5, k), bow(hc) - HDEP - .35), w1) for k in range(N)]
    PT = (i + 1, 1 - (HS + 8) / (L + 8))

    def stitch(ids, Q, ring, want, col, depth=None):
        """多角形と、丸い輪の間を埋める"""
        qa = [math.atan2(*(q - hc)[::-1]) % (2 * math.pi) for q in Q]
        near = [min(range(len(ids)), key=lambda m: abs((qa[m] - ang[k] * N / len(ring) * len(ring) / N + math.pi) % (2 * math.pi) - math.pi)) for k in range(len(ring))] if len(ring) == N else \
            [min(range(len(ids)), key=lambda m: abs((qa[m] - 2 * math.pi * k / len(ring) + math.pi) % (2 * math.pi) - math.pi)) for k in range(len(ring))]
        for k in range(len(ring)):
            j = (k + 1) % len(ring)
            if near[k] != near[j]:
                OUT.face([ids[near[k]], ids[near[j]], ring[j], ring[k]], ASH, want, col, None, PT)
            else:
                OUT.face([ids[near[k]], ring[j], ring[k]], ASH, want, col, None, PT)
    stitch(ids3, Q, lip, N_, (rng.random() * .9, .42, 0, 1))
    for k in range(N):
        j = (k + 1) % N
        inw = -(T * math.cos(ang[k]) + S * math.sin(ang[k]))
        r = rng.random() * .9
        OUT.face([lip[k], lip[j], inn[j], inn[k]], ASH, N_ + inw, (1 if chip[k] > .12 else r, .38, 0, 1), None, PT)
        OUT.face([inn[k], inn[j], wal[j], wal[k]], ASH, inw, [(r, .3, .25, 1)] * 2 + [(r, .3, .97, 1)] * 2, None, PT)
        OUT.face([wal[k], wal[j], bot[j], bot[k]], HOLE, inw + N_ * .5, (r, 1, 1, 1), None, PT)
    OUT.face(bot, HOLE, N_, (0, 0, 1, 1), None, PT)
    # 板の裏。くぼみを包む石が、不ぞろいに浅く盛り上がる
    M = 9
    ids3, Q, *_ = hold[-1]
    am = np.arange(M) * 2 * math.pi / M + rng.uniform(-.16, .16, M)
    stretch = rng.uniform(1.15, 1.75, M)                                # 板にそって、ふぞろいに長い
    am_at = lambda r, k: hc + V(math.cos(am[k]) * min(1, (tile(HS) - .8) / r), math.sin(am[k]) * stretch[k]) * r
    base = [OUT.vert(P3(am_at(HR + 2.0 + rng.uniform(-.3, .9), k), bow(hc) - 4.0), w1) for k in range(M)]
    mid_ = [OUT.vert(P3(am_at(HR * .86 + rng.uniform(.0, .9), k), bow(hc) - HDEP - 1.7 + rng.uniform(-.7, .5)), w1) for k in range(M)]
    top_ = OUT.vert(P3(hc + rng.uniform(-1.6, 1.6, 2), bow(hc) - HDEP - 2.9 - rng.uniform(0, .8)), w1)
    near = [min(range(len(ids3)), key=lambda m: abs((math.atan2(*(Q[m] - hc)[::-1]) - am[k] + math.pi) % (2 * math.pi) - math.pi)) for k in range(M)]
    for k in range(M):
        j = (k + 1) % M
        o = T * math.cos(am[k] + .3) + S * math.sin(am[k] + .3)
        c_ = lambda: (rng.random() * .9, .22 + .15 * rng.random(), .2, 1)
        OUT.face([ids3[near[k]], base[j], base[k]] if near[k] == near[j] else [ids3[near[k]], ids3[near[j]], base[j], base[k]], ASH, -N_, c_(), None, PT)
        for t3 in (([base[k], base[j], mid_[j]], [base[k], mid_[j], mid_[k]]) if rng.random() < .5 else ([base[k], base[j], mid_[k]], [base[j], mid_[j], mid_[k]])):
            OUT.face(t3, ASH, o - N_, c_(), None, PT)
        OUT.face([mid_[k], mid_[j], top_], ASH, -N_, c_(), None, PT)
    return outline, P3, bow, thick, edge


PL = [plate(i) for i in range(NP)]


# ---------------------------------------------------------------- 霧の膜。となりの板のふちと、ふちの間
def film(i):
    j = (i + 1) % NP
    (oa, Pa, bow, thick, ea), (ob_, Pb, *_) = PL[i], PL[j]
    rows = []
    S_ = np.linspace(9, 112, 9)
    ra = PHI[i] + math.pi / NP
    rad = V(math.sin(ra), -math.cos(ra), 0)
    for s in S_:
        xa = tile(s) - .25
        qa, qb = V(xa, s), V(-xa, s)
        A, B = Pa(qa, bow(qa) - 1.5), Pb(qb, bow(qb) - 1.5)
        C = (A + B) / 2 - rad * (1 + 3.2 * smooth(s / 60))
        rows.append([OUT.vert(A, {f"film_{i + 1}": 1}), OUT.vert(C, {f"film_{i + 1}": .5, f"film_{j + 1}": .5}), OUT.vert(B, {f"film_{j + 1}": 1})])
    for k in range(len(S_) - 1):
        al = [.62 * smooth((s - 2) / 14) * (1 - smooth((s - 44) / 66)) for s in S_[k:k + 2]]
        for c in (0, 1):
            f = [rows[k][c], rows[k][c + 1], rows[k + 1][c + 1], rows[k + 1][c]]
            OUT.face(f, MIST, V(*OUT.v[f[0]]) - APEX + V(0, 0, 40), [(.4, .15, 0, al[0] * x) for x in ((1, .8) if c == 0 else (.8, 1))] + [(.4, .15, 0, al[1] * x) for x in ((.8, 1) if c == 0 else (1, .8))], [(.6, 0)] * 4, (FILM_, .5))


for i in range(NP):
    film(i)


# ---------------------------------------------------------------- 石のかたまり
def rock(c, r, w, k=12, n=(0, 0, 1), t=(1, 0, 0), mat=ASH, g=.5, bevel=.35, part=(CORE_, .5), lo=.8, planes=None, a=1.0):
    """平面で切り出した石。r: (長さ, 幅, 厚み) の半分"""
    z = norm(V(*n))
    y = norm(np.cross(z, V(*t) + V(.01, .02, .03)))
    B, R = np.stack([np.cross(y, z), y, z], 1), V(*r)
    b = bmesh.new()
    bmesh.ops.create_cube(b, size=max(r) * 4)
    pl = []
    for i in range(k):
        zz = 1 - 2 * (i + .5) / k
        q = i * 2.39996 + rng.uniform(-.35, .35)
        q = norm(V(math.sqrt(1 - zz * zz) * math.cos(q), math.sqrt(1 - zz * zz) * math.sin(q), zz) + rng.normal(0, .13, 3))
        nn = norm(q / R)
        pl.append((nn, np.linalg.norm(nn * R) * rng.uniform(lo, 1)))
    for nn, d in planes or pl:
        nn = norm(V(*nn))
        bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], dist=1e-4, plane_co=tuple(nn * d), plane_no=tuple(nn), clear_outer=True)
        e = [x for x in b.edges if x.is_boundary]
        if e:
            bmesh.ops.edgeloop_fill(b, edges=e)
    bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=min(r) * .15)
    bmesh.ops.dissolve_degenerate(b, dist=min(r) * .08, edges=b.edges[:])
    for f in b.faces:
        f.tag = True
    if bevel:
        res = bmesh.ops.bevel(b, geom=b.edges[:], offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        for f in res["faces"]:
            f.tag = False
    ids = {v: OUT.vert(V(*c) + B @ np.array(v.co), w(V(*c) + B @ np.array(v.co)) if callable(w) else w) for v in b.verts}
    b.normal_update()
    for f in b.faces:
        gg = float(np.clip(g * rng.uniform(.7, 1.3), 0, 1))
        OUT.face([ids[v] for v in f.verts], mat, B @ np.array(f.normal), (rng.random() * .9 if f.tag else 1, gg, 0, a), None, part)
    b.free()


# 頂。板の合わせ目をふさぐ、とがった石と、芯を吊る首
k_ = np.arange(NP) * 2 * math.pi / NP
ring_ = [OUT.vert(APEX + V(math.sin(a) * 4.0, -math.cos(a) * 4.0, -2.6 + rng.uniform(-.9, .5)), {"crown": 1.0}) for a in k_ + math.pi / NP]
tip_ = OUT.vert(APEX + V(.3, .2, 9.5), {"crown": 1.0})
for a in range(NP):
    OUT.face([ring_[a - 1], ring_[a], tip_], ASH, V(math.sin(k_[a]), -math.cos(k_[a]), .4), (.25 + .4 * rng.random(), .2, 0, 1), None, (CORE_, .9))
OUT.face(ring_[::-1], ASH, V(0, 0, -1), (.3, .1, .6, 1), None, (CORE_, .9))
rock(APEX + V(0, 0, -11), (10, 3.6, 3.6), {"crown": 1.0}, 12, n=(1, 0, 0), t=(0, 0, 1), g=.25, part=(CORE_, .9))
# 芯。大きく裂けた石のつぼみ。裂け目の中は黒い。傘が開ききると見える
CZ, CR = APEX + V(0, 0, -39), V(12.0, 12.0, 21.5)
rock(CZ, (19, 9.4, 9.4), {"core": 1.0}, 22, n=(1, 0, 0), t=(0, 0, 1), mat=CRACK, bevel=0, part=(CORE_, .6), planes=None, lo=.94)
SPLIT = [norm(V(0, -1, -.25)), norm(V(.9, .55, 0)), norm(V(-.9, .55, .1))]                      # 裂け目の向き。正面のものがいちばん大きい
for k in range(30):
    z = 1 - 2 * (k + .5) / 30
    a = k * 2.39996 + .4
    q = V(math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z)
    az = [abs((math.atan2(q[0], -q[1]) - math.atan2(x[0], -x[1]) + math.pi) % (2 * math.pi) - math.pi) for x in SPLIT]
    if any(d < w * math.sqrt(max(0, 1 - ((z - .02) / .92) ** 2)) for d, w in zip(az, (.74, .32, .32))):
        continue
    lip_ = az[0] < 1.25                                                  # 正面の裂け目のふちは、外へめくれて白い
    rock(CZ + q * CR * (1.06 if lip_ else .98), (6.2 * rng.uniform(.85, 1.1), 3.8 * rng.uniform(.85, 1.1), 2.3), {"core": 1.0}, 11, n=norm(q / CR), t=(.2, .1, 1), g=.72 if lip_ else .45, bevel=.28, part=(CORE_, .5))


# ---------------------------------------------------------------- 触手
def tentacle(name, f, r0, k, L, wide, shard):
    """ひし形の断面の、平たい石の帯。shard: 先の刃まで固い石で、縁のひれだけが霧に溶ける。そうでなければ、先へ行くほど全体が溶ける"""
    r, t = V(math.sin(f), -math.cos(f), 0), V(math.cos(f), math.sin(f), 0)
    d = norm(V(0, 0, -1) + r * .14)
    o = V(0, 0, ROOT_Z) + r * r0
    n = np.cross(t, d)
    n = n if n @ r > 0 else -n
    total = k * L
    step = 6.5
    m = int(total / step)

    def w_at(x):
        u = np.clip(x / L - .5, 0, k - 1)
        a = int(min(u, k - 2))
        z = smooth((u - a) * 1.6 - .3)
        return {f"{name}_{a + 1:02d}": 1 - z, f"{name}_{a + 2:02d}": z} if x > 0 else {f"{name}_01": .5, "core": .5}
    if shard:
        BL = 36.0                                                         # 先の刃の長さ
        xs = list(np.linspace(0, total - BL, int((total - BL) / 6.2) + 1)) + [total - BL + x for x in (5, 11, 15, 24, 31, 36)]
        R_, E_ = [], []
        for x in xs:
            u, y = x / total, x - (total - BL)
            q = wide * (.25 + .75 * smooth(u * 5) - .34 * smooth((u - .15) / .55)) * rng.uniform(.93, 1.07)
            h = 2.5 - 1.0 * u
            if y > 0:
                q = float(np.interp(y, [0, 11, 15, 36], [q, wide * 1.12, wide * 1.08, .25]))
                h = float(np.interp(y, [0, 11, 36], [h, 2.5, .2]))
            c = o + d * x + t * rng.normal(0, .25) * (y < 0)
            k2 = rng.normal(0, .12) * q
            R_.append([OUT.vert(c + p, w_at(x)) for p in (t * q, n * h + t * k2, -t * q * rng.uniform(.95, 1.05), -n * h + t * k2)])
            E_.append((u, q))
        for j in range(len(xs) - 1):
            (u0, _), (u1, _) = E_[j], E_[j + 1]
            ctr = (np.array(OUT.v[R_[j][0]]) + np.array(OUT.v[R_[j][2]])) / 2
            for s in range(4):
                s2 = (s + 1) % 4
                a_, b_, c_, e_ = R_[j][s], R_[j][s2], R_[j + 1][s2], R_[j + 1][s]
                want = (np.array(OUT.v[a_]) + np.array(OUT.v[b_])) / 2 - ctr
                g_ = .10 + .42 * u0 ** 1.5
                for f3 in (([a_, b_, c_], [a_, c_, e_]) if (j + s) % 2 else ([a_, b_, e_], [b_, c_, e_])):       # 石を割った面
                    OUT.face(f3, ASH, want, (rng.random() * .9, g_ * rng.uniform(.9, 1.1), 0, 1), [(0, u0)] * 3, (TENT_, 1 - u0))
        OUT.face(R_[0][::-1], ASH, -d, (.3, .3, .5, 1), None, (TENT_, 1))
        OUT.face(R_[-1], ASH, d, (.9, .5, 0, 1), None, (TENT_, 0))
        for s, sg in ((0, 1), (2, -1)):                                   # 縁から流れる霧のひれ
            out_, al = [], []
            for j, x in enumerate(xs[:-4]):
                u, q = E_[j]
                k2 = smooth(u / .18) * (1 - smooth((u - .62) / .2))
                e = np.array(OUT.v[R_[j][s]])
                out_.append((OUT.vert(e - t * sg * q * .35, w_at(x)), OUT.vert(e + t * sg * 1.6, w_at(x)), OUT.vert(e + t * sg * (2 + 5.5 * k2 * rng.uniform(.55, 1.2)) + d * 3, w_at(x))))
                al.append(k2)
            for j in range(len(out_) - 1):
                u0, u1 = E_[j][0], E_[j + 1][0]
                for m_, (p, q_) in enumerate(((.95, .6), (.6, 0))):
                    cs = [(.4, .2, 0, p * al[j]), (.4, .2, 0, q_ * al[j]), (.4, .2, 0, q_ * al[j + 1]), (.4, .2, 0, p * al[j + 1])]
                    OUT.face([out_[j][m_], out_[j][m_ + 1], out_[j + 1][m_ + 1], out_[j + 1][m_]], MIST, n, cs, [(0, u0)] * 2 + [(0, u1)] * 2, [(TENT_, 1 - u0)] * 2 + [(TENT_, 1 - u1)] * 2)
        return
    rows, info = [], []
    for j in range(m + 1):
        x = total * j / m
        u = x / total
        a = .9 * (1 - smooth((u - .25) / .72))
        q = wide * (.42 + .68 * smooth(u * 3.2) - .45 * smooth((u - .1) / .5) + .95 * smooth((u - .5) / .5)) * rng.uniform(.9, 1.12)
        h = (1.35 - .7 * u) * (1 if a > .6 else .6)
        sh = rng.normal(0, .35, 2) * (1 + u)
        c = o + d * x + t * sh[0]
        rows.append([OUT.vert(c + p, w_at(x)) for p in (t * q, n * h + t * rng.normal(0, .5), -t * q * rng.uniform(.85, 1.1), -n * h)])
        info.append((u, a))
    col = lambda r_, g_, a, e: (r_, g_, 0, a * e)
    for j in range(m):
        (u0, a0), (u1, a1) = info[j], info[j + 1]
        for s in range(4):
            s2 = (s + 1) % 4
            e0, e1 = [(1 if x in (1, 3) else .35 + .65 * smooth((u0 * -1 + .55) / .25)) for x in (s, s2)]      # 溶ける所は、帯のふちから先に消える
            ctr = (np.array(OUT.v[rows[j][0]]) + np.array(OUT.v[rows[j][2]])) / 2
            want = (np.array(OUT.v[rows[j][s]]) + np.array(OUT.v[rows[j][s2]])) / 2 - ctr
            r_, g_ = rng.random() * .9, min(1, .08 + .35 * u0)
            OUT.face([rows[j][s], rows[j][s2], rows[j + 1][s2], rows[j + 1][s]], MIST, want, [col(r_, g_, a0, e0), col(r_, g_, a0, e1), col(r_, g_, a1, e1), col(r_, g_, a1, e0)],
                     [(0, u0), (0, u0), (0, u1), (0, u1)], [(TENT_, 1 - u0)] * 2 + [(TENT_, 1 - u1)] * 2)
    OUT.face(rows[0][::-1], MIST, -d, (.3, .3, 0, 1), None, (TENT_, 1))


for a in TENT:
    tentacle(*a)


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
        bs.inputs["Roughness"].default_value, bs.inputs["Specular IOR Level"].default_value = .93, .2
        m.diffuse_color = (.22, .21, .2, 1) if name in (MATS[ASH], MATS[MIST]) else (0, 0, 0, 1)
        ms.append(m)
        if name in (MATS[HOLE], MATS[CRACK]):
            bs.inputs["Base Color"].default_value = (0, 0, 0, 1) if name == MATS[HOLE] else (.003, .003, .003, 1)
            bs.inputs["Roughness"].default_value, bs.inputs["Specular IOR Level"].default_value = 1, 0
            continue
        att, sep, uv, th = N("ShaderNodeVertexColor"), N("ShaderNodeSeparateColor"), N("ShaderNodeUVMap"), N("ShaderNodeUVMap")
        att.layer_name, uv.uv_map, th.uv_map = "Col", "UVMap", "Thin"
        L(att.outputs[0], sep.inputs[0])
        R, G, B = sep.outputs
        sx = N("ShaderNodeSeparateXYZ")
        L(th.outputs[0], sx.inputs[0])

        def mth(op, *a):
            q = N("ShaderNodeMath")
            q.operation = op
            for i, x in enumerate(a):
                if isinstance(x, (int, float)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[0]

        def span(x, a, b, c=0.0, d=1.0):
            q = N("ShaderNodeMapRange")
            L(x, q.inputs[0])
            for i, y in enumerate((a, b, c, d)):
                q.inputs[i + 1].default_value = y
            return q.outputs[0]

        def mix(f, a, b):
            q = N("ShaderNodeMix")
            q.data_type = "RGBA"
            for i, x in ((0, f), (6, a), (7, b)):
                if isinstance(x, (int, float, tuple)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[2]

        def noise(s, det=5, rough=.6):
            q = N("ShaderNodeTexNoise")
            L(uv.outputs[0], q.inputs["Vector"])
            q.inputs["Scale"].default_value, q.inputs["Detail"].default_value, q.inputs["Roughness"].default_value = s, det, rough
            return q.outputs[0]
        edge, big, fine = mth("GREATER_THAN", R, .96), noise(4, 4), noise(26, 7, .7)
        vo, vv, no, sc_ = N("ShaderNodeTexVoronoi"), N("ShaderNodeVectorMath"), N("ShaderNodeTexNoise"), N("ShaderNodeVectorMath")
        vo.feature, vv.operation, sc_.operation = "DISTANCE_TO_EDGE", "ADD", "SCALE"
        no.inputs["Scale"].default_value, sc_.inputs[3].default_value = 7, .12
        L(uv.outputs[0], no.inputs["Vector"]), L(no.outputs[1], sc_.inputs[0]), L(uv.outputs[0], vv.inputs[0]), L(sc_.outputs[0], vv.inputs[1]), L(vv.outputs[0], vo.inputs["Vector"])
        vo.inputs["Scale"].default_value = 15
        vein = mth("MULTIPLY", span(vo.outputs[0], .045, 0), span(noise(3.1, 2), .36, .6, .15, 1))
        tone = mth("ADD", mth("MULTIPLY", R, .55), mth("ADD", mth("MULTIPLY", big, .55), mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.1)))
        col = mix(span(tone, .15, 1.0), (.080, .087, .101, 1), (.172, .183, .207, 1))                           # 霧を吸った、冷たい青灰色の石
        col = mix(mth("MULTIPLY", edge, span(fine, .40, .62, .45, 1)), col, (.42, .435, .46, 1))
        col = mix(mth("MULTIPLY", vein, .55), col, (.028, .031, .036, 1))
        g2 = span(mth("ADD", G, mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.3)), .15, .95)
        ash = mix(span(tone, .2, 1.0), (.22, .229, .244, 1), (.37, .379, .396, 1))
        ash = mix(mth("MULTIPLY", vein, .6), ash, (.08, .083, .088, 1))
        col = mix(g2, col, ash)
        col = mix(mth("MULTIPLY", B, .93), col, (.004, .004, .004, 1))
        L(col, bs.inputs["Base Color"])
        bp = N("ShaderNodeBump")
        bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .5, .4
        L(mth("SUBTRACT", mth("ADD", mth("MULTIPLY", fine, 1.5), mth("MULTIPLY", noise(5, 3), 1.6)), mth("MULTIPLY", vein, 1.3)), bp.inputs["Height"])
        L(bp.outputs[0], bs.inputs["Normal"])
        if name == MATS[MIST]:                                            # 薄い所ほど、もやのむらで欠けて透ける
            A = att.outputs[1]
            puff = mth("ADD", mth("MULTIPLY", noise(7, 4), .9), mth("MULTIPLY", fine, .5))
            L(mth("MULTIPLY", span(mth("ADD", A, mth("MULTIPLY", mth("SUBTRACT", puff, .7), mth("MULTIPLY", span(A, 1, .8), 1.5))), .0, .85), span(A, 0, .25)), bs.inputs["Alpha"])
        else:
            L(span(mth("ADD", sx.outputs[0], mth("MULTIPLY", mth("SUBTRACT", fine, .5), .5)), .45, 1.05, 1, .38), bs.inputs["Alpha"])       # 板のふちは、薄くて透ける
    return ms


# ---------------------------------------------------------------- Blender の物にする
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system, sc.unit_settings.scale_length, sc.unit_settings.length_unit = "METRIC", .01, "CENTIMETERS"     # 1単位 = 1cm
sc.render.fps = 30
bm = bmesh.new()
lc = bm.loops.layers.float_color.new("Col")
uv, ut, up_ = (bm.loops.layers.uv.new(n) for n in ("UVMap", "Thin", "Part"))
dl = bm.verts.layers.deform.verify()
fn = bm.faces.layers.int.new("src")
gn = list(BONES)
bv = []
for p, w in zip(OUT.v, OUT.w):
    x = bm.verts.new(p)
    tot = sum(w.values())
    for b, k in w.items():
        x[dl][gn.index(b)] = k / tot
    bv.append(x)
for i, f in enumerate(OUT.f):
    if len(set(f)) != len(f):
        continue
    try:
        x = bm.faces.new([bv[j] for j in f])
    except ValueError:
        continue
    x.material_index, x[fn] = OUT.m[i], i
    for l, c, t, p in zip(x.loops, OUT.c[i], OUT.u[i], OUT.p[i]):
        l[lc], l[ut].uv, l[up_].uv = c, t, ((p[0] + .5) / 16, p[1])
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-4], context="FACES_ONLY")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.normal_update()
nors = []
for x in bm.faces:
    n = OUT.n[x[fn]]
    a = int(np.argmax(np.abs(n)))
    off = OUT.c[x[fn]][0][0] * 7.3                           # 面ごとに模様をずらす
    off = 0 if OUT.m[x[fn]] == MIST else off
    for l in x.loops:
        co = l.vert.co
        l[uv].uv = (co[(a + 1) % 3] / 100 + off, co[(a + 2) % 3] / 100 + off * .37)
        if OUT.p[x[fn]][0][0] == FILM_:                       # 膜は、たたんで組むので、頂からの長さと向きで貼る
            l[uv].uv = (math.atan2(co[0], -co[1]) * .9, (APEX[2] - co[2]) / 100)
        nors.append(tuple(Vector(n) if Vector(n).dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Enemy_Kurage")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Enemy_Kurage", me)
sc.collection.objects.link(ob)
for m in make_materials():
    me.materials.append(m)
for g in gn:
    ob.vertex_groups.new(name=g)
me.normals_split_custom_set(nors)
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
    e.align_roll(Vector((0, -1, 0)) if abs((t - h)[1]) < .9 * np.linalg.norm(t - h) else Vector((0, 0, 1)))
bpy.ops.object.mode_set(mode="OBJECT")
arm.display_type = "STICK"
ob.parent = rig
ob.modifiers.new("Armature", "ARMATURE").object = rig

# ---------------------------------------------------------------- 止まった姿
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"


def pose(name, th, curl, spread=8, tilt=0, lift=0):
    """th: 板の開き、curl: 板の先の曲げ（正で内へ）、spread: 触手の広がり、tilt: 前への傾き"""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    for n, (h, t, p) in BONES.items():
        pb, r, q = rig.pose.bones[n], arm.bones[n].matrix_local.to_3x3(), Matrix.Identity(3)
        k = n.split("_")
        if k[0] == "plate":
            i = int(k[-1]) - 1
            ax = Vector((-math.cos(PHI[i]), -math.sin(PHI[i]), 0))
            q = Matrix.Rotation(math.radians(-(curl[i] if isinstance(curl, (list, tuple)) else curl) if k[1] == "tip" else (th[i] if isinstance(th, (list, tuple)) else th) - BIND), 3, ax)
        elif k[0] in ("tentacle", "wisp"):
            f = next(a[1] for a in TENT if a[0] == "_".join(k[:2]))
            j = int(k[2])
            q = Matrix.Rotation(math.radians(spread * (1 if j < 4 else -.8) * (.4 if k[0] == "wisp" else 1)), 3, Vector((-math.cos(f), -math.sin(f), 0)))
        elif n == "pelvis":
            q = Matrix.Rotation(math.radians(tilt), 3, "X")
            pb.location = r.inverted() @ Vector((0, 0, lift))
        pb.rotation_quaternion = (r.inverted() @ q @ r).to_quaternion()
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


STAND = pose("Stand", OPEN, 2, 6)
tri, co = len(me.polygons), np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
assert tri <= 25000 and all(0 < len(v.groups) <= 4 for v in me.vertices)
sc.frame_start, sc.frame_end = 0, 1
sc.frame_set(0)
e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
c2 = np.array([v.co for v in e.data.vertices])
print("STAND size", (c2.max(0) - c2.min(0)).round(1), "z", c2[:, 2].min().round(1), c2[:, 2].max().round(1))
os.makedirs(DEST, exist_ok=True)
for o in sc.objects:
    o.select_set(True)
tmp = os.path.join(DEST, "_new.fbx")
bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"}, axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False, bake_anim=True, bake_anim_use_all_actions=True,
                         bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
os.replace(tmp, os.path.join(DEST, "kurage.fbx"))
# 骨が動きに足りるかを確かめる姿。FBX には入れない
pose("TestClose", BIND, 3, 14, 14, 30)
pose("TestMiss", 86, -6, 4, -30, -10)
rig.animation_data.action = STAND
sc.frame_set(0)
for area in (a for s in bpy.data.screens for a in s.areas):             # ファイルを開く欄に残る個人のフォルダー名を消す
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "kurage.blend"))
print("DONE")
