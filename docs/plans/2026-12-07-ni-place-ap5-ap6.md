# Plan: ap5 und ap6 im Router-Baum von Network Intelligence einhängen

## Status

- **Stand:** 2026-12-07 · **Phase:** PR offen
- **Branch/PR:** `fix/ni-place-ap5-ap6` · PR #152 · Basis: v1.59.6
- **Erledigt:** P1–P4, Review (P1 Mesh in der Breitensuche, P2 Kabel-Backup und Identität, P3 Cache und FDB-Gegenprüfung behoben, Nachprüfung ohne offene P0/P1) · **Offen:** Prüfung an der echten Instanz nach dem Release
- **Blocker:** —
- **Nächster Schritt:** Release-PR; danach Facts-Route und Diagnose an der echten Instanz prüfen (ap5 unter ap2, ap6 unter ap4, `routers_without_place` = 0)

## Problem und Zielverhalten

Seit 1.59.6 bekommt NI die Router-Adressen, der Baum an der echten Instanz hat aber zwei
Lücken: ap5 hängt abgeleitet direkt unter dem Gateway (richtig: hinter ap2 an dessen
`lan2`), ap6 hat keinen Platz (`routers_without_place` = 1). Self-Healing liest `dependants`
deshalb als Mindestwert und verlangt Häkchen für ap4, ap5 und ap6 (docs/self-healing.md 18.12).
Danach hängt ap5 unter ap2 und ap6 über eine beobachtete Mesh-Kante unter ap4.

**Nicht-Ziele:** keine Änderung an Routern (kein ACL-Deploy, keine UCI), kein Frontend, keine
Version, der Schreibweg von Self-Healing bleibt gesperrt.

## Akzeptanzkriterien

- [ ] AK1 Modell: ap5 hängt unter ap2 (Port `lan2`), beobachtet (LLDP von ap5 auf seinem Weg
      nach oben + FDB von ap2 auf einem Port abseits seines eigenen Wegs nach oben).
- [ ] AK2 Modell: ap6 hängt unter ap4 mit beobachteter Mesh-Kante, `routers_without_place` = 0.
- [ ] AK3 Häkchen-Listen: ap5 fällt bei ap3 weg; ap6 bleibt dort, solange ap4 nur abgeleitet
      hängt (ap6 hängt hinter ap4) – Grund steht im Test.
- [ ] AK4 Ein Router ohne Mesh-Interface macht keinen neuen Aufruf (Aufrufliste unverändert);
      ein Router mit Mesh-Interface genau die neuen, lesenden Aufrufe, höchstens alle 600 s.
- [ ] AK5 Bisherige Fälle, Snapshot-Tests der unique_ids und der Aufrufliste bleiben grün.

## Befunde (verifiziert)

- `api.py` `get_trunk_port_map`: Host → Port nur aus der **eigenen** ARP-Tabelle + FDB. ap2s
  FDB zeigt ap5s MAC an `lan2`, ap2s ARP kennt ap5 nicht → kein Eintrag (TODO.md).
- `net_engine._build_topology`: liest `trunk_port_map`, `lldp_neighbors`; `port_fdb_map`
  (MAC → Port) und `arp_table` (MAC → IP) liegen je Poll schon in den Coordinator-Daten.
- Lesend auf ap4 und ap6 (Profile `ap4`, `ap6`): beide haben ein Interface im Modus
  `mesh point` (UCI-Sektion und Kernel-Name unterscheiden sich, Name kommt aus der UCI-Option
  `ifname`); `ubus call iwinfo assoclist {"device": <mesh-if>}` zeigt auf beiden Seiten den
  jeweils anderen als `mesh plink: ESTAB`. Die Peer-MAC ist die MAC des Mesh-Interfaces der
  Gegenseite, sie ist keine BSSID und steht nicht in `collect_own_macs`.
- `api.get_sta_interface_details`: bei WiFi RF aus (Standard) nur UCI-Fallback, ohne eigene
  MAC und mit dem Sektionsnamen als `ifname`; Mesh-Peers liest der Poll heute nicht.
- ACL (`scripts/ha-openwrt-router.json`, `acl_provisioning.py`): `iwinfo assoclist`,
  `iwinfo devices` und `network.device status` sind schon erlaubt → **keine ACL-Änderung**.

## Lösung

**P1 – flottenweite Trunk-Maps (ap5), reine Logik in `net_rules.py`.**
`fleet_trunk_maps(...)`: Jeder Router behält seine Trunk-Map; ergänzt werden Router-Adressen,
deren MAC in seiner **eigenen** Bridge-FDB steht. MAC → Router kommt aus den ARP-Tabellen der
ganzen Flotte (nur Einträge auf eine Router-Adresse, nur MACs mit genau einer Adresse
flottenweit) und den eigenen MACs der Router (`collect_own_macs`, nur eindeutig beanspruchte).
Eigene Adresse und widersprüchliche Ports (zwei MACs eines Routers an zwei Ports) werden
übersprungen. `net_engine` ruft das vor `build_topology` auf.

**P2 – FDB als eigene Sicht in der LLDP-Wanderung.** Sieht der wandernde Router N den
anderen M nicht in LLDP, aber M sieht N per LLDP **auf seinem eigenen Weg nach oben**, zählt
N's (flottenweite) Trunk-Map als N's eigene Sicht: Port ≠ N's Weg nach oben ist der
Richtungsbeleg. Damit wird ap5s abgeleitete Kante unter ap2 beobachtet. Die bisherigen
Sperren gelten weiter (nur tiefer in derselben Kette, nie seitwärts, Nachbarn am selben Port).

**P3 – Mesh-Peers als eigene beobachtete Kantenart (ap6).**
`api.get_mesh_peers(sta_interfaces)`: nur für Interfaces im Mesh-Modus; Kernel-Name aus der
UCI-Option `ifname` (neues Feld `device` im UCI-Fallback) bzw. aus iwinfo; fehlt er, einmal
`iwinfo devices` und Namen der Form `…-meshN`. Je Mesh-Interface `iwinfo assoclist` (Peers
mit `mesh plink` = `ESTAB`) und `network.device status` (eigene MAC). Zwischengespeichert
600 s wie LLDP; ein Fehler lässt den Poll unberührt. Coordinator-Feld `mesh_peers`.
NI: eigene Mesh-MACs gehen in die Identität, Peers werden Nachbarn wie LLDP-Einträge (Port =
Mesh-Interface), die Kante trägt `mesh=True`. Richtungsbeleg nur aus Sicht des wandernden
Routers (Mesh-Port ≠ sein Weg nach oben); der Beleg „die Gegenseite sieht mich auf ihrem Weg
nach oben“ gilt für Mesh nicht (alle Peers teilen ein Interface).
Poll-Kosten: 0 Aufrufe ohne Mesh-Interface; mit Mesh 2 Aufrufe je Mesh-Interface alle 600 s
(+1 `iwinfo devices`, wenn der Kernel-Name fehlt). Antwort klein (eine Zeile je Peer).

**P4 – Doku, TODO, CHANGELOG `[Unreleased]`, Review.**

## Tests

- Modell `tests/fleet_real_net_case.py` um FDB, ARP und Mesh-Peers ergänzen; erwarteter Baum
  neu; Häkchen-Listen je Router mit Begründung.
- Gegenproben: ap5 ohne eigenes LLDP bleibt abgeleitet unter ap2; widersprüchliche ARP-
  Einträge ergänzen nichts; Mesh-Peer mit Weg nach oben über das Mesh hängt nichts ein;
  Mesh ohne Router-Zuordnung bleibt ohne Platz.
- API: Aufrufliste ohne Mesh-Interface unverändert; mit Mesh genau die neuen Aufrufe; Cache.

## Risiken

- Veraltete FDB-/ARP-Einträge: nur Router-Adressen, nur eindeutige MACs, eigener Port des
  Routers schlägt die Ergänzung; Kanten aus P1 bleiben „abgeleitet“, nur P2/P3 heben an.
- Mesh mit mehreren Peers: nur Richtungsbeleg aus eigener Sicht, Nachbarn am selben Port
  sperren wie bei LLDP.
