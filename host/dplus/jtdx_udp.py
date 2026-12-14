"""Passive listener for JTDX/WSJT-X UDP status broadcasts (dial frequency, mode, TX state). RECEIVE-ONLY.

Binds 127.0.0.1 only and never sends a datagram (the protocol has reply messages that could control the app;
we do not implement them). No CAT, no serial port, nothing touches the radio.
Wire format: Qt QDataStream big-endian: magic 0xADBCCBDA, schema, type, id(utf8 string), then type-specific fields.
"""
import socket
import struct
import threading
import time

MAGIC = 0xADBCCBDA
STALE_AFTER_S = 45.0          # JTDX heartbeats every ~15 s; silent for 3 beats => treat as gone


class _R:
    def __init__(self, b):
        self.b, self.i = b, 0

    def take(self, fmt):
        n = struct.calcsize(fmt)
        if self.i + n > len(self.b):
            raise ValueError("short packet")
        v = struct.unpack_from(">" + fmt, self.b, self.i)[0]
        self.i += n
        return v

    def string(self):
        n = self.take("I")
        if n == 0xFFFFFFFF:
            return None
        if self.i + n > len(self.b) or n > 4096:
            raise ValueError("bad string")
        s = self.b[self.i:self.i + n].decode("utf-8", "replace")
        self.i += n
        return s


def parse(datagram):
    """Returns ('status', dict) | ('heartbeat', {}) | ('close', {}) | None (anything else / malformed)."""
    try:
        r = _R(datagram)
        if r.take("I") != MAGIC:
            return None
        r.take("I")                       # schema
        typ = r.take("I")
        r.string()                        # client id
        if typ == 0:
            return ("heartbeat", {})
        if typ == 6:
            return ("close", {})
        if typ == 1:
            d = {"dial_hz": r.take("Q"), "mode": r.string()}
            r.string(); r.string(); r.string()           # dx call, report, tx mode
            r.take("B"); d["transmitting"] = bool(r.take("B"))   # tx enabled, transmitting
            return ("status", d)
    except (ValueError, struct.error):
        return None
    return None


class JtdxListener:
    def __init__(self, port=2237, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.status, self.t_status, self.t_any = None, None, None
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", port))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.3)
        self.stop_evt = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stop_evt.is_set():
            try:
                data, _ = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                return
            self.feed(data)

    def feed(self, data):
        p = parse(data)
        if p is None:
            return
        kind, d = p
        now = self.clock()
        with self.lock:
            if kind == "close":
                self.status = self.t_status = self.t_any = None
            else:
                self.t_any = now
                if kind == "status":
                    self.status, self.t_status = d, now

    def snapshot(self):
        """(status dict or None, age_s or None). None status when never seen, closed, or silent too long."""
        with self.lock:
            if self.t_any is None or self.clock() - self.t_any > STALE_AFTER_S:
                return None, (None if self.t_any is None else round(self.clock() - self.t_any, 1))
            return self.status, round(self.clock() - self.t_any, 1)

    def close(self):
        self.stop_evt.set()
        self.thread.join(timeout=1)
        self.sock.close()
