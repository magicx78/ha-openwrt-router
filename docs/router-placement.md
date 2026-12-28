# Hilfe beim Aufstellen der Router

Ein Rundgang mit dem Handy zeigt, in welchen Räumen der WLAN-Empfang schwach ist und wo ein weiterer Router
hilft. Karte „Router richtig aufstellen“ in „Einfach“, dieselbe Karte mit dBm, Router und Band in „Experte“ unter
Enterprise, „Aufstellen“. Beides nur für Administratoren, weil die Seite zeigt, an welchem Router ein Gerät hängt.

## So geht es

1. Panel auf dem Handy öffnen, das Handy ist im WLAN. „Rundgang starten“.
2. In einen Raum gehen, Namen wählen (Vorschläge sind die Bereiche von Home Assistant), „Raum messen und
   speichern“ tippen und kurz stehen bleiben, bei aktivem Handy etwa zehn Sekunden. Der Empfang, der beim Gehen
   angezeigt wird, zählt allein nicht: Die Karte sagt, was gespeichert ist, auch nach „Rundgang beenden“.
   Lädt die Seite dabei neu, etwa weil das Handy das Netz oder die App wechselt, geht der Rundgang dort weiter.
3. Klappt eine Messung 45 Sekunden lang nicht, steht der Raum als „Kein stabiles WLAN“ in der Liste. Ohne jede
   Verbindung wird das nachgetragen, sobald das Handy wieder im WLAN ist; man kann schon weitergehen.
4. Nach einigen Räumen steht unter „Das hilft“, was zu tun ist.

## Welches Gerät ist das Handy?

Home Assistant erkennt das Handy an seiner Adresse im Heimnetz. Über einen Namen aus dem Internet, VPN oder einen Proxy
sieht es diese Adresse nicht. Dann hilft ein Device Tracker dieser Integration, der in Home Assistant bei der eigenen
Person eingetragen ist, wenn er zur Art des Geräts passt (iPhone, iPad, Android; das nennt der Browser).

Sonst fragt die Karte, ohne dass man eine MAC-Adresse kennen muss:

- Oben stehen Handys und Tablets mit Name, Router und Empfang, zuerst die Art, auf der die Seite gerade offen ist.
  Dazu zählen Geräte ohne Namen mit privater Adresse, denn die nutzen fast nur Handys und Tablets.
- **„Mein Handy suchen“:** WLAN am Handy aus und nach 5 Sekunden wieder ein, zurück auf die Seite, antippen. Gezeigt
  wird, was sich in den letzten 2 Minuten neu verbunden hat. Dafür liest Home Assistant einmal die WLAN-Liste
  jedes Routers. Meldet ein Router keine Verbindungsdauer, fehlen seine Geräte hier.
- Alle übrigen Geräte stehen eingeklappt darunter.

Hören mehrere Router dasselbe Gerät, steht der mit dem besten Empfang da: Nach einem Wechsel führt der alte es noch
einige Minuten.

## Woher der Wert kommt

Ein Browser darf den WLAN-Empfang des Handys nicht lesen. Gemessen wird darum am Router, der das Handy gerade
bedient (`iwinfo assoclist`): Stärke des letzten empfangenen Pakets und sein Alter.

An sechs Routern geprüft am 2026-12-28, nur lesend, je 15 Abfragen im Sekundentakt:

| Frage | Ergebnis |
|---|---|
| Dauer eines Aufrufs auf dem Router | 6 bis 20 ms je Schnittstelle |
| Schwankung eines aktiven Geräts | im Mittel 3 dB Spannweite, höchstens 7 |
| Ruhendes Gerät | der alte Wert bleibt stehen, bis zu 101 s alt |
| Nach einem Routerwechsel | ein Handy stand gleichzeitig bei zwei Routern, der alte Eintrag bis 19 s alt |

Nicht gemessen: die Dauer aus Home Assistant und das Verhalten beim Gehen.

Daraus folgen die Regeln (`placement_model.py`):

- Die Seite fragt etwa jede Sekunde. Jede Anfrage ist selbst ein Paket vom Handy und macht den Wert frisch.
- Werte, die älter als 2 Sekunden sind, zählen nicht und werden nicht angezeigt.
- Stehen mehrere Router zur Wahl, gilt der, der das Handy zuletzt gehört hat.
- Ein Raum ist der Median aus mindestens 6 Werten desselben Zugangspunkts, höchstens 30 Sekunden alt.
- Stufen wie überall im Panel: gut ab −65 dBm, mittel ab −75 dBm, darunter schwach.

## Was die Karte rät

| Lage | Rat |
|---|---|
| Kein Raum schwach | kein weiterer Router nötig |
| Schwach, das Handy ist aber seit mehr als 3 Minuten an diesem Router | WLAN am Handy aus und an, dann neu messen. Es kann am alten Router hängen geblieben sein. |
| Schwach und bestätigt, ein direkt benachbarter Raum hat mindestens −70 dBm | weiterer Router in diesen Raum |
| Schwach und bestätigt, kein solcher Raum bekannt | weiterer Router auf halbem Weg zum jetzigen Router |
| Kein stabiles WLAN, kein passender Nachbarraum bekannt | weiterer Router näher an den Raum, dort wo der Empfang noch mindestens mittel ist |

Mit nur einem Router gilt ein schwacher Raum sofort als bestätigt. Hört laut `usteer` ein anderer Router das Handy
mindestens 8 dB stärker (`client_stability.sticky_candidates`), nennt die Karte ihn. `usteer` sagt nicht, wie alt
seine Werte sind; es ist nur ein Hinweis zur neuen Messung und ändert den Rat nicht.

## Grenzen

- Der Platz ist eine Schätzung, kein Funkplan: Wände, Stockwerke und Entfernungen kennt die Karte nicht. Die Grenze
  von −70 dBm für die Verbindung des neuen Routers ist angenommen, nicht gemessen.
- Gemessen wird, wie der Router das Handy hört. Das Handy sendet schwächer als der Router und zeigt oft einige dB
  andere Werte. Ein anderes Handy misst anders.
- Ist Home Assistant während einer Messung selbst weg, etwa beim Neustart, sieht das aus wie fehlendes WLAN. Dann den
  Raum neu messen.
- Router, die nur über SSH abgefragt werden oder `iwinfo assoclist` nicht erlauben, liefern hier keinen Wert.

## Technik

| Route (`/api/openwrt_router/placement`) | Zweck |
|---|---|
| `GET` | Geräte im WLAN, Räume, Rat; kein Router-Aufruf |
| `POST /find` | wer sich gerade neu verbunden hat; liest einmal die WLAN-Liste jedes Routers |
| `POST /sample` | ein Messwert; erst der zuletzt bekannte Zugangspunkt, sonst alle Router |
| `POST /room` | die letzten Messwerte als Raum speichern; Werte vom Browser werden nicht angenommen. Mit `unsteady` sagt die Seite nur, dass keine Messung zustande kam: Es zählt der Median aller Router aus höchstens 60 Sekunden; unter 3 Werten oder bei schwachem Median heißt der Raum „kein stabiles WLAN“ |
| `POST /near`, `POST /remove` | Nachbarraum nennen, Räume löschen |

An den Routern wird nichts geändert. Abfragen gibt es nur während eines Rundgangs, höchstens etwa eine je Sekunde;
er endet 15 Minuten nach dem letzten Raum von selbst und ruht, solange die Seite nicht sichtbar ist. Gespeichert werden in
Home Assistant nur Räume (Name, Stärke, Router, Band, Zeit), kein Gerät und keine Adresse. Der laufende Rundgang samt
Adresse des Handys steht nur im Browser dieses Handys und verfällt nach 15 Minuten.

Ansehen ohne Router: `npm run dev`, dann `?placementmock`, `?placementmock=empty`, `?placementmock=nowifi` oder `?placementmock=good`.
