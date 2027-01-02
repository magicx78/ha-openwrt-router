<p align="center">
  <img src="docs/images/readme-banner.svg" alt="OpenWrt Router – Dein Netzwerk. Dein Home Assistant." width="100%">
</p>

<p align="center">
  <strong>Dein OpenWrt-Netzwerk im Blick – direkt in Home Assistant.</strong><br>
  Eine Community-Integration für Router, Access Points und verbundene Geräte.
</p>

<p align="center">
  <a href="https://github.com/magicx78/ha-openwrt-router/releases/latest"><img src="https://img.shields.io/github/v/release/magicx78/ha-openwrt-router?label=RELEASE&amp;color=aaff00&amp;labelColor=060412" alt="Aktueller Release"></a>
  <a href="https://github.com/magicx78/ha-openwrt-router"><img src="https://img.shields.io/badge/HACS-CUSTOM-aaff00?labelColor=060412" alt="HACS Custom Repository"></a>
  <a href="https://github.com/magicx78/ha-openwrt-router/actions/workflows/tests.yaml"><img src="https://img.shields.io/github/actions/workflow/status/magicx78/ha-openwrt-router/tests.yaml?branch=main&amp;label=TESTS&amp;labelColor=060412&amp;color=00ffaa" alt="Tests"></a>
  <a href="https://github.com/magicx78/ha-openwrt-router/issues"><img src="https://img.shields.io/badge/COMMUNITY-WELCOME-ff0088?labelColor=060412" alt="Community willkommen"></a>
</p>

<p align="center">
  <a href="#01--kurz-gesagt">Kurz gesagt</a> ·
  <a href="#so-sieht-es-aus">Bilder</a> ·
  <a href="#03--installation">Installation</a> ·
  <a href="#04--projektstand">Projektstand</a> ·
  <a href="#05--mitmachen">Mitmachen</a> ·
  <a href="https://github.com/magicx78/ha-openwrt-router/blob/main/INSTALL.md">Dokumentation</a>
</p>

![Ansicht „Einfach“: Alles in Ordnung, das Internet läuft und alle Router antworten](docs/images/panel/einfach.png)

<p align="center"><sub>Alle Bilder auf dieser Seite zeigen erfundene Beispieldaten.</sub></p>

---

## `01 /` Kurz gesagt

**OpenWrt** ist ein freies Betriebssystem für Router. **OpenWrt Router** holt deine OpenWrt-Geräte in Home Assistant: Du siehst auf einen Blick, ob Internet und WLAN laufen, welches Gerät wo hängt und was bei einem Problem zu tun ist.

- **Du kennst dich mit Netzwerken nicht aus?** Die Ansicht **„Einfach“** erklärt alles in Alltagssprache und sagt dir, was du tun kannst. Fachbegriffe erklären sich beim Antippen.
- **Du bist Profi?** **„Experte“** zeigt alle Werte und Werkzeuge: Topologie, VLANs, Kanäle, Verlauf, Firewall-Zonen und mehr. Ein Tipp wechselt die Ansicht.
- **Deine Daten bleiben bei dir.** Home Assistant spricht direkt mit deinen Routern, ohne Cloud und ohne Konto. Nach außen gehen nur wenige, beschriebene Abfragen, zum Beispiel die Liste neuer OpenWrt-Versionen. Der KI-Zugang ist ab Werk aus.
- **Nichts passiert heimlich.** Was am Router schreibt, geschieht erst, wenn du es einschaltest oder antippst.

**In vier Schritten dabei**

1. Prüfen: Auf dem Router läuft OpenWrt, und du hast Home Assistant ab 2026.2.
2. Installieren: [über den Marketplace oder HACS](#über-den-marketplace-oder-hacs).
3. Hinzufügen: Der [Startassistent](docs/setup-guide.md) fragt nur Adresse und Passwort. Weitere Router im Netz [erkennt Home Assistant von selbst](docs/discovery.md).
4. In der Seitenleiste das Netzwerk-Panel öffnen und „Einfach“ wählen.

Du möchtest dabei an die Hand genommen werden? [Hier gibt es einen fertigen Text](#-mit-ki-hilfe-installieren) für eine KI deiner Wahl, die dich Schritt für Schritt begleitet.

*In English: this integration brings your OpenWrt routers and access points into Home Assistant, with a simple view in plain words and an expert view with every detail. The panel speaks German and English; an [installation prompt in English](#-mit-ki-hilfe-installieren) is included.*

### So sieht es aus

<table>
<tr>
<td width="33%" valign="top"><img src="docs/images/panel/einfach-handy.png" alt="Läuft alles?"><br><strong>Läuft alles?</strong><br>Eine Seite, eine Antwort. Grün heißt: nichts zu tun.</td>
<td width="33%" valign="top"><img src="docs/images/panel/problem.png" alt="Was ist los?"><br><strong>Was ist los?</strong><br>Bei einem Problem steht da, was betroffen ist und was du tun kannst.</td>
<td width="33%" valign="top"><img src="docs/images/panel/notfallblatt.png" alt="Notfallblatt"><br><strong>Notfallblatt</strong><br>Zum Ausdrucken, für den Tag, an dem gar nichts mehr geht. <a href="docs/emergency-sheet.md">Mehr</a></td>
</tr>
<tr>
<td width="33%" valign="top"><img src="docs/images/panel/freigaben-assistent.png" alt="Portfreigaben mit Assistent"><br><strong>Portfreigaben mit Assistent</strong><br>Du sagst, was du erreichen willst, die Ports trägt er selbst ein. Bei Riskantem zeigt er zuerst den sicheren Weg. <a href="docs/port-openings.md">Mehr</a></td>
<td width="33%" valign="top"><img src="docs/images/panel/firewall.png" alt="Netze trennen (Firewall)"><br><strong>Netze trennen (Firewall)</strong><br>Kommen Gäste an deine Computer? Ein Schalter je Zeile, jede Änderung läuft erst drei Minuten auf Probe. Ab Werk wird nur gelesen. <a href="docs/firewall.md">Mehr</a></td>
<td width="33%" valign="top"><img src="docs/images/panel/dhcp.png" alt="Adressen im Netz (DHCP)"><br><strong>Adressen im Netz (DHCP)</strong><br>Welches Gerät hat welche Adresse, und soll es immer dieselbe sein? Ein Schalter am Gerät genügt; den Bereich ändern ist noch gesperrt. <a href="docs/dhcp.md">Mehr</a></td>
</tr>
<tr>
<td width="33%" valign="top"><img src="docs/images/panel/was-waere-wenn.png" alt="Was wäre, wenn …"><br><strong>Was wäre, wenn …</strong><br>Einen Router antippen und vorher sehen, was ohne ihn ausfällt. Abgeschaltet wird nichts. <a href="docs/router-outage.md">Mehr</a></td>
<td width="33%" valign="top"><img src="docs/images/panel/aenderungen.png" alt="Rückgängig"><br><strong>Rückgängig</strong><br>Was am Netz geändert wurde, von wem, und mit einem Tipp zurück. <a href="docs/changes.md">Mehr</a></td>
<td width="33%" valign="top"><img src="docs/images/panel/urlaub.png" alt="Urlaubsmodus"><br><strong>Urlaubsmodus</strong><br>Ein Tipp vor der Reise: unnötige WLANs aus, gewählte Zugänge zu, nur noch wichtige Meldungen. <a href="docs/vacation-mode.md">Mehr</a></td>
</tr>
<tr>
<td width="33%" valign="top"><img src="docs/images/panel/neue-geraete.png" alt="Neues Gerät klopft an"><br><strong>Neues Gerät klopft an</strong><br>Ein unbekanntes Gerät ist im Netz: erlauben, ins Gäste-WLAN oder nicht erlauben? <a href="docs/new-devices.md">Mehr</a></td>
<td width="33%" valign="top"><img src="docs/images/panel/sorgenkinder.png" alt="Sorgenkinder"><br><strong>Sorgenkinder</strong><br>Welche Geräte immer wieder rausfliegen, warum, und was hilft. <a href="docs/trouble-devices.md">Mehr</a></td>
<td width="33%" valign="top"><img src="docs/images/panel/freigaben.png" alt="Aus dem Internet erreichbar"><br><strong>Aus dem Internet erreichbar</strong><br>Welche Türen offen sind und welche davon ein Risiko ist. <a href="docs/port-openings.md">Mehr</a></td>
</tr>
</table>

**Für Profis:** Router, Switch und Verbindungen von Buchse zu Buchse in der Ansicht „Experte“.

![Topologie in der Ansicht „Experte“: Hauptrouter mit Buchsen, Auslastung und Switch](docs/images/panel/topologie.png)

> [!IMPORTANT]
> **Wir lernen noch – und freuen uns über Hilfe!** Wir sind Anfänger und entwickeln dieses Projekt mit viel Neugier, Ausprobieren und Unterstützung durch KI: eben **Vibe Coding**. Das Projekt wächst aktiv weiter. Fehler, Verbesserungsideen, Code-Reviews und freundliche Hinweise sind ausdrücklich willkommen.

### Alle Funktionen auf einen Blick

<details>
<summary><strong>Liste aufklappen</strong></summary>

| | Was dich erwartet |
| :--- | :--- |
| 🕸️ **Netzwerk-Topologie** | Eine interaktive Karte für Gateway, Access Points, Verbindungen und Clients. |
| 📊 **Monitoring** | Sensoren für Systemzustand, Netzwerkverkehr, WLAN und weitere Routerdaten. |
| 📡 **WLAN & Geräte** | Verbundene Clients und Gerätestatus im Blick, Geräte ohne Namen mit Hersteller; WLAN-Funktionen steuern. |
| 🩺 **Netzwerkdiagnose** | Ereignisse, Vorfälle und Health-Scores helfen bei der Fehlersuche. |
| 🗂️ **Konfiguration** | Optionale Backups, Versionsvergleich und Erkennung von Änderungen. |
| 🛡️ **Security Center** | Optionale, beobachtende Sicherheitshinweise, in „Einfach“ mit Rat in Alltagssprache. |
| 🔎 **Network Diagnostics** | Optionale Prüfung der Kette Router, Gateway, WAN, Internet und DNS (Panel: „Netzwerkdiagnose“). |
| 📈 **Traffic Analytics** | Optionale Verkehrsanalyse je Router: WAN, Ports, VLANs, WLAN-Clients, Verlauf und Auffälligkeiten. |
| 📶 **WiFi Intelligence** | Optionale Funkanalyse und ein Kanalplan mit Vorschlag für alle Router; Kanäle stellt nur die automatische Kanalwahl um, ab Werk aus. |
| 🎚️ **WLAN-Abstimmung** | Alle Router als ein WLAN: sichere Reihenfolge von Kanalwechseln, Nachbar-WLANs je Kanal, gemessene Überschneidungen, Hinweise zu Kanalbreite, Sendeleistung und Roaming, dazu je WLAN die Prüfung, ob 802.11r, k und v auf allen Routern zusammenpassen ([docs/wifi-roaming.md](docs/wifi-roaming.md)). Automatische Kanalwahl: ab Werk aus, ein Administrator schaltet sie ein; dann höchstens ein sicherer Kanalwechsel je Nacht, mit Nachprüfung und Rückweg; dazu gehört, ein 160 MHz breites 5-GHz-Funkmodul auf 80 MHz zu stellen, wenn das eine Überschneidung wegnimmt ([docs/wifi-tuning.md](docs/wifi-tuning.md)). |
| 📍 **Geräte am besten Router** | Welche Geräte an einem anderen Router besseren Empfang hätten oder sich ständig neu anmelden, was man tun kann, und ob es am Router oder am Gerät liegt; nur Anzeige ([docs/router-choice.md](docs/router-choice.md)). |
| 🩹 **Sorgenkinder** | Welche WLAN-Geräte immer wieder rausfliegen, mit Grund oder Vermutung und einem Rat; schlafende Geräte und Router-Wechsel zählen nicht; nur Anzeige ([docs/trouble-devices.md](docs/trouble-devices.md)). |
| 🚶 **Hilfe beim Aufstellen** | Mit dem Handy durchs Haus gehen: Empfang je Raum in Worten, live dazu Durchsatz, Antwortzeit und Jitter, Vergleich vorher und nachher, und wo ein weiterer Router hilft. Gemessen vom Router, nur lesend, nur für Administratoren ([docs/router-placement.md](docs/router-placement.md)). |
| 🔮 **Was wäre, wenn** | Einen Router antippen und vorher sehen, was ohne ihn ausfällt: Internet, andere Router, Geräte, und wer vermutlich wechselt. Sicheres und Vermutetes getrennt, dazu die beste Reihenfolge für Neustart oder Update; nur Anzeige ([docs/router-outage.md](docs/router-outage.md)). |
| 🚪 **Portfreigaben** | Was ist aus dem Internet erreichbar, und ist das ein Risiko? Portweiterleitungen, Firewall-Regeln und UPnP des Internet-Routers in Alltagssprache und mit allen Einzelheiten. Ein Assistent richtet Zugänge für Home Assistant, Spielkonsolen, Plex und andere ein, trägt die Ports selbst ein und zeigt bei Riskantem zuerst den sicheren Weg; Gelöschtes lässt sich zurückholen. Nur für Administratoren ([docs/port-openings.md](docs/port-openings.md)). |
| 🧱 **Firewall** | Welches Netz darf wohin (Heimnetz, Gäste, Smart Home, VPN, Internet), ist das sicher, und was ist zu tun? Ein Schalter je Zeile, für alle Router zugleich; in „Experte“ Zonen, Weiterleitungen und Regeln je Router. Jede Änderung läuft erst drei Minuten auf Probe; ab Werk wird nur gelesen; nur für Administratoren ([docs/firewall.md](docs/firewall.md)) |
| 🧭 **Adressen im Netz (DHCP)** | Welches Gerät welche Adresse hat, über alle Router, mit Warnungen bei zwei Verteilern oder doppelten Adressen. Feste Adressen je Gerät (ab Werk aus), Bereich und Optionen noch gesperrt; nur für Administratoren ([docs/dhcp.md](docs/dhcp.md)). |
| ↩️ **Rückgängig** | Liste aller Änderungen am Netz über Home Assistant, mit einem Knopf zum Zurücknehmen; nur für Administratoren ([docs/changes.md](docs/changes.md)). |
| 🏖️ **Urlaubsmodus** | Ein Tipp vor der Reise: unnötige WLANs aus, gewählte Portfreigaben zu, nur wichtige Nachrichten; ab Werk aus ([docs/vacation-mode.md](docs/vacation-mode.md)). |
| ♻️ **Router ersetzen** | Ein neuer Router übernimmt die Aufgaben eines defekten aus der Sicherung, auch als anderes Modell. Die Vorschau geht, das Umstellen ist noch gesperrt; nur für Administratoren ([docs/replace-router.md](docs/replace-router.md)). |
| 🔌 **Fernzugriff schalten** | WireGuard, DuckDNS (DynDNS) und vorhandene Portfreigaben: läuft, gestört oder aus, dazu Schalter für Panel, Dashboards und Automationen, für alles zusammen und einzeln je DuckDNS-Eintrag, VPN-Zugang und Portfreigabe, und fertige Benachrichtigungen, Öffnen nur für eine Zeit, Prüfung, ob der Internet-Name stimmt ([docs/remote-access.md](docs/remote-access.md)) |
| 📜 **Protokoll** | Was im Netz passiert ist, an einer Stelle und mit Suche: Meldungen der Router, Änderungen, Ausfälle, Störungen. Auf Wunsch hebt Home Assistant die Router-Meldungen auf (ab Werk aus) und lässt eine KI darin lesen; nur für Administratoren ([docs/log.md](docs/log.md)). |
| 🕰️ **Zeitreise** | Optionaler Verlauf über alle Module: Ereignisse, Zustand zu einem Zeitpunkt und Vergleich (ab 1.50.0). |
| 🩹 **Self-Healing** | Zeigt, welche Reparatur zu einem Vorfall passen würde; nur beobachten (ab 1.53.0). Eine Wahl für alle Router; Reparieren ist gesperrt, außer für einzelne Router im überwachten Test. |
| 🔌 **Verwalteter Switch** | Optional ein Switch per SNMP v2c, nur lesend: Ports, Link, Raten, Platz in der Topologie (ab 1.54.0). |
| 👑 **Master-Router** | Optional schalten gewählte Router ein WLAN-Netz (etwa das Gast-WLAN) mit, wenn du es am Master schaltest (ab 1.55.0). |
| 🔍 **Automatische Erkennung** | Neue OpenWrt-Router im LAN erscheinen von selbst unter „Entdeckt“; du gibst nur noch das Passwort ein ([Einzelheiten](docs/discovery.md)). |
| 🤖 **LLM-Konnektor** | Optional beantwortet ein Sprachmodell Fragen zum Netzwerk, nur lesend (ab 1.59.6). Mit einem zweiten Schalter kann es auch handeln, zum Beispiel ein WLAN schalten oder ein Gerät wecken. |

</details>

Welche Daten verfügbar sind, hängt unter anderem vom Router, seinen Berechtigungen und der Einrichtung ab.

## `02 /` Ein Netzwerk. Mehr Überblick.

### 🕸️ Topologie-Panel

Die Netzwerkansicht zeigt Router und Access Points, ihre Verbindungen und Clients. Suche, Filter und Detailansichten helfen dabei, einzelne Geräte näher zu betrachten. Unterstützt werden unter anderem Ansichten für Status, VLANs und Datenverkehr.

Seit 1.59.0 haben Gateway und alle Access Points dieselbe **Router-Karte**: Status, LAN/WAN/Uptime, CPU und RAM mit Verlauf, VLANs, eine Kachel je echter Buchse (WLAN-, Tunnel- und interne Schnittstellen zählen seit 1.59.1 nicht mehr) und eine gezeichnete Rückseite mit Buchsen und LEDs (leere Buchsen bleiben dunkel). Jeder Router hat genau einen Uplink, gemessen geht vor abgeleitet; eine Verbindung ohne belegte Richtung steht als „Richtung unbekannt“ in der Verkabelung. **Kabel laufen von Buchse zu Buchse** und lassen sich antippen. **Router lassen sich verschieben** (Maus, Finger, Pfeiltasten); die Anordnung merkt sich der Browser, und ein Administrator kann sie „Für alle speichern“. Animationen lassen sich in der Statusleiste abschalten. Die Switch-Karte bleibt, wie sie ist.

Das Panel trägt das IoT-OWL-Design (dunkel, Acid-Grün, Syncopate, Barlow, JetBrains Mono); die Schriften liefert die Integration selbst mit, das Panel lädt nichts aus dem Internet. Vorher/Nachher-Bilder: [`docs/images/owl-brand/`](docs/images/owl-brand/). Noch offen: ein Symbol oder Text neben den Statusfarben für farbenblinde Nutzer.

**Zwei Ansichten:** „Einfach“ zeigt auf einer Seite in Alltagssprache, ob Internet und Router laufen, was bei einem Problem zu tun ist und wo ein Gerät hängt (Suche nach Name, MAC- oder IP-Adresse). „Experte“ ist das volle Panel mit allen Werten und Werkzeugen. „Einfach“ zeigt offen nur Zustand, Probleme und Geräte; jedes weitere Thema ist eine Zeile zum Aufklappen, die nach oben rückt, wenn dort etwas zu tun ist. Gewechselt wird oben im Panel; Administratoren werden beim ersten Öffnen einmal gefragt, alle anderen starten mit „Einfach“. Mehr dazu: [`docs/panel-views.md`](docs/panel-views.md).

**Für Laien und Fachleute:** „Einfach“ fragt „Was möchtest du tun?“ und öffnet die passende Stelle, erklärt Fachwörter unter jeder Karte und führt mit einem Tipp zur passenden Stelle in „Experte“. „Experte“ geht ganz ohne Maus, lässt Listen sortieren und speichert Clients, Geräte und Alarme als CSV. Fehlermeldungen stehen in Alltagssprache da, die technische Angabe lässt sich aufklappen. Mehr dazu: [`docs/panel-views.md`](docs/panel-views.md) und [`docs/panel-look.md`](docs/panel-look.md).

**Deutsch und Englisch:** Panel und Dashboard-Karten folgen der Sprache deines Home-Assistant-Profils, alle anderen Sprachen sehen Englisch. *The panel and the dashboard cards follow the language of your Home Assistant profile: German or English.* Mehr dazu: [`docs/panel-language.md`](docs/panel-language.md).

**Fachbegriffe:** Gepunktet unterstrichene Wörter wie dBm, Kanal oder VLAN erklären sich beim Antippen in Alltagssprache, auf Deutsch oder Englisch ([`docs/panel-glossary.md`](docs/panel-glossary.md)).

**Geräteakte:** Administratoren geben jedem Gerät einen eigenen Namen, eine Art, einen Besitzer und eine Notiz. Der Name erscheint im ganzen Panel und in den Karten. Gespeichert wird nur in Home Assistant. Mehr dazu: [`docs/device-records.md`](docs/device-records.md).

**Gerät aufwecken:** Ein Knopf in der Geräteliste weckt einen ausgeschalteten Computer oder Netzwerkspeicher (Wake-on-LAN). Das Signal sendet Home Assistant, nicht der Router; es reicht nur im selben Netz, und das Gerät muss es unterstützen. Mehr in [docs/device-records.md](docs/device-records.md#gerät-aufwecken).

**Gäste-WLAN mit QR-Code:** „Einfach“ zeigt vorhandene Gäste-WLANs. Gibt ein Administrator eines frei, erscheint auf Antippen ein QR-Code zum Verbinden, auf Wunsch auch für andere Benutzer des Panels. Für WLANs, die ins Heimnetz führen, gibt es keinen. Mehr dazu: [`docs/guest-wifi.md`](docs/guest-wifi.md).

**WLAN-Passwort überall ändern:** Einmal eingeben, alle Router übernehmen es, und das Panel zeigt, welche Geräte danach noch fehlen. Klappt es nicht auf allen Routern, holt jeder von selbst das alte Passwort zurück. Das jetzige Passwort lässt sich anzeigen, und beim gleichen Passwort warnt die Karte. Mehr dazu: [`docs/wifi-password.md`](docs/wifi-password.md).

**Adressen im Netz (DHCP):** Welches Gerät hat welche Adresse, über alle Router zusammen, mit Warnungen bei zwei Verteilern, knappem Bereich oder doppelten Adressen. „Immer dieselbe Adresse“ ist ein Schalter in der Zeile des Geräts; Experten stellen Bereich, Gültigkeit, DNS, Optionen und IPv6 je Netz und Router ein. Feste Adressen gehen, sobald du „Änderungen erlauben“ einschaltest; Bereich und Optionen sind noch gesperrt und zeigen nur eine Vorschau. Mehr dazu: [`docs/dhcp.md`](docs/dhcp.md).

**Router ersetzen (Umstellen noch gesperrt):** Geht ein Router kaputt, übernimmt ein neuer seine Aufgaben aus der letzten Sicherung, auch wenn er ein anderes Modell ist: Netze, WLANs mit Passwörtern, Adressen, Portfreigaben. Vorher zeigt eine Vorschau, was übernommen wird und was von Hand bleibt; klappt es nicht, geht der neue Router von selbst zurück. Name, Verlauf und Automationen bleiben erhalten. Mehr dazu: [`docs/replace-router.md`](docs/replace-router.md).

**WLAN-Nachtruhe:** Gewählte WLANs, zum Beispiel das Gäste-WLAN, gehen nachts aus und morgens von selbst wieder an, auch wenn Home Assistant oder ein Router zwischendurch aus war. Ab Werk aus. Vor dem Einschalten warnt die Karte, wenn Kameras oder andere Smart-Home-Geräte in dem WLAN hängen; Verbindungen zwischen Routern bleiben immer an. Mehr dazu: [`docs/wifi-night-rest.md`](docs/wifi-night-rest.md).

**Neues Gerät klopft an:** Kommt ein unbekanntes Gerät ins Netz, fragt dich dein Handy: Erlauben, Gäste-WLAN oder Sperren? Handys, die nur ihre Adresse wechseln, melden sich nicht ständig neu. Ab Werk aus, jede Antwort lässt sich zurücknehmen. „Sperren“ braucht die Internet-Pause, sonst wird das Gerät nur vermerkt. Mehr dazu: [`docs/new-devices.md`](docs/new-devices.md).

**Änderungen zurücknehmen:** Administratoren sehen, was über Home Assistant am Netz geändert wurde, wann, von wem und wie es vorher war. Ein Tipp auf „Rückgängig“ stellt es zurück. Was nicht zurückgeht, zum Beispiel ein WLAN-Passwort, steht ehrlich dabei. Mehr dazu: [`docs/changes.md`](docs/changes.md).

**Urlaubsmodus:** Ein Tipp vor der Reise schaltet nicht gebrauchte WLANs aus, schließt gewählte Portfreigaben und meldet nur noch Wichtiges aufs Handy. Vorher steht in einfachen Worten da, was sich ändert und was weiterläuft; Kameras, Melder, Home Assistant und dein Fernzugriff bleiben an. Zurück geht es mit einem Tipp oder von selbst am gewählten Tag, auch nach einem Stromausfall. Ab Werk aus. Mehr dazu: [`docs/vacation-mode.md`](docs/vacation-mode.md).

**Anwesenheit am Kabel:** Auch Fernseher, PC oder NAS können in Home Assistant als „zu Hause“ oder „abwesend“ erscheinen. Du wählst die Geräte in den Router-Optionen aus; ohne Auswahl entsteht nichts Neues. Mehr dazu: [`docs/wired-presence.md`](docs/wired-presence.md).

**VPN-Status:** Hat ein Router WireGuard, zeigt „Einfach“, ob das VPN läuft und wer verbunden ist. „Experte“ nennt je Gegenstelle letzten Handshake und Datenmengen. Administratoren schalten es dort ein und aus, auch jeden Zugang einzeln, ebenso DuckDNS ([`docs/remote-access.md`](docs/remote-access.md)). Ein neues Handy kommt per QR-Code ins VPN ([`docs/vpn-devices.md`](docs/vpn-devices.md)). Schlüssel werden nie ausgelesen. Mehr dazu: [`docs/vpn-status.md`](docs/vpn-status.md).

**„Mein Internet geht nicht“:** Ein Knopf in „Einfach“ prüft dein Gerät, WLAN, Router und Internet und sagt in einem Satz, woran es liegt und was du tun kannst. Mehr dazu: [`docs/internet-help.md`](docs/internet-help.md).

**Notfallblatt:** Eine Seite zum Ausdrucken für den Fall, dass gar nichts mehr geht: was in welcher Reihenfolge neu zu starten ist, wo jeder Router steht und wen man anruft. Ohne Passwörter, dafür mit leeren Feldern für den Stift. Mehr dazu: [`docs/emergency-sheet.md`](docs/emergency-sheet.md).

**Netz-Ampel:** Ein Sensor sagt grün, gelb oder rot, ob Internet und WLAN in Ordnung sind, und warum. Mit der Vorlage „Netz-Ampel“ zeigt es eine Lampe, zum Beispiel im Flur; du wählst nur die Lampe aus. Sie muss ohne Hersteller-Cloud funktionieren. Mehr dazu: [`docs/network-light.md`](docs/network-light.md).

**Internet-Protokoll:** Das Panel zeichnet auf, wie oft und wie lange das Internet weg war, und speichert daraus eine Datei für den Anbieter. Zeiten ohne Messung zählen nicht mit. Mehr dazu: [`docs/internet-log.md`](docs/internet-log.md).

**Gut zu wissen:** Das Panel und seine Snapshot-API sind standardmäßig nur für Administratoren zugänglich. Der Zugriff kann in den Integrationsoptionen erweitert werden; normale Home-Assistant-Entitäten folgen den üblichen Zugriffsregeln von Home Assistant.

### 🧩 Dashboard-Karten

Vier Karten für dein eigenes Dashboard: eine kleine („Läuft alles?“), eine große, die eine ganze
Seite füllt, die Netzwerk-Topologie als Zeichnung (wer hängt an wem?) und das ganze Netzwerk-Panel
als Karte. Die große und die Topologie haben eine Gerätesuche nach Name oder MAC-Adresse. Was sie zeigen, stellst du im Karten-Editor
ein, in der Ansicht „Einfach“ oder „Experte“. Geräte lassen sich nach online und offline trennen und nach Name, Zeit, Router oder Empfang sortieren. Anleitung: [docs/dashboard-cards.md](docs/dashboard-cards.md)

![Kleine Dashboard-Karte](docs/images/dashboard-cards/klein.jpg)

![Netzwerk-Topologie als Dashboard-Karte](docs/images/dashboard-cards/topologie.jpg)

### 🩺 Network Intelligence & Client-Stabilität

Die Diagnose wertet vorhandene Daten aus und zeigt Ereignisse, Vorfälle und mögliche Ursachen. Ein Health-Score fasst den Zustand zusammen, sofern genügend aktuelle Daten vorliegen. Für WLAN-Clients gibt es zusätzlich eine Stabilitätsansicht.

➡️ [Network Intelligence](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/network-intelligence.md) · [Client-Stabilität](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/client-stability.md)

### 📶 WiFi Intelligence (WLAN-Funkanalyse)

Wie voll ist der Kanal, wie oft muss neu gesendet werden, und hilft ein anderer Kanal? Die Funkanalyse misst das je Funkmodul und schreibt Empfehlungen; am Router ändert sie nichts. Je Router einzuschalten, ab Werk aus. Der Kanalplan geht auch ohne sie.

➡️ [Zur WLAN-Funkanalyse](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/wifi-rf.md)

### 🗂️ Configuration Manager

Routerkonfigurationen sichern, Versionen und Router vergleichen und Änderungen erkennen, Archive auf Wunsch verschlüsselt: Der Configuration Manager ist pro Router optional und standardmäßig ausgeschaltet. **Die Wiederherstellung erfolgt derzeit manuell.**

➡️ [Zum Configuration Manager](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/configuration-manager.md)

### 🛡️ Security Center

Das optionale Security Center sagt, ob im Netzwerk etwas aufgefallen ist und was zu tun ist: falsche Anmeldungen am Router, neue Zugänge aus dem Internet, unbekannte und auffällige Geräte, WLAN-Probleme. Ein Administrator schaltet es mit einem Knopf ein, am Router ist nichts einzurichten. Es beobachtet nur und sperrt nichts.

➡️ [Zum Security Center](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/security-center.md)

### 🔎 Network Diagnostics (Netzwerkdiagnose, ab 1.47.0)

Prüft die Kette Router → Gateway → WAN → Internet → DNS und nennt je Glied „gesund“, „beeinträchtigt“, „ausgefallen“ oder „unbekannt“; fehlende Daten gelten nie als gesund. Das Modul ist standardmäßig ausgeschaltet; dann gibt es keine Messung und keine Schreibvorgänge. Eingeschaltet prüft Home Assistant die Kette von selbst, einzurichten ist nichts; eigene Messziele (TCP, DNS, HTTP) sind zusätzlich möglich. Auf Wunsch prüft zusätzlich jeder Router selbst kurz den Weg zu seiner nächsten Station, ab Werk ausgeschaltet und höchstens alle 15 Minuten mit drei kleinen Paketen. So bekommen auch Access Points eine echte Bewertung. In „Einfach“ sagt die Karte „Verbindung der Router“, wo es klemmt und was man tun kann. Neue Router-Rechte sind mit LuCI und der Anmeldung als `root` nicht nötig.

➡️ [Zur Netzwerkdiagnose](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/network-diagnostics.md)

### 📈 Traffic Analytics (ab 1.49.0)

Zeigt den Verkehr über WAN, Ports, Schnittstellen, VLANs und WLAN-Clients, mit Verlauf, Top Talkers, Auffälligkeiten und Uplink-Auslastung (Panel-Tab „Traffic Analytics“). Die Zahlen kommen aus den Zählern, die die Integration ohnehin abfragt; es gibt keine Paketanalyse und keine DNS- oder Webadressen.

- **Einschalten je Router** in den Integrationsoptionen (`traffic_enabled`, standardmäßig aus). Ausgeschaltet gibt es keinen Speicher und keine Entität. Drei Zusatzabfragen (iwinfo, sysfs, Flow-Offloading) haben eigene Schalter; neue Router-Rechte braucht keine davon.
- **Sensoren**: WAN-Download, WAN-Upload, WAN-Verkehr gesamt und Spitze (24 h) am Gateway, Uplink-Auslastung und -Fehler je Router, zwei Flottensensoren, optional bis zu 20 Client-Sensoren „WLAN-Verkehr am AP“.
- **Verlauf**: Profil `compact` (Standard) oder `standard`, beide mit stündlichen Werten für 14 Tage. Gemessen: zusammen ca. 1,7 MB (`compact`) bzw. 3,3 MB (`standard`) auf der Platte für eine Testflotte mit 6 Routern.
- **Externer Collector** (optional): schickt Flows über HTTPS mit einem eigenen Benutzer ohne Admin-Rechte und langlebigem Token. Home Assistant ruft keinen Collector auf. Zusammengefasste Collector-Werte werden in dieser Version abgelehnt.
- **Datenschutz**: Clients, Router und Benutzer erscheinen nur als Pseudonym, auch für Administratoren. Ausnahme ist die [Internet-Nutzung](docs/internet-usage.md#datenschutz) oben im Tab: Sie nennt WLAN-Geräte mit Namen. Keine MAC, kein Hostname und keine IP in Entitäten, Log oder Diagnose.
- **Zusammenspiel** (ab 1.49.1): Engpass-Befunde nennen je Funk-Radio Airtime und Wiederholungen aus WiFi RF; das Security Center trägt Traffic-Hinweise in seine Zeitleiste ein (nie allein ein Vorfall).
- **Grenzen**: Client-Zähler am AP sind kein Internetverbrauch. Noch nicht an echten Routern und nicht im Browser geprüft.

➡️ [Zu Traffic Analytics](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/traffic-analytics.md)

### 🕰️ Zeitreise (Network Time Machine, ab 1.50.0, eigener Verlauf ab 1.51.0, Zustand und Vergleich ab 1.52.0)

Legt die Ereignisse der vorhandenen Module auf eine Zeitleiste (Panel-Tab „Protokoll“, Bereich „Zeitreise“): Audit-Log, Konfigurationsversionen, Ereignisse und Vorfälle von Network Intelligence und die Zeitleiste des Security Center, neueste zuerst und nach Tagen geordnet. Seit 1.51.0 kommt ein **eigener Verlauf** dazu, der HA-Neustarts übersteht.

- **Einschalten** mit einem Schalter für alle Router in den Integrationsoptionen („Zeitreise: Ereignisse aufzeichnen“, `time_machine_enabled`, standardmäßig aus).
- **Eigener Verlauf** (1.51.0): Router- und Flottenausfälle mit Dauer, HA- und Beobachtungslücken, Kanal-/DFS-Wechsel, fehlende Funkmodule, Uplink- und Rollenwechsel, Konfigurationsänderungen und Verweise auf Audit-Einträge, 14 Tage lang. Ausfälle, die vor dem Zeitfenster begannen, stehen oben im Block „Läuft seit vor dem Zeitfenster“.
- **Client-Verläufe** (1.51.0) hinter einem eigenen Schalter (`time_machine_clients`, standardmäßig aus): Sitzungen je Client mit Router, Band und Wechseln in der Ansicht „Client-Sitzungen“, nur für Administratoren. Clients nur als Pseudonym. **Ausschalten** des Schalters oder der Time Machine **löscht alle Client-Verläufe sofort**; der Verlauf der Infrastruktur bleibt.
- **Zustand zum Zeitpunkt** (1.52.0, Ansicht „Zustand“): je Router erreichbar, Rolle, Uplink und Funk zu einem gewählten Zeitpunkt, dazu laufende Ausfälle, offene Vorfälle, Stundenwerte von Verkehr und Funkauslastung, für Administratoren Konfigurationsversionen und verbundene Clients. Erschlossenes heißt „abgeleitet“, Unsicheres „unbekannt“ mit Grund. Bekannt erst für Zeiten ab dem Update auf 1.52.0.
- **Vergleich** (1.52.0): zwei Zeitpunkte nebeneinander, nur was sich geändert hat, Ereignisse, Vorfälle und (Admins) Konfigurationsänderungen dazwischen.
- **Export** (1.52.0, nur Administratoren): die Marken des Zeitfensters als JSON-Datei, ohne Namen und ohne Client-Verläufe, jeder Export im Audit-Protokoll.
- **Sprünge**: „Im Tab … öffnen →“ führt zu Security Center (Vorfall), Konfiguration (Router), WiFi Intelligence, Netzwerkdiagnose oder Traffic Analytics, sofern der Benutzer den Tab hat.
- **Kein zusätzlicher Router-Aufruf**: alles entsteht aus den Daten, die die Integration ohnehin abruft. Keine Entitäten.
- **Filter**: Zeitfenster (1 Stunde bis 14 Tage oder ein eigenes Fenster aus Zustand und Vergleich), Quelle, Schwere, Router, Art und (Admins) Client; „Ältere laden“ blättert zurück.
- **Rechte**: Administratoren sehen alles; andere Benutzer nur bei freigegebenem Panel und ohne Audit-Log, Konfiguration, Verweise und Client-Verläufe.
- **Datenschutz**: keine MAC, keine IP, kein Hostname gespeichert. Hostnamen zeigt nur die Ansicht für Administratoren, solange die Client-Stabilität den Client kennt.
- **Grenzen**: nicht rückwirkend; solange die Time Machine aus ist, wird nichts gekürzt; Konfigurationsänderungen nur als Anzahl. kein WAN-Zustand zum Zeitpunkt; der Export enthält keine Client-Verläufe. Noch nicht an echten Routern und nicht in einer echten Instanz geprüft; die Ansichten bis 1.51.0 wurden headless in Firefox angesehen, Zustand und Vergleich noch nicht.

➡️ [Zur Time Machine](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/time-machine.md)

### 📶 Internet-Nutzung

Sagt in einem Satz, ob heute mehr als sonst geladen oder gesendet wurde, wer das wahrscheinlich ist und ob etwas zu tun ist. Läuft von selbst.

- **Einfach:** Karte mit Rat, den letzten sieben Tagen und den Geräten mit dem größten Verbrauch.
- **Experte:** oben im Tab „Traffic Analytics“, mit Vergleichswerten, 14 Tagen und allen WLAN-Geräten.
- **Verbrauch je Gerät** schaltet ein Administrator mit einem Knopf im Panel ein. Am Router wird nichts geändert.
- **Grenze:** Geräte am Kabel lassen sich nicht einzeln messen; WLAN-Werte enthalten auch Daten im eigenen Netz.

Einzelheiten: [docs/internet-usage.md](docs/internet-usage.md).

### 🗓️ Wochenbericht

- **Was war los, was ist neu?** Probleme der Woche, neue WLAN-Geräte, Datenmenge am Internetanschluss und die meisten gleichzeitigen WLAN-Geräte, von Montag bis Sonntag.
- **Für alle lesbar:** In „Einfach“ eine Karte in Alltagssprache, in „Experte“ der Tab „Wochenbericht“ unter „Enterprise“ mit Tabellen.
- **Ehrlich bei Lücken:** Lief Home Assistant nicht oder fehlen Daten, steht das im Bericht. „Ruhige Woche“ gibt es nur, wenn auch beobachtet wurde.
- **Benachrichtigung** in Home Assistant montags ab 8 Uhr, ab Werk aus. Für eigene Automationen gibt es das Ereignis `openwrt_router_weekly_report_event`.
- Keine zusätzlichen Router-Abfragen, nichts verlässt Home Assistant.

Einzelheiten und Grenzen: [docs/weekly-report.md](docs/weekly-report.md).

### 🩹 Self-Healing (ab 1.53.0, nur beobachten)

Wertet die Wurzelvorfälle von Network Intelligence aus und zeigt, welche Reparatur passen würde. **Self-Healing ändert nichts an einem Router**: keine Reparatur, keine Freigabe, nichts geschieht von selbst.

Ein Weg für einen vom Administrator freigegebenen Neustart des DNS-Dienstes (dnsmasq) ist seit 1.59.3 fertig gebaut, im Release aber gesperrt (`WRITE_PATH_RELEASED = False`): Die schreibenden Routen lehnen für jeden nicht freigegebenen Router ab, und er lässt sich nicht auf „Freigabe“ stellen. Ein Testlauf mit einem eigenen Test-Build hat am 2026-12-22 an einem Access Point geklappt. Einzelne Router lassen sich für einen überwachten Test freigeben, samt automatischer Reparatur; auch sie bleiben auf „Nur zuschauen“, bis ein Administrator im Panel umstellt.

- **Einschalten** mit einem Schalter für alle Router in den Integrationsoptionen („Selbstheilung: Störungen beobachten“, `self_healing_enabled`, standardmäßig an); jeder Router steht im Modus „Beobachten“.
- **Panel-Tab „Self-Healing“** unter Enterprise, nur lesend: Übersicht, Router und Modus (mit Sperren), Datensätze mit Verlauf, Erklärung und „Was würde blockieren“, Einstellungen zur Anzeige. Kein Knopf, der an einem Router etwas ändert; fehlt ein Wert, steht „unbekannt“.
- **Eine Wahl für alle Router:** „Nur zuschauen“, „Vorher fragen“ oder „Sicheres automatisch reparieren“, als Karte in „Einfach“ und mit Einstellung je Router in „Experte“. Die beiden letzten Stufen sind noch gesperrt. Ein Probelauf zeigt schon, was die Automatik getan hätte, ohne einen Router anzusprechen.
- **Entitäten, nur lesend**: sieben für die ganze Flotte (Modus, aktive, wartende, erfolgreiche und fehlgeschlagene Reparaturen, letztes Ergebnis, „Auto-Heal aktiv“) und je Router ein Diagnose-Sensor „Self-Healing-Modus“. Ausschalten entfernt sie.
- **Ereignis** `openwrt_router_remediation_event` für jeden neuen Vorschlag, dazu Einträge im Audit-Log.
- **Vorhandene Knöpfe und Schalter** (Neustart, Dienste, WLAN) arbeiten wie bisher; jeder Druck wird im Audit-Log festgehalten, auch mit ausgeschaltetem Self-Healing.
- **Datenschutz**: gespeichert werden nur Kennungen und Ursachen-Codes, keine MAC, keine IP, kein Hostname; die Einträge sehen nur Administratoren.
- **Grenzen**: Das Beobachten ist an einer echten Installation mit sieben Routern geprüft. Reparaturen mit Freigabe sind im Release gesperrt; ein Neustart am Gateway ist nicht erprobt.

➡️ [Zu Self-Healing](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/self-healing.md)

### 🔌 Verwalteter Switch (ab 1.54.0, SNMP v2c, nur lesend)

Bindet einen verwalteten Switch ein, der SNMP v2c beantwortet (entwickelt am TP-Link TL-SG3424). Die Integration liest ihn nur, **sie ändert nie etwas am Switch** und an Routern ändert sich nichts.

- **Einrichten:** auf dem Switch SNMP mit einer Lese-Community einschalten. Dann **OpenWrt Router** hinzufügen, „Verwalteter Switch“ wählen und Adresse, UDP-Port (meist 161) und Community eingeben. Der Dialog zeigt, was er gefunden hat; die Community wird wie ein Passwort gespeichert und in der Diagnose geschwärzt.
- **Optionen des Switches:** Abfrage-Intervall (Standard 30 s), „Ports automatisch zuordnen“ (Standard an), „Verbindung ändern“ und **„Port-Belegung“**: je Router der Switch-Port, an dem er steckt, und der Gateway-Port, an dem der Switch hängt.
- **Port-Belegung automatisch (ab 1.57.0, nur TL-SG3424):** Die Integration liest die private MAC-Tabelle des Switches nur lesend in kleinen Stücken (eine Runde alle 5 Minuten, Seiten zu höchstens 32 Zeilen, eine Seite je Aktualisierung). Daraus erkennt sie den Uplink-Port (dort stehen die MACs des Gateways), Router, die nur hinter einem anderen Port stehen („gemessen“), und bekannte WLAN-Geräte je Port (nur als Liste am Port, sie werden im Bild nicht verschoben; andere MACs nur als Anzahl). **Die manuelle Port-Belegung hat immer Vorrang:** stimmt die Messung mit ihr überein, heißt die Linie „gemessen, bestätigt Eintragung“; weicht sie ab, bleibt die Eintragung und ein Widerspruch wird angezeigt. Keine MAC-Adresse aus der Tabelle landet in Entitäten oder in der Diagnose (dort nur Anzahlen).
- **Was angezeigt wird:** ein Gerät mit „Erreichbar“, „Betriebszeit“ und „Ports mit Link“; je Port „Link“, Empfangs- und Senderate (weitere Port-Werte wie Geschwindigkeit, Fehler und verworfene Pakete sind standardmäßig aus). Im Topologie-Panel eine Karte mit Frontplatte und Port-LEDs; jede Linie zum Switch sagt, ob sie gemessen, eingetragen, abgeleitet oder vermutet ist, Widersprüche sind markiert. Seit 1.59.3 wird der Gateway-Port auch dann abgeleitet, wenn der Switch selbst nie mit dem Gateway spricht: Stehen mindestens zwei Geräte hinter dem Switch am Gateway an einem Port, ist das der Port zum Switch (gestrichelte Linie „abgeleitet“); ohne Beleg nennt die Karte den Grund. Ein unbekannter Wert ist „unbekannt“, nie 0.
- **Warnungen (ab 1.55.0):** Binärsensor „Broadcast-Sturm“ und das Ereignis `openwrt_router_switch_storm_event` (Beginn/Ende, feste Schwellen 1000 Broadcasts/s bzw. 5000 Multicasts/s oder das 20-Fache des gewohnten Werts, mindestens 60 s lang); beim TL-SG3424 zusätzlich „Schleife erkannt“, „Schleifenschutz“ und Reparaturhinweise, wenn kein Schleifenschutz eingeschaltet ist oder der Switch eine Schleife meldet. Auch das ist nur lesend: die Integration schaltet keinen Schutz ein und sperrt keine Ports.
- **Grenzen:** nur lesend und nur SNMP v2c (kein v3). Der TL-SG3424 kennt **kein LLDP** und liefert über die Standard-MIBs **keine MAC-Tabelle**; die automatische Port-Belegung nutzt seine private Tabelle und gibt es nur für dieses Modell. Für andere Switches wird die **Port-Belegung manuell in den Optionen** eingetragen. Die automatische Port-Belegung ist nur am simulierten Switch geprüft, noch nicht am echten Switch in einer echten Home-Assistant-Instanz.

➡️ [Zum verwalteten Switch](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/managed-switch.md)

### 👑 Master-Router (ab 1.55.0)

Ein Router wird zum **Master**: Schaltest du an ihm ein ausgewähltes WLAN-Netz (zum Beispiel das Gast-WLAN) ein oder aus, schalten die gewählten anderen Router dasselbe Netz mit. Du bedienst weiter den gewohnten WLAN-Schalter am Master; es entsteht keine neue Entität.

- **Einschalten** in den Optionen des Routers: „Master für andere Router“ (`follow_master_enabled`, standardmäßig aus). Ein zweiter Schritt fragt die **folgenden Router** und die **Netze** (Gastnetze vorausgewählt), ob offline gewesene Router **nachgezogen** werden und ob die Folger **jetzt einmal angeglichen** werden sollen.
- **Welches Netz:** erkannt an der SSID, bandgenau, wo der Master das Band auch hat, sonst auf allen Bändern des Folgers. Geschaltet werden nur Access-Point-Netze. Ein Netz, das irgendein Router als **Uplink** nutzt, ist nicht wählbar, damit sich kein Router selbst aussperrt. Home Assistant merkt sich jeden gesehenen Uplink, solange der Router-Eintrag besteht, auch wenn der Router gerade nicht geladen ist.
- **Wie geschaltet wird:** nacheinander mit etwa 5 s Pause, über denselben Weg wie ein Klick am Schalter des Folgers (mit Sperre bei laufender Reparatur und Audit-Eintrag). Auch eine Änderung direkt am Master (zum Beispiel in LuCI) wird beim nächsten Abruf weitergegeben.
- **Wenn etwas nicht klappt:** Das Attribut `follow` am WLAN-Schalter des Masters zeigt je Folger den Stand (`in_sync`, `differs`, `not_present`, `offline`, `not_switchable`, `refused_busy`, `failed`). Ist ein Folger offline, gesperrt oder fehlgeschlagen, erscheint ein Reparaturhinweis, der von selbst verschwindet. Ein Folger, der offline war, wird bei seiner Rückkehr nachgezogen (Änderungen bis 24 h alt). Schaltest du einen Folger von Hand, bleibt das so (`differs`), ohne Hinweis.
- **Regeln:** Jeder Router folgt höchstens einem Master, ein Master folgt nie einem anderen (keine Ketten); mehrere Master in einer Flotte sind möglich.
- **Ohne dieses Feature:** Eine HA-**Schaltergruppe** (Helfer „Gruppe“ → „Schalter“) aus den Gast-WLAN-Schaltern aller Router schaltet ebenfalls alle gemeinsam. Sie musst du aber bei neuen Routern selbst pflegen, sie gibt Änderungen direkt am Router nicht weiter, zieht keine Router nach, die offline waren, und zeigt nicht, welcher Router gescheitert ist.
- **Grenzen:** noch nicht an echten Routern und nicht in einer echten Home-Assistant-Instanz geprüft. Jedes Schalten startet das Netz des Folgers neu, seine Clients verlieren kurz die Verbindung.

### 🆕 Hinweis auf neue OpenWrt-Versionen

Jeder Router hat die Update-Entität **„OpenWrt-Version“**: installierte Version, neueste Version für genau dieses Gerät und Link zu den Änderungen. Veraltete Router stehen zusätzlich unter **Einstellungen → Reparaturen**. **Die Entität zeigt nur an und installiert nie.**

- **Verglichen** wird innerhalb der eigenen Versionsreihe, solange sie noch gepflegt wird. Gibt es eine neuere Reihe, steht sie nur im Attribut `newer_series_version`.
- **„Unbekannt“ statt „aktuell“**, wenn es nicht belegt ist: Snapshot, Eigenbau, Gerät nicht in der offiziellen Liste oder Quelle nicht erreichbar. Den Grund nennt das Attribut `reason`.
- **Abfrage im Internet:** höchstens einmal am Tag für alle Router zusammen zwei öffentliche Listen von `downloads.openwrt.org`. Angaben über Router, Netz oder Nutzer werden nicht gesendet; der Server sieht wie bei jeder Webabfrage deine öffentliche IP-Adresse.
- **Abschalten** je Router in den Optionen: „Hinweis auf neue OpenWrt-Versionen“ (`release_check_enabled`, standardmäßig an). Ist er überall aus, wird nichts abgefragt.

➡️ [Regeln, Gründe und Grenzen](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/openwrt-release-check.md)

**Updates per Klick:** Die Karte „Router-Updates“ im Panel aktualisiert einen oder alle Router, mit oder ohne Backup vorher, nur für Administratoren. Vor dem Start prüft sie jeden Router und zeigt, welche eigenen Dateien verloren gehen. Erprobt an sechs echten Routern von drei Modellen. Ein Router, der danach nicht mehr startet, lässt sich nur am Gerät retten. ➡️ [So läuft ein Update](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/firmware-update.md)

### 🔍 Automatische Erkennung

Home Assistant findet neue OpenWrt-Router **von selbst**. Du musst nichts suchen und nichts einschalten: Unter **Einstellungen → Geräte & Dienste** steht dann „Entdeckt: OpenWrt Router“. Ein Klick darauf öffnet den [Startassistenten](docs/setup-guide.md) gleich beim Anmelden, Adresse und Verbindungsart sind schon bekannt und stehen über dem Passwortfeld, mit dem Hinweis, ob die Verbindung verschlüsselt und das Zertifikat geprüft ist. Eine andere Verbindung lässt sich dort wählen. **Das Passwort gibst du selbst ein.** Ohne dich wird kein Router eingerichtet und auf keinem etwas geändert.

Was gefunden wird, was nicht und wie du es abschaltest: [`docs/discovery.md`](docs/discovery.md).

### LLM connector (MCP, English section)

Lets a language model answer questions about your network ("Which router has the most clients?", "Where is the device with IP 192.0.2.40?") through **nine read-only tools**: `network_overview`, `router_detail`, `find_device`, `list_clients`, `radio_plan`, `incidents`, `self_healing_status`, `log_summary` and `log_search`. The last two read the [log](docs/log.md) and stay off until you allow it there. The tools only read what the integration already has; **they never contact a router and never change anything**.

**Actions (optional, off by default):** a second switch, "AI assistants may also carry out actions" (`llm_actions_enabled`), adds a separate address, `https://<your-ha>/api/mcp/openwrt_router_control`, with the reading tools plus actions: poll routers, run the network test, make a backup, check package updates, wake or name a device, switch a Wi-Fi network, restart a service, reload Wi-Fi, reboot a router. Actions that cut connections first answer with the effect and need `confirm="yes"`. The address `/api/mcp/openwrt_router` always stays read-only. Restoring or deleting backups, OpenWrt updates and passwords are never offered.

- **Requirements:** Home Assistant 2026.11 or newer (older versions do not show the option) and an administrator user; a dedicated administrator just for the language model is recommended.
- **Switching it on:** in the integration options of any router, "AI assistants may read network data" (`llm_connector_enabled`, off by default). One switch for the whole fleet, applied at once without a restart.
- **Connecting:** add Home Assistant's "Model Context Protocol Server" integration, then connect the client (e.g. Claude Desktop or Claude Code) to `https://<your-ha>/api/mcp/openwrt_router` only, signing in with OAuth. Do not use the general `/api/mcp` endpoint.
- **If a client already uses `/api/mcp`:** by default the Model Context Protocol Server exposes all AI tools there, so after switching the connector on these tools sit next to Assist tools that switch devices. In its options either switch off "Expose all AI tools" and choose only the tool sets that belong there, without OpenWrt Router, or switch on "Read-only". A repair issue says so while it is not fixed. Do not combine Assist and OpenWrt Router in a conversation agent either.
- **Privacy:** every answer goes to the provider of the language model, and it is personal data. Host names (often "iPhone-of-…") and IPv4 addresses are sent in plain text; MAC addresses never, only as a pseudonymous `device_ref`. That pseudonym stays the same, so the provider can build a long-term profile of a device. A local language model is the strongest protection.
- **Protection:** administrators only (no system users), checked by Home Assistant and again by every tool; at most 30 calls per minute and user (`rate_limited`); answers at most 6 KB (`output_too_large` if even a cut answer does not fit); a final check for anything shaped like a MAC address (`output_rejected`); errors as fixed codes only; usage counted per hour in the audit log.
- **Residual risk:** host names, SSIDs and device names come from the network and may contain text that tries to steer the model. They are cut to 64 characters and placed under `untrusted`, and the model is told they are data, not instructions, but this cannot be ruled out completely. **Do not combine the read-only API with tools that can change things in the same client**, and switch the actions on only if you need them.
- **Limits:** data is as old as the last poll; tested through the MCP server of a test Home Assistant with a simulated router, not yet on a real network.

➡️ [LLM connector (German)](https://github.com/magicx78/ha-openwrt-router/blob/main/docs/llm-connector.md)

### 🔔 Fertige Automationen (Blueprints)

Ein Klick öffnet den Import in deinem Home Assistant. Danach nur noch den Dienst für die Meldung eintragen, zum Beispiel `notify.mobile_app_meinhandy`, bei der Netz-Ampel die Lampe.

- [Netz-Ampel](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_network_light.yaml): eine oder mehrere Lampen zeigen grün, gelb oder rot, nachts schwächer, auf Wunsch nur bei Störungen ([Anleitung](docs/network-light.md)).
- [Neues Gerät im WLAN](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_new_device_notify.yaml): meldet ein Gerät, das noch kein Router gesehen hat. Mit Antworten auf dem Handy geht es einfacher über „Neue Geräte“ im Panel; beides zusammen meldet doppelt.
- [Router nicht erreichbar](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_router_down_notify.yaml): eine Automation für alle Router, auf Wunsch mit Entwarnung.
- [Internet weg](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_internet_outage_notify.yaml): meldet den Ausfall und danach, wie lange er gedauert hat.
- [Internet mehr genutzt als sonst](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_unusual_usage_notify.yaml): meldet ungewöhnlich viel Verbrauch, höchstens einmal je Tag, Grund und Richtung.
- [Fernzugriff gestört](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_remote_access_notify.yaml): meldet, wenn WireGuard, DuckDNS oder eine Portfreigabe nicht mehr funktioniert, und wenn es wieder geht.
- [VPN-Verbindung melden](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmagicx78%2Fha-openwrt-router%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fopenwrt_vpn_connection_notify.yaml): meldet, wenn sich ein Gerät per WireGuard verbindet, auf Wunsch auch, wenn es wieder weg ist.

## `03 /` Installation

**Voraussetzungen**

- Home Assistant **2026.2.0 oder neuer**
- OpenWrt **19.07 oder neuer**; laut Projektdokumentation auf 25.12.1 getestet
- `rpcd` und `rpcd-mod-rpcsys` auf dem Router sowie passende Berechtigungen
- Optional `lldpd` und SSH für eine genauere Erkennung der Verbindungen zwischen Routern
- Optional ein verwalteter Switch mit eingeschaltetem SNMP v2c (Lese-Community)

### Über den Marketplace oder HACS

Ab Home Assistant **2026.11** ist HACS als **Marketplace** fest eingebaut; ältere Versionen brauchen HACS. Der Knopf passt für beide.

[![Repository in HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=magicx78&repository=ha-openwrt-router&category=integration)

1. Öffne den Button oder füge `https://github.com/magicx78/ha-openwrt-router` selbst hinzu:
   - **Ab 2026.11:** Einstellungen → Marketplace → „Add from link“. Home Assistant fragt nach einer Verbindung zu GitHub.
   - **Bis 2026.10:** in HACS unter **Benutzerdefinierte Repositories** als Integration.
2. Suche nach **OpenWrt Router** und installiere die Integration.
3. Starte Home Assistant neu (ab 2026.11 nur, wenn es dazu auffordert).
4. Füge **OpenWrt Router** unter **Einstellungen → Geräte & Dienste** hinzu. Der [Startassistent](docs/setup-guide.md) fragt nur Adresse und Passwort und ändert am Router nichts ohne deine Zustimmung. Hat der Router noch kein Passwort, merkt er das und hilft dir, eines zu vergeben.
5. Alle Schalter des Routers erklärt [Router-Optionen](docs/router-options.md) (**Konfigurieren** beim Router).
6. **Mesh und Uplink** (die Funkverbindung zwischen Routern) lassen sich erst ausschalten, wenn du es beim Router erlaubst („Mesh und Uplink dürfen ausgeschaltet werden“). So sperrt sich kein Router aus Versehen aus.

Eine manuelle Installation ist ebenfalls möglich. Routervorbereitung, Berechtigungen und weitere Details findest du in der [Installationsanleitung](https://github.com/magicx78/ha-openwrt-router/blob/main/INSTALL.md).

### 🤖 Mit KI-Hilfe installieren

Du kommst allein nicht weiter oder möchtest Schritt für Schritt begleitet werden? Kopiere den Text in eine KI deiner Wahl, zum Beispiel Claude oder ChatGPT. Sie führt dich dann durch die Installation. **Schreibe nie Passwörter oder Tokens in den Chat.** Die gibst du nur in Home Assistant selbst ein. Eine KI kann sich irren; im Zweifel gilt die [Installationsanleitung](INSTALL.md).

<details>
<summary><strong>Prompt für die Installation (Deutsch)</strong></summary>

```text
Hilf mir, die Integration "OpenWrt Router" in Home Assistant zu installieren und meinen Router hinzuzufügen. Ich bin Anfänger. Antworte auf Deutsch, in einfachen Sätzen.

So gehst du vor:
- Gib mir immer nur einen Schritt und warte auf meine Antwort.
- Frage zuerst: Welche Version von Home Assistant habe ich (Einstellungen > Über)? Läuft auf meinem Router OpenWrt, und welche Version? Ist die Integration schon installiert?
- Kannst du Webseiten lesen, dann lies zuerst diese Anleitungen. Kannst du es nicht, sage mir das und halte dich an die Schritte unten:
  https://github.com/magicx78/ha-openwrt-router/blob/main/INSTALL.md
  https://github.com/magicx78/ha-openwrt-router/blob/main/docs/setup-guide.md
- Die Schritte unten sind vielleicht neuer als dein Wissen: Seit Home Assistant 2026.11 ist HACS als Marketplace fest eingebaut. Gemeint ist diese Integration, nicht die in Home Assistant enthaltenen "ubus" oder "luci".
- Erfinde keine Menüs, Befehle oder Einstellungen. Wenn etwas bei mir anders aussieht, frage nach, was ich sehe.

Sicherheit:
- Frage mich nie nach Passwörtern, Tokens oder Schlüsseln. Ich gebe sie nur selbst in Home Assistant oder am Router ein. Schreibe ich dir doch eines, benutze es nicht und rate mir, es zu ändern.
- Hast du selbst Zugriff auf mein Home Assistant oder meinen Router, dann frage vor jeder Änderung und vor jedem Neustart.
- Erkläre jeden Befehl, bevor ich ihn ausführe. Öffne den Router nie für das Internet.

Die Schritte:
1. Voraussetzungen: Home Assistant 2026.2.0 oder neuer, OpenWrt 19.07 oder neuer, Router und Home Assistant im selben Netz. Hat der Router noch kein Passwort, hilft der Assistent, eines zu vergeben.
2. Integration installieren. Repository: https://github.com/magicx78/ha-openwrt-router
   - Home Assistant 2026.11 oder neuer: Einstellungen > Marketplace > "Add from link" (Link hinzufügen), Adresse eintragen, danach die Integration öffnen und installieren. Home Assistant fragt dabei nach einer Verbindung zu GitHub.
   - Home Assistant 2026.10 oder älter: HACS > drei Punkte oben rechts > "Benutzerdefinierte Repositories", Adresse eintragen, Typ "Integration", hinzufügen, danach "OpenWrt Router" suchen und herunterladen. Fehlt HACS, hilf mir zuerst damit: https://hacs.xyz/docs/use/
3. Home Assistant neu starten. Bei 2026.11 oder neuer nur, wenn Home Assistant dazu auffordert.
4. Einstellungen > Geräte & Dienste > Integration hinzufügen > "OpenWrt Router", dann "OpenWrt-Router mit Startassistent (empfohlen)". Zeigt Home Assistant den Router schon unter "Entdeckt", geht es auch von dort.
5. Adresse des Routers eingeben, zum Beispiel 192.168.1.1. Danach melde ich mich selbst mit Benutzer (meist root) und Passwort an. Meldet der Assistent "Dieser Router hat noch kein Passwort", wähle ich "Jetzt ein Passwort vergeben (empfohlen)" und tippe selbst ein neues ein, mindestens 10 Zeichen.
6. Am Ende zeigt der Assistent, was funktioniert. Erkläre mir die Wahl: "Rechte einrichten" schreibt eine Datei auf den Router und startet dort den Anmeldedienst neu (empfohlen). "Hinzufügen, ohne am Router etwas zu ändern" lässt den Router, wie er ist.
7. Prüfe mit mir, ob der Router unter Geräte & Dienste erscheint. Weitere Router und Access Points füge ich einzeln genauso hinzu.

Wenn etwas nicht klappt, frage nach der genauen Meldung und suche sie in der Anleitung zum Startassistenten. Kommen wir nicht weiter, hilf mir, eine Fehlermeldung zu schreiben, ohne Passwörter, Adressen und WLAN-Namen: https://github.com/magicx78/ha-openwrt-router/issues

Beginne jetzt mit deinen Fragen.
```

</details>

<details>
<summary><strong>Installation prompt (English)</strong></summary>

```text
Help me install the "OpenWrt Router" integration in Home Assistant and add my router. I am a beginner. Use simple sentences.

How to work:
- Give me one step at a time and wait for my answer.
- Ask first: Which version of Home Assistant do I have (Settings > About)? Does my router run OpenWrt, and which version? Is the integration already installed?
- If you can read web pages, read these guides first (they are in German). If you cannot, tell me so and keep to the steps below:
  https://github.com/magicx78/ha-openwrt-router/blob/main/INSTALL.md
  https://github.com/magicx78/ha-openwrt-router/blob/main/docs/setup-guide.md
- The steps below may be newer than your knowledge: since Home Assistant 2026.11, HACS is built in as the Marketplace. I mean this integration, not "ubus" or "luci" that come with Home Assistant.
- Do not make up menus, commands or settings. If something looks different on my side, ask me what I see.

Safety:
- Never ask me for passwords, tokens or keys. I enter them only myself, in Home Assistant or on the router. If I send you one anyway, do not use it and advise me to change it.
- If you have access to my Home Assistant or my router yourself, ask before every change and before every restart.
- Explain every command before I run it. Never open the router to the internet.

The steps:
1. Requirements: Home Assistant 2026.2.0 or newer, OpenWrt 19.07 or newer, router and Home Assistant in the same network. If the router has no password yet, the guide helps to set one.
2. Install the integration. Repository: https://github.com/magicx78/ha-openwrt-router
   - Home Assistant 2026.11 or newer: Settings > Marketplace > "Add from link", enter the address, then open the integration and install it. Home Assistant asks for a connection to GitHub on the way.
   - Home Assistant 2026.10 or older: HACS > three dots at the top right > "Custom repositories", enter the address, type "Integration", add it, then search for "OpenWrt Router" and download it. If HACS is missing, help me with that first: https://hacs.xyz/docs/use/
3. Restart Home Assistant. On 2026.11 or newer only if Home Assistant asks for it.
4. Settings > Devices & services > Add integration > "OpenWrt Router", then "OpenWrt router with the setup guide (recommended)". If Home Assistant already shows the router under "Discovered", I can start from there too.
5. Enter the address of the router, for example 192.168.1.1. Then I log in myself with the user (usually root) and the password. If the guide says "This router has no password yet", I choose "Set a password now (recommended)" and type a new one myself, at least 10 characters.
6. At the end the guide shows what works. Explain the choice to me: "Set up the rights" writes one file to the router and restarts its login service (recommended). "Add without changing anything on the router" leaves the router as it is.
7. Check with me that the router appears under Devices & services. I add further routers and access points one by one in the same way.

If something fails, ask for the exact message and look it up in the setup guide. If we get stuck, help me write a bug report without passwords, addresses and Wi-Fi names: https://github.com/magicx78/ha-openwrt-router/issues

Start with your questions now.
```

</details>

**Danach, wenn du magst: eine KI Fragen zu deinem Netz beantworten lassen.** Der [LLM-Konnektor](docs/llm-connector.md) liest nur und ändert nichts, solange du die Aktionen nicht extra einschaltest. Er braucht Home Assistant 2026.11 oder neuer. Geräte-Namen und IP-Adressen gehen dabei an den Anbieter der KI.

<details>
<summary><strong>Prompt zum Verbinden der KI (Deutsch)</strong></summary>

```text
Hilf mir, den nur lesenden KI-Zugang (LLM-Konnektor) der Integration "OpenWrt Router" in Home Assistant einzuschalten und ein KI-Programm damit zu verbinden. Die Integration ist schon installiert. Antworte auf Deutsch, in einfachen Sätzen.

So gehst du vor:
- Gib mir immer nur einen Schritt und warte auf meine Antwort.
- Frage zuerst: Welche Version von Home Assistant habe ich (nötig ist 2026.11 oder neuer)? Welches KI-Programm will ich verbinden? Ist mein Home Assistant über eine HTTPS-Adresse erreichbar, auch aus dem Internet?
- Kannst du Webseiten lesen, dann lies zuerst diese Anleitungen. Kannst du es nicht, sage mir das:
  https://github.com/magicx78/ha-openwrt-router/blob/main/docs/llm-connector.md
  https://www.home-assistant.io/integrations/mcp_server/
- Erfinde keine Menüs, Befehle oder Einstellungen. Wenn etwas bei mir anders aussieht, frage nach, was ich sehe.

Sicherheit:
- Frage mich nie nach Passwörtern, Tokens oder Schlüsseln. Ich melde mich nur selbst auf der Anmeldeseite von Home Assistant an.
- Sage mir vor dem Einschalten: Jede Antwort geht an den Anbieter der KI, mit Geräte-Namen und IP-Adressen im Klartext. Ein lokales Sprachmodell schützt am besten. Frage, ob ich das möchte.
- Ist mein Home Assistant noch nicht aus dem Internet erreichbar, rate mir nicht zu einer einfachen Portfreigabe. Nenne mir die sicheren Wege aus der Anleitung von Home Assistant und lass mich entscheiden.

Die Schritte:
1. Empfohlen: in Home Assistant einen eigenen Benutzer mit Administrator-Rechten nur für die KI anlegen.
2. Einstellungen > Geräte & Dienste > OpenWrt Router > bei einem Router "Konfigurieren". Dort den Schalter für den KI-Zugang einschalten und speichern. Er heißt je nach Version "Nur lesender LLM-Zugang für alle Router" oder "KI-Assistenten dürfen Netzwerkdaten lesen" und gilt für alle Router.
3. In Home Assistant die Integration "Model Context Protocol Server" hinzufügen, falls sie fehlt.
4. Im KI-Programm einen eigenen Konnektor (MCP-Server) anlegen, nur mit dieser Adresse: https://MEINE-HOME-ASSISTANT-ADRESSE/api/mcp/openwrt_router
   Nicht das allgemeine /api/mcp nehmen: Dort können auch Werkzeuge liegen, die Geräte schalten.
5. Ich melde mich auf der Seite von Home Assistant mit dem Benutzer aus Schritt 1 an.
6. Test: Die KI soll mir einen Überblick über mein Netzwerk geben.
7. Prüfe mit mir unter Einstellungen > System > Reparaturen, ob der Hinweis "LLM-Werkzeuge neben schaltenden Werkzeugen" erscheint. Wenn ja, folge der Anleitung.

Beginne jetzt mit deinen Fragen.
```

</details>

<details>
<summary><strong>Prompt for connecting an AI (English)</strong></summary>

```text
Help me switch on the read-only AI access (LLM connector) of the "OpenWrt Router" integration in Home Assistant and connect an AI program to it. The integration is already installed. Use simple sentences.

How to work:
- Give me one step at a time and wait for my answer.
- Ask first: Which version of Home Assistant do I have (2026.11 or newer is needed)? Which AI program do I want to connect? Can my Home Assistant be reached at an HTTPS address, also from the internet?
- If you can read web pages, read these guides first (the first one is in German). If you cannot, tell me so:
  https://github.com/magicx78/ha-openwrt-router/blob/main/docs/llm-connector.md
  https://www.home-assistant.io/integrations/mcp_server/
- Do not make up menus, commands or settings. If something looks different on my side, ask me what I see.

Safety:
- Never ask me for passwords, tokens or keys. I log in only myself, on the login page of Home Assistant.
- Tell me before switching it on: every answer goes to the provider of the AI, with device names and IP addresses in plain text. A local language model is the best protection. Ask whether I want that.
- If my Home Assistant cannot be reached from the internet yet, do not advise a plain port forwarding. Name the safe ways from the Home Assistant guide and let me decide.

The steps:
1. Recommended: create a separate user with administrator rights in Home Assistant, only for the AI.
2. Settings > Devices & services > OpenWrt Router > "Configure" on one router. Switch on the AI access there and save. Depending on the version it is called "Read-only LLM access for all routers" or "AI assistants may read network data", and it applies to all routers.
3. Add the integration "Model Context Protocol Server" in Home Assistant if it is missing.
4. In the AI program, create a custom connector (MCP server) with this address only: https://MY-HOME-ASSISTANT-ADDRESS/api/mcp/openwrt_router
   Do not use the general /api/mcp: tools that switch devices can sit there too.
5. I log in on the Home Assistant page with the user from step 1.
6. Test: the AI should give me an overview of my network.
7. Check with me under Settings > System > Repairs whether the notice "LLM tools next to tools that switch devices" appears. If so, follow the guide.

Start with your questions now.
```

</details>

## `04 /` Projektstand

> [!NOTE]
> **Aktiv in Entwicklung.** Viele Funktionen aus unserer TODO-Liste sind bereits umgesetzt. Gleichzeitig gibt es offene Punkte, weitere Ideen und Tests auf echter Hardware, an denen wir arbeiten.

**Läuft:** Panel mit „Einfach“ und „Experte“, Dashboard-Karten, Startassistent und automatische Erkennung, WLAN- und Geräteübersicht, Internet-Protokoll, Wochenbericht, Portfreigaben mit Assistent, Firewall, Urlaubsmodus, Rückgängig, Notfallblatt, Fernzugriff, OpenWrt-Updates per Klick, Router-Backups, Netzwerkdiagnose, Security Center, Traffic Analytics und mehr.

**Gebaut, aber noch gesperrt oder nur in Erprobung:** Selbstheilung (repariert nur an ausgewählten Test-Routern), Internet-Pause je Gerät, Router ersetzen und das Ändern des Adressbereichs (DHCP). Gesperrt bleibt, was wir noch nicht genug an echten Routern geprüft haben.

**Daran arbeiten wir unter anderem:** weitere Hardware- und Frontend-Tests, Verbesserungen bei Sicherheit und Zuverlässigkeit sowie zusätzliche Funktionen. Ein automatischer Restore steht noch aus.

➡️ [Aktuelle TODO-Liste](https://github.com/magicx78/ha-openwrt-router/blob/main/TODO.md) · [Änderungsprotokoll](https://github.com/magicx78/ha-openwrt-router/blob/main/CHANGELOG.md) · [Releases](https://github.com/magicx78/ha-openwrt-router/releases)

## `05 /` Mitmachen

**Du kennst dich mit Home Assistant, OpenWrt, Python oder Frontend-Entwicklung aus – oder möchtest mit uns lernen?** Wir freuen uns über Unterstützung jeder Art.

- 🐛 **Fehler gefunden?** [Erstelle ein Issue](https://github.com/magicx78/ha-openwrt-router/issues/new) und beschreibe, was passiert ist.
- 💡 **Eine Idee oder Verbesserung?** Teile sie in einem [Issue](https://github.com/magicx78/ha-openwrt-router/issues).
- 🔧 **Du möchtest Code oder Dokumentation beitragen?** Ein [Pull Request](https://github.com/magicx78/ha-openwrt-router/pulls) ist willkommen.
- 🧪 **Du testest auf anderer Hardware?** Deine Erfahrungen helfen uns, das Projekt besser zu machen.

Wir sind keine Profis und behaupten auch nicht, dass schon alles perfekt ist. Wir lernen mit jedem Beitrag dazu und freuen uns über einen respektvollen Austausch. 💚

## `06 /` Links

| | |
| :--- | :--- |
| 📖 **Einrichtung** | [INSTALL.md](https://github.com/magicx78/ha-openwrt-router/blob/main/INSTALL.md) |
| 🔍 **Technische Referenz** | [Ausführliche Funktions- und Entitätenübersicht](docs/REFERENZ.md) |
| 🧪 **Vor einem Home-Assistant-Update** | [Automatische Prüfung gegen neue Versionen und Betas](docs/ha-update-check.md) |
| 🗺️ **Offene Aufgaben** | [TODO.md](https://github.com/magicx78/ha-openwrt-router/blob/main/TODO.md) |
| 💡 **Ideen und Grenzen** | [docs/IDEEN.md](docs/IDEEN.md) |
| 📝 **Was sich geändert hat** | [CHANGELOG.md](https://github.com/magicx78/ha-openwrt-router/blob/main/CHANGELOG.md) |
| 🐛 **Fehler & Ideen** | [GitHub Issues](https://github.com/magicx78/ha-openwrt-router/issues) |
| 📦 **Versionen** | [GitHub Releases](https://github.com/magicx78/ha-openwrt-router/releases) |
| ⚖️ **Lizenz** | [Lizenzdatei](https://github.com/magicx78/ha-openwrt-router/blob/main/LICENSE) |

---

<p align="center"><strong>OPEN SOURCE · VIBE CODING · COMMUNITY</strong><br>Mit Neugier entwickelt. Gemeinsam besser gemacht. 💚</p>
