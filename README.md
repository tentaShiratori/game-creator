# Game Creator

ゲームをゲーム単位で追加していくリポジトリです。各ゲームは `games/<ゲーム名>/` に閉じ、独立して開発・テストできます。ブラウザゲームに加え、Unreal Engine のゲームも含みます。

## 全体構成

```
game-creator/
  package.json          # npm workspaces とランチャー用スクリプト
  index.html            # ゲーム一覧ランチャー
  src/                  # ランチャー（ゲーム登録は src/games.ts）
  games/
    tetris/             # テトリス本体
      package.json
      src/
      tests/
      README.md
    pet-openworld/      # Unreal Engine のペット散歩ゲーム
      PetOpenWorld.uproject
      README.md
```

- ルートの `npm run dev` はゲーム一覧ページを起動します（`http://localhost:5173`）
- 各ゲームは自分の `package.json` を持ち、Vite のポートもゲームごとに分けます
- 依存関係はルートで一度 `npm install` すれば、workspaces 経由で各ゲームにも入ります

## 起動方法

Node.js が入っている Windows 環境で、リポジトリのルートから実行します。

```bash
npm install
```

### ゲーム一覧

```bash
npm run dev
```

`http://localhost:5173` を開くと、登録済みゲームの一覧が表示されます。

### テトリス

```bash
npm run dev:tetris
```

`http://localhost:5174` を開いてください。操作方法とルールは [games/tetris/README.md](games/tetris/README.md) を参照してください。

### ペットとオープンワールド

Unreal Engine 5.9 で `games/pet-openworld/PetOpenWorld.uproject` を開きます。操作方法は [games/pet-openworld/README.md](games/pet-openworld/README.md) を参照してください。`.uasset` / `.umap` は Git LFS で管理しています。

`games/tetris` に移動して起動することもできます。

```bash
cd games/tetris
npm run dev
```

本番用ビルド:

```bash
npm run build
npm run build:tetris
```

## テスト

ゲームのテストは、そのゲームのフォルダ単位で実行します。ファイルを指定してください。

```bash
npm test run tests/bag.test.ts -w tetris
npm test run tests/board.test.ts -w tetris
npm test run tests/srs.test.ts -w tetris
npm test run tests/scoring.test.ts -w tetris
npm test run tests/tetris.test.ts -w tetris
```

`games/tetris` 内でも同じです。

```bash
cd games/tetris
npm test run tests/bag.test.ts
```

## 新しいゲームの追加方法

1. `games/<ゲーム名>/` を作る。最低限、次のファイルを置く。
   - `package.json`（`"name"` はフォルダ名と同じにする。例: `"snake"`）
   - `index.html`
   - `vite.config.ts`（他ゲームと重ならない `server.port` を指定する）
   - `tsconfig.json`
   - `src/`
   - 必要なら `tests/` と `README.md`
2. ルートで `npm install` する。`games/*` が workspace なので、新しいフォルダは自動で対象になる。
3. ルートの `package.json` に起動用スクリプトを足す。

   ```json
   "dev:snake": "npm run dev -w snake",
   "build:snake": "npm run build -w snake"
   ```

4. `src/games.ts` の `GAMES` に、タイトル・説明・ポート・起動コマンドを1件追加する。
5. ルートの README に、そのゲームの起動コマンドを追記する。

Unreal Engine のゲームは `games/<ゲーム名>/` に `.uproject` を置き、ブラウザ用の `package.json` は不要です。`src/games.ts` には起動手順を `command` として書き、`port` は省略します。

既存ゲームを雛形にする場合は、`games/tetris/` をコピーして中身を差し替えるのが早いです。ゲーム同士は依存させず、共通化したくなった処理だけ後から切り出してください。
