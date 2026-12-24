"""Device simulators for tests and the GUI. They model only measured behaviour.

Anything not measured on the real device raises NotModelled instead of inventing a reply.
Every packet received is kept in `tx` so tests can assert what would have been sent.
"""
from . import fixtures, keyboard as kb, mouse as ms


class NotModelled(Exception):
    pass


class SimKeyboard:
    """Wired keyboard: reads 80/81/82/83/88/89 and set-mapping, as measured 2026-12-19."""

    def __init__(self, name='Omarchy', slots=None, volume=2, flags=0):
        self.name, self.volume, self.flags = name, volume, flags
        self.slots = dict(slots if slots is not None else
                          {0x6C: 0x68, 0x6D: 0x69, 0x74: 0x6C, 0x75: 0x6D})
        self.tx = []
        self.unsolicited = 0  # set >0 to make drain() report pending reports

    @staticmethod
    def _reply(*body):
        return bytes([kb.REPLY, *body]).ljust(33, b'\0')

    def exchange(self, packet):
        self.tx.append(bytes(packet))
        if len(packet) != 33:
            raise NotModelled(f'{len(packet)}-byte packet')
        if packet[0] != kb.REPORT:
            # Measured once: report 0x89 + zeros was answered 54 E4 09 00.
            return self._reply(0xE4, 0x09)
        op = packet[1]
        if op == 0x89:
            return self._reply(0x89, self.volume)
        if op == 0x88:
            return self._reply(0x88, self.flags)
        if op == 0x82:
            return self._reply(0x82)
        if op == 0x80:
            raw = self.name.encode('utf-16-be')
            if len(raw) > 28:
                raise NotModelled('multi-chunk name')
            return self._reply(0x80, len(raw), 0, *raw)
        if op == 0x81:
            keys = sorted(k for k, u in self.slots.items() if u is not None)
            if len(keys) > 15:
                raise NotModelled('multi-chunk remap list')
            return self._reply(0x81, *[b for k in keys for b in (k, 0x07)])
        if op == 0x83:
            usage = self.slots.get(packet[2])
            return self._reply(0x83, packet[2], *([0x07, 0x00, usage] if usage else []))
        if bytes(packet[:8]) == kb.SET_PREFIX[:8] and packet[9:11] == b'\x07\x00' \
                and not any(packet[12:]):
            key, usage = packet[8], packet[11]
            if usage == 0:
                raise NotModelled('usage 0 (disable key) not measured')
            if usage == key:
                self.slots.pop(key, None)
            else:
                self.slots[key] = usage
            return self._reply(0xE4, 0x08)
        raise NotModelled(f'keyboard op {op:#04x}')

    def drain(self, wait=0.0):
        n, self.unsolicited = self.unsolicited, 0
        return n


class SimMouse:
    """Wired R8 reads, plus the measured rate and side-button writes."""

    def __init__(self, replies=None):
        self.replies = {q: fixtures.mouse_reply(q) for q in fixtures.MOUSE}
        self.replies.update(replies or {})
        self.tx = []

    def exchange(self, packet):
        self.tx.append(bytes(packet))
        for query in ms.QUERIES:
            if packet == ms.request(query):
                if query not in self.replies:
                    raise NotModelled(f'mouse {query} not measured')
                return self.replies[query]
        if packet in tuple(ms.rate_request(hz) for hz in ms.RATE_HZ):
            reply = bytearray(self.replies['rate'])
            if len(reply) < 16:
                raise NotModelled('rate reply too short to update')
            reply[5] = packet[6]
            self.replies['rate'] = bytes(reply)
            return bytes([0x21, 0x06, 0x0D, 0x14]).ljust(64, b'\0')
        if packet in tuple(ms.dpi_request(dpi) for dpi in ms.DPI_STAGES):
            reply = bytearray(self.replies['stage'])
            if len(reply) < 20:
                raise NotModelled('stage reply too short to update')
            reply[5] = packet[6]
            reply[6:8] = packet[7:9]
            self.replies['stage'] = bytes(reply)
            return bytes([0x21, 0x06, 0x12, 0x14]).ljust(64, b'\0')
        if packet in tuple(ms.button_request(index, fkey)
                           for index in (5, 6) for fkey in range(13, 25)):
            reply = bytearray(self.replies['buttons-5'])
            if len(reply) < 16:
                raise NotModelled('button reply too short to update')
            if packet[6] == 5:
                reply[8], reply[9] = 9, packet[7]
            else:
                reply[14], reply[15] = 10, packet[7]
            self.replies['buttons-5'] = bytes(reply)
            return bytes([0x21, 0x06, 0x10, 0x14]).ljust(64, b'\0')
        raise NotModelled('mouse packet ' + bytes(packet[:8]).hex(' '))

    def drain(self, wait=0.0):
        return 0


class SimReceiver:
    """R8 receiver with a linked mouse: the link check and relayed reads, as measured 2026-12-24.

    `awake=False`: only the receiver's immediate report comes, as seen once with an idle mouse.
    The wireless rate write is modelled; the not-linked reply and other writes are not measured."""

    def __init__(self, linked=True, awake=True):
        self.linked, self.awake = linked, awake
        self.replies = {q: fixtures.receiver_reply(q) for q in fixtures.MOUSE_RECEIVER}
        self.tx, self.pending = [], []

    def exchange(self, packet):
        self.tx.append(bytes(packet))
        if packet == ms.LINK_REQUEST:
            if not self.linked:
                raise NotModelled('not-linked reply not measured')
            return bytes([0x26, 0x03, 0x0A, 0x11, 0x01]).ljust(64, b'\0')
        for query in ms.QUERIES:
            if packet == ms.request(query):
                if query not in self.replies:
                    raise NotModelled(f'mouse {query} not measured')
                if self.awake:
                    self.pending.append(self.replies[query])
                now = bytearray(64)
                now[:4] = 0x21, packet[2], packet[3], 0x01
                now[4:40] = packet[5:41]  # parameters echoed
                now[40] = 0x14
                return bytes(now)
        if packet in tuple(ms.rate_request(hz, relayed=True) for hz in ms.RADIO_RATES):
            if self.awake:
                reply = bytearray(self.replies['rate'])
                reply[5] = packet[6]
                self.replies['rate'] = bytes(reply)
                self.pending.append((bytes([0x01, 0x06, 0x0D, 0x14]) + packet[5:21]).ljust(64, b'\0'))
            now = bytearray(64)
            now[0], now[1:40], now[40] = 0x21, packet[2:41], 0x14
            return bytes(now)
        raise NotModelled('receiver packet ' + bytes(packet[:8]).hex(' '))

    def receive(self):
        if not self.pending:
            raise TimeoutError('no reply; no retry')
        return self.pending.pop(0)

    def drain(self, wait=0.0):
        return 0
