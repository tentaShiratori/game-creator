"""若龍を見せる約8秒の場面。/Game/Horo/Wakaryu/L_Wakaryu と LS_Wakaryu を作り直す。

build_wakaryu_fx.py のあとに動かす。エディターの起動に -EnablePlugins=SequencerScripting が要る（作るときだけ）。
時間は場面の初めからのコマ（30fps）。若龍は +Y へ走る。
"""
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_wakaryu as wk
import build_akatsuki_scene as ak
import build_wakaryu_fx as fx

LEVEL = wk.ROOT + "/L_Wakaryu"
props, check, curve, steps = yo.props, yo.check, ak.curve, ak.steps
LINEAR = ak.LINEAR
RUN, ATTACK, REST, END = 45, 125, 173, 240             # 走り出し、攻撃、構え直しの始まり
STRIDE = fx.EVENTS["Run"]["speed_cm_s"]/fx.FPS        # 1コマで進む cm
BRAKE = 7                                             # 攻撃の初めに、走りの勢いを止めるコマ数
GOAL = STRIDE*(ATTACK-RUN+BRAKE/2)                    # 攻撃する場所
CUT = fx.EVENTS["Attack"]["events"]["slash_hit"]       # 攻撃のこのコマで、刃が敵を通る
HIT = ATTACK+CUT

# カット: 始まりのコマ、キー (コマ, カメラの位置, 見る点, 画角, 傾き)。走りのカットだけは、見る点が若龍を追う
SHOTS = [
    (0, [(0, (-310, 265, 58), (0, 0, 100), 55, 0), (RUN, (-272, 276, 55), (0, 6, 102), 53, 0)]),
    (RUN, [(RUN, (-250, 980, 30), (0, 0, 92), 40, 0), (70, (-250, 980, 30), (0, 0, 92), 52, 0), (84, (-250, 985, 32), (0, 0, 86), 66, -3), (97, (-215, 995, 110), (0, 0, 40), 60, 0), (ATTACK, (-150, 1010, 190), (0, -420, 20), 50, 0)]),
    (ATTACK, [(ATTACK, (-430, GOAL+255, 96), (10, GOAL+85, 84), 62, 0), (HIT-7, (-445, GOAL+330, 205), (0, GOAL+95, 84), 60, 3), (HIT+6, (-450, GOAL+340, 212), (0, GOAL+105, 78), 60, 0), (REST-2, (-440, GOAL+330, 190), (0, GOAL+115, 76), 61, 0)]),
    (REST-2, [(REST-2, (-235, GOAL+345, 128), (-14, GOAL-50, 88), 55, 0), (END, (-196, GOAL+300, 122), (-12, GOAL-40, 96), 55, 0)]),
]
# 場面の速さ。刃が当たる一瞬だけ止める
SPEED = [(0, 1.), (HIT-.5, 1.), (HIT, .12), (HIT+.7, .12), (HIT+1.2, 1.), (END, 1.)]
STONE_LIGHT = (-230., 260., 330.)                     # 若龍に付いていく面光源。石の面に映る


def ahead(a):
    """若龍の足もとの Y"""
    if a <= RUN:
        return 0.
    t = min(max(a-ATTACK, 0.), BRAKE)
    return STRIDE*(min(a, ATTACK)-RUN + t - t*t/(2*BRAKE))


class Seq(ak.Seq):
    def section(self, owner, kind, a=0, b=END):
        return super().section(owner, kind, a, b)


def looks():
    g = yo.Graph("M_WakaryuGround", shading_model=u.MaterialShadingModel.MSM_DEFAULT_LIT)
    code = """
float2 q = P.xy, k = float2(q.x*.82-q.y*.57, q.x*.57+q.y*.82);
float near = smoothstep(2600., 500., length(P-Eye));
float n = Texture2DSample(Tex, TexSampler, q*.00033).a, m = Texture2DSample(Tex, TexSampler, k*.0019).b, f = lerp(.5, Texture2DSample(Tex, TexSampler, k*.013).a, near);
float far = smoothstep(3000., 15000., length(P-Eye));
Emit = Haze*far;
return lerp(Dark, Light, saturate(n*.5+m*.25+f*.35-.05))*(1.-far);"""
    c = g.custom(code, 3, extra=[("Emit", 3)], P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"), Tex=g.node("TextureObject", texture=wk.shared("T_YokuryuFlame")),
                 Dark=(.060, .066, .022), Light=(.21, .175, .060), Haze=(.30, .125, .085))
    g.out(c, "BASE_COLOR")
    g.out((c, "Emit"), "EMISSIVE_COLOR")
    g.out(g.param("Roughness", .95), "ROUGHNESS")
    g.out(g.param("Specular", 0.), "SPECULAR")
    sky = wk.instance("MI_WakaryuSky", wk.shared("M_AkatsukiSky"), dict(Horizon=(.40, .165, .105), Middle=(.155, .078, .120), Top=(.035, .030, .080)))
    return sky, g.done(skeletal=False)


def main():
    ak.IDLE, ak.LAST, ak.END, ak.SEQ = 0, END, END, "LS_Wakaryu"          # 翼龍の場面の道具を、この場面の時間で使う
    with wk.home():
        build()
    u.log("HORO_WAKARYU_SCENE_OK")


def build():
    levels, actors = u.get_editor_subsystem(u.LevelEditorSubsystem), u.get_editor_subsystem(u.EditorActorSubsystem)
    if yo.assets.does_asset_exist(LEVEL):
        u.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)      # 続けて取り込み直した時、前の場面が変更ありのまま残るため
        check(levels.load_level(LEVEL), LEVEL)
        actors.destroy_actors([a for a in actors.get_all_level_actors() if not isinstance(a, u.WorldSettings) and type(a) is not u.Brush])
    else:
        check(levels.new_level(LEVEL), LEVEL)
    u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world().get_world_settings().set_editor_property("default_game_mode", u.GameModeBase)
    look_sky, look_ground = looks()
    seq = Seq()

    def spawn(kind, name, at=(0, 0, 0), rot=(0, 0, 0)):
        a = actors.spawn_actor_from_class(kind, u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
        a.set_actor_label(name)
        return a

    def shape(name, mesh, mat, at=(0, 0, 0), scale=(1, 1, 1), shadow=True, yaw=0.):
        a = spawn(u.StaticMeshActor, name, at, (0, 0, yaw))
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(u.load_asset("/Engine/BasicShapes/" + mesh) if isinstance(mesh, str) else mesh)
        c.set_material(0, mat)
        c.set_cast_shadow(shadow)
        a.set_actor_scale3d(u.Vector(*scale))
        return c

    def light(kind, name, at, rot, color, power, **values):
        c = spawn(kind, name, at, rot).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, **values)
        c.set_light_color(u.LinearColor(*color, 1.))
        c.set_intensity(power)
        return c

    # ---- 場所。夕方の草原の色の、平らな地面だけ
    shape("Backdrop", "Sphere", look_sky, scale=(700, 700, 700), shadow=False)
    shape("Ground", "Plane", look_ground, scale=(700, 700, 1))
    light(u.DirectionalLight, "Evening", (0, 0, 900), (0, -13, 62), (1., .52, .24), 3.4, dynamic_shadow_distance_movable_light=3000.)      # 左後ろからの夕日
    light(u.DirectionalLight, "SkyFill", (0, 0, 900), (0, -50, 215), (.62, .60, 1.), .9, cast_shadows=False)
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=20000., cubemap_resolution=128, lower_hemisphere_is_black=False)
    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0., auto_exposure_apply_physical_camera_exposure=False,
                         bloom_intensity=.8, bloom_threshold=-1., vignette_intensity=.3, motion_blur_amount=.25, motion_blur_max=3.,
                         ambient_occlusion_intensity=.6, reflection_method=u.ReflectionMethod.NONE).items():
        st.set_editor_property("override_" + key, True)
        st.set_editor_property(key, val)
    pp.set_editor_property("settings", st)
    spawn(u.PlayerStart, "Start", (0, 0, -4000))

    # ---- 若龍
    hero = spawn(u.SkeletalMeshActor, "Wakaryu")
    body = hero.skeletal_mesh_component
    body.set_skeletal_mesh_asset(yo.existing("SK_Wakaryu"))
    props(body, bounds_scale=2.)
    t = seq.bind(hero).add_track(u.MovieSceneSkeletalAnimationTrack)
    parts = [("Idle", 0, RUN, 0), ("Run", RUN, ATTACK+BRAKE, 0), ("Attack", ATTACK, ATTACK+50, BRAKE), ("Idle", REST, END, 5)]
    for i, (name, a, b, blend) in enumerate(parts):
        sec = t.add_section()
        sec.set_row_index(i)
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
        p = sec.get_editor_property("params")
        p.set_editor_property("animation", yo.existing("AS_Wakaryu_" + name))
        sec.set_editor_property("params", p)
        over = parts[i+1][1] if i+1 < len(parts) else b
        weight = ([(a, 0.), (a+blend, 1.)] if blend else [(a, 1.)]) + ([(over, 1.), (b, 0.)] if over < b else [])
        seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)
    seq.move(hero, steps(RUN, ATTACK+BRAKE), lambda a: ((0, ahead(a), 0), u.Rotator()))

    lamp = spawn(u.RectLight, "StoneLight")
    k = lamp.get_component_by_class(u.LightComponent)
    k.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(k, intensity_units=u.LightUnits.CANDELAS, source_width=320., source_height=240., attenuation_radius=1100., cast_shadows=False)
    k.set_light_color(u.LinearColor(.82, .82, 1., 1.))
    k.set_intensity(16.)
    face = u.MathLibrary.find_look_at_rotation(u.Vector(*STONE_LIGHT), u.Vector(0, 10, 90))
    seq.move(lamp, steps(0, END), lambda a: ((STONE_LIGHT[0], STONE_LIGHT[1]+ahead(a), STONE_LIGHT[2]), face))

    # ---- 足跡。着いたコマから Age が進む
    plane, print_look = "Plane", yo.existing("M_WakaryuFootprint")
    marks = [(RUN+f+n*16, x, y, front) for n in range(6) for f, x, y, front in fx.prints("Run") if RUN+f+n*16 <= ATTACK+BRAKE-3]
    marks += [(ATTACK+f, x, y, front) for f, x, y, front in fx.prints("Attack")]
    for i, (a, x, y, front) in enumerate(marks):
        size = .58 if front else .52
        c = shape(f"Footprint{i+1:02}", plane, print_look, (x, y+ahead(a), .6+.01*i), (size, size, 1), False)
        seq.material(c, {"Age": [(0, -1.), (a-.5, -1.), (a, .001), (END, (END-a)/30.)], "Seed": [(0, i*.37)]})

    # ---- かく爪。翼龍の爪跡と火の粉を小さくして使う
    for i, (start, stop) in enumerate(((6, 11), (15, 20))):
        p, q = (fx.bone(fx.pose("Attack", f), "middle_l").translation for f in (start, stop))
        long, wide = max(20., abs(p.y-q.y)+14.)/71., .42
        at = (p.x - 22*wide, GOAL + (p.y+q.y)/2 - 156*long, .5)
        c = shape(f"ClawMarks{i+1}", wk.shared("SM_ClawMarks"), wk.shared("M_ClawMark"), at, (wide, long, wide), False)
        a, b = ATTACK+start, ATTACK+stop
        seq.material(c, {"Progress": [(0, 0.), (a, 0.), (b, 1.)], "Heat": [(0, .8), (b, .8), (b+20, .25), (END, .08)]})
        rake = spawn(u.NiagaraActor, f"ClawSparks{i+1}")
        rake.niagara_component.set_asset(wk.shared("NS_YokuryuClaw"))
        rake.niagara_component.set_auto_activate(False)
        rake.set_actor_scale3d(u.Vector(.4, .4, .4))
        seq.move(rake, steps(a, b), lambda x: ((p.x, GOAL+p.y+(q.y-p.y)*(x-a)/(b-a), 4), u.Rotator()))
        seq.fire(rake, a, b)

    # ---- 尾の刃の光
    e = fx.EVENTS["Attack"]["events"]
    a, b = ATTACK+e["slash_start"], ATTACK+e["slash_end"]
    c = shape("Slash", yo.existing("SM_WakaryuSlash"), yo.existing("M_WakaryuSlash"), (0, GOAL, 0), shadow=False)
    seq.material(c, {"Head": [(0, 0.), (a, 0.), (b, 1.), (b+10, 1.6)], "Glow": [(0, 0.), (a-.5, 0.), (a, 1.), (b, 1.), (b+9, 0.)]})

    k = light(u.PointLight, "SlashLight", (-40, GOAL+150, 125), (0, 0, 0), (1., .32, .06), 0., intensity_units=u.LightUnits.CANDELAS, attenuation_radius=650., specular_scale=.5, cast_shadows=False)
    seq.number(k, "Intensity", "Intensity", [(0, 0.), (a, 0.), (a+2, 7.), (b-3, 10.), (b+8, 0.), (END, 0.)], LINEAR)

    # ---- 仮の敵。犬ほどの灰色の箱。斬られると上と下に分かれる
    grey = wk.instance("MI_WakaryuFoe", u.load_asset("/Engine/BasicShapes/BasicShapeMaterial"), dict(Color=(.16, .16, .17)))
    root, tip = fx.blade(CUT)                             # 刃の根元が箱の手前、先が箱の中ほどを通る高さと距離
    FOE = ((root.x+tip.x)/2, GOAL + (root.y+tip.y)/2 + 14)
    low = (root.z*.35 + tip.z*.65) - 4
    top = 22.
    halves = [shape("FoeLow", "Cube", grey, (*FOE, low/2), (.48, .84, low/100)), shape("FoeTop", "Cube", grey, (*FOE, low+top/2), (.48, .84, top/100))]

    def fly(a):
        s = max(0., a-HIT)/30.
        z = low+top/2 + 260*s - 490*s*s
        rest = z < 15 and s > .2
        g = (260+math.sqrt(260**2+4*490*(low+top/2-15)))/980
        s2 = min(s, g)
        slide = s2 + .25*(1-math.exp(-max(0., s-g)*6))
        return ((FOE[0]+230*slide, FOE[1]+60*slide, 15. if rest else z), u.Rotator(roll=360*s2/g, pitch=-180*s2/g, yaw=-140*slide))

    def fall(a):
        s = max(0., a-HIT-3)/30.
        k = min(1., (s/.55)**2)
        r = math.radians(90*k)
        half = 42.
        return ((FOE[0], FOE[1]+half-half*math.cos(r)+low/2*math.sin(r), low/2*math.cos(r)+half*math.sin(r)), u.Rotator(roll=90*k))
    for c, how in zip(halves, (fall, fly)):
        size = c.get_owner().get_actor_scale3d().to_tuple()
        seq.move(c.get_owner(), steps(HIT-.3, END), how, lambda a: size)

    # ---- カメラ
    cuts = seq.s.add_track(u.MovieSceneCameraCutTrack)
    for i, (a, keys) in enumerate(SHOTS):
        b = SHOTS[i+1][0] if i+1 < len(SHOTS) else END
        cam = spawn(u.CameraActor, f"Cam{i+1}")
        lens = cam.camera_component
        props(lens, constrain_aspect_ratio=False)
        eye = [curve([(k[0], k[1][j]) for k in keys]) for j in range(3)]
        aim = [curve([(k[0], k[2][j]) for k in keys]) for j in range(3)]
        fov, roll = curve([(k[0], k[3]) for k in keys]), curve([(k[0], k[4]) for k in keys])

        def place(x):
            jolt = 5.*math.exp(-(x-HIT)*.3)*math.sin((x-HIT)*2.6) if x >= HIT else 0.
            r = u.MathLibrary.find_look_at_rotation(u.Vector(*[c(x) for c in eye]), u.Vector(aim[0](x), aim[1](x)+(ahead(x)+10 if a == RUN else 0), aim[2](x)+jolt))
            return ([c(x) for c in eye], u.Rotator(roll=roll(x), pitch=r.pitch, yaw=r.yaw))
        seq.move(cam, steps(a, b), place)
        seq.number(lens, "FieldOfView", "FieldOfView", [(x, fov(x)) for x in steps(a, b)], LINEAR)
        sec = cuts.add_section()
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_camera_binding_id(seq.s.get_binding_id(seq.bind(cam)))
    _, sec = seq.section(seq.s, u.MovieSceneSlomoTrack)
    seq.keys(sec.get_all_channels()[0], SPEED, LINEAR)

    # 開いた直後の、材質を読みこむ前の灰色の姿を隠す
    _, sec = seq.section(seq.s, u.MovieSceneFadeTrack, 0, 12)
    seq.keys(sec.get_all_channels()[0], [(0, 1.), (4, 1.), (12, 0.)], LINEAR)

    player = spawn(u.LevelSequenceActor, "Sequence")
    player.set_sequence(seq.s)
    player.set_editor_property("playback_settings", props(player.get_editor_property("playback_settings"), auto_play=True, pause_at_end=True))
    seq.s.find_or_add_meta_data_by_class(u.MovieSceneMetaData).set_author("")     # PC のユーザー名を残さない
    yo.save(seq.s)
    check(levels.save_current_level(), LEVEL)


if __name__ == "__main__":
    main()
