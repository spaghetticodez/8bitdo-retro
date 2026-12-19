"""Test helper: copy only the plugin's runtime files into build/ (no tests, docs or CLI). Never installs."""
import json
from pathlib import Path
import shutil
import tempfile

repo = Path(__file__).resolve().parent.parent
src = repo
name = json.loads((src / 'manifest.json').read_text())['id']
if name != 'spaghetticodez.8bitdo-retro':
    raise ValueError('unexpected id')
build = repo / 'build'
build.mkdir(exist_ok=True)
out = Path(tempfile.mkdtemp(dir=build)) / name
(out / 'i18n').mkdir(parents=True)
for file in ('manifest.json', 'RetroWidget.qml', 'Deck.qml', 'reader.py', 'i18n/en.json'):
    shutil.copyfile(src / file, out / file)
# Library: only the modules the popup imports, no tests or skills.
(out / 'retro').mkdir()
for file in ('__init__.py', 'hid.py', 'keyboard.py', 'mouse.py'):
    shutil.copyfile(repo / 'retro' / file, out / 'retro' / file)
print(out)
