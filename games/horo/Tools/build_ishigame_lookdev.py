"""石亀の質感を見る場所 L_Ishigame_LookDev を作り直す。import_ishigame.py のあとに動かす（rebuild_ishigame.py が順に動かす）。

止まった立ち姿を、設定画と同じ斜め前、ユウの目の高さ、顔、苔と双葉の順に映して止まる。時間はコマ（30fps）。空と地面は大猪の曇り空を借りる。
"""
import math
import sys
from types import SimpleNamespace
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ishigame as im
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look

props, check = yo.props, yo.check
HOLD = 30
# 名前、向き（0=正面、90=左の真横）、上下の角度、画面の高さに入る cm、見る点（前が +Y）、距離
SHOTS = [("ref", -36, 9, 90, (0, 2, 31), 330), ("yuu", -14, 33, 69, (0, 26, 26), 150), ("face", -27, 8, 31, (-1, 42, 28), 150), ("moss", -28, 34, 36, (5, 8, 46), 150)]
SUN, FILL = ((0, -47, -30), (1., .945, .84), 4.7), ((0, -20, 150), (.72, .82, 1.), .8)


def stage(name, end, sun=SUN, fill=FILL, shadow_cm=900., blur=0.):
    """地面、空、光だけの場所を作り直す。見せ場面 build_ishigame_scene.py も、ここを使う"""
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

    # 地面は大猪の材質を借り、亀が埋もれないよう、暗く冷たい色にする
    air = look.LIGHTS[""]
    look.instance("MI_TurtleGround", check(u.load_asset(oo.ROOT + "/M_BoarGround"), "M_BoarGround"), dict(Horizon=air["Horizon"], Ridge=air["Ridge"], Dark=(.020, .021, .022), Light=(.075, .077, .079)))
    for label, mesh, mat, scale in (("Backdrop", "Sphere", oo.ROOT + "/MI_BoarSky", (700, 700, 700)), ("Ground", "Plane", im.ROOT + "/MI_TurtleGround", (700, 700, 1))):
        a = spawn(u.StaticMeshActor, label)
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(u.load_asset("/Engine/BasicShapes/" + mesh))
        c.set_material(0, check(u.load_asset(mat), mat))
        c.set_cast_shadow(False)
        a.set_actor_scale3d(u.Vector(*scale))
    for label, (rot, color, power), shadow in (("Sun", sun, True), ("Fill", fill, False)):
        c = spawn(u.DirectionalLight, label, (0, 0, 900), rot).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, cast_shadows=shadow, light_source_angle=2., dynamic_shadow_distance_movable_light=shadow_cm)
        c.set_light_color(u.LinearColor(*color, 1.))
        c.set_intensity(power)
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=20000., cubemap_resolution=128, lower_hemisphere_is_black=False, intensity=.85)
    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0., auto_exposure_apply_physical_camera_exposure=False, bloom_intensity=.3, bloom_threshold=-1.,
                         vignette_intensity=.3, motion_blur_amount=blur, motion_blur_max=3., ambient_occlusion_intensity=.9, ambient_occlusion_radius=30., reflection_method=u.ReflectionMethod.NONE).items():
        st.set_editor_property("override_" + key, True)
        st.set_editor_property(key, val)
    pp.set_editor_property("settings", st)
    spawn(u.PlayerStart, "Start", (0, 0, -4000))

    def finish():
        player = spawn(u.LevelSequenceActor, "Sequence")
        player.set_sequence(seq.s)
        player.set_editor_property("playback_settings", props(player.get_editor_property("playback_settings"), auto_play=True, pause_at_end=True))
        seq.s.find_or_add_meta_data_by_class(u.MovieSceneMetaData).set_author("")     # PC のユーザー名を残さない
        yo.save(seq.s)
        check(levels.save_current_level(), level)

    return SimpleNamespace(seq=seq, spawn=spawn, finish=finish)


def main():
    with im.home():
        s = stage("Ishigame_LookDev", HOLD*len(SHOTS))
        seq, spawn = s.seq, s.spawn
        body = spawn(u.SkeletalMeshActor, "Ishigame").skeletal_mesh_component
        body.set_skeletal_mesh_asset(yo.existing("SK_Ishigame"))
        props(body, bounds_scale=1.5, animation_mode=u.AnimationMode.ANIMATION_SINGLE_NODE, animation_data=props(u.SingleAnimationPlayData(), anim_to_play=yo.existing("AS_Ishigame_Stand")))

        cuts = seq.s.add_track(u.MovieSceneCameraCutTrack)
        for i, (label, az, el, high, to, far) in enumerate(SHOTS):
            az, el = math.radians(az), math.radians(el)
            d = (math.sin(az)*math.cos(el), math.cos(az)*math.cos(el), math.sin(el))
            r = u.MathLibrary.make_rot_from_x(u.Vector(*[-x for x in d]))
            cam = spawn(u.CameraActor, "Cam_" + label, [p+x*far for p, x in zip(to, d)], (0, r.pitch, r.yaw))
            props(cam.camera_component, constrain_aspect_ratio=False, field_of_view=math.degrees(2*math.atan(high*16/9/2/far)))
            sec = cuts.add_section()
            sec.set_range(ak.fr(i*HOLD).value, ak.fr((i+1)*HOLD).value)
            sec.set_camera_binding_id(seq.s.get_binding_id(seq.bind(cam)))
        s.finish()
    u.log("HORO_ISHIGAME_LOOKDEV_OK")


if __name__ == "__main__":
    main()
