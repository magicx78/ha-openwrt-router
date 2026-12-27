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

Ab 1.55.0 kommen die Warn-Entitäten dazu (Abschnitt „Warnungen“):

| Entität | Je | Standard |
|---|---|---|
| Broadcast-Sturm (Binärsensor, Problem) | Switch | an |
| Schleife erkannt (Binärsensor, Problem) ¹ | Switch | an |
| Schleifenschutz (Binärsensor, Diagnose) ¹ | Switch | an |
| Spanning Tree (Modus), Spanning-Tree-Topologiewechsel (Diagnose) ¹ | Switch | aus |
| Broadcast-Sturm, Schleife ¹ (Binärsensoren, Problem) | Port | aus |
| Broadcast eingehend, Multicast eingehend (Pakete/s) | Port | aus |

¹ nur bei einem Switch, dessen private Schutz-Objekte die Integration kennt (bisher der
TL-SG3424).

Beim TL-SG3424 (24 Ports) sind das 322 Entitäten, 78 davon an (1.54.0: 221 und 75; die
bisherigen unique_ids bleiben unverändert). Ports sind die Schnittstellen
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

## Warnungen (ab 1.55.0)

Auch die Warnungen lesen nur; die Integration schaltet nichts am Switch ein oder aus.

**Broadcast-Sturm.** Aus den Paketzählern (`ifHCInBroadcastPkts`/`ifHCInMulticastPkts`, bei
32-Bit-Zählern die kurzen) berechnet die Integration je Port die eingehenden Broadcast- und
Multicast-Pakete pro Sekunde. Ein Port gilt als „im Sturm“, wenn mindestens 60 s lang

- Broadcast ≥ 1000/s oder Multicast ≥ 5000/s ist, oder
- eine Art das 20-Fache ihres gewohnten Werts erreicht (gewohnter Wert: gleitender
  Mittelwert über etwa eine Stunde ruhiger Abfragen, erst nach 10 Abfragen verlässlich; dazu
  mindestens 200/s Broadcast bzw. 1000/s Multicast).

Der Sturm gilt erst als vorbei, wenn 180 s lang jede Art unter ihrer Aus-Schwelle bleibt (ohne
verlässlichen gewohnten Wert die Hälfte der festen Schwelle; sonst das 5-Fache des gewohnten
Werts, mindestens die Hälfte der Untergrenze und höchstens die Hälfte der festen Schwelle).
Die lange Pause überbrückt das Muster „Loopback Detection sperrt den Port, gibt ihn nach
einiger Zeit frei, die Schleife ist wieder da“. Die Schwellen stehen fest im Code; es gibt
keine Optionen dafür. Fehlt eine Rate (Neustart, zu lange Lücke), bleibt der Zustand zwei
Abfragen lang stehen und wird dann „unbekannt“.

Bei Beginn und Ende feuert die Integration das Ereignis `openwrt_router_switch_storm_event`:

```json
{"entry_id": "…", "type": "started", "if_index": 2, "port": "2",
 "kinds": ["broadcast"], "rate_pps": {"broadcast": 2000.0, "multicast": 0.0},
 "thresholds": {"broadcast": 1000.0, "multicast": 5000.0}}
```

Es enthält keine MAC, keine Adresse und keine Community. Beispiel-Automation
„Benachrichtigung bei Sturm“ (`notify.notify` durch den eigenen Benachrichtigungsdienst
ersetzen):

```yaml
alias: "Switch: Broadcast-Sturm melden"
mode: queued
triggers:
  - trigger: event
    event_type: openwrt_router_switch_storm_event
    event_data:
      type: started
actions:
  - action: notify.notify
    data:
      title: "Broadcast-Sturm am Switch"
      message: >-
        Port {{ trigger.event.data.port }}:
        {{ trigger.event.data.kinds | join(', ') }},
        {{ trigger.event.data.rate_pps.broadcast | float(0) | round(0) }} Broadcasts/s
```

Wer nur einen Zustand braucht, nimmt den Binärsensor „Broadcast-Sturm“ des Switches.

**Schleifenschutz und Schleifen (TL-SG3424).** Zusätzlich liest die Integration aus dem
privaten Bereich des Switches (nur GET/GETBULK):

- alle 120 s den Schleifen-Zustand der Ports (Loopback Detection: Loop- und Block-Zustand),
  und sofort, wenn an einem Port ein Sturm beginnt (höchstens einmal pro Minute);
- alle 600 s die Schutz-Einstellungen: Loopback Detection (global und je Port, Modus „alert“
  oder „port based“), Spanning Tree (an/aus, Modus, Topologiewechsel), Storm Control und
  DoS-Schutz.

Pro Aktualisierung läuft höchstens eine dieser Abfragen, nie bei der ersten nach dem Start.
Daraus entstehen drei Reparaturhinweise (nicht reparierbar, verschwinden von selbst):

| Hinweis | Wann |
|---|---|
| „Switch … hat keinen Schleifenschutz“ (R1) | Loopback Detection global aus oder an keinem Port, **und** Spanning Tree aus. Storm Control zählt nicht als Schleifenschutz. |
| „Switch … meldet eine Schleife“ (R2) | Ein Port meldet einen Loop- oder Block-Zustand (alles außer leer, `---`, `N/A`). Der Hinweis nennt die Ports und welche davon der Switch sperrt. |
| „Abfrage der Schutz-Einstellungen abgeschaltet“ (R3) | Der Switch ist direkt nach einer gescheiterten Schutz-Abfrage neu gestartet; diese Abfrage wird bis zum Neuladen des Eintrags nicht mehr gestellt. |

Ein unbekannter Zustand ändert einen Hinweis nicht. Beantwortet ein Switch die privaten
Schutz-Objekte nicht, fragt die Integration sie bis zum Neuladen nicht mehr ab; die übrigen
Werte laufen weiter. Eine leere Schleifen-Tabelle (etwa bei global ausgeschalteter Loopback
Detection, nicht gemessen) heißt „keine Daten“: „Schleife erkannt“ ist dann unbekannt, und
die Tabelle wird weiter alle 120 s gelesen. Eine gescheiterte Schutz-Abfrage wird mit wachsendem Abstand (bis 1 h) erneut
versucht und macht den Switch nie „nicht erreichbar“.

**Was nicht dazugehört:** Die Integration schaltet Loopback Detection, Spanning Tree oder
Storm Control nicht ein und sperrt keine Ports.

## Topologie und Panel

Der Switch ist ein eigener Knoten der Topologie mit Ports, Link-Status und Raten. Jede Linie
zum Switch und vom Switch trägt ihre Herkunft:

| Herkunft | Linie im Panel | Woher |
|---|---|---|
| gemessen (`observed`) | durchgezogen | Die Adresstabelle des Gateways zeigt die Switch-MAC eindeutig an einem Gateway-Port. |
| eingetragen (`configured`) | durchgezogen mit „eingetragen“ | Deine Angabe unter „Port-Belegung“. |
| vermutet (`inferred`) | gestrichelt mit „?“ | Ein AP hängt hinter dem Gateway-Port des Switches, aber ohne eingetragenen Switch-Port. |
| abgeleitet (`inferred`, ab 1.59.3) | lange Striche mit „abgeleitet“ | Nur Gateway → Switch: Der Switch selbst steht nicht in den Tabellen des Gateways, aber mindestens zwei Geräte, die der Switch an anderen Ports als seinem Uplink lernt, stehen am Gateway alle an demselben Port. Dahinter wird nichts umgehängt. Ist nur der Switch-Port eingetragen, ergänzt derselbe Beleg den Gateway-Port („eingetragen“, Port mit „abgeleitet“). Lässt sich bei zwei Switches am selben Gateway-Port nicht sagen, welcher vorne steht, nennt der Hinweis „Reihenfolge unklar“. |
| Widerspruch (`conflict`) | „!“ an der Linie | Port aus, andere Geschwindigkeit, anderer Gateway-Port oder anderer Uplink des Routers. Deine Angabe bleibt stehen und wird nur markiert. |

Ohne Beleg gibt es keine Linie, der Anschluss bleibt „unbekannt“. Mit MAC-Tabelle nennt die
Switch-Karte dann den Grund (Gateway-Port unbekannt, unklar, am selben Gateway-Port steht ein
Router, oder der Switch hängt hinter einem anderen Switch) und dass der Port unter
„Port-Belegung“ eingetragen werden kann. Der Switch erscheint nicht
mehr als Client des Gateways.

Im Panel ist der Switch eine Karte mit Name, Modell, Adresse, „x/24 Link“ (oder „nicht
erreichbar“) und einer Frontplatte: je Port eine LED in zwei Reihen wie am Gerät (ungerade
oben, gerade unten). Die LED sagt den Zustand auch ohne Farbe: gefüllt = Link, hohl = kein
Link, × = abgeschaltet, gestrichelt mit ? = unbekannt; ▲ markiert den Port zum Gateway, ▼ einen
eingetragenen oder gemessenen Router, ! einen Widerspruch. Antippen eines Ports zeigt seine
Details. Das Blinken bei Verkehr ist reines CSS und aus bei „Bewegung reduzieren“.

## Port-Belegung aus der MAC-Tabelle (ab 1.57.0, nur TL-SG3424)

Plan: `docs/plans/2026-12-04-switch-port-assignment.md`, Vertrag 7.12 in
`docs/plans/2026-11-30-managed-switch.md`.

- **Abfrage:** nur die Port-Spalte der privaten MAC-Tabelle, nur GETBULK, höchstens 32 Zeilen
  je Abfrage, eine Abfrage je Aktualisierung (nach Schleifenstatus und Schleifenschutz), eine
  Runde alle 300 s, höchstens 8 Seiten und 600 s je Runde. Eine Runde gilt bis 600 s nach
  ihrem Ende. Fehler und zu große oder zu langsame Runden stellen die Abfrage zurück (doppeltes
  Intervall, bis 1 h); startet der Switch nach einer gescheiterten Abfrage neu, bleibt sie bis
  zum Neuladen aus (Reparaturhinweis). Ein Neustart mitten in einer Runde verwirft nur diese
  Runde; die letzte vollständige bleibt bis zum Ende ihrer Gültigkeit.
- **Uplink-Port:** eingetragen (Port des Gateways in der Port-Belegung) vor gemessen (der eine
  Port, an dem MACs des Gateways stehen). Der Port mit den meisten MACs ist nie der Uplink.
- **Router:** stehen alle MACs eines Routers an genau einem Port, der nicht der Uplink ist, wird
  er „gemessen hinter Port n“ gezeichnet. Mehrere Router hinter einem Port: nur der oberste
  bekommt die Linie. Ein Router, der an zwei Switches gemessen wird, bleibt unklar.
- **Eintragung hat Vorrang:** gleich → „gemessen, bestätigt Eintragung“; anderer Port →
  Widerspruch `fdb_port_differs`; nur am Uplink gesehen → Widerspruch `fdb_seen_at_uplink`;
  anderer Uplink-Port → Widerspruch `uplink_port_differs`. Eine gemessene Linie ersetzt nie eine
  eingetragene.
- **Geräte:** bekannte Client-Knoten (heute WLAN-Clients der Router) hinter einem Nicht-Uplink-Port
  stehen als Liste am Port, nicht als eigene Linie; andere MACs nur als Anzahl. Ohne bekannten
  Uplink nur an Ports mit genau einer MAC.
- **Datenschutz:** die Tabelle bleibt im Coordinator (`fdb_table()`), `data` und Diagnose
  enthalten nur Anzahlen je Port und den Status.
- **Abschalten:** Optionen des Switches → „Ports automatisch zuordnen“.

## Grenzen

- **Nur lesend.** Keine Port-Schalter, kein PoE, kein VLAN-Schreiben.
- **Nur SNMP v2c.** Kein SNMP v3; die Community geht unverschlüsselt über das Netz.
- **Kein LLDP:** der TL-SG3424 beantwortet die LLDP-MIB nicht. Welcher Router an welchem Port
  steckt, kann der Switch nicht melden.
- **Keine MAC-Tabelle über die Standard-MIBs:** BRIDGE-MIB und Q-BRIDGE-MIB liefern beim
  TL-SG3424 keine Adresstabelle. Seit 1.57.0 wird die private Tabelle des Switches für die
  automatische Port-Belegung gelesen (oben); andere Modelle brauchen weiter die
  **Port-Belegung manuell** in den Optionen. Kabelgebundene Geräte, die nur aus DHCP-Leases
  bekannt sind, haben keinen Client-Knoten und erscheinen am Port nur als Anzahl.
- Der Anschluss Gateway → Switch ist nur „gemessen“, wenn die Adresstabelle des Gateways die
  Switch-MAC an einem Port zeigt; das kann selten oder nie der Fall sein. Dann trägt die
  manuelle Angabe.
- Ein Router (außer dem Gateway), der bei zwei Switches eingetragen ist, wird bei beiden
  ignoriert; der Dialog prüft das nicht.
- Geprüft gegen einen simulierten Switch (`tests/snmp_switch_kit.py`, nach den Messwerten des
  echten TL-SG3424) und HA-Core im Test; die Abnahme am echten Switch in einer echten
  Home-Assistant-Instanz steht noch aus (Liste „Real-world check“ im Plan, Abschnitt 5).

## Später (nicht in 1.55.0)

- L1: Vorschlag der Port-Belegung durch Vergleich der Verkehrszähler.
- L2: optionale BRIDGE-/Q-BRIDGE-/LLDP-Abfragen für Switches, die sie beantworten.
- ~~L3: automatische Port-Belegung aus der privaten MAC-Tabelle des Switches~~ — ab 1.57.0
  (Abschnitt „Port-Belegung aus der MAC-Tabelle“).
- L4: ARP/Ping vom Gateway zum Switch, um die Adresstabelle des Gateways zu füllen.
