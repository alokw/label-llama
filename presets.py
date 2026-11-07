"""Shared preset definitions and local-time formatting for API and Stream Deck."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

DESCRIPTIONS = ('PUMPED', 'MIXED', 'PREPARED', 'PACKED', 'COOKED', 'BAKED', 'FROZEN', 'OPENED')
MODES = ('now', 'date', 'minus2', 'minus1', 'hour', 'plus1', 'plus2')
OFFSETS = {'minus2': -2, 'minus1': -1, 'hour': 0, 'plus1': 1, 'plus2': 2}
MODE_TITLES = {'now': 'Now', 'date': 'Date only', 'minus2': '-2 hours', 'minus1': '-1 hour', 'hour': 'This hour', 'plus1': '+1 hour', 'plus2': '+2 hours'}


def stamp(description='', mode='now', now=None, timezone='America/New_York'):
    if not isinstance(description, str) or description not in ('', *DESCRIPTIONS):
        raise ValueError('Unknown description')
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError('Unknown date/time option')
    zone = ZoneInfo(timezone)
    now = datetime.now(zone) if now is None else now.astimezone(zone)
    moment = now
    if mode in OFFSETS:
        floor = now.replace(minute=0, second=0, microsecond=0)
        # Elapsed-hour offsets also behave correctly across DST transitions.
        moment = datetime.fromtimestamp(floor.timestamp() + OFFSETS[mode] * 3600, zone)
    date = moment.strftime('%m/%d/%y')
    time = f'{moment.hour % 12 or 12}:{moment.minute:02d}' + ('a' if moment.hour < 12 else 'p')
    lines = ([description] if description else []) + [date]
    if mode != 'date':
        lines.append(time)
    return lines
