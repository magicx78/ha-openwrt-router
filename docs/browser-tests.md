# Abläufe im Browser prüfen

29 Abläufe, elf für Laien (A1 bis A11), zwölf für Fachleute (B1 bis B12) und sechs zum Verhalten bei später oder fehlender
Antwort und bei doppeltem Tippen (C1 bis C6), laufen bei jeder Änderung in einem echten
Browser durch. Der Test bedient das Panel wie ein Mensch: antippen, lesen, bestätigen. Er nutzt nur erfundene Beispieldaten und
spricht nie mit einem Router oder mit Home Assistant.

**Was der Test nicht ersetzt:** Er sieht, ob ein Ablauf funktioniert und ob der Rat dasteht. Ob ein Laie den Rat versteht, zeigt nur
ein Mensch. Die Antworten des Servers sind nachgestellt: Ob eine Sperre in
der Integration wirklich zu ist, prüfen die Python-Tests. Was zusätzlich an echten Geräten zu prüfen ist, steht in der letzten Spalte.

## Starten

```bash
scripts/test.sh browser            # alle Abläufe, etwa 40 Sekunden
scripts/test.sh browser laien      # nur eine Datei
```

Nötig sind Node und Playwright mit Chromium. In GitHub ist es der Lauf „browser“ in `.github/workflows/tests.yaml`. Er läuft bei
jedem Pull-Request und soll vor dem Zusammenführen grün sein. Ein Release hält er nicht auf, weil er dafür erst einen Browser
aus dem Internet laden müsste.

## Was jeder Ablauf nebenbei prüft

- Das Panel wirft keinen Fehler und schreibt keinen in die Konsole.
- Es fragt keine fremde Adresse an, alles kommt vom eigenen Rechner.
- Die Seite lässt sich auf dem Handy am Ende des Ablaufs nicht seitlich verschieben.

## Die Abläufe

Laien: Ansicht „Einfach“, Handy (390 × 844), Fingertipp. Fachleute: Ansicht „Experte“, Computer (1280 × 900), nur B11 am Handy.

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
| A11 | Nachsehen, was passiert ist | „Was ist passiert?“: Sätze ohne rohe Meldung, „Nur Probleme“, Suche | nach einer Woche |
| B1 | VLAN untersuchen | VLAN je Port, Firewall-Matrix; der erste Schalter fragt erst um Erlaubnis | Vergleich mit LuCI |
| B2 | Port-Zuordnung nachvollziehen | Herkunft jeder Verbindung; Gerät am Switch-Port und Gerät in der Liste nur mit der Tastatur | Beschriftung am echten Router |
| B3 | Roaming analysieren | Roaming-Prüfung je WLAN, Client-Steuerung | Wechsel mit dem Handy |
| B4 | Traffic-Spitzen untersuchen | Übersicht, Verursacher, Verlauf mit Lücke; keine Geräteadresse zu sehen | Zähler bei Hardware-Beschleunigung |
| B5 | DNS- oder Gateway-Fehler finden | Diagnosekette, Ursache, Messpunkte | echte Ziele |
| B6 | Einstellungen vergleichen | zwei Router, dann die Änderung an einem Router | – |
| B7 | Vorfall nachstellen | Zeitleiste, Zustand, Vergleich | – |
| B8 | Sicherheitsvorfall untersuchen | Bewertung, Belege, Status setzen | – |
| B9 | Plan der Selbstheilung prüfen | gesperrt nur Anzeige, ohne einen Knopf, der etwas auslöst; ohne bestandene Vorabprüfung keine Freigabe | Abnahme je Router |
| B10 | Diagnose exportieren | Internet-Protokoll, Clients, Geräte und Alarme als Tabelle, so gefiltert und sortiert wie in der Liste; Zeitreise als Datei | Download in der App, Öffnen in Excel |
| B11 | „Experte“ am Handy | Filter auf- und zuklappen, der Filter wirkt weiter; Fußleiste aufklappen | mit dem Daumen |
| B12 | Protokoll durchsuchen | Suche über Sätze und Router, Filter, Einzelheiten, CSV; Aufzeichnung ab Werk aus; ohne Administrator nur die Zeitreise | Menge und Lücken über mehrere Tage |
| C1 | Beim Laden kommt keine Antwort | 90 Sekunden „wird geladen“, dann der Satz „braucht zu lange“; in der Zeit nur eine Anfrage; die nächste Abfrage kommt von selbst | Home Assistant unter Last |
| C2 | Eine Karte bekommt keine Antwort | Liste der Kabelgeräte: nach 90 Sekunden ein Satz statt endlosem Warten, der Rest des Panels läuft weiter | – |
| C3 | Ein Knopf wird zweimal getippt | „Aufwecken“: zwei Tipps im selben Augenblick ergeben einen Auftrag; nach 8 Sekunden „dauert länger“; kein Abbruch nach drei Minuten; nach der Antwort geht der nächste Tipp, ein Fehler bietet „Erneut versuchen“ | – |
| C4 | Die Antwort kommt, wenn die Karte schon zu ist | kein Fehler, die nächste Aktion läuft normal | – |
| C5 | „Raum löschen“ wird zweimal getippt | „Router richtig aufstellen“: zwei Tipps im selben Augenblick ergeben einen Auftrag, der nächste Tipp ist ein neuer | – |
| C6 | Doppelklick auf „erlauben“ bei einem neuen Gerät | die Frage nach dem Namen bleibt stehen, entschieden ist nichts; ein Klick auf „Erlauben“ im Formular erlaubt dann | Doppeltipp am Handy (Safari meldet ihn anders) |

## Einen Ablauf ergänzen

- Dateien: `tests/browser/laien.test.mjs`, `fachleute.test.mjs`, `bedienung.test.mjs` (C1 bis C6), Helfer in `kit.mjs`, Start in `run.mjs`.
- Späte Antworten: Eine Antwort in `openInHa` darf eine Funktion sein, die ein Promise liefert; `held()` hält sie fest, bis der Test
  sie losschickt. Die Uhr stellt der Test selbst (`page.clock`), so dauern 90 Sekunden keine 90 Sekunden. Auf eine Anfrage wartet
  `until()`.
- Beispieldaten wählt die Adresse (`?wifipassmock`, alle Namen in `src/main.tsx`). Für Module ohne Beispieldaten öffnet
  `openInHa` das echte Panel-Element mit nachgestellten Antworten von Home Assistant.
- Knöpfe über ihren Namen suchen, nicht über CSS-Klassen. Ändert sich ein Text im Panel, ändert er sich hier mit.
- Einen neuen Ablauf einmal gegenprüfen: Im Panel etwas kaputt machen und sehen, dass er rot wird.
- Einen Ablauf nie überspringen, um grün zu werden: Entweder ist das Panel falsch oder der Test.
