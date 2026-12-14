# Discovery+

**A Discovery-style front display for the Lab599 TX-500MP.**

The TX-500MP is a great radio, but its built-in screen is small. The original
TX-500 Discovery had a much bigger, more informative display. Discovery+ brings
that back as a small add-on screen that shows live radio data: frequency, mode,
an audio waterfall and CW decode. It runs on an ESP32-S3 touchscreen, gets its
data from a Linux computer, and sits in a 3D-printed case.

This repo is both the project files and a **learning record**. It's written so
that friends of any skill level can follow along, build one, or borrow ideas.

> **Status (Dec 2026):** working on the bench. The screen shows live data over
> Wi-Fi. The enclosure is on print version **V1 P4**. See
> [docs/build-log.md](docs/build-log.md) for the full story.

---

## How it fits together

```
 TX-500MP ──► Link500MP-MKII ──Bluetooth──► Linux computer (Raspberry Pi)
 (radio)      (CAT + audio + GPS)            │
                                             ├─ rigctld  (shares the radio's CAT link)
                                             ├─ fldigi / JTDX / WSJT-X / JS8Call ...
                                             └─ dplus    (gathers data, serves the display)
                                                   │
                                                 Wi-Fi
                                                   ▼
                                    Discovery+ screen (Makerfabs ESP32-S3 4.3")
```

- **Read-only by design.** The display never controls the radio. You still tune
  with the radio's buttons or the Link500MP.
- **Shared CAT:** `rigctld` (Hamlib, TS-2000 emulation, localhost only) holds
  the single Bluetooth serial link, so several programs can use the radio at once.
- **Audio:** comes from the Link500MP. Waterfall and decoding run on the Linux
  side, and the results go to the screen.

## What it can and can't show

| Feature | Possible? |
|---|---|
| Audio spectrum, waterfall, CW / RTTY / PSK decode | ✅ Linux computer → Wi-Fi → screen |
| VFO A/B, mode, TX/RX | ✅ via rigctld |
| GPS grid / UTC | 🟡 likely, via gpsd |
| Filter, AGC, NR/NB, AF/RF gain | ❌ not readable over the TX-500MP's CAT commands |
| Wideband RF panadapter | ❌ only the ~3 kHz audio passband is available |

## Hardware

| Part | Notes |
|---|---|
| Lab599 TX-500MP | The radio |
| Link500MP-MKII | Bluetooth CAT + audio accessory |
| Raspberry Pi (or any Linux computer) | Runs rigctld, the decoders and `dplus` |
| Makerfabs ESP32-S3 Parallel TFT with Touch 4.3" **V3.2** | 800×480 screen, Wi-Fi, LiPo charger built in |
| ETWOWUP 1S LiPo, 3.7 V 3000 mAh 11.1 Wh, JST 1.25 plug, built-in protection | Internal battery (ordered, not yet fitted); check polarity before plugging in |
| 3D-printed enclosure | PLA+, two-piece, serviceable |

Full board details: [docs/board-reference.md](docs/board-reference.md)

## Repo layout

| Folder | What's in it |
|---|---|
| [`docs/`](docs/) | Feasibility notes, board reference, build log |
| [`firmware/`](firmware/) | ESP32-S3 display code |
| [`host/`](host/) | Linux-side services: rigctld setup, `dplus`, systemd units |
| [`enclosure/`](enclosure/) | 3D-print files (STL/STEP) and print settings |
| [`photos/`](photos/) | Build photos |

## Getting started (for friends following along)

1. Read [docs/vision-and-feasibility.md](docs/vision-and-feasibility.md) to see the goal and what's possible.
2. Read [docs/build-log.md](docs/build-log.md) to see how it came together, mistakes included.
3. Check the [Issues](../../issues) tab for open work, and jump in if something looks fun.

New to GitHub? Click any folder to browse it, and click any `.md` file to read it.
Questions and ideas are welcome in Issues.

## Roadmap

See the open [Issues](../../issues). The big ones:

- Copy a real on-air CW signal with the decoder
- Final fit check of the P4 enclosure with the 3000 mAh battery
- Magnetic mounts (MANET cyberdeck first, TX-500MP optional)
- Pi-side Wi-Fi access point so it doesn't need a phone hotspot

---

*Not affiliated with Lab599 or Makerfabs. TX-500, TX-500MP, Discovery and Link500
are names used by their owners.*
