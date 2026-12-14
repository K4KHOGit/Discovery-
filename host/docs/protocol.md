# Protocol v1 (NDJSON, one object per line, max 16 KiB)
Common: version=1, type, source ("simulation"|"live"), sequence (int >= 0, per type), utc (ISO, Z).
## radio_state
frequency_hz, mode, filter_hz, rx_tx ("RX"|"TX"), s_meter_db, voltage_v, swr, pa_temp_c (nullable),
cat_online, audio_online (bool), cw_text (nullable, <= 2000 chars), sources: {cat,audio,cw,gps: {status, age_s}}.
status: live | stale | unsupported | error | simulated. Unsupported values are null, never invented.
A "simulation" message may not carry status "live" and vice versa.
## spectrum
sample_rate_hz, bin_hz, f_start_hz, units ("dBrel"), bins[1..4096] (audio-domain, post-demodulation; not RF).
## Consumer rules
Reject invalid/duplicate/out-of-order; count sequence gaps; mark sources stale after 3 s without a new radio_state; bounded waterfall history.
