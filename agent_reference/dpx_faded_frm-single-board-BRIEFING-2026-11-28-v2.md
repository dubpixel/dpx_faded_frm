# dpx_faded_frm: single-board briefing, state at 1.12.6 (2026-11-28, v2)

Replaces `dpx_faded_frm-single-board-BRIEFING-2026-11-25-v1.md` (written at 1.8, now stale). Facts tagged **verified** were checked on hardware or in code this session; **unverified** means not checked.

## 1. What this is
Teensy 4.1 firmware for a 4-fader motorized fader bank, a dubpixel fork of stagehacks/FADER_X (upstream is abandoned; backward compatibility is not a goal). Board on the bench: dpx faders rev 0.5. Next board: rev 0.7.5, fabbed, not yet arrived (see `doc/dpx_faders-FIRMWARE-HANDOFF-0.7.5-v1.md`). The modular v2 is parked.

## 2. Where things stand
- `main` is the release branch. Everything merged and tested lives there. Default IP 192.168.1.130 (the upstream factory address), MIDI is the factory mode (works over USB with no network).
- Web UI board dropdown: 1 V1.0-1.3, 2 V1.4-1.7, 3 V1.8+, **4 dpx faders v0.5** (default on a never-programmed unit; same motor pins as 2 and 3; four faders only; no Serial8 display traffic; DHCP button pin 41).
- Per-unit serial number at EEPROM 4200, serial command `serial SN1001` (set once; `serial force` overwrites). The bench unit is **SN1001**.
- Protocols: MIDI, QLab, Eos, DiGiCo, X32 / X Air, sACN, raw OSC. Calibration per fader (`calibrate all`). Serial CLI with one-letter shortcuts and echo. Motor test page at `/motor`.

## 3. Verified on hardware (second bench board, 192.168.1.130)
Full suite 132 pass, 0 fail; all six protocols 24 of 24 against **simulated** consoles (no real console tested yet); touch transmit for MIDI, OSC, sACN; settings and calibration survive a power cycle. A virgin-unit first boot (board 4, touch sensitivity 16) is **unverified**; only code-read.

## 4. How to work here
- Branch per change, version bump first (`VERSION` and the firmware `PATCH`/`SUBVERSION`), merge to `main` after hardware proof. Do not push or open PRs without the owner's go-ahead.
- **Flash with the IDE upload button.** `pio run -t upload` from an agent shell failed twice mid-programming on this board and left the unit unresponsive until a replug; the owner's IDE upload works. A debug build (`-D FADER_DEBUG=1`) must be rebuilt clean and must never be left on a unit.
- Tests: `tools/bench_test.py HOST [--motors --travel --calibrate --osc --sacn --serial PORT]`, `tools/bench_proto.py HOST` (all protocols; MIDI needs a venv with `mido` and `python-rtmidi`; `--touch` for the interactive MIDI test). Touch tests need a hand: they say a cue aloud. Run sACN tests over a wired link (Wi-Fi drops multicast).
- The repo sits on Google Drive; right after `rm -rf .pio/build` the first build can fail with "can't create ... No such file"; just rerun it.

## 5. Lessons that cost time
- QNEthernet `parsePacket()` returns -1 when nothing is waiting; a bare truth test replays the last packet forever (the page-change twitching).
- A mode left its UDP socket bound and blocked the next mode (QLab vs raw OSC on 53001); every module now has `stop()`.
- Default receive queue holds one packet; X32, QLab, DiGiCo and the page port now queue 16 and drain.
- Baselines for "nothing may move" tests must be taken after the faders settle, or the tester measures its own race.
- Factory reset keeps a valid stored board number, and touch sensitivity is chosen from it (virgin units used to get 128; the 0.5 board needs 16).

## 6. Open items
- 0.7.5 board profile: DHCP button on pin 40 (not 41), motor direction must be confirmed with `bench_test --motors` (the netlist shows all four channels inverted against 0.5), 4-fader cap, OLED on Wire2 (send in small chunks; a full frame blocks about 11 ms against the 4 ms loop limit), LED bus on pin 14 with a DMA-based library, I2C header J9 last (faders 5-8 pins 18/19 conflict is already removed for board 4).
- Tickets: #7 Web MIDI, #9 UI restyle, #10 mDNS, #12 MA-Net / WING research, #13 fader 1 jitter near zero (old board), #14 USB name and serial number. Art-Net ticket not filed.
- Eos: the first connection attempt can be abandoned by the unit and retried 5 s later; the test now allows one retry. Cause not proven.
