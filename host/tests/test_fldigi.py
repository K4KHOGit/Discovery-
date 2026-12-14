import unittest

from dplus.fldigi_live import FldigiClient, METHODS


class Proxy:
    def __init__(self, hz):
        self.calls = []
        self.values = {"main.get_frequency": hz, "rig.get_mode": "CWR", "main.get_trx_status": "rx"}

    def __getattr__(self, name):
        def call():
            self.calls.append(name)
            return self.values[name]
        return call


class TestFldigi(unittest.TestCase):
    def test_reads_frequency_with_get_calls_only(self):
        p = Proxy(14020000.0)
        c = FldigiClient(proxy=p, poll_s=60)
        c.poll_once()
        self.assertEqual(c.snapshot(), {"dial_hz": 14020000, "mode": "CWR", "transmitting": False})
        self.assertTrue(set(p.calls) <= set(METHODS) and all(".get_" in m for m in p.calls))
        c.close()

    def test_audio_offset_is_not_a_dial_frequency(self):
        c = FldigiClient(proxy=Proxy(700.0), poll_s=60)
        c.poll_once()
        self.assertIsNone(c.snapshot())
        c.close()
