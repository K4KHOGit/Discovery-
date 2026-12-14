"""Live audio provider (Phase D): FFT of the Link500 receive audio. READ-ONLY, passive.

Safety rules (they exist to protect the working Bluetooth link):
  * We only ever run `pactl list ...` (look) and `parec` (record). Nothing here can write to the radio,
    to rigctld, or to /dev/rfcomm*.
  * We attach to the Bluetooth source ONLY while some OTHER program is actively recording from it (a corked/paused stream does not count), and we detach as soon
    as that stops. If we attached to an idle source we would wake/hold the Bluetooth audio stream ourselves.
  * No CAT: frequency/mode/S-meter/voltage are null ("unsupported"), never invented.
"""
import os
import re
import subprocess
import threading
import time

import numpy as np

from . import protocol
from .jtdx_udp import JtdxListener
from .cw_decode import CwDecoder
from .fldigi_live import FldigiClient
from .rigctld_live import RigctldClient
from .gps_live import GpsClient
from .diag import DiagCollector
from collections import deque
from .providers import Provider, iso_utc

SRC_DEFAULT = "bluez_input." + os.environ.get("DPLUS_BT_MAC", "00:00:00:00:00:00")
CLIENT_NAME = "dplus-audio"
RATE = 48000
NFFT = 4096                      # 85 ms window, 11.7 Hz per FFT bin
OUT_BINS, OUT_BIN_HZ = 128, 31.25   # 0..4 kHz, same shape the simulator uses
_STARTS = np.floor(np.arange(OUT_BINS) * OUT_BIN_HZ / (RATE / NFFT)).astype(int)
_END = int(OUT_BINS * OUT_BIN_HZ / (RATE / NFFT)) + 1
_WIN = np.hanning(NFFT).astype(np.float32)


def spectrum_db(samples):
    """samples: float32 array of NFFT mono samples in [-1,1]. Returns OUT_BINS values in dB relative to full scale."""
    mag = np.abs(np.fft.rfft(samples * _WIN)) / (NFFT * 0.25)     # full-scale sine -> 1.0 (0 dB)
    pooled = np.maximum.reduceat(mag[:_END], _STARTS)
    return 20.0 * np.log10(np.maximum(pooled, 1e-6))


_BAND = slice(int(300 / OUT_BIN_HZ), int(3000 / OUT_BIN_HZ))   # 300-3000 Hz bins


def inband_level_db(db_bins):
    """Total in-band audio power (dB re full scale) from the spectrum bins."""
    p = np.power(10.0, np.asarray(db_bins)[_BAND] / 10.0)
    return float(10.0 * np.log10(p.sum() + 1e-12))


NOISE_BASELINE_DB = 8.0     # measured: strongest bin of pure band noise sits ~7-8 dB above the median bin


def peak_excess_db(db_bins):
    """Strongest in-band bin minus the median in-band bin (the typical noise level), in dB."""
    band = np.asarray(db_bins)[_BAND]
    return float(band.max() - np.median(band))


def s_estimate(excess_db, per_unit_db=3.5):
    """APPROXIMATE S-units (0..9): how far the strongest narrow signal stands above the noise, beyond the noise-only
    baseline, in per_unit_db steps. Not calibrated (AGC, filter width and signal type all change it)."""
    return round(max(0.0, min(9.0, (excess_db - NOISE_BASELINE_DB) / per_unit_db)), 1)


# USB dial frequencies where FT8/FT4 live; CW decode is hidden only when JTDX is in that mode AND on one of these
FT_DIALS_HZ = {"FT8": (1840000, 3573000, 5357000, 7074000, 10136000, 14074000, 18100000, 21074000, 24915000, 28074000, 50313000),
               "FT4": (3575000, 7047500, 10140000, 14080000, 18104000, 21140000, 24919000, 28180000, 50318000)}


def on_digital_channel(status):
    """True if JTDX reports FT8/FT4 on a standard dial frequency (its audio is not CW). JTDX has no CW mode, so the
    mode alone cannot be used: tuning elsewhere (e.g. the CW segment) re-enables the decoder."""
    if not status:
        return False
    return any(abs(int(status["dial_hz"]) - f) <= 500 for f in FT_DIALS_HZ.get(status.get("mode"), ()))


def other_clients_on_source(src_name, run=subprocess.run):
    """True if a program other than us currently has a recording stream open on src_name."""
    short = run(["pactl", "list", "short", "sources"], capture_output=True, text=True, timeout=3).stdout
    idx = next((l.split("\t")[0] for l in short.splitlines() if l.split("\t")[1:2] == [src_name]), None)
    if idx is None:
        return False
    out = run(["pactl", "list", "source-outputs"], capture_output=True, text=True, timeout=3).stdout
    for block in out.split("Source Output #")[1:]:
        m = re.search(r"^\s*Source:\s*(\d+)", block, re.M)
        name = re.search(r'application\.name\s*=\s*"([^"]*)"', block)
        corked = re.search(r"^\s*Corked:\s*yes", block, re.M) is not None   # paused stream (e.g. JTDX with Monitor off)
        if m and m.group(1) == idx and not corked and (name.group(1) if name else "") != CLIENT_NAME:
            return True
    return False


def open_parec(src_name):
    return subprocess.Popen(
        ["parec", "-d", src_name, "--raw", "--format=float32le", "--rate=%d" % RATE, "--channels=1",
         "--latency-msec=40", "--client-name=" + CLIENT_NAME],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)


class AudioLiveProvider(Provider):
    name = "live"
    POLL_S = 1.0

    def __init__(self, src_name=SRC_DEFAULT, probe=None, opener=None, clock=time.monotonic, jtdx="auto", gps="auto", diag="auto", fldigi="auto", rigctld="auto"):
        self.src = src_name
        self.probe = probe or (lambda: other_clients_on_source(self.src))
        self.opener = opener or (lambda: open_parec(self.src))
        self.clock = clock
        self.proc = None
        self.buf = np.zeros(NFFT, dtype=np.float32)
        self.lock = threading.Lock()
        self.fresh = False
        self.last_frame = None          # clock time of last data
        self.next_poll = 0.0
        self.seq = self.sseq = 0
        self.reader = None
        self.cw = CwDecoder()
        if fldigi == "auto":
            fldigi = FldigiClient() if jtdx == "auto" else None    # tests that stub JTDX stay offline
        self.fldigi = fldigi
        if rigctld == "auto":
            rigctld = RigctldClient() if jtdx == "auto" else None  # tests that stub JTDX stay offline
        self.rigctld = rigctld
        if jtdx == "auto":
            try:
                jtdx = JtdxListener()
            except OSError:
                jtdx = None          # port busy: run without it, never fail
        self.jtdx = jtdx
        self.gps = GpsClient() if gps == "auto" else gps
        self.diag = DiagCollector() if diag == "auto" else diag
        self.dseq = 0
        self.steps = 0
        self.lvl = deque(maxlen=600)   # ~2 min of in-band audio level (dBFS) for the noise-floor estimate
        self.lvl_ema = None
        self.last_est = (None, None)
        self.ex_hold = None
        self.cw_gated = False

    # --- attach/detach control (runs from step) ---
    def _control(self):
        now = self.clock()
        if now < self.next_poll:
            return
        self.next_poll = now + self.POLL_S
        try:
            others = self.probe()
        except Exception:
            others = False
        if self.proc is not None and self.proc.poll() is not None:
            self._detach()
        if others and self.proc is None:
            try:
                self.cw = CwDecoder()
                self.proc = self.opener()
                self.reader = threading.Thread(target=self._read, args=(self.proc,), daemon=True)
                self.reader.start()
            except Exception:
                self.proc = None
        elif not others and self.proc is not None:
            self._detach()

    def _detach(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.terminate()
                p.wait(timeout=2)
            except Exception:
                p.kill()
            try:
                p.stdout.close()
            except Exception:
                pass
        with self.lock:
            self.fresh = False

    def _read(self, proc):
        raw = b""
        while True:
            try:
                chunk = proc.stdout.read(4096)
            except (OSError, ValueError):
                return
            if not chunk:
                return
            raw += chunk
            n = len(raw) // 4 * 4
            if n:
                x = np.frombuffer(raw[:n], dtype="<f4")
                raw = raw[n:]
                with self.lock:
                    self.buf = np.concatenate((self.buf, x))[-NFFT:]
                    self.cw.feed(x)
                    self.fresh = True
                    self.last_frame = self.clock()

    # --- one protocol cycle ---
    def step(self, now):
        self._control()
        with self.lock:
            fresh, samples, last = self.fresh, self.buf.copy(), self.last_frame
            self.fresh = False
        active = self.proc is not None and last is not None and self.clock() - last < 2.0
        age = None if last is None else round(self.clock() - last, 1)
        audio = {"status": "live", "age_s": age} if active else {"status": "stale", "age_s": age}
        unsup = {"status": "unsupported", "age_s": None}
        values = {k: None for k in protocol.RADIO_FIELDS}
        values.update(cat_online=False, audio_online=bool(active))
        gps_src = unsup
        if self.gps:
            st, fx, ns, grid, gage = self.gps.snapshot()
            gps_src = {"status": st, "age_s": gage}
            if st != "error":
                values.update(gps_fix=fx, gps_sats=ns, gps_grid=grid)
        jt, jt_age = (self.jtdx.snapshot() if self.jtdx else (None, None))
        if jt:   # dial frequency / mode / TX state as reported by JTDX itself (not read from the radio)
            values.update(frequency_hz=int(jt["dial_hz"]), mode=jt["mode"], rx_tx="TX" if jt["transmitting"] else "RX")
        fl = None if jt or not self.fldigi else self.fldigi.snapshot()
        if fl:   # no JTDX: dial frequency / radio mode as fldigi reports them
            values.update(frequency_hz=fl["dial_hz"], mode=fl["mode"], rx_tx="TX" if fl["transmitting"] else "RX")
        rc = None if (jt or fl or not self.rigctld) else self.rigctld.snapshot()
        if rc:   # no JTDX or fldigi: ask rigctld directly (works for any app sharing it, or none at all)
            values.update(frequency_hz=rc["dial_hz"], mode=rc["mode"], rx_tx="TX" if rc["transmitting"] else "RX")
        jtdx_src = {"status": "live", "age_s": jt_age} if jt else (
            {"status": "stale", "age_s": jt_age} if jt_age is not None else unsup)
        self.seq += 1
        utc = iso_utc(now)
        cw_src = unsup
        gated = on_digital_channel(jt)
        if self.cw_gated and not gated:
            with self.lock:
                self.cw = CwDecoder()                # don't show text decoded from FT8 tones
        self.cw_gated = gated
        if active and not gated:
            with self.lock:
                txt = self.cw.current_text()
            values["cw_text"] = txt if txt else ""
            cw_src = {"status": "live", "age_s": None if self.cw.last_elem_t is None else round(self.cw.t - self.cw.last_elem_t, 1)}
        spec_msg = None
        if active and fresh:
            self.sseq += 1
            db = spectrum_db(samples)
            lvl = inband_level_db(db)
            ex = peak_excess_db(db)
            # fast attack, ~1.6 s release (the loudest tone in a frame varies as signals fade)
            self.ex_hold = ex if self.ex_hold is None else max(ex, 0.92 * self.ex_hold + 0.08 * ex)
            self.lvl_ema = lvl if self.lvl_ema is None else 0.6 * self.lvl_ema + 0.4 * lvl
            self.last_est = (round(self.lvl_ema, 1), s_estimate(self.ex_hold))
            spec_msg = protocol.spectrum_frame(self.sseq, "live", utc, RATE, OUT_BIN_HZ, db)
        if not active:
            self.ex_hold = None; self.lvl_ema = None; self.last_est = (None, None)
        values["audio_level_dbfs"], values["s_est_units"] = self.last_est            # ESTIMATE from audio, not the radio
        out = [protocol.radio_state(self.seq, "live", utc, values,
                                    {"cat": unsup, "audio": audio, "cw": cw_src, "gps": gps_src, "jtdx": jtdx_src})]
        if spec_msg:
            out.append(spec_msg)
        self.steps += 1
        if self.diag and self.steps % 10 == 1:            # ~every 2 s at 5 Hz, and on the first step
            dv = self.diag.snapshot()
            if dv is not None:
                self.dseq += 1
                out.append(protocol.diagnostics(self.dseq, "live", utc, dv))
        return out

    def close(self):
        self._detach()
        if self.jtdx:
            self.jtdx.close()
        if self.fldigi:
            self.fldigi.close()
        if self.rigctld:
            self.rigctld.close()
        if self.gps:
            self.gps.close()
        if self.diag:
            self.diag.close()
