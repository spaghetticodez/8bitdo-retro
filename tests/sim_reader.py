"""Test-only stand-in for the popup's reader.py: the real reader logic over retro.sim.

Never shipped: build_plugin.py does not copy it. The smoke test puts it in a throwaway package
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
keyboard = sim.SimKeyboard(name=saved['name'], slots={int(k): v for k, v in saved['slots'].items()})


class Opened:
    def __init__(self, node, target, timeout=1.0):
        self.node = node

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def exchange(self, packet):
        return keyboard.exchange(packet)

    def drain(self, wait=0.15):
        return keyboard.drain(wait)


r.discover = lambda: {'5200': ['hidraw90'], '5206': ['hidraw91']}
r.hid.Hidraw = Opened
r.BACKUPS = Path(os.environ['RETRO_SIM_BACKUPS'])
code = r.main(sys.argv[1:])
state.write_text(json.dumps({'name': keyboard.name, 'slots': keyboard.slots}))
with open(os.environ['RETRO_SIM_TX'], 'a') as log:
    for packet in keyboard.tx:
        log.write(packet.rstrip(bytes(1)).hex(' ') + '\n')
sys.exit(code)
