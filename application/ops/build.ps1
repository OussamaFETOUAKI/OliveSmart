$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot '../runtime/ops'
$config = ConvertFrom-StringData (Get-Content (Join-Path $runtime 'ops.env') -Raw)
$baseUrl = 'http://127.0.0.1:8086'
$login = 'olive-admin:' + $config.OLIVE_JENKINS_PASSWORD
$headers = @{ Authorization = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($login)) }
$jobUrl = "$baseUrl/job/OliveSmart"
$session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$crumb = Invoke-RestMethod -UseBasicParsing -TimeoutSec 60 -Headers $headers -WebSession $session -Uri "$baseUrl/crumbIssuer/api/json"
$headers[$crumb.crumbRequestField] = $crumb.crumb
$job = Invoke-RestMethod -UseBasicParsing -TimeoutSec 60 -Headers $headers -WebSession $session -Uri "$jobUrl/api/json"
if ($job.inQueue -or $job.color -like '*_anime') { throw 'An OliveSmart build is already queued or running.' }
$number = $job.nextBuildNumber
Invoke-WebRequest -UseBasicParsing -TimeoutSec 60 -Headers $headers -WebSession $session -Method Post -Uri "$jobUrl/build" | Out-Null
Write-Output "Jenkins build requested at $jobUrl/$number/"
