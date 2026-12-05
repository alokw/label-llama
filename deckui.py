"""Stream Deck screens and key handling, independent of the hardware.

A screen provides `size` (key width, height) and `show(key, image)`.
A backend provides `print_stamp(description, mode)`, `history()` and `reprint(job_id)`.
deck.py drives the physical deck through the HTTP API; app.py drives the web emulator directly.
"""
import logging
import threading
import time

from PIL import Image, ImageDraw, ImageFont
from presets import DECK_MODES, DESCRIPTIONS, moment, stamp

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
BLANK, GREY, GREEN = '#101713', '#53565c', '#245b43'
HOUR, NOW, DAY, TODAY = '#245b43', '#2f8a5f', '#24485b', '#2f6f96'
CAPTIONS = {'minus2': '−2h', 'minus1': '−1h', 'now': 'NOW', 'plus1': '+1h', 'plus2': '+2h',
            'dminus2': '−2d', 'dminus1': '−1d', 'date': 'TODAY', 'dplus1': '+1d', 'dplus2': '+2d'}
# Short names keep every description key at the same font size; labels still print the full word.
SHORT = {'PUMPED': 'PUMP’D', 'MIXED': 'MIXED', 'PREPARED': 'PREP’D', 'PACKED': 'PACK’D',
         'COOKED': 'COOK’D', 'BAKED': 'BAKED', 'FROZEN': 'FROZEN', 'OPENED': 'OPEN’D'}
BACK, NONE, REPRINT, STATUS = 10, 10, 14, 14
PAD = 4
_fonts = {}


def font(size):
    if size not in _fonts:
        _fonts[size] = ImageFont.truetype(FONT, size)
    return _fonts[size]


def fit(draw, texts, width, height, largest):
    """Largest font size at which every one of the (multi-line) texts fits the box."""
    if isinstance(texts, str):
        texts = [texts]
    for size in range(largest, 6, -1):
        boxes = [draw.multiline_textbbox((0, 0), text, font=font(size), spacing=max(1, size // 6), align='center')
                 for text in texts]
        if all(b[2] - b[0] <= width and b[3] - b[1] <= height for b in boxes):
            return size
    return 7


def sizes(size):
    """Fixed font sizes per key role, from worst-case text, so sizes never vary between keys."""
    width, height = size
    draw = ImageDraw.Draw(Image.new('RGB', size))
    inner = width - 2 * PAD
    caption = fit(draw, [*CAPTIONS.values(), *SHORT.values(), '12/31'], inner, round(height * 0.2), round(height * 0.2))
    band = caption + 2
    return {
        'caption': caption,
        'menu': fit(draw, [*SHORT.values(), 'N/A', 'BACK', 'RE-\nPRINT'], inner, height - 2 * PAD, height),
        'clock': fit(draw, ['12:59p', '12/31'], inner, height - 2 * PAD - 2 * band, height),
        'history': fit(draw, ['12/31\n12:59p'], inner, height - 2 * PAD - band, height),
        'band': band,
    }


def short_time(value):
    hour = f'{value.hour % 12 or 12}'
    return hour + (f':{value.minute:02d}' if value.minute else '') + ('a' if value.hour < 12 else 'p')


def short_date(text):
    """'12/04/26' -> '12/4'."""
    month, day, *_ = text.split('/')
    return f'{int(month)}/{int(day)}'


def draw_key(size, spec, scale):
    """spec: (color, main text, main size role or None to fit, caption above, caption below)."""
    color, main, role, top, bottom = spec
    image = Image.new('RGB', size, color)
    draw = ImageDraw.Draw(image)
    width, height = size
    small, band = scale['caption'], scale['band']
    y0, y1 = PAD, height - PAD
    if top:
        draw.text((width / 2, PAD), top, font=font(small), fill='#d8e6df', anchor='mt')
        y0 += band
    if bottom:
        draw.text((width / 2, height - PAD), bottom, font=font(small), fill='#d8e6df', anchor='mb')
        y1 -= band
    if main:
        s = scale[role] if role else fit(draw, main, width - 2 * PAD, y1 - y0, height)
        draw.multiline_text((width / 2, (y0 + y1) / 2), main, font=font(s), fill='white', anchor='mm',
                                 align='center', spacing=max(1, s // 6))
    return image


class DeckUI:
    def __init__(self, screen, backend, timezone):
        self.screen, self.backend, self.timezone = screen, backend, timezone
        self.lock = threading.RLock()
        self.page, self.description, self.busy, self.status = 'descriptions', '', False, ''
        self.items = []
        self.shown = {}
        self.scale = sizes(screen.size)

    def spec(self, key):
        if self.page == 'descriptions':
            if key < len(DESCRIPTIONS):
                return (GREEN, SHORT[DESCRIPTIONS[key]], 'menu', None, None)
            if key == NONE:
                return (GREY, 'N/A', 'menu', None, None)
            if key == REPRINT:
                return (GREY, 'RE-\nPRINT', 'menu', None, None)
            return (BLANK, '', None, None, None)
        if self.page == 'times' and key < len(DECK_MODES):
            mode = DECK_MODES[key]
            value = moment(mode, timezone=self.timezone)
            date = f'{value.month}/{value.day}'
            if key < 5:
                return (NOW if mode == 'now' else HOUR, short_time(value), 'clock', date, CAPTIONS[mode])
            return (TODAY if mode == 'date' else DAY, date, 'clock', None, CAPTIONS[mode])
        if self.page == 'history' and key < 10:
            if key >= len(self.items):
                return (BLANK, '', None, None, None)
            item = self.items[key]
            lines = list(item['lines'])
            top = lines.pop(0) if item.get('heading') and len(lines) > 1 else None
            if item.get('kind') != 'stamp':
                return ('#3b4f63', '\n'.join(lines), None, top, None)
            lines = [short_date(line) if index == 0 else line for index, line in enumerate(lines)]
            return ('#3b4f63', '\n'.join(lines), 'history', SHORT.get(top, top), None)
        if key == BACK:
            return (GREY, 'BACK', 'menu', None, None)
        if key == STATUS and self.status:
            return ('#8b3030' if self.status.startswith('Check') else '#705818', self.status, None, None, None)
        return (BLANK, '', None, None, None)

    def render(self):
        # Only redraw keys whose content changed (the clock keys change once a minute).
        with self.lock:
            for key in range(15):
                spec = self.spec(key)
                if self.shown.get(key) != spec:
                    self.screen.show(key, draw_key(self.screen.size, spec, self.scale))
                    self.shown[key] = spec

    tick = render

    def go(self, page, status=''):
        self.page, self.status = page, status
        self.render()

    def press(self, key):
        with self.lock:
            if self.busy:
                return
            if self.page == 'descriptions':
                if key < len(DESCRIPTIONS) or key == NONE:
                    self.description = DESCRIPTIONS[key] if key < len(DESCRIPTIONS) else ''
                    self.go('times')
                elif key == REPRINT:
                    try:
                        self.items = self.backend.history()[:10]
                        self.go('history')
                    except Exception:
                        logging.exception('Could not load print history')
                        self.go('history', 'Check\nserver')
                return
            if key == BACK:
                self.go('descriptions')
                return
            if self.page == 'times' and key < len(DECK_MODES):
                job = lambda mode=DECK_MODES[key], description=self.description: self.backend.print_stamp(description, mode)
            elif self.page == 'history' and key < len(self.items):
                job = lambda job_id=self.items[key]['id']: self.backend.reprint(job_id)
            else:
                return
            self.busy = True
            self.go(self.page, 'Sending')
        threading.Thread(target=self.work, args=(job,), daemon=True).start()

    def work(self, job):
        success = False
        try:
            result = job()
            logging.info('Submitted job %s', result.get('id'))
            success = True
            with self.lock:
                self.go(self.page, 'Dry\nrun' if result.get('dry_run') else 'Queued')
            time.sleep(1)
        except Exception:
            logging.exception('Submission failed; check queue before retrying')
        finally:
            with self.lock:
                self.busy = False
                try:
                    if success:
                        self.go('descriptions')
                    else:
                        self.go(self.page, 'Check\nqueue')
                except Exception:
                    logging.exception('Could not update display')
