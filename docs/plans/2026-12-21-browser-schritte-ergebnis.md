# Ergebnis „Ausführer“: Browser-Schritte aus Teil 0 und A (1.59.10)

<!-- Ablage: docs/plans/2026-12-21-browser-schritte-ergebnis.md · ausgefüllt vom „Ausführer“ nach
     docs/plans/2026-12-21-browser-schritte-auftrag.md (Auftrag unverändert). Eingebauter Browser der
     Claude-Desktop-App, Tab „seed“, und lesend der Konnektor ha-produktiv. Keine Adressen, Tokens,
     MACs oder Client-Namen in dieser Datei. Zeiten in UTC (Ortszeit = UTC + 1 h). -->

## Zählung

**11 bestanden · 1 nicht bestanden (A13a) · 0 nicht beobachtbar · 0 nicht prüfbar · 0 abgebrochen**,
A13b entfällt (Inhaber).

Belege: `…/scratchpad/browser-schritte/` (Scratchpad der Sitzung) (Screenshots als `.jpg`/`.png`,
weil das Werkzeug JPG liefert; Adressen und die Client-MACs der Statusleiste sind geschwärzt).

## 6. Ergebnistabelle

| Nr | Ergebnis | Beobachteter Wert (kurz, ohne Adressen und Client-Daten) | Beleg (Datei im Scratchpad, Statuscode) | Uhrzeit (UTC) | Bemerkung |
|---|---|---|---|---|---|
| V0 | bestanden | ha-produktiv: Core 2026.12.2, 8 Einträge `openwrt_router` (7 Router + TL-SG3424), alle `loaded`, Manifest 1.59.10. Browser S1: Version 2026.12.2, `is_admin` true, Panel vorhanden, 8 Einträge, gleiche Titel | `v0-identitaet.txt` | 12:53:20 | Adresse aus Quelle 1 (`tabs_context`). Tab stand beim ersten Zugriff mitten im Laden einer Seite, danach auf `/openwrt-topology` (nicht von mir ausgelöst) |
| 0.6 | bestanden | `module_url` und geladene Datei `…/topology-bundle.js?v=20261208-heal-refusal-notice-2`; Netzwerk 4 × GET → 200 mit genau diesem `v`; 0 Konsolenfehler aus `topology-bundle.js` | `06-bundle.txt`, `06-panel-geladen.jpg`, 200 | 12:53:46 | Konsolenfehler nur aus fremden Karten (custom-sidebar 404, sip_core, bubble-card) |
| A6 | bestanden | Hinweis „Reparaturen sind in dieser Version noch nicht freigeschaltet; Self-Healing beobachtet nur.“ inkl. „… keine Knöpfe, die etwas ändern.“; `data-latch` `shut`; `controls` 0; 7 Karten je „Eingestellt: Beobachten“, „Gilt jetzt: Beobachten“; S3: `observe_only`, `write_path`/`write_path_released` false, `viewer` {admin true, session true}, alle 7 `observe`/`observe` | `a6-tab.txt`, `a6-selfhealing.jpg`, GET 200 | 12:54:38 | Knöpfe im Tab nur „Aktualisieren“, Filter „Alle/Offen/Abgeschlossen“, 52 × „Details anzeigen“ |
| A8 | bestanden | `topology` loaded true, routers 7, without_place 0, gateways 1, without_id 0. Gateway `gateway` ohne parent, alle anderen `child`. ap5 → aPclient1 `observed`; ap6 → aP4 `observed`, `link` `mesh`; Tiefe 2: aP3, aP5, aP7 (an aPclient1), aP6 (an aP4) | `a8-a9-facts.json`, GET 200 | 12:54:58 | aPclient1 und aP4 hängen mit `edge` `inferred` am Gateway (über den Switch) |
| A9 | bestanden | aP3: `to_confirm` [aP4, aP6] (kein aP5), `dependants_sure` false, `uplink_incidents` 1, `uplink_ignored` [`wifi_weak_clients` @ aPclient1], `blocking` 4 Einträge, keiner `incident_on_uplink` | `a8-a9-facts.json` (Eintrag aP3) | 12:54:58 | `uplink_incidents` 1 passt zum aktiven `wifi_reconnect_storm` an Gateway/aP3 (A17) |
| A11 | bestanden | Kante Gateway → Switch gestrichelt (`edge-switch--inferred`), Hinweis „Switch · abgeleitet“, GW-Port „hinter LAN3“, Switch-Port 2, Herkunft „vermutet, nicht gemessen“. Verkabelung 7 Zeilen, jeder Router genau ein Uplink, kein Paar A→B/B→A, ap5 ohne WAN (Ziel LAN1), ap3/ap5 an aPclient1, ap6 per WLAN an aP4. Leere Buchsen `down`. Uptime aller AP-Karten gesetzt (14 d … 46 d). Geräte: 5 APs per Kabel, davon mit Signalwert: 0 | `a11-verkabelung.txt`, `a11-karten.json`, `a11-topologie.jpg`, `a11-switchkante.png`, `a11-verkabelung.jpg` | 12:55–12:57 | „Ansicht anpassen“ ohne sichtbaren Zoomwechsel. Switch-Kopfzeile sagt „Switch-Port 2 (gemessen)“, Kante selbst „abgeleitet“ |
| A12 | bestanden | Nach > 3 min: Gateway genau WAN, LAN1–3, alle `up` + `act`. APs nur echte Buchsen (keine `phy…`, `wg0`, `br-…`, `lo`); aP5 lan1/lan2, aP6 nur `eth0` (Nicht-DSA, bekannte Grenze), aP7 lan1–4. Kabelklicks: ap2 → Gateway `lan1` + aPclient1 `wan`; ap3 → aPclient1 `lan3` + aP3 `wan`; ap5 → aPclient1 `lan2` + aP5 `lan1`; alle gleich der Verkabelung und dem Inventar. Switch-Karte da (57 Port-Elemente, „7/24 Link“, Port-Belegung) | `a12-karten-1.json`, `a12-kabel-ap2.json`, `a12-kabel-ap3.json`, `a12-kabel-ap5.json`, `a12-gateway.png`, `a12-kabel-ap5.jpg`, `a12-kabel-ap5-kabelverlauf.jpg` | 13:00:40–13:02:03 | Kante zu ap5 trägt „LLDP … Nur von einer Seite gesehen (one-way) ◃ einseitig“. Keine Karte bewegt |
| A16a | bestanden | „Gespeicherte Snapshots (20/20)“. Ältester (09:47) → Jetzt: 11 → 11, „Änderungen (2)“, + 1 / − 1. Jüngster (12:57) → Jetzt: 11 → 11, „Änderungen (0)“. WAN ✓ überall | `a16a-vergleich.txt` (kein Screenshot, Namen sichtbar) | 13:03–13:03:38 | **Abweichung vom Auftrag:** Standard-VORHER ist der *älteste* Snapshot (`CompareView.tsx` `useState(0)`, Index 0 = ältester), nicht der jüngste. Reihenfolge der Vergleiche deshalb getauscht. Eine eigene Zeile „WLAN-Clients am Gateway a → b“ erschien nicht (gleiche Zahlen) |
| A16b | bestanden | 97 Zeilen, 10 mit „· schläft“. Detail einer Zeile: „Beobachtet · nicht beobachtet“ = „23 h 4 min · 0 s“; Legende „online · offline · nicht beobachtet · unbekannt · ▲ Abbruch“; sichtbar nirgends „gap“ | `a16b-stabilitaet.txt` | 13:04:08–13:04:27 | Häkchen nur gelesen (aus/an), nicht angefasst; „gap“ nur im CSS (`gap:2px`) |
| A17 | bestanden | Übersicht: Flotte 98, Abdeckung 100 %, offen 0 kritisch / 1 Warnung / 3 Info, Ereignisse 24 h System 2 / WLAN 514, Gateway-Score 96. Aktiv: `wifi_reconnect_storm` (Gateway + aP3, 123 ×, seit 21.12. 05:39), `wifi_weak_clients` (aPclient1, seit 20.12.), 2 × `wifi_no_ip` (aP4, aP6, seit 02.12., vor dem Update). S8: 200 von 369, seit Update 57 (davon 27 Reconnect-Sturm, 9 Roam-Flattern, 8 Weak-Clients, 6 No-IP …). `binding`: 0 | `a17-incidents.json`, `a17-panel.txt`, `a17-uebersicht.jpg`, GET 200 | 13:04–13:06 | 123 × passt zu Teil A („123 `wifi.reconnect`“). Timeline „30 Tage“ zeigt auf Seite 1 nur die letzten ~4 h; „Ältere laden“ nicht durchgeblättert |
| A13a | **nicht bestanden** | 375 × 812, Android-Kennung, 5 Touch-Punkte. Topologie, Verkabelung, Geräte, Self-Healing: je `sw` 375 = `w` 375, aber `nav` 10 / `navOut` **2** („Enterprise“ teilweise, „Einst.“ ganz außerhalb; Leiste 440 px breit, je Eintrag 44 px, scrollt seitlich). Statusleiste bricht in 3 Zeilen um; Verkabelungstabelle scrollt in der Karte (810 / 333 px); Gateway 2 Port-Kacheln je Zeile; Self-Healing-Hinweis lesbar, `shut`, `controls` 0 | `a13a-masse.txt`, `a13a-topologie.jpg`, `a13a-verkabelung.jpg`, `a13a-geraete.jpg`, `a13a-selfhealing.jpg` | 13:06:42–13:07:44 | CHANGELOG: „fasst zehn (auch elf) Einträge ab 360 px“ – bei 375 px nicht erfüllt. Auch die Enterprise-Reiter (725 px) scrollen; „Self-Healing“ lag außerhalb. Fenster danach auf `desktop` zurückgesetzt |
| A19 | bestanden | Vorher S3: `write_path_released` false, `viewer.session` true, aP3 (`rtr_717fefd6`) `observe`/`observe`, `fetchWithAuth` vorhanden. Genau 1 POST → **403**, `{"code": "write_path_not_released", "details": {}, "message": "Self-Healing actions are not released in this version"}`. S3 danach unverändert (counts 51/0, gleiches `last_activity`) | `a19-post.txt`, 403 | gesendet 13:08:24.342 | Netzwerk: 1 × POST → 403; die 2 × GET → 200 auf `settings` stammen vom Panel selbst |
| A13b | entfällt (Inhaber) | – | – | – | siehe A13b |

## 7. Textauszüge je Schritt

- **V0:** Titel (sortiert): TL-SG3424, sECUREaP-aP3, -aP4, -aP5, -aP6, -aP7, -aPclient1, -gATEWAy.
- **0.6:** `/openwrt_router_topology/dist/topology-bundle.js?v=20261208-heal-refusal-notice-2` → 200 OK.
- **A6:** siehe Tabelle; Router-IDs (12 Zeichen): Gateway `rtr_b5a02df2`, aPclient1 `rtr_e0a058aa`,
  aP4 `rtr_67187849`, aP3 `rtr_717fefd6`, aP6 `rtr_25bec93a`, aP5 `rtr_adcd2a31`, aP7 `rtr_57caa76e`.
- **A9, Eintrag aP3 (Auszug S5):** `role` child, `parent` sECUREaP-aPclient1, `edge` observed, `depth` 2,
  `dependants` 0, `to_confirm` [sECUREaP-aP4, sECUREaP-aP6], `uplink_incidents` 1,
  `uplink_ignored` [wifi_weak_clients @ sECUREaP-aPclient1], `blocking`
  [permissions_present:root_rights_not_verified, no_critical_state:open_security_finding,
  config_captured:config_drift_not_tracked, approval_valid:no_approval], `error` null.
- **A11, Verkabelung (S7):** GW LAN3 → TL-SG3424 Port 2 (abgeleitet); GW LAN1 → aPclient1 WAN; aPclient1
  LAN1 → aP7 LAN1; GW LAN2 → aP4 WAN; aPclient1 LAN2 → aP5 LAN1; aPclient1 LAN3 → aP3 WAN (alle Kabel
  1G ✓); aP4 → aP6 STA, WLAN, −65 dBm.
- **A19, Antwort wörtlich:** Status 403, Code `write_path_not_released`, `details` {}, Meldung
  „Self-Healing actions are not released in this version“.

## Abweichungen und Auffälligkeiten

1. **A13a (nicht bestanden):** untere Tab-Leiste bei 375 px 440 px breit, 2 von 10 Einträgen außerhalb
   (`a13a-masse.txt`; CSS `topology.css:1143` `min-width: 44px`). Widerspricht CHANGELOG „fasst zehn
   (auch elf) Einträge ab 360 px“. Die Leiste scrollt seitlich, die Einträge sind also nur durch Wischen
   erreichbar. Gleiches Muster bei den Enterprise-Reitern.
2. **A16a:** Annahme im Auftrag falsch – Standard-VORHER ist der älteste Snapshot, nicht der jüngste
   (Code `CompareView.tsx`). Kein Produktfehler, nur die Reihenfolge der Ablesungen getauscht.
3. **A11:** „Ansicht anpassen“ änderte den Ausschnitt sichtbar nicht. Switch-Karte: „Switch-Port 2
   (gemessen)“, die Kante selbst „abgeleitet / vermutet, nicht gemessen“ – laut Auftrag erlaubt.
4. **A12:** Kante aPclient1 → aP5 ist als „LLDP, nur von einer Seite gesehen (one-way)“ markiert.
5. **A6:** „Datensätze gespeichert 51“, im Tab stehen 52 Knöpfe „Details anzeigen“ (nur notiert).
6. **Abbrüche:** keine. Keine Anmeldeseite, kein 401, keine Freigabe-Abfrage einer fremden Seite.
7. **Fremdtext mit Aufforderung:** keiner gefunden (nur Konsolen-Hinweis der fremden Karte
   custom-sidebar, eine Konfigurationsdatei anzulegen – nicht befolgt, nicht relevant).

## Bedienungen außerhalb der Positivliste (Abschnitt 2, Punkt 2)

- 12:54 ein Fehlklick (Koordinaten falsch umgerechnet) auf leere Zeichenfläche links neben der
  Gateway-Karte statt auf „Enterprise“; keine sichtbare Wirkung.
- A12: einmal Mausrad über der Topologie (zoomte die Ansicht auf 0,88, statt zu rollen); danach
  Rollen nur über Klicks in die Rollbalken-Spur des Bereichs `topo-scroll`. Nur Ansicht.
- A11: Mauszeiger über das Switch-Kabel gehalten, um den Hinweis zu lesen.
- A17: Zeitraum der Timeline ist eine Auswahlliste, kein Knopf: angeklickt, Taste „3“ und Enter
  („30 Tage“). Nur Filter.
- A13a: „Enterprise“ und der Reiter „Self-Healing“ lagen außerhalb des Fensters und wurden über ihren
  sichtbaren Rand angeklickt.
- A19: Die volle `router_id` wurde im selben Schnipsel frisch aus der Overview gelesen (nicht
  ausgegeben), mit erneuter Prüfung der Vorbedingungen und einer Sperre gegen ein zweites Senden.

## Nicht geprüft

- A13b (Inhaber): echtes Handy, Companion-App, Ziehen.
- A17: Timeline über 30 Tage nur Seite 1 (100 Ereignisse, ~4 h); ältere Seiten nicht geladen. S8
  liefert 200 von 369 Vorfällen.
- A12: Aktivitäts-LEDs nur als Zustand gelesen, nicht über zwei gezielte Abfragen verfolgt.
- Gegenlesen über ha-produktiv nach A19 (Logs, Modus-Sensoren) bleibt beim Prüfer.
