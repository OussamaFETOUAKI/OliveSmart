@echo off
setlocal
title OliveSmart
set "OLIVESMART_LAUNCHER=%~f0"
powershell.exe -NoLogo -NoProfile -Command "$body = ((Get-Content -LiteralPath $env:OLIVESMART_LAUNCHER -Raw) -split '(?m)^:PowerShell\r?\n', 2)[1]; & ([scriptblock]::Create($body))"
if errorlevel 1 (
    echo.
    echo Le lancement a echoue. Consultez le message ci-dessus.
    pause
    exit /b 1
)
exit /b 0

:PowerShell
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $env:OLIVESMART_LAUNCHER
$scripts = Join-Path $root 'application/scripts'
$manifest = Join-Path $root 'application/runtime/processes.json'
$url = 'http://localhost:8080/'

function Test-OliveSmartReady {
    try {
        $dashboard = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 3
        $worker = Invoke-RestMethod -Uri 'http://127.0.0.1:8090/health' -TimeoutSec 3
        return ($dashboard.Content -match '<title>OliveSmart' -and $null -ne $worker)
    } catch {
        return $false
    }
}

$chrome = @(
    "${env:ProgramFiles}\Google\Chrome\Application\chrome.exe"
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe"
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $chrome) { throw 'Google Chrome est introuvable sur ce PC.' }

$startedHere = $false
if (-not (Test-OliveSmartReady)) {
    $gatewayRunning = $false
    if (Test-Path -LiteralPath $manifest) {
        $gateway = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json |
            Where-Object { $_.kind -eq 'api-gateway' }
        if ($gateway) {
            $process = Get-Process -Id $gateway.id -ErrorAction SilentlyContinue
            $gatewayRunning = $process -and [Math]::Abs(
                ($process.StartTime.ToUniversalTime() - ([datetime]$gateway.startedAt).ToUniversalTime()).TotalSeconds
            ) -lt 2
        }
        if (-not $gatewayRunning) { & (Join-Path $scripts 'stop-local.ps1') }
    }

    if (-not $gatewayRunning) {
        if (-not $env:JAVA_HOME) { $env:JAVA_HOME = 'C:\Program Files\Java\jdk-23' }
        $env:TF_NUM_INTRAOP_THREADS = '2'
        $env:TF_NUM_INTEROP_THREADS = '2'
        & (Join-Path $scripts 'start-local.ps1')
        $startedHere = $true
    }

    Write-Host 'OliveSmart demarre. Chrome ouvrira le dashboard quand les services seront prets.'
    $deadline = (Get-Date).AddMinutes(2)
    while (-not (Test-OliveSmartReady)) {
        if ((Get-Date) -ge $deadline) {
            throw 'OliveSmart ne repond pas. Consultez les journaux dans application/runtime.'
        }
        Start-Sleep -Seconds 2
    }
}

Start-Process -FilePath $chrome -ArgumentList ($url + '?connect=local')

if ($startedHere) {
    Write-Host 'OliveSmart est pret. Laissez cette fenetre ouverte pendant utilisation.'
    $services = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
    Wait-Process -Id @($services | ForEach-Object { $_.id }) -ErrorAction SilentlyContinue
}
