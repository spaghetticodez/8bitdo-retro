"""Measured R8 writes. Simulator only.

Poll rates and DPI stages below were read back on the wired R8. Nothing else can be built.
"""
import os
import sys
import tempfile
import unittest

from retro import fixtures, mouse as m, sim


def padded(hex_body):
    return bytes.fromhex(hex_body).ljust(65, b'\0')


RATE_250 = padded('0001060d04060000000000fa00f401e803d007a00f401f')
RATE_500 = padded('0001060d04060100000000fa00f401e803d007a00f401f')
RATE_1000 = padded('0001060d04060200000000fa00f401e803d007a00f401f')
RATE_8000 = padded('0001060d04060500000000fa00f401e803d007a00f401f')
DPI_800 = padded('000106120406002003')
BUTTON_5 = padded('00010610040005f3000000')
BUTTON_6 = padded('00010610040006f4000000')


class Builders(unittest.TestCase):
    def test_measured_packets(self):
        self.assertEqual(m.rate_request(250), RATE_250)
        self.assertEqual(m.rate_request(500), RATE_500)
        self.assertEqual(m.rate_request(1000), RATE_1000)
        self.assertEqual(m.rate_request(8000), RATE_8000)
        self.assertEqual(m.dpi_request(800), DPI_800)
        self.assertEqual(m.dpi_request(6400), padded('000106120406050019'))
        self.assertEqual(m.button_request(5), BUTTON_5)
        self.assertEqual(m.button_request(6), BUTTON_6)
        self.assertEqual(m.button_request(5, 13), padded('00010610040005f1000000'))
        self.assertEqual(m.button_request(6, 24), padded('00010610040006fc000000'))
        with self.assertRaises(ValueError):
            m.button_request(5, 12)
        self.assertTrue(all(p[4] == 4 and p[1] == 1 for p in
                            (RATE_500, RATE_1000, BUTTON_5, BUTTON_6)))

    def test_unmeasured_targets_build_nothing(self):
        for hz in (0, 100, 700, 1001, 16000, -1):
            with self.assertRaises(ValueError):
                m.rate_request(hz)
        for dpi in (0, 50, 900, 26000, 1201):
            with self.assertRaises(ValueError):
                m.dpi_request(dpi)
        for index in (0, 1, 4, 7, 8, 9, 255):
            with self.assertRaises(ValueError):
                m.button_request(index)


class Plan(unittest.TestCase):
    def live(self, **over):
        base = {'version': '10.14', 'dpi': 1200, 'hz': 1000, 'lift': 1, 'slots': [15, 16],
                'edition': 1}
        base.update(over)
        return base

    def test_only_measured_differences(self):
        live = self.live()
        self.assertEqual(m.plan_settings(live, live), [])
        self.assertEqual(m.plan_settings(live, self.live(hz=500)), [RATE_500])
        self.assertEqual(m.plan_settings(live, self.live(hz=250, dpi=800)), [RATE_250, DPI_800])
        disabled = self.live(slots=[0, 0])
        self.assertEqual(m.plan_settings(disabled, self.live()), [BUTTON_5, BUTTON_6])
        self.assertEqual(m.plan_settings(disabled, self.live(hz=500)),
                         [RATE_500, BUTTON_5, BUTTON_6])
        self.assertEqual(m.plan_settings(self.live(slots=[0, 16]), self.live()), [BUTTON_5])
        self.assertEqual(m.plan_settings(live, self.live(slots=[13, 24])), [
            m.button_request(5, 13), m.button_request(6, 24)])

    def test_refuses_before_any_packet(self):
        live = self.live()
        for desired in (
            self.live(dpi=900), self.live(lift=2), self.live(edition=0),
            self.live(version='11.03'), self.live(slots=[0, 0]),
            self.live(slots=[12, 16]), self.live(hz=700),
        ):
            with self.assertRaises(ValueError):
                m.plan_settings(live, desired)
        with self.assertRaises(ValueError):
            m.plan_settings(live, {'hz': 500})
        with self.assertRaises(ValueError):
            m.plan_settings(live, self.live(slots=15))


class Simulator(unittest.TestCase):
    def test_rate_round_trip(self):
        s = sim.SimMouse()
        mouse = m.Mouse(s)
        before = len(s.tx)
        mouse.set_rate(500)
        self.assertEqual(s.tx[before:], [RATE_500])
        self.assertEqual(mouse.settings()['hz'], 500)
        start = len(s.tx)
        mouse.set_rate(1000)
        self.assertEqual(s.tx[start:], [RATE_1000])
        self.assertEqual(mouse.settings()['hz'], 1000)

    def test_dpi_stage_round_trip(self):
        s = sim.SimMouse()
        mouse = m.Mouse(s)
        mouse.set_dpi(800)
        self.assertEqual(mouse.settings()['dpi'], 800)
        mouse.set_dpi(6400)
        self.assertEqual(mouse.settings()['dpi'], 6400)
        self.assertEqual(s.replies['dpi-x'], fixtures.mouse_reply('dpi-x'))

    def test_side_buttons_round_trip(self):
        disabled = bytearray(fixtures.mouse_reply('buttons-5'))
        disabled[9] = disabled[15] = 255
        s = sim.SimMouse({'buttons-5': bytes(disabled)})
        mouse = m.Mouse(s)
        self.assertEqual(mouse.settings()['slots'], [0, 0])
        mouse.set_button(5)
        self.assertEqual(mouse.settings()['slots'], [15, 0])
        mouse.set_button(6)
        self.assertEqual(mouse.settings()['slots'], [15, 16])
        self.assertEqual(s.replies['buttons-5'], fixtures.mouse_reply('buttons-5'))

    def test_one_send_and_no_retry_on_bad_ack(self):
        class Bad:
            def __init__(self):
                self.tx = []

            def exchange(self, packet):
                self.tx.append(bytes(packet))
                return bytes(64)

        bad = Bad()
        with self.assertRaises(ValueError):
            m.Mouse(bad).set_rate(500)
        with self.assertRaises(ValueError):
            m.Mouse(bad).set_button(5)
        self.assertEqual(bad.tx, [RATE_500, BUTTON_5])

    def test_refused_write_is_not_sent(self):
        s = sim.SimMouse()
        mouse = m.Mouse(s)
        mouse.settings()
        sent = list(s.tx)
        for call in (lambda: mouse.set_rate(700), lambda: mouse.set_dpi(900), lambda: mouse.set_button(1)):
            with self.assertRaises(ValueError):
                call()
        self.assertEqual(s.tx, sent)

    def test_sim_rejects_unmeasured_writes(self):
        s = sim.SimMouse()
        hand = bytearray(RATE_1000)
        hand[12] ^= 0xFF  # the rate table no longer matches the measured template
        samples = (
            bytes(hand),
            bytes([0, 1, 6, 0x0D, 4]).ljust(65, b'\0'),
            bytes([0, 1, 6, 0x33, 4]).ljust(65, b'\0'),
            bytes([0, 1, 1, 0x33, 4]).ljust(65, b'\0'),
            bytes([0, 1, 6, 0x28, 4, 0]).ljust(65, b'\0'),
            bytes([0, 1, 6, 0x26, 4, 2]).ljust(65, b'\0'),
            bytes([0, 1, 6, 0x10, 4, 0, 5, 0xFF, 0, 0, 0]).ljust(65, b'\0'),
        )
        for packet in samples:
            with self.assertRaises(sim.NotModelled):
                s.exchange(packet)


class Popup(unittest.TestCase):
    def test_plan_reads_and_apply_writes_the_measured_packets(self):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import reader
        device = sim.SimMouse()
        plan = reader.plan_mouse(device, ['hz:1000:8000', 'dpi:1200:800'])
        self.assertEqual([item['packet'] for item in plan['plan']], [
            RATE_8000.rstrip(b'\0').hex(' '), DPI_800.rstrip(b'\0').hex(' ')])
        front = reader.plan_mouse(device, ['front:15:13'])
        self.assertEqual(front['plan'][0]['packet'], '00 01 06 10 04 00 05 f1 00 00 00')
        self.assertTrue(front['plan'][0]['packet'].endswith('00 00 00'))
        self.assertTrue(all(packet[4] == 1 for packet in device.tx))
        root = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
        result = reader.apply_mouse(device, ['hz:1000:8000', 'dpi:1200:800', 'front:15:13'], root)
        self.assertTrue(result['applied'])
        self.assertEqual(result['data']['hz'], 8000)
        self.assertEqual(result['data']['dpi'], 800)
        self.assertEqual(result['data']['slots'], [13, 16])
        self.assertEqual(reader.main(['mouseplan', 'hz:1000:700']), 1)

    def test_collateral_change_is_not_confirmed(self):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import reader

        class DpiWriteMovesRate(sim.SimMouse):
            def exchange(self, packet):
                reply = super().exchange(packet)
                if packet[2:5] == bytes([6, 0x12, 4]):
                    rate = bytearray(self.replies['rate'])
                    rate[5] = 0
                    self.replies['rate'] = bytes(rate)
                return reply

        root = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
        result = reader.apply_mouse(DpiWriteMovesRate(), ['dpi:1200:800'], root)
        self.assertFalse(result['applied'])
        self.assertNotIn('uncertain', result)
        self.assertEqual((result['data']['dpi'], result['data']['hz']), (800, 250))

    def test_later_write_failure_keeps_the_backup(self):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import reader

        class SecondWriteFails(sim.SimMouse):
            def __init__(self):
                super().__init__()
                self.writes = 0

            def exchange(self, packet):
                if packet[4] == 4:
                    self.writes += 1
                    if self.writes > 1:
                        raise TimeoutError('no reply')
                return super().exchange(packet)

        root = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
        result = reader.apply_mouse(SecondWriteFails(), ['hz:1000:250', 'dpi:1200:800'], root)
        self.assertFalse(result['applied'])
        self.assertEqual(result['written'], 1)
        self.assertTrue(result['uncertain'])
        self.assertTrue(os.path.isfile(os.path.join(result['backup'], 'before.json')))


if __name__ == '__main__':
    unittest.main()
