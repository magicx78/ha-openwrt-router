# Verwalteter Switch (SNMP v2c, nur lesend, ab 1.54.0)

Die Integration kann neben OpenWrt-Routern einen verwalteten Switch einbinden, der SNMP v2c
beantwortet. Entwickelt und gemessen am **TP-Link TL-SG3424** (Firmware von 2013); der Code
nutzt nur die Standard-MIBs (SNMPv2-MIB, IF-MIB, BRIDGE-MIB `dot1dBaseBridgeAddress`) und
enthält keinen modellspezifischen Abfrageweg. Andere Switches mit IF-MIB sollten funktionieren,
geprüft ist das nicht.

**Der Switch wird nie verändert.** Die Integration sendet nur SNMP GET, GETNEXT und GETBULK,
nie SET. Alle SNMP-Aufrufe stehen in `custom_components/openwrt_router/snmp_api.py` (eiserne
Regel, siehe `CLAUDE.md`).

Vertrag und Entscheidungen der Entwicklung: [`docs/plans/2026-11-30-managed-switch.md`](plans/2026-11-30-managed-switch.md)
(Abschnitt 7 ist verbindlich).

## Einrichten

1. Auf dem Switch SNMP einschalten und eine Lese-Community (read-only) anlegen.
2. In Home Assistant **Einstellungen → Geräte & Dienste → Integration hinzufügen → OpenWrt
   Router**. Die Integration fragt zuerst, was hinzukommt: **OpenWrt-Router** oder
   **verwalteter Switch**.
3. Für den Switch: Host oder IP-Adresse, UDP-Port (meist 161) und Community eingeben. Die
   Community wird wie ein Passwort gespeichert, nie wieder angezeigt und in der Diagnose
   geschwärzt.
4. Die Integration liest den Switch einmal und zeigt, was sie gefunden hat (Name, Modell,
   Beschreibung, Zahl der Schnittstellen, 64- oder 32-Bit-Verkehrszähler). Bestätigen.
5. Danach in den Optionen des Switches unter **Port-Belegung** eintragen, an welchem
   Switch-Port jeder Router steckt und an welchem Gateway-Port der Switch hängt (siehe unten).

Antwortet der Switch nicht, kann SNMP v2c drei Ursachen nicht unterscheiden: falsche Adresse
oder falscher Port, SNMP ausgeschaltet, falsche Community (ein Switch ignoriert eine falsche
Community stillschweigend). Der Dialog nennt deshalb alle drei.

Ein Switch, der schon eingerichtet ist (gleiche Adresse oder gleiche Bridge-MAC unter einer
anderen Adresse), wird kein zweites Mal angelegt.

## Optionen des Switches

| Menüpunkt | Inhalt |
|---|---|
| **Abfrage-Intervall** | 15 bis 300 Sekunden, Standard 30. Hat der Switch nur 32-Bit-Zähler, fragt die Integration spätestens alle 25 Sekunden ab, damit die Raten belegbar bleiben. |
| **Verbindung ändern** | Host, UDP-Port oder Community. Nur zum selben Gerät: meldet die neue Adresse eine andere System-Objekt-ID oder Bridge-MAC, wird die Änderung abgelehnt. Community leer lassen = gespeicherte behalten. |
| **Port-Belegung** | Je Router der Switch-Port (beim Gateway-Router der Port zum Gateway) und der Gateway-Port, an dem der Switch hängt. „unbekannt“ heißt: keine Angabe. Der Dialog braucht einen geladenen Switch, weil er dessen Ports anbietet. |

Ein Switch hat keine Neuanmeldung (Reauth); eine neue Community kommt über „Verbindung ändern“.

## Was angezeigt wird

Ein Gerät je Switch (Hersteller und Modell aus `sysObjectID`, keine MAC-Verknüpfung mit
anderen Geräten).

| Entität | Je | Standard |
|---|---|---|
| Erreichbar (Binärsensor) | Switch | an |
| Betriebszeit | Switch | an |
| Ports mit Link | Switch | an |
| Zählerbreite, Abfragedauer (Diagnose) | Switch | aus |
| Link (Binärsensor) | Port | an |
| Empfangsrate, Senderate (bit/s, angezeigt in Mbit/s) | Port | an |
| Geschwindigkeit, Empfangs-/Sendefehler, verworfene Pakete (ein/aus), Verwaltungsstatus | Port | aus |

Beim TL-SG3424 (24 Ports) sind das 221 Entitäten, 75 davon an. Ports sind die Schnittstellen
vom Typ Ethernet, die nicht „kein Stecker“ melden (`ifType`, `ifConnectorPresent`); AUX,
Loopback und VLAN-Schnittstellen zählen nicht mit.

**Wahrheit oder unbekannt:** Ein Wert, der nicht belegt ist, ist „unbekannt“, nie 0. Das gilt
für die Geschwindigkeit eines Ports ohne Link (der Switch meldet dort 0) und für Raten, wenn
die Abfragelücke zu lang war, der Switch neu gestartet ist oder ein 32-Bit-Zähler mehr als
einmal übergelaufen sein könnte. Ist der Switch nicht erreichbar, steht „Erreichbar“ auf aus
und alles andere auf „nicht verfügbar“.

**Reparaturhinweis „Switch …: Ports melden andere Namen“:** meldet eine Schnittstellennummer
(ifIndex) einen anderen Portnamen als beim ersten Mal (z. B. nach einem Firmware-Update), sind
die Entitäten dieser Ports nicht verfügbar. Es werden keine Daten verschoben; der Hinweis
verschwindet, sobald die Namen wieder passen.

## Topologie und Panel

Der Switch ist ein eigener Knoten der Topologie mit Ports, Link-Status und Raten. Jede Linie
zum Switch und vom Switch trägt ihre Herkunft:

| Herkunft | Linie im Panel | Woher |
|---|---|---|
| gemessen (`observed`) | durchgezogen | Die Adresstabelle des Gateways zeigt die Switch-MAC eindeutig an einem Gateway-Port. |
| eingetragen (`configured`) | durchgezogen mit „eingetragen“ | Deine Angabe unter „Port-Belegung“. |
| vermutet (`inferred`) | gestrichelt mit „?“ | Ein AP hängt hinter dem Gateway-Port des Switches, aber ohne eingetragenen Switch-Port. |
| Widerspruch (`conflict`) | „!“ an der Linie | Port aus, andere Geschwindigkeit, anderer Gateway-Port oder anderer Uplink des Routers. Deine Angabe bleibt stehen und wird nur markiert. |

Ohne Beleg gibt es keine Linie, der Anschluss bleibt „unbekannt“. Der Switch erscheint nicht
mehr als Client des Gateways.

Im Panel ist der Switch eine Karte mit Name, Modell, Adresse, „x/24 Link“ (oder „nicht
erreichbar“) und einer Frontplatte: je Port eine LED in zwei Reihen wie am Gerät (ungerade
oben, gerade unten). Die LED sagt den Zustand auch ohne Farbe: gefüllt = Link, hohl = kein
Link, × = abgeschaltet, gestrichelt mit ? = unbekannt; ▲ markiert den Port zum Gateway, ▼ einen
eingetragenen Router, ! einen Widerspruch. Antippen eines Ports zeigt seine Details. Das
Blinken bei Verkehr ist reines CSS und aus bei „Bewegung reduzieren“.

## Grenzen

- **Nur lesend.** Keine Port-Schalter, kein PoE, kein VLAN-Schreiben.
- **Nur SNMP v2c.** Kein SNMP v3; die Community geht unverschlüsselt über das Netz.
- **Kein LLDP:** der TL-SG3424 beantwortet die LLDP-MIB nicht. Welcher Router an welchem Port
  steckt, kann der Switch nicht melden.
- **Keine MAC-Tabelle per SNMP:** BRIDGE-MIB und Q-BRIDGE-MIB liefern beim TL-SG3424 keine
  Adresstabelle. Deshalb ist die **Port-Belegung manuell** in den Optionen einzutragen.
- Der Anschluss Gateway → Switch ist nur „gemessen“, wenn die Adresstabelle des Gateways die
  Switch-MAC an einem Port zeigt; das kann selten oder nie der Fall sein. Dann trägt die
  manuelle Angabe.
- Ein Router (außer dem Gateway), der bei zwei Switches eingetragen ist, wird bei beiden
  ignoriert; der Dialog prüft das nicht.
- Geprüft gegen einen simulierten Switch (`tests/snmp_switch_kit.py`, nach den Messwerten des
  echten TL-SG3424) und HA-Core im Test; die Abnahme am echten Switch in einer echten
  Home-Assistant-Instanz steht noch aus (Liste „Real-world check“ im Plan, Abschnitt 5).

## Später (nicht in 1.54.0)

- L1: Vorschlag der Port-Belegung durch Vergleich der Verkehrszähler.
- L2: optionale BRIDGE-/Q-BRIDGE-/LLDP-Abfragen für Switches, die sie beantworten.
- L3: MAC-Tabelle über die SSH-CLI des Switches (nur lesend).
- L4: ARP/Ping vom Gateway zum Switch, um die Adresstabelle des Gateways zu füllen.
