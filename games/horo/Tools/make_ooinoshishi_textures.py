"""大猪の岩と、虚（うろ）の灰の素材。Blender で動かす: blender -b -P make_ooinoshishi_textures.py
どちらも縦横とも継ぎ目なしで、1枚が 100cm。R, G=傾き（法線の x, y）。
OoinoshishiRock:  B=割れた面ごとの濃淡、A=線（0.5 より明るい=欠けて白い角、暗い=ひび）
UroAsh:           B=はがれる順（小さいほど先に白くなる）、A=灰の濃淡（はがれた片の影を含む）
"""
from pathlib import Path
import bpy
import numpy as np

N = 2048
OUT = Path(__file__).resolve().parent / "textures"
Y, X = np.meshgrid(np.arange(N)/N, np.arange(N)/N, indexing="ij")
fx = np.fft.fftfreq(N)*N
K = np.hypot(*np.meshgrid(fx, fx))


def noise(rng, low, high, slope=1.):
    """周波数を選んだ、つながる雑音。平均0、分散1"""
    f = np.fft.ifft2(np.fft.fft2(rng.normal(size=(N, N)))*np.where((K >= low) & (K <= high), 1/np.maximum(K, 1)**slope, 0)).real
    return ((f-f.mean())/f.std()).astype(np.float32)


def cells(rng, n, bend, squash=1.):
    """角ばった割れ目。返すもの: 割れた面の番号、面の中心からのずれ x, y、となりの面との境までの距離（1=全体の幅）"""
    m = max(1, round(n/squash))
    jx, jy = rng.uniform(.08, .92, (2, m, n))
    px, py = X + bend*noise(rng, 2, 14, 1.3), Y + bend*noise(rng, 2, 14, 1.3)
    ix, iy = np.floor(px*n).astype(int), np.floor(py*m).astype(int)
    near = [(a, b) for a in range(-2, 3) for b in range(-2, 3)]

    def to(a, b):
        cx, cy = ix+a, iy+b
        u, v = cx % n, cy % m
        return (cx+jx[v, u])/n - px, (cy+jy[v, u])/m - py, v*n+u
    best = np.full((N, N), 9., np.float32)
    dx, dy, name = np.zeros((N, N)), np.zeros((N, N)), np.zeros((N, N), int)
    for a, b in near:
        x, y, k = to(a, b)
        d = x*x+y*y
        t = d < best
        best, dx, dy, name = np.where(t, d, best), np.where(t, x, dx), np.where(t, y, dy), np.where(t, k, name)
    edge = np.full((N, N), 9.)
    for a, b in near:
        x, y, k = to(a, b)
        ex, ey = x-dx, y-dy
        g = np.hypot(ex, ey)
        edge = np.where(k != name, np.minimum(edge, ((x+dx)*ex+(y+dy)*ey)/(2*np.maximum(g, 1e-6))), edge)
    return name, -dx, -dy, edge


def slope(h):
    """高さ（cm）から傾き。1画素は 100/N cm"""
    s = N/200
    return (np.roll(h, -1, 1)-np.roll(h, 1, 1))*s, (np.roll(h, -1, 0)-np.roll(h, 1, 0))*s


def step(a, b, x):
    t = np.clip((x-a)/(b-a), 0, 1)
    return t*t*(3-2*t)


def write(name, sx, sy, b, a):
    k = 1/np.sqrt(1+sx*sx+sy*sy)
    img = bpy.data.images.new(name, N, N, alpha=True, is_data=True)
    img.alpha_mode = "CHANNEL_PACKED"
    # UE の法線は V が下向き。UV の +V（上）へ登る面は G が大きくなる
    px = np.stack([.5-.5*sx*k, .5+.5*sy*k, np.clip(b, 0, 1), np.clip(a, 0, 1)], -1)
    img.pixels.foreach_set(px.astype(np.float32).ravel())
    img.filepath_raw, img.file_format = str(OUT / (name + ".tga")), "TARGA_RAW"
    img.save()
    print("TEX", name, px.mean((0, 1)).round(3), px.std((0, 1)).round(3))


def rock():
    """大きな割れ面の中に小さな割れ面。角は欠けて白く、深いひびは所々だけ"""
    rng = np.random.default_rng(41)
    big, bx, by, be = cells(rng, 7, .012, 1.15)
    small, qx, qy, se = cells(rng, 15, .006, .85)
    cm = 100.
    h = np.zeros((N, N))
    for name, x, y, tilt in ((big, bx, by, .14), (small, qx, qy, .13)):
        t = np.clip(rng.normal(0, tilt, (2, name.max()+1)), -1.4*tilt, 1.4*tilt)
        h += (t[0][name]*x+t[1][name]*y)*cm                                 # 面ごとに違う向きへ傾ける
    fine, grit = noise(rng, 14, 90, .9), noise(rng, 90, 620, .5)
    h += .10*noise(rng, 3, 14, 1.) + .050*fine + .014*grit
    worn = step(-.5, .9, noise(rng, 2, 9, .8))                              # 角の欠け方のむら
    crack = step(.35, 1.05, noise(rng, 2, 6, .8))                           # 深いひびが走る所
    wob = 1+.35*fine
    h -= 1.0*np.exp(-np.maximum(be*cm, 0)/(.20*wob.clip(.4)))*crack + .16*np.exp(-se*cm/.16)
    sx, sy = slope(h)
    tone = rng.uniform(0, 1, big.max()+1)[big]*.42 + rng.uniform(0, 1, small.max()+1)[small]*.38 + .2
    tone = tone + .060*fine + .055*grit + .05*noise(rng, 3, 14, 1.)
    line = lambda e, w: np.exp(-(np.maximum(e*cm, 0)/w)**1.5)
    light = np.maximum(line(be, .42)*(.35+.65*worn), line(se, .25)*(.12+.60*worn))*np.clip(.85+.35*grit+.2*fine, .1, 1.2)
    dark = line(be, .24*wob.clip(.4))*crack
    write("OoinoshishiRock", sx, sy, tone, .5+.5*light*(1-dark)-.5*dark)


def ash():
    """乾いて反り返った、うすい片。境目は影になり、片の端ほど白い粉をふく"""
    rng = np.random.default_rng(43)
    name, x, y, e = cells(rng, 19, .008)
    _, x2, y2, e2 = cells(rng, 46, .003)
    cm = 100.
    fine, grit = noise(rng, 20, 120, .8), noise(rng, 120, 700, .3)
    curl = np.exp(-e*cm/.9)                                                 # 端が反る
    t = rng.normal(0, .12, (2, name.max()+1))
    h = (t[0][name]*x+t[1][name]*y)*cm + .28*curl - .75*np.exp(-e*cm/.16) - .10*np.exp(-e2*cm/.10) + .05*fine + .018*grit
    sx, sy = slope(h)
    wide = noise(rng, 2, 7, 1.)
    order = .5 + .17*wide + .20*(rng.uniform(-1, 1, name.max()+1)[name]) + .06*fine + .05*grit
    gap = np.exp(-(e*cm/.17)**1.5)*step(-.9, .6, noise(rng, 3, 12, .8))
    tone = .58 + .22*(rng.uniform(-1, 1, name.max()+1)[name]) + .16*curl + .05*fine + .07*grit - .07*np.exp(-e2*cm/.10)
    write("UroAsh", sx, sy, order, tone*(1-.8*gap))


rock()
ash()
