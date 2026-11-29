# binlog 时间点恢复（PITR）演示脚本
# 用法：powershell -ExecutionPolicy Bypass -File scripts\pitr_demo.ps1
# 前置：MySQL 主库 3307 正在运行，binlog 已开启（MySQL 8 默认开启）
$ErrorActionPreference = 'Stop'

$mysql = 'C:\Users\Public\mysql80\bin\mysql.exe'
$mysqldump = 'C:\Users\Public\mysql80\bin\mysqldump.exe'
$mysqlbinlog = 'C:\Users\Public\mysql80\bin\mysqlbinlog.exe'
$dataDir = 'C:\Users\Public\mysql80\data'
$work = Join-Path $PSScriptRoot '..\backup'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$dumpFile = Join-Path $work 'pitr_demo.sql'

function Invoke-Sql([string]$sql, [string]$database = 'steam_dw') {
    & $mysql -h 127.0.0.1 -P 3307 -uroot -p000000 -D $database -e $sql 2>$null
}

function Get-MasterPosition {
    $line = (& $mysql -h 127.0.0.1 -P 3307 -uroot -p000000 -N -B -e 'SHOW MASTER STATUS' 2>$null) -split "`t"
    return @{ File = $line[0]; Pos = [int64]$line[1] }
}

Write-Output '=== 1. 准备演示表并写入 3 行初始数据 ==='
Invoke-Sql 'DROP TABLE IF EXISTS pitr_demo'
Invoke-Sql @'
CREATE TABLE pitr_demo (
  id INT PRIMARY KEY AUTO_INCREMENT,
  note VARCHAR(100) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
'@
Invoke-Sql "INSERT INTO pitr_demo(note) VALUES ('初始行-1'),('初始行-2'),('初始行-3')"

$p0 = Get-MasterPosition
Write-Output ("备份起点：{0} : {1}" -f $p0.File, $p0.Pos)

Write-Output '=== 2. 全量备份（mysqldump）==='
& $mysqldump -h 127.0.0.1 -P 3307 -uroot -p000000 --single-transaction --source-data=2 steam_dw pitr_demo --result-file=$dumpFile 2>$null
Write-Output ("备份文件：{0}（{1} KB）" -f $dumpFile, [math]::Round((Get-Item $dumpFile).Length / 1KB, 1))

Write-Output '=== 3. 备份后继续写入 2 行（只存在于 binlog）==='
Invoke-Sql "INSERT INTO pitr_demo(note) VALUES ('binlog行-4'),('binlog行-5')"
$p1 = Get-MasterPosition
Write-Output ("恢复终点：{0} : {1}" -f $p1.File, $p1.Pos)
Invoke-Sql 'SELECT COUNT(*) AS rows_before_disaster FROM pitr_demo'

Write-Output '=== 4. 模拟误删表 ==='
Invoke-Sql 'DROP TABLE pitr_demo'
try { Invoke-Sql 'SELECT COUNT(*) FROM pitr_demo' } catch { Write-Output '表已被删除，查询失败（预期）' }

Write-Output '=== 5. 还原全量备份 ==='
$restore = Start-Process -FilePath $mysql -ArgumentList @('-h','127.0.0.1','-P','3307','-uroot','-p000000','-D','steam_dw') -RedirectStandardInput $dumpFile -NoNewWindow -Wait -PassThru
Write-Output ("mysqldump 还原退出码：{0}" -f $restore.ExitCode)
Invoke-Sql 'SELECT COUNT(*) AS rows_after_restore FROM pitr_demo'

Write-Output '=== 6. 回放 binlog 到误删前的时间点 ==='
$binlogPath = Join-Path $dataDir $p1.File
$replayFile = Join-Path $work 'pitr_replay.sql'
& $mysqlbinlog --no-defaults --database=steam_dw --start-position=$($p0.Pos) --stop-position=$($p1.Pos) $binlogPath --result-file=$replayFile 2>$null
Write-Output ("回放 SQL 大小：{0} KB" -f [math]::Round((Get-Item $replayFile).Length / 1KB, 1))
$replay = Start-Process -FilePath $mysql -ArgumentList @('-h','127.0.0.1','-P','3307','-uroot','-p000000','-D','steam_dw') -RedirectStandardInput $replayFile -NoNewWindow -Wait -PassThru
Write-Output ("binlog 回放退出码：{0}" -f $replay.ExitCode)

Write-Output '=== 7. 校验恢复结果 ==='
Invoke-Sql 'SELECT COUNT(*) AS rows_recovered FROM pitr_demo'
Invoke-Sql 'SELECT id, note FROM pitr_demo ORDER BY id'
Write-Output '预期：5 行（3 行来自备份 + 2 行来自 binlog 回放）'
