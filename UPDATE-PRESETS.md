
## Kitchen description and date/time presets

The first Stream Deck screen shows PUMPED, MIXED, PREPARED, PACKED, COOKED,
BAKED, FROZEN, and OPENED in keys 1–8. N/A is isolated in key 15
(bottom-right) and prints no heading.

Selecting a description opens the time screen. Keys 1–7 are:
current date/time, date only, rounded hour minus two, minus one,
current rounded hour, plus one, and plus two hours. Back is key 11
(bottom-left). The selected description appears in key 13.

Time choices refresh every 15 seconds. The API calculates the actual timestamp
at submission, not when the description was selected. Date rollover and
elapsed-hour offsets across DST are handled in the configured timezone.
A successful submission briefly shows Queued, then returns to the first
screen. During submission, additional key presses are ignored. An error
shows Check queue and leaves the selected description available; inspect
CUPS before retrying because a timed-out request may have been accepted.

Label layout: heading at 10pt bold, date and time at 18pt regular.
N/A omits the heading and uses 21pt bold date/time. Dates use MM/DD/YY;
times use a 12-hour clock with lowercase a/p. Date-only mode omits the time.

The web GUI now includes the same description/time selectors and preview.
The original date/time-only API endpoint also uses the new bold layout.

### Deploy this update

Download `label-llama-presets.tar.gz` and run from your workstation:

```sh
scp ~/Downloads/label-llama-presets.tar.gz mg@fm-pi-kitchen1.local:/home/mg/
```

Then run on the Pi:

```sh
cd /home/mg/label-llama
tar -czf /home/mg/label-llama-before-presets.tar.gz app.py deck.py templates README.md
sudo systemctl stop label-llama-deck label-llama
tar -xzf /home/mg/label-llama-presets.tar.gz
cat UPDATE-PRESETS.md >> README.md
.venv/bin/python -m py_compile app.py deck.py presets.py
sudo systemctl start label-llama label-llama-deck
systemctl --no-pager --full status label-llama label-llama-deck
```

No dependencies or service settings change. Existing token, history,
README, and calibration scripts are preserved. Reload the web page.
Test one described timestamp and one N/A timestamp, then try Back.

If either service fails:

```sh
sudo journalctl -u label-llama -u label-llama-deck --since '2 minutes ago' --no-pager
```

### Additional API endpoints

`POST /api/stamps/preview` returns a PNG.
`POST /api/stamps/print` submits a print job.
Both require the same Bearer token and accept:

```json
{"description":"PUMPED","mode":"now","copies":1}
```

Valid descriptions: the eight headings above or an empty string for N/A.
Modes: `now`, `date`, `minus2`, `minus1`, `hour`, `plus1`, `plus2`.
Preview and print each independently calculate the timestamp at request time.
The preview does not reserve a timestamp for later printing.

### Local verification

All 63 heading/mode previews passed with a substitute local font; actual
DejaVu rendering and USB hardware must be verified on the Pi. Tests also
covered the user's 17:21 example, both directions across midnight,
authentication, invalid choices, simulated print submission, helper navigation,
Back, N/A, and return to the description screen. Existing API checks passed.
