# Gäste-WLAN mit QR-Code

In der Ansicht „Einfach“ des Panels steht die Karte „Gäste-WLAN“: Name, Zustand (an, ausgeschaltet,
unbekannt) und auf Antippen ein QR-Code, mit dem sich das Handy eines Gastes verbindet. Es geht nur um
WLANs, die auf den Routern **schon eingerichtet** sind. Die Integration legt keines an und ändert
nichts am Router.

## So geht es

1. Als Administrator im Panel „Einfach“ wählen, Karte „Gäste-WLAN“.
2. „QR-Code freigeben“ antippen. Als Gäste-WLAN erkannt werden Namen mit `guest`, `gast`, `visitor`,
   `public` oder `hotspot`. Heißt es anders: „Mein Gäste-WLAN heißt anders“, auswählen und bestätigen.
3. „QR-Code zeigen“ antippen. Der Gast scannt ihn mit der Kamera.
4. Auf Wunsch „Auch andere Benutzer des Panels dürfen den QR-Code zeigen“ einschalten. Dafür muss das
   Panel für alle Benutzer offen sein (Option „Panel für alle Benutzer öffnen“).

Die Freigabe gilt für alle Router gemeinsam und lässt sich jederzeit zurücknehmen. Wer das Passwort
schon gesehen hat, kennt es weiter; dann hilft nur ein neues Passwort
([WLAN-Passwort ändern](wifi-password.md)).

## Wann es keinen QR-Code gibt

Vor jeder Freigabe **und** vor jedem Anzeigen liest die Integration die WLAN-Konfiguration aller
geladenen Router und lehnt ab, wenn

- das WLAN auf irgendeinem Router ins Netz `lan` führt oder dort kein Netz genannt ist,
- ein anderes WLAN dasselbe Passwort hat (auch ein Mesh- oder Uplink-WLAN),
- kein Passwort als Klartext hinterlegt ist, oder die Verschlüsselung WEP oder WPA-Enterprise ist,
- kein Router antwortet.

**Grenzen:** Ein Router, der gerade nicht antwortet, fehlt in dieser Prüfung. Heißt das Heimnetz in
OpenWrt nicht `lan`, erkennt die Prüfung es nicht; dann schützt nur die eigene Auswahl. QR-Codes für
WPA3 lesen Handys, die WPA3 können.

## Umgang mit dem Passwort

- Es wird bei jedem Antippen frisch vom Router gelesen (`uci get wireless`, sonst SSH) und steht nur in
  dieser einen Antwort (`Cache-Control: no-store`).
- Es steht nicht in Entitäten, Snapshot, Optionen, Diagnose, Audit oder Log. In den Optionen steht nur,
  welche SSID freigegeben ist; die Diagnose schwärzt auch die SSID.
- Der Browser erzeugt den QR-Code selbst (Bibliothek `uqr`, MIT, im Bundle). Das Panel blendet ihn nach
  zwei Minuten aus.
- Freigeben, Zurücknehmen und Anzeigen stehen im Audit-Protokoll, ohne SSID und ohne Passwort.
- Wie jede Antwort von Home Assistant ist sie nur mit HTTPS auf dem Weg zum Browser verschlüsselt.

## Schnittstelle

Code: `guest_wifi.py`, Panel: `frontend/topology/src/simple/GuestWifiCard.tsx`.
Basis `/api/openwrt_topology/guest_wifi`:

| Route | Wer | Antwort |
|---|---|---|
| `GET` | Panel-Benutzer | Namen und Zustand aus der letzten Abfrage, kein Router-Aufruf |
| `POST /release` `{ssid, released, all_users?, confirmed?}` | Administratoren | neue Liste |
| `POST /show` `{ssid}` | Administratoren, andere nur mit Freigabe | `{ssid, password, qr}` |

Fehler tragen einen `code` (z. B. `home_network`, `shared_password`, `not_released`).

Beispieldaten im Dev-Modus: `npm run dev`, Ansicht „Einfach“ (`guestMock.ts`).
