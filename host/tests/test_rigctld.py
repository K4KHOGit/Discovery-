import unittest

from dplus.rigctld_live import RigctldClient


class FakeConn:
    def __init__(self, freq_lines, mode_lines, ptt_lines):
        self.calls = []
        self.freq_lines, self.mode_lines, self.ptt_lines = freq_lines, mode_lines, ptt_lines

    def query(self, cmd, nlines=1):
        self.calls.append(cmd)
        if cmd == "f":
            return self.freq_lines
        if cmd == "m":
            return self.mode_lines
        if cmd == "t":
            return self.ptt_lines
        raise AssertionError("unexpected command %r (read-only client must only ask f/m/t)" % cmd)

    def close(self):
        pass


class TestRigctld(unittest.TestCase):
    def test_reads_frequency_mode_ptt(self):
        c = RigctldClient(conn=FakeConn(["14020000"], ["CWR", "500"], ["0"]), poll_s=60)
        c.poll_once()
        self.assertEqual(c.snapshot(), {"dial_hz": 14020000, "mode": "CWR", "transmitting": False})
        c.close()

    def test_transmitting_flag_from_ptt_query(self):
        c = RigctldClient(conn=FakeConn(["14074000"], ["USB", "2700"], ["1"]), poll_s=60)
        c.poll_once()
        self.assertTrue(c.snapshot()["transmitting"])
        c.close()

    def test_rejects_implausible_low_frequency(self):
        c = RigctldClient(conn=FakeConn(["700"], ["USB", "2700"], ["0"]), poll_s=60)
        c.poll_once()
        self.assertIsNone(c.snapshot())
        c.close()

    def test_connection_error_yields_no_snapshot(self):
        class BrokenConn(FakeConn):
            def query(self, cmd, nlines=1):
                raise ConnectionError("rigctld closed the connection")

        c = RigctldClient(conn=BrokenConn([], [], []), poll_s=60)
        c.poll_once()
        self.assertIsNone(c.snapshot())
        self.assertTrue(c.failed)          # backs off instead of hammering the radio link
        c.close()

    def test_only_get_commands_are_sent(self):
        conn = FakeConn(["14020000"], ["CWR", "500"], ["0"])
        c = RigctldClient(conn=conn, poll_s=60)
        c.poll_once()
        self.assertEqual(set(conn.calls), {"f", "m", "t"})
        c.close()


if __name__ == "__main__":
    unittest.main()
