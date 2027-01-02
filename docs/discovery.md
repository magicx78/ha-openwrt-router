# Neue Router automatisch finden

Home Assistant sucht selbst nach neuen OpenWrt-Routern und bietet sie unter **Einstellungen → Geräte & Dienste** als „Entdeckt“ an. Das ist für alle Installationen eingeschaltet.

1. Du schließt den neuen Router an dein Netz an.
2. Meist nach ein bis zwei Minuten erscheint die Karte „Entdeckt“ (beim nächsten Abruf deiner Router).
3. Du klickst darauf, siehst zuerst Ziel, Port und Art der Verbindung und gibst dann das Passwort ein.
4. Der [Startassistent](setup-guide.md) prüft die Rechte und fragt, ob er fehlende einrichten darf.

Ohne Passwort und Klick passiert nichts: Kein Router wird von selbst eingerichtet, auf keinem wird etwas geändert.

## Was vor dem Passwort zu sehen ist

Das Fenster nennt, wohin die Anmeldung geht, zum Beispiel `https://192.168.1.1:443`, und bei „Verbindung“, wie sicher der Weg ist:

| Gefunden | Was das heißt |
| --- | --- |
| **HTTPS ohne Zertifikatsprüfung** (Port 443) | Das Passwort geht verschlüsselt durchs Netz. Ob wirklich dein Router antwortet, prüft Home Assistant nicht. So ist es bei OpenWrt üblich, weil es sein Zertifikat selbst ausstellt. |
| **HTTP** (Port 80) | Nichts ist verschlüsselt. Wer in deinem Netz mitliest, kann das Passwort sehen. Home Assistant nimmt HTTP nur, wenn der Router über HTTPS nicht passend antwortet. |

Willst du es anders, wähle dort **„Verbindung selbst festlegen“** und bestätige mit „OK“. Es öffnet sich das volle Formular mit der Adresse des
Routers, voreingestellt auf HTTPS **mit** Zertifikatsprüfung. Ein schon eingetipptes Passwort wird dabei verworfen und nicht gesendet. Mit
Zertifikatsprüfung klappt die Anmeldung nur, wenn der Router ein gültiges Zertifikat für genau die eingetragene Adresse hat und Home Assistant
ihm vertraut. Passt es nicht, erscheint „Home Assistant vertraut dem Zertifikat des Routers nicht“, und das Passwort geht nicht hinaus.
Home Assistant wechselt dann nie von selbst zu einer Verbindung ohne Prüfung.

Der Schritt „Anmelden“ im [Startassistenten](setup-guide.md) zeigt dasselbe.

## Fabrikneuer Router

Geprüft mit OpenWrt 25.12.7 in einer virtuellen Maschine, im Zustand direkt nach dem Aufspielen:

| Anschluss | Wird er gefunden? |
| --- | --- |
| Kabel an der **WAN-Buchse** des neuen Routers | **Nein.** Er meldet sich zwar als `OpenWrt`, aber seine Firewall lehnt von dieser Seite jede Anfrage ab. Home Assistant versucht es weiter, eine Karte kommt erst, wenn der Router erreichbar ist. |
| Kabel an einer **LAN-Buchse** | **Meist nein.** Er hat dann die feste Adresse 192.168.1.1 und verteilt selbst Adressen. Ist das bei dir schon die Adresse eines anderen Geräts, stören sich beide. Nutzt dein Netz andere Adressen, ist er nicht erreichbar. |
| LAN-Buchse, nachdem du ihn als Zugangspunkt eingestellt hast (Adresse aus deinem Netz, eigener DHCP-Server aus) | **Ja**, wenn er den Namen `OpenWrt` behält und seine Adresse vom Hauptrouter bekommt, oder wenn `lldpd` installiert ist. |

Einen ganz neuen Router richtest du also zuerst einmal auf seiner eigenen Oberfläche ein. Dafür verbindest du einen Computer direkt mit seiner LAN-Buchse und öffnest 192.168.1.1. **Lege dort auch gleich ein Passwort fest:** Bis dahin nimmt OpenWrt beim Anmelden jedes Passwort an, auch ein falsches.

## Woran ein Router erkannt wird

- **Name:** Ein Gerät im Netz heißt `openwrt…`. Das ist der Name ab Werk. Home Assistant sieht ihn in den Adresslisten der schon eingerichteten Router oder über die eigene DHCP-Erkennung.
- **Nachbar-Meldung (LLDP):** Auf dem neuen und auf einem eingerichteten Router läuft `lldpd`, beide sind per Kabel verbunden. So wird auch ein umbenannter Router mit fester Adresse gefunden. OpenWrt bringt `lldpd` ab Werk nicht mit.
- **Zeroconf:** Auf dem neuen Router läuft `umdns` und kündigt SSH an.
- **Hersteller:** Das Gerät steht mit seiner Adresse in der Liste (ARP) eines eingerichteten Routers und stammt von einem Hersteller, der Router baut, zum Beispiel AVM, Cudy, GL.iNet oder TP-Link. So wird auch ein umbenannter Router mit fester Adresse gefunden, der an einem Switch hängt: Viele Switches geben die Nachbar-Meldung nicht weiter.

Trifft etwas davon zu, fragt Home Assistant das Gerät einmal ohne Passwort, ob es OpenWrt ist. Antwortet es nicht, folgen weitere Versuche nach 5 und 15 Minuten, nach einer und nach sechs Stunden, danach alle sechs Stunden. Ein Router, der noch startet, wird so nicht verpasst.

Der Hersteller allein sagt nichts über die Software. Deshalb werden solche Geräte seltener gefragt: einmal sofort, einmal nach 15 Minuten, danach einmal am Tag. Nach einem Neustart von Home Assistant und bei einer neuen Adresse beginnt das von vorn. Je Abruf eines Routers sind es höchstens drei Geräte. Das trifft auch Geräte mit der Software des Herstellers, etwa eine normale FRITZ!Box oder eine Steckdose von TP-Link. Sie bekommen nur diese Frage ohne Passwort, eine Karte erscheint nicht.

**Nicht gefunden** wird ein umbenannter Router ohne `lldpd` und `umdns`, wenn sein Hersteller nicht auf der Liste steht oder er eine selbst vergebene MAC-Adresse nutzt. Auch ein Router, auf dem ubus nicht über die Weboberfläche erreichbar ist (`uhttpd-mod-ubus` fehlt), bekommt keine Karte. Es gibt bewusst keinen Netzwerk-Scan: Geräte ohne eines dieser Zeichen werden nie angefragt. Solche Router fügst du von Hand über den Startassistenten hinzu.

Nennt der Router keinen Namen, zeigt die Karte seinen Hersteller, zum Beispiel „AVM FRITZ!“, sonst „OpenWrt“. Der richtige Name erscheint
nach der Anmeldung.

## Was nicht als neu gilt

- **Eingerichtete Router und der Switch** erscheinen nicht noch einmal. Nach einem Neustart wartet die Suche bis zu zehn Minuten, bis alle Router geladen sind. Ist danach einer aus, wird er am Namen seines Eintrags erkannt. Solange ein Router seit dem Neustart noch gar nicht geladen wurde, fragt Home Assistant niemanden nur wegen des Herstellers, denn es könnte dieser Router sein. Dasselbe gilt für einen Router, der mit einem Namen statt einer IP-Adresse eingetragen ist und dessen Adresse Home Assistant noch nicht kennt, auch wenn er deaktiviert ist. Einen dauerhaft ausgeschalteten Router deaktivierst du deshalb am besten; ist er mit einem Namen eingetragen, hilft nur Löschen.
- **Abgelehnte Geräte:** Wähle auf der Karte „Ignorieren“. Das gilt dauerhaft, auch wenn sich der Router später mit einer anderen seiner MAC-Adressen meldet. Zurücknehmen kannst du es in Home Assistant unter „Ignorierte Integrationen anzeigen“.
- **Von dir gelöschte Router** gelten wieder als neu, solange sie im Netz sind. Wähle auf der Karte „Ignorieren“, wenn du das nicht willst.

## Abschalten

In den Optionen eines beliebigen Routers: **„Neue OpenWrt-Router automatisch finden“** (`discovery_auto`). Der Schalter gilt für alle Router auf einmal. Ausgeschaltet erscheint über keinen der Wege mehr eine Karte; bereits angezeigte Karten bleiben bis zum nächsten Neustart. Von Hand hinzufügen geht immer.

Bis Version 1.62.0 gab es dafür einen Schalter je Router (`discovery_suggest`). Ein dort gespeichertes „aus“ zählt nicht mehr. Wer keine Vorschläge will, schaltet den neuen Schalter einmal aus.

## Grenzen

- Bekommt ein eingerichteter Router eine neue Adresse, erscheint er meist als neue Karte. Der alte Eintrag bleibt und versucht es weiter.
- Wurde ein Gerät ohne bekannte MAC-Adresse ignoriert, gilt das für seine IP-Adresse. Ein anderer Router mit derselben Adresse wird dann auch nicht angeboten.
- Ein neuer Router mit verschiedenen MAC-Adressen in zwei Netzen kann zwei Karten bekommen. Richte ihn über eine ein und ignoriere die andere.
- Damit die Suche etwas sieht, muss schon ein Router eingerichtet sein. Den ersten findet nur Home Assistant selbst, über den Namen `openwrt…` oder Zeroconf.
- Geprüft mit simulierten Routern, mit OpenWrt in einer virtuellen Maschine und mit einem echten neuen Router hinter einem Switch (Erkennung über den Hersteller).

Technik: `discovery_scout.py`, `discovery_candidates.py`, `discovery_model.py`, Plan in [`plans/2026-12-01-discovery.md`](plans/2026-12-01-discovery.md).
