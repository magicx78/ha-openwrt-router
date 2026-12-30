# Panel: Ansicht „Einfach“ und „Experte“

Das Topologie-Panel hat zwei Ansichten auf dieselben Daten. Code:
`custom_components/openwrt_router/frontend/topology/src/simple/`.

| | Einfach | Experte |
|---|---|---|
| Für wen | Alle, die nur wissen wollen, ob es läuft | Administratoren, Technikinteressierte |
| Aufbau | Eine Seite: Zustand, Probleme, Geräte, dann je Thema eine Zeile zum Aufklappen | Tabs, Karte, Enterprise-Module in vier Bereichen (`GROUPS` in `enterprise/registry.ts`) |
| Zustand | Zwei Sätze (was los ist, ob du etwas tun musst), fünf Kacheln | Statusleiste, Fußzeile, Messwerte |
| Probleme | Nach Art gruppiert, mit Rat | Tab „Alarme“, eine Zeile je Problem; Hinweise darunter; CSV |
| Geräte | Suche, Kabel/WLAN, Empfang gut/mittel/schwach | dBm, Band, VLAN, Hersteller; sortieren, CSV |
| Geräteakte | antippen, „Name und Notiz ändern“ ([device-records.md](device-records.md)) | im Tab „Clients“, dazu „Alle bekannten Geräte“ |
| Gerät aufwecken | „Kabelgeräte und ausgeschaltete Geräte zeigen“, Gerät antippen, „Aufwecken“ | „Alle bekannten Geräte“, „Aufwecken“ |
| Gäste-WLAN | an/aus, QR-Code nach Freigabe ([guest-wifi.md](guest-wifi.md)) | – |
| WLAN-Passwort ändern | einmal für alle Router, danach die fehlenden Geräte, nur Administratoren ([wifi-password.md](wifi-password.md)) | Enterprise-Tab „WLAN-Passwort“, gleicher Inhalt |
| Adressen im Netz (nur Administratoren, Ändern ab Werk aus) | welches Gerät welche Adresse hat, „Immer dieselbe Adresse“ je Gerät, Warnungen mit Rat ([dhcp.md](dhcp.md)) | Enterprise-Tab „Adressen (DHCP)“: Bereich, Gültigkeit, DNS, Optionen, IPv6 und feste Adressen je Netz und Router |
| WLAN-Nachtruhe | WLANs, Uhrzeiten und Tage wählen, für eine Nacht aussetzen ([wifi-night-rest.md](wifi-night-rest.md)) | dieselbe Karte als Tab unter „Enterprise“ |
| Neue Geräte (nur Administratoren) | Karte: unbekanntes Gerät erlauben, ins Gäste-WLAN bitten, sperren; Handys wählen ([new-devices.md](new-devices.md)) | dieselbe Karte als Tab unter „Enterprise“ |
| Änderungen (nur Administratoren) | die letzten Änderungen am Netz, „Rückgängig“ in der Zeile ([changes.md](changes.md)) | Tab unter „Enterprise“: dazu Routine, Filter, technische Angaben |
| Was ist passiert? (nur Administratoren) | Änderungen, Ausfälle und Probleme in Sätzen, Suche, „Nur Probleme“ ([log.md](log.md)) | Tab „Protokoll“: Router-Meldungen, Filter, Wortlaut, CSV, Aufzeichnung; daneben die Zeitreise |
| Urlaubsmodus | vorbereiten, starten, beenden, danach ein Rückblick ([vacation-mode.md](vacation-mode.md)) | dieselbe Karte als Tab unter „Enterprise“ |
| Internet-Pause (noch gesperrt) | Geräte pausieren und freigeben ([internet-pause.md](internet-pause.md)) | dieselbe Karte im Tab „Clients“ |
| „Mein Internet geht nicht“ | Knopf unter den Kacheln: ein Satz, woran es liegt, und was zu tun ist ([internet-help.md](internet-help.md)) | – |
| Notfallblatt | eine Seite zum Ausdrucken: neu starten, Orte, Telefonnummern ([emergency-sheet.md](emergency-sheet.md)) | – |
| Internet-Protokoll | Ausfälle, Datei für den Anbieter | Tab „Alarme“: dazu Verfügbarkeit, nicht gezählte Zeiten, CSV |
| WLAN-Abstimmung | Karte: ein Satz, acht Angaben (dabei die Roaming-Prüfung, [wifi-roaming.md](wifi-roaming.md)), Stand der automatischen Kanalwahl, kein Knopf ([wifi-tuning.md](wifi-tuning.md)) | Tab unter „Enterprise“: Schalter der automatischen Kanalwahl, Schritte, Gründe, Roaming-Prüfung je WLAN, Nachbar-WLANs, Suche |
| Sorgenkinder | Karte: welche Geräte immer wieder rausfliegen, Grund oder Vermutung, Rat ([trouble-devices.md](trouble-devices.md)) | Diagnose, „Stabilität“: dazu Messwerte und Fehlerzahlen, Antippen öffnet das Gerät |
| Geräte am besten Router | Karte: welches Gerät woanders besser verbunden wäre, mit Rat ([router-choice.md](router-choice.md)) | Abschnitt im Tab „WLAN-Abstimmung“: Messwerte, mögliche Ursache, Lücken an den Routern |
| Aufstellen (nur Administratoren) | Karte „Router richtig aufstellen“: Rundgang mit dem Handy, Empfang je Raum, Platz für einen weiteren Router ([router-placement.md](router-placement.md)) | dieselbe Karte als Tab „Aufstellen“ unter „Enterprise“, mit dBm, Router und Band |
| Router-Sicherungen | Karte, nur für Administratoren: gesichert oder nicht, „Alle Router jetzt sichern“, beschreiben, löschen, zwei Router vergleichen, verschlüsseln ([configuration-manager.md](configuration-manager.md)) | Tab „Konfiguration“: dazu einzeln sichern mit Beschreibung, prüfen, Export, Drift, Anleitung zum Wiederherstellen |
| Router ersetzen (nur Administratoren, Umstellen noch gesperrt) | Karte: welcher Router vorbereitet ist, geführt vom Anschließen bis „Alles gut“ ([replace-router.md](replace-router.md)) | Tab „Router ersetzen“ unter „Enterprise“: dazu immer die Tabelle der Buchsen |
| Portfreigaben (nur Administratoren) | Karte: was ist aus dem Internet erreichbar, Risiko, Rat, Knopf je Portfreigabe, Assistent für neue Zugänge, Löschen und Zurückholen ([port-openings.md](port-openings.md)) | Tab unter „Enterprise“: Ports, Ziele, Absender, UPnP, nicht Ausgewertetes; Freigaben anlegen, ändern, löschen |
| Firewall (nur Administratoren) | Karte „Netze trennen“: welches Netz wohin darf, ein Schalter je Zeile, Hinweise mit „Beheben“ ([firewall.md](firewall.md)) | Tab unter „Enterprise“: Matrix, Regeln, Weiterleitungen, Grundeinstellung je Router, Unterschiede |
| Sicherheit | Karte: ist etwas aufgefallen, was ist zu tun, „Das ist in Ordnung“ ([security-center.md](security-center.md)) | Tab „Security Center“: Belege, Zeitleiste, Geräte, Erkennungen, Einstellungen; Schild an Routern und Geräten |
| Wochenbericht | Karte in Alltagssprache | Tab unter „Enterprise“ mit Tabellen ([weekly-report.md](weekly-report.md)) |
| Internet-Nutzung | üblich oder mehr als sonst, Rat, Geräte mit Namen | oben in „Traffic Analytics“: dazu Vergleichswerte, 14 Tage, alle Geräte ([internet-usage.md](internet-usage.md)) |
| Selbstheilung | Eine Wahl für alle Router, geführte Reparatur; Reparieren noch gesperrt | Tab „Self-Healing“: dazu je Router, Grenzen, Probelauf ([self-healing.md](self-healing.md), Abschnitt 19) |
| Verbindung der Router | Karte: wo es klemmt, was zu tun ist; ein Administrator schaltet die Prüfung ein | „Netzwerkdiagnose“ unter „Enterprise“: Antwortzeit, Jitter, Verlust, Grund ohne Test ([network-diagnostics.md](network-diagnostics.md), Abschnitt 16) |
| VPN und DynDNS (zwei Zeilen) | läuft oder nicht, wer verbunden ist, für Administratoren ein und aus, zusammen und einzeln; nur wenn es das gibt | Tab unter „Enterprise“: Handshake, Mengen, Gegenstellen, DuckDNS-Einträge ([vpn-status.md](vpn-status.md), [remote-access.md](remote-access.md)) |
| Router-Updates | einzeln oder alle, mit oder ohne Backup, nur Administratoren | Enterprise-Tab „Updates“: dazu die Reihenfolge ([firmware-update.md](firmware-update.md)) |
| Was wäre, wenn ein Router ausfällt? | in der Zeile „Router“ einen Router antippen: Internet weg?, was fällt aus, was wechselt, beste Reihenfolge ([router-outage.md](router-outage.md)) | Seitenfenster eines Routers und Tab „Was wäre, wenn“ unter „Enterprise“: alle Router nebeneinander, Sicherheit und Grundlage je Gerät |
| Router | läuft / antwortet nicht, Zahl der Geräte | CPU, RAM, Ports, Firmware, Kanäle |

## Aufbau von „Einfach“ (seit 2026-12-28)

„Einfach“ hatte zuletzt 17 Karten untereinander, mehrere Bildschirme lang. Jetzt steht offen nur, was
jeder braucht; alles andere ist eine Zeile.

1. **Zustand:** ein Satz, was los ist, und einer, ob du etwas tun musst („Du musst nichts tun.“ oder „Bitte sieh dir unten
   2 Dinge an.“). Darunter fünf Kacheln: Internet, WLAN, Router, Geräte, Probleme.
2. **Was ist los?** Probleme mit Rat, nur wenn es welche gibt.
3. **Zeilen, die etwas wollen:** Meldet eine Karte „Achtung“ oder „Problem“, rückt ihre Zeile von selbst
   hierher, mit Zeichen und einem Satz („Sicherheit: 2 Dinge solltest du ansehen“). Eine
   geöffnete Zeile bleibt an ihrem Platz, bis du sie schließt.
4. **Was möchtest du tun?** Sieben Aufgaben in Alltagssprache („Besuch ins WLAN lassen“). Ein Tipp öffnet die Zeile, die das
   schon kann, und springt dorthin. Der achte Fall, „Mein Internet geht nicht“, hat seinen Knopf unter den Kacheln.
5. **Geräte** mit Suche.
6. **Mehr über dein Netzwerk:** je Thema eine Zeile mit Zeichen, Name und einem Satz. Antippen öffnet die
   Karte, wie sie vorher war. Unten in der Karte führt „In „Experte“ öffnen“ zum passenden Tab, wenn es dort mehr gibt,
   und „Begriffe:“ erklärt die Fachwörter der Karte ([panel-glossary.md](panel-glossary.md)). Router und Wochenbericht bleiben auch mit Warnung hier, weil ihr Inhalt
   schon unter „Was ist los?“ steht oder ein Rückblick ist.
7. **Hilfe.**

Die Tabelle oben gilt weiter: Sie sagt, was eine Karte zeigt, wenn sie offen ist.

**Neue Karte einhängen:** in `SimpleView.tsx` als `<Fold topic="…" hint="…"><Karte … /></Fold>`. `Fold`
(`simple/Fold.tsx`, Regeln in `foldModel.ts`) liest aus der Karte: `section.simple-card > h2` als Name,
das erste Element mit `simple-tone--ok|warn|bad|unknown` als Zustand (eine Listenzeile nur mit
`simple-problem`), darin das Element mit `__title` in der Klasse als Satz. Ohne Zustand steht der
`hint` da. Zeigt die Karte nichts, gibt es keine Zeile. `warn` und `bad` nur setzen, wenn jemand etwas
tun soll. `quiet` hält eine Zeile an ihrem Platz (Wochenbericht, WLAN-Abstimmung). `topic` ist der feste Name der Zeile
(`Topic` in `simple/tasks.ts`), jeder nur einmal. Dazu gehört ein Eintrag in `simple/expertTargets.ts`: wohin „In „Experte“ öffnen“
führt, oder `null`, wenn es dort nichts dazu gibt (Gäste-WLAN, Notfallblatt). Der Knopf fehlt, wenn dieser Benutzer den Tab nicht hat.

**Neue Aufgabe:** Eintrag in `TASKS` (`simple/tasks.ts`) mit den Namen der Zeilen. Eine Aufgabe bringt nie einen eigenen Ablauf
mit. Fehlt ihre Zeile auf der Seite, etwa weil sie nur Administratoren sehen, fehlt auch die Aufgabe.

**Erste Wahl:** Ein Administrator ohne gespeicherte Ansicht wird einmal gefragt: „Wie möchtest du dein
Netzwerk sehen?“ mit „Einfach“ und „Experte“ (`FirstChoice.tsx`). Wer die Integration einrichtet, ist
Administrator und landete vorher ungefragt in „Experte“.

**Namen in beiden Ansichten:** Heißt ein Tab in „Experte“ anders als die Zeile in „Einfach“, steht oben im Tab „In „Einfach“ heißt das
„Sicherheit“.“. Der Name kommt aus `name` in `expertTargets.ts`; ein Test vergleicht ihn mit der Überschrift der Karte.

## Regeln

- **Nur Anzeige, keine Rechte.** Der Schalter gibt nichts frei und sperrt nichts. Wer was lesen oder
  ändern darf, prüft das Backend bei jedem Aufruf. Reine Admin-Tabs bleiben auch in „Experte“ für
  andere Benutzer verborgen.
- **Vorgabe:** Administratoren werden beim ersten Öffnen einmal gefragt, alle anderen starten mit
  „Einfach“. Eine Dashboard-Karte, die das Panel öffnet, fragt nicht. Eine gewählte Ansicht geht vor. Der Sprung aus einer Zeile
  nach „Experte“ ist keine Wahl: Beim nächsten Öffnen startet das Panel wieder wie gewählt. Sie liegt nur im Browser (`localStorage`, `openwrt-topology-view`), gilt also je
  Gerät und nicht je Benutzerkonto.
- **Gleiche Problemzahl.** Beide Ansichten nutzen `collectProblems`. „Einfach“ fasst zusammen, die
  Summe bleibt gleich (Test in `simple.test.mjs`). Eine neue Regel in `useAlerts.ts` braucht dort
  einen Text in `simpleModel.ts`, sonst erscheint sie als „weiterer Hinweis“.
- **Nichts behaupten, was die Daten nicht sagen.** Ohne Messung steht „Unbekannt“. Antwortet der
  Hauptrouter Home Assistant nicht, ist auch der Zustand des Internets unbekannt.
- **„Muss ich etwas tun?“** (`todoLine` in `simpleModel.ts`) zählt die Probleme mit einem Rat, den jemand befolgen soll, und
  die Zeilen, die nach oben rücken. Was von selbst vergeht (`waits` in `KINDS`), zählt nicht. Ist der Zustand des Internets
  oder des WLANs unbekannt, steht dort kein „Du musst nichts tun“. Der Satz erscheint erst vier Sekunden nach dem Öffnen, damit
  nicht erst Entwarnung dasteht und dann eine Karte warnt.
- **Kachel „WLAN“** (`wifiInfo`): „WLAN läuft“, wenn jeder Router mit eingeschaltetem WLAN antwortet, „An 2 von 3 Routern“,
  wenn einer davon nicht antwortet, „Ausgeschaltet“ nur, wenn jeder Router, der antwortet, das selbst meldet. Bei Routern, die nur über SSH abgefragt werden, zählt die Einstellung. Ein absichtlich ausgeschaltetes
  WLAN ist kein Problem und färbt nichts. Die Angabe kommt aus der letzten Abfrage, ohne neuen Aufruf.
- **Empfang:** ab −65 dBm „gut“, ab −75 dBm „mittel“, darunter „schwach“ (`signalQuality`). Kein Wert
  bei Kabel, altem Stand oder fehlender Messung.
- **Geräte ohne Namen** heißen in beiden Ansichten nach dem Hersteller („Sonos …12:34“), bei zufälliger
  Adresse „Privat-MAC …12:34“. Dort wird kein Hersteller geraten, die Details sagen warum
  (`manufacturerText`).
- Schlechter Empfang einzelner Geräte ist ein Hinweis, kein Problem: Er macht die Kopfzeile nicht gelb und zählt weder in
  „Einfach“ noch in „Experte“ noch in den Karten mit. Gibt es nur solche Hinweise, heißt der Abschnitt „Gut zu wissen“.

## Entwicklung

Knöpfe, Schalter und Listen kommen aus gemeinsamen Bausteinen: [panel-look.md](panel-look.md).

`npm run dev`, dann `/?nonadmin` für den Start wie ein normaler Benutzer. Beispieldaten kommen aus
`mockData.ts`, eine erfundene Firewall mit `/?firewallmock` (auch `=safe`, `=unreachable`, `=off`, `=trial`, `=done`, `=reverted`), erfundene Portfreigaben mit `/?openingsmock` (auch `=none`, `=low`, `=unreadable`, `=nogateway`, `=edit` mit Assistent), für die Selbstheilung mit `?healmock=locked|ask|open|auto|manual|off`,
für die Router-Sicherungen mit `?configmock` (auch `=encrypted`, `=empty`, `=conflict`),
für die Hilfe „Mein Internet geht nicht“ mit `?helpmock=provider|main_down|router_down|weak|device|offline`,
für das Notfallblatt mit `?sheetmock=filled|empty|nomodem`,
für die Änderungen mit `?changesmock` (auch `=empty`, `=inuse`),
für die Verbindung der Router mit `?linksmock=off|good|stuck|waiting`, für die
Router-Updates mit `?firmwaremock=default|locked|trial|owut|fail`.
