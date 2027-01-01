"""灰の猟犬（1章でくり返し戦う敵）のモデルと骨を最初から作り直す。

  blender --background --factory-startup --python build_ryoken.py [-- 出力先]

出力: ryoken.blend と ryoken.fbx（このファイルと同じフォルダ）
組むときの座標は (前, 左, 上) の cm、足元が原点。最後に回して、Blender では -Y を向く（UE では +Y。左は +X。龍と同じ）。

作り方は岩牙の大猪（../ooinoshishi/build_ooinoshishi.py）と同じ:
  1. 胴、首、頭、脚は、角ばった塊をつないだ距離関数から一つながりの体を作り、筋肉の流れに沿った平らな面にまとめる
  2. あばら、肩のとがり、足の指は、平面で切り出した石の板
  3. ひびは面の境目を彫った溝。右の前足だけが深く割れて、灰になって崩れている
     右の前足の太い割れ目は、肩から足の甲まで面に沿わせた黒い帯で、ふちをめくれ上がらせて溝に見せている（fissure）
顔のまん中に丸い黒い穴。目も口もない、何もない面に空いている。あばらのすき間からも、体の中の暗がりが見える。

頂点カラー "Col"（マスク。色ではない。大猪と同じ約束）:
  R = 面ごとの乱数 0〜0.9。面取り（欠けて明るい縁）だけは 1
  G = 灰に乾いた度合い、B = ひび（溝の底ほど 1）と、体の中の暗がり、A = 1
UV は箱投影で、100cm で 1 周。
"""
import heapq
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
SEED = 5
rng = np.random.default_rng(SEED)
T0 = time.time()


def clock(s):
    print(f"[{time.time() - T0:6.1f}s] {s}", flush=True)


V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)
MATS = ["M_Hound_Ash", "M_Hound_Hole", "M_Hound_Crack"]
ASH, HOLE, CRACK = range(3)
ROCK = BODY = FRACTURE = ASH

# ---------------------------------------------------------------- 骨
BONES = {}  # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(names, pts, parent):
    for i, n in enumerate(names):
        bone(n, pts[i], pts[i + 1], parent if i == 0 else names[i - 1])


# 頭の座標 (前, 左, 上) から全体の座標へ。頭は前へうつむく
HO, HA = V(67, 0, 73), math.radians(16)
HF, HU = V(math.cos(HA), 0, -math.sin(HA)), V(math.sin(HA), 0, math.cos(HA))
H3 = lambda s, y, t: HO + HF * s + V(0, y, 0) + HU * t
HOLE_R, FACE = 10.0, 29.0                                    # 穴の半径と、後頭部から顔の先まで
HOLE_S = H3(28, 0, 2.6)                                     # 穴の中心。顔の面のまん中。口に見えないよう、下に寄せない
HOLE_D = norm(HF - HU * math.tan(math.radians(5)))          # 穴は少し下を向く

bone("root", (0, 0, 0), (15, 0, 0), None)
chain(["pelvis", "spine_01", "spine_02", "spine_03"], [(-42, 0, 83), (-27, 0, 86), (-10, 0, 87), (8, 0, 88), (26, 0, 88)], "root")
NECK = [V(26, 0, 88), V(42, 0, 88), V(56, 0, 82), HO]
chain(["neck_01", "neck_02", "neck_03"], NECK, "spine_03")
bone("head", HO, H3(FACE, 0, 0), "neck_03")
bone("hole", HOLE_S - HOLE_D * 7, HOLE_S + HOLE_D * 6, "head")    # 穴のふち。ふくらませる、灰を出す所
TAIL = [V(-58, 0, 80), V(-71, 0, 65), V(-83, 0, 50), V(-97, 0, 41), V(-111, 0, 42), V(-120, 0, 53)]
chain([f"tail_0{i+1}" for i in range(5)], TAIL, "pelvis")
SHO, ELB, WRI, BAL = V(38, 11, 72), V(19, 13, 52), V(27, 13.5, 20), V(33, 13.5, 5)
HIP, KNE, HOC, BAH = V(-44, 8.5, 80), V(-29, 13, 55), V(-61, 12.5, 30), V(-54, 12.5, 5)
SW = lambda p, m: V(p[0], p[1] * m, p[2])
for s, m in (("l", 1), ("r", -1)):
    q = lambda p: tuple(SW(V(*p), m))
    bone(f"clavicle_{s}", q((17, 7, 98)), q(SHO), "spine_03")
    bone(f"upperarm_{s}", q(SHO), q(ELB), f"clavicle_{s}")
    bone(f"lowerarm_{s}", q(ELB), q(WRI), f"upperarm_{s}")
    bone(f"hand_{s}", q(WRI), q(BAL), f"lowerarm_{s}")
    bone(f"fingers_{s}", q(BAL), q(BAL + V(13, 0, -3)), f"hand_{s}")
    bone(f"thigh_{s}", q(HIP), q(KNE), "pelvis")
    bone(f"calf_{s}", q(KNE), q(HOC), f"thigh_{s}")
    bone(f"foot_{s}", q(HOC), q(BAH), f"calf_{s}")
    bone(f"toes_{s}", q(BAH), q(BAH + V(13, 0, -3)), f"foot_{s}")

# ---------------------------------------------------------------- 体の形
PRIMS = []  # (骨, 平面の組, つなぎの太さ)。左だけ置き、y は絶対値で見る


def slab(b, a, c, mid, ru, rv, ea=.5, ec=.5, sides=6, up=(0, 0, 1), k=1.6):
    """角ばった筋肉。a から c へ、断面が角柱の紡錘。mid: いちばん太い所、rv: up の向きの半径、ru: それと直交する半径"""
    a, c = V(*a), V(*c)
    t = norm(c - a)
    u = norm(np.cross(np.array(up, float), t))
    w = np.cross(t, u)
    ring = lambda f, r: [a + (c - a) * f + (u * math.cos(q) * ru + w * math.sin(q) * rv) * r for q in [math.pi / 2 + 2 * math.pi * i / sides for i in range(sides)]]
    R = [ring(0, ea)] + ([ring(mid, 1)] if 0 < mid < 1 else []) + [ring(1, ec)]
    N, D = [-t, t], [-t @ a, t @ c]
    for p, q in zip(R, R[1:]):
        for i in range(sides):
            n = norm(np.cross(p[(i + 1) % sides] - p[i], q[i] - p[i]))
            n = n if n @ (p[i] - a - t * ((p[i] - a) @ t)) > 0 else -n
            N.append(n)
            D.append(n @ p[i])
    PRIMS.append((b, (np.array(N), np.array(D)), k))


FW = (1, 0, 0)
# 胴。あばらの内側は細い芯だけにして、板のすき間に暗がりを残す
slab("spine_02", (-14, 0, 77), (40, 0, 71), .6, 7.5, 14, .5, .8, 8, k=0)                      # 暗い芯
slab("spine_03", (22, 0, 70), (51, 0, 75), .40, 11, 17, .70, .42, 8, k=3)                     # 前へ張る胸
slab("spine_02", (-44, 0, 84), (38, 0, 89), .6, 4.6, 5.2, .9, .9, 6, k=2)                     # 背骨
slab("spine_02", (46, 0, 60), (4, 0, 64), .3, 4.0, 3.6, .6, .5, 6, k=2)                     # 胸骨
slab("spine_01", (-4, 0, 79), (-42, 0, 80), .5, 6.4, 7.2, 1.05, 1.1, 8, k=3)                  # 絞りきった腰
slab("pelvis", (-28, 0, 82), (-63, 0, 76), .40, 9.5, 10.5, .62, .36, 8, k=3)
NR = [(7.4, 10.6), (5.6, 7.8), (5.8, 7.0), (6.8, 8.0)]
for i in range(3):                                                                           # 首。頭へ向けて細い
    a, b = NECK[i], NECK[i + 1]
    slab(f"neck_0{i+1}", a - (b - a) * .08 - V(0, 0, (3, 1, 0)[i]), b + (b - a) * .10, 0, *NR[i], 1, NR[i + 1][1] / NR[i][1], 8, k=3)
slab("neck_02", (30, 0, 76), (58, 0, 75), .4, 4.6, 5.0, .9, .7, 6, k=3)                          # のど。首と一つながりにして、反らしても離れない
slab("neck_01", (26, 8.5, 80), (50, 5.0, 79), .35, 2.6, 4.0, .6, .8, 5, k=2)                     # のどの横の筋。首に沿わせ、2本に分けて曲がるようにする
slab("neck_03", (46, 5.0, 81), H3(-1, 7.5, -3), .5, 2.6, 3.6, .7, .5, 5, k=2)
slab("neck_01", (22, 4, 98), (52, 3.4, 91), .3, 2.6, 3.4, .5, .8, 5, k=1.5)                      # うなじの筋。頭の後ろへ流れこむ
slab("neck_03", (47, 3.4, 92), H3(-5, 5, 5), .5, 2.6, 3.2, .7, .6, 5, k=1.5)
# 前足: 薄く長い肩甲骨、後ろへ張るひじ、長い前腕、締まった手首
slab("clavicle_l", (13, 7, 102), (40, 12, 65), .46, 3.9, 9.0, .42, .62, 6, FW, k=1.5)
slab("upperarm_l", (39, 11.5, 76), (18, 13, 49), .34, 5.4, 9.0, .5, .50, 6, FW, k=1.5)
slab("lowerarm_l", (18, 13, 58), WRI, .20, 4.8, 7.4, .62, .40, 6, FW, k=1.2)
slab("lowerarm_l", (24, 15.5, 54), (27, 15, 28), .3, 2.0, 2.8, .4, .4, 5, FW, k=.8)               # 前腕の外の筋
slab("upperarm_l", (19, 11, 78), (17, 13.5, 51), .4, 3.4, 4.6, .3, .6, 5, FW, k=.8)               # 上腕の裏
slab("lowerarm_l", (18, 13, 58), WRI, .20, 3.9, 5.4, .70, .52, 7, FW, k=1)                       # 前腕の骨
slab("lowerarm_l", (22, 15.5, 57), (27.5, 15, 29), .28, 2.6, 3.6, .45, .30, 6, FW, k=.5)          # 前の外の筋
slab("lowerarm_l", (22.5, 11, 54), (28, 12, 31), .30, 2.2, 3.0, .45, .35, 5, FW, k=.5)            # 前の内の筋
slab("lowerarm_l", (14.5, 13.5, 53), (22, 13.5, 24), .18, 2.4, 3.4, .75, .30, 6, FW, k=.4)        # 裏の筋。ひじから手首の後ろへ細く
slab("hand_l", (22.5, 13.5, 26), (23.5, 13.5, 18), .4, 2.6, 2.6, .6, .4, 5, FW, k=.6)            # 手首の後ろの出っ張り
slab("hand_l", (26, 13.5, 25), (29, 13.5, 15), .35, 4.5, 4.0, .70, .72, 7, FW, k=1)             # 手首の骨
slab("hand_l", (28, 11.6, 19), (36, 10.4, 3.5), .8, 2.9, 3.9, .55, 1, 6, FW, k=.6)               # 甲。2本のすじに分かれて指へ開く
slab("hand_l", (28, 15.4, 19), (36, 16.6, 3.5), .8, 2.9, 3.9, .55, 1, 6, FW, k=.6)
# 後ろ足: 平たく大きなもも、とがったひざ、高いかかと
slab("thigh_l", (-44, 7, 89), (-29, 12.5, 52), .36, 5.6, 11.5, .46, .40, 6, FW, k=1.5)
slab("thigh_l", (-57, 7, 78), (-35, 12.5, 56), .36, 4.2, 6, .3, .5, 6, FW, k=1.5)
slab("calf_l", (-27, 13, 61), HOC, .22, 3.9, 6.4, .62, .40, 7, FW, k=1)
slab("calf_l", (-36, 15, 59), (-56, 14.2, 35), .28, 2.5, 3.6, .45, .30, 6, FW, k=.5)              # ふくらはぎの外の筋
slab("calf_l", (-38, 12.8, 57), (-64, 12.5, 33), .35, 2.0, 4.0, .7, .5, 6, FW, k=1)             # かかとへ張るすじ
slab("foot_l", (-65.5, 12.5, 37), (-61, 12.5, 24), .25, 3.2, 3.6, .55, .45, 6, FW, k=.6)          # かかとの骨
slab("foot_l", (-62, 12.5, 32), (-57, 12.5, 12), .15, 3.3, 3.0, 1, .85, 7, FW, k=.8)
slab("foot_l", (-63.5, 12.5, 30), (-58.5, 12.5, 8), .3, 1.5, 2.2, .6, .6, 5, FW, k=.3)            # 裏のすじ
slab("foot_l", (-59, 10.7, 20), (-51, 9.6, 3.5), .8, 2.7, 3.7, .55, 1, 6, FW, k=.6)               # 甲
slab("foot_l", (-59, 14.3, 20), (-51, 15.4, 3.5), .8, 2.7, 3.7, .55, 1, 6, FW, k=.6)
slab("thigh_l", (-32, 10, 84), (-25, 13.5, 54), .5, 3.0, 4.0, .3, .6, 5, FW, k=.8)                # ももの前の筋
slab("calf_l", (-25, 13, 60), (-27, 13, 51), .5, 3.4, 3.6, .6, .5, 6, FW, k=.8)                   # ひざの皿
# 尾のつけ根
for i, r in enumerate((4.4, 3.3, 2.6)):
    a, b = TAIL[i], TAIL[i + 1]
    slab(f"tail_0{i+1}", a - (b - a) * (.3 if i == 0 else .06), b + (b - a) * .06, 0, r, r, 1, (.76, .80, .8)[i], 6, k=1.5 if i == 0 else .6)
# 頭。前後に長い犬の頭蓋。首の太さから始まり、ほおでいちばん張って、顔の面へ少し締まる
# 後頭部が丸くふくらんだ卵形。顔へ向かって回りこみながらすぼまり、額は穴の上へかぶさる。下はあごの先へ細くなる


def egg(b, s, y, t, rs, ry, rt, k, tilt, seed):
    """卵形の塊を、接する平面で削り出した石（頭の座標）。面は前後に長い。tilt: 前が下がる角度"""
    rg = np.random.default_rng(seed)
    c, n_ = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    A = np.stack([(HF * c - HU * n_), V(0, 1, 0), (HU * c + HF * n_)])
    R, C, N_, D_ = V(rs, ry, rt), H3(s, y, t), [], []
    for la, m, o in ((-62, 5, .5), (-20, 7, 0), (22, 8, .5), (50, 7, 0), (76, 4, .5)):           # 後ろから前へ
        for i in range(m):
            e, a = math.radians(la + rg.uniform(-7, 7)), 2 * math.pi * (i + o + rg.uniform(-.16, .16)) / m
            u = V(math.sin(e), math.cos(e) * math.sin(a), math.cos(e) * math.cos(a))
            n = norm((u / R) @ A)
            N_.append(n)
            D_.append(n @ (C + (u * R) @ A) - .25)
    PRIMS.append((b, (np.array(N_), np.array(D_)), k))


egg("head", 8.5, 0, 4.0, 20.5, 14.6, 14.8, 4, 5, 3)                                               # 頭の鉢
egg("head", 13.0, 0, -4.0, 15.5, 11.8, 10.8, 3, 12, 4)                                            # 顔の下半分。あごへ細くなる
slab("head", H3(18, 0, 1.6), H3(27.5, 0, 2.2), 0, 13.2, 13.6, 1, .78, 11, HU, k=3)                 # 穴のまわりの、何もない顔の面
slab("head", H3(-17, 0, 11), H3(12, 0, 16), .36, 3.8, 5.0, .45, .4, 6, HU, k=1.2)              # 後頭部から頭の上へ走る骨の張り
slab("head", H3(-1, 11, -1), H3(17, 11.5, -4), .42, 3.0, 2.8, .5, .3, 6, HU, k=2)                # ほおの張り。後ろ寄りだけ
slab("head", H3(0, 8, -8), H3(19, 3, -11), .24, 3.4, 4.0, .6, .4, 6, HU, k=2)                 # あごの骨。後ろの角が張る

HU1 = V(0, 1, 0)
HU2 = np.cross(HOLE_D, HU1)


def sd(a, P):
    N, D = a
    out = np.full(P.shape[:-1], -1e9)
    for n, d in zip(N, D):
        out = np.maximum(out, P @ n - d)
    return out


def base(P):
    """穴を開ける前の体。左右が同じにならないよう、少しゆがめる"""
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    k = np.clip((z - 8) / 25, 0, 1) * 1.0
    Q = np.stack([x + k * np.sin(y / 11 + z / 17), np.abs(y + k * np.sin(x / 15 + z / 14 + 1)), z + k * np.sin(x / 13 + y / 11 + 2)], -1)
    out = None
    for _, a, k in PRIMS:
        d = sd(a, Q)
        if out is None:
            out = d
        elif k <= 0:
            out = np.minimum(out, d)
        else:
            h = np.clip(k - np.abs(out - d), 0, None) / k
            out = np.minimum(out, d) - h * h * k * .25
    return out


def rod(P, o, d, r, depth):
    """o から d の向きに開いた円柱のくりぬき"""
    q = P - o
    s = q @ d
    return np.maximum(np.linalg.norm(q - s[..., None] * d, axis=-1) - r, -depth - s)


# 右の前足の、灰になって欠けた所 (中心, 半径)
BITES = [((31, -17.5, 41), 3.6), ((20, -17.0, 32), 3.0), ((33, -10.0, 27), 2.6), ((24, -18.5, 60), 3.4)]


def f_body(P):
    out = np.maximum(base(P), 1.2 - P[..., 2])
    out = np.maximum(out, -rod(P, HOLE_S, HOLE_D, HOLE_R + .9, 13.5))
    for c, r in BITES:
        out = np.maximum(out, r - np.abs(P - V(*c)) @ V(.62, .62, .48))
    return out


def ray(o, d, f=base):
    """外から体の表面までの点"""
    o, d = V(*o), norm(V(*d))
    t = 0
    for _ in range(160):
        s = float(f((o + d * t)[None])[0])
        t += s * .7
        if s < .03 or t > 400:
            break
    return o + d * t


RIB = lambda p: -13 < p[0] < 31 and 65 < p[2] < 84                 # 板のすき間から見える、体の中

# 面の流れ。面はこの線に沿って長くなる
FLOW = [
    [(12, 8, 100), (38, 15, 70), (20, 17, 52), WRI, BAL],
    [(-45, 10, 92), (-30, 16, 54), HOC, BAH],
    [(-60, 9, 82), (-38, 15, 56)],
    [(-60, 0, 86), (-20, 0, 92), (26, 0, 96), (50, 0, 92), HO],
    [(0, 6, 80), (-40, 8, 80)],
    [(30, 9, 80), (54, 7, 78), H3(0, 6, 0)],
    [(50, 4, 78), (42, 6, 56), (0, 5, 58)],
    [(48, 4, 90), H3(0, 6, 14), H3(20, 7, 14), H3(FACE, 5, 6)], [(48, 6, 80), H3(0, 13, 0), H3(24, 11, -4)], [(50, 3, 76), H3(-2, 8, -9), H3(24, 3, -15)], [H3(-12, 0, 11), H3(8, 0, 19), H3(26, 0, 12)],
    TAIL[:4],
]
FLOW += [[V(*p) * V(1, -1, 1) for p in l] for l in FLOW]


def facet_size(C):
    """場所ごとの面の大きさ（cm）"""
    s = np.full(len(C), 8.6)
    A = C * V(1, 0, 1) + np.abs(C) * V(0, 1, 0)

    def spot(c, r, v):
        w = np.exp(-(((A - V(*c)) / r) ** 2).sum(1))
        s[:] = s * (1 - w) + v * w
    spot((28, 14, 86), (16, 14, 18), 9)        # 肩甲骨
    spot((-44, 12, 76), (16, 14, 18), 9)     # もも
    for c, r, v in ((ELB, 11, 5.8), (WRI, 13, 4.9), (BAL, 9, 4.8), (KNE, 11, 5.8), (HOC, 13, 5.0), (BAH, 9, 4.8)):
        spot(c, r, v)
    q = A - HO
    hs = q @ HF
    s = np.where((hs > -4) & (C[:, 0] > 60), np.minimum(s, np.interp(hs, [-4, 10, 24, 29], [7, 8.0, 6.4, 4.8])), s)
    s = np.where((C[:, 1] < -6) & (C[:, 0] > 8) & (C[:, 2] < 66), np.minimum(s, np.where(C[:, 2] < 48, 4.3, 5.0)), s)      # 割れた右の前足は細かく
    s = np.where((C[:, 0] > -12) & (C[:, 0] < 26) & (C[:, 2] > 58) & (C[:, 2] < 82) & (A[:, 1] < 9), 15, s)      # あばらの陰は粗く
    return np.where(C[:, 0] < -72, 5.4, s)


AXIS = None                                            # 三角形ごとの、体の流れの向き
LONG = .22
TRI = None


def seg_dist(P, a, b):
    d = b - a
    t = np.clip((P - a) @ d / (d @ d), 0, 1)
    return np.linalg.norm(P - a - t[:, None] * d, axis=1)


def neighbors(T):
    """三角形ごとの、3辺の隣"""
    em = {}
    nb = -np.ones((len(T), 3), int)
    for t, tri in enumerate(T.tolist()):
        for e in range(3):
            a, b = tri[e], tri[(e + 1) % 3]
            if em.get((b, a)):
                o, oe = em[(b, a)].pop()
                nb[t, e], nb[o, oe] = o, t
            else:
                em.setdefault((a, b), []).append((t, e))
    return nb


def biggest(verts, T):
    """本体から切れた小さなかけらを捨てる"""
    nb = neighbors(T).tolist()
    seen, best = [False] * len(nb), []
    for t0 in range(len(nb)):
        if seen[t0]:
            continue
        seen[t0] = True
        comp = [t0]
        for t in comp:
            for o in nb[t]:
                if o >= 0 and not seen[o]:
                    seen[o] = True
                    comp.append(o)
        if len(comp) > len(best):
            best = comp
    T = T[sorted(best)]
    used, inv = np.unique(T, return_inverse=True)
    return verts[used], inv.reshape(-1, 3)


def smooth_values(X, T, n, lam=.5):
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.concatenate([E, E[:, ::-1]])
    deg = np.bincount(E[:, 0], minlength=len(X))[:, None]
    for _ in range(n):
        S = np.stack([np.bincount(E[:, 0], X[E[:, 1], c], len(X)) for c in range(X.shape[1])], 1)
        X = X * (1 - lam) + lam * S / deg
    return X


def surface(f, lo, hi, h):
    """naive surface nets。三角形の網を返す。"""
    ax = [np.arange(lo[i], hi[i] + h, h) for i in range(3)]
    P = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    F = np.empty(P.shape[:3])
    B = 10                                      # 表面から遠い塊は中心の値だけで済ませる
    blocks = [(i, j, k) for i in range(0, F.shape[0], B) for j in range(0, F.shape[1], B) for k in range(0, F.shape[2], B)]
    mid = f(np.array([np.array(lo) + (np.array(b) + B / 2) * h for b in blocks]))
    for (i, j, k), d in zip(blocks, mid):
        q = np.s_[i:i + B, j:j + B, k:k + B]
        F[q] = d if abs(d) > B * h * 1.9 else f(P[q])
    S = F < 0
    sh = [n - 1 for n in F.shape]
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    sl = lambda A, c: A[c[0]:c[0] + sh[0], c[1]:c[1] + sh[1], c[2]:c[2] + sh[2]]
    cnt = sum(sl(S, c).astype(int) for c in corners)
    act = (cnt > 0) & (cnt < 8)
    idx = -np.ones(sh, int)
    idx[act] = np.arange(act.sum())
    cell = np.argwhere(act)
    acc, n = np.zeros((len(cell), 3)), np.zeros(len(cell))
    for a in corners:
        for d in range(3):
            if a[d]:
                continue
            b = list(a)
            b[d] = 1
            fa = F[tuple((cell + a).T)]
            fb = F[tuple((cell + b).T)]
            m = (fa < 0) != (fb < 0)
            t = np.where(m, fa / np.where(m, fa - fb, 1), 0)
            p = np.tile(np.array(a, float), (len(cell), 1))
            p[:, d] = t
            acc[m] += p[m]
            n[m] += 1
    verts = np.array(lo) + (cell + acc / n[:, None]) * h
    tris = []
    for d in range(3):
        u, w = (d + 1) % 3, (d + 2) % 3
        A = np.moveaxis(S, (d, u, w), (0, 1, 2))
        I = np.moveaxis(idx, (d, u, w), (0, 1, 2))
        e = A[:-1, 1:-1, 1:-1] != A[1:, 1:-1, 1:-1]
        i, j, k = np.nonzero(e)
        ins = A[:-1, 1:-1, 1:-1][e]
        q = np.stack([I[i, j, k], I[i, j + 1, k], I[i, j + 1, k + 1], I[i, j, k + 1]], 1)
        q[~ins] = q[~ins][:, ::-1]
        tris += [q[:, [0, 1, 2]], q[:, [0, 2, 3]]]
    return biggest(verts, np.concatenate(tris))


def flow_field(C, N):
    """FLOW の線の向きを、近いものほど強く混ぜる。前後の区別のない向きとして平均する"""
    M = np.zeros((len(C), 3, 3))
    for l in FLOW:
        l = [V(*p) for p in l]
        for a, b in zip(l, l[1:]):
            t = norm(b - a)
            w = np.linalg.norm(b - a) / (seg_dist(C, a, b) + 2) ** 4
            M += w[:, None, None] * np.outer(t, t)
    P = np.eye(3) - N[:, :, None] * N[:, None, :]
    return np.linalg.eigh(P @ M @ P)[1][:, :, 2]


def cluster(X, T, scale=1.0, iters=12):
    A, B, Cc = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    N = np.cross(B - A, Cc - A)
    area = np.linalg.norm(N, axis=1) / 2
    N /= 2 * area[:, None] + 1e-12
    C = (A + B + Cc) / 3
    S = facet_size(C) * scale
    Al = AXIS.tolist()
    nb = neighbors(T)
    seeds, sc = [], np.zeros((0, 3))
    for t in rng.permutation(len(T)):
        q = sc - C[t]
        if not len(sc) or ((q ** 2).sum(1) - (1 - LONG) * (q @ AXIS[t]) ** 2).min() > (S[t] * .66) ** 2:
            seeds.append(t)
            sc = np.vstack([sc, C[t]])
    print("facets seeded:", len(seeds))
    px, pc, ps = N[seeds].copy(), C[seeds].copy(), S[seeds].copy()
    nbl, Nl, Cl, Sl = nb.tolist(), N.tolist(), C.tolist(), S.tolist()
    for it in range(iters):
        lab = [-1] * len(T)
        heap = []

        px_, pc_, ps_ = px.tolist(), pc.tolist(), ps.tolist()

        def cost(t, r):
            a, b, c = Nl[t]
            x, y, z = px_[r]
            d, e, f = Cl[t]
            u, v, w = pc_[r]
            d, e, f = d - u, e - v, f - w
            i, j, k = Al[t]
            return (a - x) ** 2 + (b - y) ** 2 + (c - z) ** 2 + .16 * (d * d + e * e + f * f - (1 - LONG) * (d * i + e * j + f * k) ** 2) / (ps_[r] * Sl[t])
        for r, t in enumerate(seeds):
            heapq.heappush(heap, (-1.0, int(t), r))
        while heap:
            _, t, r = heapq.heappop(heap)
            if lab[t] >= 0:
                continue
            lab[t] = r
            for o in nbl[t]:
                if o >= 0 and lab[o] < 0:
                    heapq.heappush(heap, (cost(o, r), o, r))
        lab = np.array(lab)
        k = len(seeds)
        w = np.bincount(lab, area, k) + 1e-12
        px = np.stack([np.bincount(lab, area * N[:, i], k) for i in range(3)], 1)
        px /= np.linalg.norm(px, axis=1)[:, None] + 1e-12
        pc = np.stack([np.bincount(lab, area * C[:, i], k) for i in range(3)], 1) / w[:, None]
        if it < iters - 1:
            d = ((N - px[lab]) ** 2).sum(1) + .12 * ((C - pc[lab]) ** 2).sum(1) / S ** 2
            order = np.lexsort((d, lab))
            first = np.unique(lab[order], return_index=True)
            seeds = list(np.array(seeds))
            for r, i in zip(*first):
                seeds[r] = order[i]
    return lab, nb, N, C, area, S


def members(lab):
    o = {}
    for t, r in enumerate(lab):
        o.setdefault(r, []).append(t)
    return o


def region_loops(lab, nb, r, ts):
    """lab, nb は list。ts は面 r の三角形"""
    starts = [(t, e) for t in ts for e in range(3) if nb[t][e] < 0 or lab[nb[t][e]] != r]
    seen, loops = set(), []
    for s in starts:
        if s in seen:
            continue
        loop, cur = [], s
        while cur not in seen:
            seen.add(cur)
            t, e = cur
            loop.append((TRI[t][e], TRI[t][(e + 1) % 3]))
            e = (e + 1) % 3
            while nb[t][e] >= 0 and lab[nb[t][e]] == r:
                v = TRI[t][e]
                t = nb[t][e]
                e = TRI[t].index(v)
            cur = (t, e)
        loops.append(loop)
    return loops


def fix_regions(lab, nb, area, C, S):
    """小さすぎる面を隣へ合わせ、穴のあいた輪の面を分ける。"""
    nxt = lab.max() + 1
    for _ in range(8):
        changed = False
        a = np.bincount(lab, area, nxt)
        s = np.bincount(lab, S, nxt) / np.maximum(np.bincount(lab, minlength=nxt), 1)
        for r in np.nonzero((a > 0) & (a < .16 * s * s))[0]:
            ts = np.nonzero(lab == r)[0]
            o = nb[ts].ravel()
            o = lab[o[o >= 0]]
            o = o[o != r]
            if len(o):
                lab[ts] = np.bincount(o).argmax()
                changed = True
        ll, nl = lab.tolist(), nb.tolist()
        for r, ts in members(ll).items():
            if len(region_loops(ll, nl, r, ts)) > 1:
                ts = np.array(ts)
                q = C[ts] - C[ts].mean(0)
                u = np.linalg.svd(q, full_matrices=False)[2][0]
                side = q @ u > 0
                # 連結した部分ごとに番号を付け直す
                for sel in (ts[side], ts[~side]):
                    left = set(sel.tolist())
                    while left:
                        st = [left.pop()]
                        comp = list(st)
                        while st:
                            for o in nb[st.pop()]:
                                if o in left:
                                    left.discard(o)
                                    st.append(o)
                                    comp.append(o)
                        lab[comp] = nxt
                        nxt += 1
                changed = True
        if not changed:
            break
    return lab


def polygonize(X, T, scale=1.0, tol=.16):
    """一つながりの網を、平らな多角形の集まりにする。"""
    global TRI
    TRI = T.tolist()
    lab, nb, N, C, area, S = cluster(X, T, scale)
    clock("cluster")
    lab = fix_regions(lab, nb, area, C, S)
    clock("fix")
    loops = {}
    ll, nl = lab.tolist(), nb.tolist()
    for r, ts in members(ll).items():
        ls = region_loops(ll, nl, r, ts)
        loops[r] = [e[0] for e in max(ls, key=len)]
    bnd = {}
    for r, l in loops.items():
        for i, v in enumerate(l):
            bnd.setdefault(v, set()).update((l[i - 1], l[(i + 1) % len(l)]))
    keep = {v for v, o in bnd.items() if len(o) != 2}
    vs = {}
    for t, l in enumerate(lab.tolist()):
        for v in T[t].tolist():
            vs.setdefault(v, set()).add(l)
    keep |= {v for v in bnd if len(vs[v]) >= 3}
    pairs = {}

    def simplify(ch, size):
        a, b = X[ch[0]], X[ch[-1]]
        if len(ch) < 3:
            return
        q = X[ch[1:-1]] - a
        d = b - a
        L = np.linalg.norm(d)
        dist = np.linalg.norm(q - np.outer(q @ d / (L * L + 1e-9), d), axis=1) if L > .01 else np.linalg.norm(q, axis=1)
        i = int(dist.argmax()) + 1
        if dist[i - 1] > tol * size:
            keep.add(ch[i])
            simplify(ch[:i + 1], size)
            simplify(ch[i:], size)
    size_v = np.zeros(len(X))
    for i in range(3):
        size_v[T[:, i]] = S
    done = set()
    for r, l in loops.items():
        k = [i for i, v in enumerate(l) if v in keep]
        if len(k) < 2:
            for i in (0, len(l) // 3, 2 * len(l) // 3):
                keep.add(l[i])
            k = [i for i, v in enumerate(l) if v in keep]
        for a, b in zip(k, k[1:] + [k[0] + len(l)]):
            ch = [l[i % len(l)] for i in range(a, b + 1)]
            key = min(tuple(ch), tuple(ch[::-1]))
            if key in done:
                continue
            done.add(key)
            n0 = len(keep)
            simplify(list(key), size_v[key[len(key) // 2]])
            ends = tuple(sorted((key[0], key[-1])))
            if len(keep) == n0:
                if ends in pairs and len(key) > 2:
                    keep.add(key[len(key) // 2])
                pairs[ends] = 1
    polys = {r: [v for v in l if v in keep] for r, l in loops.items()}
    # 短い辺をつぶす
    for _ in range(6):
        v2f = {}
        for r, l in polys.items():
            for v in l:
                v2f.setdefault(v, set()).add(r)
        touched, n = set(), 0
        for r in list(polys):
            l = polys[r]
            for i in range(len(l)):
                a, b = l[i], l[(i + 1) % len(l)]
                if a in touched or b in touched or np.linalg.norm(X[a] - X[b]) > .24 * min(size_v[a], size_v[b]):
                    continue
                sh = v2f[a] & v2f[b]
                if len(sh) != 2 or any(len(polys[f]) <= 3 for f in sh):
                    continue
                for f in v2f[b]:
                    polys[f] = [x for x in ((a if x == b else x) for x in polys[f])]
                    polys[f] = [x for j, x in enumerate(polys[f]) if x != polys[f][j - 1]]
                for f in v2f[a] | v2f[b]:
                    touched.update(polys[f])
                touched.update((a, b))
                n += 1
                break
        if not n:
            break
    polys = {r: l for r, l in polys.items() if len(set(l)) >= 3}
    # 頂点を、まわりの平面の交わる所へ寄せる
    nr = lab.max() + 1
    w = np.bincount(lab, area, nr) + 1e-12
    PN = np.stack([np.bincount(lab, area * N[:, i], nr) for i in range(3)], 1)
    PN /= np.linalg.norm(PN, axis=1)[:, None] + 1e-12
    PC = np.stack([np.bincount(lab, area * C[:, i], nr) for i in range(3)], 1) / w[:, None]
    v2f = {}
    for r, l in polys.items():
        for v in l:
            v2f.setdefault(v, []).append(r)
    ids = {v: i for i, v in enumerate(v2f)}
    out = np.zeros((len(ids), 3))
    for v, fs in v2f.items():
        n = PN[fs]
        x0 = X[v]
        A = n.T @ n + .22 * np.eye(3)
        b = n.T @ ((n * (PC[fs] - x0)).sum(1))
        d = np.linalg.solve(A, b)
        L = np.linalg.norm(d)
        m = .4 * size_v[v]
        out[ids[v]] = x0 + d * min(1, m / (L + 1e-9))
    out[:, 2] = np.maximum(out[:, 2], .0)
    return out, [[ids[v] for v in l] for l in polys.values()], list(v2f), size_v[list(v2f)]


def newell(P):
    Q = np.roll(P, -1, 0)
    return norm(np.array([((P[:, 1] - Q[:, 1]) * (P[:, 2] + Q[:, 2])).sum(),
                          ((P[:, 2] - Q[:, 2]) * (P[:, 0] + Q[:, 0])).sum(),
                          ((P[:, 0] - Q[:, 0]) * (P[:, 1] + Q[:, 1])).sum()]))


def split_facets(X, polys, sizes):
    """反りの大きい面と、辺の多すぎる面だけを対角線で割る。残る反りがいちばん小さい対角線を選ぶ"""
    def bend(P):
        n = newell(P)
        return np.abs((P - P.mean(0)) @ n).max()
    out = []
    for l in polys:
        todo = [l]
        while todo:
            q = todo.pop()
            k = len(q)
            P = X[q]
            sz = sizes[q].mean()
            b0 = bend(P)
            if k < 4 or (k < 8 and b0 < .085 * sz):
                out.append(q)
                continue
            n = newell(P)
            best = None
            for i in range(k):
                for j in range(i + 2, k):
                    if i == 0 and j == k - 1:
                        continue
                    d = P[j] - P[i]
                    L = np.linalg.norm(d) + 1e-9
                    ok, mn = True, 9
                    for a, b, sgn in ((i, j, 1), (j, i, -1)):   # 両側に面が残る対角線だけ
                        ids = [(a + x) % k for x in range(1, (b - a) % k)]
                        h = [np.cross(d, P[x] - P[i]) @ n / L * -sgn for x in ids]
                        mn = min(mn, max(h) / L)
                        ok &= min(h) > .03 * L
                    if ok and mn > .08:
                        sc = max(bend(P[i:j + 1]), bend(np.vstack([P[j:], P[:i + 1]]))) - .25 * sz * min(mn, .3)
                        if best is None or sc < best[0]:
                            best = (sc, i, j)
            if best is None:
                out.append(q)
                continue
            _, i, j = best
            todo += [q[i:j + 1], q[j:] + q[:i + 1]]
    return out


class Out:
    def __init__(self):
        self.v, self.w, self.f, self.m, self.n, self.c, self.sm = [], [], [], [], [], [], []

    def vert(self, p, w):
        self.v.append(tuple(p))
        self.w.append(w)
        return len(self.v) - 1

    def face(self, idx, mat, normal, cols, smooth=False):
        self.f.append(list(idx))
        self.m.append(mat)
        self.n.append(normal)
        self.c.append(cols)
        self.sm.append(smooth)


def spline(A, t):
    A = np.array(A, float)
    i = min(int(t), len(A) - 2)
    f = t - i
    a, b, c, d = A[max(i - 1, 0)], A[i], A[i + 1], A[min(i + 2, len(A) - 1)]
    return .5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)


def closed(X, polys):
    """向きが裏返っていたら直す"""
    vol = sum(X[l[0]] @ np.cross(X[l[i]], X[l[i + 1]]) for l in polys for i in range(1, len(l) - 1))
    return X, ([l[::-1] for l in polys] if vol < 0 else polys)


def frame_sweep(path, rings, sides, tip=None, up=(0, 0, 1), jit=.07, jag=0.0, smooth=0, phase=.5, cap=None, split=.8, lean=(0, 0, 0)):
    """道に沿って断面を並べた閉じた形。rings: [(ru, rv)]（u は up と道に直交する向き、v は up の側）。
    tip があれば先をとがらせる。cap は折れた断面のぎざぎざの高さ。"""
    if smooth:
        q = list(path) + ([tip] if tip is not None else [])
        rr = list(rings) + ([(0, 0)] if tip is not None else [])
        ts = np.linspace(0, len(q) - 1, smooth + (1 if tip is not None else 0))
        if tip is not None:
            ts = ts[:-1]
        path = [spline(q, t) for t in ts]
        rings = [np.maximum(spline(rr, t), .4) for t in ts]
    path = [V(*p) for p in path]
    X, polys = [], []
    n = len(path)
    for i, p in enumerate(path):
        t = norm(path[min(i + 1, n - 1)] - path[max(i - 1, 0)])
        u = norm(np.cross(np.array(up, float), t))
        w = np.cross(t, u)
        ru, rv = rings[i]
        for s in range(sides):
            a = 2 * math.pi * (s + phase) / sides
            j = 1 + rng.uniform(-jit, jit)
            q = p + u * math.cos(a) * ru * j + w * math.sin(a) * rv * j
            if cap and i == n - 1:                  # ふちが細かく欠けた断面
                q = q + t * cap * ((.55 if s % 3 == 0 else -.25) + rng.uniform(-.3, .3)) + t * ((q - p) @ V(*lean))
            elif 0 < i:
                q = q + t * rng.uniform(-jag, jag)
            X.append(q)
    for i in range(n - 1):
        for s in range(sides):
            a, b = i * sides + s, i * sides + (s + 1) % sides
            q = [a, b, b + sides, a + sides]
            if rng.random() < split:
                d = int(rng.random() < .5)
                polys += [[q[d], q[d + 1], q[d + 2]], [q[d], q[d + 2], q[(d + 3) % 4]]]
            else:
                polys.append(q)
    mats = [BODY] * len(polys)
    polys.append(list(range(sides))[::-1])
    mats.append(BODY)
    top = (n - 1) * sides
    if tip is not None:
        X.append(V(*tip))
        for s in range(sides):
            polys.append([top + s, top + (s + 1) % sides, len(X) - 1])
            mats.append(BODY)
    else:
        t = norm(path[-1] - path[-2])
        c0 = np.mean(X[top:top + sides], 0)
        inner = len(X)
        for s in range(sides):                       # 断面の内側の、くぼんだ輪
            X.append(c0 + (X[top + s] - c0) * rng.uniform(.62, .78) - t * rng.uniform(.8, 1.6) * (cap or 1))
        for s in range(sides):
            a, b = top + s, top + (s + 1) % sides
            c, d = inner + (s + 1) % sides, inner + s
            polys += [[a, b, c], [a, c, d]]
            mats += [FRACTURE] * 2
        X.append(c0 - t * 1.2 * (cap or 1))
        for s in range(sides):
            polys.append([inner + s, inner + (s + 1) % sides, len(X) - 1])
            mats.append(FRACTURE)
    return closed(np.array(X), polys) + (mats,)


def fans(X, polys, W, amin=150, p=.7, lift=.055):
    out = []
    for l in polys:
        P = X[l]
        n = newell(P)
        c = P.mean(0)
        ar = sum(np.linalg.norm(np.cross(P[i] - c, P[i - 1] - c)) for i in range(len(l))) / 2
        q = P - c
        d = np.linalg.svd(q, full_matrices=False)[2][0]
        L = (q @ d).max() - (q @ d).min()
        o = c + d * L * rng.uniform(.05, .16) * rng.choice([-1, 1])
        inside = min(np.cross(P[(i + 1) % len(l)] - P[i], o - P[i]) @ n / (np.linalg.norm(P[(i + 1) % len(l)] - P[i]) + 1e-9) for i in range(len(l)))
        if ar < amin or len(l) < 4 or inside < 2.5 or rng.random() > p:
            out.append(l)
            continue
        v = len(X)
        X = np.vstack([X, o + n * lift * math.sqrt(ar)])
        W.append(dict(W[l[int(np.argmin(np.linalg.norm(P - o, axis=1)))]]))
        ks = list(range(len(l)))
        for i in ks:
            out.append([l[i], l[(i + 1) % len(l)], v])
    return X, out, W

OUT = Out()


# ---------------------------------------------------------------- 灰。穴のふち、右の前足、尾の先ほど白く乾いている
def ash_at(p):
    g = 1.05 - max(0, np.linalg.norm(p - HOLE_S) - HOLE_R - 2) / 15
    if p[1] < -5 and p[0] > 8:
        g = max(g, 1.0 - max(0, p[2] - 30) / 55)
    return max(g, (-p[0] - 78) / 30, .22 + .25 * (p[2] > 96))


def look_at(P, mat=ASH):
    """面ごとの (R, G, 材質, B)"""
    c = P.mean(0)
    r = rng.random() * .9
    if mat != ASH:
        return r, 0.0, mat, 1.0
    return r, float(np.clip(ash_at(c) + rng.normal() * .13, 0, 1)), ASH, 0.0


def weak(p):
    """弱点の右の前足か"""
    return p[1] < -5 and p[0] > 8 and p[2] < 92


def chamfer(X, polys, W, width, mats=None, glow=None, look=None):
    """面を少し縮め、間を細い面取りで埋める。
    glow: {(a,b) a<b: (a での半分の幅, b での半分の幅, a の深さ 0〜1, b の深さ)}。その辺は V 字の溝に彫る"""
    glow = glow or {}
    K = lambda a, b: (min(a, b), max(a, b))

    def ew(a, b):
        g = glow.get(K(a, b))
        return width if g is None else (g[0] if a < b else g[1])
    vb, vw, vn = {}, {}, {}
    for (a, b), g in glow.items():
        for v, w_, b_ in ((a, g[0], g[2]), (b, g[1], g[3])):
            vb[v], vw[v] = max(vb.get(v, 0), b_), max(vw.get(v, 0), w_)
    for l in polys:
        if any(v in vb for v in l):
            n = newell(X[l])
            for v in l:
                vn[v] = vn.get(v, 0) + n
    deep = {v: OUT.vert(X[v] - norm(vn[v]) * (min(vw[v] * 1.9, 3.0) + .12), W[v]) for v in vb}
    edge, start, vl = {}, {}, {}
    for fi, l in enumerate(polys):
        P = X[l]
        n = newell(P)
        k = len(l)
        ids = []
        for i in range(k):
            p, v, q = P[i - 1], P[i], P[(i + 1) % k]
            e1, e2 = p - v, q - v
            l1, l2 = np.linalg.norm(e1), np.linalg.norm(e2)
            e1, e2 = e1 / (l1 + 1e-9), e2 / (l2 + 1e-9)
            w1, w2 = ew(l[i], l[i - 1]), ew(l[i], l[(i + 1) % k])
            s = n @ np.cross(e2, e1)
            o = np.cross(n, e2) * (w1 + w2) / 2 if abs(s) < .2 else (e2 * w1 + e1 * w2) / s
            L = np.linalg.norm(o)
            m = min(2.6 * max(w1, w2), (.46 if max(w1, w2) > 1.5 else .34) * min(l1, l2))
            ids.append(OUT.vert(v + o * min(1, m / (L + 1e-9)), W[l[i]]))
        r, g, mat, b0 = look[fi] if look else look_at(P, mats[fi] if mats else ROCK)
        OUT.face(ids, mat, n, [(r, g, max(b0, vb.get(v, 0) * .3), 1) for v in l])
        for i in range(k):
            a, b = l[i], l[(i + 1) % k]
            edge[(a, b)] = (ids[i], ids[(i + 1) % k], n, mat, g)
            vl[ids[i]] = (mat, g)
            start[(a, b)] = (ids[i], l[i - 1])
    pt = lambda ids: newell(np.array([OUT.v[i] for i in ids]))
    top = lambda a, b, n, n2, r: 1 if np.cross(n, X[b] - X[a]) @ n2 < -.16 * np.linalg.norm(X[b] - X[a]) else r        # 出っ張った角だけ、欠けて明るい
    for (a, b), (i, j, n, mat, g1) in edge.items():
        if a < b and (b, a) in edge:
            i2, j2, n2, m2, g2 = edge[(b, a)]
            g = glow.get((a, b))
            gm = (g1 + g2) / 2
            if g is None:
                OUT.face([j, i, j2, i2], min(mat, m2), norm(n + n2), [(top(a, b, n, n2, .4), gm, 0, 1)] * 4)
            else:
                fa, fb = deep[a], deep[b]
                ca, cb = g[2], g[3]
                e = .9 if max(g[0], g[1]) > 1.5 else .4                    # 太い割れ目は、壁まで黒い
                for f, c in (([j, i, fa, fb], (cb * e, ca * e, ca, cb)), ([fb, fa, j2, i2], (cb, ca, ca * e, cb * e))):
                    OUT.face(f, CRACK if weak(X[a]) else min(mat, m2), pt(f), [(.3, gm, x, 1) for x in c])
    done = set()
    for (a, b) in start:                                    # 角の小さな面
        if (a, b) in done:
            continue
        ring, nxt, cur = [], [], b
        while (a, cur) in start and (a, cur) not in done:
            done.add((a, cur))
            i, prev = start[(a, cur)]
            ring.append(i)
            nxt.append(prev)
            cur = prev
        if len(ring) >= 2 and cur == b:
            mt, gg = min(vl[i][0] for i in ring), float(np.mean([vl[i][1] for i in ring]))
            if a in deep:
                for k in range(len(ring)):
                    if K(a, nxt[k]) not in glow:
                        f = [ring[k], ring[(k + 1) % len(ring)], deep[a]]
                        OUT.face(f, CRACK if weak(X[a]) else mt, pt(f), [(.5, gg, vb[a] * x, 1) for x in (.3, .3, 1)])
            elif len(ring) >= 3:
                OUT.face(ring, mt, pt(ring), [(.5, gg, 0, 1)] * len(ring))


def piece(X, polys, w, width=.6, mat=ROCK, m=1, mats=None):
    """離れた石。w は骨の重み（dict）か、点から重みを返す関数。m=-1 で右へ写す"""
    X = np.array(X, float)
    W = [w(p) for p in X] if callable(w) else [w] * len(X)
    if m < 0:
        X, polys = X * V(1, -1, 1), [l[::-1] for l in polys]
        W = [{(k[:-2] + "_r" if k.endswith("_l") else k): v for k, v in x.items()} for x in W]
    chamfer(X, polys, W, width, mats or [mat] * len(polys))


def stone(planes, size=200, weld=1.0):
    """平面 [(外向きの法線, 距離)] で立方体を切り出した石"""
    b = bmesh.new()
    bmesh.ops.create_cube(b, size=size * 2)
    for n, d in planes:
        n = norm(V(*n))
        bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], dist=1e-4, plane_co=tuple(n * d), plane_no=tuple(n), clear_outer=True)
        e = [x for x in b.edges if x.is_boundary]
        if e:
            bmesh.ops.edgeloop_fill(b, edges=e)
    bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=weld)
    bmesh.ops.dissolve_degenerate(b, dist=weld * .5, edges=b.edges[:])
    b.verts.index_update()
    X = np.array([v.co for v in b.verts], float)
    P = [[v.index for v in f.verts] for f in b.faces]
    b.free()
    return closed(X, P)


def basis(z, x=(1, 0, 0)):
    z = norm(V(*z))
    y = norm(np.cross(z, V(*x)))
    return np.stack([np.cross(y, z), y, z], 1)              # 列が 局所 x, y, z


def weights_at(P):
    """左の骨だけの距離から重みを出し、右側の点は右の骨へ移す。まん中は両方を混ぜる"""
    Q = np.abs(P * V(0, 1, 0)) + P * V(1, 0, 1)
    names = sorted({p[0] for p in PRIMS})
    D = np.full((len(P), len(names)), 1e9)
    for b, a, _ in PRIMS:
        i = names.index(b)
        D[:, i] = np.minimum(D[:, i], sd(a, Q))
    D -= D.min(1)[:, None]
    W = np.exp(-(D / 3.6) ** 1.5)
    W /= W.sum(1)[:, None]
    full = list(BONES)
    O = np.zeros((len(P), len(full)))
    left = np.clip(P[:, 1] / 7 + .5, 0, 1)
    for i, n in enumerate(names):
        if n.endswith("_l"):
            O[:, full.index(n)] += W[:, i] * left
            O[:, full.index(n[:-2] + "_r")] += W[:, i] * (1 - left)
        else:
            O[:, full.index(n)] += W[:, i]
    return full, O


def to_dicts(names, W):
    out = []
    for row in W:
        o = [i for i in np.argsort(-row)[:4] if row[i] > .02]
        s = sum(row[i] for i in o)
        out.append({names[i]: float(row[i] / s) for i in o})
    return out


def body_w(p):
    return to_dicts(*weights_at(np.array(p, float)[None]))[0]


def boulder(c, n, t, r, w=None, mat=ROCK, k=15, lo=.80, width=.7):
    """体に埋まった岩。n: 外向き、t: 長い向き、r: (長さ, 幅, 厚み) の半分"""
    c, B = V(*c), basis(n, t)
    R = V(*r)
    pl = []
    for i in range(k):
        z = 1 - 2 * (i + .5) / k
        a = i * 2.39996 + rng.uniform(-.35, .35)
        q = norm(V(math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z) + rng.normal(0, .13, 3))
        nn = norm(q / R)
        pl.append((nn, np.linalg.norm(nn * R) * rng.uniform(lo, 1)))
    X, P = stone(pl, max(r) * 1.5, .12)
    piece(c + X @ B.T, P, w or body_w(c), width, mat)


def crag(p, h, rx, ry, lean=-.25, up=(0, 0, 1), w=None, sides=6, mat=ROCK, width=.8, sink=.35, tip=(.72, .92), slope=(.62, 1.35), cliff=2.8, cut=()):
    """岩山。とがった頂から、面が折れながら下りる"""
    pl = []
    a0 = rng.uniform(0, 2)
    for i in range(sides):
        a = a0 + 2 * math.pi * (i + rng.uniform(-.25, .25)) / sides
        c, s = math.cos(a), math.sin(a)
        r = 1 / math.hypot(c / rx, s / ry)
        for g, top, d in ((1.0, rng.uniform(*slope), rng.uniform(.80, 1.08)), (1.0, cliff * rng.uniform(.8, 1.2), rng.uniform(.66, .90) if cliff > 2 else rng.uniform(.74, 1.04))):     # 上はゆるく、下は切り立つ
            n = norm(V(c * h * top, s * h * top, r * g))
            pl.append((n, n @ V(c * r * d, s * r * d, 0)))
        if sink > .8:                                                  # 大きな山は、下をすぼめて体に埋める
            n = norm(V(c, s, -.30))
            pl.append((n, n @ V(c * r * .96, s * r * .96, 0)))
        if rng.random() < .7:                                          # 稜線の欠け
            a = a0 + 2 * math.pi * (i + .5) / sides
            c, s = math.cos(a), math.sin(a)
            r = 1 / math.hypot(c / rx, s / ry)
            n = norm(V(c * h, s * h, r * rng.uniform(.55, 1.1)))
            pl.append((n, n @ V(c * r, s * r, 0) * rng.uniform(.88, .98)))
    for _ in range(2):                                                 # 折れた頂。斜めの割れ口が二つ
        q = rng.uniform(0, 2 * math.pi)
        pl.append((norm(V(math.cos(q) * rng.uniform(.3, 1.0), math.sin(q) * rng.uniform(.3, 1.0), 1)), h * rng.uniform(*tip)))
    pl += [(norm(V(*n)), norm(V(*n)) @ V(*q)) for n, q in cut]           # 大きく欠けた割れ口 (向き, 通る点)
    pl.append(((0, 0, -1), h * sink))
    X, P = stone(pl, max(h, rx, ry) * 2, .4)
    X[:, 0] += lean * np.maximum(X[:, 2], 0)
    piece(V(*p) + X @ basis(up).T, P, w or body_w(V(*p)), width, mat)


# ---------------------------------------------------------------- 体の面
X, T = surface(f_body, (-104, -24, 0), (104, 24, 112), 1.15)
X = smooth_values(X, T, 1, .4)
clock(f"dense tris {len(T)}")
names, W = weights_at(X)
W = smooth_values(W, T, 7, .6)
TC, TN = X[T].mean(1), np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
AXIS = flow_field(TC, TN / (np.linalg.norm(TN, axis=1)[:, None] + 1e-12))
PX, polys, src, SZ = polygonize(X, T)
PW = to_dicts(names, W[src])
polys = split_facets(PX, polys, SZ)
PX, polys, PW = fans(PX, polys, PW, amin=44, p=.45, lift=.05)
clock(f"body facets {len(polys)}")

ADJ = {}
for l in polys:
    for a, b in zip(l, l[1:] + l[:1]):
        L = np.linalg.norm(PX[a] - PX[b])
        ADJ.setdefault(a, {})[b] = L
        ADJ.setdefault(b, {})[a] = L


def route(a, goal):
    """辺をたどる、いちばん近い道"""
    b = int(np.argmin(((PX - V(*goal)) ** 2).sum(1)))
    best, prev, heap = {a: 0}, {}, [(0, a)]
    while heap:
        d, v = heapq.heappop(heap)
        if v == b:
            break
        if d > best[v]:
            continue
        for o, L in ADJ.get(v, {}).items():
            if d + L < best.get(o, 1e9):
                best[o], prev[o] = d + L, v
                heapq.heappush(heap, (d + L, o))
    p = [b]
    while p[-1] in prev:
        p.append(prev[p[-1]])
    return p[::-1]


glow = {}


def crack(pts, w0, w1, both=True, end=.45):
    for m in ((1, -1) if both else (1,)):
        q = [SW(V(*p) + rng.normal(0, .8, 3), m) for p in pts]
        path = [int(np.argmin(((PX - q[0]) ** 2).sum(1)))]
        for p in q[1:]:
            path += route(path[-1], p)[1:]
        n = len(path) - 1
        for i in range(n):
            a, b = path[i], path[i + 1]
            f = lambda t: (w0 + (w1 - w0) * t, 1 - end * t)
            (wa, ba), (wb, bb) = f(i / n), f((i + 1) / n)
            if a > b:
                a, b, wa, wb, ba, bb = b, a, wb, wa, bb, ba
            o = glow.get((a, b), (0, 0, 0, 0))
            glow[(a, b)] = tuple(max(x, y) for x, y in zip(o, (wa, wb, ba, bb)))


# 右の前足: 肩からつま先まで割れている（弱点）
CR = lambda *p: [V(x, -y, z) for x, y, z in p]
for pts, w0, w1 in (
        (CR((34, 12, 64), (28, 8, 54), (30, 10, 42), (27, 9, 32), (31, 9, 20), (34, 9, 8)), .6, .9),
        (CR((18, 17, 54), (16, 13, 44), (22, 12, 32), (23, 13, 22)), .6, .6), (CR((33, 15, 15), (30, 18, 13), (25, 14, 11)), .7, .5)):
    crack(pts, w0, w1, False)
# ほかの所は、乾いた細いひび
for pts in ([(16, 10, 94), (28, 14, 82)], [(-50, 9, 88), (-40, 15, 72), (-34, 16, 58)], [(-30, 9, 86), (-42, 14, 80)], [(-34, 16, 56), (-50, 15, 40)], [(36, 14, 70), (24, 17, 54)], [(44, 8, 88), (58, 6, 80)]):
    crack(pts, .30, .14)
for a in (.5, 1.7, 2.9, 4.0, 5.3):                                                           # 穴のふちから走る
    q = HU1 * math.cos(a) + HU2 * math.sin(a)
    crack([HOLE_S + q * (HOLE_R + 4) - HOLE_D * 4, HOLE_S + q * 14.5 - HOLE_D * 11], .5, .15, False)
LOOK = [look_at(PX[l]) for l in polys]
for i, l in enumerate(polys):                                                                # あばらの陰
    c = PX[l].mean(0)
    if RIB(c) and abs(c[1]) < 9.5 and abs(newell(PX[l])[1]) > .3:
        LOOK[i] = (LOOK[i][0], 0.0, HOLE, 1.0)
chamfer(PX, polys, PW, .20, glow=glow, look=LOOK)
NB = len(OUT.v)


def fissure(pts, w0, w1, seed, deep_=False):
    """脚の面に沿う、途切れない黒い割れ目。両わきはぎざぎざ。w0, w1: 始めと終わりの半分の幅"""
    rg = np.random.default_rng(seed)
    P = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        k = max(1, round(np.linalg.norm(b - a) / 2.3))
        P += [a + (b - a) * (i + 1) / k for i in range(k)]
    P = np.array(P)
    n = len(P)
    rows, z = [], 0.0
    for i, p in enumerate(P):
        t = norm(P[min(i + 1, n - 1)] - P[max(i - 1, 0)])
        q, nn, _, _ = TREE.find_nearest(Vector(p))
        side = norm(np.cross(np.array(nn), t))
        z += rg.normal(0, 1.1) - z * .45                                            # 不規則に折れる        # 稲妻のように折れる
        w = w0 + (w1 - w0) * i / (n - 1)
        row = []
        a, b = w * rg.uniform(.65, 1.35), w * rg.uniform(.65, 1.35)
        at = ((-a, .16), (0, .14), (b, .16)) if not deep_ else ((-a - 1.0, -.25), (-a, .75), (0, .12), (b, .75), (b + 1.0, -.25))      # 太い所は、ふちがめくれ上がる
        for o, up_ in at:
            c, m_, _, _ = TREE.find_nearest(q + Vector(side * (o + z)))
            v = np.array(c) + np.array(m_) * up_
            row.append(OUT.vert(v, PW[int(np.argmin(((PX - v) ** 2).sum(1)))]))
        rows.append((row, norm(np.array(nn))))
    for (a, na), (b, nb) in zip(rows, rows[1:]):
        r = rg.random() * .9
        for k in range(len(a) - 1):
            lip = deep_ and k in (0, 3)
            f = [a[k], b[k], b[k + 1], a[k + 1]]
            X_ = np.array([OUT.v[x] for x in f])
            if not deep_ and TREE.find_nearest(Vector(X_.mean(0)))[3] > .55:                     # 角をまたいで宙に浮く所は張らない
                continue
            nr = newell(X_)
            if nr @ (na + nb) < 0:
                f, nr = f[::-1], -nr
            OUT.face(f, ASH if lip else CRACK, nr, [(r, .95, 0, 1) if lip else (.3, 0, 1, 1)] * 4)


from mathutils.bvhtree import BVHTree
TREE = BVHTree.FromPolygons([tuple(p) for p in PX], polys)
# 肩からひじを通り、前腕の正面を下って手首、甲まで。太く黒い一本（弱点の目印）
MAIN = CR((24, 11, 96), (31, 15, 86), (37, 17, 76), (32, 19, 66), (25, 19, 57), (24, 19, 50), (28, 17, 43), (29, 14, 36), (30, 13, 29), (31, 15.5, 22), (35, 16.5, 14), (39, 16.5, 7))
fissure(MAIN, 1.55, 1.4, 1, True)
# そこから分かれる細いひび
for i, (pts, w0, w1) in enumerate((
        (CR((28, 17, 43), (24, 19, 37), (26, 18, 30), (26, 18, 22), (29, 18, 13)), .95, .45), (CR((37, 17, 76), (28, 15, 74), (19, 13, 77)), .7, .1), (CR((32, 19, 66), (38, 12, 66), (40, 8, 62)), .7, .1),
        (CR((25, 19, 57), (17, 17, 54), (14, 14, 47)), .7, .1), (CR((29, 14, 36), (28, 9, 32), (25, 9, 25)), .7, .1), (CR((30, 13, 29), (30, 9, 22), (30, 9, 15)), .6, .1),
        (CR((26, 18, 30), (20, 16, 27), (20, 12, 21)), .6, .1), (CR((24, 19, 50), (28, 10, 51), (24, 7, 46)), .7, .1), (CR((35, 16.5, 14), (33, 20, 9)), .6, .1))):
    fissure(pts, w0, w1, i + 10)
clock(f"cracks {len(glow)}")
BW = {"spine_03": 26, "spine_02": 8, "spine_01": -10}


def trunk_w(p):
    """胴の石の重み。前後の位置だけで決める"""
    c = {"spine_01": -18, "spine_02": -1, "spine_03": 17}
    w = {k: max(0, 1 - abs(float(np.clip(p[0], -18, 17)) - v) / 17.5) for k, v in c.items()}
    s = sum(w.values())
    w = {k: v for k, v in w.items() if v / s > .02}
    s = sum(w.values())
    return {k: v / s for k, v in w.items()}


# ---------------------------------------------------------------- あばら。割れた石の板。2本は途中で折れている
for m in (1, -1):
    for i in range(7):
        f = i / 6
        xt, zc = 25 - 37 * f, 71.5 + 4.5 * f
        wid, h = 13.2 - 3.2 * f ** 1.5, 19.5 - 7.5 * f ** 1.4
        n = {(1, 4): .62, (-1, 2): .62}.get((m, i), 1)             # 折れたあばら
        th = np.radians(np.linspace(14, 14 + ((168, 167, 164, 159, 152, 142, 128)[i] - 14) * n, 5 if n == 1 else 4))
        path = [V(xt - 8.5 * math.sin(a) ** 1.2 + 4 * (a > 1.9), wid * math.sin(a) ** .8, zc + h * math.cos(a) * (1 if a < math.pi / 2 else .74)) + rng.normal(0, .22, 3) for a in th]
        k = list(np.linspace(1.05, .78, len(th)))
        e = norm(path[-1] - path[-2])
        path, k = path + [path[-1] + e * 1.3, path[-1] + e * 2.0], k + [k[-1] * .80, k[-1] * .42]       # 先は丸く欠けている。とがらせない
        X_, P_, _ = frame_sweep(path, [(2.3 * q, (3.0 - .4 * f) * q) for q in k], 4, up=(1, 0, 0), jit=.08, split=.5)
        X_ = X_ * V(1, m, 1)
        piece(X_, closed(X_, P_)[1], trunk_w, .20)
clock("ribs")

# ---------------------------------------------------------------- 肩と背のとがり
def on_back(x, y=0):
    return ray((x, y, 160), (0, 0, -1))


for m, s in ((1, "l"), (-1, "r")):                                                          # 肩甲骨の上が、割れた板になって突き出る
    for x, y, h, rx, ry, lean in ((20, 7, 19, 5.0, 2.6, -.75), (28, 8, 16, 4.6, 2.4, -.7), (12, 5.5, 14, 4.2, 2.2, -.8)):
        h *= rng.uniform(.88, 1.1)
        p = on_back(x, y * m)
        crag(p - V(0, 0, 9), h, rx, ry, lean, up=(-.15, m * .16, 1), w={f"clavicle_{s}": .75, "spine_03": .25}, sides=5, tip=(.95, 1.05), slope=(.8, 1.1), cliff=2.0, width=.22)
for x, h, r in ((-2, 6.5, 4.0), (-12, 5.5, 3.6), (-22, 5, 3.4), (-32, 5, 3.4), (-42, 4.5, 3.2), (36, 8, 4.2), (45, 6.5, 3.6), (54, 5, 3.0)):
    p = on_back(x)
    crag(p - V(0, 0, 1.6), h, r, 2.0, -.6, up=(-.1, rng.uniform(-.12, .12), 1), sides=5, tip=(.92, 1.05), slope=(.8, 1.1), cliff=2.0, width=.18)
for m, s in ((1, "l"), (-1, "r")):                                                          # 腰骨、ひじ、かかと
    crag(SW(V(-36, 8.5, 87), m), 6, 4.2, 2.8, -.3, up=SW(V(.2, .5, .9), m), w={"pelvis": 1.0}, sides=5, tip=(.85, 1), width=.18)
    crag(SW(V(18, 13, 52), m), 9, 4.2, 3.2, 0, up=SW(V(-1, .05, .25), m), w={f"lowerarm_{s}": .7, f"upperarm_{s}": .3}, sides=5, tip=(.85, 1), width=.18)
    crag(SW(V(-61, 12.5, 32), m), 7, 3.2, 2.8, 0, up=SW(V(-1, 0, .75), m), w={f"foot_{s}": .8, f"calf_{s}": .2}, sides=5, tip=(.85, 1), width=.18)
clock("crags")


# ---------------------------------------------------------------- 足の指。4本の、つめのある石
def paw(ball, b, m, k, yaw):
    for j, (dy, dx, a) in enumerate(((-4.3, -2.0, -.20), (-1.65, 0, -.05), (1.65, .2, .06), (4.3, -1.6, .22))):
        pl = [((0, 0, -1), 0)]
        for n, q in (((1, 0, .9), (9.2, 0, 2.6)), ((.42, 0, 1), (0, 0, 6.0)), ((-.75, 0, 1), (-.5, 0, 5.7)), ((-1, 0, .75), ((1.2 if j in (0, 3) else -1.2), 0, 0)), ((.05, 1, .16), (0, 1.75, 1.6)), ((.05, -1, .16), (0, -1.75, 1.6)),
                     ((0, .8, 1), (0, 1.1, 5.6)), ((0, -.8, 1), (0, -1.1, 5.6)), ((1, 0, -.5), (9.6, 0, 1.0)), ((1, .9, .2), (8.2, 1.3, 1)), ((1, -.9, .2), (8.2, -1.3, 1))):
            n = norm(V(*n) + rng.normal(0, .05, 3))
            pl.append((n, n @ V(*q) * k))
        X_, P_ = stone(pl, 30, .4)
        c, s = math.cos(yaw + a), math.sin(yaw + a)
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        put = lambda X_: SWX(X_ @ R.T + V(dx, dy, 0) * k + ball * V(1, 1, 0), m)
        fl = lambda P_: P_ if m > 0 else [q[::-1] for q in P_]
        piece(put(X_), fl(P_), {b: 1.0}, .18)
        X_, P_, _ = frame_sweep([(6.6 * k, 0, 2.6 * k), (10.2 * k, 0, 2.3 * k)], [(1.15 * k, 1.35 * k), (.85 * k, 1.05 * k)], 4, tip=(14.2 * k, 0, .35), jit=.05, split=0)
        piece(put(X_), fl(P_), {b: 1.0}, .12)


SWX = lambda X, m: X * V(1, m, 1)
for m, s in ((1, "l"), (-1, "r")):
    paw(BAL - V(1, 0, 0), f"fingers_{s}", m, 1.24, .04)
    paw(BAH - V(1, 0, 0), f"toes_{s}", m, 1.17, .05)
clock("paws")

# ---------------------------------------------------------------- 尾の先。細い鞭が、節ごとに割れて灰になる
def spline(P, t):
    """点を通る、なめらかな線。t は点の番号（小数）"""
    i = min(int(t), len(P) - 2)
    u = t - i
    p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
    return .5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (3 * p1 - p0 - 3 * p2 + p3) * u ** 3)


def tail_w(p):
    w = {f"tail_0{i+1}": 1 / (.5 + np.linalg.norm(p - TAIL[i] - (TAIL[i + 1] - TAIL[i]) * np.clip((p - TAIL[i]) @ (TAIL[i + 1] - TAIL[i]) / ((TAIL[i + 1] - TAIL[i]) ** 2).sum(), 0, 1))) ** 3 for i in (2, 3, 4)}
    q = sum(w.values())
    w = {k: v for k, v in w.items() if v / q > .03}
    q = sum(w.values())
    return {k: v / q for k, v in w.items()}


TT = np.linspace(2.78, 4.9, 9)
X_, P_, _ = frame_sweep([spline(TAIL, t) for t in TT], [(r, r) for r in np.linspace(2.35, .9, 9)], 5, tip=TAIL[5] + V(-.5, 0, 2), up=(0, 1, 0), jit=.10, jag=.3, split=.4)
piece(X_, P_, tail_w, .14)
for i in range(13):                                                                          # 崩れて離れていくかけら
    t = i / 12
    p = TAIL[5] + V(-2.5 - 4 * t, 0, 1 + 13 * t) + rng.normal(0, .7 + 1.5 * t, 3)
    boulder(p, rng.normal(0, 1, 3), rng.normal(0, 1, 3), V(2.0, 1.4, 1.0) * (1.05 - .7 * t) * rng.uniform(.7, 1.2), {"tail_05": 1.0}, k=7, width=.06)
clock("tail")

# ---------------------------------------------------------------- 顔の穴。正円。奥は真っ暗
N = 40
CH = {"hole": 1.0}
ring = lambda a, r: HU1 * math.cos(a) * r + HU2 * math.sin(a) * r
ang = [2 * math.pi * i / N for i in range(N)]
# ふちは、割れたかけらの並び。厚みも高さも不ぞろいで、所々が欠け落ちている。奥の暗がりは正円のまま
LIP = []
while len(LIP) < N:
    chip = rng.random() < .25
    o = (rng.uniform(.15, .45), rng.uniform(-1.0, -.4), rng.uniform(1.4, 2.0)) if chip else (rng.uniform(-.06, .1), rng.uniform(-.1, .5), rng.uniform(1.3, 2.5))
    LIP += [o] * int(rng.integers(1, 3) if chip else rng.integers(2, 6))
LIP = [np.array(o) + rng.normal(0, .05, 3) for o in LIP[:N]]


def face_h(a, r):
    """穴の中心から見た、顔の面の高さ。丸い面に沿わせる"""
    q = HOLE_S + ring(a, r)
    return float((ray(q + HOLE_D * 20, -HOLE_D) - HOLE_S) @ HOLE_D)


def even(h):
    """面の高さに沿わせつつ、でこぼこをならす。どこから見ても円に近くなるように"""
    h, a = np.array(h), np.array(ang)
    A = np.stack([np.ones(N), np.cos(a), np.sin(a), np.cos(2 * a), np.sin(2 * a)], 1)
    c = np.linalg.lstsq(A, h, rcond=None)[0]
    return A @ (c * V(1, 1, 1, .6, .6)) + .3


hi = even([face_h(a, HOLE_R + .9) for a in ang])
lv = [OUT.vert(HOLE_S + ring(a, HOLE_R + o[0]) + HOLE_D * (h + o[1]), CH) for a, o, h in zip(ang, LIP, hi)]
ho = even([face_h(a, HOLE_R + o[2]) for a, o in zip(ang, LIP)])
ov = [OUT.vert(HOLE_S + ring(a, HOLE_R + o[2]) + HOLE_D * (h + o[1] * .6), {"hole": .5, "head": .5}) for a, o, h in zip(ang, LIP, ho)]
sv = [OUT.vert(HOLE_S + ring(a, HOLE_R + o[2] + .5) + HOLE_D * (h - 4.0), {"hole": .5, "head": .5}) for a, o, h in zip(ang, LIP, ho)]
mv = [OUT.vert(HOLE_S + ring(a, HOLE_R) + HOLE_D * (h - 2.6 + rng.uniform(-.3, .3)), CH) for a, h in zip(ang, hi)]
dv = [OUT.vert(HOLE_S + ring(a, HOLE_R) - HOLE_D * 12.8, {"head": 1.0}) for a in ang]
for i in range(N):
    j = (i + 1) % N
    r = rng.random() * .9
    for f, mt, b in (([lv[i], ov[i], ov[j], lv[j]], ASH, (.1, 0, 0, .1)), ([ov[i], sv[i], sv[j], ov[j]], ASH, (0,) * 4), ([mv[i], lv[i], lv[j], mv[j]], ASH, (1, .25, .25, 1)), ([dv[i], mv[i], mv[j], dv[j]], HOLE, (1,) * 4)):
        P = np.array([OUT.v[x] for x in f])
        n = newell(P)
        c = P.mean(0) - HOLE_S
        want = HOLE_D if f[0] == lv[i] else (c - HOLE_D * (c @ HOLE_D)) * (1 if f[0] == ov[i] else -1)
        if n @ want < 0:
            f, n, b = f[::-1], -n, b[::-1]
        OUT.face(f, mt, n, [(r, 1, x, 1) for x in b])
f = dv if newell(np.array([OUT.v[x] for x in dv])) @ HOLE_D > 0 else dv[::-1]
OUT.face(f, HOLE, HOLE_D, [(0, 0, 1, 1)] * N)

# 右の前足から、はがれて落ちる灰。割れ目に沿って、大きさも向きもばらばらにする
for i in range(12):
    z = rng.choice([rng.uniform(8, 30), rng.uniform(22, 62)])
    a = rng.uniform(0, 2 * math.pi)
    o = V(np.interp(z, [5, 20, 52, 66], [33, 27, 20, 32]), -13.5, z)
    d = V(math.cos(a), math.sin(a), 0)
    p = ray(o + d * 16, -d)
    if np.linalg.norm(p - o) > 11 or p[1] > -7:
        continue
    far = rng.random() < .22                                        # 少しだけ、もう離れかけている
    boulder(p + d * (rng.uniform(.9, 1.8) if far else .15), d + rng.normal(0, .3, 3), rng.normal(0, 1, 3), V(2.3, 1.5, 1.0) * rng.uniform(.4, .85) * (.7 if far else 1),
            {"upperarm_r": 1.0} if z > 56 else {"lowerarm_r": 1.0} if z > 21 else {"hand_r": 1.0}, k=7, width=.07)
clock("hole, ash")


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
        att, sep = N("ShaderNodeVertexColor"), N("ShaderNodeSeparateColor")
        att.layer_name = "Col"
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

        def rng_(x, a, b, c=0.0, d=1.0):
            q = N("ShaderNodeMapRange")
            L(x, q.inputs[0])
            for i, y in enumerate((a, b, c, d)):
                q.inputs[i + 1].default_value = y
            return q.outputs[0]

        def mix(f, a, b, mode="MIX"):
            q = N("ShaderNodeMix")
            q.data_type, q.blend_type = "RGBA", mode
            for i, x in ((0, f), (6, a), (7, b)):
                if isinstance(x, (int, float, tuple)):
                    q.inputs[i].default_value = x
                else:
                    L(x, q.inputs[i])
            return q.outputs[2]
        uv, cx = N("ShaderNodeUVMap"), N("ShaderNodeCombineXYZ")
        uv.uv_map = "UVMap"
        sx = N("ShaderNodeSeparateXYZ")
        L(uv.outputs[0], sx.inputs[0])
        L(sx.outputs[0], cx.inputs[0])
        L(sx.outputs[1], cx.inputs[1])

        def noise(s, det=5, rough=.6):
            q = N("ShaderNodeTexNoise")
            L(cx.outputs[0], q.inputs["Vector"])
            q.inputs["Scale"].default_value, q.inputs["Detail"].default_value, q.inputs["Roughness"].default_value = s, det, rough
            return q.outputs[0]
        if name in ("M_Hound_Ash", "M_Hound_Crack"):
            edge = mth("GREATER_THAN", R, .96)
            big, fine = noise(4, 4), noise(26, 7, .7)
            vo = N("ShaderNodeTexVoronoi")
            vo.feature = "DISTANCE_TO_EDGE"
            vv = N("ShaderNodeVectorMath")
            vv.operation = "ADD"
            no = N("ShaderNodeTexNoise")
            no.inputs["Scale"].default_value = 7
            L(cx.outputs[0], no.inputs["Vector"])
            sc_ = N("ShaderNodeVectorMath")
            sc_.operation = "SCALE"
            sc_.inputs[3].default_value = .12
            L(no.outputs[1], sc_.inputs[0])
            L(cx.outputs[0], vv.inputs[0])
            L(sc_.outputs[0], vv.inputs[1])
            L(vv.outputs[0], vo.inputs["Vector"])
            vo.inputs["Scale"].default_value = 20
            vein = mth("MULTIPLY", rng_(vo.outputs[0], .05, 0), rng_(noise(3.1, 2), .42, .66, .12, 1))      # 細いひび。所々だけ
            tone = mth("ADD", mth("MULTIPLY", R, .55), mth("ADD", mth("MULTIPLY", big, .55), mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.1)))
            col = mix(rng_(tone, .15, 1.0), (.022, .022, .022, 1), (.110, .108, .105, 1))                  # 乾ききっていない、暗い灰
            col = mix(mth("MULTIPLY", edge, rng_(fine, .40, .62, .15, .8)), col, (.235, .23, .222, 1))
            col = mix(mth("MULTIPLY", vein, .6), col, (.020, .019, .018, 1))
            g2 = rng_(mth("ADD", G, mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.3)), .42, .60)
            ash = mix(rng_(tone, .2, 1.0), (.11, .107, .102, 1), (.36, .35, .335, 1))                       # 大猪の穴のまわりと同じ、白く乾いた灰
            ash = mix(mth("MULTIPLY", vein, .6), ash, (.07, .065, .06, 1))
            col = mix(g2, col, ash)
            col = mix(mth("MULTIPLY", B, .93 if name == "M_Hound_Ash" else 1.0), col, (.004, .004, .004, 1))
            L(col, bs.inputs["Base Color"])
            bs.inputs["Roughness"].default_value = .93
            bs.inputs["Specular IOR Level"].default_value = .25 if name == "M_Hound_Ash" else 0
            bp = N("ShaderNodeBump")
            bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .5, .5
            L(mth("SUBTRACT", mth("ADD", mth("MULTIPLY", fine, 1.7), mth("MULTIPLY", noise(5, 3), 1.6)), mth("MULTIPLY", vein, 1.3)), bp.inputs["Height"])
            L(bp.outputs[0], bs.inputs["Normal"])
        elif name == "M_Hound_Hole":
            bs.inputs["Base Color"].default_value = (0, 0, 0, 1)
            bs.inputs["Roughness"].default_value = 1
            bs.inputs["Specular IOR Level"].default_value = 0
        m.diffuse_color = {"M_Hound_Ash": (.22, .21, .2, 1)}.get(name, (0, 0, 0, 1))
        ms.append(m)
    return ms


# ---------------------------------------------------------------- 向きを、龍と同じ -Y 向きへ回す
Q3 = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]], float)           # (前, 左, 上) → (左, -前, 上)
OUT.v = [tuple(Q3 @ np.array(p)) for p in OUT.v]
OUT.n = [Q3 @ np.array(n) for n in OUT.n]
AB = BONES                                                          # 組んだときの座標。姿勢はこちらで決める
BONES = {k: (Q3 @ h, Q3 @ t, p) for k, (h, t, p) in AB.items()}

# ---------------------------------------------------------------- Blender の物にする
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"
sc.unit_settings.scale_length = .01     # 1単位 = 1cm
sc.unit_settings.length_unit = "CENTIMETERS"
sc.render.fps = 30
bm = bmesh.new()
lc = bm.loops.layers.float_color.new("Col")
uv = bm.loops.layers.uv.new("UVMap")
dl = bm.verts.layers.deform.verify()
gnames = list(BONES)
bv = []
for p, w in zip(OUT.v, OUT.w):
    x = bm.verts.new(p)
    for b, k in w.items():
        x[dl][gnames.index(b)] = k
    bv.append(x)
bm.verts.index_update()
fn = bm.faces.layers.int.new("src")
for i, (f, mat, c) in enumerate(zip(OUT.f, OUT.m, OUT.c)):
    if len(set(f)) != len(f):
        continue
    try:
        x = bm.faces.new([bv[j] for j in f])
    except ValueError:
        continue
    x.material_index = mat
    x[fn] = i
    for l, cc in zip(x.loops, c):
        l[lc] = cc
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-4], context="FACES_ONLY")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.normal_update()
bm.verts.index_update()
loopn = []
for x in bm.faces:
    i = x[fn]
    n, sm = OUT.n[i], OUT.sm[i]
    nf = np.array(x.normal if sm else n)
    a = int(np.argmax(np.abs(nf)))
    off = OUT.c[i][0][0] * 7.3                           # 面ごとに模様をずらす
    for l in x.loops:
        co = l.vert.co
        l[uv].uv = (co[(a + 1) % 3] / 100 + off, co[(a + 2) % 3] / 100 + off * .37)
        if sm:
            loopn.append(tuple(x.normal))
        else:
            nn = Vector(n)
            loopn.append(tuple(nn if nn.dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Enemy_Ryoken")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Enemy_Ryoken", me)
sc.collection.objects.link(ob)
for m in make_materials():
    me.materials.append(m)
for g in gnames:
    ob.vertex_groups.new(name=g)
me.normals_split_custom_set(loopn)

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
    e.align_roll(Vector((0, 0, 1)) if abs((t - h)[2]) < .9 * np.linalg.norm(t - h) else Vector((0, -1, 0)))
bpy.ops.object.mode_set(mode="OBJECT")
arm.display_type = "STICK"
ob.parent = rig
ob.modifiers.new("Armature", "ARMATURE").object = rig

# ---------------------------------------------------------------- 姿勢（動きではなく、止まった姿だけ）
for b in rig.pose.bones:
    b.rotation_mode = "QUATERNION"
RY = lambda a: Matrix.Rotation(a, 3, "Y")
RD = lambda x=0, y=0, z=0: (Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y") @ Matrix.Rotation(math.radians(x), 3, "X"))


def pose(name, legs, rel=None, off=(0, 0, 0)):
    """rel: 親に対する回転（前, 左, 上 の軸。y が正なら前へうつむく）、legs: 足を置く所、off: 腰の移動（前, 左, 上）"""
    rel = rel or {}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    rot, loc = {}, {}
    q3 = Matrix(Q3.tolist())
    turn = lambda r: q3 @ r @ q3.transposed()
    for n, (h, t, p) in AB.items():
        b, pb = arm.bones[n], rig.pose.bones[n]
        par = rot.get(p, Matrix.Identity(3))
        o = Vector(off) if n == "pelvis" else Vector()
        loc[n] = (loc[p] + par @ Vector(h - AB[p][0]) if p else Vector(h)) + o      # 動いた後の関節の位置
        for up, lo, end, tip, tgt, ball, bend, tr in legs:
            if n == up:
                rot.update(leg(loc[n], up, lo, end, tip, tgt, ball, bend, tr))
        if n not in rot:
            rot[n] = par @ rel.get(n, Matrix.Identity(3))
        r = b.matrix_local.to_3x3()
        pb.rotation_quaternion = (r.inverted() @ turn(par).inverted() @ turn(rot[n]) @ r).to_quaternion()
        pb.location = r.inverted() @ q3 @ o
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


def leg(at, up, lo, end, tip, target, ball, bend, tr):
    """横から見た二本の骨で、手首（かかと）を target (x, z) に、ひづめの付け根を ball に置く。bend: 曲がる向き"""
    xz = lambda p: np.array((p[0], p[2]))
    A, B, C = xz(AB[up][0]), xz(AB[lo][0]), xz(AB[end][0])
    l1, l2 = np.linalg.norm(B - A), np.linalg.norm(C - B)
    S = xz(at)
    d = np.array(target, float) - S
    D = min(np.linalg.norm(d), (l1 + l2) * .999)
    a = math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1)) * bend
    an = lambda v: math.atan2(v[1], v[0])
    th = an(d) + a
    K = S + l1 * np.array((math.cos(th), math.sin(th)))
    W_ = S + d / np.linalg.norm(d) * D
    out = {up: RY(an(B - A) - th), lo: RY(an(C - B) - an(W_ - K)), end: RY(an(xz(AB[end][1]) - C) - an(np.array(ball, float) - W_))}
    out.update({t: RD(0, tr) for t in tip})
    return out


# 足の置き方: 手首の (前, 上), 指のつけ根の (前, 上), 指の傾き（正でつま先が下がる）
FL = lambda s, t, b, tr=0: (f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}", [f"fingers_{s}"], t, b, -1, tr)
HL = lambda s, t, b, tr=0: (f"thigh_{s}", f"calf_{s}", f"foot_{s}", [f"toes_{s}"], t, b, 1, tr)
# 低く忍び寄る。右の前足（弱点）は前へ出すが、つま先をそっと置くだけで、体の重さは左の前足に寄せる
STAND_LEGS = [FL("l", (25, 20), (31, 5)), FL("r", (52, 24), (60, 12.5), 24), HL("l", (-74, 29), (-66, 5)), HL("r", (-52, 30), (-45, 5))]
STAND_REL = {"pelvis": RD(0, -2), "spine_01": RD(0, 1), "spine_02": RD(1, 2), "spine_03": RD(2, 1), "neck_01": RD(0, 6, 2), "neck_02": RD(0, 6, 5), "neck_03": RD(0, 0, 6), "head": RD(3, -11, 8),
             "clavicle_r": RD(0, -14), "clavicle_l": RD(0, 2), "tail_01": RD(0, -6, 3), "tail_02": RD(0, 4, 5), "tail_03": RD(0, 2, 6), "tail_04": RD(0, 0, 8), "tail_05": RD(0, 0, 10)}
STAND = pose("Stand", STAND_LEGS, STAND_REL, (0, 2.5, -4))

tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
assert tri <= 20000
assert all(0 < len(v.groups) <= 4 for v in me.vertices)
sc.frame_start, sc.frame_end = 0, 1
sc.frame_set(0)
os.makedirs(DEST, exist_ok=True)


def scrub():
    """ファイルを開く欄に残る個人のフォルダー名を消す（長い文字で上書きしてから短くする）"""
    for area in (a for s in bpy.data.screens for a in s.areas):
        for space in area.spaces:
            if space.type == "FILE_BROWSER" and space.params:
                space.params.directory = b"/" * 300
                space.params.directory = b"//"


# FBX には Stand だけを入れる
bpy.ops.object.select_all(action="SELECT")
tmp = os.path.join(DEST, "_new.fbx")
bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"ARMATURE", "MESH"},
                         axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
                         mesh_smooth_type="FACE", colors_type="LINEAR", add_leaf_bones=False, use_armature_deform_only=False,
                         bake_anim=True, bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False,
                         bake_anim_simplify_factor=0, bake_anim_force_startend_keying=True)
os.replace(tmp, os.path.join(DEST, "ryoken.fbx"))

# 骨が動きに足りるかを確かめる姿勢。FBX には入れない
pose("TestPounce", [FL("l", (66, 46), (78, 36), -10), FL("r", (78, 54), (90, 46), -10), HL("l", (-82, 30), (-84, 6), 10), HL("r", (-70, 28), (-70, 6), 10)],
     {"pelvis": RD(0, -8), "spine_01": RD(0, -3), "spine_03": RD(0, -2), "neck_01": RD(0, 6), "neck_02": RD(0, 8), "head": RD(0, 2), "clavicle_l": RD(0, -20), "clavicle_r": RD(0, -24),
      "tail_01": RD(0, 30), "tail_02": RD(0, 14), "tail_03": RD(0, 6)}, (8, 0, 2))                                  # 頭を下げて飛びかかる
pose("TestSpit", [FL("l", (34, 19), (42, 5)), FL("r", (44, 20), (52, 7), 16), HL("l", (-72, 28), (-64, 5)), HL("r", (-62, 28), (-54, 5))],
     {"pelvis": RD(0, -4), "spine_01": RD(0, 6), "spine_02": RD(0, 6), "neck_01": RD(0, -30), "neck_02": RD(0, -22), "neck_03": RD(0, 2), "head": RD(0, 24), "tail_01": RD(0, 10)}, (-6, 0, -8))      # 首を引いて灰をためる
pose("TestSlip", [FL("l", (56, 17), (66, 5)), FL("r", (70, 18), (82, 6), 0), HL("l", (-66, 29), (-58, 5)), HL("r", (-54, 29), (-46, 5))],
     {"pelvis": RD(0, 16), "spine_01": RD(0, 6), "spine_02": RD(4, 4), "spine_03": RD(6, 2), "neck_01": RD(0, -24), "neck_02": RD(0, -6, -8), "head": RD(12, -14, -10), "clavicle_r": RD(0, -20), "clavicle_l": RD(0, -10),
      "tail_01": RD(0, -30)}, (4, 0, -17))                                                                         # 右の前足がすべって、胸から落ちる
pose("TestCollapse", [FL("l", (50, 8), (62, 4)), FL("r", (58, 8), (70, 4)), HL("l", (-66, 11), (-50, 5)), HL("r", (-62, 11), (-46, 5))],
     {"pelvis": RD(-6, 2), "spine_01": RD(-3, 2), "spine_03": RD(0, 6), "neck_01": RD(0, 2), "neck_02": RD(0, 2), "neck_03": RD(0, -6), "head": RD(-14, -8), "clavicle_l": RD(0, -18), "clavicle_r": RD(0, -18),
      "tail_01": RD(0, 6)}, (0, 0, -42))              # 力が抜けて崩れ落ちる
rig.animation_data.action = STAND
sc.frame_set(0)
scrub()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "ryoken.blend"))
clock("DONE")
