"""石亀（1章の仲間。出会ったときの姿）のモデルと骨を最初から作る。

  blender --background --factory-startup --python build_ishigame.py [-- 出力先]

出力: ishigame.blend と ishigame.fbx（このファイルと同じフォルダ）
組むときの座標は (前, 左, 上) の cm、足元が原点。最後に回して、Blender では -Y を向く（UE では +Y。左は +X。龍と同じ）。

作り方は岩牙の大猪（../ooinoshishi/build_ooinoshishi.py）と同じ。同じ岩山の生き物なので、面のまとめ方、面取り、材質も合わせる:
  1. 頭、あご、4本の足、甲羅の台は、それぞれ角ばった塊をつないだ距離関数から作り、平らな面にまとめる
  2. 甲羅の峰、ふちの板、つめ、眉は、平面で切り出した石
  3. 甲羅の中は空洞。首、頭、足は、骨を動かすだけで全部この中へ引っこむ

頂点カラー "Col"（マスク。色ではない。大猪と同じ約束）:
  R = 面ごとの乱数 0〜0.9。面取り（欠けて明るい縁）だけは 1
  G = 乾いた灰の度合い（石亀は 0。目だけは、うるみの光る所が 1）、B = ひび（溝の底ほど 1）と、甲羅の中の暗がり、A = 1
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
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE      # 試し書き出しの先
SEED = 7
rng = np.random.default_rng(SEED)
T0 = time.time()


def clock(s):
    print(f"[{time.time() - T0:6.1f}s] {s}", flush=True)


V = lambda *a: np.array(a, dtype=float)
norm = lambda v: v / (np.linalg.norm(v) + 1e-12)
SW = lambda p, m: V(p[0], p[1] * m, p[2])
MATS = ["M_Turtle_Rock", "M_Turtle_Skin", "M_Turtle_Moss", "M_Turtle_Eye", "M_Turtle_Leaf"]
ROCK, SKIN, MOSS, EYE, LEAF = range(5)
BODY = FRACTURE = ROCK

# ---------------------------------------------------------------- 骨
BONES = {}  # name: (head, tail, parent)


def bone(name, head, tail, parent):
    BONES[name] = (V(*head), V(*tail), parent)


def chain(names, pts, parent):
    for i, n in enumerate(names):
        bone(n, pts[i], pts[i + 1], parent if i == 0 else names[i - 1])


# 頭の座標 (前, 左, 上) から全体の座標へ。頭は少しうつむく
HO, HA = V(30, 0, 28.5), math.radians(4)
HF, HU = V(math.cos(HA), 0, -math.sin(HA)), V(math.sin(HA), 0, math.cos(HA))
H3 = lambda s, y, t: HO + HF * s + V(0, y, 0) + HU * t
bone("root", (0, 0, 0), (10, 0, 0), None)
bone("pelvis", (-4, 0, 22), (6, 0, 22), "root")                       # 体ぜんぶ。足を残して上下する
bone("shell", (-4, 0, 30), (-4, 0, 46), "pelvis")                     # 甲羅。体より遅れて揺らせる
NECK = [V(0, 0, 25), V(11, 0, 26), V(21, 0, 27.3), HO]
chain(["neck_01", "neck_02", "neck_03"], NECK, "pelvis")
bone("head", HO, H3(23, 0, 0), "neck_03")
bone("jaw", H3(5, 0, -6), H3(20, 0, -7.5), "head")
EYE_C, EYE_R = H3(13.3, 7.75, 2.3), 3.8
EYE_D = norm(HF * .74 + V(0, .67, 0) + HU * .02)                       # 目の向き
EIN = norm(np.cross(EYE_D, HU))                                       # 目じりから目がしらへ
EIN = EIN if EIN[1] < 0 else -EIN
TAILP = [V(-31, 0, 20), V(-38, 0, 16), V(-45, 0, 10)]
chain(["tail_01", "tail_02"], TAILP, "pelvis")
SHO, ELB, WRI, BAL = V(13, 14, 27), V(20.5, 21, 17), V(25, 25, 7.5), V(29, 27, 3)
HIP, KNE, HOC, BAH = V(-20, 13, 26), V(-18, 20, 16.5), V(-25, 23, 7.5), V(-21.5, 24.5, 3)
for s, m in (("l", 1), ("r", -1)):
    q = lambda p: tuple(SW(V(*p), m))
    bone(f"clavicle_{s}", q((4, 8, 28)), q(SHO), "pelvis")           # 足を甲羅の中へ引きこむ骨（移動させる）
    bone(f"upperarm_{s}", q(SHO), q(ELB), f"clavicle_{s}")
    bone(f"lowerarm_{s}", q(ELB), q(WRI), f"upperarm_{s}")
    bone(f"hand_{s}", q(WRI), q(BAL), f"lowerarm_{s}")
    bone(f"fingers_{s}", q(BAL), q(BAL + V(7, .5, -1)), f"hand_{s}")
    bone(f"hip_{s}", q((-11, 7, 27)), q(HIP), "pelvis")
    bone(f"thigh_{s}", q(HIP), q(KNE), f"hip_{s}")
    bone(f"calf_{s}", q(KNE), q(HOC), f"thigh_{s}")
    bone(f"foot_{s}", q(HOC), q(BAH), f"calf_{s}")
    bone(f"toes_{s}", q(BAH), q(BAH + V(6, .5, -1)), f"foot_{s}")
    bone(f"brow_{s}", q(EYE_C + HU * 6.5 + EIN * 3.9), q(EYE_C + HU * .6 - EIN * 5.3), "head")
    bone(f"lid_{s}", q(EYE_C), q(EYE_C + EYE_D * 5), "head")           # 上のまぶた。目の玉の中心で回る
    bone(f"lidlow_{s}", q(EYE_C), q(EYE_C + EYE_D * 5 - HU * 2), "head")  # 下のまぶた
LEAF0 = V(10, 9.5, 48)
bone("leaf_stem", LEAF0, LEAF0 + V(.6, .8, 5), "shell")
bone("leaf_l", LEAF0 + V(.6, .8, 5), LEAF0 + V(2.2, 6.0, 8), "leaf_stem")
bone("leaf_r", LEAF0 + V(.6, .8, 5), LEAF0 + V(-1.2, -4.2, 9), "leaf_stem")

# ---------------------------------------------------------------- 形を作る道具（大猪と同じ）
AXIS = TRI = FLOW = facet_size = None                                  # 部品ごとに入れかえる
LONG = .60


def sd(a, P):
    N, D = a
    out = np.full(P.shape[:-1], -1e9)
    for n, d in zip(N, D):
        out = np.maximum(out, P @ n - d)
    return out


def rod(P, o, d, r, depth):
    """o から d の向きに開いた円柱のくりぬき"""
    q = P - o
    s = q @ d
    return np.maximum(np.linalg.norm(q - s[..., None] * d, axis=-1) - r, -depth - s)


def ray(o, d, f):
    """外から体の表面までの点"""
    o, d = V(*o), norm(V(*d))
    t = 0
    for _ in range(120):
        s = float(f((o + d * t)[None])[0])
        t += s * .7
        if s < .03 or t > 300:
            break
    return o + d * t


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
            w = np.linalg.norm(b - a) / (seg_dist(C, a, b) + 1.5) ** 4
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


def polygonize(X, T, scale=1.0, tol=.15):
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
        if ar < amin or len(l) < 4 or inside < .7 or rng.random() > p:
            out.append(l)
            continue
        v = len(X)
        X = np.vstack([X, o + n * lift * math.sqrt(ar)])
        W.append(dict(W[l[int(np.argmin(np.linalg.norm(P - o, axis=1)))]]))
        ks = list(range(len(l)))
        for i in ks:
            out.append([l[i], l[(i + 1) % len(l)], v])
    return X, out, W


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
    deep = {v: OUT.vert(X[v] - norm(vn[v]) * (vw[v] * 1.9 + .3), W[v]) for v in vb}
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
            m = min(2.6 * max(w1, w2), .34 * min(l1, l2))
            ids.append(OUT.vert(v + o * min(1, m / (L + 1e-9)), W[l[i]]))
        r, g, mat = look[fi] if look else look_at(P, mats[fi] if mats else ROCK)
        OUT.face(ids, mat, n, [(r, g, vb.get(v, 0) * .3, 1) for v in l])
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
                for f, c in (([j, i, fa, fb], (cb * .4, ca * .4, ca, cb)), ([fb, fa, j2, i2], (cb, ca, ca * .4, cb * .4))):
                    OUT.face(f, min(mat, m2), pt(f), [(.3, gm, x, 1) for x in c])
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
                        OUT.face(f, mt, pt(f), [(.5, gg, vb[a] * x, 1) for x in (.3, .3, 1)])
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


def stone(planes, size=200, weld=.3):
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


def to_dicts(names, W):
    out = []
    for row in W:
        o = [i for i in np.argsort(-row)[:4] if row[i] > .02]
        s = sum(row[i] for i in o)
        out.append({names[i]: float(row[i] / s) for i in o})
    return out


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
    X, P = stone(pl, max(r) * 1.5)
    piece(c + X @ B.T, P, w, width, mat)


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
    X, P = stone(pl, max(h, rx, ry) * 2, .35)
    X[:, 0] += lean * np.maximum(X[:, 2], 0)
    piece(V(*p) + X @ basis(up).T, P, w, width, mat)


# ---------------------------------------------------------------- 角ばった塊
def slab(a, c, mid, ru, rv, ea=.5, ec=.5, sides=6, up=(0, 0, 1), k=1.6, roll=0.0):
    """a から c へ、断面が角柱の紡錘。mid: いちばん太い所、rv: up の向きの半径、ru: それと直交する半径"""
    a, c = V(*a), V(*c)
    t = norm(c - a)
    u = norm(np.cross(np.array(up, float), t))
    w = np.cross(t, u)
    ring = lambda f, r: [a + (c - a) * f + (u * math.cos(q) * ru + w * math.sin(q) * rv) * r for q in [math.pi / 2 + roll + 2 * math.pi * i / sides for i in range(sides)]]
    R = [ring(0, ea)] + ([ring(mid, 1)] if 0 < mid < 1 else []) + [ring(1, ec)]
    N, D = [-t, t], [-t @ a, t @ c]
    for p, q in zip(R, R[1:]):
        for i in range(sides):
            n = norm(np.cross(p[(i + 1) % sides] - p[i], q[i] - p[i]))
            n = n if n @ (p[i] - a - t * ((p[i] - a) @ t)) > 0 else -n
            N.append(n)
            D.append(n @ p[i])
    return (np.array(N), np.array(D)), k


def blend(prims, Q):
    out = None
    for a, k in prims:
        d = sd(a, Q)
        if out is None:
            out = d
        elif k <= 0:
            out = np.minimum(out, d)
        else:
            h = np.clip(k - np.abs(out - d), 0, None) / k
            out = np.minimum(out, d) - h * h * k * .25
    return out


def warp(P, k, seed=0.0):
    """左右が同じにならないよう、少しゆがめる"""
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    return np.stack([x + k * np.sin(y / 9 + z / 13 + seed), y + k * np.sin(x / 11 + z / 10 + 1 + seed), z + k * np.sin(x / 10 + y / 8 + 2 + seed)], -1)


def bone_w(names, r=4.0):
    """骨の線からの距離で、なめらかに分ける重み"""
    def f(P):
        D = np.stack([seg_dist(P, BONES[n][0], BONES[n][1]) for n in names], 1)
        D -= D.min(1)[:, None]
        W = np.exp(-(D / r) ** 1.5)
        return W / W.sum(1)[:, None]
    return f


OUT = Out()


def look_at(P, mat=ROCK):
    """面ごとの (R, G, 材質)"""
    return rng.random() * .9, 0.0, mat


def part(f, lo, hi, h, size, flow, names, wf, cracks=(), look=None, width=.2, fan=(20, .45), smooth=6, tiny=0):
    """距離関数 f の形を、平らな面の集まりにして OUT へ置く。返すのは (頂点, 面, 重み, 見た目)"""
    global AXIS, FLOW, facet_size
    X, T = surface(f, lo, hi, h)
    X = smooth_values(X, T, 1, .4)
    W = smooth_values(wf(X), T, smooth, .6)
    TC, TN = X[T].mean(1), np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
    FLOW, facet_size = flow, size
    AXIS = flow_field(TC, TN / (np.linalg.norm(TN, axis=1)[:, None] + 1e-12))
    PX, polys, src, SZ = polygonize(X, T)
    PW = to_dicts(names, W[src])
    polys = split_facets(PX, polys, SZ)
    PX, polys, PW = fans(PX, polys, PW, amin=fan[0], p=fan[1], lift=.05)
    adj = {}
    for l in polys:
        for a, b in zip(l, l[1:] + l[:1]):
            L = np.linalg.norm(PX[a] - PX[b])
            adj.setdefault(a, {})[b] = adj.setdefault(b, {})[a] = L

    def route(a, goal):
        b = int(np.argmin(((PX - goal) ** 2).sum(1)))
        best, prev, heap = {a: 0}, {}, [(0, a)]
        while heap:
            d, v = heapq.heappop(heap)
            if v == b:
                break
            if d > best[v]:
                continue
            for o, L in adj.get(v, {}).items():
                if d + L < best.get(o, 1e9):
                    best[o], prev[o] = d + L, v
                    heapq.heappush(heap, (d + L, o))
        p = [b]
        while p[-1] in prev:
            p.append(prev[p[-1]])
        return p[::-1]
    glow = {}

    def crack(pts, w0, w1):
        pts = [V(*p) for p in pts]
        path = [int(np.argmin(((PX - pts[0]) ** 2).sum(1)))]
        for p in pts[1:]:
            path += route(path[-1], p)[1:]
        n = len(path) - 1
        for i in range(n):
            a, b = path[i], path[i + 1]
            g = lambda t: (w0 + (w1 - w0) * t, 1 - .45 * t)
            (wa, ba), (wb, bb) = g(i / n), g((i + 1) / n)
            if a > b:
                a, b, wa, wb, ba, bb = b, a, wb, wa, bb, ba
            glow[(a, b)] = tuple(max(x, y) for x, y in zip(glow.get((a, b), (0, 0, 0, 0)), (wa, wb, ba, bb)))
    for c in cracks:
        crack(*c)
    for v in rng.choice(len(PX), tiny) if tiny else ():
        if v in adj:
            crack([PX[v], PX[v] + norm(rng.normal(0, 1, 3)) * rng.uniform(5, 11)], rng.uniform(.18, .32), .1)
    LOOK = [(look or look_at)(PX[l]) for l in polys]
    chamfer(PX, polys, PW, width, glow=glow, look=LOOK)
    return PX, polys, PW, LOOK


def dark(k0, test, b=.97):
    """k0 番目からの面のうち、test に合う所を暗がりにする"""
    for i in range(k0, len(OUT.f)):
        if test(np.mean([OUT.v[j] for j in OUT.f[i]], 0), OUT.n[i]):
            OUT.c[i] = [(min(c[0], .9), c[1], b, 1) for c in OUT.c[i]]


# ---------------------------------------------------------------- 甲羅。中は空洞
SC, SAX, SAY = V(-3, 0, 0), 36.0, 30.5                                 # 上から見た輪郭の中心と半径


def rho(P):
    """輪郭を 1 とした、中心からの遠さ"""
    return (np.abs((P[..., 0] - SC[0]) / SAX) ** 2.3 + np.abs(P[..., 1] / SAY) ** 2.3) ** (1 / 2.3)


def rim_z(th):
    """ふちの高さ。頭の上で弓なりに上がり、後ろへ下がる"""
    c = np.cos(th)
    return 24.5 + 17.5 * np.clip(c, 0, 1) ** 2.4 - 2.5 * np.clip(-c, 0, 1) ** 2


def rim(th, r=1.0):
    c, s = math.cos(th), math.sin(th)
    k = (abs(c / SAX) ** 2.3 + abs(s / SAY) ** 2.3) ** (-1 / 2.3)
    return V(SC[0] + c * k * r, s * k * r, float(rim_z(th)))


def dome(P):
    """峰をのせる前の、甲羅の高さ"""
    r = rho(P)
    th = np.arctan2(P[..., 1] / SAY, (P[..., 0] - SC[0]) / SAX)
    return rim_z(th) + (51 - rim_z(th)) * (1 - np.clip(r, 0, 1.2) ** 1.5)


def f_shell(P):
    z, r = P[..., 2], rho(P)
    top = (z - dome(P)) * .72
    out = np.maximum(top, (r - .985) * 29)
    low = rim_z(np.arctan2(P[..., 1] / SAY, (P[..., 0] - SC[0]) / SAX)) - 5.0 + (1 - r) * 8
    out = np.maximum(out, (low - z) * .8)
    hollow = np.maximum((z - dome(P) + 4.0) * .72, (r - .87) * 29)        # 中の空洞
    return np.maximum(out, -hollow)


PLAS = [slab((-31, 0, 15.5), (30, 0, 12.0), .45, 14.0, 4.6, .62, .78, 8, k=0), slab((-10.5, 0, 12.4), (8.5, 0, 12.2), .5, 23, 4.2, .96, .96, 8, k=2)]
PLAS += [slab((-1.5, 18 * m, 12.5), (-1.5, 27 * m, 24.5), .5, 11.0, 4.6, .95, .85, 6, (0, 0, 1), k=2) for m in (1, -1)]      # 前足と後ろ足の間の、腹の板と甲羅をつなぐ所


def f_plas(P):
    return blend(PLAS, warp(P, .5))


SH = {"shell": 1.0}
one = lambda n: (lambda P: np.ones((len(P), 1)))
k0 = len(OUT.f)
inner = lambda c, n: rho(c) < .93 and n[2] < .25 and n @ norm(c * V(1, 1, 0) - SC) < .25      # 空洞の内側を向く面
shell_size = lambda C: np.where((rho(C) < .9) & (C[:, 2] < dome(C) - 2.2), 20.0, 9.0)
SX, SP, SWT, SL = part(f_shell, (-43, -35, 12), (37, 35, 56), 1.0, shell_size, [[(30, 0, 30), (0, 0, 50), (-36, 0, 22)]], ["shell"], one("shell"), width=.22, fan=(60, .3), smooth=0)
dark(k0, inner)
k0 = len(OUT.f)
part(f_plas, (-35, -32, 8), (35, 32, 30), .9, lambda C: np.where(C[:, 2] > 17, 11.0, 7.2), [[(-30, 0, 12), (30, 0, 12)], [(0, -24, 12), (0, 24, 12)]], ["shell"], one("shell"),
     [([(20, -12, 12), (18, 0, 12), (20, 12, 12)], .45, .35), ([(8, -14, 12), (9, 0, 12), (8, 14, 12)], .4, .4), ([(-13, -13, 12), (-12, 0, 12), (-13, 13, 12)], .45, .3), ([(31, 0, 15), (10, 1, 12), (-30, 0, 12)], .4, .4)],
     width=.24, fan=(60, .3), smooth=0)
dark(k0, lambda c, n: n[2] > .2 and c[2] > 12 and abs(c[1]) < 23)
clock(f"shell {len(OUT.f)}")


def on_dome(x, y):
    return V(x, y, float(dome(V(x, y, 0))))


# ふちの板。1枚ずつ切り出した石。前のまん中近くに、小さな欠け
N_RIM = 18
RIM0 = len(OUT.f)
CHIP = math.radians(-9)
ts = np.cumsum(rng.uniform(.86, 1.14, N_RIM))
ts = ts / ts[-1] * 2 * math.pi + CHIP + .10
for i in range(N_RIM):
    a, b = ts[i - 1] if i else ts[-1] - 2 * math.pi, ts[i]
    th = (a + b) / 2
    p0, p1, pc = rim(a, 1.0), rim(b, 1.0), rim(th, 1.0)
    tg = norm(p1 - p0)
    o = norm(np.cross(tg, V(0, 0, 1)))
    front = max(0, math.cos(th)) ** 2
    nn = norm(o * (1.0 - .25 * front) + V(0, 0, .85 + .25 * front))         # 板の表。外と上を向く
    dn = np.cross(nn, tg)
    dn = dn if dn[2] < 0 else -dn                                          # 板の下のふちへ
    w = np.linalg.norm(p1 - p0) / 2
    hl = 5.5 + .5 * front                                                 # 縦の半分の長さ
    c = (p0 + p1) / 2 + nn * .4 - dn * 1.6
    ja, jb = (norm(rim(q + .06) - rim(q - .06)) for q in (a, b))           # つぎ目の向き。となりの板と同じ面で切る
    j = lambda s: rng.normal(0, s)
    pl = [(nn + tg * j(.03) + dn * j(.03), 2.3 + j(.2)), (-nn, 2.6), (dn + tg * j(.05) + nn * .10, hl * .80 + j(.35)), (-dn + nn * .35, hl * .98), (jb, jb @ (p1 - c) - .14), (-ja, -ja @ (p0 - c) - .14),
          (nn + dn * (1.0 + j(.15)), hl * .80 * .72 + 1.0 + j(.3)), (nn * .8 + tg * .9, w * .74 + 1.35 + j(.35)), (nn * .8 - tg * .9, w * .74 + 1.35 + j(.35))]
    for _ in range(3):                                                     # 角の欠け
        e, g = rng.choice([-1, 1]), rng.choice([-1, 1, 1])
        n = norm(nn * rng.uniform(.2, .9) + tg * e + dn * g * rng.uniform(.6, 1.2))
        pl.append((n, n @ (nn * 2.2 + tg * e * w + dn * g * hl * .8) - rng.uniform(.4, 1.3)))
    if i == 0:                                                             # 小さな欠け。板の下の角が、ななめに割れ落ちている
        pl += [(norm(dn * 1.0 - tg * .95 + nn * .12), 3.3), (norm(dn * .45 - tg * 1.3 - nn * .1), 4.4)]
    if i == N_RIM - 1:
        pl += [(norm(dn * 1.0 + tg * 1.25 + nn * .1), 4.6)]
    X, P = stone(pl, 30, .25)
    k0 = len(OUT.f)
    piece(c + X, P, SH, .17)
clock(f"rim {len(OUT.f)}")

# 峰。まん中の1本が高くとがり、まわりはふちへ向かって低くなる。影が山に見える
CR0 = len(OUT.f)
def tor(p, H, rx, ry, up=(0, 0, 1), neck=.45, n=8, a0=None, width=.2, chips=3, tip=.93):
    """切り立った岩。すそは急で、肩で折れ、上は欠けて小さな面が集まる。neck: てっぺんの太さ"""
    a0, pl = rng.uniform(0, 2) if a0 is None else a0, [((0, 0, -1), 2.0)]
    for g in range(n):
        a = a0 + 2 * math.pi * (g + rng.uniform(-.25, .25)) / n
        c, d = math.cos(a), math.sin(a)
        R = 1 / math.hypot(c / rx, d / ry) * rng.uniform(.88, 1.05)
        zs, rs = H * rng.uniform(.38, .66), R * rng.uniform(.76, .88)       # 肩の高さと太さ
        for (r0, z0), (r1, z1) in (((R, 0), (rs, zs)), ((rs, zs), (R * neck * rng.uniform(.8, 1.2), H))):
            q = norm(V(c * (z1 - z0), d * (z1 - z0), r0 - r1))
            pl.append((q, q @ V(c * r0, d * r0, z0)))
    for g in range(chips):                                                # 欠けた頂
        a = a0 + 2 * math.pi * (g + rng.uniform(-.3, .3)) / chips
        q = norm(V(math.cos(a), math.sin(a), rng.uniform(.9, 2.2)))
        pl.append((q, q @ V(0, 0, H * rng.uniform(tip, 1.02))))
    X, P = stone(pl, 60, .35)
    X[:, 2] *= H / X[:, 2].max()
    piece(p + X @ basis(norm(V(*up))).T, P, SH, width)


# まん中の峰。高い1本に、低い岩が肩を寄せる。岩と岩の間が、縦の割れ目になる
for x, y, top, rx, ry, neck, lean in ((-5, .5, 66.0, 13.5, 12.5, .10, (0, 0)), (3.0, -6.0, 55.5, 7.6, 7.4, .42, (.14, -.12)),
                                      (-14.0, -5.0, 54.0, 7.6, 7.8, .40, (-.14, -.06)), (-6.0, 9.0, 53.5, 9.0, 6.8, .42, (0, .16))):
    z = float(dome(V(x, y, 0))) - 3
    tor(V(x, y, z), top - z, rx, ry, (*lean, 1), neck, 7, tip=.97 if neck < .2 else .93)
# まわりの岩。前寄りの2つがいちばん大きい。峰へ向かって段々に高くなる
for x, y, top, rx, ry in ((15.5, -11.5, 54.5, 9.6, 9.4), (15.5, 11.0, 53.0, 9.2, 9.0), (-2, -20.0, 48.5, 11.0, 8.0), (-2.5, 20.0, 48.0, 10.6, 8.0),
                          (-20.5, -13.5, 46.5, 9.4, 9.0), (-21.5, 12.5, 46.0, 9.2, 9.0), (-29, -.5, 40.5, 6.6, 9.0), (24.5, 0, 46.0, 5.2, 5.6),
                          (10.5, -24.3, 37.5, 5.6, 4.0), (10.5, 24.3, 37.5, 5.6, 4.0), (-14, -25, 34.0, 5.6, 3.8), (-14, 25, 34.0, 5.6, 3.8)):
    z = float(dome(V(x, y, 0))) - 2.5
    o = V(x - SC[0], y, 0) * .011                                       # 甲羅の丸みにそって、外へ傾く
    tor(V(x, y, z), top - z, rx, ry, V(0, 0, 1) + o, .55, 7, chips=2, tip=.84)
CR1 = len(OUT.f)
print("peak", max(v[2] for v in OUT.v))
clock(f"peaks {len(OUT.f)}")

# ---------------------------------------------------------------- 頭。くさび形の、まるい岩。口はへの字
rng = np.random.default_rng(SEED + 4)                                 # 甲羅を直しても、顔が変わらないように分ける
HEADP = [slab(H3(-7, 0, .6), H3(18.5, 0, .2), .46, 12.2, 11.0, .62, .74, 10, HU, k=0),                  # 頭の鉢
         slab(H3(2, 0, .6), H3(23.6, 0, -3.7), .22, 10.8, 10.2, .9, .34, 8, HU, k=3)]                    # 額から、くちばしの先まで、ひと続きに下がる
HEADP += [slab(H3(0, 6.2 * m, -3.6), H3(17, 5.0 * m, -3.8), .45, 6.0, 6.0, .55, .5, 7, HU, k=3) for m in (1, -1)]      # ほお
MN = norm(HU * 1.0 + HF * -.17)                                         # 口の線。まん中が高く、口の角が下がる
MP = H3(22, 0, -3.9)
NOSE = H3(22.3, 1.9, -.6)


def f_head(P):
    Q = warp(P, .30)
    out = blend(HEADP, Q)
    d = (P - MP) @ MN + .031 * P[..., 1] ** 2                            # 口の角ほど下がる
    out = np.maximum(out, -d * .9)
    for m in (1, -1):
        out = np.maximum(out, -(np.linalg.norm(P - SW(EYE_C, m) - SW(EYE_D, m) * .4, axis=-1) - EYE_R - .5))
        out = np.maximum(out, -(np.linalg.norm((P - SW(NOSE, m)) * V(1, 1.1, 1.6), axis=-1) - .7))
    return out


def head_size(C):
    A_ = C * V(1, 0, 1) + np.abs(C) * V(0, 1, 0)
    s = np.interp((C - HO) @ HF, [-6, 6, 20, 24], [5.6, 4.8, 3.8, 3.0])
    return np.minimum(s, 2.3 + .42 * np.maximum(0, np.linalg.norm(A_ - EYE_C, axis=1) - EYE_R))


HD = {"head": 1.0}
k0 = len(OUT.f)
part(f_head, (20, -14, 8), (60, 14, 44), .55, head_size,
     [[H3(-6, 0, 10), H3(8, 0, 12), H3(22, 0, 3)]] + [[H3(-5, 9 * m, 2), H3(8, 10 * m, -1), H3(22, 4 * m, -3)] for m in (1, -1)], ["head"], one("head"),
     [([H3(-3, 4, 10), H3(5, 2, 11.5), H3(12, 3, 9)], .26, .12), ([H3(-2, -10, 3), H3(6, -10.5, -2), H3(10, -10, -6)], .26, .12), ([H3(16, -4, 5), H3(21, -1.5, 1)], .18, .08)],
     width=.13, fan=(14, .4), smooth=0, tiny=3)
dark(k0, lambda c, n: min(np.linalg.norm(c - SW(NOSE, m)) for m in (1, -1)) < .6, .9)
dark(k0, lambda c, n: n @ MN < -.75 and (c - MP) @ MN < .8, .9)            # 上あごの裏
JAWP = [slab(H3(0, 0, -7.0), H3(19.8, 0, -6.0), .40, 10.0, 4.6, .76, .46, 8, HU, k=0), slab(H3(0, 0, -8.6), H3(12, 0, -8.6), .5, 6, 3, .5, .5, 6, HU, k=1.5)]


def f_jaw(P):
    d = (P - MP) @ MN + .031 * P[..., 1] ** 2 + .42                      # 上あごとの、細いすき間
    return np.maximum(blend(JAWP, warp(P, .25, 2)), d * .9)


part(f_jaw, (28, -11, 8), (58, 11, 26), .55, lambda C: np.full(len(C), 4.3), [[H3(0, 0, -11), H3(20, 0, -9)]], ["jaw"], one("jaw"), width=.13, fan=(14, .4), smooth=0)
clock(f"head {len(OUT.f)}")

LID_AXIS = {}
for m, s in ((1, "l"), (-1, "r")):
    c, f = SW(EYE_C, m), norm(SW(EYE_D, m))
    inn = SW(EIN, m)
    # 目。黒く、つやがある。光の粒は材質ではなく小さな面で持ち、暗い所でもうるんで見える
    B = basis(f, HU)
    n, rows = 14, []
    for i in range(6):
        al = math.radians(4 + 17 * i)
        rows.append([c + B @ (V(math.sin(al) * math.cos(2 * math.pi * j / n), math.sin(al) * math.sin(2 * math.pi * j / n), math.cos(al)) * EYE_R) for j in range(n)])
    ids = [[OUT.vert(p, HD) for p in r] for r in rows]
    OUT.face(ids[0], EYE, f, [(0, 0, 0, 1)] * n, True)
    for i in range(5):
        for j in range(n):
            j2 = (j + 1) % n
            OUT.face([ids[i][j], ids[i + 1][j], ids[i + 1][j2], ids[i][j2]], EYE, c, [(i / 5, 0, 0, 1), ((i + 1) / 5, 0, 0, 1), ((i + 1) / 5, 0, 0, 1), (i / 5, 0, 0, 1)], True)

    def spot(d, r, g, k=7):
        """目の上の光る点"""
        d = norm(d)
        b = basis(d, HU)
        q = [OUT.vert(c + norm(d * EYE_R + b @ V(math.cos(2 * math.pi * j / k) * r, math.sin(2 * math.pi * j / k) * r, 0)) * (EYE_R + .06), HD) for j in range(k)]
        fc = list(range(k))
        nrm = newell(np.array([OUT.v[x] for x in q]))
        OUT.face(q if nrm @ d > 0 else q[::-1], EYE, d, [(0, g, 0, 1)] * k)
    world_in = V(0, 1, 0)                                                  # 光は左右の目で同じ側に入る
    spot(f + HU * .34 + world_in * .26, .62, 1.0)
    spot(f - HU * .40 - world_in * .30, .30, .55, 6)
    # 上のまぶた。目がしらが高く、目じりへ下がる。lid を回すと目を閉じる
    t = norm(inn + HU * 1.15)
    u1 = norm(f - t * (f @ t))
    u2 = np.cross(t, u1)
    u2 = u2 if u2 @ HU > 0 else -u2
    LID_AXIS[s] = (t, float(np.cross(u1, u2) @ t))

    def lid(name, axis, e1, e2, a0, span, na, nb, r, seed_r=.16):
        at = lambda i, j, rr: c + rr * ((e1 * math.cos(a0 + span * i / na) + e2 * math.sin(a0 + span * i / na)) * math.sin(math.radians(8 + 164 * j / nb)) + axis * math.cos(math.radians(8 + 164 * j / nb)))
        G_ = [[OUT.vert(at(i, j, r + (.34 if i % 2 == 0 else 0) + rng.uniform(-.05, seed_r)), {name: 1.0}) for j in range(nb + 1)] for i in range(na + 1)]
        E_ = [OUT.vert(at(-.05, j, EYE_R + .10), {name: 1.0}) for j in range(nb + 1)]
        for i in range(-1, na):
            for j in range(nb):
                l = [G_[i][j], G_[i + 1][j], G_[i + 1][j + 1], G_[i][j + 1]] if i >= 0 else [E_[j], G_[0][j], G_[0][j + 1], E_[j + 1]]
                P = np.array([OUT.v[x] for x in l])
                nrm = newell(P)
                if nrm @ (P.mean(0) - c) < 0:
                    l, nrm = l[::-1], -nrm
                OUT.face(l, ROCK, nrm, [(1.0 if i < 0 else rng.random() * .9, 0, 0, 1)] * 4)
    lid(f"lid_{s}", t, u1, u2, math.radians(44), math.radians(124), 5, 6, EYE_R + .34)
    t2 = norm(inn - HU * .10)
    v1 = norm(f - t2 * (f @ t2))
    v2 = np.cross(t2, v1)
    v2 = v2 if v2 @ HU < 0 else -v2
    lid(f"lidlow_{s}", t2, v1, v2, math.radians(50), math.radians(112), 5, 6, EYE_R + .60)
    # 眉の岩。額の面にそわせた小さな岩。目がしらが高く、目じりへはっきり下がる（見おろしても「ハ」の字）
    def on_head(p, d):
        """p から d の向きへ進んで、頭の面に出る所"""
        t = np.linspace(-4, 9, 261)
        g = f_head(p + t[:, None] * d)
        k = int(np.nonzero(g < 0)[0].max()) if (g < 0).any() else 80
        return p + d * t[k]
    d_ = norm(f + HU * .08)
    a, b = on_head(c + HU * 6.5 + inn * 3.9, d_), on_head(c + HU * .6 - inn * 5.3, d_)
    t_ = norm(a - b)
    n_ = norm(d_ - t_ * (d_ @ t_))
    k0 = len(OUT.f)
    boulder((a + b) / 2 + n_ * 1.9, n_, t_, (5.6, 1.7, 1.9), {f"brow_{s}": 1.0}, k=15, lo=.88, width=.17)
    for i in range(k0, len(OUT.f)):                                       # まわりの額より明るい岩にして、遠くからも傾きが読めるように
        OUT.c[i] = [(max(c_[0], .62 + .3 * c_[0]), *c_[1:]) for c_ in OUT.c[i]]
clock(f"face {len(OUT.f)}")

# ---------------------------------------------------------------- 首。しわの寄った皮
def skin_tube(path, rad, n, folds, bones, jit=.05, r_fold=.75, flat=1.0):
    """しわの輪が並ぶ管。path: 点の並び、rad: [(左右, 上下)]"""
    k = len(path) - 1
    X, F = [], []
    m_ = folds * 2
    for i in range(m_ + 1):
        u = i / m_ * k
        p, r = spline(path, u), spline(rad, u)
        t = norm(spline(path, min(u + .05, k)) - spline(path, max(u - .05, 0)))
        sd_ = V(0, 1, 0)
        up = norm(np.cross(t, sd_))
        up = up if up[2] > 0 else -up
        b = r_fold * (1 if i % 2 else -1)
        for j in range(n):
            a = 2 * math.pi * (j + .25 * (i % 2)) / n
            sh = 1.0 * math.sin(a * 2 + i * .9) + .6 * math.sin(a * 3 - i * .5)             # しわは、まっすぐな輪にしない
            e = (b + rng.normal(0, .22)) * (.75 + .5 * max(0, -math.sin(a)))                # のどの側ほど深い
            X.append(p + sd_ * math.cos(a) * (r[0] + e) + up * math.sin(a) * (r[1] + e) + t * sh * .55)
    for i in range(m_):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            F += [[a, b, b + n], [a, b + n, a + n]] if (i + j) % 2 else [[a, b, a + n], [b, b + n, a + n]]
    X = np.array(X)
    X, F = closed(X, F + [list(range(n))[::-1], [m_ * n + j for j in range(n)]])
    W = to_dicts(bones, bone_w(bones, 5.0)(X))
    k0 = len(OUT.f)
    chamfer(X, F, W, .12, [SKIN] * len(F))
    for i in range(k0, len(OUT.f)):                                       # 谷ほど暗い
        OUT.c[i] = [(min(c[0], .9), 0, c[2], 1) for c in OUT.c[i]]


skin_tube([V(-1, 0, 26), V(10, 0, 26.3), V(20, 0, 27), V(27, 0, 27.8), H3(3.5, 0, -.5)], [(12, 9), (12, 9.2), (11.4, 9.4), (10.4, 9.4), (9, 8.6)], 13, 7, ["neck_01", "neck_02", "neck_03", "head"])
clock(f"neck {len(OUT.f)}")

# ---------------------------------------------------------------- 足。太い岩の柱だが、肩、ひじ、手首で太さと向きが変わる
FX, OUTW = (1, 0, 0), (0, 1, 0)
ARM = [slab((11, 12, 31), (22, 22.5, 11), .5, 8.8, 9.2, .66, .9, 8, FX, k=0, roll=.3),                        # 肩と上腕
       slab((13.5, 22.5, 24), (23.5, 28, 10.5), .5, 6.0, 6.2, .5, .6, 7, FX, k=2),                          # 外の筋
       slab((19, 20, 20), (26, 25.4, 1.5), .55, 7.9, 8.4, .80, .98, 8, FX, k=2),                          # 前腕。下ほど太い
       slab((17.5, 23, 3.2), (33.5, 27.6, 2.4), .48, 9.6, 5.0, .80, .80, 9, k=2)]                          # 足の甲
LEG_ = [slab((-20, 11, 30), (-19, 21, 11), .48, 8.0, 9.6, .64, .8, 8, FX, k=0, roll=.3),                      # もも
        slab((-24, 19, 24), (-20, 24.5, 11), .5, 5.0, 6.0, .5, .6, 7, FX, k=2),
        slab((-19, 20, 18), (-24.5, 23.6, 1.5), .55, 7.3, 7.8, .80, .98, 8, FX, k=2),                         # すね
        slab((-32, 22.5, 3.2), (-17.5, 25.2, 2.4), .48, 8.6, 4.6, .78, .80, 9, k=2)]                          # 足の甲


def sole_w(names):
    """足の裏とかかとは、すねについて回らず、足の骨だけで動く"""
    g = bone_w(names, 3.2)

    def f(P):
        t = np.clip((7.5 - P[:, 2]) / 3.5, 0, 1)[:, None]
        return g(P) * (1 - t) + np.eye(len(names))[-1] * t
    return f


def limb(prims, m, lo, hi, names, flow, cracks, size, seed):
    f = lambda P: np.maximum(blend(prims, warp(P * V(1, m, 1), .45, seed)), .25 - P[..., 2])
    lo, hi = V(*lo), V(*hi)
    if m < 0:
        lo, hi = lo * V(1, 0, 1) + V(0, -hi[1], 0), hi * V(1, 0, 1) + V(0, -lo[1], 0)
    part(f, lo, hi, .75, size, [[SW(V(*p), m) for p in l] for l in flow], names, sole_w(names), [([SW(V(*p), m) for p in c[0]], *c[1:]) for c in cracks], width=.2, fan=(20, .45), tiny=3)


def claws(ball, yaw0, b, m, k, n, wrist):
    """つめ。1本ずつ切り出した、ずんぐりした石"""
    for i in range(n):
        e = i - (n - 1) / 2
        a = yaw0 + e * .40
        d = V(math.cos(a), math.sin(a), 0)
        sid = V(-d[1], d[0], 0)
        o = ball * V(1, 1, 0) + d * (4.6 - .22 * e * e) * k + sid * 0
        j = lambda s: rng.normal(0, s)
        w, L, h = 2.2 * k * rng.uniform(.92, 1.06), 6.3 * k * rng.uniform(.93, 1.06), 5.0 * k * rng.uniform(.93, 1.05)
        up = V(0, 0, 1)
        pl = [(-up, 0.0), (sid + up * .12 + d * .10, w), (-sid + up * .12 + d * .10, w), (-d, L * .7), (up + d * (.30 + j(.05)) + sid * j(.06), h * .93), (d + up * (.75 + j(.08)) + sid * j(.06), L * .90), (d + up * .10, L * .97 + j(.15)),
              (d * .9 + sid * .8 + up * .25, L * .74 + j(.2)), (d * .9 - sid * .8 + up * .25, L * .74 + j(.2)), (up + sid * .9, h * .74 + .5 + j(.2)), (up - sid * .9, h * .74 + .5 + j(.2)), (d - up * .8, L * .72)]
        X, P = stone(pl, 30, .2)
        X = X + o
        piece(X * V(1, m, 1), P if m > 0 else [q[::-1] for q in P], {b: 1.0}, .22)


for m, s in ((1, "l"), (-1, "r")):
    sz = lambda C: np.where(C[:, 2] > 27, 8.0, np.interp(C[:, 2], [2, 7, 14, 24], [4.3, 4.6, 5.3, 6.2]))
    limb(ARM, m, (4, 5, -1), (38, 38, 40), [f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}"], [[(17, 20, 34), (21, 26, 20), WRI, (32, 26, 3)], [(28, 20, 26), (31, 24, 14), (31, 26, 6)], [(12, 20, 26), (15, 24, 14), (19, 25, 5)]],
         [([(22, 32, 27), (20, 33, 18), (24, 34, 9)], .34, .14), ([(30, 22, 22), (33, 26, 13)], .28, .1)], sz, 1.0 + m)
    limb(LEG_, m, (-40, 4, -1), (-8, 36, 40), [f"thigh_{s}", f"calf_{s}", f"foot_{s}"], [[(-22, 18, 34), (-19, 25, 18), HOC, (-20, 24, 3)], [(-30, 18, 28), (-30, 24, 12)], [(-14, 20, 26), (-14, 23, 15)]],
         [([(-24, 29, 24), (-22, 30, 15)], .30, .12)], sz, 3.0 + m)
    claws(BAL - V(1.0, 0, 0), .16, f"fingers_{s}", m, 1.18, 5, None)
    claws(BAH - V(.5, 0, 0), .12, f"toes_{s}", m, 1.10, 4, None)
clock(f"legs {len(OUT.f)}")

# 尾。短く、先のとがった岩
X_, P_, _ = frame_sweep([TAILP[0] + V(4, 0, 1), TAILP[0], TAILP[1], TAILP[2] * .6 + TAILP[1] * .4], [(4.6, 4.0), (4.2, 3.6), (2.9, 2.6), (1.7, 1.5)], 6, TAILP[2], up=(0, 0, 1), jit=.10, jag=.5)
piece(X_, P_, lambda p: to_dicts(["tail_01", "tail_02"], bone_w(["tail_01", "tail_02"], 2.5)(p[None]))[0], .2)


# ---------------------------------------------------------------- 苔。峰の間を厚くうめ、ふちの板へ垂れる
def spike(p, d, L, r, w, mat, R):
    B = basis(d, (.3, .8, .5))
    a0 = rng.uniform(0, 6)
    v = [OUT.vert(p + B @ V(math.cos(a0 + i * 2.094) * r, math.sin(a0 + i * 2.094) * r, 0), w) for i in range(3)]
    t = OUT.vert(p + norm(d) * L, w)
    for i in range(3):
        f = [v[i], v[(i + 1) % 3], t]
        OUT.face(f, mat, newell(np.array([OUT.v[x] for x in f])), [(R * .6, 0, 0, 1), (R * .6, 0, 0, 1), (R, 0, 0, 1)])


TREE = BVHTree.FromPolygons([Vector(v) for v in OUT.v], OUT.f[:CR1])


def cover(x, y):
    """上から見て、いちばん上にある甲羅の面 (点, 法線) か None"""
    q, n, i, _ = TREE.ray_cast(Vector((x, y, 90)), Vector((0, 0, -1)))
    return None if q is None or n.z < .08 or q.z < 20 else (np.array(q), np.array(n))


STEP = 1.12
mh = lambda p: 2.6 + .9 * math.sin(p[0] / 4.1 + 1) * math.sin(p[1] / 3.7 + .5) + .7 * math.sin(p[0] / 2.3 + p[1] / 2.9)
edge_ = lambda a: .87 + .05 * math.sin(a * 5 + 1) + .05 * math.sin(a * 11 + 2) + .03 * math.sin(a * 23)
grid = {}
for i in range(-42, 40):
    for j_ in range(-38, 39):
        x, y = (i + .5 * (j_ % 2)) * STEP + rng.normal(0, .2), j_ * STEP * .87 + rng.normal(0, .2)
        q = V(x, y, 0)
        r_ = float(rho(q))
        if r_ > 1.0:
            continue
        hit = cover(x, y)
        hz = hit[0][2] if hit else 0.0                                     # 切り立った岩の面の所も、苔はつづける
        a = math.atan2(y / SAY, (x - SC[0]) / SAX)
        top = float(dome(q)) + mh(q) + 2.0 * max(0, 1 - r_ / .5) + rng.normal(0, .42)
        fade = (edge_(a) - r_) / .06                                       # ふちで、うすくなって消える
        grid[(i, j_)] = (V(x, y, top - 2.2 * max(0, 1 - fade)), top - hz, fade)
ids, n_c = {}, 0
for (i, j_) in list(grid):
    o = j_ % 2
    for tri_ in (((i, j_), (i + 1, j_), (i + o, j_ + 1)), ((i + 1, j_), (i + 1 + o, j_ + 1), (i + o, j_ + 1))):
        if not all(t in grid for t in tri_) or max(grid[t][1] for t in tri_) < -.1 or max(grid[t][2] for t in tri_) < -.6:
            continue
        for t in tri_:
            if t not in ids:
                ids[t] = (OUT.vert(grid[t][0], SH), rng.random())
        P = np.array([grid[t][0] for t in tri_])
        N_ = newell(P)
        f = [ids[t][0] for t in tri_]
        b = rng.random() * .25
        OUT.face(f if N_[2] > 0 else f[::-1], MOSS, N_ if N_[2] > 0 else -N_, [(.08 + .30 * ids[t][1] + b, 0, 0, 1) for t in (tri_ if N_[2] > 0 else tri_[::-1])])
        n_c += 1
        if max(grid[t][1] for t in tri_) > .2:
            for _ in range(rng.choice(3, p=(.72, .22, .06))):
                k = rng.dirichlet((1, 1, 1))
                d = norm(abs(N_[2]) / N_[2] * N_ + V(0, 0, .5) + rng.normal(0, .5, 3))
                spike(k @ P - d * .15, d, rng.uniform(.4, .9), rng.uniform(.25, .42), SH, MOSS, rng.uniform(.35, 1))
clock(f"moss {n_c} faces {len(OUT.f)}")

# 双葉
q = cover(LEAF0[0], LEAF0[1])[0]
D_ = q + V(0, 0, 1.2) - LEAF0
for b in ("leaf_stem", "leaf_l", "leaf_r"):
    BONES[b] = (BONES[b][0] + D_, BONES[b][1] + D_, BONES[b][2])
st = BONES["leaf_stem"]
X_, P_, _ = frame_sweep([st[0] - V(0, 0, 1.5), (st[0] + st[1]) / 2 + V(.3, -.2, 0), st[1]], [(.42, .42), (.34, .34), (.28, .28)], 5, st[1] + V(0, 0, .3), up=(1, 0, 0), jit=.02)
piece(X_, P_, {"leaf_stem": 1.0}, .05, LEAF)
for b in ("leaf_l", "leaf_r"):
    o, e = BONES[b][0], BONES[b][1]
    d = e - o
    L = np.linalg.norm(d)
    d /= L
    sid = norm(np.cross(V(0, 0, 1), d))
    up = np.cross(d, sid)
    w = {b: 1.0}
    row = []
    for u, wd, hh in ((0, .25, 0), (.22, 1.35, .35), (.5, 1.85, .55), (.78, 1.2, .35), (1.0, 0, -.15)):
        c = o + d * L * u + up * (hh * L * .28)
        row.append([OUT.vert(c + sid * wd * L / 6.5 * e_ + up * (.34 * wd * abs(e_)), w) for e_ in ((-1, 0, 1) if wd else (0,))])
    for side_ in (1, -1):
        for i in range(4):
            for j in range(2):
                A0, A1 = row[i], row[i + 1]
                l = [A0[j], A1[j], A1[j + 1], A0[j + 1]] if len(A1) == 3 else [A0[j], A1[0], A0[j + 1]]
                # 裏は、少し下げた別の面
                if side_ < 0:
                    l = [OUT.vert(np.array(OUT.v[x]) - up * .07, w) for x in l]
                nrm = newell(np.array([OUT.v[x] for x in l]))
                if nrm @ up * side_ < 0:
                    l, nrm = l[::-1], -nrm
                OUT.face(l, LEAF, nrm, [(.35 + .3 * (side_ > 0) + .25 * (j == 0), 0, 0, 1)] * len(l))
# 甲羅（どの姿勢でも形の変わらない部分）のうち、どの向きからも甲羅の他の面に隠れて見えない面を捨てる
rigid = [i for i in range(len(OUT.f)) if "shell" in OUT.w[OUT.f[i][0]]]
RT = BVHTree.FromPolygons([Vector(v) for v in OUT.v], [OUT.f[i] for i in rigid])
DIRS = [V(math.sqrt(1 - z * z) * math.cos(k * 2.39996), math.sqrt(1 - z * z) * math.sin(k * 2.39996), z) for k in range(90) for z in (1 - 2 * (k + .5) / 90,)]


def seen(i):
    P, n = np.array([OUT.v[j] for j in OUT.f[i]]), norm(np.array(OUT.n[i], float))
    c = P.mean(0)
    for q in [c] + [c + (p - c) * .96 for p in P] + [c + ((p + q) / 2 - c) * .96 for p, q in zip(P, np.roll(P, 1, 0))]:
        for d in DIRS:
            if d @ n > .03 and RT.ray_cast(Vector(q + n * .02), Vector(d))[0] is None:
                return True
    return False


lost = {i for i in rigid if not seen(i)}
keep = [i for i in range(len(OUT.f)) if i not in lost]
print("hidden", len(lost))
for a in "fnmc":
    setattr(OUT, a, [getattr(OUT, a)[i] for i in keep])
OUT.sm = [OUT.sm[i] for i in keep]
clock(f"all {len(OUT.f)}")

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
        if name in ("M_Turtle_Rock", "M_Turtle_Skin"):
            rock = name == "M_Turtle_Rock"
            edge = mth("GREATER_THAN", R, .96)
            big, fine = noise(5, 4), noise(34, 7, .7)
            vo = N("ShaderNodeTexVoronoi")
            vo.feature = "DISTANCE_TO_EDGE"
            vv = N("ShaderNodeVectorMath")
            vv.operation = "ADD"
            no = N("ShaderNodeTexNoise")
            no.inputs["Scale"].default_value = 9
            L(cx.outputs[0], no.inputs["Vector"])
            sc_ = N("ShaderNodeVectorMath")
            sc_.operation = "SCALE"
            sc_.inputs[3].default_value = .10
            L(no.outputs[1], sc_.inputs[0])
            L(cx.outputs[0], vv.inputs[0])
            L(sc_.outputs[0], vv.inputs[1])
            L(vv.outputs[0], vo.inputs["Vector"])
            vo.inputs["Scale"].default_value = 26 if rock else 46
            vein = mth("MULTIPLY", rng_(vo.outputs[0], .028, 0), rng_(noise(3.1, 2), .40, .64, .12, 1))      # 細いひび。所々だけ
            tone = mth("ADD", mth("MULTIPLY", R, .55), mth("ADD", mth("MULTIPLY", big, .55), mth("MULTIPLY", mth("SUBTRACT", fine, .5), 1.1)))
            dark_, lite = ((.030, .0255, .0185, 1), (.158, .146, .110, 1)) if rock else ((.020, .0175, .0115, 1), (.105, .092, .062, 1))      # 大猪と同じ灰茶
            col = mix(rng_(tone, .15, 1.0), dark_, lite)
            col = mix(mth("MULTIPLY", edge, rng_(fine, .42, .68, .08, .55)), col, (.27, .24, .185, 1))
            col = mix(mth("MULTIPLY", vein, .5), col, (.014, .011, .008, 1))
            col = mix(mth("MULTIPLY", B, .95), col, (.005, .0045, .004, 1))
            L(col, bs.inputs["Base Color"])
            bs.inputs["Roughness"].default_value = .93 if rock else .8
            bs.inputs["Specular IOR Level"].default_value = .25
            bp = N("ShaderNodeBump")
            bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .5, .4
            L(mth("SUBTRACT", mth("ADD", mth("MULTIPLY", fine, 1.7), mth("MULTIPLY", noise(5, 3), 1.6)), mth("MULTIPLY", vein, 1.3)), bp.inputs["Height"])
            L(bp.outputs[0], bs.inputs["Normal"])
        elif name == "M_Turtle_Moss":
            L(mix(mth("ADD", mth("MULTIPLY", R, .8), mth("MULTIPLY", noise(22, 4), .25)), (.010, .016, .004, 1), (.105, .118, .024, 1)), bs.inputs["Base Color"])      # 深緑から、日なたの黄緑
            bs.inputs["Roughness"].default_value = 1
            bs.inputs["Specular IOR Level"].default_value = .1
        elif name == "M_Turtle_Leaf":
            L(mix(R, (.06, .16, .012, 1), (.30, .50, .060, 1)), bs.inputs["Base Color"])
            bs.inputs["Roughness"].default_value = .5
        elif name == "M_Turtle_Eye":
            L(mix(rng_(mth("ABSOLUTE", mth("SUBTRACT", R, .50)), .30, .0), (.0025, .002, .002, 1), (.016, .011, .008, 1)), bs.inputs["Base Color"])      # 黒。ふちだけ、わずかに茶
            bs.inputs["Roughness"].default_value = .07
            bs.inputs["Coat Weight"].default_value = 1
            bs.inputs["Emission Color"].default_value = (.85, .93, 1, 1)
            L(mth("MULTIPLY", G, .85), bs.inputs["Emission Strength"])      # うるみの光
        m.diffuse_color = {"M_Turtle_Rock": (.2, .18, .15, 1), "M_Turtle_Skin": (.14, .13, .1, 1), "M_Turtle_Moss": (.1, .14, .04, 1), "M_Turtle_Leaf": (.3, .5, .1, 1)}.get(name, (0, 0, 0, 1))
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
            loopn.append(tuple(norm(np.array(co) - Q3 @ SW(EYE_C, 1 if co[0] > 0 else -1))))
        else:
            nn = Vector(n)
            loopn.append(tuple(nn if nn.dot(x.normal) > .82 else x.normal))
    x.smooth = True
bm.faces.layers.int.remove(fn)
me = bpy.data.meshes.new("SK_Ally_Ishigame")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("SK_Ally_Ishigame", me)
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
LR = lambda n, m, **k: {f"{n}_{'l' if m > 0 else 'r'}": RD(k.get("x", 0) * m, k.get("y", 0), k.get("z", 0) * m)}
BOTH = lambda n, **k: {**LR(n, 1, **k), **LR(n, -1, **k)}


def blink(a, side="lr", low=0):
    """上のまぶたを a 度下ろし、下のまぶたを low 度上げる"""
    o = {}
    for s in side:
        t, sg = LID_AXIS[s]
        o[f"lid_{s}"] = Matrix.Rotation(math.radians(-a * sg), 3, Vector(t))
        o[f"lidlow_{s}"] = Matrix.Rotation(math.radians(low * sg), 3, Vector(t))
    return o


def pose(name, feet=(), rel=None, mv=None):
    """feet: (足の名前, 付け根の骨の前後の移動, 上下の移動, かかとの傾き)。足を置く所を決め、脚を横から見た2本の骨として解く
    rel: 親に対する回転（(前, 左, 上) の軸。y が正なら前へうつむく）、mv: 親の向きでの骨の移動"""
    rel, mv = rel or {}, {k: Vector(v) for k, v in (mv or {}).items()}
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    rot, loc = {}, {}
    q3 = Matrix(Q3.tolist())
    turn = lambda r: q3 @ r @ q3.transposed()
    for n, (h, t, p) in AB.items():
        b, pb = arm.bones[n], rig.pose.bones[n]
        par = rot.get(p, Matrix.Identity(3))
        o = mv.get(n, Vector())
        loc[n] = (loc[p] + par @ (Vector(h - AB[p][0]) + o)) if p else Vector(h) + o
        for (up, lo, end, bend), dx, dz, tilt in feet:
            if n == up:
                rot.update(leg(loc[n], up, lo, end, dx, dz, tilt, bend))
        if n not in rot:
            rot[n] = par @ rel.get(n, Matrix.Identity(3))
        r = b.matrix_local.to_3x3()
        pb.rotation_quaternion = (r.inverted() @ turn(par).inverted() @ turn(rot[n]) @ r).to_quaternion()
        pb.location = r.inverted() @ q3 @ o
        for f in (0, 1):
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    return act


def leg(at, up, lo, end, dx, dz, tilt, bend):
    """足首を、元の場所から dx 前、dz 上へ置く。tilt: 足の裏の傾き（正でかかとが上がる）"""
    xz = lambda p: np.array((p[0], p[2]))
    A, B, C = xz(AB[up][0]), xz(AB[lo][0]), xz(AB[end][0])
    l1, l2 = np.linalg.norm(B - A), np.linalg.norm(C - B)
    S = xz(at)
    d = C + np.array((dx, dz)) - S
    D = min(np.linalg.norm(d), (l1 + l2) * .999)
    an = lambda v: math.atan2(v[1], v[0])
    a = math.acos(np.clip((l1 * l1 + D * D - l2 * l2) / (2 * l1 * D), -1, 1)) * bend
    th = an(d) + a
    K = S + l1 * np.array((math.cos(th), math.sin(th)))
    W_ = S + d / np.linalg.norm(d) * D
    return {up: RY(an(B - A) - th), lo: RY(an(C - B) - an(W_ - K)), end: RY(math.radians(tilt))}


AL, AR = (("upperarm_" + s, "lowerarm_" + s, "hand_" + s, 1) for s in "lr")
LL, LR_ = (("thigh_" + s, "calf_" + s, "foot_" + s, 1) for s in "lr")
# 低く身をちぢめ、少し首を引いて、うかがうように顔だけ上げる。左の前足は少し前、右は引いて、いつでも下がれる
STAND = pose("Stand", [(AL, 1.5, 0, 0), (AR, -2.5, 0, 0), (LL, -1.5, 0, 0), (LR_, 1.5, 0, 0)],
             {"pelvis": RD(0, 1.5), "neck_01": RD(0, 1, -1), "neck_02": RD(0, 2, -3), "neck_03": RD(0, 0, -4), "head": RD(4, -18, -11), "tail_01": RD(0, 0, 6)}, {"pelvis": (-.5, 0, -1.0), "neck_02": (1.6, 0, -.9), "neck_03": (1.5, 0, -1.3)})

tri = len(me.polygons)
co = np.array([v.co for v in me.vertices])
print("TRIS", tri, "VERTS", len(co), "BONES", len(arm.bones), "min", co.min(0).round(1), "max", co.max(0).round(1))
for i, n in enumerate(MATS):
    print("  ", n, sum(p.material_index == i for p in me.polygons))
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
os.replace(tmp, os.path.join(DEST, "ishigame.fbx"))

# 骨が動きに足りるかを確かめる姿勢。FBX には入れない
def aim(a, b):
    """向き a を向き b へ回す"""
    return Vector(a).normalized().rotation_difference(Vector(b).normalized()).to_matrix()


HIDE_Z = float(min(v[2] for v, w in zip(OUT.v, OUT.w) if "shell" in w)) - .05      # 腹の板が地面につく
FOLD, FMV = {"tail_01": RD(0, 0, 150), "tail_02": RD(0, 0, 20)}, {"tail_01": (8, 0, 3)}
def turn_to(f0, u0, f1, u1):
    """足の (前, 上) の向きを、別の (前, 上) へ回す"""
    def B(f, u):
        f = norm(V(*f))
        u = norm(V(*u) - f * (V(*u) @ f))
        return np.stack([f, np.cross(u, f), u], 1)
    return Matrix((B(f1, u1) @ B(f0, u0).T).tolist())


for m, s in ((1, "l"), (-1, "r")):                                       # 前足は体の下から前へのばし、足の甲を盾にする。後ろ足は前へ、横にたたむ
    R_ = aim(SW(WRI - SHO, m), (.97, .10 * m, .12))
    FOLD[f"upperarm_{s}"] = R_
    FOLD[f"hand_{s}"] = R_.transposed() @ turn_to((1, .16 * m, 0), (0, 0, 1), (.22, .12 * m, -1), (.82, .57 * m, .2))
    FMV[f"clavicle_{s}"] = (-18, 3.0 * m, -4)
    R_ = aim(SW(HOC - HIP, m), (.60, -.74 * m, .06))
    FOLD[f"thigh_{s}"] = R_
    FOLD[f"foot_{s}"] = aim((1, .2 * m, 0), R_.transposed() @ Vector((.60, -.74 * m, .06)))      # 足の先も、すねと同じ向きにそろえる
    FMV[f"hip_{s}"] = (3, 1 * m, -4)
pose("TestHide", (), {**FOLD, "head": RD(0, 4), **blink(22, low=14)},
     {"pelvis": (0, 0, -HIDE_Z), **FMV, "neck_01": (-6, 0, 0), "neck_02": (-9, 0, 0), "neck_03": (-8, 0, 0), "head": (-8, 0, -1)})                          # 首も足も、ぜんぶ中へ
pose("TestPeek", (), {**FOLD, "neck_03": RD(0, 0, -6), "head": RD(6, -9, -14), **blink(8)},
     {"pelvis": (0, 0, -HIDE_Z), **FMV, "neck_01": (-4, 0, 0), "neck_02": (-6, 0, 0), "neck_03": (-4, 0, -1), "head": (-2, 0, -1.5)})                         # 顔だけ、そっとのぞく
pose("TestBrace", [(AL, 6, 0, 0), (AR, 3, 0, 0), (LL, -5, 0, 0), (LR_, -2.5, 0, 0)],
     {"pelvis": RD(0, 6), "neck_01": RD(0, -4), "neck_02": RD(0, -3), "head": RD(0, 0), **LR("brow", 1, x=0, y=0), "jaw": RD(0, 5), **blink(9, low=8)}, {"pelvis": (3, 0, -3.5), "neck_02": (1.5, 0, 0), "neck_03": (1.5, 0, 0)})      # 前へ出て踏んばる
pose("TestFace", [(AL, 2.5, 0, 0), (AR, -2.5, 0, 0), (LL, -1.5, 0, 0), (LR_, 1.5, 0, 0)],
     {"neck_01": RD(0, -6), "neck_02": RD(0, -6), "head": RD(0, 2), "jaw": RD(0, 15), **blink(30, low=26)}, {"pelvis": (0, 0, 0)})                          # 口を開け、目を細める
rig.animation_data.action = STAND
sc.frame_set(0)
scrub()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DEST, "ishigame.blend"))
clock("DONE")
