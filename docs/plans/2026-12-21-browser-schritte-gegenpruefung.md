# Gegenprüfung der Browser-Schritte (1.59.10), Prüfer, 2026-12-21

Zu prüfen war das Ergebnis des Ausführers (`docs/plans/2026-12-21-browser-schritte-ergebnis.md`)
gegen den Auftrag (`docs/plans/2026-12-21-browser-schritte-auftrag.md`, Abschnitt 9).
Grundlage: alle Belegdateien im Scratchpad, 4 der 13 Bilder selbst angesehen, Code in diesem
Worktree und ha-produktiv (nur lesend).
Router-Namen: ap2 = „aPclient1“, ap3 bis ap7 = „aP3“ bis „aP7“.

## Ergebnis zuerst

- **9 bestätigt:** V0, 0.6, A6, A8, A9, A11, A12, A16b, A19.
- **2 nur teilweise belegt:** A16a, A17.
- **1 nicht bestanden, aber gegen eine veraltete Zusage:** A13a.
  - Die Messung des Ausführers stimmt.
  - Der Maßstab im Auftrag war falsch. Der Fehler liegt beim Prüfer, nicht am Code.
- A13b blieb beim Inhaber, wie geplant.
- Durch A19 hat sich nichts geändert:
  - Alle 7 Router stehen weiter auf „Beobachten“.
  - Es gibt keinen neuen Datensatz und keinen Audit-Eintrag.
  - Im Log steht kein Eintrag der Integration.
- Die Klicks unter (f) haben nichts gespeichert, weder auf dem Server noch im Browser.

## 1. Urteil je Schritt

| Schritt | Urteil | Begründung (Beleg, Gegenprobe) |
|---|---|---|
| V0 | bestätigt | `v0-identitaet.txt`: 8 Einträge, Version 1.59.10, gleiche Titel. Gegenprobe ha-produktiv `ha_get_integration`: 8 Einträge `loaded`, Manifest `version` 1.59.10. |
| 0.6 | bestätigt | `06-bundle.txt`: `?v=20261208-heal-refusal-notice-2`, 200, 0 Fehler aus dem Bundle. Gegenprobe: `_PANEL_VERSION` in `topology_panel.py` auf ha-produktiv gleich dem Worktree (`topology_panel.py:73`). Bild `06-panel-geladen.jpg` nicht selbst angesehen (laut Beleg mit Adressen, nicht weitergeben). |
| A6 | bestätigt | `a6-tab.txt`: latch `shut`, controls 0, 7 Karten „Beobachten/Beobachten“, S3 `observe_only`, `write_path_released` false. Bild `a6-selfhealing.jpg` selbst angesehen: Hinweis, Übersicht (51 gespeichert, 2 + 47 + 2), Karten passen. Gegenprobe: 7 Sensoren `…_self_healing_modus` und `sensor.self_healing_modus_alle_router` = `observe`; Diagnose Gateway `effective_modes {observe: 7}`, `write_path_released` false. |
| A8 | bestätigt | `a8-a9-facts.json` selbst ausgewertet: `loaded` true, 7 Router, 1 Gateway, 0 ohne Platz, 0 ohne ID. ap5 → ap2 `observed`; ap6 → ap4 `observed`, `link` `mesh`; Gateway ohne `parent`, alle anderen `child`. Tiefe 2: ap3, ap5, ap7 an ap2, ap6 an ap4 (passt zu „vier in Tiefe 2, einer per Mesh“). |
| A9 | bestätigt | Eintrag ap3: `to_confirm` [aP4, aP6], **ohne ap5**; `uplink_ignored` [`wifi_weak_clients @ aPclient1`]: erlaubte Art, an ap2 oberhalb von ap3. `uplink_incidents` 1 = der aktive `wifi_reconnect_storm` am Gateway (sperrende Art, `heal_preflight.py:2580-2594`). Dass `incident_on_uplink` in `blocking` fehlt, ist erklärbar: `blocking` zeigt je Prüfung nur den ersten Grund, und in `no_critical_state` kommt `open_security_finding` vor `incident_on_uplink` (`heal_preflight.py:1167-1177`, `_Tally.result` `:837-846`). |
| A11 | bestätigt | `a11-verkabelung.txt`, `a11-karten.json`; Bilder `a11-switchkante.png` und `a11-verkabelung.jpg` selbst angesehen. Switch-Kante „Switch · abgeleitet“, „hinter LAN3“, „vermutet, nicht gemessen“, gestrichelt. 6 Kabel und 1 WLAN, je Router 1 Uplink, kein Paar A↔B, ap5 Ziel-Port LAN1 (ohne WAN). Freie Buchsen `down`. Uptime auf allen AP-Karten. Kein Signalwert bei verkabelten APs. |
| A12 | bestätigt | `a12-karten-1.json` (nach mehr als 3 min): Gateway genau WAN/LAN1–3, kein `phy…`/`br-…`/`wg0`/`lo`. ap6 mit genau 1 Buchse `eth0` (Repeater, erlaubt). `act` true an allen `up`-Buchsen. Kabelklicks: ap2 (GW lan1 ↔ ap2 wan), ap3 (ap2 lan3 ↔ ap3 wan), ap5 (ap2 lan2 ↔ ap5 lan1), jeweils gleich der Zeile der Verkabelung. Passt zum Inventar (ap5 an `lan2`, ap3 an `lan3`). Switch-Karte mit 57 Port-Elementen. Bild `a12-kabel-ap5.jpg` selbst angesehen: ap5 LAN1 aktiv, LAN2 getrennt. |
| A16a | nur teilweise belegt | Zahlen in `a16a-vergleich.txt` stimmig: 20/20 Snapshots. Ältester gegen Jetzt +1/−1, jüngster gegen Jetzt 0/0, Zahl „−“ weit unter 11. Der Kern (kein Massen-„weg“ mehr) ist damit belegt. **Nicht belegt:** die Zeile „WLAN-Clients am Gateway a → b“. Bei 11 → 11 erscheint sie nicht, also gibt es nichts zu vergleichen. Kein Bild (richtig, wegen der Client-Namen). Die Abweichung zur Standardauswahl ist ein Fehler des Auftrags, siehe 5. |
| A16b | bestätigt | `a16b-stabilitaet.txt`: 97 Zeilen, 10 mit „· schläft“; Legende „nicht beobachtet“; „gap“ nur als CSS-Eigenschaft, nicht als Text. Die Häkchen wurden nicht angefasst. |
| A17 | nur teilweise belegt | `a17-panel.txt` und `a17-incidents.json` selbst ausgewertet. 4 aktive Vorfälle: Sturm an Gateway und ap3 (Warnung), `wifi_weak_clients` an ap2, je 1 `wifi_no_ip` an ap4 und ap6. Score Gateway 96, `binding` 0 (Bild `a17-uebersicht.jpg` angesehen: passt). **Einschränkung:** S8 enthält nur 200 von 369 Vorfällen. Die letzten der 200 haben `first_seen` 2026-12-18, also nach dem Update. „57 seit dem Update“ ist darum eine **Untergrenze**, keine vollständige Zahl. Arten seit dem Update (in den 200): Sturm 27, `wifi_roam_flapping` 9, `wifi_weak_clients` 8, `wifi_no_ip` 6, `wifi_auth_wave` 3, `wifi_radio_change` 2, `wifi_auth_failures` 1, `system_ram_high` 1. Das passt zu den Hinweisen „Nach dem Update“; keine fremde Art. |
| A13a | nicht bestanden gegen den Auftrag; gegen den heutigen Code ist es das zugesagte Verhalten | Messung bestätigt: Bild `a13a-topologie.jpg` (750 px = 375 CSS-px × 2) zeigt 8 Einträge ganz, den 9. angeschnitten, den 10. nicht. Ursache und Bewertung siehe 4. Die übrigen Punkte bestätigt: `sw` = `w`, Statusleiste in 3 Zeilen, 2 Port-Kacheln je Zeile, Self-Healing-Hinweis lesbar, Verkabelungstabelle scrollt in der Karte. |
| A19 | bestätigt | `a19-post.txt`: genau 1 POST, nur `mode: observe`, an ap3. Antwort 403 `write_path_not_released`, 6 ms später. Gegenproben siehe 2. |

## 2. A19, Gegenprobe auf ha-produktiv (nur lesend)

- **Modus:** Die 7 Sensoren `sensor.…_self_healing_modus` und `sensor.self_healing_modus_alle_router` stehen auf
  `observe`.
  - `last_updated` aller 8 Sensoren ist 2026-12-20 um 13:06 UTC (letzter Start). Seitdem hat sich weder ein
    Zustand noch ein Attribut geändert.
  - ap3 hat `configured_mode` `observe`, `held` false, `fleet_paused` false.
  - `binary_sensor.auto_heal_aktiv_mindestens_ein_router` steht auf `off`.
- **Kein neuer Datensatz:** Diagnose Gateway `data.self_healing`:
  - `store.actions` 51 = `records_by_state` (resolved 2, cancelled 47, escalated 2), `open` 0.
  - `engine.records_created` 2 seit dem Start.
  - `router_calls` 0, `flow_refused` 0, `errors` 0.
  - Ich habe selbst einmal lesend `GET …/selfhealing/v1/actions?limit=200` aufgerufen: `total` 51, 51 eindeutige IDs.
- **Kein Audit-Eintrag:**
  - Die letzten Audit-Einträge von ap3 stammen von 02:56, 05:47 und 09:56 UTC. Der jüngste ist das Abschließen eines
    Beobachtungs-Datensatzes (`incident_cleared`), passend zu `last_activity` 09:56.
  - Am Gateway ist der jüngste Eintrag von 03:11 UTC (Backup).
  - Nach 09:56 UTC gibt es keinen Eintrag.
  - Der Code erklärt das: Der Riegel wird in `heal_views.py:951-953` als Allererstes geprüft und antwortet 403 vor
    jedem `_audit`-Aufruf.
- **Log:** Rohes Core-Log von 12:50 bis 13:20 UTC: kein Eintrag aus `custom_components.openwrt_router`.
  - Das Systemlog der Integration hat 4 Einträge. Alle stammen von vor 13:08 (CPU-Last, Switch-Portnamen,
    Audit-Quote, Kanalplan).
  - In diesem Fenster stehen nur Fehler anderer Integrationen.
- **ip_bans:**
  - `ip_bans.yaml` ist für das Werkzeug nicht lesbar (`path_not_allowed`).
  - Ersatzprobe: im Systemlog kein Eintrag mit „authentication“.
  - Nach dem Code kann die Anfrage ohnehin keine Sperre auslösen: HA sperrt nach fehlgeschlagener Anmeldung (401).
    Die Antwort war ein 403 mit gültiger Sitzung.
  - Die Datei selbst bleibt **unbelegt**.
- **Optionen:** `modified_at` aller 8 Einträge liegt am 2026-12-08. Heute wurde keine Option gespeichert.

## 3. Haben die Klicks unter (f) etwas gespeichert?

**Nein.** Auf dem Server nichts, im Browser nichts Neues.

- **Mausrad-Zoom:** Ändert nur die Zustände `zoom` und `pan` im Speicher der Seite (`TopologyView.tsx:121`,
  `:361-377`). Kein `localStorage`, kein Aufruf. Beim Neuladen ist er weg.
- **Klick auf die Zeichenfläche:** Ändert nur die Auswahl im Speicher, `setPinnedEdgeId(null)` und
  `setSelectedEntity(null)` (`TopologyView.tsx:783-786`). Ziehen auf der Fläche verschiebt nur `pan`.
  - Karten bewegen sich nur über den Kopf einer Karte und erst nach 4 px (`routercard/nodeOffsets.ts:17`).
  - Laut A12 hat sich keine Karte bewegt.
- **„30 Tage“:** Ist ein `useState('24h')` (`components/DiagnoseView.tsx:445`, `:513`). Er wird zu einem `GET
  intelligence/events?since=…`, und das liest nur (`net_query.py:364-391`). Beim Neuladen steht wieder 24 h da.
- **Was das ganze Bundle in den Browser schreibt:** nur 2 Schlüssel in `localStorage`, beide in
  `routercard/nodeOffsets.ts:14-15`.
  - `openwrt-topology-node-offsets-v1`: Kartenpositionen. Wird bei jeder Änderung und beim Laden mit dem
    vorhandenen Wert geschrieben; ist er leer, wird der Schlüssel entfernt (`:93-97`, `TopologyView.tsx:152-154`).
  - `openwrt-topology-motion-off`: nur über den Bewegungs-Schalter.
  - `openwrt_topology_ignored_routers` wird nur gelesen (`useAlerts.ts:171`).
- **Zurücksetzen, falls doch nötig:**
  - Im Panel „Anordnung zurücksetzen“, eine Bedienung des Inhabers.
  - Oder in den Entwicklerwerkzeugen des Browsers `localStorage.removeItem('openwrt-topology-node-offsets-v1')`
    bzw. `…('openwrt-topology-motion-off')`.
  - Beides wirkt nur in diesem Browser.
  - Selbst habe ich die Schlüssel nicht ausgelesen (siehe 7).

## 4. A13a: echter Fehler oder anderer Maßstab?

- **Die Messung ist richtig, und ein Handy mit 375 CSS-px misst dasselbe.**
  - `innerWidth` 375 = `scrollWidth` 375, also ohne seitliches Scrollen der Seite. Die Leiste hat
    `scrollbar-width: none` (`topology.css:4348`, `:4355`). Ein Rollbalken nimmt also keinen Platz weg.
  - Geräte-Pixel spielen für die CSS-Breite keine Rolle (das Bild hat 750 px bei DPR 2).
- **Die Zusage im Auftrag ist veraltet:**
  - Mein Auftrag hat `CHANGELOG.md:666-667` (1.58.2) zitiert: „Die untere Tab-Leiste fasst zehn (auch elf)
    Einträge ab 360 px.“ Das galt mit 32 px je Eintrag.
  - 1.59.2 hat das bewusst geändert: `CHANGELOG.md:460` sagt „Touch-Ziele der Tab-Leiste mindestens 44 px“ (Commit
    `8468ca5`).
  - Der CSS-Kommentar `topology.css:1139-1142` sagt ausdrücklich: zehn Einträge brauchen 440 px; auf schmaleren
    Handys scrollt die Leiste seitwärts, und Schatten zeigen, dass weitere Einträge folgen (`topology.css:4345-4354`).
  - Ursache im Code: `.topo-sidebar .sidebar-item { flex: 1 1 0; min-width: 44px }` (`topology.css:1143`) mal 10
    Einträge (`components/Sidebar.tsx:41-53`) ergibt 440 px.
  - Die Enterprise-Reiter scrollen ebenfalls gewollt (`.ent-tabs` mit `overflow-x: auto`, `topology.css:4322-4326`).
- **Bewertung:**
  - Kein Fehler gegen die gültige Zusage, aber ein Widerspruch in der Doku. Die 1.58.2-Zeile im CHANGELOG ist
    überholt, und `TODO.md:563` („auch bei 360 px“) nennt kein Kriterium.
  - Für die Bedienung bleibt ein echter Nachteil: „Enterprise“ ist angeschnitten, „Einst.“ unsichtbar, und der
    Hinweis darauf ist nur ein schwacher Schatten.
- **Größe eines Fixes** (nichts geändert):
  1. Nur Doku: eine Zeile im CHANGELOG unter Unreleased und das Kriterium in der Prüfliste. Klein.
  2. Den aktiven Eintrag beim Wechsel in den sichtbaren Bereich schieben (`scrollIntoView` in `Sidebar.tsx`), ebenso
     beim aktiven Enterprise-Reiter. Klein, etwa 10–20 Zeilen plus 1 Test.
  3. Alle 10 Einträge bei 375 px sichtbar machen, ohne die 44 px aufzugeben: z. B. einen Eintrag in „Mehr“ oder in
     Enterprise verlegen (10 → 8 Einträge = 352 px). Mittel: `Sidebar.tsx`, CSS, Tests, `_PANEL_VERSION`, neues
     Bundle. Das ist eine Entscheidung des Inhabers.

## 5. (b) und (c): Wer hat recht?

- **(b) Standardauswahl im Vergleich: Der Code hat recht, mein Auftrag war falsch.**
  - `CompareView.tsx:25` setzt `useState<number>(0)`, und `snapshots[0]` ist der **älteste** Snapshot.
  - Der Coordinator hängt neue Snapshots hinten an eine `deque` (`coordinator.py:721`, `:1272`, `:1279`).
  - Die Liste wird nur in der Anzeige umgedreht (`CompareView.tsx:136`, `origIdx = length - 1 - i`).
  - Es war richtig, dass der Ausführer die Reihenfolge der beiden Vergleiche getauscht hat. Beide Vergleiche liegen
    vor.
  - Nebenbefund: Der leere Zustand sagt „alle 5 Minuten“ (`CompareView.tsx:48`). Tatsächlich entsteht ein
    Snapshot alle 10 Abfragen (`utils/compare.ts:4`), im Beleg alle 10 min. Kleine Textkorrektur, offen.
- **(c) 52 „Details anzeigen“ bei 51 Datensätzen: nach dem Code nicht möglich. Vermutlich hat der Ausführer sich
  verzählt; nicht ganz bewiesen.**
  - Der Text kommt nur an einer Stelle vor (`SelfHealingView.tsx:578`), genau einmal je Datensatz
    (`RecordsSection`, `:637-643`), ohne Zusammenführen von Seiten.
  - Die Route liefert aus demselben Speicher wie `counts.total` (`heal_views.py:440`, `:469` und `:570-583`).
  - Meine eigene Abfrage: `total` 51, 51 Zeilen, 51 eindeutige IDs.
  - Die rohe Ausgabe von S4 hat der Ausführer nicht gespeichert, nur die Zusammenfassung „52 x“.
  - Die DOM-Zählung konnte ich nicht wiederholen (siehe 7).
  - Für einen Darstellungsfehler spricht nichts.

## 6. Was an Teil 0/A nach beiden Durchgängen unbewiesen bleibt

- **A13b:** echtes Handy (Safari/Chrome mobil), Companion-App (WebView), Ziehen und Wischen mit dem Finger,
  Safe-Area, Leistung am Gerät. Beim Inhaber.
- **A13a:** ob man auf einem echten Handy erkennt, dass die untere Leiste weiter scrollt (Schatten), und ob der
  Inhaber 8 sichtbare Einträge so annimmt. Siehe 4.
- **A16a:** die Zeile „WLAN-Clients am Gateway a → b“ bei unterschiedlichen Zahlen. Und der Fall „Client wechselt vom
  Gateway an einen AP“ (bekannte Grenze, `TODO.md:194-196`), heute nicht vorgekommen.
- **A17:** die vollständige Zahl der Vorfälle seit dem Update. 169 von 369 nicht gelesen, „57“ ist eine Untergrenze.
- **A11:** der Weg „Switch-Kante gemessen“. Heute nur „abgeleitet“, beide Fälle sind laut Auftrag erlaubt.
- **A12:** ob die LED bei wechselndem Verkehr blinkt. Belegt ist nur `act` true; ein Wechsel von `act` über
  mehrere Abfragen wurde nicht beobachtet.
- **A19:** der Inhalt von `ip_bans.yaml` (nicht lesbar). Abgedeckt nur über Log und Code.
- **(c) 52/51:** die DOM-Zählung selbst. Belegt sind nur Code und Route.

## 7. Was ich nicht prüfen konnte

- **Browser:** Ich habe genau eine lesende Anfrage abgesetzt, `GET …/actions?limit=200` im Tab der HA-Instanz.
  - Für die DOM-Zählung zu (c) wollte ich danach den Self-Healing-Reiter öffnen. Bis dahin hatte eine andere Sitzung
    den Browser übernommen: Der HA-Tab war geschlossen, offen war ein Tab mit dem lokalen Mock-Server und 360 × 780
    Pixeln.
  - Mein Skript fand dort kein Panel und brach vor jedem Klick ab. Geklickt wurde nichts.
  - Ich habe den Browser danach nicht mehr benutzt und die Fenstergröße der anderen Sitzung nicht verändert.
- Bilder `06-panel-geladen.jpg`, `a11-topologie.jpg`, `a12-gateway.png`, `a12-kabel-ap5-kabelverlauf.jpg`,
  `a13a-geraete.jpg`, `a13a-selfhealing.jpg` und `a13a-verkabelung.jpg` habe ich nicht selbst angesehen. Die
  zugehörigen Text- und JSON-Belege habe ich geprüft.
- `localStorage` im Browser des Inhabers habe ich nicht ausgelesen (Begründung siehe 3).
- `ip_bans.yaml`: siehe 2.

## 8. Datenschutz der Belege

- Alle 16 Text- und JSON-Belege: 0 IP-Adressen, 0 vollständige MACs (selbst geprüft).
- Laut Ausführer zeigen `06-panel-geladen.jpg` und `a6-selfhealing.jpg` Router-IPs bzw. gekürzte Client-MACs. Sie
  bleiben im Scratchpad und gehen ohne Schwärzung nicht weiter.
- In `a6-selfhealing.jpg` habe ich in der sichtbaren Hälfte keine Adressen gesehen.
