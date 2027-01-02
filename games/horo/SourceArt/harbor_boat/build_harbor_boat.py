"""港の小さな帆船 SM_HarborBoat、港の者たち SM_HarborFolk1〜4、桟橋の板や杭や木箱を作る。ヤドカリの場面 L_WreckHermit で使う。

  blender -b --factory-startup -P build_harbor_boat.py      （harbor_*.fbx と preview_harbor_boat.png ができる）
船は長さ 600、幅 190、船べりの高さ 180cm。船首が +X、上が +Z、原点は船体の真ん中（ヤドカリの ThrowShip の値と同じ）。帆柱はその外へ出る。
頂点カラーと UV の約束はヤドカリと同じ（R=面ごとの乱数で縁だけ 1、G=灰、B=すき間の暗がり。UV は 100cm で 1、木目は U）。材質はヤドカリの M_Hermit_Wood、_Sail を使う。
"""
import math
import os
import random
import sys
import bpy
import bmesh
from mathutils import Vector as V

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(5)
WOOD, SAIL, FOLK = "M_Hermit_Wood", "M_Hermit_Sail", "M_HarborFolk"


class Kit:
    def __init__(self):
        self.f = []                                                  # (点, 材質, 色, UV)

    def face(self, pts, mat, r=None, b=0., grain=None, off=None, out=None):
        pts = [V(p) for p in pts]
        n = (pts[1]-pts[0]).cross(pts[2]-pts[0]) if len(pts) == 3 else (pts[2]-pts[0]).cross(pts[3]-pts[1])
        if n.length < 1e-4:
            return
        n.normalize()
        if out is not None and n.dot(V(out)) < 0:                    # 外を向ける
            pts, n = pts[::-1], -n
            b = b[::-1] if isinstance(b, (list, tuple)) else b
        g = V(grain or (1, 0, 0))
        g = g-n*g.dot(n)
        g = g.normalized() if g.length > .05 else n.orthogonal().normalized()
        h, off = n.cross(g), off or (rng.random()*9, rng.random()*9)
        b = b if isinstance(b, (list, tuple)) else [b]*len(pts)
        self.f.append((pts, mat, (rng.random()*.9 if r is None else r, 0.), b, [(p.dot(g)/100+off[0], p.dot(h)/100+off[1]) for p in pts]))

    def beam(self, a, b, hx, hy, up=(0, 0, 1), taper=1., mat=WOOD, sides=4):
        a, b = V(a), V(b)
        d = (b-a).normalized()
        s = d.cross(V(up)).normalized()
        t = s.cross(d)
        ring = lambda c, k: [c+s*(math.cos(q)*hx*k*1.414 if sides == 4 else math.cos(q)*hx*k)+t*(math.sin(q)*hy*k*1.414 if sides == 4 else math.sin(q)*hy*k) for q in [math.tau*(i+.5)/sides for i in range(sides)]]
        A, B, o = ring(a, 1.), ring(b, taper), (rng.random()*9, rng.random()*9)
        for i in range(sides):
            j = (i+1) % sides
            self.face([A[i], A[j], B[j], B[i]], mat, None, 0., d, o, (A[i]+A[j]-a*2))
        self.face(A, mat, .9, .2, s, None, -d)
        self.face(B, mat, .9, 0., s, None, d)

    def done(self, name):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        uv, col = bm.loops.layers.uv.new("UVMap"), bm.loops.layers.float_color.new("Col")
        mats = []
        for pts, mat, (r, g), b, st in self.f:
            if mat not in mats:
                mats.append(mat)
            f = bm.faces.new([bm.verts.new(p) for p in pts])
            f.material_index = mats.index(mat)
            for l, t, k in zip(f.loops, st, b):
                l[uv].uv, l[col] = t, (r, g, k, 1.)
        bm.to_mesh(me)
        for m in mats:
            me.materials.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        return ob


def boat():
    k, N, P = Kit(), 14, 7
    S = [-1+2*i/N for i in range(N+1)]
    wide = lambda s: 93*(1-abs(s)**2.7)**.62
    rim = lambda s: 52+38*abs(s)**2.4
    keel = lambda s: -90+34*abs(s)**3.4

    def skin(s, t, out=0.):
        """s = 船尾 -1 → 船首 1、t = 竜骨 0 → 船べり 1"""
        a = t*math.pi/2
        y = (wide(s)+out)*math.sin(a)**.72 if t > 0 else 0.
        return V((s*292*(1+.03*t), y, keel(s)+(rim(s)-keel(s))*(1-math.cos(a)**.9 if t < 1 else 1.)*.55+(rim(s)-keel(s))*t*.45))
    for side in (1, -1):
        m = lambda p: V((p.x, p.y*side, p.z))
        mid = lambda q: V((0, q.y, q.z-60 if abs(q.y) > 8 else -50))
        for j in range(P):
            t0, t1 = j/P, (j+1)/P
            o, cut = (rng.random()*9, rng.random()*9), rng.randrange(3, N-3)
            r = rng.random()*.9
            for i in range(N):
                if i == cut:                                         # 板の継ぎ目
                    o, r = (rng.random()*9, rng.random()*9), rng.random()*.9
                a, b = S[i], S[i+1]
                lo = lambda s: m(skin(s, t0, 4.5) + V((0, 0, -2 if j else 0)))
                k.face([lo(a), lo(b), m(skin(b, t1)), m(skin(a, t1))], WOOD, r, [0., 0., .45, .45], (1, 0, 0), o, mid(lo(a)))
                if j:
                    k.face([m(skin(a, t0)), m(skin(b, t0)), lo(b), lo(a)], WOOD, 1., .35, out=(0, 0, -1))
                k.face([m(skin(a, t1, -5)), m(skin(b, t1, -5)), m(skin(b, t0, -5)), m(skin(a, t0, -5))], WOOD, r*.6, .35, (1, 0, 0), o, -mid(lo(a)))
        for i in range(N):                                           # 船べりの笠木
            a, b = m(skin(S[i], 1.)), m(skin(S[i+1], 1.))
            k.beam(a+V((0, -2*side, 2)), b+V((0, -2*side, 2)), 6.5, 3.5)
        for i in range(2, N-1, 2):                                   # 肋骨
            for j in range(1, P):
                k.beam(m(skin(S[i], j/P, -7)), m(skin(S[i], (j+1)/P, -7)), 3.2, 3., (1, 0, 0))
    for i in range(N):                                               # 竜骨と、両端の柱
        k.beam((S[i]*292, 0, keel(S[i])-4), (S[i+1]*292, 0, keel(S[i+1])-4), 5, 8)
    for e in (1, -1):
        k.beam((e*289, 0, keel(1.)-10), (e*303, 0, rim(1.)+(44 if e > 0 else 18)), 7, 8, (1, 0, 0), .8)
    for j in range(7):                                               # 床板と腰かけ
        y = (j-3)*17
        k.beam((-(150-abs(y))+rng.uniform(-9, 9), y, -42), (150-abs(y)+rng.uniform(-9, 9), y, -42), 7.8, 2)
    for s in (-.52, .02, .5):
        k.beam((s*292, -wide(s)*.93, 18), (s*292, wide(s)*.93, 18), 13, 3)
    # 帆柱、帆げた、たたみかけの帆
    k.beam((40, 0, -60), (30, 0, 330), 7.5, 7.5, (1, 0, 0), .62, sides=7)
    a, b = V((36, -128, 262)), V((30, 122, 288))
    k.beam(a, b, 4.5, 4.5, taper=.7, sides=6)
    n, rows = 12, 5
    drop = [(.62+.30*math.sin(i*1.7)+.14*math.sin(i*4.1)) for i in range(n+1)]
    P2 = [[a.lerp(b, .05+.9*i/n)+V((6+34*math.sin(math.pi*min(1., j/rows*.9))*(.6+.4*math.sin(i*1.1)), rng.uniform(-3, 3), -4-j/rows*205*drop[i])) for j in range(rows+1)] for i in range(n+1)]
    for i in range(n):
        for j in range(rows):
            q = [P2[i][j], P2[i+1][j], P2[i+1][j+1], P2[i][j+1]]
            for t in ((0, 1, 2), (0, 2, 3)):
                k.face([q[v] for v in t], SAIL, None, .0, (0, 0, 1))
    for i in range(0, n+1, 2):                                       # 帆をしばる綱と、張り綱
        c = a.lerp(b, .05+.9*i/n)
        k.beam(c+V((0, -2.5, 0)), c+V((0, 2.5, 0)), 7, 7, mat=SAIL, sides=6)
    for p in ((286, 0, 92), (-280, 0, 78), (20, 90, 54), (20, -90, 54)):
        k.beam((31, 0, 318), p, 1.1, 1.1, mat=SAIL)
    return k.done("SM_HarborBoat")


def folk(i):
    """逃げおくれた港の者たち。遠くに置く影役なので、体と頭と耳だけの丸い形"""
    k, tint = Kit(), (.12, .38, .62, .86)[i]
    tall, fat, ears = ((92, 25, "long"), (66, 30, "round"), (112, 27, "point"), (54, 21, "long"))[i]

    def lathe(c, prof, sides=9, squash=1.):
        rings = [[V((c[0]+math.cos(q)*r*squash, c[1]+math.sin(q)*r, c[2]+z)) for q in [math.tau*s/sides+.2*j for s in range(sides)]] for j, (r, z) in enumerate(prof)]
        for a, b in zip(rings, rings[1:]):
            for s in range(sides):
                t = (s+1) % sides
                k.face([a[s], a[t], b[t], b[s]], FOLK, tint+rng.uniform(-.05, .05), out=a[s]+a[t]-V((c[0], c[1], a[s].z))*2)
        k.face(rings[-1], FOLK, tint, out=(0, 0, 1))
    h = tall
    lathe((0, 0, 0), [(fat*.75, 0), (fat, h*.16), (fat*.92, h*.36), (fat*.55, h*.55), (fat*.2, h*.60)])
    lathe((3, 0, h*.50), [(fat*.3, 0), (fat*.74, h*.10), (fat*.80, h*.24), (fat*.55, h*.38), (fat*.12, h*.44)])
    for e in (1, -1):
        q = V((0, e*fat*.42, h*.86))
        if ears == "long":
            k.beam(q, q+V((-8, e*7, h*.40)), fat*.16, fat*.10, (1, 0, 0), .4, FOLK, 5)
        elif ears == "point":
            k.beam(q, q+V((-3, e*6, h*.19)), fat*.20, fat*.14, (1, 0, 0), .05, FOLK, 5)
        else:
            lathe((0, e*fat*.58, h*.80), [(1, 0), (fat*.3, 4), (fat*.3, 10), (2, 15)], 6, .5)
        k.beam((6, e*fat*.8, h*.42), (20, e*fat*.9, h*.30), fat*.16, fat*.16, taper=.6, mat=FOLK, sides=5)      # 手
        lathe((6, e*fat*.45, -2), [(fat*.34, 0), (fat*.36, 6), (fat*.1, 11)], 7)
        k.face([(fat*.60+3, e*fat*.30-3, h*.74), (fat*.60+3, e*fat*.30+3, h*.74), (fat*.58+3, e*fat*.30+3, h*.79), (fat*.58+3, e*fat*.30-3, h*.79)], FOLK, 1., out=(1, 0, 0))      # 目
    return k.done(f"SM_HarborFolk{i+1}")


def parts():
    """桟橋の板（長さは Y）、杭、長い梁（長さは X）、木箱。原点はそれぞれの真ん中"""
    k = Kit()
    k.beam((0, -107, 0), (0, 107, 0), 9.4, 3.5)
    yield "plank", k.done("SM_HarborPlank")
    k = Kit()
    k.beam((0, 0, -85), (0, 0, 85), 13.5, 13.5, (1, 0, 0), .94, sides=9)
    yield "pile", k.done("SM_HarborPile")
    k = Kit()
    for i in range(3):
        k.beam((-310+i*207, 0, 0), (-104+i*207, 0, 0), 8, 7)
    yield "beam", k.done("SM_HarborBeam")
    k = Kit()
    for d, t in (((1, 0, 0), (0, 1, 0)), ((-1, 0, 0), (0, 1, 0)), ((0, 1, 0), (1, 0, 0)), ((0, -1, 0), (1, 0, 0)), ((0, 0, 1), (1, 0, 0))):
        d, t = V(d), V(t)
        up = d.cross(t)
        for i in range(4):
            c = d*44+up*(i-1.5)*21
            k.beam(c-t*44, c+t*44, *((9.9, 2) if abs(d.cross(up).dot(t)) > .5 else (9.9, 2)), up=d)
        for e in (1, -1):
            k.beam(d*47+up*-43+t*e*38, d*47+up*43+t*e*38, 6, 2.5, up=d)
    yield "crate", k.done("SM_HarborCrate")


def export(ob, name):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    tmp = os.path.join(HERE, "_new.fbx")
    bpy.ops.export_scene.fbx(filepath=tmp, use_selection=True, object_types={"MESH"}, axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1., mesh_smooth_type="FACE", colors_type="LINEAR", bake_anim=False)
    os.replace(tmp, os.path.join(HERE, name))


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.scale_length = .01
ob = boat()
print("BOAT", [round(v, 1) for v in ob.dimensions], len(ob.data.polygons))
export(ob, "harbor_boat.fbx")
for i in range(4):
    f = folk(i)
    export(f, f"harbor_folk{i+1}.fbx")
    f.location = (150*i-225, -330, -90)
for i, (n, f) in enumerate(parts()):
    export(f, f"harbor_{n}.fbx")
    f.location = (-380+i*60, 260, 60) if n != "crate" else (330, -260, -40)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
bpy.context.collection.objects.link(cam)
cam.location = (560, -980, 420)
cam.rotation_euler = (V((0, -60, 60))-cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.clip_end = 9999
cam.data.lens = 48
sc.camera = cam
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.show_cavity = sc.display.shading.show_backface_culling = True
sc.render.resolution_x, sc.render.resolution_y = 1200, 800
sc.render.filepath = os.path.join(HERE, "preview_harbor_boat.png")
bpy.ops.render.render(write_still=True)
