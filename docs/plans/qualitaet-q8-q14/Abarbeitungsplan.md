# OpenWrt Router für Home Assistant – Abarbeitungsplan für Claude Code

**Qualitätsphase Q8 bis Q14 · Stand der Planung 31.12.2026**

Projekt [magicx78/ha-openwrt-router](https://github.com/magicx78/ha-openwrt-router) · Referenz [v1.86.2 · 04c6004d](https://github.com/magicx78/ha-openwrt-router/tree/04c6004d8838d3d234606238b6570e5e3e787521)

**Erstes Ziel**

Wenn Home Assistant den Abschalttermin eines zeitlich begrenzten Zugangs nicht speichern kann, darf die Integration keinen Befehl zum Öffnen senden. Danach muss ein Widerruf von Aufzeichnung oder KI-Zugriff sofort wirken. Die Oberfläche muss zuverlässig anzeigen, ob die Änderung einen Neustart übersteht.

## Einstieg mit Claude Code

Der gesamte Auftrag liegt im Ordner `docs/plans/qualitaet-q8-q14`. Öffne Claude Code im Projektordner und verwende den kurzen [Startauftrag](README.md) oder den [vollständigen Startprompt](Startprompt.txt). In einer späteren Sitzung hilft der [Fortsetzungsprompt](Weiterarbeiten.txt).

## Auftrag und Reihenfolge

Ab hier richtet sich der Plan an Claude Code. Arbeite auch über mehrere Sitzungen mit derselben [Fortschrittsdatei](Fortschritt.md). Der [Diagnosebericht](Pruefpaket/Diagnosebericht.md) und die [Messwerte](Pruefpaket/Messwerte.txt) dokumentieren den alten Stand. Die belegten Korrekturen aus Q1 bis Q7 dienen als Regressionsschutz. Prüfe jede Annahme erneut am tatsächlichen Arbeitsstand.

| Reihenfolge | Arbeitspaket | Wann ist der Schritt abgenommen? |
|---|---|---|
| [S0](#s0) | Stand und Fehlerbild sichern | Versionen, Änderungen und reproduzierbare Ausgangsfälle sind festgehalten. |
| [Q8](#q8) | Befristete Zugänge und Speicherung | Kein Öffnen ohne bestätigten Termin. Eine abgewiesene Verlängerung verliert den alten Schutz nicht. |
| [Q9](#q9) | Widerruf, Aufzeichnung, Löschung | Zustimmung, laufender Zustand und Speicherung sind unterscheidbar. Drei Fehler nach Datenverlust sind geprüft. |
| [Q10](#q10) | WLAN und weitere Routeränderungen | Startendes WLAN ist abgedeckt. Bei ausbleibender Antwort bleibt der Zustand je Router nachvollziehbar. |
| [Q11](#q11) | Panel und Bedienung | Die aktuelle Liste bleibt sichtbar. Ein unbestätigter Auftrag führt zu keiner blinden Wiederholung. |
| [Q12](#q12) | Entladen und Dauerbetrieb | Nach Entladen und erneutem Laden wachsen Aufgaben, Timer und Listener nicht an. |
| [Q13](#q13) | Kompatibilität und Auslieferung | Die Freigabe hängt von den erforderlichen Prüfungen genau des auszuliefernden Commits ab. |
| [Q14](#q14) | Gesamtprüfung und Praxisabnahme | Softwarestand, CI und echte Anlage sind getrennt bewertet. Für offene Tests existiert ein durchführbarer Ablauf. |

**Priorität bei knapper Zeit**

Zuerst Q8 und Q9.1–Q9.2, danach den WLAN-Rückweg Q10.1–Q10.3. Schließe auch Q13 vor jeder Empfehlung zur Veröffentlichung ab. Bei einem dringenden Korrekturstand die dafür benötigten Prüfungen aus Q13 und Q14 vorziehen. Die übrigen Arbeiten bleiben sichtbar und werden anschließend fortgesetzt.

### Grenzen für die gesamte Bearbeitung

- Arbeite lokal im vorhandenen Projekt. Erhalte bestehende Änderungen und die Zuordnung zum Nutzer. Kein Verwerfen, automatisches Zwischenlagern, erzwungener Branchwechsel oder Umschreiben der Historie. Halte die Änderungen je Ursache getrennt prüfbar. Erstelle Commits nur auf ausdrücklichen Auftrag.
- Verwende synthetische Daten, Test-Doubles, temporäre HA-Verzeichnisse und isolierte Testumgebungen. Keine Verbindung zu einer echten Anlage, keine produktiven Dateien oder Zugangsdaten, keine externen KI-Aufrufe. Keine vollständige Festplatte erzeugen. Simuliere den Schreibfehler am Testschreiber.
- Keine neuen Funktionen und keine pauschalen Umstellungen von Abhängigkeiten, Speicherformaten oder Architektur. Bestehende IDs, Optionen, Standardwerte, Berechtigungen und Schnittstellen erhalten. Nötige Fehlerzustände möglichst kompatibel ergänzen. Änderungen an gespeicherten Daten brauchen einen Lesetest für alte Bestände und einen beschriebenen Rückweg.
- DHCP bleibt auf den bisher freigegebenen Bereich `host` begrenzt. Internet-Pause, Router-Ersatz, weitere DHCP-Funktionen und die allgemeinen Schreib- und Automatikschalter der Selbstheilung bleiben gesperrt. Keine zusätzlichen Testgeräte freischalten. Bestehende Freigaben nicht stillschweigend ändern.
- Beachte `CLAUDE.md`. HTTP und SSH zum Router laufen über `api.py`, SNMP über `snmp_api.py` und Wecksignale über `wake.py`. Keine neuen Netzwerkwege aus Entitäten oder Anzeigeelementen. Abfragetakt und Aufrufzahlen für reine Anzeigen erhalten.
- Kein Push, PR, Merge, Tag, Release, Versionssprung der Integration, manuell ausgelöster Workflow, Issue-Abschluss oder Deployment. Ein Push auf `main` kann eine Veröffentlichung auslösen. Lokale Änderungen an den Workflow-Dateien gehören zu Q13.
- Testprotokolle enthalten nur synthetische Daten oder Summen. Keine echten Adressen, Gerätenamen, Kennungen, WLAN-Namen, Rohprotokolle, Schlüssel oder Tokens in Bericht, Dateien oder Screenshots.

### Arbeitsweise je Teilauftrag

1. Formuliere den erwarteten Zustand und die beobachtbare Folge. Lies die betroffenen Aufrufer, Speicherwege, Tests und Dokumentation.
2. Führe zuerst den kleinsten aussagekräftigen Test aus. Fehlt er, schreibe ihn. Halte vor jeder Korrektur fest, welcher Nachweis scheitert und weshalb. Ein Importfehler, eine fehlende Fixture oder ein Browserstartfehler belegt keinen Produktfehler.
3. Ist der Fall bereits gelöst, belege ihn mit einem passenden Test. Ergänze fehlenden Regressionsschutz. Vermeide Umbauten ohne nachgewiesenen Nutzen.
4. Korrigiere die Ursache im kleinsten sinnvollen Umfang. Führe denselben Fall, eine Erfolgskontrolle, die Gegenfälle und anschließend die betroffenen Projekttests aus. Bei Zeitverhalten kontrollierte Uhr, Ereignisse und Barrieren verwenden. Keine Tests durch längere Wartezeiten oder pauschale Fehlerfilter grün stellen.
5. Prüfe Diff, neu angelegte Dateien und Dokumentation. Zeige vor allem bei Schreiboperationen die Anzahl und Reihenfolge der Befehle, den tatsächlichen Testzustand und die Rückmeldung an den Nutzer.
6. Aktualisiere `Fortschritt.md` mit Kennung, Dateien, Befehlen, Ergebnis, Rest und nächster Aktion. Melde kurz den Stand und gehe eigenständig weiter. Fehlt eine Voraussetzung, markiere nur den abhängigen Schritt als blockiert. Bearbeite alle übrigen lokalen Schritte.
7. Bei Unterbrechung zuerst einen wiederaufnehmbaren Stand sichern. Zu Beginn der nächsten Sitzung den letzten Test und den Arbeitsbaum prüfen. Ein früheres Ergebnis gilt nur für den damals geprüften Code.

<a id="s0"></a>

## S0 · Den tatsächlichen Ausgangsstand sichern

### S0.1 · Inventar und Arbeitsumgebung

```bash
git status --short --branch
git rev-parse HEAD
git log -5 --oneline
git diff --stat
git diff --cached --stat
git show HEAD:custom_components/openwrt_router/manifest.json
cat custom_components/openwrt_router/manifest.json
cat hacs.json
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh info
node --version
```

- Repository und Branch prüfen. Den langen SHA, die geladene Version und vorhandene lokale Änderungen im Arbeitsprotokoll notieren. Bei neueren Ständen ausschließlich am aktuellen Code arbeiten. Die Referenz dient dem Vergleich. Nur lesend verfügbare CI-Läufe der passenden Revision zuordnen.
- Lies lokale Anweisungen, insbesondere `CLAUDE.md`, `Anweisungs.md`, `TODO.md`, `CHANGELOG.md`, `docs/TODO-ARCHIV.md`, `docs/plans/2026-12-31-qualitaetsphase-abschluss.md` und die betroffenen Workflows. Historische Release-Vorschläge sind kein aktueller Auftrag.
- Nutze `scripts/test.sh` und `scripts/test-env.sh`. Keine eigene virtuelle Umgebung, kein `pip install` und kein `npm ci` im Worktree. Zusätzliche HA-Versionen in einer getrennten, dafür vorgesehenen Umgebung nach `ha-compat.yaml` prüfen. Die gemeinsam genutzte Umgebung nicht auf eine Beta umstellen.
- Halte die tatsächlich geladenen Versionen fest. `scripts/test.sh info` allein kann bei einer frischen Umgebung unvollständig sein.

```bash
PY_HA="$(HA_OPENWRT_TEST_PY=3.14 scripts/test-env.sh python)"
"$PY_HA" -c 'import sys, importlib.metadata as m; print(sys.version, m.version("homeassistant"))'
```

### S0.2 · Die Zusatzfälle einzeln nachstellen

Lies [Pruefpaket/Liesmich.md](Pruefpaket/Liesmich.md). Die Zusatzfälle im Unterordner `Pruefpaket` bleiben als Referenz außerhalb der regulären Testsuite erhalten. Übernimm fachliche Fälle in die regulären Tests, sodass die spätere CI ohne diesen Ordner auskommt. Ist das Paket nicht verfügbar, erstelle gleichwertige Fälle aus Q8 bis Q12 und kennzeichne den Unterschied.

Aus dem Projektstamm in Bash ausführen. Passe den Paketpfad an, falls der Ordner anders liegt. Wenn das Prüfpaket fehlt, verwende stattdessen die entsprechenden lokal erstellten Projekttests. Die Befehle einzeln auswerten. Ein fehlschlagender Fall darf die anderen Ausgangsprüfungen nicht verhindern.

```bash
PAKET="$PWD/docs/plans/qualitaet-q8-q14"
P="$PAKET/Pruefpaket"
probe_python() {
  PYTHONPATH="$PWD/tests:$PWD" HA_OPENWRT_TEST_PY=3.14 \
    scripts/test.sh -c pytest.ini -p conftest "$@" -q -s --tb=short
}
probe_python "$P/test_stabilitaet.py::test_time_limit_survives_write_error_and_reload"
probe_python "$P/test_stabilitaet.py"
probe_python "$P/test_zwanzig.py"
node "$P/panel-diagnose.cjs"
```

Für die Panelprobe müssen Node 24, das passende Playwright mit Chromium und dessen Modulpfad für das separate Skript verfügbar sein. Prüfe zuerst die ausgelieferten Dateien in `frontend/dist`. Ein Neubau gehört erst zur Gegenprüfung. Für die damalige Vergleichsmessung wurde Playwright 1.63.0 verwendet.

| Prüffall | Referenz v1.86.2 | Auftrag |
|---|---|---|
| `test_time_limit_survives_write_error_and_reload` | Auf HA 2026.12.4 war der Schalter an und das Ende nach Neuladen weg. Auf 2027.1.0b0 wurde abgelehnt. | Q8.1 |
| `test_revocation_feedback_survives_write_error`, zwei Varianten | Stiller Fehler und Ausnahme führten jeweils zu unzureichender Rückmeldung. | Q9.1 |
| `test_real_store_after_disabled_log_option`, zwei Varianten | HTTP 200 für Abschaltung. `assistant` bzw. `enabled` stand nach erneutem Laden wieder auf an. | Q9.1–2 |
| `test_forget_after_loss_of_settings` | Alte Kennung blieb ohne Warnung erhalten. | Q9.3 |
| `test_day_cap_after_restart` | Mit Testgrenze fünf wurden sieben normale Einträge gespeichert. | Q9.4 |
| `test_replay_if_cursor_write_lost` | Eine Meldung erschien zweimal. | Q9.5 |
| `panel-diagnose.cjs` | Deutsche Mobilansicht zeigte die ältere Liste und riet nach HTTP 504 zum Wiederholen. | Q11.1–2 |
| `test_zwanzig.py` | Je 20 Zyklen Neuladen und Entladen bestanden für den Configuration Manager. | Q12 |

Die acht Python-Fälle in `test_stabilitaet.py` umfassen mehrere Varianten derselben Ursache. Damals scheiterten acht auf Stable und sieben auf Beta. Eine neuere HA-Version kann sich anders verhalten. Das Neuanlegen eines Speicherobjekts ist ein engerer Test als ein vollständiger HA-Neustart. Halte diese Nachweise auseinander.

<a id="q8"></a>

## Q8 · Befristete Zugänge auch bei Speicherfehlern absichern

**Risiko**

Bei `openwrt_router.open_for` verwaltet Home Assistant den Abschaltzeitpunkt. Der Router selbst kennt ihn nicht. Eine Bestätigung durch den Arbeitsspeicher reicht deshalb nicht. Auch nach erfolgreicher Speicherung kann eine längere HA-Störung das Abschalten verzögern. Diesen Betriebsgrenzfall in `docs/remote-access.md` klar benennen.

**Einstieg**

Die Python-Pfade in Q8 bis Q12 beginnen in `custom_components/openwrt_router/`. Verfolge `remote_entities.py` → `_TimedSwitch.async_open_for` → `remote_timer.py` → `RemoteTimers.async_set_end` → `store_guard.py` → `async_save_surely`. Vergleiche `heal_store.py` mit `_async_write_and_verify` und `_rearm`. Prüfe, welche Teile des Verfahrens hier tatsächlich übertragbar sind.

### Q8.1 · Einen aussagekräftigen Regressionstest schaffen

- Verwende einen ausgeschalteten simulierten VPN-Schalter, den echten HA-Store und ein temporäres Verzeichnis. Prüfe als Gegenstück eine zeitlich aktivierte Portfreigabe. Zähle verändernde Aufrufe separat von reinen Leseaufrufen.
- Simuliere sowohl einen Fehler im tatsächlichen Dateischreiber als auch einen Store, der ohne Speicherung normal zurückkehrt. Erfasse, ob der betreffende Testpfad wirklich getroffen wurde.
- Prüfe bei fehlender Speicherung **null Öffnungsbefehle**, unveränderten Schalter, keinen fiktiven Termin in der Anzeige und eine verständliche Fehlermeldung. Ein ausgeschalteter Schalter nach einem Öffnungs- und Schließvorgang würde den Test sonst irrtümlich bestehen.
- In `tests/test_store_disk_full_router_edits.py` beschreibt `test_the_real_store_decides_whether_an_end_can_be_refused` bisher zwei Ergebnisse je nach HA-Version. Trenne den Test des HA-Verhaltens vom Sicherheitsziel der Integration. Für die Integration muss das Ziel auf beiden Wegen gleich sein.

### Q8.2 · Den tatsächlichen Speicherinhalt verifizieren

1. Prüfe, ob die beabsichtigte Änderung mit dem richtigen Schalter, Endzeitpunkt und allen übrigen noch gültigen Einträgen aus der dauerhaften Ablage wieder eingelesen werden kann. Eine alte, unpassende Datei darf keinen Erfolg vortäuschen. Prüfe auch das Verhalten während HA stoppt.
2. Führe Dateizugriffe außerhalb des Event-Loops aus. Nutze das vorhandene HA-Speicherformat und bewahre die Dateirechte. Begrenze die Prüfung auf Einträge, deren Bestätigung tatsächlich vor einer Aktion erforderlich ist.
3. Behandle getrennt den abgelehnten Schreibversuch, ein fehlendes oder abweichendes Ergebnis und eine unklare Rücklesung nach einem eventuell erfolgreichen Schreiben. In allen drei Fällen keine Freigabe erteilen. Halte den alten wirksamen Zustand so weit wie möglich aufrecht und mache eine verbleibende Unklarheit sichtbar.
4. Bei einer Verlängerung den bisherigen Abschaltplan beibehalten, bis die neue Frist nachgewiesen ist. Prüfe den Fall „Datei geschrieben, Lesen schlägt fehl“ eigens. Wenn der alte Zustand auf der Platte nicht sicher wiederhergestellt werden kann, darf der Bericht kein garantiertes altes Ende nach Neustart versprechen.
5. Kontrolliere, dass ein bei HA-Stopp vorgemerkter Schreibvorgang oder eine spätere Wiederholung keinen verworfenen Zustand zurückbringt. Beachte `async_save_or_later` und die bisherige Verzögerung von 60 Sekunden.

### Q8.3 · Parallelität, Ablauf und Wiederanlauf prüfen

| Fall | Verlangter Nachweis |
|---|---|
| Gültiges erstmaliges Öffnen | Genau ein Öffnungsbefehl nach bestätigter Speicherung. Das Ende stimmt auch nach erneutem Laden. |
| Platte voll, Schreibfehler, stille Ablehnung, leerer oder veralteter Inhalt | Null Öffnungsbefehle, keine erfolgreiche Anzeige. |
| Verlängerung scheitert vor dem Schreiben | Altes Ende bleibt im Speicher, in der Datei und beim eingeplanten Schließen wirksam. |
| Zwei Aufträge für denselben Schalter | Eindeutige Reihenfolge. Eine alte Antwort oder ein alter Timer überschreibt keinen neueren Auftrag. |
| Zwei unterschiedliche Schalter oder Router | Der gemeinsame Store enthält beide gültigen Termine. Fehler bei A entfernt keinen Termin von B. |
| Manuelles Schalten, Terminablauf und Neuladen überschneiden sich | Kein alter Rückruf schaltet einen späteren gültigen Auftrag unbeabsichtigt aus. Keine hängende Sperre. |
| Termin bei Rückkehr bereits abgelaufen | Beim Wiederanmelden schließen. Bei Unerreichbarkeit den bestehenden kontrollierten Schließversuch und Reparaturhinweis erhalten. |
| Router hat den Auftrag eventuell ausgeführt, Antwort fehlt | Kein automatisches zweites Öffnen. Abschaltschutz erhalten, Status als unklar melden. |
| Speicher erholt sich | Nur ein neuer bewusster Öffnungsauftrag darf den Vorgang auslösen. Keine verspätete automatische Öffnung. |

Nutze bei parallelen Fällen gezielt steuerbare Unterbrechungen zwischen Speichern, Prüfen und Schalten. Warte nicht mit einer globalen Speichersperre auf Netzwerkantworten. Eine dauerhaft verweigerte Abschaltung wegen Speicherproblemen wäre ebenfalls ein Fehler.

### Q8.4 · Portfreigaben und VPN-Geräte untersuchen

- Suche alle Nutzer von `async_save_surely`. Prüfe in `port_edit.py` die Sicherung vor dem Entfernen, die zeitlich befristete Freigabe und das Wiederherstellen. Prüfe in `vpn_devices.py` das Anlegen eines Geräts. Hier war der gemeinsame Speicherweg ein Hinweis. Belege die Auswirkung für jeden Vorgang einzeln.
- **Vor dem Eingriff** muss eine erforderliche Rückholkopie oder Zuordnung bestätigt sein. Bei Fehler den Router unverändert lassen. **Nach bestätigtem Eingriff** gilt die Antwort des Routers. Eine fehlende lokale Speicherung getrennt melden, höchstens den lokalen Zustand nachschreiben und dabei neuere Änderungen berücksichtigen.
- Bestehende Wege für manuelles Schließen, sichere Rücknahme und `async_save_quietly` für Verlaufsdaten gesondert absichern. Ein Ausfall der Verlaufsdaten darf einen laufenden Rückweg nicht stoppen.

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_store_disk_full_router_edits.py tests/test_store_write_fails.py tests/test_remote_access.py tests/test_remote_time_and_visits.py tests/test_port_edit.py tests/test_vpn_devices.py tests/test_heal_store_v1530.py tests/test_heal_c2_executor.py -q -rs --tb=short
```

**Abnahme Q8**

Belege je Speichervariante die Reihenfolge der Befehle und den neu geladenen Termin. Wiederhole die kritischen Fälle unter beiden HA-Verhaltensweisen. Wenn nur ein Test-Doppel die zweite Variante abdeckt, bleibt der Nachweis mit der echten zweiten HA-Version offen. Keine neue Freischaltung der Selbstheilung.

<a id="q9"></a>

## Q9 · Widerruf, Aufzeichnung und Verlässlichkeit des Protokolls

**Einstieg**

Lies `docs/log.md`, `router_log_engine.py` mit `async_set`, `_async_flush` und `async_close`, `router_log_store.py`, `log_views.py` mit `LogSettingsView.post`, `llm_log.py` und `frontend/topology/src/log/LogSettingsPanel.tsx`. Unterscheide die laufenden Einstellungen, die gespeicherte Zustimmung, gepufferte Meldungen und den Lesefortschritt.

### Q9.1 · Widerruf und erneute Zustimmung

- Ausgangszustand mit aktivierter Option wirklich speichern, Objekt neu laden und Wirkung belegen. Danach bei durchgängig simuliertem Schreibfehler ausschalten, Antwort und Wirkung prüfen, entladen und erneut laden. Prüfe `assistant` und `enabled` einzeln. Ergänze `presence` als eigenen Gegenfall.
- `assistant=false` sperrt sofort beide Werkzeuge `log_summary` und `log_search`. Prüfe, dass ein parallel laufender Zugriff nach dem Widerruf keine neu freigegebenen Daten liefert. Getrennt `enabled=false` auf Stopp neuer Aufzeichnungen prüfen. Den dokumentierten Umgang mit vorhandenen Meldungen und getrennten Zustimmungen beibehalten.
- Halte die Abschaltung in der laufenden Sitzung auch bei Speicherfehler aufrecht. Aktiviere eine sensible Funktion bei erstmaliger oder erneuter Zustimmung erst nach erfolgreicher Speicherung. Lade bei ungültigen oder nicht vertrauenswürdigen Einstellungen keine positiven Freigaben.
- Untersuche konkurrierende Einstellungsänderungen, laufende Flushes, verzögerte Schreibvorgänge und einen Ausfall bis zum Entladen. Kein älterer Schreibversuch darf einen neueren Widerruf überschreiben.

### Q9.2 · API und Anzeige müssen dasselbe aussagen

| Zustand | API und Anzeige | Gegenprobe |
|---|---|---|
| Abschaltung bestätigt | Abschaltung als gespeichert melden. | Nach Neuladen weiterhin aus. |
| Abschaltung aktiv, Speichern gescheitert | Eindeutiger Fehlerstatus, laufender Wert und fehlende Bestätigung getrennt. Beispiel „Jetzt ausgeschaltet. Nach einem Neustart kann die Funktion wieder aktiv sein.“ | Hinweis bleibt beim erneuten Öffnen der Karte in der laufenden Sitzung sichtbar. |
| Speicher wieder verfügbar | Aktuell gültigen Wunsch kontrolliert speichern und prüfen. Keine alte Zustimmung übernehmen. | Hinweis erst nach verifizierter Speicherung entfernen. Neustart erneut simulieren. |
| Einschalten ohne Speicherung | Fehler und ausbleibende Aktivierung melden. | Kein Zugriff und keine neue Aufzeichnung durch die abgelehnte Änderung. |
| Aufzeichnung selbst gestört | Eigene Meldung für nicht gespeicherte Protokollzeilen. | Nicht mit dem Status einer Einstellung verwechseln. |

Nutze für eine nicht bestätigte Änderung einen passenden Fehlerstatus gemäß bestehender API und einen auswertbaren Grund. Prüfe auch den Client bei Fehlerantworten. Ein pauschaler Fehler, der im Panel die alte aktive Einstellung wiederherstellt, löst das Problem nicht. Übersetzungen sowie die gebauten Dateien nach Q11.5 im selben Änderungspaket mitführen.

**Physikalische Grenze**

Scheitert jeder dauerhafte Schreibversuch und endet der Prozess, kann eine alte gültige Datei allein einen späteren Widerruf nicht belegen. Diese Einschränkung klar dokumentieren. Belege, welche Zustände nach Entladen, nach Absturz und nach erfolgreichem Nachspeichern erkennbar sind. Wenn ein unbemerkter Wiederbeginn weiterhin möglich ist, als offenes Risiko ausweisen und eine gezielte Entscheidung darüber vorbereiten.

### Q9.3 · Verlust der Zuordnung vor einer Löschung

1. Erzeuge zwei Router und mehrere synthetische Geräte, speichere Daten. Entferne nur innerhalb der Test-Fixture den Einstellungsbestand. Prüfe zusätzlich einen beschädigten Bestand.
2. Erkenne vorhandene Altbestände ohne verlässliche Zuordnung auch beim zweiten Laden. Eine Löschung mit null Treffern darf keine vollständige Entfernung suggerieren. Unterscheide „keine Treffer“ von „Vollständigkeit nicht prüfbar“.
3. Mache die Grenze in API und Panel erkennbar. Keine Rekonstruktion aus Klardaten, keine automatische Gesamtlöschung. Prüfe eine weiterhin mögliche gezielte Löschung aktueller Einträge, die Unversehrtheit anderer Geräte und den Umgang mit UDP-Puffern.

### Q9.4 · Tagesgrenze über Neustarts erhalten

- Kontrolliere fünf normale Einträge, einen weiteren oberhalb der Testgrenze, einen Neustart und zwei weitere Meldungen am gleichen UTC-Tag. Erwartet bleiben fünf normale Zeilen sowie die dokumentierte Information zur Begrenzung.
- Prüfe zwei Router, ein zweites Neuladen, den UTC-Tageswechsel, Warnungen und den Umgang mit zusammengefassten Wiederholungen. Begrenze Aufwand beim Start und in der Abfrage. Kein vollständiges Einlesen aller historischen Dateien bei jedem Poll.
- Produktionsgrenze von 10.000 gewöhnlichen Einträgen je Router und UTC-Tag beibehalten. Alte Speicherstände ohne neuen Zähler müssen definiert behandelt werden.

### Q9.5 · Wiederholtes Einlesen nach Abbruch

- Unterbreche vor dem Schreiben, nach dem Speichern der Zeilen und vor dem Sichern der Leseposition. Wiederhole den letzten Abschnitt nach erneutem Laden. Prüfe die Datei, die Seite, Zähler und CSV auf Duplikate oder Verlust.
- Dieselbe Quellmeldung darf genau einmal zählen. Tatsächlich verschiedene, gleichlautende Meldungen müssen nach der bestehenden Zehn-Minuten-Regel korrekt gezählt werden. Prüfe Neustart des Routers mit erneut verwendeten IDs, dieselbe Meldung auf zwei Routern und die Lückenfüllung über UDP.
- Verhindere, dass eine vorgezogene Leseposition noch ungeschriebene Zeilen überspringt. Begrenze zusätzliche Metadaten und berücksichtige die Löschfristen. Keine neuen personenbezogenen Rohdaten zur Erkennung ablegen.

### Q9.6 · Bestehende Datenschutzregeln erneut prüfen

Mit kontrollierter Uhr je Datenklasse unmittelbar vor und nach 7, 14, 30 und 90 Tagen prüfen. UTC-Tagesgrenzen und stündliche Bereinigung berücksichtigen. Nach Bereinigung die 50-MB-Grenze, Reihenfolge beim Entfernen, Dateirechte 0600 und Verzeichnisse 0700 testen. Prüfe Admin und Nicht-Admin über Seite, Suche, Export und KI. Prüfe beide KI-Zugänge und beachte ihre unterschiedlichen Regeln für unbekannte Texte und Ausgaben. Keine neuen Klartextkennungen, keine vollständigen IPv6-Geräteadressen. Ältere Dateien separat bewerten. Eine Verbesserung bei neuen Daten beweist keine rückwirkende Bereinigung.

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_log_privacy_q5.py tests/test_router_log_engine.py tests/test_router_log_store.py tests/test_router_log_model.py tests/test_log_panel_texts.py tests/test_store_disk_full_housekeeping.py tests/test_view_rights_contract.py tests/test_llm_api.py tests/test_llm_tools.py tests/test_conftest_udp_guard.py -q -rs --tb=short
```

**Abnahme Q9**

Alle sieben betreffenden Zusatzfälle erneut ausführen und um positive Aussagen zur Wirkung ergänzen. Ein HTTP-Fehler allein belegt weder wirksame Sperrung noch einen verständlichen Hinweis. Pro Fall Ergebnis für laufende Sitzung, Neuladen bei Störung und Erholung protokollieren.

<a id="q10"></a>

## Q10 · WLAN-Rücknahme und weitere Schreibvorgänge

**Befundart**

Der Fall eines gerade startenden WLANs neben einem Mesh ist in `TODO.md` als VM-Beobachtung des Projekts dokumentiert. Die eigene Nachprüfung hat den relevanten Codepfad identifiziert. Für den aktuellen Stand fehlt eine unabhängige VM-Gegenprobe.

### Q10.1 · Ausgangszustand der betroffenen WLANs bestimmen

Lies `docs/wifi-password.md`, `wifi_pass_model.py`, `wifi_pass_engine.py` und `wifi_pass_shell.py`. In `arm_command` prüfen, wie die überwachten Abschnitte in `$W/up` gelangen. Vergleiche die erwarteten aktiven Netze mit den tatsächlich überwachten Netzen vor dem ersten verändernden Schritt.

| Ausgangslage | Erwünschtes Verhalten |
|---|---|
| Alle betroffenen aktiven Netze sind bereit | Vorschau stimmt mit der vom Rückweg überwachten Menge überein. |
| Ein aktiviertes WLAN startet noch | Begrenzt auf einen belastbaren Zustand warten oder mit verständlichem Grund vor dem Ändern abbrechen. |
| Absichtlich ausgeschaltetes WLAN oder Radio | Ausgeschaltet belassen. Keine Aktivierung durch die Rücknahme. |
| DFS-Prüfung auf einem Radarkanal | Übergangszustand korrekt erkennen. Eine vorgeschriebene Wartephase ist kein Nachweis für bereits laufenden Funk. |
| Mesh oder WDS auf demselben Funkteil | Verbindungen und betroffene APs getrennt bewerten. Keine Änderung allein wegen gemeinsamer Hardware. |
| Ein Abschnitt nicht eindeutig zuordenbar, ein Router unerreichbar | Betroffene Ziele vorab nennen. Keine unbemerkte Teilumsetzung. |

Ergänze einen reproduzierbaren Test für einen Zustand, der während der Vorbereitung wechselt. Prüfe den Übergang sowohl zu „bereit“ als auch zu „weiterhin unklar“. Der Abbruch muss vorbereitete Ressourcen bereinigen. Passwörter ausschließlich über den vorgesehenen Eingabekanal verarbeiten.

### Q10.2 · Abbruch und Rückweg messbar machen

- Simuliere Abbruch vor dem ersten Eingriff, verlorene Antwort nach dem Abschicken, fehlende Bestätigung, Timeout, konkurrierende Bestätigung und Rücknahme, HA-Neuladen und teilweise Erreichbarkeit mehrerer Router.
- Halte je Router fest, was bestätigt, zurückgenommen, abgelehnt oder ungeklärt ist. Zeige einen gemischten Endzustand ausdrücklich. Keine automatische Wiederholung eines Auftrags mit unbekanntem Ausgang.
- Protokolliere getrennt den Start des Wächters, dessen Auslösung, die Rückkehr der vorherigen Konfiguration, die Rückkehr des Dienstes und den ersten funktionierenden Verbindungsnachweis. Vergleiche die vorgesehenen Zeiten von 180 Sekunden für Firewall und 240 Sekunden für WLAN mit den historischen Gesamtzeiten von 198 und 252 Sekunden. Unterschiede erklären, ohne das Zeitlimit passend zu machen.
- Eine gespeicherte Konfiguration und ein Statuswert allein belegen kein sendendes WLAN. Prüfe im Modell den vorgesehenen Sendestatus und in der VM die dort beobachtbare Funkfunktion. Reale Funkabdeckung und Wiederverbindung gehören zu Q14.

### Q10.3 · VM-Prüfung vorbereiten und getrennt ausweisen

Sieh `.github/workflows/openwrt-vm.yaml`, `scripts/openwrt_vm_wifi_password_test.py` und `scripts/openwrt_vm_firewall_test.py` durch. Ergänze den fehlenden VM-Fall. Führe ihn ausschließlich in einer dafür eingerichteten, isolierten OpenWrt-Testumgebung mit den erforderlichen Berechtigungen aus. Der bestehende Workflow verwendet QEMU und erhöhte Rechte. Keine pauschale Ausführung als Administrator auf dem Arbeitsrechner. Fehlt die VM, liefere den konkreten Prüffall, die lokal möglichen Tests und einen offenen Eintrag für die Ausführung.

### Q10.4 · F7 für die übrigen Funktionen schließen

Führe pro Zeile eine kurze Ergebnismatrix. Prüfe fehlende Berechtigung, reine Vorschau soweit vorhanden, überholte Eingangsdaten, Doppelklick, Abbruch vor Übergabe, verlorene Antwort danach, Schreibfehler der lokalen Ablage, Neuladen und spätere Statusklärung. Vermerke bei nicht anwendbaren Fällen den fachlichen Grund.

| Vorgang | Besonders zu prüfen |
|---|---|
| Portfreigabe und Wiederherstellung | Keine doppelte Regel. Rückholkopie, zeitliche Begrenzung und tatsächlicher Routerzustand stimmen überein. |
| VPN-Gerät und Fernzugriff | Keine doppelte Anlage. Kein verlorener Abschalttermin. Keine sensiblen Inhalte im Fehlertext. |
| DHCP nur für `host` | Konflikt bei fester Adresse, verlorene Bestätigung und kontrollierter Rückweg. Andere Modi bleiben gesperrt. |
| Firmware | Vorbedingungen, Sicherung und Reihenfolge prüfen. Unerreichbarkeit während eines Neustarts von endgültigem Scheitern unterscheiden. Kein zweiter Flashversuch. Keine Rücknahme versprechen, die das Gerät nicht unterstützt. |

Nutze bei passenden Fällen die vorhandenen VM-Skripte für `remote`, `dhcp` und `firmware`. Für die automatisierte Grundprüfung gilt folgender Einstieg.

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_wifi_password.py tests/test_firewall.py tests/test_port_edit.py tests/test_vpn_devices.py tests/test_remote_access.py tests/test_dhcp_engine.py tests/test_dhcp_model.py tests/test_firmware_update.py tests/test_store_disk_full_router_edits.py -q -rs --tb=short
```

**Abnahme Q10**

Der startende AP ist vor dem ersten Eingriff berücksichtigt. Pro Vorgang sind Befehlshäufigkeit, Rückweg und Anzeige geprüft. Für jeden offenen VM- oder Hardwarefall ist ersichtlich, welche Aussage noch unbelegt ist.

<a id="q11"></a>

## Q11 · Geräteliste, unbestätigte Aufträge und Bedienung

Bei den folgenden Pfaden ist `custom_components/openwrt_router/frontend/topology/src/` die Basis. Lies `docs/panel-look.md`, `docs/panel-language.md`, `docs/status-claims.md` und `docs/browser-tests.md`.

### Q11.1 · Die neueste Geräteliste sichtbar halten

- Untersuche `records/KnownDevices.tsx`, `records/recordApi.ts`, `simple/SimpleView.tsx` und den Wechsel des `refreshKey`. Der historische C2-Test allein erzeugt den notwendigen Wechsel der Zeitstempel nicht.
- Halte in Playwright die erste Antwort auf `GET /api/openwrt_router/devices` zurück. Liefere den nächsten Snapshot mit geändertem `generated_at` nach ungefähr 30 Sekunden virtueller Zeit. Im Ausgangsfall kam die neue Liste zuerst. Die verspätete alte Antwort verdrängte sie.
- Ziel sind höchstens ein offener Leseaufruf pro Liste und eine verlässliche Aktualisierung nach einem zwischenzeitlichen Refresh. Fasse mehrere Aktualisierungen zusammen oder brich einen veralteten Abruf sauber ab. Überholte Antworten und Fehler dürfen neuere Daten nicht überschreiben.
- Zeige bei Zeitüberschreitung einen erreichbaren Wiederholungsknopf. Nach erneutem Versuch muss eine aktuelle Liste erscheinen. Prüfe Wechsel der Ansicht, Schließen, erneutes Öffnen, Komponentenabbau, Abmeldung und ausbleibende Antwort. Keine zusätzlichen Routerabfragen.
- Prüfe explizit den letzten sichtbaren Namen und die Anzahl gleichzeitig laufender Abrufe. Wenn die Lösung den zweiten Abruf verschiebt, muss der Test auch dessen späteren Erfolg nachweisen. Nur das Ausbleiben der alten Fehlermeldung reicht nicht.

### Q11.2 · Fehlende Bestätigung von eindeutiger Ablehnung unterscheiden

Verfolge `records/WakeButton.tsx`, `records/recordApi.ts`, `brand/plainError.ts`, `brand/useActionState.ts` und die gemeinsame API. Vergleiche `changes/changeApi.ts` und `portassist/assistApi.ts`. Prüfe den aktionsbezogenen Text und die tatsächlich sichtbaren Schaltflächen.

| Signal | Erwartung |
|---|---|
| Lokale Validierung vor Versand | Verständlicher Hinweis. Null POSTs. |
| Eindeutige Ablehnung, z. B. fehlende Berechtigung | Konkreter Grund und geeignete Handlungsoption. |
| HTTP 504 oder Verbindungsverlust nach möglichem Versand | Genau ein POST bei einem Auftrag. Ausgang unklar. Kein automatischer Neuversuch und keine direkte Aufforderung zum erneuten Senden. |
| Bestätigung eines Wecksignals | Nur Versand bestätigen. Ob das Gerät wirklich aufgewacht ist, gesondert bewerten. |
| Doppeltipp oder verspätete Antwort nach Ansichtswechsel | Kein Doppelauftrag. Kein nachträglicher falscher Erfolg oder Fehler in einer anderen Ansicht. |

Für den unklaren Weckauftrag eignet sich „Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob das Gerät schon aufgewacht ist.“ Teste auch die englische Fassung und weitere schreibende Karten mit demselben Fehlerweg. Der frühere Test beobachtete genau einen POST. Der belegte Fehler war der Rat in der Oberfläche.

### Q11.3 · Sieben Lesewege einzeln prüfen

Erstelle je eine Zeile für `enterprise/config`, `enterprise/wifi`, `enterprise/timemachine`, `enterprise/traffic`, `enterprise/diagnostics`, `enterprise/security` und `internetlog`. Erfasse Route, Methode, bisherige Zeitgrenze, Verhalten bei fehlender und später Antwort, erneuten Versuch und Ergebnis nach Verlassen der Karte.

Verwende den gemeinsamen GET-Mechanismus mit seiner bisherigen 90-Sekunden-Grenze, wo fachlich passend. Prüfe auch die erfolgreiche Antwort knapp vor Ablauf und die späte Antwort danach. Übertrage die Lesegrenze nicht pauschal auf Schreibaktionen oder lang laufende Aufträge. Jeder dieser sieben Wege ist zunächst ein Prüfauftrag.

### Q11.4 · Tests der Expertenansicht abschließen

Der alte Lauf endete nach 711 Eingaben in 31 Bereichen. Inventarisiere die aktuell vorhandenen Bereiche und die dahinterliegenden Dialoge. Suche das frühere Skript. Ist es nicht im Projekt enthalten, erweitere den vorhandenen Browser-Testaufbau gezielt.

1. Pro Bereich einen wiederholbaren Durchlauf mit festem Datensatz, Einzel- und Doppeltipp, Tastatur, Abbruch, Dialogschließen, Fokus und Fehlerzustand anlegen.
2. Nach jedem Bereich einen auswertbaren Zwischenstand außerhalb des Produktcodes speichern. Er enthält Revision, Sprache, Breite, Dialog, letzte Aktion, Ergebnis und offene Fälle. Bei einer geänderten Revision die betroffenen Bereiche neu prüfen.
3. Unterbrechung und Fortsetzung demonstrieren. Vollständigkeit über die Liste getesteter Dialoge belegen. Die Anzahl der Klicks allein ist kein Abnahmekriterium.

### Q11.5 · Genau die ausgelieferten Dateien prüfen

```bash
scripts/test.sh frontend
(cd custom_components/openwrt_router/frontend/topology && npm run build)
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_panel_brand_bundle.py tests/test_topology_card.py tests/test_panel_lifecycle.py tests/test_status_four_routers.py tests/test_status_truth.py -q -rs --tb=short
scripts/test.sh browser
node "$P/panel-diagnose.cjs"
```

- Änderungen an deutschen Texten inklusive englischer Übersetzungen in `frontend/topology/i18n/en/` liefern. Generierte Dateien aus den Quellen bauen. Bei geändertem Inhalt die jeweilige bisher ungenutzte Cache-Kennung `_PANEL_VERSION` in `topology_panel.py` bzw. `_CARDS_VERSION` in `topology_card.py` setzen. Die passende Prüfsumme in `BUNDLE_VERSIONS` ergänzen. Unveränderte Artefakte nicht künstlich ändern.
- Prüfe, dass die neuen Tests von `npm test` bzw. `tests/browser/run.mjs` tatsächlich gefunden werden. Ergänze `tests/browser/bedienung.test.mjs` oder eine passend registrierte Datei. Prüfe den Grundfall sowie die Fehlertexte in Deutsch und Englisch bei 360 und 1.280 Pixeln, in den jeweils erreichbaren Ansichten. Der Zusatztest deckt die zwei Fehlerfälle bisher nur auf Deutsch bei 360 Pixeln ab.
- Prüfe Loader, Sprachwahl, Versionsparameter, vier registrierte Karten, sichtbare Inhalte, horizontales Überlaufen, Tastaturfokus und Browserfehler. Wiederhole die Vier-Router-Fälle mit ausgefallenem AP, WAN-Trennung, veralteter Messung, ausgeschaltetem WLAN und Wiederkehr. Zeige Übereinstimmung von Karte, Panel und KI-Ausgabe. Echte Companion-App und Safari separat unter Q14.

**Abnahme Q11**

Alle sieben Lesewege sind bewertet. Neue Tests beweisen die Aktualisierung der Liste und die richtige Handlungsempfehlung. Für noch nicht durchlaufene Dialoge gibt es einen exakten Wiedereinstieg.

<a id="q12"></a>

## Q12 · Hintergrundaufgaben und wiederholtes Entladen

### Q12.1 · Einen einzelnen Router vollständig abmelden

Untersuche `config_api.py`, `config_manager.py`, `enterprise_core.py` und den Entladepfad. In `tests/test_background_leftovers_q2.py` akzeptiert `test_unload_of_one_entry_while_its_probe_runs` heute ausdrücklich eine noch laufende Leseprobe. Diese kann bis zur Antwort oder bis zum Timeout von 60 Sekunden bestehen bleiben.

1. Starte zwei Router. Halte den ersten Leseaufruf von A an, plane eine zweite Probe für A und lasse B normal weiterarbeiten.
2. Entlade A. Sobald die reguläre Bereinigung abgeschlossen ist, darf A weder eine aktive Probe noch einen vorgemerkten Folgeaufruf haben. B muss weiter funktionieren.
3. Gib die alte Antwort verspätet frei. Lade zusätzlich A vor dieser Freigabe mit derselben Eintrags-ID neu. Der alte Aufruf darf weder Daten in die neue Instanz schreiben noch deren Aufgabe entfernen.
4. Prüfe sofortiges Entladen vor dem ersten Coroutine-Schritt, fehlgeschlagenes Setup, Abbruch beim Warten und letztes Entladen. Räume je Eigentümer auf. Gemeinsame Ressourcen erst nach dem letzten Nutzer beenden. Keine globalen Abbrüche aller HA-Tasks und kein Unterdrücken von Warnungen.
5. Dokumentiere, welche Transportvorgänge wirklich abgebrochen werden können. Eine nicht mehr abbrechbare externe Operation darf keine Folgewirkung in einer abgemeldeten Instanz haben.

### Q12.2 · Zählungen auf weitere Module ausdehnen

Nutze die vorhandenen Testhilfen, ergänze fehlende Zähler und führe mindestens 20 Zyklen für Neuladen und vollständiges Entladen in einer reproduzierbaren Prüfung durch. Ein kurzer Standardtest darf erhalten bleiben, wenn der längere Lauf separat dokumentiert und ausführbar ist.

| Modul | Beobachtungen |
|---|---|
| Configuration Manager | Proben, Sperren, laufende und vorgemerkte Aufgaben, `probes_running` |
| Router-Protokoll | Schreibaufgaben, Timer, Handler, UDP-Empfänger und gemeinsame Nutzung mit dem Security Center |
| Selbstheilung | Zeitpläne, laufende Prüfungen, Freigaben, Lebensdauer von Sperren und späteren Aufrufen |
| `wifi_tune_engine.py` | Zeitplanung, Wiederanlauf, Listener und ausgebliebene Aktionen nach Entladung |
| `night_engine.py` | Einmalige Rückkehr aus der Nachtruhe, Timer und erneute Anmeldung ohne Doppelplanung |

Erfasse vor Setup, nach Setup, nach Entladen und nach virtuellem Zeitfortschritt die Werte. Dauerhaft gespeicherte Fristen und weiterhin benötigte gemeinsame Dienste sind zulässig. Keine zusätzlichen verwaisten Aufgaben, mehrfachen Listener, neuen Schreibaufrufe oder weiterwachsenden Bestände pro Runde. Ergänze einen synthetischen längeren Lauf mit wechselnder Erreichbarkeit und vergleichbarer Last. Trenne Spitzenverbrauch und nach der Bereinigung verbleibende Ressourcen.

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_background_leftovers_q2.py tests/test_config_manager.py tests/test_config_manager_regressions.py tests/test_router_log_engine.py tests/test_heal_c2_executor.py tests/test_wifi_tune_v1620.py tests/test_wifi_tune_routes_v1620.py tests/test_night_rest.py tests/test_conftest_udp_guard.py -q -rs --tb=short
probe_python "$P/test_zwanzig.py"
```

**Abnahme Q12**

Zeige je Modul die gemessenen Restzahlen und den Einfluss auf den zweiten Router. Der Zusatztest erhöht nur die Wiederholungszahl zweier vorhandener Tests. Für die neu untersuchten Module sind eigene Nachweise nötig.

<a id="q13"></a>

## Q13 · Kompatibilität und verlässliche Veröffentlichung

Der Release v1.86.2 wurde um 15:57:04 UTC veröffentlicht. Die regulären Python-Läufe endeten um 15:59:10 und 16:02:53 UTC. Sie waren anschließend erfolgreich. Das Zeitfenster für eine ungeprüfte Veröffentlichung ist damit belegt. Prüfe am aktuellen Stand nochmals, wodurch ein Release ausgelöst wird.

### Q13.1 · Versionsmatrix festlegen und belegen

| Prüfung | Zweck und Erwartung |
|---|---|
| Python 3.13 mit aufgelöster älterer HA-Reihe | Bestehende Kompatibilität erhalten. Damals wurde HA 2026.2.3 installiert. |
| Deklarierte HA-Untergrenze | `hacs.json` am aktuellen Stand lesen. Für die Referenz 2026.2.0 explizit installieren und die tatsächliche Version im isolierten Job prüfen. Eine abweichende Supportzusage als Entscheidung vorlegen. |
| Python 3.14 mit aktueller stabiler HA-Version | Vollständige Suite und API-Prüfung. Genau geladene Version ausgeben. |
| Historischer Speichervergleich | HA 2026.12.4 und 2027.1.0b0 soweit verfügbar gezielt vergleichen. Erhalten bleiben Tests für beide Arten von Speicherfehlern. |
| Aktuelle Beta, wenn tatsächlich verfügbar | Über `scripts/ha_versions.py` ermitteln. Bei vorhandener Beta Ergebnis und Abweichungen separat ausweisen. Ein Fehlschlag bei der Ermittlung ist keine Abwesenheit einer Beta. |
| HA 2027.1.0 final | Verfügbarkeit prüfen. Bei Verfügbarkeit gezielt ausführen. Bis dahin den Nachweis offen lassen. Keine Aussage über die finale Version allein auf Basis einer Beta. |
| Optionale MCP-Funktion | Separater kompatibler Testlauf mit installierter MCP-Abhängigkeit. `tests/test_llm_api.py::test_the_mcp_server_formats_every_tool` muss dort tatsächlich laufen. Keine neue Pflichtabhängigkeit der Integration. |

Behebe die isoliert reproduzierte `DeviceInfo`-Warnung in `tests/test_heal_entities_v1530.py` mit dem vorhandenen `info_dict` aus `tests/device_info_kit.py`, sofern der Vergleich noch vorhanden ist. Prüfe weiterhin den vollständigen erwarteten Inhalt. Der abgekündigte Vergleich soll ab HA 2027.12 entfallen. Kein globaler Warnfilter.

```bash
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_heal_entities_v1530.py::test_entities_read_the_engine_and_are_unavailable_without_it -q -o log_cli=true --log-cli-level WARNING
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_ha_update_check.py tests/test_worktree_isolation.py tests/test_llm_api.py -q -rs --tb=short
```

### Q13.2 · Alle erforderlichen Prüfungen an denselben Stand binden

1. Zeichne den aktuellen Weg von Push, Pull Request und manuellem Start bis zum Release anhand von `.github/workflows/tests.yaml`, `release.yaml`, `ha-compat.yaml`, `hacs.yaml`, `hassfest.yaml` und `openwrt-vm.yaml` nach. Die bisherige Freigabe hängt nur von `test`, `hassfest` und `frontend` im eigenen Workflow ab.
2. Vermeide auseinanderlaufende Testdefinitionen. Bevorzugte Lösung ist ein gemeinsamer, wiederverwendbarer Prüfablauf mit expliziten Abhängigkeiten für die Veröffentlichung. Erhalte bestehende Jobnamen, soweit sie als Pflichtprüfungen hinterlegt sein können. Keine stillen Änderungen an Repository-Einstellungen.
3. Empfohlene Pflichtprüfungen sind beide Python-Läufe, Untergrenze der unterstützten HA-Version, Ruff und Formatierung, TypeScript und Frontendtests, Browser, SNMP-Untergrenze `pysnmp==7.1.22`, HACS, hassfest und aktuelle stabile HA-Kompatibilität. Bei betroffenen Routeränderungen die passenden VM-Fälle verpflichtend zuordnen. Vergleiche dafür alle relevanten Änderungen seit der letzten veröffentlichten Version. Ein reiner Versionscommit darf sie nicht ausblenden.
4. Lege fest, wann Beta und MCP erforderlich sind. Empfehlung für diese Runde ist, verfügbare Beta-Ergebnisse bei Änderungen an HA-Speicher und Lebenszyklus sowie MCP bei Änderungen am KI-Zugang einzubeziehen. Dokumentiere jede Ausnahme. Prüfe `scripts/check_ha_api.py` einschließlich Warnungslog. Ein unklarer Pflichtstatus darf keine Freigabe erzeugen.
5. Binde Checkout, Manifest, Changelog, Prüfungen und Tag an die unveränderliche Commit-ID des zugelassenen Ereignisses. Ersetze den beweglichen Bezug `--target main`. Schütze vor konkurrierenden Läufen, verspäteten älteren Freigaben und abweichenden vorhandenen Tags. Ein existierender Tag wird nie überschrieben. Prüfe identische Wiederholungen und den Fall „Tag vorhanden, Release fehlt“ getrennt.
6. Nur der eigentliche berechtigte Veröffentlichungsschritt erhält Schreibrechte für den Release. PRs, Forks und reine Testläufe dürfen keinen Release erzeugen. Berücksichtige bei `ha-compat.yaml` das bisherige Anlegen von Issues. Ein gemeinsam genutzter Testjob soll keine solche Nebenwirkung erhalten.
7. **Lokale Testumgebung erhalten.** `scripts/test-env.sh` liest die erste passende Zeile `pip install homeassistant …` aus `tests.yaml`. Wenn sich der Installationsort ändert, aktualisiere die Auswertung oder verwende eine gemeinsame, getestete Quelle. Prüfe Ermittlung und Aufbau mit einem leeren separaten Testcache über `HA_OPENWRT_TEST_CACHE` sowie die Wiederverwendung einer bestehenden Umgebung, ohne geteilte Caches zu löschen.

### Q13.3 · Veröffentlichung ohne echte Veröffentlichung testen

Validiere die Workflow-Syntax, nutze falls verfügbar `actionlint` und ergänze automatisierte Tests für die Freigabeentscheidung. Simuliere den Veröffentlichungsschritt ohne Token, Netzveröffentlichung oder Tag. Ein Textvergleich einzelner YAML-Zeilen reicht als einziger Nachweis nicht aus.

| Simulierter Fall | Sollzustand |
|---|---|
| Ein Pflichtjob läuft, fehlt, wurde abgebrochen, übersprungen oder ist rot | Kein Release. Problem eindeutig benannt. |
| Keine Beta verfügbar, Ermittlung erfolgreich | Als nicht anwendbar dokumentiert, kein erfundener Beta-Erfolg. |
| Fehlgeschlagene Versions- oder Änderungsermittlung | Betroffene Freigabe bleibt gesperrt. |
| Alle grünen Ergebnisse gehören zu einem anderen SHA | Kein Release für den neuen Stand. |
| Neuer Commit während eines älteren Laufs, zwei gleichzeitige Läufe | Kein falscher Tag, keine doppelte Veröffentlichung, kein ungeprüfter Stand. |
| PR, Fork, nicht zugelassener Branch oder manuell gewählter falscher Stand | Kein veröffentlichender Schritt. |
| Vorhandener Tag zeigt auf anderen Commit | Sichtbarer Konflikt. Tag bleibt unverändert. |
| Zulässiger Stand mit vollständig bestandenen Prüfungen | Genau eine simulierte Freigabe für den geprüften SHA. |

**Abnahme Q13**

Liefere die vorherige und die neue Abhängigkeit der Jobs sowie die Ergebnisse der Negativtests. Lokale Simulation und tatsächliche GitHub-Ausführung getrennt kennzeichnen. Ohne genehmigte externe Ausführung bleibt der Live-Nachweis offen.

<a id="q14"></a>

## Q14 · Gesamtprüfung, Praxisplan und Entscheidung

### Q14.1 · Einen konsistenten Korrekturstand prüfen

Führe die lokalen Prüfungen am selben Arbeitsstand aus. Diese Liste ergänzt die spezifischen Tests der einzelnen Teilaufträge. Bei uncommitteten Änderungen den Basis-Commit und den Umfang der Änderungen zusammen angeben. Ein GitHub-Lauf zum Basis-Commit kann diese Änderungen nicht bestätigen. Ändert sich nach dem Gesamtlauf Code, ermittle die betroffenen Prüfungen neu und wiederhole sie. Gewinne aus vorhandenen Logs nur anonymisierte Summen.

```bash
git status --short --branch
git diff --check
git diff --cached --check
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh lint
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh tests/test_wifi_switch_ids_v1492.py tests/test_unique_ids_snapshot_v1494.py tests/test_status_four_routers.py tests/test_status_truth.py tests/test_view_rights_contract.py tests/test_worktree_isolation.py -q -rs --tb=short
HA_OPENWRT_TEST_PY=3.13 scripts/test.sh
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh
scripts/test.sh frontend
scripts/test.sh browser
probe_python "$P/test_stabilitaet.py"
probe_python "$P/test_zwanzig.py"
node "$P/panel-diagnose.cjs"
```

`probe_python` und `P` stammen aus S0.2. Nach Sitzungswechsel erneut definieren. Führe für den HA-Kompatibilitätslauf die Schritte aus `ha-compat.yaml` einschließlich Warnungslog und `scripts/check_ha_api.py --log` mit demselben Python-Interpreter aus. Ergänze die Tests für die exakte Untergrenze, SNMP, MCP, Beta und die freigegebenen VM-Fälle gemäß Q13. HACS und hassfest als eigene Nachweise führen.

- Wiederhole neue Fälle mit gesteuerter Parallelität und späten Antworten mehrfach. Ein erst im zweiten Lauf bestandener Test bleibt als Auffälligkeit vermerkt, bis die Ursache geklärt ist.
- Prüfe, dass Ausgangs- und Endtest denselben fachlichen Fall messen. Wenn sich eine API oder ein Selektor geändert hat, erkläre die Abweichung und liefere einen gleichwertigen strengeren Projekttest. Den alten Test unverändert aufbewahren.
- Unterscheide bestandene, fehlgeschlagene, übersprungene und nicht ausgeführte Prüfungen. Protokolliere Warnungen mit Quelle. Vermische weder Testdateien mit Einzeltests noch historische CI-Zahlen mit aktuellen Ergebnissen.

### Q14.2 · Praxisabnahme zur späteren Freigabe vorbereiten

**In diesem Auftrag die Praxisprüfungen nur vorbereiten.** Erstelle eine neue, datierte Anleitung unter `docs/plans/`. Verweise aus dem bisherigen Bericht auf die aktualisierte Anleitung, wenn das zur Vermeidung widersprüchlicher Anweisungen erforderlich ist. Bewahre historische Messungen und Entscheidungen. Der alte Abschnitt B2/B3 umfasst Änderungen an Einstellungen, Löschungen und Neustarts. Benenne diese Eingriffe ausdrücklich.

**Voraussetzungen für einen späteren Praxistermin**

Genaue Testinstanz und Geräte, erlaubte Handlungen, Zeitfenster, erreichbarer lokaler Zugang, aktuelle Wiederherstellungsmöglichkeit, Abbruchkriterien und zuständige Person festhalten. Kein laufendes Router-Update. Vor jedem HA-Neustart `docs/ha-update-check.md` berücksichtigen. Bei gemeinsam genutztem System und aktivem oder unklarem 3D-Druck keinen Neustart durchführen. Die Freigabe eines Geräts deckt weitere Router mit derselben SSID nicht automatisch ab.

| Fall | Vorgehen und erwarteter Nachweis | Abbruch und Rückweg |
|---|---|---|
| P1 · 24 Stunden rpcd | Gateway und Access Point. Je 25 stündliche Messungen von Stunde 0 bis 24, Prozess-ID, Laufzeit, VmRSS, offene Dateideskriptoren, Poll-Dauer, Wiederholungen, Ausfälle und Last. Regulären Abfragetakt belassen. | Bei Prozesswechsel Serie als unterbrochen markieren. Bei starkem Anstieg, OOM oder Netzproblemen Messung beenden und Ursache klären. Keine automatischen Dienstneustarts. |
| P2 · Protokoll nach Tag 1 | Aufzeichnung nur mit Einwilligung in einer Testinstanz aktivieren. Summen, Lücken, Bereinigung, Rechte und Datenschutz lokal kontrollieren. | Bei unzulässigen Daten oder starkem Wachstum keine Auszüge weitergeben. Aufzeichnung nach vereinbartem Verfahren stoppen, Speicherung der Einstellung nachweisen. |
| P3 · Protokoll nach Tag 7 | Bestehende Summen und älteste Daten je Klasse kontrollieren. Nur ein freigegebenes synthetisches Testgerät löschen. Nach zehn Minuten und nach einem separat genehmigten Neustart erneut prüfen. | Bei Wiederauftauchen oder unklarer Löschung stoppen. Keine pauschale Löschung. Eine Woche belegt keine 90-Tage-Frist. |
| P4 · HACS-Update | Isolierte Neuinstallation und getrennte Updates vom direkten Vorgänger und von einem älteren unterstützten Stand. Vorher und nachher Geräte, Entitäten, IDs, Optionen, Beispielautomation, Berechtigungen, Reparaturmeldungen und Cache vergleichen. | Bei verlorenen IDs, Duplikaten, ungewollten Rechteänderungen oder nicht ladender Integration anhalten. Testinstanz aus der vorbereiteten Sicherung wiederherstellen. |
| P5 · Bedienung | Companion-App, Safari, Android, Tastatur und Bildschirmleser getrennt erfassen. Ansichten, Dialoge, Doppeltipp, Fokus, Wartehinweis, Widerruf und Cache nach regulärem Neuladen prüfen. | Bei unklarer Bestätigung oder blockierter Bedienung den Vorgang beenden, keine blinde Wiederholung. Nur erfundene Daten für Abbildungen. |
| P6 · Firewall und WLAN | Nur an einem isolierten, ausdrücklich freigegebenen Test-AP mit Zugang unabhängig vom Test-WLAN. Vorher alle betroffenen Geräte prüfen. Ausbleibende Bestätigung, Rückkehr und bewusstes Behalten getrennt planen. | Bei unerwarteten weiteren Zielen schon in der Vorschau abbrechen. Bei gemischtem Ergebnis je Gerät Zustand prüfen und den vorab geprüften lokalen Rückweg nutzen. Kein automatischer zweiter Versuch. |
| P7 · Ausfall und Wiederkehr | Bei einem beobachteten oder separat freigegebenen Ausfall Uhrzeit und betroffene Geräte mit Ampel, Internet-Protokoll, Wochenbericht und Wiederkehr vergleichen. Einzelnes Neuladen und verbleibende Aufgaben prüfen. | Bei unklarer Zuordnung keine Ursache behaupten. Keine absichtliche Unterbrechung einer laufenden Anlage für den Bericht. |

**Auswertung der 24-Stunden-Messung**

Vergleiche bei gleichbleibender PID den Wert nach einer Stunde mit Stunde 24, den Verlauf über mehrere Stunden und gleich belastete Abschnitte. Der bisherige Praxisplan schlägt höchstens 2 MB Zuwachs gegenüber Stunde 1 und unter 10 MB Gesamtverbrauch vor. Als Abbruchhinweise nennt er über 30 MB oder mehr als 1 MB pro Stunde über drei Stunden. Diese Vorschläge vor der Messung am konkreten Gerät bewerten. Wachstum bei wechselnder Last oder ein einzelner Spitzenwert beweist kein Speicherleck. Die [Messvorlage](Praxis-24h.csv) enthält zwei getrennte leere Messreihen.

### Q14.3 · Offene Punkte aus Q1 bis Q7 nachführen

| Altpunkt | Behandlung in dieser Runde |
|---|---|
| F1 · CI | Für die Referenz belegt. Q13 und Q14.1 benötigen neue Ergebnisse für den geänderten Stand. |
| F2 · Speicherfehler | Q8 und Q9 prüfen zusätzlich stille Fehler und die Wirkung nach erneutem Laden. |
| F3 · Python 3.13 | Q13.1 trennt ältere Reihe und genaue HA-Untergrenze. |
| F4 · Expertenansicht | Q11.4 benötigt eine vollständige Dialogliste mit Ergebnis. |
| F5 · Echte Geräte und HACS | Q14.2 P4 und P5. |
| F6 · Echte Router | Q14.2 P1 bis P3, P6 und P7. |
| F7 · Schreibpfade | Q8 und Q10.4 mit Fallmatrix je Funktion. |
| F8 · Verbliebene Aufgaben | Q12.1 und Q12.2 mit Zählungen je Modul. |
| F9 · Protokoll und Oberfläche | Q9.3 bis Q9.6 und Q11.1 bis Q11.3. |
| F10 · Finale HA-Version | Q13.1 mit expliziter Version und echter Testausführung. |

Aktualisiere `CHANGELOG.md` unter `[Unreleased]` bei Auswirkungen für Nutzer. In `TODO.md` nur belegte Erledigungen entfernen und in `docs/TODO-ARCHIV.md` mit Datum und Nachweis ergänzen. Teile teilweise erledigte Punkte auf. Passe betroffene Dokumentation, Projektanweisungen und ggf. Beispielbilder mit synthetischen Daten an. Separate Wünsche wie Tarifangaben oder neue Gruppierungen bleiben außerhalb dieser Runde.

### Q14.4 · Abschlussbericht und Freigabeempfehlung

Lege einen datierten Bericht unter `docs/plans/` an. Verwende pro Befund das Schema „Auswirkung · Ursache · Änderung · Test vorher und nachher · verbleibende Grenze“. Verlinke die Prüfdateien, nenne den geprüften Stand und führe fehlende Umgebungen sowie nächste Schritte auf. Der Bericht muss drei getrennte Entscheidungen enthalten.

| Entscheidung | Voraussetzungen |
|---|---|
| **Lokal korrigiert** | Reproduktion oder Beleg einer vorhandenen Korrektur, wirksamer Regressionstest, Gegenprobe und passende lokale Prüfungen. Für jedes Paket einzeln entscheiden. |
| **Gezielter Patch vertretbar** | Kritische Fälle im tatsächlichen Umfang behoben, Auswirkungen anderer offener Risiken benannt, relevante Pflichtprüfungen einschließlich erforderlicher VM-Nachweise für denselben Stand bestanden und die Freigabe technisch abgesichert. Ein reiner Speicherpatch kann vor der Messwoche bewertet werden. Ausstehende CI ausdrücklich als Vorbehalt nennen. |
| **Qualitätsphase abgeschlossen** | Alle wesentlichen Software-, Kompatibilitäts-, Installations- und Praxisnachweise liegen vor. Offene Risiken haben eine belegte Bewertung und gegebenenfalls eine ausdrückliche Entscheidung des Nutzers. |

**Gegen eine Veröffentlichung sprechen insbesondere** ein weiterhin reproduzierbares Öffnen ohne gültiges Ende, ein fälschlich als dauerhaft bestätigter Widerruf, ein unsicherer Rückweg im geänderten Schreibpfad, ungewollte doppelte Befehle, Datenverlust, geänderte Identitäten oder ein fehlender Pflichtlauf. Nenne betroffenen Umfang und konkrete Auflösung. Der Bericht löst keine Veröffentlichung aus.

Beende deine Antwort mit den wichtigsten Ergebnissen in Alltagssprache, den drei Entscheidungen, einer kurzen Liste der offenen Risiken und dem ersten noch sinnvollen nächsten Schritt. Wenn ausschließlich externe Prüfungen bleiben, nenne für jede die benötigte Umgebung und den genauen Nachweis. Keine pauschale Aussage „alles erledigt“ bei ausstehenden Nachweisen.
