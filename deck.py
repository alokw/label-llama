import json
import logging
import os
import threading
import time
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFont
from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ['LABEL_LLAMA_TOKEN']
URL = 'http://127.0.0.1:8080/api/presets/current-datetime/print'
busy = threading.Lock()


def icon(deck, text, color):
    image = PILHelper.create_image(deck, background=color)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 12)
    draw.multiline_text((image.width / 2, image.height / 2), text, font=font, fill='white', anchor='mm', align='center')
    with deck:
        deck.set_key_image(0, PILHelper.to_native_format(deck, image))


def pressed(deck, key, state):
    if key != 0 or not state or not busy.acquire(blocking=False):
        return
    def work():
        try:
            icon(deck, 'Sending', '#705818')
            request = Request(URL, data=b'{}', headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'})
            with urlopen(request, timeout=30) as response:
                result = json.load(response)
            logging.info('Submitted job %s', result['id'])
            icon(deck, 'Queued', '#245b43')
        except Exception:
            logging.exception('Submission failed; check queue before retrying')
            try:
                icon(deck, 'Check\nqueue', '#8b3030')
            except Exception:
                pass
        finally:
            time.sleep(2)
            try:
                icon(deck, 'Date /\ntime', '#245b43')
            except Exception:
                pass
            busy.release()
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
        deck.reset()
        deck.set_brightness(35)
        icon(deck, 'Date /\ntime', '#245b43')
        deck.set_key_callback(pressed)
        logging.info('Stream Deck connected')
        while deck.is_connected():
            time.sleep(2)
    except Exception:
        logging.exception('Stream Deck disconnected or unavailable')
    finally:
        if deck is not None:
            try:
                deck.close()
            except Exception:
                pass
    time.sleep(5)
