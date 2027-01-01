# Qualitätsphase Q1 bis Q7: Abschluss, Freigabeempfehlung und Praxisplan

Stand: 2026-12-31 · Ausgangspunkt `main`, v1.86.0, `c4ce652` · Paket Q7 · geprüft wurde lokal; der Stand ist danach mit dem Ja des Nutzers als Pull-Request eingereicht (Version 1.86.1).

Dieses Dokument hat zwei Teile. Teil A sagt, was nach den Paketen Q1 bis Q6 belegt ist und was nicht, und empfiehlt eine
Freigabe nur für den belegten Umfang. Teil B ist der Plan für die Prüfung an der echten Anlage. Aus Teil B ist nichts
ausgeführt.

## Teil A: Ergebnis und Freigabeempfehlung

### Kurz gesagt

- Die Korrekturen aus Q1 bis Q6 lagen getrennt auf demselben Ausgangsstand. Sie sind jetzt auf **einem** lokalen Stand
  zusammengeführt (Zweig `q7-gesamt`, 12 Commits auf `c4ce652`, geprüft an `244e7f9`; danach kam nur dieses Dokument dazu). Kein Patch stieß an einen anderen.
- Auf diesem einen Stand laufen alle Tests, auch gegen die Beta von Home Assistant 2027.1. Rot ist überall nur derselbe
  eine Test, der im Cloud-Container nicht laufen kann (kein IPv6); auf GitHub läuft er.
- Kein Befund zu ungewollten Schreibvorgängen an einem Router, zu Datenverlust oder zu einer ausgefallenen Rücknahme.
  Ein Befund zum Datenschutz (Q5, IPv6-Adresse eines eigenen Geräts in der Protokolldatei) ist behoben; nichts davon ging
  an eine KI oder an Nicht-Administratoren.
- **Empfehlung:** Den zusammengeführten Stand als einen Pull-Request einreichen und nach grüner GitHub-CI als
  Fehlerkorrektur-Version (1.86.1) freigeben, für Home Assistant bis 2026.12. Für Home Assistant 2027.1 gilt die Freigabe
  **noch nicht**: Dort fehlt die Fehlerbehandlung beim Speichern in 19 Modulen (siehe „Fehlende Nachweise“).
- Die gesperrten Funktionen bleiben gesperrt. Kein Riegel ist geändert.

### Der gemeinsame Stand

| Paket | Commits auf `q7-gesamt` | Was es ändert |
| :--- | :--- | :--- |
| Q1 | `f7509ca` | Nur Tests und Doku: Die Selbstheilung fasst den Router nicht an, wenn das Speichern scheitert, auf beiden Meldewegen (Issue 361) |
| Q2 | `9a65fa8` | Nur Tests: Warnung „never awaited“ kam aus zwei Tests; Zählung der Reste nach dem Entladen |
| Q3 | `c483a7f`, `2f63b6b`, `1c2ac56` | Firewall: unklare Probe wird zurückgenommen. WLAN-Passwort: „Änderungen“ je Router. Neu `store_guard.py` für fünf Abläufe |
| Q5 | `e078856` | Protokoll: IPv6 nur als Netz, Löschen verwirft Empfangenes, Fristen auch bei voller Platte, halb geschriebene Dateien |
| Q4 | `18c41a9` | Ausgeschaltete oder unbekannte WLANs stehen nicht mehr wie laufende da; getrennte Leitung ist überall kritisch |
| Q6 | `c8d3a3e`, `5e51aa1`, `10319de` | Sechs neue Browser-Abläufe; zweiter Tipp auf „Löschen“; Doppelklick auf „erlauben“ |
| Q7 | `68fc64c`, `244e7f9` | Panel neu gebaut, Einträge in CHANGELOG.md, TODO.md und im Archiv |

Geprüft beim Zusammenführen:

- Alle sechs Patches ließen sich in dieser Reihenfolge ohne Konflikt einspielen.
- Der Neubau des Panels auf dem gemeinsamen Stand ergibt Byte für Byte dieselben vier Dateien wie der Bau von Q6
  (Q5 hat am Panel nur eine Testdatei geändert). Cache-Versionen: `_PANEL_VERSION = 20261231-q6-taps-1`,
  `_CARDS_VERSION = 20261231-cards-q4-1`, beide nie ausgeliefert, Prüfsummen in den Tests eingetragen.
- Geänderter Code der Integration außerhalb des Panels: 14 Dateien, 130 Zeilen dazu, 27 weg. Keine Zeile mit einem Riegel
  (`*_RELEASED`, `*_TRIAL`), einer unique_id oder einer Option ist berührt (Diff durchsucht).
- Keine Änderung an den Shell-Befehlen der Router, an `api.py` oder an den Rechte-Dateien. Kein neuer Router-Aufruf.

### Testergebnisse am selben Commit

Eigene Läufe am 2026-12-31 im Cloud-Container, alle an `244e7f9`. Die geladenen Versionen sind abgefragt, nicht angenommen.

| Lauf | Geladen | Ergebnis |
| :--- | :--- | :--- |
| `HA_OPENWRT_TEST_PY=3.14 scripts/test.sh` (ruff und volle Suite) | Python 3.14.6, Home Assistant 2026.12.4 | ruff sauber; 17701 bestanden, 1 gescheitert (IPv6), 5 übersprungen |
| `HA_OPENWRT_TEST_PY=3.13 scripts/test.sh` | Python 3.13.18, Home Assistant 2026.2.3 | ruff sauber; 17686 bestanden, 1 gescheitert (IPv6), 20 übersprungen |
| Volle Suite in eigener Umgebung nach `ha-compat.yaml` | Python 3.14.6, Home Assistant **2027.1.0b0** | 17701 bestanden, 1 gescheitert (IPv6), 5 übersprungen |
| `scripts/test.sh frontend` (tsc und Panel-Tests) | Node aus der gemeinsamen Umgebung | tsc ohne Fehler, 1406 bestanden, 0 gescheitert |
| `scripts/test.sh browser` (29 Abläufe) | Chromium | 48 von 48 bestanden (29 Abläufe) |
| Engster Test zu Q1, `-k 'durable or real_store'` | 2026.2.3 und 2026.12.4 | je 10 bestanden |

Der eine rote Test in allen drei vollen Läufen ist `tests/test_conftest_udp_guard.py::test_sendto_ipv6_non_loopback_is_refused`.
Der Container kennt kein IPv6 (`Address family not supported`). Der Test berührt keine geänderte Datei, er war in allen
Paketen genauso rot und ist auf GitHub grün. Er wurde nicht angefasst. Die Warnung „never awaited“ kommt in keinem Lauf
mehr vor (Q2).

Zum Vergleich der Ausgangsstand `c4ce652` in der GitHub-CI (frühere Läufe, nicht von mir): „Tests“ 52877425112, hassfest
und HACS grün; „HA Compatibility Check“ 52915473657 für 2026.12.4 grün, für 2027.1.0b0 rot mit genau einem Test (Q1).

Nicht noch einmal gelaufen, weil der gemeinsame Stand dort nichts ändert, was nicht schon im Paket geprüft wurde:

- Die virtuelle Maschine mit OpenWrt (Q3: Firewall 67 Prüfungen, Zeitfenster 198 und 252 Sekunden gemessen). Die
  Shell-Dateien sind unverändert, und parallel zur Testsuite stimmen dort die Zeiten nicht.
- Die Update-Kette im echten Test-Home-Assistant und das Abtippen aller Knöpfe (Q6). Das gebaute Panel ist dasselbe.

### Was je Paket belegt ist

| Paket | Belegt (mit Test oder dokumentierter Prüfung) | Art des Nachweises |
| :--- | :--- | :--- |
| Q1 | Scheitert das Speichern, schlägt der Schritt aus APPROVED fehl, kein Aufruf am Router, keine hängende Sperre, nach Erholung genau ein Versuch, auf beiden Meldewegen | Tests gegen 2026.12.4 und 2027.1.0b0 |
| Q2 | Nach dem Entladen bleibt vom Configuration Manager nichts zurück: keine Aufgabe, kein Zeitgeber, kein Zuhörer, kein späterer Router-Aufruf | Tests, 20 Wiederholungen |
| Q3 | Firewall und WLAN-Passwort nehmen ohne Bestätigung zurück (Router selbst nach 198 und 252 Sekunden); gemischte Enden je Router; ein unklarer Ausgang löst keine Wiederholung aus; fehlende Rechte, Vorschau, Doppeltipp | Tests und echtes OpenWrt in QEMU |
| Q4 | Vier nachgestellte Router: Ausfall eines Zugangspunkts, Hauptrouter ohne Antwort, getrennte Leitung, alte Werte, Wiederkehr; Ansichten, Karten, Ampel und KI-Zugang sagen dasselbe; „aus“ ist nicht „ohne Verkehr“, in beiden Reihenfolgen | Tests |
| Q5 | Rechte, Speicherung, CSV, beide KI-Zugänge, Löschung, Neustart, Fristen, 50 MB (mit echten 65 MB), mit gestellter Uhr | Tests |
| Q6 | Zeitgrenze beim Lesen, zweiter Tipp, späte Antwort; Deutsch und Englisch bei 360 px und am Desktop; Tastatur; Neuinstallation; Update von 1.49.4 ohne verlorene oder umbenannte Entität | Browser-Abläufe, echter Test-Home-Assistant mit erfundenem Router |

### Fehlende Nachweise (ausdrücklich)

| Nr. | Was fehlt | Folge für die Freigabe |
| :--- | :--- | :--- |
| F1 | **GitHub-CI auf dem gemeinsamen Stand.** Beim Schreiben dieses Berichts war nichts gepusht. Der lokale Lauf ersetzt die CI nicht, der IPv6-Test lief lokal nie | Vor dem Merge nötig |
| F2 | **Speichern ohne Fehlerbehandlung unter Home Assistant 2027.1.** `vpn_devices.py`, `port_edit.py`, `remote_timer.py` (ändern Router) und 16 Module ohne Router-Zugriff sind nur durchgesehen, nicht nachgestellt. Bei voller Platte meldet das Panel dort einen Fehler, obwohl der Router die Änderung schon hat | Behoben in Version 1.86.2 (nachgestellt und abgesichert, siehe docs/TODO-ARCHIV.md); offen bleibt F10 |
| F3 | **Der Python-3.13-Lauf prüft Home Assistant 2026.2.3.** Neuere Versionen verlangen 3.14. Ein grüner 3.13-Lauf sagt nichts über aktuelle Versionen | Hinweis; maßgeblich ist der 3.14-Lauf |
| F4 | **Abtippen der Ansicht „Experte“ unvollständig.** Ausgewertet sind 711 Tipps in allen 31 Bereichen, die Dialoge dahinter nicht (Lauf brach nach zwei Stunden ab) | Rest-Risiko niedrig, in TODO.md |
| F5 | **Echte Geräte.** Kein echtes Handy, kein Safari, kein Bildschirmleser, kein Update über HACS | Teil B |
| F6 | **Echte Router.** Rücknahme auf echtem Flash und echtem Funk, Protokoll über Tage, Speicher von rpcd über 24 Stunden, Neuladen an der echten Anlage | Teil B |
| F7 | **Portfreigaben, Fernzugriff, DHCP-Lauf und Router-Update** sind in Q3 nur für den Schreibfehler angefasst, nicht in der Tiefe von Firewall und WLAN-Passwort geprüft | Offen, eigenes Paket empfohlen |
| F8 | **Reste nach dem Entladen** sind nur am Configuration Manager gezählt, nicht bei Selbstheilung, Protokoll, WLAN-Automatik und Nachtruhe | Offen, in TODO.md |
| F9 | **Aus dem Code gelesen, nicht nachgestellt:** drei Grenzen des Protokolls (verlorene Einstellungsdatei, Tagesgrenze nach Neustart, doppelte Zeilen nach Abbruch), Zeitgrenze beim Lesen in sieben Abrufen, Rat nach 504 | Offen, in TODO.md |
| F10 | **Die Beta ist nicht die fertige Version.** Geprüft ist 2027.1.0b0 | Lauf mit 2027.1.0 abwarten |

### Der Release-Lauf wartet nicht auf alles

`release.yaml` startet bei jedem Push auf `main` und wartet auf drei eigene Schritte: die Tests mit Python 3.14, hassfest
und die Panel-Tests. Er wartet **nicht** auf den Lauf mit Python 3.13, nicht auf die Browser-Abläufe, nicht auf die
Prüfung gegen die Beta (`ha-compat.yaml`) und nicht auf die virtuelle Maschine. Ein Merge kann also ein Release
auslösen, während diese Läufe noch rot oder unterwegs sind. Deshalb: erst alle Läufe am Pull-Request grün sehen, dann
mergen, und `ha-compat.yaml` vorher einmal für den Zweig starten (von Hand, mit Ja des Nutzers).

### Empfehlung im Einzelnen

1. **Freigeben, nach grüner GitHub-CI am Pull-Request:** den Stand `q7-gesamt` als Version 1.86.1. Umfang: die
   Korrekturen aus Q3, Q4, Q5 und Q6 und die Tests aus Q1 und Q2. Gilt für Home Assistant bis 2026.12.
2. **Nicht freigeben:** eine Aussage „läuft mit Home Assistant 2027.1“. Erst F2 schließen (ein kleines Paket, ohne
   echte Hardware machbar), dann den Compat-Lauf mit 2027.1.0 abwarten.
3. **Unverändert gesperrt:** DHCP-Bereich, DHCP-Optionen und Verteiler, Internet-Pause, Router ersetzen, die beiden
   Riegel der Selbstheilung. Selbstheilung auf keinem weiteren Router.
4. **Issue 361** erst schließen, wenn der Compat-Lauf auf GitHub für die Beta grün ist. Das Schließen bleibt beim Nutzer.
5. **Protokoll an der echten Anlage** erst nach dem Update einschalten (dann gilt die Korrektur zu IPv6 von Anfang an).

### Nächster konkreter Schritt

Mit dem Ja des Nutzers den Zweig pushen und einen Pull-Request öffnen, dort „Tests“ (3.13, 3.14, Panel, Browser),
hassfest, HACS und einmal „HA Compatibility Check“ abwarten. Sind alle grün: mergen, 1.86.1. Danach das Paket zu F2.

## Teil B: Praxisplan (nichts davon ist ausgeführt)

> **Abgelöst am 2027-01-01** durch [2027-01-01-praxisabnahme.md](2027-01-01-praxisabnahme.md). Bitte nach dem neuen Plan
> arbeiten: B2 und B3 sind anders als unten gesagt kein reines Lesen (B2 schaltet die Aufzeichnung ein, B3 löscht und
> braucht einen Neustart), und „Alles löschen“ ist keine Standardreaktion auf einen Fund. Der Text unten bleibt als
> Stand vom 31.12.2026 stehen.

Für alle Schritte gilt: nur mit Ja des Nutzers, vorher eine Sicherung von Home Assistant, kein Schritt während eines
Router-Updates. Die Schritte 1 bis 3 lesen nur. Jeder Schritt wird mit Datum und Ergebnis in `docs/TODO-ARCHIV.md`
festgehalten, bei einem Abbruch mit dem Grund in TODO.md.

### B1 · Speicher von rpcd über 24 Stunden (nur lesen)

Zweck: belegen, dass die Abfragen von Home Assistant den Dienst rpcd auf den Routern nicht langsam füllen. Frühere
Messungen liefen 3,2 und 1 Stunde ohne Leck, am Hauptrouter rund 2,4 bis 2,5 MB; die 24 Stunden wurden nie gemessen.

| | |
| :--- | :--- |
| Wo | Hauptrouter und ein Access Point, mit der heutigen Rechte-Datei, Abfragetakt unverändert |
| Wie | Auf dem Router selbst, jede Stunde: `grep VmRSS /proc/$(pidof rpcd)/status`, dazu `uptime` und `pidof rpcd`. 25 Messwerte je Router. Den Befehl startet der Nutzer oder gibt ihn frei; keine Änderung am Router außer einer Datei unter `/tmp` |
| Erwartet | Wert schwankt, steigt aber nicht stetig. Nach 24 Stunden höchstens 2 MB über dem Wert nach der ersten Stunde, und unter 10 MB. Die Prozessnummer von rpcd bleibt gleich (kein Neustart durch den Router). In `logread` kein „Out of memory“ |
| Abbruch | Wert über 30 MB, Anstieg um mehr als 1 MB je Stunde über drei Stunden, oder rpcd wurde vom Router beendet |
| Rückweg | Integration für diesen Router in Home Assistant deaktivieren (stoppt die Abfragen), auf dem Router `service rpcd restart`. Die Messdatei unter `/tmp` verschwindet beim Neustart |
| Bestanden | Beide Router erfüllen „Erwartet“. Dann den Punkt in TODO.md („Speicher von rpcd am Gateway einmal 24 Stunden messen“) ins Archiv |

### B2 · Protokoll nach einem Tag

Voraussetzung: Update auf den freigegebenen Stand ist eingespielt. Dann „Router-Meldungen aufheben“ einschalten.

| | |
| :--- | :--- |
| Ansehen | Seite „Protokoll“: Zahl der Einträge und Größe. Auf der Platte von Home Assistant die Dateien unter `.storage/openwrt_router_router_log/` |
| Erwartet | Größe im einstelligen MB-Bereich. Lücken am Hauptrouter mit UDP nahe null. In den Dateien kein Gerätename, keine MAC-Adresse, keine Adresse aus dem Heimnetz, IPv6 nur als Netz (`…::/64`). Dateien nur für den Besitzer lesbar (0600, Ordner 0700). Im Log von Home Assistant keine Warnung „Router log not tidied“ |
| Abbruch | Ein Name, eine MAC oder eine interne Adresse in einer Datei; Größe über 60 MB; die Warnung oben |
| Rückweg | Schalter aus (löscht nichts). Bei einem Fund „Alles löschen“ |

### B3 · Protokoll nach sieben Tagen

| | |
| :--- | :--- |
| Ansehen | Dasselbe wie B2, dazu das Alter der ältesten Zeile je Klasse und einmal „Ein Gerät löschen“ mit einem Testgerät |
| Erwartet | Größe unter 50 MB. Zeilen der kurzlebigen Klasse höchstens acht Tage alt, Warnungen noch da. Nach „Ein Gerät löschen“ taucht das Gerät auch zehn Minuten später und nach einem Neustart von Home Assistant nicht wieder auf. Welche häufigen Zeilen belanglos sind, wird notiert |
| Abbruch | wie B2, oder ein gelöschtes Gerät kommt zurück |
| Rückweg | wie B2 |
| Danach | Erst wenn B2 und B3 bestanden sind: „KI darf mitlesen“ einschalten und über den Zugang prüfen, dass kein Name und keine Adresse ankommt |

### B4 · Bedienung am Handy

Mit dem eigenen Handy (iPhone mit Safari, wenn vorhanden auch Android), Deutsch, in „Einfach“ und „Experte“.

| Schritt | Erwartet | Abbruch, wenn | Rückweg |
| :--- | :--- | :--- | :--- |
| 1. Vor dem Update die Zahl der Entitäten der Integration und drei Entitäts-IDs aus Automationen notieren | – | – | – |
| 2. Update über HACS, Home Assistant neu starten | Integration lädt, keine neue Reparaturmeldung, Zahl gleich oder höher, die drei IDs unverändert, keine Entität mit `_2` | eine Entität fehlt, heißt anders oder ist „nicht verfügbar“, obwohl der Router läuft | alte Version in HACS wählen, neu starten; sonst Sicherung zurückspielen |
| 3. Log nach „Cannot deploy ACL“ durchsuchen | kein Eintrag, oder nur bei Routern, bei denen die Rechte-Datei wirklich fehlt | die Rechte-Datei eines Routers ist nach dem Start verändert, ohne dass jemand zugestimmt hat | Option „Rechte automatisch einrichten“ ausschalten, Datei aus der Router-Sicherung zurückholen |
| 4. Panel am Handy öffnen, einmal neu laden | neues Panel ohne Leeren des Cache; nichts ragt über den Rand; jede Karte in „Einfach“ lässt sich aufklappen | altes Panel bleibt trotz Neuladen | Browser-Cache leeren; hilft das, ist die Cache-Version falsch gesetzt |
| 5. „Neue Geräte“: bei einem Gerät mit Vermutung zweimal schnell auf „Anderes Gerät, erlauben“ tippen | die Frage nach dem Namen bleibt stehen | das Gerät ist sofort erlaubt | „Zurücknehmen“ in „Schon entschieden“ |
| 6. „Router richtig aufstellen“: einen Testraum anlegen, zweimal schnell auf „Löschen“ tippen | der Raum ist weg, keine Fehlermeldung | – | Raum neu messen |
| 7. Ein WLAN an einem Test-Router ausschalten und ansehen | Dashboard-Karte, Details, Kurzinfo und Kachel „WLAN“ nennen es als aus, die anderen Router zählen weiter | ein eingeschaltetes Netz steht als „aus“ da | WLAN wieder einschalten |
| 8. Einen Router in Home Assistant neu laden, danach den Diagnose-Download ansehen | `configuration_api.probes_running` gleich 0; im Log kein „Task was destroyed but it is pending“ | ein Treffer | Home Assistant neu starten |

### B5 · Rücknahme an einem echten Access Point (eigene Freigabe je Schritt)

Nur an einem Access Point, nie am Hauptrouter. Diese Schritte ändern einen Router für wenige Minuten und brauchen
deshalb jeweils ein eigenes Ja.

| Schritt | Erwartet | Abbruch | Rückweg |
| :--- | :--- | :--- | :--- |
| Firewall: eine Regel „Gäste dürfen nicht an Port 9 im Heimnetz“ auf Probe, **nicht** bestätigen | Panel zählt herunter; nach etwa 165 Sekunden „nicht bestätigt, alte Regeln“; auf dem Router ist `uci changes firewall` leer | Router nach vier Minuten nicht erreichbar | Router neu starten: nichts war gespeichert |
| Dieselbe Regel, „Behalten“, dann „Rückgängig“ | „gespeichert“, Eintrag in „Änderungen“, danach wieder weg | ein Router „unklar“ | die Regel in LuCI löschen oder die Datei aus der Sicherung |
| WLAN-Passwort im Gäste-WLAN, das Passwort gibt der Nutzer ein | etwa eine Minute; alle Router „gespeichert“; Liste der fehlenden Geräte | „gemischt“ | mit demselben Passwort wiederholen |

### Was der Praxisplan nicht abdeckt

Volle Platte unter Home Assistant 2027.1 (nur an einer Test-Instanz mit erfundenem Router sinnvoll, Plan im Bericht zu
Q1), Bildschirmleser, und die gesperrten Funktionen. Für diese gibt es eigene Abnahmen in TODO.md.

## Wo die Einzelheiten stehen

Die Berichte der Pakete mit allen Befunden, Gegenproben und Protokollen liegen in der Projektablage unter
`qualitaet/q1` bis `qualitaet/q7` (nicht im Repository). Offenes aus der Phase steht in [TODO.md](../../TODO.md),
Erledigtes im [Archiv](../TODO-ARCHIV.md).
