"""若龍の赤く光る足跡と、尾の刃の光。import_wakaryu.py のあとに動かす。別々に使える:

  足跡   板（100cm）に M_WakaryuFootprint。Age=足が着いてからの秒数（0 より小さい間は出ない）、Life=消えるまでの秒数
         置く場所は prints(動き) が、動きと anim_wakaryu_events.json から出す
  斬る   SM_WakaryuSlash + M_WakaryuSlash。若龍と同じ位置と向きに置く。Head=斬り始め0→終わり1、Glow=明るさ
"""
import json
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo
import import_wakaryu as wk

EVENTS = json.loads((yo.PROJECT / "SourceArt/wakaryu/anim_wakaryu_events.json").read_text(encoding="utf-8"))
FPS = EVENTS["fps"]
M, B = u.MaterialShadingModel, u.BlendMode
TIP = u.Vector(0., -90.6, 169.3)                      # 刃の先（止まった骨組みの tail_10 の先。build_wakaryu.py と同じ）
POSE = u.AnimPoseExtensions
WORLD = u.AnimPoseSpaces.WORLD

FOOT = """
// 3本指の龍の足形。爪先は板の +Y（若龍の前と同じ）。単位は板の半分
float2 p = float2(UV.x-.5, UV.y-.5)*2.;
float n = Texture2DSample(Tex, TexSampler, UV*.55 + Seed*float2(.37, .61)).a;
float n2 = Texture2DSample(Tex, TexSampler, UV*1.5 + Seed*float2(.71, .23)).b;
p += (n-.5)*.05;
float d = length((p-float2(0., -.36))*float2(1., 1.12)) - .24;          // かかと
for (int i = -1; i <= 1; i++)
{
    float2 a = float2(i*.17, -.08), b = float2(i*.47, i == 0 ? .50 : .34), q = p-a, r = b-a;
    float h = saturate(dot(q, r)/dot(r, r));
    d = min(d, length(q-r*h) - lerp(.085, .125, sin(h*3.14))*(h < .5 ? 1. : 1.05));   // 指の腹
    float2 c = b + normalize(r)*.15, e = c + normalize(r)*.24; q = p-c; r = e-c;
    h = saturate(dot(q, r)/dot(r, r));
    d = min(d, length(q-r*h) - lerp(.052, .004, h));                        // 爪の先
}
float t = max(0., Age), k = saturate(t/Life), on = step(.0001, Age);
float gone = smoothstep(k*1.25-.25, k*1.25, lerp(n, n2, .45) + .12 - d*.6);       // まだらに、ふちから冷めて消える
float m = smoothstep(.02, -.03, d)*gone;
float hot = exp(-t*5.), low = pow(1.-k, 1.3);
float halo = exp(-max(0., d)*9.)*.16*low*(1.+2.*hot);
float body = m*lerp(.55, 1.35, n2)*(low + hot*1.6);
float3 c = lerp(float3(1., .040, .010), float3(1., .17, .035), saturate(body*.35 + hot*.6));
Alpha = saturate(m*.9*low)*on;
return c*(body + halo*smoothstep(1., .7, length(p)))*on*Power;
"""
SLASH = """
// x=斬り始め0→終わり1、y=刃の根元0→先1。先頭ほど白く、後ろは細い筋になって消える
float back = Head - UV.x, on = step(0., back);
float n = Texture2DSample(Tex, TexSampler, float2(UV.x*1.3, UV.y*.55+.2)).r;
float n2 = Texture2DSample(Tex, TexSampler, float2(UV.x*.5, UV.y*.28)).g;
float tail = exp(-max(0., back)*Trail);
float ends = smoothstep(0., .10, UV.x);
float y = UV.y;
float line1 = smoothstep(.80, .955, y)*smoothstep(1., .965, y);                    // 刃先の鋭い線
float veil = smoothstep(1.-tail*.95, 1., y)*smoothstep(1., .94, y)*(.35+.9*n*n2*2.);      // 内へ薄くなる膜
float lead = exp(-max(0., back)*26.)*smoothstep(.1, .9, y)*smoothstep(1., .95, y);
float v = (line1*1.5*tail + veil*.8*tail + lead*1.3)*on*ends*Glow;
float3 c = lerp(float3(1., .13, .010), float3(1., .46, .11), saturate(v*.75));
Alpha = saturate(v*.9);
return c*v*Power;
"""


def knobs_material(name, code, **inputs):
    g = yo.Graph(name, shading_model=M.MSM_UNLIT, blend_mode=B.BLEND_ALPHA_COMPOSITE, two_sided=True, enable_responsive_aa=True)
    c = g.custom(code, 3, extra=[("Alpha", 1)], UV=g.node("TextureCoordinate"), Tex=g.node("TextureObject", texture=wk.shared("T_YokuryuFlame")), **inputs)
    g.out(c, "EMISSIVE_COLOR")
    g.out((c, "Alpha"), "OPACITY")
    return g.done(skeletal=False)


def pose(motion, frame):
    a = yo.existing("AS_Wakaryu_" + motion)
    return POSE.get_anim_pose_at_time(a, min(frame/FPS, a.get_play_length()), u.AnimPoseEvaluationOptions())


def bone(p, name):
    return POSE.get_bone_pose(p, name, WORLD)


def prints(motion):
    """足が着くコマごとの (コマ, x, y, 前足か)。位置は若龍の足もとから見た cm"""
    out = []
    for e in EVENTS[motion]["footsteps"]:
        if motion == "Attack" and e["frame"] < 20:          # かく爪は、足跡ではなく爪跡にする
            continue
        side, front = e["foot"][-1], e["foot"].startswith("front")
        at = bone(pose(motion, e["frame"]), ("middle_" if front else "toes_") + side).translation
        out.append((e["frame"], at.x, at.y + (4. if front else 2.), front))
    return out


def blade(frame):
    """刃の根元と先。先は骨の端なので、止まった骨組みでの位置から写す"""
    rig = yo.existing("SK_Wakaryu").get_editor_property("skeleton")
    rest = POSE.get_ref_bone_pose(POSE.get_reference_pose(rig), "tail_10", WORLD)
    p = pose("Attack", frame)
    return bone(p, "tail_08").translation, bone(p, "tail_10").transform_location(rest.inverse_transform_location(TIP))


def slash_mesh():
    e = EVENTS["Attack"]["events"]
    a, b, across, n = e["slash_start"], e["slash_end"], 8, (e["slash_end"]-e["slash_start"])*10
    keys = {f: blade(f) for f in range(a-1, b+2)}

    def smooth(x, k):
        """動きは30fpsの折れ線なので、コマの間を丸くつなぐ"""
        i = min(int(x), b-1)
        t, (p, q, r, s) = x-i, [keys[i+j][k] for j in (-1, 0, 1, 2)]
        return (q*2. + (r-p)*t + (p*2.-q*5.+r*4.-s)*(t*t) + (q*3.-p-r*3.+s)*(t*t*t))*.5
    path = [(smooth(a+(b-a)*i/n, 0), smooth(a+(b-a)*i/n, 1)) for i in range(n+1)]
    mesh = yo.existing("SM_WakaryuSlash") or yo.tools.create_asset("SM_WakaryuSlash", wk.ROOT, u.StaticMesh, None)
    d = u.StaticMesh.create_static_mesh_description(mesh)
    group = d.create_polygon_group()
    d.set_polygon_group_material_slot_name(group, "Slash")
    grid = []
    for i, (root, tip) in enumerate(path):
        row = []
        for j in range(across+1):
            v = d.create_vertex()
            d.set_vertex_position(v, root + (tip-root)*(j/across))
            row.append((v, u.Vector2D(i/n, j/across)))
        grid.append(row)

    def corner(c):
        k = d.create_vertex_instance(c[0])
        d.set_vertex_instance_uv(k, c[1], 0)
        return k
    for r, q in zip(grid, grid[1:]):
        for j in range(across):
            for tri in ((r[j], r[j+1], q[j+1]), (r[j], q[j+1], q[j])):
                d.create_triangle(group, [corner(c) for c in tri])
    mesh.set_editor_property("static_materials", [u.StaticMaterial(material_interface=yo.existing("M_WakaryuSlash"), material_slot_name="Slash")])
    mesh.build_from_static_mesh_descriptions([d], False, False)
    yo.save(mesh)
    u.log(f"HORO_SLASH hit={blade(e['slash_hit'])} start={path[0]} end={path[-1]}")


def main():
    with wk.home():
        knobs_material("M_WakaryuFootprint", FOOT, Age=-1., Life=4.5, Seed=0., Power=1.9)
        knobs_material("M_WakaryuSlash", SLASH, Head=0., Glow=0., Trail=1.6, Power=3.6)
        slash_mesh()
        for m in ("Walk", "Run", "Attack"):
            u.log(f"HORO_PRINTS {m} {[(f, round(x), round(y), k) for f, x, y, k in prints(m)]}")
        for f in (6, 8.5, 11, 15, 17.5, 20):
            u.log(f"HORO_HAND {f} {bone(pose('Attack', f), 'middle_l').translation}")
    u.log("HORO_WAKARYU_FX_OK")


if __name__ == "__main__":
    main()
