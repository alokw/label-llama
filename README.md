# Label Llama

Print small kitchen labels from a browser, a Stream Deck, or another system on your local network. Label Llama runs on a Raspberry Pi and prints to a USB DYMO LabelWriter 4XL.

The app includes a text editor with previews, kitchen description/date presets, a REST API, a Stream Deck interface with a Re-print menu, and a Stream Deck emulator in the browser. Services start automatically at boot; no desktop session is required.

## Verified setup

| Component | Configuration |
| --- | --- |
| Computer | Raspberry Pi 2, 1 GB RAM, ARMv7 |
| OS | Raspbian GNU/Linux 13 (trixie) |
| Python | 3.13 |
| Printer | USB DYMO LabelWriter 4XL (`0922:001f`) |
| Labels | 1 × 2⅛ inches, DYMO 30336 size |
| Controller | Stream Deck Scissor Keys, 15 keys (`0fd9:00a5`) |
| Timezone | `America/New_York`, with NTP enabled |
| Original deployment | `mg@fm-pi-kitchen1.local`, `/home/mg/label-llama` |

Browser and Stream Deck printing have both been verified on this hardware. Other printers, media sizes, and Stream Deck models may require code and driver changes.

## Everyday use

### Browser

Open **http://fm-pi-kitchen1.local:8080** (substitute your Pi's hostname or IP address).

No API key is needed: anyone who can reach the page can use it.

1. Enter custom text, choose a font size and copies, then preview and print.
2. Or choose a kitchen description and date/time option, then preview or print a date label.

The Stream Deck emulator, below the label sections, runs the same code as the physical deck as a separate virtual deck. With Dry run checked (the default) it shows the label that would print instead of printing it.

The shared Copies field applies to browser custom and kitchen-label printing. The standalone “Print date / time” shortcut and Stream Deck print one copy.

Text is centered. Custom labels support up to four lines and must fit within the printable area; reduce the font size or add line breaks if needed. Recent submissions, collapsed at the bottom of the page (click to open), shows the last 30 jobs accepted by the application with their source (deck, emulator or web) and a Reprint button.

**Submitted / Queued means CUPS accepted the job, not that the physical label has printed.** Preview and print requests calculate preset timestamps separately, so a preview does not freeze the time for a later print.

### Stream Deck

Choose a description on the first screen:

| | | | | |
| --- | --- | --- | --- | --- |
| PUMP’D | MIXED | PREP’D | PACK’D | COOK’D |
| BAKED | FROZEN | OPEN’D | — | — |
| N/A | — | — | — | Re-print |

Keys show abbreviated names so every key uses the same font size; labels print the full word. N/A omits the description. **Re-print** opens the last 10 distinct labels printed from the Stream Deck or emulator (newest first; labels printed from the browser are left out); press one to print an exact copy, including its original date and time, or Back to return:

| | | | | |
| --- | --- | --- | --- | --- |
| Newest label | 2nd | 3rd | 4th | 5th |
| 6th | 7th | 8th | 9th | 10th |
| Back | — | — | — | Status |

Selecting a description opens the time screen:

| | | | | |
| --- | --- | --- | --- | --- |
| −2h | −1h | **NOW** | +1h | +2h |
| −2d | −1d | **TODAY** | +1d | +2d |
| Back | — | — | — | Status |

Each key shows what it will print, with the adjustment underneath. Top-row keys show the date above the time and print both; second-row keys print the date only. Font sizes are fixed for each kind of text, so they never vary between keys. For example, at **11/07/26, 5:21p**:

| Key | Prints |
| --- | --- |
| −2h / −1h | 11/07/26 3:00p / 4:00p |
| NOW | 11/07/26 5:21p |
| +1h / +2h | 11/07/26 6:00p / 7:00p |
| −2d / −1d | 11/05/26 / 11/06/26 |
| TODAY | 11/07/26 |
| +1d / +2d | 11/08/26 / 11/09/26 |

Rounded options floor to the current hour, then apply the offset. The date adjusts across midnight. Offsets use elapsed hours across daylight-saving transitions. Keys refresh within a few seconds when the minute changes, and the backend calculates the final timestamp when the print request arrives.

After successful submission, the deck briefly shows Queued and returns to the description screen. Additional presses are ignored during submission. On failure, Check queue appears; inspect CUPS before retrying to avoid duplicates. Back returns without printing.

Labels with descriptions use a **10pt bold heading** and **18pt regular date/time** on separate lines. N/A uses **21pt bold date/time**. Dates use `MM/DD/YY`; times use a 12-hour clock with lowercase `a` or `p`.

## Install on another Pi

Commands below run on the Pi unless marked otherwise. Examples assume account `mg` and project path `/home/mg/label-llama`. Change the account, paths, hostname, timezone, printer URI, and USB IDs as appropriate. The supplied systemd files also contain the account and project path.

### 1. Connect and install prerequisites

From your computer:

```sh
ssh mg@fm-pi-kitchen1.local
```

On the Pi:

```sh
sudo apt update
sudo apt install -y \
  git gh cups printer-driver-dymo \
  python3-venv python3-pil fonts-dejavu-core \
  libhidapi-libusb0
sudo usermod -aG lpadmin mg
sudo systemctl enable --now cups
```

Log out and reconnect for the group membership to apply. Inspect hardware and clock configuration:

```sh
cat /etc/os-release
uname -m
python3 --version
free -m
lsusb
timedatectl status
```

Ensure the clock is synchronized and the system timezone is correct. Application presets use `LABEL_LLAMA_TIMEZONE`; the calibration script uses the system timezone.

### 2. Authenticate and clone

For a headless Pi, suppress automatic browser launching:

```sh
BROWSER=true gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git
```

Open **https://github.com/login/device** on your computer and enter the one-time code displayed on the Pi. If prompted to press Enter to open a browser, press Enter; no browser should launch on the Pi.

```sh
cd /home/mg
gh repo clone alokw/label-llama
cd /home/mg/label-llama
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
```

The virtual environment uses the OS-installed Pillow package to avoid building it on the Pi. Flask, Waitress, and the Stream Deck library are installed from `requirements.txt`.

### 3. Configure the printer

Discover the USB URI and installed driver:

```sh
sudo lpinfo -v
sudo lpinfo -m | grep -i '4xl'
```

The verified driver is `dymo:0/cups/model/lw4xl.ppd`. Use your printer's actual URI; the serial number below belongs to the original deployment:

```sh
sudo lpadmin \
  -p label_llama \
  -E \
  -v 'usb://DYMO/LabelWriter%204XL?serial=17052508500505' \
  -m 'dymo:0/cups/model/lw4xl.ppd'
sudo lpadmin -p label_llama -o PageSize=w72h154.1
lpstat -p label_llama
lpoptions -p label_llama -l
```

The driver names this stock `30336 1 in x 2-1/8 in`. The application supplies these options on every print:

```text
PageSize=w72h154.1
orientation-requested=3
cm-calibration=true
```

**Keep `cm-calibration=true`.** On the verified setup, repeated color-management timeouts delayed jobs; bypassing those lookups produced immediate printing without extra labels.

Submit one calibration label:

```sh
sh scripts/test-print.sh
```

Check that all four border edges are visible, text reads along the long edge, and only one label feeds. Before repeating a test, check for pending jobs:

```sh
lpstat -W not-completed -o label_llama
```

### 4. Allow Stream Deck USB access

This rule grants access only to account `mg` for the verified USB model:

```sh
sudo tee /etc/udev/rules.d/70-label-llama-streamdeck.rules >/dev/null <<'RULE'
SUBSYSTEM=="usb", ATTR{idVendor}=="0fd9", ATTR{idProduct}=="00a5", OWNER="mg", MODE="0600"
RULE
sudo udevadm control --reload-rules
```

Unplug and reconnect the Stream Deck. Before starting the helper, verify that the account can open it:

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

The library may report this device as “Stream Deck Original”; the verified unit exposes 15 keys. The helper uses the first discovered Stream Deck.

### 5. Create application configuration

Run from the project directory. This creates a private `.env` file if one does not already exist:

```sh
.venv/bin/python - <<'PY'
import os
from pathlib import Path

path = Path('.env')
if not path.exists():
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as output:
        output.write('LABEL_LLAMA_TIMEZONE=America/New_York\n')
        output.write('LABEL_LLAMA_PRINTER=label_llama\n')
print(path.read_text())
PY
```

| Variable | Purpose / default |
| --- | --- |
| `LABEL_LLAMA_TIMEZONE` | Preset timezone; `America/New_York` |
| `LABEL_LLAMA_PRINTER` | CUPS queue; `label_llama` |
| `LABEL_LLAMA_HOST` | Web bind address; `0.0.0.0` |
| `LABEL_LLAMA_DATA` | Runtime directory; `data/` beside `app.py` |

The port is currently fixed at **8080**. The helper calls the API at `127.0.0.1:8080`; keep that address reachable if changing the bind address.

### 6. Enable services

Review the unit files first if using a different username or project directory:

```sh
sudo install -m 644 systemd/label-llama.service /etc/systemd/system/
sudo install -m 644 systemd/label-llama-deck.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now label-llama.service label-llama-deck.service
systemctl --no-pager --full status label-llama label-llama-deck
systemctl is-enabled cups label-llama label-llama-deck
```

All three should be enabled. The application and helper restart on failure. The helper retries when the Stream Deck is unavailable. Neither requires an SSH login or desktop session. For a browser/API-only installation, enable only the application service and CUPS.

Open the browser interface and test a custom label, a described date label, and an N/A label. Test Back on the Stream Deck. A reboot followed by another test verifies the complete boot-time setup.

## REST API

The API has no authentication. JSON POST requests require `Content-Type: application/json`. Jobs are recorded with a source: the Stream Deck helper sends `X-Label-Llama-Source: deck`, the emulator records `emulator`, and everything else is `web`. Only deck and emulator jobs appear in `/api/history` (the Re-print menu).

| Method | Endpoint | Result |
| --- | --- | --- |
| POST | `/api/preview` | Custom label PNG |
| POST | `/api/print` | Submit a custom label |
| POST | `/api/stamps/preview` | Kitchen preset PNG |
| POST | `/api/stamps/print` | Submit a kitchen preset |
| POST | `/api/presets/current-datetime/print` | Submit one bold date/time label without a heading |
| GET | `/api/jobs` | Latest 30 application submission records |
| GET | `/api/history` | Last 10 distinct labels (for Re-print) |
| POST | `/api/jobs/<id>/preview` | PNG of a previous job |
| POST | `/api/jobs/<id>/reprint` | Print an exact copy of a previous job (optional `copies`) |
| GET | `/api/deck` | Emulator key images and state |
| POST | `/api/deck/press` | Emulator key press: `{"key": 0-14}` |
| POST | `/api/deck/dry-run` | Emulator dry run: `{"on": true}` |

Custom label body:

```json
{"text":"M3 screws\nStainless steel","font_size":18,"copies":1}
```

Text must be nonblank, at most 300 characters, and fit within four lines. Font size must be an integer from 10–48; copies must be an integer from 1–10. Defaults are 22pt and one copy.

Kitchen preset body:

```json
{"description":"PUMPED","mode":"now","copies":1}
```

Valid descriptions are the eight headings shown above or `""` for N/A. Modes are `now`, `minus2`, `minus1`, `hour`, `plus1`, `plus2` (date and time) and `dminus2`, `dminus1`, `date`, `dplus1`, `dplus2` (date only). Defaults are no heading, `now`, and one copy. The date/time shortcut endpoint needs no request body.

Successful submissions return HTTP **202** with `id`, `status: "submitted"`, and the CUPS response. Application IDs and CUPS job IDs are separate. History is not a live printer-status API. Invalid fields, unknown job IDs, or text overflow return **400**. Submission failures return **502**, and submission timeouts return **504**.

There is no idempotency mechanism. After a timeout or lost response, inspect CUPS before retrying; the first job may already have been accepted.

## Operations

### Update from GitHub

Commit or otherwise resolve local changes before pulling:

```sh
cd /home/mg/label-llama
git status --short
git pull --ff-only
.venv/bin/python -m pip install -r requirements.txt
sudo systemctl restart label-llama label-llama-deck
```

Reload the browser after frontend changes. If unit files change, reinstall them and run `sudo systemctl daemon-reload` before restarting services. Application presets and button assignments currently live in code, not editable saved templates.

### Logs and service control

```sh
systemctl --no-pager --full status label-llama label-llama-deck
sudo journalctl -u label-llama -u label-llama-deck -n 80 --no-pager
sudo systemctl restart label-llama label-llama-deck
```

Editing `.env` requires restarting both services. The application stores submission history in `data/jobs.sqlite3`. CUPS owns the actual print queue; restarting the app does not cancel CUPS jobs or automatically replay history.

### Backups and source control

`.gitignore` excludes `.env`, `.venv/`, `data/`, and Python cache files. Verify exclusions before staging files:

```sh
git check-ignore .env .venv/ data/
git status --short
```

Git stores source and documentation, not deployment configuration or submission history. Back up `.env` and back up `data/` separately if history matters. Stop both app services while copying the database for a consistent backup, then start them again. Keep a note of the printer URI, udev rule, and service-account paths for recovery.

For ordinary changes, review, stage specific files, commit, and push. If GitHub authentication needs refreshing, use the headless `gh auth login` command in the installation section. The repository already exists; do not run `gh repo create` again for deployments.

## Troubleshooting

### A job is accepted but does not print, or prints slowly

```sh
lpstat -p label_llama
lpstat -W not-completed -o label_llama
sudo tail -n 60 /var/log/cups/error_log
sudo journalctl -u cups -u colord --since '10 minutes ago' --no-pager -n 100
```

CUPS keeps each DYMO job open for about 10 seconds after the label comes out, so a second label submitted right after the first waits roughly 5 seconds. This is normal for this driver.

Do not repeatedly submit tests into a stalled queue. Confirm the USB printer is connected and powered on, media is loaded, and `cm-calibration=true` is present in print options. The “Color Manager: no profiles specified in PPD” status alone does not prove a job failed.

### Wrong size, extra feed, or clipped content

Confirm `PageSize=w72h154.1` and the actual 1 × 2⅛ inch stock. Inspect the driver's dimensions and printable margins:

```sh
lpoptions -p label_llama -l
sudo awk '/^\*(PageSize|PaperDimension|ImageableArea)/' /etc/cups/ppd/label_llama.ppd
```

The default queue initially used 4 × 6 inch media. The app rotates landscape artwork into the driver's portrait page; changing orientation independently may break alignment.

### Stream Deck flashes its logo or repeatedly resets

```sh
sudo journalctl -u label-llama-deck -n 100 --no-pager
systemctl show label-llama-deck -p ActiveState -p SubState -p NRestarts
```

An early version called the nonexistent `deck.is_connected()` method. Current code uses `deck.connected()`. Update old copies and restart the helper. An internal reconnect loop can occur even when systemd reports zero restarts.

For permission errors, verify the udev username and USB IDs, reload rules, then unplug and reconnect the device. Stop `label-llama-deck` before running a separate USB-open test so two processes do not compete for the controller.

### `lpinfo: command not found`

Use `sudo lpinfo`; on the verified installation its directory was outside the ordinary user's PATH.

### Printer-driver deprecation warning

The installed CUPS version warns that legacy printer drivers will stop working in a future version. Printing currently works with the verified DYMO driver. Revalidate driver support before a major CUPS or OS upgrade.

## How it works

```text
Browser / LAN clients ─┐   (the browser's Stream Deck emulator runs inside the app)
                      ├─ Flask + Waitress → label renderer → CUPS → USB DYMO
Stream Deck helper ────┘                         │
                                         SQLite submission history (with a reprint spec per job)
```

- `app.py`: REST API, rendering, CUPS submission, job history and sources, and the Stream Deck emulator.
- `presets.py`: shared description choices, time modes, and timestamp formatting.
- `deckui.py`: Stream Deck screens, key drawing, and navigation, shared by the physical deck and the web emulator.
- `deck.py`: USB controller and API requests for the physical deck.
- `templates/index.html`: browser interface, without a frontend build step.
- `scripts/test-print.sh`: physical calibration label.
- `systemd/`: service definitions for automatic startup.

The default service listens on all interfaces using plain HTTP. Use it on a trusted local network and do not forward port 8080 to the internet. There is no API key, so anyone who can reach port 8080 can print.
