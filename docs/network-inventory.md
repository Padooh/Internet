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
| Provider | TBD | Bill or account app |
| Connection type | TBD (cable, fiber, DSL, 5G home, satellite) | Bill, or the cable going into the modem |
| Plan name | TBD | Bill |
| Advertised download | TBD Mbps | Bill or ISP website |
| Advertised upload | TBD Mbps | Bill or ISP website |
| Monthly cost | TBD | Bill |
| Data cap | TBD (none, or GB per month) | ISP account page |
| Contract end / promo end | TBD | Bill |
| Static or dynamic IP | Dynamic (guess) | Most home plans are dynamic |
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

## 2. Modem / gateway

| Item | Value |
| --- | --- |
| Make and model | TBD (label on the bottom or back) |
| Owned or rented from ISP | TBD |
| Monthly rental fee | TBD |
| Combo modem + router? | TBD |
| If combo: is its Wi-Fi in use, or in bridge mode? | TBD |
| DOCSIS / fiber ONT version | TBD (cable: DOCSIS 3.0 or 3.1) |
| Firmware version | TBD (from the admin page) |
| Admin page address | 192.168.100.1 for many cable modems (guess) |
| Location in the home | TBD |

---

## 3. Main router

| Item | Value |
| --- | --- |
| Make and model | TBD |
| Wi-Fi standard | TBD (Wi-Fi 5 / 6 / 6E / 7) |
| Approximate age | TBD |
| Admin page or app | 192.168.0.1 or 192.168.1.1 (guess), or the maker's app |
| Firmware version and auto-update on? | TBD |
| Network names (SSIDs) | TBD (one name for all bands, or separate 2.4 / 5 GHz names?) |
| Guest network on? | TBD |
| Security mode | WPA2 or WPA3 (guess) |
| Location in the home | TBD (room, floor, inside a cabinet, near the floor?) |

---

## 4. Mesh nodes, extenders and access points

Delete this section if there are none.

| # | Make and model | Type (mesh node, extender, access point, powerline) | Room / floor | Connected back by (Wi-Fi, Ethernet, powerline) |
| --- | --- | --- | --- | --- |
| 1 | TBD | TBD | TBD | TBD |
| 2 | TBD | TBD | TBD | TBD |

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
