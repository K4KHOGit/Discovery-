// Copy to secrets.h (git-ignored) and fill in. Networks are tried in order; entries whose
// password is still "CHANGE_ME" are skipped. The ESP32-S3 is 2.4 GHz only.
#pragma once
struct NetCred { const char *ssid; const char *pass; };
static const NetCred NETS[] = {
  {"YOUR_HOME_WIFI", "CHANGE_ME"},      // home (2.4 GHz side)
  {"YOUR_PHONE_HOTSPOT", "CHANGE_ME"},  // phone hotspot (set to 2.4 GHz / "maximize compatibility")
  {"DiscoveryPlus", "CHANGE_ME"},       // the Pi's own fallback hotspot
};
static const char *PI_MDNS_NAME = "YOUR_PI_HOSTNAME";   // resolves <name>.local
static const char *PI_IP_FALLBACK = "0.0.0.0";
static const uint16_t PI_PORT = 8765;
static const char *TOKEN = "CHANGE_ME";
