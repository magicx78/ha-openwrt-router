# VPN-Status (WireGuard)

Das Panel zeigt, ob ein WireGuard-Tunnel auf einem Router läuft und wer verbunden ist, dazu den Zustand von
DuckDNS oder einem anderen DynDNS-Dienst. Diese Seite beschreibt das **Lesen**. Ein- und Ausschalten, Sensoren und
Automationen: [remote-access.md](remote-access.md).

| | Einfach | Experte |
|---|---|---|
| Wo | Karten „VPN“ und „DynDNS“, nur wenn ein Router das hat | „Enterprise“ → „VPN & DynDNS“ |
| Zeigt | läuft oder nicht, wer verbunden ist | je Gegenstelle: Zustand, letzter Handshake, Datenmengen |
| Nur für Administratoren | Knöpfe | Knöpfe, Internet-Name und gemeldete Adresse, Endpunkt, erlaubte Netze, Keepalive, Port, Anfang des öffentlichen Schlüssels |

## Voraussetzung

- Auf dem Router ist das Paket **`luci-proto-wireguard`** installiert (unter OpenWrt 22.03 und älter
  zusätzlich `luci-app-wireguard`). Es ist da, wenn der Tunnel in LuCI eingerichtet wurde.
- Der Zugang von Home Assistant darf `luci.wireguard getWgInstances` lesen. Der Login `root` darf das von
  selbst. Ein eigener, eingeschränkter Login braucht dieses eine Leserecht zusätzlich in seiner rpcd-Rechtedatei:

  ```json
  "read": { "ubus": { "luci.wireguard": ["getWgInstances"] } }
  ```

  Danach rpcd neu starten und die Integration neu laden. Die Rechte-Datei der Integration ist unverändert;
  dieses Update schreibt deswegen nichts auf einen Router.

Fehlt eines davon, steht im Panel der Grund. Läuft oder nicht zeigt es trotzdem.

## Was „verbunden“ heißt

- **Verbunden:** letzter Handshake vor höchstens 3 Minuten. So lange gilt eine WireGuard-Sitzung.
- **Nicht verbunden:** länger her, oder noch nie seit dem Start des Tunnels. Das ist meist kein Fehler: Ein
  Handy meldet sich nur, wenn es das VPN benutzt. Der Router kann das nicht von einer Störung unterscheiden,
  deshalb meldet das Panel daraus kein Problem.
- **Unbekannt:** Der Router antwortet nicht oder nennt keinen brauchbaren Zeitpunkt.

Die Mengen zählt der Router seit dem Start des Tunnels, aus seiner Sicht: „Empfangen“ kam von der Gegenstelle.
Namen kommen aus der Beschreibung der Gegenstelle in LuCI; ohne Beschreibung steht „Ohne Namen“.

**Erlaubte Netze:** Der Router nennt sie in dieser Antwort erst, wenn sich die Gegenstelle einmal verbunden hat. Bis dahin
stehen dort die eingetragenen, sobald Home Assistant die Zugänge per SSH gelesen hat ([remote-access.md](remote-access.md)).

## Schlüssel und Datenschutz

- **Private und geteilte Schlüssel werden nie gelesen.** Der Router lässt sie in dieser Antwort selbst weg.
  Die Integration liest für den VPN-Status weder `uci network` noch `wg show dump` und hat dafür keinen
  SSH-Ersatzweg, weil die Schlüssel dort stehen.
- Aus der Antwort werden nur bekannte Felder übernommen. Vom öffentlichen Schlüssel bleiben die ersten
  8 Zeichen, damit sich Gegenstellen ohne Namen unterscheiden lassen.
- Adressen und Netze gehen nur an Administratoren, auch wenn andere Benutzer das Panel sehen dürfen.
- Wer verbunden ist, wird nicht gespeichert; dafür gibt es keine Entität und keinen Verlauf.

## Abfrage

`GET /api/openwrt_topology/vpn`, Code: `vpn_status.py`, Panel: `frontend/topology/src/vpn/`. Gefragt wird
nur, solange jemand das Panel offen hat, nur Router mit einer WireGuard-Schnittstelle in der letzten
Abfrage, und höchstens alle 20 Sekunden, egal wie viele zusehen. Die Namen der Zugänge für die einzelnen Schalter liest
Home Assistant getrennt davon alle 10 Minuten ([remote-access.md](remote-access.md)).

`status` je Tunnel: `ok`, `missing` (Paket fehlt), `denied` (Recht fehlt), `unreachable`, `failed`.

## Grenzen

- Nur WireGuard. OpenVPN, IPsec oder Tailscale erscheinen nicht.
- Weicht die Uhr des Routers um mehr als etwa 7 Minuten ab, kann der Zeitpunkt falsch oder unbekannt sein.
- Kommen die Schnittstellen eines Routers nur über SSH, ist nicht erkennbar, ob er WireGuard hat. Das steht
  dann im Tab.

Beispieldaten: `npm run dev`, dann `/?vpnmock` oder `/?vpnmock=down` (weitere: `off`, `ddns`, `ddnsproblem`, `ddnswrong`, `ddnsone`, `timed`, `idle`, `two`, `missing`,
`denied`, `unreachable`, `none`).
