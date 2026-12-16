# Wi-Fi survey guide

This guide walks you through measuring Wi-Fi around the home with
[`tools/wifi_survey.py`](../tools/wifi_survey.py) and turning the results
into changes. It's written for this home's setup:

- **Internet:** Sonic Fiber, 1 Gbps Fusion plan. Sonic's fiber box on the wall
  (the ONT) acts as the modem.
- **Wi-Fi:** Google Nest WiFi Pro mesh, 2 units (Wi-Fi 6E: 2.4, 5 and 6 GHz).
  - **Router:** living room, front of the house, plugged straight into the ONT.
  - **Point:** bedroom, about halfway through the house, wireless backhaul.

**For this home, the first things to check (Guess until measured):**

1. Scan right next to the bedroom point. If the router's 5 GHz signal there
   is about -65 dBm or better, the point is well placed for wireless
   backhaul. If it's weaker, move the point a little toward the living room.
2. **Scan the office first.** It's the slowest room and the furthest from
   the router, and laptops (used anywhere) matter most. Check which unit the
   laptop is connected to there. If the office is past the bedroom point,
   moving the point a little toward the office can help, but only while its
   link back to the router stays about -65 dBm or better.
3. Scan the other rooms at the back of the house. With the router at the front and
   the point halfway, the back rooms depend entirely on the point's relayed
   link, so they're the most likely slow spots.
4. There's no known Ethernet jack or coax outlet near the bedroom, so the
   point stays wireless for now. Get the most from that by keeping both
   units up high and in the open, with as few walls as possible on the line
   between them. If you ever want a wire, a flat Ethernet cable run along
   the baseboards works, and powerline adapters are a no-drilling option
   (**Guess:** powerline speed varies a lot with house wiring, so test it
   before keeping it).

Lines marked **Guess** are rules of thumb, not measurements. Correct them as
you learn more.

## 1. Find out which Nest unit is the router

Only one Nest WiFi Pro acts as the router. The other is a "point".

1. **Look at the cables.** The router is the unit with an Ethernet cable
   coming from Sonic's fiber box (ONT), or from a Sonic router if one sits in
   between.
2. **Check the Google Home app.** Open *Wi-Fi > Network > Wi-Fi points*. The
   router is listed as the primary/router unit, and the other as a point.
3. **Run the script's router check** from a laptop:

   ```
   python3 tools/wifi_survey.py --check-router
   ```

   If the first hop is `192.168.86.1`, a Nest unit is your router (that's
   Nest's default address range). If you see **two** private addresses in a
   row (for example `192.168.86.1` then `192.168.1.1` or `192.168.42.1`),
   there are two routers stacked ("double NAT"). Fix that by plugging the
   Nest router straight into the ONT, or putting the other box in bridge mode.

## 2. Scan room by room

You need a laptop with Python 3 (no extra packages). Use the same laptop for
every room so the numbers compare fairly.

| System | Scanner used | One-time setup |
| --- | --- | --- |
| Windows 10/11 | `netsh` | Windows 11: turn on Settings > Privacy > Location, or scans come back empty. |
| macOS 13+ | `system_profiler` | Give Terminal Location access (System Settings > Privacy & Security > Location Services) or network names are hidden. Takes ~10 s. |
| Linux | `nmcli` | NetworkManager must be installed. |

In each room, stand where you actually use devices and run:

```
python3 tools/wifi_survey.py --room "Living room" --ssid "YourWifiName" --mesh-auto-channels
```

`--mesh-auto-channels` tells the script that your Nest picks channels by
itself (the Google Home app has no channel or width setting), so channel
notes become information only. Each run is saved in `surveys/`.

Good rooms to cover: next to the router, next to the point, the room
furthest from both, anywhere with video calls or a TV, and any known dead
spot. Then compare:

```
python3 tools/wifi_survey.py report --ssid "YourWifiName"
```

## 3. Read the numbers

Signal is in dBm (closer to 0 is stronger). Windows and Linux give a
percent, which the script converts (**Guess:** the conversion is approximate,
±5 dB).

| Signal | Meaning |
| --- | --- |
| -55 or better | Excellent. Full speed. |
| -56 to -65 | Good. Near full speed on 5 GHz. |
| -66 to -72 | Fair. Fine for browsing and video, slower for big downloads. |
| -73 to -80 | Weak. Expect slow speeds and drop-outs. |
| below -80 | Very weak. |

For the 1 Gbps plan, you want 5 GHz or 6 GHz at about -60 dBm or better in
rooms where speed matters. **Guess:** only 6 GHz or a wired connection will
get close to the full 1 Gbps; 5 GHz devices usually top out at 400 to 900 Mbps.

## 4. What to change on a Nest WiFi Pro

You can't set channels or widths on Nest, so the changes that matter are:

1. **Wire the two units together (wired backhaul).** This is the biggest
   single upgrade. Run Ethernet (Cat5e or better) from a LAN port on the
   router to either port on the point. An unmanaged switch in between is
   fine. If there's no Ethernet in the walls but there's TV coax, MoCA
   adapters can carry it. Without a wire, the point spends part of its radio
   time relaying traffic to the router, so devices near it get much less
   speed.
2. **Place the point halfway, not in the dead spot.** For a wireless point,
   put it where the router's 5 GHz signal is still about -60 to -65 dBm
   (measure with the script). In the dead room itself, the point would
   receive a weak link and pass that weak link on. With wired backhaul you
   can put it right in the weak area.
3. **Get the router out in the open.** Up high, central, out of cabinets
   and away from TVs, mirrors, aquariums and microwaves.
4. **Plug the router into the ONT directly.** No Sonic router or other
   box in between unless it's in bridge mode (check with step 1).
5. **Wire the stationary things.** TVs, desktops and game consoles near a
   Nest unit can use its spare Ethernet port.

If the scan shows a very busy channel next to yours, restarting the network
in the Google Home app makes Nest re-pick channels. **Guess:** Google doesn't
document how often Nest re-scans on its own.

## 5. Next steps

- Run a speed test wired to the router to confirm the plan's speed reaches
  the house, then compare with Wi-Fi in each room.
- Save the survey results in `surveys/` so later changes can be compared
  with this baseline.
