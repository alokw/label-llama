import hmac
import os
import sqlite3
import subprocess
import tempfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, render_template, request, send_file
from PIL import Image, ImageDraw, ImageFont
from presets import stamp

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LABEL_LLAMA_DATA', str(BASE / 'data')))
DATA.mkdir(parents=True, exist_ok=True)
TOKEN = os.environ.get('LABEL_LLAMA_TOKEN', '')
PRINTER = os.environ.get('LABEL_LLAMA_PRINTER', 'label_llama')
TIMEZONE = ZoneInfo(os.environ.get('LABEL_LLAMA_TIMEZONE', 'America/New_York'))
app = Flask(__name__, template_folder=str(BASE / 'templates'))
app.config['MAX_CONTENT_LENGTH'] = 16384


def database():
    db = sqlite3.connect(DATA / 'jobs.sqlite3', timeout=10)
    db.row_factory = sqlite3.Row
    return db


with database() as db:
    db.execute('CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, created TEXT, text TEXT, copies INTEGER, cups TEXT)')


@app.before_request
def authorize():
    if request.path.startswith('/api/'):
        if not TOKEN:
            return jsonify(error='Server API token is not configured'), 503
        supplied = request.headers.get('Authorization', '')
        if not hmac.compare_digest(supplied, 'Bearer ' + TOKEN):
            return jsonify(error='API key required'), 401


def fields(data):
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    text = data.get('text', '')
    size = data.get('font_size', 22)
    copies = data.get('copies', 1)
    if not isinstance(text, str) or not text.strip() or len(text) > 300:
        raise ValueError('Enter between 1 and 300 characters')
    if type(size) is not int or not 10 <= size <= 48:
        raise ValueError('Font size must be an integer from 10 to 48')
    if type(copies) is not int or not 1 <= copies <= 10:
        raise ValueError('Copies must be an integer from 1 to 10')
    return text.strip(), size, copies


def render_label(text, size):
    # Logical landscape page: 154 x 72 points; draw at 300 DPI.
    scale = 300 / 72
    image = Image.new('RGB', (round(154 * scale), 300), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', round(size * scale))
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


@app.errorhandler(ValueError)
def invalid(error):
    return jsonify(error=str(error)), 400


@app.get('/')
def home():
    return render_template('index.html')


@app.post('/api/preview')
def preview():
    text, size, _ = fields(request.get_json())
    image = render_label(text, size)
    output = BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return send_file(output, mimetype='image/png')


def print_job(data, image=None):
    text, size, copies = fields(data)
    if image is None:
        image = render_label(text, size)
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
            return jsonify(error='Submission timed out; check the CUPS queue before retrying'), 504
        except (subprocess.CalledProcessError, FileNotFoundError) as error:
            app.logger.exception('Print submission failed')
            return jsonify(error='Print submission failed; check service logs and CUPS'), 502
    cups = result.stdout.strip()
    with database() as db:
        cursor = db.execute('INSERT INTO jobs(created,text,copies,cups) VALUES (?,?,?,?)',
                            (datetime.now(TIMEZONE).isoformat(), text, copies, cups))
        job_id = cursor.lastrowid
    return jsonify(id=job_id, status='submitted', cups=cups), 202


@app.post('/api/print')
def print_custom():
    return print_job(request.get_json())


def render_stamp(data):
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    description = data.get('description', '')
    lines = stamp(description, data.get('mode', 'now'), timezone=str(TIMEZONE))
    image = Image.new('RGB', (round(154 * 300 / 72), 300), 'white')
    draw = ImageDraw.Draw(image)
    rows = []
    for index, line in enumerate(lines):
        heading = bool(description) and index == 0
        bold = heading or not description
        size = 10 if heading else (18 if description else 21)
        name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/' + name, round(size * 300 / 72))
        box = draw.textbbox((0, 0), line, font=font)
        rows.append((line, font, box))
    gap = 3 * 300 / 72
    height = sum(box[3] - box[1] for _, _, box in rows) + gap * (len(rows) - 1)
    if height > 52 * 300 / 72 or any(box[2] - box[0] > 134 * 300 / 72 for _, _, box in rows):
        raise ValueError('Preset does not fit the label')
    y = (image.height - height) / 2
    for line, font, box in rows:
        x = (image.width - (box[2] - box[0])) / 2
        draw.text((x - box[0], y - box[1]), line, font=font, fill='black')
        y += box[3] - box[1] + gap
    return image, '\n'.join(lines)


@app.post('/api/stamps/preview')
def preview_stamp():
    image, _ = render_stamp(request.get_json())
    output = BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return send_file(output, mimetype='image/png')


@app.post('/api/stamps/print')
def print_stamp():
    data = request.get_json()
    image, text = render_stamp(data)
    return print_job({'text': text, 'font_size': 18, 'copies': data.get('copies', 1)}, image=image)


@app.post('/api/presets/current-datetime/print')
def print_datetime():
    image, text = render_stamp({})
    return print_job({'text': text, 'font_size': 21, 'copies': 1}, image=image)


@app.get('/api/jobs')
def jobs():
    with database() as db:
        rows = db.execute('SELECT * FROM jobs ORDER BY id DESC LIMIT 30').fetchall()
    return jsonify([dict(row) for row in rows])


if __name__ == '__main__':
    from waitress import serve
    if not TOKEN:
        raise SystemExit('Set LABEL_LLAMA_TOKEN before starting')
    serve(app, host=os.environ.get('LABEL_LLAMA_HOST', '0.0.0.0'), port=8080, threads=2)
