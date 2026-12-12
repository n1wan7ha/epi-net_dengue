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
$command = "& '$uv' run --env-file ../.env epinet ndcu-collect *> '$log'; exit `$LASTEXITCODE"
$task = @{
    TaskName    = "EPI-NET collection"
    Description = "Collects new dengue documents and copies them to cloud storage"
    Action      = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory "$root\pipeline" `
        -Argument "-NoProfile -WindowStyle Hidden -Command `"$command`""
    Trigger     = @((New-ScheduledTaskTrigger -Daily -At "07:00"), (New-ScheduledTaskTrigger -Daily -At "19:00"))
    Settings    = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
}
if ($PSCmdlet.ShouldProcess($task.TaskName, "Register scheduled task")) {
    Register-ScheduledTask @task -Force | Out-Null
    Write-Output "Scheduled for 07:00 and 19:00. The last result is in $log"
}
