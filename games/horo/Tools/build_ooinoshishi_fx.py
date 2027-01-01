"""虚の穴からこぼれる黒い霧 NS_UroMist と、大猪の土ぼこり NS_BoarDust、石のかけら NS_BoarChips を作る。import_ooinoshishi.py のあとに動かす。

エディターの起動に -EnablePlugins=NiagaraToolsets が要る（作るときだけ。ゲームには要らない）。
霧は大猪に頼らない部品。+X を穴の外へ向けて置くと、下へこぼれて、当たり判定のある地面の上を流れる。
User.Corruption が 1 で出続け、下げると減り、0 で新しい霧が止まる（出た分は数秒で消える）。User.Size は穴の大きさ（1=半径32cm）。User.Sink は落ちる強さ（1=重く落ちる、0=落ちずに広がる）。User.Life は消えるまでの長さ。
土ぼこりとかけらは、地面に置いて出す。User.Burst=出した瞬間の量（1=足1つ分）、User.Rate=続けて出す量（1秒あたり）、User.Size=大きさ。
"""
import json
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import build_yokuryu_fx as nx

NAME = "NS_UroMist"
FLOAT = {"refPath": "/Script/Niagara.NiagaraFloat"}
# 霧が出る所（骨で動く前の位置）。穴の口の、少し下寄り
MOUTH = tuple(c + a*46. for c, a in zip(oo.HOLE, oo.AXIS))[:2] + (oo.HOLE[2] - 8.,)

MIST = """
// T=生まれてから消えるまで 0..1、R=粒ごとの乱数。生まれた時は小さく濃く、広がりながら薄くなる
float2 d = (UV-.5)*2.; float a = R*6.2832 + (R-.5)*T*1.6;
d = float2(d.x*cos(a)-d.y*sin(a), d.x*sin(a)+d.y*cos(a));
float grow = lerp(.36, 1., pow(T, .55)), r = length(d)/grow;
float2 q = d*.20 + R*float2(7.3, 3.1);
float n = Texture2DSample(Tex, TexSampler, q*1.5 + float2(0., Time*.03)).a*.6 + Texture2DSample(Tex, TexSampler, q*2.6 - float2(Time*.02, Time*.05)).a*.4;
float wisp = Texture2DSample(Tex, TexSampler, q*1.6 + n*.15).g;
float body = saturate(1.-r*r - (n-.30)*2.1*lerp(.7, 1.3, T));
Alpha = smoothstep(0., .8, body)*lerp(1., .35+.9*wisp, T)*smoothstep(0., .05, T)*pow(saturate(1.-T), 1.15)*Dense*Soft;
return lerp(Black, Edge, saturate(wisp*.9 - body*.6));
"""


def mist():
    g = yo.Graph("M_UroMist", shading_model=u.MaterialShadingModel.MSM_UNLIT, blend_mode=u.BlendMode.BLEND_TRANSLUCENT, two_sided=True)
    c = g.custom(MIST, 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), Time=g.node("Time"), R=g.node("ParticleRandom"), T=g.node("ParticleRelativeTime"),
                 Tex=g.node("TextureObject", texture=u.load_asset(oo.SHARED + "/T_YokuryuFlame")), Dense=.30, Black=(.0015, .0015, .002), Edge=(.022, .022, .027),
                 Soft=g.node("DepthFade", opacity_default=1., fade_distance_default=22.))
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done("NIAGARA_SPRITES", skeletal=False)


def hlsl(text):
    return {"struct": {"refPath": "/Script/NiagaraEditor.NiagaraExt_StackInputData_HlslExpression"}, "value": {"hlslExpression": text}}


def stream(name, rate, life, size, speed, axis, cone, fall, drag, curl, radius, rest):
    e = nx.Emitter(name)
    S, U = nx.SPAWN, nx.UPDATE
    e.put(nx.EMIT, "SpawnRate", "SpawnRate", hlsl(f"{rate:.1f}*saturate(User.Corruption*1.15-.15)"))
    for key, pair, scaled in (("Lifetime", life, False), ("Uniform Sprite Size", size, True)):
        for side, v in zip((" Min", " Max"), pair):
            e.put(S, "InitializeParticle", key + side, hlsl(f"{v:.2f}*User.Size") if scaled else hlsl(f"{v:.2f}*User.Life"))
    e.put(S, "ShapeLocation", "Sphere Radius", hlsl(f"{radius:.1f}*User.Size"))
    e.put(S, "AddVelocity", ["Velocity Speed", "Minimum"], speed[0])
    e.put(S, "AddVelocity", ["Velocity Speed", "Maximum"], speed[1])
    e.put(S, "AddVelocity", "Cone Axis", axis)
    e.put(S, "AddVelocity", "Cone Angle", cone)
    e.put(U, "GravityForce", "Gravity", hlsl(f"float3(0., 0., {fall:.1f}*User.Sink)"))
    e.put(U, "Drag", "Drag", drag)
    e.remove(U, "SolveForcesAndVelocity")
    if curl:
        noise = e.add(U, "Update/Forces/V2/CurlNoiseForce")
        e.put(U, noise, "Noise Strength", curl)
        e.put(U, noise, "Noise Frequency", 12.)
    hit = e.add(U, "Collision/Collision")                   # 地面で止まらず、上をすべって広がる
    e.put(U, hit, "Restitution", 0.)
    e.put(U, hit, "Friction", .02)
    e.put(U, hit, "Particle Radius Scale", rest)
    e.add(U, "Solvers/SolveForcesAndVelocity")
    e.renderer(Material=nx.path(f"{yo.ROOT}/M_UroMist"), Alignment="Unaligned", bCastShadows=False)


DUST = """
float2 d = (UV-.5)*2.; float a = R*6.2832 + (R-.5)*T*.9;
d = float2(d.x*cos(a)-d.y*sin(a), d.x*sin(a)+d.y*cos(a));
float r = length(d)/lerp(.45, 1., pow(T, .45));
float2 q = d*.22 + R*float2(5.3, 7.1);
float n = Texture2DSample(Tex, TexSampler, q*1.3).a*.6 + Texture2DSample(Tex, TexSampler, q*3.1 + T*.06).a*.4;
float body = saturate(1.-r*r - (n-.32)*lerp(1.2, 2.4, T));
Alpha = smoothstep(0., .75, body)*smoothstep(0., .04, T)*pow(saturate(1.-T), 1.5)*Dense*Soft;
return lerp(Shade, Lit, saturate(body*.5 + n*.7 - d.y*.12));
"""


def dust_look(name="M_BoarDust", dense=.55, shade=(.120, .108, .092), lit=(.300, .275, .238)):
    g = yo.Graph(name, shading_model=u.MaterialShadingModel.MSM_UNLIT, blend_mode=u.BlendMode.BLEND_TRANSLUCENT, two_sided=True)
    c = g.custom(DUST, 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), R=g.node("ParticleRandom"), T=g.node("ParticleRelativeTime"),
                 Tex=g.node("TextureObject", texture=u.load_asset(oo.SHARED + "/T_YokuryuFlame")), Dense=dense, Shade=shade, Lit=lit,
                 Soft=g.node("DepthFade", opacity_default=1., fade_distance_default=30.))
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done("NIAGARA_SPRITES", skeletal=False)


def thrown(name, count, life, size, speed, axis, cone, fall, drag, radius, mesh=False, floor=True, look="M_BoarDust", stone="SM_BoarChip"):
    """User.Burst 1 あたり count 個を一度に出し、User.Rate の分だけ出し続ける"""
    e = nx.Emitter(name)
    S, U = nx.SPAWN, nx.UPDATE
    e.put(nx.EMIT, "SpawnRate", "SpawnRate", hlsl(f"User.Rate*{count/10.:.2f}"))
    shot = e.add(nx.EMIT, "Emitter/SpawnBurst_Instantaneous")
    e.put(nx.EMIT, shot, "Spawn Count", {"struct": {"refPath": "/Script/NiagaraEditor.NiagaraExt_StackInputData_HlslExpression"}, "value": {"hlslExpression": f"int(User.Burst*{count:.1f}+.5)"}})
    e.pick(nx.EMIT, "EmitterState", "Loop Behavior", "Infinite")
    e.put(nx.EMIT, "EmitterState", "Loop Duration", 60.)
    if mesh:
        e.pick(S, "InitializeParticle", "Mesh Scale Mode", "Random Uniform")
    key = "Mesh Uniform Scale" if mesh else "Uniform Sprite Size"
    for side, i in ((" Min", 0), (" Max", 1)):
        e.put(S, "InitializeParticle", "Lifetime" + side, life[i])
        e.put(S, "InitializeParticle", key + side, hlsl(f"{size[i]:.3f}*User.Size"))
    e.put(S, "ShapeLocation", "Sphere Radius", hlsl(f"{radius:.1f}*User.Size"))
    for side, v in zip(("Minimum", "Maximum"), speed):
        e.put(S, "AddVelocity", ["Velocity Speed", side], hlsl(f"{v:.1f}*sqrt(User.Size)"))
    e.put(S, "AddVelocity", "Cone Axis", axis)
    e.put(S, "AddVelocity", "Cone Angle", cone)
    e.put(U, "GravityForce", "Gravity", (0., 0., fall))
    e.put(U, "Drag", "Drag", drag)
    e.remove(U, "SolveForcesAndVelocity")
    if floor:
        hit = e.add(U, "Collision/Collision")
        e.put(U, hit, "Restitution", .28)
        e.put(U, hit, "Friction", .35)
    e.add(U, "Solvers/SolveForcesAndVelocity")
    if mesh:
        first = e.add(S, "Spawn/Orientation/V3/InitialMeshOrientation")
        e.pick(S, first, "Mesh Orientation Mode", "Random")
        spin = e.add(U, "Update/Orientation/V3/UpdateMeshOrientation")
        e.put(U, spin, "Rotation Vector", (.6, .7, .3))
        e.put(U, spin, "Rotation Rate", hlsl("length(Particles.Velocity)*.0045"))      # 止まると回らない
        shrink = e.add(U, "Update/Size/ScaleMeshSize")
        e.put(U, shrink, "Scale Factor", {"struct": {"refPath": "/Script/NiagaraEditor.NiagaraExt_StackInputData_HlslExpression"}, "value": {"hlslExpression": "float3(1,1,1)*saturate((1.-Particles.NormalizedAge)*8.)"}})
        nx.tool("AddRenderer", newRendererLocation=e.ref(), rendererClass={"refPath": "/Script/Niagara.NiagaraMeshRendererProperties"})
        nx.tool("SetRendererData", rendererRef=e.ref(rendererIndex=1), rendererData={"propertyValues": json.dumps({"Meshes": [{"mesh": nx.path(f"{yo.ROOT}/{stone}")}], "bCastShadows": True})})
        nx.tool("RemoveRenderer", rendererRef=e.ref(rendererIndex=0))
    else:
        e.renderer(Material=nx.path(f"{yo.ROOT}/{look}"), Alignment="Unaligned", bCastShadows=False)


def knobs(**values):
    kind = {"classStructOrEnum": FLOAT, "bIsStatic": False}
    nx.tool("AddUserVariables", system=nx.SYSTEM, variablesToAdd=[{"name": "User." + n, "type": kind, "defaultValue": {"struct": FLOAT, "value": {"value": v}}} for n, v in values.items()])


def clear():
    """古い霧と、それを使う見比べの場面を、読みこむ前にファイルごと消す。残したまま作り直すと、保存した霧が壊れて次に読めなくなる"""
    for old in (yo.PROJECT / "Content/Horo/Ooinoshishi").glob("*"):
        if old.stem.startswith(("NS_", "L_Ooinoshishi", "LS_Ooinoshishi")):
            if not u.find_object(None, f"{oo.ROOT}/{old.stem}.{old.stem}"):
                old.unlink()
    u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([oo.ROOT], True)


def main():
    with oo.home():
        mist()
        clear()
        nx.begin(NAME)
        knobs(Corruption=1., Size=1., Sink=1., Life=1.)
        stream("Mist", 40., (2.8, 5.2), (46., 104.), (70., 170.), (.80, .52, -.30), 20., -105., .60, 70., 11., .20)
        stream("Grit", 34., (1.4, 3.), (2.2, 5.5), (50., 170.), (.75, .5, -.45), 32., -170., .7, 60., 18., .5)
        yo.save(yo.existing(NAME))
        dust_look()
        nx.begin("NS_BoarDust")
        knobs(Burst=1., Rate=0., Size=1.)
        thrown("Ring", 12, (.9, 2.), (70., 150.), (120., 330.), (0., 0., 1.), 88., 16., 2.6, 22., floor=False)       # 地面をはって広がる
        thrown("Plume", 7, (1.2, 2.6), (80., 180.), (60., 220.), (0., 0., 1.), 42., 10., 1.5, 26., floor=False)
        yo.save(yo.existing("NS_BoarDust"))
        nx.begin("NS_BoarChips")
        knobs(Burst=1., Rate=0., Size=1.)
        thrown("Chips", 12, (1.3, 2.4), (.05, .24), (220., 620.), (0., 0., 1.), 48., -980., .15, 16., mesh=True)
        thrown("Crumbs", 22, (.8, 1.7), (.015, .05), (180., 680.), (0., 0., 1.), 60., -980., .3, 18., mesh=True)
        thrown("Soil", 7, (.5, 1.2), (50., 110.), (120., 380.), (0., 0., 1.), 38., -260., 1.2, 16., floor=False)
        yo.save(yo.existing("NS_BoarChips"))
        dust_look("M_UroAshDust", .42, (.270, .262, .245), (.560, .540, .500))
        nx.begin("NS_UroAshPuff")                                       # 正気に戻る時に、はがれて舞い上がる灰
        knobs(Burst=1., Rate=0., Size=1.)
        thrown("Powder", 12, (.7, 1.7), (38., 86.), (30., 120.), (1., 0., .25), 62., 16., 1.9, 30., floor=False, look="M_UroAshDust")
        thrown("Flakes", 46, (1.2, 3.), (1.2, 4.2), (50., 210.), (1., 0., .3), 66., -14., 1.4, 32., floor=False, look="M_UroAshDust")
        yo.save(yo.existing("NS_UroAshPuff"))
    u.log("HORO_OOINOSHISHI_FX_OK")


if __name__ == "__main__":
    main()
