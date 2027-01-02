"""難破船のヤドカリ（2章のボス）の取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。

モデルか動きが変わったら、これの代わりに rebuild_hermit.py を動かす。先に翼龍、大猪、猟犬、石亀のアセットが要る（読むだけ）。
つまみ Corruption は 1 で侵された姿、0 で正気の姿。メッシュの全部の材質に同じ値を入れる。穴は、シェイプキー Healed の板が前からふさぐ。
体は UE でも +X を向く。Blender と JSON の +Y（左）は、UE では -Y になる（side() で写す）。
"""
import json
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ishigame as im
import import_ryoken as ry

ROOT, SHARED = "/Game/Horo/WreckHermit", "/Game/Horo/Yokuryu"
SOURCE = yo.PROJECT / "SourceArt/wreck_hermit/wreck_hermit.fbx"
ANIM = json.loads((yo.PROJECT / "SourceArt/wreck_hermit/anim_wreck_hermit_events.json").read_text(encoding="utf-8"))["animations"]
check, props, M, B = yo.check, yo.props, u.MaterialShadingModel, u.BlendMode
HOLE, AXIS, RADIUS = (-125.86, -38.75, 418.06), (-.0354, -.9962, .0796), 50.      # 船腹の穴の底の中心、外への向き、口の半径（UE の向き、cm）
EYE, EYE_R = (360.63, -46.32, 413.26), 19.63                                       # 左の目の玉。右は y を反対にする


def side(p):
    """JSON の位置（前, 左, 上）を UE の位置へ"""
    return (p[0], -p[1], p[2])


@contextmanager
def home():
    """翼龍、石亀、猟犬の道具の行き先を、ヤドカリのフォルダーに変える"""
    old, im.ROOT, ry.ROOT, yo.ROOT = (im.ROOT, ry.ROOT), ROOT, ROOT, ROOT
    try:
        yield
    finally:
        (im.ROOT, ry.ROOT), yo.ROOT = old, SHARED


# 設定画の細かい割れと、さびの線。模様は Blender の見本と同じ数で、HLSL で作る（UV は 100cm で 1）
TOOLS = """
struct Pattern {                                                     // Custom ノードの中で関数を使うための入れ物
  float span(float x, float a, float b) { return saturate((x-a)/(b-a)); }
  float2 h(float2 p) { return frac(sin(float2(dot(p, float2(127.1, 311.7)), dot(p, float2(269.5, 183.3))))*43758.5453); }
  float g(float2 p) {
    float2 i = floor(p), f = p-i, k = f*f*f*(f*(f*6.-15.)+10.);
    return lerp(lerp(dot(h(i)*2.-1., f), dot(h(i+float2(1, 0))*2.-1., f-float2(1, 0)), k.x), lerp(dot(h(i+float2(0, 1))*2.-1., f-float2(0, 1)), dot(h(i+1.)*2.-1., f-1.), k.x), k.y);
  }
  float n(float2 p, int oct, float rough) { float s = 0., w = 1., t = 0.; for (int i = 0; i < oct; i++) { s += g(p)*w; t += w; w *= rough; p = p*2.02+float2(5.3, 9.1); } return .5+.62*s/t; }
  float3 cell(float2 x, out float2 id) {                       // x = 縁までの距離、yz = そのマスの中心からの向き
    float2 i = floor(x), f = x-i, mg, mr; float md = 9.;
    for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++) { float2 o = float2(a, b), r = o+h(i+o)-f; float d = dot(r, r); if (d < md) { md = d; mr = r; mg = o; } }
    float e = 9.;
    for (int c = -2; c <= 2; c++) for (int d2 = -2; d2 <= 2; d2++) { float2 o = mg+float2(c, d2), r = o+h(i+o)-f; if (dot(mr-r, mr-r) > 1e-5) e = min(e, dot(.5*(mr+r), normalize(r-mr))); }
    id = h(i+mg+17.3); return float3(e, mr);
  }
  float3 tri(float2 x, out float2 id) {                        // 角をずらした三角の網目。x = 辺までの距離、yz = 三角の中心からの向き
    float2 i = floor(x), v[16]; float best = -9.; float2 m = 0; id = 0;
    for (int k = 0; k < 16; k++) { float2 o = float2(k%4-1, k/4-1); v[k] = o+.64*(h(i+o)-.5)-(x-i); }
    for (int q = 0; q < 18; q++) {
      int c = (q/2)%3+((q/2)/3)*4; bool flip = h(i+float2(c%4, c/4)+40.).x > .5;
      float2 A = flip ? v[c+4] : v[c], B = flip ? v[c+1] : v[c+5], C = flip ? (q%2 ? v[c+5] : v[c]) : (q%2 ? v[c+4] : v[c+1]);
      float2 e0 = B-A, e1 = C-B, e2 = A-C; float s = sign(e0.x*(C-A).y-e0.y*(C-A).x);
      float d = min(s*(e0.x*-A.y+e0.y*A.x)/length(e0), min(s*(e1.x*-B.y+e1.y*B.x)/length(e1), s*(e2.x*-C.y+e2.y*C.x)/length(e2)));
      if (d > best) { best = d; m = (A+B+C)/3.; id = h(i+float2(c%4, c/4)*3.7+q%2*9.1+17.3); }
    }
    return float3(max(best, 0.), -m);
  }
} F;
"""
PX = "float px = Far*ResolvedView.ClipToView[1][1]*2.*ResolvedView.ViewSizeAndInvSize.w;      // 画面の1点が何 cm か\n"
TONE = TOOLS + PX + """
float near = smoothstep(2.6, .7, px), edge = step(.96, Col.r), r = edge > .5 ? .45 : Col.r;
float big = F.n(UV*1.6, 3, .6), fine = lerp(.5, F.n(UV*13., 4, .7), smoothstep(6., 1.5, px));
float tone = r*.55 + big*.55 + (fine-.5);
float4 t = Texture2DSample(Rock, RockSampler, UV*1.35);
"""
SHELL = TONE + """
float2 id; float3 v = F.tri(UV*Mesh, id);
float3 c = lerp(Deep, Blue, F.span(tone, .15, 1.));
c = lerp(c, float3(.008, .012, .022), id.x*.60);                                         // 細かな面ごとの濃淡
c = lerp(c, Blue*1.5, smoothstep(.60, 1., id.y)*.45);
// ひび。画面の1点より細い線は、その分だけ薄くする
float wid = F.span(F.n(UV*2.3, 3, .6), .34, .66)*.028*Crack, aa = max(.006, px*.01*Mesh);
float line_ = saturate((wid-v.x)/aa+.5)*saturate(wid/aa*1.5)*step(1e-4, wid);
c = lerp(c, CrackRust, line_*CrackPower);
c = lerp(c, float3(.060, .040, .028), F.span(F.n(UV*2.7, 4, .65), .58, .74)*.40);         // さびのしみ
float gap = F.span(F.n(UV*1.15, 3, .55), .47, .60);                                      // 角の線が消える所
c = lerp(c, EdgeRust, edge*F.span(gap, 0., .6)*F.span(fine, .36, .56)*.9);
c = lerp(c, Blue*1.1, edge*(1.-gap)*.35);
float2 tilt = (id-.5)*Facet*near*(1.-edge) + (t.rg*2.-1.)*Relief*near - normalize(v.yz+1e-4)*line_*.2*near;      // 割れ面ごとに、少しずつ違う向き
Normal = normalize(float3(tilt, 1.));
float damp = F.span(F.n(UV*.9+3.1, 2, .5), .38, .62);
Rough = lerp(.60, .40, damp*(1.-line_)) + (fine-.5)*.25; Spec = lerp(.26, .42, damp)*(1.-.7*line_);
"""
WOOD = TONE + """
float gr = F.n(UV*9.*float2(.16, 3.2), 5, .7), gy = F.n((UV+float2(0, .004))*9.*float2(.16, 3.2), 5, .7);      // 木目は U に沿う
float3 c = lerp(float3(.030, .022, .016), float3(.190, .148, .110), F.span(tone*.55 + gr*.75, .38, .95));
c = lerp(c, float3(.010, .007, .005), F.span(gr, .44, .38)*.75);
c = lerp(c, float3(.215, .165, .120), edge*lerp(.1, .8, F.span(fine, .38, .6)));
float damp = F.span(F.n(UV*.55+7.7, 3, .55), .34, .60);
c *= lerp(1.20, .74, damp);                                                              // 濡れた所は暗い
Normal = normalize(float3((t.rg*2.-1.)*.25*near + float2(0, (gr-gy)*9.*near), 1.));
Rough = lerp(.88, .52, damp)+(gr-.5)*.2; Spec = lerp(.18, .36, damp);
"""
SAIL = TONE + """
float cl = F.n(UV*22.*float2(.25, 2.2), 3, .6), cr = F.n(UV.yx*22.*float2(.25, 2.2)+3., 3, .6);
float3 c = lerp(float3(.080, .070, .058), float3(.300, .272, .228), F.span(tone + (cl+cr)*.17, .3, 1.15));
c = lerp(c, float3(.075, .058, .040), F.span(F.n(UV*1.9+5., 4, .6), .54, .70)*.6);          // 潮のしみ
Normal = normalize(float3((cr-.5)*.5*near, (cl-.5)*.5*near, 1.));
Rough = .95; Spec = .1;
"""
IRON = TONE + """
float3 c = lerp(float3(.022, .018, .015), float3(.082, .062, .045), F.span(tone, .15, 1.));
float2 id; float3 v = F.cell(UV*9., id);
float rust = F.span(F.n(UV*4., 5, .6), .50, .66);
c = lerp(c, float3(.085, .038, .020), rust*.75);
c = lerp(c, c*.45, smoothstep(.10, .0, v.x)*.5*near);                                     // さびのめくれ
c = lerp(c, float3(.170, .135, .102), edge*lerp(.1, .75, F.span(fine, .36, .6)));
Normal = normalize(float3((t.rg*2.-1.)*1.0*near + (id-.5)*.16*near, 1.));
Rough = lerp(.50, .88, rust); Spec = lerp(.45, .2, rust);
"""
SEASHELL = TONE + """
float3 c = lerp(float3(.20, .135, .100), float3(.66, .55, .45), F.span(tone, .15, 1.05));
Normal = normalize(float3((t.rg*2.-1.)*.3*near, 1.)); Rough = .55; Spec = .35;
"""
END = """
c = lerp(c, float3(.004, .0035, .003), Col.b*.93);                                         // すき間の暗がり
Shade = 1.-.7*Col.b;
return c;"""


def body(name, code, ash=1., foliage=0., **knobs):
    g = yo.Graph(name, shading_model=M.MSM_TWO_SIDED_FOLIAGE if foliage else M.MSM_DEFAULT_LIT, two_sided=bool(foliage))
    col, uv, tex = yo.vertex(g), g.node("TextureCoordinate"), lambda p: g.node("TextureObject", texture=check(u.load_asset(p), p))
    c = g.custom(code + END, 3, extra=[("Normal", 3), ("Shade", 1), ("Rough", 1), ("Spec", 1)], UV=uv, Col=col, Rock=tex(oo.ROOT + "/T_BoarRock"),
                 Far=g.custom("return distance(A, B);", 1, A=g.node("WorldPosition"), B=g.node("CameraPositionWS")), **knobs)
    if ash:                                                        # 穴のまわりの、白く乾いた灰
        a = oo.use(g, ry.boar("MF_UroAsh"), BaseColor=c, Normal=(c, "Normal"), Amount=g.custom("return saturate(Col.g*K-(K-1.)*.9);", 1, Col=col, K=ash), UV=uv)
        # 共通の灰は、量が 0 の所にも薄いまだらを残す。甲羅では、頂点の灰の値が大きい所だけに出す
        m = g.custom("return M*smoothstep(G0, G0+.25, Col.g);" if ash > 1 else "return M;", 1, M=(a, "Mask"), **(dict(Col=col, G0=.45) if ash > 1 else {}))
        g.out(g.custom("return lerp(C, A, saturate(M*K));", 3, C=c, A=(a, "BaseColor"), M=m, K=1.) if ash > 1 else (a, "BaseColor"), "BASE_COLOR")
        g.out((c, "Normal") if ash > 1 else (a, "Normal"), "NORMAL")
        g.out(g.custom("return lerp(A, 1., M);", 1, A=(c, "Rough"), M=m), "ROUGHNESS")
        g.out(g.custom("return A*(1.-saturate(M*3.));", 1, A=(c, "Spec"), M=m), "SPECULAR")
    else:
        g.out(c, "BASE_COLOR")
        g.out((c, "Normal"), "NORMAL")
        g.out((c, "Rough"), "ROUGHNESS")
        g.out((c, "Spec"), "SPECULAR")
    if foliage:
        g.out(g.custom("return C*K;", 3, C=c, K=foliage), "SUBSURFACE_COLOR")
    g.out((c, "Shade"), "AMBIENT_OCCLUSION")
    return g.done("MORPH_TARGETS", "NIAGARA_MESH_PARTICLES")


def weed():
    """船からたれる海藻。濡れて、下ほど暗い"""
    g = yo.Graph("M_Hermit_Weed", shading_model=M.MSM_TWO_SIDED_FOLIAGE, two_sided=True, tangent_space_normal=False)
    c = g.custom("""
float n = Texture2DSample(Cloud, CloudSampler, Pos.xz*.011+Pos.y*.007).a;
float3 c = lerp(float3(.014, .017, .005), float3(.066, .068, .020), saturate(Col.r*.8+n*.35))*(1.-.6*Col.b);
Back = c*.5; return c;""", 3, extra=[("Back", 3)], Col=yo.vertex(g), Pos=yo.ref_position(g), Cloud=im.tex(g, SHARED + "/T_YokuryuFlame"))
    g.out(c, "BASE_COLOR")
    g.out((c, "Back"), "SUBSURFACE_COLOR")
    g.out(g.custom("return normalize(N*.7+float3(0, 0, .5));", 3, N=g.node("VertexNormalWS")), "NORMAL")
    g.out(g.param("Roughness", .55), "ROUGHNESS")
    g.out(g.param("Specular", .3), "SPECULAR")
    return g.done("MORPH_TARGETS")


def hole():
    """光を返さない黒。共通の MF_UroHole の Near で、穴の中を真っ黒にする。ふさぐのは Healed の板なので、底は動かさない"""
    g = yo.Graph("M_Hermit_Hole", shading_model=M.MSM_DEFAULT_LIT, two_sided=True)
    h = oo.use(g, ry.boar("MF_UroHole"), PreSkinnedPosition=g.node("PreSkinnedPosition"), NormalWS=g.node("VertexNormalWS"), IsCap=g.custom("return step(R, .001);", 1, R=(g.node("VertexColor"), "R")))
    g.out((h, "Offset"), "WORLD_POSITION_OFFSET")
    g.out(g.custom("return lerp(.0015, 0., Near).xxx;", 3, Near=(h, "Near")), "BASE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done("MORPH_TARGETS")


def eye():
    """黒い玉の目。侵されている間は、光のない墨の色。Corruption を下げると、上に縦長の光が1つ戻る。光は目に付いて動く（玉の一面に空が映るガラス玉にはしない）"""
    g = yo.Graph("M_Hermit_Eye", shading_model=M.MSM_DEFAULT_LIT)
    c = g.custom("""
float side = Pos.y < 0. ? 1. : -1.;
float3 d = (Pos - float3(Centre.x, Centre.y*side, Centre.z))/Radius; d = normalize(d);
float3 G = normalize(float3(.84, -.30, .36)), R1 = normalize(cross(float3(0, 0, 1), G)), U1 = cross(G, R1);      // まぶたのすぐ下、左前寄り
float2 q = float2(dot(d, R1), dot(d, U1)); float front = step(0., dot(d, G));
float glint = smoothstep(1., .55, length(q*float2(5.4, 3.0)))*front, low = .35*smoothstep(1., .4, length((q-float2(.10, -.62))*float2(8., 8.)))*front;
float calm = 1.-saturate(Corruption), rim = pow(1.-saturate(dot(N, V)), 3.);
float warm = smoothstep(.55, -.5, d.z)*(1.-rim);
Glow = (glint*Glint + low*Glint*.6)*lerp(Dull, 1., smoothstep(.2, 1., calm)) + Sky*rim*lerp(.03, .07, calm) + Depth*warm*calm*.5;
return lerp(Black, Depth, warm*calm);""", 3, extra=[("Glow", 3)], Pos=yo.ref_position(g), N=g.node("VertexNormalWS"), V=g.node("CameraVectorWS"), Centre=EYE, Radius=EYE_R, Corruption=1., Dull=.16,
                 Glint=(.90, .92, .94), Sky=(.30, .36, .46), Black=(.0022, .0024, .0030), Depth=(.010, .014, .020))
    g.out(c, "BASE_COLOR")
    g.out((c, "Glow"), "EMISSIVE_COLOR")
    g.out(g.param("Roughness", .45), "ROUGHNESS")
    g.out(g.param("Specular", .25), "SPECULAR")
    return g.done("MORPH_TARGETS")


def glass():
    g = yo.Graph("M_Hermit_Glass", shading_model=M.MSM_DEFAULT_LIT)
    g.out(g.param("Color", (.012, .014, .017)), "BASE_COLOR")
    g.out(g.param("Roughness", .22), "ROUGHNESS")
    g.out(g.param("Specular", .5), "SPECULAR")
    return g.done("MORPH_TARGETS")


SHELL_KNOBS = dict(Deep=(.007, .011, .021), Blue=(.038, .054, .084), CrackRust=(.056, .034, .024), EdgeRust=(.064, .039, .027), Mesh=3.1, CrackPower=.95, Crack=1., Facet=.50, Relief=.55)


def materials():
    return {"M_Hermit_Shell": body("M_Hermit_Shell", SHELL, ash=7., **SHELL_KNOBS), "M_Hermit_Wood": body("M_Hermit_Wood", WOOD), "M_Hermit_Sail": body("M_Hermit_Sail", SAIL, foliage=.35),
            "M_Hermit_Iron": body("M_Hermit_Iron", IRON, ash=0.), "M_Hermit_Weed": weed(), "M_Hermit_Seashell": body("M_Hermit_Seashell", SEASHELL, ash=0.),
            "M_Hermit_Hole": ry.instance("MI_Hermit_Hole", hole(), dict(Centre=HOLE, Axis=AXIS, Radius=RADIUS, Lift=0.)), "M_Hermit_Eye": eye(), "M_Hermit_Glass": glass()}


def model():
    """メッシュを、穴をふさぐ板（シェイプキー Healed）ごと取り込む"""
    kind = u.FBXImportType.FBXIT_SKELETAL_MESH
    o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=kind, import_mesh=True, import_as_skeletal=True,
              import_animations=False, import_materials=False, import_textures=False, create_physics_asset=False)
    props(o.get_editor_property("skeletal_mesh_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False, import_meshes_in_bone_hierarchy=True, import_morph_targets=True,
          vertex_color_import_option=u.VertexColorImportOption.REPLACE, normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
          use_t0_as_ref_pose=False, update_skeleton_reference_pose=False, preserve_smoothing_groups=True)
    mesh = check(yo.run_import(SOURCE, "SK_WreckHermit", o), "SK_WreckHermit")
    check(oo.healed_shape(mesh), "シェイプキー Healed が入らない")
    return mesh


def heal(name, s):
    """Healed の動きを Recover だけに持たせ、ほかの動きに入っている 0 は外す。正気のまま立つ姿 StandHealed も作る"""
    lib, kind = u.AnimationLibrary, u.RawCurveTrackTypes.RCT_FLOAT
    if lib.does_curve_exist(s, "Healed", kind):
        lib.remove_curve(s, "Healed")
    keys = {"Recover": [(k["frame"]/30., float(k["value"])) for k in ANIM["Recover"]["healed"]], "StandHealed": [(0., 1.)]}.get(name)
    if keys:
        if name == "Recover":                                    # なめらかに始まり、なめらかに終わる
            (a, _), (b, _) = keys
            keys = [(0., 0.)] + [(a+(b-a)*i/12, (i/12)**2*(3-2*i/12)) for i in range(13)] + [(s.get_play_length(), 1.)]
        lib.add_curve(s, "Healed", kind, False)
        lib.add_float_curve_keys(s, "Healed", [k for k, _ in keys], [v for _, v in keys])
    yo.save(s)


def main():
    with home():
        mesh = model()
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
        names = im.motions(rig, SOURCE, "WreckHermit")
        wrong = [f"{n} FBX={names.get(n)} JSON={e['frames']}" for n, e in ANIM.items() if n not in names or abs(names[n]-e["frames"]) > 1.01]
        check(not wrong, f"動きの名前か長さが合わない {wrong}")
        if yo.existing("AS_WreckHermit_StandHealed"):
            yo.assets.delete_asset(ROOT + "/AS_WreckHermit_StandHealed")
        check(yo.assets.duplicate_asset(ROOT + "/AS_WreckHermit_Stand", ROOT + "/AS_WreckHermit_StandHealed"), "StandHealed")
        for n in [*names, "StandHealed"]:
            heal(n, yo.existing("AS_WreckHermit_" + n))
        # 左右の向き。左のはさみは UE の -Y、右のはさみ（錨）は +Y にある
        p = u.AnimPoseExtensions.get_anim_pose_at_time(yo.existing("AS_WreckHermit_Stand"), 0., u.AnimPoseEvaluationOptions())
        at = {b: u.AnimPoseExtensions.get_bone_pose(p, b, u.AnimPoseSpaces.WORLD).translation for b in ("claw_l", "claw_r", "head")}
        check(at["head"].x > 200 and at["claw_l"].y < -200 and at["claw_r"].y > 180, f"左右の向きが違う {at}")
        b = mesh.get_bounds()
        u.log(f"size_cm={b.box_extent*2.} at={b.origin}")
    u.log("HORO_HERMIT_OK")


if __name__ == "__main__":
    main()
