"""ヤドカリの場面で使う部品。import_hermit.py のあとに動かす（rebuild_hermit.py が順に動かす）。

  SM_HarborBoat、SM_HarborFolk1〜4  港の小さな帆船と、港の者たち（SourceArt/harbor_boat の FBX）
  M_HarborSea、SM_HarborSea   波の立つ夕方の海。Hole=黒い穴の半径、Ring と Swell=広がる波の半径と高さ、Foam=足もとの泡
  M_DuskSky、M_DuskTown       空と家並み（子狐の場面と同じ作り。写しを自分のフォルダーに作り、Dawn=翼龍の夜明けの光、を足す）
  NS_HermitSplash、NS_HermitWood、NS_HermitMist   水しぶき、木のかけら、穴の黒い霧
"""
import math
import random
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ishigame as im
import import_ryoken as ry
import import_hermit as he
import build_yokuryu_fx as nx
import build_ooinoshishi_fx as bf
import build_kogitsune_fx as kf
import build_kogitsune_scene as bk

M, B, HOUND = u.MaterialShadingModel, u.BlendMode, "/Game/Horo/Ryoken"
SUN = (-.10, -.98, .17)                                            # 夕日のある向き。船腹の穴の側を照らす
WATER, QUAY = 25., 1600.                                           # 水面の高さ、岸壁の X


def clear():
    """古い効果と、それを使う場面を、読みこむ前にファイルごと消す（理由は build_ooinoshishi_fx.py の clear と同じ）"""
    for old in (yo.PROJECT / "Content/Horo/WreckHermit").glob("*"):
        if old.stem.startswith(("NS_", "L_WreckHermit", "LS_WreckHermit")) and not u.find_object(None, f"{he.ROOT}/{old.stem}.{old.stem}"):
            old.unlink()
    u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([he.ROOT], True)


def mesh(file, name, mats):
    kind = u.FBXImportType.FBXIT_STATIC_MESH
    o = yo.props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=kind, import_mesh=True, import_as_skeletal=False, import_animations=False, import_materials=False, import_textures=False)
    yo.props(o.get_editor_property("static_mesh_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False, combine_meshes=True, auto_generate_collision=False, generate_lightmap_u_vs=False, build_nanite=False,
             vertex_color_import_option=u.VertexColorImportOption.REPLACE, normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    m = yo.check(yo.run_import(yo.PROJECT / "SourceArt/harbor_boat" / file, name, o), name)
    for i, slot in enumerate(m.get_editor_property("static_materials")):
        m.set_material(i, yo.check(mats.get(str(slot.material_slot_name)), str(slot.material_slot_name)))
    yo.save(m)


def folk_look():
    """港の者たち。くすんだ毛の色を、1体ずつ変える。R=1 は目"""
    g = yo.Graph("M_HarborFolk", shading_model=M.MSM_DEFAULT_LIT)
    g.out(g.custom("""
float3 c = R < .25 ? float3(.19, .165, .145) : R < .5 ? float3(.125, .085, .060) : R < .74 ? float3(.085, .100, .125) : float3(.26, .225, .185);
return R > .97 ? .004 : c*(.8+frac(R*41.)*.4);""", 3, R=(g.node("VertexColor"), "R")), "BASE_COLOR")
    g.out(g.param("Roughness", .9), "ROUGHNESS")
    g.out(g.param("Specular", .15), "SPECULAR")
    return g.done(skeletal=False)


# 波の高さ。頂点を動かす所と、面の向きを求める所で、同じ式を使う
WAVE = """
struct Water {
  float2 C; float Hole, Ring, Swell, T;
  float h(float2 p) {
    float w = sin(dot(p, float2(.0062, .0040))+T*1.15)*7. + sin(dot(p, float2(-.0055, .0118))+T*1.7)*4.5 + sin(dot(p, float2(.0210, .0090))+T*2.5+sin(p.y*.004)*2.)*2.4 + sin(dot(p, float2(-.019, .031))-T*3.1)*1.2;
    float r = length(p-C), edge = smoothstep(9000., 2500., r);
    w = w*edge + Swell*exp(-pow((r-Ring)/170., 2.)) + saturate(Hole/250.)*26.*exp(-pow((r-Hole*1.16)/90., 2.))*(.7+.5*sin(atan2(p.y-C.y, p.x-C.x)*5.+T*5.));
    return w - saturate(Hole/250.)*330.*pow(smoothstep(Hole*1.10+1., Hole*.10, r), 1.4);
  }
} W; W.C = Centre.xy; W.Hole = Hole; W.Ring = Ring; W.Swell = Swell; W.T = Time;
"""
KNOBS = dict(Centre=(0., 0., 0.), Hole=0., Ring=0., Swell=0.)


def sea():
    g = yo.Graph("M_HarborSea", shading_model=M.MSM_UNLIT)
    g.out(g.custom(bk.DUSK + WAVE + """
float3 v = P-Eye; float far = length(v); v /= far;
float2 p = P.xy; float e = 9.;
float h0 = W.h(p), hx = W.h(p+float2(e, 0)), hy = W.h(p+float2(0, e));
float2 q = p*.0021, q2 = float2(q.x*.35+q.y*.94, -q.x*.94+q.y*.35);
#define RIP(k) (Texture2DSample(Tex, TexSampler, (k)+float2(.021, .030)*Time).a + Texture2DSample(Tex, TexSampler, (k).yx*2.3-float2(.034, .019)*Time).a*.55)
float k = .006, n0 = RIP(q), near = smoothstep(7000., 900., far);
float2 rip = float2(n0-RIP(q+float2(k, 0)), n0-RIP(q+float2(0, k)))*lerp(.25, 1.05, near);
float3 N = normalize(float3((h0-hx)/e+rip.x, (h0-hy)/e+rip.y, 1.));
float f = .03+.74*pow(1.-saturate(dot(N, -v)), 4.);
float3 R = reflect(v, N); R.z = abs(R.z)+.02;
float3 up = lerp(AIR(R), lerp(High, DarkHigh, Night), smoothstep(0., .6, R.z));
float3 deep = lerp(float3(.018, .050, .068), float3(.006, .012, .024), Night);
float3 c = lerp(deep*(1.+.05*h0), up, f);
c += Gold*pow(saturate(dot(R, S)), 90.)*2.2*(1.-Night);
// 泡。足もと、広がる波の頭、穴のふち、岸壁
float2 d = p-Centre.xy; float r = length(d), a = atan2(d.y, d.x)+Hole*.0006*Time*6.+(Hole > 1. ? 260./max(r, 60.)*2.2 : 0.);
float2 s = lerp(p*.0052, float2(a*1.6, r*.0042+Time*.16), step(1., Hole)*smoothstep(Hole*2.2, Hole*1.3, r));
float m = Texture2DSample(Tex, TexSampler, s).a*.6+Texture2DSample(Tex, TexSampler, s*3.1+Time*.02).a*.4;
float amt = Foam*smoothstep(740., 300., r)*.36 + saturate(Swell/40.)*exp(-pow((r-Ring+40.)/120., 2.))*.50 + saturate(Hole/250.)*smoothstep(Hole*2., Hole*1.02, r)*.60 + smoothstep(Quay-170., Quay-10., p.x)*.34 + saturate((h0-7.)*.02)*.25;
float foam = smoothstep(1.-amt, 1.22-amt, m+.34)*lerp(.5, 1., near);
c = lerp(c, lerp(float3(.50, .47, .50), float3(.06, .08, .13), Night)*(1.+Dawn*.9)*lerp(.7, 1.15, m), foam*.85);
c *= 1.-.45*Foam*smoothstep(560., 160., r);                          // 巨体の影
// 黒い穴。光を返さない
return c*lerp(1., smoothstep(Hole*.78, Hole*1.02, r), saturate(Hole/60.));""", 3, P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"), Time=g.node("Time"), Tex=im.tex(g, he.SHARED + "/T_YokuryuFlame"), Night=0., Foam=0., Quay=QUAY, High=(.150, .165, .290), DarkHigh=(.0085, .0125, .036), **KNOBS, **bk.AIR), "EMISSIVE_COLOR")
    g.out(g.custom(WAVE + "return float3(0, 0, W.h(P.xy));", 3, P=g.node("WorldPosition"), Time=g.node("Time"), **KNOBS), "WORLD_POSITION_OFFSET")
    mat = g.done(skeletal=False)

    def line(a, b):
        mid = [a+i*50. for i in range(int((b-a)/50)+1)]
        far = [90.*1.38**i for i in range(15)]
        run = [sum(far[:i+1]) for i in range(15)]
        return [a-v for v in run[::-1]] + mid + [b+v for v in run]
    xs, ys = line(-1300, 1650), line(-1500, 1700)
    w = len(xs)
    kf.build("SM_HarborSea", "Sea", mat, [((x, y, 0.), (0., 0.)) for y in ys for x in xs], [t for j in range(len(ys)-1) for i in range(w-1) for a in [j*w+i] for t in ((a, a+w, a+w+1), (a, a+w+1, a+1))])


def stone():
    """岸壁と広場の石。上の面は敷石、横の面は積んだ石。水ぎわは濡れて暗い"""
    g = yo.Graph("M_HarborStone", shading_model=M.MSM_DEFAULT_LIT)
    c = g.custom("""
float3 w = abs(N); float2 q = w.z > .6 ? P.xy*float2(.017, .026) : (w.x > w.y ? P.yz : P.xz)*float2(.0085, .022);
float row = floor(q.y); q.x += frac(row*.37)*1.7+row*.5; float2 id = float2(floor(q.x), row), f = frac(q);
float s = frac(sin(dot(id, float2(12.99, 78.23)))*43758.5), s2 = frac(s*57.3);
float far = distance(P, Eye), near = smoothstep(4200., 900., far);
float2 e = min(f, 1.-f)*float2(1.4, 1.); float gap = smoothstep(.02, .075, min(e.x, e.y)+(s2-.5)*.02);
float4 t = Texture2DSample(Rock, RockSampler, q*.55+s*3.);
float wet = smoothstep(.36, .56, Texture2DSample(Tex, TexSampler, P.xy*.0013).a);
Normal = normalize(float3((t.rg-.5)*.7*near+(float2(s, s2)-.5)*.10, 1.));
Rough = lerp(.92, .62, wet*gap); Spec = lerp(.12, .24, wet);
float3 c = lerp(float3(.105, .100, .100), float3(.255, .240, .225), saturate(s*.55+t.b*.55))*lerp(1., .62, wet);
c = lerp(c*.28, c, lerp(.82, gap, near));
return c*lerp(.45, 1., smoothstep(20., 52., P.z+(s-.5)*14.));""", 3, extra=[("Normal", 3), ("Rough", 1), ("Spec", 1)], P=g.node("WorldPosition"), N=g.node("VertexNormalWS"), Eye=g.node("CameraPositionWS"), Tex=im.tex(g, he.SHARED + "/T_YokuryuFlame"), Rock=g.node("TextureObject", texture=u.load_asset(oo.ROOT + "/T_BoarRock")))
    for pin, out in (("", "BASE_COLOR"), ("Normal", "NORMAL"), ("Rough", "ROUGHNESS"), ("Spec", "SPECULAR")):
        g.out((c, pin) if pin else c, out)
    return g.done(skeletal=False)


def town(mat, light):
    """広場の奥の家並み。海（-X）を向く。窓の明かりは淡い金色"""
    rng, P, T, LP, LT = random.Random(8), [], [], [], []

    def face(q, uv):
        i = len(P)
        P.extend((p, uv) for p in q)
        T.extend(((i, i+1, i+2), (i, i+2, i+3)))

    def lamp(p, r, h, kind, seed):
        i = len(LP)
        LP.extend(((p[0], p[1]+a*r, p[2]+b*h), (kind+(.999 if a > 0 else .001), seed+(.998 if b > 0 else .002))) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        LT.extend(((i, i+2, i+1), (i, i+3, i+2)))
    for row, (x0, z0, n, slope) in enumerate(((4300, 50, 19, 0.), (5100, 210, 19, 0.), (6000, 420, 21, 0.), (4000, 50, 7, 1.))):
        for k in range(n):
            y = (k-(n-1)/2)*(390+row*45)+rng.uniform(-50, 50) if not slope else 2350+k*40      # 最後の列は、広場の左の奥を閉じる
            x, w, d, h, roof = x0-slope*k*400+rng.uniform(-110, 110), rng.uniform(150, 205), 150, rng.uniform(300, 520), rng.uniform(130, 210)
            yaw, tint = rng.uniform(-.12, .12)+slope*1.45, rng.uniform(.03, .97)
            c, s = math.cos(yaw), math.sin(yaw)
            at = lambda px, py, pz: (x+px*c-py*s, y+px*s+py*c, z0+pz)
            low = [at(a*d, b*w, -260) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            up = [at(a*d, b*w, h) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            for i in range(4):
                face((low[(i+1) % 4], low[i], up[i], up[(i+1) % 4]), (tint, 0.))
            e = [at(a*d*1.16, b*w*1.10, h-14) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            r0, r1, uv = at(0, -w*1.10, h+roof), at(0, w*1.10, h+roof), (1+rng.uniform(.05, .95), 0.)
            for q in ((e[3], e[0], r0, r1), (e[1], e[2], r1, r0), (e[0], e[1], r0, r0), (e[2], e[3], r1, r1)):
                face(q, uv)
            for m in range(rng.randint(1, 3)):
                lamp(at(-d-4, rng.uniform(-.7, .7)*w, rng.choice((.32, .66))*h), 24, 34, 0, rng.randint(1, 60))
            if k % 2 == 0:
                lamp(at(-d-60, w*.9, 210), 110, 110, 1, rng.randint(1, 60))
    kf.build("SM_HarborTown", "Town", mat, P, T)
    kf.build("SM_HarborLamps", "Lamps", light, LP, LT)


def splash():
    hound = lambda n: u.load_asset(f"{HOUND}/{n}")
    ry.instance("M_HermitSpray", hound("M_HoundDust"), dict(Shade=(.235, .260, .320), Lit=(.640, .610, .610)))
    ry.instance("M_HermitDrop", hound("M_HoundFleck"), dict(Shade=(.300, .330, .390), Lit=(.800, .760, .740)))
    ry.instance("M_UroMist", u.load_asset(oo.ROOT + "/M_UroMist"), {})                       # stream は、この名前の材質を自分のフォルダーから使う
    knobs = lambda: bf.knobs(Burst=0., Rate=0., Size=1.)
    nx.begin("NS_HermitSplash")
    knobs()
    bf.thrown("Column", 46, (.7, 1.7), (50., 170.), (260., 1050.), (0., 0., 1.), 26., -760., .55, 60., floor=False, look="M_HermitSpray")
    bf.thrown("Skirt", 40, (.6, 1.5), (60., 190.), (260., 720.), (0., 0., 1.), 78., -520., 1.3, 70., floor=False, look="M_HermitSpray")
    bf.thrown("Drops", 240, (.8, 1.9), (2.5, 9.), (350., 1350.), (0., 0., 1.), 42., -980., .22, 60., floor=False, look="M_HermitDrop")
    yo.save(yo.existing("NS_HermitSplash"))
    rng, pts, tris = random.Random(3), [], []
    ring = lambda x, k: [(x+rng.uniform(-9, 9), y*k, z*k) for y, z in ((-5, -1.6), (5, -1.6), (5, 1.6), (-5, 1.6))]
    a, b = ring(-32, .7), ring(32, .55)
    for q in [(a[i], a[(i+1) % 4], b[(i+1) % 4], b[i]) for i in range(4)] + [a[::-1], b]:
        i = len(pts)
        pts += [(p, (p[0]/100, (p[1]+p[2])/100)) for p in q]
        tris += [(i, i+2, i+1), (i, i+3, i+2)]
    kf.build("SM_HermitSplinter", "Wood", u.load_asset("/Game/Horo/Kurage/M_KurageWood"), pts, tris)
    nx.begin("NS_HermitWood")
    knobs()
    bf.thrown("Bits", 60, (1.4, 2.6), (.25, 1.15), (250., 1150.), (0., 0., 1.), 52., -980., .18, 70., mesh=True, floor=False, stone="SM_HermitSplinter")
    bf.thrown("Dust", 14, (.5, 1.3), (60., 150.), (120., 420.), (0., 0., 1.), 75., -60., 1.9, 60., floor=False, look="M_HermitSpray")
    yo.save(yo.existing("NS_HermitWood"))
    nx.begin("NS_HermitMist")
    bf.knobs(Corruption=1., Size=1., Sink=1., Life=1.)
    bf.stream("Mist", 13., (1.4, 2.8), (26., 64.), (14., 48.), (0., -1., 0.), 22., -46., .8, 16., 16., .2)
    yo.save(yo.existing("NS_HermitMist"))


def main():
    with he.home():
        clear()
        mats = {n: yo.check(yo.existing(n), n) for n in ("M_Hermit_Wood", "M_Hermit_Sail")} | {"M_HarborFolk": folk_look()}
        mesh("harbor_boat.fbx", "SM_HarborBoat", mats)
        for i in range(4):
            mesh(f"harbor_folk{i+1}.fbx", f"SM_HarborFolk{i+1}", mats)
        for n in ("plank", "pile", "beam", "crate"):
            mesh(f"harbor_{n}.fbx", "SM_Harbor" + n.capitalize(), mats)
        old = bk.DUSK, bk.AIR
        bk.DUSK = old[0].replace("#define AIR(d) ", "#define AIR(d) Dawn*float3(.95, .40, .15)*exp(-abs(d.z)*3.2) + ")
        bk.AIR = {**old[1], "Sun": SUN, "Dawn": 0., "Gold": (1.06, .66, .33), "Pink": (.50, .315, .315)}
        try:
            ry.instance("MI_HarborSky", bk.sky(), dict(High=(.150, .165, .290), CloudNear=(.86, .52, .38), CloudFar=(.345, .255, .330)))
            sea()
            town(bk.plain(), bk.lamps())
        finally:
            bk.DUSK, bk.AIR = old
        stone()
        splash()
    u.log("HORO_HERMIT_FX_OK")


if __name__ == "__main__":
    main()
