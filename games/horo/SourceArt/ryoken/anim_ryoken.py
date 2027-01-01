"""灰の猟犬の動きを作り、ryoken.fbx を書き出す。形、材質、骨は ryoken.blend のものをそのまま使う。

  blender --background ryoken.blend --python anim_ryoken.py [-- 出力先]

動き: Idle, Walk, Pounce, AshSpit, SlipIn / SlipLoop / SlipOut, Crumble（30fps）と、止まった姿の Stand。root は動かさない。
出力: ryoken.fbx、ryoken_anim.blend、anim_ryoken_events.json（節目のコマ）。

座標は (前, 左, 上)。角度は (x, y, z) で、x+ は体の右側が下がる、y+ は前が下がる、z+ は左を向く。
動きの値は、すべて Stand からのずれ。首と尾は、親の骨に対する角度。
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
mesh = bpy.data.objects["SK_Enemy_Ryoken"]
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


# ---------------------------------------------------------------- 時間の線
def pchip(xs, ys):
    """値を通り、行きすぎないなめらかな線"""
    xs, ys = A(xs, float), A(ys, float)
    if len(xs) == 1:
        return lambda t: ys[0]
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
# off: 腰の移動。pel, s1-3, n1-3, hd, cl, cr, t1-5: 骨の角度。hole: (前へ出す cm, 広がり)
# fl, fr, hl, hr: 足。(前, 左, 上, 手首の傾き, 指の傾き, 肘や膝を外へ開く角度)
BONE = {"pel": "pelvis", "s1": "spine_01", "s2": "spine_02", "s3": "spine_03", "n1": "neck_01", "n2": "neck_02", "n3": "neck_03", "hd": "head", "cl": "clavicle_l", "cr": "clavicle_r",
        **{f"t{i}": f"tail_0{i}" for i in range(1, 6)}}
KEY = {b: k for k, b in BONE.items()}
LEGS = {"fl": ("upperarm_l", "lowerarm_l", "hand_l", "fingers_l", -1), "fr": ("upperarm_r", "lowerarm_r", "hand_r", "fingers_r", -1),
        "hl": ("thigh_l", "calf_l", "foot_l", "toes_l", 1), "hr": ("thigh_r", "calf_r", "foot_r", "toes_r", 1)}
SIZE = {"off": 3, "hole": 2, **{k: 3 for k in BONE}, **{k: 6 for k in LEGS}}
GROUP = {"spine": {"s1": .3, "s2": .35, "s3": .35}, "neck": {"n1": .4, "n2": .35, "n3": .25}, "tail": {"t1": .36, "t2": .26, "t3": .18, "t4": .1, "t5": .1}}
LAG = {"n1": .3, "n2": .7, "n3": 1.1, "hd": 1.4, **{f"t{i}": .9 * i for i in range(1, 6)}}

# build_ryoken.py の Stand と同じ値
STAND = {"off": (0, 2.5, -4), "pel": (0, -2, 0), "s1": (0, 1, 0), "s2": (1, 2, 0), "s3": (2, 1, 0), "n1": (0, 6, 2), "n2": (0, 6, 5), "n3": (0, 0, 6), "hd": (3, -11, 8),
         "cr": (0, -14, 0), "cl": (0, 2, 0), "t1": (0, -6, 3), "t2": (0, 4, 5), "t3": (0, 2, 6), "t4": (0, 0, 8), "t5": (0, 0, 10)}
_FEET = {"fl": ((25, 20), (31, 5), 0), "fr": ((52, 24), (60, 12.5), 24), "hl": ((-74, 29), (-66, 5), 0), "hr": ((-52, 30), (-45, 5), 0)}


def full(k, v):
    """1つの数は y の角度とみなす。足りない数は 0"""
    v = (0, v, 0) if np.isscalar(v) and k in BONE else np.atleast_1d(v)
    return A(tuple(v) + (0,) * (SIZE[k] - len(v)), float)


def keys(*ks, loop=0, add=None):
    """(コマ, {名前: ずれ}) の列 → 名前ごとの線。最初と最後に書かなかった名前は 0"""
    C = {}
    ks = [(f, dict(d)) for f, d in ks]
    for f, d in ks:
        for g, w in GROUP.items():
            if g in d:
                v = d.pop(g)
                v = A((0, v, 0) if np.isscalar(v) else v, float)
                for b, x in w.items():
                    d[b] = v * x + (full(b, d[b]) if b in d else 0)
    names = {n for _, d in ks for n in d}
    for n in names:
        pts = [(f, full(n, d[n])) for f, d in ks if n in d]
        if not loop:
            for f in (ks[0][0], ks[-1][0]):
                if f not in [p[0] for p in pts]:
                    pts.append((f, np.zeros(SIZE[n])))
        C[n] = curve(sorted(pts, key=lambda p: p[0]), loop)
    for n, fn in (add or {}).items():
        g = C.get(n)
        C[n] = (lambda t, fn=fn, g=g, n=n: full(n, fn(t)) + (g(t) if g else 0))
    return C


def at(C, f):
    """その時刻の値（つなぎ目の姿に使う）"""
    return {n: g(f) for n, g in C.items()}


def lead(C, f, n=8):
    """前の動きの終わりぎわを、次の動きの始まる前に置く。つなぎ目で勢いが切れない"""
    return [(i - n, at(C, f + i - n)) for i in range(n + 1)]


# ---------------------------------------------------------------- 骨を解く
ang = lambda x, z: math.atan2(z, x)
_nm = {g.index: g.name for g in mesh.vertex_groups}
PAW, BODY = {}, {}
for _v in mesh.data.vertices:
    _g = max(_v.groups, key=lambda g: g.weight)
    BODY.setdefault(_nm[_g.group], []).append(Q3T @ _v.co - HEAD[_nm[_g.group]])
    if _nm[_g.group].split("_")[0] in ("hand", "fingers", "foot", "toes"):
        PAW.setdefault(_nm[_g.group], []).append(Q3T @ _v.co - HEAD[_nm[_g.group]])
PAW, BODY = ({k: A(v) for k, v in d.items()} for d in (PAW, BODY))
F0, LOW0, MISS = {}, {}, {}


def leg(k, S, v, first=False):
    """足の付け根を地面の座標で決め、そこから手首（かかと）、肘（膝）を解く。まず真横の面で解き、左右へは肩を軸に倒す"""
    up, lo, en, fi, bend = LEGS[k]
    a, b, c, e = HEAD[up], HEAD[lo], HEAD[en], TIP[en]
    bx, by, bz, pitch, tilt, splay = v
    rest = ang(e.x - c.x, e.z - c.z)
    foot, toe = RY(math.radians(pitch)), RY(math.radians(tilt))
    lat = c.y - a.y                                     # 肩から見た手首の、もとの左右のずれ
    wy = S.y + lat if first else by - (e.y - c.y)
    W = Vector((bx, by, bz)) - foot @ (e - c)
    low = min((PAW[en] @ A(foot[2])).min(), (foot @ (HEAD[fi] - c)).z + (PAW[fi] @ A(toe[2])).min())
    if first:
        LOW0[k] = min(-.1, W.z + low)
    W.z += max(0, LOW0[k] - W.z - low)                  # 足の裏を床に入れない
    d = Vector((W.x - S.x, wy - S.y, W.z - S.z))
    l1, l2 = math.hypot(b.x - a.x, b.z - a.z), math.hypot(c.x - b.x, c.z - b.z)
    phi = math.atan2(d.z, d.y) - math.atan2(-math.sqrt(max(d.y ** 2 + d.z ** 2 - lat ** 2, 1)), lat)
    dz = -math.sqrt(max(d.y ** 2 + d.z ** 2 - lat ** 2, 1))
    L = math.hypot(d.x, dz)
    D = min(max(L, abs(l1 - l2) + .5), (l1 + l2) * .999)
    if abs(L - D) > .3:
        MISS.setdefault(k, []).append(round(L - D, 1))
    th = ang(d.x, dz) + bend * math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1))
    K = A((l1 * math.cos(th), l1 * math.sin(th)))
    w = A((d.x, dz)) / L * D
    M = RX(phi)
    if splay:
        M = Matrix.Rotation(math.radians(splay), 3, Vector(d).normalized()) @ M
    return {up: M @ RY(ang(b.x - a.x, b.z - a.z) - th), lo: M @ RY(ang(c.x - b.x, c.z - b.z) - ang(*(w - K))), en: foot, fi: toe}


def solve(C, f, lag=1.0, feet=None):
    """C: 名前 → 時間の線（Stand からのずれ）。体の先へ行くほど遅れた時刻の値を使う"""
    c = lambda n: C[n](f - LAG.get(n, 0) * lag) if n in C else np.zeros(SIZE[n])
    D, P, move, scale = {}, {}, {}, {}
    for b in ORDER:
        p = PAR[b]
        if p is None:
            D[b], P[b] = I3, HEAD[b].copy()
            continue
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p])
        if b in KEY:
            k = KEY[b]
            D[b] = D[p] @ RD(*(A(STAND[k]) + c(k)))
            if k == "pel":
                move[b] = Vector(A(STAND["off"]) + c("off"))
                P[b] = P[b] + move[b]
        elif b == "hole":
            h = c("hole")
            D[b] = D[p]
            move[b] = (TIP[b] - HEAD[b]).normalized() * h[0]
            scale[b] = 1 + h[1]
        elif b not in D:
            k = next(k for k, l in LEGS.items() if l[0] == b)
            D.update(leg(k, P[b], F0[k] + c(k)) if feet is None else leg(k, P[b], feet[k], True))
            if feet is not None:
                F0[k] = A((*feet[k][:1], P[b].y + TIP[LEGS[k][2]].y - HEAD[b].y, *feet[k][2:]))
    return D, P, move, scale


_f = {}
for k, (w, b, tr) in _FEET.items():                       # 手首と指の付け根の位置から、足の付け根の位置と傾きへ
    c, e = HEAD[LEGS[k][2]], TIP[LEGS[k][2]]
    r = ang(e.x - c.x, e.z - c.z) - ang(b[0] - w[0], b[1] - w[1])
    v = RY(r) @ (e - c)
    _f[k] = (w[0] + v.x, 0, w[1] + v.z, math.degrees(r), tr, 0)
solve({}, 0, feet=_f)


def action(name, n, C, loop, lag=1.0, ends=False):
    """ends: 終わりの姿を決めた姿にぴたりと合わせるため、最後に遅れをなくす"""
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    MISS.clear()
    last, rows = {}, []
    for f in range(n + 1):
        rows.append(solve(C, f % n if loop else f, lag * (1 - smooth((f - n + 14) / 14)) if ends else lag))
    for b in ORDER:
        pb, r, p = rig.pose.bones[b], Q3T @ REST[b], PAR[b]
        pb.rotation_mode = "QUATERNION"
        for f, (D, _, move, scale) in enumerate(rows):
            q = (r.transposed() @ (D[p].transposed() if p else I3) @ D[b] @ r).to_quaternion()
            if b in last and last[b].dot(q) < 0:
                q.negate()
            last[b] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f, group=b)
            if b in move or f == 0:
                pb.location = r.transposed() @ move[b] if b in move else (0, 0, 0)
                pb.keyframe_insert("location", frame=f, group=b)
            if b in scale or f == 0:
                s = scale.get(b, 1)
                pb.scale = (s, s, s)
                pb.keyframe_insert("scale", frame=f, group=b)
    act.use_frame_range = True
    act.frame_start, act.frame_end, act.use_cyclic = 0, n, loop
    print("ACTION", name, n, "frames; foot out of reach (cm):", dict(MISS))


def lie(C, n, chans, parts, lag, sign=-1, drop=None):
    """床に入るコマだけ、付け根の骨を起こして、頭や尾を床の上に寝かせる。drop: 力が抜けて床まで垂れる度合い"""
    for k, bones in zip(chans, parts):
        up = 1.2 if k == "t2" else 0                     # 次の節が床につかえないよう、2つめの節の先は少し浮かせる
        g, add = C.get(k) or (lambda f: np.zeros(3)), []
        for f in range(n + 1):
            lg = lag * (1 - smooth((f - n + 14) / 14))
            t = f - LAG[k] * lg

            def low(a):
                D, P, _, _ = solve({**C, k: lambda _f: g(t) + A((0, a, 0))}, f, lg)
                return min(P[b].z + (BODY[b] @ A(D[b][2])).min() for b in bones) - up
            a, w = 0, drop(f) if drop and k != chans[0] else 0
            if low(0) < 0 or w:
                lo, hi = (0, 60) if low(0) < 0 else (-90, 0)
                for _ in range(12):
                    a = (lo + hi) / 2
                    lo, hi = (a, hi) if low(sign * a) < 0 else (lo, a)
                a = hi if hi > 0 else hi * w
            add.append((t, A((0., sign * a, 0.))))
        h = pchip(*zip(*add))
        C[k] = lambda f, g=g, h=h: g(f) + h(f)


# ---------------------------------------------------------------- Idle
IDLE_N = 114


def idle():
    """止まる → 左へ首をかしげる → 低くかぐ → 急に右を向いて、ぴたりと止まる → 戻る"""
    N = IDLE_N
    live = curve([(0, A([1.])), (34, A([1.])), (46, A([0.])), (70, A([0.])), (80, A([1.]))], N)          # 息。右を向いて止まる間は、息も止まる
    br = lambda f: sin(4 * f / N + .1) * live(f)[0]
    tw = lambda f, *at: sum(math.exp(-((f - a) / 1.1) ** 2) for a in at)                                  # 小さな引きつり
    C = keys(
        (0, dict(neck=(0, 0, 0), hd=(0, 0, 0), off=(0, 0, 0), pel=(0, 0, 0), spine=(0, 0, 0))),
        (8, dict(neck=(0, 0, 0), hd=(0, 0, 0), off=(0, 0, 0), pel=(0, 0, 0), spine=(0, 0, 0))),
        (13, dict(neck=(0, -4, 14), hd=(20, 0, 10), spine=(0, 0, 3))),
        (26, dict(neck=(0, -3, 15), hd=(22, 0, 11), spine=(0, 0, 3), off=(0, 1, -.5))),
        (31, dict(neck=(0, 10, 12), hd=(8, 6, 6), spine=(0, 2, 2), off=(1, 1, -1.5), pel=(0, 1, 0))),
        (40, dict(neck=(0, 11, 4), hd=(4, 7, 0), spine=(0, 2, 0), off=(1.5, 1, -1.5), pel=(0, 1, 0))),
        (45, dict(neck=(0, -8, -28), hd=(-16, -2, -24), spine=(0, -1, -5), off=(-1, 1.5, 0), pel=(0, -1, 0))),
        (70, dict(neck=(0, -8, -28), hd=(-16, -2, -24), spine=(0, -1, -5), off=(-1, 1.5, 0), pel=(0, -1, 0))),
        (74, dict(neck=(0, -7, -27), hd=(-26, -1, -22), spine=(0, -1, -5), off=(-1, 1.5, 0), pel=(0, -1, 0))),
        (88, dict(neck=(0, -5, -25), hd=(-25, 0, -20), spine=(0, 0, -4), off=(-.5, 2, -.5), pel=(0, 0, 0))),
        (98, dict(neck=(0, 4, -4), hd=(-4, 4, -4), spine=(0, 1, 0), off=(0, 1, -1), pel=(0, 0, 0))),
        (108, dict(neck=(0, 0, 0), hd=(0, 0, 0), off=(0, 0, 0), pel=(0, 0, 0), spine=(0, 0, 0))),
        loop=N)
    C2 = keys((0, dict(fr=(0,), cr=0)), (79, dict(fr=(0,), cr=0)), (83, dict(fr=(-5, 0, 7, 14, 16), cr=5)), (90, dict(fr=(-5.5, 0, 7.5, 16, 18), cr=5)), (95, dict(fr=(0,), cr=0)), loop=N)      # 痛む足を浮かせて、そっと置き直す
    C.update(C2)
    base = dict(C)
    plus = lambda n, fn: (lambda f: base[n](f) + full(n, fn(f))) if n in base else (lambda f: full(n, fn(f)))
    C["off"] = plus("off", lambda f: (0, 0, .7 * br(f)))
    C["s2"] = plus("s2", lambda f: -1.0 * br(f))
    C["s3"] = plus("s3", lambda f: -1.3 * br(f))
    C["n1"] = plus("n1", lambda f: 1.6 * br(f))
    C["hd"] = plus("hd", lambda f: (5 * tw(f, 19) - 6 * tw(f, 84), 2.5 * (tw(f, 33) + tw(f, 36.5) + tw(f, 40)), 4 * tw(f, 19, 23)))
    C["hole"] = lambda f: A((.5 * (tw(f, 33) + tw(f, 36.5) + tw(f, 40)), .03 * br(f) + .10 * (tw(f, 33) + tw(f, 36.5) + tw(f, 40))))      # かぐたびに、穴のふちが動く
    for i in range(1, 6):
        C[f"t{i}"] = lambda f, i=i: A((0, 1.2 * sin(2 * f / N - .07 * i), (2 + 1.1 * i) * sin(f / N - .05 * i) * (.25 + .75 * live(f)[0])))
    return N, C, True


# ---------------------------------------------------------------- Walk
WALK_N, WALK_CMS = 28, 90
WALK_ON = {"fl": .03, "fr": .74, "hl": .78, "hr": .29}         # 足が着く時刻（1周を1とする）
WALK_DUTY = {"fl": .72, "fr": .26, "hl": .66, "hr": .66}       # 着いている長さ。右の前足は、着いてもすぐ離す
WALK_MID = {"fl": 41, "fr": 52, "hl": -56, "hr": -56}          # 着いている間のまん中（足の付け根の前後の位置）


def walk():
    N, adv = WALK_N, WALK_CMS / FPS * WALK_N

    def step(k):
        du, st = WALK_DUTY[k], adv * WALK_DUTY[k]
        x0, z0 = WALK_MID[k] - F0[k][0], TIP[LEGS[k][2]].z - F0[k][2]
        h, lame = k[0] == "h", k == "fr"
        s = 1 if k[1] == "l" else -1
        z = 0 if lame else z0
        if lame:                                           # 離れたあと、つま先を床にこすって引きずり、急に前へ出す
            sw = curve([(0, A((-st / 2, 0, 0, 2, 2))), (.22, A((-st / 2 - 12, .0, .3, 20, 30))), (.44, A((-st / 2 - 20, -.4, .6, 32, 40))), (.60, A((-st / 2 - 12, 7, 0, 38, 46))), (.84, A((st / 2 + 3, 5, 0, -6, 2))), (1, A((st / 2, 0, 0, 0, 0)))])
        else:
            a, hi = (44, 11) if h else (48, 15)
            sw = curve([(0, A((-st / 2, 0, 0, a * .8, 0))), (.22, A((-st / 2 + 3, hi * .8, 0, a * 1.25, 48))), (.55, A((st * .12, hi, 0, a * .6, 34))), (.84, A((st / 2 + 2, hi * .32, 0, -8, -8))), (1, A((st / 2, 0, 0, 0, 0)))])

        def g(f):
            u = (f / N - WALK_ON[k]) % 1
            if u < du:
                q = u / du
                p = 0 if lame else .8 * (44 if h else 48) * smooth((q - .66) / .34)
                return A((x0 + st * (.5 - q), -s * 2, z, p - (F0[k][3] if not lame else 0), -F0[k][4] if not lame else 0, 0))
            x, up, _, p, t = sw((u - du) / (1 - du))
            return A((x0 + x, -s * 2, z + up, p - (F0[k][3] if not lame else 0), t - (F0[k][4] if not lame else 0), 0))
        return g
    k = lambda u, **d: (u * N, d)
    C = keys(
        # 右の前足に乗る間（.74〜1）は胸と頭を跳ね上げて重さを逃がし、左の前足が着くと一気に沈む
        k(.02, off=(0, 1, 1.5), pel=(1, -3, 1), spine=(0, -3, 0), neck=(0, -9, 0), hd=(3, 2, 0)),
        k(.15, off=(1, 4, -4), pel=(-4, 4, -2), spine=(-3, 5, 2), neck=(0, 9, 3), hd=(-3, -2, -2)),
        k(.32, off=(0, 5, -3), pel=(-5, 2, -4), spine=(-3, 2, 3), neck=(0, 4, 2), hd=(-3, -2, 0)),
        k(.62, off=(0, 3, -1.5), pel=(-1, 1, 0), spine=(-2, 1, 0), neck=(0, 2, -2), hd=(0, -1, 0)),
        k(.76, off=(0, 1, -2), pel=(3, 0, 3), spine=(1, 1, -2), neck=(0, 3, -2), hd=(2, -2, 0)),
        k(.88, off=(-1, 0, 1.5), pel=(3, -4, 3), spine=(1, -4, -2), neck=(0, -11, 0), hd=(4, 3, 0)), loop=N,
        add={"cl": lambda f: (0, 9 * sin(f / N - .78), 0), "cr": lambda f: (0, 4 * sin(f / N - .45), 0)})
    C.update({b: step(b) for b in LEGS})
    for i in range(1, 6):
        C[f"t{i}"] = lambda f, i=i: A((0, 2.5 * sin(f / N - .06 * i + .1), (3 + 1.2 * i) * sin(f / N - .07 * i + .2)))
    return N, C, True


# ---------------------------------------------------------------- Pounce
FWD = 120                                                 # 飛びかかる長さ
PO = {"crouch": 6, "hold_end": 17, "takeoff": 21, "hit_start": 23, "hit_end": 27, "land_front": 27, "land_hind": 29, "hop_back": 36, "land_back": 42}
PO_N = 48
ALL = lambda **kw: {k: kw[k[0]] for k in LEGS}


def pounce():
    """頭を床近くまで下げ、腰を上げて止まる → 左の前足で着く（右はかばって浮かせる）→ 後ろへ跳んで戻る"""
    F = FWD
    shake = lambda f: smooth((f - 7) / 3) * (1 - smooth((f - 16) / 2)) * math.sin(f * 2.6)               # 止まっている間の、細かい震え
    C = keys(
        (0, {}),
        (6, dict(off=(-7, 1, 4), pel=14, spine=4, neck=-7, hd=-8, tail=30, hole=(0, .03), fr=(-6, 0, 0), cr=-4)),
        (9, dict(off=(-9, 1, 4), pel=17, spine=5, neck=-8, hd=-11, tail=42, hole=(0, .06), fr=(-6, 0, 0), cr=-4)),
        (16, dict(off=(-10, 1, 4), pel=17.5, spine=5, neck=-7, hd=-12, tail=44, hole=(0, .10), fl=(0,), fr=(-6, 0, 0), cr=-4, hl=(0,), hr=(0,))),
        (19, dict(off=(-17, 1, -9), pel=4, spine=8, neck=-4, hd=-8, tail=20, fl=(0, 0, 0, 20), fr=(-4, 0, 4, 20, 10), hl=(0,), hr=(0,))),
        (21, dict(off=(12, 0, 3), pel=-13, spine=-4, neck=6, hd=4, tail=-6, fl=(34, 0, 28, 40, 40), fr=(4, 0, 28, 56, 40), hl=(0, 0, 0, 34), hr=(0, 0, 0, 40), cl=-10, cr=-8)),
        (23, dict(off=(56, 0, 17), pel=-11, spine=-5, neck=12, hd=2, tail=14, hole=(.3, .12), fl=(104, 0, 44, -24, -20), fr=(44, 0, 34, 56, 40), hl=(22, 0, 12, 60, 40), hr=(8, 0, 14, 66, 40), cl=-20, cr=-16)),
        (25, dict(off=(96, 0, 14), pel=-1, spine=-3, neck=9, hd=-4, tail=34, hole=(.3, .12), fl=(F + 22, 0, 26, -22, -20), fr=(F - 22, 0, 26, 50, 36), hl=(66, 0, 20, 50, 40), hr=(56, 0, 22, 56, 40), cl=-22, cr=-14)),
        (27, dict(off=(F - 2, 1, 1), pel=9, spine=1, neck=-4, hd=-6, tail=36, hole=(0, .10), fl=(F + 12,), fr=(F - 12, 0, 15, 34, 20), hl=(F - 20, 0, 12, 20, 10), hr=(F - 26, 0, 14, 24, 10), cl=-12, cr=-8)),
        (29, dict(off=(F + 4, 3, -10), pel=10, spine=5, neck=-8, hd=-4, tail=20, hole=(0, 0), fl=(F + 12,), fr=(F - 10, 0, 11, 24, 10), hl=(F - 4,), hr=(F - 8,), cl=-4, cr=-2)),
        (31, dict(off=(F + 4, 4, -12), pel=7, spine=6, neck=-4, hd=-2, tail=-4, fr=(F - 14, 0, 13, 34, 20), cl=0, cr=0)),
        (34, dict(off=(F - 2, 3, -8), pel=2, spine=3, neck=2, hd=0, tail=-6, fl=(F + 12,), fr=(F - 12, 0, 12, 30, 18), hl=(F - 4,), hr=(F - 8,))),
        (36, dict(off=(F - 18, 1, -5), pel=-4, spine=2, neck=-6, hd=4, tail=10, fl=(F + 9, 0, 3, 36, 10), fr=(F - 26, 0, 14, 30, 20), hl=(F - 4, 0, 0, 10), hr=(F - 8, 0, 0, 10))),
        (39, dict(off=(44, 0, 9), pel=-3, spine=0, neck=-6, hd=3, tail=22, fl=(54, 0, 14, 30, 30), fr=(40, 0, 20, 30, 20), hl=(46, 0, 12, 14, 10), hr=(38, 0, 13, 14, 10))),
        (42, dict(off=(-3, 1, -3), pel=2, spine=3, neck=3, hd=-2, tail=8, fl=(0, 0, 4, 4), fr=(-8, 0, 10, 14, 8), hl=(0,), hr=(0,))),
        (43, dict(off=(-4, 2, -6), pel=3, spine=4, neck=4, hd=-2, tail=-4, fl=(0,), fr=(-6, 0, 7, 10, 6), hl=(0,), hr=(0,))),
        (45, dict(off=(-2, 1, -4), fr=(-1, 0, 1, 2, 2), fl=(0,))),
        (46, dict(fr=(0,))),
        (PO_N, {}), add={"off": lambda f: (0, .35 * shake(f), .25 * shake(f)), "hd": lambda f: (1.5 * shake(f), 0, 0)})
    return PO_N, C, False


# ---------------------------------------------------------------- AshSpit
AS = {"gather_start": 10, "gather_full": 26, "spit": 30, "spit_end": 37, "cough": 43}
AS_N = 60


def ashspit():
    """首を引き、体を後ろへためる。穴のふちを吸いこむように縮め、三度ふくらませてから、突き出して飛ばす"""
    gulp = lambda f: sum(math.exp(-((f - a) / 1.5) ** 2) * w for a, w in ((13, .6), (18, .8), (23, 1)))
    shake = lambda f: smooth((f - 12) / 10) * (1 - smooth((f - 26) / 2)) * math.sin(f * 2.4)
    C = keys(
        (0, {}),
        (4, dict(off=(3, 0, -2), neck=7, hd=3, pel=2)),
        (11, dict(off=(-15, 1, -6), pel=-4, spine=7, neck=(0, -30, -6), hd=(0, 16, -6), tail=14, hole=(-3, -.12), fr=(-10, 0, 9, 14, 10), cr=6)),
        (26, dict(off=(-23, 1, -9), pel=-5, spine=10, neck=(0, -38, -9), hd=(0, 22, -9), tail=26, hole=(-4, -.16), fl=(0,), fr=(-12, 0, 11, 20, 14), cr=8, hl=(0,), hr=(0,))),
        (28, dict(off=(-21, 1, -9), pel=-4, spine=9, neck=(0, -33, -12), hd=(0, 18, -11), tail=28, hole=(-2, -.05), fr=(-8, 0, 10, 14, 8))),
        (30, dict(off=(17, 1, -4), pel=3, spine=-4, neck=(0, 8, -13), hd=(0, -28, -12), tail=-10, hole=(1, .15), fl=(0,), fr=(6, 0, 1, 0, 0), cr=-4, hl=(0, 0, 0, 12), hr=(0, 0, 0, 14))),
        (32, dict(off=(20, 1, -6), pel=4, spine=-3, neck=(0, 11, -12), hd=(0, -30, -10), tail=-16, hole=(1, .13), fl=(0,), fr=(6,), cr=-4, hl=(0, 0, 0, 14), hr=(0, 0, 0, 16))),
        (37, dict(off=(9, 1, -6), pel=3, spine=2, neck=(0, 9, -9), hd=(0, -18, -6), tail=0, hole=(.5, .06), fr=(6,), hl=(0, 0, 0, 4), hr=(0, 0, 0, 5))),
        (41, dict(off=(0, 1, -4), pel=1, spine=5, neck=(0, -3, -4), hd=(0, 8, -2), tail=6, hole=(-1, -.04), fl=(0,), fr=(6,), hl=(0,), hr=(0,))),
        (43, dict(off=(5, 1, -6), pel=3, spine=2, neck=(0, 9, -2), hd=(0, 0, 0), tail=-4, hole=(.5, .08), fr=(6,))),           # ひとつ、むせる
        (48, dict(off=(0, 1, -3), pel=1, spine=2, neck=(0, 3, 0), hd=(0, 2, 0), tail=2, hole=(0, 0), fr=(6,))),
        (51, dict(fr=(3, 0, 4, 6, 4))), (54, dict(fr=(0,))),
        (AS_N, {}), add={"hole": lambda f: (1.2 * gulp(f), .14 * gulp(f)), "n2": lambda f: (0, -4 * gulp(f), 0), "s3": lambda f: -2 * gulp(f), "hd": lambda f: (1.6 * shake(f), 2 * gulp(f), 0), "off": lambda f: (0, 0, .3 * shake(f))})
    return AS_N, C, False


# ---------------------------------------------------------------- Slip（隙）
S = FWD + 4
# 胸が落ち、右の前足が前の外へ流れた姿。頭は左へよけるので、割れ目が正面から右横まで見える
DOWN = dict(off=(S, 3, -16), pel=(6, 17, 0), spine=(8, 6, 0), neck=(-6, -20, 16), hd=(-10, -12, 8), tail=-14, cl=-6, cr=-16, hole=(0, 0),
            fl=(S + 12, 8, 0, 0, 0, 14), fr=(S + 36, -15, -14, -34, -20, 0), hl=(FWD - 4, 3), hr=(FWD - 8, -4))
SL_N = 38


def mix(d, **kw):
    """元の姿に、足し引きした姿"""
    o = dict(d)
    for k, v in kw.items():
        n = 3 if k in GROUP else SIZE[k]
        fu = lambda x: (A((0, x, 0), float) if np.isscalar(x) and (k in GROUP or k in BONE) else A(tuple(np.atleast_1d(x)) + (0,) * (n - len(np.atleast_1d(x))), float))
        o[k] = tuple(fu(o.get(k, 0)) + fu(v))
    return o


def sliploop():
    """左の前足で体を押し上げる → 右が踏めずにすべって落ちる。2度目は小さい"""
    D = DOWN
    C = keys(
        (0, D),
        (4, mix(D, off=(-2, 1, -1), fr=(-4, 2, 2, 10), neck=3)),
        (8, mix(D, off=(-5, 3, 4), pel=(-4, -5, 0), spine=(-4, -3, 0), neck=-6, hd=4, fr=(-17, 6, 1, 20), tail=8)),
        (11, mix(D, off=(-5, 3, 5), pel=(-4, -6, 0), spine=(-4, -3, 0), neck=-7, hd=5, fr=(-18, 6, 0, 22), tail=10)),
        (14, mix(D, off=(1, 0, -1), pel=(1, 1, 0), spine=(2, 1, 0), neck=6, hd=-4, fr=(2, -2, 0, -2), tail=-8)),
        (16, mix(D, off=(0, 0, -2), neck=(0, 2, -6), hd=-2, fr=(2, -2, 0, -2), tail=-4)),
        (20, mix(D, off=(-1, 1, 0), neck=(0, 0, -8), hd=(6, 0, -6), fr=(-4, 1, 2, 8))),
        (24, mix(D, off=(-3, 2, 2), pel=(-2, -3, 0), spine=(-2, -2, 0), neck=(0, -3, -4), fr=(-11, 4, 0, 16), tail=6)),
        (27, mix(D, off=(0, 0, -1.5), pel=(1, 1, 0), spine=(1, 1, 0), neck=4, hd=-3, fr=(1, -1, 0, 0), tail=-4)),
        (32, mix(D, off=(0, 0, -.5), neck=1)),
        loop=SL_N)
    return SL_N, C, True


SI = {"step": 3, "slip": 4, "chest_down": 10}
SI_N = 22


def slipin(po, lo):
    """Pounce の、前足が着くコマから始まる。浮かせていた右の前足を思わず着き、踏んだ先が流れる"""
    D = DOWN
    C = keys(*lead(po, PO["land_front"]),
             (2, dict(off=(S - 1, 0, -4), pel=(4, 9, 0), spine=3, neck=-5, hd=-5, tail=24, hl=(FWD - 4, 3), hr=(FWD - 8, -4), fl=(FWD + 12,), cl=-8, cr=-14)),
             (3, dict(fr=(FWD + 12, -3, -6, 0, 0))),
             (4, dict(fr=(FWD + 15, -4, -8, -4, -4), off=(S, -1, -6), pel=(6, 10, -2), spine=(4, 4, 0), neck=(0, -12, 4), hd=-4)),
             (8, mix(D, fr=(3, -2), off=(2, -4, -1), pel=(3, 0, 0), spine=(3, 0, 0), neck=(0, -10, 2), hd=4, tail=40, fl=(-12 + 12, 0, 0))),
             (10, mix(D, fr=(4, -3, 0, -3), off=(3, -3, -3), pel=(2, 2, 0), spine=(2, 2, 0), neck=(0, 10, 0), hd=-6, tail=20)),
             (13, mix(D, off=(1, -1, 1), pel=(0, -1, 0), spine=(0, -1, 0), neck=-4, hd=3, fr=(3, -2, 0, 0), tail=-4)),
             (17, mix(D, off=(0, 0, -1), neck=3, fr=(1, -1), tail=4)),
             (SI_N, at(lo, 0)))
    C["fl"] = curve([(f, v) for f, v in zip(range(-8, 1), (po["fl"](PO["land_front"] + i) for i in range(-8, 1)))] + [(5, A((FWD + 12., 0, 0, 0, 0, 0))), (7, A((S + 11., 5, 4, 10, 10, 8))), (9, full("fl", DOWN["fl"])), (SI_N, full("fl", DOWN["fl"]))])
    lie(C, SI_N, ["n1"], [("neck_03", "head", "hole")], .6)
    return SI_N, C, False


SO = {"push": 6, "stand": 13, "hop_back": 21, "land_back": 28}
SO_N = 36


def slipout(lo):
    """右を引き寄せ、左の前足だけで押し上げる → 右を浮かせて身ぶるい → 後ろへ跳んで戻る"""
    D, F = DOWN, FWD
    lead_ = lead(lo, SL_N)
    wob = lambda f: smooth((f - 11) / 2) * (1 - smooth((f - 19) / 3)) * math.sin(f * 2.1)                # 身ぶるい
    C = keys(*lead_,
             (4, mix(D, off=(-4, 2, -2), pel=(-1, 1, 0), neck=6, hd=-2, fr=(-14, 5, 2, 16))),
             (8, mix(D, off=(-7, 2, 6), pel=(-5, -9, 0), spine=(-6, -5, 0), neck=(4, -2, -6), hd=(6, 6, -4), fr=(-34, 12, 9, 40, 20), tail=14, fl=(0, 0, 0, 0, 0, -8))),
             (12, dict(off=(F - 2, 4, -5), pel=(-4, 0, 0), spine=(-2, 1, 0), neck=(0, -6, 4), hd=(0, 2, 0), tail=8, fl=(S + 12, 8), fr=(F - 10, 0, 14, 34, 20), cl=0, cr=0, hl=(F - 4, 3), hr=(F - 8, -4))),
             (18, dict(off=(F - 5, 4, -8), pel=(-3, 1, 0), spine=(-2, 3, 0), neck=(0, 4, 0), hd=(0, 0, 0), tail=-4, fl=(S + 12, 8), fr=(F - 12, 0, 13, 32, 20), hl=(F - 4, 3), hr=(F - 8, -4))),
             (21, dict(off=(F - 20, 2, -5), pel=-4, spine=2, neck=-6, hd=4, tail=10, fl=(S + 8, 7, 3, 36, 10), fr=(F - 26, 0, 14, 30, 20), hl=(F - 4, 3, 0, 10), hr=(F - 8, -4, 0, 10))),
             (24.5, dict(off=(44, 0, 9), pel=-3, spine=0, neck=-6, hd=3, tail=22, fl=(54, 3, 14, 30, 30), fr=(40, 0, 20, 30, 20), hl=(46, 1, 12, 14, 10), hr=(38, -1, 13, 14, 10))),
             (28, dict(off=(-3, 1, -3), pel=2, spine=3, neck=3, hd=-2, tail=8, fl=(0, 0, 4, 4), fr=(-8, 0, 10, 14, 8), hl=(0,), hr=(0,))),
             (29, dict(off=(-4, 2, -7), pel=3, spine=4, neck=5, hd=-2, tail=-4, fl=(0,), fr=(-7, 0, 8, 12, 7), hl=(0,), hr=(0,))),
             (32, dict(off=(-2, 1, -3), fr=(-2, 0, 2, 4, 3), fl=(0,))), (34, dict(fr=(0,))),
             (SO_N, {}), add={"hd": lambda f: (7 * wob(f), 0, 0), "n2": lambda f: (4 * wob(f - .6), 0, 0), "s2": lambda f: (2.5 * wob(f + .6), 0, 0), "t2": lambda f: (0, 0, 8 * wob(f - 1.5))})
    lie(C, SO_N, ["n1"], [("neck_03", "head", "hole")], .6)
    return SO_N, C, False


# ---------------------------------------------------------------- Crumble（倒れる）
CR = {"foreleg_r": 5, "foreleg_l": 20, "chest": 25, "hind_r": 27, "hind_l": 30, "pelvis": 35, "head": 41, "tail": 47, "still": 54}
CR_N = 62


def crumble():
    """右の前足が折れる → 左だけで一度こらえる → 胸が落ちる → 後ろ足、腰、頭、尾の順に崩れ、動かなくなる"""
    lay = dict(t1=6, t2=14, t3=(0, 4, 6), t4=(0, -34, 8), t5=(0, -44, 8))
    fold = dict(fr=(-16, -10, -14, -52, -24, 26))
    C = keys(
        (0, {}),
        (3, dict(off=(0, 1, 1), neck=-5, hd=3, fr=(0,), cr=0, pel=(-1, -1, 0), spine=(0, 0, 0))),
        (5, dict(off=(1, -1, -2), pel=(4, 3, 0), spine=(3, 1, 0), fr=(-3, -2, -5, -8, -10, 4), neck=-8, cr=-2)),
        (10, dict(off=(5, -6, -13), pel=(9, 12, -3), spine=(9, 5, -4), neck=(4, -16, 4), hd=(6, -4, 4), tail=14, cr=-10, cl=-2, **fold)),
        (12, dict(off=(5, -6, -14), pel=(9, 13, -3), spine=(9, 6, -4), neck=(4, -6, 4), hd=(4, -4, 4), tail=4, cr=-10, **fold)),
        (18, dict(off=(3, -3, -11), pel=(6, 11, -2), spine=(6, 5, -3), neck=(2, -18, 8), hd=(0, 4, 8), tail=-4, fl=(0,), hl=(0,), hr=(0,), **fold)),
        (20, dict(off=(3, -3, -12), fl=(0,), **fold)),
        (25, dict(off=(6, 0, -29), pel=(4, 13, 0), spine=(3, 4, 0), neck=(0, -14, 4), hd=(-4, 2, 4), tail=10, fl=(20, 10, -4, -52, -10, 30), hl=(0,), hr=(0,), cl=-16, cr=-16, **fold)),
        (27, dict(off=(7, 0, -28), pel=(3, 11, 0), spine=(3, 3, 0), neck=(0, -6, 2), fl=(22, 11, -4, -52, -10, 30), hr=(0,), hl=(0,))),
        (35, dict(off=(5, -1, -47), pel=(5, 2.5, 0), spine=(-1, 3, 0), neck=(0, -10, -4), hd=(-6, 2, 0), tail=22, hr=(14, -6, 0, -44, 0, 24), hl=(16, 6, 0, -34, 0, 10))),
        (37, dict(off=(5, -1, -45.5), pel=(5, 2, 0), spine=(-1, 2, 0), neck=(0, -3, -6), hd=(-8, 0, 0), tail=16)),
        (41, dict(off=(5, -1, -47), pel=(5, 2.5, 0), spine=(-1, 3, 0), neck=(0, 10, -12), hd=(-18, -4, -4), tail=0)),
        (43, dict(neck=(0, 8, -12), hd=(-18, -4, -4), tail=-8)),
        (47, dict(neck=(0, 4, -13), hd=(-22, -4, -4), **lay, hole=(0, 0))),
        (54, dict(off=(5, -1, -47), pel=(5, 2.5, 0), spine=(-1, 3, 0), neck=(0, 4, -13), hd=(-23, -4, -4), **lay, hole=(-1, -.06), fl=(22, 11, -4, -52, -10, 30), hr=(14, -6, 0, -44, 0, 24), hl=(16, 6, 0, -34, 0, 10), cl=-16, cr=-16, **fold)),
        (CR_N, dict(off=(5, -1, -47), pel=(5, 2.5, 0), spine=(-1, 3, 0), neck=(0, 4, -13), hd=(-23, -4, -4), **lay, hole=(-1, -.06), fl=(22, 11, -4, -52, -10, 30), hr=(14, -6, 0, -44, 0, 24), hl=(16, 6, 0, -34, 0, 10), cl=-16, cr=-16, **fold)))
    lie(C, CR_N, ["n1"], [("neck_03", "head", "hole")], .6)
    lie(C, CR_N, ["t1", "t2", "t3", "t4", "t5"], [(f"tail_0{i}",) for i in range(1, 6)], .6, 1, lambda f: smooth((f - 41) / 7))
    return CR_N, C, False


# ---------------------------------------------------------------- 節目
BONE_OF = {"fl": ("front_l", "hand_l"), "fr": ("front_r", "hand_r"), "hl": ("hind_l", "foot_l"), "hr": ("hind_r", "foot_r")}


def events():
    hit = lambda *fs: [{"frame": round(f, 2), "foot": BONE_OF[k][0], "bone": BONE_OF[k][1]} for f, k in sorted(fs)]
    W = WALK_N
    return {
        "fps": FPS, "note": "frame は 0 始まり。足跡の位置は bone の先（tail）の真下。root は動かないので、Walk は speed_cm_s で前へ進める。forward_cm は、その間に体が前へ出ている長さ",
        "flow": {"飛びかかる": "Pounce", "飛びかかって、すべる": f"Pounce の {PO['land_front']} コマ目 → SlipIn → SlipLoop（くり返し）→ SlipOut", "倒れる": "Crumble の最後の姿で止める"},
        "Stand": {"frames": 1, "loop": False, "footsteps": []},
        "Idle": {"frames": IDLE_N, "loop": True, "footsteps": hit((95, "fr")), "events": {"sniff": [33, 36, 40], "snap_right": 45, "freeze_end": 70}, "note": "3体で使うときは、始まりを 38 コマずつずらす"},
        "Walk": {"frames": W, "loop": True, "speed_cm_s": WALK_CMS, "cm_per_loop": WALK_CMS / FPS * W, "footsteps": hit(*((WALK_ON[k] * W, k) for k in LEGS)),
                 "lift": hit(*(((WALK_ON[k] + WALK_DUTY[k]) % 1 * W, k) for k in LEGS)), "drag": {"foot": "front_r", "bone": "hand_r", "start": 0, "end": round(.325 * W, 1)}},
        "Pounce": {"frames": PO_N, "loop": False, "forward_cm": FWD, "events": PO,
                   "footsteps": hit((27, "fl"), (29, "hl"), (29, "hr"), (42, "hl"), (42, "hr"), (43, "fl"), (46, "fr"))},
        "AshSpit": {"frames": AS_N, "loop": False, "events": AS, "gulp": [13, 18, 23], "emit": {"bone": "hole", "start": AS["spit"], "end": AS["spit_end"]}, "footsteps": hit((30, "fr"), (54, "fr"))},
        "SlipIn": {"frames": SI_N, "loop": False, "starts_from": {"action": "Pounce", "frame": PO["land_front"]}, "forward_cm": FWD, "events": SI,
                   "footsteps": hit((2, "hl"), (2, "hr"), (3, "fr"), (9, "fl")), "slide": {"foot": "front_r", "bone": "hand_r", "start": 4, "end": 9}},
        "SlipLoop": {"frames": SL_N, "loop": True, "forward_cm": FWD, "events": {"push": [8, 24], "slip": [11, 24], "drop": [14, 27]}, "footsteps": []},
        "SlipOut": {"frames": SO_N, "loop": False, "forward_cm": FWD, "events": SO, "footsteps": hit((28, "hl"), (28, "hr"), (29, "fl"), (34, "fr"))},
        "Crumble": {"frames": CR_N, "loop": False, "hold_last_frame": True, "events": CR, "order": [{"frame": CR[k], "part": k, "bones": b} for k, b in (
            ("foreleg_r", ["upperarm_r", "lowerarm_r", "hand_r", "fingers_r"]), ("foreleg_l", ["upperarm_l", "lowerarm_l", "hand_l", "fingers_l"]), ("chest", ["spine_03", "spine_02", "clavicle_l", "clavicle_r"]),
            ("hind_r", ["thigh_r", "calf_r", "foot_r", "toes_r"]), ("hind_l", ["thigh_l", "calf_l", "foot_l", "toes_l"]), ("pelvis", ["pelvis", "spine_01"]), ("head", ["neck_01", "neck_02", "neck_03", "head", "hole"]),
            ("tail", ["tail_01", "tail_02", "tail_03", "tail_04", "tail_05"]))], "footsteps": []},
    }


# ---------------------------------------------------------------- 作って書き出す
for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
I_, W_, P_, L_ = idle(), walk(), pounce(), sliploop()
action("Idle", *I_)
action("Walk", *W_)
action("Pounce", *P_, .6, True)
action("AshSpit", *ashspit(), .7, True)
action("SlipIn", *slipin(P_[1], {n: (lambda f, n=n: L_[1][n](f - LAG.get(n, 0) * .6)) for n in L_[1]}), .6, True)
action("SlipLoop", *L_, .6)
action("SlipOut", *slipout(L_[1]), .6, True)
action("Crumble", *crumble(), .6, True)
rig.animation_data.action = bpy.data.actions["Stand"]
sc.frame_set(0)
for pb in rig.pose.bones:                                 # Stand は大きさの曲線を持たない。前の動きの値が残らないよう、1 を入れておく
    pb.scale = (1, 1, 1)
    for f in (0, 1):
        pb.keyframe_insert("scale", frame=f)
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
    f.write(data.replace(here, b"ryoken.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "ryoken.fbx"))
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "ryoken_anim.blend"), copy=True)
with open(os.path.join(DEST, "anim_ryoken_events.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(events(), f, ensure_ascii=False, indent=1)
