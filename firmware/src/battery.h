// Screen battery via an optional MAX17048 fuel gauge (I2C 0x36) on the J2 Grove port, sharing the touch bus.
// The board does not wire battery voltage to the ESP32, so without the gauge there is nothing to report.
#pragma once
#include <Arduino.h>
#include <Wire.h>

struct Batt { bool present; float volts, pct, rate; };   // rate = %/hour, positive while charging
static Batt batt = {false, 0, 0, 0};

static bool gaugeRead(uint8_t reg, uint16_t &v) {
  Wire.beginTransmission((uint8_t)0x36); Wire.write(reg);
  if (Wire.endTransmission(false)) return false;
  if (Wire.requestFrom(0x36, 2) != 2) return false;
  v = Wire.read() << 8; v |= Wire.read();
  return true;
}

static void battPoll() {
  static uint32_t last = 0; static bool first = true;
  if (!first && millis() - last < 5000) return;
  first = false; last = millis();
  uint16_t vc, soc, cr;
  batt.present = gaugeRead(0x02, vc) && gaugeRead(0x04, soc) && gaugeRead(0x16, cr);
  if (!batt.present) return;
  batt.volts = vc * 78.125e-6f;
  batt.pct = constrain(soc / 256.0f, 0.0f, 100.0f);
  batt.rate = (int16_t)cr * 0.208f;
}
