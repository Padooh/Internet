# Home Network Inventory

A single place to record what the home network is made of, so problems can be
diagnosed and upgrades planned from facts instead of memory.

**Status:** first draft (template). Last updated 2026-12-16.

**How to read this doc**

- `TBD` means nobody has filled it in yet.
- `(guess)` means a placeholder or likely value that still needs confirming.
- Anything without a marker has been confirmed by the owner.

---

## 1. ISP plan

| Item | Value | Where to find it |
| --- | --- | --- |
| Provider | Sonic | |
| Connection type | Fiber | |
| Plan name | Sonic Fiber 1 Gbps Fusion | |
| Advertised download | 1,000 Mbps | |
| Advertised upload | 1,000 Mbps (guess: Sonic fiber is symmetric) | sonic.com/broadband-facts |
| Monthly cost | TBD | Bill |
| Data cap | None (guess: Sonic advertises unlimited data) | sonic.com/broadband-facts |
| Contract end / promo end | TBD | Bill |
| Static or dynamic IP | Dynamic (guess) | Most home plans are dynamic |
| Home phone included | Yes (guess: Fusion plans bundle a phone line) | Bill |
| ISP support number | TBD | Bill |

### Measured speeds

Run each test a few times at different times of day. A wired test next to the
router shows what the ISP delivers; a Wi-Fi test in a far room shows what the
home network delivers.

| Date / time | Location | Device | Wired or Wi-Fi | Down (Mbps) | Up (Mbps) | Ping (ms) | Tool |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TBD | Next to router | TBD | Wired | | | | speedtest.net or fast.com |
| TBD | Farthest room | TBD | Wi-Fi | | | | |

---

## 2. Fiber box (ONT) and Sonic gateway

Fiber has no modem. A fiber box (ONT) on a wall converts the fiber to
Ethernet. Sonic may also have supplied its own router (gateway). If a Sonic
router sits between the ONT and the Nest, both may be routing ("double NAT"),
which is worth checking.

| Item | Value |
| --- | --- |
| ONT make and model | TBD (label on the box) |
| Sonic-supplied router between the ONT and the Nest? | TBD |
| If yes: make and model, and is its Wi-Fi on? | TBD |
| If yes: is it in bridge mode, or is the Nest set to bridge? | TBD |
| Location in the home | TBD |

---

## 3. Main router

| Item | Value |
| --- | --- |
| Make and model | Google Nest WiFi Pro (guess: the Nest that is plugged into the fiber box is the router) |
| Wi-Fi standard | Wi-Fi 6E (2.4, 5 and 6 GHz) |
| Ethernet ports | 2 per unit, 1 Gbps each |
| Approximate age | TBD |
| Admin page or app | Google Home app |
| Firmware version and auto-update on? | TBD |
| Network names (SSIDs) | TBD (one name for all bands, or separate 2.4 / 5 GHz names?) |
| Guest network on? | TBD |
| Security mode | WPA2 or WPA3 (guess: set in the Google Home app) |
| Location in the home | TBD (room, floor, inside a cabinet, near the floor?) |

---

## 4. Mesh nodes, extenders and access points

| # | Make and model | Type (mesh node, extender, access point, powerline) | Room / floor | Connected back by (Wi-Fi, Ethernet, powerline) |
| --- | --- | --- | --- | --- |
| 1 | Google Nest WiFi Pro | Mesh router (guess) | TBD | Ethernet to the fiber box (guess) |
| 2 | Google Nest WiFi Pro | Mesh point (guess) | TBD | TBD (Wi-Fi or Ethernet) |

---

## 5. Wired network

| Item | Value |
| --- | --- |
| Ethernet runs in the walls? | TBD |
| Network switches | TBD (make, model, port count, location) |
| Wired devices | TBD (see device table) |

---

## 6. Layout and placement

A rough sketch is enough. For each floor, note where the modem, router and any
nodes sit, and where the trouble spots are.

| Floor | Rooms | Network gear here | Known dead or slow spots |
| --- | --- | --- | --- |
| TBD | TBD | TBD | TBD |

Home size and construction (useful for Wi-Fi planning):

- Approximate size: TBD (square feet or meters)
- Number of floors: TBD
- Wall materials that block Wi-Fi (brick, concrete, plaster with mesh, metal): TBD

---

## 7. Devices

List every device that uses the network. Priority means "this must work well";
those are the devices to optimize for.

| Device | Owner / user | Wired or Wi-Fi | Usual room | Priority (high / normal / low) | Notes |
| --- | --- | --- | --- | --- | --- |
| Work laptop (guess) | TBD | Wi-Fi (guess) | TBD | High (guess) | Video calls |
| Main TV / streaming box (guess) | TBD | TBD | TBD | Normal (guess) | 4K streaming |
| Phones | TBD | Wi-Fi | Anywhere | Normal | |
| Game console | TBD | TBD | TBD | TBD | Latency sensitive |
| Smart home devices | TBD | Wi-Fi (2.4 GHz, guess) | TBD | Low | |

Approximate total number of connected devices: TBD (the router's app or admin
page usually shows a client list).

---

## 8. Usage patterns

| Question | Answer |
| --- | --- |
| How many people use the network? | TBD |
| Who works from home, and on what days? | TBD |
| Heavy uses (video calls, 4K streaming, gaming, large uploads, backups) | TBD |
| Busiest times of day | TBD |

---

## 9. Known problems

| Problem | Where | When | Since | Notes |
| --- | --- | --- | --- | --- |
| TBD | | | | |

---

## 10. Change log

| Date | Change |
| --- | --- |
| 2026-12-16 | First draft of this template. |
| 2026-12-16 | Added Sonic Fiber 1 Gbps Fusion plan and two-unit Nest WiFi Pro mesh. |
