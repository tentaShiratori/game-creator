"""霧のクラゲの取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。

モデルか動きが変わったら、これの代わりに rebuild_kurage.py を動かす。先に翼龍、大猪、猟犬、石亀のアセットが要る（読むだけ）。
つまみは、体のコンポーネントの Custom Primitive Data に入れる（番号は KNOBS）。透けるふちの重ね（M_Kurage_AshVeil）まで、1回で同じ値がとどく:
  0 Crumble  Crumble の動きの何コマ目か。ふだんは 0。anim_kurage_events.json の order の順に、板が1枚ずつ白い灰になって消える
  1 Weak     1 で、芯の割れ目の奥が淡く光る（弱点）。ふだんは 0
  2 Shroud   1 で、体が霧の色に溶けて、黒い穴だけが見える。ふだんは 0。色は FOG（場面の霧の色とそろえる）
"""
import json
import math
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ishigame as im
import import_ryoken as ry

ROOT, SHARED = "/Game/Horo/Kurage", "/Game/Horo/Yokuryu"
SOURCE = yo.PROJECT / "SourceArt/kurage/kurage.fbx"
EVENTS = json.loads((yo.PROJECT / "SourceArt/kurage/anim_kurage_events.json").read_text(encoding="utf-8"))
ANIM = {k: v for k, v in EVENTS.items() if isinstance(v, dict) and "frames" in v}
check, M, B = yo.check, u.MaterialShadingModel, u.BlendMode
PLATES, FOG, KNOBS = 11, (.245, .275, .305), {"Crumble": 0, "Weak": 1, "Shroud": 2}
# 板1の穴の底と、外への向き。骨で動く前の位置（UE の向き、cm。体は +Y を向き、左が +X）。ほかの板は、軸のまわりに回すと重なる
HOLE, AXIS = (0., 39.3, 172.1), (0., .9063, .4226)
TIMES = [next(float(e["frame"]) for e in EVENTS["Crumble"]["order"] if e["part_id"] == i) for i in range(14)]


@contextmanager
def home():
    """翼龍と石亀と猟犬の道具の行き先を、クラゲのフォルダーに変える"""
    old, im.ROOT, ry.ROOT, yo.ROOT = (im.ROOT, ry.ROOT), ROOT, ROOT, ROOT
    try:
        yield
    finally:
        (im.ROOT, ry.ROOT), yo.ROOT = old, SHARED


def hole_at(i):
    """板 i（1〜11）の穴の口の (位置, 外への向き)"""
    a = math.tau*(i-1)/PLATES
    spin = lambda p: (p[0]*math.cos(a)+p[1]*math.sin(a), p[1]*math.cos(a)-p[0]*math.sin(a), p[2])
    return spin([c+d*6. for c, d in zip(HOLE, AXIS)]), spin(AXIS)


GONE = "static const float T[14] = {" + ", ".join(f"{t:.1f}" for t in TIMES) + "};" + """
int id = clamp((int)floor(Part.x*16.), 0, 13);                  // 部分の番号。0 芯と頂、1〜11 板、12 触手、13 膜
float n = Texture2DSampleLevel(Cloud, CloudSampler, Pos.xz*.021 + Pos.y*.017, 0).a*.6 + Texture2DSampleLevel(Cloud, CloudSampler, Pos.yz*.075 + Pos.x*.06, 0).a*.4;
return (Crumble - T[id] - Part.y*8. - saturate((n-.25)*2.)*13.)/5.;      // 0 で白くなり始め、1 で消える。Part.y は取り込みで上下が逆になり、0 が先に消える所
"""


def cloud(g):
    return im.tex(g, SHARED + "/T_YokuryuFlame")


def knob(g, name):
    return g.node("ScalarParameter", parameter_name=name, default_value=0., use_custom_primitive_data=True, primitive_data_index=KNOBS[name])


def shroud(g, color):
    """体の色を霧の色へ溶かす"""
    c = g.custom("Glow = Fog*Shroud; return C*(1.-Shroud);", 3, extra=[("Glow", 3)], C=color, Fog=FOG, Shroud=knob(g, "Shroud"))
    g.out(c, "BASE_COLOR")
    g.out((c, "Glow"), "EMISSIVE_COLOR")


def gone(g):
    return g.custom(GONE, 1, Pos=yo.ref_position(g), Part=g.node("TextureCoordinate", coordinate_index=2), Cloud=cloud(g), Crumble=knob(g, "Crumble"))


STONE = dict(Tiling=1.2, Contrast=.30, Dark=(.082, .085, .090), Light=(.200, .207, .218), Rust=(.99, .98, .97), Dust=(.235, .232, .224), DustAmount=.30,
             Chip=(.335, .330, .318), Veins=.45, EdgeChip=.62, Relief=1.1)


def ash(veil=False):
    """石と灰。板の下のとがったふちは薄く透ける。濃い所はふつうの面、薄い所は veil=True の半透明の重ねが描く"""
    if veil:
        g = yo.Graph("M_Kurage_AshVeil", shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_TRANSLUCENT, translucency_lighting_mode=u.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    else:
        g = yo.Graph("M_Kurage_Ash", shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_MASKED, opacity_mask_clip_value=.5, two_sided=True)      # 板の裏の細いすき間から、向こうが見えないように両面
    col, pos = yo.vertex(g), yo.ref_position(g)
    # 触手は小さな三角が並ぶので、面ごとの色の差を小さくする
    calm = g.custom("return float3(Part.x > .7 && Part.x < .8 && Col.r < .96 ? lerp(.45, Col.r, .35) : Col.r, Col.gb);", 3, Col=col, Part=g.node("TextureCoordinate", coordinate_index=2))
    body = oo.rock(g, STONE, calm, pos, g.node("VertexNormalWS"))
    k = gone(g)
    a = oo.use(g, ry.boar("MF_UroAsh"), BaseColor=body, Normal=(body, "Normal"), Amount=g.custom("return max(Col.g*AshAmount, saturate(K*1.4+1.4));", 1, Col=col, K=k, AshAmount=.85), UV=g.node("TextureCoordinate"))
    # 芯の石は、割れ目が光る間だけ少し暗くして、光を引き立てる
    shroud(g, g.custom("float core = step(Part.x, .06)*step(Pos.z, 250.); return C*lerp(float3(1., 1., 1.), AshTone, M)*(1.-.50*Weak*core)*(1.-.35*core);", 3, C=(a, "BaseColor"), M=(a, "Mask"), Part=g.node("TextureCoordinate", coordinate_index=2), Pos=pos, AshTone=(.56, .60, .66), Weak=knob(g, "Weak")))
    g.out((a, "Normal"), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    g.out((body, "Shade"), "AMBIENT_OCCLUSION")
    edge = g.custom("""
float n = Texture2DSample(Cloud, CloudSampler, UV*1.7).a*.6 + Texture2DSample(Cloud, CloudSampler, UV*5.3).a*.4;
float op = 1. - smoothstep(.08, .95, Thin.x + (n-.5)*.55*step(.02, Thin.x))*Clear, live = K < 1. ? 1. : 0.;
Mask = op > Firm ? live : 0.; Solid = op > .5 ? live : 0.;
return op > Firm ? 0. : op*live;""", 1, extra=[("Mask", 1), ("Solid", 1)], Thin=g.node("TextureCoordinate", coordinate_index=1), UV=g.node("TextureCoordinate"), Cloud=cloud(g), K=k, Clear=.80, Firm=.93)
    if veil:
        g.out(edge, "OPACITY")
    else:
        shade = g.node("ShadowReplace")
        g.link((edge, "Mask"), shade, "Default")
        g.link((edge, "Solid"), shade, "Shadow")
        g.out(shade, "OPACITY_MASK")
    return g.done()


def hole():
    """光を返さない黒。MF_UroHole の Near で、穴の中を真っ黒にする。11個の穴は、板1の穴へ回して重ね、同じ値を使う"""
    g = yo.Graph("M_Kurage_Hole", shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_MASKED, opacity_mask_clip_value=.5)
    g.out(g.custom("return K < 1. ? 1. : 0.;", 1, K=gone(g)), "OPACITY_MASK")
    at = g.custom("float a = (floor(Part.x*16.)-1.)*6.28318531/11.; return float3(P.x*cos(a)-P.y*sin(a), P.x*sin(a)+P.y*cos(a), P.z);", 3, P=g.node("PreSkinnedPosition"), Part=g.node("TextureCoordinate", coordinate_index=2))
    h = oo.use(g, ry.boar("MF_UroHole"), PreSkinnedPosition=at, NormalWS=g.node("VertexNormalWS"), IsCap=g.custom("return step(R, .001);", 1, R=(g.node("VertexColor"), "R")))
    g.out((h, "Offset"), "WORLD_POSITION_OFFSET")
    g.out(g.custom("return lerp(.0012, 0., Near).xxx;", 3, Near=(h, "Near")), "BASE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done()


def crack():
    """芯の割れ目の黒。Weak で、奥の方だけが淡く光る。石に近いふちは黒いまま残し、白い塗料に見えないようにする"""
    g = yo.Graph("M_Kurage_Crack", shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_MASKED, opacity_mask_clip_value=.5)
    g.out(g.custom("return K < 1. ? 1. : 0.;", 1, K=gone(g)), "OPACITY_MASK")
    g.out(g.param("Black", (.0012, .0012, .0012)), "BASE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    g.out(g.custom("""
float3 d = Pos - float3(0, 0, 222.); d.xy -= View.xy*1.6;         // 奥にある光に見えるよう、見る向きで少しずらす
float az = atan2(d.x, d.y), up = d.z/19.;                          // 正面が 0
float h = exp(-pow(az/.36, 2.)*1.6);                               // 正面の大きな割れ目
h += .55*exp(-pow((abs(az)-2.12)/.17, 2.)*1.6);                    // 後ろの2本
h *= pow(saturate(1.-up*up), .8);
float2 q = float2(az*9., d.z);
float n = Texture2DSampleLevel(Cloud, CloudSampler, q*.024 + float2(.010, -.030)*Time, 1).a*.65 + Texture2DSampleLevel(Cloud, CloudSampler, q*.070 + float2(-.02, .035)*Time, 1).a*.35;
float vein = smoothstep(.24, .0, abs(az + (n-.5)*.9)/(.35+.65*saturate(1.-up*up)));
float beat = .80 + .20*sin(Time*2.4);
return Pale*Weak*beat*(pow(saturate(h), 1.7)*lerp(.12, .50, smoothstep(.30, .72, n)) + h*vein*.50);""", 3, Pos=yo.ref_position(g), View=g.node("CameraVectorWS"), Time=g.node("Time"), Cloud=cloud(g), Weak=knob(g, "Weak"), Pale=(1.15, 1.55, 1.50)), "EMISSIVE_COLOR")
    return g.done()


def mist():
    """触手の縁のひれ、奥の細い触手、板の間の膜。頂点カラーの A が下がるほど、ちぎれて霧に溶け、先へ流れる"""
    g = yo.Graph("M_Kurage_Mist", shading_model=M.MSM_DEFAULT_LIT, blend_mode=B.BLEND_TRANSLUCENT, two_sided=True, translucency_lighting_mode=u.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
    c = g.custom("""
float film = step(.79, Part.x), t = Time*Flow;
float2 q = UV*float2(1.3, .8);
float n = Texture2DSample(Cloud, CloudSampler, q*1.5 + float2(0, -t)).a*.55 + Texture2DSample(Cloud, CloudSampler, q*4.1 + float2(t*.3, -t*1.7)).a*.45;
float op = smoothstep(0., .42, A*1.35 - (1.-A)*n*1.5 - .05);
op = lerp(op, op*op, .4)*lerp(1., .42, film);
Alpha = op*saturate(1.-K)*Dense;
float3 c = lerp(Dark, Light, saturate(n*.9 + (Col.r-.5)*.5));
return lerp(c, Thin, saturate(1.-A)*.55);""", 3, extra=[("Alpha", 1)], A=(g.node("VertexColor"), "A"), Col=yo.vertex(g), UV=g.node("TextureCoordinate"), Part=g.node("TextureCoordinate", coordinate_index=2), Time=g.node("Time"), K=gone(g), Cloud=cloud(g),
                 Flow=.10, Dense=.95, Dark=(.050, .050, .052), Light=(.150, .150, .152), Thin=(.060, .061, .066))
    shroud(g, c)
    g.out((c, "Alpha"), "OPACITY")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done()


def materials():
    return {"M_Kurage_Ash": ash(), "M_Kurage_Hole": ry.instance("MI_Kurage_Hole", hole(), dict(Centre=HOLE, Axis=AXIS, Radius=7.1, Lift=0.)), "M_Kurage_Crack": crack(), "M_Kurage_Mist": mist()}


def main():
    with home():
        mesh = yo.import_mesh(SOURCE, "SK_Kurage")
        mats, veil = materials(), ash(True)
        slots = mesh.get_editor_property("materials")
        for i, slot in enumerate(slots):
            name = str(slot.material_slot_name)
            slot.material_interface = check(mats.get(name), name)
            if name == "M_Kurage_Ash":
                slot.overlay_material_interface = veil
            slots[i] = slot
        mesh.set_editor_property("materials", slots)
        rig = mesh.get_editor_property("skeleton")
        yo.save(rig)
        yo.save(mesh)
        names = im.motions(rig, SOURCE, "Kurage")
        check(set(names) == set(ANIM), f"FBX と JSON の動きが合わない {sorted(set(names) ^ set(ANIM))}")
        wrong = [f"{n} FBX={names[n]:.1f} JSON={e['frames']}" for n, e in ANIM.items() if abs(names[n]-e["frames"]) > 1.01]
        check(not wrong, f"動きの長さが合わない {wrong}")
        b = mesh.get_bounds()
        u.log(f"size_cm={b.box_extent*2.} at={b.origin}")
    u.log("HORO_KURAGE_OK")


if __name__ == "__main__":
    main()
