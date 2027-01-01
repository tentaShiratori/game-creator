"""石亀を見せる場面 L_Ishigame を作り直す。import_ishigame.py と build_ishigame_lookdev.py のあとに動かす（rebuild_ishigame.py が順に動かす）。

1章の IshigameBlocksRock。小石に驚いて隠れる → のぞく → 崖の上で岩がぐらつく → ためらう → ユウの前へ出て踏んばる → 岩を甲羅で受ける → 震えながら顔を出す → ほっとして喜ぶ（約14秒）
時間は場面の初めからのコマ（30fps）。踏んばる場所が原点で、石亀は +Y（崖の側）を向き、ユウは後ろ（-Y）に立つ。
岩、石のかけら、土ぼこりは大猪の部品を読むだけで使う。灰と霧は使わない。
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
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look
import build_ooinoshishi_scene as film
import build_ishigame_lookdev as ld

check, props, steps, LINEAR, ANIM = yo.check, yo.props, ak.steps, ak.LINEAR, im.ANIM
POSE, WORLD = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
SUN, FILL = ((0, -46, 242), (1., .945, .84), 4.7), ((0, -20, 60), (.72, .82, 1.), .9)
E = {n: ANIM[n].get("events", {}) for n in ANIM}

HIDE = 12                                                         # 小石に驚く
SLOW, FAST = .8, 2.                                               # ためらう所の速さと、ユウの前へ急ぐ足の速さ
DOUBT = 136                                                       # 岩に気づいて、身を引く
UP = HIDE + ANIM["HidePeek"]["frames"]-5                         # 立ち上がり終わる
GO = DOUBT + round(E["Brace"]["hesitate_end"]/SLOW)               # 自分から前へ出る
WAY = 4                                                           # 歩きを何周するか
SET = GO + round(WAY*ANIM["Walk"]["frames"]/FAST)                 # ユウの前に着き、小さな2歩で踏んばる
BLOCK = SET + E["Brace"]["loop_start"]-E["Brace"]["hesitate_end"]
HIT = BLOCK + E["ShellBlock"]["hit"]                              # 岩が甲羅に当たる
OUT = HIT + 4                                                     # 4コマ止めてから、押されて岩が割れる
REST = OUT + ANIM["ShellBlock"]["frames"]-E["ShellBlock"]["hit"]  # 踏んばった姿に戻る
GLAD = REST + 10                                                  # ほっとして、立ち姿へ戻りながら喜ぶ
JOIN = 9                                                          # 立ち姿へ混ぜるコマ数（0.3秒）
END = GLAD + ANIM["Happy"]["frames"] + 4
FORWARD = ANIM["Brace"]["forward_cm"]
TURN = 60.                                                        # 初めの向き。歩きながら崖の側へ向き直る
ROCK, ROCK_R = .55, 23.                                           # 落ちる岩の大きさ（SM_BoarStone に掛ける）と、およその半径
# 当たった時の岩の中心。ShellBlock の当たりのコマの甲羅に、向きをそろえた岩がちょうど触れる所を、両方の形から求めた
TOUCH, SPOT = (11.9, 51.6, 70.9), (7.6, 34.4, 53.)
YUU, BACK = (-38, -92), (-30, -112)                               # ユウの立つ所と、後ずさりした所


def pose(motion, frame):
    return POSE.get_anim_pose_at_time(yo.existing("AS_Ishigame_" + motion), frame/30., u.AnimPoseEvaluationOptions())


def bone(motion, frame, name):
    return POSE.get_bone_pose(pose(motion, frame), name, WORLD).translation


def route():
    """歩く間の (場所, 向き) を、着く所から逆にたどる。いつも体の向きへ進むので、足が横へすべらない"""
    n = (SET-GO)*2
    step = ANIM["Walk"]["speed_cm_s"]/30.*FAST/2
    at, x, y = {SET: (0., 0., 0.)}, 0., 0.
    for i in range(n-1, -1, -1):
        k = (i+.5)/n
        yaw = TURN*(1-k*k*(3-2*k))
        x, y = x+math.sin(math.radians(yaw))*step, y-math.cos(math.radians(yaw))*step
        k = i/n
        at[GO+i*.5] = (x, y, TURN*(1-k*k*(3-2*k)))
    return at


ROUTE = route()


def where(a):
    """コマ a の石亀の (x, y, 向き)。喜ぶ動きへ混ぜる間に、踏んばりで出た 14cm をアクターへ移す"""
    if a >= GLAD:
        return 0., FORWARD*min(1., (a-GLAD)/JOIN), 0.
    return ROUTE[min(SET, max(GO, round(a*2)/2))]


def world(p, a):
    """動きの中の位置を場面へ"""
    x, y, yaw = where(a)
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return x+p[0]*c-p[1]*s, y+p[0]*s+p[1]*c, p[2]


def fall(p, v, start, r, bounce=.32, seed=0, floor=0.):
    """放られた石。地面ではね、転がって止まる。コマ → (位置, 回転)"""
    rng = random.Random(seed)
    p, v, spin, rot = list(p), list(v), [rng.uniform(-1, 1) for _ in range(3)], [rng.uniform(0, 360) for _ in range(3)]
    path, dt = [(tuple(p), tuple(rot))], 1/60
    for _ in range(int((END-start)*2)+2):
        v[2] -= 980*dt
        p = [a+b*dt for a, b in zip(p, v)]
        if p[2] < floor+r:
            p[2] = floor+r
            v = [v[0]*.72, v[1]*.72, -v[2]*bounce if v[2] < -60 else 0.]
        speed = math.hypot(*v)
        rot = [a+b*math.degrees(min(speed, 420)/max(r, 4))*dt*.5 for a, b in zip(rot, spin)]
        path.append((tuple(p), tuple(rot)))
    return lambda a: path[min(len(path)-1, max(0, int(round((a-start)*2))))]


def arc(p, v, t):
    return p[0]+v[0]*t, p[1]+v[1]*t, p[2]+v[2]*t-490*t*t


def rock_path():
    """崖の上でぐらつき、落ちて、岩棚ではね、石亀へ飛んでくる"""
    t2, v_hit = 16/30, (-126., -506., -366.)
    v2 = (*v_hit[:2], v_hit[2]+980*t2)
    ledge = tuple(a-b for a, b in zip(TOUCH, arc((0, 0, 0), v2, t2)))
    t1, v1 = 21/30, (-22., -190., -40.)
    top = tuple(a-b for a, b in zip(ledge, arc((0, 0, 0), v1, t1)))
    slip = HIT-37

    def place(a):
        if a < slip:                                              # ぐらつき。だんだん大きくなる
            k = max(0., min(1., (a-96)/(slip-96)))
            w = math.sin(a*.55)*k*5 + max(0., (a-slip+14)/14)**2*-16
            return (top[0], top[1]+w*.45, top[2]-abs(w)*.06), (w*1.6, w*.5, 0.)
        if a < HIT-16:
            return arc(top, v1, (a-slip)/30), (-26-(a-slip)*9., -8., 0.)
        t = min(a, HIT)
        return arc(ledge, v2, (t-HIT+16)/30), ((HIT-t)*19., 0., 0.)          # 当たる時に、向きがちょうど 0 になる
    return place, top, ledge, slip


def show():
    s = ld.stage("Ishigame", END, SUN, FILL, 2400., .25)
    seq = s.seq
    stone = check(u.load_asset(oo.ROOT + "/SM_BoarStone"), "SM_BoarStone")
    parent = check(u.load_asset(oo.ROOT + "/M_Boar_Stone"), "M_Boar_Stone")
    grey = dict(Dark=(.022, .021, .019), Light=(.150, .140, .122), Dust=(.170, .160, .140), Chip=(.24, .225, .195))
    looks = {}
    for name, tile in (("MI_TurtleCliff", 3.2), ("MI_TurtleRockfall", 1.5)):
        looks[name] = look.instance(name, parent, grey)
        yo.edit.set_material_instance_scalar_parameter_value(looks[name], "Tiling", tile)
        yo.edit.update_material_instance(looks[name])
        yo.save(looks[name])

    def boulder(name, at, scale, rot=(0, 0, 0), mat="MI_TurtleCliff"):
        a = s.spawn(u.StaticMeshActor, name, at, rot)
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(stone)
        c.set_material(0, looks[mat])
        a.set_actor_scale3d(u.Vector(*(scale if isinstance(scale, tuple) else (scale,)*3)))
        return a

    def tumble(name, scale, start, p, v, seed, hide=True):
        """start から落ちる石。それまでは見えない"""
        a = boulder(name, (0, 0, -400), scale, mat="MI_TurtleRockfall")
        path = fall(p, v, start, 40*scale, seed=seed)

        def place(f):
            at, r = path(f)
            return at if f >= start else (at[0], at[1], -400.), u.Rotator(roll=r[0], pitch=r[1], yaw=r[2])
        seq.move(a, [0]+steps(start-.5, min(END, start+110)), place, lambda f: (scale,)*3)
        return path

    def puff(name, kind, a, at, size=1., burst=1.):
        n = s.spawn(u.NiagaraActor, name, at)
        c = n.niagara_component
        c.set_asset(check(u.load_asset(f"{oo.ROOT}/{kind}"), kind))
        c.set_auto_activate(False)
        for k, v in (("Burst", burst), ("Rate", 0.), ("Size", size)):
            c.set_variable_float("User." + k, v)
        seq.fire(n, a, a+8)

    def actor(name, mesh, prefix, parts):
        """parts = (動き, 動きの何コマ目から, 場面のコマ, 前の動きと混ぜるコマ数, 速さ)"""
        a = s.spawn(u.SkeletalMeshActor, name)
        body = a.skeletal_mesh_component
        body.set_skeletal_mesh_asset(yo.existing(mesh))
        props(body, bounds_scale=2.)
        t = seq.bind(a).add_track(u.MovieSceneSkeletalAnimationTrack)
        for i, (motion, off, start, blend, rate) in enumerate(parts):
            stop = parts[i+1][2]+parts[i+1][3] if i+1 < len(parts) else END
            sec = t.add_section()
            sec.set_row_index(i)
            sec.set_range(ak.fr(start).value, ak.fr(stop).value)
            sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
            p = sec.get_editor_property("params")
            props(p, animation=check(yo.existing(prefix + motion), motion), start_frame_offset=u.FrameNumber(int(off*800)))
            if rate != 1.:
                warp = p.get_editor_property("play_rate")
                warp.set_fixed_play_rate(rate)
                props(p, play_rate=warp)
            sec.set_editor_property("params", p)
            over = parts[i+1][2] if i+1 < len(parts) else stop
            weight = ([(start, 0.), (start+blend, 1.)] if blend else [(start, 1.)]) + ([(over, 1.), (stop, 0.)] if over < stop else [])
            seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)
        return a

    # ---- 石亀。踏んばりの続きは、くり返しの初めから
    b, k = E["Brace"], E["ShellBlock"]["hit"]
    parts = [("Idle", 8, 0, 0, 1.), ("HidePeek", 0, HIDE, 3, 1.), ("Idle", 0, UP, 4, 1.), ("Brace", 0, DOUBT, 6, SLOW), ("Walk", 0, GO, 4, FAST), ("Brace", b["hesitate_end"], SET, 4, 1.),
             ("ShellBlock", 0, BLOCK, 0, 1.), ("ShellBlock", k, HIT, 0, .01), ("ShellBlock", k, OUT, 0, 1.), ("Brace", b["loop_start"], REST, 0, 1.), ("Happy", 0, GLAD, JOIN, 1.)]
    check(UP+4 <= DOUBT, "隠れる動きが終わる前に、次へ移っている")
    turtle = actor("Ishigame", "SK_Ishigame", "AS_Ishigame_", parts)
    seq.move(turtle, [0]+steps(GO, SET)+steps(GLAD, GLAD+JOIN), lambda a: ((*where(a)[:2], 0), u.Rotator(yaw=where(a)[2])), lambda a: (1, 1, 1))
    for i, (motion, off, start, blend, rate) in enumerate(parts):
        stop = parts[i+1][2] if i+1 < len(parts) else END
        loops = range(WAY) if motion == "Walk" else (0,)
        for n in loops:
            for f in ANIM[motion]["footsteps"]:
                a = start+(f["frame"]+n*ANIM[motion]["frames"]-off)/rate
                if start < a < stop and rate >= .5:
                    p = world(bone(motion, f["frame"], f["bone"]).to_tuple(), a)
                    puff(f"Step{i}_{n}_{round(f['frame'])}{f['bone']}", "NS_BoarDust", a, (p[0], p[1], 4), .24 if motion == "Walk" else .2, .3)
    slide = ANIM["ShellBlock"]["slide"]
    for i, name in enumerate(("hand_l", "hand_r", "foot_l", "foot_r")):       # 押されて足がずり下がる
        for f in (slide["start"]+1, slide["start"]+4):
            p = bone("ShellBlock", f, name)
            puff(f"Slide{i}{f}", "NS_BoarDust", OUT+f-k, (p.x, p.y+6, 4), .36, .5)

    # ---- ユウ。落ちてくる岩に、のけぞって後ずさりする
    size, step = im.YUU_CM/im.BOY_CM, HIT-22
    yuu = actor("Yuu", "SK_YuuStandIn", "AS_YuuStandIn_", [("Idle", 0, 0, 0, 1.), ("Walk", 4, step, 4, 1.), ("Idle", 20, step+14, 6, 1.)])
    lean = ak.curve([(0, 0.), (DOUBT-20, 0.), (DOUBT-10, 3.), (step, 3.), (step+10, 10.), (OUT+6, 13.), (OUT+40, 10.), (REST, 2.), (END, 0.)])
    back = ak.curve([(0, 0.), (step, 0.), (step+14, 1.), (END, 1.)])
    sign = 1 if u.MathLibrary.get_up_vector(u.Rotator(roll=10)).y < 0 else -1
    seq.move(yuu, steps(0, END), lambda a: ((YUU[0]+(BACK[0]-YUU[0])*back(a), YUU[1]+(BACK[1]-YUU[1])*back(a), 0), u.Rotator(roll=sign*lean(a), yaw=-4.)), lambda a: (size,)*3)

    # ---- 落ちる岩
    place, top, ledge, slip = rock_path()
    rock = boulder("FallingRock", top, ROCK, mat="MI_TurtleRockfall")

    def rock_at(a):
        p, r = place(a)
        return p if a < OUT else (p[0], p[1], -400.), u.Rotator(roll=r[0], pitch=r[1], yaw=r[2])
    seq.move(rock, steps(0, OUT+1), rock_at, lambda a: (ROCK,)*3)
    u.log(f"HORO_ROCK top={top} ledge={ledge} slip={slip} hit={HIT} out={OUT} end={END}")
    # 割れた岩。手前（崖の側）と左右へはね返る。中心は岩の中で、甲羅から離れる側に置く
    for i, (x, y, z, vx, vy, vz, c) in enumerate(((-9, 6, 6, -170, 105, 210, .26), (9, 8, 2, 190, 120, 170, .29), (0, 12, 9, -40, 235, 250, .24), (-7, 12, -5, -115, 190, 60, .20),
                                                  (10, 3, 11, 215, 40, 260, .19), (-11, 1, 11, -235, 60, 235, .17), (3, 15, -2, 70, 260, 120, .17), (2, 6, 13, 110, 150, 330, .14))):
        tumble(f"Shard{i+1}", c, OUT, (TOUCH[0]+x, TOUCH[1]+y, TOUCH[2]+z), (vx, vy, vz*.55), 40+i)
    puff("HitSpark", "NS_BoarChips", HIT, (SPOT[0], SPOT[1]+4, SPOT[2]+4), .7, 1.)
    puff("HitChips", "NS_BoarChips", OUT, (TOUCH[0], TOUCH[1], TOUCH[2]-4), .75, 3.)
    puff("HitDust", "NS_BoarDust", OUT, (TOUCH[0], TOUCH[1]+4, TOUCH[2]-8), .7, .8)
    for i, (x, y) in enumerate(((-10, 92), (-58, 48))):
        puff(f"HitGround{i}", "NS_BoarDust", OUT+2+i, (x, y, 8), .8, .55)

    # ---- 小石。初めに石亀のそばへ、次に岩がぐらつく下へ、ぱらぱら落ちる
    x0, y0, _ = where(0)
    rng = random.Random(7)
    near = [(HIDE-16, x0-40, y0+56, .060)] + [(HIDE-14+i*3.5, x0+rng.uniform(-95, 40), y0+rng.uniform(50, 150), rng.uniform(.03, .06)) for i in range(9)]
    for i, (a, x, y, c) in enumerate(near):
        tumble(f"Pebble{i+1}", c, a, (x+12, y+34, 150+rng.uniform(0, 60)), (rng.uniform(-30, 5), rng.uniform(-75, -45), -60), i)
    for i in range(12):
        a = 98+i*7
        tumble(f"Grit{i+1}", rng.uniform(.04, .09), a, (top[0]+rng.uniform(-45, 30), top[1]-26, top[2]-20), (rng.uniform(-45, 15), rng.uniform(-150, -70), 20), 20+i)
    for i, a in enumerate((104, 126, slip-6)):
        puff(f"Crumble{i}", "NS_BoarDust", a, (top[0], top[1]-22, top[2]-22), .5, .7)
    puff("LedgeDust", "NS_BoarDust", HIT-16, (ledge[0], ledge[1], ledge[2]-ROCK_R), .8, 1.1)
    puff("LedgeChips", "NS_BoarChips", HIT-16, (ledge[0], ledge[1], ledge[2]-ROCK_R), .7, 1.2)

    # ---- 岩山の道。崖は +Y、道は左右へのびる
    # SM_BoarStone の一番広い上の面（手前へ傾いている）のまん中が、岩のちょうど下に来る置き方
    under = lambda p, k: ((p[0]+10.8*k[0], p[1]+15.2*k[1], p[2]-21.5-37.1*k[2]), k, 0)
    for i, (at, scale, yaw) in enumerate((
            under(top, (4.2, 3.2, 4.9)), ((top[0]-170, top[1]+120, 60), (3.2, 2.6, 5.4), 75), ((top[0]+235, top[1]+140, 90), (3.4, 2.8, 6.6), 130),
            ((top[0]-400, top[1]+150, 40), (4.2, 3.2, 4.4), 200), ((top[0]+520, top[1]+180, 60), (4.6, 3.4, 5.2), 310), ((top[0]-30, top[1]+380, 180), (6., 4., 7.6), 40),
            under(ledge, (2., 1.6, 1.4)), ((ledge[0]-120, ledge[1]+70, 20), (1.6, 1.3, 1.5), 150), ((ledge[0]+135, ledge[1]+60, 22), (1.8, 1.5, 1.9), 15),
            ((-470, 60, 20), (2.6, 3.2, 3.4), 100), ((-560, -260, 30), (3.4, 3.6, 4.6), 10), ((-380, -520, 20), (3., 2.6, 3.2), 250), ((-60, -760, 30), (4.4, 3., 4.), 170), ((330, -820, 30), (4., 3., 3.4), 60),
            ((-190, 190, 2), (.55, .7, .5), 30), ((190, 215, 2), (.5, .42, .4), 200), ((-235, -60, 0), (.42, .5, .34), 80), ((-150, -230, 0), (.6, .45, .4), 300), ((150, -260, 0), (.35, .4, .3), 20))):
        boulder(f"Cliff{i+1:02}", at, scale, (0, 0, yaw))

    # ---- 顔に当てる弱い面光。甲羅の影の中の目と口を見せる
    def lamp(name, at, to, power, a, b):
        c = s.spawn(u.RectLight, name, at, (0, *(lambda r: (r.pitch, r.yaw))(u.MathLibrary.find_look_at_rotation(u.Vector(*at), u.Vector(*to))))).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, intensity_units=u.LightUnits.CANDELAS, source_width=120., source_height=90., attenuation_radius=420., cast_shadows=False, specular_scale=.3)
        c.set_light_color(u.LinearColor(1., .96, .90, 1.))
        c.set_intensity(0.)
        seq.number(c, "Intensity", "Intensity", [(0, 0.), (a-.5, 0.), (a, power), (b-.5, power), (b, 0.), (END, 0.)], LINEAR)

    # ---- カメラ
    def by(a, side, ahead, z):
        """石亀から見た位置。side は左（+）、ahead は前"""
        x, y, _ = world((side, ahead, z), a)
        return x, y, z
    walk = lambda a, side, far, aim, fov: (a, by(a, side, far, 27), by(a, aim, 46, 27), fov, 0)
    shots = [
        (0, [(0, (236, 236, 66), (0, -58, 52), 46, 0), (HIDE+34, (222, 222, 62), (4, -58, 48), 44, 0)]),
        (HIDE+34, [(HIDE+34, by(0, 46, 176, 24), by(0, -2, 30, 25), 34, 0), (HIDE+88, by(0, 40, 158, 24), by(0, -2, 32, 25), 32, 0)]),
        (HIDE+88, [(HIDE+88, (-78, -250, 66), (40, 220, 205), 52, 0), (DOUBT-2, (-74, -238, 66), (50, 240, 232), 46, 0)]),
        (DOUBT-2, [(DOUBT-2, by(0, 34, 156, 25), by(0, 2, 44, 27), 32, 0), (GO-4, by(0, 30, 146, 25), by(0, 2, 44, 27), 31, 0)] + [walk(GO+d, 30-d*.3, 146+d*.2, 2, 31+d*.1) for d in (4, 10, 16, 21)]),
        (GO+21, [(GO+21, (262, 24, 54), (0, -22, 58), 54, 0), (SET+18, (254, 30, 52), (0, -12, 57), 53, 0)]),
        (SET+18, [(SET+18, (50, 224, 27), (0, 56, 33), 42, 0), (HIT-15, (44, 204, 26), (0, 58, 32), 40, 0)]),
        (HIT-15, [(HIT-15, (272, 92, 42), (0, 46, 76), 62, 0), (HIT, (252, 80, 40), (0, 14, 58), 54, 0), (OUT+18, (258, 82, 40), (0, 12, 56), 54, 0)]),
        (OUT+18, [(OUT+18, (52, 222, 26), (2, 44, 34), 36, 0), (OUT+44, (46, 200, 26), (2, 48, 32), 34, 0), (GLAD-6, (42, 190, 26), (2, 52, 30), 33, 0)]),
        (GLAD-6, [(GLAD-6, (150, 222, 58), (-6, -6, 52), 45, 0), (END, (138, 206, 56), (-6, -4, 52), 44, 0)]),
    ]
    lamp("PeekLight", by(0, 20, 190, 50), by(0, 0, 40, 25), 3.2, HIDE+34, HIDE+88)
    lamp("DoubtLight", by(0, 10, 200, 60), by(0, 0, 40, 25), 2.6, DOUBT-2, GO+21)
    lamp("BraceLight", (30, 230, 60), (0, 60, 25), 2.6, SET+18, HIT-15)
    lamp("AfterLight", (30, 240, 60), (0, 60, 25), 2.2, OUT+18, GLAD-6)
    film.film(s, shots, [(HIT-16, 4., .3), (HIT, 9., .35), (OUT, 16., .2)], None, END)
    # つなぎで足が飛ばないか。踏んばりの終わりと、14cm 前へ移した立ち姿
    for name in ("hand_l", "hand_r", "foot_l", "foot_r", "head"):
        p = {key: bone(*key, name) for key in (("Brace", b["loop_start"]), ("ShellBlock", 0), ("ShellBlock", ANIM["ShellBlock"]["frames"]), ("Happy", 0))}
        v = list(p.values())
        u.log(f"HORO_JOIN {name} Brace-ShellBlock={(v[1]-v[0]).length():.2f} ShellBlock-Brace={(v[2]-v[0]).length():.2f} Brace-Happy+{FORWARD}={(v[3]+u.Vector(0, FORWARD, 0)-v[0]).to_tuple()}")
    s.finish()


def main():
    with im.home():
        show()
    u.log("HORO_ISHIGAME_SCENE_OK")


if __name__ == "__main__":
    main()
