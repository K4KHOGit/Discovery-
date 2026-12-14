"""Read-only system/link diagnostics for the Pi side. Every probe is a passive query; nothing here opens the radio port,
writes to a device, or changes any setting. Runs in a background thread so a slow command never stalls the stream."""
import os
import re
import subprocess
import threading
import time

BT_MAC = os.environ.get("DPLUS_BT_MAC", "00:00:00:00:00:00")   # your Link500MP classic Bluetooth address
APPS = {"jtdx": "jtdx", "rigctld": "rigctld", "fldigi": "fldigi", "pat": "pat"}     # label -> exact process name


def _run(cmd, timeout=3):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def probe(run=_run, read=lambda p: open(p).read()):
    """One snapshot dict of DIAG_FIELDS values. Missing/failed probes are None (never invented)."""
    d = {k: None for k in ("pi_power_ok", "pi_throttled", "cpu_temp_c", "load1", "uptime_s", "bt_connected",
                           "clock_synced", "clock_offset_ms", "apps")}
    m = re.search(r"throttled=(0x[0-9a-fA-F]+)", run(["vcgencmd", "get_throttled"]))
    if m:
        d["pi_throttled"] = m.group(1)
        d["pi_power_ok"] = (int(m.group(1), 16) & 0x50005) == 0     # under-voltage / throttled, now or since boot
    try:
        d["cpu_temp_c"] = round(int(read("/sys/class/thermal/thermal_zone0/temp").strip()) / 1000.0, 1)
        d["load1"] = float(read("/proc/loadavg").split()[0])
        d["uptime_s"] = float(read("/proc/uptime").split()[0])
    except (OSError, ValueError, IndexError):
        pass
    out = run(["bluetoothctl", "info", BT_MAC])                    # read-only query of BlueZ's cached device state
    if "Device" in out:
        d["bt_connected"] = "Connected: yes" in out
    out = run(["chronyc", "tracking"])
    m = re.search(r"Leap status\s*:\s*(\w+)", out)
    if m:
        d["clock_synced"] = m.group(1) == "Normal"
    m = re.search(r"System time\s*:\s*([\d.]+) seconds (fast|slow)", out)
    if m:
        d["clock_offset_ms"] = round(float(m.group(1)) * 1000 * (1 if m.group(2) == "fast" else -1), 2)
    apps = {}
    for label, name in APPS.items():
        apps[label] = run(["pgrep", "-x", name]).strip() != ""
    d["apps"] = apps
    return d


class DiagCollector:
    def __init__(self, interval=5.0, probe_fn=probe, autostart=True):
        self.interval, self.probe_fn = interval, probe_fn
        self.lock = threading.Lock()
        self.data, self.t = None, None
        self.stop_evt = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        if autostart:
            self.thread.start()

    def _run(self):
        while not self.stop_evt.is_set():
            try:
                d = self.probe_fn()
            except Exception:
                d = None
            with self.lock:
                self.data, self.t = d, time.monotonic()
            self.stop_evt.wait(self.interval)

    def snapshot(self):
        with self.lock:
            return None if self.data is None else dict(self.data)

    def close(self):
        self.stop_evt.set()
