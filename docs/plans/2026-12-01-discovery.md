# Plan: Automatische Erkennung von OpenWrt-Routern (Discovery)

## Status

- **Stand:** 2026-12-02 · **Phase:** Umsetzung fertig, gemergt mit PR #106 und #107, ausgeliefert in 1.56.0
- **Branch/PR:** `feature/discovery` (PR 1 = P1+P2, magicx78/ha-openwrt-router#106), `feature/discovery-scout` (PR 2 = P3+P5, baut auf PR 1 auf) · Basis: v1.55.0 (`origin/main` @ 49c0ef4)
- **Erledigt:** P0 (lesend, Ergebnisse unten), P1, P2, P3, P5 · **Offen:** Negativtest AK8 nach dem Release · **Entfällt:** P4 (Entscheidung F2 a)
- **Grundsatzentscheidung des Nutzers (2026-12-01):** „1&2“, also die eigene Erkennung von Home Assistant
  nutzen (Matcher im Manifest) **und** zusätzlich die LAN-Clients abgleichen, die unsere
  Router schon kennen. Einen eigenen Scanner gibt es nicht.
- **Entscheidungen F1–F5 (2026-12-01):** alle Empfehlungen angenommen: F1 a, F2 a, F3 a, F4 a, F5 a, unique_id Variante A.
- **Blocker:** keiner.
- **Offen beim Nutzer:** den DHCP-Browser in HA ansehen (Einstellungen → System → Netzwerk → Netzwerkerkennung).
- **Release:** 1.56.0 (Release-PR vom Master).

## Wunsch und Zielverhalten

Wörtlicher Wunsch: „nächstes Future automatische Erkennung in ha wenn ein openwrt router im nett erkannt wird“.
Ergänzung: „ha hat netzwerk erkennung … ein abgleich mit nicht erkannten geräten, oder selbst das gleiche implementieren“.

Zielverhalten: Taucht im LAN ein OpenWrt-Gerät auf, das noch keinen Config Entry hat, zeigt
Home Assistant unter *Einstellungen → Geräte & Dienste* die Karte „Entdeckt: OpenWrt Router (<Name>)“.
Ein Klick öffnet einen Bestätigungsschritt mit vorausgefüllter Adresse. Port, Protokoll,
Benutzer und Passwort gibt der Nutzer selbst ein. Danach läuft die bekannte Checkliste weiter.
Bereits eingerichtete Router (beim Nutzer alle sechs: ein Gateway und fünf APs) erzeugen
**keine** Karte. Ein Gerät, das kein OpenWrt ist, erzeugt ebenfalls keine.

**Nicht-Ziele**
- Kein eigener Netzscanner (kein Ping-Sweep, kein Port-Scan, kein eigener mDNS- oder SSDP-Stack).
- Keine automatische Einrichtung ohne Bestätigung. Zugangsdaten werden nie automatisch gesetzt oder geraten.
- Keine Erkennung des Managed Switch (SNMP). Er wird weiterhin von Hand angelegt, siehe Abgrenzung.
- Keine Änderung des unique_id-Schemas bestehender Einträge, keine Registry-Eingriffe.
- Keine neuen ubus-Aufrufe im Poll-Pfad, keine ACL-Änderung.

## Akzeptanzkriterien

- [ ] AK1: Ein OpenWrt-Gerät mit Hostname `openwrt*`, das HA per DHCP-Paket, ARP+PTR oder über einen
      Device Tracker mit `source_type: router` sieht, erzeugt genau **eine** Karte. Mehrfache Meldungen
      derselben MAC erzeugen keine zweite (`already_in_progress`).
- [ ] AK2: Ein Gerät, dessen IP der `host` eines bestehenden Router- **oder** Switch-Eintrags ist oder
      eine Interface-IP bzw. MAC eines geladenen Routers, bricht still ab (`already_configured`).
- [ ] AK3: Ein Treffer, dessen `/ubus` nicht als JSON-RPC antwortet, bricht still ab (`not_openwrt_router`).
      Es werden keine Zugangsdaten gesendet und es wird keine rpcd-Session angelegt.
- [ ] AK4: Der Bestätigungsschritt verlangt Port, Protokoll, Benutzer und Passwort. Die Fehler
      (`invalid_auth`, `cannot_connect`, `timeout`) erscheinen auf demselben Schritt. Bei Erfolg folgt
      die bestehende Checkliste, und der neue Eintrag erhält die unique_id `<host>_<port>` wie heute.
- [ ] AK5: „Ignorieren“ auf der Karte wirkt dauerhaft für diese MAC, auch nach einem HA-Neustart.
- [ ] AK6: Der eigene Abgleich (P3) erzeugt Karten nur aus Daten, die ohnehin gepollt werden, und
      sendet pro neuem Kandidaten höchstens eine HTTP-Anfrage pro HA-Laufzeit. Er lässt sich abschalten.
- [ ] AK7: hassfest, HACS und die Tests (3.13/3.14) sind grün. `tests/test_unique_ids_snapshot_v1494.py`
      und `tests/test_wifi_switch_ids_v1492.py` bleiben unverändert grün.
- [ ] AK8: Bei der echten HA-Instanz mit sechs eingerichteten Routern und einem Switch erscheint nach
      einem Neustart und 60 Minuten (ein ARP+PTR-Zyklus) **keine** Karte.

## Befunde im Code (verifiziert)

- `manifest.json` (origin/main, v1.55.0, vor diesem Feature): kein `dhcp`, `zeroconf` oder `ssdp`. `config_flow: true`, `integration_type: hub`, `quality_scale: silver`.
- `config_flow.py` (`OpenWrtConfigFlow`, in 1.55.0 ab Zeile 1374; die Zeilen des Plans von 1.54.0 sind verschoben): `OpenWrtConfigFlow`, `VERSION = 2`, `MINOR_VERSION = 2`. Ablauf `user` (Router/Switch-Auswahl) → `router` → `checklist`. Es gibt keinen Discovery-Schritt.
- `async_step_router`: unique_id = `_compute_unique_id()` → `f"{host}_{port}"`, dann `_abort_if_unique_id_configured(updates={host, port})`. Der Docstring erklärt bewusst, warum die MAC nicht als Identität dient: `system board` liefert meist keine `mac`, und baugleiche Geräte (Cudy) melden dieselbe Platzhalter-MAC.
- `const.py` (`switch_unique_id`): Die Switch-unique_id ist `snmp_<host>_<port>` und kollidiert nicht mit dem Router-Schema.
- Alle Router-Entitäten hängen am Gerät `identifiers={(DOMAIN, entry.entry_id)}`, ohne `connections` (z. B. `sensor.py:739`, `device_tracker.py:459–474`). Eine Änderung der unique_id würde also keine Geräte verschieben, ist aber auch nicht nötig.
- `device_tracker.py:233, 373–375`: `OpenWrtClientTrackerEntity` ist ein `ScannerEntity` mit `SourceType.ROUTER` und liefert `ip_address`, `mac_address` und `hostname`. Getrackt werden **nur WLAN-Clients** (hostapd).
- Bereits gepollt und für P3 nutzbar, ohne neuen Aufruf:
  - `coordinator.py:868` DHCP-Leases (`api.get_dhcp_leases`, MAC → IP/Hostname),
  - `coordinator.py:1066` ARP-Tabelle (`api.get_arp_table`, `/proc/net/arp`, auch statische IPs),
  - `coordinator.py:1086` LLDP-Nachbarn (`api.get_lldp_neighbors`, optional, per SSH `lldpcli`).
  Der LLDP-Parser (`api._parse_lldpcli_json`) behält vor diesem Feature nur `chassis_name`, `mgmt_ip`, `port_*` und `capabilities`. Die **Chassis-Beschreibung** („OpenWrt …“) wird verworfen.
- `topology_mesh.py:821–846` und `topology_ports.py:94` (`collect_own_macs`) sammeln schon die MACs und IPs der eigenen Router (Board-MAC, Interface-IPv4, BSSIDs, STA-MACs). Sie lassen sich für die Duplikaterkennung wiederverwenden.
- `tests/test_config_flow.py:140–215`: Die Flow-Tests laufen mit `MagicMock`-hass, ohne `pytest-homeassistant-custom-component`. CI installiert `homeassistant` per pip (`.github/workflows/tests.yaml:27`).
- HA-Untergrenze `hacs.json`: 2026.2.0. `homeassistant.helpers.service_info.dhcp`/`.zeroconf` sind dort vorhanden.

## Belege aus Home Assistant (Doku und Core-Code, Stand `dev` am 2026-12-01)

**Manifest** ([contributors.home-assistant.io/core/integrations/manifest](https://contributors.home-assistant.io/core/integrations/manifest/), früher developers.home-assistant.io/docs/creating_integration_manifest):
- `dhcp`: `hostname` klein geschrieben, `macaddress` = OUI-Präfix groß geschrieben **mit Wildcard**, Abgleich per fnmatch. `registered_devices: true` trifft Geräte, die die Integration schon mit MAC-`connection` registriert hat. Dazu der Hinweis „Prefer `zeroconf` or `ssdp` when your device supports them.“
- `zeroconf`: bei generischen Typen Filter setzen, damit nicht jeder Server im Netz trifft. `name`/`properties` klein geschrieben, Wildcards sind erlaubt.
- hassfest prüft genau dieses Schema (`script/hassfest/manifest.py`: `dhcp` → `macaddress` verify_uppercase+verify_wildcard, `hostname` verify_lowercase, `registered_devices` bool).
- Benutzerdefinierte Integrationen werden mitgelesen: `homeassistant/loader.py` `async_get_dhcp`/`async_get_zeroconf`/`async_get_ssdp` hängen die Matcher aus `async_get_custom_components()` an.

**Config Flow** ([…/core/integrations/config-flow](https://contributors.home-assistant.io/core/integrations/config-flow/)):
- Discovery-Schritte heißen nach der Quelle (`async_step_dhcp`, `_zeroconf`, `_ssdp`, `_integration_discovery`). Wörtlich: „A discovery step must never create an entry by itself.“
- `async_set_unique_id()` verhindert doppelte Flows. `_abort_if_unique_id_configured(updates=…)` aktualisiert Verbindungsdaten und lädt den Eintrag neu. Ein Eintrag im Zustand *setup_retry* wird bei Discovery ohnehin neu geladen.
- Eine gute unique_id ist stabil und nicht vom Nutzer änderbar. Seriennummer oder MAC sind gut, IP, Name oder Hostname nicht. Über die unique_id kann der Nutzer ein Gerät **ignorieren**.
- `title_placeholders` geben der Karte ihren Namen. `_set_confirm_only()` nur bei reinem Bestätigen, hier nicht, weil Zugangsdaten gebraucht werden.
- hassfest (`script/hassfest/config_flow.py:28–46`) verlangt eine unique_id, sobald `async_step_dhcp`, `_zeroconf` usw. vorkommen.

**Netzwerk-Discovery** ([…/core/integrations/network-discovery](https://contributors.home-assistant.io/core/integrations/network-discovery/)): HA teilt seine Discovery-Daten, „so your integration does not need to run its own scanner“. Eine eigene mDNS-Instanz ist ausdrücklich unerwünscht („never start your own“).

**Woher die DHCP-Discovery ihre Daten nimmt** (`homeassistant/components/dhcp/__init__.py`, gelesen) – das ist die „Netzwerkerkennung → DHCP-Browser“ aus dem Foto:

| Watcher | Quelle | Trifft OpenWrt-Router mit fester IP? |
|---|---|---|
| `DHCPWatcher` (aiodhcpwatcher) | mitgeschnittene DHCP-Requests | **Nein.** Router mit fester IP senden keine. |
| `NetworkWatcher` (aiodiscover, `SCAN_INTERVAL = 60 min`) | PTR-Lookup im eigenen Subnetz, dann ARP/Nachbartabelle des HA-Hosts | **Ja, aber nur mit PTR-Eintrag.** aiodiscover meldet nur IPs, die einen Hostnamen haben **und** in der ARP-Tabelle stehen (`aiodiscover/discovery.py:300–309`). |
| `DeviceTrackerWatcher` | Zustände aller `device_tracker` mit `source_type: router`, Zustand `home`, Attribute ip/mac/host_name | Ja, wenn das Gerät bei *einem* Router als Client geführt wird. |
| `DeviceTrackerRegisteredWatcher` | Signal `CONNECTED_DEVICE_REGISTERED`, das `ScannerEntity.async_prepare_to_add_to_hass` sendet (`device_tracker/entity.py:54–70, 655–668`) | dto. |
| `RediscoveryWatcher` | entfernter Config Entry → frühere MAC erneut melden | – |

Jeder Treffer läuft durch `async_process_client()` (`dhcp/__init__.py:181–295`): Link-Local und Loopback werden verworfen, dann Abgleich der Hostname-Matcher, der OUI-Matcher und `registered_devices`, danach `discovery_flow.async_create_flow(…, discovery_key=DiscoveryKey(domain="dhcp", key=<mac>))`.

**Folgerung zu Weg 1:**
- Unsere eigenen `device_tracker` speisen HA **automatisch**. Ein OpenWrt-Gerät, das als WLAN-Client an einem unserer Router hängt (Repeater, Mesh/STA-Backhaul), wird mit Hostname `openwrt*` entdeckt, ganz ohne eigenen Code. Kabelgebundene APs mit fester IP fallen dort nicht hinein (der Tracker kennt nur WLAN-Clients).
- Kabelgebundene Router mit fester IP findet HA nur über ARP+PTR. Dafür braucht es einen Rückwärts-DNS-Eintrag, meist dnsmasq auf dem Gateway, und einen Hostnamen, auf den der Matcher passt.
- Der Hostname ist der Engpass. Der Matcher kann nur `openwrt*` (Werkseinstellung) sicher abdecken. Umbenannte Router (z. B. „flur-ap“) trifft er nicht. Dafür sind Weg 2 und optional Zeroconf da.
- `registered_devices` hilft hier **nicht**. Es trifft nur Geräte, die wir schon mit MAC-`connection` registriert haben, also bereits eingerichtete. Wir setzen keine `connections`, und das Nachrüsten würde Geräte anderer Integrationen mit gleicher MAC zusammenführen (Risiko).

## Belege aus OpenWrt

- **mDNS (`umdns`)**: Die OpenWrt-Seite [openwrt.org/docs/guide-developer/mdns](https://openwrt.org/docs/guide-developer/mdns) war per Bot-Schutz gesperrt. Der Inhalt ist aus der Suchzusammenfassung und dem Forum belegt. Auf einem Gerät mit umdns erscheint standardmäßig `_ssh._tcp.local` auf Port 22 mit TXT `daemon=dropbear` (über `procd_add_mdns` von dropbear). Weitere Dienste kommen nur über `procd_add_mdns` oder `/etc/umdns/*.json` dazu. Ein `_http._tcp` für uhttpd/LuCI ist **nicht** belegt. umdns gehört nicht zum Standard-Image. **Annahme**, in P0 zu prüfen.
- **SSDP**: Nur `miniupnpd` (UPnP-IGD, optionales Paket, fast nur auf dem Gateway) antwortet. Das IGD beansprucht schon die Core-Integration `upnp`. Dass der `SERVER`-Header „OpenWrt“ enthält, ist **Annahme** und nicht belegt. Für APs taugt SSDP nicht.
- **Hostname**: Werkseinstellung `OpenWrt` (`uci get system.@system[0].hostname`). DHCP-Client und dnsmasq liefern ihn klein geschrieben.
- **ubus über HTTP**: uhttpd-mod-ubus beantwortet `POST /ubus` mit JSON-RPC 2.0. Ein Aufruf mit der anonymen Session `000…0` liefert „Access denied“ bzw. `{"access": false}`, legt **keine** Session an und braucht kein Passwort. Die genaue Antwortform ist **Annahme** und wird in P1 gegen `scripts/mock_router.py` und lesend gegen einen echten Router belegt.

## Ergebnisse P0 (2026-12-02, nur lesend, alle sechs Router nacheinander)

| Frage | Ergebnis | Folge |
|---|---|---|
| Läuft umdns? | **Auf keinem Router** (kein `ubus`-Objekt, kein Paket; OpenWrt 25.12.x) | Der Zeroconf-Matcher (P2) greift bei diesem Nutzer nicht. Er bleibt für andere HACS-Nutzer drin. umdns wird nicht installiert. |
| Was kündigt umdns an? | entfällt (kein umdns) | Annahme `_ssh._tcp` + `daemon=dropbear` bleibt unbelegt, siehe Lücken |
| Hostname je Router | **Alle umbenannt**, keiner beginnt mit `openwrt` | Der DHCP-Matcher trifft die eigenen Router nicht. Das stützt AK8 (keine Karte). Neue Geräte mit Werks-Hostname `OpenWrt` trifft er. |
| PTR für statische APs | **Kein PTR** für die AP-Adressen im dnsmasq des Gateways | ARP+PTR (`NetworkWatcher`) meldet die APs nicht. Weg 2 ist für kabelgebundene APs mit fester IP nötig. |
| lldpd vorhanden? | **Läuft auf allen sechs.** Chassis-Beschreibung: `OpenWrt <Version> @ <Hostname>`. Ein AP sieht einen anderen AP als LLDP-Nachbarn mit Management-IP und dieser Beschreibung. | Signal (b) von Weg 2 ist belegt. |
| Anonyme Probe | `session access` mit Session `000…0` → `{"jsonrpc":"2.0","result":[0,{"access-group":{"unauthenticated":["read"]},…}]}`. Ein durch die ACL verweigerter Aufruf (`system board`) → `{"jsonrpc":"2.0","error":{"code":-32002,"message":"Access denied"}}`. Kein Login, keine Session. | Annahme aus „Belege aus OpenWrt“ belegt. `async_probe_ubus` erkennt beide Formen. Lesender Gegentest von dieser Maschine aus: ein AP antwortet über HTTPS/443, eine unbelegte Adresse ergibt keine Karte. |
| Was sieht HA schon? | **Offen:** schaut der Nutzer selbst im DHCP-Browser an | – |

## Bewertung der Wege

| Weg | Wie | Trefferquote bei OpenWrt | Fehlalarme | Last/Datenschutz | Bewertung |
|---|---|---|---|---|---|
| **1a DHCP-Matcher `hostname: openwrt*`** | Manifest, HA liefert die Daten | gut bei Werks-Hostname. Statische Router nur mit PTR, WLAN-Clients über unsere Tracker | gering (der Name ist spezifisch). Probe filtert den Rest | keine eigene Last | **umsetzen (P1)** |
| 1b DHCP-Matcher MAC-OUI | z. B. Cudy, GL.iNet, AVM | trifft Hardware, nicht Firmware | **hoch**: Werksfirmware gleicher Hersteller. AVM-OUI trifft jede echte FRITZ!Box (Core-Integration `fritz`) | jede Meldung = Probe | **nicht umsetzen** (F3) |
| 1c `registered_devices` | Manifest | nur bereits registrierte Geräte | – | – | **nicht nötig**. Höchstens für IP-Wechsel, dafür bräuchte es MAC-`connections` (Risiko) |
| **1d Zeroconf `_ssh._tcp.local.` + `daemon=dropbear`** | Manifest | nur mit installiertem umdns. Dann unabhängig vom Hostnamen | gering (dropbear-mDNS ist praktisch OpenWrt-typisch). Probe filtert | keine | **umsetzen (P2)**, nützt vor allem anderen HACS-Nutzern |
| 1e SSDP | Manifest | nur Gateway mit miniupnpd | Überschneidung mit `upnp` | – | **nicht umsetzen** |
| **2 Eigener Abgleich bekannter LAN-Clients** | Leases, ARP und LLDP aller geladenen Router → Kandidaten → `discovery_flow.async_create_flow(source=integration_discovery)` | findet auch **kabelgebundene, umbenannte** OpenWrt-Geräte mit fester IP (ARP), sicher über LLDP-Beschreibung „OpenWrt“ | gering, solange nur Kandidaten mit Signal geprobt werden | keine neuen ubus-Aufrufe. Höchstens 1 HTTP-Probe pro neuem Kandidaten und HA-Laufzeit | **umsetzen (P3)** |
| 3 Eigener Scanner | Ping-/Port-Sweep | hoch | – | Last, Sicherheitsalarme (IDS), Datenschutz, gegen die HA-Leitlinie | **entfällt** (Entscheidung des Nutzers) |

Warum ein eigener Scanner (3) ausscheidet: Die HA-Doku verlangt, die geteilte Discovery zu nutzen statt eigener Scanner oder mDNS-Stacks. Ein Sweep über das ganze Subnetz belastet Netz und Geräte, wirkt wie ein Angriff (IDS, Security Center der eigenen Integration!) und erfasst fremde Geräte. Weg 2 kommt ohne aus, weil die Router ihre Nachbarn schon kennen.

Wo die Grenze zwischen Weg 2 und einem Scanner liegt: **Nicht** jeder ARP-Client wird geprobt. Geprobt wird nur, wer ein passives Signal trägt:
(a) Hostname aus Lease, PTR oder Tracker passt auf `openwrt*`,
(b) die LLDP-Chassis-Beschreibung enthält „OpenWrt“,
(c) eine optionale, eng gefasste Hersteller-OUI-Liste, nur wenn F3 so entschieden wird.

## Komponenten und Datenfluss

```mermaid
flowchart LR
  subgraph HA["Home Assistant (Core)"]
    D1["DHCP-Pakete"] --> M["dhcp-Matcher hostname openwrt*"]
    D2["ARP+PTR alle 60 min"] --> M
    D3["device_tracker source_type router<br/>(auch unsere WLAN-Clients)"] --> M
    Z["zeroconf _ssh._tcp daemon=dropbear"]
  end
  subgraph INT["openwrt_router"]
    C["Coordinatoren aller Router<br/>leases / arp_table / lldp_neighbors"] --> K["discovery_candidates.py<br/>(reine Logik)"]
    K -->|neuer Kandidat| IF["discovery_flow.async_create_flow<br/>source=integration_discovery"]
    M --> F["config_flow: async_step_dhcp"]
    Z --> FZ["async_step_zeroconf"]
    IF --> FI["async_step_integration_discovery"]
    F & FZ & FI --> G["_async_discovered(ip, mac, name)"]
    G -->|bekannt: Host/IP/MAC eines Eintrags| A1["abort already_configured"]
    G --> P["api.py: async_probe_ubus(session, ip)<br/>anonym, ohne Login"]
    P -->|kein JSON-RPC| A2["abort not_openwrt_router"]
    P -->|ok| DC["discovery_confirm:<br/>Port, Protokoll, Benutzer, Passwort"]
    DC --> R["bestehende Validierung → checklist → Eintrag &lt;host&gt;_&lt;port&gt;"]
  end
```

Betroffene Dateien:
- `manifest.json` (dhcp, zeroconf)
- `config_flow.py` (drei Discovery-Schritte, ein gemeinsamer Helfer, `discovery_confirm`)
- `api.py` (eine Probe-Funktion. Eiserne Regel: HTTP nur hier)
- neu `discovery_candidates.py` (reine Logik, P3)
- `api.py`-LLDP-Parser (Chassis-Beschreibung mitnehmen, P3)
- `__init__.py` (Listener verkabeln, P3)
- `const.py`, `strings.json`, `translations/en.json`, `translations/de.json`
- Tests, README, CHANGELOG

Poll-Kosten: **keine** zusätzlichen ubus/SSH-Aufrufe. Probe: ein HTTP-POST pro neuem Kandidaten, Zeitlimit 5 s, nur private IPv4-Adressen, ohne Zugangsdaten.

ACL-Änderung: **nein**.

## Ablauf im Config Flow (Vorschlag)

1. **`async_step_dhcp(DhcpServiceInfo)` / `async_step_zeroconf(ZeroconfServiceInfo)` / `async_step_integration_discovery(dict)`** normalisieren auf `(ip, mac | None, name)`.
   - Zeroconf liefert keine MAC. Die MAC wird aus den ARP-Tabellen der geladenen Router nachgeschlagen (kein Netzaufruf), sonst bleibt sie `None`.
2. **Gemeinsamer Helfer `_async_discovered()`**:
   1. IP muss privat sein und darf nicht Link-Local oder Loopback sein (wie `_validate_host`).
   2. **Duplikat-Prüfung ohne Schema-Änderung:** Abbruch `already_configured`, wenn
      - die IP der `host` irgendeines Eintrags dieser Domain ist (Router **oder Switch**, jeder Port),
      - die IP eine Interface-IPv4 eines geladenen Routers ist,
      - die MAC in den eigenen MACs eines geladenen Routers liegt (Board-MAC, BSSIDs, STA-MACs, `collect_own_macs`), oder die MAC als `discovery_keys` an einem Eintrag hängt (HA speichert sie bei per Discovery angelegten Einträgen).
      - Steht der passende Eintrag auf *setup_retry*, wird er neu geladen (HA-Leitlinie: „device is evidently online again“).
   3. `await self.async_set_unique_id(format_mac(mac))`, ohne MAC `f"discovered_{ip}"` (Präfix kollidiert weder mit `<host>_<port>` noch mit `snmp_…`). Dann `self._abort_if_unique_id_configured()`. Das erfasst Ignoriert-Einträge, parallele Flows bricht HA mit `already_in_progress` ab.
   4. **Probe** (siehe F1): `api.async_probe_ubus()` → kein JSON-RPC → `abort not_openwrt_router`. Zeitüberschreitung → `abort cannot_connect`. Beides still, keine Karte.
   5. `self.context["title_placeholders"] = {"name": <Hostname oder IP>}` → Karte „OpenWrt Router (<Name>)“.
3. **`async_step_discovery_confirm`**: Formular mit Port, Protokoll, Benutzer, Passwort. Der Host ist fest, die Beschreibung nennt ihn. Bei der Probe erkanntes HTTPS setzt Port und Protokoll vor. Die Eingabe läuft durch dieselbe Validierung wie `async_step_router` (Logik in einen gemeinsamen Helfer ziehen, Verhalten von `router` unverändert). Erfolg → `async_step_checklist` → Eintrag mit unique_id `<host>_<port>`.
4. **Zugangsdaten** gibt immer der Nutzer ein. Discovery sendet nie Passwörter, auch keine Standardpasswörter.

### unique_id: braucht es eine stabilere ID?

| Option | Beschreibung | Bewertung |
|---|---|---|
| **A (Empfehlung)** | Eintrags-unique_id bleibt `<host>_<port>`. Der Discovery-**Flow** nutzt die MAC als unique_id (Ignorieren, parallele Flows), die Duplikate erkennt der Helfer über Host, IP und MAC aus Laufzeitdaten | keine Migration, keine Risikoauslöser, bestehende Einträge unberührt. Lücke: Eintrag mit Hostname statt IP **und** gerade nicht geladen → evtl. eine überflüssige Karte (selten, „Ignorieren“ hilft) |
| B | zusätzlich die LAN-MAC (`network.device status` → `br-lan` `macaddr`, kommt schon im Poll) als `mac` in `entry.data` speichern, Minor-Version 2→3 | Duplikate auch bei nicht geladenen Einträgen erkennbar, Grundlage für IP-Wechsel. Kosten: Config-Entry-Migration (Risikoauslöser), Downgrade ignoriert das Feld harmlos |
| C | unique_id auf MAC umstellen | **verworfen**: `system board` liefert meist keine MAC, baugleiche Geräte melden dieselbe (Docstring von `_compute_unique_id`), Migrationsrisiko, früherer Bruch 1.48.0 |

**Annahme**, in P1 zu prüfen: Der Coordinator hält `network.device status` (mit der `br-lan`-MAC) in seinen Daten oder kann sie ohne neuen Aufruf ableiten.

### IP-Wechsel

Feste IPs machen ihn beim Nutzer selten. Mit Option A gilt: Ein Router, der umzieht, erscheint als neue Karte, weil seine MAC zu keinem **geladenen** Eintrag mehr passt. Der alte Eintrag läuft dann in *setup_retry*. Varianten siehe **F2**.

## Abgrenzung zum Managed Switch

- Der Switch (TP-Link, SNMP v2c, `snmp_<host>_<port>`) wird **nicht** entdeckt. HA hat keine SNMP-Discovery, und ein SNMP-Probe an fremde Geräte käme einem Scanner gleich.
- Die Matcher dürfen ihn nicht treffen. `openwrt*` trifft keinen TP-Link-Switch, und es gibt keine TP-Link-OUI.
- Die Duplikat-Prüfung schließt auch **Switch-Hosts** aus. Weg 2 schließt die Bridge-MAC des Switch-Eintrags aus (`_bridge_mac` in `config_flow.py`, gespeichert als `bridge_mac` im Switch-Eintrag).
- Der Schritt `user` (Router/Switch-Auswahl) bleibt unverändert. Discovery springt direkt in den Router-Pfad.

## Risiken und Kompatibilität

- **Fehlalarme:** Durch Hostname/LLDP vorgefiltert, die Probe entscheidet (F1). Restrisiko: ein anderes Gerät heißt `openwrt*`. Die Probe fängt das ab.
- **Viele Karten:** pro MAC höchstens ein Flow (`already_in_progress`), „Ignorieren“ wirkt pro MAC. Weg 2 merkt sich pro HA-Laufzeit, welche Kandidaten schon gemeldet wurden. Bei vielen echten OpenWrt-Geräten (z. B. Mesh mit 10 APs) gibt es 10 Karten, das ist gewollt. Weg 2 lässt sich abschalten (F4).
- **Probe an fremde Geräte:** nur Kandidaten mit Signal, nur private IPs, ohne Zugangsdaten, 5 s Zeitlimit. Sie erscheint nicht als Angriff, das Security Center der Integration wertet keine eigenen HTTP-Anfragen aus. Debug-Logs maskieren die MAC (`core_masking`).
- **Datenschutz:** Hostname und MAC eines Kandidaten landen im Flow-Kontext (nur für Admins sichtbar), nicht in den Diagnostics und nicht in INFO-Logs.
- **Router-Last:** keine neuen ubus-Aufrufe. Die Probe auf einem echten OpenWrt-Gerät kostet einen anonymen rpcd-Aufruf und legt keine Session an.
- **HA-Untergrenze 2026.2.0:** `DhcpServiceInfo`/`ZeroconfServiceInfo` aus `homeassistant.helpers.service_info.*`, `discovery_flow.async_create_flow` und `DiscoveryKey` sind vorhanden.
- **Eingriffe in die Registry:** keine. Keine `connections`, weil sie Geräte anderer Integrationen mit gleicher MAC zusammenführen würden.
- **Quality Scale:** `discovery` und `discovery-update-info` sind Gold-Regeln. P1–P3 erfüllen `discovery`, `discovery-update-info` nur mit F2 = B/C. Die Einstufung bleibt `silver`, bis der Nutzer anderes entscheidet.
- **Rückweg:** Manifest-Matcher und Schritte entfernen, Version zurück. Mit Option A bleibt kein gespeicherter Zustand zurück außer Ignoriert-Einträgen (unschädlich, lassen sich in HA löschen).

## Arbeitspakete

| ID | Rolle | Inhalt | Dateien | Hängt ab von | Aufwand | Definition of Done |
|---|---|---|---|---|---|---|
| P0 | Master (lesend) | Lage klären, ohne Geräte zu ändern (Befehle unten) | – | – | S | Antworten zu umdns, Hostnamen, PTR, lldpd und DHCP-Browser im Plan eingetragen |
| P1 | HA | DHCP-Discovery: `async_probe_ubus` in `api.py`, `async_step_dhcp`, Helfer `_async_discovered`, `discovery_confirm`, Validierung aus `router` in einen Helfer ziehen, Manifest `"dhcp": [{"hostname": "openwrt*"}]`, Strings (flow_title, step, abort `not_openwrt_router`, `already_in_progress`) in strings/en/de | `api.py`, `config_flow.py`, `manifest.json`, `const.py`, `strings.json`, `translations/*.json`, `tests/test_config_flow_discovery.py`, `tests/test_api.py` | P0 (nicht blockierend) | M | AK1–AK5, AK7. hassfest grün. Bestehende Flow-Tests unverändert grün |
| P2 | HA | Zeroconf: Manifest `{"type": "_ssh._tcp.local.", "properties": {"daemon": "dropbear"}}`, `async_step_zeroconf`, MAC aus ARP-Daten | `manifest.json`, `config_flow.py`, Tests | P1 | S | Tests für Zeroconf-Treffer, Duplikat, fehlende MAC grün |
| P3 | HA + OpenWrt | Eigener Abgleich: LLDP-Parser behält die Chassis-Beschreibung, neues `discovery_candidates.py` (rein: Daten aller Router + bekannte Router/Switch → Kandidaten), Listener in `__init__.py` nach jedem Poll, `async_step_integration_discovery`, `DiscoveryKey` pro MAC, Gedächtnis pro Laufzeit, Optionsschalter (F4) | `api.py` (Parser), `discovery_candidates.py`, `__init__.py`, `config_flow.py`, `const.py`, Strings, Tests | P1 | M | AK6. Kandidaten-Tests mit `tests/full_router_kit.py`, eigene Router und Switch nie Kandidat. Snapshot-Tests grün |
| P4 | HA | **entfällt (F2 a).** War: optional, je nach F2: IP-Wechsel (Option B: MAC in `entry.data`, Minor-Migration, Host-Update oder Repair-Hinweis) | `config_flow.py`, `__init__.py`, Tests | P1, F2 | M | Migrationstest alt→neu, Downgrade unschädlich |
| P5 | Doku | README (Abschnitt Discovery, wie umdns/Hostname helfen), CHANGELOG (Abschnitt Unreleased), TODO, Plan nach `docs/plans/` | Doku | P1–P3 | S | Teil von PR 2. Version und Release macht der Master (1.56.0) |

PRs: **PR 1 = P1+P2** (Weg 1 komplett), **PR 2 = P3+P5** (Weg 2 und Doku). P4 entfällt. Release 1.56.0 macht der Master nach dem Merge.

### P0 – lesende Klärung (keine Änderung an Geräten)

Router-Zugriffe nacheinander, nur lesend, über die SSH-Profile der sechs Router:

| Frage | Befehl (lesend) | Erwartung |
|---|---|---|
| Läuft umdns? | `ubus list umdns` · OpenWrt 25.x: `apk info -e umdns` · älter: `opkg list-installed umdns` | Objekt/Paket vorhanden ja/nein |
| Was kündigt umdns an? | `ubus call umdns browse` | `_ssh._tcp` mit `daemon=dropbear`? |
| Hostname je Router | `uci -q get system.@system[0].hostname` | `OpenWrt` oder umbenannt |
| PTR für statische APs | auf dem Gateway: `nslookup <AP-Adresse> 127.0.0.1` | Name vorhanden ja/nein (Voraussetzung für ARP+PTR) |
| lldpd vorhanden? | `pgrep lldpd` bzw. `lldpcli show chassis -f json` | Beschreibung enthält „OpenWrt“? |
| Was sieht HA schon? | **Nutzer** schaut in HA: Einstellungen → System → Netzwerk → Netzwerkerkennung → **DHCP-Browser** | Stehen die Router dort mit Hostname? (kein Geräte-Zugriff nötig) |

## Teststrategie und Validierung

- **Unit (lokal, `scripts/checks.py`)**, Muster wie `tests/test_config_flow.py:140–215` (MagicMock-hass, echte `_abort_if_unique_id_configured`):
  - DHCP-Treffer neu → Form `discovery_confirm` mit `title_placeholders`
  - IP = Host eines Router-Eintrags (Port 80 **und** 443) → `already_configured`
  - IP = Host eines **Switch**-Eintrags → `already_configured`
  - MAC/IP eines geladenen Routers (Interface-IP, BSSID, STA-MAC) → `already_configured`
  - Eintrag in *setup_retry* → Reload angestoßen
  - ignorierte MAC → Abbruch
  - zweiter Flow derselben MAC → `already_in_progress`
  - Probe: JSON-RPC-Fehlerantwort = OpenWrt, HTML/404/kein JSON → `not_openwrt_router`, Zeitüberschreitung → `cannot_connect`. Kein Login-Aufruf, kein Passwort im Request.
  - Confirm: falsches Passwort → Fehler auf demselben Schritt. Erfolg → `checklist` → unique_id `<host>_<port>`.
  - Zeroconf ohne MAC → unique_id `discovered_<ip>`, mit MAC aus ARP → MAC
  - `discovery_candidates`: Lease mit `openwrt*`, ARP-only + LLDP „OpenWrt“, eigener Router, Switch-Bridge-MAC, öffentliche IP, Wiederholung im selben Lauf → nur ein Flow
- **Manifest-Test:** `manifest.json` enthält genau die erwarteten Matcher (Schutz gegen zu breite Matcher, kein OUI ohne Entscheidung).
- **Regressionen:** `tests/test_unique_ids_snapshot_v1494.py`, `tests/test_wifi_switch_ids_v1492.py`, `tests/test_config_flow*.py` unverändert grün.
- **CI:** tests (3.13/3.14), **hassfest** (prüft Manifest-Schema und dass Discovery-Schritte eine unique_id setzen), HACS.
- **Echte Hardware/HA (lesend):** Negativtest AK8 auf der echten Instanz nach Freigabe des Deploys (HA-Backup vorher, laut Release-Ablauf). Die Logs von `homeassistant.components.dhcp` auf Debug zeigen „Matched … openwrt_router“ samt Abbruchgrund.
  - **Lücke:** Einen Positivtest gibt es ohne ein nicht eingerichtetes OpenWrt-Gerät nicht (F5).
- **Review:** unabhängig, Pflicht (neue HTTP-Anfragen an fremde Geräte, Diagnose- und Log-Inhalte).

## Entscheidungen

- 2026-12-01 – Weg 1 (HA-Discovery über Manifest) + Weg 2 (eigener Abgleich der bekannten LAN-Clients), kein eigener Scanner – Nutzer („1&2“)
- 2026-12-01 – Kein OUI-Matcher, kein SSDP – zu viele Fehlalarme bzw. nur Gateway mit miniupnpd – Planer (Vorschlag, siehe F3)
- 2026-12-01 – Eintrags-unique_id bleibt `<host>_<port>`, der Discovery-Flow nutzt die MAC – keine Migration, bestehende Einträge unberührt – Planer (Vorschlag)
- 2026-12-01 – Probe-Code liegt in `api.py`, Kandidatenlogik als reines Modul `discovery_candidates.py` – Architekturregeln – Planer
- 2026-12-01 – F1 a (anonyme Probe), F2 a (bei IP-Wechsel nichts automatisch, P4 entfällt), F3 a (Hostname `openwrt*`, LLDP „OpenWrt“, Zeroconf/dropbear), F4 a (Optionsschalter, Standard an), F5 a (nur Unit-Tests + Negativtest), unique_id Variante A – Nutzer (alle Empfehlungen angenommen)
- 2026-12-29 – F3 erweitert (Variante b, nur für Weg 2): Geräte von Router-Herstellern aus der ARP-Tabelle werden anonym gefragt, zweimal und dann täglich. Anlass: Ein umbenannter Router mit fester Adresse hinter einem Switch ohne LLDP blieb unsichtbar; der Nutzer erwartet, dass er erkannt wird. Kein OUI-Matcher im Manifest
- 2026-12-02 – Die Duplikat-Erkennung liegt im reinen Modul `discovery_model.py` (von PR 1 und PR 2 genutzt), die Kandidatensuche in `discovery_candidates.py`, die Laufzeit (Gedächtnis, Flow-Start) in `discovery_scout.py` – Umsetzung, Muster wie `follow_model`/`follow_engine`
- 2026-12-02 – Die Probe versucht HTTPS/443 zuerst (ohne Zertifikatsprüfung, es werden keine Geheimnisse gesendet), dann HTTP/80, ohne Weiterleitungen zu folgen. Das Ergebnis setzt Port und Protokoll im Bestätigungsschritt vor – Umsetzung
- 2026-12-02 – Der Optionsschalter (F4) gilt je Router-Eintrag: Nur Router mit eingeschaltetem Schalter liefern Kandidaten aus ihren Leases, ARP und LLDP – Umsetzung

## Offene Fragen an den Nutzer

**F1 – Prüfanfrage (Probe) vor dem Anzeigen der Karte?**
- a) Ja: ein anonymer `POST /ubus` (ohne Passwort, ohne Session) an den Kandidaten. Nur bei OpenWrt-Antwort erscheint eine Karte. **← Empfehlung**, sie hält Fehlalarme fast vollständig fern.
- b) Nein: die Karte erscheint allein auf das Signal hin, geprüft wird erst beim Einrichten. Null Anfragen an fremde Geräte, aber mehr Fehlalarme.
- c) Probe nur bei Weg 2, nicht bei HA-Treffern.

**F2 – Was tun, wenn ein bekannter Router mit neuer IP auftaucht?**
- a) Nichts automatisch: eine neue Karte erscheint, der alte Eintrag bleibt (in P1 ohnehin so). **← Empfehlung für jetzt** (feste IPs, kein Migrationsrisiko)
- b) Reparatur-Hinweis „Router unter neuer Adresse gefunden – übernehmen?“, dafür die MAC in `entry.data` speichern (P4, Minor-Migration)
- c) Automatisch übernehmen (HA-Standard, Gold-Regel), nur wenn der alte Host nicht erreichbar ist (P4, Migration)

**F3 – Welche Signale reichen für einen Kandidaten?**
- a) Hostname `openwrt*` + LLDP-Beschreibung „OpenWrt“ (+ Zeroconf/dropbear, wenn umdns läuft). **← Empfehlung**
- b) wie a, plus eine kurze Hersteller-OUI-Liste typischer OpenWrt-Hardware, jeweils mit Probe. Findet umbenannte Router ohne LLDP, bringt aber mehr Anfragen und Fehlalarme mit Werksfirmware.
- c) nur Hostname

**F4 – Soll der eigene Abgleich (Weg 2) abschaltbar sein?**
- a) Ja, Optionsschalter „Weitere OpenWrt-Geräte im LAN vorschlagen“, Standard **an**. **← Empfehlung**
- b) Ja, Standard aus
- c) Kein Schalter (HA bietet nur „Ignorieren“ pro Gerät)

**F5 – Wie den Positivfall echt prüfen?** Alle sechs Router sind eingerichtet.
- a) Nur Unit-Tests + Negativtest auf der echten Instanz, Lücke benennen. **← Empfehlung**
- b) Vorübergehend ein OpenWrt-x86-Testsystem (VM) mit Hostname `OpenWrt` ins LAN. Braucht Freigabe nach den VM-Regeln.
- c) Bei einem AP testweise umdns installieren (Paketinstallation, Freigabe nötig), für den Zeroconf-Weg.

**Zusatz (Annahme, in P0 zu klären, keine Entscheidung nötig):** Ob umdns auf den Routern läuft, ist unbekannt. Der Zeroconf-Matcher wird trotzdem eingebaut (für andere HACS-Nutzer). Auf den eigenen Routern wird umdns nur mit ausdrücklicher Freigabe installiert.

## Abweichungen und Lücken der Umsetzung

- **AK6:** „höchstens eine HTTP-Anfrage pro Kandidat“ heißt in der Umsetzung: eine Prüfung pro Kandidat und HA-Lauf, mit bis zu zwei Versuchen (HTTPS/443, dann HTTP/80). Einer davon reicht, wenn der erste antwortet.
- **Weg 2 nutzt Leases und LLDP, nicht die ARP-Tabelle als Signal.** ARP dient nur dazu, die MAC eines LLDP-Nachbarn ohne MAC-Chassis-ID nachzuschlagen. Ein ARP-Eintrag ohne Hostname- oder LLDP-Signal wird nie geprüft (sonst wäre es ein Scanner).
- **Überholt seit dem Umbau auf „vollautomatisch“ (siehe `docs/discovery.md`):** Es gibt nur noch `discovery_auto` für alle Router, und ein Kandidat ohne Antwort wird erneut geprüft. Ursprünglich:
- **Optionsschalter je Router:** Nur Router mit `discovery_suggest` an (Standard) liefern Kandidaten. Alle aus heißt: Weg 2 ist aus.
- **Lücke:** Ein eingerichteter Router, der gerade nicht geladen ist und dessen LLDP-Management-IP nicht sein `host` ist, könnte eine überflüssige Karte erzeugen (dann „Ignorieren“). Gleiches gilt für Einträge, deren `host` ein Name statt einer IP ist.
- **Lücke:** Zeroconf nur per Unit-Test belegt (kein umdns im Netz des Nutzers), kein Positivtest an echter Hardware (F5 a).

## Prüfprotokoll

- 2026-12-02 Umsetzung auf `origin/main` @ 49c0ef4 (v1.55.0). P0 lesend an allen sechs Routern (umdns, Hostname, PTR, lldpd, anonyme Probe). Zeilenangaben des Plans gegen 1.55.0 geprüft und auf Funktionsnamen umgestellt, wo sie sich verschoben hatten.
- 2026-12-01 Planung auf `origin/main` @ 810654e (Worktree `docs/master-router-plan`, nur gelesen). Quellen gelesen: HA-Core `dev` (dhcp, device_tracker/entity, loader, hassfest manifest/config_flow, config_entries), aiodiscover 3.3.2, HA-Entwicklerdoku (manifest, config-flow, network-discovery). Die OpenWrt-mDNS-Doku war per Bot-Schutz gesperrt, belegt über Suche und Forum.
