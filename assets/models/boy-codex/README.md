# 少年モデル

![参考画像とモデルの比較](preview/comparison.png)

上段が支給された三面図、下段が正投影レンダー。靴底と頭頂のスケールを合わせた。側面も正面と同じAポーズなので、参考の側面より手が高い。

[正面](preview/front.png) ・ [側面](preview/side.png) ・ [背面](preview/back.png) ・ [斜め](preview/three_quarter.png)

## 仕様

- boy.blend、boy.fbx、boy.glb。Blender 5.3.1、メートル単位、前方 −Y、上方 +Z。原点は左右の足の間の床面。髪を含む高さ約1.4504 m。
- Scout は8,854頂点、17,004三角形。1メッシュ、19色のマテリアル。外部テクスチャ不要。頂点数は書き出し時の法線やマテリアル境界の分割で変わる。
- Boy は20ボーンのFKリグ。24 fpsで Idle は1〜73（3秒）、Walk は1〜25（1秒）。終端は先頭と同じポーズ。歩行はその場でループし、Root の上下動で接地を補正する。ゲーム側で上下動を保持し、前進を制御する。
- blend はAポーズで開く。Boy を選択し、ドープシートのアクションエディターで Idle または Walk を指定して、終了フレームを上記に合わせる。FBXの再読み込みでは名前に Boy|Boy| が付く場合がある。

## 再生成と検証

リポジトリのルートで次を実行する。既存の同名モデルとプレビューは上書きされる。

~~~powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $blender -b -t 8 --python-exit-code 1 --python assets/models/boy-codex/create_boy.py
& $blender -b --python-exit-code 1 --python assets/models/boy-codex/verify.py
~~~

Blender が PATH にあれば blender -b --python assets/models/boy-codex/create_boy.py でも生成できる。比較画像のみ C:\Users\tenta\wolf-reference\boy_turnaround.jpg が必要。環境変数 BOY_REFERENCE で同じ1280×720画像のパスを変更できる。画像がなければ比較画像の更新をスキップする。

三面図の靴底から髪先までを595 pxとして、各断面を1.45/595 m単位で配置した。胴や手足は楕円断面を四角面で接続し、肘・膝には複数の断面を設けてウェイトを補間した。髪は二次ベジェ曲線に沿って断面を先細りにした房で構成。Cyclesで白背景の4方向を出力する。

制作・調整・確認は約7分。今回の環境で生成スクリプト本体は約11秒、Blenderの起動を含め約16秒。verify.py は3形式を個別に開き、ボーン数と両アクションの変形を確認する。各整数フレームの最下点と床面の差、先頭と末尾の頂点座標差はともに0.1 mm未満だった。

## 調整した点と制約

- 当初はFBX再読込で腰が親に接続され、接地補正が失われた。補正をRootに移して解消した。水平の足滑りを抑えるIKは未実装。
- 参考より後頭部の房が太く、襟やブーツの縫い目、靴底の溝は簡略化した。髪・衣装・顔の細部は独立した面のまとまりを重ねており、極端な屈伸では交差する可能性がある。指と表情用の個別ボーン、UV展開は含まない。
- Blenderのサムネイルキャッシュに書き込みエラーが出た。納品ファイルの保存と再読み込み、プレビュー出力は確認済み。ゲームエンジン上での動作は未検証。
