# Popup Apply: design and threat review

Status: keyboard Apply live-tested 2026-12-19. Mouse DPI stages, poll rates and right side buttons (F13–F24) are choosable in the popup as of 2026-12-24; the packet is shown before it is sent. The keyboard has no DPI or poll-rate setting. Mouse Apply is described under "Mouse Apply" below.

## Verification (no hardware)

- `/usr/bin/python3 -B -m unittest`: helper grammar (bad tokens never open a device), receiver/duplicate refusal, plan writes nothing, plan packets equal the four writes measured on 2026-12-19, apply backs up (mode 0700) then writes then reads back, the backup restores the prior state, stale view / unnamed profile / macros refused before any write, a missing ACK stops the run and reports the acknowledged count as `uncertain` with no state, an ACKed write that does not read back is reported as not applied, only report `0x52` reads and set-mapping on the wire, refusals are JSON with a fixed reason. A first run caught a wrong F-key formula (`0x67+n`); fixed to `0x5B+n` and pinned to the measured packets.
- `/usr/bin/python3 -B tests/apply-smoke.py`: the real `Deck.qml` offscreen with the real helper logic over `retro.sim` (`tests/sim_reader.py`, never shipped). Read → duplicate draft hides Apply → plan for A F14→F15 shows `52 fa 03 0c 00 aa 09 71 6d 07 00 6a` → a draft change drops the plan → re-plan → write → read-back A=F15 and "Written … Backup" → stale view refused ("changed since read") → undo → second undo refused. Then injected helper answers: unconfirmed results, a backup path with spaces and non-ASCII characters, no usable answer (never "Not written"), and mouse drafts that are blocked or allowed per changed field. Simulated keyboard wire: one apply and one undo write, otherwise only `52 8x` reads; no Deck warnings.
- `RetroWidget.qml` keeps the Deck loaded while a helper runs, so closing the popup cannot kill a write.

## What Apply does

The popup already shows the four keyboard slots (built-in A, built-in B, Super A and Super B on port A) and lets the operator draft F13–F24 targets. Apply writes those drafts to the keyboard.

1. **Apply…** (visible only for a wired keyboard, a dirty draft, no duplicate warning and a named profile) runs the helper `reader.py plan SLOT:FROM:TO …`. The helper re-reads the keyboard and answers with the exact packets, or refuses. Nothing is written.
2. The popup shows each change and its packet, and says a backup is saved first. **Write to keyboard** confirms; **Cancel**, any draft change, rescan, device switch or closing the popup drops the plan.
3. Confirm runs `reader.py apply` with the same tokens the plan was made from. The helper re-reads, re-validates, saves a backup, sends one set-mapping packet per change (each must be acknowledged `54 E4 08`), reads back and compares.
4. The popup shows the result: written and read back with the backup path, or refused, or one of two unconfirmed results. If the read-back succeeded but differs, it says so and shows the read-back values. If an acknowledgement was missing or the read-back failed (`uncertain`), it says the result is unverified and shows no device values. Both give the number of acknowledged writes, which is not a count of confirmed values, and keep the backup path on screen through a later Read USB until a confirmed write or a device switch. The draft is never shown as the result.

Undo: **Undo last Apply…** (keyboard, wired, no draft) restores the newest `popup-apply-*` backup through the same plan → confirm → write flow, saving the pre-undo state as `popup-undo-*` first (never used as an undo source, so repeated Undo cannot loop). `python3 -m retro restore <backup>` remains the general route.

### Undo threats (added 0.3.0)

| Threat | Mitigation |
|---|---|
| Undo restores something the operator did not see | Plan tokens are `key:current:target` (hex); the helper recomputes on confirm and refuses ("plan changed") if either the current value or the target differs from the plan shown |
| Backup name used as a path | Only `popup-apply-` plus eight `[a-z0-9_]`; anything else refused before the device opens; looked up inside the backups folder only |
| Restoring keys the popup does not own | Refused if the plan would touch any key other than A, B, K1, K2 ("changed outside popup") |
| Unmap (self-map) on a key where it was never measured | Refused unless measured on this device (`0x47`, `0x48`, `0x75`); A, B and K1 unmaps are refused ("unmap not measured") |
| Continuous device reports during a read or after an ACK | Each drain stops at 32 reports or a one-second monotonic deadline. A shortened wait does not count as silence. Stop the batch without retrying; count ACKs, not confirmed persistence |
| Untrusted backup contents | The configured root may be a symlink. Scan at most 4096 root entries; open the snapshot and its files without following links. Require regular files, a manifest of at most 4096 bytes, and exactly the matching 33-byte reports. Check slot values against those reports before requesting live state. This checks consistency, not authenticity |
| Undo of undo / loops | `popup-undo-*` is never an undo source; a second Undo after a successful one reports "nothing to undo" |

## Trust boundary

QML → helper is argv only. QML never sends packets, key codes or paths. Tokens are `SLOT:FROM:TO` with `SLOT` ∈ {A, B, K1, K2}, `FROM` ∈ {0, 13..24} (what the operator saw), `TO` ∈ {13..24}, `TO ≠ FROM`, at most four, distinct slots. Anything else: refused before the device is opened. The helper maps `SLOT` to the measured key index and `Fn` to usage `0x5B+n` (F13 = `0x68`) itself, and builds the packet with `retro.keyboard.set_request`, which only emits report `0x52` set-mapping.

## Threats and mitigations

| Threat | Mitigation |
|---|---|
| Crafted or corrupted argv makes the helper send something else | Strict token grammar; packet built only by `set_request`; library cannot build name, macro, flag, volume, switch-report or `0xB2` packets |
| Factory reset (empty profile name) | No name write exists in the library. Apply refuses when the profile is unnamed (mapping without a named profile is not measured here, and naming would need the name write) |
| Stale view: device changed since Read USB (other tool, replug, other keyboard) | Helper re-reads; every slot's current target must equal the token's `FROM`, else refused before any write. Node, interface and descriptor guard re-checked before every packet |
| Wrong device (receiver, second keyboard, mouse) | Same discovery and guards as reads: single wired `5200` interface 02 with the measured descriptor; the keyboard receiver and duplicates are never opened, and the mouse receiver is opened for reads only |
| Accidental click | Two steps (Apply…, then Write to keyboard); the confirm only exists for the plan the helper returned; any draft change drops it |
| Change that cannot be undone | Backup saved (mode 0700) before the first write; refused if macros or non-keyboard mappings are present (the restore tool could not restore them) or if the backup cannot be written |
| Partial failure (write 2 of 3 not acknowledged) | Stops at the first non-ACK; the helper reports `uncertain`, the acknowledged count and the backup path, and does not read back. The popup shows an unverified result with no device values and keeps the backup path visible; the operator re-reads with Read USB |
| Heart LED off (writes not stored) | Read-back after writing shows it; reported as failed, not as success |
| Double submission | Popup is busy while the helper runs; one process at a time |
| Duplicate targets | Apply hidden while the duplicate warning shows; the device would accept it, but it is almost always a mistake |
| Keystrokes | No input capture; set-mapping and reads only on interface 2 |

## Mouse Apply

Same plan → confirm → write → read-back flow, through `reader.py mouseplan` / `mouseapply` with tokens `hz|dpi|front|rear:FROM:TO`. `FROM` and `TO` must both be values this tool can write (six rates, six DPI stages, F13–F24), so every change the popup makes can be reversed by applying the previous values. A side button that is not on F13–F24, or a DPI outside the six stages, cannot be changed: the popup says why instead of offering Apply. Unchanged fields do not block a change to another field.

- Backup: `popup-mouse-*/before.json` with the values read just before the write. There is no mouse undo and no restore command; the confirmation says so and tells the user to re-select the previous values.
- Confirmed only if the requested values read back and every other reported value (version, lift, the other fields) is unchanged.
- A failure from the first write on is reported as `uncertain` with the acknowledged count and the backup path, never as a refusal.

## Results the popup can show

| Helper answer | Popup |
|---|---|
| applied / restored, with valid read-back values | "Written and read back" / "Restored and read back", backup path |
| read-back values present but not as requested | "Not confirmed", acknowledged count, the read-back values, backup path kept on screen |
| `uncertain` (missing ACK, failed read-back, any failure after the first write) | "Unverified", acknowledged count, no device values, backup path kept on screen |
| `error` with a reason (refused before any write) | "Not written: reason" |
| nothing usable (helper crashed, was killed, or printed something else) | "Result unknown": a write may have been sent; use Read USB |

The backup path is accepted when it is an absolute path of at most 4096 characters without control characters (spaces and non-ASCII characters are fine) and is rendered as plain text.

## Mouse through the 2.4 GHz receiver

Measured 2026-12-24 (`docs/protocol-notes.md`). With the mouse on its receiver `5206` and no cable, Read asks the receiver whether a mouse is linked and, only if so, sends the same six read requests as by cable to the receiver's interface 2 (same product, interface and descriptor guard as the cable path, with product `5206`). The helper answers with `link`: `linked` plus the values, `off` (no mouse linked; no mouse request is sent), or `asleep` (the receiver took the request but the mouse did not answer; nothing is retried).

The rate shown is the wireless one, a separate setting from the cable rate, and it is the only thing that can be written through the receiver: all five wireless rates (250–4000 Hz) were written, acknowledged and read back on 2026-12-24. `mouseplan` / `mouseapply` open the receiver only when every token is `hz` with both values among those five; any other token, 8000 Hz, or two receivers is refused with `no single wired mouse` before anything opens. The flow is the cable one (re-read, backup `popup-mouse-*/before.json`, one write, mouse acknowledgement `01 06 0d 14`, read-back), with two more refusals before the write: `mouse not linked` and `mouse asleep`. If the mouse stops answering after the write, the result is `uncertain`, as by cable. The popup offers the five wireless rates and shows the packet, which differs from the cable packet (count `05`, five-entry table), so a cable packet in a wireless plan is refused by the popup. DPI stage and side buttons through the receiver are not measured: the library cannot send them for a relayed mouse and the popup hides those choosers. With cable and receiver both attached, the cable is used.

## Not covered

Mouse undo or restore, other mouse settings, macros, unmapping (back to the original key) as an Apply target, other jacks, DPI and button writes through the mouse receiver, the keyboard receiver, Bluetooth.

## Undo verification (no hardware), 0.3.0

- `test_undo.py`: plan then undo restores and keeps the pre-undo state; newest backup wins and `popup-undo-*` is ignored; no backup; plan changed after it was shown (current value differs) refused before any write; change outside popup refused; unmeasured unmap refused while the measured K2 unmap is allowed; argument grammar and backup-name escapes refused before the device opens. A first version compared only targets and accepted a changed current value; the test caught it and tokens now carry the current value.
- `tests/apply-smoke.py` extended: re-read → Undo plan `6d:6a:69` with packet `… 6d 07 00 69` → confirm → read-back A = F14, "Restored …" → second Undo "nothing to undo". Simulated wire: exactly the Apply and the Undo write; final state equals the start; one `popup-apply` and one `popup-undo` backup.
