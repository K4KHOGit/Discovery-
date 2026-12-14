"""Read-only frequency/mode from fldigi's XML-RPC server (127.0.0.1:7362).
Only 'get' methods are ever called; nothing is written to fldigi or the radio."""
import threading
import time
import xmlrpc.client

METHODS = ("main.get_frequency", "rig.get_mode", "main.get_trx_status")
STALE_S = 4.0


class _Transport(xmlrpc.client.Transport):
    def make_connection(self, host):
        c = super().make_connection(host)
        c.timeout = 1.0                     # never let a hung fldigi stall the poller
        return c


class FldigiClient:
    def __init__(self, url="http://127.0.0.1:7362/RPC2", poll_s=1.0, proxy=None):
        self.proxy = proxy or xmlrpc.client.ServerProxy(url, transport=_Transport())
        self.data, self.at = None, 0.0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(poll_s,), daemon=True)
        self.thread.start()

    def poll_once(self):
        try:
            hz, mode, trx = (getattr(self.proxy, m)() for m in METHODS)
            hz = int(float(hz))
            if hz < 100000:                 # no rig control: fldigi reports only an audio offset
                self.data = None
                return
            self.data = {"dial_hz": hz, "mode": str(mode)[:7], "transmitting": str(trx).lower() == "tx"}
            self.at = time.monotonic()
        except Exception:
            self.data = None

    def _run(self, poll_s):
        while not self.stop.is_set():
            self.poll_once()
            self.stop.wait(poll_s)

    def snapshot(self):
        d = self.data
        return d if d and time.monotonic() - self.at < STALE_S else None

    def close(self):
        self.stop.set()
