"""子狐の動きを作り、kogitsune.fbx を書き出す。形、材質、骨は kogitsune.blend のものをそのまま使う。

  blender --background kogitsune.blend --python anim_kogitsune.py [-- 出力先]

動き: Idle, Walk, Run, Talk, JumpDown, Dodge, Sad, WindSickle, EarsUpWave（30fps）と、止まった姿の Stand。root は動かさない。
出力: kogitsune.fbx、kogitsune_anim.blend、anim_kogitsune_events.json（節目のコマ）。

座標は (前, 左, 上)。角度は (x, y, z) で、x+ は体の右側が下がる、y+ は前が下がる、z+ は左を向く。
値は、組んだときの姿を 0 とする。書かなかった値は Stand と同じ。尾、風の帯の先、首の羽、耳の先の揺れは、体の動きからばねとして計算する。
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
mesh = bpy.data.objects["SK_Ally_Kogitsune"]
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
ROT = lambda ax, a: Matrix.Rotation(math.radians(a), 3, Vector(ax))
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
# off: 腰の移動。pel, s1-3, n1-2, hd, jaw, tg（舌）, t1-6: 骨の角度。まとめて sp（背骨）, nk（首）, tl（尾）でも書ける
# eye: (左の上まぶたを閉じる角度, 右, 下まぶた, 目じりを下げる角度)。閉じきりは 35 と 9。bw: (眉を八の字にする角度, 上下)。lip: 口の角の上げ下げ
# el, er: 耳。(後ろへ寝かせる, 外へ倒す, 穴を外へ向ける, 先の曲がり)。rf: 首の羽を逆立てる角度。spin: 体ごとの回転（足が離れている間だけ使う）
# fl, fr, hl, hr: 足。(前, 左, 上, かかとの上がり, 指の傾き)
# arm: 右の前足を地面から離して自由に動かす。(使う度合い 0〜1, 上腕 x, y, z, 前腕 x, y, 手 y)
BONE = {"pel": "pelvis", "s1": "spine_01", "s2": "spine_02", "s3": "spine_03", "n1": "neck_01", "n2": "neck_02", "hd": "head", "jaw": "jaw", "tg": "tongue", **{f"t{i}": f"tail_0{i}" for i in range(1, 7)}}
KEY = {b: k for k, b in BONE.items()}
LEGS = {"fl": ("upperarm_l", "lowerarm_l", "hand_l", "fingers_l", -1), "fr": ("upperarm_r", "lowerarm_r", "hand_r", "fingers_r", -1),
        "hl": ("thigh_l", "calf_l", "foot_l", "toes_l", 1), "hr": ("thigh_r", "calf_r", "foot_r", "toes_r", 1)}
SIZE = {**{k: 3 for k in BONE}, "off": 3, "eye": 4, "bw": 2, "lip": 1, "el": 4, "er": 4, "rf": 1, "spin": 1, **{k: 5 for k in LEGS}, "arm": 7}
GROUP = {"sp": {"s1": .33, "s2": .33, "s3": .34}, "nk": {"n1": .5, "n2": .5}, "tl": {"t1": .1, "t2": .1, "t3": .2, "t4": .25, "t5": .2, "t6": .15}}
LAG = {"s2": .2, "s3": .4, "n1": .5, "n2": .7, "hd": .9, "t1": .6, "t2": 1.2, "t3": 1.9, "t4": 2.6, "t5": 3.3, "t6": 4}


def full(k, v):
    """1つの数は y の角度とみなす。足りない数は 0"""
    v = (0, v, 0) if np.isscalar(v) and k in BONE else np.atleast_1d(v)
    return A(tuple(v) + (0,) * (SIZE[k] - len(v)), float)


# build_kogitsune.py の Stand と同じ値。足の位置は kogitsune.blend から読む
rig.animation_data.action = bpy.data.actions["Stand"]
sc.frame_set(0)
bpy.context.view_layer.update()
STAND = {"pel": (0, 1, 0), "s2": (0, -1, 3), "s3": (0, -2, 4), "n1": (0, -3, 9), "n2": (0, 2, 11), "hd": (5, 4, 16), "jaw": 7, "el": (2, -4), "er": (12, 24, 14, 3), "t1": (0, 2, 3), "t3": (0, 0, 4), "bw": (12, .25)}
STAND = {k: full(k, STAND.get(k, 0)) for k in SIZE}
for _k, _l in LEGS.items():
    STAND[_k] = A((*(Q3T @ rig.pose.bones[_l[2]].tail - TIP[_l[2]]), 62 if _k == "fr" else 0, 12 if _k == "fr" else 0))
S = STAND
G = {k: A((S[k][0], S[k][1], 0, 0, 0)) for k in LEGS}     # 4本とも地面につけた所
G["fr"] = A((-.5, .3, 0, 0, 0))

# 目と耳の軸（build_kogitsune.py と同じ求め方）
V3 = lambda *a: Vector(a)
EI, U1, EO, L2 = V3(27.4, 2.3, 53.5), V3(26.8, 3.65, 54.80), V3(24.2, 6.75, 54.70), V3(26.3, 4.7, 52.45)
EU = (EO - EI).normalized()
ED = EU.cross(L2 - U1).normalized()
ED = ED if ED.x > 0 else -ED
EVV = ED.cross(EU)
EVV = EVV if EVV.z > 0 else -EVV
SM = lambda v, m: Vector((v.x, v.y * m, v.z))
EDIR = V3(-.10, .30, .95).normalized()
EG = V3(.80, .52, 0)
EG = (EG - EDIR * EG.dot(EDIR)).normalized()
ES = EDIR.cross(EG)
ES = ES if ES.y > 0 else -ES


def tracks(n, loop=False, add=None, **ks):
    """名前ごとに (コマ, 値) を並べる。値が None なら Stand と同じ。くり返さない動きは、始めと終わりが Stand になる"""
    C = {}
    for g in [g for g in GROUP if g in ks]:
        pts = ks.pop(g)
        for b, w in GROUP[g].items():
            tot = sum(S[x] for x in GROUP[g])
            ks[b] = [(f, None if v is None else S[b] + (A((0, v, 0) if np.isscalar(v) else tuple(v), float) - tot) * w) for f, v in pts]
    for k, pts in ks.items():
        pts = [(f, S[k] if v is None else full(k, v)) for f, v in pts]
        if not loop:
            for f in (0, n):
                if f not in [p[0] for p in pts]:
                    pts.append((f, S[k]))
        pts.sort(key=lambda p: p[0])
        C[k] = curve(pts, n if loop else 0) if len(pts) > 1 else (lambda t, v=pts[0][1]: v)
    for k, fn in (add or {}).items():
        g = C.get(k)
        C[k] = (lambda t, fn=fn, g=g, k=k: full(k, fn(t)) + (g(t) if g else S[k]))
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
LOW0 = {k: min((PAW[b] @ A((0, 0, 1))).min() + HEAD[b].z for b in l[2:4]) for k, l in LEGS.items()}
MISS = {}


def leg(k, S_, v, slide=True):
    """戻り値は (骨の向き, 足の付け根をずらす長さ)。届かない分は、肩甲骨や腰が動くように付け根を寄せる"""
    up, lo, en, fi, bend = LEGS[k]
    a, b, c, e = HEAD[up], HEAD[lo], HEAD[en], TIP[en]
    bx, by, bz, pitch, tilt = v
    foot, toe = RY(math.radians(pitch)), RY(math.radians(tilt))
    lat = c.y - a.y
    W = e + Vector((bx, by, bz)) - foot @ (e - c)
    low = min((PAW[en] @ A(foot[2])).min(), (foot @ (HEAD[fi] - c)).z + (PAW[fi] @ A((foot @ toe)[2])).min())
    W.z += max(0, LOW0[k] - W.z - low)                  # 足の裏を床に入れない
    d = W - S_
    l1, l2 = math.hypot(b.x - a.x, b.z - a.z), math.hypot(c.x - b.x, c.z - b.z)
    dz = -math.sqrt(max(d.y ** 2 + d.z ** 2 - lat ** 2, 1))
    phi = math.atan2(d.z, d.y) - math.atan2(dz, lat)
    L = math.hypot(d.x, dz)
    gap = L - (l1 + l2) * .995
    if gap > 0 and slide:
        v_ = d.normalized() * gap
        MISS.setdefault(k, []).append(round(gap, 1))
        return leg(k, S_ + v_, v, False)[0], v_
    D = min(max(L, abs(l1 - l2) + .5), (l1 + l2) * .999)
    th = ang(d.x, dz) + bend * math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1))
    K = A((l1 * math.cos(th), l1 * math.sin(th)))
    w = A((d.x, dz)) / L * D
    M = RX(phi)
    return {up: M @ RY(ang(b.x - a.x, b.z - a.z) - th), lo: M @ RY(ang(c.x - b.x, c.z - b.z) - ang(*(w - K))), en: foot, fi: foot @ toe}, Vector()


def slerp(a, b, w):
    return a.to_quaternion().slerp(b.to_quaternion(), w).to_matrix()


def solve(C, f, lag=1.0, sec=None):
    """C: 名前 → 時間の線。首や尾は先へ行くほど少し遅れる。sec: 骨 → ばねの揺れ（回転の向きと大きさ、度）"""
    val = {n: (C[n](f - LAG.get(n, 0) * lag) if n in C else S[n]) for n in SIZE}
    sec = sec or {}
    D, P, move = {}, {}, {}
    for b in ORDER:
        p, (stem, _, s) = PAR[b], b.rpartition("_")
        if p is None:
            D[b], P[b] = I3, HEAD[b].copy()
            continue
        m = -1 if s == "r" else 1
        mv = Vector()
        if b == "pelvis":
            mv = Vector(val["off"])
        elif stem == "brow":
            mv = Vector((0, 0, val["bw"][1]))
        elif stem == "lip":
            u = float(val["lip"][0])
            mv = Vector((-.5 * u, .5 * u * m, u)) if u > 0 else Vector((-.24 * u, 0, u))
        move[b] = mv
        P[b] = P[p] + D[p] @ (HEAD[b] - HEAD[p] + mv)
        if b in D:
            continue
        if b in KEY:
            D[b] = D[p] @ RD(*val[KEY[b]])
        elif stem == "lid":
            D[b] = D[p] @ ROT(SM(ED, m), -val["eye"][3] * m) @ ROT(SM(EU, m), float(val["eye"][0 if m > 0 else 1]) * LSG[m])
        elif stem == "lidlow":
            D[b] = D[p] @ ROT(SM(EU, m), -float(val["eye"][2]) * LSG[m])
        elif stem == "brow":
            D[b] = D[p] @ ROT(SM(ED, m), -val["bw"][0] * m)
        elif stem[:3] == "ear":
            e = val["e" + b[4]]
            m = 1 if b[4] == "l" else -1
            D[b] = D[p] @ (RD(-e[1] * m, -e[0], 0) @ ROT(SM(EDIR, m), e[2] * m) if b.endswith("1") else ROT(SM(ES, m), e[3] * m))
        elif stem == "ruff":
            r = float(val["rf"][0])
            D[b] = D[p] @ (RD(0, -r, 0) if s == "f" else RD(r * m, 0, 0))
        elif stem in ("upperarm", "thigh"):
            k = next(k for k, l in LEGS.items() if l[0] == b)
            w = float(np.clip(val["arm"][0], 0, 1)) if k == "fr" else 0
            R, v = leg(k, P[b], val[k])
            P[b] = P[b] + v * (1 - w)
            move[b] = D[p].transposed() @ v * (1 - w)
            if w:
                _, ux, uy, uz, lx, ly, hy = val["arm"]
                u = D[p] @ RD(ux, uy, uz)
                lo_ = u @ RD(lx, ly, 0)
                F = {LEGS[k][0]: u, LEGS[k][1]: lo_, LEGS[k][2]: lo_ @ RD(0, hy, 0), LEGS[k][3]: lo_ @ RD(0, hy + 6, 0)}
                R = {x: slerp(R[x], F[x], w) for x in R}
            D.update(R)
        else:
            D[b] = D[p].copy()
        if b in sec:
            t = Vector(sec[b])
            if t.length > 1e-6:
                D[b] = D[b] @ Matrix.Rotation(math.radians(t.length), 3, t.normalized())
    sp = float(val["spin"][0])
    if sp:
        R, c = Matrix.Rotation(math.radians(sp), 3, "Z"), Vector((-3, 0, 0))
        for b in ORDER[1:]:
            D[b], P[b] = R @ D[b], c + R @ (P[b] - c)
        move["pelvis"] = P["pelvis"] - HEAD["pelvis"]
    return D, P, move


LSG = {}
for _m in (1, -1):                                       # 上のまぶたが下りる回り方
    _t = SM(EU, _m)
    LSG[_m] = 1 if (ROT(_t, 10) @ SM(ED, _m)).z < SM(ED, _m).z else -1

# ---------------------------------------------------------------- ばね。(骨, 揺れの周期, 効き方, 大きさの限り)
SPRING = {**{f"tail_0{i}": (19 - i, .34, 10 + 1.5 * i) for i in range(2, 7)}, **{f"wind_{w}_0{i}": (11, .5, 20) for w in "abc" for i in (1, 2)}, "ruff_f": (9, .5, 13), "ruff_l": (9, .5, 13), "ruff_r": (9, .5, 13),
          **{f"ear_{s}_0{i}": (8, .45, 11) for s in "lr" for i in (2, 3)}}


def flow(b, t):
    """尾を流れる風。t は 1 で1周"""
    if b[:4] == "tail":
        i = int(b[-1])
        return A((0, (.8 + .35 * i) * sin(2 * t - .15 * i) * .8, (1.4 + .75 * i) * sin(t - .13 * i)))
    if b[:4] == "wind":
        i, k = int(b[-1]), "abc".index(b[5])
        return A((0, 6 * i * sin(2 * t - .22 * i - .3 * k), 7 * i * sin(2 * t - .2 * i - .37 * k + .25)))
    return np.zeros(3)


def springs(C, n, loop, lag, sec, act, gain_=1):
    T = []
    for f in range(n + (0 if loop else 1)):
        D, P, _ = solve(C, f, lag)
        o = act(f) if act else Vector()
        T.append({b: (P[b] + D[b] @ (TIP[b] - HEAD[b]) + o, D[b]) for b in SPRING})
    N, res = len(T), {}
    for b, (per, gain, cap) in SPRING.items():
        u, L = (TIP[b] - HEAD[b]).normalized(), (TIP[b] - HEAD[b]).length
        W, k = 2 * math.pi / per, 57 / max(L, 7) * gain * gain_

        def run(ix, st):
            out = []
            th, v = st
            for i in ix:
                if loop or sec and i >= sec[0]:
                    lo, M = (0, n) if loop else (sec[0], sec[1] - sec[0])
                    if sec and i >= sec[1]:
                        g = lambda j: min(j, N - 1)
                    else:
                        g = lambda j: lo + (j - lo) % M
                else:
                    g = lambda j: min(max(j, 0), N - 1)
                a = T[g(i)][b][1].transposed() @ (T[g(i + 1)][b][0] - 2 * T[g(i)][b][0] + T[g(i - 1)][b][0])
                drive = A(u.cross(-a)) * k
                out.append(cap * np.tanh(th / cap))
                for _ in range(4):
                    v = v + (-W * W * th - 2 * .2 * W * v + drive) * .25
                    th = th + v * .25
            return out, (th, v)
        zero = (np.zeros(3), np.zeros(3))
        if loop:
            st = zero
            for _ in range(8):
                out, st = run(range(n), st)
            out = out + [out[0]]
        elif sec:
            st = zero
            for _ in range(8):
                L_, st = run(range(*sec), st)
            out, _ = run(range(sec[0]), zero)
            for i in range(12):                          # くり返しの始まりへ、なめらかにつなぐ
                w, f = smooth((i + 1) / 13), sec[0] - 12 + i
                out[f] = out[f] * (1 - w) + L_[(f - sec[0]) % len(L_)] * w
            out = out + L_ + run(range(sec[1], n + 1), st)[0]
        else:
            out = run(range(n + 1), zero)[0]
        res[b] = out
    return res


TIPS = {}
TAILV = [(Q3T @ v.co, [(_nm[g.group], g.weight) for g in v.groups]) for v in mesh.data.vertices if _nm[max(v.groups, key=lambda g: g.weight).group].startswith(("tail", "wind"))]
TAILB = {}
for _i, (_co, _w) in enumerate(TAILV):
    for _b, _x in _w:
        TAILB.setdefault(_b, []).append((_i, *(_co - HEAD[_b]), _x))
TAILB = {b: A(v) for b, v in TAILB.items()}


def tail_low(D, P):
    """尾のいちばん低い高さと、付け根からの前後の長さ"""
    z = np.zeros(len(TAILV))
    for b, v in TAILB.items():
        np.add.at(z, v[:, 0].astype(int), v[:, 4] * (P[b].z + v[:, 1:4] @ A(D[b][2])))
    return z.min()




def action(name, n, C, loop=False, lag=1.0, sec=None, waves=1, period=44, act=None, calm=False, soft=1):
    """soft: ばねの効き方。waves: くり返す動きで、尾の風が何周流れるか。period: くり返さない動きでの1周のコマ数。calm: 最後の姿で止める"""
    old = bpy.data.actions.get(name)
    if old:
        bpy.data.actions.remove(old)
    ac = bpy.data.actions.new(name)
    ac.use_fake_user = True
    rig.animation_data_create().action = ac
    MISS.clear()
    if name == "Stand":
        rows = [solve(C, f, 0) for f in range(n + 1)]
    else:
        sp = springs(C, n, loop, lag, sec, act, soft)
        X_ = []
        for f in range(n + 1):
            env = 1 if loop else smooth(f / 12) * smooth((n - f) / 14)
            fade = 1 if loop else smooth((n - f) / 12)
            x = {b: sp[b][f] * fade + flow(b, waves * f / n if loop else f / period) * env for b in SPRING}
            X_.append((f % n if loop else f, lag if loop else lag * (1 - smooth((f - n + 10) / 10)), x))
        rows = [solve(C, *x) for x in X_]
        up = np.zeros(n + 1)
        for _ in range(5):                               # 床に入る分だけ、尾の付け根から持ち上げる。前後のコマへなだらかに広げる
            need = A([max(0, 1.2 - tail_low(D, P)) for D, P, _m in rows])
            if need.max() < .8:
                break
            w = 7
            e = A([max(need[min(max(g, 0), n)] * smooth(1 - abs(g - f) / w) for g in range(f - w, f + w + 1)) for f in range(n + 1)])
            if sec:                                      # くり返す区間の中は同じ高さにする
                e[sec[0] - 1:sec[1] + 2] = e[sec[0] - 1:sec[1] + 2].max()
            up += 1.25 * e
            if not loop:
                up *= A([smooth(f / 6) * (1 if calm else smooth((n - f) / 6)) for f in range(n + 1)])
            for f in range(n + 1):
                a, t, x = X_[f]
                x = dict(x)
                x["tail_02"] = x["tail_02"] + A((0, .9 * up[f], 0))
                x["tail_04"] = x["tail_04"] + A((0, .9 * up[f], 0))
                rows[f] = solve(C, a, t, x)
    TIPS[name] = [{b: P[b] + D[b] @ (TIP[b] - HEAD[b]) for b in ("tail_06", "wind_a_02", "hand_r")} for D, P, _ in rows]
    last = {}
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
    ac.use_frame_range = True
    ac.frame_start, ac.frame_end, ac.use_cyclic = 0, n, loop
    print("ACTION", name, n, "frames; shoulder / hip slide (cm):", {k: max(v) for k, v in MISS.items()}, flush=True)


def blinks(*at, w=1.4):
    """まばたき"""
    def g(f):
        s = min(1, 1.15 * sum(bump(f, a, w) for a in at))
        return A((35 * s, 35 * s, 9 * s, 0))
    return g


def foot(k, *v):
    """地面につけた所からのずれ"""
    return G[k] + A(tuple(v) + (0,) * (5 - len(v)), float)


# ---------------------------------------------------------------- Idle
IDLE_N = 156


def idle():
    """左右の耳が別々に音を拾う。上げた前足を下ろし、重心を右へ左へ移し、落ち着きなくあちこちを見て、また前足を上げる"""
    N = IDLE_N
    br = lambda f: sin(4 * f / N)
    C = tracks(N, True,
               off=[(0, 0), (12, (-.2, .3, .1)), (22, (.8, -1.0, -1.0)), (28, (.6, -1.1, -.6)), (60, (.5, -1.1, -.6)), (72, (-.8, 1.0, -.8)), (104, (-.8, 1.1, -.5)), (122, (-.2, .6, -.6)), (136, 0)],
               pel=[(0, None), (12, None), (24, (1.6, 1, -2)), (60, (1.6, 1, -2)), (74, (-1.8, 1, 2.5)), (104, (-1.8, 1, 2.5)), (134, None)],
               fr=[(0, None), (10, None), (15, foot("fr", 2.5, 0, 5, 30, 5)), (20, G["fr"]), (118, G["fr"]), (124, foot("fr", 1.5, 0, 5, 42, 8)), (131, None)],
               fl=[(0, None), (64, None), (67, foot("fl", 1, 0, 2.4, 20)), (71, foot("fl", 2.2)), (106, foot("fl", 2.2)), (109, foot("fl", 1, 0, 2.2, 20)), (113, None)],
               nk=[(0, None), (8, None), (28, (0, -3, -8)), (52, (0, -4, -11)), (64, (0, -6, 20)), (70, (0, -6, 24)), (96, (0, -5, 22)), (110, (0, -2, 12)), (130, None)],
               hd=[(0, None), (8, (6, 1, 15)), (27, (-5, -4, -16)), (54, (-8, -3, -18)), (66, (6, -9, 18)), (94, (8, -8, 20)), (108, (-4, -3, 8)), (130, None)],
               s3=[(0, None), (28, (0, -2, -3)), (54, (0, -2, -3)), (68, (0, -3, 6)), (96, (0, -3, 6)), (126, None)],
               el=[(0, None), (5, None), (8, (6, 2, 34)), (18, (6, 2, 34)), (22, None), (40, None), (43, (16, 14, 46)), (57, (16, 14, 46)), (61, (-2, -8, -6)), (86, (-2, -8, -6)), (89, (10, 6, 30)), (100, (10, 6, 30)), (104, (0, -6, -10)), (118, None)],
               er=[(0, None), (20, None), (24, (2, 4, -6)), (38, (2, 4, -6)), (41, (4, 0, 8)), (66, (4, 0, 8)), (71, (24, 30, 52, 3)), (84, (24, 30, 52, 3)), (88, (6, 10, 4)), (112, (6, 10, 4)), (117, (20, 30, 34, 3)), (130, None)],
               jaw=[(0, None), (24, 3), (54, 3), (68, 9), (92, 7), (110, 4), (134, None)], bw=[(0, None), (26, (15, .5)), (56, (15, .4)), (68, (12, .8)), (96, (13, .6)), (134, None)],
               t1=[(0, None), (26, (0, 1, 9)), (60, (0, 1, 9)), (78, (0, 2, -6)), (106, (0, 2, -6)), (138, None)],
               add={"eye": blinks(25, 63, 67.5, 112), "s1": lambda f: -.7 * br(f), "s2": lambda f: -.5 * br(f - 1), "n1": lambda f: .8 * br(f - 3)})
    return N, C, True


# ---------------------------------------------------------------- Walk
WALK_N, WALK_CMS = 18, 50
WALK_ON = {"hl": .25, "fl": .47, "hr": .75, "fr": .97}      # 足が着く時刻（1周を1とする）
WALK_DUTY = .62
AHEAD = dict(nk=[(0, 0)], s2=[(0, 0)], s3=[(0, 0)])


def stepper(k, N, on, duty, st, x0, sw):
    """地面についている間は同じ速さで後ろへ流れ、離れている間は sw の形で前へ戻る"""
    def g(f):
        u = (f / N - on) % 1
        if u < duty:
            q = u / duty
            h = 24 * smooth((q - .62) / .38)
            return A((x0 + st * (.5 - q), 0, 0, h, -h * .7))
        return A((x0, 0, 0, 0, 0)) + sw((u - duty) / (1 - duty))
    return g


def walk():
    """軽い足どりで、ちょこちょこ歩く。耳が弾み、顔は少し上を向く"""
    N, adv = WALK_N, WALK_CMS / FPS * WALK_N
    st = adv * WALK_DUTY
    s = lambda f, p, n=1: sin(n * f / N - p)
    sw = {k: curve([(0, A((-st / 2, 0, 0, 24, -21))), (.25, A((-st / 2 + .5, 0, hi * .7, 46, 6))), (.55, A((st * .12, 0, hi, 34, 12))), (.85, A((st / 2 + .8, 0, hi * .35, -2, 0))), (1, A((st / 2, 0, 0, 0, 0)))]) for k, hi in (("f", 6), ("h", 4.5))}
    C = tracks(N, True, **AHEAD, hd=[(0, (0, -3, 0))], pel=[(0, 0)], off=[(0, (0, 0, -1.6))], jaw=[(0, 6)], er=[(0, (6, 6, 2))], el=[(0, (4, 2, 0))], t1=[(0, 0)], t3=[(0, 0)], bw=[(0, (12, .4))], add={
        "off": lambda f: (.3 * s(f, .1, 2), .6 * s(f, .15), .7 * s(f, .05, 2)), "pel": lambda f: (1.6 * s(f, .2), .8 * s(f, .3, 2), 3.2 * s(f, .02)), "s2": lambda f: (0, 0, -2.2 * s(f, .02)), "s3": lambda f: (-1.4 * s(f, .2), 0, -2.6 * s(f, .02)),
        "n1": lambda f: (0, 1.4 * s(f, .2, 2), .6 * s(f, .05)), "hd": lambda f: (1.4 * s(f, .3), -1.6 * s(f, .3, 2), .8 * s(f, .05)),
        "el": lambda f: (3.5 * s(f, .35, 2), 1.5 * s(f, .2), 4 * s(f, .1), 2.5 * s(f, .55, 2)), "er": lambda f: (3.5 * s(f, .4, 2), -1.5 * s(f, .2), -4 * s(f, .1), 2.5 * s(f, .6, 2)), "t1": lambda f: (0, 1.2 * s(f, .4, 2), -5 * s(f, .1))})
    for k in LEGS:
        C[k] = stepper(k, N, WALK_ON[k], WALK_DUTY, st, .5 if k[0] == "f" else 1.2, sw[k[0]])
    return N, C, True


# ---------------------------------------------------------------- Run
RUN_N, RUN_CMS = 12, 300
RUN_ON = {"hl": 0, "hr": 1 / 12, "fr": .5, "fl": 7 / 12}
RUN_DUTY = .21


def run():
    """後ろ足でけって体を長くのばし、前足で着いて体を丸める、はずむような速い走り"""
    N = RUN_N
    st = RUN_CMS / FPS * N * RUN_DUTY
    c = lambda f, p: math.cos(2 * math.pi * (f / N - p))           # p で +1
    sw = {"f": curve([(0, A((-st / 2, 0, 0, 34, -30))), (.18, A((-st / 2 - 1, 0, 6, 80, 10))), (.45, A((-3, 0, 11, 88, 20))), (.75, A((st / 2 + 5, 0, 10, 20, 8))), (.9, A((st / 2 + 5, 0, 4.5, -8, 0))), (1, A((st / 2, 0, 0, 0, 0)))]),
          "h": curve([(0, A((-st / 2, 0, 0, 34, -30))), (.15, A((-st / 2 - 5, 0, 5, 66, 0))), (.35, A((-st / 2 - 4, 0, 9, 72, 6))), (.7, A((3, 0, 8, 26, 8))), (.9, A((st / 2 + 3, 0, 3, -4, 0))), (1, A((st / 2, 0, 0, 0, 0)))])}
    C = tracks(N, True, **AHEAD, hd=[(0, (0, 2, 0))], pel=[(0, 0)], off=[(0, (0, 0, -2.2))], jaw=[(0, 11)], tg=[(0, 2)], lip=[(0, .3)], el=[(0, (34, 8, 4, 2))], er=[(0, (36, 8, 4, 2))], t1=[(0, (0, 4, 0))], t2=[(0, (0, 8, 0))], t3=[(0, (0, 2, 0))], t4=[(0, (0, -16, 0))], t5=[(0, (0, -18, 0))], t6=[(0, (0, -8, 0))], bw=[(0, (4, .5))], add={
        # 後ろ足が着くころ（0）に丸まり、けった後（.33）にのびる
        "off": lambda f: (1.2 * c(f, .3), 0, 1.5 * math.cos(4 * math.pi * (f / N - .36)) + .5 * c(f, .36)), "pel": lambda f: (0, 12 * c(f, .42) - 1, 1.5 * c(f, .1)), "s1": lambda f: -9 * c(f, .38) + 1, "s2": lambda f: -11 * c(f, .36) + 1, "s3": lambda f: -4 * c(f, .34),
        "n1": lambda f: 7 * c(f, .32) - 2, "n2": lambda f: 3 * c(f, .30), "hd": lambda f: 3.5 * c(f, .9), "jaw": lambda f: 3 * c(f, .5), "el": lambda f: (9 * c(f, .6), 3 * c(f, .2), 0, 5 * c(f, .75)), "er": lambda f: (9 * c(f, .62), 3 * c(f, .2), 0, 5 * c(f, .78)),
        "t1": lambda f: 7 * c(f, .7), "t2": lambda f: 6 * c(f, .8), "t3": lambda f: 5 * c(f, .9)})
    for k in LEGS:
        C[k] = stepper(k, N, RUN_ON[k], RUN_DUTY, st, 1.5 if k[0] == "f" else 3.0, sw[k[0]])
    return N, C, True


# ---------------------------------------------------------------- Talk
TALK_N = 138
TK = {"point_left": 12, "point_right": 34, "hop": 62, "hop_land": 68, "check": 88, "relief": 112}


def chatter(f, segs):
    """早口の口の動き。(始まり, 終わり, 大きさ)"""
    o = 0
    for a, b, k in segs:
        if a <= f <= b:
            e = smooth((f - a) / 3) * smooth((b - f) / 3)
            o += k * e * (abs(math.sin(math.pi * (f - a) / 4.6)) * (.72 + .28 * math.sin(f * 1.9)))
    return o


def talk():
    """上げた前足であっちこっちを指し、小さくはねて早口でしゃべる。ふと口を止め、相手がまだいるかを見る。いると分かって、また話す"""
    N = TALK_N
    seg = ((3, 30, 17), (32, 58, 17), (61, 85, 20), (114, 135, 18))
    pt = lambda z, up: (1, -6 if z > 0 else 22, up, z, 0, 30, 20)
    C = tracks(N, True,
               off=[(0, 0), (8, (0, 0, -.8)), (13, (.8, .6, .7)), (28, (.6, .6, .4)), (35, (.4, -.7, .5)), (54, (.2, -.6, .2)), (59, (-1, 0, -4)), (63, (-.5, 0, 4.2)), (68, (0, 0, -3)), (73, (0, 0, .6)), (84, 0), (90, (1.6, .8, -1.2)), (108, (1.8, .9, -1.4)), (114, (0, 0, 1.0)), (120, (0, 0, -.4)), (130, 0)],
               pel=[(0, None), (13, (0, -2, 3)), (28, (0, -2, 3)), (36, (0, -1, -3)), (54, (0, -1, -3)), (59, (0, -2, 0)), (63, (0, -8, 0)), (68, (0, 3, 0)), (76, None), (90, (0, 3, 2)), (108, (0, 3, 2)), (115, (0, -2, 0)), (128, None)],
               sp=[(0, None), (14, (0, -6, 16)), (28, (0, -5, 15)), (36, (0, -5, -12)), (54, (0, -4, -11)), (62, (0, -8, 2)), (69, (0, 2, 4)), (78, None), (90, (0, 2, 8)), (108, (0, 2, 9)), (116, (0, -6, 7)), (130, None)],
               nk=[(0, None), (10, (0, -4, 26)), (26, (0, -4, 28)), (36, (0, -4, -14)), (52, (0, -3, -16)), (60, (0, 2, 12)), (64, (0, -10, 16)), (70, (0, 4, 18)), (80, (0, -2, 16)), (89, (0, 1, 21)), (108, (0, -1, 22)), (115, (0, -7, 20)), (128, None)],
               hd=[(0, None), (9, (8, -6, 20)), (18, (2, -2, 22)), (26, (10, -6, 24)), (36, (-8, -5, -10)), (45, (-2, -1, -14)), (53, (-9, -5, -12)), (60, (0, 6, 8)), (64, (0, -10, 10)), (70, (3, 4, 12)), (78, (8, -2, 14)), (85, (4, 2, 10)), (91, (17, -9, 19)), (106, (19, -10, 20)), (114, (2, -7, 15)), (120, (7, 1, 16)), (128, None)],
               arm=[(0, 0), (4, 0), (11, pt(36, -80)), (16, pt(46, -96)), (20, pt(38, -84)), (26, pt(46, -94)), (36, pt(-34, -66)), (41, pt(-42, -76)), (46, pt(-34, -66)), (51, pt(-42, -74)), (58, (.6, 0, -40, -10, 0, 20, 30)), (63, 0), (113, 0), (117, (.7, 0, -52, 0, 0, -30, 40)), (121, (.5, 0, -40, 0, 0, -20, 40)), (129, 0)],
               fr=[(0, None), (54, None), (59, foot("fr", 1, 0, 6, 30, 6)), (63, foot("fr", 3, 0, 9, 50, 10)), (67, G["fr"]), (111, G["fr"]), (114, foot("fr", 2, 0, 5, 40, 8)), (118, None)],
               fl=[(0, None), (59, None), (63, foot("fl", 2, 0, 6, 40, 10)), (67, None)],
               hl=[(0, None), (60, None), (63, foot("hl", 0, 0, 1.6, 30, -10)), (67, None)], hr=[(0, None), (60, None), (63, foot("hr", 0, 0, 1.6, 30, -10)), (67, None)],
               el=[(0, None), (9, (8, 4, 10)), (18, (-2, -6, 0)), (30, (8, 2, 10)), (36, (0, -4, -14)), (54, (6, 0, -10)), (59, (-4, -6, 0)), (63, (24, 8, 0, 6)), (69, (-8, -8, 0, -4)), (76, None), (86, (10, 4, 0)), (91, (-4, -8, -6)), (106, (-4, -8, -6)), (110, (12, 10, 0)), (116, (-4, -6, 0)), (128, None)],
               er=[(0, None), (9, (6, 10, 0)), (30, (12, 16, 8)), (36, (0, 4, 10)), (54, (10, 14, 20)), (59, (0, 4, 0)), (63, (26, 14, 0, 6)), (69, (-6, 2, 0, -4)), (78, (10, 16, 6)), (86, (18, 22, 4)), (91, (2, 4, -10)), (106, (4, 8, -10)), (110, (20, 22, 0)), (116, (0, 6, 0)), (128, None)],
               jaw=[(0, 5), (85, 4), (90, 1.5), (108, 1.5), (114, 6), (138 - 1, 5)], lip=[(0, .2), (80, .3), (89, -.3), (106, -.5), (114, .5), (130, .3)],
               bw=[(0, None), (12, (8, .9)), (40, (8, .8)), (64, (4, 1.1)), (84, (12, .5)), (92, (32, .7)), (106, (36, .7)), (114, (6, 1.0)), (130, None)],
               eye=[(0, 0), (60, 0), (63, (10, 10, 14)), (70, (0, 0, 4)), (88, 0), (92, (-4, -4, -2)), (106, (-3, -3, -2)), (112, (14, 14, 14)), (122, (4, 4, 7)), (132, 0)],
               t1=[(0, None), (60, (0, 2, 0)), (90, (0, -10, 0)), (108, (0, -10, 0)), (118, None)],
               add={"jaw": lambda f: chatter(f, seg), "hd": lambda f: -.22 * chatter(f, seg), "eye": blinks(33, 57, 82, 99, 110),
                    "t1": lambda f: (0, 0, 9 * sin(6 * f / N) * (1 - ramp(f, 80, 90) * (1 - ramp(f, 108, 116)))), "t2": lambda f: (0, 0, 7 * sin(6 * f / N - .15) * (1 - ramp(f, 82, 92) * (1 - ramp(f, 108, 118))))})
    return N, C, True


# ---------------------------------------------------------------- JumpDown
JD = {"crouch": 10, "takeoff": 15, "fall_start": 20, "fall_end": 27, "land": 30, "lowest": 34, "up": 44, "proud": 56, "proud_end": 96}
JD_N, DROP = 118, 150


def drop(f):
    """アクターが下がる分（見本）。飛び出しは少し上がり、そこから落ちる"""
    a, b = JD["takeoff"], JD["land"]
    u = min(1, max(0, (f - a) / (b - a)))
    return Vector((0, 0, DROP - DROP * (1.18 * u * u - .18 * u)))


def jumpdown():
    """ふちで身をかがめ、下を見て飛び出す → 前足から着地して深く沈む → 起き上がり、胸を張って顔を上げる"""
    fold = lambda a, x, z, p: foot(a, x, 0, z, p, 10)
    C = tracks(JD_N,
               off=[(0, 0), (9, (1, 0, -6.5)), (11, (1, 0, -6.8)), (15, (4, 0, 3)), (19, (1, 0, 8)), (26, (0, 0, 7)), (30, (1, 0, 1)), (34, (.5, 0, -12)), (37, (.3, 0, -11.5)), (44, (0, 0, 1.5)), (50, (-.5, 0, -.8)), (57, (-1, 0, .6)), (96, (-1, 0, .6)), (106, (0, 0, -.6))],
               pel=[(0, None), (9, (0, 9, 0)), (15, (0, -10, 0)), (20, (0, -2, 0)), (27, (0, 12, 0)), (30, (0, 13, 0)), (34, (0, 2, 0)), (44, (0, -5, 0)), (57, (0, -6, 1)), (96, (0, -6, 1)), (110, None)],
               sp=[(0, None), (9, (0, 6, 0)), (15, (0, -8, 0)), (21, (0, 10, 0)), (27, (0, -6, 0)), (30, (0, -8, 0)), (34, (0, 8, 0)), (44, (0, -6, 2)), (57, (0, -10, 6)), (96, (0, -9, 6)), (110, None)],
               nk=[(0, None), (9, (0, 16, 2)), (15, (0, -2, 0)), (22, (0, 12, 0)), (30, (0, -4, 0)), (35, (0, 16, 2)), (45, (0, -6, 10)), (57, (0, -10, 18)), (96, (0, -9, 18)), (112, None)],
               hd=[(0, None), (9, (0, 12, 0)), (15, (0, -4, 0)), (22, (0, 8, 0)), (30, (0, -4, 0)), (36, (0, 12, 2)), (46, (-4, -4, 6)), (58, (6, -10, 14)), (66, (6, -6, 14)), (70, (6, -13, 14)), (74, (6, -7, 14)), (78, (6, -13, 14)), (84, (8, -8, 15)), (96, (8, -7, 15)), (112, None)],
               fr=[(0, None), (6, G["fr"]), (12, G["fr"]), (15, fold("fr", 6, 7, 30)), (21, fold("fr", 6, 11, 60)), (26, fold("fr", 6, 5, 10)), (30, foot("fr", 4)), (46, foot("fr", 4)), (50, foot("fr", 4, 0, 4, 30)), (58, foot("fr", 6, 0, 13, 74, 14)), (96, foot("fr", 6, 0, 13, 74, 14)), (108, None)],
               fl=[(0, None), (12, None), (15, fold("fl", 6, 6, 30)), (21, fold("fl", 5, 10, 60)), (26, fold("fl", 4, 4, 10)), (30, foot("fl", 2)), (100, foot("fl", 2)), (103, foot("fl", 1, 0, 1.6, 14)), (107, None)],
               hl=[(0, None), (12, foot("hl")), (15, foot("hl", 0, 0, 0, 34, -30)), (19, foot("hl", -4, 0, 8, 46)), (26, foot("hl", 0, 0, 9, 20)), (31.5, foot("hl", 2)), (46, foot("hl", 2)), (49, foot("hl", 1, 0, 2, 16)), (52, None)],
               hr=[(0, None), (12, foot("hr")), (15, foot("hr", 0, 0, 0, 34, -30)), (19, foot("hr", -6, 0, 8, 46)), (26, foot("hr", -2, 0, 9, 20)), (32, foot("hr", 0)), (50, foot("hr", 0)), (53, foot("hr", 0, 0, 2, 16)), (56, None)],
               el=[(0, None), (9, (10, 2, 0)), (15, (26, 8)), (20, (0, 4)), (27, (-10, 2, 0, -6)), (31, (-4, 2)), (35, (44, 24, 0, 6)), (43, (-8, -6, 0, -4)), (50, (4, 0)), (58, (-2, -6)), (96, (0, -4)), (112, None)],
               er=[(0, None), (9, (10, 6, 0)), (15, (26, 12)), (20, (0, 6)), (27, (-10, 4, 0, -6)), (31, (-4, 4)), (35, (46, 28, 0, 6)), (44, (-8, 2, 0, -4)), (52, (6, 10)), (60, (2, 4)), (96, (4, 8, 4)), (112, None)],
               jaw=[(0, None), (9, 2), (16, 20), (27, 16), (30, 10), (34, 1), (44, 4), (56, 12), (66, 6), (70, 13), (74, 7), (78, 13), (84, 8), (96, 7)], lip=[(0, 0), (16, .3), (34, 0), (56, .6), (96, .6), (110, 0)],
               eye=[(0, 0), (16, (-4, -4, 0)), (30, (4, 4, 4)), (34, (30, 30, 8)), (42, 0), (56, (17, 17, 9)), (96, (15, 15, 8)), (108, 0)], bw=[(0, None), (9, (10, .2)), (16, (4, 1)), (34, (14, -.2)), (56, (10, 1.1)), (96, (10, 1.0)), (112, None)],
               rf=[(0, 0), (20, 14), (27, 24), (31, 4), (34, -4), (44, 6), (56, 8), (96, 5), (110, 0)],
               t1=[(0, None), (9, (0, -6, 0)), (15, (0, -14, 0)), (22, (0, 14, 0)), (29, (0, 22, 0)), (35, (0, -4, 0)), (46, (0, 16, 0)), (58, (0, 12, 0)), (96, (0, 10, 0)), (112, None)],
               t2=[(0, None), (15, (0, -6, 0)), (29, (0, 18, 0)), (37, (0, 4, 0)), (48, (0, 8, 0)), (96, (0, 4, 0)), (112, None)],
               add={"t1": lambda f: (0, 0, 7 * ramp(f, 52, 60) * (1 - ramp(f, 86, 104)) * sin((f - 52) / 22)), "t2": lambda f: (0, 0, 6 * ramp(f, 52, 60) * (1 - ramp(f, 86, 104)) * sin((f - 52) / 22 - .12))})
    return JD_N, C


# ---------------------------------------------------------------- Dodge
DG = {"notice": 7, "freeze": 11, "takeoff": 20, "land": 30, "bristle": 34, "look_back": 38, "calm_start": 64}
DG_N, LEAP = 98, 70


def leap(f):
    a, b = DG["takeoff"] - 1, DG["land"]
    return Vector((LEAP * min(1, max(0, (f - a) / (b - a))), 0, 0))


def dodge():
    """しゃべりかけて、片方の耳が後ろの気配を拾う → 口を閉じて固まる → 前へ跳びのく → 低く着地し、毛と耳を逆立てて後ろを振り返る → ほっとして戻る"""
    sh = lambda f: ramp(f, 32, 35) * (1 - ramp(f, 50, 64)) * math.sin(f * 2 * math.pi / 3.2)
    C = tracks(DG_N,
               off=[(0, 0), (8, 0), (11, (-.3, 0, .6)), (13, (-.3, 0, .6)), (17.5, (-1, 0, -8)), (20, (5, 0, 2)), (24, (2, 0, 16)), (27, (0, 0, 12)), (30, (0, 0, -.5)), (34, (-.5, 0, -9)), (40, (-.5, 0, -6.5)), (62, (-.5, 0, -6)), (78, (0, 0, -.5)), (86, 0)],
               pel=[(0, None), (17.5, (0, 4, 0)), (20, (0, -16, 0)), (24, (0, -6, 0)), (29, (0, 12, 0)), (34, (0, 6, 4)), (62, (0, 5, 5)), (80, None)],
               sp=[(0, None), (17.5, (0, 6, 2)), (20, (0, -12, 0)), (25, (0, 8, 0)), (29, (0, -2, 4)), (35, (0, 12, 22)), (40, (0, 13, 26)), (62, (0, 12, 26)), (78, None)],
               nk=[(0, None), (9, (0, -2, 16)), (13, (0, -4, 12)), (17.5, (0, 14, 4)), (20, (0, -4, 0)), (25, (0, 0, 6)), (30, (0, -4, 20)), (37, (0, -12, 62)), (62, (0, -12, 62)), (74, (0, -2, 22)), (84, None)],
               hd=[(0, None), (7, (7, 2, 15)), (11, (0, -3, 8)), (13, (0, -3, 8)), (17.5, (0, 4, 0)), (20, (0, -6, 0)), (30, (0, -2, 14)), (37, (4, -6, 38)), (62, (6, -5, 38)), (74, (-3, 2, 14)), (84, None)],
               fr=[(0, None), (11, None), (15, G["fr"]), (17, G["fr"]), (20, foot("fr", 5, 0, 9, 40, 8)), (24, foot("fr", 6, 0, 24, 80, 20)), (27, foot("fr", 7, 0, 12, 20)), (30, foot("fr", 5, -2)), (72, foot("fr", 5, -2)), (78, foot("fr", 3, -1, 5, 40, 8)), (86, None)],
               fl=[(0, None), (17, None), (20, foot("fl", 4, 0, 9, 40, 8)), (24, foot("fl", 5, 0, 23, 80, 20)), (27, foot("fl", 6, 0, 11, 20)), (30, foot("fl", 4, 2)), (66, foot("fl", 4, 2)), (69, foot("fl", 2, 1, 2.5, 20)), (72, None)],
               hl=[(0, None), (17, foot("hl")), (20, foot("hl", 0, 0, 0, 40, -36)), (23, foot("hl", -6, 0, 12, 56)), (28, foot("hl", 2, 0, 9, 10)), (31.5, foot("hl", 1, 2)), (78, foot("hl", 1, 2)), (81, foot("hl", 0, 1, 2, 18)), (84, None)],
               hr=[(0, None), (17, foot("hr")), (20, foot("hr", 0, 0, 0, 40, -36)), (23, foot("hr", -8, 0, 12, 56)), (28, foot("hr", 0, 0, 9, 10)), (32, foot("hr", -2, -2)), (72, foot("hr", -2, -2)), (75, foot("hr", 0, -1, 2, 18)), (78, None)],
               el=[(0, None), (8, None), (11, (8, 14, 64)), (15, (10, 14, 64)), (20, (34, 10)), (26, (30, 10)), (31, (10, 0)), (34, (-12, -10, 0, -6)), (38, (-6, -8, 20, -2)), (62, (-4, -8, 26, -2)), (72, (20, 14, 0)), (86, None)],
               er=[(0, None), (4, None), (7, (16, 26, 80)), (15, (14, 24, 80)), (20, (34, 14)), (26, (30, 14)), (31, (10, 4)), (34, (-12, -8, 0, -6)), (38, (-6, -6, -24, -2)), (62, (-4, -4, -30, -2)), (74, (24, 26, 10)), (86, None)],
               jaw=[(0, None), (3, 16), (6, 8), (9, 12), (11, 1), (17, 1), (21, 22), (26, 16), (31, 3), (36, 9), (62, 7), (70, 14), (80, 5)], lip=[(0, 0), (11, -.2), (21, -.3), (36, -.7), (62, -.6), (78, 0)],
               eye=[(0, 0), (10, 0), (12, (-7, -7, -4)), (62, (-7, -7, -4)), (72, (12, 12, 4)), (82, 0)], bw=[(0, None), (12, (16, 1.2)), (20, (10, .8)), (36, (26, 1.2)), (62, (28, 1.1)), (84, None)],
               rf=[(0, 0), (11, 8), (20, 0), (30, 10), (34, 40), (62, 32), (78, 0)],
               t1=[(0, None), (11, (0, 8, 0)), (17, (0, -4, 0)), (24, (0, -14, 0)), (30, (0, 4, 0)), (35, (0, 34, 0)), (62, (0, 30, 0)), (82, None)], t2=[(0, None), (24, (0, -4, 0)), (35, (0, 20, 0)), (62, (0, 18, 0)), (82, None)], t4=[(0, None), (30, None), (36, (0, -16, 0)), (62, (0, -14, 0)), (80, None)],
               add={"off": lambda f: (0, .14 * sh(f), 0), "hd": lambda f: (.9 * sh(f), 0, 0), "t2": lambda f: (0, 0, 2 * sh(f)), "jaw": lambda f: 1.6 * sh(f), "eye": blinks(68, 73, w=1.2)})
    return DG_N, C


# ---------------------------------------------------------------- Sad
SD = {"voice_fades": 34, "ears_down": 44, "sigh": 54, "hold": 84}
SD_N = 90
SADT = dict(t1=(0, -5, 0), t2=(0, 3, 0), t3=(0, -20, 2), t4=(0, -33, 0), t5=(0, -24, 0), t6=(0, -8, 0))


def sad():
    """話しながら、声がだんだん小さくなる → 耳が片方ずつ寝て、上げた前足を下ろし、尾が床へ下がる → 一度だけ見上げて、うつむく"""
    seg = ((2, 12, 15), (14, 24, 8), (27, 34, 3.5))
    C = tracks(SD_N,
               off=[(0, 0), (20, (0, 0, -.4)), (44, (-.5, 0, -1.5)), (52, (-.5, 0, -.6)), (64, (-1, 0, -2.6)), (SD_N, (-1, 0, -2.6))],
               pel=[(0, None), (50, (0, 0, 0)), (66, (0, 1.5, 0)), (SD_N, (0, 1.5, 0))], sp=[(0, None), (30, (0, 0, 6)), (52, (0, -2, 5)), (66, (0, 5, 4)), (SD_N, (0, 5, 4))],
               nk=[(0, None), (14, (0, 2, 20)), (36, (0, 15, 14)), (50, (0, 11, 14)), (66, (0, 24, 8)), (SD_N, (0, 25, 8))],
               hd=[(0, None), (14, (6, 2, 15)), (36, (4, 1, 6)), (50, (8, -14, 13)), (56, (8, -15, 13)), (68, (6, -9, 4)), (SD_N, (6, -8, 4))],
               fr=[(0, None), (22, None), (34, foot("fr", 1, 0, 3, 28, 4)), (40, G["fr"]), (SD_N, G["fr"])],
               el=[(0, None), (22, (8, 2)), (34, (26, 26, -4, -2)), (46, (40, 50, -8, -4)), (52, (34, 44, -6, -2)), (66, (52, 66, -10, -5)), (SD_N, (53, 68, -10, -5))],
               er=[(0, None), (14, (20, 30, 8, 2)), (28, (40, 50, -6, -3)), (46, (48, 60, -8, -4)), (52, (42, 54, -6, -2)), (68, (56, 72, -10, -5)), (SD_N, (57, 74, -10, -5))],
               jaw=[(0, 7), (14, 4), (34, 1), (48, 1), (54, 4), (64, 1), (SD_N, 0)], lip=[(0, 0), (20, -.4), (40, -1.2), (SD_N, -1.7)],
               eye=[(0, 0), (30, (6, 6, 0, 14)), (44, (12, 12, 0, 26)), (52, (4, 4, 0, 22)), (68, (15, 15, 0, 34)), (SD_N, (15, 15, 0, 34))], bw=[(0, None), (30, (28, .4)), (50, (40, .7)), (66, (42, .5)), (SD_N, (42, .5))],
               **{k: [(0, None), (24, None), (60, v), (SD_N, v)] for k, v in SADT.items()},
               add={"jaw": lambda f: chatter(f, seg), "hd": lambda f: -.2 * chatter(f, seg), "eye": blinks(36, 60, w=2)})
    return SD_N, C


# ---------------------------------------------------------------- WindSickle
WS = {"windup": 10, "takeoff": 14, "release": 20, "land": 25, "follow_end": 40}
WS_N = 58


def windsickle():
    """右へひねって尾をためる → 低く跳び、左へ一回転 → 尾が前を通る瞬間に風の刃を放つ → 低く着地し、尾が流れる"""
    C = tracks(WS_N,
               spin=[(0, 0), (13, 0), (14.5, 12), (23.5, 348), (25, 360), (WS_N, 360)],
               off=[(0, 0), (5, (0, 0, .6)), (10, (-1, -.8, -7.5)), (12, (-1, -.8, -7.5)), (14.5, (0, 0, 2)), (19, (0, 0, 13)), (22, (0, 0, 10)), (25, (0, 0, 0)), (29, (-.5, .8, -8.5)), (38, (-.5, .6, -6.5)), (48, (0, 0, -.4)), (54, 0)],
               pel=[(0, None), (10, (2, 3, -14)), (12, (2, 3, -15)), (15, (0, -6, 4)), (19, (-7, 2, 0)), (24, (0, 3, 0)), (29, (-2, 4, 12)), (38, (-2, 3, 9)), (50, None)],
               sp=[(0, None), (10, (0, 4, -24)), (12, (0, 4, -25)), (15, (0, -2, 14)), (19, (0, 6, 20)), (25, (0, 2, 6)), (30, (0, 4, -6)), (38, (0, 2, -4)), (50, None)],
               nk=[(0, None), (9, (0, 4, 22)), (12, (0, 4, 24)), (16, (0, 0, 30)), (21, (0, -2, 24)), (26, (0, -6, 4)), (38, (0, -8, 0)), (52, None)],
               hd=[(0, None), (9, (-4, 4, 14)), (12, (-4, 4, 16)), (16, (0, 2, 18)), (21, (0, 0, 14)), (26, (0, -2, 2)), (38, (0, 0, 0)), (52, None)],
               fr=[(0, None), (7, foot("fr", 2, -1)), (12.5, foot("fr", 2, -1)), (14.5, foot("fr", 2, -1, 7, 40, 8)), (19, foot("fr", 2, 1, 21, 84, 20)), (22.5, foot("fr", 4, 0, 11, 20)), (25, foot("fr", 4, -2)), (44, foot("fr", 4, -2)), (48, foot("fr", 3, -1, 6, 44, 8)), (54, None)],
               fl=[(0, None), (12.5, None), (14.5, foot("fl", 1, 0, 7, 40, 8)), (19, foot("fl", 1, -1, 20, 84, 20)), (22.5, foot("fl", 3, 0, 11, 20)), (25, foot("fl", 3, 2)), (42, foot("fl", 3, 2)), (45, foot("fl", 2, 1, 2.5, 20)), (48, None)],
               hl=[(0, None), (12, foot("hl")), (14, foot("hl", 0, 0, 0, 36, -32)), (18, foot("hl", 0, 0, 16, 56)), (22.5, foot("hl", 2, 0, 9, 14)), (26, foot("hl", -1, 2.5)), (50, foot("hl", -1, 2.5)), (53, foot("hl", 0, 1, 2, 18)), (56, None)],
               hr=[(0, None), (12, foot("hr")), (14, foot("hr", 0, 0, 0, 36, -32)), (18, foot("hr", 0, 0, 16, 56)), (22.5, foot("hr", 2, 0, 9, 14)), (26, foot("hr", 0, -2.5)), (46, foot("hr", 0, -2.5)), (49, foot("hr", 0, -1, 2, 18)), (52, None)],
               el=[(0, None), (10, (26, 8)), (16, (44, 16, 0, 4)), (23, (40, 14, 0, 4)), (29, (8, 0)), (38, (-2, -6)), (52, None)], er=[(0, None), (10, (26, 10)), (16, (44, 18, 0, 4)), (23, (40, 16, 0, 4)), (29, (10, 4)), (38, (0, 2)), (52, None)],
               jaw=[(0, None), (9, 2), (13, 2), (18, 24), (22, 22), (28, 8), (38, 9), (50, None)], lip=[(0, 0), (18, .3), (38, .5), (52, 0)], eye=[(0, 0), (10, (6, 6, 5)), (18, (0, 0, 3)), (29, (4, 4, 6)), (50, 0)], bw=[(0, None), (10, (-10, .1)), (30, (-8, .3)), (40, (2, .7)), (54, None)],
               rf=[(0, 0), (12, 0), (19, 22), (30, 4), (44, 0)],
               t1=[(0, None), (10, (0, 2, 26)), (13, (0, 2, 28)), (18, (0, -6, -24)), (22, (0, -8, -20)), (28, (0, 2, -34)), (34, (0, 4, -14)), (42, (0, 2, 10)), (52, None)],
               t2=[(0, None), (11, (0, 0, 20)), (18, (0, -12, -18)), (23, (0, -12, -16)), (29, (0, 2, -24)), (36, (0, 2, -8)), (44, (0, 0, 8)), (54, None)],
               t3=[(0, None), (19, (0, -18, -10)), (24, (0, -14, -10)), (32, None)], t4=[(0, None), (19, (0, -26, -8)), (24, (0, -20, -6)), (33, None)], t5=[(0, None), (19, (0, -22, 0)), (24, (0, -16, 0)), (34, None)],
               add={"eye": blinks(45)})
    return WS_N, C


# ---------------------------------------------------------------- EarsUpWave
EW = {"ears_up": 15, "still_start": 20, "still_end": 68, "swallow": 74, "sit": 92, "paw_up": 96, "loop_start": 104, "loop_end": 144, "last_hold": 156, "paw_down": 178}
EW_N = 204


def earsupwave():
    """言葉を聞いて、耳がぴんと立つ。口を閉じ、何も言わずに見つめる → こみ上げるものをのみこみ、腰を下ろして、前足を高く上げて大きく振る → 振り終えた前足が少しだけ残り、下りる"""
    a, b = EW["loop_start"], EW["loop_end"]
    wv = lambda f: sin((f - a) / 20)
    won = lambda f: ramp(f, a - 15, a - 5) * (1 - ramp(f, b + 2, b + 11))
    st = lambda f: ramp(f, 24, 40) * (1 - ramp(f, 64, 72))
    SIT = (-3, 0, -13.5)
    HEEL = {k: foot(k, 2, .8 if k == "hl" else -.8, 0, -56, 40) for k in ("hl", "hr")}
    OUT, IN = A((1, -15, -121, -64, -10, 14, -3)), A((1, 19, -126, -32, 6, 2, -3))      # 振る前足の、外と内の端。顔を隠さないよう、いつも顔の右にある
    UP, SW = tuple((OUT + IN) / 2), (IN - OUT) / 2
    LOW = (.85, 4, -84, -44, 6, -10, -8)
    C = tracks(EW_N,
               off=[(0, 0), (9, (0, 0, -.8)), (15, (.3, 0, 1.3)), (20, (.4, 0, .8)), (68, (.8, .2, .8)), (75, (0, 0, -.8)), (80, (0, 0, -.6)), (92, SIT), (160, SIT), (182, (0, 0, -.6)), (192, 0)],
               pel=[(0, None), (15, (0, -1, 0)), (68, (0, -1, 0)), (80, (0, 0, 0)), (92, (0, -27, 0)), (160, (0, -27, 0)), (182, None)],
               sp=[(0, None), (9, (0, 0, 6)), (15, (0, -6, 7)), (68, (0, -5, 8)), (76, (0, 1, 7)), (92, (0, 4, 10)), (160, (0, 5, 10)), (184, None)],
               nk=[(0, None), (9, (0, 7, 18)), (15, (0, -9, 20)), (20, (0, -6, 20)), (68, (0, -8, 20)), (76, (0, 6, 16)), (82, (0, 2, 18)), (93, (0, 8, 18)), (147, (0, 8, 18)), (164, (0, 12, 16)), (186, None)],
               hd=[(0, None), (9, (4, 8, 12)), (15, (1, -5, 16)), (20, (2, -3, 16)), (50, (5, -5, 16)), (68, (7, -6, 16)), (76, (3, 10, 12)), (82, (3, 6, 13)), (93, (8, 4, 14)), (147, (8, 4, 14)), (158, (11, 1, 15)), (168, (8, 8, 12)), (188, None)],
               el=[(0, None), (9, (18, 12, 0, 2)), (11, (18, 12, 0, 2)), (15, (-12, -12, -4, -8)), (18, (-3, -7, -4)), (21, (-6, -9, -4, -2)), (68, (-5, -8, -4)), (76, (16, 10, 0, 2)), (84, (8, 4)), (94, (-4, -4, -2)), (147, (-4, -4, -2)), (160, (10, 10, 0, 1)), (172, (20, 22, 0, 2)), (190, None)],
               er=[(0, None), (9, (24, 28, 6, 3)), (11, (24, 28, 6, 3)), (15, (-12, -10, -4, -8)), (18, (-3, -5, -4)), (21, (-6, -7, -4, -2)), (68, (-5, -6, -4)), (76, (18, 14, 0, 2)), (84, (10, 8)), (94, (-2, 2, -2)), (147, (-2, 2, -2)), (162, (14, 16, 0, 1)), (174, (24, 28, 4, 2)), (190, None)],
               jaw=[(0, None), (6, 5), (13, 0), (90, 0), (100, 5), (146, 5), (158, 1), (176, 0), (196, None)], lip=[(0, 0), (20, -.1), (50, -.5), (68, -.6), (78, -.7), (94, .55), (146, .55), (160, .1), (174, -.3), (192, 0)],
               eye=[(0, 0), (9, (8, 8, 2)), (14, (-5, -5, -2)), (22, (-5, -5, -2)), (56, (-3, -3, 2, 6)), (68, (2, 2, 5, 12)), (76, (28, 28, 8, 8)), (82, (20, 20, 8, 8)), (94, (5, 5, 9, 10)), (147, (5, 5, 9, 10)), (160, (6, 6, 7, 20)), (176, (12, 12, 4, 20)), (194, 0)],
               bw=[(0, None), (9, (14, .1)), (15, (8, 1.2)), (24, (10, 1.1)), (56, (30, 1.0)), (68, (36, .9)), (78, (40, .5)), (94, (30, .9)), (147, (30, .9)), (160, (38, .7)), (178, (30, .4)), (198, None)],
               fr=[(0, None), (17, None), (27, foot("fr", 1, 0, 3, 30, 4)), (33, G["fr"]), (82, G["fr"]), (88, foot("fr", 3, 0, 8, 40, 8)), (176, foot("fr", 3, 0, 7, 40, 8)), (184, foot("fr", 1, 0, 4, 40, 8)), (194, None)],
               arm=[(0, (0, *LOW[1:])), (82, (0, 2, -40, -20, 0, -20, 12)), (90, LOW), (97, UP), (b, UP), (159, (1, 2, -116, -50, 0, 0, 6)), (168, LOW), (181, (0, 2, -40, -20, 0, -20, 12)), (EW_N, (0, 2, -40, -20, 0, -20, 12))],
               fl=[(0, None), (80, None), (84, foot("fl", -2, 0, 2.5, 20)), (88, foot("fl", -5, .5)), (172, foot("fl", -5, .5)), (176, foot("fl", -2, 0, 2.5, 20)), (180, None)],
               hl=[(0, None), (80, None), (92, HEEL["hl"]), (160, HEEL["hl"]), (178, None)], hr=[(0, None), (80, None), (92, HEEL["hr"]), (160, HEEL["hr"]), (178, None)],
               rf=[(0, 0), (11, 0), (15, 16), (22, 6), (68, 6), (78, 0)],
               t1=[(0, None), (11, (0, -4, 0)), (16, (0, 14, 0)), (68, (0, 8, 0)), (78, (0, 2, 0)), (92, (0, 32, 0)), (147, (0, 32, 0)), (160, (0, 30, 0)), (184, None)], t2=[(0, None), (80, None), (92, (0, 5, 0)), (147, (0, 5, 0)), (160, (0, 4, 0)), (184, None)],
               add={"arm": lambda f: (SW * wv(f) + A((0, 0, 0, 0, 9 * sin((f - a) / 20 - .09), 0, 0))) * won(f), "hd": lambda f: (4 * wv(f - 2) * won(f) + .35 * st(f) * math.sin(f * 1.7), 0, 1.5 * wv(f - 1) * won(f)),
                    "off": lambda f: A((0, .7 * wv(f - 1), 0)) * won(f), "s3": lambda f: A((-3 * wv(f - 1), 0, 0)) * won(f), "n1": lambda f: A((2 * wv(f - 1), 0, 0)) * won(f), "s2": lambda f: -.8 * st(f) * sin((f - 24) / 22),
                    "el": lambda f: (.9 * st(f) * math.sin(f * 2.1) + 3 * wv(f - 4) * won(f), 3 * wv(f - 3) * won(f), 0, 2 * wv(f - 6) * won(f)), "er": lambda f: (.9 * st(f) * math.sin(f * 2.1 + 1) - 3 * wv(f - 4) * won(f), -3 * wv(f - 3) * won(f), 0, 2 * wv(f - 6) * won(f)),
                    "bw": lambda f: (1.6 * st(f) * math.sin(f * 1.3), 0), "eye": blinks(44, 168, w=1.8),
                    "t1": lambda f: A((0, 0, 8 * sin((f - a) / 20))) * won(f), "t2": lambda f: A((0, 0, 8 * sin((f - a) / 20 - .12))) * won(f), "t3": lambda f: A((0, 0, 6 * sin((f - a) / 20 - .24))) * won(f)})
    return EW_N, C


# ---------------------------------------------------------------- 節目
FOOT = {"fl": ("front_l", "hand_l"), "fr": ("front_r", "hand_r"), "hl": ("hind_l", "foot_l"), "hr": ("hind_r", "foot_r")}


def events():
    hit = lambda *fs: [{"frame": round(f, 2), "foot": FOOT[k][0], "bone": FOOT[k][1]} for f, k in sorted(fs)]
    cm = lambda v: [round(v.x, 1), round(v.y, 1), round(v.z, 1)]
    gait = lambda N, v, on, duty: {"frames": N, "loop": True, "speed_cm_s": v, "cm_per_loop": round(v / FPS * N, 2), "footsteps": hit(*((on[k] * N, k) for k in LEGS)), "lift": hit(*(((on[k] + duty) % 1 * N, k) for k in LEGS))}
    r = WS["release"]
    q = TIPS["WindSickle"]
    print("尾が真ん前に来るコマ", min(range(14, 26), key=lambda f: abs(math.atan2(q[f]["tail_06"].y, q[f]["tail_06"].x))), "放つコマ", r, {f: cm(q[f]["tail_06"]) for f in range(16, 24)})
    return {
        "fps": FPS, "note": "frame は 0 始まり。足跡の位置は bone の先（tail）の真下。位置は cm で [前, 左, 上]、root が原点。root は動かないので、Walk と Run は speed_cm_s で前へ進める",
        "flow": {"立ち姿": "Stand は右の前足を上げている。Idle と Talk の 0 コマ目、くり返さない動きの始めと終わりは、体が Stand と同じ姿（Sad の終わりは別）。Idle と Talk は尾が揺れているので、0.1〜0.2秒かけて混ぜる",
                 "歩きと走り": "Walk と Run は、右の前足が上がっている 0 コマ目から始め、0.15〜0.2秒かけて混ぜる",
                 "飛び降りる": f"{JD['takeoff']}〜{JD['land']} コマ目の間にアクターを下げる。高い所からは {JD['fall_start']}〜{JD['fall_end']} コマ目をゆっくり再生して時間を合わせる",
                 "得意顔": f"JumpDown を {JD['proud'] + 30} コマ目で止めると、顔を上げたまま", "跳びのく": f"{DG['takeoff'] - 1}〜{DG['land']} コマ目の間に、アクターを前へ {LEAP}cm 動かす", "落ちこむ": "Sad の最後の姿で止める",
                 "手を振る": f"EarsUpWave を再生し、{EW['loop_start']}〜{EW['loop_end']} コマ目をくり返す → 続きを再生すると前足を下ろして立つ", "何も言わない間": f"EarsUpWave の {EW['still_start']}〜{EW['still_end']} コマ目。のばすときは 60 コマ目で止める"},
        "Stand": {"frames": 1, "loop": False, "raised_foot": "front_r", "footsteps": []},
        "Idle": {"frames": IDLE_N, "loop": True, "events": {"ear_l": [8, 43, 89], "ear_r": [24, 71, 117], "blink": [25, 63, 67, 112]}, "footsteps": hit((20, "fr"), (71, "fl"), (113, "fl"))},
        "Walk": gait(WALK_N, WALK_CMS, WALK_ON, WALK_DUTY), "Run": gait(RUN_N, RUN_CMS, RUN_ON, RUN_DUTY),
        "Talk": {"frames": TALK_N, "loop": True, "events": TK, "mouth_moving": [[3, 30], [32, 58], [61, 85], [114, 135]], "footsteps": hit(*((67, k) for k in LEGS))},
        "JumpDown": {"frames": JD_N, "loop": False, "events": JD, "actor_move": {"start": JD["takeoff"], "end": JD["land"], "axis": "down", "preview_cm": DROP}, "fall_section": {"start": JD["fall_start"], "end": JD["fall_end"]}, "footsteps": hit((30, "fl"), (30, "fr"), (31.5, "hl"), (32, "hr"))},
        "Dodge": {"frames": DG_N, "loop": False, "events": DG, "actor_move": {"start": DG["takeoff"] - 1, "end": DG["land"], "axis": "forward", "cm": LEAP}, "footsteps": hit((30, "fl"), (30, "fr"), (31.5, "hl"), (32, "hr"))},
        "Sad": {"frames": SD_N, "loop": False, "hold_last_frame": True, "events": SD, "mouth_moving": [[2, 12], [14, 24], [27, 34]], "footsteps": hit((40, "fr"))},
        "WindSickle": {"frames": WS_N, "loop": False, "events": WS, "release": {"frame": r, "bone": "tail_06", "tail_tip_cm": cm(TIPS["WindSickle"][r]["tail_06"]), "wind_tip_bone": "wind_a_02", "wind_tip_cm": cm(TIPS["WindSickle"][r]["wind_a_02"]), "direction": "forward"},
                       "swing": [{"frame": f, "tail_tip_cm": cm(TIPS["WindSickle"][f]["tail_06"]), "wind_tip_cm": cm(TIPS["WindSickle"][f]["wind_a_02"])} for f in range(14, 27)], "footsteps": hit((25, "fl"), (25, "fr"), (26, "hl"), (26, "hr"))},
        "EarsUpWave": {"frames": EW_N, "loop": False, "events": EW, "loop_section": {"start": EW["loop_start"], "end": EW["loop_end"], "note": "end の姿は start と同じ。end の前のコマから start へ戻す"}, "silent": [EW["still_start"], EW["still_end"]], "footsteps": hit((33, "fr"), (88, "fl"), (180, "fl"))},
    }


# ---------------------------------------------------------------- 作って書き出す
for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
action("Stand", 1, {})
action("Idle", *idle(), waves=3)
action("Walk", *walk(), lag=.5)
action("Run", *run(), lag=.3, soft=.4)
action("Talk", *talk(), waves=3)
action("JumpDown", *jumpdown(), lag=.6, act=lambda f: drop(f) * .25)
action("Dodge", *dodge(), lag=.5, act=leap)
action("Sad", *sad(), period=52, calm=True)
action("WindSickle", *windsickle(), lag=.3, soft=.45)
action("EarsUpWave", *earsupwave(), sec=(EW["loop_start"], EW["loop_end"]), period=40)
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
    f.write(data.replace(here, b"kogitsune.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "kogitsune.fbx"))
# ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）
for area in (a for s in bpy.data.screens for a in s.areas):
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "kogitsune_anim.blend"), copy=True)
with open(os.path.join(DEST, "anim_kogitsune_events.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(events(), f, ensure_ascii=False, indent=1)
print("DONE", flush=True)
