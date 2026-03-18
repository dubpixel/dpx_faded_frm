#include "SACN.h"
#include "Net.h"

#define FMODE_Touch 1

extern Net net;
extern void setFaderTarget(byte index, int value);
extern Fader fader1, fader2, fader3, fader4, fader5, fader6, fader7, fader8;
extern byte sacnRxEnable, sacnTxEnable, sacnUniverse, sacnPriority;

static const char ACN_ID[10] = "ASC-E1.17";

void SACN::setup() {
    _deriveCID();
    memset(txBuffer, 0, sizeof(txBuffer));
    memset(lastRxValue, 0, sizeof(lastRxValue));
    memset(prevTouchState, 0, sizeof(prevTouchState));
    memset(rxHasData, 0, sizeof(rxHasData));
    txSequence = 0;
    lastKeepalive = 0;

    if (rxEnable) {
        // Join sACN multicast group for this universe on port 5568
        sacnRxUDP.beginMulticast(IPAddress(239, 255, 0, universe), 5568);
    }

    if (txEnable) {
        sacnTxUDP.begin(0); // ephemeral local port, send-only
        _sendPacket();      // transmit initial all-zero packet immediately
        lastKeepalive = millis();
    }
}

void SACN::loop() {
    Fader* faders[8] = {
        &fader1, &fader2, &fader3,
        &fader4, &fader5, &fader6,
        &fader7, &fader8
    };

    // --- RX path ---
    if (rxEnable) {
        // Parse any incoming sACN packet
        int packetSize = sacnRxUDP.parsePacket();
        if (packetSize >= 126) {
            uint8_t buf[638];
            int n = sacnRxUDP.read(buf, sizeof(buf));

            // Validate preamble size low-byte
            bool valid = (n >= 126) && (buf[1] == 0x10);

            // Validate ACN Packet Identifier at bytes 4–13
            for (byte i = 0; i < 10 && valid; i++) {
                if (buf[i + 4] != (uint8_t)ACN_ID[i]) valid = false;
            }

            // Validate universe (big-endian at bytes 113–114)
            if (valid) {
                uint16_t pktUniverse = ((uint16_t)buf[113] << 8) | buf[114];
                valid = (pktUniverse == universe);
            }

            if (valid) {
                int slotCount = ((int)buf[123] << 8 | buf[124]) - 1; // property count - 1
                for (byte i = 0; i < 8; i++) {
                    int ch = faders[i]->getChannel();
                    if (ch >= 1 && ch <= 512 && ch <= slotCount && (125 + ch) < n) {
                        lastRxValue[i] = buf[125 + ch]; // buf[126] = DMX slot 1
                        rxHasData[i] = true;
                    }
                }
            }
        }

        // Apply received values to fader targets every loop call
        for (byte i = 0; i < 8; i++) {
            if (!rxHasData[i]) continue; // don't drive motors before first valid packet

            Fader* f = faders[i];
            bool isTouching = (f->getMode() == FMODE_Touch);
            int target = ((int)lastRxValue[i] * 1023) / 255;

            if (txEnable) {
                // Bidi (RX + TX): only drive motor when not being touched
                if (!isTouching) {
                    setFaderTarget(f->getChannel(), target);
                }
                // Snap back to last sACN value on touch release (falling edge)
                if (prevTouchState[i] && !isTouching) {
                    setFaderTarget(f->getChannel(), target);
                }
            } else {
                // Pure slave (RX only): always drive
                setFaderTarget(f->getChannel(), target);
            }

            prevTouchState[i] = isTouching;
        }
    }

    // --- TX keepalive ---
    if (txEnable) {
        if (millis() - lastKeepalive >= 800) {
            _sendPacket();
            lastKeepalive = millis();
        }
    }
}

void SACN::touchEvent(int channel, Fader *fader) {
    if (!txEnable) return;
    byte dmx = (byte)(((long)fader->getPositionTrimmed() * 255) / 1023);
    txBuffer[channel - 1] = dmx;
    _sendPacket();
}

void SACN::motorEvent(int channel, Fader *fader) {
    // No-op: motor completion doesn't trigger any sACN message
    (void)channel;
    (void)fader;
}

// ---------------------------------------------------------------------------
// Private helpers
// ---------------------------------------------------------------------------

void SACN::_sendPacket() {
    uint8_t buf[638];
    _buildPacket(buf);
    txSequence++;
    sacnTxUDP.beginPacket(IPAddress(239, 255, 0, universe), 5568);
    sacnTxUDP.write(buf, 638);
    sacnTxUDP.endPacket();
}

void SACN::_buildPacket(uint8_t *buf) {
    memset(buf, 0, 638);

    // --- Root Layer ---
    // Preamble size
    buf[0] = 0x00; buf[1] = 0x10;
    // Post-amble size (already 0x0000 from memset)
    // ACN Packet Identifier (12 bytes at offset 4)
    memcpy(buf + 4, "ASC-E1.17\0\0\0", 12);
    // Root Flags+Length: high-bit flags (0x70) | length from byte 16 to end
    uint16_t rootLen = 0x7000 | (638 - 16);   // 0x726E
    buf[16] = (rootLen >> 8) & 0xFF;
    buf[17] =  rootLen       & 0xFF;
    // Root Vector: VECTOR_ROOT_E131_DATA = 0x00000004
    buf[21] = 0x04;

    // CID (16 bytes at offset 22)
    memcpy(buf + 22, cid, 16);

    // --- Framing Layer ---
    uint16_t framingLen = 0x7000 | (638 - 38); // 0x7258
    buf[38] = (framingLen >> 8) & 0xFF;
    buf[39] =  framingLen       & 0xFF;
    // Framing Vector: VECTOR_E131_DATA_PACKET = 0x00000002
    buf[43] = 0x02;
    // Source Name (64 bytes at offset 44)
    memcpy(buf + 44, "FADER_X", 7);
    // Priority
    buf[108] = priority;
    // Synchronization address: 0x0000 (already from memset)
    // Sequence number
    buf[111] = txSequence;
    // Options: 0x00 (already from memset)
    // Universe (big-endian)
    buf[113] = 0x00;
    buf[114] = universe;

    // --- DMP Layer ---
    uint16_t dmpLen = 0x7000 | (638 - 115); // 0x720B
    buf[115] = (dmpLen >> 8) & 0xFF;
    buf[116] =  dmpLen       & 0xFF;
    // DMP Vector: VECTOR_DMP_SET_PROPERTY = 0x02
    buf[117] = 0x02;
    // Address type and data type: 0xa1
    buf[118] = 0xa1;
    // First property address: 0x0000 (already from memset)
    // Address increment: 0x0001
    buf[122] = 0x01;
    // Property count: 513 = start code byte + 512 slots
    buf[123] = 0x02; buf[124] = 0x01;
    // DMX start code: 0x00 (already from memset)
    // 512 DMX slot values
    memcpy(buf + 126, txBuffer, 512);
}

void SACN::_deriveCID() {
    memset(cid, 0, sizeof(cid));
    // Prefix "FDRX" + 6 MAC bytes, remainder stays zero
    cid[0] = 'F'; cid[1] = 'D'; cid[2] = 'R'; cid[3] = 'X';
    uint8_t mac[6];
    Ethernet.macAddress(mac);
    memcpy(cid + 4, mac, 6);
}
