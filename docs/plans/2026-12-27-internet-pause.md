# Plan: Internet-Pause je Gerät

**Stand:** 2026-12-27 · **Phase:** Der Nutzer hat am 2026-12-27 „Ja, so bauen“ gewählt (vorerst nur mit
simulierten Routern). Pakete 1 bis 5 gebaut, durch `pause_engine.PAUSE_RELEASED = False` gesperrt.
Nichts davon war an einem echten Router.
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
- **Jede Pause hat ein Ablaufdatum: 30 Minuten.** Home Assistant verlängert sie nach
  etwa 10 Minuten (spätestens 15), solange der Schalter auf „Pause“ steht. Das Ende überwacht der Router-Kernel selbst.
- **Verlängern heißt löschen und neu eintragen** in einem Schritt. Nur erneutes `add` verlängert die
  Zeit nicht (im Versuch gemessen).
- **WAN-Geräte** sind die WAN-Zone der Firewall und jedes Gerät mit Standardroute (VPN-Tunnel). Das
  Hilfsprogramm liest sie bei jedem Setzen und Verlängern neu. Findet es keines, lehnt es ab.
- **Laufende Verbindungen** des Geräts löscht das Hilfsprogramm beim Pausieren aus der
  Verbindungstabelle (`/proc/net/nf_conntrack`, OpenWrt-Kernel). Nötig bei Flow-Offloading.

## Was passiert, wenn …

| Fall | Folge |
| :--- | :--- |
| Home Assistant startet neu | Pause läuft weiter, HA liest seinen gemerkten Wunsch und verlängert |
| Home Assistant fällt aus | Internet kommt nach höchstens 30 Minuten von selbst zurück |
| Gateway startet neu | Internet ist zunächst frei, HA setzt die Pause beim nächsten Abruf neu |
| Firewall wird neu geladen | Pause bleibt (eigene Tabelle) |
| Einschalten der Pause schlägt fehl | HA zeigt den Fehler und merkt sich keine Pause; der Schalter ist „unbekannt“, bis der Router wieder antwortet |
| Aufheben schlägt fehl | HA verlängert ab sofort nicht mehr; Ende nach höchstens 30 Minuten, Hinweis im Schalter |
| Antwort des Routers unklar | Zustand „unbekannt“, nie als Erfolg gemeldet; Klärung durch Lesen der Tabelle |
| Firmware-Update des Routers | Hilfsprogramm fehlt danach, Internet frei, Hinweis „neu einrichten“ |

**Rückweg, immer möglich:** Schalter an · „Internet-Pause vom Router entfernen“ im
Panel (löscht Tabelle und Hilfsprogramm) · ohne HA 30 Minuten warten oder den Router neu
starten. Am Router selbst: `nft delete table inet ha_pause` (bei laufendem HA vorher den Schalter
umlegen, sonst wird die Pause neu gesetzt).

## Rechte und Sicherheit

- **Schmales Hilfsprogramm statt Firewall-Rechten:** ein rpcd-Plugin mit eigenem ubus-Objekt und vier
  Befehlen (`status`, `pause`, `resume`, `clear`). Es nimmt nur eine gültige MAC und eine Dauer bis
  30 Minuten an, keine Regeln und keinen Text. Die ACL bekommt nur diese vier Befehle, kein
  `uci set`, kein freies `file exec`. (Ein root-Login darf am Router weiterhin alles.)
- **Einrichtung als kritische Aktion** wie das ACL-Angebot des Core (`pause_install.py`): Ein Admin
  sieht die Dateien und stimmt zu. Die Zustimmung gilt einmal, für diesen Router und genau diesen
  Inhalt. SSH nur mit bestätigtem Host-Key, Rückweg im Audit. Geschrieben werden zwei eigene Dateien
  (`pause_files.py`): das Hilfsprogramm und eine eigene ACL-Datei; die ACL der Integration bleibt
  unverändert. Fremde Dateien an diesen Stellen werden nie ersetzt oder gelöscht.
- **Home Assistant selbst:** geschützt sind die Netzwerkkarten seines Rechners und die Adresse, von der
  sich Home Assistant bei der Einrichtung am Gateway gemeldet hat (wichtig in einem Container ohne
  Host-Netz). Steht Home Assistant hinter einem weiteren Router, gibt es diese zweite Adresse nicht.
- **Nie auswählbar:** Home Assistant, alle Router, Access Points und Switches sowie deren MACs.
  Geprüft beim Auswählen und vor jedem Schalten. Steht hinter einer MAC ein Repeater, würden sonst
  alle Geräte dahinter gesperrt.
- **Wer schalten darf:** Administratoren und Automationen; andere HA-Benutzer nur, wenn ein
  Administrator es erlaubt. Sonst hebt ein Kind mit eigenem HA-Zugang die Pause selbst auf.
- **Audit:** jedes Schalten mit Benutzer oder Automation und Ergebnis, ohne Angabe des Geräts. Welches
  Gerät es war, zeigt der Schalter im HA-Logbuch. Verlängerungen erscheinen nicht.
- **Sperre mit Self-Healing** wie bei den vorhandenen Knöpfen (`heal_guard.async_manual_action`);
  Aufheben ist immer erlaubt.
- **Auslieferungs-Riegel** wie bei Self-Healing: eine Konstante im Code bleibt `False`, bis die
  Abnahme an einem echten Router bestanden ist. Option zusätzlich standardmäßig aus.

## Grenzen, die der Nutzer sehen muss

- Mobilfunk am Handy und fremde WLANs lassen sich nicht sperren.
- Wechselt ein Gerät seine private MAC oder steckt es am Kabel statt im WLAN, gilt die Pause für die
  neue MAC nicht. Einem Eintrag lassen sich deshalb mehrere MACs zuordnen.
- **Hardware-Offloading** (in der Firewall einstellbar) ist nicht geprüft. Mit Software-Offloading
  endet eine laufende Verbindung sofort (siehe Prüfung).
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

## Prüfung auf echtem OpenWrt (virtuelle Maschine, 2026-12-27)

OpenWrt 25.12.7 x86-64 (Kernel 6.12, nftables 1.1.6) in QEMU mit simulierten Geräten,
wiederholbar mit `scripts/openwrt_vm_test.py`:

- TCP und UDP ins Internet gesperrt, Heimnetz und andere Geräte nicht; laufende Verbindung beendet.
- Pause übersteht den Neustart der Firewall und des WAN, endet nach Ablauf und nach einem
  Router-Neustart.
- **Flow-Offloading:** Ohne Zutun lief eine beschleunigte Verbindung trotz Pause weiter (gemessen).
  Seit das Hilfsprogramm die Verbindungen des Geräts löscht, endet sie sofort.
- Falsche MAC, Befehle in der MAC und falsche Zeiten werden abgelehnt; höchstens 32 Geräte.
- Einrichten und Entfernen mit denselben Befehlen wie in Home Assistant, über den SSH-Server des Routers.
  Nach dem Entfernen bleibt nichts zurück, auch eine laufende Pause endet.

Von Hand in derselben Maschine geprüft, nicht Teil des Skripts: IPv6 gesperrt und wieder frei; ein
Benutzer mit nur diesen vier Rechten darf pausieren, ein anderer und ein Aufruf ohne Anmeldung nicht;
80 Aufrufe ließen den Speicher von rpcd unverändert (knapp 2 MB).

**Nicht geprüft:** OpenWrt 22.03 bis 24.10, Hardware-Offloading, PPPoE, VPN als Standardroute, echte
Router.

## Tests

1. **Reine Logik** (pytest): Zustände, Verlängern, Ausschlüsse, Uhrsprung, HA-Neustart.
2. **Simulierter Router** (`tests/full_router_kit.py`): Plugin mit Ablaufzeit, dazu Zeitüberschreitung,
   Abbruch nach dem Senden, fehlende Rechte, Router-Neustart, fehlendes Plugin. Die aufgezeichnete
   Aufrufliste belegt: Funktion aus = kein zusätzlicher Aufruf.
3. **Echtes nftables im Testnetz:** der Versuch oben als Test, dazu das Plugin mit falschen Eingaben.
4. **Echtes OpenWrt in einer virtuellen Maschine** (x86), siehe oben. Ersetzt Stufe 3.
5. **Ein echtes Gateway,** erst nach 1–4 und mit ausdrücklicher Freigabe des Nutzers, mit einem
   Testgerät. Danach Entscheidung über den Riegel.

## Pakete

1. ✅ Hilfsprogramm `router_files/ha_openwrt_pause`
2. ✅ Modell, Speicher und Router-Aufrufe (`pause_model.py`, `pause_engine.py`, `api.py`), Stufen 1 und 2
3. ✅ Prüfung in der virtuellen Maschine; Flow-Offloading gelöst, siehe oben
4. ✅ Einrichtung und Entfernen, Rechte, Audit, Schutz für Home Assistant selbst
5. ✅ Karte im Panel („Einfach“ und „Experte“) mit Zustimmung, Entfernen, Auswahl der Geräte und Hinweis,
   wenn das Hilfsprogramm nach einem Firmware-Update fehlt; Schalter, [Anleitung](../internet-pause.md),
   Blueprint „Nachtruhe“. Im Panel statt im Optionsdialog, weil Home Assistant dort den Benutzer nicht nennt
6. Abnahme am echten Router (nur mit Freigabe), Riegel

## Verworfen

- **Firewall-Regel per `uci`:** bleibt nach einem HA-Ausfall bestehen und braucht das Recht, die ganze
  Firewall zu ändern.
- **WLAN-Sperre über hostapd:** trennt auch das Heimnetz, wirkt nicht am Kabel, müsste an jedem Access
  Point gesetzt werden.
- **Zeitplan auf dem Router:** doppelt zu HA-Automationen und schwerer zurückzunehmen.
