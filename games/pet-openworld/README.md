# ペットとオープンワールド

Unreal Engine 5.9 の三人称テンプレートを土台にした、ペットと一緒に走り回るシンプルなゲームです。地形はエンジン同梱の BasicShapes で作り、少年が、犬からオオカミ、人狼、サイボーグ人狼へと進化するペットと一緒に冒険します。

## 必要なもの

- Unreal Engine 5.9
- Windows
- C++ プロジェクトなので、Visual Studio 2022 以降（MSVC と Windows SDK）

このリポジトリでは `.uasset` / `.umap` / `.png` を Git LFS で管理しています。クローン後に `git lfs install` と `git lfs pull` を実行してください。

## 開き方

1. Unreal Editor 5.9 を起動する
2. `games/pet-openworld/PetOpenWorld.uproject` を開く
3. 初回はモジュールのビルド確認が出たら Yes を選ぶ
4. マップ `Lvl_ThirdPerson` が開いたら、ツールバーの Play を押す

## 遊び方

| 操作 | 動作 |
| --- | --- |
| W / A / S / D | 移動 |
| マウス | カメラ |
| Space | ジャンプ |
| Shift | ダッシュ |
| Tab | メニューを開く・閉じる |
| ↑ / ↓、Enter | メニューの選択・決定 |

ペットはプレイヤーを追いかけ、近づくと立ち止まります。メニューの「進化」で犬 → オオカミ → 人狼 → サイボーグ人狼の順に 1 段階ずつ進み、「退化」で 1 段階ずつ戻ります。サイボーグ人狼は機械の槍を持っています。演出中は操作できません。「デスクトップに戻る」でゲームを終了します。メニューはマウスでも操作できます。

## 構成

- `PetOpenWorld.uproject` はプロジェクト本体です。
- `Source/PetOpenWorld/` にワールド生成、少年のアニメーション、ペットの追従、メニュー、進化演出、自動検証の C++ コードがあります。
- `Content/Characters/Boy/` と `Content/Pets/` に少年、犬、オオカミ、人狼、サイボーグ人狼、槍のモデルとアニメーション、`Content/Evolution/` に演出用マテリアルがあります。
- `Tools/` にモデルの取り込みやアセット生成に使うエディタ用 Python スクリプトがあります。

## ビルドとアセット生成

リポジトリのルートから PowerShell で実行します。既存のアセットを使う場合、生成手順は省略できます。再生成するときはエディタを閉じてください。

```powershell
$ue = "$env:USERPROFILE\Epic Games\UE_5.9\Engine"
$game = (Resolve-Path games\pet-openworld).Path
$project = "$game\PetOpenWorld.uproject"
& "$ue\Build\BatchFiles\Build.bat" PetOpenWorldEditor Win64 Development "-Project=$project" -WaitMutex
if ($LASTEXITCODE) { throw "ビルド失敗" }

foreach ($script in 'import_boy.py','import_wolf.py','import_werewolf.py','import_cyborg_werewolf.py','setup_boy_player.py','create_evolution_assets.py') {
    & "$ue\Binaries\Win64\UnrealEditor-Cmd.exe" $project -unattended -nopause -nosplash "-ExecutePythonScript=$game\Tools\$script"
    if ($LASTEXITCODE) { throw "$script 失敗" }
}
```

- 少年の FBX を再生成する場合は、取り込み前にリポジトリのルートで `blender -b --factory-startup --python-exit-code 1 --python assets/models/boy-claude/export_boy_ue.py` を実行します。
- `Tools/import_boy.py` は `assets/models/boy-claude/boy_ue.fbx` から少年のメッシュ、マテリアル、待機・歩行アニメーションを `/Game/Characters/Boy` に取り込みます。
- `Tools/import_wolf.py` は `assets/models/wolf-claude/wolf.fbx` からオオカミを `/Game/Pets/Wolf` に取り込みます。
- `Tools/import_werewolf.py` と `Tools/import_cyborg_werewolf.py` は `assets/models/werewolf-claude/` から人狼、サイボーグ人狼、槍を `/Game/Pets/Werewolf` と `/Game/Pets/CyborgWerewolf` に取り込みます。
- `Tools/setup_boy_player.py` はテンプレートの動きを少年用に変換し、プレイヤーのブループリントに設定します。
- `Tools/create_evolution_assets.py` は演出用の背景、光の輪、粒子、発光用マテリアルを `/Game/Evolution` に生成します。
- 既存の犬を再取り込みする場合は、同じ方法で `Tools/import_dog.py` を実行します。

## スタンドアロン起動と自動検証

上で設定した変数を使います。遊ぶ場合は最初の起動コマンドを実行します。自動検証では各モードが終了するまで待ちます。

```powershell
$editor = "$ue\Binaries\Win64\UnrealEditor.exe"
& $editor $project -game -windowed -ResX=1280 -ResY=720
```

```powershell
foreach ($mode in 'PetOpenWorldVerify','PetEvolutionVerify','PetDevolutionVerify','PlayerBoyVerify') {
    Start-Process -FilePath $editor -ArgumentList "`"$project`" -game -windowed -ResX=1280 -ResY=720 -unattended -$mode" -Wait
    Get-Content "$game\Saved\$mode\result.txt" -Encoding UTF8
}
```

`-PlayerBoyVerify` は少年の待機・歩行・走行・ジャンプ・着地と通常のカメラ表示を検証し、画像と判定結果を `Saved/PlayerBoyVerify` に保存します。

`Saved/PetOpenWorldVerify` には移動・追従テスト、`Saved/PetEvolutionVerify` には犬からサイボーグ人狼までの進化、`Saved/PetDevolutionVerify` には犬に戻るまでの退化について、メニュー、演出、ゲーム復帰後の画像と判定結果が保存されます。`result.txt` の `success=true` を確認してください。日本語の表示、発光の強さ、足元の位置は画像でも確認してください。
