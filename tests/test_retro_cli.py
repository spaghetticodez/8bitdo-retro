import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import retro
from retro import cli, keyboard as kb, sim


class Opened:
    """Context-manager stand-in for hid.Hidraw around a simulator."""

    def __init__(self, device):
        self.device, self.node = device, '/dev/hidraw-sim'

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def exchange(self, packet):
        return self.device.exchange(packet)

    def drain(self, wait=0.15):
        return self.device.drain(wait)


class CLI(unittest.TestCase):
    def setUp(self):
        self.kbd, self.mouse = sim.SimKeyboard(), sim.SimMouse()
        devices = {'keyboard': self.kbd, 'mouse': self.mouse}
        p = patch.object(cli, 'open_kind', side_effect=lambda kind, node=None: Opened(devices[kind]))
        p.start()
        self.addCleanup(p.stop)
        self.root = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR')))

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            cli.main(['--json', *argv])
        return [json.loads(line) for line in out.getvalue().splitlines()], err.getvalue()

    def test_scan_opens_nothing(self):
        with patch.object(cli.hid, 'discover', return_value={'5200': ['hidraw2'], '5206': ['hidraw5']}), \
                patch.object(cli.hid.os, 'open', side_effect=AssertionError):
            (result,), _ = self.run_cli('scan')
        self.assertEqual(result, {'keyboard': 'wired', 'mouse': 'receiver'})

    def test_show(self):
        (result,), err = self.run_cli('show')
        self.assertEqual(result['keyboard']['profile'], 'Omarchy')
        self.assertEqual(result['keyboard']['mappings'],
                         {'B': 'F13', 'A': 'F14', 'K1': 'F17', 'K2': 'F18'})
        self.assertEqual(result['mouse'], {'version': '10.14', 'dpi': 1200, 'hz': 1000,
                                           'lift': 1, 'right_side_buttons': ['F15', 'F16']})
        self.assertIn('TX 52 89', err)
        self.assertFalse([p for p in self.kbd.tx if p[1] == 0xFA])

    def test_show_reports_missing_device(self):
        with patch.object(cli, 'open_kind', side_effect=SystemExit('mouse: receiver; only ...')):
            (result,), _ = self.run_cli('show')
        self.assertIn('receiver', result['mouse'])

    def test_backup_restore_cycle(self):
        (b,), _ = self.run_cli('backup', '--dir', str(self.root))
        self.assertEqual(b['mappings']['A'], 'F14')
        k = kb.Keyboard(self.kbd)
        k.set_mapping(0x47, 0x6E)
        k.set_mapping(0x6C, 0x70)
        (dry,), _ = self.run_cli('restore', b['backup'])
        self.assertFalse(dry['sent'])
        self.assertEqual([(s['slot'], s['to']) for s in dry['plan']],
                         [('ScrollLock', 'unmapped'), ('B', 'F13')])
        self.assertEqual(self.kbd.slots[0x6C], 0x70)  # dry run changed nothing
        with patch.object(cli.sys.stdin, 'isatty', return_value=False):
            with self.assertRaises(SystemExit):
                self.run_cli('restore', b['backup'], '--send')
        self.assertEqual(self.kbd.slots[0x6C], 0x70)
        self.kbd.tx.clear()
        plan, done = self.run_cli('restore', b['backup'], '--send', '--yes')[0]
        self.assertEqual(done, {'sent': True, 'identical_to_backup': True, 'diff': []})
        self.assertEqual([p for p in self.kbd.tx if p[1] == 0xFA],
                         [kb.set_request(0x47, 0x47), kb.set_request(0x6C, 0x68)])
        (again,), _ = self.run_cli('restore', b['backup'])
        self.assertEqual(again['note'], 'nothing to do')

    def test_restore_prompt_needs_yes(self):
        (b,), _ = self.run_cli('backup', '--dir', str(self.root))
        kb.Keyboard(self.kbd).set_mapping(0x47, 0x6E)
        with patch.object(cli.sys.stdin, 'isatty', return_value=True), \
                patch('builtins.input', return_value='y'):
            with self.assertRaises(SystemExit):
                self.run_cli('restore', b['backup'], '--send')
        self.assertEqual(self.kbd.slots.get(0x47), 0x6E)

    def test_backup_refuses_macros(self):
        class WithMacro(sim.SimKeyboard):
            def exchange(self, packet):
                r = super().exchange(packet)
                return bytes([0x54, 0x82, 0x6C]).ljust(33, b'\0') if packet[1] == 0x82 else r
        self.kbd = WithMacro()
        with patch.object(cli, 'open_kind', side_effect=lambda kind, node=None: Opened(self.kbd)):
            with self.assertRaises(SystemExit):
                self.run_cli('backup', '--dir', str(self.root))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_restore_refuses_other_profile(self):
        (b,), _ = self.run_cli('backup', '--dir', str(self.root))
        self.kbd.name = 'Other'
        with self.assertRaises(SystemExit):
            self.run_cli('restore', b['backup'], '--send', '--yes')
        self.assertFalse([p for p in self.kbd.tx if p[1] == 0xFA])

    def test_find_refuses_non_wired(self):
        for found, kind in (({'5201': ['h1']}, 'keyboard'), ({'5205': ['h1', 'h2']}, 'mouse'), ({}, 'mouse')):
            with patch.object(cli.hid, 'discover', return_value=found):
                with self.assertRaises(SystemExit):
                    cli.find(kind)


class BackupRoot(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR')))

    def root(self, **env):
        clean = {k: v for k, v in os.environ.items() if k not in ('RETRO_BACKUP_DIR', 'XDG_STATE_HOME', 'HOME')}
        with patch.dict(os.environ, {**clean, 'HOME': str(self.tmp / 'home'), **env}, clear=True):
            return retro.backup_root()

    def test_default_is_xdg_state_and_private(self):
        r = self.root()
        self.assertEqual(r, self.tmp / 'home' / '.local' / 'state' / '8bitdo-retro' / 'backups')
        self.assertEqual(oct(r.stat().st_mode & 0o777), '0o700')

    def test_xdg_state_home(self):
        self.assertEqual(self.root(XDG_STATE_HOME=str(self.tmp / 's')), self.tmp / 's' / '8bitdo-retro' / 'backups')

    def test_relative_xdg_state_home_ignored(self):
        self.assertEqual(self.root(XDG_STATE_HOME='rel'),
                         self.tmp / 'home' / '.local' / 'state' / '8bitdo-retro' / 'backups')

    def test_override_wins(self):
        self.assertEqual(self.root(RETRO_BACKUP_DIR=str(self.tmp / 'b'), XDG_STATE_HOME=str(self.tmp / 's')),
                         self.tmp / 'b')


if __name__ == '__main__':
    unittest.main()
