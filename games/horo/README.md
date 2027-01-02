# Horo　別れの場面

最後の言葉を選ぶ直前に、手が止まるかを観察する短い試作です。初回のプレイでは操作だけ伝え、選択を待つ間は声をかけずに見守ります。

## 準備と起動

UE_ROOT に Engine フォルダーを含む UE 5.9 のインストール先を設定してください。Windows の PowerShell で、この README のあるフォルダーから実行します。UE 5.9 と C++ のビルド環境が必要です。エディターを閉じてから順に実行してください。

```powershell
$ue = $env:UE_ROOT
$project = (Resolve-Path .\Horo.uproject).Path
$editor = "$ue\Engine\Binaries\Win64\UnrealEditor.exe"
$script = (Resolve-Path .\Tools\create_assets.py).Path
& "$ue\Engine\Build\BatchFiles\Build.bat" HoroEditor Win64 Development "-Project=$project" -WaitMutex
```

ビルド成功後、初回は次のコマンドで空のマップと素材を生成します。風音は生成済みです。作り直す場合は先に同梱 Python を使います。

```powershell
& "$ue\Engine\Binaries\ThirdParty\Python3\3.13\Win64\python.exe" -B .\Tools\make_ambience.py
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$script" -unattended -nosplash -stdout -FullStdOutLogOutput
Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_ASSETS_OK
```

HoroEditor を再ビルドし、初回は create_assets.py の後にホロを取り込みます。共通素材が生成済みなら import_youryu.py だけで構いません。

```powershell
$import = (Resolve-Path .\Tools\import_youryu.py).Path
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$import" -unattended -nosplash -stdout -FullStdOutLogOutput
Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_YOURYU_OK
```

元データは SourceArt/youryu/youryu.fbx です。/Game/Horo/Youryu にメッシュと動き10本が揃っている場合は再利用し、材質とソケットを更新して再検査します。Config/DefaultGame.ini の DragonClass は /Script/Horo.YouryuVisual が既定です。仮モデルに戻すには /Script/Horo.DragonVisual にします。[/Script/Horo.YouryuVisual] の FullPower=False が Spent、True が Full です。

フルエディターのサブシステムを使うため、初回はエンジンの Entry を開いて実行します。再実行時は既存の L_Farewell を残し、/Game/Horo の生成マテリアルのグラフと Wind を更新します。手編集は別名の複製で行ってください。

```powershell
# 試遊
& $editor $project -game -windowed -ResX=1280 -ResY=720
# エディターを開く場合
& $editor $project
```

エディターでは L_Farewell を開き、プレイの「スタンドアロンゲーム」を選びます。舞台は実行時に組み立てるため、編集画面では空です。配布用のゲームターゲット（未確認）をビルドする場合は上の HoroEditor を Horo に変更します。

## 翼龍と必殺技「暁落とし」

できたアセットは Content/Horo/Yokuryu に入っているので、見るだけなら作り直しは要りません。

```powershell
& $editor $project /Game/Horo/Yokuryu/L_AkatsukiOtoshi -game -windowed -ResX=1920 -ResY=1080
```

約11秒の場面が自動で1回流れ、最後の姿で止まります。Alt+F4 で閉じます。エディターでは L_AkatsukiOtoshi を開いてプレイするか、LS_AkatsukiOtoshi をシーケンサーで開きます。L_LookDev は石と炎を見比べる場所です。

作り直すときは、エディターを閉じてから次の順に実行します。形を変えないなら Blender の4行は飛ばせます。Blender は 5.3 で確かめています。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b -P .\Tools\make_yokuryu_flame.py
& $blender -b --factory-startup -P .\SourceArt\yokuryu\build_yokuryu.py
& $blender -b .\SourceArt\yokuryu\yokuryu.blend -P .\SourceArt\yokuryu\anim_yokuryu.py
& $blender -b -P .\Tools\make_akatsuki_meshes.py

foreach ($name in "import_yokuryu", "build_yokuryu_fx", "lookdev_yokuryu", "build_akatsuki_fx", "build_akatsuki_scene") {
    $tool = (Resolve-Path ".\Tools\$name.py").Path
    & "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
    $ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern "HORO_.*_OK"
    if (-not $ok) { Write-Warning "$name が失敗しました"; break }
    $ok
}
```

それぞれ最後に HORO_..._OK が出れば成功です。2つのプラグインは作るときだけ使い、ゲームには要りません。/Game/Horo/Yokuryu の同名アセットは上書きされます。

## 若龍

Content/Horo/Wakaryu に入っています。約8秒の場面（待機、走り、尾の刃、構え直し）を見るだけなら次の1行です。

```powershell
& $editor $project /Game/Horo/Wakaryu/L_Wakaryu -game -windowed -ResX=1920 -ResY=1080
```

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\wakaryu\build_wakaryu.py
& $blender -b .\SourceArt\wakaryu\wakaryu.blend -P .\SourceArt\wakaryu\anim_wakaryu.py
```

SourceArt/wakaryu の wakaryu.fbx か anim_wakaryu_events.json が変わったら、次の1つで取り込み、足跡、刃の光、場面を全部作り直します。先に翼龍のアセットが要ります（材質と爪跡を借りています）。最後に HORO_WAKARYU_ALL_OK が出れば成功です。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_wakaryu.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_WAKARYU_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

前へ進める速さは Walk が秒速110cm、Run が秒速800cm です。足跡は板に M_WakaryuFootprint を貼り、Age に足が着いてからの秒数を入れると光って消えます。

## 岩牙の大猪

Content/Horo/Ooinoshishi に入っています。次の1行で、約17秒の見せ場面が始まります。待機、牙で地面をけずる、突進、牙が刺さってもがく、牙を抜く、倒れる、胸の穴がふさがって目を開く、の順です。

```powershell
& $editor $project /Game/Horo/Ooinoshishi/L_Ooinoshishi -game -windowed -ResX=1920 -ResY=1080
```

ほかの3つの場面も、同じ書き方で開けます。見た目を確かめる2つは、設定画と同じ向き、真横、顔、正気に戻るまでの4段階を順に映して止まります。

```powershell
& $editor $project /Game/Horo/Ooinoshishi/L_Ooinoshishi_RockToss -game -windowed -ResX=1920 -ResY=1080      # 石を飛ばす攻撃
& $editor $project /Game/Horo/Ooinoshishi/L_Ooinoshishi_LookDev -game -windowed -ResX=1920 -ResY=1080        # 昼の曇り空
& $editor $project /Game/Horo/Ooinoshishi/L_Ooinoshishi_LookDev_Dusk -game -windowed -ResX=1920 -ResY=1080   # 夕方
```

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\ooinoshishi\build_ooinoshishi.py
& $blender -b .\SourceArt\ooinoshishi\ooinoshishi.blend -P .\SourceArt\ooinoshishi\anim_ooinoshishi.py
```

SourceArt/ooinoshishi の ooinoshishi.fbx か anim_ooinoshishi_events.json が変わったら、次の1つで全部作り直します。FBX の動きは、数が変わってもそのまま取り込みます。足が着くコマや進む長さは anim_ooinoshishi_events.json から読みます。胸の穴は、シェイプキー Healed が 0→1 でふさがります。この値は Awaken の動きに入れてあり、Awaken を流すとふさがります（時間は import_ooinoshishi.py の HEAL）。その後に別の動きへ移るときは、ゲームから Healed を 1 のまま保ってください。見せ場面の順と長さは build_ooinoshishi_scene.py の PARTS、カメラは SHOTS にあります。先に翼龍のアセットが要ります（雲のような模様の素材を借りています）。最後に HORO_OOINOSHISHI_ALL_OK が出れば成功です。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_ooinoshishi.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_OOINOSHISHI_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

岩と灰の模様は、Blender で Tools/make_ooinoshishi_textures.py を動かすと Tools/textures に出ます。飛び散る石の形は make_ooinoshishi_meshes.py で Tools/meshes に出ます。胸の穴の位置と縁の形は import_ooinoshishi.py の HOLE、AXIS、LIP に書いてあるので、穴の形を変えたときはここも直します。

正気に戻す演出では、メッシュの全部の材質の Corruption と、霧の User.Corruption を、同じ値で 1 から 0 へ下げます。灰が岩に戻り、穴がふさがり、霧が止まります。霧は骨 spine_03 に付けます。付ける位置と向きは、作り直したときのログの HORO_MIST_AT に出ます。

灰、穴、霧は、灰の猟犬などほかの怪物でも使える部品です。

| 部品 | 使い方 |
| --- | --- |
| MF_UroAsh | 元の色と法線に灰を重ねる。Amount に侵された度合い（0〜1）を入れる |
| MF_UroHole | 黒い穴。Centre、Axis、Radius と縁の高さ L0〜L4 を、その怪物の穴に合わせる |
| NS_UroMist | 黒い霧。+X を穴の外へ向けて置く。User.Size は穴の大きさ（1 で半径32cm） |
| NS_UroAshPuff | 舞い上がる灰。穴がふさがる途中を隠すのに使う |
| NS_BoarDust、NS_BoarChips | 土ぼこりと、石のかけら。地面に置いて出す。User.Burst は一度に出す量（1 で足1つ分）、User.Rate は出し続ける量、User.Size は大きさ |

## 灰の猟犬

Content/Horo/Ryoken に入っています。次の1行で、約10秒の見せ場面が始まります。3体の待機、飛びかかり、若龍の前で右の前足がすべる、若龍の尾の一撃、灰になって崩れる、の順です。

```powershell
& $editor $project /Game/Horo/Ryoken/L_Ryoken -game -windowed -ResX=1920 -ResY=1080
& $editor $project /Game/Horo/Ryoken/L_Ryoken_AshSpit -game -windowed -ResX=1920 -ResY=1080   # 灰を集めて噴く攻撃
```

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\ryoken\build_ryoken.py
& $blender -b .\SourceArt\ryoken\ryoken.blend -P .\SourceArt\ryoken\anim_ryoken.py
```

右の前足の割れ目の形を変えたときは、続けて次の1行で、光る所の表（Tools/glow_ryoken.py）を作り直します。

```powershell
& $blender -b --factory-startup .\SourceArt\ryoken\ryoken.blend -P .\Tools\make_ryoken_glow.py
```

SourceArt/ryoken の ryoken.fbx か anim_ryoken_events.json が変わったら、次の1つで全部作り直します。動きは、数が変わってもそのまま取り込みます。FBX と JSON の動きの名前や長さが合わないときは、途中で止まります。先に翼龍、若龍、大猪のアセットが要ります。最後に HORO_RYOKEN_ALL_OK が出れば成功です。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_ryoken.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_RYOKEN_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

ゲームから動かす値は2つです。どちらもメッシュの全部の材質に同じ値を入れます。

| 値 | 使い方 |
| --- | --- |
| Weak | 0〜1。すべっている間だけ 1 にすると、割れ目の奥から淡い灰白の光がにじむ。石の材質にも同じ値を入れると、前足の石が少し暗くなり光が引き立つ |
| Crumble | ふだんは -1。Crumble の動きに合わせて何コマ目かを入れると、events.json の order の順に体が消える |

| 効果 | 使い方 |
| --- | --- |
| NS_HoundMist | 顔の穴からこぼれる黒い霧。骨 hole に付ける（ずらす位置と向きは build_ryoken_scene.py の effect を参照） |
| NS_HoundGather、NS_HoundSpit | AshSpit で灰を吸い込む効果と、飛ばす効果。骨 hole に付け、events.json のコマの間だけ User.Rate を上げる（場面では 1 と 10） |
| NS_HoundCrumble | 灰になって散る。User.Burst は量、User.Size は大きさ |
| NS_HoundHit、NS_HoundDrag | 打たれた所から一方向（効果の +X）へ飛ぶ石の破片と灰、滑る足もとに引く灰。User.Burst は量 |
| SM_HoundAshPile | 最後に残る灰の山 |

## 石亀

Content/Horo/Ishigame に入っています。次の1行で、約14秒の見せ場面が始まります。小石に驚いて隠れる、そっとのぞく、崖の上で岩がぐらつく、ためらう、ユウの前へ出て踏んばる、落ちてきた岩を甲羅で受ける、震えながら顔を出す、ほっとして喜ぶ、の順です。1章の IshigameBlocksRock に当たります。

```powershell
& $editor $project /Game/Horo/Ishigame/L_Ishigame -game -windowed -ResX=1920 -ResY=1080
& $editor $project /Game/Horo/Ishigame/L_Ishigame_LookDev -game -windowed -ResX=1920 -ResY=1080   # 岩、苔、目、双葉の見た目を確かめる
```

場面のユウは、無地の影の人形（SK_YuuStandIn）です。このリポジトリの assets/models/boy-claude（Claude Code が Blender の台本で作ったもの）を 120cm に縮めて、仮に使っています。取り込み用の写しは SourceArt/yuu_standin/boy_ue.fbx です。ユウのモデルができたら差し替えます（build_ishigame_scene.py の actor("Yuu", ...)）。

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\ishigame\build_ishigame.py
& $blender -b .\SourceArt\ishigame\ishigame.blend -P .\SourceArt\ishigame\anim_ishigame.py
```

SourceArt/ishigame の ishigame.fbx か anim_ishigame_events.json が変わったら、次の1つで全部作り直します。動きは、数が増えてもそのまま取り込みます。FBX と JSON の動きの名前や長さが合わないとき、場面で使うイベントが欠けたときは、途中で止まります。先に翼龍と大猪のアセットが要ります。最後に HORO_ISHIGAME_ALL_OK が出れば成功です。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_ishigame.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_ISHIGAME_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

ゲームから動かすときの決まりは、anim_ishigame_events.json の flow にあります。大事なのは次の3つです。

- かばう: Brace を流し、76〜124 コマ目をくり返す。攻撃が来たら ShellBlock を流し、またくり返しへ戻る
- かばい終わる: Brace は体だけが 14cm 前へ出る。立ち姿へ混ぜる 0.3 秒の間に、アクターを同じだけ前へ動かす
- 歩く: Walk は1秒に 34cm 進む。速く歩かせるときは、動きの速さと進む速さを同じ倍率にする

目の光は材質で描いていて、頭に付いて動きます。目の位置を変えたときは、import_ishigame.py の EYE と GLINTS を直します。落ちる岩の当たる位置（build_ishigame_scene.py の TOUCH）は、ShellBlock の当たりのコマの甲羅の形から求めた値です。甲羅の形かこの動きを変えたときは、見直してください。

## 子狐

Content/Horo/Kogitsune に入っています。次の1行で、約15秒の別れの場面が始まります。坂を走ってくる、話す、ユウの小さな声を聞く、耳がぴんと立って黙って見つめる、手を振る、遠ざかるユウの肩ごしにまだ手を振っている、の順です。2章の終わりの KogitsuneFollows から KogitsuneWaves に当たります。ホロは出ません。

```powershell
& $editor $project /Game/Horo/Kogitsune/L_Kogitsune -game -windowed -ResX=1920 -ResY=1080
& $editor $project /Game/Horo/Kogitsune/L_Kogitsune_LookDev -game -windowed -ResX=1920 -ResY=1080       # 羽、耳、目、風の尾の見た目を確かめる（昼の光）
& $editor $project /Game/Horo/Kogitsune/L_Kogitsune_LookDev_Dim -game -windowed -ResX=1920 -ResY=1080   # 同じものを、設定画に近い暗めの光で見る
& $editor $project /Game/Horo/Kogitsune/L_Kogitsune_WindSickle -game -windowed -ResX=1920 -ResY=1080    # 風の刃の見本
```

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\kogitsune\build_kogitsune.py
& $blender -b .\SourceArt\kogitsune\kogitsune.blend -P .\SourceArt\kogitsune\anim_kogitsune.py
```

SourceArt/kogitsune の kogitsune.fbx か anim_kogitsune_events.json が変わったら、次の1つで全部作り直します。先に翼龍、大猪、石亀のアセットが要ります。最後に HORO_KOGITSUNE_ALL_OK が出れば成功です。霧のクラゲと難破船のヤドカリの場面にも子狐が出るので、続けて rebuild_kurage.py、rebuild_hermit.py の順に動かします。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_kogitsune.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_KOGITSUNE_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

ゲームから動かすときの決まりは、anim_kogitsune_events.json の flow にあります。大事なのは次の3つです。

- 手を振る: EarsUpWave を流し、104〜144 コマ目をくり返す。やめるときは続きを流す
- 黙って見つめる: EarsUpWave の 20〜68 コマ目。顔は体の正面から約45度左を向くので、アクターを回して、顔を相手へ向ける
- 走る: Run は1秒に 300cm、Walk は 50cm 進む

| 効果と値 | 使い方 |
| --- | --- |
| SM_WindSickle | 風の刃。+X へ飛ばす。材質の Show は見え方（0〜1） |
| SM_FoxFeather | 舞う羽。場面では1枚ずつ置いて動かしている |
| MI_Fox_FurBreeze | 風で羽の先がゆれる毛の材質。Sway はゆれる大きさ（cm）。元の M_Fox_Fur は 0 で動かない |
| Night | 別れの場面の空、海、町、明かりの材質の値。0 で夕方、1 で夜 |

弱い所:

- NS_FoxFeathers（羽の粒）は、出た最初の1コマが黒く見えます。場面では使っていません。
- 額は、真上から光が当たると少し平らに見えます。
- 走って止まるところは、専用の動きがないので、足が少しすべります。
- ユウは、石亀の場面と同じ仮の人形です。顔がないので、ユウの正面は暗く写しています。

## 霧のクラゲ

Content/Horo/Kurage に入っています。次の1行で、約16秒の見せ場面が始まります。霧が濃くなる、黒い穴の列が先に浮かぶ、開いて閉じる、子狐が跳びのく、触手が空を切る、芯の割れ目が見える、風の刃が当たる、灰になって崩れる、霧が晴れて光が差す、の順です。

```powershell
& $editor $project /Game/Horo/Kurage/L_Kurage -game -windowed -ResX=1920 -ResY=1080
& $editor $project /Game/Horo/Kurage/L_Kurage_LookDev -game -windowed -ResX=1920 -ResY=1080   # 灰の板、穴、霧のふち、割れ目の見た目を確かめる
```

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\kurage\build_kurage.py
& $blender -b .\SourceArt\kurage\kurage.blend -P .\SourceArt\kurage\anim_kurage.py
```

SourceArt/kurage の kurage.fbx か anim_kurage_events.json が変わったら、次の1つで全部作り直します。先に翼龍、大猪、猟犬、石亀、子狐のアセットが要ります。最後に HORO_KURAGE_ALL_OK が出れば成功です。難破船のヤドカリがクラゲの木の材質を使うので、続けて rebuild_hermit.py も動かします。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_kurage.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_KURAGE_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

ゲームから動かす値は3つです。材質の値ではなく、メッシュの Custom Primitive Data に入れます。薄いふちは別の材質を重ねて描いていて、材質の値では届かないためです。

| 番号 | 値 | 使い方 |
| --- | --- | --- |
| 0 | Crumble | ふだんは 0。Crumble の動きに合わせて何コマ目かを入れると、events.json の order の順に体が消える |
| 1 | Weak | 0〜1。1 にすると、芯の割れ目が光る |
| 2 | Shroud | 0〜1。1 にすると体が霧の色に溶け、黒い穴だけが見える |

| 効果 | 使い方 |
| --- | --- |
| NS_KurageMist | 穴からこぼれる黒い霧 |
| NS_KurageFog | ただよう白い霧。User.Rate は 1 で出続け、0 で止まる。クラゲより後に描くよう、Translucency Sort Priority を 10 にする |
| NS_KurageHit、NS_KurageCrumble、NS_KurageLand | 当たり、崩れ、落ちた板の灰。User.Burst は量、User.Size は大きさ |

弱い所:

- 設定画より石の1面が大きく、細かいひびが少なめです。
- 触手の上の端は平らに切れています。割れ目の寄りでは、灰のかけら（Root で始まる名前のアクター）を置いて隠しています。下から近くで見上げる角度は避けてください。

## 難破船のヤドカリ

Content/Horo/WreckHermit に入っています。次の1行で、約26秒の見せ場面が始まります。海に黒い穴が開く、錨とはさみが先に出て巨体が上がる、錨で桟橋を砕く、港の船をつかんで投げる、影が逃げおくれた者たちに落ちる、翼龍が船を受け止めて港が夜明けのように照らされる、暁落としが船腹の穴に当たる、倒れる、穴がふさがる、目に光が戻る、静かに港を見る、の順です。2章の WreckHermitAppears から HermitHoleCloses に当たります。

```powershell
& $editor $project /Game/Horo/WreckHermit/L_WreckHermit -game -windowed -ResX=1920 -ResY=1080
& $editor $project /Game/Horo/WreckHermit/L_WreckHermit_LookDev -game -windowed -ResX=1920 -ResY=1080   # 設定画と同じ向き、顔、穴、船、甲羅、ふさがった姿
```

形か動きを変えたときは、先に Blender で FBX を作ります。形の台本を動かすと動きが消えるので、必ず2行とも続けて実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup -P .\SourceArt\wreck_hermit\build_wreck_hermit.py
& $blender -b .\SourceArt\wreck_hermit\wreck_hermit.blend -P .\SourceArt\wreck_hermit\anim_wreck_hermit.py
```

港の小さな帆船、港の者たち、桟橋の板や杭は、別の台本で作ります。

```powershell
& $blender -b --factory-startup -P .\SourceArt\harbor_boat\build_harbor_boat.py
```

SourceArt/wreck_hermit の wreck_hermit.fbx か anim_wreck_hermit_events.json、SourceArt/harbor_boat の FBX が変わったら、次の1つで全部作り直します。先に翼龍、大猪、猟犬、石亀、子狐、霧のクラゲのアセットが要ります。最後に HORO_HERMIT_ALL_OK が出れば成功です。

```powershell
$tool = (Resolve-Path .\Tools\rebuild_hermit.py).Path
Remove-Item .\Saved\Logs\Horo.log -ErrorAction Ignore   # 前回の成功の印を拾わないように消す
& "$ue\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" $project /Engine/Maps/Entry "-ExecutePythonScript=$tool" "-EnablePlugins=NiagaraToolsets,SequencerScripting" -unattended -nosplash -stdout -FullStdOutLogOutput
$ok = Select-String -Path .\Saved\Logs\Horo.log -Pattern HORO_HERMIT_ALL_OK -ErrorAction Ignore
if ($ok) { $ok } else { Write-Warning "作り直しが失敗しました" }
```

体は +X を向きます。JSON の位置は前が X、左が Y、上が Z なので、UE では Y の正負を反対にして使います。船腹の穴は左、UE では -Y の側です。

| 値 | 使い方 |
| --- | --- |
| Corruption | 甲羅、船板、帆、目の材質の値。1 で侵された姿、0 で正気の姿。0 にすると灰が消え、目に光が戻る |
| Healed | 穴をふさぐ板のシェイプキー。Recover の 16〜64 コマ目で自動で閉じる。ほかの動きには入っていない。閉じたまま立つ姿は AS_WreckHermit_StandHealed |
| Hole、Ring、Swell、Foam | 海の材質 M_HarborSea の値。黒い穴の半径（cm）、広がる波の半径と高さ（cm）、足もとの泡（0〜1） |
| Night、Dawn | 空と海の材質の値。Night は 0 で夕方、1 で夜。Dawn は翼龍の光 |

| 効果 | 使い方 |
| --- | --- |
| NS_HermitSplash、NS_HermitWood | 水しぶきと、木のかけら。User.Burst は量、User.Size は大きさ |
| NS_HermitMist | 穴からこぼれる黒い霧。骨 ship に付ける |

ゲームでつなぐときの注意:

- Idle と Walk は 0.2 秒かけて混ぜます。
- AnchorSlam は 59 コマ目に、UE の向きで (845, 60, 0) に当たります（JSON は左右の符号が逆）。ThrowShip は 62 コマ目につかみ、109 コマ目に放します。つかんでいる間の船の位置と向きは JSON の表にあります。
- Defeat のあとは錨を離したまま Recover へつなぎます。Idle に戻すと、錨が手に飛びます。

弱い所:

- 甲羅の細かい三角の割れは模様です。輪かくは設定画より角が大きく見えます。
- 海は光を受けない材質です。体や船の影は海に落ちず、足もとを暗くして代わりにしています。
- 翼龍には船を受け止める専用の動きがないので、暁落としの空中の決めの姿を使っています。前足は船のふちに軽く重ねているだけです。
- 港の者たちは仮の形で、動く骨がありません。

## 操作と記録

- Enter、Space、左クリックで全文を表示し、もう一度押すと進みます。演出に続く地の文も同じ操作です。
- 選択では橙になった語、待機では表示し終えた言葉をクリックします。Enter と Space は受付後に押し直します。時間制限はありません。
- 最後のボタンで同じレベル内の冒頭に戻ります。Esc で終了します。
- Saved/Playtest/farewell_waits.csv と HORO_WAIT に選択・待機の記録を残します。列は datetime（UTC）、id、word、seconds_since_shown（Delay 終了からの実秒）、seconds_since_ready（受付からの実秒）、early_presses（Delay 中を含む受付前の決定回数）、outside_clicks（対象区画外のクリック数）です。旧形式は farewell_waits_old_日時.csv に退避します。自動実行は CSV に書き込みません。
- 連打時は最後の入力から選択・再開で0.6秒、待機で1秒の間を置きます。表示完了から最長2秒で受付を開始します。

## 編集

Content/Story/farewell.json を UTF-8 で保存し、起動し直します。words は重複しない3語、steps は一意の id を持つ配列です。末尾を end にします。撮影用に id には英数字とアンダースコアを推奨します。

| type | 項目 |
| --- | --- |
| line | speaker と text。短い台詞を想定し、目安は1枠につき全角68文字まで |
| cue | cue と duration（秒）。showNarration が true の場合は演出後に narration を表示 |
| choice | words 内の word、revealDelay と revealDuration（秒） |
| hold | ボタンの word、revealDelay と revealDuration（秒） |
| end | ボタンの label |

camera は wide / two / horo / bond / hands / rift、ember は 0〜1 です。省略時は前の状態を保ちます。bond は選択・待機・手を離す場面を背中側から、hands は足形を残す場面を正面側から撮ります。cue 名は Source/Horo/Farewell.cpp と HoroStage.cpp を参照してください。新しい演出は両方に追加します。

見た目は AHoroActorVisual を継承し Build で組み立て、SetPose で FHoroPose を反映します。単位は cm、足元が原点、正面は +X です。Contact、Hand、Chest はワールド座標です。Config/DefaultGame.ini の YuClass、DragonClass、TurtleClass、FoxClass、KnightClass を差し替えます。例として ANewDragonVisual のパスは /Script/Horo.NewDragonVisual です。C++ の変更後は再ビルドしてください。

音楽は初期状態では空です。使用権のある音源を /Game/Horo に取り込み、MusicSound=/Game/Horo/MyMusic.MyMusic のように SoundBase のオブジェクトパスを指定します。ループは音源側で設定します。別フォルダーの素材を配布する場合は Cook 対象に追加します。

裂け目の森は design/places/grok-wakare-v2.jpg から Tools/make_rift_texture.ps1 で切り出した Tools/textures/RiftForest.png です。更新時には create_assets.py を再実行します。

## 自動検証

verify_farewell.ps1 は -UeRoot を優先し、省略時は UE_ROOT を参照します。bond の撮影では位置、注視点、水平画角と龍のヨー角を変更できます。PowerShell ではカンマを含む引数を引用符で囲みます。

```powershell
& $editor $project -game -windowed -HoroShot=hold_36 '-HoroCam=-300,-110,58,90,0,42,55' -HoroTurn=-100 '-HoroSpot=-5,46,-16,14,33'
```

-HoroSpot は bond のときだけ、ホロの位置 X,Y と前足の目標 X,Y,Z をこの順に cm で指定します。

生成とビルドを済ませ、描画できるデスクトップで1回ずつ実行します。画面写真は Slate を含むのでウィンドウは最小化しないでください。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\verify_farewell.ps1 -UeRoot $ue
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\verify_farewell.ps1 -UeRoot $ue -Width 1920 -Speed 2 -Hold 8
& $editor $project -game -windowed -ResX=1280 -ResY=720 -HoroShot=cue_33
```

-HoroAuto は -HoroAutoSpeed=2 で演出を進め、hold は受付後に実時間で -HoroAutoHold=8 秒待ちます。受付前の決定、待機、再開後の最初の台詞と状態を確認します。スクリプトは起動したプロセスを待ち、台詞の id、話者、全文を順番に照合し、必須 PNG を確認します。失敗時は終了コード 1 です。

Saved/HoroAuto に result.txt、transcript.jsonl（line のみ）、PNG が残ります。-HoroShot は指定 id までの状態を反映し、代表時点を1枚撮影して終了します。手動で進めたときの任意の待ち時間は再現しません。結果ファイルと同名の画像は上書きされます。顔と枠の重なり、足形、火種の明るさは画像で確認してください。

## フォント

Kosugi Maru は Apache License 2.0 です。Content/UI/Fonts/KosugiMaru-LICENSE.txt をフォントと一緒に配布してください。台本とフォントディレクトリは UFS に含めます。
