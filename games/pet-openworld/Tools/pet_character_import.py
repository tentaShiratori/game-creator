"""Shared FBX importer for the boy, the pet forms and the spear."""
import math
import os
import traceback

import unreal

PROJECT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
LIB = unreal.EditorAssetLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def fbx_options():
    options = unreal.FbxImportUI()
    options.set_editor_property("import_mesh", True)
    options.set_editor_property("import_as_skeletal", True)
    options.set_editor_property("import_animations", True)
    options.set_editor_property("import_materials", False)
    options.set_editor_property("import_textures", False)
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

    return options


def static_options():
    options = unreal.FbxImportUI()
    options.set_editor_property("import_mesh", True)
    options.set_editor_property("import_as_skeletal", False)
    options.set_editor_property("import_animations", False)
    options.set_editor_property("import_materials", False)
    options.set_editor_property("import_textures", False)
    options.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
    options.set_editor_property("original_import_type", unreal.FBXImportType.FBXIT_STATIC_MESH)
    options.set_editor_property("automated_import_should_detect_type", False)
    data = options.get_editor_property("static_mesh_import_data")
    data.set_editor_property("combine_meshes", True)
    data.set_editor_property("auto_generate_collision", False)
    data.set_editor_property("convert_scene", True)
    data.set_editor_property("convert_scene_unit", True)
    data.set_editor_property("force_front_x_axis", False)
    return options


def run_import(filename, folder, name, options=None):
    require(os.path.isfile(filename), "Missing " + filename)
    # Resume after a material failure without reimporting already normalized takes.
    outputs = [folder + "/" + name]
    if options and options.get_editor_property("import_as_skeletal"):
        outputs.extend(outputs[0] + suffix for suffix in ("_Skeleton", "Idle", "Walk"))
    source_time = os.path.getmtime(filename)
    files = [os.path.join(PROJECT, "Content", path.removeprefix("/Game/") + ".uasset")
             for path in outputs]
    if all(os.path.isfile(path) and os.path.getmtime(path) >= source_time for path in files):
        unreal.log(f"[character_import] Reusing {outputs}")
        return outputs
    task = unreal.AssetImportTask()
    task.filename = filename
    task.destination_path = folder
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = True
    if options:
        task.options = options
    TOOLS.import_asset_tasks([task])
    paths = list(task.imported_object_paths)
    unreal.log(f"[character_import] {filename} -> {paths}")
    require(paths, "Nothing imported from " + filename)
    return paths


def import_texture(folder, tex, source):
    run_import(source, folder, tex)
    texture = LIB.load_asset(folder + "/" + tex)
    require(isinstance(texture, unreal.Texture2D), "Missing " + tex)
    return texture


def connect_surface(folder, name, stem):
    """Wire the packed ORM map (G roughness, B metallic) and the emissive map."""
    edit = unreal.MaterialEditingLibrary
    prop = unreal.MaterialProperty
    material = LIB.load_asset(folder + "/M_" + name)

    def sampler(output, texture, y, kind):
        node = edit.get_material_property_input_node(material, output)
        if not isinstance(node, unreal.MaterialExpressionTextureSample):
            node = edit.create_material_expression(material, unreal.MaterialExpressionTextureSample, -400, y)
        node.set_editor_property("texture", texture)
        node.set_editor_property("sampler_type", kind)
        return node

    orm = import_texture(folder, "T_" + name + "_ORM", stem + "_orm.png")
    orm.set_editor_property("srgb", False)
    orm.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    node = sampler(prop.MP_ROUGHNESS, orm, 300, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    require(edit.connect_material_property(node, "G", prop.MP_ROUGHNESS), "Cannot wire roughness")
    require(edit.connect_material_property(node, "B", prop.MP_METALLIC), "Cannot wire metallic")

    glow = import_texture(folder, "T_" + name + "_Emissive", stem + "_emissive.png")
    gain = edit.get_material_property_input_node(material, prop.MP_EMISSIVE_COLOR)
    if not isinstance(gain, unreal.MaterialExpressionMultiply):
        gain = edit.create_material_expression(material, unreal.MaterialExpressionMultiply, -150, 600)
        node = edit.create_material_expression(material, unreal.MaterialExpressionTextureSample, -400, 600)
        node.set_editor_property("texture", glow)
        require(edit.connect_material_expressions(node, "RGB", gain, "A"), "Cannot wire glow")
    gain.set_editor_property("const_b", 4.0)
    require(edit.connect_material_property(gain, "", prop.MP_EMISSIVE_COLOR), "Cannot wire emissive")
    edit.recompile_material(material)
    return material.get_path_name() + " ORM Emissive"


def connect_texture(mesh, folder, name, source):
    # Ignore Blender-local texture paths embedded in the FBX.
    tex = "T_" + name + "_BaseColor"
    texture = import_texture(folder, tex, source)
    path = folder + "/M_" + name
    material = (LIB.load_asset(path) if LIB.does_asset_exist(path) else
                TOOLS.create_asset("M_" + name, folder, unreal.Material, unreal.MaterialFactoryNew()))
    require(isinstance(material, unreal.Material), "Missing " + path)
    edit = unreal.MaterialEditingLibrary
    edit.set_base_material_usage(material, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH, True)
    prop = unreal.MaterialProperty.MP_BASE_COLOR
    sample = edit.get_material_property_input_node(material, prop)
    if not isinstance(sample, unreal.MaterialExpressionTextureSample):
        sample = edit.create_material_expression(material, unreal.MaterialExpressionTextureSample, -400, 0)
    sample.set_editor_property("texture", texture)
    require(edit.connect_material_property(sample, "", prop), "Cannot wire " + path)
    edit.recompile_material(material)
    slots = mesh.get_editor_property("materials")
    require(len(slots) == 1, "Expected one material slot")
    slot = slots[0].copy()
    slot.set_editor_property("material_interface", material)
    mesh.set_editor_property("materials", [slot])
    assigned = mesh.get_editor_property("materials")[0].get_editor_property("material_interface")
    node = edit.get_material_property_input_node(assigned, prop)
    require(node and node.get_editor_property("texture") == texture, "Base color disconnected")
    return path + " BaseColor=" + texture.get_path_name()


def normalize_take(folder, prefix, take, skeleton):
    path = folder + "/" + prefix + take
    candidates = []
    for item in LIB.list_assets(folder, recursive=False, include_folder=False):
        package = item.split(".")[0]
        if package.startswith(folder + "/" + prefix) and package.endswith(take):
            asset = LIB.load_asset(item)
            # A previous rename may have left a redirector to the canonical take.
            if not asset or asset.get_path_name().split(".")[0] != package:
                continue
            if isinstance(asset, unreal.AnimSequence) and asset.get_editor_property("skeleton") == skeleton:
                candidates.append(package)
    require(candidates, "Missing take " + take)
    candidates.sort(key=lambda item: (item != path, len(item), item))
    first = candidates.pop(0)
    if first != path:
        require(LIB.rename_asset(first, path), "Cannot rename " + first)
    for duplicate in candidates:
        require(LIB.delete_asset(duplicate), "Cannot remove " + duplicate)
        unreal.log("[character_import] Removed " + duplicate)
    sequence = LIB.load_asset(path)
    sequence.set_editor_property("loop", True)
    duration = sequence.get_play_length()
    require(duration > 0 and sequence.get_editor_property("loop"), "Invalid " + path)
    return f"{path} duration={duration:.3f}s loop=True"


def check_scale(transform, where):
    scale = transform.scale3d
    require(all(0.9 <= v <= 1.1 for v in (scale.x, scale.y, scale.z)),
            f"{where}: expected unit bone scale, got {scale}")


def check_boy_mesh(mesh):
    component = unreal.SkeletalMeshComponent()
    component.set_skeletal_mesh_asset(mesh)
    require(component.get_num_bones() > 0, "Empty boy skeleton")
    for i in range(component.get_num_bones()):
        check_scale(component.get_ref_pose_transform(i), f"SK_Boy reference {component.get_bone_name(i)}")


def check_boy_clip(mesh, seq):
    options = unreal.AnimPoseEvaluationOptions()
    options.optional_skeletal_mesh = mesh
    api = unreal.AnimPoseExtensions
    heights = []
    ground = any(word in seq.get_name().lower() for word in ("idle", "walk", "jog"))
    for fraction in (0, 0.2, 0.4, 0.6, 0.8, 1):
        time = fraction * seq.get_play_length()
        where = f"{seq.get_name()} at {time:.3f}s"
        pose = api.get_anim_pose_at_time(seq, time, options)
        bones = api.get_bone_names(pose)
        require({"root", "hips"} <= {str(b).lower() for b in bones}, where + ": missing Root/Hips")
        for bone in bones:
            check_scale(api.get_bone_pose(pose, bone, unreal.AnimPoseSpaces.LOCAL), f"{where} {bone}")
        hips = api.get_bone_pose(pose, "Hips", unreal.AnimPoseSpaces.WORLD)
        check_scale(hips, where + " component Hips")
        if seq.get_name() == "MM_Idle":
            # The boy faces component +Y before the character mesh yaw offset.
            positions = {str(b).lower().replace(".", "_"):
                         api.get_bone_pose(pose, b, unreal.AnimPoseSpaces.WORLD).translation
                         for b in bones}
            for side in ("l", "r"):
                toe = positions["toe_" + side]
                ankle = positions["foot_" + side]
                forward = toe.y - ankle.y
                horizontal = math.hypot(toe.x - ankle.x, forward)
                require(horizontal >= 6 and forward > 0 and toe.z >= -1.5,
                        f"{where} Toe_{side}: XY={horizontal:.2f} forward={forward:.2f} height={toe.z:.2f} cm")
            lean = positions["head"].y - hips.translation.y
            require(abs(lean) <= 9, f"{where} head forward of hips by {lean:.2f} cm")
        z = hips.translation.z
        low, high = (40, 90) if ground else (15, 115)
        require(low <= z <= high, f"{where}: Hips height {z} cm outside {low}-{high}")
        heights.append(round(z, 2))
    unreal.log(f"[boy_pose] {seq.get_name()} Hips cm={heights}")


def import_static(folder, name, source, material, length):
    path = folder + "/" + name
    run_import(source, folder, name, static_options())
    mesh = LIB.load_asset(path)
    require(isinstance(mesh, unreal.StaticMesh), "Missing " + path)
    require(len(mesh.get_editor_property("static_materials")) == 1, "Expected one material slot")
    mesh.set_material(0, LIB.load_asset(material))
    box = mesh.get_bounding_box()
    size = box.max.z - box.min.z
    require(abs(size - length) < 3, f"{path}: length {size:.1f} cm, expected {length}")
    return f"{path} z={box.min.z:.1f}..{box.max.z:.1f}cm"


def model_path(*parts):
    return os.path.abspath(os.path.join(PROJECT, "..", "..", "assets", "models", *parts))


def import_character(name, folder, height, texture, fbx=None, source=None, stem=None, extra=None):
    """extra(folder, base) runs before saving and returns more report lines."""
    stem = stem or name.lower()
    base = model_path(source or stem + "-claude")
    report = os.path.join(PROJECT, "Saved", name + "Import", "import_report.txt")
    lines = [name + " from " + base]
    try:
        LIB.make_directory(folder)
        prefix = "SK_" + name
        lines.extend(run_import(os.path.join(base, fbx or stem + ".fbx"), folder, prefix, fbx_options()))
        path = folder + "/" + prefix
        mesh = LIB.load_asset(path)
        require(isinstance(mesh, unreal.SkeletalMesh), "Missing " + path)
        skeleton = mesh.get_editor_property("skeleton")
        require(skeleton and skeleton == LIB.load_asset(path + "_Skeleton"), "Wrong skeleton")
        bounds = mesh.get_bounds()
        size = bounds.box_extent.z * 2
        bottom = bounds.origin.z - bounds.box_extent.z
        lines.append(f"height={size:.2f}cm bottom={bottom:.2f}cm")
        require(abs(size - height) < 10 and abs(bottom) < 6, "Unexpected bounds " + lines[-1])
        if name == "Boy":
            check_boy_mesh(mesh)
        for take in ("Idle", "Walk"):
            lines.append(normalize_take(folder, prefix, take, skeleton))
            if name == "Boy":
                check_boy_clip(mesh, LIB.load_asset(path + take))
        lines.append(connect_texture(mesh, folder, name, os.path.join(base, texture)))
        if extra:
            lines.extend(extra(folder, base))
        require(LIB.save_directory(folder, only_if_is_dirty=False, recursive=False), "Save failed")
        lines.append("OK")
    except Exception:
        lines.append(traceback.format_exc())
        raise
    finally:
        os.makedirs(os.path.dirname(report), exist_ok=True)
        with open(report, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        unreal.log("[character_import] " + report + "\n" + "\n".join(lines))
