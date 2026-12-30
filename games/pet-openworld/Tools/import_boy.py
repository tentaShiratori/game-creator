import os
import sys

import unreal

sys.path.insert(0, os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "Tools"))
from pet_character_import import import_character

import_character("Boy", "/Game/Characters/Boy", 145, "textures/boy_basecolor.png", "boy_ue.fbx")
