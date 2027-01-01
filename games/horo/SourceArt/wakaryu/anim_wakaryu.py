"""若龍ホロの動きを作り、wakaryu.fbx を書き出す。形と骨は wakaryu.blend のものをそのまま使う。

  blender --background wakaryu.blend --python anim_wakaryu.py [-- 出力先]

動き: Idle, Walk, Run, Attack（30fps）と、止まった姿の Stand。root は動かさない。
出力: wakaryu.fbx、wakaryu_anim.blend、anim_wakaryu_events.json（足が着くコマと、攻撃の節目のコマ）。
骨の解き方は翼龍（../yokuryu/anim_yokuryu.py）と同じ。

角度の向き（全体の軸）: x+ で前が下がる、z+ で左（+X）へ向く、y+ で左側が下がる。尾は x+ で上がり、y+ で刃が左へ寝る。
"""
import json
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
SCALE = 120 / 251.6                                     # build_wakaryu.py と同じ
PIV = Vector((0, -3, 92))                              # 体の重心。体の回転はここを中心にする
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


def basis(d, n):
    d = d.normalized()
    n = (n - d * n.dot(d)).normalized()
    return Matrix((d, n, d.cross(n))).transposed()


# ---------------------------------------------------------------- 骨を解く
REST_FEET = {"hl": (0, -49 * SCALE, 0), "hr": (0, 9 * SCALE, 0), "fl": (0, -18 * SCALE, 0), "fr": (0, 38 * SCALE, 0)}     # Stand の足の置き方
ZERO = {"pos": 3, "rot": 3, "s1": 3, "s2": 3, "s3": 3, "nl": 3, "nu": 3, "head": 3, "jaw": 1, "lid": 1, "tp": 1, "ty": 1,
        "air_h": 1, "air_f": 1, "cl": 3, "cr": 3, "sl": 3, "sr": 3, "tilt": 3, "nod": 3}
LAG = {"pos": 0, "rot": 0, "s1": .5, "s2": 1.0, "s3": 1.5, "nl": 2.2, "nu": 3.4, "head": 4.2, "nod": 1.0}
AX = (TIP["eyelid_l"] - HEAD["eyelid_l"]).normalized()


# 足の裏が床に入らないよう、足の頂点を調べる
_ob = bpy.data.objects["SK_Horo_Wakaryu"]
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
    if k[0] == "h" and f"thumb_{k[1]}" in PAW:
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
        return np.zeros(ZERO[n])
    e = lambda v, k=1.0: R(*(np.array(v) * k))
    D, P, move = {}, {}, {}
    pre = {}
    for b in ORDER:
        p = PAR[b]
        if p is None:
            D[b], P[b] = I3, HEAD[b].copy()
            continue
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p])
        if b == "pelvis":
            D[b] = e(c("tilt")) @ e(c("rot"))
            P[b] = PIV + Vector(c("pos")) + D[b] @ (HEAD[b] - PIV)
            move[b] = P[b] - HEAD[b]
            continue
        s = b[-1]
        if b in ("spine_01", "spine_02", "spine_03"):
            D[b] = D[p] @ e(c("s" + b[-1]))
        elif b.startswith("neck"):
            i = int(b[-1])
            D[b] = D[p] @ (e(c("nl", 1.6 + .5 * i), 1 / 3) if i <= 3 else e(c("nu", 1.6 + .5 * i), 1 / 2))
        elif b == "head":
            D[b] = e(c("nod" if "nod" in C else "head"))                           # 頭は全体の向きで決め、前を見すえる
        elif b == "jaw":
            D[b] = D[p] @ R(c("jaw")[0])
        elif b.startswith("eyelid"):
            m = 1 if s == "l" else -1
            ax = Vector((AX.x * m, AX.y, AX.z))
            D[b] = D[p] @ Matrix.Rotation(math.radians(-84 * m * c("lid")[0]), 3, ax)
        elif b.startswith("tail"):
            i = int(b[-1])
            D[b] = D[p] @ R(*C["tail"](f, i))
        elif b.startswith("clavicle"):
            D[b] = D[p] @ e(c("c" + s))
            move[b] = Vector(c("s" + s))                  # 肩甲骨は背の上をすべる
            P[b] = P[b] + D[p] @ move[b]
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
            if b in move or f == 0:
                pb.location = r.transposed() @ move[b] if b in move else (0, 0, 0)
                pb.keyframe_insert("location", frame=f, group=b)
    act.use_frame_range = True
    act.frame_start, act.frame_end, act.use_cyclic = 0, n, loop
    print("ACTION", name, n, "frames; foot out of reach (cm):", MISS)


# ---------------------------------------------------------------- 共通の姿
sin = lambda t: math.sin(2 * math.pi * t)
A = np.array


def smooth(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def foot(k, y=0, z=0, pitch=0, x=0, yaw=0, roll=0, curl=0):
    """Stand の置き場所からのずれ"""
    a = REST_FEET[k]
    return (a[0] + x, a[1] + y, z, pitch, yaw, roll, curl)


# 低く構えた Stand と同じ姿（build_wakaryu.py の CROUCH と首、尾の値）
_r = R(3.5)
LOW = Vector((0, -6, -11)) * SCALE + HEAD["pelvis"] - PIV - _r @ (HEAD["pelvis"] - PIV)
NL, HD = 14 / 3 * 3, 4.5
TAIL0 = {1: -3, 2: -2, 4: -3}


# ---------------------------------------------------------------- Idle
def idle():
    N = 105
    t = lambda f: f / N
    br = lambda f: sin(2 * t(f) - .05)
    # 落ち着きのない首。さっと向いて止まり、また向く
    look = T((0, 0), (16, 0), (21, 1), (38, .9), (43, .35), (52, .35), (58, -.8), (78, -.75), (84, 0), loop=N)
    nod = T((0, 0), (38, 0), (43, 1), (52, 1), (58, 0), loop=N)
    blink = T((0, 0), (17, 0), (19, 1), (22, 0), (55, 0), (57, 1), (60, 0), (64, 0), (66, .9), (69, 0), loop=N)
    flick = T((0, 0), (60, 0), (67, 1), (74, -.45), (82, .15), (92, 0), loop=N)      # 刃先のひと振り
    turn = T((0, 0), (12, .1), (34, 1), (48, 1), (66, -.55), (84, -.45), loop=N)        # 尾のひねり。刃の面を見せる
    return N, {
        "pos": lambda f: A(tuple(LOW)) + A((1.5 * sin(t(f)) + 1.0 * look(f)[0], .8 * sin(t(f) + .2), -.4 + 1.0 * br(f))),
        "rot": lambda f: A((3.5 - .8 * br(f), 1.2 * sin(t(f)), 1.5 * sin(t(f) + .1))),
        "s2": lambda f: A((-1.6 * br(f), 0, 2.0 * look(f)[0])),
        "s3": lambda f: A((-2.4 * br(f), 0, 3.0 * look(f)[0])),
        "nl": lambda f: A((NL + 3.4 * br(f) + 7 * nod(f)[0], 0, 13 * look(f)[0])),
        "nu": lambda f: A((1.5 * br(f) - 4 * nod(f)[0], 0, 12 * look(f)[0])),
        "head": lambda f: A((HD + 1.6 * br(f - 4) + 5 * nod(f)[0], 7 * look(f)[0] - 7 * nod(f)[0], 38 * look(f)[0])),
        "lid": lambda f: A((.06 + .84 * blink(f)[0],)),
        "jaw": lambda f: A((1.5 + 1.8 * br(f - 6),)),
        "sl": lambda f: A((0, 0, .5 * br(f))), "sr": lambda f: A((0, 0, .5 * br(f))),
        "tail": lambda f, i: (TAIL0.get(i, 0) + 1.6 * sin(t(f) - .05 * i + .3),
                              (11 if i <= 4 else 2) * turn(f - 1.2 * i)[0],
                              (2.6 + .35 * i) * sin(t(f) - .055 * i) + (1.0 + .9 * i) * flick(f - 1.1 * i)[0]),
    }, True, 1.0


# ---------------------------------------------------------------- Walk
WALK_N, WALK_CMS, WALK_DUTY = 30, 110, .62
WALK_ON = {"fl": 0, "hl": .25, "fr": .50, "hr": .75}      # 足が着く時刻（1周を1とする）


def walk():
    N = WALK_N
    st = WALK_CMS / FPS * N * WALK_DUTY                   # 足がすべらない歩幅
    t = lambda f: f / N

    def step(k):
        h = k[0] == "h"
        m = 1 if k[1] == "l" else -1

        def g(f):
            u = (t(f) - WALK_ON[k]) % 1
            c = .5 if h else -6.5                         # 肩と腰の真下より少し前に着き、後ろへ抜ける
            if u < WALK_DUTY:
                q = u / WALK_DUTY
                p = 40 * smooth((q - .62) / .38) if h else 32 * smooth((q - .66) / .34)
                return A((-m * 4.5, c - st / 2 + st * q, 0, p, 0, 0, 0))
            q = (u - WALK_DUTY) / (1 - WALK_DUTY)
            y = c + st / 2 - st * (q * .30 + .70 * smooth(q)) - 2.5 * math.sin(math.pi * q) * q
            z = (15 if h else 11) * math.sin(math.pi * q ** .80) ** 1.1
            return A((-m * 4.5 + m * 2 * math.sin(math.pi * q), y, z, float(PIT[h](q)[0]), 0, 0, float(CUR(q)[0]) * (1.0 if h else .75)))
        return g
    PIT = {True: T((0, 40), (.32, 82), (.68, 26), (.9, -8), (1, 0)), False: T((0, 32), (.32, 54), (.70, 14), (.9, -8), (1, 0))}
    CUR = T((0, 0), (.30, 66), (.62, 34), (.88, -12), (1, 0))
    two = lambda f, p: sin(2 * (t(f) - p))
    one = lambda f, p: sin(t(f) - p)
    # 肩甲骨。体重を受けている間は背より高く突き上がり、足が前へ出る間は下がって前へすべる
    mid = {"l": WALK_ON["hl"] + WALK_DUTY / 2 - .25, "r": WALK_ON["hr"] + WALK_DUTY / 2 - .25}
    return N, {
        "pos": lambda f: A((1.8 * one(f, .92), .8 * two(f, .1), -8.0 - 1.2 * two(f, .02))),
        "rot": lambda f: A((2.5 + 1.6 * two(f, .20), 4.5 * one(f, .38), 6.0 * one(f, .78))),
        "s1": lambda f: A((0, -2.5 * one(f, .38), -6.0 * one(f, .78))),
        "s2": lambda f: A((-1.4 * two(f, .1), -3.5 * one(f, .40), -6.5 * one(f, .78))),
        "s3": lambda f: A((1 + 2.4 * two(f, .32), 5.0 * one(f, .60), -3.0 * one(f, .80))),
        "nl": lambda f: A((20 - 4.5 * two(f, .30), -4 * one(f, .60), 6.0 * one(f, .80))),
        "nu": lambda f: A((-3 - 2.5 * two(f, .30), 0, 4.0 * one(f, .82))),
        "head": lambda f: A((6 + 1.4 * two(f, .4), 1.5 * one(f, .70), 1.0 * one(f, .9))),
        "sl": lambda f: A((0, -2.2 * one(f, mid["l"] - .5), 3.6 * one(f, mid["l"]))), "sr": lambda f: A((0, -2.2 * one(f, mid["r"] - .5), 3.6 * one(f, mid["r"]))),
        "cl": lambda f: A((9 * one(f, mid["l"] + .25), 0, 0)), "cr": lambda f: A((9 * one(f, mid["r"] + .25), 0, 0)),
        "lid": lambda f: A((.16,)), "jaw": lambda f: A((1.5,)),
        **{k: step(k) for k in LIMB},
        "tail": lambda f, i: (TAIL0.get(i, 0) + 1.0 + 1.4 * two(f, .05 * i), (4.5 if i <= 4 else 0) * one(f, .30 + .06 * i), (3.0 + .7 * i) * one(f, .30 + .07 * i)),
    }, True, 1.0


# ---------------------------------------------------------------- Run
RUN_N, RUN_CMS = 16, 800
RUN_ON = {"fr": (0, 3.4), "fl": (1, 3.4), "hr": (7, 3.3), "hl": (8.5, 3.3)}      # 着くコマと、着いている長さ。4.4–7 と 11.8–16 は4本とも浮く


def run():
    N = RUN_N
    v = RUN_CMS / FPS

    def step(k):
        on, du = RUN_ON[k]
        h = k[0] == "h"
        m = 1 if k[1] == "l" else -1
        st = v * du
        land = (-37 if h else -60) + (-3 if k in ("hl", "fl") else 0)          # Stand の骨の位置からのずれ
        off = land + st
        sw = N - du
        if h:                                             # 抜けた足を胸の下へたたみ、前へ大きく投げ出す
            path = T((0, (off, 0, 50, 0)), (.16, (off + 9, 15, 92, 62)), (.40, (2, 28, 112, 96)), (.60, (-30, 40, 66, 66)), (.79, (land - 28, 40, 24, 22)), (.90, (land - 22, 20, 2, -4)), (1, (land, 0, 0, 0)))
        else:                                             # 後ろへ伸びきってから、腹の下へ引きつける
            path = T((0, (off, 0, 50, 0)), (.13, (off + 25, 13, 92, 42)), (.30, (off + 17, 33, 106, 74)), (.56, (-10, 34, 66, 62)), (.80, (land - 14, 19, 8, 12)), (.93, (land - 8, 6, -8, -10)), (1, (land, 0, 0, 0)))

        def g(f):
            u = (f - on) % N
            if u <= du:
                q = u / du
                return A((-m * (5 if h else 4), land + st * q, 0, 50 * smooth((q - .40) / .60), 0, 0, 0))
            y, z, p, c = path((u - du) / sw)
            return A((-m * (5 if h else 4), y, z, p, 0, 0, c))
        return g
    L = lambda *ks: T(*ks, loop=N)
    bal = L((0, -20), (2.4, -8), (5.6, 7), (8.6, 12), (11, 3), (14, -19))     # 腰の傾き。尾は逆へ曲げて、後ろへ流したままにする
    # 背骨: 0 前後で丸まり（腰を巻きこむ）、5.5 で伸びきる
    return N, {
        "pos": L((0, (0, 1, -8)), (2.4, (0, 2, -14)), (5.2, (0, -3, 0)), (7, (0, -3, -11)), (9.6, (0, 1, -14)), (13.6, (0, 2, 4))),
        "rot": L((0, (-20, 0, 2)), (2.4, (-8, 0, 1)), (5.6, (7, 0, -2)), (8.6, (12, 0, -2)), (11, (3, 0, 0)), (14, (-19, 0, 2))),
        "s1": L((0, (16, 0, 0)), (3, (3, 0, 0)), (6, (-9, 0, 0)), (9, (-4, 0, 0)), (13.5, (17, 0, 0))),
        "s2": L((0, (19, 0, 0)), (3, (4, 0, 0)), (5.5, (-10, 0, 0)), (7.5, (-5, 0, 0)), (9, (-4, 0, 0)), (13.5, (20, 0, 0))),
        "s3": L((0, (9, 0, 0)), (3, (0, 0, 0)), (5.5, (-9, 0, 0)), (7.5, (-2, 0, 0)), (9, (0, 0, 0)), (13.5, (10, 0, 0))),
        "nl": L((0, (6, 0, 0)), (3, (20, 0, 0)), (6, (42, 0, 0)), (9.5, (26, 0, 0)), (13.5, (2, 0, 0))),
        "nu": L((0, (-4, 0, 0)), (6, (4, 0, 0)), (10, (-4, 0, 0))),
        "head": L((0, (5, 0, 1)), (6, (-2, 0, -1)), (10, (8, 0, 0))),
        "jaw": L((0, 9), (5, 15), (11, 6)), "lid": lambda f: A((.16,)),
        "sl": L((0, (0, 0, -1)), (5.5, (0, -5, -1)), (9.8, (0, 0, 3.5)), (12, (0, 3, 1))), "sr": L((0, (0, 0, -1)), (5, (0, -5, -1)), (8.6, (0, 0, 3.5)), (11, (0, 3, 1))),
        "cl": L((0, (0, 0, 0)), (6.5, (-16, 0, 0)), (12, (14, 0, 0))), "cr": L((0, (0, 0, 0)), (5.5, (-16, 0, 0)), (10.8, (14, 0, 0))),
        **{k: step(k) for k in LIMB},
        # 尾は後ろへ流れ、うねりと左右の振りでかじを取る
        "tail": lambda f, i: ((-1, -2, -6, -12, -17, -17, -18, -17, -13, -8)[i - 1] - (.7 * bal(f - .4 * i)[0] if i <= 2 else 0) + 3.0 * sin(f / N - .07 * i - .05), (7 if i <= 4 else 0) * sin(f / N - .05 * i + .2), (1.5 + .55 * i) * sin(f / N - .08 * i + .15)),
    }, True, .35


# ---------------------------------------------------------------- Attack
ATTACK = {"dig1_hit": 6, "dig1_end": 11, "dig2_hit": 15, "dig2_end": 20, "takeoff": 24, "slash_start": 25, "slash_hit": 29, "slash_end": 33, "land": 34, "hop_back": 41, "settle": 46}
BEAT = (0, 5, 9, 13, 17, 22, 23, 27, 31, 32, 39, 44, 50)      # 下の attack の中での同じ節目の時刻。かく所をゆっくりにする


def attack():
    """左の前足で二度かき、沈んで前へ飛び、空中で左へひと回りして尾の刃で斬る。着地して、うしろへ跳んで戻る"""
    N, F = 50, foot
    S = lambda k: F(k)
    p0 = A(tuple(LOW))
    P_ = lambda x, y, z: tuple(p0 + A((x, y, z)))
    FWD = -95                                             # 飛び込みの長さ
    air = lambda y, z, p, x, c: (x, y, z, p, 0, 0, c)
    gone = lambda k, y=0, x=0, **kw: F(k, FWD + y, kw.get("z", 0), kw.get("p", 0), x, kw.get("yaw", 0), 0, kw.get("c", 0))
    curl = T((0, 0), (19, 0), (24, 1), (30, 1), (34, .75), (37, .45), (42, 0), (50, 0))             # 尾を寝かせて刃を斬る面に合わせる度合い
    tp = T((0, 0), (4, 1.5), (18, 2), (22, 3), (25, -1.5), (28, -1.5), (32, 1), (37, 2.5), (45, 0), (50, 0))
    ty = T((0, 0), (5, 3), (9, -2), (13, 3), (18, -2), (22, 5), (25, 6), (28, 2), (31.5, -5), (35.5, 7), (39.5, -3), (42.5, 1), (45, 0), (50, 0))

    lay = T((0, 0), (19, 0), (24, 1), (31.5, 1), (35.5, -.55), (39.5, .22), (43.5, 0), (50, 0))     # 尾を左へ寝かせる度合い。着地のあと、勢いで右へ振れて戻る
    face = T((0, 0), (23.5, 0), (25.5, 1), (29, 1), (31, 0), (50, 0))                       # 当たりの前後で刃をひねり、面を見せる

    def tail(f, i):
        c = curl(f - .25 * i)[0]
        return (TAIL0.get(i, 0) + c * (10, 8, 2, -12, -17, -15, -15, -15, -15, -12)[i - 1] + tp(f - .6 * i)[0], lay(f - .25 * i)[0] * (32, 32, 26, 0, 0, 0, 0, 0, 0, 0)[i - 1] + (13 * face(f)[0] if i in (6, 7) else 0), ty(f - .5 * i)[0])
    C = {
        "pos": T((0, P_(0, 0, 0)), (3, P_(-4, 5, 6)), (5, P_(5, -6, -8)), (9, P_(5, 1, -13)), (11, P_(-4, 5, 3)), (13, P_(6, -7, -10)), (17, P_(5, 3, -16)), (20, P_(0, 13, -15)), (22, P_(0, -4, -2)),
                 (24, P_(0, -44, 24)), (27, P_(0, -82, 33)), (30, P_(0, FWD, 17)), (32, P_(0, FWD - 2, -7)), (34.3, P_(0, FWD - 5, -25)), (36, P_(0, FWD - 3, -25)), (38.5, P_(0, FWD + 2, -13)), (41.5, P_(0, -48, 9)), (44, P_(0, -4, -6)), (46, P_(0, 1, -5)), (50, P_(0, 0, 0))),
        "rot": T((0, (3.5, 0, 0)), (3, (-4, -6, 2)), (5, (9, 6, -1)), (9, (10, 7, -4)), (11, (-2, -5, 2)), (13, (11, 7, -1)), (17, (12, 8, -5)), (20, (0, 0, -16)), (22, (-13, 0, -10)),
                 (23.5, (-9, 0, 30)), (27, (-2, 0, 180)), (30, (0, 0, 318)), (32, (4, 0, 354)), (34.3, (8, 0, 367)), (38, (3, 0, 361)), (41, (-6, 0, 360)), (44, (6, 0, 360)), (50, (3.5, 0, 360))),
        "tilt": T((0, (0, 0, 0)), (21, (0, 0, 0)), (25, (9, 8, 0)), (27, (11, 10, 0)), (29, (6, 8, 0)), (32, (0, 1, 0)), (35, (0, 0, 0)), (50, (0, 0, 0))),
        "s1": T((0, (0, 0, 0)), (20, (3, 0, -5)), (23, (-4, 0, 8)), (27, (2, 0, 14)), (31, (2, 0, 2)), (36, (0, 0, 0)), (50, (0, 0, 0))),
        "s2": T((0, (0, 0, 0)), (3, (-5, 0, 0)), (5, (6, 0, 2)), (9, (8, 0, -4)), (11, (-4, 0, 1)), (13, (8, 0, 2)), (17, (9, 0, -5)), (20, (4, 0, -8)), (23, (-5, 0, 10)), (27, (4, 0, 16)), (31, (3, 0, 2)), (35, (4, 0, 0)), (50, (0, 0, 0))),
        "s3": T((0, (0, 0, 0)), (3, (-7, 0, 0)), (5, (8, 0, 2)), (9, (10, 0, -5)), (11, (-6, 0, 1)), (13, (10, 0, 2)), (17, (11, 0, -6)), (20, (3, 0, -8)), (23, (-6, 0, 10)), (27, (4, 0, 16)), (31, (2, 0, 2)), (35, (5, 0, 0)), (50, (0, 0, 0))),
        "nl": T((0, (NL, 0, 0)), (3, (6, 0, 2)), (6, (30, 0, 5)), (9, (32, 0, 0)), (11, (12, 0, 3)), (14, (34, 0, 5)), (17, (34, 0, 0)), (20, (26, 0, -10)), (23, (4, 0, 14)), (27, (10, 0, 30)), (31, (14, 0, 6)), (35, (22, 0, 0)), (50, (NL, 0, 0))),
        "nu": T((0, (0, 0, 0)), (6, (6, 0, 3)), (17, (4, 0, 0)), (20, (-10, 0, -8)), (27, (0, 0, 20)), (32, (-4, 0, 0)), (50, (0, 0, 0))),
        "nod": T((0, (HD, 0, 0)), (3, (0, 0, 2)), (6, (22, -6, 5)), (9, (22, -6, -2)), (11, (8, 0, 3)), (14, (24, -6, 5)), (17, (20, -6, -3)), (20, (0, 0, -4)), (23, (-6, 4, 60)), (27, (-2, 8, 262)), (30, (2, 0, 352)), (32, (8, 0, 360)), (35, (2, 0, 360)), (50, (HD, 0, 360))),
        "jaw": T((0, 2), (18, 3), (22, 8), (25, 26), (30, 24), (33, 6), (50, 2)), "lid": T((0, .06), (6, .32), (20, .28), (24, 0), (34, .12), (50, .06)),
        "sl": T((0, (0, 0, 0)), (3, (0, -2, 1)), (5, (0, -1, 2)), (9, (0, 2, 4)), (11, (0, -2, 1)), (13, (0, -1, 3)), (17, (0, 2, 5)), (21, (0, 0, 0)), (32, (0, 0, 0)), (34, (0, 0, 4)), (39, (0, 0, 1)), (50, (0, 0, 0))),
        "sr": T((0, (0, 0, 0)), (17, (0, 0, 2)), (21, (0, 0, 0)), (32, (0, 0, 0)), (34, (0, 0, 4)), (39, (0, 0, 1)), (50, (0, 0, 0))),
        "air_h": T((0, 0), (20.5, 0), (23, 1), (29.5, 1), (32, 0), (50, 0)), "air_f": T((0, 0), (22, 0), (24, 1), (29.5, 1), (32, 0), (50, 0)),
        "hl": T((0, S("hl")), (3, F("hl", -7, 23, 58, -1, curl=52)), (5, F("hl", -11, 0, 2, -1)), (6, F("hl", -9, 0, 8, -1, curl=4)), (9, F("hl", 17, 0, 44, -1, curl=14)), (11, F("hl", -2, 25, 70, -1, curl=62)), (13, F("hl", -12, 0, 2, -1)), (14, F("hl", -9, 0, 10, -1, curl=5)),
                (17, F("hl", 20, 0, 46, -1, curl=16)), (19, F("hl", 8, 6, 30, 0, curl=20)), (20.5, F("hl", 8, 0, 20)), (23.5, air(-8, 18, 50, 2, 50)), (27, air(4, 24, 78, 5, 80)), (29.5, air(-10, 10, 24, 2, 20)), (32, gone("hl", 4)), (38.5, gone("hl", 4)),
                (40, gone("hl", 16, z=10, p=50, c=40)), (42, F("hl", -22, 12, 30, curl=24)), (44, S("hl")), (50, S("hl"))),
        "hr": T((0, S("hr")), (20.5, S("hr")), (23.5, air(-4, 16, 56, -2, 56)), (27, air(10, 22, 82, -5, 84)), (29.5, air(-2, 10, 26, -2, 20)), (32, gone("hr", -4)), (38.5, gone("hr", -4)),
                (40, gone("hr", 10, z=10, p=50, c=40)), (42, F("hr", -24, 12, 30, curl=24)), (44, S("hr")), (50, S("hr"))),
        "fl": T((0, S("fl")), (20, S("fl")), (22, F("fl", 0, 0, 38)), (24.5, air(30, 4, 78, 3, 50)), (27, air(14, 12, 60, 6, 60)), (30, air(-6, 6, 20, 2, 10)), (32, gone("fl", -5, z=6, p=8)), (33, gone("fl", 0)), (37.5, gone("fl", 0)), (39.5, gone("fl", 0, p=30)),
                (41.5, F("fl", -46, 12, 30, curl=24)), (44, F("fl", 0, 2, 6)), (45, S("fl")), (50, S("fl"))),
        "fr": T((0, S("fr")), (20, S("fr")), (22, F("fr", 0, 0, 44)), (24.5, air(36, 2, 84, -3, 54)), (27, air(20, 10, 62, -6, 60)), (30, air(0, 6, 20, -2, 10)), (32, gone("fr", -5, z=6, p=8)), (33, gone("fr", 0)), (37.5, gone("fr", 0)), (39.5, gone("fr", 0, p=34)),
                (41.5, F("fr", -46, 12, 30, curl=24)), (44, F("fr", 0, 2, 6)), (45, S("fr")), (50, S("fr"))),
        "tail": tail,
    }
    beat = pchip((0, *ATTACK.values(), N), A(BEAT, float)[:, None])
    return N, {k: (lambda f, *i, g=g: g(float(beat(f)[0]), *i)) for k, g in C.items()}, False, .5


ACTS = {"Idle": idle, "Walk": walk, "Run": run, "Attack": attack}
FOOT = {"hl": "front_l", "hr": "front_r", "fl": "hind_l", "fr": "hind_r"}


def events():
    """足が着くコマ。UE で赤い足跡を出すのに使う。bone は足の位置を取る骨"""
    bone = {"hl": "hand_l", "hr": "hand_r", "fl": "foot_l", "fr": "foot_r"}
    hit = lambda fs: [{"frame": round(f, 2), "foot": FOOT[k], "bone": bone[k]} for f, k in sorted(fs)]
    out = {"fps": FPS, "note": "frame は 0 始まり。足跡の位置は bone の先（tail）の真下。root は動かないので、Walk と Run は speed_cm_s で前へ進める",
           "Stand": {"frames": 1, "loop": False, "footsteps": []}, "Idle": {"frames": 105, "loop": True, "footsteps": []}}
    out["Walk"] = {"frames": WALK_N, "loop": True, "speed_cm_s": WALK_CMS, "footsteps": hit([(WALK_ON[k] * WALK_N, k) for k in LIMB]),
                   "lift": hit([((WALK_ON[k] + WALK_DUTY) % 1 * WALK_N, k) for k in LIMB])}
    out["Run"] = {"frames": RUN_N, "loop": True, "speed_cm_s": RUN_CMS, "footsteps": hit([(RUN_ON[k][0], k) for k in LIMB]),
                  "lift": hit([(sum(RUN_ON[k]), k) for k in LIMB]), "airborne": [[4.4, 7], [11.8, 16]]}
    a = ATTACK
    out["Attack"] = {"frames": 50, "loop": False, "pelvis_forward_cm": 95, "events": a,
                     "footsteps": hit([(a["dig1_hit"], "hl"), (a["dig2_hit"], "hl"), (a["land"], "hl"), (a["land"], "hr"), (a["land"] + 1, "fl"), (a["land"] + 1, "fr"),
                                       (a["settle"], "hl"), (a["settle"], "hr"), (a["settle"] + 1, "fl"), (a["settle"] + 1, "fr")])}
    return out


for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
for n, fn in ACTS.items():
    N, C, loop, lag = fn()
    action(n, N, C, loop, lag, n == "Attack")
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_start, sc.frame_end = 0, 105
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
    f.write(data.replace(here, b"wakaryu.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "wakaryu.fbx"))
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "wakaryu_anim.blend"), copy=True)
with open(os.path.join(DEST, "anim_wakaryu_events.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(events(), f, ensure_ascii=False, indent=1)
