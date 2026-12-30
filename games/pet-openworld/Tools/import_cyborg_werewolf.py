import os
import sys

import unreal

sys.path.insert(0, os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "Tools"))
from pet_character_import import connect_surface, import_character, import_static


def surface_and_spear(folder, base):
    # The spear shares the texture set and material of the cyborg.
    return [
        connect_surface(folder, "CyborgWerewolf", os.path.join(base, "cyborg_werewolf")),
        import_static(folder, "SM_MechSpear", os.path.join(base, "mech_spear.fbx"), folder + "/M_CyborgWerewolf", 230),
    ]


import_character("CyborgWerewolf", "/Game/Pets/CyborgWerewolf", 195, "cyborg_werewolf_basecolor.png",
                 source="werewolf-claude", stem="cyborg_werewolf", extra=surface_and_spear)
