#!/usr/bin/env python3
"""Build a self-contained HTML chart from the netmon CSV.

    python3 netmon/chart.py                 # data/results.csv -> data/report.html
    python3 netmon/chart.py --csv x.csv --out y.html

The page has no external dependencies (works offline, open it straight from
disk or serve the folder). Pick 24 h / 7 d / 30 d / all, hover for values,
and toggle a table view.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "report_template.html"

NUMERIC = [
    "ping_ms", "jitter_ms", "packet_loss_pct", "gateway_ping_ms",
    "gateway_loss_pct", "download_mbps", "upload_mbps",
    "wifi_signal_pct", "wifi_rate_mbps",
]


def load_rows(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r.get("timestamp_utc"):
                continue
            out = {"t": r["timestamp_utc"]}
            for k in NUMERIC:
                v = (r.get(k) or "").strip()
                try:
                    out[k] = float(v) if v else None
                except ValueError:
                    out[k] = None
            out["error"] = r.get("error", "")
            out["conn"] = r.get("connection", "")
            out["band"] = r.get("wifi_band", "")
            out["bssid"] = r.get("wifi_bssid", "")
            rows.append(out)
    rows.sort(key=lambda r: r["t"])
    return rows


def main(argv=None) -> int:
    if sys.stdout is None or sys.stderr is None:  # pythonw.exe on Windows
        (ROOT / "data").mkdir(exist_ok=True)
        f = open(ROOT / "data" / "netmon.log", "a", encoding="utf-8")
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", type=Path, default=ROOT / "data" / "results.csv")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "report.html")
    ap.add_argument("--plan-down", type=float,
                    help="your plan's advertised download speed in Mbps "
                         "(draws a reference line)")
    ap.add_argument("--plan-up", type=float,
                    help="your plan's advertised upload speed in Mbps")
    args = ap.parse_args(argv)

    if not args.csv.exists():
        print(f"No data yet: {args.csv} does not exist. Run netmon.py first.",
              file=sys.stderr)
        return 1

    rows = load_rows(args.csv)
    payload = {"rows": rows,
               "plan": {"down": args.plan_down, "up": args.plan_up}}
    html = TEMPLATE.read_text(encoding="utf-8").replace(
        "/*__DATA__*/null",
        json.dumps(payload, separators=(",", ":")).replace("</", "<\\/"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"Wrote {args.out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
