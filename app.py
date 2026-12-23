import base64
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import threading
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, render_template, request, send_file
from PIL import Image, ImageDraw, ImageFont
from presets import DESCRIPTIONS, stamp

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LABEL_LLAMA_DATA', str(BASE / 'data')))
DATA.mkdir(parents=True, exist_ok=True)
PRINTER = os.environ.get('LABEL_LLAMA_PRINTER', 'label_llama')
TIMEZONE = ZoneInfo(os.environ.get('LABEL_LLAMA_TIMEZONE', 'America/New_York'))
FONTS = '/usr/share/fonts/truetype/dejavu/'
app = Flask(__name__, template_folder=str(BASE / 'templates'))
app.config['MAX_CONTENT_LENGTH'] = 16384


def database():
    db = sqlite3.connect(DATA / 'jobs.sqlite3', timeout=10)
    db.row_factory = sqlite3.Row
    return db


with database() as db:
    db.execute('CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, created TEXT, text TEXT, copies INTEGER, cups TEXT)')
    if 'spec' not in [row['name'] for row in db.execute('PRAGMA table_info(jobs)')]:
        # How to redraw the label exactly, for reprints (JSON).
        db.execute('ALTER TABLE jobs ADD COLUMN spec TEXT')
    if 'source' not in [row['name'] for row in db.execute('PRAGMA table_info(jobs)')]:
        # Where a job came from: deck, emulator or web. Web prints stay out of the Re-print menu.
        db.execute('ALTER TABLE jobs ADD COLUMN source TEXT')


class PrintError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def fields(data):
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    text = data.get('text', '')
    size = data.get('font_size', 22)
    if not isinstance(text, str) or not text.strip() or len(text) > 300:
        raise ValueError('Enter between 1 and 300 characters')
    if type(size) is not int or not 10 <= size <= 48:
        raise ValueError('Font size must be an integer from 10 to 48')
    return text.strip(), size, copies_of(data)


def copies_of(data):
    copies = data.get('copies', 1) if isinstance(data, dict) else 1
    if type(copies) is not int or not 1 <= copies <= 10:
        raise ValueError('Copies must be an integer from 1 to 10')
    return copies


def render_label(text, size):
    # Logical landscape page: 154 x 72 points; draw at 300 DPI.
    scale = 300 / 72
    image = Image.new('RGB', (round(154 * scale), 300), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONTS + 'DejaVuSans.ttf', round(size * scale))
    lines = text.splitlines()
    if len(lines) > 4:
        raise ValueError('Use at most four lines')
    boxes = [draw.textbbox((0, 0), line or ' ', font=font) for line in lines]
    line_height = round(size * scale * 1.2)
    max_width = round(134 * scale)
    total_height = (len(lines) - 1) * line_height + max(b[3] - b[1] for b in boxes)
    if any(b[2] - b[0] > max_width for b in boxes) or total_height > round(52 * scale):
        raise ValueError('Text does not fit: reduce font size or add a line break')
    y = (image.height - total_height) / 2
    for line, box in zip(lines, boxes):
        x = (image.width - (box[2] - box[0])) / 2
        draw.text((x - box[0], y - box[1]), line, fill='black', font=font)
        y += line_height
    return image


def render_lines(lines, heading):
    """Kitchen date label layout: optional small bold heading, then date and time."""
    image = Image.new('RGB', (round(154 * 300 / 72), 300), 'white')
    draw = ImageDraw.Draw(image)
    rows = []
    for index, line in enumerate(lines):
        top = heading and index == 0
        size = 10 if top else (18 if heading else 21)
        name = 'DejaVuSans-Bold.ttf' if top or not heading else 'DejaVuSans.ttf'
        font = ImageFont.truetype(FONTS + name, round(size * 300 / 72))
        rows.append((line, font, draw.textbbox((0, 0), line, font=font)))
    gap = 3 * 300 / 72
    height = sum(box[3] - box[1] for _, _, box in rows) + gap * (len(rows) - 1)
    if height > 52 * 300 / 72 or any(box[2] - box[0] > 134 * 300 / 72 for _, _, box in rows):
        raise ValueError('Preset does not fit the label')
    y = (image.height - height) / 2
    for line, font, box in rows:
        x = (image.width - (box[2] - box[0])) / 2
        draw.text((x - box[0], y - box[1]), line, font=font, fill='black')
        y += box[3] - box[1] + gap
    return image


def render_spec(spec):
    if spec['kind'] == 'stamp':
        return render_lines(spec['lines'], spec['heading'])
    return render_label(spec['text'], spec['font_size'])


def spec_text(spec):
    return '\n'.join(spec['lines']) if spec['kind'] == 'stamp' else spec['text']


DATE, TIME = re.compile(r'\d\d/\d\d/\d\d$'), re.compile(r'\d{1,2}:\d\d[ap]$')


def job_spec(row):
    if row['spec']:
        return json.loads(row['spec'])
    # Jobs printed before specs were recorded: recognise date labels by their shape.
    lines = row['text'].splitlines()
    heading = bool(lines) and lines[0] in DESCRIPTIONS
    rest = lines[1:] if heading else lines
    if 1 <= len(rest) <= 2 and DATE.match(rest[0]) and all(TIME.match(line) for line in rest[1:]):
        return {'kind': 'stamp', 'lines': lines, 'heading': heading}
    return {'kind': 'text', 'text': row['text'], 'font_size': 22}



with database() as db:
    for row in db.execute('SELECT * FROM jobs WHERE source IS NULL').fetchall():
        # Jobs from before sources were recorded: date labels came from the deck, custom text from the web.
        db.execute('UPDATE jobs SET source = ? WHERE id = ?',
                   ('deck' if job_spec(row)['kind'] == 'stamp' else 'web', row['id']))

def submit(spec, copies=1, source=None):
    """Send a label to CUPS and record it; returns the job as a dict."""
    if source is None:
        # The Stream Deck helper identifies itself; everything else is the browser or another client.
        source = 'deck' if request.headers.get('X-Label-Llama-Source') == 'deck' else 'web'
    image = render_spec(spec)
    # Same rotation as calibration: landscape artwork within portrait stock.
    image = image.transpose(Image.Transpose.ROTATE_90)
    with tempfile.TemporaryDirectory(prefix='label-llama-') as directory:
        path = Path(directory) / 'label.pdf'
        image.save(path, 'PDF', resolution=300.0)
        try:
            result = subprocess.run(
                ['lp', '-d', PRINTER, '-n', str(copies), '-o', 'PageSize=w72h154.1',
                 '-o', 'orientation-requested=3', '-o', 'cm-calibration=true', str(path)],
                capture_output=True, text=True, timeout=20, check=True,
                env={**os.environ, 'LC_ALL': 'C'},
            )
        except subprocess.TimeoutExpired:
            raise PrintError('Submission timed out; check the CUPS queue before retrying', 504)
        except (subprocess.CalledProcessError, FileNotFoundError):
            app.logger.exception('Print submission failed')
            raise PrintError('Print submission failed; check service logs and CUPS', 502)
    cups = result.stdout.strip()
    with database() as db:
        cursor = db.execute('INSERT INTO jobs(created,text,copies,cups,spec,source) VALUES (?,?,?,?,?,?)',
                            (datetime.now(TIMEZONE).isoformat(), spec_text(spec), copies, cups, json.dumps(spec), source))
        job_id = cursor.lastrowid
    return {'id': job_id, 'status': 'submitted', 'cups': cups}


def stamp_spec(data):
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    description = data.get('description', '')
    lines = stamp(description, data.get('mode', 'now'), timezone=str(TIMEZONE))
    return {'kind': 'stamp', 'lines': lines, 'heading': bool(description)}


def history(limit=10):
    """Most recent distinct labels from the Stream Deck (or emulator), newest first."""
    with database() as db:
        rows = db.execute("SELECT * FROM jobs WHERE source IS NOT 'web' ORDER BY id DESC LIMIT 300").fetchall()
    seen, items = set(), []
    for row in rows:
        spec = job_spec(row)
        key = json.dumps(spec, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        lines = spec['lines'] if spec['kind'] == 'stamp' else spec['text'].splitlines()
        items.append({'id': row['id'], 'created': row['created'], 'kind': spec['kind'],
                      'heading': spec.get('heading', False), 'lines': lines})
        if len(items) == limit:
            break
    return items


def job_by_id(job_id):
    with database() as db:
        row = db.execute('SELECT * FROM jobs WHERE id = ?', (job_id,)).fetchone()
    if row is None:
        raise ValueError('No such job')
    return job_spec(row)


def png(image):
    output = BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return output


@app.errorhandler(ValueError)
def invalid(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(PrintError)
def print_failed(error):
    return jsonify(error=str(error)), error.status


@app.get('/')
def home():
    return render_template('index.html')


@app.post('/api/preview')
def preview():
    text, size, _ = fields(request.get_json())
    return send_file(png(render_label(text, size)), mimetype='image/png')


@app.post('/api/print')
def print_custom():
    text, size, copies = fields(request.get_json())
    return jsonify(submit({'kind': 'text', 'text': text, 'font_size': size}, copies)), 202


@app.post('/api/stamps/preview')
def preview_stamp():
    return send_file(png(render_spec(stamp_spec(request.get_json()))), mimetype='image/png')


@app.post('/api/stamps/print')
def print_stamp():
    data = request.get_json()
    return jsonify(submit(stamp_spec(data), copies_of(data))), 202


@app.post('/api/presets/current-datetime/print')
def print_datetime():
    return jsonify(submit(stamp_spec({}))), 202


@app.get('/api/jobs')
def jobs():
    with database() as db:
        rows = db.execute('SELECT id, created, text, copies, cups, source FROM jobs ORDER BY id DESC LIMIT 30').fetchall()
    return jsonify([dict(row) for row in rows])


@app.get('/api/history')
def recent_labels():
    return jsonify(history())


@app.post('/api/jobs/<int:job_id>/preview')
def preview_job(job_id):
    return send_file(png(render_spec(job_by_id(job_id))), mimetype='image/png')


@app.post('/api/jobs/<int:job_id>/reprint')
def reprint(job_id):
    return jsonify(submit(job_by_id(job_id), copies_of(request.get_json(silent=True) or {}))), 202


# --- Stream Deck emulator: the same screens as deck.py, drawn into memory ---

class LocalBackend:
    dry_run = True
    preview = None

    def run(self, spec):
        if self.dry_run:
            self.preview = base64.b64encode(png(render_spec(spec)).getvalue()).decode()
            return {'id': None, 'dry_run': True}
        return submit(spec, source='emulator')

    def print_stamp(self, description, mode):
        return self.run(stamp_spec({'description': description, 'mode': mode}))

    def reprint(self, job_id):
        return self.run(job_by_id(job_id))

    def history(self):
        return history()


class VirtualScreen:
    size = (72, 72)  # Stream Deck MK.2 key

    def __init__(self):
        self.keys, self.version = [''] * 15, 0

    def show(self, key, image):
        self.keys[key] = base64.b64encode(png(image).getvalue()).decode()
        self.version += 1


emulator = None
emulator_lock = threading.Lock()


def virtual_deck():
    global emulator
    with emulator_lock:
        if emulator is None:
            from deckui import DeckUI
            emulator = DeckUI(VirtualScreen(), LocalBackend(), str(TIMEZONE))
        return emulator


@app.get('/api/deck')
def deck_state():
    ui = virtual_deck()
    ui.tick()
    with ui.lock:
        return jsonify(version=ui.screen.version, keys=ui.screen.keys,
                       dry_run=ui.backend.dry_run, preview=ui.backend.preview)


@app.post('/api/deck/press')
def deck_press():
    data = request.get_json()
    key = data.get('key') if isinstance(data, dict) else None
    if type(key) is not int or not 0 <= key < 15:
        raise ValueError('Key must be 0-14')
    virtual_deck().press(key)
    return deck_state()


@app.post('/api/deck/dry-run')
def deck_dry_run():
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get('on'), bool):
        raise ValueError('Expected {"on": true|false}')
    virtual_deck().backend.dry_run = data['on']
    return deck_state()


if __name__ == '__main__':
    from waitress import serve
    serve(app, host=os.environ.get('LABEL_LLAMA_HOST', '0.0.0.0'), port=8080, threads=4)
