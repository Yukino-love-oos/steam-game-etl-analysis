# 补齐评论数不足 1 万的游戏（每款补到 1 万~2 万），走本机 Clash 代理
# 由计划任务 SteamReviewFill 调用，避免终端/会话关闭导致进程被杀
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

# 当前不足 1 万的 20 款
$ids = '2909400,2290180,2661300,1466860,962130,5175310,4356430,4459590,641990,1962663,3347910,570,553850,1172470,230410,1158310,1329410,413150,2507950,1203220'
$log = Join-Path $root ("logs\review_fill_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmm'))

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
