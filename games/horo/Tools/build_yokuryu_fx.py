"""翼から舞う火の粉と、縁からちぎれる炎 NS_YokuryuFire を作る。import_yokuryu.py のあとに動かす。

エディターの起動に -EnablePlugins=NiagaraToolsets が要る（作るときだけ。ゲームには要らない）。
NS_YokuryuFire は、翼龍の SkeletalMeshComponent の子に付けると、膜の上から粒を出す。
"""
import json
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo

NAME = "NS_YokuryuFire"
SYSTEM = None
FOUNTAIN = "/Niagara/DefaultAssets/Templates/Emitters/Fountain"
MODULES = "/Niagara/Modules/"
SPAWN, UPDATE, EMIT = "ParticleSpawnScript", "ParticleUpdateScript", "EmitterUpdateScript"


def path(p):
    return {"refPath": f"{p}.{p.rsplit('/', 1)[-1]}"}


def tool(name, **args):
    r = u.ToolsetRegistry.execute_tool("NiagaraToolsets.NiagaraToolset_System", name, json.dumps(args))
    error = r.get_editor_property("error")
    yo.check(not error, f"{name}: {error}")
    value = r.get_editor_property("value")
    value = json.loads(value) if value else None
    return value.get("returnValue", value) if isinstance(value, dict) else value


class Emitter:
    def __init__(self, name):
        self.name = name
        tool("AddEmitter", system=SYSTEM, templateEmitter=path(FOUNTAIN), emitterName=name)

    def ref(self, script=None, module=None, inputs=(), **more):
        r = {"system": SYSTEM, "emitterName": self.name, **more}
        if script:
            r["scriptName"] = script
        if module:
            r["moduleName"] = module
        if inputs:
            r["inputNameStack"] = list(inputs)
        return r

    def add(self, script, asset):
        return tool("AddModule", moduleLocationRef=self.ref(script), moduleAsset=path(MODULES + asset))["moduleName"]

    def remove(self, script, module):
        tool("RemoveModule", moduleRef=self.ref(script, module))

    def put(self, script, module, inputs, value):
        inputs = [inputs] if isinstance(inputs, str) else inputs
        if isinstance(value, tuple):
            data = {"struct": {"refPath": "/Script/CoreUObject.Vector3f"}, "value": dict(zip("xyz", value))}
        elif isinstance(value, dict):
            data = value
        else:
            data = {"struct": {"refPath": "/Script/Niagara.NiagaraFloat"}, "value": {"value": value}}
        tool("SetStackInputData", stackInputRef=self.ref(script, module, inputs), inputData=data)

    def pick(self, script, module, key, shown):
        """選択肢を、画面に出る名前で選ぶ。"""
        ref = self.ref(script, module, [key])
        now = next(i for i in tool("GetModuleInputValues", moduleRef=self.ref(script, module))["inputs"] if i["name"] == key)
        entries = tool("GetStackInputSchema", stackInputRef=ref)["enumEntries"]
        name = next(e["name"] for e in entries if e["displayName"] == shown)
        now["value"]["value"].update(enumName=name, displayName=shown)
        tool("SetStackInputData", stackInputRef=ref, inputData=now["value"])

    def renderer(self, **values):
        tool("SetRendererData", rendererRef=self.ref(rendererIndex=0), rendererData={"propertyValues": json.dumps(values)})


def emitter(name, material, rate, life, size, speed, axis, cone, rise, drag, curl, align):
    e = Emitter(name)
    e.put(EMIT, "SpawnRate", "SpawnRate", rate)
    for key, pair in (("Lifetime", life), ("Uniform Sprite Size", size)):
        e.put(SPAWN, "InitializeParticle", key + " Min", pair[0])
        e.put(SPAWN, "InitializeParticle", key + " Max", pair[1])
    e.put(SPAWN, "AddVelocity", ["Velocity Speed", "Minimum"], speed[0])
    e.put(SPAWN, "AddVelocity", ["Velocity Speed", "Maximum"], speed[1])
    e.put(SPAWN, "AddVelocity", "Cone Axis", axis)
    e.put(SPAWN, "AddVelocity", "Cone Angle", cone)
    e.remove(SPAWN, "ShapeLocation")
    where = e.add(SPAWN, "Spawn/Location/V2/SkeletalMeshLocation")
    for key, choice in (("Mesh Sampling Type", "Surface (Triangles)"), ("Triangle Sampling Mode", "Random (Sampling Regions)")):
        e.pick(SPAWN, where, key, choice)
    e.put(SPAWN, where, "Skeletal Mesh", {
        "struct": {"refPath": "/Script/NiagaraEditor.NiagaraExt_StackInputData_DataInterface"},
        "value": {"propertyValues": json.dumps({"SourceMode": "Default", "PreviewMesh": path(yo.ROOT + "/SK_Yokuryu"),
                                                "SamplingRegions": [yo.REGION]})}})
    e.put(UPDATE, "GravityForce", "Gravity", (0., 0., rise))
    e.put(UPDATE, "Drag", "Drag", drag)
    # 力は速度を解く前に置く
    e.remove(UPDATE, "SolveForcesAndVelocity")
    noise = e.add(UPDATE, "Update/Forces/V2/CurlNoiseForce")
    e.put(UPDATE, noise, "Noise Strength", curl)
    e.put(UPDATE, noise, "Noise Frequency", 30.)
    e.add(UPDATE, "Solvers/SolveForcesAndVelocity")
    e.renderer(Material=path(f"{yo.ROOT}/{material}"), Alignment=align, bCastShadows=False)
    return e


def begin(name):
    """空の Niagara System を作り、このあとの Emitter の入れ先にする。"""
    # 古いものを読み込んでから消して作り直すと、保存したものが壊れ、次に読むときに落ちる。読まずにファイルを消す
    global SYSTEM
    old = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_content_dir())) / "Horo/Yokuryu" / (name + ".uasset")
    if u.find_object(None, f"{yo.ROOT}/{name}.{name}"):
        yo.check(yo.assets.delete_asset(yo.ROOT + "/" + name), name)
    elif old.exists():
        old.unlink()
        u.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([yo.ROOT], True)
    SYSTEM = path(f"{yo.ROOT}/{name}")
    tool("CreateNiagaraSystem", assetName=name, assetPath=yo.ROOT, templateSystem=path("/Niagara/DefaultAssets/DefaultSystem"))
    for old in tool("GetSystemSummary", system=SYSTEM)["emitters"]:
        tool("RemoveEmitter", emitterRef={"system": SYSTEM, "emitterName": old["emitterName"]})


def main():
    begin(NAME)
    # 体は +Y を向く。炎は後ろの上へ流れる
    emitter("Embers", "M_FireSpark", 70., (.8, 2.1), (1.6, 4.2), (30., 130.), (0., -.75, .6), 50., 70., 1.1, 190., "VelocityAligned")
    emitter("Licks", "M_FireWisp", 70., (.35, .8), (14., 38.), (70., 190.), (0., -1., .05), 34., 90., 1.4, 120., "VelocityAligned")
    system = yo.existing(NAME)
    yo.save(system)
    u.log("HORO_YOKURYU_FX_OK")
    return system


if __name__ == "__main__":
    main()
