"""暁落としの効果の部品。import_yokuryu.py と make_akatsuki_meshes.py のあとに動かす。

エディターの起動に -EnablePlugins=NiagaraToolsets が要る（作るときだけ。ゲームには要らない）。部品は別々に使える:
  かく   SM_ClawMarks + M_ClawMark（Progress, Heat）と NS_YokuryuClaw
  離陸   M_GroundBlast（Age, Cracks=0）と NS_YokuryuLaunch、NS_YokuryuRing
  尾     NS_YokuryuTrail（翼龍の SkeletalMeshComponent の子に付ける）
  着地   M_GroundBlast（Age, Cracks=1）、SM_Rocks + M_Shards（Age）、NS_YokuryuImpact
Age は始まってからの秒数。0 より小さい間は何も出ない。
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import build_yokuryu_fx as nx

MESHES = Path(__file__).resolve().parent / "meshes"
M, B = u.MaterialShadingModel, u.BlendMode


def meshes():
    for name in ("SM_ClawMarks", "SM_Foe", "SM_Rocks"):
        kind = u.FBXImportType.FBXIT_STATIC_MESH
        o = yo.props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=kind,
                     import_mesh=True, import_as_skeletal=False, import_animations=False, import_materials=False, import_textures=False)
        yo.props(o.get_editor_property("static_mesh_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False,
                 combine_meshes=True, auto_generate_collision=False, generate_lightmap_u_vs=False, build_nanite=False,
                 normal_import_method=u.FBXNormalImportMethod.FBXNIM_COMPUTE_NORMALS)
        mesh = yo.check(yo.run_import(MESHES / (name + ".fbx"), name, o), name)
        sub = u.get_editor_subsystem(u.StaticMeshEditorSubsystem)
        b = sub.get_lod_build_settings(mesh, 0)
        yo.props(b, use_full_precision_u_vs=True, generate_lightmap_u_vs=False, remove_degenerates=False)
        sub.set_lod_build_settings(mesh, 0, b)
        yo.props(mesh, positive_bounds_extension=u.Vector(900, 900, 700), negative_bounds_extension=u.Vector(900, 900, 100))
        yo.save(mesh)


SHARD_MOVE = """
// UV1=(かけらの中心 x, y)、UV2=(中心 z, 乱数)
float3 c = float3(UV1.x, UV1.y, UV2.x);
float r = UV2.y, r2 = frac(r*7.13), r3 = frac(r*13.7);
float t = max(0., Age - length(c-Origin)*Delay);
float slow = (1.-exp(-t*Drag))/Drag;                       // 空気で遅くなる
float3 dir = normalize(c - Origin + (float3(r, r2, r3)-.5)*60.);
float3 v = dir*Speed*lerp(.45, 1.35, r2) + Push*lerp(.5, 1.2, r3) + float3(0, 0, Lift*lerp(.3, 1.3, r));
float3 at = c + v*slow; at.z -= .5*Fall*t*t;
float rest = max(3., min(c.z, 9.));
float down = step(at.z, rest)*step(.02, t);
at.z = lerp(at.z, rest, down);
float a = slow*Spin*(r-.5)*2.;
float3 k = normalize(float3(r2-.5, r3-.5, r-.4)+1e-3), q = P - c;
q = q*cos(a) + cross(k, q)*sin(a) + k*dot(k, q)*(1.-cos(a));
float left = 1. - smoothstep(Ash, Ash+.9, t + r3*.5)*.85;     // 灰になって縮む
float show = lerp(1., step(.0001, Age), HideBefore);
return (at + q*left*show - P);
"""
SHARD_LOOK = """
float3 n = normalize(cross(ddx(W), ddy(W)));
Normal = n;
float r = UV2.y;
float t = max(0., Age);
float g = Texture2DSample(Tex, TexSampler, UV0*.35 + r).a*.6 + Texture2DSample(Tex, TexSampler, UV0*1.3 + r).a*.4;
float burn = smoothstep(Ash-.1, Ash+.9, t + frac(r*13.7)*.4*step(.0001, Age))*1.15;   // 端から灰になって消える
Mask = g - burn + .34 > .333 ? 1. : 0.;
float rim = smoothstep(.07, .0, g - burn + .02)*step(.01, burn);
float vein = Texture2DSample(Tex, TexSampler, UV0*.55 + r*3.).r;
float hot = exp(-t*2.6)*step(.0001, Age)*pow(saturate(vein*1.25-.25), 3.)*1.4;      // 割れた直後は芯が赤い
Emit = (rim*float3(1.6, .34, .03) + hot*float3(1.4, .26, .02))*Power;
return Color*lerp(.6, 1.2, r)*lerp(.75, 1.15, g)*lerp(1., .25, saturate(burn*1.5));
"""


def shards():
    g = yo.Graph("M_Shards", shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_MASKED, two_sided=True, tangent_space_normal=False)
    uv = [g.node("TextureCoordinate", coordinate_index=i) for i in range(3)]
    age, ash = g.param("Age", -1.), g.param("Ash", .35)
    move = g.custom(SHARD_MOVE, 3, UV1=uv[1], UV2=uv[2], P=g.node("LocalPosition"), Age=age, Ash=ash, Origin=(0., -80., 190.), Delay=.0002,
                    Drag=2.1, Speed=1050., Push=(-520., 300., 0.), Lift=520., Fall=980., Spin=9., HideBefore=0.)
    to = g.node("Transform", transform_source_type=u.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                transform_type=u.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    g.link(move, to, "")
    g.out(to, "WORLD_POSITION_OFFSET")
    look = g.custom(SHARD_LOOK, 3, extra=[("Emit", 3), ("Mask", 1), ("Normal", 3)], UV0=uv[0], UV2=uv[2], W=g.node("WorldPosition"),
                    Tex=g.node("TextureObject", texture=yo.existing("T_YokuryuFlame")), Age=age, Ash=ash, Color=(.060, .055, .055), Power=2.2)
    g.out(look, "BASE_COLOR")
    g.out((look, "Emit"), "EMISSIVE_COLOR")
    g.out((look, "Mask"), "OPACITY_MASK")
    g.out((look, "Normal"), "NORMAL")
    g.out(g.param("Roughness", .85), "ROUGHNESS")
    g.out(g.param("Specular", .25), "SPECULAR")
    return g.done(skeletal=False)


CLAW = """
// 三本の溝。かいた先頭ほど白熱し、後ろから冷める
float u = UV.x, v = abs(UV.y*2.-1.);
float n = Texture2DSample(Tex, TexSampler, float2(u*.9 + K.x*.31, UV.y*.3)).a;
float cut = saturate(1.-v*(1.1+.7*(n-.5)))*smoothstep(0., .03, Progress*1.05-u);
float front = exp(-max(0., Progress*1.05-u)*3.5);
float core = pow(cut, 1.6);
float3 c = lerp(float3(1., .10, .006), float3(1.4, .62, .16), saturate(core*1.2*lerp(.5, 1., Heat)));
Alpha = saturate(cut*3.)*.9;
return c*core*Heat*(1. + 2.5*front)*lerp(.6, 1.3, n)*Power;
"""
BLAST = """
// 地面の輪と、焼けたひび。Size は板の半分の長さ(cm)
float2 p = (UV-.5)*2.; float r = length(p), a = atan2(p.y, p.x)/6.2832;
float t = max(0., Age), on = step(.0001, Age);
float n = Texture2DSampleLevel(Tex, TexSampler, float2(a*4., r*1.4 - t*.35), 0).b*.6 + Texture2DSampleLevel(Tex, TexSampler, float2(a*9., r*2.6 - t*.8), 0).g*.6;
float R = Reach*(1.-exp(-t*Rush));
float w = lerp(.035, .10, saturate(t*1.2));
float inside = saturate((R-r)/(w*2.4)), ring = r > R ? exp(-(r-R)/(w*.18)) : pow(1.-inside, 1.7);
ring *= smoothstep(.22, .75, n + ring*.42)*exp(-t*Fade);
float net = Texture2DSampleLevel(Tex, TexSampler, p*1.15 + (n-.5)*.10 + .2, 0).r, net2 = Texture2DSampleLevel(Tex, TexSampler, p.yx*2.3 + (n-.5)*.08, 0).r;
float burnt = smoothstep(Reach*.72, Reach*.12, r + (n-.5)*.35)*smoothstep(r-.02, r+.06, R);
float crack = (pow(net, 2.2) + pow(net2, 3.)*.7)*burnt*Cracks*(exp(-t*1.1)*1.6 + .22);
float edge = smoothstep(1., .85, r)*on;
float3 c = lerp(float3(1., .13, .008), float3(1.3, .55, .13), saturate(ring*.8 + crack*.6));
Alpha = saturate(burnt*.85*lerp(.35, 1., Cracks) + ring)*edge;
return c*(ring*1.5 + crack*1.3)*edge*Power;
"""
SMOKE = """
float2 d = (UV-.5)*2.; float r = length(d);
float2 q = d*.22 + R*float2(7.3, 3.1);
float n = Texture2DSample(Tex, TexSampler, q + float2(0., Time*.02)).a*.6 + Texture2DSample(Tex, TexSampler, q*2.3 - float2(0., Time*.03)).a*.4;
float body = saturate(1.-r*r - (n-.35)*1.5*lerp(.7, 1.25, T));
float fade = smoothstep(0., .08, T)*pow(1.-T, 1.4);
float under = saturate(.5 + d.y*.5)*pow(1.-T, 3.);        // 下から残り火に照らされる
Alpha = smoothstep(0., .7, body)*fade*Dense*Soft;
return (lerp(float3(.020, .013, .016), float3(.085, .045, .040), saturate(n*1.2 - d.y*.3)) + float3(.55, .13, .02)*under*(.25+n))*Alpha;
"""


def unlit(name, blend=B.BLEND_ALPHA_COMPOSITE):
    g = yo.Graph(name, shading_model=M.MSM_UNLIT, blend_mode=blend, two_sided=True, enable_responsive_aa=True)
    return g, g.node("TextureObject", texture=yo.existing("T_YokuryuFlame"))


def glows():
    g, tex = unlit("M_ClawMark")
    c = g.custom(CLAW, 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), K=g.node("TextureCoordinate", coordinate_index=1), Tex=tex,
                 Progress=0., Heat=0., Power=5.)
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done(skeletal=False)
    g, tex = unlit("M_GroundBlast")
    c = g.custom(BLAST, 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), Tex=tex, Age=-1., Reach=.9, Rush=4., Fade=2.4, Cracks=1., Power=3.)
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done(skeletal=False)
    g, tex = unlit("M_Smoke")
    c = g.custom(SMOKE, 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), Time=g.node("Time"), R=g.node("ParticleRandom"),
                 T=g.node("ParticleRelativeTime"), Tex=tex, Dense=.46, Soft=g.node("DepthFade", opacity_default=1., fade_distance_default=60.))
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done("NIAGARA_SPRITES", skeletal=False)


def puff(name, material, rate, life, size, speed, shape, way, gravity=0., drag=.5, curl=0., align="VelocityAligned"):
    """形（球か輪）から出る粒。way = ("cone", 向き, 角度) か ("point",) = 中心から外へ"""
    e = nx.Emitter(name)
    S, U = nx.SPAWN, nx.UPDATE
    e.put(nx.EMIT, "SpawnRate", "SpawnRate", float(rate))
    for key, pair in (("Lifetime", life), ("Uniform Sprite Size", size)):
        e.put(S, "InitializeParticle", key + " Min", pair[0])
        e.put(S, "InitializeParticle", key + " Max", pair[1])
    kind, radius = shape
    if kind == "ring":
        e.pick(S, "ShapeLocation", "Shape Primitive", "Ring / Disc")
        e.put(S, "ShapeLocation", "Ring Radius", float(radius))
        e.put(S, "ShapeLocation", "Disc Coverage", .12)
    else:
        e.put(S, "ShapeLocation", "Sphere Radius", float(radius))
    if way[0] == "point":
        e.pick(S, "AddVelocity", "Velocity Mode", "From Point")
    e.put(S, "AddVelocity", ["Velocity Speed", "Minimum"], speed[0])
    e.put(S, "AddVelocity", ["Velocity Speed", "Maximum"], speed[1])
    if way[0] == "cone":
        e.put(S, "AddVelocity", "Cone Axis", way[1])
        e.put(S, "AddVelocity", "Cone Angle", float(way[2]))
        e.put(S, "AddVelocity", "Speed Falloff From Cone Axis", 0.)
    e.put(U, "GravityForce", "Gravity", (0., 0., gravity))
    e.put(U, "Drag", "Drag", drag)
    if curl:                                               # 遅い粒だけに使う。速い粒に足すと飛ばずに固まる
        e.remove(U, "SolveForcesAndVelocity")
        noise = e.add(U, "Update/Forces/V2/CurlNoiseForce")
        e.put(U, noise, "Noise Strength", curl)
        e.put(U, noise, "Noise Frequency", 30.)
        e.add(U, "Solvers/SolveForcesAndVelocity")
    e.renderer(Material=nx.path(f"{yo.ROOT}/{material}"), Alignment=align, bCastShadows=False)


def particles():
    """部品ごとに1つの Niagara System。短い間だけ出し、止めると出た粒だけ残る。"""
    def system(name, *emitters):
        nx.begin(name)
        for args, more in emitters:
            puff(*args, **more)
        yo.save(yo.existing(name))
    up = (0., 0., 1.)
    e = lambda *args, **more: (args, more)
    # かく: 爪は手前（-Y）へ引くので、火の粉は前の上へはねる
    system("NS_YokuryuClaw",
           e("Sparks", "M_FireSpark", 900, (.25, .8), (1.2, 3.4), (120., 620.), ("ball", 10), ("cone", (0., -.8, .75), 62.), gravity=-900., drag=1.2),
           e("Flame", "M_FireWisp", 120, (.18, .42), (16., 38.), (60., 190.), ("ball", 12), ("cone", (0., -.6, .8), 40.), gravity=120., drag=1.5))
    # 離陸: 足もとの輪から炎が外と上へ
    system("NS_YokuryuLaunch",
           e("Flame", "M_FireWisp", 900, (.3, .75), (60., 130.), (120., 420.), ("ring", 170), ("cone", up, 28.), gravity=140., drag=1.8),
           e("Dust", "M_Smoke", 260, (.7, 1.5), (120., 260.), (260., 620.), ("ring", 120), ("point",), gravity=30., drag=2.4, align="Unaligned"),
           e("Sparks", "M_FireSpark", 900, (.5, 1.5), (2.5, 6.), (200., 900.), ("ring", 150), ("cone", up, 50.), gravity=-380., drag=1.1))
    system("NS_YokuryuRing",
           e("Flame", "M_FireWisp", 420, (.25, .6), (34., 80.), (70., 200.), ("ring", 330), ("cone", up, 16.), gravity=120., drag=1., curl=80.))
    # 着地
    system("NS_YokuryuImpact",
           e("Burst", "M_FireWisp", 1100, (.22, .55), (90., 220.), (500., 1500.), ("ball", 60), ("cone", up, 88.), gravity=0., drag=3.2),
           e("Dust", "M_Smoke", 420, (.9, 2.), (170., 420.), (300., 1300.), ("ring", 90), ("point",), gravity=36., drag=2.6, align="Unaligned"),
           e("Sparks", "M_FireSpark", 8000, (.5, 1.5), (2.5, 8.), (700., 2300.), ("ball", 50), ("point",), gravity=-420., drag=1.3))
    # 静まるまでの煙と、ゆっくり上がる火の粉
    system("NS_YokuryuAfter",
           e("Smoke", "M_Smoke", 15, (1.8, 3.4), (180., 380.), (20., 80.), ("ring", 330), ("cone", up, 40.), gravity=22., drag=.6, align="Unaligned"),
           e("Embers", "M_FireSpark", 170, (1.2, 3.), (2., 5.), (40., 180.), ("ring", 420), ("cone", up, 35.), gravity=45., drag=.7, curl=160.))
    # 急降下の尾: 翼と体から出た炎がその場に残り、通った道が尾になる
    nx.begin("NS_YokuryuTrail")
    nx.emitter("Flame", "M_FireWisp", 1500., (.28, .8), (60., 170.), (20., 120.), (0., -.5, .9), 40., 80., .8, 160., "VelocityAligned")
    nx.emitter("Sparks", "M_FireSpark", 900., (.4, 1.4), (2.5, 7.), (40., 260.), (0., -.4, .9), 70., -60., .8, 260., "VelocityAligned")
    yo.save(yo.existing("NS_YokuryuTrail"))


def main():
    meshes()
    shards()
    glows()
    particles()
    u.log("HORO_AKATSUKI_FX_OK")


if __name__ == "__main__":
    main()
