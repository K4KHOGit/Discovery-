# Host (Linux side)

| Folder | What's in it |
|---|---|
| `dplus/` | Gathers frequency, mode, audio, CW decode, GPS and diagnostics, and serves the screen. Read-only |
| `tests/` | 53 tests |
| `systemd/` | `link500-rfcomm`, `radio-rigctld`, `dplus-serve` |
| `docs/protocol.md` | Data format sent to the screen |

Versions used: Python 3.13.5, NumPy 2.2.4, Hamlib 4.6.2.

## Setup
1. Pair the Link500MP with your computer and note its classic Bluetooth address.
2. In the unit files, replace `XX:XX:XX:XX:XX:XX` and `YOUR_USER`, and set your user id in `XDG_RUNTIME_DIR` (needed for audio).
3. Create a long random token in `.display-token` (mode 600) in the folder you run `dplus` from, and put the same value in the firmware's `secrets.h`. Never commit it.
4. `sudo cp systemd/*.service /etc/systemd/system/ && sudo systemctl daemon-reload`
5. `sudo systemctl enable --now link500-rfcomm radio-rigctld dplus-serve`

Run the tests: `PYTHONPATH=. python3 -m unittest discover -s tests -t .`

## Known issues
- `dplus` binds its Wi-Fi address only at startup. After a network change: `sudo systemctl restart dplus-serve`
- If the Link500MP will not connect, check that no phone or other computer is holding it.
