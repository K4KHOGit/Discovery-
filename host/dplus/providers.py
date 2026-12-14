"""Providers: simulator and live stub behind one interface. No radio control methods exist."""
import datetime as dt
import math
import random

from . import protocol

DEMO_CW = "CQ POTA DE KA5TXN K "


def iso_utc(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Provider:
    """Interface. step(now) -> list of messages (radio_state, spectrum)."""
    name = "base"

    def step(self, now):
        raise NotImplementedError

    def close(self):
        pass


class SimulatedProvider(Provider):
    name = "simulation"
    SAMPLE_RATE = 8000
    NBINS = 128           # 0..4 kHz at 31.25 Hz/bin
    TONE_HZ = 700.0

    def __init__(self, seed=1, start_hz=7030000, drop_audio_every=0):
        self.rng = random.Random(seed)
        self.freq = start_hz
        self.seq = 0
        self.sseq = 0
        self.text = ""
        self.cw_pos = 0
        self.drop_audio_every = drop_audio_every  # test hook: audio offline in cycles
        self.ticks = 0

    def step(self, now):
        self.ticks += 1
        self.seq += 1
        if self.ticks % 3 == 0:  # one decoded char per 3 ticks
            self.text += DEMO_CW[self.cw_pos % len(DEMO_CW)]
            self.cw_pos += 1
            self.text = self.text[-120:]
        audio_ok = not (self.drop_audio_every and (self.ticks // self.drop_audio_every) % 2 == 1)
        sim = lambda: {"status": "simulated", "age_s": 0.0}
        sources = {"cat": sim(), "gps": {"status": "unsupported", "age_s": None},
                   "audio": sim() if audio_ok else {"status": "error", "age_s": None},
                   "cw": sim() if audio_ok else {"status": "error", "age_s": None}}
        values = {
            "frequency_hz": self.freq, "mode": "CW", "filter_hz": 500, "rx_tx": "RX",
            "s_meter_db": round(-73 + 6 * math.sin(self.ticks / 5.0), 1),
            "voltage_v": None, "swr": None, "pa_temp_c": None,   # unsupported -> null, never fabricated
            "cat_online": True, "audio_online": audio_ok,
            "cw_text": self.text if audio_ok else None,
        }
        utc = iso_utc(now)
        out = [protocol.radio_state(self.seq, "simulation", utc, values, sources)]
        if audio_ok:
            self.sseq += 1
            bin_hz = self.SAMPLE_RATE / 2.0 / self.NBINS
            mags = []
            for i in range(self.NBINS):
                f = i * bin_hz
                m = -80 + self.rng.uniform(-3, 3)
                m += 55 * math.exp(-((f - self.TONE_HZ) / 45.0) ** 2)
                mags.append(m)
            out.append(protocol.spectrum_frame(self.sseq, "simulation", utc,
                                               self.SAMPLE_RATE, bin_hz, mags))
        return out


class LiveProvider(Provider):
    """Placeholder until Phase B (CAT), D (audio), E (CW) pass their gates."""
    name = "live"

    def __init__(self, *a, **k):
        raise NotImplementedError("live providers are not implemented yet (Phases B/D/E)")


def make_provider(live=False, **kw):
    if live:
        from .audio_live import AudioLiveProvider   # audio-only; CAT/CW stay unsupported until Phases B/E
        return AudioLiveProvider()
    return SimulatedProvider(**kw)
