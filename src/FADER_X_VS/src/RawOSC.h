// ================================================================================
// HEADER - Raw OSC operation mode
// ================================================================================
// A generic OSC mode for any OSC-speaking software (disguise d3, Companion, Max...).
// ================================================================================
// PROJECT: dpx_faded_frm
// ================================================================================
//
// File: RawOSC.h
// Purpose: <prefix>/N moves fader channel N (receive); touching a fader sends
//          <prefix>/N to the destination IP and port (transmit). /page N (1-4)
//          is also accepted on the receive port.
// Dependencies: OSC.h, Fader.h, Net.h
//
// ================================================================================
#include <Arduino.h>
#include <QNEthernet.h>
#include "Fader.h"
#include "OSC.h"
using namespace qindesign::network;

#ifndef RAWOSC_H
#define RAWOSC_H

#define RAWOSC_RX_QUEUE 16       // packets the receive socket can hold
#define RAWOSC_MAX_PER_PASS 16   // packets handled per loop() pass
#define RAWOSC_FORMAT_FLOAT 0   // float 0-1
#define RAWOSC_FORMAT_INT1023 1 // int 0-1023
#define RAWOSC_FORMAT_INT255 2  // int 0-255

class RawOsc {
  private:
    EthernetUDP udp;
    char buf[Ethernet.mtu() - 20 - 8];
    boolean listening = false;

  public:
    void stop();   // release the UDP socket (called when another mode is selected)
    void setup();
    void loop();
    void touchEvent(int channel, Fader *fader);
    void processOSC(OSCMessage msg);

    char prefix[17] = "/fader";  // address prefix; channel number is appended
    byte format = RAWOSC_FORMAT_FLOAT; // value format for messages the unit SENDS
    byte rxEnable = 1;
    byte txEnable = 1;
};

#endif
