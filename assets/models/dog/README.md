# 犬モデル

複数のゲームから使える、簡単なローポリの犬です。Blender の Python スクリプトで再生成できます。

このリポジトリでの作成・確認には **Blender 5.3.1**（winget の `BlenderFoundation.Blender`）を使いました。

## ファイル

| ファイル | 内容 |
| --- | --- |
| `create_dog.py` | モデル生成スクリプト |
| `verify_dog.py` | 原点・向き・書き出しの確認 |
| `dog.blend` | Blender 本体（アーマチュア、Idle / Walk） |
| `dog.fbx` | ゲームエンジン向け FBX |
| `dog.glb` | ゲームエンジン向け glTF バイナリ |
| `preview/*.png` | 斜め前・横・正面のプレビュー |

## 仕様

- ローポリで、胴体・頭・鼻先・耳・4本足・しっぽ・目・鼻があります
- 毛・クリーム色の口元、黒い目と鼻、青い首輪で色分けしています
- 大きさは頭頂までおよそ 0.68 m の小型犬です
- Blender 上では **Z が上、前方向は -Y、原点は足元** です
- FBX / GLB は Y-up で書き出しています
- 簡単なアーマチュアと、待機 (`Idle`)・歩き (`Walk`) アニメーション付きです
- 三角形数は 3748 です

## Blender の用意

まだ入っていない場合:

```powershell
winget install --id BlenderFoundation.Blender -e
```

## 再生成

リポジトリのルートから実行します。

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --python assets/models/dog/create_dog.py
```

`blender` に PATH が通っている場合は次でも同じです。

```powershell
blender --background --python assets/models/dog/create_dog.py
```

確認:

```powershell
blender --background --python assets/models/dog/verify_dog.py
```

成功すると `VERIFY_OK` と出ます。

## Git LFS

`*.blend` / `*.fbx` / `*.glb` とプレビューの `*.png` は Git LFS で管理します。clone 後に実体が必要な場合は次を実行してください。

```powershell
git lfs install
git lfs pull
```
