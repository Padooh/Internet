#!/bin/sh
# Adds the netmon schedule to the current user's crontab (Linux / Raspberry Pi
# / macOS). Safe to run twice: it replaces its own lines, nothing else.
set -eu
DIR=$(cd "$(dirname "$0")/.." && pwd)
PY=$(command -v python3)
mkdir -p "$DIR/data"
TMP=$(mktemp)
crontab -l 2>/dev/null | grep -v '# netmon$' > "$TMP" || true
cat >> "$TMP" <<CRON
*/5 * * * *  cd "$DIR" && "$PY" netmon/netmon.py --latency-only --quiet >> data/netmon.log 2>&1 # netmon
2 * * * *    cd "$DIR" && "$PY" netmon/netmon.py --quiet >> data/netmon.log 2>&1 # netmon
*/15 * * * * cd "$DIR" && "$PY" netmon/chart.py --plan-down 1000 --plan-up 1000 >> data/netmon.log 2>&1 # netmon
CRON
crontab "$TMP"
rm -f "$TMP"
echo "Installed. Current netmon entries:"
crontab -l | grep '# netmon$'
