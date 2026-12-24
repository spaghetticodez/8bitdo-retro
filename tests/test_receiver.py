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

    def test_no_write_can_be_sent_through_the_receiver(self):
        t = Scripted(bytes(64))
        m = mouse.Mouse(t, relayed=True)
        for call in (lambda: m.set_rate(1000), lambda: m.set_dpi(800), lambda: m.set_button(5, 15)):
            with self.assertRaisesRegex(ValueError, 'receiver'):
                call()
        self.assertEqual(t.tx, [])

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
                       bytes.fromhex('0006020301').ljust(65, b'\0')):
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

    def test_cable_wins_and_changes_stay_cable_only(self):
        both = {'5205': ['hidraw5'], '5206': ['hidraw2']}
        with patch.object(r, 'read_device', return_value={'cable': True}) as cable:
            self.assertEqual(r.snapshot('mouse', both)['data'], {'cable': True})
        cable.assert_called_once_with('mouse', '/dev/hidraw5')
        with patch.object(r.hid.os, 'open', side_effect=AssertionError):
            for action in ('mouseplan', 'mouseapply'):
                with self.assertRaisesRegex(ValueError, 'no single wired mouse'):
                    r.change_mouse(action, ['hz:500:1000'], self.FOUND)


if __name__ == '__main__':
    unittest.main()
