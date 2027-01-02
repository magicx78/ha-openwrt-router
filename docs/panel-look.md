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

## Fehlertexte

Eine Anfrage, die scheitert, zeigt überall denselben Satz. Er kommt aus `brand/plainError.ts`:

| Antwort | Satz |
| :--- | :--- |
| 401 | Die Anmeldung ist abgelaufen. Lade die Seite neu. |
| 403 | Das dürfen nur Administratoren. |
| 404, 410 | Das ist gerade nicht verfügbar. Vielleicht startet Home Assistant oder die Integration neu. … |
| 503 | Die Auswertung startet noch. … |
| 400, 422 | Diese Eingabe geht nicht. Prüfe die Felder. |
| 429 | Das waren zu viele Versuche. Warte eine Minute. |
| 408, 504 | Home Assistant braucht zu lange für die Antwort. Versuche es in einer Minute noch einmal. |
| keine Antwort | Home Assistant antwortet nicht. Prüfe, ob dein Gerät mit dem Netz verbunden ist. |
| alles andere | Das hat nicht geklappt. Versuche es in einer Minute noch einmal. |

- **Kein Code im Satz.** „HTTP 500“ und der Text des Servers stehen nur unter „Technische Angaben“ zum Aufklappen
  (`TechDetail`).
- **Neue Karte:** `ErrorNote` aus `brand/Controls.tsx` mit `plainError(err)`, auf Wunsch mit „Erneut versuchen“.
- **Eigene Gründe einer Karte** (zum Beispiel „Gerade läuft ein Router-Update“) schlägt die Karte zuerst in ihrer eigenen
  Tabelle nach. Für alles andere nimmt sie `plainErrorText(err)` und schreibt keinen eigenen Satz für 403 oder 500.
- Ausnahme: Lehnt der Server eine Eingabe in den Einstellungen der Diagnose ab, steht sein Grund da.
- **Schreiben ohne Antwort ist kein Fehlschlag.** Bei 502, 504 oder abgebrochener Verbindung weiß niemand, ob der Auftrag
  angekommen ist (`isUnconfirmed`). Dann gilt der Zustand „unklar“ aus dem nächsten Abschnitt, nicht der Satz aus dieser
  Tabelle.

Noch mit eigenen Sätzen: Firewall, Router-Updates, Konfiguration, Selbstheilung, Dashboard-Karten. Sie zeigen keinen rohen
Fehler und werden beim nächsten Umbau angeschlossen.

## Zustand einer Aktion

Ein Knopf, der etwas tut, sagt in denselben Worten, wie weit er ist. Die Worte stehen in `brand/actionState.ts`:

| Zustand | Satz | Wann |
| :--- | :--- | :--- |
| prüft | Wird geprüft … | Vorschau oder Test, es ändert sich noch nichts |
| wartet | Wartet auf deine Freigabe. | eine Rückfrage ist offen |
| läuft | Läuft … | die Aktion selbst |
| fertig | Erledigt. | |
| fehlgeschlagen | der Satz aus „Fehlertexte“ | eine klare Ablehnung; mit „Erneut versuchen“ |
| unklar | Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob die Änderung schon angekommen ist. | Schreiben ohne Antwort: 502, 504 oder Verbindung weg. Ohne „Erneut versuchen“, damit nichts doppelt ausgeführt wird |
| nicht verfügbar | Das ist gerade nicht verfügbar. … | 404, 410, 503; noch einmal tippen hilft nicht |
| Rechte fehlen | Das dürfen nur Administratoren. | 403 |

- **Neue Karte:** `useActionState()` aus `brand/useActionState.ts` und darunter `ActionNote` aus `brand/Controls.tsx`. Kein
  eigenes `busy`. `run()` lässt einen zweiten Tipp ins Leere laufen, solange der erste läuft.
- **Eigene Worte** sind erlaubt, wo sie genauer sind („Sendet …“, „Gespeichert.“), über `text`, `done`, `errorText` und
  `unclearText` („Prüfe zuerst, ob das Gerät schon aufgewacht ist.“).
- **Fehlgeschlagen oder unklar** entscheidet `writeFailed()` in `brand/actionState.ts`. Wer `useActionState()` nutzt, bekommt
  es von selbst. Eine Vorschau oder Prüfung (`phase: 'checking'`) ändert nichts und bleibt bei „fehlgeschlagen“.
  Karten mit eigenem `busy` fragen `isUnconfirmed()` aus `brand/plainError.ts` und zeigen dann `UNCONFIRMED_TEXT`, nur beim
  Schreiben, nie bei einem Abruf oder einer Vorschau (`brand/unconfirmedCards.test.mjs`).
- **Dauert es länger als 8 Sekunden,** steht darunter „Das dauert länger als sonst. Es läuft noch, bitte warte.“ Die Aktion
  wird nicht abgebrochen: Eine Änderung am Router darf dauern, und ein Abbruch im Browser hielte sie nicht an.
- **Lesen hat eine Zeitgrenze.** Kommt auf eine lesende Anfrage 90 Sekunden lang keine Antwort, gibt das Panel sie auf
  und zeigt den Satz für „braucht zu lange“ mit „Erneut versuchen“. Schreibende Anfragen haben keine Grenze. Die Grenze
  steht in `brand/readLimit.ts` (`limitRead`). Sie gilt für alles, was über `apiRequest` und `panelRequest` läuft
  (`api.withReadLimit`), für das Laden des Panels, für das Internet-Protokoll und für die Enterprise-Module mit eigenem Abruf
  (Konfiguration, WLAN, Zeitreise, Traffic, Diagnose, Sicherheit). Die Selbstheilung hat ihre eigene Grenze. Noch ohne
  Grenze: Prüfungen, die als POST laufen („Mein Internet geht nicht“).
- **Nie zwei Abrufe derselben Liste nebeneinander.** Eine Liste, die bei jeder Aktualisierung des Panels neu lädt, nimmt
  `useLatestRead()` aus `brand/useLatestRead.ts`: ein Abruf zur selben Zeit, der neueste Wunsch wird nachgeholt, eine
  überholte Antwort wird verworfen, beim Schließen endet der offene Abruf, ein Fehler bietet „Erneut versuchen“ und lässt
  die letzte Liste stehen. Angeschlossen: die Liste aller bekannten Geräte. Ein Takt (alle 60 Sekunden) startet nie einen
  zweiten Abruf neben einem offenen, sonst erscheint der Satz für „braucht zu lange“ nie (`usePolled`, Zeitreise).
- **Eine Antwort von vor dem Umschalten zählt nicht mehr.** Jede Karte, die liest und schreibt, braucht das: Sonst zeigt
  ein Abruf, der vor dem Tipp losging und danach ankommt, wieder den alten Stand. Lädt die Karte mit `useFreshLoad()`, ruft
  sie beim Schreiben `hold()` auf und am Ende die Funktion, die sie dafür bekommt: Der offene Abruf wird aufgegeben, danach
  wird neu gelesen. Hat die Karte einen eigenen Takt, zieht jeder Abruf eine Nummer aus `useReadOrder()` (`ask`, `take`,
  `overtaken`), und nach dem Schreiben folgt `written()`, auch wenn es scheiterte. Beides steht in `brand/latestRead.ts`.
- **Ein zweiter schneller Tipp zählt nicht für das, was eben erst erschienen ist.** Macht ein Tipp Platz für einen anderen
  Knopf an derselben Stelle, bekommt der Behälter, der stehen bleibt, `onClickCapture={useSecondTap()}` (`brand/useSecondTap.ts`:
  eine halbe Sekunde, 24 Pixel, anderes Element). Angeschlossen: „Neue Geräte“ und „Konfiguration“ (Abläufe C18 und C19).
- **In `ConfigModal` bleibt der Fokus im Dialog,** auch wenn ein Schritt den Knopf mit dem Fokus entfernt oder sperrt (Ablauf C20).
  Tab und Umschalt+Tab laufen am Ende des Dialogs vorn bzw. hinten weiter (`enterprise/config/modalFocus.ts`), Escape schließt ihn
  auch nach einem Klick daneben, danach ist der Fokus wieder am Knopf, der ihn geöffnet hat (Abläufe C21 und C22).

Angeschlossen: „Aufwecken“, das Notfallblatt und die Aufzeichnung im [Protokoll](log.md). Der Hook hat einen Test im Browser (zweiter Tipp, „dauert länger“, kein Abbruch, späte Antwort): Abläufe C3 und C4 in
[browser-tests.md](browser-tests.md); C1 und C2 prüfen die Zeitgrenze beim Lesen, C7 bis C9 die Liste der bekannten Geräte, C10 bis C13 „unklar“, C14 fünf weitere Listen ohne doppelten Abruf, C15 und C16 die alte Antwort nach dem Umschalten, L1 bis L3 die Zeitgrenze der sieben Lesewege. Alle anderen Karten haben noch ihr eigenes `busy` und kommen Karte für Karte
dazu, am besten dann, wenn eine Karte ohnehin angefasst wird.

## Messen

`scripts/ux_audit.cjs` öffnet das Panel mit Beispieldaten in fünf Größen (320 bis 1280 px), klappt in „Einfach“ alle Zeilen auf
und geht in „Experte“ durch alle Bereiche. Es zählt Überlauf, zu kleine Knöpfe, Knöpfe ohne Namen, Felder ohne Beschriftung,
Flächen ohne Tastatur, kleine Schrift und Fachwörter. Der Aufruf steht im Kopf der Datei. Mit `--strict` endet es mit einem
Fehler, sobald ein Knopf ohne Namen auftaucht; die Liste `STRICT` wächst mit jedem behobenen Befund aus
[plans/dual-mode-ux-audit.md](plans/dual-mode-ux-audit.md).
