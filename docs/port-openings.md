# Portfreigaben: Was ist aus dem Internet erreichbar?

Die Übersicht beantwortet drei Fragen: Kommt jemand aus dem Internet in mein Heimnetz? Ist das ein
Risiko? Muss ich etwas tun? Das Ansehen ändert am Router nichts. Mit deiner Erlaubnis kannst du hier auch Zugänge
anlegen, ändern und löschen (siehe unten) und ein- und ausschalten ([remote-access.md](remote-access.md)).

- **Einfach:** Karte „Aus dem Internet erreichbar“ mit einem Satz und je Zugang Gerät, Bedeutung und Rat.
  Ohne Portnummern.
- **Experte:** Tab „Portfreigaben“ unter „Enterprise“ mit Ports, Protokoll, Ziel, erlaubten Absendern,
  Bedingungen, UCI-Abschnitt und UPnP-Zustand.

Beides sehen **nur Administratoren**, auch wenn das Panel für alle Benutzer offen ist: Die Liste zeigt, wo
das Heimnetz angreifbar ist.

Welches Netz im Haus wohin darf (Gäste, Smart Home, VPN), steht unter [firewall.md](firewall.md). Freigaben aus dem
Internet werden dort nur erwähnt und nicht geändert.

## Was gelesen wird

Nur vom Router mit dem Internet-Anschluss, nur wenn jemand die Ansicht öffnet. Die Antwort bleibt zehn
Minuten im Arbeitsspeicher (nach einem Fehler eine Minute); „Neu prüfen“ liest sofort. Nie Teil der
regelmäßigen Abfrage (Ausnahme: die Option „Portfreigaben schalten, anlegen und löschen“ liest die Firewall alle 10 Minuten), nichts wird gespeichert, nichts verlässt Home Assistant.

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

## Neuen Zugang anlegen, mit Assistent

„Neuen Zugang einrichten“ (Einfach) oder „Neue Freigabe mit Assistent“ (Experte). Eine Frage je Seite, die Ports kommen
von selbst:

1. **Erlaubnis:** nur beim ersten Mal. Ein Ja schaltet die Option `port_switches` dieses Routers ein.
2. **Was möchtest du erreichen?** Kacheln, siehe Tabelle. „Etwas anderes“ fragt nach Name und Port.
3. **Sicherer Weg zuerst:** Bei Home Assistant, Jellyfin, NAS, PC-Fernsteuerung, Kamera und SSH erklärt der Assistent das
   Risiko und bietet das VPN mit QR-Code oder Home Assistant Cloud an. „Trotzdem einen Zugang öffnen“ geht weiter.
4. **Auf welchem Gerät?** Auswahl mit Namen; Home Assistant ist schon gewählt.
5. **Wie lange?** 4 Stunden, ein Tag, eine Woche oder dauerhaft. Bei riskanten Diensten sind 4 Stunden vorgewählt.
6. **Stimmt alles?** Der Router wird gefragt, geändert ist noch nichts: Ist der Port frei (sonst ein Vorschlag für einen
   anderen)? Antwortet der Dienst? Behält das Gerät seine Adresse? Kommt von außen überhaupt etwas an?
7. **Fertig:** die Adresse von unterwegs, wie du testest, und wenn ein Gerät wie die FRITZ!Box davor steht, was dort mit
   welchen Zahlen einzutragen ist.

| Kachel | Ports |
|---|---|
| Home Assistant | der Port deines Home Assistant, TCP |
| Webseite oder Nextcloud | 443 und 80 TCP |
| Plex | 32400 TCP |
| Jellyfin | 8096 TCP |
| PlayStation | 3478–3480 TCP, 3478–3479 UDP |
| Xbox | 3074 TCP und UDP; 88, 500, 3544, 4500 UDP |
| Minecraft (Java) / (Handy, Konsole) | 25565 TCP / 19132 UDP |
| TeamSpeak | 9987 UDP, 30033 TCP |
| WireGuard auf einem Gerät | 51820 UDP |
| NAS | 5001 TCP |
| PC fernsteuern | 3389 TCP und UDP |
| Kamera | 554 TCP |
| SSH | 22 TCP |

Die Zahlen sind die Vorgaben der Hersteller. PlayStation-Ports nach den Fehlerseiten des PlayStation-Supports, Xbox nach
Microsoft („Open ports“, 3544 und 4500 nur aus Abschriften), TeamSpeak nach dem TeamSpeak-Support. Einzelne Spiele
brauchen mehr. Die Menüpunkte der FRITZ!Box stammen aus Anleitungen von 2022 bis 2025 und können je nach Version anders heißen.

## Selbst eintragen, ändern, löschen

- **„Selbst eintragen“** (Experte): Name, Gerät, Protokoll, Port außen und innen, erlaubter Absender, Dauer. Mehrere Ports
  mit Komma ergeben zusammen einen Zugang.
- **„Ändern“** (Experte): für jede einfache Weiterleitung, auch für fremde. Hat ein Eintrag Einstellungen, die das Formular
  nicht kennt, fehlt der Knopf.
- **„Löschen“:** in „Einfach“ nur bei Zugängen, die das Panel angelegt hat. In „Experte“ bei allen, mit Warnung bei fremden
  Einträgen und bei Regeln, die einen Dienst auf dem Router öffnen (VPN).
- **Zurückholen:** Die letzten zehn gelöschten Zugänge je Router stehen unter „Gelöschte Zugänge“, mit allen Einstellungen
  (gespeichert in Home Assistant, `.storage/openwrt_router.removed_ports`). War der Zugang auf Zeit offen, gilt dasselbe Ende
  weiter. Ist es schon vorbei, kommt der Zugang ausgeschaltet zurück. Zu einem Zugang liegt nur eine Kopie: Blieb die Antwort des
  Routers auf ein Löschen aus und der Zugang war noch da, ersetzt das nächste bestätigte Löschen die ältere Kopie.
- **Speicher voll:** Die Kopie wird gespeichert, bevor der Router etwas löscht. Home Assistant liest die Datei danach
  noch einmal. Steht die Kopie nicht wirklich darin, bleibt der Router unverändert, und das Panel sagt, dass es gerade nicht
  speichern kann (auf jeder Home-Assistant-Version, nicht erst ab 2027.1). Dasselbe gilt für das
  Ende einer Zeit. Ein Schreibfehler nach der Änderung ändert nichts mehr an der Meldung: Es zählt, was der Router geantwortet
  hat, und Home Assistant schreibt eine Minute später noch einmal.
- **Rückgängig:** Anlegen, Ändern und Löschen stehen in der Liste [„Änderungen“](changes.md), mit einem Knopf „Rückgängig“ in
  der Zeile. Beide Wege benutzen denselben Speicher: Was in dem einen zurückgeholt ist, ist es auch im anderen. Es gelten
  dieselben Prüfungen wie sonst; ist der Port inzwischen vergeben, passiert nichts.
- **Immer dieselbe Adresse:** Kann das Gerät seine Adresse noch wechseln, bietet der letzte Schritt des Assistenten den Schalter
  dafür an ([dhcp.md](dhcp.md)). Er fehlt, solange das Ändern von Adressen auf dem Router gesperrt ist.

**Was nie geht:** den Router selbst freigeben, eine Adresse außerhalb deiner Heimnetze, ein Port, den schon jemand benutzt,
das Löschen von Zonen, von Standardregeln oder von Ports, die Geräte selbst geöffnet haben (UPnP).

**So sicher wird geschrieben:** Alles läuft in einem einzigen Befehl auf dem Router (SSH). Er bricht ab, wenn jemand in LuCI
ungespeicherte Änderungen an der Firewall hat, wenn die Firewall-Ansicht gerade eine Änderung ausprobiert oder wenn der Eintrag
nicht mehr so aussieht wie angezeigt. Danach prüft er in den laufenden Regeln, ob die Freigabe angekommen ist; sonst kommt die alte Einstellungsdatei zurück. Soll ein Zugang nur
eine Zeit offen sein, wird das Ende vor dem Öffnen gespeichert. Jede Änderung steht im Audit.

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

- **Anlegen nur für IPv4.** Freigaben über IPv6 zeigt das Panel, es legt keine an.
- **Zeitlich begrenzt schließt Home Assistant,** nicht der Router: Ist Home Assistant gerade aus, schließt es nach dem Start.
- **Die Freigabe in einem Gerät davor** (FRITZ!Box) legt und löscht das Panel nicht. Bleibt sie stehen, führt sie zu einem
  geschlossenen Port.

## Schnittstelle

Code: `port_openings.py` (reine Logik), `port_openings_views.py` (Lesen und Route),
`api.async_read_port_openings`, Panel: `frontend/topology/src/openings/`.

`GET /api/openwrt_topology/port_openings` (Administratoren, `Cache-Control: no-store`), mit `?refresh=1`
frisch gelesen. Antwort: `routers[]` mit `state` (`ok`, `unreadable`, `unreachable`, `no_firewall`,
`no_internet_zone`), `openings[]` und `switches` (`null`, wenn die Option aus ist).

Anlegen und Löschen: `port_assist.py` (Regeln), `port_edit.py` (Ablauf und Route), `remote_shell.py` (Befehle), Panel:
`frontend/topology/src/portassist/`. `GET /api/openwrt_topology/port_openings/edit` liefert Geräte, Internet-Namen und
Gelöschtes ohne Router-Aufruf. `POST` mit `action`: `check` (liest nur), `create`, `change`, `remove`, `restore`, `allow`.
Fehler kommen als Code, nie mit Text des Routers. Abschnitte des Panels heißen `ha_port_<8 Hex>_<Nummer>`.
In der Liste „Änderungen“ ist die Art `port.rule`; ob ein Zugang offen ist, gehört nicht dazu, das ist die Art `port`.

Beispieldaten im Dev-Modus: `npm run dev`, dann `/?openingsmock`, mit Assistent `/?openingsmock=edit` (auch `edit-ask`, `edit-taken`, `edit-cgnat`, `edit-cloud`,
`edit-silent`, `edit-fixed`, `edit-changes`).

Geprüft am 2026-12-28 an einem echten Gateway mit 1.76.0: eine Freigabe mit Zeitgrenze auf eine unbenutzte Adresse über „Selbst
eintragen“ angelegt und mit „Rückgängig“ gelöscht, danach stand am Router dieselbe Liste wie vorher. Ob dort von außen etwas
ankommt, wurde nicht geprüft; das ist nur in der virtuellen Maschine getestet.
