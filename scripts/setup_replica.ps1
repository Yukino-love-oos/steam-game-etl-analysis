param(
    [string]$MasterHost = '127.0.0.1',
    [int]$MasterPort = 3306,
    [int]$ReplicaPort = 3308,
    [string]$ReplicaDir = '',
    [string]$ReplicaDb = 'steam_dw'
)

# 在 Windows 上搭建 MySQL 主从复制（3306 -> 3308），供 Spring Boot 读写分离使用。
# 前置：主库已按 README 完成 bootstrap，binlog 已开启（MySQL 8 默认开启）。
$ErrorActionPreference = 'Stop'

$base = $env:MYSQL_BASE
if (-not $base) {
    $cmd = Get-Command mysqld -ErrorAction SilentlyContinue
    if ($cmd) { $base = Split-Path -Parent (Split-Path -Parent $cmd.Source) }
}
if (-not $base) { throw '请设置 MYSQL_BASE 指向 MySQL 安装目录（含 bin\mysqld.exe）' }

$mysql = Join-Path $base 'bin\mysql.exe'
$mysqld = Join-Path $base 'bin\mysqld.exe'
$mysqldump = Join-Path $base 'bin\mysqldump.exe'
$mysqladmin = Join-Path $base 'bin\mysqladmin.exe'

if (-not $ReplicaDir) {
    $parent = Split-Path -Parent $base
    $ReplicaDir = Join-Path $parent 'mysql80_replica'
}
New-Item -ItemType Directory -Force -Path (Join-Path $ReplicaDir 'data') | Out-Null

$masterPass = if ($env:MYSQL_PASSWORD) { $env:MYSQL_PASSWORD } else { '' }
$replicaPass = if ($env:MYSQL_REPLICA_PASSWORD) { $env:MYSQL_REPLICA_PASSWORD } else { $masterPass }
$replUser = 'repl'
$replPass = if ($env:MYSQL_REPL_PASSWORD) { $env:MYSQL_REPL_PASSWORD } else { 'repl123456' }

function Invoke-Master([string]$sql) {
    & $mysql -h $MasterHost -P $MasterPort -uroot "-p$masterPass" -e $sql 2>$null
}

function Invoke-Replica([string]$sql) {
    & $mysql -h 127.0.0.1 -P $ReplicaPort -uroot "-p$replicaPass" -e $sql 2>$null
}

Write-Host '[1/6] 初始化从库数据目录'
$iniPath = Join-Path $ReplicaDir 'my.ini'
$ini = @"
[mysqld]
basedir=$($base -replace '\\','/')
datadir=$(($ReplicaDir -replace '\\','/'))/data
port=$ReplicaPort
bind-address=127.0.0.1
server-id=2
character-set-server=utf8mb4
collation-server=utf8mb4_0900_ai_ci
mysqlx=0
max_connections=200
log-error=$(($ReplicaDir -replace '\\','/'))/data/mysql-error.log
pid-file=$(($ReplicaDir -replace '\\','/'))/data/mysql.pid
relay-log=relay-bin
read-only=ON

[client]
port=$ReplicaPort
default-character-set=utf8mb4
"@
Set-Content -LiteralPath $iniPath -Value $ini -Encoding utf8

if (-not (Test-Path (Join-Path $ReplicaDir 'data\mysql'))) {
    & $mysqld "--defaults-file=$iniPath" --initialize-insecure 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw '从库初始化失败，请查看数据目录下的 mysql-error.log' }
} else {
    Write-Host '数据目录已存在，跳过初始化'
}

Write-Host '[2/6] 启动从库'
if (Get-NetTCPConnection -LocalPort $ReplicaPort -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "从库已在 $ReplicaPort 运行"
} else {
    Start-Process -FilePath $mysqld -ArgumentList @("--defaults-file=$iniPath") -WindowStyle Hidden
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Seconds 1
        if (Get-NetTCPConnection -LocalPort $ReplicaPort -State Listen -ErrorAction SilentlyContinue) { break }
    }
    if (-not (Get-NetTCPConnection -LocalPort $ReplicaPort -State Listen -ErrorAction SilentlyContinue)) {
        throw '从库启动失败，请查看 mysql-error.log'
    }
}

Write-Host '[3/6] 设置从库 root 口令'
& $mysql -h 127.0.0.1 -P $ReplicaPort -uroot -e "ALTER USER 'root'@'localhost' IDENTIFIED BY '$replicaPass'; CREATE USER IF NOT EXISTS 'root'@'127.0.0.1' IDENTIFIED BY '$replicaPass'; GRANT ALL PRIVILEGES ON *.* TO 'root'@'127.0.0.1' WITH GRANT OPTION; FLUSH PRIVILEGES;" 2>$null

Write-Host '[4/6] 在主库创建复制账号'
Invoke-Master "CREATE USER IF NOT EXISTS '$replUser'@'127.0.0.1' IDENTIFIED WITH mysql_native_password BY '$replPass'; ALTER USER '$replUser'@'127.0.0.1' IDENTIFIED WITH mysql_native_password BY '$replPass'; GRANT REPLICATION SLAVE ON *.* TO '$replUser'@'127.0.0.1'; FLUSH PRIVILEGES;"

Write-Host '[5/6] 全量备份并导入从库'
$status = (& $mysql -h $MasterHost -P $MasterPort -uroot "-p$masterPass" -N -B -e 'SHOW MASTER STATUS' 2>$null) -split "`t"
$binlogFile = $status[0]
$binlogPos = [int64]$status[1]
Write-Host "主库 binlog：$binlogFile : $binlogPos"

$dumpFile = Join-Path $ReplicaDir 'seed_steam_dw.sql'
& $mysqldump -h $MasterHost -P $MasterPort -uroot "-p$masterPass" --single-transaction --source-data=2 --databases $ReplicaDb --result-file=$dumpFile 2>$null
if ($LASTEXITCODE -ne 0) { throw 'mysqldump 备份失败' }

$import = Start-Process -FilePath $mysql -ArgumentList @('-h','127.0.0.1','-P',$ReplicaPort,'-uroot',"-p$replicaPass") -RedirectStandardInput $dumpFile -NoNewWindow -Wait -PassThru
if ($import.ExitCode -ne 0) { throw '备份导入从库失败' }

Write-Host '[6/6] 配置并启动复制'
Invoke-Replica "STOP REPLICA; CHANGE REPLICATION SOURCE TO SOURCE_HOST='$MasterHost', SOURCE_PORT=$MasterPort, SOURCE_USER='$replUser', SOURCE_PASSWORD='$replPass', SOURCE_LOG_FILE='$binlogFile', SOURCE_LOG_POS=$binlogPos; START REPLICA;"
Start-Sleep -Seconds 3
Invoke-Replica 'SHOW REPLICA STATUS\G' | Select-String 'Replica_IO_Running:|Replica_SQL_Running:|Seconds_Behind_Source:|Last_SQL_Error:'
Write-Host '完成。Spring Boot 默认连接 3308 从库；未启动从库时会自动退化为单库。'
