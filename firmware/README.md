# Firmware (ESP32-S3 display)

Code for the Makerfabs ESP32-S3 Parallel TFT 4.3" (V3.2) that draws the Discovery+ screen.

**To add:** the display sketch or project, the library list with versions, and the board settings used to flash it.

## Flashing (quick notes)
- Connect the **USB-TTL** port (CP2104) to the computer. Auto-reset normally handles boot mode.
- If flashing fails: hold **BOOT**, tap **RST**, release **BOOT**, then flash again.
- Pin map and port details: [../docs/board-reference.md](../docs/board-reference.md)

> Don't commit Wi-Fi passwords. Keep them in a `secrets.h` (or similar) file that's listed in `.gitignore`, and commit a `secrets.example.h` with placeholder values instead.
