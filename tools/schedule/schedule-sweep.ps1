<#
Schedules a daily /sweep with Windows Task Scheduler.

  powershell -ExecutionPolicy Bypass -File tools\schedule\schedule-sweep.ps1 -Workspace C:\Users\you\jobhunter
  ... -At 7:30am -Days Daily          # other time, every day
  ... -Remove                         # take it off the schedule

It runs as you, while you are logged in (no stored password). If the PC is asleep it
wakes it (needs "Allow wake timers" in Power Options); if the PC was off, the sweep runs
as soon as you log back in. Each run logs to <workspace>\logs\sweep-<date>.log.
#>
param(
    [string]$Workspace = (Get-Location).Path,
    [string]$At = "6:00am",
    [ValidateSet("Weekdays", "Daily")] [string]$Days = "Weekdays",
    [string]$TaskName = "Job Hunter daily sweep",
    [switch]$Remove
)
if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed '$TaskName'."
    return
}
$Workspace = (Resolve-Path $Workspace).Path
if (-not (Test-Path (Join-Path $Workspace ".claude\skills\sweep\SKILL.md"))) {
    Write-Warning "$Workspace has no .claude\skills\sweep\SKILL.md, so /sweep will not be found there."
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    Write-Warning "'claude' is not on PATH. Install Claude Code and run 'claude' once to sign in."
}
$runner = Join-Path $PSScriptRoot "run-sweep.bat"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"`"$runner`" `"$Workspace`"`"" -WorkingDirectory $Workspace
$trigger = if ($Days -eq "Daily") { New-ScheduledTaskTrigger -Daily -At $At }
           else { New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $At }
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Daily Job Hunter /sweep in $Workspace" -Force | Out-Null
$info = Get-ScheduledTask -TaskName $TaskName | Get-ScheduledTaskInfo
Write-Host "Scheduled '$TaskName' ($Days at $At). Next run: $($info.NextRunTime)"
Write-Host "Test it now:  `"$runner`" `"$Workspace`""
