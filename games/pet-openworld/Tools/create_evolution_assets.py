"""Rebuild the materials owned by the pet evolution stage."""
import unreal

ROOT = "/Game/Evolution"
assets = unreal.EditorAssetLibrary
edit = unreal.MaterialEditingLibrary


def node(mat, kind, x, y, **values):
    expr = edit.create_material_expression(mat, kind, x, y)
    if not expr:
        raise RuntimeError(f"Cannot create {kind} in {mat.get_name()}")
    for key, value in values.items():
        expr.set_editor_property(key, value)
    return expr


def wire(source, dest, pin):
    if not edit.connect_material_expressions(source, "", dest, pin):
        raise RuntimeError(f"Cannot connect {dest.get_name()}.{pin}")


def build(name, rgb, overlay=False, backdrop=False):
    path = f"{ROOT}/{name}"
    unreal.log(f"[Evolution] Building {path}")
    if assets.does_asset_exist(path):
        mat = assets.load_asset(path)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, ROOT, unreal.Material, unreal.MaterialFactoryNew()
        )
    if not isinstance(mat, unreal.Material):
        raise RuntimeError(f"Expected material at {path}")
    edit.delete_all_material_expressions(mat)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE if overlay
                            else unreal.BlendMode.BLEND_OPAQUE)
    if not backdrop:
        usage = (unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH if overlay
                 else unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
        edit.set_base_material_usage(mat, usage, True)

    color = node(mat, unreal.MaterialExpressionVectorParameter, -850, 0,
                 parameter_name="Tint", default_value=unreal.LinearColor(*rgb, 1.0))
    if backdrop:
        uv = node(mat, unreal.MaterialExpressionTextureCoordinate, -1150, 240)
        center = node(mat, unreal.MaterialExpressionConstant2Vector, -1150, 420, r=0.5, g=0.5)
        radius = node(mat, unreal.MaterialExpressionDistance, -900, 260)
        wire(uv, radius, "A")
        wire(center, radius, "B")
        falloff = node(mat, unreal.MaterialExpressionMultiply, -680, 260, const_b=2.4)
        wire(radius, falloff, "A")
        clamp = node(mat, unreal.MaterialExpressionSaturate, -480, 260)
        wire(falloff, clamp, "")
        edge = node(mat, unreal.MaterialExpressionConstant3Vector, -600, 80,
                    constant=unreal.LinearColor(0.008, 0.004, 0.04, 1))
        blend = node(mat, unreal.MaterialExpressionLinearInterpolate, -250, 0)
        wire(color, blend, "A")
        wire(edge, blend, "B")
        wire(clamp, blend, "Alpha")
        color = blend
    if overlay:
        glow = node(mat, unreal.MaterialExpressionScalarParameter, -300, 280,
                    parameter_name="Glow", default_value=0.0)
        if not edit.connect_material_property(glow, "", unreal.MaterialProperty.MP_OPACITY):
            raise RuntimeError(f"Cannot connect opacity in {path}")
    if not edit.connect_material_property(color, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR):
        raise RuntimeError(f"Cannot connect emission in {path}")
    edit.recompile_material(mat)
    if not assets.save_loaded_asset(mat, only_if_is_dirty=False):
        raise RuntimeError(f"Cannot save {path}")
    unreal.log(f"[Evolution] Saved {path}")


if not assets.does_directory_exist(ROOT) and not assets.make_directory(ROOT):
    raise RuntimeError(f"Cannot create {ROOT}")
build("M_Void", (0.04, 0.34, 1.1), backdrop=True)
build("M_Circuit", (0.15, 5.0, 10.0))
build("M_Spark", (6.0, 2.5, 10.0))
build("M_Aura", (25.0, 28.0, 32.0), overlay=True)
unreal.log("[Evolution] All four materials ready")
