"""コンセプト用の立体ラフを描画する。

  blender -b --factory-startup --python assets/models/concepts/render_concepts.py -- [名前 ...]

名前を省くと全種。preview/<名前>.png（斜め前）と preview/side/<名前>.png（横・同じ縮尺）を出力する。
"""

import os
import sys
import time
import traceback

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import creatures  # noqa: E402
import sculpt  # noqa: E402

OUT = os.path.join(HERE, "preview")
BG = {"animal": "#e9ece4", "monster": "#d9d6e0"}
PPM = 200            # 大きさ比較の縮尺 px/m
os.makedirs(os.path.join(OUT, "side"), exist_ok=True)


def main():
    want = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    failed = []
    for kind, table in (("animal", creatures.ANIMALS), ("monster", creatures.MONSTERS)):
        for name, fn in table:
            if want and name not in want:
                continue
            t = time.time()
            try:
                bg = BG[kind]
                sc, cam = sculpt.setup(bg)
                c, az, el = fn()
                a = np.radians(az)
                to_cam = np.array([np.sin(a), -np.cos(a), 0])
                left = -np.array([np.cos(a), np.sin(a), 0])
                c.build(to_cam * 0.75 + left * 0.55 + np.array([0, 0, 1.0]), bg)
                sculpt.add_mesh(name, c.V, c.F, c.C)
                g = sculpt.add_mesh("ground", *c.ground)
                res = (1000, 900)
                sc.render.resolution_x, sc.render.resolution_y = res
                sculpt.aim(cam, c.V, az, el, res)
                sc.render.filepath = os.path.join(OUT, name + ".png")
                bpy.ops.render.render(write_still=True)
                g.hide_render = True
                sc.render.film_transparent = True
                w = int(np.ptp(c.V[:, 1]) * PPM) + 12
                h = int(np.ptp(c.V[:, 2]) * PPM) + 12
                sc.render.resolution_x, sc.render.resolution_y = w, h
                sculpt.aim(cam, c.V, 90, 0, (w, h), persp=False, ppm=PPM)
                sc.render.filepath = os.path.join(OUT, "side", name + ".png")
                bpy.ops.render.render(write_still=True)
                d = np.ptp(c.V, axis=0)
                print(f"DONE {name} {time.time() - t:.1f}s tris={len(c.F)} W{d[0]:.2f} L{d[1]:.2f} H{d[2]:.2f}", flush=True)
            except Exception:
                traceback.print_exc()
                failed.append(name)
    print("FAILED" if failed else "ALL_OK", failed)


main()
