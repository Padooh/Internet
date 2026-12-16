#!/bin/sh
# Adds the netmon schedule to the current user's crontab (Linux / Raspberry Pi
# / macOS). Safe to run twice: it replaces its own lines, nothing else.
set -eu
DIR=$(cd "$(dirname "$0")/.." && pwd)
PY=$(command -v python3)
# On a laptop, set NETMON_HOME_GATEWAY=<router IP> before running this so
# runs on other networks are skipped.
GW=""
[ -n "${NETMON_HOME_GATEWAY:-}" ] && GW=" --home-gateway $NETMON_HOME_GATEWAY"
mkdir -p "$DIR/data"
TMP=$(mktemp)
crontab -l 2>/dev/null | grep -v '# netmon$' > "$TMP" || true
cat >> "$TMP" <<CRON
*/5 * * * *  cd "$DIR" && "$PY" netmon/netmon.py --latency-only --quiet$GW >> data/netmon.log 2>&1 # netmon
2 * * * *    cd "$DIR" && "$PY" netmon/netmon.py --quiet$GW >> data/netmon.log 2>&1 # netmon
*/15 * * * * cd "$DIR" && "$PY" netmon/chart.py --plan-down 1000 --plan-up 1000 >> data/netmon.log 2>&1 # netmon
CRON
crontab "$TMP"
rm -f "$TMP"
echo "Installed. Current netmon entries:"
crontab -l | grep '# netmon$'
