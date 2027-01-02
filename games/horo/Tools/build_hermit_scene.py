"""難破船のヤドカリの場面 L_WreckHermit を作り直す。build_hermit_lookdev.py のあとに動かす（rebuild_hermit.py が順に動かす）。

2章の WreckHermitAppears から HermitHoleCloses まで。夕方の港。
海に黒い穴が開く → 錨とはさみ、巨体が上がる → 錨を振り下ろし、桟橋が砕ける → 港の船をつかんで投げる → 影が逃げおくれた者たちに落ちる
→ 翼龍が受け止め、港が夜明けのように照らされる → 暁落とし → 倒れる → 穴が閉じ、目に光が戻る → 静かに港を見る（約25秒）
時間は場面の初めからのコマ（30fps）。海は -X、港は +X。ヤドカリは +X を向く。子狐、翼龍、ユウの人形は読むだけで使う。
"""
import math
import random
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_ishigame as im
import import_hermit as he
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look
import build_ooinoshishi_scene as film
import build_kogitsune_lookdev as kl
import build_kurage_lookdev as ld
import build_hermit_fx as hf

check, props, steps, LINEAR = yo.check, yo.props, ak.steps, ak.LINEAR
POSE, WORLD = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
DRAGON, FOX, YUU = "/Game/Horo/Yokuryu/", "/Game/Horo/Kogitsune/", "/Game/Horo/Ishigame/"
A = he.ANIM
WATER, QUAY, TOP = hf.WATER, hf.QUAY, 60.                          # 水面、岸壁の X、岸の高さ

OPEN = 14                                                         # 穴が開き始める
EM = 30                                                           # Emerge の 0 コマ
RISE = EM+66                                                      # 見上げる寄り
SLAM = EM+152                                                     # AnchorSlam（24コマ目から）
SLAM_OFF = 26
CRASH = SLAM+59-SLAM_OFF                                          # 桟橋に当たる
THROW = CRASH+30                                                  # ThrowShip（50コマ目から）
THROW_OFF = 50
GRAB, FREE = THROW+62-THROW_OFF, THROW+109-THROW_OFF
SHADE = FREE+15                                                   # 影が落ちる者たち
COME = SHADE+34                                                   # 翼龍が飛びこむ
CATCH = COME+13
FACE = CATCH+28                                                   # 受け止めた姿の寄り
UP = FACE+56                                                      # 空の高い所
DIVE = UP+17                                                      # 急降下
HIT = DIVE+20
FALL = HIT+12                                                     # 倒れる引き
HEAL = FALL+80                                                    # Recover の 10 コマ目。穴の寄り
HEAL_OFF = 10
EYES = HEAL+56                                                    # 目の寄り
CALM = EYES+60                                                    # 静かな終わり
END = CALM+78

PIER = 60.                                                        # 桟橋の真ん中の Y
SHIFT = (0., 470., 0.)                                            # 船をつかむ時からのヤドカリの位置（カットの間に移す）
SAVED = (2060., 330., 455.)                                       # 受け止めた船の真ん中
FOLKS = [(2300, 170, 0, 4), (2385, 330, 2, -8), (2270, 470, 1, 12), (2460, 220, 3, 20), (2440, 470, 0, -16), (2350, 60, 1, 30), (2540, 360, 2, 6)]
BOY, FOXY = (1790., -250.), (1745., -150.)


def bone(stem, motion, f, name):
    return POSE.get_bone_pose(POSE.get_anim_pose_at_time(check(u.load_asset(stem + motion), motion), f/30., u.AnimPoseEvaluationOptions()), name, WORLD)


def show():
    dim = {**kl.DIM, "sun": ((0, -15, 86), (1., .74, .50), 6.2), "fill": ((0, -24, 196), (.62, .70, 1.), 2.9), "sky": 1.25}
    s = kl.stage("WreckHermit", END, dim, "_Dim", 5200., pre="Hermit")
    seq, load, stem = s.seq, lambda p: check(u.load_asset(p), p), he.ROOT + "/AS_WreckHermit_"
    world = {a.get_actor_label(): a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    grade = world["Grade"]
    st = grade.settings
    for k, v in dict(bloom_intensity=.6, ambient_occlusion_radius=60., vignette_intensity=.35).items():
        st.set_editor_property("override_" + k, True)
        st.set_editor_property(k, v)
    grade.set_editor_property("settings", st)
    on = lambda a, b, v=1.: [(0, 0.), (max(.01, a-.5), 0.), (a, v), (b, v), (b+.5, 0.), (END, 0.)]
    gone = (0., 0., -9000.)

    def actor(name, mesh, prefix, parts, scale=1., bounds=2.5):
        """parts = (動き, 動きの何コマ目から, 場面のコマ, 前の動きと混ぜるコマ数, 速さ)"""
        a = s.spawn(u.SkeletalMeshActor, name)
        body = a.skeletal_mesh_component
        body.set_skeletal_mesh_asset(load(mesh))
        props(body, bounds_scale=bounds)
        t = seq.bind(a).add_track(u.MovieSceneSkeletalAnimationTrack)
        for i, (motion, off, start, blend, rate) in enumerate(parts):
            stop = parts[i+1][2]+parts[i+1][3] if i+1 < len(parts) else END
            sec = t.add_section()
            sec.set_row_index(i)
            sec.set_range(ak.fr(start).value, ak.fr(stop).value)
            sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
            p = sec.get_editor_property("params")
            speed = p.get_editor_property("play_rate")
            speed.set_fixed_play_rate(rate)
            props(p, animation=load(prefix + motion), start_frame_offset=u.FrameNumber(int(off*800)), play_rate=speed)
            sec.set_editor_property("params", p)
            over = parts[i+1][2] if i+1 < len(parts) else stop
            weight = ([(start, 0.), (start+blend, 1.)] if blend else [(start, 1.)]) + ([(over, 1.), (stop, 0.)] if over < stop else [])
            seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)
        return a

    def effect(name, asset, a, b, at, rot=None, scale=1., **knobs):
        n = s.spawn(u.NiagaraActor, name, at)
        c = n.niagara_component
        c.set_asset(load(asset if "/" in asset else f"{he.ROOT}/{asset}"))
        c.set_auto_activate(False)
        for k, v in knobs.items():
            c.set_variable_float("User." + k, v)
        if rot:
            n.set_actor_rotation(rot, False)
        n.set_actor_scale3d(u.Vector(scale, scale, scale))
        seq.fire(n, a, b)
        if HIT <= a < HEAL:                                        # 残った煙が、穴の寄りで黒を灰色に見せないように消す
            _, sec = seq.section(seq.bind(n), u.MovieSceneVisibilityTrack)
            sec.get_all_channels()[0].add_key(ak.fr(0), True)
            sec.get_all_channels()[0].add_key(ak.fr(HEAL), False)
        return n

    def lamp(name, at, color, keys, radius, spec=.3):
        c = s.spawn(u.PointLight, name, at).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, intensity_units=u.LightUnits.CANDELAS, attenuation_radius=radius, source_radius=60., specular_scale=spec, cast_shadows=False)
        c.set_light_color(u.LinearColor(*color, 1.))
        seq.number(c, "Intensity", "Intensity", keys, LINEAR)
        return c

    # ---- 場所
    dark = []
    world["Backdrop"].static_mesh_component.set_material(0, yo.existing("MI_HarborSky"))
    s.ground.set_actor_location(u.Vector(0, 0, -6000), False, False)
    sea = s.shape("Sea", yo.existing("SM_HarborSea"), yo.existing("M_HarborSea"))
    sea.set_actor_location(u.Vector(0, 0, WATER), False, False)
    props(sea.static_mesh_component, bounds_scale=1.5)
    dark += [world["Backdrop"].static_mesh_component, sea.static_mesh_component]
    dark += [s.shape(n, yo.existing("SM_Harbor" + n), yo.existing("M_Dusk" + n), shadow=n == "Town").static_mesh_component for n in ("Town", "Lamps")]
    cube, stone = load("/Engine/BasicShapes/Cube"), yo.existing("M_HarborStone")
    planks = yo.existing("M_Hermit_Wood")
    rng = random.Random(6)

    def put(name, mesh, mat, at, scale, rot=(0, 0, 0)):
        a = s.shape(name, mesh, mat, scale, True)
        a.set_actor_location_and_rotation(u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]), False, False)
        return a
    put("Quay", cube, stone, (QUAY+5000, 0, TOP-200), (100, 160, 4))
    put("QuayEdge", cube, stone, (QUAY+22, 0, TOP+4), (.5, 160, .16))
    for i, y in enumerate((-980, -560, 420, 860, 1300)):           # もやい杭
        put(f"Bollard{i+1}", yo.existing("SM_HarborPile"), planks, (QUAY+70, y, TOP-20), (1.25, 1.25, .9))
    for i, (x, y, k, h, yaw) in enumerate(((1900, -920, .8, .7, 12), (1985, -960, .7, .9, 40), (1930, -935, .5, .5, 70), (2700, 640, .9, .8, 5), (2790, 610, .7, .6, 30), (2660, -330, .8, .8, 50), (2110, 800, .8, .75, 20))):
        put(f"Crate{i+1}", yo.existing("SM_HarborCrate"), planks, (x, y, TOP+47*h if i != 2 else TOP+113), (k, k, h), (0, 0, yaw))
    # 桟橋。先の側の板は、錨が当たると飛び散る
    t_of = lambda a, a0: (a-a0)/30.
    for i in range(46):
        x = 690+i*20.4
        w, tilt = 1+rng.uniform(-.03, .03), (rng.uniform(-.5, .5), rng.uniform(-.5, .5), rng.uniform(-1, 1))
        c = put(f"Plank{i+1}", yo.existing("SM_HarborPlank"), planks, (x, PIER+rng.uniform(-5, 5), 62+rng.uniform(-.7, .7)), (1, w, 1), tilt)
        d = abs(x-850)
        if d < 190:
            a0, k = CRASH+d*.012, 1-d/260
            home, v = c.get_actor_location().to_tuple(), (rng.uniform(-1, 1)*260+(x-850)*1.6, rng.uniform(-1, 1)*420, (420+rng.uniform(0, 520))*k)
            spin = [rng.uniform(-420, 420) for _ in range(3)]

            def fly(a, a0=a0, home=home, v=v, spin=spin, tilt=tilt):
                t = max(0., t_of(a, a0))
                z = home[2]+v[2]*t-490*t*t
                wet = max(0., -(z-WATER))                          # 水に落ちたら、浮いて止まる
                t = min(t, next((q/60. for q in range(1, 150) if home[2]+v[2]*q/60.-490*(q/60.)**2 < WATER), 9.))
                return (home[0]+v[0]*t, home[1]+v[1]*t, WATER+2 if wet else z), u.Rotator(*[p+q*t for p, q in zip(tilt, spin)])
            seq.move(c, [0]+steps(int(a0)-1, int(a0)+52)+[END], fly, lambda a, w=w: (1, w, 1))
        else:
            sag = max(0., 1-(d-190)/160)*rng.uniform(.6, 1.2) if x > 850 else 1.
            rest = c.get_actor_location().to_tuple()
            seq.move(c, [0]+steps(CRASH-1, CRASH+10)+[END], lambda a, rest=rest, sag=sag, tilt=tilt: ((rest[0], rest[1], rest[2]-24*sag*min(1., max(0., (a-CRASH)/6))), u.Rotator(tilt[0]-9*sag*min(1., max(0., (a-CRASH)/6)), tilt[1], tilt[2])), lambda a, w=w: (1, w, 1))
    for i, (x, y) in enumerate([(x, PIER+e*96) for x in (720, 1020, 1280, 1520) for e in (1, -1)]):
        lean = (6, 10, 0) if x < 1000 else (0, 0, 0)
        put(f"Pile{i+1}", yo.existing("SM_HarborPile"), planks, (x, y, 30), (1, 1, 1. if x > 1000 else .8), lean)
    for e in (1, -1):
        put(f"Beam{(e+3)//2}", yo.existing("SM_HarborBeam"), planks, (1310, PIER+e*84, 50), (1, 1, 1))

    # ---- ヤドカリ
    hermit = actor("WreckHermit", he.ROOT + "/SK_WreckHermit", stem, [("Emerge", 0, EM, 0, 1.), ("AnchorSlam", SLAM_OFF, SLAM, 0, 1.), ("ThrowShip", THROW_OFF, THROW, 0, 1.), ("Idle", 0, FREE+70, 8, 1.), ("Defeat", 0, HIT, 2, 1.), ("Recover", HEAL_OFF, HEAL, 0, 1.)], bounds=2.)
    body = hermit.skeletal_mesh_component
    seq.move(hermit, [0, EM-.5, EM, THROW-.5, THROW, END], lambda a: (gone if a < EM else (0, 0, 0) if a < THROW else SHIFT, u.Rotator()), lambda a: (1, 1, 1))
    close = A["Recover"]["healed"]
    sane = [(0, 1.), (HEAL+close[0]["frame"]-HEAL_OFF, 1.), (HEAL+close[1]["frame"]-HEAL_OFF+12, 0.), (END, 0.)]
    for i, slot in enumerate(body.get_material_slot_names()):
        if str(slot) in ("M_Hermit_Shell", "M_Hermit_Wood", "M_Hermit_Sail", "M_Hermit_Eye"):
            seq.material(body, {"Corruption": sane}, i)
    rest = bone(stem, "Stand", 0, "ship")
    local = u.MathLibrary.inverse_transform_location(rest, u.Vector(*he.HOLE))

    def hole_at(motion, f, shift=SHIFT):
        p = u.MathLibrary.transform_location(bone(stem, motion, f, "ship"), local).to_tuple()
        return tuple(a+b for a, b in zip(p, shift))
    mist = effect("HoleMist", "NS_HermitMist", EM+60, HEAL-20, (0, 0, 0), Corruption=1., Size=1., Sink=1., Life=1.)
    mist.attach_to_component(body, "ship", *(u.AttachmentRule.SNAP_TO_TARGET,)*2, u.AttachmentRule.KEEP_WORLD, False)
    mist.set_actor_relative_transform(u.Transform(location=local, rotation=u.MathLibrary.inverse_transform_rotation(rest, u.Rotator())), False, False)
    mouth = hole_at("Idle", 60)
    u.log(f"HORO_HERMIT_TIMES em={EM} slam={SLAM} crash={CRASH} throw={THROW} grab={GRAB} free={FREE} shade={SHADE} come={COME} catch={CATCH} face={FACE} up={UP} dive={DIVE} hit={HIT} fall={FALL} heal={HEAL} eyes={EYES} calm={CALM} end={END} mouth={mouth}")

    # ---- 投げられる船。つかむ間の値は JSON の表（左右は反対にする）
    ship = A["ThrowShip"]["ship"]

    def held(f):
        f = min(max(f, 0.), ship["release"]["frame"])
        i = min(int(f), len(ship["center_cm"])-2)
        k = f-i
        p = [a+(b-a)*k for a, b in zip(ship["center_cm"][i], ship["center_cm"][i+1])]
        turns = []
        for r in (ship["rot_deg"][i], ship["rot_deg"][i+1]):
            x, y, z = (math.radians(v) for v in r)
            cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
            turns.append(u.MathLibrary.make_rot_from_xz(u.Vector(cy*cz, -cy*sz, -sy), u.Vector(cx*sy*cz+sx*sz, -(cx*sy*sz-sx*cz), cx*cy)))
        return [a+b for a, b in zip(he.side(p), SHIFT)], u.MathLibrary.r_lerp(turns[0], turns[1], k, True)
    loose, turned = held(109)
    safe = u.Rotator(roll=-7, pitch=5, yaw=90)
    push = lambda a: 46*math.exp(-(a-CATCH)*.22)*(1-math.exp(-(a-CATCH)*1.2)) if a > CATCH else 0.

    def boat_at(a):
        if a < GRAB:
            k = math.sin(a*.11)
            p, r = held(0)
            lift = 26*math.exp(-((a-EM-92)/14.)**2)
            return (p[0], p[1], p[2]-4+k*5+lift), u.MathLibrary.compose_rotators(u.Rotator(roll=math.sin(a*.09)*4+lift*.3), r)
        if a <= FREE:
            return held(a-THROW+THROW_OFF)
        if a < UP:
            k = min(1., (a-FREE)/(CATCH-FREE))
            p = [x+(y-x)*k for x, y in zip(loose, SAVED)]
            p[2] += 700*k*(1-k)
            r = u.MathLibrary.r_lerp(turned, safe, min(1., k*1.02), True)
            return (p[0]+push(a), p[1], p[2]-.3*push(a)+(6*math.sin((a-CATCH)*.16) if a > CATCH else 0.)), r
        return (1180, 1330, 88+math.sin(a*.1)*4), u.Rotator(roll=math.sin(a*.08)*4, yaw=74)      # 助けた船は、港の水の上へ
    boat = s.shape("Boat", yo.existing("SM_HarborBoat"), yo.existing("M_Hermit_Wood"), shadow=True)
    boat.static_mesh_component.set_material(0, yo.existing("M_Hermit_Wood"))
    for i, m in enumerate(yo.existing("SM_HarborBoat").get_editor_property("static_materials")):
        boat.static_mesh_component.set_material(i, m.material_interface)
    seq.move(boat, steps(0, END), boat_at, lambda a: (1, 1, 1))
    spare = s.shape("Boat2", yo.existing("SM_HarborBoat"), yo.existing("M_Hermit_Wood"), (.8,)*3, shadow=True)   # もやった、ほかの船
    for i, m in enumerate(yo.existing("SM_HarborBoat").get_editor_property("static_materials")):
        spare.static_mesh_component.set_material(i, m.material_interface)
    seq.move(spare, [i*3 for i in range(END//3+1)], lambda a: ((1420, -820, 82+math.sin(a*.09+2)*5), u.Rotator(roll=math.sin(a*.08+1)*5, yaw=83)), lambda a: (.8,)*3)

    # ---- 翼龍。下から飛びこみ、船を前足で受け止める → 空の高い所から、穴へ急降下 → 岸に立つ
    hands = [bone(DRAGON + "AS_Yokuryu_", "AkatsukiOtoshi", 100, n).translation for n in ("hand_l", "hand_r")]
    hold = [(a+b)/2 for a, b in zip(hands[0].to_tuple(), hands[1].to_tuple())]
    stand = (SAVED[0]+hold[1]+74, SAVED[1], SAVED[2]-hold[2]-26)
    strike = bone(DRAGON + "AS_Yokuryu_", "AkatsukiOtoshi", 142, "hand_l").translation.to_tuple()
    low = (mouth[0], mouth[1]-strike[1]-24, mouth[2]-strike[2])
    ahead = ak.curve([(119, 0.), (126, 120.), (143, 770.)])
    dragon = actor("Yokuryu", DRAGON + "SK_Yokuryu", DRAGON + "AS_Yokuryu_", [("AkatsukiOtoshi", 78, COME, 0, 14/13.), ("AkatsukiOtoshi", 92, CATCH, 0, 22/(UP-CATCH)), ("AkatsukiOtoshi", 142.5-(HIT-UP), UP, 0, 1.), ("Idle", 0, HIT+4, 0, 1.)], bounds=3.)
    frame = lambda a: 142.5-(HIT-a)
    come = ak.curve([(COME, 1.), (CATCH-3, .12), (CATCH, 0.), (END, 0.)])

    def dragon_at(a):
        if a < COME or HIT+4 <= a < CALM:
            return gone, u.Rotator()
        if a < UP:
            k = come(a)
            return (stand[0]+push(a)+420*k, stand[1]-1250*k, stand[2]-120*k+(6*math.sin((a-CATCH)*.16) if a > CATCH else 0.)), u.Rotator(roll=0, pitch=0, yaw=90+38*k)
        if a < HIT+4:
            return (low[0], low[1]-770+ahead(min(143, max(119, frame(a)))), low[2]), u.Rotator()
        return (1700, 130, TOP), u.Rotator(yaw=80)
    seq.move(dragon, steps(0, END), dragon_at, lambda a: (1, 1, 1))
    flesh = dragon.skeletal_mesh_component
    seq.material(flesh, {"Glow": [(0, 1.6), (COME, 10.), (CATCH, 16.), (UP, 8.), (HIT, 8.), (CALM, 1.6), (END, 1.6)]}, flesh.get_material_index("M_EyeIris"))
    fire = s.spawn(u.NiagaraActor, "WingFire")
    fire.niagara_component.set_asset(load(DRAGON + "NS_YokuryuFire"))
    snap = (u.AttachmentRule.SNAP_TO_TARGET,)*3
    fire.attach_to_component(flesh, "", *snap, False)
    trail = effect("Trail", DRAGON + "NS_YokuryuTrail", DIVE, HIT, (0, 0, 0))
    trail.attach_to_component(flesh, "", *snap, False)
    for n in ("Trail", "Impact", "After"):                         # 初めて描くときの引っかかりをなくす
        effect("Warm" + n, DRAGON + "NS_Yokuryu" + n, 0, 3, (0, -3000, -4000))
    side = u.Rotator(roll=90)                                      # 噴き出す上向きを、穴の外（-Y）へ倒す
    if u.MathLibrary.get_up_vector(side).y > 0:
        side = u.Rotator(roll=-90)
    effect("Impact", DRAGON + "NS_YokuryuImpact", HIT, HIT+2.5, (mouth[0], mouth[1]-30, mouth[2]), side, 1.15)
    effect("After", DRAGON + "NS_YokuryuAfter", HIT+2, FALL+14, (mouth[0], mouth[1]-10, mouth[2]-60), None, .8)
    effect("HullBits", "NS_HermitWood", HIT, HIT+6, (mouth[0], mouth[1]-40, mouth[2]), side, 1., Burst=.9, Rate=0., Size=1.1)

    # 夜明けのような光。受け止めた所で一気に明るくなる
    dawn = [(0, 0.), (COME, 0.), (CATCH-1, .25), (CATCH+4, 1.45), (UP, 1.25), (HIT, .85), (HIT+3, 1.1), (FALL+30, .30), (CALM, .16), (END, .12)]
    night = [(0, .06), (OPEN, .06), (EM+60, .34), (SHADE, .42), (CATCH-2, .42), (CATCH+4, 0.), (HIT+4, 0.), (HEAL, .16), (END, .46)]
    for c in dark:
        seq.material(c, {"Night": night} | ({} if c.get_owner().get_actor_label() in ("Lamps", "Town") else {"Dawn": dawn}))
    lamp("Dawn", (SAVED[0]+330, SAVED[1]-60, 980), (1., .50, .20), [(0, 0.), (COME, 0.), (CATCH-1, 150.), (CATCH+4, 760.), (UP, 700.), (UP+.5, 0.), (END, 0.)], 6000.)
    lamp("DawnFront", (SAVED[0]-260, SAVED[1]-560, 560), (1., .56, .26), [(0, 0.), (CATCH-1, 0.), (CATCH+4, 50.), (UP, 50.), (UP+.5, 0.), (END, 0.)], 1500.)
    lamp("DiveGlow", (mouth[0]-60, mouth[1]-700, mouth[2]+380), (1., .46, .16), [(0, 0.), (UP-.5, 0.), (UP, 330.), (HIT-2, 420.), (HIT+1, 1100.), (HIT+6, 500.), (FALL+30, 60.), (HEAL, 0.), (END, 0.)], 4200.)
    lamp("EyeLight", (SHIFT[0]+680, SHIFT[1]-330, 360), (1., .80, .62), [(0, 0.), (EYES-.5, 0.), (EYES, 58.), (CALM, 58.), (CALM+1, 14.), (END, 14.)], 900.)
    for name, keys in (("Sun", [(0, 1.), (OPEN, 1.), (EM+60, .78), (SHADE-.5, .74), (SHADE, 1.05), (COME, .8), (CATCH, .8), (CATCH+4, 1.25), (HIT, 1.2), (HEAL, .95), (END, .5)]), ("Fill", [(0, 1.), (CATCH, 1.), (CATCH+4, .7), (HEAL, 1.2), (END, 1.2)]), ("Sky", [(0, 1.), (END, .62)])):
        c = s.lights[name]
        base = c.get_editor_property("intensity")
        seq.number(c, "Intensity", "Intensity", [(a, v*base) for a, v in keys], LINEAR)
    # 影の落ちるカットだけ、日を船のうしろの高い所へ移す
    aim = u.MathLibrary.find_look_at_rotation(u.Vector(*[x+(y-x)*.78 for x, y in zip(loose, SAVED)]) + u.Vector(0, 0, 120), u.Vector(2370, 300, TOP))
    seq.move(s.lights["Sun"].get_owner(), [0, SHADE-.5, SHADE, COME-.5, COME, END], lambda a: ((0, 0, 900), aim if SHADE <= a < COME else u.Rotator(pitch=-15, yaw=86)))

    # ---- 海。穴、波、泡
    water = sea.static_mesh_component
    seq.material(water, {"Hole": [(0, 0.), (OPEN, 0.), (OPEN+12, 330.), (EM+34, 560.), (EM+78, 560.), (EM+106, 0.), (END, 0.)],
                         "Foam": [(0, 0.), (EM+70, .2), (EM+100, 1.), (THROW-.5, 1.), (THROW, .8), (END, .6)],
                         "Ring": [(0, 0.), (EM+36, 250.), (EM+37, 300.), (EM+96, 2100.), (EM+97, 250.), (EM+98, 300.), (EM+158, 2100.), (CRASH-.5, 2100.), (CRASH, 60.), (THROW-.5, 900.), (THROW, 2600.), (HIT+62, 2600.), (HIT+66, 200.), (HEAL+10, 1900.), (END, 2600.)],
                         "Swell": [(0, 0.), (EM+34, 0.), (EM+42, 62.), (EM+80, 40.), (EM+96, 0.), (EM+100, 0.), (EM+106, 52.), (EM+156, 0.), (CRASH-.5, 0.), (CRASH+1, 55.), (THROW-.5, 20.), (THROW, 0.), (HIT+66, 0.), (HIT+70, 46.), (HEAL+8, 0.), (END, 0.)],
                         })
    splashes = [(EM+10, (360, 190, 20), .9, .9), (EM+12, (300, -240, 20), .6, .8), (EM+34, (620, 160, 20), 1., 1.2), (EM+46, (160, -260, 10), .8, 1.3), (EM+50, (-300, 120, 10), .9, 1.5), (EM+58, (330, 60, 10), .7, 1.2),
                (EM+70, (-420, -200, 10), .8, 1.3), (EM+104, (120, -330, 15), 1., 1.3), (EM+106, (380, 240, 15), .8, 1.1), (EM+90, (QUAY-40, -300, 30), .8, 1.0), (EM+92, (QUAY-40, 300, 30), .7, .9), (EM+91, (QUAY-40, -900, 30), .7, .9),
                (CRASH, (845, 70, 20), 1.3, 1.5), (CRASH+1, (760, -60, 20), .9, 1.2), (CRASH+2, (930, 200, 20), .8, 1.1)]
    splashes += [(EM+e["frame"], tuple(bone(stem, "Emerge", e["frame"], e["bone"]).translation.to_tuple()[:2]) + (15,), .5, .9) for e in A["Emerge"]["footsteps"][:6]]
    splashes += [(HIT+e, (x+SHIFT[0], y+SHIFT[1], 15), b, z) for e, x, y, b, z in ((18, 330, -230, .6, .9), (23, 340, 280, .6, .9), (58, 611, 120, .8, 1.), (66, 120, -330, 1.1, 1.4), (67, -260, -260, .9, 1.3), (67, 330, 60, .8, 1.1))]
    for i, (a, at, burst, size) in enumerate(splashes):
        effect(f"Splash{i+1}", "NS_HermitSplash", a, a+8, at, None, 1., Burst=burst, Rate=0., Size=size)
    for i, (d, off) in enumerate(((GRAB+6, (700, 30)), (GRAB+12, (770, 90)))):                  # 持ち上げた船からたれる水
        effect(f"Drip{i+1}", "NS_HermitSplash", d, d+8, (SHIFT[0]+off[0], SHIFT[1]+off[1], 20), None, 1., Burst=.45, Rate=0., Size=.9)
    effect("PierBits", "NS_HermitWood", CRASH, CRASH+8, (845, 60, 50), None, 1., Burst=1.4, Rate=0., Size=1.3)
    for i in range(1):
        effect(f"HealAsh{i+1}", oo.ROOT + "/NS_UroAshPuff", HEAL+44, HEAL+50, tuple(a+b for a, b in zip(hole_at("Recover", HEAL_OFF+44), (0, -14, 0))), side, 1.2, Burst=1., Rate=0., Size=2.)

    # ---- 港の者たち。影に気づいて身をすくめ、受け止められると見上げる
    for i, (x, y, kind, yaw) in enumerate(FOLKS):
        c = s.shape(f"Folk{i+1}", yo.existing(f"SM_HarborFolk{kind+1}"), yo.existing("M_HarborFolk"), shadow=True)
        ph = i*1.7
        fear = ak.curve([(0, 0.), (SHADE+6, .2), (SHADE+20, 1.), (CATCH+6, 1.), (CATCH+24, -.35), (END, -.1)])

        def crowd(a, x=x, y=y, yaw=yaw, ph=ph, fear=fear):
            k, run = fear(a), 1-min(1., max(0., (a-SHADE)/16))
            shake = max(0., k)*math.sin(a*2.3+ph)*1.6
            hop = abs(math.sin(a*.42+ph))*9*run
            return (x-130*run+shake, y+34*run*math.sin(ph), TOP+hop), u.Rotator(pitch=-9*k if k > 0 else -14*k, yaw=180+yaw*(1-run)-175*run*(a < SHADE+14), roll=shake)
        seq.move(c, [0]+steps(SHADE, CATCH+30)+[i2 for i2 in range(CATCH+32, END, 8)], crowd, lambda a, k=fear: (1+.10*max(0., k(a)), 1+.10*max(0., k(a)), 1-.22*max(0., k(a))))

    # ---- ユウと子狐。岸の端で海を見ている
    size = ld.SIZE
    yuu = actor("Yuu", YUU + "SK_YuuStandIn", YUU + "AS_YuuStandIn_", [("Idle", 0, 0, 0, 1.)])
    lean = ak.curve([(0, 0.), (EM+30, 0.), (EM+50, 7.), (RISE+60, 10.), (HEAL, 4.), (END, 0.)])
    sign = 1 if u.MathLibrary.get_up_vector(u.Rotator(roll=10)).y < 0 else -1
    seq.move(yuu, steps(0, END), lambda a: ((*BOY, TOP), u.Rotator(roll=-sign*lean(a), yaw=90-6)), lambda a: (size,)*3)
    fox = actor("Kogitsune", FOX + "SK_Kogitsune", FOX + "AS_Kogitsune_", [("Idle", 0, 0, 0, 1.)])
    seq.move(fox, [0, END], lambda a: ((*FOXY, TOP), u.Rotator(yaw=90+8)), lambda a: (1, 1, 1))

    # ---- カメラ
    closed = hole_at("Recover", 40)
    look0, look1 = ([a+b for a, b in zip(bone(stem, "Recover", HEAL_OFF+f-HEAL, "eye_l").translation.to_tuple(), SHIFT)] for f in (EYES+6, CALM-6))
    shots = [
        (0, [(0, (2370, -500, 350), (1000, 20, 40), 50, 0), (EM+26, (2340, -490, 335), (900, 20, 60), 49, 0), (RISE, (2320, -480, 312), (820, 20, 130), 49, 0)]),
        (RISE, [(RISE, (1010, -640, 74), (120, -20, 330), 66, -3), (RISE+44, (990, -620, 70), (150, 0, 400), 66, -3), (SLAM, (975, -600, 68), (190, 20, 450), 65, -3)]),
        (SLAM, [(SLAM, (1420, -330, 120), (420, 60, 480), 62, 4), (CRASH-6, (1400, -320, 112), (430, 60, 470), 61, 4), (CRASH, (1400, -320, 110), (640, 60, 230), 62, 3), (THROW, (1420, -330, 112), (690, 60, 210), 61, 2)]),
        (THROW, [(THROW, (1480, -420, 250), (520, 480, 250), 60, 0), (GRAB+8, (1470, -400, 244), (500, 480, 300), 60, 0), (FREE, (1440, -370, 220), (330, 560, 560), 64, 0), (SHADE, (1430, -360, 214), (900, 560, 800), 68, -3)]),
        (SHADE, [(SHADE, (2045, -60, 226), (2385, 300, 92), 58, 0), (COME, (2060, -44, 214), (2390, 302, 100), 56, 0)]),
        (COME, [(COME, (3120, 40, 176), (2150, 330, 350), 64, 0), (CATCH, (3110, 46, 174), (2150, 330, 356), 64, 0), (FACE, (3060, 76, 166), (2150, 330, 372), 62, 0)]),
        (FACE, [(FACE, (1880, -560, 330), (2200, 300, 500), 66, 4), (UP, (1950, -470, 350), (2205, 300, 520), 64, 4)]),
        (UP, [(UP, (low[0]+620, low[1]-1500, low[2]+330), (low[0], low[1]-740, low[2]+900), 56, -6), (DIVE, (low[0]+590, low[1]-1440, low[2]+320), (low[0], low[1]-740, low[2]+900), 54, -6)]),
        (DIVE, [(DIVE, (mouth[0]+980, mouth[1]-800, mouth[2]-180), (mouth[0]+20, mouth[1]-620, mouth[2]+520), 80, 6), (HIT-10, (mouth[0]+960, mouth[1]-780, mouth[2]-170), (mouth[0]+20, mouth[1]-420, mouth[2]+330), 76, 5), (HIT-4, (mouth[0]+810, mouth[1]-610, mouth[2]-160), (mouth[0]+40, mouth[1]-200, mouth[2]+70), 66, 4), (FALL, (mouth[0]+800, mouth[1]-600, mouth[2]-150), (mouth[0]+60, mouth[1]-140, mouth[2]+10), 62, 3)]),
        (FALL, [(FALL, (1480, -560, 300), (160, 430, 270), 54, 0), (HEAL, (1420, -500, 250), (180, 440, 220), 52, 0)]),
        (HEAL, [(HEAL, (closed[0]+150, closed[1]-520, closed[2]+46), closed, 46, 0), (EYES, (closed[0]+120, closed[1]-440, closed[2]+36), closed, 43, 0)]),
        (EYES, [(EYES, (look0[0]+230, look0[1]-120, look0[2]+14), (look0[0], look0[1]+28, look0[2]-4), 42, 0), (CALM, (look1[0]+214, look1[1]-112, look1[2]+10), (look1[0], look1[1]+28, look1[2]-2), 40, 0)]),
        (CALM, [(CALM, (2420, -600, 196), (900, 190, 210), 52, 0), (END, (2500, -630, 214), (900, 190, 214), 52, 0)]),
    ]
    film.film(s, shots, [(EM+34, 9., .16), (EM+76, 5., .25), (EM+84, 6., .2), (EM+104, 12., .14), (CRASH, 26., .17), (GRAB, 5., .3), (CATCH, 20., .2), (HIT, 34., .16), (HIT+58, 8., .25), (HIT+66, 14., .16)], None, END)
    s.finish()


def main():
    with he.home():
        show()
    u.log("HORO_HERMIT_SCENE_OK")


if __name__ == "__main__":
    main()
