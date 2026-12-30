"""Bake mannequin locomotion onto SK_Boy and configure the existing character BP."""
import os
import re
import sys

import unreal

sys.path.insert(0, os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "Tools"))
from pet_character_import import check_boy_clip, check_boy_mesh

LIB = unreal.EditorAssetLibrary
BOY = "/Game/Characters/Boy"
OUTPUT = BOY + "/Anims"
MANNEQUINS = "/Game/Characters/Mannequins"
BP = "/Game/ThirdPerson/Blueprints/BP_ThirdPersonCharacter"
CLIPS = ("MM_Idle", "Walk/MF_Unarmed_Walk_Fwd", "Jog/MF_Unarmed_Jog_Fwd",
         "Jump/MM_Jump", "Jump/MM_Fall_Loop", "Jump/MM_Land")


def require(ok, message):
    if not ok:
        raise RuntimeError("[setup_boy_player] " + message)


def load(path):
    asset = LIB.load_asset(path)
    require(asset, "Missing " + path)
    return asset


def create_or_load(name, cls, factory):
    path = BOY + "/" + name
    asset = (load(path) if LIB.does_asset_exist(path) else
             unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, BOY, cls, factory()))
    require(isinstance(asset, cls), "Invalid asset " + path)
    return asset


def make_rig(mesh, boy):
    name = "IK_Boy" if boy else "IK_MannequinForBoy"
    rig = create_or_load(name, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory)
    ctrl = unreal.IKRigController.get_controller(rig)
    require(ctrl.set_skeletal_mesh(mesh), "Cannot set mesh on " + name)
    # FBX import can sanitize Blender's .L and .R suffixes to _L and _R.
    component = unreal.SkeletalMeshComponent()
    component.set_skeletal_mesh_asset(mesh)
    bones = [str(component.get_bone_name(i)) for i in range(component.get_num_bones())]
    lookup = {bone.lower().replace(".", "_"): bone for bone in bones}
    unreal.log(f"[setup_boy_player] {name} bones={bones}")
    ctrl.set_retarget_root("Hips" if boy else "pelvis")
    ctrl.set_root_motion_bone(bones[0])
    for chain in list(ctrl.get_retarget_chains()):
        ctrl.remove_retarget_chain(chain.chain_name)

    def add(label, start, end):
        result = ctrl.add_retarget_chain(label, lookup[start.lower()], lookup[end.lower()], "None")
        require(str(result) == label, f"Cannot add {label} to {name}")

    add("Spine", "Spine" if boy else "spine_01", "Chest" if boy else "spine_05")
    add("Head", "Neck" if boy else "neck_01", "Head")
    for side, suffix in (("Left", "_l"), ("Right", "_r")):
        shoulder = ("Shoulder" if boy else "clavicle") + suffix
        add(side + "Clavicle", shoulder, shoulder)
        add(side + "Arm", "upperarm" + suffix, "hand" + suffix)
        add(side + "Leg", ("UpperLeg" if boy else "thigh") + suffix,
            ("Toe" if boy else "ball") + suffix)
    require(LIB.save_loaded_asset(rig, False), "Cannot save " + name)
    arms = [lookup[part + suffix] for suffix in ("_l", "_r")
            for part in ("shoulder", "upperarm", "lowerarm", "hand")] if boy else []
    return rig, arms


def valid_clip(seq, target):
    return (isinstance(seq, unreal.AnimSequence)
            and seq.get_editor_property("skeleton") == target.get_editor_property("skeleton")
            and seq.get_play_length() > 0)


def pending_clips(target):
    # Keep valid clips referenced by the native anim class. Never ask the batch
    # operation to overwrite an existing package via a numbered intermediate.
    names = {clip.split("/")[-1]: clip for clip in CLIPS}
    # All six clips share one retarget pose. A stale idle invalidates the set.
    idle_path = OUTPUT + "/MM_Idle"
    idle = load(idle_path) if LIB.does_asset_exist(idle_path) else None
    rebuild = not valid_clip(idle, target)
    if not rebuild:
        try:
            check_boy_clip(target, idle)
        except RuntimeError as error:
            unreal.log_warning(f"[setup_boy_player] Rebaking all clips: {error}")
            rebuild = True
    del idle
    pattern = re.compile("(" + "|".join(map(re.escape, names)) + r")(_?[0-9]+)?")
    for item in LIB.list_assets(OUTPUT, recursive=False, include_folder=False):
        path = item.split(".")[0]
        match = pattern.fullmatch(path.rsplit("/", 1)[-1])
        if not match:
            continue
        seq = load(path)
        require(isinstance(seq, unreal.AnimSequence) and seq.get_path_name().split(".")[0] == path,
                "Unexpected asset or redirector at " + path)
        if not rebuild and not match.group(2) and valid_clip(seq, target):
            unreal.log("[setup_boy_player] Reusing " + path)
            continue
        require(LIB.delete_loaded_asset(seq) and not LIB.does_asset_exist(path),
                "Failed to force-delete " + path)
        unreal.log("[setup_boy_player] Removed " + path)
    return [clip for name, clip in names.items() if not LIB.does_asset_exist(OUTPUT + "/" + name)]


def retarget(source, target):
    source_rig, _ = make_rig(source, False)
    target_rig, arms = make_rig(target, True)
    asset = create_or_load("RTG_MannequinToBoy", unreal.IKRetargeter, unreal.IKRetargetFactory)
    ctrl = unreal.IKRetargeterController.get_controller(asset)
    sides = unreal.RetargetSourceOrTarget
    ctrl.remove_all_ops()
    ctrl.set_ik_rig(sides.SOURCE, source_rig)
    ctrl.set_ik_rig(sides.TARGET, target_rig)
    ctrl.set_preview_mesh(sides.SOURCE, source)
    ctrl.set_preview_mesh(sides.TARGET, target)
    ctrl.add_default_ops()
    # Default stack is pelvis, FK, Run IK Rig, root motion, curves. No IK goals here.
    require(ctrl.remove_retarget_op(2), "Cannot remove unused IK solve")
    ctrl.auto_map_chains(unreal.AutoMapChainType.EXACT, True)
    for side in (sides.SOURCE, sides.TARGET):
        ctrl.reset_retarget_pose(ctrl.get_current_retarget_pose_name(side), [], side)
    ctrl.auto_align_bones(arms, unreal.RetargetAutoAlignMethod.CHAIN_TO_CHAIN, sides.TARGET)
    require(LIB.save_loaded_asset(asset, False), "Cannot save retargeter")

    LIB.make_directory(OUTPUT)
    pending = pending_clips(target)
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.source_mesh = source
    inputs.target_mesh = target
    inputs.ik_retarget_asset = asset
    inputs.target_path = OUTPUT
    inputs.include_referenced_assets = False
    inputs.overwrite_existing_files = False
    if pending:
        inputs.assets_to_retarget = [LIB.find_asset_data(MANNEQUINS + "/Anims/Unarmed/" + clip)
                                     for clip in pending]
        baked = unreal.IKRetargetBatchOperation.run_batch_retarget(inputs)
        require(len(baked) == len(pending), f"Retargeted only {len(baked)} clips")
    for clip in CLIPS:
        path = OUTPUT + "/" + clip.split("/")[-1]
        seq = load(path)
        require(valid_clip(seq, target), "Invalid " + path)
        seq.set_editor_property("loop", clip not in ("Jump/MM_Jump", "Jump/MM_Land"))
        seq.set_editor_property("force_root_lock", True)
        check_boy_clip(target, seq)
        require(LIB.save_loaded_asset(seq, False), "Cannot save " + path)
        unreal.log("[setup_boy_player] Verified " + path)


def configure_character(target):
    blueprint = load(BP)
    anim = unreal.load_class(None, "/Script/PetOpenWorld.PlayerBoyAnimInstance")
    require(anim, "Build PetOpenWorldEditor before running setup")
    cdo = unreal.get_default_object(blueprint.generated_class())
    mesh = cdo.get_editor_property("mesh")
    capsule = cdo.get_editor_property("capsule_component")
    blueprint.modify()
    cdo.modify()
    mesh.modify()
    capsule.modify()
    capsule.set_capsule_size(32.0, 73.0, False)
    mesh.set_skeletal_mesh_asset(target)
    mesh.set_editor_property("relative_location", unreal.Vector(0, 0, -73))
    mesh.set_editor_property("relative_rotation", unreal.Rotator(yaw=-90))
    mesh.set_editor_property("anim_class", anim)
    require(unreal.BlueprintEditorLibrary.compile_blueprint(blueprint), "Character compile failed")
    defaults = unreal.get_default_object(blueprint.generated_class())
    result = defaults.get_editor_property("mesh")
    require(result.get_skeletal_mesh_asset() == target and result.get_editor_property("anim_class") == anim
            and defaults.get_editor_property("capsule_component").get_unscaled_capsule_half_height() == 73,
            "Character defaults did not survive compile")
    require(LIB.save_loaded_asset(blueprint, False), "Cannot save character")
    unreal.log("[setup_boy_player] Saved " + BP)


boy_mesh = load(BOY + "/SK_Boy")
check_boy_mesh(boy_mesh)
retarget(load(MANNEQUINS + "/Meshes/SKM_Quinn_Simple"), boy_mesh)
configure_character(boy_mesh)
