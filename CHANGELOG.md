# Changelog

Notable changes to the plugin and the `retro` library, newest first. Versions are the `manifest.json` version. Measurements behind a change are in [`docs/protocol-notes.md`](docs/protocol-notes.md).

## 0.7.0 — 2026-12-24

### Added

- R8 mouse over its 2.4 GHz receiver (`2dc8:5206`): the popup reads version, DPI, wireless poll rate, lift-off and side buttons ("Read 2.4G"). The helper reports whether a mouse is linked and whether it answered.
- Wireless poll rate can be changed from the popup through the receiver: 250, 500, 1000, 2000 or 4000 Hz, with the same backup, packet preview, confirmation and read-back as by cable.
- `CHANGELOG.md`.

### Changed

- The mouse receiver is opened for reads and for a wireless rate change. DPI stage and side buttons remain cable-only, and the keyboard receiver is still never opened.
- README: receiver rows of the support table, and the wireless rate finding (the mouse keeps a separate rate for 2.4 GHz; the cable rate does not affect it).

### Not included

- DPI and button writes over 2.4 GHz, keyboard configuration over 2.4 GHz, Bluetooth, firmware.

## 0.6.0 — 2026-12-24

### Added

- R8 mouse writes from the popup, by cable: DPI stage (six stages), poll rate (six rates) and right side buttons (F13–F24), each with a backup file and the packet shown before it is sent.

### Fixed

- A write that is not acknowledged, or cannot be read back, is reported as "Not confirmed" or "Unverified" instead of as written; the backup path stays on screen.
- No usable helper answer shows "Result unknown" instead of "Not written".
- Backup paths with spaces or non-ASCII characters are shown.
- Mouse plans are validated per device and per changed field; a blocked change says why.
- The mouse confirmation no longer promises an undo.

## 0.5.0 — 2026-12-24

### Added

- When a device node cannot be opened, the popup says so per device and offers setup help on request. Nothing is installed or changed by the plugin.

## 0.4.0 — 2026-12-19

First public release; the repository root is the Omarchy plugin.

### Added

- Bar widget and popup: read the wired keyboard (`2dc8:5200`) and wired R8 mouse (`2dc8:5205`).
- Keyboard Apply for the built-in A/B buttons and Super Buttons on port A (F13–F24), with backup, packet preview, confirmation, read-back and Undo last Apply.
- `python3 -m retro` command line: `scan`, `show`, `backup`, `restore`.

### Fixed (2026-12-20, same version)

- Report draining is bounded, and keyboard backups are validated before a restore.
