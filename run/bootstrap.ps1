param(
    [switch]$SkipInstall
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }

if (-not $SkipInstall) {
    Write-Host '[1/7] 安装依赖'
    & $python -m pip install -r requirements.txt
}

Write-Host '[2/7] 建库建表'
& $python 'src\db\init_db.py'

Write-Host '[3/7] 清洗原始数据'
& $python 'src\clean\build_dataset.py'

Write-Host '[4/7] 导出 Excel'
& $python 'src\clean\export_excel.py'

Write-Host '[5/7] 写入数据仓库'
& $python 'src\db\load_dw.py'

Write-Host '[6/7] 生成图表'
& $python 'src\charts\make_charts.py'
& $python 'src\charts\make_charts_plus.py'

Write-Host '[7/7] 文件增量登记'
& $python 'src\db\file_monitor.py' --apply

Write-Host ''
Write-Host '初始化完成。启动 Web：.\run\start_web.ps1'
