# Bestandsaufnahme des ganzen Projekts (2026-12-30)

**Stand:** fertig als Plan. Gebaut wurde nichts. **Nächster Schritt:** Der Nutzer wählt, womit die Umsetzung beginnt
(Abschnitt 9). Die Bedienung selbst steht im zweiten Papier: [dual-mode-ux-audit.md](dual-mode-ux-audit.md).

Grundlage: `main` mit Version 1.85.0 (Commit `de06bea`).

## 1. Wie geprüft wurde

| Was | Wie | Ergebnis |
| :--- | :--- | :--- |
| Dokumente | CLAUDE.md, Anweisungs.md, README, TODO.md, PROGRESS.md, CHANGELOG (Kopf), docs/TODO-ARCHIV.md, docs/IDEEN.md, die Seiten unter docs/, die Pläne unter docs/plans/ | gelesen |
| Riegel | Konstanten im Code gesucht | Abschnitt 4 |
| Tests | Testdateien und Testfunktionen je Modul gezählt | 486 Dateien unter `tests/`, 10 334 Testfunktionen (mit Varianten laut CLAUDE.md über 14 000) |
| Frontend | `scripts/test.sh frontend` am 2026-12-30 | Typprüfung in Ordnung, 1 325 von 1 325 Tests bestanden |
| Python-Tests | in dieser Durchsicht nicht neu gelaufen | maßgeblich ist die GitHub-CI des letzten Merges |
| GitHub | offene Pull-Requests und Issues abgefragt | keine offenen gefunden |
| Echte Anlage | nicht angefasst | alle Aussagen dazu stammen aus TODO.md und dem Archiv |

Die Status-Wörter in diesem Papier:

| Status | Bedeutung |
| :--- | :--- |
| **fertig** | durch Code und Tests belegt, läuft an der echten Anlage |
| **Hardware offen** | gebaut und getestet, aber ein Punkt an echten Geräten fehlt noch |
| **gesperrt** | gebaut, ein Riegel im Code hält den Schreibweg zu |
| **teilweise** | wesentliche Teile fehlen |
| **Idee** | steht in docs/IDEEN.md, kein Auftrag |

## 2. Kurzfassung

- **Fertig ist sehr viel.** 298 Python-Module mit rund 232 000 Zeilen, ein Panel mit rund 79 000 Zeilen, 49 erklärte
  Fachbegriffe, Deutsch und Englisch, 26 Themen in „Einfach“, in „Experte“ 10 Bereiche und darunter 22 Enterprise-Tabs.
- **Nichts ist „geplant und noch nicht gebaut“.** TODO.md nennt unter „Machbar ohne echte Hardware“ nichts. Alles Offene
  ist Prüfen an echten Geräten (72 Punkte), braucht den Nutzer (25 Punkte) oder ist ein Riegel (4 Funktionen).
- **Ein P0-Fehler wurde nicht gefunden.** Geprüft wurden Riegel, Rechte im Panel und die Fehlerwege im Frontend. Eine
  Sicherheitsprüfung aller Schreibwege Zeile für Zeile war nicht Teil dieser Durchsicht.
- **Die größten Lücken liegen in der Bedienung,** nicht in den Funktionen: rohe englische Fehlermeldungen an drei Stellen,
  Listen in „Experte“ ohne Tastatur, ein veralteter Befehl in der Einrichtung, verschiedene Namen für dieselbe Sache in
  beiden Ansichten. Einzelheiten im zweiten Papier.
- **Für den Einsatz bei Fachleuten fehlen** Rollen über „Administrator“ hinaus, mehrere Standorte, Zurückspielen einer
  Sicherung per Klick, eine Ansicht der Routen und sortierbare Tabellen mit Export (Abschnitt 8).

## 3. Alle Funktionen

Spalte „Tests“: Testdateien / Testfunktionen mit dem Namen des Moduls. Spalte „Wo“: E = „Einfach“, X = „Experte“.

### 3.1 Grundlage

| Funktion | Status | Code | Doku | Tests | Wo | Nächster Schritt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Router abfragen (ubus, SSH als Ersatz) | fertig | `api.py`, `coordinator.py` | README, CLAUDE.md | 7 / 412 | – | Grenze: WAN über PPPoE oder LTE an dieser Anlage nicht prüfbar |
| Entitäten (Sensoren, Schalter, Tracker, Knöpfe, Update) | fertig | `sensor.py`, `switch.py`, `device_tracker.py`, `button.py`, `update.py` | README, docs/REFERENZ.md | Schnappschuss mit 132 IDs | HA | neue Arten im Schnappschuss ergänzen |
| Einrichtung mit Startassistent | Hardware offen | `config_flow.py`, `setup_guide.py`, `setup_inherit.py`, `acl_provisioning.py` | docs/setup-guide.md | 4 / 166 | HA-Dialog | frisches OpenWrt ohne Passwort; Weg ohne „Rechte einrichten“ |
| Automatische Erkennung | fertig, siehe 5.2 | `discovery_*.py` | docs/discovery.md | 2 / 69 | HA „Entdeckt“ | Punkt in TODO.md ist durch den Lauf vom 2026-12-30 belegt |
| Router-Optionen in Abschnitten | fertig | `config_flow.py` | docs/router-options.md | in config_flow | HA-Dialog | – |
| Enterprise Core (Identität, Registry, Audit, Guard, Maskierung) | Hardware offen | `enterprise_core.py`, `core_*.py` | docs/enterprise-core.md | 30 / 520 | X (Zeitreise, Änderungen) | `rf.*` je Router, sobald die Funkanalyse an ist |
| Diagnosedaten ohne Geheimnisse | fertig | `diagnostics.py`, `core_masking.py` | README | 1 Datei | HA | Grenze: Schwärzung trifft selten zu viel |
| Panel, zwei Ansichten, zwei Sprachen | Hardware offen | `topology_panel.py`, `frontend/…/simple`, `i18n/` | docs/panel-views.md, panel-language.md, panel-look.md, panel-glossary.md | 1 325 Frontend-Tests | E, X | Companion-App, Laie probiert aus |
| Dashboard-Karten | Hardware offen | `topology_card.py`, `frontend/…/cards` | docs/dashboard-cards.md | Frontend | Dashboard | in der App ansehen |

### 3.2 Netz und Geräte

| Funktion | Status | Code | Doku | Tests | Wo | Nächster Schritt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Topologie mit Port-Zuordnung | fertig | `topology_*.py` | README | 14 / 382 | X; Karte | Grenzen bei LLDP in docs/IDEEN.md |
| Verwalteter Switch (SNMP, nur lesend) | Hardware offen | `snmp_api.py`, `switch_*.py`, `topology_switch.py` | docs/managed-switch.md | 17 / 298 | X | Einstellungen nach Stromausfall |
| Master-Router (WLAN mitschalten) | fertig | `follow_*.py` | docs/plans/2026-12-01-master-router.md | 7 / 99 | HA-Option | – |
| Geräteakte, Namen, Aufwecken | Hardware offen | `device_records.py`, `device_names.py`, `wake.py` | docs/device-records.md | 2 / 27 | E, X | Aufwecken an echtem Gerät, auch anderes VLAN |
| Anwesenheit am Kabel | Hardware offen | `wired_*.py` | docs/wired-presence.md | 1 / 16 | HA | Kabel ziehen, „abwesend“ prüfen |
| Neue Geräte melden | Hardware offen | `newcomer_*.py` | docs/new-devices.md | `test_new_devices.py` | E, X | am eigenen Handy einschalten, eine Woche laufen |
| Sorgenkinder | Hardware offen | `trouble_devices.py` | docs/trouble-devices.md | 1 / 19 | E, X (Stabilität) | nach einer Woche ansehen |
| Client-Stabilität | Hardware offen | `client_*.py` | docs/client-stability.md | 8 / 319 | X (Diagnose) | Sichtprüfung der Charts, AP-Ausfall als Lücke |
| Network Intelligence (Vorfälle, Ursachen) | Hardware offen | `net_*.py` | docs/network-intelligence.md, realtime-rca.md | 23 / 640 | X (Diagnose, Alarme) | Warnsymbole am echten Handy |
| Was wäre, wenn ein Router ausfällt | Hardware offen | `whatif_*.py` | docs/router-outage.md | 1 / 28 | E, X | mit echtem Neustart vergleichen |
| Hersteller zur MAC | fertig | `oui.py` | – | 1 / 10 | E, X | Liste ab und zu erneuern |

### 3.3 WLAN

| Funktion | Status | Code | Doku | Tests | Wo | Nächster Schritt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| WLAN schalten, Gäste-WLAN mit QR-Code | Hardware offen | `switch.py`, `guest_wifi.py` | docs/guest-wifi.md | 1 / 22 | E | QR-Code mit iPhone und Android scannen |
| WLAN-Passwort auf allen Routern | Hardware offen (frei) | `wifi_pass_*.py` | docs/wifi-password.md | 1 / 61, VM-Test | E, X | erster echter Lauf mit dem Gäste-WLAN |
| WiFi RF Intelligence (Funkanalyse) | Hardware offen | `rf_*.py`, `wifi_rf_entities.py` | **keine eigene Seite** | 37 / 822 | X | Retry-Zählung und Speichergrenze an echten Daten; Seite schreiben |
| Kanalplan | fertig | `channel_plan.py`, `channel_suggest.py` | docs/wifi-tuning.md | 6 / 127 | X | Grenze: Länderregeln |
| WLAN-Abstimmung, automatische Kanalwahl | Hardware offen (frei, Schalter ab Werk aus) | `wifi_tune*.py`, `wifi_balance.py`, `wifi_neighbours.py`, `wifi_scan.py` | docs/wifi-tuning.md | 3 / 49 | E, X | nach der ersten Umstellung beobachten, Schwellen abgleichen |
| Roaming-Prüfung | Hardware offen | `roaming_check.py` | docs/wifi-roaming.md | 1 / 19 | E, X | schnellen Wechsel am echten Gerät belegen |
| Geräte am besten Router | Hardware offen | `router_choice.py` | docs/router-choice.md | 1 / 10 | E, X | nach dem Einspielen ansehen |
| Hilfe beim Aufstellen | Hardware offen | `placement*.py` | docs/router-placement.md | 2 / 37 | E, X | Ort ohne WLAN, Live-Werte am Handy |
| WLAN-Nachtruhe | Hardware offen | `night_*.py` | docs/wifi-night-rest.md | 1 / 42 | E, X | WLAN-Liste nach dem Schalten |
| Urlaubsmodus | Hardware offen | `vacation_*.py` | docs/vacation-mode.md | 1 / 33 | E, X | – |

### 3.4 Internet, Zugang, Sicherheit

| Funktion | Status | Code | Doku | Tests | Wo | Nächster Schritt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Internet-Protokoll | Hardware offen | `internet_log*.py` | docs/internet-log.md | 2 / 37 | E, X | beim nächsten echten Ausfall gegenprüfen |
| „Mein Internet geht nicht“ | Hardware offen | `internet_help.py` | docs/internet-help.md | 1 / 21 | E | von unterwegs, bei echter Störung |
| Netz-Ampel | Hardware offen | `lamp_*.py` | docs/network-light.md | 2 Dateien | HA | beim nächsten echten Ausfall |
| Notfallblatt | Hardware offen | `emergency_sheet.py` | docs/emergency-sheet.md | 1 / 8 | E | vom iPad und Handy drucken |
| Internet-Nutzung | Hardware offen | `usage_*.py` | docs/internet-usage.md | 1 / 11 | E, X | Schwellen nach einigen Wochen |
| Traffic Analytics | Hardware offen | `traffic_*.py` | docs/traffic-analytics.md | 25 / 454 | X | Zähler bei Hardware-Offload, conntrack-Grenze |
| Netzwerkdiagnose | Hardware offen | `diag_*.py` | docs/network-diagnostics.md | 21 / 447 | E („Verbindung der Router“), X | Schwellen an echten Daten |
| Security Center | Hardware offen | `security_*.py` | docs/security-center.md | 26 / 443 | E („Sicherheit“), X | DNS-Hinweise beobachten |
| Portfreigaben ansehen und ändern | Hardware offen | `port_openings*.py`, `port_assist.py`, `port_edit.py` | docs/port-openings.md | 3 / 69, VM-Test | E, X | Einträge mit LuCI vergleichen |
| Firewall („Netze trennen“) | Hardware offen (Schalter ab Werk aus) | `fw_*.py` | docs/firewall.md | `test_firewall.py`, VM-Test | E, X | erste Änderung am echten Router, mit Ja |
| VPN-Status, Fernzugriff schalten | Hardware offen | `vpn_status.py`, `remote_*.py` | docs/vpn-status.md, remote-access.md | 4 / 103, VM-Test | E, X | einzelnen Zugang schalten, mit Ja |
| Neues Gerät ins VPN | Hardware offen (ab Werk aus) | `vpn_devices.py` | docs/vpn-devices.md | in vpn | E, X | erstes Handy per QR-Code, mit Ja |
| Adressen im Netz (DHCP), feste Adressen | Hardware offen | `dhcp_*.py` | docs/dhcp.md | 5 / 102, VM-Test | E, X | Anzeige mit LuCI vergleichen |
| DHCP: Bereich, Optionen, Verteiler | **gesperrt** | `dhcp_engine.DHCP_RELEASED` | docs/dhcp.md | wie oben | X | kleine Änderung an einem Router und zurück, mit Ja |
| Internet-Pause je Gerät | **gesperrt** | `pause_*.py`, `router_files/` | docs/internet-pause.md | 5 / 74, VM-Test | E, X | Abnahme am Hauptrouter, mit Ja |

### 3.5 Betrieb der Router

| Funktion | Status | Code | Doku | Tests | Wo | Nächster Schritt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Sicherungen, Vergleich, Verschlüsselung | Hardware offen | `config_*.py` | docs/configuration-manager.md | 29 / 861 | E, X | Verschlüsselung einschalten (macht der Nutzer), Last messen |
| Zurückspielen einer Sicherung | Idee (Phase 2) | – | docs/IDEEN.md | – | nur Anleitung | eigener Plan |
| Hinweis auf neue OpenWrt-Versionen | Hardware offen | `release_*.py` | docs/openwrt-release-check.md | 1 / 32 | HA, E | Abfrage einmal am Tag beobachten |
| Router-Updates per Klick | fertig (frei seit 1.81.0) | `firmware_*.py` | docs/firmware-update.md | 1 / 37, VM-Test | E, X | Sprung auf neue Hauptversion bleibt außen vor |
| Router ersetzen | **gesperrt** | `replace_*.py` | docs/replace-router.md | 2 / 59, VM-Test | E, X | erster Lauf auf einem übrigen Gerät, mit Ja |
| Selbstheilung, Beobachten | fertig | `heal_*.py` | docs/self-healing.md | 41 / 1 533 | E, X | – |
| Selbstheilung, Reparieren und Automatik | **gesperrt** (Ausnahme je Router) | `heal_engine.py`, `heal_executor.py`, `heal_auto.py` | docs/self-healing.md 18 und 19 | wie oben | E, X | übrige Router einzeln freigeben, Gateway abnehmen |
| Änderungen mit „Rückgängig“ | fertig | `change_log.py`, `change_views.py` | docs/changes.md | 1 / 25 | E, X | – |
| Zeitreise | Hardware offen | `tm_*.py` | docs/time-machine.md | 25 / 286 | X | Grenzen bei Uhrsprüngen in docs/IDEEN.md |
| Wochenbericht | Hardware offen | `weekly_*.py` | docs/weekly-report.md | 1 / 26 | E, X | Benachrichtigung einschalten |
| Prüfung vor Home-Assistant-Updates | fertig | `scripts/ha_versions.py`, Workflow `ha-compat.yaml` | docs/ha-update-check.md | CI | – | Lauf mit der Beta 2027.1 ansehen |
| KI-Zugang (lesend, auf Wunsch mit Aktionen) | fertig (ab Werk aus) | `llm_*.py` | docs/llm-connector.md | 6 / 140 | HA | – |
| Vorlagen für Automationen | fertig | `blueprints/automation/` (6 Stück) | README | 1 Datei | HA | Import-Link „Nachtruhe“ beim Öffnen der Internet-Pause |

### 3.6 Was es nicht gibt

| Thema aus dem Auftrag | Stand |
| :--- | :--- |
| VLANs und Zonen anlegen | nur Anzeige; Anlegen ist als Grenze vermerkt (docs/IDEEN.md, Firewall) |
| Routen ansehen | keine Ansicht im Panel |
| DNS als eigenes Thema | Teil von „Adressen (DHCP)“, der Netzwerkdiagnose und „Mein Internet geht nicht“ |
| Rollen über „Administrator“ hinaus | nur Administrator oder nicht; Export mit zweitem Administrator als Option |
| Mehrere Standorte in einer Oberfläche | nicht vorgesehen |
| Switch schalten (Ports, PoE) | Switch ist nur lesend |

## 4. Riegel im Code

Geprüft am 2026-12-30 im Code. Kein Riegel wurde angefasst.

| Riegel | Wert | Stelle | Bedeutung |
| :--- | :--- | :--- | :--- |
| `DHCP_RELEASED` | `{"host"}` | `dhcp_engine.py:51` | nur feste Adressen frei |
| `PAUSE_RELEASED` | `False` | `pause_engine.py:77` | Internet-Pause zu |
| `REPLACE_RELEASED` | `False` | `replace_engine.py:85` | Umstellen zu, Vorschau geht |
| `WRITE_PATH_RELEASED` | `False` | `heal_engine.py:192` | Reparieren zu |
| `AUTO_HEAL_RELEASED` | `False` | `heal_engine.py:198` | Automatik zu, nur Probelauf |
| `HEAL_TRIAL` | Liste | `heal_engine.py:203` | Ausnahme je Router |
| `FIRMWARE_RELEASED` | `True` | `firmware_engine.py:81` | frei |
| `WIFI_PASSWORD_RELEASED` | `True` | `wifi_pass_engine.py:75` | frei, an echten Routern noch nicht gelaufen |
| `WIFI_AUTO_RELEASED` | `True` | `wifi_tune_engine.py:65` | frei, Schalter ab Werk aus |

Dazu kommen Schalter, die ab Werk aus sind und kein Riegel sind: Firewall ändern, Portfreigaben schalten, VPN-Geräte anlegen,
Tests vom Router aus, KI-Aktionen, Nachtruhe, Zeitreise.

Die Tabelle „Fertig gebaut, aber noch gesperrt“ in TODO.md stimmt mit dem Code überein.

## 5. Abgleich der TODO-Liste

### 5.1 Zahlen

| Gruppe | Offene Punkte |
| :--- | ---: |
| Braucht den Nutzer | 25 |
| Braucht die echte Anlage | 72 |
| Machbar ohne echte Hardware | 0 |
| In einem eigenen Thread | 1 (Internet-Pause, 2 Unterpunkte offen) |

Die Trennung der Dateien wird eingehalten: TODO.md enthält nur Offenes, das Archiv Abgehaktes, docs/IDEEN.md Ideen und Grenzen.
`docs/roadmap.json` passt zur Liste.

### 5.2 Punkte, die vermutlich erledigt oder überholt sind

Hier wird nichts gelöscht. Jeder Punkt braucht einen Blick und dann einen Eintrag im Archiv.

| Punkt in TODO.md | Befund | Vorschlag |
| :--- | :--- | :--- |
| „Positivprobe mit einem echten neuen Router“ (Automatische Erkennung) | Am 2026-12-30 wurde ein Router über „Entdeckt“ eingerichtet (docs/plans/2026-12-30-ap8-einrichtung-befunde.md) | ins Archiv, mit Verweis auf den Plan |
| „An einem echten, neuen Router durchspielen, auch ohne Rechte einrichten“ | Der Weg mit „Rechte einrichten“ ist am selben Tag belegt | kürzen auf den Weg ohne „Rechte einrichten“ |
| „Ersten Lauf mit der Beta 2027.1 ansehen (erwartet um den 2026-12-30)“ | Termin ist erreicht | ansehen und abhaken |
| „Smart Display … am 2026-12-31 auswerten“ | Termin ist morgen | auswerten |
| „Prod-Validierung v1.19/v1.20“ (24 Stunden Speicher von rpcd) | Die Versionen sind Monate alt, seither laufen 7 Router ohne den Fehler | entscheiden: einmal messen oder als überholt ins Archiv |
| „B3: rpcd-Speichermessung mit ACL v6“ | Die Rechte-Datei hat inzwischen Version 9 | wie oben |
| „Hardware-Prüfung, Rest: ACL v7 …“ | zum Teil am 2026-12-27 belegt, Rest bezieht sich auf einen alten Stand | Rest neu fassen oder ins Archiv |
| „1.66.0 zu Ende prüfen“, „1.67.0 zu Ende prüfen“ | je zwei bis vier Reste | mit dem nächsten Durchgang an der Anlage erledigen |

### 5.3 Punkte, die zusammengehören

| Bündel | Punkte heute | Vorschlag |
| :--- | :--- | :--- |
| Rundgang in der Companion-App | „In der Companion-App ansehen“, „Karten in der App ansehen“, „Fachbegriffe in der App antippen“, „Panel am echten Handy prüfen“, „Neues Aussehen am eigenen Handy“, „Datei-Download in der App“, „Notfallblatt drucken“ | eine Prüfliste, ein Termin von etwa 20 Minuten |
| Abnahme der Selbstheilung | 10 Punkte | eine Prüfliste je Router |
| Beim nächsten echten Ausfall | Netz-Ampel, Internet-Protokoll, Wochenbericht, „Mein Internet geht nicht“ | ein Punkt mit vier Häkchen |
| WLAN-Schwellen an echten Daten | Nachbar-Belegung, Sendeleistung, −70 dBm, −80 dBm, 20 Anmeldungen | ein Punkt „Startwerte nach vier Wochen“ |

### 5.4 Stellen in anderen Dokumenten, die nicht mehr stimmen

| Datei | Stelle | Befund |
| :--- | :--- | :--- |
| CLAUDE.md | „Geplante Features“ | nennt Firmware-Hinweis, Internet-Protokoll und Internet-Pause als offene Ideen; alle drei sind gebaut |
| PROGRESS.md | „Jedes Modul außer WiFi RF hat eine eigene Seite“ | stimmt, ist aber eine Lücke: Die Seite fehlt weiter |
| PROGRESS.md | Zeilen zu 1.62 und 1.65 | nennen Kanalwahl und Updates als gesperrt; das war damals richtig, spätere Zeilen berichtigen es. Bleibt als Verlauf stehen |
| `strings.json`, Schritt „rpcd einrichten“ | Befehl mit `opkg` | OpenWrt ab 25.12 nutzt `apk`; siehe zweites Papier, Befund U2 |

## 6. Prüfungen an echten Geräten

Die 72 Punkte aus TODO.md nach dem, was sie brauchen:

| Art | Beispiele | Was nötig ist |
| :--- | :--- | :--- |
| Nur ansehen | Anzeige DHCP gegen LuCI, Namen von Cast-Geräten, Karten im neuen Aussehen, Englisch | ein Durchgang am Panel, nur lesend |
| Warten auf ein Ereignis | echter Ausfall, Router-Neustart, eine volle Woche Daten | nichts tun, dann ansehen |
| Schreiben mit Ja des Nutzers | Firewall, VPN-Zugang, DHCP-Bereich, WLAN-Passwort, Passwort für neuen Router, `psk-mixed` auf `psk2` | je Schritt ein Ja, zu Hause, mit Rückweg |
| Eigenes Gerät des Nutzers | Handy für „Neue Geräte“, QR-Code, Rundgang, Druck vom iPad | der Nutzer selbst |
| Hardware, die fehlt | übriger Router für „Router ersetzen“, PPPoE oder LTE, Geräte mit altem Switch-Treiber, mt76 mit und ohne WED | erst, wenn es so ein Gerät gibt |
| Jemand ohne Technikwissen | Einrichtung und „Einfach“ ausprobieren | eine Person, 30 Minuten, zusehen und mitschreiben |

Der letzte Punkt ist durch keinen Test zu ersetzen.

## 7. Bekannte Grenzen

Vollständig in [docs/IDEEN.md](../IDEEN.md). Die wichtigsten für Nutzer:

- Zeitpläne (Nachtruhe, Urlaub) führt Home Assistant aus. Ist es aus, passiert nichts.
- Eine Sicherung wird nicht per Klick zurückgespielt.
- Neue Netze und Zonen legt man in der Oberfläche des Routers an.
- Die Ansicht „Einfach“ oder „Experte“ gilt je Browser, nicht je Benutzerkonto.
- Geräte mit wechselnder privater Adresse zählen als mehrere Geräte.

## 8. Lücken, nach Wichtigkeit

P0 = Sicherheit, Datenverlust, falsche Diagnose. P1 = wichtige Bedienfehler und wesentliche Lücken. P2 = Komfort. P3 = Zusatz.

| Nr. | P | Lücke | Bereich | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| – | P0 | keine gefunden | – | – |
| L1 | P1 | Rohe Fehlermeldungen auf Englisch beim Laden des Panels | Bedienung | Schritt 1 |
| L2 | P1 | Veralteter Befehl (`opkg`) in der Einrichtung | Einrichtung | Schritt 2 |
| L3 | P1 | Listen in „Experte“ nicht mit der Tastatur bedienbar | Barrierefreiheit | Schritt 3 |
| L4 | P1 | Kein Test, der ganze Abläufe im Browser durchspielt | Qualität | Schritt 0 |
| L5 | P1 | Vier Riegel sind zu, 72 Prüfungen an echten Geräten offen | Abnahme | Prüflisten bündeln (5.3) |
| L6 | P1 | Zustand jeder Aktion ist je Karte anders gelöst | Bedienung | Schritt 6 |
| L7 | P2 | Startseite beantwortet „Geht mein WLAN?“ nicht eigens | Bedienung | Schritt 4 |
| L8 | P2 | Kein Einstieg nach Aufgaben | Bedienung | Schritt 5 |
| L9 | P2 | Dieselbe Sache heißt in beiden Ansichten verschieden, kein Sprung dazwischen | Bedienung | Schritt 7 |
| L10 | P2 | Fachwörter ohne Erklärung in „Einfach“ | Hilfe | Schritt 8 |
| L11 | P2 | Enge Stellen bei 320 px, kleine Schrift und große Fußleiste in „Experte“ am Handy | Handy | Schritt 9 |
| L12 | P2 | Tabellen nicht sortierbar, Export nur in drei Modulen | Fachleute | Schritt 10 |
| L13 | P2 | Seite für die Funkanalyse fehlt, zwei Stellen in CLAUDE.md und TODO.md veraltet | Doku | Schritt 11 |
| L14 | P3 | Rollen, mehrere Standorte, Routen-Ansicht, Zurückspielen per Klick, VLAN anlegen | Fachleute | je ein eigener Plan, nicht Teil dieses Vorhabens |

Verglichen mit Programmen für Fachleute (Stand des Vergleichs: docs/plans/2026-12-27-vergleich-aehnliche-software.md) ist die
Diagnose stark: Vorfälle mit Ursachen, Zeitreise, Kanalplan, Vergleich von Einstellungen. Schwächer sind Verwaltung vieler
Standorte, Rollen und das Ändern von Netzen. Das passt zum Ziel „ein Haus oder ein kleines Büro“.

## 9. Umsetzung in kleinen Schritten

Was daraus geworden ist, steht im [Abschlussbericht](enterprise-product-audit-abschluss.md).

Jeder Schritt ist ein eigener Pull-Request mit Tests, CHANGELOG und Doku. Kein Schritt braucht einen neuen Aufruf am Router,
öffnet einen Riegel oder ändert eine Entitäts-ID. Beide Ansichten nutzen weiter dieselben Daten.

| Schritt | Inhalt | Lücke | Größe | Wie geprüft |
| :--- | :--- | :--- | :--- | :--- |
| 0 | Messung aus dem zweiten Papier als festes Skript `scripts/ux_audit.cjs`: Überlauf, Tippflächen, Namen, Tastatur, bei 320 bis 1280 px, mit Beispieldaten | L4 | klein | Skript läuft lokal und meldet die heutigen Funde |
| 1 | Ein gemeinsamer Baustein für Fehlertexte: ein Satz, was los ist, ein Satz, was zu tun ist, „Erneut versuchen“. Technische Angabe nur in „Experte“ oder zum Aufklappen. Zuerst die drei rohen Stellen, dann die Kopien in den Karten | L1 | mittel | Tests für jeden Statuscode, beide Sprachen |
| 2 | Einrichtung: Text „rpcd einrichten“ ohne veralteten Befehl, zuerst in Alltagssprache, Befehl für `apk` und `opkg` getrennt | L2 | klein | Tests der Texte, de und en gleich |
| 3 | Zeilen in Geräte, Clients, Verkabelung, Alarme, Traffic und Konfiguration mit Tastatur bedienbar; Regel im Test, die neue Fälle verhindert | L3 | mittel | Schritt 0 meldet 0 Funde |
| 4 | Startseite „Einfach“: fünfte Antwort „WLAN“, ein Satz „Du musst nichts tun“ oder „Bitte ansehen“ | L7 | klein | Tests in `simple.test.mjs`, gleiche Problemzahl |
| 5 | Abschnitt „Was möchtest du tun?“ mit acht Aufgaben. Jede öffnet eine vorhandene Zeile | L8 | klein | Test: jede Aufgabe hat ein Ziel |
| 6 | Ein gemeinsamer Zustand für Aktionen (prüft, wartet auf Freigabe, läuft, fertig, fehlgeschlagen, nicht verfügbar, Rechte fehlen) und eine Zeitgrenze für Ladeanzeigen | L6 | mittel bis groß | erst Liste je Karte, dann Karte für Karte |
| 7 | Sprung „In Experte öffnen“ in jeder Karte, in „Experte“ der Name aus „Einfach“ als Untertitel | L9 | klein | Test: jede Karte hat ein Ziel |
| 8 | Fachwörter in „Einfach“: erklären oder ersetzen; Test über die sichtbaren Texte | L10 | klein | neuer Test |
| 9 | Handy: enge Zeilen bei 320 px, Fußleiste in „Experte“ einklappbar, Schrift mindestens 11 px, Tippfläche der Begriffe | L11 | mittel | Schritt 0, Bilder vorher und nachher |
| 10 | Sortieren in Clients, Geräte, Stabilität; CSV für Clients, Geräte, Alarme | L12 | mittel | Tests der Sortierung |
| 11 | Doku: Seite Funkanalyse, CLAUDE.md, TODO-Bündel aus 5.2 und 5.3 | L13 | klein | – |
| 12 | Zwanzig Abläufe (zehn für Laien, zehn für Fachleute) als Browser-Tests mit Beispieldaten | L4 | groß | die Tests selbst |
| 13 | Abschlussbericht: was verbessert wurde, was bleibt | – | klein | – |

Empfohlene Reihenfolge: 0, 1, 2, 3, 4. Danach 5 bis 9 in beliebiger Folge, zuletzt 10 bis 13.

Nach jedem Schritt mit geändertem Frontend: `_PANEL_VERSION` erhöhen, Texte in `i18n/en/` eintragen, Bilder neu aufnehmen, wenn
eine gezeigte Karte anders aussieht.

## 10. Antworten auf die Fragen des Auftrags

| Frage | Antwort |
| :--- | :--- |
| Was ist fertig? | Abschnitt 3: alle Zeilen mit „fertig“ und „Hardware offen“ |
| Was ist nur teilweise fertig? | Nichts im Sinn von „halb gebaut“. Vier Funktionen sind gesperrt (Abschnitt 4), Zurückspielen einer Sicherung fehlt |
| Was ist geplant? | Nichts Neues. Offen sind Prüfungen und Freigaben |
| Was ist überholt oder doppelt? | Abschnitte 5.2 bis 5.4 |
| Was wurde verbessert? | In diesem Schritt nichts, es ist der Plan |
| Was fehlt für Laien? | L1, L2, L6 bis L11, und eine echte Person, die es ausprobiert |
| Was fehlt für Fachleute? | L3, L12, L14 |
| Welche Prüfungen an Geräten? | Abschnitt 6 |
| Die nächsten Aufgaben | Schritte 0 bis 4 |
