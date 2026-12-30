# ペットとオープンワールド

Unreal Engine 5.9 の三人称テンプレートを土台にした、ペットと一緒に走り回るシンプルなゲームです。外部アセットは使わず、テンプレートとエンジン同梱の BasicShapes だけで構成しています。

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

コマンドラインからエディタを開く例:

```bat
"C:\Users\tenta\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe" "D:\workspace\project\game-creator-2\games\pet-openworld\PetOpenWorld.uproject"
```

スタンドアロンで遊ぶ例:

```bat
"C:\Users\tenta\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe" "D:\workspace\project\game-creator-2\games\pet-openworld\PetOpenWorld.uproject" -game -windowed -ResX=1280 -ResY=720
```

## 遊び方

| 操作 | 動作 |
| --- | --- |
| W / A / S / D | 移動 |
| マウス | カメラ |
| Space | ジャンプ |
| Shift | ダッシュ |

開始すると広い地面、起伏、木、岩が周囲に生成されます。オレンジ色のペットがプレイヤーを追いかけ、近づくと近くで待ちます。大きく離れると走って追いつきます。

## 構成

- `PetOpenWorld.uproject` … プロジェクト本体
- `Content/` … Third Person テンプレートと共有パック（キャラクター、入力、レベル試作）
- `Source/PetOpenWorld/` … ワールド生成、ペット追従、ダッシュ、ゲームモード

## ビルド

```bat
"C:\Users\tenta\Epic Games\UE_5.9\Engine\Build\BatchFiles\Build.bat" PetOpenWorldEditor Win64 Development -Project="D:\workspace\project\game-creator-2\games\pet-openworld\PetOpenWorld.uproject" -WaitMutex
```
