# Plan: gemeinsames Protokoll im Panel

**Stand:** 2026-12-30 · **Phase:** gebaut, alle fünf Schritte. Der Nutzer hat am 2026-12-30 zugestimmt. Wie es jetzt
arbeitet, steht in [docs/log.md](../log.md); Abweichungen vom Plan am Ende.

## Ziel

Ein Ort im Panel, der zeigt, was im Netz und in der Integration passiert ist: mit Suche und Filter, mit den Meldungen
der Router, die heute nach einem Neustart weg sind, und lesbar für eine KI über den [LLM-Konnektor](../llm-connector.md).

**Nicht Ziel:** ein Log-Server für andere Geräte (Proxmox, Reverse Proxy, Container), eine Kopie außerhalb von Home
Assistant, neue Erkennungen oder Alarme (das macht das [Security Center](../security-center.md)), Schreiben auf Router.

## Ausgangslage (am Code gelesen)

- Die [Time Machine](../time-machine.md) (Tab „Zeitreise“) legt schon Audit-Log, Konfigurationsversionen, Ereignisse und
  Vorfälle der Network Intelligence, die Zeitleiste des Security Center und den eigenen Verlauf auf eine Zeitachse, mit
  Rechten, Maskierung und Blättern. Es fehlen: Textsuche, [Änderungen](../changes.md),
  [Internet-Protokoll](../internet-log.md) und Router-Meldungen.
- `coordinator._ingest_log` liest das Log jedes Routers bei jeder Abfrage. `LogCursor.ingest` reicht nur Zeilen mit vier
  Merkmalen weiter (`_RAW_MARKS`), alles andere verfällt. Rohzeilen speichert heute niemand.
- Der Syslog-Empfänger (`security_syslog`, UDP 5514) öffnet seinen Port nur, wenn das Security Center auf `syslog` steht.
- `core_masking.scrub_text` entfernt MAC-Adressen, Tokens, Passwörter und Schlüssel, lässt aber Hostnamen und den
  Benutzernamen einer fehlgeschlagenen Anmeldung stehen. Dort steht oft ein versehentlich getipptes Passwort.

**Menge,** gemessen am 2026-12-30 an einer echten Anlage mit acht Routern über 42 Minuten (Attribute des Sensors
„Router-Log“, nur gelesen): Gateway 3857 neue und 696 verlorene Zeilen, die übrigen sieben zusammen 284 neue und keine
verlorene. Hochgerechnet rund 165 000 Zeilen und bei 165 Byte je Zeile 27 MB am Tag. Alles zu speichern scheidet aus.

## Entscheidungen

1. **Kein zweites Sammelmodul.** Das Protokoll baut auf der Time Machine auf: neue Quellen `changes`, `internet_log`,
   `router_log`, `integration_log` in `tm_sources.py`, dazu Parameter `q` (Text) in `tm_query.py`. Der Tab „Zeitreise“ heißt
   danach „Protokoll“, die Client-Sitzungen bleiben darin. Das Fenster je Anfrage bleibt bei 14 Tagen, geblättert wird
   darüber hinaus.
2. **Eigener Speicher nur für das, was sonst verloren geht:** Router-Meldungen und Warnungen/Fehler der Integration.
3. **Tagesdateien statt Store oder SQLite.** Der HA-Store schreibt bei jeder Änderung die ganze Datei. Eine offene
   SQLite-Datei kann im HA-Backup halb geschrieben landen. Je Router, Tag und Aufbewahrungsklasse eine Datei mit einer
   JSON-Zeile je Eintrag, abgeschlossene Tage gepackt, Rechte 0600. Aufbewahrung heißt Datei löschen; eine kaputte letzte
   Zeile wird übersprungen. Geschrieben wird gebündelt alle 5 Minuten und beim Stopp, gelesen und geschrieben immer im
   Executor.
4. **Ein Schalter für alle Router, ab Werk aus,** auf der Seite selbst. Nur Administratoren.

## Weg einer Zeile

```
Abfrage (log read) ─┐
                    ├─ Zeiger je Router ─ einordnen ─ bereinigen ─ zusammenfassen ─ Tagesdatei
UDP 5514 (Schritt 5)┘   (id + Zeit, gespeichert)
```

- **Eigener Zeiger,** der einen Neustart von Home Assistant überdauert: Was noch im Puffer des Routers steht, wird
  nachgeholt. Der Zeiger der Ereignisse (`LogCursor`) bleibt unverändert, sonst gäbe es alte Ereignisse doppelt.
- **Einordnen:** bekannte Zeilen (`log_parser`, `security_logfmt`) werden zu einem Code mit Feldern, ohne Wortlaut.
  Unbekannte Zeilen bleiben bereinigter Text, höchstens 300 Zeichen.
- **Zusammenfassen:** gleiches Programm und gleiches Muster (Zahlen und Adressen ausgeblendet) innerhalb von 10 Minuten
  wird ein Eintrag mit Anzahl, erster und letzter Zeit. Cron-Zeilen und Ähnliches werden nur gezählt.
- **Lücken** (`missed`) werden ein eigener Eintrag „n Zeilen verloren“. Nie so tun, als sei nichts passiert.

## Datenschutz

| Inhalt | Regel |
| :--- | :--- |
| Passwörter, Schlüssel, Tokens | `scrub_text` vor dem Speichern, dazu ein Test mit einer Zeile je bekanntem Programm |
| Benutzername bei fehlgeschlagener Anmeldung | nur `root` bleibt stehen, sonst „anderer Name“; auch im Wortlaut |
| `ddns-scripts` | nie Text, nur Code (Fehlertext enthält Tokens) |
| DNS-Abfragen | nie speichern, auch nicht zusammengefasst |
| Geräte | Pseudonym mit eigenem Modulschlüssel; Name erst in der Antwort, wie in `tm_clients.py`. In unbekannten Zeilen werden MAC-Adressen geschwärzt, bekannte Hostnamen und interne Adressen ersetzt |
| Kommen und Gehen (verbunden, getrennt, DHCP-Lease) | eigener Schalter, ab Werk aus; sonst nur Tageszahlen je Router |
| Fremde Internet-Adressen | für Administratoren im Klartext, für die KI nur als Kennung |

Einzelnes Gerät vergessen, alles löschen, entfernter Router: betroffene Dateien werden neu geschrieben oder gelöscht. Einen
unbekannten Hostnamen in einer unbekannten Zeile erkennt keine Regel sicher; das steht dann in der Doku.

## Aufbewahrung und Platz

| Klasse | Tage |
| :--- | ---: |
| Warnungen und Fehler | 90 |
| übrige Router-Meldungen | 30 |
| WLAN-Probleme eines Geräts | 14 |
| Kommen und Gehen, nur wenn eingeschaltet | 7 |

Höchstens 50 MB gesamt, mit einem Anteil je Router. Darüber fällt das Älteste der übrigen Meldungen zuerst, Warnungen
zuletzt. Ziel: höchstens 20 000 Einträge am Tag. Das ist eine Schätzung, Schritt 1 prüft sie.

## Panel

- **„Einfach“, Zeile „Was ist passiert?“:** Sätze in Alltagssprache nach Tagen, Suchfeld, „Nur Probleme“. Keine
  Router-Zeilen im Wortlaut, keine Codes. Eintrag in `simple/tasks.ts` und `simple/expertTargets.ts`.
- **„Experte“, Tab „Protokoll“:** Suche, Filter (Router, Quelle, Schwere, Zeitraum), Anzahl je Gruppe, Wortlaut zum Aufklappen,
  Datei speichern (entsteht im Browser). Bausteine aus `brand/`, `FilterFold`, `ListTools`.
- „Änderungen“ (mit „Rückgängig“) und „Internet-Protokoll“ (mit Datei für den Anbieter) bleiben und werden verlinkt.

## LLM-Konnektor

Eigener Schalter, ab Werk aus. Zwei Werkzeuge, nur lesend, im vorhandenen Rahmen (6 KB, `gaps`, `truncated`, Ratenlimit,
Audit ohne Suchbegriffe):

- `log_summary`: Anzahl je Router, Quelle und Schwere, häufigste Wiederholungen, Lücken.
- `log_search`: Zeitraum, Router, Quelle, Mindestschwere, Wort, Fortsetzung über einen Zeiger.

**Text im Log stammt auch von Fremden** (Hostname, Anmeldename). An `/api/mcp/openwrt_router_control` liefern beide deshalb nur
Codes und Felder, nie Wortlaut. Bereinigten Wortlaut gibt es nur an der lesenden Adresse, unter `untrusted`. Kommen und Gehen
geht nie hinaus.

## Schritte

Je ein Pull-Request mit Doku, CHANGELOG und TODO.

1. **Zählen:** Zeilen und Bytes je Programm in der Diagnose, ohne Text. Danach stehen Liste der belanglosen Zeilen und Grenzen fest.
2. **Speichern:** `router_log_model.py` (einordnen, bereinigen, zusammenfassen; reine Logik), `router_log_store.py`,
   `router_log_engine.py` (Zeiger, Schalter, Aufräumen). `log_parser` reicht dafür zusätzlich alle Zeilen weiter.
3. **Anzeigen:** Quellen und Suche in der Time Machine, Tab und Zeile in „Einfach“, Deutsch und Englisch.
4. **LLM-Konnektor.**
5. **UDP 5514 als Lückenfüller:** Empfänger auch ohne Security Center. Was dort ankommt, liegt 10 Minuten im Speicher und füllt nur
   erkannte Lücken und die Zeit vor einem Absturz, markiert als „empfangen“, weil Absender im LAN fälschbar sind. Für das
   Security Center zählt es weiter nur, wenn dort `syslog` gewählt ist.

## Prüfung

- Gleiche Aufrufliste am Router mit und ohne Protokoll, unique_ids unverändert.
- Je bekanntem Programm eine Beispielzeile mit Geheimnis: In Datei, Antwort, Export und KI-Antwort kommt es nicht vor.
- Neustart von Home Assistant und Router, Uhr falsch, Datei kaputt, Platte voll, Router entfernt.
- 90 Tage Beispieldaten: Suche unter 2 Sekunden, Ereignisschleife nie blockiert.
- Test-Home-Assistant mit simulierten Routern, danach ansehend an der echten Anlage.

## Grenzen

- Ohne Schritt 5 fehlt nach einem Absturz des Routers die letzte Minute, und ein sehr gesprächiger Router verliert Zeilen.
- Wer Home Assistant übernimmt, kann das Protokoll löschen. Dagegen hilft nur eine Kopie außerhalb (Log-Server).
- Das Protokoll liegt im Backup von Home Assistant.

## Entscheidung des Nutzers (2026-12-30)

- Bauen wie beschrieben: ja.
- Kommen und Gehen aufzeichnen: nein, der Schalter bleibt aus.

## Abweichungen beim Bauen

- **Ein Pull-Request statt fünf**, weil die Schritte aufeinander aufbauen und vorher nichts davon zu sehen wäre.
- **Eigene Route** `…/log` statt `q` an der Route der Zeitreise. Beide nutzen `tm_query`; die Zeitreise antwortet unverändert, und das
  Protokoll geht auch, wenn die Time Machine aus ist.
- **Der Tab heißt „Protokoll“ und hat zwei Bereiche**, „Meldungen“ und „Zeitreise“, statt einer umgebauten Zeitreise.
- **Suche über Sätze:** Das Panel schickt je Wort die passenden Codes mit (`match`), weil nur es die Sätze kennt.
- **Geschrieben wird alle 10 Minuten** statt alle 5, früher ab 3000 offenen Einträgen.
- **Höchstens 10 000 gewöhnliche Einträge je Router und Tag** statt eines Anteils je Router am Platz.
