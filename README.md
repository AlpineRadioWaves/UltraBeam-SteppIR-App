# Ultrabeam and SteppIR Control for Mac, Linux and Windows

Control an Ultrabeam or SteppIR antenna from your computer.

| Controller | Connection |
|---|---|
| Ultrabeam, old controller (before the RCU-06) | RS-232 |
| Ultrabeam RCU-06 | USB, or DATA IN (RS-232) |
| SteppIR SDA 100 and SDA 2000 | Data Out (RS-232) |

**[User manual](MANUAL.md)** ([PDF](docs/Ultrabeam-Manual.pdf)) · [Deutsche Kurzanleitung](README.de.md)

<img src="docs/main-en.png" alt="Main screen" width="400"> <img src="docs/settings-en.png" alt="Settings" width="400">

## Features

- Set band and frequency, direction (normal, 180°, bidirectional) and retract the elements
- Feedback from the controller: frequency, direction, elements moving
- Follow the radio through a Hamlib NET rigctl server, for example [Nexus](https://github.com/kd9taw/nexus): immediately or from 25, 50 or 100 kHz
- Antennas for 20 to 6 m, 40 to 6 m or 80 to 6 m
- Connects automatically if you want, also when the adapter or the controller is switched on later
- English, German, French, Spanish and Portuguese
- Own window, plus the same page in a browser on the same computer: `http://127.0.0.1:8573/`

## Download

- **Windows 10/11 (64 bit):** [Ultrabeam-windows.zip](downloads/Ultrabeam-windows.zip): unpack completely, double-click `Ultrabeam.cmd`
- **Linux:** [Ultrabeam-linux.tar.gz](downloads/Ultrabeam-linux.tar.gz): unpack, run `sh install.sh`
- **Mac:** [build it yourself](#build-and-install) with one command

## What was tested

- **Mac**, old controller with **firmware 1.32**, a 6 to 20 m antenna and an FTDI USB to RS-232 adapter: frequency, direction, retract and feedback work. Tested with version 1.5.
- **Linux and Windows:** tested with a simulated controller only, not yet with a real one.
- **RCU-06 and SteppIR:** built from the published protocol descriptions and tested with simulators only. **Not yet tested with real hardware.** Reports are very welcome as an issue.
- Other firmware versions and antennas for 40 m and below have not been tested.

## You need

- A computer with macOS, Linux or Windows 10/11 (64 bit)
- For RS-232: a USB to RS-232 adapter with real RS-232 levels (not TTL). For Ultrabeam it must carry **DTR**.
- **Old Ultrabeam controller:** a 9-pin serial cable, all wires connected, to the RS-232 socket (radio/PC), not to the firmware upgrade port. No pins need to be bridged. DTR on pin 4 switches the controller to its own protocol.
- **RCU-06:** a USB cable is enough, no adapter needed.
- **SteppIR:** a three-wire null modem cable to the Data Out socket. ⚠️ **Connect only pins 2, 3 and 5**, with 2 and 3 crossed. Other pins can carry voltage. See the [manual](MANUAL.md#2-connecting-the-controller).

## Build and install

Download this repository (**Code > Download ZIP**), unpack it, open a terminal in the folder and run the script on a Mac or Linux computer:

```bash
bash build_app.sh
```

It asks for the system. You can also name it directly:

| Command | Result | Can be built on |
|---|---|---|
| `bash build_app.sh mac` | **Ultrabeam** in Applications | Mac only |
| `bash build_app.sh linux` | `dist/Ultrabeam-linux.tar.gz` | Mac, Linux |
| `bash build_app.sh windows` | `dist/Ultrabeam-windows.zip` | Mac, Linux |

- **Mac:** needs the Apple Command Line Tools. If they are missing, run `xcode-select --install` once.
- **Linux:** unpack the file on the Linux computer and run `sh install.sh`. It needs Python 3.8 or newer, and tells you if your user may not access serial ports yet. Chrome, Chromium, Edge or Brave gives the app its own window; otherwise it opens in your default browser.
- **Windows:** unpack the ZIP file completely and double-click `Ultrabeam.cmd`. Python is included, nothing needs to be installed. Windows may warn at the first start because the app is not signed.

Then select the controller and the COM port under **Settings** and press **Connect** on the main screen. Port **Demo** lets you try the app without a controller.

Closing the window ends the app. If it opened in your default browser instead, use **Settings > Quit**.

## Following the radio

The app only reads the frequency and the TX status; it never changes anything on the radio. The default address is `127.0.0.1:4532`.

- The antenna moves once the frequency has settled, and never while you transmit.
- After connecting it waits for the first frequency change. Turn **Follow the radio** off and on to retune at once.
- **Retract** turns following off.

## Please note

⚠️ **Do not transmit while the elements are moving.** The app shows this but does not lock your transmitter.

## If it does not connect

- Quit other programs that use the port, such as PstRotator.
- Unplug the cable at the controller, connect pin 2 to pin 3 at the free end and press **Test cable** under **Data log**.
- Open an issue with the text from **Data log > Copy log**.

## License

[GPL-3.0](LICENSE). 73, OE4JHW

The Windows package contains Python from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) under its own license (`python/LICENSE.txt`).

This is a private amateur radio project. It is not connected to Ultrabeam, SteppIR or WiMo. Use at your own risk.
