# Vergleich mit ähnlicher Software (2026-12-27)

Frage: Was können andere Router-Integrationen und Netzwerk-Programme, das hier noch fehlt?
Stand hier: `main` am 2026-12-27 (1.59.14 plus „Unreleased“), am Code geprüft. Angaben über andere
Produkte stammen aus deren Dokumentation, nichts davon wurde ausprobiert. Die Auswahl und Reihenfolge
stehen in [TODO.md](../../TODO.md), Abschnitt „Ideen aus dem Vergleich mit ähnlicher Software“.

## Was die anderen haben

„Doku nennt es nicht“ heißt nicht sicher „gibt es nicht“.

| Funktion | Hier | [UniFi][u] | [FRITZ!Box Tools][f] | [Omada][o] | [MikroTik][m] | Weitere |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Internet je Gerät sperren | fehlt | ja | ja | nicht genannt | nicht genannt | [Fing][fi], auch mit Zeitplan |
| Hinweis auf neue Firmware | gebaut nach dem Vergleich ([Beschreibung](../openwrt-release-check.md)) | ja | ja | ja | ja | [ha-openwrt][h] |
| Firmware installieren | gebaut, gesperrt ([Beschreibung](../firmware-update.md)) | ja | nicht genannt | nicht genannt | ja | [ha-openwrt][h], [OpenWISP][w] (viele auf einmal) |
| Geschwindigkeitstest, Bericht zum Anbieter | fehlt | nicht genannt | nicht genannt | nicht genannt | nicht genannt | [Fing][fi] |
| Gerät aufwecken | fehlt | nicht genannt | Knöpfe genannt | nicht genannt | nicht genannt | [ha-openwrt][h], [HA selbst][wol] |
| WLAN-Gerät neu verbinden | fehlt | ja | nicht genannt | ja | nicht genannt | |
| Portfreigaben | nur Änderungen (Config Manager) | Schalter | Schalter, nur für den HA-Rechner | nicht genannt | nicht genannt | [MikroTik Router (HACS)][mh]: NAT-Regeln |
| VPN | fehlt | nicht genannt | nicht genannt | Schalter | nicht genannt | [OpenWISP][w]: WireGuard einrichten |
| Strom je Switch-Port (PoE) | fehlt, Switch nur lesend | ja | nicht genannt | ja | ja | |
| Anwendungen sperren (DPI) | fehlt | ja | nicht genannt | nicht genannt | nicht genannt | |

Die Angaben zu ha-openwrt und MikroTik Router (HACS) kommen nur aus Suchergebnissen über deren
README, nicht aus der README selbst.

## Was hier schon da ist

Zeitreise, Kanalplan, Topologie, Konfigurationsvergleich und Vorfälle mit Ursachen
gibt es hier auch. Ubiquiti hat Ähnliches 2026 in [UniFi Network 10.2][u102] und [10.6][u106] ausgebaut.

## Technische Grundlagen für die ersten drei

- **Firmware-Hinweis:** <https://downloads.openwrt.org/.versions.json> nennt `stable_version` und
  `oldstable_version` (abgerufen: 25.12.7 und 24.10.8). Die eigene Version liefert `system board`
  bereits. Der Abruf braucht keine Angaben über den Router. Eine neue Version heißt noch nicht, dass
  es ein Abbild für genau dieses Gerät gibt.
- **Internet-Protokoll:** Ausfälle (`wan_down` in `net_rules.py`), Antwortzeit und Verlust (30 Tage
  Tageswerte in `diag_stats.py`) sind da, aber nicht zusammengefasst. Antwortzeit und Verlust gibt es
  nur mit eingeschalteter Netzwerkdiagnose. Tempo misst die HA-Integration
  [Speedtest.net][sp] von Home Assistant aus; ein eigener Test auf dem Router ist nicht nötig.
- **Internet-Pause:** OpenWrt beschreibt dafür eine [Firewall-Regel mit MAC und REJECT][pc]. Offene
  Punkte: laufende Verbindungen enden nicht von selbst ([Forum][est]), Verhalten mit Flow-Offloading
  ist ungeklärt, private MAC-Adressen können wechseln, und die Integration darf die Firewall heute
  nicht ändern (`acl_provisioning.py`: `uci` nur `get`).

## Bewusst nicht vorgeschlagen (Stand des Vergleichs)

- **Firmware aus Home Assistant installieren,** auch für viele Router auf einmal: Ein Fehler kann einen
  Router unbrauchbar machen. Erst der Hinweis, später neu entscheiden. Noch am 2026-12-27 vom Nutzer
  gewünscht und [gesperrt gebaut](../firmware-update.md).
- **PoE schalten:** Der Switch wird mit Absicht nur gelesen.
- **Anwendungen sperren (DPI), Gäste-Portal mit Bezahlung:** viel Aufwand, für zu Hause wenig Nutzen.
- **Werbeblocker steuern:** Für AdGuard Home gibt es eine [eigene HA-Integration][ag].

[u]: https://www.home-assistant.io/integrations/unifi
[f]: https://www.home-assistant.io/integrations/fritz/
[o]: https://www.home-assistant.io/integrations/tplink_omada
[m]: https://www.home-assistant.io/integrations/mikrotik
[mh]: https://github.com/tomaae/homeassistant-mikrotik_router
[h]: https://github.com/FaserF/ha-openwrt
[fi]: https://www.fing.com/
[w]: https://openwisp.org/features/
[wol]: https://www.home-assistant.io/integrations/wake_on_lan/
[u102]: https://blog.ui.com/article/introducing-unifi-network-10-2
[u106]: https://blog.ui.com/article/introducing-unifi-network-10-6
[sp]: https://www.home-assistant.io/integrations/speedtestdotnet/
[pc]: https://openwrt.org/docs/guide-user/firewall/fw3_configurations/fw3_parent_controls
[est]: https://forum.archive.openwrt.org/viewtopic.php?id=65807
[ag]: https://www.home-assistant.io/integrations/adguard/
