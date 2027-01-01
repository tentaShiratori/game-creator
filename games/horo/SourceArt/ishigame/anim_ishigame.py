"""石亀の動きを作り、ishigame.fbx を書き出す。形、材質、骨は ishigame.blend のものをそのまま使う。

  blender --background ishigame.blend --python anim_ishigame.py [-- 出力先]

動き: Idle, Walk, HidePeek, Brace, ShellBlock, Tackle, Happy, Sad, Bow（30fps）と、止まった姿の Stand。root は動かさない。
出力: ishigame.fbx、ishigame_anim.blend、anim_ishigame_events.json（節目のコマ）。

座標は (前, 左, 上)。角度は (x, y, z) で、x+ は体の右側が下がる、y+ は前が下がる、z+ は左を向く。
動きの値は、すべて Stand からのずれ。双葉の揺れは、甲羅の動きからばねとして計算する。
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.dirname(os.path.abspath(__file__))
FPS = 30
rig = bpy.data.objects["Armature"]
mesh = bpy.data.objects["SK_Ally_Ishigame"]
arm = rig.data
sc = bpy.context.scene
sc.render.fps = FPS
Q3 = Matrix(((0, 1, 0), (-1, 0, 0), (0, 0, 1)))        # (前, 左, 上) → Blender の (左, 後ろ, 上)
Q3T = Q3.transposed()
I3 = Matrix.Identity(3)
HEAD = {b.name: Q3T @ b.head_local for b in arm.bones}
TIP = {b.name: Q3T @ b.tail_local for b in arm.bones}
REST = {b.name: b.matrix_local.to_3x3() for b in arm.bones}
PAR = {b.name: b.parent.name if b.parent else None for b in arm.bones}
ORDER = [b.name for b in arm.bones]
RX, RY = (lambda a: Matrix.Rotation(a, 3, "X")), (lambda a: Matrix.Rotation(a, 3, "Y"))
RD = lambda x=0, y=0, z=0: Matrix.Rotation(math.radians(z), 3, "Z") @ RY(math.radians(y)) @ RX(math.radians(x))
A = np.array
sin = lambda t: math.sin(2 * math.pi * t)


def smooth(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


bump = lambda f, a, w: math.exp(-((f - a) / w) ** 2)
ramp = lambda f, a, b: smooth((f - a) / (b - a))


# ---------------------------------------------------------------- 時間の線
def pchip(xs, ys):
    """値を通り、行きすぎないなめらかな線"""
    xs, ys = A(xs, float), A(ys, float)
    h = np.diff(xs)[:, None]
    d = np.diff(ys, axis=0) / h
    m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        a, b, w1, w2 = d[i - 1], d[i], 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        ok = a * b > 0
        m[i] = np.where(ok, (w1 + w2) / (w1 / np.where(ok, a, 1) + w2 / np.where(ok, b, 1)), 0)

    def f(t):
        t = min(max(t, xs[0]), xs[-1])
        i = min(int(np.searchsorted(xs, t, "right")) - 1, len(xs) - 2)
        H = h[i][0]
        s = (t - xs[i]) / H
        return ys[i] * (1 + 2 * s) * (1 - s) ** 2 + m[i] * H * s * (1 - s) ** 2 + ys[i + 1] * s * s * (3 - 2 * s) + m[i + 1] * H * s * s * (s - 1)
    return f


def curve(ks, loop=0):
    if loop:
        ks = [(f - loop, v) for f, v in ks] + ks + [(f + loop, v) for f, v in ks]
        g = pchip(*zip(*ks))
        return lambda t: g(t % loop)
    return pchip(*zip(*ks))


# ---------------------------------------------------------------- 値の名前
# off: 腰の移動。pel, sh（甲羅）, n1-3, hd, jaw, t1-2: 骨の角度。m1-3, hm, tm: 首、頭、尾の骨の移動（引っこむ、のばす）
# eye: (左の上まぶたを閉じる角度, 右, 下まぶた)。閉じきりは 84 と 12。bw: (眉を八の字にする角度, 上下)。leaf: (双葉の前後, 左右, 羽ばたき)
# ff, fh: 前足と後ろ足を甲羅の中へしまう度合い（0〜1）
# fl, fr, hl, hr: 足。(前, 左, 上, 手首の傾き, 指の傾き, 肘や膝を外へ開く角度)
BONE = {"pel": "pelvis", "sh": "shell", "n1": "neck_01", "n2": "neck_02", "n3": "neck_03", "hd": "head", "jaw": "jaw", "t1": "tail_01", "t2": "tail_02"}
KEY = {b: k for k, b in BONE.items()}
MOVE = {"pelvis": "off", "neck_01": "m1", "neck_02": "m2", "neck_03": "m3", "head": "hm", "tail_01": "tm"}
LEGS = {"fl": ("upperarm_l", "lowerarm_l", "hand_l", "fingers_l", 1), "fr": ("upperarm_r", "lowerarm_r", "hand_r", "fingers_r", 1),
        "hl": ("thigh_l", "calf_l", "foot_l", "toes_l", 1), "hr": ("thigh_r", "calf_r", "foot_r", "toes_r", 1)}
ROOTS = {"clavicle": "ff", "hip": "fh"}
SIZE = {**{k: 3 for k in BONE}, **{k: 3 for k in MOVE.values()}, "eye": 3, "bw": 2, "leaf": 3, "ff": 1, "fh": 1, **{k: 6 for k in LEGS}}
GROUP = {"neck": {"n1": .4, "n2": .35, "n3": .25}}
LAG = {"n1": .2, "n2": .4, "n3": .6, "hd": .8, "t1": 1, "t2": 2}

# build_ishigame.py の Stand と同じ値
STAND = {"off": (-.5, 0, -1), "pel": (0, 1.5, 0), "n1": (0, 1, -1), "n2": (0, 2, -3), "n3": (0, 0, -4), "hd": (4, -18, -11), "t1": (0, 0, 6), "m2": (1.6, 0, -.9), "m3": (1.5, 0, -1.3)}
STAND = {k: A(STAND.get(k, (0,) * n), float) for k, n in SIZE.items()}
F0 = {k: A((TIP[LEGS[k][2]].x + dx, TIP[LEGS[k][2]].y, TIP[LEGS[k][2]].z, 0, 0, 0)) for k, dx in (("fl", 1.5), ("fr", -2.5), ("hl", -1.5), ("hr", 1.5))}


def read(name):
    """ishigame.blend に入っている止まった姿から、親に対する回転と骨の移動を読む"""
    rig.animation_data.action = bpy.data.actions[name]
    sc.frame_set(0)
    bpy.context.view_layer.update()
    D, rel, mv = {}, {}, {}
    for b in ORDER:
        pb = rig.pose.bones[b]
        D[b] = (Q3T @ pb.matrix.to_3x3() @ REST[b].transposed() @ Q3).normalized()
        rel[b] = D[PAR[b]].transposed() @ D[b] if PAR[b] else D[b]
        mv[b] = Q3T @ REST[b] @ pb.location
    return rel, mv


FOLD, FMV = read("TestHide")
HIDE_Z = -FMV["pelvis"].z                                  # 腹の板が地面につくまで下がる長さ
# 頭と尾を中へしまった姿、目だけの姿、顔だけ出した姿
DOWN = dict(off=(.5, 0, 1 - HIDE_Z), pel=(0, -1.5, 0), ff=1, fh=1, t1=(0, 0, 144), t2=(0, 0, 20), tm=(8, 0, 3))
IN = dict(DOWN, n1=(0, -1, 1), n2=(0, -2, 3), n3=(0, 0, 4), hd=(-4, 22, 11), m1=(-6, 0, 0), m2=(-10.6, 0, .9), m3=(-9.5, 0, 1.3), hm=(-8, 0, -1), eye=(22, 22, 14))
OUTF = dict(DOWN, n1=(0, -1, 1), n2=(0, -2, 3), n3=(0, 0, -2), hd=(2, 9, -3), m1=(-4, 0, 0), m2=(-7.6, 0, .9), m3=(-5.5, 0, .3), hm=(-2, 0, -1.5), eye=(8, 8, 0))

# まぶたの回る軸（build_ishigame.py と同じ求め方）
V3 = lambda *a: Vector(a)
_ha = math.radians(4)
HF, HU = V3(math.cos(_ha), 0, -math.sin(_ha)), V3(math.sin(_ha), 0, math.cos(_ha))
EYE_D = (HF * .74 + V3(0, .67, 0) + HU * .02).normalized()
EIN = EYE_D.cross(HU).normalized()
EIN = EIN if EIN.y < 0 else -EIN
LID_AXIS = {}
for _m, _s in ((1, "l"), (-1, "r")):
    _f, _in = V3(EYE_D.x, EYE_D.y * _m, EYE_D.z), V3(EIN.x, EIN.y * _m, EIN.z)
    _t = (_in + HU * 1.15).normalized()
    _u1 = (_f - _t * _f.dot(_t)).normalized()
    _u2 = _t.cross(_u1)
    _u2 = _u2 if _u2.dot(HU) > 0 else -_u2
    LID_AXIS[_s] = (_t, _u1.cross(_u2).dot(_t))


def full(k, v):
    """1つの数は y の角度とみなす。足りない数は 0"""
    v = (0, v, 0) if np.isscalar(v) and k in BONE else np.atleast_1d(v)
    return A(tuple(v) + (0,) * (SIZE[k] - len(v)), float)


def plus(*ds):
    """姿の足し合わせ"""
    o = {}
    for d in ds:
        for k, v in spread(d).items():
            o[k] = o.get(k, 0) + full(k, v)
    return o


def spread(d):
    d = dict(d)
    for g, w in GROUP.items():
        if g in d:
            v = d.pop(g)
            v = A((0, v, 0) if np.isscalar(v) else v, float)
            for b, x in w.items():
                d[b] = v * x + (full(b, d[b]) if b in d else 0)
    return d


def part(d, w):
    return {k: full(k, v) * w for k, v in spread(d).items()}


def keys(*ks, loop=0, add=None):
    """(コマ, {名前: ずれ}) の列 → 名前ごとの線。最初と最後に書かなかった名前は 0"""
    C = {}
    ks = [(f, spread(d)) for f, d in ks]
    for n in {n for _, d in ks for n in d}:
        pts = [(f, full(n, d[n])) for f, d in ks if n in d]
        if not loop:
            for f in (ks[0][0], ks[-1][0]):
                if f not in [p[0] for p in pts]:
                    pts.append((f, np.zeros(SIZE[n])))
        C[n] = curve(sorted(pts, key=lambda p: p[0]), loop)
    return over(C, add or {})


def over(C, add):
    """線に、時間の式を足す"""
    C = dict(C)
    for n, fn in add.items():
        g = C.get(n)
        C[n] = (lambda t, fn=fn, g=g, n=n: full(n, fn(t)) + (g(t) if g else 0))
    return C


# ---------------------------------------------------------------- 骨を解く
ang = lambda x, z: math.atan2(z, x)
_nm = {g.index: g.name for g in mesh.vertex_groups}
PAW = {}
for _v in mesh.data.vertices:
    _g = _nm[max(_v.groups, key=lambda g: g.weight).group]
    if _g.split("_")[0] in ("hand", "fingers", "foot", "toes"):
        PAW.setdefault(_g, []).append(Q3T @ _v.co - HEAD[_g])
PAW = {k: A(v) for k, v in PAW.items()}
SHELL = A([Q3T @ v.co - HEAD["shell"] for v in mesh.data.vertices if _nm[max(v.groups, key=lambda g: g.weight).group] == "shell"])
SHELL = SHELL[SHELL[:, 2] < SHELL[:, 2].min() + 16]
LOW0 = {k: min(-.02, min((PAW[b] @ A((0, 0, 1))).min() + HEAD[b].z for b in l[2:4])) for k, l in LEGS.items()}
MISS = {}


def leg(k, S, v, slide=True):
    """戻り値は (骨の向き, 足の付け根をずらす長さ)。足が短いので、届かない分は甲羅の中で付け根を寄せる
    足の付け根（指の根もと）を地面の座標で決め、そこから手首（かかと）、肘（膝）を解く。まず真横の面で解き、左右へは肩を軸に倒す"""
    up, lo, en, fi, bend = LEGS[k]
    a, b, c, e = HEAD[up], HEAD[lo], HEAD[en], TIP[en]
    bx, by, bz, pitch, tilt, splay = v
    foot, toe = RY(math.radians(pitch)), RY(math.radians(tilt))
    lat = c.y - a.y                                     # 肩から見た手首の、もとの左右のずれ
    W = Vector((bx, by, bz)) - foot @ (e - c)
    low = min((PAW[en] @ A(foot[2])).min(), (foot @ (HEAD[fi] - c)).z + (PAW[fi] @ A((foot @ toe)[2])).min())
    W.z += max(0, LOW0[k] - W.z - low)                  # 足の裏を床に入れない
    d = W - S
    l1, l2 = math.hypot(b.x - a.x, b.z - a.z), math.hypot(c.x - b.x, c.z - b.z)
    dz = -math.sqrt(max(d.y ** 2 + d.z ** 2 - lat ** 2, 1))
    phi = math.atan2(d.z, d.y) - math.atan2(dz, lat)
    L = math.hypot(d.x, dz)
    gap = L - (l1 + l2) * .99
    if gap > 0 and slide:
        v_ = d.normalized() * gap
        MISS.setdefault(k, []).append(round(gap, 1))
        return leg(k, S + v_, v, False)[0], v_
    D = min(max(L, abs(l1 - l2) + .5), (l1 + l2) * .999)
    th = ang(d.x, dz) + bend * math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1))
    K = A((l1 * math.cos(th), l1 * math.sin(th)))
    w = A((d.x, dz)) / L * D
    M = RX(phi)
    if splay:
        M = Matrix.Rotation(math.radians(splay), 3, Vector(d).normalized()) @ M
    return {up: M @ RY(ang(b.x - a.x, b.z - a.z) - th), lo: M @ RY(ang(c.x - b.x, c.z - b.z) - ang(*(w - K))), en: foot, fi: foot @ toe}, Vector()


def slerp(a, b, w):
    return a.to_quaternion().slerp(b.to_quaternion(), w).to_matrix()


def solve(C, f, lag=1.0, leaf=(0, 0, 0)):
    """C: 名前 → 時間の線（Stand からのずれ）。首は先へ行くほど、甲羅は腰より、少し遅れる"""
    c = lambda n, t=f: C[n](t) if n in C else np.zeros(SIZE[n])
    val = {n: STAND[n] + c(n, f - LAG.get(n, 0) * lag) for n in SIZE if n not in LEGS}
    val["sh"] = val["sh"] + .5 * (c("pel", f - 2.2 * lag) - c("pel"))      # 重い甲羅は、腰に遅れてついてくる
    D, P, move = {}, {}, {}
    for b in ORDER:
        p, (stem, _, s) = PAR[b], b.rpartition("_")
        if p is None:
            D[b], P[b] = I3, HEAD[b].copy()
            continue
        m = -1 if s == "r" else 1
        mv = Vector()
        if b in MOVE:
            mv = Vector(val[MOVE[b]])
        elif stem in ROOTS:
            mv = FMV[b] * float(val[ROOTS[stem]][0])
        elif stem == "brow":
            mv = Vector((0, 0, val["bw"][1]))
        if b == "pelvis":                                  # 腹の板を床に入れない
            R = RD(*val["pel"])
            low = (P[p] + HEAD[b] - HEAD[p] + mv + R @ (HEAD["shell"] - HEAD[b])).z + (SHELL @ A((R @ RD(*val["sh"]))[2])).min()
            mv.z += max(0, .02 - low)
        move[b] = mv
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p] + mv)
        if b in D:
            continue
        if b in KEY:
            D[b] = D[p] @ RD(*val[KEY[b]])
        elif stem in ("lid", "lidlow"):
            t, sg = LID_AXIS[s]
            a = -val["eye"][0 if s == "l" else 1] if stem == "lid" else val["eye"][2]
            D[b] = D[p] @ Matrix.Rotation(math.radians(float(a) * sg), 3, t)
        elif stem == "brow":
            D[b] = D[p] @ RD(-val["bw"][0] * m, 0, 0)
        elif b == "leaf_stem":
            D[b] = D[p] @ RD(val["leaf"][1] + leaf[1], val["leaf"][0] + leaf[0], 0)
        elif stem == "leaf":
            D[b] = D[p] @ RD((val["leaf"][2] + leaf[2]) * m, .3 * leaf[0], 0)
        elif stem in ("upperarm", "thigh"):
            k = next(k for k, l in LEGS.items() if l[0] == b)
            w = float(np.clip(val["ff" if k[0] == "f" else "fh"][0], 0, 1))
            R, v = leg(k, P[b], F0[k] + c(k))
            P[b] = P[b] + v * (1 - w)
            move[b] = D[p].transposed() @ v * (1 - w)
            if w:
                G, q = {}, p
                for x in LEGS[k][:4]:
                    G[x] = (G[q] if q in G else D[p]) @ FOLD[x]
                    q = x
                R = {x: slerp(R[x], G[x], w) for x in R}
                q, low = P[b], 9                         # しまう途中の足が床へ入らないよう、付け根ごと持ち上げる
                for i, x in enumerate(LEGS[k][:4]):
                    if x in PAW:
                        low = min(low, q.z + (PAW[x] @ A(R[x][2])).min())
                    if i < 3:
                        q = q + R[x] @ (HEAD[LEGS[k][i + 1]] - HEAD[x])
                if low < 0:
                    P[b] = P[b] - Vector((0, 0, low))
                    move[b] = move[b] - D[p].transposed() @ Vector((0, 0, low))
            D.update(R)
        else:
            D[b] = D[p].copy()
    return D, P, move


# ---------------------------------------------------------------- 双葉のばね
def sprout(C, n, loop, lag, sec=None):
    """甲羅の上の揺れから、双葉の遅れと跳ねを計算する。sec: くり返す区間（始まり, 終わり）"""
    tip = lambda f: (lambda D, P, _: (P["leaf_stem"] + D["shell"] @ Vector((0, 0, 7)), D["shell"]))(*solve(C, f, lag))
    T = [tip(f % n if loop else f) for f in range(n + (0 if loop else 1))]
    N = len(T)

    def run(ix, st):
        out = []
        th, v = st
        for i in ix:
            if loop or sec and i >= sec[0]:
                lo, M = (0, n) if loop else (sec[0], sec[1] - sec[0])
                g = lambda j: lo + (j - lo) % M
            else:
                g = lambda j: min(max(j, 0), N - 1)
            a = T[g(i + 1)][0] - 2 * T[g(i)][0] + T[g(i - 1)][0]
            a = T[g(i)][1].transposed() @ a
            drive = A((-5.5 * a.x, 5.5 * a.y, -7 * a.z)) * .33
            out.append(30 * np.tanh(th / 30))
            for _ in range(4):
                v = v + (-W_ ** 2 * th - 2 * .13 * W_ * v + drive) * .25
                th = th + v * .25
        return out, (th, v)
    W_ = 2 * math.pi / 11
    zero = (np.zeros(3), np.zeros(3))
    if loop:
        st = zero
        for _ in range(8):
            out, st = run(range(n), st)
        return out + [out[0]]
    if sec:
        st = zero
        for _ in range(8):
            L, st = run(range(*sec), st)
        out, _ = run(range(sec[0]), zero)
        for i in range(12):                              # くり返しの始まりへ、なめらかにつなぐ
            w, f = smooth((i + 1) / 13), sec[0] - 12 + i
            out[f] = out[f] * (1 - w) + L[(f - sec[0]) % len(L)] * w
        return out + L + [L[0]]
    return run(range(n + 1), zero)[0]


LEAF = {}


def action(name, n, C, loop=False, lag=1.0, sec=None, ends=None):
    """ends: (始め, 終わり) の双葉の値。前後の動きとつなぐため"""
    act = bpy.data.actions.get(name)
    if act:
        bpy.data.actions.remove(act)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    lf = [np.zeros(3)] * (n + 1) if name == "Stand" else sprout(C, n, loop, lag, sec)
    if not loop and name != "Stand":
        a, b = ends or (np.zeros(3), np.zeros(3))
        lf = [v + (a - lf[0]) * (1 - smooth(f / 6)) for f, v in enumerate(lf)]
        if not sec:
            w = lambda f: smooth((f - n + 12) / 12)
            lf = [v * (1 - w(f)) + b * w(f) for f, v in enumerate(lf)]
    LEAF[name] = lf
    MISS.clear()
    last = {}
    # 終わりの姿を決めた姿にぴたりと合わせるため、くり返さない動きは最後に遅れをなくす
    rows = [solve(C, f % n if loop else f, lag if loop or sec or ends else lag * (1 - smooth((f - n + 10) / 10)), lf[f]) for f in range(n + 1)]
    for b in ORDER:
        pb, r, p = rig.pose.bones[b], Q3T @ REST[b], PAR[b]
        pb.rotation_mode = "QUATERNION"
        for f, (D, _, move) in enumerate(rows):
            q = (r.transposed() @ (D[p].transposed() if p else I3) @ D[b] @ r).to_quaternion()
            if b in last and last[b].dot(q) < 0:
                q.negate()
            last[b] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f, group=b)
            pb.location = r.transposed() @ move[b] if b in move else (0, 0, 0)
            pb.keyframe_insert("location", frame=f, group=b)
    act.use_frame_range = True
    act.frame_start, act.frame_end, act.use_cyclic = 0, n, loop
    print("ACTION", name, n, "frames; shoulder / hip slide (cm):", {k: max(v) for k, v in MISS.items()})


def blinks(*at, w=1.5, deep=78):
    """まばたき。(左, 右, 下)"""
    def g(f):
        s = min(1, sum(bump(f, a, w) for a in at))
        return A((deep * s, deep * s, 10 * s))
    return g


# ---------------------------------------------------------------- Idle
IDLE_N = 156
SOFT = dict(jaw=2)                                         # 低い所から見ても不機嫌に見えないよう、口を少しゆるめる


def idle():
    """小さく息をしながら、左をうかがう → 縮こまる → 右をうかがう → ほっとする"""
    N = IDLE_N
    br = lambda f: sin(3 * f / N)
    L_, R_ = dict(neck=(0, 0, 11), n1=(0, 0, 3), hd=(-4, 1, 16)), dict(neck=(0, 2, -7), hd=(2, 2, -14))
    C = keys(
        (0, dict(SOFT, neck=0, hd=0, off=(0,), pel=0, m2=(0,), m3=(0,), bw=(0, 0))),
        (22, dict(SOFT, neck=0, hd=0, off=(0,), pel=0, m2=(0,), m3=(0,), bw=(0, 0))),
        (30, plus(SOFT, L_, dict(off=(.3, .5, 0), m2=(.6,), m3=(.5,), bw=(3, .15)))),
        (52, plus(SOFT, L_, dict(off=(.3, .5, 0), m2=(.6,), m3=(.5,), bw=(3, .15), hd=(0, -1, 3)))),
        (58, plus(dict(jaw=1), part(L_, .2), dict(off=(-1, 0, -.8), pel=(0, 1, 0), m2=(-1.3, 0, -.5), m3=(-1.3, 0, -.5), hd=(0, 2, 0), bw=(5, 0)))),   # 何か聞こえた気がして、首をすくめる
        (70, plus(dict(jaw=1), part(R_, .1), dict(off=(-1, 0, -.8), pel=(0, 1, 0), m2=(-1.3, 0, -.5), m3=(-1.3, 0, -.5), hd=(0, 2, 0), bw=(5, 0)))),
        (80, plus(SOFT, R_, dict(off=(0, -.5, 0), pel=0, m2=(1, 0, -.5), m3=(1, 0, -.5), bw=(4, .15)))),
        (104, plus(SOFT, R_, dict(off=(0, -.5, 0), pel=0, m2=(1, 0, -.5), m3=(1, 0, -.5), bw=(3, .15), hd=(0, 1, -2)))),
        (118, dict(jaw=4, neck=(0, 2, 0), hd=(0, 1, 0), off=(0, 0, -.5), pel=0, m2=(0,), m3=(0,), bw=(0, 0))),                       # ほっと息をはく
        (136, dict(SOFT, neck=0, hd=0, off=(0,), pel=0, m2=(0,), m3=(0,), bw=(0, 0))),
        loop=N,
        add={"off": lambda f: (0, 0, .35 * br(f)), "sh": lambda f: (0, -.7 * br(f - 2), 0), "n1": lambda f: .9 * br(f - 3), "hd": lambda f: 4 - .6 * br(f - 4), "m3": lambda f: (.6, 0, -.6),
             "eye": blinks(26, 74, 78.5, 113), "t1": lambda f: (0, 0, 7 * sin(2 * f / N)), "t2": lambda f: (0, 0, 7 * sin(2 * f / N - .12)),
             "leaf": lambda f: (2.5 * sin(3 * f / N - .1), 4 * sin(2 * f / N + .2), 4 * sin(3 * f / N - .2))})
    return N, C, True


# ---------------------------------------------------------------- Walk
WALK_N, WALK_CMS = 18, 34
WALK_ON = {"hl": 0, "fl": .22, "hr": .5, "fr": .72}            # 足が着く時刻（1周を1とする）
WALK_DUTY = .66


def walk():
    """短い足で、左右に揺れながらよちよち歩く"""
    N, adv = WALK_N, WALK_CMS / FPS * WALK_N
    st = adv * WALK_DUTY

    def step(k):
        x0 = {"f": 27.5, "h": -20.5}[k[0]] - F0[k][0]
        hi = 4.6 if k[0] == "f" else 3.6
        sw = curve([(0, A((-st / 2, 0, 0, 0))), (.22, A((-st / 2 - .4, hi * .65, 20, 8))), (.55, A((st * .15, hi, 10, 6))), (.82, A((st / 2 + .6, hi * .4, -5, 0))), (1, A((st / 2, 0, 0, 0)))])

        def g(f):
            u = (f / N - WALK_ON[k]) % 1
            if u < WALK_DUTY:
                return A((x0 + st * (.5 - u / WALK_DUTY), 0, 0, 0, 0, 0))
            x, up, p, t = sw((u - WALK_DUTY) / (1 - WALK_DUTY))
            return A((x0 + x, (1 if k[1] == "l" else -1) * .25 * up, up, p, t, 0))
        return g
    s = lambda f, p, n=1: sin(n * f / N - p)
    C = keys((0, dict(SOFT)), loop=N, add={
        "off": lambda f: (.3 * s(f, .1, 2), -1.3 * s(f, .12), .1 + .65 * s(f, .05, 2)),
        "pel": lambda f: (4.6 * s(f, .10), .9 * s(f, .2, 2), 3.2 * s(f, .0)),
        "sh": lambda f: (1.3 * s(f, .30), .8 * s(f, .38, 2), 0),
        "n1": lambda f: (-2 * s(f, .14), 0, -1.5 * s(f, .05)), "n2": lambda f: (0, 1.2 * s(f, .2, 2), -1 * s(f, .1)),
        "m2": lambda f: (.8 + .5 * s(f, .15, 2), 0, 0), "hd": lambda f: (-2.5 * s(f, .18), -1 + 2.2 * s(f, .45, 2), 5 - 1.2 * s(f, .1)),
        "t1": lambda f: (0, 0, -9 * s(f, .2)), "t2": lambda f: (0, 0, -9 * s(f, .34))})
    C.update({k: step(k) for k in LEGS})
    return N, C, True


# ---------------------------------------------------------------- HidePeek
HP = {"flinch": 2, "head_in": 7, "hidden": 10, "hold": 30, "eyes_out": 42, "face_out": 70, "half_out_hold": 84, "legs_out": 92, "stand": 104}
HP_N = 112


def hidepeek():
    """びくっとする → 頭、足の順に素早く引っこむ → 間 → 目だけ → そっと顔を出し、左右をうかがう → 立つ"""
    EYES = plus(part(IN, .42), part(OUTF, .58), dict(eye=(-8, -8, -6), hd=(0, -4, 0)))
    legs = lambda w: {k: full(k, v) * w for k, v in DOWN.items()}
    body = lambda d: {k: v for k, v in d.items() if k not in DOWN}
    C = keys(
        (0, {}),
        (2, dict(off=(-1.2, 0, 1.3), pel=-3, neck=3, hd=(0, 2, 0), eye=(-14, -14, -8), bw=(8, .5), jaw=7, m2=(-.8, 0, -.6), m3=(-.8, 0, -.8), ff=0, fh=0, t1=0, t2=0, tm=(0,))),
        (3, dict(ff=0, fh=0, eye=(-10, -10, -6), jaw=6)),
        (5, dict(off=(-.8, 0, -2.2), pel=-1.5, t1=(0, 0, 60), tm=(2, 0, 1))),
        (7, plus(body(IN), dict(eye=(50, 50, 0)))),
        (8, dict(off=(.5, 0, .4 - HIDE_Z), ff=.9, fh=.9, pel=-1.5, jaw=0)),
        (9, plus(legs(1), dict(off=(0, 0, -.15)))),
        (11, plus(legs(1), dict(off=(0, 0, .5)), body(IN), dict(eye=(62, 62, 0), bw=(-2, 0)))),
        (13, plus(legs(1), body(IN), dict(eye=(62, 62, 0)))),
        (30, plus(IN, dict(eye=(62, 62, 0), jaw=0, bw=(8, 0)))),
        (34, plus(IN, dict(eye=(0, 0, 0), jaw=0, bw=(8, 0)))),
        (42, plus(EYES, dict(bw=(8, .2)))),
        (47, plus(EYES, dict(bw=(8, .2), hd=(0, 0, 9)))), (53, plus(EYES, dict(bw=(8, .2), hd=(0, 0, 9)))),
        (57, plus(EYES, dict(bw=(8, .2), hd=(0, 0, -9)))), (62, plus(EYES, dict(bw=(8, .2), hd=(0, 0, -8)))),
        (70, plus(OUTF, dict(bw=(7, .2), jaw=2))),
        (75, plus(OUTF, dict(bw=(6, .2), jaw=3, hd=(-3, -2, 15), eye=(-8, -8, 0)))), (80, plus(OUTF, dict(bw=(6, .2), jaw=3, hd=(-3, -2, 15), eye=(-8, -8, 0)))),
        (86, plus(OUTF, dict(bw=(5, .2), jaw=3, hd=(0, -2, -6), eye=(-8, -8, 0)))),
        (91, plus(OUTF, dict(bw=(4, .1), jaw=3, hd=(0, -3, 2)))),
        (94, dict(ff=.55, fh=.5, off=(.4, 0, 1.2 - HIDE_Z), pel=(0, -2, 0), t1=(0, 0, 130), t2=(0, 0, 18), tm=(7, 0, 2.5))),
        (98, dict(ff=.06, fh=0, off=(0, 0, -3.4), pel=(0, -2.5, 0), t1=(0, 0, 50), t2=(0, 0, 5), tm=(1, 0, .5))),
        (104, dict(ff=0, fh=0, off=(0, 0, .5), pel=(0, -.6, 0), t1=(0, 0, -6), t2=(0, 0, -4), tm=(0,), neck=-2, hd=-1, m1=(0,), m2=(.5,), m3=(.3,), hm=(0,), eye=(0,), jaw=3, bw=(2, 0))),
        (HP_N, {}))
    sh = lambda f: (ramp(f, 12, 15) * (1 - ramp(f, 22, 29)) + .35 * ramp(f, 34, 40) * (1 - ramp(f, 60, 68))) * math.sin(f * 2 * math.pi / 3.5)        # 中で震える
    C = over(C, {"sh": lambda f: (.45 * sh(f), 0, 0), "off": lambda f: (0, .10 * sh(f), 0), "hd": lambda f: (.7 * sh(f), 0, 0), "eye": blinks(49.5, 78, 88)})
    return HP_N, C


# ---------------------------------------------------------------- Brace
FWD = 14
BR = {"flinch": 6, "hesitate_end": 27, "steps_start": 28, "steps_end": 55, "set": 58, "eyes_up": 69, "loop_start": 76, "loop_end": 124}
BR_N, PER = BR["loop_end"], 48
STEP = {"fl": ((28, 33), (41, 46)), "hr": ((31, 36), (44, 49)), "fr": ((34, 39), (47, 52)), "hl": ((37, 42), (50, 55))}      # 小さな2歩ずつ
# 踏んばった姿。首は前へのばして低く、顔は上げる（頭が甲羅の縁に当たらない）
WIDE = {"fl": (FWD + 5, 3), "fr": (FWD + 6, -3), "hl": (FWD - 4, 2.5), "hr": (FWD - 4.5, -2.5)}
HOLD = dict(off=(FWD + 3, 0, -2.6), pel=(0, 4.5, 0), n1=(0, 2, 0), n2=(0, -3, 2), n3=(0, -4, 3), m1=(1, 0, -.4), m2=(1.5, 0, -.8), m3=(1.5, 0, -.6), hm=(.6, 0, 0),
            hd=(-4, -5, 8), jaw=2, eye=(-7, -7, 0), bw=(5, .2), t1=(0, 6, -6), **WIDE)


def tremble(f):
    """24コマでひと回りする、震えと浅い息"""
    k = .75 + .25 * sin(f / 24)
    a, b = 1.9 * k * sin(f / 4 + .05), 1.9 * k * sin(f / 4 + .30)
    return {"off": A((.06 * b, .17 * a, .10 * b + .25 * sin(f / 24))), "pel": A((.35 * a, .15 * b, 0)), "sh": A((.35 * b, -.4 * sin(f / 24 - .1), .25 * a)),
            "n1": A((0, .5 * sin(f / 24 - .1), 0)), "hd": A((.7 * b, .25 * a - .4 * sin(f / 24 - .15), .35 * a)), "jaw": A((0, .7 + .4 * b, 0))}


def shaking(amp, t0=0):
    return {k: (lambda f, k=k: tremble(f - t0)[k] * amp(f)) for k in tremble(0)}


def brace():
    """こわくて一度身を引く → 震えてためらう → 一歩ずつ前へ出る → 足を開いて踏んばる → 目を上げ、前を見すえる（震えたまま続く）"""
    back = dict(off=(-4.5, 0, -2.2), pel=(0, -1, 0), neck=(0, 3, 0), m1=(-1.5,), m2=(-3.4,), m3=(-3.4,), hm=(-1, 0, -.5), hd=(0, 9, 4), eye=(30, 30, 8), bw=(9, 0), jaw=1)
    H = {k: v for k, v in HOLD.items() if k not in LEGS}
    low = dict(pel=(0, 3, 0), n1=(0, 2, 0), m1=(0, 0, -.4), m2=(-.5, 0, -.8), m3=(-.5, 0, -.6), hd=(-2, 11, 7), eye=(34, 34, 10), bw=(8, 0), jaw=0)
    C = keys(
        (0, {}),
        (3, dict(off=(-2, 0, .8), pel=-1, neck=3, hd=(0, 1, 0), m2=(-1, 0, -.5), m3=(-1, 0, -.6), eye=(-12, -12, -6), bw=(8, .4), jaw=5)),
        (9, back),
        (16, plus(back, dict(hd=(0, 4, -3), eye=(6, 6, 0), off=(-.5, 0, -.3)))),
        (20, plus(back, dict(hd=(0, -4, 1), eye=(-22, -22, -4)))),                 # ちらりと前を見て、
        (24, plus(back, dict(hd=(0, 7, 0), eye=(40, 40, 6), off=(-.8, 0, -.8), m3=(-.8,)))),   # ぎゅっと目をつぶる
        (30, dict(low, off=(-1, -1.3, -2), pel=(-2, 2, 0))),
        (36, dict(low, off=(3.5, .9, -2.6), pel=(2, 3, 1.5))),
        (42, dict(low, off=(7.5, -1, -2), pel=(-2, 2.5, 0))),
        (48, dict(low, off=(11.5, 1, -2.6), pel=(2, 3.5, -1.5))),
        (53, dict(low, off=(FWD + 1.5, -.6, -2.2), pel=(-1, 3, 0))),
        (57, dict(low, off=(FWD + 3.4, 0, -4.2), pel=(0, 6, 0), n1=(0, 3, 0))),            # ぐっと腰を落とす
        (61, plus(H, {k: full(k, v) - full(k, HOLD.get(k, 0)) for k, v in low.items() if k in ("hd", "eye", "bw", "jaw")}, dict(off=(.2, 0, -.4)))),
        (65, plus(H, dict(hd=(0, 11, -2), eye=(40, 40, 8), bw=(3, -.2)))),
        (69, plus(H, dict(hd=(0, -1.5, 0), eye=(-3, -3, 0)))),
        (73, H), (BR_N, H))
    for k, ((a, b), (a2, b2)) in STEP.items():
        e = full(k, WIDE[k])
        h, up = e * .48, lambda x: full(k, (0, 0, x, 8, 4))
        C[k] = curve([(0, e * 0), (a, e * 0), ((a + b) / 2, h * .5 + up(3.6)), (b, h), (a2, h), ((a2 + b2) / 2, (h + e) / 2 + up(3.6)), (b2, e), (BR_N, e)])
    C = over(C, shaking(lambda f: 1.5 * ramp(f, 8, 12) * (1 - ramp(f, 27, 31)) + .7 * ramp(f, 27, 31) * (1 - ramp(f, 62, 72)) + ramp(f, 62, 72), BR["loop_start"]))
    C = over(C, {"eye": blinks(BR["loop_start"] + 32, deep=70)})
    return BR_N, C


# ---------------------------------------------------------------- ShellBlock
SB = {"tuck": 6, "ready": 9, "hit": 10, "pushed_end": 18, "hold_end": 34, "peek": 46, "regain_start": 44, "regain_end": 62}
SB_N, PUSH = 72, 9


def shellblock():
    """頭を下げて甲羅を前へ向ける → 受けて押され、足がずり下がる → こらえる → 顔を出しながら、元の場所へ踏み直す"""
    H = {k: v for k, v in HOLD.items() if k not in LEGS}
    tuck = plus(H, dict(off=(1.5, 0, -2.2), pel=(0, 1.5, 0), sh=(0, 9, 0), m1=(-6, 0, -1.2), m2=(-9.5, 0, -.4), m3=(-8.5, 0, 0), hm=(-6, 0, -1), n1=(0, -4, 0), hd=(0, 14, 0), eye=(75, 75, 12), jaw=-2, bw=(2, -.2)))
    half = plus(H, dict(off=(-PUSH, 0, -.8), m1=(-3, 0, -1.6), m2=(-4, 0, -.8), m3=(-3, 0, -.6), hm=(-1.5, 0, -.5), hd=(0, 5, 0), eye=(35, 35, 8), pel=(0, 2, 0)))
    C = keys(
        (0, H),
        (3, plus(H, dict(off=(-1.5, 0, -.3), pel=(0, -1, 0), eye=(20, 20, 4), m2=(-1.5, 0, -.6), m3=(-1.5, 0, -.8), hd=(0, 8, 0)))),
        (7, tuck), (9.5, tuck),
        (11, plus(tuck, dict(off=(-3.5, 0, 1.2), pel=(0, -7, 0), sh=(0, -6, 0)))),
        (14, plus(tuck, dict(off=(-PUSH + 1, 0, .2), pel=(0, -2, 0), sh=(0, 1.5, 0)))),
        (18, plus(tuck, dict(off=(-PUSH, 0, -.4), pel=(0, 1, 0), sh=(0, 0, 0)))),
        (26, plus(tuck, dict(off=(-PUSH + 1.2, 0, -.2), pel=(0, 1.5, 0)))),              # 押し返す
        (34, plus(tuck, dict(off=(-PUSH + .8, 0, .2), pel=(0, 0, 0)))),
        (41, plus(half, dict(eye=(25, 25, 4), m2=(-.5, 0, -.8), m3=(-.5, 0, -1), hd=(0, 6, 0)))),
        (46, plus(half, dict(eye=(-44, -44, -10), hd=(0, -6, 0), bw=(3, .3), m3=(1.5,)))),
        (50, plus(half, dict(eye=(-42, -42, -10), off=(3, 1.2, .6), pel=(1.5, -1, 0), m2=(3,), m3=(2.5,), m1=(2,), hd=(0, -3, 0)))),
        (56, plus(H, dict(off=(-3, -1.2, 0), pel=(-1.5, 0, 0), m2=(-.5,)))),
        (62, plus(H, dict(off=(.6, 0, -1), pel=(0, 1, 0)))),
        (67, H), (SB_N, H))
    back = {"fl": (46, 51), "hr": (49, 54), "fr": (52, 57), "hl": (56, 61)}
    for k, (a, b) in back.items():
        e, p = full(k, WIDE[k]), full(k, (-PUSH,))
        C[k] = curve([(0, e), (10, e), (12, e + p * .55), (14.5, e + p * .9), (18, e + p), (a, e + p), ((a + b) / 2, e + p * .45 + full(k, (0, 0, 3, 8, 4))), (b, e), (SB_N, e)])
    C = over(C, shaking(lambda f: 1 - ramp(f, 2, 7) + 1.7 * ramp(f, 12, 18) * (1 - ramp(f, 34, 46)) + ramp(f, 46, 60)))
    return SB_N, C


# ---------------------------------------------------------------- Tackle
REACH = 34
TK = {"crouch": 9, "hold_end": 15, "takeoff": 17, "hit_start": 19, "hit": 21, "land": 22, "hop_back_1": 31, "hop_back_2": 39}
TK_N = 48


def tackle():
    """目をつぶって後ろへためる → 短く跳んで、甲羅の重さごとぶつかる → 目を開けて、二度の小さな跳びで戻る"""
    F = REACH
    tuck = dict(m1=(-3,), m2=(-6,), m3=(-6,), hm=(-3, 0, -.5), eye=(76, 76, 12), bw=(3, -.2))
    hop = lambda x0, x1, up: {k: (x0 * .45 + x1 * .55, 0, up, 8, 6) for k in LEGS}
    at = lambda x: {k: (x,) for k in LEGS}
    sh = lambda f: ramp(f, 7, 9) * (1 - ramp(f, 14, 16)) * math.sin(f * 2 * math.pi / 4)
    C = keys(
        (0, {}),
        (4, dict(off=(1, 0, .6), hd=(0, 5, 0), eye=(-6, -6, 0), neck=(0, 3, 0), m2=(-.5, 0, -.6), m3=(-.5, 0, -.8), **at(0))),
        (10, dict(tuck, off=(-6, 0, -4), pel=(0, -5, 0), hd=(0, 12, 8), **at(0))),
        (14, dict(tuck, off=(-6.8, 0, -4.4), pel=(0, -5.5, 0), hd=(0, 13, 8), **at(0))),
        (16, dict(tuck, off=(0, 0, -2), pel=(0, -3, 0), hd=(0, 12, 8), fl=(0, 0, 0, 8), fr=(0, 0, 0, 8), hl=(0,), hr=(0,))),
        (17.5, dict(fl=(8, 0, 5, 20, 8), fr=(7, 0, 5, 20, 8), hl=(0, 0, 0, 16), hr=(0, 0, 0, 16))),
        (19, dict(tuck, off=(20, 0, 3.4), pel=(0, 2, 0), hd=(0, 13, 9), fl=(24, 0, 6, 4), fr=(23, 0, 6, 4), hl=(10, 0, 4, 26, 10), hr=(9, 0, 4, 26, 10))),
        (21, dict(tuck, off=(F + 1, 0, 0), pel=(0, 9, 0), sh=(0, 3, 0), hd=(0, 14, 9), fl=(F, 1, 1), fr=(F, -1, 1), hl=(F - 9, 0, 3, 16, 6), hr=(F - 10, 0, 3, 16, 6))),
        (22.5, dict(tuck, off=(F - 1.5, 0, -2.6), pel=(0, 5, 0), sh=(0, -4, 0), fl=(F, 1), fr=(F, -1), hl=(F - 3,), hr=(F - 3.5,))),                 # ぶつかった重さで沈む
        (26, dict(m1=(-1,), m2=(-2,), m3=(-2,), hm=(-1,), eye=(50, 50, 8), off=(F - 2, 0, -2), pel=(0, 2, 0), sh=(0, 1, 0), hd=(0, 5, 5), bw=(5, 0), fl=(F, 1), fr=(F, -1), hl=(F - 3,), hr=(F - 3.5,))),
        (29, dict(m1=(0,), m2=(0,), m3=(0,), hm=(0,), eye=(-12, -12, -6), off=(F - 4, 0, -2.6), pel=(0, -1, 0), sh=(0,), hd=(0, -3, 0), bw=(7, .4), jaw=4, fl=(F, 1), fr=(F, -1), hl=(F - 3,), hr=(F - 3.5,))),       # 「あ、当たった」と目を丸くする
        (32, dict(off=(F * .72, 0, 1.6), pel=(0, -3, 0), **hop(F, F * .45, 4.5))),
        (35, dict(off=(F * .42, 0, -2), pel=(0, 1, 0), hd=(0, 2, 0), eye=(0, 0, 0), jaw=3, **at(F * .45))),
        (37, dict(off=(F * .38, 0, -2.2), **at(F * .45))),
        (40, dict(off=(F * .16, 0, 1.4), pel=(0, -2.5, 0), **hop(F * .45, 0, 4))),
        (43, dict(off=(-.6, 0, -1.8), pel=(0, 1, 0), hd=(0, 2, 0), bw=(3, 0), **at(0))),
        (TK_N, {}), add={"off": lambda f: (0, .16 * sh(f), 0), "hd": lambda f: (.8 * sh(f), 0, 0)})
    return TK_N, C


# ---------------------------------------------------------------- Happy
HA_ = {"stretch": 10, "repeat_start": 14, "repeat_end": 46}
HA_N = 62


def happy():
    """首を伸ばして目を細め、前足で小さく足踏みする。双葉がぴょこぴょこはねる"""
    up = dict(off=(.5, 0, .9), pel=(0, -2.5, 0), n1=(0, -4, 0), n2=(0, -5, 2), n3=(0, -4, 3), m1=(1.5, 0, -.3), m2=(3, 0, 0), m3=(3, 0, .4), hd=(-4, 21, 11), eye=(-4, -4, 42), jaw=5, bw=(-5, .6))
    w = lambda f: ramp(f, 8, 14) * (1 - ramp(f, 46, 52))
    s = lambda f, p=0, n=1: sin(n * (f - 14) / 16 - p)
    C = keys(
        (0, {}), (4, dict(off=(-.5, 0, -1.6), pel=(0, 1, 0), neck=3, hd=(0, 2, 2), eye=(20, 20, 24), jaw=3)),
        (11, up), (14, up), (46, up),
        (54, dict(off=(0, 0, -.5), pel=(0, .5, 0), neck=(0, 1, 0), hd=(0, 1, 2), eye=(0, 0, 14), jaw=4)), (HA_N, {}), add={
            "off": lambda f: A((0, 1.1 * s(f, .02), .55 * s(f, .2, 2))) * w(f), "pel": lambda f: A((-3 * s(f, .02), .8 * s(f, .3, 2), 0)) * w(f),
            "hd": lambda f: A((6 * s(f, .08), 2.5 * s(f, .35, 2), 0)) * w(f), "n1": lambda f: A((2.5 * s(f, .05), 0, 0)) * w(f),
            "t1": lambda f: A((0, 0, 22 * s(f, .1, 2))) * w(f), "t2": lambda f: A((0, 0, 16 * s(f, .25, 2))) * w(f),
            "leaf": lambda f: A((6 * s(f, .1, 2), 0, 26 * s(f, .45, 2))) * w(f)})

    def stamp(at, hi):
        return lambda f: A((0, 0, hi * max((smooth(1 - abs(f - a) / 4) for a in at)), 0, 0, 0)) + A((0, 0, 0, 5 * max((smooth(1 - abs(f - a) / 4) for a in at)), 0, 0))
    C["fl"], C["fr"] = stamp((18, 34), 3.6), stamp((26, 42), 3.6)
    C["hr"], C["hl"] = stamp((18, 34), 1.6), stamp((26, 42), 1.6)
    return HA_N, C


# ---------------------------------------------------------------- Sad
SD = {"inhale": 14, "sigh": 24, "sigh_end": 44, "hold": 64}
SD_N = 66
SADP = dict(off=(-1.5, 0, -2.2), pel=(0, 1.5, 0), n1=(0, 3, 0), n2=(0, 3, 2), n3=(0, 2, 3), m1=(0, 0, -.4), m2=(.6, 0, -.8), m3=(.6, 0, -.8), hd=(-5, 11, 8), jaw=1, eye=(34, 34, 4), bw=(13, -.25), t1=(0, 12, -4), t2=(0, 8, 0),
            leaf=(6, 0, -26))


def sad():
    """うつむきかけて、大きく息を吸う → ため息といっしょに首、眉、双葉が下がる → そのまま動かない"""
    C = keys(
        (0, {}),
        (8, dict(hd=(0, 8, 2), neck=3, eye=(24, 24, 4), bw=(8, 0), leaf=(0,), jaw=0, off=(0,))),
        (20, dict(off=(-.5, 0, .9), pel=(0, -1.5, 0), neck=(0, -3, 0), hd=(0, 4, 2), eye=(34, 34, 6), bw=(11, .2), sh=(0, -1.5, 0), leaf=(-2, 0, 2), jaw=1)),
        (24, dict(off=(-.5, 0, .9), pel=(0, -1.5, 0), neck=(0, -3, 0), hd=(0, 4, 2), eye=(50, 50, 8), bw=(12, .2), sh=(0, -1.5, 0), leaf=(-2, 0, 2), jaw=3)),
        (34, plus(SADP, dict(off=(.3, 0, .6), hd=(0, -6, 0), neck=-4, jaw=7, eye=(24, 24, 6)))),                     # はく間は口が少し開く
        (44, plus(SADP, dict(off=(0, 0, -.4), hd=(0, 1.5, 0), neck=.8, jaw=2, eye=(20, 20, 4), leaf=(1, 0, -5)))),
        (54, plus(SADP, dict(off=(0, 0, .1)))), (SD_N, SADP))
    return SD_N, C


# ---------------------------------------------------------------- Bow（深いおじぎ）
BW = {"glance": 18, "glance_end": 38, "down_start": 50, "down": 94, "hold": 110, "up_start": 134, "up": 168}
BW_N = 180
# 下げきった姿。体ごと前へ傾け、首を前へのばす。眉はゆるめる（しょんぼりと違う所）
BOWP = dict(off=(3, 0, -2.4), pel=(0, 11, 0), n1=(0, -1, 1), n2=(0, -1, 3), n3=(0, 0, 4), m1=(2, 0, -.4), m2=(3, 0, -.2), m3=(3, 0, 0), hd=(-4, 10, 10),
            eye=(80, 80, 12), bw=(-3, .3), jaw=0, t1=(0, 4, -6), leaf=(32, 0, 4))


def bow():
    """ユウをちらっと見上げる → まねるように、前足を曲げて体ごと前へ傾け、頭を地面の近くまで下げて目を閉じる → そっと上げる"""
    look_ = dict(off=(-.4, 0, .2), pel=(0, -1, 0), neck=(0, 0, 5), m2=(1, 0, -.5), m3=(1, 0, -.6), hd=(-5, -6, 17), eye=(-6, -6, 0), bw=(3, .3), jaw=2)
    flat = dict(off=(0,), pel=0, neck=0, m1=(0,), m2=(.3, 0, -.3), m3=(.3, 0, -.3), hd=(-2, 4, 6), eye=(10, 10, 4), bw=(0, .2), jaw=1, leaf=(0,), t1=0)
    C = keys(
        (0, {}), (7, dict(hd=(0, 2, 2), eye=(6, 6, 0), leaf=(0,), t1=0, m1=(0,))),
        (18, look_), (36, plus(look_, dict(hd=(0, 1, 1)))),
        (50, flat),
        (56, plus(flat, dict(off=(-.6, 0, .5), pel=(0, -1, 0), hd=(0, -1, 0)))),                          # 小さく息を吸ってから
        (76, plus(part(flat, .4), part(BOWP, .62), dict(hd=(0, -1, 0), eye=(6, 6, 0)))),
        (94, BOWP), (134, BOWP),
        (150, plus(part(BOWP, .55), dict(eye=(14, 14, 0), hd=(0, 2, 0)))),
        (168, dict(off=(0, 0, .3), pel=(0, -.5, 0), neck=0, m1=(0,), m2=(.3, 0, -.3), m3=(.3, 0, -.3), hd=(-2, 0, 4), eye=(0, 0, 4), bw=(-1, .2), jaw=2, leaf=(-2,), t1=0)),
        (BW_N, {}))
    w = lambda f: ramp(f, 92, 100) * (1 - ramp(f, 128, 136))
    C = over(C, {"off": lambda f: (0, 0, .18 * w(f) * sin((f - 94) / 40)), "eye": blinks(30), "leaf": lambda f: (1.5 * w(f) * sin((f - 94) / 40), 0, 0)})
    return BW_N, C


# ---------------------------------------------------------------- 節目
FOOT = {"fl": ("front_l", "hand_l"), "fr": ("front_r", "hand_r"), "hl": ("hind_l", "foot_l"), "hr": ("hind_r", "foot_r")}


def events():
    hit = lambda *fs: [{"frame": round(f, 2), "foot": FOOT[k][0], "bone": FOOT[k][1]} for f, k in sorted(fs)]
    W, four = WALK_N, lambda f: [(f, k) for k in LEGS]
    return {
        "fps": FPS, "note": "frame は 0 始まり。足跡の位置は bone の先（tail）の真下。root は動かないので、Walk は speed_cm_s で前へ進める。forward_cm は、その間に体が前へ出ている長さ",
        "flow": {"驚いて隠れる": f"HidePeek を {HP['hold']} コマ目で止めると隠れたまま、{HP['half_out_hold']} コマ目で止めると顔だけ出したまま。続きから再生すると立つ",
                 "かばう": f"Brace → {BR['loop_start']}〜{BR['loop_end']} コマ目をくり返す → 攻撃が来たら ShellBlock（始まりも終わりも、くり返しの始まりと同じ姿）→ またくり返す",
                 "かばい終わる": f"アクターを {FWD}cm 前へ動かすのと同時に、0.3秒かけて Idle へ混ぜる", "落ちこむ": "Sad の最後の姿で止める", "おじぎ": f"Bow を {BW['hold']} コマ目で止めると、頭を下げたまま。続きから再生すると立ち姿に戻る"},
        "Stand": {"frames": 1, "loop": False, "footsteps": []},
        "Idle": {"frames": IDLE_N, "loop": True, "footsteps": [], "events": {"look_left": [30, 52], "shrink": 58, "look_right": [80, 104], "blink": [26, 74, 78, 113]}},
        "Walk": {"frames": W, "loop": True, "speed_cm_s": WALK_CMS, "cm_per_loop": round(WALK_CMS / FPS * W, 2), "footsteps": hit(*((WALK_ON[k] * W, k) for k in LEGS)),
                 "lift": hit(*(((WALK_ON[k] + WALK_DUTY) % 1 * W, k) for k in LEGS))},
        "HidePeek": {"frames": HP_N, "loop": False, "events": HP, "hold_frames": {"hidden": HP["hold"], "half_out": HP["half_out_hold"]}, "belly_on_ground": [9, 91], "footsteps": hit(*four(99))},
        "Brace": {"frames": BR_N, "loop": False, "forward_cm": FWD, "events": BR, "loop_section": {"start": BR["loop_start"], "end": BR["loop_end"], "note": "end の姿は start と同じ。end の前のコマから start へ戻す"},
                  "footsteps": hit(*((b, k) for k, v in STEP.items() for _, b in v))},
        "ShellBlock": {"frames": SB_N, "loop": False, "starts_from": {"action": "Brace", "frame": BR["loop_start"]}, "returns_to": {"action": "Brace", "frame": BR["loop_start"]}, "forward_cm": FWD, "pushed_cm": PUSH, "events": SB,
                       "slide": {"feet": "all", "start": 10, "end": 18}, "impact_bone": "shell", "footsteps": hit((51, "fl"), (54, "hr"), (57, "fr"), (61, "hl"))},
        "Tackle": {"frames": TK_N, "loop": False, "forward_cm": REACH, "events": TK, "impact_bone": "shell", "footsteps": hit((22, "fl"), (22, "fr"), (23, "hl"), (23, "hr"), *four(35), *four(43))},
        "Happy": {"frames": HA_N, "loop": False, "events": HA_, "repeat_section": {"start": HA_["repeat_start"], "end": HA_["repeat_end"], "note": "長く喜ばせるときは、この区間をくり返せる"},
                  "footsteps": hit(*((f, k) for f, k in ((22, "fl"), (38, "fl"), (30, "fr"), (46, "fr"))))},
        "Sad": {"frames": SD_N, "loop": False, "hold_last_frame": True, "events": SD, "footsteps": []},
        "Bow": {"frames": BW_N, "loop": False, "events": BW, "hold_frames": {"bowed": BW["hold"]}, "head_near_ground": [BW["down"], BW["up_start"]], "footsteps": []},
    }


# ---------------------------------------------------------------- 作って書き出す
for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
action("Stand", 1, {})
action("Idle", *idle())
action("Walk", *walk())
action("HidePeek", *hidepeek(), lag=.5)
action("Brace", *brace(), sec=(BR["loop_start"], BR["loop_end"]))
_l = LEAF["Brace"][BR["loop_start"]]
action("ShellBlock", *shellblock(), ends=(_l, _l))
action("Tackle", *tackle(), lag=.5)
action("Happy", *happy())
action("Sad", *sad())
action("Bow", *bow())
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_start, sc.frame_end = 0, IDLE_N
sc.frame_set(0)
bpy.ops.object.select_all(action="SELECT")
os.makedirs(DEST, exist_ok=True)
tmp = os.path.join(DEST, "_new.fbx")
bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"},
                         axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False,
                         bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                         bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
# 元の .blend の絶対パスが FBX に入るので、同じ長さの名前に置きかえる
with open(tmp, "rb") as f:
    data = f.read()
here = bpy.data.filepath.encode()
with open(tmp, "wb") as f:
    f.write(data.replace(here, b"ishigame.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "ishigame.fbx"))
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "ishigame_anim.blend"), copy=True)
with open(os.path.join(DEST, "anim_ishigame_events.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(events(), f, ensure_ascii=False, indent=1)
