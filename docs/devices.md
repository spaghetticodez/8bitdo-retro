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

## Firmware research, 2026-12-19 (read-only; nothing sent to either device)

**Vendor server inventory.** `POST http://dl.8bitdo.com:8080/firmware/select` with header `Type: N`, one request every 0.3 s from 1 until five consecutive empty replies (stopped at 119; 98 types with firmware). Raw replies kept locally. The types for these devices:

| Type | Server name | Versions offered (date) |
|---|---|---|
| 61 | Retro Keyboard | 1.77 (2024-05-14), 1.72 (2024-02-02), 1.46 "factory" (2023-09-21) |
| 62 | Retro Keyboard Receiver | 1.04, 1.03, 1.00 "factory" |
| 84 | Retro Mouse | 11.03 (2026-01-07, "optimized scroll wheel performance"), 10.14 (2025-06-16) |
| 85 | Retro Mouse Adapter | 10.14 (2025-06-16) |

Also listed: 73 Retro Numpad, 80/81 Retro 87 Keyboard X (+ adapter), 82/83 Retro Keyboard 108 (+ adapter), 88 Retro Keyboard UK. Which type the vendor app uses for this `5200` unit was not observed; "Retro Keyboard" is the match by name and by image contents below.

**Images, fetched twice.** All nine images of types 61, 62, 84 and 85 were downloaded in two passes; both passes byte-identical for every file, and every size equals the server's `fileSize`. The server's `md5` field matches none of them, not even with header or trailer bytes trimmed or over the file name; what it covers is unknown, so it is not used as a check. Both passes came over the same plain-HTTP path, so identical bytes show a stable download, not authenticity.

| Type | Name | Version | Bytes | sha256 |
|---|---|---|---|---|
| 61 | Retro Keyboard | 1.77 | 113092 | `6aeff447fd93a68631d78530072e6719c21c9876c49b7b85c7ef8201b65aa185` |
| 61 | Retro Keyboard | 1.72 | 112900 | `96b78badd8675661fc30b48fb5a58cad3fc3e9cbb74faa96d7db0e87299b5f32` |
| 61 | Retro Keyboard | 1.46 | 113236 | `337da4e78dbc3b1d7d4eb6205e1f11302e0cd276100c5286f237491f6c987c4f` |
| 62 | Retro Keyboard Receiver | 1.04 | 28132 | `e134c48d16e627b9205147a1b8ba8822496c38a5c8f56f485cee42aa4ea5361d` |
| 62 | Retro Keyboard Receiver | 1.03 | 27908 | `ce5c3aa8af6c69c040cfe0c30d428d2f1bf985eec4b720ec11614ec4f655be84` |
| 62 | Retro Keyboard Receiver | 1.00 | 27524 | `9750915d7de24144cf5686e631f2e6046b36ebc096623c7b05a0efb5ef79ec37` |
| 84 | Retro Mouse | 11.03 | 254749 | `291487553daca8a160a6bbd17be2acff9006363ba43d59edb84bd8e3187f6af4` |
| 84 | Retro Mouse | 10.14 | 250816 | `5ff9ce750355435412df7ea9a553ce88147ff78244a63c8ff41ba2d8a62c29c8` |
| 85 | Retro Mouse Adapter | 10.14 | 166114 | `aaab9f21308492d413e3294d63e1caee3f3f3c9a29055a220eab50b927da6b52` |

**Keyboard and receiver images (measured).** All six match the Telink OTA layout described by the flasher upstream: `KNLT` at offset 8, little-endian size at offset 24 equal to the file length, and a CRC32 without final XOR over everything but the last 4 bytes equal to those bytes. They are unencrypted (readable strings such as `blehid_nvram_init…`). Each keyboard image carries its version as a string in the form `1.7.7r` (1.77), `1.7.2r`, `1.4.6r`; the `1.3.6r` that the flasher's info reply returned on upstream's unit is therefore firmware 1.36, older than anything the server offers. The CRC proves the files are internally intact, not that they are genuine.

**Mouse and adapter images (measured).** Not the Telink container: no `KNLT`, no CRC32 at the end. The vendor app (static, below) treats the first 16 bytes as a Realtek CFU offer and the rest as the payload. Offer of both mouse images: `00 00 0f 00 01 …`; the adapter offer is the same with byte 4 = `02`. Byte at file offset `0x27B` is `01` in both mouse images and `02` in the adapter image, and the app refuses a mouse file whose payload byte `0x26B` is not `01`, or an adapter file whose byte is not `02`. Readable debug strings (`SPIC… Clock > 40MHZ`, `ppt_dump_nonzero_reg`, USB OTG register names) fit a Realtek SoC as upstream suggests; the chip is not named.

**Running versions.**
- Mouse: 10.14 (measured over the config interface). The server offers that exact version, so a copy of the running firmware is secured (type 84 v10.14 above). Newer: 11.03.
- Keyboard: **1.36**, string `1.3.6r`, measured 2026-12-25 on the wired keyboard with command `60` alone (`docs/protocol-notes.md`). USB descriptors still carry no version (`bcdDevice` 1.00, no serial). The earlier inference that F13–F24 support meant it already ran 1.77 was wrong: those mappings are present on 1.36. Rechecked 2026-12-25: type 61 still offers only 1.77, 1.72 and 1.46, and the beta flag returns the same three. None contains the string `1.3.6r`. No published copy of this unit's firmware was found. The one other image that carries `1.3.6r` and `TL 8BiDo` is type 88, "Retro Keyboard UK", 112180 bytes, sha256 `506ef67ad6e7ed74424600575adce3c4014dcd2c18b380ade164797130fa749f` (fetched twice, identical). It shares about 15% of its bytes with any type 61 image, so it is not this keyboard's firmware and must not be flashed onto it. A GitHub code search for `TL 8BiDo` finds only the keyboard flasher's documentation, and the unfinished 1.3.6 decompilation has no firmware binary.

**Recovery paths (not tested; nothing opened).**
- Keyboard: Telink TLSR827x family (TLSR8273 per upstream). Telink chips have a single-wire debug interface (SWS) that can read and write the whole flash. Open-source programmer: pvvx/TLSRPGM (a TLSR8253 module plus a USB-serial adapter); it claims to work with "all types of TLSR82xx chips", but its tested list covers 825x/826x, not 827x. Telink's own Burning and Debugging Tool with a Telink EVK is the vendor route. The Retro Numpad (TLSR8271, same family) has an unpopulated 10-pin debug header J22 per Skowroński's write-up; whether this keyboard's board has one, and whether its flash is read-protected, is unknown. A full-flash read over SWS would be both the firmware backup and the recovery path. Requires opening the keyboard.
- Mouse: no Linux tool and no public information on the Realtek DFU packets or a boot/recovery mode. No recovery path known.

**Vendor updater, static, 2026-12-25.** Read from Ultimate Software V2 for Windows 1.40; the programs were not run and no device was touched. The keyboard version read is `dfu4.exe -r`, which sends command `60` only (`docs/protocol-notes.md`). The keyboard update is a different flag, `-f`, and that is the path that switches to the bootloader. The mouse and its adapter are updated through Realtek's CFU library (`RTKCFU*`), after the downloaded file is split into the 16-byte offer and the payload. No recovery path came out of this reading.

**Consequences.** No flash is planned. The keyboard runs 1.36, older than every image the server offers, and there is no copy of that running firmware. The mouse update (11.03, scroll wheel) has no Linux route and no known recovery path. The vendor app on Windows remains the only update route for either device.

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
- The mouse's microcontroller. The keyboard's is per upstream only.
- The `Type` numbers of these two devices on the firmware server.
- Whether the keyboard can be configured through its receiver or over Bluetooth.
- Whether a Telink debug or bootloader path could recover the keyboard after a bad flash. Lead not read yet: the Retro Numpad write-up linked from the flasher README.
- Wireless DPI and Bluetooth behaviour; whether and how the 2.4 GHz rate can be set (measured: the cable setting governs the wired link only; receiver stays at 500 Hz at 1000 and 2000 Hz, `docs/protocol-notes.md`). F15/F16 verified both wired and via the 2.4 GHz receiver (`docs/protocol-notes.md`).
