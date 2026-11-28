#!/usr/bin/env python3
# ================================================================================
# SCRIPT - FADER_X bench test harness
# ================================================================================
# Hardware-in-the-loop checks for the dpx_faded_frm firmware, driven from a PC.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/bench_test.py
# Purpose: Exercises a running unit over HTTP (and optionally sACN and serial):
#          web pages, /motor status + drive, polarity, travel, deadman cut-out,
#          disabled-fader lockout, sACN receive, serial commands.
# Dependencies: Python 3.7+ standard library. pyserial only for --serial.
#
# Safe by default: without --motors / --travel / --sacn nothing moves.
# Exit code is 0 only if no test FAILed (SKIPs are fine).
#
# Examples:
#   tools/bench_test.py 192.168.1.130                  # read-only checks
#   tools/bench_test.py 192.168.1.130 --motors         # + polarity/deadman/lockout
#   tools/bench_test.py 192.168.1.130 --motors --travel --expect-disabled 5,6,7,8
#   tools/bench_test.py 192.168.1.130 --sacn           # unit must be in sACN mode (RX on)
#   tools/bench_test.py 192.168.1.130 --serial /dev/cu.usbmodem1234
#
# ================================================================================

import argparse
import json
import re
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request

MIN_MOVE = 40          # counts a fader must move in a probe to count as "moved"
SETTLE_S = 0.5         # wait after a stop before reading the final position
RESULTS = []           # (status, name, detail)

# Hooks used by tools/bench_gui.py. Listeners get ("section", title, "") or
# ("result", status, "name\x00detail") style tuples via _notify(); ABORT lets the
# GUI stop a run between motor commands.
LISTENERS = []
ABORT = threading.Event()


class Aborted(Exception):
    """Raised inside a test when ABORT is set."""


def _notify(kind, a, b="", c=""):
    for fn in list(LISTENERS):
        try:
            fn(kind, a, b, c)
        except Exception:
            pass


# ------------------------------------------------------------------------------
# Result bookkeeping
# ------------------------------------------------------------------------------

def record(status, name, detail=""):
    RESULTS.append((status, name, detail))
    tag = {"PASS": "PASS", "FAIL": "FAIL", "SKIP": "skip", "INFO": "info"}[status]
    print("  [%s] %s%s" % (tag, name, (" - " + detail) if detail else ""))
    sys.stdout.flush()
    _notify("result", status, name, detail)


def wait_until(cond, timeout, interval=0.05):
    """Polls cond() until it is truthy or `timeout` seconds pass. Returns the last value
    (falsy on timeout). Use it instead of a fixed sleep that only waits for something to happen;
    keep the timeout at least as long as the old sleep so a slow real unit still passes."""
    end = time.time() + timeout
    while True:
        if ABORT.is_set():
            raise Aborted()
        v = cond()
        if v or time.time() >= end:
            return v
        time.sleep(interval)


def check(ok, name, detail=""):
    record("PASS" if ok else "FAIL", name, detail)
    return ok


_section_t0 = [None, None]   # [title, start time] of the running section, for the timing report
SECTION_TIMES = []


def section(title):
    now = time.time()
    if _section_t0[0] is not None:
        SECTION_TIMES.append((_section_t0[0], now - _section_t0[1]))
    _section_t0[0], _section_t0[1] = title, now
    print("\n== %s" % title)
    _notify("section", title)


def print_section_times():
    """Slowest sections first, so it is obvious where a run spends its time."""
    if _section_t0[0] is not None:
        SECTION_TIMES.append((_section_t0[0], time.time() - _section_t0[1]))
        _section_t0[0] = None
    total = sum(t for _, t in SECTION_TIMES)
    print("\n== Time per section (total %.0f s)" % total)
    for title, t in sorted(SECTION_TIMES, key=lambda x: -x[1])[:12]:
        print("  %5.1f s  %s" % (t, title))


# ------------------------------------------------------------------------------
# Device access (HTTP)
# ------------------------------------------------------------------------------

class Device(object):
    def __init__(self, host, port, timeout=3.0):
        self.host = host
        self.base = "http://%s:%d" % (host, port)
        self.timeout = timeout

    def get(self, path):
        """Returns (status_code, body_text). Raises on connection errors."""
        try:
            with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def status(self):
        code, body = self.get("/motor?st=1")
        if code != 200:
            raise RuntimeError("/motor?st=1 returned %d" % code)
        return json.loads(body)

    def drive(self, fader, direction, speed):
        """fader is 0-7; direction 0 stop / 1 pin A / 2 pin B. Returns status dict."""
        code, body = self.get("/motor?f=%d&d=%d&s=%d" % (fader, direction, speed))
        if code != 200:
            raise RuntimeError("drive returned %d" % code)
        return json.loads(body)

    def channels(self):
        """Per-fader channel numbers from /fader (entries look like '3@512 (0)')."""
        code, body = self.get("/fader")
        if code != 200:
            raise RuntimeError("/fader returned %d" % code)
        return [int(x.split("@")[0]) for x in json.loads(body)]


# ------------------------------------------------------------------------------
# Network / web tests (read only)
# ------------------------------------------------------------------------------

def test_web(dev, expect_rev, expect_disabled):
    section("Web pages and JSON")
    try:
        code, body = dev.get("/")
    except Exception as e:
        check(False, "reach device", "%s: %s" % (dev.base, e))
        return None

    check(code == 200, "GET / returns 200", "got %d" % code)
    check("FADER_X Configuration" in body, "config page content")
    m = re.search(r"Version\s+(\d+)\.(\d+)\.(\d+)", body)
    if m:
        record("INFO", "firmware version on page", ".".join(m.groups()))
    else:
        record("FAIL", "firmware version on page", "not found")

    code, body = dev.get("/motor")
    check(code == 200 and "Motor Test" in body, "GET /motor page")

    code, body = dev.get("/definitely-not-a-page")
    check(code == 404, "unknown path returns 404", "got %d" % code)

    st = dev.status()
    check(isinstance(st.get("f"), list) and len(st["f"]) == 8, "/motor?st=1 has 8 faders")
    if expect_rev is not None:
        check(st.get("rev") == expect_rev, "board revision == %d" % expect_rev, "device says %s" % st.get("rev"))
    else:
        record("INFO", "board revision", str(st.get("rev")))

    disabled = [i + 1 for i, f in enumerate(st["f"]) if f["m"] < 0]
    record("INFO", "disabled faders (no wiper)", ",".join(map(str, disabled)) or "none")
    if expect_disabled is not None:
        check(disabled == expect_disabled, "disabled faders match expectation",
              "expected %s, device has %s" % (expect_disabled, disabled))

    ch = dev.channels()
    check(len(ch) == 8, "/fader lists 8 channels", str(ch))

    # Let any motion from a previous test finish before judging "at rest".
    last = None
    for _ in range(12):
        cur = [f["p"] for f in dev.status()["f"]]
        if cur == last:
            break
        last = cur
        time.sleep(0.4)

    # Resting positions should be steady for enabled faders (catches noisy/floating inputs).
    samples = [dev.status() for _ in range(6)]
    for i in range(8):
        if st["f"][i]["m"] < 0:
            continue
        ps = [s["f"][i]["p"] for s in samples]
        check(max(ps) - min(ps) <= 12, "fader %d rest position steady" % (i + 1),
              "range %d..%d" % (min(ps), max(ps)))
        stuck = all(smp["f"][i]["m"] == 1 for smp in samples)
        raw = samples[-1]["f"][i]["r"]
        check(not stuck, "fader %d not stuck in Touch mode at rest" % (i + 1),
              "stuck in Touch (mode 1) with raw %d - a wiper reading outside 300..3900 can latch Touch "
              "while a protocol keeps re-asserting a target" % raw if stuck else "")
        if raw < 300 or raw > 3900:
            record("INFO", "fader %d wiper outside calibrated range" % (i + 1), "raw %d (firmware maps 300..3900)" % raw)
        time.sleep(0.05)
    return st


# ------------------------------------------------------------------------------
# Motor tests (move hardware)
# ------------------------------------------------------------------------------

def hold(dev, f, direction, speed, ms):
    """Re-arms the deadman like the web page does (every 150 ms), then stops."""
    end = time.time() + ms / 1000.0
    while time.time() < end:
        if ABORT.is_set():
            dev.drive(f, 0, 0)
            raise Aborted()
        dev.drive(f, direction, speed)
        time.sleep(0.15)
    dev.drive(f, 0, 0)
    settle(dev, f)


def settle(dev, f, timeout=SETTLE_S):
    """Waits for fader f to stop moving: returns once two reads 0.1 s apart agree within 3
    counts (at least 0.1 s after the stop), or after `timeout` (the old fixed wait)."""
    last = [None]

    def steady():
        time.sleep(0.1)
        now = position(dev, f)
        ok = last[0] is not None and abs(now - last[0]) <= 3
        last[0] = now
        return ok
    wait_until(steady, timeout, 0.0)


def settled_positions(dev, enabled, timeout=2.0):
    """Waits until every listed fader has stopped moving, then returns {index: position}.
    A baseline taken while a fader is still coasting made "nothing may move" tests fail."""
    for f in enabled:
        settle(dev, f, timeout)
    s = dev.status()
    return dict((i, s["f"][i]["p"]) for i in enabled)


def position(dev, f):
    return dev.status()["f"][f]["p"]


def probe(dev, f, direction, speed, ms):
    start = position(dev, f)
    hold(dev, f, direction, speed, ms)
    return position(dev, f) - start


def test_motors(dev, speed, ms):
    section("Motors: polarity")
    st = dev.status()
    enabled = [i for i, f in enumerate(st["f"]) if f["m"] >= 0]
    if not enabled:
        record("FAIL", "any enabled fader", "all 8 faders report disabled")
        return {}

    polarity = {}
    for f in enabled:
        pa, pb = st["f"][f]["a"], st["f"][f]["b"]
        name = "fader %d (pins %d/%d)" % (f + 1, pa, pb)

        # A blocked probe (fader at an end stop) is retried after the opposite move.
        dA = probe(dev, f, 1, speed, ms)
        dB = probe(dev, f, 2, speed, ms)
        if abs(dA) < MIN_MOVE:
            dA = probe(dev, f, 1, speed, ms)
        if abs(dB) < MIN_MOVE:
            dB = probe(dev, f, 2, speed, ms)

        moved = abs(dA) >= MIN_MOVE and abs(dB) >= MIN_MOVE
        check(moved, "%s moves on both pins" % name, "A %+d, B %+d counts" % (dA, dB))
        if not moved:
            continue
        check((dA > 0) != (dB > 0), "%s A and B drive opposite ways" % name)
        polarity[f] = "A raises position" if dA > 0 else "A lowers position"
        record("INFO", "%s polarity" % name, polarity[f])

    if len(set(polarity.values())) > 1:
        record("INFO", "mixed polarity across faders",
               "some faders are wired/mapped opposite - check board revision (rev 1 vs 2/3 maps)")
    return polarity


def test_deadman(dev, speed):
    section("Motors: deadman cut-out")
    st = dev.status()
    enabled = [i for i, f in enumerate(st["f"]) if f["m"] >= 0]
    if not enabled:
        record("SKIP", "deadman", "no enabled fader")
        return
    f = enabled[0]

    # One command, then silence: the firmware must stop on its own.
    dev.drive(f, 1, speed)
    t0 = time.time()
    stopped_at = None
    while time.time() - t0 < 1.5:
        if dev.status()["f"][f]["t"] == 0:
            stopped_at = time.time() - t0
            break
        time.sleep(0.05)
    check(stopped_at is not None and stopped_at < 0.8, "motor stops without further commands",
          "stopped after %.2f s" % stopped_at if stopped_at is not None else "still testing after 1.5 s")

    settle(dev, f)
    p1 = position(dev, f)
    time.sleep(0.3)
    p2 = position(dev, f)
    check(abs(p2 - p1) <= 6, "fader stays put after deadman", "%d -> %d" % (p1, p2))

    # And it must hand control back (not chase an old target).
    time.sleep(0.5)
    p3 = position(dev, f)
    check(abs(p3 - p2) <= 6, "fader does not drift back to old target", "%d -> %d" % (p2, p3))


def test_lockout(dev, speed):
    section("Motors: disabled-fader lockout")
    st = dev.status()
    disabled = [i for i, f in enumerate(st["f"]) if f["m"] < 0]
    if not disabled:
        record("SKIP", "lockout", "no disabled faders on this unit")
        return
    for f in disabled:
        before = position(dev, f)
        s = dev.drive(f, 1, speed)
        time.sleep(0.3)
        s2 = dev.status()
        check(s["f"][f]["t"] == 0 and s2["f"][f]["t"] == 0, "fader %d refuses drive" % (f + 1))
        check(position(dev, f) == before, "fader %d position unchanged" % (f + 1))


def run_to_end(dev, f, direction, speed):
    """Drives in chunks (below the firmware's 3 s cap) until the position stops changing."""
    last = position(dev, f)
    for _ in range(5):
        hold(dev, f, direction, speed, 1500)
        now = position(dev, f)
        if abs(now - last) < 6:
            return now
        last = now
    return last


def test_travel(dev, speed):
    section("Motors: full travel (drives into end stops)")
    st = dev.status()
    for f in [i for i, x in enumerate(st["f"]) if x["m"] >= 0]:
        a = run_to_end(dev, f, 1, speed)
        b = run_to_end(dev, f, 2, speed)
        lo, hi = min(a, b), max(a, b)
        check(hi - lo >= 800, "fader %d travel span" % (f + 1), "%d .. %d (span %d)" % (lo, hi, hi - lo))
        # Leave the fader mid-travel.
        mid = (lo + hi) // 2
        end = time.time() + 6
        while time.time() < end and abs(position(dev, f) - mid) > 60:
            hold(dev, f, 2 if position(dev, f) > mid else 1, speed, 250)


def test_calibration(dev, speed):
    """Runs the on-unit calibration for every enabled fader and checks the result.
    WRITES the new ranges to the unit's EEPROM (they persist until a factory reset
    or 'calibrate reset')."""
    section("Calibration (stores new ranges on the unit)")
    st = dev.status()
    if "cal" not in st or "cn" not in st["f"][0]:
        record("SKIP", "calibration", "firmware has no calibration support (needs 1.9.0+)")
        return
    enabled = [i for i, f in enumerate(st["f"]) if f["m"] >= 0]
    disabled = [i for i, f in enumerate(st["f"]) if f["m"] < 0]
    before = dict((i, (st["f"][i]["cn"], st["f"][i]["cx"])) for i in range(8))

    # A disabled fader must refuse and keep its stored range.
    for f in disabled[:1]:
        s = dev.get("/motor?cal=%d" % f)[1]
        time.sleep(0.3)
        s2 = dev.status()
        check(s2["cal"] == -1 and (s2["f"][f]["cn"], s2["f"][f]["cx"]) == before[f],
              "disabled fader %d refuses calibration" % (f + 1))

    dev.get("/motor?cal=8")
    t0 = time.time()
    seen = []
    while time.time() - t0 < 90:
        if ABORT.is_set():
            dev.get("/motor?calstop=1")
            raise Aborted()
        s = dev.status()
        if s.get("msg") and (not seen or seen[-1] != s["msg"]):
            seen.append(s["msg"])
        if s["cal"] == -1 and time.time() - t0 > 1.0:
            break
        time.sleep(0.3)
    check(s["cal"] == -1, "calibration of all enabled faders completes", "%.0f s" % (time.time() - t0))
    record("INFO", "progress messages", " | ".join(seen[-6:]))

    for i in enabled:
        cn, cx = s["f"][i]["cn"], s["f"][i]["cx"]
        check(cx - cn >= 1500, "fader %d stored range plausible" % (i + 1),
              "%d..%d (was %d..%d)" % (cn, cx, before[i][0], before[i][1]))

    # With the new range, both ends must read ~0 and ~1023 and raw must sit inside the range.
    for i in enabled:
        cn, cx = s["f"][i]["cn"], s["f"][i]["cx"]
        hi = run_to_end(dev, i, 1, speed)
        lo = run_to_end(dev, i, 2, speed)
        a, b = max(hi, lo), min(hi, lo)
        raw_a = dev.status()["f"][i]["r"]
        check(b <= 6 and a >= 1017, "fader %d ends read 0 and 1023 after calibration" % (i + 1),
              "ends %d .. %d" % (b, a))
        check(cn - 25 <= raw_a <= cx + 25, "fader %d raw reading is inside its stored range" % (i + 1),
              "raw %d in %d..%d" % (raw_a, cn, cx))

    time.sleep(0.5)
    now = dev.status()
    for i in enabled:
        check(now["f"][i]["m"] != 1, "fader %d not latched in Touch after calibration" % (i + 1))


# ------------------------------------------------------------------------------
# sACN receive test
# ------------------------------------------------------------------------------

def build_e131(universe, slots, seq, cid=b"dpxbenchtest0001"):
    """Builds a 638-byte E1.31 data packet (slots: list of up to 512 DMX values)."""
    data = bytearray(512)
    data[:len(slots)] = bytes(slots)
    pkt = bytearray(638)
    struct.pack_into(">H", pkt, 0, 0x0010)                  # preamble size
    pkt[4:16] = b"ASC-E1.17\x00\x00\x00"                    # ACN packet identifier
    struct.pack_into(">H", pkt, 16, 0x7000 | (638 - 16))    # root flags + length
    struct.pack_into(">I", pkt, 18, 0x00000004)             # root vector
    pkt[22:38] = cid
    struct.pack_into(">H", pkt, 38, 0x7000 | (638 - 38))    # framing flags + length
    struct.pack_into(">I", pkt, 40, 0x00000002)             # framing vector
    pkt[44:44 + 18] = b"dpx bench test".ljust(18, b"\x00")  # source name (64 bytes, zero padded)
    pkt[108] = 100                                          # priority
    pkt[111] = seq & 0xFF
    struct.pack_into(">H", pkt, 113, universe)
    struct.pack_into(">H", pkt, 115, 0x7000 | (638 - 115))  # DMP flags + length
    pkt[117] = 0x02
    pkt[118] = 0xA1
    struct.pack_into(">H", pkt, 121, 1)                     # address increment
    struct.pack_into(">H", pkt, 123, 513)                   # property count (start code + 512)
    pkt[125] = 0                                            # DMX start code
    pkt[126:638] = data
    return bytes(pkt)


def test_sacn(dev, universe, unicast, iface, tol, timeout_s):
    section("sACN receive (E1.31)")
    code, body = dev.get("/")
    if "value='11' selected" not in body:
        record("SKIP", "sACN receive", "unit is not in sACN mode (op mode 11) - set it in the web UI first")
        return
    try:
        st = dev.status()
        channels = dev.channels()
    except Exception as e:
        record("FAIL", "read device state", str(e))
        return
    enabled = [i for i, f in enumerate(st["f"]) if f["m"] >= 0]

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if unicast:
        dest = (dev.host, 5568)
        record("INFO", "sending unicast", "%s:5568 (RX on the unit must accept unicast)" % dev.host)
    else:
        dest = ("239.255.0.%d" % universe, 5568)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)
        if iface:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface))
        record("INFO", "sending multicast", "%s:5568%s" % (dest[0], " via " + iface if iface else ""))

    seq = 0
    for level in (0, 255, 128, 0):
        slots = [0] * 512
        for i in enabled:
            ch = channels[i]
            if 1 <= ch <= 512:
                slots[ch - 1] = level
        want = level * 1023 // 255
        t0 = time.time()
        reached = {}
        while time.time() - t0 < timeout_s and len(reached) < len(enabled):
            if ABORT.is_set():
                raise Aborted()
            seq += 1
            sock.sendto(build_e131(universe, slots, seq), dest)
            time.sleep(0.05)
            cur = dev.status()
            for i in enabled:
                if i not in reached and abs(cur["f"][i]["p"] - want) <= tol:
                    reached[i] = time.time() - t0
        for i in enabled:
            if i in reached:
                check(True, "level %3d: fader %d reaches %d" % (level, i + 1, want),
                      "%.1f s" % reached[i])
            else:
                check(False, "level %3d: fader %d reaches %d" % (level, i + 1, want),
                      "stuck at %d" % dev.status()["f"][i]["p"])


# ------------------------------------------------------------------------------
# Serial tests (needs pyserial)
# ------------------------------------------------------------------------------

STATUS_END = "------------------------"


def parse_status(text):
    """Parses the serial 'status' dump into a dict (None values if a field is missing)."""
    out = {"firmware": None, "rev": None, "ip": None, "faders": {}}
    m = re.search(r"firmware\s*:\s*(\d+\.\d+\.\d+)", text)
    out["firmware"] = m.group(1) if m else None
    m = re.search(r"board rev:\s*(\d+)", text)
    out["rev"] = int(m.group(1)) if m else None
    m = re.search(r"^ip\s*:\s*([\d.]+)", text, re.M)
    out["ip"] = m.group(1) if m else None
    for m in re.finditer(r"^\s+(\d)\s+(\d+)\s+(-?\d+)\s+(\d+)\s+(\w+)\s+(\d+)/(\d+)", text, re.M):
        n = int(m.group(1))
        out["faders"][n] = {"ch": int(m.group(2)), "pos": int(m.group(3)), "raw": int(m.group(4)),
                            "state": m.group(5), "a": int(m.group(6)), "b": int(m.group(7))}
    return out


def serial_cmd(ser, cmd, until, timeout=4.0):
    ser.reset_input_buffer()
    ser.write((cmd + "\n").encode())
    buf = ""
    end = time.time() + timeout
    while time.time() < end:
        buf += ser.read(ser.in_waiting or 1).decode("utf-8", "replace")
        if until in buf:
            break
    return buf


def test_serial(port, dev, speed):
    section("Serial commands")
    try:
        import serial  # pyserial
    except ImportError:
        record("SKIP", "serial", "pyserial not installed (pip3 install pyserial)")
        return
    try:
        ser = serial.Serial(port, 115200, timeout=0.2)
    except Exception as e:
        record("FAIL", "open %s" % port, str(e))
        return
    try:
        time.sleep(0.3)
        out = serial_cmd(ser, "status", STATUS_END)  # dump ends with a 24-dash rule
        s = parse_status(out)
        check(s["firmware"] is not None, "status reports firmware", str(s["firmware"]))
        # The dpx faders v0.5 board (revision 4) has four faders and the status lists only those.
        board4 = dev is not None and dev.status().get("rev") == 4
        want = 4 if board4 else 8
        check(len(s["faders"]) == want, "status lists %d faders" % want, "%d parsed" % len(s["faders"]))
        if dev is not None:
            try:
                http = dev.status()
                check(s["rev"] == http["rev"], "serial and HTTP agree on board revision",
                      "%s vs %s" % (s["rev"], http["rev"]))
                check(s["ip"] == dev.host, "serial IP matches target host", "%s vs %s" % (s["ip"], dev.host))
            except Exception as e:
                record("FAIL", "compare serial with HTTP", str(e))

        bad = serial_cmd(ser, "nonsense", "unknown command", 2.0)
        check("unknown command" in bad, "unknown command is rejected")

        enabled = [n for n, f in s["faders"].items() if f["state"] != "disabled"]
        if enabled:
            n = enabled[0]
            out = serial_cmd(ser, "drive %d A %d 400" % (n, speed), "drive done", 4.0)
            check("driving fader %d" % n in out and "drive done" in out, "drive command runs and completes")
        else:
            record("SKIP", "serial drive", "no enabled fader")

        out = serial_cmd(ser, "drive 9 A 100", "usage:", 2.0)
        check("usage:" in out, "drive rejects a bad fader number")
    finally:
        ser.close()


# ------------------------------------------------------------------------------
# Main
# ------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="FADER_X bench test harness")
    ap.add_argument("host", nargs="?", help="device IP / hostname (needed for HTTP, motor and sACN tests)")
    ap.add_argument("--port", type=int, default=80, help="HTTP port (default 80)")
    ap.add_argument("--motors", action="store_true", help="run motor tests (faders will move)")
    ap.add_argument("--travel", action="store_true", help="also drive each fader into its end stops (implies --motors)")
    ap.add_argument("--calibrate", action="store_true",
                    help="run the on-unit calibration and verify it (faders move; WRITES calibration to the unit)")
    ap.add_argument("--osc", action="store_true", help="OSC (raw) mode test suite (faders move; switches the unit's mode and restores it; needs firmware 1.10.0+)")
    ap.add_argument("--osc-touch", action="store_true", help="also run the interactive OSC transmit-on-touch test (you move a fader)")
    ap.add_argument("--osc-rx-port", type=int, default=9000, help="Receive Port to configure for the OSC test (default 9000)")
    ap.add_argument("--osc-tx-port", type=int, default=9001, help="port the tester listens on for the unit's OSC output (default 9001)")
    ap.add_argument("--sacn", action="store_true", help="sACN receive test (faders will move; unit must be in sACN mode)")
    ap.add_argument("--sacn-universe", type=int, default=1)
    ap.add_argument("--sacn-unicast", action="store_true", help="send sACN unicast to the unit instead of multicast")
    ap.add_argument("--iface", help="local interface IP for multicast (e.g. 192.168.1.120)")
    ap.add_argument("--sacn-touch", action="store_true", help="also run the interactive transmit-on-touch test (you move a fader)")
    ap.add_argument("--sacn-listen-port", type=int, default=5568, help="UDP port to listen on for the unit's sACN transmit (default 5568)")
    ap.add_argument("--sacn-no-join", action="store_true", help="do not join the multicast group (for loopback/mock testing)")
    ap.add_argument("--sacn-tol", type=int, default=40, help="position tolerance in counts (default 40)")
    ap.add_argument("--sacn-timeout", type=float, default=5.0, help="seconds to wait per level (default 5)")
    ap.add_argument("--serial", metavar="PORT", help="serial port for CLI tests (needs pyserial)")
    ap.add_argument("--speed", type=int, default=160, help="motor PWM for tests, 60-255 (default 160)")
    ap.add_argument("--drive-ms", type=int, default=400, help="probe length in ms (default 400)")
    ap.add_argument("--expect-rev", type=int, help="fail unless the board revision equals this")
    ap.add_argument("--expect-disabled", help="comma list of 1-based faders expected to be disabled, e.g. 5,6,7,8")
    ap.add_argument("--yes", action="store_true", help="skip the 'faders will move' confirmation")
    args = ap.parse_args()

    if args.travel:
        args.motors = True
    if not args.host and not args.serial:
        ap.error("give a host and/or --serial PORT")

    expect_disabled = None
    if args.expect_disabled is not None:
        expect_disabled = sorted(int(x) for x in args.expect_disabled.split(",") if x.strip())

    moving = args.osc or args.motors or args.sacn or args.calibrate
    if moving and not args.yes:
        print("These tests will MOVE the faders. Keep hands and cables clear.")
        if input("Continue? [y/N] ").strip().lower() != "y":
            print("aborted")
            return 2

    dev = Device(args.host, args.port) if args.host else None
    reachable = False
    if dev:
        st = test_web(dev, args.expect_rev, expect_disabled)
        reachable = st is not None

    speed = max(60, min(255, args.speed))
    if reachable and args.motors:
        try:
            test_motors(dev, speed, args.drive_ms)
            test_deadman(dev, speed)
            test_lockout(dev, speed)
            if args.travel:
                test_travel(dev, speed)
        except Exception as e:
            record("FAIL", "motor tests aborted", str(e))
    if reachable and args.calibrate:
        try:
            test_calibration(dev, speed)
        except Exception as e:
            record("FAIL", "calibration test aborted", str(e))
    if reachable and args.osc:
        try:
            import bench_osc
            bench_osc.run(dev, args.osc_rx_port, args.osc_tx_port, tol=args.sacn_tol, touch=args.osc_touch)
        except Exception as e:
            record("FAIL", "OSC test aborted", str(e))
    if reachable and args.sacn:
        try:
            import bench_sacn
            bench_sacn.run(dev, args.sacn_universe, args.sacn_unicast, args.iface, args.sacn_tol,
                           args.sacn_timeout, args.sacn_listen_port, not args.sacn_no_join, args.sacn_touch)
        except Exception as e:
            record("FAIL", "sACN test aborted", str(e))
    if args.serial:
        try:
            test_serial(args.serial, dev if reachable else None, speed)
        except Exception as e:
            record("FAIL", "serial tests aborted", str(e))

    counts = dict((k, sum(1 for r in RESULTS if r[0] == k)) for k in ("PASS", "FAIL", "SKIP"))
    print_section_times()
    print("\n== Summary: %d passed, %d failed, %d skipped" % (counts["PASS"], counts["FAIL"], counts["SKIP"]))
    for status, name, detail in RESULTS:
        if status == "FAIL":
            print("  FAIL: %s%s" % (name, (" - " + detail) if detail else ""))
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    # bench_sacn.py does `import bench_test`; without this it would load a second copy of this file
    # and its results/abort flag would not be the ones main() summarizes.
    sys.modules["bench_test"] = sys.modules[__name__]
    sys.exit(main())
