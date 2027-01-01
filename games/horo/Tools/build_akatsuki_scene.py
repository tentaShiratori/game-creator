"""必殺技「暁落とし」を見せる約10秒の場面。/Game/Horo/Yokuryu/L_AkatsukiOtoshi と LS_AkatsukiOtoshi を作り直す。

build_akatsuki_fx.py のあとに動かす。エディターの起動に -EnablePlugins=SequencerScripting が要る（作るときだけ）。
時間は、動き AkatsukiOtoshi のコマ番号（30fps、最初が0）で書く。その前に Idle が IDLE コマある。
"""
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_yokuryu as yo

LEVEL, SEQ = yo.ROOT + "/L_AkatsukiOtoshi", "LS_AkatsukiOtoshi"
props, check = yo.props, yo.check
IDLE, LAST, END = 54, 180, 198                # 動きは LAST で終わり、END まで逆にゆっくり戻して息をさせる
FOE, SHIFT = 900., 770.                       # 敵の位置（翼龍の正面 +Y）と、急降下で前へ進む分
DISPLAY = u.MovieSceneTimeUnit.DISPLAY_RATE
LINEAR, SMOOTH = u.MovieSceneKeyInterpolation.LINEAR, u.MovieSceneKeyInterpolation.AUTO


def fr(a):
    """動きのコマ番号 → Sequence のコマ（60fps）"""
    return u.FrameNumber(int(round(2*(a+IDLE))))


def tick(a):
    return u.FrameNumber(int(round(800*(a+IDLE))))


def curve(keys, power=None):
    """(コマ, 値...) を通る、行きすぎないなめらかな線"""
    xs, ys = [k[0] for k in keys], [k[1] for k in keys]
    n = len(xs)
    d = [(ys[i+1]-ys[i])/(xs[i+1]-xs[i]) for i in range(n-1)]
    m = [0.]*n
    for i in range(1, n-1):
        if d[i-1]*d[i] > 0:
            a, b = 2*(xs[i+1]-xs[i])+xs[i]-xs[i-1], xs[i+1]-xs[i]+2*(xs[i]-xs[i-1])
            m[i] = (a+b)/(a/d[i-1]+b/d[i])

    def f(x):
        x = min(max(x, xs[0]), xs[-1])
        i = max(0, min(n-2, next((j for j in range(n-1) if x <= xs[j+1]), n-2)))
        h = xs[i+1]-xs[i]
        s = (x-xs[i])/h
        return ys[i]*(1+2*s)*(1-s)**2 + m[i]*h*s*(1-s)**2 + ys[i+1]*s*s*(3-2*s) + m[i+1]*h*s*s*(s-1)
    return f if n > 1 else lambda x: ys[0]


# カット: 始まりのコマ、キー (コマ, カメラの位置, 見る点, 画角, 傾き)
SHOTS = [
    (-54, [(-54, (-560, 1560, 60), (-70, 470, 215), 50, 0), (-24, (-500, 1500, 64), (-70, 470, 220), 47, 0)]),
    # 顔の全体を収め、目が光る間（-16〜0）は止める
    (-30, [(-30, (-196, 440, 214), (-24, 160, 300), 48, -5), (-17, (-172, 416, 226), (-22, 162, 303), 47, -5), (0, (-170, 414, 227), (-22, 162, 303), 47, -5)]),
    (0, [(0, (112, 300, 24), (24, 168, 34), 50, 5), (24, (92, 276, 18), (22, 146, 26), 45, 7)]),
    (24, [(24, (-78, 318, 58), (18, 160, 20), 48, -6), (41, (-60, 296, 50), (22, 154, 14), 44, -7)]),
    (41, [(41, (330, 470, 34), (0, 40, 170), 62, 0), (57, (300, 440, 30), (0, 30, 150), 58, 0), (62, (305, 445, 30), (0, 20, 260), 66, 2), (70, (320, 460, 130), (0, 0, 480), 70, 4), (86, (270, 420, 470), (0, -10, 860), 58, 5)]),
    (84, [(84, (-720, 1640, 430), (-40, 60, 400), 72, 0), (95, (-650, 1500, 420), (-30, 30, 460), 68, 0)]),
    # 決めの姿: 右前の下から。ゆっくり回りこみながら寄る
    (95, [(95, (-415, 470, 590), (-46, -82, 872), 79, -16), (99, (-388, 445, 612), (-49, -80, 888), 78, -18), (107, (-318, 392, 700), (-52, -68, 940), 76, -20), (118, (-225, 310, 798), (-50, -56, 1000), 72, -20)]),
    (118, [(118, (-430, 880, 300), (0, 30, 850), 54, -8), (126, (-425, 885, 285), (0, 130, 790), 54, -6), (133, (-420, 900, 210), (0, 420, 540), 62, -4), (141, (-410, 930, 80), (0, 740, 230), 76, -8)]),
    (141, [(141, (560, 1340, 56), (0, 850, 185), 62, 0), (153, (610, 1390, 66), (0, 840, 185), 60, 0)]),
    (153, [(153, (-330, 1500, 60), (0, 820, 220), 60, 0), (180, (-262, 1420, 74), (0, 812, 270), 59, 0), (END, (-215, 1335, 80), (0, 808, 288), 58, 0)]),
]
# カットごとの主光: (始まりのコマ, 位置, 向ける点, 強さ cd)。黒曜石の面に映る大きな面光源
KEYS = [(-54, (-520, 700, 620), (0, 0, 180), 60), (-30, (-440, 380, 460), (0, 170, 290), 34), (0, (380, 260, 260), (20, 150, 40), 22),
        (24, (-300, 420, 300), (0, 160, 60), 24), (41, (560, 420, 420), (0, 0, 160), 60), (62, (560, 300, 520), (0, 0, 480), 80), (84, (-360, 620, 700), (0, -20, 860), 230),
        (95, (-560, 260, 1180), (0, -40, 960), 150), (118, (-560, 700, 620), (0, 200, 700), 130), (141, (800, 1350, 520), (0, 780, 150), 110), (153, (-560, 1330, 480), (0, 800, 220), 130)]
# カットごとの朝日の向き。決めの姿では頭と翼の後ろに来る
SUNS = [(-54, (-.05, -.93, .60)), (84, (.42, -.90, .30)), (95, (.36, -.74, .57)), (118, (.52, -.80, .52)), (141, (-.05, -.93, .60))]
# 画面の揺れ: (コマ, 強さ cm, 収まる速さ)
SHAKES = [(16, 2.2, .35), (32, 2.4, .35), (60, 7., .18), (128, 3., .08), (143, 24., .22)]
# 時間の速さ。決めの姿と、急降下へ向きを変える所をゆっくり。着地は岩が開いた所で一瞬止める
SPEED = [(-54, 1.), (93, 1.), (96, .36), (115, .36), (118, .5), (126, .55), (130, 1.), (146.5, 1.), (147, .28), (150, .28), (152, 1.), (164, 1.), (169, .55), (END, .55)]


def shake(a):
    s = sum(k*math.exp(-(a-f)*d) for f, k, d in SHAKES if a >= f)
    w = lambda p: math.sin(a*2.1+p)*.6+math.sin(a*3.7+p*2.3)*.4
    return s*w(0.), s*w(1.7), s*w(4.1)


class Seq:
    def __init__(self):
        path = f"{yo.ROOT}/{SEQ}"
        if yo.existing(SEQ):
            check(yo.assets.delete_asset(path), path)
        self.s = check(yo.tools.create_asset(SEQ, yo.ROOT, u.LevelSequence, u.LevelSequenceFactoryNew()), SEQ)
        self.s.set_display_rate(u.FrameRate(60, 1))
        self.s.set_tick_resolution(u.FrameRate(24000, 1))
        self.s.set_playback_start(fr(-IDLE).value)
        self.s.set_playback_end(fr(END).value)
        self.bound = {}

    def bind(self, obj):
        key = obj.get_path_name()
        if key not in self.bound:
            self.bound[key] = self.s.add_possessable(obj)
        return self.bound[key]

    def section(self, owner, kind, a=-IDLE, b=END):
        t = owner.add_track(kind)
        s = t.add_section()
        s.set_range(fr(a).value, fr(b).value)
        return t, s

    def keys(self, channel, keys, how=SMOOTH):
        for a, v in keys:
            channel.add_key(fr(a), v, 0., DISPLAY, how)

    def number(self, obj, name, path, keys, how=SMOOTH):
        t, s = self.section(self.bind(obj), u.MovieSceneFloatTrack)
        t.set_property_name_and_path(name, path)
        self.keys(s.get_all_channels()[0], keys, how)

    def material(self, comp, keys, slot=0):
        """材質のつまみを動かす。keys = {名前: [(コマ, 値)]}"""
        t, s = self.section(self.bind(comp), u.MovieSceneComponentMaterialTrack)
        t.set_material_index(slot)
        for name, ks in keys.items():
            for a, v in ks:
                s.add_scalar_parameter_key(u.MaterialParameterInfo(name), tick(a), v, "", "", LINEAR)

    def move(self, actor, frames, place, size=None):
        """place(コマ) = (位置, 回転) を 1/60 秒ごとに書く。size(コマ) = 大きさ"""
        t, s = self.section(self.bind(actor), u.MovieScene3DTransformTrack)
        ch = s.get_all_channels()
        for a in frames:
            loc, rot = place(a)
            for c, v in zip(ch, [*loc, rot.roll, rot.pitch, rot.yaw] + (list(size(a)) if size else [])):
                c.add_key(fr(a), float(v), 0., DISPLAY, LINEAR)

    def fire(self, actor, a, b):
        """Niagara を a から b まで出す。出た粒は消えるまで残る"""
        t, s = self.section(self.bind(actor.niagara_component), u.MovieSceneNiagaraSystemTrack, a, b)
        s.set_section_end_behavior(u.NiagaraSystemSpawnSectionEndBehavior.SET_SYSTEM_INACTIVE)


def steps(a, b):
    return [a+i*.5 for i in range(int(round((b-a)*2))+1)]


def sky():
    g = yo.Graph("M_AkatsukiSky", shading_model=u.MaterialShadingModel.MSM_UNLIT, two_sided=True)
    code = """
float3 d = normalize(P - float3(0, 0, 60.));
float h = d.z, back = saturate(-d.y);                        // 翼龍の背中の側（-Y）から夜が明ける
float3 c = lerp(Horizon, Middle, smoothstep(-.02, .16, h));
c = lerp(c, Top, smoothstep(.10, .55, h));
c += float3(.30, .085, .03)*pow(back, 6.)*exp(-abs(h)*9.);
// 決めの姿の背後の朝日。中心だけ白く明るく、まわりは暗い赤のまま残して、炎の翼を浮かせる
float ang = acos(clamp(dot(d, normalize(float3(SunX, SunY, SunZ))), -1., 1.));
float3 dawn = c*float3(.9, .42, .32) + float3(.20, .035, .012)*exp(-ang*2.2) + float3(1.4, .40, .07)*exp(-ang*7.5) + float3(4., 2.2, .8)*smoothstep(.185, .14, ang)*smoothstep(.45, 1., Dawn);
dawn += float3(.9, .28, .05)*exp(-max(0., h)*10.)*pow(back, 2.)*.45;
return lerp(c, dawn, Dawn);"""
    g.out(g.custom(code, 3, P=g.node("WorldPosition"), Horizon=(.150, .075, .100), Middle=(.060, .045, .085), Top=(.012, .012, .034), SunX=-.05, SunY=-.93, SunZ=.60, Dawn=0.), "EMISSIVE_COLOR")
    a = g.done(skeletal=False)
    g = yo.Graph("M_AkatsukiGround", shading_model=u.MaterialShadingModel.MSM_DEFAULT_LIT)
    code = """
float2 q = P.xy;
float n = Texture2DSample(Tex, TexSampler, q*.00031).a, near = smoothstep(3200., 700., length(P-Eye));      // 遠くは細かい模様を消して、くり返しを見せない
float2 k = float2(q.x*.82-q.y*.57, q.x*.57+q.y*.82);
float m = lerp(.35, Texture2DSample(Tex, TexSampler, q*.0021).b*.5 + Texture2DSample(Tex, TexSampler, k*.00137).b*.5, near), f = lerp(.5, Texture2DSample(Tex, TexSampler, k*.011).a, near);
float far = smoothstep(2500., 16000., length(q));
Rough = lerp(.95, .7, m*f);
Emit = lerp(0., lerp(float3(.125, .062, .085), float3(.50, .135, .035)*saturate(-P.y/9000.+.3), Dawn), far);
return lerp(float3(.055, .042, .044), float3(.105, .078, .072), n*.5+m*.3+f*.2)*(1.-far);"""
    c = g.custom(code, 3, extra=[("Rough", 1), ("Emit", 3)], P=g.node("WorldPosition"), Eye=g.node("CameraPositionWS"), Tex=g.node("TextureObject", texture=yo.existing("T_YokuryuFlame")), Dawn=0.)
    g.out(c, "BASE_COLOR")
    g.out((c, "Rough"), "ROUGHNESS")
    g.out((c, "Emit"), "EMISSIVE_COLOR")
    g.out(g.param("Specular", 0.), "SPECULAR")
    return a, g.done(skeletal=False)


def main():
    levels = u.get_editor_subsystem(u.LevelEditorSubsystem)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    if yo.assets.does_asset_exist(LEVEL):
        levels.load_level(LEVEL)
        actors.destroy_actors([a for a in actors.get_all_level_actors() if not isinstance(a, u.WorldSettings) and type(a) is not u.Brush])
    else:
        check(levels.new_level(LEVEL), LEVEL)
    u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world().get_world_settings().set_editor_property("default_game_mode", u.GameModeBase)
    look_sky, look_ground = sky()
    seq = Seq()

    def spawn(kind, name, at=(0, 0, 0), rot=(0, 0, 0)):
        a = actors.spawn_actor_from_class(kind, u.Vector(*at), u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
        a.set_actor_label(name)
        return a

    def shape(name, mesh, mat, at=(0, 0, 0), scale=(1, 1, 1), shadow=True, knobs=None):
        a = spawn(u.StaticMeshActor, name, at)
        c = a.static_mesh_component
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_static_mesh(u.load_asset("/Engine/BasicShapes/" + mesh) if yo.existing(mesh) is None else yo.existing(mesh))
        c.set_material(0, yo.existing(mat) if isinstance(mat, str) else mat)
        if knobs:
            c.set_material(0, instance(f"MI_{name}", mat, knobs))
        c.set_cast_shadow(shadow)
        a.set_actor_scale3d(u.Vector(*scale))
        return c

    def instance(name, parent, knobs):
        mi = yo.existing(name) or yo.tools.create_asset(name, yo.ROOT, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
        yo.edit.set_material_instance_parent(mi, yo.existing(parent))
        for k, v in knobs.items():
            if isinstance(v, tuple):
                yo.edit.set_material_instance_vector_parameter_value(mi, k, u.LinearColor(*v, 1.))
            else:
                yo.edit.set_material_instance_scalar_parameter_value(mi, k, v)
        yo.edit.update_material_instance(mi)
        yo.save(mi)
        return mi

    def sun(name, color, power, rot, shadow, **values):
        c = spawn(u.DirectionalLight, name, (0, 0, 900), rot).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        c.set_light_color(u.LinearColor(*color, 1.))
        c.set_intensity(power)
        return props(c, cast_shadows=shadow, **values)

    # ---- 場所。平らな大地と夕暮れの空だけ
    back = shape("Backdrop", "Sphere", look_sky, scale=(700, 700, 700), shadow=False)
    ground = shape("Ground", "Plane", look_ground, scale=(700, 700, 1))
    sun("Key", (.72, .74, 1.), 1.5, (0, -42, 200), True, dynamic_shadow_distance_movable_light=5000.)
    dawn = sun("Dawn", (1., .42, .12), 1.1, (0, -9, 84), True, dynamic_shadow_distance_movable_light=5000.)
    s = spawn(u.SkyLight, "Sky").light_component
    s.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(s, source_type=u.SkyLightSourceType.SLS_CAPTURED_SCENE, sky_distance_threshold=20000., cubemap_resolution=128, lower_hemisphere_is_black=False)
    pp = spawn(u.PostProcessVolume, "Grade")
    pp.set_editor_property("unbound", True)
    st = pp.settings
    for key, val in dict(auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL, auto_exposure_bias=0., auto_exposure_apply_physical_camera_exposure=False,
                         bloom_intensity=1., bloom_threshold=-1., vignette_intensity=.35, motion_blur_amount=.22, motion_blur_max=3.,
                         ambient_occlusion_intensity=.6, reflection_method=u.ReflectionMethod.NONE).items():
        st.set_editor_property("override_" + key, True)
        st.set_editor_property(key, val)
    pp.set_editor_property("settings", st)
    spawn(u.PlayerStart, "Start", (0, 0, -4000))

    key = spawn(u.RectLight, "DragonKey")
    k = key.get_component_by_class(u.LightComponent)
    k.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(k, intensity_units=u.LightUnits.CANDELAS, source_width=700., source_height=500., attenuation_radius=2600., cast_shadows=False)
    k.set_light_color(u.LinearColor(.80, .84, 1., 1.))
    k.set_intensity(60.)
    holds = [(a, p, q, w, KEYS[i+1][0] if i+1 < len(KEYS) else END+.5) for i, (a, p, q, w) in enumerate(KEYS)]
    pick = lambda x: next(h for h in holds if h[0] <= x < h[4])
    seq.move(key, steps(-IDLE, END), lambda x: (pick(x)[1], u.MathLibrary.find_look_at_rotation(u.Vector(*pick(x)[1]), u.Vector(*pick(x)[2]))))
    seq.number(k, "Intensity", "Intensity", [(x, pick(x)[3]) for x in steps(-IDLE, END)], LINEAR)

    # ---- 翼龍
    dragon = spawn(u.SkeletalMeshActor, "Yokuryu")
    body = dragon.skeletal_mesh_component
    body.set_skeletal_mesh_asset(yo.existing("SK_Yokuryu"))
    props(body, bounds_scale=3.)
    t = seq.bind(dragon).add_track(u.MovieSceneSkeletalAnimationTrack)
    for name, a, b in (("Idle", -IDLE, 0), ("AkatsukiOtoshi", 0, LAST), ("AkatsukiOtoshi", LAST, END)):
        sec = t.add_section()
        sec.set_range(fr(a).value, fr(b).value)
        sec.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
        p = sec.get_editor_property("params")
        p.set_editor_property("animation", check(yo.existing("AS_Yokuryu_" + name), name))
        p.set_editor_property("reverse", a == LAST)
        sec.set_editor_property("params", p)
    ahead = curve([(119, 0.), (126, 120.), (143, SHIFT)])
    swell = lambda a: .5-.5*math.cos(max(0., a-162)/18*math.tau)                 # 終わりの息。胸がゆっくり2回ふくらむ
    seq.move(dragon, steps(118, END), lambda a: ((0, ahead(a), 0), u.Rotator()), lambda a: (1+.016*swell(a), 1+.004*swell(a), 1+.011*swell(a)))
    glow = [(-IDLE, 1.6), (-15, 1.6), (-12, 40.), (-4, 14.), (20, 4.), (92, 4.), (97, 16.), (118, 8.), (150, 3.), (157, 9.), (180, 5.)]
    seq.material(body, {"Glow": glow}, body.get_material_index("M_EyeIris"))
    fire = spawn(u.NiagaraActor, "WingFire")
    fire.niagara_component.set_asset(yo.existing("NS_YokuryuFire"))
    stick = u.AttachmentRule.SNAP_TO_TARGET
    fire.attach_to_component(body, "", stick, stick, stick, False)

    # ---- 仮の敵
    foe = shape("Foe", "SM_Foe", "M_Shards", at=(0, FOE, 0))
    age = lambda a0, a1=END: [(-IDLE, -1.), (a0-.5, -1.), (a0, 0.001), (a1, (a1-a0)/30.)]
    seq.material(foe, {"Age": age(142.5)})

    c = spawn(u.PointLight, "FoeFill", (-420, 1250, 420)).get_component_by_class(u.LightComponent)       # 敵の面が見える分だけ
    c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(c, intensity_units=u.LightUnits.CANDELAS, attenuation_radius=900., specular_scale=0., cast_shadows=False)
    c.set_light_color(u.LinearColor(.72, .66, 1., 1.))
    seq.number(c, "Intensity", "Intensity", [(-IDLE, 60.), (100, 60.), (118, 30.), (141, 30.), (147, 0.), (END, 0.)], LINEAR)

    # ---- 夜明け。決めの姿で一気に明るくなり、着地のあとは余韻だけ残る
    rise = [(-IDLE, 0.), (88, 0.), (97, 1.), (118, 1.), (141, .55), (153, .35), (180, .22)]
    hold = lambda i: [(x, d[i]) for k, (a, d) in enumerate(SUNS) for x in (a, (SUNS[k+1][0] if k+1 < len(SUNS) else END+1)-.5)]
    seq.material(back, {"Dawn": rise, "SunX": hold(0), "SunY": hold(1), "SunZ": hold(2)})
    seq.material(ground, {"Dawn": rise})
    seq.number(dawn, "Intensity", "Intensity", [(a, 1.1+7.*v) for a, v in rise], LINEAR)

    # ---- カメラ
    cuts = seq.s.add_track(u.MovieSceneCameraCutTrack)
    for i, (a, keys) in enumerate(SHOTS):
        b = SHOTS[i+1][0] if i+1 < len(SHOTS) else END
        cam = spawn(u.CameraActor, f"Cam{i+1}")
        lens = cam.camera_component
        props(lens, constrain_aspect_ratio=False)
        eye = [curve([(k[0], k[1][j]) for k in keys]) for j in range(3)]
        aim = [curve([(k[0], k[2][j]) for k in keys]) for j in range(3)]
        fov, roll = curve([(k[0], k[3]) for k in keys]), curve([(k[0], k[4]) for k in keys])

        def place(x):
            j = shake(x)
            e = u.Vector(*[c(x) for c in eye])
            r = u.MathLibrary.find_look_at_rotation(e, u.Vector(*[c(x)+k for c, k in zip(aim, j)]))
            return ((e.x+j[1]*.4, e.y+j[2]*.4, max(12., e.z+j[0]*.4)), u.Rotator(roll=roll(x), pitch=r.pitch, yaw=r.yaw))
        seq.move(cam, steps(a, b), place)
        seq.number(lens, "FieldOfView", "FieldOfView", [(x, fov(x)) for x in steps(a, b)], LINEAR)
        sec = cuts.add_section()
        sec.set_range(fr(a).value, fr(b).value)
        sec.set_camera_binding_id(seq.s.get_binding_id(seq.bind(cam)))
    slow, sec = seq.section(seq.s, u.MovieSceneSlomoTrack)
    seq.keys(sec.get_all_channels()[0], SPEED, LINEAR)

    # 決めの姿の照り返し。朝日の橙が下から顔と胸へ返る
    bounce = spawn(u.RectLight, "DawnBounce", (-150, 420, 700))
    bounce.set_actor_rotation(u.MathLibrary.find_look_at_rotation(u.Vector(-150, 420, 700), u.Vector(0, -20, 1000)), False)
    k = bounce.get_component_by_class(u.LightComponent)
    k.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
    props(k, intensity_units=u.LightUnits.CANDELAS, source_width=520., source_height=320., attenuation_radius=1500., cast_shadows=False)
    k.set_light_color(u.LinearColor(1., .40, .12, 1.))
    k.set_intensity(0.)
    seq.number(k, "Intensity", "Intensity", [(-IDLE, 0.), (90, 0.), (97, 330.), (126, 260.), (134, 0.), (END, 0.)], LINEAR)

    # ---- 効果。部品は build_akatsuki_fx.py
    def niagara(name, at=(0, 0, 0), yaw=0., scale=1.):
        a = spawn(u.NiagaraActor, name, at, (0, 0, yaw))
        a.niagara_component.set_asset(yo.existing(name.split(".")[0]))
        a.niagara_component.set_auto_activate(False)
        a.set_actor_scale3d(u.Vector(scale, scale, scale))
        return a

    def lamp(name, at, keys, radius):
        c = spawn(u.PointLight, name, at).get_component_by_class(u.LightComponent)
        c.set_editor_property("mobility", u.ComponentMobility.MOVABLE)
        props(c, intensity_units=u.LightUnits.CANDELAS, attenuation_radius=radius, source_radius=20., specular_scale=.4, cast_shadows=False)
        c.set_light_color(u.LinearColor(1., .30, .05, 1.))
        c.set_intensity(0.)
        seq.number(c, "Intensity", "Intensity", keys, LINEAR)

    for i, (start, stop, at, yaw) in enumerate(((13, 19, (0, 0, 0), 0.), (29, 36, (9, -4, .5), 5.))):       # かく
        marks = shape(f"ClawMarks{i+1}", "SM_ClawMarks", "M_ClawMark", at, shadow=False)
        marks.get_owner().set_actor_rotation(u.Rotator(yaw=yaw), False)
        seq.material(marks, {"Progress": [(-IDLE, 0.), (start, 0.), (stop, 1.)], "Heat": [(-IDLE, 1.), (stop, 1.), (stop+22, .30), (END, .1)]})
        rake = niagara(f"NS_YokuryuClaw.{i+1}")
        seq.move(rake, steps(start, stop), lambda a: ((22+at[0], 184-55*(a-start)/(stop-start), 6), u.Rotator()))
        seq.fire(rake, start, stop)
        lamp(f"ClawLamp{i+1}", (24, 150, 26), [(-IDLE, 0.), (start, 0.), (stop-2, 9.), (stop+4, 4.), (stop+18, 0.)], 420.)

    ring = shape("LaunchRing", "Plane", "M_GroundBlast", (0, -20, 2), (12, 12, 1), False, dict(Cracks=0., Reach=.62, Rush=5., Fade=.55))      # 離陸
    seq.material(ring, {"Age": age(60)})
    seq.fire(niagara("NS_YokuryuLaunch", (0, -20, 8)), 60, 64)
    seq.fire(niagara("NS_YokuryuRing", (0, -20, 6)), 63, 100)
    lamp("LaunchLamp", (0, 60, 70), [(-IDLE, 0.), (59, 0.), (61, 60.), (68, 28.), (90, 8.), (110, 0.)], 1100.)

    # 初めて描くときの引っかかりをなくすため、始まりのうちに地面の下で一度ずつ出しておく
    for name in ("Claw", "Launch", "Ring", "Trail", "Impact", "After"):
        seq.fire(niagara(f"NS_Yokuryu{name}.warm", (0, -12000, -2400)), -IDLE, -IDLE+3)

    trail = niagara("NS_YokuryuTrail")                                                                                    # 尾
    trail.attach_to_component(body, "", stick, stick, stick, False)
    seq.fire(trail, 121, 143)

    hit = (0, 850, 0)                                                                                                     # 着地
    blast = shape("ImpactGround", "Plane", "M_GroundBlast", (0, 850, 3), (26, 26, 1), False, dict(Cracks=1., Reach=.85, Rush=4.5, Fade=2.2))
    seq.material(blast, {"Age": age(142.5)})
    rocks = shape("ImpactRocks", "SM_Rocks", "M_Shards", hit, knobs=dict(Color=(.034, .030, .030), Origin=(0., 0., -90.), Speed=560., Push=(0., 0., 0.), Lift=760., Ash=9., Delay=.0006, HideBefore=1.))
    seq.material(rocks, {"Age": age(142.5)})
    seq.fire(niagara("NS_YokuryuImpact", (-190, 800, 30)), 142.5, 145)     # 体の向こう側で燃やし、体を影にして見せる
    seq.fire(niagara("NS_YokuryuAfter", (0, 830, 10)), 144, END)
    lamp("ImpactLamp", (-240, 760, 190), [(-IDLE, 0.), (142, 0.), (143, 150.), (147, 110.), (153, 45.), (166, 18.), (END, 10.)], 1900.)

    player = spawn(u.LevelSequenceActor, "Sequence")
    player.set_sequence(seq.s)
    player.set_editor_property("playback_settings", props(player.get_editor_property("playback_settings"), auto_play=True, pause_at_end=True))
    seq.s.find_or_add_meta_data_by_class(u.MovieSceneMetaData).set_author("")     # PC のユーザー名を残さない
    yo.save(seq.s)
    check(levels.save_current_level(), LEVEL)
    u.log("HORO_AKATSUKI_SCENE_OK")


if __name__ == "__main__":
    main()
