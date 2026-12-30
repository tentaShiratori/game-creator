# 人狼・サイボーグ人狼・機械の槍

[設定画](../werewolf-design/) をもとに、Blender 5.3.1 の Python スクリプトだけで作ったゲーム用モデルです。頭は [今の狼](../wolf-claude/) のメッシュとテクスチャをそのまま使っています。

| 人狼 | サイボーグ人狼 |
| --- | --- |
| ![人狼](preview/werewolf_three_quarter.png) | ![サイボーグ人狼](preview/cyborg_werewolf_three_quarter.png) |

## ファイル

| ファイル | 内容 |
| --- | --- |
| `werewolf.blend` / `.fbx` / `.glb` | 人狼 |
| `cyborg_werewolf.blend` / `.fbx` / `.glb` | サイボーグ人狼。槍は `.blend` にだけ、別オブジェクトとして入っています |
| `mech_spear.fbx` / `.glb` | 機械の槍 |
| `werewolf_basecolor.png` | 人狼のベースカラー 2048×2048 |
| `cyborg_werewolf_basecolor.png` / `_orm.png` / `_emissive.png` | サイボーグ人狼と槍の共用テクスチャ。ORM は緑が粗さ、青が金属 |
| `create_werewolf.py` / `verify_werewolf.py` | 生成と確認のスクリプト |
| `preview/` | 三面、斜め前後、頭、握り、歩きの連続コマ |

## 仕様

| | 人狼 | サイボーグ人狼 | 槍 |
| --- | --- | --- | --- |
| 三角形 | 32,852 | 約 48,000 | 1,808 |
| 骨 | 59 | 60 | なし |
| 大きさ | 耳の先まで約 1.95 m | 同じ | 全長 2.3 m |

- キャラクターは 1 メッシュ、1 マテリアル。1 頂点への影響は最大 4 本
- Z が上、前は -Y、原点は足元の中央。FBX / GLB は Y-up で書き出し
- 基本姿勢は 2 体とも、腕を下ろした左右対称の立ち姿。指は 1 本ずつ動きます
- `Idle`: 4 秒ループ。サイボーグ人狼は右手で槍を立て、石突きを地面に着けています
- `Walk`: 32 コマ / 30fps のその場歩き。足が滑らない移動速度は計算上 **約 0.88 m/s**

### 槍の持たせ方

槍の原点は握る位置、+Z が穂先です。サイボーグ人狼の骨 `Weapon.R` に、位置と回転を 0 のまま付けると手に収まります。骨の Z 軸が穂先の向きです。

## 再生成

リポジトリのルートから実行します。引数なしなら 2 体を順に作ります。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
& $blender -b --factory-startup --python-exit-code 1 --python assets/models/werewolf-claude/create_werewolf.py   # -- werewolf / cyborg / --no-render も可
& $blender -b --factory-startup --python assets/models/werewolf-claude/verify_werewolf.py -- cyborg_werewolf glb
```

`../werewolf-design/create_design.py` と `../wolf-claude/create_wolf.py` を部品として読み込むので、3 つのフォルダーがそろっている必要があります。

## 作り方

1. **体**: 設定画の立体ラフを低ポリにして、細かい毛の色をテクスチャに焼き込みました。
2. **毛**: たてがみ、肩、尾など輪郭に出る所だけ、立体の毛房を植えています。
3. **装甲**: 体の面に沿う板で、1 枚ごとにゆがまないよう全体で同じ重みにしています。
4. **動き**: 脚と槍を持つ腕は IK を計算し、通常の回転キーとして焼き込みました。

## 既知の制限

- Unreal Engine では [pet-openworld](../../../games/pet-openworld/) で待機、歩行、槍の持ち方を確認しています。FBX の骨は 100 倍の倍率を持つので、槍を骨に付けるときは倍率を打ち消してください。
- FBX は粗さと金属のテクスチャを持ちません。エンジン側で `_orm.png` をつないでください。
- 口を開ける骨と、まばたきはありません。
- 体の UV は左右で共有しているので、片側だけの傷や模様は描けません。
- 腕を真上まで上げるような大きな動きは試していません。肩の装甲が首に当たる可能性があります。
