"""Shared preset definitions and local-time formatting for API and Stream Deck."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

DESCRIPTIONS = ('PUMPED', 'MIXED', 'PREPARED', 'PACKED', 'COOKED', 'BAKED', 'FROZEN', 'OPENED')
# Hour offsets are from the current hour rounded down; day offsets print the date only.
OFFSETS = {'minus2': -2, 'minus1': -1, 'hour': 0, 'plus1': 1, 'plus2': 2}
DAY_OFFSETS = {'dminus2': -2, 'dminus1': -1, 'date': 0, 'dplus1': 1, 'dplus2': 2}
MODES = ('now', *OFFSETS, *DAY_OFFSETS)
MODE_TITLES = {
    'now': 'Now', 'minus2': '-2 hours', 'minus1': '-1 hour', 'hour': 'This hour', 'plus1': '+1 hour', 'plus2': '+2 hours',
    'dminus2': '-2 days', 'dminus1': '-1 day', 'date': 'Today', 'dplus1': '+1 day', 'dplus2': '+2 days',
}
# Stream Deck time page: top row hours, second row days.
DECK_MODES = ('minus2', 'minus1', 'now', 'plus1', 'plus2', 'dminus2', 'dminus1', 'date', 'dplus1', 'dplus2')


def moment(mode='now', now=None, timezone='America/New_York'):
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError('Unknown date/time option')
    zone = ZoneInfo(timezone)
    now = datetime.now(zone) if now is None else now.astimezone(zone)
    if mode in OFFSETS:
        floor = now.replace(minute=0, second=0, microsecond=0)
        # Elapsed-hour offsets also behave correctly across DST transitions.
        return datetime.fromtimestamp(floor.timestamp() + OFFSETS[mode] * 3600, zone)
    if mode in DAY_OFFSETS:
        return now + timedelta(days=DAY_OFFSETS[mode])
    return now


def clock(value):
    return f'{value.hour % 12 or 12}:{value.minute:02d}' + ('a' if value.hour < 12 else 'p')


def stamp(description='', mode='now', now=None, timezone='America/New_York'):
    if not isinstance(description, str) or description not in ('', *DESCRIPTIONS):
        raise ValueError('Unknown description')
    value = moment(mode, now, timezone)
    lines = ([description] if description else []) + [value.strftime('%m/%d/%y')]
    if mode not in DAY_OFFSETS:
        lines.append(clock(value))
    return lines
