$ErrorActionPreference = 'Stop'
$runtimeRoot = (Resolve-Path (Join-Path $PSScriptRoot '../runtime')).Path
$manifestPath = Join-Path $runtimeRoot 'processes.json'
if (-not (Test-Path -LiteralPath $manifestPath)) { Write-Output 'No OliveSmart process manifest.'; exit 0 }
$jobs = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
foreach ($job in $jobs) {
    $process = Get-Process -Id $job.id -ErrorAction SilentlyContinue
    if ($process -and [Math]::Abs(($process.StartTime.ToUniversalTime() - ([datetime]$job.startedAt).ToUniversalTime()).TotalSeconds) -lt 2) {
        Stop-Process -Id $job.id
    }
}
Remove-Item -LiteralPath $manifestPath
Write-Output 'Stopped only the processes recorded by the OliveSmart launcher.'
