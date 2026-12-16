# Home internet monitor: install on Windows 10/11.
#
# From the repo folder, in PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\deploy\install-windows.ps1
#   powershell -ExecutionPolicy Bypass -File .\deploy\install-windows.ps1 -Uninstall
#
# Run it while you're at home: it remembers this network's router so the
# laptop only logs results at home.
param([switch]$Uninstall, [string]$HomeGateway = $env:NETMON_HOME_GATEWAY)
$ErrorActionPreference = "Stop"
$Repo  = (Resolve-Path "$PSScriptRoot\..").Path
$Names = "netmon-ping", "netmon-speed", "netmon-chart"

if ($Uninstall) {
    foreach ($n in $Names) { Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue }
    Write-Host "Removed the netmon scheduled tasks. Your data is still in $Repo\data."
    return
}

# 1. Python. Prefer the py launcher; skip the Microsoft Store placeholder.
$Py = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    try { $Py = & py -3 -c "import sys; print(sys.executable)" 2>$null } catch { $Py = $null }
}
if (-not $Py) {
    $c = Get-Command python -ErrorAction SilentlyContinue
    if ($c -and $c.Source -notlike "*WindowsApps*") { $Py = $c.Source }
}
if (-not $Py -or -not (Test-Path $Py)) {
    Write-Host "Python 3 not found. Install it with:  winget install -e --id Python.Python.3.13"
    Write-Host "then open a new PowerShell window and run this script again."
    exit 1
}
$PyW = Join-Path (Split-Path $Py) "pythonw.exe"   # runs without a console window
if (-not (Test-Path $PyW)) { $PyW = $Py }
Write-Host "Python:     $Py"

# 2. Ookla speed test CLI.
$St = (Get-Command speedtest -ErrorAction SilentlyContinue).Source
if (-not $St -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Ookla Speedtest CLI with winget..."
    winget install -e --id Ookla.Speedtest.CLI --accept-package-agreements --accept-source-agreements | Out-Host
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $St = (Get-Command speedtest -ErrorAction SilentlyContinue).Source
    if (-not $St) {
        $St = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet" -Recurse -Filter speedtest.exe -ErrorAction SilentlyContinue |
              Select-Object -First 1 -ExpandProperty FullName
    }
}
if ($St) { Write-Host "Speedtest:  $St" }
else { Write-Host "Speedtest CLI not found; ping and packet loss will still be logged. Get it from https://www.speedtest.net/apps/cli" }

# 3. Home router address (the network you're on now).
if (-not $HomeGateway) {
    $HomeGateway = (Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue |
                    Sort-Object RouteMetric | Select-Object -First 1).NextHop
}
if (-not $HomeGateway) { $HomeGateway = "192.168.86.1" }   # GUESS: Nest WiFi default
Write-Host "Home router: $HomeGateway (runs on other networks are skipped)"

# 4. Scheduled tasks: ping every 5 min, speed test hourly, chart every 15 min.
$common = "--quiet --home-gateway $HomeGateway"
if ($St) { $common += " --speedtest `"$St`"" }
$acts = @{
    "netmon-ping"  = "`"$Repo\netmon\netmon.py`" --latency-only $common"
    "netmon-speed" = "`"$Repo\netmon\netmon.py`" $common"
    "netmon-chart" = "`"$Repo\netmon\chart.py`" --plan-down 1000 --plan-up 1000"
}
$now = Get-Date
$trig = @{
    "netmon-ping"  = New-ScheduledTaskTrigger -Once -At $now -RepetitionInterval (New-TimeSpan -Minutes 5)
    "netmon-speed" = New-ScheduledTaskTrigger -Once -At $now.Date.AddHours($now.Hour + 1).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
    "netmon-chart" = New-ScheduledTaskTrigger -Once -At $now -RepetitionInterval (New-TimeSpan -Minutes 15)
}
# Catch up once after sleep, keep running on battery, never overlap itself.
$opts = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
foreach ($n in $Names) {
    $a = New-ScheduledTaskAction -Execute $PyW -Argument $acts[$n] -WorkingDirectory $Repo
    Register-ScheduledTask -TaskName $n -Action $a -Trigger $trig[$n] -Settings $opts -Force | Out-Null
}
Write-Host "Scheduled: ping every 5 min, speed test hourly, chart every 15 min."

# 5. First run now, so there's something to look at.
Write-Host "Running a first full test (about 30 seconds)..."
$first = @("$Repo\netmon\netmon.py", "--home-gateway", $HomeGateway)
if ($St) { $first += @("--speedtest", $St) }
& $Py @first
& $Py "$Repo\netmon\chart.py" --plan-down 1000 --plan-up 1000
Start-Process "$Repo\data\report.html"
Write-Host "Done. The chart is $Repo\data\report.html (it refreshes every 15 minutes; reload the page)."
