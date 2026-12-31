<!-- Improved compatibility of back to top link: See: https://github.com/othneildrew/Best-README-Template/pull/73 -->
<a id="readme-top"></a>

<!--  *** Thanks for checking out the Best-README-Template. If you have a suggestion that would make this better, please fork the repo and create a pull request or simply open an issue with the tag "enhancement". Don't forget to give the project a star! Thanks again! Now go create something AMAZING! :D -->



<!-- /// d   u   b   p   i   x   e   l  ---  f   a   d   e   r   ////--v1.4.0 -->
<!--this has additionally been modifed by @dubpixel for hardware use -->
<!--search dpx_faded_frm.. search & replace is COMMAND OPTION F -->

<!--this is the version for software -->
<!--todo ** add small product image thats not in a details tag -->
<!--todo ** new software product image? Remove it? -->
<!--igure out how to get the details tag to properly render in jekyll for gihub pages.-->



<!-- PROJECT SHIELDS -->
<!--
*** I'm using markdown "reference style" links for readability.
*** Reference links are enclosed in brackets [ ] instead of parentheses ( ).
*** See the bottom of this document for the declaration of the reference variables
*** for contributors-url, forks-url, etc. This is an optional, concise syntax you may use.
*** https://www.markdownguide.org/basic-syntax/#reference-style-links
***
-->
<div align="center">

[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![License][license-shield]][license-url]
[![LinkedIn][linkedin-shield]][linkedin-url]
</div>
<!-- PROJECT LOGO -->
<div align="center">
  <a href="https://github.com/dubpixel/dpx_faded_frm">
    <img src="images/logo.png" alt="Logo" height="120">
  </a>
<h1 align="center">dpx_faded_frm</h1>
<h3 align="center"><i>a dubpixel fork of stagehacks/FADER_X</i></h3>
  <p align="center">
    Teensy 4.1 firmware for FADER_4 and FADER_8 motorized fader banks — forked from <a href="https://github.com/stagehacks/FADER_X">stagehacks/FADER_X</a> and customized by dubpixel. Supports MIDI, QLab, ETC Eos, X32/M32, X Air, DiGiCo, sACN and raw OSC, with a built-in web configuration app.
    <br />
     »  
     <a href="https://github.com/dubpixel/dpx_faded_frm"><strong>Project Here!</strong></a>
     »  
     <br />
    <a href="https://github.com/dubpixel/dpx_faded_frm/issues/new?labels=bug&template=bug-report---.md">Report Bug</a>
    ·
    <a href="https://github.com/dubpixel/dpx_faded_frm/issues/new?labels=enhancement&template=feature-request---.md">Request Feature</a>
    </p>
</div>
   <br />
<!-- TABLE OF CONTENTS -->
<details>
  <summary><h3>Table of Contents</h3></summary>
<ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>    
    <li><a href="#reflection">Reflection</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
</ol>
</details>
<!-- ABOUT THE PROJECT -->
<details>
<summary><h3>About The Project</h3></summary>

> 🍴 Forked from [stagehacks/FADER_X](https://github.com/stagehacks/FADER_X) — modified and maintained by [dubpixel](https://www.dubpixel.tv).

Teensy 4.1 firmware for the FADER_4 and FADER_8 motorized fader banks, originally by [Stage Hacks](https://www.stagehacks.com). Hardware: [triangle-ears.com](https://triangle-ears.com).

**Supports:**
- Generic MIDI
- QLab (MIDI + UDP OSC)
- ETC Eos (TCP OSC)
- X32/M32 and X Air (UDP OSC)
- DiGiCo (UDP OSC)
- sACN / E1.31 (RX slave, TX output, or bidirectional)
- Raw OSC (`/fader/N`, for disguise d3, Companion, TouchOSC)

**Features:**
- Built-in web server hosts a configuration web app
- Up to 4 virtual pages/banks of faders
- Advanced motion easing for motorized fader moves
- Custom OSC library
- Per-fader calibration and a serial command line (USB, 115200 baud)
- Board option "dpx faders v0.5" (four faders) in the web app; ships in MIDI mode

*author(s): [dubpixel](https://www.dubpixel.tv) · i@dubpixel.tv | based on [sparks-alec/FADER_X](https://github.com/stagehacks/FADER_X)*

<h3>Images</h3>

### FRONT
![FRONT][product-front]
</details>
<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Built With 
 
 * [![Teensyduino][teensyduino-shield]][teensyduino-url]
 * [![QNEthernet][qnethernet-shield]][qnethernet-url]
<p align="right">(<a href="#readme-top">back to top</a>)</p>
<!-- GETTING STARTED -->

## Getting Started

  ### Prerequisites
  * [Teensyduino](https://www.pjrc.com/teensy/td_download.html) installed
  * `QNEthernet` and `Easing` libraries (via Teensyduino Library Manager)

  ### Installation

  1. Download this repo and open `FADER_X.ino` in Teensyduino
  2. Go to `Tools` > `Manage Libraries` — install **QNEthernet** and **Easing**
  3. Connect your Teensy 4.1 via USB
  4. `Tools` > `Board` > `Teensyduino` → select **Teensy 4.1**
  5. `Tools` > `Port` → select the Teensy
  6. `Tools` > `USB Type` → select **MIDI**
  7. Upload

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- USAGE EXAMPLES -->
## Usage

### Accessing the Configuration Web App
Navigate to the device's IP address in any browser. Default factory IP: `192.168.1.130`. Set your computer to a compatible static address (e.g. `192.168.1.120`, subnet `255.255.255.0`).

---

### Changing Fader Pages
FADER_X supports **(4) virtual Fader Pages** with unique channel assignments per page.

**via MIDI** — Send a MIDI Program Change over USB MIDI (channel configurable in web app).

**via OSC** — Send `/page {1-4}` UDP OSC to port `29979`. Example: `/page 2`.

---

### Device Modes

<details>
<summary><b>Generic MIDI</b></summary>

No OSC is sent. Web server stays active. Responds to `/page` messages.

| Parameter | Factory Default |
| --- | --- |
| Send Channel | 1 |
| Listen Channel | 1 |

</details>

<details>
<summary><b>QLab</b></summary>

Connects via UDP OSC. QLab's default listen port is `53000`, reply port `53001`. QLab's main fader is **Channel 0**.

| Parameter | Factory Default | Notes |
| --- | --- | --- |
| OSC Destination Port | 53000 | QLab default listen port |
| OSC Passcode | 5353 | Enabled by default in QLab 5 |
| Maximum Volume | 12dB | Match `Max Volume Limit` in Workspace Settings → Audio |
| Minimum Volume | -60dB | Match `Min Volume Limit` in Workspace Settings → Audio |
| Auto MIDI Switch | — | Toggles pages 1/2 or 3/4 based on whether selected cue has a Levels tab |

</details>

<details>
<summary><b>ETC Eos</b></summary>

TCP connection on port `3037`. Enable **Third Party OSC** in the Eos Shell. `OSC Destination Port` is ignored.

To change pages from a Magic Sheet, use Command `/page=1` on an object with Target: `Command`.

| Parameter | Factory Default | Notes |
| --- | --- | --- |
| OSC Bank ID | 1 | Must be unique per device — tablets use ID 0 |
| Fader Count | 40 | Highest fader number you wish to control |

</details>

<details>
<summary><b>DiGiCo</b></summary>

On the console: `Setup` > `External Control` → set to `YES`, enable your device.
> Note: V685 software only supports one OSC device.

In the FADER_X web app:
- `OSC Destination Port` → match the console's OSC receive port
- `Receive Port` → match the console's OSC send port

</details>

<details>
<summary><b>X32 / M32</b></summary>

Connects via UDP OSC on port `10023`. `OSC Destination Port` is ignored.

</details>

<details>
<summary><b>X Air</b></summary>

Connects via UDP OSC on port `10024`. Same behavior as X32, with Channel, DCA and Bus targets.

</details>

<details>
<summary><b>Raw OSC</b></summary>

Plain OSC, no console protocol. Receive `/fader/N` with a float 0-1 or an integer 0-1023; moving a fader sends `/fader/N` in the chosen format (float 0-1, int 0-1023 or int 0-255). The address prefix (default `/fader`), Receive Port and OSC Destination are set in the web app. `/page N` works on the receive port and on the page port `29979`.

</details>

<details>
<summary><b>sACN / E1.31</b></summary>

Native E1.31 implementation using QNEthernet — no additional library required. Behavior is controlled by two independent flags set in the web app:

| RX | TX | Behavior |
|----|----|----------|
| on | on | **Bidirectional** — fader movement transmits sACN; on release, motor snaps back to last received value |
| on | off | **Pure slave** — incoming sACN drives fader motors continuously |
| off | on | **Pure output** — fader movement transmits sACN; keepalive packet sent every 800 ms |

| Parameter | Factory Default | Notes |
| --- | --- | --- |
| RX Enable | on | Listen for incoming sACN on the configured universe |
| TX Enable | off | Transmit fader positions as sACN output |
| Universe | 1 | E1.31 universe (1–255) |
| TX Priority | 100 | E1.31 source priority (1–200) |

SACN uses multicast UDP port `5568`. Multicast address is `239.255.0.<universe>`. The device CID is derived from the Teensy MAC address and is stable across reboots.

</details>

---

### Network Buttons
Hold a button for more than **5 seconds**, then release.
- **SW2 (STATIC)** → back to the static `192.168.1.130` address
- **SW1 (DHCP)** → switch to DHCP networking

---

### Serial Commands
USB serial at **115200** baud. `status` (`s`), `help` (`h`), `stop` (`x`), `calibrate` (`c`), `drive` (`d`), `heartbeat` (`b`), `serial SN1001` (set the unit serial number once). Run `calibrate all` after fitting new faders.

---

### Troubleshooting
The device answers serial commands (`status` shows the IP, mode and fader positions) over USB serial at **115200 baud**. Use the Teensyduino Serial Monitor or [Serial for macOS](https://www.decisivetactics.com/products/serial/).

---

### Hardware Tuning
1. Remove the front cover with an **M2.5 hex tool**
2. Slightly loosen motor-mount screws (Phillips 0 or 00 screwdriver)
3. Adjust motor position to suit, retighten
4. Tune `Minimum Speed` in the web app if needed
<!-- REFLECTION -->
## Reflection

* what did we learn? 
  - _x_
* what do we like/hate?
  - _y_
* what would/could we do differently?
  - _z_
  <!-- ROADMAP -->
## Roadmap

- [ ] Feature 1
    - [ ] Nested Feature

See the [open issues](https://github.com/dubpixel/dpx_faded_frm/issues) for a full list of proposed features (and known issues).

<!-- CONTRIBUTING -->
## Contributing

_Contributions are what make the open source community such an amazing place to learn, inspire, and create. Any contributions you make are **greatly appreciated**._

If you have a suggestion that would make this better, please fork the repo and create a pull request. You can also simply open an issue with the tag "enhancement".
Don't forget to give the project a star! Thanks again!

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

### Top contributors:
<a href="https://github.com/dubpixel/dpx_faded_frm/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=dubpixel/dpx_faded_frm" alt="contrib.rocks image" />
</a>

<!-- LICENSE -->
## License
Distributed under the MIT License. See `LICENSE.txt` for more information.
<!-- CONTACT -->
## Contact

  ### Joshua Fleitell - i@dubpixel.tv

  Project Link: [https://github.com/dubpixel/dpx_faded_frm](https://github.com/dubpixel/dpx_faded_frm)

<!-- ACKNOWLEDGMENTS -->
## Acknowledgments

  * [sparks-alec](https://github.com/stagehacks/FADER_X) — original FADER_X firmware this is forked from
  * [Stage Hacks](https://www.stagehacks.com) — the original FADER_4 / FADER_8 project
  * [ssilverman/QNEthernet](https://github.com/ssilverman/QNEthernet) — Ethernet library for Teensy 4.1

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
<!-- https://www.markdownguide.org/basic-syntax/#reference-style-links -->
[contributors-shield]: https://img.shields.io/github/contributors/dubpixel/dpx_faded_frm.svg?style=flat-square
[contributors-url]: https://github.com/dubpixel/dpx_faded_frm/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/dubpixel/dpx_faded_frm.svg?style=flat-square
[forks-url]: https://github.com/dubpixel/dpx_faded_frm/network/members
[stars-shield]: https://img.shields.io/github/stars/dubpixel/dpx_faded_frm.svg?style=flat-square
[stars-url]: https://github.com/dubpixel/dpx_faded_frm/stargazers
[issues-shield]: https://img.shields.io/github/issues/dubpixel/dpx_faded_frm.svg?style=flat-square
[issues-url]: https://github.com/dubpixel/dpx_faded_frm/issues
[license-shield]: https://img.shields.io/github/license/dubpixel/dpx_faded_frm.svg?style=flat-square
[license-url]: https://github.com/dubpixel/dpx_faded_frm/blob/main/LICENSE.txt
[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=flat-square&logo=linkedin&colorB=555
[linkedin-url]: https://linkedin.com/in/jfleitell
[product-front]: images/front.png
[product-rear]: images/rear.png
[product-front-rendering]: images/front_render.png
[product-rear-rendering]: images/rear_render.png
[product-pcbFront]: images/pcb_front.png
[product-pcbRear]: images/pcb_rear.png
[Next.js]: https://img.shields.io/badge/next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white
[Next-url]: https://nextjs.org/
[React.js]: https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB
[React-url]: https://reactjs.org/
[Vue.js]: https://img.shields.io/badge/Vue.js-35495E?style=for-the-badge&logo=vuedotjs&logoColor=4FC08D
[Vue-url]: https://vuejs.org/
[Angular.io]: https://img.shields.io/badge/Angular-DD0031?style=for-the-badge&logo=angular&logoColor=white
[Angular-url]: https://angular.io/
[Svelte.dev]: https://img.shields.io/badge/Svelte-4A4A55?style=for-the-badge&logo=svelte&logoColor=FF3E00
[Svelte-url]: https://svelte.dev/
[teensyduino-shield]: https://img.shields.io/badge/Teensyduino-PJRC-orange?style=flat-square
[teensyduino-url]: https://www.pjrc.com/teensy/td_download.html
[qnethernet-shield]: https://img.shields.io/badge/QNEthernet-ssilverman-blue?style=flat-square
[qnethernet-url]: https://github.com/ssilverman/QNEthernet
[Laravel.com]: https://img.shields.io/badge/Laravel-FF2D20?style=for-the-badge&logo=laravel&logoColor=white
[Laravel-url]: https://laravel.com
[Bootstrap.com]: https://img.shields.io/badge/Bootstrap-563D7C?style=for-the-badge&logo=bootstrap&logoColor=white
[Bootstrap-url]: https://getbootstrap.com
[JQuery.com]: https://img.shields.io/badge/jQuery-0769AD?style=for-the-badge&logo=jquery&logoColor=white
[JQuery-url]: https://jquery.com 
[KiCad.org]: https://img.shields.io/badge/KiCad-v8.0.6-blue
[KiCad-url]: https://kicad.org 
[Fusion-360]: https://img.shields.io/badge/Fusion360-v4.2.0-green
[Autodesk-url]: https://autodesk.com 
[FastLed.io]: https://img.shields.io/badge/FastLED-v3.9.9-red
[FastLed-url]: https://fastled.io 
