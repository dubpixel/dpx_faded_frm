#pragma once
#include <Arduino.h>
#include <QNEthernet.h>
#include "Fader.h"

using namespace qindesign::network;

// E1.31 (sACN) driver for FADER_X — QNEthernet native.
//
// TeensySACN (stagehacks) hardwires NativeEthernetUdp and cannot be used
// with QNEthernet, so both RX and TX are implemented here from scratch.
//
// Behavior is derived from rxEnable / txEnable at setup() time:
//
//   RX  TX  | Touch behavior
//   --------+------------------------------------------------------
//   on  on  | Bidi — touch fires TX; on release motor snaps to last RX value
//   on  off | Pure slave — sACN drives motors; touch causes snap-back
//   off on  | Pure output — touch fires TX, keepalive maintains stream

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

    byte     txBuffer[512];      // Outgoing DMX slot values (0–255), channel-indexed
    byte     lastRxValue[8];     // Last received sACN value per fader slot (0–255)
    bool     prevTouchState[8];  // Previous FMODE_Touch state per fader (edge detect)
    bool     rxHasData[8];       // True once first valid sACN packet received per fader
    uint8_t  txSequence;         // Rolling 0–255 sequence number per E1.31 spec
    uint8_t  cid[16];            // 16-byte CID: "FDRX" + 6 MAC bytes + zero padding

    unsigned long lastKeepalive; // millis() stamp of last TX keepalive

    void _sendPacket();
    void _buildPacket(uint8_t *buf); // Writes 638-byte E1.31 packet into buf
    void _deriveCID();
};
