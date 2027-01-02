# Plan: Router und WLAN einrichten, Geräte fest zuordnen

**Stand:** 2027-01-02 · **Phase:** Plan, nichts davon ist gebaut, kein Router wurde verändert.
Grundlage: Code von Version 1.87.1. Der Nutzer hat am 2027-01-02 gewählt, mit der Bindung (Stufen 0 und 1) anzufangen, sobald 1.87.2
veröffentlicht ist. Die weiteren Stufen und jeder Schritt an echten Routern brauchen ein eigenes Ja.

## Kurz gesagt

Drei neue Funktionen, in dieser Reihenfolge:

1. **Gerät an einen Router binden.** Am kleinsten, und es ändert keine Einstellung auf den Routern.
2. **WLANs einrichten,** für einen, mehrere oder alle Router. Erst als Übersicht, dann zum Ändern.
3. **Neuen Router einrichten.** Baut auf 2 auf und nutzt viel aus „Router ersetzen“.

Davor kommt eine kleine Vorarbeit: eine gemeinsame Sperre, damit nie zwei Abläufe zugleich Router verändern.

Zehn weitere Funktionen (Stufen 8 bis 17) und die Reihenfolge über alle Stufen stehen im [Gesamtplan](2027-01-02-gesamtplan-verwalten.md).

## Was es schon gibt und was fehlt

| Wunsch | Schon da | Fehlt |
|---|---|---|
| Neuen Router einrichten | Gefunden werden, Passwort, Rechte, Einstellungen der Integration übernehmen ([Startassistent](../setup-guide.md)) | Dem Router seine Aufgabe geben: Netze, WLANs, Roaming, Kanal |
| | Aufgaben eines kaputten Routers übertragen ([Router ersetzen](../replace-router.md), gesperrt) | Dasselbe mit einem laufenden Router als Vorbild |
| WLAN einrichten | Ein- und ausschalten, Passwort auf allen Routern, Gäste-QR-Code, Nachtruhe, Kanalwahl | Anlegen, auf weitere Router bringen, Namen und Sicherheit ändern, entfernen |
| Gerät zuordnen | Anzeigen, wer am falschen Router hängt ([Geräte am besten Router](../router-choice.md)) | Das Gerät dort auch festhalten |

## 1. Gerät an einen Router binden

**So sieht es aus:** Beim Gerät steht „Bleibt an diesem Router“ mit einer Auswahl der Router. Dazu eine Liste aller
gebundenen Geräte mit Stand: „hängt dort“, „wird umgezogen“ oder „vorübergehend frei, Router nicht erreichbar“.

**So geht es:** Die Router bestimmen nicht, wohin ein Gerät geht. Sie können es nur abweisen. Alle anderen Router mit
demselben WLAN weisen das Gerät deshalb ab, und es landet beim gewünschten. OpenWrt kann das auf zwei Wegen:

| | Abweisen auf Zeit (`del_client` mit `ban_time`) | MAC-Filter (`macfilter`, `maclist`) |
|---|---|---|
| Wo es steht | nur im Arbeitsspeicher des Routers | fest in den Einstellungen |
| WLAN neu laden nötig | nein, andere Geräte merken nichts | ja |
| Gewünschter Router fällt aus | Home Assistant gibt das Gerät frei, sobald es den Ausfall merkt (meist ein bis zwei Minuten) | Gerät bleibt draußen, bis jemand es ändert |
| Home Assistant fällt aus | Sperre läuft nach höchstens zehn Minuten ab | Sperre bleibt |

**Empfehlung: Abweisen auf Zeit.** Es löst sich in jedem Störfall von selbst. Preis dafür: Solange Home Assistant aus
ist, darf das Gerät wieder wandern. Den MAC-Filter bauen wir nicht.

**Ablauf**

1. Vorschau: Sendet der gewünschte Router dieses WLAN? Wie stark hört er das Gerät? Schlechter als −75 dBm: deutliche Warnung.
   Kein Messwert: Das steht so da.
2. Die anderen Router sperren das Gerät für zehn Minuten, der jetzige zuletzt. Dabei bricht die Verbindung einmal kurz ab.
3. Home Assistant sieht nach. Hängt das Gerät nach drei Minuten nicht am gewünschten Router, geben alle es wieder frei, und die
   Karte sagt es. Nach drei vergeblichen Versuchen ist Schluss.
4. Steht die Bindung, wird sie alle fünf Minuten erneuert.

**Freigegeben wird von selbst,** wenn der gewünschte Router nicht antwortet, sein WLAN aus ist (auch durch Nachtruhe oder
Urlaubsmodus), er ein Update bekommt oder ersetzt wird.

**Regeln**

- Nie für Router, die selbst per Funk am Netz hängen (Mesh, WLAN-Uplink).
- Eine private, wechselnde MAC ist ein Hinweis: Wechselt sie, wirkt die Bindung nicht mehr. Handys und Tablets
  brauchen meist keine Bindung, sie sollen ja wandern. Gedacht ist es für Geräte mit festem Platz.
- „Geräte am besten Router“ meldet gebundene Geräte nicht mehr als falsch verbunden.
- Nur Administratoren. Ab Werk aus, am Anfang höchstens 20 Geräte.

**Im Quelltext von OpenWrt geprüft** (hostapd in 24.10 und 25.12):

- Die Sperre gilt auch für Geräte, die gerade nicht verbunden sind, und je WLAN-Schnittstelle. Sie muss also für jedes Band gesetzt werden.
- Die Zeit wird intern mit 1000 malgenommen. Ab etwa 35 Minuten läuft die Zahl über, darum zehn Minuten.
- `reason` muss immer mitgeschickt werden, sonst steht dort ein zufälliger Wert.
- Ein gesperrtes Gerät sieht auch `usteer` auf diesem Router nicht mehr. Für gebundene Geräte fehlt dann der Vergleich,
  welcher Router besser wäre. Die Karte bietet deshalb „Neu messen“ an: kurz freigeben und vergleichen.
- Die Rechte-Datei der Integration erlaubt `del_client` heute nicht. Vorschlag: per SSH, ein Aufruf je Router für alle
  gebundenen Geräte zusammen. So bekommt die Anmeldung über die Weboberfläche kein neues Recht.

**Noch offen, klärt die virtuelle Maschine:** Schiebt `usteer` das Gerät vom gewünschten Router wieder weg? Falls ja, kann man es
dort für dieses Gerät ausnehmen (`aggressiveness_mac_list`), sofern die installierte Version das kennt.

**Zum Vergleich:** TP-Link Omada hat dieselbe Funktion. Auch dort wird freigegeben, wenn der gewählte Access Point ausfällt
([Anleitung](https://support.omadanetworks.com/au/document/13200/)).

## 2. WLANs einrichten

### Übersicht „WLAN-Plan“ (nur lesen)

Eine Tabelle: links die WLANs, oben die Router, in jedem Feld die Bänder. Man sieht auf einen Blick, wo ein WLAN fehlt oder
anders eingestellt ist als auf den übrigen Routern. Die Daten kommen aus der normalen Abfrage. Am Handy wird daraus eine Liste je WLAN.

### Ändern

| Aktion | Was passiert |
|---|---|
| **Neues WLAN** | Zweck wählen, Name und Passwort eingeben, Router wählen („alle“, mehrere oder einen) |
| **Auf weitere Router bringen** | Ein vorhandenes WLAN mit allen Einstellungen kopieren. Das Passwort liest Home Assistant vom Vorbild, niemand tippt es ab |
| **Angleichen** | Abweichungen zwischen den Routern beheben, zum Beispiel beim Roaming |
| **Namen, Sicherheit, Sichtbarkeit ändern** | Auf allen Routern zugleich |
| **Entfernen** | Erst ausschalten, nach sieben Tagen Löschen anbieten. So lange gibt es „Rückgängig“ |

**Der Zweck stellt das meiste ein,** in „Experte“ ist alles änderbar:

| Zweck | Band | Sicherheit | Roaming (802.11r/k/v) |
|---|---|---|---|
| Zuhause | 2,4 und 5 GHz | WPA2 und WPA3 gemischt, wenn der Router es kann | an, auf allen Routern gleich |
| Smart-Home-Geräte | nur 2,4 GHz | WPA2 | aus |
| Gäste | 2,4 und 5 GHz | WPA2 und WPA3 gemischt, Geräte sehen einander nicht | aus |

**Sicher wie beim WLAN-Passwort:** erst alle Router prüfen, dann umstellen ohne zu speichern, nachsehen, ob alle senden, erst
dann speichern. Ohne Bestätigung geht jeder Router nach vier Minuten selbst zurück. Passwörter laufen nur über die
SSH-Standardeingabe und stehen in keinem Log. Ein WLAN, über das ein Router am Netz hängt, lässt sich nicht ändern.

**Grenze, die man kennen muss:** Ein WLAN kann nur in ein Netz führen, das es auf dem Router schon gibt. Ein Gäste-WLAN auf
einem Access Point braucht dort das Gästenetz, also ein VLAN durch alle Kabel und Switches dazwischen. Fehlt es, sagt
die Vorschau das und legt nichts an. Sonst stünden Gäste im Heimnetz. Netze durchzureichen ist Stufe 6, und den Managed Switch kann
Home Assistant nur lesen: Dort bleibt es Handarbeit mit Anleitung.

**Außerdem prüft die Vorschau:** Name höchstens 32 Byte, Zahl der WLANs, die das Funkmodul schafft, mehr als vier WLANs auf
einem Funkmodul (Hinweis: Jedes kostet Sendezeit), gleicher Name mit anderem Passwort, nicht gespeicherte Änderungen.

## 3. Neuen Router einrichten

Ziel: auspacken, anschließen, Vorbild wählen, fertig. Zuerst nur für **Access Points am Kabel**, das ist der häufigste Fall.

1. **Anschließen ohne Ärger.** Ein frisches OpenWrt verteilt selbst Adressen und heißt `192.168.1.1`. Steckt man es einfach ins
   Heimnetz, stört es alle. Darum gibt es zuerst die kleine Startdatei aus „Router ersetzen“: freie Adresse, Hauptrouter
   eingetragen, eigene Adressvergabe aus.
2. **Finden und anmelden.** Das macht der Startassistent von heute: Passwort vergeben, Rechte einrichten.
3. **Aufgabe wählen.** „WLAN verstärken, angeschlossen per Kabel“ oder „nur überwachen“. Hauptrouter tauschen bleibt bei „Router ersetzen“.
4. **Vorbild wählen,** zum Beispiel „wie ap3“. Home Assistant liest das Vorbild frisch.
5. **Vorschau** und „Jetzt einrichten“. Bestätigt Home Assistant nicht, geht der Router nach sieben Minuten von selbst zurück.
6. **Nacharbeit als Liste zum Abhaken:** neueste OpenWrt-Version, erste Sicherung, SSH-Schlüssel bestätigen, Raum und Name,
   Nachtruhe und Urlaubsmodus, Rundgang mit dem Handy ([Hilfe beim Aufstellen](../router-placement.md)).

| Vom Vorbild übernommen | Nie übernommen |
|---|---|
| Zeitzone und Funkland | Eigene Adresse, Anmeldung, SSH-Schlüssel |
| WLANs mit Passwörtern und Roaming-Werten, nach Band zugeordnet | Internet-Zugang, VPN, DynDNS, Portfreigaben |
| Gäste- und Smart-Home-Netz samt VLAN, wenn die Buchse es zulässt | Adressvergabe (DHCP) |
| `usteer`, wenn es installiert ist (sonst mit Installationsbefehl) | Kanal: Der kommt passend aus dem [Kanalplan](../wifi-tuning.md) |

**Später, nicht im ersten Schritt:** Access Point nur per Funk (Mesh oder WLAN-Uplink). Geht dort etwas schief, gibt es keinen
zweiten Weg zum Router.

**Hängt zusammen mit „Router ersetzen“:** Startdatei, Umstellen und Rückweg sind derselbe Code, und der lief noch nie auf einem echten
Gerät. Ein erster Lauf mit einem Test-Router prüft also beides.

## Vorgemerkt: WireGuard einrichten

Wunsch des Nutzers vom 2027-01-02, kommt nach den anderen Stufen und bekommt einen eigenen Plan.

- **Schon da:** [Status](../vpn-status.md), [Ein- und Ausschalten](../remote-access.md), [neue Geräte per QR-Code](../vpn-devices.md).
  All das setzt ein VPN voraus, das auf dem Router schon läuft.
- **Fehlt:** der Anfang. Pakete prüfen, Schlüssel auf dem Router erzeugen, Tunnel mit freiem Netz anlegen, Firewall und Port öffnen, danach
  gleich das erste Gerät per QR-Code.
- **Vorher zu klären:** Hat der Anschluss eine von außen erreichbare Adresse (nicht bei DS-Lite oder CGNAT)? Steht ein Router davor, der den Port
  weiterleiten muss? Gibt es einen DynDNS-Namen? Später vielleicht: zwei Standorte verbinden.

## Eigene Ideen

| Idee | Nutzen | Vorschlag |
|---|---|---|
| **Gemeinsame Sperre für alle Abläufe** | Heute fragt jeder Ablauf eine eigene, unvollständige Liste der anderen ab. DHCP achtet zum Beispiel nur auf Router-Updates, nicht auf WLAN-Passwort oder „Router ersetzen“ | Stufe 0, auch ohne die neuen Funktionen sinnvoll |
| **„Hier festhalten“ direkt am Befund** | Springt ein Gerät ständig, steht der Knopf gleich bei „Geräte am besten Router“ und „Sorgenkinder“ | mit Stufe 1 |
| **Hinweis auf die bessere Lösung am Gerät** | ESPHome kann den Access Point selbst festlegen ([`bssid`](https://esphome.io/components/wifi/)). Das hält auch ohne Home Assistant | mit Stufe 1, als Text |
| **Umzug ohne Hektik** | Statt ein WLAN umzubenennen: neues daneben anlegen, sehen, welche Geräte noch im alten sind, das alte erst dann ausschalten | mit Stufe 4 |
| **Neues WLAN gleich als QR-Code** | Handys anmelden, ohne zu tippen | mit Stufe 3 |
| **Bindung als Auswahl in Home Assistant** | Automationen könnten ein Gerät umbinden | später, wenn es jemand braucht |
| **Fertiges OpenWrt-Image mit Startdatei** | Der Schritt „Startdatei hochladen“ entfällt | später; die Daten gingen an einen fremden Dienst, nur ohne Geheimnisse denkbar |

## Stufen

Jede Stufe ist ein eigener Pull-Request mit Tests, Beschreibung und einem Riegel, der ab Werk zu ist.

| Stufe | Inhalt | Fertig, wenn |
|---|---|---|
| 0 | Gemeinsame Sperre | Jeder Ablauf, der Router verändert, sie nutzt und ein Test jede Paarung prüft |
| 1 | Gerät binden | In der VM belegt: umziehen, Router fällt aus, Home Assistant fällt aus, Router startet neu. Danach ein unwichtiges Gerät an der echten Anlage, eine Woche |
| 2 | WLAN-Plan, nur Anzeige | Die Tabelle an der echten Anlage zu LuCI passt |
| 3 | WLAN anlegen, auf weitere Router bringen, angleichen | In der VM auch mit Mesh auf demselben Funkmodul und mit Ausfall in jedem Schritt belegt. Danach ein Test-WLAN auf einem Router, dann auf zweien |
| 4 | WLAN ändern, umziehen, entfernen | wie Stufe 3, dazu „Rückgängig“ geprüft |
| 5 | Neuen Router einrichten (Kabel) | In der VM der ganze Weg vom frischen OpenWrt an, mit vertauschten Funkmodulen. Danach ein echter Test-Router |
| 6 | Netze (VLAN) bis zum Access Point, Access Point per Funk | eigener Plan, wenn 5 läuft |
| 7 | WireGuard auf einem Router neu einrichten (vorgemerkt) | eigener Plan |

Stufe 2 schreibt nichts und kann jederzeit vorgezogen werden.

## Wo es im Code liegt

| Baustein | Neu | Nutzt |
|---|---|---|
| Sperre | `change_lock.py` | ersetzt `_others_at_work` in `fw_`, `dhcp_`, `replace_`, `wifi_pass_engine` und die Abfragen in `firmware_`, `wifi_tune_`, `night_engine` |
| Bindung | `pin_model`, `pin_shell`, `pin_engine`, `pin_views` | `router_choice`, `device_records`, `change_log` |
| WLANs | `wifi_setup_model`, `_shell`, `_engine`, `_views` | Muster und Wächter aus `wifi_pass_shell`, Regeln aus `roaming_check`, Rückweg über `change_log` |
| Neuer Router | `setup_role_model`, `_engine`, `_views` | Übertragung aus `replace_model`, Ablauf aus `replace_shell`, `channel_suggest` |
| Panel | `frontend/…/pin`, `wifisetup`, `newrouter` | gemeinsame Knöpfe und Fehlertexte aus `brand/`, eine Zeile je Thema in „Einfach“ |

Router-Aufrufe stehen wie immer nur in `api.py`. Je Funktion kommt ein VM-Skript nach dem Muster von `scripts/openwrt_vm_*_test.py` dazu.

## Risiken

| Risiko | Was dagegen hilft |
|---|---|
| Ein gebundenes Gerät findet gar kein WLAN mehr | Freigabe nach drei Minuten, Sperre läuft nach zehn Minuten ab |
| Manche Geräte versuchen es stur beim abweisenden Router weiter | Freigabe wie oben, die Karte sagt „geht mit diesem Gerät nicht“ |
| Nach dem Anlegen bleibt ein WLAN neben einem Mesh stumm (bekannter Fehler in OpenWrt 25.12.7) | Prüfung und Abhilfe aus dem WLAN-Passwort übernehmen |
| Gäste landen im Heimnetz | Zweck „Gäste“ nur, wenn das Netz getrennt ist; geprüft wie bei der [Gäste-Freigabe](../guest-wifi.md) |
| Neuer Router stört das Heimnetz beim Anstecken | Startdatei zuerst, Warnung im ersten Schritt |
| Zu viele neue Karten in „Einfach“ | Dort nur „Bleibt an diesem Router“ beim Gerät und je eine Zeile; der Rest in „Experte“ |

## Was der Nutzer entscheidet

1. **Reihenfolge.** Entschieden: Bindung zuerst. Danach Vorschlag: WLANs, neuer Router. Kommt bald ein neuer Router ins Haus, ziehen wir Stufe 5 vor;
   sie braucht dann nur das Kopieren von WLANs aus Stufe 3.
2. **Test-Router.** Für Stufe 5 braucht es ein Gerät, dessen Einstellungen verloren gehen dürfen. ap8 würde passen, sein WLAN ist
   aber mit Absicht aus. Gefragt wird erst vor diesem Schritt.
