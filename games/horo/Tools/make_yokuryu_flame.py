"""炎の素材。Blender で動かす: blender -b -P make_yokuryu_flame.py
R=網のように絡む細い炎の筋（ほとんどが暗い）、G=太い流れ、B=ちぎれ方、A=ゆがみ。縦横とも継ぎ目なし。V(下向き)が流れの向き。"""
from pathlib import Path
import bpy
import numpy as np

N = 1024
OUT = Path(__file__).resolve().parent / "textures" / "YokuryuFlame.tga"
rng = np.random.default_rng(7)
fx = np.fft.fftfreq(N) * N
FX, FY = np.meshgrid(fx, fx)


def noise(low, high, slope=1.6, squash=1.):
    """周波数を選んだ、つながる雑音。平均0、分散1。squash>1 で縦に伸びる。"""
    k = np.sqrt(FX**2 + (FY*squash)**2)
    amp = np.where((k >= low) & (k <= high), 1/np.maximum(k, 1)**slope, 0)
    f = np.fft.ifft2(np.fft.fft2(rng.normal(size=(N, N))) * amp).real
    return (f-f.mean())/f.std()


def sample(img, x, y):
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    a, b = x-x0, y-y0
    g = lambda i, j: img[(y0+j) % N, (x0+i) % N]
    return (g(0, 0)*(1-a)+g(1, 0)*a)*(1-b)+(g(0, 1)*(1-a)+g(1, 1)*a)*b


def streaks(seed, vx, vy, steps, step=1.):
    """流れに沿って雑音を引き延ばす（線積分畳み込み）。"""
    X, Y = np.meshgrid(np.arange(N, dtype=float), np.arange(N, dtype=float))
    total = np.zeros((N, N))
    weight = 0
    for sign in (1, -1):
        x, y = X.copy(), Y.copy()
        for i in range(steps):
            w = .5+.5*np.cos(np.pi*i/steps)
            total += w*sample(seed, x, y)
            weight += w
            ux, uy = sample(vx, x, y), sample(vy, x, y)
            x += sign*step*ux
            y += sign*step*uy
    return total/weight


def flow(scale, curl):
    p = noise(1, scale, 1.9)
    gy, gx = (np.roll(p, -1, 0)-np.roll(p, 1, 0)), (np.roll(p, -1, 1)-np.roll(p, 1, 1))
    s = np.sqrt((gx**2+gy**2).mean())
    vx, vy = curl*gy/s, 1-curl*gx/s
    length = np.sqrt(vx**2+vy**2)+1e-6
    return vx/length, vy/length


def rank(img, gamma=1.):
    flat = np.argsort(np.argsort(img, axis=None))/(N*N-1)
    return flat.reshape(N, N)**gamma


vx, vy = flow(7, .42)


def warped(img, dx, dy):
    X, Y = np.meshgrid(np.arange(N, dtype=float), np.arange(N, dtype=float))
    return sample(img, X+dx, Y+dy)


def web(low, high, width, bend):
    """雑音が 0 を横切る所だけを線にする。線どうしが枝分かれし、つながって網になる。"""
    n = warped(noise(low, high, 1.5, 2.3), bend*noise(2, 8, 1.6), .6*bend*noise(2, 8, 1.6))
    gy, gx = (np.roll(n, -1, 0)-np.roll(n, 1, 0))/2, (np.roll(n, -1, 1)-np.roll(n, 1, 1))/2
    d = np.abs(n)/np.sqrt(gx**2+gy**2+.012**2)            # 線までのおよその距離（画素）
    w = width*(.35+1.3*rank(noise(3, 12, 1.2)))           # 太さは場所で変わる
    return np.exp(-(d/w)**1.3) + .30*np.exp(-d/(w*3.6))   # 芯と、まわりの淡い光


rng.normal(size=(2, N, N))                                 # 乱数の順を保ち、下の3つの模様を変えない
vx2, vy2 = flow(5, .5)
g = rank(streaks(noise(3, 22, .9), vx2, vy2, 150))
b = rank(streaks(noise(3, 48, 1.35), vx, vy, 40))
a = rank(noise(2, 14, 1.7))

live = lambda: .10+.90*rank(noise(2, 8, 1.4))**1.4        # 筋の強さもむらにし、途切れさせる
r = web(3, 9, 7., 30)*live() + .8*web(5, 17, 5., 24)*live() + .35*web(10, 28, 3.6, 14)*live()
r = np.clip(r/np.percentile(r, 99.3), 0, 1)

pixels = np.stack([r, g, b, a], -1)[::-1].astype(np.float32)
img = bpy.data.images.new("flame", N, N, alpha=True, is_data=True)
img.alpha_mode = "CHANNEL_PACKED"
img.pixels.foreach_set(pixels.ravel())
img.file_format = "TARGA_RAW"
img.filepath_raw = str(OUT)
img.save()
if "--preview" in __import__("sys").argv:
    view = np.concatenate([np.repeat(c[..., None], 3, 2) for c in (r, g, b, a)], 1)[::-2, ::2]
    p = np.concatenate([view, np.ones(view.shape[:2]+(1,))], -1).astype(np.float32)
    q = bpy.data.images.new("p", p.shape[1], p.shape[0])
    q.pixels.foreach_set(p.ravel())
    q.file_format = "PNG"
    q.filepath_raw = __import__("sys").argv[-1]
    q.save()
