# Schwache WLAN-Signale im Panel – lesende Klärung (2026-12-21, ca. 17:05–17:20 UTC)

Anlass: Das Panel zeigte unter „Alarme“ 4 Warnungen „Schwaches Signal“ und 7 „Client mit Warnung“.
Geprüft wurde nur lesend:
- openwrt-diagnose (`wlan_clients`, `wlan_status`, `wlan_einstellungen`, `roaming_ereignisse`, `dhcp_leases`) auf gateway, ap2 (= aPclient1), ap3, ap4, ap5 und ap6
- HA (device_tracker-Zustände und -Verlauf)
- Integrationscode im Worktree

Nicht genutzt: Scan, Ping, SSH, Browser, aP7-Diagnose (aP7 kennt openwrt-diagnose nicht).

Datenschutz: In dieser Datei stehen keine IPs, keine SSIDs, keine MACs (auch keine Endungen oder Pseudonyme) und keine Gerätenamen. Endgeräte stehen nur als Typ da, Standorte nur als Geschoss.
Die WLANs heißen hier: Haupt-WLAN (mit 11r/k/v), IoT-WLAN, Zweit-WLAN (ohne 11r/k/v), Gast-WLAN.

## Kurzfassung

1. **Das Altgerät, das im Panel unter seinem DHCP-Hostnamen (nur ein Schnittstellenname) erscheint, ist ein echtes Endgerät und keine Funkstrecke der Infrastruktur.**
   - Belegt:
     - Der Name ist der DHCP-Hostname eines Clients (Lease auf dem Gateway).
     - Das Gerät ist ein gewöhnlicher Client im Haupt-WLAN auf 2,4 GHz am **ap2 (aPclient1, UG)**, Radio phy0, Kanal 1. Signal −81 dBm, SNR 11 dB, ohne mesh-Kennung.
     - Es ist seit **21 Tagen** ununterbrochen verbunden.
   - Es gehört zu keinem eigenen Router:
     - Alle bekannten APs hängen per Kabel, ap6 zusätzlich per Mesh mit eigener mesh-Schnittstelle.
     - aP7 läuft erst seit 14 d 19 h. Eine Uplink-Station von aP7 hätte sich beim Neustart neu verbunden.
   - Hinter dem Gerät hängt also nichts von der eigenen Infrastruktur.
2. **Die Zuordnung „am Gateway“ stimmt für die vier genannten Geräte.** Das sind die Enthärtungsanlage, die Funk-Steckdose, die Solar-DTU und die Privat-MAC.
   - Alle vier sind laut Router-Sicht tatsächlich am Gateway eingebucht.
   - Das Panel zeigt den AP, der den Client in seiner WLAN-Liste meldet, nicht den DHCP-Server (Code siehe Abschnitt 3).
   - Der TV-Stick ist am aP3 und das Altgerät am ap2. Was das Panel für diese beiden anzeigt, ist nicht prüfbar (kein Browser). Laut Code wären es aP3 bzw. aPclient1.
3. **Hauptbefund:** usteer hat heute zwei feststehende Geräte von ihrem gewohnten AP **getrennt**, und beide sind danach bei einem **schlechteren** AP gelandet:
   - Enthärtungsanlage: ap2 → Gateway (jetzt −88 dBm, SNR −2 dB)
   - TV-Stick: aP4 → aP3 (jetzt −83 dBm)

## 1. Je Gerät: wo es wirklich eingebucht ist (Router-Sicht, ca. 17:05 UTC)

Zugeordnet wurde über die Pseudonyme der Diagnose (auf allen Routern gleich) und die Namen in den DHCP-Leases des Gateways. Beides steht hier nicht.

| Gerät (Typ) | AP (wirklich) | Band / Kanal | Netz | Signal / SNR | Rate rx/tx | tx-Wiederholungen | verbunden seit |
|---|---|---|---|---|---|---|---|
| Enthärtungsanlage | **Gateway** (OG) | 2,4 GHz / 1 | Zweit-WLAN | **−88 dBm / −2 dB** | 6 / 19,5 Mbit | 44,7 % (3,4 × Median) | ≈ 14:51 UTC heute |
| Privat-MAC (mobiles Gerät) | **Gateway** | 5 GHz / 36 | Haupt-WLAN | −76 dBm / 15 dB (Panel/HA vorher −89/−90) | 234 / 351 Mbit | 31,6 % | ≈ 16:43 UTC |
| Altgerät (Typ unbekannt, Altstandard ohne 11n) | **ap2 / aPclient1** (UG) | 2,4 GHz / 1 | Haupt-WLAN | **−81 dBm / 11 dB** | 5,5 / 24 Mbit | 43,2 % (3,3 × Median) | 21 Tage |
| TV-Stick | **aP3** (OG) | 2,4 GHz / 6 | Gast-WLAN | **−83 dBm / 8 dB** | 13 / 26 Mbit | 81,3 % (6,3 × Median) | 16:52 UTC heute |
| Funk-Steckdose | Gateway | 2,4 GHz / 1 | IoT-WLAN | −78 dBm / 9 dB | 24 / 54 Mbit | 35,1 % (2,7 × Median) | 15 Tage |
| Solar-DTU | Gateway | 2,4 GHz / 1 | IoT-WLAN | −79 dBm / 8 dB | 26 / 6 Mbit | 44,9 % (3,4 × Median) | 20,8 Tage |

Weitere Clients unter −70 dBm (vermutlich der Rest der „7 Clients mit Warnung“; die Liste im Panel war nicht einsehbar):
- ein Gast-Gerät am Gateway mit −71 dBm (tx-Wiederholungen 110 %)
- der BLE-Lagersensor am ap2 mit −73 dBm (heute 7× von usteer getrennt)

## 2. Verlauf und Stabilität

- **Enthärtungsanlage** (belegt aus HA-Verlauf und dem ap2-Log):
  - Die ganze Woche war sie am ap2 eingebucht, im selben Zweit-WLAN, Kanal 1.
  - Neue Verbindungen gab es am 14.12. 04:30, 16.12. 05:49, 20.12. 13:06 und 21.12. ≈ 14:51 UTC (am Gateway). Am 14.12. waren es 6 Anmeldungen und 3 Neuverbindungen in 24 h.
  - ap2-Log (20.12. 19:12 – 21.12. 15:49 UTC): 3 Verbindungen und 4 Trennungen, davon 2 aktive Rauswürfe (local deauth) und 1 usteer-Trennung, zuletzt 14:55:46 UTC.
  - Danach hat sie sich am Gateway mit −88 dBm eingebucht.
  - **Das Gerät hat also nicht gewandert. usteer hat es wegen zu schwachem Signal (Schwelle −78 dBm) vom ap2 getrennt, und es hat das noch schwächere Gateway genommen.**
- **TV-Stick** (belegt):
  - Heute ab 14:41 UTC war er am aP4, Gast-WLAN.
  - aP4-Log: 1 usteer-Trennung um 16:51:58 UTC.
  - Ab 16:52 UTC ist er am aP3 mit −83 dBm. aP3 hat kein usteer, dort wird er nicht weitergeschoben.
- **Privat-MAC** (belegt):
  - Von 15:53 bis ≈ 16:25 UTC war sie am aP5 (5 GHz), dann kurz offline, ab 16:55 UTC am Gateway (5 GHz).
  - Das Signal schwankt zwischen −76 und −90 dBm.
  - Es ist ein mobiles Gerät mit zufälliger MAC; die Schwankung kommt vom Bewegen.
- **Altgerät, Funk-Steckdose, Solar-DTU** (belegt): 21, 15 und 20,8 Tage ohne Unterbrechung verbunden.
  - Die Verbindungen sind stabil, aber mit vielen Wiederholungen.
  - Das Altgerät liegt unter der usteer-Schwelle von ap2 (−78 dBm) und wurde trotzdem nicht getrennt. Den Grund kann man lesend nicht sehen.
- **Signalverlauf über 24 h und 7 Tage: nicht prüfbar.** Die HA-Verlaufszeilen der device_tracker enthalten kein `signal`-Attribut. Es wird nur im aktuellen Zustand geführt.

## 3. Woher das Panel Zuordnung und Namen nimmt (Code)

- **AP-Zuordnung:**
  - Jeder Router meldet seine eigenen WLAN-Clients mit `ap_mac = router_id` (`topology_diagnostic.py:539` und `:565`).
  - Meldet mehr als ein Router denselben Client, gewinnt die frische Meldung mit dem stärkeren Signal (`topology_mesh.py:1366–1397`, `_deduplicate_clients`; Knoten in `topology_mesh.py:2192–2228`).
  - Im Frontend gilt `apId = attr.ap_mac ?? gwNode.id` (`frontend/topology/src/api.ts:926`). Der AP-Name in der Warnliste ist `apNames.get(c.apId) ?? c.apId` (`components/AlertsView.tsx:163–170`).
  - Die Zuordnung ist also der **AP, der den Client wirklich in seiner WLAN-Liste meldet**, nicht der DHCP-Server.
  - Das Gateway steht dort nur, wenn es den Client selbst meldet oder wenn `ap_mac` fehlt. Der zweite Fall trat bei den geprüften Geräten nicht auf.
- **Name:** `clientDisplayName` (`frontend/topology/src/utils/clientName.ts:58–66`) wählt in dieser Reihenfolge:
  1. HA-Name (vom Nutzer oder Gerät)
  2. Hostname der Router-Daten (DHCP)
  3. Hersteller + MAC-Ende
  4. „Privat-MAC + Ende“
  5. MAC

  Der Name des Altgeräts ist Stufe 2, der DHCP-Hostname. Die Privat-MAC erscheint nach Stufe 4 („Privat-MAC“ + Ende).
- **Schwellen:**
  - Warnung „Client mit Warnung“ ab < −70 dBm (`api.ts:431–435`)
  - Alarm „Schwaches Signal“ ab < −80 dBm (`useAlerts.ts:20` und `:146–157`)
- **Nebenbefund HA (nicht Panel):** Der device_tracker des TV-Sticks heißt „sECUREaP-gATEWAy …“ (Gateway-Präfix), obwohl `connected_ap` aP3 ist (vorher aP4). Bei der Enthärtungsanlage ist der Name mit dem AP-Wechsel mitgegangen (aPclient1 → Gateway), beim TV-Stick nicht. Die Ursache wurde nicht untersucht.

## 4. Sieht ein anderer AP das Gerät besser?

Einen Scan gab es nicht. Andere APs sehen nur eingebuchte Clients, die Aussagen hier sind also begrenzt.

- **Enthärtungsanlage – Vermutung mit starkem Hinweis:**
  - Bis heute war sie die ganze Woche am ap2, der im selben Geschoss steht wie eine Enthärtungsanlage meist (UG).
  - Dort hat usteer sie getrennt; das Signal lag also auch am ap2 unter −78 dBm.
  - Der genaue Wert am ap2 ist nicht prüfbar, weil es keinen Verlauf gibt. Er war aber besser als heute am Gateway, sonst hätte sie das Gateway schon früher gewählt.
- **TV-Stick – Vermutung:** Am aP4 war er vor dem Rauswurf ebenfalls unter −78 dBm. Am aP3 ist er mit −83 dBm schlechter. Den Wert am aP4 kann man lesend nicht sehen.
- **Privat-MAC:** Als mobiles Gerät sucht sie sich den AP selbst und nutzt dabei 802.11k.
- **Altgerät, Funk-Steckdose, Solar-DTU:** Seit Wochen gibt es keine Einbuchung an einem anderen AP. Ob ein anderer AP sie besser sähe, ist nicht prüfbar.

## 5. Einordnung je Gerät

| Gerät | Einordnung | Belegt / Vermutung |
|---|---|---|
| Enthärtungsanlage | **falscher AP** (von usteer weggeschoben, ap2 war besser), dazu Randlage auch am ap2 | Wechsel und Rauswurf belegt; „ap2 besser“ Vermutung mit starkem Hinweis |
| TV-Stick | **falscher AP** (von usteer vom aP4 weggeschoben), Gast-WLAN nur 2,4 GHz | Wechsel belegt; „aP4 besser“ Vermutung |
| Privat-MAC | mobiles Gerät, kurze Randlage beim Herumtragen; kein Handlungsbedarf | belegt |
| Altgerät | **2,4-GHz-Altgerät mit schwacher Antenne / Randlage** am ap2; keine Infrastruktur | Endgerät belegt; Gerätetyp unbekannt |
| Funk-Steckdose | 2,4-GHz-IoT-Gerät in Randlage am Gateway | Signal belegt; ob ein näherer AP existiert, ist nicht prüfbar |
| Solar-DTU | 2,4-GHz-IoT-Gerät in Randlage am Gateway, sendet nur 6 Mbit | Signal belegt; ob ein näherer AP existiert, ist nicht prüfbar |

## 6. Heutige Roaming-Einstellungen (lesend)

- **11r/k/v** ist nur im Haupt-WLAN eingeschaltet (Gateway 5 GHz, ap2 2,4 + 5 GHz, aP3 5 GHz).
  Im IoT-, Zweit- und Gast-WLAN sind 11r/k/v aus. Clients dort kann usteer nicht per BTM bitten, nur trennen.
- **usteer** läuft auf gateway, ap2, ap4 und ap5, nicht auf ap3 und ap6. Die Schwellen sind überall gleich:
  roam_scan_snr −75 dBm, roam_trigger_snr −78 dBm, signal_diff_threshold 8, min_snr aus, load_kick aus.
- `disassoc_low_ack` ist im Gast- und Zweit-WLAN an, im IoT-WLAN aus.

## 7. Vorschläge (nur Vorschläge, nichts ausgeführt)

1. **usteer-Trennung für feststehende Geräte entschärfen.**
   Heute hat usteer zwei Geräte vom besseren auf einen schlechteren AP geschoben.
   - Möglichkeiten: in den WLANs ohne 11v (Zweit-WLAN, Gast-WLAN, IoT-WLAN) keine harte Trennung über roam_trigger, oder eine tiefere Schwelle (z. B. −85 dBm).
   - Alternative: 11k/v auch dort einschalten, damit usteer erst bittet statt trennt.
   - Wirkung und genaue Werte sind ungeprüft und müssten erst getestet werden.
2. **Die Enthärtungsanlage fest an den AP im UG binden oder ihren Empfang verbessern.**
   - Möglichkeiten: Standort oder Antenne, LAN-Anschluss falls vorhanden, oder ein WLAN, das nur der ap2 ausstrahlt.
   - Auch am ap2 lag sie unter −78 dBm. Auf Dauer hilft nur ein besserer Empfang am Gerät oder ein AP näher am Gerät.
3. **Das Altgerät identifizieren.**
   - Es ist ein Altgerät ohne 11n mit 5,5 Mbit und vielen Wiederholungen. Es verbraucht auf Kanal 1 des ap2 überproportional viel Sendezeit (Vermutung).
   - Vorschlag: Hersteller über die MAC-Kennung nachschlagen, dann das Gerät verlegen, ersetzen oder per Kabel anbinden.
4. Für Funk-Steckdose und Solar-DTU prüfen, ob ein AP näher an ihrem Standort liegt als das Gateway.
   Falls nicht: der Steckdose eine externe Antenne geben, die DTU anders platzieren oder per LAN anbinden.
5. Panel (Produktidee, nicht dringend): Bei mobilen Geräten mit zufälliger MAC hilft eine kurze Glättung gegen Fehlalarme. Im Alarm könnte zusätzlich der AP stehen.

## 8. Nicht prüfbar

- Signalverlauf über 24 h und 7 Tage: Das `signal`-Attribut steht nicht im HA-Verlauf.
- Ob ein anderer AP ein Gerät besser sähe: Dafür bräuchte es einen Scan, und der war nicht erlaubt.
- Panel-Ansicht der 7 „Clients mit Warnung“ im Wortlaut: kein Browser erlaubt.
- aP7: openwrt-diagnose kennt ihn nicht. In HA hängt keines der geprüften Geräte an aP7.
- Typ und Hersteller des Altgeräts. MeshCentral wurde nicht abgefragt, weil ein solches Gerät dort sehr wahrscheinlich nicht geführt wird.
- Die Roaming-Logs des Gateways waren leer (Log-Fenster).

## Anhang: das Altgerät am ap2

- **Hersteller: lokal nicht bestimmbar.** Die MAC ist global vergeben (kein Zufalls-/Privat-MAC), der Herstellerteil steht aber in keiner lokalen Liste: weder in `oui.py` noch in der Frontend-Tabelle, noch in der IEEE-Liste unter /usr/share/ieee-data bzw. /var/lib/ieee-data (Stand 08/2022). Wahrscheinlich ist der Präfix erst nach 2022 vergeben worden (Schluss, nicht belegt).
- **Wahrscheinlicher Typ (Vermutung, geringe Sicherheit):** ein eingebettetes IoT-/Linux-Gerät, z. B. ein Funkmodul in einem Haushalts- oder Steuergerät. Gründe: Hostname ist nur der Schnittstellenname, nur 802.11b/g ohne 11n, kein 802.11k/v, wenig Verkehr, 21 Tage ohne Unterbrechung verbunden.
- **In Home Assistant** kennt nur `openwrt_router` das Gerät (Device Tracker), keine andere Integration.
- **Endgültig klären:** MAC mit Typschild oder Hersteller-App der in Frage kommenden Geräte in Reichweite von ap2 vergleichen; oder das Gerät kurz stromlos machen und sehen, welcher Client verschwindet; oder eine aktuelle IEEE-OUI-Liste selbst offline nachschlagen.
