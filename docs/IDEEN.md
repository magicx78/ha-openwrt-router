# Ideen und bekannte Grenzen

Bewusst nicht geplant. Wird erst angefasst, wenn der Bedarf da ist. Was als Nächstes ansteht, steht in der
[TODO-Liste](../TODO.md). In Klammern steht das Thema; der Hintergrund steht im [Archiv](TODO-ARCHIV.md).

- **Urlaubsmodus:** Bleibt Home Assistant im Urlaub dauerhaft aus, bleiben WLANs aus und Freigaben zu
  (`docs/vacation-mode.md`, „Grenzen“). Ein Zeitplan auf dem Router selbst wäre der Ausweg. (Urlaubsmodus)
- **DHCP: feste IPv6-Adressen in „Einfach“, Netze anlegen und `odhcpd` als Verteiler für IPv4** (`maindhcp`) werden nicht
  unterstützt. (DHCP)
- **Neue Netze (Zonen) anlegen** geht bisher nur in der Oberfläche des Routers. Geplant als Stufe 12 im
  [Gesamtplan](plans/2027-01-02-gesamtplan-verwalten.md). (Firewall)
- **Router ersetzen: fehlende Pakete selbst installieren.** Heute nennt die Vorschau sie nur. (Router ersetzen)
- **Router ersetzen: DSL-Modem, alte Switch-Aufteilung, Zusatzprogramme, SSH-Schlüssel und Cron** werden genannt, nicht
  übertragen. (Router ersetzen)
- **WLAN-Passwort, wenn ein Router über genau dieses WLAN angebunden ist** (Repeater, WDS): wird abgelehnt. Dafür
  müssten beide Enden zugleich wechseln. (WLAN-Passwort)
- **Schon eingerichtete Router auf fehlendes Passwort prüfen** (Reparaturhinweis). Die Prüfung ist ein
  abgelehnter Anmeldeversuch und stünde bei jedem Start im Log des Routers; darum bisher nur beim Einrichten.
  (Startassistent für neue Router)
- **WAN über PPPoE oder LTE:** ob `network.device status` das WAN-Gerät (`pppoe-wan`, `wwan0`) auflistet,
      lässt sich an dieser Anlage nicht prüfen (WAN mit fester Adresse). (Bekannte Grenzen aus 1.49.4)
- **Befund 13:** zwei wiederhergestellte Device-Tracker mit altem AP-Namen in der Entity-ID
      (`unavailable`, `restored: true`) – bleibt so (Entscheidung 2026-12-27),
      stört nicht. Seit 1.39.0 (A3) `not_home` statt `unavailable`; die alten
      Entity-IDs (`beispiel_ap3_…`) bleiben. (Fehlerkorrektur nach 1.37)
- **HACS Default Store — Neuanlauf.** Später (Entscheidung 2026-12-27), nach einigen ruhigen Wochen. PR hacs/default#6421 wurde am 2026-03-21
      ungemerged geschlossen. Vor Neu-Einreichung: aktuellen HACS-Submission-Prozess
      prüfen (hacs.xyz/docs/publish), PR an `home-assistant/brands` stellen
      (Voraussetzung fürs Default-Listing), dann neu einreichen.
      Bis dahin: Installation als Custom Repository (siehe INSTALL.md). (HACS / Release)
- **Sprung auf eine neue OpenWrt-Hauptversion per Klick:** bewusst nicht dabei, eigene Prüfung nötig.
  (Router-Updates per Klick)
- **Idee: Gäste-WLAN neu anlegen** (eigenes Netz, Firewall, DHCP). Schreibt auf die Router, nur mit
  eigenem Plan und Freigabe. (Ansichten „Einfach“ und „Experte“)
- **Liste ab und zu erneuern** (`scripts/build_oui_table.py`, Stand Juni 2026).
  (Hersteller bei Geräten ohne Namen)
- **Geräte mit abweichendem Namen in der offiziellen Liste** (z. B. Raspberry Pi: `rpi-4`) stehen auf
  „unbekannt“. Zuordnung nur ergänzen, wenn sie sicher ist. (Hinweis auf neue OpenWrt-Versionen)
- **Idee: Speedtest.net-Werte** im Internet-Protokoll mit anzeigen. (Internet-Protokoll)
- **Länderregeln.** Ohne `freqlist` nutzt der Vorschlag 36–64/100–140 (ETSI ∩ FCC) plus
  die heutigen Kanäle; 144 und 149–165 nur, wo ein Funk sie schon nutzt.
  (1.59.12 (Kanalplan: Mesh, vermeidbar/unvermeidbar, Vorschlag))
- **Mesh auf einem zweiten Funk desselben Bands** (z. B. FRITZ!Repeater mit zwei 5-GHz-
  Funks, UCI-Weg ohne Kanal): bleibt bewusst ein Konflikt, bis die Daten den Funk eindeutig
  nennen. (1.59.13 (Kanalplan: eine Aussage für alle Stellen))
- **Portnamen LLDP gegen FDB (`eth0` vs. `eth0.1`):** nennt ein Router seinen Weg nach oben
      in LLDP anders als in der FDB, hält der LLDP-Lauf den Port für einen nach unten und kann
      den Elternteil unter ihn hängen (umgedrehte Kante, wie in 12822fb). Die
      Basisnamen-Gleichsetzung aus 3416c1c ist zurückgenommen: sie hängte einen Router mit
      `local_port='wan.1'` ein, der dann Kandidat für Router über ihm wurde (Gateway 0 statt 3
      Abhängige), und hielt `eth0.1` und `eth0.2` für gleich (richtige Kante abgelehnt).
      Lösung bräuchte `local_port` aus der Trunk-Map und nur Basis↔Unterschnittstelle
      gleichsetzen, nie `.1`↔`.2`. Ein LLDP-Portname wirkt als `local_port` auch in der
      Ableitung und kann dort einen Router falsch einhängen. (NI-Topologie: LLDP hinter abgeleiteter Kante)
- **Router ohne lldpd, der LLDP durchreicht (Review #147 Runde 4, P2):** echt G–A–X–B, X
      per Ableitung unter A, A sieht B durch X hindurch per LLDP → B hängt beobachtet unter A
      (eine Ebene zu hoch), X zählt 0 Abhängige. Abhilfe: in `_LldpWalk._below` keinen Platz
      geben, wenn `node` am selben Port schon ein Kind ohne eigene LLDP-Daten hat. Vorher an
      echter Hardware prüfen, ob so etwas vorkommt (Linux-Bridge reicht LLDP nicht weiter).
  (NI-Topologie: LLDP hinter abgeleiteter Kante)
- **Mehrdeutigkeit durch neue beobachtete Kanten (Review P2-1):** echt G–A–B–C; nach einer
      neuen beobachteten Kante kann die Regel „genau ein nächster Kandidat“ der Ableitung (Schritt
      2) für C mehrdeutig werden, C bleibt dann ohne Platz. Für C selbst sicher (unbekannt), die
      Zahlen der Elternteile gelten dann als Mindestwert (18.12). Bewusst nicht geändert.
  (NI-Topologie: LLDP hinter abgeleiteter Kante)
- Der erste LLDP-Lauf ab den Gateways setzt den eigenen Port eines Kindes nur aus dessen
      LLDP; fehlt dort der Eintrag des Elternteils, bleibt `local_port` leer (der neue Lauf ab
      den übrigen Routern nimmt dann die Trunk-Map). Angleichen, wenn es stört.
  (NI-Topologie: LLDP hinter abgeleiteter Kante)
- Weiterleitungen, die nur in `confdir` oder `/etc/dnsmasq.conf` stehen, sieht die
      Herleitung der abhängigen Router nicht (nicht Teil von `uci get dhcp`). (Self-Healing C2-I)
- **Self-Healing: Ein gespeichertes APPROVAL lässt sich bei geschlossenem Riegel nicht
  zurücksetzen** (ginge nur über eine Schreibroute trotz Riegel; betrifft nur
  Entwicklerinstallationen).
  (1.59.3 (Switch-Kante #139, Self-Healing C2-G #138 und C2-H #141, Testumgebung #140))
- **swconfig-Geräte (ohne DSA) zeigen nur `eth0` als Buchse**, weil ihre Switch-Ports keine
  eigenen Netdevs haben; Ports dort aus `swconfig`/`switch_vlan` ableiten (neue Datenquelle,
  eigener Plan). (1.59.1 (Router-Karte #130, Self-Healing C2-F #129))
- **Grenze der Mesh-Sperre:** Ein Access-Point-Netz, über das ein anderer Router verbunden ist, ist nicht
  gesperrt; Home Assistant kennt diese Abhängigkeit nicht sicher genug.
  (1.58.2 (WLAN-Schalter #120, Panel #121))
- Optional später (F2 b/c): IP-Wechsel eines Routers erkennen (MAC in `entry.data`,
      Minor-Migration) – vom Nutzer vorerst abgelehnt. (Automatische Erkennung)
- Offene Fragen Q3, Q5–Q9, K1-1, K1-5, I-1: Abschnitt 16 der Entwicklerdoku. (Self-Healing)
- **Bekannte Grenzen von 1.52.0:** Zustand erst ab dem Update auf 1.52.0 bekannt; kein
      WAN-Zustand zum Zeitpunkt; Versionen sind die neuesten behaltenen; Export ohne
      Client-Verläufe und ohne Client-Filter. (Network Time Machine)
- **Bekannte Grenzen von 1.52.1 (Uhrsprung, `docs/time-machine.md` 20.3 und 24):**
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
- **Offene Befunde des erweiterten Orakels (zweites Review 1.52.0)**, nur bei Startwerten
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
- **Bekannte Grenzen von Phase A:** liest nur, was die Module behalten (Ausfälle und
      Kanalwechsel vor einem HA-Neustart fehlen bis Phase B); keine Client-Marken;
      Konfigurationsänderungen nur als Anzahl und Referenz; mehr Marken mit demselben
      Zeitstempel als `limit` werden abgeschnitten; Konfigurationsversionen höchstens 500
      und ohne `until` (ältere dann `cut: unreachable`); das Zeitbudget unterbricht die
      synchronen Lesefunktionen der Module nicht; Modulschlüssel gibt der Core nur noch gegen den
      Nachweis der Anmeldung heraus, der Installations-Schlüssel selbst (`async_get_installation_key`)
      steht aber weiter jedem Modul offen, die Bindung schützt also nur gegen Verwechslungen. (Network Time Machine)
- **Bekannte Grenzen beim Hauptrouter:** Mit zwei Hauptroutern, deren Leitungen nacheinander ausfallen, bleibt nur der zuletzt
      verbundene bekannt. Startet Home Assistant mitten in einem Ausfall und kennt das Internet-Protokoll mehrere Hauptrouter,
      kann ein anderer Router als Hauptrouter gelten, bis eine Leitung wieder steht. (Code-Audit)
- **Bekannte Grenzen von 1.51.0:** solange die Time Machine aus ist, wird nichts gekürzt;
      offene Intervalle werden nicht nach 14 Tagen gekürzt; mehr ins Fenster reichende
      Intervalle als `limit` werden abgeschnitten; „Client vergessen“ nur im eigenen Verlauf;
      im Tab keine Bedienung für „Client vergessen“ / „Verlauf löschen“. (Network Time Machine)
- **Traffic bei WAN-Wechsel:** Wechselt der Router auf einen Ausweich-Anschluss, zeigt die Übersicht bis zu
      24 Stunden zwei WAN-Zeilen. (Bekannte Grenzen aus 1.49.4)
- **Traffic-Uplink-Erkennung:** `trunk_port_map` enthält jeden Host mit ARP-/FDB-Eintrag,
      nicht nur Router; jeder LAN-Port mit bekanntem Host gilt als Uplink, kabelgebundene
      Client-Zuordnungen an diesen Ports entfallen, Access Points bekommen meist „Uplink
      unbekannt“. (Bekannte Grenzen aus 1.49.4)
- **MAC-Schwärzung in Freitext** (Core, Configuration Manager, Netzwerkdiagnose) trifft
      selten auch anderes: Teile einer ULID, Zahlenfolgen in Bindestrich- oder
      Doppelpunkt-Form (`26-11-21-15-30-00`), `commit abcdef123456`, Teile eines
      SSH-Fingerprints. Eine MAC direkt hinter einem Bindestrich (`esp-a1b2c3d4e5f6`) wird
      nicht geschwärzt. (Bekannte Grenzen aus 1.49.4)
- **Oberfläche für Freigaben für andere Module:** es gibt weiter keinen Panel-Tab, Service
      oder WebSocket-Befehl für `installation_key_reset` und die Anträge anderer Module. (Enterprise Core)
- **`rf.*` nur aus der eigenen ACL-Datei:** Rechte aus anderen Dateien in
      `/usr/share/rpcd/acl.d/` sieht der Core nicht (dann `permission_denied`, obwohl
      rpcd es erlaubt). (Enterprise Core)
- **Adoption nach dem Archivieren:** Wird ein Eintrag entfernt, liegen seine
      Versionen unter `removed/<router_id>/`; eine spätere Adoption holt sie nicht
      automatisch zurück. (Enterprise Core)
- **Automatischer Restore auf UCI-Ebene mit `uci apply`-Rollback** als spätere Phase
      (Phase 2). Phase 1 spielt nichts zurück; die Wiederherstellung bleibt manuell und ist
      nicht automatisch umkehrbar. (Configuration Manager)
- **Automatische Drift-Prüfung deckt nur Poll-Daten ab** (Fingerprint); Änderungen an
      Firewall, Dropbear und Ähnlichem ohne Poll-Spur erscheinen erst bei der manuellen Prüfung
      oder beim Vergleich mit dem aktuellen Stand. Prüfen, ob ein seltener Lauf alle 14
      Configs nachziehen soll. (Configuration Manager)
- **Tägliche Sicherung schluckt offene Änderungen:** Ohne übernommenen Stand ist die neueste
      Sicherung die Basis. Sichert der Tageslauf einen noch nicht bestätigten Stand, ist der nächste
      Vergleich sauber. Prüfen, ob die Basis bis zur Bestätigung stehen bleiben soll.
      (Configuration Manager)
- **Externer Collector ohne Token-Handarbeit** (Idee): Das ist die einzige Stelle, an der ein
      Nutzer ein Token anlegen muss (geprüft 2026-12-27; freiwillig, für fortgeschrittene Nutzer).
      Ein Knopf könnte Benutzer und Zugang selbst anlegen, einmal zum Kopieren zeigen und auf
      Knopfdruck wieder sperren. (Traffic Analytics)
- **Collector-Aggregate** (`client_aggregate`, `interface_aggregate`) annehmen: braucht
      eine eigene Collector-Zeitreihe neben der eigenen Messung; heute `kind_not_supported`.
  (Traffic Analytics)
- **Feiner Speicher beim allerersten Schreiben über der Grenze** (gefunden bei der
      Diagnose zu 1.52.3, theoretisch): Gibt es noch keine Datei und liegt die erste Nutzlast
      von `traffic_fine` nach dem Kürzen je Teil (`_fit`) noch über
      `TRAFFIC_FINE_STORE_MAX_BYTES`, schreibt `fine_payload` `{}` (`self._last_fine or {}`).
      Auf der Platte geht nichts verloren (es gab keine Datei), aber der Verlauf dieses Laufs
      wird nicht gesichert. Kein Zwei-Zeilen-Fix: dafür müsste weiter gekürzt (wie
      `rf_store._trim` in 1.52.3) oder über der Grenze geschrieben werden. Mit den Budgets der
      Profile ist der Fall bisher nicht erreichbar. (Traffic Analytics)
- **Option: Werte gerundet speichern** (nicht umgesetzt; Review von 1.52.3). Ungerundet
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
- **Dieselbe „0 heißt unbekannt“-Regel in `rf_clients._retries_unverified`** (mt76 ohne
      bekannten WED-Zustand) liegt außerhalb von `rf_evaluate`; heute ohne Wirkung, weil
      `rf_evaluate` keinen Treiber übergibt. Bei einer Treiber-Erkennung gemeinsam regeln. (WiFi RF)
- **Weitere Quellen mit neuen Rechten:** Conntrack-Maximum, nft-Zähler, `/proc/net/snmp`,
      dnsmasq-Metriken, IPv6-Nachbarn. Zurückgestellt: Sie brauchen neue Leserechte auf jedem Router und
      bringen wenig über das hinaus, was schon geprüft wird. Rechte dann über die gestufte Core-ACL.
  (Security Center)
- **Idee: DNS-Namen optional behalten.** Die Option `keep_dns_names` wurde in 1.46.0
      entfernt, weil sie nicht wirkte. Eine spätere Version könnte Abfragenamen als Beispiel an
      DNS-Hinweisen behalten. Datenschutzfolgen vorher klären: Namen verraten Surfverhalten,
      landen im Speicher, in der Zeitleiste und auf dem Core-Bus; nur für Administratoren,
      gekürzt, mit eigener Speicherfrist und Doku-Hinweis. (Security Center)
- **`nslookup` und `traceroute` vom Router aus:** nur bei Bedarf; seit der automatischen Prüfung sind Internet
      und DNS der Access Points abgeleitet. DNS vom Router aus würde sie direkt belegen und die fehlenden rund 20 % Abdeckung der Access Points bringen. (Network Diagnostics / Netzwerkdiagnose)
- **Hauptrouter mit PPPoE:** OpenWrt nennt dort oft keine nächste Station, der Test fällt aus
      (`no_next_hop`). (Network Diagnostics / Netzwerkdiagnose)
- **Identität bei wechselnder MAC** verknüpfen (private MAC je Netz oder
      rotierend); heute ist jede MAC ein eigener Client, siehe
      `docs/client-stability.md`. (Client-Stabilität)
- **Numerische 802.11-Reason-Codes** auswerten, wo das Log sie liefert
      (heute nur Text). (Client-Stabilität)
- Optional: Button „Veraltete Tracker entfernen“ (wie `fritz`). (Nach Installation von 1.39.0)
- **Befund 14:** `uci_section` im Pfad `network.wireless status` (netifd
      liefert `section` neben `ifname`). Ein Fix ändert die `unique_id` der
      WLAN-Schalter betroffener Router – braucht eine eigene Entscheidung. (Fehlerkorrektur nach 1.37)
- Optional: **pytest-homeassistant-custom-component** als zusätzliche
      Smoke-Test-Ebene (echte `hass`-Fixture für Setup/Unload/Config-Flow) —
      bestehende Mock-Suite bleibt die Basis.
  (HA-Modernisierung (Folgearbeiten aus dem Kompatibilitäts-Review 2026-07))
- Shift+Click Multi-Device Compare (Topology Frontend (Wunschliste, unverändert offen))
- **8. WLAN-Gerät neu verbinden** (mittel, Administratoren). Knopf für hängende oder klebende
  Geräte (`hostapd del_client`). Braucht ein neues Schreibrecht am Router.
  (Ideen aus dem Vergleich mit ähnlicher Software)
- **Störungs-Markierung je Funkmodul statt je Router** (`infra` bei `wifi_radio_change`): bleibt je Router.
      Ein Kanalwechsel entschuldigt Abbrüche 300 Sekunden lang am ganzen Router. Verschwindet ein Client nur
      aus der Liste, ist bei zwei Funkmodulen im selben Band nicht eindeutig, an welchem er hing; derselbe
      Abbruch würde je nach Quelle verschieden gezählt. (Client-Stabilität)
- **W1 Traffic-Auffälligkeiten als Vorfälle in Network Intelligence:** bewusst nicht. Viel Verkehr ist keine
      Störung; ein Vorfall würde den Gesundheitswert senken und Meldungen auslösen. Sie stehen im Tab
      „Anomalien“ und zählen im Security Center als Indikator. (Traffic Analytics)
- **W3 Ein Client-Pseudonym für alle Module:** bewusst nicht. Getrennte Pseudonyme verhindern, dass sich
      Verläufe zweier Module außerhalb von Home Assistant verknüpfen lassen, und ein Wechsel würde den
      gespeicherten Verlauf abschneiden. Wo es nötig ist, ordnet das Panel im Speicher zu. (Traffic Analytics)
- **W6 Stationszähler gemeinsam mit der Funkanalyse lesen:** spart höchstens einen Aufruf je
      WLAN-Schnittstelle in 5 Minuten, und nur wenn zwei ab Werk ausgeschaltete Optionen zugleich an sind.
      (Traffic Analytics)
- **W8 Kabelgeräte in der Client-Stabilität:** am Kabel gibt es weder Signal noch Abbruchgründe, und OpenWrt
      zählt keine Bytes je Kabelgerät. Anwesenheit am Kabel gibt es als eigene Funktion. (Traffic Analytics)
- **B7a Alte Reconnect-Zählung ablösen:** bewusst nicht. Der Sensor `unstable_clients` würde dabei seine
      Bedeutung ändern und ohne die Client-Stabilität ausfallen. Beide Zählungen bleiben. (Client-Stabilität)
- **Nachtruhe als Schalter oder Zeitplan-Helfer in Home Assistant,** damit Automationen sie steuern können.
  Heute gehen Automationen mit den vorhandenen WLAN-Schaltern. (WLAN-Nachtruhe)
- **Grenze:** Den Zeitplan führt Home Assistant aus. Bleibt es dauerhaft aus, bleibt das WLAN aus
  (`docs/wifi-night-rest.md`, „Grenzen“). Ein Zeitplan auf dem Router selbst wäre der Ausweg. (WLAN-Nachtruhe)
