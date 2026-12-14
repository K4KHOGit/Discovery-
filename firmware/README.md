# Firmware (ESP32-S3 display)

PlatformIO project for the Makerfabs ESP32-S3 Parallel TFT 4.3" (V3.2). Receive-only: it shows data sent by `dplus` over Wi-Fi.

| File | What it is |
|---|---|
| `platformio.ini` | Board settings and pinned versions |
| `src/main.cpp` | Screen pages (MAIN, CW, COLOR, GPS/DATA) |
| `src/net.cpp`, `net.h` | Wi-Fi and data link |
| `src/scripts.h` | CW guides for POTA/SOTA. Replace `N0CALL` and `(ST)` with your own |
| `src/touch.h` | GT911 touch reader |
| `src/battery.h` | Optional MAX17048 fuel gauge (untested, none fitted yet) |
| `src/secrets.example.h` | Template for your settings |

## Libraries
- platform `espressif32@6.3.2` (Arduino framework)
- Arduino_GFX `v1.3.1` (newer versions broke the pin setup, per Makerfabs notes)
- ArduinoJson `7.4.3`

## Build and flash
1. `cp src/secrets.example.h src/secrets.h` and fill in your Wi-Fi, Pi name or address, and token. `secrets.h` is git-ignored.
2. `pio run`
3. `pio run -t upload --upload-port /dev/ttyUSB0` (use the CP2104 USB port)

If flashing fails: hold **BOOT**, tap **RST**, release **BOOT**, then try again. Pin map: [../docs/board-reference.md](../docs/board-reference.md)
