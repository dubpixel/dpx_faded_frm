// ================================================================================
// SOURCE - Raw OSC operation mode
// ================================================================================
// PROJECT: dpx_faded_frm
// ================================================================================
//
// File: RawOSC.cpp
// Purpose: See RawOSC.h. The receive port is the web UI's "Receive Port"; the
//          destination is "OSC Destination IP" / "OSC Destination Port".
// Dependencies: OSC.cpp (OSCMessage), Net (ports), setFaderTarget(), changePage()
//
// Incoming values: the OSC helper returns 0 for a wrong-typed read, so we read both
// as float and int. A non-zero float wins and is taken as 0-1; otherwise the int is
// taken as 0-1023 (0-255 when the send format is int 0-255). Zero is zero either way.
//
// ================================================================================
#include "RawOSC.h"
#include "Net.h"

extern Net net;
extern void setFaderTarget(byte index, int value);
extern void changePage(byte p);

void RawOsc::setup(){
  // Rebind on every settings change so a new Receive Port takes effect.
  if(this->listening){
    this->udp.stop();
    this->listening = false;
  }

  // The default receive queue holds ONE packet; a sender that sends a burst (one message per
  // fader, back to back) would lose all but one. 16 covers 8 faders with room to spare.
  this->udp.setReceiveQueueCapacity(RAWOSC_RX_QUEUE);

  unsigned short port = net.getIP_SelfPort();
  if(port == 0){ port = 53001; }
  this->listening = this->udp.begin(port);

  Serial.print("Raw OSC on UDP :");
  Serial.print(port);
  Serial.print("  prefix ");
  Serial.print(this->prefix);
  Serial.print("  rx ");
  Serial.print(this->rxEnable ? "on" : "off");
  Serial.print("  tx ");
  Serial.println(this->txEnable ? "on" : "off");
}

void RawOsc::loop(){
  if(!this->listening){ return; }

  // Drain what has arrived, but cap the work so one flood cannot stall the fader loops.
  for(byte i = 0; i < RAWOSC_MAX_PER_PASS; i++){
    int size = this->udp.parsePacket();
    if(size <= 0){ break; }
    if(size <= (int)sizeof(this->buf)){
      this->udp.read(this->buf, size);
      OSCMessage msg(this->buf, size);
      this->processOSC(msg);
    }
  }
}

void RawOsc::processOSC(OSCMessage msg){
  String addr = msg.getAddress();
#ifdef FADER_DEBUG
  Serial.printf("[dbg %lu] raw osc rx addr='%s' int0=%i float0=%f\n", millis(), addr.c_str(), msg.getInt(0), msg.getFloat(0));
#endif

  // Page change works on this port too (same message as the dedicated page port).
  if(addr == "/page"){
    int p = msg.getInt(0);
    if(p == 0){ p = (int)msg.getFloat(0); }
    if(p >= 1 && p <= 4){ changePage(p); }
    return;
  }

  if(!this->rxEnable){ return; }

  String start = String(this->prefix) + "/";
  if(!addr.startsWith(start)){ return; }

  // Remainder must be a plain channel number (reject "/fader/abc" or "/fader/1/x").
  String rest = addr.substring(start.length());
  if(rest.length() == 0 || rest.length() > 3){ return; }
  for(unsigned int i = 0; i < rest.length(); i++){
    if(rest[i] < '0' || rest[i] > '9'){ return; }
  }
  int channel = rest.toInt();
  if(channel < 1 || channel > 255){ return; }

  // A fader message must carry a value: a packet cut off after the address would otherwise read as 0.
  if(msg.getParamCount() < 1){ return; }

  float f = msg.getFloat(0);
  int n = msg.getInt(0);
  long target;
  if(f != 0.0f){
    target = (long)(f * 1023.0f + 0.5f);
  }else if(this->format == RAWOSC_FORMAT_INT255){
    target = (long)n * 1023 / 255;
  }else{
    target = n;
  }

  setFaderTarget(channel, (int)constrain(target, 0L, 1023L));
}

void RawOsc::touchEvent(int channel, Fader *fader){
  if(!this->txEnable){ return; }

  char addr[32];
  snprintf(addr, sizeof(addr), "%s/%i", this->prefix, channel);

  OSCMessage msg((String(addr)));
  int pos = fader->getPositionTrimmed();
  if(this->format == RAWOSC_FORMAT_FLOAT){
    msg.addFloat(pos / 1023.0f);
  }else if(this->format == RAWOSC_FORMAT_INT255){
    msg.addInt(pos * 255 / 1023);
  }else{
    msg.addInt(pos);
  }

  // Sent from the receive socket so replies and feedback share one port.
  this->udp.beginPacket(net.IP_Destination, net.IP_DestinationPort);
  msg.writeUDP(&this->udp);
  this->udp.endPacket();
}

// Releases the UDP socket so another mode can bind the same port (a socket left bound by a
// previous mode used to block it: QLab could not bind 53001 after raw OSC had used it).
void RawOsc::stop(){
  this->udp.stop();
  this->listening = false;
}
