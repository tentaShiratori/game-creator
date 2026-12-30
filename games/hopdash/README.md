# Hop Dash（ホップダッシュ）

オリジナルの 2D 横スクロールアクションです。プレイヤーは自作のドット絵で、既存作品の名前や素材は使っていません。

Godot 4.8 + GDScript で動きます。このリポジトリでの確認には、winget で入れた **Godot Engine 4.8.stable**（`winget install --id GodotEngine.GodotEngine -e`）を使いました。

## 起動方法

### ブラウザ

Web 書き出しには Godot 4.8 の export templates が必要です。初回は公式の `Godot_v4.8-stable_export_templates.tpz` を入手し、Godot のテンプレートフォルダ（Windows では `%APPDATA%\Godot\export_templates\4.8.stable\`）へ展開してください。

```bash
# リポジトリのルートから
npm run build:hopdash
npm run dev:hopdash
```

`http://localhost:5175` を開いてください。`npm run dev:hopdash` は書き出しのあとローカルサーバーで配信します。スレッド無しで書き出しているので、COOP/COEP ヘッダーは不要です。

書き出し成果物は `games/hopdash/export/web/` に出ます。リポジトリには含めず、公開時に再ビルドする想定です。

### Godot で直接起動

```bash
# リポジトリのルートから
npm run dev:hopdash:godot

# このフォルダから
cd games/hopdash
godot --path .
```

Godot エディタで `games/hopdash/project.godot` を開いて再生しても遊べます。

まだ Godot が無い場合:

```bash
winget install --id GodotEngine.GodotEngine -e
```

## 操作方法

| キー | 動作 |
| --- | --- |
| ← → / A D | 左右移動 |
| Space / Z | ジャンプ（押している時間が長いほど高く跳ぶ） |
| Shift / X | ダッシュ（押しながら移動） |
| R / Enter | クリア後・ゲームオーバー後のリスタート |

画面上部にスコア、コイン、残機を表示します。画面下に操作説明があります。

プレイヤーは待機・走り・ジャンプ上昇・落下でポーズが切り替わり、移動速度に応じて走りの再生速度が変わります。

動作確認用に `http://localhost:5175/?demo=run` と `http://localhost:5175/?demo=jump` でも、走りとジャンプのポーズを自動再生できます。通常プレイではクエリは不要です。

## ルール

- 足場を進み、穴に落ちるとミス
- 敵は上から踏むと倒せる。横から当たるとミス
- コインを取るとスコア加算。ブロックを下から叩くとコインが出るものがある
- 右端の旗に触れるとステージクリア
- 残機は 3。0 になるとゲームオーバー

## スプライトの再生成

```bash
cd games/hopdash
npm run generate:sprites
```

`tools/generate_player_sprites.mjs` が `assets/player_sheet.png` を書き出します。

## ヘッドレス確認

```powershell
cd games/hopdash
$env:HOPDASH_CHECK = "1"
godot_console --headless --path .
Remove-Item Env:HOPDASH_CHECK
```

成功すると `HOPDASH_CHECK_PASS` と表示されます。

## 構成

- `project.godot` … 入力マップとメインシーン
- `scenes/` … プレイヤー、敵、コイン、ゴール、ブロック
- `scripts/` … 移動、当たり判定、ステージ構築、HUD、アニメーション切り替え
- `assets/player_sheet.png` … プレイヤースプライトシート
- `assets/KosugiMaru-Regular.ttf` … 画面文字用（Apache License 2.0、`assets/KosugiMaru-LICENSE.txt`）
- `tools/` … スプライト生成と Web 書き出し
- `export_presets.cfg` … スレッド無しの Web プリセット
