import unittest

from retro import fixtures, mouse as m, sim


class Requests(unittest.TestCase):
    def test_exact_reads(self):
        expected = ['040401', '062501', '062701', '062601', '062401', '062301',
                    '06280100', '06280101', '061201', '060d01', '061c0100000a00',
                    '061c0100002a00', '061401090102', '061401090302',
                    '061401090502', '061401090702']
        self.assertEqual([m.request(q) for q in m.QUERIES],
                         [bytes.fromhex('0001' + s).ljust(65, b'\0') for s in expected])
        with self.assertRaises(KeyError):
            m.request('reset')

    def test_mode_is_always_read(self):
        # body = 01 class command MODE …; MODE 01 read, 04 write. Leading 00 is the hidraw report id.
        self.assertTrue(all(m.request(q)[1] == 1 and m.request(q)[4] == 1 for q in m.QUERIES))
        self.assertFalse(any(m.request(q)[4] == 4 for q in m.QUERIES))

    def test_reply(self):
        good = bytes.fromhex('21040411') + bytes(60)
        m.check_reply('version', good)
        for r in (good[:-1], good + b'x', b'\1' + good[1:], bytes.fromhex('21040414') + good[4:]):
            with self.assertRaises(ValueError):
                m.check_reply('version', r)
        with self.assertRaises(ValueError):
            m.check_reply('edition', good)


class Settings(unittest.TestCase):
    def test_measured_settings_through_sim(self):
        s = sim.SimMouse()
        self.assertEqual(m.Mouse(s).settings(),
                         {'version': '10.14', 'dpi': 1200, 'hz': 1000, 'lift': 1, 'slots': [15, 16]})
        self.assertEqual(s.tx, [m.request(q) for q in m.SETTINGS])

    def test_every_measured_reply_passes_its_check(self):
        for q in fixtures.MOUSE:
            m.check_reply(q, fixtures.mouse_reply(q))

    def test_gate(self):
        with self.assertRaises(ValueError):
            m.parse_settings({q: bytes(60) for q in m.SETTINGS})
        bad = sim.SimMouse({'edition': bytes.fromhex('2106251100000002').ljust(64, b'\0')})
        with self.assertRaises(ValueError):
            m.Mouse(bad).settings()

    def test_sim_refuses_unmeasured(self):
        with self.assertRaises(sim.NotModelled):
            sim.SimMouse().exchange(m.request('name-2'))
        write = bytearray(m.request('rate'))
        write[4] = 4  # MODE byte: 04 = write
        with self.assertRaises(sim.NotModelled):
            sim.SimMouse().exchange(bytes(write))


if __name__ == '__main__':
    unittest.main()
