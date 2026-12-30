# Netz-Ampel: Was darf „Grün“ heißen?

Stand: 2026-12-30 · Aus dem Code-Audit · **Entschieden am 2026-12-30 vom Nutzer: Variante A, umgesetzt.** Der Text darunter ist die
Vorlage und beschreibt den Stand davor.

## Worum es geht

Die Ampel zeigt Grün mit dem Satz „Alles in Ordnung: Das Internet läuft und alle Router antworten.“ Das stimmt nicht in
jedem Fall. Es gibt Anschlüsse, an denen der Internet-Test von Home Assistant noch nie eine Antwort bekam, zum Beispiel weil
eine Firewall ihn sperrt. Meldet der Hauptrouter dort „Leitung verbunden“, ist die Ampel trotzdem grün. Belegt ist dann nur
die Leitung, nicht das Internet.

| Stelle | Aussage |
|---|---|
| `lamp_model.assess` | `no_test` mit bekanntem Hauptrouter ergibt `green` / `ok` |
| `tests/test_network_light.py` | hält genau das fest: „the test is blocked here, but the line is up“ |
| `docs/network-light.md`, Tabelle | Grün nur, wenn „das Internet gemessen“ ist |
| Prüfskript des Audits | erwartet bei `no_test` keine Farbe |

Verhalten und Test passen zusammen, die Beschreibung passte nicht. Deshalb ist das kein Fehler, den man still behebt,
sondern eine Entscheidung.

## Wann das vorkommt

- `no_test`: Der Test hat **noch nie** geklappt, die Leitung ist verbunden. Klappt er ein einziges Mal, kommt dieser Zustand
  nie wieder; ein späterer Fehlschlag ist dann `no_answer` und rot.
- `unclear`: Der Test schlägt fehl, der Hauptrouter meldet aber fließende Daten (ab 100 kbit/s Download). Das ist ein Beleg
  aus einer zweiten Quelle. Grün ist hier richtig und bleibt in allen Varianten.

## Die Varianten

| | Anzeige bei `no_test` | Dafür | Dagegen |
|---|---|---|---|
| **A (empfohlen)** | keine Farbe, Sensor „unbekannt“ | Grün ist immer belegt | Wo der Test gesperrt ist, bleibt die Lampe dunkel, solange sonst nichts auffällt |
| B | Grün wie heute, aber mit eigenem Grund und Satz „Leitung verbunden, das Internet ist hier nicht prüfbar“ | Lampe bleibt an | Aus der Entfernung sieht man den Unterschied nicht |
| C | wie heute, nur die Beschreibung ist berichtigt | keine Änderung für bestehende Automationen | Der Satz „Das Internet läuft“ ist dort nicht belegt |

Rot kommt in keiner Variante in Frage: Ein gesperrter Test ist kein Ausfall. Gelb und Rot aus anderen Gründen (Leitung
getrennt, Router fehlt) bleiben in allen Varianten.

## Was sich mit A ändern würde

- **Betroffen** sind nur Anschlüsse, an denen der Test noch nie klappte. Alle anderen sehen keinen Unterschied.
- **Lampen-Vorlage:** Sie wartet zehn Minuten auf eine Aussage und schaltet dann aus. Die Vorlage selbst bleibt gleich.
- **Verzögerungen:** zwei Minuten bis zur schlechteren, eine Minute bis zur besseren Farbe. Beide bleiben.
- **Neustart:** Grün wird schon heute nicht wiederhergestellt, Gelb und Rot bleiben bis zur neuen Messung. Bleibt gleich.
- **Eigene Automationen,** die auf `green` warten, bekämen an solchen Anschlüssen `unknown`. Das gehört ins Änderungsprotokoll.
- **Aufwand:** eine Bedingung in `lamp_model.py`, ein Fall in `tests/test_network_light.py`, Tabelle und Grenzen in
  `docs/network-light.md`. Entität, Attribute und Werte bleiben.

Umgesetzt mit einer Ergänzung: Endet an einem solchen Anschluss eine Störung (der fehlende Router antwortet wieder), wird der
Sensor nach einer Minute „unbekannt“, statt noch bis zu zehn Minuten Gelb zu melden. Die Lampe geht danach nach den üblichen
zehn Minuten ohne Aussage aus.
