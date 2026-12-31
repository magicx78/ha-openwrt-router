# Netz-Ampel

Ein Sensor für das ganze Heimnetz: grün, gelb oder rot, mit einem Satz, warum. Dazu eine fertige
Automation, die ihn an einer oder mehreren Lampen zeigt, zum Beispiel im Flur.

| Farbe | Bedeutung |
|---|---|
| Grün | Das Internet läuft, alle Router antworten |
| Gelb | Das Internet läuft, aber etwas stimmt nicht |
| Rot | Kein Internet |

Code: `lamp_model.py` (Regeln), `lamp_entities.py` (Sensor),
`blueprints/automation/openwrt_network_light.yaml` (Lampe).

## Lampe einrichten

1. [Vorlage „Netz-Ampel“ importieren](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_network_light.yaml).
2. Eine oder mehrere Lampen auswählen und speichern. Mehr ist nicht nötig. Lampen mit verschiedenen
   Einstellungen (zum Beispiel im Schlafzimmer nachts ganz aus) bekommen je eine eigene Automation.
3. Zum Ausprobieren im Menü der Automation „Aktionen ausführen“ wählen: Die Lampe zeigt nacheinander
   Grün, Gelb und Rot und ist danach wieder wie vorher.

**Welche Lampe passt?**

- **Sie muss ohne Internet funktionieren.** Gut sind Zigbee, Matter, ESPHome, Shelly oder eine Hue Bridge
  im Heimnetz. Eine Lampe, die Home Assistant nur über die Cloud des Herstellers erreicht, bekommt bei
  einem Internet-Ausfall keinen Befehl und bleibt, wie sie ist. Daran kann die Vorlage nichts ändern.
- Eine WLAN-Lampe am ausgefallenen Router ist selbst nicht erreichbar. Am sichersten ist Zigbee.
- **Ohne Farbe geht es auch:** aus heißt gut, schwach leuchten heißt Gelb, hell leuchten heißt Rot. Eine Lampe,
  die man nicht dimmen kann, leuchtet nur bei Rot und nachts bei „schwach leuchten“ gar nicht.
- Eine Steckdose mit Lampe daran wird mit dem HA-Helfer „Gerätetyp eines Schalters ändern“ zur Lampe.

**Einstellungen**

| Einstellung | Ab Werk | Wirkung |
|---|---|---|
| Grün leuchten, solange alles gut ist | an | An: Die Lampe gehört der Ampel. Aus: Du benutzt sie normal; nur bei Gelb und Rot wird sie übernommen, danach leuchtet sie eine Minute grün und ist wieder wie vorher |
| Nachts | schwach, 22 bis 7 Uhr, 5 % | schwach leuchten, nichts anzeigen oder wie am Tag |
| Helligkeit am Tag | 60 % | |
| Wieder einschalten, wenn die Lampe ausgeht | aus | Für LEDs, die sich selbst ausschalten, zum Beispiel in einem Wandschalter nach dem Antippen |
| Nur anzeigen, wenn | leer | Für Lampen, die manchmal etwas anderes zeigen, zum Beispiel die Mülltonne von morgen: Solange die Bedingung nicht stimmt, lässt die Ampel die Lampe in Ruhe. Zusammen mit „Wieder einschalten“ übernimmt sie danach von selbst, wenn die andere Anzeige die Lampe ausschaltet |

Schaltest du die Lampe von Hand aus, bleibt sie aus, bis sich die Farbe ändert oder die Nacht endet.

**Ohne Lampe:** Der Sensor `sensor.openwrt_network_light` passt auf jedes Dashboard (Karte „Kachel“). Zustand
und Symbol sagen auch ohne Farbe, was los ist, zum Beispiel „Rot: kein Internet“.

## Wann welche Farbe

Es gilt der erste passende Fall. Alles stammt aus dem, was die Integration ohnehin abfragt; es gibt keinen
zusätzlichen Router-Aufruf. Was welche Messung behaupten darf, steht in [status-claims.md](status-claims.md).

| Grund (`reason`) | Farbe | Bedingung |
|---|---|---|
| `line_down` | rot | Hauptrouter meldet „getrennt“, und das Internet antwortet nicht |
| `no_answer` | rot | Hauptrouter ist verbunden, das Internet antwortet nicht |
| `main_down`, `all_routers_down` | rot | Hauptrouter oder kein Router antwortet, und das Internet antwortet nicht. Antwortet der Hauptrouter nicht, prüft Home Assistant das Internet selbst; läuft es, ist das `router_down` (gelb) |
| `main_restart` | gelb | Hauptrouter hat gerade neu gestartet |
| `router_down` | gelb | Ein Router antwortet nicht (nach drei Versuchen), das Internet läuft |
| `wifi_off` | gelb | Alle WLANs sind aus, obwohl vorher eines an war; nicht während der [WLAN-Nachtruhe](wifi-night-rest.md) |
| `router_refused` | gelb | Ein Router lehnt die Anmeldung ab, sein Zustand ist unbekannt |
| `slow` | gelb | Seit fünf Minuten über 100 ms und mehr als doppelt so langsam wie im Schnitt der letzten sieben Tage |
| `ok` | grün | nichts davon, und das Internet ist gemessen |

**Kein Flackern:** Etwas muss zwei Minuten lang gestört sein, bevor die Farbe schlechter wird, und eine Minute
lang wieder gut, bevor sie besser wird. Weil die Router etwa einmal in der Minute gefragt werden, zeigt die Lampe
einen Internet-Ausfall nach etwa zwei bis drei Minuten, einen fehlenden Router nach etwa fünf.

Attribute: `message` (der Satz, deutsch oder englisch nach der Sprache von Home Assistant), `reason`, `routers`
(betroffene Router), `since` (seit wann die Farbe gilt).

## Grenzen

- **Internet-Test gesperrt:** Hat der Test von Home Assistant an diesem Anschluss noch nie eine Antwort bekommen, gibt es kein
  Grün, auch wenn die Leitung verbunden ist. Der Sensor ist dann „unbekannt“ und die Lampe aus. Gelb und Rot, etwa bei einem
  fehlenden Router oder einer getrennten Leitung, kommen trotzdem. Hintergrund:
  [Entscheidung](plans/2026-12-30-netz-ampel-gruen.md).
- Ohne Messung gibt es keine Farbe. Nach einem Neustart von Home Assistant ist der Sensor kurz „unbekannt“; ein
  Problem von vorher bleibt stehen, bis neu gemessen ist. Bleibt er zehn Minuten ohne Aussage, geht die Lampe aus.
- Antwortet beim Start von Home Assistant gar kein Router, gibt es den Sensor erst, wenn einer antwortet.
- Startet Home Assistant mitten in einer Störung neu, ist vergessen, wie die Lampe vorher war. Eine Farblampe geht
  danach aus, eine Lampe ohne Farbe bleibt, wie sie ist.
- Schwacher Empfang einzelner Geräte färbt die Ampel nicht. Das zeigt die Ansicht „Einfach“.
- Bleibt eine LED dunkel, obwohl die Automation läuft: Manche Wandschalter haben einen eigenen Schalter wie „LEDs aus“,
  der alles sperrt.
- Manche Lampen runden die Helligkeit beim Zurückstellen. Nanoleaf Shapes waren danach um etwa 1 % dunkler.
- Läuft Home Assistant selbst nicht, ändert sich die Lampe nicht.
