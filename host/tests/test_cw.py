import unittest

import numpy as np

from dplus.cw_decode import CwDecoder, MORSE

REV = {v: k for k, v in MORSE.items() if len(v) == 1}
FS = 48000


def synth(msg, wpm=20, tone=700.0, amp=0.1, noise=0.02, lead=3.0, seed=1, drift=0.0):
    rng = np.random.default_rng(seed)
    unit = int(FS * 1.2 / wpm)
    keys = [0] * int(lead * FS / unit)
    for w, word in enumerate(msg.split(" ")):
        for ch in word:
            for e in REV[ch]:
                keys += [1] * (1 if e == "." else 3) + [0]
            keys += [0, 0]
        keys += [0] * 4
    keys += [0] * 12
    env = np.repeat(np.array(keys, dtype=np.float32), unit)
    k = int(0.004 * FS)
    env = np.convolve(env, np.ones(k) / k, mode="same")            # 4 ms key-click shaping
    t = np.arange(len(env)) / FS
    x = amp * env * np.sin(2 * np.pi * (tone + drift * t) * t) + noise * rng.standard_normal(len(env))
    return x.astype(np.float32)


def decode(x, chunk=1024):
    d = CwDecoder()
    for i in range(0, len(x), chunk):
        d.feed(x[i:i + chunk])
    return d


def accuracy(got, want):
    import difflib
    return difflib.SequenceMatcher(None, got.strip(), want).ratio()


class TestCw(unittest.TestCase):
    MSG = "CQ POTA DE KA5TXN K"

    def test_clean_speeds(self):
        for wpm in (12, 18, 25):
            d = decode(synth(self.MSG, wpm=wpm, noise=0.005))
            self.assertGreaterEqual(accuracy(d.current_text() or "", self.MSG), 0.95, "wpm %d got %r" % (wpm, d.current_text()))

    def test_noisy(self):
        d = decode(synth(self.MSG, wpm=18, amp=0.1, noise=0.03))
        self.assertGreaterEqual(accuracy(d.current_text() or "", self.MSG), 0.9, repr(d.current_text()))

    def test_other_pitch(self):
        d = decode(synth("599 73 DE N0CALL", wpm=20, tone=550.0, noise=0.01))
        self.assertGreaterEqual(accuracy(d.current_text() or "", "599 73 DE N0CALL"), 0.9, repr(d.current_text()))

    def test_noise_only_prints_nothing(self):
        rng = np.random.default_rng(5)
        d = decode((0.05 * rng.standard_normal(FS * 20)).astype(np.float32))
        self.assertIn(d.current_text(), (None, ""))

    def test_steady_tone_prints_nothing(self):
        t = np.arange(FS * 10) / FS
        d = decode((0.1 * np.sin(2 * np.pi * 700 * t)).astype(np.float32))
        self.assertIn(d.current_text(), (None, ""))

    def test_wpm_estimate(self):
        d = decode(synth(self.MSG, wpm=20, noise=0.005))
        self.assertAlmostEqual(d.wpm_estimate(), 20, delta=3)


if __name__ == "__main__":
    unittest.main()


def narrow(x, lo=500, hi=900):
    """Brick-wall-ish CW filter with soft 100 Hz skirts, like a radio's narrow filter."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / FS)
    g = np.clip(np.minimum((f - (lo - 100)) / 100, ((hi + 100) - f) / 100), 0.001, 1)
    return np.fft.irfft(X * g, len(x)).astype(np.float32)


class TestNarrowFilter(unittest.TestCase):
    def test_filtered_noise_prints_nothing(self):
        for seed in (5, 6, 7):
            noise = (0.05 * np.random.default_rng(seed).standard_normal(FS * 20)).astype(np.float32)
            d = decode(narrow(noise))
            self.assertLessEqual(len((d.current_text() or "").strip()), 3, repr(d.current_text()))

    def test_tone_in_filtered_noise_still_decodes(self):
        msg = "CQ POTA DE N0CALL K"
        d = decode(narrow(synth(msg, wpm=18, noise=0.02)))
        self.assertGreaterEqual(accuracy(d.current_text() or "", msg), 0.9, repr(d.current_text()))
