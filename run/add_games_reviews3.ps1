# 第三轮：把 8 款高评论量游戏的单款上限从 2 万提到 3 万，补齐到 100 万
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\孟安余\Desktop\javaweb_data大作业\steam_game_analysis'
Set-Location $root

$proxy = 'http://127.0.0.1:7897'
if (-not (Get-NetTCPConnection -LocalPort 7897 -State Listen -ErrorAction SilentlyContinue)) {
    $clashDir = Join-Path $env:APPDATA 'io.github.clash-verge-rev.clash-verge-rev'
    $clashExe = 'C:\Clash Verge\verge-mihomo.exe'
    $clashProfile = Join-Path $clashDir 'profiles\PQJC0001.yaml'
    if (-not (Test-Path $clashProfile)) { $clashProfile = Join-Path $clashDir 'config.yaml' }
    if ((Test-Path $clashExe) -and (Test-Path $clashProfile)) {
        Start-Process -FilePath $clashExe -ArgumentList @('-d', $clashDir, '-f', $clashProfile) -WindowStyle Hidden
        Start-Sleep 5
    } else {
        throw 'Clash 未运行，且找不到可用的 Clash 配置'
    }
}
$env:HTTP_PROXY = $proxy
$env:HTTPS_PROXY = $proxy
$env:PYTHONIOENCODING = 'utf-8'

$ids = '730,578080,1091500,1086940,359550,413150,381210,1174180'
$log = Join-Path $root ("logs\review_add3_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmm'))

& 'C:\Python313\python.exe' 'src\crawler\run_crawl.py' `
    --regions CN `
    --limit 50 `
    --reviews 0 `
    --only-app-ids $ids `
    --max-per-game 30000 `
    --review-delay 0.2 `
    --cooldown 120 `
    --snapshot-date 2026-11-24 `
    --merge-existing 2>&1 | Tee-Object -FilePath $log
