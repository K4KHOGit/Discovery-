"""CLI. Default is simulation. Subcommands: dashboard | jsonl | serve | listen."""
import argparse
import datetime as dt
import socket
import sys
import time

from . import protocol, providers
from .consumer import Consumer

BANNER = {"simulated": "SIM", "live": "LIVE", "stale": "STALE", "unsupported": "N/A", "error": "ERR"}


def fmt_freq(hz):
    return "N/A" if hz is None else "%d.%03d.%02d" % (hz // 1000000, hz // 1000 % 1000, hz // 10 % 100)


def render_dashboard(v, spec=None):
    if v is None:
        return "no data"
    s = v["sources"]
    st = lambda k: BANNER.get(s.get(k, {}).get("status"), "?")
    na = lambda x, u="": "N/A" if x is None else "%s%s" % (x, u)
    lines = [
        "[%s] %s  seq %d  %s" % (v["source"].upper(), v["utc"], v["sequence"], v["rx_tx"] or "N/A"),
        "  %s MHz  %s  filt %s" % (fmt_freq(v["frequency_hz"]), na(v["mode"]), na(v["filter_hz"], " Hz")),
        "  S %s dB  V %s  SWR %s  PA %s" % (na(v["s_meter_db"]), na(v["voltage_v"]), na(v["swr"]), na(v["pa_temp_c"])),
        "  CAT:%s AUDIO:%s CW:%s GPS:%s" % (st("cat"), st("audio"), st("cw"), st("gps")),
        "  CW> %s" % (v["cw_text"] if v["cw_text"] is not None else "N/A"),
    ]
    if spec:
        lines.append("  SPEC " + ascii_spectrum(spec["bins"]))
    return "\n".join(lines)


def ascii_spectrum(bins, width=48):
    ramp = " .:-=+*#%@"
    step = max(1, len(bins) // width)
    cols = [max(bins[i:i + step]) for i in range(0, len(bins), step)][:width]
    lo, hi = -85.0, -20.0
    return "".join(ramp[min(9, max(0, int((c - lo) / (hi - lo) * 10)))] for c in cols)


def run_local(args):
    prov = providers.make_provider(live=args.live, seed=args.seed)
    cons = Consumer()
    n = 0
    try:
        while args.count is None or n < args.count:
            now = dt.datetime.now(dt.timezone.utc)
            spec = None
            for m in prov.step(now):
                if args.cmd == "jsonl":
                    sys.stdout.buffer.write(protocol.encode(m))
                    sys.stdout.buffer.flush()
                cons.feed_line(protocol.encode(m), now)
                if m["type"] == "spectrum":
                    spec = m
            if args.cmd == "dashboard":
                print(render_dashboard(cons.view(now), spec), flush=True)
            n += 1
            time.sleep(1.0 / args.hz)
    except KeyboardInterrupt:
        pass
    finally:
        prov.close()
    return 0


def read_token(path):
    if not path:
        return None
    import os, stat
    st = os.stat(path)
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SystemExit("token file %s must not be readable by group/others (chmod 600)" % path)
    tok = open(path).read().strip()
    if len(tok) < 16:
        raise SystemExit("token too short")
    return tok


def run_serve(args):
    from .telemetry_server import TelemetryServer, iface_addr
    host = iface_addr(args.iface) if args.iface else args.host
    token = read_token(args.token_file)
    srv = TelemetryServer(providers.make_provider(live=args.live, seed=args.seed),
                          host=host, port=args.port, hz=args.hz, token=token).start()
    print("serving %s on %s:%d (token %s; ctrl-c to stop)" % (
        "SIMULATION" if not args.live else "LIVE", host, srv.port, "required" if token else "off"), flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.stop()
    return 0


def run_listen(args):
    cons = Consumer()
    backoff = 0.5
    n = 0
    while args.count is None or n < args.count:
        try:
            with socket.create_connection((args.host, args.port), timeout=3) as s:
                backoff = 0.5
                tok = read_token(args.token_file)
                if tok:
                    s.sendall(b"AUTH " + tok.encode() + b"\n")
                f = s.makefile("rb")
                while args.count is None or n < args.count:
                    line = f.readline(protocol.MAX_LINE_BYTES + 1)
                    if not line:
                        break
                    now = dt.datetime.now(dt.timezone.utc)
                    m = cons.feed_line(line, now)
                    if m and m["type"] == "radio_state":
                        print(render_dashboard(cons.view(now)), flush=True)
                        n += 1
        except (OSError, socket.timeout):
            print("disconnected; retry in %.1fs" % backoff, file=sys.stderr, flush=True)
            time.sleep(backoff)
            backoff = min(backoff * 2, 8)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="dplus", description="Discovery+ read-only telemetry beta")
    p.add_argument("cmd", choices=["dashboard", "jsonl", "serve", "listen"])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--simulate", action="store_true", help="(default)")
    g.add_argument("--live", action="store_true", help="live audio spectrum only (read-only, passive); CAT/CW unsupported")
    p.add_argument("--count", type=int, default=None)
    p.add_argument("--hz", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--iface", default=None, help="bind to this interface's IPv4 address (e.g. wlan0); needs --token-file")
    p.add_argument("--token-file", default=None, help="file holding the shared token (mode 600)")
    args = p.parse_args(argv)
    try:
        if args.cmd == "serve":
            return run_serve(args)
        if args.cmd == "listen":
            return run_listen(args)
        return run_local(args)
    except NotImplementedError as e:
        print("error:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
