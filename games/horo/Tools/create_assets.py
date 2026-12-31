from pathlib import Path
import unreal as u

lib = u.MaterialEditingLibrary
assets = u.get_editor_subsystem(u.EditorAssetSubsystem)
tools = u.AssetToolsHelpers.get_asset_tools()
root = "/Game/Horo"


def material(name, kind):
    path = root + "/" + name
    mat = assets.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(
        name, root, u.Material, u.MaterialFactoryNew())
    if not isinstance(mat, u.Material):
        raise RuntimeError(path)
    lib.delete_all_material_expressions(mat)
    mat.set_editor_property("two_sided", True)
    if kind != "surface":
        mat.set_editor_property("shading_model", u.MaterialShadingModel.MSM_UNLIT)
    if kind == "glow":
        mat.set_editor_property("blend_mode", u.BlendMode.BLEND_TRANSLUCENT)

    def node(cls, x, y, **props):
        obj = lib.create_material_expression(mat, getattr(u, "MaterialExpression" + cls), x, y)
        for k, v in props.items():
            obj.set_editor_property(k, v)
        return obj

    def param(key, value, y):
        cls = "VectorParameter" if isinstance(value, tuple) else "ScalarParameter"
        default = u.LinearColor(*value, 1.0) if isinstance(value, tuple) else value
        return node(cls, -1100, y, parameter_name=key, default_value=default)

    def op(cls, x, y, **inputs):
        result = node(cls, x, y)
        for pin, src in inputs.items():
            if not lib.connect_material_expressions(src, "", result, "" if pin == "Input" else pin):
                raise RuntimeError(cls + "." + pin)
        return result

    def output(src, key):
        if not lib.connect_material_property(src, "", getattr(u.MaterialProperty, "MP_" + key)):
            raise RuntimeError(key)

    if kind in ("ember", "spill"):
        mat.set_editor_property("blend_mode", u.BlendMode.BLEND_ADDITIVE)
        uv = node("TextureCoordinate", -2100, 0)
        offset = op("Subtract", -1900, 0, A=uv, B=node("Constant", -2100, 170, r=.5))
        radius2 = op("DotProduct", -1700, 0, A=offset, B=offset)
        radial = op("Multiply", -1500, 0, A=radius2, B=node("Constant", -1700, 200, r=4.))
        edge = op("Saturate", -1260, 0, Input=op("OneMinus", -1380, 0, Input=radial))
        soft = op("Multiply", -990, 0, A=edge, B=edge)
        if kind == "ember":
            core = soft
            for i in range(5):
                core = op("Multiply", -800+175*i, 0, A=core, B=core)
            haze = op("Multiply", -430, 220, A=soft, B=param("Haze", .12, 230))
            falloff = op("Add", 120, 0, A=core, B=haze)
        else:
            pos = node("WorldPosition", -1800, 490)
            along = op("DotProduct", -830, 450, A=pos, B=param("Axis", (.004, 0., 0.), 510))
            ramp = op("Subtract", -630, 450, A=along, B=param("Start", .8, 750))
            falloff = op("Multiply", -350, 0, A=soft, B=op("Saturate", -430, 450, Input=ramp))
        light = op("Multiply", 360, 0, A=param("Color", (1., .28, .04), -400),
                   B=param("Strength", 1., -170))
        output(falloff, "OPACITY")
    elif kind == "rift":
        mat.set_editor_property("blend_mode", u.BlendMode.BLEND_MASKED)
        pos = node("WorldPosition", -2000, 0)

        def axis(channel, y):
            mask = op("ComponentMask", -1780, y, Input=pos)
            for c in "rgba":
                mask.set_editor_property(c, c == channel)
            return mask

        horizontal = op("Multiply", -870, -200, A=axis("g", -200), B=param("InvWidth", .025, -480))
        vertical = op("Multiply", -870, 180, A=axis("b", 180), B=param("InvHeight", -1./155., 400))
        uv = op("AppendVector", -480, 20,
                A=op("Add", -670, -200, A=horizontal, B=param("OffsetU", .5, -660)),
                B=op("Add", -670, 200, A=vertical, B=param("OffsetV", 163./155, 600)))
        sample = node("TextureSample", -270, 0, texture=assets.load_asset(root + "/RiftForest"))
        if not lib.connect_material_expressions(uv, "", sample, ""):
            raise RuntimeError("Rift UV")
        if not lib.connect_material_property(sample, "A", u.MaterialProperty.MP_OPACITY_MASK):
            raise RuntimeError("Rift alpha")
        light = op("Multiply", 10, 0, A=sample, B=param("Gain", 1.32, 850))
    elif kind == "surface":
        output(param("Color", (.5, .5, .5), -500), "BASE_COLOR")
        output(param("Roughness", .7, -250), "ROUGHNESS")
        output(param("Metallic", 0., -100), "METALLIC")
        light = op("Multiply", -300, 100, A=param("EmissiveColor", (0., 0., 0.), 100),
                   B=param("EmissiveStrength", 0., 360))
    elif kind == "glow":
        light = op("Multiply", -300, 0, A=param("Color", (1., .45, .2), 0),
                   B=param("Strength", 1., 250))
        output(param("Opacity", .5, 420), "OPACITY")
    else:
        pos = node("WorldPosition", -1600, 520)
        z = op("ComponentMask", -1350, 520, Input=pos)
        for channel in "rgba":
            z.set_editor_property(channel, channel == "b")
        t = op("Multiply", -840, 520, A=z, B=param("ScaleZ", 1./460, 750))
        t = op("Saturate", -620, 520, Input=t)
        base = param("Low", (.36, .235, .227), -440)
        mid = param("Middle", (.198, .198, .205), -180)
        top = param("High", (.198, .198, .205), 100)

        def ramp(key, vector, y):
            direction = op("DotProduct", -800, y, A=pos, B=param(key, vector, y))
            return op("Saturate", -550, y, Input=direction)

        weight = op("Multiply", -300, 1100, A=ramp("East", (.00045, 0., 0.), 1000),
                    B=ramp("South", (0., -.00065, 0.), 1300))
        base = op("LinearInterpolate", -850, -340, A=top, B=base, Alpha=weight)
        lower = op("LinearInterpolate", -590, -280, A=base, B=mid, Alpha=t)
        upper = op("LinearInterpolate", -590, 0, A=mid, B=top, Alpha=t)
        light = op("LinearInterpolate", -290, -100, A=lower, B=upper, Alpha=t)
    output(light, "EMISSIVE_COLOR")
    errors = lib.recompile_material(mat)
    if errors or not assets.save_loaded_asset(mat, False):
        raise RuntimeError(f"{path} {errors}")


def main():
    level = "/Game/Maps/L_Farewell"
    levels = u.get_editor_subsystem(u.LevelEditorSubsystem)
    if not assets.does_asset_exist(level):
        if not levels.new_level(level) or not levels.save_current_level():
            raise RuntimeError(level)
    texture_task = u.AssetImportTask()
    for key, value in dict(filename=str(Path(__file__).parent / "textures" / "RiftForest.png"),
                           destination_path=root, automated=True, replace_existing=True, save=True).items():
        texture_task.set_editor_property(key, value)
    tools.import_asset_tasks([texture_task])
    if not texture_task.get_editor_property("imported_object_paths"):
        raise RuntimeError("RiftForest import failed")
    forest = assets.load_asset(root + "/RiftForest")
    forest.set_editor_property("srgb", True)
    forest.set_editor_property("address_x", u.TextureAddress.TA_CLAMP)
    forest.set_editor_property("address_y", u.TextureAddress.TA_CLAMP)
    if not assets.save_loaded_asset(forest, False):
        raise RuntimeError("RiftForest save failed")
    for suffix, kind in [("Surface", "surface"), ("Glow", "glow"), ("Dawn", "sky"), ("Rift", "rift"),
                         ("Ember", "ember"), ("Spill", "spill")]:
        material("M_Horo" + suffix, kind)
    task = u.AssetImportTask()
    for k, v in dict(filename=str(Path(__file__).parent / "audio" / "Wind.wav"),
                     destination_path=root, automated=True, replace_existing=True, save=True).items():
        task.set_editor_property(k, v)
    tools.import_asset_tasks([task])
    if not task.get_editor_property("imported_object_paths"):
        raise RuntimeError("Wind import failed")
    wind = assets.load_asset(root + "/Wind")
    wind.set_editor_property("looping", True)
    if not assets.save_loaded_asset(wind, False):
        raise RuntimeError("Wind save failed")
    u.log("HORO_ASSETS_OK")


main()