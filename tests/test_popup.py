import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plugin'))
import reader as r  # noqa: E402
from retro import mouse, sim  # noqa: E402


class Popup(unittest.TestCase):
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

    def test_receivers_never_open(self):
        with patch.object(r.hid.os, 'open', side_effect=AssertionError):
            for action in ('scan', 'keyboard', 'mouse'):
                self.assertEqual(r.snapshot(action, {'5201': ['hidraw1'], '5206': ['hidraw2']}),
                                 {'keyboard': 'receiver', 'mouse': 'receiver'})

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
