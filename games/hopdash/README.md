# Hop Dash（ホップダッシュ）

オリジナルの 2D 横スクロールアクションです。図形だけで描いており、既存作品の名前や素材は使っていません。

Godot 4.8 + GDScript で動きます。このリポジトリでの確認には、winget で入れた **Godot Engine 4.8.stable**（`winget install --id GodotEngine.GodotEngine -e`）を使いました。

## 起動方法

Godot 4 が入っている Windows 環境で、次のいずれかで起動します。

```bash
# リポジトリのルートから
npm run dev:hopdash

# このフォルダから
cd games/hopdash
godot --path .
```

Godot エディタで `games/hopdash/project.godot` を開いて再生しても遊べます。

まだ Godot が無い場合は、公式の Windows 版を winget で入れられます。

```bash
winget install --id GodotEngine.GodotEngine -e
```

インストール後、新しいターミナルで `godot --version` が通ることを確認してください。

## 操作方法

| キー | 動作 |
| --- | --- |
| ← → / A D | 左右移動 |
| Space / Z | ジャンプ（押している時間が長いほど高く跳ぶ） |
| Shift / X | ダッシュ（押しながら移動） |
| R / Enter | クリア後・ゲームオーバー後のリスタート |

画面上部にスコア、コイン、残機を表示します。画面下に操作説明があります。

## ルール

- 足場を進み、穴に落ちるとミス
- 敵は上から踏むと倒せる。横から当たるとミス
- コインを取るとスコア加算。ブロックを下から叩くとコインが出るものがある
- 右端の旗に触れるとステージクリア
- 残機は 3。0 になるとゲームオーバー

## ヘッドレス確認

```bash
cd games/hopdash
set HOPDASH_CHECK=1
godot_console --headless --path .
```

PowerShell では次のとおりです。

```powershell
$env:HOPDASH_CHECK = "1"
godot_console --headless --path .
Remove-Item Env:HOPDASH_CHECK
```

成功すると `HOPDASH_CHECK_PASS` と表示されます。

## Web エクスポート

HTML5 用の書き出しは、Godot の export templates を別途入れる必要があります。今回の追加では、Godot で開いて遊べる形を優先しています。

## 構成

- `project.godot` … 入力マップとメインシーン
- `scenes/` … プレイヤー、敵、コイン、ゴール、ブロック
- `scripts/` … 移動、当たり判定、ステージ構築、HUD
- 画像ファイルは使わず、`Polygon2D` と図形で描画しています
