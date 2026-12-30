# Bedienung in „Einfach“ und „Experte“: Durchsicht (2026-12-30)

**Stand:** fertig als Plan. Gebaut wurde nichts. **Nächster Schritt:** Schritte 0 bis 4 aus
[enterprise-product-audit.md](enterprise-product-audit.md), Abschnitt 9, sobald der Nutzer zustimmt.

Grundlage: `main` mit Version 1.85.0. Angesehen wurde das Panel im Entwicklungsmodus mit erfundenen Beispieldaten, als
Administrator und als normaler Benutzer. Die echte Anlage wurde nicht angefasst.

Kennzeichnung: **gemessen** = vom Skript im Browser gezählt, **gesehen** = im Bild oder im Code gelesen,
**Vermutung** = nicht geprüft.

## 1. Wie geprüft wurde

Ein Skript öffnet das Panel in fünf Größen (320 × 640, 390 × 844, 640 × 360 quer, 768 × 1024, 1280 × 800). In „Einfach“
klappt es alle 26 Zeilen auf. In „Experte“ geht es durch alle 10 Bereiche und alle 22 Enterprise-Tabs. An jeder Stelle zählt es:

- Elemente, die rechts aus dem Bild ragen, ohne dass man sie schieben kann,
- Knöpfe und Felder, die kleiner als 24 × 24 Punkte sind (Mindestmaß nach WCAG 2.2 AA),
- Knöpfe ohne Namen und Felder ohne Beschriftung,
- Flächen, die auf Klick reagieren, aber mit der Tastatur nicht erreichbar sind,
- Schrift kleiner als 12 Punkte,
- Fachwörter in „Einfach“ mit und ohne Erklärung.

Zusammen 191 Messungen. Skript und Rohdaten liegen in den Projektdateien unter `bedienung-plan/` und sollen als
`scripts/ux_audit.cjs` ins Repo (Schritt 0).

Nicht geprüft: die Companion-App selbst, ein Bildschirmleser, echte Messwerte, die Dialoge von Home Assistant im Browser.

## 2. Was schon gut ist

Das meiste aus dem Auftrag gibt es bereits. Es wird nicht neu gebaut.

| Wunsch aus dem Auftrag | Stand | Beleg |
| :--- | :--- | :--- |
| Zwei Ansichten auf dieselben Daten | da | `simple/`, beide nutzen `collectProblems`; Test hält die Problemzahl gleich |
| Wahl bleibt erhalten, Wechsel jederzeit | da | Umschalter oben, gespeichert im Browser |
| Alltagssprache, Rat zu jedem Problem | da | „Was ist los?“ mit einem Satz und einem Rat |
| Ruhige Seite, wenn alles gut ist | da | Zeilen bleiben zugeklappt, nur „Achtung“ rückt nach oben |
| „Mein Internet geht nicht“ | da | Knopf unter den Kacheln |
| Fachbegriffe zum Antippen | da | 49 Begriffe, Deutsch und Englisch |
| Ein Aussehen für alle Karten | da | `brand/controls.css`, Test prüft Kontrast und Schalter |
| Zustand nie nur als Farbe | da | Zeichen und Wort in jeder Zeile, Schalter mit „An“ und „Aus“ |
| Handy | weitgehend | **gemessen:** kein Überlauf bei 320, 390, 768 und 1280 px in beiden Ansichten |
| Knöpfe ohne Namen | keine | **gemessen:** 0 an allen Stellen |
| Kritische Aktionen mit Vorschau, Probe, Rückweg | da | Firewall, DHCP, WLAN-Passwort, Updates, „Änderungen“ mit „Rückgängig“ |
| Rechte prüft der Server | da | Der Umschalter gibt nichts frei |

## 3. Befunde

P1 = wichtig, P2 = Komfort. Ein P0 wurde nicht gefunden.

### 3.1 Fehler und Rückmeldungen

| Nr. | P | Befund | Beleg | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| U1 | P1 | Lädt das Panel beim ersten Mal nicht, steht dort „Topology load failed: HTTP 500 …“, davor „Loading topology…“. Englisch, mit Code, in beiden Ansichten. | **gesehen:** `main.tsx:278` und `:392` | „Die Netzwerkdaten lassen sich gerade nicht laden. Der nächste Versuch läuft von selbst.“ Code nur in „Experte“ |
| U1b | P1 | Schlägt ein späteres Nachladen fehl, steht oben „Aktualisierung fehlgeschlagen … (HTTP 500: …)“. | **gesehen:** `main.tsx`, `_renderTopology` | Satz ohne Code, Code zum Aufklappen |
| U1c | P1 | In „Diagnose“ und „Stabilität“ wird der Text des Fehlers ungefiltert gezeigt. | **gesehen:** `utils/intel.ts:20`, `StabilityView.tsx`, `DiagnoseView.tsx` | gemeinsamer Baustein |
| U3 | P2 | Jede neuere Karte übersetzt Fehler selbst. Es gibt mindestens acht eigene Funktionen `errorText` (DHCP, Firewall, Updates, Router ersetzen, WLAN-Passwort, Karten, Konfiguration, Selbstheilung). Die Sätze sind gut, aber verschieden: „Das dürfen nur Administratoren“, „Die Firewall dürfen nur Administratoren sehen“. | **gesehen** | ein Baustein, die Karten liefern nur ihre besonderen Gründe |
| U4 | P1 | Der Zustand einer Aktion ist je Karte anders gebaut. Ob jede Ladeanzeige irgendwann endet, ist nicht belegt. | **Vermutung**, nur an Stichproben gesehen | erst Liste je Karte (Schritt 6), dann angleichen |
| U5 | P2 | Fehlende Rechte, fehlende Fähigkeit des Routers, fehlende Messung und echte Störung werden nicht überall getrennt. Neuere Karten tun es, ältere Tabs nicht. | **gesehen** an Firewall (gut) und Diagnose (nicht) | vier feste Sätze im Baustein |

### 3.2 Einrichtung

| Nr. | P | Befund | Beleg | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| U2 | P1 | Der Schritt „rpcd einrichten“ und die Meldung `rpcd_setup_required` nennen `opkg update && opkg install …`. OpenWrt ab 25.12 nutzt `apk`; der Befehl scheitert dort. Für Laien ist die Zeile außerdem nicht lesbar. | **gesehen:** `strings.json:408` und `:466`, de und en | zuerst in Alltagssprache sagen, was fehlt; Befehle für `apk` und `opkg` getrennt darunter |
| U6 | P2 | Nach „Fertig eingerichtet“ sagt der Dialog nicht, wo es weitergeht. Der Auftrag wünscht „direkt die Netzwerkübersicht öffnen“. Ein Dialog von Home Assistant kann nicht selbst dorthin springen. | **gesehen:** Schritt `finish` | ein Satz „Öffne links ‚Netzwerk‘“ und, wenn Home Assistant es erlaubt, ein Link |
| U7 | P2 | Nicht unterstützte Geräte, Neustart während der Einrichtung, unvollständige Messdaten: Die Texte dafür gibt es (`guide_other_device`, `rights_unreachable`, `rights_partial`). Als Laie durchgespielt hat sie noch niemand. | TODO.md | Punkt „Jemand ohne Technikwissen probiert es aus“ |

### 3.3 Startseite und Einstiege in „Einfach“

| Nr. | P | Befund | Beleg | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| U8 | P2 | Die vier Kacheln sind Internet, Router, Geräte, Probleme. Die Frage „Geht mein WLAN?“ hat keine eigene Antwort. | **gesehen** | Kachel „WLAN“ aus den vorhandenen Daten (wie viele WLANs senden), ohne neuen Aufruf |
| U9 | P2 | „Muss ich etwas tun?“ steht nur indirekt da (Zahl der Probleme). | **gesehen** | ein Satz unter dem Zustand: „Du musst nichts tun“ oder „Bitte sieh dir 2 Dinge an“ |
| U10 | P2 | 26 Zeilen unter „Mehr über dein Netzwerk“, geordnet nach Themen. Wer ein Problem hat, muss das passende Thema raten. „Mein WLAN ist langsam“ führt nirgends hin. | **gemessen:** 26 Zeilen | Abschnitt „Was möchtest du tun?“ mit acht Aufgaben (Abschnitt 4), jede öffnet eine vorhandene Zeile |
| U11 | P2 | In „Router-Sicherungen“ fehlt in „Einfach“ der Knopf „Jetzt sichern“. Sichern geht nur in „Experte“. | **gesehen:** `backups/BackupsCard.tsx` | Knopf über den vorhandenen Weg des Configuration Managers |
| U12 | P2 | Aus „Einfach“ führt nur ein Knopf nach „Experte“ („Alle Einzelheiten“ bei den Problemen). Aus einer Karte kommt man nicht zum passenden Tab. | **gesehen:** `SimpleView.tsx:286` | „In Experte öffnen“ in jeder Karte, über `openEnterpriseTab` |

### 3.4 Namen

| Nr. | P | Befund |
| :--- | :--- | :--- |
| U13 | P2 | Dieselbe Sache heißt in beiden Ansichten verschieden. Wer umschaltet, findet sie nicht wieder. |

| In „Einfach“ | In „Experte“ |
| :--- | :--- |
| Sicherheit | Security Center |
| Selbstheilung | Self-Healing |
| Adressen im Netz | Adressen (DHCP) |
| Netze trennen (Firewall) | Firewall |
| Aus dem Internet erreichbar | Portfreigaben |
| Verbindung der Router | Netzwerkdiagnose |
| Internet-Nutzung | Traffic Analytics |
| Router-Sicherungen | Konfiguration |
| Sorgenkinder | Diagnose, „Stabilität“ |
| Router-Updates | Updates |

Vorschlag: Die Namen in „Experte“ bleiben (Fachleute kennen sie). Unter dem Titel des Tabs steht klein der Name aus
„Einfach“, und umgekehrt führt der Sprung aus U12 hin.

| Nr. | P | Befund | Beleg |
| :--- | :--- | :--- | :--- |
| U14 | P2 | In „Experte“ mischen sich Deutsch und Englisch in einer Zeile: „Nodes 8/9“, „Clients 16“, „Top Talker“, „Netzwerk Status“. | **gesehen** im Bild der Topologie |

### 3.5 Fachwörter in „Einfach“

**Gemessen** mit allen Zeilen offen, als Administrator. Die Liste aller Begriffe steht unter „Hilfe“.

| Wort | ohne Erklärung an der Stelle | mit Erklärung |
| :--- | ---: | ---: |
| VPN | 10 | 2 |
| Gateway | 12 (zum Teil Name im Beispiel) | 1 |
| Mesh | 6 (zum Teil Name im Beispiel) | 1 |
| IP-Adresse | 7 | 9 |
| MAC | 9 | 9 |
| Portfreigabe, Firewall | je 3 | 1 und 0 |
| UPnP, Roaming | je 2 | je 1 |
| WireGuard, SSH, Backup, Kanal, GHz | je 1 bis 2 | 0 bis 1 |

| Nr. | P | Befund | Vorschlag |
| :--- | :--- | :--- | :--- |
| U15 | P2 | Fachwörter stehen in Sätzen und Überschriften ohne Erklärung. Die Regel „nur genaue Treffer in Beschriftungen“ deckt Fließtext nicht ab. | je Wort entscheiden: ersetzen („Hauptrouter“ statt „Gateway“) oder beim ersten Vorkommen je Karte erklären; ein Test liest die sichtbaren Texte von „Einfach“ |
| U16 | P2 | „Firewall“, „WireGuard“, „SSH“, „Backup“ und „RSSI“ fehlen in der Liste der Begriffe (**gesehen:** `glossary/terms.ts`). | fünf Einträge ergänzen, Deutsch und Englisch |

### 3.6 Handy und kleine Bildschirme

| Nr. | P | Befund | Beleg | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| U17 | P2 | Bei 320 px bricht in „Router-Updates“ der Text neben dem Knopf mitten im Wort („Hauptroute-r“). | **gesehen** im Bild | Knopf unter den Text, sobald es eng wird |
| U18 | P2 | In „Experte“ am Handy belegen Kopf, Filter, Fußleiste und Navigation mehr als die Hälfte des Bildes. Bei 320 × 640 bleiben für den Inhalt des Tabs „Clients“ kaum zwei Zeilen. | **gesehen** im Bild | Fußleiste am Handy einklappbar, Filter zum Aufklappen |
| U19 | P2 | Quer bei 640 × 360 ragt die Liste „Top Talker“ der Fußleiste rechts hinaus. | **gemessen:** 11 Elemente, bis 702 px | Fußleiste umbrechen |
| U20 | P2 | Schrift von 9 bis 11 Punkten in „Experte“: Titel der Fußleiste (9), „Top Talker“ (10,5), Zusätze in Listen (10 bis 11). | **gemessen** | mindestens 11, am Handy 12 |
| U21 | P2 | Die Knöpfe der Begriffe sind 12 bis 16 Punkte hoch, in der Fußleiste mit Schrift 9. Die Einträge von „Top Talker“ sind 15 hoch. Das Mindestmaß ist 24. | **gemessen:** in „Einfach“ 23 bis 29 Stellen, in „Experte“ bis 43 je Seite | Tippfläche vergrößern, ohne dass der Text größer wirkt |
| U22 | – | Kein Befund: Tabellen mit vielen Spalten lassen sich schieben (Wochenbericht, „Was wäre, wenn“, Verkabelung, Switch) und zeigen das am Rand. | **gemessen** | – |

### 3.7 Tastatur und Barrierefreiheit

| Nr. | P | Befund | Beleg | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| U23 | P1 | In „Experte“ sind die Zeilen in Geräte, Clients, Verkabelung, Alarme, Traffic und in der Liste der Konfiguration `div` mit Klick. Mit Tab erreicht man sie nicht, ein Bildschirmleser nennt sie nicht als Knopf. Dasselbe gilt für Router-Karten und Geräte-Punkte in der Topologie. | **gemessen:** 3 bis 25 je Seite; **gesehen:** `DevicesView.tsx:133`, `ClientsView.tsx:197`, `AlertsView.tsx:174`, `ConfigManagerView.tsx:154` | echte Knöpfe oder Rolle, Tab und Eingabetaste; Regel im Test |
| U24 | – | „Einfach“ hat diesen Fehler nicht. | **gemessen:** 0 | – |
| U25 | P2 | 12 Felder haben nur einen Platzhalter als Namen („Name, IP, MAC, Hersteller…“). | **gemessen** | `aria-label` |
| U26 | P2 | Es gibt keine Überschrift der ersten Ebene; „Einfach“ beginnt mit der zweiten. | **gemessen** | „Mein Netzwerk“ als erste Ebene |
| U27 | P2 | Ankreuzfelder sind 22 × 22 Punkte groß. | **gemessen:** 5 | 24 |
| U28 | – | Kontrast prüft schon ein Test (`textContrast.mjs`). Bewegung lässt sich abschalten (13 Regeln für „weniger Bewegung“). Die Erklärung der Begriffe schließt mit Escape. | **gesehen** | mit einem Bildschirmleser einmal von Hand prüfen |

### 3.8 Für Fachleute

| Nr. | P | Befund | Beleg | Vorschlag |
| :--- | :--- | :--- | :--- | :--- |
| U29 | P2 | Keine Tabelle lässt sich durch Tippen auf die Spalte sortieren. Einige haben ein Auswahlfeld dafür. | **gesehen:** 32 Spaltenköpfe, keiner mit Klick | Sortieren in Clients, Geräte, Stabilität |
| U30 | P2 | Export als CSV gibt es in Traffic Analytics, Netzwerkdiagnose und Internet-Protokoll. Clients, Geräte und Alarme haben keinen. | **gesehen** | drei weitere Exporte im Browser, ohne neuen Aufruf |
| U31 | P2 | Zeiträume heißen je Modul anders (24 Stunden, 7 und 30 Tage, eigene Felder). | **gesehen** | eine gemeinsame Auswahl |
| U32 | P3 | Es fehlen eine Ansicht der Routen und eine Sammel-Datei „alles für die Fehlersuche“. | **gesehen** | eigener Plan |
| U33 | – | Kein Befund: Fachleute müssen durch keinen Assistenten. Alle Tabs sind direkt erreichbar, Sprünge zwischen Modulen gibt es (`openEnterpriseTab`, „Im Tab … öffnen“ der Zeitreise). | **gesehen** | – |

## 4. Die acht Aufgaben für „Einfach“

Jede Aufgabe öffnet eine vorhandene Zeile. Es entsteht kein zweiter Ablauf.

| Aufgabe | Öffnet heute vorhandene Funktion | Fehlt |
| :--- | :--- | :--- |
| Mein Internet funktioniert nicht | Knopf „Mein Internet geht nicht“ | – |
| Mein WLAN ist langsam | „Router richtig aufstellen“, „WLAN-Abstimmung“, „Geräte am besten Router“ | ein Einstieg, der die drei nennt |
| Ein Gerät verliert ständig die Verbindung | „Sorgenkinder“ | – |
| WLAN-Passwort ändern | „WLAN-Passwort ändern“ | nur für Administratoren, Hinweis für andere |
| Ein neues Gerät ist im Netz | „Neue Geräte“ | – |
| Gäste-WLAN | „Gäste-WLAN“ | ein neues Gäste-WLAN anlegen ist nur eine Idee |
| Router aktualisieren | „Router-Updates“ | – |
| Router sichern | „Router-Sicherungen“ | Knopf „Jetzt sichern“ (U11) |

## 5. Zwanzig Abläufe für die Tests

Mit Beispieldaten im Browser (Schritt 12). „Gerät“ heißt: zusätzlich an echter Hardware zu prüfen.

### Für Laien

| Nr. | Ablauf | Weg heute | Lücke | Gerät |
| :--- | :--- | :--- | :--- | :--- |
| A1 | Ersten Router hinzufügen | Startassistent | U2, U6 | ja |
| A2 | Internetstatus verstehen | Zustand, Kachel, Knopf | – | bei echtem Ausfall |
| A3 | WLAN-Problem erkennen | drei Karten | U8, U10 | ja |
| A4 | Instabiles Gerät finden | „Sorgenkinder“ | – | nach einer Woche |
| A5 | Neues Gerät einordnen | „Neue Geräte“ | – | eigenes Handy |
| A6 | Gäste-WLAN nutzen | Karte mit QR-Code | – | QR-Code scannen |
| A7 | WLAN-Passwort ändern | Karte in vier Schritten | – | erster echter Lauf |
| A8 | Router-Update vorbereiten | „Router-Updates“ | U17 | – |
| A9 | Sicherung anlegen | nur in „Experte“ | U11 | – |
| A10 | Eine Fehlermeldung verstehen | je Karte | U1, U3 | – |

### Für Fachleute

| Nr. | Ablauf | Weg heute | Lücke | Gerät |
| :--- | :--- | :--- | :--- | :--- |
| B1 | VLAN untersuchen | Router-Karte, VLAN-Übersicht, Firewall-Matrix | – | Vergleich mit LuCI |
| B2 | Port-Zuordnung nachvollziehen | Verkabelung, Switch, Router-Karte | U23 | Hersteller an Router-Ports |
| B3 | Roaming analysieren | Stabilität, Roaming-Prüfung, „Geräte am besten Router“ | – | Wechsel mit dem Handy |
| B4 | Traffic-Spitzen untersuchen | Traffic Analytics | U29 | Zähler bei Offload |
| B5 | DNS- oder Gateway-Fehler finden | Netzwerkdiagnose | U1c | echte Ziele |
| B6 | Einstellungen vergleichen | Konfiguration, Vergleich | – | – |
| B7 | Vorfall nachstellen | Zeitreise | ab Werk aus | – |
| B8 | Sicherheitsvorfall untersuchen | Security Center | – | – |
| B9 | Plan der Selbstheilung prüfen | Tab mit Probelauf | – | Abnahme je Router |
| B10 | Diagnose exportieren | Diagnosedatei von Home Assistant, CSV in drei Modulen | U30, U32 | Download in der App |

## 6. Was dieser Plan bewusst nicht tut

- Kein neues Aussehen. `brand/` bleibt die eine Quelle.
- Keine zweite Verwaltung für „Einfach“. Jede neue Stelle öffnet Vorhandenes.
- Kein neuer Aufruf am Router, keine neue Abhängigkeit, keine geänderte Entitäts-ID.
- Kein Riegel wird geöffnet, kein Schalter ab Werk umgestellt.
- Keine neuen Module, solange die Befunde oben offen sind.

## 7. Was nur ein Mensch prüfen kann

Die Messung findet Überlauf, kleine Knöpfe und fehlende Namen. Sie findet nicht, ob jemand einen Satz versteht. Der Punkt
„Jemand ohne Technikwissen probiert Einrichtung und ‚Einfach‘ aus“ in TODO.md bleibt deshalb der wichtigste offene Test.
Vorschlag für den Ablauf: die Aufgaben A1 bis A10 vorlesen, zusehen, nichts erklären, mitschreiben, wo die Person stockt.
