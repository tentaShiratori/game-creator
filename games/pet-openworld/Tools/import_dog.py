"""Import assets/models/dog/dog.fbx as a skeletal mesh with Idle/Walk animations."""

from __future__ import annotations

import os

import unreal


PROJECT_DIR = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
REPO_ROOT = os.path.abspath(os.path.join(PROJECT_DIR, "..", ".."))
FBX_PATH = os.path.join(REPO_ROOT, "assets", "models", "dog", "dog.fbx")
DEST_PATH = "/Game/Pets/Dog"
REPORT_PATH = os.path.join(PROJECT_DIR, "Saved", "DogImport", "import_report.txt")


def log(message: str) -> None:
    unreal.log("[import_dog] " + message)


def ensure_dir(path: str) -> None:
    unreal.EditorAssetLibrary.make_directory(path)


def import_fbx() -> list[str]:
    if not os.path.isfile(FBX_PATH):
        raise RuntimeError("FBX not found: " + FBX_PATH)

    ensure_dir(DEST_PATH)

    options = unreal.FbxImportUI()
    options.set_editor_property("import_mesh", True)
    options.set_editor_property("import_as_skeletal", True)
    options.set_editor_property("import_animations", True)
    options.set_editor_property("import_materials", True)
    options.set_editor_property("import_textures", True)
    options.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    options.set_editor_property("original_import_type", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    options.set_editor_property("automated_import_should_detect_type", False)
    options.set_editor_property("create_physics_asset", True)

    skeletal_data = options.get_editor_property("skeletal_mesh_import_data")
    skeletal_data.set_editor_property("import_morph_targets", False)
    skeletal_data.set_editor_property("convert_scene", True)
    skeletal_data.set_editor_property("convert_scene_unit", True)
    skeletal_data.set_editor_property("force_front_x_axis", False)
    skeletal_data.set_editor_property("import_meshes_in_bone_hierarchy", True)
    skeletal_data.set_editor_property("update_skeleton_reference_pose", False)
    skeletal_data.set_editor_property("use_t0_as_ref_pose", False)
    skeletal_data.set_editor_property("preserve_smoothing_groups", True)
    skeletal_data.set_editor_property("import_mesh_lods", False)

    anim_data = options.get_editor_property("anim_sequence_import_data")
    anim_data.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    anim_data.set_editor_property("import_meshes_in_bone_hierarchy", True)
    anim_data.set_editor_property("convert_scene", True)
    anim_data.set_editor_property("convert_scene_unit", True)
    anim_data.set_editor_property("force_front_x_axis", False)

    texture_data = options.get_editor_property("texture_import_data")
    if texture_data:
        texture_data.set_editor_property("material_search_location", unreal.MaterialSearchLocation.LOCAL)

    task = unreal.AssetImportTask()
    task.set_editor_property("filename", FBX_PATH)
    task.set_editor_property("destination_path", DEST_PATH)
    task.set_editor_property("destination_name", "SK_Dog")
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("automated", True)
    task.set_editor_property("save", True)
    task.set_editor_property("options", options)

    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    imported = list(task.get_editor_property("imported_object_paths") or [])
    log("Imported paths: " + ", ".join(imported) if imported else "Imported paths: (none)")
    cleanup_duplicate_anims()
    return imported


def cleanup_duplicate_anims() -> None:
    # FBX bake can emit both action names (Idle/Walk) and armature-prefixed takes.
    duplicates = [
        DEST_PATH + "/SK_DogDogArmature_Idle",
        DEST_PATH + "/SK_DogDogArmature_Walk",
    ]
    for asset_path in duplicates:
        if unreal.EditorAssetLibrary.does_asset_exist(asset_path):
            unreal.EditorAssetLibrary.delete_asset(asset_path)
            log("Deleted duplicate " + asset_path)


def describe_assets() -> list[str]:
    lines: list[str] = []
    assets = unreal.EditorAssetLibrary.list_assets(DEST_PATH, recursive=True, include_folder=False)
    lines.append("assets:")
    for asset_path in assets:
        asset = unreal.EditorAssetLibrary.load_asset(asset_path)
        class_name = asset.get_class().get_name() if asset else "None"
        lines.append("  {} [{}]".format(asset_path, class_name))

        if isinstance(asset, unreal.SkeletalMesh):
            bounds = asset.get_bounds()
            origin = bounds.origin
            extent = bounds.box_extent
            lines.append(
                "    bounds origin=({:.2f},{:.2f},{:.2f}) extent=({:.2f},{:.2f},{:.2f})".format(
                    origin.x, origin.y, origin.z, extent.x, extent.y, extent.z
                )
            )
            skeleton = asset.get_editor_property("skeleton")
            lines.append("    skeleton={}".format(skeleton.get_path_name() if skeleton else "None"))
            materials = asset.get_editor_property("materials")
            lines.append("    materials={}".format(len(materials) if materials else 0))
            if materials:
                for index, slot in enumerate(materials):
                    mat = slot.get_editor_property("material_interface")
                    slot_name = slot.get_editor_property("material_slot_name")
                    lines.append(
                        "      [{}] {} -> {}".format(
                            index,
                            slot_name,
                            mat.get_path_name() if mat else "None",
                        )
                    )

        if isinstance(asset, unreal.AnimSequence):
            length = asset.get_editor_property("sequence_length")
            skeleton = asset.get_editor_property("skeleton")
            lines.append(
                "    length={:.3f} skeleton={}".format(
                    length, skeleton.get_path_name() if skeleton else "None"
                )
            )

    return lines


def main() -> None:
    log("FBX: " + FBX_PATH)
    imported = import_fbx()
    lines = ["fbx=" + FBX_PATH, "imported=" + ",".join(imported)]
    lines.extend(describe_assets())
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    for line in lines:
        log(line)
    unreal.EditorAssetLibrary.save_directory(DEST_PATH, only_if_is_dirty=False, recursive=True)
    log("Wrote " + REPORT_PATH)


main()
