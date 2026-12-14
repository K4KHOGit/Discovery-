"""Read-only frequency/mode from rigctld (Hamlib's shared radio-control daemon, default 127.0.0.1:4532).
Only 'get' queries (f/m/t) are ever sent; nothing is written to rigctld or the radio. rigctld itself
is the sole holder of the serial port; this just asks it questions other CAT-sharing apps already do."""
import socket
import threading
import time

STALE_S = 4.0
RETRY_S = 60.0      # each failed query can start another Bluetooth connect inside rigctld, so retry rarely


class _Conn:
    """Minimal client for rigctld's plain-text network protocol."""

    def __init__(self, host, port, timeout=20.0):   # opening the radio link takes ~12 s; giving up early strands a rigctld thread
        self.host, self.port, self.timeout = host, port, timeout
        self.sock = None

    def query(self, cmd, nlines=1):
        if self.sock is None:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self.sock.settimeout(self.timeout)
        self.sock.sendall((cmd + "\n").encode("ascii"))
        buf = b""
        while buf.count(b"\n") < nlines:
            chunk = self.sock.recv(256)
            if not chunk:
                raise ConnectionError("rigctld closed the connection")
            buf += chunk
        return buf.decode("ascii", "replace").splitlines()[:nlines]

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


class RigctldClient:
    def __init__(self, host="127.0.0.1", port=4532, poll_s=1.0, conn=None):
        self.conn = conn or _Conn(host, port)
        self.data, self.at = None, 0.0
        self.failed = False
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(poll_s,), daemon=True)
        self.thread.start()

    def poll_once(self):
        self.failed = False
        try:
            hz = int(float(self.conn.query("f")[0]))
            if hz < 100000:                 # rigctld not actually linked to the rig yet
                self.data = None
                return
            mode = self.conn.query("m", nlines=2)[0]
            ptt = self.conn.query("t")[0].strip()
            self.data = {"dial_hz": hz, "mode": str(mode)[:7], "transmitting": ptt == "1"}
            self.at = time.monotonic()
        except Exception:
            self.data, self.failed = None, True
            self.conn.close()

    def _run(self, poll_s):
        while not self.stop.is_set():
            self.poll_once()
            self.stop.wait(RETRY_S if self.failed else poll_s)

    def snapshot(self):
        d = self.data
        return d if d and time.monotonic() - self.at < STALE_S else None

    def close(self):
        self.stop.set()
        self.conn.close()
