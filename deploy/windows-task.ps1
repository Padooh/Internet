# Windows: register two Scheduled Tasks for the monitor (run in PowerShell
# from the repo folder). GUESS: untested on Windows so far; tell me if it fails.
$Repo = (Resolve-Path "$PSScriptRoot\..").Path
$Py   = (Get-Command python).Source
# GUESS: 192.168.86.1 is the Nest WiFi default router address. Runs are
# skipped on any other network. Check yours with: ipconfig  (Default Gateway)
$HomeGw = if ($env:NETMON_HOME_GATEWAY) { $env:NETMON_HOME_GATEWAY } else { "192.168.86.1" }

$ping = New-ScheduledTaskAction -Execute $Py -Argument "netmon\netmon.py --latency-only --quiet --home-gateway $HomeGw" -WorkingDirectory $Repo
$full = New-ScheduledTaskAction -Execute $Py -Argument "netmon\netmon.py --quiet --home-gateway $HomeGw" -WorkingDirectory $Repo
$chart = New-ScheduledTaskAction -Execute $Py -Argument "netmon\chart.py --plan-down 1000 --plan-up 1000" -WorkingDirectory $Repo

$every5  = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$hourly  = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
$every15 = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)

# Run a missed job once after the laptop wakes, and keep running on battery.
$opts = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName "netmon-ping"  -Action $ping  -Trigger $every5  -Settings $opts -Force
Register-ScheduledTask -TaskName "netmon-speed" -Action $full  -Trigger $hourly  -Settings $opts -Force
Register-ScheduledTask -TaskName "netmon-chart" -Action $chart -Trigger $every15 -Settings $opts -Force
