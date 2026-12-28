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
| Schalter | `BigSwitch`: groß, mit „An“, „Aus“ oder „Teils“ als Wort (nie nur Farbe) |
| Kurzer Zustand | `StatePill` mit `on`, `off` oder `warn` |
| Liste | jeder Eintrag ist eine eigene Fläche (`simple-list` und verwandte), keine Haarlinien |
| Mehrere Knöpfe | in eine der Gruppen aus `controls.css` (zum Beispiel `wall-buttons`): Auf dem Handy teilen sie sich die Breite |

- **Höhe:** `--control`, 48 px in „Einfach“, auf dem Handy und bei Bedienung mit dem Finger, sonst 40 px.
- **Leuchten:** Die schräge Fläche liegt in `::before` und nimmt ihre Farbe aus `--fill`. Ein `clip-path` würde das Leuchten
  abschneiden. Die Kontrast-Prüfung (`textContrast.mjs`) rechnet mit `--fill`.
- **Farben** bleiben in `owl-theme.css`.

`brand.test.mjs` prüft: `controls.css` kommt zuletzt, kein anderes Stylesheet ändert `btn-go`, `btn-danger`, `big-switch` oder
`state-pill`, jeder Schalter ist ein `BigSwitch`, und jeder Text hat genug Kontrast.
