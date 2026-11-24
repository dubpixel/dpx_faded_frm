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
tools/bench_test.py 192.168.1.222                         # read-only: pages, JSON, steady positions
tools/bench_test.py 192.168.1.222 --motors                # + polarity, deadman, disabled lockout (faders move)
tools/bench_test.py 192.168.1.222 --motors --travel       # + full-travel span (drives into end stops)
tools/bench_test.py 192.168.1.222 --sacn --iface 192.168.1.120   # sACN receive (unit must be in sACN mode)
tools/bench_test.py 192.168.1.222 --serial /dev/cu.usbmodemXXXX  # serial command tests (pyserial)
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
