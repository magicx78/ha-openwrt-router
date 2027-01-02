# Panel und Dashboard-Karten: Deutsch und Englisch

Das Topologie-Panel und die vier Dashboard-Karten folgen der Sprache des Home-Assistant-Profils:
Deutsch bei `de…`, sonst Englisch. Dazu gehören auch Datum, Uhrzeit und Zahlen (`5,0` oder `5.0`).

- **Panel:** Ein Wechsel der Sprache im Profil wirkt sofort.
- **Karten:** Ein Wechsel wirkt, wenn die Seite neu geladen wird.
- **Nicht übersetzt:** eigene Namen und Notizen, Texte aus dem Log des Routers und der Name des
  Panels in der Seitenleiste („Netzwerk“, wenn Home Assistant selbst auf Deutsch steht, sonst „Network“; für alle Benutzer gleich).

## Für neue Texte

Im Quelltext stehen die Texte weiter auf Deutsch, ohne Hilfsfunktion:

```tsx
<p>{count} von {total} Routern laufen</p>
```

Dazu gehört ein Eintrag in `frontend/topology/i18n/en/<bereich>.json`. Werte sind von 0 an nummeriert
und dürfen im Englischen anders stehen oder fehlen:

```json
"{0} von {1} Routern laufen": "{0} of {1} routers running"
```

| Wert | Bedeutung |
|---|---|
| `"text"` | der englische Text |
| `null` | auf Englisch gleich |
| `{"text": "{0} device{1}", "in": {"e": "s"}}` | `in` übersetzt Wörter, die in den Platzhaltern dieses einen Textes stehen |

- Ein deutscher Text steht nur einmal im Katalog, egal in welcher Datei; ein doppelter Eintrag bricht
  den Bau ab. Braucht eine Quelldatei ein anderes Wort als der Rest („Router“ als Überschrift ist
  „Routers“), steht es in `_overrides.json` unter dem Pfad dieser Datei.
- **Einzahl und Mehrzahl getrennt schreiben,** auch wenn sie im Deutschen gleich sind:
  ``n === 1 ? '1 Router' : `${n} Router```.
- **Zahlen und Zeiten** mit `num()` oder `toLocaleString('de-DE', …)`; `'de-DE'` wird auf Englisch zu
  `'en-GB'`. Kein `.replace('.', ',')`.
- **Sätze, die das Backend auf Deutsch speichert** (Security Center, Ereignisse eines Routers), stehen in
  `utils/serverText.ts`.
- Erklärungen der Fachbegriffe bleiben zweisprachig in `glossary/terms.ts`
  ([panel-glossary.md](panel-glossary.md)).

`npm test` (in der CI über `tests.yaml`, lokal `scripts/test.sh frontend`) prüft in `i18n/i18n.test.mjs`:
Jeder Text hat einen englischen, kein Eintrag ist übrig, die Platzhalter passen, und der übersetzte
Quelltext besteht die Typprüfung.

## So funktioniert es

`i18n/transform.mjs` ist ein Vite-Plugin. Beim Bau der englischen Fassung tauscht es die Texte im
Quelltext aus. Die deutsche Fassung bleibt dadurch unverändert, und zur Laufzeit wird nichts nachgeschlagen.

| Datei in `frontend/dist/` | Inhalt |
|---|---|
| `topology-panel.js` | kleiner Lader, den Home Assistant für das Panel lädt; holt eine der zwei Fassungen |
| `topology-bundle.js`, `topology-bundle.en.js` | Panel deutsch, englisch |
| `router-cards-loader.js` | kleiner Lader für die Karten, auf jeder Seite von Home Assistant |
| `router-cards.js`, `router-cards.en.js` | Karten deutsch, englisch |

| `index.html` | Seite für `npm run preview`, Home Assistant benutzt sie nicht |

`npm run build` baut alle sieben. Es leert den Ordner nicht: Eine Datei, die kein Bau mehr erzeugt, von Hand löschen. Danach neue `_PANEL_VERSION` und `_CARDS_VERSION` setzen; die Prüfsumme
in den Tests gilt für den Lader und beide Fassungen zusammen. Ansehen beim Entwickeln: `npm run dev` deutsch,
`npm run dev:en` englisch.

## Passt das Gebaute zum Quelltext?

Die sieben Dateien sind eingecheckt, und genau sie bekommen die Nutzer. Ob sie zum Quelltext daneben gehören, prüft
`scripts/check_panel_build.mjs`: Es kopiert den Quelltext in einen leeren Ordner außerhalb des Repos, installiert die Pakete
nach `package-lock.json` (`npm ci`), baut und vergleicht die Dateiliste und jedes Byte mit `frontend/dist/`. Im Repo ändert es nichts.

```bash
scripts/test.sh panel-build   # nur diese Prüfung, etwa 30 Sekunden, braucht Internet für die Pakete
scripts/test.sh frontend      # Typprüfung, npm test und danach diese Prüfung
```

In GitHub läuft sie mit Node 24 im Lauf „frontend“ bei jedem Pull-Request und vor jedem Release. Rot heißt: eine Datei fehlt,
ist übrig oder weicht ab, jeweils mit Namen. Dann neu bauen wie oben. Wer den Quelltext ändert und noch nicht gebaut
hat, sieht sie lokal ebenfalls rot. Kommt eine Datei dazu, gehört sie in die Liste `SHIPPED` im Skript.

`tests/panel_build/panel_build.test.mjs` prüft die Prüfung selbst an absichtlich veränderten Kopien und dazu, dass jede Fassung
ihre Sprache spricht.
