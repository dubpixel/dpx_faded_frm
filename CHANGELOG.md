# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Web manual page (`index.html`) for GitHub Pages.

### Changed
- README refreshed: X Air, raw OSC, serial commands and board option added; serial baud corrected to 115200; button notes corrected.
- Tester note updated to 1.12.6 (`doc/dpx_faders-TESTER-NOTE-1.12.6-v1.md`).

---

## [1.12.6] - 2026-11-28

### Fixed
- The web form's destination IP fallback is now 192.168.1.120, the same as the factory destination (it was 192.168.1.222, an old unit address).
- The motor test page and the serial `status` output show only four faders on the dpx faders v0.5 board.

### Changed
- Removed the unused upstream `TeensySACN` library from `platformio.ini` (the sACN driver is the local `lib/SACN`).
- Docs: EEPROM map (board values, serial number at 4200), AGENTS gotchas, tools README (use a wired link for sACN), and a refreshed briefing `agent_reference/dpx_faded_frm-single-board-BRIEFING-2026-11-28-v2.md`.
- Test tools: the Eos test allows the unit's one retry on its first connection.

---

## [1.12.5] - 2026-11-28

### Fixed
- Docs no longer send readers to dead or upstream-only pages: the Stage Hacks store link (404) is replaced by triangle-ears.com, and the "Releases" links in `FADER_X_README.md` now open this project's releases page. Credits to the upstream authors are unchanged. Fixed the typo "Tensy" in `README.md`.

---

## [1.12.4] - 2026-11-28

### Fixed
- The web page header "Readme" link pointed to the upstream stagehacks/FADER_X repository; it now opens this project, github.com/dubpixel/dpx_faded_frm.

### Added
- **Unit serial number**: 16 bytes at EEPROM 4200, kept across factory resets and version bumps. Serial commands: `serial` shows it, `serial SN1001` sets it once (refuses to overwrite), `serial force <text>` overwrites. Shown in `status`, and on the web page header as "SN ...". Letters, digits, `-` and `_`, up to 15 characters. No stored-layout change to existing settings, so updating does not factory reset the unit.

---

## [1.12.3] - 2026-11-28

### Changed
- **dpx faders v0.5 (board 4) is a four-fader board.** Faders 5 to 8 are always disabled and their pins are never configured (before, the firmware set up eight faders on every board and relied on a floating wiper reading above 4075 to disable the rest).
- **No Serial8 display traffic on the dpx board.** The label and touch messages for the upstream box's fader display now go out only on board 3 (V1.8+); board 4 skips them, saving loop time. Upstream boards 1 to 3 behave exactly as before.

---

## [1.12.2] - 2026-11-28

### Fixed
- A never-programmed unit got touch sensitivity 128 after the first factory reset (the original board 1 value) because the board number was still unset when the sensitivity was chosen. It is now decided after the board defaults to 4 (dpx faders v0.5), so a virgin unit gets 16, the value the 0.5 board needs. Found on the second bench board, whose form showed 128.

---

## [1.12.1] - 2026-11-28

### Added
- **Motherboard dropdown: "dpx faders v0.5"** (value 4), now the factory default. It uses the same motor pins and behavior as the upstream "V1.8+" board (3) that the 0.5 board always ran as, so nothing changes electrically; it gives the board its own name and leaves room for a later dpx board (the next dpx board gets its own entry). Existing units keep their stored value until a factory reset.

---

## [1.12.0] - 2026-11-28

### Changed
- Default static IP is 192.168.1.130 again, the upstream factory address (it was 192.168.1.222 in the dubpixel builds), so the manuals, the DHCP / static buttons and existing habits match. Applies to a factory reset, to the Static button (hold 5 s) and to the web form fallback. SUBVERSION is 12, so a unit running an older build is factory reset on first boot and comes up at .130. The destination (192.168.1.120:53000) and receive port (53001) are unchanged. The bench tools now default to .130.

---

## [1.11.6] - 2026-11-28

### Fixed
- A protocol mode left its UDP socket bound when you switched to another mode, so a later mode could fail to bind its port and silently receive nothing. Found on a second board: the default Receive Port 53001 is also the port QLab mode hard-codes, so after raw OSC mode had run, QLab mode never received a reply until a power cycle. Each of raw OSC, QLab, X32 / X Air and DiGiCo now has `stop()`, and `newSettings()` stops them all before starting the selected mode.
## [1.11.5] - 2026-11-28

### Added
- Serial CLI: one-letter shortcuts (`s` status, `x` stop, `h` help, `c` calibrate, `d` drive, `b` heartbeat; arguments work as before).
- Serial CLI: characters are echoed as you type and backspace works (the `> ` prompt shows with the first character). Previously only the finished line was echoed.

---

## [1.11.4] - 2026-11-28

### Added
- `tools/bench_proto.py`: receive tests for every console protocol in about 25 s. A mock console per protocol: X32 and X Air (OSC bursts), DiGiCo (dB values), QLab (JSON slider-level reply), Eos (TCP server with SLIP framing; also checks the unit's config announcement) and MIDI (USB CC, wrong-channel ignore, program-change page select; needs `mido` + `python-rtmidi`, skipped without them). Restores the unit's mode and ports afterward.
- `bench_test.py` prints a "Time per section" table so slow tests are easy to find.

---

## [1.11.3] - 2026-11-28

### Fixed
- X32, X Air, QLab, DiGiCo and the OSC page port lost messages that arrived close together: QNEthernet's UDP receive queue holds one packet by default and each module read one packet per loop pass. Each now sets a 16-packet receive queue and drains up to 16 packets per pass (raw OSC already did this). A console sending a burst of fader values now moves every fader.

---

## [1.11.2] - 2026-11-28

### Fixed
- OSC parser read past the end of the packet: a truncated message (address with no terminator, cut-off argument, unterminated string) was parsed from stale buffer bytes, and more than 6 type tags overran the parameter arrays. Every read is now bounds-checked against the packet length, and a malformed message becomes empty (address ""), which no handler matches. Valid messages parse exactly as before. Affects every OSC mode (QLab, Eos, X32, DiGiCo, raw OSC, page port).

---

## [1.11.1] - 2026-11-28

### Fixed
- Page-control port replayed the last received `/page` message on every loop pass: QNEthernet `parsePacket()` returns -1 when no packet is waiting and `Net::loop()` treated that as true. The stale packet was re-read forever, so a `/page 1` pinned the page and overrode page changes from any other source (raw OSC receive port, MIDI), and a steady `/page` stream cost CPU in the motor loop. This is probably the real cause of the page-change twitching blamed on the Companion flood. Also bounds-checks the packet size against the buffer.

---

## [1.11.0] - 2026-11-27

### Changed
- Integration build for the single board: raw OSC mode (1.10.0), per-fader calibration (1.9.0) and the mode, touch-lockout and repeated-page fixes in one build. SUBVERSION is 11, so a unit running an older build is factory reset on first boot. Calibration EEPROM 155-186 does not overlap raw OSC 190-210.

---

## [1.10.0] - 2026-11-23

### Added
- **OSC (raw) operation mode** (`OP_OSC = 12`, `RawOSC.h/.cpp`): a generic OSC mode for disguise d3, Companion, Max and the like. Receive: `<prefix>/N` moves fader channel N (float 0-1, or int 0-1023, or 0-255 when the send format is 0-255; a non-zero float wins). Transmit: touching a fader sends `<prefix>/N` to the OSC Destination IP and Port. `/page N` is also accepted on the Receive Port. Settings: receive and transmit enables, address prefix (default `/fader`), send format (float 0-1 / int 0-1023 / int 0-255). Ports use the existing **Receive Port** and **OSC Destination IP / Port** fields
  - EEPROM 190-210: rx, tx, format, page port (uint16 at 193), prefix (16 bytes at 195). Saving from another mode leaves them alone (marker field `ocp`, same approach as #2)
- **OSC page port is now editable** (was fixed at 29979): new "OSC Page Port" field; the page-control box on the main page also shows the live active page and the OSC / MIDI hook. Removed from the `/motor` page, where it was first added
- `SUBVERSION` 7 -> 10: units factory-reset on first boot of this firmware

### Changed
- `htmlBuf` 9000 -> 12000 bytes: the config page was already 8.3 KB in MIDI mode and the new panel would overflow it

---

## [1.8.6] - 2026-11-23

### Added
- `/motor` page shows the active fader page (1-4) and how to change it from another device: OSC `/page N` (integer 1-4) over UDP to the unit's own address on port 29979, or MIDI Program Change 1-4 on the configured channel, each with an enabled/disabled note. The status JSON gains `pg`, `po`, `pm`, `pc`. This makes the current page readable from outside (for example from Bitfocus Companion) where before it was write-only

---

## [1.8.4] - 2026-11-23

### Fixed
- Web form: the "missing session token" check in `applySettings()` now works (#3). `containsParam()` treats a field at the very start of the body as present (`i>=0`, was `i>0`), and the check tests for 0 (not found) instead of -1. Normal saves are unchanged; a request whose token field is missing or misnamed is no longer applied. Verified on a unit: misnamed token rejected, normal save applied, restore identical
- `.gitignore`: removed the stale `src/FADER_X_VS/FADER_X_README.md` entry (#6)

---

## [1.8.3] - 2026-11-23

### Fixed
- Saving the web UI form in a non-sACN mode no longer turns the sACN RX/TX flags off (#2). The sACN panel now carries a hidden `scp` marker, and `applySettings()` only writes EEPROM 151/152 when it is present. Verified on a unit: RX on -> switch to MIDI -> re-save -> switch back to sACN, RX still on (before the fix it was zeroed)

---

## [1.8.2] - 2026-11-23

### Added
- Optional debug logging (off by default): build with `-D FADER_DEBUG=1` to print every fader mode change, every `setFaderTarget()` call, the motor-test hand-back, touch-driven target writes and each `newSettings()` to serial, with timestamps. Used to investigate a fader snapping back to its old target after a `/motor` drive (not reproducible after a power cycle and reflash)

## [1.8.8] - 2026-11-23

### Fixed
- After saving settings the unit ran sACN mode (11) instead of the stored mode until power-cycled. `newSettings()` set `globalMode = 11` to trigger the startup dance, which was valid before 11 became `OP_sACN`; it now uses `OP_Dance`. Affects every mode (the configured protocol did not run after a save), explains faders being pulled back to a cached sACN value after a motor-test drive, and unblocks modes numbered above 11

## [1.8.9] - 2026-11-23

### Fixed
- Faders wiggled, stopped short of their target and flipped into Touch mode after any motor move. The motor's own motion and coasting was detected as a finger, and touch handling then overwrote the target with the current position, cancelling the move. Touch detection is now ignored for 250 ms after the motor last drove (and the wiper is tracked during that window). Measured on a unit with a single OSC command and transmit off: 6-14 direction reversals and 9-14 Touch samples per move before; see the changelog entry for the measured result after

## [1.8.11] - 2026-11-27

### Fixed
- A controller that repeatedly sends the same page (OSC `/page N` or MIDI Program Change) no longer makes the unit redo the channel update each time. `changePage()` returns immediately when already on that page. Measured on a unit with something sending `/page 1` 50-120 times a second: with the stream reaching the unit, single moves showed up to 12 direction reversals, settled in up to 1.5 s and the unit answered about 121 status polls per move; with the stream ignored, 0-3 reversals, 0.5 s and about 290 polls
## [1.9.0] - 2026-11-23

### Added
- **Per-fader wiper calibration** (addresses #5). Each fader now maps its own raw end-stop readings to 0..1023 instead of the fixed 300..3900; ranges are stored in EEPROM 155-186 (default 300/3900)
  - `Calibrate.ino`: non-blocking procedure that drives a fader gently (PWM 120) into each end stop, detects the stall, and stores the min/max. Calibrates enabled faders one at a time; disabled faders are refused; a bad span (<1500 counts) or a missing end stop is reported and nothing is saved. Uses the motor-test override, so the deadman and 3 s cap still apply
  - Serial: `calibrate <1-8|all>`, `calibrate show`, `calibrate reset <1-8|all>`; `stop` aborts; `status` shows each fader's range
  - `/motor` page: per-fader Cal button, Calibrate all, Stop calibration, live ranges and progress message; JSON gains `cal`, `msg`, `cn`, `cx`
- `tools/bench_test.py --calibrate` (and a GUI group): runs the calibration and verifies stored ranges, that both ends read ~0 and ~1023, and no Touch latch. **It writes to the unit's EEPROM.** `mock_device.py` models calibration
- `SUBVERSION` 7 -> 8: units factory-reset on first boot of this firmware
## [1.8.7] - 2026-11-23

### Added
- **OSC (raw) test suite** (`tools/bench_osc.py`; `bench_test.py HOST --osc`, also a GUI group). For firmware 1.10.0+: switches the unit to OSC (raw) mode through its form and checks receive (float 0/1/0.5/0 and ints 1023/0/512), six kinds of bad address and a truncated message are ignored, receive off still allows `/page`, prefix change (including the invalid-prefix fallback), Receive Port change, and `/page` on the page port, on the receive port, out-of-range, and after changing the page port. `--osc-touch` adds an interactive transmit-on-touch check (a human moves a fader). Always restores the original mode, ports and page port
- `mock_device.py` simulates raw OSC mode, the network and page-port fields, pages, and UDP listeners that re-bind when a port changes

### Fixed
- `mock_device.py` UDP reader handled about 20 packets a second and fell behind the tester; it now waits on all sockets and drains them

---

## [1.8.5] - 2026-11-23

### Added
- **Full sACN test suite** (`tools/bench_sacn.py`, run with `bench_test.py HOST --sacn` or the GUI sACN group). Switches the unit to sACN mode through its web form, then checks: receive levels (0/255/128/0), bad packets ignored (wrong universe, bad ACN id, truncated), universe setting change; transmit keepalive stream (valid E1.31, universe, priority, source name `FADER_X`, stable `FDRX`+MAC CID, sequence +1, ~800 ms cadence, priority and universe changes on the wire); receive and transmit together. `--sacn-touch` adds an interactive touch-to-transmit check. The unit's original mode and settings are always restored and compared
- `tools/unit_config.py`: scrape and re-post the unit's settings form the way a browser does (whole form, token first)
- `mock_device.py` simulates the settings form, `/apply`, op mode, sACN settings and an sACN transmitter

### Fixed
- `bench_test.py` run as a script loaded itself a second time when `bench_sacn.py` imported it, so sACN results were missing from the summary and exit code
## [1.8.10] - 2026-11-25

### Added
- `agent_reference/dpx_faded_frm-single-board-BRIEFING-2026-11-25-v1.md`: briefing for an agent resuming firmware work on the single-board dpx_faded hardware (hardware status and rev 1.0 plan, owner's stated direction before the modular v2 design, branch map, open issues, measured facts, bench setup, lessons, working agreements)

---

## [1.8.1] - 2026-11-23

### Fixed
- Web UI destination-IP fallback (used when the field isn't a valid address) is now `192.168.1.222`, on the same subnet as the other defaults; it was `10.0.10.120` (#4). The factory-reset destination is unchanged (`192.168.1.120`)

---

## [1.8.0] - 2026-11-23

### Added
- `tools/bench_gui.py`: local web GUI for the bench harness (localhost only). Live fader bars with hold-to-drive buttons, one-click test groups, live results table, Emergency stop, copy/download report. Reuses `bench_test.py`, so GUI and CLI run the same tests
- `bench_test.py`: result listeners and an abort flag (used by the GUI; CLI behavior unchanged)
- `bench_test.py`: waits for faders to settle before the at-rest checks; new check that fails if a fader is latched in Touch mode at rest, and an info line when a wiper reads outside the firmware's 300..3900 calibration range

---

## [1.7.2] - 2026-11-23

### Fixed
- Serial CLI gave no feedback on some serial monitors: typed lines are now echoed (`> status`), a line runs after 400 ms of silence for monitors that send no newline, and an unknown command prints the full command list. A hint about `help` is printed at boot

---

## [1.7.1] - 2026-11-23

### Added
- `tools/bench_test.py`: PC-side bench test harness (web pages and JSON, steady positions, motor polarity, deadman cut-out, disabled-fader lockout, full travel, sACN receive, serial commands)
- `tools/mock_device.py`: simulated unit so the harness can be verified without hardware
- `tools/README.md`

---

## [1.7.0] - 2026-11-23

### Added
- **Serial command line** (`SerialCLI.ino`, 115200 baud, line-based, non-blocking):
  - `status` dumps firmware version, uptime, op mode/page/board revision, link, IP/subnet/gateway/DHCP-or-static, destination, MAC, sACN settings (in sACN mode), and per-fader channel/position/raw/state/motor pins
  - `heartbeat on|off` prints a one-line status every 10 s (off at boot; revives the previously commented-out `serialHeartbeat()`)
  - `drive <1-8> <A|B> <speed 0-255> [ms]` and `stop` run a motor via `Fader::testDrive()` with the same safety limits as the `/motor` page (deadman, 3 s cap, disabled faders refused)
  - `help` lists commands
- `SUBVERSION` 6 -> 7: units factory-reset on first boot of this firmware (re-set motherboard revision afterward)

---

## [1.6.0] - 2026-11-23

### Added
- **Motor test page** at `/motor` (linked from the config page header): hold a Drive A / Drive B button to run a fader's motor at a chosen PWM speed, with live position, the motor pin pair in use, board revision, and per-fader state. Disabled faders (no wiper detected) are locked out
  - Safety: each command runs the motor for only 300 ms (deadman, page re-sends every 150 ms), output cuts after 3 s of continuous drive, and the fader resumes normal behavior at its current position afterward
  - `GET /motor?st=1` returns JSON status; `GET /motor?f=N&d=0|1|2&s=0-255` drives fader N (0-7)
- `Fader::testDrive()` override (bypasses the Rest/Touch/Motor state machine while a test is active)
- `SUBVERSION` 5 -> 6: units factory-reset on first boot of this firmware (re-set motherboard revision afterward)

---

## [1.5.0] - 2026-11-23

### Changed
- Default static IP is now `192.168.1.222` (was `192.168.1.130`); default gateway is `192.168.1.1` (was `10.0.10.1`, which was outside the subnet). Applies to factory reset, the 5 s static-reset button hold, and the web UI's invalid-entry fallbacks
- `SUBVERSION` 4 -> 5: **existing units factory-reset on first boot of this firmware**, wiping stored settings so the new defaults apply

### Fixed
- Docs listed `10.0.10.130` as the default IP; the actual factory default was `192.168.1.130`
- Web UI factory-reset confirmation page showed the old admin IP (`192.168.1.130`); now `192.168.1.222`

---

## [1.4.1] - 2026-11-02

### Fixed
- PlatformIO build failure (`Fader.h: No such file or directory`) in `lib/SACN/`: added `-I src` to `build_flags` in `src/FADER_X_VS/platformio.ini`

### Added
- Root `AGENTS.md` (dpx Agent Workflow v1d6, with project-specific block) and `CLAUDE.md` pointer
- `VERSION` file (1.4.0)
- Self-hosted GitHub Pages theme (`_layouts/`, `_sass/`, `_includes/`, `assets/`); favicons in `images/`

### Changed
- `_config.yml`: dropped `remote_theme`/`theme`/`jekyll-remote-theme`; added kramdown `typographic_syms` so README comments don't render on Pages

### Removed
- `.github/AGENTS.md` (stale generic copy, superseded by root `AGENTS.md`)
- `README_TEMPLATE_slim_v3.md` (unused template copy)

---

## [1.4.0] - 2026-03-18

### Added
- **`OP_sACN = 11`** — new E1.31 sACN operation mode
  - Native QNEthernet implementation (`lib/SACN/`) — no dependency on `TeensySACN` / `NativeEthernetUdp`
  - **RX**: joins multicast `239.255.0.<universe>` on UDP port 5568; validates ACN Packet Identifier, universe, and preamble before accepting data; holds fader position until first valid packet received (`rxHasData` guard)
  - **TX**: custom 638-byte E1.31 packet builder; device CID derived from Teensy MAC (stable across reboots); 800 ms keepalive
  - **Behavior matrix** — derived from two independent EEPROM flags, no extra setting:
    - RX on / TX on → bidirectional HTP/LTP: touch fires TX, release snaps motor back to last RX value
    - RX on / TX off → pure slave: sACN drives motors continuously
    - RX off / TX on → pure output: touch fires TX, keepalive maintains stream
  - Web UI: sACN settings panel (RX/TX enable checkboxes, universe, priority) visible only when mode = 11
  - EEPROM addresses 151–154: `sacnRxEnable`, `sacnTxEnable`, `sacnUniverse`, `sacnPriority`
  - Factory reset defaults: RX on, TX off, universe 1, priority 100
- **`lib/SACN/`** — SACN driver promoted to local PlatformIO library with `library.json`

### Changed
- `FADER_X.ino` `loop()`: `OP_sACN` dispatch inserted **before** `>=OP_Dance` catch-all (required because 11 > 10)
- `SACN::touchEvent()` guards `channel` bounds (1–512) before writing `txBuffer`
- `lastKeepalive` typed as `unsigned long` (was `long`) — correct for `millis()` rollover arithmetic

---

## [1.3.2] - (prior)

### Added
- Initial release
- Core functionality: MIDI, QLab, ETC Eos, X32/M32, DiGiCo, Dance modes

---

## Version Guidelines

### Semantic Versioning (MAJOR.MINOR.PATCH)

- **MAJOR**: Breaking changes, incompatible API modifications
- **MINOR**: New features, backwards-compatible additions
- **PATCH**: Bug fixes, documentation updates, typos

### Change Categories

- **Added**: New features or capabilities
- **Changed**: Changes to existing functionality
- **Deprecated**: Features marked for future removal (still working)
- **Removed**: Removed features or functionality
- **Fixed**: Bug fixes
- **Security**: Security patches or vulnerability fixes

### Example Entry Format

```markdown
## [1.2.0] - 2026-03-15

### Added
- New authentication system with JWT tokens
- Export functionality for CSV and JSON formats
- Dark mode toggle in user preferences

### Changed
- Improved database query performance by 40%
- Updated UI library from v2.1 to v3.0

### Fixed
- Fixed memory leak in background worker process
- Corrected timezone handling in date picker component

### Security
- Patched XSS vulnerability in user input validation
```

### Version Comparison Links

Add these at the bottom of the file (replace with your repo owner/name):

```markdown
[Unreleased]: https://github.com/owner/repo/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/owner/repo/releases/tag/v0.1.0
```

---

## Tips for Maintaining This Changelog

1. **Update as you work**: Add entries when making changes, not at release time
2. **Keep it scannable**: Use clear, concise descriptions
3. **Link to issues/PRs**: Include `(#123)` references when relevant
4. **Date format**: Use ISO 8601 (YYYY-MM-DD)
5. **Group by type**: Keep all Added items together, all Fixed items together, etc.
6. **User perspective**: Write what changed for users, not implementation details
7. **Unreleased section**: Keep active changes here, move to version section on release
