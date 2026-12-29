param([string]$AppHost = 'host.docker.internal', [switch]$MonitoringOnly)

$ErrorActionPreference = 'Stop'
$state = Join-Path $PSScriptRoot '../runtime/ops'
New-Item -ItemType Directory -Force -Path $state | Out-Null
$envFile = Join-Path $state 'ops.env'
$tokenFile = Join-Path $state 'sonar-token'
$compose = Join-Path $PSScriptRoot 'compose.yaml'

function New-Password {
    $bytes = New-Object byte[] 24
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    'oA1_' + [Convert]::ToBase64String($bytes)
}

function Wait-Endpoint([string]$Url, [scriptblock]$Ready, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        try {
            $result = Invoke-RestMethod -UseBasicParsing -Uri $Url -TimeoutSec 15
            if (& $Ready $result) { return }
        } catch {
            # Services return connection errors while starting.
        }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $deadline)
    throw "Service did not become ready: $Url"
}

if (-not (Test-Path -LiteralPath $envFile)) {
    $lines = foreach ($key in @('OLIVE_GRAFANA_PASSWORD', 'OLIVE_SONAR_DB_PASSWORD', 'OLIVE_SONAR_PASSWORD', 'OLIVE_JENKINS_PASSWORD')) {
        "$key=$(New-Password)"
    }
    $lines | Set-Content -LiteralPath $envFile -Encoding ascii
}
if (-not (Test-Path -LiteralPath $tokenFile)) { New-Item -ItemType File -Path $tokenFile | Out-Null }
$config = ConvertFrom-StringData (Get-Content -LiteralPath $envFile -Raw)

$targets = @('consul', 'prometheus', 'grafana')
docker compose --env-file $envFile -f $compose up -d @targets
if ($LASTEXITCODE -ne 0) { throw 'The OliveSmart Ops containers could not start.' }

Wait-Endpoint 'http://127.0.0.1:8500/v1/status/leader' { param($r) [bool]$r } 90
$services = @('api-gateway','weather-data-service','soil-sensor-service','water-balance-service',
              'irrigation-recommendation-service','irrigation-tracking-service','ai-worker')
for ($i = 0; $i -lt $services.Count; $i++) {
    $name = $services[$i]
    $port = if ($name -eq 'ai-worker') { 8090 } else { 8080 + $i }
    $metrics = if ($name -eq 'ai-worker') { '/metrics' } else { '/actuator/prometheus' }
    $health = if ($name -eq 'ai-worker') { '/health' } else { '/actuator/health' }
    $registration = @{
        ID = "olivesmart-$name"; Name = $name; Address = $AppHost; Port = $port
        Tags = @('olivesmart'); Meta = @{ metrics_path = $metrics }
        Check = @{ HTTP = "http://${AppHost}:$port$health"; Interval = '10s'; Timeout = '5s' }
    }
    Invoke-RestMethod -UseBasicParsing -Method Put -Uri 'http://127.0.0.1:8500/v1/agent/service/register?replace-existing-checks=true' `
        -ContentType 'application/json' -Body ($registration | ConvertTo-Json -Depth 5) | Out-Null
}

Wait-Endpoint 'http://127.0.0.1:3000/api/health' { param($r) $r.database -eq 'ok' } 180
if ($MonitoringOnly) { return }
docker compose --env-file $envFile -f $compose up -d sonarqube
if ($LASTEXITCODE -ne 0) { throw 'SonarQube could not start.' }
$sonar = 'http://127.0.0.1:9000'
Wait-Endpoint "$sonar/api/system/status" { param($r) $r.status -eq 'UP' } 1200
function Basic-Header([string]$User, [string]$Password) {
    'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("${User}:$Password"))
}
$sonarAuth = @{ Authorization = (Basic-Header 'admin' $config.OLIVE_SONAR_PASSWORD) }
$valid = Invoke-RestMethod -UseBasicParsing -Uri "$sonar/api/authentication/validate" -Headers $sonarAuth
if (-not $valid.valid) {
    Invoke-RestMethod -UseBasicParsing -Method Post -Uri "$sonar/api/users/change_password" `
        -Headers @{ Authorization = (Basic-Header 'admin' 'admin') } `
        -Body @{login='admin'; previousPassword='admin'; password=$config.OLIVE_SONAR_PASSWORD} | Out-Null
}
$projects = Invoke-RestMethod -UseBasicParsing -Uri "$sonar/api/projects/search?projects=olivesmart" -Headers $sonarAuth
if (-not ($projects.components | Where-Object { $_.key -eq 'olivesmart' })) {
    Invoke-RestMethod -UseBasicParsing -Method Post -Uri "$sonar/api/projects/create" `
        -Headers $sonarAuth -Body @{project='olivesmart'; name='OliveSmart'; visibility='public'} | Out-Null
}
if ((Get-Item -LiteralPath $tokenFile).Length -eq 0) {
    $token = Invoke-RestMethod -UseBasicParsing -Method Post -Uri "$sonar/api/user_tokens/generate" `
        -Headers $sonarAuth -Body @{name='olivesmart-jenkins'; type='PROJECT_ANALYSIS_TOKEN'; projectKey='olivesmart'}
    if (-not $token.token) { throw 'SonarQube did not return an analysis token.' }
    [IO.File]::WriteAllText((Resolve-Path -LiteralPath $tokenFile).Path, $token.token)
}
docker compose --env-file $envFile -f $compose up -d jenkins
if ($LASTEXITCODE -ne 0) { throw 'Jenkins could not start.' }
Wait-Endpoint 'http://127.0.0.1:8086/job/OliveSmart/api/json' { param($r) $r.name -eq 'OliveSmart' } 300
Write-Output 'OliveSmart Ops is ready. Consul registered seven application endpoints.'
