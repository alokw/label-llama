# Label Llama

A lightweight label editor and REST printing API for a Raspberry Pi, USB DYMO LabelWriter 4XL, and 15-key Stream Deck Scissor Keys.

Status: hardware discovery and printer setup. The application is not implemented yet.

## Target hardware

- Raspberry Pi 2, 1 GB RAM, armv7l
- Raspbian 13 (trixie), Python 3.13
- DYMO LabelWriter 4XL, USB ID 0922:001f
- Stream Deck Scissor Keys, detected as MK.2, USB ID 0fd9:00a5
- Labels: 1 x 2.125 inches
- Timezone: America/New_York; NTP synchronization enabled

## Connect

Run from your workstation (replace hostname/user on other systems):

```sh
ssh mg@fm-pi-kitchen1.local
```

All subsequent commands run on the Pi unless stated otherwise.

## Inspect the system

```sh
cat /etc/os-release
uname -m
python3 --version
free -m
lsusb
command -v lpstat
```

## Install printing and Python prerequisites

```sh
sudo apt update
sudo apt install -y \
  cups printer-driver-dymo \
  python3-venv python3-pil \
  libhidapi-libusb0
sudo usermod -aG lpadmin mg
sudo systemctl enable --now cups
```

Replace `mg` with the deployment account on other systems. Log out and back in for new group membership to apply.

## Discover printer and check clock

Originally run:

```sh
sudo lpinfo -v
lpinfo -m | grep -i '4xl'
timedatectl status
```

On this installation, `lpinfo` is outside the ordinary user's PATH, so the second command returned `command not found`. Use:

```sh
sudo lpinfo -m | grep -i '4xl'
```

Detected printer URI on the original Pi:

```text
usb://DYMO/LabelWriter%204XL?serial=17052508500505
```

Discover the URI on each new installation; the serial number varies.

## Create the repository

```sh
sudo apt install -y git
mkdir -p /home/mg/label-llama
cd /home/mg/label-llama
git init -b main
```

Copy this README into `/home/mg/label-llama/README.md`. An existing folder can be initialized directly; no move is necessary if the README is already inside it.

From your workstation, if the README is in Downloads:

```sh
scp ~/Downloads/README.md mg@fm-pi-kitchen1.local:/home/mg/label-llama/README.md
```

Review on the Pi:

```sh
cd /home/mg/label-llama
git status --short
```

## Planned architecture

- Flask serves the browser editor and REST API.
- A shared renderer generates labels for both browser and preset requests.
- CUPS handles USB printer jobs.
- A headless Python Stream Deck helper calls the API.
- SQLite stores templates and job information.
- systemd manages the application and helper.

## Remaining setup

Select the exact installed 4XL driver, configure a CUPS queue, inspect supported media sizes, and print one calibration label before implementing the editor. Deployment instructions will be extended as each step is verified.

## Configure the DYMO print queue

The installed driver is `dymo:0/cups/model/lw4xl.ppd`.
Use the USB URI discovered on your own printer.

```sh
sudo lpadmin \
  -p label_llama \
  -E \
  -v 'usb://DYMO/LabelWriter%204XL?serial=17052508500505' \
  -m 'dymo:0/cups/model/lw4xl.ppd'

lpstat -p label_llama
lpoptions -p label_llama -l
Inspect supported media sizes before submitting a test label.

## Inspect label dimensions and margins

The queue initially defaults to 4 × 6 inches. Before printing smaller labels,
inspect the driver's media definitions. PPD dimensions use points (72 per inch).

```sh
sudo awk '/^\*(PageSize|PaperDimension|ImageableArea|CustomPageSize|ParamCustomPageSize)/' \
  /etc/cups/ppd/label_llama.ppd
```

## Calibration print

Selected stock: 30336, 1 × 2⅛ inches (`PageSize=w72h154.1`). The artwork is rotated within the driver's portrait page for landscape text.

Save the following as `scripts/test-print.sh`:

```sh
#!/bin/sh
set -eu

sudo lpadmin -p label_llama -o PageSize=w72h154.1

mkdir -p /tmp/label-llama
python3 - <<'PY'
from datetime import datetime
from pathlib import Path

timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
Path("/tmp/label-llama/calibration.ps").write_text(
    """%!PS-Adobe-3.0
%%Pages: 1
%%BoundingBox: 0 0 72 154
%%EndComments
%%Page: 1 1
<< /PageSize [72 154] >> setpagedevice
0 154 translate
-90 rotate
0 setgray
0.5 setlinewidth
newpath
10 10 moveto
144 10 lineto
144 62 lineto
10 62 lineto
closepath stroke
/Helvetica-Bold findfont 14 scalefont setfont
14 42 moveto (Label Llama) show
/Helvetica findfont 9 scalefont setfont
14 26 moveto (""" + timestamp + """) show
showpage
%%EOF
""",
    encoding="ascii",
)
PY

lp -d label_llama -n 1 \
  -o PageSize=w72h154.1 \
  -o orientation-requested=3 \
  /tmp/label-llama/calibration.ps

lpstat -p label_llama
```

Run on the Pi to submit one calibration label:

```sh
sh scripts/test-print.sh
```

## Calibration print

Selected stock: 30336, 1 × 2⅛ inches (`PageSize=w72h154.1`). The artwork is rotated within the driver's portrait page for landscape text.

Save the following as `scripts/test-print.sh`:

```sh
#!/bin/sh
set -eu

sudo lpadmin -p label_llama -o PageSize=w72h154.1

mkdir -p /tmp/label-llama
python3 - <<'PY'
from datetime import datetime
from pathlib import Path

timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
Path("/tmp/label-llama/calibration.ps").write_text(
    """%!PS-Adobe-3.0
%%Pages: 1
%%BoundingBox: 0 0 72 154
%%EndComments
%%Page: 1 1
<< /PageSize [72 154] >> setpagedevice
0 154 translate
-90 rotate
0 setgray
0.5 setlinewidth
newpath
10 10 moveto
144 10 lineto
144 62 lineto
10 62 lineto
closepath stroke
/Helvetica-Bold findfont 14 scalefont setfont
14 42 moveto (Label Llama) show
/Helvetica findfont 9 scalefont setfont
14 26 moveto (""" + timestamp + """) show
showpage
%%EOF
""",
    encoding="ascii",
)
PY

lp -d label_llama -n 1 \
  -o PageSize=w72h154.1 \
  -o orientation-requested=3 \
  /tmp/label-llama/calibration.ps

lpstat -p label_llama
```

Run on the Pi to submit one calibration label:

```sh
sh scripts/test-print.sh
```

## Diagnose pending print jobs

If a test is accepted but does not physically print, inspect existing jobs
and the CUPS log before submitting another:

```sh
lpstat -W not-completed -o label_llama
sudo tail -n 60 /var/log/cups/error_log
```

## Test bypassing color management

Logs showed repeated colord activation timeouts. Once the queue is empty,
test one existing calibration file with color management bypassed:

```sh
lpstat -W not-completed -o label_llama
```

Only proceed when no pending jobs are listed:

```sh
date '+Submitted: %T'
lp -d label_llama -n 1 \
  -o PageSize=w72h154.1 \
  -o orientation-requested=3 \
  -o cm-calibration=true \
  /tmp/label-llama/calibration.ps
```

Compare physical printing latency with previous tests.

## Verified printing configuration

The calibration job printed almost immediately with no extra labels when submitted with `cm-calibration=true`. This bypasses the color-management lookups associated with the earlier delays.

Use these options explicitly for every application print job:

```text
PageSize=w72h154.1
orientation-requested=3
cm-calibration=true
```

`scripts/test-print.sh` now includes these options.

## Python environment and Stream Deck discovery

Use system packages for Pillow and a virtual environment for application
dependencies:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install Flask waitress streamdeck

.venv/bin/python - <<'PY'
from StreamDeck.DeviceManager import DeviceManager

decks = DeviceManager().enumerate()
print(f"Stream Deck devices found: {len(decks)}")
for deck in decks:
    print(f"Model: {deck.deck_type()}, keys: {deck.key_count()}")
PY
```

## Stream Deck USB permissions

Discovery found one 15-key device, reported by the library as
"Stream Deck Original". Configure access for the service account
(replace `mg` on other installations):

```sh
sudo tee /etc/udev/rules.d/70-label-llama-streamdeck.rules >/dev/null <<'RULE'
SUBSYSTEM=="usb", ATTR{idVendor}=="0fd9", ATTR{idProduct}=="00a5", OWNER="mg", MODE="0600"
RULE
sudo udevadm control --reload-rules
```

Unplug and reconnect the Stream Deck, then verify access:

```sh
.venv/bin/python - <<'PY'
from StreamDeck.DeviceManager import DeviceManager

decks = DeviceManager().enumerate()
if not decks:
    raise SystemExit("No Stream Deck found")

deck = decks[0]
try:
    deck.open()
    print(f"Opened successfully: {deck.deck_type()}, {deck.key_count()} keys")
finally:
    deck.close()
PY
```

## First application release

Includes a text editor, PNG preview, PDF printing, authenticated REST API,
SQLite submission history, and a Stream Deck date/time button (top left).
Other keys are blank. Editable saved presets and button mappings are future work.

The API uses CUPS as its print queue. History records submissions, not proof
of physical printing. Do not retry timed-out requests without checking CUPS.
No automatic replay of historical jobs occurs on restart.

### Copy the release from your workstation

Download `label-llama-app.tar.gz` and run from your workstation:

```sh
scp ~/Downloads/label-llama-app.tar.gz mg@fm-pi-kitchen1.local:/home/mg/
```

### Install on the Pi

The archive does not overwrite the existing README or calibration script.

```sh
cd /home/mg/label-llama
tar -xzf /home/mg/label-llama-app.tar.gz
cat INSTALL.md >> README.md
sudo apt install -y fonts-dejavu-core
.venv/bin/python -m pip install -r requirements.txt
```

Create the configuration once; an existing file is preserved. The token
is printed locally so you can enter it into the browser. Do not commit it.

```sh
.venv/bin/python - <<'PY'
import os
import secrets
from pathlib import Path

path = Path('.env')
if not path.exists():
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as output:
        output.write('LABEL_LLAMA_TOKEN=' + secrets.token_hex(24) + '\n')
        output.write('LABEL_LLAMA_TIMEZONE=America/New_York\n')
        output.write('LABEL_LLAMA_PRINTER=label_llama\n')
print(path.read_text())
PY
```

The following unit files assume user `mg` and `/home/mg/label-llama`.
Adjust these paths and the udev rule on other systems.

```sh
sudo install -m 644 systemd/label-llama.service /etc/systemd/system/
sudo install -m 644 systemd/label-llama-deck.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now label-llama.service label-llama-deck.service
systemctl --no-pager --full status label-llama.service label-llama-deck.service
```

Open `http://fm-pi-kitchen1.local:8080` on your local network. Enter the token
value from `.env`, preview a label, then submit one print. The Stream Deck's
top-left button submits one current-date/time label. Accepted jobs show
"Queued" on that button; this does not confirm a physical print.

The service listens on all interfaces on port 8080 and uses plain HTTP.
Use it on your trusted LAN; do not forward this port to the internet.
The token is required by every API endpoint and stays only in browser memory.

### REST API

All API requests require `Authorization: Bearer YOUR_TOKEN`.

- `POST /api/preview`: JSON `text`, `font_size` (10–48), `copies` (1–10); returns PNG.
- `POST /api/print`: same JSON; returns HTTP 202 with local ID and CUPS response.
- `POST /api/presets/current-datetime/print`: generates one date/time label.
- `GET /api/jobs`: most recent 30 submission records.

Text must fit within the printable area. Add line breaks or reduce the font
size if the API returns a fit error. CUPS options are explicitly supplied:
`PageSize=w72h154.1`, `orientation-requested=3`, `cm-calibration=true`.

### Diagnostics

```sh
sudo journalctl -u label-llama -u label-llama-deck -n 80 --no-pager
lpstat -W not-completed -o label_llama
```

### Source control

`.gitignore` excludes the virtual environment, API token, and job database.

```sh
git status --short
```

Back up the `data/` directory separately if submission history matters.

## Diagnose Stream Deck resets

The web interface printed successfully, but the Stream Deck repeatedly
reset and did not print. Inspect the helper before changing configuration:

```sh
sudo journalctl -u label-llama-deck -n 100 --no-pager
systemctl show label-llama-deck \
  -p ActiveState -p SubState -p NRestarts
```

## Stream Deck reconnect-loop fix

In `deck.py`, replace `deck.is_connected()` with `deck.connected()` for streamdeck 0.10.0.
Then restart and inspect the helper:

```sh
sudo systemctl restart label-llama-deck
sudo journalctl -u label-llama-deck --since "1 minute ago" --no-pager
```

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

## GitHub authentication and initial publishing

Install GitHub CLI and authenticate through a browser:

```sh
sudo apt install -y gh
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git
```

Once the project has a local commit, create and push a private repository.
Run this only when the GitHub repository and origin remote do not yet exist:

```sh
gh repo create label-llama --private --source=. --remote=origin --push
```

For subsequent updates, review and commit changes, then run `git push`.
Credentials, `.env`, the virtual environment, and runtime data must stay
out of source control.
