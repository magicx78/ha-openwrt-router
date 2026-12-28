# Portfreigaben: Was ist aus dem Internet erreichbar?

Die Übersicht beantwortet drei Fragen: Kommt jemand aus dem Internet in mein Heimnetz? Ist das ein
Risiko? Muss ich etwas tun? Das Ansehen ändert am Router nichts. Vorhandene Freigaben lassen sich hier auch ein- und
ausschalten, wenn du die Option dafür einschaltest: [remote-access.md](remote-access.md).

- **Einfach:** Karte „Aus dem Internet erreichbar“ mit einem Satz und je Zugang Gerät, Bedeutung und Rat.
  Ohne Portnummern.
- **Experte:** Tab „Portfreigaben“ unter „Enterprise“ mit Ports, Protokoll, Ziel, erlaubten Absendern,
  Bedingungen, UCI-Abschnitt und UPnP-Zustand.

Beides sehen **nur Administratoren**, auch wenn das Panel für alle Benutzer offen ist: Die Liste zeigt, wo
das Heimnetz angreifbar ist.

## Was gelesen wird

Nur vom Router mit dem Internet-Anschluss, nur wenn jemand die Ansicht öffnet. Die Antwort bleibt zehn
Minuten im Arbeitsspeicher (nach einem Fehler eine Minute); „Neu prüfen“ liest sofort. Nie Teil der
regelmäßigen Abfrage (Ausnahme: die Option „Portfreigaben als Schalter“ liest die Firewall alle 10 Minuten), nichts wird gespeichert, nichts verlässt Home Assistant.

| Angabe | Aufruf | Ersatz |
|---|---|---|
| Internet-Schnittstellen | `network.interface dump` | Zone mit dem Namen `wan` |
| Weiterleitungen, Regeln, Zonen | `uci get firewall` | SSH `uci show firewall` |
| UPnP an oder aus | `uci get upnpd` | SSH `uci show upnpd` |
| Von Geräten geöffnete Ports | `luci.upnp get_status` (Paket `luci-app-upnp`) | SSH, Datei aus `upnp_lease_file` |
| Dasselbe über IPv6 (Pinholes) | – (`luci.upnp` kennt nur IPv4) | SSH, Datei aus `upnp_lease_file6` |

Die Rechte-Datei der Integration bleibt unverändert. Ein Benutzer `root` hat das Recht „uci firewall“ über
das Paket `luci-app-firewall`; fehlt es, bleibt der SSH-Weg. Geht beides nicht, steht in beiden Ansichten
„Nicht bekannt“.

## Was als Zugang zählt

Die Auswertung folgt den Regeln von OpenWrt (`fw4`):

- Portweiterleitung (`redirect`, Ziel DNAT) aus der Internet-Zone,
- Regel (`rule`, ACCEPT) aus der Internet-Zone zum Router oder ins Heimnetz (meist IPv6),
- Internet-Zone mit `input ACCEPT`, Zonenweiterleitung vom Internet ins Heimnetz, Vorgabe `forward ACCEPT`,
- von Geräten selbst geöffnete Ports (UPnP, NAT-PMP).

Die Standardregeln von OpenWrt (DHCP, Ping, IGMP, ICMPv6, IPsec-Durchleitung) zählen nicht mit; „Experte“
nennt sie. Ausgeschaltete Freigaben stehen als „Ausgeschaltet“ mit in der Liste und zählen nicht zum Risiko.

## Einschätzung

| Stufe | Beispiele |
|---|---|
| **Riskant** | alle Ports, Verwaltung des Routers, Fernsteuerung, Dateifreigabe, Datenbank, Kamera, Drucker, Telnet, DNS |
| **Prüfen** | Webseite, Home Assistant, SSH auf einem Gerät, unbekannter Dienst, Freigabe für alle Geräte |
| **Üblich** | VPN (WireGuard, OpenVPN, IPsec), selbst geöffneter Port ohne bekannten riskanten Dienst |

Dürfen nur bestimmte Absender hinein, sinkt die Stufe um eins. Der Dienst ist aus der **Portnummer**
geschlossen, deshalb steht dort „vermutlich“.

## Kacheln in „Experte“

- **Internet-Adresse:** die eigene öffentliche Adresse des Routers. Steht ein Router davor, die Adresse aus der
  DuckDNS-Prüfung ([remote-access.md](remote-access.md)), mit Uhrzeit. Das Panel fragt dafür nichts extra ab; ist sie nicht
  oder seit mehr als 90 Minuten nicht bekannt, steht dort nur die Art der Adresse.
- **IPv6 am Anschluss:** ja, nur für den Router (kein Präfix fürs Heimnetz), nein (gefragt, keine Antwort) oder nicht
  eingerichtet, mit dem nächsten Schritt. Das Panel ändert daran nichts.
- **UPnP:** „nicht installiert“ und „aus“ sind gut: Kein Gerät kann von selbst Ports öffnen.

## Grenzen

- Es wird nichts von außen getestet. Die Liste zeigt die Einstellungen, nicht, ob ein Dienst antwortet.
- **Gerät davor:** Hat der Router eine private IPv4-Adresse, steht noch ein Router davor. Dessen
  Freigaben sieht das Panel nicht; die Karte sagt das.
- **Sperrregeln** werden gezählt, nicht verrechnet. Ein Eintrag kann also strenger sein als angezeigt.
- **Eigene Firewall-Skripte** (`include`) werden genannt, nicht ausgewertet. Dateien in `/etc/nftables.d`
  sind dem Panel unbekannt.
- **UPnP über IPv6** steht nur in der Liste, wenn das Paket `miniupnpd` des Routers dafür eine eigene Datei
  führt (Option `upnp_lease_file6`, in neueren Paketständen) und SSH geht. Ohne diese Option schreibt der
  Router die Pinholes nirgends auf, was das Panel lesen dürfte. Ist die Option da, aber die Datei nicht
  lesbar, sagt das Panel das.
- Die Übersicht der Freigaben von Tunneln (Cloudflare, Tailscale)
  ist nicht möglich: Sie brauchen keine Freigabe am Router.

## Schnittstelle

Code: `port_openings.py` (reine Logik), `port_openings_views.py` (Lesen und Route),
`api.async_read_port_openings`, Panel: `frontend/topology/src/openings/`.

`GET /api/openwrt_topology/port_openings` (Administratoren, `Cache-Control: no-store`), mit `?refresh=1`
frisch gelesen. Antwort: `routers[]` mit `state` (`ok`, `unreadable`, `unreachable`, `no_firewall`,
`no_internet_zone`), `openings[]` und `switches` (`null`, wenn die Option aus ist).

Beispieldaten im Dev-Modus: `npm run dev`, dann `/?openingsmock`.
