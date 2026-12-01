# 扩充样本：补抓 17 款游戏，把评论总量推到 100 万左右
# 由计划任务 SteamReviewAdd 调用，避免终端关闭杀进程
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

# 一年内评论量足够、且未抓过的 17 款
$ids = '2406770,2623190,3768760,2680010,5335510,1799840,4530370'
$log = Join-Path $root ("logs\review_add2_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmm'))

& 'C:\Python313\python.exe' 'src\crawler\run_crawl.py' `
    --regions CN `
    --limit 50 `
    --reviews 0 `
    --only-app-ids $ids `
    --max-per-game 20000 `
    --review-delay 0.2 `
    --cooldown 120 `
    --snapshot-date 2026-11-24 `
    --merge-existing 2>&1 | Tee-Object -FilePath $log

