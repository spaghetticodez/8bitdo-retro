"""Retro R8 mouse (2dc8:5205), wired, interface 2.

Request: unnumbered 64-byte output report, sent as 65 bytes with a leading zero.
Body: 01 class command MODE [params], MODE 01 = read, 04 = write (measured 2026-12-19).
Reply to a read: 21 class command 11 + payload. Write ACK: 21 class command 14.

The only writes that can be built are the measured ones: any reported poll rate
(250, 500, 1000, 2000, 4000, 8000 Hz), a DPI stage from the reported table
(800, 1200, 1600, 2400, 3200, 6400), and either side button to F13–F24.
Factory reset, custom DPI values, lift, wheel, name and every other button
cannot be built.

Through the 2.4 GHz receiver (2dc8:5206, interface 2; measured 2026-12-24) the read
requests are the same. The receiver answers at once with 21 class command 01, then
relays the mouse's reply, which starts 01 instead of 21. No relayed reply means the
mouse is asleep or off. The receiver itself answers the link check 06 03 0a 01 with
26 03 0a 11 01 when a mouse is linked. The wireless link has its own rate setting
with five entries (no 8000 Hz). The only write that can be sent through the receiver
is that rate (all five measured 2026-12-24): the cable packet with count 5 and the
five-entry table, acknowledged by the mouse with 01 06 0d 14.
"""
import struct

LINK_REQUEST = bytes([0, 6, 3, 0x0A, 1]).ljust(65, b'\0')
LINK_REPLY = bytes([0x26, 3, 0x0A, 0x11])


class Asleep(TimeoutError):
    """The receiver took the request but the mouse did not answer."""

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
# Rate write carries this table. Every index was round-tripped on 2026-12-19 or 2026-12-24.
RATE_HZ = {250: 0, 500: 1, 1000: 2, 2000: 3, 4000: 4, 8000: 5}
RATE_TABLE = struct.pack('<6H', 250, 500, 1000, 2000, 4000, 8000)
# Through the receiver: five rates, same order; the sixth table word is zero.
RADIO_RATES = (250, 500, 1000, 2000, 4000)
# Active stage only. The six values are the table this mouse reported; custom values are not written.
DPI_STAGES = (800, 1200, 1600, 2400, 3200, 6400)
# Write index 5/6; the read-back uses internal indices 9/10 (measured).
BUTTON_FN = {5: 0xF3, 6: 0xF4}
WRITE_ACK = {'rate': bytes([0x21, 0x06, 0x0D, 0x14]),
             'dpi': bytes([0x21, 0x06, 0x12, 0x14]),
             'button': bytes([0x21, 0x06, 0x10, 0x14])}
FROZEN = ('version', 'edition', 'lift')
NEEDED = ('version', 'dpi', 'hz', 'lift', 'slots')


def request(query):
    group, command, *params = QUERIES[query]
    return bytes([0, 1, group, command, 1, *params]).ljust(65, b'\0')


def _frame(body):
    body = bytes(body)
    if not body or body[0] != 1 or len(body) > 64:
        raise ValueError('mouse report')
    return bytes([0]) + body.ljust(64, b'\0')


def rate_request(hz, relayed=False):
    """Measured rate write. `hz` is one of the rates the mouse reports for that connection:
    six by cable, five through the receiver (the wireless rate)."""
    try:
        index = RATE_HZ[hz]
    except (KeyError, TypeError):
        raise ValueError('rate write not measured') from None
    if not relayed:
        return _frame([1, 6, 0x0D, 4, 6, index, 0, 0, 0, 0, *RATE_TABLE])
    if isinstance(hz, bool) or hz not in RADIO_RATES:
        raise ValueError('rate write not measured')
    return _frame([1, 6, 0x0D, 4, 5, index, 0, 0, 0, 0, *RATE_TABLE[:10]])


def dpi_request(dpi):
    """Select a reported DPI stage. Does not rewrite the stage table."""
    try:
        index = DPI_STAGES.index(dpi)
    except (ValueError, TypeError):
        raise ValueError('dpi stage not measured') from None
    return _frame([1, 6, 0x12, 4, 6, index, *struct.pack('<H', dpi)])


def button_request(index, fkey=None):
    """Side button 5 or 6 to F13–F24. The default is the measured F15/F16 pair."""
    if index not in (5, 6):
        raise ValueError('button write not measured')
    if fkey is None:
        fkey = 15 if index == 5 else 16
    if not isinstance(fkey, int) or isinstance(fkey, bool) or not 13 <= fkey <= 24:
        raise ValueError('button write not measured')
    return _frame([1, 6, 0x10, 4, 0, index, *struct.pack('<I', 228 + fkey)])


def shown_packet(packet):
    """Popup hex. Keeps structural zeros and drops only the 64-byte pad."""
    if len(packet) < 11 or packet[0] != 0 or packet[1] != 1:
        raise ValueError('mouse report')
    end = {bytes([6, 0x10]): 11, bytes([6, 0x12]): 9, bytes([6, 0x0D]): 23}.get(packet[2:4])
    if end is None:
        raise ValueError('mouse report')
    return packet[:end].hex(' ')


def check_write_ack(kind, reply, lead=0x21):
    if len(reply) != 64 or reply[:4] != bytes([lead]) + WRITE_ACK[kind][1:]:
        raise ValueError(f'no {kind} ack')


def plan_settings(live, desired):
    """Packets to make `live` match `desired`. Sends nothing.

    Only a reported poll rate, a reported DPI stage, and side buttons F13–F24
    may differ. Order: rate, DPI stage, button 5, button 6.
    """
    for side in (live, desired):
        slots = side.get('slots')
        if any(k not in side for k in NEEDED) or not isinstance(slots, (list, tuple)) or len(slots) != 2:
            raise ValueError('settings shape')
    if any(live.get(k) != desired.get(k) for k in FROZEN):
        raise ValueError('setting not measured for write')
    packets = []
    if desired['hz'] != live['hz']:
        packets.append(rate_request(desired['hz']))
    if desired['dpi'] != live['dpi']:
        packets.append(dpi_request(desired['dpi']))
    for index, have, want in ((5, live['slots'][0], desired['slots'][0]),
                              (6, live['slots'][1], desired['slots'][1])):
        if have == want:
            continue
        if not 13 <= want <= 24:
            raise ValueError('button target not measured')
        packets.append(button_request(index, want))
    return packets


def check_reply(query, reply, lead=0x21):
    if len(reply) != 64 or reply[:4] != bytes([lead, *QUERIES[query][:2], 0x11]):
        raise ValueError(f'unexpected {query} reply: {len(reply)} bytes, header {reply[:4].hex()}')


def parse_settings(data, rates=6):
    """data: {query: payload (reply[4:])} for SETTINGS. Refuses an unrecognised layout.

    `rates` is the size of the rate table: 6 by cable, 5 through the receiver."""
    stage, rate, buttons = (data[q] for q in ('stage', 'rate', 'buttons-5'))
    dpi = struct.unpack_from('<H', stage, 2)[0]
    if (rates not in (5, 6) or data['edition'][3] != 1 or stage[0] != 6 or stage[1] >= 6
            or not 50 <= dpi <= 26000 or rate[0] != rates or rate[1] >= rates
            or buttons[:3] != bytes([9, 5, 2]) or buttons[4] != 9 or buttons[10] != 10
            or data['lift'][0] not in (1, 2)):
        raise ValueError('unrecognized mouse layout')
    hz = struct.unpack_from(f'<{rates}H', rate, 4)[rate[1]]
    if hz not in tuple(RATE_HZ)[:rates]:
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
    """`relayed=True`: the transport is the 2.4 GHz receiver: reads and the wireless rate."""

    def __init__(self, transport, relayed=False):
        self.t, self.relayed = transport, relayed

    def linked(self):
        """Ask the receiver whether a mouse is linked. Never sent to a wired mouse."""
        if not self.relayed:
            raise ValueError('link check is for the receiver')
        reply = self.t.exchange(LINK_REQUEST)
        if len(reply) != 64 or reply[:4] != LINK_REPLY:
            raise ValueError('unexpected link reply')
        return reply[4] == 1

    def _relayed(self, packet):
        """One request through the receiver: its immediate report, then the mouse's answer."""
        reply = self.t.exchange(packet)
        if len(reply) != 64 or reply[:4] != bytes([0x21, *packet[2:5]]):
            raise ValueError('unexpected receiver report')
        try:
            return self.t.receive()
        except TimeoutError:
            raise Asleep('mouse did not answer; no retry') from None

    def read(self, query):
        if not self.relayed:
            reply = self.t.exchange(request(query))
            check_reply(query, reply)
            return reply
        reply = self._relayed(request(query))
        check_reply(query, reply, 0x01)
        return reply

    def settings(self):
        return parse_settings({q: self.read(q)[4:] for q in SETTINGS}, 5 if self.relayed else 6)

    def _cable_only(self):
        if self.relayed:
            raise ValueError('write through receiver not measured')

    def set_rate(self, hz):
        """Send one measured rate write (the wireless rate when relayed). No retry."""
        if self.relayed:
            reply = self._relayed(rate_request(hz, relayed=True))
            check_write_ack('rate', reply, 0x01)
            return reply
        reply = self.t.exchange(rate_request(hz))
        check_write_ack('rate', reply)
        return reply

    def set_dpi(self, dpi):
        """Select one reported DPI stage. No retry."""
        self._cable_only()
        reply = self.t.exchange(dpi_request(dpi))
        check_write_ack('dpi', reply)
        return reply

    def set_button(self, index, fkey=None):
        """Send one side-button write. No retry."""
        self._cable_only()
        reply = self.t.exchange(button_request(index, fkey))
        check_write_ack('button', reply)
        return reply
