"""子狐との別れの場面 L_Kogitsune を作り直す。build_kogitsune_lookdev.py のあとに動かす（rebuild_kogitsune.py が順に動かす）。

2章の終わり、町はずれの丘の道。KogitsuneFollows から KogitsuneWaves まで。夕方から夜へ変わる。
子狐が坂を走ってくる → 話す → ユウの小さな声（間だけ）→ 耳がぴんと立ち、何も言わずに見つめる → 手を振る → 遠ざかるユウの肩ごしに、まだ振っている（約15秒）
時間は場面の初めからのコマ（30fps）。子狐は原点で +Y を向く。-Y は下り坂の先の海と港、ユウは +Y へ帰る。ホロは出さない。ユウの人形（石亀の場面のもの）は読むだけで使う。
"""
import json
import math
import random
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ishigame as im
import import_kogitsune as ko
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look
import build_ooinoshishi_scene as film
import build_kogitsune_fx as kf
import build_kogitsune_lookdev as kl

M, B = u.MaterialShadingModel, u.BlendMode
check, props, steps, LINEAR = yo.check, yo.props, ak.steps, ak.LINEAR
FOX = json.loads((yo.PROJECT / "SourceArt/kogitsune/anim_kogitsune_events.json").read_text(encoding="utf-8"))
WAVE = FOX["EarsUpWave"]["events"]
YUU = "/Game/Horo/Ishigame/"
SIZE = im.YUU_CM/im.BOY_CM

STOP = 64                                                         # 子狐がユウの前に着く
VOICE = STOP + 60                                                 # 話し終わり、ユウが小さな声で言う
EARS = VOICE + 32                                                 # 耳が立ち始める
FACE = EARS + 7                                                   # 顔の寄り
AGAIN = EARS + 62                                                 # 見つめる間をのばす。ほとんど動かない所なので、20コマ前の姿へ混ぜて戻す
ON = AGAIN - 40                                                   # このあとの EarsUpWave の 0 コマ目にあたる場面のコマ
HAND = ON + 84                                                    # 前足を上げる所の引き
LOOP = ON + WAVE["loop_end"]
SPAN = WAVE["loop_end"] - WAVE["loop_start"]
LEAVE = ON + 148                                                  # 道を帰るユウの肩ごし
END = LEAVE + 128
SPOT = (30., 158.)                                                # ユウの立つ所
SUN = (.80, -.60, .10)                                            # 日の沈む向き
SEA = -500.


# ---------------------------------------------------------------- 丘の形
def road(y):
    """道の真ん中の X。坂の下で右へ曲がる"""
    return .00022*min(0., y+260)**2


def high(x, y):
    """地面の高さ。-Y の坂の下が海"""
    d, off = max(0., -(y+150)), abs(x-road(y))
    z = -(d*d/2800) if d < 490 else -(85.75+.35*(d-490))
    wide = min(1., max(0., (off-95)/160))
    return z + wide*(9+5*math.sin(x*.011+y*.006)+4*math.sin(y*.017-x*.004)) + min(1., max(0., (off-420)/1600))**1.5*190*min(1., max(0., (y+900)/1200)) + max(0., (y-1300)/1000)**2*130


def tilt(y):
    return math.degrees(math.atan((high(0, y+20)-high(0, y-20))/40))


# ---------------------------------------------------------------- 材質。Night = 0 夕方 → 1 夜
DUSK = """
float3 S = normalize(Sun);
#define WARM(d) pow(saturate(dot(normalize(float3(d.xy, 0.) + 1e-4), normalize(float3(S.xy, 0.)))*.5+.5), 3.)
#define AIR(d) lerp(lerp(Pink, Gold, WARM(d)*exp(-max(0., d.z)*9.)), lerp(DarkLow, DarkWarm, WARM(d)), Night)
"""
AIR = dict(Gold=(1.02, .74, .47), Pink=(.56, .345, .395), DarkLow=(.030, .042, .105), DarkWarm=(.120, .088, .160), Sun=SUN)


def sky():
    g = yo.Graph("M_DuskSky", shading_model=M.MSM_UNLIT, two_sided=True)
    g.out(g.custom(DUSK + """
float3 d = normalize(P - float3(0, 0, 60.));
float h = max(0., d.z);
float3 c = lerp(AIR(d), lerp(High, DarkHigh, Night), smoothstep(.0, .62, pow(h, .8)));
// 横に長い雲。日に近い下の面だけ、金と桃色に光る
float2 q = d.xy/(h+.16);
float n = Texture2DSampleLevel(Tex, TexSampler, float2(q.x*.030+q.y*.018, q.y*.11-q.x*.05)*.8, 0).a*.65 + Texture2DSampleLevel(Tex, TexSampler, float2(q.x*.08, q.y*.30)+.4, 0).a*.35;
float cloud = smoothstep(.44, .66, n)*smoothstep(.02, .12, h)*smoothstep(.75, .30, h);
c = lerp(c, lerp(lerp(CloudFar, CloudNear, WARM(d)), DarkLow*.9 + float3(.03, .012, .02)*WARM(d), Night), cloud*.62);
// 沈む日のまわりの淡い明るさ
c += Gold*pow(saturate(dot(d, S)), 60.)*.55*(1.-Night);
// 星
float2 k = d.xy/(d.z+.5)*90.; float2 id = floor(k); float r = frac(sin(dot(id, float2(12.9898, 78.233)))*43758.5453);
float star = step(.955, r)*smoothstep(.16, .04, length(frac(k)-.5-(float2(frac(r*57.), frac(r*131.))-.5)*.6));
c += star*frac(r*917.)*float3(.75, .82, 1.)*smoothstep(.45, 1., Night)*smoothstep(.10, .35, h)*(1.-cloud)*1.1;
// 帰り道の先の丘
float a = atan2(d.y, d.x)/6.2832;
for (int i = 0; i < 2; i++) {
  float2 w = float2(a*(3.+i*2.), .23+i*.31);
  float t = Texture2DSampleLevel(Tex, TexSampler, w, 0).a*.75 + Texture2DSampleLevel(Tex, TexSampler, w*4., 0).a*.25;
  float top = (.115-.035*i)*t*smoothstep(-.25, .35, d.y);
  c = lerp(c, lerp(AIR(d), lerp(Hill, Hill*.16, Night), .45+.25*i), smoothstep(top+.0015, top-.0015, d.z)*step(.004, top));
}
return c;""", 3, P=g.node("WorldPosition"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"), Night=0., High=(.135, .175, .360), DarkHigh=(.0085, .0125, .036), CloudNear=(.98, .66, .50), CloudFar=(.50, .33, .42), Hill=(.10, .105, .15), **AIR), "EMISSIVE_COLOR")
    return g.done(skeletal=False)


def sea():
    g = yo.Graph("M_DuskSea", shading_model=M.MSM_UNLIT)
    g.out(g.custom(DUSK + """
float3 v = P-Eye; float far = length(v); float3 d = v/far; d.z = -d.z;
float2 q = P.xy*.0016;
float2 r1 = float2(q.x*.8-q.y*.6, q.x*.6+q.y*.8), r2 = float2(q.x*.35+q.y*.94, -q.x*.94+q.y*.35);
float n = Texture2DSampleLevel(Tex, TexSampler, r1*float2(.45, 1.) + float2(.010, .016)*Time, 1).a*.55 + Texture2DSampleLevel(Tex, TexSampler, r2*1.7 - float2(.017, .012)*Time, 1).a*.45;
float flat_ = smoothstep(2200., 15000., far);
n = lerp(n, .40, smoothstep(3500., 12000., far));                   // 遠くは模様を消して、くり返しを見せない
float3 c = lerp(lerp(float3(.105, .130, .215), float3(.010, .016, .036), Night), AIR(d), lerp(.25+.5*(n-.3), .92, flat_));
// 日の下にのびる、くだけた光の道
float way = pow(saturate(dot(normalize(d.xy), normalize(S.xy))), 90.);
c += Gold*way*lerp(smoothstep(.46, .60, n), .45, flat_)*lerp(1.1, .55, flat_)*(1.-Night)*.9;
return c;""", 3, P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"), Time=g.node("Time"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"), Night=0., **AIR), "EMISSIVE_COLOR")
    return g.done(skeletal=False)


def soil():
    """土の道と、草の下の地面。UV.x = 道の真ん中からの距離（m）"""
    g = yo.Graph("M_DuskSoil", shading_model=M.MSM_DEFAULT_LIT)
    c = g.custom("""
float2 q = P.xy*.01;
float n = Texture2DSample(Tex, TexSampler, q*.31).a, m = Texture2DSample(Tex, TexSampler, q.yx*1.3).a;
float4 t = Texture2DSample(Rock, RockSampler, q*.9);
float way = smoothstep(1.02, .74, UV.x + (n-.4)*.55), rut = smoothstep(.16, .05, abs(UV.x-.36+(n-.4)*.10));
Normal = normalize(float3((t.rg-.5)*.35, 1.));
float3 dirt = lerp(float3(.085, .068, .058), float3(.235, .195, .165), saturate(t.b*.25 + m*.75 + (n-.4)*.6))*(1.-.30*rut);
float flat_ = smoothstep(500., 1600., distance(P, Eye));
return lerp(lerp(float3(.018, .026, .016), float3(.050, .066, .034), lerp(m, .45, flat_)), lerp(dirt, float3(.15, .122, .104), flat_*.8), way);""", 3, extra=[("Normal", 3)], UV=g.node("TextureCoordinate"), P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"), Rock=g.node("TextureObject", texture=check(u.load_asset("/Game/Horo/Ooinoshishi/T_BoarRock"), "T_BoarRock")))
    g.out(c, "BASE_COLOR")
    g.out((c, "Normal"), "NORMAL")
    g.out(g.param("Roughness", .95), "ROUGHNESS")
    g.out(g.param("Specular", .12), "SPECULAR")
    return g.done(skeletal=False)


WIND = """
// 海からの風。大きな波が丘をのぼってくる
float2 way = normalize(float2(.45, 1.)); float s = dot(P.xy, way);
float gust = .5+.5*sin(Time*1.9 - s*.0065 + sin(P.x*.006)*1.5), quick = sin(Time*6.3 - s*.021 + Seed*6.28)*.35;
"""


def grass():
    """UV.y = 根元 0 → 先 1、UV.x = 葉ごとの違い（整数の所は長さ cm）"""
    g = yo.Graph("M_DuskGrass", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True, tangent_space_normal=False)
    c = g.custom("""
float s = frac(UV.x), y = UV.y;
float3 c = lerp(Root, lerp(Green, Dry, smoothstep(.55, .95, s)), y)*lerp(.75, 1.2, frac(s*7.7));
Back = c*float3(1., .92, .62)*y*.9;
Normal = normalize(lerp(float3(0, 0, 1), N, .35));
Shade = lerp(.35, 1., y);
return c;""", 3, extra=[("Back", 3), ("Normal", 3), ("Shade", 1)], UV=g.node("TextureCoordinate"), N=g.node("VertexNormalWS"), Root=(.020, .030, .016), Green=(.085, .125, .050), Dry=(.235, .205, .105))
    for pin, prop in (("", "BASE_COLOR"), ("Back", "SUBSURFACE_COLOR"), ("Normal", "NORMAL"), ("Shade", "AMBIENT_OCCLUSION")):
        g.out((c, pin) if pin else c, prop)
    g.out(g.custom("float Seed = frac(UV.x), tall = floor(UV.x);" + WIND + "float b = UV.y*UV.y*tall*(gust*.55+quick*.25+.10); return float3(way*b, -b*b/max(tall, 1.)*.45);", 3,
                   UV=g.node("TextureCoordinate"), P=g.node("WorldPosition"), Time=g.node("Time")), "WORLD_POSITION_OFFSET")
    g.out(g.param("Roughness", .9), "ROUGHNESS")
    g.out(g.param("Specular", .1), "SPECULAR")
    return g.done(skeletal=False)


def plain():
    """遠くの町と、道ばたの柵。UV.x の整数の所 0=壁 1=屋根 2=岩と木"""
    g = yo.Graph("M_DuskTown", shading_model=M.MSM_DEFAULT_LIT, two_sided=True)
    c = g.custom(DUSK + """
float k = floor(UV.x), s = frac(UV.x);
float n = Texture2DSample(Tex, TexSampler, P.xy*.004+P.z*.006).a;
float3 c = k < .5 ? lerp(float3(.17, .165, .17), float3(.34, .33, .32), frac(s*5.3)) : k < 1.5 ? lerp(float3(.030, .038, .070), float3(.090, .042, .046), s) : float3(.060, .055, .052);
float3 v = P-Eye; float far = length(v), haze = 1.-exp(-max(0., far-900.)/9000.);
float near = smoothstep(1800., 900., far);                          // 近くで使うのは柵だけ。風雨で白っぽくなった木
c = lerp(c, float3(.165, .145, .128), near);
n = lerp(n, Texture2DSample(Tex, TexSampler, float2(P.y*.006+P.x*.05, P.z*.11+P.x*.07)).a*1.3, near);
Emit = AIR((v/far))*haze*.8;
return c*lerp(.7, 1.15, n)*(1.-haze);""", 3, extra=[("Emit", 3)], UV=g.node("TextureCoordinate"), P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"), Night=0., **AIR)
    g.out(c, "BASE_COLOR")
    g.out((c, "Emit"), "EMISSIVE_COLOR")
    g.out(g.param("Roughness", .95), "ROUGHNESS")
    g.out(g.param("Specular", .1), "SPECULAR")
    return g.done(skeletal=False)


def lamps():
    """港の明かり。炎の橙はホロのものなので、淡い金色。UV.x の整数の所 0=窓 1=にじむ光 2=水に映る光、UV.y の整数の所=種"""
    g = yo.Graph("M_DuskLamps", shading_model=M.MSM_UNLIT, blend_mode=B.BLEND_ADDITIVE, two_sided=True)
    g.out(g.custom("""
float k = floor(UV.x+1e-3), x = frac(UV.x)*2.-1., s = frac(floor(UV.y+1e-3)*.137), y = frac(UV.y);
float on = smoothstep(s*.55, s*.55+.12, Night+.10);               // 1つずつ灯る
float a = k < .5 ? 1.5 : 0.;
if (k > .5 && k < 1.5) { float2 d = float2(x, y*2.-1.); float r = length(d); a = (pow(saturate(1.-r), 3.)*.55 + smoothstep(.13, .05, r)*2.)*lerp(.85, 1., sin(Time*3.+s*40.)*.5+.5); }
if (k > 1.5) { float n = Texture2DSample(Tex, TexSampler, float2(x*.05+s, y*.9+Time*.05)).a; a = pow(saturate(1.-x*x), 2.)*smoothstep(.36, .62, n)*pow(1.-y, 1.5)*.8; }
return lerp(Warm, Pale, s)*a*on*Power;""", 3, UV=g.node("TextureCoordinate"), Time=g.node("Time"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"), Night=0., Power=1., Warm=(1., .70, .36), Pale=(1., .86, .62)), "EMISSIVE_COLOR")
    return g.done(skeletal=False)


# ---------------------------------------------------------------- 形
def hill(mat):
    side = [95, 130, 180, 260, 400, 700, 1300, 2600, 5200]
    xs = [-v for v in side[::-1]] + [-70, -45, -20, 0, 20, 45, 70] + side
    ys = [-2300+i*50 for i in range(99)]
    points = [((road(y)+x, y, high(road(y)+x, y)), (abs(x)/100., y/100.)) for y in ys for x in xs]
    w = len(xs)
    kf.build("SM_DuskHill", "Soil", mat, points, [t for j in range(len(ys)-1) for i in range(w-1) for a in [j*w+i] for t in ((a, a+w, a+w+1), (a, a+w+1, a+1))])


def meadow(mat):
    rng, points, tris = random.Random(12), [], []
    for _ in range(4600):
        y = rng.uniform(-620, 1150)
        off = 82+abs(rng.gauss(0, 1))*260 if rng.random() < .93 else rng.uniform(58, 90)
        x = road(y) + off*rng.choice((-1, 1))
        edge = min(1., max(.25, (off-60)/90))
        for _ in range(rng.randint(4, 7)):
            px, py, a = x+rng.gauss(0, 5), y+rng.gauss(0, 5), rng.uniform(0, math.tau)
            tall = edge*rng.uniform(13, 30)*(1.55 if rng.random() < .10 else 1.)
            wide, lean, turn = rng.uniform(.55, 1.05), rng.uniform(.10, .48)*tall, rng.uniform(0, math.tau)
            seed, z, i = int(tall)+rng.uniform(.02, .98), high(px, py)-1, len(points)
            for t, half in ((0, 1.), (.55, .8), (1., 0.)):
                cx, cy = px+math.cos(turn)*lean*t*t, py+math.sin(turn)*lean*t*t
                for m in ((-1, 1) if half else (0,)):
                    points.append(((cx+math.cos(a)*wide*half*m, cy+math.sin(a)*wide*half*m, z+tall*(t-.12*t*t)), (seed, t)))
            tris += [(i, i+1, i+3), (i, i+3, i+2), (i+2, i+3, i+4)]
    kf.build("SM_DuskGrass", "Grass", mat, points, tris)


def town(mat, light):
    """湾の向こうの港町。岬の上に家が並び、先に灯台が立つ。遠くに見せるため、家は実物の半分ほどの大きさ"""
    rng, P, T, LP, LT = random.Random(21), [], [], [], []

    def face(a, b, c, d, uv):
        i = len(P)
        P.extend((p, uv) for p in (a, b, c, d))
        T.extend(((i, i+1, i+2), (i, i+2, i+3)))

    def box(x, y, z, w, d, h, yaw, kind=0., roof=0., top=1.):
        c, s, tint = math.cos(yaw), math.sin(yaw), rng.uniform(.03, .97)
        at = lambda px, py, pz: (x+px*c-py*s, y+px*s+py*c, z+pz)
        low = [at(a*w, b*d, 0) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        up = [at(a*w*top, b*d*top, h) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for i in range(4):
            j = (i+1) % 4
            face(low[j], low[i], up[i], up[j], (kind+tint, 0.))
        face(up[3], up[2], up[1], up[0], (kind+tint, 0.))
        if roof:
            uv, o = (1+rng.uniform(.05, .95), 0.), 1.14
            e = [at(a*w*o, b*d*o, h-4) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            r0, r1 = at(-w*o, 0, h+roof), at(w*o, 0, h+roof)
            for q in ((e[1], e[0], r0, r1), (e[3], e[2], r1, r0), (e[0], e[3], r0, r0), (e[2], e[1], r1, r1)):
                face(*q, uv)
        return at

    def lamp(p, r, kind, seed, h=None):
        """+Y の側を向いた光の板"""
        i, h = len(LP), h or r
        LP.extend(((p[0]+a*r, p[1], p[2]+b*h), (kind+(.999 if a > 0 else .001), seed+(.998 if b > 0 else .002))) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        LT.extend(((i, i+1, i+2), (i, i+2, i+3)))

    def shine(x, y, r, long, seed):
        i = len(LP)
        LP.extend(((x+a*r, y+b*long, SEA+3), (2+(.999 if a > 0 else .001), seed+(.998 if b else .002))) for a, b in ((-1, 0), (1, 0), (1, 1), (-1, 1)))
        LT.extend(((i, i+1, i+2), (i, i+2, i+3)))
    shore = lambda x: -4300 - .00016*(x+1300)**2
    land = lambda x, y: SEA + 24 + max(0., shore(x)-y)*.20*(1. if x < -300 else max(.15, 1-(x+300)/900))
    xs, rows = [-5600+i*220 for i in range(30)], [0, 12, 160, 420, 800, 1500]
    i0 = len(P)
    for x in xs:
        for r in rows:
            y = shore(x)-r
            P.append(((x, y, SEA-30 if r == 0 else land(x, y)), (2.3, 0.)))
    n = len(rows)
    T.extend(t for i in range(len(xs)-1) for j in range(n-1) for a in [i0+i*n+j] for t in ((a, a+1, a+n+1), (a, a+n+1, a+n)))
    for k in range(74):
        x = rng.uniform(-3600, 260)
        y = shore(x) - 90 - rng.random()**1.4*(620 if x < -400 else 160)
        w, d, h = rng.uniform(45, 85), rng.uniform(36, 55), rng.uniform(60, 125)
        at = box(x, y, land(x, y)-12, w, d, h+12, rng.uniform(-.35, .35), roof=rng.uniform(38, 64))
        for m in range(rng.randint(1, 4)):
            lamp(at(rng.uniform(-.7, .7)*w, d+2, rng.choice((.35, .70))*h+12), 7, 0, rng.randint(1, 60), 9)
        if k % 3 == 0:
            lamp(at(0, d+14, h*.5), 52, 1, rng.randint(1, 60))
    for k in range(26):                                            # 岸壁の街灯と、水に映る光
        x = -3500+k*152+rng.uniform(-30, 30)
        seed = rng.randint(1, 60)
        lamp((x, shore(x)+6, SEA+70), rng.uniform(38, 60), 1, seed)
        shine(x, shore(x)+16, 15, rng.uniform(420, 780), seed)
    for k in range(9):                                             # もやった船
        x = -3000+k*330+rng.uniform(-60, 60)
        y = shore(x)+rng.uniform(80, 220)
        box(x, y, SEA-4, 70, 20, 24, rng.uniform(-.3, .3), 2., top=1.15)
        box(x, y, SEA+10, 2.6, 2.6, rng.uniform(120, 175), 0., 2.)
    x, y = 640., shore(640.)-60
    box(x, y, SEA, 34, 34, 250, .3, top=.66)
    box(x, y, SEA+250, 15, 15, 34, .3, 2., roof=20)
    lamp((x, y+24, SEA+268), 120, 1, 3)
    shine(x, y+80, 26, 1000, 3)
    kf.build("SM_DuskTown", "Town", mat, P, T)
    kf.build("SM_DuskLamps", "Lamps", light, LP, LT)


# ---------------------------------------------------------------- 場面
def show():
    air = {**kl.DIM, "sun": ((0, -15, 166), (1., .77, .56), 5.2), "fill": ((0, -24, -70), (.60, .69, 1.), 1.0), "sky": 1.}
    s = kl.stage("Kogitsune", END, air, "_Dim", 1800.)
    seq, load = s.seq, lambda p: check(u.load_asset(p), p)
    world = {a.get_actor_label(): a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    town_mat, lamp_mat = plain(), lamps()
    hill(soil())
    meadow(grass())
    town(town_mat, lamp_mat)
    dark = []                                                      # Night を動かすもの
    world["Backdrop"].static_mesh_component.set_material(0, sky())
    dark.append(world["Backdrop"].static_mesh_component)
    s.ground.set_actor_label("Sea")
    s.ground.static_mesh_component.set_material(0, sea())
    s.ground.set_actor_location(u.Vector(0, 0, SEA), False, False)
    dark.append(s.ground.static_mesh_component)
    for name, mat, shadow in (("Hill", "M_DuskSoil", False), ("Grass", "M_DuskGrass", True), ("Town", "M_DuskTown", False), ("Lamps", "M_DuskLamps", False)):
        c = s.shape(name, yo.existing("SM_Dusk" + name), yo.existing(mat), shadow=shadow).static_mesh_component
        if name in ("Town", "Lamps"):
            dark.append(c)
    cube, rng = load("/Engine/BasicShapes/Cube"), random.Random(4)
    for i in range(7):                                             # 海の側の柵。子狐の顔の後ろには重ねない
        x, y = -132, -10+i*190
        a = s.shape(f"Post{i+1}", cube, town_mat, (.10, .10, .95), True)
        a.set_actor_location_and_rotation(u.Vector(x, y, high(x, y)+28), u.Rotator(roll=rng.uniform(-4, 4), pitch=rng.uniform(-4, 4), yaw=rng.uniform(0, 40)), False, False)
        if i < 6:
            z0, z1 = high(x, y), high(x, y+190)
            for j, h in enumerate((38, 62)):
                a = s.shape(f"Rail{i+1}_{j+1}", cube, town_mat, (.035, 1.96, .07), True)
                a.set_actor_location_and_rotation(u.Vector(x+6, y+95, (z0+z1)/2+h), u.Rotator(roll=UP*math.degrees(math.atan((z1-z0)/190))+rng.uniform(-1, 1)), False, False)

    def actor(name, mesh, prefix, parts):
        """parts = (動き, 動きの何コマ目から, 場面のコマ, 前の動きと混ぜるコマ数)"""
        a = s.spawn(u.SkeletalMeshActor, name)
        body = a.skeletal_mesh_component
        body.set_skeletal_mesh_asset(mesh)
        props(body, bounds_scale=2.5)
        t = seq.bind(a).add_track(u.MovieSceneSkeletalAnimationTrack)
        for i, (motion, off, start, blend) in enumerate(parts):
            stop = parts[i+1][2]+parts[i+1][3] if i+1 < len(parts) else END
            sec = t.add_section()
            sec.set_row_index(i)
            sec.set_range(ak.fr(start).value, ak.fr(stop).value)
            sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
            p = sec.get_editor_property("params")
            props(p, animation=load(prefix + motion), start_frame_offset=u.FrameNumber(int(off*800)))
            sec.set_editor_property("params", p)
            over = parts[i+1][2] if i+1 < len(parts) else stop
            weight = ([(start, 0.), (start+blend, 1.)] if blend else [(start, 1.)]) + ([(over, 1.), (stop, 0.)] if over < stop else [])
            seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)
        return a

    # ---- 子狐。坂を走ってきて、ユウの前で止まる
    waves, a = [], LOOP
    while a < END:
        waves.append(("EarsUpWave", WAVE["loop_start"], a, 0))
        a += SPAN
    fox = actor("Kogitsune", yo.existing("SK_Kogitsune"), yo.ROOT + "/AS_Kogitsune_", [("Run", 0, 0, 0), ("Talk", 0, STOP-7, 9), ("EarsUpWave", 0, EARS, 6), ("EarsUpWave", 40, AGAIN, 16)] + waves)
    fur = fox.skeletal_mesh_component
    breeze = check(yo.assets.load_asset(yo.ROOT + "/MI_Fox_FurBreeze") or yo.tools.create_asset("MI_Fox_FurBreeze", yo.ROOT, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew()), "MI_Fox_FurBreeze")
    yo.edit.set_material_instance_parent(breeze, yo.existing("M_Fox_Fur"))
    yo.edit.set_material_instance_scalar_parameter_value(breeze, "Sway", .85)
    yo.edit.update_material_instance(breeze)
    yo.save(breeze)
    for i, slot in enumerate(fur.get_material_slot_names()):
        if str(slot) == "M_Fox_Fur":
            fur.set_material(i, breeze)
    brake, pace = STOP-14, FOX["Run"]["speed_cm_s"]/30.

    def fox_y(a):
        return -pace*(brake-a)-pace*7 if a < brake else -pace*(STOP-a)**2/28 if a < STOP else 0.
    # 見つめる間と手を振る間は、顔がまっすぐユウへ向くように、体の向きを決める
    face_to = math.degrees(math.atan2(-SPOT[0], SPOT[1])) - gaze(40)
    u.log(f"HORO_KOGITSUNE_GAZE still={gaze(40):.1f} wave={gaze(124):.1f} turn={face_to:.1f}")
    seq.move(fox, steps(0, STOP)+[VOICE-.5, VOICE, END], lambda a: ((road(fox_y(a)), fox_y(a), high(0, fox_y(a))), u.Rotator(roll=UP*tilt(fox_y(a)) if a < STOP else 0., yaw=face_to if a >= VOICE else 0.)), lambda a: (1, 1, 1))

    # ---- ユウ。足音に気づいて振り向き、最後は帰っていく
    pace_yuu = stride()
    turn = ak.curve([(0, 0.), (26, 0.), (44, 180.), (LEAVE-.5, 180.)])
    nod = ak.curve([(0, 0.), (VOICE+2, 0.), (VOICE+12, 7.), (VOICE+30, 5.), (EARS+30, 0.), (END, 0.)])

    def yuu_at(a):
        y = SPOT[1]-pace_yuu*max(0., 26-a) if a < LEAVE else SPOT[1]+95+pace_yuu*(a-LEAVE)
        return (SPOT[0], y, high(SPOT[0], y)), u.Rotator(roll=-UP*nod(a), yaw=turn(a) if a < LEAVE else 0.)
    yuu = actor("Yuu", load(YUU + "SK_YuuStandIn"), YUU + "AS_YuuStandIn_", [("Walk", 0, 0, 0), ("Idle", 0, 24, 8), ("Walk", 0, LEAVE, 0)])
    seq.move(yuu, steps(0, END), yuu_at, lambda a: (SIZE,)*3)

    # ---- 風に舞う羽
    plume, feather = yo.existing("SM_FoxFeather"), yo.existing("M_FoxFeather")
    for i, (a0, at) in enumerate(((HAND+20, (-6, -30, 52)), (LEAVE+6, (10, 20, 60)), (LEAVE+40, (-20, -10, 48)), (STOP-4, (-8, -16, 34)))):
        c, ph, life = s.shape(f"Feather{i+1}", plume, feather), rng.uniform(0, 6.28), 80

        def drift(a, a0=a0, at=at, ph=ph):
            t = (a-a0)/30.
            if not 0 <= t <= life/30.:
                return (at[0], at[1], -3000.), u.Rotator()
            w = math.sin(t*4.2+ph)
            return (at[0]-38*t+w*7, at[1]+70*t, at[2]+20*math.sin(t*1.3)+w*4), u.Rotator(roll=w*50, pitch=20+math.cos(t*4.2+ph)*35, yaw=ph*57+t*70)
        seq.move(c, [0]+steps(a0-.5, min(END, a0+life+.5)), drift, lambda a, a0=a0: (.8*max(.01, min(1., (a-a0+.5)/4, (a0+life-a)/10)),)*3)

    # ---- 夕方から夜へ
    night = [(0, 0.), (STOP, .10), (EARS, .30), (HAND, .48), (LEAVE, .70), (END-24, 1.), (END, 1.)]
    for c in dark:
        seq.material(c, {"Night": night})
    for name, keys in (("Sun", [(0, 1.), (EARS, .86), (HAND, .60), (LEAVE, .34), (END, .10)]), ("Fill", [(0, 1.), (END, 1.)]), ("Sky", [(0, 1.), (EARS, .88), (HAND, .70), (LEAVE, .54), (END, .36)])):
        c = s.lights[name]
        seq.number(c, "Intensity", "Intensity", [(a, v*c.get_editor_property("intensity")) for a, v in keys], LINEAR)
    face = s.spawn(u.RectLight, "FaceLight", (-70, 170, 120), (0, -22, -66)).get_component_by_class(u.LightComponent)      # 子狐の顔にとどく、空の弱い明るさ
    face.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(face, intensity_units=u.LightUnits.CANDELAS, source_width=200., source_height=140., attenuation_radius=420., cast_shadows=False, specular_scale=.2)
    face.set_light_color(u.LinearColor(.86, .88, 1., 1.))
    seq.number(face, "Intensity", "Intensity", [(0, 0.), (STOP, 1.4), (FACE-1, 1.4), (FACE, 2.6), (HAND-1, 2.6), (HAND, 2.2), (LEAVE, 1.6), (END, 1.2)], LINEAR)

    # 帰るユウの髪と肩のふちを、海の空の明るさで見せる
    rim = s.spawn(u.PointLight, "YuuRim", (0, 0, -3000)).get_component_by_class(u.LightComponent)
    rim.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(rim, intensity_units=u.LightUnits.CANDELAS, attenuation_radius=170., cast_shadows=False, specular_scale=.3, source_radius=30.)
    rim.set_light_color(u.LinearColor(.66, .70, 1., 1.))
    rim.set_intensity(14.)
    seq.move(rim.get_owner(), [0, LEAVE-.5]+steps(LEAVE, END), lambda a: ((SPOT[0]-62, yuu_at(a)[0][1]-62, 150.+yuu_at(a)[0][2]) if a >= LEAVE else (0, 0, -3000), u.Rotator()))

    # ---- カメラ。静かに、少しだけ寄る
    back = lambda a: yuu_at(a)[0][1]
    shots = [
        (0, [(0, (-74, 452, 104), (-8, -120, 52), 50, 0), (STOP, (-68, 424, 98), (-6, -60, 54), 47, 0)]),
        (STOP, [(STOP, (96, 214, 82), (2, 6, 46), 44, 0), (VOICE, (90, 200, 78), (2, 6, 47), 42, 0)]),
        (VOICE, [(VOICE, (-66, -116, 74), (14, 120, 82), 50, 0), (FACE, (-63, -110, 73), (14, 120, 82), 49, 0)]),
        (FACE, [(FACE, (70, 118, 56), (4, 14, 62), 43, 0), (HAND, (58, 97, 55), (4, 16, 61), 41, 0)]),
        (HAND, [(HAND, (84, 158, 40), (0, 4, 50), 44, 0), (LEAVE, (78, 150, 40), (0, 4, 51), 43, 0)]),
        (LEAVE, [(a, (-16, back(a)+128, 108), (2+(a-LEAVE)*.02, 0, 62+(a-LEAVE)*.06), 42, 0) for a in range(LEAVE, END+1, 8)]),
    ]
    film.film(s, shots, [], None, END)
    u.log(f"HORO_KOGITSUNE_TIMES stop={STOP} voice={VOICE} ears={EARS} face={FACE} again={AGAIN} hand={HAND} leave={LEAVE} end={END} yuu={pace_yuu*30:.1f}cm/s")
    s.finish()


def gaze(f):
    """EarsUpWave の f コマ目の、顔の向き。0 = 体の正面、＋ = 右まわり（UE の yaw）"""
    X, W = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
    p = X.get_anim_pose_at_time(yo.existing("AS_Kogitsune_EarsUpWave"), f/30., u.AnimPoseEvaluationOptions())
    tup = lambda q: (q.x, q.y, q.z, q.w)
    d = kl.turn(kl.mul(tup(X.get_bone_pose(p, "head", W).rotation), kl.inv(tup(X.get_ref_bone_pose(p, "head", W).rotation))), (0., 1., 0.))
    return math.degrees(math.atan2(-d[0], d[1]))


def stride():
    """ユウの歩きが1コマに進む長さ。着いている足（低い方）が後ろへ動く速さから求める"""
    X, clip = u.AnimPoseExtensions, check(u.load_asset(YUU + "AS_YuuStandIn_Walk"), "Walk")
    poses = [X.get_anim_pose_at_time(clip, f/30., u.AnimPoseEvaluationOptions()) for f in range(int(clip.get_play_length()*30)+1)]
    feet = [n for n in map(str, X.get_bone_names(poses[0])) if "foot" in n.lower()][:2]
    at = lambda p, n: X.get_bone_pose(p, n, u.AnimPoseSpaces.WORLD).translation
    moves = []
    for p, q in zip(poses, poses[1:]):
        n = min(feet, key=lambda n: at(p, n).z+at(q, n).z)
        moves.append(at(p, n).y-at(q, n).y)
    return abs(sorted(moves)[len(moves)//2])*SIZE


UP = 1 if u.MathLibrary.get_up_vector(u.Rotator(roll=10)).y < 0 else -1      # 鼻先を上げる回し方


def main():
    with ko.home():
        show()
    u.log("HORO_KOGITSUNE_SCENE_OK")


if __name__ == "__main__":
    main()
