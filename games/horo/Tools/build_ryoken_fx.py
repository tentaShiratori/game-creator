"""灰の猟犬の効果。import_ryoken.py のあとに動かす。効果を作り直すと場面 L_Ryoken、L_Ryoken_AshSpit が消えるので、この後に build_ryoken_scene.py も動かす（rebuild_ryoken.py が順に動かす）。エディターの起動に -EnablePlugins=NiagaraToolsets が要る（作るときだけ）。

  NS_HoundMist     顔の穴からこぼれる、少しの黒い霧。大猪の NS_UroMist と同じ作りと材質で、小さく、遅く、少なくした
  NS_HoundGather   AshSpit の 10〜26 コマ。まわりの灰が、置いた所へ吸い込まれる。User.Rate で量
  NS_HoundSpit     AshSpit の 30〜37 コマ。+X へ灰のかたまりと粉を飛ばす。User.Rate で量
  NS_HoundCrumble  体の一部が灰になって散る。User.Burst=量、User.Size=大きさ
  NS_HoundHit      打たれた所から +X へ、灰と石の破片を大きく飛ばす。User.Burst=量
  NS_HoundDrag     打たれて滑る足もとに引く灰。User.Burst=量、User.Size=大きさ
  SM_HoundAshPile  最後に残る小さな灰の山。幅 100cm、高さ 20cm
"""
import math
import random
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ryoken as ry
import build_yokuryu_fx as nx
import build_ooinoshishi_fx as bf

hlsl, check = bf.hlsl, yo.check


def clear():
    """古い効果と、それを使う場面を、読みこむ前にファイルごと消す（理由は build_ooinoshishi_fx.py の clear と同じ）"""
    for old in (yo.PROJECT / "Content/Horo/Ryoken").glob("*"):
        if old.stem.startswith(("NS_", "L_Ryoken", "LS_Ryoken")) and not u.find_object(None, f"{ry.ROOT}/{old.stem}.{old.stem}"):
            old.unlink()
    u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([ry.ROOT], True)


def fleck():
    """灰の粒。土ぼこりの材質は時間とともに薄れ、吸い込まれて口に着く前に見えなくなるので、消える直前まで残す"""
    g = yo.Graph("M_HoundFleck", shading_model=u.MaterialShadingModel.MSM_UNLIT, blend_mode=u.BlendMode.BLEND_TRANSLUCENT, two_sided=True)
    c = g.custom("""
float2 d = (UV-.5)*2.; float a = (R + (R-.5)*T*2.)*6.2832;
d = float2(d.x*cos(a)-d.y*sin(a), d.x*sin(a)+d.y*cos(a));
float n = Texture2DSample(Tex, TexSampler, d*.22 + R*float2(5.3, 7.1)).a;
Alpha = smoothstep(.05, .3, 1.-dot(d, d)*1.3 - (n-.3)*1.6)*smoothstep(0., .25, T)*smoothstep(1., .93, T)*.95;
return lerp(Shade, Lit, saturate(R*.6 + n*.5 - d.y*.25));""", 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), R=g.node("ParticleRandom"), T=g.node("ParticleRelativeTime"),
                 Tex=g.node("TextureObject", texture=u.load_asset(ry.SHARED + "/T_YokuryuFlame")), Shade=(.110, .106, .098), Lit=(.420, .408, .380))
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.done("NIAGARA_SPRITES", skeletal=False)


def gather(name, rate, size, radius, look):
    """まわりの球の中から、消えるときに中心の近く（半径の3割以内）へ着く速さで吸い込む"""
    e = nx.Emitter(name)
    S, U = nx.SPAWN, nx.UPDATE
    e.put(nx.EMIT, "SpawnRate", "SpawnRate", hlsl(f"User.Rate*{rate:.1f}"))
    for side, i in ((" Min", 0), (" Max", 1)):
        e.put(S, "InitializeParticle", "Lifetime" + side, (.36, .48)[i])
        e.put(S, "InitializeParticle", "Uniform Sprite Size" + side, size[i])
    e.put(S, "ShapeLocation", "Sphere Radius", radius)
    e.remove(S, "AddVelocity")                              # 向きの選択（From Point）が効かず、上か下へ飛ぶ。専用の部品に替える
    way = e.add(S, "Spawn/Velocity/AddVelocityFromPoint")
    e.put(S, way, "Velocity Strength", -radius*1.9)
    e.put(U, "GravityForce", "Gravity", (0., 0., 0.))        # 外すだけでは、重力が残って下へそれる
    e.put(U, "Drag", "Drag", 0.)
    e.renderer(Material=nx.path(f"{yo.ROOT}/{look}"), Alignment="Unaligned", bCastShadows=False)
    return e


def pile():
    """ふちが地面に消える、低いこぼれ山"""
    n, rings, rnd = 40, 10, random.Random(7)
    wave = [(k, rnd.uniform(0, math.tau), rnd.uniform(.03, .09)) for k in (2, 3, 5)]
    mesh = yo.existing("SM_HoundAshPile") or yo.tools.create_asset("SM_HoundAshPile", ry.ROOT, u.StaticMesh, None)
    d = u.StaticMesh.create_static_mesh_description(mesh)
    group = d.create_polygon_group()
    d.set_polygon_group_material_slot_name(group, "Ash")
    rows = []
    for r in range(rings+1):
        row = []
        for i in range(n):
            a, t = math.tau*i/n, r/rings
            edge = 50*(1+sum(m*math.sin(k*a+p) for k, p, m in wave))
            h = 20*(1-t)**1.15*(1+.22*math.sin(3*a+1)*t) + (rnd.uniform(-.9, .9) if 0 < r < rings else 0) - (.6 if r == rings else 0)
            x, y = edge*t*math.cos(a), edge*t*math.sin(a)
            v = d.create_vertex()
            d.set_vertex_position(v, u.Vector(x, y, h))
            row.append((v, u.Vector2D(x/60, y/60)))
        rows.append(row)

    def corner(c):
        k = d.create_vertex_instance(c[0])
        d.set_vertex_instance_uv(k, c[1], 0)
        return k
    for p, q in zip(rows, rows[1:]):
        for i in range(n):
            j = (i+1) % n
            for tri in ((p[i], q[j], q[i]), (p[i], p[j], q[j])):
                d.create_triangle(group, [corner(c) for c in tri])
    mesh.set_editor_property("static_materials", [u.StaticMaterial(material_interface=yo.existing("M_Hound_AshPile"), material_slot_name="Ash")])
    mesh.build_from_static_mesh_descriptions([d], False, False)
    yo.save(mesh)


def main():
    with ry.home():
        clear()
        bf.dust_look("M_HoundDust", .46, (.150, .146, .136), (.370, .360, .336))
        fleck()
        pile()
        if not yo.existing("SM_HoundChip"):
            check(yo.assets.duplicate_asset(f"{oo.ROOT}/SM_BoarChip", f"{ry.ROOT}/SM_HoundChip"), "SM_HoundChip")
        chip = yo.existing("SM_HoundChip")
        chip.set_material(0, yo.existing("M_Hound_AshChip"))
        yo.save(chip)
        ry.instance("M_UroMist", u.load_asset(oo.ROOT + "/M_UroMist"), {})      # stream は、この名前の材質を自分のフォルダーから使う
        nx.begin("NS_HoundMist")
        bf.knobs(Corruption=1., Size=1., Sink=1., Life=1.)
        bf.stream("Mist", 24., (1.1, 2.3), (9., 25.), (14., 38.), (.94, 0., -.34), 18., -34., .7, 16., 3.5, .2)
        yo.save(yo.existing("NS_HoundMist"))
        knobs = lambda: bf.knobs(Burst=0., Rate=0., Size=1.)
        nx.begin("NS_HoundGather")
        knobs()
        gather("Flecks", 420., (1.6, 4.6), 62., "M_HoundFleck")
        yo.save(yo.existing("NS_HoundGather"))
        nx.begin("NS_HoundSpit")
        knobs()
        bf.thrown("Clumps", 34, (.9, 1.7), (.06, .22), (420., 760.), (1., 0., .10), 9., -520., .35, 4., mesh=True, stone="SM_HoundChip")
        bf.thrown("Jet", 60, (.35, .95), (16., 62.), (260., 620.), (1., 0., .05), 11., -60., 2.2, 5., floor=False, look="M_HoundDust")
        bf.thrown("Grit", 90, (.5, 1.2), (1., 3.2), (300., 720.), (1., 0., .1), 15., -380., 1., 5., floor=False, look="M_HoundFleck")
        yo.save(yo.existing("NS_HoundSpit"))
        nx.begin("NS_HoundCrumble")
        knobs()
        bf.thrown("Bits", 9, (1.2, 2.2), (.018, .06), (30., 130.), (0., 0., 1.), 80., -700., .2, 13., mesh=True, stone="SM_HoundChip")      # 石の粒は、先に入れないと大きさが効かない
        bf.thrown("Powder", 9, (.8, 2.), (26., 66.), (15., 85.), (0., 0., 1.), 80., -46., 1.6, 15., floor=False, look="M_HoundDust")
        bf.thrown("Flakes", 60, (1., 2.6), (.9, 3.4), (20., 130.), (0., 0., 1.), 85., -70., 1.2, 17., look="M_HoundDust")
        yo.save(yo.existing("NS_HoundCrumble"))
        nx.begin("NS_HoundHit")
        knobs()
        bf.thrown("Bits", 60, (1.1, 2.), (.03, .20), (140., 820.), (1., 0., .24), 24., -700., .25, 17., mesh=True, stone="SM_HoundChip")
        bf.thrown("Powder", 44, (.5, 1.6), (30., 105.), (90., 680.), (1., 0., .22), 24., -50., 2.1, 12., floor=False, look="M_HoundDust")
        bf.thrown("Flakes", 170, (.6, 1.6), (1.2, 4.6), (200., 820.), (1., 0., .35), 30., -420., .7, 12., floor=False, look="M_HoundFleck")
        yo.save(yo.existing("NS_HoundHit"))
        nx.begin("NS_HoundDrag")
        knobs()
        bf.thrown("Powder", 7, (.6, 1.5), (18., 44.), (20., 90.), (.5, 0., .8), 50., -30., 2., 8., floor=False, look="M_HoundDust")
        bf.thrown("Flakes", 16, (.5, 1.1), (.9, 2.8), (50., 190.), (.6, 0., .8), 45., -420., .8, 8., look="M_HoundFleck")
        yo.save(yo.existing("NS_HoundDrag"))
    u.log("HORO_RYOKEN_FX_OK")


if __name__ == "__main__":
    main()
