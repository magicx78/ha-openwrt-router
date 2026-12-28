# TODO — ha-openwrt-router

Stand: 2026-12-28 · Version: v1.76.0

Hier steht nur, was noch offen ist. Was fertig ist, steht im [Änderungsprotokoll](CHANGELOG.md), Hintergrund und
abgehakte Punkte im [Archiv](docs/TODO-ARCHIV.md), Wünsche ohne Termin und bekannte Grenzen in [Ideen](docs/IDEEN.md).

## Auf einen Blick

| Gruppe | Was fehlt |
| :--- | :--- |
| [Braucht den Nutzer](#braucht-den-nutzer) | Entscheidungen, eigene Geräte und Konten, oder ein Eingriff, der eine Freigabe braucht |
| [Braucht die echte Anlage](#braucht-die-echte-anlage) | Ansehen und Messen an echten Routern oder über mehrere Tage |
| [Machbar ohne echte Hardware](#machbar-ohne-echte-hardware) | Kann sofort gebaut werden |
| [In einem eigenen Thread oder Pull-Request](#in-einem-eigenen-thread-oder-pull-request) | Dort in Arbeit oder eingeplant |

**Fertig gebaut, aber noch gesperrt.** Jeder Riegel öffnet erst nach einer Prüfung am echten Router und mit einem Ja des
Nutzers, in einem eigenen Pull-Request:

| Funktion | Was bis zur Freigabe fehlt |
| :--- | :--- |
| Router-Updates per Klick | WLAN an zwei Access Points nach dem Update prüfen, dann Riegel öffnen |
| Adressen fest vergeben (DHCP) | Probe mit einem unwichtigen Gerät am Hauptrouter |
| Internet-Pause je Gerät | Abnahme am Hauptrouter |
| Router ersetzen | erster echter Lauf, am besten mit einem übrigen Router |
| Selbstheilung | erste automatische Reparatur am Test-Router belegen, dann die übrigen einzeln |

> Abgehakt wird nur, was im Code oder durch eine dokumentierte Prüfung belegt ist. „Teil A“ meint
> `docs/plans/2026-12-21-pruefergebnis-teil-a.md` (Prüfung an der echten Instanz mit 1.59.10, 2026-12-21).
> In Klammern steht das Thema; unter diesem Namen steht der Hintergrund im Archiv.

## Braucht den Nutzer

Entscheidungen, eigene Geräte und Konten, oder ein Eingriff, der eine Freigabe braucht.

- [ ] **Rundgang mit dem iPad noch einmal machen** (Karte „Router richtig aufstellen“), nach den Router-Updates: Beim
  ersten Versuch am 2026-12-28 scheiterte die Geräteauswahl, beim zweiten (1.73.0) war danach kein Raum gespeichert.
  Vermutet: Die Karte sagte nicht deutlich, dass nur gemessene Räume zählen; das ist geändert. Passt „schwach“ zu dem,
  was man im Raum merkt, und hilft der Hinweis? (Hilfe beim Aufstellen)
- [ ] **Netz-Ampel an echten Lampen:** Nach dem Update einrichten (Lampen sind mit dem Nutzer abgesprochen). Danach
  „Aktionen ausführen“ und einmal den nächsten echten Ausfall ansehen. (Netz-Ampel)
- [ ] **Notfallblatt vom iPad und Handy drucken** (docs/emergency-sheet.md): im Browser mit „Drucken“, in der
  Home-Assistant-App über „Als Datei speichern“. Vorher Orte und Telefonnummern eintragen. (Notfallblatt)
- [ ] **Jemand ohne Technikwissen probiert Einrichtung und „Einfach“ aus** und sagt, wo er hängen bleibt.
  (Ansichten „Einfach“ und „Experte“)
- [ ] **Firewall, erste Änderung am echten Router** (docs/firewall.md): nur mit Ja des Nutzers, zu Hause, mit einer
  unwichtigen Verbindung. Danach prüfen: Countdown, „Behalten“, „Rückgängig“ und dass die Auswertung zu LuCI passt.
  Bisher nur in OpenWrt in der VM und mit simulierten Routern geprüft. (Firewall)
- [ ] **Einzelnen VPN-Zugang und einzelnen DuckDNS-Eintrag am echten Router schalten** (docs/remote-access.md): nur mit Ja
  des Nutzers; der Zugang zum zweiten Standort trennt diesen. (Fernzugriff)
- [ ] **Erste Portfreigabe am echten Gateway mit dem Assistenten anlegen und wieder löschen** (docs/port-openings.md): nur mit
  Ja des Nutzers; dabei die Menüpunkte der FRITZ!Box gegen den Text im letzten Schritt halten. (Fernzugriff)
- [ ] **Erstes Handy per QR-Code ins echte VPN holen** (docs/vpn-devices.md): nur mit Ja des Nutzers; danach das
  Test-Gerät wieder entfernen. (Fernzugriff)
- [ ] **„Neue Geräte“ am eigenen Handy einschalten** (docs/new-devices.md): kommt die Testnachricht an, öffnet Antippen die
  richtige Karte in der App (iPhone und Android), und geht „Erlauben“ direkt? (Neue Geräte)
- [ ] **Erste Änderung an einem echten Router zurücknehmen** (docs/changes.md): nur mit Ja des Nutzers, am besten das
  Gäste-WLAN aus und mit „Rückgängig“ wieder an. (Änderungen zurücknehmen)
- [ ] **Router ersetzen, erster echter Lauf** (docs/replace-router.md): nur mit Ja des Nutzers, am besten mit einem übrigen
  Router oder einem unwichtigen AP. Danach `replace_engine.REPLACE_RELEASED` öffnen. (Router ersetzen)
- [ ] **Karten in der App ansehen.** (Dashboard-Karten)
- [ ] **In der Companion-App ansehen.** Als normaler Benutzer im Test-Home-Assistant in Ordnung (2026-12-28).
  (Ansichten „Einfach“ und „Experte“)
- [ ] **Fachbegriffe in der Companion-App antippen.** Im Browser geprüft (1.61.0, 2026-12-27): Erklärung
  öffnet und schließt, alle Begriffe stehen in den Panel-Einstellungen. (Ansichten „Einfach“ und „Experte“)
- [ ] **Gäste-WLAN nach dem Update prüfen** (die Karte erkennt das Gäste-WLAN, Stand 1.61.0): freigeben, QR-Code mit iPhone und Android scannen, als
  normaler Benutzer ansehen; das Haupt-WLAN muss abgelehnt werden. (Ansichten „Einfach“ und „Experte“)
- [ ] **An einem echten, neuen Router durchspielen,** auch ohne „Rechte einrichten“.
  (Startassistent für neue Router)
- [ ] **Panel am echten Handy und in der Companion-App prüfen:** Router-Karte ziehen, Kabel
  antippen, Client-Listen (Teil A, A13b). Am 2026-12-27 alle Tabs von „Experte“ und die ganze Ansicht
  „Einfach“ an der echten Instanz in Handy-Breite (390 px, im Browser) angesehen; die zu engen Zeilen in
  Clients und Verkabelung sind behoben (mit 1.65.0 an der echten Anlage angesehen). Offen bleibt die App selbst. Das Rollen der unteren Leiste ist
  seit 1.59.11 am Handy bestätigt. (frühere Arbeitssitzungen)
- [ ] **Switch:** prüfen, ob die Einstellungen einen Stromausfall überstehen. (frühere Arbeitssitzungen)
- [ ] **WLAN-Bericht vom 2026-12-08 sichern:** Er und das Diagnose-Werkzeug liegen nur lokal. Darin
  offen: ap2 und ap6 nicht geprüft, Umgang mit `roam_trigger_snr = -78`, Auswertung der
  Messwoche 8. bis 12.12. (frühere Arbeitssitzungen)
- [ ] **Ortsfestes Gerät mit −88 dBm am Gateway:** Kein Router empfängt es gut; Standort oder
  näherer AP nötig (`docs/plans/2026-12-21-schwache-wlan-signale.md`). (frühere Arbeitssitzungen)
- [ ] **Alte Zweige und Testordner aufräumen** (Liste:
  `docs/plans/2026-12-21-loeschliste-worktrees-branches.md`; am 2026-12-27 sind 20 vollständig
  gemergte Zweige auf GitHub gelöscht, 49 bleiben; offen sind Testordner und Sicherungen der Abnahmen auf dem HA-Host). (frühere Arbeitssitzungen)
- [ ] Positivprobe mit einem echten neuen Router. (Automatische Erkennung)
- [ ] **Verschlüsselung an der echten Instanz einschalten** (macht der Nutzer selbst, er wählt die
      Passphrase): danach ältere Archive umwandeln und einmal mit dem Notfall-Code entsperren.
  (Configuration Manager)
- [ ] **7. Übersicht offener Türen:** Einträge mit LuCI vergleichen (braucht eine Anmeldung am Router).
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **WLAN-Passwort: erster echter Lauf mit dem Gäste-WLAN.** Freigeschaltet mit Ja des Nutzers (28.12.2026); das neue
  Passwort gibt er selbst ein. Danach ansehen: Dauer, Mesh auf 2,4 GHz, Liste der fehlenden Geräte. (WLAN-Passwort)
- [ ] **Router-Updates per Klick, nächste Stufe:** Sechs echte Router sind gelungen (`FIRMWARE_TRIAL`), auch der Hauptrouter
  und ein Gerät mit 64 MB über Funk. Offen: das 5-GHz-WLAN an zwei Access Points mit einem Handy prüfen, dann
  `FIRMWARE_RELEASED = True` in einem eigenen Pull-Request. (Router-Updates per Klick)
- [ ] **Urlaubsmodus zum ersten Mal an echten Routern:** erst nach einem Ja des Nutzers. Zuerst nur das Gäste-WLAN, ein
  paar Minuten, mit Probe-Nachricht aufs Handy; danach prüfen, dass es auf allen Routern wieder sendet. (Urlaubsmodus)

## Braucht die echte Anlage

Ansehen und Messen an echten Routern oder über mehrere Tage. Ohne Freigabe nur lesend.

- [ ] **Urlaubsmodus nach dem Einspielen ansehen,** ohne zu starten: Sind die WLANs mit Kameras und Meldern gesperrt, stimmen
  die gesperrten Portfreigaben und der Satz zum Zugang von unterwegs? (Urlaubsmodus)
- [ ] **DHCP: Probe am Hauptrouter** (docs/dhcp.md, „Vor der Freigabe“; Ja des Nutzers vom 28.12.2026): die jetzige Adresse eines
  unwichtigen Geräts festlegen und zurücknehmen. `DHCP_TRIAL` öffnet dafür nur diesen Router und nur feste Adressen. Danach über
  `DHCP_CHANGES_RELEASED` entscheiden. (DHCP)
- [ ] **DHCP: Anzeige mit LuCI vergleichen,** nur ansehend: Netze, Adressen, Warnungen über alle Router. (DHCP)
- [ ] **Fehlalarme nach dem nächsten Update nachsehen:** Bleiben die Hinweise zu DNS, blockierten Verbindungen und „Gerät mit
  mehreren Auffälligkeiten“ einen Tag lang weg, und fragt der Router sich selbst nur noch alle 10 Minuten nach Namen?
  Mit 1.73.0 zeigt die Bewertung 65 statt 45 (2026-12-28); steigt sie auf über 90, wenn die alten Hinweise weg sind?
  (Security Center)
- [ ] **DNS-Hinweise zu eigenen Access Points beobachten:** Am 2026-12-28 fragten zwei Access Points kurz nach vielen nicht
  vorhandenen Namen, Ursache offen. Kommt das wieder, die Namen im Log des Gateways ansehen. (Security Center)
- [ ] **„Mein Handy suchen“ an jedem Router:** Findet es ein Handy nach WLAN aus und an? Die Auswahl selbst ist mit 1.73.0
  angesehen. (docs/router-placement.md)
- [ ] **Sorgenkinder nach einer Woche ansehen:** Stimmen die Geräte, die Gründe und die Startwerte (10 Abbrüche an 3 Tagen)?
  Bleiben Handys, die kurz aus dem Haus gehen, und Batteriegeräte draußen? (docs/trouble-devices.md)
- [ ] **„Neue Geräte“ eine Woche laufen lassen:** Wie viele Nachrichten kommen, melden sich bekannte Handys mit neuer Adresse
  wieder, fehlt ein neues Gerät? „Sperren“ erst, wenn der Nutzer die Internet-Pause möchte. (Neue Geräte)
- [ ] **Was wäre, wenn: nach dem Einspielen ansehen.** Stimmen die Router hinter ap2 und ap4 und die Kabelgeräte, wird der
  Platz von Home Assistant erkannt, und passt die Reihenfolge? (Was wäre, wenn)
- [ ] **Was wäre, wenn: mit einem echten Neustart vergleichen,** zum Beispiel beim nächsten Router-Update: Wechseln die Geräte,
  bei denen „wechselt vermutlich“ steht? Danach den Startwert −80 dBm anpassen. (Was wäre, wenn)
- [ ] **Namen in Client-Stabilität, Router-Wahl und Security Center:** Sie kennen Geräteakte und DHCP-Namen, aber noch nicht die
  Namen aus `device_names.py` (Cast-Geräte, Home Assistant selbst). Dasselbe gilt für die Port-Belegung am Switch: Home
  Assistant steht dort mit dem Hersteller. (docs/device-records.md)
- [ ] **Geräte ordnen in den Karten ansehen:** „Offline“ mit echten Namen, und nach einem zweiten Neustart von Home
  Assistant steht bei „zuletzt gesehen“ weiter die alte Zeit. (Dashboard-Karten)
- [ ] **Grenze −70 dBm für den Platz eines weiteren Routers** an einem echten Beispiel prüfen: Router dort aufstellen,
  danach den schwachen Raum neu messen. (Hilfe beim Aufstellen)
- [ ] **„Mein Internet geht nicht“ an der echten Anlage drücken** (nur lesend): zu Hause geprüft (2026-12-28, Gerät erkannt, Satz richtig). Offen:
  von unterwegs „nicht im Heimnetz“; bei der nächsten echten Störung ansehen. (docs/internet-help.md)
- [ ] **WLAN stumm neben einem Mesh, Abhilfe am echten Router ansehen:** Am 2026-12-28 blieb an einem Router mit Mesh das
  Gäste-WLAN nach Aus und An stumm. Seitdem überwacht der Router beim Schalten seine Funkmodule selbst
  (`wifi_pass_shell.wake_command`). Nach dem Einspielen einmal schalten und das Trägersignal ansehen, nur mit Freigabe.
  „WLAN neu laden“ ist nicht betroffen, solange sich keine Einstellung ändert; am Router nicht geprüft.
  (WLAN-Passwort, WLAN-Nachtruhe)
- [ ] **Passwort für einen neuen Router im Dialog vergeben:** an einem echten, frisch installierten OpenWrt
  durchspielen (Meldung „Dieser Router hat noch kein Passwort“, vergeben, Anmeldung an der Weboberfläche
  danach). Bisher nur mit simuliertem Router im Test-Home-Assistant geprüft (2026-12-28). Schreibt auf den
  Router, also nur mit Freigabe. (Startassistent für neue Router)
- [ ] **Die Frage „Einfach oder Experte?“ am echten Panel ansehen.** Das aufgeräumte „Einfach“ ist am Rechner und in
  Handy-Breite angesehen (2026-12-28). (Ansichten „Einfach“ und „Experte“)
- [ ] **Funkanalyse an ap3 nach 24 Stunden auswerten:** läuft seit dem 2026-12-27 (Messplan in
  `docs/plans/2026-12-21-wlan-funkanalyse-last.md`, Abschnitt 6). Ausgangswert der 7 Tage davor: 5-Minuten-Last
  im Mittel 1,8 %, höchstens 8,4 %.
- [ ] **1.66.0 im echten Home Assistant zu Ende prüfen:** KI-Link in den Optionen und für alle gespeicherte
  Router-Positionen.
- [ ] **1.67.0 im echten Home Assistant zu Ende prüfen:** Passphrase ändern, Export mit zweitem Admin, Vergleich von
  802.11r/k/v, SSH-Fallback mit bestätigtem Host-Key.
- [ ] **Panel und Karten auf Englisch am echten System ansehen:** Sprache im Profil kurz auf English stellen.
  (Ansichten „Einfach“ und „Experte“)
- [ ] **Geräte am besten Router: nach dem Einspielen ansehen.** Erscheinen die am 2026-12-28 gemessenen Fälle (ein
  Smart Display zwischen ap3 und Gateway, ein Handy an ap5)? Passt der Startwert von 20 Anmeldungen in
  24 Stunden? (Geräte am besten Router)
- [ ] **Router-Wechsel nach den Anpassungen beobachten:** Bleibt der usteer-Fehler auf ap4 nach dem nächsten Neustart
  des WLANs weg? Das Handy an ap5 meldete sich in 13 Minuten noch 28-mal an (vorher 46-mal), überall mit schwachem
  Empfang (−74 bis −86 dBm). Das Smart Display hängt im IoT-Netz, das usteer auf ap3 nicht steuert, und blieb nach einem
  Neustart zehn Minuten ruhig. Springt es wieder: DTIM und U-APSD dort an das Gateway angleichen, nur mit Ja des
  Nutzers. Erst danach über die Schwelle −78 dBm entscheiden. (Geräte am besten Router)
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
- [ ] **Punkte und Schwellen der Nachbar-Belegung** an echten Suchergebnissen abgleichen (Startwerte).
  (WLAN-Abstimmung)
- [ ] **Schwellen für Sendeleistung** (6 dB Unterschied, laut ab 20 dBm) an der echten Flotte prüfen.
  (WLAN-Abstimmung)
- [ ] **Installation über den Marketplace** an einem Home Assistant ab 2026.11 einmal durchspielen
  (beschrieben nach der Anleitung von Home Assistant, deutsche Beschriftung von „Add from link“ fehlt).
  (Installation mit KI-Hilfe)
- [ ] **Wochenbericht: Benachrichtigung einmal einschalten.** Der fertige Bericht stand am Montag, 28.12.2026, da. (Ansichten „Einfach“ und „Experte“)
- [ ] **Wochenbericht: Internet-Ausfälle aus dem Internet-Protokoll.** Die Anbindung ist gebaut und beides
  kommt zusammen in 1.61.0; nach einem echten Ausfall die Zahlen beider Ansichten vergleichen.
  (Ansichten „Einfach“ und „Experte“)
- [ ] **Noch prüfen:** nach dem Einschalten der Mengen je Gerät richtige Namen, nach fünf ganzen Tagen
  „üblich“ statt „wird gelernt“. (Internet-Nutzung)
- [ ] **Schwellen nach einigen Wochen prüfen** (1,5-fach, 5 GB / 2 GB) und bei Fehlalarmen anpassen.
  (Internet-Nutzung)
- [ ] **Übrige Abschnitte von Traffic Analytics im Browser prüfen,** auch am Handy. (Internet-Nutzung)
- [ ] **Noch ansehen:** Hersteller an Router-Ports (am Switch am 2026-12-27 richtig).
  (Hersteller bei Geräten ohne Namen)
- [ ] **Abfrage nur einmal am Tag** an der echten Instanz beobachten (`checked_at` nach einem Tag).
  (Hinweis auf neue OpenWrt-Versionen)
- [ ] **Ersten Lauf mit der Beta 2027.1 ansehen** (erwartet um den 2026-12-30).
  (Prüfung vor Home-Assistant-Updates)
- [ ] **Datei-Download prüfen,** auch in der Companion-App. (Neustarts von Home Assistant erscheinen als „nicht
  gemessen“, live gesehen am 2026-12-27.) (Internet-Protokoll)
- [ ] **Beim nächsten echten Ausfall oder Router-Neustart** Grund und Dauer gegenprüfen.
  (Internet-Protokoll)
- [ ] **Nach dem Update an der echten Instanz prüfen:** Ein wartender Eintrag außerhalb der Planung
  nennt unter „Was würde blockieren“ nur `blocked_by` (am 2026-12-27 gab es keinen offenen Eintrag).
  Beim nächsten Setzen der Flottenwartung: Eintrag mit deutschem Titel in der „Zeitreise“.
  (1.59.14 (Problemzahl, Self-Healing-Anzeige, Wartung im Audit))
- [ ] **ap6 (Mesh):** erneutes Anstecken des Kabels prüfen (läuft seit 25 Tagen ohne Neustart, in sieben Tagen
  kein Abbruch, gelesen am 2026-12-27). (frühere Arbeitssitzungen)
- [ ] **WiFi-Status „Bereit“** ansehen, sobald die Funkanalyse irgendwo eingeschaltet ist.
  (1.59.13 (Kanalplan: eine Aussage für alle Stellen))
- [ ] **usteer trennt fest stehende Geräte in WLANs ohne 802.11k/v** (Router-Thema, nicht in
  der Integration): Seit dem 22.12. läuft an ap2 ein Test, usteer steuert dort nur noch das
  Haupt-WLAN. Gelesen am 2026-12-27: ap2 hat in
  sieben Tagen 1,0 Abbrüche je 100 Client-Stunden, die anderen Access Points am Kabel 1,5 bis 8,0. Das spricht
  für Übernehmen; ein Vergleich mit ap2 vor dem Test fehlt. Befund und
  Vorschläge: `docs/plans/2026-12-21-schwache-wlan-signale.md`. (Feldprüfung 2026-12-21)
- [ ] **Erste automatische Reparatur an ap5 belegen:** eine Störung von dnsmasq, genau ein Neustart, Nachprüfung
  `verified_repaired_by_action`. Eingeschaltet seit 2026-12-28. Erste absichtliche Störung am 2026-12-28: erkannt,
  aber nicht repariert (zwei Router ohne belegten Platz, dazu eine offene Sicherheitswarnung). Das erste ist behoben.
  Wiederholen nach dem nächsten Release, ohne offene Warnung und mit neuem Ja des Nutzers. Rückweg: „Nur zuschauen“.
  (Self-Healing-Automatik)
- [ ] **Danach ap2, ap3 und ap4 einzeln freigeben,** zuletzt beide Riegel in einem eigenen Pull-Request.
  Auf ap6 und ap7 ist dnsmasq bewusst aus. (Self-Healing-Automatik)
- [ ] **Roter Hinweis bei gesperrter Vorabprüfung** im echten Tab ansehen (nur bei offenem Riegel
  sichtbar). (1.59.8 (Self-Healing Info-Vorfälle am Uplink #154))
- [ ] **Stiller Klick auf „Freigeben und ausführen“ nachstellen.** Im Lauf vom 2026-12-07 war
  der Eintrag 2,4 s nach „Vorabprüfung starten“ schon `cancelled`/`preflight_blocked`; der
  Nutzer konnte danach noch „Freigeben und ausführen“ drücken, beim Server kam laut Audit
  nichts an, eine Rückmeldung gab es nicht. Der Code gibt das Freigeben nur bei
  `waiting_approval` frei und sperrt den Dialog bei Änderung (`shFlow.ticketMatches`); wie der
  Klick möglich war, folgt daraus nicht. Mit dem neuen Nachladen (alle 2 s während
  `preflight`) und dem Hinweis bei `preflight_blocked` im Browser nachstellen; falls der Knopf
  noch erreichbar ist: Ursache finden und einen Test im Tab ergänzen.
  Stand 1.59.10: Nicht dieselbe Stelle wie die stumme 409 der Vorabprüfung (die ist behoben).
  Der eine stumme Ausstieg im Code (`shFlow.confirm` bei geändertem Eintrag) meldet jetzt
  „Nicht gesendet: der Vorgang hat sich … geändert“ (`not_sent_changed`), und jede Ablehnung
  des Servers zeigt einen sichtbaren Hinweis. Die Nachstellung im echten Ablauf fehlt weiter.
  (Fix „Info-Vorfälle am Uplink“ (Self-Healing, PR #154))
- [ ] An echter Hardware und im Browser prüfen: Dialog mit Häkchen je abgeschaltetem Router,
      Freigabe nur mit allen Häkchen; ein geladener Router, der 30 Minuten nicht antwortet,
      erscheint im Dialog; gleichnamige Router tragen ihre Kurzkennung.
  (Self-Healing: abgeschaltete oder stumme Router-Einträge)
- [ ] **Rest von A16:** Zeile „WLAN-Clients am Gateway a → b“ mit wechselnder Zahl ansehen (bei der
  Prüfung beide Male 11). (1.59.4 (Vorher/Nachher und Schlaf-Erkennung #144, Self-Healing C2-I #143))
- [ ] **Abnahme des Self-Healing-Schreibwegs über das Panel** an der echten Instanz:
  an ap5 am 2026-12-22 im Kern bestanden, Rest siehe „Offen aus der Self-Healing-Abnahme vom
  2026-12-22“. Das Gateway ist nicht abgenommen. Erst danach und nur mit
  Freigabe des Nutzers `WRITE_PATH_RELEASED` öffnen.
  (1.59.3 (Switch-Kante #139, Self-Healing C2-G #138 und C2-H #141, Testumgebung #140))
- [ ] **Self-Healing: `VERIFY_CLEAR_HOLD_S` (300 s) deckt beim SSH-Fallback** (Poll alle
  300 s) nur einen Poll ab; bei der Panel-Abnahme beobachten.
  (1.59.3 (Switch-Kante #139, Self-Healing C2-G #138 und C2-H #141, Testumgebung #140))
- [ ] **Audit-Eintrag bei einem Knopfdruck** an der echten Instanz ansehen (Schritt A15 wurde
      gestrichen). (Self-Healing)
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
- [ ] **Tests vom Router aus an echten Routern prüfen** (nur mit Freigabe): einschalten, Werte der
      Access Points ansehen, Last auf den Geräten mit wenig Speicher, Grenzen für Verlust und
      Antwortzeit abstimmen. (Network Diagnostics / Netzwerkdiagnose)
- [ ] **Automatische Prüfung an der echten Anlage ansehen** (nur lesend, nach dem Einspielen): Kette von Home
      Assistant ohne graue Punkte, Internet und DNS der Access Points, IPv6. (Network Diagnostics / Netzwerkdiagnose)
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
- [ ] **B3: rpcd-Speichermessung mit ACL v6 auswerten** und ins Prüfprotokoll
      des Plans eintragen. (Fehlerkorrektur nach 1.37)
- [ ] **Hardware-Prüfung, Rest:** ACL v7 auf Gateway und APs verteilt, „WLAN neu laden“ wendet an, Kanal aus dem
      `config`-Block. CPU-Sensor (passt zu Last und Kernzahl) und HA-Log nach Neustart (Root-Hinweis einmal je
      Router, keine `network.reload`- oder `device_registry`-Warnung) sind am 2026-12-27 in Ordnung.
  (Fehlerkorrektur nach 1.37)
- [ ] **Prod-Validierung v1.19/v1.20** — 24h-RSS/rpcd-Beobachtung auf dem
      Produktiv-Gateway nach dem Session-Leak-Fix (Vergleich gegen
      `diagnostics/prod-24h-baseline.jsonl`, Sampler: `scripts/_prod_24h_sample.sh`).
  (Betrieb / Validierung)
- [ ] **Geräteakte noch prüfen:** ein WLAN- und ein Kabelgerät benennen, Name in Karte, Topologie
  und Wochenbericht ansehen. Besitzer und Notiz bleiben normalen Benutzern verborgen (geprüft 2026-12-28).
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **5. Gerät aufwecken:** An einem echten Gerät prüfen (Computer am Kabel, Wake-on-LAN eingeschaltet), auch in einem anderen
  VLAN: Dort muss das Panel sagen, dass es wahrscheinlich nicht ankommt.
  (Ideen aus dem Vergleich mit ähnlicher Software)
- [ ] **6. Kabelgeräte als Anwesenheit:** An der echten Anlage prüfen: ein Gerät wählen, Kabel ziehen, nach Ablauf der Zeit „abwesend“.
  (Ideen aus dem Vergleich mit ähnlicher Software)

## Machbar ohne echte Hardware

Kann sofort gebaut werden.

- [ ] **Autostart eigener Dienste geht beim Update verloren, ohne dass die Prüfung es sagt:** Stehen eigene Skripte in
  `/etc/sysupgrade.conf`, bleiben sie erhalten, ihr Link in `/etc/rc.d` aber nicht. `check_command` lässt `/etc/rc.d`
  bei der Liste der verlorenen Dateien bewusst weg. Eingeschaltete Dienste, die zu keinem Paket gehören, nennen.
  (Router-Updates per Klick)
- [ ] **Liste „eigene Dateien gehen verloren“ genauer:** Sie zählt auch Dateien nachinstallierter Pakete, die das Update
  wieder mitbringt (beim ersten echten Router 19 von 41). Diese abziehen, veränderte Paketdateien aber weiter nennen.
  (Router-Updates per Klick)

## In einem eigenen Thread oder Pull-Request

Dort in Arbeit oder eingeplant.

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
