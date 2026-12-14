# Build log

A running record of how Discovery+ came together: what was tried, what broke,
and what was learned. Newest entries at the bottom.

## 2026-11-28: The idea
- The TX-500MP's built-in screen feels too small compared with the original TX-500 Discovery's display.
- There's unused space on the front of the TX-500MP. Idea: a thin CYD-style screen there.
- Concept poster: a removable, magnetic, Discovery-style display module showing spectrum,
  waterfall, CW decode, device metrics and GPS, fed by the Link500MP.

## 2026-11-29: Picking a screen
- Chose the **Makerfabs MaTouch ESP32-S3 Parallel TFT with Touch 4.3"** (800×480, Wi-Fi, touch).
- Lesson: a bigger screen than a 2.8" CYD is worth it for a readable waterfall.

## 2026-12-08: First bench install
- Screen roughly installed on the bench and showing data.

## 2026-12-09: Know your board
- Confirmed the board is a **V3.2** from the silkscreen on the back (it has BAT and SPK connectors, no RTC).
- Makerfabs only publishes a V3.1 schematic. The V3.2 matches it closely enough to use.
  See [board-reference.md](board-reference.md).

## 2026-12-11: It has a name
- Named the device **Discovery+**.
- Took caliper measurements and fit photos.
- Replaced the external power bank plan with an internal LiPo.

## 2026-12-12: Enclosure iterations (P1 → P4)
- **P1:** the designer's first package, 71.7 × 112 × 24 mm.
- **P2:** added 3 mm chamfers, a rear "Discovery+" logo, vents and split side openings.
  First real print, and the problems showed up right away:
  - bezels too wide (~8.9 mm)
  - RST button half covered
  - battery plug pushing on and warping the side wall
  - SD slot in the wrong place and too tall
- **P3:** bezel cut to 5.5 mm. USB-C, RST/BOOT and BAT openings moved to measured
  positions, and the SD slot fixed.
- **P4 (current):** a physical fit showed extra room, so the front shell was cut
  from 21.6 to 18.5 mm. The whole case is now 71.7 × 112 × 20.9 mm.
- Lesson: **print, test-fit, measure, repeat.** Each print taught something a CAD model couldn't.

## 2026-12-12: Software milestone
- `rigctld` now shares the Link500MP Bluetooth CAT link. fldigi, JTDX, WSJT-X, JS8Call,
  Pat and QSSTV all connect through it.
- `dplus` reads frequency (JTDX → fldigi → rigctld fallback) and serves the screen over Wi-Fi. 53/53 tests pass.
- Boot chain `link500-rfcomm → radio-rigctld → dplus-serve` survived two reboot tests.
- Known issue: `dplus` binds its Wi-Fi address only once, at startup (a 10 s delay mitigates this).
  Fix: `sudo systemctl restart dplus-serve.service`.

## 2026-12-13: GitHub
- Started this repo to share the project and keep a record of the work.

## 2026-12-12: First real CW copy
- The display decoded a strong on-air CW signal, watched from another room. Weak signals are still untested.
- Lesson: a service started at boot needs `XDG_RUNTIME_DIR`, or it cannot reach the sound system. Frequency worked, audio did not.
- Lesson: polling a down Bluetooth link every second piled up hundreds of connection attempts in `rigctld`. `dplus` now waits 60 s after a failure.
- Lesson: only one device can hold the Link500MP. A second computer will keep the Pi out.

## 2026-12-13: Choosing the battery
- The catch was the connector: the pack needs a **JST 1.25** plug to fit the board.
- Tried some older, smaller cells on hand first. Powering from an external USB-C supply was not practical, so an internal 3.7 V LiPo it is (the board takes either).
- Ordered: ETWOWUP 1S LiPo, 3.7 V 3000 mAh 11.1 Wh, JST 1.25 plug, built-in protection.
- Still to do: measure it, check polarity with a meter, confirm charging on V3.2, and test the case fit.
