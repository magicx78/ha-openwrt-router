# Security Center

<!-- Nutzerdoku ab 1.46.0. Keine IPs, MACs, Hostnamen echter Geräte, Passwörter oder Tokens;
     Beispiele nutzen 192.0.2.x (RFC 5737), MACs 02:00:00:… und example.org. Aussagen sind am
     Code gelesen (security_center.py, security_syslog.py, security_views.py,
     security_entities.py, security_rules.py, security_trust.py, security_logfmt.py,
     security_logsrc.py, const.py, Frontend unter enterprise/security/), nicht an Geräten
     ausgeführt. Router-Zahlen und Logformate stammen aus der lesenden Prüfung vom 2026-11-18,
     die im Plan docs/plans/2026-11-17-security-center.md festgehalten ist. Aufbau und Zusagen
     des Cores: docs/enterprise-core.md; Konfigurationsstände für die Drift-Erkennung:
     docs/configuration-manager.md. -->

## Inhalt

1. [Was es tut und was nicht](#1-was-es-tut-und-was-nicht)
2. [Einschalten](#2-einschalten)
3. [Erkennungen](#3-erkennungen)
4. [Fähigkeitsmatrix der Datenquellen](#4-fähigkeitsmatrix-der-datenquellen)
5. [Log-Empfang](#5-log-empfang)
6. [Remote-Logging am Router einschalten (macht der Nutzer selbst)](#6-remote-logging-am-router-einschalten-macht-der-nutzer-selbst)
7. [Routen und Rechte](#7-routen-und-rechte)
8. [Flotten-Sensoren](#8-flotten-sensoren)
9. [Datenschutz](#9-datenschutz)
10. [Zusatzlast](#10-zusatzlast)
11. [Benötigte Router-Rechte (ACL)](#11-benötigte-router-rechte-acl)
12. [Bekannte Einschränkungen](#12-bekannte-einschränkungen)
13. [Erweiterungen (nur dokumentiert, nicht gebaut)](#13-erweiterungen-nur-dokumentiert-nicht-gebaut)

## Kurz gesagt

- **„Einfach“:** Die Karte „Sicherheit“ sagt in Alltagssprache, ob etwas aufgefallen ist und was zu
  tun ist. Ein Administrator schaltet sie dort mit einem Knopf ein. Am Router ist nichts
  einzurichten, es gibt kein Passwort und kein Token einzugeben.
- **„Experte“:** Tab **Enterprise → Security Center** mit Belegen, Zeitleiste, Geräten,
  Erkennungen und Einstellungen.
- **Router-Karten:** Ein Schild mit Zahl zeigt offene Hinweise an Routern und Geräten der Topologie. Ein Klick
  öffnet das Security Center.
- Es wird nur beobachtet. Nichts wird gesperrt, kein Router wird geändert, nichts verlässt das
  Heimnetz.

**Regeln gegen Fehlalarme in „Einfach“:** Zu tun gibt es nur etwas bei offenen Warnungen und
kritischen Hinweisen. Reine Informationen stehen in einer ruhigen Zeile. „Das ist in Ordnung“ setzt
den Hinweis auf „bestätigt“, danach fragt die Karte nicht mehr. „Nichts Auffälliges“ steht nur da,
solange Daten ankommen, und was nicht geprüft werden kann, wird genannt.

## 1. Was es tut und was nicht

Das Security Center wertet Daten aus, die diese Integration größtenteils ohnehin von Ihren
OpenWrt-Routern liest (WLAN-Ereignisse, Geräteliste, Konfigurationsänderungen), und macht
daraus **Hinweise**. Dazu gehört das Protokoll, das jeder Poll ohnehin liest. Wahlweise nimmt es
stattdessen Syslog-Zeilen an, die Ihre Router an Home Assistant schicken. Es baut auf dem Enterprise Core (ab 1.44.0), der Netzwerk-Intelligenz, der
Client-Stabilität und, für Konfigurationsänderungen, dem Configuration Manager (ab 1.45.0) auf.

**Es beobachtet nur.** Ausdrücklich nicht:

- **keine Sperren** von Geräten oder Adressen,
- **keine Quarantäne** und keine Durchsetzung (der Zustand „quarantined“ wird nie gesetzt),
- **keine eigenen Scans** (kein WLAN-Scan, kein Port-Scan, keine aktive Abfrage von Geräten). Startet
  ein Administrator selbst die WLAN-Suche der [WLAN-Abstimmung](wifi-tuning.md), prüft das Center deren Ergebnis mit,
- **keine Firewall-Änderung** und überhaupt keine Änderung an einem Router,
- **kein zusätzlicher Router-Aufruf je Poll** ([Abschnitt 10](#10-zusatzlast)),
- nichts an externe Dienste.

Ein Ergebnis ist ein **Hinweis** oder ein **Indikator**, nie ein Beleg für einen Angriff. Hinweise
nennen keine Ursache. „Bestätigt“ ist nur ein Status, den Sie selbst setzen. Die
Auswertung setzt ihn nie, denn Logzeilen und Zähler beweisen nichts. Das Security Center
ersetzt weder eine Firewall noch ein Intrusion-Detection-System.

**Keine Duplikate:** Deckt ein offener Vorfall der Netzwerk-Intelligenz einen Befund schon ab
(zum Beispiel wiederholte WLAN-Anmeldefehler), legt das Center keinen eigenen Hinweis an und
verknüpft nur einen Eintrag in der Zeitleiste. Vorfälle der Netzwerk-Intelligenz werden nie
geändert oder unterdrückt; ihre Zähler und der Health-Score bleiben gleich, ob das Center an
ist oder nicht.

## 2. Einschalten

**Standardmäßig AUS.** Es gibt keinen Optionsdialog und keinen Dienst dafür. Einschalten darf **nur
ein Home-Assistant-Administrator**, auf einem von zwei Wegen:

- **„Einfach“:** in der Karte „Sicherheit“ den Knopf zum Einschalten drücken.
- **„Experte“:** **Enterprise → Security Center → Einstellungen**.

Die Änderung wird im Audit-Log des Cores festgehalten.

Ausgeschaltet gilt: kein Beobachter, kein Listener, **kein Socket**, keine Schreibvorgänge,
keine Ereignisse, keine Sensoren. Das Center liest dann nur seinen eigenen Speicher
(`.storage/openwrt_router.security_center`). Das Panel zeigt „Das Security Center ist
ausgeschaltet“ und erklärt, was es tut.

| Einstellung | Auswahl | Vorgabe | Wirkung |
|---|---|---|---|
| `enabled` | Schalter | aus | Gesamtschalter. Wirkt sofort, ohne Neuladen. |
| `log_path` | `collector` / `syslog` / `off` | `collector` | Woher Firewall- und DNS-Zeilen kommen. Es ist höchstens ein Weg aktiv ([Abschnitt 5](#5-log-empfang)). Eine früher gespeicherte Wahl bleibt, auch `off`; „Einfach“ bietet dann einen Knopf an, mit dem das Protokoll doch ausgewertet wird. |
| `syslog_host` | IP-Adresse von Home Assistant | `0.0.0.0` | Adresse, an der der Syslog-Empfänger lauscht. `0.0.0.0` heißt alle IPv4-Adressen. Nur für `syslog`, nur Administratoren sehen den Wert. |
| `syslog_port` | 1024 bis 65535 | 5514 | UDP-Port des Syslog-Empfängers. |
| `thresholds` | je Erkennung ein Schwellwert | leer (Vorgaben der Erkennung) | Schwellwerte einzelner Erkennungen (höchstens 32 Einträge, nur bekannte Erkennungs-IDs). |
| `subnet_zones` | Zuordnung Subnetz → Zonenname | leer | Hilft `fw_inter_vlan`, das Zielsegment einer Verbindung zu erkennen, wenn die Schnittstellen-Zuordnung es nicht kennt ([Abschnitt 3](#3-erkennungen)). |
| `dns_resolvers` | Liste von IP-Adressen (höchstens 16) | leer | Weitere bekannte DNS-Resolver/-Weiterleiter (1.58.0), zusätzlich zu den automatisch erkannten: jede Adresse, die ein Router per DHCP als DNS-Server verteilt (`dhcp_option` 6). Für sie gelten `dns_nxdomain_cluster` und `dns_many_domains` nicht ([Abschnitt 3](#3-erkennungen)). Nur über die API (`POST /settings`), das Panel hat dafür kein Feld. |

## 3. Erkennungen

Jede Erkennung hat eine Verfügbarkeit, die das Panel unter **Erkennungen** zeigt:

- **verfügbar**: die Datenquelle liefert.
- **eingeschränkt**: sie liefert, aber mit einer genannten Einschränkung (zum Beispiel ein
  Router ohne Datenquelle, ein Zielsegment, das nicht zuzuordnen ist, oder `rate_limited`:
  der Syslog-Empfänger hat Zeilen wegen seiner Raten oder des vollen Puffers verworfen,
  [Abschnitt 5](#5-log-empfang)), oder `log_gap`: das Router-Protokoll war zwischen zwei Abrufen
  schneller überschrieben, als es gelesen wurde. Fehlt die Quelle nur an einem Teil der Router, steht dort „Bei
  einigen Routern fehlt die Quelle“.
- **nicht verfügbar** mit Grund (zum Beispiel `log_not_read`, `sender_not_allowed`,
  `no_data_yet`, `stale`). **Nie** „keine Befunde“, solange eine Quelle fehlt: fehlende Daten sind
  keine Entwarnung. `stale` heißt: seit mehr als 15 Minuten keine Zeile mehr.
- **Format unbestätigt**: Der Parser kennt das Zeilenformat nur aus Quellcode und
  Beschreibung, es wurde an einem echten Gerät nicht gesehen ([Abschnitt 12](#12-bekannte-einschränkungen)).
  Derzeit trägt keine Erkennung diese Marke: fw4 ist seit 1.46.2 an echten Zeilen bestätigt,
  DNS-Abfragen und Anmeldungen (SSH, LuCI) am 2026-12-27 an OpenWrt 25.12.7 in einer virtuellen Maschine.

### WLAN (Quelle: Router-Log und Ereignisse der Netzwerk-Intelligenz, ohne neuen Abruf)

| Erkennung | Was sie meldet | Hinweis |
|---|---|---|
| `wifi_auth_repeat` | wiederholte WLAN-Anmeldefehler eines Geräts | Entspricht dem Vorfall `wifi_auth_failures` der Netzwerk-Intelligenz; bei offenem NI-Vorfall nur verknüpft. |
| `wifi_auth_many_clients` | Anmeldefehler vieler Geräte an einem Zugangspunkt | Gegenstück: `wifi_auth_wave`. |
| `wifi_assoc_burst` | auffällig viele Verbindungsversuche | Die Belege nennen die Zahl der Funkmodule (Springen zwischen zweien) und der abgelehnten Versuche. Nur mit abgelehnten Versuchen zählt der Befund als Indikator gegen das Gerät: Wer hineinkommt, kennt das Passwort. |
| `wifi_deauth_cluster` | gehäufte Abmeldungen | Indikator; Gegenstück: `wifi_mass_disconnect`. Gefälschte Abmelde-Frames Dritter sieht das Log eines Zugangspunkts nicht. |
| `wifi_multi_ap_auth` | Anmeldefehler eines Geräts an mehreren Zugangspunkten | Braucht mindestens zwei Router mit Daten. |

### Anmeldung am Router (Quelle: Router-Log des Polls, bei jedem Log-Weg)

| Erkennung | Was sie meldet | Grenze |
|---|---|---|
| `admin_login_repeat` | ab 5 fehlgeschlagenen Anmeldungen in 10 Minuten von einer Adresse, über SSH oder die Weboberfläche | Warnung. Klappt die Anmeldung danach, wird daraus eine Information: jemand hat sich vertippt. |
| `admin_login_public` | eine erfolgreiche Anmeldung von einer öffentlichen IPv4-Adresse | Warnung. IPv6-Adressen werden nicht bewertet, weil auch Geräte zu Hause öffentliche haben. |

Anmeldungen zählen nur aus dem Protokoll, das die Integration selbst vom Router liest, nie aus
Syslog: Dort ließe sich ein Absender fälschen. Ein falsches Passwort direkt an der ubus-Schnittstelle
schreibt keine Logzeile und bleibt deshalb unsichtbar.

### Zugang aus dem Internet (Quelle: Portfreigaben)

`port_opening_new` meldet eine Portfreigabe, die beim letzten Lesen noch nicht da war: hohes Risiko
als Warnung, mittleres als Information. Die Risikostufen stammen aus der Karte
[Portfreigaben](port-openings.md). Verglichen wird nur, wenn die Freigaben ohnehin gelesen werden,
also wenn ein Administrator sie ansieht. Das erste Lesen lernt nur. Geräte öffnen Ports per UPnP
immer wieder neu; solche Freigaben sind je Gerät bekannt und nur bei hohem Risiko ein Hinweis.

### Fremder Sender mit eigenem WLAN-Namen (Quelle: WLAN-Suche)

`own_ssid_foreign` meldet als Information einen Sender, der einen WLAN-Namen Ihrer Router benutzt,
aber keinem davon gehört. Das kann ein eigener Repeater sein. Geprüft wird nur, wenn ein
Administrator die WLAN-Suche startet und alle Router aktuelle Daten liefern; sonst sähe ein eigener
Access Point wie ein fremder aus. Höchstens fünf Sender je Suche, die Kennung wird nur als
geschlüsselter Wert benutzt.

### Firewall (Quelle: Firewall-Zeilen des Router-Logs; Format bestätigt seit 1.46.2)

| Erkennung | Was sie meldet | Voraussetzung und Grenze |
|---|---|---|
| `fw_blocked` | ungewöhnlich viele blockierte Verbindungen: mindestens das Dreifache der gelernten Grundlinie (Info), ab dem Zehnfachen eine Warnung. Nennt die private Adresse, von der mindestens die Hälfte kommt. | Der Router muss Verwerfen/Ablehnen loggen ([Abschnitt 6](#6-remote-logging-am-router-einschalten-macht-der-nutzer-selbst)). |
| `fw_port_scan_hint` | Hinweis auf eine Port-Abfrage | Nur ein Indikator. |
| `fw_mgmt_access` | wiederholt blockierte Zugriffe aus beobachteten Zonen (`guest`, `iot`) auf Verwaltungs-Ports | Prüft Zielports (22, 23, 80, 443, 8080, 8443) und zählt nur Zugriffe auf den Router selbst oder auf eine bekannte Verwaltungsadresse der Router. |
| `fw_inter_vlan` | wiederholt blockierte Verbindungen zwischen Netzsegmenten | fw4-Zeilen nennen die Zielzone nicht, nur die ausgehende Schnittstelle (`OUT=`). Die Zielzone wird in dieser Reihenfolge bestimmt (siehe unten). Ist sie nicht zu bestimmen, ist die Zeile „nicht zuzuordnen“; die Erkennung meldet dann die Einschränkung `dest_zone_unknown`, statt zu raten. |

**Zielzone von `fw_inter_vlan` (1.46.2).** Erste Stufe, die etwas weiß, gewinnt:

1. **Konfigurierte Zuordnung** Schnittstelle → Zone. Vorgesehen für die Konfiguration aus dem
   Configuration Manager; **heute ohne Lieferant**: dessen öffentliche Schnittstelle gibt einem
   Modul keinen Lesezugriff auf den Inhalt gespeicherter Versionen. Die Stufe ist gebaut, bleibt
   aber leer.
2. **Aus den Zeilen gelernt:** In den Ketten `in` und `forward` nennt der Präfix
   (`reject <zone> forward:`) die Zone der Schnittstelle `IN=`. Das Center merkt sich je Router
   Schnittstelle → Zone. Nur Zeilen zugelassener Absender kommen an. Eine gelernte Zuordnung
   überschreibt nie Stufe 1. Wird eine Schnittstelle innerhalb von 7 Tagen in zwei Zonen gesehen,
   gilt sie als **mehrdeutig** (unbekannt, keine Mehrheitsentscheidung), bis die andere Zone
   7 Tage nicht mehr gesehen wurde. Grenzen: 64 Schnittstellen je Router (neue werden dann
   abgewiesen, alte nicht verdrängt), 4 Zonen je Schnittstelle, 64 Router. Nur im Speicher:
   nach einem Neustart von Home Assistant wird neu gelernt, bis dahin bleibt die Einschränkung.
   Ein Router-Neustart behält sie, ein vergessener Router verliert sie.
3. **`subnet_zones`** aus den Einstellungen (längstes Präfix). Eine Zieladresse außerhalb aller
   Einträge zählt nur als extern, wenn sie öffentlich ist; eine private (RFC 1918, 100.64/10,
   Link-Local, Loopback, ULA) bleibt unbekannt, damit eine lückenhafte Liste keine Versuche in ein
   nicht eingetragenes Segment verdeckt.

Zeilen der Kette `in` (Ziel ist der Router selbst, `OUT=` leer) sind keine Inter-VLAN-Zeilen und
zählen auch nicht als „nicht zuzuordnen“. Eine `forward`-Zeile mit leerem oder unbekanntem
`OUT=` geht an Stufe 3 und ist sonst nicht zuzuordnen. Gleiche Quell- und Zielzone ist kein
Befund. Da UDP-Absender fälschbar sind, kann eine gefälschte erste Zeile eine falsche Zone
anlernen; eine spätere echte Zeile macht die Schnittstelle mehrdeutig.

### Konfiguration (Quelle: Drift-Ereignisse des Configuration Managers)

| Erkennung | Was sie meldet | Voraussetzung |
|---|---|---|
| `vlan_segmentation_drift` | eine Konfigurationsänderung in den Bereichen VLAN, Firewall oder Interface | Backup und Drift-Prüfung des Configuration Managers sind für den Router an. Die Bereiche kommen aus dem Vergleich zweier gespeicherter Versionen, ohne Router-Kontakt. **Ohne Backups des Configuration Managers keine Drift-Erkennung.** Ein Befund kurz nach einer Konfigurationsänderung wird nur zeitlich verknüpft, ohne Ursachenbehauptung. |

### DNS (Quelle: DNS-Abfrage-Zeilen des Router-Logs)

| Erkennung | Was sie meldet |
|---|---|
| `dns_rate` | ungewöhnlich viele DNS-Anfragen: in zwei Zeiträumen von 5 Minuten hintereinander mindestens das Dreifache der gelernten Grundlinie. Hält die neue Menge einen Tag an, gilt sie als üblich. |
| `dns_nxdomain_cluster` | gehäufte Anfragen an nicht vorhandene Namen |
| `dns_many_domains` | auffällig viele verschiedene Namen |
| `dns_tunnel_hint` | Hinweis auf ungewöhnliche Namen (Länge, Aufbau); nur ein Indikator, kein Beleg für Tunneling |

**Netze mit eigenem Resolver (1.58.0).** Verteilt DHCP einen eigenen Resolver (AdGuard Home,
Pi-hole), sieht das dnsmasq-Log des Gateways vor allem diesen Resolver, den Router selbst und
selten ein Gerät mit fest eingestelltem DNS. Die Regeln berücksichtigen das:

- **Router selbst:** Anfragen von `127.0.0.0/8` und `::1` zählen nicht für
  `dns_nxdomain_cluster` und `dns_many_domains` (zum Beispiel die PTR-Abfragen, die
  `luci-rpc getHostHints` auslöst; die Integration ruft es höchstens alle 10 Minuten auf).
  `dns_rate` lässt nur Rückwärtsabfragen privater Adressen des Routers weg; sonst bewerten
  `dns_rate` und `dns_tunnel_hint` den Router weiter: ein Tunnel vom Router selbst bleibt sichtbar.
- **Bekannte Resolver** (DHCP-Option 6 aller Router plus Einstellung `dns_resolvers`): für sie
  gelten `dns_nxdomain_cluster` und `dns_many_domains` nicht, weil ein Resolver für viele
  Geräte fragt. `dns_rate` (eigene Grundlinie) und `dns_tunnel_hint` bleiben.
- **Hintergrund eines LANs** zählt weder für `dns_nxdomain_cluster` noch für
  `dns_many_domains`: `wpad.*`, Rückwärtsabfragen privater Bereiche (`*.in-addr.arpa` für
  RFC 1918, CGNAT, Link-Local, Loopback; `*.ip6.arpa` für ULA, Link-Local, `::1`) und Namen in
  den lokalen Domains des Routers (`lan`, `local`, `home.arpa` und die `domain` aus
  `dhcp.@dnsmasq[…]`).
- **`dns_many_domains`** zählt verschiedene registrierbare Domains (eTLD+1), nicht volle Namen.
- **`dns_tunnel_hint`** zählt **verschiedene** auffällige Namen je Client und registrierbarer
  Domain (Vorgabe: 10 in 5 Minuten; ein Label ab 50 Zeichen oder ab 24 Zeichen mit
  mindestens 4,0 bit Entropie). Wiederholte Abfragen desselben Namens zählen einmal. Eine
  angehängte lokale Suchdomain wird vorher entfernt (`x.ui.nabu.casa.lan` ist
  `x.ui.nabu.casa`). Ein **zweites Limit je Client über alle Domains** fängt einen Tunnel, der
  sich auf mehrere Domains verteilt: verschiedene auffällige Namen insgesamt ab dem
  Dreifachen der Schwelle je Domain (Vorgabe 30 in 5 Minuten; folgt einer geänderten
  Schwelle). Hat derselbe Client schon einen Treffer je Domain, gibt es keinen zweiten
  Hinweis. Leere Fenster verwirft die Regel bei jeder Auswertung, sie belegen also keine
  Speicherplätze. Nicht bewertet werden Domains, deren Dienste absichtlich Zufallslabels
  nutzen: `nabu.casa`, `a2z.com`, `amazonaws.com` (fest im Code). Über sie ist kein Tunnel
  möglich, weil die Anfragen nur bei den Nameservern des Betreibers ankommen.
- **eTLD+1 per Faustregel:** die letzten zwei Labels, ohne Public-Suffix-Liste. Namen unter
  mehrteiligen Endungen (`example.co.uk`) fallen dadurch auf `co.uk` zusammen. Das macht
  `dns_many_domains` leiser (solche Seiten zählen als eine Domain), die Zählung je Domain von
  `dns_tunnel_hint` aber **lauter**: auffällige Namen verschiedener Seiten unter `co.uk`
  zählen zusammen, als wären sie eine Domain.
- **Client im Hinweis:** DNS-Hinweise nennen ihren Client per IP (1.58.0). Administratoren
  sehen sie im Feld `client`, alle anderen nur die Maske in `client_ref`.

### Geräte (Vertrauensbuch, Quelle: Clients aus dem Poll und Client-Stabilität)

Das Center führt keine zweite Client-Datenbank; es merkt sich nur Vertrauenszustand, Name,
Zeiten, letzte IP und letzten Hostnamen sowie Indikatoren.

- **Neues Gerät:** eine MAC, die noch nie gesehen wurde. Das heißt nur „noch nicht gesehen“.
  Ein Gerät mit zufälliger (privater) MAC bekommt eine niedrigere Stufe, weil solche MACs
  rotieren.
- **Unvollständige Daten** ergeben „unbekannt“, nie „bekannt“.
- **IP-Wechsel:** nur eine Häufung (Vorgabe: mindestens 4 Wechsel in einer Stunde) ist ein
  Indikator; eine neue Adresse nach einer DHCP-Erneuerung ist normal. Ein
  **Hostname-Wechsel** bei gleicher MAC ist ebenfalls ein Indikator.
- **Auffällig** wird ein Gerät erst, wenn mindestens zwei *verschiedene* Indikatorarten
  innerhalb einer Stunde zusammenkommen (zum Beispiel Anmeldefehler an mehreren Zugangspunkten
  und eine IP-Häufung). Eine unbekannte MAC allein ist nie auffällig.
- **Dieselbe MAC an zwei Routern:** Ist ein Gerät mindestens 15 Minuten lang gleichzeitig an zwei
  Routern angemeldet, ist das ein Indikator für eine kopierte MAC. Ein Gerät, das nur den
  Zugangspunkt wechselt, zählt nicht: Jede neue Anmeldung an einem der beiden beginnt die Zeit
  von vorn, auch wenn ein Router das Gerät nach dem Weggehen noch einige Minuten in der Liste hat.
- **Traffic Analytics:** Auffällige Muster eines Geräts zählen als ein Indikator. Reine Mengen und neue
  Ziele zählen nicht, denn ein großes Update ist nicht verdächtig.
- **Indikatoren aus Befunden** kommen nur von WLAN-Erkennungen (`wifi_auth_repeat`,
  `wifi_multi_ap_auth`, `wifi_assoc_burst`), weil nur sie ein Gerät per MAC nennen.
  **Firewall- und DNS-Befunde markieren kein Gerät:** ihre Logzeilen nennen eine IP-Adresse,
  und das Center ordnet IP-Adressen keiner MAC zu.
- **Bestätigen** (Administrator) macht ein Gerät „bekannt“ und räumt seine aktuellen
  Indikatoren; neue zählen wieder. Wird ein unter [„Neue Geräte“](new-devices.md) erlaubtes Gerät dort
  zurückgenommen, gilt es auch hier wieder als neu. Einen Anzeigenamen setzen darf ebenfalls nur ein
  Administrator.

**Bewusst nicht gebaut:** eine Erkennung ungewöhnlicher Verbindungszeiten. Sie müsste mitschreiben, wer
wann zu Hause ist, und das steht in keinem Verhältnis zum Nutzen.

**Offen:** Erkennungen aus Zählern von nft, conntrack, dnsmasq oder `/proc/net/snmp`. Sie brauchen neue
Leserechte auf dem Router ([Abschnitt 11](#11-benötigte-router-rechte-acl)). Ein Router-Neustart wird
nur genutzt, um die Zeitfenster **dieses Routers** zurückzusetzen; einen eigenen Hinweis dazu gibt es
nicht (den Vorfall `system_reboot` meldet die Netzwerk-Intelligenz).

## 4. Fähigkeitsmatrix der Datenquellen

Gruppen: **a** = Daten liegen schon in der Integration (0 neue Router-Aufrufe), **b** = ein
neuer, sparsamer Abruf, **c** = braucht eine Änderung am Router oder einen Log-Weg.
Die Tabelle zeigt den gebauten Stand, nicht den Plan.

| Quelle | Gruppe | Stand | Voraussetzung |
|---|---|---|---|
| WLAN-Ereignisse (`log read`, Ereignisse der Netzwerk-Intelligenz) | a | genutzt | Netzwerk-Intelligenz an |
| Verbundene WLAN-Clients (hostapd) | a | genutzt (Geräteliste, Vertrauensbuch) | – |
| Client-Historie (Zeiten, IP, Hostname) | a | genutzt | Client-Stabilität an; sonst nur die Clients des Polls |
| Router-Uptime | a | genutzt (setzt Fenster dieses Routers zurück) | – |
| Vorfälle der Netzwerk-Intelligenz | a | nur Verknüpfung, lesend | – |
| Konfigurationsänderung (Drift, Core) | b | genutzt | Configuration Manager: Backup und Drift-Prüfung an |
| Firewall-Log (`fw4` mit `log`) | c | genutzt, eingebauter Collector oder Syslog | Firewall-Logging am Router; Format bestätigt (1.46.2: `reject`, Ketten `forward`/`in`, IPv4) |
| DNS-Abfrage-Log (dnsmasq `logqueries`) | c | genutzt, eingebauter Collector oder Syslog | DNS-Logging am Router; Format bestätigt an OpenWrt 25.12.7 |
| Anmeldungen am Router (dropbear, LuCI) | a | genutzt, immer aus dem Log des Polls | – |
| Portfreigaben und UPnP | a | genutzt, sobald ein Administrator sie ansieht | Internet-Router liest die Freigaben |
| Ergebnis der WLAN-Suche | a | genutzt, sobald ein Administrator sucht | alle Router mit aktuellen Daten |
| Auffällige Muster aus Traffic Analytics | a | genutzt als Indikator am Gerät | Traffic Analytics an |
| DHCP-Leases, ARP-Tabelle, Bridge-FDB | a | nicht direkt gelesen (IP und Hostname kommen über die Clients des Polls) | – |
| Conntrack-Maximum, nft-Zähler, `/proc/net/snmp`, dnsmasq-Metriken, IPv6-Nachbarn | b | **nicht gebaut** | später, mit gestufter Core-ACL ([Abschnitt 11](#11-benötigte-router-rechte-acl)) |
| Volle Conntrack-Tabelle, ubus-Ereignisstrom | – | bewusst nicht vorgesehen (über ubus nicht lesbar bzw. auf Routern instabil) | – |
| Flow-Export, IDS, DNS-Resolver mit Statistik | c | nur als Erweiterung dokumentiert ([Abschnitt 13](#13-erweiterungen-nur-dokumentiert-nicht-gebaut)) | – |

## 5. Log-Empfang

Es ist höchstens **ein** Weg aktiv, Standard ist der eingebaute Collector. Bei `off` melden alle
Firewall- und DNS-Erkennungen „nicht verfügbar“.

### Eingebauter Collector (Vorgabe)

Die Integration liest das Protokoll jedes Routers ohnehin einmal je Poll. Der Collector wertet
dieselben Zeilen aus: kein weiterer Router-Aufruf, kein Socket, kein Token, nichts einzurichten.

| Punkt | Festlegung |
|---|---|
| Absender | der Router, den die Integration selbst gefragt hat; niemand im LAN kann ihn fälschen |
| Verzögerung | bis zum nächsten Poll, in der Regel 60 Sekunden |
| Lücken | Ein sehr gesprächiger Router überschreibt Zeilen, bevor sie gelesen sind. Die Lücke wird erkannt, die Erkennungen melden dann `log_gap`. |
| Zeit | Zeitstempel des Routers. Geht seine Uhr mehr als eine Stunde nach oder ist sie nicht gestellt, gilt die Empfangszeit. |
| Rohzeilen | werden nie gespeichert |

**Ohne Firewall- oder DNS-Logging am Router stehen diese Zeilen nicht im Protokoll.** Dann zeigen die
betroffenen Erkennungen „noch keine Daten empfangen“. Das ist kein Fehler: Anmeldungen, WLAN, Geräte und
Konfiguration werden trotzdem geprüft. Wer mehr möchte, schaltet das Logging selbst ein
([Abschnitt 6](#6-remote-logging-am-router-einschalten-macht-der-nutzer-selbst)); „Remote-Syslog“ ist dafür nicht nötig.

### Syslog-Empfänger in Home Assistant (wahlweise)

Sinnvoll, wenn ein Router so viel protokolliert, dass der Collector Lücken meldet.

Ein lokaler UDP-Listener, eine Zeile je Datagramm. Er sendet nichts und ruft keinen Router.

| Punkt | Festlegung |
|---|---|
| Wann er bindet | **nur**, wenn das Center an ist **und** `log_path` = `syslog`. Sonst gibt es keinen Socket. Ausnahme: Hebt das [Protokoll](log.md) Router-Meldungen auf, lauscht es selbst auf Port 5514; das Security Center wertet diese Zeilen nicht aus. |
| Adresse und Port | `0.0.0.0` (alle IPv4-Adressen) oder eine einzelne Adresse von Home Assistant (`syslog_host`), UDP-Port 5514 (einstellbar 1024 bis 65535). |
| Absenderliste | Nur Absender, deren Adresse die Verwaltungsadresse eines Routers aus der Router-Registry ist. Ist ein Router mit Hostnamen eingetragen, löst Home Assistant den Namen alle 10 Minuten auf (höchstens 5 s je Name). Ist eine Adresse zwei Routern zugeordnet, gilt sie für keinen. Alles andere wird verworfen und gezählt. Die Router-Zuordnung kommt von der Liste, nie vom HOST-Feld der Zeile. |
| Zeilenlänge | höchstens 2048 Byte; länger wird abgeschnitten und gezählt. |
| Raten | Token-Bucket je Absender (50 Zeilen/s, Spitze 500) und gesamt (200 Zeilen/s, Spitze 2000); mehr wird verworfen und gezählt. Verliert ein Router Zeilen an eine Rate oder den vollen Puffer, gelten seine Firewall- und DNS-Erkennungen 5 Minuten nach der letzten verworfenen Zeile als **eingeschränkt** (`rate_limited`); der Sicherheitswert bekommt dieselbe Einschränkung, und die Abdeckung sinkt, solange die übrigen Quellen des Faktors liefern (Regel in [Abschnitt 8](#8-flotten-sensoren)). |
| Puffer | höchstens 4000 Zeilen; ein voller Puffer verwirft die neuesten und zählt. Ab 500 gepufferten Zeilen wird vor dem nächsten Poll ausgewertet. |
| Zeit | Der Zeitzonen-Versatz des Routers wird aus dem Log des Polls gelernt; bis er bekannt ist, gilt die **Empfangszeit**. Eine Zeile mit einer Zeit weit in der Zukunft bekommt die Empfangszeit und verschiebt nichts. |
| Doppelte Zeilen | Ein gemeinsamer Deduper filtert erneut gesendete Zeilen; Marken bleiben über Wechsel des Log-Wegs erhalten. |
| Rohzeilen | Es werden **nie** Rohzeilen gespeichert und nie oberhalb von DEBUG protokolliert; nur Zähler und gekürzte Belege. |
| Bind-Fehler | (Port belegt, keine Berechtigung) macht die Quelle „nicht verfügbar“ mit Grund; das Setup läuft weiter. Ein neuer Versuch folgt höchstens alle 5 Minuten aus dem Poll. |
| Wechsel des Wegs | Ein Wechsel von `syslog` weg oder auf `off` schließt den Socket. |

**Grenze: UDP-Absender sind im LAN fälschbar.** Die Absenderliste filtert Rauschen und
Fehlkonfigurationen, sie **authentifiziert keinen Router**. Deshalb reichen Syslog-Daten allein
nie für „bestätigt“.

Auf Home Assistant OS ist **nicht geprüft**, ob der Core-Container UDP auf Port 5514 ohne
Zusatzschritte erreicht. Läuft Home Assistant in Docker ohne Host-Netz, ist ein Port-Mapping
nötig (Annahme, nicht geprüft). Der Port ist kein Ersatz für Netzsegmentierung: Der Empfänger
ist im ganzen LAN erreichbar.

## 6. Remote-Logging am Router einschalten (macht der Nutzer selbst)

> **Die Integration ändert nichts am Router.** Die folgenden Befehle führen Sie selbst per SSH
> aus, nach eigener Entscheidung. Sichern Sie vorher, halten Sie jede Änderung in Ihrem
> Änderungsprotokoll fest und führen Sie sie nur dann aus, wenn Sie den Rückweg kennen. Die
> Befehle stammen aus dem Plan und sind **in dieser Doku nicht ausgeführt** worden.

`<ziel>` ist die Adresse von Home Assistant (Beispiel `192.0.2.10`). Der Router muss die
Zeilen von **der Verwaltungsadresse** senden, unter der die Integration ihn kennt; sonst
verwirft der Empfänger sie als „fremder Absender“ (Annahme: der Router sendet von der
LAN-Adresse, die Home Assistant kennt).

Gilt für alle Befehle: Die Sicherung (`uci export …`) liegt im RAM des Routers; kopieren Sie sie
vor einem Router-Neustart nach Home Assistant. OpenWrt kennt je Router **ein** Log-Ziel
(`log_ip`); ob mehrere möglich sind, ist nicht geprüft.

**Remote-Syslog** (nur für den Log-Weg `syslog`, beim eingebauten Collector überspringen):

```sh
uci export system > /tmp/system.vor-security
uci set system.@system[0].log_ip='192.0.2.10'
uci set system.@system[0].log_port='5514'
uci set system.@system[0].log_proto='udp'
uci commit system
/etc/init.d/log restart
# Rückweg:
uci delete system.@system[0].log_ip
uci delete system.@system[0].log_port
# log_proto NICHT löschen, wenn es vorher gesetzt war: den Wert aus
# /tmp/system.vor-security wiederherstellen.
uci commit system
/etc/init.d/log restart
```

Ein zusätzlicher `logread`-Prozess läuft dann auf dem Router (Größenordnung wenige hundert KB
RAM, geschätzt, nicht gemessen). Solange `log_file` leer bleibt, entstehen keine Flash-Schreibvorgänge.

**Firewall-Logging** (nur eine Zone, mit Ratenbegrenzung; die Zone über ihren Namen suchen):

```sh
uci export firewall > /tmp/firewall.vor-security
uci show firewall | grep "\.name='wan'"        # Index <n> der Zone ermitteln
uci set firewall.@zone[<n>].log='1'
uci set firewall.@zone[<n>].log_limit='10/minute'
uci commit firewall
/etc/init.d/firewall reload
# Rückweg:
uci delete firewall.@zone[<n>].log
uci delete firewall.@zone[<n>].log_limit
uci commit firewall
/etc/init.d/firewall reload
```

**DNS-Abfrage-Log** (dnsmasq; der Neustart unterbricht DNS und DHCP kurz, deshalb in einem
Wartungsfenster):

```sh
uci export dhcp > /tmp/dhcp.vor-security
uci set dhcp.@dnsmasq[0].logqueries='1'
uci commit dhcp
/etc/init.d/dnsmasq restart
# Rückweg:
uci delete dhcp.@dnsmasq[0].logqueries
uci commit dhcp
/etc/init.d/dnsmasq restart
```

**Risiko des DNS-Abfrage-Logs:** Jede Abfrage wird eine Zeile im kleinen Log-Ring des Routers
(Standard 64, Einheit nicht geprüft). Auf einem Gateway mit vielen Clients verdrängen diese
Zeilen WLAN-Zeilen, bevor die Netzwerk-Intelligenz sie liest, und senken deren
WLAN-Abdeckung. Ein größerer Ring (`system.@system[0].log_size`) kostet RAM; die Wirkung ist
nicht geprüft. Besser ist ein eigener DNS-Resolver mit Statistik auf einem separaten Host
([Abschnitt 13](#13-erweiterungen-nur-dokumentiert-nicht-gebaut)).

## 7. Routen und Rechte

Alle Routen liegen unter `/api/openwrt_topology/security`, verlangen eine Anmeldung und
antworten mit `Cache-Control: no-store`. Keine Route ruft einen Router.

| Route | Methode | Wer | Zweck |
|---|---|---|---|
| `/overview` | GET | lesen | Score, Abdeckung, Hinweise, Zeitleiste, Geräte. Query: `since`, `until`, `router_id`, `client`, `category`, `severity`, `limit` |
| `/incidents/{id}` | GET | lesen | ein Hinweis (`sec_…`) mit seinen Zeitleisten-Einträgen |
| `/incidents/{id}/status` | POST | **Administrator** | Status setzen: `open`, `resolved`, `confirmed` |
| `/detections` | GET | lesen | Verfügbarkeit je Erkennung, Zustand je Router und Quelle, Log-Weg |
| `/settings` | GET | lesen | Einstellungen (Subnetz-Zuordnung und DNS-Resolver für Nicht-Administratoren nur als Anzahl; Administratoren sehen zusätzlich `dns_resolvers_detected`, die per DHCP erkannten Resolver) |
| `/settings` | POST | **Administrator** | Einstellungen ändern; hier wird das Center eingeschaltet |
| `/devices/confirm` | POST | **Administrator** | Gerät als bekannt bestätigen. Body: `{"mac": "…", "name": "…"}` (`name` optional) |
| `/devices/name` | POST | **Administrator** | Anzeigenamen setzen oder mit `null` löschen. Body: `{"mac": "…", "name": "…" \| null}` |

Die MAC steht bei den Geräte-Routen **im Body, nie im Pfad**, damit sie nicht in Proxy- oder
Zugriffslogs landet; ein Query-String an diesen Routen ergibt 400.

- **Lesen:** Administratoren; andere angemeldete Benutzer nur, solange das Topologie-Panel
  für alle Benutzer geöffnet ist (sonst 403). Nicht-Administratoren sehen Pseudonyme statt MAC,
  IP und Hostname.
- **Schreiben:** nur Administratoren (403 vor dem Lesen des Bodys); das Center fragt zusätzlich
  den Guard des Cores, jede Aktion wird auditiert.
- **Weitere Antworten:** 410 nach dem Entladen der Integration, 503 solange kein Center läuft,
  409 `disabled` bei Schreibaktionen, solange das Center aus ist (ausgenommen das
  Einschalten selbst), 409 `not_ready` beim Bestätigen oder Benennen eines Geräts, solange der
  Modulschlüssel des Cores fehlt ([Abschnitt 9](#9-datenschutz)). Lehnt der Guard des Cores
  eine Aktion ab (zum Beispiel eine abgelaufene oder schon benutzte Freigabe), antwortet die
  Route mit 403 `authorization_denied` ohne weitere Angaben des Cores.
- **Eingaben** werden streng geprüft: nur bekannte Schlüssel, Typen und Bereiche, höchstens
  4 KiB JSON, zu tief verschachteltes JSON ergibt 400. Fehlerantworten tragen nur eine feste
  Meldung, einen Code und höchstens Feldname und Grund.

Das Panel zeigt den Tab **Enterprise → Security Center** jedem angemeldeten Benutzer; das
Backend entscheidet, was er sieht. Schreibknöpfe haben nur Administratoren. Gerät bestätigen und einen Hinweis-Status setzen
fragen im Panel einmal nach („Wirklich …?“), bevor eine Anfrage gesendet wird. Ist das Center
nicht bereit (`module_key_missing`), zeigt der Tab „Nicht bereit“ statt eines Werts.

## 8. Flotten-Sensoren

Sieben Sensoren für die ganze Flotte (ohne Gerät, Unique-ID `openwrt_router_fleet_security_…`),
einer je HA-Instanz. Sie gibt es **nur bei eingeschaltetem Center**; Ausschalten entfernt sie
aus der Entity-Registry, Einschalten legt sie sofort an. Die Werte kommen aus dem Center (keine
Router-Aufrufe) und werden per Signal aktualisiert.

| Sensor (englischer Name) | Wert |
|---|---|
| Security score (all routers) | Sicherheitswert 0 bis 100, mit Faktoren und Abdeckung im Panel |
| Active security hints (all routers) | offene und bestätigte eigene Hinweise |
| Critical security hints (all routers) | davon kritische |
| Unconfirmed devices (all routers) | Geräte, die nicht bestätigt sind (neu, unbekannt, auffällig) |
| Firewall log entries, last hour (all routers) | blockierte Firewall-Protokollzeilen der letzten Stunde |
| Wi-Fi authentication failures, last hour (all routers) | WLAN-Anmeldefehler der letzten Stunde |
| Security detection coverage (all routers) | Anteil der erwarteten **Datenquellen**, die liefern, in Prozent (nicht der Anteil der Erkennungen) |

Liefert keine Quelle Daten, ist der Wert `None` (unbekannt), **nie 0**: keine Daten heißen nicht
„nichts passiert“. Ohne Quelle bleibt auch der Sicherheitswert unbekannt und wird nie als
„gesund“ gezeigt. Das gilt auch für die beiden Hinweis-Zähler: ohne eine nutzbare Quelle sind
aktive und kritische Hinweise `None`, nicht 0. Die beiden Stundenzähler liegen nur im Speicher
und beginnen nach einem Neustart von Home Assistant bei null.

**So entsteht die Abdeckung (ab 1.46.2):**

- Sie ist der Anteil der sieben erwarteten Datenquellen (Vorfälle der Netzwerk-Intelligenz,
  WLAN-Ereignisse, WLAN-Clients, Geräteverlauf, Konfigurationsabweichungen, Firewall-Log,
  DNS-Log), die flottenweit liefern, abgerundet auf ganze Prozent. Eine Quelle zählt je
  Quelle, nicht je Erkennung.
- **Flotten-Quellen:** Firewall-Log und DNS-Log schreibt nur das Gateway; Access Points liefern
  sie nie. Diese beiden Quellen gelten deshalb als verfügbar, sobald **ein** Router wirklich
  Zeilen dieser Quelle geliefert hat (bloß eingetragen oder still reicht nicht). Panel und
  Übersicht sagen dazu ehrlich „N von M Routern“ (`coverage.fleet` und die Felder
  `routers_delivering`, `routers`, `rate_limited` in `log_path.status`); Abdeckungsliste und
  Log-Pfad-Ansicht nutzen dieselbe Regel und zeigen dieselben Zahlen. Verliert ein liefernder
  Router Zeilen an die Ratenbegrenzung, bleibt die Quelle verfügbar, trägt aber den Grund
  `rate_limited` und gilt als **eingeschränkt**.
- Alle anderen Quellen gelten nur als verfügbar, wenn **jeder** geladene Router sie liefert
  (schlechtester Zustand zählt).
- **Einschränkungen** (zum Beispiel `dest_zone_unknown`, `rate_limited`) senken die Abdeckung um
  den halben Gewichtsanteil des betroffenen Faktors, aber monoton: Der Abzug eines Faktors entfällt,
  solange eine seiner erwarteten Quellen flottenweit nicht nutzbar ist (diese Lücke ist schon
  als fehlende Quelle gezählt), und alle Abzüge zusammen bleiben unter einem halben
  Quellenanteil (`LIMITATION_SHARE_CAP`, bei sieben Quellen höchstens 7,14 Punkte). Kommt eine
  Quelle hinzu, auch mit einer Einschränkung, sinken Abdeckung und Deckel des Sicherheitswerts
  deshalb nie.
- Der Deckel des Sicherheitswerts folgt der Abdeckung: unter 100 % Abdeckung höchstens
  `50 + Abdeckung / 2` (gerundet, höchstens 99).

**Was den Sicherheitswert senkt** (steht im Panel direkt unter der Zahl, mit dem nächsten Schritt):

| Faktor | Höchstens | Abzug |
|---|---|---|
| Aktive Hinweise | 30 | je Warnung 10, je kritischem Hinweis 30, alle Infos zusammen höchstens 5 |
| Auffälligkeiten im Netzwerkverkehr | 15 | Firewall- und DNS-Hinweise noch einmal: je Warnung 5, Infos zusammen höchstens 2,5 |
| Kritische Konfigurationsänderungen | 15 | je Änderung der letzten 24 Stunden 7,5 |
| Anmeldefehler | 15 | je Gerät der letzten Stunde 5 |
| Unbekannte Geräte | 10 | je Gerät mit mehreren Auffälligkeiten 2,5, je unbestätigtem Gerät der letzten 24 Stunden 0,5 (zusammen höchstens 5) |
| Segmentierung | 10 | je Hinweis 5 |
| Lücken in der Erkennung | 5 | 0,05 je fehlendem Prozentpunkt Abdeckung |

Bestätigte Hinweise zählen nicht mehr, kritische erst, wenn sie erledigt sind. Fällt ein Faktor mangels Daten weg,
werden die übrigen auf 100 Punkte hochgerechnet.

**Nicht bereit:** Solange der Core keinen Modulschlüssel liefert, zeichnet das Center keine
Hinweise auf ([Abschnitt 9](#9-datenschutz)). Dann sind **alle sieben Sensoren unbekannt**
(`None`), auch Sicherheitswert und Abdeckung, und die Übersicht meldet `ready: false` mit dem
Grund `module_key_missing`, nie „keine Befunde“.

Sicherheitswert und Abdeckung zählen nur **geladene** Router. Wird ein Router entladen oder
entfernt, fällt er sofort aus Wert und Abdeckung heraus; seine Hinweise und Grundlinien bleiben
gespeichert. Erst wenn der Core den Router vergisst (`router.forgotten`), löscht das Center
auch dessen Daten. Hat der Core einen Router vergessen, bevor das Center lief, gleicht das
Center beim Start seinen Speicher mit der Router-Registry ab; ist die Registry nicht geladen
oder unbekannt, wird nichts gelöscht.

## 9. Datenschutz

- **Pseudonyme statt Klartext:** Nur Administratoren sehen MAC, IP und Hostname im Klartext;
  alle anderen Pseudonyme (`cli_…`) oder die Maske. Der Schlüssel für die Pseudonyme kommt vom
  Core.
- **Maskierung auf dem Server** für Antworten, Ereignisse, Logs und Diagnose.
- **Geschlüsselte IDs:** Hinweis-IDs (`sec_…`), Ereignis-IDs, Dedup-Marken und
  Korrelations-IDs, die gespeichert, gesendet oder ausgegeben werden, sind HMAC-Werte mit dem
  Modulschlüssel des Cores. Mit einer Liste möglicher MACs lassen sie sich ohne den Schlüssel
  nicht zurückrechnen. **Ohne Modulschlüssel zeichnet das Center keine Hinweise auf** und
  schreibt keine Zeitleisten-Einträge zu Geräten; die verworfenen Befunde werden gezählt
  (`findings_not_ready` in der Diagnose), Gerätebestätigung und -name werden mit 409
  `not_ready` abgelehnt. Das Vertrauensbuch sieht die Geräte weiter, nimmt aber keine
  Indikatoren aus Befunden an, und offene Hinweise werden nicht automatisch erledigt. Wird ein
  Gerät in dieser Zeit aus eigenen Beobachtungen (IP- und Hostname-Wechsel) auffällig, bekommt es
  seinen Hinweis beim ersten Poll mit Schlüssel, sofern es dann noch auffällig ist (gemerkt nur im
  Speicher, höchstens 256 Geräte). Ältere Speicherstände mit unverschlüsselten IDs laden ohne
  Fehler.
- **Keine DNS-Namen im Klartext:** An einem DNS-Hinweis steht kein Klartextname, und es gibt
  keine Einstellung dafür. Ein älterer Speicherstand mit dem früheren Schlüssel
  `keep_dns_names` lädt ohne Fehler; der Schlüssel wird verworfen. Die Settings-Route lehnt ihn
  als unbekannten Schlüssel mit 400 ab.
- **Keine HA-Benutzer-IDs** im Speicher des Centers; der Core hält sie in seinem Audit-Speicher
  und stellt ein eigenes Pseudonym auf den Bus.
- **Keine Rohzeilen:** Syslog-Zeilen werden nie ungefiltert gespeichert und nie oberhalb von
  DEBUG protokolliert; Evidenz ist gekürzt und maskiert.
- **Diagnose:** Der Block `security_center` enthält nur Zähler, Zustände und Gründe, keine MAC,
  Adresse, Hostname, Benutzer-ID oder Schlüssel.
- **Speicher:** `.storage/openwrt_router.security_center`, höchstens 512 KB; Einstellungen,
  Vertrauensbuch, Grundlinien, maskierte Hinweise, Zeitleiste (höchstens 2000 Einträge und 14
  Tage), Dedup-Marken, dazu je Router höchstens 400 geschlüsselte Kennungen bekannter Portfreigaben
  (ohne Adresse und Port). Ein DNS-Hinweis und seine Zeitleisten-Einträge halten die Client-IP
  (`client_ip`, wie das Vertrauensbuch die letzte IP eines Geräts); ausgegeben wird sie nur an
  Administratoren (1.58.0). Sie bleibt so lange wie die Zeitleiste: Wurde ein Hinweis seit 14
  Tagen nicht mehr gesehen, löscht die Aufräumrunde des Polls seine `client_ip`; sieht das
  Center ihn wieder, steht die aktuelle IP wieder da. Beschädigte Abschnitte starten leer, ein unlesbarer Speicher bleibt als
  `.bak`. Nichts geht an externe Dienste.

## 10. Zusatzlast

- **Router:** **kein zusätzlicher Router-Aufruf je Poll.** Das Center hängt als Beobachter am
  vorhandenen Poll der Netzwerk-Intelligenz; ein Test zählt die ubus-POSTs mit und ohne Center.
  Die geplanten neuen Abrufe der Gruppe b (siehe [Abschnitt 4](#4-fähigkeitsmatrix-der-datenquellen))
  sind **nicht gebaut**; deshalb gelten für diesen Stand keine Zahlen dazu.
- **Eingebauter Collector:** wertet das Protokoll aus, das der Poll schon gelesen hat, höchstens 1000
  Zeilen je Poll.
- **Ausgeschaltet:** 0 Router-Aufrufe, kein Socket, keine Schreibvorgänge.
- **Home Assistant:** Der Syslog-Empfänger hat feste Obergrenzen (Zeilenlänge, Raten, Puffer,
  [Abschnitt 5](#5-log-empfang)); zu viele Zeilen werden verworfen und gezählt, nie blockiert.
  Der Speicher ist auf 512 KB begrenzt, die Zeitleiste auf 2000 Einträge, eigene Hinweise auf 100
  (zwei Quoten zu je 50, davon höchstens 40 WLAN-Hinweise, siehe unten). Traffic-Notizen
  (`traffic_indicator`) haben in der Zeitleiste eine eigene Obergrenze von 500 und machen bei
  voller Zeitleiste zuerst Platz; ein Sicherheitseintrag wird nie von ihnen verdrängt (1.49.3).
  Für einen neuen Hinweis werden alle Grenzen zuerst berechnet; erledigte Hinweise werden nur
  gelöscht, wenn der neue Hinweis bleibt (1.49.3).
- **Zwei feste Quoten statt Verdrängung:** Die 100 Plätze teilen sich in zwei Klassen, die sich
  nie gegenseitig verdrängen. **Höchstens 50** Hinweise kommen vom Syslog-Empfänger (Firewall
  und DNS; die Absender sind per UDP im LAN fälschbar), **höchstens 50** aus allen anderen
  Quellen (WLAN, Konfigurationsänderung, Vertrauensbuch; WLAN-Befunde lassen sich über Funk mit
  erfundenen Adressen auslösen). Die Klasse folgt aus der Datenquelle des Detektors, nie aus
  dem Inhalt einer Zeile. Ist eine Quote voll, macht zuerst der älteste **erledigte** Hinweis
  derselben Klasse Platz; offene und bestätigte werden nie für neue entfernt, und bestätigte
  zählen in ihrer Klasse mit. Gibt es keinen erledigten mehr, wird nur der **neue** Hinweis
  dieser Klasse nicht gespeichert und gezählt (`limits.incidents_log_quota_dropped` bzw.
  `limits.incidents_other_quota_dropped`, gleichnamig in der Diagnose), mit höchstens einem
  Zeitleisten-Eintrag je Klasse und Stunde. Die andere Klasse bleibt unberührt. Die Herkunft
  steht am Hinweis (`from_logs`) und bleibt über einen Neustart erhalten.
- **Reserve für Konfiguration und Geräte (1.46.2):** Von den 50 Plätzen der Klasse „andere“ sind
  **10 nur für Nicht-WLAN-Quellen** (Konfigurationsänderung, Vertrauensbuch); WLAN-Hinweise
  belegen also **höchstens 40**. Eine WLAN-Flut blockiert so keinen Drift- oder Geräte-Hinweis.
  Nicht-WLAN-Hinweise dürfen alle 50 Plätze nutzen. Es wird nichts verdrängt: Ist der WLAN-Anteil
  voll, machen erledigte WLAN-Hinweise Platz (älteste zuerst, nur wenn das reicht); sonst wird
  nur der neue WLAN-Hinweis nicht gespeichert und gezählt (`limits.incidents_wifi_quota_dropped`,
  gleichnamig in der Diagnose; Zeitleiste „Quote für WLAN-Hinweise erreicht“ höchstens einmal je
  Stunde). Die Zuordnung folgt aus der Datenquelle des Detektors (`from_wifi` am Hinweis; ältere
  Stände: nach Kategorie). Ältere Stände mit mehr als 40 WLAN-Hinweisen laden vollständig, es
  wird nichts gelöscht. Das Panel zeigt den Anteil unter den Speichergrenzen
  („Davon WLAN-Hinweise“).
- **Ältere Speicherstände** mit mehr als 50 Hinweisen einer Klasse laden vollständig; gelöscht
  wird nichts, der Bestand heilt sich, sobald Hinweise erledigt sind. Bis dahin kann die
  Gesamtgrenze von 100 erreicht sein: dann macht ein erledigter Hinweis Platz (zuerst aus der
  übervollen Klasse), sonst wird der neue Hinweis nicht gespeichert und als
  `limits.incidents_cap_dropped` gezählt (Zeitleiste: „Obergrenze erreicht“, höchstens einmal je
  Stunde). Nur ein Stand mit **mehr als 100** Hinweisen wird beim Laden gekürzt: erledigte
  zuerst, dann offene, bestätigte zuletzt, jeweils zuerst aus einer übervollen Klasse und die
  ältesten zuerst.
- **Speichergrenze 512 KB:** Wird sie beim Schreiben überschritten, kürzt das Center in dieser
  Reihenfolge die Zeitleiste, dann erledigte Hinweise, dann die Grundlinien, dann die ältesten
  nicht bestätigten Geräte. Offene und bestätigte Hinweise werden dafür nie gelöscht; reicht das
  nicht, wird der Stand trotzdem geschrieben und eine Warnung protokolliert (`store_trimmed`).
- **Bestätigte Hinweise** sammeln neue Befunde still. Kommt ein neuer Befund erst später als die
  Frist der automatischen Erledigung (24 Stunden) nach dem letzten, bekommt die Zeitleiste einen
  Eintrag „Erneut beobachtet“, **höchstens einen je Hinweis und 24 Stunden** (gemessen an der
  Zeit des Centers, nicht an der Zeit aus der Logzeile; der Zeitpunkt steht am Hinweis und
  bleibt über einen Neustart erhalten). Steigt die Schwere, gibt es immer einen Eintrag.
- **Ohne Modulschlüssel** erledigt das Center keine Hinweise automatisch: es sieht dann nichts,
  und Ruhe wäre kein Beleg. **Nach Rückkehr des Schlüssels** (1.46.2) zählen die 24 ruhigen
  Stunden erst ab dem ersten Poll mit Schlüssel (oder ab dem letzten Befund, wenn der später
  liegt). Der Zeitpunkt steht nur im Speicher; ein Start, bei dem der Schlüssel sofort da ist,
  gilt nicht als Rückkehr.
- **Ereignisse über den Core:** höchstens 20 Ereignisse zu neuen oder wieder geöffneten
  Hinweisen je 10 min; weitere werden nicht gesendet, sondern gezählt
  (`limits.events_throttled`). Der Hinweis selbst wird trotzdem gespeichert.
- **Router bei Remote-Logging:** Das ist Ihre Änderung ([Abschnitt 6](#6-remote-logging-am-router-einschalten-macht-der-nutzer-selbst)):
  ein zusätzlicher `logread`-Prozess und je Zeile Netzverkehr; die Größenordnung ist nicht
  gemessen.

## 11. Benötigte Router-Rechte (ACL)

**Für den gebauten Stand: keine neuen.** Das Center nutzt nur, was die Integration ohnehin liest,
und schreibt nichts auf einen Router; die rpcd-ACL bleibt unverändert und wird durch das
Einschalten nicht neu geschrieben. Die Quellen der Gruppe b, die später dazukommen können
(zum Beispiel Conntrack-Maximum, dnsmasq-Metriken, `/proc/net/snmp`), brauchen zusätzliche
Lese-Rechte. Sie sollen über die **gestufte Core-ACL** angeboten werden, also erst nach
ausdrücklicher Einzelfreigabe eines Administrators, wie beim Configuration Manager.

## 12. Bekannte Einschränkungen

- **Syslog-Empfänger:** bindet in der Vorgabe auf `0.0.0.0`, und nur, wenn das Center an ist und der
  Log-Weg `syslog` gewählt ist. Er ist dann im ganzen LAN erreichbar; `syslog_host` grenzt das ein.
- **Absenderliste:** kommt aus der Router-Registry. Ein Router mit Hostnamen steht erst nach der
  ersten erfolgreichen Auflösung auf der Liste; bis dahin melden seine Firewall- und DNS-Quellen
  `sender_not_allowed`.
- **UDP-Absender sind fälschbar;** die Liste authentifiziert keinen Router.
- **Logformate:** DNS-Abfragen und die Fehlzeilen der Anmeldung (dropbear, LuCI) sind an OpenWrt 25.12.7
  in einer virtuellen Maschine bestätigt, nicht an den eigenen Routern. Bei fw4 **nicht belegt**: die
  Kette `out`, die Urteile `drop` und `accept`, TCP-Flags und die Feldreihenfolge bei IPv6; der Parser
  liest sie nach denselben Regeln.
- **Zielzone von `fw_inter_vlan`:** Die Zuordnung aus der Router-Konfiguration ist nicht
  angebunden (kein Lesezugriff für Module); gelernt wird aus den Zeilen, nur im Speicher. Nach
  einem Neustart von Home Assistant bleibt `dest_zone_unknown`, bis wieder Zeilen der Kette
  `in` oder `forward` aus dem Zielsegment kamen.
- **Port 5514 auf Home Assistant OS ist ungeprüft** ([Abschnitt 5](#5-log-empfang)).
- **Ohne Backups des Configuration Managers keine Drift-Erkennung** (`vlan_segmentation_drift`
  meldet dann „nicht verfügbar“).
- **Stundenzähler nur im Speicher** (Sensoren „last hour“): nach einem Neustart von Home
  Assistant beginnen sie bei null.
- **Kein Test gegen echte Router.** Geprüft ist es mit simulierten Routern.
- **Eingebauter Collector:** sieht nur, was zum Zeitpunkt des Polls noch im Log-Ring des Routers steht.
- **Portfreigaben und fremde Sender** werden nur geprüft, wenn ein Administrator sie ansieht oder die
  WLAN-Suche startet. Dazwischen bleibt eine Änderung unbemerkt.
- **Keine Quarantäne, keine Sperre, keine Durchsetzung:** auch bei einem auffälligen Gerät
  ändert das Center nichts am Netz.
- **Ein Ziel je Router:** Der Versand an Home Assistant verdrängt ein vorhandenes Remote-Log-Ziel
  des Routers (`log_ip`).
- **Client-Filter der Übersicht im Query:** Der Filter `client` von `/overview` (Knopf
  „Ereignisse zeigen“ eines Geräts im Panel) steht als MAC im Query-String und kann so in
  Proxy- oder Zugriffslogs landen. Die Schreib-Routen der Geräte tragen die MAC im Body.
- **Ohne Modulschlüssel des Cores** (Core nicht gestartet oder Installationsschlüssel nicht
  lesbar) ist das Center „nicht bereit“: Befunde dieser Zeit werden nur gezählt, nicht als
  Hinweis gespeichert, und gehen verloren. Sie setzen auch keinen Indikator im Vertrauensbuch,
  damit derselbe Befund nach Eintreffen des Schlüssels den Zustandswechsel und seinen Hinweis
  auslöst. Sensoren sind dann unbekannt. Ist der Core gebunden, fragt der Poll alle **5 Minuten**
  erneut nach dem Schlüssel (kein Router-Aufruf); das Log bekommt dazu **eine** Warnung je
  „nicht bereit“-Zustand, ohne MAC, IP oder Hostnamen. Fehlt die Anbindung an den Core beim Start
  (keine Configuration API oder Anmeldung der Ereignisse gescheitert), versucht der Poll sie im
  selben Abstand von **5 Minuten** erneut (1.46.2), solange ein Core läuft; kein Router-Aufruf,
  ein Fehler stört den Poll nie, und das Log bekommt **eine** Warnung je Zustand „nicht
  gebunden“. Läuft gar kein Core, versucht das Center es beim nächsten Einrichten eines Eintrags,
  einer Aktion oder sobald ein Core läuft.
- **Firewall- und DNS-Befunde markieren kein Gerät** im Vertrauensbuch (kein Nachschlagen
  IP → MAC).
- **Umbenannte Entity-IDs der Flotten-Sensoren** bleiben erhalten, wenn der Router-Eintrag,
  an dem sie hängen, wechselt oder gelöscht wird (geprüft mit der echten Entity-Registry von
  Home Assistant im Test, nicht in einer echten Instanz).

## 13. Erweiterungen (nur dokumentiert, nicht gebaut)

Diese Erweiterungen sind **nicht Teil von 1.46.0**; sie zeigen, wo sie später andocken könnten.
Auf den geprüften Routern (Cudy WR3000, ein FRITZ!Repeater 3000 und ein FRITZ!WLAN Repeater
1750E mit nur 55 MiB RAM) ist keines der Pakete installiert.

| Erweiterung | Ort | Andockstelle |
|---|---|---|
| Suricata (IDS) | eigener Linux-/Proxmox-Host mit Spiegelport, nicht auf dem Router | EVE-JSON über einen Collector als Datensatz-Art `ids.alert` |
| Zeek | eigener Host mit Spiegelport | Zeek-JSON-Logs über einen Collector |
| NetFlow/IPFIX | Exporter evtl. auf dem Router, Kollektor auf einem Host | verdichtete Flow-Daten für Zielports und Verbindungsraten je Gerät |
| banIP | Router, nur kleine Listen | banIP-Logzeilen über Syslog; später ein Status-Abruf |
| CrowdSec | Agent auf einem Host, liest Syslog | Alarme über einen Collector |
| AdGuard Home | eigener Host (auf dem Router knapp, auf dem 1750E praktisch ausgeschlossen) | Query-Log/Statistik, ersetzt DNS-Abfrage-Logs ohne Verdrängung im Router-Ring |
| Unbound | besser auf einem Host | `unbound-control stats` |
| Lokale KI-Analyse | eigener Host, nur lokal, keine Daten in die Cloud | liest die Security-Routen; schreibt nichts zurück |

Ob die Pakete im OpenWrt-Feed verfügbar sind und was sie kosten, wurde nicht geprüft.
