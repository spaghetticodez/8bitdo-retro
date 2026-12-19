"""Retro R8 mouse (2dc8:5205), wired, interface 2. Read-only.

Request: unnumbered 64-byte output report, sent as 65 bytes with a leading zero.
Body: 01 class command MODE [params], MODE 01 = read, 04 = write (measured 2026-12-19).
Reply: 21 class command 11 + payload. MODE is fixed at 01 here; a write cannot be built.
"""
import struct

# name: (class, command, params...)
QUERIES = {
    'version': (4, 4), 'edition': (6, 0x25), 'left': (6, 0x27),
    'lift': (6, 0x26), 'speed': (6, 0x24), 'direction': (6, 0x23),
    'dpi-x': (6, 0x28, 0), 'dpi-y': (6, 0x28, 1), 'stage': (6, 0x12),
    'rate': (6, 0x0d), 'name-1': (6, 0x1c, 0, 0, 10, 0),
    'name-2': (6, 0x1c, 0, 0, 42, 0),
    **{f'buttons-{i}': (6, 0x14, 9, i, 2) for i in (1, 3, 5, 7)},
}
SETTINGS = ('version', 'edition', 'stage', 'rate', 'lift', 'buttons-5')


def request(query):
    group, command, *params = QUERIES[query]
    return bytes([0, 1, group, command, 1, *params]).ljust(65, b'\0')


def check_reply(query, reply):
    if len(reply) != 64 or reply[:4] != bytes([0x21, *QUERIES[query][:2], 0x11]):
        raise ValueError(f'unexpected {query} reply: {len(reply)} bytes, header {reply[:4].hex()}')


def parse_settings(data):
    """data: {query: payload (reply[4:])} for SETTINGS. Refuses an unrecognised layout."""
    stage, rate, buttons = (data[q] for q in ('stage', 'rate', 'buttons-5'))
    dpi = struct.unpack_from('<H', stage, 2)[0]
    if (data['edition'][3] != 1 or stage[0] != 6 or stage[1] >= 6
            or not 50 <= dpi <= 26000 or rate[0] != 6 or rate[1] >= 6
            or buttons[:3] != bytes([9, 5, 2]) or buttons[4] != 9 or buttons[10] != 10
            or data['lift'][0] not in (1, 2)):
        raise ValueError('unrecognized mouse layout')
    hz = struct.unpack_from('<6H', rate, 4)[rate[1]]
    if hz not in (250, 500, 1000, 2000, 4000, 8000):
        raise ValueError('unknown rate')
    slots = []
    for pos in (3, 9):
        fn = struct.unpack_from('<I', buttons, pos + 2)[0]
        slots.append(-1 if buttons[pos] else 0 if fn == 255
                     else fn - 228 if 241 <= fn <= 252 else -1)
    v = data['version']
    return {'version': f'{v[8]}.{v[14]:02d}', 'dpi': dpi, 'hz': hz,
            'lift': data['lift'][0], 'slots': slots}


class Mouse:
    def __init__(self, transport):
        self.t = transport

    def read(self, query):
        reply = self.t.exchange(request(query))
        check_reply(query, reply)
        return reply

    def settings(self):
        return parse_settings({q: self.read(q)[4:] for q in SETTINGS})
