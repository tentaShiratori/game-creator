# 決定した絵 design/places/grok-wakare-v2.jpg から、裂け目の中の森を切り出す。
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$source = [Drawing.Bitmap]::FromFile((Join-Path $root '..\..\design\places\grok-wakare-v2.jpg'))
$w = 256; $h = 1024
$top = 86.0; $bottom = 538.0
$image = [Drawing.Bitmap]::new($w, $h, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
function Half([double]$t) { 37.0 * [Math]::Pow([Math]::Max(0.0, 1.0 - [Math]::Pow([Math]::Abs(2*$t - 0.96), 2.0)), 0.95) }
function Sample([double]$x, [double]$y) {
    $x0 = [int][Math]::Floor($x); $y0 = [int][Math]::Floor($y); $fx = $x - $x0; $fy = $y - $y0
    $a = $source.GetPixel($x0,$y0); $b = $source.GetPixel($x0+1,$y0)
    $c = $source.GetPixel($x0,$y0+1); $d = $source.GetPixel($x0+1,$y0+1)
    foreach ($k in 'R','G','B') {
        [int](($a.$k*(1-$fx) + $b.$k*$fx)*(1-$fy) + ($c.$k*(1-$fx) + $d.$k*$fx)*$fy)
    }
}
for ($j = 0; $j -lt $h; $j++) {
    $t = ($j + .5)/$h
    $half = Half $t
    $center = 858 + 4*$t + 0.0
    # ふちを少し不ぞろいにする。
    $left = .93 - .045*[Math]::Sin($j*.013+1) - .03*[Math]::Sin($j*.037) - .012*[Math]::Sin($j*.11)
    $right = .93 - .045*[Math]::Sin($j*.011+2) - .03*[Math]::Sin($j*.041+1) - .012*[Math]::Sin($j*.097)
    $scale = $half/37.0
    for ($i = 0; $i -lt $w; $i++) {
        $u = (($i + .5)/$w)*2 - 1
        $edge = if ($u -lt 0) { $left*$scale } else { $right*$scale }
        $cover = [Math]::Max(0.0, [Math]::Min(1.0, ($edge - [Math]::Abs($u))*$w/4 + .5))
        if ($edge -lt .008) { $cover = 0.0 }
        # 外側にも内側の色を延ばし、縮小したときに灰色がにじまないようにする。
        $inside = [Math]::Max(-$edge, [Math]::Min($edge, $u))
        $rgb = Sample ($center + $inside*36) ($top + $t*($bottom-$top))
        $image.SetPixel($i, $j, [Drawing.Color]::FromArgb([int](255*$cover), $rgb[0], $rgb[1], $rgb[2]))
    }
}
$image.Save((Join-Path $PSScriptRoot 'textures\RiftForest.png'))
$source.Dispose(); $image.Dispose()
