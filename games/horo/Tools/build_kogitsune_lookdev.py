"""子狐の質感を見る場所を作り直す。build_kogitsune_fx.py のあとに動かす（rebuild_kogitsune.py が順に動かす）。時間はコマ（30fps）。

  L_Kogitsune_LookDev       明るい港の昼を思わせる光
  L_Kogitsune_LookDev_Dim   設定画に近い、暗めの光
    どちらも、設定画と同じ斜め前、ユウの目の高さ、しゃべる顔、尾の順に映して止まる
  L_Kogitsune_WindSickle    風の刃が1つ飛ぶ見本

設定画の向きと、しゃべる顔の姿は、Stand の骨を曲げて作る（AS_Kogitsune_Look…。見比べるためだけのもの）。
"""
import math
import sys
from types import SimpleNamespace
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_kogitsune as ko
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look

props, check = yo.props, yo.check
HOLD = 30
# 名前、動き、向き（0=正面、90=左の真横）、上下の角度、画面の高さに入る cm、見る点（前が +Y）、距離
SHOTS = [("ref", "LookRef", 56, 5, 112, (0, -8, 46), 520), ("yuu", "Stand", 32, 35, 64, (4, 13, 54), 130), ("talk", "LookTalk", 20, 3, 46, (3, 24, 60), 200), ("tail", "Stand", 104, 4, 62, (0, -42, 38), 230)]
NOON = dict(Horizon=(.60, .72, .80), Zenith=(.17, .36, .62), Ridge=(.20, .32, .42), Dark=(.145, .135, .118), Light=(.34, .315, .27), sun=((0, -46, -116), (1., .95, .86), 3.25), fill=((0, -15, 60), (.80, .88, 1.), .5), sky=.72)
DIM = dict(Horizon=(.040, .048, .074), Zenith=(.016, .019, .033), Ridge=(.030, .036, .056), Dark=(.018, .020, .027), Light=(.050, .054, .066), sun=((0, -44, -122), (1., .94, .86), 3.0), fill=((0, -18, 60), (.55, .70, 1.), .9), sky=5.)


# ---------------------------------------------------------------- 姿。q = (x, y, z, w)
def mul(a, b):
    (x, y, z, w), (X, Y, Z, W) = a, b
    return (w*X+x*W+y*Z-z*Y, w*Y-x*Z+y*W+z*X, w*Z+x*Y-y*X+z*W, w*W-x*X-y*Y-z*Z)


inv = lambda q: (-q[0], -q[1], -q[2], q[3])
turn = lambda q, v: mul(mul(q, (*v, 0.)), inv(q))[:3]


def rot(axis, deg):
    """build_kogitsune.py の向き（前, 左, 上）での回転を、UE の向き（左, 前, 上）へ写す"""
    n = math.sqrt(sum(x*x for x in axis))
    s, c = math.sin(math.radians(-deg)/2), math.cos(math.radians(-deg)/2)
    return (axis[1]/n*s, axis[0]/n*s, axis[2]/n*s, c)


RD = lambda x=0, y=0, z=0: mul(mul(rot((0, 0, 1), z), rot((0, 1, 0), y)), rot((1, 0, 0), x))
EAR = lambda m, back, out, twist: mul(RD(-out*m, -back), rot((-.10, .30*m, .95), twist*m))
# 骨の、親に対する回転と、ずらす量（前, 左, 上）。build_kogitsune.py の TestRef と TestTalk と同じ
POSES = {
    "LookRef": ({"neck_01": RD(0, -3, 24), "neck_02": RD(0, 2, 26), "head": RD(-4, 6, 36), "jaw": RD(0, 11), "ear_r_01": EAR(-1, 0, 0, 0), "ear_l_01": EAR(1, 6, 34, -10)}, {}),
    "LookTalk": ({"neck_01": RD(0, -4, 6), "neck_02": RD(0, 0, 6), "head": RD(-6, -3, 8), "jaw": RD(0, 24), "tongue": RD(0, -6), "ear_l_01": EAR(1, -4, -4, 0), "ear_r_01": EAR(-1, 4, 10, 40)},
                 {"brow_l": (0, 0, .7), "brow_r": (0, 0, .7), "lip_l": (-.2, .2, .35), "lip_r": (-.2, -.2, .35)}),
}


def pose(name):
    rel, shift = POSES[name]
    path = f"{yo.ROOT}/AS_Kogitsune_{name}"
    if yo.assets.does_asset_exist(path):
        check(yo.assets.delete_asset(path), path)
    a = check(yo.assets.duplicate_asset(yo.ROOT + "/AS_Kogitsune_Stand", path), path)
    X, W = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
    now = X.get_anim_pose_at_time(a, 0., u.AnimPoseEvaluationOptions())
    tup = lambda t: (t.translation.to_tuple(), (t.rotation.x, t.rotation.y, t.rotation.z, t.rotation.w))
    sub, add = (lambda p, q: tuple(x-y for x, y in zip(p, q))), (lambda p, q: tuple(x+y for x, y in zip(p, q)))
    done, keys = {}, a.get_editor_property("number_of_sampled_keys")
    control = a.controller
    control.open_bracket(name)
    for bone in [str(b) for b in X.get_bone_names(now)]:
        (l0, r0), (l1, r1) = tup(X.get_ref_bone_pose(now, bone, W)), tup(X.get_bone_pose(now, bone, W))
        d1 = mul(r1, inv(r0))                                     # 止まった骨組みからの回転
        up = [str(b) for b in u.AnimationLibrary.find_bone_path_to_root(a, bone)]
        up = next((b for b in up if b != bone and b in done), None)
        if up is None:
            done[bone] = (l0, l1, d1, l1, d1, r1)
            continue
        pl0, pl1, pd1, pl, pd, pr = done[up]
        r = rel.get(bone, mul(inv(pd1), d1))
        off = add(sub(l0, pl0), (shift[bone][1], shift[bone][0], shift[bone][2])) if bone in shift else turn(inv(pd1), sub(l1, pl1))
        d, loc = mul(pd, r), add(pl, turn(pd, off))
        q = mul(d, r0)
        done[bone] = (l0, l1, d1, loc, d, q)
        check(control.set_bone_track_keys(bone, [u.Vector(*turn(inv(pr), sub(loc, pl)))]*keys, [u.Quat(*mul(inv(pr), q))]*keys, [u.Vector(1, 1, 1)]*keys), bone)
    control.close_bracket()
    yo.save(a)
    return a


def stage(name, end, air, tag, shadow_cm=900., pre="Fox"):
    """地面、空、光だけの場所を作り直す。空と地面は大猪の材質を借り、色だけ変える"""
    level = f"{yo.ROOT}/L_{name}"
    levels, actors = u.get_editor_subsystem(u.LevelEditorSubsystem), u.get_editor_subsystem(u.EditorActorSubsystem)
    u.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    if yo.assets.does_asset_exist(level):
        check(levels.load_level(level), level)
        actors.destroy_actors([a for a in actors.get_all_level_actors() if not isinstance(a, u.WorldSettings) and type(a) is not u.Brush])
    else:
        check(levels.new_level(level), level)
    u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world().get_world_settings().set_editor_property("default_game_mode", u.GameModeBase)
    ak.IDLE, ak.LAST, ak.END, ak.SEQ = 0, end, end, f"LS_{name}"
    seq = look.Seq()

    def spawn(kind, label, at=(0, 0, 0), rot=(0, 0, 0)):
        a = actors.spawn_actor_from_class(kind, u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
        a.set_actor_label(label)
        return a

    def shape(label, mesh, mat, scale=(1, 1, 1), shadow=False):
        a = spawn(u.StaticMeshActor, label)
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(mesh)
        c.set_material(0, mat)
        c.set_cast_shadow(shadow)
        a.set_actor_scale3d(u.Vector(*scale))
        return a

    load = lambda p: check(u.load_asset(p), p)
    part = lambda *k: {x: air[x] for x in k}
    shape("Backdrop", load("/Engine/BasicShapes/Sphere"), look.instance(f"MI_{pre}Sky" + tag, load(oo.ROOT + "/M_BoarSky"), part("Horizon", "Zenith", "Ridge")), (700, 700, 700))
    ground = shape("Ground", load("/Engine/BasicShapes/Plane"), look.instance(f"MI_{pre}Ground" + tag, load(oo.ROOT + "/M_BoarGround"), part("Horizon", "Ridge", "Dark", "Light")), (700, 700, 1))
    lights = {}
    for label, (turned, color, power), shadow in (("Sun", air["sun"], True), ("Fill", air["fill"], False)):
        c = spawn(u.DirectionalLight, label, (0, 0, 900), turned).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, cast_shadows=shadow, light_source_angle=2., dynamic_shadow_distance_movable_light=shadow_cm)
        c.set_light_color(u.LinearColor(*color, 1.))
        c.set_intensity(power)
        lights[label] = c
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    lights["Sky"] = s
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=20000., cubemap_resolution=128, lower_hemisphere_is_black=False, intensity=air["sky"])
    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0., auto_exposure_apply_physical_camera_exposure=False, bloom_intensity=.25, bloom_threshold=-1.,
                         vignette_intensity=.3, motion_blur_amount=0., ambient_occlusion_intensity=.9, ambient_occlusion_radius=18., reflection_method=u.ReflectionMethod.NONE).items():
        st.set_editor_property("override_" + key, True)
        st.set_editor_property(key, val)
    pp.set_editor_property("settings", st)
    spawn(u.PlayerStart, "Start", (0, 0, -4000))
    cuts = seq.s.add_track(u.MovieSceneCameraCutTrack)

    def camera(label, a, b, az, el, high, to, far):
        az, el = math.radians(az), math.radians(el)
        d = (math.sin(az)*math.cos(el), math.cos(az)*math.cos(el), math.sin(el))
        r = u.MathLibrary.make_rot_from_x(u.Vector(*[-x for x in d]))
        cam = spawn(u.CameraActor, "Cam_" + label, [p+x*far for p, x in zip(to, d)], (0, r.pitch, r.yaw))
        props(cam.camera_component, constrain_aspect_ratio=False, field_of_view=math.degrees(2*math.atan(high*16/9/2/far)))
        sec = cuts.add_section()
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_camera_binding_id(seq.s.get_binding_id(seq.bind(cam)))

    def fox(label, motion, hidden=()):
        """motion の姿の子狐。hidden = [(コマ, 隠すか)]"""
        a = spawn(u.SkeletalMeshActor, label)
        body = a.skeletal_mesh_component
        body.set_skeletal_mesh_asset(yo.existing("SK_Kogitsune"))
        props(body, bounds_scale=1.5, animation_mode=u.AnimationMode.ANIMATION_SINGLE_NODE, animation_data=props(u.SingleAnimationPlayData(), anim_to_play=check(yo.existing("AS_Kogitsune_" + motion), motion)))
        return a

    def finish():
        player = spawn(u.LevelSequenceActor, "Sequence")
        player.set_sequence(seq.s)
        player.set_editor_property("playback_settings", props(player.get_editor_property("playback_settings"), auto_play=True, pause_at_end=True))
        seq.s.find_or_add_meta_data_by_class(u.MovieSceneMetaData).set_author("")     # PC のユーザー名を残さない
        yo.save(seq.s)
        check(levels.save_current_level(), level)

    return SimpleNamespace(seq=seq, spawn=spawn, shape=shape, camera=camera, fox=fox, finish=finish, lights=lights, ground=ground)


def stills(name, air, tag):
    s = stage(name, HOLD*len(SHOTS), air, tag)
    still = lambda at: lambda f: (at(f), u.Rotator())
    for motion in dict.fromkeys(x[1] for x in SHOTS):
        on = [i for i, x in enumerate(SHOTS) if x[1] == motion]
        # 出番でない姿は、地面の下に置く
        s.seq.move(s.fox("Fox" + motion, motion), [f for i in range(len(SHOTS)) for f in (i*HOLD, (i+1)*HOLD-.5)], still(lambda f, on=on: (0, 0, 0) if min(int(f//HOLD), len(SHOTS)-1) in on else (0, 0, -3000)))
    for i, (label, _, *view) in enumerate(SHOTS):
        s.camera(label, i*HOLD, (i+1)*HOLD, *view)
    s.finish()


def sickle():
    """子狐の前から刃が飛び、羽が数枚舞う"""
    end, a, b = 75, 15, 33
    s = stage("Kogitsune_WindSickle", end, NOON, "", 1400.)
    s.fox("Fox", "Stand")
    blade = s.shape("Sickle", yo.existing("SM_WindSickle"), yo.existing("M_WindSickle"))
    k = lambda f: min(max((f-a)/(b-a), 0.), 1.)
    place = lambda f: ((-4., 62.+k(f)*330., 44.+k(f)*8.), u.Rotator(roll=-34., pitch=2., yaw=90.))
    grow = lambda f: .45+.75*min(1., k(f)*2.2)
    s.seq.move(blade, ak.steps(0, end), place, lambda f: (grow(f),)*3)
    s.seq.material(blade.static_mesh_component, {"Show": [(0, 0.), (a-.5, 0.), (a+2, 1.), (b-5, 1.), (b, 0.), (end, 0.)]})
    # 0 コマ目の1つは地面の下。初めて描く羽は、材質の用意ができるまで灰色に見えるので、先に済ませる
    for i, (f, y, z) in enumerate(((0, 120, -300), (a+1, 70, 46), (a+7, 170, 46))):
        n = s.spawn(u.NiagaraActor, f"Feathers{i}", (0, y, z), (0, 8, 90))
        n.niagara_component.set_asset(check(yo.existing("NS_FoxFeathers"), "NS_FoxFeathers"))
        n.niagara_component.set_auto_activate(False)
        s.seq.fire(n, f, end)
    s.camera("side", 0, end, 58, 12, 176, (0, 165, 48), 620)
    s.finish()


def main():
    with ko.home():
        for name in POSES:
            pose(name)
        stills("Kogitsune_LookDev", NOON, "")
        stills("Kogitsune_LookDev_Dim", DIM, "_Dim")
        sickle()
    u.log("HORO_KOGITSUNE_LOOKDEV_OK")


if __name__ == "__main__":
    main()
