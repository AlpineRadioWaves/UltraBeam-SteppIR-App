# Ultrabeam Control for macOS

Control an [Ultrabeam](https://www.ultrabeam.it) antenna with the **old controller** (the one before the RCU-06) from a Mac, over RS-232.

*[Deutsche Anleitung](README.de.md)*

<img src="docs/main-en.png" alt="Main screen" width="400"> <img src="docs/settings-en.png" alt="Settings" width="400">

## Features

- Set band and frequency, direction (normal, 180°, bidirectional) and retract the elements
- Feedback from the controller: frequency, direction, elements moving
- Follow the radio through a Hamlib NET rigctl server, for example [Nexus](https://github.com/kd9taw/nexus): immediately or from 25, 50 or 100 kHz
- Antennas for 20 to 6 m or 40 to 6 m
- Connects automatically if you want, also when the adapter or the controller is switched on later
- English, German, French, Spanish and Portuguese
- Own Mac window, plus the same page in a browser on the same Mac: `http://127.0.0.1:8573/`

## What was tested

- Old controller with **firmware 1.32**, a 6 to 20 m antenna and an FTDI USB to RS-232 adapter: frequency, direction, retract and feedback work.
- Other firmware versions, the RCU-06 and 40 m antennas have **not** been tested. Reports are welcome as an issue.

## You need

- A Mac with the Apple Command Line Tools (`xcode-select --install`)
- A USB to RS-232 adapter with real RS-232 levels (not TTL) that carries **DTR**
- A 9-pin serial cable, all wires connected, to the RS-232 socket of the controller (radio/PC), not to the firmware upgrade port

No pins need to be bridged. DTR on pin 4 switches the controller to its own protocol.

## Install

1. Download this repository (**Code > Download ZIP**) and unpack it.
2. Open Terminal in the folder and run:
   ```bash
   bash ultrabeam_app_bauen.sh
   ```
3. Start **Ultrabeam** from Applications. Select the COM port under **Settings**, then press **Connect** on the main screen.

Port **Demo** lets you try the app without a controller. To update, quit the app and run the script again. Your settings are kept.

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

This is a private amateur radio project. It is not connected to Ultrabeam or WiMo. Use at your own risk.
