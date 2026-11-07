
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
