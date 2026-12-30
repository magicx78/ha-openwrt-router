# Panel: ein Aussehen für alle Karten

Knöpfe, Schalter, Häkchen, Zustände und Listen sehen in „Einfach“ und „Experte“ überall gleich aus. Sie kommen aus zwei
Dateien in `custom_components/openwrt_router/frontend/topology/src/brand/`:

- `controls.css`: das Aussehen. Letztes Stylesheet des Panels (`main.tsx`), damit es überall gilt.
- `Controls.tsx`: `BigSwitch` (Schalter) und `StatePill` (Zustand).

Eine neue Karte benutzt diese Bausteine und schreibt keine eigenen Regeln dafür.

## Regeln

| Baustein | So benutzen |
| :--- | :--- |
| Das eine, was hier zu tun ist | `btn-go` zusätzlich zur Knopf-Klasse (`simple-link`, `weekly-button`, …) oder `diag-btn--primary`: gefüllt, schräg, leuchtend. Höchstens einer je Eintrag |
| Alles andere | nur die Knopf-Klasse: gleich hoch, mit Rahmen |
| Einschalten und Ausschalten | Einschalten `btn-go`, Ausschalten ohne; das Bestätigen des Ausschaltens `btn-danger` |
| Endgültig entfernen | `btn-danger`: Rahmen und Schrift in Pink |
| Schalter | `BigSwitch`: schräg, mit „An“, „Aus“ oder „Teils“ als Wort (nie nur Farbe) |
| Kurzer Zustand | `StatePill` mit `on`, `off` oder `warn` |
| Liste | jeder Eintrag ist eine eigene Fläche (`simple-list` und verwandte), keine Haarlinien |
| Zeile, die etwas öffnet | ohne eigene Knöpfe darin: `{...pressable(…)}` (`utils/pressable.ts`). Tabellenzeile oder Zeile mit eigenen Knöpfen: Klasse `row-open`, darin ein Knopf `row-open__btn` um den Namen. Nie nur `onClick` auf `div`, `span` oder SVG |
| Liste in „Experte“ sortieren und speichern | `ListTools` (Auswahl, Pfeil, „CSV“), `sortRows`: Unbekanntes steht immer unten. Tabelle mit Spaltenköpfen: der Kopf ist der Knopf (`stab-head-sort`). Dateien nur mit `saveCsv`: Texte, die eine Tabelle als Formel ausführen oder als Zahl oder Datum lesen würde, bekommen ein `'` davor |
| Mehrere Knöpfe | in eine der Gruppen aus `controls.css` (sonst `btn-row`): Auf dem Handy teilen sie sich die Breite |

- **Breite:** Ein Knopf, der allein steht, ist überall so breit wie sein Text, auch auf dem Handy. Zwei und mehr Knöpfe in einer
  Gruppe teilen sich auf dem Handy die Breite. Ausnahme: „Mein Internet geht nicht“ bleibt am Handy breit.
- **Tabellen mit Knöpfen** werden bis 900 px Breite zu Kacheln (`data-label` je Zelle oder `SwitchTable`), damit kein Knopf
  rechts verschwindet. Reine Zahlentabellen lassen sich schieben und zeigen das am Rand.
- **Überschriften:** Name eines Tabs mit `view-title` (Markenschrift), alles darunter 16 px (`settings-card__heading`).
- **Felder** sind so hoch wie Knöpfe. **Zeichen für „unbekannt“** ist überall „?“.
- **Höhe:** `--control`, 32 px in „Experte“ (Rechner und iPad), 40 px dort auf dem Handy, 44 px in „Einfach“. Nicht größer: 48 px
  auf dem iPad fand der Nutzer „überproportional groß“ (1.80.0). Für den Finger ist die Tippfläche oben und unten je 4 px größer
  als der Knopf. Schalter (`--switch-w`, `--switch-h`) wachsen mit.
- **Textfelder** haben bei Bedienung mit dem Finger 16 px Schrift, sonst vergrößern iPhone und iPad beim Tippen die Seite.
- **Schrift** nie unter 11 px, Zusätze in Listen am Handy 12 px. Nur Zeichnungen (Buchsen, Linien der Karte) haben ihr eigenes Maß.
- **Am Handy zuerst der Inhalt:** Filter stecken in `FilterFold` (bis 760 px hinter einem Knopf, der die aktiven zählt), die Fußleiste
  ist eine Zeile (bis 480 px Breite oder Höhe). `utils/phone.test.mjs` prüft beides und die Schriftgröße.
- **Leuchten:** Die schräge Fläche liegt in `::before` und nimmt ihre Farbe aus `--fill`. Ein `clip-path` würde das Leuchten
  abschneiden. Die Kontrast-Prüfung (`textContrast.mjs`) rechnet mit `--fill`.
- **Farben** bleiben in `owl-theme.css`.

`brand.test.mjs` prüft: `controls.css` kommt zuletzt, kein anderes Stylesheet ändert `btn-go`, `btn-danger`, `big-switch` oder
`state-pill`, jeder Schalter ist ein `BigSwitch`, und jeder Text hat genug Kontrast.

`utils/pressable.test.mjs` prüft: Kein Element reagiert nur auf die Maus. Die wenigen Ausnahmen stehen dort mit dem Weg, der mit der
Tastatur dasselbe tut.
