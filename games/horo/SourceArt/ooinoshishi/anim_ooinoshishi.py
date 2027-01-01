"""岩牙の大猪の動きを作り、ooinoshishi.fbx を書き出す。形と骨は ooinoshishi.blend のものをそのまま使う。

  blender --background ooinoshishi.blend --python anim_ooinoshishi.py [-- 出力先]

build_ooinoshishi.py を実行し直すと FBX は Stand だけに戻る。その後に、これを実行する。
動き: Idle, Walk, TuskDig, RockToss, ChargeStart / ChargeLoop / ChargeStop, StuckIn / StuckLoop / StuckOut, Down, Awaken（30fps）と、止まった姿の Stand。
root は動かさない。前へ進む動きは、進んだ長さを anim_ooinoshishi_events.json に書く。
出力: ooinoshishi.fbx、ooinoshishi_anim.blend、anim_ooinoshishi_events.json。

向き: 正面 +X、左 +Y。角度（全体の軸）は x+ で右へ傾く（左が上がる）、y+ で前へうつむく、z+ で左を向く。
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.dirname(os.path.abspath(__file__))
FPS = 30
rig = bpy.data.objects["Armature"]
ob = bpy.data.objects["SK_Boss_Ooinoshishi"]
arm = rig.data
sc = bpy.context.scene
sc.render.fps = FPS
I3 = Matrix.Identity(3)
HEAD = {b.name: b.head_local.copy() for b in arm.bones}
TIP = {b.name: b.tail_local.copy() for b in arm.bones}
REST = {b.name: b.matrix_local.to_3x3() for b in arm.bones}
PAR = {b.name: b.parent.name if b.parent else None for b in arm.bones}
ORDER = [b.name for b in arm.bones]
A = np.array
R = lambda x=0, y=0, z=0: Euler([math.radians(a) for a in (x, y, z)], "XYZ").to_matrix()
PIV = Vector((-10, 0, 180))                            # 体の回転の中心
LEGS = {"fl": ("upperarm_l", "lowerarm_l", "hand_l", "hoof_l", "spine_03"), "fr": ("upperarm_r", "lowerarm_r", "hand_r", "hoof_r", "spine_03"),
        "rl": ("thigh_l", "calf_l", "foot_l", "toes_l", "pelvis"), "rr": ("thigh_r", "calf_r", "foot_r", "toes_r", "pelvis")}
STAND = {"fl": -12, "fr": 114, "rl": 30, "rr": -28}     # 立ち姿の足の置き場所（骨の元の位置からの前後のずれ）
TORSO = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "thigh_l", "thigh_r")


# ---------------------------------------------------------------- 時間の線
def smooth(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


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
        return (ys[i] * (1 + 2 * s) * (1 - s) ** 2 + m[i] * H * s * (1 - s) ** 2 + ys[i + 1] * s * s * (3 - 2 * s) + m[i + 1] * H * s * s * (s - 1))
    return f


def K(*ks, loop=0):
    """(コマ, 値) の列を線にする。loop はくり返しの長さ"""
    ks = [(f, np.atleast_1d(A(v, float))) for f, v in ks]
    if loop:
        ks = ks[:-1] if ks[-1][0] - ks[0][0] >= loop else ks
        ks = [(f - loop, v) for f, v in ks] + ks + [(f + loop, v) for f, v in ks]
        g = pchip(*zip(*ks))
        return lambda t: g(t % loop)
    return pchip(*zip(*ks))


sin = lambda t: math.sin(2 * math.pi * t)


def basis(d, n):
    d = d.normalized()
    n = (n - d * n.dot(d)).normalized()
    return Matrix((d, n, d.cross(n))).transposed()


# ---------------------------------------------------------------- 頂点。床との当たりを数で調べる
_nm = {g.index: g.name for g in ob.vertex_groups}
CO = A([v.co[:] for v in ob.data.vertices])
WG = np.zeros((len(CO), len(ORDER)), np.float32)
_ix = {n: i for i, n in enumerate(ORDER)}
for _v in ob.data.vertices:
    for _g in _v.groups:
        _n = _nm[_g.group]
        WG[_v.index, _ix["head" if _n.startswith(("brow", "lid")) else _n]] = _g.weight      # 眉とまぶたは、床との当たりでは頭と同じ
WG /= WG.sum(1, keepdims=True)
DOM = A(ORDER)[WG.argmax(1)]
PAW = {b: CO[DOM == b] - A(HEAD[b]) for l in LEGS.values() for b in l[2:4]}


def skin(D, P, idx):
    """骨の姿から、頂点の位置を出す"""
    out = np.zeros((len(idx), 3))
    for i, b in enumerate(ORDER):
        w = WG[idx, i]
        k = w > 0
        if k.any():
            out[k] += w[k, None] * ((CO[idx[k]] - A(HEAD[b])) @ A(D[b]).T + A(P[b]))
    return out


SUB = {"torso": np.flatnonzero(np.isin(DOM, TORSO))[::5], "head": np.flatnonzero(np.isin(DOM, ("head", "snout", "jaw")))[::4]}
SUB["muzzle"] = np.flatnonzero(np.isin(DOM, ("head", "snout", "jaw")))[::3]


# ---------------------------------------------------------------- 足。置いた場所は地面に止まったまま
class Feet:
    """足の置き方。plants: 足ごとの (着くコマ, 離れるコマ, 置く所の前後, 左右のずれ)。前後は地面の上の位置で、root が進んだ長さ X(f) を引いて使う"""

    def __init__(s, plants, X=lambda f: 0.0, loop=0, stride=0, lift=16, roll=30, rollf=9, curl=1.0):
        s.X, s.lift, s.roll, s.rollf, s.curl = X, lift, roll, rollf, curl
        s.pl, s.plants = {}, plants
        for k, v in plants.items():
            v = [(*p, 0)[:4] for p in v]
            if loop:
                v = [(a + n * loop, b + n * loop, x + n * stride, y) for n in (-2, -1, 0, 1, 2) for a, b, x, y in v]
            s.pl[k] = sorted(v)

    def __call__(s, k, f):
        v = s.pl[k]
        i = max([j for j, p in enumerate(v) if p[0] <= f + 1e-6], default=0)
        on, off, x, y = v[i]
        side = 1 if k[1] == "l" else -1
        if f <= off or i == len(v) - 1:
            last = i == len(v) - 1
            n = min(s.rollf, (off - on) * .4)
            p = 0 if last else s.roll * smooth((f - off + n) / n)
            return x - s.X(f), y * side, 0, p, 0, True
        on2, _, x2, y2 = v[i + 1]
        T_ = on2 - off
        q = (f - off) / T_
        e = .5
        va, vb = -(s.X(off + e) - s.X(off - e)) * T_, -(s.X(on2 + e) - s.X(on2 - e)) * T_       # 離れる時と着く時は、地面と同じ速さ
        a, b = x - s.X(off), x2 - s.X(on2)
        xx = a * (1 + 2 * q) * (1 - q) ** 2 + .7 * va * q * (1 - q) ** 2 + b * q * q * (3 - 2 * q) + .7 * vb * q * q * (q - 1)
        g = lambda *ks: float(K(*ks)(q)[0])
        r = s.roll
        z = s.lift * (1.25 if k[0] == "f" else 1) * math.sin(math.pi * q ** .85) ** 1.1
        return xx, (y * (1 - q) + y2 * q) * side, z, g((0, r), (.3, r * 1.75), (.7, r * .5), (.9, -5), (1, 0)), s.curl * g((0, 0), (.3, r * 1.5), (.65, r * .7), (.9, -6), (1, 0)), False


def paw_low(k, tgt, rot, flat):
    en, ho = LEGS[k][2:4]
    return tgt.z + min((PAW[en] @ A(rot[2])).min(), (rot @ (HEAD[ho] - HEAD[en])).z + (PAW[ho] @ A(flat[2])).min())


# ---------------------------------------------------------------- 骨を解く
SIZE = {"pos": 3, "rot": 3, "s1": 3, "s2": 3, "s3": 3, "neck": 3, "head": 3, "snout": 1, "jaw": 1, "ear": 2, "cl": 1, "cr": 1, "tuskw": 1, "tuskz": 2, "pinw": 1, "pin": 2, "flex": 1, "reach": 1, "air": 1, "bodyz": 1, "sink": 1, "headz": 1, "brow": 1, "lid": 1}
# 表情の骨が回る軸。眉は顔の横を向く軸で、正の角度で目じりの側が下がる。まぶたは目の玉の左右の軸で、正の角度で閉じる（LID_SHUT で閉じきる）
FACE, LID_SHUT = {}, 104
_f, _u = Vector((math.cos(math.radians(16)), 0, -math.sin(math.radians(16)))), Vector((math.sin(math.radians(16)), 0, math.cos(math.radians(16))))
for _s, _m in (("l", 1), ("r", -1)):
    _w = lambda v: Vector((v.x, v.y * _m, v.z))
    _t = _w(_f + _u * .95 - Vector((0, .2, 0))).normalized()
    _a = _w(_f * .45 + Vector((0, 1, 0))).cross(_w(_u * 8.6 - _f * 2 + Vector((0, 2.5, 0))))
    FACE[f"lid_{_s}"] = -_t if _t.dot(_a) > 0 else _t
    FACE[f"brow_{_s}"] = Vector((.394, .912 * _m, -.113)).normalized() * -_m
LAG = {"s1": .4, "s2": .7, "s3": 1.0, "neck": 1.6, "head": 2.2}
TUSKS = [b for b in ORDER if b.startswith("tusk")]


def solve(C, feet, f, lag=1.0, loop=0):
    def c(n):
        t = f - LAG.get(n, 0) * lag
        return np.atleast_1d(C[n](t)) if n in C else np.zeros(SIZE[n])
    e = lambda v, k=1.0: R(*(A(v) * k))
    hd, pos, trunk = A(c("head"), float), A(c("pos"), float), {}

    reach, flex = float(c("reach")[0]), R(0, c("flex")[0])      # 首を前へ伸ばす長さ、牙を根元で前へ倒す角度

    def body(hd, pos, nk=0.0, tilt=0.0):
        """体の軸と頭"""
        nv = A(c("neck"), float) + A((0, nk, 0))
        D, P = {"root": I3}, {"root": HEAD["root"].copy()}
        D["pelvis"] = e(c("rot"))
        P["pelvis"] = PIV + Vector(pos) + D["pelvis"] @ (HEAD["pelvis"] - PIV)
        for b, r in (("spine_01", e(c("s1"))), ("spine_02", e(c("s2"))), ("spine_03", e(c("s3"))), ("neck_01", e(nv, .5)), ("neck_02", e(nv, .5))):
            D[b] = D[PAR[b]] @ r
            P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]] + (Vector((reach / 2, 0, 0)) if b == "neck_02" else Vector()))
        D["head"] = R(tilt) @ e(hd)                     # 頭は全体の向きで決める。tilt は左右の牙の高さをそろえる傾き
        P["head"] = P["neck_02"] + D["neck_02"] @ (HEAD["head"] - HEAD["neck_02"] + Vector((reach / 2, 0, 0)))
        for b in TUSKS:
            D[b], P[b] = D["head"] @ flex, P["head"] + D["head"] @ (HEAD[b] - HEAD["head"])
        return D, P
    tips = lambda D, P: [P[b] + D[b] @ (TIP[b] - HEAD[b]) for b in TUSKS]
    bz = float(c("bodyz")[0])
    if bz > 0:                                          # 倒れた体を、床の上にのせる
        D, P = body(hd, pos)
        for b in ("clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "thigh_l", "thigh_r", "lowerarm_l", "lowerarm_r", "calf_l", "calf_r"):
            D[b] = D[PAR[b]]
            P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]])
        for b in ORDER:
            if b not in D:
                D[b], P[b] = D["spine_03"], P["spine_03"] + D["spine_03"] @ (HEAD[b] - HEAD["spine_03"])
        pos[2] += bz * (-float(c("sink")[0]) - skin(D, P, SUB["torso"])[:, 2].min())
    tw, pw, bend, tilt = float(c("tuskw")[0]), float(c("pinw")[0]), 0.0, 0.0
    if tw > 0:                                          # 左右の牙の先を、決めた深さに合わせる（頭の傾きと、首の曲げで）。pin は牙の先の前後と左右
        h1, p1 = hd.copy(), pos.copy()
        tz, pin = c("tuskz"), c("pin")
        n = 4 if pw > 0 else 2

        def err(u):
            a, b = tips(*body(h1, p1 + A((u[2], u[3], 0) if n == 4 else (0, 0, 0)), u[1], u[0]))
            r = [a.z - tz[0], b.z - tz[1]]
            return A(r + ([(a.x + b.x) / 2 - pin[0], (a.y + b.y) / 2 - pin[1]] if n == 4 else []))
        u = np.zeros(n)
        for _ in range(8):
            r0 = err(u)
            if abs(r0).max() < .05:
                break
            J = A([(err(u + d) - r0) / .2 for d in np.eye(n) * .2]).T
            u -= np.clip(np.linalg.lstsq(J, r0, rcond=None)[0], -25, 25)
        tilt = float(u[0]) * tw
        bend = float(u[1]) * tw
        if n == 4:
            pos = pos + A((u[2], u[3], 0)) * pw
    if "headz" not in C:                                # 鼻と頬が床より下がる時は、首で持ち上げる
        for _ in range(5):
            D, P = body(hd, pos, bend, tilt)
            D["snout"] = D["jaw"] = D["head"]
            for b in ("snout", "jaw"):
                P[b] = P["head"] + D["head"] @ (HEAD[b] - HEAD["head"])
            for b in ORDER:
                if b not in D:
                    D[b], P[b] = D["neck_02"], P["neck_02"] + D["neck_02"] @ (HEAD[b] - HEAD["neck_02"])
            low = -2 - skin(D, P, SUB["muzzle"])[:, 2].min()
            if low < .1:
                break
            bend -= min(low * .9, 25)
    hz = float(c("headz")[0])
    if hz > 0:                                          # 頭を床に下ろす
        lo, hi = -48.0, 70.0
        for _ in range(14):
            m = (lo + hi) / 2
            D, P = body(hd, pos, m)
            P["snout"], P["jaw"] = [P["head"] + D["head"] @ (HEAD[b] - HEAD["head"]) for b in ("snout", "jaw")]
            D["snout"] = D["jaw"] = D["head"]
            for b in ORDER:
                if b not in D:
                    D[b], P[b] = D["neck_02"], P["neck_02"] + D["neck_02"] @ (HEAD[b] - HEAD["neck_02"])
            z = min(skin(D, P, SUB["head"])[:, 2].min(), min(t.z for t in tips(D, P)) - 8)
            lo, hi = (m, hi) if z > -3 else (lo, m)
        bend = lo * hz
    D, P = body(hd, pos, bend, tilt)
    move = {"pelvis": P["pelvis"] - HEAD["pelvis"], "neck_02": Vector((reach / 2, 0, 0)), "head": Vector((reach / 2, 0, 0))}
    SEEN.append((round(bend, 1), [round(x) for x in hd]))
    air = float(c("air")[0])
    ft = {k: feet(k, f) for k in LEGS}
    fk = {k: np.atleast_1d(C["fold_" + k](f)) for k in LEGS} if air > 0 else None
    pre = {}
    for b in ORDER:
        if b in D:
            continue
        p = PAR[b]
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p])
        s = b[-1]
        if b == "jaw":
            D[b] = D[p] @ R(0, c("jaw")[0])
        elif b == "snout":
            D[b] = D[p] @ R(0, c("snout")[0])
        elif b in FACE:
            k = c("brow")[0]
            if b[0] == "b":
                D[b] = D[p] @ Matrix.Rotation(math.radians(k), 3, FACE[b])
                if "brow" in C:                         # 目をふさがないよう、少し持ち上げる
                    move[b] = (_u * 7 + Vector((0, 2 if s == "l" else -2, 0))) * (k / 30)
                    P[b] = P[b] + D[p] @ move[b]
            else:                                       # まぶたのふちも、眉といっしょに目じりの側が下がる
                D[b] = D[p] @ Matrix.Rotation(math.radians(k * .6 * (1 - .8 * c("lid")[0] / LID_SHUT)), 3, FACE["brow_" + s]) @ Matrix.Rotation(math.radians(c("lid")[0]), 3, FACE[b])
        elif b.startswith("ear"):
            v = c("ear")[0 if s == "l" else 1]
            D[b] = D[p] @ R((.5 if s == "l" else -.5) * v, -v, 0)
        elif b.startswith("tail"):
            D[b] = D[p] @ R(*C["tail"](f, int(b[-1])))
        elif b.startswith("garland"):
            D[b] = D[p]                                 # 後で、ぶら下がる重りとして解く
        elif b.startswith("clavicle"):                  # 肩甲骨は、足の前後に付いて回る
            k = "f" + s
            x = ft[k][0] * (1 - air) + 20 * air
            D[b] = D[p] @ R(0, -.145 * x + c("c" + s)[0])
        elif b in pre:
            D[b] = pre[b]
        else:
            k = next(k for k in LEGS if LEGS[k][0] == b)
            up, lo_, en, ho, bd = LEGS[k]
            x, y, z, pt, cu, down = ft[k]
            BALL = TIP[en]
            g0 = BALL + Vector((x, y, z))
            rot, flat = R(0, pt), R(0, cu)
            if air > 0:                                 # 倒れる間は、足は体に付いて動く。fold は体から見た足のずれと、足首の曲げ
                a = air
                w = fk[k]
                ga = P[bd] + D[bd] @ (BALL + Vector(w[:3]) - HEAD[bd])
                g0 = g0.lerp(ga, a)
                q = lambda r, v: r.to_quaternion().slerp((D[bd] @ R(0, v)).to_quaternion(), a).to_matrix()
                rot, flat = q(rot, w[3]), q(flat, w[4])
            tgt = g0 + rot @ (HEAD[en] - BALL)
            tgt.z += max(0, -paw_low(k, tgt, rot, flat))
            S_, E_, Z_ = HEAD[up], HEAD[lo_], HEAD[en]
            l1, l2 = (E_ - S_).length, (Z_ - E_).length
            v = tgt - P[b]
            L = min(max(v.length, abs(l1 - l2) + 14), (l1 + l2) * .997)
            if down and air < .05 and abs(v.length - L) > .5:
                MISS.setdefault(k, []).append((f, round(v.length - L, 1)))
            dr = v.normalized()
            rp = E_ - (S_ + Z_) / 2
            w0 = (D[bd] @ (Z_ - S_)).normalized()
            po = w0.rotation_difference(dr) @ (D[bd] @ rp)
            po = (po - dr * po.dot(dr)).normalized()
            ca = (l1 * l1 + L * L - l2 * l2) / (2 * l1 * L)
            el = P[b] + dr * l1 * ca + po * l1 * math.sqrt(max(0, 1 - ca * ca))
            nr, nw = (Z_ - S_).cross(rp), dr.cross(po)
            pre[up] = basis(el - P[b], nw) @ basis(E_ - S_, nr).transposed()
            pre[lo_] = basis(P[b] + dr * L - el, nw) @ basis(Z_ - E_, nr).transposed()
            pre[en], pre[ho] = rot, flat
            D[b] = pre[b]
    return D, P, move


MISS, SEEN = {}, []


# ---------------------------------------------------------------- 花飾り。重さのあるひもとして揺らす
MID = (HEAD["garland_01_l"] + HEAD["garland_01_r"]) / 2


HUNG = {}
JOIN = {"TuskDig": ("Stand", None), "RockToss": ("Stand", "Stand"), "ChargeStart": ("TuskDig", "ChargeLoop"), "ChargeStop": ("ChargeLoop", "Stand"),
        "StuckIn": ("ChargeLoop", "StuckLoop"), "StuckOut": ("StuckLoop", "Stand"), "Down": ("Stand", None), "Awaken": ("Down", None)}


def tail_join(rows, n, loop, name):
    """しっぽの先は遅れて動くので、つなぎ目だけ前後の動きに合わせる"""
    T_ = [f"tail_0{i}" for i in (1, 2, 3, 4)]
    still = name == "Awaken"                            # 倒れたままなので、Down の最後の形で止めておく
    loc = [{b: (D[PAR[b]].transposed() @ D[b]).to_quaternion() for b in T_} for D, P, _ in rows]
    a, b_ = JOIN.get(name, (None, None))
    for f, (D, P, _) in enumerate(rows if not loop else ()):
        for w, to in ((smooth(1 - f / 6), HUNG.get((a, "tail", 1))), (smooth((f - n + 12) / 12), HUNG.get((b_, "tail", 0)))):
            if to:
                loc[f] = {b: q.slerp(to[b], 1 if still else w) for b, q in loc[f].items()}
        for b in T_:
            P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]])
            D[b] = D[PAR[b]] @ loc[f][b].to_matrix()
    HUNG[name, "tail", 0], HUNG[name, "tail", 1] = loc[0], loc[n]


def hang(rows, X, n, loop, name=""):
    """牙から下がる3本を、床に当たる振り子として解く"""
    tips_ = {s: lambda D, P, s=s: P[f"garland_01_{s}"] for s in "lr"}
    tips_["m"] = lambda D, P: (P["garland_01_l"] + P["garland_01_r"]) / 2
    seg = {"l": (32, 36), "r": (32, 36), "m": (84,)}
    sub, dt = 4, 1 / FPS / 4
    for s, ln in seg.items():
        lowest = 10 if s == "m" else 24                 # 横の3本は太い束なので、早めに床で止める
        piv = [tips_[s](D, P) + Vector((X(f), 0, 0)) for f, (D, P, _) in enumerate(rows)]
        st = X(n) - X(0)
        pts = [piv[0] - Vector((0, 0, sum(ln[:i + 1]))) for i in range(len(ln))]
        old = [p.copy() for p in pts]
        laps = 6 if loop else 1
        seq = [(lap, f) for lap in range(laps) for f in range(n if loop else n + 1)]
        out = {}
        prev = piv[0]
        for lap, f in seq:
            now = piv[f] + Vector((lap * st, 0, 0))
            for i in range(sub):
                top = prev.lerp(now, (i + 1) / sub)
                for j, p in enumerate(pts):
                    v = (p - old[j]) * .975
                    old[j] = p.copy()
                    p += v + Vector((0, 0, -980)) * dt * dt
                for _ in range(6):
                    q = top
                    for j, p in enumerate(pts):
                        d = p - q
                        p0 = q + d.normalized() * ln[j]
                        if j == 0 or len(ln) == 1:
                            p[:] = p0
                        else:
                            m = (p - p0) / 2
                            p -= m
                            q += m
                            p[:] = q + (p - q).normalized() * ln[j]
                        if p.z < lowest:                     # 床の上にたまる
                            h = top.z if j == 0 else q.z
                            p.z = lowest
                            r = Vector((p.x - q.x, p.y - q.y, 0))
                            L = math.sqrt(max(0, ln[j] ** 2 - (h - lowest) ** 2)) if h - lowest < ln[j] else 0
                            r = r.normalized() * L if r.length > .5 else Vector((-L, 0, 0))
                            p.x, p.y = q.x + r.x, q.y + r.y
                        q = p
            prev = now
            out[f] = [p - Vector((X(f) + lap * st, 0, 0)) for p in pts]
        if loop:
            out[n] = out[0]
        rel = {f: [p - (piv[f] - Vector((X(f), 0, 0))) for p in out[f]] for f in range(n + 1)}
        a, b = JOIN.get(name, (None, None))             # 前後の動きの飾りと、形をそろえてつなぐ
        for f in range(n + 1) if not loop else ():
            for w, to in ((smooth(1 - f / 6), HUNG.get((a, s, 1))), (smooth((f - n + 14) / 14), HUNG.get((b, s, 0)))):
                if to:
                    rel[f] = [p.lerp(q, 1 if name == "Awaken" else w) for p, q in zip(rel[f], to)]
            out[f] = [p + piv[f] - Vector((X(f), 0, 0)) for p in rel[f]]
            h, v = piv[f].z - lowest, rel[f][0]
            if 0 < h < ln[0] and v.z < -h:              # 混ぜた後も、床より下へ行かないように倒す
                r = Vector((v.x, v.y, 0))
                r = (r.normalized() if r.length > .5 else Vector((-1, 0, 0))) * math.sqrt(ln[0] ** 2 - h * h)
                k = out[f][0].copy()
                out[f][0] = out[f][0] - v + Vector((r.x, r.y, -h))
                for i in range(1, len(ln)):
                    out[f][i] = out[f][i] + out[f][0] - k
                    out[f][i].z = max(out[f][i].z, lowest)
        HUNG[name, s, 0], HUNG[name, s, 1] = rel[0], rel[n]
        for f, (D, P, move) in enumerate(rows):
            q = tips_[s](D, P)
            up = Vector((0, 0, -1))
            yaw = Matrix.Rotation(math.atan2(D["head"][1][0], D["head"][0][0]), 3, "Z") if abs(D["head"][0][0]) + abs(D["head"][1][0]) > .2 else I3
            r0 = up.rotation_difference(out[f][0] - q).to_matrix() @ yaw
            if s == "m":
                b = "garland_m"
                D[b] = r0
                new = q + r0 @ (HEAD[b] - MID)
                par = P["head"] + D["head"] @ (HEAD[b] - HEAD["head"])
                move[b] = D["head"].transposed() @ (new - par)
                P[b] = new
            else:
                a, b = f"garland_01_{s}", f"garland_02_{s}"
                D[a] = r0
                P[b] = P[a] + r0 @ (HEAD[b] - HEAD[a])
                D[b] = up.rotation_difference(out[f][1] - out[f][0]).to_matrix() @ yaw


# ---------------------------------------------------------------- 動きを書きこむ
ROWS = {}


def action(name, n, C, feet, loop=False, lag=1.0):
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    MISS.clear()
    SEEN.clear()
    rows = [solve(C, feet, f % n if loop else f, lag) for f in range(n + 1)]
    tail_join(rows, n, loop, name)
    hang(rows, feet.X, n, loop, name)
    last = {}
    for b in ORDER:
        pb, r, p = rig.pose.bones[b], REST[b], PAR[b]
        pb.rotation_mode = "QUATERNION"
        for f, (D, P, move) in enumerate(rows):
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
    ROWS[name] = (rows, feet, loop)
    print("ACTION", name, n, "reach:", {k: (v[0][0], v[-1][0], max(x[1] for x in v)) for k, v in MISS.items()})
    # 床との当たり: 足ごとの沈み、着いた足のすべり、体と頭のいちばん低い所、牙の先
    bad, slip, low, tz = {}, {}, {}, []
    allv = np.arange(0, len(CO), 3)
    dom = DOM[allv]
    prev = {}
    for f, (D, P, _) in enumerate(rows):
        v = skin(D, P, allv)
        for g in np.unique(dom):
            z = v[dom == g, 2].min()
            if z < -1.5:
                a = low.setdefault(str(g), [f, f, 0])
                a[1], a[2] = f, round(min(a[2], float(z)), 1)
        for k in LEGS:
            x = feet(k, f)
            ho = LEGS[k][3]
            w = A(P[ho]) + A((feet.X(f), 0, 0))
            if x[5] and prev.get(k) is not None:
                slip[k] = max(slip.get(k, 0), round(float(np.hypot(*(w - prev[k])[:2])), 1))
            prev[k] = w if x[5] else None
        tz.append([round((P[b] + D[b] @ (TIP[b] - HEAD[b])).z) for b in TUSKS])
    print("  neck bend, head:", *[(float(a), b) for a, b in SEEN[::max(1, n // 12)]])
    print("  under floor (bone: first, last, cm):", low)
    print("  slip cm/frame:", slip, " tusk tips z:", tz[::max(1, n // 12)])
    return rows


def bone_at(name, f, b, local=None):
    D, P, _ = ROWS[name][0][f]
    return P[b] + D[b] @ ((TIP[b] if local is None else Vector(local)) - HEAD[b])




# ---------------------------------------------------------------- 共通の姿
P0, S1, S3, NK, HD = A((8., 0, -15)), A((0, 1., 0)), A((0, 2., 0)), A((0, -2., 6)), A((2., 0, 13))      # Stand
TAIL0 = {1: (0, -4, 4), 2: (0, 4, 5), 3: (0, 6, 5), 4: (0, 8, 0)}
STILL = Feet({k: [(-999, 999, x)] for k, x in STAND.items()})


def tail(sway=None, lift=None):
    """sway: 左右の振り、lift: 持ち上げ。先へ行くほど遅れる"""
    v = lambda g, f: float(np.sum(g(f))) if g else 0.0
    return lambda f, i: A(TAIL0[i]) + A((0, v(lift, f - 1.5 * i) * (1 if i == 1 else .45), v(sway, f - 2.2 * i) * (.5 + .25 * i)))


def base(**kw):
    c = {"pos": lambda f: P0, "s1": lambda f: S1, "s3": lambda f: S3, "neck": lambda f: NK, "head": lambda f: HD, "jaw": lambda f: 3, "tail": tail()}
    c.update(kw)
    return c


def ks(b, *k, loop=0):
    """b からのずれで書いた時間の線"""
    g = K(*k, loop=loop)
    return lambda f: A(b, float) + g(f)


def blend(a, b, w, shift):
    """動き a から動き b（時刻は f - shift）へ移る"""
    out = {}
    for n in set(a) | set(b):
        if n == "tail":
            out[n] = lambda f, i: A(a["tail"](f, i)) * (1 - w(f)) + A(b["tail"](f - shift, i)) * w(f)
        else:
            z = np.zeros(SIZE[n])
            ga, gb = a.get(n, lambda f, z=z: z), b.get(n, lambda f, z=z: z)
            out[n] = lambda f, ga=ga, gb=gb: np.atleast_1d(ga(f)) * (1 - w(f)) + np.atleast_1d(gb(f - shift)) * w(f)
    return out


def travel(v, n):
    """速さ v(f)（cm/コマ）を足して、進んだ長さの線にする。前後は同じ速さで続ける"""
    s = [0.0]
    for i in range(n * 10):
        s.append(s[-1] + v((i + .5) / 10) / 10)

    def X(f):
        if f <= 0:
            return v(0) * f
        if f >= n:
            return s[-1] + v(n) * (f - n)
        i = min(int(f * 10), n * 10 - 1)
        return s[i] + (s[i + 1] - s[i]) * (f * 10 - i)
    return X


def step(X, on, xl, st):
    """on に体から見て xl の所へ着き、体が st 進むまで止まる足"""
    off = on
    while X(off) - X(on) < st and off < on + 60:
        off += .05
    return on, off, X(on) + xl


def tip_mid(C, feet, f):
    """牙の先の真ん中（前後、左右）"""
    D, P, _ = solve({k: v for k, v in C.items() if k not in ("pinw",)}, feet, f, 0)
    q = [P[b] + D[b] @ (TIP[b] - HEAD[b]) for b in TUSKS]
    return A(((q[0].x + q[1].x) / 2, (q[0].y + q[1].y) / 2))


# ---------------------------------------------------------------- Idle
def idle():
    N = 120
    br = K((0, 0), (11, 1), (16, .95), (30, .05), (40, 0), loop=40)              # 深く吸って、重く吐く。4秒に3回
    late = lambda f, d: br(f - d)[0]
    shake = K((0, 0), (58, 0), (63, 1), (69, -1), (75, .8), (81, -.5), (88, 0), loop=N)
    sag = K((0, 0), (50, 0), (57, 1), (84, .6), (100, 0), loop=N)
    sw = lambda f: 1.0 * sin(f / N)
    return N, base(
        pos=lambda f: P0 + A((.8 * sw(f), 1.8 * sw(f), -3.0 + 6.0 * late(f, 0) - 2 * sag(f)[0])),
        rot=lambda f: A((.7 * sw(f) + .8 * shake(f - 2)[0], -1.0 * late(f, 0) + .8 * sag(f)[0], 0)),
        s2=lambda f: A((0, -1.2 * late(f, 1), 0)),
        s3=lambda f: S3 + A((2.5 * shake(f - 1)[0], -2.4 * late(f, 2), 0)),
        cl=lambda f: -3.2 * late(f, 2), cr=lambda f: -3.2 * late(f, 3),
        neck=lambda f: NK + A((0, 3.0 * late(f, 4) + 4 * sag(f)[0], 1.5 * shake(f)[0])),
        head=lambda f: HD + A((10 * shake(f)[0], 4 * late(f, 7) - 1.4 + 9 * sag(f)[0], 13 * shake(f - .8)[0] + 1.5 * sw(f + 20))),
        jaw=lambda f: 3 + 4.5 * (1 - late(f, 5)), snout=lambda f: -3 * late(f, 3),
        ear=lambda f: A((6 * shake(f - 3)[0] + 3 * late(f, 8), -6 * shake(f - 3)[0] + 3 * late(f, 8))),
        tail=tail(lambda f: 7 * sin(f / N) + 3 * sin(2 * f / N + .2), lambda f: 2 * late(f, 4)),
    ), STILL, True


# ---------------------------------------------------------------- Walk
WALK_N, WALK_CMS, WALK_DUTY = 44, 110, .68
WALK_ON = {"rl": 0, "fl": .24, "rr": .50, "fr": .74}


def walk():
    N, v = WALK_N, WALK_CMS / FPS
    st = v * N * WALK_DUTY
    X = lambda f: v * f
    ctr = {"f": 6, "r": 2}
    feet = Feet({k: [(WALK_ON[k] * N, (WALK_ON[k] + WALK_DUTY) * N, ctr[k[0]] + st / 2 + v * WALK_ON[k] * N, -9)] for k in LEGS}, X, N, v * N, lift=17, roll=34, rollf=9)
    fl, fr = WALK_ON["fl"] * N, WALK_ON["fr"] * N
    # 前足が着いた直後に、その側の肩がどすんと沈み、ゆっくり持ち上がる
    dip = lambda on: K((on - 4, 0), (on, .25), (on + 4.5, 1), (on + 9, .72), (on + 19, 0), (on + 30, 0), loop=N)
    dl, dr = dip(fl), dip(fr)
    dd = lambda f: dl(f)[0] + dr(f)[0]
    df = lambda f: dl(f)[0] - dr(f)[0]
    rear = lambda f: sin(2 * (f / N - .08))
    one = lambda f, p: sin(f / N - p)
    return N, base(
        pos=lambda f: A((6 + 1.5 * one(2 * f, .1), 5.0 * df(f), -12 - 13 * dd(f))),
        rot=lambda f: A((-3.8 * df(f), 1.2 * dd(f) - 1.0 * rear(f), 3.0 * one(f, WALK_ON["fl"] - .25))),
        s1=lambda f: A((1.0 * df(f), 1, -2.0 * one(f, WALK_ON["fl"] - .25))),
        s2=lambda f: A((0, 0, -2.0 * one(f, WALK_ON["fl"] - .25))),
        s3=lambda f: A((-3.2 * df(f - .5), 2 + 2.4 * dd(f - 1), -1.5 * one(f, WALK_ON["fl"] - .25))),
        cl=lambda f: 1.5 * dl(f)[0], cr=lambda f: 1.5 * dr(f)[0],
        neck=lambda f: A((0, 1 + 4.5 * dd(f - 2), 1.5 * df(f - 2))),
        head=lambda f: A((-3.0 * df(f - 1), 4 + 6.5 * dd(f - 3), 2.5 * df(f - 3))),
        jaw=lambda f: 4 + 2.5 * dd(f - 4), ear=lambda f: A((5 * dd(f - 5), 5 * dd(f - 6))),
        tail=tail(lambda f: 9 * one(f, .1), lambda f: 3 * dd(f - 2)),
    ), feet, True


# ---------------------------------------------------------------- TuskDig（予告）
DIG = {"strike1": 16, "drag1_end": 28, "strike2": 34, "drag2_end": 43, "strike3": 50, "drag3_end": 58, "hold": 66}
COIL = dict(pos=(-30, 0, -22), rot=(0, 7, 0), s3=(0, 5, 0), neck=(0, 15, 2), head=(0, 74, 3))      # 終わりの姿。牙を前へ、後ろ足に力をためる
COIL_FR = 76          # かまえの時の右前足（踏み直して、少し引く）
REACH = 36


def tuskdig():
    """牙を前へ打ちこみ、体ごと引いて溝を掘る。三度くり返し、低く構えたまま止まる"""
    N = 66
    hit = (-12, -12)
    return N, base(
        pos=K((0, P0), (4, (14, 0, -21)), (8, (12, 0, -20)), (15, (16, 0, -20)), (18, (14, 0, -22)), (26, (-24, 0, -20)), (29, (-10, 0, -22)), (32, (16, 0, -20)), (35, (14, 0, -22)), (42, (-26, 0, -20)),
              (45, (-10, 0, -22)), (48, (18, 0, -20)), (51, (16, 0, -22)), (58, (-36, 0, -20)), (62, (-30, 0, -20)), (66, COIL["pos"])),
        rot=K((0, (0, 0, 0)), (6, (0, 0, 0)), (15, (0, 10, 0)), (18, (0, 12, 0)), (26, (2, 7, 1)), (29, (0, 5, 0)), (32, (0, 11, 0)), (35, (0, 12, 0)), (42, (-2, 7, -1)), (45, (0, 4, 0)), (48, (0, 12, 0)), (51, (0, 13, 0)), (58, (0, 8, 0)), (66, COIL["rot"])),
        s1=K((0, S1), (15, (0, 2, 0)), (66, (0, 2, 0))),
        s3=K((0, S3), (6, (0, -3, 0)), (15, (0, 5, 0)), (26, (0, 4, 0)), (29, (0, 2, 0)), (32, (0, 5, 0)), (42, (0, 4, 0)), (45, (0, 1, 0)), (48, (0, 6, 0)), (58, (0, 5, 0)), (66, COIL["s3"])),
        neck=K((0, NK), (6, (0, -10, 6)), (15, (0, 17, 2)), (26, (0, 14, 2)), (29, (0, 6, 2)), (32, (0, 17, 2)), (42, (0, 14, 2)), (45, (0, 3, 2)), (48, (0, 19, 2)), (58, (0, 16, 2)), (66, COIL["neck"])),
        head=K((0, HD), (5, (2, -10, 12)), (15, (0, 74, 2)), (19, (0, 80, 2)), (25, (0, 74, 3)), (29, (0, 40, 2)), (32, (0, 74, 1)), (36, (0, 80, 1)), (41, (0, 74, 0)), (45, (0, 30, 1)), (48, (0, 75, 2)), (52, (0, 82, 2)), (58, (0, 75, 3)), (66, COIL["head"])),
        reach=K((0, 0), (6, 0), (14, REACH), (66, REACH)), flex=K((0, 0), (6, 0), (14, 12), (66, 12)),
        tuskw=K((0, 0), (11, 0), (15, 1), (25, 1), (28, 0), (29, 0), (32, 1), (41, 1), (44, 0), (45, 0), (48, 1), (66, 1)),
        tuskz=K((0, hit), (15, hit), (19, (-22, -22)), (24, (-16, -16)), (26, (-3, -3)), (29, (0, 0)), (32, hit), (36, (-23, -23)), (40, (-16, -16)), (42, (-3, -3)),
                (45, (0, 0)), (48, hit), (52, (-25, -25)), (57, (-14, -14)), (61, (-7, -7)), (66, (-7, -7))),
        jaw=K((0, 3), (6, 8), (15, 2), (58, 2), (62, 8), (66, 4)), snout=K((0, 0), (58, 0), (61, -8), (66, -3)),
        ear=K((0, (0, 0)), (6, (10, 10)), (15, (-14, -14)), (48, (-14, -14)), (66, (-20, -20))),
        tail=tail(K((0, 0), (15, 6), (26, -8), (34, 7), (43, -8), (51, 6), (60, -3), (66, 0)), K((0, 0), (15, 10), (58, 14), (66, 24))),
    ), Feet({**{k: [(-99, 99, STAND[k])] for k in ("fl", "rl", "rr")}, "fr": [(-99, 5, STAND["fr"]), (13, 99, COIL_FR)]}, lift=20, roll=26, rollf=5), False


# ---------------------------------------------------------------- RockToss
TOSS = {"rock_ready": 0, "nose_touch": 15, "scoop": 33, "lift": 37, "release": 43, "settle": 62}
ROCK_R = 48


def rocktoss():
    """石の後ろへ鼻を下ろし、押して転がし、鼻先を下へ入れて、頭ごとはね上げる"""
    N = 66
    feet = Feet({"fl": [(-99, 19, STAND["fl"]), (26, 50, 34), (57, 99, STAND["fl"])], "fr": [(-99, 99, STAND["fr"])], "rl": [(-99, 99, STAND["rl"])], "rr": [(-99, 23, STAND["rr"]), (30, 54, 4), (61, 99, STAND["rr"])]}, lift=13, roll=22, rollf=5)
    return N, base(
        pos=K((0, P0), (5, (6, 0, -20)), (14, (8, 0, -22)), (18, (8, 0, -25)), (31, (52, 0, -24)), (34, (44, 0, -32)), (37, (50, 0, -32)), (43, (54, 0, -24)), (48, (46, 0, -25)), (55, (22, 0, -24)), (60, (9, 0, -17)), (66, P0)),
        rot=K((0, (0, 0, 0)), (5, (0, -2, 0)), (14, (0, 4, 0)), (31, (0, 4, 0)), (36, (0, 8, 0)), (43, (0, -5, 0)), (48, (0, -4, 0)), (55, (0, 2, 0)), (66, (0, 0, 0))),
        s1=K((0, S1), (35, (0, 3, 0)), (41, (0, -3, 0)), (54, (0, 2, 0)), (66, S1)),
        s2=K((0, (0, 0, 0)), (35, (0, 3, 0)), (41, (0, -4, 0)), (54, (0, 1, 0)), (66, (0, 0, 0))),
        s3=K((0, S3), (5, (0, -3, 0)), (14, (0, 4, 0)), (31, (0, 4, 0)), (36, (0, 8, 0)), (43, (0, -10, 0)), (48, (0, -8, 0)), (55, (0, 4, 0)), (66, S3)),
        neck=K((0, NK), (5, (0, -8, 3)), (13, (0, -6, 0)), (18, (0, -10, 0)), (24, (0, -6, 0)), (31, (0, -10, 0)), (35.5, (0, 8, 0)), (43, (0, -20, 0)), (48, (0, -22, 0)), (55, (0, 6, 2)), (66, NK)),
        head=K((0, HD), (5, (2, -4, 6)), (12, (0, 42, 0)), (18, (0, 38, 0)), (24, (0, 43, 0)), (31, (0, 39, 0)), (35, (0, 45, 0)), (37, (0, 41, 0)), (43, (0, -18, 0)), (48, (0, -31, 0)), (56, (1, 8, 6)), (60, (2, -2, 12)), (66, HD)),
        reach=K((0, 0), (6, 0), (14, 12), (31, 20), (40, 20), (54, 0)),
        snout=K((0, 0), (14, 0), (16, -8), (31, -6), (35, 8), (40, -18), (46, -6), (54, 0)),
        jaw=K((0, 3), (14, 1), (36, 1), (41, 14), (48, 20), (56, 4), (66, 3)),
        ear=K((0, (0, 0)), (14, (-8, -8)), (36, (-14, -14)), (43, (-26, -26)), (52, (10, 10)), (60, (0, 0))),
        tail=tail(K((0, 0), (14, 5), (30, -6), (41, 4), (52, -4), (66, 0)), K((0, 0), (14, 6), (35, 2), (42, 26), (54, -4), (66, 0))),
    ), feet, False


def rock_path(rows):
    """石の中心の道。触れている間は鼻の先に付き、はね上げの後は落ちる物として飛ぶ"""
    nose = [A(P["snout"] + D["snout"] @ (Vector((296, 0, 178)) - HEAD["snout"])) for D, P, _ in rows]
    t, sc_, rl = TOSS["nose_touch"], TOSS["scoop"], TOSS["release"]
    on = lambda p: p[0] + math.sqrt(max(0, ROCK_R ** 2 - (p[2] - ROCK_R) ** 2))       # 床の上で鼻に接する石の前後
    c = {}
    best = -1e9
    for f in range(t, sc_ + 1):
        best = max(best, on(nose[f]))
        c[f] = A((best, 0, ROCK_R))
    for f in range(t):
        c[f] = c[t].copy()
    rel0 = c[sc_] - nose[sc_]
    D_ = lambda f: A(rows[f][0]["head"])
    for f in range(sc_ + 1, rl + 1):                      # 鼻に乗った石は、頭と一緒に回る
        p = nose[f] + D_(f) @ D_(sc_).T @ rel0
        p[2] = max(p[2], ROCK_R)
        c[f] = p
    v = (c[rl] - c[rl - 1]) * FPS
    print("ROCK v", v.round())
    v = A((max(v[0], 1000), 0, min(max(v[2], 480), 900)))
    for f in range(rl + 1, len(rows)):
        s = (f - rl) / FPS
        c[f] = c[rl] + v * s + A((0, 0, -490 * s * s))
    return [c[f] for f in range(len(rows))], v, nose


# ---------------------------------------------------------------- Charge
CH_N, CH_CMS = 18, 850
CH_ON = {"rr": 0, "rl": 1.6, "fr": 8, "fl": 10}
CH_LAND, CH_ST = {"f": 62, "r": 60}, 122
V = CH_CMS / FPS


def chargeloop():
    N = CH_N
    X = lambda f: V * f
    feet = Feet({k: [step(X, CH_ON[k], CH_LAND[k[0]], CH_ST) + (-10,)] for k in LEGS}, X, N, V * N, lift=27, roll=42, rollf=2.6, curl=1.1)
    L = lambda *k: K(*k, loop=N)
    return N, base(
        pos=L((0, (4, 0, -12)), (3, (2, 0, -19)), (6.5, (8, 0, -8)), (10.5, (10, 0, -24)), (13, (8, 0, -18)), (16, (6, 0, -5))),
        rot=L((0, (1, 1, 0)), (3, (2, -5, 0)), (6.5, (0, -7, 0)), (10.5, (-2, 5, 0)), (14, (-1, 7, 0))),
        s1=L((0, (0, 7, 0)), (6, (0, -5, 0)), (11, (0, 0, 0)), (15.5, (0, 9, 0))), s2=L((0, (0, 7, 0)), (6, (0, -5, 0)), (11, (0, 0, 0)), (15.5, (0, 9, 0))),
        s3=L((0, (0, 4, 0)), (6, (0, 0, 0)), (10.5, (0, 5, 0)), (15, (0, 2, 0))),
        cl=L((0, 6), (7, -8), (12, 0)), cr=L((0, 6), (6, -8), (11, 0)),
        neck=L((0, (0, 10, 0)), (5, (0, 20, 0)), (10.5, (0, 14, 0)), (15, (0, 6, 0))),
        head=L((0, (0, 35, 0)), (5, (1, 33, 0)), (11, (-1, 37, 0)), (15, (0, 34, 0))), reach=lambda f: 12, flex=lambda f: 9,
        jaw=L((0, 8), (9, 13)), ear=lambda f: A((-24, -24)) + 5 * sin(f / N),
        tail=tail(lambda f: 6 * sin(f / N), lambda f: 34 + 8 * sin(f / N + .2)),
    ), feet, True


CS_N = 36


def chargestart():
    """TuskDig の最後の姿から。さらに沈んでためてから、後ろ足で重い体を押し出す"""
    N = CS_N
    X = travel(lambda f: V * smooth((f - 8) / 24), N)
    D0 = STAND
    pl = {"fl": [(-99, 8, D0["fl"]), step(X, 15, 58, 62), step(X, N - 8, CH_LAND["f"], CH_ST), step(X, N + 10, CH_LAND["f"], CH_ST)],
          "fr": [(-99, 10, COIL_FR), step(X, 17.5, 72, 50), step(X, N - 10, CH_LAND["f"], CH_ST), step(X, N + 8, CH_LAND["f"], CH_ST)],
          "rr": [(-99, 15, D0["rr"]), step(X, 20, 52, CH_ST), step(X, N, CH_LAND["r"], CH_ST)], "rl": [(-99, 17, D0["rl"]), step(X, 22, 56, CH_ST), step(X, N + 1.6, CH_LAND["r"], CH_ST)]}
    pl = {k: [(a, b, x, 0 if a < 0 else -10) for a, b, x in v] for k, v in pl.items()}
    feet = Feet(pl, X, lift=27, roll=42, rollf=2.6, curl=1.1)
    c = COIL
    C = base(
        pos=K((0, c["pos"]), (6, (-42, 0, -32)), (9, (-24, 0, -34)), (15, (8, 0, -18)), (19, (16, 0, -24)), (25, (8, 0, -12)), (36, (4, 0, -12))),
        rot=K((0, c["rot"]), (6, (0, 3, 0)), (14, (0, -11, 0)), (19, (0, 3, 0)), (25, (0, -6, 0)), (36, (0, 1, 0))),
        s1=K((0, (0, 0, 0)), (6, (0, 4, 0)), (14, (0, -5, 0)), (20, (0, 4, 0))), s2=K((0, (0, 0, 0)), (6, (0, 4, 0)), (14, (0, -5, 0)), (20, (0, 4, 0))),
        s3=K((0, c["s3"]), (6, (0, 10, 0)), (14, (0, 2, 0)), (20, (0, 6, 0))),
        neck=K((0, c["neck"]), (7, (0, 12, 0)), (15, (0, 12, 0)), (24, (0, 14, 0))),
        head=K((0, c["head"]), (7, (0, 68, 0)), (15, (0, 30, 0)), (24, (0, 36, 0))), reach=K((0, REACH), (14, 12)), flex=K((0, 12), (14, 9)),
        tuskw=K((0, 1), (3, 1), (9, 0)), tuskz=K((0, (-7, -7)), (9, (2, 2))),
        jaw=K((0, 6), (8, 3), (14, 18), (24, 12)), snout=K((0, -3), (8, 0)), ear=lambda f: A((-22, -22)),
        tail=tail(None, K((0, 24), (8, 14), (15, 44), (24, 34))),
    )
    return N, blend(C, chargeloop()[1], lambda f: smooth((f - 21) / 13), N), feet, False


CE_N = 50


def chargestop():
    """前足を突っぱり、体が前へつんのめりながら止まる"""
    N = CE_N
    X = travel(lambda f: V * (1 - smooth((f - 3) / 26)), N)
    E_, S = X(N), STAND
    lp = lambda k: step(X, CH_ON[k], CH_LAND[k[0]], CH_ST)
    fl = {k: (x[0] - CH_N, x[1] - CH_N, x[2] - V * CH_N) for k, x in ((k, step(lambda f: V * f, CH_ON[k], CH_LAND[k[0]], CH_ST)) for k in LEGS)}
    pl = {"rr": [fl["rr"], lp("rr"), (15, 99, E_ + S["rr"])], "rl": [fl["rl"], lp("rl"), (17, 34, E_ - 22), (41, 99, E_ + S["rl"])],
          "fr": [fl["fr"], step(X, 8, 62, 100), (18, 31, E_ + 38), (38, 99, E_ + S["fr"])], "fl": [fl["fl"], step(X, 10, 66, 92), (21, 99, E_ + S["fl"])]}
    pl = {k: [(a, b, x, 0 if b > 90 else -10) for a, b, x in v] for k, v in pl.items()}
    feet = Feet(pl, X, lift=27, roll=42, rollf=2.6, curl=1.1)
    C = base(
        pos=K((0, (4, 0, -12)), (4, (0, 0, -18)), (9, (-14, 0, -22)), (14, (-22, 0, -36)), (20, (-14, 0, -38)), (26, (20, 0, -36)), (33, (2, 0, -24)), (39, (6, 0, -22)), (44, (10, 0, -17)), (50, P0)),
        rot=K((0, (1, 1, 0)), (6, (0, -9, 0)), (12, (0, -4, 0)), (18, (0, 5, 0)), (26, (0, 10, 0)), (33, (0, -3, 0)), (41, (0, 2, 0)), (50, (0, 0, 0))),
        s1=K((0, (0, 7, 0)), (7, (0, -4, 0)), (16, (0, 6, 0)), (26, (0, 2, 0)), (50, S1)), s2=K((0, (0, 7, 0)), (7, (0, -4, 0)), (16, (0, 5, 0)), (26, (0, 2, 0)), (50, (0, 0, 0))),
        s3=K((0, (0, 4, 0)), (8, (0, -4, 0)), (18, (0, 2, 0)), (26, (0, 5, 0)), (34, (0, -3, 0)), (50, S3)),
        neck=K((0, (0, 10, 0)), (10, (0, 2, 0)), (18, (0, 12, 0)), (26, (0, 22, 0)), (34, (0, -8, 3)), (50, NK)),
        reach=K((0, 12), (26, 12), (36, 0)), flex=K((0, 9), (20, 4), (30, 0)), head=K((0, (0, 35, 0)), (10, (0, 22, 0)), (18, (0, 30, 0)), (26, (0, 36, 2)), (34, (-3, -6, 6)), (39, (4, 6, 12)), (50, HD)),
        jaw=K((0, 8), (12, 16), (26, 5), (34, 14), (50, 3)), ear=K((0, (-24, -24)), (20, (-20, -20)), (30, (14, 14)), (42, (0, 0))),
        tail=tail(K((0, 0), (20, 6), (34, -8), (50, 0)), K((0, 38), (16, 40), (27, 20), (36, -4), (50, 0))),
    )
    return N, blend(C, chargeloop()[1], lambda f: 1 - smooth(f / 6), 0), feet, False


# ---------------------------------------------------------------- Stuck（隙）
SI_N, SL_N, SO_N = 42, 72, 40
STUCK = {"fl": 40, "fr": 42, "rl": -44, "rr": -14}
ST = dict(pos=(0, 0, -20), rot=(0, 9, 0), s1=(0, 2, 0), s3=(0, 6, 0), neck=(0, 20, 0), head=(0, 84, 0))
FLEX = 16
DEEP = -40.0
STC = base(**{k: (lambda f, v=v: A(v, float)) for k, v in ST.items()}, tuskw=lambda f: 1, reach=lambda f: REACH, flex=lambda f: FLEX, tuskz=lambda f: A((DEEP, DEEP)))
SPIN = tip_mid(STC, Feet({k: [(-99, 99, x)] for k, x in STUCK.items()}), 0)          # 刺さった牙の先の前後と左右


def stuckin():
    """突進のまま牙が土に刺さる。勢いで腰が浮き上がり、落ちてくる"""
    N = SI_N
    X = travel(lambda f: V * (1 - smooth((f - 9) / 7)), N)
    E_ = X(N)
    lp = lambda k: step(X, CH_ON[k], CH_LAND[k[0]], CH_ST)
    bk = {k: (x[0] - CH_N, x[1] - CH_N, x[2] - V * CH_N) for k, x in ((k, step(lambda f: V * f, CH_ON[k], CH_LAND[k[0]], CH_ST)) for k in LEGS)}
    pl = {"rr": [bk["rr"], lp("rr"), (27, 99, E_ + STUCK["rr"])], "rl": [bk["rl"], lp("rl"), (28, 99, E_ + STUCK["rl"])],
          "fr": [bk["fr"], step(X, 8, 62, 84), (19, 99, E_ + STUCK["fr"])], "fl": [bk["fl"], step(X, 10, 62, 62), (17, 99, E_ + STUCK["fl"])]}
    feet = Feet({k: [(a, b, x, 0) for a, b, x in v] for k, v in pl.items()}, X, lift=27, roll=42, rollf=2.6, curl=1.1)
    s = ST
    C = base(
        pos=K((0, (4, 0, -20)), (5, (6, 0, -18)), (10, (8, 0, -24)), (14, (0, 0, -16)), (19, (0, 0, 4)), (23, (0, 0, 1)), (28, (0, 0, -34)), (32, (0, 0, -24)), (42, (0, 0, -30))),
        rot=K((0, (1, 1, 0)), (6, (0, -5, 0)), (10, (0, 8, 0)), (14, (0, 15, 0)), (19, (1, 24, 0)), (23, (1, 21, 0)), (28, (0, 7, 0)), (32, (0, 11, 0)), (42, (0, 11, 0))),
        s1=K((0, (0, 7, 0)), (6, (0, -4, 0)), (14, (0, 5, 0)), (20, (0, 2, 0)), (28, (0, 3, 0)), (42, s["s1"])),
        s3=K((0, (0, 4, 0)), (10, (0, 9, 0)), (16, (0, 4, 0)), (20, (0, 2, 0)), (28, (0, 7, 0)), (42, s["s3"])),
        neck=K((0, (0, 10, 0)), (6, (0, 22, 0)), (10, (0, 18, 0)), (19, (0, 10, 0)), (28, (0, 22, 0)), (42, s["neck"])),
        head=K((0, (0, 35, 0)), (5, (0, 50, 0)), (9, (0, 70, 0)), (14, (0, 84, 0)), (19, (0, 98, 0)), (28, (0, 84, 0)), (42, s["head"])), reach=K((0, 12), (9, REACH)), flex=K((0, 9), (9, FLEX)),
        tuskw=K((0, 0), (5, 0), (9, 1), (42, 1)), tuskz=K((0, (20, 20)), (7, (20, 20)), (9, (-4, -4)), (13, (-34, -34)), (17, (DEEP - 6, DEEP - 6)), (42, (DEEP, DEEP))),
        pinw=K((0, 0), (8, 0), (16, 1), (42, 1)), pin=lambda f: SPIN,
        jaw=K((0, 8), (10, 2), (22, 16), (30, 4), (42, 6)), ear=K((0, (-24, -24)), (12, (-24, -24)), (20, (20, 20)), (30, (-10, -10)), (42, (0, 0))),
        tail=tail(None, K((0, 38), (14, 44), (20, -14), (29, 40), (36, 10), (42, 16))),
    )
    return N, blend(C, chargeloop()[1], lambda f: 1 - smooth(f / 4), 0), feet, False


def stuckloop():
    """後ろ足で踏ん張り、首を左右にねじって引く。力が抜けて沈み、またもがく"""
    N, s = SL_N, ST
    L = lambda b, *k: ks(b, *k, loop=N)
    e = {"rr": [(0, 24, STUCK["rr"]), (30, 72, STUCK["rr"] + 24), (78, 96, STUCK["rr"])], "rl": [(0, 54, STUCK["rl"]), (60, 72, STUCK["rl"])]}
    e["rr"] = [(0, 27, STUCK["rr"]), (34, 63, STUCK["rr"] - 20), (70, 72, STUCK["rr"])]
    pl = {"fl": [(-200, 300, STUCK["fl"])], "fr": [(-200, 300, STUCK["fr"])], "rr": [(-2, 27, STUCK["rr"]), (34, 63, STUCK["rr"] - 20)], "rl": [(16, 81, STUCK["rl"])]}
    feet = Feet(pl, loop=N, lift=24, roll=30, rollf=5)
    tug = K((0, 0), (8, .15), (17, 1), (20, .85), (23, 1), (27, .2), (34, 0), (44, .25), (51, 1), (54, .85), (57, 1), (62, .1), (72, 0), loop=N)
    tw = K((0, 0), (10, .2), (17, 1), (23, .8), (34, -.1), (44, -.3), (51, -1), (57, -.8), (66, 0), loop=N)
    return N, base(
        pos=lambda f: A(s["pos"]) + A((0, 0, 21 * tug(f)[0] - 10)),
        rot=lambda f: A(s["rot"]) + A((7 * tw(f)[0], -8 * tug(f)[0] + 2, -6 * tw(f)[0])),
        s1=lambda f: A(s["s1"]) + A((0, 6 * tug(f)[0], -2 * tw(f)[0])), s2=lambda f: A((0, 5 * tug(f)[0], -2 * tw(f)[0])),
        s3=lambda f: A(s["s3"]) + A((2 * tw(f)[0], 1 - 6 * tug(f)[0], 0)),
        neck=lambda f: A(s["neck"]) + A((0, -9 * tug(f)[0], 5 * tw(f)[0])),
        head=lambda f: A(s["head"]) + A((0, -12 * tug(f)[0], 12 * tw(f)[0])),
        tuskw=lambda f: 1, pinw=lambda f: 1, reach=lambda f: REACH, flex=lambda f: FLEX, tuskz=lambda f: A((DEEP + 15 * tug(f)[0] + 8 * tw(f)[0], DEEP + 15 * tug(f)[0] - 8 * tw(f)[0])),
        pin=lambda f: SPIN + A((-20 * tug(f)[0], 5 * tw(f)[0])),
        jaw=lambda f: 6 + 9 * tug(f - 2)[0], snout=lambda f: -5 * tug(f)[0], ear=lambda f: A((-16, -16)) * tug(f - 2)[0],
        tail=tail(lambda f: 13 * tw(f - 2)[0], lambda f: 16 + 14 * tug(f - 1)[0]),
    ), feet, True


def stuckout():
    """いちど沈んでから、全身で引き抜く。頭が上へ抜け、よろけて立ち直る"""
    N, s, S = SO_N, ST, STAND
    pl = {"fl": [(-99, 22, STUCK["fl"]), (29, 99, S["fl"])], "fr": [(-99, 99, 0)], "rr": [(-99, 14, STUCK["rr"]), (20, 99, S["rr"])], "rl": [(-99, 27, STUCK["rl"]), (34, 99, S["rl"])]}
    pl["fr"] = [(-99, 30, STUCK["fr"]), (36.5, 99, S["fr"])]
    feet = Feet(pl, lift=18, roll=26, rollf=5)
    return N, base(
        pos=K((0, (0, 0, -30)), (6, (0, 0, -33)), (13, (0, 0, -20)), (18, (-24, 0, -22)), (22, (-22, 0, -22)), (28, (-8, 0, -28)), (34, (6, 0, -18)), (40, P0)),
        rot=K((0, (0, 11, 0)), (6, (0, 12, 0)), (13, (0, 2, 0)), (18, (0, -5, 0)), (22, (1, -5, 0)), (28, (0, 4, 0)), (34, (0, -1, 0)), (40, (0, 0, 0))),
        s1=K((0, s["s1"]), (13, (0, 5, 0)), (19, (0, -4, 0)), (28, (0, 3, 0)), (40, S1)), s2=K((0, (0, 0, 0)), (13, (0, 4, 0)), (19, (0, -4, 0)), (28, (0, 1, 0)), (40, (0, 0, 0))),
        s3=K((0, (0, 7, 0)), (6, (0, 8, 0)), (13, (0, 2, 0)), (19, (0, -9, 0)), (28, (0, 5, 0)), (40, S3)),
        neck=K((0, s["neck"]), (6, (0, 22, 0)), (13, (0, 12, 0)), (18, (0, -14, 0)), (22, (0, -16, 0)), (28, (0, 8, 2)), (40, NK)),
        reach=K((0, REACH), (12, REACH), (22, 0)), flex=K((0, FLEX), (11, FLEX), (18, 0)), head=K((0, s["head"]), (6, (0, 87, 0)), (13, (0, 66, 0)), (18, (0, -8, 0)), (21, (0, -24, 0)), (26, (-5, 6, 4)), (30, (6, 8, 14)), (34, (1, -2, 12)), (40, HD)),
        tuskw=K((0, 1), (11, 1), (15, 0), (40, 0)), pinw=K((0, 1), (10, 1), (14.5, 0), (40, 0)), pin=lambda f: SPIN + A((-10 * smooth((f - 6) / 7), 0)),
        tuskz=K((0, (DEEP, DEEP)), (6, (DEEP - 4, DEEP - 4)), (13, (-8, -8)), (16, (60, 60))),
        jaw=K((0, 6), (12, 14), (20, 20), (30, 4), (40, 3)), ear=K((0, (0, 0)), (12, (-20, -20)), (22, (-24, -24)), (30, (12, 12)), (40, (0, 0))),
        tail=tail(K((0, 0), (18, 5), (28, -8), (40, 0)), K((0, 16), (13, 34), (21, 30), (30, -6), (40, 0))),
    ), feet, False


# ---------------------------------------------------------------- Down
DOWN = {"front_knee_r": 17, "front_knee_l": 24, "chest_ground": 30, "hind_ground": 44, "side_ground": 60, "head_ground": 76, "still": 98}


LID_HALF, LID_CALM, BROW_LOOSE, BROW_CALM = 44, 20, 26, 33
WAKE = {"shut": 30, "opening": 42, "open": 62, "inhale": 72, "exhale": 90}


def awaken():
    """倒れたまま、目をゆっくり閉じ、穏やかな目を開けて、息をひとつつく。Down の最後の姿から始まる"""
    N, (n, Z, feet, _) = 96, down()
    w = WAKE
    C = {k: (lambda f, g=g: g(n)) for k, g in Z.items() if k != "tail"}
    C["tail"] = lambda f, i: Z["tail"](n, i)
    C["lid"] = K((0, LID_HALF), (4, LID_HALF), (w["shut"], LID_SHUT), (w["opening"], LID_SHUT), (w["open"], LID_CALM), (N, LID_CALM))
    C["brow"] = K((0, BROW_LOOSE), (w["opening"], BROW_CALM), (N, BROW_CALM))
    C["s3"] = K((0, (-2, 5, -5)), (w["opening"] + 12, (-2, 5, -5)), (w["inhale"], (-2, 1.5, -5)), (w["exhale"], (-2, 5, -5)), (N, (-2, 5, -5)))
    C["jaw"] = K((0, 2), (w["inhale"] - 8, 2), (w["inhale"] + 5, 8), (w["exhale"], 2), (N, 2))
    C["ear"] = K((0, (18, 16)), (w["opening"], (18, 16)), (w["open"] + 2, (8, 10)), (w["exhale"], (14, 14)), (N, (14, 14)))

    class Lie(Feet):
        def __call__(s, k, f):
            return feet(k, n)
    return N, C, Lie({}), False


def down():
    """頭を上げてよろめき、前の膝から崩れ、腰を落とし、右へゆっくり横たわる。最後に長い息を吐いて止まる。左胸の穴と左目は、上を向いて見えたまま"""
    N = 102
    fold = lambda *k: K(*k)
    C = base(
        pos=K((0, P0), (7, (10, 2, -23)), (13, (8, -3, -28)), (18, (8, -6, -48)), (24, (12, -4, -72)), (30, (14, -2, -84)), (34, (13, -2, -80)), (44, (8, -6, -92)), (60, (6, -30, -96)), (102, (6, -34, -96))),
        rot=K((0, (0, 0, 0)), (7, (-3, -2, 0)), (13, (3, 2, 0)), (18, (6, 12, 0)), (24, (1, 17, 0)), (30, (2, 17, 0)), (38, (4, 9, 0)), (44, (9, 1, 0)), (52, (30, 0, 0)), (60, (71, 0, -2)), (64, (67, 0, -2)), (70, (70, 0, -2)), (102, (70, 0, -2))),
        sink=K((0, 5), (46, 5), (60, 30), (102, 30)),
        bodyz=K((0, 0), (20, 0), (30, 1), (102, 1)),
        s1=K((0, S1), (30, (0, -2, 0)), (60, (2, 1, -3)), (72, (2, 2, -4)), (102, (2, 2, -4))), s2=K((0, (0, 0, 0)), (60, (2, 1, -3)), (72, (2, 2, -4)), (102, (2, 2, -4))),
        s3=K((0, S3), (7, (0, -6, 0)), (18, (0, 6, 0)), (30, (0, -2, 0)), (60, (0, 2, -4)), (72, (-2, 5, -5)), (82, (-2, 2.5, -5)), (94, (-2, 5, -5)), (102, (-2, 5, -5))),
        neck=K((0, NK), (7, (0, -18, 4)), (18, (0, 6, 2)), (30, (0, -10, 0)), (44, (-2, -8, 0)), (60, (-8, 0, -4)), (76, (-12, 16, -6)), (102, (-12, 16, -6))),
        head=K((0, HD), (7, (-6, -22, 10)), (13, (5, -6, 14)), (20, (-4, 14, 8)), (30, (2, 22, 6)), (36, (0, 8, 6)), (46, (6, 4, 4)), (60, (28, 14, 2)), (76, (40, 20, 0)), (102, (40, 20, 0))),
        headz=K((0, 0), (62, 0), (76, 1), (102, 1)), reach=K((0, 0), (48, 0), (74, 34), (102, 34)),
        jaw=K((0, 3), (7, 20), (16, 6), (30, 10), (46, 5), (72, 4), (82, 7), (94, 2), (102, 2)),
        ear=K((0, (0, 0)), (7, (-20, -20)), (18, (14, 14)), (30, (-4, -4)), (60, (8, 8)), (80, (16, 14)), (102, (18, 16))),
        air=K((0, 0), (34, 0), (54, 1), (102, 1)),
        brow=K((0, 0), (76, 0), (98, BROW_LOOSE), (102, BROW_LOOSE)), lid=K((0, 0), (78, 0), (99, LID_HALF), (102, LID_HALF)),      # 怒りが抜けて、まぶたが半分下りる
        # 体から見た足のずれ (前後, 左右, 上下, 足首, ひづめ)
        fold_fl=fold((0, (-20, 0, 60, 80, 60)), (48, (-20, 0, 60, 80, 60)), (60, (16, -6, 30, 44, 40)), (74, (22, -44, 22, 34, 34)), (102, (22, -46, 22, 34, 34))),
        fold_fr=fold((0, (-10, 20, 66, 84, 70)), (44, (-10, 24, 62, 84, 70)), (60, (4, 54, 46, 70, 60)), (102, (4, 54, 46, 70, 60))),
        fold_rl=fold((0, (40, 0, 60, 10, 0)), (60, (34, -4, 40, 20, 14)), (76, (34, -46, 24, 24, 18)), (102, (34, -48, 24, 24, 18))),
        fold_rr=fold((0, (30, 20, 60, 10, 0)), (44, (30, 24, 54, 10, 0)), (60, (40, 52, 36, 20, 10)), (102, (40, 52, 36, 20, 10))),
        tail=tail(K((0, 0), (10, 8), (24, -8), (44, 5), (60, -6), (74, 3), (86, 0), (102, 0)), K((0, 0), (8, 14), (30, 10), (60, 4), (72, -2), (102, -2))),
    )
    # 前足は手首（膝）をついて折れる。足先の位置、高さ、曲げをじかに決める
    kneel = {"fr": (13, 18, 114, 40), "fl": (20, 25, -12, 4)}
    back = {"rl": STAND["rl"], "rr": STAND["rr"]}

    class Kneel(Feet):
        def __call__(s, k, f):
            if k in back:
                return back[k], 0, 0, 0, 0, True
            a, b, x0, x1 = kneel[k]
            q = smooth((f - a) / (b - a))
            return x0 + (x1 - x0) * q, 0, 14 * q + 6 * math.sin(math.pi * q), 84 * q, 70 * q, q == 0
    return N, C, Kneel({}), False


# ---------------------------------------------------------------- 動きを並べて作る
ACTS = {"Idle": idle, "Walk": walk, "TuskDig": tuskdig, "RockToss": rocktoss, "ChargeStart": chargestart, "ChargeLoop": chargeloop, "ChargeStop": chargestop,
        "StuckIn": stuckin, "StuckLoop": stuckloop, "StuckOut": stuckout, "Down": down, "Awaken": awaken}
ONLY = os.environ.get("ONLY", "").split()
SIZE.update({f"fold_{k}": 5 for k in LEGS})
if not ONLY:
    action("Stand", 1, base(), STILL)
for n, fn in sorted(ACTS.items(), key=lambda x: x[0] not in ("TuskDig", "ChargeLoop", "StuckLoop")):      # つなぐ先を先に作る
    if ONLY and n not in ONLY:
        continue
    N, C, feet, loop = fn()
    if n == "Stand":
        continue
    action(n, N, C, feet, loop, .6 if n.startswith(("Charge", "StuckIn")) else 1.0)


# ---------------------------------------------------------------- 記録
MARK = {
    "TuskDig": {"牙が刺さる（1度目）": DIG["strike1"], "1度目の溝の終わり": DIG["drag1_end"], "牙が刺さる（2度目）": DIG["strike2"], "2度目の溝の終わり": DIG["drag2_end"],
                "牙が刺さる（3度目）": DIG["strike3"], "3度目の溝の終わり": DIG["drag3_end"], "かまえ。この姿で止めてよい": DIG["hold"]},
    "ChargeStart": {"沈んでためる": 6, "後ろ足で押し出す": 13, "全速になる": 32},
    "ChargeStop": {"前足を突っぱる": 8, "止まる": 29, "頭が上がる": 34},
    "StuckIn": {"牙が刺さる。画面をゆらす": 9, "体が止まる": 16, "腰が一番高い": 20, "後ろ足が落ちる。画面をゆらす": 28},
    "StuckLoop": {"左へねじって引く": 17, "力が抜ける": 30, "右へねじって引く": 51, "力が抜ける（2度目）": 63},
    "StuckOut": {"最後の力をためる": 6, "牙が抜ける": 15, "頭が一番高い": 21, "よろける": 28},
    "Down": {"よろめく": 7, "右の前の膝をつく": DOWN["front_knee_r"], "左の前の膝をつく": DOWN["front_knee_l"], "胸が着く": DOWN["chest_ground"], "腰が落ちる": DOWN["hind_ground"],
             "右の横腹が着く。画面をゆらす": DOWN["side_ground"], "頭が着く": DOWN["head_ground"], "長い息を吐く": 82, "眉の怒りが抜け始める": 76, "まぶたが下り始める": 78, "止まる。ここから胸の穴を閉じる演出へ": DOWN["still"]},
    "Awaken": {"目を閉じきる。このころに Healed を 0→1 にし終える": WAKE["shut"], "目が開き始める": WAKE["opening"], "穏やかな目になる": WAKE["open"], "息を吸いきる": WAKE["inhale"], "息を吐き終える": WAKE["exhale"]},
}
BONE = {"fl": "hoof_l", "fr": "hoof_r", "rl": "toes_l", "rr": "toes_r"}
LABEL = {"fl": "左前", "fr": "右前", "rl": "左後ろ", "rr": "右後ろ"}
info = {}
for n, (rows, feet, loop) in ROWS.items():
    N = len(rows) - 1
    d = {"frames": N, "seconds": round(N / FPS, 2), "loop": bool(loop)}
    X = [round(float(feet.X(f)), 1) for f in range(N + 1)]
    if max(map(abs, X)) > 0:
        d["travel_cm"] = X
        d["speed_cm_s"] = {"Walk": WALK_CMS, "ChargeLoop": CH_CMS}.get(n, [round((feet.X(f + .5) - feet.X(f - .5)) * FPS) for f in range(N + 1)])
    st = []
    for k, v in (feet.plants.items() if n not in ("Down", "Awaken") else ()):
        for on, off, *_ in v:
            if loop:
                if off - on < N - .01:
                    st.append({"frame": round(on % N, 1), "foot": LABEL[k], "bone": BONE[k]})
            elif 0 < on <= N:
                st.append({"frame": round(on, 1), "foot": LABEL[k], "bone": BONE[k]})
    d["footsteps"] = sorted(st, key=lambda x: x["frame"])
    tips = {b[-1]: [(P[b] + D[b] @ (TIP[b] - HEAD[b])) for D, P, _ in rows] for b in TUSKS}
    if min(p.z for p in tips["l"]) < 0:
        d["tusk_in_ground"] = {}
        for s, nm in (("l", "左"), ("r", "右")):
            z = [p.z < 0 for p in tips[s]]
            run, out = None, []
            for f in range(N + 2):
                on = f <= N and z[f]
                if on and run is None:
                    run = f
                if not on and run is not None:
                    out.append([run, f - 1])
                    run = None
            d["tusk_in_ground"][nm] = [{"from": a, "to": b, "depth_cm": round(-min(p.z for p in tips[s][a:b + 1]), 1), "tip_at_from_cm": [round(float(q), 1) for q in tips[s][a]]} for a, b in out]
    if n in MARK:
        d["events"] = [{"frame": f, "what": w} for w, f in MARK[n].items()]
    if n == "RockToss":
        path, v, nose = rock_path(rows)
        q = lambda p: [round(float(x), 1) for x in p]
        t, s_, r = TOSS["nose_touch"], TOSS["scoop"], TOSS["release"]
        d["rock"] = {"radius_cm": ROCK_R, "center_cm": [q(p) for p in path], "note": "center_cm は体の原点から見た石の中心（1コマごと）。離れた後は、まっすぐ飛ばした時の例。ゲームでは離れたコマから、狙いへ飛ばし直す",
                     "nose_touch": {"frame": t, "nose_cm": q(nose[t]), "rock_cm": q(path[t])}, "scoop": {"frame": s_, "nose_cm": q(nose[s_]), "rock_cm": q(path[s_])},
                     "release": {"frame": r, "nose_cm": q(nose[r]), "rock_cm": q(path[r]), "velocity_cm_s": q(v)}, "nose_bone": "snout"}
        d["events"] = [{"frame": t, "what": "鼻が石に触れる。ここから押す"}, {"frame": s_, "what": "鼻先を石の下へ入れる"}, {"frame": r, "what": "石が離れる"}]
    info[n] = d
os.makedirs(DEST, exist_ok=True)
json.dump({"fps": FPS, "note": "向きは前が +X、左が +Y、上が +Z（cm、骨の原点から）。root は動かない。travel_cm は、そのコマまでに体が進むはずの長さ（ゲームで位置を動かす分）。footsteps は足が着くコマ。",
           "flow": {"突進": "TuskDig → ChargeStart → ChargeLoop（くり返し）→ ChargeStop", "突進して刺さる": "ChargeLoop の最後 → StuckIn → StuckLoop（くり返し）→ StuckOut", "倒れる": "Down の最後の姿で止める", "正気に戻る": "Down → Awaken（続けて流せる。最後の姿で止める）。シェイプキー Healed は 0→1 で胸の穴が岩でふさがる"},
           "animations": info}, open(os.path.join(DEST, "anim_ooinoshishi_events.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- 書き出し
for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_start, sc.frame_end = 0, 120
sc.frame_set(0)
bpy.ops.object.select_all(action="SELECT")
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
    f.write(data.replace(here, b"ooinoshishi.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "ooinoshishi.fbx"))
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "ooinoshishi_anim.blend"), copy=True)
