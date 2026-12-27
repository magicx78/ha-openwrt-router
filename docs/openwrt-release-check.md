# Hinweis auf neue OpenWrt-Versionen

Zeigt je Router, ob seine OpenWrt-Version veraltet ist. **Nur Anzeige:** Die Integration installiert keine
Firmware, und am Router wird nichts zusätzlich abgefragt (Version und Gerät kommen aus `system board`, das
ohnehin gelesen wird).

## Wo es steht

- **Update-Entität „OpenWrt-Version“** am Gerät des Routers: „an“ heißt, es gibt eine neuere Version. Ohne
  Installieren-Funktion führt Home Assistant sie nicht in der Liste „Updates“ der Einstellungen.
- **Einstellungen → Reparaturen:** ein Hinweis je neuer Version mit allen Routern, die sie noch nicht haben.
  „Ignorieren“ gilt bis zur nächsten Version. Der Hinweis verschwindet nur, wenn belegt ist, dass kein Router
  mehr zurückliegt, oder wenn die Option aus oder der Router entfernt oder deaktiviert ist. „Unbekannt“ und
  Neuladen löschen ihn nicht.

## Wie verglichen wird

`downloads.openwrt.org/.versions.json` nennt die neueste Version der beiden gepflegten Reihen
(`stable_version`, `oldstable_version`).

| Installiert | Ergebnis |
|---|---|
| ältere Version einer gepflegten Reihe | veraltet, verglichen mit der neuesten **derselben** Reihe |
| neueste Version einer gepflegten Reihe | aktuell; eine neuere Reihe steht in `newer_series_version` |
| Reihe wird nicht mehr gepflegt | veraltet, verglichen mit der neuesten gepflegten Version für dieses Gerät |

„Veraltet“ setzt voraus, dass die offizielle Geräteliste dieser Version
(`releases/<version>/.overview.json`) ein Abbild für genau dieses Gerät und Ziel nennt.

## „Unbekannt“ und der Grund (`reason`)

| `reason` | Bedeutung |
|---|---|
| `snapshot` | Entwicklungsstand ohne Versionsnummer |
| `custom_build` | andere Distribution oder Eigenbau (Revision nicht in offizieller Form, z. B. `r28427+3-…`) |
| `version_unclear` | Version, Distribution oder Revision fehlt oder ist nicht lesbar |
| `device_not_listed` | Gerät steht nicht in der offiziellen Liste |
| `newer_than_source` | installiert ist mehr, als die Quelle kennt |
| `source_unavailable` | keine Antwort von openwrt.org, oder die letzte ist älter als 72 Stunden |
| `no_router_data` | der Router hat noch keine Version gemeldet |

## Abfrage und Datenschutz

- Höchstens einmal in 24 Stunden für alle Router zusammen, nach einem Fehler nach 6 Stunden. Der Stand
  liegt in `.storage/openwrt_router.openwrt_releases`, ein Neustart fragt nicht neu.
- Die Versionsliste hat rund 1 KB, eine Geräteliste rund 400 KB. Eine Geräteliste wird je Version einmal
  geladen; nur solange ein Router darin fehlt, wird täglich per ETag nachgefragt, ob sie sich geändert hat.
- Es wird immer die ganze Geräteliste geladen und lokal gesucht. Die Abfrage verrät also nicht, welches
  Gerät gemeint ist. Feste Adressen, keine Cookies, neutrale Kennung statt der von Home Assistant. Der
  Server sieht wie bei jeder Webabfrage die öffentliche IP-Adresse und, welche Version gerade verglichen
  wird.
- **Abschalten:** Option `release_check_enabled` je Router (standardmäßig an). Aus: Entität „nicht
  verfügbar“, kein Hinweis. Überall aus, oder nur Snapshots und Eigenbauten: keine Abfrage.

## Grenzen

- Ein Eigenbau aus einem unveränderten Release-Stand sieht aus wie das Original und wird auch so verglichen.
- Heißt ein Gerät in der Liste anders als am Router (z. B. Raspberry Pi), steht es auf „unbekannt“.
- Nach einem Firmware-Update zieht die Anzeige nach, sobald die Integration die Gerätedaten neu liest.

## Warum die Entität keinen Installieren-Knopf hat

Der frühere Knopf „Updates installieren“ (entfernt mit 1.39.0) aktualisierte alle **Pakete** mit opkg und
meldete immer Erfolg; davon rät OpenWrt ab. Ein Firmware-Update ist etwas anderes, kann bei einem Fehler
aber den Router unbrauchbar machen. Deshalb gibt es Updates nur im Panel, mit Prüfung und Bestätigung
([firmware-update.md](firmware-update.md), noch gesperrt), und nicht als Ein-Klick-Aktion der Entität. „Nach Updates suchen“ prüft weiterhin nur Pakete.

Code: `release_check.py` (Vergleich), `release_api.py` (Abfrage), `release_monitor.py` (Takt, Speicher,
Reparaturhinweis), `update.py` (Entität). Tests: `tests/test_release_check.py`.
