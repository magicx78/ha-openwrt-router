# Router-Optionen erklärt

Diese Seite erklärt jedes Feld unter „Einstellungen → Geräte & Dienste → OpenWrt Router → Konfigurieren“.
Die Vorgaben passen für die meisten. Ausgeschaltet heißt nur, dass eine Zusatzfunktion nicht läuft.
Der Name in Klammern ist der interne Schlüssel, unter dem die Einstellung gespeichert wird.

Beim Hinzufügen eines Routers lassen sich einige dieser Einstellungen von einem vorhandenen übernehmen, siehe
[setup-guide.md](setup-guide.md#einstellungen-von-einem-anderen-router-übernehmen). Benutzername und Passwort änderst du nicht hier,
sondern im Menü des Routers unter „Neu konfigurieren“.

## Nur dieser Router: Grundeinstellungen

### Hinweis auf neue OpenWrt-Versionen (`release_check_enabled`)

Sagt dir, wenn es für diesen Router eine neuere OpenWrt-Version gibt. Installiert wird nichts. Empfehlung: an.

**Einzelheiten:** Standardmäßig an. Zeigt, ob es für diesen Router eine neuere OpenWrt-Version gibt; installiert wird nie etwas. Dafür lädt Home Assistant höchstens einmal am Tag für alle Router zusammen öffentliche Listen von downloads.openwrt.org und vergleicht sie lokal. Angaben über dich, dein Netz oder deine Geräte werden nicht gesendet; wie bei jeder Webabfrage sieht der Server deine öffentliche IP-Adresse. Aus: Der Hinweis dieses Routers ist nicht verfügbar; ist er bei allen Routern aus, wird nichts abgefragt.

### Zugriffsrechte auf dem Router aktuell halten (`acl_auto_deploy`)

Prüft beim Start, ob Home Assistant auf dem Router alles Nötige lesen darf, und erneuert die Rechte-Datei bei Bedarf. Empfehlung: an, sonst können nach Updates Werte fehlen.

**Einzelheiten:** An: Beim Start der Integration wird die Datei mit den Rechten (rpcd-ACL) auf dem Router geprüft und bei Bedarf neu geschrieben, dabei startet rpcd kurz neu. Aus: Die Datei wird nur gelesen. Wirkt ab dem nächsten Laden dieses Eintrags.

### Wartezeit, bis ein Gerät als abwesend gilt (Sekunden) (`away_delay`)

So lange gilt ein Gerät noch als zu Hause, nachdem es das WLAN verlassen hat. Empfehlung: 120. Mehr hilft, wenn ein Handy im Ruhezustand fälschlich als abwesend gilt.

**Einzelheiten:** So lange gilt ein WLAN-Gerät noch als zu Hause, das kein Router mehr meldet. Standard und Minimum 120. Eine längere Zeit hilft bei Handys, die ihr WLAN im Ruhezustand abschalten. Gilt für die Geräte, die dieser Router gefunden hat.

### Dein Internet-Tarif: Download (Mbit/s) (`line_down_mbit`)

Die Download-Geschwindigkeit, die dein Anbieter dir verkauft, zum Beispiel 100. Das Panel warnt dann, wenn dein Anschluss fast voll ist. 0: nicht eingetragen. Empfehlung: beim Hauptrouter eintragen.

**Einzelheiten:** Ohne Eintrag vergleicht die Meldung „Anschluss fast voll“ den Durchsatz mit der Geschwindigkeit der WAN-Buchse. Bei einem Tarif mit 100 Mbit/s an einer Gigabit-Buchse meldet sie sich dann nie. Mit Eintrag warnt sie ab 90 % des Tarifs. Der Wert wird nur gelesen, wenn das Panel offen ist, und geht an keinen Router. Bei einem Router, der kein Hauptrouter ist, hat er keine Wirkung.

### Dein Internet-Tarif: Upload (Mbit/s) (`line_up_mbit`)

Die Upload-Geschwindigkeit deines Tarifs, zum Beispiel 40. 0: nicht eingetragen. Empfehlung: beim Hauptrouter eintragen.

**Einzelheiten:** Wie beim Download, für die Gegenrichtung. Beide Werte sind einzeln möglich: Ist nur einer eingetragen, wird nur diese Richtung gegen den Tarif geprüft.

### Mesh und Uplink dürfen ausgeschaltet werden (`allow_link_off`)

Erlaubt es, die Funkverbindung zwischen Routern auszuschalten. Empfehlung: aus, denn ohne diese Verbindung kann ein Router unerreichbar werden.

**Einzelheiten:** Ab Werk aus. Dann lehnt Home Assistant das Ausschalten der Schalter „Mesh …“, „Uplink …“ und „Ad-hoc …“ mit einer Meldung ab; Einschalten geht immer. Normale WLAN-Namen (Access Point) sind nicht betroffen, auch dann nicht, wenn ein anderer Router darüber verbunden ist. Versucht es eine Automation oder ein Skript, bricht diese Aktion mit einem Fehler ab, und unter „Einstellungen → Reparaturen“ erscheint ein Hinweis mit einem Knopf zum Erlauben. Wirkt sofort.

### Portfreigaben schalten, anlegen und löschen (`port_switches`)

Jede Portfreigabe dieses Routers bekommt einen Schalter, zum Beispiel für Automationen. Administratoren können im Panel außerdem Portfreigaben anlegen, ändern und löschen, auch mit einem Assistenten ([port-openings.md](port-openings.md)). Der Assistent bietet an, die Option einzuschalten. Empfehlung: aus, außer du möchtest Ports aus Home Assistant öffnen und schließen.

**Einzelheiten:** Ab Werk aus. Nur beim Hauptrouter sinnvoll, der ins Internet führt. Ist die Option an, liest Home Assistant die Firewall-Einstellungen alle 10 Minuten, legt je Freigabe einen Schalter an und prüft, ob der Dienst dahinter antwortet. Schalten dürfen nur Administratoren und Automationen. Nach dem Speichern wird der Router kurz neu geladen. Schaltest du die Option aus, verschwinden die Schalter; die Freigaben am Router bleiben, wie sie sind. Mehr dazu: [remote-access.md](remote-access.md).

### VPN-Verbindungen als Ereignis (`vpn_events`)

Meldet je Tunnel, wenn sich ein Gerät per VPN verbindet oder geht. Der Router wird dafür jede Minute gefragt, und im Verlauf steht dann, wer das VPN wann benutzt hat. Empfehlung: aus, außer du willst eine Nachricht.

**Einzelheiten:** Ab Werk aus. „Getrennt“ kommt etwa 10 Minuten, nachdem sich ein Gerät zuletzt gemeldet hat. Adressen und Schlüssel stehen nie im Ereignis. Nach dem Speichern wird der Router kurz neu geladen. Mehr dazu: [remote-access.md](remote-access.md#wer-verbindet-sich-per-vpn).

### Neue Geräte ins VPN holen (`vpn_add_devices`)

Administratoren können im Panel ein Handy oder einen Laptop per QR-Code ins WireGuard holen und wieder entfernen. Wer so einen Code hat, kommt in dein Netz. Empfehlung: nur an, solange du es brauchst.

**Einzelheiten:** Ab Werk aus. Der QR-Code erscheint nur einmal, der private Schlüssel des Geräts wird nirgends gespeichert. Auf dem Router kommt eine Gegenstelle dazu, bestehende Verbindungen laufen weiter. Schaltest du die Option aus, bleiben angelegte Geräte im VPN und lassen sich weiter entfernen. Mehr dazu: [vpn-devices.md](vpn-devices.md).

### Prüfen, ob DuckDNS auf deinen Anschluss zeigt (`ddns_address_check`)

Vergleicht jede halbe Stunde die Adresse deines DuckDNS- oder DynDNS-Namens mit deiner wirklichen Internet-Adresse. Steht noch ein Router davor, fragt Home Assistant dafür seinen eigenen Standort-Dienst. Empfehlung: an.

**Einzelheiten:** Ab Werk an, wirkt nur bei einem Router mit DynDNS-Eintrag. Angaben über dich, dein Netz oder deine Geräte werden nicht gesendet; wie bei jeder Webabfrage sieht der Dienst deine öffentliche IP-Adresse. Schalte es aus, wenn Home Assistant über einen anderen Anschluss ins Internet geht als dieser Router. Mehr dazu: [remote-access.md](remote-access.md#zeigt-dein-internet-name-auf-deinen-anschluss).

### Anwesenheit von Kabelgeräten verfolgen (`wired_presence_devices`)

Gewählte Geräte am Netzwerkkabel zeigen „zu Hause“ oder „abwesend“, wie WLAN-Geräte. Fehlt eines, schalte es ein oder tippe seine MAC-Adresse ein. Empfehlung: nur wählen, was du brauchst, und jedes nur an einem Router.

**Einzelheiten:** Ab Werk ist keines gewählt. Die Liste zeigt die Geräte, die die Router gerade sehen. Fehlt eines, schalte es ein und öffne die Seite neu, oder tippe seine MAC-Adresse ein. Wähle jedes Gerät nur bei einem Router, am besten beim Hauptrouter. Nimmst du ein Gerät aus der Liste, wird sein Tracker gelöscht. Änderungen wirken mit der nächsten Abfrage, meist innerhalb einer Minute. Kein zusätzlicher Router-Aufruf. Mehr dazu: [wired-presence.md](wired-presence.md).

### Wartezeit, bis ein Kabelgerät als abwesend gilt (`wired_presence_away_minutes`)

Dazu kommen etwa 5 Minuten, bis der Router ein stilles Gerät vergisst. Empfehlung: 10. Mehr hilft bei Geräten, die viel schlafen, zum Beispiel Druckern.

**Einzelheiten:** 5 bis 120 Minuten, Vorgabe 10. Der Router selbst vergisst ein stilles Gerät erst nach etwa 5 Minuten; diese Zeit kommt dazu.

## Nur dieser Router: Sicherung der Einstellungen

### Einstellungen des Routers sichern (`config_backup_enabled`)

Speichert die Einstellungen des Routers in Home Assistant. Empfehlung: an, wenn nur du Zugriff auf Home Assistant hast. Achtung: Eine Sicherung enthält alle Passwörter und Schlüssel des Routers.

**Einzelheiten:** Erlaubt das Konfigurations-Backup dieses Routers (alle config.*-Fähigkeiten und die optionale ACL-Stufe „config_backup_read“). Standardmäßig aus. Der Schalter erscheint, sobald ein Konfigurations-Provider (Backup-Engine) installiert ist oder solange er an ist; ohne Provider hat er keine Wirkung. Ausschalten stoppt sofort jedes Backup, jede Prüfung und jeden Vergleich für diesen Router; gespeicherte Versionen bleiben. Achtung: Ein Backup enthält ALLE Router-Geheimnisse: /etc/shadow (Passwort-Hashes aller Router-Logins, auch root), private Schlüssel (SSH-Host-Keys, VPN- und TLS-Schlüssel) sowie die WLAN-, VPN- und DDNS-Passwörter.

### Automatisch sichern (`config_backup_schedule`)

Legt jeden Tag von selbst eine Sicherung an. Empfehlung: täglich, wenn du Sicherungen nutzt.

**Einzelheiten:** Täglich: ein Backup pro Tag zur gewählten Uhrzeit; jeder Router startet mit seinem eigenen festen Versatz von bis zu einer Stunde, so laufen nie alle gleichzeitig. Aus: nur manuelle Backups und Drift-Versionen. Wirkt nur, solange das Konfigurations-Backup eingeschaltet ist.

### Uhrzeit der täglichen Sicherung (`config_backup_time`)

Die Sicherung startet bis zu einer Stunde später, damit nicht alle Router gleichzeitig arbeiten. Empfehlung: nachts.

**Einzelheiten:** Ortszeit von Home Assistant. Ein täglicher Lauf, der verpasst wurde, weil Home Assistant aus war, wird am selben Tag nachgeholt.

### Geänderte Einstellungen bemerken (`config_drift_check`)

Meldet, wenn sich Einstellungen am Router geändert haben, und sichert den neuen Stand. Empfehlung: an, wenn du Sicherungen nutzt.

**Einzelheiten:** Vergleicht den Router mit seiner letzten Version, wenn die abgefragten Daten eine konfigurationsnahe Änderung zeigen (5 Minuten nach der Änderung, höchstens einmal pro Stunde). Eine erkannte Änderung wird als neue Version gespeichert (höchstens vier pro Tag). Aus: keine Drift-Prüfung.

## Nur dieser Router: WLAN genauer messen

### Zusätzliche WLAN-Sensoren anlegen (`extended_wifi_sensors`)

Schaltet viele Einzelwerte je Funkmodul, WLAN-Name und Anschluss als Sensoren ein. Empfehlung: aus, außer du brauchst sie für eigene Karten oder Automationen.

**Einzelheiten:** Schaltet alle Sensoren pro Funkmodul, pro SSID (AP) und pro Port dieses Routers auf einmal ein statt einzeln. Ausschalten deaktiviert nur die Sensoren, die dieser Schalter eingeschaltet hat; selbst deaktivierte Sensoren bleiben unberührt. Wirksam nach etwa 30 Sekunden.

### WLAN-Funkanalyse (`wifi_rf_enabled`)

Zeigt im Panel, wie voll und gestört das WLAN ist, mit Empfehlungen. Am Router wird nichts geändert. Empfehlung: einschalten, wenn das WLAN langsam ist oder abbricht.

**Einzelheiten** (alles dazu: [WLAN-Funkanalyse](wifi-rf.md)): Wertet die WLAN-Funkmodule dieses Routers aus (Auslastung, Rauschen, Konflikte, Client-Qualität, Empfehlungen). Standardmäßig aus. Allein nutzt es nur die Daten, die die Integration ohnehin abfragt, und schickt keine zusätzliche Anfrage an den Router; jede zusätzliche Abfrage hat einen eigenen Schalter. Am Router wird nie etwas geändert und kein Scan gestartet.

### Funkanalyse: Auslastung des Kanals messen (`wifi_rf_get_status`)

Liest zusätzlich, wie stark der Funkkanal belegt ist. Empfehlung: an, wenn du die Funkanalyse nutzt. Ohne sie wirkungslos.

**Einzelheiten:** Liest alle N Abfragen einmal pro Funkmodul hostapd get_status, um die echte Kanalauslastung aus den Belegt-Zählern zu berechnen. Etwa 0,5 KB pro Funkmodul und Abfrage. Wirkt nur mit „WLAN-Funkanalyse“.

### Funkanalyse: Übertragungsfehler je Gerät (`wifi_rf_assoclist`)

Liest zusätzlich, bei welchen Geräten Daten mehrfach gesendet werden müssen. Empfehlung: nur an, wenn einzelne Geräte Probleme machen.

**Einzelheiten:** Liest alle N Abfragen einmal pro Access-Point-Schnittstelle iwinfo assoclist für Wiederholungen, fehlgeschlagene Pakete und Verbindungsdauer der Clients. Etwa 0,9 KB pro verbundenem Client. Wirkt nur mit „WLAN-Funkanalyse“.

### Funkanalyse: erlaubte Kanäle lesen (`wifi_rf_lists_at_start`)

Liest beim Start einmal, welche Kanäle und Sendeleistungen das Gerät erlaubt. Empfehlung: an, wenn du die Funkanalyse nutzt.

**Einzelheiten:** Liest die erlaubten Kanäle und Sendeleistungsstufen jedes Funkmoduls einmal beim Start und danach nur nach einem Kanal- oder Länderwechsel, nie in der normalen Abfrage. Etwa 2-4 KB pro Funkmodul. Wirkt nur mit „WLAN-Funkanalyse“. Der Kanalplan schlägt damit nur Kanäle vor, die das Gerät nutzen darf; ohne die Liste heißt sein Vorschlag „ungeprüft“.

### Funkanalyse: Kanal-Messung (vorbereitet) (`wifi_rf_survey`)

Hat zurzeit keine Wirkung, weil dem Router das nötige Recht fehlt. Empfehlung: aus.

**Einzelheiten:** Spätere Stufe: liest alle N Abfragen iwinfo survey, aber erst nach bestandener Fähigkeitsprüfung. Die aktuelle Router-ACL erlaubt diese Abfrage nicht; ohne das Recht bleibt sie „nicht bereit“, sonst ändert sich nichts. Auf ath10k-Funkmodulen kann ein Survey den Treiber bis zu 3 Sekunden blockieren. Wirkt nur mit „WLAN-Funkanalyse“.

### Funkanalyse: Abstand der Messungen (`wifi_rf_every_n_polls`)

5 heißt: bei jeder fünften Abfrage, also etwa alle 5 Minuten. Empfehlung: 5. Kleinere Werte belasten schwache Router.

**Einzelheiten:** Takt der zusätzlichen Abfragen (1-60, Standard 5). Bei der 60-Sekunden-Abfrage heißt 5 alle 5 Minuten; ein kleineres N liest pro Funkmodul trotzdem höchstens alle 5 Minuten. Die Abfragen pausieren, solange der Router gedrosselt ist oder über den SSH-Rückfall läuft. Kleine Router wie der FRITZ!WLAN Repeater 1750E (54 MB RAM) sollten bei 5 oder mehr bleiben.

## Nur dieser Router: Datenverkehr messen

### Datenverkehr messen (`traffic_enabled`)

Zeigt, wie viel über Internet, Anschlüsse und WLAN-Geräte läuft, und legt Sensoren dafür an. Empfehlung: am Internet-Router an, wenn dich der Verbrauch interessiert.

**Einzelheiten:** Misst den Verkehr dieses Routers (WAN, Ports, Schnittstellen, VLANs, WLAN-Clients) aus den Zählern, die die Integration ohnehin abfragt, zeigt ihn im Tab Traffic Analytics und legt die Traffic-Sensoren an. Standardmäßig aus. Clients erscheinen nur als Pseudonym, nie mit MAC-Adresse oder Hostname. Ausschalten entfernt die Traffic-Entitäten dieses Routers; der gespeicherte Verlauf bleibt erhalten. Jede zusätzliche Abfrage unten hat einen eigenen Schalter.

### Fehlende Werte je WLAN-Gerät ergänzen (`traffic_station_detail`)

Fragt den Router alle 5 Minuten zusätzlich, wenn Werte einzelner Geräte fehlen. Empfehlung: nur an, wenn sie im Panel fehlen.

**Einzelheiten:** Liest iwinfo assoclist je Access-Point-Schnittstelle höchstens alle 5 Minuten, um Client-Zähler zu ergänzen, die in der normalen Abfrage fehlen. Braucht „Datenverkehr messen“ und den Modulschlüssel des Enterprise-Kerns.

### Fehlende Werte je Anschluss ergänzen (`traffic_sysfs_fallback`)

Fragt den Router alle 5 Minuten zusätzlich, wenn Werte einzelner Anschlüsse fehlen. Empfehlung: nur an, wenn sie im Panel fehlen.

**Einzelheiten:** Liest Schnittstellen-Zähler aus /sys/class/net höchstens alle 5 Minuten, nur für Schnittstellen, die die normale Abfrage nicht liefert. Braucht „Datenverkehr messen“.

### Beschleunigung des Routers berücksichtigen (`traffic_offload_probe`)

Prüft alle 6 Stunden, ob der Router Daten an der Zählung vorbeileitet. Dann weist das Panel darauf hin. Empfehlung: an, wenn die Mengen zu klein wirken.

**Einzelheiten:** Liest die Firewall-Einstellung für Flow-Offloading (uci get) alle 6 Stunden, weil ausgelagerter Verkehr manche Zähler umgeht. Braucht „Datenverkehr messen“.

### Wie lange Werte aufgehoben werden (`traffic_history_profile`)

Kompakt hebt Tageswerte 31 Tage auf, Standard 90 Tage. Das größte Profil gilt für alle Router. Empfehlung: Kompakt.

**Einzelheiten:** Kompakt (Standard): 5-Minuten-Werte für 6 Stunden, stündlich für 14 Tage, täglich für 31 Tage, kein Client-Verlauf auf der Platte. Standard: 5-Minuten-Werte für 1 Tag, stündlich für 14 Tage, täglich für 90 Tage, Client-Verlauf bleibt (täglich für 30 Tage); braucht mehr Speicher. Es gilt das tiefste Profil unter den Routern mit eingeschalteter Traffic-Analyse, für die ganze Flotte.

## Nur dieser Router: für Fortgeschrittene

### Andere Router schalten ihr WLAN mit (`follow_master_enabled`)

Schaltest du ein WLAN an diesem Router ein oder aus, folgen die gewählten Router. Welche, fragt der nächste Schritt. Empfehlung: aus, außer du willst zum Beispiel das Gäste-WLAN überall zugleich schalten.

**Einzelheiten:** Standardmäßig aus. An: Nach dem Speichern fragt ein zweiter Schritt, welche Router diesem folgen und welche WLAN-Netze. Wird ein solches Netz hier geschaltet (in Home Assistant oder direkt am Router), schaltet dasselbe Netz auf jedem Folger nacheinander mit. Wieder aus: Nichts folgt mehr; die gewählten Router und Netze bleiben gespeichert. Keine neuen Entitäten.

### Zusatzdaten für die Fehlersuche (`topology_port_debug`)

Liefert Rohdaten zur Zuordnung der Anschlüsse mit. Empfehlung: aus, außer jemand bittet dich bei einer Fehlersuche darum.

**Einzelheiten:** Rohe Port-Zuordnungsdaten (FDB/DHCP/ARP-Treffer und Zuordnungsgründe) im Topology-Snapshot-Endpoint mitliefern. HA-Diagnostics bleiben immer redacted.

## Für alle Router gemeinsam

### Neue OpenWrt-Router automatisch finden (`discovery_auto`)

Home Assistant sucht selbst nach neuen OpenWrt-Routern und bietet sie unter „Entdeckt“ an, du gibst nur noch das Passwort ein. Empfehlung: an. Aus wird kein Router mehr angeboten, von Hand hinzufügen geht weiter.

**Einzelheiten:** Standardmäßig an, ein Schalter für alle Router. Jeder Kandidat wird vor der Karte ohne Passwort geprüft. Kein Netzwerk-Scan, gefragt werden nur Geräte mit einem Zeichen für OpenWrt oder von einem Router-Hersteller. Was gefunden wird und was nicht, steht in [discovery.md](discovery.md). Der frühere Schalter je Router (`discovery_suggest`) zählt nicht mehr.

### Panel für alle Benutzer öffnen (`topology_panel_all_users`)

Auch Benutzer ohne Administratorrechte sehen dann das Panel mit allen Geräten und Adressen im Heimnetz. Ein Router mit dieser Wahl genügt, zum Schließen muss sie bei allen aus sein. Empfehlung: aus.

**Einzelheiten:** Macht das Seitenleisten-Panel „Netzwerk“ und seine Snapshot-API für alle Home-Assistant-Benutzer verfügbar, nicht nur für Administratoren. Die Topologie enthält DHCP-Leases, ARP-/Switch-Tabellen, die WAN-IP und DDNS-Angaben. Das Panel gilt für alle Router gemeinsam: Es ist für alle Benutzer offen, sobald ein Router diese Option aktiviert hat.

### Zeitreise: Ereignisse aufzeichnen (`time_machine_enabled`)

Hält 14 Tage lang fest, wann etwas ausgefallen ist oder sich geändert hat. Ohne zusätzliche Abfragen am Router. Empfehlung: an, wenn du Störungen später nachsehen willst.

**Einzelheiten:** Ein Schalter für die ganze Flotte: hier umgeschaltet gilt er für jeden Router. Zeigt vergangene Ereignisse auf einer Zeitleiste im Panel: die der vorhandenen Module (Audit-Protokoll, Konfigurationsversionen, Netzwerk-Intelligenz, Security Center) und einen eigenen Verlauf von Ausfällen, Lücken, Funk-, Uplink- und Konfigurationsänderungen, 14 Tage lang in einem eigenen Speicher (höchstens 15000 Marken, 2,5 MB). Standardmäßig aus. Keine zusätzliche Router-Abfrage. MAC-Adressen, IP-Adressen, Hostnamen und SSIDs werden nie gespeichert; MAC-Adressen, IP-Adressen und SSIDs werden nie angezeigt. Einen Hostnamen sehen nur Administratoren, nur bei eingeschalteten Client-Verläufen und nur, solange Client-Stabilität den Client noch kennt. Benutzer ohne Administratorrechte sehen nur Infrastruktur und Störungen, und nur solange das Panel für alle Benutzer geöffnet ist. Ausschalten beendet die Aufzeichnung und löscht sofort alle gespeicherten Client-Verläufe, auch wenn der Schalter für Client-Verläufe an bleibt. Der Verlauf von Ausfällen, Lücken und Änderungen bleibt gespeichert; solange die Zeitreise aus ist, wird er nicht gekürzt, erst nach dem nächsten Einschalten wieder auf 14 Tage.

### Zeitreise: auch WLAN-Geräte aufzeichnen (`time_machine_clients`)

Hält zusätzlich fest, welches Gerät wann mit welchem Router verbunden war. Nur Administratoren sehen das. Empfehlung: aus, außer du suchst einen Fehler. Ausschalten löscht diese Aufzeichnung.

**Einzelheiten:** Eigener Schalter, einer für die ganze Flotte, standardmäßig aus; wirkt nur, solange die Zeitreise an ist und Client-Stabilität läuft. Zeichnet 14 Tage lang auf, welcher Client wann mit welchem Router und Band verbunden war, Roaming und Trennungen. Clients werden nur als Pseudonym (tmc_…) gespeichert, nie mit MAC, IP-Adresse, Hostname oder SSID; höchstens 200 Marken je Client und Tag. Nur Administratoren sehen Client-Verläufe; der aktuelle Hostname wird ihnen gezeigt, solange Client-Stabilität den Client noch kennt. Ausschalten löscht alle gespeicherten Client-Verläufe.

### Selbstheilung: Störungen beobachten (`self_healing_enabled`)

Erkennt Störungen und zeigt, was hilft. An den Routern wird nichts geändert. Empfehlung: an.

**Einzelheiten:** Ein Schalter für die ganze Flotte: hier umgeschaltet gilt er für jeden Router. Standardmäßig an. Nur beobachten: Zeichnet die Wurzelvorfälle der Netzwerk-Intelligenz auf, analysiert sie und zeigt Empfehlungen. Diese Version ändert nie etwas an einem Router: keine eigene Router-Abfrage, keine Reparatur, nichts geschieht von selbst. Dazu kommen ein nur lesender Tab „Self-Healing“ im Panel (seine Daten auch über die Schnittstelle des Panels lesbar), nur lesende Entitäten (sieben für die ganze Flotte und je Router ein Modus-Sensor) und ein Ereignis für jede neue Empfehlung. Gespeichert werden nur Router-Kennungen, Vorfall-Kennungen und Ursachen-Codes, nie MAC-Adressen, IP-Adressen, Hostnamen oder Client-Namen, in einem eigenen Speicher (höchstens 500 Einträge, 1 MB). Nur Administratoren sehen die Einträge; andere Benutzer sehen nur Zahlen, und nur solange das Panel für alle Benutzer geöffnet ist. Drücke auf die vorhandenen Knöpfe und Schalter für Neustart, Dienste und WLAN werden im Audit-Log festgehalten, auch mit diesem Schalter aus; während einer Reparatur würden sie abgelehnt, diese Version startet aber keine. Ausschalten beendet das Modul und entfernt seine Entitäten; die gespeicherten Einträge bleiben.

### KI-Assistenten dürfen Netzwerkdaten lesen (`llm_connector_enabled`)

Ein KI-Programm, das du selbst verbindest, kann Fragen zum Netzwerk beantworten, aber nichts ändern. Namen und Adressen deiner Geräte gehen dabei an dessen Anbieter. Empfehlung: aus, wenn du das nicht nutzt. [Text zum Verbinden](../README.md#-mit-ki-hilfe-installieren)

**Einzelheiten:** Ein Schalter für die ganze Flotte, standardmäßig aus; nur sichtbar, wenn Home Assistant die nötigen LLM-Funktionen hat (2026.11 oder neuer). An: meldet die nur lesende LLM-Schnittstelle „openwrt_router“ mit sieben Werkzeugen an (Überblick, Router-Details, Gerät finden, Clients, Funkplan, Vorfälle, Self-Healing-Status), nur für Administratoren, zum Beispiel für einen MCP-Client wie Claude Desktop oder Claude Code. Den Client nur mit /api/mcp/openwrt_router verbinden (mit OAuth), nicht mit dem allgemeinen MCP-Zugang. Die Werkzeuge fragen nie einen Router ab und ändern nichts; sie lesen nur die Daten, die die Integration schon hat. Achtung: Jede Antwort geht an den Anbieter des verwendeten Sprachmodells (Hostnamen und IP-Adressen im Klartext, MAC-Adressen nur als Pseudonym). Ein lokales Modell schützt am besten. Nicht im selben Client mit Werkzeugen kombinieren, die etwas ändern können: Netzwerkdaten können Text enthalten, der das Modell lenken will. Ein eigener Administrator-Benutzer für den Client wird empfohlen. Aufrufe werden stündlich im Audit-Log gezählt; höchstens 30 Aufrufe pro Minute und Benutzer.

### KI-Assistenten dürfen auch Aktionen ausführen (`llm_actions_enabled`)

Über eine zweite Adresse kann das KI-Programm dann auch handeln: WLAN-Netze schalten, Geräte aufwecken, Sicherungen anlegen, Dienste und Router neu starten. Wirkt nur, solange die Option darüber an ist. Empfehlung: aus, wenn du das nicht brauchst.

**Einzelheiten:** Ein Schalter für die ganze Flotte, standardmäßig aus. An: meldet zusätzlich die LLM-Schnittstelle „openwrt_router_control“ an (Adresse /api/mcp/openwrt_router_control, nur für Administratoren) mit allen lesenden Werkzeugen und zehn Aktionen. /api/mcp/openwrt_router bleibt immer nur lesend. Aktionen, die Verbindungen trennen, nennen zuerst die Folge und laufen erst nach einer Bestätigung. Jede Aktion steht einzeln im Audit-Log; höchstens 20 in zehn Minuten je Benutzer. Alle Aktionen und Grenzen: [LLM-Konnektor](llm-connector.md#aktionen).

### Router-Backup herunterladen: ein zweiter Admin muss zustimmen (`export_second_admin`)

Wer eine Sicherung herunterladen will, kann das nicht mehr selbst freigeben. Ein anderer Administrator muss im Panel zustimmen. Empfehlung: aus, außer mehrere Personen verwalten dein Home Assistant.

**Einzelheiten:** Ein Schalter für die ganze Flotte, standardmäßig aus; er erscheint zusammen mit den Feldern der Sicherung. Gilt für das Archiv, den UCI-Snapshot und die Bestandsaufnahme. Wer den Antrag stellt, kann ihn zurückziehen, aber nicht freigeben; nur er kann die Datei danach herunterladen. Der Antrag gilt 15 Minuten. Gibt es keinen zweiten aktiven Administrator, wird der Antrag gleich mit einem Hinweis abgelehnt. Für schon gestellte Anträge gilt die Regel vom Zeitpunkt des Antrags. Grenze: Ein Administrator kann diesen Schalter auch wieder ausschalten und hat mit genug Zugriff auf den Server ohnehin die Dateien. Der Schalter schützt vor Versehen und macht einen Export für andere sichtbar, er hält einen böswilligen Administrator nicht auf.
