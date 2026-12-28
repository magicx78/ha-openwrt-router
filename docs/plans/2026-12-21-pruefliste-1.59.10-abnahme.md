# Prüfliste: 1.59.10 an der echten Anlage und Rest der Self-Healing-Abnahme

<!-- Ablage: docs/plans/2026-12-21-pruefliste-1.59.10-abnahme.md · nur aus dem Repo erstellt,
     ohne Zugriff auf HA, Router, Host, VM oder Drucker. Keine IPs, MACs, Hostnamen echter
     Geräte, Passwörter oder Tokens. Router heißen nach ihren SSH-Profilen (openwrt = Gateway,
     ap2 … ap6, aP7). -->

## Status

- **Stand:** 2026-12-21 · Basis: `origin/main` = Tag `v1.59.10` (683c380).
- **Wahl des Inhabers:** „Prüfung + Abnahme“ als nächster Schritt (über den Master, 2026-12-21).
- **Teil 0 und A (Endstand 2026-12-21):** Nach der lesenden Prüfung, dem Browser-Durchlauf und
  der Gegenprüfung sind von 25 Schritten **19 bestanden, 2 teilweise belegt (A16, A17),
  0 nicht bestanden, 1 offen beim Inhaber (A13b, echtes Handy), 2 übersprungen (0.3, 0.5),
  1 gestrichen (A15).** A19 hat wie erwartet 403 `write_path_not_released` geliefert und nichts
  geändert. Bei A13a stimmt die Messung, aber die Zusage im Auftrag war veraltet: 44 px je
  Eintrag sind seit 1.59.2 gewollt, die Abhilfe (aktiver Eintrag rollt ins Bild, Rand-Schatten)
  steckt in PR #158 (1.59.11, noch nicht gemergt). Belege: `docs/plans/2026-12-21-pruefergebnis-teil-a.md`
  (dort auch der „Nachtrag: Netzdiagnose-Sensoren“), `…-browser-schritte-ergebnis.md` und
  `…-browser-schritte-gegenpruefung.md`.
- **Teil B:** Der Abnahme-Build ist gebaut, aber **nicht eingespielt**. Einspielen ist noch
  nicht freigegeben (Inhaber: „Noch nicht“ – erst die Browser-Schritte aus Teil A; die sind
  jetzt durch). Details in B0.3.
- **Teil C:** offen.
- **Flotte:** 7 Router: Gateway (`openwrt`), ap2, ap3, ap4, ap5, ap6 und „Beispiel-aP7“
  (Inhaber am 2026-12-21: „Gehört dazu, aufnehmen“), dazu der Managed Switch. Das Werkzeug
  „openwrt-diagnose“ kennt aP7 noch nicht. Das trägt der Inhaber selbst ein.

### Nachtrag: Stand 2026-12-21 abends

- **Anlage:** läuft auf **1.59.13**, Core 2026.12.3. Dazwischen kamen drei Releases:
  1.59.11 (Handy-Tab-Leiste), 1.59.12 (Kanalplan), 1.59.13 (stimmige Kanalplan-Zahlen).
  Prüfung je Update: `docs/plans/2026-12-21-update-1.59.11-pruefung.md`,
  `…-update-1.59.12-pruefung.md` und `…-update-1.59.13-pruefung.md`.
- **A13a:** durch 1.59.11 behoben. Am echten Handy bestätigt, per Screenshot des Inhabers: Der
  aktive Eintrag steht im Bild, der Rand-Schatten ist zu sehen.
- **A13b:** weiter offen (Ziehen am Handy, Companion-App).
- **Teil B:** Der Abnahme-Build auf 1.59.10 (967b939) ist überholt. Ein neuer Build auf 1.59.13
  ist **in Arbeit**: Branch `test/self-healing-abnahme-1.59.13`, der Commit steht noch aus.

### Nachtrag: Ergebnis Teil B (2026-12-22, Rückbau 2026-12-27)

**Kurz:** Der Reparatur-Durchlauf an ap5 ist bestanden (`verified_repaired_by_action`). Drei
Gegenproben sind nicht belegt: B1.6, B1.7 und die Sperre in B1.11. Der Abnahme-Build ist
zurückgebaut, der Riegel ist zu. Die Entscheidung über den Riegel (B3.4) steht aus. Die drei
Gegenproben sind seit dem 2026-12-27 in einem Test-Home-Assistant nachgeholt, siehe „Nachgeholt“.

- **Build:** 1.59.13 mit `WRITE_PATH_RELEASED = True` (lokaler Commit c9cdd31, nicht auf GitHub).
- **Ziel:** ap5. Alle Zeiten in UTC, am 2026-12-22, wenn nicht anders angegeben.
- **Herkunft:** Die Werte stammen aus dem Bericht der Sitzung vom 2026-12-22. Die Rohbelege
  liegen beim Inhaber und wurden für diesen Nachtrag nicht noch einmal gelesen. Selbst geprüft
  wurde der Rückbau (B3.2).

| Nr | Ergebnis | Beleg |
|---|---|---|
| B0.2 | bestanden, ohne 0.3 | Frisches HA-Backup mit Datenbank um 16:51 fertig. „Kein Druck“ vom Inhaber bestätigt. Die Sicherung der Druckerkonfiguration (0.3) ist nicht belegt |
| B0.3 | bestanden | Eine Datei getauscht, Neustart 16:51:58; `settings` meldet `write_path_released: true` |
| B0.4, B0.5 | bestanden | Module an, Wartezeit eingehalten |
| B0.7 | erst gesperrt, dann bestanden | Ein Vorfall `wifi_reconnect_storm` in der Zuleitung sperrte ap5 bis 17:32:33 |
| B1.1 | bestanden | 17:33:56: 200, Modus `approval` |
| B1.2 | bestanden | Siebenmal `kill -9`, procd gab um 17:35:06 auf. 17:36:30: Vorfall `system_service_restart` und Vorschlag |
| B1.3 | bestanden | 17:37:34: 202, nach 3,2 s `waiting_approval`, Backup angelegt |
| B1.4 | bestanden | „Freigeben …“ sichtbar, genau ein Plan `service.restart`, `blocked_by` leer |
| B1.5 | abgewiesen, anders als erwartet | 17:37:36: **409** `refused` mit `not_in_planning` statt 429. Die Engine prüft den Zustand des Datensatzes vor dem Ratenlimit. Prüfliste und Doku sind berichtigt, der Code bleibt. Der Hinweis im Panel ist nicht belegt (Anfrage direkt an die Route) |
| B1.6 | **nicht durchgeführt** | An der echten Anlage übersprungen. Am 2026-12-27 im Test-Home-Assistant nachgeholt, siehe unten |
| B1.7 | **nicht durchgeführt** | wie B1.6 |
| B1.8 | bestanden | 17:38:40: Dialog vollständig, 200, ein Aufruf, Ergebnis `ok`. dnsmasq lief ab 17:38:41. Das DNS von ap5 war rund 3,5 Minuten aus |
| B1.9 | bestanden | 17:53:44: `resolved`, `verified_repaired_by_action`, alle 13 Prüfungen bestanden, `before`/`after` gefüllt |
| B1.10 | teilweise | Alle Zustandswechsel stehen im Logbuch, kein weiterer Vorschlag. Die Self-Healing-Entitäten nennt der Bericht nicht. Das Feld `audit_refs` im Datensatz ist leer (TODO). Zeitreise nicht prüfbar, sie ist an keinem Router eingeschaltet |
| B1.11 | **Sperre nicht belegt** | 18:58: Wartung an und aus, `ni_maintenance` folgte jeweils. Der Versuch lief im Modus „Beobachten“ ohne offenen Datensatz. Laut Code nennt `preflight_blocking` die Sperre `in_maintenance` erst im Modus „Freigabe“; `blocked_by` an einem offenen Datensatz nennt sie in jedem Modus |
| B1.12 | nicht prüfbar | Die Vorabprüfung dauerte 3,2 s, vorher gab es keinen Freigabe-Knopf. Gewertet als „nicht erreichbar“, das ist laut Liste zulässig |
| B2.1 | gesperrt, anderer Grund | `service_dependant_routers` ist unbekannt. `preflight_blocking` nennt aber `open_security_finding`, nicht diesen Fakt; er ist keine Vorabprüfung. Dass er allein sperrt, ist hier nicht gezeigt. Kein offener Datensatz |
| B2.2 | bestanden | Gateway bleibt auf Observe |
| B3.1 | bestanden | 17:55:16: 200, ap5 auf `observe` |
| B3.2 | bestanden, ohne A19 (2026-12-27) | Release 1.59.13 neu installiert, HA neu gestartet. `heal_engine.py` gleicht dem Release, Diagnose `write_path_released: false`, alle 7 Router `observe`, keine Fehler der Integration im Log. A19 wurde nicht wiederholt |
| B3.3 | dieser Nachtrag | – |
| B3.4 | **offen** | Entscheidung des Inhabers |

Zeilenangaben zum Plan C2 in dieser Liste gelten für den Stand vom 2026-12-21.

### Nachgeholt: B1.6, B1.7 und B1.11 im Test-Home-Assistant (2026-12-27)

**Aufbau:** echtes Home Assistant 2026.2.3 in einem abgeschotteten Container, zwei simulierte
Router (Gateway und Access Point), Kopie der Integration mit `WRITE_PATH_RELEASED = True`. Token
und Nutzer waren Wegwerfdaten. Die echte Anlage wurde nicht berührt. Im Repo bleibt der Riegel zu.

| Nr | Ergebnis | Beleg |
|---|---|---|
| B1.6 | bestanden (Test-HA) | Zehn schreibende Aufrufe mit dem Long-Lived-Token eines Administrators: zehnmal 403 `token_type_not_allowed`; auch eine wartende Freigabe lässt sich so nicht erteilen. Modus unverändert. Lesen geht (200), ohne Token 401 |
| B1.7 | bestanden (Test-HA) | Dieselben Aufrufe als normaler Nutzer: 403 `authorization_denied`. Im Browser, mit „Panel für alle“: Hinweis „Ändern dürfen das nur Administratoren.“, keine Bedienelemente, keine schreibende Anfrage |
| B1.11 | bestanden (Test-HA) | Access Point auf „Freigabe“, Wartung an: `preflight_blocking` und `blocked_by` nennen `in_maintenance`; die Vorabprüfung endet mit `preflight_blocked`, kein schreibender Aufruf am Router. Wartung aus: Sperre weg |
| Kontrolle | bestanden (Test-HA) | Derselbe Weg mit normaler Anmeldung als Administrator: Vorabprüfung frei, Freigabe 200, genau ein `rc init` (dnsmasq, restart), der Dienst lief wieder. Nach rund 15 Minuten `resolved` mit `verified_repaired_by_action` |

**Was das beweist:** Die Sperren greifen wegen der jeweiligen Regel und nicht nur wegen des Riegels.
Rechte und Token-Art prüfen Home Assistant und die Integration, nicht der Router. **Was es nicht
beweist:** das Verhalten an echter Router-Hardware; dafür steht der Durchlauf an ap5 oben. Offen
bleibt B3.4, die Entscheidung des Inhabers.

## Regeln für jeden Schritt

- Zuerst nur lesen. Lesende Schritte laufen ohne Rückfrage.
- Ohne ausdrückliche Freigabe des Inhabers wird nichts auf Host, VM, Routern oder in Home
  Assistant geändert, gestartet oder gestoppt. Die Freigabe gilt für genau einen Schritt.
- Bevor die VM neu startet, wird geprüft, dass kein Druck läuft.
- Jede Änderung kommt mit Befehl und Rückweg ins Änderungsprotokoll
  `~/aenderungsprotokoll-ha-openwrt.md`.
- Zugangsdaten gibt der Inhaber selbst ein. Das gilt für Passwörter, Long-Lived-Tokens und
  Anmeldungen als zweiter Nutzer.
- Nach dem Release wird die echte Instanz auf doppelte und `unavailable`-Einträge geprüft.
- Ein `unavailable`-Eintrag ist nicht automatisch verwaist. Gelöscht wird nichts ohne eigene
  Freigabe.
- Router-Zugriffe laufen nacheinander, nicht parallel.

Legende: **L** = nur lesen · **V** = verändert, braucht Freigabe des Inhabers · **I** = macht
der Inhaber selbst.

---

## 0. Vorbedingungen

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| 0.1 | Kein Druck läuft | Druckerstatus in HA ansehen. „unavailable“ gilt **nicht** als „kein Druck“, sondern als unbekannt; dann den Inhaber fragen | HA / Drucker | L | Drucker meldet bereit/fertig. Stand 2026-12-21: Drucker in HA `unavailable`; der Inhaber hat „Kein Druck“ bestätigt. Das gilt nur für diesen Tag. Vor jedem späteren HA- oder VM-Neustart neu fragen | TODO.md:207–209; Plan C2 Z. 287 |
| 0.2 | HA-Backup vorhanden | Einstellungen → System → Backups: Backup von heute vorhanden? Wenn nicht: neues Backup anlegen | HA | V (Backup anlegen) | Backup mit Datum von heute. Stand 2026-12-21: automatisches Backup von 05:00 vorhanden. Vor dem Einspielen des Abnahme-Builds trotzdem ein frisches (B0.2) | Plan C2 Z. 287, Z. 1208 |
| 0.3 | Druckerkonfiguration gesichert | Sicherung der Druckerkonfiguration wie gewohnt vom Inhaber | Drucker | I | Kopie mit Datum | Plan C2 Z. 287 |
| 0.4 | Installierte Version ist 1.59.10 | Einstellungen → Geräte & Dienste → OpenWrt Router → Version; dazu HACS → Integration → installierte Version. Prüfen, nicht annehmen | HA | L | `1.59.10` (Manifest `custom_components/openwrt_router/manifest.json:32`) | TODO.md:205–206 (HACS bot Versionen nicht rechtzeitig an) |
| 0.5 | Falls 0.4 nicht 1.59.10: Update | HACS → OpenWrt Router → Version 1.59.10 ausdrücklich wählen → Download → HA neu starten. Rückweg: ältere Version in HACS wählen oder Backup aus 0.2 | HA | V, braucht Freigabe des Inhabers | danach 0.4 erneut | TODO.md:205–206; Plan C2 Z. 1208 |
| 0.6 | Panel lädt das neue Bundle | Panel öffnen, im Browser neu laden; Panel-Version im Netzwerk-Tab bzw. Diagnose ansehen | Browser | L | `20261208-heal-refusal-notice-2` (`topology_panel.py:73`) | CLAUDE.md „Lehren aus 1.49.x“ |

---

## Teil A – Nach-Update-Prüfung 1.59.10 (ausgeliefert, Riegel zu)

Zusammengeführt aus den Nach-Update-Punkten von 1.53.0 bis 1.59.8. Doppelte Prüfungen stehen nur
einmal da, die Quellen sind alle genannt. Alle Schritte in Teil A sind lesend. A15 ist gestrichen.

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| A1 | Log nach dem Neustart | Einstellungen → System → Protokolle, Filter `openwrt_router` | HA | L | keine Fehler der Speicher-Migration von Self-Healing, keine Fehler der Mesh-Abfrage | TODO.md:265–267, 44–45 |
| A2 | Registry: keine Doppelten | Einstellungen → Entitäten, Filter Integration „OpenWrt Router“; nach Namen sortieren, auf `_2`-Endungen und doppelte Namen achten | HA | L | keine doppelten Entitäten | TODO.md:283, 315; MEMORY „Registry nach Release prüfen“ |
| A3 | Registry: kein `unavailable` | dieselbe Liste, Status „Nicht bereitgestellt“/„unavailable“; je Treffer notieren, ob der Router-Eintrag `loaded` ist | HA | L | keine neuen `unavailable`; bekannte bewusst abgeschaltete Einträge notiert | TODO.md:283, 315 |
| A4 | WLAN-Schalter-IDs unverändert | Entitäten der WLAN-Schalter ansehen, mit dem Stand vor dem Update vergleichen | HA | L | gleiche entity_ids, keine neuen Schalter | TODO.md:315–316; CLAUDE.md „Lehren aus 1.49.x“ |
| A5 | Schalter zu `mesh_laden` | Name und Kategorie der Schalter ansehen | HA | L | sinnvoller Name, Kategorie wie in 1.58.2 vorgesehen | TODO.md:283–284 |
| A6 | Self-Healing beobachtet nur | Panel → Tab Self-Healing | Browser | L | alle Router „Beobachten“, Flotten-Modus `observe`, keine Bedienelemente, Hinweis „Reparaturen noch nicht freigeschaltet“ | TODO.md:89–90, 170, 203–204, 229, 314; docs/self-healing.md 18.4 |
| A7 | Self-Healing-Entitäten da | Geräte der sieben Router ansehen | HA | L | die Self-Healing-Entitäten aus 1.53.0 (TODO nennt „+13 bei sechs Routern“; bei 7 Routern je Router Modus, aktive Incidents, kritischer Incident, Wartungsmodus, dazu 7 Flotten-Entitäten) vorhanden, nicht `unavailable` | TODO.md:313–316 |
| A8 | Route `facts`: Router-Baum | Als Admin im Browser angemeldet die URL `/api/openwrt_router/enterprise/selfhealing/v1/facts` öffnen (GET) | HA | L | `topology.routers_without_place` = 0; ap5 unter ap2 mit beobachteter Kante; ap6 unter ap4 mit `link` = `mesh` | TODO.md:42–45, 88–89; docs/self-healing.md 18.11 |
| A9 | Route `facts`: ap3 | in derselben Antwort den Eintrag von ap3 lesen | HA | L | ap5 nicht in der Häkchen-Liste von ap3; Info-Vorfälle an Gateway/ap2 stehen unter `uplink_incidents_ignored` | TODO.md:36–38, 44; docs/self-healing.md 18.12, 18.13 |
| A10 | Diagnose-Download | Gerät Gateway → Diagnose herunterladen; Block `intelligence.topology` lesen | HA | L | alle APs im Baum, APs hinter einem AP mit Platz | TODO.md:76–77, 88 |
| A11 | Topologie-Panel: Verkabelung | Panel → Topologie | Browser | L | Switch-Kante Gateway → Switch (abgeleitet); Uplinks stimmen; keine doppelten Kanten; leere Buchsen dunkel; AP-Uptime da; Geräte-Tab ohne Platzhalter-Signal | TODO.md:203, 228–229 |
| A12 | Router-Karte | Router-Karte von Gateway und je AP öffnen, Kabel antippen | Browser | L | Gateway zeigt genau WAN, LAN1–LAN3; jeder AP nur seine Buchsen; LED blinkt bei Verkehr; Kabel docken an die richtige Buchse; Switch-Karte unverändert | TODO.md:250–251, 266–267 |
| A13 | Panel am Handy | Panel in der Companion-App bzw. im Handy-Browser; Router-Karte ziehen | Handy | L (Positionen liegen nur im Browser) | Panel bedienbar, Ziehen geht | TODO.md:267, 284 |
| A14 | Client-Listen auf ap5 | Gerät ap5 → WLAN-Schalter → Attribut `connected_clients` | HA | L | Liste gefüllt oder bewusst leer (`None` nur ohne belegbare Zuordnung) | TODO.md:284, 290–291 |
| A15 | ~~Audit bei einem Knopfdruck~~ **gestrichen** | Gestrichen (Entscheidung Koordinator, 2026-12-21): Welcher Knopf aus 1.53.0 gemeint ist, lässt sich im Repo nicht bestimmen. Der Audit-Weg wird in Teil B belegt (B1.10) | – | – | – | TODO.md:316; docs/self-healing.md 18.7 |
| A16 | Vorher/Nachher und Schlaf | Panel → Vergleich zweier Snapshots; Ereignis-Sensoren ansehen | Browser / HA | L | keine falschen „weg“-Einträge; Sensoren mit „· schläft“; Lücken als „nicht beobachtet“ | TODO.md:168–170 |
| A17 | Neue NI-Meldungen sichten | Panel → Network Intelligence, Meldungen seit dem Update | Browser | L | neue Meldungen sind erklärbar (Router-Baum, Adressen); `binding_changed` nicht auffällig häufig | CHANGELOG.md:128–129, 181–186; TODO.md:78–80 |
| A18 | Discovery bleibt still | 60 min nach dem Neustart: Einstellungen → Geräte & Dienste → „Entdeckt“ | HA | L | keine Karte für die eigenen Router und den Switch | TODO.md:305–306 |
| A19 | Schreib-Routen gesperrt | als Admin im Browser (Konsole, Sitzung des Inhabers) `POST …/selfhealing/v1/settings` mit Body `{"router_id": "<ap>", "mode": "observe"}`. Der Body ist harmlos, er setzt nur den heutigen Modus | HA | L (wird vom Riegel abgewiesen, ändert nichts) | 403 `write_path_not_released` | TODO.md:90, 170, 204, 229; docs/self-healing.md 18.3 (Prüffolge Schritt 1) |

Nicht in Teil A, weil nur bei offenem Riegel sichtbar: der rote Hinweis bei gesperrter
Vorabprüfung (TODO.md:38) und „Freigeben …“ bei wartendem Neustart (TODO.md:11–14). Beides steht
in Teil B.

---

## Teil B – Rest der Self-Healing-Abnahme

### Braucht Teil B einen Test-Build mit offenem Riegel?

**Ja. Mit dem ausgelieferten 1.59.10 geht Teil B nicht.**

- Bei geschlossenem Riegel antwortet jede schreibende Route zuerst mit 403
  `write_path_not_released`, noch vor der Prüfung der Rechte (docs/self-healing.md 18.3,
  Prüffolge Schritt 1). Eine Gegenprobe „Long-Lived-Token → 403“ oder „Nicht-Admin → 403“ würde
  also immer 403 liefern und nichts beweisen.
- Die Probe mit der zweiten Vorabprüfung und der Wartungsfall brauchen eine laufende Vorabprüfung. Die ist nur mit
  offenem Riegel bedienbar (Plan C2 Z. 284–286: „Ohne offenen Riegel ist kein Schritt
  bedienbar“).
- Die vorhandenen Abnahme-Branches reichen nur bis 1.59.9: `test/self-healing-abnahme-1.59.9`
  (Commit ebed09c), `test/self-healing-abnahme` (aeb2095). Die Fixes aus 1.59.10 fehlen dort
  (Hinweis bei abgelehnter Vorabprüfung, docs/self-healing.md 18.14).
- **Entscheidung (klein, von mir):** Für Teil B einen neuen Abnahme-Build auf Basis `v1.59.10`
  bauen, nach dem Muster von ebed09c. Unter `custom_components/` ändert sich dann nur
  `WRITE_PATH_RELEASED = True`, dazu die angepassten Riegel-Tests. „DO NOT MERGE“. Das Bauen
  ist erledigt (2026-12-21, Commit 967b939, siehe B0.3). Das Einspielen braucht die Freigabe
  des Inhabers und ist noch nicht freigegeben.

### Regeln für Teil B

- **Nach jedem HA-Neustart mindestens 5 Minuten warten**, bevor eine Vorabprüfung startet.
  Sonst lehnt sie mit `netdiag_not_measured` ab, weil die Netzwerkdiagnose das Internet erst
  eine Runde nach dem Start misst (docs/self-healing.md 18.14; Prüfergebnis Teil A, Nachtrag).
- **Die leeren Sensoren „Gateway erreichbar“ (7×) und „DNS-Antwortzeit“ sind kein
  Hindernis.** Die Vorabprüfung braucht nur die Stufe `internet` aus der HA-Runde, und die wird
  gemessen; eine DNS- oder Gateway-Stufe der Netzwerkdiagnose nutzt sie nicht. Beide Sensoren
  waren schon vor dem Update leer (kein Router-Ausführer für Ping, kein DNS-Ziel eingetragen;
  Prüfergebnis Teil A, Nachtrag).
- Kein Druck: vor jedem Neustart neu fragen (siehe 0.1). Die Bestätigung vom 2026-12-21 gilt
  nicht für spätere Tage.

### B0 – Vorbereitung

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| B0.1 | Teil A bestanden | Ergebnis von Teil A | – | L | keine offenen Fehler | Plan C2 Z. 338–340 |
| B0.2 | Backup und Druck | direkt vor dem Einspielen: Inhaber fragen, ob ein Druck läuft (0.1); ein **frisches** HA-Backup anlegen, auch wenn das von 05:00 da ist; Druckerkonfiguration sichern (0.3) | HA / Drucker | L + V | frisches Backup mit Uhrzeit kurz vor B0.3; „kein Druck“ für diesen Zeitpunkt bestätigt | Plan C2 Z. 287; Status 2026-12-21 |
| B0.3 | Abnahme-Build einspielen | Der Build existiert: lokaler Branch `test/self-healing-abnahme-1.59.10`, Commit 967b939, ein Commit über v1.59.10, im Produktivcode nur `WRITE_PATH_RELEASED = True`; Tests lokal grün (14434 passed, 18 skipped, 2 xfailed); nicht gepusht, nicht eingespielt; Worktree `.claude/worktrees/sh-abnahme-15910`. Einspielen per Dev-Kopie oder HACS-Branch (dafür müsste er gepusht werden), dann HA neu starten. **Noch nicht freigegeben** (Inhaber: „Noch nicht“, erst die Browser-Schritte aus Teil A). Rückweg: 1.59.10 per HACS wieder einspielen (B3.2) | HA | V, braucht Freigabe des Inhabers | Version und `_PANEL_VERSION` sind gleich wie im Release. Ob der Build aktiv ist, erkennt man nur am offenen Riegel: Diagnose `write_path_released: true` bzw. Bedienelemente im Tab | Plan C2 Z. 284–286 |
| B0.4 | Module an | Optionen der Integration: Self-Healing, Network Intelligence, Configuration Manager, Netzwerkdiagnose mit periodischen Runden | HA | L (Ansehen); V, falls etwas eingeschaltet werden muss | alles an | Plan C2 Z. 288–289, 439–444 |
| B0.5 | 5 min nach dem Neustart warten | Uhr (Regel oben) | – | L | Netzwerkdiagnose hat das Internet gemessen; sonst lehnt die Vorabprüfung mit `netdiag_not_measured` ab | docs/self-healing.md 18.14; CHANGELOG.md:21–27; Prüfergebnis Teil A, Nachtrag |
| B0.6 | Anmeldung | Inhaber meldet sich als Admin im Browser an, kein Long-Lived-Token | Browser | I | Admin-Sitzung | Plan C2 Z. 290 |
| B0.7 | Ziel-AP wählen | Route `facts` (wie A8) lesen; einen AP wählen mit dnsmasq an, `data.services` aktiv, keine ungeprüfte DHCP/DNS-Änderung, keine Wartung, kein Security-Fund ab `warning`, `preflight_blocking` ohne andere Sperren | HA | L | ein passender AP (Lauf 4 lief an ap5) | Plan C2 Z. 290–297; docs/self-healing.md 18.11; TODO.md:24, 49–57 |

### B1 – Durchlauf am AP (Wiederholung mit 1.59.10)

Lauf 4 an ap5 endete am 2026-12-08 mit `verified_repaired_by_action` (TODO.md:31–32). Mit dem
1.59.10-Build wird der Durchlauf einmal vollständig wiederholt, weil das Panel seither geändert
wurde und weil nirgends „Abnahme bestanden“ festgehalten ist.

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| B1.1 | Modus „Freigabe“ | Tab Self-Healing → Ziel-AP → Modus „Freigabe“. Rückweg: zurück auf „Beobachten“ | HA | V, braucht Freigabe des Inhabers | 200, Modus `approval` | Plan C2 Z. 298 |
| B1.2 | Vorfall auslösen | per SSH auf dem Ziel-AP den dnsmasq-Prozess mehrmals mit `kill -9` beenden, bis procd aufgibt. **Nicht** `/etc/init.d/dnsmasq stop`: ein so gestoppter Dienst verschwindet aus `service list` und erzeugt keinen Vorschlag. Rückweg: `/etc/init.d/dnsmasq start`. Folge: nur das DNS des AP fällt aus | Ziel-AP | V, braucht Freigabe des Inhabers | nach 1–2 Polls Vorfall `system_service_restart`, Vorschlag `service.restart dnsmasq` im Tab | Plan C2 Z. 432–437 (ersetzt Weg A Z. 309–317), Z. 539–540 |
| B1.3 | Vorabprüfung | Vorschlag öffnen → „Vorabprüfung starten“ | HA | V (legt Backup an, ändert keinen Router) | 202, PREFLIGHT → WAITING_APPROVAL, Backup angelegt, `preflight` ohne Blocker, `blocked_by` leer | Plan C2 Z. 323–324 |
| B1.4 | „Freigeben …“ bei wartendem Neustart | Eintrag in „wartet auf Freigabe“ ansehen; GET `…/plans?action_id=<id>` | HA | L | „Freigeben …“ sichtbar; genau ein Plan mit `action_type: service.restart` | TODO.md:11–14 |
| B1.5 | Gegenprobe zweite Vorabprüfung | direkt nach B1.3, innerhalb von 30 s, eine zweite Vorabprüfung für denselben Router | HA | V (wird abgewiesen) | 409 `refused` mit `not_in_planning`, weil der Datensatz nicht mehr im Zustand „vorgeschlagen“ ist (berichtigt am 2026-12-27, vorher stand hier 429). 429 `preflight_rate_limited` kommt nur, wenn der Zustand noch passt; Hinweis am Panel sichtbar | Plan C2 Z. 336; docs/self-healing.md 18.3, 18.14 |
| B1.6 | Gegenprobe Long-Lived-Token | Inhaber legt im Profil ein Long-Lived-Token an und ruft damit `POST …/actions/<id>/preflight` auf (z. B. mit curl). Rückweg: Token im Profil löschen | HA | I + V (Token anlegen), braucht Freigabe des Inhabers | 403 `token_type_not_allowed` | Plan C2 Z. 334; docs/self-healing.md 18.3 Schritt 3 |
| B1.7 | Gegenprobe Nicht-Admin | Inhaber meldet sich als Nicht-Admin an (vorhandener Nutzer oder neu angelegt), öffnet den Tab und ruft eine schreibende Route auf. Rückweg: Testnutzer löschen, falls neu angelegt | HA | I + V (falls Nutzer neu), braucht Freigabe des Inhabers | keine Bedienelemente; 403 | Plan C2 Z. 335, Z. 585; docs/self-healing.md 18.3 Schritt 2 |
| B1.8 | Freigabe und Ausführung | Dialog prüfen (Router, Aktion, Anlass, Sicherung, „was passiert“, kein Rollback), Häkchen setzen, bestätigen | Ziel-AP über HA | V, braucht Freigabe des Inhabers (Router-Schreibzugriff) | EXECUTING, ein Aufruf mit Rückgabe 0, dnsmasq läuft wieder | Plan C2 Z. 325–327, Z. 1211–1213 |
| B1.9 | Nachprüfung | Tab beobachten, mindestens 600 s plus Takt (300 s) | HA | L | VERIFYING, dann RESOLVED bzw. `verified_repaired_by_action`; `before`/`after` danach gefüllt | Plan C2 Z. 328–332; TODO.md:22–32 |
| B1.10 | Spuren lesen | Entitäten, Audit (Zustandswechsel, EXECUTING im Sicherheitsring), Zeitreise, Dienst-PID | HA / Ziel-AP | L | alles schlüssig; kein weiterer Vorschlag | Plan C2 Z. 328–332, Z. 1214; docs/self-healing.md 18.7 |
| B1.11 | Gegenprobe Wartung | Ziel-AP im Modus „Freigabe“; Schalter „Wartungsmodus“ in HA an, dann Route `facts` lesen (`preflight_blocking`). Mit offenem Vorschlag zusätzlich `blocked_by` und die Vorabprüfung ansehen. Im Modus „Beobachten“ nennt `preflight_blocking` die Wartung nicht. Rückweg: Schalter aus | HA | V, braucht Freigabe des Inhabers | gesperrt mit `in_maintenance` | Plan C2 Z. 337; docs/self-healing.md 18.3 (`blocked_by`) |
| B1.12 | Stiller Klick | während `preflight` auf „Freigeben und ausführen“ klicken, falls erreichbar | Browser | L (nichts wird gesendet) | Knopf nicht erreichbar, oder Hinweis `not_sent_changed` | TODO.md:58–69 |

### B2 – Gateway

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| B2.1 | Gateway sperrt | Route `facts` für `openwrt` lesen | HA | L | `service_dependant_routers` unbekannt (steht nicht in `preflight_blocking`, berichtigt am 2026-12-27); kein freigabefähiger Vorschlag | docs/self-healing.md 18.8; Plan C2 Z. 498–499, Z. 543 |
| B2.2 | Gateway bleibt auf Observe | Tab ansehen | HA | L | Gateway „Beobachten“ | Plan C2 Z. 340–341 |

Ein echter dnsmasq-Neustart am Gateway gehört **nicht** zu dieser Abnahme. Das Gateway ist laut
Plan „getrennt abzunehmen oder bleibt auf Observe“ (Plan C2 Z. 340–341). Ein Neustart dort trifft
DNS und DHCP der ganzen Flotte (Plan C2 Z. 1050, Z. 1105).

### B3 – Abschluss

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| B3.1 | Ziel-AP zurück auf Observe | Tab → Modus „Beobachten“ | HA | V, braucht Freigabe des Inhabers | Modus `observe` | Plan C2 Z. 338 |
| B3.2 | Build zurücktauschen | 1.59.10 per HACS wieder einspielen, HA neu starten (vorher 0.1 prüfen) | HA | V, braucht Freigabe des Inhabers | 0.4 zeigt 1.59.10; A6 und A19 wieder wie in Teil A | Plan C2 Z. 338–339 |
| B3.3 | Ergebnis festhalten | Status-Kopf und „Prüfprotokoll“ des Plans C2 und docs/self-healing.md 18.6 ergänzen | Repo | V (Doku, eigener PR) | siehe unten | Plan C2 Z. 1287ff.; docs/self-healing.md 18.6 |
| B3.4 | Entscheidung über den Riegel | Inhaber entscheidet. Erst danach ein eigener PR „Riegel öffnen“ und ein Release | – | I | Freigabe wörtlich zitiert | Plan C2 Z. 277–281, Z. 340; docs/self-healing.md 18.4 |

**Was für „Abnahme bestanden“ festgehalten werden muss** (Plan C2 Z. 277–281, 323–341;
docs/self-healing.md 18.6 „Nicht belegt“):

- Datum, Build (Commit des Abnahme-Builds), Ziel-AP als Profilname.
- Ergebnis jedes Schritts B1.3 bis B1.12 mit HTTP-Status bzw. Zustand.
- Reaktion der Integration: Nachprüfung, Endzustand, Entitäten, Audit (bisher „nicht belegt“,
  18.6).
- Durchlauf über das Panel: Vorabprüfung, Freigabe, Ausführung (bisher „nicht belegt“, 18.6).
- Gateway: Ergebnis von B2 und der Satz „Gateway bleibt auf Observe“ oder eine eigene Abnahme.
- Rückbau B3.1 und B3.2 erledigt.
- Die Antwort des Inhabers zum Riegel, wörtlich.

---

## Teil C – optional, getrennt

| Nr | Was | Wie | Gerät | Art | Erwartet | Quelle |
|---|---|---|---|---|---|---|
| C1 | LLM-Konnektor ist an | Am Gateway ist `llm_connector_enabled` bereits an, und das ist gewollt (Inhaber am 2026-12-21: „Ja, gewollt“). Nur ansehen, nichts schalten | HA | L | Option an; API unter `/api/mcp/openwrt_router` | TODO.md:81–83; docs/plans/2026-12-07-llm-connector-v1.md; Prüfergebnis Teil A, Auffälligkeit 2 |
| C2 | Echter MCP-Client | Inhaber verbindet Claude Desktop oder Claude Code als eigener Admin mit `/api/mcp/openwrt_router` (Anmeldung durch ihn) | Client-Rechner | I | alle sieben Werkzeuge antworten; keine MAC im Klartext | TODO.md:81–83 |
| C3 | Hinweis bei offenem `/api/mcp` | Einstellungen → Reparaturen | HA | L | Reparaturhinweis `llm_connector_mcp_exposure`, wenn `/api/mcp` alles freigibt | TODO.md:82–83 |
| C4 | Audit-Zähler | Diagnose bzw. Audit des Konnektors | HA | L | Zähler je Stunde steigen mit den Aufrufen | TODO.md:83 |
| C5 | Switch V1: eine Runde `fdb` | Diagnose-Download des Switch-Eintrags, Block `fdb` | HA | L | 3 Seiten, Zeilenzahl plausibel, Uplink = Port 2 gemessen, Konflikt nur bei echtem Widerspruch | docs/plans/2026-12-04-switch-port-assignment.md:309 |
| C6 | Switch V2: 24 h Betrieb | nach 24 h `sysUpTime`, `poll_duration`, Fehlerart `fdb` ansehen | HA | L | `sysUpTime` steigt durchgehend, keine Zeitüberschreitung | docs/plans/2026-12-04-switch-port-assignment.md:310 |
| C7 | Switch V3: Endgeräte | Switch-Karte im Panel, Port 4, 10, 11 | Browser | L | Port 4 zeigt genau ein bekanntes Gerät, 10/11 ihre Geräte | docs/plans/2026-12-04-switch-port-assignment.md:311 |
| C8 | Switch V4: Router direkt am Port | Inhaber steckt selbst einen AP an einen freien Port. Rückweg: Kabel zurück | Switch / AP | I + V, braucht Freigabe des Inhabers | Router-Kante am richtigen Port; sonst bleibt der Fall eine benannte Lücke | docs/plans/2026-12-04-switch-port-assignment.md:312 |

---

## Übersicht

| Teil | Schritte | nur lesen | verändernd | macht der Inhaber selbst | gestrichen |
|---|---|---|---|---|---|
| 0 Vorbedingungen | 6 | 3 (0.1, 0.4, 0.6) | 2 (0.2, 0.5) | 1 (0.3) | 0 |
| A Nach-Update 1.59.10 | 19 | 18 | 0 | 0 | 1 (A15) |
| B Self-Healing-Abnahme | 25 | 9 (B0.1, B0.5, B0.7, B1.4, B1.9, B1.10, B1.12, B2.1, B2.2) | 12 (B0.2, B0.3, B0.4 falls nötig, B1.1, B1.2, B1.3, B1.5, B1.8, B1.11, B3.1, B3.2, B3.3) | 4 (B0.6, B1.6, B1.7, B3.4) | 0 |
| C optional | 8 | 6 (C1, C3–C7) | 0 | 2 (C2, C8) | 0 |
| **Summe** | **58** | **36** | **14** | **7** | **1** |

Ergebnis Teil 0 und A am 2026-12-21 (25 Schritte, Endstand): 19 bestanden, 2 teilweise belegt,
0 nicht bestanden, 1 offen beim Inhaber, 2 übersprungen, 1 gestrichen (siehe Status).

B1.6 und B1.7 sind Inhaber-Schritte, die zusätzlich etwas ändern (Token oder Testnutzer). C8
ebenso (Kabel). B1.5 ist als verändernd gezählt, wird aber vom Server abgewiesen. Maßgeblich ist
die Spalte „Art“ je Schritt.

**Nur der Inhaber:** Druckerkonfiguration sichern (0.3), Admin-Anmeldung (B0.6),
Long-Lived-Token anlegen und löschen (B1.6), Anmeldung als Nicht-Admin (B1.7), Entscheidung über
den Riegel (B3.4), Anmeldung des MCP-Clients (C2), Kabel stecken (C8).

## Offen bzw. unklar

- A15 ist gestrichen. Der Audit-Weg wird in Teil B belegt (B1.10).
- Die Checklisten in den Release-PRs (TODO.md nennt sie mehrfach) sind nicht eingelesen; diese
  Liste stützt sich nur auf Dateien im Repo.
- Weg A im Plan (Z. 309–317, `dnsmasq stop`) widerspricht Z. 432–437 und Z. 539–540. Diese
  Liste folgt Z. 432–437 (`kill -9`). Der Plan ist seit dem 2026-12-27 berichtigt.
- Plan Z. 290–292 verlangt noch einen aktiven DHCP-Pool am Ziel. Seit C2-I gilt das nicht mehr
  (docs/self-healing.md 18.5). Diese Liste verlangt keinen Pool.
- Änderungsprotokoll geklärt: `~/aenderungsprotokoll-ha-openwrt.md`.
- aP7 hat noch kein Profil im Werkzeug „openwrt-diagnose“ und kein SSH-Profil in dieser
  Liste. Ob aP7 als Ziel-AP in B0.7 in Frage kommt, ist nicht geprüft.
- Nach dem Browser-Durchlauf weiter unbewiesen (Gegenprüfung, Abschnitt 6):
  - A13b: echtes Handy (Safari/Chrome mobil), Companion-App, Router-Karte mit dem Finger ziehen,
    Safe-Area, Leistung am Gerät.
  - A13a: ob man am echten Handy erkennt, dass die untere Leiste weiterscrollt, und ob der
    Inhaber 8 sichtbare Einträge annimmt (Abhilfe in PR #158).
  - A16a: die Zeile „WLAN-Clients am Gateway a → b“ bei verschiedenen Zahlen und der Fall eines
    Clients, der vom Gateway an einen AP wechselt (bekannte Grenze, TODO.md:194–196).
  - A17: die vollständige Zahl der Vorfälle seit dem Update (200 von 369 gelesen, 57 ist eine
    Untergrenze).
  - A11: eine Switch-Kante „gemessen“ statt „abgeleitet“ (beides erlaubt, heute nur abgeleitet).
  - A12: das Blinken der LED bei wechselndem Verkehr (belegt ist nur `act`).
  - A19: der Inhalt von `ip_bans.yaml` (nicht lesbar; abgedeckt über Log und Code).
  - Die Knopfzählung „52 × Details anzeigen“ bei 51 Datensätzen: Code und Route liefern 51,
    die Zählung im Tab ist nicht wiederholt.
