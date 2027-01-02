"""子狐の風の刃（攻撃 WindSickle 用の下準備）。import_kogitsune.py のあとに動かす。起動に -EnablePlugins=NiagaraToolsets が要る（作るときだけ）。

  刃   SM_WindSickle + M_WindSickle。+X へ飛ばす三日月。うしろに、空気のゆがみと細い風の筋を引く。Show=見え方 0〜1、Seed=乱れの違い
  羽   NS_FoxFeathers。+X へ数枚舞い、ゆっくり落ちる。User.Burst=1 で約5枚、User.Size=大きさ
"""
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ishigame as im
import import_kogitsune as ko
import build_yokuryu_fx as nx
import build_ooinoshishi_fx as fx

M, B = u.MaterialShadingModel, u.BlendMode
SICKLE = """
// UV.x = 片方の先 0 → もう片方の先 1、UV.y = うしろ 0 → 刃先 1
float a = UV.x*2.-1., y = UV.y, t = Time;
float horn = saturate(1.-pow(abs(a), 2.2));
float back = (1.-y)*Long;                                          // 刃先から何 cm うしろか（真ん中で測る）
float wide = Width*horn + .01;
float k = back/wide;                                               // 刃の中で 0〜1
float n = Texture2DSample(Tex, TexSampler, float2(a*.55+Seed, back*.006 + t*1.3)).a, f = Texture2DSample(Tex, TexSampler, float2(a*2.1+Seed*3., back*.0045 + t*1.9)).a;
float edge = smoothstep(0., .04, k)*smoothstep(.20, .06, k);       // 刃先の細い明るい線
float body = smoothstep(0., .04, k)*pow(saturate(1.-k), 1.2)*lerp(.55, 1., n);
float wake = smoothstep(.56, .74, f*.65+n*.45)*exp(-back*.050)*smoothstep(.2, .9, k)*smoothstep(1., .55, abs(a));      // うしろへほどける風の筋
float ends = smoothstep(0., .10, horn);
Alpha = saturate(edge*.9 + body*.85 + wake*.55)*ends*Show;
// ゆがみは、刃のすぐうしろで一番強い
float stir = exp(-back*.045)*smoothstep(1., .55, back/Long)*smoothstep(0., .1, k)*smoothstep(0., .3, horn)*Show;
float2 w = float2(n-.5, f-.5)*2.;
Bent = normalize(N + (float3(0, 0, 1)*w.x + normalize(cross(N, float3(0, 0, 1))+1e-3)*w.y)*stir*Warp);
return lerp(lerp(Deep, Pale, saturate(body*.7+wake)), White, edge*.85);
"""


def sickle_material():
    g = yo.Graph("M_WindSickle", shading_model=M.MSM_UNLIT, blend_mode=B.BLEND_TRANSLUCENT, two_sided=True, tangent_space_normal=False, refraction_method=u.RefractionMode.RM_PIXEL_NORMAL_OFFSET)
    c = g.custom(SICKLE, 3, extra=[("Alpha", 1), ("Bent", 3)], UV=g.node("TextureCoordinate"), Time=g.node("Time"), N=g.node("VertexNormalWS"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"),
                 Show=1., Seed=0., Warp=.6, Long=LONG, Width=WIDE, Deep=(.07, .33, .74), Pale=(.34, .68, .95), White=(.90, .97, 1.))
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    g.out((c, "Bent"), "NORMAL")
    g.out(g.param("Refraction", 1.35), "REFRACTION")
    return g.done(skeletal=False)


LONG, WIDE, RADIUS, SPAN = 62., 13., 52., math.radians(78)


def build(name, slot, mat, points, tris):
    """points = [(位置, uv)]、tris = [(a, b, c)]"""
    mesh = yo.existing(name) or yo.tools.create_asset(name, yo.ROOT, u.StaticMesh, None)
    d = u.StaticMesh.create_static_mesh_description(mesh)
    group = d.create_polygon_group()
    d.set_polygon_group_material_slot_name(group, slot)
    ids = []
    for p, _ in points:
        v = d.create_vertex()
        d.set_vertex_position(v, u.Vector(*p))
        ids.append(v)

    def corner(i):
        k = d.create_vertex_instance(ids[i])
        d.set_vertex_instance_uv(k, u.Vector2D(*points[i][1]), 0)
        return k
    for t in tris:
        d.create_triangle(group, [corner(i) for i in t])
    mesh.set_editor_property("static_materials", [u.StaticMaterial(material_interface=mat, material_slot_name=slot)])
    mesh.build_from_static_mesh_descriptions([d], False, False)
    yo.save(mesh)


def grid(n, m, f):
    w = m+1
    return [f(i/n, j/m) for i in range(n+1) for j in range(w)], [t for i in range(n) for j in range(m) for a in [i*w+j] for t in ((a, a+1, a+w+1), (a, a+w+1, a+w))]


def sickle_mesh(mat):
    def at(s, t):
        a, back = (s*2-1)*SPAN, (1-t)*LONG
        taper = 1-abs(s*2-1)**2.2*.8                          # 両端ほど細い
        # 弧の刃先から、まっすぐうしろ（-X）へ引く。少し丸めて、どの向きからも面が見えるようにする
        return (RADIUS*(math.cos(a)-1)*1.15-back*taper, RADIUS*math.sin(a), 7.*math.cos(a)-4.*t*t), (s, t)
    build("SM_WindSickle", "Wind", mat, *grid(56, 24, at))


def feather():
    g = yo.Graph("M_FoxFeather", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True)
    c = g.custom("""
float n = Texture2DSample(Tex, TexSampler, float2(abs(UV.x-.5)*1.2 - UV.y*.5, UV.y*.10+abs(UV.x-.5)*.9)).a, shaft = smoothstep(.06, .02, abs(UV.x-.5));
float3 c = lerp(Root, Tip, saturate(UV.y*.8 + (n-.5)*.9 + .1)); c = lerp(c, Tip, shaft*.5);
Back = c*.6; return c;""", 3, extra=[("Back", 3)], UV=g.node("TextureCoordinate"), Tex=im.tex(g, ko.SHARED + "/T_YokuryuFlame"), Root=(.52, .60, .70), Tip=(.82, .83, .83))
    g.out(c, "BASE_COLOR")
    g.out((c, "Back"), "SUBSURFACE_COLOR")
    g.out(g.param("Roughness", .9), "ROUGHNESS")
    g.out(g.param("Specular", .1), "SPECULAR")
    mat = g.done("NIAGARA_MESH_PARTICLES", skeletal=False)

    def at(s, t):                                              # 長さ 9cm の、反った羽。体の羽と同じ、先のとがった形
        w = 1.9*min(1., (t/.45)**.7 if t < .45 else ((1-t)/.55)**.8)
        x = s*2-1
        return ((t-.5)*9., x*w, (.25-(t-.5)**2)*2.4 - abs(x)*w*.28), (s, t)
    build("SM_FoxFeather", "Feather", mat, *grid(4, 8, at))


def clear():
    """古い粒と、それを使う場面を、読みこむ前にファイルごと消す（残したまま作り直すと、保存した粒が壊れる）"""
    for old in (yo.PROJECT / "Content/Horo/Kogitsune").glob("*"):
        if old.stem.startswith(("NS_", "L_Kogitsune", "LS_Kogitsune")) and not u.find_object(None, f"{ko.ROOT}/{old.stem}.{old.stem}"):
            old.unlink()
    u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([ko.ROOT], True)


def main():
    with ko.home():
        clear()
        sickle_mesh(sickle_material())
        feather()
        nx.begin("NS_FoxFeathers")
        fx.knobs(Burst=1., Rate=0., Size=1.)
        fx.thrown("Feathers", 5, (1.5, 2.6), (1., 1.7), (90., 420.), (1., 0., .35), 50., -42., 1.7, 24., mesh=True, floor=False, stone="SM_FoxFeather")
        e = object.__new__(nx.Emitter)                              # 空気にゆられて舞う
        e.name = "Feathers"
        e.remove(nx.UPDATE, "SolveForcesAndVelocity")
        noise = e.add(nx.UPDATE, "Update/Forces/V2/CurlNoiseForce")
        e.put(nx.UPDATE, noise, "Noise Strength", 150.)
        e.put(nx.UPDATE, noise, "Noise Frequency", 9.)
        e.add(nx.UPDATE, "Solvers/SolveForcesAndVelocity")
        # 小さく生まれて、すぐ元の大きさになる。最初の1コマだけ黒く見えるのは、まだ直っていない
        e.put(nx.UPDATE, "ScaleMeshSize", "Scale Factor", fx.hlsl("float3(1,1,1)*saturate((1.-Particles.NormalizedAge)*8.)*saturate(Particles.Age*12.-.45)"))
        yo.save(yo.existing("NS_FoxFeathers"))
    u.log("HORO_KOGITSUNE_FX_OK")


if __name__ == "__main__":
    main()
