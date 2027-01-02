"""子狐の取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。モデルか動きが変わっても、これの代わりに rebuild_kogitsune.py を動かせばよい。

先に大猪と翼龍のアセットが要る（灰の粒の模様、雲の模様を借りる。読むだけ）。動きは、FBX に入っているものを全部取り込む。
環境変数 HORO_KOGITSUNE_FBX に別の FBX の場所を入れると、そちらを使う（SourceArt が書き換え中のとき用）。
空色の材質は、耳の内側と風の尾で共用する。骨で動く前の位置で分け、尾だけを透かして流す。
"""
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ishigame as im

ROOT, SHARED = "/Game/Horo/Kogitsune", "/Game/Horo/Yokuryu"
SOURCE = Path(os.environ.get("HORO_KOGITSUNE_FBX") or yo.PROJECT / "SourceArt/kogitsune/kogitsune.fbx")
EVENTS = json.loads((yo.PROJECT / "SourceArt/kogitsune/anim_kogitsune_events.json").read_text(encoding="utf-8"))
ANIM = {k: v for k, v in EVENTS.items() if isinstance(v, dict) and "frames" in v}
check, M = yo.check, u.MaterialShadingModel
# 左の目の玉の中心と半径、うるみの光（大、小）の向き（UE の向き、cm。体は +Y を向き、左が +X）。FBX の目の頂点から求めた
EYE, EYE_R = (2.16, 22.23, 53.94), 4.86
GLINTS = {1: ((4.21, 26.59, 54.86), (5.49, 25.82, 53.54)), -1: ((-5.30, 25.91, 54.72), (-4.59, 26.48, 53.46))}


@contextmanager
def home():
    """翼龍と石亀の道具の行き先を、子狐のフォルダーに変える"""
    old, im.ROOT, yo.ROOT = im.ROOT, ROOT, ROOT
    try:
        yield
    finally:
        im.ROOT, yo.ROOT = old, SHARED


def common(g):
    return dict(Cloud=im.tex(g, SHARED + "/T_YokuryuFlame"), Grain=im.tex(g, oo.ROOT + "/T_UroAsh"), UV=g.node("TextureCoordinate"), Col=yo.vertex(g), Pos=yo.ref_position(g),
                N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"), Far=g.custom("return distance(A, B);", 1, A=g.node("WorldPosition"), B=g.node("CameraPositionWS")))


PX = "float px = Far*ResolvedView.ClipToView[1][1]*2.*ResolvedView.ViewSizeAndInvSize.w;      // 画面の1点が何 cm か\n"
BARBS = PX + """
// 羽の筋。根元から先（V）へ長くのびた細い模様。近づいた時だけ見せる
float near = smoothstep(.085, .030, px);
float2 q = float2(UV.x*9., UV.y*.55); float e = .010;
float s0 = Texture2DSample(Cloud, CloudSampler, q).a, s1 = Texture2DSample(Cloud, CloudSampler, q + float2(e, 0)).a;
float f0 = Texture2DSample(Cloud, CloudSampler, q*float2(3.1, 2.3)+.37).a, f1 = Texture2DSample(Cloud, CloudSampler, q*float2(3.1, 2.3)+.37 + float2(e*2., 0)).a;
float barb = (s0-.5)*.6 + (f0-.5)*.7;
Normal = normalize(float3(((s1-s0)*3. + (f1-f0)*2.)*Relief*near, 0., 1.));
float nv = saturate(abs(dot(N, V)));
"""
FUR = BARBS + """
float broad = Texture2DSample(Cloud, CloudSampler, Pos.yz*.011 + Pos.x*.007).a;
float plume = step(.01, Col.g);                                      // 羽は 1、下地（顔や脚の面）は 0。下地に長い筋を出すと、木目に見える
float tone = .62 + (Col.r-.5)*Facet*lerp(1.35, 1., plume) + (broad-.5)*.22 + barb*Streak*near*lerp(.16, 1., plume);
Normal = normalize(lerp(float3(0, 0, 1), Normal, lerp(.35, 1., plume)));
float3 c = lerp(Dark, Light, saturate(tone))*lerp(.84, 1., plume);      // 顔の面は、羽より少し暗くして差を出す
// 羽の根元と重なりの暗がりは、灰色ではなく、少し青い陰にする
float deep = smoothstep(.10, .75, Col.b);
c = lerp(c, Shadow, deep*Depth);
float lid = step(distance(float3(abs(Pos.x), Pos.yz), Eye), 5.5);      // 開いている間は目の奥に入る、まぶた
c *= 1.-.45*lid;
float tip = smoothstep(.35, 1., Col.g);
c = lerp(c, Light, tip*.15);
Back = Glow*c*(tip*.75 + pow(1.-nv, 2.)*.25 + .05)*(1.-deep);      // 薄い縁と先は、裏からの光を通す
Shade = (1.-.45*deep)*(1.-.6*lid);
return c;
"""


def lit(name, code, **knobs):
    g = yo.Graph(name, shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True)
    c = g.custom(code, 3, extra=[("Normal", 3), ("Back", 3), ("Shade", 1)], **common(g), **knobs)
    for pin, prop in (("", "BASE_COLOR"), ("Normal", "NORMAL"), ("Back", "SUBSURFACE_COLOR"), ("Shade", "AMBIENT_OCCLUSION")):
        g.out((c, pin) if pin else c, prop)
    g.out(g.param("Roughness", .88), "ROUGHNESS")
    g.out(g.param("Specular", .15), "SPECULAR")
    return g, c


def fur():
    g, _ = lit("M_Fox_Fur", FUR, Eye=EYE, Facet=1.05, Streak=.62, Relief=1.3, Depth=.60, Dark=(.335, .350, .385), Light=(.635, .630, .615), Shadow=(.235, .280, .375), Glow=(.80, .80, .79))
    # 羽の先だけが、風で少しゆれる。ふだんは Sway=0 で動かない
    g.out(g.custom("""float tip = smoothstep(.15, 1., Col.g), g = sin(Time*4.7+Pos.x*.11+Pos.z*.07)*.6 + sin(Time*8.3+Pos.y*.19+Pos.z*.13)*.4;
return float3(.5, .8, .3)*(g+.35)*tip*tip*Sway;""", 3, Col=yo.vertex(g), Pos=g.node("PreSkinnedPosition"), Time=g.node("Time"), Sway=0.), "WORLD_POSITION_OFFSET")
    return g.done()


SKY = BARBS + """
float deep = smoothstep(.05, .6, Col.b), tail = step(Pos.y, -14.);
float tone = Col.g*.62 + (Col.r-.5)*Facet*lerp(1., .22, tail) + barb*.45*near + .12;      // 尾は、三角ごとの色の差が市松に見えるので、小さくする
float3 c; float op = 1.;
if (tail < .5) {
  c = lerp(EarDeep, EarLight, saturate(tone));
  Back = EarGlow*lerp(.55, 1., saturate(tone))*(1.-.7*deep);      // 耳は薄い。後ろに光があると、空色に透ける
} else {
  // 尾の芯の線にそって、流れる向きの座標を作る（先へ何 cm、芯から横へ何 cm）
  const float2 P[10] = { float2(-20, 34), float2(-27.5, 28), float2(-36, 24.5), float2(-45, 26), float2(-52, 32.5), float2(-53.5, 41), float2(-49.5, 48.5), float2(-50.5, 56), float2(-57.5, 60.5), float2(-65, 55) };
  float2 p = Pos.yz; float best = 1e5, run = 0., s = 0., a = 0.;
  for (int i = 0; i < 9; i++) {
    float2 d = P[i+1]-P[i], v = p-P[i]; float l = length(d), h = clamp(dot(v, d)/(l*l), i == 0 ? -1. : 0., i == 8 ? 1.6 : 1.), q2 = length(v-d*h);
    if (q2 < best) { best = q2; s = run + l*h; a = (d.x*v.y - d.y*v.x)/l; }
    run += l;
  }
  float t = Time*Flow;
  float2 w = float2(a*.020 + Pos.x*.013, s*.0062);
  float bend = Texture2DSample(Cloud, CloudSampler, w*1.3 + float2(.2, -t*.5)).a - .5;
  float wind = Texture2DSample(Cloud, CloudSampler, float2(w.x*1.6 + bend*.10, w.y*1.1 - t)).a, thin = Texture2DSample(Cloud, CloudSampler, float2(w.x*4.2 + bend*.18, w.y*1.7 - t*1.5)).a;
  float streak = smoothstep(.34, .66, wind*.6 + thin*.4);
  float away = smoothstep(16., 62., s);                            // 根元は羽、先へ行くほど風
  c = lerp(WindDeep, WindLight, saturate(tone*.55 + streak*.55*lerp(.5, 1., away) - .05));
  op = lerp(1., lerp(Thin, 1., streak), away) + pow(1.-nv, 2.5)*.35;      // 筋のあいだが透け、ふちは濃く残る
  Back = c*WindGlow*lerp(.5, 1., away);
}
c = lerp(c, Shadow, deep*.6);
// 尾の下の帯は、三角ごとの面の向きが市松に見える。光の当たり方をならす
float3 smoothed = normalize(mul(Parameters.TangentToWorld, normalize(V + float3(0, 0, .8))));
Normal = normalize(lerp(Normal, smoothed, tail*smoothstep(31., 24., Pos.z)*.85));
Shade = 1.-.4*deep;
float show = tail < .5 || Side > 0. ? 1. : 0.;                       // 尾は裏の面を描かない。暗い内側ではなく、向こうの景色が透ける
Mask = op > Firm ? show : 0.;                                     // 濃い所は、ふつうの面
Solid = op > .4 ? 1. : 0.;
Veil = op > Firm ? 0. : saturate(op)*show;                        // 薄い所は、上に重ねる半透明の面（M_Fox_Wind）が描く。境目の濃さは Firm でつながる
return c;
"""


def sky(wind=False):
    """耳の内側と風の尾。wind=True は、尾の薄い所だけを描く、半透明の重ね"""
    if wind:
        g = yo.Graph("M_Fox_Wind", shading_model=M.MSM_TWO_SIDED_FOLIAGE, blend_mode=u.BlendMode.BLEND_TRANSLUCENT, translucency_lighting_mode=u.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    else:
        g = yo.Graph("M_Fox_Sky", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True, blend_mode=u.BlendMode.BLEND_MASKED, opacity_mask_clip_value=.5)
    c = g.custom(SKY, 3, extra=[("Normal", 3), ("Back", 3), ("Shade", 1), ("Mask", 1), ("Solid", 1), ("Veil", 1)], **common(g), Time=g.node("Time"), Side=g.node("TwoSidedSign"), Facet=.36, Relief=1., Flow=.16,
                 Thin=.20, Firm=.88, WindGlow=.75, EarDeep=(.125, .275, .50), EarLight=(.40, .61, .80), EarGlow=(.16, .32, .50), WindDeep=(.17, .36, .60), WindLight=(.52, .73, .88), Shadow=(.07, .15, .30))
    for pin, prop in (("", "BASE_COLOR"), ("Normal", "NORMAL"), ("Back", "SUBSURFACE_COLOR"), ("Shade", "AMBIENT_OCCLUSION")):
        g.out((c, pin) if pin else c, prop)
    if wind:
        g.out((c, "Veil"), "OPACITY")
    else:
        hole = g.node("ShadowReplace")
        g.link((c, "Mask"), hole, "Default")
        g.link((c, "Solid"), hole, "Shadow")
        g.out(hole, "OPACITY_MASK")
    g.out(g.param("Roughness", .8), "ROUGHNESS")
    g.out(g.param("Specular", .2), "SPECULAR")
    return g.done()


def navy():
    """足先、目のふち、鼻。つや消しで、鼻だけ少し湿っている"""
    g = yo.Graph("M_Fox_Navy", shading_model=M.MSM_DEFAULT_LIT, two_sided=True)      # 目のふちの内側の壁は裏向きなので、両面を描く。片面だと、奥の白い毛が細い線になって見える
    c = g.custom(PX + """
float near = smoothstep(.085, .030, px), n = Texture2DSample(Cloud, CloudSampler, UV*1.3).a, p = Texture2DSample(Grain, GrainSampler, UV*4.).a;
float nose = smoothstep(36.2, 36.9, Pos.y)*step(48., Pos.z);
Rough = lerp(.82, lerp(.34, .50, p), nose); Spec = lerp(.18, .42, nose);
return lerp(Dark, Light, saturate(Col.r*.7 + (n-.5)*.5 + (p-.6)*.35*near + .12))*(1.-.5*Col.b);""", 3, extra=[("Rough", 1), ("Spec", 1)], **common(g), Dark=(.0100, .0120, .032), Light=(.036, .043, .092))
    g.out(c, "BASE_COLOR")
    g.out((c, "Rough"), "ROUGHNESS")
    g.out((c, "Spec"), "SPECULAR")
    return g.done()


def eye():
    """濃い紺の目。光は大1つ小1つで、頭に付いて動く。太陽の照り返しは光が増えるので使わない"""
    g = yo.Graph("M_Fox_Eye", shading_model=M.MSM_DEFAULT_LIT)
    far = lambda p, side: tuple((a-b*m)/EYE_R for a, b, m in zip(p, EYE, (side, 1, 1)))
    spots = {f"{name}{i+1}": far(p, side) for name, side in (("L", 1), ("R", -1)) for i, p in enumerate(GLINTS[side])}
    c = g.custom("""
float side = Pos.x > 0. ? 1. : -1.;
float3 d = normalize(Pos - float3(Centre.x*side, Centre.yz));
float3 g1 = normalize(side > 0. ? L1 : R1), g2 = normalize(side > 0. ? L2 : R2);
float glint = smoothstep(.135, .085, distance(d, g1)) + .38*smoothstep(.070, .038, distance(d, g2));
float rim = pow(1.-saturate(dot(N, V)), 3.), up = smoothstep(.34, .08, d.z);      // 上はまぶたの影で暗く、下ほど紺が明るく透ける
float3 c = lerp(Dark, Blue, up*(1.-rim)*lerp(.7, 1.15, Col.r));
Glow = glint*Glint + c*.20 + Sky*rim*.04;
return c;""", 3, extra=[("Glow", 3)], Pos=yo.ref_position(g), Col=yo.vertex(g), N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"),
                 Centre=EYE, **spots, Glint=(.84, .88, .92), Sky=(.30, .36, .46), Dark=(.0035, .0065, .026), Blue=(.0085, .0190, .066))
    g.out(c, "BASE_COLOR")
    g.out((c, "Glow"), "EMISSIVE_COLOR")
    # モデルにある角ばった光の板は、目の玉の中へ沈め、上の丸い光に置きかえる
    g.out(g.custom("return N*-.3*step(.3, G);", 3, N=g.node("VertexNormalWS"), G=(g.node("VertexColor"), "G")), "WORLD_POSITION_OFFSET")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done()


def mouth():
    g = yo.Graph("M_Fox_Mouth", shading_model=M.MSM_DEFAULT_LIT)
    g.out(g.custom("float n = Texture2DSample(Grain, GrainSampler, Pos.xy*.09).a; return lerp(Inside, Tongue, Col.g)*lerp(.85, 1.1, n);", 3, Pos=yo.ref_position(g), Col=yo.vertex(g),
                   Grain=im.tex(g, oo.ROOT + "/T_UroAsh"), Inside=(.060, .018, .024), Tongue=(.46, .165, .165)), "BASE_COLOR")
    g.out(g.param("Roughness", .55), "ROUGHNESS")
    g.out(g.param("Specular", .3), "SPECULAR")
    return g.done()


def materials():
    return {"M_Fox_Fur": fur(), "M_Fox_Sky": sky(), "M_Fox_Navy": navy(), "M_Fox_Eye": eye(), "M_Fox_Mouth": mouth()}


def main():
    with home():
        mesh = yo.import_mesh(SOURCE, "SK_Kogitsune")
        mats, wind = materials(), sky(True)
        slots = mesh.get_editor_property("materials")
        for i, slot in enumerate(slots):
            name = str(slot.material_slot_name)
            slot.material_interface = check(mats.get(name), name)
            if name == "M_Fox_Sky":
                slot.overlay_material_interface = wind
            slots[i] = slot
        mesh.set_editor_property("materials", slots)
        rig = mesh.get_editor_property("skeleton")
        yo.save(rig)
        yo.save(mesh)
        names = im.motions(rig, SOURCE, "Kogitsune")
        check(set(names) == set(ANIM), f"FBX と JSON の動きが合わない {sorted(set(names) ^ set(ANIM))}")
        wrong = [f"{n} FBX={names[n]:.1f} JSON={e['frames']}" for n, e in ANIM.items() if abs(names[n]-e["frames"]) > 1.01]
        check(not wrong, f"動きの長さが合わない {wrong}")
        b = mesh.get_bounds()
        u.log(f"size_cm={b.box_extent*2.} at={b.origin}")
    u.log("HORO_KOGITSUNE_OK")


if __name__ == "__main__":
    main()
