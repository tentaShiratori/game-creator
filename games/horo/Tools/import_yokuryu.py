"""翼龍ホロの取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=import_yokuryu.py

炎の素材 textures/YokuryuFlame.tga は make_yokuryu_flame.py が作る。
SourceArt/yokuryu/yokuryu.fbx がなければ、材質だけを作る。
"""
from pathlib import Path
import unreal as u

ROOT = "/Game/Horo/Yokuryu"
PROJECT = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
SOURCE = PROJECT / "SourceArt/yokuryu/yokuryu.fbx"
FLAME = PROJECT / "Tools/textures/YokuryuFlame.tga"
REGION = "WingFire"
SLOTS = ["Obsidian", "Ember", "WingFire", "HornFracture", "EyeIris", "EyePupil", "Fang"]
assets = u.get_editor_subsystem(u.EditorAssetSubsystem)
tools = u.AssetToolsHelpers.get_asset_tools()
edit = u.MaterialEditingLibrary
OUT = u.CustomMaterialOutputType


def check(value, message):
    if not value:
        raise RuntimeError(message)
    return value


def props(obj, **values):
    for key, value in values.items():
        obj.set_editor_property(key, value)
    return obj


def save(obj):
    check(assets.save_loaded_asset(obj, False), "Cannot save " + obj.get_name())


def existing(name):
    path = ROOT + "/" + name
    return assets.load_asset(path) if assets.does_asset_exist(path) else None


def run_import(source, name, options=None):
    task = props(u.AssetImportTask(), filename=str(source), destination_path=ROOT, destination_name=name,
                 automated=True, replace_existing=True, save=True)
    if options:
        task.set_editor_property("options", options)
    # Interchange は素材に取り込み元の絶対パスを残すので、止めて取り込む
    flags = ["Interchange.FeatureFlags.Import." + kind for kind in ("FBX", "TGA")]
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    flags = [f for f in flags if u.SystemLibrary.get_console_variable_bool_value(f)]
    try:
        for flag in flags:
            u.SystemLibrary.execute_console_command(world, flag + " 0")
        tools.import_asset_tasks([task])
    finally:
        for flag in flags:
            u.SystemLibrary.execute_console_command(world, flag + " 1")
    check(task.imported_object_paths, "Import failed: " + name)
    return existing(name)


def import_mesh(source, name="SK_Yokuryu"):
    kind = u.FBXImportType.FBXIT_SKELETAL_MESH
    options = props(u.FbxImportUI(), automated_import_should_detect_type=False,
                    mesh_type_to_import=kind, original_import_type=kind, import_mesh=True,
                    import_as_skeletal=True, import_animations=False, import_materials=False,
                    import_textures=False, create_physics_asset=False)
    props(options.get_editor_property("skeletal_mesh_import_data"),
          convert_scene=True, convert_scene_unit=True, force_front_x_axis=False, import_meshes_in_bone_hierarchy=True,
          vertex_color_import_option=u.VertexColorImportOption.REPLACE,
          normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
          use_t0_as_ref_pose=False, update_skeleton_reference_pose=False, preserve_smoothing_groups=True)
    return check(run_import(source, name, options), name)


MOTIONS = ("Idle", "Walk", "Fly", "Attack", "AkatsukiOtoshi", "Stand")


def import_motions(rig):
    """動きを全部取り込み、AS_Yokuryu_動きの名前 にそろえる。"""
    def sequences():
        found = [assets.load_asset(p) for p in assets.list_assets(ROOT, recursive=False, include_folder=False)]
        return [a for a in found if isinstance(a, u.AnimSequence)]

    for path in [seq.get_path_name() for seq in sequences()]:
        check(assets.delete_asset(path), path)
    kind = u.FBXImportType.FBXIT_ANIMATION
    options = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind,
                    original_import_type=u.FBXImportType.FBXIT_SKELETAL_MESH, import_mesh=False, import_as_skeletal=True,
                    import_animations=True, import_materials=False, import_textures=False, skeleton=rig)
    props(options.get_editor_property("anim_sequence_import_data"), convert_scene=True, convert_scene_unit=True,
          force_front_x_axis=False, import_meshes_in_bone_hierarchy=True, use_default_sample_rate=True,
          preserve_local_transform=True, animation_length=u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    run_import(SOURCE, "Yokuryu", options)
    for seq in sequences():
        name = next((m for m in MOTIONS if seq.get_name().endswith(m)), None)
        check(name, f"知らない動き {seq.get_name()}")
        assets.rename_asset(seq.get_path_name(), f"{ROOT}/AS_Yokuryu_{name}")
    for name in MOTIONS:
        seq = check(existing("AS_Yokuryu_" + name), f"Missing {name}")
        save(seq)
        u.log(f"HORO_MOTION {name} {seq.get_play_length():.3f}s")


def flame_texture():
    tex = run_import(FLAME, "T_YokuryuFlame")
    props(tex, srgb=False, compression_settings=u.TextureCompressionSettings.TC_BC7,
          address_x=u.TextureAddress.TA_WRAP, address_y=u.TextureAddress.TA_WRAP)
    save(tex)
    return tex


class Graph:
    """HLSL を主役にした材質。つまみはすべて Parameter として外へ出す。"""

    def __init__(self, name, **settings):
        self.mat = existing(name) or tools.create_asset(name, ROOT, u.Material, u.MaterialFactoryNew())
        edit.delete_all_material_expressions(self.mat)
        props(self.mat, **settings)
        self.row = 0

    def node(self, kind, **values):
        expr = edit.create_material_expression(self.mat, getattr(u, "MaterialExpression" + kind),
                                               -1500 + 300*(self.row % 4), 190*(self.row//4))
        self.row += 1
        return props(expr, **values)

    def param(self, key, value):
        if isinstance(value, tuple):
            return self.node("VectorParameter", parameter_name=key, default_value=u.LinearColor(*value, 1.))
        return self.node("ScalarParameter", parameter_name=key, default_value=float(value))

    def link(self, src, expr, pin):
        source, output = src if isinstance(src, tuple) else (src, "")
        check(edit.connect_material_expressions(source, output, expr, pin), f"{self.mat.get_name()}.{pin}")

    def custom(self, code, size, extra=(), **inputs):
        """inputs は名前がそのまま HLSL の変数になる。数や組はつまみになる。"""
        expr = self.node("Custom", code=code, output_type=getattr(OUT, f"CMOT_FLOAT{size}"))
        pins = []
        for key in inputs:
            pins.append(props(u.CustomInput(), input_name=key))
        props(expr, inputs=pins, additional_outputs=[
            props(u.CustomOutput(), output_name=n, output_type=getattr(OUT, f"CMOT_FLOAT{s}")) for n, s in extra])
        for key, src in inputs.items():
            if isinstance(src, (int, float)) or (isinstance(src, tuple) and isinstance(src[0], (int, float))):
                src = self.param(key, src)
                if isinstance(src, u.MaterialExpressionVectorParameter):
                    src = (src, "")
            self.link(src, expr, key)
        return expr

    def out(self, src, prop):
        source, output = src if isinstance(src, tuple) else (src, "")
        check(edit.connect_material_property(source, output, getattr(u.MaterialProperty, "MP_" + prop)), prop)

    def done(self, *usages, skeletal=True):
        for usage in (("SKELETAL_MESH",) if skeletal else ()) + usages:
            edit.set_base_material_usage(self.mat, getattr(u.MaterialUsage, "MATUSAGE_" + usage))
        errors = edit.recompile_material(self.mat)
        check(not errors, f"{self.mat.get_name()} {errors}")
        save(self.mat)
        return self.mat


# ひびの光は胸から外へ、ゆっくり広がるように脈打つ。溝の底ほど白熱し、縁は赤く沈む。
EMBER = """
float b = saturate(Col.b);
float wave = sin(Time*PulseSpeed*6.2832 - distance(Pos, HeartPos)*.011);
float pulse = lerp(1., .5+.5*wave, PulseDepth);
float2 q = Pos.yz*.012 + Pos.x*.007;
float n = Texture2DSample(Tex, TexSampler, q + float2(0, -Time*.05)).a;
float n2 = Texture2DSample(Tex, TexSampler, q*2.7 + float2(Time*.03, Time*.04)).a;
float heat = pow(b, Focus)*lerp(.55, 1.25, n*.6+n2*.4)*pulse;
float3 c = lerp(Deep, Glow, saturate(heat*1.6));
c = lerp(c, Hot, smoothstep(.55, 1.15, heat));
return c*pow(heat, 1.35)*Power;
"""
EMBER_KNOBS = dict(Deep=(.75, .07, .004), Glow=(1., .27, .022), Hot=(1., .62, .16), HeartPos=(0., 66., 140.),
                   PulseSpeed=.22, PulseDepth=.42)

OBSIDIAN = """
// 薄い膜の干渉をまねた色。面ごとの厚み(R)と見る角度で、緑、青、紫を行き来する。
float nv = saturate(dot(N, V));
float n = Texture2DSample(Tex, TexSampler, Pos.yz*.0061+Pos.x*.0043).a;
float vein = Texture2DSample(Tex, TexSampler, Pos.zy*.013+Pos.x*.009+Col.r*3.1).g;
float phase = frac(Col.r*7.31)*Variation + (1.-nv)*Angle + (n-.5)*Drift;
phase = frac(phase);
float3 film = phase < .54 ? lerp(Gold, Green, smoothstep(0., .13, phase))
            : phase < .68 ? lerp(Green, Blue, smoothstep(.54, .66, phase))
            : lerp(Blue, Violet, smoothstep(.68, .76, phase));
film = lerp(film, Gold, smoothstep(.96, 1., phase));
// 虹色は一部の面だけに強く出る。残りはほぼ黒いガラス。
float amount = smoothstep(.36, .92, Col.g)*lerp(.45, 1.2, vein);
// 胴、翼の腕、ももの所々の面にも散らす。面の細かい頭には出さない
float head = smoothstep(150., 185., Pos.y);
float bevel = step(.93, Col.r)*step(abs(Col.g-.12), .025)*step(Col.b, .01);
float mirror = smoothstep(.90, .985, dot(N, normalize(V+normalize(LightDir.xyz))));    // 主光をまともに映す面は抑える
amount = max(amount, step(1.-Scatter, frac(Col.r*57.3))*step(Col.g, .11)*(1.-bevel)*(1.-head)*lerp(.30, .85, vein)*(1.-.8*mirror));
// 残りの面にも、よく見ると分かるだけの色を沈める。真っ黒の一枚板に見せない
amount = max(amount, Quiet*frac(Col.r*13.7)*lerp(.3, 1.5, vein));
float3 tint = film*amount*Iridescence;
Metal = saturate(amount*1.6);
Rough = lerp(GlassRoughness, FilmRoughness, Metal) + (Col.r-.5)*.08;
Coat = lerp(GlassCoat, FilmCoat, Metal);
// 面の境目の細い面取り（R=.95, G=.12 が目印）は、ふだんは黒く沈める。
// 光に向いた角と輪郭だけ、途切れながら縁の光を拾う。面の細かい頭ではほぼ出さない
float broken = smoothstep(.62, .80, n);
float lit = bevel*broken*smoothstep(.45, .85, dot(N, normalize(LightDir.xyz)))*(1.-.92*head);
Metal = lerp(Metal, lit, bevel);
Rough = lerp(Rough, .5, bevel);
Coat *= 1.-bevel;
float edge = pow(1.-nv, 3.);
// ガラスの縁に向こうの空がにじむ
Emit = (edge*lerp(1., 1.+1.5*broken, bevel))*Transmit*TransmitColor;
// 黒い面どうしの薄い濃淡。周りを弱く広く映した見え方を、面の向きから作る。どの場所でも形が読める。
// 上を向く面は暗い青紫、下を向く面は暗い茶。見る側の斜め上を向く面ほど明るい
float3 right = normalize(cross(float3(0, 0, 1), V) + 1e-4);
float facing = saturate(dot(N, normalize(V*.55 + float3(0, 0, .75) + right*.45))*.5+.5);
float grain = lerp(lerp(.25, 1.75, frac(Col.r*23.7)), 1., bevel);
// 反対側の低い所からの、暗い茶の映り込み。横や前を向く面（顔、胸、脚）を読ませる
float low = saturate(dot(N, normalize(V*.75 - right*.6 - float3(0, 0, .15)))*.5+.5);
float3 tone = (lerp(FacetWarm, FacetCool, smoothstep(-.35, .45, N.z))*(.03 + 1.9*pow(facing, 9.))
             + FacetWarm*.75*pow(low, 10.))*grain;
Emit += tone*FacetTone*(1.+HeadTone*head)*(1.-saturate(amount*2.));
return lerp(lerp(BaseColor, tint, saturate(amount*1.6)), lerp(BaseColor, EdgeColor, lit), bevel);
"""

FIRE = """
// U=根元から外へ流れる向き、V=前の骨から後ろの骨。R=1 は折れた角の火。
float horn = step(.985, Col.r);
float s = UV.x, a = UV.y, edge = saturate(Col.b);
float seed = Col.r*5.17;
float t = Time*lerp(Speed, Speed*1.5, horn) + seed*3.;
float2 tile = lerp(float2(TileAcross, TileAlong), float2(.22, .3), horn);
float2 base = float2(a*tile.x + seed, s*tile.y);

// 揺らぎ: 先へ行くほど大きくうねる
float w1 = Texture2DSample(Tex, TexSampler, base*.45 + float2(.13, -t*.32)).a - .5;
float w2 = Texture2DSample(Tex, TexSampler, base*1.1 + float2(-t*.05, -t*.55)).a - .5;
float w3 = Texture2DSample(Tex, TexSampler, base*float2(1.9, 2.6) + float2(.31, -t*.95)).a - .5;
float2 warp = float2(w1*.24 + w2*.17 + w3*.06, w2*.10 + w3*.03)*(.3+s)*Turbulence;

// 奥の層は視線に合わせてずらし、膜に厚みを出す
float2 par = float2(ViewT.y*tile.x, ViewT.x*tile.y)*Depth;
float2 p = base + warp;
// 筋の網は、膜の上で縦横の比が崩れない大きさで貼る。引き伸ばすと毛並みに見える
float2 q = float2(a*WebAcross + seed, s*WebAlong) + warp*float2(.45, .9);
float f1 = Texture2DSample(Tex, TexSampler, q + float2(0, -t*.75)).r;
float f2 = Texture2DSample(Tex, TexSampler, q*float2(1.7, 1.45) + float2(.37, -t*1.15)).r;
float sheet = Texture2DSample(Tex, TexSampler, p*float2(.8, .7) + float2(.71, -t*.40)).g;
float back = Texture2DSample(Tex, TexSampler, q*1.15 + par + float2(.52, -t*.5)).r;
float rag = Texture2DSample(Tex, TexSampler, p*float2(1.05, .62) + float2(.19, -t*.46)).g;
float rag2 = Texture2DSample(Tex, TexSampler, p*float2(1.5, 1.05) + float2(.44, -t*.70)).b;

// 折れた角の火は、うねりながら細く高く立ちのぼる一筋
float mid = .5 + .30*s*sin(s*7. - t*5.) + .10*s*sin(s*15. - t*9.);
float thin = lerp(.46, .05, pow(s, .55))*(.8 + .4*w2);
float wisp = smoothstep(thin, thin*.35, abs(a-mid))*smoothstep(1., .8, s + w1*.35);

// 縁のちぎれ。流れに沿った舌の形で削る
float body = rag*.66 + rag2*.34;
float across = lerp(0., pow(abs(a*2.-1.), 2.)*.95 + s*.42 - .16, horn);
float cut = pow(edge, 1.25)*Tatter + across - .12;
float m = smoothstep(cut, cut+lerp(.20, .30, horn), body);
m = lerp(m, wisp, horn);
float rim = saturate(1.-abs(body-cut-.09)/.09)*smoothstep(.05, .4, edge)*(1.-horn);

float f3 = Texture2DSample(Tex, TexSampler, q*float2(2.6, 2.1) + float2(.83, -t*1.6)).r;
float fil = pow(f1, 1.35)*.95 + pow(f2, 1.5)*.55 + pow(f3, 1.6)*.25;          // 細い筋。素材の時点で網になっている
fil *= lerp(.55, 1.30, sheet);
float root = pow(saturate(1.-s), 2.2);
float heat = .10 + sheet*.12 + fil*.95 + back*.10 + root*.40*(1.-horn) + rim*.06 + horn*(.30 + .30*(1.-s));

float3 c = lerp(Deep, Mid, smoothstep(.10, .72, heat));
c = lerp(c, Bright, smoothstep(.50, 1.0, heat));
c = lerp(c, Hot, smoothstep(.95, 1.6, heat));
// 出す光の量と、背景を隠す割合は別に決める。明るい空でも橙のまま、縁へ行くほど透ける
float glow = saturate(lerp(BodyGlow, 1., smoothstep(.3, .95, heat)) + root*.35)*m;
Alpha = saturate(m*lerp(BodyOpacity, EdgeOpacity, smoothstep(.55, 1., edge)*(1.-horn)));
return c*glow*Power;
"""

SWAY = """
float horn = step(.985, Col.r);
float s = UV.x, a = UV.y, t = Time;
float w = sin(t*2.6 - s*7. + Col.r*20. + a*3.)*.6 + sin(t*4.3 - s*12. + Col.r*31.)*.4;
float hold = lerp(4.*a*(1.-a)*s, s*s, horn);
return N*w*hold*lerp(Sway, 1.6, horn) + float3(0, 0, 1)*horn*s*HornRise;
"""


# 粒ごとの火。T=生まれてから消えるまで 0..1、R=粒ごとの乱数
SPARK = """
float2 d = (UV-.5)*2.;
float r = saturate(1.-dot(d, d));
float core = pow(r, 5.) + .22*pow(r, 1.5);
float flick = .65 + .35*sin(Time*lerp(14., 31., R) + R*40.);
float3 c = lerp(float3(1., .46, .09), float3(1., .16, .012), smoothstep(.1, .8, T));
float life = smoothstep(1., .55, T)*smoothstep(0., .06, T);
Alpha = saturate(core*3.)*life;
return c*core*flick*life*Power;
"""
WISP = """
// 縦が進む向き。先が細い舌の形を、翼と同じ模様で削る
float s = 1.-UV.y, a = UV.x*2.-1.;
float t = Time*.5 + R*13.7;
float w = Texture2DSample(Tex, TexSampler, float2(UV.x*.16+R*3.3, s*.25-t*.9)).a - .5;
a += w*1.1*s;
float2 p = float2(a*.13+R*7.1, s*.30-t*1.1);
float body = Texture2DSample(Tex, TexSampler, p).g*.6 + Texture2DSample(Tex, TexSampler, p*1.7+.3).b*.4;
float f = Texture2DSample(Tex, TexSampler, p*float2(1.3, 1.)).r;
float shape = saturate(1.-pow(abs(a)/max(.05, .85*pow(saturate(s*1.02), .5)*pow(saturate(1.-s), .55)*1.0), 1.6));
float cut = 1.05 - shape*1.05 + smoothstep(.15, 1., T)*.75;
float m = smoothstep(cut, cut+.28, body)*smoothstep(0., .18, T);
float heat = f*.9 + shape*.35 - T*.25;
float3 c = lerp(Deep, Mid, smoothstep(0., .45, heat));
c = lerp(c, Bright, smoothstep(.45, .95, heat));
Alpha = m*.95;
return c*m*lerp(.45, .95, saturate(heat))*Power;
"""
FIRE_COLORS = dict(Deep=(.36, .032, .002), Mid=(.85, .12, .008), Bright=(1.3, .36, .03))


def particle_material(name, flame):
    g = Graph(name, shading_model=u.MaterialShadingModel.MSM_UNLIT, blend_mode=u.BlendMode.BLEND_ALPHA_COMPOSITE, two_sided=True,
              enable_responsive_aa=True)
    common = dict(UV=g.node("TextureCoordinate"), Time=g.node("Time"), R=g.node("ParticleRandom"), T=g.node("ParticleRelativeTime"))
    if name == "M_FireSpark":
        fire = g.custom(SPARK, 3, extra=[("Alpha", 1)], Power=6., **common)
    else:
        fire = g.custom(WISP, 3, extra=[("Alpha", 1)], Tex=g.node("TextureObject", texture=flame), Power=1.5, **FIRE_COLORS, **common)
    g.out(fire, "EMISSIVE_COLOR")
    g.out((fire, "Alpha"), "OPACITY")
    return g.done("NIAGARA_SPRITES", skeletal=False)


def vertex(g):
    v = g.node("VertexColor")
    return g.custom("return float3(R,G,B);", 3, R=(v, "R"), G=(v, "G"), B=(v, "B"))


def ref_position(g):
    """骨で動く前の位置。模様が体に張り付く。"""
    pre = g.node("PreSkinnedPosition")
    inter = g.node("VertexInterpolator")
    g.link(pre, inter, "")
    return inter


def ember_code(g, tex, col, pos, power, focus):
    return g.custom(EMBER, 3, Tex=tex, Col=col, Pos=pos, Time=g.node("Time"), Power=power, Focus=focus, **EMBER_KNOBS)


def material(slot, flame):
    name = "M_" + slot
    M = u.MaterialShadingModel
    if slot == "Obsidian":
        g = Graph(name, shading_model=M.MSM_CLEAR_COAT, blend_mode=u.BlendMode.BLEND_OPAQUE)
        tex = g.node("TextureObject", texture=flame)
        col, pos = vertex(g), ref_position(g)
        body = g.custom(OBSIDIAN, 3, extra=[("Metal", 1), ("Rough", 1), ("Coat", 1), ("Emit", 3)],
                        Tex=tex, Col=col, Pos=pos, N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"),
                        BaseColor=(.007, .0075, .011), Gold=(.30, .28, .035), Green=(.013, .225, .100), Blue=(.012, .10, .25),
                        Violet=(.24, .045, .52), Scatter=.09, LightDir=(-.64, .13, .75), Variation=.55, Angle=.75, Drift=.25, Iridescence=1.4,
                        Quiet=.13, FacetWarm=(.022, .0105, .006), FacetCool=(.0105, .0115, .028), FacetTone=1., HeadTone=1.3, GlassCoat=.012, FilmCoat=.04, EdgeColor=(.030, .034, .040), GlassRoughness=.58, FilmRoughness=.56, TransmitColor=(.32, .24, .42), Transmit=.10)
        g.out(body, "BASE_COLOR")
        g.out((body, "Metal"), "METALLIC")
        g.out((body, "Rough"), "ROUGHNESS")
        g.out(g.param("Specular", .04), "SPECULAR")
        g.out((body, "Coat"), "CUSTOM_DATA0")
        g.out(g.param("ClearCoatRoughness", .07), "CUSTOM_DATA1")
        # モデルでは、ひびに接する角だけ B=.07。そこから急に落として、ひびのすぐ近くだけをにじませる
        near = g.custom("return float3(0, 0, pow(saturate(Col.b/.07), Falloff)*.42);", 3, Col=col, Falloff=3.5)
        glow = ember_code(g, tex, near, pos, 1.6, 1.)
        g.out(g.custom("return A+B;", 3, A=(body, "Emit"), B=glow), "EMISSIVE_COLOR")
        return g.done()
    if slot == "Ember":
        g = Graph(name, shading_model=M.MSM_DEFAULT_LIT)
        tex = g.node("TextureObject", texture=flame)
        g.out(g.param("BaseColor", (.004, .0045, .007)), "BASE_COLOR")
        g.out(g.param("Roughness", .4), "ROUGHNESS")
        g.out(ember_code(g, tex, vertex(g), ref_position(g), 17., 1.), "EMISSIVE_COLOR")
        return g.done()
    if slot == "WingFire":
        g = Graph(name, shading_model=M.MSM_UNLIT, blend_mode=u.BlendMode.BLEND_ALPHA_COMPOSITE, two_sided=True,
                  enable_responsive_aa=True)     # 前のコマと混ぜると、速い筋がぼやける
        tex = g.node("TextureObject", texture=flame)
        col, uv, time = vertex(g), g.node("TextureCoordinate"), g.node("Time")
        view = g.node("Transform", transform_source_type=u.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
                      transform_type=u.MaterialVectorCoordTransform.TRANSFORM_TANGENT)
        g.link(g.node("CameraVectorWS"), view, "")
        fire = g.custom(FIRE, 3, extra=[("Alpha", 1)], Tex=tex, UV=uv, Col=col, Time=time, ViewT=view,
                        Speed=.62, Turbulence=1.25, Depth=.10, TileAcross=.62, TileAlong=.44, WebAcross=.36, WebAlong=1.0, Tatter=.74,
                        BodyGlow=.60, BodyOpacity=.98, EdgeOpacity=.92, Power=1.5, **FIRE_COLORS,
                        Hot=(1.9, 1.0, .28))
        g.out(fire, "EMISSIVE_COLOR")
        g.out((fire, "Alpha"), "OPACITY")
        g.out(g.custom(SWAY, 3, UV=uv, Col=col, Time=time, N=g.node("VertexNormalWS"), Sway=9., HornRise=9.), "WORLD_POSITION_OFFSET")
        return g.done()
    if slot == "HornFracture":
        g = Graph(name, shading_model=M.MSM_DEFAULT_LIT)
        tex = g.node("TextureObject", texture=flame)
        g.out(g.param("BaseColor", (.02, .012, .012)), "BASE_COLOR")
        g.out(g.param("Roughness", .45), "ROUGHNESS")
        glow = g.custom("float n=Texture2DSample(Tex,TexSampler,Pos.xy*.02+float2(Time*.05,-Time*.09)).a;"
                        "float n2=Texture2DSample(Tex,TexSampler,Pos.yx*.05-Time*.07).a;"
                        "float h=n*.6+n2*.4; return lerp(Low,High,smoothstep(.3,.8,h))*lerp(.5,1.3,h)*Power;", 3,
                        Tex=tex, Pos=ref_position(g), Time=g.node("Time"), Low=(.9, .12, .008), High=(1., .55, .12), Power=3.)
        g.out(glow, "EMISSIVE_COLOR")
        return g.done()
    if slot == "EyeIris":
        g = Graph(name, shading_model=M.MSM_CLEAR_COAT)
        col = vertex(g)
        g.out(col, "BASE_COLOR")
        g.out(g.param("Roughness", .25), "ROUGHNESS")
        g.out(g.param("ClearCoat", 1.), "CUSTOM_DATA0")
        g.out(g.param("ClearCoatRoughness", .04), "CUSTOM_DATA1")
        g.out(g.custom("return Col*Glow;", 3, Col=col, Glow=1.6), "EMISSIVE_COLOR")
        return g.done()
    g = Graph(name, shading_model=M.MSM_DEFAULT_LIT)
    g.out(g.param("BaseColor", (.001, .0006, .0005) if slot == "EyePupil" else (.055, .05, .06)), "BASE_COLOR")
    g.out(g.param("Roughness", .1 if slot == "EyePupil" else .28), "ROUGHNESS")
    return g.done()


def materials():
    flame = flame_texture()
    for name in ("M_FireSpark", "M_FireWisp"):
        particle_material(name, flame)
    return {slot: material(slot, flame) for slot in SLOTS}


def assign(mesh, mats):
    slots = mesh.get_editor_property("materials")
    for i, slot in enumerate(slots):
        slot.material_interface = check(mats.get(str(slot.material_slot_name)[2:]), str(slot.material_slot_name))
        slots[i] = slot
    mesh.set_editor_property("materials", slots)
    # 火の粉が翼の膜だけから出るように、炎の面に名前を付けておく
    part = props(u.SkeletalMeshSamplingRegion(), name=REGION, lod_index=0, support_uniformly_distributed_sampling=True,
                 material_filters=[props(u.SkeletalMeshSamplingRegionMaterialFilter(), material_name="M_WingFire")],
                 bone_filters=[props(u.SkeletalMeshSamplingRegionBoneFilter(), bone_name="root", include_or_exclude=True, apply_to_children=True)])
    mesh.set_editor_property("sampling_info", props(mesh.get_editor_property("sampling_info"), regions=[part]))
    # 火の粉の計算に要る面の情報を CPU 側にも残す
    u.SkeletalMeshEditorSubsystem.set_allow_cpu_access(mesh, True)
    save(mesh.get_editor_property("skeleton"))
    save(mesh)


def main():
    mats = materials()
    if SOURCE.is_file():
        mesh = import_mesh(SOURCE)
        assign(mesh, mats)
        import_motions(mesh.get_editor_property("skeleton"))
        u.log(f"size_cm={mesh.get_bounds().box_extent * 2.}")
    u.log("HORO_YOKURYU_OK")


if __name__ == "__main__":
    main()
