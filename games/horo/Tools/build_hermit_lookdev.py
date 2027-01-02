"""ヤドカリの質感を見る場所 L_WreckHermit_LookDev を作り直す。import_hermit.py のあとに動かす（rebuild_hermit.py が順に動かす）。時間はコマ（30fps）。

設定画と同じ向き、顔、船腹の穴、船と帆、甲羅の寄り、正気に戻った顔と穴、を順に映して止まる。
"""
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_hermit as he
import build_akatsuki_scene as ak
import build_kogitsune_lookdev as kl
import build_kurage_lookdev as ld

HOLD = 30
# 名前、姿、向き（0=正面、90=左の真横）、上下の角度、画面の高さに入る cm、見る点（JSON と同じ、前・左・上）、距離
SHOTS = [("ref", "Stand", 55, 6, 930, (46, -33, 366), 7000), ("face", "Stand", 34, 3, 250, (340, 10, 325), 900), ("hole", "Stand", 78, 2, 280, (-120, 150, 420), 1100), ("ship", "Stand", 70, 8, 420, (-330, 60, 560), 1600),
         ("shell", "Stand", 40, 12, 300, (180, 190, 330), 1000), ("healed_face", "StandHealed", 34, 3, 250, (340, 10, 325), 900), ("healed_hole", "StandHealed", 78, 2, 280, (-120, 150, 420), 1100)]
AIR = {**kl.DIM, "Horizon": (.060, .060, .064), "Zenith": (.022, .022, .026), "Dark": (.012, .013, .014), "Light": (.032, .034, .036), "sun": ((0, -42, 168), (1., .95, .87), 6.), "fill": ((0, -14, 75), (.86, .92, 1.), 2.2), "sky": 6.5}


def main():
    with he.home():
        end = HOLD*len(SHOTS)
        s = kl.stage("WreckHermit_LookDev", end, AIR, "", 2600., pre="Hermit")
        for pose, sane in (("Stand", 1.), ("StandHealed", 0.)):
            a = s.spawn(u.SkeletalMeshActor, "Hermit" + pose)
            b = a.skeletal_mesh_component
            b.set_skeletal_mesh_asset(yo.existing("SK_WreckHermit"))
            yo.props(b, bounds_scale=1.5, animation_mode=u.AnimationMode.ANIMATION_SINGLE_NODE, animation_data=yo.props(u.SingleAnimationPlayData(), anim_to_play=yo.check(yo.existing("AS_WreckHermit_" + pose), pose)))
            on = lambda f, pose=pose: SHOTS[min(int(f//HOLD), len(SHOTS)-1)][1] == pose
            s.seq.move(a, [f for i in range(len(SHOTS)) for f in (i*HOLD, (i+1)*HOLD-.5)], lambda f, on=on: ((0, 0, 0 if on(f) else -6000), u.Rotator()))
            for i in range(len(b.get_materials())):
                s.seq.material(b, {"Corruption": [(0, sane), (end, sane)]}, i)
        yuu = s.spawn(u.SkeletalMeshActor, "Yuu", he.side((215, 306, 0)), (0, 0, -90-55))
        yuu.skeletal_mesh_component.set_skeletal_mesh_asset(u.load_asset("/Game/Horo/Ishigame/SK_YuuStandIn"))
        yuu.set_actor_scale3d(u.Vector(ld.SIZE, ld.SIZE, ld.SIZE))
        for i, (label, _, az, el, high, to, far) in enumerate(SHOTS):
            s.camera(label, i*HOLD, (i+1)*HOLD, 90+az, el, high, he.side(to), far)
        s.finish()
    u.log("HORO_HERMIT_LOOKDEV_OK")


if __name__ == "__main__":
    main()
