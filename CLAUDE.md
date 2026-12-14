# Rules for this repo (PUBLIC)

## Privacy
- No callsign, grid square, coordinates, home location or email addresses in any file, comment, commit message or config.
- No Bluetooth MAC addresses, Wi-Fi names or passwords, IP addresses of the station, or identifying hostnames.
- No photos with EXIF GPS data, people, vehicles, plates or house details. No manufacturer product images.
- Review `git diff --cached` before every push.

## Project
- Discovery+ is READ-ONLY. It never sends control commands to the radio.
- `rigctld` (localhost only, port 4532) owns the Link500MP CAT link.
- Keep the tests passing.
