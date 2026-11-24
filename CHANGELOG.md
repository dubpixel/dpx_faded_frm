# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

---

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
