# bforge Windows 설치 (PowerShell)
#   cd C:\Users\<you>\Desktop\Project
#   powershell -ExecutionPolicy Bypass -File .claude\skills\blender\scripts\setup_windows.ps1
# 1) Python 확인  2) Blender 탐지  3) 브리지 애드온 설치·활성화  4) 진단  5) 회귀 테스트(선택)
param([switch]$SkipTest)
$ErrorActionPreference = "Stop"
$here  = Split-Path -Parent $MyInvocation.MyCommand.Path
$forge = Join-Path $here "forge.py"

$py = (Get-Command py -ErrorAction SilentlyContinue)
$python = if ($py) { "py" } else { "python" }
& $python --version | Out-Host

if (-not $env:BLENDER_BIN) {
    $cand = Get-ChildItem "C:\Program Files\Blender Foundation" -Recurse -Filter blender.exe -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
    if ($cand) { $env:BLENDER_BIN = $cand.FullName; [Environment]::SetEnvironmentVariable("BLENDER_BIN", $cand.FullName, "User") }
}
if (-not $env:BLENDER_BIN) { Write-Warning "Blender 미설치 → https://www.blender.org/download/ 설치 후 재실행 (또는 python forge.py setup 로 bpy 모듈 사용)"; exit 1 }
Write-Host "Blender: $env:BLENDER_BIN"

& $python $forge install-addon
& $python $forge doctor
if (-not $SkipTest) {
    & $python $forge run (Join-Path $here "..\tests\selftest.py") -o (Join-Path $PWD "out\selftest") --no-preview
}
Write-Host "완료: Blender 를 실행하면 브리지(127.0.0.1:9877)가 자동으로 열립니다. 'python $forge live <build.py>' 로 실시간 조작."
