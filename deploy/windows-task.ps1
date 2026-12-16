# Windows: register two Scheduled Tasks for the monitor (run in PowerShell
# from the repo folder). GUESS: untested on Windows so far; tell me if it fails.
$Repo = (Resolve-Path "$PSScriptRoot\..").Path
$Py   = (Get-Command python).Source

$ping = New-ScheduledTaskAction -Execute $Py -Argument "netmon\netmon.py --latency-only --quiet" -WorkingDirectory $Repo
$full = New-ScheduledTaskAction -Execute $Py -Argument "netmon\netmon.py --quiet" -WorkingDirectory $Repo
$chart = New-ScheduledTaskAction -Execute $Py -Argument "netmon\chart.py --plan-down 1000 --plan-up 1000" -WorkingDirectory $Repo

$every5  = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$hourly  = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
$every15 = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)

Register-ScheduledTask -TaskName "netmon-ping"  -Action $ping  -Trigger $every5  -Force
Register-ScheduledTask -TaskName "netmon-speed" -Action $full  -Trigger $hourly  -Force
Register-ScheduledTask -TaskName "netmon-chart" -Action $chart -Trigger $every15 -Force
