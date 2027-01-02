# Abläufe im Browser prüfen

53 Abläufe, elf für Laien (A1 bis A11), zwölf für Fachleute (B1 bis B12), dreiundzwanzig zum Verhalten bei später oder fehlender
Antwort und bei doppeltem Tippen (C1 bis C23), vier zu Sicherungen von Hand (D1 bis D4) und drei für jeden der sieben Lesewege (L1 bis L3), laufen bei jeder Änderung in einem echten
Browser durch. Der Test bedient das Panel wie ein Mensch: antippen, lesen, bestätigen. Er nutzt nur erfundene Beispieldaten und
spricht nie mit einem Router oder mit Home Assistant.

**Was der Test nicht ersetzt:** Er sieht, ob ein Ablauf funktioniert und ob der Rat dasteht. Ob ein Laie den Rat versteht, zeigt nur
ein Mensch. Die Antworten des Servers sind nachgestellt: Ob eine Sperre in
der Integration wirklich zu ist, prüfen die Python-Tests. Was zusätzlich an echten Geräten zu prüfen ist, steht in der letzten Spalte.

## Starten

```bash
scripts/test.sh browser            # alle Abläufe, etwa zwei Minuten
scripts/test.sh browser laien      # nur eine Datei
```

Nötig sind Node und Playwright mit Chromium. In GitHub ist es der Lauf „browser“ in `.github/workflows/tests.yaml`. Er läuft bei
jedem Pull-Request und soll vor dem Zusammenführen grün sein. Seit der Qualitätsphase Q13 wartet auch ein Release auf ihn,
wie auf alle Läufe aus `tests.yaml` ([release-ablauf.md](release-ablauf.md)).

## Was jeder Ablauf nebenbei prüft

- Das Panel wirft keinen Fehler und schreibt keinen in die Konsole.
- Es fragt keine fremde Adresse an, alles kommt vom eigenen Rechner.
- Die Seite lässt sich auf dem Handy am Ende des Ablaufs nicht seitlich verschieben.

## Die Abläufe

Laien: Ansicht „Einfach“, Handy (390 × 844), Fingertipp. Fachleute: Ansicht „Experte“, Computer (1280 × 900), nur B11 am Handy.
C10 und C15 laufen viermal: deutsch und englisch, je 360 und 1280 Pixel breit. C16 läuft einmal je Karte.

| Nr. | Ablauf | Was der Test tut | Zusätzlich an echten Geräten |
| :--- | :--- | :--- | :--- |
| A1 | Ersten Router hinzufügen | Dialog von Home Assistant, deshalb in Python: `tests/test_setup_guide.py` geht alle Schritte durch, auch falsches Passwort und fehlende Rechte | ja, einmal an einem neuen Router |
| A2 | Internetstatus verstehen | Kachel lesen, „Mein Internet geht nicht“, vier Ursachen mit ihrem Satz, Rat; „Geht mein WLAN?“ und „Muss ich etwas tun?“ | bei einem echten Ausfall |
| A3 | WLAN-Problem erkennen | „Mein WLAN ist langsam“, WLAN-Abstimmung und „Geräte am besten Router“ öffnen, „Sorgenkinder“ meldet sich | ja |
| A4 | Instabiles Gerät finden | „Sorgenkinder“: jedes Gerät hat Grund oder Vermutung und einen Rat | nach einer Woche |
| A5 | Neues Gerät einordnen | Namen geben, erlauben, zurücknehmen | mit dem eigenen Handy |
| A6 | Gäste-WLAN nutzen | QR-Code zeigen, Größe prüfen, verbergen | QR-Code scannen |
| A7 | WLAN-Passwort ändern | alle vier Schritte bis zur Liste der fehlenden Geräte; gesperrt geht es nicht weiter | erster echter Lauf |
| A8 | Router-Update vorbereiten | Prüfung, Hinweise lesen, abbrechen | – |
| A9 | Sicherung anlegen | Stand und „Alle Router jetzt sichern“ in „Einfach“, von Hand sichern in „Experte“ | – |
| A10 | Eine Fehlermeldung verstehen | Aussetzer, Fehler beim ersten Laden, abgelaufene Anmeldung, fehlende Erlaubnis | – |
| A11 | Nachsehen, was passiert ist | „Was ist passiert?“: Sätze ohne rohe Meldung, „Nur Probleme“, Suche; ein Tag, der sich nicht ganz lesen lässt, wird genannt | nach einer Woche |
| B1 | VLAN untersuchen | VLAN je Port, Firewall-Matrix; der erste Schalter fragt erst um Erlaubnis | Vergleich mit LuCI |
| B2 | Port-Zuordnung nachvollziehen | Herkunft jeder Verbindung; Gerät am Switch-Port und Gerät in der Liste nur mit der Tastatur | Beschriftung am echten Router |
| B3 | Roaming analysieren | Roaming-Prüfung je WLAN, Client-Steuerung; die Fragen vor „Nachbar-WLANs suchen“ und „Automatische Kanalwahl einschalten“ mit der Tastatur: Fokus in der Frage, Escape bricht ab, Fokus wieder am Knopf | Wechsel mit dem Handy |
| B4 | Traffic-Spitzen untersuchen | Übersicht, Verursacher, Verlauf mit Lücke; keine Geräteadresse zu sehen | Zähler bei Hardware-Beschleunigung |
| B5 | DNS- oder Gateway-Fehler finden | Diagnosekette, Ursache, Messpunkte | echte Ziele |
| B6 | Einstellungen vergleichen | zwei Router, dann die Änderung an einem Router; „Verschlüsselung einrichten“ mit der Tastatur: Fokus im Dialog, Escape schließt nur, solange nichts getippt ist, Fokus wieder am Knopf | – |
| B7 | Vorfall nachstellen | Zeitleiste, Zustand, Vergleich | – |
| B8 | Sicherheitsvorfall untersuchen | Bewertung, Belege, Status setzen | – |
| B9 | Plan der Selbstheilung prüfen | gesperrt nur Anzeige, ohne einen Knopf, der etwas auslöst; ohne bestandene Vorabprüfung keine Freigabe | Abnahme je Router |
| B10 | Diagnose exportieren | Internet-Protokoll, Clients, Geräte und Alarme als Tabelle, so gefiltert und sortiert wie in der Liste; Zeitreise als Datei | Download in der App, Öffnen in Excel |
| B11 | „Experte“ am Handy | Filter auf- und zuklappen, der Filter wirkt weiter; Fußleiste aufklappen | mit dem Daumen |
| B12 | Protokoll durchsuchen | Suche über Sätze und Router, Filter, Einzelheiten, CSV; Aufzeichnung ab Werk aus; ein Schalter, der sich nicht speichern lässt; „Gerät löschen“ nach verlorenen Einstellungen; beschädigte Tage stehen über der Liste, getrennt von „Ältere laden“; ohne Administrator nur die Zeitreise | Menge und Lücken über mehrere Tage |
| C1 | Beim Laden kommt keine Antwort | 90 Sekunden „wird geladen“, dann der Satz „braucht zu lange“; in der Zeit nur eine Anfrage; die nächste Abfrage kommt von selbst | Home Assistant unter Last |
| C2 | Eine Karte bekommt keine Antwort | Liste der Kabelgeräte: nach 90 Sekunden ein Satz statt endlosem Warten, der Rest des Panels läuft weiter | – |
| C3 | Ein Knopf wird zweimal getippt | „Aufwecken“: zwei Tipps im selben Augenblick ergeben einen Auftrag; nach 8 Sekunden „dauert länger“; kein Abbruch nach drei Minuten; nach der Antwort geht der nächste Tipp, ein Fehler bietet „Erneut versuchen“ | – |
| C4 | Die Antwort kommt, wenn die Karte schon zu ist | kein Fehler, die nächste Aktion läuft normal | – |
| C5 | „Raum löschen“ wird zweimal getippt | „Router richtig aufstellen“: zwei Tipps im selben Augenblick ergeben einen Auftrag, der nächste Tipp ist ein neuer | – |
| C6 | Doppelklick auf „erlauben“ bei einem neuen Gerät | die Frage nach dem Namen bleibt stehen, entschieden ist nichts; ein Klick auf „Erlauben“ im Formular erlaubt dann | Doppeltipp am Handy (Safari meldet ihn anders) |
| C7 | Eine alte Antwort kommt nach der neuen | Liste aller bekannten Geräte: nie zwei Abrufe zugleich, der neueste Stand bleibt stehen | – |
| C8 | Die Liste bekommt keine Antwort | nach 90 Sekunden ein Satz und „Erneut versuchen“; der Knopf bringt die aktuelle Liste | – |
| C9 | Liste zu, wieder auf, Ansicht gewechselt | kein Abruf bleibt offen, keine alte Antwort taucht auf | – |
| C10 | „Aufwecken“ ohne Bestätigung (504) | ein Auftrag; „noch keine Bestätigung“ statt „gescheitert“, kein „Erneut versuchen“; deutsch und englisch, 360 und 1280 Pixel | hinter einem echten Proxy (Nabu Casa) |
| C11 | Verbindung bricht ab, dann eine klare Ablehnung | erst „unklar“, dann der Grund (403, 500) mit „Erneut versuchen“; nie ein zweiter Auftrag von selbst | – |
| C12 | Die Antwort 504 kommt, wenn die Liste schon zu ist | kein Hinweis in der neuen Ansicht, kein zweiter Auftrag | – |
| C13 | Namen speichern ohne Bestätigung (504) | „noch nicht bestätigt“ statt „nicht gespeichert“, ein Auftrag | – |
| C14 | Fünf Karten ohne Antwort (Internet-Pause, Änderungen, WLAN-Nachtruhe, Urlaubsmodus, Neue Geräte) | 80 Sekunden lang kein weiterer Abruf neben dem offenen, danach genau einer je Karte | – |
| C15 | Nachtruhe ausschalten, während ein Abruf offen ist | die Antwort von vor dem Ausschalten kommt danach an: die Karte bleibt aus, genau ein Auftrag; deutsch und englisch, 360 und 1280 Pixel | – |
| C16 | Dasselbe bei sieben weiteren Karten (Internet-Pause, Urlaubsmodus, Änderungen, Neue Geräte, Internet-Nutzung, Wochenbericht, Verbindung der Router) | die alte Antwort ändert nichts mehr, genau ein Auftrag je Karte | – |
| C17 | Protokoll: ein Schalter wird abgelehnt, der nächste gleich danach getippt | der Stand von vor dem zweiten Auftrag ändert nichts mehr, zwei Aufträge | – |
| C18 | Zwei schnelle einzelne Tipps auf „erlauben“ bei einem neuen Gerät | wie C6: die Frage nach dem Namen bleibt, entschieden ist nichts; ein Tipp danach erlaubt | – |
| C19 | Zwei schnelle Tipps auf einen Router in „Konfiguration“, 360 Pixel | der Router geht auf, der zweite Tipp trifft „Jetzt sichern“ nicht | – |
| C20 | Exportieren und Wiederherstellung vorbereiten nur mit der Tastatur | nach jedem Schritt ist der Fokus im Dialog, Escape schließt ihn | – |
| C21 | Exportieren und Wiederherstellung vorbereiten, in jedem Schritt einmal mit Tab und einmal mit Umschalt+Tab herum | der Fokus verlässt den Dialog nie, beide Richtungen erreichen dieselben Knöpfe; Escape schließt, der Fokus ist wieder am Knopf | – |
| C22 | Klick neben „Archive verschlüsseln“ (der Dialog bleibt offen) | Umschalt+Tab führt wieder hinein, Escape schließt | – |
| C23 | Erste Sicherung eines Routers kommt zu früh (429, 30 Sekunden) | beide Knöpfe „Jetzt sichern“ bis zum Ablauf gesperrt, auch nach Schließen und Öffnen des Routers; kein Auftrag von selbst, zwei Klicks im selben Augenblick ergeben einen | – |
| D1 | „Alle Router jetzt sichern“ in „Einfach“, für einen Router kommt HTML oder `{}` zurück | nicht bestätigt statt gesichert, der andere Router zählt, kein zweiter Auftrag; „Versionsliste ansehen“ öffnet die Liste | – |
| D2 | Die Übersicht der Sicherungen lädt einmal und beim zweiten Mal nicht, in beiden Ansichten | der alte Stand bleibt und ist gekennzeichnet, „Neu laden“ holt den neuen | – |
| D3 | „Jetzt sichern“ in „Experte“ mit vier Antworten | bestätigt, unvollständig, fehlgeschlagen und nicht bestätigt sind vier verschiedene Sätze, je Klick ein Auftrag | echte Sicherung |
| D4 | Sicherung zu früh (429, 30 Sekunden), Wechsel von „Einfach“ nach „Experte“ und zurück | derselbe Router wartet in beiden Ansichten, der andere bleibt frei; nach Ablauf frei, kein Auftrag von selbst | – |
| L1 | Ein Leseweg bekommt keine Antwort | je Leseweg (Konfiguration, WiFi Intelligence, Zeitreise, Traffic Analytics, Netzwerkdiagnose, Security Center, Internet-Protokoll): bis 89 Sekunden kein weiterer Abruf daneben, nach 90 Sekunden der Satz und „Erneut versuchen“; der Knopf fragt neu, eine klare Antwort ersetzt den Satz | Home Assistant unter Last |
| L2 | Die Antwort kommt kurz vor der Grenze | nach 85 Sekunden gilt sie, die Grenze meldet sich danach nicht mehr | – |
| L3 | Der Bereich wird verlassen, während der Abruf offen ist | die späte Antwort zeigt nichts, der verlassene Bereich fragt nicht weiter | – |

## Einen Ablauf ergänzen

- Dateien: `tests/browser/laien.test.mjs`, `fachleute.test.mjs`, `bedienung.test.mjs` (C1 bis C23), `lesewege.test.mjs`
  (L1 bis L3), `sicherungen.test.mjs` (D1 bis D4), Helfer in `kit.mjs`, Start in `run.mjs`. `kit.test.mjs` ist kein Ablauf: Es prüft die Wartehilfe `until()` selbst.
- Englisch und Breite: `flow(name, { lang: 'en', width: 360 }, …)`. `run.mjs` startet dafür ein zweites, englisches Panel.
- Abgebrochene Verbindung: Eine Antwort in `openInHa` darf `LOST` sein. Ein Schlüssel `irgend/eine/route/*` beantwortet
  alles darunter.
- Mit gestellter Uhr in Schritten von höchstens 10 Sekunden vorgehen und dazwischen kurz warten: Die Antworten des
  eigenen Rechners brauchen echte Zeit, sonst meldet das Panel selbst „braucht zu lange“.
- Späte Antworten: Eine Antwort in `openInHa` darf eine Funktion sein, die ein Promise liefert; `held()` hält sie fest, bis der Test
  sie losschickt. Die Uhr stellt der Test selbst (`page.clock`), so dauern 90 Sekunden keine 90 Sekunden. Auf eine Anfrage wartet
  `until()`.
- `until(prüfung, 'worauf')` wartet höchstens fünf Sekunden. Die Prüfung darf ein Promise liefern (`() => knopf.isEnabled()`),
  es zählt sein Ergebnis, und nie laufen zwei Prüfungen zugleich. Wirft sie oder wird sie abgelehnt, endet der Ablauf sofort mit dem Grund.
- Beispieldaten wählt die Adresse (`?wifipassmock`, alle Namen in `src/main.tsx`). Für Module ohne Beispieldaten öffnet
  `openInHa` das echte Panel-Element mit nachgestellten Antworten von Home Assistant.
- Knöpfe über ihren Namen suchen, nicht über CSS-Klassen. Ändert sich ein Text im Panel, ändert er sich hier mit.
- Einen neuen Ablauf einmal gegenprüfen: Im Panel etwas kaputt machen und sehen, dass er rot wird.
- Einen Ablauf nie überspringen, um grün zu werden: Entweder ist das Panel falsch oder der Test.

## Abtippen: jeden Knopf in „Experte“

`tests/browser/abtippen.mjs` gehört nicht zu den Abläufen oben und läuft nicht bei jeder Änderung, es dauert zu lange. Es
geht die Ansicht „Experte“ Bereich für Bereich durch (neun Hauptbereiche und jeden Enterprise-Reiter) und nutzt nur die
Beispieldaten des Panels.

```bash
node tests/browser/abtippen.mjs                        # deutsch, 1280 Pixel, alle Bereiche
node tests/browser/abtippen.mjs --lang en --width 360  # englisch am Handy
node tests/browser/abtippen.mjs --area Firewall        # nur Bereiche mit diesem Wort, immer neu
node tests/browser/abtippen.mjs --area Firewall --most 200,60,40 --budget 2000  # offene Fälle schließen
node tests/browser/abtippen.mjs --report               # was im Zwischenstand steht
```

Für jeden Knopf, Schalter, Haken und jede Klappzeile:

1. **ein Tipp:** welche Aufträge gehen ans Backend, was öffnet sich, wirft die Seite einen Fehler;
2. **zwei Tipps** im Abstand von 120 ms: derselbe schreibende Auftrag geht nie doppelt hinaus;
3. **Tastatur:** Enter oder Leertaste wirkt wie der Tipp. Was sich geöffnet hat, wird wieder geschlossen (Escape,
   „Abbrechen“, „Schließen“), und das Schließen sendet nichts. Bei einem echten Dialog zählt auch, wo der Fokus liegt.
   Ist der Knopf mit seinem Fenster verschwunden (ein verwandter Fachbegriff), genügt ein Knopf der Seite;
4. **abgelehnt:** Das Backend lehnt den schreibenden Auftrag ab. Erwartet ist eine Meldung, kein Absturz.

Getippt wird nur, was jemand sehen kann: Knöpfe in einem zugeklappten Bereich zählen nicht, auch wenn der Browser
ihnen eine Größe gibt (`checkVisibility`). Was sich nach einem Tipp öffnet, wird genauso getippt, drei Ebenen tief. Von gleichnamigen Knöpfen (eine Zeile je Gerät)
werden zwei geprüft, die übrigen stehen als Hinweis im Ergebnis.

**Zwischenstand.** Nach jedem Bereich schreibt der Lauf eine Datei außerhalb des Repos
(`~/.cache/ha-openwrt-router/abtippen/<Sprache>-<Breite>.json`, anders mit `--state`). Darin stehen Revision, Prüfsumme
des Panel-Quelltexts, Sprache, Breite und je Bereich: Zahl der Knöpfe und Eingaben, jeder Dialog oder Aufklappbereich mit
Ergebnis, die letzte Aktion, Befunde, Hinweise und offene Fälle mit ihrem Weg. Ein unterbrochener Lauf (Strg+C) macht beim
nächsten Start beim ersten unfertigen Bereich weiter. Hat sich der Quelltext des Panels geändert, gelten alle Bereiche als
ungeprüft. `--fresh` beginnt von vorn.

**„fertig“ heißt durchgetippt, nicht fehlerfrei.** Ein fertiger Bereich kann Befunde (`findings`) und offene Fälle (`open`)
haben. Beide Listen gehören zu genau einem Stand (Revision, Quelltext, Sprache, Breite). Der Lauf nennt die betroffenen
Bereiche am Ende und im Bericht und endet dann mit Code 1. Erst beide Listen leer heißt: nichts gefunden und nichts offen.
Die meisten offenen Fälle sind Knöpfe über der Obergrenze je Ebene (80, 8, 4). `--most` hebt sie an, am besten je Bereich
mit `--area`.

Zwei Befunde sind angesehen und kein Fehler. Sie bleiben trotzdem in der Liste, der Lauf filtert nichts weg:

- **Konfiguration, „Löschen …“ einer Sicherung:** Das Schließen sendet `reject`. Das ist Absicht, der Dialog zieht damit seine
  eigene, unbenutzte Freigabe zurück.
- **Neue Geräte, „Testnachricht senden“ zweimal:** Der Lauf tippt im Abstand von 120 ms, die Beispielantwort kommt nach 150 ms.
  Auf einem langsamen Rechner trifft der zweite Tipp den wieder freien Knopf. Solange die Antwort aussteht, geht nur ein Auftrag raus.

**Grenzen.** Der Lauf sieht, was gesendet wird und was sich öffnet, nicht, ob ein Satz verständlich ist. „Hinweise“ muss ein
Mensch ansehen. Ein Knopf, der nur die Anzeige ändert (Filter), hat keine messbare Wirkung und wird nur einmal getippt.
