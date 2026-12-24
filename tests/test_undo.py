"""Popup Undo (restore the newest popup-apply backup), against the keyboard simulator."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import reader as r  # noqa: E402
from retro import keyboard as kb, sim  # noqa: E402

MEASURED = {0x6C: 0x68, 0x6D: 0x69, 0x74: 0x6C, 0x75: 0x6D}


def writes(s):
    return [p for p in s.tx if p[1] == 0xFA]


class Undo(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR')))

    def applied(self, tokens, s=None):
        s = s or sim.SimKeyboard()
        self.assertTrue(r.apply_keyboard(s, tokens, self.root)['applied'])
        return s

    def test_plan_then_undo_restores(self):
        s = self.applied(['A:14:15', 'B:13:16'])
        plan = r.plan_undo(s, self.root)
        self.assertRegex(plan['backup'], r'^popup-apply-[a-z0-9_]{8}$')
        self.assertEqual([(p['slot'], p['from'], p['to'], p['pair']) for p in plan['plan']],
                         [('B', 16, 13, '6c:6b:68'), ('A', 15, 14, '6d:6a:69')])
        self.assertEqual(plan['plan'][1]['packet'], '52 fa 03 0c 00 aa 09 71 6d 07 00 69')
        s.tx.clear()
        result = r.apply_undo(s, plan['backup'], [p['pair'] for p in plan['plan']], self.root)
        self.assertTrue(result['restored'])
        self.assertEqual(result['data']['slots'], [14, 13, 17, 18])
        self.assertEqual(writes(s), [kb.set_request(0x6C, 0x68), kb.set_request(0x6D, 0x69)])
        self.assertTrue(Path(result['backup']).name.startswith('popup-undo-'))
        self.assertEqual(kb.State.load(result['backup']).slots[0x6D], 0x6A)  # pre-undo state kept

    def test_newest_backup_wins_and_undo_backups_are_ignored(self):
        s = self.applied(['A:14:15'])
        time.sleep(0.02)
        self.applied(['A:15:16'], s)
        plan = r.plan_undo(s, self.root)
        self.assertEqual([p['to'] for p in plan['plan']], [15])
        r.apply_undo(s, plan['backup'], [p['pair'] for p in plan['plan']], self.root)
        with self.assertRaisesRegex(ValueError, 'nothing to undo'):
            r.plan_undo(s, self.root)

    def test_drain_timeout_counts_ack_and_stops_batch(self):
        class Flood(sim.SimKeyboard):
            def drain(self, wait=0.15):
                if self.tx[-1][1] == 0xFA:
                    raise TimeoutError('drain')
                return 0

        s = Flood()
        result = r.apply_keyboard(s, ['A:14:15', 'B:13:16'], self.root)
        self.assertFalse(result['applied'])
        self.assertTrue(result['uncertain'])
        self.assertNotIn('data', result)
        self.assertEqual(len(writes(s)), 1)
        self.assertEqual(result['written'], 1)
        result = r.apply_undo(s, Path(result['backup']).name, ['6d:6a:69'], self.root)
        self.assertFalse(result['restored'])
        self.assertTrue(result['uncertain'])
        self.assertNotIn('data', result)
        self.assertEqual(result['written'], 1)
        self.assertEqual(len(writes(s)), 2)

    def test_failure_after_the_writes_is_uncertain_not_refused(self):
        s = sim.SimKeyboard()
        with patch.object(r, 'summary', side_effect=KeyError('layout')):
            result = r.apply_keyboard(s, ['A:14:15'], self.root)
        self.assertEqual((result['applied'], result['uncertain'], result['written']), (False, True, 1))
        self.assertTrue(Path(result['backup']).is_dir())
        self.assertNotIn('error', result)
        with patch.object(r.kb, 'compare', side_effect=KeyError('layout')):
            result = r.apply_undo(s, Path(result['backup']).name, ['6d:6a:69'], self.root)
        self.assertEqual((result['restored'], result['uncertain'], result['written']), (False, True, 1))
        # The pre-undo copy is a normal backup the command-line restore can load.
        self.assertEqual(r.kb.State.load(result['backup']).slots[0x6D], 0x6A)

    def test_no_backup(self):
        with self.assertRaisesRegex(ValueError, 'no backup'):
            r.plan_undo(sim.SimKeyboard(), self.root)

    def test_plan_changed_refused_before_write(self):
        s = self.applied(['A:14:15'])
        name = r.plan_undo(s, self.root)['backup']
        kb.Keyboard(s).set_mapping(0x6D, 0x6B)  # changed after the plan was shown
        s.tx.clear()
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            r.apply_undo(s, name, ['6d:6a:69'], self.root)
        self.assertEqual(writes(s), [])

    def test_change_outside_popup_refused(self):
        s = self.applied(['A:14:15'])
        kb.Keyboard(s).set_mapping(0x47, 0x6E)  # Scroll Lock mapped by another tool
        with self.assertRaisesRegex(ValueError, 'changed outside popup'):
            r.plan_undo(s, self.root)

    def test_unmeasured_unmap_refused(self):
        s = self.applied(['A:0:15'], sim.SimKeyboard(slots={0x6C: 0x68}))
        with self.assertRaisesRegex(ValueError, 'unmap not measured'):
            r.plan_undo(s, self.root)
        s2 = self.applied(['K2:0:20'], sim.SimKeyboard(slots={0x6C: 0x68}))  # K2 unmap was measured
        plan = r.plan_undo(s2, self.root)
        self.assertEqual(plan['plan'][-1]['pair'], '75:6f:75')

    def test_argument_grammar_before_open(self):
        with patch.object(r, 'open_keyboard', side_effect=AssertionError):
            for args in (['undoplan', 'x'], ['undo'], ['undo', 'popup-apply-abc'],
                         ['undo', '../etc', '6d:6a:69'], ['undo', 'popup-apply-abcdefgh', '47:00:6e'],
                         ['undo', 'popup-apply-abcdefgh', '6d:69:6a', '6c:68:6a', '74:6c:6a', '75:6d:6a', '6d:6a:6b'],
                         ['undo', 'popup-undo-abcdefgh', '6d:6a:69']):
                with self.assertRaises(ValueError, msg=args):
                    r.change_keyboard(args[0], args[1:])

    def test_backup_name_cannot_escape_root(self):
        s = sim.SimKeyboard()
        with self.assertRaises(ValueError):
            r.apply_undo(s, '../popup-apply-abcdefgh', ['6d:6a:69'], self.root)
        self.assertEqual(writes(s), [])


if __name__ == '__main__':
    unittest.main()
