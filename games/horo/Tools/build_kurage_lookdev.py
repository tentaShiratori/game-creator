"""クラゲの質感を見る場所 L_Kurage_LookDev を作り直す。build_kurage_fx.py のあとに動かす（rebuild_kurage.py が順に動かす）。

設定画と同じ向き（すぼめた姿）、開いて漂う姿、霧の中、弱点の寄りの順に映して止まる。時間はコマ（30fps）。
stage、jelly、fog は、見せ場面 build_kurage_scene.py も使う。
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_ishigame as im
import import_kurage as ku
import build_kurage_fx as kf
import build_akatsuki_scene as ak
import build_kogitsune_lookdev as kl

props, check, LINEAR = yo.props, yo.check, ak.LINEAR
POSE, WORLD = u.AnimPoseExtensions, u.AnimPoseSpaces.WORLD
HOLD = 45
SIZE = im.YUU_CM/im.BOY_CM
# 名前、動きとコマ、向き（0=正面、90=左の真横）、上下の角度、画面の高さに入る cm、見る点、距離、霧の濃さ
SHOTS = [("ref", ("Close", 40), 52, 6, 360, (-14, 18, 142), 900, .004), ("open", ("Float", 38), 24, -4, 330, (0, 0, 150), 800, .004), ("mist", ("Float", 20), 14, 2, 330, (20, 0, 150), 620, 3.2), ("weak", ("Miss", 46), -24, -10, 150, (0, 26, 208), 420, .25)]
GREY = dict(Horizon=(.115, .122, .145), Zenith=(.030, .033, .044), Ridge=(.100, .107, .128), Dark=(.060, .062, .070), Light=(.120, .124, .138), sun=((0, -44, -152), (1., .98, .95), 3.4), fill=((0, -18, 40), (.72, .82, 1.), .5), sky=1.5)


def mouth(i):
    """板 i の穴の口の、骨 plate_i から見た位置と向き。ゲームで霧を付けるときも、この値を使う"""
    pose = POSE.get_anim_pose_at_time(yo.existing("AS_Kurage_Stand"), 0., u.AnimPoseEvaluationOptions())
    at, out = ku.hole_at(i)
    world = u.Transform(location=u.Vector(*at), rotation=u.MathLibrary.make_rot_from_x(u.Vector(*out)))
    return u.MathLibrary.make_relative_transform(world, POSE.get_ref_bone_pose(pose, f"plate_{i}", WORLD))


def mist(s, body, plates, a, b):
    for i in plates:
        t = mouth(i)
        n = s.spawn(u.NiagaraActor, f"{body.get_actor_label()}Mist{i}")
        n.niagara_component.set_asset(check(yo.existing("NS_KurageMist"), "NS_KurageMist"))
        n.niagara_component.set_auto_activate(False)
        n.attach_to_component(body.skeletal_mesh_component, f"plate_{i}", u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.SNAP_TO_TARGET, u.AttachmentRule.KEEP_WORLD, False)
        n.set_actor_relative_transform(u.Transform(location=t.translation, rotation=t.rotation.rotator()), False, False)
        s.seq.fire(n, a, b)


def knobs(s, body, **keys):
    """クラゲのつまみを動かす。Crumble=[(コマ, 値)] など"""
    _, sec = s.seq.section(s.seq.bind(body), u.MovieSceneCustomPrimitiveDataTrack)
    for name, ks in keys.items():
        for a, v in ks:
            sec.add_scalar_parameter_key(str(ku.KNOBS[name]), ak.tick(a), v, u.MovieSceneKeyInterpolation.LINEAR)


def fog(s, keys):
    """一様な霧。keys = [(コマ, 濃さ)]。濃さ 1 で、10m 先が半分かくれる"""
    c = s.spawn(u.ExponentialHeightFog, "Fog").component
    c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(c, fog_density=keys[0][1], fog_height_falloff=.001, fog_max_opacity=1., start_distance=0.)
    c.set_fog_inscattering_color(u.LinearColor(*kf.FOG, 1.))
    s.seq.number(c, "FogDensity", "FogDensity", keys, LINEAR)
    return c


def main():
    with ku.home():
        end = HOLD*len(SHOTS)
        s = kl.stage("Kurage_LookDev", end, GREY, "", 1600., pre="Kurage")
        mesh = yo.existing("SK_Kurage")
        out = lambda on, at: lambda f: (at if int(min(f, end-1)//HOLD) in on else (at[0], at[1], -3000), u.Rotator())
        frames = [f for i in range(len(SHOTS)) for f in (i*HOLD, (i+1)*HOLD-.5)]
        for i, (name, (motion, frame), az, el, high, to, far, _) in enumerate(SHOTS):
            a = s.spawn(u.SkeletalMeshActor, "Kurage_" + name)
            body = a.skeletal_mesh_component
            body.set_skeletal_mesh_asset(mesh)
            clip = check(yo.existing("AS_Kurage_" + motion), motion)
            props(body, bounds_scale=2., animation_mode=u.AnimationMode.ANIMATION_SINGLE_NODE, animation_data=props(u.SingleAnimationPlayData(), anim_to_play=clip, saved_looping=False, saved_playing=False, saved_position=frame/30.))
            s.seq.move(a, frames, out([i], (0, 0, 0)))
            if name == "weak":
                knobs(s, body, Weak=[(0, 1.), (end, 1.)])
            else:
                mist(s, a, (1, 2, 3, 4, 10, 11), 0, end)
            s.camera(name, i*HOLD, (i+1)*HOLD, az, el, high, to, far)
        y = s.spawn(u.SkeletalMeshActor, "Yuu")
        y.skeletal_mesh_component.set_skeletal_mesh_asset(check(u.load_asset("/Game/Horo/Ishigame/SK_YuuStandIn"), "SK_YuuStandIn"))
        props(y.skeletal_mesh_component, animation_mode=u.AnimationMode.ANIMATION_SINGLE_NODE, animation_data=props(u.SingleAnimationPlayData(), anim_to_play=check(u.load_asset("/Game/Horo/Ishigame/AS_YuuStandIn_Idle"), "Idle")))
        spot = out([0, 1, 2], (-78, 128, 0))
        s.seq.move(y, frames, lambda f: (spot(f)[0], u.Rotator(yaw=-20)), lambda f: (SIZE,)*3)
        fog(s, [k for i, x in enumerate(SHOTS) for k in ((i*HOLD, x[-1]), ((i+1)*HOLD-.5, x[-1]))])
        s.finish()
    u.log("HORO_KURAGE_LOOKDEV_OK")


if __name__ == "__main__":
    main()
