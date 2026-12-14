// Discovery+ display: receive-only. Wi-Fi telemetry from the Pi, touch only switches pages. No radio control.
// Portrait 480x800 on the 800x480 RGB panel. Colours approximate the classic Discovery LCD.
#include <Arduino.h>
#include <Arduino_GFX_Library.h>
#include "net.h"
#include "scripts.h"

// Pin map from Makerfabs wiki/README (second-hand, UNVERIFIED on this board revision).
// GFX v1.3.1 API: bus takes pins only; timing goes to the display class.
Arduino_ESP32RGBPanel *bus = new Arduino_ESP32RGBPanel(
    GFX_NOT_DEFINED /* CS */, GFX_NOT_DEFINED /* SCK */, GFX_NOT_DEFINED /* SDA */,
    40 /* DE */, 41 /* VSYNC */, 39 /* HSYNC */, 42 /* PCLK */,
    45, 48, 47, 21, 14 /* R0-R4 */,
    5, 6, 7, 15, 16, 4 /* G0-G5 */,
    8, 3, 46, 9, 1 /* B0-B4 */);
// native panel is 800x480 landscape; we rotate to portrait 480x800 in setup().
// ROT 3 chosen from the 2026-12-09 photo of the mounted panel (native +x runs up, +y runs right). If upside down use -DROT=1.
#ifndef ROT
#define ROT 3
#endif
#include "touch.h"
#include "battery.h"
Arduino_RPi_DPI_RGBPanel *panel = new Arduino_RPi_DPI_RGBPanel(
    bus,
    800, 0 /* hsync pol */, 8 /* fp */, 4 /* pw */, 8 /* bp */,
    480, 0 /* vsync pol */, 8 /* fp */, 4 /* pw */, 8 /* bp */,
    1 /* pclk_active_neg */, 16000000 /* prefer_speed */, false /* auto_flush: we flush once per frame */);


// Portrait view over the native 800x480 framebuffer. GFX v1.3.1's RGB panel class has no working rotation
// (it uses the screen width as framebuffer stride), so we map logical 480x800 pixels to native ones ourselves.
// ROT 1: logical top is toward native +x ; ROT 3: the opposite. Pick whichever looks upright when mounted.
class PortraitView : public Arduino_GFX {
 public:
  PortraitView(Arduino_RPi_DPI_RGBPanel *p) : Arduino_GFX(480, 800), _p(p), _fb(nullptr) {}
  void begin(int32_t speed = GFX_NOT_DEFINED) override {
    _p->begin(speed); _front = _p->getFramebuffer();
    uint16_t *back = (uint16_t *)ps_malloc(FB_BYTES);      // draw off-screen so erase+redraw is never visible
    if (back) memcpy(back, _front, FB_BYTES);
    _fb = back ? back : _front;                            // no memory: fall back to direct drawing
  }
  bool buffered() const { return _fb != _front; }
  void flush(void) override {
    if (_fb != _front)                                     // copy only the native rows that changed (less PSRAM traffic)
      for (int y = 0; y < 480; y++)
        if (memcmp(_front + y * 800, _fb + y * 800, 1600)) memcpy(_front + y * 800, _fb + y * 800, 1600);
    _p->flush();                                           // write the CPU cache back to the panel's framebuffer
  }
  void writePixelPreclipped(int16_t x, int16_t y, uint16_t c) override { _fb[ny(x, y) * 800 + nx(x, y)] = c; }
  void writeFillRectPreclipped(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t c) override {
    int16_t x0, y0, rw, rh;                     // rectangle in native coordinates
    if (ROT == 1) { x0 = y;             y0 = 480 - x - w; }
    else          { x0 = 800 - y - h;   y0 = x; }
    rw = h; rh = w;
    for (int16_t j = 0; j < rh; j++) { uint16_t *row = _fb + (int32_t)(y0 + j) * 800 + x0; for (int16_t i = 0; i < rw; i++) row[i] = c; }
  }
 private:
  static int16_t nx(int16_t x, int16_t y) { return ROT == 1 ? y : 799 - y; }
  static int16_t ny(int16_t x, int16_t y) { return ROT == 1 ? 479 - x : x; }
  static const size_t FB_BYTES = 800 * 480 * sizeof(uint16_t);
  Arduino_RPi_DPI_RGBPanel *_p;
  uint16_t *_fb, *_front = nullptr;
};
PortraitView *gfx = new PortraitView(panel);

static const uint16_t BG   = 0xBEF6;  // grey-green
static const uint16_t FG   = 0x0000;  // black
static const uint16_t DIM  = 0x7C8D;  // darker green-grey for scales/dividers
static const uint16_t SCALE_WHITE = 0xFFFF, SCALE_GREY = 0x8410;

static const int W = 480, H = 800;
static const int NCOL = 94, COL_PX = 5;                 // 94 columns x 5 px = 470 px, ~35 Hz per column (0-3.3 kHz)
static const int SP_TOP = 306, SP_BASE = 386, SP_H = SP_BASE - SP_TOP;   // main page spectrum
static const int WF_Y = 412, ROW_PX = 5, WF_ROWS = 30;  // main page waterfall
static const int HIST = 96;                             // waterfall history kept for the scope page
static uint8_t wf[HIST][NCOL];
static uint8_t spec[NCOL], peakHold[NCOL];
static uint16_t palette[256];
static uint32_t frameNo = 0;

enum Page { PG_MAIN, PG_CW, PG_SCOPE, PG_DATA, PG_COUNT };
static int page = PG_MAIN, scriptNo = 0;
static bool redrawAll = true, panelShown = false;

static void text(int x, int y, const char *s, int sz, uint16_t c = FG) { gfx->setTextSize(sz); gfx->setTextColor(c); gfx->setCursor(x, y); gfx->print(s); }

// colour ramp for the scope page. Level 38 = noise floor, 6.4 levels per dB. Noise stays black;
// a signal about 10 dB above it shows green, 12 dB yellow.
static void buildPalette() {
  static const uint8_t stop[][4] = {{0, 0, 0, 0}, {62, 0, 0, 20}, {82, 0, 40, 200}, {93, 0, 220, 230}, {102, 0, 230, 40}, {116, 255, 230, 0}, {165, 255, 40, 0}, {255, 255, 255, 255}};
  for (int s = 0; s < 7; s++) for (int v = stop[s][0]; v <= stop[s + 1][0]; v++) {
    float f = (float)(v - stop[s][0]) / (stop[s + 1][0] - stop[s][0]); int c[3];
    for (int k = 0; k < 3; k++) c[k] = stop[s][k + 1] + f * (stop[s + 1][k + 1] - stop[s][k + 1]);
    palette[v] = ((c[0] & 0xF8) << 8) | ((c[1] & 0xFC) << 3) | (c[2] >> 3);
  }
}

// ---- CW tuning aid: a dashed line at 700 Hz. Turn the dial until the signal sits on it. ----
static bool zoomed = false;                                        // CW zoom: columns cover 300-1100 Hz
static int hzToPx(int hz) { return zoomed ? (hz - 300) * (NCOL * COL_PX) / 800 : (int)(hz / 35.1f * COL_PX); }
static void tuneLine(int x0, int y, int h, uint16_t c) { for (int d = 0; d < h; d += 8) gfx->fillRect(x0 + hzToPx(700), y + d, 2, d + 5 <= h ? 5 : h - d, c); }

// ---- values shared by the pages ----
struct View { char st[40], fq[16], utc[24]; const char *mode, *rxtx; int sm; bool live, audioOn; };

static View makeView(const Live &L) {
  View v; v.mode = "--"; v.rxtx = "--"; v.sm = 0; v.live = L.link == 4; v.audioOn = L.link == 4 && L.audioLive;
  strcpy(v.fq, "--.---.--"); strcpy(v.utc, "UTC --:--:--Z");
  if (L.link == 0) strcpy(v.st, "NO WI-FI CFG");
  else if (L.link != 4) snprintf(v.st, sizeof v.st, "NO LINK: %s", L.link == 1 ? "Wi-Fi" : L.link == 2 ? "finding Pi" : "no data");
  else {
    bool isLive = strcmp(L.source, "live") == 0;
    snprintf(v.st, sizeof v.st, "%s", !isLive ? "SIM DATA" : L.audioLive ? "LIVE AUDIO" : "AUDIO IDLE");
    uint32_t f = L.freqHz; if (L.haveFreq) snprintf(v.fq, sizeof v.fq, "%u.%03u.%02u", (unsigned)(f / 1000000), (unsigned)(f / 1000 % 1000), (unsigned)(f % 1000 / 10));
    v.mode = L.mode; v.rxtx = L.rxtx;
    if (L.haveEst && L.audioLive) { v.sm = (int)lroundf(L.sEst); v.sm = v.sm < 0 ? 0 : v.sm > 9 ? 9 : v.sm; }   // S~ = ESTIMATE from audio level
    if (L.haveUtc) { uint32_t t = (L.utcSod + (millis() - L.utcAtMs) / 1000) % 86400; snprintf(v.utc, sizeof v.utc, "UTC %02u:%02u:%02uZ", (unsigned)(t / 3600), (unsigned)(t / 60 % 60), (unsigned)(t % 60)); }
  }
  return v;
}

// history keeps filling whichever page is showing
static void updateData(const Live &L, const View &v) {
  if (L.specNew && v.audioOn) { memmove(wf[1], wf[0], (HIST - 1) * NCOL); memcpy(wf[0], L.spec, NCOL); }
  for (int c = 0; c < NCOL; c++) {
    int val = v.audioOn ? wf[0][c] : 0; int dec = (int)(spec[c] * 0.8f); spec[c] = val > dec ? val : dec;
    int p = (int)peakHold[c] - 3; peakHold[c] = spec[c] > p ? spec[c] : (p < 0 ? 0 : p);
  }
}

static void drawTabs() {
  static const char *names[PG_COUNT] = {"MAIN", "CW", "COLOR", "GPS"};
  gfx->fillRect(4, 712, W - 8, 82, BG);
  gfx->drawFastHLine(4, 712, W - 8, FG);
  for (int i = 0; i < PG_COUNT; i++) {
    int x = 6 + i * 118; bool on = i == page;
    if (on) gfx->fillRect(x, 718, 114, 70, FG); else gfx->drawRect(x, 718, 114, 70, FG);
    text(x + 57 - 9 * (int)strlen(names[i]), 741, names[i], 3, on ? BG : FG);
  }
}

static void gpsText(const Live &L, char *out, size_t n) {
  strlcpy(out, "GPS --", n);
  if (L.link == 4 && L.gpsKnown) { if (L.gpsLive) snprintf(out, n, "GPS %s %ds %s", L.gpsFix >= 3 ? "3D" : "2D", L.gpsSats, L.grid); else snprintf(out, n, "GPS no fix %ds", L.gpsSats); }
}

static void drawDiag(const Live &L, int y) {
  char b[64];
  if (!L.haveDiag || millis() - L.diagAtMs > 15000) { text(14, y, "no diagnostics data", 2); return; }
  snprintf(b, sizeof b, "PI POWER   %s", L.powerOk ? "OK" : "LOW VOLTAGE!"); text(14, y, b, 2); y += 26;
  snprintf(b, sizeof b, "CPU %.0fC   LOAD %.1f", L.cpuC, L.load1); text(14, y, b, 2); y += 26;
  snprintf(b, sizeof b, "BLUETOOTH  %s", !L.btKnown ? "--" : L.bt ? "RADIO LINK UP" : "DOWN"); text(14, y, b, 2); y += 26;
  snprintf(b, sizeof b, "WI-FI %d dBm  %.18s", L.rssi, L.ssid); text(14, y, b, 2); y += 26;
  if (L.clockKnown) snprintf(b, sizeof b, "CLOCK  %s %+.1f ms", L.clockSynced ? "SYNCED" : "UNSYNCED", L.clockOffMs); else strcpy(b, "CLOCK  --");
  text(14, y, b, 2); y += 26;
  snprintf(b, sizeof b, "JTDX %s  RIGCTLD %s", L.appJtdx ? "ON" : "off", L.appRigctld ? "ON" : "off"); text(14, y, b, 2); y += 26;
  snprintf(b, sizeof b, "FLDIGI %s  PAT %s", L.appFldigi ? "ON" : "off", L.appPat ? "ON" : "off"); text(14, y, b, 2);
}

// strongest tone between 300 and 1200 Hz, 0 if nothing stands clearly (about 10 dB) above the noise
static int tonePeakHz(const View &v) {
  static float avg[NCOL];
  const int from = zoomed ? 0 : 9, to = zoomed ? NCOL : 35;
  int best = from;
  for (int c = from; c < to; c++) { avg[c] = v.audioOn ? avg[c] * 0.8f + wf[0][c] * 0.2f : 0; if (avg[c] > avg[best]) best = c; }
  return avg[best] >= 100 ? (int)(zoomed ? 300.0f + (best + 0.5f) * 800.0f / NCOL : (best + 0.5f) * 35.1f) : 0;
}

// ---------------- MAIN ----------------
static void mainStatic() {
  gfx->fillScreen(BG);
  gfx->drawRect(4, 4, W - 8, H - 8, FG);
  gfx->drawFastHLine(4, 60, W - 8, FG);
  gfx->drawFastHLine(4, 250, W - 8, FG);
  gfx->drawFastHLine(4, 300, W - 8, FG);
  gfx->drawFastHLine(8, SP_BASE + 1, NCOL * COL_PX, FG);
  for (int i = 0; i < 4; i++) { int hz = zoomed ? 300 + i * 200 : i * 1000; int x = 8 + hzToPx(hz); gfx->drawFastVLine(x, SP_BASE + 1, 6, FG);
    char t[8]; if (zoomed) snprintf(t, sizeof t, "%d", hz); else snprintf(t, sizeof t, i ? "%dk" : "%d", i); text(x + 2, SP_BASE + 8, t, 2); }
  text(436, SP_BASE + 8, "Hz", 2);
  gfx->drawFastHLine(4, WF_Y + WF_ROWS * ROW_PX + 6, W - 8, FG);
}

static void mainDraw(const Live &L, const View &v) {
  char b[64];
  gfx->fillRect(10, 10, W - 20, 44, BG); text(14, 14, "VFO A", 3); text(W - 14 - 12 * (int)strlen(v.st), 22, v.st, 2);
  gfx->fillRect(10, 66, W - 20, 180, BG);
  text(14, 80, v.fq, 8);
  text(14, 170, v.mode, 5); text(330, 170, v.rxtx, 5);
  gfx->fillRect(10, 256, W - 20, 40, BG);
  text(14, 262, "S~", 3);
  for (int i = 0; i < 9; i++) { int x = 54 + i * 46; if (i < v.sm) gfx->fillRect(x, 262, 40, 24, FG); else gfx->drawRect(x, 262, 40, 24, DIM); }

  bool wantPanel = v.live && !v.audioOn;
  if (panelShown && !wantPanel) { mainStatic(); panelShown = false; redrawAll = true; return; }
  if (wantPanel) {
    panelShown = true;
    gfx->fillRect(8, 303, W - 16, 263, BG);
    text(14, 312, "AUDIO IDLE - no app recording", 2);
    drawDiag(L, 342);
  } else {
    gfx->fillRect(8, SP_TOP, NCOL * COL_PX, SP_H, BG);
    for (int c = 0; c < NCOL; c++) { int h = spec[c] * (SP_H - 2) / 255; if (h < 1) h = 1; gfx->fillRect(8 + c * COL_PX, SP_BASE - h, COL_PX - 1, h, FG); }
    text(330, SP_TOP + 4, zoomed ? "CW ZOOM" : "AUDIO 0-3.3k", 2);
    for (int r = 0; r < WF_ROWS; r++) for (int c = 0; c < NCOL; c++) {
      int x = wf[r][c]; gfx->fillRect(8 + c * COL_PX, WF_Y + r * ROW_PX, COL_PX, ROW_PX, x > 170 ? FG : x > 110 ? 0x3A08 : x > 60 ? DIM : BG);
    }
    tuneLine(8, SP_TOP, SP_H, FG); tuneLine(8, WF_Y, WF_ROWS * ROW_PX, FG);
  }
  gfx->fillRect(10, 570, W - 20, 138, BG);
  text(14, 574, "CW", 2); text(14, 598, v.live ? L.cw : "", 3);
  if (v.live && L.haveDiag) snprintf(b, sizeof b, "PI %s %.0fC  BT %s  WIFI %d", L.powerOk ? "OK" : "LOW-V", L.cpuC, !L.btKnown ? "--" : L.bt ? "UP" : "DOWN", L.rssi);
  else strcpy(b, "PI --  BT --  WIFI --");
  text(14, 650, b, 2);
  gpsText(L, b, sizeof b); text(14, 680, b, 2); text(W - 14 - 12 * (int)strlen(v.utc), 680, v.utc, 2);
}

// ---------------- SCOPE (full colour) ----------------
static void scopeStatic() {
  gfx->fillScreen(FG);
  for (int i = 0; i < 4; i++) { int hz = zoomed ? 300 + i * 200 : i * 1000; int x = 5 + hzToPx(hz); gfx->drawFastVLine(x, 292, 8, SCALE_WHITE);
    char t[8]; if (zoomed) snprintf(t, sizeof t, "%d", hz); else snprintf(t, sizeof t, i ? "%dk" : "%d", i); text(x + 3, 296, t, 2, SCALE_GREY); }
}

static void scopeDraw(const Live &L, const View &v) {
  char b[48];
  gfx->fillRect(0, 0, W, 90, FG);
  text(8, 8, v.fq, 5, SCALE_WHITE);
  snprintf(b, sizeof b, "%s  %s  %s", v.mode, v.rxtx, v.st); text(8, 62, b, 2, 0x07FF);
  gfx->fillRect(0, 90, W, 202, FG);
  for (int g = 1; g < 4; g++) gfx->drawFastHLine(5, 90 + g * 50, NCOL * COL_PX, 0x2104);
  for (int c = 0; c < NCOL; c++) {
    int x = 5 + c * COL_PX, h = spec[c] * 198 / 255;
    for (int y = 0; y < h; y += 4) gfx->fillRect(x, 290 - y - 4, COL_PX - 1, 3, palette[84 + y * 171 / 198]);
    int ph = peakHold[c] * 198 / 255; if (ph > 2) gfx->fillRect(x, 290 - ph, COL_PX - 1, 2, SCALE_WHITE);
  }
  for (int r = 0; r < HIST; r++) for (int c = 0; c < NCOL; c++) gfx->fillRect(5 + c * COL_PX, 318 + r * 4, COL_PX, 4, palette[wf[r][c]]);
  tuneLine(5, 92, 198, SCALE_WHITE); tuneLine(5, 318, HIST * 4, SCALE_WHITE);
  if (v.live && !v.audioOn) text(60, 180, "AUDIO IDLE (Monitor off)", 2, SCALE_WHITE);
}

// ---------------- CW scripts ----------------
// Each character is drawn with its own dits and dahs underneath: dot = dit, bar = dah.
static const int DIT_W = 8, DAH_W = 20, EL_GAP = 4, LETTER_GAP = 12, WORD_GAP = 26, ROW_H = 46;

static int codeWidth(const char *m) { int w = 0; for (int i = 0; m[i]; i++) w += (m[i] == '-' ? DAH_W : DIT_W) + (i ? EL_GAP : 0); return w; }
static int cellWidth(char c) { const char *m = morseOf(c); int w = m ? codeWidth(m) : 0; return w > 18 ? w : 18; }

static int wordWidth(const char *s, int len) {
  if (s[0] == '(') return len * 18;                                   // placeholder like (CALL): text only
  int w = 0; for (int i = 0; i < len; i++) w += cellWidth(s[i]) + (i ? LETTER_GAP : 0); return w;
}

static int drawMorseLine(int y, const char *s) {                       // wraps by word; returns next y
  int x = 16;
  while (*s) {
    int len = 0; while (s[len] && s[len] != ' ') len++;
    int ww = wordWidth(s, len);
    if (x > 16 && x + ww > W - 14) { x = 16; y += ROW_H; }
    if (s[0] == '(') { char t[16]; snprintf(t, sizeof t, "%.*s", len, s); text(x, y + 6, t, 3); x += ww; }
    else for (int i = 0; i < len; i++) {
      const char *m = morseOf(s[i]); int cw = cellWidth(s[i]);
      char ch[2] = {s[i], 0}; text(x + (cw - 15) / 2, y, ch, 3);
      if (m) { int ex = x + (cw - codeWidth(m)) / 2; for (int k = 0; m[k]; k++) { int ew = m[k] == '-' ? DAH_W : DIT_W; gfx->fillRect(ex, y + 28, ew, DIT_W, FG); ex += ew + EL_GAP; } }
      x += cw + (i + 1 < len ? LETTER_GAP : 0);
    }
    x += WORD_GAP; s += len; while (*s == ' ') s++;
  }
  return y + ROW_H;
}

static void cwDraw() {
  const Script &sc = SCRIPTS[scriptNo];
  gfx->fillRect(0, 0, W, 712, BG);
  gfx->drawRect(4, 4, W - 8, H - 8, FG);
  text(14, 16, sc.title, 3);
  char b[48]; snprintf(b, sizeof b, "%d/%d", scriptNo + 1, NSCRIPTS); text(W - 60, 18, b, 2, DIM);
  gfx->drawFastHLine(4, 50, W - 8, FG);
  int y = 58;
  for (int i = 0; i < sc.n; i++) {
    const Step &st = sc.steps[i];
    gfx->drawFastHLine(8, y - 3, W - 16, DIM);
    if (!strncmp(st.who, "YOU", 3)) { gfx->fillRect(8, y, W - 16, 20, FG); text(14, y + 2, st.who, 2, BG); }   // your turn: solid bar
    else text(14, y + 2, st.who, 2);
    y = drawMorseLine(y + 22, st.msg);
  }
  Serial.printf("cw script %d ends at y=%d (limit 686)\n", scriptNo, y);
  text(14, 692, "< tap left: back    tap right: next >", 2, DIM);
}

// live decode under the script (experimental decoder on the Pi)
static void cwDecodeStrip(const Live &L, const View &v) {
  char t[16]; int hz = tonePeakHz(v); if (hz) snprintf(t, sizeof t, "TONE %d", hz); else strcpy(t, "TONE ---");
  gfx->fillRect(262, 12, 138, 30, BG); text(268, 18, t, 2);
  gfx->fillRect(8, 640, W - 16, 46, BG);
  gfx->drawFastHLine(8, 640, W - 16, FG);
  text(14, 656, "RX", 2);
  text(52, 652, !v.live ? "no link" : !v.audioOn ? "audio idle" : L.cw[0] ? L.cw : "listening", 3);
}

// ---------------- DATA ----------------
static void dataDraw(const Live &L, const View &v) {
  char b[64];
  gfx->fillRect(5, 5, W - 10, 706, BG);
  gfx->drawRect(4, 4, W - 8, H - 8, FG);
  text(14, 16, "GPS / DATA", 3); text(W - 14 - 12 * (int)strlen(v.st), 22, v.st, 2);
  gfx->drawFastHLine(4, 52, W - 8, FG);
  text(14, 66, v.utc, 3);
  gpsText(L, b, sizeof b); text(14, 106, b, 3);
  snprintf(b, sizeof b, "%s %s %s", v.fq, v.mode, v.rxtx); text(14, 156, b, 2);
  if (v.audioOn && L.haveEst) snprintf(b, sizeof b, "AUDIO %.0f dBFS   S~ %.1f (est)", L.audioDb, L.sEst); else strcpy(b, "AUDIO --   S~ --");
  text(14, 182, b, 2);
  gfx->drawFastHLine(4, 212, W - 8, FG);
  drawDiag(L, 226);
  gfx->drawFastHLine(4, 408, W - 8, FG);
  text(14, 420, "SCREEN BATTERY", 2);
  if (batt.present) {
    snprintf(b, sizeof b, "%.0f%%   %.2f V", batt.pct, batt.volts); text(14, 448, b, 3);
    snprintf(b, sizeof b, "%s %+.1f %%/hr%s", batt.rate > 1 ? "CHARGING" : batt.rate < -1 ? "ON BATTERY" : "STEADY", batt.rate, batt.pct < 15 ? "  LOW!" : "");
    text(14, 484, b, 2);
  } else text(14, 448, "no fuel gauge detected", 2, DIM);
  gfx->drawFastHLine(4, 514, W - 8, FG);
  text(14, 528, "VOLTS / SWR / PA TEMP: not read", 2, DIM);
  text(14, 554, "(radio CAT is left alone)", 2, DIM);
}

static void goPage(int p) { page = p; redrawAll = true; panelShown = false; Serial.printf("page %d\n", page); }

static void handleInput() {
  int x, y;
  if (touchTap(x, y)) {
    Serial.printf("tap x=%d y=%d\n", x, y);
    if (y >= 700) goPage(constrain((x - 6) / 118, 0, PG_COUNT - 1));
    else if (page == PG_CW) { scriptNo = (scriptNo + (x < W / 2 ? NSCRIPTS - 1 : 1)) % NSCRIPTS; redrawAll = true; }
  }
  while (Serial.available()) {            // bench testing over USB: 1-4 selects a page, n = next script
    char c = Serial.read();
    if (c >= '1' && c <= '4') goPage(c - '1');
    else if (c == 'n') { scriptNo = (scriptNo + 1) % NSCRIPTS; redrawAll = true; }
  }
}

static void drawFrame() {
  Live L = netSnapshot();
  View v = makeView(L);
  if (L.zoom != zoomed) { zoomed = L.zoom; memset(wf, 0, sizeof wf); memset(spec, 0, sizeof spec); memset(peakHold, 0, sizeof peakHold); redrawAll = true; }
  updateData(L, v);
  bool all = redrawAll; redrawAll = false;
  if (all) { if (page == PG_SCOPE) scopeStatic(); else if (page == PG_MAIN) mainStatic(); else gfx->fillScreen(BG); }
  if (page == PG_MAIN) mainDraw(L, v);
  else if (page == PG_SCOPE) scopeDraw(L, v);
  else if (page == PG_CW) { if (all) cwDraw(); cwDecodeStrip(L, v); }
  else dataDraw(L, v);
  if (all) drawTabs();
  if (redrawAll) drawTabs();
}

void setup() {
  Serial.begin(115200);
  Serial.println("Discovery+ display (receive-only: Wi-Fi telemetry from the Pi, no radio control)");
  gfx->begin();
#if BL_PIN >= 0
  pinMode(BL_PIN, OUTPUT); digitalWrite(BL_PIN, HIGH);
#endif
  Serial.printf("size %dx%d rot %d buffered %d\n", gfx->width(), gfx->height(), ROT, (int)gfx->buffered());
  buildPalette();
  touchBegin();
  netBegin();
}

void loop() {
  uint32_t t0 = millis();
  handleInput();
  battPoll();
  drawFrame();
  gfx->flush();
  if (++frameNo % 100 == 0) Serial.printf("page %d frame %lu ms\n", page, (unsigned long)(millis() - t0));
  while (millis() - t0 < 100) { handleInput(); delay(10); }
}
