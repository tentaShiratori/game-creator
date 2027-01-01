"""大猪を見せる場面を作り直す。build_ooinoshishi_lookdev.py のあとに動かす（rebuild_ooinoshishi.py が順に動かす）。

  L_Ooinoshishi           待機 → 牙で地面をけずる → 突進 → 牙が刺さってもがく → 牙を抜く → 倒れる → 胸の穴がふさがり、目を開く（約17秒）
  L_Ooinoshishi_RockToss  石を鼻ではね上げて飛ばす（約4秒）
時間は場面の初めからのコマ（30fps）。大猪は +X へ進む。足が着くコマ、進む長さ、石の位置は anim_ooinoshishi_events.json から読む。
動きを差し替えるときは、PARTS の順と長さだけを見直す。
"""
import json
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ooinoshishi as oo
import build_akatsuki_scene as ak
import build_ooinoshishi_lookdev as look

props, check, curve, steps, LINEAR = yo.props, yo.check, ak.curve, ak.steps, ak.LINEAR
EVENTS = json.loads((yo.PROJECT / "SourceArt/ooinoshishi/anim_ooinoshishi_events.json").read_text(encoding="utf-8"))
ANIM = EVENTS["animations"]
POSE, WORLD = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
# (動き, 動きの何コマ目から, 場面のコマ, 前の動きと混ぜるコマ数)。倒れた後は、最後の姿のまま止める
PARTS = [("Idle", 0, 0, 0), ("TuskDig", 8, 66, 6), ("ChargeStart", 0, 124, 0), ("ChargeLoop", 0, 160, 0), ("StuckIn", 0, 178, 0), ("StuckLoop", 0, 220, 0), ("StuckOut", 0, 256, 6), ("Down", 4, 296, 6), ("Awaken", 0, 394, 0)]
START = {p[0]: p[2] for p in PARTS}
FALL, WAKE, END = START["Down"], START["Awaken"], 512
CALM = (WAKE+3, WAKE+27)               # 倒れ始め、Corruption を 1→0 に下げる間、終わり
X = sum(ANIM[n]["travel_cm"][-1] for n in ("ChargeStart", "ChargeLoop", "StuckIn"))   # 突進で進んで、牙が刺さった場所
SUN = ((0, -28, 165), (1., .82, .58), 2.1)            # 雲の切れ目から差す、薄い日の向き、色、強さ
# カット: 始まりのコマ、キー (コマ, カメラの位置, 見る点, 画角, 傾き)
SHOTS = [
    (0, [(0, (430, -900, 40), (95, 0, 185), 52, 0), (36, (415, -865, 42), (95, 0, 186), 52, 0)]),
    (36, [(36, (330, -560, 190), (178, -45, 232), 21, 0), (46, (330, -560, 188), (176, -45, 229), 21, 0), (58, (330, -560, 120), (118, -45, 140), 29, 0), (66, (328, -556, 118), (118, -45, 138), 29, 0)]),
    (66, [(66, (690, -330, 26), (230, 0, 105), 56, 0), (124, (640, -345, 30), (225, 0, 112), 55, 0)]),
    (124, [(124, (1000, -330, 26), (160, 0, 150), 42, 0), (150, (1000, -330, 26), (320, 0, 150), 46, 0), (170, (1000, -335, 30), (840, 0, 140), 74, -4)]),
    (170, [(170, (2080, -470, 34), (900, 0, 130), 44, 0), (187, (2080, -470, 34), (X+150, 0, 110), 50, 0), (222, (2040, -480, 40), (X+130, 0, 112), 52, 0)]),
    (222, [(222, (X+330, -640, 60), (X+70, 0, 130), 54, 0), (254, (X+350, -610, 64), (X+74, 0, 130), 53, 0)]),
    (254, [(254, (X+640, -590, 44), (X+70, 0, 120), 56, 0), (276, (X+638, -590, 44), (X+60, 0, 205), 62, 0), (300, (X+630, -585, 45), (X+50, 0, 185), 61, 0), (332, (X+605, -565, 48), (X+55, 15, 120), 55, 0), (380, (X+556, -558, 62), (X+60, 30, 96), 50, 0)]),
    (380, [(380, (X+272, -400, 168), (X+122, 10, 118), 42, 0), (424, (X+268, -392, 166), (X+126, 10, 120), 41, 0), (462, (X+325, -300, 172), (X+217, 62, 123), 17, 0), (END, (X+325, -298, 172), (X+217, 62, 123), 16.6, 0)]),
]
SHAKES = [(74, 3., .3), (92, 3., .3), (108, 3., .3), (187, 18., .2), (206, 9., .22), (271, 9., .2), (326, 6., .25), (352, 15., .16), (368, 6., .25)]
SPEED = [(0, 1.), (186.5, 1.), (187, .25), (188.5, .25), (190, 1.), (END, 1.)]


def motion_asset(name):
    return check(yo.existing("AS_Ooinoshishi_" + name), "Missing motion " + name + ". Run anim_ooinoshishi.py and import again")


def pose(motion, frame):
    return POSE.get_anim_pose_at_time(motion_asset(motion), frame/EVENTS["fps"], u.AnimPoseEvaluationOptions())


def bone(motion, frame, name):
    return POSE.get_bone_pose(pose(motion, frame), name, WORLD)


def tusk_tips():
    """牙の先の、骨 head から見た位置。左、右"""
    first = {k: v[0] for k, v in ANIM["TuskDig"]["tusk_in_ground"].items()}
    return [bone("TuskDig", first[k]["from"], "head").inverse_transform_location(u.Vector(first[k]["tip_at_from_cm"][0], -first[k]["tip_at_from_cm"][1], first[k]["tip_at_from_cm"][2])) for k in ("左", "右")]


def ahead(a):
    """場面のコマ a での、大猪の足もとの X"""
    x = 0.
    for i, (name, off, start, _) in enumerate(PARTS):
        stop = PARTS[i+1][2] if i+1 < len(PARTS) else END
        way = ANIM[name].get("travel_cm")
        if way and a > start and name != "Walk":
            t = min(a, stop)-start+off
            k = min(int(t), len(way)-2)
            x += way[k] + (way[k+1]-way[k])*min(1., t-k) - way[off]
    return x


def play(s, parts, end):
    t = s.seq.bind(s.boar).add_track(u.MovieSceneSkeletalAnimationTrack)
    rows = []
    for i, (name, off, a, blend) in enumerate(parts):
        b = parts[i+1][2]+parts[i+1][3] if i+1 < len(parts) else end
        stop = a + ANIM[name]["frames"]-off
        if i+1 == len(parts) and stop < b:                # 最後の動きが終わったら、最後の1コマをくり返して止める
            rows += [(name, off, a, stop, blend), (name, ANIM[name]["frames"]-1, stop, b, 0)]
        else:
            rows.append((name, off, a, b, blend))
    for i, (name, off, a, b, blend) in enumerate(rows):
        sec = t.add_section()
        sec.set_row_index(i)
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
        p = sec.get_editor_property("params")
        props(p, animation=motion_asset(name), start_frame_offset=u.FrameNumber(int(off*800)))
        sec.set_editor_property("params", p)
        over = rows[i+1][2] if i+1 < len(rows) else b
        weight = ([(a, 0.), (a+blend, 1.)] if blend else [(a, 1.)]) + ([(over, 1.), (b, 0.)] if over < b else [])
        s.seq.keys(next(c for c in sec.get_all_channels() if "Weight" in str(c.channel_name)), weight, LINEAR)


def puff(s, name, kind, a, at, size=1., burst=1., rate=0., hold=8, path=None):
    """土ぼこりか、かけらを、コマ a に出す。path(コマ) を渡すと、動きながら hold コマの間出し続ける"""
    n = s.spawn(u.NiagaraActor, name, at)
    c = n.niagara_component
    c.set_asset(yo.existing(kind))
    c.set_auto_activate(False)
    for k, v in (("Burst", burst), ("Rate", rate), ("Size", size)):
        c.set_variable_float("User." + k, v)
    if path:
        s.seq.move(n, steps(a, a+hold), lambda x: (path(x), u.Rotator()))
    s.seq.fire(n, a, a+hold)
    s.last = n


def film(s, shots, shakes, speed, end):
    seq = s.seq
    cuts = seq.s.add_track(u.MovieSceneCameraCutTrack)
    for i, (a, keys) in enumerate(shots):
        b = shots[i+1][0] if i+1 < len(shots) else end
        cam = s.spawn(u.CameraActor, f"Cam{i+1}")
        lens = cam.camera_component
        props(lens, constrain_aspect_ratio=False)
        eye = [curve([(k[0], k[1][j]) for k in keys]) for j in range(3)]
        aim = [curve([(k[0], k[2][j]) for k in keys]) for j in range(3)]
        fov, roll = curve([(k[0], k[3]) for k in keys]), curve([(k[0], k[4]) for k in keys])

        def place(x):
            w = sum(k*math.exp(-(x-f)*d) for f, k, d in shakes if x >= f)
            jolt = [w*(math.sin(x*2.1+p)*.6+math.sin(x*3.7+p*2.3)*.4) for p in (0., 1.7, 4.1)]
            e = [c(x) for c in eye]
            r = u.MathLibrary.find_look_at_rotation(u.Vector(*e), u.Vector(*[c(x)+k for c, k in zip(aim, jolt)]))
            return ((e[0], e[1]+jolt[1]*.3, max(14., e[2]+jolt[2]*.3)), u.Rotator(roll=roll(x), pitch=r.pitch, yaw=r.yaw))
        seq.move(cam, steps(a, b), place)
        seq.number(lens, "FieldOfView", "FieldOfView", [(x, fov(x)) for x in steps(a, b)], LINEAR)
        sec = cuts.add_section()
        sec.set_range(ak.fr(a).value, ak.fr(b).value)
        sec.set_camera_binding_id(seq.s.get_binding_id(seq.bind(cam)))
    if speed:
        _, sec = seq.section(seq.s, u.MovieSceneSlomoTrack)
        seq.keys(sec.get_all_channels()[0], speed, LINEAR)
    # 開いた直後の、材質を読みこむ前の灰色の姿を隠す
    _, sec = seq.section(seq.s, u.MovieSceneFadeTrack, 0, 12)
    seq.keys(sec.get_all_channels()[0], [(0, 1.), (4, 1.), (12, 0.)], LINEAR)


def show():
    s = look.stage("Ooinoshishi", look.LIGHTS[""], "", END, blur=.25)
    seq = s.seq
    play(s, PARTS, END)
    seq.move(s.boar, steps(PARTS[2][2], END), lambda a: ((ahead(a), 0, 0), u.Rotator()))
    s.stick.get_owner().set_actor_location(u.Vector(445, -60, 60), False, False)
    _, sec = seq.section(seq.bind(s.stick.get_owner()), u.MovieSceneVisibilityTrack)     # ユウの背丈の棒は、最初のカットだけ
    sec.get_all_channels()[0].add_key(ak.fr(0), True)
    sec.get_all_channels()[0].add_key(ak.fr(SHOTS[1][0]), False)

    s.corrupt([(0, 1.), (CALM[0], 1.), (CALM[1], 0.), (END, 0.)])
    # 霧は、もがく間に止め、体の下にたまらないようにする。倒れた後は、うすい霧だけを、
    # 穴の口から体の外（カメラの側）へ流す。穴は横を向くので、骨に付けたままだと、霧が体の中へ落ちて下にたまる
    hole = u.MathLibrary.compose_transforms(look.mouth(None), bone("Down", ANIM["Down"]["frames"]-1, "spine_03"))
    lip, lip_dir = hole.translation, hole.rotation.rotator().get_forward_vector()
    for name, c, a, b in (("Mist", 1., 0, START["StuckLoop"]+12), ("MistThin", .45, FALL+42, WAKE-18)):
        n = s.mist(name, c)
        n.niagara_component.set_auto_activate(False)
        if name == "MistThin":
            n.niagara_component.set_variable_float("User.Size", 1.5)                  # 大きく薄く広げる
            n.niagara_component.set_variable_float("User.Sink", -.12)                 # 落とさない。体の下に黒くたまらない
            n.niagara_component.set_variable_float("User.Life", .5)                   # 穴がふさがる前に消える
            n.detach_from_actor(u.DetachmentRule.KEEP_WORLD, u.DetachmentRule.KEEP_WORLD, u.DetachmentRule.KEEP_WORLD)
            n.set_actor_location_and_rotation(u.Vector(X+lip.x+18, lip.y-48, lip.z-8), u.Rotator(yaw=-78), False, False)
        seq.fire(n, a, b)

    # ---- 足が着く時の土ぼこり
    i = 0
    for k, (name, off, start, _) in enumerate(PARTS):
        stop = PARTS[k+1][2] if k+1 < len(PARTS) else END
        for f in ANIM[name]["footsteps"]:
            a = start+f["frame"]-off
            if start <= a < stop:
                i += 1
                p = bone(name, f["frame"], f["bone"]).translation
                run = name in ("ChargeStart", "ChargeLoop", "StuckIn")
                puff(s, f"StepDust{i:02}", "NS_BoarDust", a, (ahead(a)+p.x, p.y, 8), 1.15 if run else .7, 1. if run else .6)
    # ---- 牙が地面をけずる、刺さる
    tips = tusk_tips()
    tip = lambda name, f, t: bone(name, f, "head").transform_location(t)
    name, off, start, _ = PARTS[1]
    for g, groove in enumerate(ANIM[name]["tusk_in_ground"]["左"]):
        for side, t in zip("LR", tips):
            a, b = groove["from"], min(groove["to"], 58)
            road = lambda x, t=t: (lambda p: (p.x, p.y, 4.))(tip(name, x-start+off, t))
            puff(s, f"Dig{g+1}{side}", "NS_BoarChips", start+a-off, road(start+a-off), .75, .5, 14., b-a, road)
            puff(s, f"DigDust{g+1}{side}", "NS_BoarDust", start+a-off, road(start+a-off), .55, .4, 12., b-a, road)
    start = START["StuckIn"]
    hit = ANIM["StuckIn"]["events"][0]["frame"]
    for side, t in zip("LR", tips):
        p = tip("StuckIn", hit+2, t)
        at = (ahead(start+hit+2)+p.x, p.y, 4.)
        puff(s, f"Stab{side}", "NS_BoarChips", start+hit, at, 1.5, 3.)
        puff(s, f"StabDust{side}", "NS_BoarDust", start+hit, at, 1.25, .8)
        for n, e in enumerate(ANIM["StuckLoop"]["events"]):       # ねじって引くたびに、牙のまわりの土がこぼれる
            a = START["StuckLoop"]+e["frame"]
            if "引く" in e["what"] and a < START["StuckOut"]:
                p = tip("StuckLoop", e["frame"], t)
                puff(s, f"Twist{n}{side}", "NS_BoarChips", a, (X+p.x, p.y, 4.), .7, .8)
        f = next(e["frame"] for e in ANIM["StuckOut"]["events"] if "抜ける" in e["what"])      # 抜けた牙が、土をはね上げる
        p = tip("StuckOut", 0, t)
        puff(s, f"Pull{side}", "NS_BoarChips", START["StuckOut"]+f-1, (X+p.x, p.y, 4.), 1.2, 1.8)
        puff(s, f"PullDust{side}", "NS_BoarDust", START["StuckOut"]+f-1, (X+p.x, p.y, 6.), 1.1, .7)
    # ---- 倒れて体が着く。最後の2つが、地面に沈む横腹と牙を隠す
    off = next(p[1] for p in PARTS if p[0] == "Down")
    for n, (f, name, size, burst) in enumerate(((17, "lowerarm_r", 1., 1.), (24, "lowerarm_l", 1., 1.), (30, "spine_03", 1.5, 1.2), (44, "pelvis", 1.4, 1.2))):
        p = bone("Down", f, name).translation
        puff(s, f"FallDust{n+1}", "NS_BoarDust", FALL+f-off, (X+p.x, p.y, 6), size, burst)
    for n, (x, y) in enumerate(((-190, 110), (-130, 170), (-20, 190), (100, 190), (200, 170))):
        puff(s, f"FlankDust{n+1}", "NS_BoarDust", FALL+60-off, (X+x, y, 8), 2.9, 1.8)
    for n, t in enumerate(tips):
        p = tip("Down", 76, t)
        puff(s, f"HeadDust{n+1}", "NS_BoarDust", FALL+76-off, (X+p.x, p.y, 6), 1.4, 1.2)
    # ---- 正気に戻る。灰がはがれて舞い上がり、薄い日が差す
    out = u.MathLibrary.make_rot_from_x(lip_dir)
    for n, (f, size, burst) in enumerate(((7, .8, .7), (12, 1., 1.3), (17, 1., 1.))):
        puff(s, f"AshPuff{n+1}", "NS_UroAshPuff", WAKE+f, (X+lip.x-lip_dir.x*6, lip.y-lip_dir.y*6, lip.z-lip_dir.z*6), size, burst)
        s.last.set_actor_rotation(out, False)
    sun = s.spawn(u.DirectionalLight, "SunBreak", (0, 0, 900), SUN[0]).get_component_by_class(u.LightComponent)
    sun.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(sun, cast_shadows=True, light_source_angle=2., dynamic_shadow_distance_movable_light=2600.)
    sun.set_light_color(u.LinearColor(*SUN[1], 1.))
    sun.set_intensity(0.)
    seq.number(sun, "Intensity", "Intensity", [(0, 0.), (WAKE+26, 0.), (WAKE+62, SUN[2]), (END, SUN[2])], LINEAR)
    film(s, SHOTS, SHAKES, SPEED, END)
    eye = bone("Awaken", 62, "head").transform_location(POSE.get_ref_bone_pose(pose("Awaken", 62), "head", WORLD).inverse_transform_location(u.Vector(*oo.EYE)))
    u.log(f"HORO_EYE {eye.to_tuple()} LIP {lip.to_tuple()} DIR {lip_dir.to_tuple()}")
    s.finish()


def toss():
    cut, off, name = 122, 5, "RockToss"
    d = ANIM[name]["rock"]
    path, r = d["center_cm"], d["radius_cm"]
    out, v = d["release"]["frame"], d["release"]["velocity_cm_s"]
    s = look.stage("Ooinoshishi_RockToss", look.LIGHTS[""], "", cut, blur=.25)
    play(s, [(name, off, 0, 0), ("Idle", 0, 66-off, 5)], cut)
    s.stick.set_visibility(False)
    s.mist("Mist")
    rock = s.shape("Rock", yo.existing("SM_BoarStone"), yo.existing("M_Boar_Stone"), (path[0][0], 0, r))
    land = (v[2] + math.sqrt(v[2]**2 + 2*980*(path[out][2]-r)))/980*30 + out           # 飛んだ石が地面に着くコマ

    def place(a):
        f = a+off
        if f <= out:
            k = min(int(f), len(path)-2)
            p = [x+(y-x)*(f-k) for x, y in zip(path[k], path[k+1])]
        else:
            t = (min(f, land)-out)/30
            p = [path[out][0]+v[0]*t, 0, path[out][2]+v[2]*t-490*t*t]
            p[0] += 120*(1-math.exp(-max(0., f-land)*.12))
        spin = math.degrees((p[0]-path[0][0])/r)                                       # 進んだ分だけ転がる
        return (p[0], 0, p[2]), u.Rotator(pitch=-spin)
    s.seq.move(rock.get_owner(), steps(0, cut), place, lambda a: (1, 1, 1))
    for i, f in enumerate(ANIM[name]["footsteps"]):
        p = bone(name, f["frame"], f["bone"]).translation
        puff(s, f"StepDust{i+1}", "NS_BoarDust", f["frame"]-off, (p.x, p.y, 8), .7, .6)
    puff(s, "Lift", "NS_BoarChips", 38-off, (350, 0, 6), .8, 1.2)
    puff(s, "LandChips", "NS_BoarChips", land-off, (place(land-off)[0][0], 0, 8), 1.6, 3.)
    puff(s, "LandDust", "NS_BoarDust", land-off, (place(land-off)[0][0], 0, 8), 1.9, 2.2)
    film(s, [(0, [(0, (760, -640, 52), (210, 0, 130), 54, 0), (36, (750, -640, 52), (225, 0, 145), 55, 0), (46, (750, -650, 52), (300, 0, 215), 72, 0), (54, (750, -655, 52), (340, 0, 235), 76, 0)]),
             (54, [(54, (2960, -330, 40), (1000, 20, 400), 54, 0), (82, (2960, -330, 40), (1400, 20, 360), 54, 0), (100, (2960, -330, 42), (2000, 40, 110), 56, 0), (cut, (2960, -330, 44), (2050, 40, 95), 56, 0)])],
         [(land-off, 14., .18)], None, cut)
    s.finish()


def main():
    with oo.home():
        show()
        toss()
    u.log("HORO_OOINOSHISHI_SCENE_OK")


if __name__ == "__main__":
    main()
