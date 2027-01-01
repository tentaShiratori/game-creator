"""大猪を見比べる場所を作る。L_Ooinoshishi_LookDev（岩山の昼の曇り空）と L_Ooinoshishi_LookDev_Dusk（夕方）。

build_ooinoshishi_fx.py のあとに動かす。エディターの起動に -EnablePlugins=SequencerScripting が要る（作るときだけ）。
開くと、設定画と同じ向き、真横、顔、Corruption の4段階（1、0.67、0.33、0）を順に映して止まる。時間はコマ（30fps）。
"""
import math
import sys
from types import SimpleNamespace
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import build_ooinoshishi_fx as fx
import build_akatsuki_scene as ak

props, check = yo.props, yo.check
NAME = "Ooinoshishi_LookDev"
STAGES = (1., .67, .33, 0.)
# 名前、長さ（コマ）、向き（0=正面、90=左の真横）、上下の角度、画面の高さに入る cm、見る点、距離。向きと大きさは Blender の見本と同じ
REF = (55, 2, 487, (85, 0, 168), 950)
SHOTS = [("ref", 150, *REF), ("side", 60, 90, 3, 480, (80, 0, 168), 1300), ("face", 60, 68, 4, 188, (225, 0, 185), 950)]
SHOTS += [(f"c{round(c*100)}", 60, 57, 3, 300, (95, -20, 165), 950) for c in STAGES]
END = sum(s[1] for s in SHOTS)
LIGHTS = {
    "": dict(Zenith=(.34, .37, .42), Horizon=(.50, .515, .53), Ridge=(.200, .212, .230), sun=((0, -52, 165), (1., .965, .90), 3.3), fill=((0, -18, 20), (.72, .82, 1.), .50), sky=1.35, angle=6.,
             Dark=(.060, .053, .045), Light=(.205, .182, .150)),
    "_Dusk": dict(Zenith=(.060, .065, .135), Horizon=(.52, .225, .120), Ridge=(.085, .052, .068), sun=((0, -15, 178), (1., .54, .26), 4.2), fill=((0, -35, 10), (.56, .58, .95), 1.0), sky=2.3, angle=1.,
                  Dark=(.060, .053, .045), Light=(.205, .182, .150)),
}


class Seq(ak.Seq):
    def section(self, owner, kind, a=0, b=None):
        return super().section(owner, kind, a, ak.END if b is None else b)      # 長さを、この場面に合わせる


def backdrop(tag, look):
    cloud = lambda g: g.node("TextureObject", texture=u.load_asset(oo.SHARED + "/T_YokuryuFlame"))
    g = yo.Graph("M_BoarSky", shading_model=u.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    g.out(g.custom("""
float3 d = normalize(P - float3(0, 0, 120.)); float a = atan2(d.y, d.x)/6.2832;
float2 q = d.xy/(abs(d.z)+.35);
float n = Texture2DSampleLevel(Tex, TexSampler, q*.10, 0).a*.6 + Texture2DSampleLevel(Tex, TexSampler, q*.27+.3, 0).a*.4;
float3 c = lerp(Horizon, Zenith, smoothstep(.0, .55, d.z))*lerp(.86, 1.14, n);
// 重なった岩山の影。遠い山ほど空の色に近い
for (int i = 0; i < 3; i++) {
  float2 k = float2(a*(3.+i*2.), .17+i*.31);
  float r = Texture2DSampleLevel(Tex, TexSampler, k, 0).a*.7 + Texture2DSampleLevel(Tex, TexSampler, k*3., 0).a*.22 + Texture2DSampleLevel(Tex, TexSampler, k*9., 0).a*.08;
  float top = (.30-.085*i)*r + .01;
  c = lerp(c, lerp(Horizon, Ridge, .30+.30*i)*lerp(.9, 1.06, smoothstep(0., top, d.z)), smoothstep(top+.0015, top-.0015, d.z));
}
return c;""", 3, P=g.node("WorldPosition"), Tex=cloud(g), Horizon=(.5, .5, .5), Zenith=(.4, .4, .4), Ridge=(.2, .2, .2)), "EMISSIVE_COLOR")
    sky = g.done(skeletal=False)
    g = yo.Graph("M_BoarGround", shading_model=u.MaterialShadingModel.MSM_DEFAULT_LIT)
    c = g.custom("""
float2 q = P.xy/100., k = float2(q.x*.82-q.y*.57, q.x*.57+q.y*.82);
float far = length(P-Eye);
float4 t = Texture2DSample(Rock, RockSampler, k*.42), s = Texture2DSample(Rock, RockSampler, q*1.35);
float n = Texture2DSample(Tex, TexSampler, q*.05).a, m = Texture2DSample(Tex, TexSampler, k*.21).b;
float gravel = smoothstep(.35, .62, n*.6+m*.4);
float near = smoothstep(2400., 500., far);            // 遠くは細かい模様を消して、くり返しを見せない
float tone = lerp(lerp(.27, t.b*.55, near)+lerp(.42, m, near)*.35, lerp(.4, s.b*.8, near)+.1, gravel);
Normal = normalize(float3(lerp((t.rg-.5)*1.5, (s.rg-.5)*1.3, gravel)*near, 1.));
float haze = smoothstep(1500., 14000., far);
Emit = lerp(Horizon, Ridge, .90)*.90*haze;
return lerp(Dark, Light, saturate(tone))*(1.-.5*saturate(1.-t.a*2.)*(1.-gravel))*(1.-haze);""", 3, extra=[("Normal", 3), ("Emit", 3)], P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"),
                 Tex=cloud(g), Rock=g.node("TextureObject", texture=yo.existing("T_BoarRock")), Dark=(.05, .05, .05), Light=(.2, .2, .2), Horizon=(.5, .5, .5), Ridge=(.2, .2, .2))
    g.out(c, "BASE_COLOR")
    g.out((c, "Normal"), "NORMAL")
    g.out((c, "Emit"), "EMISSIVE_COLOR")
    g.out(g.param("Roughness", 1.), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    ground = g.done(skeletal=False)
    pick = lambda *names: {n: look[n] for n in names}
    return instance("MI_BoarSky" + tag, sky, pick("Horizon", "Zenith", "Ridge")), instance("MI_BoarGround" + tag, ground, pick("Horizon", "Ridge", "Dark", "Light"))


def instance(name, parent, knobs):
    mi = yo.existing(name) or yo.tools.create_asset(name, yo.ROOT, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
    yo.edit.set_material_instance_parent(mi, parent)
    yo.edit.clear_all_material_instance_parameters(mi)
    for k, v in knobs.items():
        yo.edit.set_material_instance_vector_parameter_value(mi, k, u.LinearColor(*v, 1.))
    yo.edit.update_material_instance(mi)
    yo.save(mi)
    return mi


def mouth(rig):
    """穴の口の、骨 spine_03 から見た位置と向き。骨で動く前の姿勢から求める。ゲームで霧を付けるときも、この値を使う"""
    pose = u.AnimPoseExtensions.get_anim_pose_at_time(yo.existing("AS_Ooinoshishi_Stand"), 0., u.AnimPoseEvaluationOptions())
    bone = u.AnimPoseExtensions.get_ref_bone_pose(pose, "spine_03", u.AnimPoseSpaces.WORLD)
    at = u.Transform(location=u.Vector(*fx.MOUTH), rotation=u.MathLibrary.make_rot_from_x(u.Vector(*oo.AXIS)))
    t = u.MathLibrary.make_relative_transform(at, bone)
    u.log(f"HORO_MIST_AT spine_03 location={t.translation.to_tuple()} rotation={t.rotation.rotator().to_tuple()}")
    return t


def stage(name, look, tag, end, blur=0.):
    """地面、空、光、止まった大猪のある場所を作り直す。見せ場面 build_ooinoshishi_scene.py も、ここを使う"""
    level = f"{yo.ROOT}/L_{name}"
    levels, actors = u.get_editor_subsystem(u.LevelEditorSubsystem), u.get_editor_subsystem(u.EditorActorSubsystem)
    u.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    if yo.assets.does_asset_exist(level):
        check(levels.load_level(level), level)
        actors.destroy_actors([a for a in actors.get_all_level_actors() if not isinstance(a, u.WorldSettings) and type(a) is not u.Brush])
    else:
        check(levels.new_level(level), level)
    u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world().get_world_settings().set_editor_property("default_game_mode", u.GameModeBase)
    sky, ground = backdrop(tag, look)
    ak.IDLE, ak.LAST, ak.END, ak.SEQ = 0, end, end, f"LS_{name}"
    seq = Seq()

    def spawn(kind, name, at=(0, 0, 0), rot=(0, 0, 0)):
        a = actors.spawn_actor_from_class(kind, u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
        a.set_actor_label(name)
        return a

    def shape(name, mesh, mat, at=(0, 0, 0), scale=(1, 1, 1), shadow=True):      # mesh は、エンジンの形の名前か、メッシュ
        a = spawn(u.StaticMeshActor, name, at)
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(u.load_asset("/Engine/BasicShapes/" + mesh) if isinstance(mesh, str) else mesh)
        c.set_material(0, mat)
        c.set_cast_shadow(shadow)
        a.set_actor_scale3d(u.Vector(*scale))
        return c

    shape("Backdrop", "Sphere", sky, scale=(700, 700, 700), shadow=False).set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    shape("Ground", "Plane", ground, scale=(700, 700, 1))
    grey = instance("MI_BoarStick", u.load_asset("/Engine/BasicShapes/BasicShapeMaterial"), dict(Color=(.55, .55, .55)))
    stick = shape("Yuu120cm", "Cylinder", grey, (325, 95, 60), (.18, .18, 1.2))
    for name, (rot, color, power), shadow in (("Sun", look["sun"], True), ("Fill", look["fill"], False)):
        c = spawn(u.DirectionalLight, name, (0, 0, 900), rot).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, cast_shadows=shadow, light_source_angle=look["angle"], dynamic_shadow_distance_movable_light=2600.)
        c.set_light_color(u.LinearColor(*color, 1.))
        c.set_intensity(power)
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=20000., cubemap_resolution=128, lower_hemisphere_is_black=False, intensity=look["sky"])
    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0., auto_exposure_apply_physical_camera_exposure=False,
                         bloom_intensity=.4, bloom_threshold=-1., vignette_intensity=.3, motion_blur_amount=blur, motion_blur_max=3., ambient_occlusion_intensity=.9, ambient_occlusion_radius=90.,
                         reflection_method=u.ReflectionMethod.NONE).items():
        st.set_editor_property("override_" + key, True)
        st.set_editor_property(key, val)
    pp.set_editor_property("settings", st)
    spawn(u.PlayerStart, "Start", (0, 0, -4000))

    mesh = yo.existing("SK_Ooinoshishi")
    boar = spawn(u.SkeletalMeshActor, "Ooinoshishi")
    body = boar.skeletal_mesh_component
    body.set_skeletal_mesh_asset(mesh)
    props(body, bounds_scale=1.3, animation_mode=u.AnimationMode.ANIMATION_SINGLE_NODE,
          animation_data=props(u.SingleAnimationPlayData(), anim_to_play=yo.existing("AS_Ooinoshishi_Stand")))

    def corrupt(keys):
        for slot in range(len(mesh.get_editor_property("materials"))):
            seq.material(body, {"Corruption": keys}, slot)

    at = mouth(mesh)

    def mist(name, c=1.):
        n = spawn(u.NiagaraActor, name)
        n.niagara_component.set_asset(yo.existing(fx.NAME))
        n.niagara_component.set_variable_float("User.Corruption", c)
        n.attach_to_component(body, "spine_03", u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.SNAP_TO_TARGET, False)
        n.set_actor_relative_transform(at, False, False)
        return n

    def finish():
        player = spawn(u.LevelSequenceActor, "Sequence")
        player.set_sequence(seq.s)
        player.set_editor_property("playback_settings", props(player.get_editor_property("playback_settings"), auto_play=True, pause_at_end=True))
        seq.s.find_or_add_meta_data_by_class(u.MovieSceneMetaData).set_author("")     # PC のユーザー名を残さない
        yo.save(seq.s)
        check(levels.save_current_level(), level)

    return SimpleNamespace(**{k: v for k, v in locals().items() if k in ("seq", "spawn", "shape", "boar", "body", "stick", "corrupt", "mist", "finish", "pp")})


def build(tag, look):
    s = stage(NAME + tag, look, tag, END)
    seq, spawn = s.seq, s.spawn
    starts = [sum(s[1] for s in SHOTS[:i]) for i in range(len(SHOTS))] + [END]
    amounts = [1.]*(len(SHOTS)-len(STAGES)) + list(STAGES)
    keys = [(a+e, c) for a, b, c in zip(starts, starts[1:], amounts) for e in (0, b-a-.5)]
    s.corrupt(keys)
    track = seq.bind(s.boar).add_track(u.MovieSceneSkeletalAnimationTrack)        # 最後の段階（正気）だけ、胸がふさがった姿にする
    for name, a, b in (("Stand", 0, starts[-2]), ("StandHealed", starts[-2], END)):
        sec = track.add_section()
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
        p = sec.get_editor_property("params")
        props(p, animation=yo.existing("AS_Ooinoshishi_" + name))
        sec.set_editor_property("params", p)
    # 霧は段階ごとに1つずつ、初めから出しておき、その段階の間だけ見せる
    for c in STAGES:
        n = s.mist(f"Mist{round(c*100)}", c)
        t, sec = seq.section(seq.bind(n), u.MovieSceneVisibilityTrack)
        t.set_property_name_and_path("bHidden", "bHidden")
        sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)      # 最後の段階で止まったとき、ほかの霧を出さない
        for a, v in zip(starts, amounts):
            sec.get_all_channels()[0].add_key(ak.fr(a), v == c)

    cuts = seq.s.add_track(u.MovieSceneCameraCutTrack)
    for (name, _, az, el, high, to, far), a, b in zip(SHOTS, starts, starts[1:]):
        az, el = math.radians(az), math.radians(el)
        d = (math.cos(az)*math.cos(el), -math.sin(az)*math.cos(el), math.sin(el))
        r = u.MathLibrary.make_rot_from_x(u.Vector(*[-x for x in d]))
        cam = spawn(u.CameraActor, "Cam_" + name, [p+x*far for p, x in zip(to, d)], (0, r.pitch, r.yaw))
        props(cam.camera_component, constrain_aspect_ratio=False, field_of_view=math.degrees(2*math.atan(high*16/9/2/far)))
        sec = cuts.add_section()
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_camera_binding_id(seq.s.get_binding_id(seq.bind(cam)))
    s.finish()


def main():
    with oo.home():
        for tag, look in LIGHTS.items():
            build(tag, look)
    u.log("HORO_OOINOSHISHI_LOOKDEV_OK")


if __name__ == "__main__":
    main()
