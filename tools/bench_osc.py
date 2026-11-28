#!/usr/bin/env python3
# ================================================================================
# MODULE - OSC (raw) mode test suite for the FADER_X bench harness
# ================================================================================
# Tests the raw OSC operation mode (firmware 1.10.0+): receive, bad addresses,
# prefix and port changes, /page control, and (interactive) transmit on touch.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/bench_osc.py
# Purpose: Switches the unit to OSC (raw) mode through its web form, runs the tests,
#          and restores the unit's original mode, ports and page-control port.
# Dependencies: tools/bench_test.py (reporting, Device), tools/unit_config.py.
#               Standard library only.
#
# Run via:  tools/bench_test.py HOST --osc [--osc-touch]      (also in the GUI)
#
# ================================================================================

import socket
import struct
import time

import bench_test as bt
import unit_config as uc

OP_OSC = 12


# ------------------------------------------------------------------------------
# Minimal OSC encode / decode (messages only, no bundles)
# ------------------------------------------------------------------------------

def _pad(b):
    return b + b"\x00" * (4 - len(b) % 4)


def osc_message(address, *args):
    types = ","
    payload = b""
    for a in args:
        if isinstance(a, float):
            types += "f"
            payload += struct.pack(">f", a)
        else:
            types += "i"
            payload += struct.pack(">i", int(a))
    return _pad(address.encode()) + _pad(types.encode()) + payload


def parse_osc(data):
    """Returns (address, [args]) or None."""
    try:
        end = data.index(b"\x00")
        address = data[:end].decode()
        pos = (end // 4 + 1) * 4
        tend = data.index(b"\x00", pos)
        types = data[pos + 1:tend].decode()
        pos = (tend // 4 + 1) * 4
        args = []
        for t in types:
            if t == "f":
                args.append(struct.unpack_from(">f", data, pos)[0])
            elif t == "i":
                args.append(struct.unpack_from(">i", data, pos)[0])
            else:
                return address, args
            pos += 4
        return address, args
    except (ValueError, struct.error, UnicodeDecodeError):
        return None


# ------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------

def osc_updates(rx=None, tx=None, prefix=None, fmt=None):
    """Form updates for the OSC (raw) panel; includes the panel marker (ocp)."""
    u = {"ocp": "1"}
    if rx is not None:
        u["oc1"] = "on" if rx else None
    if tx is not None:
        u["oc2"] = "on" if tx else None
    if prefix is not None:
        u["oc3"] = prefix
    if fmt is not None:
        u["oc4"] = fmt
    return u


def local_ip_for(host):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((host, 80))
        return s.getsockname()[0]
    finally:
        s.close()


class Sender(object):
    def __init__(self, host):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.host = host

    def send(self, port, address, *args):
        self.sock.sendto(osc_message(address, *args), (self.host, port))

    def send_raw(self, port, data):
        self.sock.sendto(data, (self.host, port))

    def close(self):
        self.sock.close()


def positions(dev, enabled):
    s = dev.status()
    return dict((i, s["f"][i]["p"]) for i in enabled)


def drive_to(dev, snd, port, prefix, channels, enabled, value, want, tol, timeout):
    """Sends `value` to every enabled fader's channel until each reaches `want` (0-1023)."""
    t0 = time.time()
    reached = {}
    while time.time() - t0 < timeout and len(reached) < len(enabled):
        if bt.ABORT.is_set():
            raise bt.Aborted()
        for i in enabled:
            snd.send(port, "%s/%d" % (prefix, channels[i]), value)
        time.sleep(0.05)
        cur = positions(dev, enabled)
        for i in enabled:
            if i not in reached and abs(cur[i] - want) <= tol:
                reached[i] = time.time() - t0
    return reached


def holds(dev, enabled, base, tol, seconds, fire):
    """Calls fire() repeatedly for `seconds`; True if no enabled fader moved more than tol from base."""
    end = time.time() + seconds
    while time.time() < end:
        fire()
        time.sleep(0.05)
    now = positions(dev, enabled)
    moved = [i + 1 for i in enabled if abs(now[i] - base[i]) > tol]
    return not moved, moved


def page_of(dev):
    return dev.status().get("pg")


def wait_page(dev, want, timeout=1.0):
    """Polls until the unit reports page `want` (returns as soon as it does); the timeout is
    at least the fixed sleep it replaces, so a slow unit still passes."""
    bt.wait_until(lambda: page_of(dev) == want, timeout)
    return page_of(dev)


# ------------------------------------------------------------------------------
# The suite
# ------------------------------------------------------------------------------

def _without_osc(fields):
    return [(k, v) for k, v in fields if not k.startswith("oc")]


def run(dev, rx_port=9000, tx_port=9001, page_port=29979, tol=40, timeout_s=4.0, touch=False):
    host, port = dev.host, int(dev.base.rsplit(":", 1)[1])
    bt.section("OSC (raw): set up the unit")

    code, html = dev.get("/")
    if "value='12'" not in html:
        bt.record("SKIP", "OSC (raw) mode", "firmware has no OSC (raw) mode (needs 1.10.0 or newer)")
        return

    try:
        original = uc.scrape(host, port)
    except Exception as e:
        bt.record("FAIL", "read the unit's settings form", str(e))
        return
    od = dict(original)
    orig_op = od.get("op")
    snd = Sender(host)
    saved = {}
    try:
        # Switch with the plain form first: the firmware keeps its stored OSC settings, and the panel
        # that appears shows them, so we can restore them afterwards.
        fields = uc.apply(host, {"op": OP_OSC}, port)
        d = dict(fields)
        bt.check(d.get("op") == str(OP_OSC), "unit switched to OSC (raw) mode", "op=%s" % d.get("op"))
        if d.get("op") != str(OP_OSC):
            return
        saved = {"rx": "oc1" in d, "tx": "oc2" in d, "prefix": d.get("oc3", "/fader"), "fmt": d.get("oc4", "0")}
        bt.record("INFO", "OSC settings before the test",
                  "rx %s, tx %s, prefix %s, send format %s, receive port %s, destination %s:%s, page port %s" % (
                      "on" if saved["rx"] else "off", "on" if saved["tx"] else "off", saved["prefix"], saved["fmt"],
                      od.get("n5"), od.get("n6"), od.get("n7"), od.get("p3")))

        me = local_ip_for(host)
        base_net = {"n5": rx_port, "n6": me, "n7": tx_port, "p3": page_port}
        uc.apply(host, dict(base_net, **osc_updates(rx=True, tx=True, prefix="/fader", fmt=0)), port)

        st = dev.status()
        enabled = [i for i, f in enumerate(st["f"]) if f["m"] >= 0]
        if not enabled:
            bt.record("FAIL", "any enabled fader", "all faders report disabled")
            return
        snd.send(page_port, "/page", 1)
        wait_page(dev, 1, 0.5)
        channels = dev.channels()

        _rx_tests(dev, snd, rx_port, page_port, channels, enabled, base_net, host, port, tol, timeout_s)
        _page_tests(dev, snd, rx_port, page_port, base_net, host, port)
        if touch:
            _touch_test(dev, tx_port, channels, enabled)
        else:
            bt.record("SKIP", "touch-triggered transmit",
                      "needs a human: rerun with --osc-touch and move a fader when asked")
    except bt.Aborted:
        bt.record("INFO", "OSC tests aborted", "restoring the unit")
    except Exception as e:
        bt.record("FAIL", "OSC suite stopped by an error", "%s: %s" % (type(e).__name__, e))
    finally:
        snd.close()
        _restore(host, port, original, od, orig_op, saved)


def _restore(host, port, original, od, orig_op, saved):
    bt.section("OSC (raw): restore the unit")
    try:
        if saved:
            back = {"n5": od.get("n5"), "n6": od.get("n6"), "n7": od.get("n7"), "p3": od.get("p3")}
            uc.apply(host, dict(back, **osc_updates(rx=saved["rx"], tx=saved["tx"],
                                                    prefix=saved["prefix"], fmt=saved["fmt"])), port)
        final = uc.apply(host, {"op": orig_op}, port)
        same = _without_osc(uc.comparable(final)) == _without_osc(uc.comparable(original))
        bt.check(dict(final).get("op") == orig_op, "original mode restored", "op=%s" % orig_op)
        bt.check(same, "all other settings identical to before (ports, page port, ...)")
    except Exception as e:
        bt.record("FAIL", "restore the unit", "%s: %s - restore the mode and ports in the web UI by hand" % (type(e).__name__, e))


def _rx_tests(dev, snd, rx_port, page_port, channels, enabled, base_net, host, port, tol, timeout_s):
    bt.section("OSC (raw): receive")
    n = len(enabled)

    for value, want in ((0.0, 0), (1.0, 1023), (0.5, 512), (0.0, 0)):
        r = drive_to(dev, snd, rx_port, "/fader", channels, enabled, value, want, tol, timeout_s)
        bt.check(len(r) == n, "float %.1f moves every fader to %d" % (value, want),
                 ("%.1f s" % max(r.values())) if len(r) == n else "reached %d of %d" % (len(r), n))
    for value, want in ((1023, 1023), (0, 0), (512, 512), (0, 0)):
        r = drive_to(dev, snd, rx_port, "/fader", channels, enabled, value, want, tol, timeout_s)
        bt.check(len(r) == n, "int %d moves every fader to %d" % (value, want))

    # Park at the middle, then throw things that must NOT move a fader.
    drive_to(dev, snd, rx_port, "/fader", channels, enabled, 0.5, 512, tol, timeout_s)
    base = bt.settled_positions(dev, enabled)
    ch = channels[enabled[0]]
    junk = [
        ("another prefix", "/other/%d" % ch),
        ("extra path segment", "/fader/%d/x" % ch),
        ("channel with trailing text", "/fader/%dx" % ch),
        ("prefix typo", "/faderx/%d" % ch),
        ("no channel", "/fader"),
        ("channel 0", "/fader/0"),
    ]
    for name, address in junk:
        ok, moved = holds(dev, enabled, base, tol, 0.6, lambda a=address: snd.send(rx_port, a, 1.0))
        bt.check(ok, "ignored: %s (%s)" % (name, address), ("faders %s moved" % moved) if moved else "")
    ok, moved = holds(dev, enabled, base, tol, 0.6,
                      lambda: snd.send_raw(rx_port, osc_message("/fader/%d" % ch, 1.0)[:9]))
    bt.check(ok, "ignored: truncated message")

    # Receive off: faders ignore values, but /page still works.
    uc.apply(host, osc_updates(rx=False), port)
    base = bt.settled_positions(dev, enabled)
    ok, moved = holds(dev, enabled, base, tol, 0.6, lambda: snd.send(rx_port, "/fader/%d" % ch, 1.0))
    bt.check(ok, "receive disabled: values ignored")
    snd.send(rx_port, "/page", 2)
    wait_page(dev, 2, 0.6)
    bt.check(page_of(dev) == 2, "receive disabled: /page still works", "page %s" % page_of(dev))
    snd.send(rx_port, "/page", 1)
    wait_page(dev, 1, 0.4)

    # Prefix change (the form sends '/mix' URL-encoded as %2Fmix; the firmware must decode it).
    # Receive is switched back on in the same save (one save, not two, saves a 2 s settle).
    uc.apply(host, osc_updates(rx=True, prefix="/mix"), port)
    base = bt.settled_positions(dev, enabled)
    ok, moved = holds(dev, enabled, base, tol, 0.6, lambda: snd.send(rx_port, "/fader/%d" % ch, 1.0))
    bt.check(ok, "after prefix -> /mix the old /fader prefix is ignored")
    r = drive_to(dev, snd, rx_port, "/mix", channels, enabled, 1.0, 1023, tol, timeout_s)
    bt.check(len(r) == n, "the new prefix /mix is obeyed")
    uc.apply(host, osc_updates(prefix="nonsense"), port)    # no leading slash: firmware falls back to /fader
    r = drive_to(dev, snd, rx_port, "/fader", channels, enabled, 0.0, 0, tol, timeout_s)
    bt.check(len(r) == n, "an invalid prefix falls back to /fader")

    # Receive port change (the prefix is put back to /fader in the same save).
    new_port = rx_port + 100
    uc.apply(host, dict(osc_updates(prefix="/fader"), n5=new_port), port)
    base = bt.settled_positions(dev, enabled)
    ok, moved = holds(dev, enabled, base, tol, 0.6, lambda: snd.send(rx_port, "/fader/%d" % ch, 1.0))
    bt.check(ok, "after the Receive Port changes to %d the old port %d is ignored" % (new_port, rx_port))
    r = drive_to(dev, snd, new_port, "/fader", channels, enabled, 1.0, 1023, tol, timeout_s)
    bt.check(len(r) == n, "the new Receive Port %d is obeyed" % new_port)
    drive_to(dev, snd, new_port, "/fader", channels, enabled, 0.0, 0, tol, timeout_s)
    uc.apply(host, {"n5": rx_port}, port)


def _page_tests(dev, snd, rx_port, page_port, base_net, host, port):
    bt.section("OSC (raw): page control")
    st = dev.status()
    if "pg" not in st:
        bt.record("SKIP", "page control", "status has no page field (needs firmware 1.8.6 or newer)")
        return

    for target in (2, 3, 1):
        snd.send(page_port, "/page", target)
        wait_page(dev, target, 0.6)
        bt.check(page_of(dev) == target, "/page %d on the page port %d" % (target, page_port), "page %s" % page_of(dev))
    snd.send(rx_port, "/page", 2)
    wait_page(dev, 2, 0.6)
    bt.check(page_of(dev) == 2, "/page 2 on the receive port %d too" % rx_port, "page %s" % page_of(dev))
    snd.send(rx_port, "/page", 1)
    wait_page(dev, 1, 0.4)

    snd.send(page_port, "/page", 9)   # out of range
    time.sleep(0.4)     # negative check: must stay on page 1
    bt.check(page_of(dev) == 1, "/page 9 (out of range) is ignored", "page %s" % page_of(dev))

    other = page_port + 1
    uc.apply(host, {"p3": other}, port)
    snd.send(page_port, "/page", 3)
    time.sleep(0.5)     # negative check: old port must be ignored
    bt.check(page_of(dev) == 1, "after the page port changes to %d the old port is ignored" % other, "page %s" % page_of(dev))
    snd.send(other, "/page", 3)
    wait_page(dev, 3, 0.6)
    bt.check(page_of(dev) == 3, "the new page port %d is obeyed" % other, "page %s" % page_of(dev))
    snd.send(other, "/page", 1)
    wait_page(dev, 1, 0.4)
    uc.apply(host, {"p3": page_port}, port)


def _touch_test(dev, tx_port, channels, enabled):
    bt.section("OSC (raw): transmit on touch (interactive)")
    f = enabled[0]
    ch = channels[f]
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", tx_port))
    sock.settimeout(0.2)
    try:
        print("\n  >>> MOVE FADER %d by hand now (you have 15 seconds) <<<\n" % (f + 1))
        seen = []
        end = time.time() + 15
        while time.time() < end:
            try:
                data, _ = sock.recvfrom(1024)
            except socket.timeout:
                continue
            m = parse_osc(data)
            if m:
                seen.append(m)
        mine = [(a, args) for a, args in seen if a == "/fader/%d" % ch and args]
        bt.check(bool(mine), "touching fader %d sends /fader/%d" % (f + 1, ch), "%d messages seen" % len(mine))
        if mine:
            last = mine[-1][1][0]
            pos = dev.status()["f"][f]["p"]
            bt.check(isinstance(last, float) and 0.0 <= last <= 1.0, "value is a float between 0 and 1", repr(last))
            bt.check(abs(last - pos / 1023.0) <= 0.05, "value matches the fader position",
                     "sent %.3f, position %d (%.3f)" % (last, pos, pos / 1023.0))
    finally:
        sock.close()
