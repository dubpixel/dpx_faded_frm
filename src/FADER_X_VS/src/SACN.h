#pragma once
#include <Arduino.h>
#include <QNEthernet.h>
#include "Fader.h"

using namespace qindesign::network;

// Note: TeensySACN (stagehacks) is RX-only and depends on NativeEthernetUdp,
// which is incompatible with QNEthernet. Both RX and TX are implemented here
// directly using QNEthernet's EthernetUDP.

class SACN {
  public:
    void setup();
    void loop();
    void touchEvent(int channel, Fader *fader);
    void motorEvent(int channel, Fader *fader);

    byte universe  = 1;
    byte priority  = 100;
    byte rxEnable  = 0;
    byte txEnable  = 0;

  private:
    EthernetUDP sacnRxUDP;
    EthernetUDP sacnTxUDP;

    byte     txBuffer[512];        // Current outgoing slot values (0–255)
    byte     lastRxValue[8];       // Last received sACN value per fader (0–255)
    bool     prevTouchState[8];    // Previous FMODE_Touch state per fader (edge detect)
    bool     rxHasData[8];         // True once first valid sACN packet received per fader
    uint8_t  txSequence;           // Rolling 0–255 per E1.31 spec
    uint8_t  cid[16];              // CID derived from MAC address

    long     lastKeepalive;        // millis() timestamp for keepalive TX

    void _sendPacket();
    void _buildPacket(uint8_t *buf); // Writes 638-byte E1.31 packet into buf
    void _deriveCID();
};
