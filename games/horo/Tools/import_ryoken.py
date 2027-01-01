"""灰の猟犬の取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。

モデルか動きが変わったら、これの代わりに rebuild_ryoken.py を動かす。先に翼龍と大猪のアセットが要る（雲の模様、灰 MF_UroAsh、穴 MF_UroHole、岩と灰の模様を借りる）。
動きと長さが anim_ryoken_events.json と合わないときは、止まる。
材質のつまみ:
  Crumble  Crumble の動きの何コマ目か。0 より小さい間は崩れない。体が anim_ryoken_events.json の order の順に白い灰になって消える
  Weak     1 で、右の前足の割れ目が淡い灰白に光る（弱点）。ふだんは 0
"""
import json
import re
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
from glow_ryoken import GLOW

ROOT, SHARED = "/Game/Horo/Ryoken", "/Game/Horo/Yokuryu"
SOURCE = yo.PROJECT / "SourceArt/ryoken/ryoken.fbx"
EVENTS = json.loads((yo.PROJECT / "SourceArt/ryoken/anim_ryoken_events.json").read_text(encoding="utf-8"))
props, check = yo.props, yo.check
ORDER = {e["part"]: float(e["frame"]) for e in EVENTS["Crumble"]["order"]}
# 顔の穴。骨で動く前の位置（UE の向き、cm。体は +Y を向き、左が +X）
HOLE, AXIS = (0., 94.6, 67.8), (0., .9336, -.3583)

GONE = """
// 骨で動く前の位置から、体のどの部分かを決める。時刻は events.json の order
float n = Texture2DSampleLevel(Cloud, CloudSampler, Pos.xz*.021 + Pos.y*.017, 0).a*.65 + Texture2DSampleLevel(Cloud, CloudSampler, Pos.yz*.075 + Pos.x*.06, 0).a*.35;
float x = abs(Pos.x), y = Pos.y + (n-.5)*34., z = Pos.z, s = Chest, low = 0.;      // 境目が、まっすぐな切り口にならないよう揺らす
if (y < -56. && x < 6. || y < -72.) s = Tail;
else if (y < -14. && x > 5. && z < 78.) { s = Pos.x < 0. ? HindR : HindL; low = z/78.; }
else if (y < 2.) s = Pelvis;
else if (y > 46. && z > 42.) s = Head;
else if (y > 8. && x > 5. && z < 66.) { s = Pos.x < 0. ? ForeR : ForeL; low = z/66.; }
return (Crumble - s - low*7. - saturate((n-.25)*2.)*13.)/5.;      // 0 で白くなり始め、1 で消える
"""
STONE = dict(Tiling=1.5, Contrast=.34, Dark=(.082, .079, .073), Light=(.225, .217, .201), Rust=(1., .97, .92), Dust=(.245, .237, .220), DustAmount=.40,
             Chip=(.300, .290, .268), Veins=.22, EdgeChip=.45, Relief=1.1)


@contextmanager
def home():
    """翼龍の道具の行き先を、猟犬のフォルダーに変える"""
    yo.ROOT = ROOT
    try:
        yield
    finally:
        yo.ROOT = SHARED


def boar(name):
    return check(u.load_asset(f"{oo.ROOT}/{name}"), name)


def gone(g):
    times = dict(ForeR=ORDER["foreleg_r"], ForeL=ORDER["foreleg_l"], Chest=ORDER["chest"], HindR=ORDER["hind_r"], HindL=ORDER["hind_l"], Pelvis=ORDER["pelvis"], Head=ORDER["head"], Tail=ORDER["tail"])
    k = g.custom(GONE, 1, Pos=yo.ref_position(g), Cloud=g.node("TextureObject", texture=u.load_asset(SHARED + "/T_YokuryuFlame")), Crumble=-1., **times)
    g.out(g.custom("return K < 1. ? 1. : 0.;", 1, K=k), "OPACITY_MASK")
    return k


def graph(name):
    return yo.Graph(name, shading_model=u.MaterialShadingModel.MSM_DEFAULT_LIT, blend_mode=u.BlendMode.BLEND_MASKED, opacity_mask_clip_value=.5)


def ash():
    g = graph("M_Hound_Ash")
    col = yo.vertex(g)
    body = oo.rock(g, STONE, col, yo.ref_position(g), g.node("VertexNormalWS"))
    k = gone(g)
    a = oo.use(g, boar("MF_UroAsh"), BaseColor=body, Normal=(body, "Normal"), Amount=g.custom("return max(Col.g, saturate(K*1.4+1.4));", 1, Col=col, K=k), UV=g.node("TextureCoordinate"))
    g.out(g.custom("return C*lerp(1., AshTone, M)*Leg;", 3, C=(a, "BaseColor"), M=(a, "Mask"), AshTone=.80, Leg=g.custom("return 1. - .42*Weak*smoothstep(-3., -7., Pos.x)*smoothstep(2., 10., Pos.y)*smoothstep(64., 50., Pos.y)*smoothstep(98., 74., Pos.z);", 1, Pos=yo.ref_position(g), Weak=0.)), "BASE_COLOR")      # 小さな体では、灰の白が強く出すぎる。Leg は、割れ目が光る間だけ前足の石を少し暗くして、光を引き立てる
    g.out((a, "Normal"), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    g.out((body, "Shade"), "AMBIENT_OCCLUSION")
    return g.done()


def crack():
    """つやのない黒。弱点の右の前足だけ、Weak で、割れ目の奥から淡い光がにじむ。縁は黒いまま残る"""
    g = graph("M_Hound_Crack")
    gone(g)
    g.out(g.param("Black", (.0012, .0012, .0012)), "BASE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    table = ", ".join("float4(%s, %s, %s, %s)" % p for p in GLOW)
    g.out(g.custom("static const float4 G[%d] = {%s};" % (len(GLOW), table) + """
if (Weak < .001 || Pos.x > -4. || Pos.y < 4. || Pos.z > 96.) return 0.;
float h = 0.;                                            // 縁で 0、割れ目の中心で 1
for (int i = 0; i < %d; i++) { float3 d = Pos - G[i].xyz; h += exp(-dot(d, d)/(G[i].w*G[i].w)*2.6); }
h = saturate(h*.62);
float2 q = Pos.yz - View.xy*.8;                          // 奥にある光に見えるよう、見る向きで少しずらす
float n = Texture2DSampleLevel(Cloud, CloudSampler, q*.028 + float2(.012, -.018)*Time, 2).a*.7 + Texture2DSampleLevel(Cloud, CloudSampler, q*.075 + float2(-.016, .022)*Time, 2).a*.3;
float core = smoothstep(.06, .95, h);
float beat = .78 + .22*sin(Time*2.1 + Pos.z*.05);
return Pale*Weak*beat*pow(core, 1.5)*lerp(.28, 1.5, smoothstep(.25, .68, n));""" % len(GLOW), 3, Pos=yo.ref_position(g), View=g.node("CameraVectorWS"), Time=g.node("Time"), Cloud=g.node("TextureObject", texture=u.load_asset(SHARED + "/T_YokuryuFlame")),
                 Weak=0., Pale=(1.02, 1.07, 1.04)), "EMISSIVE_COLOR")
    return g.done()


def hole():
    """光を返さない黒。MF_UroHole の Near で、顔の穴の中だけを真っ黒にする"""
    g = graph("M_Hound_Hole")
    gone(g)
    h = oo.use(g, boar("MF_UroHole"), PreSkinnedPosition=g.node("PreSkinnedPosition"), NormalWS=g.node("VertexNormalWS"), IsCap=g.custom("return step(R, .001);", 1, R=(g.node("VertexColor"), "R")))
    g.out((h, "Offset"), "WORLD_POSITION_OFFSET")
    g.out(g.custom("return lerp(.0012, 0., Near).xxx;", 3, Near=(h, "Near")), "BASE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done()


def instance(name, parent, knobs):
    mi = yo.existing(name) or yo.tools.create_asset(name, ROOT, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
    yo.edit.set_material_instance_parent(mi, parent)
    yo.edit.clear_all_material_instance_parameters(mi)
    for k, v in knobs.items():
        if isinstance(v, tuple):
            yo.edit.set_material_instance_vector_parameter_value(mi, k, u.LinearColor(*v, 1.))
        else:
            yo.edit.set_material_instance_scalar_parameter_value(mi, k, v)
    yo.edit.update_material_instance(mi)
    yo.save(mi)
    return mi


def chip(name="M_Hound_AshChip", pile=False):
    """飛び散る灰のかたまり。pile なら崩れた後の山で、ふちが粉になって地面に消える"""
    g = yo.Graph(name, shading_model=u.MaterialShadingModel.MSM_DEFAULT_LIT, blend_mode=u.BlendMode.BLEND_MASKED if pile else u.BlendMode.BLEND_OPAQUE)
    if pile:
        g.out(g.custom("""
float r = length(UV)*1.2, n = Texture2DSample(Cloud, CloudSampler, UV*1.9).a*.5 + Texture2DSample(Cloud, CloudSampler, UV*7.3).a*.5;
return step(n*.75 + .12, (1.02-r)*2.6);""", 1, UV=g.node("TextureCoordinate"), Cloud=g.node("TextureObject", texture=u.load_asset(SHARED + "/T_YokuryuFlame"))), "OPACITY_MASK")
    a = oo.use(g, boar("MF_UroAsh"), BaseColor=g.param("Under", (.12, .115, .105)), Normal=g.custom("return float3(0, 0, 1);", 3), Amount=g.param("Amount", .93), UV=g.node("TextureCoordinate"))
    g.out(g.custom("return C*Tone;", 3, C=(a, "BaseColor"), Tone=.56), "BASE_COLOR")
    g.out((a, "Normal"), "NORMAL")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return g.done("NIAGARA_MESH_PARTICLES", skeletal=False)


def materials():
    chip()
    chip("M_Hound_AshPile", True)
    return {"M_Hound_Ash": ash(), "M_Hound_Crack": crack(), "M_Hound_Hole": instance("MI_Hound_Hole", hole(), dict(Centre=HOLE, Axis=AXIS, Radius=10., Lift=0.))}


def motions(rig):
    """FBX に入っている動きを全部取り込み、AS_Ryoken_動きの名前 にそろえる。{名前: 長さ（コマ）} を返す。動きが増えても、ここは直さなくてよい"""
    def sequences():
        found = [yo.assets.load_asset(p) for p in yo.assets.list_assets(ROOT, recursive=False, include_folder=False) if re.search(r"/(AS_)?Ryoken", p)]
        return [a for a in found if isinstance(a, u.AnimSequence)]
    for path in [s.get_path_name() for s in sequences()]:
        check(yo.assets.delete_asset(path), path)
    kind = u.FBXImportType.FBXIT_ANIMATION
    o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=u.FBXImportType.FBXIT_SKELETAL_MESH,
              import_mesh=False, import_as_skeletal=True, import_animations=True, import_materials=False, import_textures=False, skeleton=rig)
    props(o.get_editor_property("anim_sequence_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False,
          import_meshes_in_bone_hierarchy=True, use_default_sample_rate=True, preserve_local_transform=True, import_bone_tracks=True,
          animation_length=u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    yo.run_import(SOURCE, "Ryoken", o)
    names = {}
    for s in sequences():
        name = re.split(r"[_|]", s.get_name())[-1]
        check(name not in names, f"同じ名前の動き {name}")
        yo.assets.rename_asset(s.get_path_name(), f"{ROOT}/AS_Ryoken_{name}")
        s = check(yo.existing("AS_Ryoken_" + name), name)
        names[name] = s.get_play_length()*30.
        yo.save(s)
        u.log(f"HORO_MOTION {name} {names[name]:.1f}")
    return names


def verify(names):
    """FBX の動きと JSON が合っているか"""
    anim = {k: v for k, v in EVENTS.items() if isinstance(v, dict) and "frames" in v}
    check(set(names) == set(anim), f"FBX と JSON の動きが合わない。FBX だけ {sorted(set(names)-set(anim))} JSON だけ {sorted(set(anim)-set(names))}")
    wrong = [f"{n} FBX={names[n]:.1f} JSON={e['frames']}" for n, e in anim.items() if abs(names[n]-e["frames"]) > 1.01]
    check(not wrong, f"動きの長さが合わない {wrong}")


def main():
    with home():
        mesh = yo.import_mesh(SOURCE, "SK_Ryoken")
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
        verify(motions(rig))
        b = mesh.get_bounds()
        u.log(f"size_cm={b.box_extent*2.} at={b.origin}")
        # 穴の骨の大きさの動きが残っているか
        pose = lambda f: u.AnimPoseExtensions.get_anim_pose_at_time(yo.existing("AS_Ryoken_AshSpit"), f/30., u.AnimPoseEvaluationOptions())
        u.log("HORO_HOLE_SCALE " + " ".join(f"{f}:{u.AnimPoseExtensions.get_bone_pose(pose(f), 'hole', u.AnimPoseSpaces.LOCAL).scale3d.x:.2f}" for f in range(0, 60, 6)))
    u.log("HORO_RYOKEN_OK")


if __name__ == "__main__":
    main()
