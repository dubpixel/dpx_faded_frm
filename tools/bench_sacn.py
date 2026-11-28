#!/usr/bin/env python3
# ================================================================================
# MODULE - Full sACN (E1.31) test suite for the FADER_X bench harness
# ================================================================================
# Receive, transmit and receive+transmit tests against a real (or mock) unit.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/bench_sacn.py
# Purpose: Puts the unit in sACN mode through its web form, runs the tests below,
#          then restores the unit's original mode and sACN settings.
# Dependencies: tools/bench_test.py (reporting, packet builder, Device),
#               tools/unit_config.py (form scrape/post). Standard library only.
#
# RX   levels follow (0 / 255 / 128 / 0), bad packets are ignored (wrong universe,
#      bad ACN id, truncated), changing the universe setting moves the listener.
# TX   keepalive packets: format, universe, priority, source name, stable CID,
#      sequence +1 per packet, ~800 ms cadence; priority and universe changes show
#      up on the wire. Optional interactive touch test (a human moves a fader).
# BIDI RX and TX enabled together: the unit still follows incoming levels and
#      keeps transmitting.
#
# Run via:  tools/bench_test.py HOST --sacn            (also in the GUI)
#
# ================================================================================

import socket
import struct
import time

import bench_test as bt
import unit_config as uc

ACN_ID = b"ASC-E1.17\x00\x00\x00"


# ------------------------------------------------------------------------------
# Packet parsing and validation
# ------------------------------------------------------------------------------

def parse_e131(pkt):
    """Returns a dict of the fields we check, or None if it is not E1.31-shaped."""
    if len(pkt) < 126:
        return None
    return {
        "len": len(pkt),
        "preamble": struct.unpack_from(">H", pkt, 0)[0],
        "acn_id": bytes(pkt[4:16]),
        "root_vector": struct.unpack_from(">I", pkt, 18)[0],
        "cid": bytes(pkt[22:38]),
        "frame_vector": struct.unpack_from(">I", pkt, 40)[0],
        "source": bytes(pkt[44:108]).split(b"\x00")[0].decode("ascii", "replace"),
        "priority": pkt[108],
        "seq": pkt[111],
        "universe": struct.unpack_from(">H", pkt, 113)[0],
        "prop_count": struct.unpack_from(">H", pkt, 123)[0],
        "start_code": pkt[125],
        "slots": bytes(pkt[126:638]),
    }


def packet_problems(p, universe, priority=None):
    """Human-readable list of what is wrong with a parsed packet (empty = fine)."""
    bad = []
    if p["len"] != 638:
        bad.append("length %d (expected 638)" % p["len"])
    if p["preamble"] != 0x0010:
        bad.append("preamble size 0x%04x" % p["preamble"])
    if p["acn_id"] != ACN_ID:
        bad.append("ACN packet identifier")
    if p["root_vector"] != 4:
        bad.append("root vector %d" % p["root_vector"])
    if p["frame_vector"] != 2:
        bad.append("framing vector %d" % p["frame_vector"])
    if p["universe"] != universe:
        bad.append("universe %d (expected %d)" % (p["universe"], universe))
    if p["prop_count"] != 513:
        bad.append("property count %d (expected 513)" % p["prop_count"])
    if p["start_code"] != 0:
        bad.append("DMX start code %d" % p["start_code"])
    if priority is not None and p["priority"] != priority:
        bad.append("priority %d (expected %d)" % (p["priority"], priority))
    return bad


class Listener(object):
    """Receives E1.31 on UDP `port`; joins the multicast group of `universe` unless join=False."""

    def __init__(self, universe, port=5568, iface=None, join=True):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        self.sock.bind(("", port))
        if join:
            group = socket.inet_aton("239.255.0.%d" % universe)
            self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                                 group + socket.inet_aton(iface or "0.0.0.0"))
        self.sock.settimeout(0.1)

    def collect(self, seconds, only_universe=None, stop_after=None):
        """Returns [(time, parsed)] for packets seen in `seconds`; with stop_after=N it returns
        as soon as N matching packets have arrived (the window is then only a timeout)."""
        out = []
        end = time.time() + seconds
        while time.time() < end:
            if stop_after is not None and len(out) >= stop_after:
                break
            if bt.ABORT.is_set():
                raise bt.Aborted()
            try:
                data, _ = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            p = parse_e131(data)
            if p and (only_universe is None or p["universe"] == only_universe):
                out.append((time.time(), p))
        return out

    def close(self):
        self.sock.close()


# ------------------------------------------------------------------------------
# Sending helpers (receive tests)
# ------------------------------------------------------------------------------

class Sender(object):
    def __init__(self, host, universe, unicast, iface):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.unicast = unicast
        self.host = host
        self.universe = universe
        self.seq = 0
        if not unicast:
            self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)
            if iface:
                self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface))

    def dest(self, universe=None):
        u = universe or self.universe
        return (self.host, 5568) if self.unicast else ("239.255.0.%d" % u, 5568)

    def send(self, slots, universe=None):
        self.seq += 1
        u = universe or self.universe
        self.sock.sendto(bt.build_e131(u, slots, self.seq), self.dest(u))

    def send_raw(self, data, universe=None):
        self.sock.sendto(data, self.dest(universe))

    def close(self):
        self.sock.close()


def slots_for(channels, enabled, level):
    slots = [0] * 512
    for i in enabled:
        ch = channels[i]
        if 1 <= ch <= 512:
            slots[ch - 1] = level
    return slots


def positions(dev, enabled):
    s = dev.status()
    return dict((i, s["f"][i]["p"]) for i in enabled)


def drive_to_level(dev, sender, channels, enabled, level, tol, timeout, universe=None):
    """Sends `level` on every enabled fader's channel until all reach it; returns {fader: seconds}."""
    want = level * 1023 // 255
    slots = slots_for(channels, enabled, level)
    t0 = time.time()
    reached = {}
    while time.time() - t0 < timeout and len(reached) < len(enabled):
        if bt.ABORT.is_set():
            raise bt.Aborted()
        sender.send(slots, universe)
        time.sleep(0.05)
        cur = positions(dev, enabled)
        for i in enabled:
            if i not in reached and abs(cur[i] - want) <= tol:
                reached[i] = time.time() - t0
    return reached


# ------------------------------------------------------------------------------
# The suite
# ------------------------------------------------------------------------------

def _without_sacn(fields):
    return [(k, v) for k, v in fields if not k.startswith("sc")]


def run(dev, universe=1, unicast=False, iface=None, tol=40, timeout_s=5.0,
        listen_port=5568, join=True, touch=False):
    host, port = dev.host, int(dev.base.rsplit(":", 1)[1])
    section = bt.section
    section("sACN: set up the unit")

    try:
        original = uc.scrape(host, port)
    except Exception as e:
        bt.record("FAIL", "read the unit's settings form", str(e))
        return
    orig_op = dict(original).get("op")
    bt.record("INFO", "original mode", "op=%s" % orig_op)

    saved = {}
    try:
        fields = uc.apply(host, {"op": uc.OP_SACN}, port) if orig_op != str(uc.OP_SACN) else original
        d = dict(fields)
        bt.check(d.get("op") == str(uc.OP_SACN), "unit switched to sACN mode", "op=%s" % d.get("op"))
        if d.get("op") != str(uc.OP_SACN):
            return
        saved = {"rx": "sc1" in d, "tx": "sc2" in d, "universe": d.get("sc3", "1"), "priority": d.get("sc4", "100")}
        if "scp" in d:
            bt.record("INFO", "sACN settings before the test",
                      "RX %s, TX %s, universe %s, priority %s" % (
                          "on" if saved["rx"] else "off", "on" if saved["tx"] else "off",
                          saved["universe"], saved["priority"]))
        else:
            bt.record("INFO", "older firmware (no scp marker)",
                      "switching mode may have zeroed the sACN flags; original values unknown (fixed in 1.8.3)")

        st = dev.status()
        channels = dev.channels()
        enabled = [i for i, f in enumerate(st["f"]) if f["m"] >= 0]
        if not enabled:
            bt.record("FAIL", "any enabled fader", "all faders report disabled")
            return

        _rx_tests(dev, host, port, universe, unicast, iface, tol, timeout_s, channels, enabled)
        _tx_tests(dev, host, port, universe, iface, listen_port, join, channels, enabled, touch)
        _bidi_tests(dev, host, port, universe, unicast, iface, tol, timeout_s, listen_port, join, channels, enabled)
    except bt.Aborted:
        bt.record("INFO", "sACN tests aborted", "restoring the unit")
    except Exception as e:
        bt.record("FAIL", "sACN suite stopped by an error", "%s: %s" % (type(e).__name__, e))
    finally:
        _restore(host, port, original, orig_op, saved)


def _restore(host, port, original, orig_op, saved):
    section = bt.section
    section("sACN: restore the unit")
    try:
        if saved:
            uc.apply(host, uc.sacn_updates(rx=saved["rx"], tx=saved["tx"],
                                           universe=saved["universe"], priority=saved["priority"]), port)
        final = uc.apply(host, {"op": orig_op}, port)
        same = _without_sacn(uc.comparable(final)) == _without_sacn(uc.comparable(original))
        bt.check(dict(final).get("op") == orig_op, "original mode restored", "op=%s" % orig_op)
        bt.check(same, "all other settings identical to before")
    except Exception as e:
        bt.record("FAIL", "restore the unit", "%s: %s - restore the mode in the web UI by hand" % (type(e).__name__, e))


def _rx_tests(dev, host, port, universe, unicast, iface, tol, timeout_s, channels, enabled):
    section = bt.section
    uc.apply(host, uc.sacn_updates(rx=True, tx=False, universe=universe, priority=100), port)

    # Level sweep (existing test: also checks the mode and reports per fader timings).
    bt.test_sacn(dev, universe, unicast, iface, tol, timeout_s)

    section("sACN receive: bad packets are ignored")
    sender = Sender(host, universe, unicast, iface)
    try:
        drive_to_level(dev, sender, channels, enabled, 128, tol, timeout_s)
        base = bt.settled_positions(dev, enabled)
        slots = slots_for(channels, enabled, 255)
        good = bt.build_e131(universe, slots, 1)

        bad_id = bytearray(good)
        bad_id[4:16] = b"NOT-E1.17\x00\x00\x00"

        cases = [
            ("wrong universe", lambda: sender.send(slots, universe + 1)),
            ("bad ACN identifier", lambda: sender.send_raw(bytes(bad_id), universe)),
            ("truncated packet (100 bytes)", lambda: sender.send_raw(good[:100], universe)),
        ]
        for name, fire in cases:
            end = time.time() + 0.6
            while time.time() < end:
                fire()
                time.sleep(0.05)
            now = positions(dev, enabled)
            moved = [i + 1 for i in enabled if abs(now[i] - base[i]) > tol]
            bt.check(not moved, "%s is ignored" % name,
                     ("faders %s moved" % moved) if moved else "positions held")
        # ...and the unit must still obey a good packet afterwards.
        reached = drive_to_level(dev, sender, channels, enabled, 255, tol, timeout_s)
        bt.check(len(reached) == len(enabled), "good packets still work afterwards")
        drive_to_level(dev, sender, channels, enabled, 0, tol, timeout_s)

        section("sACN receive: universe setting")
        other = universe + 1
        uc.apply(host, uc.sacn_updates(universe=other), port)
        base = bt.settled_positions(dev, enabled)
        end = time.time() + 0.6
        while time.time() < end:
            sender.send(slots_for(channels, enabled, 255), universe)   # old universe
            time.sleep(0.05)
        now = positions(dev, enabled)
        moved = [i + 1 for i in enabled if abs(now[i] - base[i]) > tol]
        bt.check(not moved, "old universe %d ignored after switching to %d" % (universe, other))
        reached = drive_to_level(dev, sender, channels, enabled, 255, tol, timeout_s, universe=other)
        bt.check(len(reached) == len(enabled), "new universe %d is obeyed" % other)
        drive_to_level(dev, sender, channels, enabled, 0, tol, timeout_s, universe=other)
    finally:
        # No re-apply of the universe here: _tx_tests (or _restore on an abort) sets it next.
        sender.close()


def _tx_tests(dev, host, port, universe, iface, listen_port, join, channels, enabled, touch):
    section = bt.section
    section("sACN transmit (keepalive stream)")
    uc.apply(host, uc.sacn_updates(rx=False, tx=True, universe=universe, priority=150), port)

    lst = Listener(universe, listen_port, iface, join)
    try:
        # Keepalive is ~0.8 s. 4.5 s holds 5 packets, enough margin when the Mac receives multicast
        # over Wi-Fi (which drops packets); a 3.6 s window failed on hardware for that reason.
        window = 4.5
        pkts = lst.collect(window, only_universe=universe)
        bt.check(len(pkts) >= 3, "unit transmits keepalive packets", "%d packets in %.1f s" % (len(pkts), window))
        if len(pkts) < 2:
            if not pkts:
                bt.record("INFO", "no packets seen",
                          "check the Mac's network interface (--iface IP), multicast routing and the unit's TX flag")
            return
        problems = [(i, packet_problems(p, universe, 150)) for i, (t, p) in enumerate(pkts)]
        problems = [x for x in problems if x[1]]
        bt.check(not problems, "every packet is valid E1.31, universe %d, priority 150" % universe,
                 ("first problem: %s" % problems[0][1]) if problems else "%d packets checked" % len(pkts))

        first = pkts[0][1]
        bt.check(first["source"].startswith("FADER_X"), "source name", repr(first["source"]))
        bt.check(first["cid"].startswith(b"FDRX"), "CID prefix 'FDRX' + MAC", first["cid"][:10].hex())
        bt.check(len(set(p["cid"] for t, p in pkts)) == 1, "CID is stable across packets")

        seqs = [p["seq"] for t, p in pkts]
        steps = [(b - a) % 256 for a, b in zip(seqs, seqs[1:])]
        # The unit adds 1 per packet it sends. A step of 2 or 3 means the RECEIVER missed packets on
        # the way (common for multicast over Wi-Fi), so it is reported, not failed; a repeat,
        # reordering or a big jump is a real fault.
        bt.check(all(1 <= x <= 3 for x in steps), "sequence number increments by 1", "steps %s" % sorted(set(steps)))
        missed = sum(x - 1 for x in steps if 1 < x <= 3)
        if missed:
            bt.record("INFO", "packets lost before the tester", "%d of %d (Wi-Fi multicast? use a wired --iface)" % (
                missed, missed + len(pkts)))

        # Send period = elapsed time / packets the unit says it sent (its sequence counter), so lost
        # packets and multicast arriving in bursts (Wi-Fi) do not distort it.
        sent = sum(steps)
        elapsed = pkts[-1][0] - pkts[0][0]
        period = elapsed / sent if sent else 0.0
        bt.check(0.6 <= period <= 1.0, "keepalive about every 800 ms", "average %.2f s over %d packets sent" % (period, sent))

        # Priority and universe changes must show up on the wire.
        uc.apply(host, uc.sacn_updates(priority=77), port)
        pkts = lst.collect(2.5, only_universe=universe, stop_after=2)
        bt.check(bool(pkts) and all(p["priority"] == 77 for t, p in pkts[-2:]),
                 "priority change to 77 appears on the wire",
                 "last priorities %s" % [p["priority"] for t, p in pkts[-3:]])
    finally:
        lst.close()

    other = universe + 1
    uc.apply(host, uc.sacn_updates(universe=other), port)
    lst = Listener(other, listen_port, iface, join)
    try:
        pkts = lst.collect(2.5, only_universe=other, stop_after=1)
        bt.check(bool(pkts), "universe change to %d: packets arrive for the new universe" % other,
                 "%d packets" % len(pkts))
    finally:
        lst.close()
    if touch:
        # Only the interactive test listens on the original universe; the bidi step re-applies
        # universe and priority itself, so the extra save is needed only here.
        uc.apply(host, uc.sacn_updates(universe=universe, priority=100), port)
        _touch_test(dev, host, universe, iface, listen_port, join, channels, enabled)
    else:
        bt.record("SKIP", "touch-triggered transmit", "needs a human: rerun with --sacn-touch and move a fader when asked")


def _touch_test(dev, host, universe, iface, listen_port, join, channels, enabled):
    section = bt.section
    section("sACN transmit: touch (interactive)")
    f = enabled[0]
    ch = channels[f]
    lst = Listener(universe, listen_port, iface, join)
    try:
        print("\n  >>> MOVE FADER %d by hand now (you have 15 seconds) <<<\n" % (f + 1))
        samples = []
        seen = []
        end = time.time() + 15
        while time.time() < end:
            pk = lst.collect(0.3, only_universe=universe)
            seen.extend(pk)
            samples.append((time.time(), dev.status()["f"][f]["p"]))
        values = [p["slots"][ch - 1] for t, p in seen]
        changed = len(set(values)) > 1
        bt.check(changed, "fader %d movement is sent on channel %d" % (f + 1, ch),
                 "slot values seen: %s" % sorted(set(values))[:8])
        if changed and samples:
            # Hands off now: wait for the unit's next keepalive (every 0.8 s) so the last packet we
            # compare carries the fader's FINAL position, not one from mid-move.
            print("  (let go of the fader; waiting for it to settle, then checking the final value)", flush=True)
            # Wait until the unit reports the fader at rest (not touched) for ~1 s, up to 10 s: comparing
            # while the hand is still on it measured the hand, not the unit.
            rest_since = None
            wait_end = time.time() + 10
            while time.time() < wait_end:
                lst.collect(0.2, only_universe=universe)
                if dev.status()["f"][f]["m"] == 0:
                    rest_since = rest_since or time.time()
                    if time.time() - rest_since >= 1.0:
                        break
                else:
                    rest_since = None
            tail = lst.collect(2.4, only_universe=universe)
            seen.extend(tail)
            values = [p["slots"][ch - 1] for t, p in seen]
            final_pos = dev.status()["f"][f]["p"]
            sent = values[-1]
            expected = final_pos * 255 // 1023
            bt.check(abs(sent - expected) <= 12, "transmitted value matches the fader position",
                     "slot %d, position %d (~%d)" % (sent, final_pos, expected))
    finally:
        lst.close()


def _bidi_tests(dev, host, port, universe, unicast, iface, tol, timeout_s, listen_port, join, channels, enabled):
    section = bt.section
    section("sACN receive + transmit together")
    uc.apply(host, uc.sacn_updates(rx=True, tx=True, universe=universe, priority=100), port)
    sender = Sender(host, universe, unicast, iface)
    lst = Listener(universe, listen_port, iface, join)
    try:
        reached = drive_to_level(dev, sender, channels, enabled, 255, tol, timeout_s)
        bt.check(len(reached) == len(enabled), "receive still works with transmit on")
        pkts = lst.collect(2.5, only_universe=universe, stop_after=2)
        bt.check(len(pkts) >= 2, "transmit keeps running while receiving", "%d packets in 2.5 s" % len(pkts))
        drive_to_level(dev, sender, channels, enabled, 0, tol, timeout_s)
    finally:
        # No save here: _restore writes the original RX/TX flags straight after.
        sender.close()
        lst.close()
