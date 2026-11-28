#!/usr/bin/env python3
# ================================================================================
# MODULE - Read and change a unit's web-UI settings from a script
# ================================================================================
# Scrapes the config form exactly as a browser would submit it, lets a test change
# a few fields, and puts everything back afterwards.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/unit_config.py
# Purpose: Used by bench_sacn.py to switch operation mode and sACN settings and to
#          restore the unit when the test ends.
# Dependencies: Python 3.7+ standard library
#
# Why the whole form: the firmware writes 0 for every checkbox missing from a
# POST (rotated flag, page-control flags, ...), so a partial POST would silently
# change settings. We always resubmit every field the page shows, changing only
# what the caller asks for. The session token field must be first in the body.
#
# Mode numbers (select name "op"): 1 MIDI, 2 MIDI no motor, 3 QLab, 6 Eos,
# 7 DiGiCo, 8 X32, 9 XAir, 11 sACN.
#
# ================================================================================

import socket
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

OP_MIDI = 1
OP_SACN = 11


class _FormParser(HTMLParser):
    """Collects (name, value) pairs the way a browser would submit them."""

    def __init__(self):
        HTMLParser.__init__(self)
        self.fields = []
        self._select = None
        self._options = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "input":
            name = a.get("name")
            kind = (a.get("type") or "text").lower()
            if not name or kind in ("submit", "button"):
                return
            if kind in ("checkbox", "radio"):
                if "checked" in a:
                    self.fields.append((name, a.get("value", "on")))
            else:
                self.fields.append((name, a.get("value", "")))
        elif tag == "select":
            self._select = a.get("name")
            self._options = []
        elif tag == "option" and self._select:
            self._options.append((a.get("value", ""), "selected" in a))

    def handle_endtag(self, tag):
        if tag == "select" and self._select:
            chosen = [v for v, sel in self._options if sel]
            value = chosen[0] if chosen else (self._options[0][0] if self._options else "")
            self.fields.append((self._select, value))
            self._select = None


def scrape(host, port=80, timeout=5):
    """Returns the form fields as a list of (name, value), in page order."""
    url = "http://%s:%d/" % (host, port)
    html = urllib.request.urlopen(url, timeout=timeout).read().decode("utf-8", "replace")
    parser = _FormParser()
    parser.feed(html)
    if not parser.fields or parser.fields[0][0] != "sessionToken":
        raise RuntimeError("config form not found (is this a FADER_X unit?)")
    return parser.fields


def post(host, fields, port=80, timeout=5):
    """POSTs the fields to /apply in one TCP segment burst; returns the first bytes of the reply."""
    body = urllib.parse.urlencode(fields)
    request = ("POST /apply HTTP/1.1\r\nHost: %s\r\nContent-Type: application/x-www-form-urlencoded\r\n"
               "Content-Length: %d\r\n\r\n%s") % (host, len(body), body)
    sock = socket.create_connection((host, port), timeout=timeout)
    try:
        sock.sendall(request.encode())
        sock.settimeout(3)
        try:
            return sock.recv(200)
        except socket.timeout:
            return b""
    finally:
        sock.close()


def as_dict(fields):
    return dict(fields)


def with_values(fields, updates):
    """Copy of fields with `updates` (name -> value; None removes the field) applied.
    Unknown names are inserted right after the mode select, which is where the
    sACN panel appears in the page."""
    out = []
    pending = dict(updates)
    for name, value in fields:
        if name in pending:
            new = pending.pop(name)
            if new is not None:
                out.append((name, str(new)))
        else:
            out.append((name, value))
    insert_at = next((i + 1 for i, (n, _) in enumerate(out) if n == "op"), len(out))
    for name, value in pending.items():
        if value is not None:
            out.insert(insert_at, (name, str(value)))
            insert_at += 1
    return out


def apply(host, updates, port=80, settle=2.0):
    """Scrapes the current form, applies `updates`, posts it, waits, returns the new form.

    After a save the unit replays a ~1.4 s startup animation before it processes input, so
    nothing is sent for `settle` seconds (keep it >= 1.6). Instead of a blind longer sleep
    the web page is then polled until it answers, which returns as soon as the unit is up."""
    post(host, with_values(scrape(host, port), updates), port)
    time.sleep(settle)
    last = None
    for _ in range(20):                 # up to ~10 s more if the unit is slow to come back
        try:
            return scrape(host, port)
        except Exception as e:          # not answering yet (still animating / rebinding)
            last = e
            time.sleep(0.5)
    raise last


def sacn_updates(rx=None, tx=None, universe=None, priority=None):
    """Form updates for the sACN panel. Includes the panel marker (scp) so firmware
    >= 1.8.3 treats unchecked boxes as 'off'. A checkbox is sent only when on."""
    u = {"scp": "1"}
    if rx is not None:
        u["sc1"] = "on" if rx else None
    if tx is not None:
        u["sc2"] = "on" if tx else None
    if universe is not None:
        u["sc3"] = universe
    if priority is not None:
        u["sc4"] = priority
    return u


def comparable(fields):
    """Fields minus the per-page session token, for before/after comparisons."""
    return [(k, v) for k, v in fields if k != "sessionToken"]
