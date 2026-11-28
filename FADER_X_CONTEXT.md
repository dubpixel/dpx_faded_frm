# FADER_X Firmware — Codebase Context

## What It Is

FADER_X is Teensy 4.1 firmware for a DubPixel motorized fader controller (DPX fork of the stagehacks FADER_X hardware). It drives **8 motorized channel faders** and **8 rotary encoders** over Ethernet, presenting itself as a control surface to various A/V and lighting systems. Configuration is done through a built-in web UI served directly from the Teensy.

---

## Hardware Summary

| Component | Detail |
|---|---|
| MCU | Teensy 4.1 |
| Faders | 8 × analog + dual H-bridge motor (PWM) |
| Encoders | 8 × rotary |
| Buttons | Pin 33 (Static IP reset), Pin 41 (DHCP toggle — note: mispinned on early boards, should be 40) |
| Comms | Ethernet (QNEthernet), USB MIDI, Serial8 hardware MIDI |
| Config | Web browser via port 80 |

---

## Operation Modes

Set in the web UI. Stored in EEPROM address 24.

| Value | `#define` | Protocol | Notes |
|---|---|---|---|
| 1 | `OP_Midi` | USB MIDI CC | Faders and encoders send/receive CC |
| 2 | `OP_Midi_NoMotor` | USB MIDI CC | Same, motors disabled |
| 3 | `OP_QLab` | OSC/UDP + optional USB MIDI | Audio slider levels on selected cue; auto-switches to MIDI for lighting cues |
| 6 | `OP_Eos` | OSC/TCP (SLIP-encoded) | Fader bank registration; encoder 0-1 = H/S color, encoder 2-3 = pan/tilt |
| 7 | `OP_DiGiCo` | OSC/UDP | Custom log↔linear dB curve |
| 8 | `OP_X32` | OSC/UDP port 10023 | 6 target types: Ch, DCA, Bus, Aux In, FX Return, Matrix; `/xremote` subscription every 9s |
| 9 | `OP_XAIR` | OSC/UDP port 10024 | Same as X32 mode, 3 targets: Ch, DCA, Bus |
| 10 | `OP_Dance` | — | Startup fader animation, then loads actual stored mode |
| 11 | `OP_sACN` | E1.31 multicast UDP port 5568 | Behavior derived from `rxEnable`/`txEnable`: pure slave, pure output, or bidi HTP/LTP with touch-release snap-back |

---

## File Structure

```
src/FADER_X_VS/
├── platformio.ini          # Build config (Teensy 4.1, lib deps)
├── lib/
│   └── SACN/               # Local E1.31 library (QNEthernet-native)
│       ├── SACN.h
│       ├── SACN.cpp
│       └── library.json
└── src/
    ├── FADER_X.ino         # Main: setup(), loop(), globals, mode dispatch
    ├── Fader.h / .cpp      # Fader + Encoder classes, motor/touch state machine
    ├── Net.h / .cpp        # Ethernet init, DHCP/static, OSC page-change recv
    ├── OSC.h / .cpp        # Lightweight OSCMessage parser/builder (UDP + SLIP)
    ├── MIDI.h / .cpp       # USB MIDI CC send/receive
    ├── QLab.h / .cpp       # QLab OSC/UDP + MIDI hybrid mode
    ├── Eos.h / .cpp        # ETC Eos OSC/TCP SLIP fader bank
    ├── X32.h / .cpp        # Behringer X32/M32 + XAIR OSC/UDP
    ├── DiGiCo.h / .cpp     # DiGiCo OSC/UDP with log↔linear scaling
    ├── Dance.ino           # Startup motor animation
    ├── WebServer.ino       # HTTP GET handler + all HTML template strings
    ├── WebServerApply.ino  # POST /apply handler — parses form, writes EEPROM
    ├── Calibrate.ino       # Wiper calibration state machine (drives into end stops, stores raw min/max)
    ├── SerialCLI.ino       # Serial commands: status, heartbeat, drive, stop, help
    ├── MotorPage.h         # HTML/JS for the /motor test page (header, not .ino: converter would parse the JS)
    ├── reset.ino           # newSettings(), factoryReset(), resetNetStatic()
    └── name.c              # Teensy USB device name string
```

---

## Architecture

### Main Loop (`FADER_X.ino`)

```
setup()
  → factoryReset() if version mismatch in EEPROM
  → pin modes for buttons
  → usbMIDI.setHandleProgramChange()

loop()
  → newSettings() if globalNewSettingsFlag set   ← called after any EEPROM write
  → net.loop()                                   ← web server + OSC page changes
  → mode dispatcher → midi/qlab/eos/x32/digico/dance .loop()
  → fader1–8 .loop()                             ← each fader runs its own state machine
  → button1/2 debounce
    → hold 5s → resetNetStatic()
```

### Fader State Machine (`Fader.cpp`)

Each `Fader` cycles through four modes:

```
Rest → (touch detected)  → Touch → (300ms no touch)  → Rest
     → (target changed)  → Motor → (easing complete) → Rest
     → (pause called)    → Pause
```

- **Rest**: idles, polls for touch delta or target change
- **Touch**: reads analog position, fires `touchEvent()` every `globalMessageWaitMillis` ms if moved >3 units
- **Motor**: drives H-bridge PWM using ExpoOut easing. Speed = `min(minSpeed + |distance| / speedScale, 255)`. Reverses direction if `globalRotated` is set.
- **Pause**: kills motor output, used during network reconnection to avoid glitches
- A fader is permanently disabled if analog reads >4075 at startup (open circuit / not installed)

### Global Fader Target Array

All protocol modules write to and read from:

```cpp
int globalFaderTargets[255];   // indexed by channel number (0–255), range 0–1023
byte globalFaderChannels[32];  // 8 faders × 4 pages → channel number mapping
```

When you call `setFaderTarget(channel, value)`, the `Fader` whose active channel matches picks it up on its next `loop()` and moves there. Call `channelUpdateAll()` after a page change to refresh all fader channels from `globalFaderChannels`.

### Page System

- 4 pages per fader (A/B/C/D), stored in EEPROM bytes 66–97
- Active page in `globalPage` (0-indexed, 0–3)
- Switch page via:
  - MIDI Program Change (if enabled, stored in EEPROM 29/30)
  - OSC `/page {1–4}` to UDP port 29979 (always listening)
  - Internal calls (e.g. QLab auto-MIDI page switch)

### Networking (`Net.cpp`)

- Uses `QNEthernet` — DHCP with 5s timeout, falls back to static if no lease
- Web server on port 80 (config UI)
- UDP on port 29979 (global OSC page-change receiver, always open)
- Each protocol module opens its own additional UDP or TCP socket in its `setup()`

### OSC (`OSC.cpp`)

Custom minimal implementation — not a third-party library. Supports:

- UDP packets (`writeUDP` / parse from raw buffer)
- SLIP-framed TCP (`writeSLIP` / byte-by-byte reader in Eos)
- Parameter types: `int` (`i`), `float` (`f`), `String` (`s`)
- `match()` for wildcard `*` address pattern matching
- `addressPart(n)` for splitting `/a/b/c` by `/`
- Max 6 parameters per message (`maxParamCount`)

### Web Config UI (`WebServer.ino` / `WebServerApply.ino`)

Fully inline HTML/CSS served as C++ strings with `{token}` substitution. Sections served:

- **Operation** — mode dropdown (submits immediately on change)
- **Fader Channels** — 8 faders × 4 pages of channel number inputs
- **Networking** — static IP, subnet, gateway, ports, destination IP/port
- **Page Selection** — MIDI PC and OSC page-change toggles + channel
- **Mode settings** — MIDI channels / QLab passcode+volume+auto-MIDI / Eos bank+count / X32 target
- **Fader Tuning** — touch sensitivity, message wait, motor min speed, speed scale, PWM frequency, motherboard revision, rotated flag

On POST to `/apply`:
1. Validates session token (CSRF-lite: token generated at boot, embedded as hidden input)
2. Parses each form param with `containsParam()` / `getParameter()`
3. Writes to EEPROM
4. Sets `globalNewSettingsFlag = true` → triggers `newSettings()` on next loop iteration

The live fader position ticker at the bottom of the page polls `/fader` JSON every 100ms via `fetch()`.

---

## EEPROM Map

| Address | Size | Content |
|---|---|---|
| 0 | 1 | `'F'` factory signature |
| 8 | 1 | Version major |
| 9 | 1 | Version subversion (minor) |
| 10 | 1 | Version patch |
| 14 | 2 | `messageWaitMillis` |
| 16 | 1 | `motorMinSpeed` |
| 17 | 1 | `motorSpeedScale` |
| 18 | 2 | `motorFrequency` (PWM Hz) |
| 20 | 1 | Rotated (0/1) |
| 21 | 1 | Motherboard revision: 1 = V1.0-1.3, 2 = V1.4-1.7, 3 = V1.8+, 4 = dpx faders v0.5 (factory default on a never-programmed unit; a valid stored value survives a factory reset). Board 4 has four faders (5-8 disabled, pins unconfigured), no Serial8 display traffic, DHCP button on pin 41 |
| 22 | 1 | Touch sensitivity |
| 24 | 1 | Global mode (`OP_*` value) |
| 29 | 1 | MIDI page control enable (0/1) |
| 30 | 1 | MIDI page channel (1–16) |
| 31 | 1 | OSC page control enable (0/1) |
| 32 | 1 | Net mode (1=static, 2=DHCP) |
| 34–37 | 4 | Static IP octets |
| 38–41 | 4 | Subnet mask octets |
| 42–45 | 4 | Gateway octets |
| 46–47 | 2 | Self port |
| 48–51 | 4 | Destination IP octets |
| 52–53 | 2 | Destination port |
| 62 | 1 | MIDI listen channel |
| 63 | 1 | MIDI send channel |
| 66–97 | 32 | Fader channels (8 faders × 4 pages, sequential) |
| 128 | 1 | QLab max volume (dB) |
| 129 | 1 | QLab min volume (dB, stored as positive) |
| 130 | 1 | QLab MIDI enabled (0/1) |
| 131 | 1 | QLab auto-MIDI switch (0/1) |
| 132–139 | 8 | QLab passcode (char array) |
| 140 | 1 | Eos fader bank ID |
| 141 | 1 | Eos fader count |
| 150 | 1 | X32 target type (1–6) |
| 151 | 1 | sACN RX enable (0/1, default 1) |
| 152 | 1 | sACN TX enable (0/1, default 0) |
| 153 | 1 | sACN universe (1–255, default 1) |
| 154 | 1 | sACN TX priority (1–200, default 100) |
| 155–186 | 32 | Fader wiper calibration: per physical fader slot (A9=0 ... A2=7), uint16 raw min then uint16 raw max (4 bytes each). Default 300 / 3900; implausible values fall back to the default |

| 190 | 1 | Raw OSC receive enable (default 1) |
| 191 | 1 | Raw OSC transmit enable (default 1) |
| 192 | 1 | Raw OSC send format: 0 float 0-1, 1 int 0-1023, 2 int 0-255 |
| 193–194 | 2 | OSC page-control UDP port (uint16, default 29979) |
| 195–210 | 16 | Raw OSC address prefix (NUL padded, default `/fader`) |
| 4200–4215 | 16 | Unit serial number (ASCII letters, digits, `-`, `_`, NUL padded; blank = unset). Set once with the serial command `serial SN1001`; `serial force <text>` overwrites. Survives factory reset because the reset writes only named addresses. Teensy 4.1 EEPROM is 4284 bytes (0-4283); addresses 211-4199 are free |

**Next free addresses**: 155+ (the calibration branch uses 155–186); 211+ otherwise
**Next free addresses**: 187+

---

## Adding a New Protocol Module

### 1. Create `NewProto.h`

```cpp
#include <Arduino.h>
#include <QNEthernet.h>
#include "Fader.h"
#include "OSC.h"
using namespace qindesign::network;

#ifndef NewProto_H
#define NewProto_H

class NewProto {
  public:
    void setup();
    void loop();
    void touchEvent(int channel, Fader *fader);
    void motorEvent(int channel, Fader *fader);
    // optional:
    void knobEvent(byte channel, Encoder *encoder);

  private:
    EthernetUDP udp;
    char buf[Ethernet.mtu() - 20 - 8];
};

#endif
```

### 2. Create `NewProto.cpp`

```cpp
#include "NewProto.h"
#include "Net.h"

extern Net net;
extern void setFaderTarget(byte index, int value);

void NewProto::setup() {
  udp.begin(YOUR_PORT);
}

void NewProto::loop() {
  int size = udp.parsePacket();
  if (size > 0 && size <= sizeof(buf)) {
    udp.read(buf, size);
    OSCMessage msg(buf, size);
    // handle msg...
    // to move a fader: setFaderTarget(channel, value_0_to_1023);
  }
}

void NewProto::touchEvent(int channel, Fader *fader) {
  // fader->getPositionTrimmed() returns 0–1023
  OSCMessage msg("/your/osc/address");
  msg.addFloat(fader->getPositionTrimmed() / 1023.0);
  udp.beginPacket(net.IP_Destination, net.IP_DestinationPort);
  msg.writeUDP(&udp);
  udp.endPacket();
}

void NewProto::motorEvent(int channel, Fader *fader) {
  // called when motor finishes moving — update label if needed
  fader->label("...");
}
```

### 3. `FADER_X.ino` — register the mode

```cpp
// Add include at top
#include "NewProto.h"

// Add define (pick unused int, current max is 11 — OP_sACN)
#define OP_NewProto 12

// Add global instance
NewProto newproto;

// Add to loop() dispatcher
} else if (globalMode == OP_NewProto) {
  newproto.loop();
}
```

### 4. `reset.ino` → `newSettings()` — add setup call

```cpp
} else if (globalMode == OP_NewProto) {
  newproto.setup();
}
```

### 5. `WebServer.ino` → `bodyTemplate` — add dropdown option

```html
<option value='11' {op-11}>My New Proto</option>
```

### 6. (Optional) Add mode-specific settings

If the mode needs its own config fields:
- Add a new `String newprotoTemplate = "<table>...</table>";` in `WebServer.ino` following the existing pattern
- Add `{token}` substitution handling in `serveGET()`
- Parse the new params in `applySettings()` in `WebServerApply.ino`
- Store to EEPROM at address 151+
- Read back in `newSettings()` in `reset.ino`

---

## Key Globals

| Variable | Type | Purpose |
|---|---|---|
| `globalMode` | `byte` | Current operation mode (`OP_*`) |
| `globalFaderTargets[255]` | `int[]` | Motor target per channel, range 0–1023 |
| `globalFaderChannels[32]` | `byte[]` | Channel assignments (8 faders × 4 pages) |
| `globalPage` | `byte` | Active fader page, 0-indexed (0–3) |
| `globalRotated` | `boolean` | Flip motor direction for upside-down mounting |
| `globalMotherboardRevision` | `byte` | 1-4 — selects H-bridge pin array (1 = `PINS_1_*`; 2, 3 and 4 = `PINS_2_*`) |
| `globalTouchSensitivity` | `byte` | Analog delta threshold to detect a touch |
| `globalMessageWaitMillis` | `unsigned short` | Min ms between outgoing OSC/MIDI messages |
| `globalMotorMinSpeed` | `int` | Minimum PWM value for any motor movement |
| `globalMotorSpeedScale` | `int` | Distance-to-speed divisor |
| `globalNewSettingsFlag` | `boolean` | Set true to trigger `newSettings()` next loop |
| `globalLastBoot` | `long` | `millis()` at last `newSettings()`, used for boot-delay |
| `net` | `Net` | Ethernet/networking singleton |

---

## Build & Upload

Uses PlatformIO with the `teensy41` environment:

```bash
pio run                     # build
pio run --target upload     # upload via teensy-cli
pio device monitor          # serial monitor at 115200 baud
```

**Dependencies** (auto-fetched via `platformio.ini`):

| Library | Purpose |
|---|---|
| `ssilverman/QNEthernet` v0.30.1 | Teensy 4.1 native Ethernet stack |
| `hideakitai/Easing` | ExpoOut easing for motor movement |
| `stagehacks/TeensySACN` | sACN/E1.31 receiver (available, not yet wired to a mode) |
| `ssilverman/TeensyDMX` | DMX512 TX/RX (available, not yet wired to a mode) |

Build flag `-D USB_MIDI_SERIAL` enables combined USB MIDI + Serial mode on the Teensy.

---

## Runtime Behavior Notes

- **First boot / version mismatch** → auto factory reset (rewrites all EEPROM defaults). Version check is `EEPROM[0]=='F'` && `EEPROM[8]==MAJOR` && `EEPROM[9]==SUBVERSION`
- **Every startup** → always runs `Dance` mode (staggered fader wave animation) for ~1.4 s, then loads the stored mode from EEPROM
- **Button 1 (pin 33), hold 5s** → `resetNetStatic()` — resets network EEPROM to static defaults, echoes config to serial
- **Button 2 (pin 41/40 depending on board rev), hold 5s** → toggles DHCP/static
- **Serial Monitor (115200)** → logs mode switches, IP assignments, Ethernet link state changes, loop hang warnings
- **Hung loop detection** → any `loop()` iteration taking >4ms prints a warning to serial
- **Default network config**: static IP `192.168.1.130`, subnet `255.255.255.0`, gateway `192.168.1.1`, destination `192.168.1.120` (set in `resetNetStatic()` / `factoryReset()` in `reset.ino`; the web UI's invalid-entry fallbacks in `WebServerApply.ino` match)
- **Motherboard pin maps**:
  - Rev 1 (V1.0–1.3): `PINS_1_A/B`
  - Rev 2–3 (V1.4+): `PINS_2_A/B`
