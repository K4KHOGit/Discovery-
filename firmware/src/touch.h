// Minimal GT911 reader (I2C SDA=17 SCL=18, shared with the J2 connector). Reports one "tap" per finger-down,
// in portrait screen coordinates. Does not reset or reconfigure the chip. Orientation is to be verified by use.
#pragma once
#include <Arduino.h>
#include <Wire.h>

static uint8_t gtAddr = 0;
static int gtMaxX = 800, gtMaxY = 480;

static bool gtRead(uint16_t reg, uint8_t *buf, int n) {
  Wire.beginTransmission(gtAddr); Wire.write(reg >> 8); Wire.write(reg & 0xFF);
  if (Wire.endTransmission(false)) return false;
  if (Wire.requestFrom((int)gtAddr, n) != n) return false;
  for (int i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}
static void gtClear() { Wire.beginTransmission(gtAddr); Wire.write(0x81); Wire.write(0x4E); Wire.write((uint8_t)0); Wire.endTransmission(); }

static void touchBegin() {
  Wire.begin(17, 18, 400000);
  for (uint8_t a : {0x5D, 0x14}) { Wire.beginTransmission(a); if (!Wire.endTransmission()) { gtAddr = a; break; } }
  if (!gtAddr) { Serial.println("touch: GT911 not found"); return; }
  uint8_t r[4];
  if (gtRead(0x8048, r, 4)) { int mx = r[0] | r[1] << 8, my = r[2] | r[3] << 8; if (mx > 100 && my > 100) { gtMaxX = mx; gtMaxY = my; } }
  Serial.printf("touch: GT911 at 0x%02X, range %dx%d\n", gtAddr, gtMaxX, gtMaxY);
}

static bool touchTap(int &x, int &y) {
  static bool down = false; static uint32_t lastSeen = 0;
  if (!gtAddr) return false;
  uint8_t st;
  if (!gtRead(0x814E, &st, 1)) return false;
  if (!(st & 0x80)) { if (down && millis() - lastSeen > 120) down = false; return false; }
  int n = st & 0x0F; uint8_t p[4]; bool tap = false;
  if (n > 0 && gtRead(0x8150, p, 4)) {
    int rx = p[0] | p[1] << 8, ry = p[2] | p[3] << 8;
    int nx = (long)rx * 800 / gtMaxX, ny = (long)ry * 480 / gtMaxY;     // native landscape
    if (!down) { tap = true; down = true; x = ROT == 1 ? 479 - ny : ny; y = ROT == 1 ? nx : 799 - nx; Serial.printf("touch raw %d,%d\n", rx, ry); }
    lastSeen = millis();
  } else down = false;
  gtClear();
  return tap;
}
