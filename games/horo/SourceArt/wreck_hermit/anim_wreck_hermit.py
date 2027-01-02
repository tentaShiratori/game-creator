"""難破船のヤドカリの動きを作り、wreck_hermit.fbx を書き出す。形と骨は wreck_hermit.blend のものをそのまま使う。

  blender --background wreck_hermit.blend --python anim_wreck_hermit.py [-- 出力先]

build_wreck_hermit.py を実行し直すと FBX は Stand だけに戻る。その後に、これを実行する。
動き: Idle, Walk, Emerge, AnchorSlam, ClawSweep, ThrowShip, Hit, Defeat, Recover（30fps）と、止まった姿の Stand。
root は動かさない。上下は pelvis。前へ進む長さなどは anim_wreck_hermit_events.json に書く（FBX ができた後に書く）。
出力: wreck_hermit.fbx、wreck_hermit_anim.blend、anim_wreck_hermit_events.json。

向き: 正面 +X、左 +Y。角度（全体の軸）は x+ で右へ傾く、y+ で前へうつむく、z+ で左を向く。右腕は、はさみの平らな面の中で回す（+ で前下へ倒れる）。
解く順: 体 → 船（体に遅れるばね） → 足と腕 → 帆、海藻、ランタン（船にさらに遅れる振り子）。
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE
FPS = 30
rig, ob = bpy.data.objects["Armature"], bpy.data.objects["SK_Boss_WreckHermit"]
arm, sc = rig.data, bpy.context.scene
sc.render.fps = FPS
I3 = Matrix.Identity(3)
HEAD = {b.name: b.head_local.copy() for b in arm.bones}
TIP = {b.name: b.tail_local.copy() for b in arm.bones}
REST = {b.name: b.matrix_local.to_3x3() for b in arm.bones}
PAR = {b.name: b.parent.name if b.parent else None for b in arm.bones}
ORDER = [b.name for b in arm.bones]
A = np.array
rad = math.radians
R = lambda x=0, y=0, z=0: Euler((rad(x), rad(y), rad(z)), "XYZ").to_matrix()
SD = Vector((math.cos(rad(55)), math.sin(rad(55)), 0))      # 右のはさみの平らな面の向き
ND = Vector((SD.x, SD.y, .12)).normalized()                 # 左のはさみの平らな面の向き
AX = lambda d, a: Matrix.Rotation(rad(a), 3, d)
LEGS = ("l1", "l2", "l3", "r1", "r2", "r3")
TIPS = {k: Vector((TIP[f"leg_{k}_04"].x, TIP[f"leg_{k}_04"].y, 0)) for k in LEGS}
SMOOTH = lambda x: (lambda t: t * t * (3 - 2 * t))(min(1, max(0, x)))
sin = lambda t: math.sin(2 * math.pi * t)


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


def K(*ks):
    return pchip([f for f, _ in ks], [np.atleast_1d(A(v, float)) for _, v in ks])


# ---------------------------------------------------------------- 姿の値。書かない値は STAND のまま
SIZE = {"pos": 3, "rot": 3, "car": 3, "head": 3, "r1": 1, "rz": 1, "r2": 1, "r3": 1, "rc": 1, "th": 1, "an": 1, "anz": 1, "l1": 3, "l2": 1, "l3": 1, "lc": 1, "lt": 1,
        "eye": 2, "eyeb": 1, "lid": 1, "mad": 1, "ant": 2, "feel": 1, "mouth": 1, "jaw": 1, "floor": 1, "sink": 1, "ship": 3, "lift": 1}
# lid: まぶた（+ で閉じる、SHUT で閉じきる）。mad: まぶたの傾き（+ で内側が下がる怒り、- で外側が下がる穏やかさ）
STAND = {"lid": 20, "mad": 17}
SHUT = 78
RAISE = dict(pos=(-20, 0, 22), rot=(0, -8, 0), car=(0, -6, 0), head=(0, 5, 0), r1=-6, r2=-16, r3=-4, rc=20, an=-128, th=4)


class Act:
    """動きひとつ。ch: 値の線、feet: 足の置き方、lock: 錨を床に止める区間"""

    def __init__(s, n, loop=False, **ch):
        s.n, s.loop, s.ch, s.X = n, loop, ch, lambda f: 0.0
        s.feet = {k: [(-999, 9999, 0, 0)] for k in LEGS}
        s.lift, s.free = 34, None
        s.lock, s.w, s.h = None, lambda f: 0.0, lambda f: 0.0        # lock(f): 錨の場所、w: 錨を場所に合わせる強さ、h: はさみが錨について行く強さ
        s.start, s.end = "Idle", "Idle"
        s.events, s.extra = {}, {}
        s.bend, s.bent = {}, None

    def v(s, k, f):
        g = s.ch.get(k)
        z = np.zeros(SIZE[k]) + STAND.get(k, 0)
        return z if g is None else np.atleast_1d(A(g(f), float))


def keys(*ks):
    """(コマ, 姿の辞書) の列から、値ごとの線を作る。書いていない値は、そのコマでは決めない。最初と最後は立ち姿で埋める"""
    out = {}
    for n in {k for _, d in ks for k in d}:
        pts = [(f, d[n]) for f, d in ks if n in d]
        base = tuple(np.zeros(SIZE[n]) + STAND.get(n, 0))
        if n not in ks[0][1]:
            pts.insert(0, (ks[0][0], base))
        out[n] = K(*pts)
    return out


# ---------------------------------------------------------------- 頂点。床との当たりを数で調べる
CO = A([v.co[:] for v in ob.data.vertices])
_g = {g.index: g.name for g in ob.vertex_groups}
DOM = A([_g[max(v.groups, key=lambda x: x.weight).group] for v in ob.data.vertices])
VB = {b: CO[DOM == b] - A(HEAD[b]) for b in ORDER if (DOM == b).any()}
LOW = {b: v[::4] if len(v) > 400 else v for b, v in VB.items()}
low = lambda D, P, b: float((LOW[b] @ A(D[b]).T)[:, 2].min() + P[b].z)


def spread(k, f, act):
    """足先の場所（体の原点から）と、着いているか"""
    v = act.feet[k]
    i = max([j for j, p in enumerate(v) if p[0] <= f + 1e-6], default=0)
    on, off, x, y = v[i]
    if f <= off or i == len(v) - 1:
        return Vector((x - act.X(f), y, 0)), True
    on2, _, x2, y2 = v[i + 1]
    T_ = on2 - off
    q = (f - off) / T_
    e = .5
    va, vb = -(act.X(off + e) - act.X(off - e)) * T_, -(act.X(on2 + e) - act.X(on2 - e)) * T_       # 離れる時と着く時は、地面と同じ速さ
    a, b = x - act.X(off), x2 - act.X(on2)
    xx = a * (1 + 2 * q) * (1 - q) ** 2 + .8 * va * q * (1 - q) ** 2 + b * q * q * (3 - 2 * q) + .8 * vb * q * q * (q - 1)
    return Vector((xx, y + (y2 - y) * SMOOTH(q), act.lift * math.sin(math.pi * q ** .8) ** 1.15)), False


def reach(J, ln, start, end, carry):
    """骨 3 本の鎖を、付け根 start から end へ届かせる。carry: 体の回転（曲がる向きを保つ）"""
    q = [start + carry @ (x - J[0]) for x in J]
    d = end - start
    L = sum(ln) * .995
    miss = max(0, d.length - L)
    if miss > 0:
        end = start + d.normalized() * L
    tw = (q[3] - q[0]).rotation_difference(end - start)
    q = [start + tw @ (x - q[0]) for x in q]
    for _ in range(70):
        q[3] = end.copy()
        for i in (2, 1, 0):
            q[i] = q[i + 1] + (q[i] - q[i + 1]).normalized() * ln[i]
        q[0] = start.copy()
        for i in (0, 1, 2):
            q[i + 1] = q[i] + (q[i + 1] - q[i]).normalized() * ln[i]
        if (q[3] - end).length < .02:
            break
    return q, miss


LJ = {k: [HEAD[f"leg_{k}_0{i}"] for i in (1, 2, 3, 4)] for k in LEGS}
LN = {k: [(v[i + 1] - v[i]).length for i in range(3)] for k, v in LJ.items()}
ARM = ["arm_r_01", "arm_r_02", "arm_r_03"]
AJ = [HEAD[b] for b in ARM + ["claw_r"]]
AN_ = [(AJ[i + 1] - AJ[i]).length for i in range(3)]
LIDAX = {}
for s_, m_ in (("l", 1), ("r", -1)):
    ax = (TIP[f"eye_{s_}"] - HEAD[f"eye_{s_}"]).normalized()
    f0 = Vector((1, .25 * m_, 0))
    f0 = (f0 - ax * ax.dot(f0)).normalized()
    LIDAX[s_] = (ax.cross(f0), f0 * m_)
MISS = {}


FEEL = {}                                                     # Idle の0コマの、遅れて動く触角の値と曲げ


def late(act, k, f, d):
    """d コマ遅れた値。ほかの動きとのつなぎ目と、loop_section の終わりでは、次の姿の値に合わせる"""
    if act.loop:
        return act.v(k, (f - d) % act.n)
    v = act.v(k, f - d)
    if FEEL and act.start == "Idle":
        v = v + (FEEL[k, d] - v) * SMOOTH(1 - f / 14)
    if FEEL and act.end == "Idle":
        v = v + (FEEL[k, d] - v) * SMOOTH((f - act.n + 20) / 20)
    s = act.extra.get("loop_section")
    if s and f > s["to"] - 20:
        v = v + (act.v(k, s["from"] - d) - v) * SMOOTH((f - s["to"] + 20) / 20)
    return v


def solve(act, f, shiprel):
    """1 コマの姿。D: 骨の元の向きからの回転（全体の軸）、P: 骨の根元の場所"""
    c = lambda k: act.v(k, f)
    e = lambda v: R(*v)
    D, P = {"root": I3}, {"root": HEAD["root"].copy()}
    pos = Vector(c("pos"))

    def put(b, rel, mv=None):
        p = PAR[b]
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p] + (mv or Vector()))
        D[b] = D[p] @ rel
    fl = c("floor")[0]
    for _ in range(2 if fl > 0 else 1):                       # floor: 体を床の上にのせる強さ
        put("pelvis", e(c("rot")), pos)
        put("carapace", e(c("car")))
        put("head", e(c("head")))
        put("ship", e(A(c("ship")) + shiprel[:3]), Vector((0, 0, c("lift")[0])))
        if fl > 0:
            pos.z += fl * (-c("sink")[0] - min(low(D, P, b) for b in ("pelvis", "carapace", "ship")))
            fl = 0
    put("pelvis", e(c("rot")), pos)
    for b in ("carapace", "head", "ship"):
        P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]] + (Vector((0, 0, c("lift")[0])) if b == "ship" else Vector()))
    mv = {"pelvis": P["pelvis"] - HEAD["pelvis"], "ship": Vector((0, 0, c("lift")[0]))}
    # 右腕と、はさみと、錨
    put("arm_r_01", R(0, 0, c("rz")[0]) @ AX(SD, c("r1")[0]))
    put("arm_r_02", AX(SD, c("r2")[0]))
    put("arm_r_03", AX(SD, c("r3")[0]))
    put("claw_r", AX(SD, c("rc")[0]))
    loc = AX(SD, c("an")[0]) @ R(0, 0, 0) @ AX((TIP["anchor"] - HEAD["anchor"]).normalized(), c("anz")[0])      # はさみから見た錨の向き
    put("anchor", loc)
    w, h = act.w(f), act.h(f)
    if act.lock and (w > 0 or h > 0):
        Dt, Pt = act.lock(f)
        q = D["anchor"].to_quaternion()
        Da, Pa = q.slerp(Dt.to_quaternion(), w).to_matrix(), P["anchor"].lerp(Pt, w)
        if h > 0:                                              # はさみが、錨を持ったままついて行く
            Dc = Da @ loc.transposed()
            Pc = Pa - Dc @ (HEAD["anchor"] - HEAD["claw_r"])
            Dc, Pc = D["claw_r"].to_quaternion().slerp(Dc.to_quaternion(), h).to_matrix(), P["claw_r"].lerp(Pc, h)
            a0 = [P[b] for b in ARM] + [P["claw_r"]]
            carry = D["arm_r_01"]
            q_, miss = reach(a0, AN_, P["arm_r_01"], Pc, I3)
            if miss > .5 and h > .99:
                MISS.setdefault("arm_r", []).append((f, round(miss)))
            for i, b in enumerate(ARM):
                D[b] = (a0[i + 1] - a0[i]).rotation_difference(q_[i + 1] - q_[i]).to_matrix() @ D[b]
                P[b] = q_[i]
            P["claw_r"], D["claw_r"] = q_[3], Dc
        D["anchor"], P["anchor"] = Da, Pa
        mv["anchor"] = D["claw_r"].transposed() @ (Pa - P["claw_r"]) - (HEAD["anchor"] - HEAD["claw_r"])
    else:
        mv["anchor"] = Vector()
    put("claw_thumb_r", AX(SD, c("th")[0]))
    put("arm_l_01", e(c("l1")))
    put("arm_l_02", AX(ND, c("l2")[0]))
    put("arm_l_03", AX(ND, c("l3")[0]))
    put("claw_l", AX(ND, c("lc")[0]))
    put("claw_thumb_l", AX(ND, c("lt")[0]))
    rest = c("floor")[0]
    for s, AXS in (("r", SD), ("l", ND)):                       # はさみは床を突きぬけない。倒れている間は床にのせる
        if act.free and act.n == EM["end"] or (s == "r" and h > 0):
            continue
        ns = [f"arm_{s}_01", f"arm_{s}_02", f"arm_{s}_03", f"claw_{s}", f"claw_thumb_{s}"]
        D0 = {b: D[b].copy() for b in ns}
        q = P[ns[3]] + D[ns[3]] @ (TIP[ns[3]] - HEAD[ns[3]]) - P[ns[0]]
        ax = Vector((0, 0, 1)).cross(Vector((q.x, q.y, 0)).normalized())

        def turn(a):
            for b in ns:
                if b != ns[0]:
                    P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]])
                D[b] = AX(ax, a) @ D0[b]
            return min(low(D, P, ns[3]), low(D, P, ns[4])) + 2
        z = turn(0)
        if z < 0 or rest > 0:
            lo, hi = (-60.0, 0.0) if z < 0 else (0.0, 40.0)
            if turn(lo) > 0 > turn(hi):
                for _ in range(12):
                    m = (lo + hi) / 2
                    lo, hi = (m, hi) if turn(m) > 0 else (lo, m)
            else:
                lo = 40.0 if z >= 0 else -60.0
            turn(lo if z < 0 else lo * rest)
    if act.lock and w > 0:                                      # はさみを床から上げた後でも、錨は決めた場所に残る
        mv["anchor"] = D["claw_r"].transposed() @ (P["anchor"] - P["claw_r"]) - (HEAD["anchor"] - HEAD["claw_r"])
    # 脚。足先は床に残る
    DN = {}
    for k in LEGS:
        off, dn = spread(k, f, act)
        tgt = TIPS[k] + off
        fr = act.free(k, f) if act.free else 0.0
        ns = [f"leg_{k}_0{i}" for i in (1, 2, 3, 4)]
        hip = P["pelvis"] + D["pelvis"] @ (LJ[k][0] - HEAD["pelvis"])
        ft = I3
        if isinstance(fr, tuple):                              # (体に付く強さ, 体から見た足先のずれ, すねの傾き)
            a, d, tilt = fr
            g = P["pelvis"] + D["pelvis"] @ (TIPS[k] + Vector(d) - HEAD["pelvis"])
            tgt, dn = tgt.lerp(g, a), dn and a < .001
            o = Vector((TIPS[k] - LJ[k][0]).to_2d()).normalized()
            ft = Matrix.Rotation(rad(tilt), 3, Vector((-o.y, o.x, 0)))
        ank = tgt + ft @ (LJ[k][3] - TIP[ns[3]])
        q_, miss = reach(LJ[k], LN[k], hip, ank, D["pelvis"])
        if miss > .5 and dn:
            MISS.setdefault(k, []).append((f, round(miss)))
        for i in range(3):
            a, b = D["pelvis"] @ (LJ[k][i + 1] - LJ[k][i]), q_[i + 1] - q_[i]
            D[ns[i]], P[ns[i]] = a.rotation_difference(b).to_matrix() @ D["pelvis"], q_[i]
        D[ns[3]], P[ns[3]] = ft, q_[3]
        DN[k] = dn
    # 顔
    for s, m in (("l", 1), ("r", -1)):
        y = c("eye")
        put(f"eyestalk_{s}", R(0, y[0], y[1]))
        put(f"eye_{s}", R(0, c("eyeb")[0], 0))
        a_, f_ = LIDAX[s]
        put(f"lid_{s}", AX(f_, c("mad")[0]) @ AX(a_, c("lid")[0]))
        for i in range(1, 6):                                  # 触角。先ほど遅れる
            v = late(act, "ant", f, 2.6 * i)
            put(f"antenna_{s}_0{i}", R(0, v[0] * (.55 if i > 1 else 1) + (shiprel[3] * .35 * i), (v[1] * m + shiprel[4] * .3) * (.5 if i > 1 else 1)))
        for i in (1, 2):
            g = late(act, "feel", f, 3 * i)[0]
            put(f"antennule_{s}_0{i}", R(0, g, 0))
        o = c("mouth")[0]
        put(f"mouth_{s}", R(-o * m, -o * .4, 0))
        put(f"mouth_tip_{s}", R(-o * .5 * m, o * .3, 0))
        put(f"mandible_{s}", R(-c("jaw")[0] * m, 0, 0))
        ns, D0 = [f"antenna_{s}_0{i}" for i in range(1, 6)], {}
        D0 = {b: D[b].copy() for b in ns}

        def bend(a):                                           # 触角が床に届いたら、先のほうから床の上でたわめる
            zs = []
            for i, b in enumerate(ns):
                P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]])
                D[b] = R(0, -a * (.25, .5, .8, 1, 1)[i], 0) @ D0[b]
                zs.append(P[b].z + (D[b] @ (TIP[b] - HEAD[b])).z)
            return min(zs)
        k_ = (s, round(f, 3))
        if act.n == EM["end"] and f < EM["up"]:
            pass
        elif act.bent is not None:
            bend(act.bent.get(k_, 0.0))
        else:                                                   # 1回目に曲げる角度を調べ、2回目はコマの間でならして使う
            a = 0.0
            while bend(a) < 4 and a < 110:
                a += 2
            act.bend[k_] = a if a < 110 else 60.0
    for b in ("mast_01", "mast_02", "yard"):
        k = {"mast_01": 0, "mast_02": .30, "yard": .55}[b]
        put(b, R(*(shiprel[:3] * k)))
    return D, P, mv, DN


# ---------------------------------------------------------------- 遅れて揺れる物
def spring(u, w, z, n, loop, x0=None, acc=None, lim=40):
    """u を追いかけるばね。acc があれば力として足す。loop は落ち着くまで何周か回す"""
    u = A(u, float)
    x, v = (u[0].copy() if x0 is None else A(x0, float)), np.zeros(u.shape[1])
    sub, dt = 6, 1 / FPS / 6
    out = None
    for lap in range(10 if loop else 1):
        out = [x.copy()]
        for f in range(n):
            for i in range(sub):
                t = (i + 1) / sub
                a = w * w * (u[f] * (1 - t) + u[f + 1] * t - x) - 2 * z * w * v
                if acc is not None:
                    a = a + acc[f] * (1 - t) + acc[f + 1] * t
                v = v + a * dt
                x = np.clip(x + v * dt, -lim, lim)
            out.append(x.copy())
    out = A(out)
    if loop:
        out += (out[0] - out[-1]) * (np.arange(n + 1) / n)[:, None]
    return out


def accel(p, n, loop):
    """場所の列から、少しならした加速度（cm/秒²）"""
    p = A(p, float)
    if loop:
        st = p[n] - p[0]
        q = np.concatenate([p[n - 3:n] - st, p, p[1:4] + st])
    else:
        q = np.concatenate([[p[0]] * 3, p, [p[n]] * 3])
    a = np.zeros_like(q)
    a[1:-1] = (q[2:] - 2 * q[1:-1] + q[:-2]) * FPS * FPS
    a = np.stack([np.convolve(a[:, i], A([1, 2, 3, 2, 1]) / 9, "same") for i in range(3)], 1)
    return np.clip(a[3:3 + n + 1], -900, 900)


HANG = []                                                     # (骨, 長さ, 減り方, 船といっしょに傾く割合)
for b in ORDER:
    if b.startswith("sail"):
        HANG.append((b, 70 if b.endswith("1") else 60, .30, .55 if b.endswith("1") else .35))
    elif b.startswith("weed"):
        HANG.append((b, 95 if b.endswith("1") else 75, .34, .45 if b.endswith("1") else .25))
    elif b.startswith("lantern"):
        HANG.append((b, 62, .16, .1))
SEC, ROWS = {}, {}


def settle(x, n, a, b, head=6, tail=16):
    """つなぎ目で、前後の動きの揺れに合わせる"""
    for f in range(n + 1):
        if a is not None:
            x[f] += (a - x[f]) * SMOOTH(1 - f / head)
        if b is not None:
            x[f] += (b - x[f]) * SMOOTH((f - n + tail) / tail)
    return x


def action(name, act):
    n, loop = act.n, act.loop
    a0, b0 = (None, None) if loop else (SEC.get((act.start, 1 if act.start not in ("Idle",) else 0)), SEC.get((act.end, 0)))
    MISS.clear()
    zero = np.zeros(5)
    pre = [solve(act, f % n if loop else f, zero) for f in range(n + 1)]
    px_ = [A(r[1]["pelvis"]) + A((act.X(f), 0, 0)) for f, r in enumerate(pre)]
    act.bent = {}
    for s in ("l", "r"):                                       # 触角の曲げを、広めに取ってからならす
        q = A([act.bend.get((s, float(f % n if loop else f)), act.bend.get((s, f % n if loop else f), 0.0)) for f in range(n + 1)], float)
        q = np.pad(q, 9, "wrap" if loop else "edge")
        q = np.array([q[max(0, i - 3):i + 4].max() for i in range(len(q))])
        g = np.hanning(7)
        q = np.convolve(q, g / g.sum(), "same")[9:-9]
        L = act.extra.get("loop_section")
        for f in range(n + 1):
            if FEEL and act.start == "Idle":
                q[f] += (FEEL[s] - q[f]) * SMOOTH(1 - f / 14)
            if FEEL and act.end == "Idle":
                q[f] += (FEEL[s] - q[f]) * SMOOTH((f - n + 20) / 20)
            if L:
                q[f] += (q[L["from"]] - q[f]) * SMOOTH((f - L["to"] + 20) / 20)
        act.bent.update({(s, f): q[f] for f in range(n + 1)})
    if name == "Idle":
        FEEL.update({("ant", 2.6 * i): late(act, "ant", 0, 2.6 * i) for i in range(1, 6)} | {("feel", 3 * i): late(act, "feel", 0, 3 * i) for i in (1, 2)} | {s: act.bent[s, 0] for s in ("l", "r")})
    # 船: 体の向きを追いかけるばね。体が急に動くと、置いていかれて傾く
    ang = A([[math.degrees(x) for x in r[0]["pelvis"].to_euler("XYZ")] for r in pre])
    ac = accel(px_, n, loop)
    drive = np.stack([-ac[:, 1], ac[:, 0] + .35 * ac[:, 2], 0 * ac[:, 0]], 1) * .055
    w, z = 2 * math.pi * 1.05, .30
    xs = spring(ang, w, z, n, loop, None if a0 is None else ang[0] + a0["ship"][:3], -drive, 400) - ang
    xs = np.clip(xs * .62, -9, 9)
    wav = spring(ang[:, 1:], 2 * math.pi * 1.5, .25, n, loop, None, ac[:, :2] * A((.25, .25)), 400) - ang[:, 1:]
    rel = np.concatenate([xs, np.clip(wav, -14, 14)], 1)
    if not loop:
        settle(rel, n, a0 and a0["ship"], b0 and b0["ship"])
    def back(x):                                               # loop_section の終わりを、始めと同じ揺れに戻す
        s = act.extra.get("loop_section")
        for f in range(s["to"] - 24, s["to"] + 1) if s else ():
            x[f] += (x[s["from"]] - x[f]) * SMOOTH((f - s["to"] + 24) / 24)
    back(rel)
    MISS.clear()
    rows = [solve(act, f % n if loop else f, rel[f % n if loop else f]) for f in range(n + 1)]
    sec = [{"ship": rel[0]}, {"ship": rel[n]}]
    for b, L, dmp, fol in HANG:
        p = PAR[b]
        first = not (p.startswith(b[:4]))
        pv = [A(r[1][p] + r[0][p] @ (HEAD[b] - HEAD[p])) + A((act.X(f), 0, 0)) for f, r in enumerate(rows)]
        ac = accel(pv, n, loop)
        g = math.degrees(1) / L
        u = np.zeros((n + 1, 2)) if first else TH * 1.15
        th = spring(u, math.sqrt(980 / L) * (1.0 if first else 1.25), dmp, n, loop, None if a0 is None else a0[b], np.stack([-ac[:, 1], ac[:, 0]], 1) * g * (.75 if first else .35), 38)
        wind = np.stack([1.6 * np.sin(2 * np.pi * (np.arange(n + 1) * max(1, round(n / 75)) / n + (hash_(b)))), 1.2 * np.sin(2 * np.pi * (np.arange(n + 1) * max(1, round(n / 60)) / n + hash_(b + "y")))], 1)
        th = th + wind * (1.4 if b.startswith("sail") else .8)
        if not loop:
            settle(th, n, a0 and a0[b], b0 and b0[b])
        back(th)
        TH = th
        sec[0][b], sec[1][b] = th[0], th[n]
        sh = "yard" if b.startswith("sail") else "ship"
        for f, (D, P, mv, _) in enumerate(rows):
            P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p])
            q = Quaternion().slerp(D[sh].to_quaternion(), fol).to_matrix()
            D[b] = R(th[f][0], th[f][1], 0) @ q
    SEC[name, 0], SEC[name, 1] = sec
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    ac_ = bpy.data.actions.new(name)
    ac_.use_fake_user = True
    rig.animation_data_create().action = ac_
    for b in ORDER:
        pb, r, p, last = rig.pose.bones[b], REST[b], PAR[b], None
        pb.rotation_mode = "QUATERNION"
        for f, (D, P, mv, _) in enumerate(rows):
            q = (r.transposed() @ (D[p].transposed() if p else I3) @ D[b] @ r).to_quaternion()
            if last is not None and last.dot(q) < 0:
                q.negate()
            last = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f, group=b)
            if b in mv or f == 0:
                pb.location = r.transposed() @ mv[b] if b in mv else (0, 0, 0)
                pb.keyframe_insert("location", frame=f, group=b)
    ac_.use_frame_range = True
    ac_.frame_start, ac_.frame_end, ac_.use_cyclic = 0, n, loop
    ROWS[name] = (rows, act)
    # 確かめ: 床より下、足のすべり、届かない所、コマごとの動きの大きさ
    under, slip, prev = {}, {}, {}
    for f, (D, P, _, dn) in enumerate(rows):
        for b in LOW if name != "Emerge" or f > 104 else ():
            z = low(D, P, b)
            if z < -2:
                a = under.setdefault(b, [f, f, 0])
                a[1], a[2] = f, round(min(a[2], z), 1)
        for k in LEGS:
            b = f"leg_{k}_04"
            t = A(P[b] + D[b] @ (TIP[b] - HEAD[b])) + A((act.X(f), 0, 0))
            if dn[k] and prev.get(k) is not None:
                slip[k] = max(slip.get(k, 0), round(float(np.linalg.norm(t - prev[k])), 2))
            prev[k] = t if dn[k] else None
    jump = max((max((A(rows[f + 1][1][b]) - A(rows[f][1][b])).__abs__().max() for f in range(n)), b) for b in ORDER) if n > 1 else 0
    if name == "Defeat":
        print("   END claw_r", round(low(*rows[n][:2], "claw_r")), "ship", round(low(*rows[n][:2], "ship")), "rel", rel[n].round(1))
    print("ACTION", name, n, "MISS", {k: (v[0], v[-1], max(x[1] for x in v)) for k, v in MISS.items()}, "UNDER", under, "SLIP", slip, "FAST", jump)
    return rows


hash_ = lambda s: (sum(ord(c) * (i + 7) * 31 for i, c in enumerate(s)) % 97) / 97


def world(act, f, b="anchor"):
    D, P, _, _ = solve(act, f, np.zeros(5))
    return D[b], P[b]


AV = LOW["anchor"]
zmin = lambda D, P: float((AV @ A(D).T)[:, 2].min() + P.z)


def tipof(D, P):
    """錨の一番低い点"""
    v = VB["anchor"] @ A(D).T + A(P)
    return v[v[:, 2].argmin()]


def fit(pose, key, lo, hi, z, b="anchor", feet=None):
    """骨 b の一番低い所が高さ z になるように、pose の key の角度を決める"""
    def g(x):
        p = dict(pose)
        if key == "l1x":
            p["l1"] = (x, *pose["l1"][1:])
        else:
            p[key] = x
        if callable(p.get("an")):
            p["an"] = p["an"](p)
        D, P, _, _ = solve(Act(1, **{k: (lambda f, v=v: v) for k, v in p.items()}), 0, np.zeros(5))
        return low(D, P, b) - z, p
    a, c = g(lo)[0], g(hi)[0]
    if a * c > 0:
        print("   FIT NG", key, round(a), round(c))
        return g(lo if abs(a) < abs(c) else hi)[1]
    for _ in range(18):
        m = (lo + hi) / 2
        q = g(m)[0]
        lo, hi, a = (m, hi, q) if q * a > 0 else (lo, m, a)
    print("   FIT", key, round(m, 1), "an", g(m)[1].get("an"))
    return g(m)[1]


def rest_of(D):
    """錨が床に寝て落ち着く向き。重さの中心が一番低くなる面を下にする"""
    b = bmesh.new()
    for v in AV:
        b.verts.new(v)
    bmesh.ops.convex_hull(b, input=b.verts[:])
    b.normal_update()
    cm, best = Vector(AV.mean(0)), None
    for f in b.faces:
        n = f.normal
        h = (f.verts[0].co - cm).dot(n)
        p = cm + n * h
        if f.calc_area() < 400:
            continue
        ins = all((l.link_loop_next.vert.co - l.vert.co).cross(p - l.vert.co).dot(n) > -60 for l in f.loops)
        w = D @ n
        q = w.rotation_difference(Vector((0, 0, -1)))
        if ins and (best is None or abs(h) < best[0]):
            best = (abs(h), q.to_matrix() @ D)
    b.free()
    return best[1]


# ================================================================ 動き
def idle():
    """船がきしみながら揺れ、触角が前を探る"""
    n = 150
    t = lambda f: f / n
    return Act(n, True,
               pos=lambda f: (1.5 * sin(t(f)), 5 * sin(t(f)), -7 * (1 - math.cos(4 * math.pi * t(f))) / 2),
               rot=lambda f: (-1.5 * sin(t(f)), .8 * sin(2 * t(f)), 0), car=lambda f: (0, -1.3 * sin(2 * t(f)), 1.2 * sin(t(f))),
               ship=lambda f: (2.3 * (sin(t(f) - .09) - sin(-.09)), 1.0 * (sin(2 * t(f) - .12) - sin(-.12)), 0),
               head=lambda f: (0, 1.5 * sin(2 * t(f)), 4 * sin(t(f))), eye=lambda f: (2.5 * sin(2 * t(f)), 7 * sin(t(f))),
               ant=lambda f: (9 * sin(2 * t(f)) + 4 * sin(3 * t(f)), 11 * sin(t(f)) + 5 * sin(3 * t(f))), feel=lambda f: 7 * sin(5 * t(f)),
               mouth=lambda f: 3 * sin(3 * t(f)), jaw=lambda f: 3 * sin(4 * t(f)),
               r1=lambda f: 1.6 * sin(2 * t(f)), rc=lambda f: 1.4 * sin(2 * t(f) - .1) - 1.4 * sin(-.1), an=lambda f: 2.2 * (sin(2 * t(f) - .2) - sin(-.2)), th=lambda f: -1.5 * (1 - math.cos(4 * math.pi * t(f))) / 2,
               l1=lambda f: (1.5 * sin(2 * t(f)), 0, 0), lc=lambda f: 2 * sin(2 * t(f)), lt=lambda f: 5 * (1 - math.cos(4 * math.pi * t(f))) / 2)


WALK_N, STRIDE = 72, 156.0
WALK_ON = {"l3": 0, "r2": 12, "l1": 24, "r3": 36, "l2": 48, "r1": 60}


def walk():
    """6本の脚が、左後ろから順に1本ずつ前へ出る。着くたびに、体がずしりと沈む"""
    n, sw = WALK_N, 16
    a = Act(n, True)
    a.X = lambda f: STRIDE * f / n
    for k, on in WALK_ON.items():
        st = n - sw
        mid = -STRIDE * st / n / 2
        a.feet[k] = [(on + j * n, on + j * n + st, a.X(on + j * n) - mid, 0) for j in (-2, -1, 0, 1, 2)]
    bump = lambda f: (1 - math.cos(2 * math.pi * 6 * (f - 3) / n)) / 2
    t = lambda f: f / n
    a.ch = dict(pos=lambda f: (2.5 * sin(6 * t(f)), 7 * sin(t(f) + .1), -12 + 9 * bump(f)), rot=lambda f: (-2.4 * sin(t(f) + .1), 1.5 + .8 * sin(6 * t(f) + .2), 2.0 * sin(t(f) + .3)),
                car=lambda f: (0, 1 * sin(6 * t(f)), 2 * sin(t(f) + .2)), head=lambda f: (1.5 * sin(t(f)), 1.2 * sin(6 * t(f) + .3), -3 * sin(t(f) + .3)),
                r1=lambda f: 2.5 * sin(t(f)), rc=lambda f: 1.5 * sin(6 * t(f) + .1), an=lambda f: 5 * sin(t(f) + .15) + 2 * sin(6 * t(f)), l1=lambda f: (3 * sin(t(f) + .5), 0, 3 * sin(t(f))), lc=lambda f: 4 * sin(t(f) + .3),
                ship=lambda f: (2.0 * sin(t(f) - .05), 0, 1.5 * sin(t(f) + .1)), eye=lambda f: (2 * sin(6 * t(f)), 3 * sin(t(f))), ant=lambda f: (5 * sin(2 * t(f)), 7 * sin(t(f))), feel=lambda f: 5 * sin(3 * t(f)),
                mouth=lambda f: 3 * sin(2 * t(f)))
    a.events = {on: f"足が着く（{LABEL[k]}）" for k, on in WALK_ON.items()}
    return a


LABEL = {"l1": "左前", "l2": "左中", "l3": "左後ろ", "r1": "右前", "r2": "右中", "r3": "右後ろ"}
SLAM = {"ready": 30, "swing": 50, "hit": 59, "stuck": 62, "tug1": 78, "tug2": 96, "out": 116, "end": 158}


def stick(a, hit, deep, first, lever=None):
    """a の hit のコマの錨を、爪がちょうど床に着く高さへ直し、deep だけ沈んで止める"""
    D, P = world(a, hit)
    touch = P - Vector((0, 0, zmin(D, P)))
    d = D @ (TIP["anchor"] - HEAD["anchor"])
    way = (Vector((d.x, d.y, 0)).normalized() * .35 + Vector((0, 0, -1))).normalized()
    a.fix = round(float(P.z - touch.z), 1)
    far = VB["anchor"][(VB["anchor"] @ A((TIP["anchor"] - HEAD["anchor"]).normalized())).argmax()]
    tip = D @ Vector(far) + touch                              # 錨の下のとがり
    side = Vector((0, 0, 1)).cross(Vector((d.x, d.y, 0)).normalized())

    def lock(f):                                               # lever: 錨の下のとがりを支点に、柄がてこのように起きる角度
        p = touch + way * deep * SMOOTH((f - hit) / (first - hit)) if f > hit else touch
        if not lever:
            return D, p
        L, c = AX(side, lever(f)), tip + (p - touch)
        return L @ D, c + L @ (p - c)
    return lock


def slam():
    """錨を振りかぶって止まり、前へたたきつける。爪が床に刺さって抜けず、体がねじれて左の穴が前を向く"""
    s = SLAM
    up = dict(RAISE, ship=(0, 0, 8), rz=-38, rot=(0, -9, -4), pos=(-28, 0, 22), car=(0, -7, 4), lid=8, mad=24, l1=(8, 0, -6), lt=-10, mouth=16, jaw=10, ant=(-26, 6), eye=(-10, 0), feel=-10)
    dn = dict(ship=(0, 0, 0), pos=(58, 4, -46), rot=(3, 9, -9), car=(0, 7, 2), head=(0, -5, 8), r1=-6, rz=42, r2=30, r3=20, rc=38, an=-146, th=-4, l1=(14, 0, 10), lc=-10, lt=6, mouth=22, jaw=14, ant=(-34, 8), eye=(6, 4), feel=-20, lid=12, mad=24)
    dn = fit(dn, "r1", -60, 30, 0)
    st = dict(pos=(100, 26, -52), rot=(5, 7, -21), car=(0, 5, -3), head=(0, -2, 16), r1=dn["r1"], rz=42, r2=30, r3=20, rc=38, an=-146, th=-6, l1=(10, 0, 6), lc=-6, lt=0, mouth=6, jaw=4, ant=(4, 4), eye=(4, 6), feel=6, lid=34, mad=12)
    tug = lambda k, y=0: dict(st, pos=(100 - 2 * k, 26 + 4 * k, -52 + 15 * k), rot=(5 - 2 * k, 7 - 3 * k, -21 + y), car=(0, 5 - 6 * k, -3), lid=34 - 20 * k, mad=12 + 12 * k, mouth=6 + 10 * k, ant=(4 - 16 * k, 4))
    back = dict(pos=(-26, 2, -6), rot=(0, -6, -8), car=(0, -5, 0), head=(0, 4, 6), r1=-2, rz=24, r2=10, r3=8, rc=22, an=-104, th=-4, lid=16, mad=18, mouth=10, ant=(-12, 2))
    a = Act(s["end"], **keys((0, {}), (10, dict(pos=(14, 0, -22), rot=(0, 3, 0), an=-12, r1=2, lid=24, mad=22, rz=-34)), (s["ready"], up), (s["ready"] + 8, dict(up, pos=(-30, 0, 24), rot=(0, -10, -4))), (s["swing"], dict(up, pos=(-32, 0, 25), rot=(0, -11, -4))),
                            (s["hit"], dn), (s["stuck"] + 2, dict(dn, pos=(58, 6, -56))), (70, st), (s["tug1"] - 4, tug(.1)), (s["tug1"], tug(1, 2)), (s["tug1"] + 6, tug(.9, 3)), (s["tug1"] + 11, tug(0)), (s["tug2"] - 3, tug(.1)), (s["tug2"] + 2, tug(1.1, 4)), (s["tug2"] + 7, tug(1, 4)),
                            (s["tug2"] + 11, tug(.3)), (s["out"], tug(.5, 6)), (s["out"] + 9, back), (s["out"] + 20, dict(pos=(-6, 0, -16), rot=(1, 2, -3), car=(0, 1, 0), head=(0, 0, 2), r1=3, rz=6, r2=2, r3=2, rc=4, an=-18, th=0, lid=22, mad=17, mouth=2, ant=(5, 0), eye=(2, 0))), (s["end"], {k: tuple(np.zeros(SIZE[k]) + STAND.get(k, 0)) for k in {**up, **dn, **st}})))
    lv = K((s["stuck"], 0), (70, 3), (s["tug1"] - 4, 3), (s["tug1"], 5), (s["tug1"] + 6, 4.5), (s["tug1"] + 11, 4), (s["tug2"] - 3, 4), (s["tug2"] + 2, 6), (s["tug2"] + 7, 5.5), (s["tug2"] + 11, 5), (s["out"], 8), (s["out"] + 12, 0))
    a.ch["an"] = lambda f, g=a.ch["an"]: g(f) + lv(f)          # 柄が起きる分、はさみの中で錨が回る
    a.lock = stick(a, s["hit"], 46, s["stuck"], lambda f: float(lv(f)[0]))
    a.w = lambda f: SMOOTH((f - s["hit"] + 5) / 5) if f < s["out"] else 1 - SMOOTH((f - s["out"]) / 9)
    a.h = a.w
    a.feet["l1"] = [(-999, 62, 0, 0), (71, 126, -34, 26), (137, 999, 0, 0)]                     # 体がねじれる分、左の前足を踏みかえる
    a.feet["l2"] = [(-999, 64, 0, 0), (74, 130, -30, -14), (141, 999, 0, 0)]
    a.feet["l3"] = [(-999, 50, 0, 0), (62, 120, 36, 4), (133, 999, 0, 0)]
    a.feet["r3"] = [(-999, 52, 0, 0), (64, 124, 22, -2), (136, 999, 0, 0)]
    a.feet["r1"] = [(-999, 10, 0, 0), (21, 51, -30, 6), (60, 112, 26, 10), (122, 138, -20, 4), (149, 999, 0, 0)]
    D, P = a.lock(s["hit"])
    a.events = {10: "沈んでためる", s["ready"]: "振りかぶって止まる。声をかける合図の始め", s["swing"]: "振り下ろし始め。合図の終わり", s["hit"]: "錨の爪が床に当たる。画面をゆらす", s["stuck"]: "錨が刺さって抜けなくなる。左の穴をねらえる始め",
                s["tug1"]: "引っぱる（1度目）", s["tug2"]: "引っぱる（2度目）", s["out"]: "錨が抜ける。ねらえる終わり"}
    a.extra = {"anchor_hit_cm": tipof(D, P), "anchor_in_ground": {"from": s["hit"], "to": s["out"], "depth_cm": 46}, "weak_window": {"from": s["stuck"] + 8, "to": s["out"]}}
    return a


def sweep():
    """小さいはさみを左へ大きく開き、体ごと前を横に払う"""
    wind = dict(pos=(-14, 16, -12), rot=(-4, -2, 17), car=(0, -2, 10), head=(0, 2, -14), l1=(11, 49, -61), l2=33, l3=36, lc=28, lt=-26, r1=6, rz=-8, an=-10, lid=10, mad=24, ant=(-14, 8), mouth=12, eye=(-4, -6))
    hit = dict(pos=(34, -6, -30), rot=(4, 5, -4), car=(0, 4, -6), head=(0, -2, 4), l1=(-16, -48, -9), l2=-18, l3=3, lc=-3, lt=-22, r1=-6, rz=-16, an=12, lid=8, mad=26, ant=(-20, 0), mouth=20, eye=(2, 0))
    thru = dict(pos=(26, -20, -32), rot=(5, 4, -22), car=(0, 3, -13), head=(0, -2, 12), l1=(-28, -7, 19), l2=-52, l3=-13, lc=9, lt=2, r1=-8, rz=-20, an=20, lid=14, mad=22, ant=(6, -6), mouth=8, eye=(0, 6))
    a = Act(74, **keys((0, {}), (18, wind), (26, dict(wind, pos=(-18, 18, -12), rot=(-4, -2, 19))), (34, hit), (40, thru), (50, dict(thru, pos=(22, -18, -26), rot=(4, 3, -19), lt=8)), (74, {k: tuple(np.zeros(SIZE[k]) + STAND.get(k, 0)) for k in wind})))
    a.events = {18: "はさみを引ききる", 26: "払い始め", 34: "正面を通る。当たりの中心", 40: "払い終わり"}
    a.extra = {"hit_window": {"from": 29, "to": 40}, "hit_bone": "claw_l"}
    return a


def hit():
    """打たれて体が右へ傾き、目と触角を縮めて、踏みとどまる"""
    z = dict(pos=(-26, -22, -16), rot=(8, -6, 5), car=(3, -5, 4), head=(4, -9, 7), r1=8, rc=-6, an=14, th=-3, l1=(-14, 0, 14), lc=14, lt=-12, eye=(26, -8), eyeb=12, lid=58, mad=4, ant=(-34, 10), feel=-26, mouth=22, jaw=14)
    a = Act(36, **keys((0, {}), (5, z), (9, dict(z, pos=(-28, -24, -22), rot=(9, -5, 5), lid=52)), (19, dict(pos=(8, 6, -20), rot=(-3, 3, -2), car=(-1, 2, 0), head=(-1, 4, -3), r1=-3, rc=3, an=-6, l1=(4, 0, -3), eye=(4, 2), lid=18, mad=24, ant=(8, -3), mouth=5)), (36, {k: tuple(np.zeros(SIZE[k]) + STAND.get(k, 0)) for k in z})))
    a.events = {2: "打たれる", 9: "一番のけぞる", 19: "踏みとどまる"}
    return a


EM = {"out": 8, "hook": 34, "pull": 42, "feet": 70, "up": 104, "raise": 132, "hold": 158, "end": 190}
DEPTH = 1200


def emerge():
    """錨をつかんだ大きいはさみが先に突き出て、錨を床に掛け、体を引き上げる。6本の脚で上がりきり、錨を掲げて止まる"""
    e = EM
    up = dict(ship=(0, 0, 8), r1=-18, rz=-14, r2=-14, r3=-4, rc=20, an=-128, th=4)
    hk = dict(r1=-26, rz=32, r2=4, r3=10, rc=44, an=lambda p: -27 - p["r1"] - p["r2"] - p["r3"] - p["rc"], th=-4)
    hk = {k: v for k, v in fit(dict(hk, pos=(-40, 0, -425), rot=(0, -16, 0), car=(0, -2, 0)), "r1", -80, 30, 0).items() if k in hk}
    top = dict(RAISE, ship=(0, 0, 8), rz=-36, pos=(-22, 0, 26), rot=(0, -10, 0), car=(0, -8, 0), head=(0, 8, 0), lid=6, mad=24, l1=(6, 0, 12), l2=-6, lc=-16, lt=-26, ant=(-28, 10), mouth=22, jaw=14, feel=-10, eye=(-8, 0))
    a = Act(e["end"], **keys((0, dict(up, pos=(-60, 0, -DEPTH), rot=(0, -22, 0), car=(0, -6, 0), lid=40, ant=(40, -6))), (e["out"], dict(up, pos=(-60, 0, -1080))), (22, dict(up, pos=(-50, 0, -660), rot=(0, -22, 0), r1=-14)),
                            (e["hook"], dict(hk, pos=(-40, 0, -425), rot=(0, -16, 0), car=(0, -2, 0))), (e["pull"], dict(hk, pos=(-40, 0, -438), rot=(0, -14, 0), lid=34, head=(0, 0, 0))), (58, dict(pos=(-30, 4, -330), rot=(3, -17, -3), ant=(30, -4), car=(0, -6, 0))), (66, dict(pos=(-26, 2, -270), rot=(2, -15, -2), ship=(0, 0, 10), rz=-20)), (75, dict(rz=-54, ship=(0, 0, 12))),
                            (84, dict(pos=(0, -4, -70), rot=(-3, -6, 2), ship=(0, 0, 10), r1=-8, r2=-6, r3=-2, rc=-2, rz=-50, an=-60, th=0, head=(0, 8, 0), lid=30, mad=17, ant=(0, 0))), (e["up"] - 12, dict(ship=(0, 0, 9), rz=-34, r1=-8, pos=(6, 0, -14), rot=(0, 3, 0), car=(0, -6, 0))), (e["up"], dict(ship=(0, 0, 8), r1=0, r2=2, r3=0, rc=4, rz=-18, an=-20, pos=(4, 0, -34), rot=(1, 5, 0), head=(0, 10, 0), lid=30, ant=(8, 0), l1=(0, 0, 0), l2=0, lc=0, lt=0, mouth=0, jaw=0)),
                            (e["raise"], top), (e["raise"] + 8, dict(top, pos=(-26, 0, 30), rot=(0, -11, 0))), (e["hold"], dict(top, pos=(-24, 0, 28), rot=(0, -10.5, 0))), (e["hold"] + 16, dict(pos=(6, 0, -18), rot=(0, 2, 0), ship=(0, 0, 2), r1=0, rz=-4, r2=-2, r3=0, rc=3, an=-26)), (e["end"], {k: tuple(np.zeros(SIZE[k]) + STAND.get(k, 0)) for k in top})))
    a.start = None
    a.feet["r1"] = [(-999, 163, -24, 4), (174, 999, 0, 0)]
    a.feet["l1"] = [(-999, 168, -10, 0), (179, 999, 0, 0)]
    a.lock = stick(a, e["hook"], 30, e["hook"] + 3)
    a.w = lambda f: SMOOTH((f - e["hook"] + 7) / 7) if f < 66 else 1 - SMOOTH((f - 66) / 14)
    a.h = a.w
    land = {"l1": 76, "r1": 80, "l2": 84, "r2": 88, "l3": 92, "r3": 96}
    a.land = land

    def free(k, f):                                             # 水の中では体に付いて動き、ふちを越えて1本ずつ着く
        q = SMOOTH((f - land[k] + 14) / 14)
        o = (TIPS[k] * Vector((1, 1, 0)) if False else Vector((TIPS[k].x, TIPS[k].y, 0))).normalized()
        return (1 - q, tuple(o * -60 + Vector((0, 0, 60 + 130 * math.sin(math.pi * q)))), -24 * (1 - q)) if q < 1 else 0.0
    a.free = free
    a.events = {e["out"] + 2: "錨とはさみが水面から出る", e["hook"]: "錨を床に掛ける。画面をゆらす", e["pull"]: "体を引き上げ始める", **{v: f"足が着く（{LABEL[k]}）" for k, v in land.items()}, e["up"]: "体が上がりきって沈む", e["raise"]: "錨を掲げて止まる", e["hold"]: "止まりの終わり"}
    a.extra = {"rise_cm": DEPTH, "note": "床（水面）は z=0。0コマでは全身が床より下にある。床や水面の見た目は UE 側で作る"}
    return a


TH_ = {"down": 26, "let": 32, "grab": 62, "lift": 92, "back": 104, "release": 109, "pick": 146, "picked": 152, "end": 186}
SHIP_L, SHIP_B, SHIP_H = 600, 190, 180


def throw():
    """錨を右わきの床に置き、前に浮かぶ別の船のふちを大きいはさみでつかみ、頭の上へ持ち上げて、前へ投げる"""
    t = TH_
    put = dict(pos=(6, -26, -40), rot=(5, 6, -12), car=(2, 4, -6), head=(0, 0, 10), r1=4, rz=-16, r3=8, rc=8, an=lambda p: 12 - p["r1"] - p["r2"] - p["r3"] - p["rc"], th=0, lid=22, mad=20)
    put = fit(put, "r2", -10, 70, -2)
    grab = dict(pos=(70, -10, -62), rot=(3, 13, 2), car=(0, 8, 4), head=(0, -14, -2), r1=6, rz=34, r2=28, r3=16, rc=30, th=6, l1=(14, 0, -10), l2=-16, lc=-22, lt=-26, lid=10, mad=24, mouth=10, ant=(-16, 8))
    grab = fit(grab, "r1", -60, 40, 18, "claw_r")
    lift = dict(ship=(0, 8, 9), pos=(-24, 0, 14), rot=(0, -9, 0), car=(0, -8, 2), head=(0, 6, 0), r1=-26, rz=-42, r2=-22, r3=-6, rc=64, th=6, l1=(-34, 0, -6), l2=-10, lc=-30, lt=-26, lid=6, mad=26, mouth=22, jaw=14, ant=(-30, 8), eye=(-8, 0))
    rel = dict(ship=(0, 5, 8), pos=(50, 0, 10), rot=(0, 3, 2), car=(0, 5, 2), head=(0, -6, 0), r1=-18, rz=-16, r2=-6, r3=4, rc=52, th=6, l1=(-20, 0, -12), lc=-14, lt=-20, lid=8, mad=26, mouth=26, jaw=16, ant=(-10, 4))
    thru = dict(ship=(0, 0, 0), pos=(70, 2, -46), rot=(0, 12, 2), car=(0, 9, 2), r1=-12, rz=34, r2=26, r3=18, rc=30, th=-20, l1=(-2, 0, -8), ant=(-34, 4), mouth=18)
    pick = dict(put, lid=24, mad=18, mouth=4, ant=(4, 0))
    a = Act(t["end"], **keys((0, {}), (t["down"], put), (t["let"] + 3, dict(put, th=-22)), (48, dict(pos=(40, -14, -36), rot=(3, 6, -2), rz=20, r1=-16, r2=18, r3=12, rc=18, th=-26, lid=14)), (t["grab"] - 5, dict(grab, th=-24)), (t["grab"], grab), (t["grab"] + 5, dict(grab, pos=(64, -8, -70), rot=(3, 14, 2))),
                            (76, dict(pos=(26, -4, -30), rot=(1, 4, 1), r1=-26, rz=0, r2=4, r3=6, rc=52)), (t["lift"], lift), (t["back"], dict(lift, pos=(-30, 0, 4), rot=(0, -14, 0), car=(0, -9, 2), rc=56)), (114, rel), (121, thru), (128, dict(thru, pos=(62, 2, -40))),
                            (t["pick"] - 4, dict(pick, th=-22)), (t["picked"], pick), (t["picked"] + 6, dict(pick, pos=(4, -18, -34))), (t["end"], {k: tuple(np.zeros(SIZE[k]) + STAND.get(k, 0)) for k in {**put, **grab, **lift}})))
    D, P = world(a, t["down"])
    a.lock = stick(a, t["down"], 34, t["down"] + 4)
    a.w = lambda f: SMOOTH((f - 8) / (t["down"] - 8)) if f < 90 else 1 - SMOOTH((f - t["picked"]) / 14)
    a.h = lambda f: a.w(f) * (1 - SMOOTH((f - t["let"]) / 7)) if f < 90 else SMOOTH((f - t["pick"] + 9) / 9) * (1 - SMOOTH((f - t["picked"]) / 14))
    a.feet["r1"] = [(-999, 34, 0, 0), (46, 72, 40, 10), (83, 105, -22, 4), (114, 138, 34, 8), (149, 999, 0, 0)]
    a.feet["l1"] = [(-999, 40, 0, 0), (52, 78, 34, 0), (89, 108, 0, 0), (117, 144, 28, 0), (155, 999, 0, 0)]
    a.events = {t["down"]: "錨を床に置く", t["let"]: "錨を離す", t["grab"]: "船のふちをつかむ", t["lift"]: "頭の上まで持ち上げる", t["release"]: "船を放す", t["pick"]: "錨をつかみ直す"}
    return a


DF = {"buckle": 16, "knees": 34, "drop": 44, "anchor": 58, "belly": 66, "still": 112}


def splay(k, q):
    """つぶれた脚。足先は外へ開き、すねが寝る"""
    o = Vector((TIPS[k].x, TIPS[k].y, 0)).normalized()
    return o * 34 * q


SINK_ = 14                                                     # 落ちた錨が床にめりこむ深さ


def defeat():
    """よろけて前脚から折れ、錨が手から落ちる。腹が床に着き、目の柄と触角が垂れて、まぶたが閉じる"""
    s = DF
    z1 = dict(pos=(-16, -14, -20), rot=(5, -7, 5), car=(0, -6, 2), head=(3, -10, 6), r1=6, r2=-4, rc=-6, an=8, eye=(10, 0), lid=40, mad=8, ant=(-26, 8), mouth=22, l1=(-8, 0, 12), lt=-16, jaw=12)
    z2 = dict(pos=(18, 6, -76), rot=(-4, 7, -2), car=(0, 1, 0), head=(0, 1, -2), ship=(0, 0, 5), r1=2, rz=-14, r2=12, r3=6, rc=14, an=-10, th=-6, eye=(18, 0), lid=30, mad=-2, ant=(10, 0), mouth=8, l1=(8, 0, 4), jaw=4)
    end = dict(pos=(22, 2, -140), rot=(5, 3, 0), car=(0, -3, 0), head=(0, 8, 0), sink=3, ship=(0, 0, 0), r1=4, rz=-36, r2=30, r3=24, rc=34, th=-12, l1=(16, 0, -6), l2=-16, l3=-20, lc=-30, lt=0, eye=(46, 0), eyeb=-56, lid=SHUT, mad=-4, ant=(18, 4), feel=34, mouth=-4, jaw=0)
    z2 = fit(fit(dict(z2, l2=-8, l3=-10, lc=-16), "r1", -70, 30, 90), "l1x", -40, 50, 6, "claw_l")
    dp = fit(dict(z2, pos=(22, 4, -98), rot=(2, 7, 0), car=(0, -1, 0), head=(0, -2, 0), r2=6, r3=4, rc=10, an=-4), "r1", -80, 30, 110)
    dp = fit(dict(dp, l2=-12, l3=-15, lc=-22), "l1x", -40, 50, 6, "claw_l")
    end = fit(fit(dict(end, floor=1), "r1", -70, 40, -3, "claw_r"), "l1x", -50, 50, -2, "claw_l")
    a = Act(120, **keys((0, {}), (8, z1), (s["buckle"], dict(z1, pos=(-6, -18, -36), rot=(6, -2, 4))), (s["knees"], z2), (s["drop"], dict(dp, th=-26, eye=(24, 0), lid=46, floor=0)), (s["belly"], dict(end, floor=1, rot=(5, 4, 0), head=(0, 4, 0), eye=(20, 0), eyeb=-12, lid=58, ant=(-6, 2), feel=8, mouth=10, lc=-30)),
                        (72, dict(end, floor=1, sink=0, rot=(4, 2.4, 0), car=(0, -4, 0), head=(0, 3, 0), eye=(26, 0), eyeb=-18, lid=60, ant=(8, 3), feel=16)), (80, dict(end, floor=1, head=(0, 6, 0), eye=(34, 0), eyeb=-36, lid=60, feel=24)), (s["still"] - 8, dict(end, floor=1)), (120, dict(end, floor=1))))
    D0, P0 = world(a, s["drop"])
    D1 = rest_of(D0)
    d = D1 @ (TIP["anchor"] - HEAD["anchor"])
    D1 = R(0, 0, 6 - math.degrees(math.atan2(d.y, d.x))) @ D1      # 柄が前を向いて寝る
    P1 = Vector((P0.x + 262, P0.y + 85, 0))
    P1.z = -zmin(D1, P1) - SINK_
    g = s["anchor"]

    def lock(f):                                               # 手を離れて落ち、爪から床に当たって、倒れて止まる
        q = min(1, max(0, (f - s["drop"]) / (g - s["drop"])))
        r = SMOOTH((f - s["drop"] - 3) / (g + 5 - s["drop"] - 3))
        D = D0.to_quaternion().slerp(D1.to_quaternion(), r).to_matrix()
        P = P0.lerp(P1, 1 - (1 - q) ** 2)
        P.z = P0.z + (P1.z - P0.z) * q * q
        P.z = max(P.z, -zmin(D, Vector()) - 1.5 - (SINK_ - 1.5) * SMOOTH((f - g) / 5))
        if f > g + 5:
            P.z += 5 * max(0, math.sin(math.pi * (f - g - 5) / 6)) if f < g + 11 else 0
        return D, P
    a.lock, a.w = lock, lambda f: float(f >= s["drop"])
    print("   REST ring z", round((P1 + D1 @ (HEAD["claw_thumb_r"] * 0 + (HEAD["anchor"] - TIP["anchor"]).normalized() * 150)).z), "crown z", round((P1 + D1 @ (TIP["anchor"] - HEAD["anchor"])).z), [round(x) for x in P1])
    a.rest = (D1, P1)
    a.endch = end
    on = {"l1": 18, "r1": 23, "r2": 42, "l2": 46, "l3": 50, "r3": 52}

    def free(k, f):
        q = SMOOTH((f - on[k]) / 20)
        return (0.0, (0, 0, 0), -40 * q)
    a.free = free
    for k, f0 in on.items():
        d = splay(k, 1)
        a.feet[k] = [(-999, f0, 0, 0), (f0 + 20, 9999, d.x, d.y)]
    a.lift, a.end = 5, None
    a.events = {8: "のけぞる", 18: "左の前脚が折れる", 23: "右の前脚が折れる", s["drop"]: "錨を離す", g: "錨が床に落ちる。画面をゆらす", s["belly"]: "腹が床に着く。画面をゆらす", s["still"]: "止まる。まぶたが閉じている"}
    a.extra = {"anchor_rest_cm": A(P1)}
    return a


RC = {"heal0": 16, "heal1": 64, "open": 84, "raise": 104, "look": 142, "ask": 150, "loop0": 156, "loop1": 246}


def recover():
    """穴がふさがり、息をひとつつく。まぶたがゆっくり開き、頭を上げて港のほうを見て尋ねる。最後は、そのまま息をしながら待つ"""
    s, d = RC, defeat()
    e = dict(d.endch, floor=1)
    end_l1 = e["l1"]
    n = s["loop1"]
    calm = dict(e, rot=(3, 0, 2), car=(0, -5, 4), head=(3, -12, 20), sink=3, eye=(4, 5), eyeb=-4, lid=42, mad=-22, ant=(-4, 6), feel=-4, mouth=2, lc=-26, l1=(end_l1[0] + 2, 0, -4))
    br = dict(e, rot=(4.4, 1.6, 0), car=(0, 2, 0))
    a = Act(n, **keys((0, e), (s["heal0"], e), (40, br), (s["heal1"], e), (70, dict(e, mad=-16)), (s["open"] - 6, dict(e, mad=-18, lid=66, eye=(42, 0), eyeb=-48)), (s["open"] + 4, dict(e, mad=-20, lid=44, eye=(34, 0), eyeb=-34, feel=24, ant=(12, 4))), (s["raise"], dict(e, rot=(4.5, 2, 0), head=(1, 10, 4), mad=-20, lid=38, eye=(24, 2), eyeb=-20, feel=12)),
                      (s["look"], dict(calm, lid=36)), (s["ask"], calm), (n, calm)))
    T = s["loop1"] - s["loop0"]
    wave = lambda f, k=1, p=0.0: SMOOTH((f - s["loop0"] + 4) / 4) * (sin(k * (f - s["loop0"]) / T + p) - sin(p)) if f > s["loop0"] else 0.0
    add = {"car": lambda f: A((0, -1.6 * wave(f), 0)), "head": lambda f: A((0, -1.2 * wave(f, 1, -.1), 2.5 * wave(f, 1))), "ant": lambda f: A((5 * wave(f, 2), 5 * wave(f))), "feel": lambda f: 5 * wave(f, 2), "eye": lambda f: A((1.5 * wave(f), 3 * wave(f))), "mouth": lambda f: 3 * abs(wave(f, 1))}
    bl = lambda f: 44 * max(0, 1 - abs(f - (s["loop0"] + 52)) / 5) + 44 * max(0, 1 - abs(f - 126) / 5)       # まばたき
    for k, g in add.items():
        a.ch[k] = lambda f, h=a.ch[k], g=g: A(h(f)) + g(f)
    a.ch["lid"] = lambda f, h=a.ch["lid"]: h(f) + bl(f)
    a.feet, a.free, a.start, a.end = {k: [(-999, 9999, v[-1][2], v[-1][3])] for k, v in d.feet.items()}, lambda k, f: (0.0, (0, 0, 0), -40), "Defeat", None
    a.lock, a.w = lambda f: d.rest, lambda f: 1.0
    a.events = {s["heal0"]: "Healed を 0 から上げ始める", s["heal1"]: "Healed が 1。穴がふさがりきる", s["open"] - 12: "まぶたが開き始める", s["raise"]: "頭を上げ始める", s["look"]: "港のほうを見る", s["ask"]: "「船の者たちは、無事か」を始めてよい", s["loop0"]: "ここからくり返せる", s["loop1"]: "くり返しの終わり（loop_section の始めと同じ姿）"}
    a.extra = {"healed": [{"frame": s["heal0"], "value": 0}, {"frame": s["heal1"], "value": 1}], "loop_section": {"from": s["loop0"], "to": s["loop1"]}, "look_direction": "港は、左前（正面から左へ約25度）にあるものとして見る"}
    return a


ACTS = {"Idle": idle, "Walk": walk, "Emerge": emerge, "AnchorSlam": slam, "ClawSweep": sweep, "ThrowShip": throw, "Hit": hit, "Defeat": defeat, "Recover": recover}
ONLY = os.environ.get("ONLY", "").split()
for n_, fn in ACTS.items():
    if not ONLY or n_ in ONLY or n_ == "Idle":
        a_ = fn()
        if n_ == "Recover" and ("Defeat", 1) not in SEC:
            action("Defeat", defeat())
        action(n_, a_)
        if hasattr(a_, "fix"):
            print("   anchor z fix", a_.fix)
rows = ROWS["Idle"][0]                                         # Stand は Idle の最初の姿
if "Stand" in bpy.data.actions:
    bpy.data.actions.remove(bpy.data.actions["Stand"])
sa = bpy.data.actions.new("Stand")
sa.use_fake_user = True
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_set(0)
vals = {b: (rig.pose.bones[b].rotation_quaternion.copy(), rig.pose.bones[b].location.copy()) for b in ORDER}
rig.animation_data.action = sa
for b, (q, l) in vals.items():
    pb = rig.pose.bones[b]
    for f in (0, 1):
        pb.rotation_quaternion, pb.location = q, l
        pb.keyframe_insert("rotation_quaternion", frame=f, group=b)
        pb.keyframe_insert("location", frame=f, group=b)

# ---------------------------------------------------------------- 投げる船の道すじ
rd = lambda v, k=1: [round(float(x), k) for x in v]


def ship_path(rows):
    """つかむ前は前に浮かび、つかんだ後ははさみに付いて動く。船の真ん中（長さ・幅の中心、高さはふちから 90cm 下）"""
    t = TH_
    G = lambda f: (rows[f][0]["claw_r"], rows[f][1]["claw_r"])
    Dg, Pg = G(t["grab"])
    a, b = HEAD["claw_thumb_r"], TIP["claw_r"]
    gp = (TIP["claw_thumb_r"] * .45 + HEAD["claw_thumb_r"] * .55 + TIP["claw_r"]) / 2 + (TIP["claw_r"] - HEAD["claw_r"]) * .12      # 指の間
    grip = Pg + Dg @ (gp - HEAD["claw_r"])
    n = Dg @ SD
    yaw = math.atan2(n.y, n.x)
    fw = Vector((math.cos(yaw), math.sin(yaw), 0))                # 船の長さの向き
    out = Vector((fw.y, -fw.x, 0))
    out = out if out.x > 0 else -out
    S = Matrix((fw, Vector((0, 0, 1)).cross(fw), Vector((0, 0, 1)))).transposed()
    c = grip + out * (SHIP_B / 2 - 12) - Vector((0, 0, 67))
    lc, lr = Dg.transposed() @ (c - Pg), Dg.transposed() @ S
    path = []
    for f in range(len(rows)):
        D, P = G(min(max(f, t["grab"]), t["release"]))
        path.append((P + D @ lc, D @ lr))
    v = (path[t["release"]][0] - path[t["release"] - 2][0]) * FPS / 2
    for f in range(t["release"] + 1, len(rows)):
        dt = (f - t["release"]) / FPS
        path[f] = (path[t["release"]][0] + v * dt + Vector((0, 0, -490)) * dt * dt, path[t["release"]][1])
    return path, v, grip


# ---------------------------------------------------------------- 書き出し
for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
os.makedirs(DEST, exist_ok=True)
info = {}
for n, (rows, act) in ROWS.items():
    N = act.n
    d = {"frames": N, "seconds": round(N / FPS, 2), "loop": act.loop}
    if act.X(N):
        d["travel_cm"], d["speed_cm_s"] = [round(act.X(f), 1) for f in range(N + 1)], round(act.X(N) / N * FPS, 1)
    st = [{"frame": p[0] % N if act.loop else p[0], "foot": LABEL[k], "bone": f"leg_{k}_04"} for k, v in act.feet.items() for p in v if 0 <= p[0] < N]
    st += [{"frame": f, "foot": LABEL[k], "bone": f"leg_{k}_04"} for k, f in getattr(act, "land", {}).items()]
    d["footsteps"] = sorted(st, key=lambda x: x["frame"]) if n != "Defeat" else []
    d["events"] = [{"frame": f, "what": w} for f, w in sorted(act.events.items())]
    d.update({k: rd(v) if isinstance(v, np.ndarray) else v for k, v in act.extra.items()})
    if n == "ThrowShip":
        path, v, grip = ship_path(rows)
        t = TH_
        eu = lambda M: [round(math.degrees(x), 1) for x in M.to_euler("XYZ")]
        d["ship"] = {"size_cm": [SHIP_L, SHIP_B, SHIP_H], "note": "船の長さは船の X、上は船の Z。center_cm と rot_deg（XYZ の順の回転）は体の原点から見た値で、1コマごと。つかむ前は床（水面）に浮かび、grab から release までは claw_r に付ける。release の後は、まっすぐ飛ばした時の例。ゲームでは狙いへ飛ばし直す",
                     "attach_bone": "claw_r", "grip_cm": rd(grip), "grab": {"frame": t["grab"], "center_cm": rd(path[t["grab"]][0]), "rot_deg": eu(path[t["grab"]][1])}, "release": {"frame": t["release"], "center_cm": rd(path[t["release"]][0]), "rot_deg": eu(path[t["release"]][1]), "velocity_cm_s": rd(v)},
                     "center_cm": [rd(p) for p, _ in path], "rot_deg": [eu(r) for _, r in path]}
        print("BOW", rd(rows[t["back"]][1]["ship"] + rows[t["back"]][0]["ship"] @ (Vector((ob["bow"] if "bow" in ob else (356, 0, 795))) - HEAD["ship"]), 0), "VEL", [(f, rd(path[f][0], 0), rd((path[f][0] - path[f - 2][0]) * FPS / 2, 0)) for f in range(t["lift"], t["release"] + 1, 2)])
        own = A([v for b in ("ship", "mast_01") for v in VB[b][::3]])
        hitn = {}
        for f in range(t["grab"], t["release"] + 12):
            D_, P_ = rows[f][0]["ship"], rows[f][1]["ship"]
            q = ((VB["ship"][::2] @ A(D_).T + A(P_)) - A(path[f][0])) @ A(path[f][1])
            k = ((abs(q[:, 0]) < 285) & (abs(q[:, 1]) < 70) & (abs(q[:, 2]) < 75)).sum()
            if k:
                hitn[f] = int(k)
        print("OWN SHIP IN THROWN SHIP", hitn)
        print("SHIP grab", rd(path[t["grab"]][0]), "release", rd(path[t["release"]][0]), "v", rd(v))
    info[n] = d
rig.animation_data.action = bpy.data.actions["Idle"]
sc.frame_start, sc.frame_end = 0, 150
sc.frame_set(0)
if not ONLY:
    bpy.ops.object.select_all(action="SELECT")
    tmp = os.path.join(DEST, "_new.fbx")
    bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"}, axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                             mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False, bake_anim=True, bake_anim_use_all_actions=True,
                             bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
    with open(tmp, "rb") as f:                                   # 元の .blend の絶対パスを、同じ長さの名前に置きかえる
        data = f.read()
    here = bpy.data.filepath.encode()
    with open(tmp, "wb") as f:
        f.write(data.replace(here, b"wreck_hermit.blend".ljust(len(here))) if here else data)
    os.replace(tmp, os.path.join(DEST, "wreck_hermit.fbx"))
json.dump({"fps": FPS, "note": "向きは前が +X、左が +Y、上が +Z（cm、骨の原点から）。root は動かない。travel_cm は、そのコマまでに体が進むはずの長さ（ゲームで位置を動かす分）。footsteps は足が着くコマ。",
           "flow": {"登場": "Emerge → Idle", "錨の一撃": "Idle → AnchorSlam → Idle", "船を投げる": "Idle → ThrowShip → Idle", "倒れて正気に戻る": "Defeat → Recover（続けて流せる）。Recover は最後の loop_section をくり返す"},
           "animations": info}, open(os.path.join(DEST, "anim_wreck_hermit_events.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "wreck_hermit_anim.blend"), copy=True)
print("DONE")
