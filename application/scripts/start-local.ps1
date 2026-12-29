param([string]$JavaHome = $env:JAVA_HOME, [switch]$Wait)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$appRoot = Join-Path $projectRoot 'application'
$runtimeRoot = Join-Path $appRoot 'runtime'
New-Item -ItemType Directory -Force -Path $runtimeRoot | Out-Null
if (-not $JavaHome) { throw 'Set JAVA_HOME to a JDK 17 or later.' }
$javaBinary = Join-Path $JavaHome 'bin/java.exe'
if (-not (Test-Path -LiteralPath $javaBinary)) { throw 'JAVA_HOME does not contain bin/java.exe.' }
if (Test-Path -LiteralPath (Join-Path $runtimeRoot 'processes.json')) { throw 'A process manifest exists. Run stop-local.ps1 first.' }
$pythonBinary = Join-Path $appRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonBinary)) { throw 'Prepare application/.venv first; see application/README.md.' }
$jobs = @()
try {
    $services = @('weather-data-service','soil-sensor-service','water-balance-service','irrigation-recommendation-service','irrigation-tracking-service','api-gateway')
    foreach ($service in $services) {
        $jarPath = Join-Path $appRoot "backend/$service/target/$service-1.0.0.jar"
        if (-not (Test-Path -LiteralPath $jarPath)) { throw "Missing compiled service: $service" }
        $process = Start-Process -FilePath $javaBinary -ArgumentList @('-Xms32m','-Xmx256m','-jar',('"' + $jarPath + '"')) -WorkingDirectory $appRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeRoot "$service.stdout.log") -RedirectStandardError (Join-Path $runtimeRoot "$service.stderr.log") -PassThru
        $jobs += @{ id = $process.Id; kind = $service; startedAt = $process.StartTime.ToUniversalTime().ToString('o') }
    }
    $process = Start-Process -FilePath $pythonBinary -ArgumentList @('-m','uvicorn','app:app','--host','127.0.0.1','--port','8090') -WorkingDirectory (Join-Path $appRoot 'ai-worker') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeRoot 'worker.stdout.log') -RedirectStandardError (Join-Path $runtimeRoot 'worker.stderr.log') -PassThru
    $jobs += @{ id = $process.Id; kind = 'ai-worker'; startedAt = $process.StartTime.ToUniversalTime().ToString('o') }
    $jobs | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeRoot 'processes.json') -Encoding utf8
    Write-Output 'Started 6 Spring Boot processes and the AI worker. Dashboard: http://localhost:8080'
    if ($Wait) { Wait-Process -Id @($jobs | ForEach-Object { $_.id }) }
} catch {
    foreach ($job in $jobs) { Stop-Process -Id $job.id -ErrorAction SilentlyContinue }
    throw
}
