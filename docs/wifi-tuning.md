# WLAN-Abstimmung: alle Router als ein WLAN

Die WLAN-Abstimmung betrachtet alle eingerichteten Router gemeinsam. Sie baut auf dem Kanalplan auf
(WiFi Intelligence, „Kanalplan“) und beantwortet drei Fragen:

1. Wie gut sind die Router aufeinander abgestimmt?
2. Welche Änderungen wären sicher, welche muss eine Fachperson entscheiden, welche macht Software nie?
3. In welcher Reihenfolge ändert man, damit es zwischendurch nie schlechter wird?

**Stand dieser Version: nur Anzeige.** Die Integration stellt keinen Kanal um. Der automatische Lauf
ist gebaut und mit simulierten Routern getestet, aber gesperrt (siehe „Automatik“).

## Wo steht es?

| Ansicht | Ort | Inhalt |
|---|---|---|
| Einfach | Karte „WLAN-Abstimmung“ | Ein Satz zum Zustand, sieben Angaben in Alltagssprache, kein Knopf |
| Experte | Enterprise → „WLAN-Abstimmung“ | Jeder Schritt mit Klasse, Gründen, Reihenfolge und Rückweg; gemessene Überschneidungen; Hinweise zu Kanalbreite, Sendeleistung, Roaming; Nachbar-WLANs je Kanal; Suche starten |

Beide lesen dieselbe Antwort (`GET /api/openwrt_router/enterprise/wifi/tuning`), die Zahlen sind
gleich. Lesen darf, wer WiFi Intelligence lesen darf. Die Zahl der Überschneidungen ist die des
Kanalplans und der Reparaturmeldung.

## Klassen

| Klasse | Bedeutung |
|---|---|
| Sicher automatisch | Normales Funkmodul, Zielkanal überall erlaubt und ohne Radar |
| Entscheidet eine Fachperson | Möglich, aber mit einem Risiko |
| Nie automatisch | Das Funkmodul trägt die Verbindung zwischen zwei Routern |

Gründe, warum ein Schritt nicht automatisch ist:

| Grund | Klasse | Warum |
|---|---|---|
| Mesh-Verbindung | nie | Beide Seiten müssten gleichzeitig wechseln, sonst ist der Router getrennt |
| Verbindung des Repeaters | nie | Über das Funkmodul hängt der Repeater am Netz |
| Repeater auf demselben Kanal | Fachperson | Der Repeater hängt vielleicht an diesem Router und müsste folgen |
| Router zurückgestellt | Fachperson | Der Router ist im Wartungsmodus (Schalter „Wartungsmodus“ am Router-Gerät oder das Wartungsfenster der Flotte in der Netzwerkdiagnose) |
| Radarkanal (DFS) | Fachperson | Mindestens eine Minute Funkstille, der Router kann den Kanal wieder verlassen |
| Kanal nicht sicher erlaubt | Fachperson | Erlaubte Kanäle des Geräts unbekannt und Ziel nicht überall erlaubt |
| Plan nicht bewiesen | Fachperson | Die Suche hat das Minimum des Bands nicht bewiesen |
| Mehr Nachbarn auf dem Zielkanal | Fachperson | Der Router hört dort deutlich mehr fremde WLANs |
| Nur zusammen sinnvoll | Fachperson | Allein schafft der Wechsel eine neue Überschneidung |

Welche Kanäle ein Funkmodul benutzen darf, liest die Integration nur, wenn in den Router-Optionen
„WLAN-Funkanalyse“ und „Funkanalyse: erlaubte Kanäle lesen“ an sind. Dann schlägt der Kanalplan nur
Kanäle vor, die das Gerät bei seiner Kanalbreite sicher nutzen darf. Fehlt die Liste bei einem
Funkmodul, gilt dort die übliche Kanalliste und der Vorschlag heißt „ungeprüft“.

Überall erlaubt heißt: 2,4 GHz Kanal 1, 6 oder 11 mit 20 MHz, 5 GHz nur Kanäle 36 bis 48.

## Reihenfolge

Die sicheren Schritte werden so geordnet, dass nach keinem einzelnen Schritt mehr Überschneidungen
bestehen als davor. Ein abgebrochener Lauf lässt das WLAN also nie schlechter zurück als heute.
Die Reihe endet mit dem Schritt, der den besten Stand erreicht; kein Funkmodul wechselt umsonst.

## WLANs der Nachbarn

Ohne Suche plant die Abstimmung nur mit den eigenen Funkmodulen. Ein Administrator kann in „Experte“
eine Suche starten. Danach

- zeigt das Panel je Band und Kanal, wie viele fremde WLANs die Router hören und wie stark das
  stärkste ist;
- geht ein Schritt an die Fachperson, wenn der Zielkanal deutlich voller ist als der heutige;
- bekommt ein Funkmodul auf einem vollen Kanal einen eigenen sicheren Schritt, wenn ein ruhigerer
  Kanal in der eigenen Flotte keine neue Überschneidung schafft.

Regeln der Suche:

- **Nie von selbst.** Nur der Knopf eines Administrators startet sie, nach einem Warnhinweis.
- **Kurze Aussetzer möglich.** Das durchsuchte Funkmodul kann für wenige Sekunden stocken.
- **Ausgelassen werden** Funkmodule mit Mesh oder Repeater-Verbindung und 5-GHz-Funkmodule auf
  Radarkanälen. Bei breiten Kanälen (160 MHz) betrifft das fast jedes 5-GHz-Funkmodul.
- Ein Funkmodul höchstens einmal je Stunde, je Router immer nur eines, mit fünf Minuten Pause.
  Eine Suche über alle Router dauert darum einige Minuten.
- **Keine Namen, keine Adressen.** Von fremden WLANs bleiben nur Kanal und Empfangsstärke, und nur im
  Arbeitsspeicher (bis zum Neustart, höchstens 7 Tage). Nichts davon steht in Entitäten, Diagnose
  oder Log.
- Je Kanal zählt der Router, der dort am meisten hört. Ohne Namen lässt sich nicht sagen, ob zwei
  Router dasselbe WLAN hören, darum wird nicht addiert.
- Eigene WLANs werden an ihrer Adresse erkannt. Meldet ein Router seine Adressen nicht (ältere
  Abfragewege), zählen zusätzlich alle WLANs mit einem seiner Namen als eigene. Die Warnung „fremde
  Station mit deinem WLAN-Namen“ des Security Centers pausiert so lange, sie wäre dann ein Fehlalarm.

Punkte: starkes WLAN (ab −65 dBm) 3, mittleres (ab −75 dBm) 2, schwaches (ab −85 dBm) 1. „Deutlich“
heißt mindestens 3 Punkte Unterschied. Das sind Startwerte, nicht an echten Netzen abgeglichen.

**Nicht belegt:** Viele Treiber lehnen eine Suche auf einem sendenden Funkmodul ab. Was die echten
Router antworten, zeigt erst die erste Suche. Ein Funkmodul, das nicht suchen kann, wird markiert
und bis zum Neustart nicht wieder gefragt.

## Gemessene Überschneidungen

Der Kanalplan rechnet nur mit Kanälen. Zwei Stationen auf einem Kanal stören sich aber nur, wenn sie
sich hören. Die Suche nach Nachbar-WLANs hört auch die eigenen Stationen. Daraus steht je
Überschneidung: hören sich stark (ab −65 dBm), mittel (ab −75 dBm), schwach, nicht, oder „nicht
gemessen“. „Harmlos“ zählen nur gemessene Paare, die sich schwach oder nicht hören. Ohne Suche wird
nichts harmlos genannt. Eine Richtung genügt, und es zählt die stärkste Messung zwischen den beiden
Routern im Band.

## Kanalbreite, Sendeleistung, Roaming

Hinweise für eine Fachperson (`wifi_balance.py`). Nichts davon ist ein Schritt der Automatik, die nur
Kanäle wechselt.

| Bereich | Hinweis | Wann |
|---|---|---|
| Kanalbreite | Breiter Kanal auf 2,4 GHz | Ein Funkmodul nutzt dort mehr als 20 MHz |
| Kanalbreite | Mit 80 MHz blieben weniger Überschneidungen | Die 80-MHz-Variante des Kanalplans ist besser als jede Kanalwahl bei heutigen Breiten; mit den Wechseln je Funkmodul |
| Sendeleistung | Sehr unterschiedliche Sendeleistung | Im selben Band liegen mindestens 6 dB zwischen den Stationen |
| Sendeleistung | Zwei laute Stationen auf einem Kanal | Beide ab 20 dBm und sie hören sich stark (nur mit Suche) |
| Roaming | Client-Steuerung nur auf einem Teil | usteer antwortet auf manchen WLAN-Routern, auf anderen nicht |
| Roaming | 802.11r, k oder v nur auf einem Teil | Derselbe WLAN-Name ist auf zwei Routern verschieden eingestellt |
| Roaming | Verschiedene Mobility Domains | 802.11r ist an, aber der Wert passt beim selben WLAN-Namen nicht zusammen |

Die Sendeleistung kommt aus der normalen Abfrage und fehlt bei Routern, die sie nicht melden. Der
usteer-Stand ist der der Client-Stabilität; solange er für einen Router noch unbekannt ist, gibt es
keinen Hinweis. 802.11r/k/v stehen in der WLAN-Konfiguration, die jede Abfrage ohnehin liest
(`uci get wireless` oder `network.wireless status`); es gibt keinen zusätzlichen Aufruf. Überall an
oder überall aus ist kein Hinweis. Beim SSH-Weg fehlen die Angaben, solche Router bleiben außen vor.
Der Hinweis nennt nie den WLAN-Namen.
Die Schwellen sind Startwerte.

## Automatik

Der automatische Lauf (`wifi_tune_run.py`) macht je Lauf höchstens einen Schritt:

1. Sperre des gemeinsamen Schreibwegs abfragen (`heal_engine.write_path_released()`), vor jedem Schritt.
2. Prüfen, dass das Funkmodul noch auf dem Kanal steht, den der Plan gesehen hat.
3. Kanal setzen, warten, zurücklesen.
4. Steht das Funkmodul nicht auf dem neuen Kanal, den alten zurückstellen. Gelingt auch das nicht,
   endet der Lauf mit „Person nötig“.

**Gesperrt ausgeliefert.** `WRITE_PATH_RELEASED` ist `False`. Außerdem gibt es in dieser Version
keine Anbindung an echte Router: keinen Aufruf in `api.py`, der einen Kanal setzt, und keine Route,
keinen Dienst und keine Option, die einen Lauf startet. Geprüft ist der Lauf nur gegen die
simulierte Flotte der Tests (`tests/wifi_tune_sim.py`, sieben Router mit Mesh-Paar und Repeater).
Vor der ersten Änderung an echten Routern wird der Nutzer gefragt.

## Code

| Datei | Inhalt |
|---|---|
| `wifi_tune.py` | Schritte, Klassen, Reihenfolge (reine Logik) |
| `wifi_balance.py` | Gemessene Überschneidungen, Hinweise zu Breite, Leistung, Roaming (reine Logik) |
| `wifi_tune_run.py` | Automatischer Lauf gegen einen Schreiber (ohne Aufrufer) |
| `wifi_neighbours.py` | Suchergebnis auf Kanal und Stärke kürzen, Speicher, Übersicht |
| `wifi_scan.py` | Suche über die Flotte, einziger Nutzer von `api.async_rf_scan` |
| `fleet.wifi_tuning_output` | Antwort für das Panel |
| `rf_views.py` | Routen `tuning` (lesen) und `neighbours/scan` (POST, nur Administratoren) |
| `frontend/topology/src/wifitune/` | Karte, Tab, Texte, Beispieldaten (`npm run dev`, `?tune=auto\|admin\|tuned\|unknown\|scan`) |
