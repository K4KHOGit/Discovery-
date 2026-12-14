// Wi-Fi + telemetry client. Runs in its own task; the display only reads the shared snapshot.
// One-way: the only thing ever sent to the Pi is the "AUTH <token>" line. Nothing is ever sent to the radio.
#pragma once
#include <Arduino.h>

struct Live {
  uint8_t  link;            // 0 no config, 1 wifi, 2 connecting to Pi, 3 connected (waiting data), 4 live
  char     ssid[33];
  bool     haveUtc; uint32_t utcSod, utcAtMs;   // UTC seconds-of-day from the Pi, and local millis() when it arrived
  bool     haveEst; float sEst, audioDb;            // S estimate from AUDIO level (not a radio reading)
  int      rssi;                                    // this board's Wi-Fi signal, dBm
  bool     haveDiag; uint32_t diagAtMs; bool powerOk, btKnown, bt, clockKnown, clockSynced; float cpuC, load1, clockOffMs;
  bool     appJtdx, appRigctld, appFldigi, appPat;
  bool     gpsKnown, gpsLive; int gpsFix, gpsSats; char grid[8];   // from the Pi's gpsd (grid only, never coordinates)
  bool     haveState, haveFreq, audioLive;
  uint32_t lastStateMs, lastSpecMs;
  uint32_t freqHz;
  char     mode[8], rxtx[4], source[12], cw[96];
  bool     zoom;            // CW/CWR: spectrum columns cover 300-1100 Hz instead of 0-3.3 kHz
  int      filterHz;
  float    sdb;
  bool     haveVolts; float volts;
  uint8_t  spec[94];        // already mapped to 0..255 for the 94 display columns
  bool     specNew;
};

void netBegin();
Live netSnapshot();          // copy under lock; clears specNew in the shared copy
