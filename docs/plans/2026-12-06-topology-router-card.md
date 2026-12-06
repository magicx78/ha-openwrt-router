# Plan: Router-Karte nach Bild, Kabel Buchse zu Buchse, ziehbare Router

## Status

- **Stand:** 2026-12-06 · **Phase:** abgeschlossen, gemergt (#126), Release 1.59.0; Nachbesserung
  #130 (nur echte Buchsen über `jack`, Aktivitäts-LED mit echten Zählern, VLAN-Zeile gekürzt,
  Bundle `20261206-routerports2`), Release 1.59.1; #136 (ein Uplink je Router, leere Buchsen
  dunkel, AP-Uptime, deutsche Texte, Tastatur), Release 1.59.2
- **Branch/PR:** `feature/topology-router-card` (#126) · Basis: v1.58.2
- **Erledigt:** P1, P2, P3, P4 (Bundle `20261206-routercard1`, seit #128 `20261206-shtexts1`; npm test 665 im PR, Browser 375/430/976/1280)
- **Blocker:** —
- **Offen (später, `TODO.md`):** Verkehr je Port als Rate aus dem Backend, RAM-Verlauf im
  Backend, Positionen pro Installation statt pro Browser
- **Nächster Schritt:** nach dem Update an der echten Instanz und am Handy prüfen (Checkliste
  im Release-PR 1.59.0)

Freigabe: Nutzerentscheid vom 2026-12-06 (über den Master zitiert): „A mit Kabel aus B   Das
Bild Gateway soll dann auch für die anderen router gelten und bitte auch das gleiche bild und
nicht abgewandelt, der switch kann so bleiben wie vorher.“ Prototypen liegen unter
`docs/prototypes/topology-router-card/`.

## Problem und Zielverhalten

Gateway- und AP-Karten im Topologie-Panel sehen unterschiedlich aus und zeigen keine
Rückseite. Kabel laufen von Kartenmitte zu Kartenmitte, Router lassen sich nicht
auseinanderziehen. Danach hat jeder Router (Gateway und AP) dieselbe Karte wie die Vorlage
des Nutzers mit gezeichneter Rückseite und lebenden LEDs, Kabel laufen als Kurven von Buchse
zu Buchse, Router lassen sich ziehen und die Anordnung wird im Browser gemerkt.

**Nicht-Ziele:** neue ubus-/SSH-Aufrufe, neue Backend-Felder (Verkehr je Port als Rate,
RAM-Verlauf, Positionen pro Installation), Änderungen an der Switch-Karte, an `api.py`,
`heal_*.py`, Self-Healing-Frontend, Manifest-Version, CHANGELOG.

## Akzeptanzkriterien

- [x] AK1 Gateway und jeder AP nutzen dieselbe Karte: Kopf (Symbol, Name, Modell, Status-Pille),
  LAN | WAN | Uptime, CPU + Verlauf | RAM + Verlauf, VLAN-Pillen, Port-Kacheln (Link, Speed,
  VLAN), Rückseite mit Lüftungsschlitzen, RJ45-Buchsen (Link-LED grün, Aktivität gelb),
  POWER, RESET, Fuß mit Clients und „Topology“-Knopf.
- [x] AK2 Nur echte Daten; fehlender Wert = „–“, Port ohne Daten fehlt, Port ohne Link dunkel.
  Port-Zahl passt sich an (Raster und Buchsenreihe wachsen mit).
- [x] AK3 Aktivitäts-LED blinkt nur, wenn zwischen zwei Polls Bytes geflossen sind; sonst ruhig.
- [x] AK4 Kabel enden an der Buchse des Ports (Router-Rückseite bzw. Switch-Port), Kurve mit
  Leuchtspur; ohne bekannten Port wie bisher am Kartenrand. Antippen hebt hervor, Rest tritt
  zurück.
- [x] AK5 Router am Kopf ziehbar (Maus, Finger), Kabel folgen, Position bleibt nach Neuladen,
  „Anordnung zurücksetzen“ erscheint nur bei verschobenen Karten.
- [x] AK6 Switch-Karte optisch unverändert.
- [x] AK7 Animationen nur CSS, aus bei `prefers-reduced-motion` und beim Bewegungs-Schalter;
  Handy 375/430 px bedienbar, Fixes aus PR #121 bleiben.

## Befunde im Code (verifiziert)

- `frontend/topology/src/layout.ts` – `computeEdgesFromBounds` baut alle Kanten aus
  Kartenmitten (Pfadformat `M x y C …`, das `ConnectionLayer` per Regex liest).
- `frontend/topology/src/TopologyView.tsx` – misst Kartenrahmen relativ zum Zoom-Wrapper,
  rechnet Kanten in `useLayoutEffect`/ResizeObserver neu; Pan startet nicht auf `.node-card`.
- `GatewayNode.tsx` / `APNode.tsx` – zwei getrennte Karten, AP ohne Uptime/WAN/VLAN-Liste.
- `types.ts` – `PortStat` hat `up`, `speed_mbps`, `vlanIds`, `rxBytes`/`txBytes` (Zähler,
  keine Rate); AP hat `portStats`, `cpuHistoryBackend`, `memUsage`, kein `uptime`.

## Komponenten und Datenfluss

Snapshot (unverändert) → `routercard/routerCardModel.ts` (reine Ableitung: Kopf, Zeilen,
Ports, LEDs) → `RouterCard.tsx` (Gateway und AP) → Buchsen mit `data-port-anchor` →
`layout.ts` setzt Kabelenden auf diese Anker → `ConnectionLayer` zeichnet Kurve + Leuchtspur.
Ziehen: `routercard/nodeOffsets.ts` + `TopologyView` (localStorage) → `transform` auf dem Knoten-Anker →
Kanten neu messen.

Poll-Kosten: keine neuen Aufrufe. ACL-Änderung: nein.

## Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| A Freie Koordinaten (Prototyp-Engine) | volle Freiheit | ersetzt Flex-Layout, Mobil-Fixes aus PR #121 neu nötig |
| B Versatz auf das bestehende Layout | Layout, Pan/Zoom, Handy bleiben | Karten starten immer an ihrer Grundposition |

**Empfehlung:** B – kleinster Eingriff, Zurücksetzen heißt Versatz löschen.

## Risiken und Kompatibilität

- Bundle wächst etwas; `_PANEL_VERSION` neu, sonst alter Browser-Cache.
- Gespeicherte Versätze sind pro Browser; fehlt ein Knoten, wird sein Eintrag ignoriert.
- Mehrere Router/Config Entries: Versatz-Schlüssel ist die Knoten-ID.

## Arbeitspakete

- **P1** Gemeinsame Router-Karte (Modell, Komponente, CSS), Gateway + AP umstellen, Tests.
- **P2** Port-Anker, Kabel Buchse zu Buchse, Leuchtspur, Hervorheben.
- **P3** Ziehen, Merken, Zurücksetzen.
- **P4** Bundle, `_PANEL_VERSION`, Browser-Prüfung 375/430/976/1280, Review, PR.

## Offene Punkte (für später)

- Verkehr je Port als Rate aus dem Backend (heute Ableitung aus zwei Polls im Browser).
- RAM-Verlauf im Backend (heute nur aktueller Wert, Verlauf nur aus `cpuHistoryBackend.mem`).
- Positionen pro Installation statt pro Browser.
