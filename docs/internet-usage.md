# Internet-Nutzung: Wer verbraucht viel, und ist das normal?

Die Einschätzung beantwortet drei Fragen ohne Vorwissen: Ist das gerade viel? Ist das bei uns üblich?
Muss ich etwas tun? Sie läuft von selbst, ohne Einstellung. Ab Version 1.62.0.

- **Einfach:** Karte „Internet-Nutzung“ mit einem Satz, einem Rat, den letzten sieben Tagen und den
  Geräten, die am meisten verbrauchen. Ohne MAC-Adressen.
- **Experte:** dieselbe Einschätzung oben in „Enterprise“ → „Traffic Analytics“ → „Übersicht“, dazu
  Median, höchster Tag, Schwelle, 14 Tage und alle Geräte mit Router, Rate, 1 h, 24 h, 7 Tagen und MAC.

Code: `usage_model.py` (reine Logik), `usage_views.py` (Routen), im Panel `src/usage/`.

## Woher die Daten kommen

**Es gibt keine zusätzliche Router-Abfrage, es wird nichts am Router geändert, und nichts verlässt Home
Assistant.**

| Angabe | Quelle | Voraussetzung |
|---|---|---|
| Menge heute und früher | Tageswerte des [Wochenberichts](weekly-report.md) am Internet-Anschluss | keine |
| Gerade jetzt | Internet-Rate der letzten Abfrage, höchstens 15 Minuten alt | keine |
| Geräte und ihre Mengen | WLAN-Zähler von [Traffic Analytics](traffic-analytics.md) | je Router eingeschaltet |
| „Mehr als sonst um diese Uhrzeit“ | offene Auffälligkeiten von Traffic Analytics | je Router eingeschaltet |

## Wann etwas „mehr als sonst“ ist

Heute wird mit den vollständig gemessenen Tagen davor verglichen (mindestens 80 % des Tages
gemessen; an den Tagen der Zeitumstellung sind das 80 % von 23 oder 25 Stunden).
„Mehr als sonst“ heißt, dass die Menge **alle drei** Grenzen übersteigt:

- das 1,5-Fache des mittleren Tages (Median),
- jeden der verglichenen Tage,
- den mittleren Tag um mindestens 5 GB beim Laden oder 2 GB beim Senden.

Unabhängig davon gilt es als „mehr“, wenn Traffic Analytics am Internet-Anschluss eine offene
Auffälligkeit für diese Uhrzeit hat.

Mit weniger als fünf vollständigen Tagen steht dort „wird noch gelernt“, ohne Messung „nicht bekannt“.
Beides ist nie „normal“. Der laufende Tag wird mit ganzen Tagen verglichen: Er fällt erst auf, wenn er
schon mehr ist.

## Wer ist es?

Ab 5 Mbit/s beim Laden oder 2 Mbit/s beim Senden nennt die Einschätzung den wahrscheinlichen Grund:

- ein WLAN-Gerät, das mindestens die Hälfte der Internet-Rate erreicht,
- mehrere WLAN-Geräte, die das zusammen erreichen,
- vermutlich ein Gerät am Kabel, wenn alle WLAN-Geräte gemessen sind und zusammen unter 30 % liegen,
- sonst nichts.

Es bleibt bei „wahrscheinlich“: Der WLAN-Zähler enthält auch Daten im eigenen Netz, etwa eine Sicherung
auf einen Speicher zu Hause. Geräte am Kabel haben keinen eigenen Zähler.

## „Verbrauch je Gerät messen“

Der Knopf steht für Administratoren da, solange nicht alle Router messen. Er schaltet die Option
`traffic_enabled` an allen Routern ein, dasselbe wie in den Optionen der Integration. Danach:

- kommen die [Traffic-Sensoren](traffic-analytics.md#5-sensoren) in Home Assistant dazu,
- wird der Verlauf mit der Tiefe `standard` gespeichert, wenn für den Router noch keine gewählt ist. Das
  schreibt geschätzt etwa 100 MB am Tag. Auf einer SD-Karte ist `compact` in den Optionen schonender;
  dann fehlt der Geräteverlauf nach einem Neustart.

Ausschalten geht je Router in den Optionen der Integration.

## Benachrichtigung

Bei „mehr als sonst“ kommt das Ereignis `openwrt_router_unusual_usage_event`, höchstens einmal je Tag,
Grund und Richtung. Ohne Automation passiert nichts. Die fertige Vorlage „Internet mehr genutzt als sonst“
steht in der [README](../README.md#-fertige-automationen-blueprints).

| Feld | Bedeutung |
|---|---|
| `date` | Tag |
| `reason` | `day` = Tagesmenge, `now` = Rate gerade (nur mit Traffic Analytics) |
| `directions` | `down`, `up` oder beide |
| `down_bytes`, `up_bytes` | Menge heute, leer ohne Messung |
| `down_limit_bytes`, `up_limit_bytes` | ab hier zählt es als mehr |

Namen und Adressen stehen nicht im Ereignis.

## Datenschutz

- Traffic Analytics speichert Geräte nur unter einem Pseudonym. Erst beim Beantworten einer Anfrage
  werden die Namen dazugesucht. Sie werden nicht gespeichert, und das Pseudonym steht nicht in der Antwort.
- **Folge:** Wer das Panel sehen darf, sieht den Verbrauch je Gerätename. Ab Werk sind das nur
  Administratoren, mit dem für alle freigegebenen Panel auch die anderen Benutzer. Besuchte Seiten oder
  Dienste kennt die Integration nicht.

| Route | Wer |
|---|---|
| `GET /api/openwrt_router/usage` | Administratoren; andere nur bei freigegebenem Panel |
| `POST /api/openwrt_router/usage/enable` | nur Administratoren |

## Entwicklung

`npm run dev`, dann `/?usagemock=<name>` mit `usual`, `more`, `upload`, `off`, `learning` oder `unknown`,
mit `&nonadmin` wie ein normaler Benutzer.

## Nicht geprüft

Getestet mit simulierten Routern und Beispieldaten im Browser, noch nicht am echten Panel.
