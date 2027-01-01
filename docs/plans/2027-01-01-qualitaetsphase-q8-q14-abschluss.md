# Qualitätsphase S0 und Q8 bis Q14 · Abschlussbericht

Stand: 2027-01-01, 02:05 Uhr MEZ. Dieser Bericht löst keine Veröffentlichung aus.

Plan und Arbeitsstand: [qualitaet-q8-q14/Abarbeitungsplan.md](qualitaet-q8-q14/Abarbeitungsplan.md),
[qualitaet-q8-q14/Fortschritt.md](qualitaet-q8-q14/Fortschritt.md). Praxisplan:
[2027-01-01-praxisabnahme.md](2027-01-01-praxisabnahme.md). Der Bericht der ersten Phase (Q1 bis Q7) bleibt als
Geschichte stehen: [2026-12-31-qualitaetsphase-abschluss.md](2026-12-31-qualitaetsphase-abschluss.md).

## 1. Geprüfter Stand

| Angabe | Wert |
|---|---|
| Basis | `main`, Commit `04c6004d8838d3d234606238b6570e5e3e787521`, Version 1.86.2 |
| Änderungen | nur lokal im Arbeitsbaum: 90 geänderte und 25 neue Dateien (ohne den Planordner). Nichts committet, nichts gepusht, keine neue Versionsnummer |
| Umgebung | Cloud-Container. Python 3.14.6 mit Home Assistant 2026.12.4; Python 3.13.18 mit Home Assistant 2026.2.3; getrennt Python 3.14 mit Home Assistant 2027.1.0b0; Node v22.24.0; OpenWrt 25.12.7 in QEMU |
| Daten | nur erfundene Daten und simulierte Router. Keine echte Anlage, kein echtes Home Assistant, keine Zugangsdaten |
| Unverändert | alle Freigabeschalter: DHCP bleibt bei `{"host"}`, Internet-Pause, Router ersetzen und beide Riegel der Selbstheilung bleiben gesperrt. Keine neue Funktion |

Die Arbeit lief in sechs Threads: der Hauptthread (S0, Q8, Zusammenführen, Q14) und je einer für Q9 bis Q13. Jeder
Thread hat seinen Patch, seinen Bericht und seine Protokolle abgelegt; der Hauptthread hat jeden Patch eingespielt und
am gemeinsamen Stand nachgeprüft.

## 2. Was untersucht wurde

- **S0:** Inventar, Umgebung, die zehn Zusatzfälle des Prüfpakets und das Prüfskript für das Panel am unveränderten
  Stand. Ergebnis: 8 von 8 Fällen in `test_stabilitaet.py` rot, `test_zwanzig.py` 2 grün, `panel-diagnose.cjs` Exit 1
  mit zwei Funden. Alle Abweichungen waren fachlich, keine kam aus der Testumgebung.
- **Q8:** Öffnen auf Zeit (VPN, DynDNS, Portfreigaben), Kopien gelöschter Portfreigaben, Liste der VPN-Geräte, jeweils
  bei einer Platte, die nicht schreibt.
- **Q9:** Protokoll: Widerruf, Löschen eines Geräts, Tagesgrenze, doppeltes Einlesen, Datenschutzregeln.
- **Q10:** WLAN-Passwort mit Rückweg, dazu Doppeltipp, verlorene Antwort, veraltete Eingabe und Neuladen bei
  Portfreigaben, VPN-Geräten, festen Adressen und Router-Updates.
- **Q11:** Panel: Geräteliste, Aufträge ohne Antwort, sieben Lesewege ohne Zeitgrenze, jeder Knopf der Ansicht
  „Experte“, die gebauten Dateien.
- **Q12:** Was nach dem Entladen eines einzelnen Routers und nach 20 Runden Laden und Entladen übrig bleibt, in fünf
  Modulen.
- **Q13:** Welche Prüfungen ein Release abwartet, welche Versionen von Home Assistant wirklich geprüft werden.
- **Q14:** alle Prüfungen am zusammengeführten Stand, Praxisplan, alte Punkte F1 bis F10.

## 3. Befunde

Schema je Befund: Auswirkung · Ursache · Änderung · Test vorher und nachher · verbleibende Grenze.

### Q8 · Befristete Zugänge

**B1 · Ein Zugang auf Zeit konnte ohne gespeichertes Ende offen sein.**

- Auswirkung: Schrieb die Platte nicht, öffnete „für eine Zeit öffnen“ den Zugang am Router trotzdem. Nach einem
  Neustart von Home Assistant gab es kein Ende mehr, der Zugang blieb offen.
- Ursache: `store_guard.async_save_surely` bemerkte nur eine Ausnahme. Bis Home Assistant 2026.12 schreibt
  `Store.async_save` einen Schreibfehler nur ins Log. Während Home Assistant stoppt, merkt es den Schreibvorgang nur vor.
- Änderung: `store_guard.py` liest die Datei nach dem Schreiben zurück und vergleicht sie. Kein Beweis heißt „nicht
  gespeichert“, dann geht kein Befehl an den Router. Ein abgelehnter Stand wird weder nach einer Minute noch beim Beenden
  nachgeschrieben (Parameter `in_force`). `remote_timer.py` zeigt ein Ende erst, wenn es in der Datei steht.
- Test: Zusatzfall `test_time_limit_survives_write_error_and_reload` vorher rot, nachher grün, auch mit 2027.1.0b0.
  Neu `tests/test_timed_access_proven_q8.py`, 55 Fälle mit echtem Speicher von Home Assistant und sechs Arten des
  Scheiterns.
- Grenze: Ist Home Assistant aus, wenn das Ende fällig wird, schließt es erst nach dem Start. Eine wirklich volle
  Platte ist nur am Schreiber nachgestellt.

**B2 · Von Hand schalten während des Speicherns ließ den Zugang ohne Ende offen** (neu gefunden, stand nicht im
Diagnosebericht).

- Auswirkung: Wer ausschaltete, während das Ende gespeichert wurde, bekam am Router erst „aus“, dann „an“, und das Ende
  wurde gelöscht.
- Ursache: Aufträge für denselben Schalter konnten sich überholen.
- Änderung: eine Sperre je Schalter (`RemoteTimers.order`), genutzt von „für eine Zeit öffnen“, Schalten von Hand und
  dem fälligen Ende. Ein altes Ende schließt nur, wenn sein Termin noch gilt.
- Test: Fälle „zwei Aufträge“, „altes Ende wird fällig“, „von Hand während des Speicherns“ in derselben Datei; gefunden
  durch die neuen Tests, danach grün.
- Grenze: keine bekannte.

**B3 · Doppelte Kopie einer gelöschten Portfreigabe** (gefunden in Q10, niedrig).

- Auswirkung: Blieb die Antwort auf ein Löschen aus und die Freigabe war noch da, legte das zweite Löschen eine zweite
  Kopie unter „Gelöscht“ an. Eine davon ließ sich nie zurückholen.
- Ursache: Die Kopie des unbestätigten Löschens blieb liegen.
- Änderung: `port_edit._copy_shape`; das bestätigte Löschen ersetzt die ältere Kopie derselben Freigabe.
- Test: `test_a_second_removal_after_a_lost_answer_keeps_one_copy` vorher rot, nachher grün.
- Grenze: keine bekannte.

### Q9 · Protokoll

**B4 · Ein Widerruf wurde als gespeichert gemeldet, obwohl er es nicht war.**

- Auswirkung: Bei einer Platte, die nicht schreibt, meldete das Ausschalten von „Router-Meldungen aufheben“, „Kommen und
  Gehen der Geräte“ oder „KI darf mitlesen“ Erfolg. Nach einem Neustart war die Funktion wieder an.
- Ursache: Das Ergebnis des Speicherns wurde nicht geprüft, Antwort und Anzeige sagten „gespeichert“.
- Änderung: Ein Nein gilt sofort und so lange Home Assistant läuft. Ein Ja gilt erst, wenn es auf der Platte steht.
  Antwort 507 `not_stored` mit Grund, Hinweis im Panel, bis das Nein wirklich gespeichert ist. Ein laufender Aufruf der
  KI bekommt nach dem Widerruf nichts mehr.
- Test: `tests/test_log_durable_q9.py`, 59 Tests, am alten Stand 48 von 53 rot. Sieben Zusatzfälle vorher rot, nachher grün.
- Grenze: Schreibt die Platte bis zum Ende von Home Assistant nie, bringt die alte Datei das alte Ja zurück. Das Panel
  sagt es vorher. Siehe Wahlpunkt W1.

**B5 · „Ein Gerät löschen“ meldete 0 Einträge, als wäre alles weg.**

- Auswirkung: Ging die Einstellungsdatei des Protokolls verloren, fand das Löschen ältere Einträge nicht und sagte es nicht.
- Ursache: neuer Schlüssel für die Zuordnung, ohne Hinweis.
- Änderung: `mapping_lost` im Status, Löschantwort mit `complete: false`, Hinweis endet nach 90 Tagen.
- Test: vier Tests im Abschnitt Q9.3, Zusatzfall vorher rot, nachher grün.
- Grenze: Die alten Einträge lassen sich weiter nur mit „Alles löschen“ entfernen.

**B6 · Tagesgrenze begann nach jedem Neustart neu; doppelte Einträge nach einem Abbruch.**

- Auswirkung: mehr als 10 000 Einträge je Router und Tag möglich; die letzten Zeilen doppelt.
- Ursache: Zähler nur im Arbeitsspeicher; Lesestelle getrennt von den Einträgen geschrieben.
- Änderung: Zähler und Lesestelle stehen in `position.json` neben den Einträgen, ein Teil wird ganz oder gar nicht geschrieben.
- Test: 16 Tests in den Abschnitten Q9.4 und Q9.5, zwei Zusatzfälle vorher rot, nachher grün.
- Grenze: Restfälle stehen in [docs/log.md](../log.md), „Grenzen beim Speichern“.

Q9.6 (Datenschutzregeln): erneut geprüft, kein Fund.

### Q10 · WLAN-Passwort und übrige Schreibvorgänge

**B7 · Ein WLAN, das beim Vorbereiten gerade startet, wurde nicht überwacht.**

- Auswirkung: Nach dem Rückweg konnte es neben einem Mesh stumm bleiben. In der virtuellen Maschine nachgestellt.
- Ursache: Die Liste der überwachten WLANs war eine Momentaufnahme. „Startet noch“ und „mit Absicht aus“ wurden nicht
  unterschieden.
- Änderung: `wifi_pass_shell.py`, Funktion `ready`: bis 12 Sekunden warten, sonst Ablehnung `wifi_starting`, bevor sich
  etwas ändert.
- Test: `tests/test_wifi_pass_shell_q10.py` (echte Shell-Befehle gegen einen Router aus Dateien) mit den alten Befehlen
  10 von 31 rot, mit den neuen 31 grün. Virtuelle Maschine: alt 4 Fehler, neu 60 Prüfungen ohne Fehler.
- Grenze: Ein eingeschaltetes WLAN, das dauerhaft nicht sendet, verhindert jetzt die Änderung (so gewollt, steht im
  CHANGELOG unter „Changed“). Echte Funkmodule, Mesh über Funk und Radarkanäle sind nicht geprüft.

Übrige Schreibvorgänge (alter Punkt F7): 21 neue Tests für Portfreigabe, VPN-Gerät, feste Adresse und Router-Update.
Außer B3 kein Fehler im Code. Matrix in Fortschritt.md, „Q10 · Ergebnisse der Routeränderungen“.

### Q11 · Panel

**B8 · Eine ältere Antwort verdrängte die neuere Geräteliste.**

- Auswirkung: Antwortete Home Assistant langsam, stand am Ende wieder die alte Liste da; bis zu vier Abrufe gleichzeitig.
- Ursache: Neuer Abruf bei jeder Aktualisierung, ohne Reihenfolge.
- Änderung: `brand/latestRead.ts` und `useLatestRead.ts`: ein Abruf zur selben Zeit, überholte Antwort wird verworfen.
- Test: `panel-diagnose.cjs` vorher mit Fund, nachher ohne. Abläufe C7 bis C9 vorher rot, nachher grün.
- Grenze: Fünf weitere Karten laden noch nach dem alten Muster (TODO.md).

**B9 · „Erneut versuchen“ nach einem Auftrag ohne Antwort.**

- Auswirkung: Nach 502, 504 oder abgebrochener Verbindung riet das Panel zum Wiederholen, obwohl der Auftrag vielleicht
  schon ausgeführt war.
- Ursache: Jeder Fehler galt als „fehlgeschlagen“.
- Änderung: neuer Zustand „unklar“ ohne Knopf zum Wiederholen, mit dem Satz „noch keine Bestätigung“.
- Test: `panel-diagnose.cjs` vorher `retry: 1`, nachher `retry: 0`. Abläufe C10 bis C13 (deutsch und englisch, 360 und
  1280 Pixel) vorher rot, nachher grün.
- Grenze: Karten mit eigenem Zustand statt des gemeinsamen raten noch zum Wiederholen (TODO.md).

**B10 · Sieben Lesewege warteten ohne Ende.**

- Auswirkung: „wird geladen“ ohne Ende in Konfiguration, WLAN-Analyse, Zeitreise, Traffic, Diagnose, Security und
  Internet-Protokoll. Drei davon starteten jede Minute einen weiteren Abruf neben dem offenen.
- Ursache: eigene Abrufe am gemeinsamen vorbei, ohne Zeitgrenze.
- Änderung: `brand/readLimit.ts`, 90 Sekunden, ein Satz mit „Erneut versuchen“. Der Takt wartet auf den offenen Abruf.
- Test: `tests/browser/lesewege.test.mjs` vorher 7 von 19 rot, nachher 19 grün; `enterpriseReads.test.mjs` 23 grün.
- Grenze: Prüfungen, die als schreibende Anfrage laufen, haben weiter keine Grenze.

Q11.4: Jeder Knopf der Ansicht „Experte“ ist einmal ganz abgetippt (31 Bereiche, 2173 Eingaben, 531 Dialoge und
Aufklappbereiche), kein Befund. Nur auf Deutsch bei 1280 Pixeln. Hinweise zur Tastatur stehen in TODO.md.

### Q12 · Entladen

**B11 · Die Probe eines einzeln entladenen Routers lief weiter.**

- Auswirkung: bis zu 60 Sekunden ein lesender Aufruf an einen entladenen Router. Nach einem Neuladen wartete die neue
  Probe dahinter, und die alte Antwort wurde der neuen Instanz gutgeschrieben.
- Ursache: Der Configuration Manager erfuhr vom Entladen eines einzelnen Eintrags nichts.
- Änderung: `ConfigurationManager.release_router`, aufgerufen in `EnterpriseCore.forget_entry`; späte Antworten werden verworfen.
- Test: `tests/test_unload_one_router_q12.py` vorher 6 von 8 rot, nachher 8 grün. Jeder Teil der Korrektur einzeln
  entfernt: jedes Mal wird ein Test rot.
- Grenze: Ein vom Nutzer gestarteter Vorgang, der beim Entladen läuft, endet von selbst.

Zählungen: Configuration Manager, Router-Protokoll, Selbstheilung, automatische Kanalwahl und Nachtruhe mit je
20 Runden, kein Wachstum, kein Befehl an einen entladenen Router. Vier Beobachtungen mit niedrigem Rang sind gemeldet
und nicht geändert (TODO.md).

### Q13 · Release-Ablauf

**B12 · Ein Release wartete nicht auf alle Prüfungen seines Stands.**

- Auswirkung: v1.86.2 war veröffentlicht, als der Lauf mit Python 3.13 noch lief. Browser-Abläufe und Beta zählten nicht.
- Ursache: `release.yaml` hatte drei eigene Läufe und veröffentlichte den Namen `main`, nicht den geprüften Commit.
- Änderung: `release.yaml` ruft `tests.yaml`, `hassfest.yaml`, `hacs.yaml` und bei Bedarf VM und Beta auf; ein Tor vor
  dem Release; Tag auf den geprüften Commit. Neuer Lauf gegen die genaue Untergrenze 2026.2.0. Entscheidungen in
  `scripts/release_gate.py`, beschrieben in [docs/release-ablauf.md](../release-ablauf.md).
- Test: `tests/test_release_gate_q13.py`, 136 Fälle, Gegenprobe mit zehn eingebauten Fehlern.
- Grenze: **In GitHub ist der neue Ablauf noch nie gelaufen.** Das ist der wichtigste Vorbehalt dieses Berichts.

## 4. Tatsächlich ausgeführte Tests am zusammengeführten Stand

Alle Protokolle liegen in der Projektablage unter `qualitaet/q8-q14/q14/`.

| Prüfung | Ergebnis |
|---|---|
| `git diff --check`, `git diff --cached --check` | ohne Befund |
| `scripts/test.sh lint` (ruff 0.17.3) | bestanden |
| Auswahl des Plans (IDs, Zustände, Rechte, Worktree) | 236 bestanden |
| Volle Suite, Python 3.14.6, Home Assistant 2026.12.4 | 18 078 bestanden, 5 übersprungen, 1 rot |
| Volle Suite, Python 3.13.18, Home Assistant 2026.2.3 | 18 063 bestanden, 20 übersprungen, 1 rot |
| Volle Suite, Python 3.14, Home Assistant 2027.1.0b0 | 18 078 bestanden, 5 übersprungen, 1 rot |
| `scripts/check_ha_api.py --log` gegen 2027.1.0b0 | 134 Namen, 0 fehlend, 0 veraltet |
| Zusatzfälle des Prüfpakets, 2026.12.4 und 2027.1.0b0 | je 10 von 10 (am Ausgang 8 rot) |
| `scripts/test.sh frontend` | tsc ohne Fehler, 1443 von 1443 |
| `scripts/test.sh browser` gegen die gebauten Dateien | 79 von 79 |
| `panel-diagnose.cjs` | Exit 0, deutsch und englisch, 360 und 1280 Pixel (am Ausgang Exit 1) |

Der eine rote Test ist in allen drei Läufen derselbe: `tests/test_conftest_udp_guard.py::test_sendto_ipv6_non_loopback_is_refused`.
Der Container hat kein IPv6. Auf GitHub war dieser Test bisher grün.

Nur am Stand eines einzelnen Pakets gelaufen, am Endstand nicht wiederholt: Home Assistant 2026.2.0 (17 725 bestanden),
SNMP-Untergrenze (52), KI-Zugang mit MCP (54), virtuelle Maschine für das WLAN-Passwort (60 Prüfungen, 0 Fehler).

Nicht ausgeführt: GitHub-Läufe, hassfest, HACS, der VM-Workflow auf GitHub, die VM-Skripte für Fernzugriff, DHCP,
Firewall, Firmware, Router ersetzen und das rpcd-Plugin (ihre Shell-Dateien sind unverändert), Home Assistant 2027.1.0
final, Node 24, der Abtipp-Lauf auf Englisch und bei 360 Pixeln.

## 5. Umkehrbare Wahlpunkte

Diese drei Punkte hat der Koordinator des Projekts nach der jeweiligen Empfehlung gewählt. Das ist **nicht** das Ja des
Nutzers. Jeder lässt sich ändern.

| Nr. | Frage | Gewählt | Die andere Möglichkeit |
|---|---|---|---|
| W1 | Protokoll: Was, wenn die Platte bis zum Ende von Home Assistant nie schreibt? | Weg A: so lassen, das Panel sagt die Grenze vorher | Weg B: die Zustimmung als eigene Datei, die ein Widerruf löscht. Neues Speicherformat, eigener Thread (TODO.md) |
| W2 | Sollen die Browser-Abläufe ein Release aufhalten? | ja | wie bisher nicht; dann `browser` im Tor von `release.yaml` herausnehmen |
| W3 | Tests, hassfest und HACS laufen bei einem Push auf `main` jetzt zweimal | bleibt vorerst | `push` aus den drei Workflows nehmen und das Abzeichen „TESTS“ auf `release.yaml` zeigen lassen (TODO.md) |

## 6. Alte Punkte F1 bis F10

| Altpunkt | Stand nach dieser Runde |
|---|---|
| F1 · CI | Für 1.86.2 belegt. Für den geänderten Stand **offen**: nichts gepusht |
| F2 · Speicherfehler | Geschlossen für befristete Zugänge, Portfreigaben, VPN-Geräte (B1, B2) und das Protokoll (B4), auch für stille Fehler und nach erneutem Laden |
| F3 · Python 3.13 | Geklärt: der Lauf deckt die Reihe 2026.2 ab, die genaue Untergrenze prüft ein eigener Lauf (B12) |
| F4 · Expertenansicht | Geschlossen auf Deutsch bei 1280 Pixeln. Offen: Englisch und 360 Pixel (TODO.md) |
| F5 · Echte Geräte und HACS | **Offen**, Praxisfälle P4 und P5 |
| F6 · Echte Router | **Offen**, Praxisfälle P1 bis P3, P6 und P7 |
| F7 · Schreibpfade | Geschlossen mit simulierten Routern (Q8, Q10.4). Echte Router: P6 |
| F8 · Verbliebene Aufgaben | Geschlossen für fünf Module (B11). Offen: fünf weitere Module zählen (TODO.md) |
| F9 · Protokoll und Oberfläche | Geschlossen (B5, B6, B8, B9, B10) |
| F10 · Finale HA-Version | **Offen**: 2027.1.0 war am 31.12.2026 nicht verfügbar. Die Beta besteht |

## 7. Verbleibende Risiken

1. **Kein GitHub-Lauf für diesen Stand.** Der lokale Lauf ersetzt ihn nicht. Der IPv6-Test lief lokal nie.
2. **Der neue Release-Ablauf ist in GitHub ungetestet.** Ein Fehler dort kann ein Release verhindern oder, im
   schlechteren Fall, eines zu früh auslösen. Deshalb zuerst ein Push ohne neue Versionsnummer.
3. **Verhaltensänderung beim WLAN-Passwort:** Ein eingeschaltetes WLAN, das nicht sendet, verhindert die Änderung.
   An einer echten Anlage mit einem hängenden WLAN zeigt sich das zum ersten Mal.
4. **Zurücklesen der Datei nach dem Speichern** ist neu in drei Schreibwegen. Auf sehr langsamen Speichern (SD-Karte)
   ist die Dauer nicht gemessen.
5. **Panel:** Node 24, Companion-App, Safari und Bildschirmleser sind nicht geprüft.
6. **Home Assistant 2027.1.0 final** kann sich von der Beta unterscheiden.

## 8. Offene Aufgaben

Alle stehen in [TODO.md](../../TODO.md). Die wichtigsten:

- Neuen Release-Ablauf in GitHub belegen; Home Assistant 2027.1.0 prüfen, sobald es erschienen ist.
- Praxisabnahme P1 bis P7.
- Weitere Listen an den gemeinsamen Abruf anschließen; „unklar“ auch in den Karten mit eigenem Zustand.
- Dialoge in „Experte“ mit der Tastatur; Abtippen auf Englisch und am Handy.
- Reste nach dem Entladen bei fünf weiteren Modulen zählen; drei kleine Beobachtungen aus Q12.
- Entscheidungen des Nutzers zu W1 bis W3.

## 9. Was echte Hardware oder eine andere Umgebung braucht

| Prüfung | Benötigte Umgebung | Genauer Nachweis |
|---|---|---|
| GitHub-Läufe | Push auf einen Branch mit Pull-Request (Ja des Nutzers) | alle Läufe von `tests.yaml`, `hassfest.yaml`, `hacs.yaml`, `openwrt-vm.yaml`, `ha-compat.yaml` grün für denselben Commit |
| Release-Ablauf | Push auf `main` ohne neue Versionsnummer | `release` meldet „Keine neue Version“, alle Schritte davor sind gelaufen |
| Home Assistant 2027.1.0 | PyPI, sobald erschienen | Lauf `test (3.14)` oder `ha-compat.yaml` grün mit 2027.1.0 |
| P1 · rpcd über 24 Stunden | Gateway und ein Access Point | 25 stündliche Messungen, Vorlage `qualitaet-q8-q14/Praxis-24h.csv` |
| P2, P3 · Protokoll | Test-Home-Assistant mit echten Routern, ein Tag und sieben Tage | Summen, Lücken, Löschen eines Testgeräts, kein Hinweis „nicht gespeichert“ |
| P4 · HACS | leere Testinstanz | Neuinstallation und zwei Updates, IDs und Optionen vorher und nachher gleich |
| P5 · Bedienung | echtes Handy (Companion-App, Safari, Android), Tastatur, Bildschirmleser | Liste im Praxisplan |
| P6 · Firewall und WLAN | ein freigegebener Test-Access-Point mit zweitem Zugang | Rückweg auf echtem Flash und Funk, zwei Zeiten je Router |
| P7 · Ausfall und Wiederkehr | beobachteter Ausfall an der Anlage | Ampel, Internet-Protokoll und Wochenbericht nennen dieselbe Zeit |

Kein Praxisfall ist ausgeführt. Jeder braucht ein eigenes Ja des Nutzers.

## 10. Die drei Entscheidungen

### Lokal korrigiert (je Paket)

| Paket | Entscheidung | Begründung |
|---|---|---|
| Q8 | ja | B1 bis B3 nachgestellt, behoben, 56 neue Tests, Gegenprobe mit der Beta |
| Q9 | ja | B4 bis B6 nachgestellt, behoben, 59 neue Tests; Grenze W1 ist benannt |
| Q10 | ja | B7 nachgestellt (auch in der virtuellen Maschine), behoben; Matrix mit 21 Tests |
| Q11 | ja | B8 bis B10 nachgestellt, behoben, gegen die gebauten Dateien geprüft |
| Q12 | ja | B11 nachgestellt, behoben, jede Teilkorrektur einzeln gegengeprüft |
| Q13 | ja, lokal | B12 behoben und mit 136 Fällen simuliert; der Beweis in GitHub fehlt |

### Gezielter Patch vertretbar

**Ja, mit Vorbehalt.** Kein bekannter kritischer Fall ist offen: kein Öffnen ohne gültiges Ende, kein als dauerhaft
bestätigter Widerruf ohne Hinweis, kein doppelter Befehl, keine geänderte unique_id (236 Tests der Auswahl grün).
Der Vorbehalt: Die Pflichtläufe auf GitHub fehlen für diesen Stand. Vertretbar wird ein Patch-Release erst, wenn

1. der Stand auf einem Branch liegt und der Pull-Request alle Läufe grün zeigt, auch die OpenWrt-VM und die Beta, und
2. der neue Release-Ablauf einmal ohne neue Versionsnummer auf `main` durchgelaufen ist.

Gegen eine Veröffentlichung **vor** diesen beiden Schritten spricht der fehlende Pflichtlauf.

### Qualitätsphase abgeschlossen

**Nein.** Die Software-Nachweise liegen lokal vor. Es fehlen die GitHub-Läufe, Home Assistant 2027.1.0 final, alle
sieben Praxisfälle und die Entscheidungen des Nutzers zu W1 bis W3.

## 11. Nächster Schritt

Das Ja des Nutzers für einen Commit auf einen Branch mit Pull-Request (kein Merge, kein Release). Damit laufen die
Prüfungen auf GitHub zum ersten Mal für diesen Stand.
