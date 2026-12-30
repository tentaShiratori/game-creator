"""Import assets/models/slime/slime.fbx with all battle animations into /Game/Enemies/Slime."""
import os
import sys

import unreal

PROJECT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
sys.path.insert(0, os.path.join(PROJECT, "Tools"))
from pet_character_import import LIB, connect_texture, fbx_options, normalize_take, require, run_import

FOLDER = "/Game/Enemies/Slime"
MESH = FOLDER + "/SK_Slime"
SOURCE = os.path.abspath(os.path.join(PROJECT, "..", "..", "assets", "models", "slime"))
LOOPING = ("Idle", "Walk")
ONE_SHOT = ("Attack", "Spit", "Hit", "Faint")


def make_glossy():
    """Wet surface with a bright rim that suggests light passing through jelly."""
    edit = unreal.MaterialEditingLibrary
    prop = unreal.MaterialProperty
    material = LIB.load_asset(FOLDER + "/M_Slime")
    color = edit.get_material_property_input_node(material, prop.MP_BASE_COLOR)
    if edit.get_material_property_input_node(material, prop.MP_ROUGHNESS):
        return
    rough = edit.create_material_expression(material, unreal.MaterialExpressionConstant, -400, 250)
    rough.set_editor_property("r", 0.18)
    fresnel = edit.create_material_expression(material, unreal.MaterialExpressionFresnel, -400, 350)
    fresnel.set_editor_property("exponent", 3.0)
    rim = edit.create_material_expression(material, unreal.MaterialExpressionMultiply, -200, 300)
    strength = edit.create_material_expression(material, unreal.MaterialExpressionMultiply, -50, 300)
    strength.set_editor_property("const_b", 0.6)
    require(edit.connect_material_property(rough, "", prop.MP_ROUGHNESS), "Cannot wire roughness")
    require(edit.connect_material_expressions(color, "", rim, "A"), "Cannot wire rim color")
    require(edit.connect_material_expressions(fresnel, "", rim, "B"), "Cannot wire rim mask")
    require(edit.connect_material_expressions(rim, "", strength, "A"), "Cannot wire rim strength")
    require(edit.connect_material_property(strength, "", prop.MP_EMISSIVE_COLOR), "Cannot wire emissive")
    edit.recompile_material(material)


LIB.make_directory(FOLDER)
run_import(os.path.join(SOURCE, "slime.fbx"), FOLDER, "SK_Slime", fbx_options())
mesh = LIB.load_asset(MESH)
require(isinstance(mesh, unreal.SkeletalMesh), "Missing " + MESH)
skeleton = mesh.get_editor_property("skeleton")
bounds = mesh.get_bounds()
height = bounds.box_extent.z * 2
bottom = bounds.origin.z - bounds.box_extent.z
lines = [f"height={height:.1f}cm bottom={bottom:.1f}cm"]
require(50 < height < 72 and abs(bottom) < 6, "Unexpected bounds " + lines[0])
for take in LOOPING + ONE_SHOT:
    lines.append(normalize_take(FOLDER, "SK_Slime", take, skeleton))
for take in ONE_SHOT:
    LIB.load_asset(MESH + take).set_editor_property("loop", False)
lines.append(connect_texture(mesh, FOLDER, "Slime", os.path.join(SOURCE, "slime_basecolor.png")))
make_glossy()
require(LIB.save_directory(FOLDER, only_if_is_dirty=False, recursive=False), "Save failed")
unreal.log("[import_slime] OK\n" + "\n".join(lines))
