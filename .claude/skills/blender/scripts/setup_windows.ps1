# bforge Windows setup (PowerShell 5.1+ / 7+). ASCII-only on purpose: Windows PowerShell 5.1 reads
# BOM-less UTF-8 as ANSI, which would corrupt non-ASCII text and can break string parsing.
#   cd C:\Users\<you>\Desktop\Project
#   powershell -ExecutionPolicy Bypass -File .claude\skills\blender\scripts\setup_windows.ps1
# Steps: 1) Python  2) Blender detection  3) bridge add-on install/enable  4) doctor  5) selftest (optional)
param([switch]$SkipTest)
$ErrorActionPreference = "Stop"
$here  = Split-Path -Parent $MyInvocation.MyCommand.Path
$forge = Join-Path $here "forge.py"
$env:PYTHONUTF8 = "1"

$python = $null
foreach ($cand in @("py", "python", "python3")) {
    if (Get-Command $cand -ErrorAction SilentlyContinue) { $python = $cand; break }
}
if (-not $python) { Write-Error "Python 3.9+ not found. Install from https://www.python.org/downloads/ (check 'Add to PATH')."; exit 1 }
& $python --version | Out-Host

if (-not $env:BLENDER_BIN) {
    $roots = @("C:\Program Files\Blender Foundation", "$env:LOCALAPPDATA\Programs\Blender Foundation",
               "C:\Program Files (x86)\Steam\steamapps\common\Blender", "C:\Program Files\Steam\steamapps\common\Blender")
    $cand = $roots | Where-Object { Test-Path $_ } | ForEach-Object {
        Get-ChildItem $_ -Recurse -Filter blender.exe -ErrorAction SilentlyContinue } |
        Sort-Object { $_.VersionInfo.FileVersion } -Descending | Select-Object -First 1
    if ($cand) {
        $env:BLENDER_BIN = $cand.FullName
        [Environment]::SetEnvironmentVariable("BLENDER_BIN", $cand.FullName, "User")
    }
}
if (-not $env:BLENDER_BIN) {
    Write-Warning "Blender not found. Install from https://www.blender.org/download/ (or: winget install BlenderFoundation.Blender), then re-run."
    exit 1
}
Write-Host "Blender: $env:BLENDER_BIN"

& $python $forge install-addon
if ($LASTEXITCODE -ne 0) { Write-Error "add-on install failed"; exit 1 }
& $python $forge doctor
if (-not $SkipTest) {
    & $python $forge run (Join-Path $here "..\tests\selftest.py") -o (Join-Path (Get-Location) "out\selftest") --no-preview
    if ($LASTEXITCODE -ne 0) { Write-Error "selftest failed - see out\selftest\run.json"; exit 1 }
}
Write-Host "Done. Start Blender: the bridge listens on 127.0.0.1:9877. Then: $python $forge live <build.py>"
