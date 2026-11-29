param(
    [switch]$Build,
    [switch]$Foreground
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$jar = Join-Path $backend 'target\steam-dw-backend.jar'

# 读取 config/db.json（若不存在则使用默认 3306）
$hostAddr = '127.0.0.1'
$port = if ($env:MYSQL_PORT) { $env:MYSQL_PORT } else { '3306' }
$user = 'root'
$password = ''
$cfgPath = Join-Path $root 'config\db.json'
if (Test-Path $cfgPath) {
    $cfg = Get-Content $cfgPath -Raw | ConvertFrom-Json
    $hostAddr = $cfg.host
    $port = $cfg.port
    $user = $cfg.user
    $password = $cfg.password
}

$masterUrl = if ($env:DB_MASTER_URL) { $env:DB_MASTER_URL } else {
    "jdbc:mysql://${hostAddr}:${port}/steam_dw?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai"
}
$slavePort = if ($env:MYSQL_SLAVE_PORT) { $env:MYSQL_SLAVE_PORT } else { '3308' }
$slaveUrl = if ($env:DB_SLAVE_URL) { $env:DB_SLAVE_URL } else {
    "jdbc:mysql://${hostAddr}:${slavePort}/steam_dw?useUnicode=true&characterEncoding=utf8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai"
}
$env:DB_MASTER_URL = $masterUrl
$env:DB_SLAVE_URL = $slaveUrl
$env:DB_MASTER_USERNAME = if ($env:DB_MASTER_USERNAME) { $env:DB_MASTER_USERNAME } else { $user }
$env:DB_MASTER_PASSWORD = if ($env:DB_MASTER_PASSWORD) { $env:DB_MASTER_PASSWORD } else { $password }
$env:DB_SLAVE_USERNAME = if ($env:DB_SLAVE_USERNAME) { $env:DB_SLAVE_USERNAME } else { $user }
$env:DB_SLAVE_PASSWORD = if ($env:DB_SLAVE_PASSWORD) { $env:DB_SLAVE_PASSWORD } else { $password }
$env:SERVER_PORT = if ($env:SERVER_PORT) { $env:SERVER_PORT } else { '8080' }

if ($Build -or -not (Test-Path $jar)) {
    $mvn = if ($env:MAVEN_HOME) { Join-Path $env:MAVEN_HOME 'bin\mvn.cmd' } else { (Get-Command mvn -ErrorAction SilentlyContinue).Source }
    if (-not $mvn) { throw '未找到 Maven。请安装 Maven 或设置 MAVEN_HOME，也可以直接提交已构建好的 jar。' }
    Write-Host "构建后端：$mvn"
    Push-Location $backend
    & $mvn -DskipTests package
    Pop-Location
}

$java = if ($env:JAVA_HOME) { Join-Path $env:JAVA_HOME 'bin\java.exe' } else { (Get-Command java).Source }
if (-not (Test-Path $jar)) { throw "未找到 jar：$jar" }

Write-Host "主库：$masterUrl"
Write-Host "从库：$slaveUrl"
Write-Host "控制台：http://127.0.0.1:$env:SERVER_PORT/"

$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
if ($Foreground) {
    & $java -jar $jar
} else {
    $p = Start-Process -FilePath $java -ArgumentList @('-jar', $jar) -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir 'backend.out.log') `
        -RedirectStandardError (Join-Path $logDir 'backend.err.log') -PassThru
    Write-Host "Spring Boot 已启动，PID=$($p.Id)，日志：$logDir\backend.out.log"
}
