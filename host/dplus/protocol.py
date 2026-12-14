"""Message schema, builders and validation. Version 1. Read-only telemetry only."""
import json
import math

PROTOCOL_VERSION = 1
STATUSES = ("live", "stale", "unsupported", "error", "simulated")
SOURCES = ("simulation", "live")
MAX_LINE_BYTES = 16384
MAX_SPECTRUM_BINS = 4096

# field name -> (allowed types, nullable)
RADIO_FIELDS = {
    "frequency_hz": (int, True),
    "mode": (str, True),
    "filter_hz": (int, True),
    "rx_tx": (str, True),
    "s_meter_db": ((int, float), True),
    "voltage_v": ((int, float), True),
    "swr": ((int, float), True),
    "pa_temp_c": ((int, float), True),
    "cat_online": (bool, False),
    "audio_online": (bool, False),
    "cw_text": (str, True),
    "gps_fix": (int, True),        # 0/1 none, 2 = 2D, 3 = 3D
    "gps_sats": (int, True),       # satellites used
    "s_est_units": ((int, float), True),     # ESTIMATE from audio level vs noise floor; NOT a radio reading
    "audio_level_dbfs": ((int, float), True),
    "gps_grid": (str, True),       # 6-char Maidenhead; exact coordinates are deliberately never sent
}
# diagnostics message (system/link health of the Pi side; no radio access)
DIAG_FIELDS = {"pi_power_ok": (bool, True), "pi_throttled": (str, True), "cpu_temp_c": ((int, float), True),
               "load1": ((int, float), True), "uptime_s": ((int, float), True), "bt_connected": (bool, True),
               "clock_synced": (bool, True), "clock_offset_ms": ((int, float), True), "apps": (dict, True)}
# per-source status groups reported alongside the values
SOURCE_GROUPS = ("cat", "audio", "cw", "gps")


def radio_state(sequence, source, utc, values, source_status):
    msg = {"version": PROTOCOL_VERSION, "type": "radio_state", "sequence": sequence,
           "source": source, "utc": utc}
    for k in RADIO_FIELDS:
        msg[k] = values.get(k)
    msg["sources"] = source_status
    return msg


def spectrum_frame(sequence, source, utc, sample_rate_hz, bin_hz, magnitudes_db, units="dBrel"):
    return {"version": PROTOCOL_VERSION, "type": "spectrum", "sequence": sequence,
            "source": source, "utc": utc, "sample_rate_hz": sample_rate_hz,
            "bin_hz": bin_hz, "f_start_hz": 0.0, "units": units,
            "bins": [round(float(m), 1) for m in magnitudes_db]}


def diagnostics(sequence, source, utc, values):
    msg = {"version": PROTOCOL_VERSION, "type": "diagnostics", "sequence": sequence, "source": source, "utc": utc}
    for k in DIAG_FIELDS:
        msg[k] = values.get(k)
    return msg


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate(msg):
    """Raise ValueError if msg is malformed. Returns msg."""
    if not isinstance(msg, dict):
        raise ValueError("message is not an object")
    if msg.get("version") != PROTOCOL_VERSION:
        raise ValueError("unsupported version")
    t = msg.get("type")
    if t not in ("radio_state", "spectrum", "diagnostics"):
        raise ValueError("unknown type")
    if msg.get("source") not in SOURCES:
        raise ValueError("bad source")
    seq = msg.get("sequence")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 0:
        raise ValueError("bad sequence")
    if not isinstance(msg.get("utc"), str) or not msg["utc"].endswith("Z"):
        raise ValueError("bad utc")
    if t == "radio_state":
        for k, (types, nullable) in RADIO_FIELDS.items():
            if k not in msg:
                raise ValueError("missing " + k)
            v = msg[k]
            if v is None:
                if not nullable:
                    raise ValueError(k + " may not be null")
                continue
            if isinstance(v, bool) and types is not bool:
                raise ValueError("bad type " + k)
            if not isinstance(v, types):
                raise ValueError("bad type " + k)
            if types == (int, float) and not _num(v):
                raise ValueError("non-finite " + k)
        if msg["rx_tx"] not in (None, "RX", "TX"):
            raise ValueError("bad rx_tx")
        if isinstance(msg["cw_text"], str) and len(msg["cw_text"]) > 2000:
            raise ValueError("cw_text too long")
        src = msg.get("sources")
        if not isinstance(src, dict):
            raise ValueError("missing sources")
        for name, s in src.items():
            if not isinstance(s, dict) or s.get("status") not in STATUSES:
                raise ValueError("bad source status " + str(name))
            age = s.get("age_s")
            if age is not None and not _num(age):
                raise ValueError("bad age")
        if msg["source"] == "live" and any(s["status"] == "simulated" for s in src.values()):
            raise ValueError("simulated status in live message")
        if msg["source"] == "simulation" and any(s["status"] == "live" for s in src.values()):
            raise ValueError("live status in simulation message")
    elif t == "diagnostics":
        for k, (types, nullable) in DIAG_FIELDS.items():
            if k not in msg:
                raise ValueError("missing " + k)
            v = msg[k]
            if v is None:
                if not nullable:
                    raise ValueError(k + " may not be null")
                continue
            if isinstance(v, bool) and types is not bool:
                raise ValueError("bad type " + k)
            if not isinstance(v, types):
                raise ValueError("bad type " + k)
        if msg["apps"] is not None and not all(isinstance(k, str) and isinstance(v, bool) for k, v in msg["apps"].items()):
            raise ValueError("bad apps")
    else:
        b = msg.get("bins")
        if not isinstance(b, list) or not (0 < len(b) <= MAX_SPECTRUM_BINS):
            raise ValueError("bad bins")
        if not all(_num(x) for x in b):
            raise ValueError("bad bin value")
        for k in ("sample_rate_hz", "bin_hz"):
            if not _num(msg.get(k)) or msg[k] <= 0:
                raise ValueError("bad " + k)
    return msg


def encode(msg):
    return (json.dumps(msg, separators=(",", ":"), allow_nan=False) + "\n").encode()


def decode_line(line):
    """Parse and validate one JSON line (bytes or str). Raises ValueError."""
    if isinstance(line, str):
        line = line.encode()
    if len(line) > MAX_LINE_BYTES:
        raise ValueError("line too long")
    try:
        msg = json.loads(line)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError("invalid json: %s" % e)
    return validate(msg)
