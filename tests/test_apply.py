"""Popup Apply helper (docs/apply.md), against the keyboard simulator."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import reader as r  # noqa: E402
from retro import keyboard as kb, sim  # noqa: E402


def writes(s):
    return [p for p in s.tx if p[1] == 0xFA]


class Tokens(unittest.TestCase):
    def test_grammar(self):
        self.assertEqual(r.parse_tokens(['A:14:15', 'K2:18:24', 'B:0:13']),
                         [('A', 14, 15), ('K2', 18, 24), ('B', 0, 13)])
        for bad in ([], ['A:14:15'] * 2, ['A:14:14'], ['A:14:25'], ['A:14:12'], ['A:-1:15'],
                    ['C:14:15'], ['a:14:15'], ['A:14:15:1'], ['A:014:15'], ['A:14:0x10'],
                    ['A:14:15', 'B:13:14', 'K1:17:18', 'K2:18:19', 'A:15:16'], ['A:14:15\n']):
            with self.assertRaises(ValueError, msg=bad):
                r.parse_tokens(bad)

    def test_bad_tokens_never_open_device(self):
        with patch.object(r.hid, 'Hidraw', side_effect=AssertionError), \
                patch.object(r, 'discover', side_effect=AssertionError):
            with self.assertRaises(ValueError):
                r.change_keyboard('apply', ['A:14:99'])

    def test_receiver_or_duplicate_refused(self):
        with patch.object(r.hid, 'Hidraw', side_effect=AssertionError):
            for found in ({'5201': ['hidraw1']}, {'5200': ['hidraw1', 'hidraw2']}, {}):
                with self.assertRaises(ValueError):
                    r.change_keyboard('apply', ['A:14:15'], found)


class Entry(unittest.TestCase):
    def call(self, argv):
        import contextlib
        import io
        import json
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = r.main(argv)
        return code, json.loads(out.getvalue())

    def test_refusals_are_json_with_known_reason(self):
        with patch.object(r.hid, 'Hidraw', side_effect=AssertionError):
            self.assertEqual(self.call(['apply', 'A:14:99']), (1, {'error': True, 'reason': 'bad change'}))
            self.assertEqual(self.call(['apply']), (1, {'error': True, 'reason': 'one to four changes'}))
            self.assertEqual(self.call(['keyboard', 'x']), (1, {'error': True, 'reason': 'failed'}))
            self.assertEqual(self.call([]), (1, {'error': True, 'reason': 'failed'}))
            self.assertEqual(self.call(['flash'])[0], 1)


class PlanApply(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR')))

    def test_packets_equal_measured_writes(self):
        # docs/protocol-notes.md: the four approved writes, as sent and read back on 2026-12-19
        s = sim.SimKeyboard(slots={})
        plan = r.plan_keyboard(s, ['A:0:14', 'B:0:13', 'K1:0:17', 'K2:0:18'])['plan']
        self.assertEqual([p['packet'] for p in plan], [
            '52 fa 03 0c 00 aa 09 71 6d 07 00 69', '52 fa 03 0c 00 aa 09 71 6c 07 00 68',
            '52 fa 03 0c 00 aa 09 71 74 07 00 6c', '52 fa 03 0c 00 aa 09 71 75 07 00 6d'])

    def test_plan_writes_nothing(self):
        s = sim.SimKeyboard()
        result = r.plan_keyboard(s, ['A:14:15', 'K1:17:20'])
        self.assertEqual(result['plan'], [
            {'slot': 'A', 'from': 14, 'to': 15, 'packet': '52 fa 03 0c 00 aa 09 71 6d 07 00 6a'},
            {'slot': 'K1', 'from': 17, 'to': 20, 'packet': '52 fa 03 0c 00 aa 09 71 74 07 00 6f'}])
        self.assertEqual(writes(s), [])

    def test_apply_backup_write_readback(self):
        s = sim.SimKeyboard()
        result = r.apply_keyboard(s, ['A:14:15', 'B:13:16'], self.root)
        self.assertTrue(result['applied'])
        self.assertEqual(result['written'], 2)
        self.assertEqual(result['data'], {'profile': 'Omarchy', 'slots': [15, 16, 17, 18]})
        self.assertEqual(writes(s), [kb.set_request(0x6D, 0x6A), kb.set_request(0x6C, 0x6B)])
        backup = kb.State.load(result['backup'])
        self.assertEqual(backup.slots, {0x6C: 0x68, 0x6D: 0x69, 0x74: 0x6C, 0x75: 0x6D})
        self.assertEqual(oct(Path(result['backup']).stat().st_mode & 0o777), '0o700')
        # the saved backup restores the previous state
        k = kb.Keyboard(s)
        live = k.snapshot(backup.slots)
        for key, usage in kb.plan(backup.slots, live.slots):
            k.set_mapping(key, usage)
        self.assertEqual(kb.compare(backup, k.snapshot(backup.slots)), [])

    def test_unmapped_slot_can_be_set(self):
        s = sim.SimKeyboard(slots={0x6C: 0x68})
        result = r.apply_keyboard(s, ['K1:0:20'], self.root)
        self.assertTrue(result['applied'])
        self.assertEqual(result['data']['slots'], [0, 13, 20, 0])

    def test_stale_view_refused_before_any_write(self):
        s = sim.SimKeyboard()
        with self.assertRaisesRegex(ValueError, 'changed since read'):
            r.apply_keyboard(s, ['A:13:15'], self.root)
        self.assertEqual(writes(s), [])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_unnamed_profile_refused(self):
        s = sim.SimKeyboard(name='')
        with self.assertRaisesRegex(ValueError, 'unnamed profile'):
            r.apply_keyboard(s, ['A:14:15'], self.root)
        self.assertEqual(writes(s), [])

    def test_macros_refused(self):
        class WithMacro(sim.SimKeyboard):
            def exchange(self, packet):
                reply = super().exchange(packet)
                return bytes([0x54, 0x82, 0x6C]).ljust(33, b'\0') if packet[1] == 0x82 else reply
        s = WithMacro()
        with self.assertRaisesRegex(ValueError, 'macros present'):
            r.apply_keyboard(s, ['A:14:15'], self.root)
        self.assertEqual(writes(s), [])

    def test_missing_ack_stops_and_reports(self):
        class SecondRejected(sim.SimKeyboard):
            n = 0

            def exchange(self, packet):
                reply = super().exchange(packet)
                if packet[1] == 0xFA:
                    self.n += 1
                    if self.n == 2:
                        return bytes([0x54, 0xE4, 0x09]).ljust(33, b'\0')
                return reply
        s = SecondRejected()
        result = r.apply_keyboard(s, ['A:14:15', 'B:13:16', 'K1:17:20'], self.root)
        self.assertEqual((result['applied'], result['written']), (False, 1))
        self.assertTrue(result['uncertain'])
        self.assertNotIn('data', result)
        self.assertEqual(len(writes(s)), 2)  # third never sent
        self.assertTrue(Path(result['backup']).is_dir())

    def test_write_not_stored_is_not_success(self):
        class Ignores(sim.SimKeyboard):
            def exchange(self, packet):
                if packet[1] == 0xFA:
                    self.tx.append(bytes(packet))
                    return bytes([0x54, 0xE4, 0x08]).ljust(33, b'\0')  # ACK, but heart LED off
                return super().exchange(packet)
        result = r.apply_keyboard(Ignores(), ['A:14:15'], self.root)
        self.assertFalse(result['applied'])
        self.assertEqual(result['data']['slots'], [14, 13, 17, 18])

    def test_only_set_mapping_and_reads_on_wire(self):
        s = sim.SimKeyboard()
        r.apply_keyboard(s, ['A:14:15', 'B:13:16', 'K1:17:20', 'K2:18:24'], self.root)
        for p in s.tx:
            self.assertEqual((len(p), p[0]), (33, 0x52))
            self.assertTrue(p[1] in kb.READS.values() or p[:8] == kb.SET_PREFIX, p.hex())


if __name__ == '__main__':
    unittest.main()
