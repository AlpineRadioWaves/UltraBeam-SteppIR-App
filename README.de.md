# Ultrabeam-Steuerung für macOS

Steuert eine [Ultrabeam](https://www.ultrabeam.it)-Antenne mit dem **alten Controller** (dem Vorgänger des RCU-06) vom Mac aus, über RS-232.

*[English](README.md)*

<img src="docs/main-de.png" alt="Hauptschirm" width="400"> <img src="docs/settings-de.png" alt="Einstellungen" width="400">

## Funktionen

- Band und Frequenz einstellen, Richtung (normal, 180°, bidirektional), Elemente einfahren
- Rückmeldung vom Controller: Frequenz, Richtung, Elemente fahren
- Dem Funkgerät folgen über einen Hamlib-NET-rigctl-Server, zum Beispiel [Nexus](https://github.com/kd9taw/nexus): sofort oder ab 25, 50 oder 100 kHz
- Antennen von 20 bis 6 m oder 40 bis 6 m
- Verbindet sich auf Wunsch automatisch, auch wenn Adapter oder Controller erst später eingeschaltet werden
- Deutsch, Englisch, Französisch, Spanisch und Portugiesisch
- Eigenes Mac-Fenster und dieselbe Seite im Browser auf demselben Mac: `http://127.0.0.1:8573/`

## Was getestet ist

- Alter Controller mit **Firmware 1.32**, Antenne für 6 bis 20 m und FTDI-Adapter von USB auf RS-232: Frequenz, Richtung, Einfahren und Rückmeldung funktionieren.
- Andere Firmware-Versionen, der RCU-06 und Antennen für 40 m sind **nicht** getestet. Rückmeldungen gern als Issue.

## Das brauchst du

- Einen Mac mit den Command Line Tools von Apple (`xcode-select --install`)
- Einen USB-RS-232-Adapter mit echten RS-232-Pegeln (nicht TTL), der **DTR** führt
- Ein 9-poliges serielles Kabel mit allen Adern zur RS-232-Buchse des Controllers (Funkgerät/PC), nicht zum Firmware-Upgrade-Anschluss

Es müssen keine Pins gebrückt werden. DTR an Pin 4 schaltet den Controller auf sein eigenes Protokoll.

## Installieren

1. Dieses Repository herunterladen (**Code > Download ZIP**) und entpacken.
2. Das Terminal im Ordner öffnen und ausführen:
   ```bash
   bash ultrabeam_app_bauen.sh
   ```
3. **Ultrabeam** aus „Programme“ starten. Unter **Einstellungen** den COM-Port wählen, dann auf dem Hauptschirm **Verbinden** drücken.

Mit dem Anschluss **Demo** lässt sich die App ohne Controller ausprobieren. Zum Aktualisieren die App beenden und das Skript erneut ausführen. Die Einstellungen bleiben erhalten.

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

Dies ist ein privates Amateurfunkprojekt ohne Verbindung zu Ultrabeam oder WiMo. Benutzung auf eigene Gefahr.
