# Sorgenkinder: Geräte, die immer wieder rausfliegen

Eine Liste der WLAN-Geräte, die ständig die Verbindung verlieren, mit Grund und Rat. Nur Auswertung: kein neuer
Router-Aufruf, nichts wird auf einem Router geändert.

## Wo es steht

| Ansicht | Ort | Inhalt |
|---|---|---|
| Einfach | Zeile „Sorgenkinder“ | je Gerät: wie oft, Grund oder Vermutung, was man tun kann. Darunter Geräte mit dauernd schwachem Empfang ohne Abbrüche |
| Experte | Diagnose → „Stabilität“, oben | dazu Router, Band, dBm, Anteil schwach, Anmelde- und DHCP-Fehler, Ausfälle der Router; Antippen öffnet den Verlauf des Geräts |

Beide lesen `GET /api/openwrt_topology/intelligence/clients/trouble` (Rechte wie die übrige
[Client-Stabilität](client-stability.md)). Ist die Client-Stabilität ausgeschaltet, erscheint nichts.

Abgrenzung: „[Geräte am besten Router](router-choice.md)“ zeigt, was **jetzt** ungünstig verbunden ist. „Sorgenkinder“ schaut
auf eine Woche.

## Was als Abbruch zählt

Ein Gerät war ungewollt kurz weg:

- Es meldet sich binnen 30 Sekunden an derselben Stelle neu an (`wifi.reconnect` aus dem Router-Log), oder
- seine Verbindung endet mit einem Fehler oder ohne genannten Grund, und es ist binnen zehn Minuten wieder da.

**Nicht** gezählt werden:

| Fall | Woran erkannt |
|---|---|
| Wechsel zwischen Routern oder Bändern | kein Ende der Verbindung, anderer Router oder andere Schnittstelle |
| Schlafen | Grund „inactivity“ im Log |
| Ausschalten, WLAN am Gerät aus | Grund „leave“ |
| Vom Router weggeschickt (usteer) | Grund „local_request“ |
| Aus dem Haus gehen | länger als zehn Minuten weg |
| Neustart, Kanalwechsel, Ausfall eines Routers | offener Vorfall an diesem Router |
| Messlücke, Neustart von Home Assistant | Zeitpunkt unbekannt |

Geräte, die als schlafend markiert oder erkannt sind, erscheinen nie; ebenso Geräte, die höchstens 13 % der Zeit
verbunden sind und keinen Fehler zeigen. Die Karte nennt ihre Zahl.

## Wer auf die Liste kommt

- mindestens 10 Abbrüche in 7 Tagen, an mindestens 3 Tagen, der letzte in den letzten 48 Stunden, **oder**
- mindestens 5 gescheiterte Anmeldungen, Abweisungen oder fehlende Adressen (DHCP), an mindestens 3 Tagen, zuletzt heute oder
  gestern.

Das Gerät muss in dieser Woche verbunden gewesen sein. Fremde, die am WLAN scheitern, erscheinen also nicht.
„Schwacher Empfang ohne Abbrüche“: mindestens 24 Stunden verbunden, davon die Hälfte bei −75 dBm oder schlechter.

Alle Grenzen sind Startwerte, nicht kalibriert.

## Grund oder Vermutung

Der oberste zutreffende Punkt wird gezeigt.

| Grund | Beleg | Anzeige |
|---|---|---|
| Keine Adresse | Router-Log (DHCP) | Grund |
| Vom Router abgelehnt | Router-Log | Grund |
| Anmeldung scheitert | Router-Log, Empfang nicht schwach | Grund |
| Besserer Router da | gleiche Regel wie „Geräte am besten Router“ | Vermutung |
| Schwacher Empfang | mindestens 30 % der Zeit −75 dBm oder schlechter | Vermutung |
| Mehrere Geräte am selben Router | mindestens 3 Geräte der Liste | Vermutung |
| Nur an einem Router | dort dreimal so viele Abbrüche je Tag wie an einem anderen, je 24 Stunden gemessen | Vermutung |
| Feste Uhrzeit | die Hälfte der Abbrüche in derselben Stunde, an mindestens 3 Tagen | Vermutung |
| Unbekannt | nichts davon | Grund unbekannt |

„Grund“ heißt: Das Log des Routers sagt es selbst. Dass schwacher Empfang gemessen ist, beweist noch nicht, dass er
die Abbrüche auslöst, deshalb steht dort „Vermutung“.

## Grenzen

- **Zählt ab der Installation.** Abbrüche werden erst seit dieser Version so gezählt; alte Daten unterscheiden Schlafen und
  Weggehen nicht sicher. In den ersten drei Tagen steht „Ich sammle noch“, solange kein Gerät auffällt.
- **Ohne lesbares Router-Log** fehlen die kurzen Neuanmeldungen und alle belegten Gründe.
- Ein Gerät am Rand der Reichweite, das der Router wegen „inactivity“ abmeldet, sieht aus wie ein schlafendes. Es steht dann
  höchstens unter „schwacher Empfang“.
- Wer öfter für weniger als zehn Minuten aus dem Haus geht, kann mitgezählt werden.
- Kabelgeräte fehlen, dort gibt es keine Verbindungsdaten.
- Ein Handy mit wechselnder MAC-Adresse ist jedes Mal ein neues Gerät.

## Code

`trouble_devices.py` (Regeln, reine Logik), `client_history.py` (`drops`, zählt und speichert je Stunde und Router im
vorhandenen Speicher; eine ältere Version ignoriert das Feld), `client_views.trouble_view` (Route),
`frontend/topology/src/trouble/`. Beispieldaten beim Entwickeln: `/?nonadmin&troublemock` (auch `=ok`, `=learning`, `=empty`).
Tests: `tests/test_trouble_devices.py` (mit fünf simulierten Tagen an zwei Routern), `trouble.test.mjs`. 150 Geräte: rund 65 ms.
