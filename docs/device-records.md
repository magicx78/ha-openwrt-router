# Geräteakte: Name, Art, Besitzer und Notiz

Jedes Gerät im Netz kann einen eigenen Namen, eine Art, einen Besitzer und eine Notiz bekommen.
Code: `device_records.py` (Regeln und Speicher), `device_views.py` (Routen),
`frontend/topology/src/records/` (Oberfläche).

## Bedienen

- **„Einfach“:** Gerät in der Liste antippen, dann „Name und Notiz ändern“. „Kabelgeräte und
  ausgeschaltete Geräte zeigen“ öffnet die übrigen Geräte.
- **„Experte“:** im Tab „Clients“ ein Gerät anklicken, oder oben „Alle bekannten Geräte“ wählen. Geräte
  an einem Router-Port lassen sich auch in den Einzelheiten des Ports benennen.
- Ändern dürfen nur Administratoren.
- Die Suche findet auch Art, Besitzer und Notiz.

## Wo der Name erscheint

Im ganzen Panel und in den Dashboard-Karten, auch an Router- und Switch-Ports, in der Internet-Nutzung,
im Wochenbericht, in der Client-Stabilität, im Security Center und in der Zeitreise.

Reihenfolge: Name aus der Geräteakte, vom Nutzer in Home Assistant vergebener Name, Name einer anderen
Integration, Name im Netzwerk (DHCP), Hersteller mit dem Ende der MAC-Adresse.

Ein Name aus dem Security Center gilt weiter, solange die Geräteakte keinen eigenen hat. Wer dort einen
Namen ändert, ändert ihn auch in der Geräteakte.

**Nicht geändert** werden Entitäten: Device Tracker behalten Namen und `entity_id`. Traffic Analytics
zeigt außerhalb der Internet-Nutzung weiter Pseudonyme.

## Grenzen

- Die Akte gehört zur MAC-Adresse. Handys mit privater Adresse bekommen eine neue Akte, wenn sie die
  Adresse wechseln. Das Formular sagt das dazu.
- „Kabel“ heißt: Ein Router hat das Gerät zuletzt an einer Buchse gesehen. Ein WLAN-Gerät hinter einem
  Access Point, den Home Assistant nicht kennt, sieht genauso aus.
- „Gerade nicht gesehen“ heißt nicht sicher „ausgeschaltet“.
- Geräte an einem Port des Managed Switch lassen sich dort nicht bearbeiten (der Switch-Knoten nennt keine
  MAC-Adresse), aber über „Alle bekannten Geräte“.

## Datenschutz

Gespeichert wird nur in Home Assistant (`.storage/openwrt_router.device_records`), nie auf einem Router.
Name und Art sieht jeder, der das Panel sehen darf. **Besitzer und Notiz bekommen nur Administratoren
vom Server.** Der LLM-Konnektor bekommt die Akte nicht.

## Routen

| Route | Wer | Zweck |
|---|---|---|
| `GET /api/openwrt_router/devices` | wie das Panel | bekannte Geräte, höchstens 1000 |
| `POST /api/openwrt_router/devices/record` | Administratoren | `mac` und die zu ändernden Felder `name`, `kind`, `owner`, `note`; leer oder `null` löscht das Feld |

Beide lesen nur den Speicher, ohne Router-Aufruf. Grenzen: Name und Besitzer 64, Notiz 500 Zeichen,
2000 Akten.
