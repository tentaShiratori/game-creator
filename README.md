# Game Creator

ゲームをゲーム単位で追加していくリポジトリです。各ゲームは `games/<ゲーム名>/` に閉じ、独立して開発・テストできます。ブラウザゲームに加え、Godot と Unreal Engine のゲームも含みます。

## 全体構成

```
game-creator/
  package.json          # npm workspaces とランチャー用スクリプト
  index.html            # ゲーム一覧ランチャー
  src/                  # ランチャー（ゲーム登録は src/games.ts）
  assets/
    models/
      dog/              # 共有の犬 3D モデル（Blender で生成）
  games/
    tetris/             # テトリス本体（TypeScript + Phaser）
      package.json
      src/
      tests/
      README.md
    hopdash/            # ホップダッシュ（Godot 4 + GDScript）
      project.godot
      scenes/
      scripts/
      assets/
      tools/
      README.md
    pet-openworld/      # Unreal Engine のペット散歩ゲーム
      PetOpenWorld.uproject
      README.md
```

- ルートの `npm run dev` はゲーム一覧ページを起動します（`http://localhost:5173`）
- ブラウザゲームは自分の `package.json` を持ち、配信ポートもゲームごとに分けます
- 依存関係はルートで一度 `npm install` すれば、workspaces 経由で各ゲームにも入ります
- Godot のゲームは `project.godot` を Godot 4 で開くか、Web 書き出ししてブラウザで遊びます
- 複数ゲームで使う 3D モデルは `assets/models/` に置きます。犬モデルの作り方は [assets/models/dog/README.md](assets/models/dog/README.md) を参照してください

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

Unreal Engine 5.9 で `games/pet-openworld/PetOpenWorld.uproject` を開きます。ペットは `assets/models/dog/` の犬モデルです。操作方法は [games/pet-openworld/README.md](games/pet-openworld/README.md) を参照してください。`.uasset` / `.umap` は Git LFS で管理しています。

`games/tetris` に移動して起動することもできます。

```bash
cd games/tetris
npm run dev
```

### ホップダッシュ

Godot 4 が必要です。このリポジトリの動作確認には **Godot Engine 4.8.stable** を使いました。入手方法は winget です。

```bash
winget install --id GodotEngine.GodotEngine -e
```

ブラウザで遊ぶ場合は、先に Godot 4.8 の export templates を入れます。Windows では `%APPDATA%\Godot\export_templates\4.8.stable\` に展開します。

```bash
npm run build:hopdash
npm run dev:hopdash
```

`http://localhost:5175` を開いてください。ルートのゲーム一覧からも辿れます。

Godot で直接起動する場合:

```bash
npm run dev:hopdash:godot
```

Godot エディタで `games/hopdash/project.godot` を開いて再生しても遊べます。操作方法とルールは [games/hopdash/README.md](games/hopdash/README.md) を参照してください。

| キー | 動作 |
| --- | --- |
| ← → / A D | 左右移動 |
| Space / Z | ジャンプ（押した長さで高さが変わる） |
| Shift / X | ダッシュ |
| R / Enter | クリア後・ゲームオーバー後のリスタート |

本番用ビルド:

```bash
npm run build
npm run build:tetris
npm run build:hopdash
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

ホップダッシュのヘッドレス確認:

```powershell
cd games/hopdash
$env:HOPDASH_CHECK = "1"
godot_console --headless --path .
Remove-Item Env:HOPDASH_CHECK
```

## 新しいゲームの追加方法

1. `games/<ゲーム名>/` を作る。ブラウザゲームなら最低限、次のファイルを置く。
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

4. `src/games.ts` の `GAMES` に、タイトル・説明・起動コマンドを1件追加する。ブラウザゲームなら `port` も書く。
5. ルートの README に、そのゲームの起動コマンドを追記する。

Godot のゲームを足す場合は、`games/<ゲーム名>/project.godot` を置き、起動コマンドと README、`src/games.ts` への登録を行います。Web 書き出ししてブラウザで遊ぶ場合は、他ゲームと重ならない Vite ポートも指定します。

Unreal Engine のゲームは `games/<ゲーム名>/` に `.uproject` を置き、ブラウザ用の `package.json` は不要です。`src/games.ts` には起動手順を `command` として書き、`port` は省略します。

既存ゲームを雛形にする場合は、近い構成のゲームをコピーして中身を差し替えるのが早いです。ゲーム同士は依存させず、共通化したくなった処理だけ後から切り出してください。

## 共有アセット

犬の 3D モデルは `assets/models/dog/` にあります。Blender 5.3 で `create_dog.py` を実行すると `.blend` / `.fbx` / `.glb` を再生成できます。手順は [assets/models/dog/README.md](assets/models/dog/README.md) を見てください。

`*.uasset` / `*.umap` / `*.png` / `*.blend` / `*.fbx` / `*.glb` は Git LFS 対象です。
