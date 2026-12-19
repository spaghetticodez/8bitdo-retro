"""Opt-in offscreen smoke: operator's wired keyboard + saved R8 snapshot."""
import json
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

package = Path(sys.argv[1]).resolve(strict=True)
backup = Path(sys.argv[2]).resolve(strict=True)
sys.path.insert(0, str(package))
reader = importlib.import_module('reader')

replies = {}
for query in reader.MOUSE:
    report = (backup / f'check-{query}.bin').read_bytes()
    reader.mouse.check_reply(query, report)
    replies[query] = report[4:]
replay = {'keyboard': 'wired', 'mouse': 'wired', 'data': reader.parse_mouse(replies)}
work = Path(tempfile.mkdtemp(dir=os.environ['TMPDIR'], prefix='retro-smoke-'))
print(work, flush=True)
config = work / 'config'
config.mkdir()
for part in Path('/usr/share/omarchy/shell').iterdir():
    if part.is_dir():
        (config / part.name).symlink_to(part)
shutil.copyfile(Path(__file__).with_name('popup-smoke.qml'), config / 'shell.qml')
env = dict(PATH='/usr/bin', LANG='C.UTF-8', HOME=str(work), XDG_RUNTIME_DIR=str(work),
           TMPDIR=str(work), OMARCHY_PATH='/usr/share/omarchy', QT_QPA_PLATFORM='offscreen',
           QT_QPA_PLATFORMTHEME='', QT_STYLE_OVERRIDE='Fusion', QT_QUICK_BACKEND='software',
           RETRO_REPLAY=json.dumps(replay), RETRO_OUTPUT=str(work), RETRO_DECK=(package / 'Deck.qml').as_uri())
run = subprocess.run(['timeout', '11', 'qs', '-p', str(config), '--no-color'], env=env,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
print(run.stdout[:3000])
if run.returncode or 'RETRO_PASS' not in run.stdout or any('Deck.qml' in l and ('WARN' in l or 'ERROR' in l) for l in run.stdout.splitlines()):
    raise SystemExit(1)
