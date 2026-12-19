from pathlib import Path
import os
import tempfile
import unittest

from retro import fixtures, keyboard as kb, sim


def reply(*body):
    return bytes([0x54, *body]).ljust(33, b'\0')


MEASURED = {0x6C: 0x68, 0x6D: 0x69, 0x74: 0x6C, 0x75: 0x6D}


class Packets(unittest.TestCase):
    def test_read_allowlist_exhaustive(self):
        for op in range(256):
            if op in kb.READS.values() and op != 0x83:
                self.assertEqual(kb.read_request(op), bytes([0x52, op]) + bytes(31))
                with self.assertRaises(ValueError):
                    kb.read_request(op, 0x6C)
            elif op == 0x83:
                self.assertEqual(kb.read_request(op, 0x6C), bytes([0x52, 0x83, 0x6C]) + bytes(30))
                for bad in (None, 0, 256):
                    with self.assertRaises(ValueError):
                        kb.read_request(op, bad)
            else:
                with self.assertRaises(ValueError):
                    kb.read_request(op)

    def test_only_report_52(self):
        for body in ([0x89], [0xB2, 0x60], [0x51], [], [0x52] * 34):
            with self.assertRaises(ValueError):
                kb.pad(body)

    def test_set_request(self):
        self.assertEqual(kb.set_request(0x47, 0x6E)[:12].hex(), '52fa030c00aa09714707006e')
        self.assertFalse(any(kb.set_request(0x47, 0x6E)[12:]))
        for key, usage in ((0, 0x68), (0x47, 0), (256, 1), (1, 256)):
            with self.assertRaises(ValueError):
                kb.set_request(key, usage)

    def test_no_name_macro_or_firmware_builder(self):
        public = {n for n in dir(kb) if not n.startswith('_')}
        for forbidden in ('name_request', 'reset', 'set_name', 'macro', 'firmware', 'flash'):
            self.assertFalse(any(forbidden in n for n in public), forbidden)


class Parsing(unittest.TestCase):
    def test_check_reply(self):
        p = kb.read_request(0x89)
        kb.check_reply(p, reply(0x89, 2))
        for bad in (reply(0x89, 2)[:-1], reply(0x89, 2) + b'x', reply(0x8A), b'\xb1' + reply(0x89)[1:]):
            with self.assertRaises(ValueError):
                kb.check_reply(p, bad)
        with self.assertRaises(ValueError):
            kb.check_reply(kb.read_request(0x83, 0x6D), reply(0x83, 0x6C))

    def test_remap_keys(self):
        self.assertEqual(kb.remap_keys(reply(0x81, 0x6C, 7, 0x6D, 7)), [0x6C, 0x6D])
        more = bytearray(reply(0x81, 0x6C, 7))
        more[32] = 1
        for bad in (bytes(more), reply(0x81, 0x6C, 0x0C)):
            with self.assertRaises(ValueError):
                kb.remap_keys(bad)

    def test_slot_target_and_fkey(self):
        self.assertIsNone(kb.slot_target(reply(0x83, 0x47)))
        self.assertEqual(kb.slot_target(reply(0x83, 0x6C, 7, 0, 0x68)), 0x68)
        for bad in (reply(0x83, 0x6C, 12, 0xE9, 0), reply(0x83, 0x6C, 7, 2, 0x68)):
            with self.assertRaises(ValueError):
                kb.slot_target(bad)
        self.assertEqual(kb.fkey(reply(0x83, 0x6C)), 0)
        self.assertEqual(kb.fkey(reply(0x83, 0x6C, 7, 0, 0x68)), 13)
        self.assertEqual(kb.fkey(reply(0x83, 0x6C, 7, 0, 0x73)), 24)
        self.assertEqual(kb.fkey(reply(0x83, 0x6C, 7, 0, 0x04)), -1)
        self.assertEqual(kb.fkey(reply(0x83, 0x6C, 7, 2, 0x68)), -1)

    def test_profile_name(self):
        self.assertEqual(kb.profile_name(fixtures.keyboard_reply('profile')), 'Omarchy')
        self.assertEqual(kb.profile_name(reply(0x80)), '')
        with self.assertRaises(ValueError):
            kb.profile_name(reply(0x80, 30, 1))
        with self.assertRaises(ValueError):
            kb.profile_name(reply(0x80, 10, 0, *'<img>'.encode('utf-16-be')))

    def test_plan(self):
        live = {0x47: 0x6E, 0x48: 0x6F, 0x6C: 0x70, 0x6D: 0x69, 0x74: 0x6C, 0x75: None}
        self.assertEqual(kb.plan(MEASURED, live),
                         [(0x47, 0x47), (0x48, 0x48), (0x6C, 0x68), (0x75, 0x6D)])
        self.assertEqual(kb.plan(MEASURED, dict(MEASURED)), [])


class Simulator(unittest.TestCase):
    def test_sim_matches_measured_replies(self):
        k = kb.Keyboard(sim.SimKeyboard())
        state = k.snapshot()
        self.assertEqual(set(state.raw), set(fixtures.KEYBOARD))
        for name in fixtures.KEYBOARD:
            self.assertEqual(state.raw[name], fixtures.keyboard_reply(name), name)
        self.assertEqual(state.slots, MEASURED)

    def test_sim_refuses_unmodelled(self):
        s = sim.SimKeyboard()
        self.assertEqual(s.exchange(bytes([0x89]) + bytes(32))[:3], bytes([0x54, 0xE4, 0x09]))
        for packet in (kb.pad([0x52, 0x70]), kb.pad([0x52, 0x76, 0xFF]), bytes(64)):
            with self.assertRaises(sim.NotModelled):
                s.exchange(packet)

    def test_unsolicited_report_stops_strict_reads(self):
        s = sim.SimKeyboard()
        s.unsolicited = 1
        with self.assertRaises(ValueError):
            kb.Keyboard(s).read('volume')
        s.unsolicited = 1
        kb.Keyboard(s, strict=False).read('volume')

    def test_scramble_then_restore_round_trip(self):
        s = sim.SimKeyboard()
        k = kb.Keyboard(s)
        backup = k.snapshot()
        for key, usage in [(0x47, 0x6E), (0x48, 0x6F), (0x6C, 0x70), (0x75, 0x75)]:
            k.set_mapping(key, usage)
        live = k.snapshot(backup.slots)
        self.assertEqual(live.slots, {0x47: 0x6E, 0x48: 0x6F, 0x6C: 0x70, 0x6D: 0x69,
                                      0x74: 0x6C, 0x75: None})
        kb.check_restorable(backup, live)
        writes = kb.plan(backup.slots, live.slots)
        self.assertEqual(writes, [(0x47, 0x47), (0x48, 0x48), (0x6C, 0x68), (0x75, 0x6D)])
        s.tx.clear()
        for key, usage in writes:
            k.set_mapping(key, usage)
        self.assertEqual(s.tx, [kb.set_request(*w) for w in writes])
        after = k.snapshot(set(backup.slots) | {key for key, _ in writes})
        self.assertEqual(kb.compare(backup, after), [])

    def test_every_sent_packet_is_report_52(self):
        s = sim.SimKeyboard()
        k = kb.Keyboard(s)
        k.snapshot([0x47])
        k.set_mapping(0x47, 0x6E)
        k.set_mapping(0x47, 0x47)
        self.assertTrue(s.tx)
        self.assertTrue(all(len(p) == 33 and p[0] == 0x52 for p in s.tx))
        self.assertTrue(all(p[1] in kb.READS.values() or p[:8] == kb.SET_PREFIX for p in s.tx))

    def test_restore_refusals(self):
        k = kb.Keyboard(sim.SimKeyboard())
        backup = k.snapshot()
        for change in (dict(name='Other'), dict(volume=3), dict(flags=1)):
            live = kb.Keyboard(sim.SimKeyboard(**change)).snapshot()
            with self.assertRaises(ValueError):
                kb.check_restorable(backup, live)
        live = k.snapshot()
        live.raw['macros'] = reply(0x82, 0x6C, 0, 0, 0)
        with self.assertRaises(ValueError):
            kb.check_restorable(backup, live)

    def test_state_save_load(self):
        state = kb.Keyboard(sim.SimKeyboard()).snapshot([0x47])
        folder = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR')))
        state.save(folder)
        loaded = kb.State.load(folder)
        self.assertEqual(loaded.raw, state.raw)
        self.assertEqual(loaded.slots, {**MEASURED, 0x47: None})

    def test_ack_required(self):
        class Rejecting(sim.SimKeyboard):
            def exchange(self, packet):
                super().exchange(packet)
                return reply(0xE4, 0x09)
        with self.assertRaises(ValueError):
            kb.Keyboard(Rejecting()).set_mapping(0x47, 0x6E)


if __name__ == '__main__':
    unittest.main()
