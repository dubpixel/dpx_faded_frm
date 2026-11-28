# dpx_faded_frm: single-board firmware briefing (v1, 2026-11-25)

> **Superseded 2026-11-28.** This is the 1.8-era briefing and is kept as history. The default IP is now **192.168.1.130** (this file says 192.168.1.222 because that was true then). Read `dpx_faded_frm-single-board-BRIEFING-2026-11-28-v2.md` instead.

For an agent picking up firmware work on the single-board dpx_faded hardware. It describes the state between two things: the stock FADER_X board this fork started from, and the future highly modular (v2) design. Written at the end of a long working session; where something was measured it says so, and where it was only read from code or docs it says that too. If this file and the owner disagree, the owner wins. If this file and the Notion pages disagree, Notion wins.

## Resume point (2026-11-27)

The bench unit runs `feature/osc-raw-mode` at ff4858a (1.10.0 plus the 1.8.8, 1.8.9 and 1.8.11 fixes). Calibration (`feature/fader-calibration`) was written and passes on the simulated unit but was never flashed or run on the real unit and is not in that build. First job: make `integration/single-board` from `feature/osc-raw-mode`, merge calibration (expect conflicts in `Fader.cpp`, `WebServer.ino`, `MotorPage.h`, `SerialCLI.ino`, `reset.ino`, `FADER_X.ino`, `CHANGELOG.md`), flash, run `calibrate all`, then `tools/bench_test.py 192.168.1.222 --calibrate`. Settings left on the unit: min speed 70, scale 10, receive port 9000, OSC destination 192.168.1.220:9001 (factory: 53001, 192.168.1.120:53000).

## 0. Read these first, in order

1. This file.
2. `AGENTS.md` in this repo (workflow rules: branch before changes, semver bump first, changelog, README edits need the owner's confirmation, log issues instead of fixing mid-session).
3. `FADER_X_CONTEXT.md` (architecture, EEPROM map, how to add a protocol).
4. The hardware docs in the sibling repo, path `/Users/yourmom/Library/CloudStorage/GoogleDrive-i@dubpixel.tv/My Drive/_.DUBPIXEL/_...CIRCUIT_PROJECTS/DPX_FADED/agent_reference/`: `dpx_faded-HANDOFF-v1.md`, `dpx_faded_rev1.0-spec-v1.md` (section 9 is the firmware compatibility analysis), `dpx_faded-SESSION-NOTES-2026-11-17-v1.md`. The v2 architecture is `dpx_faded_v2-architecture-v4.md` (parked; do not work on it unless asked).

## 1. The three layers (do not mix them up)

| Layer | What it is | Status |
|---|---|---|
| Stock FADER_X | Stage Hacks' FADER_4 / FADER_8 motorized fader controller, Teensy 4.1. Upstream is abandoned. | Where this fork started (`946862b`). |
| **Single board (this document)** | dpx_faded: one PCB, Teensy 4.1, 4x TC118S motor drivers, **4 faders**, RJ45. Remade in KiCad from the 1.8 board revision. | Rev 0.5 fabbed and on the bench; 0.7.5 is the latest fab-release schematic (no PoE); rev 1.0 is the planned next spin. |
| v2 | RP2040 node per fader over CAN, backplane, 4 to 16 channels. | Parked. Pre-schematic. |

Two different "revision" numbers exist. Do not confuse them:

- **Hardware revision** (0.5, 0.6, 0.7.0, 0.7.5, 1.0): the PCB. One number for board, schematic, PDF and repo (owner's rule, 2026-11-02).
- **Firmware "motherboard revision" byte** (EEPROM 21, values 1, 2, 3; shown in the web UI as "V1.8+" for 3): which stock FADER_X pin table the firmware uses. The dpx_faded 0.5 board runs on **3** and the motors behave consistently there (measured, see section 5). There is **no profile for the dpx board yet**; it is squeezed into revision 3 with a compile-time hack (`DHCP_BUTTON 41`). A real `dpx_faders` profile is the first firmware job the hardware docs call for (section 6, item 1).

## 2. Where the hardware is, and where it is going

Source: the DPX_FADED docs above. Not re-verified here.

- **Rev 0.5 (the three bench units):** Teensy 4.1, 4x TC118S, 4 faders (X32 / APAI-style footprint), wipers on Teensy 23, 22, 21, 20 (A9..A6), motors on pins 0-7, buttons on 33 and 41 (the 0.5 board mis-pinned the DHCP button to 41 where stock used 40), no touch pins (firmware touch is wiper deflection only), status LED 13.
- **Rev 1.0 (next spin, still a single board):** PoE+ and 15V USB-C PD power, Bourns PSL01 fader headers, touch sense, WS2812 indicator connector, an **I2C OLED header**, buttons moved to the board edge as a small UI (planned use: an IP setup menu), CAN3 pins reserved, and an **I2C sub-board header** (a top board with an 8-channel ADC for joysticks, a bottom board with a GPIO expander for 8 keys). The spec is explicit: "Not the v2 node/CAN architecture".
- **Intermediate position:** rev 1.0 is the single board with hooks (I2C bus, OLED, sub-board header, CAN pins) that let the owner grow toward modular without committing to v2's per-fader RP2040 nodes. Motorized fader wipers stay on native analog pins (servo latency rules out I2C for them).
- **Pin plan for the new features** (draft, not final, spec section 9.6): `Wire2` on **pins 24/25** for OLED / ADC / GPIO expander / touch IC (free at firmware revision 3); WS2812 on pin 14; CAN3 on 30/31; GPIO-expander interrupt on 11; touch IC interrupt on 41; Serial8 pins 34/35 left alone. Motors 5-8 and wipers 8-5 pins are reserved so an 8-fader build stays possible.
- **Known hardware fact for firmware:** on the prototypes, motor channels 2 and 4 were wired reversed on purpose to match the stock revision 3 table (confirmed by the owner on three units).

## 3. Where the owner wants to take the single board first

Collected from this session (the owner's words are paraphrased; quotes are short and exact). This is the order of intent, not a committed schedule.

1. **Make the stock firmware fit the board properly.** The owner asked why there is no motherboard revision for the board "bc the pin issue and such". Wanted: a dpx_faders profile (4 faders, correct button pins, motor polarity, no stagehacks display traffic on Serial8, screen enable, sane motor defaults).
2. **Ease of setting and finding the IP.** Default static IP is now 192.168.1.222 ("an ip i can actually reach"). Wanted next: mDNS with an editable hostname defaulting to a MAC-derived name (ticket #10), and an **I2C OLED** like the one in the TNG_LED_MGK_Firmware boxes. The screen was to be explored, not implemented, at first; on rev 1.0 the spec says it only needs to update while the IP is being set. The owner said he can change pins on the 8-fader version.
3. **Do not preserve compatibility with dead upstream.** "at a certain point idc if my firmware is backwards compatible bc theyve abandoned the project", and "ai could easily port for another user". So centralize pins in one header (like `bsp.h` in TNG_LED_MGK_Firmware) so a port is easy.
4. **Protocols.** sACN is new and was tested hard. The other modes (MIDI, QLab, ETC Eos, X32/M32, X Air, DiGiCo) existed before and must keep working: "the other stuff worked before it should still work, sacn is new". New asks: a **raw OSC mode** usable directly from disguise d3 and Bitfocus Companion (built, see section 4), possibly **Art-Net** (not in the firmware at all today), **Web MIDI** (ticket #7), and a possible proper **DIN MIDI port** on a future board (open question; a 5-pin DIN needs two sockets, an opto-isolator on the input and a spare serial port; Serial8 at 31250 baud is already opened by the firmware at revision 3).
5. **Companion control.** A Companion button that changes the fader bank's page: works today by sending OSC `/page N` (integer 1-4, UDP) to the unit; a Companion instance exists at 192.168.1.236 (web UI on port 8000, seen answering, never driven by the agent). The unit cannot report its page over OSC; the `/motor?st=1` JSON now has it.
6. **Smooth motion.** "the page changes are just slammin shit around". Measured and partly fixed (section 7). The factory defaults (min speed 100, scale 3) are too aggressive for this hardware; 70 and 10 were measured as calm.
7. **UI and tooling polish.** Restyle the web pages to the "gold manual theme" (ticket #9: "just better than whats there"); serial command shortcuts and local echo (ticket #8); a proper test GUI (done); testing "properly" with real packets (done for sACN, mostly for OSC).
8. **Stated context:** "its not showtime", "we are at the farm": the bench units can be flashed, reconfigured and driven by tests freely. Still restore the unit's settings after a test.

## 4. Firmware state: what exists and where it lives

Nothing is pushed to GitHub. All branches are local in `DPX_FADED_FRM`. `main` is 1.8.1. Branches are stacked; the owner has not merged the later ones.

| Branch | Version | What it adds | Stacked on |
|---|---|---|---|
| `main` | 1.8.1 | sACN lib fix (pio include path), dpx template docs, default IP 192.168.1.222, `/motor` test page, serial CLI (status, heartbeat, drive, stop; echo, idle-run), bench harness + GUI (`tools/`), destination-IP fallback fix | initial |
| `fix/motor-test-snapback` | 1.8.2 | optional `-D FADER_DEBUG=1` logging (clean the build dir first) | main |
| `fix/sacn-flags-zeroed` | 1.8.3 | saving the form in a non-sACN mode no longer zeroes sACN RX/TX (issue #2) | snapback |
| `fix/small-issues-3-6` | 1.8.4 | session-token check works (#3), stale .gitignore line (#6) | sacn-flags |
| `feature/page-control-info` | 1.8.6 | page info on `/motor` page (later moved) | small-issues |
| **`fix/mode-after-settings-save`** | 1.8.8 | **important**: after any settings save the unit ran sACN (mode 11) until power-cycled (issue #11) | main |
| **`fix/self-touch-after-motor`** | 1.8.9 | motor motion no longer detected as a finger (250 ms lockout) | main |
| **`feature/osc-raw-mode`** | 1.10.0 | raw OSC mode (op 12), editable OSC page port, page info on the **main** page, `htmlBuf` 12000, plus the two fixes above cherry-picked, a deeper UDP receive queue, optional debug log | page-control-info |
| `feature/fader-calibration` | 1.9.0 | per-fader wiper calibration (EEPROM 155-186), `calibrate` serial command, `/motor` page controls. **Never flashed or tested on a unit** | main |
| `feature/bench-sacn-full` | 1.8.5 | full sACN test suite, `tools/unit_config.py`, mock form support | main |
| `feature/bench-osc` | 1.8.7 | OSC raw test suite `tools/bench_osc.py`, mock OSC support | bench-sacn-full |
| `docs/agent-briefing` | 1.8.10 | this file | main |

Older stepping-stone branches (`feature/add-sacn`, `feature/ip-setup-ux`, `feature/motor-test-page`, `feature/serial-cli`, `feature/bench-gui`, `feature/bench-test-tool`, `fix/pio-lib-include`, `fix/serial-cli-usability`, `fix/destination-fallback-ip`) are all contained in `main` or in the branches above.

Operation modes: 1 MIDI, 2 MIDI no motor, 3 QLab, 6 Eos, 7 DiGiCo, 8 X32, 9 X Air, 10 Dance, 11 sACN, **12 OSC (raw)**. Any new mode must be dispatched in `loop()` before the `>= OP_Dance` catch-all (11 and 12 are above 10).

Raw OSC (branch `feature/osc-raw-mode`): receive `<prefix>/N` (N = fader channel; float 0-1 or int 0-1023, 0-255 when the send format is 0-255; a non-zero float wins because the OSC helper returns 0 for a wrong-typed read); transmit `<prefix>/N` on touch to the OSC Destination IP and Port; `/page N` accepted on the Receive Port too. Ports use the existing web fields: **Receive Port** (EEPROM 46), **OSC Destination IP/Port**. The OSC page port (was fixed 29979) is editable, EEPROM 193. Extra EEPROM: 190 rx, 191 tx, 192 format, 193-194 page port, 195-210 prefix. Next free EEPROM: 211 on that branch (155-186 is taken on the calibration branch).

Open GitHub issues (all still open because nothing was merged or pushed):

| # | Topic | State |
|---|---|---|
| 1 | Touch latch when wiper below calibrated floor | partly mitigated by 1.8.9; real fix is calibration |
| 2 | sACN flags zeroed | fixed on `fix/sacn-flags-zeroed`, verified on a unit |
| 3 | session token check | fixed on `fix/small-issues-3-6`, verified on a unit |
| 4 | destination fallback IP | fixed on `fix/destination-fallback-ip` (merged in main) as `192.168.1.222`; factory-reset destination is still 192.168.1.120 |
| 5 | wipers below 300 floor | calibration branch, not tested on a unit |
| 6 | stale .gitignore | fixed on `fix/small-issues-3-6` |
| 7 | Web MIDI | ticket only (browsers likely need localhost or HTTPS, so the bench GUI is the natural home; unverified) |
| 8 | single-key serial shortcuts | ticket only |
| 9 | gold manual theme UI | ticket only (clarified by the owner) |
| 10 | mDNS | ticket only; QNEthernet ships an mDNS responder (headers read, not built) |
| 11 | running mode after a save | fixed on `fix/mode-after-settings-save`, verified on a unit |

## 5. Measured hardware facts (bench, 2026-11-23, firmware 1.10.0, board revision 3)

- Faders 1-4 are enabled; faders 5-8 read raw 4094-4095 at boot and are disabled (the firmware disables any fader above 4075). The motor-test lockout refuses disabled faders; on this board pins 24/25 are shared with other functions.
- Motors respond on pins A/B as `1/0, 2/3, 5/4, 6/7` for faders 1-4 (revision 3 table) and all four move the same direction for "A" (A raises position). So **revision 3 is the right pin table** for the 0.5 board. An earlier note in this project that said to use revision 1 was wrong and was corrected.
- Wiper raw readings at the bottom of travel: about 126 to 280 and they drift (fader 1 reads lowest, about 125-150). The firmware assumes 300 is zero, so positions go negative (about -28 to -50) and trimmed output hides it. The top end reads about 4040-4044. This is issue #5.
- Motors are fast: at min speed 100 and scale 3, a full-travel move takes about 0.2 s.
- Serial: Teensy USB serial at 115200 on `/dev/cu.usbmodemFX000001` (device name can change after a reflash).

## 6. Suggested next work, in order

1. **dpx_faders board profile** (motherboard revision 4 or a profile object): 4 faders, button pins at runtime (not compile-time), no Serial8 display traffic, screen enable, gentler motor defaults (measured: min speed 70, scale 10), calibration defaults. This is also item 6 in the DPX_FADED session notes.
2. **Calibrate on hardware**: flash `feature/fader-calibration`, run `calibrate all`, compare ranges. Expected to fix fader 1's bottom-end jiggle (issue #5, #1). Then merge it onto the OSC branch.
3. **Finish the OSC test suite on the unit** (re-run after the page flood sender is stopped; as of 2026-11-27 44 of 47 pass, and the two `/page` failures are the flood; the third is the truncated message: `OSCMessage` parses past the packet length, so stale buffer bytes can complete a truncated message). Receive, prefix and port changes pass. Still failing on the last run: the "bad addresses are ignored" group (faders drifted more than the tolerance while parked, likely the fader 1 jiggle) and `/page` on the raw receive port (worked in the debug build, failed in the normal build; cause unknown). The interactive touch-to-transmit check has never run (`--osc-touch`, a person must move a fader).
4. **Merge the fixes**: 1.8.8 and 1.8.9 matter most (they change what every mode does). The owner should decide the merge order; the OSC branch already contains both.
5. mDNS (#10), then the OLED / IP menu (see section 3, item 2), single-key serial (#8), the gold UI (#9), Web MIDI (#7), Art-Net (new ticket needed), the DIN MIDI decision.
6. Move the sACN receive path to a deeper UDP queue and a drain loop like raw OSC (not done; sACN is single-source and has not shown loss).

## 7. Lessons from this session (so they are not rediscovered)

- **Mode 11 collision (issue #11).** Stock FADER_X used the literal 11 in `newSettings()` to mean "run the startup dance" because any value `>= OP_Dance (10)` did that. sACN then became mode 11, so after every settings save the unit ran sACN until a power cycle. This explained an earlier "drive snaps back to 0" report, a failing OSC test, and could silently disable any configured mode. Fixed with `globalMode = OP_Dance`.
- **Self-induced touch.** The motor's own movement was read as a finger; touch handling then overwrote the target with the current position and cancelled the move (faders stopped at 934 instead of 1023, 276 instead of 0). Measured before: 6-14 direction reversals and 9-14 false Touch samples per move; after the 250 ms lockout: 0 Touch samples and moves settle in 0.2 to 0.6 s.
- **UDP receive queue.** `EthernetUDP` holds one packet by default. A burst of four messages (one per fader) lost three. `setReceiveQueueCapacity(16)` plus draining up to 16 packets per loop pass fixed raw OSC.
- **Config page size.** `htmlBuf` was 9000 bytes and the page was already 8.3 KB in MIDI mode (8925 bytes after the OSC additions). It is 12000 now. Check `curl / | wc -c` after adding panels.
- **Form saves.** The firmware writes 0 for any checkbox missing from a POST. Panels that only render in one mode need a hidden marker field (`scp` for sACN, `ocp` for OSC) so a save from another mode does not zero their flags. Partial POSTs are unsafe; always resubmit the whole form with the token first (`tools/unit_config.py` does this).
- **Debug builds can twitch.** A `-D FADER_DEBUG=1` build prints to serial on every mode change; with nothing reading the port the page change measured 27 and 47 direction reversals versus 2 to 7 on a normal build at the gentler speeds. Plausible cause: blocked serial writes. Not proven. Flash a normal build before judging motion.
- **PlatformIO caches.** Changing only `PLATFORMIO_BUILD_FLAGS` does not rebuild unchanged files. `rm -rf .pio/build` first, then confirm with `strings .pio/build/teensy41/firmware.elf | grep <debug string>`.
- **.ino converter.** PlatformIO scans `.ino` text for function prototypes; JavaScript with `function` lines inside a raw string breaks the build. Web page scripts live in `MotorPage.h`.
- **Page flood (2026-11-27).** Something on the bench network sent OSC `/page 1` to the unit's page port 49 to 120 times a second even with nothing else running (the Mac was ruled out; the sender was the Companion instance at 192.168.1.236: the flood stopped when the owner turned Companion off on 2026-11-27, though which button or trigger repeated `/page 1` is unknown). Every repeat redid the channel update (and, at board revision 3, the Serial8 label traffic), so single moves showed up to 12 direction reversals and settled slowly; with "Use OSC" off the same moves were clean. Found by printing inside `changePage()` and by switching "Use OSC" and "Use MIDI" off one at a time. Fixed in firmware by ignoring a page change to the current page (`fix/ignore-repeated-page-change`, 1.8.11, also on `feature/osc-raw-mode`); the sender itself still needs to be stopped, and while it runs any other `/page N` is flipped back within milliseconds, which makes the raw-port `/page` tests in the OSC suite fail. Heisenbug warning: adding a `Serial.printf` inside `changePage()` hid the revert; use a silent recorder or toggle settings to isolate.
- **Speed settings.** Speed = min(MinSpeed + distance / SpeedScale, 255). Measured on fader 2 top to bottom: 100/3 = 0.20 s and 10 reversals; 70/10 = 0.42 s and 2; 60/20 = 0.78 s and 0. Below roughly 60 the motors can stall.

## 8. Bench setup and how to drive it

- Unit: static IP **192.168.1.222**, mask 255.255.255.0, gateway 192.168.1.1. The Mac is 192.168.1.220. Companion instance: 192.168.1.236 (web UI :8000). The unit may be powered off between sessions.
- Flash: `cd src/FADER_X_VS && ~/.platformio/penv/bin/pio run -t upload`. It once hung waiting for the Teensy's Program button; run it with a time limit and ask the owner to press the button if it times out. Flashing a build with a different `SUBVERSION` factory-resets the unit to defaults (MIDI mode, 192.168.1.222, board revision 3). Saved hexes: `~/Downloads/dpx_faded_frm_hex/` (includes the stock-era builds from `946862b` and `e3af6be`).
- Version numbers in firmware: `MAJOR`, `SUBVERSION`, `PATCH` defines in `FADER_X.ino` (the web page shows them as `Version M.S.P`). The repo `VERSION` file can differ because tools-only changes bump only `VERSION`.
- Test tools (on `main` and the bench branches): `tools/bench_test.py HOST [--motors] [--travel] [--calibrate] [--sacn] [--osc] [--serial PORT]`, `tools/bench_gui.py` (local web GUI), `tools/mock_device.py` (simulated unit so the harness can be checked without hardware), `tools/unit_config.py` (scrape and re-post the settings form). Tools only need the Python standard library (`pyserial` for serial tests). The sACN and OSC suites switch the unit's mode and restore it; read `tools/README.md`. Port 8765 on the Mac belongs to an unrelated project (`cardbless-gui.py`); the GUI was run on 8766.
- Serial CLI: `help`, `status`, `heartbeat on|off`, `drive <1-8> <A|B> <speed> [ms]`, `stop`; the calibrate commands exist only on the calibration branch.
- Raw OSC test sender example: UDP to `192.168.1.222:<receive port>` with address `/fader/N`, one float argument 0 to 1. Page change: `/page` with one int 1-4 to port 29979 (or the Receive Port in raw OSC mode).

## 9. Working agreements

- Follow `AGENTS.md`. One branch per logical change, semver bump as its own commit first, changelog entry, tag the bump, no direct work on `main`.
- **No attribution lines** (no `Co-Authored-By`, no "Generated with" text) in commits, PRs or issues. The owner asked for this explicitly.
- **README changes need the owner's confirmation** before committing (`AGENTS.md` section 6). There is an unresolved report that a README link "takes me to the wrong webpage"; the owner did not say which link. Suspects: the leftover "Built With" badges (Angular, React, Vue and others) and an acknowledgements link labeled "sparks-alec". Ask first.
- Log ideas and bugs as GitHub issues instead of fixing mid-session, unless the owner says "fix it". Do not claim unverified things as fact; look it up or say so.
- The owner works in the broadcast and live-event world and works on this between gigs. Lead with the answer, keep it short. Documents: no em dashes, versioned filenames.
- Do not touch the stagehacks-derived behavior of the other protocols unprompted.

## 10. Do not

- Do not start v2 (RP2040 nodes, CAN backplane) work unless asked.
- Do not push, merge to `main`, or rewrite history (older commits carry a `Co-Authored-By` line; the owner chose not to rewrite them) without being asked.
- Do not leave the bench unit in a debug build or with test settings; restore its mode and speed settings (currently min speed 70, scale 10 were left applied after tests).
- Do not edit the hardware repo (`DPX_FADED`) from here; that repo has its own rules (no unprompted commits, KiCad closed for schematic edits).
