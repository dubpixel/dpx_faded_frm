#!/usr/bin/env python3
# ================================================================================
# TEST TOOL - Receive tests for every console protocol
# ================================================================================
# Plays the part of each console and checks that the unit's faders follow.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/bench_proto.py
# Purpose: For each protocol mode (MIDI, QLab, Eos, DiGiCo, X32, X Air) switch the unit
#          into that mode, send the messages a real console would send, and check the
#          fader positions follow. Then restore the unit's original mode and ports.
#          sACN and raw OSC have their own suites (bench_sacn.py, bench_osc.py).
# Dependencies: bench_test.py, unit_config.py, bench_osc.py (OSC encoding).
#               MIDI needs `mido` + `python-rtmidi`; without them the MIDI test is skipped.
#
# Usage:  tools/bench_proto.py HOST [--port 80] [--only x32,xair,digico,qlab,eos,midi]
#
# What is NOT covered: messages the unit sends when a human touches a fader (those need
# a hand; see --osc-touch / --sacn-touch), and anything real consoles do beyond the
# fader messages below.
#
# ================================================================================
import argparse
import os
import socket
import struct
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bench_test as bt                      # noqa: E402
import unit_config as uc                     # noqa: E402
import bench_osc as bo                       # noqa: E402

OP_MIDI, OP_NOMOTOR, OP_QLAB, OP_EOS, OP_DIGICO, OP_X32, OP_XAIR = 1, 2, 3, 6, 7, 8, 9
TOL = 45                                     # position tolerance in counts (0-1023)
SETTLE_S = 2.0                               # after a settings save the unit replays a ~1.4 s startup dance


def positions(dev, count=4):
    return [f["p"] for f in dev.status()["f"][:count]]


def wait_positions(dev, want, tol=TOL, timeout=4.0, count=4):
    """Polls until every fader is within tol of want (or the timeout). Returns (ok, last positions)."""
    end = time.time() + timeout
    pos = positions(dev, count)
    while time.time() < end:
        pos = positions(dev, count)
        if all(abs(a - b) <= tol for a, b in zip(pos, want)):
            return True, pos
        time.sleep(0.15)
    return False, pos


def osc_string_message(address, text):
    """OSC message with one string argument (the shape QLab uses for its replies)."""
    def pad(b):
        return b + b"\x00" * (4 - len(b) % 4)
    return pad(address.encode()) + pad(b",s") + pad(text.encode())


def slip(data):
    """SLIP frame as the Eos console uses it: 0xC0 delimiters, escape 0xC0 / 0xDB inside."""
    out = bytearray([0xC0])
    for b in data:
        if b == 0xC0:
            out += bytes([0xDB, 0xDC])
        elif b == 0xDB:
            out += bytes([0xDB, 0xDD])
        else:
            out.append(b)
    out.append(0xC0)
    return bytes(out)


def drive_and_return(dev, name, send, want, count=4):
    """send(values-list) pushes the console values; checks the faders arrive, then return them to 0."""
    send(True)
    ok, pos = wait_positions(dev, want, count=count)
    bt.check(ok, "%s: faders follow the console" % name, "got %s, wanted ~%s" % (pos, want))
    send(False)
    ok, pos = wait_positions(dev, [0] * count, count=count)
    bt.check(ok, "%s: faders return to 0" % name, "got %s" % pos)


# ------------------------------------------------------------------------------
# Per-protocol tests
# ------------------------------------------------------------------------------

def test_x32(dev, snd, kind, port):
    bt.section("%s receive" % kind)
    levels = [(1, 0.9), (2, 0.5), (3, 0.25), (4, 0.75)]

    def send(up):
        for ch, v in levels:                 # a burst on purpose: the unit must keep every message
            snd.send(port, "/ch/%02d/mix/fader" % ch, v if up else 0.0)
    drive_and_return(dev, kind, send, [int(v * 1023) for _, v in levels])
    # a wrong-address message must be ignored: /bus/01 at full would drive fader 1 to the top
    snd.send(port, "/bus/01/mix/fader", 1.0)
    time.sleep(0.8)
    top = positions(dev)[0]
    bt.check(top < 400, "%s: other address (/bus/01) is ignored in channel mode" % kind, "fader 1 at %d" % top)


def test_digico(dev, snd, port):
    bt.section("DiGiCo receive")
    # DiGiCo sends dB; the unit maps -150..10 dB onto 0..1023 piecewise
    levels = [(1, 10.0, 1023), (2, -20.0, 512), (3, -40.0, 306), (4, -150.0, 0)]

    def send(up):
        for ch, db, _ in levels:
            snd.send(port, "/Input_Channels/%d/fader" % ch, db if up else -150.0)
    drive_and_return(dev, "DiGiCo", send, [w for _, _, w in levels])


def test_qlab(dev, snd, port):
    bt.section("QLab receive")
    # QLab replies to /cue/selected/sliderLevels with a JSON string; element 0 is the master, 1.. are channels.
    def reply(db):
        vals = [0.0] * 65
        for i in range(1, 65):
            vals[i] = -60.0
        for ch, v in db.items():
            vals[ch] = v
        data = "[" + ",".join("%g" % v for v in vals) + "]"
        return osc_string_message("/reply/cue_id/ABC123/sliderLevels",
                                  '{"status":"ok","data":%s,"address":"/cue_id/ABC123/sliderLevels"}' % data)
    top = reply({1: 12.0, 2: 12.0, 3: 12.0, 4: 12.0})
    bottom = reply({})
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(top, (snd.host, port))
        ok, pos = wait_positions(dev, [1023] * 4)
        bt.check(ok, "QLab: +12 dB reply drives faders to the top", "got %s" % pos)
        sock.sendto(bottom, (snd.host, port))
        ok, pos = wait_positions(dev, [0] * 4)
        bt.check(ok, "QLab: -60 dB reply drives faders to the bottom", "got %s" % pos)
        # a mid level: -20 dB should land about pow((-20+60)/72, 1.3) = 0.466 of travel
        sock.sendto(reply({1: -20.0, 2: -20.0, 3: -20.0, 4: -20.0}), (snd.host, port))
        ok, pos = wait_positions(dev, [477] * 4, tol=60)
        bt.check(ok, "QLab: -20 dB reply lands mid-travel (about 477)", "got %s" % pos)
        sock.sendto(bottom, (snd.host, port))
        wait_positions(dev, [0] * 4)
    finally:
        sock.close()


def test_eos(dev, host, port):
    bt.section("Eos receive (TCP + SLIP)")
    me = bo.local_ip_for(host)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("", 3037))
    srv.listen(1)
    srv.settimeout(9.0)                      # the unit retries its connection every 5 s
    conn = None
    try:
        uc.apply(host, {"op": OP_EOS, "n6": me}, port, settle=SETTLE_S)
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            bt.record("FAIL", "Eos: unit connects to the console on TCP 3037", "no connection in 9 s")
            return
        bt.record("PASS", "Eos: unit connects to the console on TCP 3037")
        got = b""
        for attempt in range(2):
            # The unit gives up on a slow first connect and retries 5 s later, so a first connection
            # can arrive with nothing on it; a real console sees the same. Allow one retry.
            conn.settimeout(2.0)
            try:
                while b"config" not in got:
                    chunk = conn.recv(256)
                    if not chunk:
                        break
                    got += chunk
            except socket.timeout:
                pass
            if b"config" in got or attempt == 1:
                break
            conn.close()
            srv.settimeout(9.0)
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                break
        bt.check(b"/eos/fader/1/config/" in got, "Eos: unit announces its fader bank config", repr(got[:48]))

        def send(up):
            for ch, v in [(1, 0.9), (2, 0.5), (3, 0.25), (4, 0.75)]:
                conn.sendall(slip(bo.osc_message("/eos/fader/1/%d" % ch, v if up else 0.0)))
        drive_and_return(dev, "Eos", send, [920, 511, 255, 767])
    finally:
        if conn:
            conn.close()
        srv.close()


def test_midi(dev):
    bt.section("MIDI receive (USB)")
    try:
        import mido
    except ImportError:
        bt.record("SKIP", "MIDI receive", "needs mido + python-rtmidi (pip install mido python-rtmidi)")
        return
    names = [n for n in mido.get_output_names() if "FADER_X" in n]
    if not names:
        bt.record("FAIL", "MIDI: unit shows up as a USB MIDI device", "outputs: %s" % mido.get_output_names())
        return
    bt.record("PASS", "MIDI: unit shows up as a USB MIDI device", names[0])
    out = mido.open_output(names[0])
    try:
        # CC number = fader channel, value 0-127 -> position value*8
        def send(up):
            for ch, v in [(1, 115), (2, 64), (3, 32), (4, 96)]:
                out.send(mido.Message("control_change", channel=0, control=ch, value=v if up else 0))
        drive_and_return(dev, "MIDI CC", send, [920, 512, 256, 768])
        # wrong MIDI channel must be ignored: full value on channel 6 would drive fader 1 to the top
        out.send(mido.Message("control_change", channel=5, control=1, value=127))
        time.sleep(0.8)
        top = positions(dev)[0]
        bt.check(top < 400, "MIDI: a different MIDI channel is ignored", "fader 1 at %d" % top)
        # program change selects the page (only 1-4 are valid)
        if "pg" in dev.status():
            for prog in (2, 3, 1):
                out.send(mido.Message("program_change", channel=0, program=prog))
                end = time.time() + 2.0
                while time.time() < end and dev.status().get("pg") != prog:
                    time.sleep(0.1)
                bt.check(dev.status().get("pg") == prog, "MIDI: program change %d selects page %d" % (prog, prog),
                         "page %s" % dev.status().get("pg"))
    finally:
        out.close()


def test_midi_touch(dev):
    """Interactive: you move fader 1 by hand; the unit must send MIDI CC messages for it."""
    bt.section("MIDI transmit on touch (interactive)")
    try:
        import mido
    except ImportError:
        bt.record("SKIP", "MIDI touch", "needs mido + python-rtmidi")
        return
    names = [n for n in mido.get_input_names() if "FADER_X" in n]
    if not names:
        bt.record("FAIL", "MIDI: unit input port visible", "inputs: %s" % mido.get_input_names())
        return
    port = mido.open_input(names[0])
    try:
        for _ in port.iter_pending():
            pass
        channels = dev.channels()
        f = 0
        print("\n  >>> MOVE FADER %d by hand now (you have 15 seconds), and leave it near the MIDDLE <<<\n" % (f + 1), flush=True)
        seen = []
        end = time.time() + 15
        while time.time() < end:
            for m in port.iter_pending():
                if m.type == "control_change":
                    seen.append((m.control, m.value, m.channel))
            time.sleep(0.02)
        mine = [x for x in seen if x[0] == channels[f]]
        bt.check(bool(mine), "touching fader %d sends MIDI CC %d" % (f + 1, channels[f]), "%d messages seen" % len(mine))
        if mine:
            print("  (let go of the fader; checking the final value)", flush=True)
            time.sleep(1.5)
            for m in port.iter_pending():
                if m.type == "control_change" and m.control == channels[f]:
                    mine.append((m.control, m.value, m.channel))
            pos = dev.status()["f"][f]["p"]
            bt.check(abs(mine[-1][1] * 8 - pos) <= 24, "last value matches the fader position",
                     "CC value %d (x8 = %d), position %d" % (mine[-1][1], mine[-1][1] * 8, pos))
    finally:
        port.close()


# ------------------------------------------------------------------------------
# Driver
# ------------------------------------------------------------------------------

ALL = ["x32", "xair", "digico", "qlab", "eos", "midi"]


def run(dev, host, port=80, only=None, touch=False):
    only = only or ALL
    snd = bo.Sender(host)
    original = dict(uc.scrape(host, port))
    keep = {k: original[k] for k in ("op", "n5", "n6", "n7") if k in original}
    bt.record("INFO", "unit settings before the test", "mode %s, receive port %s, destination %s:%s" % (
        keep.get("op"), keep.get("n5"), keep.get("n6"), keep.get("n7")))
    try:
        if "x32" in only:
            uc.apply(host, {"op": OP_X32}, port, settle=SETTLE_S)
            test_x32(dev, snd, "X32", 10023)
        if "xair" in only:
            uc.apply(host, {"op": OP_XAIR}, port, settle=SETTLE_S)
            test_x32(dev, snd, "X Air", 10024)
        if "digico" in only:
            uc.apply(host, {"op": OP_DIGICO}, port, settle=SETTLE_S)
            test_digico(dev, snd, int(original.get("n7", 53000)))
        if "qlab" in only:
            uc.apply(host, {"op": OP_QLAB}, port, settle=SETTLE_S)
            test_qlab(dev, snd, 53001)
        if "eos" in only:
            test_eos(dev, host, port)
        if "midi" in only:
            uc.apply(host, {"op": OP_MIDI}, port, settle=SETTLE_S)
            test_midi(dev)
            if touch:
                test_midi_touch(dev)
    finally:
        bt.section("Restore the unit")
        uc.apply(host, keep, port, settle=SETTLE_S)
        after = dict(uc.scrape(host, port))
        bt.check(all(after.get(k) == v for k, v in keep.items()), "mode and ports restored", str(keep))


def main():
    ap = argparse.ArgumentParser(description="Receive tests for every console protocol")
    ap.add_argument("host", nargs="?", default="192.168.1.130")
    ap.add_argument("--port", type=int, default=80)
    ap.add_argument("--only", default="", help="comma list of: " + ",".join(ALL))
    ap.add_argument("--touch", action="store_true", help="also run the interactive MIDI transmit-on-touch test (you move a fader)")
    args = ap.parse_args()
    only = [x.strip().lower() for x in args.only.split(",") if x.strip()] or None
    dev = bt.Device(args.host, args.port)
    bt.section("Reach the unit")
    st = dev.status()
    bt.record("PASS", "unit reachable", "%d faders" % len(st["f"]))
    run(dev, args.host, args.port, only, args.touch)
    bt.print_section_times()
    counts = dict((k, sum(1 for r in bt.RESULTS if r[0] == k)) for k in ("PASS", "FAIL", "SKIP"))
    print("\n== Summary: %d passed, %d failed, %d skipped" % (counts["PASS"], counts["FAIL"], counts["SKIP"]))
    for status, name, detail in bt.RESULTS:
        if status == "FAIL":
            print("  FAIL: %s%s" % (name, (" - " + detail) if detail else ""))
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
