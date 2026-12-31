# loetfon

Lötset für ein kleines Telefon im Eventphone-Netz, gedacht für den
Junghacker:innentag auf dem Chaos Communication Congress. Kinder ab 6 Jahren
löten die bedrahteten Teile, danach telefoniert es über WLAN und SIP.

*A solder-it-yourself SIP phone kit for kids: ESP32-S3, 62 x 135 mm board with
the SMD parts preassembled, 49 to 77 through-hole joints.*

![Platine von vorn](pcb/phone.png)

**Stand:** Die Testfirmware telefoniert auf anderer Hardware. Die Platine ist
entworfen und geprüft (ERC, DRC), aber noch nie gebaut worden.

- `sip-test.yaml`: SIP-Testfirmware für die Controller-Platine aus
  [rgb-badge](https://github.com/caesarakalaeii/rgb-badge)
- `sip-sim.yaml`, `sim/`: dieselbe Firmware in QEMU mit eigenem SIP-Server, mit Tests
- `components/voip_stack/`: SIP-Stack v2026.12.2 (MIT), G.722 durch G.711 A-law ersetzt
- `pcb/`: Platine für das Set, in `pcb/mx/` der Prototyp fürs Team

## SIP-Test

Braucht eine lose Controller-Platine, USB-C an einem Rechner und Docker. Ein
Lautsprecher ist nicht nötig.

1. SIP-Nebenstelle in [GURU3](https://guru3.eventphone.de/) anlegen, für den
   40C3 oder EPVPN.
2. `cp .env.example .env` und ausfüllen. `DIAL_TARGET` ist ein Telefon in eurer
   Nähe.
3. Platine anstecken, bauen, flashen und Log ansehen:

   ```sh
   ./esphome run sip-test.yaml --device /dev/ttyACM0
   ```

   Nur Log: `./esphome logs sip-test.yaml --device /dev/ttyACM0`. Startet das
   Flashen nicht: Taste 1 beim Einstecken halten.

4. Lief vorher die Badge-Firmware, danach einmal USB ziehen und wieder
   anstecken. Sie lässt einen USB-Interrupt eingeschaltet, der jeden Reset
   überlebt und diese Firmware beim Start abstürzen lässt (`Interrupt wdt
   timeout`).

| Taste | Funktion |
|---|---|
| 1 | ruft `DIAL_TARGET` an |
| 2 | nimmt an, legt auf, oder ruft im Ruhezustand die Testansage `0310` an |
| 3 | schreibt die Zähler ins Log |

Das Mikrofon ist nur im Gespräch an. Anrufe werden nie automatisch angenommen.

### Was im Log zählt

- `SIP registration: registered (200)`: Anmeldung klappt. `failed (401)` oder
  `(403)`: Zugangsdaten oder falscher Server.
- `rtp: tx_packets rx_packets`: je Richtung etwa 50 pro Sekunde.
- `rx_jitter: missing late drops`: verlorene und verspätete Pakete vom Server.
  `missing / rx_packets` unter 1 % ist gut, ab etwa 5 % hört man es deutlich.
- `Wi-Fi -xx dBm`: alle 10 s im Gespräch. Unter etwa -75 dBm wird es knapp.

Die Zähler gelten nur für die Richtung zum ESP. Wie das Mikrofon ankommt, hört
man nur am anderen Telefon.

### Zurück zur Badge-Firmware

In `rgb-badge/firmware/bringup`: `pio run -e badge -t upload`. Gespeicherte
Einstellungen des Badges können dabei verloren gehen.

### Ergebnis vom 40C3 (30.12.2026)

Über `40C3-legacy` (2,4 GHz, -69 bis -80 dBm) klappten Anrufe in beide
Richtungen, der Ton war gut verständlich. In 24 s und 34 s Gespräch fehlte je
ein Paket. Offen: lange Gespräche, Wechsel zwischen Access Points, viele Geräte.

Eventphone reicht Codecs durch: Mit G.722 lehnte es den Anruf bei einem Telefon
ohne G.722 ab (`488`). `40C3-open` geht nicht, ESPHome kann kein OWE.

## Simulation

Die Firmware aus `sip-test.yaml` läuft auch ohne Platine: in Espressifs QEMU für
den ESP32-S3, zusammen mit einem Asterisk als SIP-Server. Braucht nur Docker.

```sh
sim/run test            # baut die Firmware, dann alle Tests, etwa 7 Minuten
sim/run test -k busy    # nur manche, Argumente wie bei pytest
sim/run phone           # Telefon starten und bedienen, "help" zeigt die Befehle
```

Logs und Ton landen in `sim/out/`. `speaker*.pcm` ist, was aus dem Lautsprecher
käme (16 Bit, mono, 16 kHz).

SIP-Stack, FreeRTOS, lwIP und Automationen sind die echten, übersetzt für den
ESP32-S3. Ersetzt ist nur, was QEMU nicht kann:

| Auf der Platine | In der Simulation |
|---|---|
| WLAN | Netzwerkkarte von QEMU. Paketverlust, Verzögerung und Ausfälle macht `tc`. |
| I2S-Mikrofon, I2S-Lautsprecher | `sim/components/i2s_audio`: hört 440 Hz, spielt in eine Datei |
| Pins der Tasten | `sim/components/sim_board`: gesetzt über die serielle Konsole |

Die Tests (`sim/tests/`) prüfen Anrufe in beide Richtungen mit Ton, abgelehnte
und unbeantwortete Anrufe, kaputte SIP-Pakete, wildes Tastendrücken, Speicher
über 20 Anrufe, Paketverlust, Netz- und Serverausfall und leere Batterien.
Nach jedem Test darf das Telefon nicht abgestürzt sein.

Nicht prüfbar: WLAN und Roaming, I2S, Stromverbrauch und feine Tonaussetzer. Der
simulierte Prozessor ist knapp schnell genug, auf einem beschäftigten Rechner
gehen einzelne Pakete verloren.

Bekannte Fehler der Firmware, in den Tests als `xfail` markiert:

- Nach dem Einschalten meldet sich das Telefon erst etwa 30 s später an. Die
  DNS-Abfrage läuft los, bevor das Netz da ist, und zählt als Fehlversuch.
- Vergisst der Server die Anmeldung, zum Beispiel bei einem Neustart, ist das
  Telefon bis zu 48 Minuten nicht erreichbar.

## Platine

62 x 135 mm, 2 Lagen, ESP32-S3, 3x AA oder USB-C. SMD kommt bestückt, die Kinder
löten nur bedrahtete Teile auf der leeren Rückseite:

| Stufe | Teile | Lötstellen |
|---|---|---|
| 1 | Batterie, Schalter, Lautsprecher, 2 LEDs, 2 Widerstände, Elko, Anruf, Ende | 25 |
| 2 | 12 Zifferntasten | 48, es reichen 24 |
| 3 | OLED-Display | 4 |

Nach Stufe 1 ist es ein Telefon, das Anrufe annimmt und eine feste Nummer wählt.

- `pcb/design.py`: Netzliste, Quelle für alles andere
- `pcb/board.py`: Platzierung, Beschriftung, Routing
- `pcb/build.sh`: baut Schaltplan, Platine und `pcb/fab/` neu und prüft ERC und
  DRC. `--keep-board` behält das Routing. Braucht nur Nix mit Flakes.
  `pcb/build.sh mx` macht dasselbe für den Prototyp mit MX-Tasten.
- `pcb/fab/`: Gerber, BOM und CPL für JLCPCB, `kit-parts.csv` für die Tüte

### Prototyp mit MX-Tasten

![Prototyp von vorn](pcb/mx/phone-mx.png)

Für das Team gibt es in `pcb/mx/` eine längere Platine (62 x 181 mm) mit
Stecksockeln für mechanische Tastaturschalter. Schaltung, Pinbelegung und
bestückte Teile sind dieselben wie beim Set, die Firmware passt also auf beide.

- Je Platine 14 Sockel (Kailh CPG151101S11 oder baugleich), 14 MX-Schalter und
  14 Tastenkappen in 1u.
- Die Sockel haben je zwei SMD-Pads auf der Rückseite und werden von Hand
  gelötet. JLCPCB bestückt nur die Vorderseite.
- Die gedruckten Ziffern verschwinden unter den Schaltern. Die Kappen brauchen
  also eine eigene Beschriftung.
- Der Prototyp testet nicht die Tasten und das Routing der Set-Platine. Vor der
  großen Bestellung auch von der ein paar Stück bauen.

Vor der ersten Bestellung:

- In der JLCPCB-Vorschau die Drehung von U3, J1 und MK1 prüfen. Für sie ist noch
  keine Korrektur in `export_fab.py` hinterlegt.
- Pin-Reihenfolge des Displays: GND, VCC, SCL, SDA. Es gibt Module mit
  vertauschtem GND und VCC.
- Die Firmware ist für die Badge-Platine. Das Set braucht noch Tasten, Display,
  LEDs, das PDM-Mikrofon und PSRAM im Quad-Modus.

## Lizenz

[MIT](LICENSE), mit zwei Ausnahmen für fremde Teile:

- `components/voip_stack/`: MIT, (c) n-IA-hane, aus
  [esphome-voip-stack](https://github.com/n-IA-hane/esphome-voip-stack), hier
  geändert. Lizenztext liegt im Ordner.
- `pcb/phone.pretty/` und `pcb/phone.kicad_sym`: überwiegend aus den
  [KiCad-Bibliotheken](https://www.kicad.org/libraries/license/), CC-BY-SA 4.0
  mit der Ausnahme, dass Platinen, die sie benutzen, frei lizenziert werden dürfen.
