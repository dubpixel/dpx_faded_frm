# FADER_X sACN Implementation Plan

## Repo & Branch
- Repo: `dubpixel/dpx_faded_frm`
- Working branch: `feature/add-sacn`
- Hardware: Teensy 4.1, QNEthernet (not NativeEthernet), PlatformIO

## Summary
Add `OP_sACN = 11` as a new operation mode. Two independently-togglable flags — `sacnRxEnable` and `sacnTxEnable` — drive behavior. Touch behavior is **derived from the flag combination**, not a separate setting. TX requires a custom E1.31 transmitter written from scratch (installed lib `stagehacks/TeensySACN` is RX-only). All code follows the identical class pattern of existing modes (Eos, X32, DiGiCo).

---

## EEPROM Map (new addresses, starting at 151 — currently free)

| Address | Size | Key |
|---------|------|-----|
| 151 | 1 | `sacnRxEnable` (0/1) |
| 152 | 1 | `sacnTxEnable` (0/1) |
| 153 | 1 | `sacnUniverse` (1–255) |
| 154 | 1 | `sacnPriority` (1–200, default 100) |

Note: `sacnTouchBehavior` is NOT stored — behavior is derived from the RX/TX flag combination (see below).

---

## Behavior Matrix (derived from flags, no extra setting needed)

| RX | TX | Touch behavior |
|----|-----|----------------|
| ✓ | ✓ | **Bidi HTP/LTP** — touch fires TX output; on release, motor chases back to last RX value |
| ✓ | ✗ | **Pure slave** — sACN drives faders continuously; touch causes snap-back, zero TX |
| ✗ | ✓ | **Pure output** — touch fires TX, keepalive maintains stream, motors never driven |

---

## New Files

### `src/FADER_X_VS/src/SACN.h`
```cpp
#include <Arduino.h>
#include <QNEthernet.h>
#include "TeensysACN.h"
#include "Fader.h"
using namespace qindesign::network;

#ifndef SACN_H
#define SACN_H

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
    teensysacn::Receiver sacnReceiver;
    EthernetUDP           sacnTxUDP;

    byte     txBuffer[512];        // Current outgoing slot values (0–255)
    byte     lastRxValue[8];       // Last received sACN value per fader (0–255)
    bool     prevTouchState[8];    // Previous FMODE_Touch state per fader (edge detect)
    uint8_t  txSequence;           // Rolling 0–255 per E1.31 spec
    uint8_t  cid[16];              // CID derived from MAC address

    long     lastKeepalive;        // millis() timestamp for keepalive TX

    void _sendPacket();
    void _buildPacket(uint8_t *buf); // Writes 638-byte E1.31 packet into buf
    void _deriveCID();
};

#endif
```

### `src/FADER_X_VS/src/SACN.cpp`

#### Key internals:

**`setup()`**
- Calls `_deriveCID()` — builds 16-byte CID from Teensy MAC (stable, unique per device)
- Zeros `txBuffer[512]` — **no surprise flashes on init**
- If `rxEnable`: `sacnReceiver.begin(universe)` — joins multicast `239.255.0.<universe>`, UDP 5568
- If `txEnable`: `sacnTxUDP.begin(0)` (ephemeral local port), send-only; transmits initial all-zero packet immediately; records `lastKeepalive = millis()`
- Zero `lastRxValue[8]`, `prevTouchState[8]`, `txSequence = 0`

**`loop()`**
- **RX path** (if `rxEnable`):
  - `sacnReceiver.update()` — parses incoming UDP
  - For each fader `i` (0–7): `channel = fader[i].getChannel()`
    - `byte dmx = sacnReceiver.getSlot(channel)` → `lastRxValue[i] = dmx`
    - Map DMX 0–255 → fader target 0–1023: `int target = (dmx * 1023) / 255`
    - **Pure slave** (RX only): always call `setFaderTarget(channel, target)`
    - **Bidi** (RX + TX): only call `setFaderTarget` if fader is NOT in `FMODE_Touch`
    - Touch release edge detection: `prevTouchState[i]` was true, now false → call `setFaderTarget(channel, (lastRxValue[i] * 1023) / 255)` to snap back to last sACN value
    - Update `prevTouchState[i]`
- **TX keepalive** (if `txEnable`):
  - If `millis() - lastKeepalive >= 800` → `_sendPacket()`, update `lastKeepalive`

**`touchEvent(int channel, Fader *fader)`**
- Only called when `globalMode == OP_sACN` and a fader is actively moving
- If `txEnable`: map `fader->getPositionTrimmed()` (0–1023) → DMX 0–255 → update `txBuffer[channel-1]` → `_sendPacket()`

**`motorEvent(int channel, Fader *fader)`**
- No-op for sACN (motor completion doesn't trigger any protocol message)

**`_sendPacket()`**
- Allocates 638-byte stack buffer, calls `_buildPacket(buf)`
- Increments `txSequence` (0–255 rollover)
- `sacnTxUDP.beginPacket(IPAddress(239,255,0,universe), 5568)`
- `sacnTxUDP.write(buf, 638)`
- `sacnTxUDP.endPacket()`

**`_buildPacket(uint8_t *buf)`**
Constructs valid E1.31 packet (638 bytes total):

| Bytes | Content |
|-------|---------|
| 0–1 | Preamble size `0x0010` |
| 2–3 | Post-amble size `0x0000` |
| 4–15 | ACN Packet Identifier: `"ASC-E1.17\0\0\0"` (12 bytes) |
| 16–17 | Root Flags+Length: `0x7000 \| (638-16)` |
| 18–21 | Root Vector: `0x00000004` |
| 22–37 | CID (16 bytes from `_deriveCID()`) |
| 38–39 | Framing Flags+Length: `0x7000 \| (638-38)` |
| 40–43 | Framing Vector: `0x00000002` |
| 44–107 | Source Name: `"FADER_X"` padded to 64 bytes |
| 108 | Priority (1–200) |
| 109–110 | Synchronization address: `0x0000` |
| 111 | Sequence number (0–255) |
| 112 | Options: `0x00` |
| 113–114 | Universe (big-endian) |
| 115–116 | DMP Flags+Length: `0x7000 \| (638-115)` |
| 117 | DMP Vector: `0x02` |
| 118 | Address type: `0xa1` |
| 119–120 | First property address: `0x0000` |
| 121–122 | Address increment: `0x0001` |
| 123–124 | Property count: `0x0201` (513 = start code + 512 slots) |
| 125 | DMX Start Code: `0x00` |
| 126–637 | 512 DMX slot values from `txBuffer[]` |

**`_deriveCID()`**
- Read Teensy MAC via `Ethernet.macAddress(mac)`
- Build CID: `"FDRX"` + 6 MAC bytes + zero-padded to 16 bytes
- Stable and unique per device

---

## Modified Files

### `src/FADER_X_VS/src/FADER_X.ino`
1. Add after existing `#define OP_Dance 10`:
   ```cpp
   #define OP_sACN 11
   ```
2. Add after existing mode object declarations (`DiGiCo digico;`):
   ```cpp
   SACN sacn;
   ```
3. Add globals:
   ```cpp
   byte sacnRxEnable = 0;
   byte sacnTxEnable = 0;
   byte sacnUniverse  = 1;
   byte sacnPriority  = 100;
   ```
4. In `loop()` — add **before** the `>= OP_Dance` catch-all:
   ```cpp
   }else if(globalMode == OP_sACN){
     sacn.loop();
   }
   ```
   ⚠️ This placement is critical — `OP_sACN = 11 > OP_Dance = 10` so it would currently be caught by `>= OP_Dance`.

5. In `touchEvent(Fader *fader)` — add:
   ```cpp
   }else if(globalMode == OP_sACN){
     sacn.touchEvent(channel, fader);
   }
   ```
6. In `motorEvent(Fader *fader)` — add:
   ```cpp
   }else if(globalMode == OP_sACN){
     sacn.motorEvent(channel, fader);
   }
   ```

### `src/FADER_X_VS/src/reset.ino`

**In `newSettings()`**, after `x32.xTarget = EEPROM.read(150);`:
```cpp
// sACN
sacnRxEnable = EEPROM.read(151);
if(sacnRxEnable > 1) sacnRxEnable = 1;
sacnTxEnable = EEPROM.read(152);
if(sacnTxEnable > 1) sacnTxEnable = 1;
sacnUniverse = EEPROM.read(153);
if(sacnUniverse < 1) sacnUniverse = 1;
sacnPriority = EEPROM.read(154);
if(sacnPriority < 1 || sacnPriority > 200) sacnPriority = 100;
sacn.universe = sacnUniverse;
sacn.priority = sacnPriority;
sacn.rxEnable = sacnRxEnable;
sacn.txEnable = sacnTxEnable;
```

In mode setup dispatch block, add:
```cpp
}else if(globalMode == OP_sACN){
  sacn.setup();
}
```

**In `factoryReset()`**, add:
```cpp
EEPROM.write(151, 1); // sACN RX Enable (default on)
EEPROM.write(152, 0); // sACN TX Enable (default off)
EEPROM.write(153, 1); // sACN Universe
EEPROM.write(154, 100); // sACN Priority
```

### `src/FADER_X_VS/src/WebServer.ino`

1. **Mode dropdown** — add option:
   ```html
   <option value='11' {op-11}>sACN</option>
   ```

2. **New template string** `sacnTemplate`:
   ```cpp
   String sacnTemplate = "<table class='block mode'>"
     "<tr><th colspan='3'>&#11153;&nbsp;&nbsp; sACN Mode</th></tr>"
     "<tr><td>RX (Receive)</td><td><input type='checkbox' name='sc1' {sc1}></td>"
       "<td class='note'>Incoming sACN drives fader motors</td></tr>"
     "<tr><td>TX (Transmit)</td><td><input type='checkbox' name='sc2' {sc2}></td>"
       "<td class='note'>Fader movement sends sACN output</td></tr>"
     "<tr><td>Universe</td><td><input type='number' name='sc3' value='{sc3}' min='1' max='255'></td>"
       "<td class='note'>sACN/E1.31 universe (1–255)</td></tr>"
     "<tr><td>TX Priority</td><td><input type='number' name='sc4' value='{sc4}' min='1' max='200'></td>"
       "<td class='note'>E1.31 source priority (default 100)</td></tr>"
   "</table>";
   ```

3. **In `generateIndex()` switch block**, add:
   ```cpp
   case OP_sACN: temp.concat(sacnTemplate); break;
   ```

4. **In `generateIndex()` token substitution**, add:
   ```cpp
   temp.replace("{op-11}", globalMode==11 ? "selected" : "");
   temp.replace("{sc1}", sacnRxEnable ? "checked" : "");
   temp.replace("{sc2}", sacnTxEnable ? "checked" : "");
   temp.replace("{sc3}", sacnUniverse);
   temp.replace("{sc4}", sacnPriority);
   ```

### `src/FADER_X_VS/src/WebServerApply.ino`

Add param lookup at top of `applySettings()`:
```cpp
int sc1 = containsParam(b, "sc1");
int sc2 = containsParam(b, "sc2");
int sc3 = containsParam(b, "sc3");
int sc4 = containsParam(b, "sc4");
```

Add save block (after x32 section):
```cpp
// sACN Settings
EEPROM.write(151, sc1 ? 1 : 0);
EEPROM.write(152, sc2 ? 1 : 0);
if(sc3){
  byte u = getParameter(b, sc3).toInt();
  EEPROM.write(153, (u >= 1) ? u : 1);
}
if(sc4){
  byte p = getParameter(b, sc4).toInt();
  EEPROM.write(154, (p >= 1 && p <= 200) ? p : 100);
}
```

---

## Key Implementation Notes

### `SACN.cpp` needs these externs (same pattern as Eos.cpp):
```cpp
extern Net net;
extern void setFaderTarget(byte index, int value);
extern Fader fader1, fader2, fader3, fader4, fader5, fader6, fader7, fader8;
extern byte sacnRxEnable, sacnTxEnable, sacnUniverse, sacnPriority;
```

### Touch/Release Edge Detection Pattern (Bidi mode)
```cpp
// In loop(), for each fader i (0-7):
Fader* f = faderArray[i]; // use pointer array or check each explicitly
bool isTouching = (f->getMode() == FMODE_Touch);  // FMODE_Touch = 1

if(rxEnable){
  byte dmx = sacnReceiver.getSlot(f->getChannel());
  lastRxValue[i] = dmx;
  int target = (dmx * 1023) / 255;

  if(txEnable){
    // Bidi: only drive motor when not touching
    if(!isTouching){
      setFaderTarget(f->getChannel(), target);
    }
    // Snap back on release (falling edge of touch)
    if(prevTouchState[i] && !isTouching){
      setFaderTarget(f->getChannel(), (lastRxValue[i] * 1023) / 255);
    }
  } else {
    // Pure slave: always drive
    setFaderTarget(f->getChannel(), target);
  }
  prevTouchState[i] = isTouching;
}
```
Note: `FMODE_Touch` is defined in `Fader.cpp` as `1` — needs to be accessible from `SACN.cpp`. Either `extern` the define or include `Fader.h`.

### TX Keepalive rate
800ms default. Not user-configurable in this phase (keepalive is a protocol correctness requirement, not a tuning parameter for users).

### OP_Dance catch-all guard
The existing `}else if(globalMode>=OP_Dance){` in `loop()` will catch `OP_sACN=11` since 11 > 10. The sACN dispatch **must** appear before that block. Double-check after insertion.

---

## Verification Checklist
1. PlatformIO build clean for `teensy41` target
2. Web UI: mode dropdown saves to EEPROM; sACN section renders only when mode=11; checkboxes and fields persist across reload
3. RX (pure slave): send sACN universe 1 from any source → faders motor to correct positions → DMX 0=fader bottom, DMX 255=fader top
4. RX touch snap-back: grab fader while sACN active → release → motors back to sACN level
5. TX (pure output): move fader → confirm valid E1.31 packet on network (Wireshark or sACNView) → keepalive fires when idle
6. Bidi (RX+TX both on): move fader → TX fires; release → motor snaps back to sACN level 
7. Factory reset → EEPROM 151-154 defaults restore correctly
8. Mode change away from sACN and back → `setup()` called cleanly, no stale state

---

## Roadmap / Out of Scope
- Universe > 255 (requires patching `teensysacn::Receiver` byte → uint16_t + multicast IP as `239.255.(u>>8).(u&0xFF)`)
- Per-fader universe for TX (multi-universe output)
- Cross-mode stacking (e.g. MIDI drive + sACN TX as a combined mode — needs architecture rethink)
