# Arbeitsstand für Claude Code · Q8 bis Q14

Diese Datei wird während der Umsetzung fortgeschrieben. Der leere Ausgangsstand enthält keine Testergebnisse. Anleitung und Kriterien stehen in [Abarbeitungsplan.md](Abarbeitungsplan.md). Historische Befunde sind im [Diagnosebericht](Pruefpaket/Diagnosebericht.md) festgehalten.

## Aktuelle Übergabe

| Angabe | Stand |
|---|---|
| Sitzung, Datum, Uhrzeit und Zeitzone | Hauptthread, 2027-01-01 02:05 Uhr MEZ (01:05 UTC) |
| Branch, vollständiger SHA und Version | `claude/project-thread-yotdt4`, `04c6004d8838d3d234606238b6570e5e3e787521`, 1.86.2, nichts committet, nichts gepusht |
| Bereits vorhandene lokale Änderungen | keine (Arbeitsbaum war sauber) |
| Eigene geänderte und neue Dateien | Alle Pakete zusammengeführt: 90 geänderte und 25 neue Dateien außerhalb des Planordners (+2672 −640 in den geänderten). Ein Patch für alles: `/mnt/project-files/qualitaet/q8-q14/hauptthread-arbeitsstand.patch`; je Paket `qN/qN.patch` |
| Python, HA, Node, Playwright und relevante Besonderheiten | Python 3.14.6 mit HA 2026.12.4; Python 3.13.18 mit HA 2026.2.3; getrennt Python 3.14 mit HA 2027.1.0b0; Node v22.24.0 (Plan nennt Node 24); kein IPv6 im Container |
| Letzter abgeschlossener Schritt mit Nachweis | Q14.4, Bericht [docs/plans/2027-01-01-qualitaetsphase-q8-q14-abschluss.md](../2027-01-01-qualitaetsphase-q8-q14-abschluss.md) |
| Letzter ausgeführter Test und Ergebnis | Q14.1 am zusammengeführten Stand: 3.14 18 078 bestanden, 3.13 18 063, Beta 18 078, je 1 rot (bekannter IPv6-Test); Panel 1443 von 1443; Browser 79 von 79; Zusatzfälle 10 von 10; `panel-diagnose.cjs` Exit 0. Protokolle: `/mnt/project-files/qualitaet/q8-q14/q14/` |
| Offene Risiken und externe Voraussetzungen | Kein GitHub-Lauf für den geänderten Stand (kein Push erlaubt); HA 2027.1.0 final nicht verfügbar; Praxisfälle P1 bis P7 nicht ausgeführt; drei umkehrbare Wahlpunkte (Q9 Weg A, Browser-Abläufe halten ein Release auf, doppelte Läufe auf `main`) vom Koordinator gewählt, nicht vom Nutzer |
| Nächster Teilauftrag | keiner in dieser Runde |
| Nächster konkreter Schritt | Ja des Nutzers für Commit und Push auf einen Branch mit Pull-Request, dann die GitHub-Läufe ansehen. |

Verwende **offen**, **in Arbeit**, **belegt**, **teilweise**, **blockiert** oder **entfällt**. Bei „belegt“ immer die Quelle und den Stand angeben. Bei „entfällt“ den fachlichen Grund nennen. „Blockiert“ braucht eine konkrete fehlende Voraussetzung. Auf dem aktuellen Stand bereits erfüllte Anforderungen ebenfalls mit Beleg kennzeichnen.

## Nachtrag 1. Januar 2027 · Korrekturrunde nach der unabhängigen Abschlussprüfung

Die Tabellen unten zeigen den Stand vom 1. Januar, 02:05 Uhr, und bleiben als Geschichte stehen. Danach kamen die PRs 365, 366
und 367 auf `main` (7a80721, Manifest 1.87.0, nicht veröffentlicht). „Noch nie in GitHub gelaufen“ gilt seitdem nicht mehr: Tests,
genaue HA-Untergrenze, MCP, Beta, Browser, hassfest und HACS sind dort grün belegt, das Freigabetor hielt in allen drei Läufen
wegen einer roten VM-Prüfung an. Eine unabhängige Prüfung dieses Stands fand neun rote Gegenproben und fünf falsche Anzeigen.
Alle sind nachgestellt und lokal behoben. Ganzer Bericht: [2027-01-01-korrekturrunde-1.87.0.md](../2027-01-01-korrekturrunde-1.87.0.md).

| Paket | Was „belegt“ nicht abdeckte | Jetzt | Test |
|---|---|---|---|
| Q8 | Abgelehnte Verlängerung stand bis zu 60 Sekunden in der Datei und galt nach einem Abbruch | lokal behoben | `test_timed_access_proven_q8.py`, 80 Fälle |
| Q9 | Widerruf bei nicht prüfbarer Datei, Löschen mit Resten, Löschen vor dem Schreiben, doppeltes Zählen | lokal behoben | `test_log_proven_delete_q9.py`, 42 Fälle |
| Q10 | „Nicht gesagt“ galt als „absichtlich aus“ | lokal behoben, Praxisplan P6 berichtigt | `test_wifi_pass_shell_q10.py`, `test_wifi_password_q10.py`, VM-Fall `unobserved` |
| Q11 | Alte Antwort nach dem Umschalten, gemeinsame Störung aus einem Ersatzwert, Tarifwarnung ohne Leitung und erst über 90 % | lokal behoben | Abläufe C15 bis C17, `status.test.mjs`, `cards.test.mjs` |
| Q12 | Später Rückruf nach Neuanmeldung mit derselben ID | lokal behoben | `test_late_callbacks_q12.py` |
| Q13 | Externe Störung ließ den Firmware-Test scheitern, VM-Läufe liefen ohne ihre Pakete weiter | Lesen wird begrenzt wiederholt, Fehler bleibt rot; in GitHub noch nicht gelaufen | `test_vm_scripts_q13.py` |

Zu Q11.4: „31 von 31 Bereichen, kein Befund“ hieß durchgetippt, nicht lückenlos. Das Skript nennt jetzt offene Fälle und
Befunde und endet dann mit Code 1. P1 bis P7 und Home Assistant 2027.1.0 final bleiben offen.

## Teilaufträge

| ID | Schritt | Status | Nachweis oder nächster Schritt |
|---|---|---|---|
| [S0.1](Abarbeitungsplan.md#s0) | Inventar und Arbeitsumgebung | belegt | [Nachweis S0.1](#s01--inventar-und-arbeitsumgebung) |
| [S0.2](Abarbeitungsplan.md#s0) | Die Zusatzfälle einzeln nachstellen | belegt | 8 von 8 Python-Fällen rot am Stand 04c6004d, `test_zwanzig.py` 2 bestanden; `panel-diagnose.cjs` Exit 1 mit beiden Funden. [Nachweis S0.2](#s02--die-zusatzfälle-einzeln-nachstellen) |
| [Q8.1](Abarbeitungsplan.md#q8) | Einen aussagekräftigen Regressionstest schaffen | belegt | `tests/test_timed_access_proven_q8.py`, [Nachweis Q8](#q8--befristete-zugänge) |
| [Q8.2](Abarbeitungsplan.md#q8) | Den tatsächlichen Speicherinhalt verifizieren | belegt | `store_guard.py` liest die Datei zurück, [Nachweis Q8](#q8--befristete-zugänge) |
| [Q8.3](Abarbeitungsplan.md#q8) | Parallelität, Ablauf und Wiederanlauf prüfen | belegt | Sperre je Schalter, zweiter Fehler gefunden und behoben, [Nachweis Q8](#q8--befristete-zugänge) |
| [Q8.4](Abarbeitungsplan.md#q8) | Portfreigaben und VPN-Geräte untersuchen | belegt | derselbe Weg, je Vorgang eigener Test, [Nachweis Q8](#q8--befristete-zugänge) |
| [Q9.1](Abarbeitungsplan.md#q9) | Widerruf und erneute Zustimmung | belegt | Nein gilt sofort, Ja erst nach geschriebenem und zurückgelesenem Speicher; `tests/test_log_durable_q9.py` Abschnitt Q9.1/Q9.2 (15 Tests), Zusatzfälle KI, Aufzeichnung, HA Store bestanden; offen: Grenze der Platte, Entscheidung A/B im Bericht |
| [Q9.2](Abarbeitungsplan.md#q9) | API und Anzeige müssen dasselbe aussagen | belegt | Antwort 507 `not_stored` mit Grund und Zustand, drei getrennte Hinweise; `log.test.mjs` (2 neu), Browser B12 (2 neu), 50 von 50; Bericht `/mnt/project-files/qualitaet/q8-q14/q9/bericht.md` |
| [Q9.3](Abarbeitungsplan.md#q9) | Verlust der Zuordnung vor einer Löschung | belegt | `mapping_lost`, `unmapped_until`, Löschantwort `complete: false`; 4 Tests Abschnitt Q9.3, Zusatzfall Zuordnung bestanden |
| [Q9.4](Abarbeitungsplan.md#q9) | Tagesgrenze über Neustarts erhalten | belegt | Zähler im Speicher und in `position.json`; 5 Tests Abschnitt Q9.4, Zusatzfall 5 von 5 |
| [Q9.5](Abarbeitungsplan.md#q9) | Wiederholtes Einlesen nach Abbruch | belegt | Lesestand mit den Zeilen, Teil ganz oder gar nicht; 11 Tests (Q9.5 und Dateien), Zusatzfall 1 von 1; Restgrenzen in `docs/log.md` |
| [Q9.6](Abarbeitungsplan.md#q9) | Bestehende Datenschutzregeln erneut prüfen | belegt | kein Fund; Fristen auf die Millisekunde neu geprüft (4 Fälle), Auswahl 644 bestanden, 1 übersprungen |
| [Q10.1](Abarbeitungsplan.md#q10) | Ausgangszustand der betroffenen WLANs bestimmen | belegt | Fehler nachgestellt (`tests/test_wifi_pass_shell_q10.py` mit alten Befehlen 10 von 31 rot; VM alt: startendes WLAN nach Rückweg stumm), behoben in `wifi_pass_shell.py` (`ready`, `READY_S`, `wifi_starting`). Nachher 31 grün, `tests/test_wifi_password_q10.py` 5 grün. Bericht: `/mnt/project-files/qualitaet/q8-q14/q10/bericht.md` |
| [Q10.2](Abarbeitungsplan.md#q10) | Abbruch und Rückweg messbar machen | belegt | 12 Fälle in der Tabelle des Berichts, alle grün. Zeiten erklärt in `docs/wifi-password.md` („Zeiten beim Rückweg“). Echte Funkwiederkehr: Praxisfall, nicht ausgeführt |
| [Q10.3](Abarbeitungsplan.md#q10) | VM-Prüfung vorbereiten und getrennt ausweisen | teilweise | Fall `starting` in `scripts/openwrt_vm_wifi_password_test.py`, lokal in QEMU gelaufen (neue Befehle: 60 Prüfungen, 0 Fehler; alte: 4 Fehler). Offen: Lauf des Workflows auf GitHub, echte Hardware |
| [Q10.4](Abarbeitungsplan.md#q10) | F7 für die übrigen Funktionen schließen | belegt | 21 neue Tests (`tests/test_write_matrix_*_q10.py`), kein Fehler in VPN, DHCP und Firmware. Ein Fund bei Portfreigaben (doppelte Kopie in „Gelöscht“ nach unbestätigtem Löschen) im Hauptthread behoben: `port_edit._copy_shape`, Test `test_a_second_removal_after_a_lost_answer_keeps_one_copy` vorher rot, nachher grün. VM-Skripte remote, dhcp, firmware nicht neu gelaufen (Shell unverändert) |
| [Q11.1](Abarbeitungsplan.md#q11) | Die neueste Geräteliste sichtbar halten | belegt | Patch `q11/q11.patch` auf 04c6004d. Vorher: `panel-diagnose.cjs` Fund „Ältere Antwort verdrängt neuere Daten“, C7 bis C9 rot. Nachher: kein Fund, C7 bis C9 grün, `latestRead.test.mjs` 10 von 10. Fünf weitere Karten mit demselben Muster offen (TODO) |
| [Q11.2](Abarbeitungsplan.md#q11) | Fehlende Bestätigung von eindeutiger Ablehnung unterscheiden | belegt | Zustand „unklar“ für 502, 504 und abgebrochene Verbindung, ohne „Erneut versuchen“. C10 (de und en, 360 und 1280 px) bis C13 vorher rot, jetzt grün; `panel-diagnose.cjs` `retry: 0`. Karten mit eigenem Zustand offen (TODO) |
| [Q11.3](Abarbeitungsplan.md#q11) | Sieben Lesewege einzeln prüfen | belegt | Alle sieben mit 90 s Grenze, Satz und „Erneut versuchen“; Takt startet keinen Abruf neben einem offenen. `lesewege.test.mjs` vorher 7 von 19 rot, jetzt 19 von 19; `enterpriseReads.test.mjs` 23 von 23. Tabelle „Q11 · Wartezeiten“ gefüllt |
| [Q11.4](Abarbeitungsplan.md#q11) | Tests der Expertenansicht abschließen | belegt | `tests/browser/abtippen.mjs`: 31 von 31 Bereichen, 2173 Eingaben, 531 Dialoge und Aufklappbereiche, kein Befund; Unterbrechung und Fortsetzung gezeigt; 61 offene Fälle mit Weg im Zwischenstand `q11/nachweise/experte/de-1280.json`. Englisch und 360 px nicht gelaufen |
| [Q11.5](Abarbeitungsplan.md#q11) | Genau die ausgelieferten Dateien prüfen | belegt | Im Hauptthread einmal gebaut (vier Bundles), `_PANEL_VERSION = 20270101-q8q14-1`, `_CARDS_VERSION = 20270101-cards-q11-1`, beide Prüfsummen eingetragen. Gegen diese Dateien: Panel 1443 von 1443, Browser 79 von 79, `panel-diagnose.cjs` Exit 0 (de und en, 360 und 1280 px, Überlauf 0), Python-Tests zum Panel 47 bestanden. Nicht geprüft: Node 24, Companion-App, Safari |
| [Q12.1](Abarbeitungsplan.md#q12) | Einen einzelnen Router vollständig abmelden | belegt | `tests/test_unload_one_router_q12.py`: vorher 6 rot, 2 grün, nachher 8 bestanden; `ConfigurationManager.release_router`, Aufruf in `EnterpriseCore.forget_entry`. Bericht: `/mnt/project-files/qualitaet/q8-q14/q12/bericht.md` |
| [Q12.2](Abarbeitungsplan.md#q12) | Zählungen auf weitere Module ausdehnen | belegt | `tests/test_unload_counts_q12.py` (4) und `tests/test_unload_counts_engines_q12.py` (13), je 20 Runden, dazu ein Lauf mit 120 Runden; kein Wachstum. Vier Beobachtungen mit niedrigem Rang gemeldet, nicht geändert (TODO.md) |
| [Q13.1](Abarbeitungsplan.md#q13) | Versionsmatrix festlegen und belegen | belegt lokal, 2027.1.0 final offen | Volle Suite 3.13/HA 2026.2.3 17 865, 3.13/HA 2026.2.0 17 725, 3.14/HA 2026.12.4 17 880, 3.14/HA 2027.1.0b0 17 869 bestanden, je nur der IPv6-Test rot. MCP 54 bestanden, SNMP 7.1.22 52. DeviceInfo-Warnung behoben. Bericht: `/mnt/project-files/qualitaet/q8-q14/q13/bericht.md` |
| [Q13.2](Abarbeitungsplan.md#q13) | Alle erforderlichen Prüfungen an denselben Stand binden | belegt lokal, GitHub-Lauf offen | `release.yaml` ruft `tests.yaml`, `hassfest.yaml`, `hacs.yaml`, bei Bedarf VM und Beta auf, `gate` vor `release`, Commit-ID statt `main`; `scripts/release_gate.py`; `docs/release-ablauf.md`; actionlint ohne Befund |
| [Q13.3](Abarbeitungsplan.md#q13) | Veröffentlichung ohne echte Veröffentlichung testen | belegt lokal, GitHub-Lauf offen | `tests/test_release_gate_q13.py` 136 Fälle, alle acht Fälle der Tabelle, Gegenprobe mit zehn eingebauten Fehlern. Nächster Schritt nach Freigabe: Push auf `main` ohne neue Versionsnummer |
| [Q14.1](Abarbeitungsplan.md#q14) | Einen konsistenten Korrekturstand prüfen | teilweise | Alle lokalen Befehle der Liste am selben Stand gelaufen, Tabelle „Q13 und Q14“ unten, Protokolle in `/mnt/project-files/qualitaet/q8-q14/q14/`. Nicht am Endstand wiederholt: genaue Untergrenze 2026.2.0, SNMP-Untergrenze, MCP (am Q13-Stand gelaufen). Offen: GitHub-Läufe, hassfest, HACS, VM-Workflow, 2027.1.0 final |
| [Q14.2](Abarbeitungsplan.md#q14) | Praxisabnahme zur späteren Freigabe vorbereiten | belegt (Ablauf), Durchführung ausstehend | [docs/plans/2027-01-01-praxisabnahme.md](../2027-01-01-praxisabnahme.md), Verweis im alten Bericht; nach Q9 bis Q12 gegengelesen und um vier Punkte ergänzt. Kein Fall ausgeführt |
| [Q14.3](Abarbeitungsplan.md#q14) | Offene Punkte aus Q1 bis Q7 nachführen | belegt | Tabelle F1 bis F10 im Abschlussbericht, Abschnitt 6; CHANGELOG, TODO.md, docs/TODO-ARCHIV.md, CLAUDE.md und die Doku-Seiten der Pakete nachgezogen |
| [Q14.4](Abarbeitungsplan.md#q14) | Abschlussbericht und Freigabeempfehlung | belegt | [docs/plans/2027-01-01-qualitaetsphase-q8-q14-abschluss.md](../2027-01-01-qualitaetsphase-q8-q14-abschluss.md) mit drei getrennten Entscheidungen |

## Nachweis je Teilauftrag

Kopiere den folgenden Abschnitt je Kennung. Verweise aus der Tabelle darauf. Bei einem Sitzungswechsel alte Nachweise aufbewahren und die aktuelle Übergabe oben erneuern.

### S0.1 · Inventar und Arbeitsumgebung

- Geprüfter Stand: Branch `claude/project-thread-yotdt4`, Commit `04c6004d8838d3d234606238b6570e5e3e787521` (gleich `main` und Tag v1.86.2), `manifest.json` 1.86.2, `hacs.json` Untergrenze 2026.2.0. Arbeitsbaum war sauber, keine fremden Änderungen.
- Umgebung: Cloud-Container, Python 3.14.6, Home Assistant 2026.12.4, pytest 9.2.0 (`scripts/test-env.sh python`, frisch gebaut), Node v22.24.0 (der Plan nennt Node 24, hier nicht vorhanden). Zweite, getrennte Umgebung nur für diese Phase: `/root/.cache/ha-openwrt-q8q14-beta`, Python 3.14, Home Assistant 2027.1.0b0. Die gemeinsame Umgebung wurde nicht verändert.
- Home Assistant 2027.1.0 final: am 31.12.2026 nicht installierbar (`uv pip install --dry-run homeassistant==2027.1.0` findet die Version nicht).
- Der Container hat kein IPv6: `tests/test_conftest_udp_guard.py::test_sendto_ipv6_non_loopback_is_refused` scheitert hier immer (bekannt aus Q1 bis Q7, auf GitHub grün).
- Das Planverzeichnis fehlte lokal und wurde mit `git fetch origin docs/qualitaet-q8-q14` und `git checkout FETCH_HEAD -- docs/plans/qualitaet-q8-q14` geholt, sonst nichts aus dem Branch.

### S0.2 · Die Zusatzfälle einzeln nachstellen

- Befehl: `probe_python "$P/test_stabilitaet.py"` (Definition im Abarbeitungsplan), Python 3.14.6, HA 2026.12.4, Stand 04c6004d.
- Ergebnis vorher: `8 failed`. Ausgabe wie im Diagnosebericht: Timer `True True False`, Widerruf HTTP 200 und nach Neuladen wieder an, Löschung 0 Treffer ohne Hinweis, Tagesgrenze 5 und 7, Eintrag doppelt. Es waren fachliche Abweichungen, kein Import- oder Fixture-Fehler. Volle Ausgabe: `/mnt/project-files/qualitaet/q8-q14/ausgang/s0-zusatzfaelle-vorher.txt`.
- `probe_python "$P/test_zwanzig.py"`: `2 passed`.
- `node "$P/panel-diagnose.cjs"`: in Q11 gelaufen. Am Stand 04c6004d Exit 1 mit beiden Funden (ältere Antwort verdrängt neuere Daten; „Erneut versuchen“ nach 504), Protokoll `/mnt/project-files/qualitaet/q8-q14/q11/nachweise/diagnose-vorher.log`.

### Q8 · Befristete Zugänge

- Geprüfter Stand: 04c6004d mit den lokalen Änderungen unten, HA 2026.12.4 und HA 2027.1.0b0.
- Erwartet: Ohne nachweislich gespeichertes Ende kein Befehl zum Öffnen. Beobachtet vorher (HA 2026.12.4): Schalter an, Ende im Arbeitsspeicher, nach Neuladen kein Ende (`test_time_limit_survives_write_error_and_reload` rot).
- Ursache 1: `store_guard.async_save_surely` bemerkte nur eine Ausnahme. Bis HA 2026.12 schreibt `Store.async_save` einen Schreibfehler nur ins Log, und während HA stoppt, merkt es den Schreibvorgang nur vor.
- Ursache 2 (neu gefunden, nicht im Diagnosebericht): Aufträge für denselben Schalter konnten sich überholen. Wer von Hand ausschaltete, während das Ende eines „für eine Zeit öffnen“ gespeichert wurde, bekam am Router erst „aus“, dann „an“, und das Ende wurde danach gelöscht: offen ohne Ende. Das war schon vor der Korrektur so.
- Änderungen:
  - `store_guard.py`: `async_save_surely` und `async_save_or_later` lesen die Datei des Stores im Executor zurück und vergleichen sie mit dem gemeinten Inhalt (Schlüssel und Daten). Kein Beweis heißt „nicht gespeichert“. Nach einer Ablehnung wird über `in_force` der wirklich geltende Stand zum späteren Schreiben vorgemerkt, damit weder die Wiederholung nach 60 Sekunden noch der letzte Schreibvorgang beim Stoppen einen verworfenen Stand zurückbringt. Speicherformat und Dateirechte bleiben, es wird nur gelesen.
  - `remote_timer.py`: Das Ende steht erst im Arbeitsspeicher, wenn es in der Datei steht (kein angezeigter Termin ohne Datei). Schreiben der Enden nacheinander (`_writing`, nur für die Platte). Neu `order(uid)`: eine Sperre je Schalter für einen ganzen Auftrag; das Ende einer Zeit wartet darauf und schließt nur, wenn sein Termin noch gilt.
  - `remote_entities.py`: `async_open_for` und Schalten von Hand laufen je Schalter nacheinander.
  - `port_edit.py`, `vpn_devices.py`: geben den geltenden Stand an `store_guard` weiter; sonst unverändert, der Schutz kommt aus dem gemeinsamen Weg.
  - `tests/conftest.py`: Fixture `_invented_disks_are_read_back` (bei erfundenen Stores gilt `async_load` als Platte; der echte `Store` wird immer über die Datei geprüft).
  - `tests/test_store_disk_full_router_edits.py`: Der Test, der je nach HA-Version zwei Ergebnisse zuließ, ist geteilt in „was HA tut“ und „was die Integration immer tut“.
  - Doku: `docs/remote-access.md`, `docs/port-openings.md`, `docs/vpn-devices.md`.
- Neue Tests: `tests/test_timed_access_proven_q8.py`, 55 Fälle mit echtem HA-Store im temporären Ordner. Sechs Arten des Scheiterns (Dateischreiber wirft, `async_save` wirft, `async_save` kehrt still zurück, leere Datei, Rücklesen scheitert, fremde Datei), jeweils mit Prüfung, dass der Weg wirklich getroffen wurde. Gezählt werden die Befehle am simulierten Router.

| Fall aus Q8.3 | Test | Ergebnis |
|---|---|---|
| Gültiges erstes Öffnen | `test_a_proven_end_opens_once_and_survives_a_restart` | genau ein `up`, Ende nach Neuladen gleich, danach ein `down` |
| Sechs Arten ohne Speicherung | `test_nothing_opens_without_a_proven_end[…]` | null Befehle, kein Ende, kein Plan, Meldung `not_stored` |
| Verlängerung scheitert | `test_a_refused_longer_time_keeps_the_old_end[…]` | kein zweites Öffnen, altes Ende in Speicher, Datei und Plan, altes Ende schließt |
| HA stoppt | `test_a_refused_end_is_not_written_when_home_assistant_stops` | abgelehnt, letzter Schreibvorgang enthält das alte Ende |
| Zwei Aufträge, ein Schalter | `test_two_orders_for_one_switch_have_one_order` | späterer Auftrag gewinnt, ein Plan |
| Zwei Schalter | `test_two_switches_at_once_keep_both_ends`, `test_a_refusal_for_one_switch_keeps_the_end_of_another` | beide Enden in der Datei, Fehler bei A lässt B stehen |
| Altes Ende wird während der Verlängerung fällig | `test_an_old_end_falling_due_does_not_close_a_new_order` | kein `down`, neues Ende geplant |
| Von Hand während des Speicherns | `test_switching_by_hand_while_an_end_is_stored_leaves_no_lock` | Reihenfolge `up`, `down`, kein Ende, keine hängende Sperre |
| Antwort des Routers fehlt | `test_an_opening_nobody_confirmed_keeps_its_end_and_is_not_repeated` | ein Versuch, Ende bleibt, Schließen geplant |
| Ende bei Rückkehr vorbei | `test_an_end_that_passed_while_away_closes_on_return` | sofort `down` |
| Speicher erholt sich | `test_a_disk_that_works_again_opens_nothing_by_itself[…]` | nichts öffnet von selbst, neuer Auftrag öffnet einmal |
| Schließen bei kaputter Platte | `test_closing_still_works_when_the_disk_does_not` | `down` geht hinaus, kein Ende mehr |
| Portfreigabe auf Zeit, Schalter | `test_no_port_forward_opens_without_a_proven_end[…]` | kein `uci set` |
| Neue Portfreigabe auf Zeit | `test_no_new_forward_opens_for_a_time_without_a_proven_end[…]` | 507 `not_stored`, kein `commit`; ohne Zeit wird sie angelegt |
| Portfreigabe löschen | `test_no_forward_is_removed_without_a_proven_copy[…]` | 507, Firewall unverändert; danach mit Kopie in der Datei gelöscht |
| VPN-Gerät anlegen | `test_no_vpn_device_is_made_without_a_proven_entry[…]` | 507, kein Schreibbefehl, kein Schlüssel in der Antwort |

- Gegenprobe mit demselben Zusatzfall: `test_time_limit_survives_write_error_and_reload` jetzt bestanden auf HA 2026.12.4 und 2027.1.0b0 (Ausgabe `Timer: on / in memory / reloaded False False False`).
- Befehle und Ergebnisse (31.12.2026):
  - `HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_timed_access_proven_q8.py tests/test_store_disk_full_router_edits.py tests/test_remote_time_and_visits.py -q`: 111 bestanden (vor dem letzten Zusatzfall 462 bestanden in der Auswahl aus dem Plan samt Protokoll-Tests).
  - `/root/.cache/ha-openwrt-q8q14-beta/bin/python -m pytest tests/test_timed_access_proven_q8.py tests/test_store_disk_full_router_edits.py tests/test_remote_time_and_visits.py tests/test_port_edit.py tests/test_vpn_devices.py tests/test_remote_access.py -q`: 266 bestanden (HA 2027.1.0b0).
  - `scripts/test.sh lint`: bestanden.
  - Voller Lauf: siehe Q14.1.
- Verbleibende Grenzen:
  - Läuft Home Assistant zum Ende nicht (Absturz, Stromausfall), bleibt offen, was offen ist, bis es wieder läuft. Steht jetzt ausdrücklich in `docs/remote-access.md`.
  - „Datei geschrieben, Rücklesen scheitert“: Es wird nicht geöffnet und das alte Ende gilt im Arbeitsspeicher weiter. In der Datei kann bis zum Nachschreiben (60 Sekunden) das abgelehnte Ende stehen; stürzt HA genau in dieser Minute ab, würde nach dem Neustart zum abgelehnten statt zum alten Ende geschlossen. Es bleibt dabei nichts ohne Ende offen.
  - `port_edit.py` setzt und löscht Enden außerhalb der Sperre je Schalter (eigene Abläufe mit neuem Abschnitt je Auftrag). Kein Fehler nachgestellt, nicht umgebaut.
  - HA 2027.1.0 final war nicht verfügbar; die zweite HA-Reihe ist mit der Beta und zusätzlich mit einem Test-Doppel belegt.
  - Die Selbstheilung wurde nicht angefasst, keine neue Freischaltung.

### Kennung und Kurzbeschreibung

- Geprüfter Stand und Umgebung
- Erwartetes Verhalten und beobachtete Abweichung
- Reproduktion vor der Korrektur, Befehl und Ergebnis
- Ursache oder Grund für die Einstufung als bereits erfüllt
- Geänderte Dateien, Verhalten, Rückweg und verbleibende Grenze
- Gegenprobe mit demselben Befehl, Ergebnis und betroffene Folgeprüfungen
- Fehlende Nachweise und nächster ausführbarer Schritt

## Q10 · Ergebnisse der Routeränderungen

Für die Felder unten je Variante einen Beleg angeben. Bei ungewissem Ausgang Anzahl verändernder Befehle und zuletzt bestätigten Zustand festhalten.

| Vorgang | Rechte und Vorschau | Doppelauftrag | Abbruch vor Versand | Antwort verloren | Speicher und Reload | Endzustand und Rückweg |
|---|---|---|---|---|---|---|
| WLAN | vorhanden: nur Administratoren, Vorschau ohne Schreibbefehl; neu: überwachte Menge gleich Vorschau (`test_every_running_access_point_is_watched`) | „Einstellen“ doppelt gesendet wird einmal angenommen (`not_armed`), ein `wifi reload` hin, eines zurück | nichts geändert, Arbeitsordner weg; startendes WLAN: nach 12 bis 14 s Ablehnung `wifi_starting`, kein `uci`, kein `wifi` | „Vorbereiten“ verloren: kein zweites, nirgends „Einstellen“; „Einstellen“ verloren: nachgefragt, höchstens dreimal gesendet, einmal angenommen | Neustart von HA vorhanden; Neuladen eines Routers im Lauf: dieser „unklar“, der andere „alt“, nichts wiederholt | ohne Bestätigung geht der Router nach 2 s + 240 Runden selbst zurück; VM: „zurück“ nach 82 s, Gerät wieder angemeldet nach 116 s; `revert_failed` heißt „unklar“ |
| Firewall | vorhanden seit Q3 (`tests/test_firewall.py`): Vorschau zählt einmal | vorhanden: Doppeltipp | vorhanden | vorhanden: verlorener Befehl wird nachgefragt | vorhanden: Neustart beim Speichern „unklar“ | Wächter 1 s + 180 Runden; in Q10 nicht neu gemessen |
| Portfreigabe | vorhanden (`test_port_edit`: Administrator, Option, Prüfung) | neu: anlegen, löschen, zurückholen je genau einmal (`port_taken`, `gone`, `not_found`) | vorhanden: Ablehnung lässt nichts zurück | neu: ein Befehl, eine Regel; ohne Antwort und nicht geschehen: „nicht erreichbar“, 1 Befehl, kein Neuversuch | Schreibfehler: Q8; neu: Kopie überlebt Neuladen | unbestätigtes Löschen behält die Kopie, sie legt keine zweite Regel an; nach bestätigtem zweiten Löschen genau eine Kopie (im Hauptthread behoben) |
| VPN und Fernzugriff | vorhanden (`who_may_switch`); keine Vorschau, Anlegen ist ein Schritt | neu: ein Gerät, ein Befehl (`name_used`); entfernen einmal | vorhanden: Ablehnung des Routers lässt keinen Eintrag | neu: Eintrag bleibt, gleicher Name macht kein zweites Gerät, kein Schlüssel in Fehler und Log | Liste überlebt Neuladen; Abschalttermin: Q8 | unklarer Eintrag lässt sich entfernen, auch wenn er nie ankam |
| DHCP host | vorhanden: Administrator, Riegel `{"host"}`, Schalter ab Werk aus, Vorschau ohne Router-Befehl | neu: ein „apply“, ein Eintrag (`busy`) | vorhanden: Router lehnt ab; neu: Adresse inzwischen vergeben, `address_in_use`, kein Befehl | neu: „apply“ wird nachgefragt statt wiederholt; „confirm“ wiederholt, gespeichert einmal | neu: nach dem Ende wird nichts wiederholt; Neustart mittendrin vorhanden | vorhanden: „unklar“, wenn niemand sagt, wie es endete |
| Firmware | vorhanden: Administrator, persönliche Freigabe, Prüfung ändert nichts | neu: jeder Router genau ein Schreiben, Freigabe danach verbraucht | vorhanden: Stopp vor dem Schreiben des Abbilds | neu: verlorene Antwort ist kein zweites Schreiben | vorhanden: Neustart von HA beendet den Lauf, kein Befehl danach | neu: Router kommt nicht zurück: `not_back`, einmal geschrieben, Folgerouter unberührt; keine Rücknahme versprochen |

Alle Belege mit simulierten Routern, beim WLAN zusätzlich mit echten Shell-Befehlen gegen einen Router aus Dateien und in
der virtuellen Maschine (OpenWrt 25.12.7, QEMU). Am zusammengeführten Stand erneut gelaufen: 188 bestanden (Q10-Dateien,
`test_port_edit.py`, Q8-Dateien). Unbelegt: echte Funkmodule, Mesh über Funk, Radarkanal, Dauer einer Wächter-Runde auf
langsamen Routern.

## Q11 · Wartezeiten

| Bereich | Route und Zeitgrenze | Keine Antwort | Späte Antwort | Erneuter Versuch | Karte verlassen |
|---|---|---|---|---|---|
| Konfiguration | GET `openwrt_topology/config/*`; vorher keine Grenze, jetzt 90 s | vorher „wird geladen“ ohne Ende; jetzt nach 90 s Satz „braucht zu lange“, bis dahin kein zweiter Abruf (L1) | Antwort nach 85 s gilt, die Grenze meldet sich danach nicht (L2) | „Erneut versuchen“ sendet neu; eine klare Antwort (503) ersetzt den Satz durch „Der Configuration Manager ist noch nicht bereit.“ (L1) | späte Antwort zeigt nichts, kein weiterer Abruf in 120 s (L3) |
| WLAN-Analyse | GET `openwrt_router/enterprise/wifi/*`; vorher keine, jetzt 90 s | vorher: jede Minute ein weiterer Abruf neben dem offenen, nie eine Meldung; jetzt ein Abruf, nach 90 s der Satz (L1) | gilt (L2) | sendet neu; 503 zeigt „WiFi Intelligence ist nicht verfügbar …“ (L1) | wie oben (L3) |
| Zeitreise | GET `openwrt_router/enterprise/timemachine/*`; vorher keine, jetzt 90 s | vorher: „Zeitleiste wird geladen …“ ohne Ende, alle 60 s ein weiterer Abruf, der den Fehler des ersten verwarf; jetzt kein Abruf daneben, nach 90 s der Satz (L1). Gilt für Zeitleiste, Sitzungen und Zustand | gilt (L2) | sendet neu, der Satz verschwindet mit der Antwort (L1) | wie oben (L3) |
| Traffic | GET `openwrt_topology/traffic/*`; vorher keine, jetzt 90 s | wie WLAN-Analyse (gleicher Takt-Baustein `usePolled`) (L1) | gilt (L2) | sendet neu; 503 zeigt „Traffic Analytics ist nicht verfügbar …“ (L1) | wie oben (L3) |
| Diagnose | GET `openwrt_topology/diagnostics/*`; vorher keine, jetzt 90 s | vorher „wird geladen“ ohne Ende; jetzt nach 90 s der Satz (L1) | gilt (L2) | sendet neu; 503 zeigt „Die Netzwerkdiagnose läuft nicht.“ (L1) | wie oben (L3) |
| Security | GET `openwrt_topology/security/*`; vorher keine, jetzt 90 s | wie Diagnose (L1) | gilt (L2) | sendet neu; 503 zeigt „Das Security Center läuft nicht.“ (L1) | wie oben (L3) |
| Internet-Protokoll | GET `openwrt_topology/internet_log` über `hass.callApi`; vorher keine, jetzt 90 s | vorher Warten ohne Ende; jetzt nach 90 s „Das Protokoll konnte nicht geladen werden.“ mit „Erneut versuchen“, kein zweiter Abruf (L1) | im Panel-Test der Grenze geprüft (`internetlog.test.mjs`) | sendet neu (L1) | Karte in „Einfach“, beim Zuklappen hängt nichts nach (kein eigener Ablauf) |

Belege: `tests/browser/lesewege.test.mjs` (L1 bis L3, vorher 7 von 19 rot), `src/brand/enterpriseReads.test.mjs` (23),
`src/internetlog/internetlog.test.mjs` (13). Bericht: `/mnt/project-files/qualitaet/q8-q14/q11/bericht.md`.

## Q12 · Restzahlen je Modul

| Modul | Zyklen | Tasks | Timer | Listener oder Empfänger | Spätere Aufrufe | Zweiter Router |
|---|---|---|---|---|---|---|
| Configuration Manager | 20, dazu 120 im langen Lauf | 0 nach jeder Runde (Spitze 1) | 1 gemeinsamer, 0 nach dem letzten Entladen | je Router 2, 0 beim entladenen | 0 an Provider und Router | behält Listener, Eintrag und Proben; 0 zusätzliche Aufrufe |
| Router-Protokoll | 20, dazu 20 Neustarts | 0 | 1, bleibt bis zum Ende von Home Assistant (so gebaut) | 1 Stopp-Listener, 1 Log-Handler, 1 UDP-Empfänger bleiben bis zum Ende; 0 Zulieferer | 0 Router-Aufrufe; Zeilen eines späten Polls werden noch aufgenommen | 1 Zulieferer bleibt |
| Selbstheilung | 20 | 0 | 0 (1 Tick je Engine, alle abgemeldet) | 0 | 0, kein neuer Datensatz | 1 Engine, 1 Listener, 1 Tick, 1 Eintrag |
| WLAN-Automatik | 20 Nächte | 0 | 1 Nacht-Timer, einmal je Home Assistant | — | 0 Schreiber, 0 Router-Aufrufe; je Nacht ein Eintrag „unvollständig“ (Liste bei 20 gedeckelt) | unverändert |
| Nachtruhe | 20 in der Nacht, 1 am Morgen | 0 Arbeiter | 1 Minuten-Timer, einmal je Home Assistant | 0 beim entladenen Router | 0 Schreibbefehle; ein schon gesendeter Befehl läuft zu Ende | 2 Listener bleiben |

Gemessen mit `scripts/test.sh tests/test_unload_counts_q12.py tests/test_unload_counts_engines_q12.py -q -s` (Python 3.14.6,
Home Assistant 2026.12.4), am zusammengeführten Stand mit den Nachbardateien erneut gelaufen: 192 bestanden. Vier
Beobachtungen ohne Änderung, alle niedrig: Protokoll behält Timer, Handler und UDP-Empfänger bis zum Ende von Home
Assistant; Zeilen eines späten Polls werden noch aufgenommen; die Kanalwahl speichert ohne geladenen Router jede Nacht
„unvollständig“; die Nachtruhe bricht einen schon gesendeten Schaltbefehl nicht ab und bittet danach einmal um einen Poll.

## Q13 und Q14 · Vergleichbare Nachweise

Die Tabelle je nach verfügbarer Version ergänzen. Fehlende Werte bleiben leer oder ausdrücklich offen. Keine Nullen für eine nicht ausgeführte Prüfung angeben.

| Prüfung | SHA und Versionen | Bestanden | Fehler | Skips | Warnungen | Beleg oder Hindernis |
|---|---|---|---|---|---|---|
| Python 3.13 · ältere HA-Reihe | 04c6004d + zusammengeführter Arbeitsstand; Python 3.13.18, HA 2026.2.3 | 18 063 | 1 | 20 | 5 | `q14/voll313.txt`; rot nur `test_sendto_ipv6_non_loopback_is_refused` (Container ohne IPv6) |
| HA exakt an der Untergrenze | 04c6004d + Q13-Patch allein; Python 3.13, HA 2026.2.0 | 17 725 | 1 | nicht notiert | nicht notiert | Lauf des Q13-Threads (`q13/bericht.md`); am Endstand nicht wiederholt |
| Python 3.14 · Stable | 04c6004d + zusammengeführter Arbeitsstand; Python 3.14.6, HA 2026.12.4, pytest 9.2.0 | 18 078 | 1 | 5 | 8 | `q14/voll314.txt`; rot nur der IPv6-Test. Der Lauf dauerte 15 statt 5 Minuten, Grund nicht untersucht |
| HA 2026.12.4 · Speicher | 04c6004d + zusammengeführter Arbeitsstand | 111 (Q8-Dateien), 59 (Q9) im vollen Lauf enthalten | 0 | 0 | — | `tests/test_timed_access_proven_q8.py`, `tests/test_log_durable_q9.py`, `tests/test_store_disk_full_router_edits.py` |
| HA 2027.1.0b0 · Speicher | 04c6004d + zusammengeführter Arbeitsstand; Python 3.14, HA 2027.1.0b0 | im vollen Beta-Lauf enthalten | 0 | 0 | — | `q14/vollbeta.txt` |
| Aktuelle HA-Beta | 04c6004d + zusammengeführter Arbeitsstand; Python 3.14, HA 2027.1.0b0 | 18 078 | 1 | 5 | 42 | `q14/vollbeta.txt`; rot nur der IPv6-Test |
| HA 2027.1.0 final | — | — | — | — | — | offen: am 31.12.2026 nicht auf PyPI |
| Zusatzfälle aus der Diagnose | 04c6004d + zusammengeführter Arbeitsstand; HA 2026.12.4 und 2027.1.0b0 | 10 und 10 | 0 | 0 | — | `q14/zusatz314.txt`, `q14/zusatzbeta.txt`; am Ausgang 8 von 8 rot in `test_stabilitaet.py` |
| Ruff und Formatierung | 04c6004d + zusammengeführter Arbeitsstand; ruff 0.17.3 | bestanden | 0 | — | — | `q14/lint.txt`; `git diff --check` und `--cached --check` ohne Befund |
| HA-Importe und Abkündigungen | 04c6004d + zusammengeführter Arbeitsstand; HA 2027.1.0b0 | 134 Namen geprüft | 0 fehlend | — | 0 veraltet | `q14/api-beta.txt` (`scripts/check_ha_api.py --log`) |
| TypeScript und Frontend | 04c6004d + zusammengeführter Arbeitsstand; Node v22.24.0 | 1443 | 0 | 0 | — | `scripts/test.sh frontend` (tsc ohne Fehler), Bau `q14/build.log`. Nicht mit Node 24 |
| Playwright und Dialoge | 04c6004d + zusammengeführter Arbeitsstand; gebaute Dateien | 79 | 0 | 0 | — | `q14/browser.txt`; Abtipp-Lauf „Experte“ vom Q11-Thread: 31 Bereiche, 2173 Eingaben, kein Befund (nur Deutsch, 1280 px) |
| Ausgelieferte Dateien DE/EN | 04c6004d + zusammengeführter Arbeitsstand; `_PANEL_VERSION 20270101-q8q14-1` | Exit 0 | 0 Funde | — | — | `q14/diagnose.txt`; am Ausgang Exit 1 mit zwei Funden |
| SNMP-Untergrenze | 04c6004d + Q13-Patch allein; pysnmp 7.1.22 | 52 | 0 | — | — | Lauf des Q13-Threads; am Endstand nicht wiederholt |
| MCP mit Abhängigkeit | 04c6004d + Q13-Patch allein | 54 | 0 | — | — | Lauf des Q13-Threads; am Endstand nicht wiederholt |
| HACS | — | — | — | — | — | offen: läuft nur auf GitHub |
| hassfest | — | — | — | — | — | offen: läuft nur auf GitHub |
| OpenWrt-VM | 04c6004d + Q8 + Q10; OpenWrt 25.12.7 in QEMU | 60 Prüfungen (WLAN-Passwort) | 0 | — | — | lokal vom Q10-Thread (`q10/vm-nachher-2.txt`). Skripte für Fernzugriff, DHCP, Firewall, Firmware, Router ersetzen und rpcd-Plugin nicht neu gelaufen (Shell unverändert); Workflow auf GitHub offen |
| Release-Simulation | 04c6004d + Q13; im vollen Lauf des Endstands enthalten | 136 | 0 | — | — | `tests/test_release_gate_q13.py`; in GitHub noch nie gelaufen |
| GitHub-Läufe des Zielstands | — | — | — | — | — | offen: nichts gepusht, Push braucht das Ja des Nutzers |

## Praxisabnahme

Alle Praxisfälle sind für einen späteren freigegebenen Termin vorgesehen. Den schriftlichen Ablauf und die reale Durchführung getrennt markieren.

| Fall | Ablauf vorbereitet | Durchführung | Nachweis oder Hindernis |
|---|---|---|---|
| P1 · 24 Stunden rpcd | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), [Messvorlage](Praxis-24h.csv) |
| P2 · Protokoll nach Tag 1 | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), kein Termin freigegeben |
| P3 · Protokoll nach Tag 7 | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), kein Termin freigegeben |
| P4 · Installation und Update | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), kein Termin freigegeben |
| P5 · Bedienung und Hilfsmittel | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), kein Termin freigegeben |
| P6 · Firewall und WLAN | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), kein Termin freigegeben |
| P7 · Ausfall und Wiederkehr | belegt | ausstehend | [Praxisplan](../2027-01-01-praxisabnahme.md), kein Termin freigegeben |

## Entscheidungen

| Entscheidung | Bewertung | Beleg, Vorbehalt und nächste Aktion |
|---|---|---|
| Lokal korrigiert je Paket | Q8 ja · Q9 ja · Q10 ja · Q11 ja · Q12 ja · Q13 ja (lokal) | Je Paket Reproduktion, Regressionstest und Gegenprobe, siehe Abschlussbericht Abschnitt 3. Vorbehalt Q13: der neue Release-Ablauf ist in GitHub noch nie gelaufen |
| Gezielter Patch vertretbar | ja, mit Vorbehalt | Voraussetzung: Commit auf einen Branch, Pull-Request, alle GitHub-Läufe grün (Tests 3.13 und 3.14, Untergrenze, Browser, hassfest, HACS, OpenWrt-VM, Beta). Kein offener kritischer Fall. Nächste Aktion: Ja des Nutzers für Commit und Push |
| Qualitätsphase abgeschlossen | nein | Es fehlen: GitHub-Läufe des Zielstands, Home Assistant 2027.1.0 final, alle sieben Praxisfälle P1 bis P7, die Entscheidungen des Nutzers zu den drei Wahlpunkten |
