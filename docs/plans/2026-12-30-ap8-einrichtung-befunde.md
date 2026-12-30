# Einrichtung von ap8 über „Entdeckt“: Befunde und Plan (2026-12-30)

**Stand:** Alle drei Pakete sind umgesetzt (2026-12-30). **Nächster Schritt:** ein Pull-Request für alle drei.
Version 1.84.0, Home Assistant 2026.12.4. ap8 ist eine FRITZ!Box 7580 mit OpenWrt SNAPSHOT, nur HTTPS mit
selbst signiertem Zertifikat, als Zugangspunkt am Kabel. Das WLAN war auf Wunsch ausgeschaltet.

Kennzeichnung: **verifiziert** = in Home Assistant, im Code oder in einem Lauf gesehen, **Vermutung** = nicht geprüft.

## Ergebnis

Die Einrichtung lief ohne Fehler durch. Danach zeigte Home Assistant aber einen falschen WLAN-Zustand (B1).

| Schritt | Ergebnis |
| :--- | :--- |
| Karte „Entdeckt“ | da, zeigt statt eines Namens zweimal die IP-Adresse (B4) |
| Anmeldung | vom Nutzer eingegeben (Dauer nicht beobachtet), angenommen, weiter mit `rights_partial` („Fast alles klappt“) |
| Rechteprüfung vorher | ❌ Verbundene WLAN-Geräte, WLAN-Signalstärke, Systeminformationen; alle Pflichtfunktionen ✅ |
| „Rechte einrichten“ | höchstens 18 s, danach „Fertig eingerichtet“; nur „Verbundene WLAN-Geräte“ blieb ❌ (B3) |
| Abschluss | höchstens 13 s, Eintrag geladen, Karte weg, kein zweiter Eintrag |

Geprüft etwa zwei Minuten nach dem Abschluss, **verifiziert**:

- 9 Einträge (vorher 8), alle geladen; genau ein neues Gerät mit richtigem Namen, Modell und Firmware.
- 70 Entitäten, keine „unavailable“, keine mit Endung `_2`. ap7 hat 73: dieselben 70 Arten und drei Geräte-Tracker.
- Zahl der Entitäten der anderen Einträge unverändert, Netz-Ampel grün.
- Topologie-Daten: ap8 hängt am Gateway, erkannt über LLDP, Sicherheit „hoch“.
- Log der Integration: nur der bekannte Hinweis zum Benutzer `root`, kein Fehler, kein Reparaturhinweis.
- Diagnosedatei: Suche nach IP-, MAC-Adressen, WLAN- und Router-Namen ohne Treffer, Zugangsdaten geschwärzt.

## Befunde

### B1 – WLAN-Schalter stehen auf „an“, obwohl der Funk aus ist (hoch)

- **Beleg (verifiziert):** Alle 8 WLAN-Schalter von ap8 melden „an“. Per SSH gelesen, vor und nach der
  Einrichtung: `disabled=1` an beiden Radios, keine WLAN-Schnittstelle, `/etc/config/wireless` unverändert.
- **Ursache (verifiziert, lokal nachgestellt):** `_parse_uci_wireless` wertet nur `disabled` am Netz (`wifi-iface`) aus,
  nicht am Radio (`wifi-device`): `api.py:7223-7224`. `_parse_wireless_status` hat dieselbe Lücke (`api.py:7119`).
  Der dritte Leseweg macht es richtig (`api.py:3131-3134`); deshalb fehlt ap8 korrekt im Kanalplan.
- **Folgen:** Falsch sind auch „Topology Status“ (8 aktive Schnittstellen). Aus dem Code gelesen, nicht ausgelöst:
  Gäste-WLAN (`guest_wifi.py:254`), „Mein Internet geht nicht“ (`internet_help.py:272`), LLM-Ausgabe
  (`llm_actions.py:172`). Nachtruhe und Urlaubsmodus (`follow_model.py:283`) hielten die Netze für eingeschaltet und
  würden an einem solchen Router unnötig schalten.
- **Vorschlag:** In beiden Funktionen Netz **oder** Radio berücksichtigen, mit `_uci_bool` wie im dritten Weg.
- **Dateien:** `api.py`, `tests/test_api.py`, CHANGELOG.
- **Test:** Radio aus, Netz aus, beides an, in allen Schreibweisen (`1`, `true`, `on`, …) für beide Funktionen. Aufrufliste
  und unique_ids müssen gleich bleiben (`test_wifi_switch_ids_v1492.py`, `test_unique_ids_snapshot_v1494.py`).
  Zusätzlich: Der Wechsel von „an“ auf „aus“ nach dem Update darf „Master folgen“ und Nachtruhe nichts schalten lassen.
- **Aufwand:** klein, mit Review (wirkt auf mehrere Router).

### B2 – „Einschalten“ hilft nicht, wenn das Radio aus ist (mittel)

- **Beleg (verifiziert im Code, nicht am Gerät):** `set_wifi_state` schreibt nur `disabled` am Netz (`api.py`, ab Zeile 3763).
  Das Radio bleibt aus, der Aufruf meldet trotzdem Erfolg. Nach B1 stünde der Schalter dann richtig auf „aus“, ließe
  sich aber nicht einschalten.
- **Vorschlag:** Vor dem Schreiben prüfen und einen klaren Fehler zeigen: „Der Funk (5 GHz) ist am Router ausgeschaltet.“
  Dazu ein Attribut am Schalter. Das Radio nicht still mit einschalten, denn das brächte alle Netze des Bands auf Sendung.
- **Dateien:** `switch.py`, `api.py`, `action_errors.py`, `strings.json`, `translations/`, `follow_engine.py`, `night_engine.py`.
- **Test:** Schalter, „Master folgen“ und Nachtruhe mit ausgeschaltetem Radio: kein Schreibaufruf, sichtbarer Grund.
- **Aufwand:** mittel. Gehört direkt nach B1.

### B3 – Rechteprüfung kennt nur zwei WLAN-Schnittstellennamen (mittel)

- **Beleg (verifiziert):** `check_capabilities` fragt nur `hostapd.phy0-ap0` und `hostapd.phy1-ap0` (`api.py:2228-2230`).
  ap7, gleiche Plattform wie ap8, nennt seine Schnittstellen `wl0-ap0` und `wl1-ap0`.
- **Folge:** Auf solchen Geräten bleibt „Verbundene WLAN-Geräte“ auch bei laufendem WLAN ❌ (aus dem Code gefolgert). Bei ap8
  war das ❌ wegen des ausgeschalteten WLANs zu erwarten, der Dialog erklärt es aber im letzten Schritt nicht.
- **Vorschlag:** Die vorhandenen `hostapd.*`-Objekte ermitteln und das erste fragen. Gibt es keins, weil das WLAN aus ist,
  „ℹ️ WLAN ist ausgeschaltet“ statt ❌ zeigen.
- **Dateien:** `api.py`, `setup_guide.py`, `config_flow.py`, `docs/setup-guide.md`.
- **Test:** Namen `phy0-ap0`, `wl0-ap0`, frei vergebener Name, kein hostapd, fehlendes Recht.
- **Aufwand:** klein bis mittel.

### B4 – Karte zeigt nur die IP-Adresse (niedrig)

- **Beleg (verifiziert):** Kartentitel und Dialogtext nennen die Adresse als Namen und noch einmal als Adresse. Bei der
  Erkennung über den Hersteller kommt der Name nur aus einem DHCP-Lease (`discovery_candidates.py`, `vendor_candidates`),
  ein Router mit fester Adresse hat keinen. Danach gilt `name = … or ip` (`config_flow.py`, `_async_discovered`).
- **Vermutung widerlegt** (2026-12-30, nur gelesen): Das Gateway sieht ap8 in seiner LLDP-Liste gar nicht, vermutlich weil der Switch
  dazwischen die Meldungen nicht weitergibt. Von dort ist kein Name zu holen.
- **Vorschlag:** Ohne Namen den Hersteller aus der eingebauten Liste zeigen und die Adresse nur einmal nennen.
- **Dateien:** `discovery_candidates.py`, `config_flow.py`, `strings.json`, `translations/`, `docs/discovery.md`.
- **Test:** `tests/test_discovery_scout.py`: Name aus Lease, kein Name mit und ohne bekannten Hersteller.
- **Aufwand:** klein.

### B5 – Router-Passwort lässt sich nicht vorab ändern (mittel)

- **Ablauf heute (verifiziert im Code):** Nach drei abgelehnten Abfragen (`coordinator.py:1447-1454`), beim Laden sofort
  (`__init__.py:593`), öffnet Home Assistant die Neuanmeldung `reauth_confirm`. Ersetzt wird nur das Passwort,
  der Eintrag lädt neu, Optionen und Entitäten bleiben.
- **Lücken:** Es gibt kein „Neu konfigurieren“ (`supports_reconfigure: false`). Kein Test prüft, dass das neue Passwort
  gespeichert wird (`data_updates` kommt in `tests/` nicht vor).
- **Vorschlag:** Zuerst den fehlenden Test, dann `async_step_reconfigure` für Passwort und Benutzer mit Prüfung vor dem Speichern.
- **Dateien:** `config_flow.py`, `strings.json`, `translations/`, `tests/test_config_flow.py`, `docs/setup-guide.md`.
- **Test:** richtiges und falsches Passwort, Router nicht erreichbar, Optionen und unique_id unverändert, Switch ausgenommen.
- **Aufwand:** Test klein, Dialog mittel.

### B6 – Kleinigkeiten (niedrig)

- Der Dialog zeigt „FRITZBox“ statt „FRITZ!Box“: `_clean` entfernt Markdown-Zeichen (`config_flow.py:771-778`).
  Vorschlag: Zeichen maskieren statt löschen. Aufwand klein.
- `docs/setup-guide.md` sagt „noch nicht an echten Routern“ geprüft. Der Weg „Entdeckt“ mit „Rechte einrichten“ ist es jetzt,
  das Vergeben eines Passworts nicht. Aufwand klein.

### B7 – Der Dialog sagt nicht, dass er sich auch per SSH anmeldet (mittel)

Auf ap8 gab es vier SSH-Anmeldungen mit Passwort. Zuordnung aus Uhrzeit und Code:

| Zeit (MEZ) | Wofür | Sagt es der Dialog? |
| :--- | :--- | :--- |
| 16:28:51 | erste Rechteprüfung nach der Passworteingabe: LLDP lesen (`check_capabilities` → `probe_lldp`, `api.py:5927`) | nein |
| 16:29:19 | „Rechte einrichten“: Datei schreiben, `rpcd` neu starten; über ubus fehlte das Recht (`_deploy_acl_ssh`) | Datei und Neustart ja, SSH nicht |
| 16:29:22 | zweite Rechteprüfung, wieder LLDP | nein |
| 16:29:34 | Laden des Eintrags, erste Abfrage (LLDP); die Verbindung wird danach wiederverwendet | nein |

- **Beleg:** Zeiten aus dem Protokoll von ap8 (**verifiziert**), die Zuordnung ist aus dem Code geschlossen. Vor der Zustimmung wird
  nur gelesen, die Aussage „ohne dein Ja ändert sich nichts“ stimmt.
- **Dazu:** Solange kein Host-Schlüssel bestätigt ist, prüft die SSH-Verbindung ihn nicht (`known_hosts=None`, `api.py:3965-3971`).
  Das ist so dokumentiert, der Nutzer erfährt es im Dialog aber nicht.
- **Vorschlag:** Im Anmeldeschritt und bei „Rechte einrichten“ einen Satz ergänzen: Home Assistant meldet sich mit denselben
  Zugangsdaten auch per SSH an. `docs/setup-guide.md` nennt SSH bisher nur beim Schreiben.
- **Dateien:** `strings.json`, `translations/`, `docs/setup-guide.md`. **Test:** vorhandene Übersetzungsprüfung. **Aufwand:** klein.

## Was bei leeren Optionen gilt

| Einstellung | Vorgabe | Wirkung auf das WLAN von ap8 |
| :--- | :--- | :--- |
| Rechte aktuell halten (`acl_auto_deploy`) | an | keine; prüft beim Laden die Datei, schreibt nur bei Bedarf und startet dann `rpcd` neu |
| Tägliche Sicherung | aus | keine |
| Selbstheilung | an, Modus „beobachten“ | keine, führt nichts aus |
| „Master folgen“ | aus; ap8 ist weder Master noch Folge-Router | keine |
| Suche nach neuen Routern | an, ein Schalter für alle | keine |
| Zeitreise, Traffic, WiFi RF, Portfreigaben, VPN-Geräte | aus | keine |

**Keine dieser Vorgaben ändert das WLAN.** Drei Funktionen gelten aber für alle Router und damit auch für ap8:

- **Nachtruhe und Urlaubsmodus:** Wegen B1 gelten die Netze von ap8 dort als eingeschaltet. Sind sie für ein solches Netz aktiv,
  schreiben sie `disabled` am Netz auf ap8 und nehmen es später zurück. Das Radio bleibt dabei aus. Der Urlaubsmodus ist aus,
  der Stand der Nachtruhe ist nicht geprüft.
- **LLM-Aktionen:** Auf dieser Anlage eingeschaltet, ein Schalter für alle Router. Auf Anweisung lassen sich damit auch Netze von
  ap8 schalten. Das Radio schaltet auch dieser Weg nicht ein.
- **Automatische Kanalwahl:** lässt ausgeschaltete Radios aus (`channel_plan.py:242`, `wifi_tune_engine.py`, `_section`).

## Verbesserung: Optionen für neue Router

ap8 startete mit leeren Optionen, also den Vorgaben. Gegenüber ap7 sind dadurch tägliche Konfigurations-Backups und
Zeitreise aus, und der Dialog sagt das nicht. Vorschlag: im letzten Schritt anbieten, „Einstellungen wie bei …“ von einem
vorhandenen Router zu übernehmen, ohne schreibende Funktionen. Aufwand mittel.

Für die Anlage selbst, **nur Vorschlag, nicht gesetzt**: bei ap8 Backups (täglich, mit Prüfung auf Abweichungen) und Zeitreise
einschalten. ap8 erst dann als Folge-Router des Gateways wählen, wenn sein WLAN laufen soll.

## Umsetzung von Paket 1

- `api.py`: alle drei Lesewege berücksichtigen Netz und Radio (`_wifi_state`), in allen UCI-Schreibweisen. Auch der
  SSH-Leseweg hatte die Lücke, das stand noch nicht im Befund.
- `switch.py`: Schalter auf „aus“ mit Attribut `radio_off`; „Einschalten“ wird mit einer klaren Meldung abgelehnt, ohne Schreibaufruf.
- „Master folgen“, Nachtruhe und Urlaubsmodus vergleichen bewusst weiter die Einstellung des Netzes (`network_enabled`). Sonst
  hätte ein ausgeschaltetes Radio am Master die Netze auf allen Folge-Routern ausgeschaltet. An einem Router mit ausgeschaltetem Radio
  stellen sie das Netz also weiter mit um; das ist richtig, falls der Funk später eingeschaltet wird.
- Aus dem unabhängigen Review nachgezogen: Ein Router mit ausgeschaltetem Radio hält die nächtliche Kanalwahl nicht auf, „Änderungen am
  Netz“ mit „Rückgängig“ und die Zeitreise arbeiten mit der Einstellung des Netzes, und der Urlaubsmodus zählt nur Netze, die
  wirklich senden, als letztes eigenes WLAN.
- Tests: `tests/test_wifi_radio_off.py`, dazu zwei Tests in `test_config_flow.py`, dass nur ein geprüftes Passwort gespeichert wird (B5).
- An ap8 nach dem Update angesehen (siehe „Nachprüfung“): alle Schalter „aus“, `radio_off` gesetzt. Einschalten nicht ausprobiert.

## Umsetzung von Paket 2

- B3: `check_capabilities` liest die Namen aus `iwinfo devices` und fragt diese Schnittstellen (höchstens sechs). Gibt es keine, steht
  „ℹ️ … (das WLAN des Routers ist aus, oder er hat keins)“ statt ❌.
- B4: Fehlt der Name, zeigt die Karte den Hersteller aus der MAC-Adresse.
- B6: „!“ bleibt stehen; `docs/setup-guide.md` nennt den an ap8 geprüften Weg.
- B7: Die Anmeldeschritte und „Rechte einrichten“ nennen SSH, Einzelheiten in `docs/setup-guide.md`.
- Nicht am Gerät geprüft: dass `iwinfo devices` bei ausgeschaltetem WLAN wirklich eine leere Liste liefert.

## Umsetzung von Paket 3

- „Neu konfigurieren“ ändert Benutzername und Passwort, geprüft vor dem Speichern. Home Assistant bietet den Punkt für alle Einträge an; bei einem
  Switch verweist er auf dessen Optionen.
- Einstellungen übernehmen: feste Liste nur lesender Optionen in `setup_inherit.py`, Anzeige vor dem Speichern. Ohne passenden
  Router entfällt der Schritt. Was schaltet, ändert, öffnet oder Geräte nennt, ist ausgeschlossen; ein Test hält die Liste fest.
- Nicht am Gerät geprüft: beide neuen Wege.

## Reihenfolge

1. **Paket 1:** B1 und B2, dazu der fehlende Test aus B5. Umgesetzt.
2. **Paket 2:** B3, B4, B6, B7 (alles im Einrichtungsdialog). Umgesetzt.
3. **Paket 3:** „Neu konfigurieren“ aus B5 und Optionen für neue Router. Umgesetzt.

Bis Paket 1 ausgeliefert ist: WLAN-Schalter von ap8 nicht benutzen, ihre Anzeige ist falsch.
Jedes Paket zieht CHANGELOG, TODO und die genannten Dokumente nach.

## Nachprüfung mit 1.85.0 (2026-12-30, 21:18 Ortszeit, nur gelesen)

- Rund fünf Stunden nach der Einrichtung und nach drei Neustarts der Integration, mindestens einer davon ein
  Neustart von Home Assistant (das Update auf 1.85.0 wirkt erst danach): in der Aufzeichnung kein Verbindungsfehler, keine
  Entität „unavailable“, 0 Vorfälle, Router-Log „ok“, Gateway erreichbar, kein Eintrag zu ap8 im Fehlerlog.
- Auslastung 0,4 %, Speicher 22 %. ap7 mit derselben Firmware: 10,7 % und 62 %, dort aber mit laufendem WLAN und vier Geräten.
- „Topology Status“ stand trotz B1 weiter auf 8: Der Sensor zählt aus einer anderen Liste (`ap_interfaces`), deren Feld `enabled`
  `topology_diagnostic.py` nicht beachtete. Behoben, noch nicht am Gerät angesehen.
- Aus demselben Grund nennt die Router-Karte im Panel ausgeschaltete WLANs wie laufende (im Code gelesen); steht in TODO.md.
- „Update-Status“ und „OpenWrt-Version“ zeigen „unbekannt“, gewollt bei SNAPSHOT.
- Die automatische Kanalwahl ist eingeschaltet und lässt ap8 aus, solange sein Funk aus ist.

## Nicht geprüft

- WLAN-Clients und Funk-Daten, weil das WLAN aus ist; damit auch B3 bei laufendem WLAN.
- Aussehen im Panel „Netzwerk“; das Werkzeug für Bildschirmfotos öffnet nur Dashboards.
- Passwortwechsel und WLAN-Schalter am Gerät, beides nur im Code gelesen.
- Ob die Nachtruhe auf der Anlage eingeschaltet ist.
