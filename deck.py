import json
import logging
import os
import threading
import time
from urllib.request import Request, urlopen

from PIL import ImageDraw, ImageFont
from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper
from presets import DESCRIPTIONS, MODES, MODE_TITLES, stamp

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ['LABEL_LLAMA_TOKEN']
TIMEZONE = os.environ.get('LABEL_LLAMA_TIMEZONE', 'America/New_York')
URL = 'http://127.0.0.1:8080/api/stamps/print'
state_lock = threading.RLock()
page = 'descriptions'
description = ''
busy = False
status = ''


def icon(deck, key, text, color='#245b43', size=11):
    image = PILHelper.create_image(deck, background=color)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', size)
    while size > 7 and any(draw.textbbox((0, 0), line, font=font)[2] > image.width - 6 for line in text.splitlines()):
        size -= 1
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', size)
    draw.multiline_text((image.width / 2, image.height / 2), text, font=font, fill='white', anchor='mm', align='center', spacing=4)
    with deck:
        deck.set_key_image(key, PILHelper.to_native_format(deck, image))


def display(deck):
    # Caller holds state_lock, including during refresh and page transitions.
    for key in range(15):
        if page == 'descriptions':
            if key < len(DESCRIPTIONS):
                icon(deck, key, DESCRIPTIONS[key])
            elif key == 14:
                icon(deck, key, 'N/A\nNo heading', '#53565c')
            else:
                icon(deck, key, '', '#101713')
        elif key < len(MODES):
            mode = MODES[key]
            lines = stamp('', mode, timezone=TIMEZONE)
            icon(deck, key, MODE_TITLES[mode] + '\n' + '\n'.join(lines), size=10)
        elif key == 10:
            icon(deck, key, 'Back', '#53565c')
        elif key == 12:
            icon(deck, key, description or 'No heading', '#354950')
        elif key == 14:
            icon(deck, key, status, '#8b3030' if status.startswith('Check') else '#705818')
        else:
            icon(deck, key, '', '#101713')


def pressed(deck, key, down):
    global page, description, busy, status
    if not down:
        return
    with state_lock:
        if busy:
            return
        if page == 'descriptions':
            if key < len(DESCRIPTIONS):
                description = DESCRIPTIONS[key]
            elif key == 14:
                description = ''
            else:
                return
            page, status = 'times', ''
            display(deck)
            return
        if key == 10:
            page, status = 'descriptions', ''
            display(deck)
            return
        if key >= len(MODES):
            return
        payload = {'description': description, 'mode': MODES[key], 'copies': 1}
        busy, status = True, 'Sending'
        display(deck)

    def work():
        global page, busy, status
        success = False
        try:
            request = Request(URL, data=json.dumps(payload).encode(), headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'})
            with urlopen(request, timeout=30) as response:
                result = json.load(response)
            logging.info('Submitted job %s: %s', result['id'], payload)
            success = True
            with state_lock:
                status = 'Queued'
                display(deck)
            time.sleep(1)
        except Exception:
            logging.exception('Submission failed; check queue before retrying')
        finally:
            with state_lock:
                busy = False
                status = '' if success else 'Check\nqueue'
                if success:
                    page = 'descriptions'
                try:
                    display(deck)
                except Exception:
                    logging.exception('Could not update display')
    threading.Thread(target=work, daemon=True).start()


while True:
    deck = None
    try:
        decks = DeviceManager().enumerate()
        if not decks:
            time.sleep(5)
            continue
        deck = decks[0]
        deck.open()
        with state_lock:
            page, status = 'descriptions', ''
            deck.reset()
            deck.set_brightness(35)
            display(deck)
        deck.set_key_callback(pressed)
        logging.info('Stream Deck connected')
        refresh = time.monotonic()
        while deck.connected() and deck.is_open():
            time.sleep(2)
            with state_lock:
                if page == 'times' and not busy and time.monotonic() - refresh >= 15:
                    display(deck)
                    refresh = time.monotonic()
    except Exception:
        logging.exception('Stream Deck disconnected or unavailable')
    finally:
        if deck is not None:
            try:
                deck.close()
            except Exception:
                pass
    time.sleep(5)
