# Fernzugriff: WireGuard, DuckDNS und Portfreigaben schalten

Home Assistant zeigt, ob dein VPN (WireGuard), dein Internet-Name (DuckDNS oder ein anderer DynDNS-Dienst) und deine
Portfreigaben funktionieren, und schaltet sie ein und aus: im Panel, auf Dashboards und in Automationen. Es wird
nichts angelegt und nichts gelöscht. Geschaltet wird nur, was auf dem Router schon eingerichtet ist.

## Was du bekommst

| Dienst | Sensor „… Status“ | Schalter | Wann |
|---|---|---|---|
| WireGuard, je Tunnel | läuft, Problem, aus | „WireGuard wg0“ | von selbst, sobald der Router einen Tunnel hat |
| DuckDNS / DynDNS | läuft, Problem, aus | „DuckDNS“ (alle Einträge zusammen) | von selbst, sobald ein Eintrag eingeschaltet ist |
| Portfreigaben | alle zusammen: läuft, Problem, aus | „Portfreigabe: Name“, je Freigabe | mit der Option „Portfreigaben als Schalter“ (`port_switches`, ab Werk aus) |

Im Panel stehen die Knöpfe in „Einfach“ auf den Karten „VPN“, „DynDNS“ und „Aus dem Internet erreichbar“, in
„Experte“ unter „Enterprise“ → „VPN & DynDNS“ und „Portfreigaben“. Vor jedem Schalten fragt das Panel nach.

DuckDNS wird erkannt, wenn es **auf dem Router** läuft (Paket `ddns-scripts`). Das Home-Assistant-Add-on „Duck DNS“
gehört nicht dazu.

## Wie lange „aus“ gilt

| Dienst | „Aus“ gilt bis | Warum |
|---|---|---|
| WireGuard | zum Neustart des Routers | Rückweg, falls du dich aussperrst: Strom aus und an |
| DuckDNS / DynDNS | zum Neustart, oder bis der Router sich neu mit dem Internet verbindet | dasselbe |
| Portfreigabe | du sie wieder einschaltest | sie steht in den Einstellungen des Routers; was zu ist, soll zu bleiben |

Eine Verbindung, die beim Ausschalten einer Portfreigabe schon besteht, läuft weiter, bis eine Seite sie beendet.
Neue kommen nicht mehr hinein.

## Schutz vor dem Aussperren

- Schalten dürfen **nur Administratoren und Automationen**.
- Ist beim Ausschalten **gerade jemand über das VPN verbunden** (letzter Handshake vor höchstens 3 Minuten), lehnt Home
  Assistant den ersten Druck ab. Ein zweiter innerhalb einer Minute gilt. Eine Automation trennt niemanden, sie bekommt
  immer die Ablehnung.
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

## Portfreigaben als Schalter einschalten

„Einstellungen“ → „Geräte & Dienste“ → „OpenWrt Router“ → beim Hauptrouter „Konfigurieren“ → „Portfreigaben als
Schalter“. Der Eintrag lädt kurz neu. Aufgeführt sind Portweiterleitungen und selbst angelegte Regeln aus der
Internet-Zone. Nicht aufgeführt sind Ports, die Geräte selbst öffnen (UPnP), die Standardregeln von OpenWrt und
Freigaben, die sich in Name, Protokoll und Port nicht unterscheiden: Dort könnte ein Schalter die falsche treffen. Gib
ihnen in LuCI verschiedene Namen. Umbenennen oder ein anderer Port ergibt einen neuen Schalter.

## Was am Router geschieht

| Schalten | Über ubus | Sonst über SSH |
|---|---|---|
| WireGuard | `network.interface.<name> up` / `down` | derselbe Aufruf |
| DuckDNS / DynDNS | `rc init ddns start` / `stop` | `/etc/init.d/ddns start` / `stop` |
| Portfreigabe | `uci set` nur `enabled`, `uci commit firewall` | dieselben Befehle und `/etc/init.d/firewall reload` |

Die Rechte-Datei der Integration erlaubt diese Aufrufe nicht und bleibt unverändert; mit einem Login ohne weitere Rechte
geht es deshalb über SSH mit denselben Zugangsdaten. Vor einer Portfreigabe prüft Home Assistant, ob es speichern darf,
bevor es etwas vormerkt, sucht die Freigabe neu und liest danach, ob der Router sie übernommen hat. Liegen über SSH
fremde, nicht gespeicherte Änderungen an der Firewall vor, bricht es ab, statt sie mitzuspeichern. Jedes Schalten steht im
Audit-Log, und während einer laufenden Selbstheilung wird es abgelehnt.

Geprüft mit simulierten Routern, im Test-Home-Assistant und auf OpenWrt 25.12.7 in einer virtuellen Maschine
(`scripts/openwrt_vm_remote_test.py`), noch nicht an einem echten Router.

## Datenschutz

Die Fehlerdatei von `ddns-scripts` kann das Token des Anbieters enthalten. Home Assistant wertet nur aus, ob darin ein
Fehler steht, und schreibt den Text nirgendwohin. Internet-Namen, Adressen und Schalter gehen im Panel nur an
Administratoren.

Code: `remote_model.py` (Regeln), `remote_entities.py`, `remote_ports.py`, `remote_shell.py`,
`api.async_set_tunnel` / `async_set_ddns` / `async_set_firewall_enabled`, Panel: `frontend/topology/src/remote/`.
