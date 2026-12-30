# テトリス

ブラウザで遊べる標準的なテトリスです。TypeScript + Vite + Phaser 3 で実装しています。

## 起動方法

リポジトリのルートで依存関係を入れたあと、次のいずれかで起動します。

```bash
# ルートから
npm run dev:tetris

# このフォルダから
cd games/tetris
npm run dev
```

ブラウザで `http://localhost:5174` を開いてください。

本番用ビルドは次のとおりです。

```bash
npm run build:tetris
npm run preview:tetris
```

## テスト

ゲームロジックは Phaser から独立した TypeScript モジュールです。ファイル単位で実行します。

```bash
# ルートから
npm test run tests/bag.test.ts -w tetris
npm test run tests/board.test.ts -w tetris
npm test run tests/srs.test.ts -w tetris
npm test run tests/scoring.test.ts -w tetris
npm test run tests/tetris.test.ts -w tetris

# このフォルダから
npm test run tests/bag.test.ts
```

## 操作方法

| キー | 動作 |
| --- | --- |
| ← / → | 左右移動 |
| ↓ | ソフトドロップ |
| Space | ハードドロップ |
| Z | 左回転 |
| X / ↑ | 右回転 |
| C / Shift | ホールド |
| P / Esc | 一時停止 / 再開 |
| R / Enter | ゲームオーバー後のリスタート |

画面左側にホールド、右側に NEXT（3つ）、スコア、レベル、消去ライン数を表示します。落下位置はゴーストピースで確認できます。

## ルール

- 盤面は 10×20
- テトリミノは I, O, T, S, Z, J, L の7種
- 出現順は 7-bag ランダマイザ
- 回転は SRS（ウォールキックあり）
- 10ライン消去ごとにレベルが上がり、落下速度が速くなる
- スコアはライン消去、ソフトドロップ、ハードドロップで加算

## 構成

- `src/game/` … 盤面、ピース、回転、ライン消去、スコアなどの純粋なゲームロジック
- `src/scenes/GameScene.ts` … Phaser 3 による描画とキーボード入力
- `tests/` … ゲームロジックのユニットテスト
