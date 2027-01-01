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
