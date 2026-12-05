import json
import logging
import os
import time
from urllib.request import Request, urlopen

from StreamDeck.DeviceManager import DeviceManager
from StreamDeck.ImageHelpers import PILHelper
from deckui import DeckUI

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ['LABEL_LLAMA_TOKEN']
TIMEZONE = os.environ.get('LABEL_LLAMA_TIMEZONE', 'America/New_York')
API = 'http://127.0.0.1:8080'


class HttpBackend:
    def call(self, path, body=None, timeout=30):
        request = Request(API + path, data=None if body is None else json.dumps(body).encode(),
                          headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'})
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def print_stamp(self, description, mode):
        return self.call('/api/stamps/print', {'description': description, 'mode': mode, 'copies': 1})

    def reprint(self, job_id):
        return self.call(f'/api/jobs/{int(job_id)}/reprint', {})

    def history(self):
        return self.call('/api/history', timeout=5)


class HardwareScreen:
    def __init__(self, deck):
        self.deck = deck
        self.size = deck.key_image_format()['size']

    def show(self, key, image):
        native = PILHelper.to_native_format(self.deck, image)
        with self.deck:
            self.deck.set_key_image(key, native)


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
        ui = DeckUI(HardwareScreen(deck), HttpBackend(), TIMEZONE)
        ui.render()
        deck.set_key_callback(lambda _deck, key, down: down and ui.press(key))
        logging.info('Stream Deck connected')
        while deck.connected() and deck.is_open():
            time.sleep(2)
            ui.tick()
    except Exception:
        logging.exception('Stream Deck disconnected or unavailable')
    finally:
        if deck is not None:
            try:
                deck.close()
            except Exception:
                pass
    time.sleep(5)
