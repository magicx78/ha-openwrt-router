# Fernzugriff: WireGuard, DuckDNS und Portfreigaben schalten

Home Assistant zeigt, ob dein VPN (WireGuard), dein Internet-Name (DuckDNS oder ein anderer DynDNS-Dienst) und deine
Portfreigaben funktionieren, und schaltet sie ein und aus: im Panel, auf Dashboards und in Automationen. Geschaltet
wird, was auf dem Router schon eingerichtet ist. Neues entsteht nur auf deinen Knopfdruck: [ein Gerät im VPN](vpn-devices.md)
oder [ein Zugang aus dem Internet](port-openings.md), im Panel und nur für Administratoren.

## Was du bekommst

| Dienst | Sensor „… Status“ | Schalter | Wann |
|---|---|---|---|
| WireGuard, ganzer Tunnel | läuft, Problem, aus | „WireGuard wg0“ | von selbst, sobald der Router einen Tunnel hat |
| WireGuard, ein Zugang | – | „VPN-Zugang: Name“, je Gerät oder Standort | von selbst, wenn Home Assistant per SSH auf den Router kommt |
| DuckDNS / DynDNS, alle | läuft, Problem, aus | „DuckDNS“ (alle Einträge zusammen) | von selbst, sobald ein Eintrag eingerichtet ist |
| DuckDNS / DynDNS, einer | Attribut `entries` am Sensor | „DuckDNS-Eintrag: Name“, je Eintrag | von selbst, wie oben |
| Portfreigaben | alle zusammen: läuft, Problem, aus | „Portfreigabe: Name“, je Freigabe | mit der Option „Portfreigaben schalten, anlegen und löschen“ (`port_switches`, ab Werk aus) |

Im Panel stehen die Knöpfe in „Einfach“ auf den Karten „VPN“, „DynDNS“ und „Aus dem Internet erreichbar“, in
„Experte“ unter „Enterprise“ → „VPN & DynDNS“ und „Portfreigaben“. Vor jedem Schalten fragt das Panel nach. In „Einfach“
sind das die Zeilen „VPN“, „DynDNS“ und „Aus dem Internet erreichbar“: antippen, dann stehen oben der Knopf für alles
und darunter die einzelnen.

DuckDNS wird erkannt, wenn es **auf dem Router** läuft (Paket `ddns-scripts`). Das Home-Assistant-Add-on „Duck DNS“
gehört nicht dazu.

## Wie lange „aus“ gilt

| Dienst | „Aus“ gilt bis | Warum |
|---|---|---|
| WireGuard, ganzer Tunnel | zum Neustart des Routers | Rückweg, falls du dich aussperrst: Strom aus und an |
| DuckDNS / DynDNS, alle | zum Neustart, oder bis der Router sich neu mit dem Internet verbindet | dasselbe |
| Ein VPN-Zugang oder ein DuckDNS-Eintrag | du ihn wieder einschaltest | gezielt gesperrt soll gesperrt bleiben, zum Beispiel ein verlorenes Handy |
| Portfreigabe | du sie wieder einschaltest | sie steht in den Einstellungen des Routers; was zu ist, soll zu bleiben |

Eine Verbindung, die beim Ausschalten einer Portfreigabe schon besteht, läuft weiter, bis eine Seite sie beendet.
Neue kommen nicht mehr hinein.

## Einzeln schalten

In „Experte“ steht der Knopf vorn in der Zeile des Eintrags, die Rückfrage öffnet sich direkt darunter. Ausgeschaltete
Einträge bleiben als Zeile stehen. In „Einfach“ steht er bei der Portfreigabe, beim VPN und bei DynDNS unter dem großen Knopf.

- **Ein DuckDNS-Eintrag:** Nur sein Programm auf dem Router hält an, die anderen laufen weiter. Sind alle Einträge einzeln
  aus, hat der Schalter für alle nichts zu starten und sagt das. Schaltest du alle zusammen aus und dann einen ein,
  läuft nur dieser eine.
- **Ein VPN-Zugang:** Er wird sofort gesperrt oder zugelassen, ohne dass der Tunnel neu startet. Führt er zu einem
  anderen Standort, ist der **ganze Standort** getrennt. Ein Zugang lässt sich auch einschalten, solange das ganze VPN aus
  ist; er gilt dann ab dessen Start.
- Hat ein Zugang auf dem Router keinen Namen, heißt der Schalter nach dem Tunnel und dem Anfang des öffentlichen
  Schlüssels. Einen Namen vergibst du in LuCI beim Tunnel unter „Peers“ → „Beschreibung“.
- Haben zwei Zugänge **dieselbe Adresse**, kann im VPN nur einer von beiden arbeiten. Das Panel sagt das beim Zugang. Home
  Assistant schaltet einen Zugang nicht ein, wenn er einem gerade zugelassenen die Adresse wegnehmen würde.
- Nicht dabei sind Zugänge, über die der ganze Verkehr des Routers läuft (VPN-Anbieter), denn deren Rückweg braucht einen
  Neustart des Tunnels. Schalte dort den ganzen Tunnel.
- Verschwindet ein Zugang vom Router, verschwindet auch sein Schalter. Die unveränderten Beispiel-Einträge von
  `ddns-scripts` erscheinen nicht.

## Schutz vor dem Aussperren

- Schalten dürfen **nur Administratoren und Automationen**.
- Ist beim Ausschalten **gerade jemand über das VPN verbunden** (letzter Handshake vor höchstens 3 Minuten), lehnt Home
  Assistant den ersten Druck ab. Ein zweiter innerhalb einer Minute gilt. Eine Automation trennt niemanden, sie bekommt
  immer die Ablehnung. Bei einem einzelnen Zugang zählt nur, ob **dieser** verbunden ist.
- Ein einzeln gesperrter Zugang bleibt auch nach einem Neustart des Routers gesperrt. Sperre nicht den, über den du gerade
  selbst kommst.
- Kann der Router gar nicht sagen, wer verbunden ist (Paket `luci-proto-wireguard` oder das Recht dafür fehlt), wird ohne
  diese Prüfung geschaltet. Antwortet er nur gerade nicht, bleibt der Tunnel an.
- Die Schalter sind als „Konfiguration“ eingeordnet. „Alles im Raum ausschalten“ trifft sie nicht.
- Kommst du nur über dieses VPN oder diese Portfreigabe zu Home Assistant, schalte sie nicht von unterwegs aus.

## Was als Problem gilt

Absichtlich ausgeschaltet ist **kein** Problem. Der Grund steht im Attribut `reason`:

| `reason` | Bedeutung |
|---|---|
| `not_up` | Der Tunnel soll laufen, ist aber nicht aktiv |
| `crashed` | Das Programm für den Internet-Namen hat sich auf dem Router beendet |
| `never_accepted` | Der Anbieter hat seit dem Start des Routers keine Adresse angenommen (erst nach 30 Minuten Laufzeit) |
| `overdue` | Die regelmäßige Meldung an den Anbieter ist mehr als 6 Stunden überfällig |
| `wrong_address` | Der Internet-Name zeigt seit etwa einer Stunde auf eine andere Adresse als die deines Anschlusses |
| `private_address` | Der Router meldet eine Adresse aus dem Heimnetz, weil noch ein Router davor steht |
| `transfer_failed` | Die letzte Abfrage oder Übertragung ist fehlgeschlagen |
| `no_answer` | Hinter einer Portfreigabe antwortet niemand mehr (`silent` nennt sie) |

Dass ein Handy gerade nicht mit dem VPN verbunden ist, ist kein Problem. Der Router kann das nicht von einer Störung
unterscheiden.

Trägst du beim DynDNS-Dienst eine eigene Update-Adresse statt eines Anbieters aus der Liste ein, prüft der Router die
Antwort nicht. Eine Ablehnung des Anbieters bleibt dann unbemerkt. Bei DuckDNS aus der Liste gilt nur ein „OK“.

**Portfreigaben:** Home Assistant öffnet alle 10 Minuten kurz eine Verbindung zum Gerät hinter der Freigabe, im Heimnetz,
und schließt sie wieder. Ein Problem ist es erst, wenn der Dienst schon einmal geantwortet hat und danach zweimal
schweigt. Bei UDP, bei Portbereichen und bei Freigaben zum Router selbst geht das nicht; sie gelten als „läuft“, solange
sie eingeschaltet sind. Ob ein Port wirklich von außen erreichbar ist, testet Home Assistant nicht.

## Nur für eine bestimmte Zeit öffnen

Im Panel steht beim Einschalten von VPN und Portfreigaben neben „Ja, einschalten“ auch „Nur 1 Stunde“, „Nur 4 Stunden“
und „Nur 24 Stunden“. In Automationen und Skripten geht jede Zeit von 1 Minute bis 7 Tage:

```yaml
actions:
  - action: openwrt_router.open_for
    target:
      entity_id: switch.gateway_port_forward_webseite
    data:
      duration: "01:00:00"
```

- Der Schalter zeigt das Ende im Attribut `open_until`, das Panel in Worten.
- Das Ende übersteht einen Neustart von Home Assistant. War es währenddessen, wird danach sofort ausgeschaltet.
- Das Ende wird gespeichert, bevor etwas öffnet. Home Assistant liest die Datei danach noch einmal: Nur wenn das Ende
  wirklich darin steht, wird geöffnet. Sonst bleibt alles zu, der Schalter meldet „Home Assistant kann gerade nicht
  speichern“, und ein Ende von vorher gilt weiter. Das gilt auf jeder Home-Assistant-Version, auch wenn Home Assistant den
  Schreibfehler selbst nur ins Protokoll schreibt (bis 2026.12), und auch, während Home Assistant gerade herunterfährt.
- Eine längere Zeit für etwas, das schon offen ist, wird in zwei Schritten gespeichert: erst neben dem bisherigen Ende,
  dann an seiner Stelle. Lehnt Home Assistant die längere Zeit ab, gilt das bisherige Ende auch dann, wenn Home Assistant
  gleich danach abstürzt. Scheitert erst der zweite Schritt, gilt die längere Zeit, und der Schalter meldet, dass sie noch
  nicht sicher gespeichert ist: Bei einem Neustart in diesem Moment endet der Zugang vielleicht schon zur früheren Zeit.
- **Grenze:** Eine abgelehnte kürzere Zeit, oder eine abgelehnte Zeit für etwas, das ohne Ende offen ist, kann trotzdem in
  der Datei stehen. Stürzt Home Assistant ab, bevor es eine Minute später die Datei berichtigt, wird dann früher
  ausgeschaltet als angezeigt, nie später. Zerstört ein Fehler die ganze Datei, sind alle Enden verloren: Dann bitte
  selbst nachsehen, was offen ist.
- Geht der Speicher später wieder, öffnet nichts von selbst. Es braucht einen neuen Auftrag.
- Kommt nach dem Öffnen keine Antwort vom Router, bleibt das Ende stehen und es wird kein zweites Mal geöffnet. Zum Ende
  wird ausgeschaltet, ob der Router geöffnet hatte oder nicht.
- Aufträge für denselben Schalter laufen nacheinander: „für eine Zeit öffnen“, von Hand schalten und das Ende der Zeit
  überholen sich nicht. So bleibt nichts offen, dessen Ende schon gelöscht ist.
- Schaltest du von Hand oder ist die Zeit um, zählt der Schalter auch dann, wenn das gelöschte Ende gerade nicht gespeichert
  werden kann. Home Assistant schreibt eine Minute später noch einmal, was dann gilt. Bliebe das Ende doch stehen, würde
  nach einem Neustart höchstens noch einmal ausgeschaltet.
- Am Ende wird immer ausgeschaltet, **auch wenn gerade jemand über das VPN verbunden ist.**
- Schaltest du zwischendurch von Hand, gilt das Ende nicht mehr. Eine neue Zeit ersetzt die alte.
- Antwortet der Router nicht, versucht Home Assistant es weiter (nach 1, 2, 5, dann alle 10 Minuten). Ab dem dritten
  Mal steht ein Hinweis unter „Einstellungen“ → „Reparaturen“. Ebenso, wenn es den Schalter nicht mehr gibt, weil die
  Option aus ist oder die Freigabe geändert wurde: Dann bitte selbst nachsehen, ob sie noch offen ist.
- **Grenze:** Das Ende kennt nur Home Assistant, nicht der Router. Läuft Home Assistant zum Ende nicht (Absturz,
  Stromausfall, langes Update), bleibt offen, was offen ist, bis Home Assistant wieder läuft; dann wird sofort
  ausgeschaltet. Wer das nicht hinnehmen kann, schaltet vor einer längeren Pause von Hand aus.
- Ein einzelner VPN-Zugang geht genauso für eine Zeit, zum Beispiel für einen Gast oder die Fernwartung.
- Für DuckDNS gibt es keine Zeit, denn der Dienst öffnet nichts.

## Zeigt dein Internet-Name auf deinen Anschluss?

Alle 30 Minuten vergleicht Home Assistant die Adresse, die der Router für den Namen gefunden hat, mit deiner wirklichen
Internet-Adresse (Option `ddns_address_check`, je Router, ab Werk an). Erst wenn sie dreimal nacheinander nicht passt,
gilt das als Problem.

- Hat der Router selbst eine öffentliche Adresse, bleibt alles im Haus.
- Steht noch ein Router davor, zum Beispiel eine FRITZ!Box, kennt dein Router seine Internet-Adresse nicht. Dann fragt
  Home Assistant seinen eigenen Standort-Dienst (`services.home-assistant.io`, derselbe wie bei der Einrichtung von Home
  Assistant). Gesendet wird nichts über dich oder deine Router; wie bei jeder Webabfrage sieht der Dienst deine
  Internet-Adresse. Das geschieht nur, wenn Home Assistant im Netz dieses Routers steht.
- Geprüft wird nur IPv4. Antwortet der Dienst nicht oder ist ein Name nur für IPv6, steht dort „nicht geprüft“, nie
  „falsch“.
- Geht dein Home Assistant über einen anderen Weg ins Internet als dein Router (zweiter Anschluss, VPN-Anbieter), schalte
  die Prüfung aus.

## Wer verbindet sich per VPN?

Mit der Option „VPN-Verbindungen als Ereignis“ (`vpn_events`, je Router, ab Werk aus) gibt es je Tunnel eine
Ereignis-Entität „VPN-Verbindung …“ mit `connected` und `disconnected` und den Attributen `device` und `tunnel`.
Blueprint: **[VPN-Verbindung melden](../blueprints/automation/openwrt_vpn_connection_notify.yaml)**.

- Der Router wird dafür jede Minute gefragt. Im Verlauf von Home Assistant steht dann, welches Gerät wann verbunden war.
  Adressen und Schlüssel stehen dort nie.
- WireGuard kennt keine Abmeldung: „Getrennt“ kommt, wenn sich ein Gerät 10 Minuten nicht gemeldet hat. Ein Handy, das
  schläft, kann deshalb als getrennt gelten und sich danach neu melden.
- Wer beim Start von Home Assistant schon verbunden ist, wird nicht gemeldet.

## Ein neues Handy ins VPN holen

Per QR-Code im Panel, mit der Option `vpn_add_devices`: [vpn-devices.md](vpn-devices.md).

## Automationen

Benachrichtigen: Blueprint **[Fernzugriff gestört](../blueprints/automation/openwrt_remote_access_notify.yaml)**, je
Status-Sensor eine Automation. Schalten geht wie mit jedem Schalter, zum Beispiel eine Portfreigabe nur am Tag:

```yaml
triggers:
  - trigger: time
    at: "22:00:00"
actions:
  - action: switch.turn_off
    target:
      entity_id: switch.gateway_port_forward_webseite
```

## Schalter für Portfreigaben einschalten

„Einstellungen“ → „Geräte & Dienste“ → „OpenWrt Router“ → beim Hauptrouter „Konfigurieren“ → „Portfreigaben schalten,
anlegen und löschen“. Der Eintrag lädt kurz neu. Einfacher: Der Assistent im Panel fragt danach und schaltet es ein. Aufgeführt sind Portweiterleitungen und selbst angelegte Regeln aus der
Internet-Zone. Nicht aufgeführt sind Ports, die Geräte selbst öffnen (UPnP), die Standardregeln von OpenWrt und
Freigaben, die sich in Name, Protokoll und Port nicht unterscheiden: Dort könnte ein Schalter die falsche treffen. Gib
ihnen in LuCI verschiedene Namen. Umbenennen oder ein anderer Port ergibt einen neuen Schalter.

## Was am Router geschieht

| Schalten | Über ubus | Sonst über SSH |
|---|---|---|
| WireGuard | `network.interface.<name> up` / `down` | derselbe Aufruf |
| DuckDNS / DynDNS | `rc init ddns start` / `stop` | `/etc/init.d/ddns start` / `stop` |
| Ein VPN-Zugang | nie | `uci` setzt nur `disabled` bei diesem Zugang, dazu `wg set wg0 peer …` |
| Ein DuckDNS-Eintrag | nie | `uci` setzt nur `enabled` bei diesem Eintrag, dann `/etc/init.d/ddns start` / `stop <Eintrag>` |
| Portfreigabe | `uci set` nur `enabled`, `uci commit firewall` | dieselben Befehle und `/etc/init.d/firewall reload` |

Die Rechte-Datei der Integration erlaubt diese Aufrufe nicht und bleibt unverändert; mit einem Login ohne weitere Rechte
geht es deshalb über SSH mit denselben Zugangsdaten. Vor einer Portfreigabe prüft Home Assistant, ob es speichern darf,
bevor es etwas vormerkt, sucht die Freigabe neu und liest danach, ob der Router sie übernommen hat. Liegen über SSH
fremde, nicht gespeicherte Änderungen an denselben Einstellungen vor, bricht es ab, statt sie mitzuspeichern. Jedes Schalten steht im
Audit-Log, und während einer laufenden Selbstheilung wird es abgelehnt.

Welche VPN-Zugänge es gibt, liest Home Assistant per SSH: nach dem Start, alle 10 Minuten und bei jedem Schalten, nur bei
Routern mit WireGuard. Der Router filtert selbst: Heraus kommen Name, öffentlicher Schlüssel, Netze und ob der Zugang aus
ist, nie ein privater oder geteilter Schlüssel. Kommt Home Assistant nicht per SSH hinein, fragt es immer seltener,
höchstens einmal je Stunde, und das Panel sagt es.

Zeit, Adressprüfung und Ereignisse schreiben nichts Zusätzliches auf den Router: Am Ende einer Zeit läuft dasselbe
Ausschalten wie von Hand.

Geprüft mit simulierten Routern, im Test-Home-Assistant und auf OpenWrt 25.12.7 in einer virtuellen Maschine
(`scripts/openwrt_vm_remote_test.py`). Am echten Router geprüft (2026-12-28): ganzer Tunnel, alle DuckDNS-Einträge, eine
Portfreigabe für eine Minute. Einzelne Zugänge und Einträge noch nicht.

## Datenschutz

Die Fehlerdatei von `ddns-scripts` kann das Token des Anbieters enthalten. Home Assistant wertet nur aus, ob darin ein
Fehler steht, und schreibt den Text nirgendwohin. Internet-Namen, Adressen und Schalter gehen im Panel nur an
Administratoren.

Code: `remote_model.py` (Regeln), `remote_timer.py` (Zeit), `remote_address.py` und `public_ip.py` (Adresse),
`remote_visits.py` und `event.py` (Ereignisse), `remote_entities.py`, `remote_ports.py`, `remote_peers.py` (einzelne VPN-Zugänge), `remote_shell.py`,
`api.async_set_tunnel` / `async_set_ddns` / `async_set_tunnel_peer` / `async_set_ddns_entry` / `async_set_firewall_enabled`, Panel: `frontend/topology/src/remote/`.
