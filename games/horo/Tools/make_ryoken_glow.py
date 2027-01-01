"""弱点の割れ目（右の前足）の、中心の点と太さを ryoken.blend から求めて glow_ryoken.py に書く。割れ目の形を変えたときだけ動かす。

blender -b --factory-startup SourceArt/ryoken/ryoken.blend -P Tools/make_ryoken_glow.py   （.blend は読むだけ）
"""
import collections
from pathlib import Path
import bpy
import numpy as np

ob = max((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: len(o.data.polygons))
m = ob.data
slot = [x.name for x in m.materials].index("M_Hound_Crack")
at = np.array([v.co[:] for v in m.vertices])*(1, -1, 1)              # UE の向きへ
faces = [list(p.vertices) for p in m.polygons if p.material_index == slot]
faces = [f for f in faces if at[f][:, 0].mean() < -5 and 6 < at[f][:, 1].mean() < 60 and at[f][:, 2].mean() < 94]
count = collections.Counter(tuple(sorted(e)) for f in faces for e in zip(f, f[1:]+f[:1]))
rim = np.array([at[list(e)] for e, n in count.items() if n == 1])
rng, points = np.random.default_rng(3), []
for f in faces:
    for k in range(1, len(f)-1):
        a, b, c = at[f[0]], at[f[k]], at[f[k+1]]
        n = int(np.linalg.norm(np.cross(b-a, c-a))*.5*14)+2
        u, v = rng.random((2, n))
        flip = u+v > 1
        u[flip], v[flip] = 1-u[flip], 1-v[flip]
        points.append(a + u[:, None]*(b-a) + v[:, None]*(c-a))
points = np.concatenate(points)
a, d = rim[:, 0], rim[:, 1]-rim[:, 0]
t = np.clip(((points[:, None]-a)*d).sum(-1)/np.maximum((d*d).sum(-1), 1e-9), 0, 1)
wide = np.linalg.norm(points[:, None]-a-t[..., None]*d, axis=-1).min(1)
picked = []
for i in np.argsort(-wide):
    if wide[i] < .12 or len(picked) == 220:
        break
    if all(np.linalg.norm(points[i]-p) > .75*r for p, r in picked):
        picked.append((points[i], wide[i]))
rows = [f"({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f}, {r:.2f})" for p, r in sorted(picked, key=lambda q: -q[0][2])]
text = '"""make_ryoken_glow.py が書く。手で直さない。割れ目の中心の x, y, z と、縁までの幅（UE の向き、cm）"""\nGLOW = [\n'
text += "".join("    " + ", ".join(rows[i:i+6]) + ",\n" for i in range(0, len(rows), 6)) + "]\n"
(Path(__file__).resolve().parent / "glow_ryoken.py").write_text(text, encoding="utf-8", newline="\n")
print("GLOW", len(faces), len(rows), "width", wide.max(), np.percentile([r for _, r in picked], [10, 50, 90]))
