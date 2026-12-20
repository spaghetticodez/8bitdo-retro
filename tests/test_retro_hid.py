import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from retro import hid, keyboard as kb


class Guards(unittest.TestCase):
    def test_keyboard_target(self):
        k = hid.KEYBOARD
        k.check('0003:2DC8:5200.0001', '02', k.digest)
        for identity, interface, digest in [('0003:2DC8:5201.0001', '02', k.digest),
                                            ('0003:2DC8:5200.0001', '01', k.digest),
                                            ('0003:2DC8:5200.0001', '02', 'wrong')]:
            with self.assertRaises(ValueError):
                k.check(identity, interface, digest)

    def test_mouse_target(self):
        m = hid.MOUSE
        for pid, iface, digest in [('5206', '02', m.digest), ('5205', '03', m.digest),
                                   ('5205', '02', 'bad'), ('5200', '02', hid.KEYBOARD.digest)]:
            with self.assertRaises(ValueError):
                m.check('0003:2DC8:' + pid + '.0014', iface, digest)

    def test_node_must_be_explicit_hidraw(self):
        for node in ('hidraw2', '/dev/hidraw', '/dev/sda', '/tmp/hidraw2', '/dev/hidraw2/../sda'):
            with self.assertRaises(ValueError):
                hid.Hidraw(node, hid.KEYBOARD)


class FakeSysfs(unittest.TestCase):
    def make(self, entries):
        root = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR')))
        for n, (name, iface) in enumerate(entries):
            dev = root / 'usb' / f'if{n}' / name
            dev.mkdir(parents=True)
            (dev.parent / 'bInterfaceNumber').write_text(iface + '\n')
            link = root / 'class' / f'hidraw{n}'
            link.mkdir(parents=True)
            (link / 'device').symlink_to(dev)
        return root / 'class'

    def test_discover_and_classify(self):
        root = self.make([('0003:2DC8:5200.0001', '02'), ('0003:2DC8:5200.0002', '01'),
                          ('0003:2DC8:5206.0003', '02'), ('0003:046D:C52B.0004', '02')])
        found = hid.discover(root)
        self.assertEqual(found, {'5200': ['hidraw0'], '5206': ['hidraw2']})
        self.assertEqual(hid.classify(found), {'keyboard': 'wired', 'mouse': 'receiver'})
        self.assertEqual(hid.classify({'5200': ['a', 'b']})['keyboard'], 'ambiguous')
        self.assertEqual(hid.classify({}), {'keyboard': 'absent', 'mouse': 'absent'})


class Unverified(hid.Hidraw):
    """Test-only: a socket stands in for the node; the guard is stubbed."""

    def __init__(self, fd):
        self.fd, self.node, self.target, self.timeout = fd, 'socket', None, 0.2

    def verify(self):
        pass


class Transport(unittest.TestCase):
    def test_exchange_and_drain(self):
        a, b = socket.socketpair()
        with a, b:
            t = Unverified(a.fileno())
            b.sendall(b'reply')
            self.assertEqual(t.exchange(b'request'), b'reply')
            self.assertEqual(b.recv(64), b'request')
            with self.assertRaises(TimeoutError):
                t.exchange(b'x')
            b.recv(64)
            b.sendall(b'1')
            self.assertEqual(t.drain(0.05), 1)
            self.assertEqual(t.drain(0.05), 0)

    def test_report_flood_after_ack_stops_without_retry(self):
        a, b = socket.socketpair(type=socket.SOCK_DGRAM)
        with a, b:
            b.send(kb.ACK)
            for _ in range(33):
                b.send(b'x')
            with self.assertRaises(TimeoutError):
                kb.Keyboard(Unverified(a.fileno())).set_mapping(0x6d, 0x69)
            b.setblocking(False)
            self.assertEqual(b.recv(64), kb.set_request(0x6d, 0x69))
            with self.assertRaises(BlockingIOError):
                b.recv(64)
            self.assertEqual(a.recv(64, socket.MSG_DONTWAIT), b'x')

    def test_drain_deadline_is_not_reset_by_input(self):
        a, b = socket.socketpair()
        with a, b, patch('time.monotonic', side_effect=[0, 0, 0.95, 1.0]):
            b.sendall(b'x')
            with self.assertRaises(TimeoutError):
                Unverified(a.fileno()).drain()

    def test_guard_runs_before_write(self):
        a, b = socket.socketpair()
        with a, b:
            t = Unverified(a.fileno())
            t.verify = lambda: (_ for _ in ()).throw(ValueError('guard'))
            with self.assertRaises(ValueError):
                t.exchange(b'request')
            b.setblocking(False)
            with self.assertRaises(BlockingIOError):
                b.recv(64)


if __name__ == '__main__':
    unittest.main()
