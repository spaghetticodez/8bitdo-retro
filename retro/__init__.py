"""8BitDo Retro keyboard (2dc8:5200) and R8 mouse (2dc8:5205) over hidraw, wired only.

Every packet that can leave this package is built by an allowlisted constructor in
`keyboard` or `mouse`. There is no path to report 0xB2 (keyboard firmware) or to the
profile-name write (an empty name is the factory reset). The only mouse writes are the
measured ones: a reported poll rate, a reported DPI stage, and either right side button
to F13–F24 (see `mouse`). The mouse factory reset cannot be built.
"""
import os
from pathlib import Path


def backup_root():
    """Where backups go: $RETRO_BACKUP_DIR, else $XDG_STATE_HOME/8bitdo-retro/backups,
    else ~/.local/state/8bitdo-retro/backups. Created private (0700) when missing."""
    explicit = os.environ.get('RETRO_BACKUP_DIR')
    if explicit:
        root = Path(explicit).expanduser()
    else:
        state = os.environ.get('XDG_STATE_HOME')
        base = Path(state) if state and Path(state).is_absolute() else Path.home() / '.local' / 'state'
        root = base / '8bitdo-retro' / 'backups'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root
