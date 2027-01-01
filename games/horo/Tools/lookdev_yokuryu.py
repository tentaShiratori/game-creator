"""見比べる場所 /Game/Horo/Yokuryu/L_LookDev を作る。import_yokuryu.py と build_yokuryu_fx.py のあとに動かす。

設定画と同じ真横の構図。カメラ1台、夕暮れの背景、照明だけを置く。
"""
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo

LEVEL = yo.ROOT + "/L_LookDev"
AIM, YAW, PITCH, FAR = (0., -31., 201.), -25., -3., 1500.   # 設定画と同じ構図（Blender の見本の reference_pose と同じ）
props = yo.props


def turned(p):
    """カメラを正面とした位置を、舞台の位置に直す。+X が画面の奥、+Y が右。"""
    a = math.radians(YAW)
    return p[0]*math.cos(a) - p[1]*math.sin(a), p[0]*math.sin(a) + p[1]*math.cos(a), p[2]


def backdrop():
    M = u.MaterialShadingModel
    g = yo.Graph("M_LookDevSky", shading_model=M.MSM_UNLIT, two_sided=True)
    # カメラから見た高さで色を決める。設定画の藍から薄い桃色まで
    code = """
float3 d = normalize(P - float3(0, 0, 120.));
float h = d.z;
float3 c = lerp(Horizon, Middle, smoothstep(-.115, -.02, h));
c = lerp(c, Top, smoothstep(-.03, .13, h));
// 後ろ(+X)以外は、映り込みのための光の帯を足す。画面には写らない
float side = smoothstep(.1, -.35, dot(d.xy, Ahead.xy));
c += Panel*side*smoothstep(.25, .6, h)*smoothstep(.95, .75, h);
return c*Gain;"""
    g.out(g.custom(code, 3, P=g.node("WorldPosition"), Ahead=turned((1., 0., 0.)), Horizon=(.165, .100, .130), Middle=(.058, .055, .100),
                   Top=(.021, .022, .052), Panel=(.45, .55, .75), Gain=1.), "EMISSIVE_COLOR")
    sky = g.done()
    g = yo.Graph("M_LookDevFloor", shading_model=M.MSM_DEFAULT_LIT)
    g.out(g.param("BaseColor", (.03, .026, .036)), "BASE_COLOR")
    g.out(g.param("Roughness", .9), "ROUGHNESS")
    g.out(g.param("Specular", .1), "SPECULAR")
    g.out(g.param("Emissive", (.0075, .006, .010)), "EMISSIVE_COLOR")
    return sky, g.done()


def build():
    levels = u.get_editor_subsystem(u.LevelEditorSubsystem)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    if yo.assets.does_asset_exist(LEVEL):
        now = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        if now.get_path_name().split(".")[0] != LEVEL:
            levels.load_level(LEVEL)
        actors.destroy_actors([a for a in actors.get_all_level_actors() if not isinstance(a, u.WorldSettings) and type(a) is not u.Brush])
    else:
        yo.check(levels.new_level(LEVEL), LEVEL)
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    world.get_world_settings().set_editor_property("default_game_mode", u.GameModeBase)
    sky, floor = backdrop()

    def spawn(kind, name, at=(0, 0, 0), rot=(0, 0, 0)):
        a = actors.spawn_actor_from_class(kind, u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
        a.set_actor_label(name)
        return a

    def shape(name, mesh, mat, at, scale):
        a = spawn(u.StaticMeshActor, name, at)
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(yo.assets.load_asset("/Engine/BasicShapes/" + mesh))
        c.set_material(0, mat)
        a.set_actor_scale3d(u.Vector(*scale))
        return a, c

    _, c = shape("Backdrop", "Sphere", sky, (0, 0, 0), (400, 400, 400))
    c.set_cast_shadow(False)
    f, _ = shape("Floor", "Cube", floor, turned((-690, 0, -10)), (16, 60, .2))
    f.set_actor_rotation(u.Rotator(yaw=YAW), False)

    def light(kind, name, at, look, color, power, **values):
        at, look = turned(at), turned(look)
        d = u.MathLibrary.find_look_at_rotation(u.Vector(*at), u.Vector(*look))
        a = spawn(kind, name, at, (0, d.pitch, d.yaw))
        c = a.get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_light_color(u.LinearColor(*color, 1.))
        if kind is not u.DirectionalLight:
            c.set_editor_property("intensity_units", u.LightUnits.CANDELAS)
        c.set_intensity(power)
        props(c, **values)
        return a

    # 主光は手前の斜め上。面ごとに映る、映らないがはっきり分かれる大きな板の光
    light(u.RectLight, "Key", (-560, -260, 760), (0, 0, 190), (.80, .92, 1.), 105., source_width=800., source_height=560.,
          attenuation_radius=3000., barn_door_angle=88.)
    light(u.RectLight, "Fill", (-760, -420, 260), (0, 20, 170), (.55, .60, 1.), 16., source_width=300., source_height=420.,
          attenuation_radius=3000., cast_shadows=False)
    light(u.RectLight, "Rim", (520, -60, 620), (0, 0, 200), (.72, .56, 1.), 18., source_width=700., source_height=160.,
          attenuation_radius=3000., cast_shadows=False)
    # 翼の炎が体に落とす光
    for side in (-1, 1):
        light(u.PointLight, f"WingGlow{side}", (130*side, -130, 270), (0, 0, 0), (1., .30, .05), 13., attenuation_radius=520.,
              source_radius=30., specular_scale=.05, cast_shadows=False)
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=3000., cubemap_resolution=256,
          lower_hemisphere_is_black=False, intensity=1.)

    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0.,
                         auto_exposure_apply_physical_camera_exposure=False, bloom_intensity=1., bloom_threshold=-1.,
                         vignette_intensity=.25, motion_blur_amount=0., ambient_occlusion_intensity=.6,
                         reflection_method=u.ReflectionMethod.NONE).items():
        st.set_editor_property("override_" + key, True)
        st.set_editor_property(key, val)
    pp.set_editor_property("settings", st)

    p = math.radians(PITCH)
    back = turned((-FAR*math.cos(p), 0, -FAR*math.sin(p)))
    cam = spawn(u.CameraActor, "Camera", [a + b for a, b in zip(AIM, back)], (0, PITCH, YAW))
    props(cam, auto_activate_for_player=u.AutoReceiveInput.PLAYER0)
    props(cam.camera_component, field_of_view=29.8, constrain_aspect_ratio=False)

    # 操作役の丸い玉が写らないように、カメラの後ろで始める
    spawn(u.PlayerStart, "Start", [a + 1.4*b for a, b in zip(AIM, back)])

    mesh = yo.existing("SK_Yokuryu")
    if mesh:
        a = spawn(u.SkeletalMeshActor, "Yokuryu")
        a.skeletal_mesh_component.set_skeletal_mesh_asset(mesh)
        a.skeletal_mesh_component.set_editor_property("bounds_scale", 1.3)
        stand = yo.existing("AS_Yokuryu_Stand")
        if stand:
            a.skeletal_mesh_component.set_editor_property("animation_mode", u.AnimationMode.ANIMATION_SINGLE_NODE)
            a.skeletal_mesh_component.set_editor_property("animation_data", props(u.SingleAnimationPlayData(), anim_to_play=stand))
        fire = yo.existing("NS_YokuryuFire")
        if fire:
            n = spawn(u.NiagaraActor, "YokuryuFire")
            n.niagara_component.set_asset(fire)
            n.attach_to_component(a.skeletal_mesh_component, "", u.AttachmentRule.SNAP_TO_TARGET,
                                  u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.SNAP_TO_TARGET, False)
    return spawn, levels


def main():
    _, levels = build()
    yo.check(levels.save_current_level(), LEVEL)
    u.log("HORO_LOOKDEV_OK")


if __name__ == "__main__":
    main()
