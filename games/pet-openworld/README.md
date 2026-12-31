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

### スライムとのバトル

草地を歩くスライムに少年が触れると、今の姿のペットで戦います。毎戦 HP・MP は全快し、間合いは「遠い」で始まります。勝ったスライムは消え、約15秒後にプレイヤーから離れた場所に再出現します。敗北時はその場に残ります。復帰後5秒間は再戦しません。メニューと進化演出中は戦闘が始まらず、戦闘中は Tab が無効です。

| 操作 | 戦闘中の動作 |
| --- | --- |
| 矢印 / WASD | 技の選択 |
| Enter / Space | 決定、メッセージ送り |
| 1〜4 | 左上、右上、左下、右下の技を直接使用 |
| マウス | 技をクリックして決定、メッセージをクリックして早送り |

双方が技を選び、素早さ S が高い順に1回ずつ行動します。同速なら先手を抽選し、先に倒された側は行動できません。敵は使える技の期待ダメージに比例する確率で選びます。

| 種族 | H 体力 | M メンタルポイント | A 近攻 | B 近防 | C 遠攻 | D 遠防 | S 素早さ |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 犬 | 60 | 40 | 55 | 45 | 45 | 45 | 55 |
| オオカミ | 80 | 50 | 75 | 60 | 60 | 55 | 70 |
| 人狼 | 100 | 60 | 95 | 75 | 75 | 70 | 80 |
| サイボーグ人狼 | 120 | 70 | 115 | 95 | 95 | 85 | 90 |
| スライム | 70 | 30 | 45 | 60 | 50 | 35 | 35 |

技の括弧内は威力 / 消費 MP です。

| 種別 | ペット（全4形態） | スライム |
| --- | --- | --- |
| 近 | かみつく (60 / 6) | のしかかり (60 / 7) |
| 近・近づく | とびかかる (40 / 4) | たいあたり (40 / 4) |
| 遠 | ほえる (40 / 5、相手の MP を8減らす) | 酸とばし (50 / 5) |
| 遠・離れる | すなかけ (30 / 3) | はねてさがる (25 / 3) |

ダメージは `威力 × 攻撃 / 防御 × 0.25 × 間合い補正 × 動揺補正 × 乱数(0.9〜1.0)` の小数点以下を切り捨て、最低1です。近は A / B、遠は C / D を使います。技の表示とダメージ計算では、間合いを変える技は変更後の間合いで、それ以外は現在の間合いで判定します。技と間合いが合えば有利（1.3倍）、違えば不利（0.7倍）です。とびかかる・すなかけは常に有利です。

MP が0の間は「動揺」し、受けるダメージが1.25倍になります。MP 不足の技は選べません。全技が使えないときは左上の「息をととのえる」で攻撃を休み、最大 MP の40%を回復できます。行動直前に MP が足りなくなった場合も自動で息をととのえます。

## 構成

- `PetOpenWorld.uproject` はプロジェクト本体です。
- `Source/PetOpenWorld/` にワールド生成、少年のアニメーション、ペットの追従、メニュー、進化演出、自動検証の C++ コードがあります。
- `PetBattle.h/.cpp` は乱数を外から受け取る戦闘ルールとイベント列、`PetBattleTests.cpp` はそのテストです。
- `PetSlime` が徘徊し、`PetEncounter` が出現・接触・戦闘進行・復帰を管理します。`PetMenu` と入力ロックを共用し、ポーズ中はディレクターの FTSTicker から `PetBattleStage` と `PetBattleUI.cpp` の Slate 表示を更新します。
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

foreach ($script in 'import_boy.py','import_wolf.py','import_werewolf.py','import_cyborg_werewolf.py','import_slime.py','setup_boy_player.py','create_evolution_assets.py') {
    & "$ue\Binaries\Win64\UnrealEditor-Cmd.exe" $project -unattended -nopause -nosplash "-ExecutePythonScript=$game\Tools\$script"
    if ($LASTEXITCODE) { throw "$script 失敗" }
}
```

- 少年の FBX を再生成する場合は、取り込み前にリポジトリのルートで `blender -b --factory-startup --python-exit-code 1 --python assets/models/boy-claude/export_boy_ue.py` を実行します。
- `Tools/import_boy.py` は `assets/models/boy-claude/boy_ue.fbx` から少年のメッシュ、マテリアル、待機・歩行アニメーションを `/Game/Characters/Boy` に取り込みます。
- `Tools/import_wolf.py` は `assets/models/wolf-claude/wolf.fbx` からオオカミを `/Game/Pets/Wolf` に取り込みます。
- `Tools/import_werewolf.py` と `Tools/import_cyborg_werewolf.py` は `assets/models/werewolf-claude/` から人狼、サイボーグ人狼、槍を `/Game/Pets/Werewolf` と `/Game/Pets/CyborgWerewolf` に取り込みます。
- `Tools/import_slime.py` は `assets/models/slime/slime.fbx` から `/Game/Enemies/Slime` に `SK_Slime` と Idle、Walk、Attack、Spit、Hit、Faint の6アニメーションを取り込みます。読み込みに失敗するとログにエラーを出し、戦闘を無効にします。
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

### 戦闘テストと自動検証

上の4モードではスライムを生成しません。戦闘ルールはエディタの Automation で `PetOpenWorld.Battle` を実行するか、次のコマンドで検査します。犬・オオカミ・人狼・サイボーグ人狼の各4096シードの自動対戦では100ターン以内の決着を確認し、完走数と勝率をテストログに出します。

```powershell
& "$ue\Binaries\Win64\UnrealEditor-Cmd.exe" $project -unattended -nopause -NullRHI -stdout '-ExecCmds=Automation RunTests PetOpenWorld.Battle' '-TestExit=Automation Test Queue Empty'
```

画面を含む検証はスライム取り込み後に描画ありで実行します。

```powershell
Start-Process -FilePath $editor -ArgumentList "`"$project`" -game -windowed -ResX=1280 -ResY=720 -unattended -PetBattleVerify" -Wait
Get-Content "$game\Saved\PetBattleVerify\result.txt" -Encoding UTF8
```

`PetBattleVerify.cpp` は接触後に Slate にキーを送り、Tab の無効化、勝利時のスライム消滅、敗北時の残留、ポーズ・入力・カメラ・HUD・ペット表示の復帰を調べます。犬で勝利した後、オオカミ、人狼、サイボーグ人狼の順に HP を1にして敗北と再戦までの待ち時間を確認します。各戦で姿と種別が一致し、槍がサイボーグ人狼のときだけ表示されることも検査します。制限時間は90秒です。`Saved/PetBattleVerify/result.txt` の `success=true` と、同じフォルダの PNG でフィールド、開始、技選択、近距離攻撃、近い間合い、遠距離攻撃、スライムの攻撃、勝敗と復帰後の表示を確認してください。
