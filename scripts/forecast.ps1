# Run every hour by the "EPI-NET forecast" task, from the live-forecasts worktree.
# Most runs only check that this week's forecast exists. When one is due it collects,
# rebuilds the data, forecasts, then commits and pushes to the live-forecasts branch.
# The push time on GitHub is the public proof of when each forecast was made.
param(
    [Parameter(Mandatory)][string]$Uv,
    [Parameter(Mandatory)][string]$Data,  # the data folder of the main checkout
    [Parameter(Mandatory)][string]$Git
)

$root = Split-Path -Parent $PSScriptRoot
$log = "$Data\forecast.log"
$envFile = (Join-Path (Split-Path -Parent $Data) ".env") -replace "\\", "/"
Set-Location "$root\pipeline"
if (Test-Path $log) { (Get-Content $log -Tail 2000) | Set-Content $log -Encoding utf8 }

function Write-Log([string]$text) { "$(Get-Date -Format s) $text" | Out-File $log -Append -Encoding utf8 }

function Invoke-Epinet([string[]]$arguments) {
    # uv treats a backslash in --env-file as an escape, so the path uses forward slashes
    & $Uv run --locked --extra climate --extra models --env-file $envFile `
        epinet --data-dir $Data @arguments 2>&1 | ForEach-Object { "$_" } |
        Out-File $log -Append -Encoding utf8
    return $LASTEXITCODE
}

# GitHub starts the timed rain-warning job (dmc-alerts.yml) only every 3 to 7 hours instead of
# every 30 minutes, but a direct request runs at once. Without gh or internet the timer remains.
$gh = "$env:ProgramFiles\GitHub CLI\gh.exe"
if (Test-Path $gh) {
    & $gh workflow run dmc-alerts.yml --repo n1wan7ha/epi-net_dengue 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Log "could not start the rain-warning job ($LASTEXITCODE)" }
}

$due = Invoke-Epinet @("forecast", "--due")
if ($due -eq 0) {
    Write-Log "forecast due: refreshing data"
    # A failed refresh is logged but does not stop the forecast: it uses what is on disk.
    foreach ($step in @("ndcu-collect"), @("cases-build"), @("climate-build"), @("indices-build")) {
        $code = Invoke-Epinet $step
        if ($code -ne 0) { Write-Log "$($step -join ' ') failed with $code" }
    }
    $code = Invoke-Epinet @("forecast")
    Write-Log "forecast finished with $code"
} elseif ($due -eq 3) {
    Write-Log "nothing due"
} else {
    Write-Log "forecast check failed with $due"
    exit 1
}

# The public app reads site/latest.json; rebuild it after a new forecast, or if it is missing.
$newest = Get-ChildItem "$root\forecasts" -Filter "????-??-??.csv" | Sort-Object Name | Select-Object -Last 1
$site = "$root\site\latest.json"
if ($newest -and ($due -eq 0 -or -not (Test-Path $site))) {
    $code = Invoke-Epinet @("site-data", "--forecast", $newest.FullName, "--out", $site)
    Write-Log "site data finished with $code"
}

# What pushed each forecast up or down (SHAP), for the demo and the public app: about 4 minutes.
$drivers = "$root\site\drivers.json"
if ($newest -and ($due -eq 0 -or -not (Test-Path $drivers))) {
    $code = Invoke-Epinet @("drivers", "--forecast", $newest.FullName, "--out", $drivers)
    Write-Log "drivers finished with $code"
}

# Recent rain and temperature beside a usual year, for the public app's charts.
$weather = "$root\site\weather.json"
if ($newest -and ($due -eq 0 -or -not (Test-Path $weather))) {
    $code = Invoke-Epinet @("weather-data", "--out", $weather)
    Write-Log "weather data finished with $code"
}

# Commit any new forecast, missed row or site data, and push what has not reached GitHub yet.
& $Git -C $root add forecasts site
& $Git -C $root diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    & $Git -C $root commit -q -m "Live forecast $(Get-Date -Format yyyy-MM-dd)" 2>&1 | Out-File $log -Append -Encoding utf8
}
$ahead = & $Git -C $root rev-list --count "origin/live-forecasts..HEAD"
if ($LASTEXITCODE -ne 0 -or [int]$ahead -gt 0) {
    # A GitHub job also pushes here (site/alerts.json), so take its commits first.
    & $Git -C $root pull -q --rebase origin live-forecasts 2>&1 | ForEach-Object { "$_" } | Out-File $log -Append -Encoding utf8
    Write-Log "pull finished with $LASTEXITCODE"
    & $Git -C $root push -q origin live-forecasts 2>&1 | ForEach-Object { "$_" } | Out-File $log -Append -Encoding utf8
    Write-Log "push finished with $LASTEXITCODE"
}
exit 0
