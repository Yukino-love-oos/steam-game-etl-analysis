# 继续抓 Steam 真实评论（断点续抓，走本机 Clash 代理）
# 用法：双击同目录的 resume_reviews.bat，或在项目根执行 .\run\resume_reviews.ps1
$ErrorActionPreference = 'Stop'
$root = 'C:\Users\孟安余\Desktop\javaweb_data大作业\steam_game_analysis'
Set-Location $root

# Steam 接口直连会被限速/阻断，这里走本机 Clash Verge 的混合端口
$proxy = 'http://127.0.0.1:7897'
if (-not (Get-NetTCPConnection -LocalPort 7897 -State Listen -ErrorAction SilentlyContinue)) {
    $clashDir = Join-Path $env:APPDATA 'io.github.clash-verge-rev.clash-verge-rev'
    $clashExe = 'C:\Clash Verge\verge-mihomo.exe'
    $clashProfile = Join-Path $clashDir 'profiles\PQJC0001.yaml'
    if (-not (Test-Path $clashProfile)) { $clashProfile = Join-Path $clashDir 'config.yaml' }
    if ((Test-Path $clashExe) -and (Test-Path $clashProfile)) {
        Write-Host '未检测到代理端口，正在启动 Clash 核心...'
        Start-Process -FilePath $clashExe -ArgumentList @('-d', $clashDir, '-f', $clashProfile) -WindowStyle Hidden
        Start-Sleep 4
    } else {
        throw 'Clash 未运行，且找不到可用的 Clash 配置'
    }
}
$env:HTTP_PROXY = $proxy
$env:HTTPS_PROXY = $proxy

$env:PYTHONIOENCODING = 'utf-8'
$log = Join-Path $root ("logs\review_full_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmm'))

Write-Host "开始/续抓评论，代理：$proxy"
Write-Host "日志：$log"
Write-Host "按 Ctrl+C 可随时停止，已抓页面会保留。"

& 'C:\Python313\python.exe' 'src\crawler\run_crawl.py' `
    --regions CN `
    --limit 50 `
    --reviews 50 `
    --max-per-game 20000 `
    --review-delay 0.3 `
    --cooldown 120 `
    --snapshot-date 2026-11-24 `
    --merge-existing 2>&1 | Tee-Object -FilePath $log
