# Makerfabs MaTouch ESP32-S3 Parallel TFT 4.3" — board reference

**The board in this project is a V3.2.** The silkscreen reads "ESP32-S3 Parallel TFT with Touch 4.3" V3.2" (confirmed from a photo of the back, Dec 9, 2026).

Source: Makerfabs' own schematic, "ESP32-S3 Parallel TFT with Touch 4.3" V3.1" (in the hardware/ folder of [Makerfabs/ESP32-S3-Parallel-TFT-with-Touch-4.3inch](https://github.com/Makerfabs/ESP32-S3-Parallel-TFT-with-Touch-4.3inch), dated May 2023), plus the pin defines in their example sketches. The product page and wiki leave most of this out.

**V3.2 caveat:** Makerfabs hasn't published a V3.2 schematic; the newest one is V3.1. The V3.2 silkscreen matches the V3.1 design (same connectors, labels, charger, CP2104, SS54 diodes, BAT and SPK headers), so the V3.1 pin map below is the working reference. Confirm anything critical (the R28 charge-current resistor, the R59 backlight resistor) by reading the parts on the board.

Revision history:
- v1.3 / v2.0: PCF8563 RTC on board, no battery charger, no speaker amp.
- v3.0: RTC removed (Makerfabs' firmware notes say so).
- v3.1 / v3.2: no RTC; LiPo charger, battery connector and speaker amplifier.

## Physical layout (V3.2, back side, USB edge facing down)
- **Bottom edge, left to right:** (1) BOOT, (2) RST, (3) USB-TTL, (4) USB-NATIVE, (5) BAT, (6) SPK.
- **Right edge:** (7) J2 at the top, (8) J1 below it.
- **Left edge:** (9) microSD slot.
- **Centre-right:** (10) P5, the 40-pin display ribbon. **Centre-left:** (11) P2, the 6-pin touch ribbon.
- **Top edge, left of centre:** (12) the ESP32-S3-WROOM-1 (N16R8) module. Its antenna faces the top edge.
- (13) **LEDs:** PWR at bottom-left; CHRG and DONE in the centre, next to the TP4056 charger.
- **Mounting:** M2.5 standoffs at the corners and along the top edge, all tied to ground.

## What each part does
1. **BOOT button (IO0).** Holding IO0 low while the chip starts puts it in download (flash) mode. You'll rarely need it: the CP2104's DTR/RTS auto-reset circuit does this automatically when you flash over USB-TTL. Manual recovery: hold BOOT, tap RST, release BOOT, then flash. Pressing BOOT while the board is running is harmless.
2. **RST button (EN).** Restarts the firmware, like a power cycle, and erases nothing. Safe anytime. The screen reconnects to the Pi over Wi-Fi within a few seconds and shows NO LINK until it does.
3. **USB-TTL (USB-C, CP2104).** For flashing, serial debug logs (TX IO43 / RX IO44) and 5 V power. Use this port to connect to the Pi. It has 5.1 kΩ CC resistors, so C-to-C cables work; there's no USB-PD.
4. **USB-NATIVE (USB-C).** The ESP32-S3's own USB on IO19/IO20. Firmware can make it a USB keyboard (HID) or serial device. It also supplies 5 V power. It shares IO19/IO20 with J1 and the speaker, so only one of the three can be used at a time.
5. **BAT (2-pin JST 1.25 mm, + left / − right).** For a single-cell 3.7 V LiPo. It charges from either USB port (red CHRG, green DONE) and switches to the battery automatically when USB is unplugged. Charge rate is about 1 A (see Power path). Use a protected cell of at least 1000 mAh, and check lead polarity with a meter first.
6. **SPK (2-pin, + left / − right).** A MAX98357A mono class-D amp (DIN IO19, BCLK IO20, LRCLK IO2) with a fixed 15 dB gain, for a small 4–8 Ω speaker. Good for CW sidetone or alert beeps. It can't be used together with native USB or J1.
7. **J2 — I2C port** (top to bottom: IO18/SCL, IO17/SDA, +3V3, GND). It's on the same bus as the touch panel. Best place for add-ons such as a battery fuel gauge or sensors. 3.3 V logic only.
8. **J1 — GPIO port** (top to bottom: IO19/D−, IO20/D+, +3V3, GND). These are also the native-USB data lines and the speaker's audio lines, so leave J1 free unless you give up those features.
9. **microSD slot** (SPI: CS IO10, MOSI IO11, SCLK IO12, MISO IO13). For logs, images, fonts and offline CW practice files. FAT32.
10. **P5 — 40-pin display ribbon.** Parallel RGB565 bus to the 800×480 panel (DE 40, VSYNC 41, HSYNC 39, PCLK 42 + 16 data pins). Pin 1 is on the right. Don't flex or unlatch it: a loose ribbon gives stripes or a blank screen.
11. **P2 — 6-pin touch ribbon** to the GT911: 1 VDD, 2 RST, 3 INT, 4 SCL, 5 SDA, 6 GND. If touch misbehaves, reseat this ribbon first.
12. **ESP32-S3 module + PCB antenna.** 16 MB flash, 8 MB PSRAM, Wi-Fi and Bluetooth 5. Keep the top (antenna) edge clear of the radio's metal case and the mounting magnets.
13. **LEDs.** PWR (green): board powered. CHRG (red): charging. DONE (green): battery full. With no battery connected the charge LEDs may flicker, which is normal for the TP4056.

## Pin map summary (V3.1 schematic, applies to V3.2)

| Function | ESP32-S3 pins | Notes |
|---|---|---|
| Touch (GT911) + J2 I2C | SDA IO17, SCL IO18 | Shared bus; GT911 reset tied to board reset / IO38 |
| J1 / native USB / speaker | IO19, IO20 | One use at a time |
| Speaker LRCLK | IO2 | |
| microSD | IO10–IO13 | SPI |
| Serial (CP2104) | TX IO43, RX IO44 | |
| Backlight dimming | IO44 via R59 | R59 not fitted on V3.1, so the backlight is always on; fitting it uses the serial-receive pin |
| Boot / Reset | IO0 / EN | Auto-reset from CP2104 DTR/RTS |
| RGB display bus | DE 40, VSYNC 41, HSYNC 39, PCLK 42 + 16 data | Uses most of the GPIO |

## Power path
- USB 5 V → SS54 diode → VPWR. When USB is absent, battery → AO3401 P-MOSFET → VPWR (automatic switchover).
- VPWR → ME6217 3.3 V LDO for the logic, and VPWR → RY3730 boost converter for the backlight LEDs.
- **Charger: TP4056. R28 = 1.2 kΩ sets the charge current to about 1 A (V3.1 value).** That's too fast for a small cell. Use a protected 1S LiPo of at least ~1000 mAh, or change R28 (≈2.4 kΩ gives ~500 mA).
- The charger's TEMP pin is grounded (no thermistor), and the board shows no cell protection circuit, so use a cell with its own protection PCB.
- Battery voltage isn't wired to any ESP32 pin, so showing battery % needs a fuel gauge on J2.

## Implications for the TX-500MP display
- The screen can run on its own battery with just a protected cell added; no separate charger or boost board is needed.
- Backlight dimming for night use means fitting R59, which costs the serial-receive pin. Logs out (TX) still work.
- Keep the antenna (top) edge away from the radio's metal case and the mounting magnets.
