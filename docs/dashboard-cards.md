# Dashboard-Karten

Vier Karten für normale Home-Assistant-Dashboards. Die Integration bringt sie mit: kein Download,
kein Eintrag unter „Ressourcen“.

| Karte | Typ | Wofür |
|---|---|---|
| OpenWrt Router (klein) | `custom:openwrt-router-mini-card` | Läuft alles? Internet, Router, Geräte, Datenrate, wichtigstes Problem. Antippen öffnet das Netzwerk-Panel. |
| OpenWrt Router (groß) | `custom:openwrt-router-card` | Eine ganze Seite zum Netzwerk mit Gerätesuche. |
| OpenWrt Netzwerk-Topologie | `custom:openwrt-topology-card` | Wer hängt an wem? Internet, Router und Switch als Zeichnung. |
| OpenWrt Netzwerk-Panel | `custom:openwrt-panel-card` | Das ganze Netzwerk-Panel in einem Dashboard, zum Beispiel für Bildschirmfotos. |

![Kleine Karte in beiden Ansichten](images/dashboard-cards/klein.jpg)

![Große Karte, Ansicht „Einfach“](images/dashboard-cards/gross-einfach.jpg)

![Netzwerk-Topologie, Ansicht „Experte“](images/dashboard-cards/topologie.jpg)

Die Bilder zeigen ein erfundenes Netzwerk. Weitere: [Ansicht „Experte“ im Neon-Aussehen](images/dashboard-cards/gross-experte.jpg),
[Suche am Handy](images/dashboard-cards/handy-suche.jpg), [Topologie am Handy](images/dashboard-cards/topologie-handy.jpg), [Einstellungen](images/dashboard-cards/einstellungen.jpg).

## Einrichten

1. Nach dem Update Home Assistant neu starten und die Seite im Browser neu laden.
2. Dashboard bearbeiten → „Karte hinzufügen“ → nach „OpenWrt“ suchen.
3. Für eine ganze Seite: neue Ansicht vom Typ „Panel (eine Karte)“ anlegen und die große Karte einfügen.

## Sprache

Die Karten folgen der Sprache des Home-Assistant-Profils: Deutsch bei `de…`, sonst Englisch. Nach einem
Wechsel die Seite neu laden. Mehr dazu: [panel-language.md](panel-language.md).

## Fachbegriffe

Gepunktet unterstrichene Wörter lassen sich antippen, zum Beispiel „MAC-Adresse“ oder „VLAN“ bei einem
Gerät. Darunter erscheint eine kurze Erklärung, dieselbe wie im Netzwerk-Panel.

## Einstellen

Alles geht im Karten-Editor ohne YAML. Bei „Was soll die Karte zeigen?“ entfernt ✕ einen Teil, das Feld
darunter fügt einen hinzu, Ziehen ändert die Reihenfolge.

| Option | Karte | Werte |
|---|---|---|
| `view` | alle | `simple` (Einfach, Vorgabe) oder `expert` (Experte: dBm, Funkband, VLAN, CPU, RAM, Anschlüsse, Firmware, WAN-IP) |
| `design` | alle | `ha` (Farben des Dashboards) oder `owl` (Neon wie das Netzwerk-Panel). Vorgabe `ha`, bei der Topologie `owl` |
| `title` | alle | Überschrift, sonst keine |
| `routers` | alle | Liste von Geräte-IDs; leer = alle Router. Gilt für die Router-Anzeige, nicht für Suche, Geräte und Probleme |
| `items` | klein | `internet`, `routers`, `devices`, `traffic`, `problems`, dazu möglich `weak`, `search` |
| `navigation_path` | klein | Seite beim Antippen, Vorgabe `/openwrt-topology` |
| `sections` | groß | `search`, `status`, `problems`, `internet`, `routers`, `weak`, `recent`, `top`, `devices`, dazu möglich `wifi`, `switches`. Das Suchfeld steht immer oben |
| `rows` | groß | Einträge je Liste, 1 bis 20, Vorgabe 5 („Alle Geräte“ zeigt zuerst doppelt so viele) |

| `show_stats` | Topologie | Zustand, Datenrate und „Meiste Daten“ unter der Zeichnung, Vorgabe `true` |
| `compact` | Topologie | kleinere Kästen, Vorgabe `false` |
| `show_animations` | Topologie | bewegte Linien, Vorgabe `true`; aus, wenn das Gerät „Bewegung reduzieren“ eingestellt hat |
| `glow_intensity` | Topologie | `low`, `normal` oder `high`, wirkt nur mit `design: owl` |
| `nodes` | Topologie, nur YAML | eigene Namen: Liste aus `id` und `label`. `id` ist der Anfang der Entitäts-IDs des Routers (`sensor.<id>_uptime`) oder sein Name in Kleinbuchstaben mit `_` |

## Netzwerk-Topologie

- Es erscheinen **alle** Router und Switches, die das Panel kennt, nicht nur die unter `nodes`. Weniger zeigt
  nur `routers`; ein ausgelassener Router dazwischen wird übersprungen.
- Durchgezogen = Kabel, gestrichelt = WLAN, gepunktet = vermutet oder unbekannt, rot = der Router dahinter
  antwortet nicht, gelb = schwache Funkverbindung.
- Passt nicht jeder Kasten nebeneinander, wird aus dem Baum eine eingerückte Liste.
- **Umstieg von der alten, von Hand installierten Karte:** Name und Einstellungen sind gleich, am Dashboard ist
  nichts zu ändern. `gateway_entity` und `connection_type` haben keine Wirkung mehr: Beides wird gemessen.
  Den alten Eintrag unter Einstellungen → Dashboards → Ressourcen (`…/openwrt-topology-card.js`) entfernen,
  sonst meldet das Browser-Protokoll „already been used“. Das stört nicht.

## Das ganze Panel als Karte

`custom:openwrt-panel-card` zeigt das Netzwerk-Panel selbst. Gedacht für Werkzeuge, die nur Dashboards fotografieren
können (etwa für eine KI), und für Wand-Tablets. Am besten je Reiter eine Ansicht vom Typ „Panel (eine Karte)“:

```yaml
title: KI-Ansicht
views:
  - title: Einfach
    path: einfach
    type: panel
    cards:
      - type: custom:openwrt-panel-card
        view: simple
  - title: Sicherheit
    path: sicherheit
    type: panel
    cards:
      - type: custom:openwrt-panel-card
        tab: enterprise/security
        height: 2000
```

| Option | Werte |
|---|---|
| `view` | `simple` oder `expert`; mit `tab` ist `expert` die Vorgabe |
| `tab` | `topology`, `devices`, `clients`, `traffic`, `alerts`, `diagnose`, `compare`, `wiring`, `settings` oder `enterprise/` und `config`, `security`, `diagnostics`, `wifi`, `wifitune`, `placement`, `nightrest`, `wifipass`, `newdevices`, `whatif`, `traffic`, `timemachine`, `selfhealing`, `weekly`, `vpn`, `openings`, `firmware` |
| `height` | Höhe in Pixeln, 300 bis 8000. Ohne Angabe so hoch wie der Bildschirm |

Die Karte ist das echte Panel: Seine Knöpfe wirken, und es gelten dieselben Rechte. Deine gemerkte Wahl „Einfach“ oder „Experte“
ändert sie nicht. Mehr als eine davon in derselben Ansicht ist nicht vorgesehen.

## Internet-Verlauf

Unter „Internet“ stehen Download und Upload mit einer Linie der letzten Stunde und dem höchsten Wert darin. Die
Werte sind Mittelwerte zwischen zwei Abfragen (meist 60 s), kurze Spitzen fehlen also. Nach einem Neustart von
Home Assistant beginnt die Linie neu.

## Suche

Findet Geräte und Router nach Name, MAC-Adresse, IP-Adresse, Hersteller oder Router. Ein Teil genügt. Die
MAC-Adresse geht in jeder Schreibweise (`02:00:5e…`, `02-00-5E…`, `0200.5e…`, `02005e…`), ohne Trennzeichen ab
vier Zeichen. Auch Geräte, die gerade nicht verbunden sind, erscheinen, wenn Home Assistant einen
Geräte-Tracker dieser Integration für sie hat. Antippen klappt die Einzelheiten auf.

## Geräte ordnen

In der Topologie-Karte steht über der Liste im Reiter „Geräte“, wer gezeigt wird und in welcher Reihenfolge:

- **Online, Offline, Alle.** „Alle“ zeigt zuerst die verbundenen Geräte, dann die anderen. Die Zahl am Reiter
  „Geräte“ meint immer die verbundenen.
- **Name, Zuletzt verbunden, Router, Empfang.** „Empfang“ beginnt mit dem schwächsten. Bei „Offline“ gibt es
  „Zuletzt gesehen“ (Vorgabe, das zuletzt gegangene zuerst) und „Name“.

Die große Karte hat bei „Alle Geräte“ dieselbe Sortierung und den Filter „Offline“; „Alle“ meint dort alle
verbundenen. Der Browser merkt sich die Wahl, sie gilt für alle Karten darin.

„Offline“ kennt nur Geräte, für die Home Assistant einen eingeschalteten Geräte-Tracker dieser Integration hat. Die
Zeit kommt aus dessen Attribut `last_seen` und bleibt bei einem Neustart erhalten (nach einem Absturz können bis zu
15 Minuten fehlen). War ein Gerät schon weg, bevor die Version mit dieser Funktion lief, ist seine Zeit noch nicht
bekannt: Es steht am Ende der Liste. „Zuletzt verbunden“ zählt die Zeit an dem Router, an dem das Gerät gerade hängt,
und beginnt nach einem Neustart von Home Assistant neu.

## Gut zu wissen

- **Wer sieht die Karten?** Sie lesen dieselben Daten wie das Netzwerk-Panel, also nur Administratoren.
  Andere Benutzer sehen einen Hinweis. Die Option „Panel für alle Benutzer öffnen“ öffnet
  Panel und Karten für alle.
- Die Karten zeigen nur an. Sie schalten nichts und fragen keinen Router ab; sie lesen alle 30 Sekunden
  den vorhandenen Stand, alle Karten einer Seite zusammen einmal, im Hintergrund gar nicht.
- Problemzahl und Internet-Zustand kommen aus denselben Regeln wie im Panel ([Ansichten](panel-views.md)). Schwacher Empfang
  einzelner Geräte zählt nicht als Problem.
  Karte und Panel sagen also nie Verschiedenes. Die Ansicht der Karte ist eine eigene Einstellung und
  folgt nicht dem Schalter im Panel.
- Empfang erscheint nur bei WLAN und nur mit aktuellem Messwert, sonst bleibt er leer.
- „Meiste Daten“ zählt seit der letzten Verbindung des Geräts und nur im WLAN.

## Für Entwickler

Aussehen (`src/cards/cards.css`) wie im Panel: jeder Eintrag einer Liste ist eine eigene Fläche, Knöpfe sind mindestens
44 px hoch und teilen sich auf dem Handy die Breite. Die Farben kommen vom Dashboard oder von `design: owl`.

Quelltext in `frontend/topology/src/cards/`, eigenes Bundle `frontend/dist/router-cards.js` (englisch `router-cards.en.js`,
geladen über `router-cards-loader.js`) ohne React
(`npm run build` baut beide Bundles, `npx vite build -c vite.cards.config.ts` nur dieses). Nach einem
Neubau `_CARDS_VERSION` in `topology_card.py` ändern und Prüfsumme in `tests/test_topology_card.py` ergänzen.
Die Karten melden sich erst an, wenn die Oberfläche von Home Assistant gestartet ist: Sie tauscht beim Start
`window.customElements` aus, vorher angemeldete Karten wären dem Dashboard unbekannt.
