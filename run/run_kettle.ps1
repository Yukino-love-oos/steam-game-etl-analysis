$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$kettleHome = $env:KETTLE_HOME
if (-not $kettleHome) {
    Write-Host '未设置 KETTLE_HOME，跳过 Kettle 作业。'
    Write-Host '如需运行：$env:KETTLE_HOME="C:\path\to\data-integration"'
    exit 0
}

$kitchen = Join-Path $kettleHome 'Kitchen.bat'
if (-not (Test-Path -LiteralPath $kitchen)) {
    throw "KETTLE_HOME 下找不到 Kitchen.bat：$kitchen"
}

$logFile = Join-Path $logDir ("kettle_job_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
& $kitchen `
    -file (Join-Path $root 'etl\kettle\kjb_steam_etl.kjb') `
    -logfile $logFile `
    -loglevel Basic
