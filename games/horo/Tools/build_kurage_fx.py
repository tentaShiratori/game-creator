"""霧のクラゲの効果と、霧の港の材質。import_kurage.py のあとに動かす。起動に -EnablePlugins=NiagaraToolsets が要る（作るときだけ）。

  NS_KurageMist  穴からこぼれる、少しの黒い霧。大猪の NS_UroMist と同じ作りと材質で、小さく、遅く、少なくした。+X を穴の外へ向けて置く
  NS_KurageFog   港にただよう白い霧のかたまり。User.Rate=1 で出続け、0 で止まる。User.Size=大きさ
  NS_KurageHit、NS_KurageCrumble、NS_KurageLand  当たり、崩れ、落ちた板。猟犬の灰の効果と同じ作りで、色だけ白っぽい灰色にした。User.Burst=量、User.Size=大きさ
  M_KurageBeam   霧が晴れるときに差す光の筋。Show=見え方 0〜1
  M_KurageWood、M_KurageSea  見せ場面の板や杭と、海
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_kurage as ku
import import_ryoken as ry
import build_yokuryu_fx as nx
import build_ooinoshishi_fx as bf

M, B = u.MaterialShadingModel, u.BlendMode
FOG, HOUND = ku.FOG, "/Game/Horo/Ryoken"


def clear():
    """古い効果と、それを使う場面を、読みこむ前にファイルごと消す（理由は build_ooinoshishi_fx.py の clear と同じ）"""
    for old in (yo.PROJECT / "Content/Horo/Kurage").glob("*"):
        if old.stem.startswith(("NS_", "L_Kurage", "LS_Kurage")) and not u.find_object(None, f"{ku.ROOT}/{old.stem}.{old.stem}"):
            old.unlink()
    u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([ku.ROOT], True)


def fog_look():
    g = yo.Graph("M_KurageFog", shading_model=M.MSM_UNLIT, blend_mode=B.BLEND_TRANSLUCENT, two_sided=True)
    c = g.custom("""
float2 d = (UV-.5)*2.; float a = R*6.2832 + (R-.5)*T*.5, r2 = dot(d, d);
d = float2(d.x*cos(a)-d.y*sin(a), d.x*sin(a)+d.y*cos(a));
float2 q = d*.16 + R*float2(5.3, 7.1);
float n = Texture2DSample(Tex, TexSampler, q + Time*.006).a*.6 + Texture2DSample(Tex, TexSampler, q*2.7 - Time*.011).a*.4;
Alpha = smoothstep(0., .8, saturate(1.-r2)*1.1 - (n-.3)*.9)*smoothstep(0., .25, T)*smoothstep(1., .55, T)*Dense*Soft;
return Fog*lerp(.82, 1.14, n);""", 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), R=g.node("ParticleRandom"), T=g.node("ParticleRelativeTime"), Time=g.node("Time"), Tex=ku.cloud(g),
                 Dense=.20, Fog=FOG, Soft=g.custom("return A*B;", 1, A=g.node("DepthFade", opacity_default=1., fade_distance_default=70.), B=g.node("CameraDepthFade", fade_length_default=160., fade_offset_default=30.) if hasattr(u, "MaterialExpressionCameraDepthFade") else 1.))
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done("NIAGARA_SPRITES", skeletal=False)


def pale(name, pile=False):
    """飛び散るかけらと、残る灰の山。猟犬の M_Hound_AshChip と同じ作りで、色の茶みを抜く"""
    g = yo.Graph(name, shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_MASKED if pile else B.BLEND_OPAQUE)
    uv = g.node("TextureCoordinate")
    if pile:
        g.out(g.custom("""
float r = length(UV)*1.2, n = Texture2DSample(Cloud, CloudSampler, UV*1.9).a*.5 + Texture2DSample(Cloud, CloudSampler, UV*7.3).a*.5;
return step(n*.75 + .12, (1.02-r)*2.6);""", 1, UV=uv, Cloud=ku.cloud(g)), "OPACITY_MASK")
    a = oo.use(g, ry.boar("MF_UroAsh"), BaseColor=g.param("Under", (.13, .137, .145)), Normal=g.custom("return float3(0, 0, 1);", 3), Amount=g.param("Amount", .93), UV=uv)
    g.out(g.custom("return dot(C, float3(.3, .59, .11))*float3(.95, 1., 1.05)*Tone;", 3, C=(a, "BaseColor"), Tone=.80), "BASE_COLOR")
    g.out((a, "Normal"), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done("NIAGARA_MESH_PARTICLES", skeletal=False)


def ash():
    """猟犬の灰は少し茶色い。霧の港で土ぼこりに見えないように、白っぽい灰色の写しを使う"""
    hound = lambda n: u.load_asset(f"{HOUND}/{n}")
    ry.instance("M_KurageDust", hound("M_HoundDust"), dict(Shade=(.205, .215, .225), Lit=(.455, .468, .480)))
    ry.instance("M_KurageFleck", hound("M_HoundFleck"), dict(Shade=(.170, .178, .186), Lit=(.520, .532, .545)))
    chip = yo.existing("SM_KurageChip") or yo.check(yo.assets.duplicate_asset(f"{HOUND}/SM_HoundChip", f"{ku.ROOT}/SM_KurageChip"), "SM_KurageChip")
    chip.set_material(0, pale("M_KurageChip"))
    yo.save(chip)
    pale("M_KurageAshPile", True)
    knobs, made, stone = (lambda: bf.knobs(Burst=0., Rate=0., Size=1.)), (lambda n: yo.save(yo.existing(n))), dict(mesh=True, stone="SM_KurageChip")
    dust, fleck = dict(floor=False, look="M_KurageDust"), dict(floor=False, look="M_KurageFleck")
    nx.begin("NS_KurageCrumble")
    knobs()
    bf.thrown("Bits", 9, (1.2, 2.2), (.018, .06), (30., 130.), (0., 0., 1.), 80., -700., .2, 13., **stone)
    bf.thrown("Powder", 9, (.8, 2.), (26., 66.), (15., 85.), (0., 0., 1.), 80., -46., 1.6, 15., **dust)
    bf.thrown("Flakes", 60, (1., 2.6), (.9, 3.4), (20., 130.), (0., 0., 1.), 85., -70., 1.2, 17., look="M_KurageDust")
    made("NS_KurageCrumble")
    nx.begin("NS_KurageHit")
    knobs()
    bf.thrown("Bits", 60, (1.1, 2.), (.03, .20), (140., 820.), (1., 0., .24), 24., -700., .25, 17., **stone)
    bf.thrown("Powder", 44, (.5, 1.6), (30., 105.), (90., 680.), (1., 0., .22), 24., -50., 2.1, 12., **dust)
    bf.thrown("Flakes", 170, (.6, 1.6), (1.2, 4.6), (200., 820.), (1., 0., .35), 30., -420., .7, 12., **fleck)
    made("NS_KurageHit")
    nx.begin("NS_KurageLand")
    knobs()
    bf.thrown("Powder", 7, (.6, 1.5), (18., 44.), (20., 90.), (.5, 0., .8), 50., -30., 2., 8., **dust)
    bf.thrown("Flakes", 16, (.5, 1.1), (.9, 2.8), (50., 190.), (.6, 0., .8), 45., -420., .8, 8., look="M_KurageFleck")
    made("NS_KurageLand")


def beam():
    g = yo.Graph("M_KurageBeam", shading_model=M.MSM_UNLIT, blend_mode=B.BLEND_ADDITIVE, two_sided=True)
    g.out(g.custom("""
float x = (UV.x-.5)*2., y = UV.y;
float n = Texture2DSample(Tex, TexSampler, float2(UV.x*.35+Seed, y*.05 + Time*.010)).a;
return Color*Show*pow(saturate(1.-x*x), 2.)*smoothstep(0., .25, y)*smoothstep(1., .45, y)*lerp(.35, 1.25, n)*Soft;""", 3, UV=g.node("TextureCoordinate"), Time=g.node("Time"), Tex=ku.cloud(g), Show=0., Seed=0., Color=(.34, .30, .22),
                   Soft=g.node("DepthFade", opacity_default=1., fade_distance_default=60.)), "EMISSIVE_COLOR")
    g.done(skeletal=False)


def wood():
    g = yo.Graph("M_KurageWood", shading_model=M.MSM_DEFAULT_LIT)
    c = g.custom("""
float n = Texture2DSample(Tex, TexSampler, float2(L.x*.25, L.y*2.3 + L.z*1.9) + S).a, m = Texture2DSample(Tex, TexSampler, P.xy*.004 + P.z*.006).a;
return lerp(Dark, Light, saturate(n*.9 + (m-.5)*.7 + (frac(S*7.3)-.5)*.5));""", 3, P=g.node("WorldPosition"), L=g.custom("return P/100.;", 3, P=g.node("LocalPosition")), S=g.custom("return dot(floor(O*.1), float3(.137, .071, .053));", 1, O=g.node("ObjectPositionWS")), Tex=ku.cloud(g),
                 Dark=(.030, .026, .023), Light=(.155, .138, .118))
    g.out(c, "BASE_COLOR")
    g.out(g.param("Roughness", .85), "ROUGHNESS")
    g.out(g.param("Specular", .25), "SPECULAR")
    g.done(skeletal=False)


def sea():
    g = yo.Graph("M_KurageSea", shading_model=M.MSM_DEFAULT_LIT)
    c = g.custom("""
float2 q = P.xy*.0011; float e = .004;
#define H(k) (Texture2DSample(Tex, TexSampler, (k) + float2(.012, .020)*Time).a*.6 + Texture2DSample(Tex, TexSampler, (k).yx*2.7 - float2(.021, .013)*Time).a*.4)
float h = H(q), hx = H(q+float2(e, 0)), hy = H(q+float2(0, e));
Normal = normalize(float3((h-hx)*1.6, (h-hy)*1.6, 1.));
return lerp(float3(.010, .024, .032), float3(.030, .058, .066), h);""", 3, extra=[("Normal", 3)], P=g.node("WorldPosition"), Time=g.node("Time"), Tex=ku.cloud(g))
    g.out(c, "BASE_COLOR")
    g.out((c, "Normal"), "NORMAL")
    g.out(g.param("Roughness", .44), "ROUGHNESS")
    g.out(g.param("Specular", .12), "SPECULAR")
    g.done(skeletal=False)


def main():
    with ku.home():
        clear()
        fog_look()
        beam()
        wood()
        sea()
        ry.instance("M_UroMist", u.load_asset(oo.ROOT + "/M_UroMist"), {})      # stream は、この名前の材質を自分のフォルダーから使う
        ash()
        nx.begin("NS_KurageMist")
        bf.knobs(Corruption=1., Size=1., Sink=1., Life=1.)
        bf.stream("Mist", 9., (1.2, 2.4), (9., 24.), (8., 24.), (.94, 0., -.34), 16., -30., .8, 12., 3., .2)
        yo.save(yo.existing("NS_KurageMist"))
        nx.begin("NS_KurageFog")
        bf.knobs(Burst=0., Rate=1., Size=1.)
        bf.thrown("Bank", 32, (5., 8.), (300., 620.), (10., 34.), (1., .25, 0.), 25., 0., 0., 420., floor=False, look="M_KurageFog")
        yo.save(yo.existing("NS_KurageFog"))
    u.log("HORO_KURAGE_FX_OK")


if __name__ == "__main__":
    main()
