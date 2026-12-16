#!/usr/bin/env python3
"""Wi-Fi survey: scan nearby networks and recommend channel, band, placement
and mesh backhaul changes.

Standard library only. Works on Windows (netsh), macOS (system_profiler) and
Linux (nmcli). Run `python3 wifi_survey.py --help` for usage.

Anything marked "(guess)" in the output is a rule of thumb, not a measurement.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class AP:
    ssid: str
    bssid: str  # may be "" when the OS hides it (newer macOS)
    channel: int
    band: str  # "2.4", "5" or "6"
    signal_dbm: int
    security: str = ""
    width_mhz: int | None = None  # only some platforms report this
    connected: bool = False


@dataclass
class Scan:
    platform: str
    taken_at: str
    room: str | None
    aps: list[AP] = field(default_factory=list)
    connected_ssid: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Scan":
        aps = [AP(**a) for a in d.get("aps", [])]
        return cls(
            platform=d.get("platform", "?"),
            taken_at=d.get("taken_at", ""),
            room=d.get("room"),
            aps=aps,
            connected_ssid=d.get("connected_ssid"),
            notes=d.get("notes", []),
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

DFS_5GHZ = set(range(52, 65, 4)) | set(range(100, 145, 4))
# 80 MHz blocks in the 5 GHz band (US-style plan; other regions differ).
BLOCKS_80 = [
    (36, 40, 44, 48),
    (52, 56, 60, 64),
    (100, 104, 108, 112),
    (116, 120, 124, 128),
    (132, 136, 140, 144),
    (149, 153, 157, 161),
]


def percent_to_dbm(pct: int) -> int:
    """Windows and NetworkManager report signal as a percent.

    Windows maps roughly -100 dBm -> 0% and -50 dBm -> 100% linearly, so
    dBm ~= pct/2 - 100. NetworkManager is close enough to use the same
    formula. (guess: both are approximations)
    """
    pct = max(0, min(100, pct))
    return round(pct / 2 - 100)


def freq_to_channel(mhz: int) -> tuple[int, str]:
    if 2400 <= mhz < 2500:
        return (14 if mhz == 2484 else (mhz - 2407) // 5), "2.4"
    if 5000 <= mhz < 5925:
        return (mhz - 5000) // 5, "5"
    if 5925 <= mhz <= 7125:
        return (mhz - 5950) // 5, "6"
    return 0, "?"


def band_from_channel(ch: int) -> str:
    # Ambiguous for 6 GHz (channels overlap numerically with 2.4/5);
    # callers that know the band should pass it instead.
    if 1 <= ch <= 14:
        return "2.4"
    return "5"


def run(cmd: list[str], timeout: int = 30) -> str:
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                         errors="replace")
    if out.returncode != 0 and not out.stdout:
        raise RuntimeError(f"{' '.join(cmd)} failed: {out.stderr.strip()}")
    return out.stdout


# ---------------------------------------------------------------------------
# Parsers (each takes raw command output so they can be tested offline)
# ---------------------------------------------------------------------------


def parse_netsh_networks(text: str) -> list[AP]:
    """Parse `netsh wlan show networks mode=bssid` (English Windows).

    guess: non-English Windows translates the field names; this parser only
    knows English labels.
    """
    aps: list[AP] = []
    ssid = ""
    security = ""
    cur: dict | None = None

    def flush():
        if cur and cur.get("channel"):
            ch = cur["channel"]
            band = cur.get("band") or band_from_channel(ch)
            aps.append(AP(ssid=ssid, bssid=cur.get("bssid", ""), channel=ch,
                          band=band, signal_dbm=cur.get("dbm", -100),
                          security=security))

    for raw in text.splitlines():
        line = raw.strip()
        if not line or ":" not in line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if re.match(r"^SSID \d+$", key):
            flush()
            cur = None
            ssid, security = val, ""
        elif key == "Authentication":
            security = val
        elif re.match(r"^BSSID \d+$", key):
            flush()
            cur = {"bssid": val.lower()}
        elif cur is not None and key == "Signal":
            cur["dbm"] = percent_to_dbm(int(val.rstrip("%")))
        elif cur is not None and key == "Band":
            m = re.match(r"([\d.]+)", val)
            if m:
                cur["band"] = {"2.4": "2.4", "5": "5", "6": "6"}.get(m.group(1), m.group(1))
        elif cur is not None and key == "Channel":
            m = re.match(r"(\d+)", val)
            if m:
                cur["channel"] = int(m.group(1))
    flush()
    return aps


def parse_netsh_interface(text: str) -> tuple[str | None, str | None]:
    """Return (connected SSID, connected BSSID) from `netsh wlan show interfaces`."""
    ssid = bssid = None
    for raw in text.splitlines():
        key, _, val = raw.strip().partition(":")
        key, val = key.strip(), val.strip()
        if key == "SSID":
            ssid = val
        elif key in ("BSSID", "AP BSSID"):
            bssid = val.lower()
    return ssid, bssid


def _split_nmcli(line: str) -> list[str]:
    """Split nmcli terse output on unescaped colons."""
    parts, buf, esc = [], [], False
    for ch in line:
        if esc:
            buf.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


NMCLI_FIELDS = "IN-USE,SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY"


def parse_nmcli(text: str) -> list[AP]:
    """Parse `nmcli -t -f IN-USE,SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY dev wifi list`."""
    aps = []
    for line in text.splitlines():
        if not line.strip():
            continue
        p = _split_nmcli(line)
        if len(p) < 7:
            continue
        in_use, ssid, bssid, chan, freq, signal, sec = p[:7]
        m = re.match(r"(\d+)", freq)
        if m:
            ch, band = freq_to_channel(int(m.group(1)))
        else:
            ch, band = int(chan), band_from_channel(int(chan))
        aps.append(AP(ssid=ssid, bssid=bssid.lower(), channel=ch, band=band,
                      signal_dbm=percent_to_dbm(int(signal or 0)),
                      security=sec, connected=in_use.strip() == "*"))
    return aps


def _parse_mac_channel(val) -> tuple[int, str, int | None]:
    """macOS channel strings look like '36 (5GHz, 80MHz)' or '6 (2GHz, 20MHz)'.

    guess: the exact format has changed between macOS versions; older ones
    give a bare number.
    """
    s = str(val)
    m = re.match(r"\s*(\d+)", s)
    ch = int(m.group(1)) if m else 0
    band = band_from_channel(ch)
    if "6GHz" in s or "6 GHz" in s:
        band = "6"
    elif "5GHz" in s or "5 GHz" in s:
        band = "5"
    elif "2GHz" in s or "2.4GHz" in s or "2.4 GHz" in s:
        band = "2.4"
    w = re.search(r"(\d+)\s*MHz", s)
    return ch, band, int(w.group(1)) if w else None


def _parse_mac_signal(val) -> int:
    m = re.search(r"(-\d+)\s*dBm", str(val))
    return int(m.group(1)) if m else -100


def parse_system_profiler(text: str) -> tuple[list[AP], str | None]:
    """Parse `system_profiler SPAirPortDataType -json` (macOS 13+)."""
    data = json.loads(text)
    aps: list[AP] = []
    connected = None
    for top in data.get("SPAirPortDataType", []):
        for iface in top.get("spairport_airport_interfaces", []):
            cur = iface.get("spairport_current_network_information")
            if cur:
                ch, band, w = _parse_mac_channel(cur.get("spairport_network_channel", ""))
                connected = cur.get("_name")
                aps.append(AP(ssid=connected or "", bssid="", channel=ch, band=band,
                              signal_dbm=_parse_mac_signal(cur.get("spairport_signal_noise", "")),
                              security=cur.get("spairport_security_mode", ""),
                              width_mhz=w, connected=True))
            for n in iface.get("spairport_airport_other_local_wireless_networks", []):
                ch, band, w = _parse_mac_channel(n.get("spairport_network_channel", ""))
                aps.append(AP(ssid=n.get("_name", ""), bssid="", channel=ch, band=band,
                              signal_dbm=_parse_mac_signal(n.get("spairport_signal_noise", "")),
                              security=n.get("spairport_security_mode", ""), width_mhz=w))
    return aps, connected


# ---------------------------------------------------------------------------
# Live scanning
# ---------------------------------------------------------------------------


def scan_live(room: str | None) -> Scan:
    system = platform.system()
    now = dt.datetime.now().isoformat(timespec="seconds")
    scan = Scan(platform=system, taken_at=now, room=room)

    if system == "Windows":
        aps = parse_netsh_networks(run(["netsh", "wlan", "show", "networks", "mode=bssid"]))
        ssid, bssid = parse_netsh_interface(run(["netsh", "wlan", "show", "interfaces"]))
        for ap in aps:
            ap.connected = bool(bssid) and ap.bssid == bssid
        scan.aps, scan.connected_ssid = aps, ssid
        scan.notes.append("Windows caches scan results; if the list looks short, "
                          "open the Wi-Fi menu in the taskbar and run again.")
        if not aps and "location" in run(["netsh", "wlan", "show", "networks"]).lower():
            scan.notes.append("Windows 11 needs Location turned on (Settings > Privacy "
                              "> Location) for scans to list networks.")
    elif system == "Darwin":
        aps, connected = parse_system_profiler(
            run(["system_profiler", "SPAirPortDataType", "-json"], timeout=60))
        scan.aps, scan.connected_ssid = aps, connected
        if any(not a.ssid or a.ssid.startswith("<redacted") for a in aps):
            scan.notes.append("macOS hid some network names. Give Terminal Location "
                              "access (System Settings > Privacy & Security > Location "
                              "Services) to see them.")
        scan.notes.append("macOS does not show BSSIDs, so mesh nodes with the same "
                          "name can't be told apart. (guess: counts may merge nodes)")
    elif system == "Linux":
        if not shutil.which("nmcli"):
            raise SystemExit("Linux support needs NetworkManager's `nmcli`.")
        try:
            run(["nmcli", "dev", "wifi", "rescan"])
        except Exception:
            scan.notes.append("Rescan was refused (needs permission); results may be stale.")
        aps = parse_nmcli(run(["nmcli", "-t", "-f", NMCLI_FIELDS, "dev", "wifi", "list"]))
        scan.aps = aps
        scan.connected_ssid = next((a.ssid for a in aps if a.connected), None)
    else:
        raise SystemExit(f"Unsupported platform: {system}")
    return scan


def scan_from_file(path: Path, kind: str, room: str | None) -> Scan:
    text = path.read_text(encoding="utf-8", errors="replace")
    scan = Scan(platform=f"file:{kind}", taken_at=dt.datetime.now().isoformat(timespec="seconds"),
                room=room)
    if kind == "netsh":
        scan.aps = parse_netsh_networks(text)
    elif kind == "nmcli":
        scan.aps = parse_nmcli(text)
        scan.connected_ssid = next((a.ssid for a in scan.aps if a.connected), None)
    elif kind == "macos":
        scan.aps, scan.connected_ssid = parse_system_profiler(text)
    elif kind == "json":
        return Scan.from_json(json.loads(text))
    else:
        raise SystemExit(f"Unknown --format {kind}")
    return scan


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------


def strength_weight(dbm: int) -> float:
    """How much a neighbour network hurts: 0 at -95 dBm, 1 at -50 dBm or louder."""
    return max(0.0, min(1.0, (dbm + 95) / 45))


def describe_signal(dbm: int) -> str:
    if dbm >= -55:
        return "excellent"
    if dbm >= -65:
        return "good"
    if dbm >= -72:
        return "fair"
    if dbm >= -80:
        return "weak"
    return "very weak"


def score_24(aps: Iterable[AP], exclude: set[str]) -> dict[int, float]:
    """Interference score for channels 1, 6, 11 (lower is better).

    2.4 GHz channels are 5 MHz apart and 20 MHz wide, so any channel within
    4 of ours overlaps. Partial overlap is weighted linearly. (guess: real
    overlap depends on transmit masks and width)
    """
    scores = {1: 0.0, 6: 0.0, 11: 0.0}
    for ap in aps:
        if ap.band != "2.4" or ap.ssid in exclude:
            continue
        for c in scores:
            d = abs(ap.channel - c)
            if d < 5:
                scores[c] += strength_weight(ap.signal_dbm) * (5 - d) / 5
    return scores


def score_5(aps: Iterable[AP], exclude: set[str]) -> dict[tuple, float]:
    """Interference score per 80 MHz block (lower is better).

    A neighbour on any 20 MHz channel inside the block counts, because we
    usually don't know its width. (guess: a neighbour on 20 MHz only
    collides with part of an 80 MHz block)
    """
    scores = {b: 0.0 for b in BLOCKS_80}
    for ap in aps:
        if ap.band != "5" or ap.ssid in exclude:
            continue
        for b in BLOCKS_80:
            if ap.channel in b:
                scores[b] += strength_weight(ap.signal_dbm)
    return scores


def analyse(scan: Scan, my_ssids: list[str], auto_channels: bool = False) -> list[str]:
    out: list[str] = []
    mine_names = set(my_ssids or ([scan.connected_ssid] if scan.connected_ssid else []))
    mine = [a for a in scan.aps if a.ssid in mine_names]
    others = [a for a in scan.aps if a.ssid not in mine_names]

    def h(title):
        out.append("")
        out.append(title)
        out.append("-" * len(title))

    h("What was seen")
    out.append(f"{len(scan.aps)} access points ({len(mine)} yours, {len(others)} from other networks)"
               + (f" in room '{scan.room}'" if scan.room else ""))
    for band in ("2.4", "5", "6"):
        n = sum(1 for a in others if a.band == band)
        if n or any(a.band == band for a in mine):
            out.append(f"  {band} GHz: {n} nearby APs from other networks")
    if not mine_names:
        out.append("  Not connected and no --ssid given, so I can't tell which network is yours.")

    if mine:
        h("Your network")
        for a in sorted(mine, key=lambda a: (-a.signal_dbm)):
            w = f", {a.width_mhz} MHz wide" if a.width_mhz else ""
            tag = " (connected)" if a.connected else ""
            bss = f" [{a.bssid}]" if a.bssid else ""
            out.append(f"  {a.ssid}{bss}: ch {a.channel}, {a.band} GHz{w}, "
                       f"{a.signal_dbm} dBm ({describe_signal(a.signal_dbm)}){tag}")

    h("Recommendations")
    recs: list[str] = []

    # --- 2.4 GHz channel
    my24 = [a for a in mine if a.band == "2.4"]
    s24 = score_24(others, mine_names)
    best24 = min(s24, key=s24.get)
    if my24:
        cur = my24[0].channel
        cur_score = s24.get(cur)
        if cur not in (1, 6, 11):
            recs.append(f"2.4 GHz: you're on channel {cur}, which overlaps two of the clean "
                        f"channels. Move to {best24} (the quietest of 1/6/11 here).")
        elif cur != best24 and cur_score is not None and cur_score - s24[best24] > 0.5:
            recs.append(f"2.4 GHz: channel {best24} is quieter than your channel {cur} "
                        f"(score {s24[best24]:.1f} vs {cur_score:.1f}). Consider switching.")
        else:
            recs.append(f"2.4 GHz: channel {cur} is fine (scores 1/6/11 = "
                        f"{s24[1]:.1f}/{s24[6]:.1f}/{s24[11]:.1f}, lower is better).")
        recs.append("2.4 GHz: keep width at 20 MHz. 40 MHz on 2.4 GHz almost always "
                    "causes more interference than it gains.")
    else:
        recs.append(f"2.4 GHz: if you use it, channel {best24} is quietest here "
                    f"(scores 1/6/11 = {s24[1]:.1f}/{s24[6]:.1f}/{s24[11]:.1f}).")

    # --- 5 GHz channel
    my5 = [a for a in mine if a.band == "5"]
    s5 = score_5(others, mine_names)
    ranked = sorted(s5, key=lambda b: (s5[b], b[0] in DFS_5GHZ))
    best5 = ranked[0]
    best_non_dfs = min((b for b in BLOCKS_80 if b[0] not in DFS_5GHZ), key=s5.get)
    if my5:
        cur = my5[0].channel
        cur_block = next((b for b in BLOCKS_80 if cur in b), None)
        if cur_block and s5[cur_block] - s5[best_non_dfs] > 0.5:
            recs.append(f"5 GHz: your block {cur_block[0]}-{cur_block[-1]} is busy "
                        f"(score {s5[cur_block]:.1f}). Block {best_non_dfs[0]}-{best_non_dfs[-1]} "
                        f"scores {s5[best_non_dfs]:.1f}. Consider channel {best_non_dfs[0]}.")
        else:
            recs.append(f"5 GHz: channel {cur} looks fine "
                        f"(its 80 MHz block scores {s5.get(cur_block, 0):.1f}).")
    elif any(a.band == "2.4" for a in mine):
        recs.append("5 GHz: I didn't see your network on 5 GHz from here. If your router "
                    "has 5 GHz, make sure it's on, or you're too far away for 5 GHz to reach "
                    "(see placement below).")
    if best5[0] in DFS_5GHZ and s5[best5] + 0.5 < s5[best_non_dfs]:
        recs.append(f"5 GHz: DFS block {best5[0]}-{best5[-1]} is the quietest. Routers must "
                    "leave DFS channels when they detect radar, causing short drop-outs, so "
                    "only use it if the non-DFS blocks are crowded. (guess: depends on how "
                    "close you are to airports or weather radar)")

    if auto_channels:
        # Mesh systems like Nest WiFi Pro choose channel and width themselves
        # and offer no manual setting, so channel advice is information only.
        recs = [r for r in recs if "keep width" not in r]
        recs = [("(info only) " + r) if r.startswith(("2.4 GHz", "5 GHz")) else r for r in recs]
        recs.insert(0, "Your mesh picks channels on its own and has no channel setting, so the "
                    "channel notes below are information only. The levers you control are "
                    "where the units sit and whether they're wired together.")

    # --- 6 GHz
    if any(a.band == "6" for a in mine):
        recs.append("6 GHz: you have Wi-Fi 6E/7. 6 GHz is usually uncrowded; use it for "
                    "nearby devices that support it.")

    # --- Placement / signal
    connected = [a for a in mine if a.connected] or mine
    if connected:
        best = max(connected, key=lambda a: a.signal_dbm)
        q = describe_signal(best.signal_dbm)
        if best.signal_dbm < -72:
            recs.append(f"Placement: signal here is {q} ({best.signal_dbm} dBm). "
                        "Try moving the router higher, more central, and out of cabinets, "
                        "or add a mesh node between the router and this room.")
        elif best.signal_dbm < -65 and best.band == "5":
            recs.append(f"Placement: 5 GHz signal is {q} here ({best.signal_dbm} dBm). "
                        "Speeds will drop at the edge of this range.")

    # --- Mesh / multiple APs
    # Each node usually has one 2.4 GHz radio and one or two 5 GHz radios, so
    # estimate nodes from the busiest band. (guess: tri-band routers and
    # extenders that rename the network will throw this off)
    per_band = {b: len({a.bssid for a in mine if a.bssid and a.band == b}) for b in ("2.4", "5", "6")}
    nodes = max(per_band["2.4"], -(-per_band["5"] // 2), per_band["6"])
    if nodes >= 2:
        recs.append(f"Mesh: your network seems to come from about {nodes} nodes or extenders. "
                    "If any node connects to the router wirelessly and you can run Ethernet "
                    "(or MoCA over coax) to it, wired backhaul typically gives that node much "
                    "faster and steadier speeds. (guess: node count is estimated from radios seen)")

    if not recs:
        recs.append("Nothing stands out.")
    out.extend(f"* {r}" for r in recs)

    if scan.notes:
        h("Notes")
        out.extend(f"* {n}" for n in scan.notes)
    return out


def analyse_rooms(scans: list[Scan], my_ssids: list[str]) -> list[str]:
    out = ["", "Room comparison", "---------------"]
    rows = []
    for s in scans:
        names = set(my_ssids or ([s.connected_ssid] if s.connected_ssid else []))
        mine = [a for a in s.aps if a.ssid in names]
        best = {b: max((a.signal_dbm for a in mine if a.band == b), default=None)
                for b in ("2.4", "5", "6")}
        rows.append((s.room or s.taken_at, best))
    out.append(f"  {'Room':<20} {'2.4 GHz':>9} {'5 GHz':>9} {'6 GHz':>9}")
    for room, best in rows:
        cells = [f"{best[b]:>5} dBm" if best[b] is not None else "      -  " for b in ("2.4", "5", "6")]
        out.append(f"  {room:<20} " + " ".join(f"{c:>9}" for c in cells))

    weak = [r for r, b in rows if max((v for v in b.values() if v is not None), default=-100) < -72]
    no5 = [r for r, b in rows if b["5"] is None or b["5"] < -75]
    good = [r for r, b in rows if (b["5"] or -100) >= -60]
    out.append("")
    if weak:
        out.append(f"* Weak spots: {', '.join(weak)}. These rooms need the router moved toward "
                   "them or a mesh node nearby.")
    if no5 and len(no5) < len(rows):
        out.append(f"* 5 GHz drops off in: {', '.join(no5)}. Devices there fall back to slower "
                   "2.4 GHz.")
    if weak and good:
        out.append(f"* Strong in {', '.join(good)} but weak in {', '.join(weak)}: the router is "
                   "probably near one end of the home. (guess) Moving it to a central spot "
                   "often fixes this without new hardware.")
        out.append("* If you add a mesh node, put it about halfway between a strong room and "
                   "a weak room (where 5 GHz is still around -65 dBm), not in the weak room "
                   "itself. Wire it with Ethernet if a cable can reach.")
    if not weak and not no5:
        out.append("* Coverage looks good everywhere you measured.")
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


PRIVATE_RE = re.compile(r"^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.)")


def parse_hops(text: str) -> list[str]:
    """Pull the first IPv4 address on each hop line of tracert/traceroute output."""
    hops = []
    for line in text.splitlines():
        if not re.match(r"^\s*\d+\s", line):
            continue
        m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
        hops.append(m.group(1) if m else "*")
    return hops


def describe_gateway(hops: list[str]) -> list[str]:
    out = ["", "Which box is your router?", "------------------------"]
    if not hops:
        out.append("  Couldn't trace the route (traceroute missing or blocked).")
        return out
    out.append("  First hops toward the internet: " + ", ".join(hops))
    first = hops[0]
    if first.startswith("192.168.86."):
        out.append("* Your first hop is 192.168.86.x, the address range Google Nest/Google Wifi "
                   "uses by default, so a Nest unit is very likely your router. (guess)")
    private = [h for h in hops[:3] if h != "*" and PRIVATE_RE.match(h)]
    if len(private) >= 2:
        out.append(f"* Two private addresses in a row ({private[0]} then {private[1]}) means "
                   "double NAT: two routers stacked. Put the upstream one in bridge mode, or "
                   "plug the Nest router straight into the fiber box (ONT). (guess: some ISPs "
                   "use private addresses inside their own network)")
    elif private:
        out.append("* Only one private hop, so there's a single router (no double NAT).")
    return out


def check_gateway() -> list[str]:
    target = "8.8.8.8"
    if platform.system() == "Windows":
        cmd = ["tracert", "-d", "-h", "3", "-w", "1000", target]
    elif shutil.which("traceroute"):
        cmd = ["traceroute", "-n", "-m", "3", "-w", "1", "-q", "1", target]
    else:
        return describe_gateway([])
    try:
        return describe_gateway(parse_hops(run(cmd, timeout=40))[:3])
    except Exception:
        return describe_gateway([])


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "scan"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd")

    sc = sub.add_parser("scan", help="scan now (default) and print recommendations")
    sc.add_argument("--room", help="label this scan with a room name and save it")
    sc.add_argument("--ssid", action="append", default=[],
                    help="your network name (repeat for several). Defaults to the connected one.")
    sc.add_argument("--from-file", type=Path, help="analyse saved command output instead of scanning")
    sc.add_argument("--format", default="json", choices=["netsh", "nmcli", "macos", "json"],
                    help="format of --from-file")
    sc.add_argument("--out-dir", type=Path, default=Path("surveys"),
                    help="where room scans are saved (default: ./surveys)")
    sc.add_argument("--json", action="store_true", help="print the raw scan as JSON")
    sc.add_argument("--mesh-auto-channels", action="store_true",
                    help="your mesh (e.g. Nest WiFi Pro) picks channels itself; "
                         "treat channel advice as information only")
    sc.add_argument("--check-router", action="store_true",
                    help="trace the first hops to the internet to spot which box is the "
                         "router and whether there is double NAT")

    rp = sub.add_parser("report", help="compare saved room scans")
    rp.add_argument("--ssid", action="append", default=[])
    rp.add_argument("--out-dir", type=Path, default=Path("surveys"))

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("scan", "report", "-h", "--help"):
        argv = ["scan"] + argv
    args = p.parse_args(argv)

    if args.cmd == "report":
        files = sorted(args.out_dir.glob("*.json"))
        if not files:
            print(f"No saved scans in {args.out_dir}. Run `scan --room NAME` in each room first.")
            return 1
        scans = [Scan.from_json(json.loads(f.read_text())) for f in files]
        print("\n".join(analyse_rooms(scans, args.ssid)))
        return 0

    if args.from_file:
        scan = scan_from_file(args.from_file, args.format, args.room)
    else:
        scan = scan_live(args.room)

    if args.json:
        print(json.dumps(scan.to_json(), indent=2))
        return 0

    print(f"Wi-Fi survey - {scan.taken_at} ({scan.platform})")
    print("\n".join(analyse(scan, args.ssid, args.mesh_auto_channels)))
    if args.check_router and not args.from_file:
        print("\n".join(check_gateway()))

    if args.room:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        path = args.out_dir / f"{slug(args.room)}.json"
        path.write_text(json.dumps(scan.to_json(), indent=2))
        print(f"\nSaved to {path}. Scan other rooms, then run `report`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
