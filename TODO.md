# TODO — ha-openwrt-router

Stand: 2027-01-02 · Version: v1.87.1

Hier steht nur, was noch offen ist. Was fertig ist, steht im [Änderungsprotokoll](CHANGELOG.md), Hintergrund und
abgehakte Punkte im [Archiv](docs/TODO-ARCHIV.md), Wünsche ohne Termin und bekannte Grenzen in [Ideen](docs/IDEEN.md).

## Auf einen Blick

| Gruppe | Was fehlt |
| :--- | :--- |
| [Braucht den Nutzer](#braucht-den-nutzer) | Entscheidungen, eigene Geräte und Konten, oder ein Eingriff, der eine Freigabe braucht |
| [Braucht die echte Anlage](#braucht-die-echte-anlage) | Ansehen und Messen an echten Routern oder über mehrere Tage |
| [Machbar ohne echte Hardware](#machbar-ohne-echte-hardware) | Reste aus der Qualitätsphase, der Korrekturrunde 1.87.0 und dem Repo-Check, Rest von Schritt 6 der Bedienung |
| [In einem eigenen Thread oder Pull-Request](#in-einem-eigenen-thread-oder-pull-request) | Dort in Arbeit oder eingeplant |

**Fertig gebaut, aber noch gesperrt.** Jeder Riegel öffnet erst nach einer Prüfung am echten Router und mit einem Ja des
Nutzers, in einem eigenen Pull-Request:

| Funktion | Was bis zur Freigabe fehlt |
| :--- | :--- |
| Adressbereich, Optionen und Verteiler ändern (DHCP) | Eine kleine Änderung an einem Router und zurück; feste Adressen sind frei |
| Internet-Pause je Gerät | Abnahme am Hauptrouter |
| Router ersetzen | erster Lauf auf einem echten Gerät; in der virtuellen Maschine ist der ganze Weg geprüft |
| Selbstheilung | am Test-Router belegt, jetzt die übrigen einzeln freigeben |

> Abgehakt wird nur, was im Code oder durch eine dokumentierte Prüfung belegt ist. „Teil A“ meint
> `docs/plans/2026-12-21-pruefergebnis-teil-a.md` (Prüfung an der echten Instanz mit 1.59.10, 2026-12-21).
> In Klammern steht das Thema; unter diesem Namen steht der Hintergrund im Archiv.

## Braucht den Nutzer

Entscheidungen, eigene Geräte und Konten, oder ein Eingriff, der eine Freigabe braucht.

- [ ] **Bedienung mit einer Person ohne Vorwissen prüfen:** Sie löst die Aufgaben A1 bis A10 am echten Panel, ohne Hilfe.
  Dazu einmal am echten Handy und mit einem Bildschirmleser durch „Einfach“ und „Experte“ gehen. Beides ist bisher nur
  gemessen und im Test-Browser geprüft, siehe [Abschlussbericht](docs/plans/enterprise-product-audit-abschluss.md).
  (Bedienung für Laien und Fachleute)
- [ ] **Rundgang an einem Ort ohne WLAN prüfen** (Karte „Router richtig aufstellen“): Am 2026-12-28 brach die Messung an
  einer Stelle mit sehr schwachem WLAN ab. Jetzt soll dort „Kein stabiles WLAN“ stehen, und der Rundgang nach einem Wechsel
  der App weitergehen. Bisher nur mit simulierten Routern geprüft. Dazu: Passt „schwach“ zu dem, was man im Raum merkt?
  (Hilfe beim Aufstellen)
- [ ] **Rundgang mit Live-Werten am echten Handy ansehen** (docs/router-placement.md): Durchsatz, Antwortzeit und Jitter beim
  Laufen, Verbindung in Mbit/s, Handy von Hand eintragen, einen Raum zweimal messen. Passt der Durchsatz ungefähr zu einer
  anderen Mess-App? Bisher nur im Browser mit nachgestellter Leitung geprüft. (Hilfe beim Aufstellen)
- [ ] **Beim nächsten echten Ausfall oder Router-Neustart ansehen** (Netz-Ampel, Internet-Protokoll, Wochenbericht,
  Mein Internet geht nicht):
  - [ ] Netz-Ampel: Werden die Lampen gelb oder rot, und ist danach alles wieder wie vorher?
  - [ ] „Mein Internet geht nicht“ drücken: Stimmt der Satz? (docs/internet-help.md)
  - [ ] Internet-Protokoll: Stimmen Grund und Dauer?
  - [ ] „Internet-Nutzung“, „Portfreigaben“, „Adressen im Netz“ und „Firewall“ während des Ausfalls öffnen: Nennen alle
    weiterhin denselben Hauptrouter?
  - [ ] Wochenbericht danach: Nennt er dieselben Zahlen wie das Internet-Protokoll?
- [ ] **Rundgang in der Companion-App, etwa 20 Minuten,** am eigenen Handy, Notfallblatt auch am iPad. Im Browser am
  Computer geprüft; offen sind die App und das Drucken am echten Gerät. (Ansichten „Einfach“ und „Experte“, Einheitliches Aussehen, Dashboard-Karten,
  Internet-Protokoll, Notfallblatt)
  - [ ] „Einfach“ und „Experte“ durchsehen: Ist das neue Aussehen überall so wie gewünscht? (docs/panel-look.md)
  - [ ] Einen Fachbegriff antippen, die Erklärung öffnet und schließt.
  - [ ] „Experte“: Router-Karte ziehen, Kabel antippen, Client-Listen öffnen (Teil A, A13b).
  - [ ] Dashboard-Karten ansehen.
  - [ ] Datei des Internet-Protokolls speichern.
  - [ ] Notfallblatt (docs/emergency-sheet.md): vorher Orte und Telefonnummern eintragen, dann in der App „Als Datei
    speichern“ und im Browser „Drucken“.
- [ ] **Jemand ohne Technikwissen probiert Einrichtung und „Einfach“ aus** und sagt, wo er hängen bleibt.
  (Ansichten „Einfach“ und „Experte“)
- [ ] **Firewall, erste Änderung am echten Router** (docs/firewall.md): nur mit Ja des Nutzers, zu Hause, mit einer
  unwichtigen Verbindung. Danach prüfen: Countdown, „Behalten“, „Rückgängig“ und dass die Auswertung zu LuCI passt.
  Bisher nur in OpenWrt in der VM und mit simulierten Routern geprüft. (Firewall)
- [ ] **Einzelnen VPN-Zugang und einzelnen DuckDNS-Eintrag am echten Router schalten** (docs/remote-access.md): nur mit Ja
  des Nutzers; der Zugang zum zweiten Standort trennt diesen. (Fernzugriff)
- [ ] **Menüpunkte der FRITZ!Box gegen den letzten Schritt des Assistenten halten** (docs/port-openings.md), sobald eine
  Freigabe wirklich gebraucht wird. (Fernzugriff)
- [ ] **Erstes Handy per QR-Code ins echte VPN holen** (docs/vpn-devices.md): nur mit Ja des Nutzers; danach das
  Test-Gerät wieder entfernen. (Fernzugriff)
- [ ] **„Neue Geräte“ am eigenen Handy einschalten** (docs/new-devices.md): kommt die Testnachricht an, öffnet Antippen die
  richtige Karte in der App (iPhone und Android), und geht „Erlauben“ direkt? (Neue Geräte)
- [ ] **Gäste-WLAN nach dem Update prüfen** (die Karte erkennt das Gäste-WLAN, Stand 1.61.0): freigeben, QR-Code mit iPhone und Android scannen, als
  normaler Benutzer ansehen; das Haupt-WLAN muss abgelehnt werden. (Ansichten „Einfach“ und „Experte“)
- [ ] **Einrichtung ohne „Rechte einrichten“ an einem echten, neuen Router durchspielen.** Der Weg mit „Rechte einrichten“ ist
  seit 2026-12-30 belegt (docs/plans/2026-12-30-ap8-einrichtung-befunde.md). (Startassistent für neue Router)
- [ ] **Switch:** prüfen, ob die Einstellungen einen Stromausfall überstehen. (frühere Arbeitssitzungen)
- [ ] **WLAN-Bericht vom 2026-12-08 sichern:** Er und das Diagnose-Werkzeug liegen nur lokal. Darin
  offen: ap2 und ap6 nicht geprüft, Umgang mit `roam_trigger_snr = -78`, Auswertung der
  Messwoche 8. bis 12.12. (frühere Arbeitssitzungen)
- [ ] **Ortsfestes Gerät mit −88 dBm am Gateway:** Kein Router empfängt es gut; Standort oder
  näherer AP nötig (`docs/plans/2026-12-21-schwache-wlan-signale.md`). (frühere Arbeitssitzungen)
- [ ] **Alte Zweige und Testordner aufräumen** (Liste:
  `docs/plans/2026-12-21-loeschliste-worktrees-branches.md`; am 2026-12-27 sind 20 vollständig
  gemergte Zweige auf GitHub gelöscht, 49 bleiben; offen sind Testordner und Sicherungen der Abnahmen auf dem HA-Host). (frühere Arbeitssitzungen)
- [ ] **Verschlüsselung an der echten Instanz einschalten** (macht der Nutzer selbst, er wählt die
      Passphrase): danach ältere Archive umwandeln und einmal mit dem Notfall-Code entsperren.
  (Configuration Manager)
- [ ] **7. Übersicht offener Türen:** Einträge mit LuCI vergleichen (braucht eine Anmeldung am Router).
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **WLAN-Passwort: erster echter Lauf mit dem Gäste-WLAN.** Freigeschaltet mit Ja des Nutzers (28.12.2026); das neue
  Passwort gibt er selbst ein. Danach ansehen: Dauer, Mesh auf 2,4 GHz, Liste der fehlenden Geräte. (WLAN-Passwort)
- [ ] **WLAN-Passwort: beim ersten Lauf an echten Routern auch den Rückweg stoppen.** Zeit vom Zurücknehmen bis zur
  Meldung „zurück“ und bis sich ein Gerät wieder anmelden kann, je Router. In der virtuellen Maschine lagen dazwischen
  rund 35 Sekunden, weil das Funkmodul neben dem Mesh ein zweites Mal starten musste. Den Ablauf
  beschreibt P6 in [der Praxisabnahme](docs/plans/2027-01-01-praxisabnahme.md): Das Panel zu schließen reicht nicht, Home
  Assistant bestätigt selbst. Auf einem Radarkanal gibt OpenWrt in der Minute des Zuhörens keine Auskunft, das Vorbereiten
  wird so lange abgelehnt. (WLAN-Passwort)

## Braucht die echte Anlage

- [ ] **Zustandsmeldungen an der echten Anlage ansehen** ([docs/status-claims.md](docs/status-claims.md)), nur ansehen:
  1. Einen Access Point (nicht den Hauptrouter, kein Update läuft) für drei Minuten vom Strom nehmen. Erwartet: Router „nicht
     erreichbar“, seine Geräte „zuletzt gesehen“ oder frisch an einem anderen Router, Internet weiter „läuft“, Ampel gelb.
  2. Am Hauptrouter das WAN-Kabel für drei Minuten ziehen. Erwartet: „Kein Internet“, Ampel rot nach zwei bis drei Minuten,
     ein Ausfall im Internet-Protokoll.
  3. Nur wenn der Nutzer es will: `uhttpd` am Hauptrouter für drei Minuten stoppen. Erwartet: „Internet läuft“ mit Hinweis
     auf den Router, kein Ausfall im Protokoll.
  4. Ein WLAN an einem Router ausschalten (Test-Router) und ansehen: Dashboard-Karte, Details, Kurzinfo und Kachel „WLAN“
     nennen es als aus, die anderen Router zählen weiter. (Q4)
  Gilt als bestanden, wenn in keinem Fall ein Wert als aktuell dasteht, der es nicht ist. (Zustandsmeldungen)

Ansehen und Messen an echten Routern oder über mehrere Tage. Ohne Freigabe nur lesend.

- [ ] **WLAN bei ausgeschaltetem Funk einschalten:** Home Assistant muss den Grund nennen und darf nichts schalten. Dass die
  Schalter auf „aus“ stehen, ist seit 2026-12-30 belegt. (Startassistent für neue Router)
- [ ] **Router vom Typ FRITZ!Box 7580 mit laufendem WLAN ansehen:** Geräte, Funkwerte, Roaming und Kanalwahl. Bisher war das
  WLAN dort aus; alles andere ist seit 2026-12-30 belegt. (Startassistent für neue Router)
- [ ] **Router ersetzen, erster Lauf auf einem echten Gerät** (docs/replace-router.md). Es gibt zurzeit keinen übrigen Router
  (2026-12-28); laufende Router werden dafür nicht benutzt. Es bleibt gesperrt, bis einmal wirklich einer ersetzt wird, dann mit Ja
  des Nutzers. Nur so zu prüfen: ein anderes Modell mit anderen Buchsen und Funkmodulen, Radar-Wartezeit im 5-GHz-Band, PPPoE oder
  VLAN des Anbieters, Startdatei von Hand in LuCI hochladen. Danach `replace_engine.REPLACE_RELEASED` öffnen. (Router ersetzen)
- [ ] **WLAN-Liste nach dem Schalten:** Beim nächsten Schalten eines WLANs nachsehen, dass spätestens nach zwei Abfragen alle WLANs
  des Routers und ihre Geräte in Home Assistant stehen. (Urlaubsmodus)
- [ ] **DHCP: Bereich, Optionen und Verteiler freigeben** (docs/dhcp.md, „Freigabe“): liefen noch nie an einem echten Router. Erst
  mit Ja des Nutzers eine kleine Änderung an einem Router und zurück. (DHCP)
- [ ] **DHCP: Anzeige mit LuCI vergleichen,** nur ansehend: Netze, Adressen, Warnungen über alle Router. (DHCP)
- [ ] **DNS-Hinweise zu nicht vorhandenen Namen beobachten:** Am 2026-12-28 fragten zwei Access Points kurz nach vielen solchen
  Namen, am 2026-12-29 ein frisch angeschlossener dritter. Ursache offen. Kommt das wieder, die Namen im Log des Gateways
  ansehen. (Security Center)
- [ ] **„Mein Handy suchen“ an jedem Router:** Findet es ein Handy nach WLAN aus und an? Die Auswahl selbst ist mit 1.73.0
  angesehen. (docs/router-placement.md)
- [ ] **Sorgenkinder nach einer Woche ansehen:** Stimmen die Geräte, die Gründe und die Startwerte (10 Abbrüche an 3 Tagen)?
  Bleiben Handys, die kurz aus dem Haus gehen, und Batteriegeräte draußen? (docs/trouble-devices.md)
- [ ] **„Neue Geräte“ eine Woche laufen lassen:** Wie viele Nachrichten kommen, melden sich bekannte Handys mit neuer Adresse
  wieder, fehlt ein neues Gerät? „Sperren“ erst, wenn der Nutzer die Internet-Pause möchte. (Neue Geräte)
- [ ] **Was wäre, wenn: nach dem Einspielen ansehen.** Stimmen die Router hinter ap2 und ap4 und die Kabelgeräte, wird der
  Platz von Home Assistant erkannt, und passt die Reihenfolge? (Was wäre, wenn)
- [ ] **Was wäre, wenn: mit einem echten Neustart vergleichen,** zum Beispiel beim nächsten Router-Update: Wechseln die Geräte,
  bei denen „wechselt vermutlich“ steht? (Was wäre, wenn)
- [ ] **Namen von Cast-Geräten und Home Assistant an der echten Anlage ansehen:** Client-Stabilität, „Geräte am besten
  Router“, Security Center und die Ports von Router und Switch nutzen jetzt auch die Namen aus `device_names.py`. Bisher
  nur mit Tests geprüft. (docs/device-records.md)
- [ ] **Karten im neuen Aussehen am echten Dashboard ansehen** (Flächen statt Linien, größere Knöpfe).
  Mit Beispieldaten geprüft und Bilder neu aufgenommen (2026-12-28). (Dashboard-Karten)
- [ ] **„Mein Internet geht nicht“ von unterwegs drücken** (nur lesend): Es soll „nicht im Heimnetz“ sagen. Zu Hause geprüft
  (2026-12-28, Gerät erkannt, Satz richtig). (docs/internet-help.md)
- [ ] **Passwort für einen neuen Router im Dialog vergeben:** an einem echten, frisch installierten OpenWrt
  durchspielen (Meldung „Dieser Router hat noch kein Passwort“, vergeben, Anmeldung an der Weboberfläche
  danach). Bisher nur mit simuliertem Router im Test-Home-Assistant geprüft (2026-12-28). Schreibt auf den
  Router, also nur mit Freigabe. (Startassistent für neue Router)
- [ ] **Die Frage „Einfach oder Experte?“ am echten Panel ansehen.** Das aufgeräumte „Einfach“ ist am Rechner und in
  Handy-Breite angesehen (2026-12-28). (Ansichten „Einfach“ und „Experte“)
- [ ] **1.66.0 im echten Home Assistant zu Ende prüfen:** KI-Link in den Optionen und für alle gespeicherte
  Router-Positionen.
- [ ] **1.67.0 im echten Home Assistant zu Ende prüfen:** Passphrase ändern, Export mit zweitem Admin, Vergleich von
  802.11r/k/v, SSH-Fallback mit bestätigtem Host-Key.
- [ ] **Panel und Karten auf Englisch am echten System ansehen:** Sprache im Profil kurz auf English stellen.
  (Ansichten „Einfach“ und „Experte“)
- [ ] **Roaming im Haupt-WLAN, Rest aus der Prüfung vom 2026-12-28** (docs/wifi-roaming.md): Offen, jeweils nur mit Ja
  des Nutzers: das erste WPA abschalten (`psk-mixed` wird `psk2`, trennt alle Geräte kurz). An ap5 passt Kanal 52 des dritten
  Funkmoduls nicht zu dessen Kanalliste. `wpa_disable_eapol_key_retries` bleibt mit Absicht an: Der Nutzen ist nur
  vermutet, und alte Geräte verlören den KRACK-Schutz. (Roaming-Prüfung)
- [ ] **Schnellen Wechsel am echten Gerät belegen:** Das Log der Router reicht nur wenige Minuten zurück und zeigte keinen
  Wechsel mit 802.11r. Mit einem Handy von einem Router zum nächsten gehen und das Log dabei mitlesen. (Roaming-Prüfung)
- [ ] **Geräte am besten Router: nach dem Einspielen ansehen.** Erscheinen die am 2026-12-28 gemessenen Fälle (ein
  Smart Display zwischen ap3 und Gateway, ein Handy an ap5)? (Geräte am besten Router)
- [ ] **Geräte am besten Router, automatischer Teil:** Hängt ein Gerät lange am schlechteren Router, könnte die Integration
  es selbst zum Wechsel auffordern (802.11v), ab Werk aus, mit Grenze je Tag. Vorher an einem Testgerät prüfen;
  Geräte ohne 802.11v müssten getrennt werden und landen dann nicht sicher am besseren Router. (Geräte am besten Router)
- [ ] **Erste Suche nach Nachbar-WLANs an echten Routern:** Antworten die Funkmodule überhaupt
  (viele Treiber lehnen eine Suche auf einem sendenden Funkmodul ab)? Wie lange stockt das WLAN?
  Der Administrator startet sie selbst im Panel. (WLAN-Abstimmung)
- [ ] **Automatische Kanalwahl: nach der ersten Umstellung beobachten.** Alle fünf breiten Funkmodule senden
  seit dem 28.12.2026 mit 80 MHz. Noch nicht angesehen: Benachrichtigungen und Audit-Log der fünf Läufe, und
  ob der Vorfall „Client verbindet sich ständig neu“ zwischen ap3 und Gateway (ein Gerät mit schwachem Signal,
  begann kurz nach der Umstellung von ap3, gab es auch am 25.12.) wieder aufhört. (WLAN-Abstimmung)
- [ ] **Nach den 80 MHz:** Es bleiben 7 Überschneidungen (Stand 28.12.2026), auf 5 GHz Gateway und ap7 auf
  Kanal 36, ap5 und ap2 auf Kanal 100, ap3 und ap5 im Block 52 bis 64. Besser geht
  es nur über Radarkanäle; das entscheidet eine Fachperson. (WLAN-Abstimmung)
- [ ] **Startwerte nach vier Wochen an echten Daten prüfen** und bei Fehlalarmen anpassen:
  - [ ] Nachbar-Belegung: Punkte und Schwellen an echten Suchergebnissen. (WLAN-Abstimmung)
  - [ ] Sendeleistung: 6 dB Unterschied, laut ab 20 dBm. (WLAN-Abstimmung)
  - [ ] Platz eines weiteren Routers: −70 dBm. Router dort aufstellen, danach den schwachen Raum neu messen. (Hilfe beim Aufstellen)
  - [ ] Wechsel beim Ausfall eines Routers: −80 dBm, siehe „Was wäre, wenn: mit einem echten Neustart vergleichen“.
  - [ ] Geräte am besten Router: 20 Anmeldungen in 24 Stunden.
  - [ ] Internet-Nutzung: 1,5-fach, 5 GB und 2 GB.
- [ ] **Installation über den Marketplace** an einem Home Assistant ab 2026.11 einmal durchspielen
  (beschrieben nach der Anleitung von Home Assistant, deutsche Beschriftung von „Add from link“ fehlt).
  (Installation mit KI-Hilfe)
- [ ] **Wochenbericht: Benachrichtigung einmal einschalten.** Der fertige Bericht stand am Montag, 28.12.2026, da. (Ansichten „Einfach“ und „Experte“)
- [ ] **Noch prüfen:** nach dem Einschalten der Mengen je Gerät richtige Namen, nach fünf ganzen Tagen
  „üblich“ statt „wird gelernt“. (Internet-Nutzung)
- [ ] **Übrige Abschnitte von Traffic Analytics im Browser prüfen,** auch am Handy. (Internet-Nutzung)
- [ ] **Noch ansehen:** Hersteller an Router-Ports (am Switch am 2026-12-27 richtig).
  (Hersteller bei Geräten ohne Namen)
- [ ] **Abfrage nur einmal am Tag** an der echten Instanz beobachten (`checked_at` nach einem Tag).
  (Hinweis auf neue OpenWrt-Versionen)
- [ ] **Beta 2027.1: Lauf auf GitHub mit der Korrektur ansehen, dann Issue 361 schließen.** Der erste Lauf vom 2026-12-31 war rot
  (ein Test der Selbstheilung, Ursache war eine überholte Testannahme, lokal mit 2027.1.0b0 behoben).
  (Prüfung vor Home-Assistant-Updates)
- [ ] **Doppelte Läufe auf `main` behalten oder sparen?** Seit dem neuen Release-Ablauf laufen Tests, hassfest und HACS bei
  einem Push auf `main` zweimal (für sich und im Release-Ablauf). Sparen heißt: `push` aus `tests.yaml`, `hassfest.yaml`,
  `hacs.yaml` nehmen und das Abzeichen „TESTS“ in README.md und docs/REFERENZ.md auf `release.yaml` zeigen lassen.
  Entscheidung des Nutzers. (Qualitätsphase Q13)
- [ ] **Doppeltipp am iPhone bei „Neue Geräte“ ansehen.** Der Schutz gegen den zweiten Klick stützt sich auf die Zählung
  des Browsers; Safari am iPhone zählt Tipps anders. Am echten Handy zweimal schnell auf „Anderes Gerät, erlauben“ tippen:
  Die Frage nach dem Namen muss stehen bleiben. (Qualitätsphase Q6)
- [ ] **Praxisabnahme der Qualitätsphase** ([docs/plans/2027-01-01-praxisabnahme.md](docs/plans/2027-01-01-praxisabnahme.md)):
  sieben Fälle P1 bis P7, je mit Voraussetzung, Art des Eingriffs, Abbruch und Rückweg. Noch keiner ist ausgeführt; jeder
  nur mit Ja des Nutzers. Vorschlag des Repo-Checks: mit P4 in einem Test-Home-Assistant anfangen. (Qualitätsphase Q14)
- [ ] **Nach dem Neuladen eines Routers nachsehen, dass nichts übrig bleibt:** im Diagnose-Download
  `configuration_api.probes_running` gleich 0, im Log kein „Task was destroyed but it is pending“. (Qualitätsphase Q2)
- [ ] **Selbstheilung: Abnahme je Router.** Freigeben nur einzeln und mit Ja des Nutzers, zuletzt beide Riegel
  (`WRITE_PATH_RELEASED`, `AUTO_HEAL_RELEASED`) in einem eigenen Pull-Request. Auf ap6 und ap7 ist dnsmasq bewusst aus. ap5 hat
  am 2026-12-22 im Kern bestanden (Archiv, „Offen aus der Self-Healing-Abnahme vom 2026-12-22“). (Self-Healing-Automatik)
  - [ ] ap3 freigeben und abnehmen.
  - [ ] ap2 freigeben und abnehmen.
  - [ ] ap4 freigeben und abnehmen.
  - [ ] Gateway über das Panel abnehmen.
- [ ] **Selbstheilung: bei einer dieser Abnahmen mit ansehen** (Hintergrund je Punkt im Archiv):
  - [ ] Roter Hinweis bei gesperrter Vorabprüfung, nur bei offenem Riegel sichtbar. (1.59.8, #154)
  - [ ] Ist nach „Vorabprüfung starten“ und einer Ablehnung (`preflight_blocked`) „Freigeben und ausführen“ noch zu drücken? Am
    2026-12-07 blieb ein solcher Klick ohne Rückmeldung; die Ursache ist nicht gefunden. Inzwischen lädt der Tab alle 2 s nach
    und zeigt jede Ablehnung. Ist der Knopf noch erreichbar: Ursache suchen und einen Test ergänzen. (Fix „Info-Vorfälle am
    Uplink“, PR #154)
  - [ ] Dialog mit Häkchen je abgeschaltetem Router, Freigabe nur mit allen Häkchen; ein geladener Router, der 30 Minuten nicht
    antwortet, erscheint dort; gleichnamige Router tragen ihre Kurzkennung. (abgeschaltete oder stumme Router-Einträge)
  - [ ] Zeile „WLAN-Clients am Gateway a → b“ mit wechselnder Zahl (Rest von A16, bisher beide Male 11). (1.59.4)
  - [ ] Beim SSH-Fallback (Abfrage alle 300 s) deckt `VERIFY_CLEAR_HOLD_S` (300 s) nur eine Abfrage ab: beobachten. (1.59.3)
  - [ ] Audit-Eintrag bei einem Knopfdruck (Schritt A15 wurde gestrichen).
  - [ ] Ein wartender Eintrag außerhalb der Planung nennt unter „Was würde blockieren“ nur `blocked_by`; die Flottenwartung
    erscheint mit deutschem Titel in der „Zeitreise“. (1.59.14)
- [ ] **ap6 (Mesh):** erneutes Anstecken des Kabels prüfen (läuft seit 25 Tagen ohne Neustart, in sieben Tagen
  kein Abbruch, gelesen am 2026-12-27). (frühere Arbeitssitzungen)
- [ ] **usteer trennt fest stehende Geräte in WLANs ohne 802.11k/v** (Router-Thema, nicht in
  der Integration): Seit dem 22.12. läuft an ap2 ein Test, usteer steuert dort nur noch das
  Haupt-WLAN. Gelesen am 2026-12-27: ap2 hat in
  sieben Tagen 1,0 Abbrüche je 100 Client-Stunden, die anderen Access Points am Kabel 1,5 bis 8,0. Das spricht
  für Übernehmen; ein Vergleich mit ap2 vor dem Test fehlt. Befund und
  Vorschläge: `docs/plans/2026-12-21-schwache-wlan-signale.md`. (Feldprüfung 2026-12-21)
- [ ] Auf Hardware prüfen: `rf.*` je Router, sobald die Funkanalyse irgendwo an ist (Router-IDs nach einem
      HA-Neustart am 2026-12-27 richtig: 7 von 7 bestätigt, keine Verwechslung). (Enterprise Core)
- [ ] **Messung der echten Last** an Geräten: Laufzeit und Größe von `sysupgrade -b`, Last auf
      dem Router während des Archivs. Der Speicher ist klein: 33 Versionen von 7 Routern, 1,1 MB. (Configuration Manager)
- [ ] **Auf Hardware prüfen** (nur lesend, mit Freigabe): Backup über `cgi-backup` und über
      SSH, Router ohne `rpc-sys`, Router ohne `cgi-io`. (Das Panel ist in Ordnung, der Tab fehlt normalen Benutzern wie gewollt.) (Configuration Manager)
- [ ] **An echten Routern prüfen** (nur lesend, mit Freigabe; Bauplan §12 Risiken 1, 2, 11):
      WAN- und Bridge-Zähler bei Hardware-Offload, DSA-Port-Zähler bei hardware-geschaltetem
      Verkehr, Richtung und Bitbreite der hostapd-Stationszähler, tatsächliche Schreiblast
      der beiden Profile. (Traffic Analytics)
- [ ] **Panel mit echten Messwerten bei 360 px Breite ansehen.** Als normaler Benutzer im Test-Home-Assistant bei
  1200 und 390 px in Ordnung (2026-12-28), dort fast ohne Messwerte.
  (Traffic Analytics)
- [ ] **conntrack-Ersatzweg am Gerät prüfen** (nur lesend, mit Freigabe): wie viel rpcd von
      `/proc/net/nf_conntrack` liefert; seit 1.49.1 begrenzt, ein abgeschnittener Wert gilt
      als unbekannt. Seit 1.49.3 gilt eine Antwort ab 3496 Byte als abgeschnitten (4096 minus
      angenommene längste Zeile von 600 Byte): die längste echte Zeile (mit Labels, Zone,
      secctx) messen und `CONNTRACK_LINE_MAX_BYTES` bestätigen. (Traffic Analytics)
- [ ] **Speichergrenze nach einer Woche mit 1.52.3 nachsehen** (braucht eine eingeschaltete
      Funkanalyse; am 2026-12-21 war sie an allen Routern aus): Diagnose `wifi_rf` →
      `store.last_save_bytes` und `store.drops.trimmed` der echten Instanz (13 Radios, erwartet
      etwa 3,1 MB, `trimmed` 0). Wächst `trimmed`, sind die Werte länger als in der Simulation. (WiFi RF)
- [ ] **Retry-Zählung an echter Hardware bestätigen** (nur lesend, mit Freigabe): seit 1.49.3
      gilt eine 0 als echte 0, sobald ein Client desselben Radios im Fenster Retries > 0
      hatte; `rf.retry_high` braucht mindestens 50 % der Clients gemessen (Startwerte). An
      mt76 mit und ohne WED prüfen, ob ein Radio mit WED nie Retries > 0 meldet. (WiFi RF)
- [ ] **Schwellen an echten Daten abstimmen:** Gewichte und Punktetabellen des Werts,
      Baseline-Schwellen und Lernzeit sind begründete Annahmen. (Network Diagnostics / Netzwerkdiagnose)
- [ ] **Live-Prüfung gegen echte Router, Ziele und eine echte Home-Assistant-Instanz** (nur mit
      Freigabe); bisher laufen die Tests ohne Geräte und ohne Netz.
  (Network Diagnostics / Netzwerkdiagnose)
- [ ] **Sichtprüfung, Rest:** Detail-Charts mit Streifen 7/30 Tage, AP-Wechsel-Streifen mit Legende, Balken
      Abbrüche/Reconnects, Formular für Gewichte/Grenzen. Als normaler Benutzer in Ordnung (2026-12-28), Tabelle und AP-Vergleich sind am
      2026-12-27 am Rechner und in Handy-Breite in Ordnung. (Client-Stabilität)
- [ ] Auf Hardware prüfen: AP-Ausfall als Messlücke. Der Speicher hat nach Wochen 1,6 von 3 MB, nichts wurde
      gekürzt; schlechte Werte haben nur Geräte mit vielen Abbrüchen oder schwachem Signal. (Client-Stabilität)
- [ ] **Tests, Rest:** Warnsymbole auf einem echten Handy, AP-Ausfall mit Clients. Einstellungen als normaler Benutzer
      und Flotten-Entitäten beim Neuladen sind im Test-Home-Assistant in Ordnung (2026-12-28). Der Diagnose-Tab ist am 2026-12-27 in Ordnung, der
      Speicher hat 1,5 MB. (Network Intelligence)
- [ ] **„WLAN neu laden“ am echten Router drücken** (nur mit Ja des Nutzers, trennt kurz alle Geräte): Wird eine geänderte
  Einstellung angewendet, und stimmt danach der angezeigte Kanal? Rest aus der Hardware-Prüfung vom 2026-12-27.
  (Fehlerkorrektur nach 1.37)
- [ ] **Speicher von rpcd am Gateway einmal 24 Stunden messen,** nur lesend, mit der heutigen Rechte-Datei: `VmRSS`
  aus `/proc/<pid>/status` auf dem Router. Ersetzt die nie gemachte 24-Stunden-Messung zu 1.19/1.20. Mit den Rechte-Dateien
  v6 und v7 gab es über 3,2 und 1 Stunde kein Leck, am Gateway rund 2,4 bis 2,5 MB
  (docs/plans/2026-10-28-ssh-polling-und-audit.md, B3 und AK6). (Betrieb / Validierung)
- [ ] **Geräteakte noch prüfen:** ein WLAN- und ein Kabelgerät benennen, Name in Karte, Topologie
  und Wochenbericht ansehen. Besitzer und Notiz bleiben normalen Benutzern verborgen (geprüft 2026-12-28).
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **5. Gerät aufwecken:** An einem echten Gerät prüfen (Computer am Kabel, Wake-on-LAN eingeschaltet), auch in einem anderen
  VLAN: Dort muss das Panel sagen, dass es wahrscheinlich nicht ankommt.
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **Host-Schlüssel vergleichen:** den Befehl `dropbearkey` aus der Anleitung einmal an einem Router ausführen und mit dem
  Panel vergleichen. (docs/setup-guide.md, Repo-Check 2027-01-02)
- [ ] **Anmeldung ändern und Einstellungen übernehmen:** An der echten Anlage prüfen: Passwort eines Routers ändern und über „Neu
  konfigurieren“ nachtragen; beim nächsten neuen Router die Einstellungen eines vorhandenen übernehmen.
  (docs/setup-guide.md)
- [ ] **6. Kabelgeräte als Anwesenheit:** An der echten Anlage prüfen: ein Gerät wählen, Kabel ziehen, nach Ablauf der Zeit „abwesend“.
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **Protokoll an der echten Anlage** ([docs/log.md](docs/log.md)): „Router-Meldungen aufheben“ einschalten, nach einem Tag und nach
  einer Woche ansehen: Wie viele Einträge und MB, füllt der UDP-Weg die Lücken am Gateway, welche häufigen Zeilen sind belanglos,
  steht irgendwo ein Name oder eine Adresse, die dort nicht hingehört? Danach „KI darf mitlesen“ über den Zugang prüfen.
  Dabei auch einmal ausschalten und wieder einschalten und in den Einstellungen des Protokolls nachsehen, ob ein Hinweis
  stehen bleibt. (Protokoll)

## Machbar ohne echte Hardware

- [ ] **Neuen Release-Ablauf in GitHub belegen, Rest** (Qualitätsphase Q13). Belegt sind der Negativfall (drei Läufe vom 01.01.2027
  mit je einer roten Pflichtprüfung, kein Release) und der grüne Weg: Lauf 53195595092, 20 von 20 Jobs grün, danach v1.87.0. Es
  fehlen der Fall „Keine neue Version“ (Lauf 53227624558 vom 02.01.2027 hielt vorher an) und je ein Lauf, in dem `vm` und
  `beta` übersprungen werden. (docs/release-ablauf.md)
- [ ] **Firmware-Lauf mit der harten 30-Sekunden-Grenze in GitHub beobachten** (Repo-Check 2027-01-02). Lokal nur gegen
  nachgestellte Server geprüft. Fertig, wenn die nächsten drei Läufe von `openwrt_vm_firmware_test.py` nicht an
  `no complete answer in time` scheitern. Scheitern sie daran: Abgebrochene Downloads beim nächsten Versuch fortsetzen, statt
  von vorn zu beginnen; dafür liegt ein geprüfter Vorschlag bereit, er ist nicht übernommen. (docs/release-ablauf.md)
- [ ] **Protokoll: in der Liste sagen, wenn ein gepackter Tag beschädigt ist** ([docs/log.md](docs/log.md), „Beschädigte Datei“).
  Heute zeigt die Liste nur, was vor der beschädigten Stelle steht, ohne Hinweis. Erst beim Löschen eines Geräts wird es gesagt.
  Fertig, wenn Liste und Summen den betroffenen Tag nennen. (Repo-Check 2027-01-02)
- [ ] **Startassistent, Schritt „Anmelden“:** wie die Karte „Entdeckt“ auch sagen, dass das Zertifikat bei HTTPS nicht geprüft
  wird. (docs/setup-guide.md, Repo-Check 2027-01-02)
- [ ] **Einrichtung: abgelehntes Zertifikat beim Namen nennen.** Heute steht nur „Verbindung zum Router nicht möglich“.
  (docs/discovery.md, Repo-Check 2027-01-02)
- [ ] **„Einfach“, Router-Sicherungen:** „Die fehlenden noch einmal sichern“ beachtet die Wartezeit nach einer zu frühen
  Sicherung (429) noch nicht. Baustein: `enterprise/config/backupLock.ts`. (Repo-Check 2027-01-02)
- [ ] **Browser-Tests:** `until()` in `tests/browser/kit.mjs` soll auch auf Prüfungen warten, die ein Promise liefern (Ablauf
  C20). (Repo-Check 2027-01-02)
- [ ] **Home Assistant 2027.1.0 prüfen, sobald es erschienen ist** (Qualitätsphase Q13). Am 01.01.2027 gab es auf PyPI
  weiter nur 2027.1.0b0; die Beta besteht. Fertig, wenn `ha-compat.yaml` oder der Lauf `test (3.14)` mit 2027.1.0 grün ist.
- [ ] **WLAN-Passwort: nach dem Rückweg auch sagen, ob das WLAN wieder sendet.** „Zurückgesetzt“ heißt heute: Das alte
  Passwort gilt wieder. Der Router stößt ein stummes WLAN danach selbst an (bis zu drei Versuche), meldet aber nicht, ob
  es gelungen ist. Fertig, wenn das Ergebnis je Router beides getrennt nennt. (WLAN-Passwort)
- [ ] **WLAN-Passwort: WLAN über mehrere Funkmodule (Wi-Fi 7 MLO) beobachten.** Wird heute vor der Änderung abgelehnt.
  (WLAN-Passwort)
- [ ] **„Experte“, Verkabelung und Topologie:** Ein Router ohne belegte Verbindung ist weiter am Hauptrouter gezeichnet, ohne
  Hinweis, dass das nur ein Platz im Bild ist (Marke `uplinkGuess` in `types.ts`). (Korrekturrunde 1.87.0)
- [ ] **Sorgenkinder, „Geräte am besten Router“ und „Was wäre, wenn“** lesen nur und haben keinen Schutz gegen vertauschte
  Antworten. Praktisch kaum möglich: Der Takt ist 60 bis 300 Sekunden. (Korrekturrunde 1.87.0)
- [ ] **Abtippen in zwei weiteren Größen:** `abtippen.mjs` auf Englisch bei 1280 Pixeln und auf Deutsch bei 360 Pixeln, Listen
  `open` und `findings` ansehen. Am Stand der Korrekturrunde liefen nur Deutsch 1280 und Englisch 360. (Korrekturrunde 1.87.0)
- [ ] **WLAN-Test auf echtem OpenWrt: das erste simulierte Funkmodul startete einmal nicht** (01.01.2027, lokal, ein Lauf). Belegt ist
  eine Schwäche des Tests: Er lud die Funkmodule mitten im Start des Routers, bevor dieser fertig war. Jetzt wartet er das Ende
  des Starts ab. Der Fehler selbst ließ sich nicht nachstellen; der Test schreibt mit, was das Funkmodul meldet. Fertig, wenn die
  nächsten fünf Läufe in GitHub ohne diesen Fehler sind. (Korrekturrunde 1.87.0)
- [ ] **Bedienung für Laien und Fachleute, Rest von Schritt 6:** Die übrigen Karten an den gemeinsamen Zustand für Aktionen
  anschließen (`brand/useActionState.ts`, bisher nur „Aufwecken“, Notfallblatt und Aufzeichnung im Protokoll), am besten,
  wenn eine Karte ohnehin angefasst wird. Stand: [docs/panel-look.md](docs/panel-look.md), „Zustand einer Aktion“.
  (Bedienung für Laien und Fachleute)

## In einem eigenen Thread oder Pull-Request

Dort in Arbeit oder eingeplant.

- [ ] **Router und WLAN einrichten, Geräte fest zuordnen:** Plan mit Stufen 0 bis 7 in
  [docs/plans/2027-01-02-router-und-wlan-einrichten.md](docs/plans/2027-01-02-router-und-wlan-einrichten.md). Noch nichts gebaut.
  Gewählt: nach 1.87.2 zuerst Sperre und Bindung (Stufen 0 und 1).
- [ ] **WireGuard auf einem Router neu einrichten** (vorgemerkt 2027-01-02, Stufe 7 desselben Plans): Tunnel, Schlüssel, Firewall und Port. Status,
  Schalten und neue Geräte per QR-Code gibt es schon. Braucht einen eigenen Plan.
- [ ] **Netz verwalten, nicht nur ansehen:** zehn weitere Funktionen und die Reihenfolge über alle Stufen in
  [docs/plans/2027-01-02-gesamtplan-verwalten.md](docs/plans/2027-01-02-gesamtplan-verwalten.md). Vom Nutzer gewünscht, noch nichts gebaut: Sicherung
  zurückspielen, Routen ansehen, Zugriffe von außen filtern, Switch-Ports schalten, Netze anlegen, Vorrang, Ersatz-Internet,
  WLAN-Passwort je Gerät, Rollen, Standorte.
- [ ] **Gemeinsame Sperre für Abläufe, die Router verändern** (Stufe 0 des Plans, auch allein sinnvoll): DHCP prüft vor dem Start nur
  Router-Updates, die Firewall nur Router-Updates und WLAN-Passwort; „Router ersetzen“ fehlt bei beiden.
- [ ] **Folgearbeiten aus dem Repo-Check vom 2027-01-02,** je ein eigener Pull-Request, noch nicht begonnen:
  - [ ] **Meldewege:** `SECURITY.md` mit einem erreichbaren privaten Weg für sensible Funde (den Weg legt der Nutzer fest) und ein
    Fehlerformular: Versionen von Integration, Home Assistant und OpenWrt, Installationsweg, Modell, Sprache, Schritte; ohne
    Kennwörter, Protokolle, Adressen und WLAN-Namen.
  - [ ] **Gebautes Panel in GitHub prüfen:** in einem getrennten Ordner bauen und alle sieben Dateien aus `dist/` vergleichen, dazu
    ein kleiner Test gegen die gebauten deutschen und englischen Dateien.
  - [ ] **CI-Struktur:** fremde Actions, vor allem HACS und hassfest, auf geprüfte Commits festlegen, Aktualisierungen über
    Dependabot; Abzeichen für den Release-Lauf. Die doppelten Läufe auf `main` stehen oben als Frage an den Nutzer.
  - [ ] **Installationspaket verkleinern:** Rund 31 % der unkomprimierten Dateien sind der Entwicklungsbaum des Panels. Erst
    Downloadgröße messen, dann ein schlankes Paket in einem Test-Home-Assistant bei Neuinstallation und Update prüfen.
  - [ ] **api.py schrittweise teilen:** beim nächsten Fehler dort zuerst eine kleine Auswertung ohne Netzzugriff herauslösen und
    ihr Verhalten vorher in Tests festhalten. Kein großer Umbau.
- [ ] **Protokoll: Widerruf, der auch eine Platte übersteht, die nie mehr schreibt** ([docs/log.md](docs/log.md), Abschnitt
  „Grenzen beim Speichern“). Ein Nein gilt sofort und so lange Home Assistant läuft. Schreibt die Platte aber bis zum Ende
  nie, steht in der alten Datei noch das alte Ja, und nach dem Neustart ist die Funktion wieder an. Das Panel sagt es
  vorher. Möglicher Weg: die Zustimmung als eigene Datei, die ein Widerruf löscht (Löschen geht meist auch auf einer vollen
  Platte). Das ist ein neues Speicherformat mit Umzug alter Stände. Erst entscheiden, ob es das wert ist. (Qualitätsphase Q9)
- [ ] **3. Internet-Pause je Gerät** (groß, vor allem Laien, etwa Familien). Ein Schalter je
  ausgewähltem Gerät am Gateway, Zeitpläne über HA-Automationen. Schreibt am Router, deshalb erst Plan
  und Prüfung mit simuliertem Router. Vorher klären: Rechte so eng wie möglich, laufende Verbindungen
  trennen, Flow-Offloading, wechselnde private MAC, IPv6, Rückweg, keine Sperre für HA, Router und
  Access Points. Vom Nutzer freigegeben,
  vorerst nur mit simulierten Routern. Plan und Stand: `docs/plans/2026-12-27-internet-pause.md`.
  - [x] Hilfsprogramm für den Router, geprüft auf OpenWrt 25.12.7 in einer virtuellen Maschine.
  - [x] Modell, Speicher, Router-Aufrufe; gesperrt mit `PAUSE_RELEASED = False`.
  - [x] Einrichtung und Entfernen, Rechte, Audit, Schutz für Home Assistant selbst.
  - [x] Karte im Panel mit Zustimmung und Geräteauswahl, Schalter, Anleitung (`docs/internet-pause.md`),
    Blueprint „Nachtruhe“. Geprüft mit Tests und im Browser mit Beispieldaten.
  - [ ] Beim Öffnen des Riegels: README, CHANGELOG und Import-Link für „Nachtruhe“ ergänzen.
  - [ ] Abnahme an einem echten Gateway, nur mit Freigabe des Nutzers, danach Riegel.
  (Ideen aus dem Vergleich mit ähnlicher Software)
