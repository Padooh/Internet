import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import wifi_survey as ws  # noqa: E402

FX = ROOT / "tests" / "fixtures"


class Parsers(unittest.TestCase):
    def test_netsh(self):
        aps = ws.parse_netsh_networks((FX / "netsh_networks.txt").read_text())
        self.assertEqual(len(aps), 6)
        home = [a for a in aps if a.ssid == "HomeNet"]
        self.assertEqual({(a.channel, a.band) for a in home}, {(3, "2.4"), (44, "5")})
        self.assertEqual(home[0].signal_dbm, -65)
        self.assertEqual(aps[-1].ssid, "")

    def test_nmcli(self):
        aps = ws.parse_nmcli((FX / "nmcli.txt").read_text())
        self.assertEqual(len(aps), 7)
        self.assertTrue(aps[0].connected)
        self.assertEqual(aps[0].bssid, "aa:bb:cc:00:00:02")
        self.assertEqual(aps[4].ssid, "Neighbor:Colon")
        self.assertEqual((aps[6].channel, aps[6].band), (37, "6"))

    def test_macos(self):
        aps, conn = ws.parse_system_profiler((FX / "macos.json").read_text())
        self.assertEqual(conn, "HomeNet")
        self.assertEqual((aps[0].channel, aps[0].band, aps[0].width_mhz, aps[0].signal_dbm),
                         (149, "5", 80, -74))
        self.assertEqual(aps[3].band, "6")


class Analysis(unittest.TestCase):
    def test_netsh_recs(self):
        scan = ws.scan_from_file(FX / "netsh_networks.txt", "netsh", None)
        text = "\n".join(ws.analyse(scan, ["HomeNet"]))
        self.assertIn("you're on channel 3", text)
        self.assertIn("Move to 11", text)

    def test_mesh_detected(self):
        scan = ws.scan_from_file(FX / "nmcli.txt", "nmcli", None)
        text = "\n".join(ws.analyse(scan, []))
        self.assertIn("about 2 nodes", text)

    def test_single_router_not_mesh(self):
        scan = ws.scan_from_file(FX / "netsh_networks.txt", "netsh", None)
        self.assertNotIn("Mesh", "\n".join(ws.analyse(scan, ["HomeNet"])))

    def test_weak_signal_placement(self):
        scan = ws.scan_from_file(FX / "macos.json", "macos", None)
        text = "\n".join(ws.analyse(scan, []))
        self.assertIn("Placement", text)

    def test_room_report(self):
        good = ws.Scan("x", "t1", "Office", [ws.AP("Home", "a", 36, "5", -50)])
        weak = ws.Scan("x", "t2", "Bedroom", [ws.AP("Home", "a", 6, "2.4", -78)])
        text = "\n".join(ws.analyse_rooms([good, weak], ["Home"]))
        self.assertIn("Weak spots: Bedroom", text)
        self.assertIn("halfway", text)

    def test_auto_channels(self):
        scan = ws.scan_from_file(FX / "netsh_networks.txt", "netsh", None)
        text = "\n".join(ws.analyse(scan, ["HomeNet"], auto_channels=True))
        self.assertIn("information only", text)
        self.assertIn("(info only) 2.4 GHz", text)
        self.assertNotIn("keep width", text)

    def test_gateway_nest_single(self):
        hops = ws.parse_hops(" 1    <1 ms    <1 ms    <1 ms  192.168.86.1\n"
                             " 2     2 ms     2 ms     2 ms  50.0.2.1\n")
        text = "\n".join(ws.describe_gateway(hops))
        self.assertIn("Nest unit is very likely your router", text)
        self.assertIn("single router", text)

    def test_gateway_double_nat(self):
        hops = ws.parse_hops(" 1  192.168.86.1  1.0 ms\n 2  192.168.1.1  1.5 ms\n 3  50.0.2.1  3 ms\n")
        self.assertIn("double NAT", "\n".join(ws.describe_gateway(hops)))

    def test_cli_saves_room(self):
        with tempfile.TemporaryDirectory() as d:
            rc = ws.main(["--from-file", str(FX / "nmcli.txt"), "--format", "nmcli",
                          "--room", "Living Room", "--out-dir", d])
            self.assertEqual(rc, 0)
            saved = json.loads((Path(d) / "living-room.json").read_text())
            self.assertEqual(saved["room"], "Living Room")
            self.assertEqual(ws.main(["report", "--out-dir", d]), 0)


if __name__ == "__main__":
    unittest.main()
