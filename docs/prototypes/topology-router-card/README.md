# Prototyp: Router-Karte und ziehbare Topologie (2026-12-06)

Zwei Varianten als Entscheidungsgrundlage, **nicht** ins Panel eingebaut (kein Bundle,
`_PANEL_VERSION` unverändert). Nur Mock-Daten (`shared/mock.js`), nichts aus dem Internet;
Schriften und Tokens kommen aus der IoT-OWL-Kopie des Panels
(`custom_components/openwrt_router/frontend/owl-brand/`).

## Öffnen

```bash
python3 -m http.server 5180 --bind 127.0.0.1
```

im Repo-Root starten, dann

- Variante A: http://127.0.0.1:5180/docs/prototypes/topology-router-card/variante-a/
- Variante B: http://127.0.0.1:5180/docs/prototypes/topology-router-card/variante-b/

Direkt als Datei (`file://`) sollten beide auch laufen (nicht geprüft), die Schriften fallen dann
vermutlich auf Systemschriften zurück.

## Bedienung (beide Varianten)

- Karte am Kopf ziehen (Maus, Stift, Finger); Pfeiltasten auf dem fokussierten Kopf
  verschieben um 10 px, mit Umschalt um 40 px. Die Kabel folgen.
- Position wird im Browser gemerkt (`localStorage`); „Anordnung zurücksetzen“ erscheint,
  sobald etwas verschoben wurde.
- Kabel, Buchse oder Port-Kachel überfahren bzw. antippen hebt das Kabel hervor, der Rest
  tritt zurück; die Leiste unten nennt beide Enden mit Port, Speed, VLANs, Verkehr und
  Herkunft (gemessen / abgeleitet). Escape oder ✕ hebt auf.
- „Bewegung“ schaltet alle Animationen ab (auch automatisch bei
  `prefers-reduced-motion`), „Design“ nimmt Glühen und Verläufe weg.
- Zoom −/+/Einpassen; am Handy wird der Hintergrund normal gescrollt.

## Varianten

| | A – nah am Entwurf | B – mutiger |
|---|---|---|
| Router-Karte | Aufbau wie der Entwurf: Kopf, LAN/WAN/Uptime, CPU/RAM mit Verlauf, VLAN-Pillen, Port-Kacheln, flache Rückseite mit RJ45, POWER, RESET, Clients, Knopf | kompakter: Status-Orb, CPU/RAM als Ringe, WAN-Verkehr live, VLAN-Band, Port-Notizen, Gerät mit Oberseite und Front |
| LEDs | grün = Link (orange bei 100 Mbit/s), gelb blinkt nach Verkehr, dunkel ohne Link | Link acid, Aktivität teal, Status-LEDs auf der Oberseite |
| Kabel | rechtwinklig, hinter den Karten, Stecker steckt sichtbar in der Buchse, Farbe = VLAN (Trunk teal) | Kurven von Buchse zu Buchse über den Karten, Leuchtspur, Dicke nach Last, Pulse in beide Richtungen (weiß abwärts, pink aufwärts) |
| Bewegung | dezent: kleine Punkte auf dem Kabel, ruhiges Einblenden | stärker: Einblenden mit Federung, Kabel „zeichnen“ sich, rotierender Status-Ring, Ping-Wellen am Internet |

## Mit echten Daten

Sofort vorhanden (Snapshot/`types.ts`): Name, Modell, Status, IPs, Uptime, CPU (+Verlauf
`cpuHistoryBackend`), RAM (nur aktueller Wert), Clients, VLANs, je Port `up`,
`speed_mbps`, `vlanIds`, `rxBytes`/`txBytes`; Kabel-Enden über `gatewayPort`/`apPort`,
LLDP `fromPort`/`toPort` und `switchPort`; Verkehr für WAN und LLDP-Uplinks
(Traffic-Modul).

Neu nötig: Verkehr je Port als Rate (heute nur Zähler; Ableitung aus zwei Polls im
Frontend wäre möglich, dann 30-s-grob), RAM-Verlauf, gespeicherte Positionen pro Nutzer
oder Installation (heute nur im Browser), Port-Zuordnung bei Kabeln ohne LLDP/Switch.
