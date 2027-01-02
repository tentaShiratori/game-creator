"""霧のクラゲの動きを作る。

  blender --background kurage.blend --python anim_kurage.py [-- 出力先]

出力: kurage.fbx（モデルと全部の動き）、kurage_anim.blend、anim_kurage_events.json（FBX の書き出しが成功した後に書く）
30fps。root は床の上で動かない。体の上下と傾きは pelvis。Blender では -Y が前、+X が左。

体の動きは、節目の値（keys）をなめらかにつないだもの。触手は、節ごとに「向きたい方向」へ遅れて付いていくばねで動く（chain）。
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.dirname(os.path.abspath(__file__))
FPS, NP = 30, 11
rig, ob, sc = bpy.data.objects["Armature"], bpy.data.objects["SK_Enemy_Kurage"], bpy.context.scene
arm = rig.data
A = np.array
HEAD = {b.name: b.head_local.copy() for b in arm.bones}
TIP = {b.name: b.tail_local.copy() for b in arm.bones}
REST = {b.name: b.matrix_local.to_3x3() for b in arm.bones}
PAR = {b.name: b.parent.name if b.parent else None for b in arm.bones}
ORDER = [b.name for b in arm.bones]
I3 = Matrix.Identity(3)
PHI = [2 * math.pi * i / NP for i in range(NP)]
BIND, OPEN = 25.0, 33.0
RX = lambda a: Matrix.Rotation(math.radians(a), 3, "X")
RY = lambda a: Matrix.Rotation(math.radians(a), 3, "Y")
RZ = lambda a: Matrix.Rotation(math.radians(a), 3, "Z")
sin = lambda t: math.sin(2 * math.pi * t)
CHAINS = []                                 # (名前, 骨, 外向き)
for n in ORDER:
    if n.endswith("_01"):
        c = [b for b in ORDER if b.startswith(n[:-2])]
        d = TIP[n] - HEAD[n]
        CHAINS.append((n[:-3], c, Vector((d.x, d.y, 0)).normalized()))


def smooth(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def curve(ks):
    """節目 (コマ, 値) を通り、行きすぎないなめらかな線"""
    xs, ys = A([k for k, _ in ks], float), A([np.atleast_1d(v) for _, v in ks], float)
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


FRONT = [(1 + math.cos(a)) / 2 for a in PHI]           # 板が正面（-Y）にあるほど 1
fb = lambda front, back, odd=0: [back + (front - back) * c + odd * (i % 2 * 2 - 1) for i, c in enumerate(FRONT)]


# 体の値。off 位置、rot (前へ傾く, 左へ傾く, 左を向く)、th 板の開き（板ごと）、curl 板の先の曲げ（板ごと）（正で内へ）、twist 頂のねじれ、
# spread 触手の広がり、arc 触手の先の曲がり、aim 触手を向ける方向と強さ、pull 触手が体の軸に付いていく度合い（残りは真下へ）
ZERO = dict(off=(0, 0, 0), rot=(0, 0, 0), th=[OPEN] * NP, curl=[2] * NP, twist=0, spread=17, arc=-14, aim=(0, 0, 0, 0), pull=.55)
full = lambda k, v: A([v] * NP if k in ("th", "curl") and np.ndim(v) == 0 else v, float)


def keys(*ks, loop=0, lead=None):
    """(コマ, {値}) を並べる。書いていない値は、そのコマでは節目にしない。lead: 前の動きの (値の線, コマ)"""
    C = {}
    for c, z in ZERO.items():
        v = [(f, full(c, d[c])) for f, d in ks if c in d]
        if lead:
            v = [(-i, lead[0][c](lead[1] - i)) for i in (3, 2, 1, 0)] + [x for x in v if x[0] > 0]
        elif not v or v[0][0] > 0 and not loop:
            v = [(0, full(c, z))] + v
        if loop:
            v = [(f + n * loop, x) for n in (-2, -1, 0, 1, 2) for f, x in v if f < loop]
        C[c] = curve(v)
    return C


STATE, ROWS = {}, {}
LO = 6.0                                    # 触手を、床より下へ入れない高さ


def solve(name, N, C, loop=False, start=None, end=None, wave=None, stiff=1.0, travel=None, plates=None, drag=.0045, late=1.4, film=None):
    """1コマずつ、骨の向き D と位置 P を出す。start / end: (動き, コマ)。そこの触手の形から始める、そこへつなぐ"""
    wave = wave or (lambda f: (5, 1 / 60))
    X = travel or (lambda f: 0.0)
    sub, dt = 4, 1 / FPS / 4
    ks = [(nm, j) for nm, c, _ in CHAINS for j in range(len(c))]
    val = lambda c, f: C[c](f % N if loop else f)

    def body(f):
        o, r = val("off", f), val("rot", f)
        D = {"root": I3, "pelvis": RZ(r[2]) @ RX(r[0]) @ RY(r[1])}
        P = {"root": HEAD["root"].copy(), "pelvis": HEAD["pelvis"] + Vector(o)}
        D["crown"] = D["pelvis"] @ RZ(float(val("twist", f)[0]))
        D["core"] = D["pelvis"] @ RZ(float(val("twist", f - 3)[0]) * .6)
        for b in ("crown", "core"):
            P[b] = P[PAR[b]] + D[PAR[b]] @ (HEAD[b] - HEAD[PAR[b]])
        for i in range(NP):
            a, b = f"plate_{i + 1}", f"plate_tip_{i + 1}"
            g = f - late * ((i * 4) % NP) / NP                                  # 1枚ずつ、少しずらす
            ax = Vector((-math.cos(PHI[i]), -math.sin(PHI[i]), 0))
            D[a] = D["crown"] @ Matrix.Rotation(math.radians(val("th", g)[i] - BIND), 3, ax)
            P[a] = P["crown"] + D["crown"] @ (HEAD[a] - HEAD["crown"])
            D[b] = D[a] @ Matrix.Rotation(math.radians(-val("curl", g - 1.5)[i]), 3, ax)
            if plates:
                plates(i, f, D, P)
            P[b] = P[a] + D[a] @ (HEAD[b] - HEAD[a])
            c = f"film_{i + 1}"
            D[c], P[c] = D[a], P[a]
        return D, P

    def want(f, D):
        e = .5
        v = (Vector(val("off", f + e)) - Vector(val("off", f - e)) + Vector((0, -(X(f + e) - X(f - e)), 0))) * FPS
        sp, arc, aim, pull = float(val("spread", f)[0]), float(val("arc", f)[0]), val("aim", f), float(val("pull", f)[0])
        down = (D["core"] @ Vector((0, 0, -1)) * pull + Vector((0, 0, -1)) * (1 - pull)).normalized()
        amp, hz = wave(f)
        out = {}
        for q, (nm, c, r) in enumerate(CHAINS):
            r_ = D["core"] @ r
            r_ = (r_ - down * r_.dot(down)).normalized()
            t_ = down.cross(r_)
            k = .35 if nm[0] == "w" else 1
            n = len(c)
            for j in range(n):
                u = (j + .5) / n
                ph = f * hz - .55 * u + q * .37
                a = math.radians(k * (sp * (1 - .5 * u) + arc * max(0, u - .3) * 2) + amp * (.3 + 1.5 * u) * sin(ph))
                b = math.radians(amp * .8 * (.2 + 1.4 * u) * sin(ph * 1.0 + .31 + q * .21))
                d = down * math.cos(a) + r_ * math.sin(a) + t_ * math.sin(b)
                if aim[3] > 0:
                    d = d.normalized().lerp((Vector(aim[:3]).normalized() + (r_ * .22 + down * .06) * (1 - .6 * u)).normalized(), float(aim[3]) * (1 - .25 * (nm[0] == "w")))
                out[nm, j] = (d.normalized() - v * drag * (.5 + u)).normalized()
        return out

    def step(st, f):
        D, _ = body(f)
        w = want(f, D)
        for nm, j in ks:
            d, v = st[nm, j]
            om = stiff * (15 - 1.5 * j)
            for _ in range(1):
                v = v + ((w[nm, j] - d) * om * om - v * 2 * .62 * om) * dt
                d = (d + v * dt).normalized()
            st[nm, j] = (d, v)
    D0, _ = body(0)
    w0 = want(0, D0)
    st = {k: (w0[k].copy(), Vector()) for k in ks}
    if start:
        st = {k: (d.copy(), v.copy()) for k, (d, v) in STATE[start].items()}
    if loop:
        for i in range(3 * N * sub):
            step(st, i / sub - 3 * N)
    rows = []
    for f in range(N + 1):
        if f:
            for i in range(sub):
                step(st, f - 1 + (i + 1) / sub)
        STATE[name, f] = {k: (d.copy(), v.copy()) for k, (d, v) in st.items()}
    if loop:
        STATE[name, N] = STATE[name, 0]
    for f in range(N + 1):
        D, P = body(f)
        s = STATE[name, f]
        if end:                                                 # 終わりの形へつなぐ
            k = smooth((f - N + 14) / 14)
            s = {q: (d.lerp(STATE[end][q][0], k).normalized(), v.lerp(STATE[end][q][1], k)) for q, (d, v) in s.items()}
            STATE[name, f] = s
        for nm, c, r0 in CHAINS:
            R0, d0 = D["core"], (TIP[c[0]] - HEAD[c[0]]).normalized()
            P[c[0]] = P["core"] + D["core"] @ (HEAD[c[0]] - HEAD["core"])
            for j, b in enumerate(c):
                L = (TIP[b] - HEAD[b]).length
                d = s[nm, j][0].copy()
                if P[b].z + d.z * L < LO:                          # 床にたまる
                    z = max(-.97, min(.97, (LO - P[b].z) / L))
                    h = Vector((d.x, d.y, 0))
                    h = (h + Vector((r0.x, r0.y, 0)) * .3).normalized()              # 向きが急に変わらないように、外へ寄せる
                    d = h * math.sqrt(1 - z * z) + Vector((0, 0, z))
                D[b] = (R0 @ d0).rotation_difference(d).to_matrix() @ R0
                R0 = D[b]
                if j + 1 < len(c):
                    P[c[j + 1]] = P[b] + D[b] @ (HEAD[c[j + 1]] - HEAD[b])
        rows.append((D, P))
    ROWS[name] = (rows, C, loop, X)
    write(name, rows, loop, film)


def write(name, rows, loop, size=None):
    """size: 霧の膜の大きさ（コマごと）"""
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    for b in ORDER:
        pb, r, p, last = rig.pose.bones[b], REST[b], PAR[b], None
        pb.rotation_mode = "QUATERNION"
        for f, (D, P) in enumerate(rows):
            q = (r.transposed() @ (D[p].transposed() if p else I3) @ D[b] @ r).to_quaternion()
            if last and last.dot(q) < 0:
                q.negate()
            last = pb.rotation_quaternion = q.copy()
            pb.keyframe_insert("rotation_quaternion", frame=f, group=b)
            if b == "pelvis" or b.startswith("plate") or f == 0:
                o = (D[p].transposed() @ (P[b] - P[p]) - (HEAD[b] - HEAD[p])) if p else Vector()
                pb.location = r.transposed() @ o
                pb.keyframe_insert("location", frame=f, group=b)
        if b.startswith("film"):
            for f in range(len(rows)):
                pb.scale = [max(.002, size(f)) if size else 1] * 3
                pb.keyframe_insert("scale", frame=f, group=b)
    act.use_frame_range = True
    act.frame_start, act.frame_end, act.use_cyclic = 0, len(rows) - 1, loop
    print("ACTION", name, len(rows) - 1, flush=True)


mixed = lambda v, *d: [v + x for x in d]
SHUT = [25.0] * NP                          # すぼめた傘。板がすき間なく並び、まっすぐな円すいになる。穴は一列にそろう
CLAW = [3.0] * NP


# ---------------------------------------------------------------- Float（漂う）
FL_N = 120
FLOAT = keys((0, dict(off=(0, 0, 0), th=33, curl=2, spread=22, rot=(3, 0, 0), twist=0)),
             (38, dict(off=(1.5, 0, -7), th=41, curl=-6, spread=28, rot=(0, 2, 2), twist=5)),      # ゆっくり開いて、沈む
             (62, dict(off=(0, 0, -5), th=38, curl=-3, spread=25, rot=(-1, 0, 0), twist=4)),
             (80, dict(off=(-1.5, 0, 4), th=26.5, curl=5, spread=15, rot=(3, -2, -2), twist=-4)),    # すぼめて、浮く
             (98, dict(off=(-.5, 0, 6), th=28.5, curl=4, spread=17, rot=(4, -1, 0), twist=-3)), loop=FL_N)
solve("Float", FL_N, FLOAT, True, wave=lambda f: (7, 1 / 60), late=5)
F0 = {c: g(0) for c, g in FLOAT.items()}
REST_ = {c: v for c, v in F0.items()}

# ---------------------------------------------------------------- Move（傘をすぼめて進む）
MV_N, MV_CMS = 44, 95
_sp = curve([(f + n * MV_N, v) for n in (-1, 0, 1) for f, v in ((0, 62), (8, 60), (17, 150), (24, 128), (34, 82))])
_cum = np.concatenate([[0], np.cumsum([(_sp(i / 8)[0] + _sp((i + 1) / 8)[0]) / 2 / 8 / FPS for i in range(MV_N * 8)])])
_cum *= MV_CMS * MV_N / FPS / _cum[-1]
way = lambda f: float(np.interp(f % MV_N, np.arange(MV_N * 8 + 1) / 8, _cum) + (f // MV_N) * _cum[-1])
MOVE = keys((0, dict(off=(0, 0, -4), rot=(24, 0, 0), th=40, curl=-6, spread=18, arc=-8, pull=.8)),
            (8, dict(off=(0, 2, -6), rot=(22, 2, 0), th=43, curl=-8, spread=20)),
            (17, dict(off=(0, -5, 5), rot=(33, 0, 0), th=25, curl=8, spread=4)),
            (24, dict(off=(0, -5, 7), rot=(31, -2, 0), th=26, curl=6, spread=5)),
            (35, dict(off=(0, -1, 1), rot=(27, -1, 0), th=33, curl=1, spread=12)), loop=MV_N)
solve("Move", MV_N, MOVE, True, wave=lambda f: (4, 1 / 44), travel=way, late=1.2, drag=.0042)

# ---------------------------------------------------------------- Close（傘をすぼめる、攻撃の予告）
CL = {"open_wide": 8, "snap_shut": 13, "hold_start": 30, "hold_end": 54}
CL_N = 58
tr = lambda f, a=1.0: a * smooth((f - 16) / 6) * math.sin(2 * math.pi * f / 4)
CLOSE = keys((0, REST_),
             (8, dict(off=(0, 3, -12), rot=(-8, 0, 0), th=54, curl=-12, twist=-10, spread=24, arc=-14)),       # 一度、大きく開いて沈む
             (10, dict(off=(0, 2, -8), th=50, curl=-8, twist=-6)),
             (13, dict(off=(0, -2, 12), rot=(12, 0, 0), th=SHUT, curl=CLAW, twist=14, spread=12)),             # ばちんと閉じる
             (15, dict(th=[x - .5 for x in SHUT], curl=[x + 5 for x in CLAW], twist=12)),
             (19, dict(off=(0, -4, 26), rot=(15, 0, 0), th=SHUT, curl=CLAW, twist=4, spread=27, arc=10, aim=(0, .5, -1, .2), pull=.9)),       # 高く上がり、触手を大きく広げて止まる
             (28, dict(off=(0, -5, 30), rot=(16, 0, 0), th=SHUT, curl=CLAW, twist=4, spread=29, arc=2, aim=(0, .6, -1, .24), pull=.9)),
             (CL_N, dict(off=(0, -5, 30), rot=(16, 0, 0), th=SHUT, curl=CLAW, twist=4, spread=29, arc=2, aim=(0, .6, -1, .24), pull=.9)))
_th, _tw = CLOSE["th"], CLOSE["twist"]
CLOSE["th"] = lambda f: _th(f) + A([tr(f + i * 1.3, .35) for i in range(NP)])                           # 閉じた板が、かたかたと震える
CLOSE["twist"] = lambda f: _tw(f) + tr(f, 1.1)
solve("Close", CL_N, CLOSE, start=("Float", 0), wave=lambda f: (5, 1 / 24), stiff=1.25, late=1.0)

# ---------------------------------------------------------------- Lash（触手を振り抜く）
LA = {"wind_up": 5, "hit_start": 9, "hit_end": 15, "follow_end": 20}
LA_N = 50
# 傘の口を、触手を振る向きへ傾ける（触手が板を突き抜けないように）
LASH = keys((5, dict(off=(6, 10, 34), rot=(25, -38, 12), th=[27] * NP, curl=CLAW, twist=34, aim=(.62, .42, -.78, .85), pull=.9)),
            (9, dict(off=(2, -8, 28), rot=(-28, -42, 6), th=32, curl=2, twist=0, aim=(.78, -.50, -.62, 1))),
            (12, dict(off=(-2, -16, 20), rot=(-46, 0, 0), th=40, curl=-8, twist=-22, aim=(-.05, -1, -.66, 1))),
            (15, dict(off=(-5, -14, 14), rot=(-32, 38, -8), th=46, curl=-10, twist=-32, aim=(-.85, -.58, -.64, 1))),
            (20, dict(off=(-5, -8, 8), rot=(-10, 34, -14), th=42, curl=-6, twist=-26, aim=(-.85, .10, -.80, .75), spread=18, arc=-14)),
            (30, dict(off=(-1, -2, -4), rot=(4, 4, -9), th=31, curl=3, twist=-8, aim=(-.5, .3, -.8, .0), pull=.55)),
            (LA_N, {**REST_, "aim": (-.5, .3, -.8, 0)}), lead=(CLOSE, CL_N))
solve("Lash", LA_N, LASH, start=("Close", CL_N), end=("Float", 0), wave=lambda f: (7 * smooth((f - 22) / 16), 1 / 60), stiff=2.1, late=.5, drag=.002)

# ---------------------------------------------------------------- Miss（攻撃を外し、傘が開ききる。内側の弱点が見える）
MI = {"blown_open": 7, "weak_start": 10, "hold_start": 34, "hold_end": 70, "weak_end": 76, "closed_again": 88}
MI_N = 100
wob = lambda f, k=1.0: k * smooth((f - 12) / 10) * (1 - smooth((f - 70) / 12))
MISS = keys((4, dict(th=64, curl=-10, aim=(-.6, -.6, -.4, .5))),
            (7, dict(off=(0, 2, -4), rot=(-40, 0, -24), th=99, curl=-22, twist=-8, aim=(0, -.3, -.9, .1), spread=30, arc=10, pull=.25)),        # 板がはね上がる
            (11, dict(off=(0, 6, -10), rot=(-44, 0, -6), th=88, curl=-6, twist=0, aim=(0, -.3, -.9, 0))),
            (16, dict(off=(0, 6, -8), rot=(-34, 0, 0), th=93, curl=-12, spread=22, arc=-10)),
            (24, dict(off=(0, 5, -6), rot=(-36, 0, 0), th=90, curl=-9)),
            (70, dict(off=(0, 5, -6), rot=(-36, 0, 0), th=90, curl=-9, twist=0, spread=22, arc=-10, pull=.25)),
            (76, dict(off=(0, 4, -11), rot=(-30, 0, 0), th=97, curl=-16)),                                   # 力をためて
            (86, dict(off=(0, 0, -6), rot=(-4, 0, 0), th=26, curl=8, twist=8, spread=10, pull=.5)),           # 閉じ直す
            (92, dict(off=(0, 0, 4), rot=(6, 0, 0), th=30, curl=4, twist=2)),
            (MI_N, {**REST_, "aim": (0, -.3, -.9, 0)}), lead=(LASH, LA["hit_end"] + 1))
_r, _t, _o = MISS["rot"], MISS["th"], MISS["off"]
MISS["rot"] = lambda f: _r(f) + A((3 * sin(f / 18), 9 * sin(f / 36), 7 * sin(f / 36 + .25))) * wob(f)                  # ふらふら揺れて、立て直せない
MISS["th"] = lambda f: _t(f) + A([4 * sin(f / 18 + i / NP) for i in range(NP)]) * wob(f)
MISS["off"] = lambda f: _o(f) + A((5 * sin(f / 36 + .2), 0, 2.5 * sin(f / 18 + .1))) * wob(f)
solve("Miss", MI_N, MISS, start=("Lash", LA["hit_end"] + 1), end=("Float", 0), wave=lambda f: (8, 1 / 36), stiff=.95, late=1.5)

# ---------------------------------------------------------------- Hit（打たれる）
HI_N = 28
HIT = keys((0, REST_),
           (3, dict(off=(3, 16, 5), rot=(-30, 10, 12), th=fb(25, 56, 2), curl=fb(14, -12, 3), twist=16, spread=30)),      # 前の板がへこみ、後ろへ飛ばされる
           (7, dict(off=(4, 22, 1), rot=(-20, 6, 8), th=fb(48, 32, -2), curl=fb(-8, 5, -2), twist=-6)),
           (13, dict(off=(1, 12, -5), rot=(9, -4, -3), th=fb(30, 37, 1), curl=3, twist=3, spread=14)),
           (HI_N, REST_))
solve("Hit", HI_N, HIT, start=("Float", 0), end=("Float", 0), stiff=1.1, late=.4, drag=.0035)

# ---------------------------------------------------------------- Crumble（板が1枚ずつ外れて、灰になる）
CR_N = 104
FALL = {6: 12, 2: 17, 9: 21, 4: 25, 11: 29, 7: 33, 3: 36, 10: 40, 1: 43, 5: 47, 8: 50}           # 板の番号: 外れるコマ
DUR = 19                                                        # 落ちるのにかかるコマ
CO = A([v.co[:] for v in ob.data.vertices])
gi = {g.name: g.index for g in ob.vertex_groups}
has = lambda *n: A([any(g.group in [gi[x] for x in n] and g.weight > .5 for g in v.groups) for v in ob.data.vertices])
mist = np.zeros(len(CO), bool)
for p in ob.data.polygons:
    if p.material_index == 3:
        mist[list(p.vertices)] = True
PV = {i: CO[has(f"plate_{i + 1}", f"plate_tip_{i + 1}") & ~mist] for i in range(NP)}
FREE = {}


def lie(i):
    """床に落ちた板の向き。穴を上にして、少しかたむく"""
    b = f"plate_{i + 1}"
    s = (TIP[b] - HEAD[b]).normalized()
    t = Vector((math.cos(PHI[i]), math.sin(PHI[i]), 0))
    n = s.cross(t)
    n = n if n.dot(Vector((math.sin(PHI[i]), -math.cos(PHI[i]), .3))) > 0 else -n
    yaw = PHI[i] + (.2, -.25, .12, -.18, .28, -.1, .22, -.2, .15, -.26, .1)[i]
    s2 = Vector((math.sin(yaw), -math.cos(yaw), (-.05, .05, -.03, .06, -.04, .03, -.05, .04, -.03, .05, -.04)[i])).normalized()
    n2 = (Vector((.12 * math.sin(i * 2.1), .12 * math.cos(i * 1.3), 1)))
    n2 = (n2 - s2 * n2.dot(s2)).normalized()
    M = lambda a, c: Matrix((a, c, a.cross(c))).transposed()
    return M(s2, n2) @ M(s, n).transposed()


def low(i, D, P):
    b = f"plate_{i + 1}"
    return ((PV[i] - A(HEAD[b])) @ A(D).T)[:, 2].min() + P.z


def falling(i, f, D, P):
    b, a = f"plate_{i + 1}", FALL[i + 1]
    if f < a:
        return
    if i not in FREE:
        FREE[i] = None
        D0, P0 = BODY(a)
        FREE[i] = (D0[b].copy(), P0[b].copy())
    if FREE[i] is None:
        return
    D0, P0 = FREE[i]
    t = (f - a) / DUR
    q = D0.to_quaternion().slerp(lie(i).to_quaternion(), smooth(min(1, t * 1.02)) if t < 1 else 1)
    R = q.to_matrix()
    out = Vector((math.sin(PHI[i]), -math.cos(PHI[i]), 0))
    p = P0 + out * (30 * (1 - (1 - min(1, t)) ** 2))
    end = -low(i, lie(i), Vector()) + .4
    p.z = P0.z + (end - P0.z) * min(1, t) ** 2
    if 1 < t < 1.35:                                            # 小さくはねる
        p.z = end + 4.5 * math.sin(math.pi * (t - 1) / .35)
    p.z = max(p.z, .4 - low(i, R, Vector()))
    D[b], P[b] = R, p
    D[f"plate_tip_{i + 1}"] = R.copy()


CORE_V = CO[has("core", "crown") & ~mist]


def land(rot):
    """芯が床に付くときの、体の高さ"""
    R = RZ(rot[2]) @ RX(rot[0]) @ RY(rot[1])
    return -float(((CORE_V - A(HEAD["pelvis"])) @ A(R).T)[:, 2].min()) - HEAD["pelvis"].z + .5


G1, G2 = (34, 62, -20), (34, 70, -20)
CRUM = keys((0, REST_),
            (5, dict(off=(0, 2, 5), rot=(-6, 3, 0), th=44, curl=-8, twist=6, spread=22)),
            (12, dict(off=(0, 1, 3), rot=(2, -4, 0), th=29, curl=3, twist=-3)),
            (30, dict(off=(2, 2, -14), rot=(10, -12, -8), th=34, curl=2, spread=12, arc=0, pull=.3)),
            (50, dict(off=(3, 2, -40), rot=(6, 16, -14), th=38, curl=0, spread=14)),
            (60, dict(off=(2, 1, -92), rot=(14, 24, -16), th=38, spread=40, arc=20, pull=.1)),
            (72, dict(off=(1, 0, land(G1)), rot=G1, spread=70, arc=20)),                      # 芯が落ちる
            (76, dict(off=(1, 0, land(G1) + 4), rot=(34, 66, -20))), (80, dict(off=(1, 0, land(G2)), rot=G2)), (CR_N, dict(off=(1, 0, land(G2)), rot=G2)))


def BODY(f):
    D = {}
    o, r = CRUM["off"](f), CRUM["rot"](f)
    D["pelvis"] = RZ(r[2]) @ RX(r[0]) @ RY(r[1])
    D["crown"] = D["pelvis"] @ RZ(float(CRUM["twist"](f)[0]))
    P = {"pelvis": HEAD["pelvis"] + Vector(o)}
    P["crown"] = P["pelvis"] + D["pelvis"] @ (HEAD["crown"] - HEAD["pelvis"])
    for i in range(NP):
        b = f"plate_{i + 1}"
        g = f - .8 * ((i * 4) % NP) / NP
        D[b] = D["crown"] @ Matrix.Rotation(math.radians(CRUM["th"](g)[i] - BIND), 3, Vector((-math.cos(PHI[i]), -math.sin(PHI[i]), 0)))
        P[b] = P["crown"] + D["crown"] @ (HEAD[b] - HEAD["crown"])
    return D, P


solve("Crumble", CR_N, CRUM, start=("Float", 0), wave=lambda f: (8 * (1 - smooth((f - 40) / 30)), 1 / 40), stiff=.8, late=.8, drag=.0012, plates=falling, film=lambda f: 1 - smooth((f - 1) / 10))

# Stand は、漂う動きの始まりの姿
write("Stand", [ROWS["Float"][0][0]] * 2, False)
ROWS["Stand"] = ([ROWS["Float"][0][0]] * 2, FLOAT, False, lambda f: 0.0)

# ---------------------------------------------------------------- 確かめる
W = np.zeros((len(CO), len(ORDER)), np.float32)
for v in ob.data.vertices:
    for g in v.groups:
        W[v.index, ORDER.index(ob.vertex_groups[g.group].name)] = g.weight


def skin(D, P):
    return sum(W[:, i:i + 1] * ((CO - A(HEAD[b])) @ A(D[b]).T + A(P[b])) for i, b in enumerate(ORDER))


SIZES = {}
for n, (rows, C, loop, X) in ROWS.items():
    lo, wide = [], []
    for D, P in rows:
        s = skin(D, P)
        lo.append(s[~mist, 2].min())
        q = s[~mist]
        wide.append(max(np.ptp(q[:, 0]), np.ptp(q[:, 1])))
    jump = max((math.degrees((a[0][b].transposed() @ c[0][b]).to_quaternion().angle), f, b) for f, (a, c) in enumerate(zip(rows, rows[1:])) for b in ORDER)
    seam = max((rows[0][1][b] - rows[-1][1][b]).length for b in ORDER) if loop else None
    SIZES[n] = (round(float(min(wide))), round(float(max(wide))))
    print("CHECK", n, "low", round(float(min(lo)), 1), "at", int(np.argmin(lo)), "width", SIZES[n], "max deg/frame", (round(jump[0]), jump[1], jump[2]), "seam", seam)
gap = lambda n, a, b: round(max((ROWS[n][0][a][1][x] - ROWS[n][0][b][1][x]).length for x in ORDER), 2)
print("HOLD seam cm: Close", gap("Close", CL["hold_start"], CL["hold_end"]), "Miss", gap("Miss", MI["hold_start"], MI["hold_end"]))
link = lambda a, i, b, j: round(max((ROWS[a][0][i][1][x] - ROWS[b][0][j][1][x]).length for x in ORDER), 2)
print("LINK cm:", {"Close0-Float0": link("Close", 0, "Float", 0), "Lash0-CloseEnd": link("Lash", 0, "Close", CL_N), "LashEnd-Float0": link("Lash", LA_N, "Float", 0),
                   "Miss0-Lash16": link("Miss", 0, "Lash", 16), "MissEnd-Float0": link("Miss", MI_N, "Float", 0), "HitEnd-Float0": link("Hit", HI_N, "Float", 0)})
tips = [[P[c[-1]] + D[c[-1]] @ (TIP[c[-1]] - HEAD[c[-1]]) for _, c, _ in CHAINS if len(c) == 6] for D, P in ROWS["Lash"][0]]
REACH = [{"frame": f, "forward_cm": round(-min(p.y for p in tips[f])), "side_cm": [round(min(p.x for p in tips[f])), round(max(p.x for p in tips[f]))], "height_cm": [round(min(p.z for p in tips[f])), round(max(p.z for p in tips[f]))]}
         for f in range(LA["hit_start"], LA["hit_end"] + 1)]
print("REACH", REACH)


# ---------------------------------------------------------------- 書き出し
def events():
    ids = lambda i: [f"plate_{i}", f"plate_tip_{i}"]
    order = [{"frame": 1, "part": "film", "part_id": 13, "bones": [f"film_{i + 1}" for i in range(NP)], "note": "骨の大きさで、11 コマ目までに縮んで消える"}]
    order += [{"frame": a + DUR + 5, "part": f"plate_{i}", "part_id": i, "detach": a, "land": a + DUR, "bones": ids(i)} for i, a in FALL.items()]
    order += [{"frame": 40, "part": "tentacles", "part_id": 12, "bones": [b for _, c, _ in CHAINS for b in c]}, {"frame": 82, "part": "core", "part_id": 0, "land": 72, "bones": ["core", "crown"]}]
    base = lambda n, N, loop=False, **k: {"frames": N, "loop": loop, "width_cm": SIZES[n], **k}
    return {
        "fps": FPS, "note": "frame は 0 始まり。root は床の上で動かないので、Move は travel_cm（コマごとの、進んだ長さ）か speed_cm_s で前へ進める。part_id は UV「Part」の U = (part_id + 0.5) / 16",
        "flow": {"攻撃する": "Close → Lash", "攻撃を外す": f"Close → Lash の {LA['hit_end'] + 1} コマ目 → Miss", "声かけで止める": "Close の間に止めたら、Hit か Float へ混ぜて戻す", "倒れる": "Crumble の最後の姿で止める"},
        "Stand": base("Stand", 1),
        "Float": base("Float", FL_N, True, events={"widest": 38, "narrowest": 80}, note="何体か出すときは、始まりを 40 コマずつずらす"),
        "Move": base("Move", MV_N, True, speed_cm_s=MV_CMS, cm_per_loop=round(way(MV_N - 1e-6), 1), travel_cm=[round(way(f), 1) for f in range(MV_N)] + [round(MV_CMS * MV_N / FPS, 1)], events={"squeeze": 17}),
        "Close": base("Close", CL_N, events=CL, call={"start": CL["snap_shut"], "end": CL["hold_end"], "what": "ここで「あぶない」と声をかける。止めるなら、この間"},
                      hold={"start": CL["hold_start"], "end": CL["hold_end"], "what": "この区間は、くり返して長く見せてよい"}),
        "Lash": base("Lash", LA_N, starts_from={"action": "Close", "frame": CL_N}, events=LA, hit=REACH, sweep="左から右へ、体の前を横に払う"),
        "Miss": base("Miss", MI_N, starts_from={"action": "Lash", "frame": LA["hit_end"] + 1}, events=MI, weak={"start": MI["weak_start"], "end": MI["weak_end"], "bone": "core"},
                     hold={"start": MI["hold_start"], "end": MI["hold_end"], "what": "この区間は、くり返して長く見せてよい"}),
        "Hit": base("Hit", HI_N, events={"impact": 0, "farthest": 7}),
        "Crumble": base("Crumble", CR_N, hold_last_frame=True, events={"first_plate": 12, "core_ground": 72, "still": 84}, order=sorted(order, key=lambda e: e["frame"])),
    }


for a in list(bpy.data.actions):
    if a.name.startswith("Test"):
        bpy.data.actions.remove(a)
rig.animation_data.action = bpy.data.actions["Float"]
sc.frame_start, sc.frame_end = 0, FL_N
sc.frame_set(0)
bpy.ops.object.select_all(action="SELECT")
os.makedirs(DEST, exist_ok=True)
tmp = os.path.join(DEST, "_new.fbx")
bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"}, axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False, bake_anim=True, bake_anim_use_all_actions=True,
                         bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
with open(tmp, "rb") as f:                                    # 元の .blend の絶対パスを、同じ長さの名前に置きかえる
    data = f.read()
here = bpy.data.filepath.encode()
with open(tmp, "wb") as f:
    f.write(data.replace(here, b"kurage.blend".ljust(len(here))) if here else data)
os.replace(tmp, os.path.join(DEST, "kurage.fbx"))
with open(os.path.join(DEST, "anim_kurage_events.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(events(), f, ensure_ascii=False, indent=1)
for area in (a for s in bpy.data.screens for a in s.areas):             # ファイルを開く欄に残る個人のフォルダー名を消す
    for space in area.spaces:
        if space.type == "FILE_BROWSER" and space.params:
            space.params.directory = b"/" * 300
            space.params.directory = b"//"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "kurage_anim.blend"), copy=True)
print("DONE")
