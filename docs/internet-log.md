# Internet-Protokoll

Wie oft und wie lange war das Internet weg? Im Panel ansehbar, als Datei für den Internetanbieter
speicherbar. Code: `internet_log.py` (Rechnung, ohne Home Assistant), `internet_log_engine.py`
(Anbindung, Speicher), `frontend/topology/src/internetlog/` (Karte und Dateien).

## Wo es steht

- **Einfach:** Karte „Internet-Protokoll“ unter den Routern, mit „Datei für den Anbieter speichern“.
- **Experte:** Tab „Alarme“, unten. Zusätzlich Verfügbarkeit, längster Ausfall, die nicht gezählten
  Zeiten und eine Tabelle (CSV).

Zeiträume: 7, 30, 90 Tage und 1 Jahr. Die Aufzeichnung beginnt mit der Version, die das Protokoll
einführt. Frühere Ausfälle werden nicht nachgetragen, weil niemand weiß, wann damals gemessen wurde.

## Woher die Zahlen kommen

Es gibt **keine zusätzliche Abfrage**. Jede Router-Abfrage öffnet seit jeher eine Verbindung von
Home Assistant ins Internet (TCP zu 8.8.8.8, Port 53), daraus stammt auch der Wert „Ping“. Das
Protokoll merkt sich das Ergebnis. Eine Antwort genügt als Beweis, egal bei welchem Router.

Eine Ausnahme: Scheitert die Abfrage eines Hauptrouters, hat sie auch das Internet nicht geprüft. Dann macht Home
Assistant dieselbe Prüfung einmal selbst, ohne einen Router zu fragen. So steht ein stummer Hauptrouter nicht als
„kein Internet“ da, solange das niemand gemessen hat. Das Ergebnis gilt 330 Sekunden.

Wird ein Router neu geladen, zählt nur noch seine neue Anmeldung. Eine Antwort oder ein Fehler der alten, der erst
danach eintrifft, ändert nichts und löst keine Prüfung aus.

| Zustand | Wann | Zählt als |
|---|---|---|
| Internet lief | Antwort erhalten | verfügbar |
| Internet weg | zwei Prüfungen im Abstand von mindestens 20 s ohne Antwort, keine Antwort dazwischen, und der Hauptrouter hat danach geantwortet; oder der Hauptrouter meldet selbst „keine Verbindung“ und die Prüfung scheitert | Ausfall |
| Router nicht erreichbar | Hauptrouter antwortet Home Assistant nicht, oder er ist gerade neu gestartet (bis 10 Minuten) | nichts |
| Nicht gemessen | Home Assistant lief nicht, Messlücke, Prüfung hier noch nie möglich, oder Prüfung ohne Antwort, obwohl Daten fließen | nichts |

- **Verfügbarkeit** = lief ÷ (lief + weg), abgerundet. Mit einem Ausfall steht nie 100 % da.
- Ein einzelner Fehlversuch ist kein Ausfall.
- Ausfälle, zwischen denen das Internet nicht nachweislich lief, zählen als einer. Startet jemand
  während eines Ausfalls den Router neu, bleibt es ein Ausfall; die Zeit des Neustarts zählt nicht mit.
- Grenzt nicht gemessene Zeit an, heißt es „mindestens“ und „spätestens ab“.
- **Hauptrouter** ist ein Router, dessen eigener WAN-Anschluss verbunden war. Ist keiner bekannt
  (etwa eine Fritz!Box ohne Integration davor), entscheidet nur die Prüfung ins Internet.

## Antwortzeit

Aus derselben Prüfung stammen Antwortzeit (Verbindungsaufbau in Millisekunden) und der Anteil der Prüfungen
ohne Antwort, obwohl der Router selbst geantwortet hat. „Einfach“ zeigt den Schnitt des Zeitraums mit einem
Wort dazu: bis 50 ms schnell, bis 120 ms normal, darüber langsam. „Experte“ zeigt zusätzlich eine Tabelle je
Tag. Die Werte beginnen mit der Version, die sie einführt. In den Dateien für den Anbieter stehen sie nicht.

## Grenzen

- Genauigkeit wie der Abstand der Abfragen: meist etwa eine Minute, bei Last oder SSH-Fallback bis
  fünf. Sehr kurze Ausfälle können fehlen.
- Gemessen wird der Weg von Home Assistant aus. Ist nur 8.8.8.8 gestört, sieht das wie ein Ausfall
  aus, bis der Hauptrouter trotzdem fließende Daten meldet (ab 100 kbit/s Download).
- Geschwindigkeit steht nicht im Protokoll.
- „Ohne Antwort“ zählt Prüfungen, keine Pakete. Ein einzelner Fehlversuch kann auch am Server liegen.
- Bei einem Absturz von Home Assistant gehen bis zu etwa zehn Minuten verloren; sie gelten dann als
  nicht gemessen.

## Speicher und Datenschutz

`.storage/openwrt_router.internet_log`: nur Zeiten, Gründe, die Kennung des Hauptrouters und je Tag fünf Zahlen zur Antwortzeit. 400 Tage,
höchstens 4000 Einträge. Fällt vorn etwas weg, rückt der Beginn der Aufzeichnung nach.

Die Dateien entstehen im Browser und werden nirgends hochgeladen. Sie enthalten Zeiten, Gründe,
Zeitzone und das Messverfahren, keine Namen, Adressen oder Geräte. Die HTML-Datei lässt sich drucken
oder als PDF sichern.

## Schnittstelle

`GET /api/openwrt_topology/internet_log?days=30` (1 bis 400), Rechte wie beim Panel. Innerhalb der
Integration:

```python
from .internet_log_engine import async_get_internet_log

log = async_get_internet_log(hass)  # None ohne geladenen Router
report = log.report(since, until)   # Epoch-Sekunden, nur lesend
```

Das ist die **einzige Ausfallrechnung**; andere Auswertungen (Wochenbericht) nutzen sie mit.
