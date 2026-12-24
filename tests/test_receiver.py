"""R8 through the 2.4 GHz receiver (2dc8:5206): measured on 2026-12-24, read-only."""
import os
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import reader as r  # noqa: E402
from retro import fixtures, hid, mouse, sim  # noqa: E402

LINK = bytes.fromhex('0006030a01').ljust(65, b'\0')
LINKED = bytes.fromhex('26030a1101').ljust(64, b'\0')
# Measured immediate report for the version request, and the relayed answer.
VERSION_NOW = (bytes.fromhex('21040401') + bytes(36) + b'\x14').ljust(64, b'\0')
VERSION = bytes.fromhex('0104041150001003015001000a25022717200e01').ljust(64, b'\0')
WIRELESS = {'version': '10.14', 'dpi': 1600, 'hz': 500, 'lift': 1, 'slots': [15, 16]}


class Scripted:
    """Transport double: exchange() answers from a table, receive() from a queue."""

    def __init__(self, now, later=()):
        self.now, self.later, self.tx = now, list(later), []

    def exchange(self, packet):
        self.tx.append(bytes(packet))
        return self.now

    def receive(self):
        if not self.later:
            raise TimeoutError('no reply; no retry')
        return self.later.pop(0)


class Protocol(unittest.TestCase):
    def test_link_request_is_the_measured_packet(self):
        self.assertEqual(mouse.LINK_REQUEST, LINK)

    def test_linked(self):
        t = Scripted(LINKED)
        self.assertIs(mouse.Mouse(t, relayed=True).linked(), True)
        self.assertEqual(t.tx, [LINK])

    def test_other_link_byte_is_not_linked(self):
        reply = bytes.fromhex('26030a1100').ljust(64, b'\0')
        self.assertIs(mouse.Mouse(Scripted(reply), relayed=True).linked(), False)

    def test_unexpected_link_reply_is_refused(self):
        for bad in (bytes.fromhex('21030a1101').ljust(64, b'\0'), LINKED[:63],
                    bytes.fromhex('26030a0101').ljust(64, b'\0'), bytes(64)):
            with self.subTest(bad=bad[:5].hex()), self.assertRaisesRegex(ValueError, 'link reply'):
                mouse.Mouse(Scripted(bad), relayed=True).linked()

    def test_link_check_is_never_sent_by_cable(self):
        t = Scripted(LINKED)
        with self.assertRaises(ValueError):
            mouse.Mouse(t).linked()
        self.assertEqual(t.tx, [])

    def test_relayed_read_skips_the_immediate_report(self):
        t = Scripted(VERSION_NOW, [VERSION])
        self.assertEqual(mouse.Mouse(t, relayed=True).read('version'), VERSION)
        self.assertEqual(t.tx, [mouse.request('version')])

    def test_sleeping_mouse_is_reported_as_asleep_without_retry(self):
        t = Scripted(VERSION_NOW)
        with self.assertRaises(mouse.Asleep):
            mouse.Mouse(t, relayed=True).read('version')
        self.assertEqual(len(t.tx), 1)

    def test_relayed_read_refuses_wrong_reports(self):
        wired = b'\x21' + VERSION[1:]
        cases = [(VERSION, [VERSION]),            # no immediate report
                 (VERSION_NOW, [wired]),          # cable header through the receiver
                 (VERSION_NOW, [VERSION_NOW]),    # immediate report twice
                 (VERSION_NOW, [bytes.fromhex('01062511').ljust(64, b'\0')]),  # other command
                 (VERSION_NOW, [VERSION[:63]])]
        for now, later in cases:
            with self.subTest(now=now[:4].hex(), later=later[0][:4].hex()), self.assertRaises(ValueError):
                mouse.Mouse(Scripted(now, later), relayed=True).read('version')

    def test_cable_reply_header_is_unchanged(self):
        wired = b'\x21' + VERSION[1:]
        self.assertEqual(mouse.Mouse(Scripted(wired)).read('version'), wired)
        with self.assertRaises(ValueError):
            mouse.Mouse(Scripted(VERSION)).read('version')

    def test_only_the_rate_can_be_written_through_the_receiver(self):
        t = Scripted(bytes(64))
        m = mouse.Mouse(t, relayed=True)
        for call in (lambda: m.set_dpi(800), lambda: m.set_button(5, 15), lambda: m.set_rate(8000),
                     lambda: m.set_rate(123)):
            with self.assertRaises(ValueError):
                call()
        self.assertEqual(t.tx, [])

    def test_wireless_rate_packets_are_the_measured_ones(self):
        for index, hz in enumerate((250, 500, 1000, 2000, 4000)):
            expected = bytes.fromhex(f'0001060d04050{index}00000000fa00f401e803d007a00f0000').ljust(65, b'\0')
            self.assertEqual(mouse.rate_request(hz, relayed=True), expected)
            self.assertEqual(mouse.shown_packet(expected), expected[:23].hex(' '))
        for bad in (8000, 0, None, '1000', True):
            with self.assertRaises(ValueError):
                mouse.rate_request(bad, relayed=True)
        self.assertEqual(mouse.rate_request(1000)[5:7], bytes([6, 2]))  # cable form unchanged

    def test_relayed_rate_write_waits_for_the_mouse_ack(self):
        s = sim.SimReceiver()
        m = mouse.Mouse(s, relayed=True)
        ack = m.set_rate(2000)
        self.assertEqual(ack[:6], bytes.fromhex('01060d140503'))
        self.assertEqual(s.tx, [mouse.rate_request(2000, relayed=True)])
        self.assertEqual(m.settings()['hz'], 2000)

    def test_relayed_rate_write_refuses_wrong_reports_and_sleep(self):
        packet = mouse.rate_request(1000, relayed=True)
        now = (bytes([0x21]) + packet[2:41] + b'\x14').ljust(64, b'\0')
        ack = bytes.fromhex('01060d14050200000000fa00f401e803d007a00f').ljust(64, b'\0')
        self.assertEqual(mouse.Mouse(Scripted(now, [ack]), relayed=True).set_rate(1000), ack)
        cable_ack = b'\x21' + ack[1:]
        read_reply = bytes.fromhex('01060d1105020000fa00f401e803d007a00f').ljust(64, b'\0')
        for first, later in ((ack, [ack]), (now, [cable_ack]), (now, [read_reply]), (now, [now])):
            t = Scripted(first, later)
            with self.subTest(first=first[:4].hex(), later=later[0][:4].hex()), self.assertRaises(ValueError):
                mouse.Mouse(t, relayed=True).set_rate(1000)
            self.assertEqual(len(t.tx), 1)
        t = Scripted(now)
        with self.assertRaises(mouse.Asleep):
            mouse.Mouse(t, relayed=True).set_rate(1000)
        self.assertEqual(len(t.tx), 1)

    def test_settings_through_the_simulated_receiver(self):
        s = sim.SimReceiver()
        m = mouse.Mouse(s, relayed=True)
        self.assertIs(m.linked(), True)
        self.assertEqual(m.settings(), WIRELESS)
        self.assertEqual(s.tx, [LINK] + [mouse.request(q) for q in mouse.SETTINGS])

    def test_rate_table_size_is_tied_to_the_connection(self):
        cable = {q: fixtures.mouse_reply(q)[4:] for q in mouse.SETTINGS}
        radio = {q: fixtures.receiver_reply(q)[4:] for q in mouse.SETTINGS}
        self.assertEqual(mouse.parse_settings(cable)['hz'], 1000)
        self.assertEqual(mouse.parse_settings(radio, rates=5)['hz'], 500)
        for data, rates in ((cable, 5), (radio, 6)):
            with self.assertRaises(ValueError):
                mouse.parse_settings(data, rates=rates)

    def test_simulator_models_only_what_was_measured(self):
        s = sim.SimReceiver()
        for packet in (mouse.rate_request(1000), mouse.dpi_request(800), mouse.button_request(5, 15),
                       bytes.fromhex('0006020301').ljust(65, b'\0'),
                       bytes.fromhex('0001060d04050500000000fa00f401e803d007a00f0000').ljust(65, b'\0')):
            with self.assertRaises(sim.NotModelled):
                s.exchange(packet)
        with self.assertRaises(sim.NotModelled):
            sim.SimReceiver(linked=False).exchange(LINK)
        asleep = sim.SimReceiver(awake=False)
        self.assertEqual(asleep.exchange(mouse.request('version')), VERSION_NOW)
        with self.assertRaises(TimeoutError):
            asleep.receive()
        dpi_y = sim.SimReceiver().exchange(mouse.request('dpi-y'))
        self.assertEqual(dpi_y[:6], bytes.fromhex('210628010100'))  # parameters echoed


class Transport(unittest.TestCase):
    def test_receiver_target_is_5206_interface_2_only(self):
        digest = hid.MOUSE.digest
        hid.MOUSE_RECEIVER.check('0003:2DC8:5206.000F', '02', digest)
        for args in (('0003:2DC8:5205.000F', '02', digest), ('0003:2DC8:5206.000F', '03', digest),
                     ('0003:2DC8:5206.000F', '02', hid.KEYBOARD.digest),
                     ('0003:2DC8:5201.000F', '02', digest)):
            with self.subTest(args=args[:2]), self.assertRaises(ValueError):
                hid.MOUSE_RECEIVER.check(*args)

    def test_receive_returns_the_next_report_or_times_out(self):
        a, b = socket.socketpair(type=socket.SOCK_DGRAM)
        try:
            t = hid.Hidraw.__new__(hid.Hidraw)
            t.fd, t.timeout = a.fileno(), 0.05
            b.send(VERSION)
            self.assertEqual(t.receive(), VERSION)
            with self.assertRaises(TimeoutError):
                t.receive()
        finally:
            a.close()
            b.close()


class Popup(unittest.TestCase):
    FOUND = {'5201': ['hidraw11'], '5206': ['hidraw2']}

    def opened(self, device):
        class Opened:
            def __init__(inner, node, target, timeout=1.0):
                self.assertEqual((node, target), ('/dev/hidraw2', hid.MOUSE_RECEIVER))

            def __enter__(inner):
                return device

            def __exit__(inner, *exc):
                pass
        return patch.object(r.hid, 'Hidraw', Opened)

    def test_mouse_read_through_receiver(self):
        s = sim.SimReceiver()
        with self.opened(s):
            self.assertEqual(r.snapshot('mouse', self.FOUND),
                             {'keyboard': 'receiver', 'mouse': 'receiver', 'link': 'linked', 'data': WIRELESS})
        self.assertEqual(s.tx, [LINK] + [mouse.request(q) for q in mouse.SETTINGS])

    def test_asleep_and_not_linked_carry_no_data(self):
        with self.opened(sim.SimReceiver(awake=False)):
            self.assertEqual(r.snapshot('mouse', self.FOUND),
                             {'keyboard': 'receiver', 'mouse': 'receiver', 'link': 'asleep'})
        off = Scripted(bytes.fromhex('26030a1100').ljust(64, b'\0'))
        with self.opened(off):
            self.assertEqual(r.snapshot('mouse', self.FOUND),
                             {'keyboard': 'receiver', 'mouse': 'receiver', 'link': 'off'})
        self.assertEqual(off.tx, [LINK])  # no mouse-addressed request without a link

    def test_scan_keyboard_and_duplicates_open_nothing(self):
        with patch.object(r.hid.os, 'open', side_effect=AssertionError):
            for action in ('scan', 'keyboard'):
                self.assertEqual(r.snapshot(action, self.FOUND), {'keyboard': 'receiver', 'mouse': 'receiver'})
            self.assertEqual(r.snapshot('mouse', {'5206': ['hidraw2', 'hidraw7']}),
                             {'keyboard': 'absent', 'mouse': 'receiver'})

    def test_cable_wins(self):
        both = {'5205': ['hidraw5'], '5206': ['hidraw2']}
        with patch.object(r, 'read_device', return_value={'cable': True}) as cable:
            self.assertEqual(r.snapshot('mouse', both)['data'], {'cable': True})
        cable.assert_called_once_with('mouse', '/dev/hidraw5')

    def test_only_a_wireless_rate_change_opens_the_receiver(self):
        with patch.object(r.hid.os, 'open', side_effect=AssertionError):
            for tokens in (['dpi:1600:800'], ['front:15:17'], ['hz:500:1000', 'dpi:1600:800'],
                           ['hz:500:8000'], ['hz:8000:500']):
                for action in ('mouseplan', 'mouseapply'):
                    with self.subTest(tokens=tokens, action=action), \
                            self.assertRaisesRegex(ValueError, 'no single wired mouse'):
                        r.change_mouse(action, tokens, self.FOUND)
            with self.assertRaisesRegex(ValueError, 'no single wired mouse'):
                r.change_mouse('mouseplan', ['hz:500:1000'], {'5206': ['hidraw2', 'hidraw7']})

    def test_wireless_rate_plan_writes_nothing(self):
        s = sim.SimReceiver()
        with self.opened(s):
            plan = r.change_mouse('mouseplan', ['hz:500:1000'], self.FOUND)
        self.assertEqual(plan, {'plan': [{'field': 'hz', 'from': 500, 'to': 1000, 'packet':
                                          '00 01 06 0d 04 05 02 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 00 00'}]})
        self.assertEqual(s.tx, [LINK] + [mouse.request(q) for q in mouse.SETTINGS])

    def test_wireless_rate_apply_backs_up_writes_once_and_reads_back(self):
        import json
        import tempfile
        s = sim.SimReceiver()
        with tempfile.TemporaryDirectory() as root, patch.object(r, 'BACKUPS', r.Path(root)), self.opened(s):
            result = r.change_mouse('mouseapply', ['hz:500:1000'], self.FOUND)
            saved = json.loads((r.Path(result['backup']) / 'before.json').read_text())
        self.assertEqual(saved, WIRELESS)
        self.assertEqual(result['data'], {**WIRELESS, 'hz': 1000})
        self.assertEqual((result['applied'], result['written']), (True, 1))
        reads = [mouse.request(q) for q in mouse.SETTINGS]
        self.assertEqual(s.tx, [LINK] + reads + [mouse.rate_request(1000, relayed=True)] + reads)

    def test_wireless_refusals_happen_before_any_write(self):
        stale = sim.SimReceiver()
        with self.opened(stale), self.assertRaisesRegex(ValueError, 'changed since read'):
            r.change_mouse('mouseapply', ['hz:1000:2000'], self.FOUND)
        asleep = sim.SimReceiver(awake=False)
        with self.opened(asleep), self.assertRaisesRegex(ValueError, 'mouse asleep'):
            r.change_mouse('mouseapply', ['hz:500:1000'], self.FOUND)
        off = Scripted(bytes.fromhex('26030a1100').ljust(64, b'\0'))
        with self.opened(off), self.assertRaisesRegex(ValueError, 'mouse not linked'):
            r.change_mouse('mouseapply', ['hz:500:1000'], self.FOUND)
        self.assertEqual(off.tx, [LINK])
        for device in (stale, asleep):
            self.assertFalse(any(p[4] == 4 for p in device.tx))
        for reason in ('mouse asleep', 'mouse not linked'):
            self.assertIn(reason, r.REASONS)

    def test_sleep_after_the_write_is_uncertain_not_refused(self):
        import tempfile

        class Dozes(sim.SimReceiver):
            def exchange(self, packet):
                reply = super().exchange(packet)
                if packet[4] == 4:
                    self.awake = False  # ACK arrives, later reads go unanswered
                return reply
        s = Dozes()
        with tempfile.TemporaryDirectory() as root, patch.object(r, 'BACKUPS', r.Path(root)), self.opened(s):
            result = r.change_mouse('mouseapply', ['hz:500:1000'], self.FOUND)
        self.assertEqual((result['applied'], result.get('uncertain'), result['written']), (False, True, 1))
        self.assertNotIn('data', result)


if __name__ == '__main__':
    unittest.main()
