# WLAN-Abstimmung: alle Router als ein WLAN

Die WLAN-Abstimmung betrachtet alle eingerichteten Router gemeinsam. Sie baut auf dem Kanalplan auf
(WiFi Intelligence, „Kanalplan“) und beantwortet drei Fragen:

1. Wie gut sind die Router aufeinander abgestimmt?
2. Welche Änderungen wären sicher, welche muss eine Fachperson entscheiden, welche macht Software nie?
3. In welcher Reihenfolge ändert man, damit es zwischendurch nie schlechter wird?

**Ab Werk nur Anzeige.** Die Integration stellt keinen Kanal um, solange ein Administrator die
automatische Kanalwahl nicht einschaltet (siehe „Automatische Kanalwahl“). Eingeschaltet macht sie nur
Schritte der Klasse „sicher automatisch“, höchstens einen je Nacht.

## Wo steht es?

| Ansicht | Ort | Inhalt |
|---|---|---|
| Einfach | Karte „WLAN-Abstimmung“ | Ein Satz zum Zustand, sieben Angaben in Alltagssprache, ein Satz zur automatischen Kanalwahl, kein Knopf |
| Experte | Enterprise → „WLAN-Abstimmung“ | Schalter und Verlauf der automatischen Kanalwahl; jeder Schritt mit Klasse, Gründen, Reihenfolge und Rückweg; gemessene Überschneidungen; Hinweise zu Kanalbreite, Sendeleistung, Roaming; Nachbar-WLANs je Kanal; Suche starten |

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

## Automatische Kanalwahl

Ab Werk aus. Ein Administrator schaltet sie in „Experte“ unter Enterprise → „WLAN-Abstimmung“ ein und
aus. Der Schalter gilt für die ganze Anlage und wird in Home Assistant gespeichert.

Eingeschaltet läuft sie jede Nacht um 03:30 Uhr (Ortszeit). Ein Administrator kann im Panel auch
sofort einen Lauf starten. Ein Lauf (`wifi_tune_engine.py`, `wifi_tune_run.py`) macht höchstens einen
Schritt:

1. Alle Router der Anlage müssen ihre letzte Abfrage beantwortet haben. Fehlt einer, sähen seine
   Kanäle frei aus; dann passiert nichts.
2. Nur Schritte der Klasse „sicher automatisch“ (Tabelle oben). Gibt es keinen, passiert nichts.
3. Der Router wird neu abgefragt. Das Funkmodul muss noch auf dem Kanal stehen, den der Plan gesehen hat.
4. Der Abschnitt des Funkmoduls in der WLAN-Konfiguration muss eindeutig sein: genau ein
   eingeschaltetes Funkmodul dieses Bands mit genau diesem fest eingestellten Kanal. Bei `auto`, bei
   zwei Treffern oder keinem wird nichts geschrieben.
5. Kanal setzen (`uci set`, `uci commit`, nur der Wert `channel`), 90 Sekunden warten, Router neu abfragen.
6. Steht das Funkmodul nicht auf dem neuen Kanal, wird der alte in jedem Fall zurückgeschrieben, auch wenn
   das Funkmodul noch auf dem alten sendet: Sonst stünde der neue Kanal in der Konfiguration und der Router
   wechselte beim nächsten Neustart.
7. Funkmodule mit einer Verbindung zwischen Routern (Client, Mesh, WDS) werden ein zweites Mal
   ausgeschlossen, unabhängig vom Plan: aus der WLAN-Konfiguration des Routers selbst.

Gesetzt werden nur die Kanäle 1, 6, 11, 36, 40, 44 und 48: überall erlaubt, nie ein Radarkanal.
Beim Wechsel verlieren die Geräte an diesem Funkmodul für einige Sekunden das WLAN.

| Ergebnis | Folge |
|---|---|
| Kanal umgestellt | Benachrichtigung in Home Assistant, Eintrag unter „Letzte Läufe“ |
| nichts zu tun, nicht alle Router erreichbar, Kanal von anderer Stelle geändert | nichts geändert, nächste Nacht wieder |
| Wechsel nicht geklappt (alter Kanal wieder eingestellt), vom Router abgelehnt, alter Kanal nicht wieder einstellbar | Benachrichtigung; die Automatik **pausiert**, bis ein Administrator sie wieder einschaltet |

Geschrieben wird unter der Reparatursperre von Self-Healing (`heal_guard`): nie, während Self-Healing an
diesem Router arbeitet, und jeder Schreibvorgang steht im Audit-Log (`wifi.channel`).

**Riegel.** `wifi_tune_engine.WIFI_AUTO_RELEASED` ist eine Konstante im Code und seit 1.68.0 `True`,
mit Zustimmung des Betreibers. Sie ist unabhängig von `WRITE_PATH_RELEASED` (Self-Healing). Steht sie
auf `False`, lässt sich die Automatik nicht einschalten und kein Router wird angesprochen.

**Rückweg.** Ausschalten im Panel; danach wird nichts mehr geändert. Einen umgestellten Kanal nennt die
Benachrichtigung mit altem und neuem Wert; zurückstellen lässt er sich in LuCI unter Netzwerk → WLAN.

**Was geprüft ist.** Der Lauf gegen die simulierte Flotte (`tests/wifi_tune_sim.py`), die zwei
Router-Aufrufe gegen ihre Aufrufliste und der Schreiber gegen einen simulierten Router
(`tests/test_wifi_auto_channel_v1680.py`). **An einem echten Router hat die Automatik noch keinen
Kanal umgestellt.** An der Anlage des Betreibers gab es am 27.12.2026 keinen sicheren Schritt: 2,4 GHz
steht am Minimum (sieben Stationen auf drei Kanälen), auf 5 GHz helfen nur Radarkanäle oder schmalere
Kanäle, und beides entscheidet eine Fachperson.

## Code

| Datei | Inhalt |
|---|---|
| `wifi_tune.py` | Schritte, Klassen, Reihenfolge (reine Logik) |
| `wifi_balance.py` | Gemessene Überschneidungen, Hinweise zu Breite, Leistung, Roaming (reine Logik) |
| `wifi_tune_run.py` | Automatischer Lauf gegen einen Schreiber (reine Logik) |
| `wifi_tune_engine.py` | Schalter, nächtlicher Lauf, Pause, Verlauf; Schreiber für echte Router, einziger Nutzer von `api.async_set_radio_channel` und `api.async_read_radio_sections` |
| `wifi_neighbours.py` | Suchergebnis auf Kanal und Stärke kürzen, Speicher, Übersicht |
| `wifi_scan.py` | Suche über die Flotte, einziger Nutzer von `api.async_rf_scan` |
| `fleet.wifi_tuning_output` | Antwort für das Panel |
| `rf_views.py` | Routen `tuning` (lesen), `neighbours/scan`, `tuning/automation` und `tuning/automation/run` (POST, nur Administratoren) |
| `frontend/topology/src/wifitune/` | Karte, Tab, Texte, Beispieldaten (`npm run dev`, `?tune=auto\|admin\|tuned\|unknown\|scan`) |
