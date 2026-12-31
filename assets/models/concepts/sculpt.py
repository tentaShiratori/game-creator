"""コンセプト図用の立体ラフを作る道具。

丸い部品を距離関数(SDF)でなめらかにつないで体を作り、色と陰影は頂点カラーに焼き込む。
単位はメートル。Z が上、前は -Y（狼モデルと同じ）。
"""

from __future__ import annotations

import math

import bpy
import numpy as np
import openvdb
from mathutils import Vector

GRID = 210


def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def col(c):
    return hexc(c) if isinstance(c, str) else np.asarray(c, float)


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def noise(P, f, seed=0):
    """正弦波を重ねた軽いノイズ (-1..1)。"""
    r = np.random.default_rng(seed)
    out = np.zeros(len(P))
    for _ in range(6):
        d = r.normal(size=3)
        d /= np.linalg.norm(d)
        out += np.sin(P @ d * f * r.uniform(0.7, 1.6) + r.uniform(0, 6.28))
    return out / 3.2


def vnoise(P, seed=0):
    """格子の乱数をなめらかにつないだノイズ (-1..1)。P は格子単位。"""
    i = np.floor(P).astype(np.int64)
    f = P - i
    f = f * f * (3 - 2 * f)
    out = np.zeros(len(P))
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                h = ((i[:, 0] + a) * 73856093) ^ ((i[:, 1] + b) * 19349663) ^ ((i[:, 2] + c) * 83492791) ^ (seed * 7919 + 13)
                h = (h ^ (h >> 13)) * 1274126177 & 0x7FFFFFFF
                h = (h ^ (h >> 16)) & 0xFFFF
                w = (f[:, 0] if a else 1 - f[:, 0]) * (f[:, 1] if b else 1 - f[:, 1]) * (f[:, 2] if c else 1 - f[:, 2])
                out += w * (h / 32767.5 - 1)
    return out


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def spline(pts, n=6):
    pts = np.asarray(pts, float)
    if len(pts) < 3:
        t = np.linspace(0, 1, n + 1)[:, None]
        return pts[0] * (1 - t) + pts[-1] * t
    q = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1], q[i], q[i + 1], q[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(pts[-1])
    out = np.array(out)
    if out.shape[1] > 3:
        out[:, 3] = np.maximum(out[:, 3], 0.0004)
    return out


class Creature:
    def __init__(self, name, size, outline=1.0):
        self.name, self.size = name, size
        self.prims, self.paints, self.furs, self.parts = [], [], [], []
        self.rng = np.random.default_rng(abs(sum(map(ord, name))) + 3)
        self.outline = 0.0032 * size * outline
        self.ready = False
        self.legs, self.ears = [], []      # 本制作で骨を作るための記録
        self.dome = None                   # (周, 段) を入れると、向きのある玉を手前半分だけで作る

    # ------------------------------------------------ 体になる部品
    def _add(self, kind, data, c, k, m, op, step=0.0, top=1.0):
        k = 0.05 * self.size if k is None else k
        self.prims.append((kind, data, col(c), k, op))
        if m:
            d = [np.array(x, float) for x in data]
            for x in (d[:2] if kind == "cone" else d[:1]):
                x[0] *= -1
                x[1] += step * max(0.0, 1 - x[2] / top)
            self.prims.append((kind, tuple(d), col(c), k, op))

    def chain(self, pts, c, k=None, m=False, step=0.0, op="add", s=None):
        top = max(p[2] for p in pts)
        for a, b in zip(pts[:-1], pts[1:]):
            self._add("cone", (np.array(a[:3], float), np.array(b[:3], float), np.array([a[3], b[3]], float),
                               np.array(s or (1, 1, 1), float)), c, k, m, op, step, top)

    def ell(self, p, r, c, k=None, m=False, op="add", step=0.0, top=1.0):
        r = (r, r, r) if np.isscalar(r) else r
        self._add("ell", (np.array(p, float), np.array(r, float)), c, k, m, op, step, top)

    @staticmethod
    def _dist(kind, d, P):
        if kind == "ell":
            q = P - d[0]
            k0 = np.linalg.norm(q / d[1], axis=-1)
            k1 = np.linalg.norm(q / d[1] ** 2, axis=-1)
            return np.where(k0 < 1e-4, -d[1].min(), k0 * (k0 - 1) / np.maximum(k1, 1e-9))
        a, b, r, s = d
        mid = (a + b) / 2
        q, a2, b2 = (P - mid) / s, (a - mid) / s, (b - mid) / s
        ab = b2 - a2
        t = np.clip(((q - a2) @ ab) / max(ab @ ab, 1e-12), 0, 1)
        return (np.linalg.norm(q - a2 - t[..., None] * ab, axis=-1) - (r[0] + (r[1] - r[0]) * t)) * s.min()

    @staticmethod
    def _mix(f, d, k, op):
        if op == "cut":
            d = -d
            h = np.maximum(k - np.abs(f - d), 0) / k
            return np.maximum(f, d) + h * h * k * 0.25
        h = np.maximum(k - np.abs(f - d), 0) / k
        return np.minimum(f, d) - h * h * k * 0.25

    def sdf(self, P):
        f = np.full(len(P), 1e3)
        for kind, d, _, k, op in self.prims:
            f = self._mix(f, self._dist(kind, d, P), k, op)
        return f

    def grad(self, P):
        e = 0.002 * self.size
        return unit(np.stack([self.sdf(P + e * v) - self.sdf(P - e * v) for v in np.eye(3)], -1))

    def snap(self, P, off=0.0):
        """点を体の表面へ寄せる。"""
        P = np.array(P, float)
        for _ in range(12):
            P -= (self.sdf(P) - off)[:, None] * self.grad(P) * 0.9
        return P

    def hit(self, c, d):
        """c の外側から d の逆向きに進み、最初に表面に当たる点。"""
        c, d = np.array(c, float), unit(d)
        p = c + d * 0.6 * self.size
        for _ in range(120):
            s = self.sdf(p[None])[0]
            if s < 1e-4:
                break
            p = p - d * s * 0.7
        return p

    # ------------------------------------------------ 塗り
    def paint(self, fn, c):
        """fn(P, N) -> 0..1 の範囲を色 c で塗る。"""
        self.paints.append((fn, col(c)))

    # ------------------------------------------------ 上に載せる部品
    def part(self, V, F, C, N, line=True, flat=False):
        V, N = np.asarray(V, float), np.asarray(N, float)
        C = np.broadcast_to(col(C), V.shape).copy()
        self.parts.append((V, np.asarray(F, int), C, N, line, flat))

    def tube(self, pts, c, m=False, n=6, seg=8, tip=None, line=True, flat=False, s=1.0):
        P = spline(pts, n)
        X, R = P[:, :3], P[:, 3]
        T = unit(np.gradient(X, axis=0))
        up = np.array([1.0, 0, 0]) if abs(T[0, 0]) < 0.8 else np.array([0, 0, 1.0])
        V, N, C = [], [], []
        for i in range(len(X)):
            a = unit(up - T[i] * (up @ T[i]))
            up = a
            b = np.cross(T[i], a)
            for j in range(seg):
                w = 2 * math.pi * j / seg
                o = a * math.cos(w) + b * math.sin(w) * s
                V.append(X[i] + o * R[i])
                N.append(o)
                f = i / (len(X) - 1)
                C.append(col(c) if tip is None else col(c) * (1 - f) + col(tip) * f)
        k = len(V)
        V += [X[0], X[-1]]
        N += [-T[0], T[-1]]
        C += [C[0], C[-1]]
        F = []
        for i in range(len(X) - 1):
            for j in range(seg):
                a0, a1, b0, b1 = i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + j, (i + 1) * seg + (j + 1) % seg
                F += [(a0, a1, b1), (a0, b1, b0)]
        for j in range(seg):
            F += [(k, (j + 1) % seg, j), (k + 1, (len(X) - 1) * seg + j, (len(X) - 1) * seg + (j + 1) % seg)]
        self._both(V, F, C, N, line, flat, m)

    def _both(self, V, F, C, N, line, flat, m):
        V, N, C, F = map(np.array, (V, N, C, F))
        self.parts.append((V, F, C, N, line, flat))
        if m:
            x = np.array([-1, 1, 1])
            self.parts.append((V * x, F[:, ::-1], C, N * x, line, flat))

    def blob(self, p, r, c, n=None, up=(0, 0, 1), m=False, line=True, flat=False, rock=0.0, seed=0, almond=0.0):
        """だ円の玉。n を渡すと r=(横, 縦, 厚み) をその向きに合わせる。"""
        r = np.array((r, r, r) if np.isscalar(r) else r, float)
        half = self.dome and n is not None
        U, W = (10, 7) if rock else self.dome if self.dome else (20, 12)
        S = [(0, 0, 1.0)]
        for i in range(1, W):
            for j in range(U):
                a, b = math.pi * i / W, 2 * math.pi * j / U
                S.append((math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)))
        S.append((0, 0, -1.0))
        S = np.array(S)
        S[:, 1] *= 1 - almond * np.abs(S[:, 0]) ** 1.6
        F = [(0, 1 + j, 1 + (j + 1) % U) for j in range(U)]
        for i in range(W - 2):
            for j in range(U):
                a0, a1 = 1 + i * U + j, 1 + i * U + (j + 1) % U
                F += [(a0, a0 + U, a1 + U), (a0, a1 + U, a1)]
        F += [(len(S) - 1, 1 + (W - 2) * U + (j + 1) % U, 1 + (W - 2) * U + j) for j in range(U)]
        F = np.array(F)
        if half:
            F = F[(S[F][:, :, 2] > -0.05).any(1)]
        if rock:
            q = S * (1 + rock * noise(S, 2.2, seed))[:, None] * r
            q = q[F].reshape(-1, 3)
            N = np.repeat(unit(np.cross(q[1::3] - q[::3], q[2::3] - q[::3])), 3, 0)
            C = np.repeat(np.random.default_rng(seed).uniform(0.9, 1.07, len(F)), 3)[:, None] * col(c)
            self._both(q + np.array(p), np.arange(len(q)).reshape(-1, 3), C, N, line, flat, m)
            return
        if n is None:
            M = np.eye(3)
        else:
            n = unit(n)
            u = unit(np.array(up, float) - n * (np.array(up, float) @ n))
            M = np.stack([np.cross(u, n), u, n], 1)
        self._both((S * r) @ M.T + np.array(p), F, np.tile(col(c), (len(S), 1)), unit(S / r) @ M.T, line, flat, m)

    def eye(self, c, d, w, iris, h=0.8, tilt=0.0, m=True, white="#f7f2e6", pupil="slit", rim="#17171b", look=0.0, p=None):
        """目。c は頭の内側の点、d は目の向き。tilt>0 でつり目。"""
        p = self.hit(c, d) if p is None else np.array(p, float)
        n = unit(d)
        up = np.array([0, 0, 1.0])
        u = unit(up - n * (up @ n))
        side = np.cross(u, n)
        out = 1.0 if side[0] * (d[0] or 1) > 0 else -1.0
        u2 = unit(u - side * out * tilt)
        s2 = np.cross(u2, n)
        al = 0.0 if h >= 0.9 else 0.75
        self.blob(p, (w * 1.16, w * h * 1.16, w * 0.28), rim, n, u2, m, False, True, almond=al)
        self.blob(p + u2 * w * h * 0.10, (w * 1.22, w * h * 1.16, w * 0.27), rim, n, u2, m, False, True, almond=al)
        if white:
            self.blob(p + n * w * 0.10, (w, w * h, w * 0.36), white, n, u2, m, False, True, almond=al)
        f = p + n * w * (0.2 if white else 0.12) - s2 * out * w * look
        ir = min(w * 0.66, w * h * 0.90) if white else w
        self.blob(f, (ir, min(ir, w * h * 0.97), w * 0.42), iris, n, u2, m, False, True, almond=0 if white else al)
        pw = {"slit": 0.22, "round": 0.52, "bar": 0.7, None: 0}[pupil]
        ph = {"slit": 0.78, "round": 0.52, "bar": 0.24, None: 0}[pupil]
        if pupil:
            self.blob(f + n * w * 0.09, (ir * pw, ir * ph, w * 0.42), "#0d0d10", n, u2, m, False, True)
        g = f + n * w * 0.42 + u2 * ir * 0.36 - s2 * ir * 0.25
        for x in ([1, -1] if m else [1]):
            q = g * np.array([x, 1, 1])
            self.blob(q, w * 0.13, "#ffffff", None, line=False, flat=True)

    def ear(self, base, tip, w, face, c, inner, m=True, depth=0.55, round_=False):
        base, tip = np.array(base, float), np.array(tip, float)
        ax = tip - base
        L = np.linalg.norm(ax)
        ax /= L
        face = unit(np.array(face, float) - ax * (np.array(face, float) @ ax))
        side = np.cross(ax, face)
        nu, nv = (7, 6) if self.dome else (14, 10)
        self.ears.append((base, tip))
        for layer in (0, 1):
            V, N, C = [], [], []
            for i in range(nu + 1):
                u = 1 - (1 - i / nu) ** (1.8 if round_ else 1.0)
                prof = math.sqrt(max(0, 1 - max(0, (u - 0.35) / 0.65) ** 2)) if round_ else (1 - u ** 1.7) ** 0.8 * (0.80 + 0.6 * u)
                ww = max(w * prof, w * 0.015)
                for j in range(nv + 1):
                    v = 2 * j / nv - 1
                    q = base + ax * u * L + side * v * ww - face * (1 - v * v) * ww * depth
                    nn = unit(face * 1.0 - side * v * depth * 1.6)
                    if layer:
                        q = q - face * w * 0.13 * (1 - v * v)
                        nn = unit(-face - ax * 0 + side * v * 1.2)
                    edge = max(abs(v), u * 1.02) > 0.80
                    V.append(q)
                    N.append(nn)
                    C.append(col(c) if (layer or edge) else col(inner))
            F = []
            for i in range(nu):
                for j in range(nv):
                    a = i * (nv + 1) + j
                    q = [(a, a + 1, a + nv + 2), (a, a + nv + 2, a + nv + 1)]
                    F += [t[::-1] for t in q] if layer else q
            # 面の向きを法線に合わせる
            Va, Na = np.array(V), np.array(N)
            F = [t if np.cross(Va[t[1]] - Va[t[0]], Va[t[2]] - Va[t[0]]) @ Na[t[0]] >= 0 else t[::-1] for t in F]
            self._both(V, F, C, N, bool(layer), False, m)

    def line(self, pts, r, c="#1b1a1d", m=False, off=0.0):
        P = spline(np.array(pts, float), 8)
        P = self.snap(P, off)
        R = r * np.sin(np.linspace(0.25, math.pi - 0.25, len(P))) ** 0.6
        self.tube(np.column_stack([P, R]), c, m, 1, 6, line=False, flat=True)

    def fur(self, mask, gap, length, width, flow=(0, 1, -0.5), lift=0.35, c=None, blunt=False, var=0.05):
        """表面に毛房を植える。mask(P, N) が 0.5 を超える所だけ。"""
        self.furs.append((mask, gap, length, width, flow, lift, c, blunt, var))

    # ------------------------------------------------ 仕上げ
    def _body(self):
        lo, hi = np.full(3, 1e9), np.full(3, -1e9)
        box = []
        for kind, d, _, k, op in self.prims:
            if kind == "ell":
                a, b = d[0] - d[1], d[0] + d[1]
            else:
                r = d[2].max() * d[3]
                a, b = np.minimum(d[0], d[1]) - r, np.maximum(d[0], d[1]) + r
            box.append((a - k * 1.1, b + k * 1.1))
            if op == "add":
                lo, hi = np.minimum(lo, a), np.maximum(hi, b)
        h = (hi - lo).max() / GRID
        lo, hi = lo - 5 * h, hi + 5 * h
        shape = np.ceil((hi - lo) / h).astype(int)
        f = np.full(shape, 10 * h * 3, np.float32)
        pad = 4 * h
        for (kind, d, _, k, op), (a, b) in zip(self.prims, box):
            i0 = np.clip(((a - pad - lo) / h).astype(int), 0, shape)
            i1 = np.clip(np.ceil((b + pad - lo) / h).astype(int) + 1, 0, shape)
            if (i1 <= i0).any():
                continue
            sl = tuple(slice(p, q) for p, q in zip(i0, i1))
            G = np.stack(np.meshgrid(*[lo[i] + h * np.arange(i0[i], i1[i]) for i in range(3)], indexing="ij"), -1)
            f[sl] = self._mix(f[sl], self._dist(kind, d, G), k, op)
        g = openvdb.FloatGrid(3 * h)
        g.copyFromArray(np.clip(f, -3 * h, 3 * h))
        V, Q = g.convertToQuads(0.0)
        V = np.asarray(V, float) * h + lo
        Q = np.asarray(Q, int)
        F = np.vstack([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])
        for _ in range(2):
            V -= self.sdf(V)[:, None] * self.grad(V) * 0.7
        N = self.grad(V)
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        if (np.einsum("ij,ij->i", fn, N[F[:, 0]]) > 0).mean() < 0.5:
            F = F[:, ::-1]
        # 色: 近い部品の色。くり抜いた面はくり抜き側の色
        D, K, best = [], [], np.full(len(V), 1e3)
        for kind, d, c, k, op in self.prims:
            x = self._dist(kind, d, V)
            D.append(np.abs(x) - 0.004 * self.size if op == "cut" else np.abs(x))
            K.append(c)
        D, K = np.array(D), np.array(K)
        W = np.exp(-(D - D.min(0)) / (0.004 * self.size))
        C = (W.T @ K) / W.sum(0)[:, None]
        for fn2, c in self.paints:
            a = np.clip(fn2(V, N), 0, 1)[:, None]
            C = C * (1 - a) + c * a
        return V, F, C, N

    def _plant(self, V, C, N, spec):
        mask, gap, length, width, flow, lift, c, blunt, var = spec
        idx = np.flatnonzero(mask(V, N) > 0.5)
        self.rng.shuffle(idx)
        seen, keep = {}, []
        for i in idx:
            key = tuple((V[i] / gap).astype(int))
            if any((key[0] + a, key[1] + b, key[2] + e) in seen
                   and np.linalg.norm(V[seen[(key[0] + a, key[1] + b, key[2] + e)]] - V[i]) < gap
                   for a in (-1, 0, 1) for b in (-1, 0, 1) for e in (-1, 0, 1)):
                continue
            seen[key] = i
            keep.append(i)
        VV, FF, CC, NN = [], [], [], []
        for i in keep:
            p, n = V[i], N[i]
            fl = np.array(flow(p) if callable(flow) else flow, float) + self.rng.normal(0, 0.13, 3)
            t = unit(fl - n * (fl @ n))
            s = np.cross(n, t)
            L, w = length * self.rng.uniform(0.75, 1.2), width * self.rng.uniform(0.85, 1.15)
            cc = (C[i] if c is None else col(c)) * self.rng.uniform(1 - var, 1 + var)
            b0 = len(VV)
            rows = ((-0.15, 0.7), (0.25, 1.0), (0.65, 0.9 if blunt else 0.62), (0.88, 0.6 if blunt else 0.25))
            for u, k in rows:
                o = p + t * u * L + n * (lift * L * u * (1 - 0.35 * u))
                for v, q in ((-1, 0), (0, 0.42), (1, 0), (0, -0.3)):
                    VV.append(o + s * v * w * k / 2 + n * q * w * k / 2 - n * (0.1 * w if u < 0 else 0))
                    NN.append(unit(n + s * v * 0.25 + t * 0.10))
                    CC.append(cc * (0.93 + 0.09 * u))
            VV.append(p + t * L + n * lift * L * 0.62)
            NN.append(n)
            CC.append(cc * 1.03)
            for r in range(3):
                for j in range(4):
                    a, b = b0 + r * 4 + j, b0 + r * 4 + (j + 1) % 4
                    FF += [(a, a + 4, b + 4), (a, b + 4, b)]
            FF += [(b0 + 12 + j, b0 + 16, b0 + 12 + (j + 1) % 4) for j in range(4)]
        if not VV:
            return None
        VV, FF, NN = np.array(VV), np.array(FF), np.array(NN)
        fn = np.cross(VV[FF[0::1, 1]] - VV[FF[:, 0]], VV[FF[:, 2]] - VV[FF[:, 0]])
        base = FF[:, 0] // 17 * 17
        axis = (VV[base] + VV[base + 2]) / 2
        tip = VV[base + 16]
        mid = VV[FF].mean(1)
        ax = unit(tip - axis)
        rad = mid - axis - ax * np.einsum("ij,ij->i", mid - axis, ax)[:, None]
        bad = np.einsum("ij,ij->i", fn, rad) < 0
        FF[bad] = FF[bad][:, ::-1]
        return VV, FF, np.array(CC), NN, 0.38, False

    def build(self, light, bg):
        body = self._body()
        V, F, C, N = body
        parts = [(V, F, C, N, True, False)]
        for spec in self.furs:
            q = self._plant(V, C, N, spec)
            if q:
                parts.append(q)
        parts += self.parts
        light = unit(light)
        shadow, lit = np.array([0.60, 0.60, 0.72]), np.array([1.03, 1.02, 1.0])
        AV, AF, AC = [], [], []
        off = 0
        ink = np.array([0.10, 0.095, 0.12])

        def push(v, f, c):
            nonlocal off
            AV.append(v)
            AF.append(np.asarray(f) + off)
            AC.append(c)
            off += len(v)

        for v, f, c, n, line, flat in parts:
            n = unit(n)
            if not flat:
                nl = n @ light
                tone = 0.72 * smooth(-0.18, 0.22, nl) + 0.28 * (nl * 0.5 + 0.5)
                ao = np.ones(len(v))
                for e in (0.03, 0.08):
                    ao -= 0.5 * np.clip(1 - self.sdf(v + n * e * self.size) / (e * self.size), 0, 1) * 0.75
                ground = 0.82 + 0.18 * smooth(0, 0.18 * self.size, v[:, 2])
                k = np.clip(tone * np.clip(ao, 0.25, 1), 0, 1)[:, None]
                shaded = c * (shadow * (1 - k) + lit * k) * ground[:, None]
            else:
                shaded = c
            push(v, f, shaded)
            if line:
                k = 0.62 if line == 0.38 else 0.0
                push(v + n * self.outline * float(line), np.asarray(f)[:, ::-1],
                     (np.clip(c * 0.28, 0, 1) * 0.6 + ink * 0.4) * (1 - k) + c * 0.62 * k)
        self.V, self.F, self.C = np.vstack(AV), np.vstack(AF), np.vstack(AC)
        # 接地の影
        R = 1.5 * self.size
        c0 = (V.min(0) + V.max(0)) / 2
        g = np.linspace(-R, R, 170)
        X, Y = np.meshgrid(g + c0[0], g + c0[1], indexing="ij")
        P = np.stack([X.ravel(), Y.ravel(), np.zeros(X.size)], -1)
        L2 = light / light[2]
        d = np.minimum.reduce([self.sdf(P + L2 * h * self.size) + 0.02 * self.size for h in np.linspace(0.02, 0.9, 16)])
        near = np.exp(-np.maximum(self.sdf(P), 0) / (0.035 * self.size))
        a = np.clip(0.16 * (1 - smooth(-0.0, 0.05 * self.size, d)) + 0.30 * near, 0, 0.42)[:, None]
        n = len(g)
        i = np.arange(n * n).reshape(n, n)
        q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
        self.ground = (P - [0, 0, 0.002 * self.size], np.vstack([q[:, :3], q[:, [0, 2, 3]]]),
                       col(bg) * (1 - a) + np.array([0.22, 0.22, 0.32]) * a)
        self.ready = True

    # ------------------------------------------------ よく使う組み合わせ
    def front_leg(self, x, y, h, r0, r1, c, step=0.0, foot="paw", fc=None, claw="#26242a", fs=1.0, k=None):
        self.legs.append(("F", [(x, y, h), (x, y + 0.07 * h, 0.60 * h), (x, y + 0.01 * h, 0.27 * h), (x, y - 0.01 * h, 0.08 * h),
                                (x, y - 0.01 * h - r1 * 2.4, r1 * 0.4)], step))
        self.chain([(x, y, h, r0), (x, y + 0.07 * h, 0.60 * h, r0 * 0.58 + r1 * 0.42), (x, y + 0.01 * h, 0.27 * h, r1),
                    (x, y - 0.01 * h, 0.08 * h, r1 * 0.95)], c, k, True, step)
        self.foot(x, y - 0.01 * h, h, r1, fc or c, step, foot, claw, fs)

    def hind_leg(self, x, y, h, r0, r1, c, step=0.0, foot="paw", fc=None, claw="#26242a", fs=1.0, k=None):
        self.legs.append(("H", [(x * 0.9, y, h), (x * 1.1, y - 0.10 * h, 0.60 * h), (x, y + 0.20 * h, 0.34 * h), (x, y + 0.13 * h, 0.08 * h),
                                (x, y + 0.13 * h - r1 * 2.4, r1 * 0.4)], step))
        self.chain([(x * 0.9, y, h, r0), (x * 1.1, y - 0.10 * h, 0.60 * h, r0 * 0.62), (x, y + 0.20 * h, 0.34 * h, r1 * 1.15),
                    (x, y + 0.13 * h, 0.08 * h, r1)], c, k, True, step)
        self.foot(x, y + 0.13 * h, h, r1, fc or c, step, foot, claw, fs)

    def foot(self, x, y, h, r, c, step, kind, claw, fs=1.0):
        kk = 0.012 * self.size
        for sx, st in ((1, 0.0), (-1, step)):
            yy = y + st * 0.95
            if kind == "paw":
                R = r * 1.25 * fs
                self.ell((sx * x, yy - R * 0.45, R * 0.72), (R * 1.02, R * 1.35, R * 0.75), c, kk)
                for a in (-0.72, -0.25, 0.25, 0.72):
                    q = (sx * x + a * R, yy - R * (1.65 - 0.5 * a * a), R * 0.45)
                    self.ell(q, (R * 0.32, R * 0.50, R * 0.44), c, kk * 0.25)
                    if claw:
                        self.tube([(q[0], q[1] - R * 0.36, q[2] * 1.0, R * 0.13), (q[0], q[1] - R * 0.62, q[2] * 0.75, R * 0.09),
                                   (q[0], q[1] - R * 0.82, q[2] * 0.25, R * 0.01)], claw, n=3, line=False)
            else:
                for a in (-1, 1):
                    self.tube([(sx * x + a * r * 0.42, yy, r * 2.2, r * 0.75), (sx * x + a * r * 0.48, yy - r * 0.4, r * 0.9, r * 0.85),
                               (sx * x + a * r * 0.5, yy - r * 0.9, 0.0, r * 0.80)], claw, n=3)


# ---------------------------------------------------------------- 描画
def lin(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def material():
    mat = bpy.data.materials.get("toon")
    if mat:
        return mat
    mat = bpy.data.materials.new("toon")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    a = nt.nodes.new("ShaderNodeVertexColor")
    a.layer_name = "Col"
    e = nt.nodes.new("ShaderNodeEmission")
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(a.outputs["Color"], e.inputs["Color"])
    nt.links.new(e.outputs[0], o.inputs["Surface"])
    return mat


def add_mesh(name, V, F, C):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F.tolist())
    at = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    at.data.foreach_set("color", np.column_stack([lin(C), np.ones(len(C))]).astype(np.float32).ravel())
    me.materials.append(material())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def setup(bg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in engines else engines[0]
    sc.eevee.taa_render_samples = 32
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.image_settings.file_format = "PNG"
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*lin(col(bg)), 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def aim(cam, V, az, el, res, margin=1.10, persp=True, ppm=None):
    """V 全体が入るようにカメラを置く。az は正面からの角度。"""
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    cam.rotation_euler = Vector(-d).to_track_quat("-Z", "Y").to_euler()
    right = unit(np.cross(-d, [0, 0, 1]))
    up = np.cross(right, -d)
    x, y = V @ right, V @ up
    c = right * (x.min() + x.max()) / 2 + up * (y.min() + y.max()) / 2
    asp = res[0] / res[1]
    span = max(np.ptp(x), np.ptp(y) * asp) * margin
    if ppm:
        span = res[0] / ppm
    dd = d * (c @ d)
    c = c - dd + d * ((V @ d).mean())
    if persp:
        cam.data.type = "PERSP"
        cam.data.lens = 85
        cam.data.sensor_width = 36
        dist = span * 85 / 36
        q = V - c
        for _ in range(12):           # 遠近込みで枠に収まるまで寄せる
            z = dist - q @ d
            px, py = (q @ right) / z, (q @ up) / z
            c = c + right * (px.min() + px.max()) / 2 * dist + up * (py.min() + py.max()) / 2 * dist
            dist *= max(np.ptp(px), np.ptp(py) * asp) * 85 / 36 * margin
            q = V - c
    else:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = span if asp >= 1 else span / asp
        dist = 20
    cam.data.clip_end = 200
    cam.location = Vector(c + d * dist)
    return d, right, up
