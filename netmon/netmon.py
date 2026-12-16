#!/usr/bin/env python3
"""Home internet monitor: log ping, jitter, packet loss and (optionally)
download/upload speed to a CSV file.

Run it on a schedule (cron or a systemd timer), for example:
    every 5 minutes:  netmon.py --latency-only     (cheap, no data use)
    every hour:       netmon.py                    (adds a speed test)

No third-party Python packages are needed. A speed test needs one of:
  * Ookla's official `speedtest` CLI (preferred; also reports packet loss)
  * `speedtest-cli` (pip install speedtest-cli)
If neither is installed the row is still written, with the speed columns empty
and a note in the `error` column.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "data" / "results.csv"

# GUESS: 1.1.1.1 (Cloudflare) is a stable, fast-to-answer internet target.
# Change with --target if your ISP filters ICMP to it.
DEFAULT_TARGET = "1.1.1.1"
DEFAULT_PING_COUNT = 20

COLUMNS = [
    "timestamp_utc",      # ISO 8601, UTC
    "kind",               # "latency" (ping only) or "full" (ping + speed test)
    "ping_target",
    "ping_ms",            # average round trip to ping_target
    "jitter_ms",          # mean difference between consecutive pings
    "packet_loss_pct",    # to ping_target
    "connection",         # "wifi" or "wired" (best effort; blank if unknown)
    "wifi_signal_pct",    # Windows only for now: Wi-Fi signal strength
    "wifi_rate_mbps",     # Wi-Fi link rate (receive), a ceiling on speed
    "wifi_band",          # e.g. "5 GHz"
    "wifi_channel",
    "wifi_bssid",         # which Nest unit / radio the laptop joined
    "gateway",            # your router's IP (auto-detected)
    "gateway_ping_ms",    # if this is high too, the problem is inside the house
    "gateway_loss_pct",
    "download_mbps",
    "upload_mbps",
    "speedtest_ping_ms",
    "speedtest_loss_pct", # only the Ookla CLI reports this
    "speedtest_server",
    "isp",
    "speedtest_tool",
    "error",
]

IS_WINDOWS = platform.system() == "Windows"
# On Windows, stop each ping/netsh/speedtest call from flashing a console
# window when the scheduler runs us with pythonw.exe.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0


def _run(cmd, **kw):
    if _NO_WINDOW:
        kw.setdefault("creationflags", _NO_WINDOW)
    return subprocess.run(cmd, **kw)


# "time" plus common Windows translations (German, French, Spanish, ...).
TIME_RE = re.compile(r"(?:time|zeit|temps|tiempo|tempo|tijd|tid)[=<]\s*([\d.,]+)\s*ms",
                     re.IGNORECASE)


# --------------------------------------------------------------------------
# Ping
# --------------------------------------------------------------------------
def parse_ping_output(output: str, sent: int) -> dict:
    """Turn raw `ping` output into avg/jitter/loss.

    Works on Linux, macOS and Windows output by reading each reply's
    `time=12.3 ms` (or `time<1ms`), so it doesn't depend on summary formats.
    """
    times = [float(t.replace(",", ".")) for t in TIME_RE.findall(output)]
    received = len(times)
    loss = 100.0 * (sent - received) / sent if sent else None
    if received == 0:
        return {"avg": None, "jitter": None, "loss": loss}
    jitter = (
        statistics.mean(abs(b - a) for a, b in zip(times, times[1:]))
        if received > 1 else 0.0
    )
    return {"avg": statistics.mean(times), "jitter": jitter, "loss": loss}


def ping(host: str, count: int) -> dict:
    if IS_WINDOWS:
        cmd = ["ping", "-n", str(count), "-w", "1000", host]
    else:
        # -i 0.5 keeps 20 pings to ~10 s; non-root users may not go below 0.2.
        cmd = ["ping", "-c", str(count), "-i", "0.5", "-W", "1", host]
    try:
        proc = _run(cmd, capture_output=True, text=True,
                              timeout=count * 2 + 10)
    except FileNotFoundError:
        raise RuntimeError("`ping` command not found")
    except subprocess.TimeoutExpired:
        return {"avg": None, "jitter": None, "loss": 100.0}
    return parse_ping_output(proc.stdout, count)


def detect_gateway() -> str | None:
    """Best-effort default-gateway lookup (Linux, macOS, Windows)."""
    try:
        if shutil.which("ip"):
            out = _run(["ip", "route", "show", "default"],
                                 capture_output=True, text=True).stdout
            m = re.search(r"default via (\S+)", out)
            if m:
                return m.group(1)
        if platform.system() == "Darwin":
            out = _run(["route", "-n", "get", "default"],
                                 capture_output=True, text=True).stdout
            m = re.search(r"gateway:\s*(\S+)", out)
            if m:
                return m.group(1)
        if IS_WINDOWS:
            out = _run(["route", "print", "0.0.0.0"],
                                 capture_output=True, text=True).stdout
            m = re.search(r"0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", out)
            if m:
                return m.group(1)
    except OSError:
        pass
    return None


def default_interface() -> str | None:
    try:
        if shutil.which("ip"):
            out = _run(["ip", "route", "show", "default"],
                                 capture_output=True, text=True).stdout
            m = re.search(r"\bdev (\S+)", out)
            return m.group(1) if m else None
        if platform.system() == "Darwin":
            out = _run(["route", "-n", "get", "default"],
                                 capture_output=True, text=True).stdout
            m = re.search(r"interface:\s*(\S+)", out)
            return m.group(1) if m else None
    except OSError:
        pass
    return None


def parse_netsh_wlan(out: str) -> dict:
    """Pull link details out of `netsh wlan show interfaces` (English)."""
    def field(pattern):
        m = re.search(r"^\s*" + pattern + r"\s*:\s*(.+?)\s*$", out, re.I | re.M)
        return m.group(1) if m else None

    if not re.search(r"^\s*State\s*:\s*connected", out, re.I | re.M):
        return {}
    info = {"connection": "wifi"}
    sig = field("Signal")
    if sig and sig.rstrip("%").isdigit():
        info["wifi_signal_pct"] = int(sig.rstrip("%"))
    rate = field(r"Receive rate \(Mbps\)")
    if rate:
        try:
            info["wifi_rate_mbps"] = float(rate)
        except ValueError:
            pass
    info["wifi_band"] = field("Band")
    info["wifi_channel"] = field("Channel")
    info["wifi_bssid"] = field(r"(?:AP )?BSSID")
    return {k: v for k, v in info.items() if v is not None}


def detect_wifi_details() -> dict:
    """Wi-Fi link details on Windows; {} elsewhere or when not on Wi-Fi."""
    if not IS_WINDOWS:
        return {}
    try:
        out = _run(["netsh", "wlan", "show", "interfaces"],
                   capture_output=True, text=True).stdout
    except OSError:
        return {}
    return parse_netsh_wlan(out)


def detect_connection() -> str:
    """Return "wifi" or "wired" for the link the default route uses, or ""."""
    try:
        if IS_WINDOWS:
            out = _run(["netsh", "wlan", "show", "interfaces"],
                                 capture_output=True, text=True).stdout
            # GUESS: a connected Wi-Fi adapter means traffic goes over Wi-Fi.
            # Wrong if Ethernet is also plugged in (Windows then prefers it).
            if re.search(r"^\s*State\s*:\s*connected", out, re.I | re.M):
                return "wifi"
            return "wired"
        iface = default_interface()
        if not iface:
            return ""
        if platform.system() == "Darwin":
            out = _run(["networksetup", "-listallhardwareports"],
                                 capture_output=True, text=True).stdout
            m = re.search(r"Hardware Port: (.+)\nDevice: " + re.escape(iface)
                          + r"\b", out)
            if m:
                return "wifi" if "Wi-Fi" in m.group(1) or "AirPort" in m.group(1) else "wired"
            return ""
        return "wifi" if Path(f"/sys/class/net/{iface}/wireless").exists() else "wired"
    except OSError:
        return ""


# --------------------------------------------------------------------------
# Speed test
# --------------------------------------------------------------------------
def server_label(name, place) -> str:
    if name and place:
        return f"{name} ({place})"
    return name or place or ""


def parse_ookla_json(data: dict) -> dict:
    # Ookla reports bandwidth in bytes per second.
    return {
        "download_mbps": data["download"]["bandwidth"] * 8 / 1e6,
        "upload_mbps": data["upload"]["bandwidth"] * 8 / 1e6,
        "speedtest_ping_ms": data.get("ping", {}).get("latency"),
        "speedtest_loss_pct": data.get("packetLoss"),
        "speedtest_server": server_label(data.get("server", {}).get("name"),
                                         data.get("server", {}).get("location")),
        "isp": data.get("isp", ""),
        "speedtest_tool": "ookla",
    }


def parse_speedtest_cli_json(data: dict) -> dict:
    # speedtest-cli reports bits per second.
    server = data.get("server", {})
    return {
        "download_mbps": data["download"] / 1e6,
        "upload_mbps": data["upload"] / 1e6,
        "speedtest_ping_ms": data.get("ping"),
        "speedtest_loss_pct": None,
        "speedtest_server": server_label(server.get("sponsor"),
                                         server.get("name")),
        "isp": data.get("client", {}).get("isp", ""),
        "speedtest_tool": "speedtest-cli",
    }


def is_ookla_cli(path: str) -> bool:
    """Both tools can be installed as `speedtest`; tell them apart."""
    try:
        out = _run([path, "--version"], capture_output=True,
                             text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "Ookla" in out and "speedtest-cli" not in out.lower()


def speed_test(server_id: str | None = None, binary: str | None = None) -> dict:
    ookla = binary or shutil.which("speedtest")
    if ookla and is_ookla_cli(ookla):
        cmd = [ookla, "--format=json", "--accept-license", "--accept-gdpr"]
        if server_id:
            cmd += ["--server-id", server_id]
        proc = _run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError("ookla speedtest failed: "
                               + (proc.stderr or proc.stdout).strip()[:200])
        return parse_ookla_json(json.loads(proc.stdout))

    cli = shutil.which("speedtest-cli") or (ookla if ookla else None)
    if cli:
        cmd = [cli, "--json", "--secure"]
        if server_id:
            cmd += ["--server", server_id]
        proc = _run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError("speedtest-cli failed: "
                               + (proc.stderr or proc.stdout).strip()[:200])
        return parse_speedtest_cli_json(json.loads(proc.stdout))

    raise RuntimeError("no speed test tool installed (see README)")


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------
def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.2f}"
    return v


def upgrade_columns(path: Path) -> None:
    """If an older version wrote the CSV with different columns, rewrite it
    with the current ones so new rows line up (old values are kept)."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with open(path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f), [])
    if header == COLUMNS:
        return
    with open(path, newline="", encoding="utf-8") as f:
        old = list(csv.DictReader(f))
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(old)
    os.replace(tmp, path)


def append_row(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    upgrade_columns(path)
    new_file = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        try:  # avoid interleaved writes if two runs overlap (Linux/macOS)
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        except ImportError:
            pass
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if new_file:
            w.writeheader()
        w.writerow({k: fmt(row.get(k)) for k in COLUMNS})


def run(args) -> dict | None:
    row: dict = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc)
                           .replace(microsecond=0).isoformat(),
        "kind": "latency" if args.latency_only else "full",
        "ping_target": args.target,
    }
    errors = []

    detected_gw = detect_gateway()
    if args.home_gateway and detected_gw != args.home_gateway:
        # Laptop is on another network (or offline): don't mix that in.
        return None
    row["connection"] = detect_connection()
    if row["connection"] == "wifi":
        row.update(detect_wifi_details())

    try:
        p = ping(args.target, args.count)
        row.update(ping_ms=p["avg"], jitter_ms=p["jitter"],
                   packet_loss_pct=p["loss"])
    except RuntimeError as e:
        errors.append(str(e))

    gw = args.gateway or (None if args.no_gateway else detected_gw)
    if gw:
        row["gateway"] = gw
        try:
            g = ping(gw, args.count)
            row.update(gateway_ping_ms=g["avg"], gateway_loss_pct=g["loss"])
        except RuntimeError as e:
            errors.append(str(e))

    if not args.latency_only:
        try:
            row.update(speed_test(args.server_id, args.speedtest))
        except Exception as e:  # keep logging even if the speed test breaks
            errors.append(str(e))

    row["error"] = "; ".join(errors)
    return row


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", type=Path,
                    default=Path(os.environ.get("NETMON_CSV", DEFAULT_CSV)),
                    help=f"CSV file to append to (default {DEFAULT_CSV})")
    ap.add_argument("--latency-only", action="store_true",
                    help="skip the speed test (ping and packet loss only)")
    ap.add_argument("--target", default=os.environ.get("NETMON_TARGET",
                                                       DEFAULT_TARGET),
                    help=f"host to ping (default {DEFAULT_TARGET})")
    ap.add_argument("--count", type=int, default=DEFAULT_PING_COUNT,
                    help=f"pings per run (default {DEFAULT_PING_COUNT})")
    ap.add_argument("--gateway", help="router IP (default: auto-detect)")
    ap.add_argument("--no-gateway", action="store_true",
                    help="don't ping the router")
    ap.add_argument("--home-gateway",
                    default=os.environ.get("NETMON_HOME_GATEWAY"),
                    help="only log when the router has this IP, so a laptop "
                         "doesn't record other networks (e.g. 192.168.86.1)")
    ap.add_argument("--server-id",
                    help="pin a speed test server id for comparable results")
    ap.add_argument("--speedtest", default=os.environ.get("NETMON_SPEEDTEST"),
                    help="full path to the speedtest program, if it isn't "
                         "on PATH")
    ap.add_argument("--quiet", action="store_true", help="don't print the row")
    return ap


def redirect_if_windowless(log: Path) -> None:
    """pythonw.exe (used by the Windows scheduler) has no stdout/stderr."""
    if sys.stdout is None or sys.stderr is None:
        log.parent.mkdir(parents=True, exist_ok=True)
        f = open(log, "a", encoding="utf-8")
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


def main(argv=None) -> int:
    redirect_if_windowless(ROOT / "data" / "netmon.log")
    args = build_parser().parse_args(argv)

    row = run(args)
    if row is None:
        if not args.quiet:
            print("Not on the home network; skipped.")
        return 0
    append_row(args.csv, row)
    if not args.quiet:
        print(json.dumps({k: row.get(k) for k in COLUMNS if row.get(k) not in (None, "")},
                         default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
