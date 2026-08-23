<#
    Registers a Windows Scheduled Task that builds the sheet every evening.

    Right-click this file and choose "Run with PowerShell".

    The draws are held in the evening, so the task starts at 21:30 and keeps
    retrying (run.bat --wait) until both websites have published, then writes
    the PDF into the out\ folder.
#>

param(
    [string] $Time     = "21:30",
    [string] $TaskName = "Daily Lottery Results Sheet"
)

$ErrorActionPreference = "Stop"

$root   = Split-Path -Parent $MyInvocation.MyCommand.Definition
$script = Join-Path $root "run_scheduled.bat"

if (-not (Test-Path $script)) {
    Write-Host "Could not find $script" -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}

Write-Host ""
Write-Host "  Task name : $TaskName"
Write-Host "  Runs      : every day at $Time"
Write-Host "  Command   : $script"
Write-Host ""

try {
    $action = New-ScheduledTaskAction -Execute $script -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -Daily -At $Time
    $settings = New-ScheduledTaskSettingsSet `
        -StartWhenAvailable `
        -DontStopOnIdleEnd `
        -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 10)

    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Write-Host "  Replacing the existing task..." -ForegroundColor Yellow
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }

    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $action `
        -Trigger $trigger `
        -Settings $settings `
        -Description "Collects the day's NLB and DLB lottery results and writes a printable PDF." `
        | Out-Null

    Write-Host ""
    Write-Host "  Done. The sheet will be built automatically every day at $Time." -ForegroundColor Green
    Write-Host "  The PDF appears in:  $(Join-Path $root 'out')"
    Write-Host ""
    Write-Host "  To run it right now:      Start-ScheduledTask -TaskName '$TaskName'"
    Write-Host "  To remove the schedule:   Unregister-ScheduledTask -TaskName '$TaskName'"
    Write-Host ""
}
catch {
    Write-Host ""
    Write-Host "  Could not create the scheduled task: $_" -ForegroundColor Red
    Write-Host "  Try again from a PowerShell window opened with 'Run as administrator'."
    Write-Host ""
}

Read-Host "Press Enter to close"
