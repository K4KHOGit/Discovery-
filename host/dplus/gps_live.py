"""Read-only GPS via gpsd (127.0.0.1:2947). Only subscribes (?WATCH) like gpspipe does; never configures the receiver.
Privacy: exports only fix quality, satellite count and a 6-char Maidenhead grid -- never lat/lon -- to the display link."""
import json
import socket
import threading
import time

WATCH = b'?WATCH={"enable":true,"json":true}\n'


def maidenhead(lat, lon):
    lon += 180.0
    lat += 90.0
    return "%s%s%d%d%s%s" % (chr(65 + int(lon / 20)), chr(65 + int(lat / 10)), int((lon % 20) / 2), int(lat % 10),
                             chr(97 + int((lon % 2) * 12)), chr(97 + int((lat % 1) * 24)))


class GpsClient:
    def __init__(self, host="127.0.0.1", port=2947, clock=time.monotonic, autostart=True):
        self.host, self.port, self.clock = host, port, clock
        self.lock = threading.Lock()
        self.connected = False
        self.fix, self.sats, self.grid, self.t_msg = 0, 0, None, None
        self.stop_evt = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        if autostart:
            self.thread.start()

    def _run(self):
        while not self.stop_evt.is_set():
            try:
                with socket.create_connection((self.host, self.port), timeout=3) as s:
                    s.settimeout(2.0)
                    s.sendall(WATCH)                      # the ONLY thing we ever send
                    with self.lock:
                        self.connected = True
                    buf = b""
                    while not self.stop_evt.is_set():
                        try:
                            chunk = s.recv(4096)
                        except socket.timeout:
                            continue
                        if not chunk:
                            break
                        buf += chunk
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            self.feed(line)
                        buf = buf[-65536:]
            except OSError:
                pass
            with self.lock:
                self.connected = False
            self.stop_evt.wait(3.0)

    def feed(self, line):
        try:
            m = json.loads(line)
        except ValueError:
            return
        c = m.get("class")
        with self.lock:
            if c == "TPV":
                self.fix = int(m.get("mode", 0) or 0)
                lat, lon = m.get("lat"), m.get("lon")
                self.grid = maidenhead(lat, lon) if self.fix >= 2 and isinstance(lat, (int, float)) and isinstance(lon, (int, float)) else None
                self.t_msg = self.clock()
            elif c == "SKY":
                sats = m.get("satellites") or []
                self.sats = int(m["uSat"]) if "uSat" in m else sum(1 for x in sats if x.get("used"))
                self.t_msg = self.clock()

    def snapshot(self):
        """(status, fix, sats, grid, age_s). status: live (fix>=2) | stale (no fix) | error (gpsd unreachable)."""
        with self.lock:
            if not self.connected or self.t_msg is None or self.clock() - self.t_msg > 10:
                return "error", 0, 0, None, None
            age = round(self.clock() - self.t_msg, 1)
            if self.fix >= 2 and self.grid:
                return "live", self.fix, self.sats, self.grid, age
            return "stale", self.fix, self.sats, None, age

    def close(self):
        self.stop_evt.set()
