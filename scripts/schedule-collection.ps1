# Registers a Windows task that collects new NDCU documents about twice a day.
# Run once from any folder:  powershell -ExecutionPolicy Bypass -File scripts\schedule-collection.ps1
# Remove it with:            Unregister-ScheduledTask -TaskName "EPI-NET collection"
[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$uv = (Get-Command uv).Source
if (-not (Test-Path "$root\.env")) { throw "Create $root\.env first. See .env.example" }

# The task starts every hour, but collect.ps1 does nothing if the last success is recent.
# A run stopped by sleep or a lost connection is therefore repeated within the hour.
# conhost --headless runs it without a window that could be closed by accident. It always
# reports success to Windows, so trust data\collect.log or "epinet ndcu-fresh" instead.
$run = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass " +
    "-File `"$root\scripts\collect.ps1`" -Uv `"$uv`""
$task = @{
    TaskName    = "EPI-NET collection"
    Description = "Collects new dengue documents and copies them to cloud storage"
    Action      = New-ScheduledTaskAction -Execute "conhost.exe" -Argument $run
    Trigger     = New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
        -RepetitionInterval (New-TimeSpan -Hours 1)
    Settings    = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
}
if ($PSCmdlet.ShouldProcess($task.TaskName, "Register scheduled task")) {
    Register-ScheduledTask @task -Force | Out-Null
    Write-Output "Scheduled every hour. Results are in $root\data\collect.log"
}
