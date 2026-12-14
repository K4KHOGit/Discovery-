#include "net.h"
#include <WiFi.h>
#include <ESPmDNS.h>
#include <ArduinoJson.h>
#include <algorithm>
#include "secrets.h"

static Live g;
static SemaphoreHandle_t mtx;
static char line[16 * 1024 + 8];

static bool configured(const NetCred &n) { return strcmp(n.pass, "CHANGE_ME") != 0 && strcmp(n.ssid, "YOUR_PHONE_HOTSPOT") != 0 && strcmp(n.ssid, "YOUR_HOME_WIFI") != 0; }
static void setLink(uint8_t l, const char *ssid = nullptr) {
  xSemaphoreTake(mtx, portMAX_DELAY); g.link = l; if (ssid) strlcpy(g.ssid, ssid, sizeof g.ssid); xSemaphoreGive(mtx);
}

static void handle(const char *json) {
  static JsonDocument filter, doc; static bool init = false;
  if (!init) { filter["type"] = true; filter["utc"] = true; filter["source"] = true; filter["frequency_hz"] = true; filter["mode"] = true; filter["filter_hz"] = true;
    filter["rx_tx"] = true; filter["s_meter_db"] = true; filter["voltage_v"] = true; filter["cw_text"] = true;
    filter["bin_hz"] = true; filter["f_start_hz"] = true; filter["bins"] = true; filter["sources"]["audio"]["status"] = true; filter["sources"]["gps"]["status"] = true; filter["gps_fix"] = true; filter["gps_sats"] = true; filter["gps_grid"] = true;
    filter["s_est_units"] = true; filter["audio_level_dbfs"] = true; filter["pi_power_ok"] = true; filter["cpu_temp_c"] = true; filter["load1"] = true;
    filter["bt_connected"] = true; filter["clock_synced"] = true; filter["clock_offset_ms"] = true; filter["apps"] = true; init = true; }
  doc.clear();
  if (deserializeJson(doc, json, DeserializationOption::Filter(filter))) return;
  const char *type = doc["type"] | "";
  xSemaphoreTake(mtx, portMAX_DELAY);
  strlcpy(g.source, doc["source"] | "?", sizeof g.source);
  { const char *u = doc["utc"] | ""; int hh, mm, ss;                       // "YYYY-MM-DDTHH:MM:SSZ"
    if (strlen(u) >= 19 && sscanf(u + 11, "%2d:%2d:%2d", &hh, &mm, &ss) == 3 && hh < 24 && mm < 60 && ss < 61) {
      g.haveUtc = true; g.utcSod = hh * 3600 + mm * 60 + ss; g.utcAtMs = millis(); } }
  if (!strcmp(type, "diagnostics")) {
    g.haveDiag = true; g.diagAtMs = millis(); g.powerOk = doc["pi_power_ok"] | false; g.cpuC = doc["cpu_temp_c"] | -1.0f; g.load1 = doc["load1"] | -1.0f;
    g.btKnown = !doc["bt_connected"].isNull(); g.bt = doc["bt_connected"] | false;
    g.clockKnown = !doc["clock_synced"].isNull(); g.clockSynced = doc["clock_synced"] | false; g.clockOffMs = doc["clock_offset_ms"] | 0.0f;
    g.appJtdx = doc["apps"]["jtdx"] | false; g.appRigctld = doc["apps"]["rigctld"] | false;
    g.appFldigi = doc["apps"]["fldigi"] | false; g.appPat = doc["apps"]["pat"] | false;
  } else if (!strcmp(type, "radio_state")) {
    g.haveEst = !doc["s_est_units"].isNull(); g.sEst = doc["s_est_units"] | 0.0f; g.audioDb = doc["audio_level_dbfs"] | -120.0f;
    g.haveState = true; g.lastStateMs = millis(); g.haveFreq = !doc["frequency_hz"].isNull(); g.freqHz = doc["frequency_hz"] | 0u;
    g.audioLive = !strcmp(doc["sources"]["audio"]["status"] | "", "live") || !strcmp(doc["sources"]["audio"]["status"] | "", "simulated");
    { const char *gs = doc["sources"]["gps"]["status"] | ""; g.gpsKnown = strcmp(gs, "error") && strcmp(gs, "unsupported") && gs[0];
      g.gpsLive = !strcmp(gs, "live"); g.gpsFix = doc["gps_fix"] | 0; g.gpsSats = doc["gps_sats"] | 0;
      strlcpy(g.grid, doc["gps_grid"] | "", sizeof g.grid); }
    strlcpy(g.mode, doc["mode"] | "--", sizeof g.mode); strlcpy(g.rxtx, doc["rx_tx"] | "--", sizeof g.rxtx); if (doc["mode"].isNull()) strcpy(g.mode, "--");
    g.filterHz = doc["filter_hz"] | 0; g.sdb = doc["s_meter_db"] | -140.0f;
    g.haveVolts = !doc["voltage_v"].isNull(); g.volts = doc["voltage_v"] | 0.0f;
    const char *cw = doc["cw_text"].isNull() ? "--" : (doc["cw_text"] | ""); int n = strlen(cw);   // null = no CW decode now
    strlcpy(g.cw, n > 20 ? cw + n - 20 : cw, sizeof g.cw);                                         // keep the tail
  } else if (!strcmp(type, "spectrum")) {
    JsonArray bins = doc["bins"]; float bhz = doc["bin_hz"] | 31.25f, f0 = doc["f_start_hz"] | 0.0f; int nb = bins.size();
    if (nb > 0 && bhz > 0) {
      // A noise floor per column, so the radio's own filter shape (narrow CW filter) is flattened out and only
      // signals standing above their local noise light up. A steady carrier fades into the floor after a minute or so.
      static float fl[94], m[94], tmp[94]; static bool have = false; static int lowFrames = 0;
      bool zoom = g.mode[0] == 'C' && g.mode[1] == 'W';        // CW / CWR: show only the part the CW filter passes
      if (zoom != g.zoom) { g.zoom = zoom; have = false; }
      for (int c = 0; c < 94; c++) {
        if (zoom) {                                             // 300..1100 Hz, interpolated between the Pi's bins
          float x = (300.0f + (c + 0.5f) * (800.0f / 94.0f) - f0) / bhz; int i = (int)x; float t = x - i;
          if (i < 0) { i = 0; t = 0; } if (i > nb - 2) { i = nb - 2; t = 1; }
          float v0 = bins[i] | -200.0f, v1 = bins[i + 1] | -200.0f; m[c] = v0 + (v1 - v0) * t;
        } else {                                                // column c covers c*35.1 .. (c+1)*35.1 Hz
          int lo = (int)((c * 35.1f - f0) / bhz), hi = (int)(((c + 1) * 35.1f - f0) / bhz);
          if (lo < 0) lo = 0; if (hi < lo) hi = lo; if (hi >= nb) hi = nb - 1; if (lo >= nb) lo = nb - 1;
          float mx = -200; for (int i = lo; i <= hi; i++) { float v = bins[i] | -200.0f; if (v > mx) mx = v; }
          m[c] = mx;
        }
      }
      for (int c = 0; c < 94; c++) tmp[c] = m[c] - fl[c];
      std::nth_element(tmp, tmp + 47, tmp + 94);
      float jump = tmp[47];                                    // how far the whole spectrum moved from the floor
      lowFrames = jump < -20 ? lowFrames + 1 : 0;              // brief drop = audio dropout; long drop = filter/gain change
      if (!have || jump > 15 || lowFrames > 10) { memcpy(fl, m, sizeof fl); have = true; lowFrames = 0; }
      else if (jump > -20) for (int c = 0; c < 94; c++) fl[c] += m[c] > fl[c] ? 0.10f : -0.15f;
      float top = -999; for (int c = 0; c < 94; c++) if (fl[c] > top) top = fl[c];
      for (int c = 0; c < 94; c++) {                           // floor-6 dB .. floor+34 dB -> 0..255 (noise ~ 15%)
        int v = (int)((m[c] - fl[c] + 6.0f) * 255.0f / 40.0f);
        if (fl[c] < top - 35.0f && m[c] < top - 20.0f) v = 0;  // outside the radio's filter: keep black
        g.spec[c] = v < 0 ? 0 : v > 255 ? 255 : v;
      }
      g.specNew = true; g.lastSpecMs = millis();
    }
  }
  xSemaphoreGive(mtx);
}

static bool findPi(IPAddress &ip) {
  IPAddress r = MDNS.queryHost(PI_MDNS_NAME, 2000);
  if (r != IPAddress((uint32_t)0)) { ip = r; return true; }
  return ip.fromString(PI_IP_FALLBACK);
}

static void session(const NetCred &n) {
  IPAddress ip; setLink(2); findPi(ip);
  WiFiClient c; c.setTimeout(3);
  if (!c.connect(ip, PI_PORT, 4000)) return;
  c.print("AUTH "); c.print(TOKEN); c.print("\n");
  setLink(3); int len = 0; uint32_t last = millis();
  while (c.connected() && WiFi.status() == WL_CONNECTED) {
    while (c.available()) {
      int ch = c.read(); last = millis();
      if (ch == '\n') { line[len] = 0; if (len > 2) handle(line); len = 0; }
      else if (len < (int)sizeof line - 1) line[len++] = (char)ch;
      else len = 0;                                           // overlong line: drop it
    }
    if (millis() - last > 6000) break;                        // silent too long: reconnect
    xSemaphoreTake(mtx, portMAX_DELAY); bool live = g.haveState && millis() - g.lastStateMs < 3000; g.rssi = WiFi.RSSI(); xSemaphoreGive(mtx);
    setLink(live ? 4 : 3);
    vTaskDelay(pdMS_TO_TICKS(20));
  }
  c.stop();
}

static void task(void *) {
  const int N = sizeof NETS / sizeof NETS[0];
  for (;;) {
    bool any = false;
    for (int i = 0; i < N; i++) {
      if (!configured(NETS[i])) continue;
      any = true; setLink(1, NETS[i].ssid);
      WiFi.disconnect(true); WiFi.mode(WIFI_STA); WiFi.begin(NETS[i].ssid, NETS[i].pass);
      uint32_t t0 = millis(); while (WiFi.status() != WL_CONNECTED && millis() - t0 < 12000) vTaskDelay(pdMS_TO_TICKS(200));
      if (WiFi.status() != WL_CONNECTED) continue;
      MDNS.begin("discoveryplus");
      session(NETS[i]);
      MDNS.end();
    }
    if (!any) { setLink(0); vTaskDelay(pdMS_TO_TICKS(5000)); }
    else vTaskDelay(pdMS_TO_TICKS(1000));
  }
}

void netBegin() { mtx = xSemaphoreCreateMutex(); memset(&g, 0, sizeof g); xTaskCreatePinnedToCore(task, "net", 20480, nullptr, 1, nullptr, 0); }

Live netSnapshot() { Live s; xSemaphoreTake(mtx, portMAX_DELAY); s = g; g.specNew = false; xSemaphoreGive(mtx); return s; }
