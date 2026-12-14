"""Experimental CW (Morse) decoder working on the receive-audio tap. Pure signal processing: reads samples, emits text.

Method: 1024-pt STFT (hop 256 = 5.3 ms) over 300-1200 Hz -> track the strongest persistent bin -> envelope
-> adaptive threshold midway between recent low/high envelope (gate stays closed unless the two are >= ~9 dB apart)
-> run-length timing -> dit length from the recent on-durations -> letters/words. Unknown patterns print '?'.
It will make mistakes on weak, fading or QRM-ridden signals and on very fast sending; WPM is an ESTIMATE.
"""
from collections import deque

import numpy as np

FS, N, HOP = 48000, 1024, 256
FRAME_S = HOP / FS
LO_BIN, HI_BIN = int(300 / (FS / N)), int(1200 / (FS / N)) + 1
WIN = np.hanning(N).astype(np.float32)

MORSE = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E", "..-.": "F", "--.": "G", "....": "H", "..": "I",
    ".---": "J", "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O", ".--.": "P", "--.-": "Q", ".-.": "R",
    "...": "S", "-": "T", "..-": "U", "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y", "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4", ".....": "5", "-....": "6", "--...": "7",
    "---..": "8", "----.": "9", ".-.-.-": ".", "--..--": ",", "..--..": "?", "-..-.": "/", "-...-": "=",
    ".-.-.": "+", "-.--.": "(", "...-.-": "<SK>", "-.-.-": "<KA>",
}
MAX_TEXT = 200
TEXT_HOLD_S = 30.0       # keep showing the last text this long after the last element


class CwDecoder:
    def __init__(self):
        self.buf = np.zeros(0, dtype=np.float32)
        self.ema = np.zeros(HI_BIN - LO_BIN, dtype=np.float64)      # long-term per-bin power (finds the CW tone)
        self.hist = deque(maxlen=400)                               # ~2 s of tracked-bin envelope
        self.thr = None
        self.on = False
        self.run = 0                                                 # frames in current state
        self.pending = 0                                             # candidate state change (debounce)
        self.durs = deque(maxlen=30)                                 # recent on-durations (frames)
        self.sym = []                                                # durations (frames) of the current letter's elements
        self.text = ""
        self.recent = deque(maxlen=24)                               # recent letters, for the garbage gate
        self.t = 0.0                                                 # decoder time (s)
        self.last_elem_t = None
        self.tone_hz = None
        self.frames = 0
        self.space_done = True
        self.gate_closed = 0
        self._dit = 0.07

    # --- public ---
    def feed(self, x):
        self.buf = np.concatenate((self.buf, np.asarray(x, dtype=np.float32)))
        while len(self.buf) >= N:
            self._frame(self.buf[:N])
            self.buf = self.buf[HOP:]

    def dit_s(self):
        return self._dit

    def _update_dit(self):
        """Split recent on-durations into short (dits) and long (dahs) clusters; dit = median of the short ones.
        If everything is the same length we cannot tell dits from dahs, so keep the previous estimate."""
        d = np.array([x for x in self.durs if x >= 6], dtype=float)      # ignore < 32 ms specks
        if len(d) < 3:
            return
        lo, hi = d.min(), d.max()
        if hi >= 2.2 * lo:
            small = d[d < (lo * hi) ** 0.5]
            self._dit = min(max(float(np.median(small)) * FRAME_S, 0.03), 0.2)

    def wpm_estimate(self):
        return round(1.2 / self.dit_s(), 0)          # PARIS timing: dit = 1.2 / WPM

    def current_text(self):
        """Decoded text, or None when there is nothing recent / the output looks like garbage."""
        if self.last_elem_t is None or self.t - self.last_elem_t > TEXT_HOLD_S:
            return None
        if sum(1 for c in self.recent if c == "?") >= 8:
            return None
        return self.text

    # --- internals ---
    def _frame(self, fr):
        self.frames += 1
        self.t += FRAME_S
        spec = np.abs(np.fft.rfft(fr * WIN))[LO_BIN:HI_BIN]
        self.ema = 0.995 * self.ema + 0.005 * spec ** 2
        k = int(np.argmax(self.ema))
        k0, k1 = max(k - 1, 0), min(k + 2, len(spec))
        env = float(spec[k0:k1].max())
        self.hist.append(env)
        self.tone_hz = (LO_BIN + k) * FS / N
        if self.frames % 8 == 0 and len(self.hist) > 100:
            lo, hi = np.percentile(self.hist, (10, 95))
            self.thr = (lo + hi) / 2 if hi > 2.8 * max(lo, 1e-9) else None     # >= ~9 dB swing, else no CW present
        # tone present only if its bin holds >= ~8 dB more long-term power than the bins 140-280 Hz either side.
        # (Comparing with the whole 300-1200 Hz range fails behind a narrow CW filter: filtered noise looks like a tone.)
        near = np.concatenate((self.ema[max(k - 6, 0):max(k - 2, 0)], self.ema[k + 3:k + 7]))
        tone_ok = bool(self.ema[k] > 6.3 * np.median(near))
        if not tone_ok or self.thr is None:
            self.gate_closed += 1
            if self.gate_closed > 200:                                # ~1 s without a tone: forget speed + partial letter
                self.durs.clear(); self.sym = []; self._dit = 0.07
            self.on, self.run, self.pending = False, 0, 0
            return
        self.gate_closed = 0
        want = env > self.thr * (0.85 if self.on else 1.15)         # hysteresis
        self._set_state(want)
        self._silence_checks()

    def _set_state(self, want):
        if want == self.on:
            self.pending = 0
            self.run += 1
            return
        self.pending += 1
        if self.pending >= 2:                                        # 2 frames (~11 ms) debounce
            dur = self.run
            self.run = self.pending
            self.pending = 0
            self.on = want
            (self._on_ended if not want else self._off_ended)(dur)
        else:
            self.run += 1

    def _on_ended(self, dur):
        dit = self.dit_s() / FRAME_S
        if dur < 0.45 * dit:
            return                                                   # glitch
        self.durs.append(dur)
        self._update_dit()
        dit = self.dit_s() / FRAME_S
        self.sym.append(dur)                                         # dot/dash decided when the letter ends
        self.last_elem_t = self.t
        self.space_done = False

    def _off_ended(self, gap):
        dit = self.dit_s() / FRAME_S
        if gap >= 5.0 * dit:
            self._flush_letter(); self._space()
        elif gap >= 2.0 * dit:
            self._flush_letter()

    def _silence_checks(self):
        if not self.on and self.sym:
            dit = self.dit_s() / FRAME_S
            if self.run > 2.0 * dit + 1:
                self._flush_letter()
        if not self.on and not self.space_done and self.run > 6.0 * self.dit_s() / FRAME_S and not self.sym:
            self._space()

    def _flush_letter(self):
        if self.sym:
            dit = self.dit_s() / FRAME_S
            code = "".join("." if d < 2.0 * dit else "-" for d in self.sym)
            ch = MORSE.get(code, "?")
            self.sym = []
            self.recent.append(ch)
            self.text = (self.text + ch)[-MAX_TEXT:]

    def _space(self):
        if self.text and not self.text.endswith(" "):
            self.text += " "
        self.space_done = True
