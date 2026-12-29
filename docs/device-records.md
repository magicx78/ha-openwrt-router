# Geräteakte: Name, Art, Besitzer und Notiz

Jedes Gerät im Netz kann einen eigenen Namen, eine Art, einen Besitzer und eine Notiz bekommen.
Code: `device_records.py` (Regeln und Speicher), `device_views.py` (Routen), `wake.py` (Aufwecken),
`frontend/topology/src/records/` (Oberfläche).

## Bedienen

- **„Einfach“:** Gerät in der Liste antippen, dann „Name und Notiz ändern“. „Kabelgeräte und
  ausgeschaltete Geräte zeigen“ öffnet die übrigen Geräte.
- **„Experte“:** im Tab „Clients“ ein Gerät anklicken, oder oben „Alle bekannten Geräte“ wählen. Geräte
  an einem Router-Port lassen sich auch in den Einzelheiten des Ports benennen.
- Ändern dürfen nur Administratoren.
- Die Suche findet auch Art, Besitzer und Notiz.
- **„Ich kenne dieses Gerät“** (nur, solange das Security Center an ist): Haken setzen und speichern. Das Security
  Center meldet das Gerät dann nicht mehr als neu oder unbekannt. Zurücknehmen geht hier nicht, nur unter
  [„Neue Geräte“](new-devices.md) bei Geräten, die dort erlaubt wurden.

## Wo der Name erscheint

Im ganzen Panel und in den Dashboard-Karten, auch an Router- und Switch-Ports, in der Internet-Nutzung,
im Wochenbericht, in der Client-Stabilität, im Security Center und in der Zeitreise.

Reihenfolge: Name aus der Geräteakte, vom Nutzer in Home Assistant vergebener Name, Name einer anderen
Integration, Name im Netzwerk (DHCP), Hersteller mit dem Ende der MAC-Adresse.

Nennt der Router keinen Namen, springt `device_names.py` ein, bevor der Hersteller genommen wird: der letzte Name, den der
Router früher nannte (aus der Client-Stabilität), dann der Name, den ein Cast-Gerät selbst im Heimnetz meldet („Wohnzimmer“,
aus dem Speicher von Home Assistant, ohne eigene Suche), und „Home Assistant“ für die eigene Adresse. Lautsprecher-Gruppen
zählen nicht. Ein vorhandener Name wird nie ersetzt. Das gilt auch in der Client-Stabilität, bei „Geräte am besten Router“, im
Security Center und an den Ports von Router und Switch.

Ein Name aus dem Security Center gilt weiter, solange die Geräteakte keinen eigenen hat. Wer dort einen
Namen ändert, ändert ihn auch in der Geräteakte.

**Nicht geändert** werden Entitäten: Device Tracker behalten Namen und `entity_id`. Traffic Analytics
zeigt außerhalb der Internet-Nutzung weiter Pseudonyme.

## Grenzen

- Die Akte gehört zur MAC-Adresse. Handys mit privater Adresse bekommen eine neue Akte, wenn sie die
  Adresse wechseln. Das Formular sagt das dazu.
- „Kabel“ heißt: Ein Router hat das Gerät zuletzt an einer Buchse gesehen (gleiche Regel wie in
  [wired-presence.md](wired-presence.md)); genannt wird der Router, der ihm am nächsten ist. Ein WLAN-Gerät hinter einem
  Access Point, den Home Assistant nicht kennt, sieht genauso aus.
- „Gerade nicht gesehen“ heißt nicht sicher „ausgeschaltet“.
- Geräte an einem Port des Managed Switch lassen sich dort nicht bearbeiten (der Switch-Knoten nennt keine
  MAC-Adresse), aber über „Alle bekannten Geräte“.

## Gerät aufwecken

In der Liste aller bekannten Geräte haben Kabelgeräte und gerade nicht gesehene Geräte den Knopf
„Aufwecken“ (nur für Administratoren). Home Assistant sendet dann ein Wecksignal (Wake-on-LAN, UDP-Port 9)
an die eigenen Netze. Kein Router wird angesprochen. Code: `wake.py`.

- **Am Gerät einschalten:** Wake-on-LAN muss im BIOS oder in den Netzwerkeinstellungen des Geräts an sein.
  Meist geht es nur am Kabel.
- **Nur im selben Netz:** Das Signal geht nicht durch Router und VLANs. Liegt die letzte bekannte IP-Adresse
  in keinem Netz von Home Assistant, sagt das Panel, dass es wahrscheinlich nicht ankommt. Das gilt auch
  für Home Assistant in Docker ohne `network_mode: host`.
- **Keine Bestätigung:** Ein Gerät antwortet nicht auf das Signal. Ob es wach ist, zeigt erst die Liste.
- **Kein Knopf** bei Geräten, die im WLAN verbunden sind, und bei privaten (wechselnden) Adressen.
- **Für Automationen** gibt es in Home Assistant die Integration „Wake on LAN“.

## Datenschutz

Gespeichert wird nur in Home Assistant (`.storage/openwrt_router.device_records`), nie auf einem Router.
Name und Art sieht jeder, der das Panel sehen darf. **Besitzer und Notiz bekommen nur Administratoren
vom Server.** Der LLM-Konnektor bekommt die Akte nicht.

## Routen

| Route | Wer | Zweck |
|---|---|---|
| `GET /api/openwrt_router/devices` | wie das Panel | bekannte Geräte, höchstens 1000; für Administratoren mit `trust`, dem Stand im Security Center (`null` = aus) |
| `POST /api/openwrt_router/devices/record` | Administratoren | `mac` und die zu ändernden Felder `name`, `kind`, `owner`, `note`; leer oder `null` löscht das Feld |
| `POST /api/openwrt_router/devices/wake` | Administratoren | `mac` eines bekannten Geräts wecken; Antwort `near`: liegt es in einem Netz von Home Assistant (`null` = unbekannt) |

Keine ruft einen Router auf. Grenzen: Name und Besitzer 64, Notiz 500 Zeichen,
2000 Akten.
