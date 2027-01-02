"""霧のクラゲを見せる場面 L_Kurage を作り直す。build_kurage_lookdev.py のあとに動かす（rebuild_kurage.py が順に動かす）。

2章の港の外れ。霧が急に濃くなる → しゃべり続ける子狐の後ろに、クラゲが音もなく浮かび出る → 開いて閉じる → 子狐が跳びのき、触手が空を切る
→ 芯の割れ目が見える → 子狐の風の刃が割れ目に当たる → 灰になって崩れ、霧が晴れて光が差す → 子狐が得意そうに見る（16秒）
時間は場面の初めからのコマ（30fps）。クラゲは原点で +Y を向き、子狐とユウは +Y の側にいる。-Y は海。子狐、ユウの人形、大猪、猟犬の部品は読むだけで使う。
"""
import json
import math
import random
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import import_kogitsune as ko
import import_kurage as ku
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look
import build_ooinoshishi_scene as film
import build_kogitsune_lookdev as kl
import build_kurage_lookdev as ld

check, props, steps, LINEAR, ANIM = yo.check, yo.props, ak.steps, ak.LINEAR, ku.ANIM
FOX = json.loads((yo.PROJECT / "SourceArt/kogitsune/anim_kogitsune_events.json").read_text(encoding="utf-8"))
E = {n: ANIM[n].get("events", {}) for n in ANIM}
POSE, WORLD = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
YUU, HOUND = "/Game/Horo/Ishigame/", "/Game/Horo/Ryoken"

RISE, CLOSE = 64, 190                                             # クラゲが霧から出始める、開いて閉じる
LASH = CLOSE + ANIM["Close"]["frames"]
MISS = LASH + ANIM["Miss"]["starts_from"]["frame"]
LOOK = MISS + 8                                                   # 割れ目の寄り
STRIKE = MISS + 38                                                # 子狐が風の刃を出し始める
CUT = STRIKE + FOX["WindSickle"]["release"]["frame"]              # 刃が尾から離れる
HIT = CUT + 8
FALL = HIT + 15                                                   # 崩れ始める
PROUD = FALL + 92
END = PROUD + 46
DODGE = LASH + E["Lash"]["hit_start"] + 3 - FOX["Dodge"]["events"]["land"]          # 触手が来る直前に着地する
SPOT, LEAP, AIM = (8., 148.), FOX["Dodge"]["actor_move"]["cm"], (2., 292.)          # しゃべる所、跳ぶ長さ、刃を出す所
DROP = 26.                                                        # 襲う間は低く下りる
BOY = (-98., 372.)
ROOT = (.035, .075, 2.2)                                              # 触手の根元のかけら。大きさ（小、大）、ばらつき cm


def bone(stem, motion, frame, name):
    clip = check(u.load_asset(f"{stem}{motion}"), motion)
    return POSE.get_bone_pose(POSE.get_anim_pose_at_time(clip, frame/30., u.AnimPoseEvaluationOptions()), name, WORLD).translation


def show():
    s = kl.stage("Kurage", END, {**kl.NOON, "Horizon": (.50, .60, .68), "Zenith": (.20, .34, .52), "Ridge": (.24, .32, .38), "Dark": (.050, .050, .052), "Light": (.165, .160, .150), "sun": ((0, -50, -128), (1., .94, .84), 2.7)}, "_Port", 2400., pre="Kurage")
    seq = s.seq
    jelly_mesh, fox_mesh = yo.existing("SK_Kurage"), check(u.load_asset(ko.ROOT + "/SK_Kogitsune"), "SK_Kogitsune")
    stem, fox_stem = yo.ROOT + "/AS_Kurage_", ko.ROOT + "/AS_Kogitsune_"

    def actor(name, mesh, prefix, parts):
        """parts = (動き, 動きの何コマ目から, 場面のコマ, 前の動きと混ぜるコマ数)"""
        a = s.spawn(u.SkeletalMeshActor, name)
        body = a.skeletal_mesh_component
        body.set_skeletal_mesh_asset(mesh)
        props(body, bounds_scale=2.5)
        t = seq.bind(a).add_track(u.MovieSceneSkeletalAnimationTrack)
        for i, (motion, off, start, blend) in enumerate(parts):
            stop = parts[i+1][2]+parts[i+1][3] if i+1 < len(parts) else END
            sec = t.add_section()
            sec.set_row_index(i)
            sec.set_range(ak.fr(start).value, ak.fr(stop).value)
            sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
            p = sec.get_editor_property("params")
            props(p, animation=check(u.load_asset(prefix + motion), motion), start_frame_offset=u.FrameNumber(int(off*800)))
            sec.set_editor_property("params", p)
            over = parts[i+1][2] if i+1 < len(parts) else stop
            weight = ([(start, 0.), (start+blend, 1.)] if blend else [(start, 1.)]) + ([(over, 1.), (stop, 0.)] if over < stop else [])
            seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)
        return a

    def effect(name, asset, a, b, at, rot=None, **knobs):
        n = s.spawn(u.NiagaraActor, name, at)
        c = n.niagara_component
        c.set_asset(check(u.load_asset(asset if "/" in asset else f"{yo.ROOT}/{asset}"), asset))
        c.set_auto_activate(False)
        for k, v in knobs.items():
            c.set_variable_float("User." + k, v)
        if rot:
            n.set_actor_rotation(rot, False)
        seq.fire(n, a, b)
        return n

    # ---- クラゲ。海の上の霧の奥から、音もなく近づく
    jelly = actor("Kurage", jelly_mesh, stem, [("Float", 0, 0, 0), ("Close", 0, CLOSE, 8), ("Lash", 0, LASH, 0), ("Miss", 0, MISS, 0), ("Hit", 0, HIT, 4), ("Crumble", 0, FALL, 5)])
    come = ak.curve([(RISE, 0.), (RISE+44, .72), (CLOSE-6, 1.), (END, 1.)])
    low = ak.curve([(0, 0.), (CLOSE, 0.), (CLOSE+16, 1.), (HIT, 1.), (FALL+6, 0.), (END, 0.)])

    def jelly_at(a):
        k = come(a)
        return (70.*(1-k), -760.*(1-k), (-70.*(1-k) - DROP*low(a)) if RISE <= a < FALL+104 else -3000.)
    seq.move(jelly, [0, RISE-.5]+steps(RISE, END), lambda a: (jelly_at(a), u.Rotator(yaw=-6.*(1-come(a)))), lambda a: (1, 1, 1))
    weak = [(0, 0.), (MISS+E["Miss"]["weak_start"]-6, 0.), (MISS+E["Miss"]["weak_start"], 1.), (HIT, 1.), (HIT+5, 0.), (END, 0.)]
    # 初めは体が霧に溶けていて、黒い穴の列だけが近づいてくる
    ld.knobs(s, jelly.skeletal_mesh_component, Crumble=[(0, 0.), (FALL, 0.), (END, float(END-FALL))], Weak=weak, Shroud=[(0, 1.), (RISE+40, 1.), (RISE+62, .72), (RISE+92, .0), (END, 0.)])
    ld.mist(s, jelly, (1, 2, 3, 10, 11), RISE, FALL)
    inside = lambda motion, f, name, a: tuple(x+y for x, y in zip(bone(stem, motion, f, name).to_tuple(), jelly_at(a)))
    core = inside("Miss", HIT-MISS, "core", HIT)
    pod = tuple(c+(t-c)*.55 for c, t in zip(core, inside("Miss", HIT-MISS, "tentacle_1_01", HIT)))
    u.log(f"HORO_KURAGE_CORE core={core} pod={pod} dodge={DODGE} lash={LASH} miss={MISS} strike={STRIKE} hit={HIT} fall={FALL} proud={PROUD} end={END}")

    # ---- 子狐。跳んだあと、寄りの間に向きを変える
    back = LOOK + 12
    fox = actor("Kogitsune", fox_mesh, fox_stem, [("Talk", 0, 0, 0), ("Dodge", 0, DODGE, 5), ("Idle", 0, back, 0), ("WindSickle", 0, STRIKE, 4), ("Idle", 0, STRIKE+54, 5), ("JumpDown", FOX["JumpDown"]["events"]["up"]-4, PROUD, 0)])
    hop = FOX["Dodge"]["actor_move"]
    leap = lambda a: min(1., max(0., (a-DODGE-hop["start"])/(hop["end"]-hop["start"])))

    def fox_at(a):
        if a < back:
            return (SPOT[0], SPOT[1]+LEAP*leap(a), 0), u.Rotator()
        return (*AIM, 0), u.Rotator(yaw=180 if a < PROUD else 94)
    seq.move(fox, steps(0, END), fox_at, lambda a: (1, 1, 1))

    # ---- ユウ。クラゲに気づいて、のけぞる
    size = ld.SIZE
    yuu = actor("Yuu", check(u.load_asset(YUU + "SK_YuuStandIn"), "SK_YuuStandIn"), YUU + "AS_YuuStandIn_", [("Idle", 0, 0, 0)])
    lean = ak.curve([(0, 0.), (CLOSE-30, 0.), (CLOSE+8, 9.), (MISS+10, 12.), (HIT, 4.), (FALL+50, 0.), (END, 0.)])
    sign = 1 if u.MathLibrary.get_up_vector(u.Rotator(roll=10)).y < 0 else -1
    seq.move(yuu, steps(0, END), lambda a: ((*BOY, 0), u.Rotator(roll=-sign*lean(a), yaw=180+18)), lambda a: (size,)*3)

    # ---- 風の刃
    blade = s.shape("Sickle", check(u.load_asset(ko.ROOT + "/SM_WindSickle"), "SM_WindSickle"), check(u.load_asset(ko.ROOT + "/M_WindSickle"), "M_WindSickle"))
    start = (AIM[0]-4, AIM[1]-FOX["WindSickle"]["release"]["tail_tip_cm"][0]-8, 56.)
    way = u.Vector(*[b-a for a, b in zip(start, pod)])
    turn = u.MathLibrary.make_rot_from_x(way)
    k = lambda a: min(1., max(0., (a-CUT)/(HIT-CUT)))
    seq.move(blade, [0]+steps(CUT-1, HIT+2), lambda a: (tuple(p+(q-p)*k(a) for p, q in zip(start, pod)) if CUT-1 < a < HIT+1 else (0, 0, -3000), u.Rotator(roll=48, pitch=turn.pitch, yaw=turn.yaw)), lambda a: (.42+.58*min(1., k(a)*2),)*3)
    seq.material(blade.static_mesh_component, {"Show": [(0, 0.), (CUT-.5, 0.), (CUT+1, 1.), (HIT, 1.), (HIT+1, 0.), (END, 0.)]})

    # 羽は1枚ずつ置いて動かす。粒（NS_FoxFeathers）は、出た最初の1コマが黒く見えるため
    rng, plume = random.Random(5), check(u.load_asset(ko.ROOT + "/SM_FoxFeather"), "SM_FoxFeather")
    feather_mat = check(u.load_asset(ko.ROOT + "/M_FoxFeather"), "M_FoxFeather")
    for i in range(11):
        a0, at, push = (DODGE+hop["start"]+2+i*.7, (SPOT[0], SPOT[1]+20, 44), (0, 30)) if i < 6 else (CUT+(i-6)*.8, start, (0, -130))
        a0 = round(a0*2)/2
        v = (rng.uniform(-70, 70)+push[0], rng.uniform(-50, 60)+push[1], rng.uniform(50, 130))
        ph, tilt, big = rng.uniform(0, 6.28), rng.uniform(-60, 60), rng.uniform(.9, 1.5)
        life = 55 if i < 6 else 48
        c = s.shape(f"Feather{i+1}", plume, feather_mat)

        def drift(a, a0=a0, at=at, v=v, ph=ph, tilt=tilt, life=life):
            if not a0 <= a <= a0+life:
                return (at[0], at[1], -3000.), u.Rotator()
            t = (a-a0)/30.
            g = (1-math.exp(-2.6*t))/2.6
            sway = math.sin(t*5.5+ph)
            return (at[0]+v[0]*g+sway*9*min(1, t*2), at[1]+v[1]*g+math.cos(t*4.1+ph)*6*min(1, t*2), max(2., at[2]+v[2]*g-34*t)), u.Rotator(roll=sway*55, pitch=tilt+math.cos(t*5.5+ph)*35, yaw=ph*57+t*60)
        seq.move(c, [0]+steps(a0-.5, min(END, a0+life+.5)), drift, lambda a, a0=a0, big=big, life=life: (big*max(.01, min(1., (a-a0+.5)/2, (a0+life-a)/8)),)*3)

    # ---- 当たりと、崩れ
    effect("HitAsh", "NS_KurageHit", HIT, HIT+8, pod, u.Rotator(pitch=12, yaw=90), Burst=.8, Rate=0., Size=.42)
    effect("HitBack", "NS_KurageHit", HIT+1, HIT+9, pod, u.Rotator(pitch=20, yaw=-90), Burst=.6, Rate=0., Size=.42)
    last = ANIM["Crumble"]["frames"]-1
    for part in ku.EVENTS["Crumble"]["order"]:
        f = part["frame"]
        name = part["part"]
        if name == "film":
            continue
        bones = part["bones"] if name.startswith("plate") else ["core"] if name == "core" else [f"tentacle_{i}_{j:02}" for i in range(1, 8) for j in (2, 5)]
        for j, b in enumerate(bones):
            for d in ((4, 12) if name != "tentacles" else (4+j % 7*2,)):
                p = bone(stem, "Crumble", min(last, f+d), b).to_tuple()
                effect(f"Ash_{b}_{d}", "NS_KurageCrumble", FALL+f+d, FALL+f+d+8, (p[0], p[1], max(6., p[2])), Burst=.9 if name != "tentacles" else .4, Rate=0., Size=1.1 if name == "core" else .85)
        if name.startswith("plate"):
            p = bone(stem, "Crumble", part["land"], bones[1]).to_tuple()
            effect(f"Land_{name}", "NS_KurageLand", FALL+part["land"], FALL+part["land"]+8, (p[0], p[1], 4), Burst=.8, Rate=0., Size=1.2)
    mound = check(u.load_asset(HOUND + "/SM_HoundAshPile"), "pile")
    heap = check(yo.existing("M_KurageAshPile"), "pile")
    for i, (x, y, w, h, yaw, a0) in enumerate(((2, 6, .95, .8, 20, 80), (-34, -16, .6, .5, 140, 62), (40, 22, .55, .45, 260, 66))):
        c = s.shape(f"AshPile{i+1}", mound, heap)
        grow = lambda a, a0=a0: max(.001, 1-(1-min(1., max(0., (a-FALL-a0)/24)))**2)
        seq.move(c, [0]+steps(FALL+a0-1, min(END, FALL+a0+25)), lambda a, x=x, y=y, yaw=yaw, h=h, g=grow: ((x, y, -1.5-4*h*g(a)), u.Rotator(yaw=yaw)), lambda a, w=w, h=h, g=grow: (w*(.35+.65*g(a)), w*(.35+.65*g(a)), h*g(a)))

    # 割れ目の寄りの間だけ、触手の上の切り口を、ゆれに付いて動く灰のかけらで隠す
    crumb, pale = check(u.load_asset(oo.ROOT + "/SM_BoarStone"), "SM_BoarStone"), look.instance("MI_KurageRoot", check(u.load_asset(oo.ROOT + "/M_Boar_Stone"), "stone"), dict(Dark=(.030, .031, .033), Light=(.125, .128, .132), Dust=(.15, .153, .157), Chip=(.18, .183, .187)))
    rng = random.Random(11)
    for i in range(1, 8):
        clip = POSE.get_anim_pose_at_time(check(u.load_asset(stem + "Miss"), "Miss"), (LOOK-MISS)/30., u.AnimPoseEvaluationOptions())
        root, heart = (POSE.get_bone_pose(clip, n, WORLD) for n in (f"tentacle_{i}_01", "core"))
        inward = u.MathLibrary.inverse_transform_location(root, heart.translation + u.Vector(0, 0, -9)).to_tuple()
        for j in range(8):
            c = s.shape(f"Root{i}_{j+1}", crumb, pale)
            c.attach_to_component(jelly.skeletal_mesh_component, f"tentacle_{i}_01", *(u.AttachmentRule.KEEP_RELATIVE,)*3, False)
            k, turned = rng.uniform(ROOT[0], ROOT[1]), u.Rotator(*[rng.uniform(0, 360) for _ in range(3)])
            at = [v*max(0., j-1)*.034 + rng.uniform(-ROOT[2], ROOT[2]) for v in inward]      # 切り口から、芯へ向かって散らす
            seq.move(c, [0, LOOK-.5, LOOK, STRIKE-.5, STRIKE, END], lambda a, at=at, turned=turned: (at, turned), lambda a, k=k: (k, k*.55, k*.8) if LOOK <= a < STRIKE else (.0001,)*3)

    # ---- 霧と光
    clear = FALL + 40
    ld.fog(s, [(0, .55), (24, .70), (RISE, 2.3), (CLOSE-50, 1.9), (CLOSE-8, 1.15), (LASH, .70), (STRIKE, .42), (HIT, .42), (FALL+20, .42), (clear+40, .10), (END, .05)])
    for i, (x, y, z, b) in enumerate(((260, -160, 90, CLOSE-60), (-240, -260, 110, CLOSE-60), (40, -420, 130, CLOSE-30), (-420, 160, 80, CLOSE-60), (420, 220, 70, CLOSE-60))):
        n = effect(f"FogBank{i+1}", "NS_KurageFog", 6+i*4, b, (x, y, z), u.Rotator(yaw=40*i), Burst=0., Rate=1., Size=1.)
        n.niagara_component.set_editor_property("translucency_sort_priority", 10)      # クラゲの透けるふちより後に描き、ふちだけが霧の手前に浮くのを防ぐ
    day = lambda a0, b0: [(0, a0), (RISE, b0), (HIT, b0), (clear+45, 1.), (END, 1.)]
    for name, lo, mid in (("Sun", .55, .34), ("Fill", 1., 1.1), ("Sky", .8, .74)):
        c = s.lights[name]
        seq.number(c, "Intensity", "Intensity", [(a, v*c.get_editor_property("intensity")) for a, v in day(lo, mid)], LINEAR)
    beam = check(yo.existing("M_KurageBeam"), "M_KurageBeam")
    for i, (x, y, w, h, tilt, seed, power) in enumerate(((30, -60, 1.7, 7.5, 17, .1, 1.), (-120, -190, 2.6, 8., 20, .37, .8), (190, -260, 2.2, 8., 15, .62, .9), (-10, 60, .9, 7., 18, .83, .7))):
        c = s.shape(f"Beam{i+1}", check(u.load_asset("/Engine/BasicShapes/Plane"), "Plane"), beam, (w, h, 1))
        c.set_actor_location_and_rotation(u.Vector(x, y, h*42), u.Rotator(roll=90, pitch=tilt, yaw=0), False, False)
        seq.material(c.static_mesh_component, {"Show": [(0, 0.), (FALL+22, 0.), (clear+30, power), (END, power*.8)], "Seed": [(0, seed), (END, seed)]})
    glow = s.spawn(u.PointLight, "WeakLight", (pod[0], pod[1]+34, pod[2]-8)).get_component_by_class(u.LightComponent)
    glow.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(glow, intensity_units=u.LightUnits.CANDELAS, attenuation_radius=120., cast_shadows=False, specular_scale=0.)
    glow.set_light_color(u.LinearColor(.84, .98, .96, 1.))
    seq.number(glow, "Intensity", "Intensity", [(a, v*.10) for a, v in weak], LINEAR)
    # 子狐の顔と、クラゲの腹にとどく弱い面光
    face = s.spawn(u.RectLight, "FaceLight", (-40, 480, 120), (0, -14, -84)).get_component_by_class(u.LightComponent)
    face.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(face, intensity_units=u.LightUnits.CANDELAS, source_width=240., source_height=160., attenuation_radius=700., cast_shadows=False, specular_scale=.2)
    face.set_light_color(u.LinearColor(.90, .96, 1., 1.))
    seq.number(face, "Intensity", "Intensity", [(0, 5.), (FALL, 5.), (clear+40, 1.2), (END, 1.2)], LINEAR)

    # ---- 港の外れ。板の桟橋、杭、石。-Y は海
    load = lambda p: check(u.load_asset(p), p)
    cube, post, plane = (load("/Engine/BasicShapes/" + n) for n in ("Cube", "Cylinder", "Plane"))
    wood, rng = yo.existing("M_KurageWood"), random.Random(3)
    s.ground.set_actor_location(u.Vector(0, 35000-330, 0), False, False)
    s.shape("Sea", plane, yo.existing("M_KurageSea"), (700, 700, 1)).set_actor_location(u.Vector(0, 0, -62), False, False)

    def put(name, mesh, mat, at, scale, rot=(0, 0, 0)):
        a = s.shape(name, mesh, mat, scale, True)
        a.set_actor_location_and_rotation(u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]), False, False)
    for i in range(24):                                                # 敷いた板。子狐とユウの足もとから海の上まで
        put(f"Plank{i+1}", cube, wood, (rng.uniform(-7, 7), 520-i*41.5, -2.6+rng.uniform(-.5, .5)), (4.6+rng.uniform(-.12, .12), .385, .07), (0, rng.uniform(-.3, .3), rng.uniform(-.8, .8)))
    for i, (x, y, h, r, lean_) in enumerate(((-246, 300, 78, .24, 2), (-248, -40, 84, .25, -2), (246, -20, 74, .24, 3), (-242, -360, 86, .25, 3), (246, -350, 92, .26, -2), (-520, -420, 130, .3, 6), (560, -520, 150, .3, -5), (700, -380, 90, .28, 4))):
        put(f"Post{i+1}", post, wood, (x, y, h/2-30), (r, r, (h+60)/100), (lean_, lean_*.6, i*50))
    for i, (x, y) in enumerate(((-246, 130),)):              # 杭をつなぐ横木
        put(f"Rail{i+1}", cube, wood, (x, y, 52), (3.5, .09, .13), (0, rng.uniform(-2, 2), 90))
    stone = load(oo.ROOT + "/SM_BoarStone")
    grey = look.instance("MI_KurageStone", load(oo.ROOT + "/M_Boar_Stone"), dict(Dark=(.030, .031, .032), Light=(.160, .162, .160), Dust=(.170, .172, .168), Chip=(.24, .24, .235)))
    for i, (x, y, z, k_, yaw) in enumerate(((-420, -330, -20, 1.5, 20), (-620, -300, -10, 2., 120), (440, -340, -16, 1.4, 200), (640, -310, -6, 2.1, 300), (900, -280, 0, 2.6, 60), (-900, -260, 0, 2.8, 250), (-480, 120, 4, 1.1, 90), (470, 60, 0, .9, 160), (-400, 420, 0, .8, 10))):
        put(f"Stone{i+1}", stone, grey, (x, y, z), (k_, k_*.9, k_*.8), (0, 0, yaw))

    # ---- カメラ
    shots = [
        (0, [(0, (96, 606, 126), (-34, 190, 70), 54, 0), (RISE, (88, 586, 120), (-34, 190, 74), 53, 0)]),
        (RISE, [(RISE, (34, 520, 84), (-14, 60, 108), 52, 0), (RISE+84, (30, 500, 78), (-8, 60, 118), 50, 0), (CLOSE, (26, 482, 72), (-4, 40, 134), 50, 0)]),
        (CLOSE, [(CLOSE, (92, 356, 34), (0, 30, 138), 66, 0), (LASH-8, (78, 330, 32), (0, 30, 134), 66, 0)]),
        (LASH-8, [(LASH-8, (452, 196, 104), (0, 132, 118), 62, 0), (LOOK, (430, 200, 100), (0, 136, 122), 61, 0)]),
        (LOOK, [(LOOK, (pod[0]+92, pod[1]+198, pod[2]+14), (pod[0], pod[1], pod[2]+2), 46, 0), (STRIKE, (pod[0]+66, pod[1]+150, pod[2]+10), (pod[0], pod[1], pod[2]), 42, 0)]),
        (STRIKE, [(STRIKE, (316, 426, 84), (0, 150, 112), 60, 0), (CUT, (306, 414, 84), (0, 146, 116), 59, 0), (HIT, (300, 400, 88), (0, 104, 138), 56, 0)]),
        (HIT, [(HIT, (236, pod[1]+190, pod[2]-20), (pod[0], pod[1]-10, pod[2]-10), 54, 0), (FALL, (246, pod[1]+196, pod[2]-24), (pod[0], pod[1]-30, pod[2]-14), 54, 0)]),
        (FALL, [(FALL, (96, 640, 104), (-44, 40, 118), 56, 0), (FALL+44, (88, 618, 98), (-46, 60, 96), 56, 0), (PROUD, (78, 590, 92), (-46, 70, 88), 55, 0)]),
        (PROUD, [(PROUD, (-44, 446, 74), (-4, 290, 64), 54, 0), (END, (-38, 432, 72), (-4, 290, 63), 52, 0)]),
    ]
    film.film(s, shots, [(LASH+E["Lash"]["hit_start"]+2, 4., .3), (HIT, 14., .28)], None, END)
    s.finish()


def main():
    with ku.home():
        show()
    u.log("HORO_KURAGE_SCENE_OK")


if __name__ == "__main__":
    main()
