# Anwesenheit von Geräten am Netzwerkkabel

WLAN-Geräte bekommen von selbst einen Geräte-Tracker. Für Geräte am Kabel, zum Beispiel Fernseher, PC
oder NAS, wählst du aus, welche einen bekommen. Ohne Auswahl entsteht keine neue Entität.

## Einrichten

1. **Einstellungen → Geräte & Dienste → OpenWrt Router**, beim Hauptrouter auf das Zahnrad.
2. Ganz unten bei „Anwesenheit von Kabelgeräten verfolgen“ die Geräte wählen und speichern.
3. Mit der nächsten Abfrage, meist innerhalb einer Minute, ist der Tracker da.

Fehlt ein Gerät in der Liste, schalte es ein und öffne die Seite neu, oder tippe seine MAC-Adresse ein.
Die Liste enthält die Kabelgeräte aller Router. Nicht darin stehen die Router selbst, Geräte mit
WLAN-Tracker und Geräte, die schon bei einem anderen Router gewählt sind. Nimmst du ein Gerät aus der
Auswahl, wird sein Tracker samt eigenem Namen gelöscht.

| Option | Bedeutung | Vorgabe |
|---|---|---|
| `wired_presence_devices` | gewählte Geräte (MAC-Adressen) | keine |
| `wired_presence_away_minutes` | Minuten ohne Lebenszeichen bis „abwesend“, 5 bis 120 | 10 |

## Was der Tracker zeigt

- `home`: Ein Router sieht das Gerät an einer Buchse, oder als WLAN-Gerät mit derselben MAC-Adresse.
- `not_home`: Seit der eingestellten Zeit sieht es kein Router mehr.
- `unavailable`: Kein Router antwortet, oder keiner meldet auch nur ein Gerät an seinen Buchsen. Dann ist
  die Tabelle wahrscheinlich nicht lesbar, und „abwesend“ wäre geraten.

Attribute: `connection_type` (`wired` oder `wireless`), `connected_router`, `port`, `ip_address`,
`random_mac`, `vendor` (Hersteller, falls
bekannt). Sehen mehrere Router das Gerät, zählt die Buchse mit den wenigsten Geräten dahinter.

## Grenzen

- **Quelle ist die Tabelle der Netzwerk-Bridge `br-lan`,** die jede Abfrage ohnehin liest. Der Router
  vergisst ein stilles Gerät nach etwa 5 Minuten, beim Ziehen des Kabels an seiner eigenen Buchse sofort.
  Bis „abwesend“ vergehen also die eingestellte Zeit und bis zu etwa 5 Minuten dazu.
- **Stille Geräte:** Wer im Standby länger nichts sendet, gilt als abwesend. Für Drucker und Ähnliches
  eine längere Zeit wählen. Viele Fernseher und PCs bleiben umgekehrt auch ausgeschaltet im Netz sichtbar.
- **Fremde Access Points:** WLAN-Geräte hinter einem Access Point, der nicht in dieser Integration ist,
  sehen für den Router wie Kabelgeräte aus und stehen mit in der Liste.
- Geräte in einer anderen Bridge als `br-lan` erscheinen nicht.
- DHCP-Leases und ARP-Tabelle liefern nur Name und Adresse. Sie behalten auch Geräte, die längst weg sind.
- Das Ereignis `openwrt_router_new_device_event` gibt es weiter nur für WLAN-Geräte.
