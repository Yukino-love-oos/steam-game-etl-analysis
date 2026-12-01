# 实时查看 Steam 评论抓取进度（每 3 秒刷新）
# 用法：双击同目录的 watch_reviews.bat，或执行 .\run\watch_reviews.ps1
param([switch]$Once)

$root = 'C:\Users\孟安余\Desktop\javaweb_data大作业\steam_game_analysis'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Show-Progress {
    $log = Get-ChildItem (Join-Path $root 'logs') -Filter 'review_full_2026*.log' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $log) { Write-Host '还没有抓取日志'; return }

    $all = Get-Content $log.FullName -Encoding utf8
    $pageLines = $all | Select-String 'appid=(\d+) 第 (\d+) 页，累计 (\d+) 条'
    $lastPage = $pageLines | Select-Object -Last 1
    $doneLines = $all | Select-String '评论 appid=.*共 (\d+) 条'
    $failCount = ($all | Select-String '评论抓取失败').Count
    $pages = $pageLines.Count

    try { [Console]::Clear() } catch { }
    Write-Host '==== Steam 真实评论抓取 ====' -ForegroundColor Cyan
    Write-Host ("时间   {0}" -f (Get-Date -Format 'HH:mm:ss'))
    Write-Host ("日志   {0}" -f $log.Name)
    Write-Host ("进程   {0}" -f $(if (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*run_crawl.py*' }) { '运行中' } else { '未运行（已结束或中断）' }))
    Write-Host ''

    if ($lastPage) {
        $m = [regex]::Match($lastPage.Line, 'appid=(\d+) 第 (\d+) 页，累计 (\d+) 条')
        $app = $m.Groups[1].Value; $page = [int]$m.Groups[2].Value; $cnt = $m.Groups[3].Value
        $pageMax = 200
        $pct = [math]::Min(100, [math]::Round($page / $pageMax * 100))
        $filled = [math]::Floor($pct / 5)
        $bar = ('#' * $filled) + ('.' * (20 - $filled))
        Write-Host ("当前   appid {0}  第 {1}/{2} 页  累计 {3} 条" -f $app, $page, $pageMax, $cnt) -ForegroundColor Yellow
        Write-Host ("       [{0}] {1}%" -f $bar, $pct)
    } else {
        Write-Host '当前   还在抓游戏元数据，评论尚未开始' -ForegroundColor Yellow
    }

    Write-Host ''
    Write-Host ("本轮   已抓页面 {0}   完成 {1} 款   失败 {2} 款" -f $pages, $doneLines.Count, $failCount)
    if ($doneLines.Count -gt 0) {
        $sum = 0
        foreach ($line in $doneLines) {
            $mm = [regex]::Match($line.Line, '共 (\d+) 条')
            if ($mm.Success) { $sum += [int]$mm.Groups[1].Value }
        }
        Write-Host ("本轮   已完成评论 {0:N0} 条" -f $sum)
    }
    Write-Host ''
    Write-Host '最近日志：' -ForegroundColor DarkGray
    $all | Select-Object -Last 4 | ForEach-Object { Write-Host ("  " + $_) -ForegroundColor DarkGray }
    Write-Host ''
    Write-Host '按 Ctrl+C 退出监控（不会停止抓取）' -ForegroundColor DarkGray
}

if ($Once) { Show-Progress } else { while ($true) { Show-Progress; Start-Sleep 3 } }
