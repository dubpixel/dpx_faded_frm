#include "SACN.h"
#include "Net.h"

#define FMODE_Touch 1

extern Net net;
extern void setFaderTarget(byte index, int value);
extern Fader fader1, fader2, fader3, fader4, fader5, fader6, fader7, fader8;
extern byte sacnRxEnable, sacnTxEnable, sacnUniverse, sacnPriority;

static const char ACN_ID[10] = "ASC-E1.17";

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

void SACN::setup() {
    _deriveCID();
    memset(txBuffer,       0, sizeof(txBuffer));
    memset(lastRxValue,    0, sizeof(lastRxValue));
    memset(prevTouchState, 0, sizeof(prevTouchState));
    memset(rxHasData,      0, sizeof(rxHasData));
    txSequence  = 0;
    lastKeepalive = 0;

    if (rxEnable) {
        // Join sACN multicast group for this universe on UDP port 5568
        sacnRxUDP.beginMulticast(IPAddress(239, 255, 0, universe), 5568);
    }

    if (txEnable) {
        sacnTxUDP.begin(0);  // ephemeral local port, send-only
        _sendPacket();        // transmit initial all-zero packet immediately
        lastKeepalive = millis();
    }
}

void SACN::loop() {
    Fader* faders[8] = {
        &fader1, &fader2, &fader3,
        &fader4, &fader5, &fader6,
        &fader7, &fader8
    };

    // -----------------------------------------------------------------------
    // RX path — parse incoming sACN packets
    // -----------------------------------------------------------------------
    if (rxEnable) {
        int packetSize = sacnRxUDP.parsePacket();
        if (packetSize >= 126) {
            uint8_t buf[638];
            int n = sacnRxUDP.read(buf, sizeof(buf));

            // Validate preamble size low-byte (must be 0x10)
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
                // Property count at bytes 123–124 includes start-code byte,
                // so actual slot count = property count - 1
                int slotCount = (((int)buf[123] << 8) | buf[124]) - 1;
                for (byte i = 0; i < 8; i++) {
                    int ch = faders[i]->getChannel();
                    if (ch >= 1 && ch <= 512 && ch <= slotCount && (125 + ch) < n) {
                        lastRxValue[i] = buf[125 + ch]; // buf[126] = DMX slot 1
                        rxHasData[i] = true;
                    }
                }
            }
        }

        // Apply received values to fader targets every loop() call
        for (byte i = 0; i < 8; i++) {
            if (!rxHasData[i]) continue; // hold position until first valid packet arrives

            Fader* f = faders[i];
            bool isTouching = (f->getMode() == FMODE_Touch);
            int target = ((int)lastRxValue[i] * 1023) / 255;

            if (txEnable) {
                // Bidi (RX + TX): motor only moves when fader isn't being touched
                if (!isTouching) {
                    setFaderTarget(f->getChannel(), target);
                }
                // Snap back to last sACN value on touch release (falling edge)
                if (prevTouchState[i] && !isTouching) {
                    setFaderTarget(f->getChannel(), target);
                }
            } else {
                // Pure slave (RX only): always drive motors
                setFaderTarget(f->getChannel(), target);
            }

            prevTouchState[i] = isTouching;
        }
    }

    // -----------------------------------------------------------------------
    // TX keepalive — E1.31 receivers expect a packet at least every 2.5s;
    // 800ms keeps us well inside that window
    // -----------------------------------------------------------------------
    if (txEnable) {
        if (millis() - lastKeepalive >= 800) {
            _sendPacket();
            lastKeepalive = millis();
        }
    }
}

void SACN::touchEvent(int channel, Fader *fader) {
    if (!txEnable) return;
    if (channel < 1 || channel > 512) return; // guard against misconfigured channel
    byte dmx = (byte)(((long)fader->getPositionTrimmed() * 255) / 1023);
    txBuffer[channel - 1] = dmx;
    _sendPacket();
}

void SACN::motorEvent(int channel, Fader *fader) {
    // No-op: motor completion doesn't trigger any sACN protocol message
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

    // --- Root Layer (bytes 0–37) ---
    buf[0] = 0x00; buf[1] = 0x10;          // Preamble size = 16
    // Post-amble size = 0x0000 (memset)
    memcpy(buf + 4, "ASC-E1.17\0\0\0", 12); // ACN Packet Identifier
    // Root Flags+Length: 0x70 (flags) | length from byte 16 to end of packet
    uint16_t rootLen = 0x7000 | (638 - 16);
    buf[16] = (rootLen >> 8) & 0xFF;
    buf[17] =  rootLen       & 0xFF;
    // Root Vector: VECTOR_ROOT_E131_DATA = 0x00000004
    buf[21] = 0x04;
    memcpy(buf + 22, cid, 16);              // CID (16 bytes)

    // --- Framing Layer (bytes 38–114) ---
    uint16_t framingLen = 0x7000 | (638 - 38);
    buf[38] = (framingLen >> 8) & 0xFF;
    buf[39] =  framingLen       & 0xFF;
    // Framing Vector: VECTOR_E131_DATA_PACKET = 0x00000002
    buf[43] = 0x02;
    memcpy(buf + 44, "FADER_X", 7);         // Source name (64 bytes, rest stays 0)
    buf[108] = priority;                    // Priority (1–200)
    // Sync address: 0x0000 (memset)
    buf[111] = txSequence;                  // Sequence number
    // Options: 0x00 (memset)
    buf[113] = 0x00;                        // Universe high byte
    buf[114] = universe;                    // Universe low byte

    // --- DMP Layer (bytes 115–637) ---
    uint16_t dmpLen = 0x7000 | (638 - 115);
    buf[115] = (dmpLen >> 8) & 0xFF;
    buf[116] =  dmpLen       & 0xFF;
    buf[117] = 0x02;                        // DMP Vector: VECTOR_DMP_SET_PROPERTY
    buf[118] = 0xa1;                        // Address type and data type
    // First property address: 0x0000 (memset)
    buf[122] = 0x01;                        // Address increment low byte = 1
    buf[123] = 0x02; buf[124] = 0x01;       // Property count = 513 (start code + 512 slots)
    // DMX start code: 0x00 (memset)
    memcpy(buf + 126, txBuffer, 512);       // 512 DMX slot values
}

void SACN::_deriveCID() {
    memset(cid, 0, sizeof(cid));
    // "FDRX" prefix + 6 MAC bytes + zero-padding → stable and unique per device
    cid[0] = 'F'; cid[1] = 'D'; cid[2] = 'R'; cid[3] = 'X';
    uint8_t mac[6];
    Ethernet.macAddress(mac);
    memcpy(cid + 4, mac, 6);
}
