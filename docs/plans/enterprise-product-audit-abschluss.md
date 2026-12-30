# Bedienung für Laien und Fachleute: Abschlussbericht

Stand: 2026-12-30, nach Version 1.85.0, alles unter `[Unreleased]`.

Dieser Bericht schließt den Plan in [enterprise-product-audit.md](enterprise-product-audit.md) (Abschnitt 9, Schritte 0 bis 13)
ab. Die Befunde U1 bis U33 stehen in [dual-mode-ux-audit.md](dual-mode-ux-audit.md). Beide Papiere bleiben, wie sie am Anfang
waren; was sich seitdem geändert hat, steht hier.

## 1. Kurz gesagt

- Alle vierzehn Schritte sind auf main. Schritt 6 ist nur zum Teil fertig, der Rest steht in [TODO.md](../../TODO.md).
- Kein Riegel wurde geöffnet, keine Entitäts-ID geändert, kein neuer Aufruf am Router gebaut. An echten Routern wurde nichts
  geändert.
- Geprüft ist alles mit Tests und im Browser mit Beispieldaten. An einer echten Anlage, mit einem echten Handy, mit einem
  Bildschirmleser und mit einer Person ohne Vorwissen ist nichts davon geprüft.

## 2. Was gemacht wurde

| Schritt | Ergebnis | Pull-Request | Nicht geprüft |
| :--- | :--- | :--- | :--- |
| 0 | Mess-Skript `scripts/ux_audit.cjs`: 191 Messungen in fünf Größen | 349 | – |
| 1 | Fehlermeldungen in Alltagssprache, Code nur unter „Technische Angaben“ (`brand/plainError.ts`) | 349 | echte Anlage |
| 2 | Einrichtung: Hinweis „Anmeldedienst antwortet nicht“ verständlich, Befehle für neue und alte OpenWrt-Versionen | 346 | echter Router |
| 3 | „Experte“ ohne Maus: Zeilen, Geräte-Punkte, Seitenfenster | 348 | Bildschirmleser |
| 4 | „Einfach“: Kachel „WLAN“ und „Du musst nichts tun“ | 350 | echtes Panel |
| 5 | „Was möchtest du tun?“ mit sieben Aufgaben, „Alle Router jetzt sichern“ | 350 | echte Sicherung |
| 6 | Gemeinsame Worte für laufende Aktionen, 90 Sekunden Zeitgrenze beim Lesen. Angeschlossen sind zwei Karten | 353 | Hook im Browser |
| 7 | Sprung „In „Experte“ öffnen“ und der Name aus „Einfach“ im Tab | 350 | – |
| 8 | Fachwörter in „Einfach“ erklären sich, mit neuen Erklärungen | 350 | – |
| 9 | Handy: Fußleiste und Filter zum Aufklappen, kleinste Schrift 11 px | 355 | echtes Handy |
| 10 | Sortieren in Clients, Geräte, Stabilität; CSV für Clients, Geräte, Alarme | 355 | CSV in Excel, Speichern in der App |
| 11 | Seite zur WLAN-Funkanalyse, TODO-Liste gebündelt | 347 | – |
| 12 | 21 Abläufe, davon 20 im echten Browser, neuer Lauf „browser“ in GitHub | 351, 355 | was nur an Geräten geht |
| 13 | Dieser Bericht | – | – |

Für jeden Pull-Request war vor dem Merge eine zweite, unabhängige Durchsicht vereinbart, und die CI war jeweils grün.

## 3. Gemessen: vorher und nachher

Dasselbe Skript, dieselben Beispieldaten, dieselben 191 Stellen (20 in „Einfach“, 171 in „Experte“).

| Was | Vorher | Nachher |
| :--- | :--- | :--- |
| Inhalt ragt aus dem Bild („Experte“) | 30 Stellen | 0 |
| Zeile reagiert nur auf die Maus („Experte“) | 42 Stellen | 6 Stellen, alle in der Topologie |
| Eingabefeld ohne Namen („Experte“) | 12 | 0 |
| Knopf ohne Namen | 0 | 0 |
| Etwas ragt aus dem Bild („Einfach“) | 0 | 0 |

Zu den sechs Stellen in der Topologie: Die Router-Karte öffnet sich mit der Tastatur über ihren Kopf. Das Skript zählt die
Karte trotzdem, weil es nur das angeklickte Element ansieht. Das ist eine Schwäche des Skripts, kein Fund am Panel.

Kleine Tippflächen lassen sich nicht sauber vergleichen. Das Skript zählt seit Schritt 1 erklärte Wörter im Satz getrennt
(`inline`), vorher steckten sie in derselben Zahl. Nachher: in „Einfach“ keine zu kleine Tippfläche außer erklärten Wörtern,
in „Experte“ 50 Stellen, die meisten in der Topologie.

## 4. Antworten auf die Fragen des Auftrags

| Frage | Antwort |
| :--- | :--- |
| Was ist fertig? | Alles aus Abschnitt 3 des Plans mit „fertig“ oder „Hardware offen“, dazu die Schritte 0 bis 5 und 7 bis 12 |
| Was ist nur teilweise fertig? | Schritt 6: Die gemeinsamen Worte gibt es, aber nur „Aufwecken“ und das Notfallblatt nutzen sie. Die Zeitgrenze gilt nicht für sieben Tabs unter „Experte“ mit eigenem Abruf |
| Was ist geplant? | Nichts Neues. Offen sind Prüfungen an Geräten und Freigaben durch den Nutzer |
| Was ist überholt? | Im Plan Abschnitt 5.2 bis 5.4. Die TODO-Liste ist in Schritt 11 gebündelt worden, gelöscht wurde nichts ohne Beleg |
| Was wurde verbessert? | Abschnitt 2 und 3 hier |
| Was fehlt für Laien? | Eine echte Person, die es ausprobiert. Ein Bildschirmleser-Durchgang. Der Rest von Schritt 6. Fünf Bereiche haben noch eigene Sätze für Fehler: Firewall, Router-Updates, Konfiguration, Selbstheilung, Dashboard-Karten |
| Was fehlt für Fachleute? | Rollen, mehrere Standorte, Routen-Ansicht, Zurückspielen einer Sicherung per Klick, VLAN anlegen (L14 im Plan, je ein eigener Plan). Die vier gesperrten Funktionen |
| Welche Prüfungen an Geräten? | Plan, Abschnitt 6, und die Gruppe „Braucht die echte Anlage“ in TODO.md |

## 5. Weiter gesperrt

Unverändert, jeder Riegel öffnet erst nach einer Prüfung am echten Router und mit einem Ja des Nutzers:

- Adressbereich, Optionen und Verteiler ändern (DHCP). Feste Adressen sind frei.
- Internet-Pause je Gerät.
- Router ersetzen. Die Vorschau geht.
- Selbstheilung: Schreibweg und Automatik.

## 6. Die nächsten Aufgaben

1. **Eine Person ohne Vorwissen** die Aufgaben A1 bis A10 aus dem zweiten Papier (Abschnitt 5, „Für Laien“) am echten Panel
   machen lassen. Das ersetzt kein Test.
2. **Am echten Handy und mit einem Bildschirmleser** durch „Einfach“ und „Experte“ gehen.
3. **Rest von Schritt 6:** die übrigen Karten an `useActionState` anschließen, die Zeitgrenze für die sieben Tabs mit eigenem
   Abruf.
4. **Die vier Riegel** einzeln abnehmen, zuerst die Internet-Pause am Hauptrouter.
5. **Release** mit allem aus `[Unreleased]`.
