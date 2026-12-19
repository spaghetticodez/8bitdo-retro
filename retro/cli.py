"""retro: read, back up and restore the wired 8BitDo Retro keyboard and R8 mouse.

  retro scan                       what is connected (opens nothing)
  retro show [keyboard|mouse]      read-only settings (default: both)
  retro backup                     read-only keyboard backup (see retro.backup_root)
  retro restore BACKUP_DIR         print the restore plan (dry run)
  retro restore BACKUP_DIR --send  send it: asks for 'yes' on a terminal, or needs --yes

Wired devices only. Every packet is printed before it is sent. No retries.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile

from . import backup_root, hid, keyboard as kb, mouse

NAMES = {usage: name for name, usage in
         [(f'F{n}', 0x68 + n - 13) for n in range(13, 25)]
         + [('ScrollLock', 0x47), ('Pause', 0x48), ('Esc', 0x29), ('CapsLock', 0x39)]}
SLOT_LABELS = {key: label for label, key in kb.SLOTS.items()}
SLOT_LABELS.update({0x47: 'ScrollLock', 0x48: 'Pause'})


class Printing:
    """Prints every packet to stderr before it goes out."""

    def __init__(self, transport, quiet=False):
        self.t, self.quiet = transport, quiet

    def exchange(self, packet):
        if not self.quiet:
            print('TX', packet.rstrip(bytes(1)).hex(' ') or '00', file=sys.stderr, flush=True)
        return self.t.exchange(packet)

    def drain(self, wait=0.15):
        return self.t.drain(wait)


def usage_name(u):
    return 'unmapped' if u is None else NAMES.get(u, f'usage 0x{u:02x}')


def slot_name(k):
    return SLOT_LABELS.get(k, f'key 0x{k:02x}')


def find(kind, node=None):
    """The one wired node for `kind`, or an explanation of why not."""
    if node:
        return node
    found = hid.discover()
    state = hid.classify(found)[kind]
    if state != 'wired':
        raise SystemExit(f'{kind}: {state}; only a single wired device can be read')
    return '/dev/' + found[hid.DEVICES[kind][0]][0]


def open_kind(kind, node=None):
    return hid.Hidraw(find(kind, node), hid.KEYBOARD if kind == 'keyboard' else hid.MOUSE)


def keyboard_summary(state):
    return {'profile': kb.profile_name(state.raw['profile']),
            'volume': state.raw['volume'][2], 'flags': state.raw['flags'][2],
            'macros': any(state.raw['macros'][2:]),
            'mappings': {slot_name(k): usage_name(u) for k, u in sorted(state.slots.items())}}


def cmd_scan(args, out):
    out(hid.classify(hid.discover()))


def cmd_show(args, out):
    kinds = [args.device] if args.device else ['keyboard', 'mouse']
    result = {}
    for kind in kinds:
        try:
            with open_kind(kind, args.node) as t:
                p = Printing(t, args.quiet)
                if kind == 'keyboard':
                    result[kind] = keyboard_summary(kb.Keyboard(p).snapshot())
                else:
                    s = mouse.Mouse(p).settings()
                    right = [('unmapped' if n == 0 else f'F{n}' if n > 0 else 'other')
                             for n in s.pop('slots')]
                    result[kind] = {**s, 'right_side_buttons': right}
        except SystemExit as e:
            if args.device:
                raise
            result[kind] = str(e)
    out(result)


def cmd_backup(args, out):
    root = Path(args.dir) if args.dir else backup_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open_kind('keyboard', args.node) as t:
        state = kb.Keyboard(Printing(t, args.quiet)).snapshot()
    if any(state.raw['macros'][2:]):
        raise SystemExit('macros present: this backup could not be restored; not saved')
    folder = Path(tempfile.mkdtemp(prefix='kb-backup-', dir=root))
    state.save(folder)
    out({'backup': str(folder), **keyboard_summary(state)})


def confirm(args):
    if args.yes:
        return True
    if not sys.stdin.isatty():
        raise SystemExit('--send without a terminal needs --yes')
    print('Send these writes? Type yes: ', end='', file=sys.stderr, flush=True)
    return input().strip() == 'yes'


def cmd_restore(args, out):
    backup = kb.State.load(args.backup)
    with open_kind('keyboard', args.node) as t:
        k = kb.Keyboard(Printing(t, args.quiet))
        live = k.snapshot(list(backup.slots))
        kb.check_restorable(backup, live)
        writes = kb.plan(backup.slots, live.slots)
        packets = [kb.set_request(key, u).rstrip(bytes(1)).hex(' ') for key, u in writes]
        result = {'node': t.node, 'plan': [
            {'slot': slot_name(key), 'to': usage_name(None if u == key else u), 'packet': p}
            for (key, u), p in zip(writes, packets)]}
        if not writes or not args.send:
            out({**result, 'sent': False, 'note': 'nothing to do' if not writes else 'dry run'})
            return
        out(result)
        if not confirm(args):
            raise SystemExit('not sent')
        for key, u in writes:
            k.set_mapping(key, u)
        after = k.snapshot(set(backup.slots) | {key for key, _ in writes})
        diff = kb.compare(backup, after)
        out({'sent': True, 'identical_to_backup': not diff, 'diff': diff})
        if diff:
            raise SystemExit(1)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='retro', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--json', action='store_true', help='machine-readable output')
    parser.add_argument('--quiet', action='store_true', help='do not print packets')
    parser.add_argument('--node', help='explicit /dev/hidrawN (default: the single wired device)')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('scan')
    show = sub.add_parser('show')
    show.add_argument('device', nargs='?', choices=('keyboard', 'mouse'))
    backup = sub.add_parser('backup')
    backup.add_argument('--dir', help='parent folder for the backup')
    restore = sub.add_parser('restore')
    restore.add_argument('backup')
    restore.add_argument('--send', action='store_true')
    restore.add_argument('--yes', action='store_true', help='with --send: no prompt')
    args = parser.parse_args(argv)
    if args.node and args.command == 'show' and not args.device:
        parser.error('--node needs an explicit device for show')

    def out(obj):
        print(json.dumps(obj) if args.json else human(obj))

    try:
        {'scan': cmd_scan, 'show': cmd_show, 'backup': cmd_backup,
         'restore': cmd_restore}[args.command](args, out)
    except (OSError, ValueError) as e:
        raise SystemExit(f'error: {e}')


def human(obj, indent=0):
    pad = '  ' * indent
    if isinstance(obj, dict):
        lines = []
        for key, value in obj.items():
            if isinstance(value, (dict, list)) and value:
                lines.append(f'{pad}{key}:')
                lines.append(human(value, indent + 1))
            else:
                lines.append(f'{pad}{key}: {value}')
        return '\n'.join(lines)
    if isinstance(obj, list):
        return '\n'.join(human(v, indent) if isinstance(v, dict) else f'{pad}- {v}' for v in obj)
    return f'{pad}{obj}'


if __name__ == '__main__':
    main()
