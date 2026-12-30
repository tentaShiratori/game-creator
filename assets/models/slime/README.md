# スライムモデル

敵キャラクター用のスライムです。`create_slime.py` だけで再生成できます。Blender 5.3.1 で確認しています。

![斜め前](preview/three_quarter.png)

![アニメーション一覧](preview/animations.png)

## 仕様

- 高さ約 0.6 m、直径約 0.85 m、5,259 三角形
- Blender 上では Z が上、前方向は -Y、原点は足元（犬モデルと同じ）
- メッシュ1つ、マテリアル1つ、テクスチャ1枚（`slime_basecolor.png`、1024×1024）
- 骨は `Root` / `Body` / `Crown` / `Tip` / `Eye.L` / `Eye.R` / `Mouth`。つぶれや伸びは `Body` の拡縮で付けています
- アニメーションは 24 fps。`Idle` と `Walk` はループ、`Attack`（近距離）、`Spit`（遠距離）、`Hit`、`Faint` は1回再生
- アニメーション一覧の行は上から Idle、Walk、Attack、Spit、Hit、Faint です

## 再生成と確認

リポジトリのルートから実行します。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup --python-exit-code 1 --python assets/models/slime/create_slime.py
& $blender -b --factory-startup --python-exit-code 1 --python assets/models/slime/verify_slime.py
```

`VERIFY_OK` と出れば成功です。Unreal への取り込みは `games/pet-openworld/Tools/import_slime.py` で行います。
