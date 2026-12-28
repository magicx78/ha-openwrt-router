# TODO — ha-openwrt-router

Stand: 2026-12-28 · Version: v1.76.0

> Abgehakt wird nur, was im Code oder durch eine dokumentierte Prüfung belegt ist. „Teil A“ meint
> `docs/plans/2026-12-21-pruefergebnis-teil-a.md` (Prüfung an der echten Instanz mit 1.59.10,
> 2026-12-21).

---

## Offen

Sortiert danach, was für den nächsten Schritt fehlt. In Klammern steht das Thema; Hintergrund und
erledigte Punkte dazu stehen unten unter „Themen“.

### Braucht den Nutzer (26)

Entscheidungen, eigene Geräte und Konten oder ein Eingriff, der eine Freigabe braucht.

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

### Braucht die echte Anlage (75)

Ansehen und Messen an echten Routern, im echten Home Assistant oder über mehrere Tage. Ohne Freigabe nur lesend.

- [ ] **Router ersetzen, erster Lauf auf einem echten Gerät** (docs/replace-router.md). Es gibt zurzeit keinen übrigen Router
  (2026-12-28); laufende Router werden dafür nicht benutzt. Es bleibt gesperrt, bis einmal wirklich einer ersetzt wird, dann mit Ja
  des Nutzers. Nur so zu prüfen: ein anderes Modell mit anderen Buchsen und Funkmodulen, Radar-Wartezeit im 5-GHz-Band, PPPoE oder
  VLAN des Anbieters, Startdatei von Hand in LuCI hochladen. Danach `replace_engine.REPLACE_RELEASED` öffnen. (Router ersetzen)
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

### Machbar ohne echte Hardware (2)

- [ ] **Autostart eigener Dienste geht beim Update verloren, ohne dass die Prüfung es sagt:** Stehen eigene Skripte in
  `/etc/sysupgrade.conf`, bleiben sie erhalten, ihr Link in `/etc/rc.d` aber nicht. `check_command` lässt `/etc/rc.d`
  bei der Liste der verlorenen Dateien bewusst weg. Eingeschaltete Dienste, die zu keinem Paket gehören, nennen.
  (Router-Updates per Klick)
- [ ] **Liste „eigene Dateien gehen verloren“ genauer:** Sie zählt auch Dateien nachinstallierter Pakete, die das Update
  wieder mitbringt (beim ersten echten Router 19 von 41). Diese abziehen, veränderte Paketdateien aber weiter nennen.
  (Router-Updates per Klick)

### In einem eigenen Thread oder Pull-Request (1)

Dort in Arbeit oder dort eingeplant; hier nicht doppelt bauen.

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

### Nur Idee oder bekannte Grenze (65)

- [ ] **Urlaubsmodus:** Bleibt Home Assistant im Urlaub dauerhaft aus, bleiben WLANs aus und Freigaben zu
  (`docs/vacation-mode.md`, „Grenzen“). Ein Zeitplan auf dem Router selbst wäre der Ausweg. (Urlaubsmodus)
Bewusst nicht geplant. Wird erst angefasst, wenn der Bedarf da ist.

- [ ] **DHCP: feste IPv6-Adressen in „Einfach“, Netze anlegen und `odhcpd` als Verteiler für IPv4** (`maindhcp`) werden nicht
  unterstützt. (DHCP)
- [ ] **Neue Netze (Zonen) anlegen** geht nur in der Oberfläche des Routers, nicht hier. (Firewall)
- [ ] **Router ersetzen: fehlende Pakete selbst installieren.** Heute nennt die Vorschau sie nur. (Router ersetzen)
- [ ] **Router ersetzen: DSL-Modem, alte Switch-Aufteilung, Zusatzprogramme, SSH-Schlüssel und Cron** werden genannt, nicht
  übertragen. (Router ersetzen)
- [ ] **WLAN-Passwort, wenn ein Router über genau dieses WLAN angebunden ist** (Repeater, WDS): wird abgelehnt. Dafür
  müssten beide Enden zugleich wechseln. (WLAN-Passwort)
- [ ] **Schon eingerichtete Router auf fehlendes Passwort prüfen** (Reparaturhinweis). Die Prüfung ist ein
  abgelehnter Anmeldeversuch und stünde bei jedem Start im Log des Routers; darum bisher nur beim Einrichten.
  (Startassistent für neue Router)
- [ ] **WAN über PPPoE oder LTE:** ob `network.device status` das WAN-Gerät (`pppoe-wan`, `wwan0`) auflistet,
      lässt sich an dieser Anlage nicht prüfen (WAN mit fester Adresse). (Bekannte Grenzen aus 1.49.4)
- [ ] **Befund 13:** zwei wiederhergestellte Device-Tracker mit altem AP-Namen in der Entity-ID
      (`unavailable`, `restored: true`) – bleibt so (Entscheidung 2026-12-27),
      stört nicht. Seit 1.39.0 (A3) `not_home` statt `unavailable`; die alten
      Entity-IDs (`beispiel_ap3_…`) bleiben. (Fehlerkorrektur nach 1.37)
- [ ] **HACS Default Store — Neuanlauf.** Später (Entscheidung 2026-12-27), nach einigen ruhigen Wochen. PR hacs/default#6421 wurde am 2026-03-21
      ungemerged geschlossen. Vor Neu-Einreichung: aktuellen HACS-Submission-Prozess
      prüfen (hacs.xyz/docs/publish), PR an `home-assistant/brands` stellen
      (Voraussetzung fürs Default-Listing), dann neu einreichen.
      Bis dahin: Installation als Custom Repository (siehe INSTALL.md). (HACS / Release)
- [ ] **Sprung auf eine neue OpenWrt-Hauptversion per Klick:** bewusst nicht dabei, eigene Prüfung nötig.
  (Router-Updates per Klick)
- [ ] **Idee: Gäste-WLAN neu anlegen** (eigenes Netz, Firewall, DHCP). Schreibt auf die Router, nur mit
  eigenem Plan und Freigabe. (Ansichten „Einfach“ und „Experte“)
- [ ] **Liste ab und zu erneuern** (`scripts/build_oui_table.py`, Stand Juni 2026).
  (Hersteller bei Geräten ohne Namen)
- [ ] **Geräte mit abweichendem Namen in der offiziellen Liste** (z. B. Raspberry Pi: `rpi-4`) stehen auf
  „unbekannt“. Zuordnung nur ergänzen, wenn sie sicher ist. (Hinweis auf neue OpenWrt-Versionen)
- [ ] **Idee: Speedtest.net-Werte** im Internet-Protokoll mit anzeigen. (Internet-Protokoll)
- [ ] **Länderregeln.** Ohne `freqlist` nutzt der Vorschlag 36–64/100–140 (ETSI ∩ FCC) plus
  die heutigen Kanäle; 144 und 149–165 nur, wo ein Funk sie schon nutzt.
  (1.59.12 (Kanalplan: Mesh, vermeidbar/unvermeidbar, Vorschlag))
- [ ] **Mesh auf einem zweiten Funk desselben Bands** (z. B. FRITZ!Repeater mit zwei 5-GHz-
  Funks, UCI-Weg ohne Kanal): bleibt bewusst ein Konflikt, bis die Daten den Funk eindeutig
  nennen. (1.59.13 (Kanalplan: eine Aussage für alle Stellen))
- [ ] **Portnamen LLDP gegen FDB (`eth0` vs. `eth0.1`):** nennt ein Router seinen Weg nach oben
      in LLDP anders als in der FDB, hält der LLDP-Lauf den Port für einen nach unten und kann
      den Elternteil unter ihn hängen (umgedrehte Kante, wie in 12822fb). Die
      Basisnamen-Gleichsetzung aus 3416c1c ist zurückgenommen: sie hängte einen Router mit
      `local_port='wan.1'` ein, der dann Kandidat für Router über ihm wurde (Gateway 0 statt 3
      Abhängige), und hielt `eth0.1` und `eth0.2` für gleich (richtige Kante abgelehnt).
      Lösung bräuchte `local_port` aus der Trunk-Map und nur Basis↔Unterschnittstelle
      gleichsetzen, nie `.1`↔`.2`. Ein LLDP-Portname wirkt als `local_port` auch in der
      Ableitung und kann dort einen Router falsch einhängen. (NI-Topologie: LLDP hinter abgeleiteter Kante)
- [ ] **Router ohne lldpd, der LLDP durchreicht (Review #147 Runde 4, P2):** echt G–A–X–B, X
      per Ableitung unter A, A sieht B durch X hindurch per LLDP → B hängt beobachtet unter A
      (eine Ebene zu hoch), X zählt 0 Abhängige. Abhilfe: in `_LldpWalk._below` keinen Platz
      geben, wenn `node` am selben Port schon ein Kind ohne eigene LLDP-Daten hat. Vorher an
      echter Hardware prüfen, ob so etwas vorkommt (Linux-Bridge reicht LLDP nicht weiter).
  (NI-Topologie: LLDP hinter abgeleiteter Kante)
- [ ] **Mehrdeutigkeit durch neue beobachtete Kanten (Review P2-1):** echt G–A–B–C; nach einer
      neuen beobachteten Kante kann die Regel „genau ein nächster Kandidat“ der Ableitung (Schritt
      2) für C mehrdeutig werden, C bleibt dann ohne Platz. Für C selbst sicher (unbekannt), die
      Zahlen der Elternteile gelten dann als Mindestwert (18.12). Bewusst nicht geändert.
  (NI-Topologie: LLDP hinter abgeleiteter Kante)
- [ ] Der erste LLDP-Lauf ab den Gateways setzt den eigenen Port eines Kindes nur aus dessen
      LLDP; fehlt dort der Eintrag des Elternteils, bleibt `local_port` leer (der neue Lauf ab
      den übrigen Routern nimmt dann die Trunk-Map). Angleichen, wenn es stört.
  (NI-Topologie: LLDP hinter abgeleiteter Kante)
- [ ] Weiterleitungen, die nur in `confdir` oder `/etc/dnsmasq.conf` stehen, sieht die
      Herleitung der abhängigen Router nicht (nicht Teil von `uci get dhcp`). (Self-Healing C2-I)
- [ ] **Self-Healing: Ein gespeichertes APPROVAL lässt sich bei geschlossenem Riegel nicht
  zurücksetzen** (ginge nur über eine Schreibroute trotz Riegel; betrifft nur
  Entwicklerinstallationen).
  (1.59.3 (Switch-Kante #139, Self-Healing C2-G #138 und C2-H #141, Testumgebung #140))
- [ ] **swconfig-Geräte (ohne DSA) zeigen nur `eth0` als Buchse**, weil ihre Switch-Ports keine
  eigenen Netdevs haben; Ports dort aus `swconfig`/`switch_vlan` ableiten (neue Datenquelle,
  eigener Plan). (1.59.1 (Router-Karte #130, Self-Healing C2-F #129))
- [ ] **Grenze der Mesh-Sperre:** Ein Access-Point-Netz, über das ein anderer Router verbunden ist, ist nicht
  gesperrt; Home Assistant kennt diese Abhängigkeit nicht sicher genug.
  (1.58.2 (WLAN-Schalter #120, Panel #121))
- [ ] Optional später (F2 b/c): IP-Wechsel eines Routers erkennen (MAC in `entry.data`,
      Minor-Migration) – vom Nutzer vorerst abgelehnt. (Automatische Erkennung)
- [ ] Offene Fragen Q3, Q5–Q9, K1-1, K1-5, I-1: Abschnitt 16 der Entwicklerdoku. (Self-Healing)
- [ ] **Bekannte Grenzen von 1.52.0:** Zustand erst ab dem Update auf 1.52.0 bekannt; kein
      WAN-Zustand zum Zeitpunkt; Versionen sind die neuesten behaltenen; Export ohne
      Client-Verläufe und ohne Client-Filter. (Network Time Machine)
- [ ] **Bekannte Grenzen von 1.52.1 (Uhrsprung, `docs/time-machine.md` 20.3 und 24):**
      Wegen eines Uhrsprungs wird nichts gelöscht (Entscheidung nach dem zweiten Review von
      PR #72); dafür:
      - Rücksprung, den kein Sprung vor korrigiert (Start ohne RTC und ohne NTP): keine
        Aufzeichnung, bis die Uhr die alte Zeit erreicht, ohne Obergrenze (schlimmster Fall:
        so lange, wie die Uhr zurück stand; „Verlauf löschen“ beendet es). Ein kleiner Sprung
        vor verkürzt das nur um seine Größe. Nach der Korrektur bleibt dazu der Rest des
        Abschnitts unbekannt, in den die Zeit zurück fiel (meist bis zu einem Tag; im letzten
        Abschnitt vor dem Stopp bis zum Stopp). Besser ginge es nur mit der Zuordnung von
        Marken zu Abschnitten (Speicherformat).
      - Uhr vor, dann zurückgestellt: keine Aufzeichnung, so lange die Uhr vor stand; was die
        Linie vor aufzeichnete, bleibt und liest sich unbekannt, bis es mit der Aufbewahrung
        wegfällt. Bewusste, dokumentierte Ausnahme von „wahr oder unbekannt“ (`_undoes`), auf
        zwei Wegen: Die Uhr wird danach genau um dieselbe Spanne wieder vorgestellt; oder sie
        wurde zurückgestellt, während HA aus war (der Start fand den Rücksprung), und in der
        restlichen Wartezeit kommt irgendein größerer Sprung vor (z. B. ein Host, der länger
        angehalten war als die restliche Wartezeit). Dann lesen sich die Werte der früheren
        Linie vor als bekannt, zu einem Datum, das um den alten Vorlauf zu spät ist: echte
        Messungen mit falschem Datum, wo 1.52.0 „unbekannt“ zeigte.
      - Später, Idee: das Warten sicher verkürzen. Dafür braucht es einen Beleg, dass die
        Uhr vor stand (nicht nur einen aufgezeichneten Sprung vor; ein Sprung vor und ein
        gleich großer Sprung zurück sehen gleich aus, ob die Linie dazwischen vor stand oder
        die Linien darum zurück), z. B. eine vertrauenswürdige Zeitquelle oder die Zeit des
        Routers. Ohne Beleg: weiter warten, nichts löschen.
      - NTP stellt die Uhr, während HA aus ist, und ein aufgezeichneter Sprung vor liegt in
        der doppelten Zeit: die ganze doppelte Zeit bleibt unbekannt (bei einem Start 400 Tage
        zurück der ganze Verlauf vor dem Stopp, für die Aufbewahrung). Beim Start fehlt die
        Messung, ob die Uhr die Linie vor dem Rücksprung fortsetzt.
      - P2-2 aus dem zweiten Review von PR #72: Mit einem Funk, der dauerhaft aus ist (ein
        langer Abschnitt ohne neue Basis), bleibt ein korrigierter Rücksprung bis zur ganzen
        Spanne des Sprungs unbekannt, für die ganze Aufbewahrung (`_clean_cut` endet am Ende
        dieses Abschnitts). Später beheben, z. B. mit einer neuen Basis auch bei fehlendem Funk
        oder mit der Zuordnung von Marken zu Abschnitten.
      - Ein Sprung vor mit einer Marke älter als 14 Tage schützt die doppelte Zeit nicht mehr
        vor dem Kürzen.
      - Einträge anderer Module (Audit-Protokoll, Konfigurations-Backups) aus einer Linie vor
        stehen weiter in der Liste der Zeitleiste.
      - Uhr mehr als 14 Tage vor: die Aufbewahrung löscht beim nächsten Takt den echten
        Verlauf davor (schon vor 1.52.1).
      - P2-2 aus dem ersten Review von PR #72 (nicht behoben, nur hier vermerkt): Client-Marken des
        zweiten Durchlaufs, die Client Stability bis `tm_clients.TS_SKEW_MAX_S` vor datiert.
        `_unseen_jump` behandelt sie nicht gesondert: Sie lösen nichts aus, gehen aber seit
        P2-1 (behoben: das Ende der doppelten Zeit kommt aus den Marken aller Quoten, Auslöser
        bleibt die Infrastruktur) in das Ende der doppelten Zeit ein. (Network Time Machine)
- [ ] **Offene Befunde des erweiterten Orakels (zweites Review 1.52.0)**, nur bei Startwerten
      außerhalb der festen, zum großen Teil schon vor dem Review vorhanden:
      - nach einem unsauberen Stopp fehlt ein Uplink-/Rollenwechsel, der vor dem letzten
        Schreiben zuerst gesehen und erst danach bestätigt wurde (seine Marke geht verloren);
      - zwei Funks auf demselben Band: ein Kanaltausch wird dem falschen Funk zugeordnet;
      - `gap_s` einer unsauberen `ha_gap` kann nach einem Uhrsprung negativ sein;
      - `radiooff+restartany+jumpback+jumpfwd+eval`, Startwert 41: Erreichbarkeit, Rolle,
        Uplink und Funk gelten an einzelnen Zeitpunkten als bekannt, ohne dass sie beobachtet
        wurden (`*_known_without_observation`); ebenso mit dem Code von 1.52.0 und vor dem
        Review von PR #72, also nicht durch 1.52.1 entstanden. Offen.
      - `jumpback+jumpfwd` (auch `+restartany`), Startwert 171: ein falscher Uplink
        (`uplink_wrong`); mit dem Code von 1.52.0 identisch, also nicht durch 1.52.1
        entstanden (zweites Review von PR #72, P2-4). Offen.
      - `jumpback` und `jumpback+restartany`, Startwert 59, sowie
        `jumpback+jumpfwd+restartany`, Startwert 244: `radio_down_but_present_ambiguous` /
        `radio_wrong_channel_ambiguous` (zwei Funks auf demselben Band, siehe oben); mit dem
        Code von 1.52.0 identisch. Offen.
      - `jumpback+restartany`, Startwert 114: `radio_wrong_channel` (ein falscher bekannter
        Kanal an einzelnen Zeitpunkten); mit dem Code von 1.52.0 und vor dem zweiten Review
        von PR #72 identisch, also nicht durch 1.52.1 entstanden. Offen.
      - `jumpback+jumpfwd`, Startwerte 264 und 298, sowie `jumpback+jumpfwd+restartany`,
        Startwerte 261 und 264: schon mit dem Code von 1.52.0 vorhanden (das Review von PR #72
        bestätigte, dass die Befunde des Stands von 1.52.1 eine Teilmenge derer von 1.52.0
        sind). Offen. (Network Time Machine)
- [ ] **Bekannte Grenzen von Phase A:** liest nur, was die Module behalten (Ausfälle und
      Kanalwechsel vor einem HA-Neustart fehlen bis Phase B); keine Client-Marken;
      Konfigurationsänderungen nur als Anzahl und Referenz; mehr Marken mit demselben
      Zeitstempel als `limit` werden abgeschnitten; Konfigurationsversionen höchstens 500
      und ohne `until` (ältere dann `cut: unreachable`); das Zeitbudget unterbricht die
      synchronen Lesefunktionen der Module nicht; Modulschlüssel des Core nur nach Namen
      vergeben. (Network Time Machine)
- [ ] **Bekannte Grenzen von 1.51.0:** solange die Time Machine aus ist, wird nichts gekürzt;
      offene Intervalle werden nicht nach 14 Tagen gekürzt; mehr ins Fenster reichende
      Intervalle als `limit` werden abgeschnitten; „Client vergessen“ nur im eigenen Verlauf;
      im Tab keine Bedienung für „Client vergessen“ / „Verlauf löschen“. (Network Time Machine)
- [ ] **Traffic bei WAN-Wechsel:** Wechselt der Router auf einen Ausweich-Anschluss, zeigt die Übersicht bis zu
      24 Stunden zwei WAN-Zeilen. (Bekannte Grenzen aus 1.49.4)
- [ ] **Traffic-Uplink-Erkennung:** `trunk_port_map` enthält jeden Host mit ARP-/FDB-Eintrag,
      nicht nur Router; jeder LAN-Port mit bekanntem Host gilt als Uplink, kabelgebundene
      Client-Zuordnungen an diesen Ports entfallen, Access Points bekommen meist „Uplink
      unbekannt“. (Bekannte Grenzen aus 1.49.4)
- [ ] **MAC-Schwärzung in Freitext** (Core, Configuration Manager, Netzwerkdiagnose) trifft
      selten auch anderes: Teile einer ULID, Zahlenfolgen in Bindestrich- oder
      Doppelpunkt-Form (`26-11-21-15-30-00`), `commit abcdef123456`, Teile eines
      SSH-Fingerprints. Eine MAC direkt hinter einem Bindestrich (`esp-a1b2c3d4e5f6`) wird
      nicht geschwärzt. (Bekannte Grenzen aus 1.49.4)
- [ ] **Oberfläche für Freigaben für andere Module:** es gibt weiter keinen Panel-Tab, Service
      oder WebSocket-Befehl für `installation_key_reset` und die Anträge anderer Module. (Enterprise Core)
- [ ] **`rf.*` nur aus der eigenen ACL-Datei:** Rechte aus anderen Dateien in
      `/usr/share/rpcd/acl.d/` sieht der Core nicht (dann `permission_denied`, obwohl
      rpcd es erlaubt). (Enterprise Core)
- [ ] **Adoption nach dem Archivieren:** Wird ein Eintrag entfernt, liegen seine
      Versionen unter `removed/<router_id>/`; eine spätere Adoption holt sie nicht
      automatisch zurück. (Enterprise Core)
- [ ] **Automatischer Restore auf UCI-Ebene mit `uci apply`-Rollback** als spätere Phase
      (Phase 2). Phase 1 spielt nichts zurück; die Wiederherstellung bleibt manuell und ist
      nicht automatisch umkehrbar. (Configuration Manager)
- [ ] **Automatische Drift-Prüfung deckt nur Poll-Daten ab** (Fingerprint); Änderungen an
      Firewall, Dropbear und Ähnlichem ohne Poll-Spur erscheinen erst bei der manuellen Prüfung
      oder beim Vergleich mit dem aktuellen Stand. Prüfen, ob ein seltener Lauf alle 14
      Configs nachziehen soll. (Configuration Manager)
- [ ] **Tägliche Sicherung schluckt offene Änderungen:** Ohne übernommenen Stand ist die neueste
      Sicherung die Basis. Sichert der Tageslauf einen noch nicht bestätigten Stand, ist der nächste
      Vergleich sauber. Prüfen, ob die Basis bis zur Bestätigung stehen bleiben soll.
      (Configuration Manager)
- [ ] **Externer Collector ohne Token-Handarbeit** (Idee): Das ist die einzige Stelle, an der ein
      Nutzer ein Token anlegen muss (geprüft 2026-12-27; freiwillig, für fortgeschrittene Nutzer).
      Ein Knopf könnte Benutzer und Zugang selbst anlegen, einmal zum Kopieren zeigen und auf
      Knopfdruck wieder sperren. (Traffic Analytics)
- [ ] **Collector-Aggregate** (`client_aggregate`, `interface_aggregate`) annehmen: braucht
      eine eigene Collector-Zeitreihe neben der eigenen Messung; heute `kind_not_supported`.
  (Traffic Analytics)
- [ ] **Feiner Speicher beim allerersten Schreiben über der Grenze** (gefunden bei der
      Diagnose zu 1.52.3, theoretisch): Gibt es noch keine Datei und liegt die erste Nutzlast
      von `traffic_fine` nach dem Kürzen je Teil (`_fit`) noch über
      `TRAFFIC_FINE_STORE_MAX_BYTES`, schreibt `fine_payload` `{}` (`self._last_fine or {}`).
      Auf der Platte geht nichts verloren (es gab keine Datei), aber der Verlauf dieses Laufs
      wird nicht gesichert. Kein Zwei-Zeilen-Fix: dafür müsste weiter gekürzt (wie
      `rf_store._trim` in 1.52.3) oder über der Grenze geschrieben werden. Mit den Budgets der
      Profile ist der Fall bisher nicht erreichbar. (Traffic Analytics)
- [ ] **Option: Werte gerundet speichern** (nicht umgesetzt; Review von 1.52.3). Ungerundet
      kommen nur Auslastung (`100 * busy / active` aus ms-Zählern) und Retry-Rate (Quote aus
      Paketzählern) an; ihre Summen in den Buckets haben dann bis zu 17 Stellen. Aussagekraft
      der Quellen: Die Auslastung beruht auf ms-Zählern über etwa 300 s (1 ms ≈ 0,0003 %), die
      Retry-Rate auf Paketzählern (bei wenigen hundert Paketen je Fenster tragen mehr als vier
      Stellen nichts). Auslastung auf 2 und Retry-Rate auf 4 Nachkommastellen gerundet (Summen,
      Minimum, Maximum beim Schreiben; vorher prüfen, mit wie vielen Stellen Panel und Sensoren
      anzeigen) dürfte nichts Sichtbares verlieren und bringt ein Radio von
      etwa 238 KB auf etwa 224 KB (32 Radios etwa 7,2 MB statt 7,6 MB); im ungünstigsten Fall
      (alle Felder voll) wäre der Gewinn größer. Mittelwerte aus gerundeten Summen weichen in
      der letzten gezeigten Stelle höchstens um eine Rundung ab. Erst nach Rückmeldung der
      echten Größen umsetzen. (WiFi RF)
- [ ] **Dieselbe „0 heißt unbekannt“-Regel in `rf_clients._retries_unverified`** (mt76 ohne
      bekannten WED-Zustand) liegt außerhalb von `rf_evaluate`; heute ohne Wirkung, weil
      `rf_evaluate` keinen Treiber übergibt. Bei einer Treiber-Erkennung gemeinsam regeln. (WiFi RF)
- [ ] **Weitere Quellen mit neuen Rechten:** Conntrack-Maximum, nft-Zähler, `/proc/net/snmp`,
      dnsmasq-Metriken, IPv6-Nachbarn. Zurückgestellt: Sie brauchen neue Leserechte auf jedem Router und
      bringen wenig über das hinaus, was schon geprüft wird. Rechte dann über die gestufte Core-ACL.
  (Security Center)
- [ ] **Idee: DNS-Namen optional behalten.** Die Option `keep_dns_names` wurde in 1.46.0
      entfernt, weil sie nicht wirkte. Eine spätere Version könnte Abfragenamen als Beispiel an
      DNS-Hinweisen behalten. Datenschutzfolgen vorher klären: Namen verraten Surfverhalten,
      landen im Speicher, in der Zeitleiste und auf dem Core-Bus; nur für Administratoren,
      gekürzt, mit eigener Speicherfrist und Doku-Hinweis. (Security Center)
- [ ] **`nslookup` und `traceroute` vom Router aus:** nur bei Bedarf; seit der automatischen Prüfung sind Internet
      und DNS der Access Points abgeleitet. DNS vom Router aus würde sie direkt belegen und die fehlenden rund 20 % Abdeckung der Access Points bringen. (Network Diagnostics / Netzwerkdiagnose)
- [ ] **Hauptrouter mit PPPoE:** OpenWrt nennt dort oft keine nächste Station, der Test fällt aus
      (`no_next_hop`). (Network Diagnostics / Netzwerkdiagnose)
- [ ] **Identität bei wechselnder MAC** verknüpfen (private MAC je Netz oder
      rotierend); heute ist jede MAC ein eigener Client, siehe
      `docs/client-stability.md`. (Client-Stabilität)
- [ ] **Numerische 802.11-Reason-Codes** auswerten, wo das Log sie liefert
      (heute nur Text). (Client-Stabilität)
- [ ] Optional: Button „Veraltete Tracker entfernen“ (wie `fritz`). (Nach Installation von 1.39.0)
- [ ] **Befund 14:** `uci_section` im Pfad `network.wireless status` (netifd
      liefert `section` neben `ifname`). Ein Fix ändert die `unique_id` der
      WLAN-Schalter betroffener Router – braucht eine eigene Entscheidung. (Fehlerkorrektur nach 1.37)
- [ ] Optional: **pytest-homeassistant-custom-component** als zusätzliche
      Smoke-Test-Ebene (echte `hass`-Fixture für Setup/Unload/Config-Flow) —
      bestehende Mock-Suite bleibt die Basis.
  (HA-Modernisierung (Folgearbeiten aus dem Kompatibilitäts-Review 2026-07))
- [ ] Shift+Click Multi-Device Compare (Topology Frontend (Wunschliste, unverändert offen))
- [ ] **8. WLAN-Gerät neu verbinden** (mittel, Administratoren). Knopf für hängende oder klebende
  Geräte (`hostapd del_client`). Braucht ein neues Schreibrecht am Router.
  (Ideen aus dem Vergleich mit ähnlicher Software)

---
- [ ] **Störungs-Markierung je Funkmodul statt je Router** (`infra` bei `wifi_radio_change`): bleibt je Router.
      Ein Kanalwechsel entschuldigt Abbrüche 300 Sekunden lang am ganzen Router. Verschwindet ein Client nur
      aus der Liste, ist bei zwei Funkmodulen im selben Band nicht eindeutig, an welchem er hing; derselbe
      Abbruch würde je nach Quelle verschieden gezählt. (Client-Stabilität)
- [ ] **W1 Traffic-Auffälligkeiten als Vorfälle in Network Intelligence:** bewusst nicht. Viel Verkehr ist keine
      Störung; ein Vorfall würde den Gesundheitswert senken und Meldungen auslösen. Sie stehen im Tab
      „Anomalien“ und zählen im Security Center als Indikator. (Traffic Analytics)
- [ ] **W3 Ein Client-Pseudonym für alle Module:** bewusst nicht. Getrennte Pseudonyme verhindern, dass sich
      Verläufe zweier Module außerhalb von Home Assistant verknüpfen lassen, und ein Wechsel würde den
      gespeicherten Verlauf abschneiden. Wo es nötig ist, ordnet das Panel im Speicher zu. (Traffic Analytics)
- [ ] **W6 Stationszähler gemeinsam mit der Funkanalyse lesen:** spart höchstens einen Aufruf je
      WLAN-Schnittstelle in 5 Minuten, und nur wenn zwei ab Werk ausgeschaltete Optionen zugleich an sind.
      (Traffic Analytics)
- [ ] **W8 Kabelgeräte in der Client-Stabilität:** am Kabel gibt es weder Signal noch Abbruchgründe, und OpenWrt
      zählt keine Bytes je Kabelgerät. Anwesenheit am Kabel gibt es als eigene Funktion. (Traffic Analytics)
- [ ] **B7a Alte Reconnect-Zählung ablösen:** bewusst nicht. Der Sensor `unstable_clients` würde dabei seine
      Bedeutung ändern und ohne die Client-Stabilität ausfallen. Beide Zählungen bleiben. (Client-Stabilität)
- [ ] **Nachtruhe als Schalter oder Zeitplan-Helfer in Home Assistant,** damit Automationen sie steuern können.
  Heute gehen Automationen mit den vorhandenen WLAN-Schaltern. (WLAN-Nachtruhe)
- [ ] **Grenze:** Den Zeitplan führt Home Assistant aus. Bleibt es dauerhaft aus, bleibt das WLAN aus
  (`docs/wifi-night-rest.md`, „Grenzen“). Ein Zeitplan auf dem Router selbst wäre der Ausweg. (WLAN-Nachtruhe)

## Themen: Hintergrund und Erledigtes

### Firewall (2026-12-28, docs/firewall.md)

- [x] Auswertung „wer darf wohin“ für alle Router, Hinweise mit Lösung, Unterschiede zwischen Routern.
- [x] Ändern mit Vorschau, drei Minuten Probe, Rückweg auf dem Router und „Rückgängig machen“; ab Werk aus.
- [x] Auf OpenWrt 25.12.7 in der VM mit echtem Verkehr geprüft (`scripts/openwrt_vm_firewall_test.py`).
- [x] In der Liste „Änderungen“ mit „Rückgängig“, für alle Router eines Drucks zugleich (docs/changes.md).

### Änderungen zurücknehmen (2026-12-28, docs/changes.md)

- [x] Liste aller Änderungen mit „Rückgängig“ in der Zeile, in „Einfach“ und „Experte“.
- [x] Im Test-Home-Assistant gegen OpenWrt 25.12.7 in der VM geprüft: WLAN, WireGuard, DynDNS, VPN-Zugang, Portfreigabe, Dienst;
  Ansicht auf Rechner, iPad und Handy.
- [ ] Am echten Router (oben unter „Braucht den Nutzer“).

### Urlaubsmodus (2026-12-28, docs/vacation-mode.md)

- [x] Karte in „Einfach“, Tab in „Experte“, Schalter, Nachrichten, Rückblick. Ab Werk aus.
- [x] Geprüft im Test-Home-Assistant mit OpenWrt 25.12.7 in der VM (zwei Funkmodule, eine offene Freigabe): Start, Home
  Assistant hart beendet, Router ohne Strom, Rückkehr bei ausgeschaltetem Router, Neustart mitten in der Rückkehr. Danach
  sendeten alle WLANs wieder und die Freigabe war offen. Im Browser in Rechner-, iPad- und Handy-Breite angesehen.

### Security Center: Fehlalarme (2026-12-28, docs/security-center.md)

- [x] **Ursachen an der echten Anlage gefunden** (nur gelesen) und behoben: zu enge Schwellen bei gleichmäßigem Verkehr,
  springendes Handy als „verdächtig“, veraltete Zahlen im Hinweis, minütliche Namensabfragen durch die Integration selbst
  (`tests/test_security_false_alarms.py`, `tests/test_auth_backoff_arp.py`).
- [x] **Bewertung neu gewichtet und erklärt:** Infos, bestätigte Hinweise und Geräte, die längst weg sind, drücken sie nicht
  mehr in den roten Bereich; das Panel sagt, was die Zahl senkt und was man tun kann (`tests/test_security_score.py`).

### Neue Geräte (2026-12-28, docs/new-devices.md)

- [x] **„Neues Gerät klopft an“:** Nachricht aufs Handy mit Erlauben, Gäste-WLAN, Sperren; Karte in „Einfach“ und „Experte“.
  Geprüft mit simulierten Routern, im Test-Home-Assistant mit Test-Handy und im Browser; Router-Teil der Sperre in der VM.
- [x] **Blueprint und Karte melden doppelt:** steht in README, Blueprint und docs/new-devices.md.

### WLAN-Nachtruhe (2026-12-28, docs/wifi-night-rest.md)

- [x] Regeln, Speicher, Karte in „Einfach“ und Tab in „Experte“ (`night_*.py`, `src/nightrest/`).
- [x] Mit simulierten Routern geprüft (`tests/test_night_rest.py`, auch mit veraltetem Abruf), dazu im Test-Home-Assistant im Browser:
      ausgeschaltet, Home Assistant und Router über den Morgen hart beendet, danach ging das WLAN etwa 75 Sekunden nach dem Router wieder an.
- [x] **An sechs echten Routern geprüft** (2026-12-28, Version 1.72.0, nur Gäste-WLAN, Nacht von 11 Minuten): auf allen sechs
      ausgeschaltet, um die eingestellte Uhrzeit innerhalb von 32 Sekunden überall wieder eingeschaltet. Ein Gäste-WLAN, das vorher
      aus war, blieb aus.
  - [x] Fund: An zwei Routern, die Home Assistant nicht direkt speichern lassen, wirkte erst der zweite Versuch nach etwa fünf
        Minuten. Behoben in `api.set_wifi_state` (`tests/test_wifi_state_not_permitted.py`).
  - Fund: An einem Router mit Mesh blieb das WLAN nach dem Einschalten stumm, siehe oben „WLAN stumm neben einem Mesh“.

### Nachschau 1.73.0 an der echten Anlage (2026-12-28, nur angesehen)

- [x] „WLAN-Nachtruhe“ antwortet in 10 ms statt 8 s; die Geräte an ap7 zählen als WLAN; beim Öffnen kam kein „Router antwortet
  gerade nicht“.
- [x] Handy-Auswahl: iPhone und iPad stehen oben, fünf Handys und Tablets vor allen anderen Geräten.
- [x] Cast-Geräte heißen in „Top Talker“ nach ihrem Raum, das Ziel in „Portfreigaben“ heißt „Home Assistant“.
- [x] 0 Probleme, 7 Hinweise zum Empfang; die vier Bereiche unter „Enterprise“ stehen.

### Durchgang 1.72.0 an der echten Anlage (2026-12-28, nur angesehen)

- [x] **Alle Tabs von „Experte“ und ganz „Einfach“** am Rechner und in Handy-Breite, Dashboard-Karte, Browser-Konsole und
  HA-Log: alles lädt, keine Fehler im Browser. Gefundene Fehler und unklare Texte behoben (CHANGELOG, `[Unreleased]`).
- [x] **DynDNS-Adressprüfung hinter der FRITZ!Box:** alle Einträge zeigen „ja“.
- [x] **Englische Fassung** mit Beispieldaten durchgesehen (alle Haupttabs, 8 der 15 Enterprise-Tabs), ohne deutsche Reste.

### 1.67.0 an der echten Anlage (2026-12-27, nur angesehen)

- [x] Switch zeigt „hinter LAN3 · abgeleitet“.
- [x] „Einzelheiten“ der Netzwerkdiagnose klappt auf; Messziele und Netze stehen in den Einstellungen.
- [x] Nach dem Neustart entstand kein zweites Backup.
- [x] Fund: „Standardroute vorhanden, WAN (IPv6): nein“ stand in Rosa, obwohl IPv6 dort nicht zutrifft. Jetzt neutral.

### 1.66.0 an der echten Anlage (2026-12-27, nur angesehen)

- [x] Zeile „Verkehr“ in den Port-Details: Werte in beide Richtungen am LAN1 des Gateways.
- [x] Häkchen „Ich kenne dieses Gerät“ steht im Geräteformular (nicht gespeichert).
- [x] Sprung aus der Zeitreise landet im Verlauf der Netzwerkdiagnose.
- [x] Kanalplan: ap3 ist nicht mehr „ungeprüft“, die anderen Router schon; nur an ap3 ist die Funkanalyse an.

### Durchgang an der echten Anlage (2026-12-27, 1.65.0, nur lesend)

- [x] **Handy-Breite:** alle Tabs und Unterseiten im Browser bei 360 px ohne seitlichen Überlauf, auch „Verlauf“ der
  Netzwerkdiagnose und „AP-Vergleich“.
- [x] **Täglicher Backup-Lauf ab 03:30:** an sieben Tagen in Folge bei allen sieben Routern zwischen 03:33 und 04:18.
- [x] **Gleiche Archive werden erkannt:** An Tagen ohne Änderung entsteht keine neue Version.
- [x] **Rest von A12:** Die LED blinkt; die Kabel zu ap4, ap7 und zum Switch zeigen ihre Daten.
- [x] **Rest von AK8:** Nach dem Update erscheint keine Karte für eigene Router. Im DHCP-Browser von Home Assistant
  steht das Gateway mit Hostname, die Access Points nicht (feste Adressen).
- [x] **Clients mit privater MAC:** kein Hersteller, Name „Privat-MAC …“, in Liste und Detailansicht.
- [x] **Gefunden und behoben:** Geräte an Access Points hatten in „Stabilität“ und „Zeitreise“ oft keinen Namen und
  keine IP (20 von 52).
- [x] **Gefunden und behoben:** Nach jedem Neustart von Home Assistant wurden vier Router ein zweites Mal gesichert,
  weil der Tageslauf bei unverändertem Stand nicht als erledigt galt.
- [x] **Gefunden und behoben:** Die Mesh-Verbindung zweier eigener Router stand 25 Tage lang als „WLAN-Client ohne
  IP-Adresse“ da.
- [x] **Gefunden und behoben:** Am Kabel zum Switch lief die Zeile „Herkunft“ aus dem Feld; „Vertrauen“ stand auf
  Englisch.

### 1.73.0 an der echten Anlage (2026-12-28, nur angesehen)

- [x] Seitenleiste heißt „Netzwerk“, „In HA anzeigen“ öffnet das richtige Gerät, auch bei einer umbenannten Entität.
- [x] Haken für die Kanalbreite steht da und ist gesetzt. Tab „WLAN-Nachtruhe“ öffnet sofort (vorher 8 s).
- [x] Fund: Die Zeile „Router-Updates“ in „Einfach“ blieb ohne Zeichen, solange eine Prüfung wartet. Behoben.
- [x] Reihenfolge der Router-Updates bei „Alle“ nutzt die Port-Tabellen (wie „Was wäre, wenn“).

### Als normaler Benutzer im Test-Home-Assistant geprüft (2026-12-28)

Echtes Home Assistant mit einem erfundenen Router, 1200 und 390 px, Benutzer ohne Administratorrechte.

- [x] **Seitenleiste:** Mit der Option „allen Benutzern anzeigen“ steht „Netzwerk“ darin, ohne sie nicht. Beides ohne
  Neustart. Ohne Freigabe antwortet jede Route mit 403.
- [x] **Alle Ansichten,** alle zehn Enterprise-Tabs und „Einfach“: kein Knopf, der nicht erlaubt ist, kein Überlauf, keine
  Anfrage-Schleife. Die Karte „Sicherheit“ ist sichtbar. Achtzehn Routen einzeln geprüft: Schreiben immer 403.
- [x] **Abgelaufene Sitzung:** Hinweis mit „Seite neu laden“, danach keine weitere Anfrage.
- [x] **Zeitreise:** Export als Datei ohne Namen und Adressen, nur für Administratoren. „Client-Verläufe“ ausschalten löscht
  sie in der gespeicherten Datei.
- [x] **Internet-Protokoll** als Datei speichern.
- [x] **Drei Fehler gefunden und behoben:** leerer Tab „WLAN-Nachtruhe“, Links zu Einstellungen, die nur Administratoren
  öffnen dürfen, und „In HA anzeigen“ führte bei keinem Benutzer zum Gerät.

### Aus der Liste „Ideen und Grenzen“ gebaut (2026-12-28)

- [x] Router-Update: Die Liste der verlorenen Dateien nennt keine unveränderten Paketdateien mehr, dafür veränderte. An
  OpenWrt 25.12 in einer virtuellen Maschine geprüft.
- [x] Haken für die Kanalbreite in der automatischen Kanalwahl (docs/wifi-tuning.md).
- [x] Seitenleiste heißt „Netzwerk“ (Home Assistant auf Deutsch) oder „Network“.
- [x] Zeile „Router-Updates“ in „Einfach“ mit Zeichen und Zustand.
- [x] „WAN gesamt“ läuft weiter, wenn der Internet-Anschluss wechselt und zurückkommt.

### Geräte am besten Router (2026-12-28, docs/router-choice.md)

- [x] Lücken an drei Routern geschlossen, mit Ja des Nutzers, nach jedem Schritt nachgemessen (2026-12-28): usteer auf ap4
  neu gestartet (nennt auf 2,4 GHz jetzt die richtigen Nachbarn), usteer auf ap3 nur für das Haupt-WLAN
  eingerichtet (die anderen Router sehen ap3), Haupt-WLAN an ap5 auf 5 GHz nur noch auf Kanal 100. Kein Gerät verloren.

### Sorgenkinder (2026-12-28, docs/trouble-devices.md)

- [x] Zählung ohne Schlafen, Weggehen, Router-Wechsel und Ausfälle, Gründe, Karte in „Einfach“, Abschnitt in „Stabilität“.
  Geprüft mit fünf simulierten Tagen an zwei Routern und im Browser (Rechner, iPad, Handy).
- [ ] An der echten Anlage nach einer Woche ansehen (oben unter „Braucht die echte Anlage“).

### Was wäre, wenn (2026-12-28, docs/router-outage.md)

- [x] Folgen eines Router-Ausfalls in „Einfach“ und „Experte“, sicher und vermutlich getrennt, dazu die beste Reihenfolge.
- [x] Mit drei simulierten Routern in einem Test-Home-Assistant geprüft. Dabei gefunden und behoben: Ein Access Point hinter
  einem anderen galt als dessen Nachbar, wenn beide am selben Port des Hauptrouters zu sehen sind.
- [ ] Nach dem Einspielen ansehen und mit einem echten Neustart vergleichen (oben unter „Braucht die echte Anlage“).

### Hilfe beim Aufstellen (2026-12-28, docs/router-placement.md)

- [x] Tempo und Genauigkeit der Messung an sechs echten Routern geprüft, nur lesend (Zahlen im Dokument).
- [x] Rundgang mit dem Handy, Empfang je Raum, Rat für schwache Räume; Tests mit simulierten Routern.
- [x] Handy ohne MAC-Adresse finden (2026-12-28): Handys zuerst, „Mein Handy suchen“ nach WLAN aus und an; Tests mit
  simulierten Routern.
- [ ] Am echten Handy durchs Haus gehen (oben unter „Braucht den Nutzer“).
- [ ] Grenze −70 dBm für den Platz eines weiteren Routers an einem echten Beispiel prüfen.

### WLAN-Abstimmung (2026-12-27, docs/wifi-tuning.md)

- [x] **Automatische Kanalwahl: erste echte Umstellung** (28.12.2026, 1.69.1 und 1.69.2, über SSH): ap3,
  Gateway, ap4, ap5 und ap2 von 160 auf 80 MHz, je ein Lauf, alle „umgestellt“ nach der ersten Lesung, auch
  auf den Radarkanälen 60, 100 und 116. ap4 stellte der nächtliche Lauf um 03:30 Uhr selbst um. Aus 12
  Überschneidungen wurden 7, alle sieben Router blieben erreichbar, das Mesh ap4–ap6 hielt, Geräte waren nach
  jedem Schritt wieder auf 5 GHz. Zwei Fehler fielen dabei auf und sind behoben (1.69.1 Schreiben über SSH,
  1.69.2 kein automatischer Schritt auf Kanal 149).
- [x] **Router zurückstellen:** Der vorhandene Wartungsmodus gilt jetzt auch hier; kein zweiter Schalter.
- [x] **802.11r/k/v vergleichen:** aus der WLAN-Konfiguration, die jede Abfrage ohnehin liest, ohne neuen Aufruf.
  Beim SSH-Weg fehlen die Angaben.
- [x] **Eigene WLANs erkennen,** auch wenn ein Router seine Adressen nicht meldet: dann zählt der Name.
- [x] **Abstimmung aller Router** als Karte in „Einfach“ und Tab in „Experte“: Schritte mit Klasse,
  Gründen, Reihenfolge und Rückweg (`tests/test_wifi_tune_v1620.py`, im Browser mit Beispieldaten
  geprüft).
- [x] **Automatischer Lauf** gebaut und gegen sieben simulierte Router getestet.
- [x] **Automatische Kanalwahl für echte Router:** Kanal setzen in `api.py`, Schreiber unter der
  Reparatursperre, Schalter für Administratoren (ab Werk aus), nächtlicher Lauf, Pause nach einem
  Fehlschlag (`tests/test_wifi_auto_channel_v1680.py`, im Browser mit Beispieldaten geprüft). Eigener
  Riegel `WIFI_AUTO_RELEASED`, offen mit Zustimmung des Nutzers (2026-12-27).
- [x] **Schmalere 5-GHz-Kanäle in der Automatik (Entscheidung des Nutzers, 2026-12-27):** 160 auf 80 MHz auf
  demselben Kanal, wenn es eine Überschneidung wegnimmt; Schreibweg `htmode`, Warten auf die Radarprüfung,
  Rückweg (`tests/test_wifi_auto_width_v1690.py`, im Browser mit Beispieldaten geprüft).
- [x] **Heutige Kanäle neu bewertet (2026-12-27):** elf Überschneidungen, kein sicherer Schritt; 2,4 GHz am
  Minimum, 5 GHz nur über Radarkanäle oder schmalere Kanäle.
- [x] **Am echten Panel geprüft (1.62.0, 2026-12-27, nur ansehend):** elf Überschneidungen, davon zwei
  vermeidbar; keine Suche gestartet.
- [x] **Kanalbreite, Sendeleistung, Roaming:** Hinweise für eine Fachperson und gemessene
  Überschneidungen (`tests/test_wifi_balance_v1620.py`, im Browser mit Beispieldaten geprüft).

### Installation mit KI-Hilfe (2026-12-27, README)

- [x] **Prompts** für Installation und LLM-Konnektor, Deutsch und Englisch (`tests/test_readme_prompts.py`
  vergleicht die genannten Knöpfe mit den Übersetzungen).
- [x] **Prompt zum Verbinden** steht als Link direkt am Schalter in den Router-Optionen (den Schalter gibt es nur
  dort, nicht im Panel).

### Offen aus den Dashboard-Karten (1.60.0)

- [x] **Geräte ordnen:** Online, Offline, Alle; sortiert nach Name, Zeit, Router, Empfang, in Topologie- und großer
  Karte. Im Browser mit erfundenen Daten geprüft (2026-12-28, Handy- und Rechnerbreite, Deutsch und Englisch).

- [x] **Router-Positionen für alle:** ein Administrator speichert die Anordnung der Topologie, eine eigene Anordnung
  im Browser geht vor. Im Browser mit simulierten Daten geprüft.
- [x] **An der echten Instanz geprüft (1.60.0, 2026-12-27, nur im Browser am Rechner):** beide Karten
  melden sich für das Auswahlfenster an, Suche nach einer MAC ohne Trennzeichen, gleiche Problemzahl
  wie im Panel.
- [x] **Alte Karte aufgeräumt** (2026-12-27): In Home Assistant ist der Eintrag weg, die Datei bleibt auf Wunsch des
  Nutzers liegen; der Vorläufer im Repo ist entfernt.
- [x] **Topologie-Karte an der echten Instanz angesehen** (1.62.0, 2026-12-27, als Bild in Handy- und
  Rechnerbreite; die alte Konfiguration läuft ohne Änderung weiter).
- [x] **Topologie-Karte** `custom:openwrt-topology-card` als dritte Karte fertiggestellt; übernimmt Name und
  Einstellungen der von Hand installierten Karte.
- [x] **Verlauf der Internet-Datenrate** in der großen Karte: Linie und Höchstwert der letzten Stunde, aus den
  Abfragen, die es ohnehin gibt (nach einem Neustart von Home Assistant beginnt er neu).

### Ansichten „Einfach“ und „Experte“ (2026-12-27, docs/panel-views.md)

- [x] **„Einfach“ aufgeräumt** (2026-12-28): offen nur Zustand, Probleme und Geräte, jedes weitere Thema eine
  Zeile zum Aufklappen, Zeilen mit Warnung rücken nach oben. Im Browser mit erfundenen Daten geprüft, Rechner
  und Handy-Breite.
- [x] **Einmalige Frage „Einfach oder Experte?“** für Administratoren ohne gespeicherte Ansicht (2026-12-28).
- [x] **Panel und Dashboard-Karten auf Englisch** (docs/panel-language.md): Sprache aus dem Profil, beide Ansichten,
  auch die Ereignisliste eines Routers und die Sätze des Security Center. Geprüft im Browser mit erfundenen Daten
  und in einem Test-Home-Assistant mit simuliertem Router, Rechner und Handy (2026-12-27).
- [x] **Umschalter und einfache Ansicht** im Panel gebaut.
- [x] **Am echten Panel geprüft (1.60.0 und 1.61.0, 2026-12-27):** Administrator startet mit „Experte“,
  gleiche Problem-, Router- und Gerätezahl in beiden Ansichten, MAC-Suche in anderer Schreibweise. Mit
  1.61.0 alle Tabs geöffnet: keine Fehler der Integration in der Browser-Konsole. „Traffic Analytics“,
  „Zeitreise“ und die WLAN-Funkanalyse sind dort ausgeschaltet, also nur der Hinweis geprüft. Gefunden
  und behoben: „0 dBm“ mit vollem Balken bei Geräten ohne Messwert, fehlendes Symbol im „Vergleich“.
- [x] **Fachbegriffe erklären** beim Antippen, in beiden Ansichten (docs/panel-glossary.md).
- [x] **Fachbegriffe in den Dashboard-Karten:** Beschriftungen in den Einzelheiten sind antippbar.
- [x] **Gäste-WLAN mit QR-Code** in „Einfach“ (docs/guest-wifi.md), mit simulierten Routern geprüft.
- [x] **Wochenbericht** (docs/weekly-report.md): Probleme, neue WLAN-Geräte, Datenmenge, Lücken;
  Benachrichtigung zum Einschalten. Mit Tests und Beispieldaten im Browser geprüft.
- [x] **Wochenbericht an der echten Instanz geprüft (1.61.0, 2026-12-27):** laufende Woche füllt sich,
  Datenmenge gleich dem WAN-Zähler des Gateways. Dabei gefunden und behoben: falsche Begründung für
  Tage vor dem Beginn der Aufzeichnung, Dauer bei Neustarts.

### Internet-Nutzung (2026-12-27, docs/internet-usage.md)

- [x] **Einschätzung „üblich oder mehr als sonst“** mit Rat und Geräten, in „Einfach“ und „Experte“. Mit
  Tests und Beispieldaten im Browser geprüft, auch bei 360 px Breite.
- [x] **Mengen je Client** in Traffic Analytics kommen jetzt aus dem Verlauf (vorher immer „nicht
  verfügbar“).
- [x] **Am echten Panel angesehen (1.62.0, 2026-12-27):** Tagesmenge plausibel, Anzeige „wird gelernt“.
- [x] **Ereignis und Blueprint** bei „mehr als sonst“; ohne Automation keine Meldung.

### Hersteller bei Geräten ohne Namen (2026-12-27)

- [x] **Vollständige IEEE-Liste,** lokal nachgeschlagen, in Panel, Karten, Wochenbericht und Ereignis;
  private Adressen sind gekennzeichnet.
- [x] **Am echten Panel gesehen (1.62.0, 2026-12-27):** Hersteller in der Geräteliste.

### Hinweis auf neue OpenWrt-Versionen (2026-12-27, docs/openwrt-release-check.md)

- [x] **Update-Entität je Router, Reparaturhinweis und Schalter** gebaut, nur Anzeige.
- [x] **An der echten Instanz geprüft (1.61.0, 2026-12-27):** sechs Router mit neuerer Version, ein
  Snapshot-Router „unbekannt“ mit `reason: snapshot`, genau ein Reparaturhinweis für alle.
- [x] **Kein neuer Abruf nach einem Neustart** (1.62.0, 2026-12-27): `checked_at` blieb unverändert.
- [x] **Anzeige im Panel:** Karte „Router-Updates“ in „Einfach“ und Tab „Updates“ in „Experte“ nennen die laufende und die
  neue Version (seit 1.65.0).

### DHCP für alle Router (2026-12-28, docs/dhcp.md)

- [x] Übersicht, Warnungen und Ändern mit Vorschau, Sicherung und Rückweg auf dem Router, Karte und Tab. Geprüft mit simulierten
  Routern (`tests/test_dhcp_model.py`, `tests/test_dhcp_engine.py`), auf OpenWrt 25.12.7 in einer virtuellen Maschine
  (`scripts/openwrt_vm_dhcp_test.py`) und im Browser (Rechner, iPad, Handy). Gesperrt mit `DHCP_CHANGES_RELEASED = False`.
- [x] An die Liste „Änderungen“ angeschlossen: feste Adressen und Adressvergabe mit Name, Rückweg über dieselben Prüfungen.

### WLAN-Passwort auf allen Routern (2026-12-28, docs/wifi-password.md)

- [x] Eine Eingabe für alle Router mit Rückweg auf jedem Router, Liste der fehlenden Geräte, Karte und Tab.
  Geprüft mit simulierten Routern (`tests/test_wifi_password.py`), auf OpenWrt in einer virtuellen Maschine
  (`scripts/openwrt_vm_wifi_password_test.py`) und im Browser mit Beispieldaten. Freigeschaltet am 28.12.2026
  (`wifi_pass_engine.WIFI_PASSWORD_RELEASED`).
- [x] Jetziges Passwort auf Wunsch anzeigen, auch wenn die Router verschiedene haben, und beim gleichen Passwort warnen
  (28.12.2026, Wunsch des Nutzers). Geprüft mit simulierten Routern und im Browser mit Beispieldaten.

### Router ersetzen (2026-12-28, docs/replace-router.md)

- [x] Ein neuer Router übernimmt die Aufgaben eines kaputten, auch als anderes Modell: Vorschau, Startdatei, Umstellen mit
  Rückweg auf dem Router, Zurücknehmen. Karte in „Einfach“, Tab in „Experte“. Gesperrt mit
  `replace_engine.REPLACE_RELEASED = False`; die Vorschau geht. Geprüft mit simulierten Routern
  (`tests/test_replace_router.py`, `tests/test_replace_model.py`), auf OpenWrt in einer virtuellen Maschine
  (`scripts/openwrt_vm_replace_test.py`) und im Browser mit Beispieldaten (Rechner, iPad, Handy).
- [x] Der ganze Weg mit echtem Home Assistant und OpenWrt in einer virtuellen Maschine (2026-12-28): Router einrichten, sichern,
  ausfallen lassen, Startdatei, umstellen, zurücknehmen, abschließen, neuer Router als eigener Eintrag, Home Assistant fällt mitten
  im Umstellen aus. Dabei gefunden und behoben: War der einzige Router kaputt, fehlten nach einem Neustart von Home Assistant
  die OpenWrt-Seite und die Sicherung.

### Router-Updates per Klick (2026-12-27, docs/firmware-update.md)

- [x] Ablauf für einen oder alle Router, Backup vorher (abwählbar), Hauptrouter zuletzt, Halt beim ersten
  Fehler, Karte in „Einfach“ und Tab „Updates“ in „Experte“. Gesperrt mit `FIRMWARE_RELEASED = False`.
- [x] Karte „Router-Updates“ mit Sperrhinweis an der echten Anlage angesehen (1.65.0).
- [x] Mit simulierten Routern geprüft (`tests/test_firmware_update.py`) und ein echtes Update von 25.12.6
  auf 25.12.7 in einer virtuellen Maschine (`scripts/openwrt_vm_firmware_test.py`).
- [x] Riegel für genau einen Router geöffnet (`FIRMWARE_TRIAL`), nur mit Backup, mit simulierten Routern geprüft.
- [x] Gerät mit zu wenig Arbeitsspeicher: Die Karte sagt, warum es per Klick nicht geht, statt „noch nicht freigegeben“.
- [x] „owut“ auf Knopfdruck nachinstallieren, geprüft mit simulierten Routern und in der virtuellen Maschine.
- [x] **Erster echter Router** (2026-12-27, Cudy WR3000 v1, 25.12.1 auf 25.12.7): „owut“ per Knopf installiert, Backup,
  Update und Neustart in 2 min 38 s. Pakete, WLAN-Schalter, Dienste und LLDP danach in Ordnung
  (docs/firmware-update.md, „Vor der Freigabe“).
- [x] **Zweiter echter Router, anderes Modell** (2026-12-28 Ortszeit, AVM FRITZ!Repeater 3000, 25.12.6 auf 25.12.7): Backup,
  Update und Neustart in 3 min 43 s. Pakete, alle WLAN-Netze und Dienste danach in Ordnung, 5 GHz nach der
  Radar-Wartezeit.
- [x] **Hauptrouter, Router mit Mesh-Nachbar und Router mit weiteren am Kabel** (2026-12-28, Cudy WR3000 v1, 25.12.1 auf
  25.12.7): alle drei gelungen, „owut“ jeweils per Knopf, Dienste und WLAN danach in Ordnung, der Mesh-Nachbar kam von
  selbst zurück (docs/firmware-update.md, „Vor der Freigabe“).
- [x] **Gerät mit 64 MB Arbeitsspeicher, nur per Mesh angebunden** (2026-12-28, AVM FRITZ!WLAN Repeater 1750E, 25.12.2 auf
  25.12.7): kam ohne Kabel von selbst zurück. Autostart eines eigenen Dienstes vorher in `/etc/sysupgrade.conf` eingetragen.
- [x] VM-Test zum veränderten Image zuverlässiger: prüft, dass die Änderung wirklich in der Datei steht, und liest eine
  unvollständige Antwort noch einmal. Keine Lücke im Ablauf gefunden, 18 von 18 veränderten Images abgelehnt.

### Prüfung vor Home-Assistant-Updates (2026-12-27, docs/ha-update-check.md)

- [x] **ha-compat gegen stabile Version und Beta,** mit Prüfung aller importierten Namen und Liste
  veralteter Funktionen. Rot und Issue auch, wenn schon die Installation scheitert (am 2026-12-07 und
  2026-12-21 blieb das ohne Meldung). 2026.12.3 lokal geprüft: keine fehlenden Namen.
- [x] **Tests ohne Wörterbuch-Zugriff auf `DeviceInfo`** (endet mit Home Assistant 2027.12); der Code
  der Integration nutzt ihn nicht.

### Startassistent für neue Router (docs/setup-guide.md)

- [x] **Router ohne Passwort erkennen und im Dialog eines vergeben** (2026-12-28): Meldung nach der Anmeldung,
  drei Wege, Regeln für das neue Passwort, Nachprüfung am Router. Mit simulierten Routern
  (`tests/test_setup_guide.py`) und im Test-Home-Assistant im Browser durchgespielt.
- [x] **Letzter Schritt kürzer:** Empfehlung zuerst, Liste der Funktionen darunter (2026-12-28).
- [x] **Geführte Einrichtung** mit Adressprüfung, Fehlerhilfe und ausdrücklicher Zustimmung vor dem
  Schreiben der Rechte-Datei; mit simulierten Routern und einem Test-Home-Assistant geprüft.

### Notfallblatt (2026-12-28, docs/emergency-sheet.md)

- [x] **Blatt zum Ausdrucken in „Einfach“,** mit Orten und Telefonnummern, die ein Administrator einträgt; deutsch und
  englisch. Druckansicht in Chromium für Computer, iPad und Handy geprüft, auch in einem Test-Home-Assistant mit
  simuliertem Router.
- [ ] Vom echten iPad und Handy drucken, auch aus der App (oben unter „Braucht den Nutzer“).

### Netz-Ampel (2026-12-28, docs/network-light.md)

- [x] **Sensor und Blueprint** gebaut; mit Tests, im echten Home-Assistant-Kern und in einem Test-Home-Assistant mit zwei
  simulierten Routern durchgespielt (kurzer Aussetzer, Internet weg, Router aus, WAN getrennt).
- [ ] **An einer echten Lampe** (steht oben unter „Offen“).

### „Mein Internet geht nicht“ (2026-12-28, docs/internet-help.md)

- [x] **Knopf in „Einfach“** mit einem Satz zur Ursache, Rat und den geprüften Schritten; deutsch und englisch,
  im Browser (Computer, Handy) und in einem Test-Home-Assistant mit simuliertem Router durchgespielt, die
  Namensauflösung gegen ein echtes dnsmasq.
- [ ] **An der echten Anlage prüfen** (steht oben unter „Offen“).

### Internet-Protokoll (2026-12-27, docs/internet-log.md)

- [x] **Aufzeichnung, Ansicht und Dateien (HTML, CSV)** gebaut, ohne zusätzliche Router-Abfrage.
- [x] **An der echten Anlage geprüft (1.61.0, 2026-12-27):** beide Ansichten zeigen nach wenigen Minuten
  eine Messung.
- [x] **Antwortzeit und Prüfungen ohne Antwort** im Internet-Protokoll, bis 400 Tage.

### Offen aus der Fehlersuche 2026-12-27

- [x] **Schnittstellen-Raten:** Zeitmessung je Schnittstelle und Zähler mit monotoner Uhr,
  Mindestabstand 5 s. Manuelles Aktualisieren verfälscht die Rate nicht mehr.
- [x] **`_wifi_method = "none"`:** WLAN wird mit wachsendem Abstand (55 s bis 1 h) neu gesucht; „SSH-Fallback
  aktiv“ meldet die Integration beim WLAN nur noch, wenn SSH wirklich Daten geliefert hat.
- [x] **Diensterkennung:** bestätigt und behoben. Dienste werden neu gesucht, Schalter und Knöpfe erscheinen
  ohne Neuladen.
- [x] **RAM-/CPU-Alarme im Panel auch für Access Points.**
- [x] **Abwesenheits-Verzögerung einstellbar:** Option `away_delay`, 120 bis 3600 s.
- [x] **Optionen in Abschnitte geteilt,** ohne technische Namen in Klammern. Gespeichert wird wie bisher.
- [x] **Router-Optionen in Alltagssprache:** je Feld ein kurzer Text mit Empfehlung, getrennt nach „nur dieser
  Router“ und „für alle Router“, Einzelheiten in `docs/router-options.md`. Mit der Reparatur „… wird über
  SSH abgefragt“ in einem Test-Home-Assistant (2026.12.3, simulierter Router) im Browser geprüft.
- [x] **`docs/router-options.md` auf Englisch:** entfällt. Der Dialog zeigt dieselben Texte schon auf Englisch.
- [x] **Fertige Blueprints:** neues unbekanntes Gerät, Internet weg, Router nicht erreichbar.

### Offen aus der Panel-Durchsicht 2026-12-27

- [x] **Tabs am echten Panel (1.59.14) angesehen,** Funde behoben (1.59.15).
  Kanalplan im Panel bestätigt: 11 Konflikte, 2 vermeidbar, 9 unvermeidbar; „ungeprüft“ einmal je
  Vorschlag; WiFi-Status „Aus“. „Bereit“ ist nicht zu sehen, solange die Funkanalyse aus ist.
- [x] **Am echten Panel geprüft (2026-12-27, 1.59.15):** Namen im Tab „Geräte“, Filter und Lease-Zeit
  der Clients, Risiko „Niedrig“ im Configuration Manager bei unveränderter Konfiguration.
- [x] **„Ansicht anpassen“** zeigt die ganze Topologie (am Mock und mit 1.64.0 an der echten Anlage geprüft; am Handy bis zur kleinsten
  noch erkennbaren Größe).
- [x] **Beschriftung der Kante „LAN1“** steht am Port statt hinter der Switch-Karte.
- [x] **Router-Kürzel statt Namen:** überall im Panel stehen jetzt die Namen; gespeichert werden weiter Kürzel.

### Offen aus 1.59.14 (Problemzahl, Self-Healing-Anzeige, Wartung im Audit)

- [x] **An der echten Instanz geprüft (2026-12-27):** Statusleiste, Seitenleiste, Fußzeile und Tab
  „Alarme“ zeigen dieselbe Zahl.
- [x] **Mock und echtes Datenformat abgeglichen:** Switch und Self-Healing nutzen schon Beispiele aus echten Antworten.
  Neu: ein Gateway-Beispiel aus echter Abfrage (`tests/test_panel_gateway_fixture.py`), gegen das Panel und Mock geprüft
  werden. Keine Abweichung gefunden.

### Offen aus früheren Arbeitssitzungen (übernommen 2026-12-27)

- [x] **Reste aus 1.59.10 (Self-Healing-Tab, nur bei offenem Riegel sichtbar):** Der Grund einer
  abgelehnten Vorabprüfung bleibt auch bei gefilterter Liste sichtbar (dann oben im Tab). Nie gesendete
  Anfragen heißen „Nicht gesendet“, deutsch und englisch.
- [x] **Netzwerkdiagnose füllt ihre Kette selbst** (2026-12-28): Hauptrouter, WAN, Internet und DNS prüft Home
  Assistant ohne Messziele, graue Punkte nennen den Grund. Mit simulierten Routern im Browser geprüft.
- [x] **Netzwerkdiagnose: „DNS-Antwortzeit“:** die Übersicht sagt jetzt, dass dafür ein Ziel der Art „DNS“ nötig
  ist. Ein Ziel einzutragen bleibt eine Entscheidung des Nutzers.
- [x] **Drei alte Knöpfe „Updates installieren“ in HA gelöscht** (2026-12-27, mit OK des Nutzers). Die
  Integration legt sie seit 1.39.0 nicht mehr an; vorher keine Verweise in Automationen, Skripten und
  Dashboards gefunden, danach in der Registry nicht mehr vorhanden.
- [x] **Zeitreise mit Client-Verläufen eingeschaltet** (1.62.0, 2026-12-27, auf Wunsch des Nutzers, an
  allen Einträgen); sie zeichnet auf, drei der vier Ansichten am echten Panel angesehen, „Zustand“ noch
  offen.
- [x] **Master-Router eingeschaltet** (1.62.0, 2026-12-27, auf Wunsch des Nutzers): fünf Router folgen.
  Beim Einschalten wurde nichts geschaltet.
- [x] **Zeitreise: falscher Zeitpunkt nach dem Wiedereinschalten** behoben: Änderungen aus der Zeit ohne
  Aufzeichnung bekommen keinen Eintrag mehr. Schon gespeicherte falsche Einträge bleiben, bis sie nach
  14 Tagen herausfallen.
- [x] **Switch:** Belegung von Port 6 geklärt (2026-12-27, nur lesend).
- [x] **Topologie-Karte:** „Meiste Daten (WLAN)“ zeigt lange Namen ganz, sie werden umgebrochen (geprüft im
  Test-Home-Assistant und mit 1.64.0 an der echten Anlage).

### Offen aus 1.59.12 (Kanalplan: Mesh, vermeidbar/unvermeidbar, Vorschlag)

- [x] **Erlaubte Kanäle je Funk angebunden:** der Kanalplan nutzt die Kanalliste der WLAN-Funkanalyse, passend zur
  Kanalbreite; ohne Liste bleibt der Vorschlag „ungeprüft“. Nicht an echten Routern geprüft.
- [x] **Nach dem Update an der echten Instanz geprüft (1.59.12):** Mesh-Paar ap4/ap6 weg, Panel
  stimmig; Reparaturmeldung (Zahl 2, Liste 7), Sensor-Felder (4/7) und Log („2 conflict(s)“)
  widersprachen sich – behoben in 1.59.13.

### Offen aus 1.59.13 (Kanalplan: eine Aussage für alle Stellen)

- [x] **Nach dem Update an der echten Instanz geprüft (2026-12-21, nur lesend):**
  Reparaturmeldung, Sensor-Attribute und Log nennen dieselben Zahlen (11 / 2 / 9), siehe
  `docs/plans/2026-12-21-update-1.59.13-pruefung.md`.
- [x] **Rest im Panel angesehen (2026-12-27, 1.59.14):** 11 Konflikte, 2 vermeidbar, 9 unvermeidbar;
  „ungeprüft“ einmal je Vorschlag; WiFi-Status „Aus“.
- [x] **ha-compat angesehen:** Lauf vom 2026-12-27 auf main grün (von Hand gestartet).

### Offen aus der Feldprüfung 2026-12-21 (1.59.11 bis 1.59.13)

- [x] **Funkanalyse an ap3 eingeschaltet** (2026-12-27, mit Ja des Nutzers): Auslastung und erlaubte Kanäle,
  Abstand 10, ohne die zwei teureren Abfragen.
- [x] **Panel-Zählung vereinheitlichen:** Oben standen „4 Probleme“, im Tab „Alarme“ dagegen
  „11 Probleme“. Oben zählten nur die Regel-Alarme, im Tab zusätzlich jedes Gerät mit
  Warnstatus, auch wenn es schon einen Alarm hatte (4 + 7). Jetzt eine Zählung für
  Statusleiste, Seitenleiste, Fußzeile und Tab: ein Problem = eine Zeile im Tab, dasselbe
  Gerät nicht doppelt (hier 7). Hinweise („Möglicher Router/Repeater“) zählen nicht mit.
- [x] **Switch-Tests stabil machen:** Tests in `tests/test_switch_entities.py` fielen lokal unter
  Last sporadisch aus. Ursache war nicht das Zeitlimit von 0,3 s, sondern eine volle
  Speicherbereinigung (GC-Generation 2) mitten im Warten auf die Antwort des simulierten
  Switches: Der GC-Schutz in `tests/conftest.py` erkannte die drei Module, die
  `switch_hass_kit` ohne `tests.` importieren, nicht. Behoben im Testgerüst, Regressionstest
  `tests/test_conftest_gc_guard.py`.

### Offen aus der Self-Healing-Automatik (docs/self-healing.md, Abschnitt 19)

- [x] **Entscheidung des Nutzers über den Riegel (B3.4):** am 2026-12-27 zugestimmt, mit freier Wahl von
  Zeitpunkt und Weg. Umgesetzt als Freigabe je Router (`HEAL_TRIAL`), zuerst nur ap5. Die Riegel für alle
  bleiben zu.
- [x] **Probelauf auswerten:** am 2026-12-27 gelesen, noch leer (läuft erst seit diesem Tag, keine passende
  Störung). Er läuft auf den nicht freigegebenen Routern weiter. (Self-Healing-Automatik)
- [x] **Automatik an ap5 eingeschaltet** (2026-12-28, 00:11 UTC, nach dem OpenWrt-Update). Erste Nacht ruhig: dnsmasq
  läuft, keine Reparatur, keine Sperre; die Einstellung hat mehrere Neustarts von Home Assistant überstanden.
- [x] **Eine Wahl für alle Router** in „Einfach“ und „Experte“, Automatik und Probelauf gebaut, mit
  simulierten Routern und im Browser geprüft, beide Riegel zu.
- [x] **Am echten Panel angesehen (1.62.0, 2026-12-27):** Karte „Selbstheilung“ in „Einfach“, Abschnitt
  „Automatik“ in „Experte“, beide neuen Stufen gesperrt, alle Router auf „Nur zuschauen“.
- [x] **Ein durchgehender Test** vom Router-Modell über die Polls bis zum automatischen Neustart und zur
  Nachprüfung (`tests/test_heal_auto_live.py`), dazu: hilft der Neustart nicht, folgt kein zweiter; im
  ausgelieferten Zustand wird nichts geschrieben.

### Offen aus der Self-Healing-Abnahme vom 2026-12-22 (ap5)

Ergebnis: `docs/plans/2026-12-21-pruefliste-1.59.10-abnahme.md`, „Nachtrag: Ergebnis Teil B“.

- [x] **Gegenprobe Long-Lived-Token (B1.6):** 2026-12-27 in einem echten Home Assistant mit
  simulierten Routern und offenem Riegel. Alle zehn schreibenden Aufrufe mit dem Token eines
  Administrators: 403 `token_type_not_allowed`.
- [x] **Gegenprobe Nicht-Admin (B1.7):** ebenso. Alle zehn Aufrufe: 403 `authorization_denied`, im
  Browser keine Bedienelemente.
- [x] **Gegenprobe Wartungssperre im Modus „Freigabe“ (B1.11):** ebenso. Vorabprüfung abgewiesen mit
  `in_maintenance`, kein schreibender Aufruf am Router.
- [x] **Störung kurz unsichtbar nach abgewiesener Vorabprüfung:** Self-Healing sieht jetzt sofort wieder
  nach, statt erst beim nächsten Takt (`_end_preflight`). Nur mit simulierten Routern getestet.
- [x] **`audit_refs` im Datensatz ist leer:** bleibt so. Die Logbuch-Einträge nennen die `action_id`, der Weg
  führt also vom Logbuch zum Datensatz. Das Feld bleibt nur wegen gespeicherter Datensätze.
- [x] **`preflight_blocking` am Gateway** nennt den unbekannten Fakt `service_dependant_routers` nicht: so
  gewollt. Das Feld listet nur sperrende Prüfungen; der Fakt steht mit Grund daneben unter `facts`.

### Offen aus 1.59.9 (Self-Healing „Freigeben …“ für wartende Neustarts)

- [x] **Am echten Panel prüfen (nur mit Freigabe des Nutzers, Riegel nur in der Testinstanz
  offen):** Ein `service.restart`-Eintrag in „wartet auf Freigabe“ zeigt „Freigeben …“, sofern
  nichts sperrt; `GET selfhealing/v1/plans?action_id=<id>` liefert genau einen Plan mit
  `action_type: service.restart`. Belegt am 2026-12-22 an ap5 (Prüfliste, B1.4).
- [x] **Tab: „Was würde blockieren“ bei einem wartenden Neustart (Review 1.59.9, P2).** Der Plan
  eines `service.restart` in „wartet auf Freigabe“ trägt in `blockers` immer `not_in_planning`
  und `nothing_executable` (Zustand außerhalb `_CLOSABLE`, `plan_for` nie ausführbar), oft auch
  `insufficient_evidence_sources`. Sie stehen nicht in `blocked_by` und sperren die Freigabe
  nicht, der Block „Was würde blockieren“ zeigt sie aber neben „Freigeben …“ (dazu
  „Ausführbar: nein“). Vorschlag: für Datensätze außerhalb der Planung dort nur `blocked_by`
  zeigen (API bleibt gleich; Bundle und `_PANEL_VERSION` neu). **Umgesetzt** wie vorgeschlagen;
  „Ausführbar: nein“ entfällt dort ebenfalls.
- [x] **Tab: laufende Nachprüfung verständlich anzeigen.** Während `verifying` zeigt der Tab
  `verification` mit `before {}`, `after {}`, `checks []` – das sieht aus wie „keine Messung“
  (Abnahme 2026-12-08, Lauf 4, ap5). Kein Logikfehler: Die Vorher-Messung steht in
  `action.verify.before` (geschrieben vor dem Router-Aufruf, `heal_engine.py` `_async_execute`,
  Schritt `intent_written`); `verification` wird erst beim Endurteil geschrieben
  (`_verified_changes`, „not final yet: nothing is written“). Geurteilt wird frühestens nach
  `VERIFY_SETTLE_S` (600 s) und mit dem Takt (`TICK_S` 300 s); ein behobener Vorfall zählt erst
  nach `VERIFY_CLEAR_HOLD_S` (300 s). Vorschlag: bei `verifying` „Nachprüfung läuft, Urteil
  frühestens …“ plus `verify.started_at` und „Vorher-Messung vorhanden: ja/nein“ aus
  `verify.before` statt leerer Messwerte. Live bestätigt: Der Eintrag aus Lauf 4 endete nach
  rund 33 min mit `verified_repaired_by_action`, `before`/`after` danach gefüllt. **Umgesetzt.**
  Das „frühestens“ zählt ab dem Verlaufseintrag (Wanduhr), weil `verify.started_at` auf der
  Sicherheitsuhr steht, die nach Ausfallzeiten von HA nachgehen kann; weicht sie ab, steht sie
  daneben.

### Offen aus 1.59.8 (Self-Healing Info-Vorfälle am Uplink #154)

- [x] **An der echten Instanz geprüft (Teil A, A6 und A9):** Der offene Info-Vorfall an ap2 zählt
  bei ap3 als ignoriert; Riegel zu.

### Offen aus 1.59.7 (ap5/ap6 im NI-Baum #152)

- [x] **An der echten Instanz geprüft (Teil A, A1, A6, A8, A9):** Route `selfhealing/v1/facts`:
  `routers_without_place` = 0; ap5 unter ap2 mit beobachteter Kante; ap6 unter ap4 mit
  Mesh-Kante (`link` = `mesh`); Häkchen-Liste bei ap3 ohne ap5. Log ohne Fehler der neuen
  Mesh-Abfrage, Self-Healing weiter „Beobachten“.
- [x] **Switch-Port-Belegung für den NI-Baum:** nicht nötig. Den genannten Fall (AP ohne LLDP hinter einem anderen AP)
  löst seit 1.59.7 die MAC-Tabelle des vorderen APs. Die Tabelle des Switches zeigt nur, dass zwei Router am selben
  Port hängen, nicht, welcher vorne liegt (docs/network-intelligence.md, „Limits“).

### Offen aus dem Fix „Info-Vorfälle am Uplink“ (Self-Healing, PR #154)

- [x] **Sicherheitsfunde zu einem einzelnen Client** sperren weiter an allen Routern. Entschieden am
  2026-12-27 für die vorsichtigere Variante, Begründung in `docs/self-healing.md` 12.3.

### LLM-Konnektor: Aktionen und Bilder

- [x] **Aktionen über eine zweite Adresse,** eigener Schalter, ab Werk aus (`tests/test_llm_actions.py`; am 2026-12-27 über
  den echten MCP-Server eines Test-Home-Assistant mit simuliertem Router ausgeführt).
- [x] **Mit einem echten KI-Programm verbunden** (2026-12-27, claude.ai an der echten Instanz): alle acht lesenden Werkzeuge
  antworten, keine MAC- oder IPv6-Adresse und kein Passwort in den Antworten. Dabei gefunden und behoben: falsche 0
  bei den Geräten je WLAN-Netz, „firewall“ als gestoppt, `truncated` bei erreichter Höchstzahl.
- [x] **Panel als Dashboard-Karte** für Bildschirmfotos (`custom:openwrt-panel-card`). Am 2026-12-27 am echten Home
  Assistant mit der Screenshot-App aufgenommen: acht Ansichten, eine davon in Handy-Breite.
- [x] **Erstes Schalten am echten Router** (2026-12-28, 1.69.2, über claude.ai): ein leeres WLAN an einem Access Point aus und
  wieder an, beides vom nächsten Abruf bestätigt, die übrigen Netze blieben an. Neu-Abfragen, Netzwerkdiagnose und die
  Rückfrage vor dem Ausschalten liefen ebenfalls fehlerfrei. Dabei gefunden und behoben: Aktionen fehlten im
  Audit-Log des Routers, „neu abfragen“ meldete kurz nach einem anderen Abruf alte Daten als fertig.
  Mit 1.70.0 am selben Tag nachgeprüft: zwei Abfragen im Abstand von 3 Sekunden lieferten beide neue Daten, beide
  Einträge stehen in der Diagnose des Routers.
- [x] **Anmeldung nach einem Neustart** bei nur einem Router (im selben Test gefunden und behoben).

### Offen aus 1.59.6 (LLM-Konnektor #149, NI-Router-Adressen #150)

- [x] **Nach dem Update auf 1.59.6 an der echten Instanz prüfen** (erledigt 2026-12-07, Baum wie erwartet, keine neuen Vorfälle): Route
  `selfhealing/v1/facts` als Admin: `topology.routers_without_place` = 1 (der Mesh-AP); der AP
  hinter dem ersten Dumb-AP mit `in_topology true`, Elternteil dieser AP, Kante beobachtet,
  Tiefe 2, `dependants_sure false`, `dependants_unconfirmed` mit den abgeleitet bzw. gar nicht
  eingehängten Routern. Diagnose-Block `intelligence.topology` mit allen APs. Self-Healing
  weiter überall „Beobachten“, Schreib-Routen 403. Neue NI-Meldungen und Vorfälle nach dem
  Update sichten (erwartet, siehe CHANGELOG „Nach dem Update“), `binding_changed`-Häufigkeit
  beobachten.

### Offen aus 1.59.5 (Self-Healing-Nachbarn #146, NI-Topologie #147)

- [x] **An der echten Instanz geprüft** (Teil A, A6, A8, A10, A19):
  Router-Baum in der Diagnose (`intelligence.topology`), APs hinter einem AP mit Platz,
  Route `selfhealing/v1/facts` als Admin, Self-Healing weiter überall „Beobachten“,
  Schreib-Routen 403.

#### NI-Topologie: LLDP hinter abgeleiteter Kante (PR #147)

- [x] **Ableitung aus der FDB auch ohne ARP:** gibt es seit 1.59.7 (`net_rules.fleet_trunk_maps`: eigene MACs der
  Router und die ARP-Tabellen aller Router; `tests/test_ni_fleet_trunk_v1597.py`).
- [x] **Audit für die (Flotten-)Wartung:** Setzen und Beenden der Wartung über
      `intelligence/settings` (`OpenWrtIntelSettingsView.post`) schreibt jetzt einen Eintrag ins
      Audit (`net_audit.py`): wer, wann, `scope: fleet`, Dauer. Die Wartung eines einzelnen
      Routers läuft nicht über diese Route, sondern über seinen Schalter (ohne Audit-Eintrag).
- [x] **Flottenwartung im Diagnose-Download:** der Block `intelligence` zeigt neben der Wartung
      des Routers (`maintenance`) auch die der Flotte (`maintenance_fleet`,
      `maintenance_fleet_until`).
- [x] **Router ohne Platz zählt bei keinem Elternteil:** `behind` bzw. `dependants` des echten
      Elternteils und aller Router darüber wäre dann zu niedrig. Gelöst (Fix nach 1.59.5):
      `Topology.unsure_of` nennt jeden Router ohne Platz oder mit abgeleiteter Kante auf dem Weg
      nach oben; Self-Healing liest `dependants` dann als Mindestwert, Risiko mindestens MEDIUM,
      Häkchen je Router beim Namen (docs/self-healing.md 18.12).
- [x] **ap5 (FRITZ!Repeater) richtig einhängen über flottenweiten ARP/FDB-Abgleich:** ap5 hängt
      abgeleitet unter dem Gateway, eine Ebene zu hoch. Beleg am echten Netz: die Bridge-FDB von
      ap2 zeigt ap5s MAC (aus der ARP-Tabelle des Gateways) an ap2 `lan2`; ap2s Trunk-Map kennt
      ap5 nur nicht, weil ap5 nicht in ap2s ARP steht. Idee: Trunk-Maps aus der eigenen FDB und
      den ARP-Tabellen der ganzen Flotte ergänzen (MAC → Router), dann greift die vorhandene
      Ableitung. Danach fällt ap5 bei ap3/ap2 aus der Häkchen-Liste (18.12), sofern die Kante
      beobachtet oder sonst gesichert ist. Modell: `tests/fleet_real_net_case.py`.
      Erledigt (nach 1.59.6, `fleet_trunk_maps`): ap2s Trunk-Map kennt ap5 an `lan2`; mit ap5s
      LLDP von ap2 auf seinem Weg nach oben ist die Kante beobachtet, ap5 fällt bei ap3/ap2 aus
      der Häkchen-Liste. An der echten Instanz bestätigt (Teil A, A8 und A9).
- [x] **ap6 (802.11s-Mesh) einhängen:** ap6 hängt per Mesh an ap4, keine Seite zeigt das in LLDP
      oder FDB (ap6 hat eine leere Bridge-FDB), daher ohne Platz. Idee: Mesh-Peers aus
      `iwinfo`/`iw dev mesh0 station dump` (MAC des Peers → Router über `collect_own_macs`) als
      eigene beobachtete Kantenart. Bis dahin steht ap6 bei jedem Router auf der Häkchen-Liste
      (18.12). Erledigt (nach 1.59.6, `api.get_mesh_peers`, Kante `mesh`): ap6 hängt beobachtet
      an ap4, `routers_without_place` = 0. **Rest:** ap6 bleibt bei ap2/ap3 auf der Häkchen-Liste,
      solange ap4 selbst nur abgeleitet am Gateway hängt (kein LLDP zwischen Gateway und ap4).
      An der echten Instanz bestätigt (Teil A, A8 und A9).

#### Self-Healing: abgeschaltete oder stumme Router-Einträge (PR #146)

### Offen aus 1.59.4 (Vorher/Nachher und Schlaf-Erkennung #144, Self-Healing C2-I #143)

- [x] **An der echten Instanz geprüft** (Teil A, A6, A16, A19): Vorher/Nachher ohne massenhaft
  falsche „weg“-Einträge, Ereignis-Sensoren „· schläft“, Lücken „nicht beobachtet“, Self-Healing
  weiter überall „Beobachten“, Schreib-Routen 403.

#### Self-Healing C2-I (PR #143)

- [x] Hinweis im Freigabe-Dialog: Nutzt laut Leases kein Client den Dienst, nennt der Dialog unter „Nicht
  sichtbar“ die Geräte, in denen der Router von Hand als DNS-Server eingetragen ist.
- [x] Drift-Zweig `drift_in_service_area` in `MemoryFactsProvider.collect` hat einen eigenen Test.

#### Vorher/Nachher, schlafende Geräte, nicht beobachtet (PR #144)

- [x] **Hysterese für die automatische Schlaf-Erkennung** (`SLEEP_KEEP_*`).
- [x] **Vorher/Nachher nach Roaming:** im Vergleich mit „Jetzt“ steht der neue Router statt „weg“. Zwei gespeicherte
  Zeitpunkte kennen weiter nur das Gateway.
- [x] **CompareView-Verdrahtung** hat einen Test.

### Offen aus 1.59.3 (Switch-Kante #139, Self-Healing C2-G #138 und C2-H #141, Testumgebung #140)

- [x] **Switch-Kante, P3 aus dem Review von #139:** Fehlt beim eingetragenen Switch-Port der Gateway-Port,
  ergänzt ihn die Ableitung aus beiden MAC-Tabellen; bei Gleichstand zweier Switches steht
  „Reihenfolge unklar“ im Hinweis. Ein Switch, der die Adresse des anderen selbst lernt, gilt als vorderer.
- [x] **An der echten Instanz geprüft** (Teil A, A6, A11, A19):
  Switch-Kante Gateway → Switch abgeleitet, Self-Healing-Tab ohne Bedienelemente, alle Router
  „Beobachten“, Schreib-Routen 403.
- [x] **HACS bietet neue Versionen nicht rechtzeitig an.** Kein Fehler im Repo gefunden (Releases und Tags
  sind vollständig). HACS prüft in eigenen Abständen; Weg über „Informationen aktualisieren“ steht in
  INSTALL.md.
- [x] **Vorprüfung vor dem Update: „Drucker unavailable“** gilt als unbekannt und sperrt, bis ein Mensch
  „kein Druck“ bestätigt. Regel in `docs/ha-update-check.md`; im Repo und in den Automationen der
  Anlage gibt es keine Prüfung, die das anders macht (2026-12-27).
- [x] **Test mit Zeitgrenze:** `test_wide_dict` misst jetzt die Rechenzeit des Threads statt der Uhr.

### Offen aus 1.59.2 (Topologie #136, Self-Healing C2-D1/D2/E und Riegel)

- [x] **Topologie: zwei nur per Mesh angebundene Router, die sich gegenseitig sehen** – einer
  bekommt keinen Eltern-Router. Panel arbeitet in Kreisfällen global nach Rang, das Backend
  pro Router (P3 aus dem Review von #136). (1.59.2 (Topologie #136, Self-Healing C2-D1/D2/E und Riegel)) Gebaut: Ein Router unterhalb weicht auf
  seinen nächsten Weg aus; gibt es keinen, hängt der oberste vermutet am Gateway. Das Backend
  liefert je Router genau einen Weg ohne Kreis, das Panel muss nichts mehr auflösen.
- [x] **An der echten Instanz geprüft** (Teil A, A6, A11, A19):
  Uplinks, keine doppelten Kanten in der Verkabelung, leere Buchsen dunkel, AP-Uptime,
  Geräte-Tab ohne Platzhalter-Signal, Self-Healing überall „Beobachten“, Schreib-Routen 403.
- [x] **Hardware-Abnahme des Self-Healing-Schreibwegs:** erster Teil am AP belegt (1.59.3,
  `docs/self-healing.md` Abschnitt 18); Panel-Abnahme siehe „Offen aus 1.59.3“.
- [x] **Self-Healing-Tab (C2-G):** Texte, `write_path` und Riegel als Sperrgrund in 1.59.3
  (#138).
- [x] **Configuration Manager: Restore-Prüfung** läuft erst auf Knopfdruck.
- [x] **Panel fragt den Snapshot mehrfach ab:** an der echten Instanz nicht nachzustellen (eine Abfrage beim
  Laden, dann alle 30 s).
- [x] **Security Center: Router-Namen** kommen aus dem Snapshot (`router_names`).

### Offen aus 1.59.1 (Router-Karte #130, Self-Healing C2-F #129)

- [x] **An der echten Instanz geprüft** (Teil A, A12): Gateway zeigt genau WAN, LAN1–LAN3, jeder AP
  nur seine Buchsen, Kabel zu ap2, ap3 und ap5 docken an die richtigen Buchsen.
- [x] **K1-4:** `self_healing.` steht in `core_models.MODULE_EVENT_PREFIXES` und in
  `docs/dev/configuration-api-v1.md` (C2-H). `self_healing_manual` ist bewusst ein eigenes Modul.

### Offen aus 1.59.0 (Router-Karte #126, Self-Healing C2-A/B/C)

- [x] **An der echten Instanz geprüft** (Teil A, A1, A6, A12): Speicher-Migration von Self-Healing
  ohne Fehler im Log, weiter Observe, Router-Karte für Gateway und jeden AP, Kabel anklicken,
  Switch-Karte da. Ziehen am Handy: siehe „Offen aus früheren Arbeitssitzungen“.
- [x] **Router-Karte: RAM-Verlauf im Backend:** `cpu_history` enthält je Abfrage den RAM-Wert; ohne Messwert
  steht dort jetzt nichts statt 0.
- [x] **Self-Healing-Tab: Texte für die Check- und Grund-Codes aus `heal_preflight.py`** mit C2-G
  (#138, 1.59.3).
- [x] **CI-Job `frontend` ist Release-Gate** (`release.yaml`).
- [x] **Router-Karte: Verkehr je Port als Rate aus dem Backend** (`port_stats[].rx_rate`/`tx_rate`); die LED
  blinkt ab dem ersten Blick, die Port-Details nennen die Werte. Nicht an echten Routern angesehen.

### Offen aus 1.58.2 (WLAN-Schalter #120, Panel #121)

- [x] **An der echten Instanz geprüft** (Teil A, A2 bis A5, A14): Registry ohne
  Doppelte/unavailable, Name und Kategorie der Mesh-Schalter, Client-Zahlen auf ap5. Handy und
  Companion-App: siehe „Offen aus früheren Arbeitssitzungen“.
- [x] **Ausschalten von Mesh/Uplink sperren:** ja. Ausschalten geht erst mit der Router-Option
  `allow_link_off`; eine abgelehnte Automation öffnet einen Reparaturhinweis. Einschalten geht immer.
- [x] **`connected_clients` darf `None` sein:** bleibt so. „Unbekannt“ ist ehrlicher als eine falsche Null.
- [x] **Security Center: rohe Indizien** stehen in Worten.
- [x] **Security Center: Router als gekürzte ID:** erledigt, siehe Router-Namen.
- [x] **Suche** dunkelt Karten ohne Treffer ab; Treffer unter den Clients sind markiert.
- [x] **Mock-Daten:** die Karten zählen die Clients aus der Liste.
- [x] **Client-Liste über den Kanal zuordnen:** Gleicher Name auf zwei Funkmodulen desselben Bands: Feste, verschiedene
  Kanäle ordnen die Geräte zu, wenn sie genau den gerade genutzten Kanälen entsprechen. Sonst weiter keine Liste.

### Automatische Erkennung (Plan `docs/plans/2026-12-01-discovery.md`, 1.56.0)

- [x] Weg 1: Manifest-Matcher DHCP/Zeroconf, anonyme ubus-Probe, Bestätigungsschritt.
- [x] Weg 2: Kandidaten aus Leases und LLDP, Optionsschalter `discovery_suggest`.
- [x] **Vollautomatisch** (Wunsch des Nutzers, `docs/discovery.md`): ein Schalter für alle Router
      (`discovery_auto`, an), altes „aus“ zählt nicht mehr, direkt in den Startassistenten, erneute
      Versuche, ignorierte Geräte bleiben weg. Mit simulierten Routern und OpenWrt 25.12.7 in einer
      virtuellen Maschine geprüft.
- [x] **An der echten Instanz geprüft (AK8; Teil A, A18):** fast 24 h nach dem Neustart keine
      Karte für die eigenen Router und den Switch. Am Gateway war `discovery_suggest` dabei aus.

### Self-Healing (Phase 7, Entwicklerdoku `docs/self-healing.md`, ausgeliefert nur Observe)

- [x] **Alter von `enabled` und der DHCP-Konfiguration begrenzt** (C2-I, P2-1 und P2-2): Steht dnsmasq, wird
  `rc list` sofort und dann alle 30 Minuten gelesen (sonst weiter alle 6 h); die Pool-Zählung ist nach
  zwei ausgefallenen Lesungen unbekannt. Nur mit simulierten Routern geprüft.
- [x] **An der echten Instanz geprüft** (Teil A, A2 bis A4, A6, A7): Entitäten je Router und
      Flotte da, Flotten-Modus „observe“, Tab rendert, keine doppelten oder `unavailable`
      Registry-Einträge, keine neuen WLAN-Schalter.
- [x] **C2, Schreibweg:** `restart_service_typed`, Executor, Freigabe-Routen, `apply_outcome` im
      selben dauerhaften Schritt wie der Endzustand (1.59.0 bis 1.59.3, Riegel zu).
- [x] **Tab: Block `escalation` der Übersicht anzeigen** (C2-G, 1.59.3).
- [x] **Eigener Audit-Modulname für die Drücke (K1-7)** und Security-Veto erst ab
      Schwere `warning` (K1-6), beides mit C2-F (1.59.1).
- [x] **Letzte bekannte Lage abgeschalteter Router speichern:** entfällt (Entscheidung 2026-12-27). Eine harte Sperre
      aus alten Daten würde die ganze Flotte wieder wegen eines Routers sperren, der für immer weg ist. Das
      Häkchen je Router bleibt (docs/self-healing.md 18.10).

### Network Time Machine (Plan `docs/plans/2026-11-21-network-time-machine.md`, 1.50.0 bis 1.52.0)

Entwicklerdoku: `docs/time-machine.md`.

- [x] **Sprünge aus der Zeitreise treffen die Stelle:** Version im Configuration Manager hervorgehoben, sonst der passende
  Bereich (RF-Zeitverlauf, Testverlauf, Anomalien). Mehr geht nicht: Audit-Einträge nennen dort kein Objekt.
- [x] **Phase A** Leseschicht: Route `…/enterprise/timemachine/timeline`, ein Schalter für alle
      Router, Diagnose-Block, Enterprise-Tab „Zeitreise“ (1.50.0).
- [x] **Phase B** Eigener Index: Marken für Ausfälle, HA-Lücken, Kanal/DFS, Uplink und
      Fingerabdruck, Verweis-Marken für Störungen und Konfiguration, Kontrollpunkte (1.51.0).
- [x] **Phase C** Client-Sitzungen über 24 h hinaus, mit eigenem Schalter, Rechten und
      „Client vergessen“; Panel-Ansicht „Client-Sitzungen“ (1.51.0).
- [x] **Phase D** „Zustand zum Zeitpunkt T“ und Vergleich zweier Zeitpunkte, Routen und
      Panel-Ansichten „Zustand“ / „Vergleich“ (1.52.0).
- [x] **Phase E** Client-Marken der Module demselben Client zuordnen (nie über `cli_`-Werte);
      Export für Administratoren (1.52.0).
- [x] **Phase F** Sprünge in die Fach-Tabs (`ref` → Tab, Security Center wählt den Vorfall,
      Konfiguration den Router) (1.52.0).
- [x] **Link aus der Topologie in die Zeitreise:** Rechtsklick auf einen Router → „Zeitreise“ (`router_ids` im
  Snapshot). Mit 1.65.0 an der
  echten Anlage angesehen: der Filter steht auf dem Router.

### Enterprise Core (Plan `docs/plans/2026-11-17-enterprise-core.md`, 1.44.0)

Ausgeliefert. Nutzerdoku: `docs/enterprise-core.md`, Vertrag:
`docs/dev/configuration-api-v1.md`, ACL: `docs/dev/acl-tiers.md`.

- [x] **Gemeinsamer SSH-Pfad prüft den Host-Key,** sobald ein Admin ihn bestätigt hat; ein anderer Key wird vor
      der Anmeldung abgelehnt und einmal im Audit vermerkt. Ohne bestätigten Key wie bisher ohne Prüfung,
      damit der Fallback auf keinem bestehenden Router ausfällt.
- [x] Stabile Router-ID, Registry, Identität, Capabilities, Audit-Log (Teil 1).
- [x] Guard mit Freigaben, Versionsspeicher, Configuration API v1 (Teil 2).
- [x] 1.44.0: gestufte ACL über HA-Neustarts erhalten, ACL-Angebot über den Core
      verteilen, `rf.*` aus der verteilten ACL, Option `config_backup_enabled`
      (Standard aus), SSH-Host-Key-Pins je Router mit Bestätigung, Urteile Q3–Q6,
      Andocken von Security Center, Netzwerkdiagnose und WiFi RF.
- [x] **Oberfläche für Freigaben** (1.45.0, nur was der Configuration Manager braucht):
      Export, ACL-Angebot `config_backup_read` und SSH-Pin bestätigen/zurücksetzen
      im Panel „Enterprise → Konfiguration“.
- [x] **Oberfläche für „Löschen“** (2026-12-27): im Panel, mit Rückfrage.
- [x] **Backup-Engine (`config-manager`) als Provider** (1.45.0): siehe unten.
- [x] **Guard-Ablehnungen:** ab der sechsten gleichen Ablehnung in 10 Minuten wird nur gezählt (Vertrag §19.5).
- [x] **Allgemeiner Audit-Ring mit Modul-Kontingent:** seit dem gemeinsamen Anteil je Modul
      (`AUDIT_MODULE_SHARE`, Vertrag §19.5) erledigt.
- [x] **`npm ci` im Frontend** läuft ohne `--legacy-peer-deps` (npm 10.9 und 11.19 geprüft); CI und Skript umgestellt.
- [x] **Ein MAC-Muster für alle Module:** WiFi RF behält ein eigenes Muster, weil dort MACs direkt an „:“ und
      „->“ stehen, kennt jetzt aber auch die Leerzeichen-Form. Früherer Stand: seit 1.49.4 nutzen Core, Configuration Manager,
      Netzwerkdiagnose und Security Center `core_masking.MAC_IN_TEXT_RE`; WiFi RF
      (`rf_privacy._MAC_IN_TEXT`, ohne Buchstabenregel und ohne Leerzeichen-Form) und
      Traffic haben noch eigene Muster. Angleichen, wenn deren Tests es tragen.
- [x] **`async_reload_entry` in `__init__.py`** (toter Code) entfernt.

### Configuration Manager (Pläne `docs/plans/2026-11-17-config-manager.md`, `docs/plans/2026-11-18-config-manager-integration.md`, 1.45.0)

Ausgeliefert. Nutzerdoku: `docs/configuration-manager.md`.

- [x] **Option „ein zweiter Admin muss zustimmen“** (2026-12-27): `export_second_admin`, ab Werk aus, ein Schalter
      für alle Router; nur der Export ist betroffen, die Regel wird beim Antrag festgelegt.
- [x] **Passphrase in einem Durchgang ändern** (2026-12-27): neuer Schlüssel, ältere Archive werden von
      selbst umgestellt, kein Zwischenstand im Klartext (docs/configuration-manager.md, Abschnitt 15).
- [x] **Klartext-Reste in `removed/` und `orphaned/`** werden beim Umwandeln mit verschlüsselt (2026-12-27).
      Ältere Home-Assistant-Backups bleiben, wie sie sind: An diese Kopien kommt die Integration nicht.
- [x] **Ausgang des SSH-Archivwegs merken** (2026-12-27): Die Anzeige folgt dem letzten echten Versuch. Die
      Lauf-Entscheidung bleibt bewusst: Jeder Lauf fragt weiter, damit das Archiv ohne Zutun wiederkommt.
- [x] **Änderungen am Router verständlich** (2026-12-28): Risiko passt zu den Funden, eigene Änderungen
      tragen „Von dir geändert“, „Übernehmen“ steht in der Zeile, der alte Stand bleibt zum Vergleichen
      erhalten (`tests/test_core_drift.py`).
- [x] Phase 1: Backup (Archiv, UCI-Snapshot, Inventar), Zeitplan, Dienst
      `openwrt_router.create_config_backup`, Versionen mit Dedup und GFS-Aufbewahrung (Core),
      Drift mit Bereichen und Risikostufen, Diff, Restore-Prüfung, Sensoren, Panel-Tab
      „Konfiguration“, Export mit Freigabe, Diagnose.
- [x] **Verschlüsselung der Archive** (2026-12-27): freiwillig, Passphrase und Notfall-Code, alte Archive
      auf Knopfdruck. Geprüft mit `tests/test_config_encryption.py` und im Test-Home-Assistant mit
      simulierten Routern.
- [x] **Vergleich zwischen verschiedenen Routern** (2026-12-27): neueste gespeicherte Versionen, übliche
      Unterschiede getrennt.
- [x] **Löschen von Versionen im Panel** und **Beschreibung nachträglich ändern** (2026-12-27).
- [x] **Größenlimit der Aufbewahrung im Core:** geplante Versionen bleiben, wenn das Entfernen einer
      manuellen Version gereicht hat (strikter `xfail` entfernt).
- [x] **Freier Platz auf dem Router** wird aus der letzten Abfrage gelesen; `insufficient_space` kann
      auslösen.
- [x] `docs/enterprise-core.md` an 1.45.0 angepasst.
- [x] **`authSig` auf GET-Routen** des Configuration Managers wird mit 400 abgewiesen.

### Traffic Analytics (Plan `docs/plans/2026-11-20-traffic-analytics.md`, 1.49.0)

Ausgeliefert. Nutzerdoku: `docs/traffic-analytics.md`, Bauplan:
`docs/plans/2026-11-20-traffic-analytics-bauplan.md`.

- [x] Phasen A–L: Messmodell, Sammlung aus der vorhandenen Abfrage, Verlauf mit Profilen
      `compact`/`standard`, Auffälligkeiten, Kapazität, Flows aus einem externen Collector,
      Routen, Panel-Tab mit Einstellungen, Sensoren, Diagnose, Leistungs- und Qualitätstests
      (1.49.0).
- [x] **W4** Core: `traffic_analytics` und `traffic.` als Namensräume reserviert.
- [x] **W5** Core: Quote je Modul im Audit-Ring (`AUDIT_MODULE_SHARE`).
- [x] **W2** Security Center: auffällige Traffic-Muster zählen als Indikator am Gerät; Mengen und neue
      Ziele nicht.
- [x] **„Verworfen“-Zeile getrennt:** Verdichtung, Ersatz und Ablauf stehen unter „Aufgeräumt (kein Verlust)“.
- [x] **Verlauf je WLAN-Client:** Knopf „Verlauf zeigen“ an jeder Client-Karte im Tab „Clients & VLANs“.
- [x] **W7** Netzwerkdiagnose: Latenz und Verlust je Router fließen über `history_view` in „Kapazität“ und Engpass-Hinweise
      ein (geprüft in `tests/test_traffic_rf_adapter.py`).

### Security Center (Plan `docs/plans/2026-11-17-security-center.md`, 1.46.0)

Ausgeliefert. Nutzerdoku: `docs/security-center.md`.

- [x] Center, Vertrauensbuch, Erkennungen (WLAN, Firewall, DNS, Konfiguration), Syslog-Weg A,
      Routen, Flotten-Sensoren, Diagnose, Panel-Tab (1.46.0).
- [x] **Eingebauter Collector:** wertet das Protokoll aus, das jeder Poll ohnehin liest, jetzt die Vorgabe
      (`security_polllog.py`, `tests/test_security_collector.py`).
- [x] **Bind-Adresse des Syslog-Empfängers einstellbar** (`syslog_host`).
- [x] **Absender mit Hostname:** Home Assistant löst den Namen auf und prüft ihn alle 10 Minuten neu.
- [x] **Zeitzonen-Offset des Routers** wird aus dem Log des Polls gelernt.
- [x] **Router-Namen im Tab Security Center:** erledigt über den Snapshot.
- [x] **Markierung in der Topologie:** Schild mit Zahl an Routern und Geräten, Klick öffnet das Center.
- [x] **Karte „Sicherheit“ in „Einfach“** mit Rat in Alltagssprache, Einschalten per Knopf.
- [x] **Logformate bestätigt:** DNS-Abfrage, dropbear- und LuCI-Anmeldung an OpenWrt 25.12.7 in einer
      virtuellen Maschine (2026-12-27), fw4 seit 1.46.2.
- [x] **Weitere Erkennungen:** falsche Anmeldungen am Router, Anmeldung aus dem Internet, neue
      Portfreigabe, fremder Sender mit eigenem WLAN-Namen, dieselbe MAC an zwei Routern, auffällige
      Traffic-Muster je Gerät. Ungewöhnliche Verbindungszeiten bewusst nicht: Das wäre ein Protokoll,
      wer wann zu Hause ist.
- [x] **`fw_mgmt_access` mit Verwaltungsadressen:** zählt nur Zugriffe auf Router.

### Network Diagnostics / Netzwerkdiagnose (Plan `docs/plans/2026-11-17-net-diagnostics.md`, 1.47.0)

Ausgeliefert. Nutzerdoku: `docs/network-diagnostics.md`.

- [x] **Qualitätswert der Access Points:** kommt jetzt aus den Tests vom Router aus (rund 80 %
      Abdeckung, höchstens 90 Punkte). Ohne diese Tests bleibt er „unbekannt“. Grenze 25 % und
      Deckel `50 + 50 × Abdeckung` sind Startwerte.
- [x] Laufzeit (aus / nicht bereit / bereit), Messungen von Home Assistant (TCP, DNS, HTTP) gegen
      bestätigte Ziele mit SSRF-Schutz, Kette Router → Gateway → WAN → Internet → DNS,
      Ursachenklassen, Statistik, Baselines, Netzqualitätswert mit Abdeckung, begrenzter
      Verlaufsspeicher, Routen, 6 Flotten-Sensoren und ein Gateway-Binärsensor je Router,
      Vorfälle `wan_gateway_changed` und `dns_server_changed`, Kontext aus Configuration Manager
      und Security Center, Panel-Tab, Diagnose-Block (1.47.0).
- [x] **Tests vom Router aus:** Ping zur nächsten Station, ab Werk aus, ohne neues Router-Recht
      (`docs/network-diagnostics.md`, Abschnitt 16). Geprüft im Test-Home-Assistant mit fünf
      simulierten Routern und einem OpenWrt 25.12 in einer virtuellen Maschine.
- [x] **Gateway-Glied messen:** durch die Tests vom Router aus; ohne sie bleibt der Binärsensor
      „Gateway erreichbar“ unbekannt (`not_measured`).
- [x] **Einzelheiten, Ziele und Jitter:** Ansicht für die Route `details`, Ziele und Bereichslisten im Panel einstellbar,
  Jitter-Baseline auch für die Tests vom Router aus, „höher als üblich“ im Verlauf. Geprüft mit Tests und im
  Browser mit Beispieldaten (1200 und 390 px), noch nicht an der echten Anlage.
- [x] **TCP-Messung des Coordinators zu `8.8.8.8:53` (`ping_ms`)** bleibt: Sie ist seit 1.61.0 die Quelle
      des Internet-Protokolls.
- [x] **„Experte“ bei verstummter nächster Station** sagt „antwortet nicht mehr“ statt „Mögliche
  Firewall-Einschränkung“; Router-Namen statt Kürzeln stehen dort seit 1.64.0.

### Client-Stabilität (Plan `docs/plans/2026-11-16-client-stability.md`, 1.42.0)

Ausgeliefert. Nutzerdoku: `docs/client-stability.md`.

- [x] Zustandsautomat je MAC, Stunden-/Tagesbuckets, Score, Muster,
      AP-Vergleich, Empfehlungen, API-Routen, Tab „Stabilität“, Sensoren für
      ausgewählte Clients, eigener Store mit Größengrenze.
- [x] 1.43.0: alle Fensterzahlen im Detail, echte letzte 60 min, grober
      7-/30-Tage-Verlauf, Abbruch-/Reconnect-Balken, AP-Wechsel-Streifen,
      Sortierung nach AP/7 Tagen/Trend, Gewichte und Klassengrenzen im Panel,
      SSID im Store.
- [x] **VLAN-Filter** in der Ansicht „Clients“.
- [x] **Kopfleiste am Handy:** bei 375 px kein Überlauf mehr (im Browser am Mock gemessen).
- [x] **Muster beim Stundenwechsel vorberechnen:** je Poll höchstens 20 ms, verteilt über die Polls.
- [x] **7-Tage-Werte beim Stundenwechsel vorberechnen:** zusammen mit den Mustern.
- [x] **Gastclients früher entfernen:** unter 1 h online und 7 Tage weg. Private MACs ohne Wiederkehr mit
      mehr Online-Zeit bleiben bis `retention_days`.

### Network Intelligence (Plan `docs/plans/2026-11-16-network-intelligence.md`, 1.40.0)

Ausgeliefert. Nutzerdoku: `docs/network-intelligence.md`.

- [x] Ereignisse, Incidents mit Ursache, Health-Score, Entities, HA-Event
      `openwrt_router_incident_event`, Wartungsmodus, Tab „Diagnose“,
      Persistenz über HA-Neustarts (Store `openwrt_router.intelligence`).
- [x] **`async_unload_entry` gibt weiter `bool` zurück,** bewusst: HA 2026.2 (unsere Mindestversion)
      verlangt es, HA 2026.12.3 nimmt es bei Custom-Integrationen weiter an. Umstellen, wenn die
      Mindestversion steigt.
- [x] **Belege im Incident-Detail gruppiert:** eine Zeile je Art mit Anzahl und erstem Zeitpunkt.
- [x] **Aufräumen aus P8 entfällt** (Entscheidung 2026-12-27): Die Regeln in `useAlerts.ts` sind heute die eine
      Problemzählung für „Einfach“, Karten, Statusleiste und „Alarme“ und arbeiten auch ohne Network Intelligence.
      `_record_events` füllt die Zeitleiste in den Router-Details.

### Nach Installation von 1.39.0 (Plan `docs/plans/2026-10-28-ssh-polling-und-audit.md`)

Alles lesend, Installation und HA-Neustart nur nach OK.

- [x] **Diagnose** eines Routers herunterladen und nach MAC-/IP-Mustern,
      Hostnamen und SSIDs durchsuchen (A5).
- [x] **Rollen im Panel:** Gateway + zwei APs; Kanten vorhanden (A12) – über die Snapshot-API,
      Darstellung im Panel nicht angesehen.
- [x] **Poll-Versatz:** im Debug-Log pollt jeder Router weiter, mit
      unterschiedlichen Zeitpunkten (A7).
- [x] **Schnittstellen-Zähler:** `network.device status {}` liefert
      `statistics` für `br-lan`/`wan` (A9).
- [x] **Raten-Sensoren** in HA aktivieren und prüfen, dass sie nicht mehr 0 zeigen (A9) –
      `wan` RX/TX am Gateway aktiviert, Werte im kB/s-Bereich.
- [x] **ARP:** Größe von `/proc/net/arp` am Gateway, `getHostHints`-Antwort (A10).
- [x] **„Nach Updates suchen“** auf Gateway und AP: Dauer, Ausgabe von
      `apk list -u` bzw. `opkg list-upgradable` (A6). Fehlermeldung ohne SSH
      nicht geprüft (kein Router ohne SSH). `ap4` hat 70 Paket-Updates
      offen (u. a. `rpcd`, `ubus`) – Installation nur nach eigener Entscheidung.
- [x] **Tracker:** nach HA-Neustart melden abwesende Clients `not_home` (A3).
- [x] **Recorder:** statt DB-Größe (MariaDB, viele andere Integrationen) direkt in der
      Historie geprüft: `packages`, `system_packages`, `last_check` werden seit 1.39.0
      nicht mehr gespeichert (A8).
- [x] **Dev-Skript `scripts/_add_topology_card.py`** liest das entfernte
      Attribut `topology_snapshot` – gelöscht (kein Dashboard nutzt das Attribut).
- [x] **Frontend-Folgen aus A12:** veraltete (`stale`) Clients/Kanten
      ausgrauen, `lldp_duplicates` als Parallel-Link zeigen, bei mehreren
      Gateways bewusst wählen statt `routerNodes[0]`. Im Browser noch nicht angesehen.

### Fehlerkorrektur nach 1.37 (Plan `docs/plans/2026-10-27-fehlerkorrektur-nach-1.37.md`)

- [x] **WAN-Entities auf `ap2`/`ap4`:** alle sind in Home Assistant deaktiviert (nachgesehen am 2026-12-27).
- [x] P1/P2/P6 (v1.37.5), P3 + ACL v7 (v1.38.0), P4 (v1.38.1), P5 + B2 (v1.38.2),
      B1 (drei Config-Entries ohne Router entfernt).
- [x] **Release v1.38.2 geprüft:** Der Release-Text ist der CHANGELOG-Abschnitt. Die Anzeige im
      HACS-Dialog ist nicht geprüft.
- [x] **GitHub-Repo-Beschreibung** ohne fest eingetragene Versionsnummer aktualisiert.

### HA-Modernisierung (Folgearbeiten aus dem Kompatibilitäts-Review 2026-07)

- [x] **Outage als Repairs-Issue** (v1.29.0) — `fleet.FleetOutageTracker` +
      `issues.py`; gleichzeitige Ausfälle aller Router → ein `lan_unreachable`.
- [x] **SSH-Fallback als Repairs-Issue** mit Knopf „Rechte einrichten“ (`repairs.py`).
- [x] **`topology_card`-WIP-Modul** — fertig: liefert die Dashboard-Karten aus
      (`docs/dashboard-cards.md`).

### Betrieb / Validierung

- [x] **Persistente Event-History** — mit Network Intelligence (Store
      `openwrt_router.intelligence`, 30 Tage). Die alte In-Memory-Timeline im
      Inspector (`_record_events`) bleibt bis zum Aufräumen.

### LLDP-Nachlese (aus dem Merge-Review von PR #14, 2026-09-09)

- [x] **Erledigt 2026-12-27** (eine Quelle: `oui_data.bin`). **OUI-Tabelle existiert doppelt** — `custom_components/openwrt_router/oui.py`
      (~667 Einträge) ist eine Handkopie von `OUI_TABLE` in
      `frontend/topology/src/api.ts`. Eine Quelle festlegen und die andere
      generieren, sonst driften die beiden auseinander. Ist schon passiert:
      `d2:4e:4f` fehlte ab v1.37.0 nur in `oui.py`, das Panel zog in v1.38.2 nach.
- [x] **Ungenutzte LLDP-Konstanten** und weitere in `const.py` entfernt.
- [x] **Checklist-Hinweis:** nennt neben `lldpd` auch den nötigen SSH-Zugang.
- [x] **`ruff` in der CI pinnen** — `tests.yaml` und `release.yaml` installieren
      `ruff==0.17.3`.

### Entities / Features (Roadmap)

- [x] Per-Client Online-Zeit — Attribut `connected_since` am Device Tracker und Sensor
      `ClientConnectionUptimeSensor` (`client_entities.py`)
- [x] Link-Quality-Metriken (Signal/Noise pro Radio) — `OpenWrtRadioSensor` (`sensor.py`)
- Parental Control: siehe „Internet-Pause je Gerät“ im nächsten Abschnitt.
- [x] Welcher Port sieht welche MACs: steht seit 1.21 in den Port-Details („Verbundene Geräte“, aus der Bridge-FDB).

### Ideen aus dem Vergleich mit ähnlicher Software (2026-12-27)

Quellen und Tabelle: `docs/plans/2026-12-27-vergleich-aehnliche-software.md`. Geordnet nach Nutzen und
Risiko; 1 und 2 sind mit 1.61.0 gebaut, 3 ist begonnen. Aufwand: klein = ein PR, mittel = zwei bis drei, groß = eigener Plan zuerst.

**Zuerst bauen:**

- [x] **1. Hinweis auf neue OpenWrt-Version** (klein, Laien und Administratoren). Je Router eine
  Update-Anzeige in HA: installierte und neueste Version, Link zu den Änderungen, Warnung, wenn der
  Versionszweig keine Updates mehr bekommt. Nur Anzeige, kein Installieren. Abschaltbar, weil HA dafür
  einmal am Tag die Versionsliste von openwrt.org lädt.
- [x] **2. Internet-Protokoll** (mittel, Laien und Administratoren). Verfügbarkeit in Prozent, Ausfälle
  mit Beginn und Dauer, Antwortzeit und Verlust über 30 Tage, als Datei für den Internetanbieter.
  Auf Wunsch mit den Werten der HA-Integration Speedtest.net. Nur lesend; Zahlen auch für den
  Wochenbericht nutzbar. Offen: Antwortzeit und Verlust, Werte von Speedtest.net (oben eingetragen).

**Danach:**

- [x] **4. Geräteakte** (docs/device-records.md): Name, Art, Besitzer und Notiz, in „Einfach“ und „Experte“,
  mit simulierten Routern und Beispieldaten im Browser geprüft.
- [x] **Liste aller bekannten Geräte am echten Panel angesehen** (1.63.0, 2026-12-27): 88 Geräte am WLAN, am
  Kabel und ausgeschaltet; nichts geändert.
- [x] **„Ich kenne dieses Gerät“** im Geräteformular, solange das Security Center an ist.
- [x] **Geräteakte: Kabel-Erkennung** nutzt die gemeinsame Regel `wired_presence.py` und nennt den Router.
- [x] **5. Gerät aufwecken** (docs/device-records.md): Knopf in der Liste aller bekannten Geräte, gesendet
  von Home Assistant, mit simulierten Routern geprüft. Der Knopf erscheint an der echten Anlage (1.64.0,
  nicht gedrückt).
- [x] **6. Kabelgeräte als Anwesenheit** (mittel, Laien und Administratoren). Geräte-Tracker für
  Kabelgeräte, die in den Router-Optionen ausgewählt sind (`docs/wired-presence.md`). Geprüft mit
  simulierten Routern, auch im Dialog eines echten Home Assistant (`tests/test_wired_presence.py`).
- [x] **7. Übersicht offener Türen** (mittel, Administratoren). Portweiterleitungen, Firewall-Regeln und
  UPnP des Internet-Routers in „Einfach“ und „Experte“, nur lesend ([docs/port-openings.md](docs/port-openings.md)).
  - [x] Am echten Panel angesehen (1.63.0, 2026-12-27, nur lesend): sieben Zugänge, fünf Standardregeln,
    UPnP nicht installiert, Hinweis auf den vorgeschalteten Router stimmt. Dabei gefunden und in 1.64.0
    behoben: Telefonie-Ports wurden als „Webmin“ gedeutet.
  - [x] UPnP über IPv6 (Pinholes), wo der Router eine eigene Datei dafür führt (`upnp_lease_file6`,
    2026-12-27). Ältere `miniupnpd`-Pakete schreiben sie nirgends auf; das bleibt eine Grenze.
- [x] **9. VPN-Status** (mittel, Administratoren). WireGuard: verbunden ja/nein, letzter Kontakt,
  Verkehr je Gegenstelle. Nur lesend (docs/vpn-status.md), mit simulierten Routern geprüft.
  - [x] Am echten Panel geprüft (1.63.0, 2026-12-27): Tunnel läuft, Name der Gegenstelle, Zeitpunkt des
    letzten Kontakts und Datenmengen stehen da.
- [x] **Fernzugriff schalten** (2026-12-28, Wunsch des Nutzers): WireGuard, DuckDNS und vorhandene Portfreigaben sehen
  und schalten, auch per Automation, Meldung bei Störung (docs/remote-access.md). Geprüft mit simulierten Routern, im
  Test-Home-Assistant und auf OpenWrt 25.12.7 in einer VM.
  - [x] Am echten Router geschaltet (2026-12-28, mit Ja des Nutzers): WireGuard 11 s aus (Warnung bei verbundenem Gerät
    kam, es verband sich von selbst wieder), DuckDNS mit allen Einträgen, eine Portfreigabe für 1 Minute, danach von
    selbst zu.
- [x] **Portfreigaben: Kacheln erklären sich** (2026-12-28, Wunsch des Nutzers): Internet-Adresse, Grund bei fehlendem IPv6,
  UPnP. Geprüft mit erfundenen Daten; der Blick aufs echte Panel folgt nach dem Einspielen.
- [x] **Fernzugriff einzeln schalten** (2026-12-28, Wunsch des Nutzers): je DuckDNS-Eintrag und je VPN-Zugang ein Schalter,
  Knöpfe direkt in der Zeile des Eintrags (Tabellen in „Experte“, Portfreigaben auch in „Einfach“). Geprüft wie oben;
  echter Router offen.
  - [x] Am echten Panel angesehen (2026-12-28, 1.73.0, nichts geschaltet): Knöpfe in allen Zeilen. Dabei gefunden: „—“ statt
    der erlaubten Netze bei einem Zugang, der nie verbunden war (behoben).
- [x] **Portfreigaben anlegen, ändern und löschen, mit Assistent** (2026-12-28, Wunsch des Nutzers, docs/port-openings.md).
  Steht in „Änderungen“ mit „Rückgängig“; der letzte Schritt bietet „Immer dieselbe Adresse“ an, sobald DHCP das am Router darf.
  Geprüft mit simulierten Routern, im Browser auf Handy, iPad und Rechner und auf OpenWrt 25.12.7 in einer VM; echter
  Router offen (siehe „Braucht den Nutzer“).
- [x] **Fernzugriff, Ideen 1 bis 3** (2026-12-28, vom Nutzer gewählt): DynDNS-Name gegen die echte Internet-Adresse
  prüfen, VPN-Verbindung melden, VPN oder Portfreigabe nur für eine Zeit öffnen (docs/remote-access.md).
  - [x] Adressprüfung hinter der FRITZ!Box am echten Panel angesehen (2026-12-28): alle Einträge „ja“.
- [x] **Fernzugriff, Idee 4: neues Handy per QR-Code ins VPN** (2026-12-28, vom Nutzer gewählt, docs/vpn-devices.md).
  Geprüft mit simulierten Routern, im Test-Home-Assistant und auf OpenWrt 25.12.7 in einer VM; echter Router offen.

---

## Erledigt (Auszug — Details in CHANGELOG.md)

- [x] v1.49.4 — Traffic-Router-Sensoren am Gateway (WAN-Gerät aus netifd), sysfs-Ausweg
      nur für aktive Schnittstellen, MACs in freiem Text (Core, Configuration Manager,
      Netzwerkdiagnose; im Diagnose-Download deren Blöcke) geschwärzt, deutsche Texte für
      alle Traffic-Verwurfszähler, unbenutztes Vite-Plugin entfernt, 130 unique_ids eines
      Gateways festgeschrieben (Grenzen im Test-Docstring)
- [x] v1.38.x — CPU-Last pro Kern + rpcd-ACL v7, Kanal aus dem `config`-Block,
      AP-Interfaces im SSH-Fallback, WAN-Sensoren auf Routern ohne WAN
      standardmäßig aus, Panel ohne OUI-Hersteller bei privaten MACs,
      Release-Texte aus CHANGELOG.md
- [x] v1.37.x — `random_mac`, rpcd-`rc/list`-Leck umgangen, Banderkennung
      (UCI `band`, 6/60 GHz), Panel-Footer/WAN-Rate/HA-Namen, Log-Hygiene,
      `async_get_device`-Deprecation
- [x] v1.29–v1.36 — Repairs (Ausfall, RAM-Druck, Kanalkonflikt), Schalter
      erweiterte WLAN-Sensoren, Kanalplan, Router-Log + ACL v6, DFS-Events,
      DHCP-Pools, klebende/instabile Clients
- [x] v1.20.0 — HA-Kompatibilitäts-Review: `config_entry=` an DataUpdateCoordinator
      (HA-2026.8-Deadline), toter `register_static_path`-Fallback entfernt,
      `integration_type: hub`, HA-Floor 2026.2.0, deutsche Übersetzung (de.json),
      Blueprint auf Plural-Syntax + source_url, Release-Workflow gegated,
      CI-Matrix 3.13/3.14 (3.12 löste HA 2024.x auf), ha-compat pinnt echte Latest-HA
- [x] v1.19.0 — rpcd-Session-Leak-Fix (destroy bei Re-Login), ACL-Re-Validierung,
      Cache für ACL-geblockte Methoden
- [x] v1.18.0 — Subprocess- + Panel-Lifecycle-Hardening, 24h-Prod-Sampler
- [x] v1.17.x — Error-Sensor + Outage-Notifications, sshpass-Security-Fix (`-e` statt argv)
- [x] v1.16.0 — HTTPS-Support (http / https / https-insecure)
- [x] Fixtures `tests/fixtures/router_*.json`, brand/icon 256×256,
      hassfest/HACS/tests/ha-compat/release CI-Workflows, GitHub Releases
