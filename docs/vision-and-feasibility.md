# Discovery+ — TX-500MP front display: vision and feasibility

_Captured 2026-11-28 from the concept poster. Updated 2026-12-08 (bench install), 2026-12-11 (debrief, caliper photos, power bank), and 2026-12-12 (V1 P1 review, P2 cosmetics, first P2 print fitted, P3 fit fixes, P4 slimmer case)._

## Status (2026-12-12)
- Discovery+ works. The 4.3" screen shows live data (frequency, mode, waterfall, CW practice scripts) over Wi-Fi from the Pi. It is **read-only** and never controls the radio.
- **Shared CAT via rigctld** (Hamlib TS-2000 emulation, loopback only, port 4532) holds the Link500MP Bluetooth serial link. fldigi, JTDX, WSJT-X, JS8Call, Pat and QSSTV connect through it.
- **dplus** reads frequency from JTDX, then fldigi, then rigctld (read-only). 53/53 tests pass.
- **Boot chain** `link500-rfcomm → radio-rigctld → dplus-serve` passed two reboot tests.
- Known issue: dplus binds its Wi-Fi address only once, at startup (a 10 s delay mitigates this). Recovery: `sudo systemctl restart dplus-serve.service`.
- **Enclosure: V1 P4 is the current print version** (the P3 fixes plus a front shell cut to 18.5 mm after a physical fit). It prints on an Elegoo Centauri Carbon. Mount priority: **MANET cyberdeck first, TX-500MP optional.**

## Hardware (confirmed 2026-12-12)
- Board: **Makerfabs ESP32-S3 Parallel TFT with Touch 4.3" V3.2**.
- USB edge order (board labels, from the Grove end toward the SD end): SPK, BAT, USB-NATIVE, USB, RST, BOOT. Case-frame y positions (rear view, measured from centre, from fit photos): BAT ≈ −31.4, USB-C ≈ −16.7 and −4.8, RST ≈ +4.3, BOOT ≈ +11.3 mm. microSD is on the top edge, 2× Grove on the bottom edge, and the ESP32-S3 antenna at the right edge.
- PCB width 67.2 mm. Module 67.3 × 105.4 mm. Nominal glass 67.2 × 105.5 mm. Visible LCD ~55.3 × 94.4 mm.
- microSD: the card sits ~8–9.5 mm behind the case front face. The socket reaches further toward +x than first measured (right, looking at the top edge with the screen side up).
- Battery chosen (2026-12-13): ETWOWUP 1S LiPo, 3.7 V 3000 mAh 11.1 Wh, JST 1.25 plug, built-in protection. Ordered; size and fit not yet checked (the earlier choice, a JLJLUP LP103665, was dropped over the connector). The fittings so far used an EEMB LP963450 1800 mAh. The board's BAT connector has − / + marked on the silkscreen.
- Rear passive steel ring, 56 OD / 46 ID / 0.4 mm. It's not a magnet, so mounts need magnets.

## Enclosure history
- **P1** (designer package): 71.7 × 112 × 24 mm. Glass pocket 67.9 × 106.2, window 55.9 × 95, 60 mm side slot, SD slot 18 × 10.
- **P2:** the P1 fit plus 3 mm chamfered corners, a rear "Discovery+" logo, rear vents and split side openings.
- **P2 first-fit issues:** bezels ~8.9 mm (too wide). RST button half covered. Battery plug pushing on and warping the side wall. SD slot needed to move further right and be much shorter.
- **P3:** bezel 5.5 mm on all sides (window 60.7 × 101; glass lip 3.25 mm at the sides, 2.25 mm at the ends). USB-C opening y −23.2..+1.5. RST/BOOT opening y +2.7..+16 (1.2 mm divider). New BAT plug opening y −37..−26. SD opening x −1.5..+20, 4 mm tall (z 6.5–10.5).
- **P4:** P3 with the front shell cut from 21.6 to 18.5 mm. Whole case 71.7 × 112 × 20.9 mm. Inside depth 17.7 mm. At the edges the lid lip reaches 15.4 mm from the front face. Earlier lids still fit.
- Print settings (Centauri Carbon, PLA+): 0.2 mm layers, 4 walls, 20% gyroid, 215–225 °C nozzle / 60 °C bed, no supports, lid/door open for PLA.

## Still open
- The CW decoder has never copied a real on-air signal (the biggest gap).
- P4 fit: lid flush with the 3000 mAh battery (~0.4 mm thicker than the 1800 mAh). Battery-plug wire loop clear of the lid lip. Bezel lip vs. the touch flex. SD push/eject through the 4 mm slot.
- Battery: check polarity against the BAT silkscreen and confirm charging on V3.2. There's no power switch.
- Live Pat (VARA) test through rigctld.
- Mount magnets on MANET (primary) and TX-500MP (optional).
- Drop the phone-hotspot dependency with a Pi-side Wi-Fi access point.

## Vision (from the poster)
- A removable, Discovery-style display module showing audio spectrum and waterfall, CW decode, VFO A/B, mode, S-meter, device metrics and GPS.
- Data source: Link500MP (CAT + GPS + audio). Magnetic attachment, no drilling.
- Radio size: 226 × 90 × 31 mm (62 mm with the battery pack).

## Feasibility
| Item | Status |
|---|---|
| Audio spectrum, waterfall, CW/RTTY/PSK decode | Yes: Linux computer → Wi-Fi → ESP32 display |
| VFO A/B, mode, TX/RX | Yes, via rigctld |
| Filter, AGC, NR/NB, AF/RF | Not readable over the TX-500MP's CAT command set |
| GPS grid / UTC | Likely, via gpsd |
| Wideband RF scope | No: only the ~3 kHz audio passband is available |
| Magnetic mount | Steel ring on the case + magnets on the mount |
| 6–8 mm thickness | No: 20.9 mm with the internal battery (P4) |

## Decisions
- Name: **Discovery+** (2026-12-11). Portrait layout, thin bezels (5.5 mm, 2026-12-12).
- Front shell 18.5 mm, case 20.9 mm deep (2026-12-12).
- Primary mount on the MANET cyberdeck; TX-500MP optional (2026-12-12).
- Black PLA+ prototype in a two-piece enclosure that can be opened for service.
- An internal LiPo (3000 mAh planned) replaces the power-bank plan.
- Read-only by design. VarAC/VARA chat rejected (it needs Wine).
