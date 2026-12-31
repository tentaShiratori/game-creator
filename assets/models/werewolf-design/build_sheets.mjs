// render/ の画像を設定画 (PNG 3 枚) に組む。 node assets/models/werewolf-design/build_sheets.mjs
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const url = (p) => pathToFileURL(join(here, p)).href
const chrome = process.env.CHROME ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const W = 1600, H = 1200

const css = `*{box-sizing:border-box;margin:0}body{width:${W}px;height:${H}px;background:#f1f2f3;color:#26282d;position:relative;overflow:hidden;
font-family:"BIZ UDPGothic","Yu Gothic UI",sans-serif;font-size:17px;line-height:1.55}img{position:absolute;display:block}
h1{position:absolute;left:48px;top:32px;font-size:38px;line-height:1.2}.lead{position:absolute;left:48px;top:84px;font-size:18px;color:#565a63}
.cap{position:absolute;text-align:center;font-size:16px;color:#565a63}.dot{position:absolute;width:28px;height:28px;margin:-14px;border-radius:50%;
background:#26282d;color:#fff;font-size:16px;font-weight:700;line-height:28px;text-align:center;box-shadow:0 0 0 2px #f1f2f3}
ol{position:absolute;list-style:none;padding:0}li{position:relative;padding-left:40px;margin-bottom:9px}li .dot{left:14px;top:14px;margin:-13px -14px}
li b{display:block}.pal{position:absolute;display:flex;gap:14px}.pal div{width:86px;font-size:14px;line-height:1.35}.pal i{display:block;height:44px;border-radius:4px;margin-bottom:6px;border:1px solid #0002}
.line{position:absolute;height:1px;background:#0003}`

const heroX = 10, heroY = 110, heroW = 750, heroH = 1050   // 1500x2100 の半分
const views = (k, e) => ['正面', '側面', '背面'].map((t, i) => {
  const v = ['front', 'side', 'back'][i], x = 735 + i * 283
  return `<img src="${url(`render/${k}_${v}.png`)}" style="left:${x + 142.5 - (500 + e) * .325}px;top:112px;width:${(500 + e) * .65}px;height:${500 + e}px"><p class="cap" style="left:${x}px;top:${606 + e}px;width:285px">${t}</p>`
}).join('')
const sheet = (k, title, lead, notes, pal, e = 0) => `<h1>${title}</h1><p class="lead">${lead}</p>
<img src="${url(`render/${k}_hero.png`)}" style="left:${heroX}px;top:${heroY}px;width:${heroW}px;height:${heroH + (e && 200)}px">
${notes.map(([x, y], i) => `<span class="dot" style="left:${heroX + x / 2}px;top:${heroY + y / 2 + (e && 200)}px">${i + 1}</span>`).join('')}
${views(k, e)}<div class="line" style="left:735px;right:48px;top:${646 + e}px"></div>
<ol style="left:735px;top:${668 + e}px;width:430px">${notes.map(([, , t, d], i) => `<li><span class="dot">${i + 1}</span><b>${t}</b>${d}</li>`).join('')}</ol>
<img src="${url(`render/${k}_head.png`)}" style="left:1165px;top:${640 + e}px;width:415px;height:356px">
<div class="pal" style="left:1180px;top:${1040 + e}px">${pal.map(([c, n]) => `<div><i style="background:${c}"></i>${n}</div>`).join('')}</div>${e ? `<img src="${url('render/cyborg_spear.png')}" style="left:735px;top:1250px;width:817px;height:116px">` : ''}`

const fur = [['#424549', '黒毛'], ['#747477', 'グレー毛'], ['#e5d7c5', 'クリーム毛'], ['#d68c21', '瞳']]
const pages = {
  design_werewolf: sheet('werewolf', '人狼', '高さ 約1.95 m（耳の先まで）。今の狼が、そのまま二本足で立ち上がった姿', [
    [745, 430, '頭は今の狼のまま', '琥珀の瞳、眉の斑点、大きな耳、口元を変えない'],
    [590, 650, 'クリームのたてがみ', '首から胸へ広げ、前かがみの大きな上半身に見せる'],
    [660, 885, '胸のグレーの V 帯', '狼の正面の模様を、胸と腹の境目に移す'],
    [1140, 660, '肩と背中の黒い毛', '狼の背の黒い帯を、背中から肩の後ろへ回す'],
    [1110, 1270, '人の手と狼の爪', '5 本指。手先は狼の足先と同じクリーム'],
    [890, 1660, '狼の脚', 'かかとを浮かせた逆関節に見える脚。足は 4 本指'],
  ], fur),
  design_cyborg: sheet('cyborg', 'サイボーグ人狼', '体格は人狼と同じ。毛の模様の境目を、装甲の分割線と色に置き換える', [
    [735, 270, '左半分だけ機械の顔', '左は水色の義眼、右は生身の琥珀の瞳。表情は残す'],
    [500, 760, '胸の装甲と炉心', 'たてがみ、グレー、クリームの順は人狼の胸と同じ'],
    [1080, 700, '毛房形の肩装甲', '先のとがった板を 3 枚重ね、毛の重なりに見せる'],
    [1150, 1080, '前腕の装甲と金属の爪', '水色の発光線。ひじ側に 3 枚の刃'],
    [960, 1400, '節のある機械の尾', '黒、グレー、クリームの順は狼の尾と同じ'],
    [860, 1660, '機械の脚', '関節は人狼と同じ位置。太ももには毛を残す'],
    [214, 560, '機械の槍', '全長 約2.3 m。右手で持つ。左右の牙は狼の耳の形'],
  ], [['#3e424a', '黒の装甲'], ['#7c7f85', 'グレー装甲'], ['#e5d7c5', 'クリーム装甲'], ['#3cd7ff', '発光']], 107),
  // 3 体を同じ縮尺で並べる: 人狼の画像は 2.10 m = 2000px、狼の画像は 0.8 m / 366 = 1px (2 倍で保存)
  design_lineup: (() => {
    const m = 440, floor = 1080, ch = 2.55 * m, cw = ch * 0.65, ih = 2.10 * m, iw = ih * 0.65, top = floor + 0.05 * m - ih
    const k = 0.8 / 366 * m, wh = 610 * k, ww = 710 * k
    const ticks = [0, .5, 1, 1.5, 2].map((z) => `<div class="line" style="left:48px;right:48px;top:${floor - z * m}px"></div><p style="position:absolute;left:48px;top:${floor - z * m - 26}px;font-size:15px;color:#565a63">${z} m</p>`).join('')
    return `<h1>狼から人狼、サイボーグ人狼へ</h1><p class="lead">同じ縮尺で並べた側面。顔、毛色の並び、尾の色分けを 3 体で共通にする</p>${ticks}
<img src="${url('../wolf-claude/preview/side.png')}" style="mix-blend-mode:multiply;left:85px;top:${floor + 30 * k - wh}px;width:${ww}px;height:${wh}px">
<img src="${url('render/werewolf_side.png')}" style="left:555px;top:${top}px;width:${iw}px;height:${ih}px"><img src="${url('render/cyborg_side.png')}" style="left:${1040 + (iw - cw) / 2}px;top:${floor + 0.075 * m - ch}px;width:${cw}px;height:${ch}px">
${[['今の狼　約1.21 m', 100], ['人狼　約1.95 m', 590], ['サイボーグ人狼　約1.95 m', 1070]].map(([t, x]) => `<p class="cap" style="left:${x}px;top:1110px;width:470px;font-size:20px;color:#26282d">${t}</p>`).join('')}`
  })(),
}

const tmp = mkdtempSync(join(tmpdir(), 'sheets-'))
for (const [name, body] of Object.entries(pages)) {
  const html = join(tmp, name + '.html')
  const h = name === 'design_cyborg' ? 1400 : H
  writeFileSync(html, `<!doctype html><html lang="ja"><meta charset="utf-8"><style>${css}body{height:${h}px}</style><body>${body}</body></html>`)
  execFileSync(chrome, ['--headless', '--disable-gpu', '--hide-scrollbars', '--allow-file-access-from-files', `--user-data-dir=${join(tmp, 'p')}`,
    '--force-device-scale-factor=2', `--window-size=${W},${h}`, `--screenshot=${join(here, name + '.png')}`, pathToFileURL(html).href], { stdio: 'ignore' })
  console.log(name)
}
try { rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }) } catch {}
