# Ultrabeam Control – User Manual

For Mac, Linux and Windows, version 1.5

This app controls **Ultrabeam** antennas (old controller and RCU-06) and **SteppIR** antennas (SDA 100 and SDA 2000) over a serial port. It sets frequency and direction, retracts the elements, shows what the controller reports, and can follow your radio.

> ⚠️ **Do not transmit while the elements are moving.** The app shows when they move, but it does not lock your transmitter.

## Contents

1. [What you need](#1-what-you-need)
2. [Connecting the controller](#2-connecting-the-controller)
3. [Installing the app](#3-installing-the-app)
4. [First start](#4-first-start)
5. [Main screen](#5-main-screen)
6. [Following the radio](#6-following-the-radio)
7. [Settings](#7-settings)
8. [Data log](#8-data-log)
9. [Using a browser](#9-using-a-browser)
10. [Troubleshooting](#10-troubleshooting)
11. [Technical data](#11-technical-data)

## 1. What you need

- One of these controllers:
   - Ultrabeam, old controller (the one before the RCU-06)
   - Ultrabeam RCU-06
   - SteppIR SDA 100 or SDA 2000
- A computer with macOS, Linux or Windows 10/11 (64 bit)
- The right cable, see the next chapter
- For RS-232: a USB to RS-232 adapter with real RS-232 levels. A TTL adapter (3.3 or 5 V) does not work.

## 2. Connecting the controller

### Ultrabeam, old controller

Use a normal 9-pin serial cable, straight through, male to female, on the RS-232 socket for the radio or PC. **Do not use the firmware upgrade port.** The adapter and the cable must carry **DTR (pin 4)**. This signal switches the controller to its own protocol. No pins need to be bridged.

### Ultrabeam RCU-06

Connect the **USB** port of the controller directly to the computer. You can also use the DATA IN socket with an RS-232 adapter; then DTR (pin 4) is needed as well.

### SteppIR SDA 100 and SDA 2000

> ⚠️ **Connect only pins 2, 3 and 5.** Other pins of this socket can carry voltage or are internal test pins. A fully wired cable can cause damage.

Use the **Data Out** socket with an RS-232 adapter and a three-wire null modem cable:

| Controller, Data Out | Adapter |
|---|---|
| Pin 2 | Pin 3 |
| Pin 3 | Pin 2 |
| Pin 5 (ground) | Pin 5 (ground) |

- The app finds the baud rate by itself: 1200, 2400, 4800, 9600 or 19200.
- On the SDA 2000 the radio type in the transceiver setup must not be set to OFF.
- To accept a frequency, the controller must be in **AUTOTRACK** mode. The app switches it on when you set a frequency.
- A radio connected to the Data In socket can also move the antenna in this mode. Use only one of the two.

Switch the controller on afterwards. Only one device can use the RS-232 socket of the old Ultrabeam controller. If your radio was connected here, let the app follow the radio instead (see [chapter 6](#6-following-the-radio)).

## 3. Installing the app

### Windows

1. Download [Ultrabeam-windows.zip](downloads/Ultrabeam-windows.zip).
2. Unpack it completely, for example to your Documents folder. Do not start the app from inside the ZIP file.
3. Double-click `Ultrabeam.cmd`.

Python is included. At the first start Windows may warn you, because the app is not signed. Choose **More info > Run anyway** if you trust this source.

### Linux

1. Download [Ultrabeam-linux.tar.gz](downloads/Ultrabeam-linux.tar.gz).
2. Unpack and install it:
   ```bash
   tar xzf Ultrabeam-linux.tar.gz
   sh Ultrabeam/install.sh
   ```
3. Start **Ultrabeam** from the application menu.

Python 3.8 or newer is needed. If your user may not access serial ports yet, the installer shows the command for it. Log out and in again afterwards.

To remove the app, run `sh Ultrabeam/install.sh remove`.

### Mac

The Mac app is built on your own Mac:

1. On GitHub choose **Code > Download ZIP** and unpack the file.
2. Open Terminal in that folder and run:
   ```bash
   bash build_app.sh mac
   ```
3. Start **Ultrabeam** from Applications.

If the script says that `swiftc` is missing, run `xcode-select --install` once and start the script again.

### Updating

Quit the app, then install the new version the same way. Your settings are kept.

## 4. First start

1. Open the **Settings** tab and select your **Controller** and the **COM port**.
2. Select your **Antenna**: 20 to 6 m, 40 to 6 m or 80 to 6 m.
3. Go to the **Main** tab and press **Connect**. This can take up to 15 seconds.
4. When the controller answers, the display shows its current frequency and **Ready**.

To try the app without a controller, select the port **Demo**.

The app starts in the language of your computer: English, German, French, Spanish or Portuguese. For any other language it uses English.

## 5. Main screen

<img src="docs/main-en.png" alt="Main screen" width="450">

| Control | What it does |
|---|---|
| **Connect / Disconnect** | Opens or closes the connection to the controller |
| **Display** | Frequency reported by the controller, and its state |
| **Band buttons** | Move the antenna to a fixed frequency in the band (see table below) |
| **−100, −25, +25, +100** | Change the frequency in kHz |
| **MHz field and OK** | Enter any frequency, for example `14.250` |
| **Normal, 180°, Bidir** | Direction of the antenna |
| **3/4 λ** | Only for SteppIR vertical antennas, instead of 180° and Bidir |
| **Retract** | Retracts all elements, after a confirmation |
| **Follow the radio** | The antenna follows your radio (see [chapter 6](#6-following-the-radio)) |

Changes made at the controller itself appear in the app after about a second.

| Band | Frequency | Band | Frequency |
|---|---|---|---|
| 80 m | 3.650 MHz | 17 m | 18.118 MHz |
| 60 m | 5.354 MHz | 15 m | 21.225 MHz |
| 40 m | 7.100 MHz | 12 m | 24.940 MHz |
| 30 m | 10.125 MHz | 10 m | 28.500 MHz |
| 20 m | 14.200 MHz | 6 m | 50.150 MHz |

Only the bands of the selected antenna are shown.

### Messages in the display

| Message | Meaning |
|---|---|
| Ready | The elements are in position |
| Elements moving, do not transmit | Wait until this disappears |
| DO NOT TRANSMIT, elements moving | The radio is transmitting while the elements move. Stop at once. |
| Elements retracted | Select a band to extend them again |
| The controller is not responding | See [chapter 10](#10-troubleshooting) |
| Sent, no feedback | Fallback mode, see [chapter 10](#10-troubleshooting) |

## 6. Following the radio

The app can read the frequency of your radio and move the antenna to match. It works with any program that offers a **Hamlib NET rigctl** (rigctld) server, so the type of radio does not matter. The app only reads the frequency and the transmit status. It never changes anything on the radio.

### Setting it up

1. Start the program that controls your radio. In [Nexus](https://github.com/kd9taw/nexus), sharing the radio with other programs is on by default, at `127.0.0.1:4532`.
2. If your program uses another address, enter it under **Settings > Radio (rigctl)**.
3. Tick **Follow the radio** on the main screen.

With Hamlib alone you can start `rigctld` for your radio. It uses port 4532 by default.

### How it behaves

- The antenna moves when the radio has changed by the step selected under **Retune antenna** and has stayed on the new frequency for a moment.
- It never moves while the radio transmits.
- If the radio is outside the range of the antenna, the antenna stays where it is.
- **After connecting, the antenna waits for the first frequency change.** The app then shows *Waiting for a QSY* in orange. The antenna may still be on another band, so check before you transmit. To match it at once, turn **Follow the radio** off and on.
- If you change the antenna by hand, it stays there until the radio moves again by the selected step.
- **Retract** turns following off, so that the elements do not extend again by themselves.

After a band change, give the elements time to move before you transmit. This also applies to digital modes that transmit automatically.

### Status next to the check box

| Status | Meaning |
|---|---|
| Following | Everything is working |
| Waiting for a QSY | Waits for the first frequency change |
| Transmitting | The radio transmits, the antenna stays still |
| Outside antenna range | The antenna does not cover this frequency |
| Radio not reachable | The radio program is not running, or the address is wrong |
| TX status unknown | The program does not report whether the radio transmits. The antenna does not move. |
| Controller not connected | Press **Connect** |

## 7. Settings

<img src="docs/settings-en.png" alt="Settings" width="450">

| Setting | Meaning |
|---|---|
| **Controller** | Ultrabeam or SteppIR. The app recognizes the old Ultrabeam controller and the RCU-06 by itself. It can only be changed while disconnected. |
| **Vertical antenna** | Only for SteppIR: tick this for a vertical antenna |
| **COM port** | Port of your adapter or controller. It can only be changed while disconnected. |
| **Connect automatically** | Connects at the start, and when the adapter or the controller is switched on later. After **Disconnect** the app stays disconnected until you press **Connect** or start it again. |
| **Antenna** | 20 to 6 m, 40 to 6 m or 80 to 6 m. Select what your antenna can really do. |
| **Retune antenna** | How far the radio must move before the antenna follows: immediately, or from 25, 50 or 100 kHz. The default is 50 kHz. *Immediately* reacts from 1 kHz and makes the motors run much more often. |
| **Radio (rigctl)** | Address of the Hamlib NET rigctl server, normally `127.0.0.1:4532` |
| **Language** | Changes at once |
| **Web page** | Opens the same screen in your browser |
| **Quit** | Ends the app (Linux and Windows) |

All settings are saved automatically.

## 8. Data log

<img src="docs/log-en.png" alt="Data log" width="450">

This tab shows what the app and the controller exchange. **TX** is sent by the app, **RX** comes from the controller.

- **Copy log** copies the text, for example for a problem report.
- **Test cable** checks the adapter and the cable (see [chapter 10](#10-troubleshooting)).

## 9. Using a browser

While the app is running, you can open the same screen in a browser on the **same computer**: `http://127.0.0.1:8573/`. The content scales with the size of the browser window. App and browser can be used at the same time.

The page cannot be reached from other computers or phones.

**Ending the app:** Closing its window ends the app. On Linux and Windows the app uses Edge, Chrome, Chromium or Brave for its window. If none of them is found, it opens in your default browser instead. In that case use **Settings > Quit**.

## 10. Troubleshooting

### The COM port is not in the list

- Unplug the adapter and plug it in again. The new entry is your adapter.
- Install the driver of the adapter if your system does not know it.
- Linux: your user needs access to serial ports, see [Installing the app](#3-installing-the-app).

### The controller does not respond

1. Is the controller switched on?
2. Close every other program that uses the port, for example PstRotator or logging software.
3. Is the right **Controller** selected in the settings?
4. Is the cable in the right socket? Old Ultrabeam controller: RS-232 socket, not the firmware upgrade port. SteppIR: Data Out.
5. Test the cable (not for USB on the RCU-06):
   - Unplug it **at the controller** and connect **pin 2 to pin 3** at the free end.
   - Press **Connect**. After about 15 seconds the app gives up and enables **Test cable** in the data log.
   - Press **Test cable**.
   - If nothing comes back, the adapter, the cable or the selected port is the problem.
   - Remove the connection between the pins afterwards.
6. If the cable is fine: with Ultrabeam over RS-232, adapter and cable must carry DTR on pin 4. With SteppIR, pins 2 and 3 must be crossed.

### The SteppIR controller does not accept a frequency

Check that AUTOTRACK is on, that the antenna covers the frequency, and that no radio on the Data In socket sets another one.

### Only the frequency works

This applies to the old Ultrabeam controller. If the controller does not answer, the app falls back to sending frequencies like a Kenwood/K3 radio. There is no feedback, and direction and retract are not available. For this mode the controller must be set to *Kenwood K3, 19200 baud, 8 data bits, no parity, 2 stop bits* under **MENU > Other > RTX comm set-up**. Press **Reconnect** to try the full protocol again.

### The antenna does not follow

Read the status next to **Follow the radio** and compare it with the table in [chapter 6](#6-following-the-radio).

### Reporting a problem

Open an [issue on GitHub](https://github.com/AlpineRadioWaves/UltraBeam-RCU-01-Controller/issues) with your operating system, the controller, the firmware version of the controller, and the text from **Data log > Copy log**.

## 11. Technical data

| | |
|---|---|
| Ultrabeam | 19200 baud, 8 data bits, no parity, 2 stop bits, DTR and RTS on. Other variants are tried automatically. |
| SteppIR | 1200 to 19200 baud, 8 data bits, no parity, 1 stop bit, DTR and RTS off |
| Tuning range | From 13.9 MHz (20 to 6 m), 6.9 MHz (40 to 6 m) or 3.4 MHz (80 to 6 m), up to 54.0 MHz. The RCU-06 also reports its own limits. |
| Web page | `127.0.0.1:8573`, this computer only |
| Settings file | `.ultrabeam.json` in your user folder |

**Tested:** Version 1.5 on a Mac with the old controller, firmware 1.32, a 6 to 20 m antenna and an FTDI adapter. Linux and Windows have only been tested with a simulated controller. **The RCU-06 and SteppIR controllers have only been tested with simulators, not with real hardware.** Other firmware versions and antennas for 40 m and below have not been tested either.

This is a private amateur radio project. It is not connected to Ultrabeam, SteppIR or WiMo. License: [GPL-3.0](LICENSE). Use at your own risk.

73, OE4JHW
