param([switch]$MonitoringOnly)

$ErrorActionPreference = 'Stop'
function Get-LocalJson([string]$Url) {
    Invoke-RestMethod -UseBasicParsing -Uri $Url -TimeoutSec 30
}

$services = (Get-LocalJson 'http://127.0.0.1:8500/v1/agent/checks').PSObject.Properties.Value |
    Where-Object { $_.ServiceID -like 'olivesmart-*' }
if (@($services).Count -ne 7 -or @($services | Where-Object status -ne 'passing').Count) {
    throw 'Consul expected seven healthy OliveSmart instances.'
}
Write-Output 'PASS Consul - seven passing checks'
$targets = (Get-LocalJson 'http://127.0.0.1:9090/api/v1/targets').data.activeTargets |
    Where-Object { $_.labels.job -eq 'olivesmart' }
if (@($targets).Count -ne 7 -or @($targets | Where-Object health -ne 'up').Count) {
    throw 'Prometheus expected seven available targets.'
}
Write-Output 'PASS Prometheus - seven active targets'
$grafana = 'http://127.0.0.1:3000/api'
$board = Get-LocalJson "$grafana/dashboards/uid/olivesmart-operations"
if ($board.dashboard.panels.Count -lt 4) { throw 'Grafana dashboard is incomplete.' }
$query = [uri]::EscapeDataString('sum(up{job="olivesmart"})')
$data = Get-LocalJson "$grafana/datasources/proxy/uid/olive-prometheus/api/v1/query?query=$query"
if ($data.data.result[0].value[1] -ne '7') { throw 'Grafana cannot retrieve the seven targets.' }
Write-Output 'PASS Grafana - dashboard and Prometheus query'
if ($MonitoringOnly) { return }
$sonar = 'http://127.0.0.1:9000/api'
if ((Get-LocalJson "$sonar/system/status").status -ne 'UP') { throw 'SonarQube is unavailable.' }
$measure = Get-LocalJson "$sonar/measures/component?component=olivesmart&metricKeys=ncloc"
if ([int]$measure.component.measures[0].value -le 0) { throw 'No OliveSmart analysis in SonarQube.' }
$gate = Get-LocalJson "$sonar/qualitygates/project_status?projectKey=olivesmart"
Write-Output "PASS SonarQube - analysis available, gate $($gate.projectStatus.status)"
$build = Get-LocalJson 'http://127.0.0.1:8086/job/OliveSmart/lastBuild/api/json'
if ($build.result -ne 'SUCCESS') { throw "Jenkins build $($build.number) status $($build.result)" }
Write-Output "PASS Jenkins - build $($build.number) succeeded"
