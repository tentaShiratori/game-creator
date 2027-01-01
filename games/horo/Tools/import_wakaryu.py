"""若龍ホロの取り込みと材質。UE エディターの中で動かす。くり返し実行してよい。

  UnrealEditor-Cmd.exe Horo.uproject /Engine/Maps/Entry -ExecutePythonScript=import_wakaryu.py

モデルか動きが変わったら、これの代わりに rebuild_wakaryu.py を動かす（足跡と刃の光も、動きから作り直す）。
材質は翼龍のものをそのまま使う。石だけは、暗い顔が読めるように若龍用のインスタンスにする。
"""
import sys
from contextlib import contextmanager
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo

ROOT, SHARED = "/Game/Horo/Wakaryu", "/Game/Horo/Yokuryu"
SOURCE = yo.PROJECT / "SourceArt/wakaryu/wakaryu.fbx"
MOTIONS = ("Idle", "Walk", "Run", "Attack", "Stand")
props, check = yo.props, yo.check
# 翼龍と同じほぼ黒の石。翼龍の材質の HeadTone は若龍の頭に当たらないので、面の濃淡だけを全体に少し上げて顔を読ませる。
# 体が小さく空の色を拾いやすい分、灰色と紫は翼龍より抑える
STONE = dict(FacetTone=1.25, FacetWarm=(.018, .0095, .006), FacetCool=(.0080, .0100, .0165), HeartPos=(0., 52., 88.), Scatter=.11, Transmit=.045,
             Violet=(.11, .030, .36), Green=(.013, .25, .11))


@contextmanager
def home():
    """翼龍の道具の行き先を、若龍のフォルダーに変える"""
    yo.ROOT = ROOT
    try:
        yield
    finally:
        yo.ROOT = SHARED


def shared(name):
    return check(yo.assets.load_asset(f"{SHARED}/{name}"), name)


def instance(name, parent, knobs):
    mi = yo.existing(name) or yo.tools.create_asset(name, ROOT, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
    yo.edit.set_material_instance_parent(mi, parent)
    yo.edit.clear_all_material_instance_parameters(mi)
    for k, v in knobs.items():
        if isinstance(v, tuple):
            yo.edit.set_material_instance_vector_parameter_value(mi, k, u.LinearColor(*v, 1.))
        else:
            yo.edit.set_material_instance_scalar_parameter_value(mi, k, v)
    yo.edit.update_material_instance(mi)
    yo.save(mi)
    return mi


def motions(rig):
    """動きを取り込み、AS_Wakaryu_動きの名前 にそろえる"""
    def sequences():
        found = [yo.assets.load_asset(p) for p in yo.assets.list_assets(ROOT, recursive=False, include_folder=False) if "/AS_" in p or "/Wakaryu" in p]
        return [a for a in found if isinstance(a, u.AnimSequence)]

    for path in [s.get_path_name() for s in sequences()]:
        check(yo.assets.delete_asset(path), path)
    kind = u.FBXImportType.FBXIT_ANIMATION
    o = props(u.FbxImportUI(), automated_import_should_detect_type=False, mesh_type_to_import=kind, original_import_type=u.FBXImportType.FBXIT_SKELETAL_MESH,
              import_mesh=False, import_as_skeletal=True, import_animations=True, import_materials=False, import_textures=False, skeleton=rig)
    props(o.get_editor_property("anim_sequence_import_data"), convert_scene=True, convert_scene_unit=True, force_front_x_axis=False,
          import_meshes_in_bone_hierarchy=True, use_default_sample_rate=True, preserve_local_transform=True,
          animation_length=u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    yo.run_import(SOURCE, "Wakaryu", o)
    for s in sequences():
        name = check(next((m for m in MOTIONS if s.get_name().endswith(m)), None), f"知らない動き {s.get_name()}")
        yo.assets.rename_asset(s.get_path_name(), f"{ROOT}/AS_Wakaryu_{name}")
    for name in MOTIONS:
        s = check(yo.existing("AS_Wakaryu_" + name), f"Missing {name}")
        yo.save(s)
        u.log(f"HORO_MOTION {name} {s.get_play_length():.3f}s")


def main():
    with home():
        mesh = yo.import_mesh(SOURCE, "SK_Wakaryu")
        mats = {n: shared("M_" + n) for n in ("Ember", "EyeIris", "EyePupil", "Fang")}
        mats["Obsidian"] = instance("MI_Wakaryu_Obsidian", shared("M_Obsidian"), STONE)
        slots = mesh.get_editor_property("materials")
        for i, slot in enumerate(slots):
            slot.material_interface = check(mats.get(str(slot.material_slot_name)[2:]), str(slot.material_slot_name))
            slots[i] = slot
        mesh.set_editor_property("materials", slots)
        yo.save(mesh.get_editor_property("skeleton"))
        yo.save(mesh)
        motions(mesh.get_editor_property("skeleton"))
        u.log(f"size_cm={mesh.get_bounds().box_extent * 2.}")
    u.log("HORO_WAKARYU_OK")


if __name__ == "__main__":
    main()
