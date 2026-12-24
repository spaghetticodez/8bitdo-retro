"""hidraw discovery, device guards and a one-request-one-reply transport. No retries."""
import hashlib
import os
from pathlib import Path
import re
import select
import time

SYSFS = Path('/sys/class/hidraw')
# kind: (wired product id, receiver product id)
DEVICES = {'keyboard': ('5200', '5201'), 'mouse': ('5205', '5206')}


class Target:
    """The exact interface a transport may talk to: product id, interface 02, descriptor hash."""

    def __init__(self, product, digest, label):
        self.product, self.digest, self.label = product, digest, label

    def check(self, identity, interface, digest):
        if (not re.fullmatch(rf'0003:2DC8:{self.product}\.[0-9A-F]+', identity)
                or interface != '02' or digest != self.digest):
            raise ValueError(f'not the measured {self.label} configuration interface')


KEYBOARD = Target('5200', '7e4a611cad64fe86143a84cf5f0a968a94def89c5f6d50db5bf3a7ec0932e3f7',
                  'wired keyboard')
MOUSE = Target('5205', '23e33901919ad6b26a0321a9637b177734d7d7a40d6167fb37811fa2c7a017e7',
               'wired R8')
# The receiver's interface 2 has the same report descriptor as the wired mouse (measured 2026-12-24).
MOUSE_RECEIVER = Target('5206', MOUSE.digest, 'R8 receiver')


def discover(root=SYSFS):
    """{product id: [hidrawN, ...]} for interface 02 of known products. Opens nothing."""
    found = {}
    for link in root.glob('hidraw[0-9]*'):
        try:
            hid = (link / 'device').resolve(strict=True)
            match = re.fullmatch(r'0003:2DC8:(520[0156])\.[A-F0-9]+', hid.name)
            if match and (hid.parent / 'bInterfaceNumber').read_text().strip() == '02':
                found.setdefault(match[1], []).append(link.name)
        except FileNotFoundError:
            continue  # unplugged during enumeration
    return found


def classify(found):
    """{kind: 'wired' | 'receiver' | 'ambiguous' | 'absent'} from discover() output."""
    result = {}
    for kind, (wired, receiver) in DEVICES.items():
        nodes = found.get(wired, [])
        if len(nodes) > 1:
            result[kind] = 'ambiguous'
        elif nodes:
            result[kind] = 'wired'
        else:
            result[kind] = 'receiver' if found.get(receiver) else 'absent'
    return result


def identity(fd, node):
    """(hid name, interface number, descriptor sha256) of the device behind an open fd."""
    dev = os.fstat(fd).st_rdev
    raw = Path(f'/sys/dev/char/{os.major(dev)}:{os.minor(dev)}').resolve(strict=True)
    if raw.name != Path(node).name or raw.parent.name != 'hidraw':
        raise ValueError('unexpected device node')
    hid = raw.parent.parent
    return (hid.name, (hid.parent / 'bInterfaceNumber').read_text().strip(),
            hashlib.sha256((hid / 'report_descriptor').read_bytes()).hexdigest())


class DeviceAccessDenied(PermissionError):
    """The configuration node itself could not be opened for read/write."""


class Hidraw:
    """One open, guarded hidraw node. The guard is re-checked before every request."""

    def __init__(self, node, target, timeout=1.0):
        if not re.fullmatch(r'/dev/hidraw[0-9]+', node):
            raise ValueError('explicit /dev/hidrawN required')
        self.node, self.target, self.timeout = node, target, timeout
        try:
            self.fd = os.open(node, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
        except PermissionError as exc:
            raise DeviceAccessDenied('device access denied') from exc
        try:
            self.verify()
        except BaseException:
            os.close(self.fd)
            raise

    def verify(self):
        self.target.check(*identity(self.fd, self.node))

    def exchange(self, packet):
        self.verify()
        if os.write(self.fd, packet) != len(packet):
            raise OSError('short write; no retry')
        if not select.select([self.fd], [], [], self.timeout)[0]:
            raise TimeoutError('no reply; no retry')
        return os.read(self.fd, 256)

    def receive(self):
        """The next report after an exchange (a receiver relays the mouse's answer). Sends nothing."""
        if not select.select([self.fd], [], [], self.timeout)[0]:
            raise TimeoutError('no reply; no retry')
        return os.read(self.fd, 256)

    def drain(self, wait=0.15):
        """Require a full quiet interval within one second and under 32 reports."""
        deadline = time.monotonic() + 1.0
        for n in range(32):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if not select.select([self.fd], [], [], min(wait, remaining))[0]:
                if remaining >= wait:
                    return n
                break  # A shortened wait cannot establish silence.
            if not os.read(self.fd, 256):
                raise OSError('device closed during drain')
        raise TimeoutError('report drain limit reached; no retry')

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
