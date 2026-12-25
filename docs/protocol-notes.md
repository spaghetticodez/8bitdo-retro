# Protocol notes from source reading

> Lab notes, kept as recorded. "Operator" is the owner of the test devices; `~/8bitdo-retro-data/` is their local data folder. `keyboard_read.py`, `mouse_read.py` and the restore script named in older entries were the first versions of what is now `python3 -m retro`.

## Receiver selection in Ultimate Software V2 for Windows 1.40 (static, 2026-12-24)

[Vendor download](https://app.8bitdo.com/Ultimate-Software-V2/), `8BitDo_Ultimate_Software_V2_Windows_V1.40.zip`, 160736306 bytes, SHA-256 `b1ae79c5925d9cdbe8576f75f70605c8d0ff5e355bf152c2588185363c36f7e1`. Inspected the bundled managed assembly as data with a private Python metadata/IL reader (`python3 -B verify.py`). Offsets below are decimal IL offsets within methods, not USB bytes. No vendor code executed or traffic captured.

- Keyboard: `SelectPlatform.refreshController` at 172–177 skips the normal selectable-index addition at 733–739 for `5201`. `Switch.start` at 638–643 also skips it. `SelectPlatform.isCurrentPlatform` at 695–700 gates the Retro 87 settings path on `5200`, not `5201`. The separate `520a` receiver case belongs to the Retro 108. `HIDManage.readGamePadNewVersion` at 4798–4806 recognizes `5201` for version handling; that does not establish profile access.
- R8: `5206` also skips the ordinary addition, but `refreshController` at 1089–1130 adds it back conditionally after `readMouseRRConnect`. `isCurrentPlatform` at 2566–2675 routes both `5205` and `5206` to `readMouse`. The mouse settings path includes DPI and rate reads. This is a lead, not a measured receiver protocol.

Keep Retro 87 configuration wired. The Windows UI path is evidence about software support, not proof of hardware impossibility. No wireless packet is authorized by this analysis.

### R8 through the `5206` receiver, per the vendor app (static, 2026-12-24)

Same archive. The native packet library (`8BitDoAdvance.dll`, 9530368 bytes, SHA-256 `b84fb5be30abf45cff1947e619d5d0d5b71163fd39716a090f763a425f59f3e3`) was disassembled as data with `objdump`; a private script (`python3 -B verify_mouse.py`) asserts every instruction cited here and compares the vendor's read requests with `retro.mouse.request()`. **Nothing below has been sent to or seen from a device.** These are hypotheses until the receiver answers them.

All requests are 65 bytes on Windows: a zero report id, then 64 bytes. Only the receiver's interface 2 has unnumbered 64-byte reports, and its descriptor is byte-identical to the wired mouse's interface 2 (inventory of 2026-12-19), so that is the inferred target. The app's own device filter was not traced.

The first body byte selects who answers:

| First byte | Answered by | Reply starts |
|---|---|---|
| `01` | the mouse (by cable, or relayed by the receiver) | `21` by cable (measured), `01` through `5206` |
| `06` | the receiver itself | a byte with bit 1 or 2 set; `26` in the version reply |

| Purpose | Request body | Reply the app accepts | Source |
|---|---|---|---|
| Is a mouse linked? | `06 03 0a 01` | `xx 03 0a 11 01` = linked; fifth byte not `01` = not linked. `xx & 06` must be non-zero | native `readMouseRRConnect`: write, sleep 10 ms, up to 10 reads 5 ms apart, whole attempt repeated up to 30 times |
| Receiver version, sent only while no mouse is linked | `06 02 03 01` | `26 02 03 11 …`, version = byte 12 `.` byte 18 | managed `HIDManage.readGamePadNewVersion` 8066–8194 |
| Mouse version | `01 04 04 01` (the wired request) | `21 04 04` by cable, `01 04 04` through `5206`; fourth byte `11` or `01`; version = byte 12 `.` byte 18 | same method 8239–8410. The wired reply measured on 2026-12-19 has `0a` and `0e` at those offsets = 10.14 |
| Settings reads (rate, DPI table, stage, lift, wheel speed and direction, left mode, buttons, name) | identical to the wired requests: `01 06 cmd 01 params` | first byte `01` for `5206`, `21` for `5205`; then class and command echoed; fourth byte must have the mode bit set; 60 payload bytes follow | native request builder and reply check shared by `ReadRate`, `ReadDpi`, `ReadDpiIndex`, `ReadLod`, `ReadWheelSpeed`, `ReadWheelForWard`, `ReadLeftMode`, `ReadMapKey`, `ReadProfile`; up to 10 reads 20 ms apart |

The request builder has no branch on the product id, so the app sends the receiver the same settings requests it sends by cable. Only the reply check differs. This agrees with openbitdo's note that receiver replies start `01`.

The app lists `5206` as configurable only after the link check returns linked, and then closes and reopens the device. A settings request with no mouse linked is therefore something the vendor app never sends.

**Measured 2026-12-24, link check.** Receiver `2dc8:5206` (USB revision 4.26), mouse on 2.4 GHz, cable unplugged. Sysfs showed all four receiver report descriptors byte-identical to the 2026-12-19 inventory. With operator approval of the exact bytes, a private one-shot helper (`python3 -B r8_receiver_once.py /dev/hidraw2 link`) verified product id, interface 02 and descriptor digest, then wrote once to interface 2:

| TX (65 bytes, zero-filled) | RX (64 bytes, zero-filled) | Delay |
|---|---|---|
| `00 06 03 0a 01` | `26 03 0a 11 01` | 0.7 ms |

No report was pending before the write and none followed within 200 ms. This is the reply the vendor app reads as "mouse linked", and the first byte is `26` as in its receiver version check. Interface 2 is confirmed as the target. The not-linked reply (mouse switched off) has not been measured. No mouse-addressed request has been sent through the receiver.

**Measured 2026-12-24, mouse version through the receiver: reply not as predicted.** Same helper and node, operator-approved bytes, one write, no retry:

| TX (65 bytes, zero-filled) | RX (64 bytes) | Delay |
|---|---|---|
| `00 01 04 04 01` | `21 04 04 01`, then zeros except byte 40 = `14` | 0.8 ms |

Nothing else arrived in the 200 ms the helper kept listening. The reply echoes class and command but starts `21`, not the `01` the vendor app requires for `5206`; its fourth byte is `01`, not the `11` of a wired read; and bytes 12 and 18, where the version sits by cable, are zero. The app would discard this report and read again (up to three reads 5 ms apart, the whole request repeated up to three times). Not established: whether this is an immediate acknowledgement from the receiver with the relayed answer following later than 200 ms, or a "no data" answer; what byte 40 means. The request was not repeated.

**Measured 2026-12-24, repeat with the mouse awake: relayed reply as predicted.** Operator moved the mouse first and approved up to three sends with a 2 s listen (`python3 -B r8_receiver_repeat.py /dev/hidraw2`). The first send was enough:

| TX | RX | Delay |
|---|---|---|
| `00 01 04 04 01` | `21 04 04 01`, zeros, byte 40 = `14` | 1.0 ms |
| | `01 04 04 11 50 00 10 03 01 50 01 00 0a 25 02 27 17 20 0e 01` | 7.0 ms |

So a mouse-addressed request gets two reports: an immediate `21 … 01` from the receiver (same bytes as in the first attempt), then the mouse's answer with first byte `01`. From the second byte on, that answer equals the wired version reply of 2026-12-19 byte for byte (firmware 10.14). In the first attempt only the immediate report came; the mouse had not been moved for a while, so a sleeping mouse is the likely reason, not measured. A reader must skip the `21` report and wait for the `01` one, and must expect none when the mouse is asleep.

**Measured 2026-12-24, the 15 settings reads through the receiver.** Operator-approved batch, mouse awake (`python3 -B r8_receiver_batch.py /dev/hidraw2`): the requests `retro.mouse.request()` builds for the cable, unchanged, one write each, no retry. All 15 were answered. Each got the immediate `21 06 cmd 01 <params echoed> … 14@40` report after about 1.2 ms and the relayed `01 06 cmd 11 …` report after 9.7 ms (first request) or about 29.7 ms (the rest).

| Read | Relayed reply (zero padding stripped) | Against the cable |
|---|---|---|
| edition, left, lift, speed, direction, dpi-x, dpi-y, name-1, buttons-1/3/5/7 | as by cable with first byte `01` | identical to the 2026-12-19 replies |
| name-2 | `01 06 1c 11 00 00 20` | no stored cable reply to compare |
| stage | `01 06 12 11 06 02 40 06 20 03 b0 04 40 06 60 09 80 0c 00 19` | stage index 2 = 1600 DPI, the value set by cable on 2026-12-24; same six-stage table |
| rate | `01 06 0d 11 05 01 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f` | **differs**: by cable `06 02 00 00` + 250, 500, 1000, 2000, 4000, 8000 |

The rate reply through the receiver lists **five** rates (250, 500, 1000, 2000, 4000 Hz; no 8000) and selects index 1 = **500 Hz**, while the cable read lists six and selected 1000 Hz. That matches the 500 reports/s measured over 2.4 GHz. The wireless link therefore has its own rate setting, separate from the cable one. Whether it can be written through the receiver (mode `04`) is not measured; whether the cable setting is still 1000 Hz was not re-read in this session.

**Measured 2026-12-24, first write through the receiver: wireless rate 500 → 1000 Hz.** Operator approved the exact bytes. Private helper (`python3 -B r8_receiver_rate_write.py /dev/hidraw2`): rate read, one write, rate read; no retry. The packet is the cable rate write with the table as read over 2.4 GHz (count 5, five entries, the sixth word zero), which is what the vendor app's `WriteRate` builds from the values it read.

| Step | TX | Relayed RX | Delay |
|---|---|---|---|
| read before | `00 01 06 0d 01` | `01 06 0d 11 05 01 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f` (500 Hz) | 201.5 ms |
| write | `00 01 06 0d 04 05 02 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 00 00` | `01 06 0d 14 05 02 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f` | 49.7 ms |
| read after | `00 01 06 0d 01` | `01 06 0d 11 05 02 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f` (1000 Hz) | 150.3 ms |

Each request also got the immediate `21` report after about 1 ms; for the write it echoes the request (`21 06 0d 04 05 02 …`, byte 40 = `14`). The acknowledgement is the cable one with first byte `01` and echoes the parameters. Delivered rate after the change, timed the same day: with the operator moving the mouse for 10 s, reports on the receiver's interface 0 were counted (timestamps only, no report content kept): 10003 reports, all 100 windows of 100 ms active, median 1000/s, maximum 1010/s, median gap 1000 µs (10th–90th percentile 997–1004 µs). It was 500/s (2000 µs) before the write, so the wireless rate setting governs the delivered rate. Relayed replies took up to 200 ms here, so the missing reply in the first version attempt (200 ms listen) may have been latency rather than sleep. Only index 2 of the wireless table has been written; the cable rate was not re-read.

**Measured 2026-12-24, all five wireless rate indices.** Operator-approved run (`python3 -B r8_receiver_rate_sweep.py /dev/hidraw2 /dev/hidraw0`), starting from 1000 Hz: one write per step, relayed acknowledgement, rate read-back, no retry, order 250, 500, 2000, 4000, back to 1000 Hz. The packet is `00 01 06 0d 04 05 II 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 00 00` with `II` the index.

| Index | Rate | ACK (`01 06 0d 14 05 II …`) | Read-back (`01 06 0d 11 05 II …`) | Reports counted in the 2 s after the read-back |
|---|---|---|---|---|
| `00` | 250 Hz | 49.8 ms | `05 00` | median 250/s, median gap 3993 µs |
| `01` | 500 Hz | 48.1 ms | `05 01` | median 500/s, median gap 2000 µs |
| `03` | 2000 Hz | 48.9 ms | `05 03` | median gap 499 µs; 4409 reports in 2 s, windows 2430–2870/s |
| `04` | 4000 Hz | 48.1 ms | `05 04` | median 4000/s, median gap 250 µs |
| `02` | 1000 Hz | 47.8 ms | `05 02` | median 1000/s; first windows still at the previous rate |

All five were acknowledged and read back; the mouse was left at 1000 Hz. The report counts are indicative only: the count started right after a change, some windows still carry the previous rate, and the 2000 Hz step counted about 10 % more reports than 2000/s although the typical gap was 499 µs. A clean 10 s count exists for 1000 Hz only (above).

Not established: other write classes (DPI stage, buttons) through the receiver; a clean delivered-rate count for 250, 2000 and 4000 Hz; the not-linked and mouse-asleep replies; the meaning of byte 40 = `14` in the immediate report; anything about interface 3 (page `0xFF0B`).

## Wired keyboard measurements, 2026-12-19

Operator confirmed selector OFF. Ran `python3 -B keyboard_read.py /dev/hidraw2 QUERY` separately in table order on `2dc8:5200` interface 2. Each side is 33 bytes, zero-filled after the bytes shown. No retries, switch packet, firmware or settings changes. Raw first replies in `~/8bitdo-retro-data/backups/keyboard-*/` (one private directory per query).

| QUERY | TX | RX | Interpretation |
|---|---|---|---|
| volume | `52 89` | `54 89 02` | Level 2; physical effect untested |
| flags | `52 88` | `54 88 00` | Flags zero |
| profile | `52 80` | `54 80 00 00` | No profile name |
| remaps | `52 81` | `54 81 00` | Empty |
| macros | `52 82` | `54 82 00` | Empty |
| red-b | `52 83 6C` | `54 83 6C 00` | Index echoed, type and value zero; physical B identification per upstream |

Cross-check: TCT `67d4d36`, `8bitdo-cfg --device /dev/hidraw2 keyboard show` via Python entry point, with `os.write` limited to the exact `81 82 80 89 88` query sequence on the verified node. All five settings agreed. No physical button test. This is a baseline, not a restore file: **writing the empty name would reset the keyboard**. Re-read before any change. The reader saves only the first matching-format response and rejects unexpected reports; it does not assemble multi-part settings.

## Approved wired writes, 2026-12-19

One-shot Python helper `python3 -B run.py profile`, then `B`, then `A` (scratch only, not a shipped writer). On the same verified interface, each command saved and compared volume, flags, name, remap list, macro list and both individual slots before and after. Each write sent once, zero-padded to 33 bytes, acknowledged `54 E4 08`. Operator confirmed profile LED on before mapping.

| Change | TX prefix | Read-back prefix |
|---|---|---|
| Omarchy | `52 70 0E 00 00 4F 00 6D 00 61 00 72 00 63 00 68 00 79` | `54 80 0E 00` + same UTF-16BE name |
| B → F13 | `52 FA 03 0C 00 AA 09 71 6C 07 00 68` | `54 83 6C 07 00 68` |
| A → F14 | `52 FA 03 0C 00 AA 09 71 6D 07 00 69` | `54 83 6D 07 00 69` |

Final list `54 81 6C 07 6D 07`; no macros, flags zero, level 2. Private backups under `~/8bitdo-retro-data/backups/retro-{profile,B,A}-*/`. Keep the named profile by operator decision. No reset, unmap or reboot test. F14 is intended for WHORL; its desktop binding belongs in the Omarchy project.

## Wired keyboard input, 2026-12-19

`python3 -B run.py inspect` (scratch helper) and `cmp` matched all seven settings to the post-mapping backup. No rewrites. External Super Buttons are distinct from the built-in keys beside right Alt; they are not covered by this test.

Two controlled 15 s `python3 -B -c` checks (`select`/`os.read`, read-only `/dev/hidraw1`, verified `2dc8:5200` interface 1). Desktop start/finish cues, only left Shift and F13/F14 transitions reported, no raw input saved. Tap and release left Shift, built-in red A, built-in red B, left Shift. Report `0x0C`, 17 bytes: modifier byte 1; usage bitmap starts at byte 2.

- Heart LED found off: four reports, only the two Shift press/release pairs.
- Operator switched heart LED on: eight reports, Shift → F14 → F13 → Shift, each pressed and released. Check profile activation before considering a rewrite. Keyboard 2.4 GHz test deferred by operator.

## External Super Buttons on port A, 2026-12-19

Operator identified rear jack A, wired `2dc8:5200`, Omarchy profile LED on. Scratch helper `python3 -B probe.py inspect`, `K1`, `watch`, `K2`, `watch` (one action per invocation). `52 83 74` and `52 83 75` initially echoed the slot with zero type/value. Compared nine replies before and after each approved write on interface 2. Private snapshots: `~/8bitdo-retro-data/backups/super-K{1,2}-*/`. Both 33-byte requests below were zero-padded and acknowledged `54 E4 08`.

| Physical button | Slot | TX prefix | Read-back | Final interface 1 check |
|---|---|---|---|---|
| External A | K1 | `52 FA 03 0C 00 AA 09 71 74 07 00 6C` | `54 83 74 07 00 6C` | F17 down/up twice |
| External B | K2 | `52 FA 03 0C 00 AA 09 71 75 07 00 6D` | `54 83 75 07 00 6D` | F18 down/up twice |

K1 physically checked before K2. Final 14 s check used two separate notification cues, filtered F17/F18 transitions only, no raw input saved. Built-in `6C`/`6D` slots retained F13/F14: distinguish physical slot from target usage. Other jacks, wireless operation and unmapping untested.

## Unintended report, 2026-12-19

A scratch helper for the restore test had a bug: its read bodies omitted the `0x52` report ID. One output report was sent on wired `2dc8:5200` interface 2 (`/dev/hidraw2`): report ID `0x89` + 32 zero bytes. That ID is not in the interface's descriptor (only `0x51`, `0x52`, `0xB2` out). The keyboard replied `54 E4 09 00` (normal write ACK is `54 E4 08`), apparently a rejection. The helper stopped on the unexpected reply; nothing else was sent. A corrected read-only snapshot (`~/8bitdo-retro-data/backups/restore-inspect-*/`) matched the last known state exactly: volume 2, flags 0, name Omarchy, remaps `6C 6D 74 75` → F13/F14/F17/F18, no macros, `47` unmapped. Internal effects, if any, are not observable from these reads. Fix: helpers refuse any packet whose first byte is not `0x52` and print every packet in a dry run before first device use.

## Unmap and restore test, 2026-12-19 (operator approved)

Heart LED on, wired `/dev/hidraw2`, same node/descriptor guard. Scratch helper (one action per invocation): ten reads before (`52 89`, `88`, `80`, `81`, `82`, `83` for `47 6C 6D 74 75`), one write, require `54 E4 08`, the same ten reads after, compare. Snapshots in `~/8bitdo-retro-data/backups/restore-{map,unmap}-*/`.

| Step | TX | Changed | Read-back | Interface 1 check (60 s, filtered) |
|---|---|---|---|---|
| Scroll Lock → F19 | `52 FA 03 0C 00 AA 09 71 47 07 00 6E` | remaps, slot `47` | `54 81 47 07 6C 07 6D 07 74 07 75 07`; `54 83 47 07 00 6E` | 4 × F19 down/up, no Scroll Lock |
| Unmap: Scroll Lock → itself | `52 FA 03 0C 00 AA 09 71 47 07 00 47` | remaps, slot `47` | `54 81 6C 07 6D 07 74 07 75 07`; `54 83 47` + zeros | 2 × Scroll Lock down/up, no F19 |

All ten 33-byte replies after the unmap are identical to those before the map (`cmp`, 10/10). **Measured: mapping a key to itself removes the remap** (previously per upstream TCT). The list is ordered by key index, not by write order. This gives a restore without the reset: for each key the backup lacks, self-map it; then rewrite backup mappings; then read back and diff. Not yet run: a multi-key restore from a saved backup, unmapping a Super Button slot, persistence across replug for the unmap.

## Multi-key restore from a backup, 2026-12-19 (operator approved)

Tool: the first restore script (now `python3 -m retro backup` / `restore`). `backup` reads volume, flags, name, remaps, macros and every remapped slot. `restore` reads the live state, plans self-maps for keys the backup lacks, then rewrites slots that differ, prints the packets, and sends them only with `--send`, after which it reads back and compares with the backup. It refuses a continued remap list, non-keyboard mapping types, macros, and differences in volume, flags or name. Heart LED on, K2 in port A, wired `/dev/hidraw2`.

| Phase | TX (after `52 FA 03 0C 00 AA 09 71`) | Each ACK |
|---|---|---|
| Scramble | `47 07 00 6E`, `48 07 00 6F`, `6C 07 00 70`, `75 07 00 75` | `54 E4 08` |
| Restore (planned by the tool, identical to the plan approved in advance) | `47 07 00 47`, `48 07 00 48`, `6C 07 00 68`, `75 07 00 6D` | `54 E4 08` |

- After scramble: `47→F19, 48→F20, 6C→F21, 6D→F14, 74→F17, 75` unmapped. **Super Button K2 unmapped by self-map** (first time).
- After restore: 11/11 replies identical to the backup (9 backup reads, plus slots `47` and `48` read back empty).
- Interface 1 watch (60 s, filtered to F13, F18, Scroll Lock, F19, F20, F21): red B → F13, external B → F18, Scroll Lock → Scroll Lock, one press each; no F19/F20/F21.
- Snapshots: `~/8bitdo-retro-data/backups/kb-{backup,scramble,restore}-*/`.
- Replug, same day: cable unplugged and replugged (interface 2 seen gone and back on `/dev/hidraw2`), then a read-only `restore` dry run: plan 0 writes; all 9 replies byte-identical to the backup (`cmp`). The restored state persists across a power cycle by cable.
- Not yet run: restore of non-keyboard mapping types or macros, other jacks, receiver, Bluetooth.

## CLI restore on hardware, 2026-12-19 (operator approved)

`python3 -m retro backup` (read-only), then the skill's `keyboard_slot_write.py map` (`52 FA 03 0C 00 AA 09 71 47 07 00 6E`, ACK `54 E4 08`). `python3 -m retro restore <backup>` dry run planned exactly one write, Scroll Lock → unmapped (`… 71 47 07 00 47`). `restore <backup> --send --yes` sent that one packet (no other write on the wire, reads printed before and after), result `identical_to_backup: true`, exit 0. A second dry run: nothing to do; `show keyboard`: Omarchy, B/A/K1/K2 = F13/F14/F17/F18. No physical key check this time; the same two packets were physically verified earlier the same day.

## Wired R8 measurements, 2026-12-19

`python3 -B mouse_read.py /dev/hidraw5 QUERY` on `2dc8:5205` interface 2. In order: `version edition left lift speed direction dpi-x dpi-y stage rate name-1 buttons-1 buttons-3 buttons-5 buttons-7`. No second name chunk needed (length zero). Each hidraw request had a leading zero and 64 wire bytes, op `01`. All 15 replies were 64 bytes with `21 class command 11`. Raw replies: `~/8bitdo-retro-data/backups/r8-*.bin`. Guarded `8bitdo-cfg --device /dev/hidraw5 mouse show` (TCT `67d4d36`, Python entry point) repeated only those exact packets once each and returned byte-identical replies. No settings or firmware writes.

- Firmware 10.14 by TCT's app formula, edition 1 (N). Left-hand off, lift-off 1 mm, wheel speed 0, normal direction. Empty profile name did not prevent reads.
- Both axes mask `3F`: 800, 1200, 1600, 2400, 3200, 6400 DPI. Active index 1 (1200). Rate table 250, 500, 1000, 2000, 4000, 8000 Hz, index 1 (500 Hz configured at first; later set to 1000 Hz, delivered rate measured below in "R8 report rate").
- Positions 1–8: function IDs 2, 3, 5, 4, 255, 255, 32, 33. Per TCT: right click, middle click, forward, back, both right-side buttons disabled, wheel down and up. Positions 5/6 return internal indices 9/10. All macro switches zero. No physical button test or receiver configuration test.

## Approved wired R8 writes, 2026-12-19

Scratch helper `python3 -B run.py rate`, then `buttons`, then `inspect` with the project on PYTHONPATH. Same verified wired interface 2. Each packet below is zero-padded to 64 bytes on wire (prepend `00` for hidraw). Before and after every write, saved and compared the 15 reads above under `~/8bitdo-retro-data/backups/wired-{rate,buttons}-*/`. No retries.

- `01 06 0D 04 06 ii 00 00 00 00 FA 00 F4 01 E8 03 D0 07 A0 0F 40 1F`, index `ii` in order `02`, `01`, `02` (1000 → 500 → 1000 Hz). ACK `21 06 0D 14` each time. At 500 Hz all 15 replies matched the original byte-for-byte. Confirmed rate table starts at payload offset 6 for writes vs 4 for reads.
- `01 06 10 04 00 05 F3 00 00 00`, then `01 06 10 04 00 06 F4 00 00 00`, ACK `21 06 10 14` each. Positions 5/6 returned `09 F3` and `0A F4` (per TCT right-front F15, right-rear F16). No name write. Final diff: rate index and two function bytes only; DPI 1200, lift-off 1 mm.
- Initial checks were inconclusive. Two 15-second checks of R8 interface 1 (`/dev/hidraw4`, Python select/read with HID usage filter `6A`/`6B`, second via scratch `buttons.py`) saw no F15/F16; second saw zero reports. No raw input saved. Subsequent `inspect` still matched all requested settings. Actual report cadence remains unmeasured.
- After operator power cycle (2026-12-19), `lsusb -d 2dc8:` showed device 008 instead of 007. Repeated the 15 `mouse_read.py` queries above; all matched the pre-disconnect snapshot byte for byte. `backups/replug-unwkrzg7/reads.log` indexes the new replies.
- After reconnect, `python3 -B -c` using `select` and `os.read` on the R8 only (hidraw3/4, interfaces 0/1) with desktop start cues: 20 s motion control saw movement throughout, 30 button transitions, no keyboard-interface reports. In a separate 12 s front-twice/rear-twice test, interface 0 report 1 byte 1 showed `10 00 10 00`, then `08 00 08 00` (hex); no interface 1 reports. These are ordinary mouse buttons 5 and 4, consistent with the default forward/back pair. Operator confirmed the thumb-side pair was pressed.
- 2026-12-19, same `python3 -B -c` mouse-only check with a 15 s notification cue, non-thumb side front twice then rear twice. Interface 1 report 1: usage `6A` (F15) down/up twice, then `6B` (F16) down/up twice. No pointer button transitions. Both mappings work wired after reconnect with an empty profile name. No further writes or raw input storage.

## R8 wireless input, 2026-12-19

`lsusb -d 2dc8:` showed `5206` (bus 010 device 009), no `5205`. `sha256sum` matched both input descriptors to the receiver inventory. Same 15 s `python3 -B -c` check with read-only `select`/`os.read` on receiver interfaces 0/1 (`hidraw3/4` this session): motion detected, non-thumb front twice produced two F15 down/up pairs, rear twice produced two F16 down/up pairs. No pointer button transitions. No raw input saved or configuration commands sent. This verifies wireless output, not wireless configuration access, DPI or polling rate.

## R8 report rate, 2026-12-19

Read-only, no configuration packets. Scratch `poll_rate.py` opens the pointer interface (00, descriptor `05 01 09 02`, user ACL like the config node) with `O_RDONLY`, records arrival times only (no report contents), 20 s, operator moving the mouse in circles after a desktop cue.

| Link | Endpoint | Configured | Reports in 20 s | Gap while moving (median, p10–p90) | Rate in full 100 ms windows |
|---|---|---|---|---|---|
| Wired `5205`, high-speed 480 Mbps | `ep_81` interrupt, bInterval 1 = 125 µs (host may poll at 8 kHz) | 1000 Hz | 20006 | 1000 µs, 997–1003 µs | median 1000/s, max 1010/s, 199 windows |
| 2.4 GHz via receiver `5206`, high-speed 480 Mbps | `ep_81` interrupt, bInterval 2 = 250 µs (host may poll at 4 kHz) | 1000 Hz (set and read by cable; not readable through the receiver) | 8992 | 2000 µs, 1994–2005 µs | median 500/s, max 620/s, 178 windows |

Wired, Linux delivers exactly the configured 1000 Hz. The 125 Hz lock reported on macOS (tobiasbarthold/8bitdo-r8-macos-fix, `docs/prior-art.md`) does not occur here.

Through the receiver the mouse delivers **500 Hz**, not the 1000 Hz set by cable, and not the macOS 125 Hz either. Not measured, so not concluded: whether the 2.4 GHz link has its own rate setting, whether the receiver needs configuring (TCT lists `5206` as unsupported), or whether 500 Hz is a fixed wireless default. Finding out needs either a read through the receiver (no known request yet) or the vendor app on a capture rig (step 5).

Follow-up the same day (operator approved one write and its revert): rate index set to `03` (2000 Hz) by cable with the measured packet `01 06 0d 04 06 03 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 40 1f`, ACK `21 06 0D 14`, only the rate reply changed among the 15 reads (`backups/r8-rate-*`).

| Link | Configured | Reports | Gap (median, p10–p90) | Rate |
|---|---|---|---|---|
| Wired | 2000 Hz | 30012 in 15 s | 500 µs, 498–502 µs | median 2000/s |
| Receiver | 2000 Hz | 9823 in 20 s | 2000 µs, 1995–2005 µs | median 500/s |

**Measured: the rate set by cable governs the wired link only; the 2.4 GHz link stayed at 500 Hz at both 1000 and 2000 Hz.** Whether the wireless rate can be set at all, and how, is still open (receiver protocol or a vendor capture). Reverted by cable with `… 06 02 …` (ACK `21 06 0D 14`); all 15 replies afterwards byte-identical to those before the 2000 Hz write.

A first draft of the one-off rate script put the write marker in the first byte (`04 06 0d 04 …`); its dry run showed the mismatch with the measured packet and nothing was sent. On the R8 every request starts `01`; the byte after the command is the mode (`01` read, `04` write). The script then refused any packet not equal to the measured template; `retro.mouse` docstring and test corrected (`b92fea2`).

## R8 remaining rates and DPI stage, 2026-12-24

Wired R8, interface 2. Before the writes: rate index 2 (1000 Hz), DPI stage 1 (1200). Stage table 800, 1200, 1600, 2400, 3200, 6400. Rate table unchanged from the 2026-12-19 template. Each write once, no retry. Raw replies in `backups/r8-choices-ufavV4JF`.

| Write | Read-back |
|---|---|
| rate index `00` | 250 Hz |
| rate index `04` | 4000 Hz |
| rate index `05` | 8000 Hz |
| `01 06 12 04 06 00 20 03` | DPI stage 0, active 800; axis tables unchanged |

Rate ACK `21 06 0D 14`. DPI ACK `21 06 12 14`. After the rate series, revert index `02`; all 15 replies matched the pre-change snapshot. After the DPI stage, revert `01 06 12 04 06 01 b0 04`; the final 15 replies matched that same snapshot. Delivered cadence was not re-timed for 250, 4000 or 8000 Hz. The 2.4 GHz link was already measured to stay at 500 Hz when the cable setting was 1000 or 2000.

Operator check the same day: the popup choices work. The popup backup immediately before that Apply was 1200 DPI and 1000 Hz (`popup-mouse-l54o9qkh`). A later read-only `reader.py mouse` on interface 2 returned 1600 DPI, 1000 Hz, lift 1, F15/F16.

Side-button function bytes, same command `01 06 10 04`, same day (`backups/r8-buttons-QpOrtZ2J`). Front and rear were `F3` and `F4` (F15 and F16). Writing `F1` read back as F13 and `FC` read back as F24, on both buttons. ACK `21 06 10 14` each time. Restoring `F3` then `F4` made all 15 replies match the pre-change snapshot. F14–F23 use the same byte in between and were not each written.

## Source survey

Step 0b, 2026-11-29. The following is per upstream unless confirmed above.

Sources, in `~/8bitdo-retro-data/upstream/`:

| Checkout | Commit | Read |
|---|---|---|
| `8bitdo_linux` (ThatCrispyToast, "TCT" below) | `67d4d36`, 2026-11-05 | `docs/PROTOCOL.md`, `docs/REVERSE_ENGINEERING.md`, `docs/USAGE.md`, `eightbitdo/hidraw.py`, `retro87.py`, `r8mouse.py`, the device parts of `cli.py`, the bind and request checks of `server.py`, `tools/reverse/hid_capture.py`, `pyproject.toml` |
| `8BitDoRetroKeyboardFlasher` (crackheadakira) | `87c1475`, 2026-03-19 | `SPEC.md`, `src/main.rs`, `src/flash.rs`, `src/packet.rs`, `Cargo.toml` |

Cross-checked against two files fetched from GitHub and not kept: goncalor's `protocol.txt` (his own USB captures of the vendor app) and openbitdo's `dossiers/5205/mouse.toml` (static analysis of vendor app V1.37, never sent to hardware). TCT worked from vendor app v1.35.

Not read: `usage_tables.py`, the web UI's HTML/JS, the tests, most of `server.py`, the Nix files.

## Keyboard `2dc8:5200`, configuration

Interface 2 (usage page `0x8C`). Request: output report `0x52` + 32 bytes, first byte is the command. Reply: input report `0x54` + 32 bytes, first byte echoes the command. A write is acknowledged with `54 E4 08`. goncalor's descriptor dump shows the same interface also declares output reports `0x51` and `0xB2` and input report `0xB1`.

### Read-class requests

Commands `0x80` to `0x89`. TCT and goncalor's captures agree on every one goncalor recorded.

| Request (after `52`) | Reply (after `54`) | Agreement |
|---|---|---|
| `89` | `89 level`, volume level 1..5. TCT: what the level does physically is unknown | TCT only |
| `88` | `88 flags`, "special feature" flags, meaning not documented | TCT only |
| `80` | `80 len more` then the profile name, UTF-16BE, zero-terminated, up to 61 bytes over chunks. No profile: `80 00 00` and zeros | TCT; goncalor captured `80 10 00` + "profile1" and the empty form |
| `81` | `81` then 30 bytes of `(key, 07)` pairs ending at key 0, with a "more" flag in the last byte; further chunks follow unasked | TCT; goncalor captured one-chunk and six-chunk replies |
| `83 key` | `83 key type value…`. Type 7 keyboard `[modifier, usage, 0, 0]`, 12 consumer `[usage lo, hi, 0, 0]`, 1 mouse `[buttons, x, y, wheel, pan]` | TCT; goncalor captured type 7 |
| `82` | `82` then 4-byte entries of keys that carry macros, ending at key 0 | TCT only |
| `84 key` | macro name, chunked, UTF-16BE | TCT only |
| `86 key` | macro data, chunked, up to 609 bytes | TCT only |

Key index is the HID keyboard usage of the physical key. Extra indices per TCT: red A = 109, red B = 108 (goncalor's capture uses `6c` for "B super key", which matches), Super Buttons K1..K8 = 116, 117, 114, 115, 112, 113, 110, 111. TCT's own limits list says the Super Button port order comes from the vendor app and is unverified on hardware.

### Write-class requests (not before step 3)

`70` profile name, `74` macro name, `76` macro data, `77` clear macro, `78` feature flags, `79` volume, `7B` "switch report extra", `FA 03 0C 00 AA 09 71 key type value` set mapping. Mapping a key to itself removes the remap; an all-zero keyboard value disables the key.

### Hazards found by reading

- **An empty profile name is the factory reset.** `52 70 00 00` clears remaps, macros and the name. TCT documents it as the app's reset; goncalor captured the same bytes as "delete/reset profile". In `8bitdo-cfg` the `keyboard reset` subcommand asks for `--yes`, but `keyboard profile-name ""` sends the identical packet with no guard, and so does the web UI's name action with an empty field.
- **Restoring a dump is not a pure inverse.** `keyboard apply` writes the dump's name first. A dump taken with no profile name therefore starts its own restore with a reset. Apply also does not remove remaps that are absent from the file, and skips feature flags when they are 0. A restore procedure for step 3 has to be: read current, unmap what the backup does not have, then write the backup, then read back and diff.
- **`52 76 FF` is a write-class packet the vendor app sends before reading.** goncalor captured it ("attention?", acknowledged with `E4 08`, sometimes answered `54 8A 07 01`); TCT names it "switch report" and does not send it before its own reads. What it switches is unknown. First contact uses the read-class commands without it.
- **The config interface may carry key events.** TCT has a `keyboard listen` subcommand that prints raw vendor input reports and labels type 7 as a key press report. Until measured, reading that interface for more than a request/reply is treated like a capture under the keystroke rule.
- **goncalor: timing matters** ("some things work only if less than x time passes between messages"), and remaps written while the profile is inactive are not stored.
- **Auto-detection also matches the receiver `5201`**, which TCT lists as untested. Pass the hidraw node explicitly.
- Reads are retried up to 3 times and writes up to 2 when no reply arrives.

## Keyboard firmware channel

Same interface 2, output report `0xB2`, input report `0xB1`, 32 bytes. Framing per the flasher: `B2 AA 55|56 length ~length sequence command payload…`.

| Command | Flasher's name | Notes |
|---|---|---|
| `60` | query device info | Reply carries the string `TL 8BiDo` and a version such as `1.3.6r`, in two reports. goncalor independently captured exactly `B2 AA 55 03 FC 01 60 60` from the vendor app and guessed "report firmware version" |
| `61` | get capabilities | |
| `62` | enter DFU mode | |
| `63` | confirm ready | `SPEC.md`: the reply "signals the device has erased flash and is ready to receive firmware data" |
| `64` | data, 16 bytes per packet with a 2-byte checksum trailer | |
| `65` | commit | |
| `66` | reboot | |
| `F2` | debug log | added in the last commit, "found in reverse-engineered firmware" |

### Hazards found by reading

- **`--handshake` is not a connectivity test.** `main.rs` runs all four handshake steps, `60` to `63`, and then exits. That includes "enter DFU mode" and the step after which the spec says flash has been erased, and nothing is sent afterwards to leave that state. `--debug-log` runs the same four steps first. Whether erase happens at `63` or at the first data packet is not settled by the spec (it says both). Either way these flags are firmware writes under this project's rule.
- **The image is barely checked.** The flasher requires only the `KNLT` marker at offset 8. It does not verify the CRC, the size field, or that the file is complete. The device identity string is checked only after all four handshake steps.
- **Spec and source disagree** on reading during transfer (spec: sampled every 100 chunks; source: a 200 ms read after every chunk). The spec itself says the source is the truth.
- **If the commit is not acknowledged, no reboot is sent** and the tool exits. What state the keyboard is in then is not described.
- **Version numbering is unexplained.** Upstream saw `1.3.6r` on the wire and in the decompiled image; the vendor support page lists v1.72. Whether these are two schemes or two very different firmware ages is unknown.

Candidate for the first firmware-channel read, in step 8 and only with the operator's approval of the exact bytes: command `60` alone. It is the one firmware-channel packet seen on the wire by two independent people, and one of them saw the vendor app send it by itself. It is still on the channel one upstream calls a bootloader jump.

### Vendor updater, static (Ultimate Software V2 for Windows 1.40)

Nothing in this section was run, and nothing was sent to a device. The managed assembly's own copy of the version buffer is `AA 55 03 FC 01 60 60` followed by zeros. No method calls the managed sender that would write it; the live path is the bundled `dfu4.exe`, which the native library starts.

`dfu4 -r -dv <vid> -dp <pid>` is the version read. For this keyboard the native library uses `-dp 5200` wired and `-dp 5201` for the receiver. `-r` and `-f` together are rejected. The `-r` path stores header byte `AA` and calls only the version function. That function builds one output report and does not call the function that logs "Swithing to bootloader..." or "Writing firmware data...". Those strings belong to `-f`.

The report is id `B2`, 33 bytes written, and the reply is read with id `B1`. For the version read the body is `AA 55 03 FC 01 60 60`:

| Offset | Byte | How it is made |
|---|---|---|
| 0 | `B2` | report id, not part of the body |
| 1 | `AA` | header byte stored before the call |
| 2 | `55` | payload length 0, plus `0x55` |
| 3 | `03` | payload count 1, plus 2 |
| 4 | `FC` | complement of the length byte |
| 5 | `01` | sequence, initial value 1 |
| 6 | `60` | the only payload byte, the command |
| 7 | `60` | low 8 bits of the sum of the payload bytes |

With the report id, that is the packet goncalor captured. One branch of the version function is taken when reply byte 3 is at most `0x19`; a longer length takes the other branch, which was not fully traced. On the short branch the code tests byte 6 and byte 8. The flasher spec names byte 6 `0xA3` as the info response; the measured reply below has that byte. Command bytes `61`, `62` and `65` occur in the `-f` function only, after the bootloader messages, so they are not part of this read.

**Measured 2026-12-25, wired keyboard `2dc8:5200`, interface 02.** Operator approved the exact bytes. One write, no retry. The keyboard was still `5200` afterwards.

| | 33 bytes |
|---|---|
| TX | `b2 aa 55 03 fc 01 60 60` then zeros |
| RX 2.0 ms | `b1 aa 55 28 d7 01 a3 01 60 00` then `TL 8BiDo`, then `1.3.6r`, then `00 00 00 00 31` |
| RX 4.3 ms | `b1 2e 33 2e 36` then zeros, `01 00 c1 05`, then zeros |

Length `28` and its complement `d7` match. The identity string is `TL 8BiDo` and the version string is `1.3.6r`, so this unit runs firmware 1.36. The second report starts `b1 2e 33 2e 36` (`.3.6`), not `b1 aa 55`.

The flasher spec (`8BitDoRetroKeyboardFlasher` `87c1475`, unchanged since 2026-03-19) describes this reply. Byte 6 `a3` is its info response, byte 7 echoes the host sequence, and byte 8 echoes the command. It also says the info reply is two reports and that the second is a leftover fragment, which is discarded because it does not start `b1 aa 55`. That matches the report above. The spec's command list is still only `60` through `66` plus debug `F2`. None of them returns the flash. The repo has not changed since it was first read.

## Mouse `2dc8:5205`, configuration

Interface 2 (usage page `0xFF00`), 64-byte reports with no report id. Request: `01 class command op payload…`; op 1 reads, op 4 writes. Reply by cable: `21 class command status payload…`; status has the op's bit set on success (`11` for a read per TCT). Class 6 is configuration, class 4 device info. Through the `5206` receiver the reply starts `01` instead of `21` (openbitdo); TCT does not support the receiver.

**Read and write differ by one byte.** The same command number reads with op `01` and writes with op `04`.

### Read requests

Offsets are into the reply payload, which starts at reply byte 4.

| Request | Reply payload | Agreement |
|---|---|---|
| `01 04 04 01 00` | version info; the vendor app shows `payload[8].payload[14]` | TCT, from the app's device detection code. Not in the openbitdo dossier |
| `01 06 25 01` | edition at `payload[3]`: 0 Xbox, 1 N, 3 C64, 7 Forest, 8 GoW | TCT only |
| `01 06 1C 01 00 00 0A 00`, then `… 2A 00` | profile name, two 10-byte chunks, UTF-16BE (10 characters). An empty name means no profile; the vendor app then reads nothing else | both |
| `01 06 27 01` | left-hand mode, 0/1 | both |
| `01 06 26 01` | lift-off, 1 or 2 mm | both |
| `01 06 24 01` | wheel speed, 0..14 | both |
| `01 06 23 01` | wheel direction, 0/1 | both |
| `01 06 28 01 axis` | `axis, enable mask, 6 × u16` DPI values (50..26000). Axis 0 X, 1 Y | both |
| `01 06 12 01` | active DPI stage in the second payload byte | both |
| `01 06 0D 01` | `count, current, 2 bytes, 6 × u16` rates in Hz | both |
| `01 06 14 01 09 first 02` | two 6-byte entries: macro switch, index byte, u32 function. The vendor app asks for first = 1, 3, 5 | both |
| same with first = 7 | wheel-towards and wheel-away entries | TCT only, found on hardware; the vendor app never sends it |
| `01 06 0F 01 01 00 button`, `… 04 button part`, `… 02 00 00 first n` | macro header, name, records | both |

### Write requests (not before the first mouse write)

Same commands with op 4, plus `10` set button `[macro switch, index, u32 function]`, and the reset below.

### Where the two derivations disagree

| Point | openbitdo (static, V1.37) | TCT (V1.35 + hardware) |
|---|---|---|
| Factory reset | class **1**, command `33`, op 4 | class **6**, command `33`, op 4 (it sends every write through its class-6 helper) |
| Button table | positions 1 to 6 | 8 entries; 5/6 are the right-side buttons, disabled from the factory; 7/8 are the wheel directions |
| Macro cycles `FFFF` | repeats while the button is held | loops until another mouse button is pressed, does not stop on release (firmware 10.14) |
| Polling-rate write | table read at byte 4 and written at byte 6; cannot tell without hardware whether that is right | writes at byte 6 "as the official DLL sends", verified by round-trip |

The reset is a destructive command with disputed bytes. It is not sent from this project until seen in a capture of the vendor app.

### Hazards found by reading

- TCT's own protocol note says the button entry with the macro switch must be written *before* the macro, or the switch reads back 0. Its `mouse apply` (JSON restore) writes macros first and buttons last. By its own note a restore would leave macros switched off. Untested here; a restore in this project re-reads and diffs.
- `mouse apply` does not reset buttons or macros that are absent from the file.
- A request with no reply is repeated up to 3 times, writes included.
- The profile name is only stored when both chunks are written (TCT, hardware).
- The firmware-update interface 3 (`0xFF0B`, Realtek HID DFU) is not touched by `8bitdo-cfg`. Nothing is known about its packets here.

## What "verified on hardware" covers upstream

TCT states every command was exercised with a write, read-back and restore on scratch targets (the keyboard's Scroll Lock key, a mouse side button), on mouse firmware 10.14. Its own limits: cable only; Super Button port order unverified; keyboard volume effect unknown; keyboard firmware version not readable on the config channel. Edition of the mouse it used is not stated. A read-back proves a write landed, not what it controls; TCT says so itself and used input-report capture to pin down the mouse button table.

## How `8bitdo-cfg` behaves as a program

- Python 3.11+, no dependencies. Talks to `/dev/hidrawN` directly, found through `/sys/class/hidraw`. No network access in the modules read. The web UI binds `127.0.0.1:8765`, checks the Host header, and requires a custom header on POST.
- Read-only subcommands by the code path read: `list` (sysfs only, sends nothing), `keyboard info`, `keyboard show`, `keyboard dump`, `mouse info`, `mouse show`, `mouse dump`. `mouse show` also reads button positions 7/8. Everything else writes.
- `udev --install` calls `sudo tee` into `/etc/udev/rules.d/` and reloads udev, unless it finds an existing rule that grants access. On this host it should find Steam's rule and do nothing. It is not needed and not run.
- `ui` opens a browser and exposes every write, including both resets, behind buttons.

## First contact, proposed

For steps 2 and 4. Each request is printed before it is sent, one at a time, with the reply saved raw under `~/8bitdo-retro-data/`. A reader for this refuses anything but report `0x52` with a command in `0x80`..`0x89` on the keyboard, and anything but op `01` on the mouse.

Keyboard, cable, power switch off, hidraw node of interface 2 given explicitly:

1. `52 89`. Smallest reply, one value. Confirms the channel answers at all.
2. `52 88`.
3. `52 80`. Expect `54 80 00 00` on a new keyboard.
4. `52 81`, `52 82`. Expect empty lists on a new keyboard.
5. `52 83 key` for one key. Whether an unmapped key answers with itself or with zeros is not documented.

Mouse, cable, hidraw node of interface 2:

1. `01 04 04 01 00`. Version.
2. `01 06 25 01`. Expect edition 1 for the N Edition; a first test of whether that unit matches upstream's.
3. The one-byte settings, DPI, stage, rate, name.
4. Buttons with first = 1, 3, 5.
5. Buttons with first = 7: only after the above match, since the vendor app never sends it.

Then compare with `8bitdo-cfg keyboard show` and `mouse show` run from the checkout, which should print the same values.

## Questions only hardware answers

- The six wired reads above worked without `52 76 FF` (2026-12-19).
- Does the keyboard answer on the config interface with the power switch in a wireless position, and through the receiver?
- What are the keyboard's feature flags and the unsolicited `54 8A 07 01`?
- Wired N Edition returned edition 1, firmware 10.14 and eight button entries (2026-12-19). What differs through the receiver?
- Which reset bytes does the vendor app send to the mouse?
