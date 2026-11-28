$ErrorActionPreference = 'Stop'

# 可选脚本：仅用于以普通进程方式手动启动 MySQL。
# 若 MySQL 已注册为 Windows 服务，直接 `net start mysql` 即可，不需要本脚本。
# 用法：$env:MYSQL_BASE="C:\Program Files\MySQL\MySQL Server 8.0"; .\run\start_mysql.ps1

$base = $env:MYSQL_BASE
if (-not $base) {
    $cmd = Get-Command mysqld -ErrorAction SilentlyContinue
    if ($cmd) { $base = Split-Path -Parent (Split-Path -Parent $cmd.Source) }
}
if (-not $base) {
    throw '未找到 MySQL。请设置 MYSQL_BASE 指向 MySQL 安装目录（含 bin\mysqld.exe）。'
}

$mysqld = Join-Path $base 'bin\mysqld.exe'
$myini = Join-Path $base 'my.ini'
$port = if ($env:MYSQL_PORT) { [int]$env:MYSQL_PORT } else { 3306 }

if (-not (Test-Path -LiteralPath $mysqld)) {
    throw "找不到 mysqld.exe：$mysqld"
}

$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    Write-Output "MySQL 已在 127.0.0.1:$port 运行，无需重复启动。"
    exit 0
}

$argList = @("--port=$port")
if (Test-Path -LiteralPath $myini) { $argList = @("--defaults-file=$myini") + $argList }
Start-Process -FilePath $mysqld -ArgumentList $argList -WindowStyle Hidden | Out-Null

for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        Write-Output "MySQL 启动成功：127.0.0.1:$port"
        exit 0
    }
}

Write-Output 'MySQL 启动失败，错误日志最后 20 行：'
Get-Content -LiteralPath (Join-Path $base 'data\mysql-error.log') -Tail 20 -ErrorAction SilentlyContinue
exit 1
