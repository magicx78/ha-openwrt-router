# Prüfergebnis: Teil 0 und Teil A der Prüfliste 1.59.10

<!-- Ablage: docs/plans/2026-12-21-pruefergebnis-teil-a.md · Prüfliste:
     docs/plans/2026-12-21-pruefliste-1.59.10-abnahme.md. Keine Zugangsdaten, keine
     Client-MACs oder Client-IPs. Router heißen nach SSH-Profil bzw. HA-Titel. -->

## Kopf

- **Datum:** 2026-12-21, gegen 13:30 Ortszeit.
- **Wer:** Unter-Sitzung (nur lesend), Freigabe des Inhabers „Teil A lesend + Build bauen“,
  gültig nur für lesende Zugriffe.
- **Werkzeuge:** Konnektor „ha-produktiv“ (nur lesende Aufrufe: `ha_get_integration`,
  `ha_get_hacs_info`, `ha_get_logs`, `ha_eval_template`, `ha_get_state`, `ha_get_entity`,
  `ha_search`, `ha_get_system_health`, `ha_read_file`), „openwrt-diagnose“
  (`router_liste`, `wlan_clients ap5`). Kein SSH, kein Browser, kein POST, nichts geändert.
- **Stand der Instanz:** HA Core 2026.12.2 (HAOS 18.4); letzter HA-Start
  2026-12-20 14:05 Ortszeit (`sensor.uptime`); Integration seit 2026-12-08 22:24 auf der
  Platte (Dateidatum `topology_panel.py`).
- **Zählung (Endstand, 2026-12-21 nach Browser-Durchlauf und Gegenprüfung):** 25 Schritte ·
  **19 bestanden** (davon 0.1 durch Aussage des Inhabers) · **2 teilweise belegt** (A16, A17) ·
  **0 nicht bestanden** · **1 offen beim Inhaber** (A13: A13b am echten Handy; A13a Messung
  stimmt, Zusage war veraltet) · **2 übersprungen** (0.3, 0.5) · **1 gestrichen** (A15).
- **Erste Zählung** (nur lesend, vor dem Browser-Durchlauf): 11 bestanden, 0 nicht bestanden,
  3 übersprungen, 1 gestrichen, 10 nicht prüfbar.
- **Browser-Durchlauf und Gegenprüfung:** Ergebnis des Ausführers in `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, unabhängige
  Gegenprüfung (Belege, Code, ha-produktiv lesend) in `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md`. Die Zeilen der zehn vormals nicht
  prüfbaren Schritte und von A19 unten sind auf diesen Stand gebracht.

## Ergebnis je Schritt

| Nr | Ergebnis | Beobachteter Wert (Beleg) | Womit geprüft |
|---|---|---|---|
| 0.1 | bestanden (Aussage des Inhabers) | Die Drucker-Entitäten (`sensor.vyper_printer_state` u. a.) sind seit dem HA-Start `unavailable`; das gilt als „unbekannt“. Der Inhaber hat am 2026-12-21 „Kein Druck“ bestätigt (Prüfliste, Zeile 0.1). Das gilt nur für diesen Tag. | `ha_search "print"`, `ha_get_state`; Aussage des Inhabers |
| 0.2 | bestanden | Backup von heute vorhanden: `sensor.backup_letztes_erfolgreiches_automatisches_backup` = 2026-12-21 05:00 Ortszeit, Größe ≈ 1831 MB, Manager `idle`. Ein neues Backup war daher nicht nötig, es wurde auch keins angelegt. Die Backup-Liste selbst wurde nicht geöffnet. | `ha_search` (Backup-Sensoren) |
| 0.3 | übersprungen (Inhaber) | Die Druckerkonfiguration sichert der Inhaber selbst. | – |
| 0.4 | bestanden | HACS: `installed_version` v1.59.10, `available_version` v1.59.10, `pending_upgrade` false, Status `installed`. Geladenes Manifest: `version` 1.59.10. Alle 8 Einträge `openwrt_router` sind `loaded` (7 Router und der Switch). | `ha_get_hacs_info search`, `ha_get_integration` |
| 0.5 | übersprungen (verändernd, nicht nötig) | Wegen 0.4 kein Update nötig. | – |
| 0.6 | bestanden (Browser, gegengeprüft) | Der Browser lädt `…/topology-bundle.js?v=20261208-heal-refusal-notice-2`, Antwort 200, 0 Konsolenfehler aus dem Bundle. Auf der Platte der Instanz steht dieselbe `_PANEL_VERSION` wie im Repo (`topology_panel.py:73`). | Browser-Durchlauf; Gegenprüfung `ha_read_file`; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A1 | bestanden | Systemprotokoll `openwrt_router` seit dem Start: 0 Fehler, 4 Warnungen: CPU-Last Gateway 116 % → Takt 120 s (21.12. 04:54); Switch-Ports 22/23 melden andere Namen (3×, ab 20.12. 20:52); Audit-Quote `security_center` im Sicherheitsring überschritten (20.12. 17:18); Kanalplan mit 12 Konflikten (20.12. 14:08). Kein Fehler der Speicher-Migration: Self-Healing-Speicher `load_failed` 0, `bad_records` 0; NI `store_load_failed` false. Kein Fehler der Mesh-Abfrage. | `ha_get_logs source=system integration=openwrt_router`; Diagnose Gateway `data.self_healing`, `data.intelligence` |
| A2 | bestanden | 715 Entitäten. 8 entity_ids mit `_2`: 6 Device-Tracker, `switch.beispiel_ap5_5_ghz_2` und `switch.beispiel_ap6_2_4_ghz_2`. Jede hat eine eigene unique_id, und alle stammen von vor dem Update (jüngste 2026-12-02 13:45). Doppelte Anzeigenamen gibt es nur bei Client-Hostnamen (Geräte gleichen Typs, verschiedene MACs) und bei `switch.beispiel_ap5_5_ghz` / `_5_ghz_2`: zwei 5-GHz-Funkmodule, gleiche SSID, unique_ids `…_lan_5g` und `…_lan_5g_hi`, beide seit 2026-11-04. Durch 1.59.10 ist nichts Doppeltes neu hinzugekommen. | `ha_eval_template` (`integration_entities`), `ha_get_entity` (`created_at`, `unique_id`) |
| A3 | bestanden | 0 von 715 `unavailable`. 75 `unknown`, alle seit dem Start: 59 Knöpfe (nie gedrückt, normal), 7× `…_update_status`, 7× `…_gateway_erreichbar`, 2× `…_konfigurationsabweichung` (ap3, aP7), 1× `sensor.dns_antwortzeit`. Alle 8 Einträge `loaded`. | `ha_eval_template`, `ha_get_integration` |
| A4 | bestanden | 56 WLAN-Schalter (ohne Dienst- und Wartungsschalter). Die jüngsten sind am 2026-12-02 13:45 entstanden (Mesh-Schalter ap4 und ap6, `…_laden_2g` an ap6). Nach dem Update (2026-12-08) ist keiner dazugekommen. Einschränkung: Es gibt keine eingefrorene Liste von vor dem Update. Verglichen wurde über `created_at` in der Registry. | `ha_get_entity` für alle 56 |
| A5 | bestanden | ap4 `switch.office_beispiel_ap4_2_4_ghz` und ap6 `switch.beispiel_ap6_2_4_ghz_2`: Name „Mesh laden-bh (2.4 GHz)“, `entity_category` `config`, Attribute `mode: mesh`, `mesh_id: laden-bh`, Symbol `mdi:access-point-network`. Das passt zu CHANGELOG 1.58.2. Die entity_ids bleiben wie vorgesehen alt. | `ha_get_entity`, `ha_get_state` |
| A6 | bestanden (Browser, gegengeprüft) | Tab Self-Healing: Hinweis „noch nicht freigeschaltet … keine Knöpfe, die etwas ändern“, `data-latch` `shut`, 0 Bedienelemente, 7 Karten „Eingestellt/Gilt jetzt: Beobachten“. Route Übersicht: `observe_only`, `write_path_released` false. Datenteil wie zuvor: alle `…_self_healing_modus` = `observe`, `router_calls` 0. | Browser-Durchlauf; Gegenprüfung `ha_eval_template`, Diagnose Gateway `data.self_healing`; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A7 | bestanden | Je Router (7×): `…_self_healing_modus`, `…_aktive_incidents`, `…_kritischer_incident`, `…_wartungsmodus`. Dazu 7 für die ganze Flotte (Modus, Auto-Heal aktiv, aktive / offene Reparaturen, erfolgreich/fehlgeschlagen 30 Tage, letztes Ergebnis). Keine davon `unavailable`. Die Liste nennt „+13 bei sechs Routern“. Hier sind es 7 Router, daher mehr. | `ha_eval_template` |
| A8 | bestanden (Browser, gegengeprüft) | Route `facts`: `loaded` true, 7 Router, 1 Gateway, 0 ohne Platz, 0 ohne ID. ap5 hängt an ap2 (`observed`), ap6 an ap4 (`observed`, `link` `mesh`); ap3 und aP7 an ap2. Gateway ohne `parent`, alle anderen `child`. | Browser-Durchlauf (S5); Gegenprüfung an der gespeicherten Antwort; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A9 | bestanden (Browser, gegengeprüft) | Eintrag ap3: `to_confirm` ap4 und ap6, **ohne ap5**; `uplink_ignored` `wifi_weak_clients` an ap2 (Info-Vorfall oberhalb, erlaubt). `uplink_incidents` 1 ist der aktive Sturm am Gateway (sperrende Art); dass `incident_on_uplink` in `blocking` fehlt, ist erklärbar (je Prüfung nur der erste Grund). | Browser-Durchlauf (S5); Gegenprüfung am Code `heal_preflight.py`; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A10 | bestanden | Diagnose des Gateways (gleicher Inhalt wie der Download), `intelligence.topology`: 7 Router, alle `in_topology`. `routers_without_place` 0. Vier Router in Tiefe 2 haben einen Eltern-AP (`edge observed`), einer davon mit `link mesh`. | `ha_get_integration include_diagnostics` |
| A11 | bestanden (Browser, gegengeprüft) | Switch-Kante Gateway → Switch „abgeleitet“, gestrichelt, „hinter LAN3“. Verkabelung: 6 Kabel und 1 WLAN, je Router genau ein Uplink, kein Paar A↔B, keine doppelte Zeile, ap5 ohne erfundenen WAN-Port. Leere Buchsen dunkel, Uptime auf allen AP-Karten, kein Signalwert bei verkabelten APs. | Browser-Durchlauf (S6, S7, Bilder); `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A12 | bestanden (Browser, gegengeprüft) | Gateway genau WAN, LAN1–LAN3; APs nur echte Buchsen (ap6 als Repeater nur `eth0`); `act` an allen aktiven Buchsen. Kabelklicks zu ap2, ap3 und ap5 heben die Buchsen hervor, die zur Verkabelung passen (ap5 an `lan2`, ap3 an `lan3` von ap2). Switch-Karte da. Nicht beobachtet: Blinken bei wechselndem Verkehr. | Browser-Durchlauf (S6 nach > 3 min); `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A13 | A13a: Messung stimmt, Zusage war veraltet · A13b: offen, beim Inhaber | A13a (375 px, Desktop-Browser mit Handy-Kennung): kein seitliches Scrollen der Seite, Statusleiste bricht um, Verkabelungstabelle scrollt in der Karte, Self-Healing-Hinweis lesbar. Die untere Leiste zeigt 8 von 10 Einträgen und scrollt seitwärts. Das ist seit 1.59.2 gewollt (44 px je Eintrag, `topology.css:1139-1143`); die Zusage „zehn Einträge ab 360 px“ aus 1.58.2 ist veraltet. Abhilfe in PR #158 (aktiver Eintrag rollt ins Bild, Rand-Schatten), Version 1.59.11, noch nicht gemergt. A13b (echtes Handy, Companion-App, Router-Karte ziehen): offen, beim Inhaber. | Browser-Durchlauf (Handy-Ansicht); Gegenprüfung am CSS; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A14 | bestanden | ap5 `connected_clients`: Beispiel-IoT 2,4 GHz = 5, LAN 2,4 GHz = 0, weitere SSIDs (Gast u. a.) = 0, Beispiel-IoT-5G = 0. Bei beiden LAN-5-GHz-Schaltern (gleiche SSID, gleiches Band) steht `null`, also „Zuordnung nicht belegbar“, wie seit 1.58.2 vorgesehen. Gegenprobe am Router: 6 Clients, 5 auf Beispiel-IoT 2,4 GHz, 1 auf der LAN-SSID im 5-GHz-Band. `sensor.beispiel_ap5_verbundene_clients` = 6. Das Attribut ist eine Zahl, keine Liste. | `ha_get_state`; `openwrt-diagnose wlan_clients ap5` |
| A15 | gestrichen (Entscheidung Koordinator) | A15 wird gestrichen (Knopf im Repo nicht bestimmbar; der Audit-Weg wird in Teil B belegt). Nicht ausgeführt. | – |
| A16 | teilweise belegt | A16a: 20 gespeicherte Snapshots; ältester gegen „Jetzt“ +1/−1, jüngster gegen „Jetzt“ 0/0, also kein Massen-„weg“ mehr. Nicht prüfbar war die Zeile „WLAN-Clients am Gateway a → b“ (beide Male 11 → 11). A16b: 10 Zeilen mit „· schläft“, Lücken heißen „nicht beobachtet“, nirgends „gap“. | Browser-Durchlauf; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A17 | teilweise belegt | 4 aktive Vorfälle: Reconnect-Sturm an Gateway und ap3 (Warnung), schwache Clients an ap2, Client ohne IP an ap4 und ap6 (Info). Score Gateway 96, `binding` 0 Treffer. Die Arten seit dem Update passen zu den Hinweisen „Nach dem Update“. Einschränkung: gelesen wurden 200 von 369 Vorfällen, „57 seit dem Update“ ist eine Untergrenze. | Browser-Durchlauf (S8, Tab Diagnose); `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |
| A18 | bestanden | Fast 24 h nach dem Start ist im Bereich „Entdeckt“ nur ein Flow offen, der einer fremden Integration (dhcp). Für `openwrt_router` gibt es keinen Flow. Einschränkung: Am Gateway steht `discovery_suggest` auf false, eine Karte wäre dort also gar nicht zu erwarten. | `ha_get_system_health include=config_flows`; Optionen Gateway |
| A19 | bestanden (Browser, gegengeprüft) | Genau ein `POST …/selfhealing/v1/settings` mit `mode: observe` an ap3 (nicht am Gateway), gesendet über die Sitzung der HA-Oberfläche → 403 `write_path_not_released`. Gegenprobe ha-produktiv: alle 7 Router weiter `observe`, weiter 51 Datensätze, kein Audit-Eintrag nach 09:56 UTC, kein Log-Eintrag der Integration um 13:08 UTC. `ip_bans.yaml` war nicht lesbar. | Browser-Durchlauf; Gegenprüfung Diagnose, Audit, Log; `docs/plans/2026-12-21-browser-schritte-ergebnis.md`, `docs/plans/2026-12-21-browser-schritte-gegenpruefung.md` |

## Auffälligkeiten (nicht Teil der Erwartungen, mit Beleg)

1. **7 statt 6 Router.** In HA stehen 7 Router-Einträge, darunter „Beispiel-aP7“
   (`ha_get_integration`). Die Prüfliste und „openwrt-diagnose“ (`router_liste`: gateway,
   ap2 … ap6) kennen nur sechs. aP7 hat kein Diagnose-Profil.
2. **LLM-Konnektor ist am Gateway eingeschaltet:** Option `llm_connector_enabled: true`.
   Teil C1 der Prüfliste geht davon aus, dass er noch aus ist.
3. **Unbekannte Netzdiagnose-Sensoren:** 7× `…_gateway_erreichbar` und
   `sensor.dns_antwortzeit` stehen seit dem Start (über 23 h) auf `unknown`. Gemessen wird
   aber: `sensor.home_assistant_internet_latenz` = 31.9, Verlust 24 h = 0.0, periodische
   Runden an. Das ist wichtig für B0.5 und die Vorabprüfung in Teil B. Die Ursache ist
   nicht untersucht.
4. **Router-Konfigurationsbackups scheinbar alt:** Eingestellt ist täglich 03:30. Die
   letzten Backups stammen aber vom 03.12. bis 09.12. (Gateway 09.12., ap6 03.12.), Status
   jeweils `ok`, und der Status-Sensor hat sich heute um 04:01 geändert. Wahrscheinlich
   wird bei unveränderter Konfiguration kein neues Backup gespeichert. Das ist eine
   **Annahme**, nicht geprüft.
5. **CPU-Last am Gateway** 116 % (Last 2,31 bei 2 Kernen) am 21.12. um 04:54, der Takt
   ging auf 120 s.
6. **Switch:** Die Ports 22 und 23 melden andere Schnittstellennamen als vorher (3×).
7. **Self-Healing-Speicher:** 47 `cancelled`, 2 `escalated`, 2 `resolved`; die Sicherheitsuhr
   meldet `jumps_ahead` 17. Offen sind 0, Fehler 0.
8. **Reparaturhinweis** `channel_plan_conflict` (12 Konflikte) steht seit dem 02.12.

## Braucht Freigabe des Inhabers (Stand der ersten Prüfung)

- **A19:** erledigt im Browser-Durchlauf am 2026-12-21 (403, siehe Zeile A19). Ursprünglicher
  Vorschlag: als Admin in der Browser-Konsole (Sitzung des Inhabers)
  `fetch('/api/openwrt_router/enterprise/selfhealing/v1/settings', {method:'POST',
  headers:{'Content-Type':'application/json', Authorization:'Bearer '+<Sitzungstoken>},
  body: JSON.stringify({router_id:'<ap>', mode:'observe'})})`. Erwartet wird 403
  `write_path_not_released`.
- **0.2 / 0.5:** nicht nötig (Backup von heute vorhanden, Version stimmt).

## Macht der Inhaber selbst

- 0.1: bestätigen, dass kein Druck läuft (Drucker in HA `unavailable`).
- 0.3: Druckerkonfiguration sichern.
- ~~0.6, A6 (Panel-Teil), A8, A9, A11, A12, A13, A16, A17 (Panel-Teil): im Browser bzw. am
  Handy als Admin.~~ Erledigt im Browser-Durchlauf (siehe Tabelle); offen bleibt nur A13b am
  echten Handy.

## Nicht geprüft

- Stand nach dem Browser-Durchlauf weiter unbewiesen (Einzelheiten in der Gegenprüfung,
  Abschnitt 6): A13b am echten Handy; ob man dort erkennt, dass die untere Leiste weiterscrollt;
  A16a Zeile „a → b“ und ein Client, der vom Gateway an einen AP wechselt; A17 vollständige Zahl
  seit dem Update; A11 Switch-Kante „gemessen“; A12 Blinken der LED; Inhalt von `ip_bans.yaml`;
  die Knopfzählung „52 Details anzeigen“ bei 51 Datensätzen (nach Code und Route 51).
- Die Backup-Liste selbst (`ha_manage_backup` ist gesperrt). Gelesen wurden nur die
  Backup-Sensoren.
- Registry-Stand vor dem Update: Es gibt keinen eingefrorenen Stand, verglichen wurde über
  `created_at`.
- Diagnose der übrigen Router-Einträge: Gelesen wurde nur die Diagnose des Gateways.
- aP7 am Router selbst (kein Diagnose-Profil).

## Nachtrag: Netzdiagnose-Sensoren (2026-12-21)

Frage des Koordinators: Warum stehen „Gateway erreichbar“ (7 Router) und „DNS-Antwortzeit“
seit über 23 h auf `unknown`, während die Internet-Latenz gemessen wird? Stört das die
Vorabprüfung der Selbstheilung in Teil B? Alles nur lesend (ha-produktiv, Code im Worktree).
Es wurde kein Knopf gedrückt und keine Diagnose gestartet.

**Ergebnis:** Beide Werte sind kein Fehler von 1.59.10. Sie waren nie gesetzt, auch vor dem
Update nicht. Teil B stören sie nicht.

| Sensor | Ursache (belegt) | Beleg |
|---|---|---|
| `…_gateway_erreichbar` (7×) | Bauart. Der Sensor zeigt `on`/`off` nur nach einer DIREKTEN Messung der Gateway-Stufe. Diese Messung müsste vom Router aus laufen (Ping), und für Router-Proben gibt es keinen Ausführer. Die passiven Poll-Daten kennen nur den nächsten Hop, nicht, ob er antwortet. Darum bleibt der Wert immer `None`. | Code `diag_runtime._gateway()`: ohne `measured and basis == DIRECT` → `state None, reason not_measured, router_probes no_executor`; Docstring `diag_entities.py`. Instanz: alle 7 mit `reason: not_measured`, `next_hop_known: true`; Diagnose `router_probes`: `state not_available`, `reason no_executor` (Arten ping/nslookup/traceroute); je Router `unmeasured: ipv4:gateway, ipv4:internet, ipv4:dns`. |
| `sensor.dns_antwortzeit` | Konfiguration. Der Wert ist das Mittel der beantworteten DNS-Proben der HA-Runde (`_ha_rtt(_DNS_KINDS)`, `_DNS_KINDS` = nur Art `dns`). Eingetragen ist aber nur ein Ziel, `internet-tcp-1111` (Art `tcp`, extern, bestätigt). Eine DNS-Probe findet daher nie statt, und der Wert bleibt leer. | Diagnose `data.network_diagnostics`: `targets` = 1 Eintrag (tcp); `load.ha`: `probes_per_round` 1, `resolver_queries_per_round` 0; `counters`: `rounds` 281, `probes` 281, `errors` 0, `resolutions_failed` 0, `targets_refused` 0. `measured_at` gleich wie bei der Internet-Latenz (14,6 ms), die Runde läuft also. |

**Seit wann:** Im Recorder (ab 2026-12-11, `purge_keep_days` 10) gibt es nur `unknown` und
kurz `unavailable` bei Neustarts, nie `on`/`off` und nie eine Zahl. In der Langzeitstatistik hat
die DNS-Antwortzeit 0 Einträge, die Internet-Latenz dagegen Tageswerte ab 2026-12-05. DNS
lieferte also auch vor dem Update am 08.12. nie einen Wert.

**Wirkung auf Teil B (Vorabprüfung):** Keine Blockade zu erwarten.
- Die Selbstheilung liest die Kette über `NetDiagnostics.heal_chain`: `router`/`gateway`/`wan`
  aus dem passiven Befund des Routers, `internet` (dazu `gateway`/`wan` der HA-Kette) aus der
  HA-Runde, höchstens 900 s alt (`HEAL_HA_MAX_AGE_SECONDS`). Eine DNS-Stufe der Netzdiagnose
  wird dabei nicht genutzt. Nicht gemessene Stufen fügen nichts hinzu (`_merge_stages`), sie
  zählen also weder als gesund noch als gestört.
- Das TCP-Ziel ohne eigene `stage` zählt als Stufe `internet` (`_target_stage`). Bei 300 s
  Takt ist sie immer frischer als 900 s.
- Playbook A (`heal_playbooks.dns_cause_outside`) braucht für „Ursache auf dem Router“ ein
  gesundes Außen: `dns.upstream_ok` oder Stufe `internet` gesund, keine Stufe
  gateway/wan/internet `failed`/`degraded`. Eine fehlende Gateway-Stufe ist dafür kein
  Hindernis.
- `netdiag_not_measured` (1.59.10, `heal_engine._netdiag_refusal`) kommt nur, wenn die Kette
  keine Stufe `internet` hat. Das passiert in den ersten etwa 5 Minuten nach einem Neustart von
  HA (erste Runde nach `interval`, docs/self-healing.md 18.14) oder nach einem Ausfall der
  Runde. In Teil B also mindestens 5 Minuten nach einem HA-Neustart warten, bevor die
  Vorabprüfung gestartet wird.

**Nicht geprüft:** ob `dns.upstream_ok` (DNS-Fakten aus dem Router-Poll) gesetzt ist; ob eine
einzelne Runde wegen der Laufgrenze (10 Läufe in 600 s) ausfällt; ob `heal_chain` an der
Instanz gerade `internet: healthy` liefert (die Kette steht nicht in der Diagnose). Die
Ableitung stützt sich auf Code und Diagnose-Zähler.

**Abhilfe (Vorschlag, nicht ausgeführt, braucht Freigabe):** Für die DNS-Antwortzeit in den
Netzdiagnose-Einstellungen ein Ziel der Art `dns` und `dns_query_name` eintragen. Für „Gateway
erreichbar“ gibt es ohne Router-Ausführer keine Abhilfe. Den Sensor deaktivieren oder in der
Doku als „nur mit Router-Proben“ kennzeichnen.
