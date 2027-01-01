"""翼龍ホロの動きを作り、yokuryu.fbx を書き出す。形と骨は yokuryu.blend のものをそのまま使う。

  blender --background yokuryu.blend --python anim_yokuryu.py [-- 出力先]

動き: Idle, Walk, Fly, Attack, AkatsukiOtoshi（30fps）と、止まった姿の Stand。
出力: yokuryu.fbx と yokuryu_anim.blend。どちらも別名で書いてから一度に差し替える。

角度の向き（全体の軸）: x+ で前が下がる、z+ で左（+X）へ向く、y+ で左側が下がる。尾は x+ で上がる。
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.dirname(os.path.abspath(__file__))
FPS = 30
rig = bpy.data.objects["Armature"]
arm = rig.data
sc = bpy.context.scene
sc.render.fps = FPS
I3 = Matrix.Identity(3)
HEAD = {b.name: b.head_local.copy() for b in arm.bones}
TIP = {b.name: b.tail_local.copy() for b in arm.bones}
REST = {b.name: b.matrix_local.to_3x3() for b in arm.bones}
PAR = {b.name: b.parent.name if b.parent else None for b in arm.bones}
ORDER = [b.name for b in arm.bones]
R = lambda x=0, y=0, z=0: Euler([math.radians(a) for a in (x, y, z)], "XYZ").to_matrix()
FING = ("index", "middle", "pinky")
PIV = Vector((0, -5, 145))                              # 体の重心。体の回転はここを中心にする
LIMB = {"hl": ("upperarm_l", "lowerarm_l", "hand_l", "spine_03"), "hr": ("upperarm_r", "lowerarm_r", "hand_r", "spine_03"),
        "fl": ("thigh_l", "calf_l", "foot_l", "pelvis"), "fr": ("thigh_r", "calf_r", "foot_r", "pelvis")}


# ---------------------------------------------------------------- 時間の線
def pchip(xs, ys):
    """値を通り、行きすぎないなめらかな線"""
    xs, ys = np.array(xs, float), np.array(ys, float)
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
        return (ys[i] * (1 + 2 * s) * (1 - s) ** 2 + m[i] * H * s * (1 - s) ** 2 + ys[i + 1] * s * s * (3 - 2 * s) + m[i + 1] * H * s * s * (s - 1))
    return f


def T(*ks, loop=0):
    """(コマ, 値) の列を線にする。loop はくり返しの長さ"""
    ks = [(f, np.atleast_1d(np.array(v, float))) for f, v in ks]
    if loop:
        ks = [(f - loop, v) for f, v in ks] + ks + [(f + loop, v) for f, v in ks]
        g = pchip(*zip(*ks))
        return lambda t: g(t % loop)
    return pchip(*zip(*ks))


# ---------------------------------------------------------------- 翼の形
WB = ["wing_upperarm", "wing_lowerarm", "wing_hand"] + [f"wing_finger{i}_01" for i in (1, 2, 3, 4)]
WWR = HEAD["wing_hand_l"]
WTIP = [TIP[f"wing_finger{i}_03_l"] for i in (1, 2, 3, 4)]


def basis(d, n):
    d = d.normalized()
    n = (n - d * n.dot(d)).normalized()
    return Matrix((d, n, d.cross(n))).transposed()


def wing(up, lo, *fs, nrm=None):
    """左の翼の形。胸から見た、上腕、前腕、4本の指の向き"""
    fs = [Vector(f) for f in fs]
    nrm = Vector(nrm) if nrm else fs[0].cross(fs[3])
    n0 = (WTIP[0] - WWR).cross(WTIP[3] - WWR)
    src = [HEAD["wing_lowerarm_l"] - HEAD["wing_upperarm_l"], WWR - HEAD["wing_lowerarm_l"], WTIP[1] - WWR] + [t - WWR for t in WTIP]
    dst = [Vector(up), Vector(lo), fs[1]] + fs
    q0, out = Quaternion(), []
    for s, d in zip(src, dst):
        q = (basis(d, nrm) @ basis(s, n0).transposed()).to_quaternion()
        if q.dot(q0) < 0:
            q.negate()
        out += list(q)
    return np.array(out)


def mix(a, b, t):
    return a + (b - a) * t


W_REST = np.array([1, 0, 0, 0] * 7, float)
W_FOLD = wing((.30, .74, .60), (.16, -.90, .40), (.16, .96, -.16), (.14, .95, -.25), (.12, .92, -.35), (.10, .88, -.45), nrm=(-1, .1, 0))
W_OPEN = wing((.55, .42, .72), (.05, -.12, 1.0), (.66, .74, .22), (.60, .78, -.10), (.44, .80, -.42), (.24, .60, -.74))
W_TOP = wing((.50, .22, .84), (.52, -.30, .80), (.55, .35, .76), (.52, .66, .54), (.36, .88, .30), (.12, .98, .05))
W_DOWN = wing((.93, .16, .22), (.94, -.32, -.04), (.86, .42, .28), (.62, .76, .18), (.28, .95, .08), (-.02, .99, -.02))
W_BOT = wing((.80, .02, -.50), (.70, -.50, -.50), (.70, .52, -.48), (.46, .80, -.38), (.20, .95, -.24), (-.02, .99, -.14))
W_UP = wing((.60, .42, .52), (.50, -.78, .30), (.44, .84, -.30), (.32, .91, -.26), (.18, .96, -.20), (.04, .99, -.12))
W_TUCK = wing((.34, .86, .34), (.22, -.90, .30), (.20, .97, .06), (.15, .98, .0), (.11, .98, -.06), (.07, .98, -.12), nrm=(-.6, 0, .8))
# 朝日: 体を立てたとき、膜が正面を向き、指が光の筋のように開く（胸の座標なので、前後と上下を体の傾きだけ回して書く）


def tilt(a, *vs):
    m = R(a)
    return [m @ Vector(v) for v in vs]


W_SUN = wing(*tilt(58, (.74, .12, .66), (.62, -.05, .78), (.14, .10, .98), (.72, .16, .68), (.99, .18, .08), (.80, .16, -.58)))
W_BACK = wing((.52, .62, .58), (.66, -.06, .75), (.46, .74, .50), (.48, .86, .18), (.38, .90, -.20), (.20, .82, -.52))
W_WIDE = wing((.72, .16, .67), (.66, -.12, .74), (.62, .34, .71), (.90, .38, .22), (.88, .42, -.22), (.62, .46, -.62))


# ---------------------------------------------------------------- 骨を解く
REST_FEET = {"hl": (0, -19, 0), "hr": (0, 12, 0), "fl": (0, -21, 0), "fr": (0, 22, 0)}     # Stand の足の置き方
ZERO = {"pos": 3, "rot": 3, "s1": 3, "s2": 3, "s3": 3, "nl": 3, "nu": 3, "head": 3, "jaw": 1, "lid": 1, "tp": 1, "ty": 1,
        "air_h": 1, "air_f": 1, "cl": 3, "cr": 3, "tc": 1}
LAG = {"pos": 0, "rot": 0, "s1": .5, "s2": 1.0, "s3": 1.5, "nl": 2.2, "nu": 3.4, "head": 4.2}
AX = (TIP["eyelid_l"] - HEAD["eyelid_l"]).normalized()


# 足の裏が床に入らないよう、足の頂点を調べる
_ob = bpy.data.objects["SK_Horo_Yokuryu"]
_nm = {g.index: g.name for g in _ob.vertex_groups}
PAW = {}
for _v in _ob.data.vertices:
    _b = _nm[max(_v.groups, key=lambda g: g.weight).group]
    PAW.setdefault(_b, []).append(_v.co - HEAD[_b])
PAW = {b: np.array(v) for b, v in PAW.items() if b[:-2] in ("hand", "foot", "toes", "thumb") + FING}


def paw_low(k, tgt, rot, flat):
    en = LIMB[k][2]
    z = [(PAW[en] @ np.array(rot[2])).min()]
    for g in (FING if k[0] == "h" else ("toes",)):
        g = f"{g}_{k[1]}"
        z.append((rot @ (HEAD[g] - HEAD[en])).z + (PAW[g] @ np.array(flat[2])).min())
    if k[0] == "h":
        g = f"thumb_{k[1]}"
        z.append((rot @ (HEAD[g] - HEAD[en])).z + (PAW[g] @ np.array(rot[2])).min())
    return tgt.z + min(z)


def ball(k):
    return TIP[LIMB[k][2]]


def solve(C, f, lag=1.0):
    """C: 名前 → 時間の線。体の先へ行くほど遅れた時刻の値を使う"""
    def c(n, d=None):
        t = f - (LAG.get(n, 0) if d is None else d) * lag
        if n in C:
            return C[n](t)
        if n in REST_FEET:
            return np.array(REST_FEET[n] + (0, 0, 0, 0), float)
        return W_REST if n == "wing" else np.zeros(ZERO[n])
    e = lambda v, k=1.0: R(*(np.array(v) * k))
    D, P, move = {}, {}, Vector()
    pre, W_ = {}, {}
    for i, b in enumerate(WB):                            # 翼: 腕、手、指の順に遅れる
        q = c("wing", (1.0, 1.7, 2.4, 2.6, 2.9, 3.2, 3.5)[i])[i * 4:i * 4 + 4]
        W_[b] = Quaternion(q).normalized().to_matrix()
        if "finger" in b:
            for j, dl in ((2, 1.3), (3, 2.6)):            # 指先はしなる
                q = c("wing", (0, 0, 0, 2.6, 2.9, 3.2, 3.5)[i] + dl)[i * 4:i * 4 + 4]
                W_[b[:-1] + str(j)] = Quaternion(q).normalized().to_matrix()
    M = Matrix.Diagonal((-1, 1, 1))
    for b in ORDER:
        p = PAR[b]
        if p is None:
            D[b], P[b] = I3, HEAD[b].copy()
            continue
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p])
        if b == "pelvis":
            D[b] = e(c("rot"))
            P[b] = PIV + Vector(c("pos")) + D[b] @ (HEAD[b] - PIV)
            move = P[b] - HEAD[b]
            continue
        s = b[-1]
        if b in ("spine_01", "spine_02", "spine_03"):
            D[b] = D[p] @ e(c("s" + b[-1]))
        elif b.startswith("neck"):
            i = int(b[-1])
            D[b] = D[p] @ (e(c("nl", 1.6 + .5 * i), 1 / 3) if i <= 3 else e(c("nu", 1.6 + .5 * i), 1 / 2))
        elif b == "head":
            D[b] = e(c("head"))                           # 頭は全体の向きで決め、前を見すえる
        elif b == "jaw":
            D[b] = D[p] @ R(c("jaw")[0])
        elif b.startswith("eyelid"):
            m = 1 if s == "l" else -1
            ax = Vector((AX.x * m, AX.y, AX.z))
            D[b] = D[p] @ Matrix.Rotation(math.radians(-84 * m * c("lid")[0]), 3, ax)
        elif b.startswith("tail"):
            i = int(b[-1])
            if "tail" in C:
                x, z = C["tail"](f, i)
            else:
                x, z = c("tp", 1.4 * i)[0] / 8 + c("tc", 1.4 * i)[0] * (4.5 - i) / 3.5, c("ty", 1.4 * i)[0] / 8
            D[b] = D[p] @ R(x, 0, z)
        elif b.startswith("wing"):
            w = W_[b[:-2]]
            D[b] = D["spine_03"] @ (w if s == "l" else M @ w @ M)
        elif b.startswith("clavicle"):
            D[b] = D[p] @ e(c("c" + s))
        elif b in pre:
            D[b] = pre[b]
        else:
            for k, (up, lo, en, body) in LIMB.items():
                if b != up:
                    continue
                x, y, z, pt, yw, rl, cu = c(k)
                a = float(c("air_h" if k[0] == "h" else "air_f")[0])
                g0 = ball(k) + Vector((x, y, z))
                rot = R(pt, rl, yw)
                flat = R(cu, 0, yw)
                if a > 0:                                 # 空中では、足は体に付いて動く
                    ga = P[body] + D[body] @ (g0 - HEAD[body])
                    g0 = g0.lerp(ga, a)
                    q = lambda r: r.to_quaternion().slerp((D[body] @ r).to_quaternion(), a).to_matrix()
                    rot, flat = q(rot), q(flat)
                tgt = g0 + rot @ (HEAD[en] - ball(k))
                tgt.z += max(0, .4 - paw_low(k, tgt, rot, flat))
                S, E, Z = HEAD[up], HEAD[lo], HEAD[en]
                l1, l2 = (E - S).length, (Z - E).length
                v = tgt - P[b]
                L = min(max(v.length, abs(l1 - l2) + 2), (l1 + l2) * .996)
                if a == 0 and z < 1 and v.length - L > .5:
                    MISS.setdefault(k, []).append((f, round(v.length - L, 1)))
                dr = v.normalized()
                rp = E - (S + Z) / 2
                w0 = (D[body] @ (Z - S)).normalized()     # 肘と膝の向きは、足の振りに付いて回す
                po = w0.rotation_difference(dr) @ (D[body] @ rp)
                po = (po - dr * po.dot(dr)).normalized()
                ca = (l1 * l1 + L * L - l2 * l2) / (2 * l1 * L)
                el = P[b] + dr * l1 * ca + po * l1 * math.sqrt(max(0, 1 - ca * ca))
                nr, nw = (Z - S).cross(rp), dr.cross(po)
                pre[up] = basis(el - P[b], nw) @ basis(E - S, nr).transposed()
                pre[lo] = basis(P[b] + dr * L - el, nw) @ basis(Z - E, nr).transposed()
                pre[en] = rot
                for g in (FING if k[0] == "h" else ("toes",)):
                    pre[f"{g}_{k[1]}"] = flat
                D[b] = pre[b]
                break
            else:
                D[b] = D[p]
    return D, move


MISS = {}


def action(name, n, C, loop, lag=1.0, ends=False):
    """ends: 終わりの姿を始まりにぴたりと合わせるため、最後に遅れをなくす"""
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
        pb, r, p = rig.pose.bones[b], REST[b], PAR[b]
        pb.rotation_mode = "QUATERNION"
        for f, (D, move) in enumerate(rows):
            q = (r.transposed() @ (D[p].transposed() if p else I3) @ D[b] @ r).to_quaternion()
            if b in last and last[b].dot(q) < 0:
                q.negate()
            last[b] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f, group=b)
            if b == "pelvis" or f == 0:
                pb.location = r.transposed() @ move if b == "pelvis" else (0, 0, 0)
                pb.keyframe_insert("location", frame=f, group=b)
    act.use_frame_range = True
    act.frame_start, act.frame_end, act.use_cyclic = 0, n, loop
    print("ACTION", name, n, "frames; foot out of reach (cm):", MISS)


# ---------------------------------------------------------------- 共通の姿
sin = lambda t: math.sin(2 * math.pi * t)
PROUD = {"s3": (-3, 0, 0), "nl": (-5, 0, 0), "nu": (4, 0, 0), "head": (-3, 0, 0)}


def smooth(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def foot(k, y=0, z=0, pitch=0, x=0, yaw=0, roll=0, curl=0):
    """Stand の置き場所からのずれ"""
    a = REST_FEET[k]
    return (a[0] + x, a[1] + y, z, pitch, yaw, roll, curl)


# ---------------------------------------------------------------- Idle
def idle():
    N = 120
    t = lambda f: f / N
    br = lambda f: sin(2 * t(f) - .05)                    # 2秒で一息
    A = np.array
    look = T((0, 0), (14, 0), (32, 1), (52, 1), (72, -.75), (92, -.75), (112, 0), loop=N)
    blink = T((0, 0), (22, 0), (24, 1), (27, 0), (60, 0), (62, 1), (65, 0), (69, 0), (71, .9), (74, 0), loop=N)
    return N, {
        "pos": lambda f: A((3.0 * sin(t(f)), 1.5 * sin(t(f) + .2), -2.0 + 1.7 * br(f))),
        "rot": lambda f: A((-.6 * br(f), 1.0 * sin(t(f)), 1.2 * sin(t(f) + .1))),
        "s2": lambda f: A((-1.4 * br(f), 0, 1.5 * look(f)[0])),
        "s3": lambda f: A((-3 - 2.6 * br(f), 0, 2.5 * look(f)[0])),
        "nl": lambda f: A((-5 + 3.0 * br(f), 0, 14 * look(f)[0])),
        "nu": lambda f: A((4 + 1.5 * br(f) + 3 * abs(look(f)[0]), 0, 14 * look(f)[0])),
        "head": lambda f: A((-4 + 1.6 * br(f - 4) + 5 * abs(look(f)[0]), 5 * look(f)[0], 42 * look(f)[0])),
        "lid": lambda f: A((.10 + .8 * blink(f)[0],)),
        "jaw": lambda f: A((1.2 + 1.2 * br(f - 6),)),
        "wing": T((0, W_REST), (44, mix(W_REST, W_OPEN, .75)), (62, mix(W_REST, W_OPEN, .60)), (100, mix(W_REST, W_FOLD, .10)), loop=N),
        "tail": lambda f, i: (2.0 * sin(t(f) - .06 * i + .3), (2.5 + .9 * i) * sin(t(f) - .075 * i)),
    }, True


# ---------------------------------------------------------------- Walk
WALK_N, WALK_CMS, WALK_DUTY = 40, 105, .64


def walk():
    N = WALK_N
    st = WALK_CMS / FPS * N * WALK_DUTY                   # 足がすべらない歩幅
    t = lambda f: f / N
    A = np.array
    START = {"fl": 0, "hl": .25, "fr": .50, "hr": .75}    # 足が着く時刻

    def step(k):
        h = k[0] == "h"

        def g(f):
            u = (t(f) - START[k]) % 1
            m = 1 if k[1] == "l" else -1
            c = 1 if h else -6                            # 肩と腰の真下より少し前に着き、後ろへ抜ける
            if u < WALK_DUTY:
                q = u / WALK_DUTY
                p = 38 * smooth((q - .66) / .34) if h else 34 * smooth((q - .70) / .30)
                return A((-m * 3, c - st / 2 + st * q, 0, p, 0, 0, 0))
            q = (u - WALK_DUTY) / (1 - WALK_DUTY)
            y = c + st / 2 - st * (q * .35 + .65 * smooth(q)) - 5 * math.sin(math.pi * q) * q
            z = (25 if h else 19) * math.sin(math.pi * q ** .85) ** 1.1
            p = float(PIT[h](q)[0])
            return A((-m * 3 + m * 3 * math.sin(math.pi * q), y, z, p, 0, 0, float(CUR(q)[0]) * (1.0 if h else .75)))
        return g
    PIT = {True: T((0, 38), (.34, 74), (.70, 22), (.9, -8), (1, 0)), False: T((0, 34), (.32, 52), (.70, 14), (.9, -8), (1, 0))}
    CUR = T((0, 0), (.30, 62), (.62, 30), (.88, -12), (1, 0))
    # 肩は前足が着くと沈み、腰は後ろ足が着くと沈む。左右の沈みは支えている側と反対へ
    two = lambda f, p: sin(2 * (t(f) - p))
    one = lambda f, p: sin(t(f) - p)
    return N, {
        "pos": lambda f: A((3.4 * one(f, .92), 1.5 * two(f, .1), -16 - 2.2 * two(f, .02))),
        "rot": lambda f: A((1.0 + 1.5 * two(f, .20), 4.2 * one(f, .38), 5.0 * one(f, .78))),
        "s1": lambda f: A((0, -2.5 * one(f, .38), -4.5 * one(f, .78))),
        "s2": lambda f: A((-1.0 * two(f, .1), -3.0 * one(f, .40), -5.0 * one(f, .78))),
        "s3": lambda f: A((-1 + 2.2 * two(f, .32), 4.6 * one(f, .60), -2.0 * one(f, .80))),
        "nl": lambda f: A((8 - 3.4 * two(f, .30), -4 * one(f, .60), 4.5 * one(f, .80))),
        "nu": lambda f: A((3 - 2.4 * two(f, .30), 0, 3.0 * one(f, .82))),
        "head": lambda f: A((-1 + 1.0 * two(f, .4), 1.5 * one(f, .70), 1.0 * one(f, .9))),
        "cl": lambda f: A((7 * one(f, .98), 0, 0)), "cr": lambda f: A((-7 * one(f, .98), 0, 0)),
        "lid": lambda f: A((.14,)), "jaw": lambda f: A((1.0,)),
        **{k: step(k) for k in LIMB},
        "wing": T((2, mix(W_REST, W_FOLD, .24)), (12, mix(W_REST, W_FOLD, .40)), (22, mix(W_REST, W_FOLD, .24)), (32, mix(W_REST, W_FOLD, .40)), loop=N),
        "tail": lambda f, i: (1.2 + 1.4 * two(f, .06 * i), (2.4 + .8 * i) * one(f, .30 + .085 * i)),
    }, True


# ---------------------------------------------------------------- Fly
def fly():
    N = 36
    A = np.array
    t = lambda f: f / N
    # 打ち下ろし 0→13、打ち上げ 13→36
    return N, {
        "pos": T((0, (0, 0, -20)), (6, (0, -3, -10)), (14, (0, -6, 22)), (21, (0, 0, 25)), (30, (0, 5, 0)), loop=N),
        "rot": T((0, (4, 0, 0)), (7, (-7, 0, 0)), (16, (-3, 0, 0)), (27, (5, 0, 0)), loop=N),
        "s1": T((0, (-2, 0, 0)), (8, (3, 0, 0)), (22, (-3, 0, 0)), loop=N),
        "s2": T((0, (-3, 0, 0)), (8, (4, 0, 0)), (22, (-3, 0, 0)), loop=N),
        "s3": T((0, (-4, 0, 0)), (8, (6, 0, 0)), (22, (-4, 0, 0)), loop=N),
        "nl": T((2, (54, 0, 0)), (10, (40, 0, 0)), (24, (52, 0, 0)), loop=N),
        "nu": T((2, (4, 0, 0)), (10, (-8, 0, 0)), (24, (2, 0, 0)), loop=N),
        "head": T((0, (-10, 0, 0)), (12, (-13, 0, 0)), (24, (-9, 0, 0)), loop=N),
        "jaw": lambda f: A((3,)), "lid": lambda f: A((.18,)),
        "air_h": lambda f: A((1,)), "air_f": lambda f: A((1,)),
        "hl": T((3, (-3, 88, 66, 106, 0, 0, 138)), (17, (-3, 80, 74, 112, 0, 0, 148)), loop=N),
        "hr": T((5, (3, 92, 62, 104, 0, 0, 134)), (19, (3, 84, 70, 110, 0, 0, 144)), loop=N),
        "fl": T((3, (-6, 78, 44, 96, 0, 0, 132)), (18, (-6, 84, 34, 88, 0, 0, 122)), loop=N),
        "fr": T((5, (6, 84, 38, 98, 0, 0, 136)), (20, (6, 90, 28, 90, 0, 0, 126)), loop=N),
        "wing": T((0, W_TOP), (6.5, W_DOWN), (13, W_BOT), (22, W_UP), (30, mix(W_UP, W_TOP, .62)), loop=N),
        "tail": lambda f, i: ((10 - 3.0 * i) + (1.5 + .75 * i) * sin(t(f) - .07 * i - .05), (.8 + .2 * i) * sin(t(f) - .08 * i)),
    }, True


# ---------------------------------------------------------------- Attack
def attack():
    N = 52
    F = foot
    S = lambda k: F(k)
    w0 = W_REST
    wr = mix(mix(W_REST, W_OPEN, .5), W_TOP, .55)
    return N, {
        "pos": T((0, (0, 0, -2)), (5, (-7, 2, -8)), (9, (-7, 5, -11)), (13, (-8, 3, -8)), (18, (-7, 8, -13)), (24, (-5, 26, -26)), (27, (-5, 28, -28)),
                 (31, (2, -34, -10)), (34, (4, -46, -20)), (39, (4, -46, -22)), (52, (0, 0, -2))),
        "rot": T((0, (0, 0, 0)), (7, (4, -3, 2)), (18, (4, -3, -2)), (25, (-9, -5, 13)), (27.5, (-10, -5, 15)), (32, (9, 6, -13)), (38, (8, 5, -12)), (52, (0, 0, 0))),
        "s1": T((0, (0, 0, 0)), (27, (-3, 0, 5)), (32, (4, 0, -6)), (39, (4, 0, -5)), (52, (0, 0, 0))),
        "s2": T((0, (0, 0, 0)), (6, (3, 0, 2)), (10, (4, 0, -3)), (14, (3, 0, 2)), (19, (4, 0, -3)), (27, (-5, 0, 8)), (32, (5, 0, -9)), (39, (4, 0, -8)), (52, (0, 0, 0))),
        "s3": T((0, (-3, 0, 0)), (6, (3, 0, 2)), (10, (5, 0, -4)), (14, (3, 0, 2)), (19, (5, 0, -4)), (27, (-7, 0, 8)), (31, (8, 0, -10)), (38, (5, 0, -8)), (52, (-3, 0, 0))),
        "nl": T((0, (-5, 0, 0)), (8, (20, 0, 4)), (19, (24, 0, 2)), (26, (-16, 0, -10)), (28, (-18, 0, -10)), (31.5, (42, 0, 8)), (37, (36, 0, 8)), (52, (-5, 0, 0))),
        "nu": T((0, (4, 0, 0)), (8, (12, 0, 3)), (19, (12, 0, 2)), (26, (22, 0, -8)), (28, (24, 0, -8)), (31.5, (-6, 0, 10)), (37, (0, 0, 8)), (52, (4, 0, 0))),
        "head": T((0, (-4, 0, 0)), (8, (12, -5, 5)), (19, (12, -5, 2)), (26, (8, -4, -2)), (28, (4, -4, -4)), (31, (-6, 14, 2)), (34, (12, 18, -14)), (39, (10, 12, -14)), (52, (-4, 0, 0))),
        "jaw": T((0, 1), (24, 2), (28, 10), (30.5, 32), (33.5, 30), (35.5, 3), (40, 6), (52, 1)),
        "lid": T((0, .1), (6, .28), (26, .30), (30, 0), (36, .1), (52, .1)),
        "hl": T((0, S("hl")), (3, F("hl", -22, 20, 45, -2, curl=35)), (6, F("hl", -30, 0, 4, -3)), (10, F("hl", 10, 0, 40, -3, curl=16)),
                (12.5, F("hl", -10, 22, 60, -2, curl=60)), (15, F("hl", -28, 0, 4, -3)), (19, F("hl", 14, 0, 44, -3, curl=18)),
                (22, F("hl", 2, 34, 62, 10, curl=50)), (25, F("hl", -8, 78, 34, 34, 10, curl=8)), (27.5, F("hl", -14, 84, 28, 38, 14, curl=-8)),
                (30, F("hl", -84, 66, 6, 20, -6, curl=-10)), (32, F("hl", -92, 22, 28, -26, -30, curl=22)), (34, F("hl", -70, 0, 20, -34, -30)), (41, F("hl", -70, 0, 20, -34, -30)),
                (46, F("hl", -34, 16, 40, -14, -10, curl=35)), (50, S("hl")), (52, S("hl"))),
        "hr": T((0, S("hr")), (23, S("hr")), (27.5, F("hr", -26, 24, 40, curl=30)), (31, F("hr", -46, 0)), (42, F("hr", -46, 0, 6)), (47, F("hr", -18, 13, 34, curl=28)), (51, S("hr")), (52, S("hr"))),
        "fl": T((0, S("fl")), (27, S("fl")), (31, F("fl", 0, 0, 14)), (40, F("fl", 0, 0, 14)), (50, S("fl")), (52, S("fl"))),
        "fr": T((0, S("fr")), (27, S("fr")), (31, F("fr", 0, 0, 40)), (40, F("fr", 0, 0, 38)), (50, S("fr")), (52, S("fr"))),
        "wing": T((0, w0), (8, mix(W_REST, W_FOLD, .22)), (18, mix(W_REST, W_FOLD, .28)), (26, wr), (27, wr), (33, W_BACK), (39, mix(W_BACK, W_OPEN, .25)), (52, w0)),
        "tp": T((0, 0), (14, 14), (26, 34), (31, -6), (38, 18), (52, 0)),
        "ty": T((0, 0), (8, 22), (17, -20), (26, -52), (33, 58), (41, 20), (52, 0)),
    }, False


# ---------------------------------------------------------------- AkatsukiOtoshi
def akatsuki():
    N = 180
    F = foot
    S = lambda k: F(k)
    up1 = mix(W_REST, W_TOP, .8)
    air = lambda y, z, p, x, c: (x, y, z, p, 0, 0, c)
    land = {"hl": (12, -27, 0, 0, 14, 0, 0), "hr": (-12, -14, 0, 0, -12, 0, 0), "fl": (10, -26, 0, 0, 10, 0, 0), "fr": (-10, 10, 0, 0, -10, 0, 0)}
    return N, {
        # かく 13–19, 29–36 / 沈む 40–58 / 跳ぶ 58–65 / 決め 92–118 / 落ちる 122–143 / 着地 144
        "pos": T((0, (0, 0, -2)), (9, (-9, 2, -9)), (19, (-8, 7, -14)), (25, (-10, 3, -10)), (36, (-7, 9, -17)), (43, (0, 8, -24)), (52, (0, 14, -39)), (58, (0, 15, -43)),
                 (61, (0, 2, 5)), (64, (0, -6, 78)), (68, (0, -8, 200)), (75, (0, -6, 420)), (84, (0, -2, 622)), (93, (0, 0, 694)), (106, (0, 0, 704)), (119, (0, 4, 710)), (123, (0, 6, 704)),
                 (128, (0, 0, 640)), (133, (0, -6, 478)), (138, (0, -8, 262)), (142, (0, -4, 62)), (144, (0, 0, -22)), (147, (0, 0, -52)), (151, (0, 0, -50)), (162, (0, 0, -28)), (170, (0, -2, -22)), (180, (0, -2, -18))),
        "rot": T((0, (0, 0, 0)), (12, (4, -3, 3)), (19, (6, -4, -3)), (26, (4, -3, 3)), (36, (7, -4, -4)), (44, (3, 0, 0)), (54, (5, 0, 0)), (58, (4, 0, 0)), (61.5, (-22, 0, 0)), (66, (-48, 0, 0)), (76, (-54, 0, 0)), (90, (-60, 0, 0)), (106, (-58, 0, 0)), (118, (-63, 0, 0)),
                 (123, (-46, 0, 0)), (129, (40, 0, 0)), (133, (62, 0, 0)), (138, (56, 0, 0)), (142, (14, 0, 0)), (145, (2, 0, 0)), (149, (3, 0, 0)), (160, (-7, 0, 0)), (180, (-8, 0, 0))),
        "s1": T((0, (0, 0, 0)), (56, (6, 0, 0)), (64, (-6, 0, 0)), (92, (-4, 0, 0)), (118, (-6, 0, 0)), (126, (8, 0, 0)), (138, (2, 0, 0)), (146, (4, 0, 0)), (160, (-2, 0, 0))),
        "s2": T((0, (0, 0, 0)), (13, (3, 0, 3)), (19, (4, 0, -4)), (29, (3, 0, 3)), (36, (5, 0, -5)), (56, (6, 0, 0)), (64, (-7, 0, 0)), (92, (-5, 0, 0)), (118, (-8, 0, 0)), (126, (8, 0, 0)), (138, (0, 0, 0)), (146, (5, 0, 0)), (160, (-4, 0, 0))),
        "s3": T((0, (-3, 0, 0)), (13, (3, 0, 3)), (19, (6, 0, -5)), (29, (3, 0, 3)), (36, (7, 0, -6)), (56, (4, 0, 0)), (64, (-8, 0, 0)), (92, (-7, 0, 0)), (118, (-10, 0, 0)), (126, (8, 0, 0)), (138, (0, 0, 0)), (146, (7, 0, 0)), (158, (-8, 0, 0))),
        "nl": T((0, (-5, 0, 0)), (12, (24, 0, 5)), (20, (28, 0, 2)), (36, (30, 0, 0)), (52, (34, 0, 0)), (58, (36, 0, 0)), (64, (30, 0, 0)), (76, (44, 0, 0)), (90, (34, 0, 0)), (106, (36, 0, 0)), (118, (28, 0, 0)),
                (128, (52, 0, 0)), (138, (50, 0, 0)), (144, (40, 0, 0)), (147, (46, 0, 0)), (151, (40, 0, 0)), (160, (-10, 0, 0)), (180, (-8, 0, 0))),
        "nu": T((0, (4, 0, 0)), (12, (12, 0, 4)), (36, (10, 0, 0)), (54, (0, 0, 0)), (64, (-10, 0, 0)), (76, (0, 0, 0)), (90, (20, 0, 0)), (118, (24, 0, 0)), (128, (4, 0, 0)), (138, (-6, 0, 0)), (146, (12, 0, 0)), (160, (2, 0, 0)), (180, (4, 0, 0))),
        "head": T((0, (-4, 0, 0)), (12, (14, -6, 6)), (20, (16, -6, 0)), (29, (12, -6, 5)), (37, (14, -4, 0)), (52, (4, 0, 0)), (58, (0, 0, 0)), (64, (-42, 0, 0)), (76, (-46, 0, 0)), (90, (0, 0, 0)), (100, (8, 0, 0)), (118, (10, 0, 0)),
                  (124, (20, 0, 0)), (130, (44, 0, 0)), (137, (40, 0, 0)), (143, (4, 0, 0)), (147, (22, 0, 0)), (151, (18, 0, 0)), (160, (-22, 0, 0)), (168, (-14, 0, 0)), (180, (-12, 0, 0))),
        "jaw": T((0, 1), (56, 3), (64, 20), (74, 6), (90, 4), (120, 6), (130, 24), (142, 26), (146, 2), (152, 4), (159, 30), (168, 26), (175, 5), (180, 3)),
        "lid": T((0, .1), (12, .3), (52, .34), (60, .1), (92, .2), (104, .24), (126, .2), (146, .5), (152, .3), (160, 0), (180, .1)),
        "air_h": T((0, 0), (59.5, 0), (62.5, 1), (136, 1), (143, 0), (180, 0)),
        "air_f": T((0, 0), (63, 0), (66.5, 1), (138, 1), (144, 0), (180, 0)),
        "hl": T((0, S("hl")), (7, F("hl", -24, 27, 50, -2, curl=40)), (12, F("hl", -33, 3, 2, -3)), (13, F("hl", -33, 0, 6, -3)), (19, F("hl", 16, 0, 46, -3, curl=18)), (24, F("hl", -8, 30, 66, -2, curl=62)),
                (28, F("hl", -34, 4, 4, -3)), (29, F("hl", -34, 0, 6, -3)), (36, F("hl", 20, 0, 48, -3, curl=20)), (41, F("hl", 0, 16, 44, 3, curl=40)), (46, F("hl", -10, 0, 0, 6)), (59.5, F("hl", -10, 0, 0, 6)),
                (66, air(-8, 26, 40, 4, 62)), (90, air(16, 44, 54, 6, 66)), (118, air(20, 48, 52, 6, 64)), (130, air(48, 40, 84, -4, 108)), (134, air(46, 39, 82, -4, 106)), (140, air(-14, 26, 34, 8, 40)), (143, land["hl"]), (180, land["hl"])),
        "hr": T((0, S("hr")), (59.5, S("hr")), (66, air(4, 20, 46, -4, 66)), (90, air(34, 34, 64, -5, 74)), (118, air(38, 38, 62, -5, 72)), (130, air(54, 36, 88, 4, 112)), (134, air(52, 35, 86, 4, 110)), (140, air(-2, 24, 34, -8, 40)), (143, land["hr"]), (180, land["hr"])),
        "fl": T((0, S("fl")), (58, S("fl")), (63, F("fl", 0, 0, 40)), (68, air(26, -12, 70, -2, 92)), (92, air(-6, 24, 36, 4, 62)), (118, air(-10, 30, 34, 4, 60)), (130, air(74, 40, 96, -6, 132)), (135, air(66, 37, 90, -5, 122)), (141, air(6, 22, 34, 6, 46)), (144, land["fl"]), (180, land["fl"])),
        "fr": T((0, S("fr")), (58, S("fr")), (63, F("fr", 0, 0, 44)), (68, air(40, -14, 76, 2, 98)), (92, air(30, -2, 56, -4, 84)), (118, air(28, 0, 54, -4, 82)), (130, air(84, 34, 98, 6, 136)), (135, air(78, 31, 93, 5, 126)), (141, air(26, 20, 38, -6, 50)), (144, land["fr"]), (180, land["fr"])),
        "wing": T((0, W_REST), (12, mix(W_REST, W_FOLD, .25)), (36, mix(W_REST, W_FOLD, .35)), (50, up1), (57, W_TOP), (61, W_DOWN), (65, W_BOT), (71, W_UP), (76, W_TOP), (80, W_TOP), (90, W_SUN), (118, W_SUN),
                  (122, mix(W_SUN, W_TOP, .5)), (128, W_TUCK), (138, W_TUCK), (143, mix(W_TUCK, W_TOP, .6)), (147, mix(W_TOP, W_REST, .3)), (150, mix(W_TOP, W_REST, .4)), (158, W_WIDE), (166, mix(W_WIDE, W_REST, .10)), (180, mix(W_WIDE, W_SUN, .14))),
        "tp": T((0, 0), (20, 14), (36, 10), (54, 36), (62, 4), (70, -6), (90, 60), (118, 74), (128, -10), (138, 20), (146, 44), (150, 20), (160, 46), (180, 40)),
        "tc": T((0, 0), (56, 0), (64, 9), (78, 7), (90, -3), (118, -4), (128, 10), (140, 9), (146, 0)),
        "ty": T((0, 0), (14, 24), (26, -26), (38, 24), (54, 0), (90, 26), (118, 38), (130, 0), (146, 0), (162, -28), (180, -34)),
    }, False


ACTS = {"Idle": idle, "Walk": walk, "Fly": fly, "Attack": attack, "AkatsukiOtoshi": akatsuki}
for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
for n, fn in ACTS.items():
    N, C, loop = fn()
    action(n, N, C, loop, .6 if n == "Attack" else 1.0, n == "Attack")
print("WALK SPEED", WALK_CMS, "cm/s")
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_start, sc.frame_end = 0, 120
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
    f.write(data.replace(here, b"yokuryu.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "yokuryu.fbx"))
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "yokuryu_anim.blend"), copy=True)
