# 启动本地 Redis（可选中间件）。未安装 Redis 时 Spring Boot 会自动跳过缓存。
# 用法：$env:REDIS_HOME="C:\Users\Public\redis"; .\run\start_redis.ps1
$ErrorActionPreference = 'Stop'

$redisHome = $env:REDIS_HOME
if (-not $redisHome) {
    $cmd = Get-Command redis-server -ErrorAction SilentlyContinue
    if ($cmd) { $redisHome = Split-Path -Parent $cmd.Source }
}
if (-not $redisHome -or -not (Test-Path (Join-Path $redisHome 'redis-server.exe'))) {
    Write-Output '未找到 Redis，跳过。分析接口将不使用缓存。'
    exit 0
}

$port = if ($env:REDIS_PORT) { [int]$env:REDIS_PORT } else { 6379 }
if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
    Write-Output "Redis 已在 127.0.0.1:$port 运行"
    exit 0
}

$conf = Join-Path $redisHome 'redis.windows.conf'
if (-not (Test-Path $conf)) { $conf = $null }
if ($conf) {
    Start-Process -FilePath (Join-Path $redisHome 'redis-server.exe') -ArgumentList @($conf) -WindowStyle Hidden
} else {
    Start-Process -FilePath (Join-Path $redisHome 'redis-server.exe') -ArgumentList @('--port', $port) -WindowStyle Hidden
}
Start-Sleep -Seconds 2
Write-Output "Redis 启动：127.0.0.1:$port"
