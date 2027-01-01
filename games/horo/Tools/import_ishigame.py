"""石亀の取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。モデルか動きが変わっても、これの代わりに rebuild_ishigame.py を動かせばよい。

先に大猪と翼龍のアセットが要る（岩と灰の粒の模様、雲の模様を借りる。読むだけ）。
動きは、数が増えてもそのまま取り込む。anim_ishigame_events.json と合わないとき（動き、長さ、場面で使うイベントが欠けたとき）は、止まる。
環境変数 HORO_ISHIGAME_FBX に別の FBX の場所を入れると、そちらと、同じ所の JSON を使う（SourceArt が書き換え中のとき用）。
場面に立つユウは、本人のモデルがまだないので、assets/models/boy-claude の少年を 120cm に縮めた、無地の影の人形 SK_YuuStandIn で代える。
取り込み元の絶対パスが素材に残らないよう、FBX は SourceArt/yuu_standin に写したものを使う。
"""
import json
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo

ROOT, SHARED = "/Game/Horo/Ishigame", "/Game/Horo/Yokuryu"
SOURCE = Path(os.environ.get("HORO_ISHIGAME_FBX") or yo.PROJECT / "SourceArt/ishigame/ishigame.fbx")
EVENTS = json.loads(SOURCE.with_name("anim_ishigame_events.json").read_text(encoding="utf-8"))
ANIM = {k: v for k, v in EVENTS.items() if isinstance(v, dict) and "frames" in v}
# 決まった動きと、場面やゲームで使うイベント。どれかが欠けたら作り直しを止める。増えた動き（Bow など）は、JSON と FBX の両方にあればそのまま入る
NEEDS = {"Stand": (), "Idle": (), "Walk": (), "HidePeek": ("hidden", "face_out", "half_out_hold", "stand"), "Brace": ("hesitate_end", "set", "eyes_up", "loop_start", "loop_end"),
         "ShellBlock": ("hit", "pushed_end", "peek", "regain_end"), "Tackle": ("hit",), "Happy": ("repeat_start", "repeat_end"), "Sad": ("hold",)}
BOY, BOY_CM, YUU_CM = yo.PROJECT / "SourceArt/yuu_standin/boy_ue.fbx", 145., 120.
props, check, M = yo.props, yo.check, u.MaterialShadingModel
# 左の目の中心と半径、うるみの光の向き（UE の向き、cm。体は +Y を向き、左が +X）。FBX の目の頂点から求めた
EYE, EYE_R = (7.75, 43.43, 29.87), 3.8
GLINTS = {1: ((10.57, 45.79, 30.83), (9.32, 46.44, 28.04)), -1: ((-9.48, 46.60, 31.10), (-10.68, 45.57, 28.58))}


@contextmanager
def home():
    """翼龍の道具の行き先を、石亀のフォルダーに変える"""
    yo.ROOT = ROOT
    try:
        yield
    finally:
        yo.ROOT = SHARED


def tex(g, path):
    return g.node("TextureObject", texture=check(u.load_asset(path), path))


def textures(g):
    return dict(Rock=tex(g, oo.ROOT + "/T_BoarRock"), Grain=tex(g, oo.ROOT + "/T_UroAsh"), Cloud=tex(g, SHARED + "/T_YokuryuFlame"))


STONE = """
// UV は面ごとにずれた箱投影（100cm で1周）なので、模様は伸びない。大きい割れ、細かい割れ、粒の3段を重ねる
float4 a = Texture2DSample(Rock, RockSampler, UV*Tiling), b = Texture2DSample(Rock, RockSampler, UV.yx*Tiling*2.7 + .31);
float4 p = Texture2DSample(Grain, GrainSampler, UV*Tiling*3.1 + .17);
float px = Far*ResolvedView.ClipToView[1][1]*2.*ResolvedView.ViewSizeAndInvSize.w, near = smoothstep(.078, .034, px);      // 画面の1点が何 cm か。細かい割れと粒は、近づいた時だけ見せる
float edge = step(.96, Col.r), r = edge > .5 ? .45 : Col.r, deep = smoothstep(.05, .8, Col.b);
float broad = Texture2DSample(Cloud, CloudSampler, Pos.xz*.0075 + Pos.y*.0052).a, spot = Texture2DSample(Cloud, CloudSampler, Pos.yz*.024 - Pos.x*.019).a;
float tone = .5 + (r/.9-.5)*Facet + (a.b-.5)*Contrast + (b.b-.5)*Contrast*.7 + (broad-.5)*Blotch + (spot-.5)*Blotch*.8 + (p.a-.62)*lerp(.06, .28, near);      // 面ごとの明るさの差を一番強くし、面の形を読ませる
float3 c = lerp(Dark, Light, smoothstep(-.08, 1.10, tone));
c = lerp(c, c*Warm, smoothstep(.45, .85, spot)*.14);                                      // 赤茶と、湿った緑がかった染み
c = lerp(c, c*Damp, smoothstep(.55, .20, broad)*.14);
float vein = smoothstep(.10, .75, saturate(a.a*2.-1.))*smoothstep(.25, .60, spot*.5 + b.b*.5), fine = smoothstep(.15, .8, saturate(b.a*2.-1.))*.55;
float crack = max(saturate(1.-a.a*2.), saturate(1.-b.a*2.)*.7);
// 面の縁は、欠けた所だけ明るくする。大きい切れ目と、縁の幅より細かい欠けを掛けて、太さをそろえない
float cut = Texture2DSample(Cloud, CloudSampler, Pos.xz*.043 + Pos.y*float2(.031, .037)).a, nick = Texture2DSample(Cloud, CloudSampler, Pos.yx*.47 + Pos.z*float2(.41, .33)).a;
float worn = smoothstep(.48, .80, cut)*lerp(.30, smoothstep(.46, .74, nick*.8 + p.b*.2), near);      // 遠くでは刻みが点線に見えるので、淡い線にまとめる
float head = smoothstep(29., 33., Pos.y)*smoothstep(14., 12.5, abs(Pos.x))*smoothstep(44., 41., Pos.z);      // 顔は、表情が線に負けないよう控えめに
c = lerp(c, Chip, max(max(vein, fine)*Veins*lerp(.35, 1., near), edge*worn*EdgeChip*(1.-.65*head))*(.5+.5*p.a));
crack *= lerp(.45, 1., near);
c *= (1.-.80*crack)*(1.-.93*deep);
c *= lerp(1., .84 + .32*p.a, Speckle*near);
float socket = smoothstep(5.1, 4.2, distance(float3(abs(Pos.x), Pos.yz), Eye));                // 目との境の、くぼんだ暗がり
c *= 1.-.72*socket;
float3 n = float3((a.rg*2.-1.)*(1.-.5*edge) + (b.gr*2.-1.)*.55 + (p.rg*2.-1.)*.45, 0.); n.xy *= Relief*lerp(.34, .85, near);
Shade = (1.-.55*crack)*(1.-.75*deep)*(1.-.5*socket);
"""
WRINKLE = """
// 首と足の付け根の、やわらかいしわ。骨で動く前の位置で、伸びちぢみする向き（前後）に並べる
float w = Pos.y*.95 + (spot-.5)*3.2 + (broad-.5)*4. + abs(Pos.x)*.10;
float fold = abs(frac(w*.42)-.5)*2., pit = smoothstep(.30, .0, fold)*WrinkleDepth;
c *= 1.-.62*pit; c *= lerp(1., 1.18, smoothstep(.55, 1., fold)*WrinkleDepth);
Shade *= 1.-.5*pit;
"""
END = "n.z = sqrt(saturate(1.-dot(n.xy, n.xy))); Normal = normalize(n); return c;"
ROCK = dict(Tiling=1.7, Facet=.62, Contrast=.045, Blotch=.03, Dark=(.030, .027, .021), Light=(.136, .125, .100), Warm=(1.08, .94, .80), Damp=(.86, .90, .80), Chip=(.330, .295, .232),
            Veins=.14, EdgeChip=.46, Speckle=.8, Relief=.95)
SKIN = {**ROCK, "Tiling": 2.3, "Contrast": .05, "Dark": (.018, .0155, .0115), "Light": (.088, .077, .058), "Chip": (.125, .11, .084), "Veins": .10, "EdgeChip": .25, "Relief": .55, "Speckle": .5}


def stone(name, looks, skin=False):
    g = yo.Graph(name, shading_model=M.MSM_DEFAULT_LIT)
    extra = dict(WrinkleDepth=.8) if skin else {}
    c = g.custom(STONE + (WRINKLE if skin else "") + END, 3, extra=[("Normal", 3), ("Shade", 1)], UV=g.node("TextureCoordinate"), Col=yo.vertex(g), Pos=yo.ref_position(g), Eye=EYE,
                 Far=g.custom("return distance(A, B);", 1, A=g.node("WorldPosition"), B=g.node("CameraPositionWS")), **textures(g), **looks, **extra)
    g.out(c, "BASE_COLOR")
    g.out((c, "Normal"), "NORMAL")
    g.out((c, "Shade"), "AMBIENT_OCCLUSION")
    g.out(g.param("Roughness", .80 if skin else .95), "ROUGHNESS")
    g.out(g.param("Specular", .22 if skin else .12), "SPECULAR")
    return g.done()


MOSS = """
// 細かい葉の集まり。骨で動く前の位置に、向きのばらばらな小さな葉（細長い粒）を詰め、見る向きに少しずつ奥へたどって最初に当たった葉を描く
struct Leaves {
  float3 hash(float3 p) { p = frac(p*float3(.1031, .1030, .0973)); p += dot(p, p.yxz+33.33); return frac((p.xxy+p.yxx)*p.zyx); }
  float4 at(float3 p, float thick, out float id) {      // 一番近い葉の表までの距離と、そこから外への向き
    float3 b = floor(p-.5), best = 0.; float d = 9.; id = 0.;
    for (int k = 0; k < 8; k++) {
      float3 o = b + float3(k & 1, (k >> 1) & 1, k >> 2), h = hash(o), a = normalize(hash(o+17.3)*2.-1. + float3(0, 0, .6)), v = p - (o + .5 + (h-.5)*.7);
      float along = clamp(dot(v, a), -.42, .42); v -= a*along;
      float q = length(v) - thick*(1.-.8*abs(along)/.42);      // 先のとがった葉
      if (q < d) { d = q; best = v; id = h.x; }
    }
    return float4(best, d);
  }
  float4 lump(float3 p) {                               // 大きなふくらみの向きと高さ
    float3 i = floor(p), f = p-i, best = 0.; float d = 9.;
    for (int k = 0; k < 27; k++) { float3 o = float3(k % 3, (k/3) % 3, k/9)-1., v = o + hash(i+o)*.9 - f; if (dot(v, v) < d) { d = dot(v, v); best = v; } }
    return float4(-best, saturate(1.-sqrt(d)));
  }
} T;
float px = Far*ResolvedView.ClipToView[1][1]*2.*ResolvedView.ViewSizeAndInvSize.w, near = smoothstep(1.1/Leaf, .42/Leaf, px);      // 画面の1点が何 cm か。 遠くでは葉を1枚ずつ描かず、ならした色にする
float4 mound = T.lump(Pos*Lump); float big = mound.w, id = .5, depth = .45; float3 bump = 0.;
if (near > 0.) {
  float3 q = Pos*Leaf + (big-.5)*1.5, step1 = -normalize(Ray)*.24; depth = 1.;
  for (int i = 0; i < 9; i++) {
    float who; float4 t = T.at(q, .21, who);
    if (t.w < .05) { depth = i/9.; id = who; bump = normalize(t.xyz + 1e-4); break; }
    q += step1;
  }
}
float patch = Texture2DSample(Cloud, CloudSampler, Pos.xy*.021 + Pos.z*.013).a, f = Texture2DSample(Grain, GrainSampler, Pos.xy*.06 + Pos.z*.043).a;
float lit = lerp(saturate(f*1.15-.12), saturate(1.08-depth*1.25), near)*lerp(.28, 1.15, smoothstep(.08, .58, big));
float3 c = lerp(Deep, lerp(Green, Tip, saturate(patch*.60 + (id-.5)*1.1*near + big*.45 - .10)), lit);
c *= lerp(.85, 1.15, Col.r);
Back = c*.5;
Shade = lerp(.35, 1., lit);
Bump = bump*near*(1.-depth)*.8 + mound.xyz*1.3;
Mask = near > .0 ? 1. - Fray*step(.99, depth)*step(abs(dot(N, V)), .45)*near : 1.;            // 輪郭は、葉のすき間を抜いて毛羽立たせる
return c;
"""


def moss():
    g = yo.Graph("M_Turtle_Moss", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True, tangent_space_normal=False, blend_mode=u.BlendMode.BLEND_MASKED, opacity_mask_clip_value=.5)
    t = textures(g)
    del t["Rock"]
    space = u.MaterialVectorCoordTransformSource, u.MaterialVectorCoordTransform
    ray = g.node("Transform", transform_source_type=space[0].TRANSFORMSOURCE_WORLD, transform_type=space[1].TRANSFORM_LOCAL)
    g.link(g.node("CameraVectorWS"), ray, "")
    c = g.custom(MOSS, 3, extra=[("Back", 3), ("Bump", 3), ("Shade", 1), ("Mask", 1)], Pos=yo.ref_position(g), Col=yo.vertex(g), N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"), **t,
                 Ray=ray, Far=g.custom("return distance(A, B);", 1, A=g.node("WorldPosition"), B=g.node("CameraPositionWS")), Lump=.48, Leaf=3.7, Fray=1., Deep=(.010, .013, .003), Green=(.074, .086, .018), Tip=(.205, .208, .060))
    for pin, prop in (("", "BASE_COLOR"), ("Back", "SUBSURFACE_COLOR"), ("Shade", "AMBIENT_OCCLUSION"), ("Mask", "OPACITY_MASK")):
        g.out((c, pin) if pin else c, prop)
    turn = g.node("Transform", transform_source_type=space[0].TRANSFORMSOURCE_LOCAL, transform_type=space[1].TRANSFORM_WORLD)
    g.link((c, "Bump"), turn, "")
    # 面の平らさが見えないよう、上向きに寄せてから、葉の丸みを乗せる
    g.out(g.custom("return normalize(N*.55 + float3(0, 0, .6) + B*Fluff);", 3, N=g.node("VertexNormalWS"), B=turn, Fluff=.75), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", .05), "SPECULAR")
    return g.done()


def leaf():
    """双葉と茎。薄く、裏からの光を通す"""
    g = yo.Graph("M_Turtle_Leaf", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True)
    c = g.custom("""
float n = Texture2DSample(Cloud, CloudSampler, Pos.xy*.05 + Pos.z*.03).a, f = Texture2DSample(Grain, GrainSampler, Pos.xy*.045 + Pos.z*.02).a;
// 付け根から葉の先へ通る筋と、そこから分かれる細い筋
float3 tip = Pos.x < Base.x ? TipR : TipL, a = tip-Base, v = Pos-Base; float t = saturate(dot(v, a)/dot(a, a)), off = length(v-a*t - float3(0, 0, dot(v-a*t, float3(0, 0, 1))));
float blade = smoothstep(.06, .16, t), rib = blade*max(smoothstep(.13, .05, off), .45*smoothstep(.80, .97, sin((t*6. - off*.55)*6.2832)*.5+.5)*smoothstep(.0, .3, off));
float3 c = lerp(Stem, Blade, blade*saturate(.35 + t*.75 + (n-.5)*.35))*lerp(.82, 1.10, f);
c = lerp(c, c*float3(1.25, 1.18, 1.1) + .012, rib);
c *= lerp(1., .78, smoothstep(.9, 1., t));
Back = c*Through*float3(1.05, 1.1, .6);
return c;""", 3, extra=[("Back", 3)], Pos=yo.ref_position(g), Col=yo.vertex(g), Cloud=tex(g, SHARED + "/T_YokuryuFlame"), Grain=tex(g, oo.ROOT + "/T_UroAsh"),
                 Base=(10.3, 10.6, 54.9), TipL=(15.7, 12.2, 57.4), TipR=(5.1, 8.7, 58.4), Stem=(.042, .068, .016), Blade=(.105, .160, .034), Through=.80)
    g.out(c, "BASE_COLOR")
    g.out((c, "Back"), "SUBSURFACE_COLOR")
    g.out(g.param("Roughness", .55), "ROUGHNESS")
    g.out(g.param("Specular", .3), "SPECULAR")
    return g.done()


def eye():
    """黒に近いこげ茶の、うるんだ目。光は大1つ小1つで、頭に付いて動くので、どの向きからも入る。太陽の照り返しは光が増えるので使わない"""
    g = yo.Graph("M_Turtle_Eye", shading_model=M.MSM_DEFAULT_LIT)
    far = lambda p, side: tuple((a-b*m)/EYE_R for a, b, m in zip(p, EYE, (side, 1, 1)))
    spots = {f"{name}{i+1}": far(p, side) for name, side in (("L", 1), ("R", -1)) for i, p in enumerate(GLINTS[side])}
    c = g.custom("""
float side = Pos.x > 0. ? 1. : -1.;
float3 d = normalize(Pos - float3(Centre.x*side, Centre.y, Centre.z));
float3 g1 = normalize(side > 0. ? L1 : R1), g2 = normalize(side > 0. ? L2 : R2);
float glint = smoothstep(.175, .09, distance(d, g1)) + .32*smoothstep(.110, .050, distance(d, g2));
float3 H = normalize(V + normalize(float3(0, 0, 1) + V*.35)*1.15);
float sky = smoothstep(.80, 1., dot(N, H)), rim = pow(1.-saturate(dot(N, V)), 3.);
float low = smoothstep(-.20, -.62, d.z);                                                   // 下のまぶたの影
float warm = smoothstep(.55, -.35, d.z)*(1.-rim);                                          // 下ほど、わずかに茶が透ける
Glow = glint*Glint + (Sky*(sky*.05 + rim*.03) + Brown*warm*.35)*(1.-.85*low);
return lerp(Black, Brown, warm)*(1.-.8*low);""", 3, extra=[("Glow", 3)], Pos=yo.ref_position(g), N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"),
                 Centre=EYE, **spots, Glint=(.86, .85, .82), Sky=(.30, .29, .27), Black=(.0040, .0028, .0021), Brown=(.0150, .0098, .0064))
    g.out(c, "BASE_COLOR")
    g.out((c, "Glow"), "EMISSIVE_COLOR")
    # モデルにある角ばった光の板は、目の玉の中へ沈め、上の丸い光に置きかえる
    g.out(g.custom("return N*-.3*step(.3, G);", 3, N=g.node("VertexNormalWS"), G=(g.node("VertexColor"), "G")), "WORLD_POSITION_OFFSET")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done()


def materials():
    return {"M_Turtle_Rock": stone("M_Turtle_Rock", ROCK), "M_Turtle_Skin": stone("M_Turtle_Skin", SKIN, True), "M_Turtle_Moss": moss(), "M_Turtle_Eye": eye(), "M_Turtle_Leaf": leaf()}


def motions(rig, source, stem):
    """FBX に入っている動きを全部取り込み、AS_stem_動きの名前 にそろえる。{名前: 長さ（コマ）} を返す"""
    def sequences():
        found = [yo.assets.load_asset(p) for p in yo.assets.list_assets(ROOT, recursive=False, include_folder=False) if re.search(rf"/(AS_)?{stem}", p)]
        return [a for a in found if isinstance(a, u.AnimSequence)]
    for path in [s.get_path_name() for s in sequences()]:
        check(yo.assets.delete_asset(path), path)
    kind = u.FBXImportType.FBXIT_ANIMATION
    o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=u.FBXImportType.FBXIT_SKELETAL_MESH,
              import_mesh=False, import_as_skeletal=True, import_animations=True, import_materials=False, import_textures=False, skeleton=rig)
    props(o.get_editor_property("anim_sequence_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False,
          import_meshes_in_bone_hierarchy=True, use_default_sample_rate=True, preserve_local_transform=True, import_bone_tracks=True,
          animation_length=u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    yo.run_import(source, stem, o)
    names = {}
    for s in sequences():
        name = re.split(r"[_|]", s.get_name())[-1]
        check(name not in names, f"同じ名前の動き {name}")
        yo.assets.rename_asset(s.get_path_name(), f"{ROOT}/AS_{stem}_{name}")
        s = check(yo.existing(f"AS_{stem}_{name}"), name)
        names[name] = s.get_play_length()*30.
        yo.save(s)
        u.log(f"HORO_MOTION {stem} {name} {names[name]:.1f}")
    return names


def verify(names):
    """FBX の動きと JSON が合っているか"""
    lost = [n for n in NEEDS if n not in ANIM] + [f"{n}.{e}" for n, es in NEEDS.items() if n in ANIM for e in es if e not in ANIM[n].get("events", {})]
    check(not lost, f"anim_ishigame_events.json に足りない動きかイベント {lost}")
    check(set(names) == set(ANIM), f"FBX と JSON の動きが合わない。FBX だけ {sorted(set(names)-set(ANIM))} JSON だけ {sorted(set(ANIM)-set(names))}")
    wrong = [f"{n} FBX={names[n]:.1f} JSON={e['frames']}" for n, e in ANIM.items() if abs(names[n]-e["frames"]) > 1.01]
    check(not wrong, f"動きの長さが合わない {wrong}")


def stand_in():
    """ユウの代わりの、無地の影の人形"""
    g = yo.Graph("M_YuuStandIn", shading_model=M.MSM_DEFAULT_LIT)
    g.out(g.param("Color", (.030, .036, .050)), "BASE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    mat = g.done()
    mesh = yo.import_mesh(BOY, "SK_YuuStandIn")
    slots = mesh.get_editor_property("materials")
    for i, slot in enumerate(slots):
        slot.material_interface = mat
        slots[i] = slot
    mesh.set_editor_property("materials", slots)
    rig = mesh.get_editor_property("skeleton")
    yo.save(rig)
    yo.save(mesh)
    names = motions(rig, BOY, "YuuStandIn")
    check({"Idle", "Walk"} <= set(names), f"人形の動きが足りない {sorted(names)}")


def main():
    with home():
        mesh = yo.import_mesh(SOURCE, "SK_Ishigame")
        mats = materials()
        slots = mesh.get_editor_property("materials")
        for i, slot in enumerate(slots):
            name = str(slot.material_slot_name)
            slot.material_interface = check(mats.get(name), name)
            slots[i] = slot
        mesh.set_editor_property("materials", slots)
        rig = mesh.get_editor_property("skeleton")
        yo.save(rig)
        yo.save(mesh)
        verify(motions(rig, SOURCE, "Ishigame"))
        stand_in()
        b = mesh.get_bounds()
        u.log(f"size_cm={b.box_extent*2.} at={b.origin}")
    u.log("HORO_ISHIGAME_OK")


if __name__ == "__main__":
    main()
