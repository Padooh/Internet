import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "netmon"))
import netmon  # noqa: E402
import chart  # noqa: E402

LINUX = """PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.
64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=10.0 ms
64 bytes from 1.1.1.1: icmp_seq=2 ttl=57 time=14.0 ms
64 bytes from 1.1.1.1: icmp_seq=4 ttl=57 time=12.0 ms

--- 1.1.1.1 ping statistics ---
4 packets transmitted, 3 received, 25% packet loss, time 3004ms
"""
MAC = "64 bytes from 1.1.1.1: icmp_seq=0 ttl=57 time=9.512 ms\n"
WINDOWS = """Reply from 192.168.1.1: bytes=32 time<1ms TTL=64
Reply from 192.168.1.1: bytes=32 time=3ms TTL=64
Request timed out.
"""


class PingParsing(unittest.TestCase):
    def test_linux(self):
        r = netmon.parse_ping_output(LINUX, 4)
        self.assertAlmostEqual(r["avg"], 12.0)
        self.assertAlmostEqual(r["jitter"], 3.0)   # |14-10|, |12-14|
        self.assertAlmostEqual(r["loss"], 25.0)

    def test_mac(self):
        r = netmon.parse_ping_output(MAC, 1)
        self.assertAlmostEqual(r["avg"], 9.512)
        self.assertEqual(r["loss"], 0.0)

    def test_windows(self):
        r = netmon.parse_ping_output(WINDOWS, 3)
        self.assertAlmostEqual(r["avg"], 2.0)
        self.assertAlmostEqual(r["loss"], 100 / 3)

    def test_windows_german(self):
        r = netmon.parse_ping_output("Antwort von 1.1.1.1: Bytes=32 Zeit=8ms TTL=57\n", 1)
        self.assertAlmostEqual(r["avg"], 8.0)

    def test_all_lost(self):
        r = netmon.parse_ping_output("Request timed out.\n", 5)
        self.assertIsNone(r["avg"])
        self.assertEqual(r["loss"], 100.0)


class SpeedParsing(unittest.TestCase):
    def test_ookla(self):
        r = netmon.parse_ookla_json({
            "ping": {"latency": 11.2, "jitter": 0.8},
            "download": {"bandwidth": 12_500_000},  # bytes/s = 100 Mbps
            "upload": {"bandwidth": 2_500_000},     # 20 Mbps
            "packetLoss": 0.5, "isp": "ExampleNet",
            "server": {"name": "Host", "location": "Town"},
        })
        self.assertAlmostEqual(r["download_mbps"], 100.0)
        self.assertAlmostEqual(r["upload_mbps"], 20.0)
        self.assertEqual(r["speedtest_loss_pct"], 0.5)
        self.assertEqual(r["speedtest_server"], "Host (Town)")

    def test_speedtest_cli(self):
        r = netmon.parse_speedtest_cli_json({
            "download": 95_000_000.0, "upload": 10_000_000.0, "ping": 15.0,
            "server": {"sponsor": "Host", "name": "Town"},
            "client": {"isp": "ExampleNet"},
        })
        self.assertAlmostEqual(r["download_mbps"], 95.0)
        self.assertEqual(r["isp"], "ExampleNet")


NETSH = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6E AX211 160MHz
    State                  : connected
    SSID                   : Home
    AP BSSID               : 1a:2b:3c:4d:5e:6f
    Band                   : 5 GHz
    Channel                : 149
    Radio type             : 802.11ax
    Receive rate (Mbps)    : 864.8
    Transmit rate (Mbps)   : 720.5
    Signal                 : 71%
"""


class WifiDetails(unittest.TestCase):
    def test_netsh(self):
        r = netmon.parse_netsh_wlan(NETSH)
        self.assertEqual(r["wifi_signal_pct"], 71)
        self.assertEqual(r["wifi_rate_mbps"], 864.8)
        self.assertEqual(r["wifi_band"], "5 GHz")
        self.assertEqual(r["wifi_channel"], "149")
        self.assertEqual(r["wifi_bssid"], "1a:2b:3c:4d:5e:6f")

    def test_disconnected(self):
        self.assertEqual(netmon.parse_netsh_wlan("    State : disconnected\n"), {})


class HomeNetwork(unittest.TestCase):
    def setUp(self):
        self._saved = (netmon.detect_gateway, netmon.detect_connection,
                       netmon.ping)
        netmon.detect_gateway = lambda: "10.0.0.1"
        netmon.detect_connection = lambda: "wifi"
        netmon.ping = lambda host, count: {"avg": 5.0, "jitter": 1.0,
                                           "loss": 0.0}

    def tearDown(self):
        (netmon.detect_gateway, netmon.detect_connection,
         netmon.ping) = self._saved

    def args(self, *extra):
        return netmon.build_parser().parse_args(["--latency-only", *extra])

    def test_skips_other_network(self):
        self.assertIsNone(netmon.run(self.args("--home-gateway", "192.168.86.1")))

    def test_logs_at_home(self):
        row = netmon.run(self.args("--home-gateway", "10.0.0.1"))
        self.assertEqual(row["connection"], "wifi")
        self.assertEqual(row["gateway"], "10.0.0.1")
        self.assertEqual(row["ping_ms"], 5.0)


class CsvRoundTrip(unittest.TestCase):
    def test_upgrades_old_header(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.csv"
            p.write_text("timestamp_utc,kind,ping_ms,download_mbps\n"
                         "2026-01-01T00:00:00+00:00,full,10.00,342.00\n")
            netmon.append_row(p, {"timestamp_utc": "2026-01-01T01:00:00+00:00",
                                  "kind": "latency", "ping_ms": 9.0,
                                  "wifi_signal_pct": 70})
            with open(p) as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(list(rows[0].keys()), netmon.COLUMNS)
            self.assertEqual(rows[0]["download_mbps"], "342.00")
            self.assertEqual(rows[1]["wifi_signal_pct"], "70")

    def test_append_and_chart(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.csv"
            netmon.append_row(p, {"timestamp_utc": "2026-01-01T00:00:00+00:00",
                                  "kind": "latency", "ping_ms": 12.345})
            netmon.append_row(p, {"timestamp_utc": "2026-01-01T00:05:00+00:00",
                                  "kind": "full", "download_mbps": 99.0,
                                  "error": "x"})
            with open(p) as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["ping_ms"], "12.35")
            loaded = chart.load_rows(p)
            self.assertEqual(loaded[1]["download_mbps"], 99.0)
            self.assertIsNone(loaded[1]["ping_ms"])
            out = Path(d) / "r.html"
            self.assertEqual(chart.main(["--csv", str(p), "--out", str(out)]), 0)
            self.assertIn('"download_mbps":99.0', out.read_text())


if __name__ == "__main__":
    unittest.main()
