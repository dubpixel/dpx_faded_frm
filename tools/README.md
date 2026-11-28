# tools/

Bench-test helpers for the FADER_X firmware. Python 3.7+, standard library only
(`pyserial` is optional, for the serial tests).

| File | What it is |
|------|------------|
| `bench_test.py` | Hardware-in-the-loop tests run from a PC against a real unit |
| `bench_gui.py` | Local web GUI over the same tests: live faders, hold-to-drive, results, Emergency stop |
| `mock_device.py` | A simulated unit (HTTP + sACN) so the harness can be checked with no hardware |

## GUI

```bash
tools/bench_gui.py        # opens http://127.0.0.1:8765/ in your browser
```

Binds to localhost only (it can drive motors). Tests that move faders need the confirmation box ticked.

## Run against a real unit (command line)

```bash
tools/bench_test.py 192.168.1.130                         # read-only: pages, JSON, steady positions
tools/bench_test.py 192.168.1.130 --motors                # + polarity, deadman, disabled lockout (faders move)
tools/bench_test.py 192.168.1.130 --motors --travel       # + full-travel span (drives into end stops)
tools/bench_test.py 192.168.1.130 --sacn --iface 192.168.1.120   # sACN receive (unit must be in sACN mode)
tools/bench_test.py 192.168.1.130 --serial /dev/cu.usbmodemXXXX  # serial command tests (pyserial)
```

Useful flags: `--expect-rev 1`, `--expect-disabled 5,6,7,8` (for a 4-fader board), `--speed`,
`--yes` (skip the "faders will move" prompt). Exit code is non-zero if any test FAILs.

Reading the polarity report: `A raises position` / `A lowers position` per fader. If faders disagree
you are probably on the wrong board revision (rev 1 vs rev 2/3 pin maps).

## Check the harness itself (no hardware)

```bash
tools/mock_device.py --port 8099 --disabled 5,6,7,8 --invert 1,3 --sacn &
tools/bench_test.py 127.0.0.1 --port 8099 --motors --travel --sacn --sacn-unicast --yes
```

The mock models the documented firmware behavior; passing against it proves the harness logic,
not the hardware. Keep it in sync with `Fader::testDrive()` and `WebServer.ino`.


## Every protocol: bench_proto.py

`tools/bench_proto.py HOST [--only x32,xair,digico,qlab,eos,midi]` plays each console in turn and checks the
faders follow (about 25 s on the real unit, 4 faders). It switches the unit's mode and restores the original
mode and ports at the end. MIDI needs `pip install mido python-rtmidi`; without them it is skipped. Use a
virtualenv (`python3 -m venv v && v/bin/pip install mido python-rtmidi`) and run the script with `v/bin/python`.
sACN and raw OSC keep their own suites (`bench_test.py --sacn`, `--osc`). Touch-to-transmit tests still
need a hand (`--sacn-touch`, `--osc-touch`).

## Network note: use a wired link for sACN

The sACN tests listen for multicast. Over Wi-Fi the Mac drops or batches multicast packets, which looks like a firmware problem (missed keepalives, odd gaps). The tests tolerate some loss and measure the send period from the unit's sequence counter, but a wired connection (`--iface <wired IP>`) is the reliable way to run them. The unit's default address is 192.168.1.130.
