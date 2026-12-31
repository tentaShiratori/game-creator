"""Run in the UE editor after create_assets.py."""
from pathlib import Path
import unreal as u

ROOT = "/Game/Horo/Youryu"
SOURCE = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())) / "SourceArt/youryu/youryu.fbx"
TAKES = "SitIdle OfferPaw OfferHold Snort Droop Idle Walk Trot Run Scrape".split()
SLOTS = ["Obsidian", "Ember", "EyeIris", "EyePupil", "HornFracture", "Fang"]
assets = u.get_editor_subsystem(u.EditorAssetSubsystem)
tools = u.AssetToolsHelpers.get_asset_tools()
edit = u.MaterialEditingLibrary

COMMON = dict(convert_scene=True, convert_scene_unit=True, force_front_x_axis=False,
              import_meshes_in_bone_hierarchy=True)


def check(value, message):
    if not value:
        raise RuntimeError(message)
    return value


def props(obj, **values):
    for key, value in values.items():
        obj.set_editor_property(key, value)
    return obj


def save(obj):
    check(assets.save_loaded_asset(obj, False), "Cannot save " + obj.get_name())


def existing(name):
    path = ROOT + "/" + name
    return assets.load_asset(path) if assets.does_asset_exist(path) else None


def fresh(name):
    path = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_content_dir())) / f"Horo/Youryu/{name}.uasset"
    return path.is_file() and path.stat().st_mtime >= SOURCE.stat().st_mtime and existing(name)


def run_import(options, name):
    task = props(u.AssetImportTask(), filename=str(SOURCE), destination_path=ROOT,
                 destination_name=name, options=options, automated=True, replace_existing=True, save=True)
    flag = "Interchange.FeatureFlags.Import.FBX"
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    interchange = u.SystemLibrary.get_console_variable_bool_value(flag)
    try:
        if interchange:
            u.SystemLibrary.execute_console_command(world, flag + " 0")
        tools.import_asset_tasks([task])
    finally:
        if interchange:
            u.SystemLibrary.execute_console_command(world, flag + " 1")
    check(task.imported_object_paths, "FBX import failed: " + name)


def import_mesh():
    check(SOURCE.is_file(), str(SOURCE))
    if fresh("SK_Youryu"):
        u.log("Reusing existing SK_Youryu")
        return existing("SK_Youryu")
    kind = u.FBXImportType.FBXIT_SKELETAL_MESH
    options = props(u.FbxImportUI(), automated_import_should_detect_type=False,
                    mesh_type_to_import=kind, original_import_type=kind, import_mesh=True,
                    import_as_skeletal=True, import_animations=False, import_materials=False,
                    import_textures=False, create_physics_asset=False)
    props(options.get_editor_property("skeletal_mesh_import_data"), **COMMON,
          vertex_color_import_option=u.VertexColorImportOption.REPLACE,
          normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
          use_t0_as_ref_pose=False, update_skeleton_reference_pose=False, preserve_smoothing_groups=True)
    run_import(options, "SK_Youryu")
    return check(existing("SK_Youryu"), "Missing SK_Youryu. Check legacy FBX importer settings.")


def import_takes(rig):
    """Reimporting a mesh skips its animations, so the takes come in on their own."""
    if all(fresh("AS_Youryu_" + name) for name in TAKES):
        u.log("Reusing existing takes")
        return
    for name in TAKES:
        if existing("AS_Youryu_" + name):
            check(assets.delete_asset(ROOT + "/AS_Youryu_" + name), "Cannot replace " + name)
    kind = u.FBXImportType.FBXIT_ANIMATION
    options = props(u.FbxImportUI(), automated_import_should_detect_type=False,
                    mesh_type_to_import=kind, original_import_type=u.FBXImportType.FBXIT_SKELETAL_MESH,
                    import_mesh=False, import_as_skeletal=True, import_animations=True,
                    import_materials=False, import_textures=False, skeleton=rig)
    props(options.get_editor_property("anim_sequence_import_data"), **COMMON,
          animation_length=u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,
          use_default_sample_rate=True, preserve_local_transform=True)
    run_import(options, "Youryu")


def clips(rig):
    result = {}
    for path in assets.list_assets(ROOT, recursive=False, include_folder=False):
        seq = assets.load_asset(path)
        if not isinstance(seq, u.AnimSequence) or seq.get_editor_property("skeleton") != rig:
            continue
        # SitIdle must be matched before Idle.
        take = next((t for t in TAKES if seq.get_name().lower().endswith(t.lower())), None)
        if take and seq not in result.setdefault(take, []):
            result[take].append(seq)
    normalized = {}
    for take in TAKES:
        target = "AS_Youryu_" + take
        candidates = check(result.get(take), "Missing take " + take)
        seq = existing(target) or candidates[0]
        if seq.get_name() != target:
            check(assets.rename_asset(seq.get_path_name(), ROOT + "/" + target), "Rename " + take)
        check(seq.get_play_length() > 0, "Empty " + take)
        save(seq)
        normalized[take] = seq
        u.log(f"{target} seconds={seq.get_play_length():.4f}")
    return normalized


def surface(slot):
    name = "M_Youryu" + slot
    mat = existing(name) or tools.create_asset(name, ROOT, u.Material, u.MaterialFactoryNew())
    edit.delete_all_material_expressions(mat)
    edit.set_base_material_usage(mat, u.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    row = 0

    def node(kind, **values):
        nonlocal row
        row += 1
        expr = edit.create_material_expression(mat, getattr(u, "MaterialExpression" + kind),
                                               -1800 + 250 * (row % 6), 240 * (row // 6))
        return props(expr, **values)

    def param(key, value):
        if isinstance(value, tuple):
            return node("VectorParameter", parameter_name=key, default_value=u.LinearColor(*value, 1.))
        return node("ScalarParameter", parameter_name=key, default_value=float(value))

    def op(kind, **inputs):
        expr = node(kind)
        for pin, src in inputs.items():
            source, output = src if isinstance(src, tuple) else (src, "")
            check(edit.connect_material_expressions(source, output, expr, "" if pin == "Input" else pin), kind + "." + pin)
        return expr

    def mul(a, b):
        return op("Multiply", A=a, B=b)

    def add(a, b):
        return op("Add", A=a, B=b)

    def color(src, prop="BASE_COLOR"):
        check(edit.connect_material_property(src, "", getattr(u.MaterialProperty, "MP_" + prop)), prop)

    if slot == "Obsidian":
        vertex = node("VertexColor")
        r, g, b = [(vertex, c) for c in "RGB"]
        edge = node("Fresnel")
        phase = add(mul(r, param("Variation", .62)), mul(edge, param("Angle", .38)))
        green = param("Green", (.012, .14, .096))
        blue = param("Blue", (.025, .055, .17))
        violet = param("Violet", (.11, .028, .155))
        left = op("LinearInterpolate", A=green, B=blue, Alpha=phase)
        right = op("LinearInterpolate", A=blue, B=violet, Alpha=phase)
        tint = op("LinearInterpolate", A=left, B=right, Alpha=phase)
        amount = mul(mul(g, add(edge, param("Sheen", .18))), param("IridescenceStrength", .09))
        color(add(param("BaseColor", (.009, .010, .017)), mul(tint, amount)))
        color(add(param("Roughness", .27), mul(r, param("FacetDelta", .08))), "ROUGHNESS")
        rim = mul(param("RimColor", (.28, .33, .46)), mul(edge, param("RimStrength", .045)))
        glow = mul(param("EmberColor", (1., .21, .023)), mul(b, param("CrackGlow", 0.)))
        color(add(rim, glow), "EMISSIVE_COLOR")
    elif slot == "Ember":
        props(mat, shading_model=u.MaterialShadingModel.MSM_DEFAULT_LIT)
        vertex = node("VertexColor")
        b = (vertex, "B")
        # G < 0.05 identifies the crystal, as in PrepareYouryu.
        scaled = mul((vertex, "G"), node("Constant", r=20.))
        cracks = op("Floor", Input=op("Saturate", Input=scaled))
        core = mul(param("Power", 2.), b)
        falloff = props(op("Power", Base=b), const_exponent=1.6)
        veins = mul(param("CrackGlow", 0.), falloff)
        intensity = op("LinearInterpolate", A=core, B=veins, Alpha=cracks)
        color(param("BaseColor", (.009, .010, .017)))
        color(add(param("Roughness", .38), mul((vertex, "R"), param("FacetDelta", .08))), "ROUGHNESS")
        color(mul(param("EmberColor", (1., .24, .025)), intensity), "EMISSIVE_COLOR")
    elif slot == "EyeIris":
        color(node("VertexColor"))
        color(param("Roughness", .24), "ROUGHNESS")
    else:
        hues = dict(EyePupil=(.001, .0006, .0005), Fang=(.6, .49, .39), HornFracture=(.054, .049, .059))
        color(param("BaseColor", hues[slot]))
        color(param("Roughness", .33 if slot == "EyePupil" else .62), "ROUGHNESS")
    errors = edit.recompile_material(mat)
    check(not errors, f"{name} {errors}")
    save(mat)
    return mat


def instance(parent, state, rough, iridescence, glow):
    name = "MI_Youryu_" + state
    mi = existing(name) or tools.create_asset(name, ROOT, u.MaterialInstanceConstant,
                                              u.MaterialInstanceConstantFactoryNew())
    edit.set_material_instance_parent(mi, parent)
    for key, val in dict(Roughness=rough, IridescenceStrength=iridescence, CrackGlow=glow).items():
        check(edit.set_material_instance_scalar_parameter_value(mi, key, val), key)
    edit.update_material_instance(mi)
    save(mi)
    return mi


def main():
    mesh = import_mesh()
    rig = mesh.get_editor_property("skeleton")
    slots = mesh.get_editor_property("materials")
    names = [str(s.material_slot_name) for s in slots]
    check(sorted(names) == sorted("M_" + key for key in SLOTS), str(names))
    error = u.YouryuImportLibrary.prepare_youryu(mesh, names.index("M_Ember"))
    check(not error, error)
    save(rig)
    import_takes(rig)
    seqs = clips(rig)
    comp = u.SkeletalMeshComponent()
    comp.set_skeletal_mesh_asset(mesh)
    extent = mesh.get_bounds().box_extent
    u.log(f"size_cm={extent * 2.0} bones={comp.get_num_bones()} colors=True (verified LOD0)")
    check(48 < extent.z*2 < 76, "Check FBX scale")
    api = u.AnimPoseExtensions
    options = u.AnimPoseEvaluationOptions()
    options.optional_skeletal_mesh = mesh
    for name in ("SitIdle", "OfferHold"):
        seq = seqs[name]
        pose = api.get_anim_pose_at_time(seq, seq.get_play_length()*.5, options)
        for bone in ("head", "hand_l", "spine_02"):
            point = api.get_bone_pose(pose, bone, u.AnimPoseSpaces.WORLD).translation
            u.log(f"{name} component {bone}={point}")
        if name == "SitIdle":
            idx = comp.get_bone_index("clavicle_l")
            check(idx >= 0, "clavicle_l missing")
            ref = comp.get_ref_pose_transform(idx).translation
            sample = api.get_bone_pose(pose, "clavicle_l", u.AnimPoseSpaces.LOCAL).translation
            u.log(f"clavicle_l ref={ref} seated={sample}")
            check((sample-ref).length() > .1, "SitIdle clavicle_l lost translation")
    materials = {key: surface(key) for key in SLOTS}
    instance(materials["Obsidian"], "Full", .23, 1.5, 4.)
    materials["Obsidian"] = instance(materials["Obsidian"], "Spent", .38, .085, 0.)
    for i, key in enumerate(names):
        material = materials[key[2:]]
        slot = slots[i]
        slot.material_interface = material
        slots[i] = slot
        u.log(f"{key} -> {material.get_name()}")
    mesh.set_editor_property("materials", slots)
    save(mesh)
    u.log("HORO_YOURYU_OK")


main()
