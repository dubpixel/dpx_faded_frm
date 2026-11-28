// ================================================================================
// HEADER - Motor test web page (served at GET /motor by WebServer.ino)
// ================================================================================
// PROJECT: dpx_faded_frm
// ================================================================================
//
// File: MotorPage.h
// Purpose: HTML + JS for the motor test page. Lives in a header, not an .ino,
//          because the Arduino/PlatformIO .ino converter scans .ino text for
//          function prototypes and would mistake the JavaScript for C.
// Dependencies: WebServer.ino (serveMotorPage / serveMotorCommand)
//
// ================================================================================
#pragma once

static const char motorPage[] = R"HTML(<body>
<header>FADER_X Motor Test<a href='./'>Back to Configuration</a></header>
<div style='padding:0 20px;'>
<p>Drives the raw H-bridge pins to check wiring, polarity and travel. Hold a button to run; release to stop. Output also cuts 0.5 s after the last command, and after 3 s of continuous drive. Faders with no wiper detected are locked out.</p>
<p class='note' id='info'>connecting...</p>
<p>Speed (PWM): <input id='spd' type='range' min='60' max='255' value='150' style='width:300px'> <span id='sv'>150</span></p>
</div>
<div style='padding:0 20px;'><p><button id='calall' style='margin:0 10px 0 0'>Calibrate all</button><button id='calstop' style='margin:0 10px 0 0'>Stop calibration</button><span id='calmsg' class='note'></span></p></div>
<table><thead><tr><th>Fader</th><th>Pins A / B</th><th>Position</th><th>Drive</th><th>Cal min..max</th><th>State</th></tr></thead><tbody id='rows'></tbody></table>
<script>
var busy=false,curT=null,curF=-1;
function build(){
  var h='';
  for(var i=0;i<8;i++){
    h+="<tr><td>"+(i+1)+"</td><td id='p"+i+"'></td><td><progress id='b"+i+"' max='1023' value='0' style='width:180px'></progress> <span id='v"+i+"'></span></td>"
      +"<td><button id='a"+i+"' data-f='"+i+"' data-d='1' style='margin:0 6px 0 0'>Drive A</button><button id='c"+i+"' data-f='"+i+"' data-d='2' style='margin:0'>Drive B</button></td><td><span id='k"+i+"'></span> <button id='k"+i+"b' data-cal='"+i+"' style='margin:0 0 0 6px;padding:2px 10px'>Cal</button></td><td id='s"+i+"'></td></tr>";
  }
  document.getElementById('rows').innerHTML=h;
}
function show(j){
  document.getElementById('info').textContent='Board revision '+j.rev+' - rotated: '+(j.rot?'yes':'no');
  document.getElementById('calmsg').textContent=j.msg||'';
  document.getElementById('calall').disabled=(j.cal>=0);
  for(var i=0;i<8;i++){
    var f=j.f[i],dis=(f.m<0);
    document.getElementById('p'+i).parentNode.style.display=(j.rev==4&&i>=4)?'none':'';   // dpx board: 4 faders only
    document.getElementById('p'+i).textContent=f.a+' / '+f.b;
    document.getElementById('b'+i).value=f.p;
    document.getElementById('v'+i).textContent=f.p+' (raw '+f.r+')';
    var busyCal=(j.cal>=0);
    document.getElementById('a'+i).disabled=dis||busyCal;
    document.getElementById('c'+i).disabled=dis||busyCal;
    document.getElementById('k'+i).textContent=f.cn+'..'+f.cx;
    document.getElementById('k'+i+'b').disabled=dis||busyCal;
    document.getElementById('s'+i).textContent=dis?'disabled (no wiper)':(j.cal===i?'CALIBRATING':(f.t?'TESTING':'ok'));
  }
}
function req(u,force){
  if(busy&&!force)return;
  busy=true;
  var x=new XMLHttpRequest();
  x.onload=function(){busy=false;try{show(JSON.parse(x.responseText));}catch(e){}};
  x.onerror=function(){busy=false;};
  x.open('GET',u);x.send();
}
function drive(f,d,force){req('/motor?f='+f+'&d='+d+'&s='+document.getElementById('spd').value,force);}
function hold(f,d){release();curF=f;drive(f,d,true);curT=setInterval(function(){drive(f,d,false);},150);}
function release(){
  if(curT){clearInterval(curT);curT=null;}
  if(curF>=0){var f=curF;curF=-1;drive(f,0,true);}
}
var rows=document.getElementById('rows');
rows.addEventListener('click',function(e){
  var t=e.target;
  if(t.tagName!='BUTTON'||t.disabled||t.getAttribute('data-cal')===null)return;
  if(confirm('Calibrate fader '+(parseInt(t.getAttribute('data-cal'))+1)+'? The motor will run into both end stops.'))req('/motor?cal='+t.getAttribute('data-cal'),true);
});
document.getElementById('calall').addEventListener('click',function(){
  if(confirm('Calibrate every enabled fader, one at a time? Motors will run into the end stops.'))req('/motor?cal=8',true);
});
document.getElementById('calstop').addEventListener('click',function(){req('/motor?calstop=1',true);});
rows.addEventListener('pointerdown',function(e){
  var t=e.target;
  if(t.tagName!='BUTTON'||t.disabled||t.getAttribute('data-f')===null)return;
  t.setPointerCapture(e.pointerId);
  hold(parseInt(t.getAttribute('data-f')),parseInt(t.getAttribute('data-d')));
});
rows.addEventListener('pointerup',release);
rows.addEventListener('pointercancel',release);
window.addEventListener('blur',release);
document.getElementById('spd').addEventListener('input',function(){document.getElementById('sv').textContent=this.value;});
build();
req('/motor?st=1');
setInterval(function(){if(!curT)req('/motor?st=1');},400);
</script>
</body></html>
)HTML";
