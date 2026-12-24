# 8bitdo-retro

Unofficial Linux tools for two 8BitDo devices, the **Retro Mechanical Keyboard** and the **Retro R8 Mouse**:

- a small Python library and CLI (standard library only, no dependencies) to read settings, and to back up and restore the keyboard's button assignments;
- an [Omarchy](https://omarchy.org) bar popup that reads both devices, remaps the keyboard's extra buttons (with backup, confirmation and undo) and sets the mouse's DPI stage, polling rate and right side buttons (with backup and confirmation; no undo).

8BitDo publishes no Linux software and no protocol documentation. Everything here was checked on real hardware, one command at a time; what has not been checked is listed as such.

> **Not affiliated with 8BitDo.** Writing to a device can leave it misconfigured. This project never sends firmware commands, but use it at your own risk. See [Safety](#safety).

## What works

Tested on one unit of each device, connected **by USB cable**, on Arch-based Linux (Omarchy).

| Device | USB ID | Read | Write | Notes |
|---|---|---|---|---|
| Retro Mechanical Keyboard (85HE layout), cable | `2dc8:5200` | ✅ profile name, volume, flags, remaps, macro list | ✅ key remaps; backup and restore | Remaps only stick while a named profile is active (heart LED on) |
| Retro R8 Mouse (N Edition, firmware 10.14), cable | `2dc8:5205` | ✅ version, DPI, polling rate, lift-off, buttons | ✅ popup only: DPI stage, polling rate, right side buttons F13–F24 | A backup file is saved first; there is no mouse restore or undo |
| Keyboard 2.4 GHz receiver | `2dc8:5201` | ❌ | ❌ | Typing and remaps made by cable work wirelessly; configuration needs the cable (the vendor app does the same) |
| R8 2.4 GHz receiver | `2dc8:5206` | ✅ popup: version, DPI, wireless polling rate, lift-off, side buttons | ✅ popup: wireless polling rate (250–4000 Hz) only | Works as a normal mouse; button remaps made by cable carry over. The mouse must be awake to answer |
| Bluetooth (either device) | | ❌ not tested | ❌ | |
| Firmware updates | | ❌ | ❌ | Out of scope until a recovery path for a failed flash is known |

Some measured facts that may help other projects (details in [`docs/`](docs/)):

- The R8 delivers exactly its configured polling rate by cable (1000 Hz → 1000 reports/s, 2000 Hz → 2000/s). Through the 2.4 GHz receiver it delivered **500/s whatever the cable setting was**: the mouse keeps a separate wireless rate (500 Hz as found, five choices up to 4000 Hz, settable through the receiver; 1000 Hz then delivered 1000/s), and the rate set by cable governs the wired link only.
- On the keyboard, mapping a key to itself removes its remap. That is how `restore` undoes a mapping, rather than with a factory reset.

## Requirements

- Linux with `hidraw` and Python 3 (tested with 3.14). The helper uses only the standard library.
- Read/write access to the device's configuration interface as your normal user. **Rescan** detects devices without opening them. **Read USB** checks actual access and reads settings. If it works, no further setup is needed.
- **USB access denied?** Open **How to enable access** in the popup or see the [USB access guide](docs/usb-access.md). On Omarchy the optional `steam-devices` package supplies udev rules for 8BitDo and other hardware. The plugin never installs packages, changes permissions or runs as root.

## CLI

Run from the repository folder. Wired devices only. Every packet is printed (to stderr) before it is sent, and nothing is retried.

```sh
python3 -m retro scan                       # what is connected; opens nothing
python3 -m retro show [keyboard|mouse]      # read-only settings
python3 -m retro backup                     # read-only keyboard backup
python3 -m retro restore BACKUP_DIR         # dry run: the plan and its exact packets
python3 -m retro restore BACKUP_DIR --send  # send it; asks for "yes" (or --yes when not on a terminal)
```

Options: `--json` for machine-readable output, `--quiet` to hide packets, `--node /dev/hidrawN` to pick a device node.

`restore` makes the keyboard's remaps match the backup: it removes remaps the backup does not have, rewrites the ones that differ, then reads everything back and compares. It refuses if the profile name, volume or flags differ, or if macros are present, because it cannot restore those.

Backups are private folders (mode 0700) under `$RETRO_BACKUP_DIR` if set, otherwise `$XDG_STATE_HOME/8bitdo-retro/backups` (by default `~/.local/state/8bitdo-retro/backups`).

## Omarchy bar popup

Shows both devices, reads their settings over USB, and lets you assign F13–F24 to four keyboard buttons: the built-in red **A** and **B**, and the two external Super Buttons on rear jack A. For the mouse it offers the six DPI stages and six polling rates the mouse reports, and F13–F24 for the two right side buttons.

**Apply** shows the exact packets and asks for confirmation; it then backs up the current values, writes, and reads back. For the keyboard, **Undo last Apply** restores that backup through the same confirmation.

The mouse has no undo and no restore command. Its backup is a file (`popup-mouse-*/before.json`) that records the previous values; to go back, select those values in the popup and apply them. For that reason the popup only moves a side button from one F-key to another: a side button that is not on F13–F24 is left alone, because its current function could not be put back. The same holds for a DPI value outside the six stages.

If a write is acknowledged but cannot be read back, or the read-back differs, the popup says so, shows only values the device actually returned, and keeps the backup location on screen.

Install (clones this repository into `~/.config/omarchy/plugins/`; nothing system-wide):

```sh
omarchy plugin add https://github.com/spaghetticodez/8bitdo-retro --enable
```

Update with `omarchy plugin update spaghetticodez.8bitdo-retro`. If the popup still looks unchanged afterwards, run `omarchy restart shell`. Remove with `omarchy plugin remove spaghetticodez.8bitdo-retro`; backups in `~/.local/state/8bitdo-retro/` are kept and can be deleted by hand.

The popup runs `reader.py` with the system Python (`/usr/bin/python3`) and needs the same device access as the CLI (see [Requirements](#requirements)). It makes no network connections.

## Safety

What the code guarantees, and why:

- **No firmware path.** The keyboard's firmware output report (`0xB2`, which enters update mode) cannot be built by this library. Firmware updates are out of scope until a recovery path for a failed flash is known.
- **No profile-name write.** On the keyboard, **an empty profile name is the factory reset**; other tools send it when asked to save an empty name. This library cannot send a profile-name write at all.
- **Allowlisted packets only.** Every packet comes from a small set of constructors for commands checked on hardware. Unknown commands are never probed: on the mouse, a read and a write differ by a single byte.
- **Three mouse writes, nothing else.** The mouse module can build a reported polling rate, a reported DPI stage, and a right side button on F13–F24. It cannot build a factory reset, a custom DPI value, or any other mouse setting. The CLI does not write to the mouse.
- **Back up, show, write, read back.** Every write is preceded by a backup and a printed plan, and followed by a read-back comparison. A write the device acknowledges but does not read back counts as a failure. Nothing is retried automatically.
- **Wired, one device.** The tools refuse unless exactly one cable-connected device with the expected interface and report descriptor is present.

If you capture USB traffic to extend this: a keyboard capture records everything typed while it runs. Never type a password during one, and keep captures out of the repository.

## Development

```sh
python3 -B -m unittest discover -s tests     # no hardware needed; simulators model only measured behaviour
python3 -B tests/apply-smoke.py              # popup Apply/Undo, offscreen against the simulator (needs Omarchy's shell)
```

| Path | |
|---|---|
| `retro/` | library and CLI: `hid` (discovery, device checks, transport), `keyboard`, `mouse`, `sim` (simulators), `fixtures` (measured replies) |
| `manifest.json`, `RetroWidget.qml`, `Deck.qml`, `i18n/`, `reader.py` | the Omarchy plugin (the repository root is the plugin folder); `reader.py` is its helper and uses `retro/` |
| `tests/` | unit tests, offscreen popup smoke tests, `build_package.py` (copies only the plugin's runtime files, for the smoke tests) |
| `docs/protocol-notes.md` | wire-level measurements, hazards, and how each was tested |
| `docs/devices.md` | USB IDs, interfaces, descriptors; what is and is not measured |
| `docs/apply.md` | design and threat review of the popup's Apply and Undo |
| `docs/prior-art.md` | other projects for these devices, and their licences |

## Changelog

See [`CHANGELOG.md`](CHANGELOG.md).

## Credits

[ThatCrispyToast/8bitdo_linux](https://github.com/ThatCrispyToast/8bitdo_linux) (MIT) was the protocol reference; its commands were re-checked on hardware here, and no code was copied from it. The other projects in [`docs/prior-art.md`](docs/prior-art.md) were read for facts only.

## License

MIT, see [`LICENSE`](LICENSE). 8BitDo is a trademark of its owner; this project is not affiliated with or endorsed by 8BitDo.
