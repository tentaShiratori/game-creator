"""難破船のヤドカリ（2章のボス）のモデルと骨を最初から作り直す。

  blender --background --factory-startup --python build_wreck_hermit.py [-- 出力先]

出力: wreck_hermit.blend と wreck_hermit.fbx（このファイルと同じフォルダ）
単位は cm、Z-up、足元が原点。+X を向く（UE でも +X）。左は +Y。大猪と同じ。

形: 青い甲羅の節をつないだヤドカリが、舳先を上げて傾いた船（長さ約10m）を背負う。組んだ形が、そのまま立ち姿になる。
  右の大きいはさみ（画面の奥）が錨をはさんで振り上げ、左の小さいはさみは前に下ろす。歩く脚は左右3本ずつ
  船の板は、(長さ u, 高さ w) の平面で切り分けてから、船腹の曲面へ貼る。穴はこの平面の正円でくり抜く
頂点カラー "Col"（マスク。色ではない。大猪と同じ約束）:
  R = 面ごとの乱数 0〜0.9。面取り（節の面の境目、欠けて明るい縁）だけは 1。穴の底だけは 0
  G = 灰に侵された度合い、B = ひび、すき間の暗がり、A = 1
UV は 100cm で 1 周。木と帆と綱は U が木目（布目）の向き、ほかは箱投影。
シェイプキー Healed: 1 で、船腹の穴が板でふさがり、穴のまわりの浮いた灰のかけらが消える。
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE      # 試し書き出しの先
rng = np.random.default_rng(23)
V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)
smooth = lambda x: (lambda t: t * t * (3 - 2 * t))(min(1, max(0, x)))
MATS = ["M_Hermit_Shell", "M_Hermit_Wood", "M_Hermit_Sail", "M_Hermit_Iron", "M_Hermit_Weed", "M_Hermit_Seashell", "M_Hermit_Hole", "M_Hermit_Eye", "M_Hermit_Glass"]
SHELL, WOOD, SAIL, IRON, WEED, SEA, HOLE, EYE, GLASS = range(9)
BONES = {}


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(base, pts, parent, names=None):
    out = []
    for i in range(len(pts) - 1):
        n = names[i] if names else f"{base}_{i + 1:02d}"
        bone(n, pts[i], pts[i + 1], parent if i == 0 else out[-1])
        out.append(n)
    return out


# ---------------------------------------------------------------- 面をためる所
class Out:
    def __init__(s):
        s.v, s.w, s.f, s.m, s.n, s.c, s.g, s.sm = [], [], [], [], [], [], [], []

    def vert(s, p, w):
        w = w(V(*p)) if callable(w) else w
        t = sorted(((x, k) for k, x in w.items() if x > .01), reverse=True)[:4]
        a = sum(x for x, _ in t)
        s.v.append(tuple(p))
        s.w.append({k: x / a for x, k in t})
        return len(s.v) - 1

    def face(s, ids, mat, want, cols, grain=None, sm=None):
        """want: 外向き。cols: 色（1つか、頂点ごと）。grain: 木目の向き。sm: なめらかにする中心"""
        cols = [cols] * len(ids) if isinstance(cols[0], (int, float)) else list(cols)
        n = newell(np.array([s.v[i] for i in ids]))
        if n @ want < 0:
            ids, cols, n = ids[::-1], cols[::-1], -n
        s.f.append(list(ids)), s.m.append(mat), s.n.append(n), s.c.append(cols), s.g.append(grain), s.sm.append(sm)


def newell(P):
    return norm(np.cross(P, np.roll(P, -1, 0)).sum(0))


OUT = Out()


def inset(P, w):
    """凸多角形（2次元か3次元）を w だけ内へ縮める"""
    k, out, c = len(P), [], P.mean(0)
    for i in range(k):
        a, b, d = P[i - 1], P[i], P[(i + 1) % k]
        e1, e2 = norm(a - b), norm(d - b)
        s = math.sqrt(max(0, 1 - (e1 @ e2) ** 2))
        o = (e1 + e2) * w / max(s, .3)
        out.append(b + o * min(1, .40 * min(np.linalg.norm(a - b), np.linalg.norm(d - b), 2 * np.linalg.norm(c - b)) / (np.linalg.norm(o) + 1e-9)))
    return np.array(out)


def inset_by(P, W):
    """凸多角形の辺ごとに、ちがう幅で内へ縮める"""
    out, n = [], len(P)
    c = P.mean(0)
    L = []
    for i in range(n):
        d = norm(P[(i + 1) % n] - P[i])
        nn = V(-d[1], d[0])
        nn = nn if nn @ (c - P[i]) > 0 else -nn
        L.append((nn, nn @ P[i] + W[i]))
    for i in range(n):
        M = np.array([L[i - 1][0], L[i][0]])
        if abs(np.linalg.det(M)) < .05:
            out.append(P[i] + L[i][0] * max(W[i - 1], W[i]))
            continue
        q = np.linalg.solve(M, [L[i - 1][1], L[i][1]])
        d = q - P[i]
        k = np.linalg.norm(d)
        out.append(P[i] + d * min(1, .45 * np.linalg.norm(c - P[i]) / k) if k > 1e-9 else P[i])
    return np.array(out)


def facets(X, F, w, mat=SHELL, width=2.0, g=0.0, ctr=None, grain=None, edge=.8, out=None, r=None):
    """面の境目に細い面取りを入れて、閉じた形を作る。g: 灰（値か、位置の関数）。edge: 面取りが明るい線になる割合"""
    X, IN, own = np.array(X, float), {}, {}
    ctr = X.mean(0) if ctr is None else ctr
    G = g if callable(g) else (lambda p: g)
    N, L, todo = [], [], set(range(len(F)))
    while todo:                                                             # となりどうしの向きをそろえてから、全体を外へ向ける
        grp, k = [min(todo)], 0
        todo.discard(grp[0])
        while k < len(grp):
            e_ = {(a, b) for f in [F[grp[k]]] for a, b in zip(f, f[1:] + f[:1])}
            for j in sorted(todo):
                q = {(a, b) for f in [F[j]] for a, b in zip(f, f[1:] + f[:1])}
                if q & e_ or {(b, a) for a, b in q} & e_:
                    F[j] = F[j][::-1] if q & e_ else F[j]
                    grp.append(j)
                    todo.discard(j)
            k += 1
        vote = 0.0
        for j in grp:
            c_ = X[F[j]].mean(0)
            a_ = np.cross(X[F[j]], np.roll(X[F[j]], -1, 0)).sum(0)
            vote += a_ @ norm(out(c_) if out else c_ - ctr)
        if vote < 0:
            for j in grp:
                F[j] = F[j][::-1]
    if not width:                                                           # 面取りなし。ほとんど見えない所に使う
        q = [OUT.vert(x, w) for x in X]
        for f in F:
            r_ = rng.random() * .9
            OUT.face([q[v] for v in f], mat, newell(X[f]), [(r_, min(1, G(X[v])), .1, 1) for v in f], grain)
        return
    for i, f in enumerate(F):
        n = newell(X[f])
        N.append(n)
        r_ = rng.random() * .9 if r is None else r
        L.append(r_)
        for v, q in zip(f, inset(X[f], width)):
            IN[i, v] = OUT.vert(q, w if not callable(w) else w(X[v]))
        OUT.face([IN[i, v] for v in f], mat, n, [(r_, min(1, G(X[v])), 0, 1) for v in f], grain)
        for a, b in zip(f, f[1:] + f[:1]):
            own[a, b] = i
    for (a, b), i in own.items():
        j = own.get((b, a))
        if j is None or a > b:
            continue
        cv = (N[i] @ (X[F[j]].mean(0) - X[F[i]].mean(0))) < .5                 # 出っ張った角か
        e = cv and rng.random() < edge
        gg = min(1, G((X[a] + X[b]) / 2))
        OUT.face([IN[i, a], IN[i, b], IN[j, b], IN[j, a]], mat, N[i] + N[j], (1 if e else .35, gg, 0 if e else .10, 1), grain)
    for v in range(len(X)):
        fs = [i for i, f in enumerate(F) if v in f]
        if len(fs) < 3 or any((a == v or b == v) and (b, a) not in own for a, b in own if v in (a, b)):
            continue
        n = norm(sum(N[i] for i in fs))
        t = norm(np.cross(n, V(.31, .52, .79)))
        b = np.cross(n, t)
        fs.sort(key=lambda i: math.atan2((X[F[i]].mean(0) - X[v]) @ b, (X[F[i]].mean(0) - X[v]) @ t))
        OUT.face([IN[i, v] for i in fs], mat, n, (1 if edge > .5 else .5, min(1, G(X[v])), 0, 1), grain)


def loft(path, rad, sides, w, up=(0, 0, 1), jit=.06, chip=0.0, caps=(1, 1), phase=0.0, quad=False, **k):
    """道に沿った輪をつないだ、三角の面の集まり。rad: (横, 上, 下) の半径。caps: 両はしを閉じるか"""
    path, X, F = [V(*p) for p in path], [], []
    m = len(path)
    for i, p in enumerate(path):
        t = norm(path[min(i + 1, m - 1)] - path[max(i - 1, 0)])
        b = norm(np.cross(t, V(*up)))
        n = np.cross(b, t)
        sh_ = rng.uniform(-.16, .16, sides) if 0 < i < m - 1 and not quad else np.zeros(sides)
        tl = min(np.linalg.norm(path[min(i + 1, m - 1)] - p), np.linalg.norm(p - path[max(i - 1, 0)])) if 0 < i < m - 1 else 0
        r = rad[i] if isinstance(rad[i], (tuple, list)) else (rad[i],) * 3
        r = r if len(r) == 3 else (r[0], r[1], r[1])
        for j in range(sides):
            a = 2 * math.pi * (j + phase + (0 if quad else .5 * (i % 2))) / sides
            q = (1 + rng.uniform(-jit, jit)) * (rng.uniform(.66, .84) if chip and rng.random() < chip else 1)      # chip: 角が欠けた割合
            X.append(p + b * r[0] * math.cos(a) * q + n * (r[1] if math.sin(a) > 0 else r[2]) * math.sin(a) * q + t * sh_[j] * tl)
    at = lambda i, j: i * sides + j % sides
    for i in range(m - 1):
        for j in range(sides):
            if quad:
                F.append([at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)])
            elif i % 2 == 0:
                F += [[at(i, j), at(i, j + 1), at(i + 1, j)], [at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)]]
            else:
                F += [[at(i, j), at(i + 1, j + 1), at(i + 1, j)], [at(i, j), at(i, j + 1), at(i + 1, j + 1)]]
    if caps[0]:
        F.append([at(0, j) for j in range(sides)])
    if caps[1]:
        F.append([at(m - 1, j) for j in range(sides)])
    X = np.array(X)
    C = [X[i * sides:(i + 1) * sides].mean(0) for i in range(m)]

    def outward(q):                                                         # 道の一番近い所から外へ
        d = [np.linalg.norm(q - c) for c in C]
        i = int(np.argmin(d))
        ends = [(0, C[0] - C[1]), (m - 1, C[-1] - C[-2])]
        for e, dr in ends:
            if (q - C[e]) @ norm(dr) > -.01 * np.linalg.norm(dr) and abs((q - C[e]) @ norm(dr)) >= np.linalg.norm(q - C[e]) * .8:
                return dr
        i = min(max(i, 0), m - 1)
        t = norm(C[min(i + 1, m - 1)] - C[max(i - 1, 0)])
        h = (q - C[i]) - t * ((q - C[i]) @ t)
        return h if np.linalg.norm(h) > 1e-3 else C[-1] - C[0]
    facets(X, F, w, out=outward, **k)
    return X


def beam(a, b, hx, hy, w, up=(0, 0, 1), mat=WOOD, width=1.0, taper=1.0, rough=.06, **k):
    """角材。hx, hy: 太さの半分"""
    a, b = V(*a), V(*b)
    t = norm(b - a)
    x = norm(np.cross(t, V(*up)))
    y = np.cross(x, t)
    X = [p + x * sx * hx * s * (1 + rng.uniform(-rough, rough)) + y * sy * hy * s * (1 + rng.uniform(-rough, rough)) for p, s in ((a, 1), (b, taper)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    facets(X, [[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]], w, mat, width, grain=t, **k)


def rock(c, r, w, k=10, n=(0, 0, 1), t=(1, 0, 0), mat=WOOD, g=.5, bevel=.6, lo=.8, edge=1):
    """平面で切り出したかけら。r: (長さ, 幅, 厚み) の半分"""
    z = norm(V(*n))
    y = norm(np.cross(z, V(*t) + V(.01, .02, .03)))
    B, R = np.stack([np.cross(y, z), y, z], 1), V(*r)
    b = bmesh.new()
    bmesh.ops.create_cube(b, size=max(r) * 4)
    for i in range(k):
        zz = 1 - 2 * (i + .5) / k
        q = i * 2.39996 + rng.uniform(-.35, .35)
        nn = norm(norm(V(math.sqrt(1 - zz * zz) * math.cos(q), math.sqrt(1 - zz * zz) * math.sin(q), zz) + rng.normal(0, .13, 3)) / R)
        bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], dist=1e-4, plane_co=tuple(nn * np.linalg.norm(nn * R) * rng.uniform(lo, 1)), plane_no=tuple(nn), clear_outer=True)
        e = [x for x in b.edges if x.is_boundary]
        if e:
            bmesh.ops.edgeloop_fill(b, edges=e)
    bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=min(r) * .15)
    bmesh.ops.dissolve_degenerate(b, dist=min(r) * .08, edges=b.edges[:])
    for f in b.faces:
        f.tag = True
    if bevel:
        for f in bmesh.ops.bevel(b, geom=b.edges[:], offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)["faces"]:
            f.tag = False
    ids = {v: OUT.vert(V(*c) + B @ np.array(v.co), w) for v in b.verts}
    b.normal_update()
    s = len(OUT.v)
    for f in b.faces:
        OUT.face([ids[v] for v in f.verts], mat, B @ np.array(f.normal), (rng.random() * .9 if f.tag or not edge else 1, g, 0, 1))
    b.free()
    return s - len(ids), s


# ================================================================ 置き場所。設定画の画素 (px, py) から決める
AZ = math.radians(55)
SR, SD = V(-math.sin(AZ), math.cos(AZ), 0), V(math.cos(AZ), math.sin(AZ), 0)        # 画面の右、手前
W2 = lambda px, py, k=0.0: SR * (px - 640) * 1.03 + SD * k + V(0, 0, (800 - py) * 1.03)
bone("root", (0, 0, 0), (40, 0, 0), None)
bone("pelvis", (20, 0, 240), (-60, 0, 240), "root")                        # 体。上下と傾き
bone("carapace", (20, 0, 250), (200, 0, 300), "pelvis")                    # 前の甲羅。頭と腕が付く
bone("head", (235, 0, 318), (330, 0, 318), "carapace")

# ---------------------------------------------------------------- 船の座標 (u 前, v 左, w 上)
TH, RO = math.radians(24), math.radians(5)
SF, SU0, SL0 = V(math.cos(TH), 0, math.sin(TH)), V(-math.sin(TH), 0, math.cos(TH)), V(0, 1, 0)
SL, SU = SL0 * math.cos(RO) + SU0 * math.sin(RO), SU0 * math.cos(RO) - SL0 * math.sin(RO)
SO = V(-135, 0, 296)
wp = lambda u, v, w: SO + SF * u + SL * v + SU * w
us, ub = lambda w: -418 - .14 * w, lambda w: 398 + .60 * w                  # 船尾と舳先
wr = lambda s: 192 + 54 * max(0, (s - .5) / .5) ** 2 + 46 * max(0, (.36 - s) / .36) ** 2       # ふなべりの高さ


def half(s, t):
    """船腹の半分の幅。s: 船尾 0 → 舳先 1、t: 船底 0 → ふなべり 1"""
    B = 166 * (1 - ((s - .42) / .58) ** 2.5) if s > .42 else 166 - 46 * ((.42 - s) / .42) ** 2
    k = smooth((s - .55) / .45)
    a, b = (1 - (1 - t) ** 3) ** .5, .25 + .75 * t ** .9
    return max(7, B) * ((1 - k) * a + k * b) * (.97 + .03 * t) + 2


def uw(s, t):
    w = t * wr(s)
    return V(us(w) + (ub(w) - us(w)) * s, w)


def side_at(u, w):
    s = float(np.clip((u - us(w)) / (ub(w) - us(w)), 0, 1))
    return s, float(np.clip(w / wr(s), 0, 1))


SHIP = {"ship": 1.0}
bone("ship", wp(-60, 0, 20), wp(200, 0, 20), "pelvis")                     # 船。揺れと、背からの浮き上がり

# ---------------------------------------------------------------- 穴。左の船腹に1つ
HU, HW, HR, NH = 58.0, 104.0, 54.0, 40
HA_ = np.arange(NH) * 2 * math.pi / NH
ring = lambda r, a: V(HU + r * math.cos(a), HW + r * math.sin(a))
REACH = {}


def ash(u, w, k, side):
    """板が灰になった度合い。穴から、板の木目に沿って長く、板ごとに不ぞろいに広がる"""
    if side < 0:
        return 0.0
    if k not in REACH:
        REACH[k] = (rng.uniform(1.0, 2.9), rng.uniform(1.0, 2.9), rng.uniform(-8, 22))
    a, b, c = REACH[k]
    d = math.hypot((u - HU) / (a if u > HU else b), (w - HW) * 1.25) - HR * .72 - c
    return 1 - smooth((d + 4) / 62)


def cut(poly, p, n):
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        da, db = (a - p) @ n, (b - p) @ n
        if da <= 1e-9:
            out.append(a)
        if da * db < -1e-12:
            out.append(a + (b - a) * da / (da - db))
    return out


area = lambda P: abs(sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P)))) / 2


def around(poly, r, n=20):
    """凸多角形から円を抜く。残りを凸な形に分ける"""
    if min(np.linalg.norm(np.array(q) - V(HU, HW)) for q in poly) > r + 90:
        return [poly]
    out, rest = [], poly
    for i in range(n):
        a = 2 * math.pi * (i + .5) / n
        d = V(math.cos(a), math.sin(a))
        p = V(HU, HW) + d * r * math.cos(math.pi / n)
        o = cut(rest, p, -d)
        if len(o) > 2 and area(o) > 5:
            out.append(o)
        rest = cut(rest, p, d)
        if len(rest) < 3:
            break
    return out


SINK, NS = [], 11
STR = [0, .12, .22, .315, .405, .49, .575, .66, .745, .83, .915, 1.0]


def hull(side):
    def P(q, off):
        s, t = side_at(*q)
        return wp(q[0], side * (half(s, t) + off), q[1])
    yv = SL * side
    # 下ばり。板の抜けた所の奥に見える、暗い内側
    S, T = np.linspace(0, 1, 15), np.linspace(0, 1, 7)
    for a, b in zip(S, S[1:]):
        for c, d in zip(T, T[1:]):
            for q in around([uw(a, c), uw(b, c), uw(b, d), uw(a, d)], HR + 1) if side > 0 else [[uw(a, c), uw(b, c), uw(b, d), uw(a, d)]]:
                OUT.face([OUT.vert(P(x, -6), SHIP) for x in q], WOOD, yv - SU * .2, (.3, 0, .82, 1), SF)
    for k in range(NS):
        s, e = 0.0, 0.0
        while s < .999:
            e = s + (rng.uniform(.12, .58) if s == 0 else rng.uniform(.34, .62))       # 継ぎ目は段ごとにばらばら
            e = 1.0 if e > .84 else e
            curl = [rng.uniform(1.0, 5.5) if rng.random() < .75 else 0 for _ in (0, 1)]           # 端の反り
            slant = [rng.choice([0, 0, 1, -1]) * rng.uniform(.010, .030) for _ in (0, 1)]         # 斜めに欠けた端
            split = rng.random() < .42                                                          # 木目に沿って割れた板
            sj, sw = rng.integers(0, 2), rng.uniform(.10, .22)
            far = side < 0 or math.hypot(uw((s + e) / 2, STR[k])[0] - HU, uw(.5, STR[k])[1] - HW) > 190
            gone = far and 2 < k < 9 and .1 < s < .8 and rng.random() < .05             # 抜けた板
            po, r, tilt = rng.normal(0, .9), rng.random() * .9, rng.normal(0, 1.2)
            m = max(1, round((e - s) / (.16 if side < 0 or k < 2 else .075)))
            for j in range(m):
                a, b = s + (e - s) * j / m, s + (e - s) * (j + 1) / m
                ga, gb = (.0008 if j == 0 and s > 0 else 0), (.0008 if j == m - 1 and e < 1 else 0)
                t0, t1 = STR[k] + .0015, STR[k + 1] - .0015
                if gone:
                    if j in (0, m - 1) and m > 2:                                    # 折れ残り
                        b, a = (a + (b - a) * rng.uniform(.3, .8), a) if j == 0 else (b, b - (b - a) * rng.uniform(.3, .8))
                    else:
                        continue
                cell = [uw(a + ga, t0), uw(b - gb, t0), uw(b - gb, t1), uw(a + ga, t1)]
                bend = lambda q: sum(c_ * max(0, 1 - abs(side_at(*q)[0] - z_) / .055) ** 2 for c_, z_ in zip(curl, (s, e)))
                off = lambda q: bend(q) + po + 3.6 * (1 - np.clip((side_at(*q)[1] - t0) / (t1 - t0), 0, 1)) + tilt * ((side_at(*q)[0] - s) / (e - s) - .5)
                if slant[0] and j == 0 and s > 0 and not gone:
                    cell[0 if slant[0] > 0 else 3] = uw(a + ga + abs(slant[0]), t0 if slant[0] > 0 else t1)
                if slant[1] and j == m - 1 and e < 1 and not gone:
                    cell[1 if slant[1] > 0 else 2] = uw(b - gb - abs(slant[1]), t0 if slant[1] > 0 else t1)
                cells = [cell]
                real = lambda c_: [True, j == m - 1, True, j == 0]                       # 板の本当のふち。分けた境目には溝を付けない
                near = math.hypot(cell[0][0] - HU, cell[0][1] - HW) < 150
                if split and not near and (j < 2 if sj == 0 else j >= m - 2):           # 端から、くさび形に開いた割れ目
                    tm, g0, g1 = (t0 + t1) / 2, *((1, .5) if (j == 0) == (sj == 0) else (.5, .06))
                    g0, g1 = (g0, g1) if sj == 0 else (g1, g0)
                    H_ = (t1 - t0) * sw
                    cells = [[cell[0], cell[1], uw(b - gb, tm - g1 * H_), uw(a + ga, tm - g0 * H_)], [uw(a + ga, tm + g0 * H_), uw(b - gb, tm + g1 * H_), cell[2], cell[3]]]
                for c_, q in [(c_, x) for c_ in cells for x in (around(c_, HR) if side > 0 else [c_])]:
                    Q = np.array(q)
                    col = lambda x, r_, b_=0: (r_, ash(*x, k, side), b_, 1)
                    on = lambda p, a_, b_: abs((p - a_) @ norm(V(a_[1] - b_[1], b_[0] - a_[0]))) < 1e-3
                    ed = [any(k_ and on(Q[c], c_[z], c_[(z + 1) % 4]) and on(Q[(c + 1) % len(Q)], c_[z], c_[(z + 1) % 4]) for z, k_ in enumerate(real(c_))) for c in range(len(Q))]
                    I = inset_by(Q, [1.3 if x else 0 for x in ed])
                    i1 = [OUT.vert(P(x, off(x)), SHIP) for x in I]
                    i0 = [OUT.vert(P(x, off(x) - (1.3 if ed[c] or ed[c - 1] else 0)), SHIP) for c, x in enumerate(Q)]
                    OUT.face(i1, WOOD, yv, [col(x, r) for x in I], SF)
                    for c in range(len(Q)):
                        d = (c + 1) % len(Q)
                        if not ed[c]:
                            continue
                        low = abs(side_at(*Q[c])[1] - t0) < .003 and abs(side_at(*Q[d])[1] - t0) < .003
                        md = (Q[c] + Q[d]) / 2
                        o2 = md - Q.mean(0)
                        lit = low and rng.random() < .8
                        OUT.face([i0[c], i0[d], i1[d], i1[c]], WOOD, yv + .6 * (SF * o2[0] + SU * o2[1]) / (np.linalg.norm(o2) + 1e-9), [col(x, 1 if lit else .35, 0 if lit else .12) for x in (Q[c], Q[d], I[d], I[c])], SF)
                        if low or (gone and abs(md[0] - Q.mean(0)[0]) > 4):           # 板の下の重なり
                            u_ = [OUT.vert(P(Q[x], -6), SHIP) for x in (d, c)]
                            OUT.face([i0[c], i0[d], *u_], WOOD, -SU if low else SF * o2[0], [col(Q[c], .3, .5), col(Q[d], .3, .5), (.3, 0, .9, 1), (.3, 0, .9, 1)], SF)
            s = e


for sd in (1, -1):
    hull(sd)

# 穴の縁と、奥の暗闇。横から見て正円
yh = lambda a: half(*side_at(*ring(HR, a)))
R0 = [OUT.vert(wp(*(lambda q: (q[0], yh(a) + 3.5, q[1]))(ring(HR, a))), SHIP) for a in HA_]
R1 = [OUT.vert(wp(*(lambda q: (q[0], yh(a) - 4, q[1]))(ring(HR - .3, a))), SHIP) for a in HA_]
R2 = [OUT.vert(wp(*(lambda q: (q[0], 48, q[1]))(ring(HR - 4, a))), SHIP) for a in HA_]
HC = wp(HU, half(*side_at(HU, HW)), HW)
for i in range(NH):
    j = (i + 1) % NH
    o = -(SF * math.cos(HA_[i]) + SU * math.sin(HA_[i]))
    OUT.face([R0[i], R0[j], R1[j], R1[i]], WOOD, o, [(.5, .75, .55, 1)] * 2 + [(.5, .6, 1, 1)] * 2, SL)
    OUT.face([R1[i], R1[j], R2[j], R2[i]], HOLE, o, (.5, 1, 1, 1))
OUT.face(R2, HOLE, SL, (0, 0, 1, 1))
# 穴のまわりで、反ってはがれる灰のかけら
for i in range(46):
    a, r = rng.uniform(0, 2 * math.pi), HR + 7 + abs(rng.normal(0, 24))
    q = ring(r, a)
    q = V(HU + (q[0] - HU) * 1.35, q[1])
    s, t = side_at(*q)
    if t > .93 or t < .14:
        continue
    L = rng.uniform(5, 13) * (1.25 - .3 * min(2, r / HR - 1))
    SINK.append(rock(wp(q[0], half(s, t) + 5.5 + rng.uniform(0, 3.5), q[1]), (L, L * rng.uniform(.35, .6), rng.uniform(1.0, 1.9)), SHIP, 9, n=norm(SL + rng.normal(0, .30, 3)), t=SF + rng.normal(0, .16, 3), g=1, bevel=.5))

# ふさがった穴。新しい板が並び、中ほどに継ぎ目の傷あと。ふだんは穴の底の裏に縮んで隠れている
PATCH0 = len(OUT.v)
for k in range(NS):
    cell = [V(HU - 90, 0), V(HU + 90, 0)]
    lo, hi = (float(np.mean([uw(x, STR[k + z])[1] for x in (.5, .6, .7)])) for z in (0, 1))
    dm = max(0, lo - HW, HW - hi)
    if dm > HR + 3:
        continue
    c_ = math.sqrt((HR + 5) ** 2 - dm ** 2)                                  # 板のはしは、そろえない
    e0, e1_, md = -c_ - rng.uniform(5, 26), c_ + rng.uniform(5, 26), rng.uniform(-24, 24)
    for u0, u1 in ((e0, md), (md, e1_)):
        q = [V(HU + u0 + .6, lo + .6), V(HU + u1 - .6, lo + .6), V(HU + u1 - .6, hi - .6), V(HU + u0 + .6, hi - .6)]
        q = [q[0] + V(rng.uniform(-3, 3), 0), *q[1:]] if u0 == e0 else q
        Q, r = np.array(q), rng.random() * .9
        Y = lambda x, o: wp(x[0], half(*side_at(*x)) + o, x[1])
        i1 = [OUT.vert(Y(x, 8.5), SHIP) for x in inset(Q, 1.6)]
        i0 = [OUT.vert(Y(x, 7.0), SHIP) for x in Q]
        i2 = [OUT.vert(Y(x, -2), SHIP) for x in Q]
        OUT.face(i1, WOOD, SL, (r, .18, 0, 1), SF)
        for c in range(len(Q)):
            d = (c + 1) % len(Q)
            o2 = (Q[c] + Q[d]) / 2 - Q.mean(0)
            o3 = SF * o2[0] + SU * o2[1]
            OUT.face([i0[c], i0[d], i1[d], i1[c]], WOOD, SL + .6 * norm(o3), (.35, .3, .35, 1), SF)
            OUT.face([i2[c], i2[d], i0[d], i0[c]], WOOD, o3, (.3, .3, .5, 1), SF)
PATCH1 = len(OUT.v)

# ---------------------------------------------------------------- 船尾の板、甲板、内側、ふなべり、船首材、竜骨
for k in range(NS):
    for a, b in ((-1, -.1), (-.1, 1)) if k % 2 else ((-1, .25), (.25, 1)):
        q = [uw(0, STR[k] + .004), uw(0, STR[k + 1] - .004)]
        pt = [wp(q[0][0] - 3, half(0, STR[k]) * a, q[0][1]), wp(q[0][0] - 3, half(0, STR[k]) * b, q[0][1]), wp(q[1][0], half(0, STR[k + 1]) * b, q[1][1]), wp(q[1][0], half(0, STR[k + 1]) * a, q[1][1])]
        if k == 0:
            pt = [wp(q[0][0] - 3, 0, 0), *pt[2:]]
        X = pt + [p + SF * 9 for p in pt]
        n = len(pt)
        facets(X, [list(range(n)), list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)], SHIP, WOOD, 1.4, grain=SL, edge=.5)
DK = 24
for i in range(12):                                                        # 甲板
    a, b = i / 12, (i + 1) / 12
    for j in range(8):
        c, d = -1 + j / 4, -1 + (j + 1) / 4
        p = []
        for s, y in ((a, c), (b, c), (b, d), (a, d)):
            w = wr(s) - DK
            s_, t_ = s, w / wr(s)
            p.append(OUT.vert(wp(us(w) + (ub(w) - us(w)) * s, (half(s_, t_) - 6) * y, w + rng.uniform(-.8, .8)), SHIP))
        OUT.face(p, WOOD, SU, (rng.random() * .9, 0, .1, 1), SF)
for sd in (1, -1):
    S = np.linspace(0, 1, 15)
    for a, b in zip(S, S[1:]):                                              # ふなべりの内側
        p = [OUT.vert(wp(uw(s, 1)[0], sd * (half(s, 1) - 7), uw(s, 1)[1] - z), SHIP) for s, z in ((a, 0), (b, 0), (b, DK + 2), (a, DK + 2))]
        OUT.face(p, WOOD, -SL * sd, (rng.random() * .9, 0, .2, 1), SF)
    for a, b in zip(S, S[1:]):                                              # 笠木
        p = [wp(uw(s, 1)[0], sd * (half(s, 1) - 1), uw(s, 1)[1] + 4) for s in (a, b)]
        beam(p[0] - norm(p[1] - p[0]) * 2, p[1] + norm(p[1] - p[0]) * 2, 11, 5, SHIP, up=SU, width=1.5)
stem = [V(ub(w) + 4, w) for w in (-8, 60, 120, 180, 232, 292)]
loft([wp(a[0], 0, a[1]) for a in stem], [(21, 16), (22, 17), (22, 17), (22, 17), (20, 16), (17, 14)], 4, SHIP, up=SL, mat=WOOD, width=2.2, quad=True, phase=.5, jit=.06, grain=wp(ub(200), 0, 200) - wp(ub(0), 0, 0), edge=.9)
for a, b in zip((-420, -260, -40, 180), (-260, -40, 180, 404)):
    beam(wp(a, 0, -8), wp(b, 0, -8), 13, 13, SHIP, up=SU, width=2)
beam(wp(us(0) - 8, 0, -12), wp(us(255) - 12, 0, 250), 13, 15, SHIP, up=SL, width=2)                # 船尾柱

# 手すりの柱と手すり。所々で折れている
RAIL = {}
for sd in (1, -1):
    ss = [.035, .125, .22, .315, .41, .505, .60, .695, .785, .865, .935]
    top = []
    for i, s in enumerate(ss):
        h = rng.uniform(38, 46) if rng.random() < .8 else rng.uniform(18, 26)
        b_ = wp(uw(s, 1)[0], sd * (half(s, 1) - 2), uw(s, 1)[1] + 7)
        t_ = b_ + SU * h + SF * rng.normal(0, 2) + SL * rng.normal(0, 1.5)
        beam(b_, t_, 6.5, 6.5, SHIP, up=SF, width=1.1)
        beam(t_ - SU * 3, t_ + SU * 4, 8.5, 8.5, SHIP, up=SF, width=1.1)
        top.append((t_ - SU * 9, h > 30))
        RAIL[sd, i] = b_
    for i in range(len(ss) - 1):
        (a, oa), (b, ob_) = top[i], top[i + 1]
        if (sd, i) in ((1, 4), (-1, 2), (-1, 6)):                             # 折れて垂れた手すり
            beam(a, a + (b - a) * .42 - SU * 17, 4.5, 3.6, SHIP, up=SU, width=.9, taper=.5)
        elif oa or ob_:
            beam(a, b, 4.5, 3.6, SHIP, up=SU, width=.9)

# 船尾の小さな窓
for u in (-346, -296):
    s, t = side_at(u, 150)
    c = wp(u, half(s, t) + 5, 150)
    OUT.face([OUT.vert(c + SF * x * 14 + SU * y * 15 + SL * 1, SHIP) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], GLASS, SL, (.3, 0, .6, 1))
    for x in (-1, 0, 1):
        beam(c + SF * x * 16 - SU * 20 + SL * 2, c + SF * x * 16 + SU * 20 + SL * 2, 3.6 if x else 1.8, 3.4, SHIP, up=SL, width=.7)
    for y in (-1, 1):
        beam(c - SF * 21 + SU * y * 18 + SL * 2.5, c + SF * 21 + SU * y * 18 + SL * 2.5, 3.4, 3.8, SHIP, up=SL, width=.7)

# ---------------------------------------------------------------- 帆柱。途中で裂けて折れ曲がり、先はささくれる
MB, MU = wp(-52, 0, wr(.45) - 30), SU
MK = MB + MU * 178                                                         # 折れ目
MV = norm(MU * .972 - SF * .22 + SL * .07)
MT = MK + MV * 226
bone("mast_01", MB, MK, "ship")
bone("mast_02", MK, MT, "mast_01")
loft([MB, MB + MU * 50, MB + MU * 115, MK + MU * 2], [21, 19.5, 18.5, 17], 8, {"mast_01": 1}, up=SF, mat=WOOD, width=1.6, quad=True, grain=MU, edge=.5)
loft([MK - MV * 3, MK + MV * 50, MK + MV * 140, MT], [16.5, 15.5, 14, 12.5], 8, {"mast_02": 1}, up=SF, mat=WOOD, width=1.5, quad=True, grain=MV, edge=.5)
for i in range(11):                                                        # 折れ目と先のささくれ
    a = 2 * math.pi * i / 11
    d = SF * math.cos(a) + SL * math.sin(a)
    beam(MK + d * 14 - MU * 12, MK + d * 19 + MU * rng.uniform(8, 32), 4.6, 2.6, {"mast_01": 1}, up=d, width=.7, taper=.12)
    if i % 2 == 0:
        beam(MT + d * 7 - MV * 8, MT + d * 7.5 + MV * rng.uniform(12, 46), 5, 3.6, {"mast_02": 1}, up=d, width=.7, taper=.1)
for z in (-30, 26):                                                        # 巻いた綱
    c, ax, b_ = (MK + MU * z, MU, "mast_01") if z < 0 else (MK + MV * z, MV, "mast_02")
    for k in range(3):
        loft([c + ax * (k * 5.5), c + ax * (k * 5.5 + 5)], [20.5, 20.5], 8, {b_: 1}, up=SF, mat=SAIL, width=.8, quad=True, grain=SF, edge=0)
# 見張り台
NC = MK + MV * 166
e1, e2 = norm(np.cross(MV, SL)), None
e2 = np.cross(MV, e1)
loft([NC - MV * 4, NC + MV * 3], [33, 36], 10, {"mast_02": 1}, up=SF, mat=WOOD, width=1.2, quad=True, grain=SL, edge=.5)
for i in range(10):
    a, b = 2 * math.pi * i / 10, 2 * math.pi * (i + 1) / 10
    p = lambda a, r, h: NC + (e1 * math.cos(a) + e2 * math.sin(a)) * r + MV * h
    if i != 6:
        beam(p(a, 34, 0), p(a, 41, 44), 3.4, 2.6, {"mast_02": 1}, up=p(a, 1, 0) - NC, width=.7)
    if i not in (5, 6):
        beam(p(a, 41, 42), p(b, 41, 42), 4, 3.4, {"mast_02": 1}, up=MV, width=.8)
        beam(p(a, 37.5, 22), p(b, 37.5, 22), 2.6, 2.2, {"mast_02": 1}, up=MV, width=.6)

# 帆げた。横に張り出し、手前の船尾側が下がる
YC = MK + MV * 92 + SD * 19
YD = norm(SR * .94 + SD * .10 + V(0, 0, -.36))
YA, YB = YC - YD * 212, YC + YD * 196
bone("yard", YC, YC + YD * 120, "mast_02")
loft([YA, YC - YD * 110, YC, YC + YD * 100, YB], [6, 9, 10.5, 9, 5.5], 7, {"yard": 1}, mat=WOOD, width=1.1, quad=True, grain=YD, edge=.5)
for k in range(4):
    beam(YC - SD * 30 + YD * (k * 5 - 8) + MV * (k - 2), YC + SD * 13 + YD * (k * 5 - 8) + MV * (2 - k), 2.6, 13, {"yard": 1}, up=MV, mat=SAIL, width=.8, edge=0)


def rope(a, b, wa, wb, r=1.5, sag=0.0, n=4):
    """綱。両はしの骨に付いて伸びる"""
    pts = [V(*a) * (1 - t) + V(*b) * t - V(0, 0, sag * 4 * t * (1 - t)) for t in np.linspace(0, 1, n + 1)]
    rows = []
    for i, p in enumerate(pts):
        t = norm(pts[min(i + 1, n)] - pts[max(i - 1, 0)])
        x = norm(np.cross(t, V(.3, .5, .8)))
        y, k = np.cross(t, x), i / n
        w = {}
        for z, f in ((wa, 1 - k), (wb, k)):
            w[z] = w.get(z, 0) + f
        rows.append([OUT.vert(p + (x * math.cos(c) + y * math.sin(c)) * r, w) for c in (0, 2.1, 4.2)])
        if i:
            for j in range(3):
                k_ = (j + 1) % 3
                OUT.face([rows[-2][j], rows[-2][k_], rows[-1][k_], rows[-1][j]], SAIL, np.array(OUT.v[rows[-1][j]]) + np.array(OUT.v[rows[-1][k_]]) - 2 * p, (.1, 0, .25, 1), t)


# 破れた帆。帆げたから5枚。布のひだと、裂けた下のふち
SX = [(-204, -112, 150, .3), (-116, -24, 138, .72), (-20, 66, 132, .35), (62, 134, 168, .66), (130, 192, 124, .5)]
for i, (a, b, L, tip) in enumerate(SX):
    A, B = YC + YD * a - V(0, 0, 10), YC + YD * b - V(0, 0, 10)
    M_ = (A + B) / 2
    dn = norm(V(0, 0, -1) + SD * .10 + YD * .05)
    ns = chain(f"sail_{i + 1}", [M_, M_ + dn * L * .45, M_ + dn * L], "yard")
    nx, ny = 7, 6
    G_ = {}
    jag = [rng.uniform(-.12, .12) for _ in range(nx + 1)]
    for x in range(nx + 1):
        fx = x / nx
        depth = L * (1 - .66 * abs(fx - tip) / max(tip, 1 - tip)) * (1 + jag[x])                 # 裂けて、とがって垂れる
        for y in range(ny + 1):
            fy = y / ny
            p = A + (B - A) * (fx + (tip - fx) * .16 * fy ** 1.3) + dn * depth * fy
            p = p + SD * (9 * math.sin(fx * 9 + i) * (.3 + fy) + 16 * fy * (1 - fy)) + rng.normal(0, 1.1, 3) * (0 if y == 0 else 1)
            h = np.clip(depth * fy / L, 0, 1)
            G_[x, y] = OUT.vert(p, {"yard": max(0, 1 - h * 5), ns[0]: min(1, h * 5) * (1 - smooth((h - .3) / .35)), ns[1]: smooth((h - .3) / .35)})
    hole = (int(rng.integers(1, nx - 1)), int(rng.integers(2, ny - 1)))
    for x in range(nx):
        for y in range(ny):
            q = [G_[x, y], G_[x + 1, y], G_[x + 1, y + 1], G_[x, y + 1]]
            for f in ((q[0], q[1], q[2]), (q[0], q[2], q[3])) if (x + y) % 2 else ((q[0], q[1], q[3]), (q[1], q[2], q[3])):
                if (x, y) == hole and rng.random() < .8:
                    continue
                fringe = .25 * (y / ny) ** 2
                OUT.face(list(f), SAIL, SD, (rng.random() * .9, 0, fringe, 1), dn)
    for c in (a + 5, (a + b) / 2, b - 5):                                    # 帆を結ぶ輪
        loft([YC + YD * (c - 2.5), YC + YD * (c + 2.5)], [12.5, 12.5], 7, {"yard": 1}, mat=SAIL, width=.7, quad=True, grain=SD, edge=0)
rope(YA + YD * 8, RAIL[1, 7] + SU * 30, "yard", "ship")
rope(YA + YD * 8, RAIL[-1, 7] + SU * 30, "yard", "ship")
rope(YB - YD * 8, RAIL[1, 1] + SU * 30, "yard", "ship")
rope(YB - YD * 8, RAIL[1, 2] + SU * 20, "yard", "ship")
rope(MT - MV * 16, YB - YD * 12, "mast_02", "yard")
rope(MT - MV * 16, YA + YD * 12, "mast_02", "yard", sag=14)
rope(MK + MV * 110, RAIL[1, 3] + SU * 10, "mast_02", "ship")
rope(MK + MV * 110, RAIL[1, 4] + SU * 10, "mast_02", "ship")
rope(MK + MV * 110, RAIL[-1, 3] + SU * 10, "mast_02", "ship")
rope(MK + MV * 60, wp(ub(270) - 20, 0, 268), "mast_02", "ship", sag=34, n=7)                     # 舳先へ渡る、ゆるんだ綱


# ---------------------------------------------------------------- ふなべりの飾り: 貝、海藻、灯りの消えたランタン
def scallop(c, up, out, R, w):
    """帆立の貝。ひだのある扇"""
    up, out = norm(up), norm(out)
    sd, n = norm(np.cross(up, out)), 16
    ang = lambda i: math.radians(-98 + 196 * i / n)
    P = lambda i, r, z: c + (sd * math.sin(ang(i)) + up * (math.cos(ang(i)) * 1.0)) * r * R + out * z * R
    hub = OUT.vert(c - up * R * .18 + out * R * .10, w)
    rows = [[OUT.vert(P(i, r * (1 + .035 * (i % 2)), z + (.05 if i % 2 else -.02) * r), w) for i in range(n + 1)] for r, z in ((.45, .33), (.8, .27), (1.0, .08))]
    back = OUT.vert(c - out * R * .05, w)
    for i in range(n):
        g = .35 + .5 * (i % 2)
        OUT.face([hub, rows[0][i], rows[0][i + 1]], SEA, out, (g, 0, 0, 1))
        for a, b in zip(rows, rows[1:]):
            OUT.face([a[i], a[i + 1], b[i + 1], b[i]], SEA, out, (g, 0, 0, 1))
        OUT.face([back, rows[2][i], rows[2][i + 1]], SEA, -out, (.2, 0, .4, 1))
    beam(c - up * R * .2 - sd * R * .34, c - up * R * .2 + sd * R * .34, R * .09, R * .12, w, up=up, mat=SEA, width=.6)


def weed(c, out, L, name, n=6, spread=20):
    """垂れ下がる海藻。2節の骨で揺れる"""
    down = norm(V(0, 0, -1) + out * .05)
    ns = chain(name, [c, c + down * L * .45, c + down * L], "ship")
    sd = norm(np.cross(down, out))
    for k in range(n):
        x0, l, ph = rng.uniform(-spread, spread), L * rng.uniform(.55, 1.0), rng.uniform(0, 6)
        p = c + sd * x0 + out * rng.uniform(0, 7) + V(0, 0, rng.uniform(-3, 7))
        m = max(4, int(l / 11))
        for j in range(m):
            f = j / m
            q = p + down * l * f + sd * 4 * math.sin(f * 7 + ph) + out * 2.5 * math.sin(f * 5 + ph)
            h = np.clip(l * f / L, 0, 1)
            w = {"ship": max(0, 1 - h * 6), ns[0]: min(1, h * 6) * (1 - smooth((h - .3) / .35)), ns[1]: smooth((h - .3) / .35)}
            for sg in (1, -1):
                d = norm(down * .9 + sd * sg * rng.uniform(.5, 1.0) + out * rng.uniform(-.3, .7))
                z, t = rng.uniform(13, 20) * (1.1 - .45 * f), norm(np.cross(d, out + rng.normal(0, .4, 3)))
                a = [q, q + d * z * .5 + t * z * .24, q + d * z, q + d * z * .5 - t * z * .24]
                OUT.face([OUT.vert(x, w) for x in a], WEED, out, (rng.random() * .9, 0, .5 * (1 - f) * rng.random(), 1))


def lantern(c, name, H=58):
    """灯りの消えたランタン。つり手を軸に揺れる"""
    bone(name, c, c - V(0, 0, H), "ship")
    w, D = {name: 1}, lambda z: c - V(0, 0, z)
    rope(D(-3), D(12), name, name, 1.6, n=2)
    loft([D(8), D(13), D(23)], [3.5, 6, 14.5], 6, w, up=(1, 0, 0), mat=IRON, width=.8, quad=True)
    loft([D(22), D(H - 7)], [10, 11], 6, w, up=(1, 0, 0), mat=GLASS, width=.3, quad=True, edge=0, r=.3)
    for i in range(6):
        a = 2 * math.pi * i / 6
        d = V(math.sin(a), math.cos(a), 0)
        beam(D(22) + d * 11, D(H - 7) + d * 12.2, 1.5, 1.5, w, up=d, mat=IRON, width=.4)
    loft([D(H - 8), D(H - 3), D(H)], [14.5, 15, 11], 6, w, up=(1, 0, 0), mat=IRON, width=.8, quad=True)


OUTL = lambda sd: norm(SL * sd + SF * 0)
for i, R in ((10, 27), (8, 31), (7, 19), (5, 28), (3, 21), (1, 27), (0, 20)):
    scallop(RAIL[1, i] + SL * 19 - SF * 32 + SU * 2, SU + SF * rng.normal(0, .12), SL + SU * .25, R, SHIP)
for i, R in ((9, 26), (7, 20), (5, 28), (4, 19), (2, 25), (0, 22)):
    scallop(RAIL[-1, i] - SL * 19 - SF * 30 + SU * 2, SU + SF * rng.normal(0, .12), -SL + SU * .25, R, SHIP)
for j, (i, L, n, d) in enumerate(((10, 150, 8, 16), (9, 74, 6, 10), (8, 126, 8, -62), (6, 118, 8, 84), (3, 118, 7, -6), (2, 96, 6, 4), (1, 138, 8, 14), (0, 104, 6, 6))):
    weed(RAIL[1, i] + SL * 12 + SF * d + SU * 2, SL, L, f"weed_l{j + 1}", n)
for j, (i, L, n, d) in enumerate(((9, 130, 8, 10), (7, 90, 6, -20), (6, 126, 8, 0), (3, 110, 7, 10), (1, 130, 8, 0))):
    weed(RAIL[-1, i] - SL * 12 + SF * d + SU * 2, -SL, L, f"weed_r{j + 1}", n)
for name, sd, i, d in (("lantern_l1", 1, 9, -34), ("lantern_l2", 1, 2, 44), ("lantern_l3", 1, 0, -30), ("lantern_r1", -1, 8, -30), ("lantern_r2", -1, 1, -30)):
    b_ = RAIL[sd, i] + SF * d
    hook = b_ + SL * sd * 29 + SU * 6
    beam(b_ - SL * sd * 4 + SU * 3, hook + SU * 2, 2.6, 2.6, SHIP, up=SU, mat=IRON, width=.6)
    lantern(hook, name)


# ================================================================ ヤドカリ
def ashy(p):
    """甲羅の、船に触れる上のふちだけ、うっすら灰がうつる"""
    return .42 * smooth((p[2] - 395) / 90) * smooth((120 - p[0]) / 160) * (p[1] > 0)


CAR, PEL = {"carapace": 1}, {"pelvis": 1}
# 胴。後ろへ行くほど小さくなる3枚の甲羅。前の1枚が次の1枚にかぶさる
loft([(-235, 0, 236), (-225, 0, 236), (-175, 0, 246), (-90, 0, 254), (-40, 0, 256)], [(70, 30, 46), (96, 40, 58), (128, 52, 76), (138, 64, 84), (120, 60, 76)], 11, PEL, g=ashy, width=0, edge=.7)
loft([(-118, 0, 262), (-110, 0, 262), (-50, 0, 272), (20, 0, 280), (62, 0, 282)], [(150, 62, 82), (168, 72, 92), (174, 84, 98), (172, 128, 98), (146, 120, 86)], 13, PEL, g=ashy, width=.85, edge=.7)
loft([(34, 0, 300), (44, 0, 300), (88, 0, 304), (140, 0, 308), (200, 0, 312), (254, 0, 318), (286, 0, 326)], [(160, 148, 88), (180, 168, 102), (184, 176, 106), (172, 166, 104), (144, 140, 92), (104, 100, 72), (66, 58, 40)], 15, CAR, g=ashy, width=.85, edge=.7)
# 腹側。暗い節
loft([(-170, 0, 196), (-60, 0, 186), (60, 0, 186), (170, 0, 204), (236, 0, 236)], [(70, 40, 26), (104, 60, 34), (108, 64, 34), (88, 60, 32), (52, 40, 24)], 10, PEL, width=0)
HEAD = {"head": 1}
# 顔の土台と、額の張り出し（古びた兜のひさし）
loft([(236, 0, 296), (284, 0, 300), (322, 0, 302), (340, 0, 300)], [(88, 72, 74), (80, 62, 70), (58, 46, 58), (38, 30, 42)], 11, HEAD, width=1.7)
for m in (1, -1):
    loft([(262, 52 * m, 388), (306, 44 * m, 384), (344, 34 * m, 366), (364, 20 * m, 350)], [(34, 15, 12), (36, 14, 11), (26, 11, 9), (7, 4, 4)], 7, HEAD, up=(.2, .25 * m, 1), width=1.5)       # ひさし
    loft([(252, 84 * m, 340), (292, 82 * m, 322), (322, 68 * m, 292), (334, 54 * m, 262)], [(20, 34), (21, 32), (15, 24), (5, 9)], 7, HEAD, up=(0, .3 * m, 1), width=1.5)                   # ほおの板
loft([(270, 0, 394), (318, 0, 384), (360, 0, 358), (396, 0, 340)], [(17, 14), (16, 12), (11, 8), (1.5, 1.5)], 6, HEAD, width=1.3)                                                     # 額のとげ
# 目の柄と目。ひさしの下から、前へのび上がる
for m, s in ((1, "l"), (-1, "r")):
    a, b, c = V(314, 32 * m, 352), V(350, 43 * m, 392), V(366, 48 * m, 424)
    bone(f"eyestalk_{s}", a, b, "head")
    bone(f"eye_{s}", b, c, f"eyestalk_{s}")
    loft([a - (b - a) * .3, a + (b - a) * .3, a + (b - a) * .62, b + (c - b) * .1], [13, 11, 12.5, 11], 7, {f"eyestalk_{s}": 1}, up=(0, 1, 0), width=1.1)
    ax = norm(c - b)
    loft([b - ax * 1, b + ax * 5, b + ax * 9], [12, 15.5, 14], 8, {f"eye_{s}": 1}, up=(0, 1, 0), width=1.0)                    # 目の受け皿
    ce, x_ = b + ax * 24, norm(np.cross(ax, V(0, 1, 0)))
    y_, rows = np.cross(ax, x_), []
    for i in range(9):                                                       # 目。黒いつやのある玉
        la = math.pi * i / 8
        rows.append([OUT.vert(ce - ax * 23 * math.cos(la) + (x_ * math.cos(o) + y_ * math.sin(o)) * 16.5 * math.sin(la), {f"eye_{s}": 1}) for o in np.arange(14) * 2 * math.pi / 14])
    for i in range(8):
        for j in range(14):
            q = list(dict.fromkeys([rows[i][j], rows[i][(j + 1) % 14], rows[i + 1][(j + 1) % 14], rows[i + 1][j]]))
            q = q if 0 < i < 7 else ([rows[1][j], rows[1][(j + 1) % 14], rows[0][0]] if i == 0 else [rows[7][j], rows[7][(j + 1) % 14], rows[8][0]])
            OUT.face(q, EYE, np.mean([OUT.v[z] for z in q], 0) - ce, (.5, 0, 0, 1), None, tuple(ce))
    # まぶた。目の上の後ろ半分をおおう殻。前へ回すと目を閉じる
    bone(f"lid_{s}", ce, ce + V(0, 24 * m, 0), f"eye_{s}")
    f0 = norm(V(1, .25 * m, 0) - ax * (ax @ V(1, .25 * m, 0)))                   # 目の正面
    z0 = norm(np.cross(ax, f0))
    X, F = [], []
    nl, mm = 5, 6
    for r in (1.0, 1.14):
        for i in range(mm + 1):
            for j in range(nl + 1):
                th, ph = math.radians(8 + 172 * i / mm), math.radians(68 + 118 * j / nl)          # th: 左右、ph: 目の正面から上へ回る
                d = z0 * math.cos(th) + (f0 * math.cos(ph) + ax * math.sin(ph)) * math.sin(th)
                e_ = 1 / math.sqrt((d @ ax) ** 2 / 24.6 ** 2 + (1 - (d @ ax) ** 2) / 18 ** 2)
                X.append(ce + d * e_ * r)
    at = lambda r, i, j: r * (mm + 1) * (nl + 1) + i * (nl + 1) + j
    for i in range(mm):
        for j in range(nl):
            F.append([at(1, i, j), at(1, i + 1, j), at(1, i + 1, j + 1), at(1, i, j + 1)])
            F.append([at(0, i, j), at(0, i + 1, j), at(0, i + 1, j + 1), at(0, i, j + 1)])
    for i in range(mm):
        for j in (0, nl):
            F.append([at(0, i, j), at(0, i + 1, j), at(1, i + 1, j), at(1, i, j)])
    for j in range(nl):
        for i in (0, mm):
            F.append([at(0, i, j), at(0, i, j + 1), at(1, i, j + 1), at(1, i, j)])
    XA = np.array(X)
    nin = len(X) // 2
    rim = lambda q: q - ce
    facets(X, F, {f"lid_{s}": 1}, SHELL, .8, out=lambda q: (q - ce) * (1 if np.linalg.norm(q - ce) > 0 and min(np.linalg.norm(XA[nin:] - q, axis=1)) < min(np.linalg.norm(XA[:nin] - q, axis=1)) else -1), edge=.9)
    # 長い触角（ひげのように弧をえがく）と、短い触角
    pts = [V(330, 46 * m, 332), V(372, 72 * m, 366), V(428, 104 * m, 372), V(474, 132 * m, 326), V(494, 150 * m, 248), V(486, 160 * m, 166)]
    ns = chain(f"antenna_{s}", pts, "head")
    fine, rr = [], []
    for i in range(5):
        for t in np.linspace(0, 1, 3)[:-1]:
            p0, p1, p2, p3 = (pts[max(0, min(5, i + z))] for z in (-1, 0, 1, 2))
            fine.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
            rr.append((9.5, 6.2, 4.6, 3.6, 2.6)[i] * (1.0 if t else 1.18))
    fine.append(pts[-1])
    rr.append(.8)

    def aw(p, ns=ns, pts=pts):
        d = [np.linalg.norm(p - q) for q in pts]
        i = int(np.argmin(d))
        i = min(max(i, 0), 5)
        if i in (0, 5):
            return {ns[min(i, 4)]: 1}
        f = .5 + .5 * np.clip((d[i - 1] - d[i + 1]) / (d[i - 1] + d[i + 1] - 2 * d[i] + 20), -1, 1)
        return {ns[i - 1]: 1 - f, ns[i]: f}
    loft(fine, rr, 5, aw, up=(.3, 1, 0), width=.5, jit=.02, edge=.6)
    p = [V(340, 11 * m, 346), V(384, 17 * m, 380), V(420, 27 * m, 424)]
    ns2 = chain(f"antennule_{s}", p, "head")
    loft([p[0], (p[0] + p[1]) / 2, p[1] - (p[1] - p[0]) * .05], [4.6, 3.8, 3.4], 5, {ns2[0]: 1}, up=(0, 1, 0), width=.5)
    loft([p[1] - (p[1] - p[0]) * .1, (p[1] + p[2]) / 2, p[2]], [3.3, 2.4, .7], 5, {ns2[1]: 1}, up=(0, 1, 0), width=.5)
    # 口。老人のひげのように垂れる、折りたたまれた顎脚
    bone(f"mouth_{s}", (330, 34 * m, 306), (352, 36 * m, 246), "head")
    bone(f"mouth_tip_{s}", (352, 36 * m, 246), (336, 16 * m, 180), f"mouth_{s}")
    loft([(326, 36 * m, 316), (346, 40 * m, 284), (354, 37 * m, 244)], [(15, 13), (17, 14), (13, 11)], 7, {f"mouth_{s}": 1}, up=(1, 0, .2), width=1.2)
    loft([(356, 37 * m, 254), (356, 31 * m, 218), (340, 17 * m, 176)], [(13, 11), (11, 9), (1.5, 1.5)], 7, {f"mouth_tip_{s}": 1}, up=(1, 0, .2), width=1.1)
    bone(f"mandible_{s}", (338, 15 * m, 296), (352, 9 * m, 236), "head")
    loft([(334, 14 * m, 312), (350, 15 * m, 284), (356, 12 * m, 252), (350, 5 * m, 222)], [(11, 10), (12.5, 10), (9, 8), (1.5, 1.5)], 6, {f"mandible_{s}": 1}, up=(1, 0, .2), width=1.0)
    for k in range(2):                                                       # 細い口ひげ
        q = V(340, (22 + 9 * k) * m, 250 - 8 * k)
        loft([q, q + V(14, 7 * m, -26), q + V(8, 12 * m, -62 + 9 * k)], [3.0, 2.3, .5], 4, {f"mouth_{s}": .6, f"mouth_tip_{s}": .4}, up=(0, 1, 0), width=.35)
# 口の奥の暗がり
loft([(316, 0, 268), (338, 0, 268)], [(26, 30), (20, 24)], 7, HEAD, width=.5, r=.2, edge=0, g=0, mat=SHELL)


# ---------------------------------------------------------------- 節。両はしのふちが張り出した、甲羅の筒
def seg(a, b, ra, rb, w, sides=8, up=(0, 0, 1), flat=1.0, bulge=1.12, mid=2, cuff=1.08):
    """a 側は細く隠れ、b 側のふちが次の節にかぶさる"""
    a, b = V(*a), V(*b)
    L = np.linalg.norm(b - a)
    f = [.04] + [.04 + .76 * (i + 1) / (mid + 1) for i in range(mid)] + [.81, .85, .98, 1.02]
    r = []
    for x in f:
        q = (ra + (rb - ra) * x) * (1 + (bulge - 1) * math.sin(math.pi * min(1, x / .8)))
        q *= .88 if x == .04 else cuff if x in (.85, .98) else .84 if x > 1 else 1
        r.append((q, q * flat))
    loft([a + (b - a) * x for x in f], r, sides, w, up=up, width=.8, edge=.7)


TIPS = {}
LEGS = {  # 付け根, 足先, 太さ, ひざの高さ
    "l1": ((196, 112, 246), (338, 214), 1.0, 300), "l2": ((20, 142, 240), (-66, 372), 1.06, 318), "l3": ((-112, 126, 236), (-318, 318), 1.0, 300),
    "r1": ((150, -128, 236), (346, -292), .96, 262), "r2": ((24, -140, 238), (134, -380), 1.02, 300), "r3": ((-112, -126, 236), (-286, -326), 1.0, 300)}
for n, (h, t, k, kz) in LEGS.items():
    h, t = V(*h), V(*t, 0)
    d = (t - h) * V(1, 1, 0)
    P = [h, h + d * .44 + V(0, 0, kz - h[2]), h + d * .80 + V(0, 0, kz - 78 - h[2]), h + d * .98 + V(0, 0, 118 - h[2]), t]
    ns = chain(f"leg_{n}", P, "pelvis")
    TIPS[n] = ns
    o = norm(d)
    seg(P[0] - (P[1] - P[0]) * .12, P[1], 44 * k, 47 * k, {ns[0]: 1}, 8, up=(0, 0, 1))
    seg(P[1] - (P[2] - P[1]) * .12, P[2], 43 * k, 42 * k, {ns[1]: 1}, 7, mid=1, up=o)
    seg(P[2] - (P[3] - P[2]) * .10, P[3], 37 * k, 35 * k, {ns[2]: 1}, 7, mid=1, up=o)
    q = P[3] + (P[4] - P[3]) * -.12
    bend = o * 13
    loft([q, P[3] + (P[4] - P[3]) * .1 + bend * .4, P[3] + (P[4] - P[3]) * .45 + bend, P[3] + (P[4] - P[3]) * .78 + bend * .6, P[4]], [(24 * k, 24 * k), (29 * k, 30 * k), (21 * k, 24 * k), (11 * k, 13 * k), (1.5, 1.5)], 6, {ns[3]: 1}, up=o, width=.8, edge=.7)


# ---------------------------------------------------------------- はさみ
def claw(path, wid, thumb, twid, hand, thb, N_, thick, sides, teeth):
    """path: 掌から動かない指の先まで、thumb: 動く指。N_: はさみの平らな面の向き"""
    wide = lambda P, W, w, s: loft(P, [(x, x * k_) for x, k_ in W], s, w, up=N_, width=.9, edge=.7)
    wide(path, wid, {hand: 1}, sides)
    wide(thumb, twid, {thb: 1}, sides - 2)
    for P, W, w, other in ((path, wid, hand, thumb), (thumb, twid, thb, path)):       # 指の内側の、ぎざぎざの歯
        for i in range(teeth):
            f = (.52 if w == hand else .36) + (.40 if w == hand else .50) * i / teeth
            x = f * (len(P) - 1)
            j = min(int(x), len(P) - 2)
            p = P[j] + (P[j + 1] - P[j]) * (x - j)
            r = W[j][0] + (W[j + 1][0] - W[j][0]) * (x - j)
            o = other[min(len(other) - 1, max(1, int(f * len(other))))] - p
            tg = norm(P[j + 1] - P[j])
            o = norm(o - tg * (o @ tg) - N_ * (o @ N_))
            z = r * .42 + 3
            loft([p + o * r * .78, p + o * (r * .96 + z * .3), p + o * (r + z) + tg * z * .35], [z * .55, z * .42, .6], 4, {w: 1}, up=N_, width=.9)


K = 1.13
Cp = lambda px, py, k=0.0: W2(262 + (px - 262) * K, 428 + (py - 428) * K, 4 + k)
sh, el_, wr_ = W2(430, 468, 32), W2(292, 402, 8), W2(252, 414, 4)
chain("arm_r", [V(176, -96, 322), sh, el_, wr_], "carapace")
bone("claw_r", wr_, Cp(198, 262), "arm_r_03")
bone("claw_thumb_r", Cp(252, 326, 30), Cp(314, 118, 30), "claw_r")
seg(V(166, -84, 320), sh + (sh - V(176, -96, 322)) * .1, 50, 54, {"arm_r_01": 1}, 9)
seg(sh + (sh - el_) * .18, el_, 47, 50, {"arm_r_02": 1}, 9, up=SD, mid=3)
seg(el_ + (el_ - wr_) * .55, wr_ + (wr_ - el_) * .35, 44, 50, {"arm_r_03": 1}, 9, up=SD)
claw([Cp(*p) for p in ((262, 436), (240, 398), (204, 338), (186, 268), (190, 196), (216, 130), (256, 90), (306, 76))], [(34, .9), (56, .84), (82, .66), (84, .60), (66, .60), (42, .62), (23, .65), (2, 1)],
     [Cp(*p) for p in ((252, 334, 24), (252, 292, 80), (272, 252, 90), (306, 204, 70), (316, 112, 24))], [(24, .9), (40, .74), (35, .70), (23, .70), (2, 1)], "claw_r", "claw_thumb_r", SD, 1, 10, 6)
# 左の小さいはさみ。前に下ろし、地面に軽くつける
KL = .84
Lp = lambda px, py, k=0.0: (lambda q: W2(*q, 318 + k) + V(0, 0, 34))((700 + (px - 700) * KL, 566 + (py - 566) * KL))
L0, L1, L2, L3 = V(104, 146, 302), V(120, 250, 318), Lp(704, 530, -12), Lp(704, 572)
chain("arm_l", [L0, L1, L2, L3], "carapace")
ND = norm(SD + V(0, 0, .12))
bone("claw_l", L3, Lp(676, 690), "arm_l_03")
bone("claw_thumb_l", Lp(648, 640), Lp(524, 800), "claw_l")
seg(V(96, 112, 300), L1, 44, 46, {"arm_l_01": 1}, 8)
seg(L1 + (L1 - L2) * .3, L2, 40, 42, {"arm_l_02": 1}, 8, up=SD)
seg(L2 + (L2 - L3) * .5, L3 + (L3 - L2) * .3, 37, 40, {"arm_l_03": 1}, 8, up=SD)
claw([Lp(*p) for p in ((706, 556), (708, 600), (692, 664), (658, 728), (612, 780), (548, 812))], [(28, .9), (48, .84), (60, .68), (47, .66), (28, .68), (1.5, 1)],
     [Lp(*p) for p in ((654, 632), (606, 642), (562, 690), (532, 744), (522, 802))], [(20, .9), (30, .74), (27, .72), (18, .72), (1.5, 1)], "claw_l", "claw_thumb_l", ND, 1, 9, 5)


# ================================================================ 錨。大きいはさみの指の間にはさまれて下がる
AP = lambda px, py, k=0.0: Cp(px, py, 0) + SD * k
A0, A1 = AP(284, 160, 30), AP(140, 560, 60)                                 # 柄の上と、下の付け根
AX = norm(A1 - A0)
AB = norm(SR - AX * (SR @ AX))                                             # 腕の開く向き
AN = norm(np.cross(AX, AB))
bone("anchor", A0 + AX * 130, A0 + AX * 290, "claw_r")
AW = {"anchor": 1}
AL = np.linalg.norm(A1 - A0)
an = lambda x, y, z=0.0: A0 + AX * x + AB * y + AN * z
iron = dict(mat=IRON, width=1.7, edge=.75)
xs = [0, 62, 104, 140, 172, 214, 246, 290, 318, AL - 50, AL]
loft([an(x + rng.uniform(-6, 6), rng.uniform(-1.6, 1.6), rng.uniform(-1.6, 1.6)) for x in xs], [(13 + 10 * (x / AL) ** 1.6, 12 + 8 * (x / AL) ** 1.6) for x in xs], 6, AW, up=AN, quad=True, jit=.09, chip=.24, **iron)
loft([an(AL - 30, 0), an(AL + 20, 0), an(AL + 62, 0)], [(36, 24), (44, 27), (3, 5)], 6, AW, up=AN, quad=True, jit=.10, chip=.15, **iron)     # 下のとがり
for m in (1, -1):
    pts = [an(AL + 6, 4 * m), an(AL - 2, 48 * m), an(AL - 30, 88 * m), an(AL - 72, 115 * m), an(AL - 110, 124 * m)]
    pf, rf = [], []
    for a, b, ra, rb in zip(pts, pts[1:], ((24, 30), (21, 26), (18, 22), (15, 17)), ((21, 26), (18, 22), (15, 17), (12, 13))):
        pf += [a, (a + b) / 2 + rng.normal(0, 1.2, 3)]
        rf += [ra, ((ra[0] + rb[0]) / 2, (ra[1] + rb[1]) / 2)]
    loft(pf + [pts[-1]], rf + [(12, 13)], 6, AW, up=AN, quad=True, jit=.09, chip=.22, **iron)
    c, d = an(AL - 102, 123 * m), norm(-AX + AB * .10 * m)                  # 爪（かえし）
    s_ = np.cross(AN, d)
    X = [c - d * 6 + s_ * 44 + AN * 5, c - d * 6 - s_ * 44 + AN * 5, c + d * 84 + AN * 0, c - d * 6 + s_ * 44 - AN * 5, c - d * 6 - s_ * 44 - AN * 5, c + d * 12 + AN * 19, c + d * 12 - AN * 19]
    X = [np.array(x) + rng.normal(0, 2.2, 3) for x in X]
    facets(X, [[0, 1, 5], [1, 2, 5], [2, 0, 5], [3, 4, 6], [4, 2, 6], [2, 3, 6], [0, 1, 4, 3], [1, 2, 4], [0, 2, 3]], AW, IRON, 1.7, edge=.9)
for x, r in ((80, 23), (AL - 46, 27)):                                       # 帯金
    loft([an(x - 9, 0), an(x + 9, 0)], [(r, r - 1)] * 2, 6, AW, up=AN, quad=True, **iron)
beam(an(42, -8, -92), an(42, 8, 92), 11, 10, AW, up=AX, width=1.6, mat=IRON)                # 横木（ストック）
for z in (-88, 88):
    beam(an(42, 0, z - 7), an(42, 0, z + 7), 14, 13, AW, up=AX, width=1.6, mat=IRON)
for i in range(15):                                                         # さびがうろこのように重なって浮いた段
    x, sd = rng.uniform(120, AL - 20), rng.choice([-1, 1])
    if i < 9:
        r_, n_, p_ = 13 + 10 * (x / AL) ** 1.6, norm(AN * 1.0 + AB * sd * rng.uniform(.1, .9)), None
        p_, t_ = an(x, 0) + n_ * (r_ * .93), AX
    else:
        q_ = [an(AL - 2, 48 * sd), an(AL - 30, 88 * sd), an(AL - 72, 115 * sd)]
        j = rng.integers(0, 2)
        n_, t_ = norm(AN + AB * sd * rng.uniform(-.3, .3)), norm(q_[j + 1] - q_[j])
        p_ = q_[j] + (q_[j + 1] - q_[j]) * rng.random() + n_ * (21 - 3 * j)
    rock(p_, (rng.uniform(13, 27), rng.uniform(6, 11), 2.6), AW, 7, n=n_, t=t_, mat=IRON, g=0, bevel=.7, lo=.72)
RG = [an(-22 + 25 * math.cos(t), 25 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 11)]      # 輪
for a, b in zip(RG, RG[1:]):
    beam(a - (b - a) * .08, b + (b - a) * .08, 5, 5, AW, up=AN, width=1, mat=IRON)


# ---------------------------------------------------------------- ふじつぼ。甲羅の上に、古い主のしるし
def barnacle(p, n, r, w):
    n = norm(n)
    x = norm(np.cross(n, V(.2, .9, .4)))
    y = np.cross(n, x)
    R_ = [[OUT.vert(p + (x * math.cos(a) + y * math.sin(a)) * r * k * (1 + .12 * (i % 2)) + n * r * h, w) for i, a in enumerate(np.arange(7) * 2 * math.pi / 7 + k)] for k, h in ((1, -.15), (.58, .85), (.36, .80), (.25, .3))]
    for k in range(3):
        for i in range(7):
            j = (i + 1) % 7
            q = (np.array(OUT.v[R_[k][i]]) + np.array(OUT.v[R_[k][j]])) / 2 - p
            OUT.face([R_[k][i], R_[k][j], R_[k + 1][j], R_[k + 1][i]], SEA, q if k == 0 else n if k == 1 else -q + n * (q @ n), (rng.random() * .4, .2, (.3, .25, .8)[k], 1))
    OUT.face(R_[3], SEA, n, (.1, 0, 1, 1))


TRI = [(np.mean([OUT.v[i] for i in f], 0), n, OUT.w[f[0]]) for f, n, m in zip(OUT.f, OUT.n, OUT.m) if m == SHELL and len(f) == 3 and np.linalg.norm(np.cross(V(*OUT.v[f[1]]) - V(*OUT.v[f[0]]), V(*OUT.v[f[2]]) - V(*OUT.v[f[0]]))) > 260]
HOSTS = {"carapace": 16, "pelvis": 4, "arm_r_02": 4, "leg_l2_01": 4}
for b_, k in HOSTS.items():
    L = [(p, n) for p, n, w in TRI if b_ in w and w[b_] > .9 and (n[2] > -.1 or b_ == "claw_r") and side_at((p - SO) @ SF, (p - SO) @ SU)[1] >= 0 and not (b_ in ("carapace", "pelvis") and abs(p[1]) < 95 and p[0] < 180 and p[2] > 380)]
    for _ in range(max(1, k // 4)):                                          # かたまって付く
        c = L[rng.integers(len(L))][0]
        near = sorted(L, key=lambda q: np.linalg.norm(q[0] - c))[:9]
        for z in rng.choice(len(near), min(4, len(near)), replace=False):
            barnacle(near[z][0] + rng.normal(0, 2.5, 3), near[z][1], rng.uniform(6, 12.5), {b_: 1})


# ================================================================ 材質（見本）。UE の材質は別に作る
def make_materials():
    ms = []
    for name in MATS:
        m = bpy.data.materials.new(name)
        if m.node_tree is None:
            m.use_nodes = True
        nt = m.node_tree
        N, L = nt.nodes.new, nt.links.new
        bs = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
        bs.inputs["Roughness"].default_value, bs.inputs["Specular IOR Level"].default_value = .9, .2
        k = name.split("_")[-1]
        m.diffuse_color = {"Shell": (.06, .09, .16, 1), "Wood": (.16, .11, .07, 1), "Sail": (.35, .32, .27, 1), "Iron": (.14, .1, .07, 1), "Weed": (.06, .08, .02, 1), "Seashell": (.5, .4, .32, 1)}.get(k, (0, 0, 0, 1))
        ms.append(m)
        if k in ("Hole", "Eye", "Glass"):
            bs.inputs["Base Color"].default_value = {"Hole": (0, 0, 0, 1), "Eye": (.004, .004, .006, 1), "Glass": (.012, .014, .017, 1)}[k]
            bs.inputs["Roughness"].default_value, bs.inputs["Specular IOR Level"].default_value = (1, 0) if k == "Hole" else (.14, .5)
            continue
        att, sep, uv = N("ShaderNodeVertexColor"), N("ShaderNodeSeparateColor"), N("ShaderNodeUVMap")
        att.layer_name, uv.uv_map = "Col", "UVMap"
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

        def noise(s, det=5, rough=.6, sc=(1, 1, 1)):
            q, mp = N("ShaderNodeTexNoise"), N("ShaderNodeVectorMath")
            mp.operation = "MULTIPLY"
            mp.inputs[1].default_value = sc
            L(uv.outputs[0], mp.inputs[0])
            L(mp.outputs[0], q.inputs["Vector"])
            q.inputs["Scale"].default_value, q.inputs["Detail"].default_value, q.inputs["Roughness"].default_value = s, det, rough
            return q.outputs[0]
        edge, big, fine = mth("GREATER_THAN", R, .96), noise(1.6, 4), noise(13, 7, .7)
        tone = mth("ADD", mth("MULTIPLY", R, .55), mth("ADD", mth("MULTIPLY", big, .55), mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.0)))
        h = mth("MULTIPLY", fine, 1.6)
        if k == "Shell":                                                     # 深い海の青。所々に、さびのしみ。面の境目は暗いさび色
            col = mix(span(tone, .15, 1.0), (.007, .011, .021, 1), (.036, .060, .108, 1))
            vo = N("ShaderNodeTexVoronoi")
            vo.feature = "DISTANCE_TO_EDGE"
            vo.inputs["Scale"].default_value = 4.6
            L(uv.outputs[0], vo.inputs["Vector"])
            vc, vs = N("ShaderNodeTexVoronoi"), N("ShaderNodeSeparateColor")          # 細かな面ごとの濃淡
            vc.inputs["Scale"].default_value = 4.6
            L(uv.outputs[0], vc.inputs["Vector"])
            L(vc.outputs["Color"], vs.inputs[0])
            col = mix(mth("MULTIPLY", vs.outputs[0], .55), col, (.008, .012, .022, 1))
            h = mth("ADD", h, mth("MULTIPLY", vs.outputs[1], 2.0))
            wid = mth("MULTIPLY", span(noise(2.3, 3, .6), .42, .72), .030)               # 線の太さ 0〜0.03
            col = mix(mth("MULTIPLY", mth("LESS_THAN", vo.outputs[0], wid), .6), col, (.056, .034, .024, 1))
            col = mix(mth("MULTIPLY", span(noise(2.7, 5, .65), .55, .70), .55), col, (.060, .040, .028, 1))
            gap = span(noise(1.15, 3, .55), .47, .60)                               # 線が消える所（大きなむら）
            col = mix(mth("MULTIPLY", mth("MULTIPLY", edge, gap), span(fine, .42, .60, 0, .9)), col, (.064, .039, .027, 1))
            bs.inputs["Roughness"].default_value, bs.inputs["Specular IOR Level"].default_value = .62, .35
        elif k == "Wood":                                                    # 潮にさらされた古い木。木目は U に沿う
            gr = noise(9, 6, .7, (.16, 3.2, 1))
            col = mix(span(mth("ADD", mth("MULTIPLY", tone, .55), mth("MULTIPLY", gr, .75)), .38, .95), (.030, .022, .016, 1), (.190, .148, .110, 1))
            col = mix(mth("MULTIPLY", span(gr, .44, .38), .75), col, (.010, .007, .005, 1))
            col = mix(mth("MULTIPLY", edge, span(fine, .38, .6, .1, .8)), col, (.215, .165, .120, 1))
            h = mth("ADD", mth("MULTIPLY", gr, 3.2), mth("MULTIPLY", fine, .5))
        elif k == "Sail":
            cl = noise(22, 3, .6, (.25, 2.2, 1))
            col = mix(span(mth("ADD", tone, mth("MULTIPLY", cl, .3)), .3, 1.15), (.080, .070, .058, 1), (.300, .272, .228, 1))
            h = cl
        elif k == "Iron":
            col = mix(span(tone, .15, 1.0), (.022, .018, .015, 1), (.120, .092, .066, 1))
            col = mix(mth("MULTIPLY", span(noise(4, 5), .50, .66), .6), col, (.095, .048, .028, 1))
            col = mix(mth("MULTIPLY", edge, span(fine, .36, .6, .1, .85)), col, (.225, .185, .145, 1))
        elif k == "Weed":
            col = mix(R, (.014, .017, .005, 1), (.066, .068, .020, 1))
        else:
            col = mix(span(tone, .15, 1.05), (.20, .135, .100, 1), (.66, .55, .45, 1))
        if k in ("Shell", "Wood"):
            g2 = span(mth("ADD", G, mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.2)), .40, .62)
            a_ = mix(span(tone, .2, 1.0), (.20, .195, .185, 1), (.46, .452, .436, 1))
            if k == "Wood":
                a_ = mix(mth("MULTIPLY", span(gr, .45, .38), .7), a_, (.06, .057, .054, 1))
            col = mix(g2, col, a_)
        col = mix(mth("MULTIPLY", B, .93), col, (.004, .0035, .003, 1))
        L(col, bs.inputs["Base Color"])
        bp = N("ShaderNodeBump")
        bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .5, 1.0
        L(h, bp.inputs["Height"])
        L(bp.outputs[0], bs.inputs["Normal"])
    return ms


# ================================================================ Blender の物にする
H_BASE, H_KEY = np.array(OUT.v), np.array(OUT.v)                            # ふだんの形と、Healed = 1 の形
BK = wp(HU, 22, HW)
H_BASE[PATCH0:PATCH1] = BK + (H_BASE[PATCH0:PATCH1] - HC) * .5                # 穴の底の、さらに裏
H_BASE[PATCH0:PATCH1] -= np.outer((H_BASE[PATCH0:PATCH1] - BK) @ SL, SL) * .8
for a, b in SINK:                                                           # 灰のかけらは、船腹の下へ縮んで消える
    c = H_KEY[a:b].mean(0)
    H_KEY[a:b] = c - SL * 16 + (H_KEY[a:b] - c) * .05
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system, sc.unit_settings.scale_length, sc.unit_settings.length_unit = "METRIC", .01, "CENTIMETERS"      # 1単位 = 1cm
sc.render.fps = 30
bm = bmesh.new()
lc, uv = bm.loops.layers.float_color.new("Col"), bm.loops.layers.uv.new("UVMap")
dl, vn_ = bm.verts.layers.deform.verify(), bm.verts.layers.int.new("src_v")
fn = bm.faces.layers.int.new("src")
gn = list(BONES)
ix = {b: i for i, b in enumerate(gn)}
bv = []
for p, w in zip(OUT.v, OUT.w):
    x = bm.verts.new(p)
    for b, k in w.items():
        x[dl][ix[b]] = k
    x[vn_] = len(bv)
    bv.append(x)
for i, (f, mat, c) in enumerate(zip(OUT.f, OUT.m, OUT.c)):
    if len(set(f)) != len(f):
        continue
    try:
        x = bm.faces.new([bv[j] for j in f])
    except ValueError:
        continue
    x.material_index, x[fn] = mat, i
    for l, cc in zip(x.loops, c):
        l[lc] = cc
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-3], context="FACES_ONLY")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.normal_update()
nors = []
for x in bm.faces:
    i = x[fn]
    n, gr, off = OUT.n[i], OUT.g[i], OUT.c[i][0][0] * 7.3                     # 面ごとに模様をずらす
    a = int(np.argmax(np.abs(n)))
    if gr is not None:
        gr = norm(gr - n * (gr @ n)) if np.linalg.norm(gr - n * (gr @ n)) > .1 else norm(np.cross(n, V(.3, .5, .8)))
        side = np.cross(n, gr)
    for l in x.loops:
        co = np.array(l.vert.co)
        l[uv].uv = (co @ gr / 100 + off, co @ side / 100 + off * .37) if gr is not None else (co[(a + 1) % 3] / 100 + off, co[(a + 2) % 3] / 100 + off * .37)
        if OUT.sm[i] is not None:
            nors.append(tuple(norm(co - np.array(OUT.sm[i]))))
        else:
            nors.append(tuple(Vector(n) if Vector(n).dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Boss_WreckHermit")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Boss_WreckHermit", me)
sc.collection.objects.link(ob)
for m in make_materials():
    me.materials.append(m)
for g in gn:
    ob.vertex_groups.new(name=g)
me.normals_split_custom_set(nors)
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
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"

# ================================================================ 止まった姿
RD = lambda x=0, y=0, z=0: (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y") @ Matrix.Rotation(math.radians(x), 3, "X"))


def pose(name, rel=None, off=(0, 0, 0), move=None, feet=None):
    """rel: 親に対する回転（全体の軸。y が正で前へうつむく）、off: 体の移動、move: 骨ごとの移動。脚は、足先の節を床に残してひざを曲げる"""
    rel, move, feet = rel or {}, move or {}, feet or {}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    rot, loc = {}, {}
    for n, (h, t, p) in BONES.items():
        par = rot.get(p, Matrix.Identity(3))
        o = Vector(off) if n == "pelvis" else Vector(move.get(n, (0, 0, 0)))
        loc[n] = (loc[p] + par @ Vector(h - BONES[p][0]) if p else Vector(h)) + o
        if n.startswith("leg_") and n.endswith("_01"):                        # 3つの節を、付け根と足首の間で曲げる
            k = n[4:6]
            c = TIPS[k]
            J = [Vector(BONES[b][0]) for b in c]
            ln = [(J[i + 1] - J[i]).length for i in range(3)]
            end = J[3] + Vector(feet.get(k, (0, 0, 0)))
            q = [x + (loc[n] - J[0]) * (1 - i / 3) + (end - J[3]) * (i / 3) for i, x in enumerate(J)]
            for _ in range(60):
                q[3] = end.copy()
                for i in (2, 1, 0):
                    q[i] = q[i + 1] + (q[i] - q[i + 1]).normalized() * ln[i]
                q[0] = loc[n].copy()
                for i in (0, 1, 2):
                    q[i + 1] = q[i] + (q[i + 1] - q[i]).normalized() * ln[i]
            for i in range(3):
                rot[c[i]] = (J[i + 1] - J[i]).rotation_difference(q[i + 1] - q[i]).to_matrix()
            rot[c[3]] = Matrix.Identity(3)
        if n not in rot:
            rot[n] = par @ rel.get(n, Matrix.Identity(3))
        r, pb = arm.bones[n].matrix_local.to_3x3(), rig.pose.bones[n]
        pb.rotation_quaternion = (r.inverted() @ par.inverted() @ rot[n] @ r).to_quaternion()
        pb.location = r.inverted() @ par.inverted() @ o
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


STAND = pose("Stand")
tri, co = len(me.polygons), H_BASE
print("TRIS", tri, "VERTS", len(me.vertices), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
assert tri <= 60000 and all(0 < len(v.groups) <= 4 for v in me.vertices)
sc.frame_start, sc.frame_end = 0, 1
sc.frame_set(0)
os.makedirs(DEST, exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
tmp = os.path.join(DEST, "_new.fbx")                                          # FBX には Stand だけを入れる
bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"}, axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False, bake_anim=True, bake_anim_use_all_actions=True,
                         bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
os.replace(tmp, os.path.join(DEST, "wreck_hermit.fbx"))

# 骨が動きに足りるかを確かめる姿。FBX には入れない
ax = lambda d, a: Matrix.Rotation(math.radians(a), 3, Vector(d))              # d を軸に回す
pose("TestRaise", {"pelvis": RD(0, -8), "carapace": RD(0, -6), "head": RD(0, 4), "arm_r_01": ax(SD, -6), "arm_r_02": ax(SD, -16), "arm_r_03": ax(SD, -4), "claw_r": ax(SD, 20), "anchor": ax(SD, -128), "claw_thumb_r": ax(SD, 4),
                   "ship": RD(-3, -2), "eyestalk_l": RD(0, -10), "eyestalk_r": RD(0, -10), "antenna_l_01": RD(0, -30), "antenna_r_01": RD(0, -30), "antenna_l_02": RD(0, -20), "antenna_r_02": RD(0, -20),
                   "arm_l_01": RD(10, 0, -8), "claw_thumb_l": ax(ND, 14), "mouth_l": RD(-8), "mouth_r": RD(8)}, (-20, 0, 24))
pose("TestSlam", {"pelvis": RD(0, 8, 4), "carapace": RD(0, 6), "head": RD(0, -2), "arm_r_01": ax(SD, -7), "arm_r_02": ax(SD, 30), "arm_r_03": ax(SD, 20), "claw_r": ax(SD, 38), "anchor": ax(SD, -149),
                  "ship": RD(3, -3), "antenna_l_01": RD(0, -26), "antenna_r_01": RD(0, -26), "eyestalk_l": RD(0, 10), "eyestalk_r": RD(0, 10), "yard": ax(SD, 6), "arm_l_01": RD(12), "claw_l": ax(ND, -14)}, (40, 0, -30))
pose("TestDown", {"pelvis": RD(6, 4), "carapace": RD(0, 4), "head": RD(0, 10), "arm_r_01": ax(SD, -24), "arm_r_02": ax(SD, 26), "arm_r_03": ax(SD, 30), "claw_r": ax(SD, 54), "anchor": ax(SD, -164), "claw_thumb_r": ax(SD, -16),
                  "eyestalk_l": RD(-14, 44), "eyestalk_r": RD(14, 44), "eye_l": RD(0, 8), "eye_r": RD(0, 8), "antenna_l_01": RD(0, -6), "antenna_r_01": RD(0, -12), "antenna_l_02": RD(0, 2), "antenna_r_02": RD(0, 2), "antenna_l_04": RD(0, -56), "antenna_r_04": RD(0, -56), "antenna_l_05": RD(0, -30), "antenna_r_05": RD(0, -30),
                  "ship": RD(4, 2), "arm_l_01": RD(14), "arm_l_03": ax(ND, -22), "claw_l": ax(ND, -40)}, (14, 0, -104))
rig.animation_data.action = STAND
sc.frame_set(0)
for area_ in (a for s in bpy.data.screens for a in s.areas):                    # ファイルを開く欄に残る個人のフォルダー名を消す
    for space in area_.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "wreck_hermit.blend"))
print("DONE")
