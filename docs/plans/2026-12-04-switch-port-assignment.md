# Plan: Automatische Port-Belegung des TL-SG3424 aus seiner privaten MAC-Tabelle

<!-- Keine IPs, MACs, Hostnamen echter Geräte, keine Community. Nur Formen und Anzahlen. -->

## Status

- **Stand:** 2026-12-04 · **Phase:** ausgeliefert in 1.57.0 (P0–P7); Hardware-Abnahme V1–V4 am echten Switch weiterhin offen
- **Branch/PR:** `feature/switch-port-assignment` (ein PR mit allen Paketen) · Basis: `origin/main` @ df865a5 (v1.56.0). Alle Zeilenangaben beziehen sich auf diesen Stand.
- **Erledigt:** Messung (Abschnitt 3); F1–F6 entschieden (F1 Seiten ≤ 32 Zeilen, F2 Schalter an, F3 nur Info, F4 keine neuen Entitäten, F5 „gemessen, bestätigt Eintragung“); P0–P7 mit Tests
- **Offen:** Hardware-Abnahme V1–V4 (Abschnitt 12), Release 1.57.0 ausgeliefert
- **1.57.1 (Bugfix, Branch `fix/fdb-unordered-walk`):** Abnahme am echten Switch 2026-12-05 ergab `fdb` dauerhaft `failed`, weil der Switch die Spalte nicht in OID-Reihenfolge liefert (Nachtrag in 3.2). Fortschritt = OID in dieser Runde noch nicht gelesen; neues Diagnosefeld `last_failure` (Vertrag in Abschnitt 8 und in 7.12 von `docs/plans/2026-11-30-managed-switch.md`). Grenzen aus 5.2 unverändert. Erneute Abnahme am echten Switch offen.
- **Abweichungen:** siehe PR-Text (bekannte Geräte = vorhandene Client-Knoten, also WLAN-Clients); 5.2 nennt jetzt die tatsächliche Grenze am Spaltenende (bis zu 10 Objekte, ≤ 32 je Seite)

Kennzeichnung: **verifiziert** = im Code von main, in einer Messung oder in den Rohdaten gesehen; **Annahme** = noch nicht belegt; **Vorschlag** = Entwurf zur Entscheidung; **entschieden (Planer)** = kleine Entscheidung dieses Plans, im Review änderbar.

Vorgänger: `docs/plans/2026-11-30-managed-switch.md` (Vertrag 7.2–7.11) und `docs/plans/2026-12-01-switch-warnungen.md` Abschnitt 7 (Skizze „Teil C“). Dieser Plan ersetzt die Skizze; wo er abweicht, gilt er.

---

## 1. Problem und Zielverhalten

Heute trägt der Besitzer in den Switch-Optionen („Port-Belegung“, `README.md:136–139`) von Hand ein, welcher Router an welchem Switch-Port steckt und an welchem Gateway-Port der Switch hängt. Der TL-SG3424 kennt kein LLDP und liefert über die Standard-MIBs keine MAC-Tabelle. Er hat aber eine private MAC-Tabelle, die per SNMP lesbar ist (Abschnitt 3).

Nach diesem Vorhaben:

- Die Integration liest die private MAC-Tabelle in kleinen Stücken, nur lesend und nach den Regeln für private Abfragen.
- Sie erkennt den **Uplink-Port** des Switches (Richtung Gateway). An ihm stehen viele MACs, beim Besitzer heute alle sechs Router. Der Uplink zählt **nie** als Router-Port.
- Ein Router, dessen MACs nur an **einem** anderen Port stehen, wird „gemessen hinter Port n“ gezeichnet (`provenance: "observed"`).
- Ein bekanntes Endgerät (MAC aus DHCP-Leases oder WLAN-Clientliste) an einem Nicht-Uplink-Port erscheint als Information an diesem Port.
- Die Eintragung des Besitzers behält **Vorrang**. Widerspricht die Messung ihr, bleibt die eingetragene Kante stehen und bekommt einen Konflikt (`attributes.conflict`, wie heute).
- Fehlt die Messung oder ist sie unklar, bleibt alles wie heute (Wahrheit oder unbekannt).

Fehlerfall: Eine fehlgeschlagene Tabellen-Abfrage macht den Switch **nicht** „nicht erreichbar“, ändert Link und Raten nicht und wird wie die anderen privaten Abfragen zurückgestellt. Startet der Switch nach einer gescheiterten Tabellen-Abfrage neu, wird diese Abfrageart bis zum Neuladen abgeschaltet (bestehender Absturzschutz).

**Nicht-Ziele:**
- Kein SNMP SET, nie. `tpl2BridgeManageDynStatus` ist laut MIB schreibbar (ein SET würde vermutlich den Eintrag löschen); der Client kann ohnehin nur GET/GETBULK kodieren (`snmp_api.py:260`).
- Die Integration schreibt die Optionen **nie** selbst. Eine gemessene Belegung wird angezeigt, nicht in `switch_port_map` übernommen. **entschieden (Planer)**
- Keine Auswertung der Tabelle für andere Switch-Modelle (BRIDGE-/Q-BRIDGE-MIB bleibt „Später L2“).
- Keine neuen Client-Knoten und keine verschobenen Client-Kanten in der Topologie (F3).
- Keine Mehrfach-Switch-Kaskaden (Switch hinter Switch) mit gemessener Belegung; siehe Regel 6.6.

## 2. Akzeptanzkriterien

- [ ] **AK1** Für einen Switch mit Profil `tplink_sg3424` (`switch_model.py:149`) liest die Integration nur die Spalte `.2.3.2.2.1.3` (Port) der MAC-Tabelle, und zwar mit GETBULK, einer Spalte je Anfrage, max-repetitions ≤ 10, 0,1 s Pause vor jeder Anfrage und **≤ 32 Zeilen je Abfrage**. Eine Abfrage dauert ≤ 10 s. Ein Test zählt Anfragen, Wiederholungen und Zeilen am Simulator.
- [ ] **AK2** Eine Tabellen-Runde (Generation) setzt sich aus Seiten zu je ≤ 32 Zeilen zusammen und gilt nur als vollständig, wenn die letzte Seite das Spaltenende erreicht hat, höchstens 8 Seiten (256 Zeilen) gebraucht wurden und die Runde nach ≤ 600 s fertig war. Sonst gibt es **keine** gemessene Zuordnung.
- [ ] **AK3** Uplink-Port: eingetragen (`switch_port_map[<Gateway-Eintrag>]`) vor gemessen (Port, an dem MACs des Gateways stehen, über alle VLANs genau einer). Eingetragen ≠ gemessen → Konflikt `uplink_port_differs`, die Eintragung gilt. Weder noch → keine gemessene Router-Zuordnung.
- [ ] **AK4** Ein Router bekommt eine gemessene Kante Switch → Router nur, wenn alle Tabellen-Einträge seiner MACs an genau einem Port n stehen und n nicht der Uplink ist. Mit den gemessenen Daten des Besitzers (alle Router am Uplink) entsteht **keine** gemessene Router-Kante.
- [ ] **AK5** Die Zusammenführung mit der Eintragung folgt der Tabelle in 6.5. Die Eintragung wird nie verworfen; jeder Widerspruch steht in `attributes.conflict`.
- [ ] **AK6** Ein bekanntes Endgerät an einem Nicht-Uplink-Port steht im Port-Attribut `clients` (Knoten-IDs `client:<mac>`, die es in der Topologie schon gibt); unbekannte MACs nur als Anzahl. Endgeräte eines Routers, der am selben Port gemessen ist, zählen nicht als Endgeräte des Ports.
- [ ] **AK7** Kein Client-MAC landet in `coordinator.data`, in der Diagnose, im Log oder in einem Ereignis. Die Diagnose zeigt nur Anzahlen je Port, Stand und Status. Ein Test prüft, dass die Diagnose kein MAC-Muster enthält.
- [ ] **AK8** Keine neue unique_id (F4). `tests/test_unique_ids_snapshot_v1494.py` (130) und `tests/test_unique_ids_snapshot_switch_v1540.py` (322) bleiben unverändert und grün.
- [ ] **AK9** Ohne Switch-Eintrag ist der Mesh-Snapshot byte-gleich zu `tests/fixtures/mesh_no_switch_golden_v1540.json`. Ohne lesbare MAC-Tabelle ist der Topologie-Ausgang mit Switch gleich dem heutigen (Test gegen die bestehenden Szenarien von `tests/test_switch_panel_fixture_v1540.py`).
- [ ] **AK10** Das Panel zeigt eine gemessene Kante durchgezogen mit „gemessen“, eine bestätigte Eintragung als „gemessen, bestätigt Eintragung“, den Uplink-Port markiert und Konflikte mit „!“. `_PANEL_VERSION` hat einen nie ausgelieferten Wert.
- [ ] **AK11** Last: im Mittel ≤ 0,05 zusätzliche Anfragen/s; der bestehende Zeitplan (`loop_state` vor `protection`, höchstens eine private Abfrage je Aktualisierung, mindestens 15 s Restfrist) gilt auch für die Tabelle.

## 3. Messung am echten Switch (2026-12-04, nur lesend, verifiziert)

Ablauf: eigenes Skript im Scratchpad, nicht im Repo. Community aus der Datei in eine Variable gelesen, nie ausgegeben. Nur GET, GETNEXT, GETBULK (andere PDU-Typen im Skript nicht kodierbar). Eine Spalte je GETBULK, max-repetitions ≤ 10, 0,1 s Pause vor jeder Anfrage, ≤ 32 Zeilen je Abfrage, jede Abfrage < 1 s. Kein Walk über den privaten Zweig. Ausgegeben wurden nur Formen und Anzahlen.

### 3.1 Gerät

- `sysObjectID` = `1.3.6.1.4.1.11863.1.1.3`, Firmware (`.1.1.1.6.0`) = `1.10.3 Build 20130609 Rel.39550`.
- Aging-Zeit `1.3.6.1.4.1.11863.1.1.3.2.3.2.1.0` = **300** (INTEGER, Sekunden).

### 3.2 Tabelle (Basis `1.3.6.1.4.1.11863.1.1.3.2.3.2.2.1`)

Index: **7 Teile** = 6 MAC-Bytes + VLAN-ID. Die Spaltennamen stammen aus `TPLINK-L2BRIDGE-MIB` (`tpl2BridgeManageDynAddrCtrlEntry`, dort im neueren Produktbaum `1.3.6.1.4.1.11863.6.10.1.2.2.1` mit denselben Unternummern; laut Observium-MIB-Browser). Dass die alte Firmware dieselbe Bedeutung hat, ist **Annahme**, gestützt durch die Werte unten.

| OID (relativ zur Basis) | Name (MIB) | gemessener Typ und Form |
|---|---|---|
| `.1.<mac6>.<vlan>` | `DynMac` | OCTET STRING, 6 Byte, binär; gleich den 6 MAC-Teilen des Index (78/78 Zeilen, geprüft an den Rohdaten vom 2026-12-01) |
| `.2.<mac6>.<vlan>` | `DynVlanId` | INTEGER; gleich dem 7. Index-Teil (78/78) |
| `.3.<mac6>.<vlan>` | `DynPort` | OCTET STRING, Text der Form `PORTn` (78/78; keine andere Form gesehen, kein LAG) |
| `.4.<mac6>.<vlan>` | `DynAgeStatus` | INTEGER, überall 1 |
| `.5.<mac6>.<vlan>` | `DynStatus` | INTEGER, überall 1; in der MIB **schreibbar**, wird nie geschrieben |

- **Reihenfolge (Nachtrag 1.57.1, verifiziert am echten Switch 2026-12-05):** Der Switch gibt die Zeilen der Spalte `.3` **nicht** in lexikografisch aufsteigender OID-Reihenfolge aus. Ein echter Walk vom 2026-12-01 hat 78 Zeilen, keine doppelt, und erreicht das Spaltenende, springt aber rund 40-mal zurück, das erste Mal schon zwischen Zeile 2 und 3. GETNEXT/GETBULK ab der zuletzt gelieferten OID liefert die nächste Zeile in der internen Reihenfolge des Switches. 1.57.0 hat jeden Rücksprung als „kommt nicht voran“ gewertet, deshalb stand der Block `fdb` dauerhaft auf `failed`. Seit 1.57.1 zählt eine Zeile als Fortschritt, wenn ihre OID in dieser Runde noch nicht gelesen wurde; eine schon gelesene OID beendet die Runde ohne Ergebnis (`last_failure: "not_advancing"`); das Spaltenende ist die erste OID außerhalb der Spalte oder `endOfMibView`, egal an welcher Stelle der OID-Ordnung. Simulator: Varianten `unordered` und `unordered_loop`.
- Keine Spalte `.6`: GETNEXT auf `<Basis>.6` liefert `1.3.6.1.4.1.11863.1.1.3.3.1.1.1.1.1.1`, also den nächsten Zweig.
- Unter `.2.3` gibt es laut Rohdaten vom 2026-12-01 nur Aging und diese Tabelle (keine statische Tabelle mit Einträgen).
- Gebraucht wird **nur Spalte `.3`**: MAC und VLAN stehen im Index. **entschieden (Planer)**

### 3.3 Größe, Verteilung, Dauer

Zwei vollständige Runden über Spalte `.3`, 60 s auseinander, jeweils in Seiten zu ≤ 32 Zeilen mit 5 s Pause zwischen den Seiten:

| Messwert | Runde 1 | Runde 2 |
|---|---|---|
| Zeilen | 78 | 78 |
| verschiedene MACs | 75 | 75 |
| MACs in zwei VLANs (gleicher Port) | 3 | 3 |
| MACs an zwei Ports | 0 | 0 |
| lokal administrierte MACs (z. B. zufällige Client-MACs) | 5 | 5 |
| Zeilen je Port | Port 2: 66 · Port 11: 4 · Port 10: 3 · Ports 4, 8, 9, 13, 14: je 1 | gleich |
| Zeilen je VLAN | 1: 1 · 10: 72 · 20: 1 · 30: 3 · 40: 1 | gleich |
| Seiten / Anfragen | 3 Seiten (32 + 32 + 14), 10 GETBULK | gleich |
| Dauer je Seite | 0,41 s (32 Zeilen, 4 Anfragen, davon 0,4 s Pausen) · 0,21 s (14 Zeilen, 2 Anfragen) | gleich |

- Antwortzeit des Switches ≈ 3 ms je Anfrage (Seite minus Pausen). Eine volle Runde kostet ≈ 1 s reine Abfragezeit.
- Gesamt 28 Anfragen, 0 Zeitüberschreitungen. `sysUpTime` stieg in 82,8 s Wanduhr um 82,8 s: **kein Neustart**.
- Rohdaten vom 2026-12-01 (ganzer privater Baum): ebenfalls 78 Zeilen, damals Port 2: 67. Die Größe schwankt also wenig.
- Port 2 ist der Uplink zum Gateway (Konsole 2026-12-01, Notiz des Besitzers). Dass alle sechs Router-MACs dort stehen, habe ich **nicht** selbst gegen die Router-MACs abgeglichen (Router und HA nicht angefasst); belegt ist es durch die Konsolen-Lesung vom 2026-12-01.

## 4. Befunde im Code (verifiziert, main @ df865a5)

- `snmp_api.py:186–260`: private Abfragen. Feste Spaltenliste je Art (`PRIVATE_COLUMNS`), `PRIVATE_MAX_REPETITIONS = 10`, `PRIVATE_PAUSE_S = 0.1`, Zeilenkappe je Spalte = gemessene Tabellengröße (`PRIVATE_PORT_ROWS = 24`, `PRIVATE_DOS_ROWS = 8`). Nur GET/GETBULK kodierbar (`_ENCODABLE_PDUS`, `:260`).
- `snmp_api.py:904` `async_poll_private(kind)`: walkt jede Spalte **vom Spaltenanfang** (`_async_walk_columns`, `:1047`). Es gibt keinen Weg, an einem Cursor weiterzulesen. `_rows_by_index` (`:1343`) nimmt nur einen **einteiligen** Index an; die 7-teiligen Zeilen der MAC-Tabelle würden still verworfen.
- `switch_coordinator.py:139–147`: `PRIVATE_ORDER = (loop_state, protection)`, Intervalle 120/600 s, `PRIVATE_DEADLINE_S = 10`, `PRIVATE_MIN_REMAINING_S = 15`, Rückzug bis 3600 s. `:333` `_async_private_step` führt höchstens eine fällige Art je Aktualisierung aus, nicht in der ersten. `:416` Absturzschutz (verdächtig nach Fehler, abgeschaltet bei Neustart).
- `switch_model.py:149` `PRIVATE_PROFILES` (nur der TL-SG3424). `:836` `_port_numbers()` bildet Portnummer → ifIndex über den Portnamen (`switch_protection.port_number`, `:110`; `port_map`, `:118`, mehrdeutige Nummern fallen weg). Genau das braucht `PORTn` → ifIndex.
- `topology_switch.py:42–52`: Methoden `fdb`, `arp_port`, `manual`, `gateway_port_shared`, `lldp_via_switch`; Konfliktgründe `port_down_router_online`, `speed_mismatch`, `gateway_port_differs`, `router_has_other_uplink`, `replaces_observed_uplink`. `:463` `build_switch_topology`: Schritt 2 (eingetragene Router, `:594–653`) ersetzt Gateway-/vermutete Kanten und sammelt Konflikte; Schritt 3 (vermutete Router hinter dem Anker, `:655–675`). Eine gemessene Router-Kante passt als neuer Schritt zwischen 2 und 3.
- `topology_switch.py:257` `_parse_port_map` und `:308` `_parse_switches`: ein Router auf zwei Switches eingetragen → auf beiden ignoriert (außer Gateway).
- `topology_mesh.py:357` `_build_known_router_index`: je Router alle MACs (LAN-MAC, Schnittstellen-MACs, BSSIDs, STA-MACs) → Quelle der Router-MACs. `:1366` `_switch_inputs` baut die Switch-Eingaben aus `coordinator.data`; `:1788` ruft `build_switch_topology` auf, mit dem ersten Gateway aus `_ordered_gateways`.
- `topology_diagnostic.py:517`: Client-Knoten heißen `client:<mac>` (aus DHCP-Leases und WLAN-Clients der Router); Kanten `has_client` (`topology_mesh.py:1852`).
- `diagnostics.py:792` `_SWITCH_REDACT_KEYS`; die Switch-Diagnose gibt `coordinator.data` geschwärzt aus (`:808`). Was nicht in `data` steht, landet nicht in der Diagnose.
- `config_flow.py:846` Switch-Optionsmenü `switch`, `connection`, `ports`; `:849` `async_step_ports`.
- Frontend `frontend/topology/src/switch/switchModel.ts:43` kennt `observed` schon; `:185` `uplinkRank` bevorzugt nur `configured`-Kanten eines verwalteten Switches. `:261` Text „gemessen“ existiert.
- `topology_panel.py:73` `_PANEL_VERSION = "20261201-devsvg1"`.
- `README.md:139` und `docs/managed-switch.md:201/218` sagen „private Tabelle wird noch nicht ausgewertet“ bzw. „L3 später“.

## 5. Abfrage: Seiten über mehrere Aktualisierungen (Empfehlung zu F1)

### 5.1 Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| **A. Seiten zu ≤ 32 Zeilen, eine Seite je Aktualisierung (alle 30 s), Cursor dazwischen** | Regeln für private Abfragen bleiben **unverändert** (≤ 32 Zeilen, ≤ 10 s); jede Abfrage ≈ 0,4 s; genau so gemessen (3.3) | Eine Runde braucht bei 78 Zeilen 3 Aktualisierungen (≈ 60–90 s); Einträge, die sich während der Runde ändern, können fehlen oder doppelt sein (Regel 6.2 fängt das ab); Cursor-Zustand im Coordinator |
| B. Ganze Tabelle in einer Abfrage, Kappe 256 Zeilen | Einfacher, Runde in sich stimmig, ≈ 1 s | **Ausnahme** von „≤ 32 Zeilen je Spalte“; braucht ausdrückliche Freigabe |
| C. Nur die ersten 32 Zeilen lesen | Kein neuer Zustand | Unbrauchbar: bei 78 Zeilen fehlen die meisten Ports |

**Empfehlung: A.** Sie hält die bestehenden Regeln ein, die Last ist gemessen klein, und die Ungenauigkeit durch Seiten ist bei 300 s Aging-Zeit unerheblich.

### 5.2 Regeln der Abfrageart `fdb` (Option A)

- Neue Abfrageart `fdb` neben `loop_state` und `protection`, nur mit Profil `tplink_sg3424`.
- Eine Seite = eine Abfrage: GETBULK nur auf Spalte `.3`, max-repetitions 10, 10, 10, 2 (≤ 32 Objekte), 0,1 s Pause vor jeder Anfrage, Frist 10 s (`PRIVATE_DEADLINE_S`). Eine Seite liest bis zu 10 Objekte hinter dem Spaltenende (eine ganze Anfrage, wenn die Spalte genau an einer Anfragegrenze endet), insgesamt ≤ 32 je Seite; diese Objekte beenden die Seite und werden nicht übernommen. (Die anderen privaten Walks lesen höchstens ein Objekt hinter dem Spaltenende, weil ihre Zeilenzahl bekannt ist; die Größe der MAC-Tabelle ist es nicht.)
- Cursor: die OID der letzten gelesenen Zeile. Der Client prüft, dass der Cursor in Spalte `.3` liegt (sonst `ValueError`): ein Fehler im Aufrufer kann keinen Walk woanders starten. **entschieden (Planer)**
- Runde: beginnt alle **300 s** (= Aging-Zeit) mit Cursor = Spaltenanfang. Die Folgeseiten laufen in den nächsten Aktualisierungen; die Reihenfolge der Arten wird `loop_state` → `protection` → `fdb`, höchstens eine je Aktualisierung (bestehende Regel).
- Grenzen einer Runde: höchstens **8 Seiten (256 Zeilen)** und **600 s** vom Beginn bis zum Ende. Darüber: Runde verworfen, Status `too_large` bzw. `too_slow`, keine gemessene Zuordnung. **entschieden (Planer)**: 256 = mehr als das Dreifache der gemessenen 78; die Kapazität des Switches ist größer, aber ein Heimnetz mit > 256 gelernten MACs ist nicht der Fall dieses Besitzers.
- Fehler einer Seite (keine Antwort, kaputte Antwort, Frist): die laufende Runde wird verworfen, die letzte vollständige Runde bleibt (Haltezeit 6.4), Rückzug und Absturzschutz wie bei den anderen Arten.
- Leere Spalte (erste Seite liest kein Objekt der Spalte): vollständige Runde mit 0 Zeilen, Status `ok`. Daraus folgt keine Zuordnung (kein Uplink). `unsupported` gibt es für `fdb` nicht. **entschieden (Planer)**
- Last: 10 Anfragen je 300 s ≈ 0,033 Anfragen/s zusätzlich (heute ≈ 0,37/s).

## 6. Auswertung (rein, ohne I/O)

### 6.1 Zeilen lesen

- Index: genau 7 Teile, MAC-Bytes 0–255, VLAN 1–4094; sonst Zeile verworfen.
- Wert: nur OCTET STRING der Form `^PORT(\d{1,2})$` (Groß-/Kleinschreibung egal, Leerzeichen am Rand entfernt) → Portnummer → ifIndex über `_port_numbers()`. Andere Form (LAG, leer, unbekannt) oder eine Nummer ohne ifIndex → Zeile ignoriert und als `unmapped` gezählt.
- MAC normalisiert wie überall (`aa:bb:cc:dd:ee:ff`).

### 6.2 Runde zusammensetzen

- Ergebnis je Runde: `{mac: if_index}` plus Anzahlen je Port und `unmapped`.
- Eine MAC an **zwei Ports** in derselben Runde (z. B. während des Umsteckens zwischen zwei Seiten): diese MAC fällt für diese Runde weg (Anzahl `ambiguous`).
- Eine MAC in mehreren VLANs am selben Port zählt als eine MAC (gemessen: 3 solche).

### 6.3 Uplink-Port erkennen

Rangfolge:

1. **Eingetragen:** `switch_port_map[<Gateway-Eintrag>]` (Vertrag 7.2: der Gateway nennt dort den Switch-Port Richtung Gateway).
2. **Gemessen:** die Ports, an denen eine MAC des Gateways steht (MACs aus `_build_known_router_index`). Genau ein Port → Uplink. Mehrere Ports → kein gemessener Uplink, Hinweis `uplink_ambiguous`.
3. Sonst: Uplink unbekannt → **keine** gemessene Router-Zuordnung; Endgeräte nur eingeschränkt (Regel am Ende von 6.5).

„Port mit den meisten MACs“ (gemessen 66/78 auf Port 2) wird **nur als Diagnose-Hinweis** gezeigt (`busiest_if_index`), nie als Uplink verwendet: ein unverwalteter Switch oder ein AP mit vielen WLAN-Clients an einem anderen Port kann mehr MACs haben. **entschieden (Planer)**

Eingetragen ≠ gemessen → Konflikt `uplink_port_differs` {`observed`, `configured`} an der Kante Gateway → Switch; die Eintragung gilt. Ist nichts eingetragen und der Uplink gemessen, bekommt die Kante Gateway → Switch `switch_port` = gemessener Uplink (heute `None`). Die Herkunft dieser Kante (Anker am Gateway, `fdb`/`arp_port`/`manual`) ändert sich dadurch nicht; neu ist das Attribut `switch_port_provenance: "observed" | "configured" | None`. **entschieden (Planer)**

### 6.4 Haltezeit

Die letzte vollständige Runde gilt bis **600 s** nach ihrem Ende (zwei Runden-Intervalle). Danach ist die Messung unbekannt und die Topologie fällt auf den heutigen Stand zurück (eingetragen/vermutet). Ruhige Router fallen so nicht nach einer Runde heraus. **entschieden (Planer)**

### 6.5 Router und Endgeräte zuordnen

**Router R** (alle MACs aus `_build_known_router_index`):

| Wo stehen R's MACs in der Runde? | Ergebnis |
|---|---|
| nirgends | nichts gemessen |
| nur am Uplink | „hinter dem Gateway“ — keine Switch-Kante (gemessener Fall des Besitzers für alle sechs Router) |
| nur an Port n ≠ Uplink | R gemessen hinter Port n |
| an n und am Uplink, oder an zwei Nicht-Uplink-Ports | unklar → nichts gemessen, Hinweis `router_ambiguous` |
| Uplink unbekannt | nichts gemessen |

**Mehrere Router an einem Port** (AP hinter AP, oder unverwalteter Switch dazwischen): Nur der Router bekommt die Port-Kante, der in der Topologie keinen Uplink von einem anderen Router dieses Ports hat (der „oberste“). Die anderen behalten ihre Kante zum obersten. Gibt es keinen eindeutigen obersten → keine Kante, Hinweis `shared_port`. Wortlaut im Panel: „hinter Port 8“, nie „an Port 8“ (Vertrag 7.4).

**Endgerät** = Client-Knoten `client:<mac>` der Topologie (aus DHCP-Leases und WLAN-Clients der Router), dessen MAC an Port n ≠ Uplink steht:
- steht im Port-Attribut `clients` (sortierte Knoten-IDs);
- **nicht**, wenn der Client über `has_client` an einem Router hängt, der an demselben Port gemessen oder eingetragen ist (er gehört zu diesem Router);
- MACs an Port n, die weder Router noch bekannter Client sind: nur Anzahl `unknown_mac_count`.
- Ohne bekannten Uplink werden Endgeräte nur an Ports mit genau einer MAC gemeldet (der typische Fall „ein Gerät am Port“, gemessen 5 Ports mit je 1 MAC). **entschieden (Planer)**

### 6.6 Mehrere Switches

Wird ein Router (nicht der Gateway) an Nicht-Uplink-Ports **zweier** verwalteter Switches gemessen, gilt er auf beiden als unklar (wie die Eintragungsregel in `_parse_switches`). **entschieden (Planer)**

### 6.7 Zusammenführung mit der Eintragung

| Eintragung (5b) | Messung | Ergebnis |
|---|---|---|
| Port n | Port n | Kante `observed`, Methode `switch_fdb`, Attribut `configured_matches: true` |
| Port n | Port m ≠ n | Kante bleibt `configured` (Eintragung gewinnt), Konflikt `fdb_port_differs` {`observed`: m, `configured`: n} |
| Port n | nur am Uplink | Kante bleibt `configured`, Konflikt `fdb_seen_at_uplink` {`uplink`: if_index} (R ist nachweislich hinter dem Gateway, nicht an Port n) |
| Port n | nicht gesehen / unklar / unbekannt | wie heute (`configured`) |
| — | Port m | neue Kante `observed`, `switch_port: m`; ersetzt Gateway- und vermutete Kanten wie eine Eintragung (Schritt 2 von `build_switch_topology`), mit denselben Konflikten `replaces_observed_uplink` / `router_has_other_uplink` / `port_down_router_online` / `speed_mismatch` |
| — | — | wie heute |

Neue Methode `switch_fdb`; neue Konfliktgründe `fdb_port_differs`, `fdb_seen_at_uplink`, `uplink_port_differs`. Hinweise (kein Konflikt, nur Diagnose/Port-Attribut): `uplink_ambiguous`, `router_ambiguous`, `shared_port`. Eine gemessene Kante ersetzt **nie** eine eingetragene.

### 6.8 Datenschutz

- Die MAC-Tabelle bleibt im Coordinator **außerhalb** von `coordinator.data` (Zugriff `coordinator.fdb_table()`), damit Diagnose, Entitäten und Fixtures sie nicht sehen. **entschieden (Planer)**
- `data` bekommt nur den Block `fdb` mit Anzahlen (7.12).
- Topologie-Ausgang: nur Router-IDs (sind schon MACs der Router-Knoten) und Client-Knoten-IDs, die es in der Topologie schon gibt. Keine neue MAC.
- Logs: nur Anzahlen, Seiten, Dauer, Status.

## 7. Komponenten und Datenfluss

```mermaid
flowchart LR
  S["TL-SG3424: Spalte .2.3.2.2.1.3"] --> A["snmp_api.async_read_fdb_page(cursor)"]
  A --> C["switch_coordinator: Art fdb, Cursor, Runde"]
  C --> F["switch_fdb.FdbAssembler (rein)"]
  F -->|"fdb_table(): {mac: ifIndex}"| M["topology_mesh._switch_inputs"]
  F -->|"data['fdb']: nur Anzahlen"| D["Diagnose / Panel-Portinfo"]
  R["Router-MACs (_build_known_router_index)"] --> M
  K["Client-Knoten client:<mac>"] --> M
  M --> T["topology_switch.build_switch_topology (rein)"]
  T --> P["Panel: switchModel.ts, SwitchNodeCard"]
```

Betroffene Dateien: `snmp_api.py`, neu `switch_fdb.py`, `switch_model.py`, `switch_coordinator.py`, `topology_switch.py`, `topology_mesh.py`, `config_flow.py` (nur bei F2 = Schalter), `const.py`, `diagnostics.py`, `strings.json`, `translations/en.json`, `translations/de.json`, Frontend `switch/*`, `api.ts`, `topology_panel.py`, Doku.
Poll-Kosten: Switch ≈ 10 GETBULK je 300 s (gemessen ≈ 1 s Abfragezeit je Runde). Router: **keine** neuen Aufrufe. ACL-Änderung: nein.

## 8. Vertrag 7.12 (Paket P0 schreibt ihn in `docs/plans/2026-11-30-managed-switch.md`)

Alles additiv; kein Feld aus 7.3–7.11 ändert seine Bedeutung.

```python
# coordinator.data (7.3) zusätzlich
"fdb": {
    "supported": bool,            # private_profile is not None
    "status": "pending" | "ok" | "failed" | "too_large" | "too_slow" | "suspended" | "off",
    "polled_at": str | None,      # ISO-Ende der letzten vollständigen Runde
    "valid": bool,                # Runde vorhanden und jünger als 600 s
    "rows": int | None,           # Zeilen der Runde
    "macs": int | None,           # verschiedene MACs
    "unmapped": int | None,       # Zeilen ohne gültigen Port
    "ambiguous": int | None,      # MACs an zwei Ports (6.2)
    "pages": int | None,
    "per_port": {str(if_index): int} | None,  # MACs je Port (Schlüssel als Text, JSON)
    "busiest_if_index": int | None,           # nur Hinweis, nie Uplink
    # 1.57.1, additiv: Grund des letzten Fehlschlags, Text ohne MAC; None bis zum ersten Fehlschlag,
    # bleibt nach einer späteren gültigen Runde stehen (es ist der *letzte* Fehlschlag)
    "last_failure": "not_advancing" | "timeout" | "snmp_error" | "bad_page" | "unexpected"
                    | "too_large" | "too_slow" | None,
}
# coordinator.fdb_table() -> Mapping[str, int] | None   (mac -> ifIndex; None = keine gültige Runde)
```

`topology_switch.build_switch_topology` (7.6) bekommt je Switch zusätzlich `"fdb": Mapping[str, int] | None` und auf oberster Ebene `router_macs: Mapping[str, frozenset[str]]` (Router-Knoten-ID → MACs) und `client_parents: Mapping[str, str | None]` (Client-Knoten-ID → Router-Knoten-ID aus `has_client`). Fehlt `fdb` oder ist es `None`, ist der Ausgang gleich dem heutigen.

Ausgang (7.4) zusätzlich:
- Switch-Knoten `attributes.uplink_if_index: int | None`, `attributes.uplink_provenance: "observed" | "configured" | None`, `attributes.fdb_status` (aus `data["fdb"]["status"]`), `attributes.hints: list[{"reason", ...}]` (sortiert, ohne MAC).
- Port `uplink: bool`, `clients: list[str]`, `unknown_mac_count: int | None`, `routers_observed: list[str]`.
- Kante Gateway → Switch `switch_port_provenance`; Kante Switch → Router mit Methode `switch_fdb`, Provenienz `observed`, optional `configured_matches: true`.

## 9. Alternativen zur Uplink-Erkennung (warum nicht anders)

| Option | Verdikt |
|---|---|
| **Gateway-MACs in der Tabelle (gewählt)** | Der Gateway routet, beantwortet DHCP/DNS/ARP; seine LAN-MAC steht praktisch immer in der Tabelle. Belegt: alle Router hinter Port 2. |
| Port mit den meisten MACs | Abgelehnt als Regel (siehe 6.3), nur Hinweis. |
| Switch-MAC in der FDB des Gateways (heutiger Anker) | Liefert den **Gateway**-Port, nicht den Switch-Port. Bleibt für die Kante Gateway → Switch. |
| Geschwindigkeitsvergleich | Nur Plausibilität (heute `speed_mismatch`), kein Nachweis. |

## 10. Risiken und Kompatibilität

- **Absturz der alten Firmware:** private Walks gelten als riskant. Abgefedert: nur eine Spalte, ≤ 32 Zeilen je Abfrage, Pausen, bestehender Absturzschutz. Gemessen: zwei Runden plus der volle Baum am 2026-12-01 ohne Neustart. Rest-Risiko benannt (V2).
- **Topologie-Regression:** neue Kanten ersetzen Gateway-/vermutete Kanten. Abgefedert: ohne gültige Runde identischer Ausgang (AK9), bestehende Golden- und Panel-Fixtures.
- **Falsche Zuordnung durch Seiten:** eine während der Runde umgesteckte MAC fällt weg (6.2); eine verpasste wird in der nächsten Runde gesehen.
- **Router mit mehreren Wegen** (WLAN-Uplink plus Kabel): MACs an zwei Ports → unklar, nichts gemessen.
- **Randomisierte Client-MACs** (gemessen 5 lokal administrierte): nur Anzahl `unknown_mac_count`, falls nicht in DHCP/WLAN bekannt.
- **unique_id/Registry:** keine neuen Entitäten (F4); beide Snapshot-Tests unverändert.
- **Options:** bei F2 = Schalter ein neuer Schlüssel `switch_fdb_enabled` (Standard an), ohne Migration; ein älterer Stand ignoriert ihn. Rückweg: Schalter aus oder Downgrade.
- **HA-Floor, Router-Versionen:** unberührt (keine Router-Aufrufe, kein neues HA-API).

## 11. Arbeitspakete

Jedes Paket ein PR, gestapelt auf `origin/main`, Tests zuerst. Review Pflicht nach P1, P3 und P4 (Risikoauslöser: neue Netzwerkaufrufe im Poll-Pfad, Logik über mehrere Router, Diagnose).

| ID | Rolle | Inhalt | Dateien | Tests (neu) | Hängt ab von | Aufwand | Definition of Done |
|---|---|---|---|---|---|---|---|
| **P0** | Planer/Test | Vertrag 7.12; Simulator-Daten der MAC-Tabelle | `docs/plans/2026-11-30-managed-switch.md` (7.12), `tests/snmp_switch_kit.py` (Variante `tl_sg3424_measured` antwortet `.2.3.2.1.0` und `.2.3.2.2.1.1–5` mit 7-teiligem Index), `tests/fixtures/tl_sg3424_fdb_v1570.json` (78 Zeilen, Verteilung aus 3.3, nur lokal administrierte Ersatz-MACs `02:…`, Gateway-Ersatz-MAC an Port 2) | `tests/test_switch_fdb_fixture_v1570.py`: Zeilen/Port/VLAN-Verteilung = 3.3; jede MAC hat das Local-Bit; keine Community, keine IP | — | S | Kit liefert die Tabelle per GETBULK über Seitengrenzen richtig; Fixture-Test grün |
| **P1** | HA/SNMP | Client: `async_read_fdb_page(cursor)` | `snmp_api.py` (Konstanten `FDB_PORT_COLUMN`, `PRIVATE_FDB_PAGE_ROWS = 32`, Dataclass `SnmpFdbPage(rows, next_cursor, done, stop, requests, varbinds, duration)`, Index-Parser für 7 Teile, Cursor-Prüfung) | `tests/test_snmp_api_fdb_v1570.py`: `test_page_reads_at_most_32_rows`, `test_max_repetitions_le_10_one_column`, `test_pause_before_every_request` (Fake-Uhr), `test_cursor_outside_column_rejected`, `test_resume_from_cursor`, `test_end_of_column_done`, `test_bad_index_dropped`, `test_timeout_raises`, `test_only_get_getbulk_encodable` | P0 | M | Alle Tests grün; `async_poll_private` und seine Budgets unverändert (`test_snmp_api_private_v1550.py` grün) |
| **P2** | HA (rein) | Runden-Logik und Port-Zuordnung | neu `switch_fdb.py` (`FdbAssembler`: Seiten → Runde, 8 Seiten / 600 s, Haltezeit 600 s, `PORTn` → ifIndex über `switch_protection.port_map`, MAC an zwei Ports raus, Anzahlen) · `switch_model.py` (Block `data["fdb"]`) | `tests/test_switch_fdb.py`: Runde aus 3 Seiten, Abbruch nach Fehler, > 8 Seiten → `too_large`, > 600 s → `too_slow`, Haltezeit, `PORTn`-Formen (LAG, leer, Kleinbuchstaben, unbekannte Nummer), MAC an zwei Ports, MAC in zwei VLANs; `test_switch_model.py` erweitert: `fdb`-Block ohne MAC | P0 (P1 nur für Typen; parallel möglich) | M | Kein MAC in `snapshot()` (Test mit MAC-Muster); bestehende Modell-Tests grün |
| **P3** | HA | Coordinator: Art `fdb`, Cursor, Zeitplan, Rückzug, Absturzschutz, `fdb_table()` | `switch_coordinator.py` | `tests/test_switch_coordinator_fdb_v1570.py`: Reihenfolge `loop_state` → `protection` → `fdb`; nie mehr als eine private Abfrage je Aktualisierung; Runde über 3 Aktualisierungen; Seitenfehler verwirft Runde, `reachable` bleibt; Rückzug; Neustart nach gescheiterter Seite → `suspended`; 45-s-Frist nie überschritten; ohne Profil keine `fdb`-Abfrage | P1, P2 | M | Tests grün; `test_switch_coordinator_private_v1550.py` unverändert grün |
| **P4** | HA (rein) + Mesh | Uplink, Router- und Endgerät-Zuordnung, Zusammenführung, Konflikte | `topology_switch.py` (Schritt „gemessen“ zwischen 2 und 3, Methode `switch_fdb`, drei Konfliktgründe, Hinweise, Port-Felder), `topology_mesh.py` (`_switch_inputs` gibt `fdb` aus `fdb_table()` weiter; `router_macs` aus `_build_known_router_index`; `client_parents` aus `has_client`) | `tests/test_topology_switch_fdb_v1570.py`: `test_all_routers_at_uplink_no_router_edge` (Fall des Besitzers), `test_router_direct_on_port_observed`, `test_endpoint_on_port_listed`, `test_wifi_clients_of_router_on_same_port_not_endpoints`, `test_uplink_configured_wins_conflict`, `test_uplink_ambiguous_no_assignment`, `test_busiest_port_never_uplink`, `test_configured_equals_observed_matches`, `test_configured_differs_conflict`, `test_configured_seen_at_uplink_conflict`, `test_shared_port_topmost_only`, `test_router_on_two_switches_ignored`, `test_stale_round_ignored`, `test_no_fdb_output_identical`; `test_topology_mesh.py`: Golden ohne Switch byte-gleich | P0, P2 (parallel zu P3, andere Dateien) | L | Alle Tests grün; `tests/test_switch_panel_fixture_v1540.py` ohne `fdb` unverändert |
| **P5** | HA | Diagnose, Optionen (nur bei F2 = Schalter), Texte | `diagnostics.py` (Block `fdb` mit Anzahlen; Test, dass kein MAC-Muster vorkommt), `config_flow.py` + `const.py` (`switch_fdb_enabled` im Schritt `switch`), `strings.json`, `translations/en.json`, `translations/de.json` | `tests/test_diagnostics.py` erweitert (`test_switch_diagnostics_no_mac_in_fdb_block`); `tests/test_config_flow_switch.py` erweitert (`test_fdb_toggle_saved`, `test_fdb_toggle_default_on`) | P3, P4 | S | hassfest grün; beide unique_id-Snapshots unverändert |
| **P6** | Frontend | Panel: gemessene Kanten, Uplink-Marker, Port-Infos, Hinweise | `frontend/topology/src/switch/switchModel.ts` (`uplinkRank`: `configured` vor `observed` vor allem anderen, Kanten eines verwalteten Switches; `uplink`, `clients`, `unknownMacCount`), `switch/SwitchNodeCard.tsx` (Uplink-Port markiert, Port-Detail „gemessen: Router X“, „Geräte: N“), `ConnectionLayer.tsx` (Text „gemessen, bestätigt Eintragung“), `switch/switchFixture.json` (neue Szenarien `fdb_direct`, `fdb_uplink_only`, `fdb_conflict`, erzeugt von `tests/test_switch_panel_fixture_v1540.py`), `frontend/dist/topology-bundle.js`, `topology_panel.py` `_PANEL_VERSION` | `switch.test.mjs` erweitert (Rang, Texte, Kontrast ≥ 3:1 der neuen Marker); `tests/test_panel_brand_bundle.py` (neue Version gepinnt) | P4 | M | `tsc` sauber; Mock zeigt die drei Szenarien; `prefers-reduced-motion` beachtet (keine neue Animation); Marke IoT OWL (Tokens aus `owl-brand`) |
| **P7** | Doku | README, Switch-Doku, CHANGELOG, Plan-Status | `README.md` (en, Abschnitt Switch: „Port-Belegung automatisch, manuell hat Vorrang“), `docs/managed-switch.md` (`:201`, `:218`), `CHANGELOG.md` (Unreleased), dieser Plan | — | P5, P6 | S | Doku gegen Code geprüft; Versionsnummer und Release nur über `release/<x.y.z>` mit Freigabe |

**Reihenfolge:** P0 → (P1 ∥ P2) → (P3 ∥ P4) → P5 → P6 → P7. P3 und P4 berühren getrennte Dateien; P5 braucht beide.

## 12. Validierungsplan

- **Lokal:** `python ~/.claude/skills/project/scripts/checks.py` (ruff check, ruff format, pytest) und `--frontend` ab P6.
- **CI:** tests (Py 3.13/3.14), hassfest, hacs.
- **Hardware, nur lesend und mit Freigabe des Besitzers:**
  - **V1** Eine Runde `fdb` aus der echten HA-Instanz: 3 Seiten, Zeilenzahl wie 3.3 (± Schwankung), Uplink = Port 2 gemessen, keine Router-Kante gemessen, Konflikt nur, wo eine Eintragung einem Router einen Nicht-Uplink-Port gibt.
  - **V2** 24 h Betrieb: `sysUpTime` steigt durchgehend, keine Zeitüberschreitung der Art `fdb`, `poll_duration` unverändert.
  - **V3** Endgeräte: Port 4 (Home Assistant) zeigt genau ein bekanntes Gerät, Ports 10/11 zeigen ihre Geräte.
  - **V4** Fall „Router direkt am Port“: gibt es beim Besitzer nicht. Nur prüfbar, wenn der Besitzer selbst einen AP an einen freien Port steckt (Änderung am Netz, nur durch ihn). Sonst bleibt der Fall eine benannte Lücke, belegt nur am Simulator.
- **Review:** unabhängig nach P1, P3 und P4.

## 13. Offene Fragen an den Nutzer

**F1 Abfrage der Tabelle**
1. **Empfohlen:** Seiten zu ≤ 32 Zeilen, eine Seite je Aktualisierung (Option A, 5.1). Regeln bleiben unverändert; eine Runde dauert ≈ 60–90 s.
2. Ganze Tabelle in einer Abfrage, bis 256 Zeilen, ≤ 10 s (Option B). Einfacher, aber eine Ausnahme von „≤ 32 Zeilen je Spalte“.

**F2 Ein- und Ausschalten**
1. **Empfohlen:** an für den TL-SG3424, mit Schalter „Automatische Port-Belegung“ in den Switch-Optionen (`switch_fdb_enabled`, Standard an).
2. Immer an, kein Schalter (kein neuer Options-Schlüssel).
3. Standard aus, der Besitzer schaltet ein.

**F3 Endgeräte am Port**
1. **Empfohlen:** nur als Information an der Port-LED bzw. im Port-Detail der Switch-Karte (Namen bekannter Geräte, Anzahl unbekannter MACs).
2. Zusätzlich Client-Knoten unter den Switch-Port verschieben (größerer Eingriff in die Client-Kanten, eigenes Paket).

**F4 Neue Entitäten**
1. **Empfohlen:** keine. Alles in Topologie und Diagnose; beide unique_id-Snapshots bleiben unverändert.
2. Ein Diagnose-Sensor „MAC-Tabelle: Einträge“ je Switch (aus), unique_id `{entry_id}_switch_fdb_entries`, ergänzt in `tests/test_unique_ids_snapshot_switch_v1540.py` als `ADDED_V1570`.

**F5 Messung bestätigt Eintragung — wie anzeigen?**
1. **Empfohlen:** „gemessen“ mit Zusatz „bestätigt Eintragung“ (`provenance: observed`, `configured_matches: true`).
2. Weiter „eingetragen“, Messung nur als Häkchen.

**F6 Version**
1. **Empfohlen:** eigenes Release 1.57.0 nach P7.
2. Mit anderen offenen Punkten bündeln.

## 14. Entscheidungen

- 2026-12-04 – Nur Spalte `.3` lesen, MAC und VLAN aus dem Index – halbiert Last und Datenmenge – entschieden (Planer)
- 2026-12-04 – Cursor wird im Client auf Spalte `.3` geprüft – ein Aufruferfehler kann keinen Walk woanders starten – entschieden (Planer)
- 2026-12-04 – Runde alle 300 s, höchstens 8 Seiten / 600 s, Haltezeit 600 s – Aging 300 s, Tabelle gemessen 78 Zeilen – entschieden (Planer)
- 2026-12-04 – Leere Tabelle = „keine Daten“, nie `unsupported` – wie `loop_state` nach dem Review von PR #101 – entschieden (Planer)
- 2026-12-04 – „Port mit den meisten MACs“ nie als Uplink, nur Hinweis – zweiter Switch oder AP mit vielen Clients – entschieden (Planer)
- 2026-12-04 – MAC-Tabelle außerhalb von `coordinator.data` – Diagnose und Fixtures sehen keine Client-MACs – entschieden (Planer)
- 2026-12-04 – Gemessene Belegung wird nie in die Optionen geschrieben – Eintragung bleibt Aussage des Besitzers – entschieden (Planer)
- 2026-12-04 – Endgeräte ohne bekannten Uplink nur an Ports mit genau einer MAC – kein Raten am Uplink – entschieden (Planer)
- 2026-12-04 – Router an Nicht-Uplink-Ports zweier Switches → unklar – gleiche Regel wie bei der Eintragung – entschieden (Planer)

## 15. Prüfprotokoll

- 2026-12-04 `docs/switch-port-assignment-plan` @ origin/main df865a5 – Hardware (nur lesend): 1 GET Skalare, 5 GETBULK (je 3 Zeilen, Spalten 1–5), 1 GETNEXT hinter Spalte 5, 2 × 10 GETBULK über Spalte 3 in Seiten ≤ 32 Zeilen, 1 GET `sysUpTime`; 28 Anfragen, 0 Zeitüberschreitungen, kein Neustart. Rohdaten vom 2026-12-01 für die Spalten 1/2 gegen den Index geprüft (78/78). Lokal: keine Tests (nur Plan). Review: keins (nur Plan).
- **Nicht geprüft:** Router-MACs gegen die Tabelle (Router und HA nicht angefasst; Beleg: Konsolen-Lesung 2026-12-01); Verhalten bei > 256 Zeilen; Spalten 4/5 auf anderen Werten als 1; Verhalten der Tabelle, während Loopback Detection einen Port sperrt.
