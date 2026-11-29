param(
    [switch]$SkipInstall
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }

if (-not $SkipInstall) {
    Write-Host '[1/9] 安装依赖'
    & $python -m pip install -r requirements.txt
}

Write-Host '[2/9] 建库建表'
& $python 'src\db\init_db.py'

Write-Host '[3/9] 清洗原始数据'
& $python 'src\clean\build_dataset.py'

Write-Host '[4/9] 导出 Excel'
& $python 'src\clean\export_excel.py'

Write-Host '[5/9] 写入数据仓库'
& $python 'src\db\load_dw.py'

$rows = if ($env:REVIEW_ROWS) { [int]$env:REVIEW_ROWS } else { 1000000 }
if ($env:REVIEW_EXPAND -eq '0') {
    Write-Host '[6/9] 跳过评论扩样（REVIEW_EXPAND=0）'
} else {
    Write-Host "[6/9] 评论扩样到 $rows 条"
    & $python 'etl\expand_reviews.py' --rows $rows --batch-id batch_20261129_expand
}

Write-Host '[7/9] 补齐覆盖索引'
& $python 'src\db\ensure_indexes.py'

Write-Host '[8/9] 生成图表'
& $python 'src\charts\make_charts.py'
& $python 'src\charts\make_charts_plus.py'

Write-Host '[9/9] 文件增量登记'
& $python 'src\db\file_monitor.py' --apply

Write-Host ''
Write-Host '初始化完成。'
Write-Host '启动 Flask 展示端：.\run\start_web.ps1'
Write-Host '启动 Spring Boot 控制台：.\run\start_backend.ps1'
Write-Host '启用主从读写分离：.\scripts\setup_replica.ps1'
