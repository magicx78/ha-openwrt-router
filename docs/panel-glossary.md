# Panel: Fachbegriffe erklären

Gepunktet unterstrichene Wörter im Topologie-Panel erklären sich beim Antippen, Anklicken oder mit
Tab und Enter. Es erscheint ein kleines Fenster mit einer Erklärung in Alltagssprache, meist einem
Richtwert und verwandten Begriffen. Escape, „Schließen“ oder ein Tippen daneben schließt es.
Die ganze Liste steht in „Experte“ unter „Einst.“ und in „Einfach“ unter „Hilfe“.

Die Erklärungen folgen der Sprache des Home-Assistant-Profils: Deutsch bei `de…`, sonst Englisch.
Für alle übrigen Texte des Panels gilt dieselbe Regel, siehe [panel-language.md](panel-language.md).

## Aufbau

Code: `custom_components/openwrt_router/frontend/topology/src/glossary/`.

| Datei | Inhalt |
|---|---|
| `terms.ts` | Alle Begriffe, deutsch und englisch, dazu die Beschriftungen, unter denen das Panel sie zeigt. Ohne React und ohne DOM, damit auch die Dashboard-Karten sie nutzen (`termForLabel`, `termText`, `glossaryLang`). |
| `words.ts` | Fachwörter in ganzen Sätzen (deutsch und englisch), für die Zeile „Begriffe:“ in „Einfach“ (`termsIn`). |
| `Glossary.tsx` | `TermLabel` (Beschriftung), `Term` (ein Wort), `TermList` (Liste), `GlossaryProvider` (das eine Fenster, sitzt in `PanelRoot`) |

`TermLabel` steckt in den gemeinsamen Bausteinen für Zeilen, Kennzahlen und Abschnittstitel. Eine
neue Zeile „VLAN“ wird also von selbst antippbar.

**In „Einfach“** stehen Fachwörter auch mitten in Sätzen. Dort bleiben sie normaler Text; unter der geöffneten Karte steht
„Begriffe:“ mit jedem Fachwort, das gerade zu sehen ist (`simple/Fold.tsx` liest den Text der Karte). Eine neue Karte braucht dafür
nichts.

## Regeln

- **Neuer Begriff:** Eintrag in `terms.ts` mit beiden Sprachen und den genauen Beschriftungen.
  Eine Beschriftung gehört zu genau einem Begriff und muss im Panel vorkommen (`glossary.test.mjs`).
- **Neue Abkürzung in „Einfach“:** Ein Test sieht die Texte der Karten durch (nicht die Dialoge, die „Einfach“ mit „Experte“ teilt). Eine Abkürzung braucht einen Eintrag in `terms.ts`
  und `words.ts`, oder sie wird durch ein einfaches Wort ersetzt. Was jeder kennt (WLAN, PDF), steht in einer Liste im Test.
- **Nur genaue Treffer.** Eine falsche Erklärung ist schlechter als keine; nur eine Klammer am Ende
  („Paketverlust (24 Std.)“) wird übergangen.
- **Text:** zuerst, was es ist, höchstens drei kurze Sätze. Im Tipp steht, welcher Wert gut ist oder
  was zu tun ist. Richtwerte müssen zu den Schwellen im Panel passen (Empfang: −65 und −75 dBm).
- **Keine Begriffe in anklickbaren Zeilen.** Ein Knopf im Knopf ist mit der Tastatur nicht bedienbar;
  dort steht eine Zeile „Begriffe:“ über der Liste (`TermList` mit `ids`).
- Tooltips, die nur beim Darüberfahren erscheinen, bleiben reiner Text.

## Entwicklung

`npm run dev:en`, dann `/?lang=en` für die englischen Erklärungen.
