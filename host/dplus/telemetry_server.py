"""Newline-delimited JSON over TCP, one-way (server -> display). No inbound commands are ever acted on.

Bind rules: loopback is always allowed. Any other address must be a specific private (RFC1918/link-local) address
AND a token must be set; 0.0.0.0 / :: are refused. A client must send "AUTH <token>\\n" within 2 s, then the server
stops reading from it entirely.
"""
import fcntl
import hmac
import ipaddress
import socket
import struct
import threading
import datetime as dt

from . import protocol

AUTH_TIMEOUT_S = 2.0
MAX_AUTH_BYTES = 160


def iface_addr(name):
    """IPv4 address of a network interface (e.g. wlan0), so the bind follows DHCP/hotspot changes."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        packed = fcntl.ioctl(s.fileno(), 0x8915, struct.pack("256s", name.encode()[:15]))  # SIOCGIFADDR
    finally:
        s.close()
    return socket.inet_ntoa(packed[20:24])


def check_bind(host, token):
    if host in ("localhost",):
        return
    ip = ipaddress.ip_address(host)
    if ip.is_loopback:
        return
    if ip.is_unspecified or not (ip.is_private or ip.is_link_local):
        raise ValueError("refusing to bind to %s: only loopback or a specific private address is allowed" % host)
    if not token:
        raise ValueError("a token is required to bind to a non-loopback address")


class TelemetryServer:
    def __init__(self, provider, host="127.0.0.1", port=8765, hz=2.0, max_clients=2, token=None):
        check_bind(host, token)
        self.token = token.encode() if isinstance(token, str) else token
        self.provider, self.hz, self.max_clients = provider, hz, max_clients
        self.sock = socket.create_server((host, port))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.2)
        self.clients = []
        self.lock = threading.Lock()
        self.stop_evt = threading.Event()
        self.threads = [threading.Thread(target=self._accept, daemon=True),
                        threading.Thread(target=self._produce, daemon=True)]

    def start(self):
        for t in self.threads:
            t.start()
        return self

    def _accept(self):
        while not self.stop_evt.is_set():
            try:
                c, _ = self.sock.accept()
            except OSError:
                continue
            with self.lock:
                full = len(self.clients) >= self.max_clients
            if full:
                c.close()
                continue
            threading.Thread(target=self._handshake, args=(c,), daemon=True).start()

    def _handshake(self, c):
        try:
            if self.token:
                c.settimeout(AUTH_TIMEOUT_S)
                buf = b""
                while b"\n" not in buf and len(buf) < MAX_AUTH_BYTES:
                    chunk = c.recv(MAX_AUTH_BYTES - len(buf))
                    if not chunk:
                        raise OSError("closed")
                    buf += chunk
                line = buf.split(b"\n", 1)[0].rstrip(b"\r")
                if not hmac.compare_digest(line, b"AUTH " + self.token):
                    raise OSError("bad token")
            c.settimeout(0.5)            # a slow client is dropped, never blocks the producer
            c.shutdown(socket.SHUT_RD)   # from here on we never read from the client
            with self.lock:
                if len(self.clients) >= self.max_clients:
                    raise OSError("full")
                self.clients.append(c)
        except (OSError, socket.timeout):
            try:
                c.close()
            except OSError:
                pass

    def _produce(self):
        while not self.stop_evt.is_set():
            now = dt.datetime.now(dt.timezone.utc)
            try:
                msgs = self.provider.step(now)
            except Exception:
                msgs = []
            with self.lock:
                snapshot = list(self.clients)
            dead = []
            for c in snapshot:
                try:
                    for m in msgs:
                        c.sendall(protocol.encode(m))
                except OSError:
                    dead.append(c)
            if dead:
                with self.lock:
                    for c in dead:
                        if c in self.clients:
                            self.clients.remove(c)
                        c.close()
            self.stop_evt.wait(1.0 / self.hz)

    def stop(self):
        self.stop_evt.set()
        for t in self.threads:
            t.join(timeout=2)
        with self.lock:
            for c in self.clients:
                c.close()
        self.sock.close()
        self.provider.close()
