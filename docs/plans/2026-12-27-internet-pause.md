# Plan: Internet-Pause je Gerät

**Stand:** 2026-12-27 · **Phase:** Vorschlag, noch nichts gebaut, Freigabe des Nutzers steht aus.
Herkunft: Punkt 3 in [TODO.md](../../TODO.md), Vergleich mit ähnlicher Software.

## Ziel

Ein Schalter je ausgewähltem Gerät: aus heißt „kein Internet“. Das Heimnetz (Drucker, NAS, Home
Assistant) bleibt erreichbar. Zeitpläne laufen über normale HA-Automationen. Geschaltet wird nur am
Gateway, höchstens 32 Geräte.

**Nicht Ziel:** einzelne Apps oder Webseiten sperren, Geräte aus dem WLAN werfen, Schutz gegen
jemanden, der gezielt umgeht (siehe Grenzen).

## Wie gesperrt wird

Eine eigene nftables-Tabelle auf dem Gateway, getrennt von der Firewall des Routers:

```
table inet ha_pause {
  set paused { type ether_addr; flags timeout; size 32; }
  chain forward {
    type filter hook forward priority filter - 5; policy accept;
    oifname { <WAN-Geräte> } ether saddr @paused meta l4proto tcp reject with tcp reset
    oifname { <WAN-Geräte> } ether saddr @paused reject
  }
}
```

- **Nichts wird dauerhaft gespeichert.** Keine Änderung an `/etc/config/firewall`, also auch keine
  Drift-Meldung im Configuration Manager. Ein Neustart des Routers löscht jede Pause.
- **Jede Pause hat ein Ablaufdatum: 30 Minuten.** Home Assistant verlängert sie spätestens alle
  10 Minuten, solange der Schalter auf „Pause“ steht. Das Ende überwacht der Router-Kernel selbst.
- **Verlängern heißt löschen und neu eintragen** in einem Schritt. Nur erneutes `add` verlängert die
  Zeit nicht (im Versuch gemessen).
- **WAN-Geräte** kommen aus der WAN-Zone der Firewall. Tunnel mit Standardroute (VPN) zeigt die
  Einrichtung an, der Administrator bestätigt die Liste. Ist sie leer oder unklar: keine Einrichtung.

## Was passiert, wenn …

| Fall | Folge |
| :--- | :--- |
| Home Assistant startet neu | Pause läuft weiter, HA liest seinen gemerkten Wunsch und verlängert |
| Home Assistant fällt aus | Internet kommt nach höchstens 30 Minuten von selbst zurück |
| Gateway startet neu | Internet ist zunächst frei, HA setzt die Pause beim nächsten Abruf neu |
| Firewall wird neu geladen | Pause bleibt (eigene Tabelle) |
| Einschalten der Pause schlägt fehl | Schalter bleibt auf „Internet an“, HA zeigt den Fehler |
| Aufheben schlägt fehl | HA verlängert ab sofort nicht mehr; Ende nach höchstens 30 Minuten, Hinweis im Schalter |
| Antwort des Routers unklar | Zustand „unbekannt“, nie als Erfolg gemeldet; Klärung durch Lesen der Tabelle |
| Firmware-Update des Routers | Hilfsprogramm fehlt danach, Internet frei, Hinweis „neu einrichten“ |

**Rückweg, immer möglich:** Schalter an · „Alle Pausen aufheben“ · Funktion in den Optionen
ausschalten (löscht Tabelle und Hilfsprogramm) · ohne HA 30 Minuten warten oder den Router neu
starten. Am Router selbst: `nft delete table inet ha_pause` (bei laufendem HA vorher den Schalter
umlegen, sonst wird die Pause neu gesetzt).

## Rechte und Sicherheit

- **Schmales Hilfsprogramm statt Firewall-Rechten:** ein rpcd-Plugin mit eigenem ubus-Objekt und vier
  Befehlen (`status`, `pause`, `resume`, `clear`). Es nimmt nur eine gültige MAC und eine Dauer bis
  30 Minuten an, keine Regeln und keinen Text. Die ACL bekommt nur diese vier Befehle, kein
  `uci set`, kein freies `file exec`. (Ein root-Login darf am Router weiterhin alles.)
- **Einrichtung als kritische Aktion** wie das ACL-Angebot des Core: Antrag, Anzeige der Dateien,
  Freigabe durch einen Admin, SSH nur mit bestätigtem Host-Key, Sicherung und Rückweg im Audit.
- **Nie auswählbar:** Home Assistant, alle Router, Access Points und Switches sowie deren MACs.
  Geprüft beim Auswählen und vor jedem Schalten. Steht hinter einer MAC ein Repeater, würden sonst
  alle Geräte dahinter gesperrt.
- **Wer schalten darf:** Administratoren und Automationen; andere HA-Benutzer nur, wenn ein
  Administrator es erlaubt. Sonst hebt ein Kind mit eigenem HA-Zugang die Pause selbst auf.
- **Audit:** jedes Schalten mit Benutzer oder Automation, Ergebnis und Pseudonym des Geräts, ohne MAC
  und Namen. Verlängerungen nur als Zähler.
- **Sperre mit Self-Healing** wie bei den vorhandenen Knöpfen (`heal_guard.async_manual_action`);
  Aufheben ist immer erlaubt.
- **Auslieferungs-Riegel** wie bei Self-Healing: eine Konstante im Code bleibt `False`, bis die
  Abnahme an einem echten Router bestanden ist. Option zusätzlich standardmäßig aus.

## Grenzen, die der Nutzer sehen muss

- Mobilfunk am Handy und fremde WLANs lassen sich nicht sperren.
- Wechselt ein Gerät seine private MAC oder steckt es am Kabel statt im WLAN, gilt die Pause für die
  neue MAC nicht. Einem Eintrag lassen sich deshalb mehrere MACs zuordnen.
- **Flow-Offloading:** beschleunigte Verbindungen laufen an der Forward-Kette vorbei
  ([Kernel-Doku](https://docs.kernel.org/6.6/networking/nf_flowtable.html)). Laufende Verbindungen
  können also weiterlaufen. Vor dem Bau der Oberfläche klären: gezielt über `conntrack` beenden oder
  die Funktion bei eingeschaltetem Offloading nicht anbieten.
- Nur OpenWrt mit nftables (fw4, ab 22.03) und nur, wenn das Gateway wirklich routet.

## Versuch vom 2026-12-27

Simuliertes Netz aus vier Linux-Netzwerk-Namensräumen (Kind, anderes Gerät, Gateway, Internet),
Kernel 6.18, nftables 1.0.9, IPv4 mit TCP. Kein OpenWrt, kein echter Router.

| Prüfung | Ergebnis |
| :--- | :--- |
| Neue Verbindung ins Internet bei Pause | abgewiesen |
| Laufende Verbindung bei Pause | sofort beendet |
| Heimnetz des Geräts, Internet eines anderen Geräts | geht weiter |
| Firewall-Tabelle `fw4` gelöscht und neu angelegt | Pause bleibt |
| Niemand verlängert (HA-Ausfall) | Internet nach Ablauf von selbst wieder da |
| Aufheben | sofort wieder da |
| `add` auf einen vorhandenen Eintrag | verlängert **nicht**; löschen und neu eintragen schon |

**Nicht geprüft:** IPv6 (im Testkernel aus), UDP/QUIC, Flow-Offloading (fehlt im Testkernel),
rpcd-Plugin, echtes OpenWrt.

## Tests

1. **Reine Logik** (pytest): Zustände, Verlängern, Ausschlüsse, Uhrsprung, HA-Neustart.
2. **Simulierter Router** (`tests/full_router_kit.py`): Plugin mit Ablaufzeit, dazu Zeitüberschreitung,
   Abbruch nach dem Senden, fehlende Rechte, Router-Neustart, fehlendes Plugin. Die aufgezeichnete
   Aufrufliste belegt: Funktion aus = kein zusätzlicher Aufruf.
3. **Echtes nftables im Testnetz:** der Versuch oben als Test, dazu das Plugin mit falschen Eingaben.
4. **Echtes OpenWrt in einer virtuellen Maschine** (x86): rpcd, ACL, fw4-Neuladen, Neustart, IPv6, UDP,
   Flow-Offloading, Speicherverbrauch von rpcd bei vielen Aufrufen.
5. **Ein echtes Gateway,** erst nach 1–4 und mit ausdrücklicher Freigabe des Nutzers, mit einem
   Testgerät. Danach Entscheidung über den Riegel.

## Pakete (je ein PR)

1. Hilfsprogramm und nftables-Teil mit Tests der Stufe 3
2. Modell, Speicher und Router-Aufrufe in `api.py`, Stufen 1 und 2
3. Prüfung in der virtuellen Maschine, Entscheidung zu Flow-Offloading
4. Einrichtung, Rechte, Audit
5. Schalter, Auswahl der Geräte, Anzeige in „Einfach“ und „Experte“, Nutzerdoku, Blueprint „Nachtruhe“
6. Abnahme am echten Router (nur mit Freigabe), Riegel

## Verworfen

- **Firewall-Regel per `uci`:** bleibt nach einem HA-Ausfall bestehen und braucht das Recht, die ganze
  Firewall zu ändern.
- **WLAN-Sperre über hostapd:** trennt auch das Heimnetz, wirkt nicht am Kabel, müsste an jedem Access
  Point gesetzt werden.
- **Zeitplan auf dem Router:** doppelt zu HA-Automationen und schwerer zurückzunehmen.
