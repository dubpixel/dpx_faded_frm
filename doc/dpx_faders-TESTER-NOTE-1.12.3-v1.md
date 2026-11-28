# dpx faders v0.5 firmware 1.12.3: tester note (v1, 2026-11-28)

A 4-fader motorized fader bank (Teensy 4.1). This unit ships flashed with firmware 1.12.3, calibrated, in **MIDI mode** so it works over USB with no network setup.

## Quick start
1. Power it over USB (data cable). It shows up as a USB MIDI device named **FADER_X**.
2. MIDI mode: fader N sends **CC N** (value 0-127) on MIDI channel 1 when you touch it. It follows incoming CC N the same way (CC value x 8 = position). A Program Change 1-4 on channel 1 selects fader page 1-4 (pages let the four faders control up to 16 channels).
3. For network use, plug in Ethernet. Default address is **192.168.1.130**, mask 255.255.255.0 (set your computer to a free 192.168.1.x address, for example 192.168.1.120). Open **http://192.168.1.130** for the configuration page.

## Buttons (hold more than 5 seconds, then release)
- **SW1 (labeled DHCP):** switch to DHCP. The unit takes an address from your router; find it on the router or over serial (below).
- **SW2 (labeled STATIC):** back to 192.168.1.130.

## Modes (pick in the web page; the unit restarts its network when you save)
MIDI (default), QLab, ETC Eos, DiGiCo, Behringer X32 / M32, X Air, sACN (E1.31), OSC (raw). Settings persist across power cycles.

## Serial commands (USB serial, 115200 baud)
Type a command and press Enter; characters echo as you type. One-letter shortcuts: `s` status, `h` help, `x` stop, `c` calibrate, `d` drive, `b` heartbeat. `status` shows firmware, mode, IP, and each fader's position.

## What to tell us
- Anything that twitches, hunts or buzzes at rest, and which fader and where in its travel.
- Anything that stops working after a power cycle, a mode change or a long idle.
- What console or software you used and what happened. **All six protocols were tested against simulated consoles, not real ones**, so real-console reports are the most valuable.

## Known limits
- Four faders only (faders 5-8 are disabled on this board).
- The unit was tested on two bench boards; fader end-stops read about 3-8 counts from 0 at the bottom.
- One unconfirmed oddity: ETC Eos mode connected on the second try once during testing.
- No display is fitted; the on-board OLED and LED connectors on later boards are not supported yet.
