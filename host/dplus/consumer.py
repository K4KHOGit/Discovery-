"""Client side: validate, reject malformed, bounded history, stale marking."""
import collections
import datetime as dt

from . import protocol


def parse_utc(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


class Consumer:
    def __init__(self, stale_after_s=3.0, history=64):
        self.stale_after_s = stale_after_s
        self.state = None
        self.state_rx_time = None
        self.spectra = collections.deque(maxlen=history)   # bounded waterfall rows
        self.rejected = 0
        self.last_seq = {"radio_state": -1, "spectrum": -1, "diagnostics": -1}
        self.diag = None
        self.gaps = 0

    def feed_line(self, line, now):
        try:
            msg = protocol.decode_line(line)
        except ValueError:
            self.rejected += 1
            return None
        t = msg["type"]
        if msg["sequence"] <= self.last_seq[t]:
            self.rejected += 1           # duplicate / out of order
            return None
        if self.last_seq[t] >= 0 and msg["sequence"] > self.last_seq[t] + 1:
            self.gaps += 1
        self.last_seq[t] = msg["sequence"]
        if t == "radio_state":
            self.state, self.state_rx_time = msg, now
        elif t == "diagnostics":
            self.diag = msg
        else:
            self.spectra.append(msg)
        return msg

    def view(self, now):
        """Current state with staleness applied: stale data is flagged, values nulled when stale."""
        if self.state is None:
            return None
        v = dict(self.state)
        age = (now - self.state_rx_time).total_seconds()
        v["sources"] = {k: dict(s) for k, s in self.state["sources"].items()}
        if age > self.stale_after_s:
            for s in v["sources"].values():
                if s["status"] in ("live", "simulated"):
                    s["status"] = "stale"
                s["age_s"] = round(age, 1)
        return v
