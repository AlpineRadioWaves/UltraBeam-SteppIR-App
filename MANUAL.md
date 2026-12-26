# Ultrabeam Control – User Manual

For Mac, Linux and Windows, version 1.4

This app controls an Ultrabeam antenna with the **old controller** (the one before the RCU-06) over RS-232. It sets frequency and direction, retracts the elements, shows what the controller reports, and can follow your radio.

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

- An Ultrabeam antenna with the old controller
- A computer with macOS, Linux or Windows 10/11 (64 bit)
- A USB to RS-232 adapter with real RS-232 levels. A TTL adapter (3.3 or 5 V) does not work.
- A normal 9-pin serial cable, straight through, male to female

The adapter and the cable must carry **DTR (pin 4)**. This signal switches the controller to its own protocol. No pins need to be bridged.

## 2. Connecting the controller

1. Plug the adapter into the computer.
2. Connect the cable to the RS-232 socket of the controller, the one for the radio or PC. **Do not use the firmware upgrade port.**
3. Switch the controller on.

Only one device can use this socket. If your radio was connected here, let the app follow the radio instead (see [chapter 6](#6-following-the-radio)).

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

1. Open the **Settings** tab and select the **COM port** of your adapter.
2. Select your **Antenna**: 20 to 6 m or 40 to 6 m.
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
| **Retract** | Retracts all elements, after a confirmation |
| **Follow the radio** | The antenna follows your radio (see [chapter 6](#6-following-the-radio)) |

Changes made at the controller itself appear in the app after about a second.

| Band | Frequency | Band | Frequency |
|---|---|---|---|
| 40 m | 7.100 MHz | 15 m | 21.225 MHz |
| 30 m | 10.125 MHz | 12 m | 24.940 MHz |
| 20 m | 14.200 MHz | 10 m | 28.500 MHz |
| 17 m | 18.118 MHz | 6 m | 50.150 MHz |

40 m and 30 m are only shown if you selected the 40 to 6 m antenna.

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
| **COM port** | Port of your adapter. It can only be changed while disconnected. |
| **Connect automatically** | Connects at the start, and when the adapter or the controller is switched on later. After **Disconnect** the app stays disconnected until you press **Connect** or start it again. |
| **Antenna** | 20 to 6 m, or 40 to 6 m. Select what your antenna can really do. |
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
3. Is the cable in the RS-232 socket and not in the firmware upgrade port?
4. Test the cable:
   - Unplug it **at the controller** and connect **pin 2 to pin 3** at the free end.
   - Press **Connect**. After about 15 seconds the app gives up and enables **Test cable** in the data log.
   - Press **Test cable**.
   - If nothing comes back, the adapter, the cable or the selected port is the problem.
   - Remove the connection between the pins afterwards.
5. If the cable is fine, check that adapter and cable carry DTR on pin 4.

### Only the frequency works

If the controller does not answer, the app falls back to sending frequencies like a Kenwood/K3 radio. There is no feedback, and direction and retract are not available. For this mode the controller must be set to *Kenwood K3, 19200 baud, 8 data bits, no parity, 2 stop bits* under **MENU > Other > RTX comm set-up**. Press **Reconnect** to try the full protocol again.

### The antenna does not follow

Read the status next to **Follow the radio** and compare it with the table in [chapter 6](#6-following-the-radio).

### Reporting a problem

Open an [issue on GitHub](https://github.com/AlpineRadioWaves/UltraBeam-RCU-01-Controller/issues) with your operating system, the firmware version of the controller, and the text from **Data log > Copy log**.

## 11. Technical data

| | |
|---|---|
| Serial port | 19200 baud, 8 data bits, no parity, 2 stop bits, DTR and RTS on. Other variants are tried automatically. |
| Tuning range | 13.9 to 54.0 MHz (20 to 6 m) or 6.9 to 54.0 MHz (40 to 6 m) |
| Web page | `127.0.0.1:8573`, this computer only |
| Settings file | `.ultrabeam.json` in your user folder |

**Tested:** Mac with the old controller, firmware 1.32, a 6 to 20 m antenna and an FTDI adapter. The serial part was rewritten for version 1.4 to support all three systems; since then it has only been tested with a simulated controller. Other firmware versions, the RCU-06 and 40 m antennas have not been tested.

This is a private amateur radio project. It is not connected to Ultrabeam or WiMo. License: [GPL-3.0](LICENSE). Use at your own risk.

73, OE4JHW
