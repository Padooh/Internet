# Home internet monitor

A small script for a Raspberry Pi or any always-on computer that logs your
internet's **download, upload, ping, jitter and packet loss** to a CSV file,
and turns the log into a chart you can open in a browser.

It also pings your **router**, so you can tell a slow ISP apart from a slow
Wi-Fi or home network: if both lines rise together, the problem is inside the
house.

## What you get

| File | What it does |
|---|---|
| `netmon/netmon.py` | Runs one measurement and appends a row to `data/results.csv` |
| `netmon/chart.py` | Builds `data/report.html` from the CSV (no internet or libraries needed to view it) |
| `deploy/install-cron.sh` | Schedules both on Linux / Raspberry Pi / macOS |
| `deploy/install-macos.sh` | Same for a Mac, using launchd (catches up after sleep) |
| `deploy/install-windows.ps1` | Same for Windows: Task Scheduler, catches up after sleep, no pop-up windows |

Only Python 3.8+ and the system `ping` command are required. No pip packages.

## Setup on a Raspberry Pi

1. **Plug the Pi into the Nest router with a cable if you can.** A Pi on
   Wi-Fi measures the Pi's Wi-Fi as much as your internet. (Either is useful,
   but know which one you're measuring.)

   **Which Pi:** the plan is 1 Gbps fiber, so use a **Raspberry Pi 4 or 5**
   (gigabit Ethernet). A Pi 3B+ tops out around 300 Mbps and would make the
   line look slower than it is. The same goes for an older PC with a
   100 Mbps port or a USB 2 Ethernet adapter.
2. Clone the repo:
   ```sh
   git clone https://github.com/Padooh/Internet.git ~/Internet
   cd ~/Internet
   ```
3. Install a speed test tool. Ookla's official CLI is preferred (it's the
   same engine as speedtest.net and also reports packet loss). Follow the
   Linux steps at <https://www.speedtest.net/apps/cli>, which on Raspberry Pi
   OS are typically:
   ```sh
   sudo apt-get install curl
   curl -s https://packagecloud.io/install/repositories/ookla/speedtest-cli/script.deb.sh | sudo bash
   sudo apt-get install speedtest
   ```
   Fallback: `sudo apt install speedtest-cli` (the older community tool).
   The script picks whichever is installed. Prefer Ookla on a gigabit line:
   the community tool often under-reports speeds above a few hundred Mbps.
4. Try one run by hand:
   ```sh
   python3 netmon/netmon.py
   python3 netmon/chart.py
   ```
5. Turn on the schedule:
   ```sh
   ./deploy/install-cron.sh
   ```
   Default: ping and packet loss every 5 minutes, a full speed test every hour,
   chart rebuilt every 15 minutes with the Sonic 1 Gbps plan (1000 down,
   1000 up) drawn as reference lines. Edit the lines with `crontab -e` to
   change it.

To view the chart, copy `data/report.html` to your laptop, or serve it from
the Pi and open `http://<pi-address>:8000/report.html` on any device at home:
```sh
cd ~/Internet/data && python3 -m http.server 8000
```

## Running it on a laptop instead

A laptop that isn't always on works fine; you'll just have gaps while it's
asleep or away. Three things to know:

* **It measures Wi-Fi as well as Sonic.** On Wi-Fi, a slow result may be the
  laptop's distance from the Nest rather than the line. Each row records
  whether the laptop was on Wi-Fi or wired, and the router ping line still
  separates "inside the house" from "Sonic". Plugging into the Nest now and
  then gives a clean baseline.
* **It only logs at home.** Run the installer while you're at home: it notes
  your router's address and passes it as `--home-gateway`, so runs at a café
  or office are skipped instead of mixed in. (If it can't detect one it falls
  back to 192.168.86.1, Nest WiFi's default.)
* **Use the installer for your system**, because both catch up on a missed
  run after the laptop wakes up:
  * Mac: `./deploy/install-macos.sh`. Clone the repo to your home folder
    (for example `~/Internet`), not Desktop or Documents, which macOS blocks
    for background jobs.
  * Windows: see [Windows setup](#windows-setup) below.

The hourly speed test briefly uses the full connection (around 15–30 s), so
a video call at that moment may stutter, and a ping run that overlaps it will
show higher latency.

## Windows setup

1. **Python.** If you don't have it, open PowerShell and run
   `winget install -e --id Python.Python.3.13`, then open a new PowerShell
   window.
2. **Get the code.** On the GitHub repo page, choose **Code → Download ZIP**
   and unzip it somewhere permanent, for example `C:\Users\<you>\Internet`
   (or `git clone` it there).
3. **Install, at home.** In PowerShell:
   ```powershell
   cd $HOME\Internet
   powershell -ExecutionPolicy Bypass -File .\deploy\install-windows.ps1
   ```
   It finds Python, installs Ookla's Speedtest CLI with winget if needed,
   notes your home router, creates three scheduled tasks (they run hidden, no
   pop-up windows), runs a first test and opens the chart.
4. **Later:** open `data\report.html` to see the chart. To remove it all:
   `powershell -ExecutionPolicy Bypass -File .\deploy\install-windows.ps1 -Uninstall`

## Options

```
netmon.py [--latency-only] [--target 1.1.1.1] [--count 20]
          [--gateway 192.168.1.1 | --no-gateway] [--home-gateway IP]
          [--server-id ID] [--csv PATH]
chart.py  [--csv PATH] [--out PATH] [--plan-down 500] [--plan-up 50]
```

* `--plan-down` / `--plan-up` draw your plan's advertised speeds on the chart.
* `--server-id` pins the speed test to one server so results are comparable
  over time (`speedtest -L` lists nearby servers).

## The CSV

One row per run. `kind` is `latency` (ping only) or `full` (ping plus speed
test); speed columns are blank on latency rows. Times are UTC. Failed
measurements leave the value blank and explain why in `error`, so outages
show up in the log instead of silently missing.

`data/` is git-ignored: measurements stay on the device.

## Guesses to revisit

These defaults are guesses until we know more about your setup:

* **Ping target `1.1.1.1`.** Any reliable host works; some people also add
  their ISP's DNS server.
* **Hourly speed tests.** On gigabit each test moves roughly 1–2 GB, so
  about 25–50 GB a day. Sonic advertises no data cap, so this should be fine;
  drop to every 3 hours if you'd rather keep it light.
* **Plan speed 1000/1000 Mbps** (from the network inventory; upload is
  marked as a guess there). Change `--plan-down` / `--plan-up` in the cron
  line if it's different.
* **20 pings per run.** Enough to see loss of about 5% and up in one run;
  rare loss shows up in the averages over a day.

## Tests

```sh
python3 -m unittest discover -s tests
```
