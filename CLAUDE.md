# ha-openwrt-router — Claude Code Context

## Projekt

Home Assistant custom integration für OpenWrt Router via ubus/rpcd JSON-RPC.
GitHub: https://github.com/magicx78/ha-openwrt-router
Domain: `openwrt_router`
HACS: Custom Repository (Ziel: Default Store)
Stand: Version 1.87.2 (2027-01-02)

## Doku-Pflege (gilt für jede Änderung, ohne Aufforderung)

Jeder Pull-Request aktualisiert die Beschreibungen, die er betrifft, gleich mit:

- **CHANGELOG.md** unter `[Unreleased]`, wenn sich etwas für Nutzer ändert.
- **TODO.md** enthält nur Offenes, in der Gruppe, die zum nächsten Schritt passt (Nutzer, echte Anlage,
  machbar, eigener Thread). Datum im Kopf anpassen, die Tabelle der gesperrten Funktionen aktuell halten.
  Erledigtes dort löschen und abgehakt ins **`docs/TODO-ARCHIV.md`** beim Thema eintragen, nur wenn es im Code oder
  durch eine dokumentierte Prüfung belegt ist. Ideen ohne Termin und bekannte Grenzen: **`docs/IDEEN.md`**.
- **README.md und `docs/`,** wenn sich Funktionen, Optionen, Entitäten oder Grenzen ändern.
- **Bilder** in `docs/images/panel/` und `docs/images/dashboard-cards/` (README) kommen aus
  `scripts/readme_screenshots.cjs` (Dashboard-Karten mit `cards`), nur mit erfundenen Beispieldaten, nie von einer echten Anlage. Sieht eine gezeigte Karte anders aus, neu aufnehmen.
- **Beim Release** zusätzlich Version und Datum hier, in TODO.md und in PROGRESS.md.
- Das Repo ist öffentlich: keine echten Adressen, Namen, SSIDs oder Zugangsdaten.

## Projektstruktur

```
ha-openwrt-router/
├── custom_components/openwrt_router/
│   ├── __init__.py             # async_setup_entry, async_unload_entry, runtime_data
│   ├── manifest.json           # domain, version, codeowners (alphabetisch sortiert für hassfest)
│   ├── const.py                # DOMAIN, Defaults, Konfig-Keys
│   ├── api.py                  # ALLE HTTP/SSH-Aufrufe — OpenWrtAPI Klasse + SSH-Fallback; ab 1.59.0 restart_service_typed/async_session_access (Self-Healing C2-A, noch ohne Aufrufer)
│   ├── release_api.py          # EINZIGER Zugriff auf openwrt.org (zwei öffentliche Listen); release_check.py = Vergleich (reine Logik), release_monitor.py = Tagestakt, Speicher, Reparaturhinweis; Option release_check_enabled (docs/openwrt-release-check.md)
│   ├── firmware_*.py           # Router-Updates per Klick (docs/firmware-update.md): Regeln + Reihenfolge (firmware_model, reine Logik), Shell-Befehle für owut/sysupgrade (firmware_shell, ohne HA-Import, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_firmware_test.py), Prüfung + Lauf + Speicher (firmware_engine, eine Instanz je HA), Admin-Routen (firmware_views); frei seit 2026-12-28 (firmware_engine.FIRMWARE_RELEASED = True); bei geschlossenem Riegel ginge es nur für die Router in FIRMWARE_TRIAL (SHA-256 der Eintrags-ID) und nur mit Backup
│   ├── wifi_pass_*.py          # WLAN-Passwort auf allen Routern (docs/wifi-password.md): betroffene Abschnitte (wifi_pass_model, reine Logik), Shell-Befehle mit Rückweg auf dem Router (wifi_pass_shell, ohne HA-Import, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_wifi_password_test.py), Ablauf + fehlende Geräte (wifi_pass_engine, eine Instanz je HA, einziger Nutzer von api.async_wifi_password_command), Admin-Routen (wifi_pass_views); Passwort nur über die Standardeingabe, nie in Befehl, Log oder Speicher; das jetzige steht nur in der Antwort von /current, /compare vergleicht mit Prüfwerten; Karte in frontend/…/wifipass; Riegel wifi_pass_engine.WIFI_PASSWORD_RELEASED = True
│   ├── dhcp_*.py              # DHCP aller Router (docs/dhcp.md): Netze, Warnungen, Prüfung (dhcp_model, reine Logik), Shell-Befehle mit Rückweg auf dem Router (dhcp_shell, ohne HA-Import, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_dhcp_test.py), Ablauf + Speicher (dhcp_engine, eine Instanz je HA, einziger Nutzer von api.async_dhcp_command und async_read_dhcp_over_ubus, liest nur beim Ansehen), Admin-Routen (dhcp_views); Riegel dhcp_engine.DHCP_RELEASED = {"host"}: feste Adressen frei (Schalter ab Werk aus), Bereich, Optionen und Verteiler gesperrt; Karte und Tab in frontend/…/dhcp (FixedAddress = Schalter für ein Gerät); dhcp_health = älterer Füllstand im Poll
│   ├── replace_*.py            # Router ersetzen (docs/replace-router.md): Aufgaben aus der Sicherung auf einen neuen Router, auch anderes Modell; Regeln (replace_model, reine Logik), Shell-Befehle mit Rückweg auf dem Router (replace_shell, ohne HA-Import, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_replace_test.py), Vorschau, Lauf und Zurücknehmen (replace_engine, eine Instanz je HA, einziger Nutzer von api.async_replace_command), Admin-Routen (replace_views); spielt nie ein Archiv zurück; Karte in frontend/…/replace; Riegel replace_engine.REPLACE_RELEASED = False, die Vorschau geht trotzdem
│   ├── update.py               # Update-Entität „OpenWrt-Version“, nur Anzeige, nie INSTALL
│   ├── snmp_api.py             # ALLE SNMP-Aufrufe — SNMP v2c Client (nur lesend) für den Managed Switch
│   ├── switch_*.py             # Managed Switch (docs/managed-switch.md): Setup/Dispatch (switch_setup), Entitäten (switch_entities), Modell + Coordinator (switch_model, switch_coordinator), ab 1.55.0 Sturm-Erkennung (switch_storm), Schutz-Status (switch_protection), Ereignis + Reparaturhinweise R1–R3 (switch_alerts), ab 1.57.0 Port-Belegung aus der privaten MAC-Tabelle (switch_fdb)
│   ├── topology_switch.py      # Switch-Knoten + Kanten mit provenance/conflict (reine Logik, von topology_mesh aufgerufen)
│   ├── coordinator.py          # OpenWrtCoordinator (DataUpdateCoordinator); detach() beim Entladen: eine späte Abfrage meldet niemandem mehr etwas
│   ├── config_flow.py          # UI Setup Wizard; Optionen in Abschnitten (_OPTION_SECTIONS), Einzelheiten in docs/router-options.md
│   ├── sensor.py               # Uptime, WAN Status, Client Count, RX/TX, etc.
│   ├── switch.py               # WiFi Radios (2.4/5/6 GHz, Guest)
│   ├── binary_sensor.py        # Connectivity, WAN-Connectivity
│   ├── device_tracker.py       # WiFi Clients per MAC
│   ├── button.py               # WiFi Reload, Update, etc.
│   ├── retry_gate.py           # Wachsender Abstand für erneute Erkennung (WLAN-Weg, Dienste)
│   ├── store_guard.py          # Speichern, wenn die Platte nicht schreibt (ab HA 2027.1 wirft Store.async_save): async_save_quietly = loggen und weiter (Läufe von fw_, wifi_pass_, dhcp_, firmware_, replace_engine und der letzte Schreibvorgang der Module ohne Router); async_save_surely = vor einer Router-Änderung, wirft NotStoredError, dann bleibt der Router unberührt; async_save_or_later = nach einer Router-Änderung, ein zweiter Versuch nach einer Minute (port_edit, vpn_devices, remote_timer). „Gespeichert“ heißt seit der Qualitätsphase Q8: die Datei wurde zurückgelesen und enthält den Stand (async_save_surely, async_save_or_later; Parameter in_force = was wirklich gilt, falls später nachgeschrieben wird; async_on_disk für andere Module). Neue Speicher wählen eine der drei
│   ├── repairs.py              # Reparatur mit Knopf „… wird über SSH abgefragt“ (Rechte-Datei neu schreiben)
│   ├── action_errors.py        # Sichtbare Fehler für Buttons und Schalter (nicht in heal_guard: das kennt die API nicht)
│   ├── diagnostics.py           # Redacted diagnostics
│   ├── acl_provisioning.py     # Auto-Setup rpcd ACL via SSH
│   ├── topology.py             # Per-Router topology snapshot (legacy)
│   ├── topology_diagnostic.py  # Snapshot builder per router
│   ├── topology_mesh.py        # Multi-router mesh aggregator + edge detection
│   ├── topology_entities.py    # Topology-related entities
│   ├── topology_panel.py       # Sidebar panel registration + API view (_PANEL_VERSION)
│   ├── topology_card.py        # Dashboard-Karten (docs/dashboard-cards.md): meldet dist/router-cards-loader.js beim Frontend an (_CARDS_VERSION)
│   │   # Enterprise-Module (je Option ein/aus):
│   ├── enterprise_core.py, core_*.py     # Core: Router-Identität, Registry, Audit, Guard, Maskierung (core_masking)
│   ├── config_*.py             # Config Manager: Backups, Diff, Restore (config_manager, config_provider, config_views); Archiv-Verschlüsselung: config_crypto (Format und Programm zum Öffnen, ohne HA-Import), config_vault (Schlüssel, Entsperren); config_fleet_compare (Vergleich zweier Router, reine Logik); core_drift = welche Änderungen am Router die Integration selbst gemacht hat (reine Logik, aus dem Audit); wird ein Eintrag entladen, ruft enterprise_core.forget_entry ConfigurationManager.release_router (config_api), neue Hintergrundaufgaben je Router dort abmelden und in tests/test_unload_counts_*_q12.py mitzählen
│   ├── security_*.py           # Security Center (security_center, security_model, security_rules, security_views); security_polllog = eingebauter Collector aus dem Log des Polls, ohne Router-Aufruf (Vorgabe); Karte „Sicherheit“ in frontend/…/enterprise/security/SecurityCard.tsx
│   ├── diag_*.py               # Netzwerkdiagnose (diag_runtime, diag_core, diag_chain, diag_views); diag_auto = automatische Prüfung von Home Assistant aus (Option auto_checks, an mit dem Modul; Selbstheilung wertet sie nicht aus); diag_router_tests = Tests vom Router aus (Regeln und Ablauf, Option router_tests, ab Werk aus), dauerhaft einziger Nutzer von api.async_diag_router_ping (dazu einmalig auf Knopfdruck internet_help); Karte in frontend/…/links
│   ├── rf_*.py, wifi_rf_entities.py  # WiFi RF Intelligence (docs/wifi-rf.md; rf_center, rf_collector, rf_privacy, rf_views)
│   ├── channel_plan.py, channel_suggest.py  # Kanalplan (reine Logik): Befunde, ab 1.59.12 bewiesene Mesh-Paare (mesh_pairs) und Flotten-Kanalvorschlag mit vermeidbar/unvermeidbar (fleet_plan); fleet.fleet_channel_plan für Repair, Sensor und Panel-Route `enterprise/wifi/channel_plan`; nur Anzeige, nie ein Kanalwechsel
│   ├── wifi_tune*.py, wifi_balance.py, wifi_neighbours.py, wifi_scan.py  # WLAN-Abstimmung (docs/wifi-tuning.md): Schritte, Klassen, Reihenfolge (wifi_tune, reine Logik); automatischer Lauf (wifi_tune_run, reine Logik); automatische Kanalwahl für echte Router (wifi_tune_engine: Schalter ab Werk aus, nächtlicher Lauf, Pause, einziger Nutzer von api.async_set_radio_channel und api.async_set_radio_htmode (160 auf 80 MHz), Riegel WIFI_AUTO_RELEASED); Nachbar-WLANs nur als Kanal und Stärke im Speicher (wifi_neighbours); gemessene Überschneidungen und Hinweise zu Breite, Leistung, Roaming (wifi_balance, reine Logik); Suche nur auf Knopf eines Administrators, einziger Nutzer von api.async_rf_scan (wifi_scan); fleet.wifi_tuning_output für die Routen `enterprise/wifi/tuning`, `tuning/automation` und `neighbours/scan`; Frontend in frontend/…/wifitune
│   ├── roaming_check.py        # Roaming-Prüfung je WLAN (docs/wifi-roaming.md, reine Logik): ob 802.11r/k/v, Verschlüsselung, Schlüssel und Client-Steuerung zwischen den Routern zusammenpassen; liest api._roaming_settings aus der normalen Abfrage (nie einen Schlüssel); fleet.roaming_check_results sammelt ein, Feld `roaming` der Route `enterprise/wifi/tuning`, fleet.roaming_faults für die Selbstheilung (Ablauf G); nur Anzeige
│   ├── router_choice.py        # Geräte am besten Router (docs/router-choice.md, reine Logik): legt die usteer-Antworten aller Router zusammen; fleet.router_choice_output sammelt ein, Route `enterprise/wifi/router_choice`; nur Anzeige; Frontend in frontend/…/choice
│   ├── trouble_devices.py      # Sorgenkinder (docs/trouble-devices.md, reine Logik): Geräte, die über eine Woche immer wieder rausfliegen, mit Grund oder Vermutung; gezählt in client_history (drops), Route `clients/trouble` in client_views; Frontend in frontend/…/trouble
│   ├── whatif_*.py            # Was wäre, wenn ein Router ausfällt (docs/router-outage.md): Regeln (whatif_model, reine Logik), Sammeln aus der letzten Abfrage und Route /what_if (whatif_views); nur Anzeige, kein Router-Aufruf; Reihenfolge = firmware_model.place, korrigiert durch die Port-Tabellen; Frontend in frontend/…/whatif
│   ├── traffic_*.py            # Traffic Analytics (traffic_engine, traffic_output, traffic_views)
│   ├── net_*.py                # Network Intelligence (net_engine, net_rules, net_query)
│   ├── tm_*.py                 # Network Time Machine: Phase A (tm_sources, tm_query, tm_views), eigener Verlauf B/C (tm_marks, tm_store, tm_engine, tm_clients); Bereich „Zeitreise“ im Tab „Protokoll“, frontend/…/enterprise/timemachine
│   ├── heal_*.py               # Self-Healing (Phase 7, docs/self-healing.md): Modell + Speicher (heal_model, heal_store; ab 1.59.0 Minor 3), Engine nur Observe + lesende Routen (heal_engine mit MemoryFactsProvider, heal_views; Schalter self_healing_enabled); ab 1.59.2 heal_executor (einziger Aufrufer von restart_service_typed), Nachprüfung und schreibende Admin-Routen, gesperrt durch heal_engine.WRITE_PATH_RELEASED = False; ab 1.59.3 Tab mit Bedienung (nur bei offenem Riegel), Admin-Schritte, blocked_by, Gesamtüberblick docs/self-healing.md Abschnitt 18; heal_auto = Regeln der Automatik (reine Logik, Abschnitt 19), gesperrt durch heal_engine.AUTO_HEAL_RELEASED = False, bei geschlossenem Riegel nur Probelauf; HEAL_TRIAL = Ausnahme je Router (SHA-256 der Eintrags-ID, jeder weitere nur mit Ja des Nutzers); Schreibweg-Plan docs/plans/2026-12-06-self-healing-c2-schreibweg.md
│   ├── device_records.py, device_views.py  # Geräteakte (docs/device-records.md): Name, Art, Besitzer, Notiz je MAC; name_of() ist die eine Quelle für eigene Namen (topology_mesh._apply_ha_names), Besitzer und Notiz nur für Administratoren (public); Liste aller bekannten Geräte ohne Router-Aufruf
│   ├── usage_*.py             # Internet-Nutzung (docs/internet-usage.md): Logik „üblich oder mehr als sonst“ (usage_model), Routen + Einschalten aller Router (usage_views); liest nur Speicher; ordnet Traffic-Pseudonyme Namen zu (nur in der Antwort). Sonst löst sie nur security_center._traffic_device auf (im Speicher; Klartext nur an Administratoren)
│   ├── wifi_clients.py         # Welche Geräte an welchem WLAN-Netz hängen, dazu „Dienst läuft“ (reine Logik); gemeinsam für switch.py und llm_actions
│   ├── wake.py                 # Gerät aufwecken (docs/device-records.md): Wake-on-LAN, gesendet von HA, einzige Stelle dafür; Route in device_views
│   ├── weekly_*.py            # Wochenbericht (docs/weekly-report.md): Logik (weekly_model), Aufzeichnung aus dem Speicher ohne Router-Aufruf (weekly_engine, eine Instanz je HA), Routen (weekly_views)
│   ├── follow_*.py             # Master-Router (docs/plans/2026-12-01-master-router.md): reine Logik (follow_model), Laufzeit-Controller + Schalter-Hook (follow_engine); Option follow_master_enabled
│   ├── discovery_*.py          # Automatische Router-Erkennung (docs/plans/2026-12-01-discovery.md): Modell (discovery_model), Kandidaten aus DHCP/LLDP (discovery_candidates), anonyme Prüfung + Flow-Start (discovery_scout), Beschreibung docs/discovery.md; Option discovery_auto, ein Schalter für alle Router
│   ├── llm_*.py                # LLM-Konnektor, erste API nur lesend (docs/llm-connector.md, Plan docs/plans/2026-12-07-llm-connector-v1.md): Ausgabe + Maskierung (llm_output), Audit + Ratenlimit (llm_audit), sieben Werkzeuge ohne Router-Aufruf, dazu zwei aus llm_log (llm_tools), Schalter + Registrierung (llm_setup), einziger Nutzer von helpers.llm/probatio (llm_api, erst nach dem Gate); Option llm_connector_enabled. Aktionen (llm_actions: zweite API openwrt_router_control mit eigener Adresse, handelt nur über Entitäten und Module, nie über api.py; Option llm_actions_enabled, ab Werk aus)
│   ├── pause_*.py             # Internet-Pause je Gerät (Plan docs/plans/2026-12-27-internet-pause.md): Regeln (pause_model), Controller mit Speicher (pause_engine), Einrichtung mit Admin-Zustimmung (pause_install; Dateien und Shell-Befehle in pause_files, ohne HA-Import), Schalter je Gerät (pause_entities), Panel-Routen (pause_views; Karte in frontend/…/pause, docs/internet-pause.md), gesperrt durch pause_engine.PAUSE_RELEASED = False; Router-Teil als rpcd-Plugin router_files/ha_openwrt_pause, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_test.py (Workflow openwrt-vm.yaml)
│   ├── wired_*.py             # Anwesenheit am Kabel (docs/wired-presence.md): Regeln (wired_presence, reine Logik aus port_fdb_map), Tracker + Auswahlliste (wired_tracker, unique_id „wired_<MAC>“, von device_tracker aufgerufen); nur gewählte Geräte, Option wired_presence_devices
│   ├── setup_guide.py          # Startassistent (docs/setup-guide.md): reine Logik zu den guide_*/rights_*-Schritten in config_flow; Adressprüfung api.async_check_address; Router ohne Passwort: api.async_accepts_any_password und api.async_set_login_password, nur vom Dialog benutzt; Option acl_auto_deploy; setup_inherit.py = erlaubte Einstellungen zum Übernehmen beim Hinzufügen (feste Liste, nur lesende)
│   ├── guest_wifi.py           # Gäste-WLAN mit QR-Code (docs/guest-wifi.md): Regeln, Freigabe, drei Routen; mit wifi_pass_engine einziger Nutzer von api.async_read_wireless_secrets, nur lesend; das Passwort steht nur in der Antwort von /show
│   ├── newcomer_*.py          # Neue Geräte (docs/new-devices.md): Regeln (newcomer_model, reine Logik), Minutentakt aus dem Speicher ohne Router-Aufruf, Nachrichten an Handys von Administratoren und Entscheidungen (newcomer_engine, eine Instanz je HA), Texte (newcomer_text, nie MAC, IP oder SSID), Admin-Routen (newcomer_views); sperrt nur über die Internet-Pause (pause_views.async_add_and_pause)
│   ├── change_log.py, change_views.py  # Änderungen am Netz mit „Rückgängig“ (docs/changes.md): eine Liste je HA, gemeldet über heal_guard.ManualOutcome.note; jede Änderungsart meldet ihren Rückweg mit async_register_undo an, geschrieben wird nur über das Modul, das die Änderung gemacht hat; nie Passwörter oder Schlüssel; neue schreibende Module schließen sich dort an; Karte in frontend/…/changes
│   ├── night_*.py              # WLAN-Nachtruhe (docs/wifi-night-rest.md): Regeln (night_model, reine Logik), Zeitsteuerung mit Speicher (night_engine, eine Instanz je HA; merkt sich ein WLAN vor dem Ausschalten, vergisst es erst, wenn der Router „an“ meldet), Routen (night_views); schaltet nur über api.set_wifi_state, nie Verbindungen zwischen Routern
│   ├── vacation_*.py          # Urlaubsmodus (docs/vacation-mode.md): Regeln und Texte (vacation_model, reine Logik), Steuerung mit Speicher (vacation_engine, eine Instanz je HA, vor der Nachtruhe eingerichtet), Routen (vacation_views), Schalter (vacation_entities); WLANs schaltet nur night_engine (set_away), Freigaben nur remote_ports; VPN und DynDNS nie
│   ├── vpn_status.py           # VPN-Status WireGuard (docs/vpn-status.md), nur lesend und nur bei offenem Panel; einziger Nutzer von api.async_read_wireguard; nie private oder geteilte Schlüssel, nie `uci network` oder `wg show dump`
│   ├── remote_*.py            # Fernzugriff schalten (docs/remote-access.md): Regeln läuft/Problem/aus (remote_model, reine Logik), Sensoren und Schalter für WireGuard und DDNS (remote_entities), Portfreigaben als Schalter alle 10 min gelesen (remote_ports, Option port_switches, ab Werk aus), jeder WireGuard-Zugang einzeln (remote_peers: liest alle 10 min per SSH nur Name, öffentlichen Schlüssel und „aus“; einziger Nutzer von api.async_read_tunnel_peers und async_set_tunnel_peer), jeder DDNS-Eintrag einzeln (api.async_set_ddns_entry), SSH-Befehle ohne HA-Import (remote_shell, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_remote_test.py); einzige Nutzer von api.async_set_tunnel, async_set_ddns, async_set_firewall_enabled; der Fehlertext von ddns-scripts enthält Tokens und wird nie geloggt; Öffnen auf Zeit mit gespeichertem Ende und Aktion open_for (remote_timer; ein späteres Ende in zwei Schritten: erst `asked` neben `until`, dann an seiner Stelle, damit eine abgelehnte Verlängerung nach einem Absturz nicht gilt), DynDNS-Name gegen die echte Adresse (remote_address, public_ip; Option ddns_address_check), VPN-Verbindungen als Ereignis (remote_visits, event.py; Option vpn_events, ab Werk aus)
│   ├── vpn_devices.py          # Neues Gerät ins WireGuard holen (docs/vpn-devices.md): Schlüssel, freie Adresse, Liste der hier angelegten Geräte, zwei Admin-Routen; einziger Nutzer von api.async_read_tunnel_facts, async_add_tunnel_peer, async_remove_tunnel_peer; der private Schlüssel steht nur in der einen Antwort; Option vpn_add_devices, ab Werk aus
│   ├── port_openings*.py       # Portfreigaben (docs/port-openings.md): reine Logik nach den Regeln von fw4 (port_openings), Lesen auf Abruf mit 10 min Speicher + Admin-Route (port_openings_views); Router-Aufrufe in api.async_read_port_openings, nur lesend, nie im Poll
│   ├── port_assist.py, port_edit.py  # Portfreigaben anlegen, ändern, löschen, zurückholen (docs/port-openings.md): Regeln (port_assist, reine Logik), Ablauf, Speicher der gelöschten und Admin-Route (port_edit); einziger Nutzer von api.async_add_forwards, async_change_forward, async_remove_forwards; Erlaubnis ist die Option port_switches; schreibt nie in uci dhcp; Shell-Befehle mit Rückweg in remote_shell, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_remote_test.py; Assistent in frontend/…/portassist
│   ├── fw_*.py                 # Firewall aller Router (docs/firewall.md): Auswertung „wer darf wohin“ nach den Regeln von fw4, Hinweise, Änderungen und ihre Prüfung (fw_model, reine Logik, nutzt port_openings), Shell-Befehle mit Probe und Rückweg auf dem Router (fw_shell, ohne HA-Import, geprüft auf echtem OpenWrt mit scripts/openwrt_vm_firewall_test.py), Vorschau, Probe, Speichern, Rückgängig (fw_engine, eine Instanz je HA, einziger Nutzer von api.async_firewall_command; Schalter `enabled` im Speicher, ab Werk aus), Admin-Routen (fw_views). Portfreigaben (redirect, ACCEPT aus dem Internet) gehören port_openings und werden hier nie geändert; Karte und Tab in frontend/…/firewall
│   ├── router_log_*.py, log_query.py, log_views.py, llm_log.py  # Protokoll (docs/log.md): einordnen, bereinigen, zusammenfassen (router_log_model, reine Logik), Tagesdateien (router_log_store; umgeschrieben wird nur, was _read_whole ganz liest, _read ist nur zum Anzeigen), Zeiger, Schalter und UDP-Lückenfüller (router_log_engine, eine Instanz je HA, kein Router-Aufruf), eine Liste aus allen Quellen über tm_query (log_query), Admin-Routen (log_views), Werkzeuge log_summary und log_search für die KI (llm_log, an der Adresse mit Aktionen nie Wortlaut); alles ab Werk aus; Frontend in frontend/…/log
│   ├── internet_log.py, internet_log_engine.py  # Internet-Protokoll (docs/internet-log.md): einzige Ausfallrechnung (reine Logik) + Speicher; Quelle ist der Internet-Test jedes Polls (attach_poll_observer), kein Router-Aufruf; scheitert der Poll eines Hauptrouters, prüft die Engine einmal selbst über api.async_help_internet (docs/status-claims.md)
│   ├── device_names.py         # Namen für Geräte, denen der Router keinen gibt (früherer Name, Cast-Gerät, Home Assistant selbst); letzter Schritt von topology_mesh._apply_ha_names, nur Speicher
│   ├── lamp_*.py               # Netz-Ampel (docs/network-light.md): Regeln und Beruhigung (lamp_model, reine Logik), ein Sensor für alle Router (lamp_entities, feste Entitäts-ID sensor.openwrt_network_light, weil der Blueprint openwrt_network_light.yaml sie voreinstellt), liest nur Speicher; Rot heißt immer „kein Internet“
│   ├── placement*.py          # Hilfe beim Aufstellen (docs/router-placement.md): Rundgang mit dem Handy; Regeln (placement_model, reine Logik), Messung, Speicher und Admin-Routen (placement); liest nur auf Abruf über api.async_rf_assoclist, speichert Räume, kein Gerät; Tempo misst der Browser gegen /placement/load (Frontend tempo.ts)
│   ├── internet_help.py        # Knopf „Mein Internet geht nicht“ (docs/internet-help.md): Regeln für den einen Satz (reine Logik), Sammeln nur auf Knopfdruck, Route `internet_help`; Prüfungen in api.async_help_*, nur lesend
│   ├── emergency_sheet.py      # Notfallblatt zum Ausdrucken (docs/emergency-sheet.md): Orte und Telefonnummern, die nur der Haushalt kennt, Speicher + Route; nie ein Feld für Passwörter; Blatt, Reihenfolge und Druck in frontend/…/emergency
│   ├── panel_layout.py        # Router-Positionen der Topologie für alle: Speicher + Route /layout (POST nur Administratoren)
│   ├── oui.py, oui_data.bin    # Hersteller zur MAC aus der IEEE-Liste, lokal; neu bauen mit scripts/build_oui_table.py
│   ├── device_lookup.py        # Gemeinsamer Helfer: Router-Gerät in der Device-Registry suchen (async_get_device_by_identifier, Fallback für ältere Kerne)
│   ├── strings.json            # UI Strings
│   ├── translations/en.json
│   ├── brand/                  # icon.png + icon.svg (für HACS Validation)
│   └── frontend/               # React/TS Topology Panel
│       ├── dist/topology-bundle.js   # Built bundle (~1,5 MB), eingecheckt; topology-bundle.en.js = englisch, topology-panel.js = Lader, der nach der Sprache wählt (docs/panel-language.md)
│       ├── dist/router-cards.js      # Bundle der vier Dashboard-Karten (ohne React), eingecheckt; dazu router-cards.en.js und router-cards-loader.js
│       └── topology/src/             # Vite project (App, components/, utils/, enterprise/, cards/ = Dashboard-Karten, switch/ = Switch-Karte + Adapter, routercard/ = Router-Karte + verschiebbare Positionen ab 1.59.0, brand/ = Farben und gemeinsame Knöpfe, Schalter, Listen und Fehlertexte (plainError.ts) und Zustand einer Aktion (actionState.ts, useActionState.ts; 502, 504 und abgebrochene Verbindung heißen „unklar“ ohne „Erneut versuchen“), Zeitgrenze beim Lesen (readLimit.ts, 90 s) und ein Abruf zur selben Zeit (latestRead.ts, useLatestRead.ts; beim Schreiben hold() oder useReadOrder(), sonst zeigt eine alte Antwort wieder den alten Stand), zweiter schneller Tipp auf eben Erschienenes zählt nicht (useSecondTap.ts) für alle Karten, docs/panel-look.md, neue Karten nur damit, simple/ = Ansicht „Einfach“ + Umschalter, docs/panel-views.md (Fold = eine Zeile je Thema, neue Karten dort einhängen; FirstChoice = einmalige Frage „Einfach oder Experte?“), glossary/ = Fachbegriffe, docs/panel-glossary.md, internetlog/ = Internet-Protokoll, helpcheck/ = „Mein Internet geht nicht“, openings/ = Portfreigaben, portassist/ = Assistent und Formular für Portfreigaben, pause/ = Internet-Pause, remote/ = Knöpfe für VPN, DynDNS und Portfreigaben, log/ = Protokoll und „Was ist passiert?“, healing/ = Selbstheilung in „Einfach“ und „Experte“, weekly/ = Wochenbericht, usage/ = Internet-Nutzung, wifitune/ = WLAN-Abstimmung, nightrest/ = WLAN-Nachtruhe, newcomers/ = Neue Geräte, changes/ = Änderungen zurücknehmen, vacation/ = Urlaubsmodus, backups/ = Router-Sicherungen in „Einfach“, links/ = Verbindung der Router, placement/ = Hilfe beim Aufstellen, emergency/ = Notfallblatt, whatif/ = Was wäre, wenn ein Router ausfällt, wifipass/ = WLAN-Passwort, dhcp/ = Adressen im Netz, firewall/ = Firewall, replace/ = Router ersetzen, firmware/ = Router-Updates)
├── tests/
│   ├── conftest.py
│   ├── test_api.py             # ubus + SSH-Fallback
│   ├── test_button.py
│   ├── test_config_flow.py
│   ├── test_coordinator.py
│   ├── test_dhcp_leases.py
│   ├── test_diagnostics.py
│   ├── test_sensor.py
│   ├── test_switch.py
│   ├── test_topology_mesh.py   # Mesh aggregator (inter-router edges)
│   ├── test_memory_leak_v1178.py    # Heap + RSS regression checks
│   ├── test_sshpass_security_v1179.py  # No '-p <pw>' in argv
│   ├── test_wifi_switch_ids_v1492.py   # rpcd-getreues Router-Modell + Aufrufliste 1.47.1
│   ├── test_unique_ids_snapshot_v1494.py  # 132 unique_ids eines Gateways (Grenzen im Docstring)
│   ├── full_router_kit.py      # Gateway-Modell: volle ubus-Poll-Daten + rpcd-getreues WLAN
│   ├── browser/                # 53 Abläufe im echten Browser, Node + Playwright (docs/browser-tests.md); neue Karten dort ergänzen; abtippen.mjs tippt jeden Knopf der Ansicht „Experte“ und setzt nach einer Unterbrechung fort (läuft nicht bei jeder Änderung)
│   └── …                       # über 17 000 Tests
├── scripts/                    # mock_router.py, dev_start.py, check_panel_build.mjs (frontend/dist/ gegen einen sauberen Bau), ha_versions.py + check_ha_api.py (ha-compat, tests.yaml), release_gate.py (Entscheidungen des Release-Ablaufs, docs/release-ablauf.md, geprüft in tests/test_release_gate_q13.py), ux_audit.cjs (misst das Panel in fünf Größen, docs/panel-look.md „Messen“), …
├── .github/actions/ha-tests/   # gemeinsame Schritte: genau eine HA-Version installieren, belegen, testen, Namen prüfen
├── .github/workflows/
│   ├── hassfest.yaml           # HA manifest validation
│   ├── hacs.yaml               # HACS validation
│   ├── tests.yaml              # ruff check + ruff format + pytest (3.13, 3.14), niedrigste HA-Version aus hacs.json (ha-floor), SNMP-Untergrenze, Panel-Tests, sauberer Bau des Panels gegen `frontend/dist/`, Browser-Abläufe, KI-Zugang mit MCP; auch von release.yaml aufgerufen. Kein Job darf dort bedingt sein
│   ├── openwrt-vm.yaml         # rpcd-Plugin, Firmware-Update, Fernzugriff, WLAN-Passwort, DHCP, Firewall und Router ersetzen auf OpenWrt in QEMU, nur bei Änderungen daran
│   ├── ha-compat.yaml          # neueste stabile HA-Version + Beta (docs/ha-update-check.md), legt bei Fehlern ein Issue an
│   └── release.yaml            # Release bei Push auf main: wartet auf tests.yaml, hassfest, hacs, bei Bedarf OpenWrt-VM und HA-Beta; Tag auf den geprüften Commit (docs/release-ablauf.md)
├── brand/                      # Repo-Root brand assets (Original)
│   ├── icon.png                # 256x256px
│   └── icon.svg
├── hacs.json                   # name, homeassistant min, render_readme
├── README.md
└── CHANGELOG.md
```

## Architektur — Eiserne Regeln

```
api.py          ← ALLE HTTP/SSH-Calls. Nie woanders.
snmp_api.py     ← ALLE SNMP-Calls. Nie woanders.
release_api.py  ← ALLE Calls an openwrt.org. Nie woanders, nie mit Angaben über Router oder Nutzer.
public_ip.py    ← EINZIGER Weg zur eigenen Internet-Adresse (Standort-Dienst von HA), ohne Angaben über Router oder Nutzer.
wake.py         ← Einziger Sender des Wecksignals (Wake-on-LAN). Kein Router-Aufruf.
coordinator.py  ← Polling (60s, adaptiv: 120s bei CPU-Last, 300s bei SSH-Fallback)
sensor.py       ← Lesen aus coordinator.data — kein Netzwerk
switch.py       ← Lesen + Schreiben über api.py — kein direktes HTTP
config_flow.py  ← Ruft api.async_test_connection() auf
__init__.py     ← Verkabelt alles, sonst nichts
```

**Entities rufen niemals direkt HTTP auf.**
**coordinator.py kennt keine Entity-Typen.**

## OpenWrt API — Kommunikation

Alle Calls via HTTP POST `http://{host}:{port}/ubus` als JSON-RPC:

```python
payload = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "call",
    "params": [auth_token, namespace, method, params]
}
```

Auth-Token: 32-Zeichen Session-Token von `session.login`.
Error Code 6 = Token abgelaufen → neu einloggen und retry.

Wichtige ubus-Calls:
- `system / info / {}` → uptime, memory
- `network.interface.wan / status / {}` → WAN up/down, IP
- `hostapd.{iface} / get_clients / {}` → verbundene WLAN-Clients
- `network.wireless / status / {}` → Radio-Status
- `network.wireless / up|down / {}` → Radio ein/aus
- `luci-rpc / getDHCPLeases / {}` → DHCP-Leases (MAC → IP → Hostname)

## Python-Standards

- `from __future__ import annotations` auf jeder Datei
- Type Hints überall
- `_LOGGER = logging.getLogger(__name__)` in jedem Modul
- `async_get_clientsession(hass)` — niemals eigene aiohttp Session
- `UpdateFailed` in `_async_update_data` werfen, nie schlucken
- `@dataclass(frozen=True)` für EntityDescription
- Defensive: `data.get("key")` statt `data["key"]` in Entity-Properties
- Empfänger an `async_dispatcher_connect` sind `@callback`-Funktionen oder
  Coroutinen, nie ein Lambda.

## So testest du (Sitzungen und Worktrees)

Eine gemeinsame Testumgebung für alle Worktrees, gebaut von `scripts/test-env.sh`
unter `~/.cache/ha-openwrt-router/` (außerhalb der Worktrees, nicht in `.claude/`).
Keine eigene venv, kein `pip install` und kein `npm ci` im Worktree.

```bash
scripts/test.sh                        # ruff check + ruff format --check + volle pytest-Suite (-n auto)
scripts/test.sh tests/test_api.py -k x # gezielt, Argumente gehen an pytest
scripts/test.sh lint                   # nur ruff (wie CI)
scripts/test.sh frontend               # tsc --noEmit + npm test, node_modules geteilt (Symlink), danach panel-build
scripts/test.sh panel-build            # frontend/dist/ gegen einen sauberen Bau prüfen (docs/panel-language.md)
scripts/test.sh browser                # 53 Abläufe des Panels im echten Browser (docs/browser-tests.md)
scripts/test.sh info                   # Pfade, Versionen, Alter der Umgebung
HA_OPENWRT_TEST_PY=3.14 scripts/test.sh  # gegen Python 3.14 (CI prüft 3.13 und 3.14)
HA_OPENWRT_TEST_WORKERS=8 scripts/test.sh  # weniger xdist-Worker, wenn mehrere Sitzungen testen
```

- Versionen kommen aus derselben Zeile wie in der CI (`pip install homeassistant …` in
  `.github/workflows/tests.yaml`) plus `pytest-xdist`. Ändert sich die Zeile, baut das
  Skript automatisch eine neue Umgebung daneben; ein Neubau ist mit `flock` gesperrt.
  Sie muss die erste solche Zeile der Datei bleiben und im Job `test` stehen
  (`tests/test_release_gate_q13.py` prüft das).
- Getestet wird immer der Code des Worktrees, in dem `scripts/test.sh` liegt
  (`tests/test_worktree_isolation.py` prüft das). `.pytest_cache` bleibt je Worktree.
- Die CI installiert die neuesten Versionen; lokal hinterher → `scripts/test-env.sh rebuild`.
  Builds, auf die kein Worktree mehr zeigt und die kein Prozess nutzt, entfernt
  `scripts/test-env.sh prune`.
- **Maßgeblich bleibt die GitHub-CI.** Der lokale Lauf ersetzt sie nicht.

## Lehren aus 1.49.x

- Änderungen an Router-Aufrufen in `api.py` oder an unique_ids brauchen einen
  Test gegen die aufgezeichnete Aufrufliste bzw. die unique_ids des vorigen
  Release-Stands (`tests/test_wifi_switch_ids_v1492.py`,
  `tests/test_unique_ids_snapshot_v1494.py`).
- `tests/test_unique_ids_snapshot_v1494.py` hält 132 unique_ids eines Gateways fest
  (Modell `tests/full_router_kit.py`, zwei Polls ohne SSH): 111 bei ausgeschalteten
  Enterprise-Modulen (statische, WAN-, Schnittstellen-, Port-, AP- und DHCP-Pool-Sensoren,
  WLAN- und Dienst-Schalter, Device Tracker, Buttons, Binärsensoren, Update-Entität, Netz-Ampel), 12 WLAN-unique_ids
  des iwinfo-Wegs (Schalter nach ifname, Rausch-/Signal-Sensoren), 9 mit Traffic. Nicht
  abgedeckt: WiFi RF, Netzwerkdiagnose, Security Center, Configuration Manager, Network
  Intelligence, Client-Stabilität, Internet-Pause (`…_internet_{Gerät}`, geprüft in `test_pause_panel.py`), Fernzugriff (`…_remote_*`, geprüft in `test_remote_access.py`), Traffic-Client-Sensoren, `…_hwmode`, WLAN über
  `network.wireless`/SSH. Neue Entitätsarten dort ergänzen.
- Das Test-Router-Modell verhält sich wie echtes rpcd: `iwinfo info {}` ohne
  `device` → Status 2 (Invalid argument), kein `network.wireless`.
- Texte im Frontend stehen auf Deutsch im Quelltext und brauchen einen Eintrag in
  `frontend/topology/i18n/en/` (docs/panel-language.md), sonst scheitert `npm test`.
- Frontend neu gebaut → `_PANEL_VERSION` auf einen nie ausgelieferten Wert
  setzen, sonst behalten Browser das alte Bundle.
- Ein nachgebautes `hass` im Test muss eine Coroutine, die es über
  `async_create_task` bekommt, ausführen oder schließen. Ein blankes `MagicMock`
  lässt sie liegen; `tests/conftest.py` (`_no_probe_left_unstarted`) lässt den
  verursachenden Test dann scheitern. Reste nach dem Entladen zählt
  `tests/test_background_leftovers_q2.py`.

## Geplante Features

Hier steht mit Absicht keine Liste, sie veraltet. Offenes und gesperrte Funktionen: [TODO.md](TODO.md),
Ideen ohne Termin und bekannte Grenzen: [docs/IDEEN.md](docs/IDEEN.md), Etappen: [docs/roadmap.json](docs/roadmap.json).

## HACS Status

### Custom Repository — voll funktional ✅
- [x] `hacs.json` vorhanden (cleaned: `category` + `iot_class` raus, gehören in manifest.json)
- [x] `custom_components/openwrt_router/` korrekte Struktur
- [x] `README.md` vorhanden
- [x] `brand/icon.png` (256×256, 16 KB) im Repo-Root UND in `custom_components/openwrt_router/brand/`
- [x] GitHub Releases automatisch je Version (`release.yaml`)
- [x] `hassfest` + `hacs/action` CI Workflows alle grün
- [x] `manifest.json` mit `issue_tracker` + alphabetisch sortiert (hassfest-konform)
- [x] GitHub Topics gesetzt: home-assistant, hacs, openwrt, custom-component, ubus, rpcd, …

### HACS Default Store — erster Anlauf geschlossen
- [x] PR an `hacs/default` eingereicht (#6421, 2026-03-20) — **2026-03-21 ungemerged
      geschlossen**; Neuanlauf siehe HACS_REGISTRATION.md
- [ ] PR an `home-assistant/brands` Repo (für Default-Store-Listing nötig)
- [ ] Neu-Einreichung nach aktuellem HACS-Prozess (hacs.xyz/docs/publish)

## Commit-Konventionen

```
feat(sensor): add bandwidth RX/TX sensors
fix(api): handle token expiry with automatic retry
chore(ci): add hassfest GitHub Actions workflow
docs(readme): add DHCP enrichment to roadmap
```

## Branch-Strategie

```
main    → stabile Releases (getaggt)
dev     → aktive Entwicklung
feature/* → neue Features
fix/*   → Bugfixes
```
