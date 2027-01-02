# Archiv zur TODO-Liste

Hintergrund und Erledigtes, nach Themen. **Was noch offen ist, steht nur in der [TODO-Liste](../TODO.md)** oder unter
[Ideen](IDEEN.md); „Offen aus …“ in den Überschriften nennt, woher ein Punkt stammt. Was sich für Nutzer geändert hat,
steht im [Änderungsprotokoll](../CHANGELOG.md).

### TODO-Liste gebündelt (2026-12-30, docs/plans/enterprise-product-audit.md, Abschnitt 5)

- [x] Positivprobe der automatischen Erkennung: Am 2026-12-30 wurde ein neuer Router über „Entdeckt“ eingerichtet, mit
  „Rechte einrichten“ (docs/plans/2026-12-30-ap8-einrichtung-befunde.md).
- [x] rpcd-Speichermessung mit ACL v6: am 2026-10-27 an drei Routern gemessen, kein Leck, danach auch mit ACL v7
  ([Plan](plans/2026-10-28-ssh-polling-und-audit.md), B3 und AK6). Der Punkt stand nur noch versehentlich offen.
- **Überholt:** „Prod-Validierung v1.19/v1.20“ über 24 Stunden, dazu ist kein Ergebnis festgehalten. Den Stand gibt es nicht
  mehr, die Rechte-Datei hat Version 9. Dafür steht in TODO.md eine neue Messung.
- **Neu gefasst:** Der Rest der Hardware-Prüfung zu ACL v7. Offen bleibt „WLAN neu laden“ samt Kanalanzeige.
- Zusammengelegt, nichts gestrichen: Rundgang in der Companion-App, Prüfungen beim nächsten echten Ausfall, Startwerte nach
  vier Wochen, Abnahme der Selbstheilung.
- [x] Eigene Seite für die WLAN-Funkanalyse: [docs/wifi-rf.md](wifi-rf.md).

### Prüfung von 1.87.1 (2027-01-02, docs/plans/2027-01-02-pruefung-1.87.1.md)

Stand der Prüfung: b812c24, v1.87.1.

- [x] **Sicherung nur mit Bestätigung als Erfolg** (Befund A). Beleg: `enterprise/config/backupOrder.test.mjs`,
  Abläufe D1 bis D3, am Stand b812c24 rot.
- [x] **Wartezeit nach 429 in beiden Ansichten** (Repo-Check 2. Januar 2027, Befund D). Beleg:
  `enterprise/config/backupLock.ts`, `useBackupLock.ts`, Ablauf D4, am Stand b812c24 rot.
- [x] **Protokoll: in der Liste sagen, wenn ein gepackter Tag beschädigt ist** (Repo-Check 2. Januar 2027, Befunde B und
  C): Liste, Zahlen, „Einfach“ und KI nennen die betroffenen UTC-Tage, getrennt von Zeitlimit und weiterer Seite; fehlerhafte
  Zeilen und Dateinamen ohne gültigen Tag brechen nichts mehr ab. Tests: `tests/test_log_damage.py`,
  `tests/test_log_archive_integrity.py`, Browser-Abläufe A11 und B12.
- [x] **Wartehilfe der Browser-Tests wartet auch auf Promise-Prüfungen** (Paket 4). Beleg: `until()` in
  `tests/browser/kit.mjs`, acht Tests in `tests/browser/kit.test.mjs`, am Stand b812c24 sechs davon rot. C20 prüft jetzt auch, dass der
  Knopf vor der Eingabetaste den Fokus hat.
- [x] **Startassistent, Schritt „Anmelden“, nennt Ziel, Port und Schutz der Verbindung** (Paket 6), belegt durch
  `tests/test_setup_guide.py::test_login_step_names_the_connection_first`.
- [x] **Abgelehntes Zertifikat beim Namen genannt** (Paket 6), belegt durch
  `tests/test_setup_guide.py::test_rejected_certificate_is_named`.
- [x] **Gebautes Panel prüfen** (Paket 7): `scripts/check_panel_build.mjs` baut aus `package-lock.json` in einem leeren Ordner und
  vergleicht Dateiliste und jedes Byte mit `frontend/dist/`; im Lauf „frontend“ und in `scripts/test.sh frontend`. 22 Tests in
  `tests/panel_build/`, auch mit absichtlich veränderten Kopien und für beide Sprachen. Beschreibung: `docs/panel-language.md`.

### Repo-Check vom 2. Januar 2027 (docs/plans/2027-01-02-repo-check.md)

Stand der Prüfung: 6c23211c, nach v1.87.0.

- [x] **Protokollarchive: beschädigte Dateien und doppelte Zeilen** (Repo-Check 2027-01-02, Punkte 2A und 2C): Umgeschrieben wird nur,
  was vollständig lesbar ist, sonst 507 `files_left`; Archiv und liegengebliebene Vorlage zählen zusammen einmal. Tests:
  `tests/test_log_archive_integrity.py`.
- [x] **Abgelehntes Ja bleibt nach einem Absturz ein Nein** (Repo-Check vom 2027-01-02): Wunsch (`asked`) vor der Zustimmung
  (`settings`), neue Antwort `on_unclear`, geprüft mit dem Ende an jedem Zugriff auf die Datei
  (`tests/test_log_consent_steps.py`).
- [x] **Zufällig rote Release-Tests** (Repo-Check 02.01.2027, Lauf 53227624558): „Router ersetzen“ prüft „keine
  Weboberfläche“ und „schon zurückgekehrt“ getrennt und ohne feste Zeiten. Im Firmware-Test gelten die 30 Sekunden für alle
  Versuche samt Lesen der Antwort, und ohne `owut` hält der Lauf an. Beleg: `tests/test_replace_router.py`
  (`goes_back_in`), `tests/test_vm_scripts_q13.py` (`test_all_attempts_share_one_limit`,
  `test_the_limit_holds_while_an_answer_is_read`).
- [x] **Firewall-Tests hängen nicht mehr an einer Sekunde** (PR 370, Lauf 53263088190, 2027-01-02): Das nachgestellte Probefenster
  war 1 Sekunde lang, eine Pause des Rechners ließ es ablaufen, bevor der Test „behalten“ sagte. Jetzt läuft es nur in den Tests ab,
  die das prüfen. Beleg: `tests/test_firewall.py`, mit 0,9 Sekunden Pause vorher 15 rot, jetzt alle 123 grün, auch mit 2 Sekunden.
- [x] **Verbindungsart vor der Anmeldung** im Fenster „Entdeckt“ (Repo-Check vom 02.01.2027, Punkt 3), belegt durch
  `tests/test_config_flow_discovery.py` und `tests/test_setup_guide.py`.
- [x] **Tab und Umschalt+Tab bleiben im Dialog** (Repo-Check 2. Januar 2027, Punkt 5). Beleg: `enterprise/config/modalFocus.ts`, Abläufe C21
  (Export und Wiederherstellung) und C22, am Stand 6c23211c rot.
- [x] **Alle Knöpfe „Jetzt sichern“ bis zum Ende der Wartezeit gesperrt** (Repo-Check 2. Januar 2027, Punkt 5). Beleg:
  `enterprise/config/backupLock.ts`, Ablauf C23, am Stand 6c23211c rot.

### Korrekturrunde nach der unabhängigen Abschlussprüfung (2027-01-01, docs/plans/2027-01-01-korrekturrunde-1.87.0.md)

Stand der Prüfung: 7a80721, Manifest 1.87.0, nicht veröffentlicht.

- [x] **Schnelle Doppeltipps und Fokus** (Reste der Korrekturrunde, 2027-01-01): „Neue Geräte“ und „Konfiguration“ übergehen einen
  zweiten schnellen Tipp auf eben Erschienenes; in den Dialogen der Konfiguration bleibt der Fokus. Beleg: `brand/useSecondTap.ts`,
  `ConfigModal`, Abläufe C18 bis C20 (vorher rot).
- [x] **Befristete Zugänge: eine abgelehnte Verlängerung überlebt keinen Absturz** (Q8, Nachtrag 2027-01-01). Ein späteres
  Ende wird erst neben dem alten gespeichert (`asked`), nach dem Beleg an seiner Stelle; neue Meldung `end_not_proven`.
  Geprüft in `tests/test_timed_access_proven_q8.py`.
- [x] **Widerruf und Löschen nur mit Beleg bestätigen** (Korrekturrunde nach der unabhängigen Prüfung von 1.87.0, 2027-01-01): nicht
  erreichbare Einstellungsdatei ergibt 507, Reste beim Löschen werden gesagt (`files_left`, `may_return`, Hinweise `not_deleted` und `router_gone`),
  gelöschte Einträge kommen nach einem Absturz nicht wieder, Zusammenfassung und Suche zählen einmal
  (`tests/test_log_proven_delete_q9.py`).
- [x] **WLAN-Passwort: fehlende Angaben zum Funkstatus gelten nicht mehr als „aus“** (01.01.2027, Abschlussprüfung, Befund
  D). Beleg: die vier Gegenproben der Prüfung (vorher 3 rot, nachher 4 grün), `tests/test_wifi_pass_shell_q10.py` und
  `tests/test_wifi_password_q10.py` (59 Tests, am alten Stand 25 rot), `scripts/openwrt_vm_wifi_password_test.py`, Fall
  „unobserved“. Mit den alten Befehlen blieb ein WLAN auch auf echtem OpenWrt 25.12.7 nach dem Rückweg stumm.
- [x] **Praxisplan P6 berichtigt** (01.01.2027): Home Assistant bestätigt das WLAN-Passwort selbst, das Panel zu schließen
  verhindert es nicht.
- [x] **Alte Antwort nach dem Umschalten** (Korrekturrunde 1.87.0, Punkt 5). Beleg: `LatestRead.hold` und `ReadOrder` in
  `brand/latestRead.ts`, `src/brand/latestRead.test.mjs`, Abläufe C15 (deutsch und englisch, 360 und 1280 Pixel) und C16
  (sieben Karten) in `tests/browser/bedienung.test.mjs`; am Stand 7a80721 alle elf rot.
- [x] **Gemeinsame Störung nur mit belegter Richtung** (Korrekturrunde 1.87.0, Punkt 5). Beleg: `uplinkGuess`,
  `sharedCause.ts`, Tests „shared spot: only an uplink with evidence …“ und „map lines“.
- [x] **Auslastung: Grenze 90 % eingeschlossen, keine Warnung bei getrennter Leitung** (Korrekturrunde 1.87.0, Punkt 5).
  Beleg: `lineFull` in `useAlerts.ts`, zwei Tests in `src/simple/status.test.mjs`.
- [x] **Dieselbe Lücke in den Schaltern des Protokolls** (beim Zusammenführen gefunden): Nach einer Ablehnung fragt die Karte neu;
  ein zweiter Tipp in dieser Zeit konnte von der alten Antwort überdeckt werden. Beleg: `useReadOrder` in
  `log/LogSettingsPanel.tsx`, Ablauf C17, ohne den Schutz rot.
- [x] Später Rückruf nach Neuanmeldung mit derselben `entry_id`: `InternetLogEngine` vergleicht den Coordinator, nicht
  nur die ID; eine laufende eigene Internetprüfung endet mit ihrem Router; `OpenWrtCoordinator.detach` löst beim Entladen
  Ausfall-Meldung, Internet-Protokoll, Protokoll und Reparaturhinweise. Tests: `tests/test_late_callbacks_q12.py`.
- [x] Firmware-Test: HTTP 500 des Paketindexes von OpenWrt. Begrenztes Nachfragen nur beim Lesen, dauerhafter Fehler
  bleibt rot. Nebenfund: „a damaged download fails“ war auch grün, wenn der Server 500 meldete; jetzt muss die
  Prüfsumme der Grund sein. Tests: `tests/test_vm_scripts_q13.py`.
- [x] OpenWrt-Tests zu WLAN-Passwort und „Router ersetzen“: Kam ein Paket für den Test selbst nicht an, liefen sie weiter
  und meldeten bis zu 19 Folgefehler. `/etc/apk/world` nennt ein Paket auch, wenn sein Download scheiterte. Jetzt brechen
  sie mit `packages not installed` und dem Namen des Servers ab, weiter rot (`add_packages`).
- [x] „no shell on the serial console“: Ging beim Hochfahren ein Anführungszeichen unserer eigenen Zeile verloren,
  wartete die Shell auf das Ende des Textes. Jetzt beendet Strg+C das. Auf echtem OpenWrt in QEMU nachgestellt.
- [x] `KeyError: 'confirm'`: lokal nachgestellt mit dem `mkdir` der Rust-coreutils 0.8.0 (182 von 3000 Wettläufen mit zwei
  Gewinnern, GNU 0, BusyBox auf OpenWrt 0 von 1000). Die Änderung aus PR 367 behebt die Ursache; neuer Test hält sie fest.

### Qualitätsphase Q8 bis Q14 (2027-01-01, docs/plans/qualitaet-q8-q14/Fortschritt.md)

- [x] **Befristete Zugänge: ein Ende gilt erst, wenn es auf der Platte steht** (Q8). `store_guard.async_save_surely` und
  `async_save_or_later` lesen die Datei nach dem Schreiben zurück; ein abgelehntes Ende kommt weder nach einer Minute
  noch beim Beenden von Home Assistant zurück. Sperre je Schalter (`RemoteTimers.order`): zwei Aufträge, ein fälliges
  altes Ende und Schalten von Hand laufen nacheinander. Beleg: `tests/test_timed_access_proven_q8.py` (55 Fälle), auch
  mit Home Assistant 2027.1.0b0.
- [x] **Fünf weitere Listen mit einem Abruf zur selben Zeit** (Q11, Nachtrag). Internet-Pause, Änderungen,
  WLAN-Nachtruhe, Urlaubsmodus und Neue Geräte starten keinen Abruf mehr neben einem offenen, und eine überholte Antwort
  ersetzt keine neuere. Beleg: `useFreshLoad` in `brand/useLatestRead.ts`, Ablauf C14 in
  `tests/browser/bedienung.test.mjs` (mit dem alten Stand rot: drei bis vier Abrufe statt zwei).
- [x] **„Unklar“ auch in den Karten mit eigenem Zustand** (Q11, Nachtrag). Nach 502, 504 oder abgebrochener Verbindung
  sagen Änderungen, Portfreigaben, VPN-Geräte, WLAN-Nachtruhe, Urlaubsmodus, Neue Geräte, Internet-Pause, WLAN-Passwort,
  Firewall, DHCP und Router ersetzen „noch keine Bestätigung“ statt „versuche es noch einmal“. Abrufe und eine klare
  Ablehnung behalten ihren Satz. Beleg: `brand/unconfirmedCards.test.mjs` (12 Fälle), Aufrufstellen mit `isUnconfirmed`.
- [x] **Fragen in der WLAN-Abstimmung mit der Tastatur** (Q11, Nachtrag). „Nachbar-WLANs suchen“ und „Automatische
  Kanalwahl einschalten“: Der Fokus liegt in der Frage auf „Abbrechen“, Escape bricht ab, danach liegt er wieder auf dem
  Knopf. „Verschlüsselung einrichten“ schließt mit Escape, solange nichts getippt ist und am Ende. Beleg: `useAsk` und
  `AskBox` in `wifitune/TuneView.tsx`, `escape` in `ConfigModal`, je ein zweiter Ablauf B3 und B6 in
  `tests/browser/fachleute.test.mjs`. Die Dialoge der Konfiguration geben den Fokus beim Schließen an den Knopf zurück.
- [x] **Abtippen auf Englisch** (Q11, Nachtrag). `node tests/browser/abtippen.mjs --lang en` am Stand 3c51b01: 31 von 31
  Bereichen, 2171 Eingaben, 533 Dialoge oder Aufklappbereiche, kein Befund.
- [x] **Fokus nach dem Schließen in „Einst.“** (Q11, Nachtrag). Angesehen: Alle 59 Hinweise stammen aus den
  Fachbegriffen. Dort öffnet ein verwandter Begriff im Fenster den nächsten; nach dem Schließen liegt der Fokus auf dem
  Begriff in der Liste, der das Fenster geöffnet hat. Das ist richtig, der Knopf im Fenster ist mit ihm verschwunden.
  Der Abtipp-Lauf wertet das jetzt so (`tests/browser/abtippen.mjs`, `focusBack`).
- [x] **Abgelehnter Auftrag ohne sichtbare Meldung** (Q11, Nachtrag). Die WLAN-Abstimmung zeigte die Meldung, aber nicht
  als Hinweis, den ein Vorleseprogramm ansagt. Jetzt `role="alert"` in `wifitune/TuneView.tsx`.
- [x] **Abtippen am Handy: vier Meldungen** (Q11, Nachtrag). Angesehen bei 360 Pixeln: Die drei Befunde „Tastatur wirkt
  anders als der Tipp“ (Neue Geräte, Firewall, VPN) betrafen Knöpfe in zugeklappten Bereichen. Der Browser meldet für sie
  eine Größe, obwohl niemand sie sieht; der Lauf tippte an der Stelle auf etwas anderes. Am Panel ist nichts falsch. Der
  Lauf prüft jetzt mit `checkVisibility` und nennt die Bereiche auch am Handy beim Namen.
- [x] **Probe eines einzeln entladenen Routers abbrechen** (Q12). Das Entladen eines Eintrags beendet die
  laufende Probe seines Routers, vergisst die wartende und verwirft späte Antworten, auch nach einem Neuladen desselben
  Eintrags. Beleg: `ConfigurationManager.release_router` in `config_api.py`, Aufruf in `EnterpriseCore.forget_entry`,
  acht Fälle in `tests/test_unload_one_router_q12.py` (vorher 6 rot).
- [x] **Reste nach dem Entladen bei Protokoll, Selbstheilung, Kanalwahl und Nachtruhe zählen** (Q12). Je
  20 Runden, kein Wachstum, kein Befehl an einen entladenen Router. Beleg: `tests/test_unload_counts_engines_q12.py`
  (13 Fälle), `tests/test_unload_counts_q12.py` (4 Fälle, davon ein Lauf mit 120 Runden).
- [x] **Reste nach dem Entladen bei den übrigen Modulen zählen** (Q12, Nachtrag): Urlaubsmodus, Neue Geräte,
  Wochenbericht, Internet-Protokoll und Master-Router, je 20 Runden, kein Wachstum, ein Timer und ein Zuhörer je Home
  Assistant. Beleg: `tests/test_unload_counts_rest_q12.py` (11 Fälle). Dabei gefunden und behoben: Eine Abfrage, die
  nach dem Entladen eines Routers endete, machte ihn im Internet-Protokoll wieder zum Hauptrouter und startete einen
  eigenen Internet-Test (`InternetLogEngine.observe` nimmt nur noch Router an, die es speisen; vorher 1 Fall rot).
- [x] **Router-Protokoll: UDP-Empfänger nach dem letzten Router** (Q12, Nachtrag). Entschieden: Der eigene Empfänger
  gibt den Port mit dem letzten Router sofort frei und öffnet ihn mit dem nächsten wieder; der Empfänger des Security
  Centers bleibt unberührt. Beleg: `RouterLog.detach` und `_async_sync_receiver`,
  `test_router_log_twenty_rounds_of_routers_coming_and_going`.
- [x] **Kanalwahl: Nacht ohne geladenen Router** (Q12, Nachtrag). Eine Nacht, in der kein Router geladen ist, schreibt
  keinen Eintrag und speichert nicht; antwortet ein geladener Router nicht, steht weiter „unvollständig“ da. Beleg:
  `fleet.fleet_loaded`, zwei Fälle in `tests/test_unload_counts_engines_q12.py`.
- [x] **Nachtruhe: Schreibbefehl beim Entladen** (Q12, Nachtrag). Der Befehl, der schon am Router ist, läuft zu Ende;
  die Poll-Anfrage an den entladenen Coordinator entfällt. Beleg:
  `test_night_rest_a_write_under_way_when_its_router_unloads`.
- [x] **Zusatzfälle `test_zwanzig.py` in die reguläre Suite übernommen** (Q12): Neuladen und letztes Entladen
  mit je 20 Runden in `tests/test_unload_counts_q12.py`.
- [x] **Python-3.13-Lauf prüft ein altes Home Assistant** (Q13). Der Lauf bleibt: er deckt die Reihe 2026.2
  ab (pip löst 2026.2.3 auf). Die genaue Untergrenze 2026.2.0 prüft der neue Lauf `ha-floor`. Der Release-Ablauf wartet
  jetzt auf beide Python-Läufe, die Browser-Abläufe und, wenn nötig, auf die Beta. Belegt: volle Suite lokal gegen
  2026.2.0 (17 725 bestanden), 2026.2.3 (17 865), 2026.12.4 (17 880), 2027.1.0b0 (17 869), je nur der IPv6-Test des
  Containers rot; `tests/test_release_gate_q13.py` (136), `tests/test_test_env_q13.py` (4).
- [x] **DeviceInfo-Warnung im Test der Selbstheilungs-Entitäten** (Q13). `tests/test_heal_entities_v1530.py`
  vergleicht über `info_dict`; die Warnung „compares a DeviceInfo to a mapping“ (endet mit HA 2027.12) ist weg.
- [x] **WLAN-Passwort: Ein WLAN, das beim Vorbereiten gerade erst startet, wird abgewartet oder die Änderung abgelehnt**
  (Q10). Beleg: `tests/test_wifi_pass_shell_q10.py` (vorher 10 von 31 rot, nachher 31 grün),
  `tests/test_wifi_password_q10.py`, und in der virtuellen Maschine mit OpenWrt 25.12.7
  `scripts/openwrt_vm_wifi_password_test.py`, Fall „starting“: mit den alten Befehlen wurde nur eines von zwei WLANs
  überwacht, mit den neuen beide.
- [x] **Doppeltipp, verlorene Antwort und Neuladen für Portfreigaben, VPN-Geräte, feste Adressen und Router-Updates**
  (Q10): 21 Tests in `tests/test_write_matrix_*_q10.py`. Ein Fund behoben: doppelte Kopie in „Gelöscht“ nach einem
  unbestätigten Löschen (`port_edit._copy_shape`).
- [x] **Liste „Kabelgeräte und ausgeschaltete Geräte“ ohne Antwort** (2027-01-01, Q11.1). Ein Abruf zur selben Zeit, die
  neueste Antwort bleibt, „Erneut versuchen“ nach 90 Sekunden. Beleg: Abläufe C7 bis C9 in
  `tests/browser/bedienung.test.mjs` (vorher rot, jetzt grün), `src/brand/latestRead.test.mjs`, Prüfskript
  `panel-diagnose.cjs` vorher mit Fund „Ältere Antwort verdrängt neuere Daten“, danach ohne.
- [x] **Rat nach einer Zeitüberschreitung beim Schreiben** (2027-01-01, Q11.2). 502, 504 und abgebrochene Verbindung heißen
  „unklar“, ohne „Erneut versuchen“. Beleg: Abläufe C10 bis C13 (deutsch und englisch, 360 und 1280 Pixel),
  `src/brand/actionState.test.mjs`.
- [x] **Zeitgrenze beim Lesen für die Enterprise-Module und das Internet-Protokoll** (2027-01-01, Q11.3). Beleg: Abläufe L1
  bis L3 in `tests/browser/lesewege.test.mjs` (19 Tests, vorher 7 rot), `src/brand/enterpriseReads.test.mjs` (23 Tests).
- [x] **Abtippen der Ansicht „Experte“ zu Ende geführt** (2027-01-01, Q11.4). `tests/browser/abtippen.mjs` schreibt nach
  jedem Bereich einen Zwischenstand und setzt nach einer Unterbrechung fort; einmal ganz durchgelaufen auf Deutsch bei
  1280 Pixeln: alle 31 Bereiche. Zahlen und die Liste der Dialoge stehen im Bericht Q11.

### Speichern bei voller Platte unter Home Assistant 2027.1 (2026-12-31)

Geprüft mit nachgestellten Routern und einem Speicher, der wie Home Assistant 2027.1 einen Schreibfehler meldet, je unter
Home Assistant 2026.12.4 und 2027.1.0b0 (`tests/test_store_disk_full_router_edits.py`,
`tests/test_store_disk_full_housekeeping.py`). Nicht an der echten Anlage.

- [x] **Speichern ohne Fehlerbehandlung in den übrigen Modulen.** Vorher nachgestellt: Nach dem Löschen einer Portfreigabe,
  dem Zurückholen und dem Entfernen eines VPN-Geräts meldete das Panel „repair_running“, obwohl der Router die Änderung
  hatte; Schalten von Hand und das Ende einer Zeit warfen einen Fehler. Jetzt gilt in `port_edit`, `vpn_devices` und
  `remote_timer`: Was der Rückweg ist, wird vor dem Router-Aufruf gespeichert, sonst wird nichts geändert (`not_stored`,
  `store_guard.async_save_surely`). Nach dem Router-Aufruf zählt dessen Antwort, geschrieben wird eine Minute später noch
  einmal (`async_save_or_later`). Die Module ohne Router-Zugriff: letzter Schreibvorgang still (`client_engine`,
  `core_audit`, `diag_store`, `internet_log_engine`, `net_engine`, `rf_store`, `router_registry`, `security_center`,
  `version_store`, `release_monitor`), Eingabe gilt nur gespeichert (`device_records`, `traffic_engine`),
  `router_log_engine` zeigt „write_failed“. `emergency_sheet`, `panel_layout` und `placement` waren schon richtig (erst
  schreiben, dann übernehmen) und haben jetzt einen Test.

### Code-Audit (2026-12-30)

Geprüft mit nachgestellten Routern, nicht an der echten Anlage.

- [x] Eine Regel für den Hauptrouter: `topology_mesh.gateway_keys` für Topologie, Internet-Nutzung, Portfreigaben, DHCP, Firewall
  und „Mein Internet geht nicht“ (`tests/test_gateway_choice.py`). Vorher fehlte er bei einem Ausfall der Leitung, weil das
  Gedächtnis nach MAC und nicht nach Eintrag geführt wird. Es wird jetzt mit jeder Abfrage gepflegt, nicht nur bei offenem Panel.
- [x] „Mein Internet geht nicht“: Werte von vor einer fehlgeschlagenen Abfrage sind keine Ursache.
- [x] Wochenbericht: Zeiträume sind halboffen, ein Vorfall am Rand zählt nur in der Woche, in der er andauerte.
- [x] Internet-Nutzung: echte Tageslänge bei der Zeitumstellung.
- [x] Testdoppel für `reset_ssh_fallback_flag` und Hintergrundaufgaben berichtigt, keine Warnung unterdrückt.
- [x] Netz-Ampel: ohne gemessenes Internet keine Farbe (Entscheidung des Nutzers, `docs/plans/2026-12-30-netz-ampel-gruen.md`).
- [x] Modulschlüssel an die Registrierung gebunden (P1): Der Core gibt einen Schlüssel nur noch gegen den Nachweis der eigenen
  Anmeldung heraus (`registration`), sonst Ablehnung `module_not_owner`. Alle sieben Module umgestellt, die Schlüssel und damit
  die Pseudonyme sind dieselben wie vorher (`tests/test_core_module_key_caller.py`, `tests/test_module_key_binding.py`).
  Plan mit Ergebnis: `docs/plans/2026-12-30-modulschluessel-bindung.md`.

### WLAN-Passwort: seltener roter Test (2027-01-01, Qualitätsphase Q10)

- [x] `test_confirm_and_cancel_at_the_same_moment_end_one_way` war in GitHub viermal rot, lokal nie. Ursache: der
  nachgestellte Router, nicht `wifi_pass_shell.py`. Die Spur des Laufs an PR 367 zeigt, dass `mkdir` für dasselbe
  Verzeichnis zweimal Erfolg meldete („decided 0“ von zwei Shells). Das kann der Systemaufruf nicht; die Läufe in GitHub
  nutzen Ubuntu 26.04 mit dem `mkdir` der Rust-coreutils, lokal GNU. Auf dem Router entscheidet BusyBox mit dem
  Systemaufruf. Der nachgestellte Router hat jetzt ein eigenes `mkdir`, das genau das tut (`tests/wifi_shell_router.py`);
  der Test und seine Erwartungen sind unverändert.

### Zustandsmeldungen, drei Erweiterungen (2027-01-01, docs/status-claims.md)

Alles mit nachgestellten Routern geprüft, nichts an der echten Anlage.

- [x] Gemeinsame Störung als eine Meldung in „Einfach“ und den Dashboard-Karten, einzelne Meldungen eingeklappt, ohne
  Network Intelligence; vier nachgestellte Router in einer Reihe, dazu Hauptrouter und Switch als Stelle
  (`sharedCause.ts`, `status.test.mjs` „shared spot“, vier Fälle).
- [x] „Einfach“ nennt das Alter der Geräteliste (`meta.devices_as_of`) und mit Client-Stabilität kurze Abbrüche je Gerät
  seit der vorigen vollen Stunde (`attributes.recent_drops`), ohne Router-Aufruf (`tests/test_devices_as_of.py`,
  `status.test.mjs`).
- [x] Auslastung des Anschlusses gegen den eingetragenen Tarif, Optionen `line_down_mbit` und `line_up_mbit`; ohne
  Eintrag wie bisher (`tests/test_line_tariff.py`, `status.test.mjs`).

### Zustandsmeldungen (2026-12-30, docs/status-claims.md)

Alles mit nachgestellten Routern geprüft, nichts an der echten Anlage.

- [x] Router-Abfrage, WAN-Zustand und Internet-Prüfung getrennt: ein stummer Hauptrouter ist kein „Kein Internet“
  (`status.test.mjs`, `tests/test_status_truth.py`). Vorher scheiterten 11 von 13 neuen Tests.
- [x] Home Assistant prüft das Internet selbst, wenn die Abfrage eines Hauptrouters scheitert; kein zusätzlicher Router-Aufruf,
  gemessen mit vier nachgestellten Routern (`tests/test_internet_log_engine.py`, `tests/test_status_truth.py`).
- [x] Alte Geräte heißen „zuletzt gesehen“, zählen getrennt und lösen keine Hinweise aus; letzter Empfang ist kein aktueller Wert.
- [x] Viele Geräte sind ein Hinweis, keine Überlastung; Auslastung gegen die Geschwindigkeit der WAN-Buchse statt 900 Mbit/s.
  Kennungen der Meldungen unverändert.
- [x] Neue Geräte: Vermutung ist keine Entwarnung, „Sperren“ nur mit Sperre, Bestätigung des Routers im Text
  (`newcomers.test.mjs`, `tests/test_new_devices.py`).
- [x] „Mein Internet geht nicht“ rät nicht zum Stromziehen, während ein Router seine Firmware schreibt
  (`tests/test_internet_help.py`).
- [x] Rechte jeder Route als normaler Benutzer festgehalten: 98 schreibende Aufrufe, 4 begründete Ausnahmen, 86 lesende
  (`tests/test_view_rights_contract.py`).
- [x] **Ausgeschaltete WLANs im Panel kennzeichnen** (2026-12-31, Q4 der Qualitätsphase). Details, Kurzinfo, Dashboard-Karte,
  WLAN-Leuchten und der KI-Zugang (`router_detail`, `radio_plan`) unterscheiden „aus“, „an ohne Verkehr“ und „Router
  antwortet nicht“; ein ausgeschalteter Eintrag verdeckt keinen laufenden, in beiden Reihenfolgen. Belegt durch
  `cards/cards.test.mjs`, `simple/simple.test.mjs`, `devices/devices.test.mjs`, `utils/format.test.mjs`,
  `tests/test_llm_tools.py` und `tests/test_status_four_routers.py`. Die Router-Karte selbst zeigt keine WLAN-Namen.

### Bedienung für Laien und Fachleute (ab 2026-12-30, docs/plans/enterprise-product-audit.md, Abschnitt 9)

- [x] Plan: Bestandsaufnahme aller Funktionen und Durchsicht beider Ansichten, 33 Befunde, 14 Schritte.
- [x] Schritt 0: Mess-Skript `scripts/ux_audit.cjs` (191 Messungen in fünf Größen).
- [x] Schritt 1: ein gemeinsamer Baustein für Fehlertexte (`brand/plainError.ts`), kein Code mehr im Satz beim Laden des Panels
  und in „Diagnose“ und „Stabilität“.
- [x] Schritt 2: Hinweis „Anmeldedienst antwortet nicht“ in Alltagssprache, Befehle für `apk` und `opkg` getrennt, aus derselben
  Quelle wie im Startassistenten (`setup_guide.install_commands`). Geprüft mit Tests, nicht an einem echten Router.
- [x] Schritt 4: Kachel „WLAN“ und der Satz „Du musst nichts tun“ in „Einfach“, aus der letzten Abfrage. Geprüft mit Tests und im
  Browser mit Beispieldaten, nicht am echten Panel.
- [x] Schritt 5: „Was möchtest du tun?“ mit sieben Aufgaben, die vorhandene Zeilen öffnen, und „Alle Router jetzt sichern“ (U11).
  Geprüft mit Tests und im Browser mit Beispieldaten, keine echte Sicherung ausgelöst.
- [x] Schritt 7: Sprung „In „Experte“ öffnen“ in jeder Zeile, die dort ein Gegenstück hat, und der Name aus „Einfach“ im Tab (U12,
  U13). Jeder Sprung im Browser mit Beispieldaten geprüft; ein Test verlangt für jede neue Zeile ein Ziel.
- [x] Schritt 8: Fachwörter in „Einfach“ (U15, U16): Zeile „Begriffe:“ unter jeder Karte, neun neue Erklärungen, Test über die Texte
  der Karten. Geprüft im Browser mit Beispieldaten bei 320 und 1000 px.
- [x] Schritt 11: Seite zur WLAN-Funkanalyse, TODO-Liste gebündelt (Abschnitt „TODO-Liste gebündelt“).
- [x] Schritt 12: zwanzig Abläufe, je zehn für Laien und Fachleute, als Test im echten Browser mit Beispieldaten
  ([docs/browser-tests.md](browser-tests.md)), neuer Lauf „browser“ in GitHub. „Router hinzufügen“ ist ein Dialog von Home
  Assistant und wird in Python geprüft. Offen bleibt, was nur an echten Geräten geht; es steht dort in der letzten Spalte.
- [x] Schritt 6, erster Teil: gemeinsame Worte für den Zustand einer Aktion (`brand/actionState.ts`, `useActionState`,
  `ActionNote`), Zeitgrenze von 90 Sekunden für lesende Anfragen über `apiRequest` (`api.withReadLimit`). Angeschlossen: „Aufwecken“ und das
  Notfallblatt. Geprüft mit Tests, nicht im Browser an einer echten Anlage.
- [x] Schritt 13: Abschlussbericht mit Nachmessung ([plans/enterprise-product-audit-abschluss.md](plans/enterprise-product-audit-abschluss.md)).
- [x] **Test für den gemeinsamen Zustand einer Aktion im Browser** (2026-12-31, Q6 der Qualitätsphase). Abläufe C3 und C4
  in `tests/browser/bedienung.test.mjs`: zweiter Tipp ohne zweiten Auftrag, „dauert länger“ nach 8 Sekunden, kein Abbruch
  nach drei Minuten, Antwort nach dem Schließen der Karte. C1 und C2 prüfen die Zeitgrenze von 90 Sekunden beim Lesen.
  Gegenprobe: Ohne den Schutz in `useActionState.ts` und mit höherer Zeitgrenze in `api.ts` werden C1, C2 und C3 rot.

### Gemeinsames Protokoll (2026-12-30, docs/log.md, docs/plans/2026-12-30-protokoll.md)

- [x] Router-Meldungen einordnen, bereinigen, zusammenfassen und in Tagesdateien aufheben, ab Werk aus.
- [x] Seite „Protokoll“ mit Suche und Filter, „Was ist passiert?“ in „Einfach“, deutsch und englisch.
- [x] Werkzeuge `log_summary` und `log_search` für den LLM-Konnektor, eigener Schalter.
- [x] UDP 5514 als Lückenfüller, auch ohne Security Center.
- Geprüft mit Tests, im Browser und im Test-Home-Assistant mit zwei nachgestellten Routern, nicht an echten Routern.
- [x] **Ein Nein gilt sofort, ein Ja erst nach dem Speichern** (Qualitätsphase Q9): Antwort 507 `not_stored` mit Grund,
      Hinweis im Panel bis zum geprüften Nachspeichern, KI-Werkzeuge prüfen die Freigabe nach jedem Warten.
- [x] **Verlorene Zuordnung wird gesagt:** `mapping_lost` im Status, Löschantwort mit `complete: false`, endet nach 90 Tagen.
- [x] **Tagesgrenze über Neustarts** und **keine doppelten Einträge nach einem Abbruch:** Lesestand und Zähler in
      `position.json` neben den Einträgen, ein Teil ganz oder gar nicht.
- [x] **Datenschutzregeln erneut geprüft**, ohne Fund; Fristen auf die Millisekunde.
- [x] **Öffentlicher Helfer „was steht auf der Platte“:** `store_guard.async_on_disk` und `NOTHING`, vom Protokoll benutzt.
- Geprüft mit `tests/test_log_durable_q9.py` (59 Tests, davon 48 von 53 am Stand davor gescheitert), den acht Zusatztests
  des Prüfpakets (vorher 8 gescheitert, nachher 8 bestanden), zwei Panel-Tests und zwei Browser-Abläufen in B12. Nicht
  geprüft: echte Router, eine wirklich volle Platte.

### Einrichtung von ap8 über „Entdeckt“ (2026-12-30, docs/plans/2026-12-30-ap8-einrichtung-befunde.md)

- [x] Router über die gefundene Karte eingetragen, mit „Rechte einrichten“. Der Ablauf war fehlerfrei, die Befunde stehen im Plan.
- [x] Paket 1: WLAN-Schalter stehen auf „aus“, wenn der Funk am Router aus ist; Einschalten nennt den Grund.
- [x] Paket 2: Rechteprüfung kennt andere Namen der WLAN-Schnittstellen und sagt, wenn das WLAN aus ist; Hersteller auf der
  Karte „Entdeckt“; Hinweis auf die Anmeldung per SSH; „FRITZ!Box“ mit Ausrufezeichen.
- [x] Paket 3: Anmeldung eines Routers über „Neu konfigurieren“ ändern; lesende Einstellungen beim Hinzufügen übernehmen.
- [x] Nachprüfung am echten Router mit 1.85.0: WLAN-Schalter stehen bei ausgeschaltetem Funk auf „aus“, mehrere Stunden und drei
  Neustarts der Integration ohne Fehler. Dabei gefunden und behoben: „Topology Status“ zählte ausgeschaltete WLANs als aktiv.

### Echte Prozessor-Auslastung (2026-12-28 und 2026-12-29)

- [x] Mit Ja des Nutzers gebaut: Rechenzeit aus `/proc/stat` zwischen zwei Abfragen, Leserecht in der Rechte-Datei (v9), Sensor
  „CPU-Auslastung“, Anzeige im Panel, Drosselung und Hinweise. Die Vorprüfung der Selbstheilung und die Pause der Funkanalyse
  gehen weiter nach dem Load, weil ihre Grenzen dafür gemessen und geprüft sind.
- [x] Leserecht am 2026-12-29 mit Ja des Nutzers über den Reparaturhinweis ergänzt, zuerst an ap4, dann an den fünf übrigen
  Routern mit eigens freigegebener Rechte-Datei. Alle sieben Router zeigen seitdem einen Wert, zwischen 2 und 13 %.
- [x] Mit „CPU-Last“ verglichen: An ap3 sprang sie bis auf 89 %, an ap2 bis auf 70 %, die echte Auslastung blieb dabei bei
  höchstens 9 und 7 %. Die Schübe sind dort ein Messeffekt. An ap7 traten seit 28.12. abends keine Schübe mehr auf, dort ist
  der Vergleich deshalb nicht gemacht. (docs/plans/2026-12-21-wlan-funkanalyse-last.md, 6.1)

### Funkanalyse an ap3 (2026-12-28, docs/plans/2026-12-21-wlan-funkanalyse-last.md)

- [x] Nach 24 Stunden ausgewertet, samt Gegenprobe ohne Funkanalyse (Abschnitt 6.1): Sie belastet den Router nicht messbar.
- [x] **Lastschübe an Access Points:** sehr wahrscheinlich ein Messeffekt des Load-Werts, der nach dem Aus- und Einschalten
  von WLANs auftritt. An ap3 mit Ja des Nutzers eine Minute gelesen: 90 % Leerlauf, kein auffälliges Programm. Am Router ist
  nichts zu tun. Mit der echten Auslastung am 2026-12-29 an ap3 und ap2 bestätigt.
- [x] WiFi-Status „Bereit“ an der echten Anlage in den Diagnosedaten gesehen, ohne Lesefehler.

### Urlaubsmodus (2026-12-28, docs/vacation-mode.md)

- [x] Mit 1.76.0 an der echten Anlage angesehen: WLANs mit Kameras und Meldern gesperrt, ebenso die Freigaben zu Home Assistant
  und zum Router; der Zugang von unterwegs wurde erkannt.
- [x] Mit Ja des Nutzers einmal gelaufen, nur das Gäste-WLAN, 12 Minuten: auf sechs Routern aus und von selbst wieder an, alle
  WLANs mit Trägersignal, die Nachrichten kamen auf dem Handy an. Ein Router, dessen Gäste-WLAN vorher aus war, blieb aus.
- [x] **WLAN stumm neben einem Mesh:** Am selben Router, an dem das Gäste-WLAN früher stumm blieb, sendet es nach dem
  Einschalten jetzt von selbst.
- [x] Fund: Die WLAN-Liste eines Routers war nach dem Schalten bis zu 10 Minuten unvollständig; behoben (`HOSTAPD_SETTLE_S`).

### Firewall (2026-12-28, docs/firewall.md)

- [x] Auswertung „wer darf wohin“ für alle Router, Hinweise mit Lösung, Unterschiede zwischen Routern.
- [x] Ändern mit Vorschau, drei Minuten Probe, Rückweg auf dem Router und „Rückgängig machen“; ab Werk aus.
- [x] Auf OpenWrt 25.12.7 in der VM mit echtem Verkehr geprüft (`scripts/openwrt_vm_firewall_test.py`).
- [x] In der Liste „Änderungen“ mit „Rückgängig“, für alle Router eines Drucks zugleich (docs/changes.md).

### Änderungen zurücknehmen (2026-12-28, docs/changes.md)

- [x] Liste aller Änderungen mit „Rückgängig“ in der Zeile, in „Einfach“ und „Experte“.
- [x] Im Test-Home-Assistant gegen OpenWrt 25.12.7 in der VM geprüft: WLAN, WireGuard, DynDNS, VPN-Zugang, Portfreigabe, Dienst;
  Ansicht auf Rechner, iPad und Handy.
- [x] Am echten Router (1.76.0, mit Ja des Nutzers): Gäste-WLAN an einem Access Point aus und im Panel mit „Rückgängig“
  wieder an. Danach meldete der Router das WLAN mit Trägersignal, alle verbundenen Geräte waren noch da.

### Urlaubsmodus (2026-12-28, docs/vacation-mode.md)

- [x] Karte in „Einfach“, Tab in „Experte“, Schalter, Nachrichten, Rückblick. Ab Werk aus.
- [x] Geprüft im Test-Home-Assistant mit OpenWrt 25.12.7 in der VM (zwei Funkmodule, eine offene Freigabe): Start, Home
  Assistant hart beendet, Router ohne Strom, Rückkehr bei ausgeschaltetem Router, Neustart mitten in der Rückkehr. Danach
  sendeten alle WLANs wieder und die Freigabe war offen. Im Browser in Rechner-, iPad- und Handy-Breite angesehen.

### Security Center: Fehlalarme (2026-12-28, docs/security-center.md)

- [x] **Ursachen an der echten Anlage gefunden** (nur gelesen) und behoben: zu enge Schwellen bei gleichmäßigem Verkehr,
  springendes Handy als „verdächtig“, veraltete Zahlen im Hinweis, minütliche Namensabfragen durch die Integration selbst
  (`tests/test_security_false_alarms.py`, `tests/test_auth_backoff_arp.py`).
- [x] **Bewertung neu gewichtet und erklärt:** Infos, bestätigte Hinweise und Geräte, die längst weg sind, drücken sie nicht
  mehr in den roten Bereich; das Panel sagt, was die Zahl senkt und was man tun kann (`tests/test_security_score.py`).
- [x] Einen Tag nach dem Update angesehen (2026-12-29): Alle alten Hinweise sind weg, blockierte Verbindungen und „Gerät mit
  mehreren Auffälligkeiten“ kamen nicht wieder. Die Bewertung stieg von 45 über 65 auf 93. Ein neuer DNS-Hinweis (nur Info)
  steht in der TODO-Liste.

### Neue Geräte (2026-12-28, docs/new-devices.md)

- [x] **„Neues Gerät klopft an“:** Nachricht aufs Handy mit Erlauben, Gäste-WLAN, Sperren; Karte in „Einfach“ und „Experte“.
  Geprüft mit simulierten Routern, im Test-Home-Assistant mit Test-Handy und im Browser; Router-Teil der Sperre in der VM.
- [x] **Blueprint und Karte melden doppelt:** steht in README, Blueprint und docs/new-devices.md.

### WLAN-Nachtruhe (2026-12-28, docs/wifi-night-rest.md)

- [x] Regeln, Speicher, Karte in „Einfach“ und Tab in „Experte“ (`night_*.py`, `src/nightrest/`).
- [x] Mit simulierten Routern geprüft (`tests/test_night_rest.py`, auch mit veraltetem Abruf), dazu im Test-Home-Assistant im Browser:
      ausgeschaltet, Home Assistant und Router über den Morgen hart beendet, danach ging das WLAN etwa 75 Sekunden nach dem Router wieder an.
- [x] **An sechs echten Routern geprüft** (2026-12-28, Version 1.72.0, nur Gäste-WLAN, Nacht von 11 Minuten): auf allen sechs
      ausgeschaltet, um die eingestellte Uhrzeit innerhalb von 32 Sekunden überall wieder eingeschaltet. Ein Gäste-WLAN, das vorher
      aus war, blieb aus.
  - [x] Fund: An zwei Routern, die Home Assistant nicht direkt speichern lassen, wirkte erst der zweite Versuch nach etwa fünf
        Minuten. Behoben in `api.set_wifi_state` (`tests/test_wifi_state_not_permitted.py`).
  - Fund: An einem Router mit Mesh blieb das WLAN nach dem Einschalten stumm, siehe oben „WLAN stumm neben einem Mesh“.

### Nachschau 1.73.0 an der echten Anlage (2026-12-28, nur angesehen)

- [x] „WLAN-Nachtruhe“ antwortet in 10 ms statt 8 s; die Geräte an ap7 zählen als WLAN; beim Öffnen kam kein „Router antwortet
  gerade nicht“.
- [x] Handy-Auswahl: iPhone und iPad stehen oben, fünf Handys und Tablets vor allen anderen Geräten.
- [x] Cast-Geräte heißen in „Top Talker“ nach ihrem Raum, das Ziel in „Portfreigaben“ heißt „Home Assistant“.
- [x] 0 Probleme, 7 Hinweise zum Empfang; die vier Bereiche unter „Enterprise“ stehen.

### Durchgang 1.72.0 an der echten Anlage (2026-12-28, nur angesehen)

- [x] **Alle Tabs von „Experte“ und ganz „Einfach“** am Rechner und in Handy-Breite, Dashboard-Karte, Browser-Konsole und
  HA-Log: alles lädt, keine Fehler im Browser. Gefundene Fehler und unklare Texte behoben (CHANGELOG, `[Unreleased]`).
- [x] **DynDNS-Adressprüfung hinter der FRITZ!Box:** alle Einträge zeigen „ja“.
- [x] **Englische Fassung** mit Beispieldaten durchgesehen (alle Haupttabs, 8 der 15 Enterprise-Tabs), ohne deutsche Reste.

### 1.67.0 an der echten Anlage (2026-12-27, nur angesehen)

- [x] Switch zeigt „hinter LAN3 · abgeleitet“.
- [x] „Einzelheiten“ der Netzwerkdiagnose klappt auf; Messziele und Netze stehen in den Einstellungen.
- [x] Nach dem Neustart entstand kein zweites Backup.
- [x] Fund: „Standardroute vorhanden, WAN (IPv6): nein“ stand in Rosa, obwohl IPv6 dort nicht zutrifft. Jetzt neutral.

### 1.66.0 an der echten Anlage (2026-12-27, nur angesehen)

- [x] Zeile „Verkehr“ in den Port-Details: Werte in beide Richtungen am LAN1 des Gateways.
- [x] Häkchen „Ich kenne dieses Gerät“ steht im Geräteformular (nicht gespeichert).
- [x] Sprung aus der Zeitreise landet im Verlauf der Netzwerkdiagnose.
- [x] Kanalplan: ap3 ist nicht mehr „ungeprüft“, die anderen Router schon; nur an ap3 ist die Funkanalyse an.

### Durchgang an der echten Anlage (2026-12-27, 1.65.0, nur lesend)

- [x] **Handy-Breite:** alle Tabs und Unterseiten im Browser bei 360 px ohne seitlichen Überlauf, auch „Verlauf“ der
  Netzwerkdiagnose und „AP-Vergleich“.
- [x] **Täglicher Backup-Lauf ab 03:30:** an sieben Tagen in Folge bei allen sieben Routern zwischen 03:33 und 04:18.
- [x] **Gleiche Archive werden erkannt:** An Tagen ohne Änderung entsteht keine neue Version.
- [x] **Rest von A12:** Die LED blinkt; die Kabel zu ap4, ap7 und zum Switch zeigen ihre Daten.
- [x] **Rest von AK8:** Nach dem Update erscheint keine Karte für eigene Router. Im DHCP-Browser von Home Assistant
  steht das Gateway mit Hostname, die Access Points nicht (feste Adressen).
- [x] **Clients mit privater MAC:** kein Hersteller, Name „Privat-MAC …“, in Liste und Detailansicht.
- [x] **Gefunden und behoben:** Geräte an Access Points hatten in „Stabilität“ und „Zeitreise“ oft keinen Namen und
  keine IP (20 von 52).
- [x] **Gefunden und behoben:** Nach jedem Neustart von Home Assistant wurden vier Router ein zweites Mal gesichert,
  weil der Tageslauf bei unverändertem Stand nicht als erledigt galt.
- [x] **Gefunden und behoben:** Die Mesh-Verbindung zweier eigener Router stand 25 Tage lang als „WLAN-Client ohne
  IP-Adresse“ da.
- [x] **Gefunden und behoben:** Am Kabel zum Switch lief die Zeile „Herkunft“ aus dem Feld; „Vertrauen“ stand auf
  Englisch.

### 1.73.0 an der echten Anlage (2026-12-28, nur angesehen)

- [x] Seitenleiste heißt „Netzwerk“, „In HA anzeigen“ öffnet das richtige Gerät, auch bei einer umbenannten Entität.
- [x] Haken für die Kanalbreite steht da und ist gesetzt. Tab „WLAN-Nachtruhe“ öffnet sofort (vorher 8 s).
- [x] Fund: Die Zeile „Router-Updates“ in „Einfach“ blieb ohne Zeichen, solange eine Prüfung wartet. Behoben.
- [x] Reihenfolge der Router-Updates bei „Alle“ nutzt die Port-Tabellen (wie „Was wäre, wenn“).

### Als normaler Benutzer im Test-Home-Assistant geprüft (2026-12-28)

Echtes Home Assistant mit einem erfundenen Router, 1200 und 390 px, Benutzer ohne Administratorrechte.

- [x] **Seitenleiste:** Mit der Option „allen Benutzern anzeigen“ steht „Netzwerk“ darin, ohne sie nicht. Beides ohne
  Neustart. Ohne Freigabe antwortet jede Route mit 403.
- [x] **Alle Ansichten,** alle zehn Enterprise-Tabs und „Einfach“: kein Knopf, der nicht erlaubt ist, kein Überlauf, keine
  Anfrage-Schleife. Die Karte „Sicherheit“ ist sichtbar. Achtzehn Routen einzeln geprüft: Schreiben immer 403.
- [x] **Abgelaufene Sitzung:** Hinweis mit „Seite neu laden“, danach keine weitere Anfrage.
- [x] **Zeitreise:** Export als Datei ohne Namen und Adressen, nur für Administratoren. „Client-Verläufe“ ausschalten löscht
  sie in der gespeicherten Datei.
- [x] **Internet-Protokoll** als Datei speichern.
- [x] **Drei Fehler gefunden und behoben:** leerer Tab „WLAN-Nachtruhe“, Links zu Einstellungen, die nur Administratoren
  öffnen dürfen, und „In HA anzeigen“ führte bei keinem Benutzer zum Gerät.

### Aus der Liste „Ideen und Grenzen“ gebaut (2026-12-28)

- [x] Router-Update: Die Liste der verlorenen Dateien nennt keine unveränderten Paketdateien mehr, dafür veränderte. An
  OpenWrt 25.12 in einer virtuellen Maschine geprüft.
- [x] Haken für die Kanalbreite in der automatischen Kanalwahl (docs/wifi-tuning.md).
- [x] Seitenleiste heißt „Netzwerk“ (Home Assistant auf Deutsch) oder „Network“.
- [x] Zeile „Router-Updates“ in „Einfach“ mit Zeichen und Zustand.
- [x] „WAN gesamt“ läuft weiter, wenn der Internet-Anschluss wechselt und zurückkommt.

### Geräte am besten Router (2026-12-28, docs/router-choice.md)

- [x] Lücken an drei Routern geschlossen, mit Ja des Nutzers, nach jedem Schritt nachgemessen (2026-12-28): usteer auf ap4
  neu gestartet (nennt auf 2,4 GHz jetzt die richtigen Nachbarn), usteer auf ap3 nur für das Haupt-WLAN
  eingerichtet (die anderen Router sehen ap3), Haupt-WLAN an ap5 auf 5 GHz nur noch auf Kanal 100. Kein Gerät verloren.
- [x] Nachmessung nach 24 Stunden (2026-12-29, nur gelesen): Das Handy meldete sich nachts gar nicht und am Morgen nur
  vereinzelt neu an (am Vortag 46-mal in 13 Minuten vor und 28-mal nach den Anpassungen). usteer auf ap4 nennt
  auch nach einem Router-Neustart die richtigen Netze. Die Schwelle −78 dBm bleibt deshalb, wie sie ist.
- [x] Smart Display im IoT-Netz (5 GHz), das ständig zwischen ap3 und Gateway wechselte: Mit Ja des Nutzers stehen an ap3
  in diesem Netz seit 2026-12-29 DTIM auf 1 und U-APSD auf aus, wie am Gateway. Bis 2026-12-31 kein Wechsel mehr und
  34 Stunden ohne Abbruch, vorher 57 bis 129 Wechsel zwischen 10:37 und 20:09 Uhr. Wahrscheinliche Ursache, kein
  Beweis: Am 2026-12-28 waren es nach Neustarts schon 28. Die Einstellungen bleiben.

### Sorgenkinder (2026-12-28, docs/trouble-devices.md)

- [x] Zählung ohne Schlafen, Weggehen, Router-Wechsel und Ausfälle, Gründe, Karte in „Einfach“, Abschnitt in „Stabilität“.
  Geprüft mit fünf simulierten Tagen an zwei Routern und im Browser (Rechner, iPad, Handy).
- **Offen:** An der echten Anlage nach einer Woche ansehen (in TODO.md unter „Braucht die echte Anlage“).

### Was wäre, wenn (2026-12-28, docs/router-outage.md)

- [x] Folgen eines Router-Ausfalls in „Einfach“ und „Experte“, sicher und vermutlich getrennt, dazu die beste Reihenfolge.
- [x] Mit drei simulierten Routern in einem Test-Home-Assistant geprüft. Dabei gefunden und behoben: Ein Access Point hinter
  einem anderen galt als dessen Nachbar, wenn beide am selben Port des Hauptrouters zu sehen sind.
- **Offen:** Nach dem Einspielen ansehen und mit einem echten Neustart vergleichen (in TODO.md unter „Braucht die echte Anlage“).

### Hilfe beim Aufstellen (2026-12-28, docs/router-placement.md)

- [x] Tempo und Genauigkeit der Messung an sechs echten Routern geprüft, nur lesend (Zahlen im Dokument).
- [x] Rundgang mit dem Handy, Empfang je Raum, Rat für schwache Räume; Tests mit simulierten Routern.
- [x] Handy ohne MAC-Adresse finden (2026-12-28): Handys zuerst, „Mein Handy suchen“ nach WLAN aus und an; Tests mit
  simulierten Routern.
- **Offen:** Am echten Handy durchs Haus gehen (in TODO.md unter „Braucht den Nutzer“).
- **Offen:** Grenze −70 dBm für den Platz eines weiteren Routers an einem echten Beispiel prüfen.

### Roaming-Prüfung (2026-12-28, docs/wifi-roaming.md)

- [x] Roaming-Prüfung je WLAN in „Einfach“ und „Experte“ (`roaming_check.py`, `tests/test_roaming_check.py`).
- [x] Roaming-Einstellungen in der Selbstheilung, Ablauf G (`heal_playbooks.py`, Schritt `roaming_settings`).
- [x] Funkplan des KI-Zugangs zählt Mesh-Paare nicht mehr als Konflikt (`llm_tools.radio_plan`).
- [x] 802.11r/k/v des Haupt-WLANs an allen sieben echten Routern gelesen (2026-12-28, nur lesend): auf zehn Stationen gleich.
- [x] Alte Listen `r0kh`/`r1kh` an Gateway und ap2 bis ap5 entfernt, `ssid_list` von usteer an Gateway, ap4 und ap5 wie an
  ap2 und ap3 gesetzt (2026-12-28, mit Ja des Nutzers, ohne WLAN-Unterbrechung; danach geprüft: keine Einträge mehr, alle
  Funkmodule oben, usteer nennt je Sender 8 Nachbarn).
- [x] `ssid_list` von usteer auch an ap7 gesetzt, WLAN-Datei und ihre Sicherungen an ap2 bis ap5 nur noch für den
  Administrator lesbar (2026-12-28, mit Ja des Nutzers, ohne WLAN-Unterbrechung).
- [x] Roaming-Prüfung am echten Panel angesehen (1.82.0, 2026-12-28, nur lesend): Das Haupt-WLAN zeigt „Hinweis“ mit
  zehn Stationen auf sechs Routern, genau die zwei erwarteten Hinweise (erstes WPA, Schlüssel-Nachrichten) und zehn Regeln
  in Ordnung. Die alten Schlüssellisten erscheinen nicht mehr. Die fünf anderen WLANs stehen auf „nicht eingerichtet“.

### WLAN-Abstimmung (2026-12-27, docs/wifi-tuning.md)

- [x] **Automatische Kanalwahl: erste echte Umstellung** (28.12.2026, 1.69.1 und 1.69.2, über SSH): ap3,
  Gateway, ap4, ap5 und ap2 von 160 auf 80 MHz, je ein Lauf, alle „umgestellt“ nach der ersten Lesung, auch
  auf den Radarkanälen 60, 100 und 116. ap4 stellte der nächtliche Lauf um 03:30 Uhr selbst um. Aus 12
  Überschneidungen wurden 7, alle sieben Router blieben erreichbar, das Mesh ap4–ap6 hielt, Geräte waren nach
  jedem Schritt wieder auf 5 GHz. Zwei Fehler fielen dabei auf und sind behoben (1.69.1 Schreiben über SSH,
  1.69.2 kein automatischer Schritt auf Kanal 149).
- [x] **Router zurückstellen:** Der vorhandene Wartungsmodus gilt jetzt auch hier; kein zweiter Schalter.
- [x] **802.11r/k/v vergleichen:** aus der WLAN-Konfiguration, die jede Abfrage ohnehin liest, ohne neuen Aufruf.
  Beim SSH-Weg fehlen die Angaben.
- [x] **Eigene WLANs erkennen,** auch wenn ein Router seine Adressen nicht meldet: dann zählt der Name.
- [x] **Abstimmung aller Router** als Karte in „Einfach“ und Tab in „Experte“: Schritte mit Klasse,
  Gründen, Reihenfolge und Rückweg (`tests/test_wifi_tune_v1620.py`, im Browser mit Beispieldaten
  geprüft).
- [x] **Automatischer Lauf** gebaut und gegen sieben simulierte Router getestet.
- [x] **Automatische Kanalwahl für echte Router:** Kanal setzen in `api.py`, Schreiber unter der
  Reparatursperre, Schalter für Administratoren (ab Werk aus), nächtlicher Lauf, Pause nach einem
  Fehlschlag (`tests/test_wifi_auto_channel_v1680.py`, im Browser mit Beispieldaten geprüft). Eigener
  Riegel `WIFI_AUTO_RELEASED`, offen mit Zustimmung des Nutzers (2026-12-27).
- [x] **Schmalere 5-GHz-Kanäle in der Automatik (Entscheidung des Nutzers, 2026-12-27):** 160 auf 80 MHz auf
  demselben Kanal, wenn es eine Überschneidung wegnimmt; Schreibweg `htmode`, Warten auf die Radarprüfung,
  Rückweg (`tests/test_wifi_auto_width_v1690.py`, im Browser mit Beispieldaten geprüft).
- [x] **Heutige Kanäle neu bewertet (2026-12-27):** elf Überschneidungen, kein sicherer Schritt; 2,4 GHz am
  Minimum, 5 GHz nur über Radarkanäle oder schmalere Kanäle.
- [x] **Am echten Panel geprüft (1.62.0, 2026-12-27, nur ansehend):** elf Überschneidungen, davon zwei
  vermeidbar; keine Suche gestartet.
- [x] **Kanalbreite, Sendeleistung, Roaming:** Hinweise für eine Fachperson und gemessene
  Überschneidungen (`tests/test_wifi_balance_v1620.py`, im Browser mit Beispieldaten geprüft).

### Installation mit KI-Hilfe (2026-12-27, README)

- [x] **Prompts** für Installation und LLM-Konnektor, Deutsch und Englisch (`tests/test_readme_prompts.py`
  vergleicht die genannten Knöpfe mit den Übersetzungen).
- [x] **Prompt zum Verbinden** steht als Link direkt am Schalter in den Router-Optionen (den Schalter gibt es nur
  dort, nicht im Panel).

### Offen aus den Dashboard-Karten (1.60.0)

- [x] **Geräte ordnen:** Online, Offline, Alle; sortiert nach Name, Zeit, Router, Empfang, in Topologie- und großer
  Karte. Im Browser mit erfundenen Daten geprüft (2026-12-28, Handy- und Rechnerbreite, Deutsch und Englisch).
- [x] **Geräte ordnen an der echten Anlage geprüft (2026-12-28):** „Offline“ zeigt Namen statt Router-Kennung (1.72.0, am
  Rechner). „Zuletzt gesehen“ füllt sich und behält nach einem Neustart von Home Assistant die alten Zeiten (8 Geräte).

- [x] **Router-Positionen für alle:** ein Administrator speichert die Anordnung der Topologie, eine eigene Anordnung
  im Browser geht vor. Im Browser mit simulierten Daten geprüft.
- [x] **An der echten Instanz geprüft (1.60.0, 2026-12-27, nur im Browser am Rechner):** beide Karten
  melden sich für das Auswahlfenster an, Suche nach einer MAC ohne Trennzeichen, gleiche Problemzahl
  wie im Panel.
- [x] **Alte Karte aufgeräumt** (2026-12-27): In Home Assistant ist der Eintrag weg, die Datei bleibt auf Wunsch des
  Nutzers liegen; der Vorläufer im Repo ist entfernt.
- [x] **Topologie-Karte an der echten Instanz angesehen** (1.62.0, 2026-12-27, als Bild in Handy- und
  Rechnerbreite; die alte Konfiguration läuft ohne Änderung weiter).
- [x] **Topologie-Karte** `custom:openwrt-topology-card` als dritte Karte fertiggestellt; übernimmt Name und
  Einstellungen der von Hand installierten Karte.
- [x] **Verlauf der Internet-Datenrate** in der großen Karte: Linie und Höchstwert der letzten Stunde, aus den
  Abfragen, die es ohnehin gibt (nach einem Neustart von Home Assistant beginnt er neu).

### Ansichten „Einfach“ und „Experte“ (2026-12-27, docs/panel-views.md)

- [x] **„Einfach“ aufgeräumt** (2026-12-28): offen nur Zustand, Probleme und Geräte, jedes weitere Thema eine
  Zeile zum Aufklappen, Zeilen mit Warnung rücken nach oben. Im Browser mit erfundenen Daten geprüft, Rechner
  und Handy-Breite.
- [x] **Einmalige Frage „Einfach oder Experte?“** für Administratoren ohne gespeicherte Ansicht (2026-12-28).
- [x] **Panel und Dashboard-Karten auf Englisch** (docs/panel-language.md): Sprache aus dem Profil, beide Ansichten,
  auch die Ereignisliste eines Routers und die Sätze des Security Center. Geprüft im Browser mit erfundenen Daten
  und in einem Test-Home-Assistant mit simuliertem Router, Rechner und Handy (2026-12-27).
- [x] **Umschalter und einfache Ansicht** im Panel gebaut.
- [x] **Am echten Panel geprüft (1.60.0 und 1.61.0, 2026-12-27):** Administrator startet mit „Experte“,
  gleiche Problem-, Router- und Gerätezahl in beiden Ansichten, MAC-Suche in anderer Schreibweise. Mit
  1.61.0 alle Tabs geöffnet: keine Fehler der Integration in der Browser-Konsole. „Traffic Analytics“,
  „Zeitreise“ und die WLAN-Funkanalyse sind dort ausgeschaltet, also nur der Hinweis geprüft. Gefunden
  und behoben: „0 dBm“ mit vollem Balken bei Geräten ohne Messwert, fehlendes Symbol im „Vergleich“.
- [x] **Fachbegriffe erklären** beim Antippen, in beiden Ansichten (docs/panel-glossary.md).
- [x] **Fachbegriffe in den Dashboard-Karten:** Beschriftungen in den Einzelheiten sind antippbar.
- [x] **Gäste-WLAN mit QR-Code** in „Einfach“ (docs/guest-wifi.md), mit simulierten Routern geprüft.
- [x] **Wochenbericht** (docs/weekly-report.md): Probleme, neue WLAN-Geräte, Datenmenge, Lücken;
  Benachrichtigung zum Einschalten. Mit Tests und Beispieldaten im Browser geprüft.
- [x] **Wochenbericht an der echten Instanz geprüft (1.61.0, 2026-12-27):** laufende Woche füllt sich,
  Datenmenge gleich dem WAN-Zähler des Gateways. Dabei gefunden und behoben: falsche Begründung für
  Tage vor dem Beginn der Aufzeichnung, Dauer bei Neustarts.

### Internet-Nutzung (2026-12-27, docs/internet-usage.md)

- [x] **Einschätzung „üblich oder mehr als sonst“** mit Rat und Geräten, in „Einfach“ und „Experte“. Mit
  Tests und Beispieldaten im Browser geprüft, auch bei 360 px Breite.
- [x] **Mengen je Client** in Traffic Analytics kommen jetzt aus dem Verlauf (vorher immer „nicht
  verfügbar“).
- [x] **Am echten Panel angesehen (1.62.0, 2026-12-27):** Tagesmenge plausibel, Anzeige „wird gelernt“.
- [x] **Ereignis und Blueprint** bei „mehr als sonst“; ohne Automation keine Meldung.

### Hersteller bei Geräten ohne Namen (2026-12-27)

- [x] **Vollständige IEEE-Liste,** lokal nachgeschlagen, in Panel, Karten, Wochenbericht und Ereignis;
  private Adressen sind gekennzeichnet.
- [x] **Am echten Panel gesehen (1.62.0, 2026-12-27):** Hersteller in der Geräteliste.

### Hinweis auf neue OpenWrt-Versionen (2026-12-27, docs/openwrt-release-check.md)

- [x] **Update-Entität je Router, Reparaturhinweis und Schalter** gebaut, nur Anzeige.
- [x] **An der echten Instanz geprüft (1.61.0, 2026-12-27):** sechs Router mit neuerer Version, ein
  Snapshot-Router „unbekannt“ mit `reason: snapshot`, genau ein Reparaturhinweis für alle.
- [x] **Kein neuer Abruf nach einem Neustart** (1.62.0, 2026-12-27): `checked_at` blieb unverändert.
- [x] **Anzeige im Panel:** Karte „Router-Updates“ in „Einfach“ und Tab „Updates“ in „Experte“ nennen die laufende und die
  neue Version (seit 1.65.0).

### DHCP für alle Router (2026-12-28, docs/dhcp.md)

- [x] Übersicht, Warnungen und Ändern mit Vorschau, Sicherung und Rückweg auf dem Router, Karte und Tab. Geprüft mit simulierten
  Routern (`tests/test_dhcp_model.py`, `tests/test_dhcp_engine.py`), auf OpenWrt 25.12.7 in einer virtuellen Maschine
  (`scripts/openwrt_vm_dhcp_test.py`) und im Browser (Rechner, iPad, Handy). Riegel: `DHCP_RELEASED`.
- [x] An die Liste „Änderungen“ angeschlossen: feste Adressen und Adressvergabe mit Name, Rückweg über dieselben Prüfungen.
- [x] Probe am Hauptrouter mit 1.75.0 (28.12.2026, mit Ja des Nutzers): Adresse eines Geräts festgelegt und zurückgenommen, je 7
  Sekunden, danach alles wie vorher. Dabei gefunden und behoben: Fehlalarm bei einem Router auf seiner eigenen festen Adresse, und
  nach einem Router-Neustart „hat sich seine Adresse selbst gegeben“ bei Geräten, die nur noch nicht wieder gemeldet waren.
- [x] **Feste Adressen für alle Router frei** (Entscheidung des Nutzers vom 28.12.2026), ab Werk aus. Bereich, Optionen und Verteiler
  bleiben gesperrt.
- [x] Am echten Panel mit 1.78.0 angesehen (28.12.2026, nichts geändert): beide Fehlalarme weg, „Änderungen erlauben“ ist aus. Der Rat bei
  einer Adresse, die ein anderes Gerät benutzt, war falsch und ist verbessert.

### WLAN-Passwort auf allen Routern (2026-12-28, docs/wifi-password.md)

- [x] Eine Eingabe für alle Router mit Rückweg auf jedem Router, Liste der fehlenden Geräte, Karte und Tab.
  Geprüft mit simulierten Routern (`tests/test_wifi_password.py`), auf OpenWrt in einer virtuellen Maschine
  (`scripts/openwrt_vm_wifi_password_test.py`) und im Browser mit Beispieldaten. Freigeschaltet am 28.12.2026
  (`wifi_pass_engine.WIFI_PASSWORD_RELEASED`).
- [x] Jetziges Passwort auf Wunsch anzeigen, auch wenn die Router verschiedene haben, und beim gleichen Passwort warnen
  (28.12.2026, Wunsch des Nutzers). Geprüft mit simulierten Routern und im Browser mit Beispieldaten.

### Router ersetzen (2026-12-28, docs/replace-router.md)

- [x] Ein neuer Router übernimmt die Aufgaben eines kaputten, auch als anderes Modell: Vorschau, Startdatei, Umstellen mit
  Rückweg auf dem Router, Zurücknehmen. Karte in „Einfach“, Tab in „Experte“. Gesperrt mit
  `replace_engine.REPLACE_RELEASED = False`; die Vorschau geht. Geprüft mit simulierten Routern
  (`tests/test_replace_router.py`, `tests/test_replace_model.py`), auf OpenWrt in einer virtuellen Maschine
  (`scripts/openwrt_vm_replace_test.py`) und im Browser mit Beispieldaten (Rechner, iPad, Handy).
- [x] Der ganze Weg mit echtem Home Assistant und OpenWrt in einer virtuellen Maschine (2026-12-28): Router einrichten, sichern,
  ausfallen lassen, Startdatei, umstellen, zurücknehmen, abschließen, neuer Router als eigener Eintrag, Home Assistant fällt mitten
  im Umstellen aus. Dabei gefunden und behoben: War der einzige Router kaputt, fehlten nach einem Neustart von Home Assistant
  die OpenWrt-Seite und die Sicherung.

### Router-Updates per Klick (2026-12-27, docs/firmware-update.md)

- [x] Ablauf für einen oder alle Router, Backup vorher (abwählbar), Hauptrouter zuletzt, Halt beim ersten
  Fehler, Karte in „Einfach“ und Tab „Updates“ in „Experte“. Gesperrt mit `FIRMWARE_RELEASED = False`.
- [x] Karte „Router-Updates“ mit Sperrhinweis an der echten Anlage angesehen (1.65.0).
- [x] Mit simulierten Routern geprüft (`tests/test_firmware_update.py`) und ein echtes Update von 25.12.6
  auf 25.12.7 in einer virtuellen Maschine (`scripts/openwrt_vm_firmware_test.py`).
- [x] Riegel für genau einen Router geöffnet (`FIRMWARE_TRIAL`), nur mit Backup, mit simulierten Routern geprüft.
- [x] Gerät mit zu wenig Arbeitsspeicher: Die Karte sagt, warum es per Klick nicht geht, statt „noch nicht freigegeben“.
- [x] „owut“ auf Knopfdruck nachinstallieren, geprüft mit simulierten Routern und in der virtuellen Maschine.
- [x] **Erster echter Router** (2026-12-27, Cudy WR3000 v1, 25.12.1 auf 25.12.7): „owut“ per Knopf installiert, Backup,
  Update und Neustart in 2 min 38 s. Pakete, WLAN-Schalter, Dienste und LLDP danach in Ordnung
  (docs/firmware-update.md, „Vor der Freigabe“).
- [x] **Zweiter echter Router, anderes Modell** (2026-12-28 Ortszeit, AVM FRITZ!Repeater 3000, 25.12.6 auf 25.12.7): Backup,
  Update und Neustart in 3 min 43 s. Pakete, alle WLAN-Netze und Dienste danach in Ordnung, 5 GHz nach der
  Radar-Wartezeit.
- [x] **Hauptrouter, Router mit Mesh-Nachbar und Router mit weiteren am Kabel** (2026-12-28, Cudy WR3000 v1, 25.12.1 auf
  25.12.7): alle drei gelungen, „owut“ jeweils per Knopf, Dienste und WLAN danach in Ordnung, der Mesh-Nachbar kam von
  selbst zurück (docs/firmware-update.md, „Vor der Freigabe“).
- [x] **Gerät mit 64 MB Arbeitsspeicher, nur per Mesh angebunden** (2026-12-28, AVM FRITZ!WLAN Repeater 1750E, 25.12.2 auf
  25.12.7): kam ohne Kabel von selbst zurück. Autostart eines eigenen Dienstes vorher in `/etc/sysupgrade.conf` eingetragen.
- [x] VM-Test zum veränderten Image zuverlässiger: prüft, dass die Änderung wirklich in der Datei steht, und liest eine
  unvollständige Antwort noch einmal. Keine Lücke im Ablauf gefunden, 18 von 18 veränderten Images abgelehnt.
- [x] Alle VM-Tests warten nach jedem Befehl, bis die Shell ihre Eingabezeile wieder zeigt. Vorher ging nach einem Neustart
  der Test-VM selten ein Befehl verloren (rot bei 1.76.0, nach neuem Start grün).
- [x] 5-GHz-WLAN an zwei Access Points nach dem Update beobachtet: Geräte verbinden sich wieder (2026-12-28).
- [x] Die Prüfung nennt eigene Dienste, die nach dem Update nicht mehr von selbst starten.
- [x] **Freigegeben** (2026-12-28, `FIRMWARE_RELEASED = True`), nach sechs echten Routern von drei Modellen.

### Prüfung vor Home-Assistant-Updates (2026-12-27, docs/ha-update-check.md)

- [x] **ha-compat gegen stabile Version und Beta,** mit Prüfung aller importierten Namen und Liste
  veralteter Funktionen. Rot und Issue auch, wenn schon die Installation scheitert (am 2026-12-07 und
  2026-12-21 blieb das ohne Meldung). 2026.12.3 lokal geprüft: keine fehlenden Namen.
- [x] **Tests ohne Wörterbuch-Zugriff auf `DeviceInfo`** (endet mit Home Assistant 2027.12); der Code
  der Integration nutzt ihn nicht.

### Startassistent für neue Router (docs/setup-guide.md)

- [x] **Router ohne Passwort erkennen und im Dialog eines vergeben** (2026-12-28): Meldung nach der Anmeldung,
  drei Wege, Regeln für das neue Passwort, Nachprüfung am Router. Mit simulierten Routern
  (`tests/test_setup_guide.py`) und im Test-Home-Assistant im Browser durchgespielt.
- [x] **Letzter Schritt kürzer:** Empfehlung zuerst, Liste der Funktionen darunter (2026-12-28).
- [x] **Geführte Einrichtung** mit Adressprüfung, Fehlerhilfe und ausdrücklicher Zustimmung vor dem
  Schreiben der Rechte-Datei; mit simulierten Routern und einem Test-Home-Assistant geprüft.

### Notfallblatt (2026-12-28, docs/emergency-sheet.md)

- [x] **Blatt zum Ausdrucken in „Einfach“,** mit Orten und Telefonnummern, die ein Administrator einträgt; deutsch und
  englisch. Druckansicht in Chromium für Computer, iPad und Handy geprüft, auch in einem Test-Home-Assistant mit
  simuliertem Router.
- **Offen:** Vom echten iPad und Handy drucken, auch aus der App (in TODO.md unter „Braucht den Nutzer“).

### Netz-Ampel (2026-12-28, docs/network-light.md)

- [x] **Sensor und Blueprint** gebaut; mit Tests, im echten Home-Assistant-Kern und in einem Test-Home-Assistant mit zwei
  simulierten Routern durchgespielt (kurzer Aussetzer, Internet weg, Router aus, WAN getrennt).
- [x] **An echten Lampen eingerichtet (1.75.0, 2026-12-28):** LEDs von drei Wandschaltern (ESPHome) und Nanoleaf Shapes.
  „Aktionen ausführen“ zeigte alle Farben, die LEDs kamen nach dem Ausgehen wieder, die Shapes hatten danach wieder
  ihren Effekt.
- **Offen:** **Beim nächsten echten Ausfall ansehen** (steht in TODO.md).

### „Mein Internet geht nicht“ (2026-12-28, docs/internet-help.md)

- [x] **Knopf in „Einfach“** mit einem Satz zur Ursache, Rat und den geprüften Schritten; deutsch und englisch,
  im Browser (Computer, Handy) und in einem Test-Home-Assistant mit simuliertem Router durchgespielt, die
  Namensauflösung gegen ein echtes dnsmasq.
- **Offen:** **An der echten Anlage prüfen** (steht in TODO.md).

### Internet-Protokoll (2026-12-27, docs/internet-log.md)

- [x] **Aufzeichnung, Ansicht und Dateien (HTML, CSV)** gebaut, ohne zusätzliche Router-Abfrage.
- [x] **An der echten Anlage geprüft (1.61.0, 2026-12-27):** beide Ansichten zeigen nach wenigen Minuten
  eine Messung.
- [x] **Antwortzeit und Prüfungen ohne Antwort** im Internet-Protokoll, bis 400 Tage.

### Offen aus der Fehlersuche 2026-12-27

- [x] **Schnittstellen-Raten:** Zeitmessung je Schnittstelle und Zähler mit monotoner Uhr,
  Mindestabstand 5 s. Manuelles Aktualisieren verfälscht die Rate nicht mehr.
- [x] **`_wifi_method = "none"`:** WLAN wird mit wachsendem Abstand (55 s bis 1 h) neu gesucht; „SSH-Fallback
  aktiv“ meldet die Integration beim WLAN nur noch, wenn SSH wirklich Daten geliefert hat.
- [x] **Diensterkennung:** bestätigt und behoben. Dienste werden neu gesucht, Schalter und Knöpfe erscheinen
  ohne Neuladen.
- [x] **RAM-/CPU-Alarme im Panel auch für Access Points.**
- [x] **Abwesenheits-Verzögerung einstellbar:** Option `away_delay`, 120 bis 3600 s.
- [x] **Optionen in Abschnitte geteilt,** ohne technische Namen in Klammern. Gespeichert wird wie bisher.
- [x] **Router-Optionen in Alltagssprache:** je Feld ein kurzer Text mit Empfehlung, getrennt nach „nur dieser
  Router“ und „für alle Router“, Einzelheiten in `docs/router-options.md`. Mit der Reparatur „… wird über
  SSH abgefragt“ in einem Test-Home-Assistant (2026.12.3, simulierter Router) im Browser geprüft.
- [x] **`docs/router-options.md` auf Englisch:** entfällt. Der Dialog zeigt dieselben Texte schon auf Englisch.
- [x] **Fertige Blueprints:** neues unbekanntes Gerät, Internet weg, Router nicht erreichbar.

### Offen aus der Panel-Durchsicht 2026-12-27

- [x] **Tabs am echten Panel (1.59.14) angesehen,** Funde behoben (1.59.15).
  Kanalplan im Panel bestätigt: 11 Konflikte, 2 vermeidbar, 9 unvermeidbar; „ungeprüft“ einmal je
  Vorschlag; WiFi-Status „Aus“. „Bereit“ ist nicht zu sehen, solange die Funkanalyse aus ist.
- [x] **Am echten Panel geprüft (2026-12-27, 1.59.15):** Namen im Tab „Geräte“, Filter und Lease-Zeit
  der Clients, Risiko „Niedrig“ im Configuration Manager bei unveränderter Konfiguration.
- [x] **„Ansicht anpassen“** zeigt die ganze Topologie (am Mock und mit 1.64.0 an der echten Anlage geprüft; am Handy bis zur kleinsten
  noch erkennbaren Größe).
- [x] **Beschriftung der Kante „LAN1“** steht am Port statt hinter der Switch-Karte.
- [x] **Router-Kürzel statt Namen:** überall im Panel stehen jetzt die Namen; gespeichert werden weiter Kürzel.

### Offen aus 1.59.14 (Problemzahl, Self-Healing-Anzeige, Wartung im Audit)

- [x] **An der echten Instanz geprüft (2026-12-27):** Statusleiste, Seitenleiste, Fußzeile und Tab
  „Alarme“ zeigen dieselbe Zahl.
- [x] **Mock und echtes Datenformat abgeglichen:** Switch und Self-Healing nutzen schon Beispiele aus echten Antworten.
  Neu: ein Gateway-Beispiel aus echter Abfrage (`tests/test_panel_gateway_fixture.py`), gegen das Panel und Mock geprüft
  werden. Keine Abweichung gefunden.

### Offen aus früheren Arbeitssitzungen (übernommen 2026-12-27)

- [x] **Reste aus 1.59.10 (Self-Healing-Tab, nur bei offenem Riegel sichtbar):** Der Grund einer
  abgelehnten Vorabprüfung bleibt auch bei gefilterter Liste sichtbar (dann oben im Tab). Nie gesendete
  Anfragen heißen „Nicht gesendet“, deutsch und englisch.
- [x] **Tests vom Router aus an echten Routern** (2026-12-28, 24 Stunden an sieben Routern, nur angesehen): kein Ping verloren,
  Speicher an sechs Geräten wie vorher, an einem 60 statt 52 % (am selben Tag neu gestartet, Ursache nicht geprüft), keine Fehler im Log seit dem letzten Neustart. Die Grenzen für Verlust und Antwortzeit bleiben.
- [x] **Automatische Prüfung an der echten Anlage** (2026-12-28, 1.73.0 und 1.80.1, nur angesehen): alle fünf Punkte an Home
  Assistant und an jedem Router gefüllt, IPv6 „nicht zutreffend“, kein Befund.
- [x] **Netzwerkdiagnose füllt ihre Kette selbst** (2026-12-28): Hauptrouter, WAN, Internet und DNS prüft Home
  Assistant ohne Messziele, graue Punkte nennen den Grund. Mit simulierten Routern im Browser geprüft.
- [x] **Netzwerkdiagnose: „DNS-Antwortzeit“:** die Übersicht sagt jetzt, dass dafür ein Ziel der Art „DNS“ nötig
  ist. Ein Ziel einzutragen bleibt eine Entscheidung des Nutzers.
- [x] **Drei alte Knöpfe „Updates installieren“ in HA gelöscht** (2026-12-27, mit OK des Nutzers). Die
  Integration legt sie seit 1.39.0 nicht mehr an; vorher keine Verweise in Automationen, Skripten und
  Dashboards gefunden, danach in der Registry nicht mehr vorhanden.
- [x] **Zeitreise mit Client-Verläufen eingeschaltet** (1.62.0, 2026-12-27, auf Wunsch des Nutzers, an
  allen Einträgen); sie zeichnet auf, drei der vier Ansichten am echten Panel angesehen, „Zustand“ noch
  offen.
- [x] **Master-Router eingeschaltet** (1.62.0, 2026-12-27, auf Wunsch des Nutzers): fünf Router folgen.
  Beim Einschalten wurde nichts geschaltet.
- [x] **Zeitreise: falscher Zeitpunkt nach dem Wiedereinschalten** behoben: Änderungen aus der Zeit ohne
  Aufzeichnung bekommen keinen Eintrag mehr. Schon gespeicherte falsche Einträge bleiben, bis sie nach
  14 Tagen herausfallen.
- [x] **Switch:** Belegung von Port 6 geklärt (2026-12-27, nur lesend).
- [x] **Topologie-Karte:** „Meiste Daten (WLAN)“ zeigt lange Namen ganz, sie werden umgebrochen (geprüft im
  Test-Home-Assistant und mit 1.64.0 an der echten Anlage).

### Offen aus 1.59.12 (Kanalplan: Mesh, vermeidbar/unvermeidbar, Vorschlag)

- [x] **Erlaubte Kanäle je Funk angebunden:** der Kanalplan nutzt die Kanalliste der WLAN-Funkanalyse, passend zur
  Kanalbreite; ohne Liste bleibt der Vorschlag „ungeprüft“. Nicht an echten Routern geprüft.
- [x] **Nach dem Update an der echten Instanz geprüft (1.59.12):** Mesh-Paar ap4/ap6 weg, Panel
  stimmig; Reparaturmeldung (Zahl 2, Liste 7), Sensor-Felder (4/7) und Log („2 conflict(s)“)
  widersprachen sich – behoben in 1.59.13.

### Offen aus 1.59.13 (Kanalplan: eine Aussage für alle Stellen)

- [x] **Nach dem Update an der echten Instanz geprüft (2026-12-21, nur lesend):**
  Reparaturmeldung, Sensor-Attribute und Log nennen dieselben Zahlen (11 / 2 / 9), siehe
  `docs/plans/2026-12-21-update-1.59.13-pruefung.md`.
- [x] **Rest im Panel angesehen (2026-12-27, 1.59.14):** 11 Konflikte, 2 vermeidbar, 9 unvermeidbar;
  „ungeprüft“ einmal je Vorschlag; WiFi-Status „Aus“.
- [x] **ha-compat angesehen:** Lauf vom 2026-12-27 auf main grün (von Hand gestartet).

### Offen aus der Feldprüfung 2026-12-21 (1.59.11 bis 1.59.13)

- [x] **Funkanalyse an ap3 eingeschaltet** (2026-12-27, mit Ja des Nutzers): Auslastung und erlaubte Kanäle,
  Abstand 10, ohne die zwei teureren Abfragen.
- [x] **Panel-Zählung vereinheitlichen:** Oben standen „4 Probleme“, im Tab „Alarme“ dagegen
  „11 Probleme“. Oben zählten nur die Regel-Alarme, im Tab zusätzlich jedes Gerät mit
  Warnstatus, auch wenn es schon einen Alarm hatte (4 + 7). Jetzt eine Zählung für
  Statusleiste, Seitenleiste, Fußzeile und Tab: ein Problem = eine Zeile im Tab, dasselbe
  Gerät nicht doppelt (hier 7). Hinweise („Möglicher Router/Repeater“) zählen nicht mit.
- [x] **Switch-Tests stabil machen:** Tests in `tests/test_switch_entities.py` fielen lokal unter
  Last sporadisch aus. Ursache war nicht das Zeitlimit von 0,3 s, sondern eine volle
  Speicherbereinigung (GC-Generation 2) mitten im Warten auf die Antwort des simulierten
  Switches: Der GC-Schutz in `tests/conftest.py` erkannte die drei Module, die
  `switch_hass_kit` ohne `tests.` importieren, nicht. Behoben im Testgerüst, Regressionstest
  `tests/test_conftest_gc_guard.py`.

### Offen aus der Self-Healing-Automatik (docs/self-healing.md, Abschnitt 19)

- [x] **Entscheidung des Nutzers über den Riegel (B3.4):** am 2026-12-27 zugestimmt, mit freier Wahl von
  Zeitpunkt und Weg. Umgesetzt als Freigabe je Router (`HEAL_TRIAL`), zuerst nur ap5. Die Riegel für alle
  bleiben zu.
- [x] **Probelauf auswerten:** am 2026-12-27 gelesen, noch leer (läuft erst seit diesem Tag, keine passende
  Störung). Er läuft auf den nicht freigegebenen Routern weiter. (Self-Healing-Automatik)
- [x] **Automatik an ap5 eingeschaltet** (2026-12-28, 00:11 UTC, nach dem OpenWrt-Update). Erste Nacht ruhig: dnsmasq
  läuft, keine Reparatur, keine Sperre; die Einstellung hat mehrere Neustarts von Home Assistant überstanden.
- [x] **Erste automatische Reparatur an echter Hardware** (ap5, 2026-12-29, 1.82.3): dnsmasq absichtlich zum Absturz
  gebracht, nach 12,5 Minuten genau ein Neustart durch Home Assistant, Nachprüfung `verified_repaired_by_action`. Zwei
  frühere Versuche scheiterten an zu strengen Regeln, beide behoben (docs/self-healing.md, 19.6).
- [x] **Eine Wahl für alle Router** in „Einfach“ und „Experte“, Automatik und Probelauf gebaut, mit
  simulierten Routern und im Browser geprüft, beide Riegel zu.
- [x] **Am echten Panel angesehen (1.62.0, 2026-12-27):** Karte „Selbstheilung“ in „Einfach“, Abschnitt
  „Automatik“ in „Experte“, beide neuen Stufen gesperrt, alle Router auf „Nur zuschauen“.
- [x] **Ein durchgehender Test** vom Router-Modell über die Polls bis zum automatischen Neustart und zur
  Nachprüfung (`tests/test_heal_auto_live.py`), dazu: hilft der Neustart nicht, folgt kein zweiter; im
  ausgelieferten Zustand wird nichts geschrieben.

### Offen aus der Self-Healing-Abnahme vom 2026-12-22 (ap5)

Ergebnis: `docs/plans/2026-12-21-pruefliste-1.59.10-abnahme.md`, „Nachtrag: Ergebnis Teil B“.

- [x] **Gegenprobe Long-Lived-Token (B1.6):** 2026-12-27 in einem echten Home Assistant mit
  simulierten Routern und offenem Riegel. Alle zehn schreibenden Aufrufe mit dem Token eines
  Administrators: 403 `token_type_not_allowed`.
- [x] **Gegenprobe Nicht-Admin (B1.7):** ebenso. Alle zehn Aufrufe: 403 `authorization_denied`, im
  Browser keine Bedienelemente.
- [x] **Gegenprobe Wartungssperre im Modus „Freigabe“ (B1.11):** ebenso. Vorabprüfung abgewiesen mit
  `in_maintenance`, kein schreibender Aufruf am Router.
- [x] **Störung kurz unsichtbar nach abgewiesener Vorabprüfung:** Self-Healing sieht jetzt sofort wieder
  nach, statt erst beim nächsten Takt (`_end_preflight`). Nur mit simulierten Routern getestet.
- [x] **`audit_refs` im Datensatz ist leer:** bleibt so. Die Logbuch-Einträge nennen die `action_id`, der Weg
  führt also vom Logbuch zum Datensatz. Das Feld bleibt nur wegen gespeicherter Datensätze.
- [x] **`preflight_blocking` am Gateway** nennt den unbekannten Fakt `service_dependant_routers` nicht: so
  gewollt. Das Feld listet nur sperrende Prüfungen; der Fakt steht mit Grund daneben unter `facts`.

### Offen aus 1.59.9 (Self-Healing „Freigeben …“ für wartende Neustarts)

- [x] **Am echten Panel prüfen (nur mit Freigabe des Nutzers, Riegel nur in der Testinstanz
  offen):** Ein `service.restart`-Eintrag in „wartet auf Freigabe“ zeigt „Freigeben …“, sofern
  nichts sperrt; `GET selfhealing/v1/plans?action_id=<id>` liefert genau einen Plan mit
  `action_type: service.restart`. Belegt am 2026-12-22 an ap5 (Prüfliste, B1.4).
- [x] **Tab: „Was würde blockieren“ bei einem wartenden Neustart (Review 1.59.9, P2).** Der Plan
  eines `service.restart` in „wartet auf Freigabe“ trägt in `blockers` immer `not_in_planning`
  und `nothing_executable` (Zustand außerhalb `_CLOSABLE`, `plan_for` nie ausführbar), oft auch
  `insufficient_evidence_sources`. Sie stehen nicht in `blocked_by` und sperren die Freigabe
  nicht, der Block „Was würde blockieren“ zeigt sie aber neben „Freigeben …“ (dazu
  „Ausführbar: nein“). Vorschlag: für Datensätze außerhalb der Planung dort nur `blocked_by`
  zeigen (API bleibt gleich; Bundle und `_PANEL_VERSION` neu). **Umgesetzt** wie vorgeschlagen;
  „Ausführbar: nein“ entfällt dort ebenfalls.
- [x] **Tab: laufende Nachprüfung verständlich anzeigen.** Während `verifying` zeigt der Tab
  `verification` mit `before {}`, `after {}`, `checks []` – das sieht aus wie „keine Messung“
  (Abnahme 2026-12-08, Lauf 4, ap5). Kein Logikfehler: Die Vorher-Messung steht in
  `action.verify.before` (geschrieben vor dem Router-Aufruf, `heal_engine.py` `_async_execute`,
  Schritt `intent_written`); `verification` wird erst beim Endurteil geschrieben
  (`_verified_changes`, „not final yet: nothing is written“). Geurteilt wird frühestens nach
  `VERIFY_SETTLE_S` (600 s) und mit dem Takt (`TICK_S` 300 s); ein behobener Vorfall zählt erst
  nach `VERIFY_CLEAR_HOLD_S` (300 s). Vorschlag: bei `verifying` „Nachprüfung läuft, Urteil
  frühestens …“ plus `verify.started_at` und „Vorher-Messung vorhanden: ja/nein“ aus
  `verify.before` statt leerer Messwerte. Live bestätigt: Der Eintrag aus Lauf 4 endete nach
  rund 33 min mit `verified_repaired_by_action`, `before`/`after` danach gefüllt. **Umgesetzt.**
  Das „frühestens“ zählt ab dem Verlaufseintrag (Wanduhr), weil `verify.started_at` auf der
  Sicherheitsuhr steht, die nach Ausfallzeiten von HA nachgehen kann; weicht sie ab, steht sie
  daneben.

### Offen aus 1.59.8 (Self-Healing Info-Vorfälle am Uplink #154)

- [x] **An der echten Instanz geprüft (Teil A, A6 und A9):** Der offene Info-Vorfall an ap2 zählt
  bei ap3 als ignoriert; Riegel zu.

### Offen aus 1.59.7 (ap5/ap6 im NI-Baum #152)

- [x] **An der echten Instanz geprüft (Teil A, A1, A6, A8, A9):** Route `selfhealing/v1/facts`:
  `routers_without_place` = 0; ap5 unter ap2 mit beobachteter Kante; ap6 unter ap4 mit
  Mesh-Kante (`link` = `mesh`); Häkchen-Liste bei ap3 ohne ap5. Log ohne Fehler der neuen
  Mesh-Abfrage, Self-Healing weiter „Beobachten“.
- [x] **Switch-Port-Belegung für den NI-Baum:** nicht nötig. Den genannten Fall (AP ohne LLDP hinter einem anderen AP)
  löst seit 1.59.7 die MAC-Tabelle des vorderen APs. Die Tabelle des Switches zeigt nur, dass zwei Router am selben
  Port hängen, nicht, welcher vorne liegt (docs/network-intelligence.md, „Limits“).

### Offen aus dem Fix „Info-Vorfälle am Uplink“ (Self-Healing, PR #154)

- [x] **Sicherheitsfunde zu einem einzelnen Client** sperren weiter an allen Routern. Entschieden am
  2026-12-27 für die vorsichtigere Variante, Begründung in `docs/self-healing.md` 12.3.

### LLM-Konnektor: Aktionen und Bilder

- [x] **Aktionen über eine zweite Adresse,** eigener Schalter, ab Werk aus (`tests/test_llm_actions.py`; am 2026-12-27 über
  den echten MCP-Server eines Test-Home-Assistant mit simuliertem Router ausgeführt).
- [x] **Mit einem echten KI-Programm verbunden** (2026-12-27, claude.ai an der echten Instanz): alle acht lesenden Werkzeuge
  antworten, keine MAC- oder IPv6-Adresse und kein Passwort in den Antworten. Dabei gefunden und behoben: falsche 0
  bei den Geräten je WLAN-Netz, „firewall“ als gestoppt, `truncated` bei erreichter Höchstzahl.
- [x] **Panel als Dashboard-Karte** für Bildschirmfotos (`custom:openwrt-panel-card`). Am 2026-12-27 am echten Home
  Assistant mit der Screenshot-App aufgenommen: acht Ansichten, eine davon in Handy-Breite.
- [x] **Erstes Schalten am echten Router** (2026-12-28, 1.69.2, über claude.ai): ein leeres WLAN an einem Access Point aus und
  wieder an, beides vom nächsten Abruf bestätigt, die übrigen Netze blieben an. Neu-Abfragen, Netzwerkdiagnose und die
  Rückfrage vor dem Ausschalten liefen ebenfalls fehlerfrei. Dabei gefunden und behoben: Aktionen fehlten im
  Audit-Log des Routers, „neu abfragen“ meldete kurz nach einem anderen Abruf alte Daten als fertig.
  Mit 1.70.0 am selben Tag nachgeprüft: zwei Abfragen im Abstand von 3 Sekunden lieferten beide neue Daten, beide
  Einträge stehen in der Diagnose des Routers.
- [x] **Anmeldung nach einem Neustart** bei nur einem Router (im selben Test gefunden und behoben).

### Offen aus 1.59.6 (LLM-Konnektor #149, NI-Router-Adressen #150)

- [x] **Nach dem Update auf 1.59.6 an der echten Instanz prüfen** (erledigt 2026-12-07, Baum wie erwartet, keine neuen Vorfälle): Route
  `selfhealing/v1/facts` als Admin: `topology.routers_without_place` = 1 (der Mesh-AP); der AP
  hinter dem ersten Dumb-AP mit `in_topology true`, Elternteil dieser AP, Kante beobachtet,
  Tiefe 2, `dependants_sure false`, `dependants_unconfirmed` mit den abgeleitet bzw. gar nicht
  eingehängten Routern. Diagnose-Block `intelligence.topology` mit allen APs. Self-Healing
  weiter überall „Beobachten“, Schreib-Routen 403. Neue NI-Meldungen und Vorfälle nach dem
  Update sichten (erwartet, siehe CHANGELOG „Nach dem Update“), `binding_changed`-Häufigkeit
  beobachten.

### Offen aus 1.59.5 (Self-Healing-Nachbarn #146, NI-Topologie #147)

- [x] **An der echten Instanz geprüft** (Teil A, A6, A8, A10, A19):
  Router-Baum in der Diagnose (`intelligence.topology`), APs hinter einem AP mit Platz,
  Route `selfhealing/v1/facts` als Admin, Self-Healing weiter überall „Beobachten“,
  Schreib-Routen 403.

#### NI-Topologie: LLDP hinter abgeleiteter Kante (PR #147)

- [x] **Ableitung aus der FDB auch ohne ARP:** gibt es seit 1.59.7 (`net_rules.fleet_trunk_maps`: eigene MACs der
  Router und die ARP-Tabellen aller Router; `tests/test_ni_fleet_trunk_v1597.py`).
- [x] **Audit für die (Flotten-)Wartung:** Setzen und Beenden der Wartung über
      `intelligence/settings` (`OpenWrtIntelSettingsView.post`) schreibt jetzt einen Eintrag ins
      Audit (`net_audit.py`): wer, wann, `scope: fleet`, Dauer. Die Wartung eines einzelnen
      Routers läuft nicht über diese Route, sondern über seinen Schalter (ohne Audit-Eintrag).
- [x] **Flottenwartung im Diagnose-Download:** der Block `intelligence` zeigt neben der Wartung
      des Routers (`maintenance`) auch die der Flotte (`maintenance_fleet`,
      `maintenance_fleet_until`).
- [x] **Router ohne Platz zählt bei keinem Elternteil:** `behind` bzw. `dependants` des echten
      Elternteils und aller Router darüber wäre dann zu niedrig. Gelöst (Fix nach 1.59.5):
      `Topology.unsure_of` nennt jeden Router ohne Platz oder mit abgeleiteter Kante auf dem Weg
      nach oben; Self-Healing liest `dependants` dann als Mindestwert, Risiko mindestens MEDIUM,
      Häkchen je Router beim Namen (docs/self-healing.md 18.12).
- [x] **ap5 (FRITZ!Repeater) richtig einhängen über flottenweiten ARP/FDB-Abgleich:** ap5 hängt
      abgeleitet unter dem Gateway, eine Ebene zu hoch. Beleg am echten Netz: die Bridge-FDB von
      ap2 zeigt ap5s MAC (aus der ARP-Tabelle des Gateways) an ap2 `lan2`; ap2s Trunk-Map kennt
      ap5 nur nicht, weil ap5 nicht in ap2s ARP steht. Idee: Trunk-Maps aus der eigenen FDB und
      den ARP-Tabellen der ganzen Flotte ergänzen (MAC → Router), dann greift die vorhandene
      Ableitung. Danach fällt ap5 bei ap3/ap2 aus der Häkchen-Liste (18.12), sofern die Kante
      beobachtet oder sonst gesichert ist. Modell: `tests/fleet_real_net_case.py`.
      Erledigt (nach 1.59.6, `fleet_trunk_maps`): ap2s Trunk-Map kennt ap5 an `lan2`; mit ap5s
      LLDP von ap2 auf seinem Weg nach oben ist die Kante beobachtet, ap5 fällt bei ap3/ap2 aus
      der Häkchen-Liste. An der echten Instanz bestätigt (Teil A, A8 und A9).
- [x] **ap6 (802.11s-Mesh) einhängen:** ap6 hängt per Mesh an ap4, keine Seite zeigt das in LLDP
      oder FDB (ap6 hat eine leere Bridge-FDB), daher ohne Platz. Idee: Mesh-Peers aus
      `iwinfo`/`iw dev mesh0 station dump` (MAC des Peers → Router über `collect_own_macs`) als
      eigene beobachtete Kantenart. Bis dahin steht ap6 bei jedem Router auf der Häkchen-Liste
      (18.12). Erledigt (nach 1.59.6, `api.get_mesh_peers`, Kante `mesh`): ap6 hängt beobachtet
      an ap4, `routers_without_place` = 0. **Rest:** ap6 bleibt bei ap2/ap3 auf der Häkchen-Liste,
      solange ap4 selbst nur abgeleitet am Gateway hängt (kein LLDP zwischen Gateway und ap4).
      An der echten Instanz bestätigt (Teil A, A8 und A9).

#### Self-Healing: abgeschaltete oder stumme Router-Einträge (PR #146)

### Offen aus 1.59.4 (Vorher/Nachher und Schlaf-Erkennung #144, Self-Healing C2-I #143)

- [x] **An der echten Instanz geprüft** (Teil A, A6, A16, A19): Vorher/Nachher ohne massenhaft
  falsche „weg“-Einträge, Ereignis-Sensoren „· schläft“, Lücken „nicht beobachtet“, Self-Healing
  weiter überall „Beobachten“, Schreib-Routen 403.

#### Self-Healing C2-I (PR #143)

- [x] Hinweis im Freigabe-Dialog: Nutzt laut Leases kein Client den Dienst, nennt der Dialog unter „Nicht
  sichtbar“ die Geräte, in denen der Router von Hand als DNS-Server eingetragen ist.
- [x] Drift-Zweig `drift_in_service_area` in `MemoryFactsProvider.collect` hat einen eigenen Test.

#### Vorher/Nachher, schlafende Geräte, nicht beobachtet (PR #144)

- [x] **Hysterese für die automatische Schlaf-Erkennung** (`SLEEP_KEEP_*`).
- [x] **Vorher/Nachher nach Roaming:** im Vergleich mit „Jetzt“ steht der neue Router statt „weg“. Zwei gespeicherte
  Zeitpunkte kennen weiter nur das Gateway.
- [x] **CompareView-Verdrahtung** hat einen Test.

### Offen aus 1.59.3 (Switch-Kante #139, Self-Healing C2-G #138 und C2-H #141, Testumgebung #140)

- [x] **Switch-Kante, P3 aus dem Review von #139:** Fehlt beim eingetragenen Switch-Port der Gateway-Port,
  ergänzt ihn die Ableitung aus beiden MAC-Tabellen; bei Gleichstand zweier Switches steht
  „Reihenfolge unklar“ im Hinweis. Ein Switch, der die Adresse des anderen selbst lernt, gilt als vorderer.
- [x] **An der echten Instanz geprüft** (Teil A, A6, A11, A19):
  Switch-Kante Gateway → Switch abgeleitet, Self-Healing-Tab ohne Bedienelemente, alle Router
  „Beobachten“, Schreib-Routen 403.
- [x] **HACS bietet neue Versionen nicht rechtzeitig an.** Kein Fehler im Repo gefunden (Releases und Tags
  sind vollständig). HACS prüft in eigenen Abständen; Weg über „Informationen aktualisieren“ steht in
  INSTALL.md.
- [x] **Vorprüfung vor dem Update: „Drucker unavailable“** gilt als unbekannt und sperrt, bis ein Mensch
  „kein Druck“ bestätigt. Regel in `docs/ha-update-check.md`; im Repo und in den Automationen der
  Anlage gibt es keine Prüfung, die das anders macht (2026-12-27).
- [x] **Test mit Zeitgrenze:** `test_wide_dict` misst jetzt die Rechenzeit des Threads statt der Uhr.

### Offen aus 1.59.2 (Topologie #136, Self-Healing C2-D1/D2/E und Riegel)

- [x] **Topologie: zwei nur per Mesh angebundene Router, die sich gegenseitig sehen** – einer
  bekommt keinen Eltern-Router. Panel arbeitet in Kreisfällen global nach Rang, das Backend
  pro Router (P3 aus dem Review von #136). (1.59.2 (Topologie #136, Self-Healing C2-D1/D2/E und Riegel)) Gebaut: Ein Router unterhalb weicht auf
  seinen nächsten Weg aus; gibt es keinen, hängt der oberste vermutet am Gateway. Das Backend
  liefert je Router genau einen Weg ohne Kreis, das Panel muss nichts mehr auflösen.
- [x] **An der echten Instanz geprüft** (Teil A, A6, A11, A19):
  Uplinks, keine doppelten Kanten in der Verkabelung, leere Buchsen dunkel, AP-Uptime,
  Geräte-Tab ohne Platzhalter-Signal, Self-Healing überall „Beobachten“, Schreib-Routen 403.
- [x] **Hardware-Abnahme des Self-Healing-Schreibwegs:** erster Teil am AP belegt (1.59.3,
  `docs/self-healing.md` Abschnitt 18); Panel-Abnahme siehe „Offen aus 1.59.3“.
- [x] **Self-Healing-Tab (C2-G):** Texte, `write_path` und Riegel als Sperrgrund in 1.59.3
  (#138).
- [x] **Configuration Manager: Restore-Prüfung** läuft erst auf Knopfdruck.
- [x] **Panel fragt den Snapshot mehrfach ab:** an der echten Instanz nicht nachzustellen (eine Abfrage beim
  Laden, dann alle 30 s).
- [x] **Security Center: Router-Namen** kommen aus dem Snapshot (`router_names`).

### Offen aus 1.59.1 (Router-Karte #130, Self-Healing C2-F #129)

- [x] **An der echten Instanz geprüft** (Teil A, A12): Gateway zeigt genau WAN, LAN1–LAN3, jeder AP
  nur seine Buchsen, Kabel zu ap2, ap3 und ap5 docken an die richtigen Buchsen.
- [x] **K1-4:** `self_healing.` steht in `core_models.MODULE_EVENT_PREFIXES` und in
  `docs/dev/configuration-api-v1.md` (C2-H). `self_healing_manual` ist bewusst ein eigenes Modul.

### Offen aus 1.59.0 (Router-Karte #126, Self-Healing C2-A/B/C)

- [x] **An der echten Instanz geprüft** (Teil A, A1, A6, A12): Speicher-Migration von Self-Healing
  ohne Fehler im Log, weiter Observe, Router-Karte für Gateway und jeden AP, Kabel anklicken,
  Switch-Karte da. Ziehen am Handy: siehe „Offen aus früheren Arbeitssitzungen“.
- [x] **Router-Karte: RAM-Verlauf im Backend:** `cpu_history` enthält je Abfrage den RAM-Wert; ohne Messwert
  steht dort jetzt nichts statt 0.
- [x] **Self-Healing-Tab: Texte für die Check- und Grund-Codes aus `heal_preflight.py`** mit C2-G
  (#138, 1.59.3).
- [x] **CI-Job `frontend` ist Release-Gate** (`release.yaml`).
- [x] **Router-Karte: Verkehr je Port als Rate aus dem Backend** (`port_stats[].rx_rate`/`tx_rate`); die LED
  blinkt ab dem ersten Blick, die Port-Details nennen die Werte. Nicht an echten Routern angesehen.

### Offen aus 1.58.2 (WLAN-Schalter #120, Panel #121)

- [x] **An der echten Instanz geprüft** (Teil A, A2 bis A5, A14): Registry ohne
  Doppelte/unavailable, Name und Kategorie der Mesh-Schalter, Client-Zahlen auf ap5. Handy und
  Companion-App: siehe „Offen aus früheren Arbeitssitzungen“.
- [x] **Ausschalten von Mesh/Uplink sperren:** ja. Ausschalten geht erst mit der Router-Option
  `allow_link_off`; eine abgelehnte Automation öffnet einen Reparaturhinweis. Einschalten geht immer.
- [x] **`connected_clients` darf `None` sein:** bleibt so. „Unbekannt“ ist ehrlicher als eine falsche Null.
- [x] **Security Center: rohe Indizien** stehen in Worten.
- [x] **Security Center: Router als gekürzte ID:** erledigt, siehe Router-Namen.
- [x] **Suche** dunkelt Karten ohne Treffer ab; Treffer unter den Clients sind markiert.
- [x] **Mock-Daten:** die Karten zählen die Clients aus der Liste.
- [x] **Client-Liste über den Kanal zuordnen:** Gleicher Name auf zwei Funkmodulen desselben Bands: Feste, verschiedene
  Kanäle ordnen die Geräte zu, wenn sie genau den gerade genutzten Kanälen entsprechen. Sonst weiter keine Liste.

### Automatische Erkennung (Plan `docs/plans/2026-12-01-discovery.md`, 1.56.0)

- [x] **Erkennung über den Hersteller an der echten Anlage** (1.84.0, 2026-12-29): Der neue Test-Router stand drei Minuten nach
      dem Einspielen unter „Entdeckt“, von den eigenen Routern keiner.
- [x] **Umbenannter Router mit fester Adresse hinter einem Switch ohne LLDP** (2026-12-29): blieb unsichtbar, an der echten
      Anlage aufgefallen. Geräte von Router-Herstellern aus der ARP-Tabelle werden jetzt auch gefragt. usteer hätte dort nicht
      geholfen: Der neue Router stand bei keinem der fünf befragten Router als Nachbar.
- [x] Weg 1: Manifest-Matcher DHCP/Zeroconf, anonyme ubus-Probe, Bestätigungsschritt.
- [x] Weg 2: Kandidaten aus Leases und LLDP, Optionsschalter `discovery_suggest`.
- [x] **Vollautomatisch** (Wunsch des Nutzers, `docs/discovery.md`): ein Schalter für alle Router
      (`discovery_auto`, an), altes „aus“ zählt nicht mehr, direkt in den Startassistenten, erneute
      Versuche, ignorierte Geräte bleiben weg. Mit simulierten Routern und OpenWrt 25.12.7 in einer
      virtuellen Maschine geprüft.
- [x] **An der echten Instanz geprüft (AK8; Teil A, A18):** fast 24 h nach dem Neustart keine
      Karte für die eigenen Router und den Switch. Am Gateway war `discovery_suggest` dabei aus.

### Self-Healing (Phase 7, Entwicklerdoku `docs/self-healing.md`, ausgeliefert nur Observe)

- [x] **Alter von `enabled` und der DHCP-Konfiguration begrenzt** (C2-I, P2-1 und P2-2): Steht dnsmasq, wird
  `rc list` sofort und dann alle 30 Minuten gelesen (sonst weiter alle 6 h); die Pool-Zählung ist nach
  zwei ausgefallenen Lesungen unbekannt. Nur mit simulierten Routern geprüft.
- [x] **An der echten Instanz geprüft** (Teil A, A2 bis A4, A6, A7): Entitäten je Router und
      Flotte da, Flotten-Modus „observe“, Tab rendert, keine doppelten oder `unavailable`
      Registry-Einträge, keine neuen WLAN-Schalter.
- [x] **C2, Schreibweg:** `restart_service_typed`, Executor, Freigabe-Routen, `apply_outcome` im
      selben dauerhaften Schritt wie der Endzustand (1.59.0 bis 1.59.3, Riegel zu).
- [x] **Tab: Block `escalation` der Übersicht anzeigen** (C2-G, 1.59.3).
- [x] **Eigener Audit-Modulname für die Drücke (K1-7)** und Security-Veto erst ab
      Schwere `warning` (K1-6), beides mit C2-F (1.59.1).
- [x] **Letzte bekannte Lage abgeschalteter Router speichern:** entfällt (Entscheidung 2026-12-27). Eine harte Sperre
      aus alten Daten würde die ganze Flotte wieder wegen eines Routers sperren, der für immer weg ist. Das
      Häkchen je Router bleibt (docs/self-healing.md 18.10).

### Network Time Machine (Plan `docs/plans/2026-11-21-network-time-machine.md`, 1.50.0 bis 1.52.0)

Entwicklerdoku: `docs/time-machine.md`.

- [x] **Sprünge aus der Zeitreise treffen die Stelle:** Version im Configuration Manager hervorgehoben, sonst der passende
  Bereich (RF-Zeitverlauf, Testverlauf, Anomalien). Mehr geht nicht: Audit-Einträge nennen dort kein Objekt.
- [x] **Phase A** Leseschicht: Route `…/enterprise/timemachine/timeline`, ein Schalter für alle
      Router, Diagnose-Block, Enterprise-Tab „Zeitreise“ (1.50.0).
- [x] **Phase B** Eigener Index: Marken für Ausfälle, HA-Lücken, Kanal/DFS, Uplink und
      Fingerabdruck, Verweis-Marken für Störungen und Konfiguration, Kontrollpunkte (1.51.0).
- [x] **Phase C** Client-Sitzungen über 24 h hinaus, mit eigenem Schalter, Rechten und
      „Client vergessen“; Panel-Ansicht „Client-Sitzungen“ (1.51.0).
- [x] **Phase D** „Zustand zum Zeitpunkt T“ und Vergleich zweier Zeitpunkte, Routen und
      Panel-Ansichten „Zustand“ / „Vergleich“ (1.52.0).
- [x] **Phase E** Client-Marken der Module demselben Client zuordnen (nie über `cli_`-Werte);
      Export für Administratoren (1.52.0).
- [x] **Phase F** Sprünge in die Fach-Tabs (`ref` → Tab, Security Center wählt den Vorfall,
      Konfiguration den Router) (1.52.0).
- [x] **Link aus der Topologie in die Zeitreise:** Rechtsklick auf einen Router → „Zeitreise“ (`router_ids` im
  Snapshot). Mit 1.65.0 an der
  echten Anlage angesehen: der Filter steht auf dem Router.

### Enterprise Core (Plan `docs/plans/2026-11-17-enterprise-core.md`, 1.44.0)

Ausgeliefert. Nutzerdoku: `docs/enterprise-core.md`, Vertrag:
`docs/dev/configuration-api-v1.md`, ACL: `docs/dev/acl-tiers.md`.

- [x] **Gemeinsamer SSH-Pfad prüft den Host-Key,** sobald ein Admin ihn bestätigt hat; ein anderer Key wird vor
      der Anmeldung abgelehnt und einmal im Audit vermerkt. Ohne bestätigten Key wie bisher ohne Prüfung,
      damit der Fallback auf keinem bestehenden Router ausfällt.
- [x] Stabile Router-ID, Registry, Identität, Capabilities, Audit-Log (Teil 1).
- [x] Guard mit Freigaben, Versionsspeicher, Configuration API v1 (Teil 2).
- [x] 1.44.0: gestufte ACL über HA-Neustarts erhalten, ACL-Angebot über den Core
      verteilen, `rf.*` aus der verteilten ACL, Option `config_backup_enabled`
      (Standard aus), SSH-Host-Key-Pins je Router mit Bestätigung, Urteile Q3–Q6,
      Andocken von Security Center, Netzwerkdiagnose und WiFi RF.
- [x] **Oberfläche für Freigaben** (1.45.0, nur was der Configuration Manager braucht):
      Export, ACL-Angebot `config_backup_read` und SSH-Pin bestätigen/zurücksetzen
      im Panel „Enterprise → Konfiguration“.
- [x] **Oberfläche für „Löschen“** (2026-12-27): im Panel, mit Rückfrage.
- [x] **Backup-Engine (`config-manager`) als Provider** (1.45.0): siehe unten.
- [x] **Guard-Ablehnungen:** ab der sechsten gleichen Ablehnung in 10 Minuten wird nur gezählt (Vertrag §19.5).
- [x] **Allgemeiner Audit-Ring mit Modul-Kontingent:** seit dem gemeinsamen Anteil je Modul
      (`AUDIT_MODULE_SHARE`, Vertrag §19.5) erledigt.
- [x] **`npm ci` im Frontend** läuft ohne `--legacy-peer-deps` (npm 10.9 und 11.19 geprüft); CI und Skript umgestellt.
- [x] **Ein MAC-Muster für alle Module:** WiFi RF behält ein eigenes Muster, weil dort MACs direkt an „:“ und
      „->“ stehen, kennt jetzt aber auch die Leerzeichen-Form. Früherer Stand: seit 1.49.4 nutzen Core, Configuration Manager,
      Netzwerkdiagnose und Security Center `core_masking.MAC_IN_TEXT_RE`; WiFi RF
      (`rf_privacy._MAC_IN_TEXT`, ohne Buchstabenregel und ohne Leerzeichen-Form) und
      Traffic haben noch eigene Muster. Angleichen, wenn deren Tests es tragen.
- [x] **`async_reload_entry` in `__init__.py`** (toter Code) entfernt.

### Configuration Manager (Pläne `docs/plans/2026-11-17-config-manager.md`, `docs/plans/2026-11-18-config-manager-integration.md`, 1.45.0)

Ausgeliefert. Nutzerdoku: `docs/configuration-manager.md`.

- [x] **Option „ein zweiter Admin muss zustimmen“** (2026-12-27): `export_second_admin`, ab Werk aus, ein Schalter
      für alle Router; nur der Export ist betroffen, die Regel wird beim Antrag festgelegt.
- [x] **Passphrase in einem Durchgang ändern** (2026-12-27): neuer Schlüssel, ältere Archive werden von
      selbst umgestellt, kein Zwischenstand im Klartext (docs/configuration-manager.md, Abschnitt 15).
- [x] **Klartext-Reste in `removed/` und `orphaned/`** werden beim Umwandeln mit verschlüsselt (2026-12-27).
      Ältere Home-Assistant-Backups bleiben, wie sie sind: An diese Kopien kommt die Integration nicht.
- [x] **Ausgang des SSH-Archivwegs merken** (2026-12-27): Die Anzeige folgt dem letzten echten Versuch. Die
      Lauf-Entscheidung bleibt bewusst: Jeder Lauf fragt weiter, damit das Archiv ohne Zutun wiederkommt.
- [x] **Änderungen am Router verständlich** (2026-12-28): Risiko passt zu den Funden, eigene Änderungen
      tragen „Von dir geändert“, „Übernehmen“ steht in der Zeile, der alte Stand bleibt zum Vergleichen
      erhalten (`tests/test_core_drift.py`).
- [x] Phase 1: Backup (Archiv, UCI-Snapshot, Inventar), Zeitplan, Dienst
      `openwrt_router.create_config_backup`, Versionen mit Dedup und GFS-Aufbewahrung (Core),
      Drift mit Bereichen und Risikostufen, Diff, Restore-Prüfung, Sensoren, Panel-Tab
      „Konfiguration“, Export mit Freigabe, Diagnose.
- [x] **Verschlüsselung der Archive** (2026-12-27): freiwillig, Passphrase und Notfall-Code, alte Archive
      auf Knopfdruck. Geprüft mit `tests/test_config_encryption.py` und im Test-Home-Assistant mit
      simulierten Routern.
- [x] **Vergleich zwischen verschiedenen Routern** (2026-12-27): neueste gespeicherte Versionen, übliche
      Unterschiede getrennt.
- [x] **Löschen von Versionen im Panel** und **Beschreibung nachträglich ändern** (2026-12-27).
- [x] **Größenlimit der Aufbewahrung im Core:** geplante Versionen bleiben, wenn das Entfernen einer
      manuellen Version gereicht hat (strikter `xfail` entfernt).
- [x] **Freier Platz auf dem Router** wird aus der letzten Abfrage gelesen; `insufficient_space` kann
      auslösen.
- [x] `docs/enterprise-core.md` an 1.45.0 angepasst.
- [x] **`authSig` auf GET-Routen** des Configuration Managers wird mit 400 abgewiesen.

### Traffic Analytics (Plan `docs/plans/2026-11-20-traffic-analytics.md`, 1.49.0)

Ausgeliefert. Nutzerdoku: `docs/traffic-analytics.md`, Bauplan:
`docs/plans/2026-11-20-traffic-analytics-bauplan.md`.

- [x] Phasen A–L: Messmodell, Sammlung aus der vorhandenen Abfrage, Verlauf mit Profilen
      `compact`/`standard`, Auffälligkeiten, Kapazität, Flows aus einem externen Collector,
      Routen, Panel-Tab mit Einstellungen, Sensoren, Diagnose, Leistungs- und Qualitätstests
      (1.49.0).
- [x] **W4** Core: `traffic_analytics` und `traffic.` als Namensräume reserviert.
- [x] **W5** Core: Quote je Modul im Audit-Ring (`AUDIT_MODULE_SHARE`).
- [x] **W2** Security Center: auffällige Traffic-Muster zählen als Indikator am Gerät; Mengen und neue
      Ziele nicht.
- [x] **„Verworfen“-Zeile getrennt:** Verdichtung, Ersatz und Ablauf stehen unter „Aufgeräumt (kein Verlust)“.
- [x] **Verlauf je WLAN-Client:** Knopf „Verlauf zeigen“ an jeder Client-Karte im Tab „Clients & VLANs“.
- [x] **W7** Netzwerkdiagnose: Latenz und Verlust je Router fließen über `history_view` in „Kapazität“ und Engpass-Hinweise
      ein (geprüft in `tests/test_traffic_rf_adapter.py`).

### Security Center (Plan `docs/plans/2026-11-17-security-center.md`, 1.46.0)

Ausgeliefert. Nutzerdoku: `docs/security-center.md`.

- [x] Center, Vertrauensbuch, Erkennungen (WLAN, Firewall, DNS, Konfiguration), Syslog-Weg A,
      Routen, Flotten-Sensoren, Diagnose, Panel-Tab (1.46.0).
- [x] **Eingebauter Collector:** wertet das Protokoll aus, das jeder Poll ohnehin liest, jetzt die Vorgabe
      (`security_polllog.py`, `tests/test_security_collector.py`).
- [x] **Bind-Adresse des Syslog-Empfängers einstellbar** (`syslog_host`).
- [x] **Absender mit Hostname:** Home Assistant löst den Namen auf und prüft ihn alle 10 Minuten neu.
- [x] **Zeitzonen-Offset des Routers** wird aus dem Log des Polls gelernt.
- [x] **Router-Namen im Tab Security Center:** erledigt über den Snapshot.
- [x] **Markierung in der Topologie:** Schild mit Zahl an Routern und Geräten, Klick öffnet das Center.
- [x] **Karte „Sicherheit“ in „Einfach“** mit Rat in Alltagssprache, Einschalten per Knopf.
- [x] **Logformate bestätigt:** DNS-Abfrage, dropbear- und LuCI-Anmeldung an OpenWrt 25.12.7 in einer
      virtuellen Maschine (2026-12-27), fw4 seit 1.46.2.
- [x] **Weitere Erkennungen:** falsche Anmeldungen am Router, Anmeldung aus dem Internet, neue
      Portfreigabe, fremder Sender mit eigenem WLAN-Namen, dieselbe MAC an zwei Routern, auffällige
      Traffic-Muster je Gerät. Ungewöhnliche Verbindungszeiten bewusst nicht: Das wäre ein Protokoll,
      wer wann zu Hause ist.
- [x] **`fw_mgmt_access` mit Verwaltungsadressen:** zählt nur Zugriffe auf Router.

### Network Diagnostics / Netzwerkdiagnose (Plan `docs/plans/2026-11-17-net-diagnostics.md`, 1.47.0)

Ausgeliefert. Nutzerdoku: `docs/network-diagnostics.md`.

- [x] **Qualitätswert der Access Points:** kommt jetzt aus den Tests vom Router aus (rund 80 %
      Abdeckung, höchstens 90 Punkte). Ohne diese Tests bleibt er „unbekannt“. Grenze 25 % und
      Deckel `50 + 50 × Abdeckung` sind Startwerte.
- [x] Laufzeit (aus / nicht bereit / bereit), Messungen von Home Assistant (TCP, DNS, HTTP) gegen
      bestätigte Ziele mit SSRF-Schutz, Kette Router → Gateway → WAN → Internet → DNS,
      Ursachenklassen, Statistik, Baselines, Netzqualitätswert mit Abdeckung, begrenzter
      Verlaufsspeicher, Routen, 6 Flotten-Sensoren und ein Gateway-Binärsensor je Router,
      Vorfälle `wan_gateway_changed` und `dns_server_changed`, Kontext aus Configuration Manager
      und Security Center, Panel-Tab, Diagnose-Block (1.47.0).
- [x] **Tests vom Router aus:** Ping zur nächsten Station, ab Werk aus, ohne neues Router-Recht
      (`docs/network-diagnostics.md`, Abschnitt 16). Geprüft im Test-Home-Assistant mit fünf
      simulierten Routern und einem OpenWrt 25.12 in einer virtuellen Maschine.
- [x] **Gateway-Glied messen:** durch die Tests vom Router aus; ohne sie bleibt der Binärsensor
      „Gateway erreichbar“ unbekannt (`not_measured`).
- [x] **Einzelheiten, Ziele und Jitter:** Ansicht für die Route `details`, Ziele und Bereichslisten im Panel einstellbar,
  Jitter-Baseline auch für die Tests vom Router aus, „höher als üblich“ im Verlauf. Geprüft mit Tests und im
  Browser mit Beispieldaten (1200 und 390 px), noch nicht an der echten Anlage.
- [x] **TCP-Messung des Coordinators zu `8.8.8.8:53` (`ping_ms`)** bleibt: Sie ist seit 1.61.0 die Quelle
      des Internet-Protokolls.
- [x] **„Experte“ bei verstummter nächster Station** sagt „antwortet nicht mehr“ statt „Mögliche
  Firewall-Einschränkung“; Router-Namen statt Kürzeln stehen dort seit 1.64.0.

### Client-Stabilität (Plan `docs/plans/2026-11-16-client-stability.md`, 1.42.0)

Ausgeliefert. Nutzerdoku: `docs/client-stability.md`.

- [x] Zustandsautomat je MAC, Stunden-/Tagesbuckets, Score, Muster,
      AP-Vergleich, Empfehlungen, API-Routen, Tab „Stabilität“, Sensoren für
      ausgewählte Clients, eigener Store mit Größengrenze.
- [x] 1.43.0: alle Fensterzahlen im Detail, echte letzte 60 min, grober
      7-/30-Tage-Verlauf, Abbruch-/Reconnect-Balken, AP-Wechsel-Streifen,
      Sortierung nach AP/7 Tagen/Trend, Gewichte und Klassengrenzen im Panel,
      SSID im Store.
- [x] **VLAN-Filter** in der Ansicht „Clients“.
- [x] **Kopfleiste am Handy:** bei 375 px kein Überlauf mehr (im Browser am Mock gemessen).
- [x] **Muster beim Stundenwechsel vorberechnen:** je Poll höchstens 20 ms, verteilt über die Polls.
- [x] **7-Tage-Werte beim Stundenwechsel vorberechnen:** zusammen mit den Mustern.
- [x] **Gastclients früher entfernen:** unter 1 h online und 7 Tage weg. Private MACs ohne Wiederkehr mit
      mehr Online-Zeit bleiben bis `retention_days`.

### Network Intelligence (Plan `docs/plans/2026-11-16-network-intelligence.md`, 1.40.0)

Ausgeliefert. Nutzerdoku: `docs/network-intelligence.md`.

- [x] Ereignisse, Incidents mit Ursache, Health-Score, Entities, HA-Event
      `openwrt_router_incident_event`, Wartungsmodus, Tab „Diagnose“,
      Persistenz über HA-Neustarts (Store `openwrt_router.intelligence`).
- [x] **`async_unload_entry` gibt weiter `bool` zurück,** bewusst: HA 2026.2 (unsere Mindestversion)
      verlangt es, HA 2026.12.3 nimmt es bei Custom-Integrationen weiter an. Umstellen, wenn die
      Mindestversion steigt.
- [x] **Belege im Incident-Detail gruppiert:** eine Zeile je Art mit Anzahl und erstem Zeitpunkt.
- [x] **Aufräumen aus P8 entfällt** (Entscheidung 2026-12-27): Die Regeln in `useAlerts.ts` sind heute die eine
      Problemzählung für „Einfach“, Karten, Statusleiste und „Alarme“ und arbeiten auch ohne Network Intelligence.
      `_record_events` füllt die Zeitleiste in den Router-Details.

### Nach Installation von 1.39.0 (Plan `docs/plans/2026-10-28-ssh-polling-und-audit.md`)

Alles lesend, Installation und HA-Neustart nur nach OK.

- [x] **Diagnose** eines Routers herunterladen und nach MAC-/IP-Mustern,
      Hostnamen und SSIDs durchsuchen (A5).
- [x] **Rollen im Panel:** Gateway + zwei APs; Kanten vorhanden (A12) – über die Snapshot-API,
      Darstellung im Panel nicht angesehen.
- [x] **Poll-Versatz:** im Debug-Log pollt jeder Router weiter, mit
      unterschiedlichen Zeitpunkten (A7).
- [x] **Schnittstellen-Zähler:** `network.device status {}` liefert
      `statistics` für `br-lan`/`wan` (A9).
- [x] **Raten-Sensoren** in HA aktivieren und prüfen, dass sie nicht mehr 0 zeigen (A9) –
      `wan` RX/TX am Gateway aktiviert, Werte im kB/s-Bereich.
- [x] **ARP:** Größe von `/proc/net/arp` am Gateway, `getHostHints`-Antwort (A10).
- [x] **„Nach Updates suchen“** auf Gateway und AP: Dauer, Ausgabe von
      `apk list -u` bzw. `opkg list-upgradable` (A6). Fehlermeldung ohne SSH
      nicht geprüft (kein Router ohne SSH). `ap4` hat 70 Paket-Updates
      offen (u. a. `rpcd`, `ubus`) – Installation nur nach eigener Entscheidung.
- [x] **Tracker:** nach HA-Neustart melden abwesende Clients `not_home` (A3).
- [x] **Recorder:** statt DB-Größe (MariaDB, viele andere Integrationen) direkt in der
      Historie geprüft: `packages`, `system_packages`, `last_check` werden seit 1.39.0
      nicht mehr gespeichert (A8).
- [x] **Dev-Skript `scripts/_add_topology_card.py`** liest das entfernte
      Attribut `topology_snapshot` – gelöscht (kein Dashboard nutzt das Attribut).
- [x] **Frontend-Folgen aus A12:** veraltete (`stale`) Clients/Kanten
      ausgrauen, `lldp_duplicates` als Parallel-Link zeigen, bei mehreren
      Gateways bewusst wählen statt `routerNodes[0]`. Im Browser noch nicht angesehen.

### Fehlerkorrektur nach 1.37 (Plan `docs/plans/2026-10-27-fehlerkorrektur-nach-1.37.md`)

- [x] **WAN-Entities auf `ap2`/`ap4`:** alle sind in Home Assistant deaktiviert (nachgesehen am 2026-12-27).
- [x] P1/P2/P6 (v1.37.5), P3 + ACL v7 (v1.38.0), P4 (v1.38.1), P5 + B2 (v1.38.2),
      B1 (drei Config-Entries ohne Router entfernt).
- [x] **Release v1.38.2 geprüft:** Der Release-Text ist der CHANGELOG-Abschnitt. Die Anzeige im
      HACS-Dialog ist nicht geprüft.
- [x] **GitHub-Repo-Beschreibung** ohne fest eingetragene Versionsnummer aktualisiert.

### HA-Modernisierung (Folgearbeiten aus dem Kompatibilitäts-Review 2026-07)

- [x] **Outage als Repairs-Issue** (v1.29.0) — `fleet.FleetOutageTracker` +
      `issues.py`; gleichzeitige Ausfälle aller Router → ein `lan_unreachable`.
- [x] **SSH-Fallback als Repairs-Issue** mit Knopf „Rechte einrichten“ (`repairs.py`).
- [x] **`topology_card`-WIP-Modul** — fertig: liefert die Dashboard-Karten aus
      (`docs/dashboard-cards.md`).

### Betrieb / Validierung

- [x] **Persistente Event-History** — mit Network Intelligence (Store
      `openwrt_router.intelligence`, 30 Tage). Die alte In-Memory-Timeline im
      Inspector (`_record_events`) bleibt bis zum Aufräumen.

### LLDP-Nachlese (aus dem Merge-Review von PR #14, 2026-09-09)

- [x] **Erledigt 2026-12-27** (eine Quelle: `oui_data.bin`). **OUI-Tabelle existiert doppelt** — `custom_components/openwrt_router/oui.py`
      (~667 Einträge) ist eine Handkopie von `OUI_TABLE` in
      `frontend/topology/src/api.ts`. Eine Quelle festlegen und die andere
      generieren, sonst driften die beiden auseinander. Ist schon passiert:
      `d2:4e:4f` fehlte ab v1.37.0 nur in `oui.py`, das Panel zog in v1.38.2 nach.
- [x] **Ungenutzte LLDP-Konstanten** und weitere in `const.py` entfernt.
- [x] **Checklist-Hinweis:** nennt neben `lldpd` auch den nötigen SSH-Zugang.
- [x] **`ruff` in der CI pinnen** — `tests.yaml` und `release.yaml` installieren
      `ruff==0.17.3`.

### Entities / Features (Roadmap)

- [x] Per-Client Online-Zeit — Attribut `connected_since` am Device Tracker und Sensor
      `ClientConnectionUptimeSensor` (`client_entities.py`)
- [x] Link-Quality-Metriken (Signal/Noise pro Radio) — `OpenWrtRadioSensor` (`sensor.py`)
- Parental Control: siehe „Internet-Pause je Gerät“ im nächsten Abschnitt.
- [x] Welcher Port sieht welche MACs: steht seit 1.21 in den Port-Details („Verbundene Geräte“, aus der Bridge-FDB).

### Ideen aus dem Vergleich mit ähnlicher Software (2026-12-27)

Quellen und Tabelle: `docs/plans/2026-12-27-vergleich-aehnliche-software.md`. Geordnet nach Nutzen und
Risiko; 1 und 2 sind mit 1.61.0 gebaut, 3 ist begonnen. Aufwand: klein = ein PR, mittel = zwei bis drei, groß = eigener Plan zuerst.

**Zuerst bauen:**

- [x] **1. Hinweis auf neue OpenWrt-Version** (klein, Laien und Administratoren). Je Router eine
  Update-Anzeige in HA: installierte und neueste Version, Link zu den Änderungen, Warnung, wenn der
  Versionszweig keine Updates mehr bekommt. Nur Anzeige, kein Installieren. Abschaltbar, weil HA dafür
  einmal am Tag die Versionsliste von openwrt.org lädt.
- [x] **2. Internet-Protokoll** (mittel, Laien und Administratoren). Verfügbarkeit in Prozent, Ausfälle
  mit Beginn und Dauer, Antwortzeit und Verlust über 30 Tage, als Datei für den Internetanbieter.
  Auf Wunsch mit den Werten der HA-Integration Speedtest.net. Nur lesend; Zahlen auch für den
  Wochenbericht nutzbar. Offen: Antwortzeit und Verlust, Werte von Speedtest.net (oben eingetragen).

**Danach:**

- [x] **4. Geräteakte** (docs/device-records.md): Name, Art, Besitzer und Notiz, in „Einfach“ und „Experte“,
  mit simulierten Routern und Beispieldaten im Browser geprüft.
- [x] **Liste aller bekannten Geräte am echten Panel angesehen** (1.63.0, 2026-12-27): 88 Geräte am WLAN, am
  Kabel und ausgeschaltet; nichts geändert.
- [x] **„Ich kenne dieses Gerät“** im Geräteformular, solange das Security Center an ist.
- [x] **Geräteakte: Kabel-Erkennung** nutzt die gemeinsame Regel `wired_presence.py` und nennt den Router.
- [x] **5. Gerät aufwecken** (docs/device-records.md): Knopf in der Liste aller bekannten Geräte, gesendet
  von Home Assistant, mit simulierten Routern geprüft. Der Knopf erscheint an der echten Anlage (1.64.0,
  nicht gedrückt).
- [x] **6. Kabelgeräte als Anwesenheit** (mittel, Laien und Administratoren). Geräte-Tracker für
  Kabelgeräte, die in den Router-Optionen ausgewählt sind (`docs/wired-presence.md`). Geprüft mit
  simulierten Routern, auch im Dialog eines echten Home Assistant (`tests/test_wired_presence.py`).
- [x] **7. Übersicht offener Türen** (mittel, Administratoren). Portweiterleitungen, Firewall-Regeln und
  UPnP des Internet-Routers in „Einfach“ und „Experte“, nur lesend ([docs/port-openings.md](port-openings.md)).
  - [x] Am echten Panel angesehen (1.63.0, 2026-12-27, nur lesend): sieben Zugänge, fünf Standardregeln,
    UPnP nicht installiert, Hinweis auf den vorgeschalteten Router stimmt. Dabei gefunden und in 1.64.0
    behoben: Telefonie-Ports wurden als „Webmin“ gedeutet.
  - [x] UPnP über IPv6 (Pinholes), wo der Router eine eigene Datei dafür führt (`upnp_lease_file6`,
    2026-12-27). Ältere `miniupnpd`-Pakete schreiben sie nirgends auf; das bleibt eine Grenze.
- [x] **9. VPN-Status** (mittel, Administratoren). WireGuard: verbunden ja/nein, letzter Kontakt,
  Verkehr je Gegenstelle. Nur lesend (docs/vpn-status.md), mit simulierten Routern geprüft.
  - [x] Am echten Panel geprüft (1.63.0, 2026-12-27): Tunnel läuft, Name der Gegenstelle, Zeitpunkt des
    letzten Kontakts und Datenmengen stehen da.
- [x] **Fernzugriff schalten** (2026-12-28, Wunsch des Nutzers): WireGuard, DuckDNS und vorhandene Portfreigaben sehen
  und schalten, auch per Automation, Meldung bei Störung (docs/remote-access.md). Geprüft mit simulierten Routern, im
  Test-Home-Assistant und auf OpenWrt 25.12.7 in einer VM.
  - [x] Am echten Router geschaltet (2026-12-28, mit Ja des Nutzers): WireGuard 11 s aus (Warnung bei verbundenem Gerät
    kam, es verband sich von selbst wieder), DuckDNS mit allen Einträgen, eine Portfreigabe für 1 Minute, danach von
    selbst zu.
- [x] **Portfreigaben: Kacheln erklären sich** (2026-12-28, Wunsch des Nutzers): Internet-Adresse, Grund bei fehlendem IPv6,
  UPnP. Geprüft mit erfundenen Daten; der Blick aufs echte Panel folgt nach dem Einspielen.
- [x] **Fernzugriff einzeln schalten** (2026-12-28, Wunsch des Nutzers): je DuckDNS-Eintrag und je VPN-Zugang ein Schalter,
  Knöpfe direkt in der Zeile des Eintrags (Tabellen in „Experte“, Portfreigaben auch in „Einfach“). Geprüft wie oben;
  echter Router offen.
  - [x] Am echten Panel angesehen (2026-12-28, 1.73.0, nichts geschaltet): Knöpfe in allen Zeilen. Dabei gefunden: „—“ statt
    der erlaubten Netze bei einem Zugang, der nie verbunden war (behoben).
- [x] **Portfreigaben anlegen, ändern und löschen, mit Assistent** (2026-12-28, Wunsch des Nutzers, docs/port-openings.md).
  Steht in „Änderungen“ mit „Rückgängig“; der letzte Schritt bietet „Immer dieselbe Adresse“ an, sobald DHCP das am Router darf.
  Geprüft mit simulierten Routern, im Browser auf Handy, iPad und Rechner und auf OpenWrt 25.12.7 in einer VM.
  - [x] Am echten Gateway mit 1.76.0 (2026-12-28): im Formular angelegt, mit „Rückgängig“ gelöscht, vorher und nachher verglichen.
- [x] **Fernzugriff, Ideen 1 bis 3** (2026-12-28, vom Nutzer gewählt): DynDNS-Name gegen die echte Internet-Adresse
  prüfen, VPN-Verbindung melden, VPN oder Portfreigabe nur für eine Zeit öffnen (docs/remote-access.md).
  - [x] Adressprüfung hinter der FRITZ!Box am echten Panel angesehen (2026-12-28): alle Einträge „ja“.
- [x] **Fernzugriff, Idee 4: neues Handy per QR-Code ins VPN** (2026-12-28, vom Nutzer gewählt, docs/vpn-devices.md).
  Geprüft mit simulierten Routern, im Test-Home-Assistant und auf OpenWrt 25.12.7 in einer VM; echter Router offen.

---

## Bedienung für Laien und Fachleute (Plan vom 2026-12-30)

- [x] **Schritt 3, Listen in „Experte“ mit der Tastatur** (2026-12-30): Zeilen, Geräte-Punkte und Seitenfenster; Regel in
  `utils/pressable.test.mjs`, im Browser mit Beispieldaten bei 390 und 1280 px durchgespielt. Mit einem Bildschirmleser noch nicht geprüft.
- [x] **Schritt 9, Handy** (2026-12-30): Fußleiste und Filter zum Aufklappen, kleinste Schrift 11 px, Router-Updates bei 320 px.
  Gemessen mit Beispieldaten bei 320, 390, 640 quer, 820 und 1280 px: nichts ragt hinaus. An einem echten Handy noch nicht.
- [x] **Schritt 10, Sortieren und CSV** (2026-12-30, Befunde U29 und U30): `components/ListTools.tsx`, `utils/listSort.ts`, `utils/csv.ts`,
  `utils/listExport.ts`. Im Browser mit Beispieldaten sortiert und gespeichert; Speichern in der App von Home Assistant noch nicht geprüft.

## Erledigt (Auszug — Details in CHANGELOG.md)

- [x] v1.49.4 — Traffic-Router-Sensoren am Gateway (WAN-Gerät aus netifd), sysfs-Ausweg
      nur für aktive Schnittstellen, MACs in freiem Text (Core, Configuration Manager,
      Netzwerkdiagnose; im Diagnose-Download deren Blöcke) geschwärzt, deutsche Texte für
      alle Traffic-Verwurfszähler, unbenutztes Vite-Plugin entfernt, 130 unique_ids eines
      Gateways festgeschrieben (Grenzen im Test-Docstring)
- [x] v1.38.x — CPU-Last pro Kern + rpcd-ACL v7, Kanal aus dem `config`-Block,
      AP-Interfaces im SSH-Fallback, WAN-Sensoren auf Routern ohne WAN
      standardmäßig aus, Panel ohne OUI-Hersteller bei privaten MACs,
      Release-Texte aus CHANGELOG.md
- [x] v1.37.x — `random_mac`, rpcd-`rc/list`-Leck umgangen, Banderkennung
      (UCI `band`, 6/60 GHz), Panel-Footer/WAN-Rate/HA-Namen, Log-Hygiene,
      `async_get_device`-Deprecation
- [x] v1.29–v1.36 — Repairs (Ausfall, RAM-Druck, Kanalkonflikt), Schalter
      erweiterte WLAN-Sensoren, Kanalplan, Router-Log + ACL v6, DFS-Events,
      DHCP-Pools, klebende/instabile Clients
- [x] v1.20.0 — HA-Kompatibilitäts-Review: `config_entry=` an DataUpdateCoordinator
      (HA-2026.8-Deadline), toter `register_static_path`-Fallback entfernt,
      `integration_type: hub`, HA-Floor 2026.2.0, deutsche Übersetzung (de.json),
      Blueprint auf Plural-Syntax + source_url, Release-Workflow gegated,
      CI-Matrix 3.13/3.14 (3.12 löste HA 2024.x auf), ha-compat pinnt echte Latest-HA
- [x] v1.19.0 — rpcd-Session-Leak-Fix (destroy bei Re-Login), ACL-Re-Validierung,
      Cache für ACL-geblockte Methoden
- [x] v1.18.0 — Subprocess- + Panel-Lifecycle-Hardening, 24h-Prod-Sampler
- [x] v1.17.x — Error-Sensor + Outage-Notifications, sshpass-Security-Fix (`-e` statt argv)
- [x] v1.16.0 — HTTPS-Support (http / https / https-insecure)
- [x] Fixtures `tests/fixtures/router_*.json`, brand/icon 256×256,
      hassfest/HACS/tests/ha-compat/release CI-Workflows, GitHub Releases
