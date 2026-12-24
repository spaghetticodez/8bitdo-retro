# Devices

> Lab notes, kept as recorded. "Operator" is the owner of the test devices; `~/8bitdo-retro-data/` is their local data folder. `keyboard_read.py`, `mouse_read.py` and the restore script named in older entries were the first versions of what is now `python3 -m retro`.

Measured 2026-12-19 with `lsusb -d 2dc8:`, unprivileged `lsusb -v -d 2dc8:` (partial), `hyprctl -j devices` and `od -An -tx1 -N12` on sysfs HID report descriptors. Hyprland listed both devices. Node numbers are session-specific.

| USB device | ID | bcdDevice (not confirmed firmware) | hidraw numbers in interface order |
|---|---|---|---|
| Retro Keyboard, cable | `2dc8:5200` | 1.00 | 0 mouse, 1 keyboard, 2 page `0x8C` |
| Retro R8 Mouse Adapter, 2.4G | `2dc8:5206` | 4.26 | 4 mouse, 5 keyboard, 6 page `0xFF00`, 7 page `0xFF0B` |

Wired R8, 2026-12-19 (`lsusb -d 2dc8:5205`, partial `lsusb -vd 2dc8:5205`, `od` on sysfs report descriptors): `2dc8:5205`, bcdDevice 4.26, hidraw3 mouse, 4 keyboard, 5 config (`0xFF00`), 6 firmware (`0xFF0B`). The receiver was absent. Its former config node became the firmware node: always re-identify after replug. Raw inventory: `~/8bitdo-retro-data/r8-2026-12-19-qmv0k2/`. Wired version query: 10.14, N Edition (see `docs/protocol-notes.md`).

Operator confirmed normal use of both devices on 2026-12-19, except some extra keyboard buttons. No raw input saved. Initial keyboard reads found no profile name, remaps or macros. After configuration, the built-in red keys emitted F14 (A) and F13 (B) over USB with the heart LED on; with it off only the Shift control taps registered (2026-12-19, commands in `docs/protocol-notes.md`). Raw inventory: `~/8bitdo-retro-data/inventory-2026-12-19-ZJQVJP/`.

Upstream sources were opened on 2026-11-29. "Per upstream" names the repo; see `docs/prior-art.md`. An upstream's "verified on hardware" is that author's claim about their unit and firmware, not a measurement here.

USB vendor id for 8BitDo: `2dc8`.

## Retro Mechanical Keyboard (model 85HE)

Measured 2026-12-19 (`python3 -B probe.py watch`, scratch helper; `docs/protocol-notes.md`): on rear jack A, external A is K1 (`74` hex), external B is K2 (`75` hex). Verified F17/F18 press and release via the wired keyboard itself. No separate USB connection needed for this pair. Other jacks not measured.

Identity: two upstream READMEs (crackheadakira's flasher and firmware repos) name their device "8BitDo Retro Mechanical Keyboard 85HE" and give it `2dc8:5200`. Retail search-result titles say the same (listings not opened). ThatCrispyToast calls the same id "Retro 87 keyboard". The operator's edition is not stated yet. The Retro 87 (Xbox) and the Retro 108 (`5209`) are different products.

| Claim | Source |
|---|---|
| Cable: `2dc8:5200` | goncalor udev rule; openbitdo `pid_matrix.csv` (`PID_JP`); ThatCrispyToast; crackheadakira |
| 2.4G receiver: `2dc8:5201` | paulocezarvjr README; openbitdo (`PID_JPUSB`); ThatCrispyToast (lists it "Untested") |
| Three USB HID interfaces: 0 mouse reports (for keys remapped to mouse actions), 1 keyboard, 2 configuration with usage page `0x8C` | ThatCrispyToast `PROTOCOL.md`; goncalor `protocol.txt` |
| Interface 2 reports: out `0x52` config request, in `0x54` config reply, 32 bytes. Out `0xB2` / in `0xB1` are the firmware channel ("bootloader jump, used by the DFU tool"; the flasher sends its handshake, data, commit and reboot on `0xB2`) | ThatCrispyToast `PROTOCOL.md`; crackheadakira `SPEC.md` |
| Configuration works over the cable with the power switch set to off | goncalor README |
| One profile is stored on the keyboard. Mappings apply only while the profile (heart) LED is on. A profile must exist for the button to work | goncalor README |
| Key remap, profile create/rename/delete, status read work | goncalor README (author's own keyboard) |
| Remap including the A/B keys and Super Buttons (`k1`..), combos, media and mouse targets, macros, JSON dump and apply, through hidraw with no driver unbind | ThatCrispyToast README and `PROTOCOL.md` ("verified against real hardware") |
| goncalor's udev rule unbinds `usbhid` from interface 2 so libusb can claim it | goncalor udev rule |
| Macros, key locks and volume on the same protocol are hardware-confirmed for the Retro 108 (`5209`) only; `5200` is simulated, read-only | openbitdo `parity_matrix.md` |
| The firmware version is not readable on the config interface; the vendor app runs a separate DFU tool for it, and USB `bcdDevice` is what a client can show | ThatCrispyToast `PROTOCOL.md` |
| Vendor firmware listed as v1.72 (also for the S and C64 editions). Retro 108 is v1.13 | support.8bitdo.com, raw page fetched 2026-11-29 |
| The firmware channel's device-info reply carried the version string `1.3.6r` on upstream's unit. How that relates to v1.72 is unknown | crackheadakira `SPEC.md` and firmware repo |
| Microcontroller: Telink TLSR8273F512ET48 | crackheadakira/8BitDoRMKFirmware README |
| Dual Super Buttons and the Retro 18 Numpad are separate USB devices | Gdsimms README |

**Consequence for the "only send what is understood" rule:** report `0xB2` on the keyboard's interface 2 is never sent outside the firmware step. That includes the flasher's `--handshake` mode, which its README calls a connectivity test. Its source sends four packets, the third named "enter DFU mode" and the fourth answered, per its spec, once the device "has erased flash", and then exits without leaving that state (`docs/protocol-notes.md`).

## Retro R8 Mouse (N Edition)

| Claim | Source |
|---|---|
| Cable: `2dc8:5205`. 2.4G receiver/adapter: `2dc8:5206` | openbitdo `pid_matrix.csv`; paulocezarvjr README; ThatCrispyToast |
| Four USB HID interfaces by cable: 0 mouse, 1 keyboard (for key functions on buttons), 2 configuration with usage page `0xFF00` (64-byte in/out, no report id), 3 `0xFF0B` Realtek HID DFU (firmware update) | ThatCrispyToast `PROTOCOL.md`. paulocezarvjr's descriptor dump of the receiver shows the same two vendor pages |
| Configuration request framing `01, group, command, op (1 read, 4 write), data` | openbitdo dossier `5205/mouse.toml` (static analysis, never sent to hardware). ThatCrispyToast gives the version query as `01 04 04 01`, which fits that framing |
| DPI slots, polling rate, lift-off, wheel, 250+ button functions, macros, JSON dump and apply work by cable. Stated firmware: 10.14. Through the `5206` adapter: "Unsupported" | ThatCrispyToast README and `PROTOCOL.md` ("verified against real hardware") |
| A read request returns the edition: 0 Xbox, 1 N, 3 C64, 7 Forest, 8 GoW | ThatCrispyToast `PROTOCOL.md` and `r8mouse.py` |
| Vendor firmware listed as v10.14, updater is Ultimate Software V2 (Windows) | support.8bitdo.com, 2026-11-29. The page does not split N Edition from other editions |
| Firmware update uses Realtek's HID DFU kit (`RTKHIDKit.dll` in the vendor app), so the mouse is likely Realtek-based | ThatCrispyToast `REVERSE_ENGINEERING.md`. Chip not named |

Two independent readings of the vendor app (openbitdo, ThatCrispyToast) agree on the framing where they overlap, and one of them says it ran on a mouse. That makes the mouse protocol a strong hypothesis, still not a measurement. Whether the N Edition differs from the unit ThatCrispyToast used is unknown.

## Firmware

| Claim | Source |
|---|---|
| Firmware lists and images come from `http://dl.8bitdo.com:8080` (`POST /firmware/select` with a numeric `Type` header). Plain HTTP | fwupd/8bitdo-firmware `8bitdo-firmware.py` |
| Controller images have a 28-byte plaintext header and one of two cipher families, "GD32" and "Yichip" | aeromodes/8cryptdo README |
| The keyboard's `.dat` images are unencrypted Telink OTA binaries: `KNLT` marker at offset 8, size at offset 24, CRC32 (no final XOR) in the last 4 bytes. If so, the 8cryptdo ciphers do not apply to the keyboard | crackheadakira flasher README |
| The keyboard is flashed over interface 2, report `0xB2`: 4-packet handshake, 16-byte chunks with a checksum trailer, no per-chunk ACK, one commit packet, reboot. Protocol taken from a USB capture of the vendor app on an 85HE. "Flash tool working end-to-end" | crackheadakira flasher README and `SPEC.md`. README says it is AI-assisted and that the source is the truth |
| The only integrity check named for a keyboard image is a CRC32. Nothing upstream mentions a signature | crackheadakira flasher README |
| The flasher's author later paused the firmware project after returning the keyboard "due to hardware failure". Cause not stated | crackheadakira/8BitDoRMKFirmware README |
| No recovery procedure for a failed keyboard flash is described upstream | flasher README and `SPEC.md` searched for recover/brick/bootloader on 2026-11-29 |
| The mouse updates through Realtek HID DFU on its interface 3. No Linux tool for it is known | ThatCrispyToast `REVERSE_ENGINEERING.md` |
| The browser tool at web.8bitdo.com lists controllers only | page opened 2026-11-29 |

## Firmware backup

The operator wants a backup of each device's firmware before anything is updated (2026-11-29). What is known:

| Route | State |
|---|---|
| Read the firmware out of the keyboard over USB | No read-out command is known. The flasher's protocol has info, capabilities, enter DFU, ready, data, commit, reboot and a debug log; none returns flash contents. Not attempted by anyone upstream |
| Read the firmware out of the mouse over USB | Unknown. Nothing is known here about the Realtek HID DFU packets |
| Download the same version from the vendor server | The fwupd script lists all versions offered for a device type and fetches a chosen one (`-l num`, `-f num version`). Whether the server offers the versions these units ship with is not checked. This is a copy of the vendor's image, not of the unit: it holds no pairing data, calibration or settings |
| Read the chip directly | Would need opening the device and a hardware programmer. Not researched. The same access would be the recovery path the firmware rule asks for |
| Back up settings (profile, remaps, macros, DPI, rates) | Planned in steps 2 to 4 through the read requests in `docs/protocol-notes.md`. This is a settings backup, not firmware |

Order that keeps a way back: record the running version on arrival, fetch that exact version twice and compare hashes, and only then let anything update the device. If the server does not offer the shipped version, the device is not updated until another copy or a read-out route exists.

## Keyboard receiver inventory (2026-12-24)

`lsusb -d 2dc8:` identified `2dc8:5201` (USB revision 1.03 in sysfs). Reading `bInterfaceNumber` and `report_descriptor` under `/sys/class/hidraw/hidraw*/device` and its parent showed 00 mouse (81 bytes), 01 usage page `0x8c` (82 bytes), 02 keyboard (245 bytes). `cmp` confirmed receiver 01 and wired keyboard 02 have identical report descriptors. This does not establish that the receiver forwards wired commands.

With cable and receiver both attached, `/usr/bin/python3 -EsB reader.py scan` at `5b51299` reported keyboard `wired`. `retro.hid.discover()` found the receiver via interface 02, which is **keyboard input**, not the vendor interface. No HID reports were sent or input recorded.

After unplugging the keyboard cable and switching to 2.4 GHz, `lsusb -d 2dc8:` showed `5201` and the wired mouse `5205`, no `5200`. The same scan returned keyboard `receiver`, mouse `wired`. All three receiver report descriptors matched the earlier sysfs bytes. This detects a USB receiver, not radio link status or working button mappings.

Wireless button check (2026-12-24, `/usr/bin/python3 -B check_buttons.py`, private read-only helper): cable absent, heart LED on per operator, receiver `5201` interface 02 verified by descriptor. In separate prompts, built-in A → F14, built-in B → F13, external A → F17 and external B → F18 each produced two presses and two releases. Only F13–F24 transitions were counted. On the OFF → 2.4 GHz retest that day, the operator reported the heart LED on. Repeating the same command with the cable absent gave identical counts for all four buttons. This verifies wireless output after the switch cycle, not configuration through the receiver.

## Not measured

- IDs and HID descriptors for both Bluetooth modes.
- Detailed tests of keys, knob, media keys, mouse buttons, DPI button and battery reporting.
- Keyboard firmware version (USB revision alone is insufficient).
- The mouse's microcontroller. The keyboard's is per upstream only.
- The `Type` numbers of these two devices on the firmware server.
- Whether the keyboard can be configured through its receiver or over Bluetooth.
- Whether a Telink debug or bootloader path could recover the keyboard after a bad flash. Lead not read yet: the Retro Numpad write-up linked from the flasher README.
- Wireless DPI and Bluetooth behaviour; whether and how the 2.4 GHz rate can be set (measured: the cable setting governs the wired link only; receiver stays at 500 Hz at 1000 and 2000 Hz, `docs/protocol-notes.md`). F15/F16 verified both wired and via the 2.4 GHz receiver (`docs/protocol-notes.md`).
