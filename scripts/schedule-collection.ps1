# Registers a Windows task that collects new NDCU documents twice a day.
# Run once from any folder:  powershell -ExecutionPolicy Bypass -File scripts\schedule-collection.ps1
# Remove it with:            Unregister-ScheduledTask -TaskName "EPI-NET collection"
[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$uv = (Get-Command uv).Source
if (-not (Test-Path "$root\.env")) { throw "Create $root\.env first. See .env.example" }

$log = "$root\data\collect.log"
# uv treats a backslash in --env-file as an escape, so use a forward slash
# After waking, the laptop may not be online yet, so try up to 6 times, 5 minutes apart
$command = "foreach (`$try in 1..6) { & '$uv' run --env-file ../.env epinet ndcu-collect *> '$log'; " +
    "if (`$LASTEXITCODE -eq 0) { exit 0 }; if (`$try -lt 6) { Start-Sleep 300 } }; exit 1"
$task = @{
    TaskName    = "EPI-NET collection"
    Description = "Collects new dengue documents and copies them to cloud storage"
    Action      = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory "$root\pipeline" `
        -Argument "-NoProfile -WindowStyle Hidden -Command `"$command`""
    Trigger     = @((New-ScheduledTaskTrigger -Daily -At "07:00"), (New-ScheduledTaskTrigger -Daily -At "19:00"))
    Settings    = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
}
if ($PSCmdlet.ShouldProcess($task.TaskName, "Register scheduled task")) {
    Register-ScheduledTask @task -Force | Out-Null
    Write-Output "Scheduled for 07:00 and 19:00. The last result is in $log"
}
