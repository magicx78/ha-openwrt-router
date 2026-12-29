# Analyse: Router-Last der WLAN-Funkanalyse und ein schonender Betrieb

<!-- Ablage: docs/plans/2026-12-21-wlan-funkanalyse-last.md · nur Analyse und Plan, kein Code.
     Keine Zugangsdaten, keine vollständigen MACs, keine IPs, keine fremden SSIDs.
     Router heißen nach SSH-Profil (gateway, ap2 … ap6) bzw. aP7. -->

## Status

- **Stand:** 2026-12-21 · **Phase:** Analyse, zur Entscheidung beim Inhaber
- **Branch:** `docs/pruefung-1.59.10` (Datei nur angelegt, nicht committet) · Basis: 1.59.10
- **Wer:** Unter-Sitzung, nur lesend. Code gelesen; echte Anlage lesend über „ha-produktiv“
  (`ha_get_overview`, `ha_search`, `ha_get_state`, `ha_get_history`, `ha_get_logs`,
  `ha_eval_template`) und „openwrt-diagnose“ (`router_liste`, `router_status` für gateway,
  ap5, ap6, `wlan_status` für ap4, ap6). Kein Scan, kein SSH, nichts geändert.
- **Nächster Schritt:** Inhaber entscheidet Stufe 1 (Abschnitt 7) und ob die Kanalbreiten
  im 5-GHz-Band überdacht werden (Abschnitt 4.3).

Kennzeichnung: **belegt** = im Code oder auf der Anlage gesehen · **bekannt** = allgemein
bekanntes OpenWrt-/Linux-Verhalten mit Quelle · **Annahme** = nicht geprüft · **Vorschlag**.

## 0. Ergebnis zuerst

1. **Die Funkanalyse scannt nie.** Es gibt im Code keinen Scan-Aufruf. Die Scan-Regeln sind
   nur geschrieben, nicht verdrahtet (belegt, Abschnitt 1.4).
2. **Eingeschaltet ohne Zusatzabfragen kostet sie den Router nichts.** Sie wertet nur die
   Daten des normalen Polls aus. Auf Routern mit AP-Daten spart sie sogar einen
   fehlschlagenden Aufruf je Poll (belegt, 1.2).
3. **Die Zusatzabfragen sind klein und gedeckelt.** Höchstens alle 5 Minuten je Radio und
   Art, nacheinander, mit 20 s Grenze je Runde. Bei Drosselung oder SSH-Rückfall ruhen sie
   ganz (belegt, Abschnitt 3).
4. **Teuer ist nur zweierlei:** `iwinfo assoclist` (je AP-Schnittstelle ein Station- und ein
   Survey-Dump im Treiber) und `iwinfo survey` (auf ath10k bis zu 3 s Treibersperre). Sehr
   billig ist `hostapd get_status`: hostapd liest nur Werte, die es ohnehin alle ~6 s
   sammelt (belegt bzw. bekannt, Abschnitt 2).
5. **Für die 12 Kanalkonflikte braucht man die Funkanalyse gar nicht.** Der Hinweis kommt
   aus dem Kanalplan des normalen Polls. Einer der 12 ist ein Fehlalarm (Mesh ap4–ap6).
   Fünf im 2,4-GHz-Band sind bei sieben Radios und drei Kanälen rechnerisch das Minimum.
   Sieben im 5-GHz-Band entstehen vor allem durch vier Radios mit 160 MHz (Abschnitt 4).
6. **Empfehlung:** sofort ohne Code den Kanalplan nutzen und RF auf einem Router (ap3) nur
   mit `get_status` und Kanallisten einschalten; kleiner PR für den Mesh-Fehlalarm und
   einen Flotten-Kanalvorschlag ohne Zusatzlast; Scan nur als späterer, großer Umbau.

## 1. Was das Modul je Abfragerunde tut

### 1.1 Schalter und Takt (belegt)

| Option | Router-Aufruf | Anzahl | Takt | Fundstelle |
|---|---|---|---|---|
| `wifi_rf_enabled` | keiner (nur Auswertung der Poll-Daten) | 0 | jeder Poll | `const.py:1034-1038`, `rf_collector.py:209-210` |
| `wifi_rf_get_status` | `hostapd.<if> get_status` | 1 je Radio (erstes AP-Interface) | alle N Polls, mind. 300 s | `api.py:9377-9378`, `rf_collector.py:261-265` |
| `wifi_rf_assoclist` | `iwinfo assoclist {device}` | 1 je AP-Interface | alle N Polls, mind. 300 s | `rf_collector.py:263-264` |
| `wifi_rf_survey` | `iwinfo survey {device}` | 1 je Radio | alle N Polls, mind. 300 s; nur mit Recht `rf.survey` | `rf_collector.py:78-81`, `:221-224` |
| `wifi_rf_lists_at_start` | `iwinfo freqlist` + `iwinfo txpowerlist` | je 1 je Radio | einmal, dann nur nach Kanal- oder Länderwechsel | `rf_collector.py:278-283` |
| `wifi_rf_every_n_polls` | – | – | N = 1–60, Standard 5 | `const.py:1043`, `:1051-1053`, `config_flow.py:1266-1290` |

- Alle Schalter sind standardmäßig aus und werden bei jedem Poll gelesen, ohne Neuladen
  (`const.py:1034-1037`, `config_flow.py:362-364`).
- Untergrenze je Ziel (Router + Interface + Art): `POLL_READ_MIN_INTERVAL_S = 300.0`
  (`rf_guard.py:147-148`), mit 5 s Toleranz (`const.py:1057`, `rf_collector.py:288`).
  N < 5 bringt also nicht mehr Abfragen.
- Der erste Poll nach dem Einschalten liest sofort (`rf_collector.py:237-238`).

### 1.2 Ablauf (belegt)

- Nach jedem Poll ruft der Coordinator-Listener `RfCenter.on_poll` auf
  (`rf_center.py:661-701`). Aus: sofort zurück, kein Aufruf (`rf_center.py:678-683`).
- Die Ziele plant `RfCollector.plan` ohne I/O (`rf_collector.py:196-228`).
- Die Runde läuft als Hintergrund-Task, der Poll wartet nicht (`rf_center.py:729-737`).
- In einer Runde laufen die Abfragen **nacheinander**, mit gedrehtem Start und
  `asyncio.timeout(20 s)` (`rf_collector.py:306-320`, `const.py:1059`).
- Je Router läuft höchstens eine Runde (`busy`, `rf_center.py:698-700`).
- **Zwischen Routern gibt es keine Sperre.** Jeder Router hat seinen eigenen Coordinator.
  Die Polls sind aber über 60 s verteilt (`__init__.py:365-373`, `:505-515`), damit auch
  die RF-Runden. Bei Drosselung (120 s) verschiebt sich das.
- Jede Abfrage ist genau ein ubus-Aufruf über HTTP, **nie SSH** (`api.py:9366-9391`).
  Zeitgrenze je Aufruf 10 s (`const.py:36`).
- Nebenwirkung von `wifi_rf_enabled`: Die STA-Erkennung nimmt dann die `iwinfo info`-Antworten
  dieses Polls statt des Aufrufs `iwinfo info {}`, den rpcd mit „Invalid argument“
  ablehnt (`coordinator.py:952-959`, `api.py:2833-2843`). Das spart einen Aufruf je Poll.
  Gibt es keine Antworten, fragt sie `iwinfo devices` und je Gerät `iwinfo info`
  (`api.py:3024-3051`).
- **Annahme:** Auf Routern mit Mesh (ap4, ap6) ändert sich damit der Weg der STA-Erkennung
  (iwinfo statt UCI-Rückfall, `api.py:2881-2915`) und damit der Schnittstellenname, den
  Topologie und Kanalplan sehen. Folgen nicht geprüft.

### 1.3 Last in Home Assistant (belegt)

- Auswertung aller Radios nach jedem Poll (`rf_center.py:790-853`, `:876-881`).
- Verlauf in `.storage`, etwa 238 KB je Radio, höchstens alle 15 min geschrieben
  (`const.py:1066-1084`; Messung im Plan `2026-11-17-wifi-rf.md:521-550`).
- Entitäten nur bei RF an: 1 + 3 je Radio (höchstens 4 Radios) je Router plus 3
  Flottensensoren (`wifi_rf_entities.py:1-33`, `const.py:1085-1097`).

### 1.4 Kein Scan (belegt)

- `async_rf_read` kennt nur die fünf Arten, ein Scan ist ausgeschlossen
  (`api.py:9286-9299`, `:9373-9374`).
- `rf_scan_policy.py` entscheidet nur, ob ein Scan dürfte (`rf_scan_policy.py:1-17`). Laut
  `rf_guard.py:19-34` läuft davon nichts. Keine Route für einen Scan (`rf_views.py:1-6`).
- Die ACL v8 erlaubt `iwinfo scan` noch lesend (`acl_provisioning.py:132-138`). Die neue
  Basisstufe nimmt es heraus (`acl_provisioning.py:909-949`). Ungenutzt ist es in beiden.

### 1.5 Rechnung für einen Router (Annahme aus der Code-Struktur, nicht gezählt)

ap4 hat 2 Radios und 8 AP-Interfaces (belegt, `wlan_status ap4`). Mit allen Zusatzschaltern
bei N = 5: 2 × `get_status` + 8 × `assoclist` + 2 × `survey` = **12 Aufrufe je 5 min**,
dazu einmalig 4 Listen. Der normale Poll macht je Minute schon 8 × `iwinfo info`,
8 × `hostapd get_clients` und `network.wireless status`, also rund **85 WLAN-Aufrufe je
5 min** (Struktur nach `api.py:2619-2680` und Plan `2026-11-17-wifi-rf.md:473-481`).
Zuwachs mit allem: etwa +14 %. Nur `get_status`: 2 Aufrufe, etwa +2 %.

## 2. Was auf dem Router teuer ist

| Aufruf | Kosten auf dem Router | Einordnung |
|---|---|---|
| `hostapd get_status` | hostapd gibt gespeicherte Werte zurück (`last_channel_time`, `last_channel_time_busy`, `channel_utilization`), ohne Treiberaufruf. Gesammelt werden sie ohnehin alle `bss_load_update_period` × Beacon ≈ 6 s über einen Survey-Dump des eigenen Kanals | **bekannt** aus dem Quelltext: OpenWrt `hostapd/src/src/ap/ubus.c` (`hostapd_bss_get_status`), hostapd `src/ap/bss_load.c` (`update_channel_utilization` ruft `hostapd_drv_get_survey`). `bss_load_update_period=60` auf allen Geräten **belegt** am 2026-11-18 (`2026-11-17-wifi-rf.md:191`) |
| `iwinfo assoclist` | Station-Dump des Interfaces plus Survey-Dump für das Rauschen; auf mt76 je Client eine Firmware-Abfrage der RX-Rate; auf ath10k mit Peer-Statistik eine Firmware-Abfrage | **bekannt** aus libiwinfo/Treiber-Quellen, zitiert im Plan `2026-11-17-wifi-rf.md:196`, `:500-507` |
| `iwinfo survey` | mt76: eine Firmware-Abfrage. ath10k(-ct): synchrone WMI-Anfrage, bis zu 3 s unter `conf_mutex`. Nur der Betriebskanal trägt echte Werte, Nachbarkanäle nur Restzähler | **bekannt** (Plan `2026-11-17-wifi-rf.md:191`, `:504-507`); Dauer auf ap5 **nicht gemessen** |
| `iwinfo freqlist`, `txpowerlist` | kleine Listen (2–4 KB bzw. 1–1,5 KB), einmalig | **belegt** (Größen gemessen 2026-11-18, `2026-11-17-wifi-rf.md:493-495`) |
| `iwinfo scan` | Radio verlässt den Kanal oder legt ein Hilfs-Interface an; Clients verlieren Pakete; auf Mesh-/STA-Radios kann libiwinfo das Interface herunternehmen; rpcd wartet bis etwa 19 s | **bekannt** aus libiwinfo/mac80211 (`2026-11-17-wifi-rf.md:381-392`); Erfahrungsberichte: Scan trennt Clients bzw. das AP ([OpenWrt-Forum](https://forum.openwrt.org/t/wireless-network-scan-goes-down/147485?page=2), [Onion-Community zu 23.05.3](https://community.onion.io/post/26245)). Eine offizielle Wiki-Seite dazu gibt es nicht; die Seite [Wireless Utilities](https://openwrt.org/docs/guide-user/network/wifi/wireless-tool/wireless.utilities) beschreibt es nicht |
| SSH-Sitzung | Schlüsseltausch und Prozessstart je Sitzung, auf MIPS spürbar | **bekannt**; für RF **nicht relevant**, RF nutzt nie SSH (`api.py:9366-9391`) |

Weitere Punkte:

- **rpcd forkt für iwinfo nicht.** Das iwinfo-Modul ist ein Plugin im rpcd-Prozess und
  antwortet synchron, auch auf `scan` (**bekannt**, Quelle
  [rpcd `iwinfo.c`](https://raw.githubusercontent.com/openwrt/rpcd/master/iwinfo.c)). Ein
  Fork entsteht nur bei `file/exec` – den nutzt RF nicht.
- Folge der synchronen Antwort (**bekannt**, rpcd ist ein Ereignis-Loop ohne Threads): Solange
  ein Survey auf ath10k 3 s wartet, beantwortet rpcd nichts anderes, auch LuCI nicht.
- Jeder HTTP-ubus-Aufruf prüft die Sitzung bei rpcd (**bekannt**, uhttpd-ubus; im Repo nicht
  belegt). Darum zählt die Anzahl der Aufrufe, nicht nur die Antwortgröße.
- Ob die Flotte HTTPS nutzt (TLS je Aufruf auf MIPS teuer): **nicht geprüft**.

## 3. Schutzmechanismen und ob sie für RF greifen

| Mechanismus | Greift für RF? | Fundstelle |
|---|---|---|
| Drosselung bei CPU-Last > 100 % je Kern auf 120 s, zurück unter 80 % | **ja, RF ruht ganz** (alle Arten, auch Listen), solange das Intervall > 60 s ist | `coordinator.py:1486-1511`, `rf_center.py:740-744`, `rf_collector.py:211-213` |
| SSH-Rückfall → 300 s | **ja, RF ruht ganz** (gleiche Prüfung) | `coordinator.py:1453-1484`, `:1513-1524` |
| Untergrenze 300 s je Ziel | ja | `rf_guard.py:147-148`, `rf_collector.py:284-288` |
| Eine Runde je Router, Runden-Grenze 20 s | ja | `rf_center.py:698-700`, `rf_collector.py:317` |
| Rückzug bei Fehlern: „nicht unterstützt“ 1 h, sonst exponentiell bis 1 h | ja | `rf_collector.py:374-383`, `const.py:1061` |
| Recht-Prüfung für `survey`/`txpowerlist` | ja | `rf_collector.py:221-224`, `:245-258` |
| Listen gekürzt auf 256 Einträge | ja | `api.py:9303-9305`, `:9352-9363` |
| Flottenweite Sperre oder Budget | **nein**, nur verteilte Poll-Startzeiten | `__init__.py:365-373` |
| Aussetzen bei hoher Last unter 100 % | **nein** | – |
| Geräteklassen (schwacher Router = seltener) | **nein**, nur ein Hinweistext | `strings.json:45` |
| Abbruch einer laufenden Runde bei Lastanstieg | **nein** (Prüfung nur beim Planen) | `rf_center.py:719-726` |

Hinweis zur Anlage (**belegt**): Das Gateway hatte heute um 04:54 einen Lastwert von 116 %
(2 Kerne, Load 2,31), Log „reducing poll frequency to 120s“. Der nächste Poll kam 120 s
später, danach wieder 60 s. Die Drosselung hat also gegriffen. RF war dabei aus. Im
Ausschnitt 04:35–05:20 gibt es Spitzen etwa alle 11–13 min (52 %, 70 %→116 %, 61 %, 53 %).
**Ursache nicht geprüft**, mit RF hat sie nichts zu tun.

Lastwerte der letzten 24 h (`sensor.*_cpu_last` = Load 1 min je Kern, Recorder-Statistik,
**belegt**):

| Router | Gerät | Mittel | Maximum | 5-min-Wert Mittel/Max |
|---|---|---|---|---|
| gateway | Cudy WR3000, 25.12.1 | 16,3 % | 115,7 % | 15,9 / 46,5 % |
| ap2 | Cudy WR3000, 25.12.1 | 13,3 % | 91,7 % | – |
| ap3 | Cudy WR3000, 25.12.1 | 2,4 % | 19,3 % | – |
| ap4 | Cudy WR3000, 25.12.1, Mesh | 3,7 % | 31,0 % | – |
| ap5 | FRITZ!Repeater 3000, 25.12.6, ath10k-ct | 10,0 % | 58,3 % | 9,7 / 28,0 % |
| ap6 | FRITZ!WLAN Repeater 1750E, 25.12.2, 55 MB RAM, Mesh | 8,4 % | 65,0 % | 7,0 / 22,0 % |
| aP7 | FRITZ!Box 7560, SNAPSHOT | 3,4 % | 31,8 % | – |

Keine RF-Entitäten auf der Anlage – passt zu „überall aus“ (**belegt**).

## 4. Kanalüberschneidung: was man mindestens braucht

### 4.1 Woher der Hinweis kommt (belegt)

- Repair `channel_plan_conflict` (Domain `openwrt_router`, WARNING), angelegt
  2026-12-02 04:05 UTC (`ha_get_overview`).
- Erzeugt von `ChannelPlanMonitor` (`fleet.py:517-601`), nach jedem Poll jedes Routers
  (`__init__.py:624-631`). Erst nach 2 Polls in Folge gemeldet (`fleet.py:70-72`).
- Daten: `ap_interfaces` des normalen Polls (`iwinfo info` je AP-Interface, Kanal,
  Frequenz, `htmode`, `center_chan1`; `api.py:2619-2680`), reduziert auf ein Radio je
  Router und phy (`channel_plan.py:197-249`), verglichen in `analyze`
  (`channel_plan.py:252-293`). **RF ist dafür nicht nötig.** Mit RF an kann ein Paar nur
  zur Info herabgestuft werden, wenn Messungen es als harmlos zeigen (`fleet.py:567-574`,
  `channel_plan.py:306-309`).
- Text: „Zwischen deinen OpenWrt-Routern gibt es {count} Kanalkonflikt(e)“
  (`translations/de.json:779-782`). Die 12 ergeben sich aus den Sensoren
  „Kanalplan-Befunde“ der Router (DFS-Befunde zählen nicht).

### 4.2 Die 12 Konflikte (belegt, aus den Sensorattributen)

| # | Band | Art | Radios |
|---|---|---|---|
| 1 | 2,4 | gleicher Kanal | gateway 1/20 + ap2 1/20 |
| 2 | 2,4 | gleicher Kanal | gateway 1/20 + aP7 1/20 |
| 3 | 2,4 | gleicher Kanal | ap2 1/20 + aP7 1/20 |
| 4 | 2,4 | gleicher Kanal | ap3 6/20 + ap5 6/20 |
| 5 | 2,4 | gleicher Kanal | ap4 11/20 + ap6 11/20 → **Fehlalarm**, siehe unten |
| 6 | 5 | gleicher Kanal | gateway 36/160 + ap5 36/80 |
| 7 | 5 | gleicher Kanal | gateway 36/160 + aP7 36/80 |
| 8 | 5 | gleicher Kanal | ap5 36/80 + aP7 36/80 |
| 9 | 5 | Überlappung | gateway 36/160 + ap3 60/160 (gleicher 160-MHz-Block 36–64) |
| 10 | 5 | Überlappung | ap3 60/160 + ap5 36/80 |
| 11 | 5 | Überlappung | ap3 60/160 + aP7 36/80 |
| 12 | 5 | Überlappung | ap2 100/160 + ap4 116/160 (gleicher Block 100–128) |

Nicht im Konflikt: ap5 zweites 5-GHz-Radio 149/80.

**Fehlalarm Nr. 5 (belegt):** Das Mesh „laden-bh“ läuft auf ap4 und ap6 im 2,4-GHz-Band,
Kanal 11, als Mesh Point auf demselben Radio wie die APs (`wlan_status ap4`, `ap6`; Signal
ap6 −55 dBm). Diese Radios müssen den Kanal teilen. Der Kanalplan erkennt Backhaul-Radios
über `phy_of(<STA-Name>)` (`channel_plan.py:170-172`, `:213-217`). Ohne RF kommt der
Name aus dem UCI-Rückfall und ist der Sektionsname (`api.py:2903-2910`); mit RF wäre es
der Kernelname `mesh-laden`, daraus wird `mesh`. Beides passt nicht zu `phy0`/`phy1`. In
den Sensordaten fehlt das Feld `backhaul` (**belegt**); die Ursache ist aus dem Code
abgeleitet, den tatsächlichen STA-Namen habe ich nicht gesehen.

### 4.3 Reicht das für eine Empfehlung innerhalb der Flotte? Ja, weitgehend.

- **2,4 GHz:** sieben Radios, drei Kanäle (1/6/11). Verteilung heute 3/2/2. Das ergibt
  3 + 1 + 1 = 5 Paare, und das ist rechnerisch das Minimum. Mehr geht nur über Abstand,
  Sendeleistung oder weniger 2,4-GHz-Radios, nicht über die Kanalwahl. Ein Paar (ap4/ap6)
  ist ohnehin durch das Mesh vorgegeben. (Rechnung; **Vorschlag**)
- **5 GHz:** sieben Radios (gateway, ap2, ap3, ap4, ap5 ×2, aP7). Vier davon mit 160 MHz,
  der Block 36–64 trägt vier Radios. Mit 80 MHz gibt es in DE fünf Blöcke (36–48, 52–64,
  100–112, 116–128, 149–161); sieben Radios auf fünf Blöcke ergeben mindestens 2 Paare
  statt heute 7. Gesamt also etwa 7 statt 12 Befunde, davon einer der Mesh-Fehlalarm.
  (Rechnung; **Vorschlag**)
- **Vorsicht dabei (Annahme, nicht gegen die Router geprüft):** 52–64 und 100–128 sind
  DFS-Kanäle mit 60 s CAC; 120–128 ist im ETSI-Raum Wetterradar mit längerer CAC. Ob jedes
  Radio (ath10k auf ap5, aP7 unbekannt) jeden Block kann, zeigt `iwinfo freqlist` – also
  genau die billige Option `wifi_rf_lists_at_start`. 149–161 ist in DE nur mit geringer
  Leistung erlaubt; ap5 nutzt ihn schon.
- **Was ohne Messung fehlt:** Ob sich zwei Radios überhaupt hören. Der Kanalplan nimmt an,
  dass alle Router sich hören. Ein Hinweis ohne Zusatzlast ist das Mesh-Signal; mehr gäbe
  es nur per Scan.
- **Was die Funkanalyse beitragen würde:** die echte Auslastung des eigenen Kanals aus
  `get_status` (billig). Damit kann ein Paar als harmlos herabgestuft werden
  (`rf_conflicts.py:1-15`, braucht Messungen auf **allen** beteiligten Radios). Für einen
  Kanalwechsel-Vorschlag verlangt `rf_recommend` die Kanalliste und eine anhaltend hohe
  gemessene Auslastung (`rf_recommend.py:9-14`). Vergleichsdaten für fremde Kanäle gibt es
  ohne Scan praktisch nicht: Survey liefert auf mt76, ath10k-ct und ath9k nur für den
  Betriebskanal echte Werte (`2026-11-17-wifi-rf.md:191`).
- **Nachbarnetze** (fremde WLANs) gibt es nur mit Scan. Den gibt es heute nicht.

## 5. Vorschläge, nach Aufwand und Nutzen geordnet

| # | Vorschlag | Was sich ändert | Entlastung bzw. Zusatzlast | Risiko | Umfang | Option oder Code |
|---|---|---|---|---|---|---|
| V1 | Konflikte aus vorhandenen Daten bewerten (diese Datei, Abschnitt 4) | nichts am System | null Zusatzlast | keins | – | keins |
| V2 | Stufenweise einschalten: erst ap3, nur `wifi_rf_enabled` + `get_status` + `lists_at_start`, N = 10 | ein Router liefert Auslastung je Radio | +2 Aufrufe je 10 min, 4 einmalig | gering; Rückweg ein Schalter | – | Option (Freigabe des Inhabers nötig) |
| V3 | `assoclist` und `survey` im Dauerbetrieb aus lassen | keine Retry-Raten der Clients, kein Survey | spart den teuren Teil (Abschnitt 2) | keins | – | Option |
| V4 | Mesh-Fehlalarm beheben: STA-Eintrag trägt `phy` (iwinfo) bzw. die UCI-Funkgerät-Zuordnung; Kanalplan nutzt sie | 11 statt 12 Befunde | null | gering; Mesh/Topologie liest `sta_interfaces` mit → Review | `api.py`, `channel_plan.py`, Tests | Code, kleiner PR |
| V5 | Flotten-Kanalvorschlag ohne Zusatzlast: reine Funktion, die das Minimum unvermeidbarer Paare je Band und eine Kanal-/Breitenzuordnung errechnet; im Sensor „Kanalplan-Befunde“ und im Repair-Text | Inhaber sieht „5 von 5 unvermeidbar“ und einen 5-GHz-Vorschlag | null | gering; nur Anzeige, nie automatisch | `channel_plan.py`, `sensor.py`, `strings.json` + Übersetzungen, Tests | Code, kleiner bis mittlerer PR |
| V6 | RF-Runde zeitversetzt starten (z. B. 30 s nach dem Poll statt direkt) | Lastspitze von Poll und Runde getrennt | glättet, spart nichts | gering | `rf_center.py`, Tests | Code, klein |
| V7 | Zusätzlich aussetzen, wenn der 5-min-Wert über einer Schwelle liegt (z. B. 50 %), nicht erst ab 100 % | RF ruht früher | weniger Last in Spitzen | gering | `rf_center.py` (`_paused`), Tests | Code, klein |
| V8 | Eigener, zeitbasierter RF-Takt mit Geräteklasse (schwache Geräte ×2) und flottenweitem Budget (z. B. höchstens ein RF-Aufruf zugleich in der Flotte) | RF unabhängig vom Poll, nie zwei Router zugleich | verteilt Last, deckelt Summe | mittel | `rf_collector.py`, `rf_center.py`, `const.py`, Optionen | Code, größer |
| V9 | Scan nur auf Knopfdruck eines Admins, je Radio, nie auf Uplink-/Mesh-Radios (bei uns ap4 und ap6 im 2,4-GHz-Band), flottenweit nie zwei zugleich, höchstens 1 × je Stunde und Radio; optional nachts zeitversetzt | Nachbarnetze werden sichtbar | Scan nur bei Bedarf | **hoch**: Clients verlieren kurz Verbindung, rpcd bis ~19 s blockiert; neues ACL-Recht | `api.py`, `rf_center.py`, `rf_views.py`, `acl_provisioning.py`, Panel, Tests; Regeln schon in `rf_scan_policy.py` | Code, großer Umbau |
| V10 | Stellvertreter-Scan: ein Router je Bereich scannt für nahe APs | weniger Scans | wenige Router statt alle | wie V9; „nahe“ ist ohne Messung nur geschätzt | wie V9 plus Zuordnung | Code, großer Umbau |
| V11 | Zwischenspeichern | schon vorhanden: Listen nur bei Änderung, Verlauf im Store, Auswertung aus dem Speicher (`rf_collector.py:278-283`, `rf_center.py:960-1010`) | – | – | – | – |

Bewusst nicht vorgeschlagen: automatische Scans bei jedem Poll, `survey` im Dauerbetrieb
auf ap5 (ath10k) und auf ap6.

## 6. Messplan für die echte Anlage (an ap3 ausgeführt, Ergebnis in 6.1)

**Erster Router: ap3.** Begründung: Cudy WR3000 (mt76), sehr geringe Last (Mittel 2,4 %,
Max 19,3 %), kein Mesh und kein STA-Uplink, also kein Wechsel der STA-Erkennung mit Folgen.
ap3 steckt in 4 der 12 Konflikte. Nicht zuerst: gateway (Spitzen bis 116 %, zentrale
Dienste), ap4 und ap6 (Mesh, Abschnitt 1.2), ap5 (ath10k, Survey-Risiko), aP7 (SNAPSHOT,
nicht im Diagnose-Werkzeug). (DECIDED in dieser Analyse)

**Vorher (Ausgangswert):** 7 Tage aus dem Recorder, keine Zusatzmessung nötig.

- `sensor.beispiel_ap3_cpu_last`, `…_cpu_last_5_minuten`, `…_cpu_last_15_minuten` als
  Stundenstatistik (Mittel, Max) über `ha_get_history` mit `source=statistics`.
- Poll-Takt: Abstand der `last_updated` von `…_cpu_last` (60 s normal, 120 s gedrosselt).
- Log: Anzahl „CPU load … reducing poll frequency“ für ap3 (`ha_get_logs`, Suche).
- Router: `router_status ap3` (Load 1/5/15, RAM verfügbar) dreimal am Tag;
  `wlan_clients ap3` (Anzahl Clients); `roaming_ereignisse` bzw. `log_auszug` für
  Abmeldungen und hostapd-/rpcd-Fehler.
- Endgeräte bei Bedarf über den MeshCentral-Konnektor (nur lesen).
- Es gibt **keinen Sensor für die Poll-Dauer** (belegt: keine solche Entität am Gateway,
  kein Feld im Coordinator). Ersatz: Abstand der Aktualisierungen und die RF-Zähler.

**Einschalten (nur mit Freigabe des Inhabers, Änderung ins Änderungsprotokoll):**
ap3 → Optionen: `wifi_rf_enabled`, `wifi_rf_get_status`, `wifi_rf_lists_at_start` an,
`assoclist` und `survey` aus, `wifi_rf_every_n_polls` = 10.

**Während (24 h):** dieselben Werte wie vorher, zusätzlich die RF-Zähler aus dem
Diagnose-Download des Eintrags (Block `wifi_rf`: `rounds`, `reads`, `read_errors`,
`rounds_timed_out`, `polls_paused`; `diagnostics.py:476-504`, `rf_center.py:1245-1275`).

**Abbruch, sofort zurück, wenn eins davon eintritt:**

- eine Drosselungsmeldung für ap3 (im Ausgangswert keine);
- Stundenmittel des 5-min-Werts mehr als 5 Prozentpunkte über dem Ausgangswert;
- `rounds_timed_out` steigt öfter als einmal je Stunde, oder `read_errors` steigt stetig;
- mehr Abmeldungen von Clients als im Ausgangswert oder Beschwerden im Haus;
- RAM verfügbar fällt um mehr als 10 MB.

**Rückweg:** Optionen von ap3 → `wifi_rf_enabled` aus. Wirkt beim nächsten Poll, ohne
Neuladen; die RF-Entitäten werden entfernt (`rf_center.py:703-708`,
`wifi_rf_entities.py:30-33`). Am Router bleibt nichts zurück, denn RF ändert dort nichts.

**Danach, je ein Router pro Tag:** gateway (nur `get_status`, damit die Paare 9 und 6/7
Messungen auf beiden Seiten haben), dann ap5 (ath10k, nur `get_status`), ap2, aP7. ap4 und
ap6 zuletzt und erst, wenn V4 behoben ist. `assoclist` höchstens auf einem Router zum
Vergleich, nie auf ap6.

### 6.1 Ergebnis an ap3 (2026-12-27 17:46 bis 2026-12-28 17:51 UTC)

Eingeschaltet wie oben beschrieben, mit Freigabe des Inhabers. Danach eine Stunde Gegenprobe ohne Funkanalyse.
In der Zeit bekam ap3 auch OpenWrt 25.12.7 (2026-12-27 abends) und auf 5 GHz 80 statt 160 MHz (nachts).

| Zeitraum | Funkanalyse | 5-Minuten-Last, Stundenmittel |
|---|---|---|
| 14 Tage davor | aus | 1,6 bis 2,0 % im Tagesmittel |
| 17:46 bis 11:30 UTC | an | 1,3 bis 5,2 % |
| 12:00 bis 17:00 UTC | an | 14,0 bis 15,9 % |
| 17:51 bis 18:52 UTC (Gegenprobe) | aus | etwa 14 % |

- **Die Grenze von 5 Prozentpunkten wurde überschritten**, deshalb wurde die Funkanalyse wie geplant ausgeschaltet.
- **Sie war nicht die Ursache:** Ohne sie blieb die Last gleich, mit denselben Spitzen etwa alle 8,4 Minuten. Zwei Access
  Points und das Gateway, alle ohne Funkanalyse, stiegen zur selben Zeit. Ein Access Point, dessen WLAN nicht geschaltet wurde,
  blieb gleich. Zwei andere lagen schon Tage vorher ohne Funkanalyse auf 9 bis 12 %.
- **Zusammenhang mit WLAN-Schalten:** Der Anstieg fiel in einen Test, der ein WLAN auf allen betroffenen Routern aus- und
  wieder einschaltete. Morgens sprangen zwei Access Points bei einem ähnlichen Test nach oben, einer nach unten.
- **Deutung der Spitzen (nicht bewiesen):** Linux tastet die Last etwa alle 5,01 s ab. Wacht etwas genau einmal je Sekunde auf,
  trifft die Abtastung es nur alle 501 s = 8,35 Minuten, dann aber mehrmals hintereinander. Die Spitzen
  übertreiben also, das Mittel stimmt. usteer fragt in seiner Vorgabe jede Sekunde alle WLANs ab (`local_sta_update`).
- **Übrige Kriterien:** freier Speicher nicht gesunken, Höchstwert der 1-Minuten-Last 79 % (gedrosselt wird erst über 100 %),
  nicht mehr Wiederverbindungen als vorher. Die Zähler der Funkanalyse beginnen bei jedem Neustart von Home Assistant neu, davon gab
  es an dem Tag viele. Seit dem letzten: eine Runde, kein Lesefehler, keine Zeitüberschreitung, Status „Bereit“.

- **Blick auf ap3 (2026-12-28, 21:25 UTC, eine Minute, nur gelesen, mit Freigabe):** Der Prozessor war zu 10 % beschäftigt, zu
  90 % im Leerlauf. Der Load zeigte in derselben Minute 0,06 auf zwei Kernen, also 3 %. Load und echte Rechenzeit laufen dort
  auseinander. Kein Programm sticht heraus; usteer, hostapd und die WLAN-Treiber standen oben, alle gerundet bei 0 %. Der
  Kernel-Takt passt zu 100 Hz, also zu den 8,35 Minuten. Eine Spitze fiel nicht in die Minute, und einen Vergleich
  mit dem Zustand vor dem WLAN-Schalten gibt es nicht.

- **Vergleich mit der echten Auslastung (2026-12-28 23:25 bis 2026-12-29 09:00 UTC, aus dem Verlauf in Home Assistant):**
  Kleinster, mittlerer und größter Wert von „CPU-Auslastung“, getrennt nach der Höhe von „CPU-Last“ in derselben Abfrage:

  | Router | Zeitraum (UTC) | „CPU-Last“ niedrig | „CPU-Last“ hoch |
  |---|---|---|---|
  | ap3 | 23:25 bis 07:33 | unter 20 %: 7,2 / 8 / 11,4 % (357 Abfragen) | ab 40 %, höchstens 89 %: 7,5 / 8 / 9 % (59 Abfragen) |
  | ap2 | 07:33 bis 09:00 | unter 30 %: 6 / 6,5 / 7,1 % (71 Abfragen) | ab 30 %, höchstens 70 %: 6,2 / 6,6 / 7,1 % (12 Abfragen) |

  In den Schüben arbeitet der Prozessor also nicht mehr als sonst. ap7 hatte seine Schübe nur am 28.12. von etwa 07:40 bis
  22:00 UTC, bevor er einen Wert lieferte; dort gibt es deshalb keinen Vergleich.

**Urteil:** Die Funkanalyse mit `get_status` und Listen, Abstand 10, belastet ap3 nicht messbar. Die Lastschübe an ap3 und ap2
sind ein Messeffekt des Load-Werts und kein Grund, am Router etwas zu ändern. Welcher Prozess im Sekundentakt aufwacht,
ist nicht bewiesen (Vermutung usteer).

## 7. Empfehlung in drei Stufen

1. **Sofort, ohne Code:**
   - Die Konfliktliste nach Abschnitt 4.2 lesen: 1 Fehlalarm, 4 unvermeidbare
     2,4-GHz-Paare, 7 Paare im 5-GHz-Band.
   - Der Inhaber entscheidet, ob er die 160-MHz-Radios (gateway, ap2, ap3, ap4) auf 80 MHz
     stellt. Das ist eine Router-Änderung und braucht seine ausdrückliche Freigabe.
   - RF stufenweise nach Abschnitt 6, beginnend mit ap3, nur billige Quellen.
2. **Kleiner PR:** V4 (Mesh-Fehlalarm), V5 (Flotten-Kanalvorschlag ohne Zusatzlast), dazu
   V6 und V7 (zeitversetzte Runde, früheres Aussetzen). Mesh-Logik ist ein Risikoauslöser:
   Review Pflicht.
3. **Größerer Umbau:** V8 (eigener Takt, Geräteklassen, flottenweites Budget) und erst
   danach V9/V10 (Scan auf Knopfdruck, nie zwei Router zugleich, nie auf Mesh-Radios,
   eigene ACL-Stufe).

## 8. Belegt, bekannt, vermutet, nicht geprüft

- **Belegt (Code):** Abläufe, Takte, Schutzmechanismen, kein Scan, keine SSH-Nutzung durch
  RF, Herkunft des Hinweises, Ursache des Mesh-Fehlalarms im Code.
- **Belegt (Anlage, 2026-12-21):** 12 Konflikte mit Kanälen und Breiten, Repair seit
  2026-12-02, Mesh auf 2,4 GHz Kanal 11 (ap4, ap6), Lastwerte 24 h, Drosselung um 04:54,
  keine RF-Entitäten, Modelle und Versionen.
- **Bekannt (Quellen):** rpcd-iwinfo im Prozess und synchron; hostapd `get_status` ohne
  Treiberaufruf; Survey-Kosten auf ath10k; Scan stört Clients.
- **Annahme:** Aufrufzahlen je 5 min (aus der Code-Struktur gerechnet); DFS-/Regdomain-
  Möglichkeiten je Radio; Wirkung von RF an auf die STA-Erkennung bei Mesh-Routern;
  Sitzungsprüfung je HTTP-Aufruf.
- **Nicht geprüft:** Laufzeit einzelner Aufrufe auf dem Gerät; ob die Flotte HTTPS nutzt;
  ob `rf.survey` als Recht auf den Routern liegt; Hardware/Treiber von aP7; Ursache der
  Last-Spitzen am Gateway; tatsächlicher STA-Name der Mesh-Schnittstelle in HA;
  Interface-Zahlen von gateway, ap2, ap3, ap5, aP7.

## 9. Entscheidungen und offene Fragen

- DECIDED: ap3 als erster Router — geringste Last, kein Mesh, mt76 ohne ath10k-Risiko.
- DECIDED: Dauerbetrieb nur mit `get_status` und Listen, N = 10 — `get_status` kostet den
  Treiber nichts, 10 min reichen für Auslastungstrends.
- DECIDED: Analyse ohne Survey- und Scan-Messung — beides wäre ein Eingriff in die Anlage.
- QUESTION: Sollen die vier 160-MHz-Radios auf 80 MHz? | ja, mit Kanalvorschlag aus V5 /
  nein, so lassen | Empfehlung: ja, aber erst nach V5 und mit `freqlist` je Radio.
- QUESTION: Sollen unvermeidbare 2,4-GHz-Paare den Repair weiter auslösen? | nur Info /
  wie heute Repair | Empfehlung: nur Info (entspricht Frage Q4 im Plan 2026-11-17).
