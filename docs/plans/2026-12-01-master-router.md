# Plan: Master-Router (WLAN-Netze folgen einem Router)

## Status

- **Stand:** 2026-12-01 · **Phase:** P1–P4 erledigt, PR offen
- **Branch/PR:** `feature/master-router` (ein PR für P1–P4) · Basis: `origin/main` @ 6193430 (mit „Switch-Warnungen", PR #101)
- **Erledigt:** P1 (reine Logik), P2 (Engine, Hook, Verdrahtung), P3 (Options-Dialog, Texte en/de), P4 (Diagnose, README, CHANGELOG unter „Unreleased") · **Offen:** P5 (Hardware-Probe, nur mit Freigabe) und die Versionsnummer 1.55.0 (Release-PR macht der Master)
- **Blocker:** keine. F1–F10 entschieden (Nutzer); zwei Folgefragen am 2026-12-01 vom Master entschieden: Abweichung von Hand am Folger nur als Attribut `differs`, kein Reparaturhinweis; Bestätigungsfenster bleibt 300 s, Prüfung in P5.
- **Nächster Schritt:** Review und Merge des PR; danach P5 nur mit ausdrücklicher Freigabe der Schaltprobe.

## Wunsch des Nutzers (wörtlich)

> „würde gerne noch ein Feature bauen, dass man wenn man mehrere router hat, einen "master " router aussuchen der dann alle anderen steuert z. b. gateway ist master mache guest wlan aus dann ist bei allen das gast netz aus. dazu wär schön, wenn man bei Master dann auswählen könnte, welche Router folgen sollen"

## Problem und Zielverhalten

Heute hat jeder Router eigene WLAN-Schalter (`switch.<ssid>_<band>` je Config-Entry). Wer das
Gast-WLAN im ganzen Haus abschalten will, muss jeden Router einzeln schalten oder sich eine
Gruppe/Automation bauen. Danach soll gelten: Ein Router wird in seinen Optionen zum **Master**
gemacht, dort wählt man die **Folge-Router** und die **Netze (SSIDs)**, die folgen sollen.
Schaltet man ein solches Netz am Master, schalten die Folge-Router dasselbe Netz gleich. Wo das
nicht klappt (Router offline, Netz fehlt, Reparatursperre), sieht man das am Master-Schalter
und – bei echten Fehlern – als Reparaturhinweis; ein zurückkehrender Router wird nachgezogen.

**Nicht-Ziele (V1):**
- Keine Dienste (`dnsmasq`, `firewall`, `network`, `wpad` …) und keine ganzen Radios folgen lassen
  (Aussperr-Gefahr, siehe Risiken). Kein Abgleich von SSID-Namen, Passwörtern, Kanälen.
- Keine Darstellung im Topologie-Panel (kein Frontend-Build, kein `_PANEL_VERSION`-Sprung).
- Keine dauerhafte Durchsetzung (Folger werden nicht bei jedem Poll „zurückgezwungen").
- Keine Ketten (Master → Folger → Folger) und kein Router, der zugleich Master und Folger ist.
- Keine neue Entität in V1 (damit keine neuen unique_ids, siehe F7).

## Akzeptanzkriterien

- [ ] AK1 Options-Dialog eines Routers bietet „Master für andere Router" an; ist es an, folgt ein
  zweiter Schritt mit Mehrfachauswahl der Folge-Router und der zu folgenden Netze. Angeboten
  werden nur andere geladene **Router**-Einträge (keine SNMP-Switch-Einträge, nicht der Master
  selbst, keine anderen Master, keine Folger eines anderen Masters).
- [ ] AK2 Schalten eines ausgewählten Netzes am Master über HA schaltet dasselbe Netz auf allen
  erreichbaren Folgern, die es haben, in denselben Zustand; der Master-Schalter selbst verhält
  sich zeitlich und in seinen Router-Aufrufen genau wie in 1.54.0.
- [ ] AK3 Folger offline / Netz nicht vorhanden / nicht schaltbar (kein UCI-Abschnitt) /
  Reparatursperre / Fehler: wird pro Folger im Attribut des Master-Schalters ausgewiesen, im Log
  einmal gemeldet; offline/Fehler/Sperre zusätzlich als Reparaturhinweis am Master, der von
  selbst verschwindet, sobald alle Folger übereinstimmen.
- [ ] AK4 Ein offline gewesener Folger wird beim ersten erfolgreichen Poll nach der Rückkehr auf
  den zuletzt vorgegebenen Zustand gezogen (einmal, Höchstalter siehe F3).
- [ ] AK5 Keine Endlosschleife und kein Doppelschalten: ein Folger-Schaltvorgang löst nie eine
  weitere Weitergabe aus; der Poll nach einem HA-Schaltvorgang am Master löst keine zweite
  Weitergabe aus; nach HA-Neustart löst der erste Poll nichts aus.
- [ ] AK6 Ein Netz, das irgendein Router der Flotte als **Uplink** (STA/Client-Modus) nutzt, kann
  nicht als Folge-Netz gewählt werden (Fehler im Dialog).
- [ ] AK7 Feature aus (Standard): keine einzige Änderung an Poll-Aufrufen, Schalt-Aufrufen und
  unique_ids — `tests/test_wifi_switch_ids_v1492.py` und `tests/test_unique_ids_snapshot_v1494.py`
  bleiben unverändert grün; mit Feature an ebenfalls dieselben 130 unique_ids und dieselbe
  Poll-Aufrufliste.
- [ ] AK8 Jeder Folger-Schaltvorgang läuft über `heal_guard.async_manual_action` (Sperre + ein
  Audit-Eintrag pro Router, mit dem Context des auslösenden Nutzers).

## Befunde im Code (verifiziert, Stand `origin/main` 810654e)

- `switch.py:113–266` – `OpenWrtWifiSwitchEntity`; unique_id `"{entry_id}_wifi_ssid_{uci_section or ifname}"`
  (`switch.py:151–152`). Schalten: `api.set_wifi_state(uci_section, enabled)` in
  `async_manual_action(...)`, danach `coordinator.async_request_refresh()` (`switch.py:222–266`).
  **Ohne UCI-Abschnitt wird nicht geschaltet** (nur Warnung, `switch.py:230–234`).
- `switch.py:57` – `PARALLEL_UPDATES = 1`: eine Schaltaktion pro Router gleichzeitig.
- `api.py:2999–3070ff.` – `set_wifi_state`: `uci set wireless.<section>.disabled`, `uci commit`,
  dann `reload_wifi(applied_by_commit=True)` (`network.reload`, `api.py:3872–3890`), SSH-Fallback
  bei gesperrtem UCI. Jeder Aufruf = ein Commit + ein Reload pro Router.
- `api.py:5656–5678` – iwinfo-Weg: `RADIO_KEY_ENABLED: True` („iwinfo only shows up interfaces"),
  `RADIO_KEY_UCI_SECTION: ""` → solche Router sind heute schon **nicht schaltbar**, und ein
  ausgeschaltetes Netz ist dort **unsichtbar** (kann nie wieder eingeschaltet werden).
- `api.py:5696–5757` – `_parse_uci_wireless` (UCI-Weg, laut v1492-Test der Weg der echten Router)
  liefert **kein** `RADIO_KEY_MODE` → STA-Uplinks („uplink" im v1492-Modell) sind in
  `wifi_radios` nicht von AP-Netzen zu unterscheiden.
- `api.py:2444–2500` – `_ap_interfaces_from_uci` liefert `RADIO_KEY_MODE` (`mode_uci`) **und**
  `RADIO_KEY_UCI_SECTION`; `coordinator.py:885` pollt `ap_interfaces` immer,
  `coordinator.py:899` zusätzlich `sta_interfaces` → Modus und Uplinks sind ohne neuen
  Router-Aufruf aus vorhandenen Coordinator-Daten ableitbar.
- `const.py:240` – `GUEST_SSID_KEYWORDS = ("guest", "gast", "visitor", "public", "hotspot")`,
  `RADIO_KEY_IS_GUEST` je Radio → gute Vorauswahl der Netze.
- `const.py:134` – `is_switch_entry()`: SNMP-Switch-Einträge liegen in derselben Domain und
  müssen aus der Folger-Auswahl raus.
- `const.py:667` – `DEFAULT_SERVICES` enthält `network`, `firewall`, `wpad`, `dropbear` →
  Folgen lassen wäre ein Aussperr-Risiko.
- `config_flow.py:168–335` – `OpenWrtOptionsFlow.async_step_init`: **ein** Formular, Optionen werden
  gemischt (`{**opts, **user_input}`), Wirkung direkt ohne Update-Listener und ohne Reload
  (Kommentar: Update-Listener kollidiert mit Reauth, ab HA 2026.12 ein Fehler).
- `config_flow.py:887–914` – `_write_time_machine_through`: Muster für Optionen über Einträge hinweg.
- `heal_guard.py:500–535` – `async_manual_action(hass, entry_id, action, target, context)`:
  verweigert bei laufender Reparatur (`HomeAssistantError repair_running`), schreibt einen
  Audit-Eintrag, nie SSID-Namen im Audit.
- `issues.py:110/131` – `async_raise_issue` / `async_clear_issue` vorhanden (nicht persistent).
- `__init__.py:156–171,535` – `entry.runtime_data = OpenWrtRuntimeData(api, coordinator)` →
  Folger-API und -Coordinator sind über `hass.config_entries.async_get_entry(id).runtime_data`
  erreichbar, ohne `api.py` anzufassen.
- `tests/test_wifi_switch_ids_v1492.py:252–264` – prüft unique_ids und genau einen
  `set_wifi_state("lan_5g", enabled=False)` beim Schalten; `tests/test_unique_ids_snapshot_v1494.py`
  – 130 unique_ids eines Gateways.
- **Annahme:** `ap_interfaces` trägt auf dem iwinfo-Weg keine `uci_section` (dort ohnehin nicht
  schaltbar) – in P1 per Test gegen `full_router_kit.py` festhalten.
- **Annahme:** `network.reload` nach `uci commit wireless` startet je nach OpenWrt-Version das
  ganze Radio neu (alle SSIDs auf dem Band kurz weg). Lesend nicht prüfbar, nur bei einer vom
  Nutzer freigegebenen Schaltprobe.

## Bewertung: Wie wird „dasselbe Netz" über Router hinweg erkannt?

| Schlüssel | Vorteile | Nachteile |
|---|---|---|
| unique_id / UCI-Abschnitt | eindeutig je Router | Abschnittsnamen sind pro Router frei (`guest_2g`, `wifinet2` …) → über Router hinweg wertlos |
| **SSID allein** | entspricht „das Gastnetz"; Gast nur 2,4 GHz am Master, 2,4+5 GHz am Folger → beide aus | Master hat `Home` auf 2,4 und 5 GHz getrennt: 5 GHz aus würde beim Folger beide Bänder ausschalten |
| SSID + Band strikt | präzise | Folger mit `Gast` auf 5 GHz (Master nur 2,4 GHz) bliebe an → widerspricht dem Wunsch |
| **SSID, bandgenau wo der Master das Band auch hat (Empfehlung)** | Gast-Fall wie gewünscht; `Home`-5-GHz-Fall präzise | eine Regel mehr, braucht klare Anzeige im Dialog |

Regel (Vorschlag): Schaltet der Master Netz *S* auf Band *B*, schaltet ein Folger alle seine
**AP**-Netze mit SSID *S* auf Band *B*; dazu seine AP-Netze mit SSID *S* auf Bändern, auf denen der
Master *S* gar nicht hat. SSID-Vergleich exakt (Groß-/Kleinschreibung zählt, wie im WLAN).
STA/Mesh-Interfaces (Modus aus `ap_interfaces`, Abschnitt in `sta_interfaces`) werden nie
geschaltet. Gespeichert werden die gewählten Netze als **SSID-Text** (nicht als unique_id); wird
die SSID am Master umbenannt, zeigt der Dialog das Netz als „nicht mehr vorhanden" (Entscheidung, siehe unten).

## Nutzerablauf (Options-Dialog)

```
Einstellungen → Geräte & Dienste → OpenWrt Router → Gateway → Konfigurieren
  [Schritt init]  … bestehende Optionen …
                  [ ] Master für andere Router (WLAN-Netze folgen lassen)      ← einziges neues Feld
  → Absenden; ist das Feld an, folgt:
  [Schritt follow_master]
     Folge-Router   [x] APclient1 [x] AP3 [x] AP4 [ ] AP5 [x] AP6
                    (nicht angeboten: SNMP-Switch, andere Master, Folger anderer Master,
                     deaktivierte Einträge – als Hinweistext genannt)
     Netze          [x] Gast (2,4 GHz)   [ ] Home (2,4 GHz)  [ ] Home (5 GHz)  [ ] IoT (5 GHz)
                    (Vorauswahl: Netze mit is_guest; Uplink-Netze werden abgelehnt)
     Vorschau       „Gast: vorhanden bei AP3, AP4, AP6 · fehlt bei APclient1 · nicht schaltbar: —"
     [ ] Folger jetzt einmal an den Master angleichen            (F6)
  → Fehler im Dialog: kein Folger gewählt / kein Netz gewählt / Uplink-Netz gewählt /
    Router ist bereits Master oder Folger eines anderen Masters.
```

Ausschalten: Häkchen „Master für andere Router" weg → Folger-Liste bleibt gespeichert, wirkt aber
nicht (einfaches Wieder-Einschalten). Am Folger-Eintrag ändert sich nichts an den Optionen; sein
WLAN-Schalter zeigt im Attribut `follows: "Gateway"`.

Warum Häkchen + zweiter Schritt statt Menü: `init` ist heute ein einziges Formular; ein Umbau
zum Menü wäre ein Eingriff in die Options-Struktur (Risikoauslöser) und würde mit dem parallelen
Paket in `strings.json` kollidieren. Ein Feld + ein neuer Schritt ist additiv.

## Datenmodell

**Options am Master-Entry** (additiv, keine Config-Entry-Versionsänderung, keine Migration):

| Schlüssel | Typ | Standard | Bedeutung |
|---|---|---|---|
| `follow_master_enabled` | bool | `False` | Feature an diesem Router an |
| `follow_followers` | list[str] | `[]` | `entry_id`s der Folge-Router |
| `follow_networks` | list[str] | `[]` | SSIDs, die folgen |
| `follow_catch_up` | bool | `True` | offline gewesene Folger nachziehen (F3) |

Einzige Wahrheitsquelle ist der Master-Entry; Folger-Einträge werden **nicht** beschrieben (kein
Write-Through wie bei der Time Machine → keine Optionsänderungen an fremden Einträgen). Gelöschte
oder entladene Folger-IDs werden zur Laufzeit übersprungen und beim nächsten Speichern entfernt.
Downgrade: ältere Versionen ignorieren die Schlüssel; der Merge `{**opts, **user_input}` behält sie.

**Laufzeit** (`hass.data[DOMAIN]["follow"]`, ein `FollowController` je HA-Instanz, nicht persistiert):

```python
@dataclass(frozen=True)
class FollowTarget:          # follow_model.py, reine Logik
    follower_entry_id: str
    uci_section: str
    ssid: str
    band: str

class FollowResult(StrEnum): # je Folger und Netz
    OK, UNCHANGED, OFFLINE, NOT_PRESENT, NOT_SWITCHABLE, REFUSED_BUSY, FAILED, PENDING

class FollowController:      # follow_engine.py
    last_commanded: dict[tuple[master_id, ssid, band], bool]   # Kantenerkennung/Dedup
    last_seen_master: dict[tuple[master_id, ssid, band], bool] # für Poll-Kanten (F2)
    pending: dict[(follower_id, uci_section), (bool, timestamp)] # Nachziehen (F3)
    results: dict[master_id, dict[follower_id, dict[ssid, FollowResult]]]
```

Nach HA-Neustart: kein Nachziehen aus dem alten Lauf; der erste Poll setzt nur die Basis. Eine
reine **Lese**-Prüfung „stimmen die Folger mit dem Master überein?" läuft bei jedem Master-Poll
aus Coordinator-Daten (kein Router-Aufruf) und füllt Attribut + Reparaturhinweis.

## Komponenten und Datenfluss

```mermaid
flowchart LR
  U["Nutzer: switch.gast_2_4_ghz (Gateway)"] --> S["switch.py: async_turn_off"]
  S --> G1["heal_guard (Master)"] --> A1["api.set_wifi_state (Master)"]
  S -- "nur bei Erfolg, Hook 1 Zeile" --> F["follow_engine.FollowController.async_propagate"]
  F --> M["follow_model.match_targets (rein)"]
  F --> G2["heal_guard (je Folger)"] --> A2["Folger-api.set_wifi_state (vorhandene Methode)"]
  F --> R["Folger-Coordinator.async_request_refresh"]
  C["Master-Coordinator Poll"] -- "Listener (F2)" --> F
  CF["Folger-Coordinator Poll"] -- "Listener: zurück online → Nachziehen" --> F
  F --> X["Attribut am Master-Schalter · Log · Reparaturhinweis"]
```

**Betroffene Module:**

| Datei | Änderung | Konfliktrisiko mit „Switch-Warnungen" |
|---|---|---|
| `follow_model.py` (neu) | Zuordnung SSID/Band, AP-Filter, Uplink-Erkennung, Validierung Master/Folger | keins |
| `follow_engine.py` (neu) | Controller: Weitergabe, Kanten, Nachziehen, Ergebnisse, Issue | keins |
| `switch.py` | nach erfolgreichem `set_wifi_state` einen Aufruf `follow_engine.async_after_manual_switch(...)`; Attribute `follow`/`follows` (in `_unrecorded_attributes`) | gering |
| `__init__.py` | Controller beim ersten Router-Setup anlegen, Listener je Entry an/abmelden (`entry.async_on_unload`) | gering |
| `config_flow.py` | ein Feld in `init`, Schritt `follow_master` | gering (andere Stelle) |
| `const.py` | `OPTION_FOLLOW_*`, Defaults | gering (Block am Dateiende) |
| `diagnostics.py` | Abschnitt `follow` (entry_ids, Ergebnisse; SSIDs maskiert wie üblich) | keins |
| `strings.json`, `translations/en.json`, `de.json` | Options-Schritt, Fehler, Issue `follow_out_of_sync`, Exception-Texte | **ja** → zuletzt, nach Rebase |
| `issues.py` | **nicht** ändern; `async_raise_issue`/`async_clear_issue` nur importieren, Issue-ID-Helfer in `follow_engine.py` | vermieden |
| `api.py`, `coordinator.py` | **keine Änderung** | — |

Poll-Kosten: **0** zusätzliche Router-Aufrufe (nur vorhandene Coordinator-Daten).
Schaltkosten: pro Folger und betroffenem Netz ein `set_wifi_state` (uci set + commit + reload),
genau wie ein manueller Klick am Folger.
ACL-Änderung: nein (dieselben Rechte wie die bestehenden WLAN-Schalter).

## Ablauf beim Schalten (inkl. Fehlerfälle)

1. Nutzer schaltet „Gast (2,4 GHz)" am Master → bestehender Weg unverändert (Sperre, Audit,
   `set_wifi_state`). Scheitert der Master-Aufruf (Exception oder `False`) → **keine** Weitergabe.
2. Erfolg → Hook prüft: Master-Feature an und SSID in `follow_networks`? Sonst Ende (Feature aus =
   ein Dict-Lookup, kein Verhalten neu).
3. Controller merkt `last_commanded[(master, ssid, band)] = enabled` und startet die Weitergabe
   als Hintergrund-Task (`entry.async_create_background_task`): der Master-Schalter kehrt so schnell
   zurück wie heute.
4. Für jeden Folger (Reihenfolge siehe F8: nacheinander mit kurzer Pause empfohlen):
   - Entry nicht geladen / `runtime_data` fehlt / letzter Poll fehlgeschlagen → `OFFLINE`, `pending` setzen.
   - `match_targets` leer → `NOT_PRESENT` (kein Fehler, kein Issue).
   - Treffer ohne UCI-Abschnitt (iwinfo-Weg) → `NOT_SWITCHABLE` (Issue, weil Nutzer handeln muss).
   - Treffer schon im Zielzustand → `UNCHANGED`, kein Router-Aufruf.
   - sonst je Treffer `async_manual_action(hass, follower_id, WIFI_ENABLE|DISABLE, TARGET_WIFI, context)`
     + `follower_api.set_wifi_state(section, enabled=…)`, Timeout je Folger (z. B. 45 s);
     `HomeAssistantError repair_running` → `REFUSED_BUSY` + `pending`; andere Exception/`False` → `FAILED`
     + `pending`; Erfolg → `OK`, danach `async_request_refresh()` des Folgers.
5. Ergebnisse ins Attribut `follow` des Master-Schalters, eine Log-Zeile pro Weitergabe
   (Info bei Erfolg, Warnung mit Anzahl je Ergebnis, ohne SSID/IP im Klartext gemäß Maskierungsregeln).
6. Issue `follow_out_of_sync_<master_entry_id>` (Warnung) solange ein Folger `OFFLINE`, `FAILED`,
   `REFUSED_BUSY` oder `NOT_SWITCHABLE` hat **oder** die Lese-Prüfung eine Abweichung ohne offenen
   `pending` findet; verschwindet bei Übereinstimmung.
7. **Nachziehen (F3):** Folger-Coordinator meldet erfolgreichen Poll und es gibt `pending` jünger als
   das Höchstalter → einmal schalten (Schritt 4 für diesen Folger), danach `pending` löschen. Schaltet
   der Nutzer den Folger in der Zwischenzeit selbst, wird `pending` verworfen (Nutzer hat entschieden).
8. **Kante vom Router (F2):** Master-Poll zeigt für ein gewähltes Netz einen anderen Zustand als
   `last_seen_master`, **und** der neue Zustand ≠ `last_commanded` → Weitergabe wie ab Schritt 3,
   Context ohne Nutzer (Audit „system"). Erster Poll nach Start/Optionsänderung setzt nur
   `last_seen_master`. Master-Netz `unavailable`/`None` ist keine Kante.

**Schleifenschutz (strukturell):** Folger können keine Master sein (Validierung im Dialog und
zur Laufzeit erneut geprüft); Folger-Schaltvorgänge des Controllers laufen nicht durch den
Switch-Hook, sondern direkt über die Folger-API; der Hook im Switch wird nur für Master-Entities
aktiv. Doppelte Weitergabe nach eigenem Schalten wird durch `last_commanded` verhindert. Zusätzlich
Sperre je Master: läuft eine Weitergabe, ersetzt eine neue die alte (letzter Befehl gewinnt, alte
Task wird abgebrochen, nicht parallel).

## Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| A HA-Schaltergruppe (Helfer „Gruppe → Schalter") aus allen Gast-Schaltern | heute ohne Code; HA-Standard | manuell pflegen bei neuen Routern/SSIDs; Gruppenzustand ≠ Master-Zustand; keine Weitergabe bei Änderung direkt am Router (LuCI); kein Nachziehen; keine Rückmeldung, welcher Router scheiterte; der gewohnte Master-Schalter steuert nicht |
| B Automation/Blueprint „wenn Master-Schalter wechselt → Folger schalten" | flexibel, ohne Integration | gleiche Pflege-Nachteile; Uplink-Schutz, Reparatursperre und Nachziehen fehlen; Template-Logik für SSID/Band nötig |
| **C Integrations-Feature (Empfehlung)** | Zuordnung per SSID automatisch, auch für neue Router; Uplink-Schutz; Sperre/Audit wie jeder Klick; Nachziehen; Status sichtbar; Bedienung bleibt der bekannte Schalter am Gateway | Code + Pflege; Logik über mehrere Router (Risikoauslöser) |

**Empfehlung:** C – der Nutzer will genau die Bedienung „Gateway-Schalter steuert alle" mit
Auswahl der Folger; Gruppe/Automation decken den Normalfall, aber nicht Offline-Folger,
Router-seitige Änderungen und Uplink-Schutz. Im README wird A als Lösung ohne Feature erwähnt.

## Risiken und Kompatibilität

- **WLAN-Unterbrechung im ganzen Haus:** jedes `set_wifi_state` macht `network.reload`; wenn das
  Radio neu startet, verlieren alle Clients auf dem Band kurz die Verbindung – bei gleichzeitiger
  Weitergabe auf allen Routern im ganzen Haus gleichzeitig. Gegenmittel: Folger nacheinander mit
  Pause (F8). Annahme, bei Hardware-Probe zu prüfen.
- **Aussperren:** Wird ein Netz gewählt, über das ein Router per WLAN angebunden ist (APclient1
  ist laut Name ein Client-Router), schaltet man dessen Uplink ab und HA erreicht ihn nicht mehr,
  um es zurückzunehmen. Gegenmittel: AK6 (Uplink-Netze nicht wählbar), STA/Mesh-Interfaces werden
  nie geschaltet, Dienste/Radios sind Nicht-Ziel.
- **iwinfo-Weg:** Router ohne UCI-Abschnitt sind nicht schaltbar und zeigen ausgeschaltete Netze
  gar nicht → `NOT_SWITCHABLE` + Issue; nie „OK" melden.
- **Radio aus:** Ist das wifi-device deaktiviert, bleibt das Netz trotz `disabled=0` aus
  (`api.py:2488–2489` wertet Device-`disabled` mit). Lese-Prüfung meldet dann Abweichung → Issue.
- **unique_id/Registry:** keine neue Entität, keine geänderte unique_id; Attribute ändern sich nur
  bei eingeschaltetem Feature. Absicherung durch beide Snapshot-Tests (Feature aus **und** an).
- **Mehrere Router / Config Entries:** SNMP-Switch-Einträge, deaktivierte und nicht geladene
  Einträge, gelöschte Folger, Reload eines Folgers während der Weitergabe (Entry entladen → `OFFLINE`).
- **Self-Healing:** Weitergabe nutzt dieselbe Sperre; die Engine ist in 1.54.0 nur Beobachter.
  Später darf eine Heilung das bewusst ausgeschaltete Gast-WLAN nicht „reparieren" (Hinweis für Phase 7).
- **HA-Floor** (`hacs.json`: 2026.2.0): `SelectSelector(multiple=True)`, `entry.async_create_background_task`
  und Issue-Registry sind dort vorhanden – keine Hürde.
- **Paralleles Paket:** Konflikte nur in `strings.json`/`translations/*.json`; deshalb dort zuletzt
  und in einem zusammenhängenden Block arbeiten, nach Rebase auf den Stand mit „Switch-Warnungen".
- **Datenschutz:** SSIDs sind Netzwerkdaten → in Diagnostics maskieren (`core_masking`), im
  Audit nie (bestehende Regel in `heal_guard`), im Log nur Anzahl/Rolle.

## Teststrategie

**Lokal (`scripts/checks.py`, ruff + pytest):**
1. `tests/test_follow_model.py` (rein, schnell): Zuordnungsregel inkl. Gast nur 2,4 GHz am Master
   / 2,4+5 GHz am Folger, `Home` 2,4/5 getrennt, SSID-Groß/Klein, Netz fehlt, STA-`uplink` mit
   gleicher SSID wird nie Ziel, iwinfo-Radios ohne Abschnitt → `NOT_SWITCHABLE`, Validierung
   (kein Master als Folger, Folger nur eines Masters, SNMP-Einträge raus), Uplink-SSID-Erkennung.
2. `tests/test_follow_engine.py`: Weitergabe an 3 Folger mit gemischten Ergebnissen (OK, offline,
   fehlt, `repair_running`, Exception, Timeout); Master-Fehler → keine Weitergabe; Dedup (Poll nach
   eigenem Schalten löst nichts aus); erster Poll nach Start löst nichts aus; Router-Kante mit F2;
   Nachziehen nach Rückkehr, verworfen nach manuellem Folger-Schalten, abgelaufen nach Höchstalter;
   „letzter Befehl gewinnt"; Issue auf/zu; kein Folger-Schaltvorgang erreicht den Switch-Hook (Schleife).
3. `tests/test_config_flow.py` ergänzen: Feld in `init`, Schritt `follow_master`, Auswahllisten,
   Fehler, Merge erhält alle anderen Optionen, Feature aus = Formular wie vorher plus ein Feld.
4. **unique_id-Snapshot** (CLAUDE.md „Lehren aus 1.49.x"): in `tests/test_unique_ids_snapshot_v1494.py`
   eine Variante mit `follow_master_enabled=True` + Folgern/Netzen → **dieselben 130 unique_ids**;
   Hinweis im Docstring ergänzen (Feature erzeugt keine Entitäten). Datei sonst unverändert.
5. **Aufgezeichnete Router-Aufrufliste:**
   - `tests/test_wifi_switch_ids_v1492.py` bleibt unverändert grün (Poll-Liste 1.47.1, ein
     `set_wifi_state("lan_5g", enabled=False)` beim Schalten).
   - neu `tests/test_follow_calls_v155.py`: Gateway + zwei Folger aus `tests/full_router_kit.py`
     (rpcd-getreu: `iwinfo info {}` → Status 2, kein `network.wireless`), Poll mit Feature an →
     **Poll-Aufrufliste je Router identisch** zur Liste mit Feature aus; Gast am Master aus →
     Master-Aufrufe identisch zu 1.54.0, je Folger genau die Aufrufe eines manuellen Klicks
     (`uci set`, `uci commit`, `network.reload`), aufgezeichnet einmal mit dem 1.54.0-Code und als
     Konstante festgehalten (wie `EXPECTED_1_47_1`).
6. Diagnostics-Test: Abschnitt `follow` ohne Klartext-SSID/IP.

**CI:** tests (Py 3.13/3.14), hassfest, hacs nach PR-Erstellung.

**Hardware:** lesend vorab (nur mit Nutzerzustimmung zum Zugriff, kein Schreiben):
`uci show wireless` je Router (welche Router haben die Gast-SSID, welcher Weg, welche Uplinks).
Eine echte Schaltprobe (Gast-WLAN aus/an über die Flotte) ändert Router-Zustand → **nur nach
ausdrücklicher Freigabe genau dieser Aktion**, mit Rückweg „Master-Schalter wieder an" bzw.
`uci set wireless.<sec>.disabled=0; uci commit; wifi reload` je Router. Ohne Freigabe: benannte
Validierungslücke im PR.

**Review:** unabhängiges Review Pflicht (Groß, Risikoauslöser „Logik über mehrere Router",
„Struktur der Options").

## Paketaufteilung

Start erst nach Merge des Pakets „Switch-Warnungen"; jedes Paket ein PR von aktuellem `origin/main`.

| ID | Inhalt | Dateien | Hängt ab von | Aufwand | Definition of Done |
|---|---|---|---|---|---|
| P1 | Reine Logik: Zuordnung, AP-/Uplink-Filter, Validierung | `follow_model.py`, `tests/test_follow_model.py` | – | S | Tests 1 grün, keine anderen Dateien berührt |
| P2 | Controller ohne UI: Weitergabe, Ergebnisse, Nachziehen, Kanten, Issue-Helfer; Hook in `switch.py`, Verdrahtung in `__init__.py`; Optionen-Konstanten | `follow_engine.py`, `switch.py`, `__init__.py`, `const.py`, Tests 2/4/5 | P1 | M | Tests 2, 4, 5 grün; v1492- und v1494-Tests unverändert grün; Feature ohne Optionen nicht erreichbar |
| P3 | Options-Dialog + Texte (en/de) + Issue-/Exception-Texte | `config_flow.py`, `strings.json`, `translations/en.json`, `translations/de.json`, Test 3 | P2, Rebase auf „Switch-Warnungen" | M | Test 3 grün, hassfest grün, de/en vollständig |
| P4 | Diagnostics, README (inkl. Alternative Schaltergruppe), CHANGELOG, Version 1.55.0 (Vorschlag) | `diagnostics.py`, `README.md`, `CHANGELOG.md`, `manifest.json` | P3 | S | Test 6 grün; Doku gegen Code geprüft |
| P5 | Hardware-Probe (nur mit Freigabe) + Registry-Prüfung nach Release | – | P4 | S | Protokoll mit Befehl und Rückweg im Änderungsprotokoll |

P1 und P2 können vor dem Merge von „Switch-Warnungen" gebaut werden (keine gemeinsamen Dateien
außer evtl. `const.py`-Ende); P3 strikt danach.

## Offene Fragen an den Nutzer

**F1 – Was folgt?**
- (a) nur Gast-Netze (automatisch erkannt)
- (b) frei wählbare WLAN-Netze des Masters, Gast vorausgewählt **← Empfehlung**
- (c) zusätzlich ganze Radios und Dienste
Begründung: (b) deckt „Gast aus" ohne Mehraufwand ab und erlaubt z. B. ein IoT-Netz; (c) birgt
Aussperr-Gefahr (`network`, `firewall`, Uplink-Radio).

**F2 – Wann wird weitergegeben?**
- (a) nur wenn man den Master-Schalter in HA umlegt
- (b) zusätzlich, wenn sich das Netz direkt am Master ändert (LuCI, Zeitplan am Router), erkannt beim Poll **← Empfehlung**
- (c) dauerhaft: Folger werden bei jedem Poll auf den Master-Zustand gezwungen
Begründung: (b) hält die Flotte gleich, auch wenn am Router selbst geschaltet wird; Schleifen sind
ausgeschlossen (Folger sind nie Master, Dedup über „letzter Befehl"). (c) kämpft gegen jeden
bewussten Einzelschaltvorgang.

**F3 – Folge-Router offline: nachziehen?**
- (a) nein, nur melden
- (b) ja, beim ersten erfolgreichen Poll nach Rückkehr, höchstens 24 h alt **← Empfehlung**
- (c) ja, ohne Altersgrenze
Begründung: sonst bleibt nach einem AP-Neustart genau dort das Gastnetz an; die Grenze verhindert,
dass ein tagelang toter Router später überraschend schaltet.

**F4 – Anzeige von Problemen?**
- (a) nur Attribut am Master-Schalter + Log
- (b) zusätzlich Reparaturhinweis bei offline/Fehler/Sperre/nicht schaltbar, verschwindet von selbst **← Empfehlung**
- (c) zusätzlich persistente Benachrichtigung bei jedem Fehlschlag
Begründung: Reparaturhinweise sind HA-Standard, laut und selbstheilend; „Netz fehlt beim Folger" ist
kein Fehler und erzeugt keinen Hinweis.

**F5 – Folger einzeln von Hand schalten?**
- (a) erlaubt; beim nächsten Master-Wechsel wird wieder angeglichen **← Empfehlung**
- (b) erlaubt, aber sofort zurückgesetzt
- (c) gesperrt (Fehlermeldung am Folger-Schalter)
Begründung: (a) erlaubt Ausnahmen (z. B. Gast im Gartenhaus an), ohne Kampf mit dem Nutzer; der
Master-Schalter zeigt „abweichend" im Attribut.

**F6 – Beim Einrichten sofort angleichen?**
- (a) nein, erst beim nächsten Schalten am Master
- (b) per Häkchen „jetzt einmal angleichen" im Dialog, standardmäßig aus **← Empfehlung**
- (c) immer sofort
Begründung: Speichern des Dialogs soll nichts unerwartet ausschalten; wer es will, setzt das Häkchen.

**F7 – Statusanzeige als eigene Entität?**
- (a) nein, nur Attribute an den bestehenden WLAN-Schaltern + Diagnostics **← Empfehlung**
- (b) je Master ein Diagnose-Sensor „Folge-Status" (neue unique_id, Snapshot-Test wird erweitert)
- (c) Anzeige im Topologie-Panel (Frontend-Build)
Begründung: (a) ändert keine unique_ids (Lehre aus 1.48.0) und braucht kein Frontend; (b)/(c) später möglich.

**F8 – Reihenfolge beim Schalten der Folger?**
- (a) alle gleichzeitig (schnellste Wirkung)
- (b) nacheinander mit ca. 5 s Pause **← Empfehlung**
- (c) nacheinander, Pause im Dialog einstellbar
Begründung: jedes Schalten löst `network.reload` aus; gleichzeitig kann das WLAN im ganzen Haus
kurz wegbrechen, nacheinander können Clients zu einem anderen AP wechseln.

**F9 – Mehrere Master?**
- (a) genau ein Master in der Flotte
- (b) mehrere Master erlaubt, jeder Router folgt höchstens einem Master, ein Master folgt niemandem **← Empfehlung**
- (c) beliebig, auch Ketten
Begründung: (b) kostet dieselbe Prüfung wie (a), erlaubt z. B. ein zweites Haus/Gebäude mit eigenem
Master; Ketten/Zyklen bleiben ausgeschlossen.

**F10 – Zuordnung der Netze über Router hinweg?**
- (a) nur SSID (alle Bänder des Folgers)
- (b) SSID + Band strikt
- (c) SSID, bandgenau wo der Master das Band auch hat, sonst SSID-weit **← Empfehlung**
Begründung: siehe Bewertungstabelle; (c) macht „Gast aus" überall aus und schaltet beim getrennten
`Home`-5-GHz-Netz nicht versehentlich 2,4 GHz mit.

## Entscheidungen (Vorschlag, im Plan getroffen)

- 2026-12-01 – Kein Eingriff in `api.py`/`coordinator.py`; Folger werden über die vorhandene
  `set_wifi_state` geschaltet, Modus/Uplinks aus vorhandenen `ap_interfaces`/`sta_interfaces` –
  null neue Router-Aufrufe im Poll, bestehende Aufruflisten bleiben gültig – Planer.
- 2026-12-01 – Einzige Wahrheitsquelle = Options des Master-Entry, kein Write-Through in Folger –
  weniger Registry-/Options-Eingriffe, einfacher Rückweg (Häkchen aus) – Planer.
- 2026-12-01 – Netze werden als SSID-Text gespeichert, nicht als unique_id – Abschnittsnamen sind
  pro Router verschieden – Planer.
- 2026-12-01 – `issues.py` wird nicht geändert, nur importiert – Konflikt mit „Switch-Warnungen" vermeiden – Planer.
- 2026-12-01 – Wartungsmodus (Network Intelligence) blockiert die Weitergabe nicht; nur die
  Self-Healing-Sperre (`heal_guard`) tut das – Wartung unterdrückt Meldungen, nicht Aktionen – Planer.
- 2026-12-01 – Versionsvorschlag 1.55.0 (neues Feature, additiv) – Planer.

## Prüfprotokoll

- 2026-12-01 `docs/master-router-plan` @ 810654e – nur Code gelesen; keine Tests, keine Hardware, kein HA.
- 2026-12-01 `feature/master-router` (P1+P2 @ 810654e) – ruff grün; volle Suite py3.13 und py3.14: 12900 passed, 2 skipped, 2 xfailed (vorher 12834); v1492/v1494 unverändert grün. Keine Hardware, kein HA.
- 2026-12-01 `feature/master-router` (P1–P4, rebased auf 6193430) – Tests 1–6 vorhanden (`test_follow_model`, `test_follow_engine`, `test_follow_options`, `test_follow_ids_v155`, `test_follow_calls_v155`, `test_follow_diagnostics`); Ergebnisse der vollen Suite im PR. Keine Hardware, kein HA.
- 2026-12-02 Review-Runde zu PR #103: sieben Befunde behoben (je ein Commit): nur Netze mit bekanntem AP-Modus, Uplink-Gedächtnis je Eintrag (Store `openwrt_router.follow_uplinks`), Neubewertung im Folger-Poll, Reload des Masters → offene Befehle werden Nachzieh-Aufträge, Router-Änderung im 300-s-Fenster, Pause auch zwischen Befehlen, nicht geladene Folger bleiben im Dialog. Keine Hardware, kein HA.
