# Check and fix bufferbloat

**Status:** first version, 2026-12-16. Lines marked **(guess)** still need
confirming against your real setup.

**Your setup (as you told us):** Sonic Fiber 1 Gbps Fusion, Google Nest Wifi
Pro mesh with two units. The first Nest, in the living room at the front of
the house, plugs straight into Sonic's fiber box, so it is your **router**.
The second Nest, in the bedroom about halfway through the house, is a
**point** linked to the first over Wi-Fi only (no cable between them).
**(guess)** This assumes Sonic's fiber box is a plain ONT with no router
built in. Step 2 shows how to confirm it.

## What bufferbloat is, in one paragraph

When your connection is busy (a big download, a cloud backup, someone
streaming in 4K), data piles up in a queue somewhere, usually in the router
or the ISP's equipment. Everything else waits behind that queue, so video
calls stutter, games lag and web pages hang, even though a speed test looks
great. The fix is **Smart Queue Management (SQM)**: the router deliberately
runs the line a little below full speed and uses a smart scheduler
(**fq_codel** or **CAKE**) so short, interactive traffic never waits behind
bulk downloads.

## Step 1: Measure it

Do the test twice: once on a computer **plugged into the Nest Wifi Pro by
Ethernet**, and once over **Wi-Fi** in the room where problems happen. If the
wired test is fine but Wi-Fi is bad, the problem is the Wi-Fi, not the
internet line, and SQM will not fix it (see Step 4).

### Option A: browser test (any device, easiest)

Open <https://www.waveform.com/tools/bufferbloat> and press Start. Note the
grade and the "latency increase" for download and upload.
<https://speed.cloudflare.com> also shows "latency during download/upload".

### Option B: the script in this folder (Mac or Linux)

```sh
cd bufferbloat
./bufferbloat-test.sh          # 15 seconds per phase, about 1 minute total
STREAMS=8 ./bufferbloat-test.sh 20   # better for a 1 Gbps line
```

On a Mac you can also run Apple's built-in test: `networkQuality -v`. Its
"Responsiveness" score is the same idea: higher is better, and "High" means
no meaningful bufferbloat.

The script pings `1.1.1.1` while idle, then while downloading, then while
uploading (using Cloudflare's public speed-test servers), and prints a table
like this (made-up numbers):

```
Phase           Pings  Median ms   90th% ms   Rise (med)    Mbit/s~
Idle               75        4.1        5.0            -          -
Downloading        75        9.3       14.2         +5.2        870
Uploading          75       38.6       61.0        +34.5        640
Grade (download): A    Grade (upload): B
```

**Limits of the script (guess):** the throughput column is approximate and
reads low, and a single computer may not be able to fill a 1 Gbps line. If
the Mbit/s column is far below your plan, the load was too light to show
bloat; trust the Waveform test instead. If it warns that a phase "moved no
data", Cloudflare refused the request and that phase is not valid.

### How to read the result

| Latency rise under load | Grade (approx.) | Meaning |
| --- | --- | --- |
| under 5 ms | A+ | Excellent. Nothing to fix. |
| 5 to 30 ms | A | Good. Most people will not notice. |
| 30 to 60 ms | B | Noticeable in games and calls. Worth fixing. |
| 60 to 200 ms | C | Clear bufferbloat. |
| over 200 ms | D / F | Severe bufferbloat. |

(guess) These cut-offs approximate the Waveform test's scale; their exact
numbers may differ slightly.

**What to expect on Sonic 1 Gbps fiber (guess):** gigabit fiber often grades
A or better on a wired test, because the bottleneck queue is small at that
speed. Upload is the more common place to see a B or C. If you grade A or A+
wired, skip to Step 4.

## Step 2: Confirm which box is your router

From what you told us, the living-room Nest is the router. Step 2.2 below
confirms that Sonic's fiber box isn't also acting as a router.

1. Look at the wall where the fiber comes in. Follow the Ethernet cable out
   of the fiber box (the ONT). Does it go **straight into a Nest Wifi Pro**,
   or into **another box from Sonic** first?
2. In the **Google Home** app, open **Wifi**, then **Network settings** (or
   the gear icon), then **Advanced networking**, then **WAN**. If the Nest
   has a **private** WAN address (starting `192.168.`, `10.`, or `172.16`
   to `172.31`), there is another router in front of it: that is "double
   NAT". If it shows a public address, the Nest **is** your router.
   **(guess)** Menu names move around between app versions; Google's
   [double NAT page](https://support.google.com/googlehome/answer/6277579)
   has the current path.
3. The Nest unit whose WAN (globe icon) port is plugged into the Sonic
   equipment is the **router**; the other unit is a **point**.

Write what you find in [`docs/network-inventory.md`](../docs/network-inventory.md).

## Step 3: If you do have bufferbloat, fix it

### The catch with Nest Wifi Pro

**Nest Wifi Pro has no SQM, CAKE or bandwidth-limit setting.** Google only
offers two related controls, both in the Google Home app:

- **Preferred activities** (Wifi, then Network settings, then Preferred
  activities): gives priority to video calls (Meet, Zoom, Teams, Slack,
  GoTo, Webex). It is on by default. Check it is ticked.
- **Priority device** (Wifi, then Devices, pick a device, then Prioritize):
  gives one device priority for a set time. Useful for a work call or a game
  session.

These help a little but are not a real fix for bufferbloat. **(guess)** They
prioritize within the Nest but do not stop the queue building up at full
line speed.

### Real fixes, from least to most change

1. **If a Sonic router sits in front of the Nest** (probably not your case,
   because your Nest plugs straight into the fiber box): check whether it has a
   "Smart Queue", "SQM", "QoS" or "bandwidth limit" setting. If it does, turn
   it on (settings in "Generic SQM settings" below). Tell us its model and we
   will write exact steps. **(guess)** Most ISP gateways do not have this.
2. **Add a small SQM-capable router between the fiber box and the Nest.**
   For example an OpenWrt-based router such as a GL.iNet model, or a
   Ubiquiti gateway with Smart Queues. It does the shaping; the Nest keeps
   doing Wi-Fi and mesh.
   - Downside: the Nest must stay in router mode to keep the mesh working
     (Google: bridge mode on the main unit turns off the mesh), so you get
     double NAT. That is usually fine for browsing, streaming and calls,
     but some games and port forwarding can be awkward. Putting the Nest's
     address in the new router's DMZ softens this.
   - **(guess)** Shaping at close to 1 Gbps with CAKE needs a fairly
     powerful CPU. Check reviews for "SQM throughput" of the exact model
     before buying; many small routers top out well below 1 Gbps with SQM
     on.
3. **Replace the Nest mesh with a mesh system that has SQM built in.**
   eero has an SQM toggle in its app (Settings, Advanced networking, SQM).
   Ubiquiti UniFi has Smart Queues. This avoids double NAT but means new
   hardware. **(guess)** Check the maximum speed each supports with SQM on.

### Generic SQM settings (for whichever router does it)

| Setting | Value |
| --- | --- |
| Scheduler / qdisc | `cake` (best) or `fq_codel` |
| Script (OpenWrt) | `piece_of_cake.qos` (or `layer_cake.qos`) |
| Download limit | about 90% of your measured wired download speed |
| Upload limit | about 90% of your measured wired upload speed |
| Link layer | Ethernet, overhead 44 **(guess: a common safe value for fiber)** |
| Interface (OpenWrt) | the WAN port (`wan` / `eth1` etc.) |

Then re-run the test. If the grade improves, nudge the limits up 2 to 3% at a
time until latency starts to rise again, then step back. If it does not
improve, lower the limits to 80% and test again.

On OpenWrt: install `luci-app-sqm`, open **Network, SQM QoS**, tick
"Enable", pick the WAN interface, enter the speeds in kbit/s (e.g. 900000),
choose `cake` and `piece_of_cake.qos`, and Save & Apply. Full guide:
<https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm>

## Step 4: If wired is fine but Wi-Fi is bad

That is a Wi-Fi problem, not bufferbloat on the line. Common fixes for Nest
Wifi Pro (details in a later guide):

- Your bedroom Nest links to the living-room Nest over Wi-Fi only, so every
  device on it shares that wireless link. Connecting the two units with an
  Ethernet cable (Google calls this a wired backhaul) is the biggest single
  improvement for a mesh. **(guess)** If you can't run a cable, a pair of
  MoCA adapters over existing TV coax, or powerline adapters, may do.
- Your bedroom unit is already about halfway through the house, which is the
  right idea. If the back of the house is still weak, test with it moved a
  little closer to the living room, with fewer walls between the two units.
- Plug fixed devices (TV, desktop, game console) in by Ethernet.

## Results log

| Date | Device | Wired / Wi-Fi | Grade | Idle ms | Download rise | Upload rise | Speeds (Mbps) | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-15 | Laptop, office | Wi-Fi | C | | | | | Same spot as the next run |
| 2026-12-15 | Laptop, office | Wi-Fi | A+ | | | | | Back-to-back with the C run |
| 2026-12-15 6:11 PM | Laptop on the living-room Nest's LAN port | Wired | C | 25 | +21 | **+109** | 895 down / 936 up | Upload median 132 ms, 95th percentile 172 ms |

**What this shows:** download is fine (about an A). **Upload is bloated**:
latency goes from about 24 ms to about 132 ms while something uploads at
full speed. Calls and games will lag whenever a device is uploading heavily
(cloud backup, photo sync, OneDrive or Google Drive, sending big files,
video uploads). The office Wi-Fi also varies a lot between runs.

### Next steps for this home

1. **Free, right now:** cap upload speed in the apps that upload a lot.
   OneDrive, Google Drive, Dropbox, Google Photos and most backup tools have
   an upload limit setting. Even 200 Mbps leaves plenty of room. This avoids
   the bloat without new hardware but doesn't fix it for everything.
2. **Real fix:** an SQM router between Sonic's fiber box and the
   living-room Nest, shaping **upload only** to about 850 Mbps (90% of the
   936 measured). Shaping one direction needs less CPU than both.
   **(guess)** A GL.iNet Flint 2 (OpenWrt) is a common pick, but reports of
   CAKE close to 1 Gbps on it are mixed. Check before buying, and keep the
   receipt.
3. **Alternative:** replace the Nest mesh with one that has SQM built in
   (eero, or UniFi with Smart Queues). This avoids double NAT but replaces
   both units.

## Capping uploads in common apps (the free fix)

Set each app to about **200 Mbps (25,000 KB/s)** or less. That is still
fast, and it leaves plenty of upload room so nothing else queues up.
**(guess)** Menu names change between versions. If one doesn't match,
search the app's settings for "upload" or "bandwidth".

| App | Where the setting is |
| --- | --- |
| OneDrive (Windows) | Taskbar cloud icon, gear, **Settings**, **Sync and backup**, **Advanced settings**, **Upload rate**, then **Limit to** a value in KB/s |
| Google Drive for desktop | Taskbar Drive icon, gear, **Preferences**, gear, **Bandwidth settings**, **Upload rate** |
| Dropbox | Taskbar Dropbox icon, your avatar, **Preferences**, **Bandwidth** (or **Network**), **Upload rate**, **Limit to** |
| Windows Update | **Settings**, **Windows Update**, **Advanced options**, **Delivery Optimization**: turn off "Allow downloads from other devices", or under **Advanced options** cap the upload limits |
| Backup tools (Backblaze, Carbonite, etc.) | Usually under **Settings**, **Performance** or **Throttle** |
| Phones (iCloud, Google Photos) | No upload cap. Phones on Wi-Fi rarely fill a 900 Mbps upload, so leave them as they are |

Then check it worked: open **Command Prompt**, run `ping -t 1.1.1.1`, and
watch the `time=` numbers. Start a big upload (for example, copy a large
video into your OneDrive folder). Without the cap, the times jump from about
25 ms to well over 100 ms. With the cap, they should stay close to normal.
Press Ctrl+C to stop. The Waveform test will still grade upload a C, because
it uploads on its own and ignores your app caps. Only an SQM router changes
that grade.

## Sources

- Google: [Bridge mode](https://support.google.com/googlehome/answer/6240987),
  [Preferred activities](https://support.google.com/googlehome/answer/9541371),
  [Prioritize a device](https://support.google.com/googlehome/answer/6246483),
  [Fix double NAT](https://support.google.com/googlehome/answer/6277579)
- [OpenWrt SQM guide](https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm)
- [eero: What is SQM?](https://eero.com/support/articles/what-is-smart-queue-management-sqm)
- [OpenWrt forum: current bufferbloat testing recommendations](https://forum.openwrt.org/t/2025-current-recommendations-for-bufferbloat-testing/241303)
- [Cloudflare speed-test endpoints](https://developers.cloudflare.com/network-quality/reference/measurement-endpoints/)
