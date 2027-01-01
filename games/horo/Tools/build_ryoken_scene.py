"""灰の猟犬を見せる場面を作り直す。build_ryoken_fx.py のあとに動かす（rebuild_ryoken.py が順に動かす）。

  L_Ryoken          3体が待つ → 1体が若龍へ飛びかかる → 右の前足がすべる → 立ち直りかけたところへ若龍の尾が当たり、打たれた向きへ滑る → 灰になって崩れる（約10秒）
  L_Ryoken_AshSpit  穴へ灰を集めて、かたまりを飛ばす（約2.5秒）
時間は場面の初めからのコマ（30fps）。若龍は原点で +Y を向き、猟犬は -Y を向く。若龍のアセットは読むだけで、変えない。
"""
import math
import sys
from types import SimpleNamespace
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_wakaryu as wk
import build_wakaryu_fx as wf
import import_ooinoshishi as oo
import import_ryoken as ry
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look
import build_ooinoshishi_scene as film

props, check, steps, LINEAR, EVENTS = yo.props, yo.check, ak.steps, ak.LINEAR, ry.EVENTS
POSE, WORLD = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
LEAP, END = 62, 304
SLIP = LEAP + EVENTS["SlipIn"]["starts_from"]["frame"]            # 前足が着いて、すべり始める
HIT = 160                                                         # 尾が当たる
STRIKE = HIT - wf.EVENTS["Attack"]["events"]["slash_hit"]         # 若龍が動き出す
OUT = HIT - 12                                                   # 立ち直り始める。尾は、胴が刃の高さまで上がった所で当たる
TOUCH = HIT - STRIKE + .5                                         # 若龍の動きの、止めるコマ。尾の先が胸の高さまで下りた所
GO = HIT + 4                                                      # 当たった姿で4コマ止めてから、打たれた向きへ動き出す
FALL = GO + 1                                                    # 崩れ始める
REACH = EVENTS["Pounce"]["forward_cm"]
JOIN = 4                                                          # すべった姿から崩れる姿へ混ぜるコマ数
KNOCK, SLIDE, TURN = 72., 14, 10.                                 # 打たれて滑る長さ cm、コマ数、向きの変わる角度


def pose(motion, frame):
    return POSE.get_anim_pose_at_time(yo.existing("AS_Ryoken_" + motion), frame/30., u.AnimPoseEvaluationOptions())


def bone(motion, frame, name):
    return POSE.get_bone_pose(pose(motion, frame), name, WORLD)


def mouth():
    """顔の穴の口の、骨 hole から見た位置と向き。ゲームで霧や灰を付けるときも、この値を使う"""
    at = u.Transform(location=u.Vector(*[c+a*5. for c, a in zip(ry.HOLE, ry.AXIS)]), rotation=u.MathLibrary.make_rot_from_x(u.Vector(*ry.AXIS)))
    t = u.MathLibrary.make_relative_transform(at, POSE.get_ref_bone_pose(pose("Stand", 0), "hole", WORLD))
    u.log(f"HORO_HOLE_AT hole location={t.translation.to_tuple()} rotation={t.rotation.rotator().to_tuple()}")
    return t


def stage(name, end):
    """大猪の場面と同じ、岩山の曇り空"""
    sky = look.LIGHTS[""]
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
    seq, hole = look.Seq(), mouth()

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

    def beast(name, mesh, prefix, parts, at, yaw):
        """parts = (動き, 動きの何コマ目から, 場面のコマ, 前の動きと混ぜるコマ数, 速さ)。速さは省くと 1。最後の動きは、くり返すか、最後の姿で止まる"""
        a = spawn(u.SkeletalMeshActor, name, at, (0, 0, yaw))
        body = a.skeletal_mesh_component
        body.set_skeletal_mesh_asset(mesh)
        props(body, bounds_scale=2.)
        t = seq.bind(a).add_track(u.MovieSceneSkeletalAnimationTrack)
        rows = []
        for i, (motion, off, start, blend, *rate) in enumerate(parts):
            clip = check(u.load_asset(prefix + motion), motion)
            stop = parts[i+1][2]+parts[i+1][3] if i+1 < len(parts) else end
            last = start + round(clip.get_play_length()*30)-off
            if motion == "Crumble" and last < stop:
                rows += [(clip, off, start, last, blend, 1.), (clip, round(clip.get_play_length()*30)-1, last, stop, 0, 1.)]
            else:
                rows.append((clip, off, start, stop, blend, *(rate or [1.])))
        for i, (clip, off, start, stop, blend, rate) in enumerate(rows):
            sec = t.add_section()
            sec.set_row_index(i)
            sec.set_range(ak.fr(start).value, ak.fr(stop).value)
            sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
            p = sec.get_editor_property("params")
            props(p, animation=clip, start_frame_offset=u.FrameNumber(int(off*800)))
            if rate != 1.:
                warp = p.get_editor_property("play_rate")
                warp.set_fixed_play_rate(rate)
                props(p, play_rate=warp)
            sec.set_editor_property("params", p)
            over = rows[i+1][2] if i+1 < len(rows) else stop
            weight = ([(start, 0.), (start+blend, 1.)] if blend else [(start, 1.)]) + ([(over, 1.), (stop, 0.)] if over < stop else [])
            seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)
        return a

    def effect(name, asset, a, b, at=None, rot=None, on=None, **knobs):
        """a から b まで出す。on に体を渡すと、顔の穴に付ける"""
        n = spawn(u.NiagaraActor, name, at or (0, 0, 0))
        c = n.niagara_component
        c.set_asset(check(u.load_asset(asset if "/" in asset else f"{yo.ROOT}/{asset}"), asset))
        c.set_auto_activate(False)
        for k, v in knobs.items():
            c.set_variable_float("User." + k, v)
        if on:
            n.attach_to_component(on.skeletal_mesh_component, "hole", u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.KEEP_WORLD, False)
            n.set_actor_relative_transform(u.Transform(location=hole.translation, rotation=hole.rotation.rotator()), False, False)
        if rot:
            n.set_actor_rotation(rot, False)
        seq.fire(n, a, b)
        return n

    shape("Backdrop", "Sphere", check(u.load_asset(oo.ROOT + "/MI_BoarSky"), "MI_BoarSky"), scale=(700, 700, 700), shadow=False).set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    shape("Ground", "Plane", check(u.load_asset(oo.ROOT + "/MI_BoarGround"), "MI_BoarGround"), scale=(700, 700, 1))
    light(u.DirectionalLight, "Sun", (0, 0, 900), (0, -50, 215), sky["sun"][1], sky["sun"][2], light_source_angle=sky["angle"], dynamic_shadow_distance_movable_light=2200.)
    light(u.DirectionalLight, "Fill", (0, 0, 900), (0, -18, 70), sky["fill"][1], sky["fill"][2], cast_shadows=False)
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=20000., cubemap_resolution=128, lower_hemisphere_is_black=False, intensity=sky["sky"])
    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0., auto_exposure_apply_physical_camera_exposure=False,
                         bloom_intensity=.5, bloom_threshold=-1., vignette_intensity=.3, motion_blur_amount=.25, motion_blur_max=3., ambient_occlusion_intensity=.9, ambient_occlusion_radius=60.,
                         reflection_method=u.ReflectionMethod.NONE).items():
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

    return SimpleNamespace(seq=seq, spawn=spawn, shape=shape, light=light, beast=beast, effect=effect, finish=finish)


DRAGON = wk.ROOT + "/"


def show():
    s = stage("Ryoken", END)
    seq, hound = s.seq, yo.existing("SK_Ryoken")
    with wk.home():
        root, tip = wf.blade(TOUCH)      # 尾の刃の、当たる瞬間の根元と先
    yo.ROOT = ry.ROOT
    # 刃の中ほどが、立ち直りかけた胸と首の横に当たる所へ、飛びかかる前の位置を決める
    chest = bone("SlipOut", HIT-OUT, "spine_03").translation
    hit_y = root.y*.35 + tip.y*.65
    AT = (tip.x + 20 + chest.x, hit_y + chest.y - 4)
    u.log(f"HORO_RYOKEN_AT {AT} blade={root.to_tuple()} {tip.to_tuple()} chest={chest.to_tuple()}")
    world = lambda p, forward=0.: (AT[0]-p.x, AT[1]-p.y-forward, p.z)                     # 動きの中の位置を場面へ（-Y を向く）

    pivot = (AT[0], AT[1]-95)                                          # 打たれたときの体のまん中

    def struck(p, a=END):
        """打たれて滑った後の位置。尾の進む向き（+X）へ、初めに速く、だんだん止まる"""
        k = 1-(1-min(1., max(0., (a-GO)/SLIDE)))**4
        c, n = math.cos(math.radians(TURN*k)), math.sin(math.radians(TURN*k))
        x, y = p[0]-pivot[0], p[1]-pivot[1]
        return (pivot[0]+x*c-y*n+KNOCK*k, pivot[1]+x*n+y*c, *p[2:]), TURN*k

    dragon = s.beast("Wakaryu", check(u.load_asset(DRAGON + "SK_Wakaryu"), "SK_Wakaryu"), DRAGON + "AS_Wakaryu_", [("Idle", 20, 0, 0), ("Attack", 0, STRIKE, 5), ("Attack", TOUCH, HIT, 0, .01), ("Attack", TOUCH, GO, 0), ("Idle", 0, STRIKE+50, 5)], (0, 0, 0), 0)
    lead = s.beast("Hound1", hound, f"{yo.ROOT}/AS_Ryoken_", [("Idle", 30, 0, 0), ("Pounce", 0, LEAP, 5), ("SlipIn", 0, SLIP, 0), ("SlipLoop", 0, SLIP+22, 0), ("SlipOut", 0, OUT, 0), ("SlipOut", HIT-OUT, HIT, 0, .01), ("Crumble", 0, FALL, JOIN)], (*AT, 0), 180)
    others = [s.beast(f"Hound{i+2}", hound, f"{yo.ROOT}/AS_Ryoken_", [("Idle", off, 0, 0)], (AT[0]+x, AT[1]+y, 0), 180+yaw) for i, (x, y, yaw, off) in enumerate(((-205, 95, -14, 68), (190, 160, 16, 106)))]
    # すべった姿は体が前へ出ている。崩れる動きは足もとから始まるので、混ぜる間に、置く場所を同じだけ前へ送る
    push = lambda a: min(1., max(0., (a-FALL)/JOIN))

    def place(a):
        p, turn = struck((AT[0], AT[1]-REACH*push(a), 0), a)
        return p, u.Rotator(yaw=180+turn)
    seq.move(lead, steps(GO-1, GO+SLIDE+1), place, lambda a: (1, 1, 1))

    gone = [(0, -1.), (FALL-.5, -1.), (FALL, 0.), (END, float(END-FALL))]
    for slot in range(len(hound.get_editor_property("materials"))):
        seq.material(lead.skeletal_mesh_component, {"Crumble": gone, "Weak": [(0, 0.), (SLIP+3, 0.), (SLIP+8, 1.), (GO, 1.), (GO+6, 0.), (END, 0.)]}, slot)
    for i, h in enumerate([lead]+others):
        s.effect(f"Mist{i+1}", "NS_HoundMist", 0, HIT if h is lead else END, on=h)
    # 割れ目の光が、まわりの石と地面へ少し届く
    knee = world(bone("SlipLoop", 20, "lowerarm_r").translation)
    glow = s.light(u.PointLight, "WeakLight", (knee[0]+22, knee[1]-6, knee[2]+16), (0, 0, 0), (.90, .96, .94), 0., intensity_units=u.LightUnits.CANDELAS, attenuation_radius=130., cast_shadows=False, specular_scale=0.)
    seq.number(glow, "Intensity", "Intensity", [(0, 0.), (SLIP+3, 0.), (SLIP+8, .10), (GO, .10), (GO+6, 0.), (END, 0.)], LINEAR)

    dust = lambda name, a, at, size, burst: s.effect(name, oo.ROOT + "/NS_BoarDust", a, a+8, at=(at[0], at[1], 5.), Burst=burst, Size=size)
    for i, (motion, start) in enumerate((("Pounce", LEAP), ("SlipIn", SLIP))):
        for j, f in enumerate(EVENTS[motion]["footsteps"]):
            if start+f["frame"] < (SLIP if motion == "Pounce" else HIT):
                dust(f"Step{i}{j}", start+f["frame"], world(bone(motion, f["frame"], f["bone"]).translation), .28, .35)
    slide = EVENTS["SlipIn"]["slide"]
    for k in range(2):
        f = slide["start"]+k*2
        dust(f"Slide{k}", SLIP+f, world(bone("SlipIn", f, "hand_r").translation), .26, .35)
    for k, f in enumerate(EVENTS["SlipLoop"]["events"]["slip"]):
        if SLIP+22+f < OUT:
            dust(f"Scrape{k}", SLIP+22+f, world(bone("SlipLoop", f, "hand_r").translation), .24, .3)

    # ---- 若龍の尾。光の帯は若龍の部品をそのまま使う
    e = wf.EVENTS["Attack"]["events"]
    a, b = STRIKE+e["slash_start"], GO+e["slash_end"]-e["slash_hit"]
    hit = (TOUCH-e["slash_start"])/(e["slash_end"]-e["slash_start"])
    c = s.shape("Slash", check(u.load_asset(DRAGON + "SM_WakaryuSlash"), "slash"), u.load_asset(DRAGON + "M_WakaryuSlash"), shadow=False)
    seq.material(c, {"Head": [(0, 0.), (a, 0.), (HIT, hit), (GO, hit), (b, 1.), (b+5, 1.6)], "Glow": [(0, 0.), (a-.5, 0.), (a, .8), (b, .8), (b+9, 0.)]})
    s.light(u.RectLight, "StoneLight", (-230, 260, 330), (0, -48, -48), (.84, .87, 1.), 9., intensity_units=u.LightUnits.CANDELAS, source_width=320., source_height=240., attenuation_radius=700., cast_shadows=False)
    s.effect("HitAsh", "NS_HoundHit", GO, GO+8, at=(AT[0]-4, hit_y, 80), rot=u.Rotator(yaw=4), Burst=1., Size=1.)
    s.effect("HitPuff", "NS_HoundCrumble", HIT, HIT+8, at=(AT[0]-22, hit_y, 82), Burst=1., Size=.7)
    for i, name in enumerate(("foot_l", "foot_r", "hand_l", "hand_r")):
        for k in (1, 2, 3, 5, 7, 10):
            p = struck(world(bone("SlipOut", HIT-OUT, name).translation), GO+k)[0]
            s.effect(f"Drag{i}{k}", "NS_HoundDrag", GO+k, GO+k+8, at=(p[0], p[1], 4), Burst=1. if k < 6 else .5, Size=1.)

    # ---- 灰になる。order の順に、それぞれの骨の所から散る
    for i, part in enumerate(EVENTS["Crumble"]["order"]):
        for j, name in enumerate(part["bones"]):
            if name.startswith(("clavicle", "fingers", "toes", "hole", "neck_02", "tail_02", "tail_04")):
                continue
            f = part["frame"]+4+j*2
            p = bone("Crumble", min(f, 61), name).translation
            big = name.startswith(("spine", "pelvis", "head", "thigh"))
            s.effect(f"Ash{i}{j}", "NS_HoundCrumble", FALL+f, FALL+f+8, at=struck(world(p, REACH))[0], Burst=1. if big else .5, Size=.95 if big else .6)
    mound, grey = yo.existing("SM_HoundAshPile"), yo.existing("M_Hound_AshPile")
    for i, (name, start, size, yaw) in enumerate((("spine_02", 28, (.92, .74, .85), 20), ("pelvis", 36, (.74, .60, .62), 130), ("head", 44, (.56, .50, .55), 250))):
        p, turn = struck(world(bone("Crumble", 61, name).translation, REACH))
        yaw += turn
        c = s.shape(f"AshPile{i+1}", mound, grey, (p[0], p[1], 0), yaw=yaw, shadow=False)
        grow = lambda a, start=start: max(.001, 1-(1-min(1., max(0., (a-FALL-start)/26)))**2)
        seq.move(c.get_owner(), steps(FALL, FALL+80), lambda a, p=p, yaw=yaw, size=size, g=grow: ((p[0], p[1], -1.5+(1.5-5.*size[2])*g(a)), u.Rotator(yaw=yaw)), lambda a, size=size, g=grow: (size[0]*(.35+.65*g(a)), size[1]*(.35+.65*g(a)), size[2]*g(a)))

    x, y = AT
    leg = world(bone("SlipLoop", 10, "lowerarm_r").translation)
    near = lambda *ps: [struck(p)[0] for p in ps]                     # 崩れる所の見え方を、滑った先でも変えない
    shots = [
        (0, [(0, (x-120, y-330, 42), (x-44, y+60, 66), 62, 0), (LEAP-4, (x-104, y-306, 42), (x-42, y+60, 66), 61, 0)]),
        (LEAP-4, [(LEAP-4, (x+500, y-205, 54), (x, y-205, 78), 64, 0), (SLIP-8, (x+500, y-210, 54), (x, y-210, 78), 64, 0), (SLIP+6, (x+470, y-222, 48), (x, y-222, 66), 62, 0), (SLIP+12, (x+465, y-224, 48), (x, y-224, 64), 62, 0)]),
        (SLIP+12, [(SLIP+12, (leg[0]+128, leg[1]-62, 46), (leg[0]-6, leg[1]-4, 26), 50, 0), (STRIKE+14, (leg[0]+118, leg[1]-56, 44), (leg[0]-6, leg[1]-4, 26), 48, 0)]),
        (STRIKE+14, [(STRIKE+14, (392, 30, 164), (62, 236, 60), 62, 0), (HIT, (380, 38, 158), (70, 242, 58), 58, 2), (GO+6, (380, 38, 156), (88, 250, 52), 58, 0), (GO+18, (386, 42, 146), (120, 262, 36), 56, 0)]),
        (GO+18, [(GO+18, *near((x+232, y-250, 64), (x-4, y-132, 34)), 56, 0), (GO+73, *near((x+205, y-262, 60), (x-4, y-130, 20)), 53, 0), (END, *near((x+176, y-252, 54), (x-4, y-128, 12)), 49, 0)]),
    ]
    film.film(s, shots, [(SLIP, 3., .3), (HIT, 8., .35), (GO, 15., .25)], None, END)
    s.finish()


def spit():
    end, e = 78, EVENTS["AshSpit"]["events"]
    s = stage("Ryoken_AshSpit", end)
    h = s.beast("Hound1", yo.existing("SK_Ryoken"), f"{yo.ROOT}/AS_Ryoken_", [("AshSpit", 0, 6, 0), ("Idle", 0, 62, 4)], (0, 0, 0), 0)
    s.effect("Mist", "NS_HoundMist", 0, end, on=h)
    s.effect("Gather", "NS_HoundGather", 6+e["gather_start"], 6+e["gather_full"]-4, on=h, Rate=1.)
    s.effect("Spit", "NS_HoundSpit", 6+e["spit"], 6+e["spit_end"], on=h, Rate=10.)
    film.film(s, [(0, [(0, (-180, 215, 66), (0, 85, 66), 60, 0), (34, (-170, 212, 66), (0, 92, 66), 58, 0), (48, (-240, 262, 60), (0, 150, 52), 68, 0), (end, (-242, 264, 60), (0, 152, 50), 68, 0)])], [(6+e["spit"], 5., .25)], None, end)
    s.finish()


def main():
    with ry.home():
        show()
        spit()
    u.log("HORO_RYOKEN_SCENE_OK")


if __name__ == "__main__":
    main()
