"""Test-only stand-in for the popup's reader.py: the real reader logic over retro.sim.

Never loaded by the installed plugin. The smoke test puts it in a throwaway package
copy as reader.py, next to the real one renamed reader_real.py. The simulated keyboard's
slots persist in RETRO_SIM_STATE between helper calls; every packet is appended to RETRO_SIM_TX.
"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader_real as r  # noqa: E402
from retro import sim  # noqa: E402

state = Path(os.environ['RETRO_SIM_STATE'])
saved = json.loads(state.read_text())
mouse = sim.SimMouse()
keyboard = sim.SimKeyboard(name=saved['name'], slots={int(k): v for k, v in saved['slots'].items()})


class Opened:
    def __init__(self, node, target, timeout=1.0):
        self.node = node
        self.device = keyboard if target is r.hid.KEYBOARD else mouse
        denied = state.with_name('denied-' + Path(node).name)
        if not denied.exists():
            denied.touch()
            raise r.hid.DeviceAccessDenied()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def exchange(self, packet):
        return self.device.exchange(packet)

    def drain(self, wait=0.15):
        return self.device.drain(wait)


r.discover = lambda: {'5200': ['hidraw90'], '5205': ['hidraw91']}
r.hid.Hidraw = Opened
r.BACKUPS = Path(os.environ['RETRO_SIM_BACKUPS'])
code = r.main(sys.argv[1:])
state.write_text(json.dumps({'name': keyboard.name, 'slots': keyboard.slots}))
with open(os.environ['RETRO_SIM_TX'], 'a') as log:
    for packet in keyboard.tx:
        log.write(packet.rstrip(bytes(1)).hex(' ') + '\n')
with state.with_name('mouse.log').open('a') as log:
    for packet in mouse.tx:
        log.write(packet.rstrip(bytes(1)).hex(' ') + '\n')
sys.exit(code)
