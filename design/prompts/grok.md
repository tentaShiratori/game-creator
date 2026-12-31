# Grok に渡す画像プロンプト

幼龍と翼龍を1枚ずつ作ります。1回に1つずつ渡してください。

## 作業の指示（Grok がリポジトリを読める場合に、最初に渡す）

```
design/setting.md を読んで、ホロの設定を確認してください。
そのあと、design/prompts/grok.md の「1. 幼龍」と「2. 翼龍」のプロンプトで、画像を1枚ずつ作ってください。
翼龍は design/yokuryu/color.png を手本として添付し、形と色を合わせてください。
design/youryu/codex-youryu.png は見ないでください。別の AI の絵と比べるため、独自の案がほしいです。
保存先は design/youryu/grok-youryu.png と design/yokuryu/grok-yokuryu.png です。
ほかのファイルは変えず、コミットもしないでください。
画像を作れなかった場合は、コードで描いて代用せず、作れなかったと報告してください。
```

## 1. 幼龍

```
Character concept art for a stylised 3D fantasy RPG. A baby dragon made of living obsidian, sitting upright, chest puffed out proudly, holding one oversized front paw out toward the viewer's right as if bossily offering to hold hands.

Body: big head about 40% of his height, short snout, round body, large front paws, short tail ending in a small blade shape. No wings. His whole body, including face and belly, is chipped volcanic glass with flat, hard-edged facets like a knapped stone, not smooth skin, not rubber, not scales. A row of small obsidian shards runs down his back.

Horns: exactly two. One is complete and curves backward. The other is snapped off halfway with a jagged, unlit stump.

Colour and light: almost pure black. Only the facets that catch the light show jewel-beetle iridescence in green, teal, blue and violet. One small dawn-orange ember glows deep inside his chest with a few hairline cracks around it. Orange is the only glowing colour. Large amber eyes with narrow vertical pupils.

Expression: cocky, curious, a little fang showing. Cute enough that you want to take his paw, but clearly a dragon who will become magnificent.

Composition: one character, full body, three-quarter view, centred, simple dusk-purple background, soft rim light, clean readable silhouette, landscape 3:2. Original design that does not resemble any existing franchise character. No text, no logo, no watermark, no other characters.
```

## 2. 翼龍

`design/yokuryu/color.png` を添付して渡します。

```
Use the attached image as the design reference. Keep its silhouette, proportions, colours and glowing parts, and repaint it as polished character concept art for a stylised 3D fantasy RPG.

A majestic young-adult dragon made of living obsidian, standing on four legs with two separate wings raised high, head lifted, calm and fearless. Large enough for a child to ride.

Body: lean and athletic, built from flat, sharp facets of chipped volcanic glass, slightly translucent at the thin edges. Not scales, not smooth skin. Large obsidian shards point backward along the back, biggest just behind the wings and smaller toward the tail. The base of the neck, in front of the wings, has no shards, leaving a seat for a rider. The tail ends in a curved blade.

Wings: thin black obsidian bones. The membranes are made of real fire, bright yellow near the bones, fading to deep orange-red at flickering edges. No skin membrane.

Horns: exactly two. One is long and sweeps backward. The other is snapped off halfway, with firelight leaking from the jagged break.

Colour and light: almost pure black. Only facets that catch the light show jewel-beetle iridescence in green, teal, blue and violet. Dawn-orange light leaks from thin branching cracks that spread from the chest to the legs and tail. Orange is the only glowing colour. Narrow amber eyes with vertical pupils.

Composition: one character, full body, side to three-quarter view facing right, both wings fully inside the frame, simple dusk-purple background, dramatic rim light from the burning wings, clean readable silhouette, landscape 3:2. Original design that does not resemble any existing franchise character. No text, no logo, no watermark, no rider, no other characters.
```

## できた絵の確認

- [ ] 角は2本で、欠けているのは1本だけ
- [ ] 幼龍に翼がない。翼龍は脚が4本、翼が2枚
- [ ] 顔とおなかも、割れた石の面でできている
- [ ] 光る色が橙色だけ
- [ ] 虹色が、光の当たる面にだけ出ている
- [ ] 既存のキャラクターに似ていない
