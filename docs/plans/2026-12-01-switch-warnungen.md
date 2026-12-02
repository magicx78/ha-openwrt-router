# Plan: Switch-Warnungen (1.55.0, Teil Managed Switch)

<!-- Keine IPs, MACs, Hostnamen echter Geräte, keine Community. -->

## Status

- **Stand:** 2026-12-02 · **Phase:** umgesetzt (W0–W5), gemergt mit PR #101, ausgeliefert in 1.55.0
- **Basis:** `origin/main` @ 810654e (v1.54.0). Alle Zeilenangaben unten beziehen sich auf diesen Stand.
- **Entscheidungen des Nutzers (2026-12-01):** alle Empfehlungen angenommen. F1 = 2 (Broadcast 1000/s, Multicast 5000/s, zusätzlich 20 × Grundlinie), F2 = 1 (fest im Code), F3 = 1 (Sturm als Binärsensor + Ereignis, Reparaturhinweise nur R1–R3), F4 = 1 (C nicht in 1.55.0), F5 = 1 (Schleifenzustand alle 120 s + sofort bei Sturmbeginn). Version 1.55.0; Manifest-Version und CHANGELOG-Versionsüberschrift macht der Release-PR des Masters.
- **Erledigt:** siehe Abschnitt 16 (Umsetzungsstand) · **Offen:** C1–C4 (1.56.0), Validierung V1–V4 am echten Gerät
- **Blocker:** keine
- **Nächster Schritt:** Validierung V1–V4 am echten Switch (nur lesend), danach C1–C4 (1.56.0)

Kennzeichnung: **verifiziert** = im Code von main oder in den Rohdaten/MIBs gesehen; **Annahme** = noch nicht belegt; **Vorschlag** = Entwurf zur Entscheidung.

---

## 1. Problem und Zielverhalten

Der TL-SG3424 ist seit 1.54.0 eingebunden (Link, Raten, Fehlerzähler je Port). Was fehlt, ist der Teil, der den Besitzer **warnt**: ein Broadcast-Sturm oder eine Netzwerkschleife legt im Heimnetz in Sekunden alles lahm (ESP-Geräte, WLAN, Home Assistant selbst), und heute sieht man davon in HA nur steigende Raten auf Sensoren, die standardmäßig aus sind. Außerdem weiß HA nicht, ob der Switch überhaupt einen Schleifenschutz hat.

Nach 1.55.0:

- **A:** Je Port gibt es Broadcast- und Multicast-Raten (Pakete/s) und eine Sturm-Erkennung mit Schwelle, Glättung, Mindestdauer und Hysterese. Ein Gerätesensor „Broadcast-Sturm“ geht an, sobald irgendein Port stürmt; dazu ein HA-Ereignis bei Beginn und Ende.
- **B:** HA zeigt, ob Loopback Detection und Spanning Tree an sind, welche Ports geschützt sind und ob der Switch gerade eine Schleife meldet oder einen Port gesperrt hat. Ein Reparaturhinweis erscheint, wenn der Switch **gar keinen** Schleifenschutz hat, und einer, solange er eine Schleife meldet.
- **C (Empfehlung: 1.56.0):** Die private MAC-Tabelle des Switches ordnet Router automatisch Switch-Ports zu, mit Herkunft „gemessen“ neben „eingetragen“.

Fehlerfall: Eine fehlgeschlagene Zusatzabfrage (Schutz-Status, MAC-Tabelle) macht den Switch **nicht** „nicht erreichbar“ und beeinflusst Link/Raten nicht; ihre Werte werden „unbekannt“. Eine Abfrage, nach der der Switch neu startet, wird abgeschaltet.

**Nicht-Ziele:** Kein SNMP SET, nie (auch kein Entsperren eines Ports über `loopbackDetectionRecoverPort`). Kein Einschalten von Storm Control/STP durch die Integration (nur Hinweis). Keine CPU-/Speicher-/Temperaturwerte (per SNMP bei dieser Firmware nicht vorhanden, verifiziert: `hostres.txt`, `entsensor.txt`, `ucd.txt` leer). Keine RMON-Auswertung (Begründung 5.4). Keine Panel-/Frontend-Änderung in 1.55.0 (Begründung 9, D7). Keine neuen Optionen im Options-Dialog in 1.55.0 (Schwellen fest, siehe F2).

## 2. Akzeptanzkriterien

- [ ] **AK1** Je Port liefern `in_bcast_rate` und `in_mcast_rate` Pakete/s aus den 64-Bit-Zählern (`ifHCInBroadcastPkts` `.31.1.1.1.9`, `ifHCInMulticastPkts` `.31.1.1.1.8`); ohne 64-Bit-Zähler aus `ifInBroadcastPkts`/`ifInMulticastPkts` (`.31.1.1.1.3`/`.2`). Unbelegbare Werte (erster Poll, Neustart, Lücke > 900 s, unvollständige Spalte, Rate > 1,5 × Leitungsrate) sind „unbekannt“, nie 0.
- [ ] **AK2** Der Sturm-Binärsensor eines Ports geht erst an, wenn die Ein-Bedingung (Abschnitt 5.2) über Messfenster von zusammen ≥ 60 s erfüllt ist, und erst aus, wenn die Aus-Bedingung ≥ 180 s gilt. Ein einzelner Ausreißer-Poll schaltet nicht. Getestet mit synthetischen Zählerreihen (Treppe, Spitze, Flattern, Lücke, Neustart).
- [ ] **AK3** Gerätesensor `storm` = an, wenn mindestens ein Port stürmt; Attribut `ports` nennt die Portnummern. Beim Übergang feuert `openwrt_router_switch_storm_event` (`started`/`ended`, Port, Art, Rate, Schwelle; keine MAC, keine Community).
- [ ] **AK4** Für den TL-SG3424 (sysObjectID `1.3.6.1.4.1.11863.1.1.3`) liest die Integration Loopback Detection (global + je Port), STP-Status/-Modus, Storm Control je Port und DoS-Schutz global, **nur mit GET/GETBULK**, und nur auf genau benannten Spalten (kein Walk über einen Teilbaum).
- [ ] **AK5** Reparaturhinweis `switch_no_loop_protection_<entry>` genau nach Regel R1 (Abschnitt 6.3); verschwindet, sobald die Regel nicht mehr gilt; bleibt bei unbekannten Daten unverändert.
- [ ] **AK6** Reparaturhinweis `switch_loop_detected_<entry>` solange mindestens ein Port Schleife oder Sperre meldet (Regel R2); nennt die Ports.
- [ ] **AK7** Fällt eine Zusatzabfrage aus (Zeitüberschreitung, noSuchObject, kaputte Antwort), bleiben `reachable`, Link und Raten unberührt; die Schutz-Entitäten werden „unbekannt“; Wiederholung mit Rückoff bis 60 min.
- [ ] **AK8** Startet der Switch innerhalb von 120 s nach einer privaten Abfrage neu (sysUpTime zurück), wird diese Abfrageart bis zum Neuladen des Eintrags abgeschaltet und ein Reparaturhinweis `switch_private_poll_suspended_<entry>` erklärt das.
- [ ] **AK9** Die 221 unique_ids von 1.54.0 sind unverändert (Test `tests/test_unique_ids_snapshot_switch_v1540.py` hält sie als eingefrorene Teilmenge); die neuen IDs stehen dort zusätzlich.
- [ ] **AK10** Andere Switches (andere sysObjectID) bekommen A (falls die ifX-Zähler da sind), aber keine B-Entitäten und keine privaten Abfragen.
- [ ] **AK11** Diagnose enthält den Schutz-Status (inkl. DoS-Typen) ohne Community, ohne Portalias/sysName (wie bisher geschwärzt).
- [ ] **AK12** Ohne Switch-Eintrag ändert sich nichts (Router-Snapshot `test_unique_ids_snapshot_v1494`, Mesh-Golden `mesh_no_switch_golden_v1540.json` unverändert).

## 3. Befunde im Code (verifiziert, main @ 810654e)

- `snmp_api.py:69` `MAX_ROWS_PER_TABLE = 64`: Kappe je Spalte. Reicht für Port-Spalten (27 Schnittstellen), **nicht** für die MAC-Tabelle (gemessen 78 Einträge, Kapazität des Switches deutlich größer). C braucht eine eigene Kappe.
- `snmp_api.py:164` `COUNTER_POLL_BUDGET` = 10 Spalten × 65 + 2 = 652; `tests/test_snmp_api.py:804–807` pinnt 652/526 und `MAX_VARBINDS_PER_POLL == COUNTER_POLL_BUDGET`. Zwei zusätzliche Zählerspalten ändern diese Zahlen (Test anpassen, bewusst).
- `snmp_api.py:825` `_async_walk_columns`: läuft mehrere Spalten parallel mit `max_reps = 32 // n`; kein Takt zwischen Anfragen. `snmp_api.py:1114` `_rows_by_index` erwartet einen Index aus **einer** Zahl (ifIndex). Die MAC-Tabelle hat einen 7-teiligen Index (6 MAC-Bytes + VLAN) → eigener Index-Parser nötig.
- `snmp_api.py:659` `async_poll(static=...)` kennt nur zwei Abfragearten. Für Schutz-Status und MAC-Tabelle braucht es eine dritte Methode mit eigener Spaltenliste, eigenem Budget und eigener Fehlerbehandlung.
- `switch_coordinator.py:217` `_async_poll_cycle`: jeder `SnmpError` macht den Switch „nicht erreichbar“ (`mark_unreachable`). Private Abfragen müssen **außerhalb** dieses Pfads laufen (AK7).
- `switch_coordinator.py:99/101` `STATIC_INTERVAL_S = 600`, `POLL_DEADLINE_S = 45`. Der Neustart-Pfad (`outcome.reboot`) existiert schon und ist der Ansatzpunkt für den Absturzwächter (AK8).
- `switch_model.py:113` `MODELS` bildet sysObjectID → Modell ab; dort lässt sich ein Profil „hat private TP-Link-MIB“ anhängen. Die Raten-Regeln (Modul-Docstring Regeln 1–7, `_compute_rates`) gelten sinngemäß für Paketzähler.
- `switch_entities.py:258/267/293` Beschreibungs-Tupel für Port/Gerät; neue Metriken sind additiv. Port-Entitäten werden aus der Port-Liste beim Setup erzeugt, spätere Ports per Listener.
- `switch_setup.py:100–116` zeigt das Muster für einen Reparaturhinweis aus dem Snapshot (Listener, `raised`-Merker, Löschen beim Entladen). `issues.py:23/43/113` stellt `async_raise_issue`/`async_clear_issue` bereit (nicht persistent, nicht reparierbar).
- `const.py:633/638` Ereignisnamen nach dem Muster `f"{DOMAIN}_..._event"` (`EVENT_WIFI`, `EVENT_DFS`), gefeuert in `coordinator.py:1758/1975`.
- `diagnostics.py:792` `_SWITCH_REDACT_KEYS = {"alias", "sys_name", "title"}`; Switch-Diagnose ist ein eigener Zweig (`:776`).
- `tests/test_unique_ids_snapshot_switch_v1540.py:286–295` prüft **Gleichheit** mit 221 IDs (75 an) → muss für 1.55.0 auf „alte 221 unverändert + neue Liste“ umgebaut werden.
- `tests/snmp_switch_kit.py` hat `put()`/`remove()` am simulierten Agenten → Sturm (Zähler hochsetzen), Schleifentext, Neustart und fehlende Tabellen lassen sich ohne neues Werkzeug simulieren.
- `topology_mesh.py:357` `_build_known_router_index` sammelt je Router alle MACs (LAN-MAC, Schnittstellen-MACs, BSSIDs, STA-MACs) → Quelle der Router-MACs für C.
- `topology_switch.py:463–690` `build_switch_topology`: Herkunft `observed`/`configured`/`inferred` und Konfliktliste existieren; C fügt eine Herkunftsquelle für Switch→Router hinzu.
- `docs/managed-switch.md:105` sagt „Keine MAC-Tabelle per SNMP“ → durch die neue Messung überholt (private Tabelle `.2.3.2.2.1`), Doku-Korrektur nötig (in C, oder als Satz in W5).

### Rohdaten (verifiziert, `/tmp/claude-1000/sw/snmp-walk/`, Basis privat `1.3.6.1.4.1.11863.1.1.3`)

- `bcast.json`: zwei Messungen im Abstand von ~30 s (+ Laufzeit). Differenzen in 30 s: Uplink-Port 2 Eingang Broadcast 601, Multicast 592 (≈ 20 Pkt/s je Art); übrige Ports mit Link Eingang Broadcast 0–67 (≤ 2,3 Pkt/s); Ausgang Broadcast je Port mit Link ≈ 650–713 (≈ 23 Pkt/s, das ist das geflutete Netz). **Normalpegel im Heimnetz: ≈ 20–25 Broadcast/s und ≈ 12–20 Multicast/s.**
- `tplink.txt` (5353 Zeilen, ganzer privater Baum mit GETBULK max-rep 10 und 0,1 s Pause gelesen, ohne Absturz): Loopback Detection global `.2.1.5.1.0` = 1, Intervall `.2.0` = 30, Recovery `.3.0` = 3; je Port State `.4.1.2.n` = 1 auf Ports 8, 9, 12–24, ProcessMode `.4.1.3.n` = 1 auf denselben Ports, RecoverMode `.4.1.4.n` = 0, LoopState/BlockState/LagState `.4.1.5/.6/.7.n` = `---` auf allen 24 Ports (auch auf den abgeschalteten). STP `.4.1.1.{1,2,3}.0` = 0, `stpEnableStatus` `.4.1.3.1.0` = 0, `stpMode` `.4.1.3.2.0` = 0 (außerhalb des Enums 1–3), `stpTopologyChangeCounter` `.4.1.3.11.0` = 0. Storm Control `.6.2.2.1.1.{2,3,4}.n` = 0 auf allen Ports, `.5.n` (PortLag) = `N/A`. DoS `.8.4.1.1.0` = 0, 8 Typen mit Namen in `.8.4.2.1.1.2.n`. MAC-Tabelle `.2.3.2.2.1.{1..5}`: 78 Zeilen, Spalte 3 Text (`PORT2` ×67, `PORT11` ×4, `PORT10` ×3, je 1× `PORT4/8/9/14`), VLAN 10 ×74, 30 ×2, 20 ×1, 1 ×1; AgeStatus und Status je 1; Aging `.2.3.2.1.0` = 300.
- `rmon.txt`: etherStats für 24 Ports; DropEvents und CRCAlign überall 0; **Oversize auf vielen Ports sehr hoch** (bis 2,5 Mrd.) → zählt bei dieser Firmware offenbar getaggte/große Rahmen, als Fehlerindikator unbrauchbar.
- `dot1dStp.txt`: `dot1dStpTopChanges` (`1.3.6.1.2.1.17.2.4.0`) = 0, vorhanden.
- MIB v150713 `loopbackDetection.mib`: State disable(0)/enable(1); ProcessMode alert(0)/portbased(1); RecoverMode auto(0)/manual(1); Loop/Block/LagState `OCTET STRING (0..255)`; Spalte 8 `RecoverPort` ist **read-write** (wird nie angefasst). MIB v140515 `bridgeManage.mib`: Index `{DynMac (OCTET STRING SIZE 6), DynVlanId}`, `DynPort OCTET STRING (1..6)`, `DynStatus` read-write (Löschen eines Eintrags, wird nie angefasst).
- Konsole (`/tmp/claude-1000/sw/loop.txt`, vor dem Einschalten von LD): bei abgeschalteter LD zeigt die CLI `N/A`, SNMP zeigt nach dem Einschalten auf allen Ports `---`. **Der Text bei echter Schleife ist unbekannt.**
- Nutzer-Gedächtnis (Stand 2026-12-01, lesend an der Konsole): alle sechs Router werden über den Uplink-Port 2 gelernt, **keiner hängt direkt am Switch**. Ports 1–7 Trunk, 8–24 Access; LD bewusst aus auf 1–7, 10, 11.

### Annahmen

- **A-1** Der „SNMP-Walk-Absturz“ der Firmware 130609 (Fix erst 150713) wird durch einen Walk über bestimmte Teilbäume ausgelöst, nicht durch GETBULK auf einzelne Spalten. Beleg nur indirekt: der vollständige private Baum und `enterprises` liefen einmal mit max-rep 10 und 0,1 s Pause ohne Absturz. Prüfen: 24-h-Lauf am echten Switch, sysUpTime muss steigen (Abnahme V3).
- **A-2** Ein Loop-/Block-Text ungleich `---`, `N/A` und leer bedeutet Schleife bzw. Sperre. Prüfen: kontrollierter Schleifentest durch den Nutzer (Abnahme V4).
- **A-3** HA erlaubt „Ignorieren“ auch für nicht reparierbare, nicht persistente Issues und merkt sich das über Neustarts. Prüfen in W4 gegen HA-Core im Test.
- **A-4** Eine freie Einheit `p/s` für Pakete/s ist in HA zulässig (kein Device-Class-Zwang). Prüfen in W4 (hassfest/Tests); sonst Einheit `packets/s`.

## 4. Komponenten und Datenfluss

```mermaid
flowchart LR
  SW["TL-SG3424 (SNMP v2c, nur GET/GETBULK)"] --> API["snmp_api.py<br/>async_poll (Zähler + bcast/mcast)<br/>async_poll_private(kind)"]
  API --> CO["switch_coordinator.py<br/>Zeitplan, Rückoff, Absturzwächter"]
  CO --> MO["switch_model.py<br/>pps-Raten"]
  MO --> ST["switch_storm.py (neu, rein)<br/>Sturm-Erkennung"]
  CO --> PR["switch_protection.py (neu, rein)<br/>Schutz-Status parsen"]
  MO --> SN["Snapshot 7.3 + additive Felder"]
  PR --> SN
  SN --> EN["switch_entities.py"]
  SN --> AL["switch_alerts.py (neu)<br/>Issues R1/R2/R3, Ereignis"]
  SN --> DG["diagnostics.py"]
```

Neue Dateien: `switch_storm.py`, `switch_protection.py`, `switch_alerts.py` (alle mit `from __future__ import annotations`, `_LOGGER`). Geänderte Dateien: `snmp_api.py`, `switch_model.py`, `switch_coordinator.py`, `switch_entities.py`, `switch_setup.py` (Listener verdrahten), `diagnostics.py` (Switch-Zweig), `strings.json`, `translations/en.json`, `translations/de.json`, Tests, `docs/managed-switch.md`, `docs/plans/2026-11-30-managed-switch.md` (Vertrag 7.11), `CLAUDE.md` (Modulliste), `CHANGELOG.md`.

**Nicht geändert:** `issues.py` (nur importiert), `const.py` (Ereignisname und Issue-IDs leben in `switch_alerts.py`), `topology_*.py`, Frontend. Das hält die Überschneidung mit dem Master-Router-Feature klein (Abschnitt 9).

## 5. Teil A: Port-Auffälligkeiten

### 5.1 Daten und Raten

- Zählerpoll (alle `scan_interval`, Standard 30 s) liest zusätzlich zwei Spalten: bei 64-Bit-Switch `ifHCInBroadcastPkts` (`.31.1.1.1.9`) und `ifHCInMulticastPkts` (`.31.1.1.1.8`), sonst `ifInBroadcastPkts` (`.31.1.1.1.3`) und `ifInMulticastPkts` (`.31.1.1.1.2`). **Nur Eingang:** Ein Sturm wird am Port sichtbar, an dem er in den Switch kommt; der Ausgang ist auf allen Ports gleich (geflutet) und sagt nichts über die Quelle (gemessen: Ausgang ≈ 23/s auf jedem Port mit Link).
- Rate in Pakete/s nach denselben Regeln wie die Bit-Raten (`switch_model.py` Docstring 1–7): gleiche Zeitbasis, Neustart-/Lückenregel, Unvollständigkeit → `None`. Unterschied 32 Bit: Paketzähler laufen bei 1 Gbit/s und Minimalrahmen (1,488 Mpps) erst nach 2886 s über; die 900-s-Fensterregel reicht, kein 25-s-Deckel nötig. Plausibilitätsgrenze: > 1,5 × Leitungsrate in Paketen (`speed_bps / 672`) → `None`; Geschwindigkeit unbekannt → Grenze bei 1 Gbit/s.
- Snapshot (additiv, Vertrag 7.11): `ports[].counters.in_broadcast_pkts`, `.in_multicast_pkts`; `ports[].in_bcast_pps`, `ports[].in_mcast_pps` (float | None); `ports[].storm` (siehe 5.2); Gerät: `storm_ports: list[int] | None`.

### 5.2 Sturm-Erkennung (reines Modul `switch_storm.py`)

Eingabe je Zählerpoll und Port: `in_bcast_pps`, `in_mcast_pps`, Messfensterlänge (s). Zustand im Speicher (nicht über Neustarts, bewusst).

**Ein-Bedingung je Art** (Vorschlag „empfohlen“, siehe F1):

| Art | absolut | relativ |
|---|---|---|
| Broadcast | ≥ 1000 Pkt/s | ≥ 20 × Grundlinie **und** ≥ 200 Pkt/s |
| Multicast | ≥ 5000 Pkt/s | ≥ 20 × Grundlinie **und** ≥ 1000 Pkt/s |

Ein Port stürmt, wenn für Broadcast **oder** Multicast eine der beiden Spalten erfüllt ist.

- **Mindestdauer:** Ein-Bedingung in aufeinanderfolgenden Messfenstern, die zusammen ≥ 60 s abdecken (bei 30 s: zwei Polls hintereinander; bei 300 s: ein Poll, dessen Mittelwert ja schon 300 s umfasst).
- **Hysterese:** Aus erst, wenn beide Arten unter 50 % ihrer absoluten Schwelle **und** unter 5 × Grundlinie liegen, über Fenster von zusammen ≥ 180 s. Die längere Aus-Zeit überbrückt das Muster „Loopback Detection sperrt, gibt nach 3 × 30 s wieder frei, Schleife kommt wieder“ (gemessene Konfiguration: Intervall 30 s, Recovery 3), sodass der Sensor nicht im 90-s-Takt flattert.
- **Glättung:** Jede Rate ist bereits ein Mittel über das ganze Pollfenster (30 s); zusätzlich keine weitere Glättung der Ein-Entscheidung (ein echter Sturm ist um Größenordnungen über der Schwelle). Die **Grundlinie** ist ein exponentiell gleitender Mittelwert mit Zeitkonstante 1 h, nur aus Fenstern ohne Sturm und mit bekannter Rate; sie gilt erst nach 10 Fenstern als belastbar (vorher nur die absolute Regel).
- **Unbekannt:** Ist die Rate unbekannt, hält der Zustand höchstens zwei Fenster, dann `None`. Neustart des Switches oder `reachable: False` → Zustand `None`, Grundlinie bleibt.
- Ausgabe je Port: `storm: {"active": bool | None, "kinds": ["broadcast"|"multicast"], "since": iso | None, "peak_pps": float | None}`.

**Begründung der Standardwerte (1G-Heimnetz):** Gemessener Normalpegel ≈ 20 Broadcast/s auf dem Uplink, ≈ 2 auf Endgeräte-Ports. 1000/s ist das 50-fache davon und liegt noch weit unter dem, was eine echte Schleife erzeugt (auf 1 Gbit/s schnell 10⁵ bis 10⁶ Pakete/s). Gleichzeitig spüren schwache Geräte (ESP32, IoT) Broadcast-Last schon im Bereich einiger hundert bis tausend Pakete/s, die Warnung kommt also, bevor das Netz steht. Zum Vergleich: die kleinste Storm-Control-Stufe des Switches (128 kbit/s) entspricht ≈ 190 Minimalrahmen/s. Multicast liegt höher, weil IPTV legitim viel Multicast erzeugt (HD ≈ 700–1300 Pkt/s, 4K bis ≈ 3000 Pkt/s bei 1316-Byte-Paketen, **Annahme** aus typischen Bitraten). Die relative Regel fängt kleinere Stürme auf sonst stillen Ports.

### 5.3 Entitäten A (Vorschlag)

| unique_id | Plattform | Standard | Inhalt |
|---|---|---|---|
| `{entry}_swport_{n}_in_bcast_rate` | sensor | aus | Broadcast-Eingang, `p/s`, measurement |
| `{entry}_swport_{n}_in_mcast_rate` | sensor | aus | Multicast-Eingang, `p/s`, measurement |
| `{entry}_swport_{n}_storm` | binary_sensor (problem) | aus | Sturm an diesem Port; Attribute: Arten, seit, Spitze, Schwellen |
| `{entry}_switch_storm` | binary_sensor (problem) | **an** | irgendein Port stürmt; Attribut `ports` |

Abwägung Vertrag 7.5 („Link und RX/TX je Port an, alles andere aus“): 72 zusätzliche **eingeschaltete** Port-Entitäten (24 × 3) würden Recorder und Übersicht belasten, ohne dass man sie einzeln braucht. Ein eingeschalteter Gerätesensor reicht für Automationen und Dashboard; die Port-Entitäten schaltet ein, wer einzelne Ports beobachten will. Ereignis `openwrt_router_switch_storm_event` (`switch_alerts.py`) liefert den Port auch ohne eingeschaltete Port-Entität.

### 5.4 CRC/Fehler und RMON

Nicht in 1.55.0. `ifInErrors` (enthält CRC) gibt es schon als Zähler-Entität (aus); gemessen sind CRC und DropEvents überall 0, RMON-Oversize ist bei dieser Firmware irreführend hoch, RMON-Oktette sind nur 32 Bit. Eine abgeleitete Fehlerrate kann man in HA mit dem Derivative-Helfer bauen; ein eigener „Fehler steigen“-Sensor steht unter „Später“.

## 6. Teil B: Schutz-Status

### 6.1 Abfrage

Nur wenn sysObjectID im Profil `PRIVATE_TPLINK_SG3424` steht (`switch_model.MODELS` um ein Profil-Feld erweitert). Zwei private Abfragearten (`snmp_api.async_poll_private(kind)`):

| Art | Inhalt | Intervall | Last |
|---|---|---|---|
| `protection` | 1 GET mit 9 Skalaren: LD global/Intervall/Recovery (`.2.1.5.1–3.0`), `stpEnable`/`rstpEnable`/`mstpEnable` (`.4.1.1.1–3.0`), `stpEnableStatus` (`.4.1.3.1.0`), `stpMode` (`.4.1.3.2.0`), DoS global (`.8.4.1.1.0`); plus öffentlich `dot1dStpTopChanges` (`1.3.6.1.2.1.17.2.4.0`). Spalten (je 24 Zeilen + 1): LD State `.2.1.5.4.1.2`, ProcessMode `.3`, RecoverMode `.4`; Storm Control `.6.2.2.1.1.2/.3/.4`; DoS-Typen Name/Ein `.8.4.2.1.1.{2,3}` (8 Zeilen). | 10 min (mit dem statischen Poll) | ≈ 1 GET + 8 GETBULK |
| `loop_state` | Spalten LoopState `.2.1.5.4.1.5`, BlockState `.6` | 120 s, zusätzlich sofort bei Sturmbeginn (höchstens 1 × je 60 s) | 3 GETBULK |

DoS-Spalten verifiziert (MIB v150713 `dosPrevention.mib`: `dosDefendListType` = Eintrag 2, `dosDefendListEntryEnable` = Eintrag 3, disable(0)/enable(1); gemessen: 8 Typen, alle 0).

Abfrageregeln (Firmware von 2013, Walk-Absturz-Bug, siehe 8): nur genau benannte Spalten, nie ein Teilbaum; max-repetitions höchstens 10; 0,1 s Pause zwischen zwei privaten Anfragen (genau die Bedingungen der erfolgreichen Messung); eigene Kappe je Spalte = gemessene Tabellengröße (24 Port-Zeilen, 8 DoS-Typen; Nachtrag Review, vorher 32), so liest keine GETBULK mehr als ein Objekt hinter dem Spaltenende; Zeitlimit 2 s, 1 Wiederholung (wie der Client heute); Gesamtzeit einer privaten Abfrage ≤ 10 s.

### 6.2 Werte (reines Modul `switch_protection.py`)

Alle Werte defensiv: INTEGER nur als `integer`-Art, Text nur als `octets`; alles andere `None`. Portnummer → ifIndex über den Portnamen des statischen Polls (`port N: …` → N, wie `switch_entities.port_label`), nicht über die Annahme „ifIndex = Portnummer“; ohne eindeutige Zuordnung bleibt der Wert ungenutzt.

- `loop_detection`: `enabled` (bool|None), `interval_s`, `recovery_intervals`.
- `stp`: `enabled` = `stpEnableStatus == 1` oder eine der drei Enable-Spalten 1; `mode` aus `stpMode` 1/2/3 → `stp`/`rstp`/`mstp`, bei `enabled is False` → `off`, sonst `None`; `topology_changes` (Counter32 aus `dot1dStpTopChanges`).
- `dos_prevention`: `enabled` + Liste `{name, enabled}` (nur Diagnose).
- je Port (in `ports[].protection`): `ld_enabled`, `ld_mode` (`alert`/`port_based`), `ld_recover` (`auto`/`manual`), `loop_state`/`block_state` (Rohtext, auf 32 Zeichen gekürzt), `looped`/`blocked` (bool|None), `storm_control` `{broadcast, multicast, unknown_unicast}` je Stufe 0–11 → `None` bei 0 (aus) bzw. Rate in kbit/s laut MIB-Tabelle.
- `looped`/`blocked`: Text leer oder `---` oder `N/A` (Groß/Klein egal, Leerzeichen getrimmt) → `False`; jeder andere Text → `True` und Rohtext im Attribut (Annahme A-2, bewusst lieber eine Warnung zu viel als eine übersehene Schleife). Spalte fehlt/unvollständig → `None`.
- Kopf: `protection: {"supported": bool, "polled_at", "loop_polled_at", "complete": bool, "suspended": list[str], ...}`.

### 6.3 Regeln für Hinweise (Vorschlag)

- **R1 „Switch ohne Schleifenschutz“** (`switch_no_loop_protection_<entry>`, Warnung): gilt, wenn der letzte vollständige `protection`-Poll zeigt
  `(LD global == aus ODER kein Port mit ld_enabled == an) UND stp.enabled == False`.
  Ist ein beteiligter Wert `None`, wird nichts entschieden (bestehender Hinweis bleibt, kein neuer). Storm Control zählt **nicht** als Schleifenschutz (begrenzt nur den Schaden); der Hinweistext empfiehlt es zusätzlich. Mit dem heutigen Ist-Zustand (LD global an, 15 Ports an, STP aus) gilt R1 **nicht**.
- **R2 „Switch meldet Schleife“** (`switch_loop_detected_<entry>`, Warnung): gilt, solange irgendein Port `looped` oder `blocked` == True; nennt Ports und ob gesperrt (portbased) oder nur gemeldet (alert). Verschwindet, sobald alle bekannten Ports `False` melden.
- **R3 „Abfrage abgeschaltet“** (`switch_private_poll_suspended_<entry>`, Warnung): Absturzwächter hat zugeschlagen (8).
- Kein Hinweis für Ports mit Link ohne LD (die Trunk-/Infrastruktur-Ports 1–7, 10, 11 sind bewusst aus); sie stehen nur im Attribut `unprotected_ports_with_link`.

### 6.4 Entitäten B (Vorschlag, nur mit Profil)

| unique_id | Plattform | Standard | Inhalt |
|---|---|---|---|
| `{entry}_switch_loop_detected` | binary_sensor (problem) | **an** | R2 als Zustand; Attribut `ports` |
| `{entry}_switch_loop_protection` | binary_sensor, diagnostic | **an** | an = R1 gilt nicht; Attribute: LD global, LD-Ports, STP-Modus, Storm-Control-Ports, ungeschützte Ports mit Link |
| `{entry}_switch_stp_mode` | sensor enum, diagnostic | aus | `off`/`stp`/`rstp`/`mstp` |
| `{entry}_switch_stp_topology_changes` | sensor, diagnostic | aus | total_increasing |
| `{entry}_swport_{n}_loop` | binary_sensor (problem) | aus | Schleife/Sperre am Port; Attribute: LD an, Modus, Rohtexte, Storm-Control-Stufen |

DoS nur in der Diagnose (ohne Zähler kein Mehrwert als Entität). Entitäten werden nach Profil (sysObjectID) erzeugt, nicht nach erfolgreichem erstem Lesen, damit die ID-Menge stabil bleibt; ohne Daten sind sie „unbekannt“.

### 6.5 Zahlen für den unique_id-Test

Neu je Port: 4 (`in_bcast_rate`, `in_mcast_rate`, `storm`, `loop`) × 24 = 96; je Gerät: 5 (`storm`, `loop_detected`, `loop_protection`, `stp_mode`, `stp_topology_changes`). Summe **101 neu → 322**, davon **3 an → 78 an**. Teststruktur: `EXPECTED_V1540` (die 221 unverändert, eingefroren) + `ADDED_V1550`; geprüft wird Gleichheit mit der Vereinigung **und** dass `EXPECTED_V1540` byte-gleich zum alten Stand ist.

## 7. Teil C: Automatische Port-Belegung aus der MAC-Tabelle

### 7.1 Abfrage

Abfrageart `fdb`: nur Spalte 3 (`l2BridgeManageDynPort`, `.2.3.2.2.1.3`) walken; MAC und VLAN stehen im Index (6 Zahlen + 1), Spalten 1/2 werden nicht gebraucht. Eigene Kappe 1024 Zeilen (Budget 1025), max-rep 10, 0,1 s Pause; gemessen 78 Zeilen → 8 GETBULK. Intervall 5 min (Aging 300 s). Index-Prüfung: 7 Teile, MAC-Bytes 0–255, VLAN 1–4094; Port-Text `^PORT(\d{1,2})$` → Portnummer → ifIndex über den Namen; anderer Text (LAG o. ä.) → ignoriert. Über der Kappe oder unvollständig → **keine** gemessene Zuordnung (Wahrheit oder unbekannt).

### 7.2 Uplink-Erkennung (Begründung)

Rangfolge:

1. **Eingetragen:** `switch_port_map[<Gateway-Eintrag>]` (Vertrag 7.2, der Gateway nennt dort den Switch-Port Richtung Gateway).
2. **Gemessen:** der Port, an dem eine MAC des Gateways gelernt ist (`_build_known_router_index`), über alle VLANs genau ein Port. Der Gateway routet und beantwortet ARP/DHCP/DNS für das ganze Netz, seine LAN-MAC ist praktisch immer in der Tabelle (gemessen: alle Router über Port 2 gelernt, also auch der Gateway).
3. Sonst: Uplink unbekannt → **keine** gemessene Zuordnung. „Port mit den meisten MACs“ (gemessen 67/78 auf Port 2) wird nur als Diagnose-Hinweis gezeigt, nie verwendet: ein zweiter Switch oder ein AP mit vielen WLAN-Clients könnte mehr MACs haben.

Widerspruch 1 ↔ 2 → Konflikt `uplink_port_differs`, die Eintragung gilt.

### 7.3 Zuordnungsregel

Ein Router R gilt als **gemessen hinter Switch-Port n**, wenn alle Einträge seiner MACs (über alle VLANs) an **genau einem** Port liegen, dieser nicht der Uplink ist und die Tabelle vollständig gelesen wurde. MACs am Uplink-Port zählen nicht (Router hinter dem Gateway erscheinen alle dort). MACs an zwei Nicht-Uplink-Ports → keine Zuordnung, Diagnose-Hinweis.

Ketten und Zwischen-Switches: Hängt AP-B hinter AP-A an Port 8, sieht der Switch beide an Port 8. Teilen sich mehrere Router einen Port, bekommt nur der Router den Port, der in der Topologie keinen Uplink zu einem der anderen hat (der „oberste“); die anderen behalten ihren Uplink zum obersten. Sonst (unklar) → gemeinsamer Port als Hinweis, keine Kante. Wortlaut wie im Vertrag 7.4: „hinter Port 8“, nie „an Port 8“.

### 7.4 Zusammenführung mit der Eintragung aus 5b

| Eintragung | Messung | Ergebnis |
|---|---|---|
| Port n | Port n | Kante `observed` (Methode `switch_fdb`), Attribut `configured_matches: true` |
| Port n | Port m ≠ n | Kante bleibt `configured` (Eintragung gewinnt, Vertrag 7.4), Konflikt `fdb_port_differs` {`observed`: m, `configured`: n} |
| Port n | am Uplink / nicht gesehen | `configured`, Konflikt `fdb_seen_at_uplink` nur wenn R am Uplink gelernt ist (dann hängt er nachweislich nicht an diesem Switch) |
| — | Port m | neue Kante `observed`, `switch_port: m`; ersetzt `inferred`/Gateway-Kanten wie eine Eintragung |
| — | — | wie heute |

Haltezeit: eine gemessene Zuordnung bleibt 2 verpasste Tabellen-Polls (≈ 10 min) mit `seen_at` stehen, dann unbekannt (Aging 300 s, ruhige Router).

### 7.5 Datenschutz

Die volle Tabelle enthält Client-MACs. Snapshot hält sie nur im Speicher (`fdb.mac_ports`), die Diagnose ersetzt sie durch Zählwerte je Port; Logs nennen nur Anzahlen; das Topologie-Ergebnis enthält nur Router-Zuordnungen (Router-IDs sind dort ohnehin MACs).

### 7.6 Gehört C in 1.55.0? Einschätzung: **nein, eigenes Paket (1.56.0)**

- **Nutzen heute klein:** Laut Messung hängt **kein** Router direkt am Switch; C würde beim Besitzer nur den Uplink-Port bestätigen und ggf. Eintragungen als widersprüchlich markieren.
- **Umfang groß:** C ändert `snmp_api` (Index-Parser, neue Kappe), Modell, Zeitplan, `topology_switch.py` (neue Herkunftsquelle, zwei Konfliktgründe), `topology_mesh._switch_inputs` (Router-MACs übergeben), Vertrag 7.4/7.6, Panel (Marker „gemessen“, Konflikttexte) samt Bundle-Neubau und `_PANEL_VERSION`.
- **Konflikt mit dem Master-Router-Feature:** C braucht „wer ist der Gateway“ (Uplink-Regel 2, `_ordered_gateways`); genau das berührt das Master-Router-Feature voraussichtlich. Erst nach dessen Merge bauen.
- Kleiner Vorgriff in W5: Doku-Satz „private MAC-Tabelle vorhanden, Auswertung folgt“ statt „keine MAC-Tabelle“.

## 8. Abfragelast und Verhalten bei Zeitüberschreitung

| Abfrage | heute | nach 1.55.0 | Intervall |
|---|---|---|---|
| Zählerpoll | 8 Spalten × 28 Zeilen, ≈ 7 GETBULK + 1 GET | 10 Spalten, ≈ 10 GETBULK + 1 GET (32 // 10 = 3 Zeilen je Anfrage) | 30 s |
| statischer Poll | ≈ 10 Anfragen | unverändert | 10 min |
| `protection` | — | ≈ 1 GET + 8 GETBULK (max-rep 10, 0,1 s Pause) | 10 min |
| `loop_state` | — | ≈ 3 GETBULK | 120 s |
| `fdb` (C) | — | ≈ 8 GETBULK | 5 min |

Mittel: ≈ 0,37 statt 0,27 Anfragen/s; alle Anfragen einer Switch-Instanz strikt nacheinander (bestehendes Lock). Budgets: `COUNTER_POLL_BUDGET` 12 × 65 + 2 = 782 (Test `test_snmp_api.py:804–807` anpassen); privates Budget je Art aus der Spaltenliste (`protection` 8 Spalten × 33 + 10 Skalare = 274 mit Kappe 32 Zeilen; `loop_state` 2 × 33 = 66). Nach dem Review: Kappe = Tabellengröße, `protection` 6 × 25 + 2 × 9 + 10 = 178, `loop_state` 2 × 25 = 50.

Zeitplan im Coordinator (eine Aktualisierung = ein Lock):
1. statischer Poll (fällig?) → Zählerpoll (wie heute; Fehler → `reachable: False`, wie heute).
2. Danach, nur wenn 1. erfolgreich und noch ≥ 15 s der 45-s-Frist übrig: höchstens **eine** fällige private Abfrage (Reihenfolge `loop_state` vor `protection` vor `fdb`), eigene Frist 10 s.
3. Fehler einer privaten Abfrage: kein `UpdateFailed`, `reachable` bleibt; Werte dieser Art → `None`; Rückoff je Art: 2 × Intervall, verdoppelnd bis 60 min, eine INFO-Zeile beim ersten Fehler, eine beim Erholen. `noSuchObject`/leere Spalte → Art „nicht unterstützt“ bis zum Neuladen (eine INFO-Zeile). Nachtrag Review: gilt nur für `protection` (kein privater Skalar antwortet); eine leere `loop_state`-Tabelle heißt „keine Daten“ und schaltet nichts ab.
4. **Absturzwächter:** erkennt der nächste Zählerpoll einen Neustart (bestehende sysUpTime-Regel) und lag eine private Abfrage ≤ 120 s davor, wird diese Art bis zum Neuladen abgeschaltet und R3 geöffnet. Der Hinweis nennt die Art und sagt, dass ein Stromausfall die Ursache sein kann (dann Eintrag neu laden).
5. Kein SET: `snmp_api` bekommt einen Test, der beim Kodieren jeden PDU-Typ außer GET/GETNEXT/GETBULK ablehnt (Schutz gegen spätere Fehler). Die Liste der privaten OIDs ist fest im Code; dass darunter read-write-Objekte sind (LD-State, `RecoverPort`, `DynStatus`), ist bei reinem Lesen ohne Wirkung.

## 9. Konflikte mit dem Master-Router-Feature klein halten

- `issues.py`, `const.py`, `topology_*.py`, Frontend: **unverändert** in 1.55.0 (D3, D7).
- `strings.json`, `translations/en.json`, `translations/de.json`: nur ein Paket (W4) ändert sie, alle neuen Schlüssel liegen direkt hinter den bestehenden `switch_*`-Schlüsseln (`entity.binary_sensor`, `entity.sensor`, `issues`), keine Umsortierung, keine Formatierungsänderung der Datei.
- Reihenfolge: W4 vor oder nach dem Master-Router-PR, wer zuerst mergt, der andere rebased; Konflikte sind dann auf benachbarte Zeilen in `issues` begrenzt.
- `CHANGELOG.md`/Manifest-Version: nur im Release-PR 1.55.0, nicht in den Paket-PRs.

## 10. Arbeitspakete (1.55.0)

| ID | Inhalt | Dateien | Hängt ab von | Aufwand | Definition of Done |
|---|---|---|---|---|---|
| **W0** | Vertrag 7.11 (Snapshot-Zusatzfelder, Abfragearten, Regeln R1–R3, Sturm-Parameter, Entitäten/IDs) + Simulator-Daten aus den Rohdaten | `docs/plans/2026-11-30-managed-switch.md` (Abschnitt 7.11), `docs/plans/2026-12-01-switch-warnungen.md`, `tests/snmp_switch_kit.py` (Variante `tl_sg3424_measured` um private OIDs + bcast/mcast-Zähler ergänzt), `tests/fixtures/tl_sg3424_private_v1550.json` | — | S | Kit liefert die gemessenen Werte (LD, STP, Storm Control, DoS, Zähler aus `bcast.json`); keine echte MAC, keine Community, keine IP im Repo (Fixture-MACs lokal administriert `02:…`, ein Test prüft das Bit) |
| **W1** | Client: bcast/mcast-Spalten im Zählerpoll, `async_poll_private(kind)` mit fester Spaltenliste je Art, Mehrteil-Index-Parser, max-rep 10, Pause 0,1 s, eigene Budgets/Kappen | `snmp_api.py`, `tests/test_snmp_api.py` | W0 | M | Tests: Budgets, Kappe, max-rep ≤ 10 bei privaten Arten, Pause eingehalten (Fake-Uhr), noSuchObject/leere Spalte, kaputte Antwort, Zeitüberschreitung; nur GET/GETBULK kodierbar |
| **W2** | Rein: pps-Raten im Modell, `switch_storm.py`, `switch_protection.py`, Snapshot-Felder | `switch_model.py`, `switch_storm.py`, `switch_protection.py`, `tests/test_switch_model.py`, `tests/test_switch_storm.py`, `tests/test_switch_protection.py` | W0 (W1 nur für Typen; parallel möglich, andere Dateien) | M | Synthetische Reihen: Treppe, Einzelspitze, Flattern (LD-Recovery-Muster), Lücke, Neustart, unbekannte Rate, 32/64 Bit; Schutz-Parser mit Messwerten und mit unbekanntem Schleifentext; `test_switch_panel_fixture_v1540` und Mesh-Golden unverändert |
| **W3** | Coordinator: Zeitplan der privaten Arten, Fehlertrennung, Rückoff, Absturzwächter, Sofort-Lesen bei Sturmbeginn | `switch_coordinator.py`, `tests/test_switch_coordinator.py` | W1, W2 | M | Tests mit Fake-Uhr und Kit: private Zeitüberschreitung lässt `reachable` an; Rückoff-Folge; Neustart ≤ 120 s nach privater Abfrage schaltet Art ab; Frist 45 s nie überschritten |
| **W4** | Entitäten A/B, Ereignis, Issues R1–R3, Diagnose, Übersetzungen, unique_id-Test | `switch_entities.py`, `switch_alerts.py`, `switch_setup.py`, `diagnostics.py`, `strings.json`, `translations/en.json`, `translations/de.json`, `tests/test_switch_entities.py`, `tests/test_unique_ids_snapshot_switch_v1540.py`, `tests/test_switch_alerts.py`, `tests/test_diagnostics.py` | W3 | M | 221 alte IDs unverändert, 101 neue (78 an), Router-Snapshot 130 unverändert; R1/R2/R3 öffnen/schließen in HA-Core-Test; Ereignis ohne MAC/Community; hassfest grün |
| **W5** | Doku | `docs/managed-switch.md`, `README.md` (en), `CLAUDE.md` (Modulliste `switch_*`), Plan-Status | W4 | S | Doku gegen Code geprüft; Beispiel-Automation „Benachrichtigung bei Sturm“ (YAML) in der Doku; Satz zur privaten MAC-Tabelle korrigiert |
| Release | `manifest.json` 1.55.0, `CHANGELOG.md` | — | W5 + Master-Router | S | über `release/1.55.0`, Freigabe des Nutzers für Merge |

Jedes Paket ein PR, gestapelt auf `origin/main`; Review (Pflicht, Risikoauslöser: neue Netzwerkaufrufe im Poll-Pfad, Diagnose, unique_ids) nach W1, W3 und W4.

**C (1.56.0, Vorschlag):** C1 Client/Modell `fdb` (Index-Parser aus W1 wiederverwenden) · C2 `topology_switch.py` Herkunft `observed` für Switch→Router, Konflikte `fdb_port_differs`/`fdb_seen_at_uplink`/`uplink_port_differs`, `topology_mesh._switch_inputs` übergibt Router-MACs · C3 Panel (LED-Marker „gemessen“, Konflikttexte, Bundle, `_PANEL_VERSION`) · C4 Doku. Basis: nach dem Master-Router-Merge.

## 11. Teststrategie

- **Fixtures aus Rohdaten:** ein Skript (nicht im Repo, einmalig in W0) wandelt `tplink.txt`, `bcast.json`, `dot1dStp.txt` in `tests/fixtures/tl_sg3424_private_v1550.json` um: nur die benötigten OIDs; MACs der MAC-Tabelle durch lokal administrierte Ersatz-MACs ersetzt (Verteilung je Port und VLAN bleibt: 67/4/3/1/1/1/1), Bridge-MAC wie im Kit modelliert; keine Community (die Rohdateien enthalten keine, geprüft: nur die Messskripte lesen sie aus einer Datei). Typen nach MIB gesetzt (INTEGER, OCTET STRING, Counter64), weil die Rohdumps keine Typen zeigen.
- **Reine Module** (`switch_storm`, `switch_protection`): Tabellentests, keine HA nötig.
- **Client gegen Kit:** private Spalten, Zeitüberschreitung (`slow`-Variante), fehlende Tabelle (`remove()`), Neustart (sysUpTime zurück per `put()`).
- **HA-Core im Test** (`switch_hass_kit.py`): Entitäten, Verfügbarkeit, Issues, Ereignis, Diagnose.
- **Regression:** `test_unique_ids_snapshot_v1494` (130), `test_switch_panel_fixture_v1540`, Mesh-Golden ohne Switch, `test_switch_dispatch` (Fleet-Schleifen überspringen den Switch).
- **Lokal:** `python ~/.claude/skills/project/scripts/checks.py` (ruff check, ruff format, pytest). **CI:** tests (3.13/3.14), hassfest, hacs.

## 12. Validierung am echten Gerät (Lücken, nach Freigabe)

- **V1** Lesend: eine Runde `protection`/`loop_state` gegen den echten Switch, Werte = Rohdaten.
- **V2** Lesend: 24 h Betrieb in der echten HA-Instanz; `poll_duration` < 3 s, keine Zeitüberschreitung der privaten Arten.
- **V3** Lesend: sysUpTime steigt 24 h durchgehend (kein Absturz durch die privaten Abfragen, Annahme A-1).
- **V4** **Änderung am Netz, nur durch den Nutzer und nach seiner Entscheidung:** kontrollierter Schleifentest auf einem Access-Port mit LD portbased (Kabel zwischen zwei freien LD-Ports), um die echten Texte von LoopState/BlockState zu lesen und A-2 zu belegen. Ohne V4 bleibt A-2 eine benannte Lücke.
- Die HA-Testinstanz war beim Planen nicht erreichbar (Verbindung `ha-dev` fehlgeschlagen).

## 13. Entscheidungen (in diesem Plan getroffen, Vorschlag)

- **D1** Sturm nur auf **Eingangs**-Zählern, je Art getrennte Schwellen – der Eingang zeigt die Quelle, der Ausgang ist überall gleich.
- **D2** Keine RMON-Auswertung – Oversize irreführend, CRC 0, Oktette nur 32 Bit, ifX reicht.
- **D3** Neue Issue-IDs, Sync-Funktionen und Ereignisname in neuem `switch_alerts.py`; `issues.py`/`const.py` unverändert – kleinere Konfliktfläche mit dem Master-Router-Feature.
- **D4** Private Abfragen nur nach sysObjectID-Profil, nur benannte Spalten, max-rep 10, 0,1 s Pause, eigener Fehlerpfad, Absturzwächter – Firmware 2013 mit bekanntem Walk-Bug; die Parameter sind genau die einer erfolgreichen Messung.
- **D5** B-Entitäten nach Profil erzeugen, nicht nach erstem erfolgreichem Lesen – stabile unique_id-Menge.
- **D6** Nicht-Ruhe-Text in LoopState/BlockState = Schleife/Sperre (defensiv), Rohtext im Attribut.
- **D7** Keine Topologie-/Panel-Änderung in 1.55.0 – vermeidet Bundle-Neubau und Konflikte; Panel-Marker für Sturm/Schleife unter „Später“ (zusammen mit C3).
- **D8** Portnummer der privaten Tabellen → ifIndex über den Portnamen, nie über Gleichsetzung.
- **D9** Schutz-Konfiguration alle 10 min, Schleifenzustand alle 120 s + sofort bei Sturmbeginn.

## 14. Später (nicht in 1.55.0)

- C (1.56.0), Panel-Marker für Sturm/Schleife je Port-LED.
- Schwellen im Options-Dialog (falls F2 so entschieden).
- Abgeleiteter Sensor „Fehler steigen“ aus `ifInErrors`.
- Traps (die neuere Firmware kann CPU/Temperatur nur als Trap) – braucht einen Trap-Empfänger, eigenes Thema.

## 15. Offene Fragen an den Nutzer

**F1 Sturm-Schwellen (Standard)**
1. konservativ: Broadcast 3000/s, Multicast 10000/s, nur absolut – kaum Fehlalarme, kleinere Stürme werden übersehen.
2. **empfohlen:** Broadcast 1000/s, Multicast 5000/s, dazu relativ 20 × Grundlinie (mit Untergrenze 200/1000) – 50-fache Reserve zum gemessenen Normalpegel, warnt bevor IoT-Geräte ausfallen.
3. empfindlich: Broadcast 300/s, Multicast 2000/s, relativ 10 × – früh, aber IPTV/mDNS-Spitzen können auslösen.

**F2 Schwellen einstellbar?**
1. **fest im Code für 1.55.0** (keine Options-Änderung, kein Konflikt mit dem Master-Router-Feature in `strings.json`-Optionen).
2. im Options-Dialog des Switches einstellbar (mehr Code, mehr Übersetzungen).

**F3 Wie warnen?**
1. **Repair-Hinweis nur für Konfiguration und gemeldete Schleife (R1, R2, R3); Sturm als eingeschalteter Binärsensor + Ereignis**, Benachrichtigung baut der Nutzer per Automation (Beispiel in der Doku).
2. Zusätzlich eine dauerhafte HA-Benachrichtigung bei Sturmbeginn durch die Integration.
3. Auch Sturm als Repair-Hinweis.

**F4 C jetzt?**
1. **Eigenes Paket 1.56.0 nach dem Master-Router-Feature** (heute hängt kein Router direkt am Switch, C ist groß und berührt Gateway-Logik und Panel).
2. In 1.55.0 nach W5.
3. Gar nicht, manuelle Belegung reicht.

**F5 Intervall Schleifenzustand**
1. **120 s + sofort bei Sturmbeginn.**
2. 60 s (doppelte Last dieser Abfrage).
3. Nur alle 10 min mit der Schutz-Konfiguration (geringste Last, Schleife wird spät gemeldet; der Sturm-Sensor meldet sie dann trotzdem früh).

## 16. Umsetzungsstand

- **W0** (erledigt): Plan im Repo, Vertrag 7.11 in `docs/plans/2026-11-30-managed-switch.md`, Fixture `tests/fixtures/tl_sg3424_private_v1550.json` (aus den Rohdaten, ohne MAC-Tabelle, ohne Adresse, ohne Community), Simulator `tl_sg3424_measured` antwortet die privaten Objekte und Paketzähler, Test `tests/test_switch_private_fixture_v1550.py`.
- **W1** (erledigt): `snmp_api.py` liest in der Zählerabfrage die Paketzähler mit (Budget 782 Varbinds), neue Methode `async_poll_private(kind)` (`loop_state`, `protection`; eine Spalte je GETBULK mit Pause, Budgets 66 und 274), Encoder lässt nur GET/GETBULK zu. Tests `tests/test_snmp_api_private_v1550.py`.
- **W2** (erledigt): `switch_storm.py` (Sturm-Erkennung), `switch_protection.py` (Schutz-Status, Regeln R1/R2), Modell mit Paketraten, `storm_if_indexes`, Block `protection` und `device.private_profile`; Vertrag 7.11 um `thresholds` im Sturm-Block ergänzt. Tests `test_switch_storm.py`, `test_switch_protection.py`, `test_switch_model_warnings_v1550.py`.
- **W3** (erledigt): `switch_coordinator.py` plant die privaten Abfragen (120/600 s, sofort bei Sturmbeginn, höchstens eine je Aktualisierung, nicht bei der ersten), Rückzug bei Fehlern bis 1 h, „unsupported“ schaltet ab, Absturzschutz (siehe Abweichungen). Tests `test_switch_coordinator_private_v1550.py`.
- **W4** (erledigt): Entitäten (101 neue, 322 gesamt, 78 an; die 221 aus 1.54.0 unverändert), `switch_alerts.py` mit Ereignis `openwrt_router_switch_storm_event` und Reparaturhinweisen R1–R3, Übersetzungen en/de. Tests `test_switch_alerts.py`, `test_switch_entities.py`, `test_unique_ids_snapshot_switch_v1540.py`.
- **W5** (erledigt): `docs/managed-switch.md` (Abschnitt „Warnungen“, Beispiel-Automation, Satz zur privaten MAC-Tabelle), README, CLAUDE.md-Modulliste, CHANGELOG „Unreleased“.
- **Abweichungen vom Plan** (klein, im PR aufgeführt): eine Spalte je GETBULK statt mehrerer (mehr Anfragen, dafür kleine Antworten); Feld `storm_if_indexes` statt `storm_ports`; Absturzschutz: eine Art gilt nach einer gescheiterten Abfrage als verdächtig und wird nur abgeschaltet, wenn die nächste Zählerabfrage einen Neustart findet (ein festes 120-s-Fenster hätte bei jedem fremden Neustart abgeschaltet); ein Fenster gilt als unbekannt, wenn eine der beiden Raten fehlt; `since` ist der Beginn des ersten „an“-Fensters; die gemessenen Loopback-Ports stehen auf „port based“; Profil-Entitäten entstehen auch, wenn der Switch die privaten Objekte später nicht beantwortet (sie bleiben dann unbekannt); `diagnostics.py` unverändert (der Snapshot enthält den neuen Block schon); **Aus-Schwelle mit zusätzlicher Untergrenze:** `min(absolut / 2, max(5 × Grundlinie, Untergrenze / 2))` statt nur `min(absolut / 2, 5 × Grundlinie)` (Abschnitt 5.2, Hysterese), damit ein Port mit Grundlinie nahe 0 nicht schon bei wenigen Paketen/s „im Sturm“ bleibt; ohne verlässliche Grundlinie gilt absolut / 2 (Broadcast 500/s, Multicast 2500/s, Untergrenze / 2 = 100/s bzw. 500/s).
- **Review-Runde (PR #101):** (1) Ein Sturm, der durch einen Neustart läuft, wird nicht mehr kurz „aus“: aus „unbekannt“ hält ein „an“-Fenster den Zustand unbekannt, bis die 60 s entschieden sind; `storm_if_indexes` bleibt dann `None`. (2) Eine unvollständige Paketspalte macht den Zählerpoll nicht mehr `truncated`, sie kostet nur ihre Paketrate. (3) Eine leere `loop_state`-Tabelle heißt „keine Daten“ und schaltet nichts ab. (4) Kappe je private Spalte = gemessene Tabellengröße (24 Ports, 8 DoS-Typen), keine GETBULK liest mehr als ein Objekt hinter dem Spaltenende; Budgets 178 und 50, max-rep weiter ≤ 10. (5) MAC-Muster in den Rohtexten von LoopState/BlockState werden vor Attribut und Diagnose geschwärzt.
