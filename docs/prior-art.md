# Prior art

> Lab notes, kept as recorded. "Operator" is the owner of the test devices; `~/8bitdo-retro-data/` is their local data folder. `keyboard_read.py`, `mouse_read.py` and the restore script named in older entries were the first versions of what is now `python3 -m retro`.

Metadata from the GitHub API on 2026-11-29 (`gh api repos/OWNER/REPO`, `.../languages`). Coverage is what each README or spec says, not verified here. Two checkouts are on this machine under `~/8bitdo-retro-data/upstream/`, cloned 2026-11-29 and read, not run: `8bitdo_linux` at `67d4d36` and `8BitDoRetroKeyboardFlasher` at `87c1475`. What their source says is in `docs/protocol-notes.md`.

## Named by the operator

| Repo | Licence | Last push | Language | What it covers | Use here |
|---|---|---|---|---|---|
| goncalor/8bitdo-kbd-mapper | GPL-3.0 | 2026-03-02 | Python (PyUSB) | Retro Mechanical Keyboard `5200` and Retro 108 `5209`: status, remap, profile. `protocol.txt` has the author's notes | Keyboard protocol reference and the fallback client for step 2 |
| bybrooklyn/openbitdo | GPL-3.0 (README: or later) | 2026-10-16 | Go | TUI. Retro 108 hardware-confirmed; `5200` simulated read-only; R8 mouse protocol from static analysis, never sent to hardware. `docs/spec/` and `docs/clean-room-evidence/` are the valuable part | Mouse framing to cross-check against ThatCrispyToast in step 0b. Model for evidence discipline |
| fwupd/8bitdo-firmware | none stated (script: GPL-3.0-or-later) | 2026-10-10 | Makefile (packaging), Python script | Lists and downloads firmware from the vendor server; older controller images archived | Firmware inventory in step 8 |
| aeromodes/8cryptdo | MIT | 2026-10-01 | Python | Two firmware cipher families for controllers, decrypt and re-encrypt tool | Step 8, only if these devices use one of them |
| haruki0420/8bitdo-ultimate2-suite | Apache-2.0 (repo also carries MIT) | 2026-11-29 | Rust, TypeScript (Tauri) | Ultimate 2 Bluetooth controller only. Not our devices | Reference for a Rust/Tauri app layout and its write-gating |
| web.8bitdo.com | vendor | page dated 2026-05-18 | browser | Official online tool. Controllers only on 2026-11-29 | Watch for keyboard/mouse being added; a browser tool would show the protocol over WebHID |

The attached page summary for openbitdo said BSD-3-Clause, Rust and 3 stars. The API on 2026-11-29 says GPL-3.0, Go and 30 stars. The API is what is recorded.

## Found while resolving the above

| Repo | Licence | Last push | Language | What it covers |
|---|---|---|---|---|
| paulocezarvjr/8bitdo-linux | none stated | 2026-06-17 | Python, JavaScript (WebHID) | Correction (2026-12-24, `ccc8fa9`): README labels `5201` verified, but `tools/kbd_read.py` accepts only `5200`/`5209`, `docs/protocol-findings.md` reports a wired read, and `webapp/README.md` requires a cable. Receiver descriptors, not verified receiver reads. R8 receiver `5206` descriptors only. |
| Gdsimms/omarchy-8bitdo-kbd | README: GPL-3.0-or-later | 2026-08-20 | QML, Python | Omarchy plugin: visual key mapper for `5200`/`5209`, vendors goncalor's client. No macros |
| JoelNichols/8bitdo-keymap | GPL-3.0 | 2026-04-04 | JavaScript (Electron) | GUI mapper for `5200`/`5209` on goncalor's protocol. Installs udev rules through polkit on first launch |
| ascendedent/8bitdo-Linux-Software | none stated | 2026-09-24 | Python | Controllers only. Careful write-up of what Ultimate Software V2 sends, and read-only tooling |
| steve-chamberlin/usb-hid-device-report-corpus | none stated | 2026-10-11 | text, Python | Has a HID report descriptor dump filed as "2DC8-5201 8BitDo Retro Mechanical Keyboard, 2.4G receiver" |

## Found in the third pass (2026-12-19, before step 6)

Same queries as below, sorted by update. `ThatCrispyToast/8bitdo_linux` unchanged since `67d4d36` (our checkout), no issues. READMEs read as data; nothing cloned or run.

| Repo | Licence | Last push | Language | What it covers |
|---|---|---|---|---|
| wpef/cartouche | GPL-3.0 | 2026-11-24 | Python + hidapi, Windows 11 only | Both devices. Keyboard read/remap/profile/factory reset "tried on hardware"; mouse buttons/DPI read "not tried"; mouse DPI/rate/lift writes "protocol unknown". Software engine (layers, tap/hold, per-app). Never sends `0xB2` |
| Aryaman73/8db-retro-config | GPL-3.0 | 2026-10-23 | TypeScript, CLI + WebHID web app | Keyboard (incl. N Edition), Super Buttons, profile, JSON import/export. States mappings apply only with a named profile and the heart LED on (matches our measurement) |
| timoteuszelle/retro-keys | GPL-3.0 | 2026-10-08 | Python, GTK4/libadwaita | Linux keyboard + Super Buttons configurator, macros with timing. Per upstream: jacks A, B, X, Y; receiver and Bluetooth do not accept configuration; refuses the empty name |
| tobiasbarthold/8bitdo-r8-macos-fix | MIT | 2026-12-07 | C (IOKit) | R8 `5205` and receiver `5206` stuck at 125 Hz on macOS. Per upstream: a USB string-descriptor timing heuristic in mouse and receiver firmware throttles "constrained hosts"; receiver firmware 10.14; wireless deltas capped at ±127 per report. Relevant to the unmeasured Linux polling cadence |
| frosty/8bitdo-kbd-mac, JoseStud/8bitdo-retro87-tools, yanghu/kanata-config-8bitdo, gettic/8bitdo-retro-keyboard-volume-knob | various | 2026-09 to 12 | — | macOS extra buttons; Retro 87 (other model); Kanata keymap; Windows volume knob. Not our scope |

Effect on step 6: keyboard remap is now solved by at least five independent projects. Nobody has a Linux GUI for the R8, an Omarchy surface covering both devices, or a guarded multi-key restore.

## Found in the second pass (2026-11-29, after review)

The first pass missed these. They are the closest prior art to this project.

| Repo | Licence | Last push | Language | What it covers |
|---|---|---|---|---|
| ThatCrispyToast/8bitdo_linux (`8bitdo-cfg`) | MIT | 2026-11-05 (created the same day, 0 stars) | Python, standard library only; single-file web UI | Both of the operator's devices by cable: keyboard `5200` (remap, A/B, Super Buttons, macros) and R8 `5205` (DPI, polling rate, lift-off, wheel, button functions, macros), JSON backup and restore, CLI and local web UI, hidraw. Receiver `5201` "Untested", adapter `5206` "Unsupported". `docs/PROTOCOL.md` says everything was derived from Ultimate Software V2 v1.35 and "verified against real hardware"; `docs/REVERSE_ENGINEERING.md` gives the decompile procedure. Has offline tests with fake devices |
| crackheadakira/8BitDoRetroKeyboardFlasher | GPL-3.0 | 2026-03-19 | Rust (hidapi) | Firmware flasher for the keyboard `5200`, protocol from a USB capture of the vendor app on an 85HE. `SPEC.md` documents the packets. README and spec are AI-assisted by the author's own note. No issues filed, 3 stars |
| crackheadakira/8BitDoRMKFirmware | GPL-3.0, archived | 2026-04-01 | C | Unfinished decompilation of keyboard firmware v1.3.6. Names the chip (Telink TLSR8273F512ET48). Paused after the author returned the keyboard "due to hardware failure" |

## What this means

- Configuration of both devices by cable is claimed solved by one MIT tool, `8bitdo-cfg`, which already has a web UI. It is three weeks old, single-author, and has no independent confirmation. Key remap on the keyboard is independently solved (goncalor) with two GUIs, one of them an Omarchy plugin.
- The first real question for this project is therefore not "can it be done" but "does `8bitdo-cfg`'s protocol hold on the operator's units", followed by build, adopt or contribute (decided: build a small MIT library, see the README).
- Still open everywhere: both devices through their 2.4G receivers and over Bluetooth, the N Edition specifically, key locks and volume on `5200`, a native Omarchy GUI covering the mouse, and firmware for the mouse.
- Keyboard firmware flashing from Linux has been done by one person. It has no stated recovery path and its author's keyboard later failed for an unstated reason. Its `--handshake` flag enters DFU mode rather than testing connectivity, and it checks only a 4-byte marker in the image before sending. It is a protocol reference for step 8, not a tool to run.
- Licences: `8bitdo-cfg` is MIT, so its protocol code can be reused under any licence this project picks. The flasher, goncalor, openbitdo, Gdsimms and JoelNichols are GPL-3.0; copying from them makes this project GPL-3.0-compatible. A repo with no stated licence grants no right to copy its code; its facts can still be learned from.
- A repo's install steps (udev rules that unbind kernel drivers, a `udev --install` that calls sudo, polkit prompts, `pip install`, `uv tool install` from a git URL) are read before anything is run.

## How the survey was run

`gh search repos` with the queries `8bitdo linux`, `8bitdo retro`, `8bitdo R8`, `8bitdo flasher` and `8bitdo 85HE in:name,description,readme`, plus `gh search code` for `idProduct 5205 2dc8`. Each of those returns at least one of the second-pass repos. The first pass used `8bitdo`, `8bitdo mouse`, `8bitdo keyboard` and two code searches, and found neither. Repeat the survey before step 6; the closest prior art was three weeks old when found.

## Firmware research pass, 2026-12-19

| Source | Licence | What it gave | Use here |
|---|---|---|---|
| Daniel Skowroński, "8BitDo Mechanical Numpad firmware hackability" (skowronski.tech, 2025-05-24) | blog post | Retro Numpad: Telink TLSR8271, unpopulated 10-pin debug header J22, vendor updater reads flash back and rewrites changed blocks (prefix `0x8105`, a different protocol from the keyboard's `0xB2`), server type lookup | Read for facts; recovery lead for the TLSR827x family |
| pvvx/TLSRPGM | no SPDX licence detected | Telink single-wire (SWS) programmer: read/write flash, chip info; tested on 825x/826x, claims all TLSR82xx | Candidate keyboard backup/recovery tool; not run, nothing bought |
| fwupd/8bitdo-firmware (`9163532`) | script GPL-3.0-or-later | Server endpoint and `Type` enumeration | Read for facts; our own enumeration script written from the protocol, nothing copied |
| 8BitDo Ultimate Software V2 for Windows 1.40, files `dfu4.exe` and `RTKHIDKit.dll` | vendor binaries, no licence found | Keyboard version read versus bootloader update; mouse file split into a 16-byte CFU offer and a payload | Read as data, 2026-12-25. Not executed. Facts in `docs/protocol-notes.md` and `docs/devices.md` |
