"""Retro Mechanical Keyboard (2dc8:5200), wired, interface 2.

Requests are output report 0x52 + 32 bytes; replies input report 0x54 + 32 bytes.
Reads: 80 name, 81 remap list, 82 macro list, 83 one slot, 88 flags, 89 volume.
The only write is set-mapping (FA ... 71 key 07 00 usage); mapping a key to itself
removes the remap (measured 2026-12-19). Name, macro, flag, volume, switch-report and
firmware packets cannot be built here.
"""
import json
import os
from pathlib import Path
import re
import stat
import time

REPORT, REPLY = 0x52, 0x54
READS = {'profile': 0x80, 'remaps': 0x81, 'macros': 0x82, 'slot': 0x83,
         'flags': 0x88, 'volume': 0x89}
FIXED = ('volume', 'flags', 'profile', 'remaps', 'macros')
SET_PREFIX = bytes([REPORT, 0xFA, 0x03, 0x0C, 0x00, 0xAA, 0x09, 0x71])
ACK = bytes([REPLY, 0xE4, 0x08])
# Physical slots per upstream TCT, measured for these four on 2026-12-19.
SLOTS = {'A': 0x6D, 'B': 0x6C, 'K1': 0x74, 'K2': 0x75}


def pad(body):
    body = bytes(body)
    if not body or body[0] != REPORT or len(body) > 33:
        raise ValueError('report 0x52 only, at most 33 bytes')
    return body.ljust(33, b'\0')


def read_request(op, key=None):
    if op not in READS.values():
        raise ValueError(f'read op {op:#04x} not allowlisted')
    if (op == 0x83) != (key is not None):
        raise ValueError('a key goes with op 0x83 and only with it')
    if key is not None and not 1 <= key <= 0xFF:
        raise ValueError('key out of range')
    return pad([REPORT, op] + ([key] if key is not None else []))


def set_request(key, usage):
    """Map `key` to keyboard usage `usage`; usage == key removes the remap."""
    if not (1 <= key <= 0xFF and 1 <= usage <= 0xFF):
        raise ValueError('key and usage must be 1..255')
    return pad(SET_PREFIX + bytes([key, 0x07, 0x00, usage]))


def check_reply(packet, reply):
    if len(reply) != 33 or reply[:2] != bytes([REPLY, packet[1]]):
        raise ValueError(f'unexpected report {reply[:4].hex(" ")}')
    if packet[1] == 0x83 and reply[2] != packet[2]:
        raise ValueError('wrong slot')


def remap_keys(reply):
    """Keys in a single-chunk 54 81 reply. Refuses a continued list or non-keyboard entries."""
    if reply[32]:
        raise ValueError('remap list continues in another chunk; not handled')
    keys = []
    for i in range(2, 32, 2):
        if reply[i] == 0:
            break
        if reply[i + 1] != 0x07:
            raise ValueError(f'remap entry type {reply[i + 1]:02x} not handled')
        keys.append(reply[i])
    return keys


def slot_target(reply):
    """None if unmapped, else the usage of a plain keyboard mapping. Refuses other types."""
    if not any(reply[3:]):
        return None
    if reply[3] != 0x07 or reply[4] != 0 or any(reply[6:]):
        raise ValueError(f'slot {reply[2]:02x}: mapping type not handled: {reply[2:8].hex(" ")}')
    return reply[5]


def fkey(reply):
    """For the popup: 0 unmapped, 13..24 for a plain F13..F24 mapping, -1 anything else."""
    if not any(reply[3:]):
        return 0
    if reply[3:5] == b'\x07\x00' and 0x68 <= reply[5] <= 0x73 and not any(reply[6:]):
        return reply[5] - 91
    return -1


def profile_name(reply):
    """Profile name from a single-chunk 54 80 reply. Refuses odd lengths and markup."""
    size = reply[2]
    if reply[3] or size > 28 or size % 2:
        raise ValueError('unsupported name length')
    name = reply[4:4 + size].decode('utf-16-be')
    if not name.isprintable() or '<' in name or '>' in name:
        raise ValueError('unsupported name')
    return name


class Keyboard:
    """Requests over a transport (hid.Hidraw or sim.SimKeyboard).

    strict: after every reply, wait briefly and stop on any unsolicited report.
    """

    def __init__(self, transport, strict=True):
        self.t, self.strict = transport, strict
        self.acknowledged = 0

    def _settle(self):
        if self.strict and self.t.drain():
            raise ValueError('unsolicited report(s); stopping')

    def read(self, name, key=None):
        packet = read_request(READS[name], key)
        reply = self.t.exchange(packet)
        check_reply(packet, reply)
        self._settle()
        return reply

    def snapshot(self, extra_keys=()):
        """Raw replies {volume, flags, profile, remaps, macros, slot-XX} and parsed slots."""
        raw = {name: self.read(name) for name in FIXED}
        keys = sorted(set(remap_keys(raw['remaps'])) | set(extra_keys))
        for k in keys:
            raw[f'slot-{k:02x}'] = self.read('slot', k)
        return State(raw, {k: slot_target(raw[f'slot-{k:02x}']) for k in keys})

    def set_mapping(self, key, usage):
        reply = self.t.exchange(set_request(key, usage))
        if reply[:3] != ACK:
            raise ValueError(f'no 54 E4 08 (got {reply[:4].hex(" ")}); stopping')
        self.acknowledged += 1  # A failed drain cannot undo the ACK.
        self.t.drain()
        time.sleep(0.05)
        return reply


def _backup_file(directory, name, limit):
    # Pin the opened file for both checks and reads. A FIFO must not block open.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY,
                 dir_fd=directory)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError('invalid backup file')
        data = os.read(fd, limit + 1)
        if len(data) != info.st_size:
            raise ValueError('backup file changed or incomplete')
        return data
    finally:
        os.close(fd)


def _slot_manifest(pairs):
    slots = {}
    for name, usage in pairs:
        if not re.fullmatch('[0-9a-f]{2}', name) or name == '00' or int(name, 16) in slots:
            raise ValueError('invalid or duplicate slot')
        if usage is not None and (type(usage) is not int or not 1 <= usage <= 255):
            raise ValueError('invalid usage')
        slots[int(name, 16)] = usage
    return slots


class State:
    def __init__(self, raw, slots):
        self.raw, self.slots = raw, slots

    def save(self, folder):
        folder = Path(folder)
        for name, reply in self.raw.items():
            (folder / f'{name}.bin').write_bytes(reply)
        (folder / 'slots.json').write_text(
            json.dumps({f'{k:02x}': u for k, u in self.slots.items()}))

    @classmethod
    def load(cls, folder):
        # The configured root may be a symlink, never the snapshot or its files.
        directory = os.open(Path(folder), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            manifest = _backup_file(directory, 'slots.json', 4096)
            try:
                slots = json.loads(manifest.decode('utf-8'), object_pairs_hook=_slot_manifest)
            except RecursionError as exc:
                raise ValueError('nested backup manifest') from exc
            if not isinstance(slots, dict):
                raise ValueError('invalid backup manifest')

            # At most five fixed reports and one per nonzero byte-sized key.
            requests = {name: read_request(READS[name]) for name in FIXED}
            requests.update({f'slot-{k:02x}': read_request(READS['slot'], k) for k in slots})
            expected = {f'{name}.bin' for name in requests} | {'slots.json'}
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entry.name not in expected:
                        raise ValueError('unexpected backup entry')
                    expected.remove(entry.name)
            if expected:
                raise ValueError('incomplete backup')
            raw = {}
            for name, packet in requests.items():
                reply = _backup_file(directory, f'{name}.bin', 33)
                check_reply(packet, reply)
                raw[name] = reply
        finally:
            os.close(directory)

        if (set(remap_keys(raw['remaps'])) != {k for k, u in slots.items() if u is not None}
                or any(slot_target(raw[f'slot-{k:02x}']) != u for k, u in slots.items())):
            raise ValueError('backup reports disagree with manifest')
        return cls(raw, slots)


def plan(backup_slots, live_slots):
    """[(key, usage)] to turn live into backup: self-map extras first, then rewrite differences."""
    unmaps = [(k, k) for k in sorted(live_slots)
              if live_slots[k] is not None and backup_slots.get(k) is None]
    sets = [(k, u) for k, u in sorted(backup_slots.items())
            if u is not None and live_slots.get(k) != u]
    return unmaps + sets


def check_restorable(backup, live):
    """Refuse what set-mapping cannot restore: name, volume, flags or macros differ, or macros exist."""
    if any(live.raw['macros'][2:]) or any(backup.raw['macros'][2:]):
        raise ValueError('macros present; not handled')
    for name in ('volume', 'flags', 'profile'):
        if live.raw[name] != backup.raw[name]:
            raise ValueError(f'{name} differs from backup; not handled')


def compare(backup, after):
    """Names whose replies differ; slots absent from the backup must read back empty."""
    names = sorted(set(backup.raw) | set(after.raw))
    return [n for n in names if backup.raw.get(n) != after.raw.get(n)
            and not (n.startswith('slot-') and n not in backup.raw
                     and n in after.raw and not any(after.raw[n][3:]))]
