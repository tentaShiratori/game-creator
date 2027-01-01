"""岩牙の大猪の取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=import_ooinoshishi.py

モデルか動きが変わったら、これの代わりに rebuild_ooinoshishi.py を動かす。
虚（うろ）の部品は大猪に頼らない。灰の猟犬など、ほかの怪物の材質からも呼べる:
  MF_UroAsh   岩や毛の色に重ねる、白く乾いてはがれる灰。Amount（0〜1）が侵された度合い
  MF_UroHole  光を吸う穴。Corruption を下げると、穴の底が縁まで持ち上がってふさがる
つまみ Corruption は 1 で侵された姿、0 で正気の姿。メッシュの全部の材質に同じ値を入れる。
"""
import re
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo

ROOT, SHARED = "/Game/Horo/Ooinoshishi", "/Game/Horo/Yokuryu"
SOURCE = yo.PROJECT / "SourceArt/ooinoshishi/ooinoshishi.fbx"
TEXTURES = Path(__file__).resolve().parent / "textures"
props, check = yo.props, yo.check
M = u.MaterialShadingModel

# 胸の穴。骨で動く前の位置（UE の向き、cm）。HOLE は底の中心、AXIS は外への向き、LIP は向きごとの縁の高さ（フーリエ級数）
HOLE, AXIS, RADIUS = (101.83, 3.55, 131.08), (.5218, -.8529, -.0201), 32.
LIP = (70.75, 9.98, 19.2, 3.49, 2.44, 1.44, -1.53, .26, -.87, -.24, -1.14, -1.19, -.22)
EYE, GAZE = (179.91, -47.52, 235.44), (.394, -.912, -.113)            # 左の目。右は y を反対にする


@contextmanager
def home():
    """翼龍の道具の行き先を、大猪のフォルダーに変える"""
    yo.ROOT = ROOT
    try:
        yield
    finally:
        yo.ROOT = SHARED


def texture(file, name):
    tex = yo.run_import(TEXTURES / (file + ".tga"), name)
    props(tex, srgb=False, compression_settings=u.TextureCompressionSettings.TC_BC7, address_x=u.TextureAddress.TA_WRAP, address_y=u.TextureAddress.TA_WRAP,
          never_stream=True)                  # 場面の初めに、ぼやけた模様を見せない
    yo.save(tex)
    return tex


class Part(yo.Graph):
    """Graph と同じ書き方で、ほかの材質から呼べる部品（Material Function）を作る"""

    def __init__(self, name, about):
        self.mat = yo.existing(name) or yo.tools.create_asset(name, ROOT, u.MaterialFunction, u.MaterialFunctionFactoryNew())
        yo.edit.delete_all_material_expressions_in_function(self.mat)
        props(self.mat, description=about, expose_to_library=True)
        self.row = self.order = 0

    def node(self, kind, **values):
        expr = yo.edit.create_material_expression_in_function(self.mat, getattr(u, "MaterialExpression" + kind), -1500+300*(self.row % 4), 190*(self.row//4))
        self.row += 1
        return props(expr, **values)

    def input(self, name, size):
        self.order += 1
        return self.node("FunctionInput", input_name=name, input_type=getattr(u.FunctionInputType, "FUNCTION_INPUT_" + {1: "SCALAR", 2: "VECTOR2", 3: "VECTOR3"}[size]), sort_priority=self.order)

    def output(self, name, src):
        self.order += 1
        self.link(src, self.node("FunctionOutput", output_name=name, sort_priority=self.order), "")

    def done(self):
        yo.edit.update_material_function(self.mat)
        yo.save(self.mat)
        return self.mat


def use(g, part, **inputs):
    call = g.node("MaterialFunctionCall")
    check(call.set_material_function(part), part.get_name())
    for name, src in inputs.items():
        g.link(src, call, name)
    return call


ASH = """
// 先に白くなる片から順に侵す。Corruption を下げると、遠い所から順に岩へ戻る
float4 t = Texture2DSample(Tex, TexSampler, UV*AshTiling);
float a = Amount*1.12 - (1.-saturate(Corruption))*1.14;
float m = smoothstep(-.05, .05, a - lerp(.10, .96, saturate((t.b-.12)/.76)));
float dust = smoothstep(-.42, .06, a - lerp(.10, .96, saturate((t.b-.12)/.76)))*.38;   // はがれる手前の、うっすら白い粉
float rim = m*(1.-smoothstep(.0, .16, a - lerp(.10, .96, saturate((t.b-.12)/.76))));   // 片の端
float4 p1 = Texture2DSample(Tex, TexSampler, UV*AshTiling*4.3 + .37), p2 = Texture2DSample(Tex, TexSampler, UV.yx*AshTiling*.37 + .61); float powder = p1.a*.6 + p2.a*.4;            // 細かい粉のざらつき
float3 white = lerp(AshDark, AshLight, smoothstep(.15, .90, t.a*.35 + powder*.65));
Mask = m;
float3 n = float3(t.rg*2.-1. + (p1.rg*2.-1.)*.8, 0.); n.xy *= AshRelief; n.z = sqrt(saturate(1.-dot(n.xy, n.xy)));
Normal = normalize(lerp(BaseNormal, n, m));
float3 c = lerp(Base, lerp(Base, AshLight, .55), dust*(.4+.6*t.a));
return lerp(c, white*lerp(1., .86, rim), m);
"""
HOLE_CODE = """
// 穴の中と底だけを持ち上げる。同じ材質を使う鼻の穴などは、Centre から遠いので動かない
float3 d = Pos - Centre.xyz, D = normalize(Axis.xyz);
float deep = dot(d, D); float3 side = d - D*deep;
Near = step(length(side), Radius*1.6)*step(-Radius, deep)*step(deep, Radius*4.);
float3 U1 = normalize(cross(float3(0, 0, 1), D)), W1 = cross(D, U1);
float a = atan2(dot(side, W1), dot(side, U1));
float h = L0.x + L0.y*cos(a) + L0.z*sin(a) + L1.x*cos(2*a) + L1.y*sin(2*a) + L1.z*cos(3*a) + L2.x*sin(3*a) + L2.y*cos(4*a) + L2.z*sin(4*a)
        + L3.x*cos(5*a) + L3.y*sin(5*a) + L3.z*cos(6*a) + L4*sin(6*a);
float up = smoothstep(.55, .0, Corruption);
return N*max(0., h - Sunk - deep)*up*Near*step(.5, IsCap)*Lift;
"""
ROCK = """
// UV は面ごとにずれた箱投影。大きな面の中を、角ばった小さな割れ面に分ける
float4 t = Texture2DSample(Tex, TexSampler, UV*Tiling);
float edge = step(.96, Col.r), r = edge > .5 ? .45 : Col.r;
float broad = Texture2DSample(Cloud, CloudSampler, Pos.xz*.0021 + Pos.y*.0013).a;       // 体の大きさの色むら
float spot = Texture2DSample(Cloud, CloudSampler, Pos.yz*.0067 - Pos.x*.0049).a;
float tone = (t.b-.5)*Contrast + (r/.9-.5)*.34 + (broad-.5)*.50 + (spot-.5)*.26 + .5;
float3 c = lerp(Dark, Light, smoothstep(-.10, 1.12, tone));
c = lerp(c, c*Rust, smoothstep(.55, .85, spot)*.35);                                      // 所々の赤茶の染み
c = lerp(c, Dust, saturate(N.z*1.25-.35)*DustAmount*(.45+.55*broad));                     // 上を向く面に積もる、乾いた土ぼこり
float pale = saturate(t.a*2.-1.), crack = saturate(1.-t.a*2.);
float worn = smoothstep(.30, .62, t.b*.5 + spot*.5);
pale = smoothstep(.12, .75, pale)*smoothstep(.25, .6, broad*.5 + spot*.5);                 // 細く、所々だけ
// 面の境は、全部を塗らず、欠けた粒の所だけ明るくする。線が細く、途切れて見える
float n1 = Texture2DSample(Cloud, CloudSampler, Pos.xz*.019 + Pos.y*float2(.013, .017)).a, n2 = Texture2DSample(Cloud, CloudSampler, Pos.yx*.071 + Pos.z*float2(.053, .061)).b;
float broken = smoothstep(.50, .62, n1*.45 + n2*.35 + t.b*.20)*worn;
c = lerp(c, lerp(Chip, c*1.7, .55), max(pale*Veins, edge*broken*EdgeChip));
c *= 1.-.90*crack;
c *= 1.-.94*smoothstep(.05, .8, Col.b);                                                   // モデルに彫った深いひび
float3 n = float3((t.rg*2.-1.)*Relief*(1.-.6*edge), 0.); n.z = sqrt(saturate(1.-dot(n.xy, n.xy)));
Normal = n;
Shade = (1.-.55*crack)*(1.-.75*smoothstep(.05, .8, Col.b));
return c;
"""
ROCKS = dict(Tiling=1., Contrast=.36, Dark=(.036, .028, .021), Light=(.245, .198, .146), Rust=(1.08, .90, .74), Dust=(.265, .225, .172), DustAmount=.50,
             Chip=(.330, .272, .200), Veins=.32, EdgeChip=.60, Relief=1.15)
TUSK = {**ROCKS, "Dark": (.050, .043, .035), "Light": (.300, .258, .204), "Dust": (.30, .26, .205), "Chip": (.390, .330, .252), "Contrast": .32, "Tiling": .8}


def ash_part(tex):
    g = Part("MF_UroAsh", "虚の灰。元の色と法線に、白く乾いてはがれる灰を重ねる。Corruption 1=侵された姿、0=正気")
    c = g.custom(ASH, 3, extra=[("Normal", 3), ("Mask", 1)], Base=g.input("BaseColor", 3), BaseNormal=g.input("Normal", 3), Amount=g.input("Amount", 1), UV=g.input("UV", 2),
                 Tex=g.node("TextureObject", texture=tex), Corruption=1., AshTiling=1., AshRelief=.42, AshDark=(.165, .153, .136), AshLight=(.475, .445, .398))
    for pin, name in (("BaseColor", ""), ("Normal", "Normal"), ("Mask", "Mask")):
        g.output(pin, (c, name))
    return g.done()


def hole_part(lift):
    g = Part("MF_UroHole", "虚の穴。Near が 1 の所だけ、底を持ち上げてふさぐ。Offset は World Position Offset へ。穴の底の頂点だけ IsCap=1 にする")
    lip = {f"L{i}": tuple(LIP[i*3:i*3+3]) for i in range(4)}
    c = g.custom(HOLE_CODE, 3, extra=[("Near", 1)], Pos=g.input("PreSkinnedPosition", 3), N=g.input("NormalWS", 3), IsCap=g.input("IsCap", 1),
                 Corruption=1., Centre=HOLE, Axis=AXIS, Radius=RADIUS, **lip, L4=LIP[12], Sunk=.2, Lift=float(lift))
    near = g.node("VertexInterpolator")                                 # 色で使えるように、頂点の値を面へ渡しておく
    g.link((c, "Near"), near, "")
    g.output("Offset", c)
    g.output("Near", near)
    return g.done()


def rock(g, looks, col, pos, normal):
    tex = lambda name: g.node("TextureObject", texture=check(u.load_asset(name), name))
    return g.custom(ROCK, 3, extra=[("Normal", 3), ("Shade", 1)], Tex=tex(ROOT + "/T_BoarRock"), Cloud=tex(SHARED + "/T_YokuryuFlame"), UV=g.node("TextureCoordinate"), Col=col, Pos=pos,
                    N=normal, **looks)


def stone(name, looks, part, amount, usages=()):
    """岩、牙、灰。amount は灰の度合いを頂点カラーの G から決める式"""
    g = yo.Graph(name, shading_model=M.MSM_DEFAULT_LIT)
    col = yo.vertex(g)
    body = rock(g, looks, col, yo.ref_position(g), g.node("VertexNormalWS"))
    a = use(g, part, BaseColor=body, Normal=(body, "Normal"), Amount=g.custom(amount, 1, Col=col), UV=g.node("TextureCoordinate"))
    g.out((a, "BaseColor"), "BASE_COLOR")
    g.out((a, "Normal"), "NORMAL")
    g.out(g.param("Roughness", .96), "ROUGHNESS")
    g.out(g.custom("return Gloss*(1.-saturate(Ash*3.));", 1, Gloss=.12, Ash=(a, "Mask")), "SPECULAR")     # 灰は光を返さない
    g.out((body, "Shade"), "AMBIENT_OCCLUSION")
    return g.done("MORPH_TARGETS", *usages)


def hole(part, ash, lift):
    """穴。lift なら、ふさがった後は底の板が岩になる。Healed のあるモデルでは、岩が前からふさぐので、穴は黒いまま"""
    g = yo.Graph("M_Boar_Hole", shading_model=M.MSM_DEFAULT_LIT, tangent_space_normal=False, two_sided=True)
    col = yo.vertex(g)
    cap = g.custom("return step(Col.r, .001)*step(.5, Col.b);", 1, Col=col)
    # 頂点で使う位置は、補間を通さない
    h = use(g, part, PreSkinnedPosition=g.node("PreSkinnedPosition"), NormalWS=g.node("VertexNormalWS"), IsCap=g.custom("return step(R, .001);", 1, R=(g.node("VertexColor"), "R")))
    # 穴の面の B=1 は目印で、ひびではない。岩の色は、ふつうの面として塗る
    body = rock(g, ROCKS, g.custom("return float3(.45, 0, 0);", 3), yo.ref_position(g), g.node("VertexNormalWS"))
    g.out((h, "Offset"), "WORLD_POSITION_OFFSET")
    healed = g.custom("return saturate(((.52-Corruption)*3.8 - Tone)*2.2)*Near*Cap*Lift;", 1, Lift=float(lift), Corruption=1., Near=(h, "Near"), Cap=cap, Tone=g.custom("return saturate(dot(C, 1.2));", 1, C=body))
    # 倒れて前足が離れると、筒の外側が見える。外側は穴ではなく、灰をかぶった岩にする
    outer = use(g, ash, BaseColor=body, Normal=(body, "Normal"), Amount=g.custom("return .97;", 1), UV=g.node("TextureCoordinate"))
    g.out(g.custom("return Side < 0. && Near > .5 ? Outer : C*1.5*saturate(H);", 3, C=body, H=healed, Near=(h, "Near"), Outer=(outer, "BaseColor"), Side=g.node("TwoSidedSign")), "BASE_COLOR")
    # ふさいだ面は曲がっているので、画面での傾きから法線を作り直す
    g.out(g.custom("float3 n = normalize(cross(ddy(W), ddx(W))); if (dot(n, V) < 0.) n = -n;"
                   "float3 a = normalize(cross(n, float3(0, .3, 1))); return normalize(n + a*T.x + cross(a, n)*T.y);", 3,
                   W=g.node("WorldPosition"), V=g.node("CameraVectorWS"), T=(body, "Normal")), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done("MORPH_TARGETS")


def moss():
    g = yo.Graph("M_Boar_Moss", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True, tangent_space_normal=False)
    col, pos = yo.vertex(g), yo.ref_position(g)
    c = g.custom("""
float n = Texture2DSample(Cloud, CloudSampler, Pos.xz*.006+Pos.y*.004).a;
float f = Texture2DSample(Cloud, CloudSampler, Pos.xy*.045+Pos.z*.031).a;
float3 c = lerp(Deep, lerp(Green, Straw, smoothstep(.35, .72, n*.6+Col.r*.4)), smoothstep(.0, .75, Col.r*.75+f*.35));
Back = c*.3;
return c;""", 3, extra=[("Back", 3)], Cloud=g.node("TextureObject", texture=u.load_asset(SHARED + "/T_YokuryuFlame")), Col=col, Pos=pos,
                 Deep=(.018, .017, .008), Green=(.078, .072, .027), Straw=(.155, .115, .050))
    g.out(c, "BASE_COLOR")
    g.out((c, "Back"), "SUBSURFACE_COLOR")
    # 1本ずつの葉の向きをそのまま使うと、ばらばらに光る。上向きに寄せて、ひとかたまりに見せる
    g.out(g.custom("return normalize(N*.55 + float3(0, 0, Soft));", 3, N=g.node("VertexNormalWS"), Soft=.75), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", .05), "SPECULAR")
    return g.done("MORPH_TARGETS")


def garland():
    g = yo.Graph("M_Boar_Garland", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True)
    c = g.custom("""
float bead = step(.6, Col.r), f = Texture2DSample(Cloud, CloudSampler, Pos.xy*.06+Pos.z*.05).a;
float grain = Texture2DSample(Cloud, CloudSampler, float2(Pos.x*.05+Pos.y*.05, Pos.z*.35)).a;
float3 straw = lerp(StrawDark, StrawLight, smoothstep(.0, .62, Col.r*.85+f*.2));
straw = lerp(straw, Flower, smoothstep(.52, .60, frac(Col.r*23.7))*step(.25, Col.r)*.45);      // 乾いた花びら
Back = straw*.5*(1.-bead);
Rough = lerp(.95, .62, bead);
return lerp(straw, Wood*lerp(.45, 1.25, grain), bead);""", 3, extra=[("Back", 3), ("Rough", 1)],
                 Cloud=g.node("TextureObject", texture=u.load_asset(SHARED + "/T_YokuryuFlame")), Col=yo.vertex(g), Pos=yo.ref_position(g),
                 StrawDark=(.040, .023, .013), StrawLight=(.230, .145, .072), Flower=(.16, .070, .048), Wood=(.19, .105, .055))
    g.out(c, "BASE_COLOR")
    g.out((c, "Back"), "SUBSURFACE_COLOR")
    g.out((c, "Rough"), "ROUGHNESS")
    g.out(g.param("Specular", .2), "SPECULAR")
    return g.done("MORPH_TARGETS")


def eye():
    """濡れた暗い茶の目。伏せた瞳と、上の縁に浮かぶ細い光で、悲しそうに見せる"""
    g = yo.Graph("M_Boar_Eye", shading_model=M.MSM_CLEAR_COAT)
    c = g.custom("""
float side = Pos.y < 0. ? 1. : -1.;
float3 d = normalize(Pos - float3(Centre.x, Centre.y*side, Centre.z)), G = normalize(float3(Gaze.x, Gaze.y*side, Gaze.z - Droop*lerp(.4, 1., Corruption)));
float a = degrees(acos(clamp(dot(d, G), -1., 1.)));
float3 R1 = normalize(cross(float3(0, 0, 1), G)), U1 = cross(G, R1); float w = atan2(dot(d, U1), dot(d, R1));
float fibre = Texture2DSample(Cloud, CloudSampler, float2(w*.95493, a*.006)).a;
float calm = 1.-saturate(Corruption); Pupil += 2.5*calm;      // 正気に戻ると、瞳がゆるみ、茶が温かくなり、涙が引く
float iris = 1.-smoothstep(Iris-4., Iris+3., a), pupil = 1.-smoothstep(Pupil-2.5, Pupil+2., a);
float3 warm = Brown*lerp(1., 1.3, calm);
float3 c = lerp(White, lerp(warm*lerp(.5, 1.6, fibre), warm*.18, smoothstep(Iris*.66, Iris, a)), iris);
c = lerp(c, .0008, pupil);
// 下のまぶたにたまる涙の光と、上からのやわらかい空の映り込み
float3 H = normalize(V + normalize(float3(0, 0, 1) + V*.35)*1.15);
float sky = smoothstep(lerp(.955, .965, calm), lerp(.985, .992, calm), dot(N, H))*lerp(1., .8, calm), wet = smoothstep(.10, .0, abs(d.z+.60))*smoothstep(.0, .5, dot(N, V));
Glow = sky*SkyGlint*lerp(.6, 1., fibre) + wet*Tear*(1.-calm*.7) + c*lerp(.10, .22, calm);
return c;""", 3, extra=[("Glow", 3)], Cloud=g.node("TextureObject", texture=u.load_asset(SHARED + "/T_YokuryuFlame")), Pos=yo.ref_position(g), N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"),
                 Centre=EYE, Gaze=GAZE, Corruption=1., Droop=.20, Iris=47., Pupil=21., Brown=(.060, .026, .010), White=(.030, .022, .017), SkyGlint=(.34, .37, .42), Tear=(.060, .058, .060))
    g.out(c, "BASE_COLOR")
    g.out((c, "Glow"), "EMISSIVE_COLOR")
    g.out(g.param("Roughness", .35), "ROUGHNESS")
    g.out(g.param("ClearCoat", 1.), "CUSTOM_DATA0")
    g.out(g.param("ClearCoatRoughness", .06), "CUSTOM_DATA1")
    return g.done("MORPH_TARGETS")


def model():
    """メッシュを、ふさがった胸の岩（シェイプキー Healed）ごと取り込む"""
    kind = u.FBXImportType.FBXIT_SKELETAL_MESH
    o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=kind, import_mesh=True, import_as_skeletal=True,
              import_animations=False, import_materials=False, import_textures=False, create_physics_asset=False)
    props(o.get_editor_property("skeletal_mesh_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False, import_meshes_in_bone_hierarchy=True, import_morph_targets=True,
          vertex_color_import_option=u.VertexColorImportOption.REPLACE, normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
          use_t0_as_ref_pose=False, update_skeleton_reference_pose=False, preserve_smoothing_groups=True)
    old = yo.existing("SK_Ooinoshishi")
    if old:                                     # 上書きの時は、前に取り込んだ時の設定が使われる
        props(old.get_editor_property("asset_import_data"), import_morph_targets=True)
    mesh = check(yo.run_import(SOURCE, "SK_Ooinoshishi", o), "SK_Ooinoshishi")
    check(healed_shape(mesh), "シェイプキー Healed が入らない")
    return mesh


def healed_shape(mesh):
    """ふさがった胸の岩（シェイプキー Healed）が入ったモデルか。入っていれば、底の板は持ち上げない"""
    return bool(mesh) and "Healed" in [str(n) for n in mesh.get_all_morph_target_names()]


def materials(lift=True):
    texture("OoinoshishiRock", "T_BoarRock")
    ash, dark = ash_part(texture("UroAsh", "T_UroAsh")), hole_part(lift)
    stone("M_Boar_Stone", ROCKS, ash, "return 0.;", ("NIAGARA_MESH_PARTICLES",))           # 飛び散る石。灰は乗らない
    return {"M_Boar_Rock": stone("M_Boar_Rock", ROCKS, ash, "return Col.g;"), "M_Boar_Tusk": stone("M_Boar_Tusk", TUSK, ash, "return Col.g;"),
            "M_Boar_Ash": stone("M_Boar_Ash", ROCKS, ash, "return .97;"), "M_Boar_Hole": hole(dark, ash, lift), "M_Boar_Eye": eye(), "M_Boar_Moss": moss(), "M_Boar_Garland": garland()}


def stones():
    for name in ("SM_BoarStone", "SM_BoarChip"):
        kind = u.FBXImportType.FBXIT_STATIC_MESH
        o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=kind,
                  import_mesh=True, import_as_skeletal=False, import_animations=False, import_materials=False, import_textures=False)
        props(o.get_editor_property("static_mesh_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False, combine_meshes=True, auto_generate_collision=False,
              generate_lightmap_u_vs=False, build_nanite=False, vertex_color_import_option=u.VertexColorImportOption.REPLACE)
        mesh = check(yo.run_import(TEXTURES.parent / "meshes" / (name + ".fbx"), name, o), name)
        mesh.set_material(0, yo.existing("M_Boar_Stone"))
        yo.save(mesh)


HEAL = [(0, 0.), (3, 0.), (8, .06), (12, .24), (15, .52), (18, .80), (22, .95), (27, 1.), (96, 1.)]       # Awaken の何コマ目に、胸がどれだけふさがるか


def heal(s, name):
    """Healed の動きを Awaken だけに持たせる。ほかの動きに入っている 0 は外し、ゲームからの値を上書きさせない"""
    lib = u.AnimationLibrary
    if lib.does_curve_exist(s, "Healed", u.RawCurveTrackTypes.RCT_FLOAT):
        lib.remove_curve(s, "Healed")
    if name == "Awaken":
        lib.add_curve(s, "Healed", u.RawCurveTrackTypes.RCT_FLOAT, False)
        lib.add_float_curve_keys(s, "Healed", [f/30. for f, _ in HEAL], [v for _, v in HEAL])


def healed_stand():
    """胸がふさがったまま立つ姿 AS_Ooinoshishi_StandHealed。見比べの場面の、正気の段階で使う"""
    name = "AS_Ooinoshishi_StandHealed"
    if not yo.existing(name):
        check(yo.assets.duplicate_asset(f"{ROOT}/AS_Ooinoshishi_Stand", f"{ROOT}/{name}"), name)
    s = yo.existing(name)
    u.AnimationLibrary.remove_curve(s, "Healed")
    u.AnimationLibrary.add_curve(s, "Healed", u.RawCurveTrackTypes.RCT_FLOAT, False)
    u.AnimationLibrary.add_float_curve_keys(s, "Healed", [0., 1/30.], [1., 1.])
    yo.save(s)


def motions(rig):
    """FBX に入っている動きを全部取り込み、AS_Ooinoshishi_動きの名前 にそろえる。動きが増えても、ここは直さなくてよい"""
    def sequences():
        found = [yo.assets.load_asset(p) for p in yo.assets.list_assets(ROOT, recursive=False, include_folder=False) if re.search(r"/(AS_)?Ooinoshishi", p)]
        return [a for a in found if isinstance(a, u.AnimSequence)]
    for path in [s.get_path_name() for s in sequences()]:
        check(yo.assets.delete_asset(path), path)
    kind = u.FBXImportType.FBXIT_ANIMATION
    o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=u.FBXImportType.FBXIT_SKELETAL_MESH,
              import_mesh=False, import_as_skeletal=True, import_animations=True, import_materials=False, import_textures=False, skeleton=rig)
    props(o.get_editor_property("anim_sequence_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False,
          import_meshes_in_bone_hierarchy=True, use_default_sample_rate=True, preserve_local_transform=True,
          animation_length=u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    yo.run_import(SOURCE, "Ooinoshishi", o)
    names = []
    for s in sequences():
        name = re.split(r"[_|]", s.get_name())[-1]
        name = "Stand" if name in ("Ooinoshishi", "Anim") else name        # 動きが1つだけの FBX では、名前が付かない
        check(name not in names, f"同じ名前の動き {name}")
        names.append(name)
        yo.assets.rename_asset(s.get_path_name(), f"{ROOT}/AS_Ooinoshishi_{name}")
        s = check(yo.existing("AS_Ooinoshishi_" + name), name)
        heal(s, name)
        yo.save(s)
        u.log(f"HORO_MOTION {name} {s.get_play_length():.3f}s")
    check("Stand" in names, "Stand がない")
    healed_stand()


def main():
    with home():
        mesh = model()
        mats = materials(not healed_shape(mesh))
        u.log(f"HORO_HEALED_SHAPE {healed_shape(mesh)}")
        slots = mesh.get_editor_property("materials")
        for i, slot in enumerate(slots):
            name = str(slot.material_slot_name)
            slot.material_interface = check(mats.get(name), name)
            slots[i] = slot
        mesh.set_editor_property("materials", slots)
        rig = mesh.get_editor_property("skeleton")
        yo.save(rig)
        yo.save(mesh)
        motions(rig)
        stones()
        b = mesh.get_bounds()
        u.log(f"size_cm={b.box_extent*2.} at={b.origin}")
    u.log("HORO_OOINOSHISHI_OK")


if __name__ == "__main__":
    main()
