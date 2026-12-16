#!/bin/sh
# Schedules the monitor on a Mac with launchd (the Mac's built-in scheduler).
# Unlike cron, launchd runs a missed job once when the Mac wakes from sleep.
#
#   ./deploy/install-macos.sh            # install or update
#   ./deploy/install-macos.sh uninstall  # remove
#
# Keep the repo outside Desktop, Documents and Downloads (for example
# ~/Internet): macOS blocks background jobs from those folders unless you
# grant Full Disk Access.
set -eu
DIR=$(cd "$(dirname "$0")/.." && pwd)
PY=$(command -v python3)
AGENTS="$HOME/Library/LaunchAgents"
# Run this at home: it uses the current network's router as "home" and skips
# runs on any other network. Falls back to 192.168.86.1 (Nest WiFi default).
DETECTED=$(route -n get default 2>/dev/null | awk '/gateway:/ {print $2}')
HOME_GW="${NETMON_HOME_GATEWAY:-${DETECTED:-192.168.86.1}}"
mkdir -p "$AGENTS" "$DIR/data"

job() {  # label interval-seconds args...
  label=$1; interval=$2; shift 2
  plist="$AGENTS/$label.plist"
  launchctl bootout "gui/$(id -u)" "$plist" 2>/dev/null || true
  [ "${ACTION:-install}" = uninstall ] && { rm -f "$plist"; return; }
  args=""
  for a in "$@"; do args="$args<string>$a</string>"; done
  cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array><string>$PY</string>$args</array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>EnvironmentVariables</key><dict>
    <key>NETMON_HOME_GATEWAY</key><string>$HOME_GW</string>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartInterval</key><integer>$interval</integer>
  <key>StandardOutPath</key><string>$DIR/data/netmon.log</string>
  <key>StandardErrorPath</key><string>$DIR/data/netmon.log</string>
</dict></plist>
PLIST
  launchctl bootstrap "gui/$(id -u)" "$plist"
}

ACTION=${1:-install}
job local.netmon.ping  300  netmon/netmon.py --latency-only --quiet
job local.netmon.speed 3600 netmon/netmon.py --quiet
job local.netmon.chart 900  netmon/chart.py --plan-down 1000 --plan-up 1000

if [ "$ACTION" = uninstall ]; then echo "Removed."; else
  echo "Installed. Logging only on the network whose router is $HOME_GW."
  echo "Chart: $DIR/data/report.html"
fi
