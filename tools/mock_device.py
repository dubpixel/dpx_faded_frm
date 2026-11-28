#!/usr/bin/env python3
# ================================================================================
# SCRIPT - Simulated FADER_X unit for testing bench_test.py
# ================================================================================
# A small fake of the firmware's HTTP and sACN behavior so the test harness can be
# checked (and run in CI) with no hardware attached.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/mock_device.py
# Purpose: Mimics /, /motor, /motor?st=1, /motor?f=&d=&s=, /fader, 404, and sACN
#          receive (unicast to 127.0.0.1:5568), including the firmware's deadman
#          (300 ms), 3 s continuous-drive cap and disabled-fader lockout.
# Dependencies: Python 3.7+ standard library
#
# This is a model of the documented behavior, not the firmware itself: a pass here
# proves the harness logic, not the hardware. Keep it in sync with
# Fader::testDrive() / WebServer.ino when those change.
#
# Examples:
#   tools/mock_device.py --port 8080
#   tools/mock_device.py --port 8080 --disabled 5,6,7,8 --invert 1,3 --sacn
#   tools/bench_test.py 127.0.0.1 --port 8080 --motors --travel --sacn --sacn-unicast --yes
#
# ================================================================================

import argparse
import json
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

TEST_CMD_MS = 300       # each web command keeps the motor going this long (deadman)
TEST_MAX_RUN_S = 3.0    # firmware cap on continuous drive
MAX_RATE = 700.0        # position counts/s at PWM 255
SLEW_RATE = 500.0       # position counts/s when following an sACN target
RAW_PER_POS = 3.5       # raw ADC counts per position count (3600 / 1023)
CAL_LEG_S = 0.6         # simulated time per calibration end-stop leg
DEFAULT_CAL = (300, 3900)
# Physical raw ADC readings at the two end stops, per fader. The bottoms sit below
# the stock 300 floor, like the real unit (raw 126..282 observed).
RAW_ENDS = [(199, 3950), (282, 3940), (150, 3960), (274, 3930),
            (300, 3900), (300, 3900), (300, 3900), (300, 3900)]

PINS_A = [0, 2, 4, 6, 8, 10, 24, 28]   # board revision 1 motor pin map
PINS_B = [1, 3, 5, 7, 9, 12, 25, 29]


class Fader(object):
    def __init__(self, index, disabled, inverted):
        self.index = index
        self.disabled = disabled
        self.inverted = inverted
        self.raw_lo, self.raw_hi = RAW_ENDS[index]
        self.cal_min, self.cal_max = DEFAULT_CAL
        self.raw = self.raw_lo + (self.raw_hi - self.raw_lo) * (0.3 + 0.1 * index)   # mid-travel-ish
        self.target = None                        # sACN target, None = hold
        self.test_active = False
        self.test_dir = 0
        self.test_speed = 0
        self.test_until = 0.0
        self.test_run_start = 0.0


class Mock(object):
    def __init__(self, disabled, inverted, sacn_mode, rev):
        self.lock = threading.Lock()
        self.rev = rev
        self.sacn_mode = sacn_mode
        self.faders = [Fader(i, (i + 1) in disabled, (i + 1) in inverted) for i in range(8)]
        # Settings the web form controls (mirrors the firmware's EEPROM values)
        self.op = 11 if sacn_mode else 1
        self.sc_rx, self.sc_tx, self.sc_universe, self.sc_priority = True, False, 1, 100
        self.t0 = 50
        self.tx_seq = 0
        self.cal_queue = []          # faders waiting to be calibrated
        self.cal_active = -1
        self.cal_until = 0.0
        self.cal_msg = "idle"

    @staticmethod
    def pos_of(fd):
        """Position (untrimmed) as the firmware's map(raw, calMin, calMax, 0, 1023)."""
        return (fd.raw - fd.cal_min) * 1023.0 / (fd.cal_max - fd.cal_min)

    def calibrate(self, n):
        with self.lock:
            if self.cal_active >= 0:
                return
            if n == 8:
                self.cal_queue = [f.index for f in self.faders if not f.disabled]
            elif 0 <= n < 8 and not self.faders[n].disabled:
                self.cal_queue = [n]
            else:
                self.cal_msg = "fader %d is disabled (no wiper detected)" % (n + 1)
                return
            self._cal_next(time.time())

    def _cal_next(self, now):
        if self.cal_queue:
            self.cal_active = self.cal_queue.pop(0)
            self.cal_until = now + 2 * CAL_LEG_S
            self.cal_msg = "fader %d: finding end stops" % (self.cal_active + 1)
        else:
            self.cal_active = -1

    def cal_abort(self):
        with self.lock:
            if self.cal_active >= 0:
                self.cal_msg = "calibration aborted"
            self.cal_active = -1
            self.cal_queue = []

    def cal_reset(self, n):
        with self.lock:
            if self.cal_active >= 0:
                return
            for fd in self.faders:
                if n == 8 or n == fd.index:
                    fd.cal_min, fd.cal_max = DEFAULT_CAL

    # -- mirrors Fader::testDrive() ------------------------------------------
    def test_drive(self, f, direction, speed):
        fd = self.faders[f]
        with self.lock:
            if fd.disabled or self.cal_active >= 0:
                return
            now = time.time()
            if direction not in (1, 2):
                fd.test_until = now
                return
            if not fd.test_active or now > fd.test_until + 0.3:
                fd.test_run_start = now
            fd.test_dir = direction
            fd.test_speed = max(0, min(255, speed))
            fd.test_until = now + TEST_CMD_MS / 1000.0
            fd.test_active = True

    # -- mirrors Fader::loop() override + a crude motor model -----------------
    def step(self, dt):
        now = time.time()
        with self.lock:
            # calibration: after both simulated legs, store the physical end readings
            if self.cal_active >= 0 and now >= self.cal_until:
                fd = self.faders[self.cal_active]
                if fd.raw_hi - fd.raw_lo >= 1500:
                    fd.cal_min, fd.cal_max = fd.raw_lo, fd.raw_hi
                    self.cal_msg = "fader %d: min %d max %d saved" % (fd.index + 1, fd.raw_lo, fd.raw_hi)
                else:
                    self.cal_msg = "fader %d: span too small, not saved" % (fd.index + 1)
                fd.raw = fd.raw_hi
                self._cal_next(now)

            for fd in self.faders:
                if fd.disabled:
                    continue
                span = fd.cal_max - fd.cal_min
                if fd.test_active:
                    if now < fd.test_until and now - fd.test_run_start < TEST_MAX_RUN_S:
                        sign = 1 if fd.test_dir == 1 else -1
                        if fd.inverted:
                            sign = -sign
                        fd.raw += sign * fd.test_speed / 255.0 * MAX_RATE * RAW_PER_POS * dt
                    elif now >= fd.test_until:
                        fd.test_active = False
                        fd.target = None          # hand back at current position, no chase
                elif fd.target is not None:
                    target_raw = fd.cal_min + fd.target * span / 1023.0
                    diff = target_raw - fd.raw
                    if abs(diff) > 8 * RAW_PER_POS:
                        step = SLEW_RATE * RAW_PER_POS * dt
                        fd.raw += max(-step, min(step, diff))
                fd.raw = max(float(fd.raw_lo), min(float(fd.raw_hi), fd.raw))

    def status_json(self):
        with self.lock:
            entries = []
            for fd in self.faders:
                p = max(0, min(1023, int(round(self.pos_of(fd)))))
                entries.append({"p": p, "r": int(round(fd.raw)),
                                "m": -1 if fd.disabled else 0,
                                "a": PINS_A[fd.index], "b": PINS_B[fd.index],
                                "t": 1 if fd.test_active else 0,
                                "cn": fd.cal_min, "cx": fd.cal_max})
            return json.dumps({"rev": self.rev, "rot": 0, "cal": self.cal_active,
                               "msg": self.cal_msg, "f": entries}, separators=(",", ":"))

    def fader_json(self):
        with self.lock:
            return json.dumps(["%d@%d (%d)" % (fd.index + 1, max(0, min(1023, int(round(self.pos_of(fd))))),
                                               -1 if fd.disabled else 0) for fd in self.faders])

    def apply_sacn(self, packet):
        """Same validation as lib/SACN/SACN.cpp RX."""
        universe = self.sc_universe
        if self.op != 11 or not self.sc_rx:
            return
        if len(packet) < 126 or packet[1] != 0x10:
            return
        if packet[4:14] != b"ASC-E1.17\x00":
            return
        if ((packet[113] << 8) | packet[114]) != universe:
            return
        slot_count = ((packet[123] << 8) | packet[124]) - 1
        with self.lock:
            for fd in self.faders:
                ch = fd.index + 1                      # default channel map: fader n -> channel n
                if not fd.disabled and ch <= slot_count and 125 + ch < len(packet):
                    fd.target = packet[125 + ch] * 1023 // 255


def build_tx_packet(mock):
    """638-byte E1.31 packet shaped like lib/SACN/SACN.cpp _buildPacket()."""
    import struct
    mock.tx_seq = (mock.tx_seq + 1) & 0xFF
    pkt = bytearray(638)
    struct.pack_into(">H", pkt, 0, 0x0010)
    pkt[4:16] = b"ASC-E1.17\x00\x00\x00"
    struct.pack_into(">H", pkt, 16, 0x7000 | (638 - 16))
    struct.pack_into(">I", pkt, 18, 4)
    pkt[22:38] = b"FDRX" + bytes([0x04, 0xE9, 0xE5, 0x12, 0x34, 0x56]) + bytes(6)
    struct.pack_into(">H", pkt, 38, 0x7000 | (638 - 38))
    struct.pack_into(">I", pkt, 40, 2)
    pkt[44:51] = b"FADER_X"
    pkt[108] = mock.sc_priority
    pkt[111] = mock.tx_seq
    struct.pack_into(">H", pkt, 113, mock.sc_universe)
    struct.pack_into(">H", pkt, 115, 0x7000 | (638 - 115))
    pkt[117] = 2
    pkt[118] = 0xA1
    struct.pack_into(">H", pkt, 121, 1)
    struct.pack_into(">H", pkt, 123, 513)
    return bytes(pkt)


def config_page(mock):
    """The settings form, in the same shape the real page serves (sACN panel only in sACN mode)."""
    def opt(v, label):
        return "<option value='%d'%s>%s</option>" % (v, " selected" if mock.op == v else "", label)
    html = ("<header>FADER_X Configuration<a>Version 1.7.1</a></header>"
            "<form id='main' method='post' action='/apply'>"
            "<input value='ABCD' name='sessionToken' type='hidden'>"
            "<select name='op'>" + opt(1, "MIDI") + opt(3, "QLab") + opt(11, "sACN") + "</select>")
    if mock.op == 11:
        html += ("<table><input type='hidden' name='scp' value='1'>"
                 "<input type='checkbox' name='sc1' %s><input type='checkbox' name='sc2' %s>"
                 "<input type='number' name='sc3' value='%d'><input type='number' name='sc4' value='%d'></table>"
                 % ("checked" if mock.sc_rx else "", "checked" if mock.sc_tx else "",
                    mock.sc_universe, mock.sc_priority))
    html += "<input type='text' name='t0' value='%d'></form>" % mock.t0
    return html


def apply_form(mock, body):
    """Mirrors applySettings(): the body must start with sessionToken; scp guards the sACN flags."""
    if not body.startswith("sessionToken="):
        return
    q = parse_qs(body, keep_blank_values=True)
    with mock.lock:
        if "op" in q:
            mock.op = int(q["op"][0])
        if "t0" in q:
            mock.t0 = int(q["t0"][0])
        if "scp" in q:
            mock.sc_rx = "sc1" in q
            mock.sc_tx = "sc2" in q
        if "sc3" in q:
            mock.sc_universe = max(1, int(q["sc3"][0]))
        if "sc4" in q:
            mock.sc_priority = int(q["sc4"][0])


def make_handler(mock):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *a):
            pass

        def reply(self, code, ctype, body):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(n).decode()
            if urlparse(self.path).path == "/apply":
                apply_form(mock, body)
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.reply(404, "text/html", "<h1>404 Not Found</h1>")

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/":
                self.reply(200, "text/html", config_page(mock))
            elif u.path == "/motor":
                if q.get("calstop", ["0"])[0] == "1":
                    mock.cal_abort()
                elif "cal" in q:
                    mock.calibrate(int(q["cal"][0]))
                elif "calreset" in q:
                    mock.cal_reset(int(q["calreset"][0]))
                if "f" in q:
                    mock.test_drive(int(q["f"][0]), int(q.get("d", ["0"])[0]), int(q.get("s", ["0"])[0]))
                if u.query:
                    self.reply(200, "application/json", mock.status_json())
                else:
                    self.reply(200, "text/html", "<header>FADER_X Motor Test</header>")
            elif u.path == "/fader":
                self.reply(200, "text/html", mock.fader_json())
            else:
                self.reply(404, "text/html", "<h1>404 Not Found</h1>")
    return Handler


def parse_list(s):
    return set(int(x) for x in re.split(r"[,\s]+", s) if x)


def main():
    ap = argparse.ArgumentParser(description="Simulated FADER_X unit")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--disabled", default="", help="1-based faders with no wiper, e.g. 5,6,7,8")
    ap.add_argument("--invert", default="", help="1-based faders wired with reversed polarity, e.g. 1,3")
    ap.add_argument("--sacn", action="store_true", help="start in sACN mode (RX on) instead of MIDI")
    ap.add_argument("--tx-port", type=int, default=5570, help="UDP port the simulated sACN transmitter sends to on 127.0.0.1")
    ap.add_argument("--rev", type=int, default=1, help="board revision to report")
    args = ap.parse_args()

    mock = Mock(parse_list(args.disabled), parse_list(args.invert), args.sacn, args.rev)

    def physics():
        last = time.time()
        while True:
            time.sleep(0.01)
            now = time.time()
            mock.step(now - last)
            last = now
    threading.Thread(target=physics, daemon=True).start()

    def udp():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 5568))
        while True:
            data, _ = s.recvfrom(1024)
            mock.apply_sacn(data)
    threading.Thread(target=udp, daemon=True).start()

    def transmitter():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        while True:
            time.sleep(0.8)
            if mock.op == 11 and mock.sc_tx:
                s.sendto(build_tx_packet(mock), ("127.0.0.1", args.tx_port))
    threading.Thread(target=transmitter, daemon=True).start()

    print("mock FADER_X on http://127.0.0.1:%d  (disabled=%s invert=%s sacn=%s)" %
          (args.port, args.disabled or "none", args.invert or "none", args.sacn))
    ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(mock)).serve_forever()


if __name__ == "__main__":
    main()
