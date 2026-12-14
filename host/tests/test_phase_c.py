import datetime as dt
import json
import socket
import struct
import time
import unittest

from dplus import protocol, providers
from dplus.consumer import Consumer
from dplus.telemetry_server import TelemetryServer
from dplus import cli

T0 = dt.datetime(2026, 11, 29, 15, 18, 0, tzinfo=dt.timezone.utc)


def secs(n):
    return T0 + dt.timedelta(seconds=n)


class TestSimulator(unittest.TestCase):
    def test_messages_validate_and_are_labeled_simulation(self):
        p = providers.SimulatedProvider()
        for i in range(20):
            for m in p.step(secs(i)):
                protocol.validate(m)
                self.assertEqual(m["source"], "simulation")
                if m["type"] == "radio_state":
                    for s in m["sources"].values():
                        self.assertNotEqual(s["status"], "live")

    def test_unsupported_telemetry_is_null_not_fabricated(self):
        m = providers.SimulatedProvider().step(T0)[0]
        for k in ("voltage_v", "swr", "pa_temp_c"):
            self.assertIsNone(m[k])
        self.assertEqual(m["sources"]["gps"]["status"], "unsupported")

    def test_deterministic_seed(self):
        a = providers.SimulatedProvider(seed=5).step(T0)
        b = providers.SimulatedProvider(seed=5).step(T0)
        self.assertEqual(a, b)

    def test_sequence_increments(self):
        p = providers.SimulatedProvider()
        seqs = [p.step(secs(i))[0]["sequence"] for i in range(5)]
        self.assertEqual(seqs, [1, 2, 3, 4, 5])

    def test_spectrum_peak_at_tone(self):
        sp = providers.SimulatedProvider().step(T0)[1]
        peak = max(range(len(sp["bins"])), key=lambda i: sp["bins"][i])
        self.assertLess(abs(peak * sp["bin_hz"] - 700.0), sp["bin_hz"])

    def test_audio_dropout_reports_error_and_no_spectrum(self):
        p = providers.SimulatedProvider(drop_audio_every=2)
        out = [p.step(secs(i)) for i in range(6)]
        dropped = [o for o in out if o[0]["audio_online"] is False]
        self.assertTrue(dropped)
        for o in dropped:
            self.assertEqual(len(o), 1)
            self.assertEqual(o[0]["sources"]["audio"]["status"], "error")
            self.assertIsNone(o[0]["cw_text"])

    def test_live_is_audio_only_and_idle_by_default(self):
        prov = providers.make_provider(live=True)          # must not touch audio until another program uses the source
        try:
            self.assertEqual(prov.name, "live")
            self.assertIsNone(prov.proc)
        finally:
            prov.close()


class TestProtocol(unittest.TestCase):
    def good(self):
        return providers.SimulatedProvider().step(T0)[0]

    def test_roundtrip(self):
        m = self.good()
        self.assertEqual(protocol.decode_line(protocol.encode(m)), m)

    def test_rejects_malformed(self):
        bad = []
        m = self.good(); m["version"] = 2; bad.append(m)
        m = self.good(); del m["mode"]; bad.append(m)
        m = self.good(); m["frequency_hz"] = "7030000"; bad.append(m)
        m = self.good(); m["frequency_hz"] = True; bad.append(m)
        m = self.good(); m["cat_online"] = None; bad.append(m)
        m = self.good(); m["rx_tx"] = "XX"; bad.append(m)
        m = self.good(); m["sequence"] = -1; bad.append(m)
        m = self.good(); m["utc"] = "now"; bad.append(m)
        m = self.good(); m["sources"]["cat"]["status"] = "great"; bad.append(m)
        m = self.good(); m["s_meter_db"] = float("nan"); bad.append(m)
        m = self.good(); m["cw_text"] = "A" * 5000; bad.append(m)
        m = self.good(); m["type"] = "set_frequency"; bad.append(m)
        for m in bad:
            with self.assertRaises(ValueError, msg=str(m)[:80]):
                protocol.validate(m)

    def test_rejects_garbage_lines(self):
        for line in (b"", b"not json", b"[]", b"null", b"\xff\xfe", b"{" * 100, b"x" * 20000):
            with self.assertRaises(ValueError):
                protocol.decode_line(line)

    def test_no_mixing_sim_and_live(self):
        m = self.good(); m["source"] = "live"
        with self.assertRaises(ValueError):
            protocol.validate(m)

    def test_spectrum_validation(self):
        sp = providers.SimulatedProvider().step(T0)[1]
        protocol.validate(sp)
        sp["bins"] = []
        with self.assertRaises(ValueError):
            protocol.validate(sp)
        sp["bins"] = [0.0] * 5000
        with self.assertRaises(ValueError):
            protocol.validate(sp)


class TestConsumer(unittest.TestCase):
    def test_stale_marking(self):
        c = Consumer(stale_after_s=3)
        c.feed_line(protocol.encode(providers.SimulatedProvider().step(T0)[0]), T0)
        self.assertEqual(c.view(secs(1))["sources"]["cat"]["status"], "simulated")
        v = c.view(secs(10))
        self.assertEqual(v["sources"]["cat"]["status"], "stale")
        self.assertEqual(v["sources"]["gps"]["status"], "unsupported")  # not relabeled
        self.assertGreaterEqual(v["sources"]["cat"]["age_s"], 10)

    def test_rejects_invalid_and_duplicates_counts_gaps(self):
        p = providers.SimulatedProvider()
        a, b, c3 = (p.step(secs(i))[0] for i in range(3))
        c = Consumer()
        self.assertIsNotNone(c.feed_line(protocol.encode(a), T0))
        self.assertIsNone(c.feed_line(protocol.encode(a), T0))      # duplicate
        self.assertIsNone(c.feed_line(b"junk", T0))
        self.assertIsNotNone(c.feed_line(protocol.encode(c3), T0))  # skipped b -> gap
        self.assertEqual(c.rejected, 2)
        self.assertEqual(c.gaps, 1)

    def test_history_bounded(self):
        p = providers.SimulatedProvider(); c = Consumer(history=10)
        for i in range(100):
            for m in p.step(secs(i)):
                c.feed_line(protocol.encode(m), secs(i))
        self.assertEqual(len(c.spectra), 10)


class TestServer(unittest.TestCase):
    def test_refuses_non_local_bind(self):
        with self.assertRaises(ValueError):
            TelemetryServer(providers.SimulatedProvider(), host="0.0.0.0")

    def _read(self, port, n):
        s = socket.create_connection(("127.0.0.1", port), timeout=3)
        f = s.makefile("rb"); msgs = [protocol.decode_line(f.readline()) for _ in range(n)]
        return s, msgs

    def test_streams_valid_messages_and_ignores_input(self):
        srv = TelemetryServer(providers.SimulatedProvider(), port=0, hz=50).start()
        try:
            s, msgs = self._read(srv.port, 6)
            self.assertTrue(any(m["type"] == "spectrum" for m in msgs))
            s.sendall(b'{"cmd":"set_freq","hz":14000000}\n')  # must have no effect
            time.sleep(0.1)
            self.assertEqual(srv.provider.freq, 7030000)
            s.close()
        finally:
            srv.stop()

    def test_client_disconnect_and_reconnect(self):
        srv = TelemetryServer(providers.SimulatedProvider(), port=0, hz=50).start()
        try:
            s, _ = self._read(srv.port, 2); s.close()
            time.sleep(0.2)
            s2, msgs = self._read(srv.port, 2)
            self.assertEqual(len(msgs), 2); s2.close()
        finally:
            srv.stop()

    def test_graceful_stop(self):
        srv = TelemetryServer(providers.SimulatedProvider(), port=0, hz=50).start()
        t0 = time.time(); srv.stop()
        self.assertLess(time.time() - t0, 3)


class TestDashboard(unittest.TestCase):
    def test_na_rendering(self):
        p = providers.SimulatedProvider(); c = Consumer()
        for m in p.step(T0):
            c.feed_line(protocol.encode(m), T0)
        out = cli.render_dashboard(c.view(T0), c.spectra[-1])
        self.assertIn("V N/A", out); self.assertIn("SWR N/A", out)
        self.assertIn("7.030.00", out); self.assertIn("[SIMULATION]", out)

    def test_freq_format(self):
        self.assertEqual(cli.fmt_freq(14074000), "14.074.00")
        self.assertEqual(cli.fmt_freq(None), "N/A")


if __name__ == "__main__":
    unittest.main()


class TestTokenAndBind(unittest.TestCase):
    def test_refuses_wildcard_and_public(self):
        from dplus.telemetry_server import check_bind
        for h in ("0.0.0.0", "::", "8.8.8.8"):
            with self.assertRaises(ValueError):
                check_bind(h, "x" * 20)

    def test_lan_requires_token(self):
        from dplus.telemetry_server import check_bind
        with self.assertRaises(ValueError):
            check_bind("192.168.1.10", None)
        check_bind("192.168.1.10", "x" * 20)
        check_bind("127.0.0.1", None)

    def test_auth_flow(self):
        import socket
        from dplus.telemetry_server import TelemetryServer
        from dplus import providers
        tok = "t" * 24
        srv = TelemetryServer(providers.make_provider(live=False, seed=1), port=0, hz=20, token=tok).start()
        try:
            good = socket.create_connection(("127.0.0.1", srv.port), timeout=3)
            good.sendall(("AUTH " + tok + "\n").encode())
            good.settimeout(3)
            self.assertTrue(good.recv(4096).startswith(b"{"))
            bad = socket.create_connection(("127.0.0.1", srv.port), timeout=3)
            bad.sendall(b"AUTH wrong\n")
            bad.settimeout(3)
            self.assertEqual(bad.recv(4096), b"")   # closed, no data
            good.close(); bad.close()
        finally:
            srv.stop()


class TestLiveAudio(unittest.TestCase):
    def _tone(self, hz, n=48000, amp=0.5):
        import numpy as np
        t = np.arange(n) / 48000.0
        return (amp * np.sin(2 * np.pi * hz * t)).astype("<f4").tobytes()

    def test_spectrum_peak_and_level(self):
        import numpy as np
        from dplus.audio_live import spectrum_db, NFFT
        x = np.frombuffer(self._tone(700, NFFT), dtype="<f4")
        db = spectrum_db(x)
        self.assertEqual(len(db), 128)
        self.assertIn(int(np.argmax(db)), (21, 22, 23))        # 700 Hz / 31.25 = 22.4
        self.assertAlmostEqual(float(db.max()), -6.0, delta=1.5)  # 0.5 amplitude = -6 dBFS

    def test_never_attaches_when_idle_and_detaches(self):
        import io, datetime as dt
        from dplus.audio_live import AudioLiveProvider
        state = {"others": False, "opened": 0}

        class FakeProc:
            def __init__(s):
                s.stdout = io.BytesIO(TestLiveAudio._tone(None, 700, 48000)); s.dead = False
            def poll(s): return 0 if s.dead else None
            def terminate(s): s.dead = True
            def wait(s, timeout=None): pass
            def kill(s): s.dead = True

        def opener():
            state["opened"] += 1
            return FakeProc()
        t = [0.0]
        p = AudioLiveProvider(probe=lambda: state["others"], opener=opener, clock=lambda: t[0], jtdx=None, gps=None, diag=None)
        now = dt.datetime.now(dt.timezone.utc)
        for _ in range(3):
            t[0] += 1.5; msgs = p.step(now)
        self.assertEqual(state["opened"], 0)                   # idle: we must NOT open the source
        self.assertEqual(len(msgs), 1); self.assertFalse(msgs[0]["audio_online"])
        self.assertIsNone(msgs[0]["frequency_hz"])             # no CAT: null, not invented
        state["others"] = True
        t[0] += 1.5; p.step(now); time.sleep(0.2); t[0] += 0.1
        msgs = p.step(now)
        self.assertEqual(state["opened"], 1)
        self.assertEqual(msgs[0]["sources"]["audio"]["status"], "live")
        self.assertTrue(any(m["type"] == "spectrum" for m in msgs))
        for m in msgs: protocol.validate(m)
        state["others"] = False
        t[0] += 1.5; msgs = p.step(now)
        self.assertIsNone(p.proc)                              # detached once the other program left
        p.close()


class TestProbeParsing(unittest.TestCase):
    def _run(self, corked):
        from types import SimpleNamespace as NS
        def run(cmd, **k):
            if cmd[:4] == ["pactl", "list", "short", "sources"]:
                return NS(stdout="104\tbluez_input.X\tPipeWire\tfloat32le 1ch 48000Hz\tRUNNING\n")
            return NS(stdout='Source Output #1\n\tSource: 104\n\tCorked: %s\n\tProperties:\n\t\tapplication.name = "QtPulseAudio:1"\n'
                              'Source Output #2\n\tSource: 104\n\tCorked: no\n\tProperties:\n\t\tapplication.name = "dplus-audio"\n' % corked)
        from dplus.audio_live import other_clients_on_source
        return other_clients_on_source("bluez_input.X", run=run)

    def test_corked_other_does_not_count(self):
        self.assertFalse(self._run("yes"))     # only our own uncorked stream + a paused JTDX -> do not attach/hold

    def test_active_other_counts(self):
        self.assertTrue(self._run("no"))


class TestJtdxUdp(unittest.TestCase):
    @staticmethod
    def _s(t):
        b = t.encode(); return struct.pack(">I", len(b)) + b

    def _status(self, hz=14074000, mode="FT8", tx=False):
        return (struct.pack(">III", 0xADBCCBDA, 2, 1) + self._s("JTDX") + struct.pack(">Q", hz) + self._s(mode)
                + self._s("K1ABC") + self._s("-10") + self._s("FT8") + struct.pack(">BB", 1, 1 if tx else 0) + b"\x00" * 30)

    def test_parse_status(self):
        from dplus.jtdx_udp import parse
        k, d = parse(self._status())
        self.assertEqual((k, d["dial_hz"], d["mode"], d["transmitting"]), ("status", 14074000, "FT8", False))
        self.assertTrue(parse(self._status(tx=True))[1]["transmitting"])

    def test_garbage_is_ignored(self):
        from dplus.jtdx_udp import parse
        for g in (b"", b"hello", b"\xad\xbc\xcb\xda" + b"\x00" * 3, struct.pack(">III", 0xADBCCBDA, 2, 1) + b"\xff\xff\xff\x00"):
            self.assertIsNone(parse(g))

    def test_listener_freshness_close_and_provider(self):
        from dplus.jtdx_udp import JtdxListener
        t = [100.0]
        L = JtdxListener(port=0, clock=lambda: t[0])
        try:
            self.assertEqual(L.snapshot()[0], None)
            L.feed(self._status())
            self.assertEqual(L.snapshot()[0]["dial_hz"], 14074000)
            t[0] += 60; self.assertIsNone(L.snapshot()[0])                     # silent too long -> gone
            L.feed(self._status()); L.feed(struct.pack(">III", 0xADBCCBDA, 2, 6) + self._s("JTDX"))
            self.assertIsNone(L.snapshot()[0])                                 # Close message
            L.feed(self._status(7074000, "FT4"))
            from dplus.audio_live import AudioLiveProvider
            p = AudioLiveProvider(probe=lambda: False, jtdx=L, gps=None, diag=None)
            m = p.step(dt.datetime.now(dt.timezone.utc))[0]
            protocol.validate(m)
            self.assertEqual((m["frequency_hz"], m["mode"], m["rx_tx"]), (7074000, "FT4", "RX"))
            self.assertEqual(m["sources"]["jtdx"]["status"], "live")
            self.assertIsNone(m["s_meter_db"])                                 # S-meter still unsupported
        finally:
            L.close()


class TestGps(unittest.TestCase):
    def test_maidenhead(self):
        from dplus.gps_live import maidenhead
        self.assertEqual(maidenhead(48.15, 11.60)[:4], "JN58")
        self.assertEqual(maidenhead(51.5, -0.12)[:4], "IO91")
        self.assertEqual(len(maidenhead(0.0, 0.0)), 6)

    def test_snapshot_states_and_no_coordinates_exported(self):
        from dplus.gps_live import GpsClient
        t = [0.0]
        g = GpsClient(clock=lambda: t[0], autostart=False)
        self.assertEqual(g.snapshot()[0], "error")                 # not connected
        g.connected = True
        g.feed(b'{"class":"TPV","mode":1}'); g.feed(b'{"class":"SKY","uSat":0,"satellites":[]}')
        self.assertEqual(g.snapshot()[:3], ("stale", 1, 0))        # connected, no fix
        g.feed(b'{"class":"TPV","mode":3,"lat":48.15,"lon":11.60}'); g.feed(b'{"class":"SKY","uSat":8}')
        st, fx, ns, grid, age = g.snapshot()
        self.assertEqual((st, fx, ns, grid[:4]), ("live", 3, 8, "JN58"))
        g.feed(b"not json")                                         # garbage ignored
        t[0] += 30; self.assertEqual(g.snapshot()[0], "error")      # silent gpsd -> error, not stale data

    def test_provider_carries_grid_not_latlon(self):
        from dplus.gps_live import GpsClient
        from dplus.audio_live import AudioLiveProvider
        g = GpsClient(autostart=False); g.connected = True; g.t_msg = g.clock()
        g.feed(b'{"class":"TPV","mode":3,"lat":48.15,"lon":11.60}')
        p = AudioLiveProvider(probe=lambda: False, jtdx=None, gps=g, diag=None)
        m = p.step(dt.datetime.now(dt.timezone.utc))[0]
        protocol.validate(m)
        self.assertEqual(m["gps_fix"], 3); self.assertEqual(m["sources"]["gps"]["status"], "live")
        self.assertNotIn("48.15", protocol.encode(m).decode())
        self.assertNotIn("11.6", protocol.encode(m).decode())


class TestDiagAndEstimate(unittest.TestCase):
    def test_probe_parsing_and_no_invention(self):
        from dplus.diag import probe
        outs = {"vcgencmd": "throttled=0x0\n", "bluetoothctl": "Device DC:0D\n\tConnected: yes\n",
                "chronyc": "Leap status     : Normal\nSystem time     : 0.000123456 seconds slow of NTP time\n",
                "pgrep": "123\n"}
        r = lambda cmd, timeout=3: outs[cmd[0]] if not (cmd[0] == "pgrep" and cmd[2] in ("pat", "fldigi")) else ""
        files = {"/sys/class/thermal/thermal_zone0/temp": "51234\n", "/proc/loadavg": "0.52 0.4 0.3 1/200 99\n", "/proc/uptime": "1234.5 100\n"}
        d = probe(run=r, read=lambda p: files[p])
        self.assertEqual((d["pi_power_ok"], d["cpu_temp_c"], d["bt_connected"], d["clock_synced"]), (True, 51.2, True, True))
        self.assertAlmostEqual(d["clock_offset_ms"], -0.12, places=2)
        self.assertEqual(d["apps"], {"jtdx": True, "rigctld": True, "fldigi": False, "pat": False})
        bad = probe(run=lambda c, timeout=3: "", read=lambda p: (_ for _ in ()).throw(OSError()))
        self.assertIsNone(bad["pi_power_ok"]); self.assertIsNone(bad["cpu_temp_c"]); self.assertIsNone(bad["bt_connected"])
        under = probe(run=lambda c, timeout=3: "throttled=0x50005\n" if c[0] == "vcgencmd" else "", read=lambda p: "0")
        self.assertFalse(under["pi_power_ok"])

    def test_s_estimate(self):
        from dplus.audio_live import s_estimate, peak_excess_db
        import numpy as np
        self.assertEqual(s_estimate(7.0), 0.0)                       # noise only reads 0
        self.assertAlmostEqual(s_estimate(8.0 + 3.5 * 4), 4.0)       # 22 dB over median (typical loud FT8) -> ~S4
        self.assertEqual(s_estimate(80.0), 9.0)                      # clamped
        flat = np.full(128, -60.0); tone = flat.copy(); tone[22] = -30.0
        self.assertAlmostEqual(peak_excess_db(flat), 0.0)
        self.assertAlmostEqual(peak_excess_db(tone), 30.0)           # narrow signal is visible although total power barely moves

    def test_provider_emits_valid_diagnostics_and_estimate(self):
        from dplus.diag import DiagCollector
        from dplus.audio_live import AudioLiveProvider
        dc = DiagCollector(probe_fn=lambda: {"pi_power_ok": True, "pi_throttled": "0x0", "cpu_temp_c": 50.0, "load1": 0.1,
                                             "uptime_s": 10.0, "bt_connected": True, "clock_synced": True,
                                             "clock_offset_ms": 0.1, "apps": {"jtdx": True}}, autostart=False)
        dc.data = dc.probe_fn()
        p = AudioLiveProvider(probe=lambda: False, jtdx=None, gps=None, diag=dc)
        out = p.step(dt.datetime.now(dt.timezone.utc))
        self.assertEqual([m["type"] for m in out], ["radio_state", "diagnostics"])
        for m in out: protocol.validate(m)
        self.assertIsNone(out[0]["s_est_units"])                    # idle: no estimate


class TestCwGate(unittest.TestCase):
    def test_gate_needs_mode_and_standard_dial(self):
        from dplus.audio_live import on_digital_channel as g
        self.assertTrue(g({"mode": "FT8", "dial_hz": 7074000}))
        self.assertTrue(g({"mode": "FT4", "dial_hz": 7047500}))
        self.assertFalse(g({"mode": "FT8", "dial_hz": 7030000}))    # retuned to CW segment: decode again
        self.assertFalse(g({"mode": "JT65", "dial_hz": 7074000}))
        self.assertFalse(g(None))                                    # no JTDX info: decode
