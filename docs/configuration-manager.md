# Configuration Manager

<!-- Nutzerdoku ab 1.45.0. Keine IPs, MACs, Hostnamen echter Geräte, Passwörter oder Tokens;
     Beispiele nutzen 192.0.2.x und neutrale Namen. Jede Aussage ist am Code geprüft
     (config_manager.py, config_provider.py, config_collector.py, config_archive.py,
     config_snapshot.py, config_diff.py, config_restore.py, config_views.py, config_entities.py,
     config_crypto.py, config_vault.py, config_fleet_compare.py, config_const.py, api.py). Aufbau und Zusagen des Cores: docs/enterprise-core.md;
     Vertrag für Entwickler: docs/dev/configuration-api-v1.md; ACL: docs/dev/acl-tiers.md. -->

## Inhalt

1. [Was es tut und was nicht](#1-was-es-tut-und-was-nicht)
2. [Die drei Artefakte](#2-die-drei-artefakte)
3. [Auslöser](#3-auslöser)
4. [Versionen, Dedup und Aufbewahrung](#4-versionen-dedup-und-aufbewahrung)
5. [Drift-Erkennung](#5-drift-erkennung)
6. [Diff-Ansicht](#6-diff-ansicht)
7. [Panel „Enterprise → Konfiguration“](#7-panel-enterprise--konfiguration)
8. [Sensoren und Ereignisse](#8-sensoren-und-ereignisse)
9. [Berechtigungen auf dem Router](#9-berechtigungen-auf-dem-router)
10. [Backup und Wiederherstellung (Anleitung)](#10-backup-und-wiederherstellung-anleitung)
11. [Sicherheitshinweise und Schutzgrenzen](#11-sicherheitshinweise-und-schutzgrenzen)
12. [Last für Router und Home Assistant](#12-last-für-router-und-home-assistant)
13. [Bekannte Einschränkungen](#13-bekannte-einschränkungen)
14. [Fehlerklassen](#14-fehlerklassen)
15. [Archive verschlüsseln](#15-archive-verschlüsseln)
16. [Versionen beschreiben und löschen](#16-versionen-beschreiben-und-löschen)
17. [Zwei Router vergleichen](#17-zwei-router-vergleichen)

## 1. Was es tut und was nicht

Der Configuration Manager sichert die Konfiguration Ihrer OpenWrt-Router in Home Assistant,
hält mehrere Versionen vor, zeigt Unterschiede zwischen Versionen und dem aktuellen Stand und
erkennt Änderungen an der Router-Konfiguration („Drift“). Er baut auf dem Enterprise Core
(ab 1.44.0) auf: Ablage, Aufbewahrung, Freigaben, Audit-Log und Maskierung kommen vom Core,
nicht vom Manager.

**Was er in Phase 1 (1.45.0) nicht tut:**

- Er **spielt nie etwas auf einen Router zurück**, weder ein Archiv noch einzelne UCI-Werte.
  Es gibt keine Route, keinen Dienst und keinen Knopf dafür. Das Panel prüft eine
  Wiederherstellung nur und erklärt die manuellen Schritte ([Abschnitt 10](#10-backup-und-wiederherstellung-anleitung)).
- Er setzt Drift nie automatisch zurück. Sie sehen den Unterschied und entscheiden.
- Er hat keinen eigenen Update-Pfad für die Router-Firmware und löst kein Firmware-Update aus.
- Er verschlüsselt die gespeicherten Archive nicht von selbst. Ein Administrator kann die
  Verschlüsselung einschalten ([Abschnitt 15](#15-archive-verschlüsseln)).
- Er schickt nichts an externe Dienste.

**Standardmäßig AUS.** Solange der Schalter nicht gesetzt ist, ruft der Manager keinen
Router, legt nichts auf der Platte an und zeigt im Panel nur „ausgeschaltet“. Die Sensoren
gibt es trotzdem (Status `disabled`). Jede handelnde Route des Panels (Backup, Prüfen,
Schützen, Drift prüfen oder bestätigen, Restore-Prüfung, Export anfordern, freigeben und
herunterladen, ACL-Angebot, SSH-Pin, Ausführen) antwortet dann mit `disabled`, bevor der Core
etwas tut. Lesbar bleiben nur Übersicht, Router-Ansicht, gespeicherte Versionen, der Vergleich
zweier gespeicherter Versionen, der letzte Drift-Stand und offene Anfragen; ablehnen lässt
sich eine offene Anfrage weiterhin. Auch Beschreiben und Löschen gespeicherter Versionen
bleiben möglich, weil beides nur den Speicher in Home Assistant betrifft.

### Einschalten

Einstellungen → Geräte & Dienste → OpenWrt Router → der Router → **Konfigurieren**. Die
Felder stehen in den Optionen **je Router**. Die Felder erscheinen, sobald der Backup-Provider
beim Core angemeldet ist (die Integration meldet ihn selbst an) oder solange der Schalter an ist.

| Option (Schlüssel) | Auswahl | Vorgabe | Wirkung |
|---|---|---|---|
| `config_backup_enabled` | Schalter | **aus** | Gesamtschalter für diesen Router. Aus: kein Backup, keine Probe, kein Vergleich, kein Zeitplan; gespeicherte Versionen bleiben. Wirkt sofort, ohne Neuladen. |
| `config_backup_schedule` | `daily` / `off` | `daily` | `daily`: ein Backup pro Tag. `off`: nur Dienst, Panel, Release-Wechsel und Drift-Versionen. Wirkt nur bei eingeschaltetem Backup. |
| `config_backup_time` | Uhrzeit (`HH:MM:SS`, Ortszeit von Home Assistant) | `03:30:00` | Startzeit des Tageslaufs. Jeder Router bekommt einen festen Versatz von 0 bis 59 Minuten und 59 Sekunden dazu. |
| `config_drift_check` | Schalter | an | Drift-Prüfung, wenn die Poll-Daten eine konfigurationsnahe Änderung zeigen. Wirkt nur bei eingeschaltetem Backup. |
| `export_second_admin` | Schalter, einer für alle Router | **aus** | Einen Export muss ein anderer Administrator freigeben als der, der ihn beantragt hat ([Abschnitt „Export“](#export-nur-admin)). |

Der Manager liest die Optionen bei jedem Takt neu; es gibt keinen Update-Listener und kein
Neuladen. Aktuelle Zeitplan-Änderungen gelten daher spätestens beim nächsten
5-Minuten-Takt.

> **Warnung vor dem Einschalten:** Ein Archiv enthält **alle** Router-Geheimnisse, ohne
> [Verschlüsselung](#15-archive-verschlüsseln) im Klartext
> (`/etc/shadow`, WLAN-, VPN- und TLS-Schlüssel, SSH-Host-Keys). Lesen Sie
> [Abschnitt 9](#9-berechtigungen-auf-dem-router) und [Abschnitt 11](#11-sicherheitshinweise-und-schutzgrenzen),
> bevor Sie es einschalten.

## 2. Die drei Artefakte

Eine Version besteht aus bis zu drei Dateien:

| Artefakt | Inhalt | Wofür |
|---|---|---|
| `archive` | Das Archiv, wie es der Router liefert (`sysupgrade -b`-Format, `tar.gz`), unverändert. Enthält Geheimnisse; liegt im Klartext, solange die [Verschlüsselung](#15-archive-verschlüsseln) aus ist. | Wiederherstellung von Hand ([Abschnitt 10](#10-backup-und-wiederherstellung-anleitung)). |
| `uci` | Normalisierter UCI-Snapshot (JSON) der 14 Configs `network`, `wireless`, `firewall`, `dhcp`, `system`, `dropbear`, `uhttpd`, `rpcd`, `ddns`, `sqm`, `usteer`, `mwan3`, `upnpd`, `openvpn`. Geheimwerte stehen nur als gesalzene HMAC-Prüfwerte darin, nicht im Klartext. | Vergleich, Diff, Drift. |
| `inventory` | Paket- und Systeminventar (JSON): Board, Modell, OpenWrt-Release, Kernel, Paketmanager, installierte Pakete, Dateiliste des Archivs. | Prüfung vor einer Wiederherstellung, Anzeige. |

Das Archiv holt der Manager auf dem ersten Weg, der funktioniert:

1. **LuCI-Backup-Endpunkt** `cgi-backup` (Paket `cgi-io`) über denselben Host und dasselbe
   Protokoll wie die ubus-Verbindung, **nur bei HTTPS**. Er braucht das rpcd-Recht
   `cgi-io: backup` (lesen). Bei einem HTTP-Eintrag fragt der Manager diesen Weg gar nicht
   erst an (Fähigkeit `config.cgi_backup` „nicht verfügbar“, Grund `insecure_transport`).
2. **SSH als root**, fester Befehl `/sbin/sysupgrade --create-backup -`. Der SSH-Benutzer
   der Integration muss `root` sein; mit einem anderen Benutzer wird der Weg abgelehnt, ohne
   zu verbinden.

Meldet ein Weg „nicht vorhanden“ oder „keine Rechte“ (`not_available`, `permission`), geht
es zum nächsten; Router nicht erreichbar oder Zeitüberschreitung beendet den Versuch sofort,
ebenso ein zu großes Archiv (`too_large`). Ein Anmeldefehler, ein abgebrochener Transfer oder
ein ungültiges Archiv auf dem ersten Weg führt dagegen zum zweiten Weg.

**Router ohne Archivweg** (weder `cgi-io` noch root-SSH) bekommen nur den Snapshot: Die
Version hat dann den Typ `uci_snapshot` und gilt als vollständig (Status `ok`), enthält aber
**kein** Archiv. Das Panel zeigt „Nur UCI-Snapshot“; eine Wiederherstellung über LuCI oder
`sysupgrade -r` ist damit nicht möglich. Das gilt nur für HTTPS-Einträge: Ein **HTTP-Eintrag**
fordert bei jedem Backup ohne festen Typ das Archiv an; ohne root-SSH schlägt das Backup fehl
(Status `failed`, Grund `insecure_transport`) statt still nur den Snapshot zu sichern.

Liefert der Archivweg einen echten Fehler (zum Beispiel Zeitüberschreitung), der Snapshot aber gelingt, ist die Version `partial` mit der
Fehlerklasse des Archivs und zählt nicht als Bezugsbasis.

**Das erste Backup klärt den Archivweg.** Die Prüfung ruft nie ein Archiv ab (das würde auf
dem Router `sysupgrade` starten). Ob SSH als root ein Archiv liefert, zeigt sich deshalb erst
beim ersten Backup; ebenso der cgi-Weg, wenn rpcd keine klare Antwort gibt oder die Paketliste
unlesbar ist. Bleibt ein Weg so „ungeprüft“ (`not_probed`), fordert ein Lauf ohne festen Typ
auch bei HTTPS das Archiv an. Gelingt es nicht, bleibt der UCI-Snapshot: `uci_snapshot` mit
Status `ok`, wenn jeder Weg „nicht vorhanden“ oder „keine Rechte“ meldet, sonst `partial`.
Fordert ein Lauf das Archiv an und bekommt keins, steht je versuchtem Weg ein Grund in der
Version: `archive_unavailable:<Weg>.<Fehlerklasse>`, zum Beispiel `archive_unavailable:cgi.permission`
oder `archive_unavailable:ssh.auth`; bei einem HTTP-Eintrag zusätzlich
`archive_unavailable:cgi.insecure_transport`. Läuft die Zeit für das Archiv als Ganzes ab,
bevor die Kette antwortet, bekommt jeder Weg der Kette `<Weg>.timeout`.

**SSH-Port zu.** Ist bei einem root-Eintrag über HTTPS ohne `cgi-io` der SSH-Port 22 von Home
Assistant aus nicht erreichbar, endet jeder Lauf `partial` mit `unreachable` oder `timeout`,
bis die nächste Prüfung läuft. Das Panel nennt dann den SSH-Weg (der Router selbst hat
geantwortet) und als nächsten Schritt: SSH für Home Assistant freigeben oder `cgi-io`
installieren.

Den Snapshot liest der Manager zuerst per ubus (`uci get`); verweigert die rpcd-ACL das,
liest er mit `uci show` per SSH. Meldet ubus dagegen „nicht gefunden“, ist das endgültig: Die
Config fehlt auf dem Router, ein SSH-Versuch findet nicht statt.

**Fehlende optionale Configs** (zum Beispiel `sqm`, `mwan3`, `upnpd`, `openvpn`, `ddns`,
`usteer`, wenn das Paket nicht installiert ist, auf einem Access Point ohne Funk oder ohne
eigene Dienste auch `wireless`, `firewall` und `dhcp`) gelten als „nicht vorhanden“, nicht als
Lesefehler: Sie machen eine Version weder `partial` noch erzeugen sie `uci_failed`. Das gilt
seit 1.46.1 auch dann, wenn der SSH-Weg wegen eines noch nicht bestätigten Host-Keys gesperrt
ist. **`network` und `system`** gibt es auf jedem OpenWrt-Router; fehlen sie, ist der Lauf
`partial` (Fehlerklasse `incomplete`). Echte Lesefehler (rpcd verweigert die Config,
abgebrochene Antwort) bleiben Fehler; ein unklares Ergebnis wird nie zu „ok“.

**Ob der cgi-Weg geht**, zeigt die Fähigkeit `config.cgi_backup`: „verfügbar“ nur mit dem
rpcd-Recht `cgi-io: backup` und `cgi-io` in der Paketliste, „nicht verfügbar“ ohne das Recht
oder wenn die lesbare Paketliste kein `cgi-io` enthält. Ist das Recht da, die Paketliste aber
unlesbar, bleibt sie „noch nicht geprüft“, bis ein echter cgi-Archivlauf sie belegt (Archiv
erhalten: verfügbar; abgelehnt: dessen Grund; sichtbar ab der nächsten Prüfung, also nach
Einbinden, Firmware-Wechsel, Einschalten der Option oder ACL-Neuverteilung). Ein Archiv über
SSH belegt den cgi-Weg nicht. Unabhängig von der Anzeige fragt der Lauf in diesem Fall das
Archiv an (siehe oben), auch nach einer gemerkten Ablehnung: Wird `cgi-io` nachinstalliert,
nimmt der nächste Lauf das Archiv ohne HA-Neustart. Bestätigt rpcd bei einer Prüfung das
Recht, entfällt eine gemerkte Rechte-Ablehnung.

**Lauf ohne Archivversuch.** Fordert ein Lauf kein Archiv an, steht in der Version je Weg ein
Grund: `archive_not_attempted:cgi.<Ursache>` und `archive_not_attempted:ssh.<Ursache>`
(zum Beispiel `cgi.not_probed`, `ssh.pin_pending`), oder `archive_not_attempted:requested`,
wenn nur ein UCI-Snapshot verlangt war. Den Grund aus dem Host-Key-Pinning
(`ssh_host_key:pin_pending`, `mismatch`, …) zeigen Antworten und Panel als festen Code; der
Fingerprint selbst steht nie in den Warnungen.

## 3. Auslöser

Es gibt **einen** Takt für alle Router, alle 5 Minuten. Er rechnet nur im Speicher und
ruft keinen Router, solange nichts fällig ist. Läufe gehen nacheinander durch eine
Warteschlange: **Parallelität 1** für die ganze Flotte, unabhängig von der Zahl der Router.
Ein Lauf, der auf einen anderen trifft, zählt nicht als Fehler, sondern wird beim nächsten
Takt neu versucht.

| Auslöser | Bedingung | Version |
|---|---|---|
| **Täglich** | Option an, Zeitplan `daily`, Uhrzeit plus Versatz des Routers erreicht, heute noch kein geplanter Lauf | Grund `scheduled`, Archiv + Snapshot + Inventar |
| **Nachversuch** | Der Tageslauf scheiterte mit einem wiederholbaren Fehler (Router nicht erreichbar, Zeitüberschreitung) | einmal nach 15 Minuten |
| **Release-/Firmware-Wechsel** | Die Firmware-Version am Router-Datensatz weicht von der der neuesten brauchbaren Version ab; 300 s nach der ersten Beobachtung | Grund `release_change`, einmal je Router und Version |
| **Drift** | Die Poll-Daten ändern sich konfigurationsnah ([Abschnitt 5](#5-drift-erkennung)) | erst eine Drift-Prüfung; bei neuer, unbestätigter Drift eine Version vom Typ `uci_snapshot`, Grund `drift` |
| **Manuell** | Panel „Jetzt sichern“ oder Dienst | Grund `manual`, immer eine neue Version |

**Tageslauf und Staffelung.** Der Versatz ist je Router fest (aus der Router-ID abgeleitet,
0 bis 3599 Sekunden) und ändert sich nicht mit der Uhrzeit. Verpasst Home Assistant den
Zeitpunkt (aus, Neustart), wird der Lauf am selben Tag nachgeholt. Der Manager merkt sich den
Tag aus den gespeicherten Versionen; ein Neustart führt also nicht zu einem zweiten
Tageslauf, wenn heute schon einer lief.

**Release-Wechsel.** Verglichen wird die Firmware-Version des Routers (aus dem Core-Register)
mit der OpenWrt-Version der neuesten brauchbaren Version. Fehlt eine der beiden Angaben,
passiert nichts. Das Archiv nach dem Wechsel zeigt also den Stand **nach** dem Update; eine
Sicherung **vor** dem Update muss vorher entstehen (siehe unten).

### Manuell: Dienst `openwrt_router.create_config_backup`

| Feld | Pflicht | Beschreibung |
|---|---|---|
| `device_id` | ja | Ein oder mehrere OpenWrt-Router-Geräte dieser Integration (Geräteauswahl). |
| `note` | nein | Beschreibung, höchstens 200 Zeichen, keine Steuerzeichen. Nie Passwörter eintragen. |

Die Router laufen nacheinander. Mit `response_variable` kommt je Router
`{"router_id", "backup_id", "created", "status", "error_class"}` zurück (`created` ist
hier immer `true`, weil ein manuelles Backup stets eine neue Version anlegt). Scheitert nur ein Teil der Router, steht der Fehler im Ergebnis;
scheitern alle, endet der Aufruf mit einem Fehler. Der Dienst braucht einen Admin-Benutzer
oder eine Automation; Nicht-Admins werden abgelehnt. Ist die Option am Router aus, wird vor
jedem Lauf abgebrochen.

```yaml
actions:
  - action: openwrt_router.create_config_backup
    data:
      device_id: 0123456789abcdef0123456789abcdef   # Router-Gerät
      note: "Vor dem VLAN-Umbau"
    response_variable: result
  - action: persistent_notification.create
    data:
      title: "Router-Backup"
      message: >-
        Erstellt: {{ result.results[0].created }},
        Status: {{ result.results[0].status }}
```

### „Vor einem Firmware-Update“

Die Integration hat **keinen eigenen Update-Pfad**: Sie startet kein Firmware-Update und kann
deshalb nicht selbst „vorher“ sichern. Empfohlen: Rufen Sie den Dienst als Schritt vor dem
Update auf, in einem Skript oder von Hand, und prüfen Sie in den Sensoren, dass die Version
da ist, bevor Sie updaten.

```yaml
script:
  router_update_vorbereiten:
    sequence:
      - action: openwrt_router.create_config_backup
        data:
          device_id: 0123456789abcdef0123456789abcdef
          note: "Vor Firmware-Update"
        response_variable: result
      - condition: template
        value_template: "{{ result.results[0].status == 'ok' }}"
      # erst hier das Update über Ihren üblichen Weg (LuCI, attended sysupgrade, …)
```

Zusätzlich sichert der Manager 300 Sekunden nach einem erkannten Release-Wechsel (Stand nach
dem Update).

## 4. Versionen, Dedup und Aufbewahrung

**Metadaten je Version:** Zeitpunkt (`created_at`) und letzter gleicher Befund
(`last_seen_at`), Grund (`manual`, `scheduled`, `release_change`, `drift`), Typ
(`full_archive`, `uci_snapshot`, `partial`), Status (`ok`, `partial`, `failed`), ob geschützt,
wer sie angelegt hat (Benutzer, Automation, Modul, System; Benutzer-IDs gehen nie roh in
Antworten), OpenWrt-Version, Prüfzustand (`unverified`, `valid`, `invalid`, `corrupt`,
`missing`), Warnungen, Beschreibung und je Artefakt Art, Größe und SHA-256.

**Dedup.** Geplante und Drift-Versionen werden nicht neu gespeichert, wenn sie nur die letzte
wiederholen; dann wird nur `last_seen_at` verschoben (`created: false`). Manuelle Versionen
legen immer neu an, damit keine Beschreibung verloren geht. Warum nicht einfach die
Archiv-Prüfsumme? Zwei `sysupgrade -b`-Läufe über dieselben Dateien müssen nicht dieselben
Bytes ergeben (Zeitstempel und Header im Tar), die Prüfsumme der Datei würde also fast immer
abweichen. Darum vergleicht der Provider einen **Inhalts-Hash** über Dateinamen, Typen,
Rechte und Inhalte der Archiv-Mitglieder (ohne Zeiten, Besitzer und Reihenfolge); ohne Archiv
den Hash des UCI-Snapshots. **Zusätzlich** verlangt der Core seit 1.44.0 bei jeder Art, dass
die gespeicherten Dateien **byte-gleich** sind (SHA-256 des Cores). Gleicher Inhalts-Hash bei
abweichenden Bytes legt eine neue Version an (der Core zählt das als `dedup_refused_sha256`).
Ob echte Router Archive byte-gleich liefern, wurde nicht gemessen; wenn nicht, wächst der
Speicher mit jedem Tag um ein Archiv, bis die Aufbewahrung ausdünnt.

**Aufbewahrung (Core, GFS):** je Router die neueste brauchbare Version von **7 Tagen, 4
Wochen und 6 Monaten**. Die Aufbewahrung läuft nach jeder neu gespeicherten Version. Es gibt
keine Felder dafür je Router; die Werte gelten für die ganze Installation.

- **Geschützte Versionen**, die neueste brauchbare Version und die Bezugsversion der Drift-Prüfung
  werden nie entfernt. Schützen
  und Aufheben geht im Panel (Knopf „Schützen“).
- **Manuelle Versionen** und Versionen vom Typ `pre_*` werden vom GFS-Ausdünnen nie berührt.
- **Größenlimit (Core):** 50 MiB je Router und 250 MiB insgesamt (Standardwerte). Ein Archiv
  über 16 MiB komprimiert wird gar nicht erst übernommen (`too_large`). Ist das Limit erreicht,
  läuft die Aufbewahrung einmal und die Speicherung wird einmal wiederholt; reicht das nicht,
  scheitert sie mit `storage_full`. Ein Ereignis `configuration.storage_limit_exceeded` meldet es.
  Muss das Limit Versionen entfernen, kommen automatische vor manuellen. Reicht am Ende das
  Entfernen einer manuellen Version, bleiben die neuesten automatischen erhalten, soweit sie passen.

Von Hand löscht ein Administrator im Panel ([Abschnitt 16](#16-versionen-beschreiben-und-löschen)). Wird ein
Router-Eintrag aus Home Assistant entfernt, verschiebt der Core seine Versionen nach
`removed/<router_id>/` und protokolliert das.

## 5. Drift-Erkennung

Drift heißt: Die Konfiguration auf dem Router weicht von der Bezugsversion ab. Im Panel heißt
das „Änderungen am Router“. Der Manager vergleicht dazu den **aktuellen UCI-Stand** (14 Configs, live vom Router gelesen) mit der
Bezugsversion, standardmäßig der neuesten brauchbaren Version, oder der Version, die Sie
zuletzt als neuen Stand übernommen haben. Eine Version, die nur wegen einer Drift entstand, zählt
dabei nicht (außer es gibt keine andere): Ihren Stand hat noch niemand bestätigt. Die
Bezugsversion und die, gegen die die letzte Drift gefunden wurde, bleiben von der Aufbewahrung
verschont, sonst ließen sich die Unterschiede nicht mehr zeigen.

**Wann geprüft wird.**

- **Automatisch** (Option `config_drift_check`): Der Manager vergleicht nach jedem Poll einen
  Fingerprint aus konfigurationsnahen Poll-Daten, ohne zusätzlichen Router-Aufruf: Board und
  Release, Hostname, WAN-Interface und -Protokoll, je Funkschnittstelle UCI-Abschnitt, SSID,
  Band, Aktiv-Flag und Modus, Interface-Namen mit IPv4-Adresse und Präfix (nicht bei Uplinks),
  VLAN-Zuordnung der Ports, DHCP-Pools und der Aktiv-Status von Diensten. Zähler, Uptime,
  Clients, Signal, Kanal und Link-Status zählen nicht. Ändert sich der Fingerprint, wartet der
  Manager **5 Minuten (Entprellung)** und prüft dann, **höchstens einmal je Stunde** (also
  höchstens 24 Prüfungen je Router und Tag). Der erste Wert nach dem Start ist nur Bezug und
  löst nichts aus. Gibt es noch keine Bezugsversion, wartet er auf den Tageslauf.
- **Von Hand:** „Jetzt vergleichen“ im Panel, ohne Stundengrenze.

> **Grenze:** Änderungen, die der Fingerprint nicht abbildet (zum Beispiel eine
> Firewall-Regel oder ein Dropbear-Port), löst die automatische Prüfung nicht aus. Sie
> erscheinen bei der manuellen Prüfung oder im Vergleich mit dem aktuellen Stand.

**Neue Drift → neue Version.** Ist die Drift neu (`drift_id` noch nicht gesehen) und nicht
bestätigt, legt der Manager eine Version vom Typ `uci_snapshot`, Grund `drift`, an: **höchstens
4 je Router und Tag**, gezählt je Versuch.

**Bereiche.** Jede Änderung bekommt einen Bereich: `vlan`, `interface`, `mgmt_ip`, `firewall`,
`dhcp`, `dns`, `wlan`, `routing`, `services`, `ssh`, `system`, `other` (nicht eingestuft).

**Risikostufen:** `critical`, `high`, `medium`, `low`. Ein reines Umsortieren gilt als `low`.
**Als kritisch gilt:**

- die **Management-IP**: Adress-, Netzmasken-, Protokoll-, Geräte- und Gateway-Optionen des
  Interfaces, über das Home Assistant den Router erreicht;
- **VLAN** (`bridge-vlan`, Switch-Abschnitte, `ports`/`type`/`vid` an Geräten);
- **Firewall**: `defaults`, Zonen-Optionen `input`/`network`/`device`/`subnet`, jede
  Eingangsregel ohne `dest`, jede Regel und Weiterleitung auf Port 22 oder 80/443;
- **SSH-Zugriff und Web-Verwaltung**: jede Änderung in `dropbear`, `uhttpd` und `rpcd`;
- **Uplinks** (`wan`, `wan6`, `wwan` und das erkannte WAN-Interface);
- das Hinzufügen oder Entfernen ganzer Zonen, Bridge-VLANs, Geräte und Interfaces.

Ist das Management-Interface nicht sicher bekannt (Host ist ein Name oder per DHCP vergeben),
wird **jede Adressänderung** an Nicht-Uplink-Interfaces als kritisch gewertet.

**Eigene Änderungen.** Schaltet die Integration selbst etwas am Router, steht das im Audit des
Cores. Passt eine gefundene Änderung genau zu so einem erfolgreichen Eintrag seit der
Bezugsversion, zählt sie als eigene (`own_count`):

| Schaltung über Home Assistant | erklärt |
|---|---|
| WLAN an oder aus (auch WLAN-Nachtruhe) | `disabled` in `wireless`, nur in der passenden Richtung |
| Kanal, Kanalbreite (automatische Kanalwahl) | `channel` bzw. `htmode` eines Funkmoduls |
| WLAN-Passwort auf allen Routern | `key` eines WLANs |
| Portfreigabe öffnen oder schließen | `enabled` einer Weiterleitung oder Regel, nur in der passenden Richtung |
| Gerät ins VPN aufnehmen oder entfernen | ein ganzer WireGuard-Peer |
| Router-Update | Änderungen der Stufen `low` und `medium` (OpenWrt stellt Einstellungen selbst um) |

Sind alle Änderungen eigene, zeigt das Panel „Von dir geändert“ und Risiko „Niedrig“; eine
kritische bleibt kritisch. Das ist nur ein Hinweis: Bestätigt wird nichts von selbst. Änderungen
über SSH, LuCI oder andere Werkzeuge kennt der Audit nicht. Grenze: Ändert jemand im selben
Zeitraum dieselbe Option von Hand, lässt sich das nicht unterscheiden.

**Übernehmen oder nur als gesehen merken.**

- **Nur als gesehen merken** (`acknowledged`): Die Bezugsversion bleibt; die Drift gilt nicht
  mehr als offen.
- **Übernehmen** (`known`, in der Zeile oder „Als neuen Stand übernehmen“ im Detail): Der aktuelle Stand wird die neue Bezugsbasis. Dafür
  nimmt der Core zuvor eine Version des aktuellen Stands auf (ein weiterer Lesedurchgang).
  Eine Notiz (höchstens 200 Zeichen) ist möglich.

Der Manager **setzt nie automatisch zurück**; Sie müssen den Router selbst ändern.

**„Nicht vergleichbar“ ist ein eigener Zustand.** Konnte eine Config nur auf einer Seite
gelesen werden, oder lassen sich Geheimwerte nicht vergleichen (anderer Installations-Schlüssel),
steht der Befund als nicht vergleichbar da, nie als „alles in Ordnung“. Eine Drift mit nicht
vergleichbaren Anteilen wird als `unknown_count` gezählt und lässt sich bestätigen, aber nicht
als bekannt übernehmen. Fehlt der Installations-Schlüssel, erscheint ein Reparatur-Hinweis
(Details im Core).

## 6. Diff-Ansicht

Der Vergleich zeigt je Änderung Bereich, Config, Abschnitt, Option und eine Operation:

- **hinzugefügt**, **entfernt** oder **geändert**;
- gruppiert nach Bereich, nach Risiko eingefärbt, kritische Bereiche zuerst und aufgeklappt;
- **Geheimwerte nie im Klartext**: Bei Passwörtern, Schlüsseln und Ähnlichem steht nur
  „Geheimer Wert geändert (Inhalt wird nicht angezeigt)“. Die Maskierung geschieht auf dem
  Server (Core und Ergänzung des Managers), nicht im Browser. Die Erkennung geht nach
  Optionsnamen; ein ungewöhnlich benanntes Geheimnis kann sie verfehlen.

Verglichen werden **zwei Versionen desselben Routers** oder eine Version mit dem **aktuellen
Stand** („Aktueller Stand (Router)“). Letzteres liest die Konfiguration einmal vom Router
(14 Aufrufe) und braucht eingeschaltetes Backup. Eine zu lange Liste wird als gekürzt
gekennzeichnet, ein Vergleich mit fehlenden Configs als unvollständig. Zwei verschiedene Router
vergleicht ein eigener Bereich ([Abschnitt 17](#17-zwei-router-vergleichen)).

## 7. Panel „Enterprise → Konfiguration“

Der Eintrag erscheint in der Seitenleiste unter **Enterprise**, Untertab **Konfiguration**,
Titel „Configuration Manager“, und **nur für Administratoren**. Alle Routen dahinter
antworten Nicht-Admins immer mit 403, auch wenn das Topologie-Panel für alle Benutzer
offen ist. Das Panel ist deutsch.

**Übersicht.** Eine Zeile je Router: Backup-Status, letztes Backup, Versionen, Änderungen
am Router, OpenWrt-Version und Risiko. Bei offenen Änderungen stehen dort ihre Zahl, wie viele
kritisch sind, wie viele von Ihnen kommen, und die Knöpfe **Übernehmen** und **Ansehen**. Sind
kritische dabei, gibt es in der Zeile nur „Ansehen“. Das Risiko ist das höchste der gefundenen
Änderungen; bei Funden von vor diesem Stand, die es nicht nennen, „Mittel“. Oben steht die Zahl offener
Freigaben. „Letztes Backup“ ist der letzte gute Lauf: Ein Lauf mit unveränderter Konfiguration legt
keine neue Version an, zählt aber (Feld `last_success_at`). Nur wenn drei Tage lang kein Lauf
gelang, steigt das Risiko auf „Mittel“. Läuft ein Backup, fragt die Ansicht alle 5 Sekunden nach, höchstens 5 Minuten.

**Router-Detail.** Kennzahlen (letztes Backup, Versionen, OpenWrt, Zeitplan, nächster Lauf,
Archivweg: Vollarchiv, nur UCI-Snapshot, keiner), dann die Abschnitte. Ist der letzte
Lauf jünger als die Version, steht dabei „unverändert seit <Zeit>“. Gibt es noch keine
brauchbare Version, aber einen unvollständigen Lauf, steht bei „Letztes Backup“
„letzter Versuch: unvollständig, <Zeit>“. Bei „Unvollständig“ nennt ein Hinweis die Fehlerart,
die Gründe der neuesten Version in Klartext (auch je gescheitertem Archivweg, etwa „Archiv über
SSH fehlgeschlagen: Anmeldung fehlgeschlagen“) und den nächsten Schritt (zum Beispiel
„SSH-Host-Key bestätigen“; bei einem ungeprüften Weg „Jetzt sichern“, weil dieser Lauf das
Archiv anfordert).

- **Backup jetzt**: Beschreibung (höchstens 200 Zeichen) und „Jetzt sichern“. Kommt der Auftrag zu früh (429), sind alle Knöpfe,
  die diesen Router sichern, bis zum Ende der Wartezeit gesperrt, auch wenn der Router zwischendurch geschlossen wird, und in
  „Einfach“ genauso. Daneben steht, ab wann es wieder geht. Danach sind sie wieder frei; von selbst startet nichts. Nennt die
  Antwort keine Wartezeit, sperrt das Panel nichts und nennt auch keine.
- **Was nach „Jetzt sichern“ dasteht:** „gesichert“ nur, wenn Home Assistant eine neue Version bestätigt (gültige ID,
  `created: true`, Status `ok`). „Nur ein Teil wurde gesichert“ und „fehlgeschlagen“ sind eigene Sätze. Alles andere heißt
  „Sicherung nicht bestätigt“: eine unbrauchbare Antwort, eine abgebrochene Verbindung, ein Fehler ohne Code der Integration. Die Version
  kann dann trotzdem da sein, deshalb führt ein Knopf zur Versionsliste, und das Panel sendet den Auftrag nie von selbst noch einmal.
  Die Bestätigung belegt, dass die Version gespeichert ist, nicht, dass sie sich wiederherstellen lässt.
- **Zugang**: Fähigkeiten, SSH-Host-Key bestätigen oder zurücksetzen, Angebot für das
  Router-Recht (nur sichtbar, wenn etwas nötig ist, [Abschnitt 9](#9-berechtigungen-auf-dem-router)).
  „Für das Backup fehlen dem Router Leserechte“ steht nur, wenn sie wirklich fehlen (Backup
  am Recht gescheitert, UCI nicht lesbar oder kein Archivweg mehr); läuft das Archiv, etwa per
  SSH als root, ist das Angebot als optional beschrieben.
- **Änderungen am Router**: Zustand, Zähler (kritisch, nicht einstufbar), „Jetzt vergleichen“,
  „Unterschiede ansehen“, „Als neuen Stand übernehmen“, „Nur als gesehen merken“.
- **Offene Freigaben**: begonnene Exporte fortsetzen, freigegebene herunterladen, Anträge eines anderen
  Administrators ansehen und entscheiden.
- **Versionen**: Zeitleiste der letzten 30 Tage, Tabelle mit Zeit, Typ/Grund, Größe,
  Prüfsumme des gespeicherten Inhalts (Archiv, sonst UCI-Snapshot, sonst „–“; nie die des
  Inventars; gekürzt, voller Wert beim Daraufzeigen), Prüfzustand, Beschreibung und den
  Aktionen **Prüfen** (Bytes gegen Prüfsumme und Struktur), **Schützen**, **Exportieren**,
  **Wiederherstellung prüfen**, **Vergleichen**, **Beschreiben**, **Löschen**. Eine
  verschlüsselte Version trägt die Marke „verschlüsselt“.
- **Vergleich**: [Abschnitt 6](#6-diff-ansicht).

Unter der Übersicht stehen **Router vergleichen** ([Abschnitt 17](#17-zwei-router-vergleichen)) und
**Archiv-Verschlüsselung** ([Abschnitt 15](#15-archive-verschlüsseln)).

**Ansicht „Einfach“.** Administratoren sehen dort die Karte „Router-Sicherungen“: ein Satz, ob alle
Router gesichert sind, je Router die gespeicherten Sicherungen mit „Beschreiben“ und „Löschen“, dazu
„Zwei Router vergleichen“ und „Sicherungen verschlüsseln“. „Alle Router jetzt sichern“ sichert jeden Router, dessen
Sicherung eingeschaltet ist, nacheinander über denselben Weg wie „Jetzt sichern“ in „Experte“. Schlägt es bei einem fehl,
geht es mit dem nächsten weiter, und am Ende steht da, welcher fehlt und warum. Eine unvollständige Sicherung zählt als
fehlend. Danach sichert der Knopf nur noch die fehlenden; was bei den übrigen offen war, bleibt stehen. Eine nicht bestätigte
Sicherung zählt weder als gesichert noch als fehlend, dort steht „Versionsliste ansehen“. Ein Router, der nach einer zu frühen
Sicherung noch wartet, wird ausgelassen, die anderen gehen weiter. Die Wartezeit ist dieselbe wie in „Experte“. Herunterladen und die Anleitung zum
Wiederherstellen stehen nur in „Experte“.

**Zustände** (jede Ansicht zeigt sie): Laden; alter Stand, wenn das Nachladen scheitert („Das ist noch der Stand von …“ mit „Neu laden“); kein Admin (403); Integration nicht geladen
oder Core aus (410/503) mit „Erneut versuchen“; fremdes Backup-Modul beim Core (nur Lesen);
Option aus (Hinweis auf die Router-Optionen); fehlende Rechte oder noch nicht geprüft
(Hinweis auf „Zugang“); SSH-Pin ausstehend oder abweichend (rote Warnung bei Abweichung);
keine Versionen (Knopf „Jetzt sichern“); Backup läuft; Fehler mit Fehlerart und „Erneut
versuchen“; Änderungen offen, gesehen oder übernommen; Freigabe abgelaufen („Neu beantragen“).

## 8. Sensoren und Ereignisse

Je Router, am Gerät des Routers, auch bei ausgeschaltetem Backup. `unique_id` ist
`<Router-ID>_<Schlüssel>`. Die Entitäten lesen nur den Speicher der Integration und rufen nie
einen Router.

| Schlüssel (`translation_key`) | Typ | Wert |
|---|---|---|
| `config_last_backup` | Sensor, Zeitstempel | Zeitpunkt der neuesten brauchbaren Version |
| `config_backup_status` | Sensor, Aufzählung | `ok`, `partial`, `failed`, `running`, `disabled`, `never`; Attribute `error_class`, `error_reason` (Grund bei `failed`, z. B. `insecure_transport`; nach einem HA-Neustart leer), `last_attempt_at`, `next_run_at` |
| `config_versions` | Sensor, Zähler, Kategorie „Diagnose“ | Zahl gespeicherter Versionen |
| `config_drift` | Binärsensor, Problem | an bei offener, unbestätigter Drift; unbekannt, solange nie geprüft; Attribute `drift_id`, `critical_count`, `unknown_count`, `changes`, `own_count`, `comparison`, `checked_at` |

Die Namen sind „Last configuration backup“, „Configuration backup status“, „Configuration
versions“ und „Configuration drift“ (deutsch entsprechend). Statuswerte: `failed` heißt, der
letzte Versuch scheiterte nach dem letzten Erfolg (auch nach einem HA-Neustart, aus dem
Audit des Cores); fehlt dem Router das Backup-Recht, zeigt ein geplanter Lauf ebenfalls
`failed` mit `error_class` `permission` bzw. `not_available` statt still `ok`; `partial` heißt, die neueste Version ist unvollständig
(zum Beispiel nur der Snapshot nach einem Archivfehler); `never` heißt noch keine Version; `disabled` Backup aus.

**Ereignisse.** Der Manager sendet ein eigenes Ereignis: `config_manager.backup_blocked`
(höchstens einmal je Router und Tag, `data.error_class` `permission` oder `not_available`),
wenn ein geplanter Lauf am fehlenden Backup-Recht scheitert. Er hört auf die Ereignisse
des Cores (Bus-Ereignis `openwrt_router_core_event`, Typ im Feld `type`) mit dem Präfix
`configuration.`, `router.adopted` und `security.config_option_changed`, um Sensoren
aktuell zu halten. Die Core-Typen, die er auslöst oder mitliest:

| Typ | Wann |
|---|---|
| `configuration.backup_created` | nur bei **neuer** Version |
| `configuration.backup_failed` | Fehler, je Fehlerklasse 24 Stunden lang nur gezählt |
| `configuration.backup_recovered` | erstes Gelingen nach Fehlern |
| `configuration.backup_validated` | Prüfung einer Version |
| `configuration.backup_protection_changed` | Schützen / Aufheben |
| `configuration.backup_exported` | ein Export wurde eingelöst |
| `configuration.backup_deleted` | Versionen von Hand gelöscht |
| `configuration.backup_note_changed` | Beschreibung geändert (ohne den Text) |
| `configuration.encryption_changed` | Verschlüsselung eingerichtet, Passphrase geändert, entsperrt, gesperrt, ausgeschaltet oder Archive umgewandelt (`data.step`) |
| `configuration.retention_applied` | Aufbewahrung hat Versionen entfernt |
| `configuration.drift_detected` | neue Drift |
| `configuration.drift_acknowledged` | Drift bestätigt oder als bekannt markiert |
| `configuration.change_critical` | Drift mit kritischer Änderung |
| `configuration.change_unknown` | Drift mit nicht einstufbarer Änderung |
| `configuration.drift_incomplete` | Prüfung konnte nicht alles vergleichen |
| `configuration.restore_checked` | Wiederherstellungs-Prüfung |
| `configuration.integrity_failed` | gespeicherte Datei beschädigt oder fehlt |
| `configuration.storage_swept`, `…storage_limit_exceeded`, `…router_archived` | Ablage |

Ereignisse tragen nur IDs, Zähler und Fingerprints. Beispiel: Benachrichtigung bei kritischer
Drift.

```yaml
triggers:
  - trigger: event
    event_type: openwrt_router_core_event
    event_data:
      type: configuration.change_critical
actions:
  - action: notify.notify
    data:
      message: "Kritische Konfigurationsänderung an einem OpenWrt-Router."
```

## 9. Berechtigungen auf dem Router

Die Standard-ACL der Integration (v9) enthält die Rechte für das Archiv **nicht**. Das Backup
braucht die ACL-Stufe `config_backup_read` mit diesen rpcd-Rechten (alle nur **lesend**):

- `cgi-io: backup` (das Archiv über `cgi-backup`);
- `uci`: die 14 Configs aus [Abschnitt 2](#2-die-drei-artefakte);
- `rpc-sys: packagelist` (Paketliste).

> **Dieses Recht gibt Home Assistant Lesezugriff auf ALLE Geheimnisse des Routers**:
> Passwort-Hashes aller Logins (auch root), SSH-Host-Keys, VPN- und TLS-Schlüssel, WLAN-,
> VPN- und DDNS-Passwörter. Wer den rpcd-Login von Home Assistant nutzen kann, kann sie lesen.

**Nur auf Angebot, nie automatisch.** Die Stufe wird nur angeboten, wenn `config_backup_enabled`
am Router an ist. Auf den Router wird sie erst nach einer ausdrücklichen Einzelfreigabe
geschrieben. **Nicht bei HTTP-Einträgen:** Dort nützt `cgi-io: backup` nichts und gehörte zu
einer Sitzung, deren Token unverschlüsselt läuft. Das Panel bietet die Stufe dann nicht an;
Angebot und Ausführen werden abgelehnt (`capability_unavailable`, Grund `insecure_transport`),
auch für eine Freigabe, die noch unter HTTPS erteilt wurde. Der Ablauf im Panel, Abschnitt „Zugang“:

1. Angebot beantragen. Das Panel zeigt neue und entfallende Rechte sowie die Risiken.
2. Haken setzen („verstanden“) und freigeben. Ein Admin darf seinen eigenen Antrag freigeben;
   die Freigabe gilt 15 Minuten und ist an Router und Inhalt gebunden.
3. Ausführen. Der Core sichert die alte ACL-Datei, schreibt die neue, startet rpcd einmal
   neu, prüft die Fähigkeiten neu und schreibt Befehl und Rückweg (`rollback_command`) in das
   Sicherheits-Log. Eine so verteilte ACL bleibt bei HA-Neustarts erhalten.

Das Schreiben per SSH läuft nur über den gepinnten Weg des Cores ([Abschnitt 11](#11-sicherheitshinweise-und-schutzgrenzen)).

**Was ohne das Recht passiert.**

| Fall | Ergebnis |
|---|---|
| Recht `cgi-io: backup` fehlt, SSH-Benutzer ist `root` | Archiv per SSH |
| Recht fehlt, kein root-SSH | nur UCI-Snapshot (sofern `uci` lesbar ist) |
| nichts lesbar | Fehlerklasse `permission` |
| `cgi-io` nicht installiert | wie „Recht fehlt“, Fehlerklasse `not_available` |
| Eintrag nutzt HTTP, SSH-Benutzer ist `root` (gepinnt) | Archiv per SSH |
| Eintrag nutzt HTTP, kein root-SSH | Archiv-Backup abgelehnt: Status `failed`, Fehlerklasse `not_available`, Grund `insecure_transport` |

**Pakete.** Für den cgi-Weg brauchen Sie auf dem Router **`cgi-io`** und **LuCI** (die
`cgi-backup`-Verknüpfung legt LuCI an). Die Paketliste liest `rpc-sys packagelist`
(`rpcd-mod-rpcsys`); **`rpc-sys` fehlt auf manchen Geräten**. Dann liest der Manager die Liste
per SSH: `apk list -I` bei OpenWrt 25.12 und neuer, `opkg list-installed` bei älteren. Ohne
Paketliste ist das Inventar `partial`, das Backup selbst gelingt trotzdem.

## 10. Backup und Wiederherstellung (Anleitung)

> **In Phase 1 führt die Integration KEINE Wiederherstellung aus.** Alles unten machen Sie
> selbst auf dem Router. **Jede Wiederherstellung ist nicht automatisch reversibel**: Das
> Einspielen überschreibt die Konfiguration, auch Passwörter, SSH- und TLS-Schlüssel;
> `sysupgrade -r` hat keinen Rückweg. Legen Sie vorher eine aktuelle Sicherung an.

### Export (nur Admin)

Ein Archiv herunterzuladen ist eine kritische Aktion mit Freigabe, weil es alle Geheimnisse
enthält. Im Panel bei der Version „Exportieren“:

1. **Antrag**: Artefakt wählen (Archiv, UCI-Snapshot oder Inventar).
2. **Bestätigung**: Haken „Ich habe verstanden, dass die Datei alle Passwörter und Schlüssel
   im Klartext enthält“, dann freigeben.
3. **Download**: **genau ein** Download je Freigabe. Ein zweites Einlösen scheitert.

**Mit einem zweiten Administrator** (Option `export_second_admin`, ab Werk aus, gilt für alle Router): Den
zweiten Schritt macht dann ein anderer Administrator. Er findet den Antrag beim selben Router unter „Offene
Freigaben“. Das Fenster des Antragstellers fragt alle 10 Sekunden nach und bietet danach den Download an; auch
später steht der freigegebene Export dort zum Fortsetzen. Herunterladen kann nur, wer beantragt hat. Der
Antragsteller kann seinen Antrag zurückziehen. Kennt Home Assistant keinen zweiten aktiven Administrator, wird
der Antrag gleich abgelehnt (`no_second_admin`). Eine Benachrichtigung gibt es nicht, also kurz Bescheid sagen.
Grenze: Jeder Administrator kann die Option wieder ausschalten. Sie schützt vor Versehen, nicht vor einem
böswilligen Administrator.

Die Freigabe gilt 15 Minuten und geht bei einem HA-Neustart verloren (dann neu beantragen).
Jeder Export steht im Audit-Log (`configuration.backup_exported`). Die Datei heißt
`<Router-ID>-<Versions-ID>-archive.tar.gz`. Vor der Auslieferung rechnet der Server die
SHA-256 neu; weicht sie ab, geht kein Byte hinaus (`backup_integrity_failed`).

### Prüfsumme prüfen

Die SHA-256 steht in der Versionsliste (voller Wert beim Daraufzeigen) und im Antwort-Kopf
`X-Checksum-SHA256` des Downloads. Prüfen Sie die Datei vor dem Einspielen:

```sh
sha256sum rtr_xxxxxxxx-bkp_xxxxxxxx-archive.tar.gz
```

Der Wert muss übereinstimmen. Die Prüfsumme zeigt nur, dass die Datei seit dem Speichern
unverändert ist; sie sagt nichts darüber, ob der Router beim Sichern vertrauenswürdig war.

### Restore-Prüfung im Panel

„Wiederherstellung prüfen“ (nur für Versionen mit Archiv) prüft die Version gegen den Router,
von dem sie stammt, und liest dafür die aktuelle Konfiguration und das Inventar vom Router
(etwa 15 Aufrufe). Das Ergebnis:

- **Blockierend** (Wiederherstellung abbrechen): Archiv ungültig, Prüfsumme stimmt nicht, anderes
  Board, anderes Switch-Modell (swconfig statt DSA oder umgekehrt).
- **Warnungen**: Board oder Release unbekannt, älteres Release (Downgrade), Wechsel der
  Hauptversion, Firewall-Wechsel fw3 → fw4, anderer Paketmanager (opkg/apk), fehlende Pakete,
  unbekannte Paketliste, unvollständiges Inventar, **Aussperr-Risiko** (Änderungen an
  Management-IP, VLAN, Firewall oder SSH/uhttpd/rpcd), Passwort-, SSH- und TLS-Dateien im
  Archiv (der Login kann sich ändern), nicht vergleichbare Configs.
- **Vorschau**: die Unterschiede „aktueller Stand → Archiv“ (maskiert), betroffene Bereiche,
  ob ein Neustart nötig ist und ob die Verbindung abbrechen kann.

### Manuelle Wiederherstellung, Schritt für Schritt

1. Restore-Prüfung ansehen. Bei „Nicht kompatibel“ **abbrechen**.
2. Eine **aktuelle Sicherung** des jetzigen Stands anlegen und exportieren.
3. Ändert die Prüfung Zugang, Management-IP oder Firewall-Eingang: **Konsole oder
   Failsafe-Modus bereithalten** (unten).
4. Fehlende Pakete vorher auf dem Router installieren (`apk add …` bei OpenWrt 25.12,
   `opkg install …` bei älteren; Paketnamen können sich unterscheiden).
5. Archiv exportieren, Prüfsumme prüfen.
6. Einspielen, **eine** der Möglichkeiten:
   - **LuCI:** System → Sichern/Aktualisieren (Backup / Flash Firmware) → Sicherung
     wiederherstellen (Restore backup), Archiv hochladen. Auf englischer Oberfläche:
     System → Backup / Flash Firmware.
   - **Kommandozeile:** Archiv per `scp` auf den Router kopieren, dann
     `sysupgrade -r /tmp/backup.tar.gz` und anschließend `reboot`.
7. Der Router startet neu. WLAN und Netzwerk fallen kurz aus.

### Prüfliste danach

- Der Router antwortet (Ping, LuCI-Anmeldung).
- Management-IP und Zugang (SSH, LuCI) sind wie erwartet; Passwort und Schlüssel können sich
  geändert haben, weil das Archiv sie überschreibt.
- Interfaces und Uplink: WAN verbunden, Internet erreichbar.
- Dienste: WLAN sendet, Clients verbinden sich, DHCP und DNS arbeiten.
- VLANs und Firewall-Zonen verhalten sich wie vorher.
- Die Integration in Home Assistant ist wieder verbunden.
- **Konfiguration entspricht dem Erwarteten:** im Panel „Jetzt vergleichen“. Der Router muss
  zur eingespielten Version passen (ohne Unterschiede oder nur die, die Sie erwarten). Ein
  Host-Key-Wechsel nach der Wiederherstellung ist möglich (SSH-Pin neu bestätigen).

### Wenn Sie ausgesperrt sind

Der Router lässt sich über das Netzwerk nicht mehr erreichen:

1. **Failsafe-Modus:** Router neu starten und beim Start die Reset-Taste (oder die für das
   Gerät dokumentierte Taste) drücken, bis die LED schnell blinkt. Der Router kommt mit
   Standard-Adresse und ohne Passwort hoch; verbinden Sie einen Rechner direkt per Kabel.
   Dann `mount_root` und die Konfiguration unter `/etc/config/` von Hand korrigieren.
2. **Serielle Konsole:** Haben Sie eine, ist sie der sicherste Weg: Fehler in `/etc/config/`
   beheben oder den Failsafe-Modus von dort steuern.
3. **Werksreset als letzter Ausweg:** im Failsafe-Modus `firstboot` und `reboot`. Das löscht
   die gesamte Konfiguration; danach das Archiv erneut einspielen oder neu einrichten.

Die genaue Taste, die Standard-Adresse und das Verhalten sind gerätespezifisch; die
OpenWrt-Seite zu Failsafe und Werksreset und die Geräteseite sind maßgeblich. Das hier ist
eine Gedächtnisstütze, keine Anleitung für Ihr Gerät.

## 11. Sicherheitshinweise und Schutzgrenzen

- **Archive enthalten Geheimnisse**: WLAN-Passwörter, Schlüssel, Passwort-Hashes. Ohne die
  freiwillige [Verschlüsselung](#15-archive-verschlüsseln) liegen sie im Klartext; der Schutz besteht
  dann aus Dateirechten, dem abgeschotteten Ordner und der Verschlüsselung Ihrer HA-Backups.
- **Ablage:** `<HA-Konfigurationsordner>/openwrt_router/config_backups/<Router-ID>/`, Ordner
  mit Modus `0700`, Dateien mit `0600` (wo das Dateisystem Unix-Rechte kennt), atomar
  geschrieben. **Nicht** unter `www`; der Ordner wird nie über HTTP ausgeliefert.
- **Wer Zugriff auf das HA-Dateisystem oder auf HA-Backups hat, kann unverschlüsselte Archive lesen.**
  Home Assistant Backups enthalten den Konfigurationsordner normalerweise mit: **verschlüsseln
  Sie HA-Backups** und behandeln Sie sie wie ein Passwort.
- **Nur Admins.** Alle Routen des Managers verlangen Anmeldung und Admin-Rechte (403 sonst),
  Antworten tragen `Cache-Control: no-store`. Benutzer-IDs verlassen die Integration nur als
  Pseudonym.
- **Maskierung auf dem Server**, nie im Browser: Antworten, Logs, Ereignisse und Diagnose
  zeigen keine Geheimwerte.
- **Nichts geht an externe Dienste.** Der Manager spricht nur mit Ihren Routern.
- **Archivprüfung ohne Entpacken.** Ein Archiv wird nie auf die Platte entpackt. Es wird im
  Speicher geprüft: relative Pfade ohne `..`, NUL, Steuerzeichen und Backslashes; nur
  reguläre Dateien, Verzeichnisse und Symlinks; Symlinks nur innerhalb des Archivs oder auf
  Laufzeitpfade des Routers (`/etc/`, `/usr/`, `/lib/`, `/tmp/`, `/var/`, `/proc/mounts`),
  kein Mitglied unterhalb eines Symlinks; Größen: höchstens 16 MiB komprimiert, 64 MiB
  entpackt, 16 MiB je Datei, 5000 Mitglieder, Verhältnis höchstens 200:1 (ab 1 MiB entpackt),
  Namen höchstens 255 Zeichen. Es müssen `network` und `system` darin sein, sonst
  `incomplete`.
- **SSH-Host-Key-Pinning:** Jeder SSH-Zugriff des Managers (Archiv per `sysupgrade`,
  `uci show` und Paketliste) läuft über den gepinnten Weg des Cores, ebenso das Schreiben der
  ACL. Es gibt keinen ungeprüften SSH-Weg des Managers mehr.
  - **Erster Kontakt:** Der Core liest nur den Host-Key (ohne Anmeldung) und legt ihn als
    *ausstehend* ab. Der Lauf bricht mit der Fehlerklasse `denied` ab (Grund
    `ssh_pin_pending`); der Router bekommt dabei kein Passwort. Ein Admin bestätigt den Key im
    Panel unter „Zugang“ (Freigabe, dann Ausführen); erst danach liest der Manager per SSH.
  - **Abweichender Key:** wird immer abgelehnt (`denied`, Grund `ssh_mismatch`), der Core
    protokolliert das. Ein Key-Wechsel (z. B. nach einer Wiederherstellung oder einem
    Neuaufsetzen) wird nur durch ausdrückliches Zurücksetzen im Panel übernommen.
  - **Ohne Pin-Speicher des Cores** gibt es keinen SSH-Weg (`denied`, Grund
    `ssh_pin_unavailable`); dann bleibt nur der cgi-Weg.
  - **Ausgang des letzten Laufs:** Unter „Zugang“ steht bei „Archiv über SSH“ ab der nächsten Prüfung, was der
    letzte echte Versuch ergab, zum Beispiel „SSH-Port nicht erreichbar“ oder „verfügbar“. Das ist nur die
    Anzeige: Jeder Lauf fragt weiter nach dem Archiv, damit es ohne Zutun wiederkommt, sobald der Weg geht.
    Der Merker lebt im Arbeitsspeicher und beginnt nach einem Neustart neu.
  - Nach der ersten Ablehnung versucht ein Lauf keine weiteren SSH-Verbindungen. `denied`
    zählt nicht als „Weg fehlt“: der Manager weicht deshalb nicht still auf einen anderen
    SSH-Weg aus.
  - Der SSH-Fallback des Polls prüft denselben Key, sobald er bestätigt ist. Ohne bestätigten Key
    arbeitet er ohne Prüfung; bevorzugen Sie deshalb den cgi-Weg mit **HTTPS** oder bestätigen Sie den Key.
- **HTTP-Einträge holen kein Archiv über `cgi-backup`.** Archiv und Sitzungs-Token gingen
  sonst unverschlüsselt durchs Netz; der Manager weicht auf den gepinnten SSH-Weg aus und lehnt
  das Archiv-Backup ohne ihn ab (Grund `insecure_transport` in Sensor und Übersicht). Die
  UCI-Snapshots und die Paketliste laufen dagegen über denselben ubus-Kanal wie der übrige
  Poll, bei HTTP also ebenfalls unverschlüsselt. **Empfohlen ist HTTPS.**
- **Maskierung nach Feldnamen:** Geheimwerte werden an ihrem Feld- bzw. Optionsnamen
  erkannt (z. B. `key`, `password`). Wer ein Geheimnis wörtlich auch als SSID, Hostname oder
  Beschreibung verwendet, sieht es dort weiterhin im Klartext.
- **Installations-Schlüssel:** Die HMAC-Prüfwerte der Geheimwerte im Snapshot hängen am
  Schlüssel `.storage/openwrt_router.installation_key`. Geht er verloren, lassen sich Geheimwerte
  alter und neuer Versionen nicht mehr vergleichen (Reparatur-Hinweis, Neuanlage nur durch
  einen Admin mit Freigabe).

## 12. Last für Router und Home Assistant

Zahlen aus dem Code gezählt (Router-Aufrufe je Router; die Anmeldung zählt nicht mit):

| Posten | Router-Aufrufe |
|---|---|
| **Ausgeschaltet** (`config_backup_enabled` aus) | **0** |
| Takt, Fingerprint-Vergleich, Release-Vergleich | 0 |
| **Tageslauf** (Archiv + 14 UCI-Configs + Paketliste) | **etwa 16** |
| Drift-Prüfung (14 UCI-Configs) | etwa 14 |
| Drift-Version (14 UCI-Configs + Paketliste, kein Archiv) | etwa 15 |
| Release-Wechsel-Lauf | etwa 16 |
| Restore-Prüfung im Panel (14 UCI-Configs + Paketliste) | etwa 15 |
| Vergleich Version ↔ aktueller Stand, „Als neuen Stand übernehmen“ | etwa 14 und ein Backup-Lauf |
| Probe der Fähigkeiten (Einrichtung, ACL-Verteilung, Firmware-Wechsel; nie im Poll) | etwa 16 |
| **Lesende Panel-Routen** (Übersicht, Detail, Versionen, Drift-Stand, Freigaben, Prüfen, Schützen, Bestätigen) | **0** |

- Obergrenzen je Router und Tag: **höchstens 24 automatische Drift-Prüfungen** (höchstens
  eine je Stunde) und **höchstens 4 Drift-Versionen**. Damit liegt die Obergrenze bei rund
  430 Aufrufen je Router und Tag (16 + 24 × 14 + 4 × 15 + 16 für einen Release-Wechsel);
  im Alltag ein Lauf plus null bis zwei Prüfungen, also grob 16 bis 45.
- Fehlen die `uci`-Rechte im ubus, liest der Manager jede Config per SSH (ein Kanal je
  Config statt ein ubus-Aufruf).
- Läufe gehen immer einzeln; eine Operation hat höchstens 180 s Gesamtzeit (cgi 60 s,
  SSH 120 s je Archiv).
- **Eine Sperre je Router:** Jeder Router-Zugriff des Managers (Zeitplan, Release-Wechsel,
  automatische Drift-Prüfung, Dienst, Backup-Route, Drift-Prüfung, Vergleich mit dem aktuellen
  Stand und Restore-Prüfung) hält die Sperre seines Routers und danach den einen Lauf-Platz der
  ganzen Flotte (Parallelität 1). Ist der Router oder der Platz belegt, antworten die Routen
  sofort mit **409** `operation_in_progress` (`details.reason` = `router_busy`) und
  `Retry-After: 30`; Dienst und Zeitplan warten bzw. nehmen den nächsten Takt.
- **Mindestabstand 60 s je Router:** zwischen zwei manuellen Backups (Route und Dienst) und
  zwischen zwei manuellen Live-Prüfungen (Drift-Prüfung, Vergleich mit dem aktuellen Stand,
  Restore-Prüfung; sie teilen sich einen Abstand). Früher gibt es **429** `rate_limited` mit
  `details.reason` = `min_gap_backup` bzw. `min_gap_live_check` und `Retry-After` = restliche
  Sekunden; der Dienst meldet den Router als fehlgeschlagen (`error_class` `rate_limited`).
  Abgelehnte Aufrufe zählen nicht für den Abstand.
- **Home Assistant:** Ein Archiv (höchstens 16 MiB) und seine Prüfung liegen kurz im
  Arbeitsspeicher; die Prüfung läuft im Executor, nicht im Event-Loop. Auf der Platte
  braucht jeder Router bis zu 50 MiB (insgesamt 250 MiB).

**Nicht gemessen:** Laufzeit und Größe eines echten `sysupgrade -b` wurden **nicht an
Geräten gemessen**; ebenso nicht die Belastung eines Routers während des Archivs. Die Zeit-
und Größenangaben oben sind Grenzwerte aus dem Code, keine Messwerte.

## 13. Bekannte Einschränkungen

**Nicht unterstützt in Phase 1:**

- **Keine automatische Wiederherstellung**, weder des Archivs noch auf UCI-Ebene. Kein
  Rollback. (Geplant als spätere Phase, siehe `docs/IDEEN.md`.)
- **Restore nur auf den Router, von dem die Version stammt.** Das Panel prüft immer gegen
  den eigenen Router; ein Restore auf ein anderes Modell oder eine andere Hardware ist
  nicht vorgesehen. Die Prüfung **blockiert** bei anderem Board, anderem Switch-Modell
  (swconfig/DSA), ungültigem Archiv und falscher Prüfsumme; sie **warnt** bei unbekanntem Board
  oder Release, Downgrade, Wechsel der Hauptversion, fw3 → fw4, anderem Paketmanager, fehlenden
  Paketen, unbekannter Paketliste, unvollständigem Inventar und Aussperr-Risiko.
  Ist der alte Router kaputt, überträgt [Router ersetzen](replace-router.md) seine Aufgaben auf einen neuen, ohne das
  Archiv zurückzuspielen.
- **Kein Archiv ohne LuCI (`cgi-io`) und ohne root-SSH**; dann nur der UCI-Snapshot.
- **Der Vergleich zweier Router nimmt nur gespeicherte Versionen**, im Panel immer die neuesten. Er
  liest keinen Router und gleicht nichts an ([Abschnitt 17](#17-zwei-router-vergleichen)).
- **Zu große Configs:** Ein UCI-Text über 1 MiB (`uci show` oder `etc/config/<name>` im
  Archiv) wird nicht ausgewertet und als zu groß gemeldet. Mehrzeilige Werte werden
  unterstützt, solange die Grenze hält.
- **Freigaben gehen bei einem HA-Neustart verloren;** das Panel beginnt dann neu.
- **Management-Interface per DHCP oder Hostname** wird streng bewertet: Jede Adressänderung
  an einem Nicht-Uplink-Interface gilt als kritisch (kann zu vielen kritischen Meldungen führen).
- **Freier Platz auf dem Router:** Die Restore-Prüfung nimmt den Wert der letzten Abfrage. Kennt die
  Integration ihn nicht, erscheint keine Warnung.
- **SSH des Managers nur mit bestätigtem Host-Key:** Bis ein Admin den Key bestätigt hat,
  gibt es kein Archiv und keine UCI-Daten per SSH
  ([Abschnitt 11](#11-sicherheitshinweise-und-schutzgrenzen)).
- **Geheimnis als SSID oder Hostname** bleibt sichtbar (Maskierung nach Feldnamen,
  [Abschnitt 11](#11-sicherheitshinweise-und-schutzgrenzen)).
- **Automatische Drift-Prüfung** nur bei Änderungen, die der Fingerprint zeigt
  ([Abschnitt 5](#5-drift-erkennung)).
- **Dedup braucht byte-gleiche Dateien** ([Abschnitt 4](#4-versionen-dedup-und-aufbewahrung)).
- **Nicht an echten Routern gemessen** (nur Tests und ein Test-Home-Assistant
  mit simulierten Routern): Laufzeit und Größe von `sysupgrade -b`, Verhalten
  auf realer Hardware.

## 14. Fehlerklassen

Das Panel und der Sensor `config_backup_status` nennen die Klasse als `error_class`.

| Klasse | Bedeutung | Was tun |
|---|---|---|
| `unreachable` | Router nicht erreichbar | Netz, Strom und `uhttpd`/`rpcd` prüfen; ein Nachversuch kommt nach 15 Minuten von allein. |
| `timeout` | Zeitüberschreitung beim Router | Router auslasten lassen und später erneut versuchen; bei großem Archiv `sysupgrade` auf dem Router prüfen. |
| `auth` | Anmeldung am Router fehlgeschlagen | Benutzer und Passwort der Integration prüfen (Neu-Anmeldung der Integration). |
| `permission` | Recht fehlt (rpcd-ACL oder SSH-Benutzer nicht root) | Angebot `config_backup_read` im Panel („Zugang“) freigeben oder root-SSH einrichten ([Abschnitt 9](#9-berechtigungen-auf-dem-router)). |
| `not_available` | Weg oder Funktion nicht vorhanden (zum Beispiel kein `cgi-io`) | `cgi-io` und LuCI installieren, sonst reicht der UCI-Snapshot. |
| `too_large` | Archiv über 16 MiB oder UCI-Text über 1 MiB | Unnötige Dateien aus der Sicherung nehmen (`/etc/sysupgrade.conf`) oder Konfiguration verkleinern. |
| `incomplete` | Antwort unvollständig oder Archiv ohne Pflicht-Configs | Erneut versuchen; tritt es wieder auf, Router-Speicher und `sysupgrade -b` von Hand prüfen. |
| `invalid` | Archiv oder Dokument ungültig (Pfade, Symlinks, Größen) | Version nicht verwenden; Router und Archiv prüfen, neue Version anlegen. |
| `checksum_mismatch` | Gespeicherte Datei stimmt nicht mehr mit ihrer Prüfsumme überein | Version nicht verwenden, Datenträger prüfen, neue Version anlegen. |
| `storage_full` | Speicherlimit für Versionen erreicht | Nicht mehr benötigte Schutz-Markierungen aufheben, Aufbewahrung abwarten oder Limit beim Core beachten. |
| `storage_error` | Speichern auf der Platte scheiterte | Platz und Rechte des Konfigurationsordners prüfen. |
| `busy` | Es läuft schon ein Lauf (Panel: 409, Wiederholung nach 30 s) | Warten; der Takt versucht es neu. |
| `denied` | Der Core hat die Aktion abgelehnt (kein Admin) | Mit einem Admin-Benutzer wiederholen. |
| `approval` | Freigabe fehlt, abgelaufen oder schon eingelöst | Neu beantragen. |
| `incompatible` | Version passt nicht zum Router (Restore-Prüfung blockiert) | Nicht wiederherstellen; Befunde ansehen. |

Weitere Klassen (`not_found`, `conflict`, `unsupported_version`, `internal`) stammen vom Core
und stehen in `docs/dev/configuration-api-v1.md`.

## 15. Archive verschlüsseln

Die Verschlüsselung ist **freiwillig und ab Werk aus**. Sie gilt für alle Router gemeinsam und nur für
das Artefakt `archive`. Der UCI-Snapshot und das Inventar bleiben lesbar: Dort stehen Geheimwerte nur
als Prüfwerte, und Drift-Prüfung und Vergleiche laufen deshalb ohne Passphrase weiter.

**Einrichten** (Administrator, „Experte“ oder „Einfach“):

1. Passphrase wählen: mindestens 12 Zeichen, davon mindestens 5 verschiedene.
2. Den **Notfall-Code** aufschreiben. Er wird nur einmal angezeigt.
3. Beides noch einmal eingeben. Erst wenn beides stimmt, ist die Verschlüsselung an. Ein Abbruch
   vorher ändert nichts.

> **Sind Passphrase und Notfall-Code beide verloren, kann niemand die verschlüsselten Archive
> öffnen.** Es gibt keine Hintertür. Den Code getrennt von Home Assistant aufbewahren.

**Was danach passiert.**

- Neue Archive werden verschlüsselt gespeichert. Dafür braucht es keine Eingabe: Home Assistant kennt
  nur den öffentlichen Schlüssel und kann ohne Passphrase nichts öffnen.
- **Vorhandene Archive bleiben, wie sie sind**, bis Sie „Ältere Archive verschlüsseln“ drücken. Jedes
  Archiv wird neu geschrieben, zurückgelesen, geöffnet und verglichen. Erst danach wird die alte Datei
  entfernt. Schlägt etwas fehl, bleibt das alte Archiv.
- **Prüfen, Export und Restore-Prüfung** eines verschlüsselten Archivs brauchen die Passphrase oder den
  Notfall-Code. Das Panel fragt genau dort danach. Entsperren gilt für alle Archive und endet nach
  15 Minuten ohne Nutzung, mit „Jetzt sperren“ oder beim Neustart. Nach fünf falschen Eingaben muss man
  warten.
- Der **Export liefert das Archiv im Klartext**, weil LuCI und `sysupgrade` es so brauchen.

**Passphrase vergessen:** Der Notfall-Code öffnet die Archive genauso.

**Passphrase ändern:** „Passphrase ändern“ drücken und, falls gesperrt, mit der bisherigen Passphrase
oder dem Notfall-Code entsperren. Danach geht es wie beim Einrichten: neue Passphrase, neuer
Notfall-Code, beides wiederholen. Bis zum letzten Schritt gelten die alten weiter, und zu keinem
Zeitpunkt entsteht ein Archiv im Klartext. Die älteren Archive stellt das Panel danach von selbst um.
Bleibt dabei eines übrig, öffnet es weiter mit der alten Passphrase; „Ältere Archive verschlüsseln“
holt es nach. Schon kopierte Dateien, zum Beispiel in Home-Assistant-Backups, und Archive entfernter
Router, die schon verschlüsselt waren, öffnen weiter mit der alten Passphrase.

**Entfernte Router:** Archive im Klartext in `removed/` (entfernte Router) und `orphaned/` (Dateien
ohne Eintrag) werden bei „Ältere Archive verschlüsseln“ mit verschlüsselt, nach derselben Prüfung. Sie
erscheinen in keiner Liste und öffnen mit dem Programm unten. Beim Ausschalten bleiben sie
verschlüsselt.

**Ausschalten:** Neue Archive liegen wieder im Klartext; verschlüsselte bleiben es, bis
Sie sie entsperren und „Ältere Archive entschlüsseln“ drücken.

**Ohne Home Assistant öffnen.** Jede verschlüsselte Datei enthält alles, was zum Öffnen nötig ist,
außer dem Geheimnis. Mit Python und dem Paket `cryptography`:

```bash
python3 custom_components/openwrt_router/config_crypto.py DATEI -o sicherung.tar.gz
```

Das Programm fragt nach Passphrase oder Notfall-Code und überschreibt keine vorhandene Datei.

**Grenzen.**

- Die Verschlüsselung schützt die Dateien auf der Platte und in Home-Assistant-Backups. Sie schützt
  nicht vor jemandem, der Home Assistant selbst verändern kann: Er könnte die Passphrase beim nächsten
  Eintippen mitlesen.
- Ohne HTTPS geht die Passphrase lesbar durch das Netzwerk. Das Panel weist darauf hin.
- **Frühere Kopien bleiben im Klartext:** ältere Home-Assistant-Backups und schon heruntergeladene
  Archive. An diese Kopien kommt die Integration nicht heran. Gelöschte Dateien überschreibt die Integration nicht.
- Eine Integrationsversion ohne diese Funktion kann verschlüsselte Archive nicht lesen. Vor einem
  Rückschritt entschlüsseln oder das Programm oben nutzen.
- Sind die gespeicherten Schlüsseldaten beschädigt oder gelöscht, stellt die Integration sie aus den
  verschlüsselten Dateien wieder her. Geht das nicht, speichert sie **keine** neuen Archive statt still
  im Klartext zu sichern.

Technik: X25519 mit HKDF-SHA-256 und AES-256-GCM je Datei; der private Schlüssel ist zweimal
verpackt, mit scrypt aus der Passphrase und mit dem Notfall-Code.

## 16. Versionen beschreiben und löschen

**Beschreiben** ändert den Text einer gespeicherten Version nachträglich, höchstens 200 Zeichen; leer
entfernt ihn. Keine Passwörter eintragen, der Text wird offen gespeichert.

**Löschen** fragt immer nach. Der Dialog nennt die Folgen: die letzte brauchbare Sicherung des Routers,
die letzte mit Archiv, die Vergleichsbasis der Drift-Prüfung. „Endgültig löschen“ geht erst nach dem
Haken. Gelöscht wird nur in Home Assistant, am Router ändert sich nichts. Zurückholen lässt sich eine
Version nicht. **Geschützte Versionen** lassen sich erst nach „Schutz aufheben“ löschen. Beides steht im
Audit-Log.

## 17. Zwei Router vergleichen

Verglichen wird die jeweils neueste brauchbare Version zweier Router, nur aus dem Speicher, ohne
Router-Aufruf. Beide brauchen eingeschaltetes Backup und mindestens eine Version.

- **Auffällige Unterschiede** stehen oben, nach Bereich gruppiert, mit dem Wert beider Router.
- **Übliche Unterschiede** sind eingeklappt: Name, Adresse, Funkkanal, Anschlüsse und Hardware sind bei
  jedem Router anders. Das ist nur eine Sortierung und keine Aussage, dass ein Wert richtig ist.
- Geheimnisse erscheinen nur als „geheim, aber anders“.

Der Vergleich gleicht nichts an und schreibt auf keinen Router.
