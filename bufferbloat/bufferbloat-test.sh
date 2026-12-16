#!/usr/bin/env bash
# bufferbloat-test.sh - measure how much your latency rises when the line is busy.
#
# It pings a server while the connection is idle, then while it is busy
# downloading, then while it is busy uploading, and compares the numbers.
# A big jump under load means bufferbloat, which SQM / Smart Queue fixes.
#
# Works on macOS and Linux (needs bash, ping, curl, awk). On Windows use
# WSL, or the browser test at https://www.waveform.com/tools/bufferbloat
#
# Usage:  ./bufferbloat-test.sh [seconds_per_phase]     (default 15)
#
# Settings you can override with environment variables:
#   PING_HOST  host to ping              (default 1.1.1.1)
#   STREAMS    parallel transfers         (default 4; raise to 8 on gigabit)
#   DOWN_URL   download URL               (default Cloudflare speed test)
#   UP_URL     upload URL                 (default Cloudflare speed test)
#   UP_BYTES   bytes per upload request   (default 25000000)
#
# Tip: run it on a wired computer first, with other heavy users paused.

set -u

DURATION="${1:-15}"
PING_HOST="${PING_HOST:-1.1.1.1}"
STREAMS="${STREAMS:-4}"
DOWN_URL="${DOWN_URL:-https://speed.cloudflare.com/__down?bytes=100000000}"
UP_URL="${UP_URL:-https://speed.cloudflare.com/__up}"
UP_BYTES="${UP_BYTES:-25000000}"
INTERVAL=0.2   # seconds between pings; 0.2 is the lowest most systems allow without root

case "$DURATION" in ''|*[!0-9]*) echo "seconds_per_phase must be a whole number" >&2; exit 2;; esac
for tool in ping curl awk sort; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing required tool: $tool" >&2; exit 2; }
done

WORK="$(mktemp -d "${TMPDIR:-/tmp}/bufferbloat.XXXXXX")"
LOAD_PIDS=()
UA="bufferbloat-test-$$"   # tags our curl processes so we can stop them
stop_load() {
  touch "$WORK/stop"
  for p in "${LOAD_PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done
  pkill -f "$UA" 2>/dev/null
  wait 2>/dev/null
  rm -f "$WORK/stop"
}
cleanup() {
  stop_load
  rm -rf "$WORK"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

COUNT=$(awk -v d="$DURATION" -v i="$INTERVAL" 'BEGIN { printf "%d", d / i }')

# ping_phase NAME -> writes one RTT (ms) per line to $WORK/NAME.rtt
ping_phase() {
  ping -i "$INTERVAL" -c "$COUNT" "$PING_HOST" 2>/dev/null \
    | awk -F'time[=<]' 'NF > 1 { split($2, a, " "); print a[1] }' > "$WORK/$1.rtt"
}

# load_worker KIND OUTFILE: repeat transfers until killed, logging bytes moved.
load_worker() {
  local kind="$1" out="$2" n
  while [ ! -f "$WORK/stop" ]; do
    if [ "$kind" = down ]; then
      n=$(curl -s -A "$UA" -o /dev/null --max-time "$DURATION" -w '%{size_download}' "$DOWN_URL" 2>/dev/null)
    else
      n=$(head -c "$UP_BYTES" /dev/zero | curl -s -A "$UA" -o /dev/null --max-time "$DURATION" \
            -X POST -H 'Content-Type: application/octet-stream' --data-binary @- \
            -w '%{size_upload}' "$UP_URL" 2>/dev/null)
    fi
    echo "${n:-0}" >> "$out"
    [ "${n:-0}" = 0 ] && sleep 1   # avoid hammering a server that refuses us
  done
}

# run_loaded KIND: start STREAMS workers, ping while they run, then stop them.
run_loaded() {
  local kind="$1" i start end
  LOAD_PIDS=()
  start=$(date +%s)
  for i in $(seq 1 "$STREAMS"); do
    load_worker "$kind" "$WORK/$kind.bytes.$i" &
    LOAD_PIDS+=("$!")
  done
  sleep 2   # let the transfers ramp up before we start measuring
  ping_phase "$kind"
  stop_load
  end=$(date +%s)
  LOAD_PIDS=()
  echo $(( end - start )) > "$WORK/$kind.secs"
}

# stats FILE -> "samples median p90 mean" (ms)
stats() {
  sort -n "$1" | awk '
    { v[NR] = $1; s += $1 }
    END {
      if (NR == 0) { print "0 - - -"; exit }
      m  = (NR % 2) ? v[(NR + 1) / 2] : (v[NR / 2] + v[NR / 2 + 1]) / 2
      p9 = v[int(NR * 0.9 + 0.999)]
      printf "%d %.1f %.1f %.1f\n", NR, m, p9, s / NR
    }'
}

# throughput KIND -> Mbit/s, approximate (includes ramp-up time, so a bit low)
throughput() {
  local secs; secs=$(cat "$WORK/$1.secs" 2>/dev/null || echo 1)
  cat "$WORK/$1".bytes.* 2>/dev/null | awk -v t="$secs" '{ b += $1 } END { if (t < 1) t = 1; printf "%.0f", b * 8 / t / 1e6 }'
}

# grade on how much the median latency rises. Thresholds follow the scale
# the Waveform bufferbloat test uses (A+ <5 ms ... F >=400 ms). GUESS: their
# exact cut-offs may differ slightly from these.
grade() {
  awk -v d="$1" 'BEGIN {
    if (d < 5) g = "A+"; else if (d < 30) g = "A"; else if (d < 60) g = "B";
    else if (d < 200) g = "C"; else if (d < 400) g = "D"; else g = "F";
    print g }'
}

echo "Bufferbloat test: ${DURATION}s per phase, pinging $PING_HOST, $STREAMS parallel streams"
echo
echo "1/3  Idle latency..."
ping_phase idle
read -r IDLE_N IDLE_MED IDLE_P90 IDLE_MEAN <<< "$(stats "$WORK/idle.rtt")"
if [ "$IDLE_N" = 0 ]; then
  echo "No ping replies from $PING_HOST. Try PING_HOST=8.8.8.8 or check your connection." >&2
  exit 1
fi
echo "2/3  Latency while downloading..."
run_loaded down
echo "3/3  Latency while uploading..."
run_loaded up

read -r DN_N DN_MED DN_P90 DN_MEAN <<< "$(stats "$WORK/down.rtt")"
read -r UP_N UP_MED UP_P90 UP_MEAN <<< "$(stats "$WORK/up.rtt")"
DN_MBPS=$(throughput down)
UP_MBPS=$(throughput up)

delta() { awk -v a="$1" -v b="$2" 'BEGIN { if (a == "-") print "-"; else printf "%.1f", a - b }'; }
DN_DELTA=$(delta "$DN_MED" "$IDLE_MED")
UP_DELTA=$(delta "$UP_MED" "$IDLE_MED")

echo
printf '%-12s %8s %10s %10s %12s %10s\n' "Phase" "Pings" "Median ms" "90th% ms" "Rise (med)" "Mbit/s~"
printf '%-12s %8s %10s %10s %12s %10s\n' "Idle"        "$IDLE_N" "$IDLE_MED" "$IDLE_P90" "-"           "-"
printf '%-12s %8s %10s %10s %12s %10s\n' "Downloading" "$DN_N"   "$DN_MED"   "$DN_P90"   "+$DN_DELTA"  "$DN_MBPS"
printf '%-12s %8s %10s %10s %12s %10s\n' "Uploading"   "$UP_N"   "$UP_MED"   "$UP_P90"   "+$UP_DELTA"  "$UP_MBPS"
echo

for kind in down up; do
  if [ "$kind" = down ]; then mbps=$DN_MBPS; var=DOWN_URL; else mbps=$UP_MBPS; var=UP_URL; fi
  if [ "$mbps" = 0 ]; then
    echo "Warning: the ${kind}load moved no data, so that phase is not a real test."
    echo "         The test server may have refused it. Use the browser test at"
    echo "         https://www.waveform.com/tools/bufferbloat instead, or set $var."
  fi
done

if [ "$DN_DELTA" != "-" ] && [ "$UP_DELTA" != "-" ]; then
  echo "Grade (download): $(grade "$DN_DELTA")    Grade (upload): $(grade "$UP_DELTA")"
  WORST=$(awk -v a="$DN_DELTA" -v b="$UP_DELTA" 'BEGIN { print (a > b ? a : b) }')
  if awk -v w="$WORST" 'BEGIN { exit !(w >= 30) }'; then
    echo "Latency rises a lot under load: you likely have bufferbloat."
    echo "See README.md in this folder for how to turn on SQM / Smart Queue."
    echo "Starting shaper rates: download ~$(awk -v m="$DN_MBPS" 'BEGIN{printf "%.0f", m*0.9}') Mbit/s, upload ~$(awk -v m="$UP_MBPS" 'BEGIN{printf "%.0f", m*0.9}') Mbit/s"
    echo "(90% of what this test measured; use your plan's speeds if they are higher and reliable.)"
  else
    echo "Latency stays reasonable under load. Bufferbloat is not your main problem."
  fi
fi
