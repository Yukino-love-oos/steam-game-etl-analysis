$ErrorActionPreference = 'Stop'

# 可选脚本：停止以普通进程方式启动的 MySQL。
# 用法：$env:MYSQL_BASE="C:\Program Files\MySQL\MySQL Server 8.0"; .\run\stop_mysql.ps1

$base = $env:MYSQL_BASE
if (-not $base) {
    $cmd = Get-Command mysqladmin -ErrorAction SilentlyContinue
    if ($cmd) { $base = Split-Path -Parent (Split-Path -Parent $cmd.Source) }
}
if (-not $base) {
    throw '未找到 MySQL。请设置 MYSQL_BASE 指向 MySQL 安装目录。'
}

$mysqladmin = Join-Path $base 'bin\mysqladmin.exe'
$port = if ($env:MYSQL_PORT) { [int]$env:MYSQL_PORT } else { 3306 }
$user = if ($env:MYSQL_USER) { $env:MYSQL_USER } else { 'root' }

$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    Write-Output "MySQL 未在 127.0.0.1:$port 运行。"
    exit 0
}

$pwdBackup = $env:MYSQL_PWD
try {
    & $mysqladmin '--protocol=TCP' '--host=127.0.0.1' "--port=$port" "--user=$user" 'shutdown'
    if ($LASTEXITCODE -ne 0) {
        throw "mysqladmin shutdown 失败，退出码 $LASTEXITCODE"
    }
    Write-Output 'MySQL 已停止。'
}
finally {
    if ($null -eq $pwdBackup) { Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue }
    else { $env:MYSQL_PWD = $pwdBackup }
}
