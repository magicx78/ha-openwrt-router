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
| Sicher automatisch | Normales Funkmodul, Zielkanal überall erlaubt und ohne Radar; oder derselbe Kanal mit 80 statt 160 MHz (siehe „Schmalere Kanäle“) |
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
| Kanal außerhalb der Automatik | Fachperson | Das Gerät darf das Ziel benutzen, die Automatik schreibt aber nur 1, 6, 11 und 36 bis 48 (seit 1.69.2; vorher galt so ein Schritt als automatisch und wurde beim Schreiben abgelehnt) |
| Plan nicht bewiesen | Fachperson | Die Suche hat das Minimum des Bands nicht bewiesen |
| Mehr Nachbarn auf dem Zielkanal | Fachperson | Der Router hört dort deutlich mehr fremde WLANs |
| Nur zusammen sinnvoll | Fachperson | Allein schafft der Wechsel eine neue Überschneidung |

Welche Kanäle ein Funkmodul benutzen darf, liest die Integration nur, wenn in den Router-Optionen
„[WLAN-Funkanalyse](wifi-rf.md)“ und „Funkanalyse: erlaubte Kanäle lesen“ an sind. Dann schlägt der Kanalplan nur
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

Ob 802.11r, k und v je WLAN wirklich zusammenpassen (Verschlüsselung, Schlüssel, Client-Steuerung und mehr), zeigt der
Abschnitt „Roaming-Prüfung je WLAN“ darunter: [wifi-roaming.md](wifi-roaming.md).

## Automatische Kanalwahl

Ab Werk aus. Ein Administrator schaltet sie in „Experte“ unter Enterprise → „WLAN-Abstimmung“ ein und
aus. Der Schalter gilt für die ganze Anlage und wird in Home Assistant gespeichert.

Eingeschaltet läuft sie jede Nacht um 03:30 Uhr (Ortszeit). Ein Administrator kann im Panel auch
sofort einen Lauf starten. Ein Lauf (`wifi_tune_engine.py`, `wifi_tune_run.py`) macht höchstens einen
Schritt:

1. Alle Router der Anlage müssen ihre letzte Abfrage beantwortet haben. Fehlt einer, sähen seine
   Kanäle frei aus; dann passiert nichts.
   Dasselbe gilt, solange die [WLAN-Nachtruhe](wifi-night-rest.md) ein Funkmodul stilllegt oder der
   [Urlaubsmodus](vacation-mode.md) an ist.
2. Nur Schritte der Klasse „sicher automatisch“ (Tabelle oben). Gibt es keinen, passiert nichts.
3. Der Router wird neu abgefragt. Das Funkmodul muss noch auf dem Kanal stehen, den der Plan gesehen hat.
4. Der Abschnitt des Funkmoduls in der WLAN-Konfiguration muss eindeutig sein: genau ein
   eingeschaltetes Funkmodul dieses Bands mit genau diesem fest eingestellten Kanal. Bei `auto`, bei
   zwei Treffern oder keinem wird nichts geschrieben.
5. Kanal setzen (`uci set`, `uci commit`, nur der Wert `channel`), 90 Sekunden warten, Router neu abfragen.
   Vorher fragt die Integration mit einem leeren `uci commit`, ob sie speichern darf. Die eigenen Rechte der
   Integration erlauben das nicht; dann gehen dieselben Befehle über SSH (`uci set`, `uci commit wireless`,
   `wifi reload`), wie bei den WLAN-Schaltern. Über rpcd wird in dem Fall nichts vorgemerkt: Ein
   vorgemerkter, nie gespeicherter Wert stünde sonst in jeder späteren Abfrage. Ohne SSH: „abgelehnt“.
6. Steht das Funkmodul nicht auf dem neuen Kanal, wird der alte in jedem Fall zurückgeschrieben, auch wenn
   das Funkmodul noch auf dem alten sendet: Sonst stünde der neue Kanal in der Konfiguration und der Router
   wechselte beim nächsten Neustart.
7. Funkmodule mit einer Verbindung zwischen Routern (Client, Mesh, WDS) werden ein zweites Mal
   ausgeschlossen, unabhängig vom Plan: aus der WLAN-Konfiguration des Routers selbst.

Gesetzt werden nur die Kanäle 1, 6, 11, 36, 40, 44 und 48: überall erlaubt, nie ein Radarkanal.
Beim Wechsel verlieren die Geräte an diesem Funkmodul für einige Sekunden das WLAN.

### Schmalere Kanäle: 160 auf 80 MHz

Ab 1.69.0, Entscheidung des Betreibers vom 27.12.2026: Die Automatik darf ein 5-GHz-Funkmodul von 160 auf 80 MHz
stellen. Das ist die einzige Änderung an einer Kanalbreite, die sie je macht.

- **Nur wenn es hilft.** Der Schritt entsteht nur, wenn die schmalere Breite eine Überschneidung mit einem
  eigenen Funkmodul wegnimmt, allein oder zusammen mit den anderen Verkleinerungen. Ein breites Funkmodul,
  das niemanden stört, bleibt breit.
- **Der Kanal bleibt.** Der neue Block ist die Hälfte des heutigen. Kein Kanal ist für das Funkmodul neu,
  darum gelten hier die Gründe „Radarkanal“ und „Kanal nicht sicher erlaubt“ nicht. Mesh, Verbindung des
  Repeaters, Repeater auf demselben Kanal und Wartungsmodus gelten wie bei jedem Schritt.
- **Der Standard bleibt.** Aus `HE160` wird `HE80`, aus `VHT160` `VHT80`, aus `EHT160` `EHT80`. Geschrieben
  wird nur der Wert `htmode`, und nur einer dieser sechs Werte. 160 MHz schreibt die Automatik nur als
  Rückweg, an ein Funkmodul, das sie im selben Lauf verkleinert hat. Der Abschnitt muss eindeutig sein: genau ein
  eingeschaltetes 5-GHz-Funkmodul mit diesem Kanal und 160 MHz in der Konfiguration.
- **Funkstille auf Radarkanälen.** Nach der Änderung achtet das Funkmodul neu auf Radar und sendet so lange
  nicht: eine Minute, auf den Kanälen 120 bis 128 zehn Minuten. Der Lauf fragt darum mehrmals nach, im
  Abstand von 90 Sekunden: einmal ohne Radarkanal im Block, dreimal mit, neunmal mit den Kanälen 120 bis
  128. Erst danach gilt der Schritt als fehlgeschlagen und die alte Breite wird zurückgeschrieben.
- **Preis.** Weniger Spitzentempo für Geräte direkt am Router. Die Reihenfolge der Schritte folgt derselben
  Regel wie bei Kanälen: nach keinem Schritt mehr Überschneidungen als davor.

Im Audit-Log heißt der Schreibvorgang `wifi.width`.

| Ergebnis | Folge |
|---|---|
| Kanal oder Kanalbreite umgestellt | Benachrichtigung in Home Assistant, Eintrag unter „Letzte Läufe“ |
| nichts zu tun, nicht alle Router erreichbar, Kanal von anderer Stelle geändert | nichts geändert, nächste Nacht wieder |
| Wechsel nicht geklappt (alter Kanal wieder eingestellt), vom Router abgelehnt, alter Kanal nicht wieder einstellbar | Benachrichtigung; die Automatik **pausiert**, bis ein Administrator sie wieder einschaltet |

Geschrieben wird unter der Reparatursperre von Self-Healing (`heal_guard`): nie, während Self-Healing an
diesem Router arbeitet, und jeder Schreibvorgang steht im Audit-Log (`wifi.channel`).

**Riegel.** `wifi_tune_engine.WIFI_AUTO_RELEASED` ist eine Konstante im Code und seit 1.68.0 `True`,
mit Zustimmung des Betreibers. Sie ist unabhängig von `WRITE_PATH_RELEASED` (Self-Healing). Steht sie
auf `False`, lässt sich die Automatik nicht einschalten und kein Router wird angesprochen.

**Rückweg.** Ausschalten im Panel; danach wird nichts mehr geändert. Einen umgestellten Kanal nennt die
Benachrichtigung mit altem und neuem Wert; zurückstellen lässt er sich in LuCI unter Netzwerk → WLAN.
Dasselbe gilt für eine verkleinerte Kanalbreite (dort „Kanalbreite“ wieder auf 160 MHz). Solange die
Automatik an ist und die Überschneidung wieder entstünde, stellt sie in einer späteren Nacht erneut um.

**160 MHz behalten.** Im selben Abschnitt des Panels steht der Haken „Die Automatik darf breite Kanäle schmaler
machen“ (ab Werk gesetzt). Ohne ihn wählt die Automatik weiter Kanäle, lässt aber jede Kanalbreite stehen; die
Verkleinerungen stehen dann als Vorschlag für eine Fachperson in der Liste (Grund „Kanalbreite abgewählt“). Der
Haken schreibt nichts auf einen Router und macht frühere Verkleinerungen nicht rückgängig.

**Was geprüft ist.** Der Lauf gegen die simulierte Flotte (`tests/wifi_tune_sim.py`), die zwei
Router-Aufrufe gegen ihre Aufrufliste und der Schreiber gegen einen simulierten Router
(`tests/test_wifi_auto_channel_v1680.py`), dasselbe für die Kanalbreite
(`tests/test_wifi_auto_width_v1690.py`). **Erster echter Lauf am 28.12.2026 (1.69.0):** vom Router abgelehnt, weil `uci commit` nicht erlaubt
war; nichts geändert, Automatik pausiert. Daraus entstand der SSH-Weg (1.69.1). **Erste echte Umstellung am
28.12.2026 (1.69.1):** ein Access Point von 160 auf 80 MHz über SSH, Kanal 60 (Radarkanal), nach der ersten
Lesung bestätigt, Geräte wieder verbunden. Der nächste Lauf wollte denselben Access Point auf Kanal 149 legen
und wurde abgelehnt (siehe „Kanal außerhalb der Automatik“, 1.69.2). Mit 1.69.2 folgten in derselben Nacht
die vier anderen breiten Funkmodule, je ein Lauf, einer davon der nächtliche Lauf um 03:30 Uhr. Alle wurden
nach der ersten Lesung (90 Sekunden) bestätigt, auch auf den Radarkanälen 60, 100 und 116; wie lange ein
Funkmodul dort wirklich still war, wurde nicht gemessen. Ergebnis: 7 statt 12 Überschneidungen.

Stand vor der Umstellung: An der Anlage des Betreibers stand am 27.12.2026 2,4 GHz am Minimum (sieben Stationen auf
drei Kanälen), dort gibt es keinen Schritt. Auf 5 GHz senden vier Funkmodule 160 MHz breit und teilen
sich zwei Blöcke: vier Schritte auf 80 MHz, danach sieben statt elf Überschneidungen. Mehr geht nur über
Radarkanäle, und das entscheidet eine Fachperson.

## Code

| Datei | Inhalt |
|---|---|
| `wifi_tune.py` | Schritte, Klassen, Reihenfolge (reine Logik) |
| `wifi_balance.py` | Gemessene Überschneidungen, Hinweise zu Breite, Leistung, Roaming (reine Logik) |
| `roaming_check.py` | Roaming-Prüfung je WLAN (reine Logik, [wifi-roaming.md](wifi-roaming.md)) |
| `wifi_tune_run.py` | Automatischer Lauf gegen einen Schreiber (reine Logik) |
| `wifi_tune_engine.py` | Schalter, nächtlicher Lauf, Pause, Verlauf; Schreiber für echte Router, einziger Nutzer von `api.async_set_radio_channel`, `api.async_set_radio_htmode` und `api.async_read_radio_sections` |
| `wifi_neighbours.py` | Suchergebnis auf Kanal und Stärke kürzen, Speicher, Übersicht |
| `wifi_scan.py` | Suche über die Flotte, einziger Nutzer von `api.async_rf_scan` |
| `fleet.wifi_tuning_output` | Antwort für das Panel |
| `rf_views.py` | Routen `tuning` (lesen), `neighbours/scan`, `tuning/automation` und `tuning/automation/run` (POST, nur Administratoren) |
| `frontend/topology/src/wifitune/` | Karte, Tab, Texte, Beispieldaten (`npm run dev`, `?tune=auto\|admin\|wide\|tuned\|unknown\|scan`) |
