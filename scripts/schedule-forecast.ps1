# Registers the Windows task that makes the live weekly forecast.
# It needs the live-forecasts worktree beside this checkout. Create it once with
#   git worktree add ..\epi-net_forecasts live-forecasts
# then run from any folder:  powershell -ExecutionPolicy Bypass -File scripts\schedule-forecast.ps1
# Remove it with:            Unregister-ScheduledTask -TaskName "EPI-NET forecast"
[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$live = Join-Path (Split-Path -Parent $root) "epi-net_forecasts"
$uv = (Get-Command uv).Source
$git = (Get-Command git).Source
if (-not (Test-Path "$root\.env")) { throw "Create $root\.env first. See .env.example" }
if (-not (Test-Path "$live\scripts\forecast.ps1")) { throw "Create the worktree $live first" }

# The task starts every hour; forecast.ps1 does real work only when a forecast is due,
# so a Tuesday missed while the laptop slept is caught at the next start.
$run = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass " +
    "-File `"$live\scripts\forecast.ps1`" -Uv `"$uv`" -Data `"$root\data`" -Git `"$git`""
$task = @{
    TaskName    = "EPI-NET forecast"
    Description = "Makes the live weekly dengue forecast and pushes it to the live-forecasts branch"
    Action      = New-ScheduledTaskAction -Execute "conhost.exe" -Argument $run
    Trigger     = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(30) `
        -RepetitionInterval (New-TimeSpan -Hours 1)
    Settings    = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3)
}
if ($PSCmdlet.ShouldProcess($task.TaskName, "Register scheduled task")) {
    Register-ScheduledTask @task -Force | Out-Null
    Write-Output "Scheduled every hour. Results are in $root\data\forecast.log"
}
