import errno
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import reader as r  # noqa: E402
from retro import mouse, sim  # noqa: E402


class Popup(unittest.TestCase):
    def refusal(self, args, reason):
        with patch('builtins.print') as output:
            self.assertEqual(r.main(args), 1)
        output.assert_called_once_with(r.json.dumps({'error': True, 'reason': reason}))

    def test_only_node_open_denial_reports_usb_access(self):
        found = {'5200': ['hidraw1'], '5205': ['hidraw2']}
        with patch.object(r, 'discover', return_value=found), \
                patch.object(r.hid.Hidraw, 'exchange', side_effect=AssertionError):
            for args in (['keyboard'], ['mouse'], ['plan', 'A:14:15'], ['apply', 'A:14:15'],
                         ['undoplan'], ['undo', 'popup-apply-abcdefgh', '6d:69:68']):
                for number in (errno.EPERM, errno.EACCES):
                    with self.subTest(args=args, errno=number), patch.object(
                            os, 'open', side_effect=PermissionError(number, 'private path')):
                        self.refusal(args, 'device access denied')
            for exc in (FileNotFoundError(), OSError(5, 'io'), TimeoutError()):
                with patch.object(os, 'open', side_effect=exc):
                    self.refusal(['keyboard'], 'failed')
            for exc in (ValueError('bad descriptor'), PermissionError('sysfs')):
                with patch.object(os, 'open', return_value=42), patch.object(os, 'close'), \
                        patch.object(r.hid.Hidraw, 'verify', side_effect=exc):
                    self.refusal(['mouse'], 'failed')

    def test_backup_permissions_are_not_device_permissions(self):
        with patch.object(r, 'open_keyboard', return_value=('test', unittest.mock.MagicMock())):
            for name, args in [('apply_keyboard', ['apply', 'A:14:15']), ('plan_undo', ['undoplan']),
                               ('apply_undo', ['undo', 'popup-apply-abcdefgh', '6d:69:68'])]:
                with patch.object(r, name, side_effect=PermissionError('backup')):
                    self.refusal(args, 'failed')

    def test_keyboard_allowlist(self):
        s = sim.SimKeyboard()
        self.assertEqual(r.read_keyboard(s), {'profile': 'Omarchy', 'slots': [14, 13, 17, 18]})
        expected = ['5280', '52836d', '52836c', '528374', '528375']
        self.assertEqual(s.tx, [bytes.fromhex(x).ljust(33, b'\0') for x in expected])

    def test_unsupported_name_rejected(self):
        with self.assertRaises(ValueError):
            r.read_keyboard(sim.SimKeyboard(name='<img>'))

    def test_mouse(self):
        s = sim.SimMouse()
        self.assertEqual(r.read_mouse(s)['slots'], [15, 16])
        self.assertEqual(s.tx, [mouse.request(q) for q in r.MOUSE])
        with self.assertRaises(ValueError):
            r.parse_mouse({q: bytes(60) for q in r.MOUSE})

    def test_bad_reply(self):
        class Wrong(sim.SimKeyboard):
            def exchange(self, packet):
                super().exchange(packet)
                return bytes.fromhex('54836c') + bytes(30)
        with self.assertRaises(ValueError):
            r.read_keyboard(Wrong())

    def test_guard_failure_opens_nothing_further(self):
        with patch.object(r.hid, 'Hidraw', side_effect=ValueError('guard')):
            with self.assertRaises(ValueError):
                r.snapshot('keyboard', {'5200': ['hidraw1']})

    def test_keyboard_receiver_never_opens(self):
        # The mouse receiver is read since 2026-12-24 (tests/test_receiver.py).
        with patch.object(r.hid.os, 'open', side_effect=AssertionError):
            for action in ('scan', 'keyboard', 'mouse'):
                self.assertEqual(r.snapshot(action, {'5201': ['hidraw1']}),
                                 {'keyboard': 'receiver', 'mouse': 'absent'})

    def test_duplicate_and_unknown(self):
        self.assertEqual(r.snapshot('keyboard', {'5200': ['hidraw1', 'hidraw2']}),
                         {'keyboard': 'ambiguous', 'mouse': 'absent'})
        with self.assertRaises(ValueError):
            r.snapshot('apply', {})

    def test_no_scan_io(self):
        with patch.object(r.hid.os, 'open', side_effect=AssertionError):
            self.assertEqual(r.snapshot('scan', {'5200': ['hidraw1']})['keyboard'], 'wired')

    def test_reader_uses_lenient_keyboard(self):
        s = sim.SimKeyboard()
        s.unsolicited = 1  # popup reads do not drain, as before the library
        self.assertEqual(r.read_keyboard(s)['profile'], 'Omarchy')


if __name__ == '__main__':
    unittest.main()
