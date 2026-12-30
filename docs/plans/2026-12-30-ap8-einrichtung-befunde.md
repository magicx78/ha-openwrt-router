# Einrichtung von ap8 über „Entdeckt“: Befunde und Plan (2026-12-30)

**Stand:** Einrichtung geprüft, nichts umgesetzt. **Nächster Schritt:** Paket 1 freigeben.
Version 1.84.0, Home Assistant 2026.12.4. ap8 ist eine FRITZ!Box 7580 mit OpenWrt SNAPSHOT, nur HTTPS mit
selbst signiertem Zertifikat, als Zugangspunkt am Kabel. Das WLAN war auf Wunsch ausgeschaltet.

Kennzeichnung: **verifiziert** = in Home Assistant, im Code oder in einem Lauf gesehen, **Vermutung** = nicht geprüft.

## Ergebnis

Die Einrichtung lief ohne Fehler durch. Danach zeigte Home Assistant aber einen falschen WLAN-Zustand (B1).

| Schritt | Ergebnis |
| :--- | :--- |
| Karte „Entdeckt“ | da, zeigt statt eines Namens zweimal die IP-Adresse (B4) |
| Anmeldung | angenommen, weiter mit `rights_partial` („Fast alles klappt“) |
| Rechteprüfung vorher | ❌ Verbundene WLAN-Geräte, WLAN-Signalstärke, Systeminformationen; alle Pflichtfunktionen ✅ |
| „Rechte einrichten“ | höchstens 18 s, danach „Fertig eingerichtet“; nur „Verbundene WLAN-Geräte“ blieb ❌ (B3) |
| Abschluss | höchstens 13 s, Eintrag geladen, Karte weg, kein zweiter Eintrag |

Geprüft etwa zwei Minuten nach dem Abschluss, **verifiziert**:

- 9 Einträge (vorher 8), alle geladen; genau ein neues Gerät mit richtigem Namen, Modell und Firmware.
- 70 Entitäten, keine „unavailable“, keine mit Endung `_2`. ap7 hat 73: dieselben 70 Arten und drei Geräte-Tracker.
- Zahl der Entitäten der anderen Einträge unverändert, Netz-Ampel grün.
- Topologie-Daten: ap8 hängt am Gateway, erkannt über LLDP, Sicherheit „hoch“.
- Log der Integration: nur der bekannte Hinweis zum Benutzer `root`, kein Fehler, kein Reparaturhinweis.
- Diagnosedatei: Suche nach IP-, MAC-Adressen, WLAN- und Router-Namen ohne Treffer, Zugangsdaten geschwärzt.

## Befunde

### B1 – WLAN-Schalter stehen auf „an“, obwohl der Funk aus ist (hoch)

- **Beleg (verifiziert):** Alle 8 WLAN-Schalter von ap8 melden „an“. Der Router war kurz zuvor per SSH mit
  `disabled=1` an beiden Radios gelesen worden, und ap8 meldet keine WLAN-Schnittstelle und keine Sendeleistung.
- **Ursache (verifiziert, lokal nachgestellt):** `_parse_uci_wireless` wertet nur `disabled` am Netz (`wifi-iface`) aus,
  nicht am Radio (`wifi-device`): `api.py:7223-7224`. `_parse_wireless_status` hat dieselbe Lücke (`api.py:7119`).
  Der dritte Leseweg macht es richtig (`api.py:3131-3134`); deshalb fehlt ap8 korrekt im Kanalplan.
- **Folgen:** Falsch sind auch „Topology Status“ (8 aktive Schnittstellen). Aus dem Code gelesen, nicht ausgelöst:
  Gäste-WLAN (`guest_wifi.py:254`), „Mein Internet geht nicht“ (`internet_help.py:272`), LLM-Ausgabe
  (`llm_actions.py:172`). Nachtruhe und Urlaubsmodus (`follow_model.py:283`) hielten die Netze für eingeschaltet und
  würden an einem solchen Router unnötig schalten.
- **Vorschlag:** In beiden Funktionen Netz **oder** Radio berücksichtigen, mit `_uci_bool` wie im dritten Weg.
- **Dateien:** `api.py`, `tests/test_api.py`, CHANGELOG.
- **Test:** Radio aus, Netz aus, beides an, in allen Schreibweisen (`1`, `true`, `on`, …) für beide Funktionen. Aufrufliste
  und unique_ids müssen gleich bleiben (`test_wifi_switch_ids_v1492.py`, `test_unique_ids_snapshot_v1494.py`).
  Zusätzlich: Der Wechsel von „an“ auf „aus“ nach dem Update darf „Master folgen“ und Nachtruhe nichts schalten lassen.
- **Aufwand:** klein, mit Review (wirkt auf mehrere Router).

### B2 – „Einschalten“ hilft nicht, wenn das Radio aus ist (mittel)

- **Beleg (verifiziert im Code, nicht am Gerät):** `set_wifi_state` schreibt nur `disabled` am Netz (`api.py`, ab Zeile 3763).
  Das Radio bleibt aus, der Aufruf meldet trotzdem Erfolg. Nach B1 stünde der Schalter dann richtig auf „aus“, ließe
  sich aber nicht einschalten.
- **Vorschlag:** Vor dem Schreiben prüfen und einen klaren Fehler zeigen: „Der Funk (5 GHz) ist am Router ausgeschaltet.“
  Dazu ein Attribut am Schalter. Das Radio nicht still mit einschalten, denn das brächte alle Netze des Bands auf Sendung.
- **Dateien:** `switch.py`, `api.py`, `action_errors.py`, `strings.json`, `translations/`, `follow_engine.py`, `night_engine.py`.
- **Test:** Schalter, „Master folgen“ und Nachtruhe mit ausgeschaltetem Radio: kein Schreibaufruf, sichtbarer Grund.
- **Aufwand:** mittel. Gehört direkt nach B1.

### B3 – Rechteprüfung kennt nur zwei WLAN-Schnittstellennamen (mittel)

- **Beleg (verifiziert):** `check_capabilities` fragt nur `hostapd.phy0-ap0` und `hostapd.phy1-ap0` (`api.py:2228-2230`).
  ap7, gleiche Plattform wie ap8, nennt seine Schnittstellen `wl0-ap0` und `wl1-ap0`.
- **Folge:** Auf solchen Geräten bleibt „Verbundene WLAN-Geräte“ auch bei laufendem WLAN ❌ (aus dem Code gefolgert). Bei ap8
  war das ❌ wegen des ausgeschalteten WLANs zu erwarten, der Dialog erklärt es aber im letzten Schritt nicht.
- **Vorschlag:** Die vorhandenen `hostapd.*`-Objekte ermitteln und das erste fragen. Gibt es keins, weil das WLAN aus ist,
  „ℹ️ WLAN ist ausgeschaltet“ statt ❌ zeigen.
- **Dateien:** `api.py`, `setup_guide.py`, `config_flow.py`, `docs/setup-guide.md`.
- **Test:** Namen `phy0-ap0`, `wl0-ap0`, frei vergebener Name, kein hostapd, fehlendes Recht.
- **Aufwand:** klein bis mittel.

### B4 – Karte zeigt nur die IP-Adresse (niedrig)

- **Beleg (verifiziert):** Kartentitel und Dialogtext nennen die Adresse als Namen und noch einmal als Adresse. Bei der
  Erkennung über den Hersteller kommt der Name nur aus einem DHCP-Lease (`discovery_candidates.py`, `vendor_candidates`),
  ein Router mit fester Adresse hat keinen. Danach gilt `name = … or ip` (`config_flow.py`, `_async_discovered`).
- **Vermutung:** Der LLDP-Nachbar war schon da, hatte aber keine Verwaltungsadresse und wurde verworfen
  (`candidates_of_router`, `if ip is None: continue`). Vor der Umsetzung an den Poll-Daten des Gateways prüfen.
- **Vorschlag:** Bei der Hersteller-Erkennung den Namen auch über die MAC aus den LLDP-Nachbarn nehmen. Ohne Namen den
  Hersteller zeigen („OpenWrt-Router (AVM)“) und im Text die Adresse nur einmal nennen.
- **Dateien:** `discovery_candidates.py`, `config_flow.py`, `strings.json`, `translations/`, `docs/discovery.md`.
- **Test:** `tests/test_discovery_scout.py`: Name aus LLDP ohne Verwaltungsadresse, Name aus Lease, kein Name.
- **Aufwand:** klein.

### B5 – Router-Passwort lässt sich nicht vorab ändern (mittel)

- **Ablauf heute (verifiziert im Code):** Nach drei abgelehnten Abfragen (`coordinator.py:1447-1454`), beim Laden sofort
  (`__init__.py:593`), öffnet Home Assistant die Neuanmeldung `reauth_confirm`. Ersetzt wird nur das Passwort,
  der Eintrag lädt neu, Optionen und Entitäten bleiben.
- **Lücken:** Es gibt kein „Neu konfigurieren“ (`supports_reconfigure: false`). Kein Test prüft, dass das neue Passwort
  gespeichert wird (`data_updates` kommt in `tests/` nicht vor).
- **Vorschlag:** Zuerst den fehlenden Test, dann `async_step_reconfigure` für Passwort und Benutzer mit Prüfung vor dem Speichern.
- **Dateien:** `config_flow.py`, `strings.json`, `translations/`, `tests/test_config_flow.py`, `docs/setup-guide.md`.
- **Test:** richtiges und falsches Passwort, Router nicht erreichbar, Optionen und unique_id unverändert, Switch ausgenommen.
- **Aufwand:** Test klein, Dialog mittel.

### B6 – Kleinigkeiten (niedrig)

- Der Dialog zeigt „FRITZBox“ statt „FRITZ!Box“: `_clean` entfernt Markdown-Zeichen (`config_flow.py:771-778`).
  Vorschlag: Zeichen maskieren statt löschen. Aufwand klein.
- `docs/setup-guide.md` sagt „noch nicht an echten Routern“ geprüft. Der Weg „Entdeckt“ mit „Rechte einrichten“ ist es jetzt,
  das Vergeben eines Passworts nicht. Aufwand klein.

## Verbesserung: Optionen für neue Router

ap8 startete mit leeren Optionen, also den Vorgaben. Gegenüber ap7 sind dadurch tägliche Konfigurations-Backups und
Zeitreise aus, und der Dialog sagt das nicht. Vorschlag: im letzten Schritt anbieten, „Einstellungen wie bei …“ von einem
vorhandenen Router zu übernehmen, ohne schreibende Funktionen. Aufwand mittel.

Für die Anlage selbst, **nur Vorschlag, nicht gesetzt**: bei ap8 Backups (täglich, mit Prüfung auf Abweichungen) und Zeitreise
einschalten. ap8 erst dann als Folge-Router des Gateways wählen, wenn sein WLAN laufen soll.

## Reihenfolge

1. **Paket 1:** B1 und B2, dazu der fehlende Test aus B5.
2. **Paket 2:** B3, B4, B6 (alles im Einrichtungsdialog).
3. **Paket 3:** „Neu konfigurieren“ aus B5 und Optionen für neue Router.

Bis Paket 1 ausgeliefert ist: WLAN-Schalter von ap8 nicht benutzen, ihre Anzeige ist falsch.
Jedes Paket zieht CHANGELOG, TODO und die genannten Dokumente nach. `TODO.md` ist mit diesem Plan noch nicht geändert.

## Nicht geprüft

- WLAN-Clients und Funk-Daten, weil das WLAN aus ist; damit auch B3 bei laufendem WLAN.
- Radios von ap8 nach der Einrichtung per SSH. Dafür, dass sie aus sind, sprechen die fehlenden Schnittstellen.
- Aussehen im Panel „Netzwerk“; das Werkzeug für Bildschirmfotos öffnet nur Dashboards.
- Verhalten nach einem Neustart von Home Assistant und über mehrere Stunden.
- Passwortwechsel und WLAN-Schalter am Gerät, beides nur im Code gelesen.
- Ob Nachtruhe oder automatische Kanalwahl auf der Anlage eingeschaltet sind.
