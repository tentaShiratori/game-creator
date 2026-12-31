param(
    [string]$UeRoot = $env:UE_ROOT,
    [ValidateRange(0.1,20)][double]$Speed = 2,
    [ValidateRange(0,3600)][double]$Hold = 8,
    [ValidateSet(1280,1920)][int]$Width = 1280
)
$ErrorActionPreference = 'Stop'
try {
    if ([string]::IsNullOrWhiteSpace($UeRoot)) {
        throw 'Specify -UeRoot or set UE_ROOT to the UE 5.9 installation directory containing Engine.'
    }
    $root = Split-Path -Parent $PSScriptRoot
    $project = Join-Path $root 'Horo.uproject'
    $exe = Join-Path $UeRoot 'Engine\Binaries\Win64\UnrealEditor.exe'
    $outDir = Join-Path $root 'Saved\HoroAuto'
    $result = Join-Path $outDir 'result.txt'
    $story = Get-Content -LiteralPath (Join-Path $root 'Content\Story\farewell.json') -Encoding UTF8 -Raw | ConvertFrom-Json
    $expected = @($story.steps | Where-Object { $_.type -ceq 'line' })
    $height = $Width * 9 / 16
    $options = @("`"$project`"", '-game', '-windowed', "-ResX=$Width", "-ResY=$height",
        '-unattended', '-nosplash', '-HoroAuto', "-HoroAutoSpeed=$Speed", "-HoroAutoHold=$Hold")
    $start = [DateTime]::UtcNow
    $child = Start-Process -FilePath $exe -ArgumentList $options -WorkingDirectory $root -PassThru
    if (-not $child.WaitForExit([int](1000 * (420 + 180/$Speed + $Hold)))) {
        if (-not $child.HasExited) { $child.Kill() }
        throw 'Horo timeout'
    }
    if ($child.ExitCode -ne 0) { throw "UnrealEditor exit code $($child.ExitCode)" }
    if ((Get-Item -LiteralPath $result).LastWriteTimeUtc -lt $start) { throw 'Stale result' }
    $status = Get-Content -LiteralPath $result -Encoding UTF8
    Write-Output $status
    if ($status -cnotcontains 'success=true') { throw 'HoroAuto failed' }
    $actual = @(Get-Content -LiteralPath (Join-Path $outDir 'transcript.jsonl') -Encoding UTF8 |
        ForEach-Object { ConvertFrom-Json -InputObject $_ })
    if ($expected.Count -ne $actual.Count) { throw "Line count: expected $($expected.Count), got $($actual.Count)" }
    for ($i=0; $i -lt $expected.Count; $i++) {
        foreach ($field in 'id','speaker','text') {
            if (-not [string]::Equals($expected[$i].$field,$actual[$i].$field,[StringComparison]::Ordinal)) {
                throw "Mismatch at line $i ($field): $($expected[$i].$field) / $($actual[$i].$field)"
            }
        }
    }
    $pictures = @('first_line','last_line','end','FriendsGather','OpenRift','PawPrint','YuLookBack',
        'CloseRift','TearDrop','camera_wide','camera_two','camera_horo','camera_bond','camera_hands','camera_rift')
    foreach ($step in $story.steps) {
        if ($step.type -eq 'choice') { $pictures += "$($step.id)_gray" }
        if ($step.type -in 'choice','hold') { $pictures += "$($step.id)_ready" }
    }
    foreach ($name in $pictures) {
        $png = Get-Item -LiteralPath (Join-Path $outDir "$name.png")
        if ($png.LastWriteTimeUtc -lt $start -or $png.Length -lt 8) { throw "Invalid screenshot: $name" }
    }
    Write-Output "PASS $($actual.Count) lines, $($pictures.Count) required screenshots. $outDir"
    exit 0
} catch {
    Write-Error -Message $_.Exception.Message -ErrorAction Continue
    exit 1
}