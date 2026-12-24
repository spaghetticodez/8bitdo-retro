"""One snapshot per action for the popup, plus the guarded keyboard and mouse Apply (docs/apply.md)."""
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile

from retro import backup_root, hid, keyboard as kb, mouse

DEVICES = hid.DEVICES
discover = hid.discover
KB = {'profile': ('profile', None), **{name: ('slot', key) for name, key in kb.SLOTS.items()}}
MOUSE = mouse.SETTINGS
parse_mouse = mouse.parse_settings


class Logged:
    """Prints every request to stderr before it is sent."""

    def __init__(self, transport, node):
        self.t, self.node = transport, node

    def exchange(self, packet):
        print(self.node, 'interface 2 TX', packet.hex(' '), file=sys.stderr, flush=True)
        return self.t.exchange(packet)

    def receive(self):
        return self.t.receive()

    def drain(self, wait=0.15):
        return self.t.drain(wait)


def read_keyboard(transport):
    k = kb.Keyboard(transport, strict=False)
    data = {q: k.read(*KB[q]) for q in KB}
    return {'profile': kb.profile_name(data['profile']),
            'slots': [kb.fkey(data[q]) for q in ('A', 'B', 'K1', 'K2')]}


def read_mouse(transport):
    return mouse.Mouse(transport).settings()


BACKUPS = None  # default: retro.backup_root(); tests may set a folder
SLOT_ORDER = ('A', 'B', 'K1', 'K2')


def parse_tokens(tokens):
    """['A:14:15', ...] -> [(slot, from, to)]. Refuses anything outside the grammar."""
    if not 1 <= len(tokens) <= 4:
        raise ValueError('one to four changes')
    changes = []
    for token in tokens:
        match = re.fullmatch(r'(A|B|K1|K2):(0|1[3-9]|2[0-4]):(1[3-9]|2[0-4])', token)
        if not match:
            raise ValueError('bad change')
        slot, old, new = match[1], int(match[2]), int(match[3])
        if old == new:
            raise ValueError('no-op change')
        changes.append((slot, old, new))
    if len({slot for slot, _, _ in changes}) != len(changes):
        raise ValueError('slot repeated')
    return changes


def checked_plan(k, changes):
    """Re-read the keyboard; refuse unless every slot still shows what the operator saw."""
    state = k.snapshot(kb.SLOTS.values())
    if not kb.profile_name(state.raw['profile']):
        raise ValueError('unnamed profile')
    if any(state.raw['macros'][2:]):
        raise ValueError('macros present')
    for slot, old, _ in changes:
        if kb.fkey(state.raw[f'slot-{kb.SLOTS[slot]:02x}']) != old:
            raise ValueError('changed since read')
    writes = [(kb.SLOTS[slot], 0x5B + new) for slot, _, new in changes]  # F13 = usage 0x68
    return state, writes


def summary(state):
    return {'profile': kb.profile_name(state.raw['profile']),
            'slots': [kb.fkey(state.raw[f'slot-{kb.SLOTS[s]:02x}']) for s in SLOT_ORDER]}


def plan_keyboard(transport, tokens):
    changes = parse_tokens(tokens)
    _, writes = checked_plan(kb.Keyboard(transport), changes)
    return {'plan': [{'slot': slot, 'from': old, 'to': new,
                      'packet': kb.set_request(key, usage).rstrip(bytes(1)).hex(' ')}
                     for (slot, old, new), (key, usage) in zip(changes, writes)]}


def apply_keyboard(transport, tokens, root=None):
    changes = parse_tokens(tokens)
    root = Path(root) if root else (BACKUPS or backup_root())
    k = kb.Keyboard(transport)
    before, writes = checked_plan(k, changes)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='popup-apply-', dir=root))
    before.save(folder)
    # From the first write on, every failure is an uncertain result, never a refusal.
    try:
        for key, usage in writes:
            k.set_mapping(key, usage)
        after = k.snapshot(kb.SLOTS.values())
        expected = dict(before.slots)
        expected.update(writes)
        ok = (all(after.raw[n] == before.raw[n] for n in ('volume', 'flags', 'profile', 'macros'))
              and {k_: u for k_, u in after.slots.items() if u is not None}
              == {k_: u for k_, u in expected.items() if u is not None})
        data = summary(after)
    except Exception:
        return {'applied': False, 'uncertain': True, 'written': k.acknowledged, 'backup': str(folder)}
    return {'applied': ok, 'written': k.acknowledged, 'backup': str(folder), 'data': data}


# Undo (docs/apply.md): restore the newest popup-apply backup.
BACKUP_NAME = re.compile(r'popup-apply-[a-z0-9_]{8}')
PAIR = re.compile(r'(6c|6d|74|75):([0-9a-f]{2}):([0-9a-f]{2})')  # key:current usage (00 unmapped):target
# Self-map (unmap) measured on the device for these keys only (docs/protocol-notes.md).
MEASURED_UNMAP = {0x47, 0x48, 0x75}
SLOT_OF = {key: slot for slot, key in kb.SLOTS.items()}


def undo_pairs(live, writes):
    return [f'{key:02x}:{live.slots.get(key) or 0:02x}:{usage:02x}' for key, usage in writes]


def latest_backup(root):
    newest = None
    with os.scandir(root) as entries:
        for index, entry in enumerate(entries):
            if index >= 4096:
                raise ValueError('too many backup entries')
            if not BACKUP_NAME.fullmatch(entry.name) or not entry.is_dir(follow_symlinks=False):
                continue
            candidate = (entry.stat(follow_symlinks=False).st_mtime_ns, entry.name)
            if newest is None or candidate > newest:
                newest = candidate
    if newest is None:
        raise ValueError('no backup')
    return newest[1]


def checked_undo(k, root, name):
    if not BACKUP_NAME.fullmatch(name):
        raise ValueError('no backup')
    backup = kb.State.load(Path(root) / name)
    if any(key not in SLOT_OF and usage is None for key, usage in backup.slots.items()):
        raise ValueError('unexpected popup slot')
    live = k.snapshot(set(backup.slots) | set(kb.SLOTS.values()))
    kb.check_restorable(backup, live)
    writes = kb.plan(backup.slots, live.slots)
    if any(key not in SLOT_OF for key, _ in writes):
        raise ValueError('changed outside popup')
    if any(usage == key and key not in MEASURED_UNMAP for key, usage in writes):
        raise ValueError('unmap not measured')
    return backup, live, writes


def plan_undo(transport, root=None):
    root = Path(root) if root else (BACKUPS or backup_root())
    name = latest_backup(root)
    _, live, writes = checked_undo(kb.Keyboard(transport), root, name)
    if not writes:
        raise ValueError('nothing to undo')
    current = summary(live)['slots']
    pairs = undo_pairs(live, writes)
    return {'backup': name, 'plan': [
        {'slot': SLOT_OF[key], 'from': current[SLOT_ORDER.index(SLOT_OF[key])],
         'to': 0 if usage == key else usage - 0x5B if 0x68 <= usage <= 0x73 else -1,
         'pair': pair,
         'packet': kb.set_request(key, usage).rstrip(bytes(1)).hex(' ')}
        for (key, usage), pair in zip(writes, pairs)]}


def apply_undo(transport, name, pairs, root=None):
    root = Path(root) if root else (BACKUPS or backup_root())
    if not pairs or len(pairs) > 4 or not all(PAIR.fullmatch(p) for p in pairs):
        raise ValueError('bad change')
    k = kb.Keyboard(transport)
    backup, live, writes = checked_undo(k, root, name)
    if undo_pairs(live, writes) != pairs:
        raise ValueError('plan changed')
    saved = Path(tempfile.mkdtemp(prefix='popup-undo-', dir=root))
    live.save(saved)
    try:
        for key, usage in writes:
            k.set_mapping(key, usage)
        after = k.snapshot(set(backup.slots) | set(kb.SLOTS.values()))
        restored = kb.compare(backup, after) == []
        data = summary(after)
    except Exception:
        return {'restored': False, 'uncertain': True, 'written': k.acknowledged, 'backup': str(saved)}
    return {'restored': restored, 'written': k.acknowledged, 'backup': str(saved), 'data': data}


def read_device(kind, node):
    with hid.Hidraw(node, hid.KEYBOARD if kind == 'keyboard' else hid.MOUSE, timeout=0.6) as t:
        return (read_keyboard if kind == 'keyboard' else read_mouse)(Logged(t, node))


def read_receiver(node):
    """Mouse settings through the 2.4 GHz receiver. Read-only; asks the mouse only if linked."""
    with hid.Hidraw(node, hid.MOUSE_RECEIVER, timeout=0.6) as t:
        device = mouse.Mouse(Logged(t, node), relayed=True)
        if not device.linked():
            return {'link': 'off'}
        try:
            return {'link': 'linked', 'data': device.settings()}
        except mouse.Asleep:
            return {'link': 'asleep'}


def snapshot(action, found=None):
    if action not in ('scan', 'keyboard', 'mouse'):
        raise ValueError('unknown action')
    found = discover() if found is None else found
    result = hid.classify(found)
    if action != 'scan' and result[action] == 'wired':
        result['data'] = read_device(action, '/dev/' + found[DEVICES[action][0]][0])
    elif action == 'mouse' and result['mouse'] == 'receiver' and len(found[DEVICES['mouse'][1]]) == 1:
        result.update(read_receiver('/dev/' + found[DEVICES['mouse'][1]][0]))
    return result


def open_mouse(found=None, radio_ok=False):
    """(node, transport, relayed). The receiver is opened only for a wireless rate change."""
    found = discover() if found is None else found
    state = hid.classify(found)['mouse']
    if state == 'wired':
        node = '/dev/' + found[DEVICES['mouse'][0]][0]
        return node, hid.Hidraw(node, hid.MOUSE), False
    if radio_ok and state == 'receiver' and len(found[DEVICES['mouse'][1]]) == 1:
        node = '/dev/' + found[DEVICES['mouse'][1]][0]
        return node, hid.Hidraw(node, hid.MOUSE_RECEIVER), True
    raise ValueError('no single wired mouse')


def parse_mouse_tokens(tokens):
    """['hz:1000:250', 'dpi:1200:800'] -> [(field, old, new)]."""
    if not 1 <= len(tokens) <= 4:
        raise ValueError('bad change')
    changes, seen = [], set()
    allowed = {'hz': set(mouse.RATE_HZ), 'dpi': set(mouse.DPI_STAGES),
               'front': set(range(13, 25)), 'rear': set(range(13, 25))}
    for token in tokens:
        match = re.fullmatch(r'(hz|dpi|front|rear):([0-9]+):([0-9]+)', token)
        if not match:
            raise ValueError('bad change')
        kind, old, new = match[1], int(match[2]), int(match[3])
        if kind in seen or old == new or old not in allowed[kind] or new not in allowed[kind]:
            raise ValueError('bad change')
        seen.add(kind)
        changes.append((kind, old, new))
    return changes


def _mouse_packet(kind, new, relayed=False):
    if kind == 'hz':
        return mouse.rate_request(new, relayed)
    if relayed:
        raise ValueError('bad change')
    if kind == 'dpi':
        return mouse.dpi_request(new)
    return mouse.button_request(5 if kind == 'front' else 6, new)


def _shown(live, kind):
    if kind == 'front':
        return live['slots'][0]
    if kind == 'rear':
        return live['slots'][1]
    return live[kind]


def checked_mouse(transport, changes, relayed=False):
    live = mouse.Mouse(transport, relayed).settings()
    for kind, old, _ in changes:
        if _shown(live, kind) != old:
            raise ValueError('changed since read')
    return live


def plan_mouse(transport, tokens, relayed=False):
    changes = parse_mouse_tokens(tokens)
    packets = [_mouse_packet(kind, new, relayed) for kind, _, new in changes]
    checked_mouse(transport, changes, relayed)
    return {'plan': [{'field': kind, 'from': old, 'to': new, 'packet': mouse.shown_packet(packet)}
                     for (kind, old, new), packet in zip(changes, packets)]}


def apply_mouse(transport, tokens, root=None, relayed=False):
    changes = parse_mouse_tokens(tokens)
    if relayed:
        radio_rate_only(changes)
    root = Path(root) if root else (BACKUPS or backup_root())
    device = mouse.Mouse(transport, relayed)
    live = checked_mouse(transport, changes, relayed)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='popup-mouse-', dir=root))
    (folder / 'before.json').write_text(json.dumps(live))
    written = 0
    try:
        for kind, _, new in changes:
            if kind == 'hz':
                device.set_rate(new)
            elif kind == 'dpi':
                device.set_dpi(new)
            else:
                device.set_button(5 if kind == 'front' else 6, new)
            written += 1
        after = device.settings()
        # Confirmed only if the requested values read back and nothing else moved.
        expected = json.loads(json.dumps(live))
        for kind, _, new in changes:
            if kind in ('front', 'rear'):
                expected['slots'][0 if kind == 'front' else 1] = new
            else:
                expected[kind] = new
        applied = after == expected
    except Exception:
        return {'applied': False, 'uncertain': True, 'written': written, 'backup': str(folder)}
    return {'applied': applied, 'written': written, 'backup': str(folder), 'data': after}


def radio_rate_only(changes):
    """Through the receiver only the wireless rate was measured (docs/protocol-notes.md)."""
    if any(kind != 'hz' or old not in mouse.RADIO_RATES or new not in mouse.RADIO_RATES
           for kind, old, new in changes):
        raise ValueError('no single wired mouse')


def change_mouse(action, tokens, found=None):
    """mouseplan / mouseapply. Tokens are validated before the device opens.

    By cable: rate, DPI stage, side buttons. Through the receiver: the wireless rate only."""
    changes = parse_mouse_tokens(tokens)
    if action not in ('mouseplan', 'mouseapply'):
        raise ValueError('bad change')
    try:
        radio_rate_only(changes)
        radio_ok = True
    except ValueError:
        radio_ok = False
    node, device, relayed = open_mouse(found, radio_ok)
    with device as transport:
        logged = Logged(transport, node)
        if relayed and not mouse.Mouse(logged, relayed=True).linked():
            raise ValueError('mouse not linked')
        try:
            if action == 'mouseplan':
                return plan_mouse(logged, tokens, relayed)
            return apply_mouse(logged, tokens, relayed=relayed)
        except mouse.Asleep:
            # Only the read before the first write can get here; later failures are 'uncertain'.
            raise ValueError('mouse asleep') from None


def open_keyboard(found=None):
    found = discover() if found is None else found
    if hid.classify(found)['keyboard'] != 'wired':
        raise ValueError('no single wired keyboard')
    node = '/dev/' + found[DEVICES['keyboard'][0]][0]
    return node, hid.Hidraw(node, hid.KEYBOARD)


def change_keyboard(action, tokens, found=None):
    """plan / apply / undoplan / undo on the single wired keyboard.

    Arguments are validated before anything opens."""
    if action in ('plan', 'apply'):
        parse_tokens(tokens)
    elif action == 'undoplan':
        if tokens:
            raise ValueError('bad change')
    elif not (tokens and BACKUP_NAME.fullmatch(tokens[0]) and 1 <= len(tokens[1:]) <= 4
              and all(PAIR.fullmatch(p) for p in tokens[1:])):
        raise ValueError('bad change')
    node, device = open_keyboard(found)
    with device as t:
        logged = Logged(t, node)
        if action == 'plan':
            return plan_keyboard(logged, tokens)
        if action == 'apply':
            return apply_keyboard(logged, tokens)
        if action == 'undoplan':
            return plan_undo(logged)
        return apply_undo(logged, tokens[0], tokens[1:])


REASONS = ('one to four changes', 'bad change', 'no-op change', 'slot repeated', 'unnamed profile',
           'macros present', 'changed since read', 'no single wired keyboard', 'no single wired mouse',
           'mouse not linked', 'mouse asleep', 'no backup', 'nothing to undo', 'changed outside popup', 'unmap not measured', 'plan changed')


def main(argv):
    try:
        action, *rest = argv
        if action in ('mouseplan', 'mouseapply'):
            result = change_mouse(action, rest)
            print(json.dumps(result))
            return 0 if result.get('applied', True) else 1
        if action in ('plan', 'apply', 'undoplan', 'undo'):
            result = change_keyboard(action, rest)
            print(json.dumps(result))
            return 0 if result.get('applied', result.get('restored', True)) else 1
        if rest:
            raise ValueError('unexpected arguments')
        print(json.dumps(snapshot(action)))
        return 0
    except hid.DeviceAccessDenied:
        print(json.dumps({'error': True, 'reason': 'device access denied'}))
        return 1
    except (OSError, ValueError, struct.error) as e:
        print(json.dumps({'error': True, 'reason': str(e) if str(e) in REASONS else 'failed'}))
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
