"""Offscreen Apply smoke test: real Deck.qml + real reader logic over the simulator. No hardware.

usage: /usr/bin/python3 -B tests/apply-smoke.py
Builds a package, swaps in tests/sim_reader.py as reader.py, walks the popup through
read denial → recovery for each device → plan → draft change drops plan → plan → write → stale refusal → undo → second undo refused, then checks the
simulated keyboard's final state, the packets on the simulated wire and the backup.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parent.parent
pkg = Path(subprocess.run([sys.executable, '-B', str(repo / 'tests' / 'build_package.py')], check=True,
                          capture_output=True, text=True).stdout.strip())
work = Path(tempfile.mkdtemp(dir=os.environ.get('TMPDIR'), prefix='retro-apply-'))
test_pkg = work / 'pkg'
shutil.copytree(pkg, test_pkg)
(test_pkg / 'reader.py').rename(test_pkg / 'reader_real.py')
shutil.copyfile(repo / 'tests' / 'sim_reader.py', test_pkg / 'reader.py')
for f in ('sim.py', 'fixtures.py'):
    shutil.copyfile(repo / 'retro' / f, test_pkg / 'retro' / f)

state, tx, backups = work / 'state.json', work / 'tx.log', work / 'backups'
state.write_text(json.dumps({'name': 'Omarchy', 'slots': {0x6C: 0x68, 0x6D: 0x69, 0x74: 0x6C, 0x75: 0x6D}}))
tx.write_text('')
config = work / 'config'
config.mkdir()
for part in Path('/usr/share/omarchy/shell').iterdir():
    if part.is_dir():
        (config / part.name).symlink_to(part)
shutil.copyfile(repo / 'tests' / 'apply-smoke.qml', config / 'shell.qml')
env = dict(PATH='/usr/bin', LANG='C.UTF-8', HOME=str(work), XDG_RUNTIME_DIR=str(work), TMPDIR=str(work),
           OMARCHY_PATH='/usr/share/omarchy', QT_QPA_PLATFORM='offscreen', QT_QPA_PLATFORMTHEME='',
           QT_STYLE_OVERRIDE='Fusion', QT_QUICK_BACKEND='software', RETRO_OUTPUT=str(work),
           RETRO_DECK=(test_pkg / 'Deck.qml').as_uri(), RETRO_SIM_STATE=str(state),
           RETRO_SIM_TX=str(tx), RETRO_SIM_BACKUPS=str(backups))
run = subprocess.run(['timeout', '40', 'qs', '-p', str(config), '--no-color'], env=env,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
print(work)
print('\n'.join(l for l in run.stdout.splitlines() if 'STEP' in l or 'RETRO' in l or 'SAVED' in l
                or ('Deck.qml' in l and ('WARN' in l or 'ERROR' in l))))

final = json.loads(state.read_text())['slots']
writes = [l for l in tx.read_text().splitlines() if l.startswith('52 fa')]
others = [l for l in tx.read_text().splitlines() if not l.startswith(('52 fa', '52 8'))]
checks = {
    'qml pass': run.returncode == 0 and 'RETRO_PASS' in run.stdout and 'RETRO_FAIL' not in run.stdout,
    'mouse read once after denial': (work / 'mouse.log').read_text().splitlines() == [
        '00 01 04 04 01', '00 01 06 25 01', '00 01 06 12 01', '00 01 06 0d 01',
        '00 01 06 26 01', '00 01 06 14 01 09 05 02'],
    'no Deck warnings': not any('Deck.qml' in l and ('WARN' in l or 'ERROR' in l) for l in run.stdout.splitlines()),
    'final state equals the start': final == {'108': 104, '109': 105, '116': 108, '117': 109},
    'apply then undo on the wire': writes == ['52 fa 03 0c 00 aa 09 71 6d 07 00 6a',
                                              '52 fa 03 0c 00 aa 09 71 6d 07 00 69'],
    'only 52 8x reads otherwise': others == [],
    'one apply and one undo backup': sorted(p.name.split('-')[1] for p in backups.iterdir()) == ['apply', 'undo']
    if backups.exists() else False,
}
for name, ok in checks.items():
    print(('ok  ' if ok else 'FAIL'), name)
sys.exit(0 if all(checks.values()) else 1)
