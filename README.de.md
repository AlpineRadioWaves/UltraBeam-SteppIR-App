# Ultrabeam-Steuerung für Mac, Linux und Windows

Steuert eine [Ultrabeam](https://www.ultrabeam.it)-Antenne mit dem **alten Controller** (dem Vorgänger des RCU-06) vom Computer aus, über RS-232.

[Ausführliches Handbuch auf Englisch](MANUAL.md) ([PDF](docs/Ultrabeam-Manual.pdf)) · [English README](README.md)

<img src="docs/main-de.png" alt="Hauptschirm" width="400"> <img src="docs/settings-de.png" alt="Einstellungen" width="400">

## Funktionen

- Band und Frequenz einstellen, Richtung (normal, 180°, bidirektional), Elemente einfahren
- Rückmeldung vom Controller: Frequenz, Richtung, Elemente fahren
- Dem Funkgerät folgen über einen Hamlib-NET-rigctl-Server, zum Beispiel [Nexus](https://github.com/kd9taw/nexus): sofort oder ab 25, 50 oder 100 kHz
- Antennen von 20 bis 6 m oder 40 bis 6 m
- Verbindet sich auf Wunsch automatisch, auch wenn Adapter oder Controller erst später eingeschaltet werden
- Deutsch, Englisch, Französisch, Spanisch und Portugiesisch
- Eigenes Fenster und dieselbe Seite im Browser auf demselben Computer: `http://127.0.0.1:8573/`

## Herunterladen

- **Windows 10/11 (64 Bit):** [Ultrabeam-windows.zip](downloads/Ultrabeam-windows.zip): vollständig entpacken, `Ultrabeam.cmd` doppelklicken
- **Linux:** [Ultrabeam-linux.tar.gz](downloads/Ultrabeam-linux.tar.gz): entpacken, `sh install.sh` ausführen
- **Mac:** mit einem Befehl [selbst bauen](#bauen-und-installieren)

## Was getestet ist

- **Mac**, alter Controller mit **Firmware 1.32**, Antenne für 6 bis 20 m und FTDI-Adapter von USB auf RS-232: Frequenz, Richtung, Einfahren und Rückmeldung funktionieren. Der serielle Teil wurde danach für alle drei Systeme neu geschrieben (Version 1.4); diese Fassung ist nur mit simuliertem Controller getestet.
- **Linux und Windows:** nur mit simuliertem Controller getestet, noch nicht mit einem echten.
- Andere Firmware-Versionen, der RCU-06 und Antennen für 40 m sind **nicht** getestet. Rückmeldungen gern als Issue.

## Das brauchst du

- Einen Computer mit macOS, Linux oder Windows 10/11 (64 Bit)
- Einen USB-RS-232-Adapter mit echten RS-232-Pegeln (nicht TTL), der **DTR** führt
- Ein 9-poliges serielles Kabel mit allen Adern zur RS-232-Buchse des Controllers (Funkgerät/PC), nicht zum Firmware-Upgrade-Anschluss

Es müssen keine Pins gebrückt werden. DTR an Pin 4 schaltet den Controller auf sein eigenes Protokoll.

## Bauen und installieren

Dieses Repository herunterladen (**Code > Download ZIP**), entpacken, im Ordner ein Terminal öffnen und das Skript auf einem Mac oder Linux-Computer ausführen:

```bash
bash build_app.sh
```

Es fragt nach dem System. Du kannst es auch direkt angeben:

| Befehl | Ergebnis | Baubar auf |
|---|---|---|
| `bash build_app.sh mac` | **Ultrabeam** in „Programme“ | nur Mac |
| `bash build_app.sh linux` | `dist/Ultrabeam-linux.tar.gz` | Mac, Linux |
| `bash build_app.sh windows` | `dist/Ultrabeam-windows.zip` | Mac, Linux |

- **Mac:** Braucht die Command Line Tools von Apple. Fehlen sie, einmal `xcode-select --install` ausführen.
- **Linux:** Datei auf dem Linux-Computer entpacken und `sh install.sh` ausführen. Nötig ist Python ab 3.8. Das Skript sagt dir, falls dein Benutzer noch nicht auf serielle Anschlüsse zugreifen darf. Mit Chrome, Chromium, Edge oder Brave bekommt die App ein eigenes Fenster, sonst öffnet sie sich im Standardbrowser.
- **Windows:** ZIP-Datei vollständig entpacken und `Ultrabeam.cmd` doppelklicken. Python ist enthalten, es muss nichts installiert werden. Beim ersten Start kann Windows warnen, weil die App nicht signiert ist.

Danach unter **Einstellungen** den COM-Port wählen und auf dem Hauptschirm **Verbinden** drücken. Mit dem Anschluss **Demo** lässt sich die App ohne Controller ausprobieren.

Schließen des Fensters beendet die App. Hat sie sich stattdessen im Standardbrowser geöffnet, nimm **Einstellungen > Beenden**.

## Dem Funkgerät folgen

Die App liest nur Frequenz und Sendestatus und verstellt am Funkgerät nichts. Voreingestellt ist die Adresse `127.0.0.1:4532`.

- Die Antenne fährt, sobald die Frequenz kurz steht, und nie während du sendest.
- Nach dem Verbinden wartet sie auf den ersten Frequenzwechsel. **Dem Funkgerät folgen** aus- und einschalten gleicht sofort an.
- **Einfahren** schaltet das Folgen aus.

## Bitte beachten

⚠️ **Nicht senden, solange die Elemente fahren.** Die App zeigt das an, sperrt aber den Sender nicht.

## Wenn keine Verbindung zustande kommt

- Andere Programme beenden, die den Anschluss benutzen, zum Beispiel PstRotator.
- Kabel am Controller abziehen, am freien Ende Pin 2 mit Pin 3 verbinden und unter **Datenverkehr** auf **Kabel testen** drücken.
- Ein Issue mit dem Text aus **Datenverkehr > Protokoll kopieren** eröffnen.

## Lizenz

[GPL-3.0](LICENSE). 73, OE4JHW

Das Windows-Paket enthält Python aus [python-build-standalone](https://github.com/astral-sh/python-build-standalone) unter eigener Lizenz (`python/LICENSE.txt`).

Dies ist ein privates Amateurfunkprojekt ohne Verbindung zu Ultrabeam oder WiMo. Benutzung auf eigene Gefahr.
