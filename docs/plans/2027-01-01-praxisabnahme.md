# Praxisabnahme nach der Qualitätsphase Q8 bis Q14

Stand: 2027-01-01. **Nichts aus diesem Plan ist ausgeführt.** Er ersetzt Teil B des
[Abschlusses von Q1 bis Q7](2026-12-31-qualitaetsphase-abschluss.md). Die Messwerte und Entscheidungen dort bleiben
als Geschichte stehen; gearbeitet wird nach diesem Plan.

Was sich gegenüber dem alten Teil B geändert hat:

- Der alte Text nannte B1 bis B3 „nur lesen“. Das stimmt nur für B1. **B2 schaltet eine Einstellung ein**
  (Aufzeichnung), **B3 löscht Daten und braucht einen Neustart.** Beides sind Eingriffe und stehen hier als solche.
- „Alles löschen“ ist keine Standardreaktion auf einen Fund mehr. Bei einem Fund wird angehalten und entschieden.
- Die Schwellen für rpcd sind Vorschläge und werden vor der Messung am jeweiligen Gerät bewertet.
- Neu sind P4 (Update über HACS in einer Testinstanz), P7 (Ausfall und Wiederkehr) und die Voraussetzungen unten.

## Voraussetzungen für jeden Termin

Vor dem ersten Schritt schriftlich festhalten (eine Zeile je Punkt genügt):

| Punkt | Inhalt |
| :--- | :--- |
| Instanz und Geräte | Welches Home Assistant, welche Router. Ein Ja für einen Router gilt nicht für andere Router mit demselben WLAN-Namen |
| Erlaubte Handlungen | Je Fall: nur ansehen, Einstellung ändern, löschen, neu starten, Router ändern |
| Zeitfenster | Beginn, Ende, wer dabei ist |
| Zugang ohne das Testnetz | Kabel oder ein zweites WLAN, das der Test nicht anfasst |
| Wiederherstellung | Aktuelle Sicherung von Home Assistant; bei Router-Schritten eine Router-Sicherung |
| Abbruchkriterien | Aus der Tabelle des Falls, vorher gelesen |
| Zuständig | Wer entscheidet bei einem Fund |

Dazu gilt immer:

- Kein Schritt während eines Router-Updates.
- Vor jedem Neustart von Home Assistant [docs/ha-update-check.md](../ha-update-check.md) beachten. Arbeitet ein
  anderes Projekt in derselben Instanz oder läuft ein 3D-Druck (auch wenn sein Zustand unklar ist), **kein Neustart.**
- Berichte enthalten nur Summen und erfundene Namen. Keine Adressen, Gerätenamen, WLAN-Namen, Schlüssel, Rohprotokolle.
- Jedes Ergebnis kommt mit Datum nach `docs/TODO-ARCHIV.md`, ein Abbruch mit Grund nach `TODO.md`.

## P1 · Speicher von rpcd über 24 Stunden

**Art des Eingriffs:** nur lesen. Auf dem Router entsteht höchstens eine Datei unter `/tmp`.

| | |
| :--- | :--- |
| Wo | Hauptrouter und ein Access Point, Abfragetakt unverändert, heutige Rechte-Datei |
| Wie | Je Router 25 Messungen, Stunde 0 bis 24, in die Vorlage [Praxis-24h.csv](qualitaet-q8-q14/Praxis-24h.csv): Prozessnummer (`pidof rpcd`), Laufzeit des Routers, `VmRSS` aus `/proc/<pid>/status`, offene Dateien (`ls /proc/<pid>/fd \| wc -l`), Dauer der Abfrage und Wiederholungen aus der Diagnose der Integration, Ausfälle, Last |
| Auswerten | Nur bei gleicher Prozessnummer: Stunde 1 gegen Stunde 24, dazu der Verlauf über mehrere Stunden bei ähnlicher Last. Ein einzelner Spitzenwert oder Wachstum bei wechselnder Last ist kein Beleg für ein Leck |
| Vorschlag für „in Ordnung“ | höchstens 2 MB über Stunde 1 und unter 10 MB gesamt. Vor der Messung am Gerät bewerten (ein Router mit vielen Diensten liegt höher) |
| Abbruch | Wechsel der Prozessnummer: Reihe als unterbrochen markieren. Über 30 MB, mehr als 1 MB je Stunde über drei Stunden, „Out of memory“ im Router-Log oder Netzprobleme: Messung beenden, Ursache klären |
| Rückweg | Keiner nötig. **Keine automatischen Neustarts von Diensten.** Wenn nötig, die Integration für diesen Router deaktivieren (stoppt die Abfragen) |
| Nachweis | Die ausgefüllte Vorlage ohne Adressen, je Router eine Zeile Ergebnis |

## P2 · Protokoll nach einem Tag

**Art des Eingriffs:** ändert eine Einstellung („Router-Meldungen aufheben“ wird eingeschaltet). Nur mit Einwilligung
und in einer Instanz, in der das gewollt ist.

| | |
| :--- | :--- |
| Vorher | Eingespielte Version notieren. Einschalten, dann auf der Seite prüfen, dass die Einstellung als gespeichert gemeldet wird |
| Nach 24 Stunden ansehen | Zahl der Einträge, Größe, Lücken; die Dateien unter `.storage/openwrt_router_router_log/` nur lokal |
| Erwartet | Größe im einstelligen MB-Bereich. In den Dateien kein Gerätename, keine MAC, keine Adresse aus dem Heimnetz, IPv6 nur als Netz. Dateien 0600, Ordner 0700. Keine Warnung „Router log not tidied“ |
| Abbruch | Unzulässige Daten oder starkes Wachstum: **keine Auszüge weitergeben**, Aufzeichnung ausschalten und prüfen, dass das Ausschalten als gespeichert gemeldet wird (seit Q9 sagt die Seite, wenn es das nicht ist) |
| Rückweg | Schalter aus. Das löscht nichts. Über Löschen entscheidet der Zuständige nach dem Fund, nicht der Plan |
| Nachweis | Summen: Einträge, Größe, Lücken, älteste Zeile je Klasse |

## P3 · Protokoll nach sieben Tagen

**Art des Eingriffs:** löscht die Einträge eines Testgeräts; ein Neustart von Home Assistant ist ein eigener,
getrennt freizugebender Schritt.

| | |
| :--- | :--- |
| Ansehen | Wie P2, dazu das Alter der ältesten Zeile je Klasse |
| Löschen | Nur **ein freigegebenes, erfundenes oder eigens dafür benutztes Testgerät** über „Ein Gerät löschen“. Meldet die Seite, dass die Vollständigkeit nicht prüfbar ist (Zuordnung verloren, seit Q9), anhalten |
| Danach | Nach zehn Minuten erneut suchen. Nach einem **getrennt genehmigten** Neustart noch einmal |
| Abbruch | Das Gerät taucht wieder auf oder die Löschung ist unklar: anhalten. **Keine pauschale Löschung** |
| Grenze | Eine Woche belegt die Fristen von 7 und 14 Tagen höchstens knapp, die von 30 und 90 Tagen nicht |
| Erst danach | „KI darf mitlesen“ nur, wenn P2 und P3 bestanden sind, und dann prüfen, dass kein Name und keine Adresse ankommt |

## P4 · Installation und Update über HACS

**Art des Eingriffs:** nur in einer **eigenen Testinstanz** mit erfundenen oder simulierten Routern. Nicht in der
produktiven Instanz.

| Schritt | Erwartet | Abbruch | Rückweg |
| :--- | :--- | :--- | :--- |
| Neuinstallation der Zielversion | Integration lädt, Startassistent läuft durch, keine Reparaturmeldung | Integration lädt nicht | Testinstanz verwerfen |
| Update vom direkten Vorgänger | Vorher und nachher gleich: Geräte, Entitäten, `unique_id`, Entitäts-IDs einer Beispielautomation, Optionen, Rechte der Routen. Keine Entität mit `_2`. Panel neu ohne Leeren des Cache | Kennung fehlt, doppelt oder anders; Rechte geändert | Sicherung der Testinstanz zurückspielen |
| Update von einem älteren unterstützten Stand | wie oben | wie oben | wie oben |
| Reparaturen und Log | Keine neue Meldung; „Cannot deploy ACL“ nur, wo die Rechte-Datei wirklich fehlt | Rechte-Datei eines Routers geändert, ohne dass jemand zugestimmt hat | Option „Rechte automatisch einrichten“ aus |

Nachweis: Tabelle vorher und nachher mit Zahlen, die Liste der verglichenen Kennungen bleibt lokal.

## P5 · Bedienung und Hilfsmittel

**Art des Eingriffs:** ansehen und bedienen mit erfundenen Daten; Schritte, die etwas ändern, sind genannt.

Getrennt erfassen: Companion-App, Safari auf dem iPhone, Android, Tastatur am Rechner, Bildschirmleser.

| Schritt | Erwartet | Abbruch |
| :--- | :--- | :--- |
| „Einfach“ und „Experte“ öffnen, jede Karte aufklappen | Nichts ragt über den Rand, jede Karte ist mit der Tastatur erreichbar, der Fokus ist sichtbar | Bedienung blockiert |
| Panel nach einem Update einmal normal neu laden | Neues Panel ohne Leeren des Cache | Altes Panel bleibt |
| Geräteliste lange offen lassen | Immer der neueste Stand; bei „dauert länger“ ein Knopf „Erneut versuchen“ (Q11) | Liste springt auf einen älteren Stand |
| Aufwecken, wenn Home Assistant nicht antwortet (nur mit eigenem Gerät) | Hinweis, erst nachzusehen, ob das Gerät wach ist; kein Rat, sofort noch einmal zu senden | Unklare Bestätigung: **nicht blind wiederholen** |
| Doppeltipp auf Knöpfe, die etwas ändern (ändert etwas) | Ein Auftrag, nicht zwei | Doppelter Auftrag |
| Widerruf von Aufzeichnung oder KI-Zugriff (ändert eine Einstellung) | Seite sagt „gespeichert“ oder klar, dass es nach einem Neustart wieder an sein kann | Unklare Meldung |

Für Abbildungen nur erfundene Daten.

## P6 · Firewall und WLAN an einem echten Access Point

**Art des Eingriffs:** ändert einen Router für Minuten. **Jeder Schritt braucht ein eigenes Ja.** Nur an einem
ausdrücklich freigegebenen, vom übrigen Netz getrennten Test-Access-Point, nie am Hauptrouter. Der Zugang zum Router
läuft über einen Weg, den der Test nicht anfasst.

| Schritt | Erwartet | Abbruch | Rückweg |
| :--- | :--- | :--- | :--- |
| Vorschau ansehen (ändert nichts) | Genau die freigegebenen Router und WLANs. Ein gemeinsamer WLAN-Name betrifft alle Router, die ihn ausstrahlen | **Unerwartete weitere Ziele: schon hier abbrechen** | – |
| Firewall-Regel auf Probe, nicht bestätigen | Wächter löst nach 180 Sekunden aus; alte Regeln zurück; `uci changes firewall` leer. Getrennt notieren: Auslösen des Wächters, Rückkehr der Regeln, Rückkehr des Dienstes, erste funktionierende Verbindung | Router nach vier Minuten nicht erreichbar | Der vorher geprüfte lokale Weg (Kabel); Neustart des Routers, nichts war gespeichert |
| Dieselbe Regel behalten, dann „Rückgängig“ | „gespeichert“, Eintrag in „Änderungen“, danach wieder weg | Ein Router „unklar“ | Regel in LuCI löschen oder Datei aus der Sicherung |
| WLAN-Passwort im Test-WLAN, **Bestätigung unterbrochen** (Ablauf unten; Passwort gibt der Nutzer ein) | Wächter frühestens 242 Sekunden nach dem Umstellen; altes Passwort gilt; das WLAN **sendet** wieder (mit einem Gerät prüfen, nicht nur am Status) | WLAN bleibt stumm. Oder Home Assistant meldet „gespeichert“: Die Unterbrechung kam zu spät, der Fall gilt als **nicht geprüft** | Lokaler Weg: `wifi up` oder Neustart. Ist schon gespeichert: Passwort auf demselben Weg zurückstellen |
| Vorbereiten, während das WLAN noch hochfährt | Die Integration wartet höchstens zwölf Sekunden oder bricht vor der Änderung mit Grund ab: „startet gerade oder sendet nicht“ oder „sagt gerade nicht vollständig, welche WLANs dort senden“ (Q10) | Änderung, obwohl ein WLAN nicht beobachtet wird | wie oben |
| WLAN-Passwort ohne Unterbrechung: **Home Assistant behält es von selbst** | Alle freigegebenen Router „gespeichert“, Liste der Geräte, die das neue Passwort brauchen | „gemischt“: je Gerät den Zustand prüfen | **Kein automatischer zweiter Versuch.** Je Router den vorher geprüften Weg |

### WLAN-Passwort: So bleibt die Bestätigung wirklich aus

Berichtigt am 2027-01-01. Anders als bei der Firewall gibt es beim WLAN-Passwort **keinen Knopf zum Behalten.** Home
Assistant bestätigt selbst, sobald alle Router zweimal nacheinander mit dem neuen Passwort senden, frühestens rund 18
Sekunden nach dem Umstellen. **Das Panel oder die App zu schließen verhindert das nicht,** der Ablauf läuft in Home
Assistant weiter. Wer nur das Panel schließt, hat danach das neue Passwort gespeichert und den Rückweg nicht geprüft.

Der Rückweg des Routers wird nur geprüft, wenn Home Assistant ihn nach dem Umstellen nicht mehr erreicht:

1. Vorher am Test-Access-Point über den lokalen Weg (zum Beispiel ein Rechner direkt am Kabel) anmelden und den Stand
   ansehen: `cat /tmp/ha-wifi-password/result` gibt es noch nicht oder es steht ein altes Ergebnis darin.
2. Ändern starten. Sobald das Panel „Nachsehen, ob alle Router damit senden“ zeigt, **die Verbindung zwischen Home Assistant und dem
   Test-Access-Point trennen** (dessen Netzwerkkabel ziehen), innerhalb von zehn Sekunden. Nur dieses Kabel, kein
   anderes Gerät. Der lokale Weg bleibt.
3. Über den lokalen Weg warten, bis in `/tmp/ha-wifi-password/result` das Wort `reverted` steht. Steht dort `confirmed`,
   war es zu spät: abbrechen, Passwort zurückstellen, als nicht geprüft eintragen.
4. Mit einem Gerät im Test-WLAN anmelden, mit dem **alten** Passwort. Steht das Kabel noch offen, hat das Gerät dabei
   kein Internet; es zählt nur die Anmeldung.
5. Kabel wieder einstecken. Erreicht Home Assistant den Router bis 285 Sekunden nach dem Umstellen, steht er mit dem
   alten Passwort da, sonst als „unklar“. Beides ist in diesem Fall richtig.

Getrennt davon ist der Rückweg, den Home Assistant **selbst anstößt,** weil ein Router nicht mit dem neuen Passwort
sendet. Er kommt nach etwa 150 Sekunden und prüft den Wächter nicht. In der Notiz beide Fälle auseinanderhalten.

Die automatischen Tests ersetzen diesen Schritt nicht: Die virtuelle Maschine benutzt im regulären Lauf ein Fenster von
75 Sekunden (einmal, in Q3, lief sie mit 240), das Modell zählt die Zeit nur. An einem echten Gerät ist das Fenster von
240 Sekunden noch nie gelaufen.

Die früher gemessenen 198 und 252 Sekunden „bis zur Rückkehr“ enthalten die Zeit nach dem Auslösen des Wächters
(Dienst startet, Funk kommt hoch). Deshalb die vier Zeitpunkte getrennt notieren, das Zeitlimit wird nicht angepasst.

## P7 · Ausfall und Wiederkehr

**Art des Eingriffs:** nur beobachten. **Keine absichtliche Unterbrechung einer laufenden Anlage für diesen Bericht.**
Ein eigens freigegebener Test an einem Testgerät ist möglich.

| | |
| :--- | :--- |
| Anlass | Ein Ausfall, der von selbst passiert, oder ein getrennt freigegebener an einem Testgerät |
| Festhalten | Uhrzeit und betroffene Geräte (als Rollen: Hauptrouter, Access Point 1). Dann vergleichen: Netz-Ampel, Internet-Protokoll, Wochenbericht, Karte und Panel während des Ausfalls und nach der Wiederkehr |
| Erwartet | Alle Stellen sagen dasselbe; nichts steht als laufend da, das nicht gemessen ist; nach der Wiederkehr kein Rest |
| Zusätzlich | Einen Router in Home Assistant einzeln neu laden: danach in der Diagnose `configuration_api.probes_running` gleich 0, im Log kein „Task was destroyed but it is pending“ |
| Abbruch | Unklare Zuordnung: **keine Ursache behaupten**, nur notieren |

## Ergänzungen nach Q9 bis Q12 (gegengelesen am 2027-01-01)

Diese Punkte kommen zu den Fällen oben dazu. Sie ändern nichts an Voraussetzungen, Abbruch und Rückweg.

| Fall | Zusätzlich ansehen | Woher |
|---|---|---|
| P2, P3 | Aufzeichnung einmal ausschalten und wieder einschalten. In den Einstellungen des Protokolls darf danach kein Hinweis „nicht gespeichert“ stehen bleiben. Bei „Ein Gerät löschen“ auf den Hinweis achten, dass ältere Einträge nicht geprüft werden konnten | Q9 |
| P5 | „Aufwecken“ und das Speichern eines Gerätenamens bei schlechter Verbindung: Es muss „noch keine Bestätigung“ stehen, ohne Knopf zum Wiederholen. Ein Enterprise-Reiter ohne Antwort zeigt nach 90 Sekunden einen Satz mit „Erneut versuchen“ | Q11 |
| P6 | Beim WLAN-Passwort zwei Zeiten je Router stoppen: vom Zurücknehmen bis zur Meldung „zurück“ und bis sich ein Gerät wieder anmelden kann (in der virtuellen Maschine rund 35 Sekunden Abstand). Lehnt der Router mit „Dort startet ein WLAN gerade oder sendet nicht“ ab, ist das ein Ergebnis und kein Fehler des Tests: nichts wurde geändert. Dasselbe gilt für „Sagt gerade nicht vollständig, welche WLANs dort senden“. Ein WLAN auf einem Radarkanal gibt in der Minute des Zuhörens keine Auskunft und wird so lange abgelehnt | Q10, Korrektur vom 2027-01-01 |
| P7 | Nach dem Neuladen eines einzelnen Routers im Diagnose-Download nachsehen: `configuration_api.probes_running` gleich 0; `probes_void` darf größer als 0 sein (verworfene späte Antworten) | Q12 |

## Was dieser Plan nicht abdeckt

- Die gesperrten Funktionen (Internet-Pause, Router ersetzen, DHCP außer festen Adressen, Schreibweg und Automatik
  der Selbstheilung). Sie bleiben gesperrt und haben eigene Abnahmen in [TODO.md](../../TODO.md).
- Volle Platte an einer echten Instanz. Das wird nur mit nachgestelltem Schreibfehler getestet
  (`tests/test_timed_access_proven_q8.py`), nie durch wirkliches Füllen einer Platte.
- Funkabdeckung und das Wiederverbinden einzelner Geräte über längere Zeit.

## Stand der Durchführung

| Fall | Ablauf vorbereitet | Durchgeführt |
| :--- | :--- | :--- |
| P1 · 24 Stunden rpcd | ja | nein |
| P2 · Protokoll nach Tag 1 | ja | nein |
| P3 · Protokoll nach Tag 7 | ja | nein |
| P4 · Installation und Update | ja | nein |
| P5 · Bedienung und Hilfsmittel | ja | nein |
| P6 · Firewall und WLAN | ja | nein |
| P7 · Ausfall und Wiederkehr | ja | nein |
