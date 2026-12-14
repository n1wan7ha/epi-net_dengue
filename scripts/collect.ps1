# Run by the scheduled task. Collects new documents unless that was done recently.
# The log keeps about the last 1,000 lines, so an earlier failure can still be read.
param([Parameter(Mandatory)][string]$Uv)

$root = Split-Path -Parent $PSScriptRoot
$log = "$root\data\collect.log"
Set-Location "$root\pipeline"
if (Test-Path $log) { (Get-Content $log -Tail 1000) | Set-Content $log -Encoding utf8 }

# After waking, the laptop may not be online yet. If all tries fail, the next hour tries again
foreach ($try in 1..5) {
    "$(Get-Date -Format s) try $try" | Out-File $log -Append -Encoding utf8
    # uv treats a backslash in --env-file as an escape, so use a forward slash
    & $Uv run --env-file ../.env epinet ndcu-collect --skip-hours 10 2>&1 |
        ForEach-Object { "$_" } | Out-File $log -Append -Encoding utf8
    if ($LASTEXITCODE -eq 0) { exit 0 }
    if ($try -lt 5) { Start-Sleep 60 }
}
exit 1
