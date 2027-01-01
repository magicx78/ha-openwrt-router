# Ein neues Handy oder einen Laptop ins VPN holen

Hat dein Router schon ein WireGuard-VPN, legt Home Assistant für ein neues Gerät den Zugang an und zeigt ihn als QR-Code.
Das Handy scannt ihn mit der App „WireGuard“ und ist fertig. Ein ganz neues VPN richtet Home Assistant nicht ein.

## So geht es

1. „Einstellungen“ → „Geräte & Dienste“ → „OpenWrt Router“ → beim Router mit dem VPN „Konfigurieren“ → „Neue Geräte ins
   VPN holen“ einschalten (`vpn_add_devices`, ab Werk aus).
2. Im Panel auf der Karte „VPN“ (oder in „Experte“ unter „VPN & DynDNS“) „Neues Handy oder Laptop ins VPN holen“ öffnen.
3. Einen Namen eintragen und den Internet-Namen deines Anschlusses prüfen. Ein DuckDNS-Name des Routers steht schon da.
   Hat dein Anschluss außen einen anderen Port, hänge ihn an: `meinname.duckdns.org:51821`.
4. „QR-Code erstellen“ und mit der App scannen. Für einen Laptop „Als Datei speichern“ und die Datei in WireGuard öffnen.
5. Am Handy das WLAN ausschalten und verbinden. Nach etwa einer Minute steht es auf der Karte als verbunden.

„Alles über zu Hause leiten“ schickt auch das Surfen durch dein VPN. Ohne Haken geht nur, was nach Hause will, durch den
Tunnel: das Netz „lan“ des Routers und das VPN selbst.

## Sicherheit

- **Der QR-Code ist ein Schlüssel zu deinem Netz.** Zeige ihn niemandem und mache kein Foto davon.
- Er erscheint **nur einmal** und verschwindet mit „Fertig“, nach 10 Minuten oder beim Verlassen der Seite. Verpasst?
  Das Gerät entfernen und neu anlegen.
- Den privaten Schlüssel des Geräts erzeugt Home Assistant. Er steht nur in dieser einen Antwort: nicht gespeichert, nicht
  im Log, nicht im Audit-Log und nie auf dem Router. Der Router bekommt nur den öffentlichen.
- Rufst du Home Assistant ohne `https` auf, geht auch der QR-Code unverschlüsselt durch dein Heimnetz. Lege Geräte am
  besten zu Hause am eigenen Netz an.
- Anlegen und entfernen dürfen nur Administratoren. Jeder Vorgang steht im Audit-Log, ohne Namen und Schlüssel.
- **Handy verloren?** Unter „Hier angelegt“ auf „Entfernen“. Es ist sofort ausgesperrt. Das geht auch, wenn die Option
  wieder aus ist. Geräte, die du in LuCI angelegt hast, entfernst du dort.

## Was am Router geschieht

Alles über SSH mit denselben Zugangsdaten; ohne SSH geht es nicht. Die Rechte-Datei bleibt unverändert.

| Schritt | Befehl |
|---|---|
| Lesen | `wg show`: öffentlicher Schlüssel, Port und vergebene Adressen. Der private Schlüssel des Routers wird nie gelesen |
| Anlegen | ein neuer Abschnitt `ha_vpn_…` in `/etc/config/network`, `uci commit network`, `wg set … peer …` |
| Entfernen | genau dieser Abschnitt wird gelöscht, dazu `wg set … peer … remove` |

Der Tunnel startet dabei nicht neu, wer verbunden ist, bleibt verbunden. Liegen fremde, nicht gespeicherte
Netzwerk-Änderungen auf dem Router, bricht Home Assistant ab. Die Adresse ist die erste freie im Netz des Tunnels.

Den Eintrag in der eigenen Liste speichert Home Assistant, bevor der Router das Gerät bekommt. Home Assistant liest
die Datei danach noch einmal. Steht der Eintrag nicht wirklich darin (Speicher voll, auf jeder Home-Assistant-Version), wird
nichts angelegt, kein Schlüssel verlässt Home Assistant, und das Panel sagt, dass es gerade nicht speichern kann. Ein Schreibfehler nach dem Entfernen ändert die Meldung nicht: Das Gerät ist vom Router weg.

**Rückweg:** „Entfernen“ im Panel, oder in LuCI unter „Netzwerk“ → „Schnittstellen“ → Tunnel → „Peers“.

## Grenzen

- Nur IPv4 im Tunnel. Mit „Alles über zu Hause leiten“ ist IPv6 am Gerät blockiert, solange das VPN an ist.
- Der Tunnel braucht ein eigenes Netz zwischen /16 und /30. Führt er nach draußen (VPN-Anbieter), lehnt Home Assistant ab.
- Ob der Port von außen erreichbar ist, prüft Home Assistant nicht. Steht noch ein Router davor (FRITZ!Box), muss er den
  Port weiterleiten. Was das Gerät im Netz darf, entscheidet wie bisher die Firewall des Routers.
- Kein zusätzlicher geteilter Schlüssel (Preshared Key).

Geprüft mit simulierten Routern, im Test-Home-Assistant und auf OpenWrt 25.12.7 in einer virtuellen Maschine
(`scripts/openwrt_vm_remote_test.py`), noch nicht an einem echten Router.

Code: `vpn_devices.py`, Befehle in `remote_shell.py`, Panel: `frontend/topology/src/vpn/VpnDevices.tsx`.
