# Home Internet

Tools and notes for improving home internet (Sonic Fiber 1 Gbps,
Google Nest WiFi Pro mesh with 2 units).

## Wi-Fi survey

`tools/wifi_survey.py` scans nearby Wi-Fi networks and recommends channel,
band, placement and wired-backhaul changes. It needs only Python 3 and runs
on Windows, macOS and Linux.

```
python3 tools/wifi_survey.py --room "Office" --ssid "YourWifiName" --mesh-auto-channels
python3 tools/wifi_survey.py report --ssid "YourWifiName"
python3 tools/wifi_survey.py --check-router
```

See [docs/wifi-survey-guide.md](docs/wifi-survey-guide.md) for the full walk-through.

Tests: `python3 -m unittest discover -s tests`
