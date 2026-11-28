#!/usr/bin/env python3
# ================================================================================
# SCRIPT - FADER_X bench test GUI
# ================================================================================
# A local web app front end for tools/bench_test.py: live fader view, hold-to-drive
# buttons, one-click test groups, results table and a copyable report.
# ================================================================================
# PROJECT: dpx_faded_frm
# ================================================================================
#
# File: tools/bench_gui.py
# Purpose: Starts a small server on 127.0.0.1 and opens your browser. The server
#          talks to the unit (the browser can't call it directly: no CORS headers)
#          and runs the same test functions as the command-line harness.
# Dependencies: Python 3.7+ standard library, tools/bench_test.py. pyserial only
#               for the serial test group.
#
# Run:  tools/bench_gui.py            (then use the page that opens)
#       tools/bench_gui.py --port 8765 --host 192.168.1.130 --no-browser
#
# Safety: binds to localhost only, because it can drive motors. Tests that move
# faders need the confirmation box ticked, and "Emergency stop" is always live.
#
# ================================================================================

import argparse
import json
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bench_test as bt  # noqa: E402


# ------------------------------------------------------------------------------
# Run state (one test run at a time)
# ------------------------------------------------------------------------------

class Run(object):
    def __init__(self):
        self.lock = threading.Lock()
        self.events = []          # {"kind","status","name","detail"}
        self.running = False
        self.title = ""
        self.started = 0.0
        self.finished = 0.0

    def add(self, kind, a, b="", c=""):
        with self.lock:
            if kind == "section":
                self.events.append({"kind": "section", "name": a})
            else:
                self.events.append({"kind": "result", "status": a, "name": b, "detail": c})

    def snapshot(self, since):
        with self.lock:
            ev = self.events[since:]
            counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
            for e in self.events:
                if e["kind"] == "result" and e["status"] in counts:
                    counts[e["status"]] += 1
            return {"events": ev, "next": len(self.events), "running": self.running,
                    "counts": counts, "title": self.title}

    def report(self):
        with self.lock:
            lines = ["FADER_X bench test report", self.title,
                     time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.finished or time.time())), ""]
            for e in self.events:
                if e["kind"] == "section":
                    lines.append("")
                    lines.append("== " + e["name"])
                else:
                    lines.append("  [%s] %s%s" % (e["status"], e["name"],
                                                  (" - " + e["detail"]) if e["detail"] else ""))
            return "\n".join(lines) + "\n"


RUN = Run()
bt.LISTENERS.append(RUN.add)


def run_tests(opts):
    """Runs the selected groups; called on a worker thread."""
    bt.RESULTS[:] = []
    bt.ABORT.clear()
    dev = bt.Device(opts["host"], int(opts.get("port", 80)))
    speed = max(60, min(255, int(opts.get("speed", 160))))
    tests = set(opts.get("tests", []))
    expect_rev = opts.get("expect_rev")
    expect_dis = opts.get("expect_disabled")
    if expect_dis:
        expect_dis = sorted(int(x) for x in str(expect_dis).split(",") if x.strip())
    else:
        expect_dis = None

    try:
        reachable = bt.test_web(dev, int(expect_rev) if expect_rev not in (None, "") else None, expect_dis) is not None
        if reachable and "motors" in tests:
            bt.test_motors(dev, speed, int(opts.get("drive_ms", 400)))
            bt.test_deadman(dev, speed)
            bt.test_lockout(dev, speed)
        if reachable and "travel" in tests:
            bt.test_travel(dev, speed)
        if reachable and "calibrate" in tests:
            bt.test_calibration(dev, speed)
        if reachable and "osc" in tests:
            import bench_osc
            bench_osc.run(dev, tol=40)
        if reachable and "sacn" in tests:
            import bench_sacn
            bench_sacn.run(dev, int(opts.get("sacn_universe", 1)), bool(opts.get("sacn_unicast")),
                           opts.get("iface") or None, 40, 5.0)
        if "serial" in tests and opts.get("serial_port"):
            bt.test_serial(opts["serial_port"], dev if reachable else None, speed)
    except bt.Aborted:
        bt.record("INFO", "run aborted", "stopped by user")
    except Exception as e:  # keep the GUI alive whatever a test does
        bt.record("FAIL", "run stopped by an error", "%s: %s" % (type(e).__name__, e))
    finally:
        try:
            stop_all(dev)
        except Exception:
            pass
        with RUN.lock:
            RUN.running = False
            RUN.finished = time.time()


def stop_all(dev):
    """Best-effort stop of every motor (used by Emergency stop and after each run)."""
    for f in range(8):
        try:
            dev.drive(f, 0, 0)
        except Exception:
            return


def list_ports():
    try:
        from serial.tools import list_ports as lp
        return [p.device for p in lp.comports() if "usb" in p.device.lower() or "ACM" in p.device]
    except Exception:
        return None  # None = pyserial missing


# ------------------------------------------------------------------------------
# HTTP handler
# ------------------------------------------------------------------------------

def make_handler(default_host):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, ctype, body):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def json(self, obj, code=200):
            self.send(code, "application/json", json.dumps(obj))

        def body_json(self):
            n = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(n) or b"{}")

        def device(self, q):
            return bt.Device(q["host"][0], int(q.get("port", ["80"])[0]), timeout=2.0)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path == "/":
                    self.send(200, "text/html", PAGE.replace("__DEFAULT_HOST__", default_host))
                elif u.path == "/api/status":
                    self.json(self.device(q).status())
                elif u.path == "/api/events":
                    self.json(RUN.snapshot(int(q.get("since", ["0"])[0])))
                elif u.path == "/api/report":
                    self.send(200, "text/plain; charset=utf-8", RUN.report())
                elif u.path == "/api/ports":
                    self.json({"ports": list_ports()})
                else:
                    self.send(404, "text/plain", "not found")
            except Exception as e:
                self.json({"error": "%s: %s" % (type(e).__name__, e)}, 502)

        def do_POST(self):
            u = urlparse(self.path)
            try:
                b = self.body_json()
                if u.path == "/api/drive":
                    dev = bt.Device(b["host"], int(b.get("port", 80)), timeout=2.0)
                    with RUN.lock:
                        if RUN.running and int(b.get("d", 0)) != 0:
                            return self.json({"error": "a test run is active"}, 409)
                    self.json(dev.drive(int(b["f"]), int(b["d"]), int(b["s"])))
                elif u.path == "/api/run":
                    moving = {"motors", "travel", "sacn", "calibrate", "osc"} & set(b.get("tests", []))
                    if moving and not b.get("confirm"):
                        return self.json({"error": "tick the confirmation box: these tests move the faders"}, 400)
                    with RUN.lock:
                        if RUN.running:
                            return self.json({"error": "a run is already active"}, 409)
                        RUN.events = []
                        RUN.running = True
                        RUN.started = time.time()
                        RUN.finished = 0.0
                        RUN.title = "target %s:%s, groups: %s" % (b["host"], b.get("port", 80),
                                                                  ", ".join(b.get("tests", [])) or "none")
                    threading.Thread(target=run_tests, args=(b,), daemon=True).start()
                    self.json({"ok": True})
                elif u.path == "/api/stop":
                    bt.ABORT.set()
                    stop_all(bt.Device(b["host"], int(b.get("port", 80)), timeout=2.0))
                    self.json({"ok": True})
                else:
                    self.send(404, "text/plain", "not found")
            except Exception as e:
                self.json({"error": "%s: %s" % (type(e).__name__, e)}, 502)
    return Handler


# ------------------------------------------------------------------------------
# The page (served from memory; no external assets)
# ------------------------------------------------------------------------------

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FADER_X Bench</title>
<style>
:root{--bg:#1d2126;--panel:#262b30;--line:#3a4046;--text:#d7dbde;--dim:#8d959b;--accent:#fdea0a;--pass:#4cc38a;--fail:#ef6a5b;--skip:#8d959b;--info:#6aa8f0}
@media (prefers-color-scheme: light){:root{--bg:#f3f4f6;--panel:#fff;--line:#d5d8dc;--text:#1f2428;--dim:#5f6870;--accent:#7a6a00;--pass:#16794c;--fail:#b3261e;--skip:#6b747b;--info:#1d5fb4}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 -apple-system,system-ui,sans-serif}
header{padding:14px 20px;border-bottom:2px solid var(--accent);background:var(--panel);display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{font-size:17px;margin:0}
main{max-width:1100px;margin:0 auto;padding:16px 20px;display:grid;gap:16px}
section{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px}
h2{margin:0 0 10px;font-size:15px}
label{color:var(--dim);font-size:13px}
input[type=text],input[type=number],select{background:transparent;color:var(--text);border:1px solid var(--line);border-radius:5px;padding:5px 8px;font:inherit;font-family:ui-monospace,monospace}
input[type=text]{width:150px}input[type=number]{width:70px}
button{background:#81898e;color:#fff;border:0;border-radius:6px;padding:6px 14px;font:inherit;font-weight:600;cursor:pointer}
button.primary{background:var(--accent);color:#111}
button.danger{background:var(--fail);color:#fff}
button:disabled{opacity:.4;cursor:not-allowed}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.faders{display:grid;gap:6px}
.f{display:grid;grid-template-columns:34px 80px 1fr 130px 150px 110px;gap:10px;align-items:center;padding:4px 0;border-top:1px solid var(--line)}
.f:first-child{border-top:0}
.bar{height:14px;background:var(--bg);border:1px solid var(--line);border-radius:7px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent);width:0}
.mono{font-family:ui-monospace,monospace;font-size:13px}
.dim{color:var(--dim)}
.tests{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px 24px}
.tests label{color:var(--text);font-size:14px;display:block}
.tests small{display:block;color:var(--dim);margin-left:22px}
.res{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:6px}
.res div{padding:4px 10px;border-top:1px solid var(--line);font-size:14px;display:flex;gap:10px}
.res div:first-child{border-top:0}
.res .sec{background:var(--bg);font-weight:700;color:var(--dim)}
.tag{flex:0 0 46px;font-weight:700;font-size:12px;letter-spacing:.04em;padding-top:2px}
.PASS .tag{color:var(--pass)}.FAIL .tag{color:var(--fail)}.SKIP .tag{color:var(--skip)}.INFO .tag{color:var(--info)}
.sum{font-weight:700}
.err{color:var(--fail)}
@media (max-width:760px){.f{grid-template-columns:30px 1fr;}.f>*:nth-child(n+3){grid-column:1/-1}}
</style></head><body>
<header><h1>FADER_X Bench</h1>
 <span><label>Host</label> <input type="text" id="host" value="__DEFAULT_HOST__"></span>
 <span><label>Port</label> <input type="number" id="port" value="80"></span>
 <button id="conn" class="primary">Connect</button>
 <span id="cstat" class="dim">not connected</span>
</header>
<main>
<section>
 <h2>Live faders <span class="dim" id="info"></span></h2>
 <div class="row" style="margin-bottom:8px"><label>Drive speed (PWM)</label>
  <input type="range" id="spd" min="60" max="255" value="150"> <span id="sv" class="mono">150</span>
  <span class="dim">Hold a button to run; releasing stops it.</span></div>
 <div class="faders" id="faders"></div>
</section>

<section>
 <h2>Tests</h2>
 <div class="tests">
  <div><label><input type="checkbox" id="t_web" checked disabled> Web pages and JSON</label><small>Read only. Always runs.</small></div>
  <div><label><input type="checkbox" id="t_motors"> Motors: polarity, deadman, lockout</label><small>Moves faders.</small></div>
  <div><label><input type="checkbox" id="t_travel"> Full travel</label><small>Drives into the end stops.</small></div>
  <div><label><input type="checkbox" id="t_calibrate"> Calibration</label><small>Runs the on-unit calibration and verifies it. WRITES new ranges to the unit. Moves faders.</small></div>
  <div><label><input type="checkbox" id="t_osc"> OSC (raw) mode</label><small>Needs firmware 1.10.0+. Switches the unit to OSC mode, tests receive, bad addresses, prefix, ports and /page, then restores it. Moves faders.</small></div>
  <div><label><input type="checkbox" id="t_sacn"> sACN receive</label><small>Unit must be in sACN mode. Moves faders.</small></div>
  <div><label><input type="checkbox" id="t_serial"> Serial commands</label><small>Needs pyserial and the USB cable.</small>
   <select id="ports" style="margin:4px 0 0 22px"><option value="">(port)</option></select></div>
 </div>
 <div class="row" style="margin-top:12px">
  <label>Expect board rev</label><input type="number" id="erev" placeholder="any" min="1" max="3">
  <label>Expect disabled faders</label><input type="text" id="edis" placeholder="e.g. 5,6,7,8">
  <label>sACN universe</label><input type="number" id="uni" value="1" min="1" max="63999">
  <label><input type="checkbox" id="ucast"> unicast</label>
  <label>iface IP</label><input type="text" id="iface" placeholder="multicast NIC">
 </div>
 <div class="row" style="margin-top:12px">
  <label><input type="checkbox" id="confirm"> I understand the faders will move; hands and cables are clear</label>
  <button id="run" class="primary">Run tests</button>
  <button id="stop" class="danger">Emergency stop</button>
  <span id="rstat" class="dim"></span>
 </div>
</section>

<section>
 <h2>Results <span class="sum" id="sum"></span></h2>
 <div class="res" id="res"><div class="dim">No run yet.</div></div>
 <div class="row" style="margin-top:10px"><button id="copy">Copy report</button><button id="dl">Download report</button></div>
</section>
</main>
<script>
var $=function(i){return document.getElementById(i)};
var connected=false,running=false,since=0,holdT=null,holdF=-1,busy=false,lastStatus=null;
function host(){return $('host').value.trim()}
function port(){return parseInt($('port').value)||80}
function post(u,b){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(function(r){return r.json()})}

function build(){
  var h='';
  for(var i=0;i<8;i++){
    h+='<div class="f"><b>'+(i+1)+'</b><span class="mono dim" id="pin'+i+'">-</span>'+
       '<div class="bar"><i id="bar'+i+'"></i></div><span class="mono" id="pos'+i+'">-</span>'+
       '<span id="st'+i+'" class="dim">-</span>'+
       '<span><button data-f="'+i+'" data-d="1" id="a'+i+'" disabled>A</button> <button data-f="'+i+'" data-d="2" id="b'+i+'" disabled>B</button></span></div>';
  }
  $('faders').innerHTML=h;
}
function show(j){
  $('info').textContent='board revision '+j.rev+(j.rot?' (rotated)':'');
  for(var i=0;i<8;i++){
    var f=j.f[i],dis=f.m<0;
    $('pin'+i).textContent=f.a+'/'+f.b;
    $('bar'+i).style.width=(f.p/1023*100)+'%';
    $('pos'+i).textContent=f.p+' (raw '+f.r+')';
    $('st'+i).textContent=dis?'disabled (no wiper)':(f.t?'TESTING':'ok');
    $('a'+i).disabled=dis||running; $('b'+i).disabled=dis||running;
  }
}
function poll(){
  if(!connected||busy||running)return;
  busy=true;
  fetch('/api/status?host='+encodeURIComponent(host())+'&port='+port()).then(function(r){return r.json()}).then(function(j){
    busy=false;
    if(j.error){$('cstat').textContent='unreachable';$('cstat').className='err';return}
    $('cstat').textContent='connected to '+host();$('cstat').className='dim';show(j);
  }).catch(function(){busy=false;$('cstat').textContent='server error';$('cstat').className='err'});
}
function drive(f,d){
  post('/api/drive',{host:host(),port:port(),f:f,d:d,s:parseInt($('spd').value)}).then(function(j){if(!j.error)show(j)});
}
function release(){
  if(holdT){clearInterval(holdT);holdT=null}
  if(holdF>=0){var f=holdF;holdF=-1;drive(f,0)}
}
$('faders').addEventListener('pointerdown',function(e){
  var t=e.target;if(t.tagName!='BUTTON'||t.disabled)return;
  t.setPointerCapture(e.pointerId);release();
  var f=parseInt(t.getAttribute('data-f')),d=parseInt(t.getAttribute('data-d'));
  holdF=f;drive(f,d);holdT=setInterval(function(){drive(f,d)},150);
});
$('faders').addEventListener('pointerup',release);
$('faders').addEventListener('pointercancel',release);
window.addEventListener('blur',release);
$('spd').addEventListener('input',function(){$('sv').textContent=this.value});
$('conn').addEventListener('click',function(){connected=true;poll()});
setInterval(poll,500);

function renderEvents(evs){
  var box=$('res');
  if(since===0&&evs.length)box.innerHTML='';
  evs.forEach(function(e){
    var d=document.createElement('div');
    if(e.kind==='section'){d.className='sec';d.textContent=e.name}
    else{d.className=e.status;
      var t=document.createElement('span');t.className='tag';t.textContent=e.status==='SKIP'?'skip':e.status;
      var m=document.createElement('span');m.textContent=e.name+(e.detail?' - '+e.detail:'');
      d.appendChild(t);d.appendChild(m)}
    box.appendChild(d);
  });
  box.scrollTop=box.scrollHeight;
}
function events(){
  fetch('/api/events?since='+since).then(function(r){return r.json()}).then(function(j){
    renderEvents(j.events);since=j.next;
    var was=running;running=j.running;
    var c=j.counts;
    $('sum').textContent=(c.PASS+c.FAIL+c.SKIP)?(c.PASS+' passed, '+c.FAIL+' failed, '+c.SKIP+' skipped'):'';
    $('sum').style.color=c.FAIL?'var(--fail)':'var(--pass)';
    $('run').disabled=running;
    $('rstat').textContent=running?'running...':'';
    if(was&&!running)poll();
  }).catch(function(){});
}
setInterval(events,400);

$('run').addEventListener('click',function(){
  var tests=['web'];
  ['motors','travel','calibrate','osc','sacn','serial'].forEach(function(t){if($('t_'+t).checked)tests.push(t)});
  since=0;$('res').innerHTML='<div class="dim">starting...</div>';
  post('/api/run',{host:host(),port:port(),tests:tests,confirm:$('confirm').checked,
    expect_rev:$('erev').value,expect_disabled:$('edis').value,
    sacn_universe:parseInt($('uni').value)||1,sacn_unicast:$('ucast').checked,iface:$('iface').value.trim(),
    serial_port:$('ports').value,speed:parseInt($('spd').value)}).then(function(j){
    if(j.error){$('res').innerHTML='<div class="FAIL"><span class="tag">FAIL</span><span>'+j.error+'</span></div>'}
    else{connected=true}
  });
});
$('stop').addEventListener('click',function(){release();post('/api/stop',{host:host(),port:port()})});
$('copy').addEventListener('click',function(){fetch('/api/report').then(function(r){return r.text()}).then(function(t){navigator.clipboard.writeText(t)})});
$('dl').addEventListener('click',function(){window.location='/api/report'});

fetch('/api/ports').then(function(r){return r.json()}).then(function(j){
  var s=$('ports');
  if(j.ports===null){s.innerHTML='<option value="">pyserial not installed</option>';$('t_serial').disabled=true;return}
  j.ports.forEach(function(p){var o=document.createElement('option');o.value=p;o.textContent=p;s.appendChild(o)});
  if(!j.ports.length)s.innerHTML='<option value="">no USB serial ports found</option>';
});
build();
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description="FADER_X bench test GUI")
    ap.add_argument("--port", type=int, default=8765, help="local port for the GUI (default 8765)")
    ap.add_argument("--host", default="192.168.1.130", help="default device host shown in the page")
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = ap.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.host))
    url = "http://127.0.0.1:%d/" % args.port
    print("FADER_X bench GUI at %s  (Ctrl+C to quit)" % url)
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
