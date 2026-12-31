# Self-Healing (Phase 7, Stand C2: Schreibweg für einen freigegebenen dnsmasq-Neustart gebaut, durch den Auslieferungs-Riegel gesperrt; ausgeliefert wird nur Observe)

> **Stand C2 (C2-A bis C2-I, Plan `docs/plans/2026-12-06-self-healing-c2-schreibweg.md`):**
> Der Schreibweg für **einen** vom Administrator freigegebenen dnsmasq-Neustart ist im Code
> vollständig:
>
> - `heal_executor.py` ist der einzige Aufrufer von `api.restart_service_typed`.
> - Die Engine prüft vorab, lässt freigeben, führt aus, prüft nach und schreibt den Endzustand
>   dauerhaft.
> - `heal_views.py` hat die schreibenden Admin-Routen.
> - Der Tab „Self-Healing“ zeigt Modus, Vorabprüfung, Eskalation und die wartende Freigabe.
>
> **Ausgeliefert wird er nicht:** Der Auslieferungs-Riegel `heal_engine.WRITE_PATH_RELEASED:
> Final = False` (Code-Konstante, keine Option) sperrt jede schreibende Route, jeden
> Engine-Einstieg, das Gatter vor dem Router-Aufruf und den Executor selbst. Self-Healing ändert
> in diesem Stand nichts an einem Router.
>
> Die Automatik für sichere Reparaturen ist gebaut und mit einem zweiten Riegel gesperrt:
> **Abschnitt 19**.
>
> Den Gesamtüberblick über den Schreibweg gibt **Abschnitt 18**: Ablauf, Zustände, Routen,
> Rechte, Riegel, Hardware-Abnahme und Grenzen. Die Abschnitte 1–17 beschreiben die Bausteine
> der Pakete B bis L2. Wo sie noch „Plan (C2)“ sagen, gilt Abschnitt 18.
>
> Seit C2-F schreibt `heal_guard` Knopf- und Schalterdrücke als `self_healing_manual.action`
> unter dem eigenen Modul `self_healing_manual` (K1-7). Die Ringe fassen 1200 bzw. 500 + 800.
> Das Security-Veto zählt Funde erst ab Schwere `warning` (K1-6). Seit C2-H steht
> `self_healing.` in `core_models.MODULE_EVENT_PREFIXES` (K1-4).
>
> Seit C2-I füllt die Engine die Belege für Playbook A im Betrieb selbst: Diagnosekette, WAN
> und „mehr als nur zeitlich“ kommen aus vorhandenen Poll- und Moduldaten, ohne neuen
> Router-Aufruf. Die DHCP-Pool-Sperre entfällt. Die Meldung des Routers „dnsmasq
> eingeschaltet, läuft aber nicht“ gilt als bestätigte Ursache (Entscheidung des Nutzers), die
> gespeicherte Konfiguration bestätigt der Mensch mit dem Pflicht-Häkchen, und „keine abhängigen
> Router“ und „keine abhängigen Clients“ werden abgeleitet. **An einem Access Point ohne Pool
> entsteht so ein freigabefähiger Vorschlag**
> (`requires_approval`); am Gateway mit DHCP-Pool bleibt er gesperrt. Ausführbar ist er erst,
> wenn der Riegel offen ist (18.9).

<!-- Entwicklerdoku zu Phase 7 „Enterprise Self-Healing & Automated Remediation“, Stand
     Release 1.53.0 (2026-11-30): alle Pakete von 1.53.0 sind auf main gemergt (B, C1, D, E,
     F, X, G, H, J, K2, K1, I, L1, Nacharbeit des Tabs; Tabelle in Abschnitt 15). Die Zeilen
     „Stand heute“ der einzelnen Abschnitte beschreiben, was das jeweilige Paket brachte; was
     nicht in 1.53.0 ist, steht dort als Plan (der Schreibweg C2: Abschnitt 18). Gebaut sind heal_model.py
     und heal_store.py (Paket B), die Kennung `rem_` in core_models.py, seit Paket C1
     heal_engine.py, heal_views.py, der Modulschalter `self_healing_enabled` und die
     Verdrahtung in __init__.py, config_flow.py und diagnostics.py, seit Paket D
     heal_catalog.py und heal_policy.py (reine Logik), seit Paket E heal_preflight.py
     (Vorabprüfungen und Sammler, nicht angebunden), seit Paket F heal_playbooks.py (reine
     Logik, noch nicht aufgerufen), seit Paket X (Branch feature/self-healing-x) entscheidet
     die Engine über heal_policy.gate (PolicyDecider), seit Paket G (Branch
     feature/self-healing-g) liest heal_config_link.py den Configuration Manager (nicht angebunden), seit Paket H
     heal_verify.py (Prüfung nach einer Reparatur mit Sammler, reine Logik, nicht angebunden),
     seit Paket K2 (Branch feature/self-healing-k2) laufen die vorhandenen Knöpfe und Schalter über
     heal_guard.py (Router-Sperre und Audit, Abschnitt 10.3),
     seit Paket K1 (Branch feature/self-healing-k1, 2026-11-28) gibt es heal_journal.py (Audit,
     Bus-Ereignis, Signal) und heal_entities.py (nur lesende Entitäten) und das Security-Veto
     als Fakt der Engine, seit Paket I (Branch feature/self-healing-i, 2026-11-30)
     heal_escalation.py (Schutzschalter, Flotten-Pause, Eskalation aus den Datensätzen; die
     Engine liest es nur).
     Release 1.59.0 (2026-12-06) bringt aus dem Plan docs/plans/2026-12-06-self-healing-c2-schreibweg.md
     die Pakete C2-A (api.restart_service_typed und async_session_access, noch ohne Aufrufer),
     C2-B (heal_store Minor 3 mit Abschnitt `extensions`, Downgrade-Verhalten im Docstring
     von heal_store) und C2-C (MemoryFactsProvider in heal_engine liest Vorabprüfungen,
     Configuration Manager und Playbooks aus dem Speicher; `plans` hat den Block `preflight`).
     Weiter nur Observe: kein Router-Aufruf, nichts wird ausgeführt. Die Abschnitte unten sind
     für C2 noch nicht im Einzelnen nachgezogen; maßgeblich ist der C2-Plan.
     Aussagen zu B, C1, D, E, F, X, G, H, K2 und K1 sind am Code gelesen und mit tests/test_heal_*_v1530.py geprüft
     (FakeDisks, ein Test schreibt eine echte Datei mit HAs Store; die C1-Tests mit dem echten
     Network-Intelligence-Motor der P6-Tests und dem echten api/Coordinator aus
     tests/full_router_kit.py); nicht auf Routern,
     nicht in einer laufenden HA-Instanz. Alles andere in dieser
     Datei ist **Plan** und als solcher markiert: Jeder Abschnitt hat eine Zeile
     „Stand heute“. Keine IPs, MACs, Hostnamen, Client-Namen, Passwörter oder Tokens;
     Router-Kennungen in Beispielen sind Platzhalter. -->

## Inhalt

1. [Worum es geht und was heute da ist](#1-worum-es-geht-und-was-heute-da-ist)
2. [Modulaufbau](#2-modulaufbau)
3. [Datenmodell](#3-datenmodell)
4. [Zustände und Übergänge](#4-zustände-und-übergänge)
5. [Speicher, Neustart, Grenzen, Versionen](#5-speicher-neustart-grenzen-versionen)
6. [Die eine Sicherheitskette](#6-die-eine-sicherheitskette)
7. [Geschlossener Katalog der Aktionen](#7-geschlossener-katalog-der-aktionen)
8. [Playbooks A–G](#8-playbooks-ag)
9. [Entscheidung und Konfidenz](#9-entscheidung-und-konfidenz)
10. [Modi, Wartung, Schleifenschutz](#10-modi-wartung-schleifenschutz)
11. [HTTP-API, Entitäten, Ereignisse, Dienste](#11-http-api-entitäten-ereignisse-dienste)
12. [Time Machine, Audit, Security Center, KI-Berater](#12-time-machine-audit-security-center-ki-berater)
13. [Dashboard „Self-Healing Center“](#13-dashboard-self-healing-center)
14. [Bedrohungsmodell](#14-bedrohungsmodell)
15. [Arbeitspakete und Releases](#15-arbeitspakete-und-releases)
16. [Entscheidungen des Eigentümers und offene Fragen](#16-entscheidungen-des-eigentümers-und-offene-fragen)
17. [Tests und was nicht geprüft ist](#17-tests-und-was-nicht-geprüft-ist)
18. [Der Schreibweg C2 im Überblick](#18-der-schreibweg-c2-im-überblick)
19. [Eine Wahl für alle und die Automatik](#19-eine-wahl-für-alle-und-die-automatik)

---

## 1. Worum es geht und was heute da ist

Self-Healing soll Störungen, die Network Intelligence als Vorfall erkennt, **erklären**, eine
passende Reparatur **vorschlagen**, sie vor jedem Schritt **prüfen** und erst ganz am Ende –
und nur in engen Grenzen – **ausführen**. Oberste Regel: Eine missglückte Reparatur darf nie
einen größeren Ausfall verursachen als die Störung selbst.

**Ehrlich vorweg:**

- **Es gibt keinen automatischen Rollback.** Auf den Routern ist kein bestätigtes Commit in
  Gebrauch, es gibt keinen Watchdog und keinen zweiten Zugangsweg. Die Rollback-Zustände
  stehen im Modell, damit der Ablauf vollständig beschrieben ist; erreichbar macht sie kein
  Produktivcode, und die einzige Mechanismusart im Modell ist `none`
  (`RollbackMechanism.NONE`).
- **Wiederherstellen einer Konfiguration ist nur ein Probelauf.** Der Configuration Manager
  kann eine Wiederherstellung planen und prüfen (`async_prepare_restore`), aber nicht
  ausführen; Self-Healing ändert daran nichts.
- Ausführen soll Self-Healing deshalb nur Aktionen, deren Fehlschlag **begrenzt** bleibt: einen
  einzelnen Dienst-Neustart, der keine Konfiguration ändert (Schreibweg C2, Abschnitt 18). Alles,
  was Konfiguration, Schnittstellen oder Firmware ändert oder den Router neu startet, bleibt
  eine Empfehlung oder ist modelliert und gesperrt.

**Stand heute (Paket C1, nur Observe):** Es gibt das Datenmodell mit der Zustandsmaschine
(`heal_model.py`), den Speicher (`heal_store.py`), die Kennung `rem_`
(`core_models.REMEDIATION_ID_PREFIX`) und seit C1 die **Engine** (`heal_engine.py`, Abschnitt
2.1) mit **lesenden Routen** (`heal_views.py`, Abschnitt 11). Nach dem Update ist das Modul an
(ein Schalter für die ganze Flotte in den Optionen, `self_healing_enabled`): Die Engine
startet mit dem ersten Router-Eintrag, hört auf die Vorfall-Meldungen von Network
Intelligence und legt zu einem gemeldeten Wurzelvorfall auf genau einem Router einen
Datensatz an, der bis „vorgeschlagen“ (PROPOSED) läuft und dort stehen bleibt. Es gibt
**keinen Router-Aufruf, keinen Schreibweg, keinen Dienst, keine Entität, kein Bus-Ereignis**
und keine neue unique_id (Entitäten, Ereignis und unique_ids kamen mit Paket K1, siehe unten).
Die Datei `openwrt_router.self_healing` entsteht mit dem ersten
Datensatz (verzögert) und spätestens, wenn die Engine stoppt.

**Stand heute (Paket D):** Dazu kommen der geschlossene Katalog (`heal_catalog.py`,
Abschnitt 7) und die Richtlinie (`heal_policy.py`, Abschnitte 9 und 10): Risiko nach Kontext,
Konfidenzwert, die fünf Ergebnisse, Modi und Allowlist, Schleifenschutz-Entscheidungen. Beide
sind **reine Logik** ohne HA-Import, ohne Router-Aufruf, ohne Zeitquelle und ohne
Ausführungsweg. Auch Paket D ändert für Benutzer nichts.

**Stand heute (Paket X):** Die Engine entscheidet über die Richtlinie: `PolicyDecider`
(Abschnitt 2.1) baut aus dem Kontext eines Datensatzes einen `DecisionInput` und fragt
`heal_policy.gate`; der Datensatz trägt die Entscheidung des Gates selbst (Wert, Regeln,
Risiko). Die Engine zeigt den Modus der Richtlinie (Hold und Flotten-Pause: Observe). Weiter
als PROPOSED geht nichts, ausführbar ist nichts, kein Router-Aufruf kommt dazu.

**Stand heute (Paket E):** Dazu kommen die dreizehn Vorabprüfungen (`heal_preflight.py`,
Abschnitt 7.1) mit einem Sammler, der nur liest, was schon im Speicher liegt (kein Router-Aufruf,
kein Poll), und den Fakten für `RiskContext`/`IncidentFacts`. Nichts ruft sie bisher auf; sie
zeigen später nur „was würde sperren“. Heute besteht keine schreibende Aktion die Prüfungen
(Rechte nicht geprüft, alles außer `service.restart` im Katalog gesperrt). Auch Paket E ändert
für Benutzer nichts.

**Stand heute (Paket F):** Dazu kommen die Playbooks A–G als versionierte Daten mit Matcher
und Analyse (`heal_playbooks.py`, Abschnitt 8). Ein Playbook ordnet die Ursache eines
Wurzelvorfalls ein, füllt `IncidentFacts` samt `cause_outside_router` und schlägt höchstens
einen Dienst-Neustart (dnsmasq, odhcpd) zur Freigabe vor; alles andere ist eine Empfehlung.
Reine Logik, kein Router-Aufruf, von der Engine noch nicht aufgerufen; für Benutzer ändert
sich nichts.

**Stand heute (Paket G):** Dazu kommt die Anbindung an den Configuration Manager
(`heal_config_link.py`, Abschnitt 7.2). Sie liest den Versionsindex des Core im Speicher und den
Vergleich zweier **gespeicherter** Versionen und liefert daraus die Fakten für Playbook F (belegte
Änderung, Bereiche, Zeit, Sicherung für den Plan) und die Sicherungsfakten der Vorabprüfungen.
Kein Router-Aufruf, kein Wiederherstellen, kein Probelauf; die Engine ruft sie noch nicht auf.

**Stand heute (Paket H):** Dazu kommt die Prüfung nach einer Reparatur (`heal_verify.py`,
Abschnitt 7.3): Sie vergleicht zwei Momentaufnahmen (vor der Aktion, nach der Wartezeit) und
ordnet das Ergebnis in eine der fünf Klassen des Modells ein. Unbekanntes zählt nie als
Erfolg, jede gemessene Verschlechterung gewinnt, und ohne ausgeführtes Schreiben ist das
einzige gute Ergebnis „von selbst behoben“. Ein Sammler baut die Momentaufnahme nur aus dem
Speicher (kein Router-Aufruf). Reine Logik, von der Engine noch nicht aufgerufen; für Benutzer
ändert sich nichts.

**Stand heute (Paket K1):** Self-Healing ist sichtbar und nachvollziehbar, weiter **nur
Observe**. Dazu kommen sieben lesende Flotten-Entitäten und ein Sensor „Self-Healing-Modus“ je
Router (Abschnitt 11, `heal_entities.py`), das Bus-Ereignis `openwrt_router_remediation_event`
(Abschnitt 11) und ein Audit-Eintrag je Zustandswechsel über das Audit des Core mit dem Präfix
`self_healing.` (Abschnitt 12, `heal_journal.py`). Offene Erkennungen des Security Centers sind
ein **Fakt der Engine** (Abschnitt 12): eine offene Erkennung heißt Not Safe, ein Security Center,
das aus ist oder nicht bereit, heißt unbekannt und sperrt damit jedes Schreiben. Kein
zusätzlicher Router-Aufruf, kein Knopf, kein Schalter, kein Dienst. Mit dem Modul aus entsteht
keine dieser Entitäten; vorhandene werden beim Ausschalten aus dem Entitätsregister entfernt.

**Stand heute (Paket I):** Dazu kommt `heal_escalation.py` (Abschnitt 10.4). Es wird **zur
Laufzeit geladen**: die Engine importiert es (Aufrufkette `__init__` → `heal_engine` →
`heal_escalation`, das nur `heal_catalog`, `heal_policy` und `heal_model` importiert;
`heal_preflight` und `heal_verify` bleiben ungeladen). Es leitet aus den Datensätzen und dem
Schleifenschutz ab, was ein Schutzschalter, eine Abklingzeit oder eine Flotten-Pause sperren
**würde**; die Route `plans` nennt das als Sperrgrund, die Übersicht zeigt es Administratoren.
Nichts wird gespeichert oder ausgeführt; für Benutzer ändert sich nur die Anzeige.

## 2. Modulaufbau

Geplant ist **eine** Instanz für die ganze Flotte je HA-Installation, verdrahtet wie Security
Center und Netzwerkdiagnose (am Ende von `__init__.py` um `async_setup_entry` und
`async_unload_entry` gelegt; der erste Eintrag erzeugt sie, das Entladen des letzten gibt sie
frei).

| Datei | Art | Aufgabe | Stand heute |
|---|---|---|---|
| `heal_model.py` | rein (ohne HA) | Zustände, die eine Übergangstabelle, `RemediationAction`, Neustartregel, Schleifenschutz-Daten, Einstellungen, Wartungsfenster; `transition()` ist der einzige Weg, einen Zustand zu ändern | **gebaut** (Paket B) |
| `heal_store.py` | async | Store `openwrt_router.self_healing`, Schreiben vor dem Handeln, Grenzen | **gebaut** (Paket B) |
| `heal_catalog.py` | rein | geschlossene Liste typisierter Aktionen, Parameterprüfung, Rollback-Aussage je Aktion | **gebaut** (Paket D) |
| `heal_policy.py` | rein | Risiko nach Kontext, Konfidenzwert, die fünf Ergebnisse, Modi, Allowlist, Abklingzeit, Schutzschalter und Flotten-Pause als Entscheidungen | **gebaut** (Paket D); seit Paket X ruft die Engine `gate` und `effective_mode` über `PolicyDecider` (Abschnitt 2.1); `record_outcome` ruft `heal_escalation.apply_outcome`, gespeichert wird es mit C2 |
| `heal_escalation.py` | rein | Eskalation: was ein Ausgang zählt, Schutzschalter je Schlüssel (offen, halb offen, geschlossen), Abklingzeit, Flotten-Pause, was auf einen Administrator wartet – aus Datensätzen und Schleifenschutz | **gebaut** (Paket I, Abschnitt 10.4); zur Laufzeit geladen, die Engine liest es für Kontext, `plans` und Übersicht, speichert nichts |
| `heal_preflight.py` | rein + Sammler | dreizehn Vorabprüfungen aus vorhandenen Daten, **kein Router-Aufruf**; Fakten für `RiskContext`/`IncidentFacts` | **gebaut** (Paket E, Abschnitt 7.1); Engine und Routen rufen sie noch nicht auf |
| `heal_playbooks.py` | rein | Playbooks A–G als versionierte Daten, Matcher (Vorfall → höchstens ein Playbook), Analyse je Playbook, `cause_outside_router`, deutsche Texte | **gebaut** (Paket F, Abschnitt 8); die Engine ruft es noch nicht auf; seit Paket G nennt der F-Plan alle geänderten Bereiche und `restore_executable: false` und wird bei jeder Änderung neu geprüft |
| `heal_config_link.py` | rein + Sammler | Versionsindex und Vergleich zweier gespeicherter Versionen → `ConfigFact` für Playbook F, Sicherungsfakten und `service_config_unapplied` für die Vorabprüfungen, `config_change_24h`; **kein Router-Aufruf** | **gebaut** (Paket G, Abschnitt 7.2); nicht an die Engine angebunden |
| `heal_verify.py` | rein + Sammler | Prüfung nach einer Reparatur: die fünf Ergebnisklassen aus zwei Momentaufnahmen, Zuordnung zur Aktion, Wartezeiten auf der Sicherheitsuhr, Bindung; Sammler nur aus dem Speicher, **kein Router-Aufruf** | **gebaut** (Paket H, Abschnitt 7.3); die Engine ruft es noch nicht auf (Anbindung I/C2) |
| `heal_engine.py` | async | Ablauf, Sperren, Warteschlange, Zeitgeber, Neustart | **gebaut** (C1 bis PROPOSED, Abschnitt 2.1; Vorabprüfung, Freigabe, Ausführen, Nachprüfung und Admin-Schritte seit C2, Abschnitt 18) |
| `heal_views.py` | HTTP | Routen (Abschnitt 11) | **gebaut**: lesende Routen (C1), schreibende Admin-Routen (C2-E, C2-H; Abschnitt 18.3) |
| `heal_journal.py` | HA | Audit-Eintrag je Zustandswechsel, Bus-Ereignis, Signal an die Entitäten; kein Router-Aufruf | **gebaut** (Paket K1, Abschnitte 11 und 12) |
| `heal_entities.py` | HA | nur lesende Entitäten (Sensoren, Binärsensor) aus dem Speicher der Engine | **gebaut** (Paket K1, Abschnitt 11) |
| `heal_executor.py` | async | **das einzige Modul, das schreibend einen Router aufruft** | **gebaut** (C2-D1; prüft seit C2-H den Riegel selbst) |
| `api.py` (Ergänzung) | – | `restart_service_typed(name)` mit fester Dienstliste | **gebaut** (C2-A) |
| `frontend/…/enterprise/selfhealing/` | TS | Tab „Self-Healing“ | Plan (J) |

Namen (aus dem Entwurf übernommen): Modul `self_healing`, Dateien `heal_*.py`, Store-Schlüssel
`openwrt_router.self_healing`, Audit-Präfix `self_healing.`, Routen unter
`/api/openwrt_router/enterprise/selfhealing/v1/`. Der Store-Schlüssel steht in
`heal_store.py` (nicht in `const.py`), wie bei der Time Machine; seit C1 stehen in `const.py`
der Optionsschlüssel `self_healing_enabled` (Standard an) und die `hass.data`-Schlüssel der
Engine und der gebundenen Routen. Seit Paket K1 gibt es Audit-Präfix `self_healing.` und
Modulname `self_healing` im Audit (`heal_journal.EVENT_PREFIX`, `MODULE`; Paket K2 nutzt denselben
Modulnamen mit dem engeren Präfix `self_healing.manual.`); sie stehen nicht in
`core_models.MODULE_EVENT_PREFIXES`, sondern werden beim Binden an den Core registriert, wie bei
der Time Machine. `rem_` ist die Kennung der Datensätze, nicht das Audit-Präfix.

### 2.1 Die Engine (Paket C1)

**Lebenslauf** wie die Time Machine: `async_setup_self_healing` (am Ende von
`async_setup_entry`, der Eintrag steht dann in `SETUP_IN_PROGRESS`) erzeugt die Engine mit dem
ersten nicht deaktivierten Eintrag, solange der Schalter an ist; der Schalter wird nach dem
Warten auf die Sperre noch einmal gelesen. `async_release_self_healing` (nach
`async_unload_entry`) stoppt sie mit dem letzten. Scheitert das Entladen des Basis-Eintrags,
bleibt der Router wie bei der Time Machine in der Engine (HA setzt `FAILED_UNLOAD`, Teile laufen
bis zum Neustart weiter); die Engine handelt nur für Einträge im Zustand `LOADED`. Der
Optionsschalter nimmt nur Einträge auf, die `LOADED` sind und Laufzeitdaten mit Coordinator
haben. Ohne echtes Konfigurationsverzeichnis (`hass.config.config_dir` keine Zeichenkette,
etwa ein nachgebildetes `hass`) startet keine Engine und kein Speicher; das wird einmal je
Instanz gewarnt. Fehler bleiben dort, werden nur mit ihrem Typ geloggt, und ein Router-Eintrag
scheitert nie an Self-Healing. Der Optionsfluss schreibt den Schalter auf alle Einträge durch
und schaltet die laufende Engine direkt (ohne Neuladen); sagt ein Eintrag „aus“, ist das Modul
aus (die strengere Lesart). Aus heißt: keine Engine, kein Speicher, kein Listener, kein
Zeitgeber, keine Route.

**Start:** Speicher laden (die Neustartregel läuft dabei zuerst, Abschnitt 5), dann der
Listener auf `openwrt_router_incident_event` (eine `@callback`-Methode, kein Lambda), der
Zeitgeber alle **300 s**, die Bindung an den Core (Router Registry; fehlt der Core, versucht es
jeder Takt wieder) und ein Abgleich mit Network Intelligence. Jeder hinzukommende Router
gleicht noch einmal ab.

**Die Meldung ist nur ein Auslöser** (Review PR #78). `openwrt_router_incident_event` kann in HA
jeder feuern (eine Automation, eine andere Integration); über die REST- und WebSocket-API
gefeuerte Meldungen haben den Ursprung `remote` und werden nur gezählt
(`skipped_remote_event`). Von einer lokalen Meldung nimmt die Engine nur die Vorfallkennung;
Zustand, Router, Art und Ursache liest sie aus dem Vorfall von Network Intelligence selbst.

**Ein Vorfall, Schritt für Schritt** (`handle_incident`):

1. Nur Meldungen mit `state` `opened`, `reopened` oder `resolved`, einer Vorfallkennung von
   1 bis 64 Zeichen und, falls vorhanden, `entry_ids` als Liste von Zeichenketten zählen;
   alles andere wird gezählt (`skipped_bad_event`, ohne Warnung) und verworfen.
2. Network Intelligence nicht geladen: nichts (`skipped_ni_unavailable`). Kennt es den Vorfall
   nicht: nichts; `skipped_unknown_incident` und `incidents_seen` zählen eine unbekannte
   Kennung nur **einmal** (gemerkt in einer begrenzten Liste, 1000; Review PR #81), damit
   Meldungen mit erfundenen Kennungen keinen Zähler treiben. Die Liste ist ein Fenster, keine
   Sperre: nach 1000 weiteren verschiedenen unbekannten Kennungen fällt die älteste heraus und
   zählt beim nächsten Mal wieder. Wer viele erfundene Kennungen schickt, treibt die Zähler
   also höchstens um eins je Kennung und Fenster, nicht je Meldung (zweites Review PR #81;
   bewusst ohne Codeänderung). Meldungen zu einem bekannten
   Vorfall zählen in `incidents_seen` weiter je Meldung. Gelöst oder ignoriert laut Network
   Intelligence: die Datensätze schließen (unten). Bestätigt (`acknowledged`): kein neuer
   Datensatz, ein offener bleibt.
3. Modul im Speicher aus (`settings.enabled`): nichts (`skipped_module_disabled`).
4. Ein neuer Datensatz nur, wenn Network Intelligence den Vorfall für seine **jetzige**
   Öffnung selbst gemeldet hat (`NetIntelligence.announced_reopen_count`, gespeichert in NI):
   Wurzel, nach der Beruhigungszeit, ab `notify_min_severity`, nicht nur auf Routern in der
   Wartung. Sonst nichts (`skipped_not_announced`).
5. Ist er ein stilles Kind (`net_rules.suppressed_child`): nichts (`skipped_child`).
6. Genau **ein** Router: die Router des Vorfalls in Network Intelligence ohne die Flotte (die
   `entry_ids` der Meldung zählen nie). Keiner, mehrere oder nur die Flotte: nichts
   (`skipped_no_single_router`).
7. Der Eintrag muss in der Engine, nicht deaktiviert und `LOADED` sein, und der Core muss ihm
   eine aktive Router-Kennung geben (`rtr_…`; ein verwaister Datensatz zählt nicht). Sonst
   nichts (`skipped_router_not_loaded`, `skipped_router_disabled`, `skipped_no_router_id`).
8. Ein Datensatz je Öffnung: gibt es für Vorfall und Zahl der Wiedereröffnungen schon einen
   Observe-Datensatz (in jedem Zustand, auch geschlossen), entsteht keiner. Das wird **nicht**
   gezählt (Paket X, b): sonst triebe jede gefälschte Meldung mit einer bekannten Kennung den
   Zähler hoch. `deduplicated` zählt nur, wenn erst der Speicher ein Doppeltes erkennt, und
   dann höchstens einmal je Öffnung (gemerkt in einer begrenzten Liste, 1000).
   **Dieselbe Öffnung** heißt: gleiche Kennung, gleiche Zahl der Wiedereröffnungen, gleiche
   Vorfallart, gleicher Router und `first_seen` des Vorfalls nicht später als der gespeicherte
   (Paket X, d; Art und Router seit dem Review von PR #81). Network Intelligence zählt nach
   einem Zurücksetzen seines Speichers wieder ab `inc-1`; ein Vorfall mit derselben Kennung und
   späterem `first_seen`, anderer Art oder auf einem anderen Router ist ein anderer. Offene
   Datensätze des älteren schließen als `incident_gone`, der neue bekommt seinen eigenen.
   Rückwärts verschoben (`first_seen` früher, wie `NetRules._shift` nach einem Rücksprung der
   Uhr) bleibt es derselbe. Einen Spielraum nach vorn gibt es nicht: Network Intelligence
   verschiebt `first_seen` nur zurück, schon eine Sekunde später ist ein anderer Vorfall. Fehlt
   ein Teil auf einer Seite (Datensätze aus C1 ohne Zeit, Router-Kennung unbekannt, solange der
   Core fehlt), entscheidet dieser Teil nicht.
9. `RemediationAction.new` mit Aktion `observe.evaluate`, Parameter `{"incident": "inc-N",
   "first_seen": …}` (`first_seen` auf Millisekunden, nur wenn Network Intelligence ihn hat),
   Vorfallkennung, -art und Zahl der Wiedereröffnungen, Zeitpunkt = Wanduhr der Engine in
   diesem Moment; dann `SelfHealingStore.add()`. Doppelte erkennt der Speicher (je Vorfall,
   je Aktion, je Router-Bauteil); eine Ablehnung wegen Grenzen wird gezählt
   (`refused_capacity`), ein vom Modell abgelehnter Wert ebenfalls (`refused_invalid`), nie
   geworfen.
10. Hat der Router schon einen offenen Datensatz eines **anderen** Vorfalls, wartet der neue
    Vorfall im Speicher der Engine (höchstens 200, die ältesten fallen heraus, `deferred`) und
    bekommt seinen Datensatz, sobald der erste geschlossen ist (Grund `incident_deferred`).
    Die Engine sieht das am Halter des Router-Platzes vorher und baut dafür keinen Datensatz;
    ein wartender Vorfall wird nicht erneut angesehen, solange derselbe Datensatz den Platz
    hält (gemerkt je Öffnung, höchstens `SKIP_MEMO_MAX` = 1000, Paket X, c). 500 wartende
    Vorfälle auf einem Router kosten den Takt so nur Nachschlagen im Speicher.
    Gelöste, ignorierte oder bestätigte Vorfälle bekommen auf keinem Weg einen Datensatz, auch
    wenn Network Intelligence sie noch als gemeldet führt (Paket X, a).
11. Meldet Network Intelligence für den Router Wartung, bekommt der Datensatz die Markierung
    `in_maintenance`. Nur ein echtes `True` zählt; eine Ausnahme oder eine andere Antwort heißt
    „Wartung unbekannt“ (Review PR #81), nie „nicht in Wartung“.
12. DETECTED → ANALYZED mit der Ursache, **wie Network Intelligence sie meldet** (Code, Status,
    Stufe, Konfidenz, Quellenfamilien); ohne Ursache Grund `no_cause_reported`, nichts wird
    erfunden.
13. ANALYZED → PROPOSED mit dem Vorschlag der Entscheidungsschnittstelle (unten). Weiter geht
    die Engine nie.

Zeigt Network Intelligence den Vorfall gelöst oder ignoriert, schließen seine offenen
Observe-Datensätze (DETECTED/ANALYZED/PROPOSED → CANCELLED, Akteur Engine, Zeitpunkt =
Wanduhr der Engine, Grund `incident_cleared` oder `incident_ignored`); eine Meldung `resolved`
allein schließt nichts. Der Takt alle 300 s liest die Sicherheitsuhr (`store.now()`), räumt auf
(`prune()`) und gleicht mit den Vorfällen von Network Intelligence ab: verschwunden →
`incident_gone`, gelöst → `incident_cleared`, ignoriert → `incident_ignored`, inzwischen stilles
Kind → `incident_now_child`; ein Datensatz, der nach einem Neustart in DETECTED oder ANALYZED
stand, läuft weiter. Ist Network Intelligence nicht geladen, wird nichts geschlossen
(unbekannt ist nicht gelöst). Datensätze anderer Aktionen und Zustände ab PREFLIGHT fasst die
Engine nie an (eine unterbrochene Ausführung bleibt „muss geprüft werden“).

**Nachholen** (Review PR #78): Network Intelligence meldet einen Vorfall nur einmal je Öffnung
(und merkt sich das über einen Neustart), die Warteliste der Engine lebt nur im Speicher. Damit
ein offener Vorfall nach einem Neustart nicht ohne Datensatz bleibt, nimmt jeder Abgleich (Start,
jeder hinzukommende Router, jeder Takt) gemeldete aktive Wurzeln auf genau einem geladenen
Router ohne Datensatz ihrer Öffnung auf: derselbe Weg und dieselben Prüfungen wie oben (Grund
`incident_reconciled`, Zähler `reconciled`), höchstens `RECONCILE_MAX` (20) neue Datensätze je
Lauf, Überspringen wird dabei nicht gezählt, kein Router-Aufruf, nur Speicher. Ein Eintrag, der
beim Start noch in `SETUP_IN_PROGRESS` steht, wird mit dem nächsten Takt nachgeholt.

**Entscheidungsschnittstelle** (`heal_engine.py`): `HealDecider` ist ein Protocol mit
`propose(context: DecisionContext) -> Proposal`. `DecisionContext` (eingefroren) enthält den
Datensatz, die Router-Kennung, eingestellten und geltenden Modus, Hold, Flotten-Pause,
Modulschalter, Wartung (und ob sie bekannt ist), ob der Router geladen ist, Identitätsstatus
und Rolle aus dem Core, die Ursache, die Quellenfamilien, ob der Vorfall jetzt eine Wurzel
ist, `evidence_sufficient`, die Versuche und Schutzschalter dieses Routers, die Zeit der
Sicherheitsuhr, die Allowlist, die Schwere laut Network Intelligence, ob gerade eine Reparatur
läuft, und `write_path_available` (in 1.53.0 immer `False`). Der Kontext ist eine **tiefe
Kopie** (Review PR #81, P1): Datensatz, Ursache, Hold, Allowlist-Einträge und Versuchs- und
Schutzschalter-Datensätze werden aus ihrer JSON-Form neu gebaut (`to_dict`/`from_dict`).
Auch `object.__setattr__` auf dem, was ein Entscheider oder eine Faktenquelle bekommt, ändert
nichts am Speicher, auch nicht an Hold und Allowlist (zweites Review PR #81: sonst ließe sich
ein Hold beenden oder die gespeicherte Allowlist auf `service.restart` mit Risiko 3 umschreiben).
Dahinter prüft die Engine im Schritt nach PROPOSED: haben sich während der Entscheidung der
Datensatz, irgendein Hold (`LoopState.holds`, auch der der Flotte) oder die Einstellungen
(Modulschalter, Grenzen, Modi, Allowlisten) trotzdem geändert (`to_dict()` vorher und
nachher), wird nichts angewandt, alle drei werden aus ihrer Form vor der Entscheidung
wiederhergestellt und der Fall einmal gezählt (`decision_tampered`). Der Datensatz kommt in
jedem Fall unter seiner Kennung zurück: ob er an Ort und Stelle geändert, durch ein anderes
Objekt ersetzt oder aus dem Speicher entfernt wurde (drittes Review PR #81); der nächste Takt
entscheidet ihn dann neu. Scheitert der Vergleich selbst (etwa ein Hold ohne JSON-Form), gilt
das als Änderung. Nicht Teil der Prüfung sind die übrigen Teile des Speichers (Sperren,
Doppelten-Kennungen, Versuche, Schutzschalter, Wartungsfenster). **Gewollt:** das gilt
für jedes Schreiben in den Speicher während einer Entscheidung, auch ein an sich
rechtmäßiges (etwa ein Hold, der die Lage nur strenger macht). Ein Entscheider oder eine
Faktenquelle schreibt nie in den Speicher; tut sie es doch, wird die Entscheidung verworfen,
das Schreiben zurückgenommen und der Takt versucht es erneut. Die Route `plans` prüft das
nicht nach; sie verlässt sich auf die Kopien und speichert nichts.
`Proposal` trägt `Decision`, `Risk`, Playbook, Voraussetzungen, geplante Änderungen,
erwartete Wirkung, `executable`, die Katalogaktion (`action_type`) und eine Erklärung als
reines JSON. Der Entscheider muss rein sein (kein I/O, kein Router, keine Änderung am
Speicher); er läuft im Event-Loop, auch für die Route `plans`.

**Die Richtlinie in der Engine (Paket X).** Die laufende Engine (`async_setup_self_healing`)
benutzt `PolicyDecider`: er bildet den Kontext auf einen `heal_policy.DecisionInput` ab und
ruft `heal_policy.gate` (nie `decide` direkt, nie eine eigene Entscheidung); der Vorschlag
entsteht aus der Entscheidung des Gates (`to_model`, `risk.to_model`, `to_impact` bei
schreibenden Aktionen) und ist **nie** ausführbar. Geplante Änderungen gibt es nur bei einer
schreibenden Aktion mit handelndem Ergebnis (je Bauteil `kind`, Name, Aktion). Liefert das
Gate keine Entscheidung (Modul aus), gilt `ObserveOnlyDecider` mit der Erklärung des Gates.
Eine Ausnahme der Richtlinie zählt `decider_failed`, und `ObserveOnlyDecider` gilt
(`insufficient_evidence`, Score 0, Grund `no_decision_policy`, Risiko unbewertet).
`HealEngine(hass)` ohne Entscheider nutzt weiter `ObserveOnlyDecider` (Tests, Rückfall).

Ein Ablauf: Wurzelvorfall → Datensatz DETECTED → ANALYZED (Ursache von Network
Intelligence) → `context_for` (Speicher auf der Sicherheitsuhr, Core, Network Intelligence)
→ `PolicyDecider.propose` → Faktenquelle → `DecisionInput` → `gate` → Entscheidung des
Gates → `Proposal` → Prüfung der Engine (Typ, Klammer unten, unverändert) → PROPOSED. Der
Datensatz trägt **nur die Entscheidung über seine eigene Aktion**, `observe.evaluate` (Risiko
0, kein Router-Aufruf; die Buchungsparameter `incident`/`first_seen` werden zu `{}`, nur wenn
sie genau die des Datensatzes sind): **Recommended**, nur lesend, keine geplante Änderung.

**Kandidat einer Faktenquelle** (Review PR #81, P2b, Entscheidung des Koordinators): nennt eine
Quelle eine Kandidatenaktion (etwa `service.restart`), wird sie ebenfalls über das Gate
entschieden, erscheint aber **nur** in der Erklärung von `plans`, unter `candidate` mit
`label: "candidate"` und `note: "not_the_record_decision"` (Aktion, Playbook, Ergebnis,
Entscheidung, Gate, Fakten, geplante Änderungen, deutsche Texte). Parameter stehen dort nur
so, wie der Katalog sie geprüft hat (`candidate.policy.params`; bei einer Ablehnung leer), nie
die rohen Parameter der Quelle (zweites Review PR #81). Ergebnis, Risiko,
Playbook und geplante Änderungen des Datensatzes kommen nie vom Kandidaten; am Modell ändert
sich nichts. Scheitert die Bewertung des Kandidaten, steht dort `error: candidate_failed`
(gezählt), der Datensatz bleibt unberührt. **Pflicht für ein späteres Paket:** soll ein
Kandidat ausgeführt werden können, muss er ein eigener Datensatz werden (eigene Aktion,
eigene Parameter, eigene Bauteile), damit die Bindung einer Freigabe die Aktion abdeckt, die
wirklich laufen würde, und nicht den Observe-Datensatz.

**Welche Fakten die Engine füllt** (nur, was sie im Speicher hat; ihr Wert gilt immer, auch
`None`, nie der einer Faktenquelle): Rolle (`gateway`, `access_point`, `unknown`, sonst
unbekannt), Identität bestätigt (`identity_status == "confirmed"`), Wartung (Markierung oder
Network Intelligence; ohne Network Intelligence unbekannt), Schutzschalter offen und frühere
Fehlversuche in 24 h (`prior_failed_attempts`) aus dem `LoopState` auf der Sicherheitsuhr für
die Schlüssel der Kandidatenaktion, Wurzel oder Kind, Vorfallart, Ursachenstufe, -status und
-konfidenz, Zahl der Quellenfamilien. Modus, Hold, Flotten-Pause, Modulschalter und Allowlist
gehen an das Gate, `guards_green` ist `None`. **Unbekannt bleiben** Erreichbarkeit, abhängige
Router, Clients, Management-Weg, Funk-Uplink, Dienstfakten, Security-Erkennungen,
`diag_enabled`, Frische, Befund am Ziel, Ursache außerhalb, zeitliche Nähe und
Konfigurationsänderungen in 24 h. Ein geladener Router-Eintrag sagt nichts über die
Erreichbarkeit und wird nicht als `reachable` gelesen. Seit dem Review von PR #81 gehören der
Engine auch:

- **Schwere** aus dem Vorfall von Network Intelligence (`info`, `warning`, `critical`; jeder
  andere Wert, ein fehlender oder ein anderer Vorfall mit derselben Kennung: unbekannt).
- **Gleichzeitige Reparatur** aus dem Speicher: die Reparatursperre des Routers ist gehalten
  (jeder Halter) oder ein anderer Datensatz des Routers steht in `EXECUTING`, `VERIFYING`,
  `ROLLBACK_PENDING` oder `ROLLING_BACK`. Der Speicher ist in dieser Integration der einzige
  Weg zu einer Reparatur, also beantwortet er die Frage wahrheitsgemäß; eine Faktenquelle kann
  sie nicht setzen.
- `diag_enabled` bleibt bei der Faktenquelle: der Schalter der Netzwerkdiagnose ist keine
  Option des Router-Eintrags, sondern der Zustand des Moduls `NetDiagnostics`
  (`hass.data`); ein späteres Paket kann ihn dort lesen.

**Naht für E und F** (`HealFactsProvider`): ein Protocol mit `facts(context) -> HealFacts`.
`HealFacts` (eingefroren, geprüft) nennt eine Kandidatenaktion mit Parametern (Standard: die
des Datensatzes), einen `RiskContext`, `IncidentFacts`, `config_change_24h` und das Playbook.
Standard ist `UnknownFactsProvider` (alles unbekannt). Die Quelle bekommt ihre **eigene tiefe
Kopie** des Kontexts (was sie daran ändert, erreicht weder den Speicher noch den Kontext, den
die Richtlinie liest); eine Ausnahme (`facts_failed`), ein anderer Typ oder ein nachträglich
veränderter Wert (`facts_invalid`, `HealFacts` wird mit `replace` neu geprüft) heißt „nichts
bekannt“.
Paket E (Vorabprüfungen) und F (Playbooks) setzen eine eigene Quelle ein:
`HealEngine.decider = PolicyDecider(provider)`.

**Die Klammer aus C1 bleibt für alles, was schreiben könnte:** eine handelnde Empfehlung ohne
bestätigte Ursache und mit weniger als zwei Quellenfamilien (nur zeitliche Nähe oder ein
einzelner Hinweis) → `insufficient_evidence` mit `why_not = insufficient_evidence_sources`
und Score höchstens 0,59 (`decision_clamped`). Ausgenommen ist nur ein Schritt mit Risiko 0,
der nichts schreibt: Aktion im Katalog, `writes` falsch, Grundrisiko 0, vorgeschlagenes
Risiko 0, keine geplante Änderung (heute `observe.evaluate`). `diag.refresh` (Risiko 1) und
jede unbekannte Aktion werden weiter geklammert.

Ausführbar ist in 1.53.0 nichts: `plan_for` meldet immer `executable: false`, die Blocker als
Codes (`no_write_path`, `mode_observe`, `router_held`, `fleet_paused`, `module_disabled`,
`in_maintenance`, `identity_not_confirmed`, `router_not_loaded`,
`insufficient_evidence_sources`, `nothing_executable`, `not_in_planning`) und seit Paket X
die Erklärung der Richtlinie: Wertzeilen, ausgelöste Regeln, Codes, Risiko, die Antwort des
Gates (Erlaubnis, Modus, Gründe; `executable_now` immer falsch), bekannte und unbekannte
Fakten und die deutschen Texte aus `REASON_TEXT_DE`. Gespeichert wird beim Lesen nichts.

**Modus:** Engine, Routen und Diagnose zeigen `HealEngine.effective_mode` =
`heal_policy.effective_mode` für Risiko 1: Modul aus, Hold oder Flotten-Pause → Observe.
`SelfHealingStore.effective_mode` (Freigabe statt Auto-Heal in der Pause) bleibt unverändert,
die Engine liest ihn nicht mehr.

**Leistung:** ereignisgetrieben plus ein Takt alle 5 Minuten; gelesen wird nur Speicher
(Vorfälle von Network Intelligence, Registry des Core), geschrieben nur über das verzögerte
Schreiben des Speichers. Kein Coordinator-Listener, kein Refresh, kein Poll; die Aufrufliste
zweier Polls ist mit laufender Engine, einem Vorfall und einem Takt gleich der ohne
(Test `test_zero_extra_router_calls`). **Bekannte Kosten** (Messung des zweiten Reviews von
PR #81, keine Änderung): mit der Richtlinie ist die Route `plans` 3- bis 4-mal langsamer als
mit `ObserveOnlyDecider`, rund 1 ms je Plan, linear in der Zahl der offenen Datensätze. Die
Prüfung nach der Entscheidung wächst linear mit Einstellungen und Holds (Messung des dritten
Reviews: rund 0,4 ms je Entscheidung bei 10 Routern, 3 ms bei 100).

**DECIDED (C1):**

- Ein Schalter für die Flotte, wie bei der Time Machine; ein Eintrag mit „aus“ schaltet aus.
- Quelle sind die von Network Intelligence gemeldeten Vorfälle, nicht die Rohliste: Kinder,
  kurze Störungen, Vorfälle unter `notify_min_severity` und Vorfälle in der Wartung erzeugen so
  keinen Datensatz. Die Bus-Meldung ist nur der Auslöser; was gemeldet ist, sagt Network
  Intelligence selbst (Review PR #78).
- Je Router höchstens ein offener Observe-Datensatz (Bauteil-Doppelte des Speichers ohne
  Bauteil = der Router); weitere Wurzeln warten in der Engine. Die Warteliste geht bei einem
  Neustart verloren; Network Intelligence meldet offene Vorfälle nach einem Neustart nicht neu
  (geprüft: `_announced` ist gespeichert). Das Nachholen im Abgleich gibt ihnen ihren Datensatz.
- Flotten- und Mehr-Router-Vorfälle erzeugen keinen Datensatz.
- Zeitpunkte sind die Wanduhr der Engine, wenn sie handelt; geschlossen wird nur aus
  DETECTED, ANALYZED oder PROPOSED.
- Diagnose ohne Kennungen: nur Zähler, Stufen, Gründe und Restzeiten.

## 3. Datenmodell

Ein Datensatz `RemediationAction` je Reparaturversuch (`heal_model.py`). Alle Teile sind
unveränderliche Dataclasses (`frozen=True`); jede Änderung erzeugt einen neuen Datensatz.
`to_dict()`/`from_dict()` prüfen jedes Feld; ein ungültiges Feld wirft `HealModelError`, und
die Meldung nennt nur den Feldnamen, nie den Wert.

| Feld | Inhalt |
|---|---|
| `action_id` | `rem_` + 32 hex |
| `router_id` | `rtr_` + 32 hex (die Router-Kennung des Enterprise Core) |
| `state`, `history` | Zustand und Verlauf (Abschnitt 4); fest: nur `transition()` ändert sie |
| `created_at`, `updated_at` | Wanduhr in Sekunden, auf Millisekunden gerundet; `updated_at` = Zeitpunkt des letzten Übergangs |
| `action_type`, `params` | Katalog-Kennung (Kleinbuchstaben, Punkte) und Parameter: höchstens 8 Schlüssel, nur Zahlen, Wahrheitswerte, kurze Wörter oder Listen davon |
| `incident_id`, `incident_type`, `incident_reopen` | Wurzelvorfall von Network Intelligence und wie oft er wieder geöffnet wurde |
| `components` | höchstens 16 typisierte Bauteile, z. B. `{"kind": "service", "name": "dnsmasq"}` |
| `cause` | `{code, status, level, confidence, source_families}` – von Network Intelligence übernommen, hier nie neu berechnet |
| `playbook_id`, `playbook_version` | welches Playbook in welcher Fassung |
| `decision` | Ergebnis (eines von fünf), `score`, `factors[]` (`{factor, value, reason}`), `why`, `why_not` |
| `risk` | `{risk_class 0..3, reasons[]}` |
| `prerequisites`, `planned_changes`, `expected_impact` | Listen; Auswirkung `{clients_on_router, clients_on_component, dependants (Router-Kennungen), est_outage_s}` – Zahlen, keine Client-Namen |
| `preflight` | Liste `{check, outcome pass/fail/unknown, reason}` |
| `approval` | `{status, guard_approval_id (apr_…), binding_hash, requested_by, decided_by, expires_at}`; `requested_by`/`decided_by` sind **Akteursarten**, keine Benutzer |
| `backup_ref` | `{version_id (bkp_…) oder null, reason}`; für einen Dienst-Neustart `null` (Plan, Paket G: der Neustart schreibt keine Konfiguration, lädt aber die **gespeicherte** – eine abweichende gespeicherte Konfiguration sperrt ihn, Abschnitt 9.1) |
| `execution` | `{attempt_no, intent_written_at, call_started_at, call_finished_at, call_result ok/rejected/inconclusive}` |
| `verification` | `{result resolved/partial/not_resolved/unknown/new_fault, before{}, after{}, checks[]}`; `before`/`after` höchstens 32 Schlüssel, Listen höchstens 32 Einträge |
| `rollback` | `{mechanism, statement, status}`; `mechanism` ist immer `none` |
| `audit_refs` | höchstens 64 Audit-Kennungen (`evt_…`) |
| `state_fingerprint` | sha256 des Zustands, an den eine Freigabe gebunden ist |
| `idempotency_id` | `idm_` + Hash des Idempotenz-Schlüssels; der Schlüssel selbst wird **nie** gespeichert |
| `flags` | `interrupted`, `in_maintenance`, `acknowledged_by_admin`, `hold_released` |

Abweichungen vom Entwurf (alle in Paket B):

- **DECIDED: kein `entry_id` im Datensatz.** `router_id` ist maßgeblich; eine HA-Eintragskennung
  sieht für die Maskierung des Core wie Schlüsselmaterial aus und gehört nicht in diese Datei.
- **DECIDED: `cause.code` statt `cause.key`**, `reason` statt `reason_key`, `statement` statt
  `statement_key`. Der Core behandelt jeden Feldnamen mit „key“ als geheim.
- **DECIDED: der Verlauf speichert nur Akteursarten** (`engine`, `admin`, `recovery`). Welcher
  Benutzer gehandelt hat, steht im Audit-Log des Core, nicht hier.
- **DECIDED: Idempotenz- und Doppelt-Kennungen sind Hashes** (`idm_`, `dda_`, `ddi_`, `ddc_`),
  nie die Rohwerte. Sperren tragen eine eigene Kennung `lck_` (Abschnitt 10).
- **DECIDED (Review PR #75): ein Risiko ohne Bewertung zählt als das höchste** (`risk_class`
  ist ohne Angabe 3). Ein Datensatz, den noch niemand bewertet hat, kommt so nie als
  „nur lesend“ an einer Sperre (Hold, Abschnitt 5.1) vorbei.

Hilfsfunktionen: `action_dedupe_id(router_id, action_type, params)` (gleiche Eingabe → gleiche
`dda_`-Kennung), `incident_dedupe_id(incident_id)` (`ddi_`, flottenweit),
`component_dedupe_id(router_id, component)` (`ddc_`), `component_ref(component)`
(`kind:name` für die Schlüssel des Schleifenschutzes, bei zu langem Namen `cmp_` + Hash),
`idempotency_id(raw)` (`idm_`) und `binding_hash(action, catalog_version=…)` (sha256 über
Router, Aktion, Parameter, Katalog- und Playbook-Fassung, Vorfall mit Wiederöffnungszahl und
Zustands-Fingerabdruck).

### 3.1 Feldregeln (Review PR #75)

Kein sicherheitsrelevantes Feld lässt sich außerhalb seines Übergangs ändern. Es gibt nur drei
Wege, einen Datensatz zu ändern: `transition(…, changes=…)` (mit dem Zustandswechsel),
`with_changes(**felder)` (ohne Zustandswechsel, Speicher: `update()`) und
`with_flags(in_maintenance=…, acknowledged_by_admin=…)` (Speicher: `update_flags()`;
`hold_released` setzt nur `release_hold()`).

**Nie änderbar** (weder `with_changes` noch `transition`): `action_id`, `router_id`, `state`,
`history`, `created_at`, `updated_at` (diese vier setzt nur `transition` selbst),
**`action_type`, `params`, `incident_id`, `components`, `idempotency_id`** (die Eingaben der
Doppelt-Prüfung, Punkt P1-2) und **`flags`**.

**DECIDED (P1-2): die Eingaben der Doppelt-Prüfung werden nach DETECTED eingefroren**, statt
die Doppelt-Tabellen bei jeder Änderung neu zu buchen. Begründung: die Engine legt den
Datensatz erst an, wenn das Playbook die Aktion gewählt hat; einfrieren passt zu ihrem Ablauf,
ist einfacher und strenger. Soll eine andere Aktion laufen, entsteht ein neuer Datensatz (der
alte wird abgebrochen).

| Feld | wann änderbar |
|---|---|
| `incident_type`, `incident_reopen`, `cause`, `playbook_id`, `playbook_version`, `decision`, `risk`, `prerequisites`, `planned_changes`, `expected_impact`, `backup_ref`, `state_fingerprint` | nur in der Planung (DETECTED, ANALYZED, PROPOSED, PREFLIGHT): `with_changes` oder ein Übergang **aus** einem dieser Zustände |
| `preflight` | Planung (auch `with_changes`) oder ein Übergang aus APPROVED |
| `rollback` | Planung (auch `with_changes`) oder ein Übergang aus FAILED, ROLLBACK_PENDING, ROLLING_BACK |
| `approval` | nur mit einem Übergang aus der Planung oder aus WAITING_APPROVAL, dazu APPROVED → CANCELLED; ab WAITING_APPROVAL bleiben `guard_approval_id` und `binding_hash` gleich (die Bindung ändert sich nie) |
| `execution` | nur mit einem Übergang aus APPROVED, EXECUTING oder VERIFYING; `intent_written_at` und `attempt_no` nur beim Eintritt in EXECUTING (den Zeitpunkt setzt das Modell, die Nummer der Speicher) |
| `verification` | nur mit einem Übergang aus PREFLIGHT, APPROVED, EXECUTING, VERIFYING, ROLLING_BACK |
| `audit_refs` | jederzeit, aber nur anhängen (die alten Einträge bleiben vorn, in ihrer Reihenfolge) |
| `flags.interrupted` | nur die Neustartregel (Übergänge mit `interrupts`) setzt es; nichts löscht es |
| `flags.in_maintenance` | `with_flags`, in beide Richtungen |
| `flags.acknowledged_by_admin` | `with_flags`, nur von `false` nach `true` |
| `flags.hold_released` | nur `SelfHealingStore.release_hold()` (Review 2, P2-2), nur von `false` nach `true`; `update_flags()` lehnt es ab |

`RemediationAction.new()` nimmt `flags`, `approval`, `execution` und `verification` nicht an:
ein neuer Datensatz beginnt mit ihren Standardwerten. **`SelfHealingStore.add()` nimmt nur
solche Datensätze** (`is_new`: DETECTED mit genau einem Verlaufseintrag, `updated_at` =
`created_at`, diese vier Felder auf Standard; Review 2, P3). Ein mit dem Konstruktor oder
`from_dict` gebauter Datensatz mit anderen Werten wird abgelehnt; nur das Laden der Datei
bringt solche Datensätze.

**Stand heute:** gebaut und getestet. Seit Paket C1 legt die Engine Datensätze an (Observe, bis
PROPOSED, Abschnitt 2.1).

## 4. Zustände und Übergänge

17 Zustände (Werte in Kleinbuchstaben): `detected`, `analyzed`, `proposed`, `preflight`,
`waiting_approval`, `approved`, `executing`, `verifying`, `resolved`, `rejected`, `cancelled`,
`failed`, `rollback_pending`, `rolling_back`, `rolled_back`, `escalated`,
`manual_recovery_required`.

**Endzustände:** `resolved`, `rejected`, `cancelled`, `escalated`, `manual_recovery_required`,
`rolled_back`. Aus einem Endzustand führt kein Übergang hinaus (`TerminalStateError`).

Normaler Weg: DETECTED → ANALYZED → PROPOSED → PREFLIGHT → (WAITING_APPROVAL →) APPROVED →
EXECUTING → VERIFYING → RESOLVED.

Es gibt **eine** Tabelle (`heal_model.TRANSITIONS`): 31 Zeilen, 48 erlaubte Paare aus Übergang
und Akteur. E = Engine, A = Administrator, R = Wiederherstellung nach einem Neustart.

| Von | Nach | Wer | Bedingung / Wirkung |
|---|---|---|---|
| DETECTED | ANALYZED | E | |
| DETECTED | CANCELLED | E, A | |
| ANALYZED | PROPOSED | E | auch „nicht möglich“ wird als Vorschlag ohne ausführbare Aktion gespeichert |
| ANALYZED | CANCELLED | E, A | |
| PROPOSED | PREFLIGHT | E, A | |
| PROPOSED | REJECTED | A | |
| PROPOSED | CANCELLED | E, A | |
| PROPOSED | ESCALATED | A | |
| PREFLIGHT | WAITING_APPROVAL | E | |
| PREFLIGHT | APPROVED | E | (Auto-Heal; nicht im Katalog des Schreibwegs) |
| PREFLIGHT | CANCELLED | E, A, R | |
| WAITING_APPROVAL | APPROVED | A | |
| WAITING_APPROVAL | REJECTED | A | |
| WAITING_APPROVAL | CANCELLED | E, A, R | |
| WAITING_APPROVAL | ESCALATED | A | |
| APPROVED | EXECUTING | E | **nur beim ersten Mal** (`first_entry`), **dauerhaft schreiben vor dem Handeln** (`durable`); setzt `execution.intent_written_at` |
| APPROVED | CANCELLED | E, A, R | |
| EXECUTING | VERIFYING | E, R | R setzt `flags.interrupted` |
| EXECUTING | FAILED | E | |
| VERIFYING | VERIFYING | R | nur wenn noch nicht unterbrochen; setzt `flags.interrupted` |
| VERIFYING | RESOLVED | E | |
| VERIFYING | FAILED | E | nur wenn **nicht** unterbrochen |
| VERIFYING | ESCALATED | E, A | |
| VERIFYING | MANUAL_RECOVERY_REQUIRED | E, R | |
| FAILED | ESCALATED | E, A, R | |
| FAILED | ROLLBACK_PENDING | E | nur beim ersten Mal und nicht unterbrochen; heute unerreichbar (kein Mechanismus) |
| ROLLBACK_PENDING | ROLLING_BACK | E | nur beim ersten Mal, dauerhaft schreiben vor dem Handeln |
| ROLLBACK_PENDING | MANUAL_RECOVERY_REQUIRED | E, A, R | |
| ROLLING_BACK | ROLLED_BACK | E | |
| ROLLING_BACK | MANUAL_RECOVERY_REQUIRED | E | |
| ROLLING_BACK | VERIFYING | R | setzt `flags.interrupted` |

`transition(action, to_state, *, actor, ts, reason, changes=None)` gibt einen **neuen**
Datensatz zurück und hängt einen Verlaufseintrag `{from_state, to_state, ts, actor, reason}`
an – mit genau dem übergebenen Zeitpunkt, nie einem selbst erfundenen. Ein Zeitsprung der Uhr
rückwärts wird so festgehalten, wie er kam, nicht „korrigiert“. Höchstens 24 Einträge (der
längste erlaubte Weg hat 13). Verweigert wird mit einer typisierten Ausnahme
(`IllegalTransitionError`, `ActorNotAllowedError`, `PreconditionFailedError`,
`TerminalStateError`, `BadTransitionInputError`); der alte Datensatz bleibt unverändert.

Entscheidungen gegenüber dem Entwurf:

- **DECIDED: ROLLED_BACK bleibt Endzustand**; die Kante ROLLED_BACK → ESCALATED des Entwurfs
  entfällt. Ist der Vorfall danach noch offen, entsteht ein neuer Datensatz.
- **DECIDED: ein unterbrochenes ROLLING_BACK wird VERIFYING** (Rollback-Status `unknown`),
  ein nach dem Neustart noch ausstehender Rollback wird MANUAL_RECOVERY_REQUIRED – ein Rollback
  wird nach einem Neustart nie begonnen.
- **DECIDED: ein Administrator darf aus PROPOSED, WAITING_APPROVAL, VERIFYING und FAILED
  eskalieren**; abbrechen darf er bis APPROVED, ab EXECUTING nicht mehr.
- **DECIDED: die Selbstschleife VERIFYING → VERIFYING (R) gibt es genau einmal**; ein zweiter
  Neustart ändert nichts mehr.

Eigenschaften, die die Tests über alle Wege prüfen: Kein Weg führt zweimal nach EXECUTING
(erschöpfende Suche über 88 Konfigurationen, die Breitensuche des Reviews mit bis zu drei
Neustarts, 200 Zufallswege, im Speicher 40 Zufallsläufe mit Neustarts); die Wiederherstellung
(R) betritt nie EXECUTING, ROLLING_BACK oder APPROVED; nur ein Administrator gibt frei oder
lehnt ab. Die 40 Zufallsläufe bevorzugen den Weg der Engine nach vorn (75 % der Schritte), damit
sie wirklich bis zum dauerhaften Schreiben kommen: gemessen führen 30 von 40 Läufen mindestens
eine Aktion aus, 48 Ausführungen insgesamt, keine doppelt. Der Test verlangt mindestens 20
Läufe und 40 Ausführungen. (Vor dem Review lief dort keine einzige Ausführung.)

**Stand heute:** gebaut und getestet. Seit Paket C1 löst die Engine die Übergänge DETECTED →
ANALYZED → PROPOSED und das Schließen aus; die Übergänge ab PREFLIGHT baut C2 (Abschnitt 18.2).

## 5. Speicher, Neustart, Grenzen, Versionen

Code: `heal_store.SelfHealingStore`. Store `openwrt_router.self_healing`, Version 1.3 (Minor 2
seit Paket D: Versuchsdatensätze tragen zusätzlich `recent`, Abschnitt 10.2; Minor 3 seit C2-B,
Release 1.59.0: Abschnitt `extensions` mit dem Teil `verify` je Datensatz und dem
Verdrängungszähler `evicted_terminal`; ein älterer Stand lädt die Datensätze ohne diesen
Abschnitt und verwirft ihn beim nächsten Schreiben), über
`core_store.create_store` (private Datei, atomares Schreiben, Migrationsfunktion ab dem ersten
Tag). Inhalt:

| Schlüssel | Inhalt |
|---|---|
| `saved_at` | Zeitpunkt des Schreibens |
| `write_seq` | zählt jedes Schreiben; daran erkennt das Rücklesen das eigene Schreiben |
| `settings` | Modul an/aus, Grenzen des Schleifenschutzes, je Router Modus und Allowlist |
| `actions` | die Datensätze (Abschnitt 3) |
| `loop` | Schleifenschutz als Daten (Abschnitt 10), Holds (5.1), Sicherheitsuhr (5.2) |
| `maintenance` | Wartungsfenster für Schnittstellen und Dienste |

**Schreiben.** Eine Änderung im Arbeitsspeicher stellt **ein** verzögertes Schreiben nach
10 s an (weitere hängen sich daran). Sofort geschrieben wird nach dem Laden, wenn die
Neustartregel etwas geändert oder etwas Kaputtes übersprungen hat.

**Schreiben vor dem Handeln** (`async_apply_durable`). Die Übergänge, die die Tabelle als
`durable` markiert (nach EXECUTING und nach ROLLING_BACK), gehen nur hier; der normale Weg
`apply()` lehnt sie ab (`WriteAheadRequiredError`). Ablauf:

1. Übergang prüfen (ein unerlaubter wirft, nichts wird geschrieben).
2. Kein Schreiben, wenn der Speicher nicht geladen (`not_loaded`) oder schon geschlossen ist
   (`closed`), HA herunterfährt (`stopping`; Zustände stopping, final_write, stopped), der
   Router gesperrt ist (`router_held`, Abschnitt 5.1), ein anderer Halter die Router-Sperre
   hat (`router_locked`) oder die offenen Datensätze allein schon zu groß sind (`over_size`).
3. Nur beim Eintritt in EXECUTING: der Schleifenschutz prüft je Schlüssel (Router, Aktion,
   Bauteil) einen offenen Schutzschalter (`breaker_open`), eine laufende Abklingzeit
   (`cooling_down`) und die Versuche in 24 h (`max_attempts`). Geht es weiter, wird der
   Versuch **im selben Schreiben** gebucht: Zeitpunkt in `recent`, Zähler = Versuche in den
   letzten 24 h (gleitendes Fenster, Abschnitt 10.2), Abklingzeit = die längere von `cooldown_s`
   und dem exponentiellen Backoff (`backoff_base_s` · 2^(n−1), höchstens `backoff_cap_s`), nie
   kürzer als eine schon laufende; das Ergebnis des neuen Versuchs ist offen (`last_result`
   `None`); `execution.attempt_no` = Nummer des Versuchs. Alles auf der Sicherheitsuhr
   (Abschnitt 5.2). Das ist eine zweite Linie neben der Entscheidung der Engine (Paket D/I).
4. Die Schreibnummer (`write_seq`) wird **vor** dem Warten vergeben. Die Datei mit dem neuen
   Zustand wird **sofort** geschrieben und **zurückgelesen** (im Executor). Nur wenn die
   gelesene Datei diese oder eine spätere Schreibnummer mit genau diesem Datensatz enthält,
   ändert sich der Datensatz im Arbeitsspeicher, und das Ergebnis ist `ok`.
5. Sonst bleibt der Datensatz, wo er war (`write_failed` bzw. `not_durable`), und das nächste
   Schreiben wird sofort angestellt, damit auf der Platte wieder der wahre Zustand steht. Der
   Aufrufer darf dann den Router **nicht** aufrufen.

**Nebenläufigkeit (Review P1-1).** Es läuft immer nur ein dauerhafter Schritt; `async_flush()`
und `async_close()` warten auf ihn (dieselbe asyncio-Sperre). Solange er läuft, enthält **jede**
Nutzlast, die gebaut wird – ein verzögertes Schreiben oder HAs letztes Schreiben beim
Herunterfahren – schon den neuen Datensatz, die gebuchten Versuche und die Router-Sperre. Kein
späteres Schreiben kann so den alten Zustand zurück auf die Platte legen, nachdem `ok`
gemeldet wurde. Schlägt der Schritt fehl, steht auf der Platte vielleicht kurz der neue Zustand,
obwohl `ok` nicht kam; das ist die sichere Richtung (nach einem Neustart „unbekannt“, nie
wiederholt), und das sofort angestellte Schreiben legt den wahren Zustand zurück. Nach
`async_close()` meldet kein dauerhafter Schritt mehr Erfolg (`closed`). Zwei Tests stellen den
Fall des Reviews nach (Schließen, während das Rücklesen zurückkommt), einer davon mit HAs
echtem Store und Executor.

**DECIDED: Rücklesen statt nur `await async_save`.** Der Entwurf verlangte ein abgewartetes
`async_save`. Das reicht nicht: Bis Home Assistant 2026.12 fängt `Store.async_save` einen
Schreibfehler (`WriteError`) selbst ab, schreibt ihn ins Log und kehrt normal zurück. Ab 2027.1
reicht es den Fehler an den Aufrufer weiter. Während HA herunterfährt, schreibt keine Version,
sondern merkt sich die Daten für das letzte Schreiben. Beide Wege enden gleich, nur der Grund
unterscheidet sich:

| Was passiert | Home Assistant | Grund | Woran erkannt |
|---|---|---|---|
| Schreiben scheitert, HA meldet es | ab 2027.1 | `write_failed` | Ausnahme aus `async_save` |
| Schreiben scheitert, HA loggt nur | bis 2026.12 | `not_durable` | Rücklesen findet den Datensatz nicht |
| Schreiben kehrt ohne Fehler zurück, die Datei fehlt oder ist alt | jede | `not_durable` | Rücklesen |
| Rücklesen selbst scheitert | jede | `not_durable` | Rücklesen |

In jedem Fall bleibt der Datensatz in APPROVED, die Router-Sperre wird freigegeben, und der
Router wird nicht aufgerufen. Die Engine beendet den Datensatz danach mit diesem Grund
(CANCELLED), die verbrauchte Freigabe verfällt. Ein neuer Versuch braucht einen neuen Datensatz
und eine neue Freigabe. Tests: mit HAs echtem Store auf einer temporären Platte
(`test_the_real_store_reports_a_write_that_is_not_on_disk`, prüft auch, welchen Weg die
installierte HA-Version geht) und mit der Engine samt gezählten Router-Aufrufen
(`test_a_write_that_is_not_on_disk_never_reaches_the_router`). Geprüft am 2026-12-31 mit
HA 2026.12.4 und 2027.1.0b0 unter Python 3.14.

Während ein solches Schreiben läuft, ist der Datensatz gesperrt (`BusyError` für andere
Änderungen), und die Router-Sperre ist schon vergeben, damit sich niemand dazwischen drängt.

**Neustartregel** (`heal_model.restart_recovery`, angewendet beim Laden mit dem Akteur
`recovery` und dem Zeitpunkt des Ladens):

| Gefunden beim Laden | Danach | Grund im Verlauf |
|---|---|---|
| EXECUTING, ROLLING_BACK, VERIFYING (noch nicht unterbrochen) | VERIFYING, `interrupted` | `interrupted_by_restart` |
| ROLLBACK_PENDING | MANUAL_RECOVERY_REQUIRED | `rollback_lost_on_restart` |
| APPROVED, WAITING_APPROVAL | CANCELLED, Freigabe `invalidated` | `approval_lost_on_restart` |
| PREFLIGHT | CANCELLED | `preflight_lost_on_restart` |
| FAILED | ESCALATED | `failed_before_restart` |
| DETECTED, ANALYZED, PROPOSED, Endzustände | unverändert | – |

Eine unterbrochene Aktion heißt „Ergebnis unbekannt, muss geprüft werden“ und wird **nie noch
einmal ausgeführt**. Freigaben des Guards leben nur im Arbeitsspeicher und sind nach einem
Neustart weg; deshalb verfällt auch die Freigabe hier. **DECIDED:** PREFLIGHT wird abgebrochen
(die Prüfung muss neu laufen) und FAILED eskaliert (die Entscheidung über einen Rollback fiel
vor dem Neustart nicht mehr). Nach einer Unterbrechung ist der Schutzschalter des Schlüssels
offen (seit Paket I abgeleitet aus dem Datensatz, Abschnitt 10.4). Macht die Neustartregel eine Aktion, die schon EXECUTING
erreicht hatte, endgültig (FAILED → ESCALATED, ROLLBACK_PENDING → MANUAL_RECOVERY_REQUIRED),
wird ihr Router gesperrt wie in Abschnitt 5.1. Diese Holds ohne Ende setzt jedes Laden aus den
Datensätzen neu (Abschnitt 5.1), auch wenn der Schleifenschutz in der Datei kaputt war.

Sperren und Doppelt-Kennungen werden beim Laden aus den Datensätzen neu aufgebaut. **Sperren
von Schreibzugriffen außerhalb der Engine fallen beim Laden weg** – nach einem Neustart kann
keiner davon mehr laufen. Holds (5.1) und die Sicherheitsuhr (5.2) stehen in der Datei und
überleben den Neustart.

**Verlust und Schaden.** Eine fehlende Datei ist ein erster Start (Standardwerte). Eine
unlesbare, fremde oder neuere Hauptversion startet leer, bleibt als `.bak` (bzw. HAs
`.corrupt.<Zeit>`) liegen, **pausiert Auto-Heal für die ganze Flotte** für 24 h (Grund
`store_lost`), weil Versuche und Schutzschalter unbekannt sind, und **sperrt die ganze Flotte**
für 24 h (Hold `store_lost`). Einzelne kaputte Teile (Datensatz, doppelte Kennung,
Einstellungen, Wartungsliste, Schleifenschutz) werden übersprungen und gezählt; dann gibt es
ebenfalls eine `.bak`-Kopie und die Pause (Grund `store_damaged`), und:

- ein kaputter Datensatz oder ein kaputtes Wartungsfenster mit **lesbarer** Router-Kennung
  sperrt diesen Router für 24 h (Hold `record_unreadable`);
- ist die Router-Kennung nicht lesbar oder der Schleifenschutz kaputt, wird die **ganze Flotte**
  für 24 h gesperrt;
- zeigt ein kaputter Datensatz in seinem rohen `state` oder Verlauf (`history[].to_state`) noch
  EXECUTING, VERIFYING oder ROLLING_BACK (ein Router-Aufruf kann gelaufen sein), gilt der Hold
  **ohne Ende**, nur ein Administrator hebt ihn auf (Review 2, Punkt 3) – für seinen Router,
  bei unlesbarer Router-Kennung für die Flotte.

**Größe beim Lesen (Paket L1).** Ist die Datei größer als `STORE_READ_MAX_BYTES` (10 MB, das
Zehnfache der Schreibgrenze, weil ein verzögertes Schreiben mit nur offenen Aktionen über 1 MB
gehen darf), wird sie **nicht gelesen**: derselbe Weg wie bei einer unlesbaren Datei (`.bak`,
leer, Pause und Hold `store_lost`, Zähler `load_failed` und `load_too_big`). Die Prüfung steht
in `heal_store.py` vor dem gemeinsamen Lader des Core; der Lader selbst und die Speicher der
anderen Module bleiben unverändert. Ist die Größe nicht zu ermitteln, entscheidet der Lader wie
bisher. Test: `tests/test_heal_l1_v1530.py`.

**DECIDED (Koordinator, P2-7):** gesperrt heißt Observe, Freigabe und Auto-Heal blockiert; die
Sperre gilt 24 h oder bis ein Administrator sie aufhebt, steht in der Datei und ist sichtbar
(`router_hold()`, `stats()["holds"]`). Kaputte Einstellungen heißen Standardwerte, also Observe
für jeden Router.

**DECIDED (Koordinator, Review 2 Punkt 3):** ein kaputter Datensatz, der noch zeigt, dass er
einen Router-Aufruf erreicht hat, sperrt ohne Ende; ohne diesen Hinweis bleiben es 24 h.
**DECIDED (Unter-Sitzung):** ist dabei die Router-Kennung nicht lesbar, wird die **Flotte** ohne
Ende gesperrt – der Ausgang ist auf irgendeinem Router unbekannt, und nur ein Administrator kann
sagen, auf welchem. Ein beendeter Datensatz mit einem solchen Verlauf zählt ebenso (streng:
der Verlauf allein entscheidet, nicht, ob der Ausgang bekannt war).

**Grenzen** (keine davon wirft je eine laufende Aktion hinaus; alle Zeiten auf der
Sicherheitsuhr, Abschnitt 5.2):

| Grenze | Wert | Verhalten |
|---|---|---|
| Datensätze gesamt | 500 | ein neuer verdrängt den ältesten Endzustand, nie einen, den ein geltender Hold nennt (Review 3); gibt es keinen, wird er abgelehnt (`CapacityError`) |
| offene je Router | 20 | darüber wird ein neuer abgelehnt |
| Aufbewahrung Endzustände | 90 Tage Sicherheitsuhr ab dem Ende | `prune()` entfernt ältere; gemessen ab der Sicherheitszeit, zu der der Datensatz endete (`loop.terminal_at`), nie an seinen Wanduhr-Stempeln (Review 2, P2-4) |
| Idempotenz | 24 h, höchstens 1000 | die Kennung einer **offenen** Aktion bleibt immer; die einer beendeten ist nach 24 h vergessen (siehe unten) |
| Wartungsfenster | höchstens 100, beendete 90 Tage | ein Fenster fällt erst, wenn Wanduhr **und** Sicherheitsuhr 90 Tage über seinem Ende sind (seine Zeiten sind Wanduhr-Zeiten des Administrators) |
| Versuchszähler | 7 Tage ohne Versuch, nur außerhalb des 24-h-Fensters und ohne laufende Abklingzeit, höchstens 1000 (die Obergrenze verdrängt nur solche) | |
| Schutzschalter | ein **offener** bleibt immer; geschlossene 90 Tage, höchstens 1000 | |
| Holds | ohne Ende nur durch einen Administrator; mit Ende danach | |
| Fremd-Schreibzugriffe | die letzten 200 | |
| Datei | 1 000 000 Byte | darüber fallen Endzustände, die ältesten zuerst (nie einer, den ein geltender Hold nennt) – aber **nur, wenn das die Datei unter die Grenze bringt**. Sind die offenen Datensätze allein schon zu groß, fällt nichts (Review P2-10): ein verzögertes Schreiben wird trotzdem ausgeführt (gezählt, `save_over_size`), weil sonst eine offene Aktion verloren ginge, und ein Schreiben vor dem Handeln wird abgelehnt (`over_size`) |

**Idempotenz (Review P2-5).** Eine bekannte Idempotenz-Kennung, deren Datensatz fehlt
(verdrängt oder entfernt), wird abgelehnt (`IdempotencyExpiredError`) und **nie** zu einer neuen
Aktion. Nach Ablauf (24 h auf der Sicherheitsuhr, Aktion beendet) ist die Kennung vergessen; eine
Wiederholung darf dann einen neuen Datensatz anlegen. Was eine zweite Ausführung trotzdem
verhindert, zeigen Tests: ist die erste Aktion noch offen, gibt die Doppelt-Prüfung sie zurück
(ihre Kennung wird auch nie vergessen); ist sie beendet, lehnt der Schleifenschutz beim
dauerhaften Schritt mit `cooling_down` bzw. `max_attempts` ab.

**Größe.** Die Größe ist eine Schätzung nach oben aus den zwischengespeicherten Größen der
Datensätze (je Datensatz einmal in seiner Tiefe in der Datei gemessen, plus Trennzeichen);
nur der Teil außerhalb der Datensätze wird je Schreiben serialisiert. Früher wurde die ganze
Nutzlast bei jedem Verdrängen neu serialisiert (rund 70 ms nahe 1 MB in der Ereignisschleife).

Gemessen (Python 3.13, HAs eigene JSON-Serialisierung, eingerückt wie HA schreibt): ein
vollständig gefüllter Datensatz wie in `full_action()` der Tests hat **5 908 Byte**, ein neuer
2 269 Byte. 500 vollständige Datensätze wären 2 952 828 Byte; die Dateigrenze hält also
höchstens rund 170 solcher Datensätze, die übrigen Endzustände fallen vorher. Offen können bei
20 je Router und rund 6 KB je Datensatz für etwa 8 Router alle gleichzeitig in der Datei
stehen. **DECIDED:** 1 MB aus dem Entwurf beibehalten; die Grenze ist die strengere, und eine
Aktion, die nicht mehr sicher in die Datei passt, wird nicht ausgeführt.

### 5.1 Gesperrte Router (Holds)

Ein **Hold** (`heal_model.RouterHold`, in `loop.holds`, Schlüssel Router-Kennung bzw. `""` für
die Flotte) ist etwas anderes als die Router-Sperre (`LockRecord`): die Sperre gilt, solange
eine Reparatur läuft; ein Hold bleibt danach, bis ein Administrator ihn aufhebt oder seine Zeit
abläuft. Solange ein Hold gilt:

- ist der wirksame Modus des Routers Observe (`effective_mode()`), auch wenn Approval oder
  Auto-Heal eingestellt ist;
- lehnt der Speicher für eine Aktion mit Risiko 1 oder mehr jeden Schritt zu einem Schreiben ab:
  WAITING_APPROVAL, APPROVED, EXECUTING, ROLLBACK_PENDING, ROLLING_BACK (`RouterHeldError` bzw.
  `router_held`);
- laufen nur lesende Diagnosen (Risiko 0) weiter.

| Grund | wann | Ende |
|---|---|---|
| `outcome_unknown` | eine Aktion, die EXECUTING erreicht hatte, endet in MANUAL_RECOVERY_REQUIRED | nur Administrator |
| `outcome_escalated` | eine solche Aktion endet in ESCALATED – außer wenn der Router den Aufruf sauber abgelehnt hat (EXECUTING → FAILED mit `call_result` `rejected`, nicht unterbrochen) | nur Administrator |
| `record_unreadable` | kaputter Datensatz beim Laden (Router, sonst Flotte) | 24 h oder Administrator; **nur Administrator**, wenn sein roher Zustand oder Verlauf noch EXECUTING, VERIFYING oder ROLLING_BACK zeigt |
| `store_lost` | Datei verloren, unlesbar oder neuer (Flotte) | 24 h oder Administrator |
| `stuck_released` | ein Administrator beendet eine hängende Aktion (`admin_release_stuck`) | nur Administrator |
| `lock_forced` | ein Administrator entfernt eine hängende Fremd-Sperre (`admin_force_release_lock`) | nur Administrator |

**DECIDED (Koordinator, P2-8):** ein Hold mit Grund, Zeitpunkt und Aktions-Kennung, getrennt von
der Router-Sperre, steht in der Datei und gilt bis zur ausdrücklichen Freigabe durch einen
Administrator (`release_hold(router_id oder None, actor=admin, ts=…)`); lesende Diagnosen
(Risiko 0) sind nicht blockiert. Treffen zwei Holds auf denselben Schlüssel, bleibt der, der
länger gilt.

**Holds aus den Datensätzen (Review 2, P2-2).** Die Holds `outcome_unknown` und
`outcome_escalated` folgen aus den beendeten Datensätzen selbst (`hold_reason_for`). Jedes Laden
setzt sie für jeden solchen Datensatz neu, ohne Ende – ein kaputter Abschnitt `loop` macht aus
ihnen also nicht mehr einen 24-h-Hold der Flotte. Hebt ein Administrator den Hold eines Routers
auf, markiert `release_hold()` jeden beendeten Datensatz dieses Routers, dessen Ende einen Hold
setzt, mit `flags.hold_released`; markierte Datensätze setzen ihren Hold nicht wieder. Das
geschieht **nur, wenn wirklich ein Hold aufgehoben wurde** (Rückgabe True); ohne Hold ändert
`release_hold()` nichts und gibt False zurück, kann also nie stillschweigend künftige Holds
entschärfen (Review 3). **DECIDED (Unter-Sitzung, Review 3):** diese Variante statt „True,
wenn markiert“, weil ein Aufruf ohne Hold sonst die Wiederherstellung nach einem kaputten
Abschnitt `loop` abschalten könnte.

Der Datensatz hinter einem geltenden Hold wird **nie verdrängt und nie nach 90 Tagen entfernt**
(weder beim Anlegen noch wegen der Dateigröße noch von `prune()`; Review 3): sonst bliebe nach
einem kaputten Abschnitt `loop` nichts, woraus der Hold wieder entsteht. Erst nach der Freigabe
gilt seine Aufbewahrung wieder. Holds ohne Datensatz (`lock_forced`, `record_unreadable`,
`store_lost`) kommen bei einem kaputten Abschnitt `loop` nicht zurück; dann gilt der 24-h-Hold
der Flotte.

**Auswege für den Administrator (Review P3).** `admin_release_stuck(action_id, actor=admin, ts=…)`
führt eine Aktion, die in EXECUTING, VERIFYING oder ROLLING_BACK hängt, über die
Wiederherstellungskanten (EXECUTING/ROLLING_BACK → VERIFYING mit `interrupted`, dann →
MANUAL_RECOVERY_REQUIRED) heraus, gibt die Router-Sperre frei und hinterlässt den Hold
`stuck_released`; nie eine neue Ausführung oder einen Rollback.
`admin_force_release_lock(router_id, actor=admin, ts=…)` entfernt eine hängende Fremd-Sperre
und hinterlässt den Hold `lock_forced`; eine Sperre der Engine fasst es nicht an. Beides prüft
nur die Akteursart; dass wirklich ein HA-Administrator handelt und das Audit, kommt mit den
Routen (Paket C2/F).

**Bekannte Grenze in 1.53.0 (Paket L1): ein Hold ohne Ende lässt sich nicht aufheben.**
`release_hold`, `admin_release_stuck` und `admin_force_release_lock` haben in 1.53.0 keinen
Aufrufer außerhalb der Tests, und es gibt keine schreibende Route. Ein Hold ohne Ende entsteht
beim Laden trotzdem: für einen kaputten Datensatz, der noch EXECUTING, VERIFYING oder
ROLLING_BACK zeigt (`_restore`, Hold `record_unreadable` ohne Ende), und für einen beendeten
Datensatz, der eine manuelle Wiederherstellung brauchte oder eskaliert ist (`_rebuild_loop`,
`outcome_unknown` bzw. `outcome_escalated`). 1.53.0 selbst führt nie aus, solche Datensätze
entstehen also nur aus einer Datei einer späteren, ausführenden Version – realistisch nach
einem **Downgrade** von einer Version mit geöffnetem Riegel auf 1.53.0. Die Wirkung ist **nur Anzeige**: der
Tab und der Modus-Sensor (Attribut `held`) zeigen den Router als gesperrt (wirksamer Modus Observe, der in 1.53.0
ohnehin gilt); Holds blockieren nie die vorhandenen Knöpfe und Schalter (Abschnitt 10.3).
**Ausweg:** Home Assistant stoppen, `.storage/openwrt_router.self_healing` löschen, Home
Assistant starten. Self-Healing beginnt dann wie beim ersten Start (ohne Pause, ohne Hold).
Verloren gehen alle Datensätze mit ihrem Verlauf (beobachtete Vorfälle, Empfehlungen und ihr
Ausgang), die Modi und Einstellungen je Router (in 1.53.0 ohnehin Observe), Versuchszähler,
Schutzschalter, Doppelt-Kennungen, Wartungsfenster und die Sicherheitsuhr; die 30-Tage-Zähler
der Entitäten beginnen bei null. Die Einträge im Audit-Log des Core und der Modulschalter
`self_healing_enabled` (in den Optionen) bleiben. Mit der ersten Version, die schreibt, kommt
die Freigabe durch einen Administrator über eine Route. Seit Paket I zeigen solche Datensätze
auch einen **offenen Schutzschalter** (aus dem Datensatz abgeleitet, Abschnitt 10.4); auch das
ist nur Anzeige und verschwindet mit demselben Ausweg.

### 5.2 Sicherheitsuhr

Alle Wartezeiten des Schleifenschutzes laufen auf der **Sicherheitsuhr**
(`heal_model.SafetyClock`, in `loop.clock`, abgefragt mit `SelfHealingStore.now()`), nicht auf
der Wanduhr. Sie geht **nie rückwärts** und je Beobachtung **höchstens 900 s**
(`CLOCK_STEP_MAX_S`) vor. Wie weit, hängt davon ab, ob es eine Beobachtung aus demselben Lauf
von HA gibt (Review 2, P2-1):

- **Während HA läuft** zählt die **monotone Uhr** (Standard `time.monotonic`, im Speicher über
  `monotonic=` einstellbar): der Schritt ist die monotone Zeit seit der letzten Beobachtung
  (`observe(wall, elapsed=…)`). Die Wanduhr bewegt die Sicherheitsuhr dann **gar nicht**. Die
  Höchstmarke `high` rückt um denselben Schritt mit (und auf die Wanduhrzeit, wenn die höher
  ist; Review 3) – so zählt die im Lauf gezählte Zeit beim nächsten Start nicht noch einmal,
  auch wenn die Wanduhr im Lauf zurückgestellt war.
- **Bei der ersten Beobachtung nach einem Start** (die monotone Uhr beginnt mit jedem Prozess
  neu) und ohne monotone Quelle zählt die Wanduhr, aber **nur, soweit sie über der Höchstmarke
  liegt** (`high`: die höchste gesehene Wanduhrzeit, im Lauf um die gezählte Zeit vorgerückt;
  steht in der Datei und sinkt nie). Ein Sprung zurück zählt nichts, und die Strecke bis zur
  Höchstmarke zählt auch danach nicht noch einmal.

Sprünge werden gezählt (`jumps_ahead`, `jumps_back`, in `stats()`).

Vorher rückte die Uhr nach einem Sprung zurück von der niedrigeren Wanduhrzeit aus wieder vor:
eine Wanduhr, die um 900 s hin und her sprang, ergab in rund 200 s etwa 22 h Sicherheitszeit,
eine Abklingzeit von 30 min war nach rund 16 s vorbei, und das 24-h-Fenster der Versuche ließ
sich genauso aushebeln (Review 2, P2-1).

**Garantie.**

- **Während HA läuft, verkürzt keine Änderung der Wanduhr eine Wartezeit** – weder vor noch
  zurück noch hin und her. Die Sicherheitsuhr läuft dann nie schneller als die monotone Uhr,
  also nie schneller als die echte Zeit.
- **Verkürzen kann eine Wartezeit nur ein Start von HA**, und zwar um **höchstens 900 s je
  Start**: beim Start zählt nur die Wanduhrzeit über der Höchstmarke, höchstens 900 s. Weil die
  Marke im Lauf mit der gezählten Zeit vorrückt, ist das echte Ausfallzeit oder Zeit, um die
  die Wanduhr der echten Zeit vorausgeht – beides ist von außen nicht zu unterscheiden. Echte
  Zeit zählt nie doppelt (Review 3: vorher zählte die Laufzeit nach einem Zurückstellen beim
  nächsten Start noch einmal, 48 solche Zyklen in 12 h ergaben 24 h). Eine Wanduhr, die einmal
  falsch vorgeht und dabei bleibt, gewinnt die 900 s nur einmal.
- Alles andere **verlängert** Wartezeiten höchstens: Ausfallzeit über 900 s, mehr als 900 s
  zwischen zwei Beobachtungen, eine Wanduhr, die nach einem Start unter ihrer Höchstmarke liegt
  (sie zählt erst wieder, wenn sie die Marke überholt).
- Liegt die Sicherheitszeit weniger als 400 Tage vor `TIME_MAX` (eine absurde Wanduhr beim
  ersten Start), lehnt der dauerhafte Schritt in EXECUTING mit `clock_invalid` ab, und Holds und
  Pausen beim Laden enden bei `TIME_MAX` (Review 3). Die Uhr bleibt dort stehen; nur ein
  Administrator kann das auflösen (Datei neu anlegen).

**DECIDED (P2-9, Review 2 P2-1): im Zweifel länger warten** – monotone Uhr während des Laufs,
Höchstmarke über Starts. Der Preis: ging die Wanduhr einmal weit vor und wurde dann korrigiert,
zählt nach dem nächsten Neustart keine Ausfallzeit, bis die echte Zeit die Höchstmarke erreicht;
während HA läuft, vergeht die Zeit normal. Die Engine (Paket C1) fragt die Uhr mindestens alle
5 Minuten ab, sonst gehen Minuten über 900 s je Abfrage verloren (länger, nie kürzer).

**Aufbewahrung (Review 2, P2-4).** Endzustände werden nicht mehr an ihrem `updated_at`
(Wanduhr) gemessen: startete die Sicherheitsuhr bei einem ersten Start mit einer weit
vorgehenden Wanduhr, hätte jedes `prune()` jeden später beendeten Datensatz sofort gelöscht.
Jetzt stempelt der Speicher die Sicherheitszeit, zu der ein Datensatz endet
(`loop.terminal_at`), und misst die 90 Tage ab dort; ein beendeter Datensatz ohne Stempel (nach
einem kaputten Abschnitt `loop`) bekommt beim Laden die aktuelle Sicherheitszeit. Wartungsfenster
tragen Wanduhr-Zeiten des Administrators; eins fällt erst, wenn Wanduhr **und** Sicherheitsuhr
90 Tage über seinem Ende sind.

| Wartezeit | Uhr | Sprung zurück | Sprung nach vorn |
|---|---|---|---|
| Abklingzeit, Backoff (`cooldown_until`) | Sicherheitsuhr | im Lauf: ohne Wirkung (echte Zeit zählt weiter, die Marke rückt mit), beim nächsten Start zählt sie nicht noch einmal; nach einem Start: nichts unter der Marke – länger | im Lauf: ohne Wirkung; beim Start: höchstens +900 s über der Marke |
| 24-h-Fenster der Versuche | Sicherheitsuhr | im Lauf ohne Wirkung; nach einem Start länger | im Lauf nie kürzer; beim Start höchstens 900 s kürzer |
| Pause der Flotte (`paused_until`) | Sicherheitsuhr | ebenso | ebenso |
| Hold mit Ende (`until`) | Sicherheitsuhr | ebenso | ebenso |
| Idempotenz (24 h) | Sicherheitsuhr | im Lauf ohne Wirkung; nach einem Start länger behalten | ebenso |
| Aufbewahrung Endzustände (90 Tage) | Sicherheitsuhr ab `loop.terminal_at`; nie ein Datensatz, den ein geltender Hold nennt | ebenso | ebenso; nie an Wanduhr-Stempeln gemessen |
| Aufbewahrung Versuche (7 Tage), Schutzschalter (90 Tage) | Sicherheitsuhr | ebenso | ebenso |
| Aufbewahrung Wartungsfenster (90 Tage nach `end`) | Wanduhr **und** Sicherheitsuhr | länger behalten | länger behalten |
| Wartungsfenster aktiv | Wanduhr **oder** Sicherheitsuhr | zählt, solange eine von beiden im Fenster liegt: länger | ebenso: länger |
| Freigabe (`approval.expires_at`) | Guard des Core, nicht dieser Speicher (das Feld ist nur Auskunft) | offen für C2: ein Sprung zurück darf eine Freigabe nicht verlängern | verfällt früher (sicher) |
| Router-Sperre (`since`) | Wanduhr, nur Auskunft | läuft nie ab | läuft nie ab |
| Verlauf, `created_at`, `updated_at` | Wanduhr, wie übergeben | festgehalten, wie er kam | festgehalten, wie er kam |

**Versionen:** Unterversionen nur additiv (eine neuere Unterversion wird gelesen, unbekannte
Schlüssel werden ignoriert); eine unbekannte Hauptversion → `.bak` und leer, wie bei den
Core-Speichern.

**Stand heute:** gebaut und getestet. Seit Paket C1 lädt die Engine den Speicher beim Start; die
Datei entsteht mit dem ersten Datensatz (Abschnitt 1). Paket D hat Minor 2 hinzugefügt
(`recent`, Abschnitt 10.2), C2-B Minor 3 (`extensions`, Release 1.59.0).

## 6. Die eine Sicherheitskette

```
Plan → Risiko → Vorabprüfung → Freigabe → [letzte Vorabprüfung] → Ausführen → Prüfen → Abschluss | Eskalation
```

Geplant: Nur `heal_executor` ruft schreibend einen Router auf, mit einem Ticket, das nur die
Engine bauen kann. Der `binding_hash` ist die Prüfsumme der Guard-Freigabe; ändert sich der
Zustand zwischen Freigabe und Ausführung, passen die Prüfsummen nicht mehr, die Aktion wird
abgebrochen (`binding_changed`) und neu vorgeschlagen. Kurz vor dem Router-Aufruf verbraucht
der Executor eine einmalige Schreiberlaubnis des Guards. `POST …/execute` verlangt einen
`Idempotency-Key`; eine Wiederholung liefert den vorhandenen Datensatz und ruft nie ein
zweites Mal. „Abschluss“ heißt: Die Prüfung sagt `resolved`; auf dem Router wird nichts
„committet“, weil keine Aktion Konfiguration ändert.

Geplante Guard-Aktionen: `self_healing.<aktion>` (CRITICAL, Weg über einen Menschen),
`self_healing.auto.<aktion>` (MUTATING, nur die Engine in Auto-Heal, nach der eigenen
Richtlinie), `self_healing.settings` (MUTATING, nur Administratoren), `self_healing.enable_auto`
(CRITICAL, nur Administratoren), `self_healing.rediagnose` (ACTIVE, begrenzt).

**Stand heute:** nur die Datenteile: `binding_hash()`, `idempotency_id()`, die Felder für
Freigabe und Ausführung und das Schreiben vor dem Handeln. Kein Executor, kein Ticket, keine
Guard-Aktion, kein Router-Aufruf.

## 7. Geschlossener Katalog der Aktionen

Code: `heal_catalog.py` (Paket D), Katalogfassung `CATALOG_VERSION = 1`. Der Katalog ist
**Daten**: je Aktion ein unveränderlicher `CatalogEntry` in einer schreibgeschützten Abbildung
(`CATALOG`), beim Import einmal gebaut. Es gibt keine Funktion, die eine Aktion hinzufügt,
ersetzt oder entfernt; eine Kennung aus dem Frontend, einem Dienst oder einem Vorfall wird
nachgeschlagen, nie gedeutet. Das Risiko wird berechnet (Grundklasse + Kontext, Abschnitt 9),
nie nur aus dem Namen gelesen.

| Kennung | Parameter (geschlossen) | Router-Aufruf (nur Name) | ACL | Status | Grundrisiko | Rollback-Aussage |
|---|---|---|---|---|---|---|
| `observe.evaluate` | – | keiner | – | bereit | 0 | `read_only_nothing_changes`: nichts ändert sich |
| `diag.refresh` | – | `coordinator.refresh` (ein normaler Poll) | vorhandene Lese-Rechte | bereit; höchstens einmal je 5 min je Router (`min_interval_s = 300`, `heal_policy.interval_verdict`) | 1 | `read_only_nothing_changes` |
| `diag.ha_probes` | – | `diag.manual_run` (HA-Seite) | – | bereit, nur mit eingeschalteter Diagnose | 1 | `read_only_nothing_changes` |
| `service.restart` | `service` ∈ {`dnsmasq`, `odhcpd`} | `rc.init.restart` | `rc/init` (nicht in ACL v8; heute nur über die Root-Anmeldung) | **bereit** für das erste Schreib-Release (`first_write_release_approval_only`), nur mit Freigabe | 2 | `applies_saved_config_no_undo_manual_if_not_back`: der Neustart lädt die **gespeicherte** Konfiguration – weicht sie von der laufenden ab, setzt er diese Änderung in Kraft; es gibt kein Zurücknehmen; kommt der Dienst nicht wieder, **manuelle Wiederherstellung** |
| `wifi.radio_restart` | `radio` ∈ {`radio0` … `radio3`} | `network.wireless.down_up` | `network.wireless/down`, `/up` (in ACL v8) | **gesperrt** (`call_unverified_on_fleet`) | 2 | `up_undoes_down_only_while_path_holds`: ein zweiter Aufruf (`up`) nimmt es zurück, **nur solange der Management-Weg hält**, sonst manuell |
| `router.reboot` | – | `system.reboot` | `system/reboot` (nicht in ACL v8) | **gesperrt** (`modelled_blocked_no_out_of_band`); der vorhandene Knopf bleibt | 3 | `no_rollback_no_out_of_band_path`: kein Rollback, manuelle Wiederherstellung |
| `config.restore` | `version_id` = `bkp_` + 32 hex | keiner (kein Ausführer) | – | **gesperrt** (`restore_dry_run_only`); Playbook F liefert nur einen Probelauf | 3 | `no_rollback_restore_is_manual`: kein Rollback, manuell |
| `interface.cycle` | `interface` ∈ {`lan`, `wan`, `wan6`} | `network.interface.down_up` | `network.interface/down`, `/up` (nicht in ACL v8) | **gesperrt** (`recommendation_only_no_acl`), nur Empfehlung | 3 | `up_undoes_down_only_while_path_holds` |

**Nie im Katalog** (eine solche Kennung wird abgelehnt wie jede unbekannte, die Erklärung
nennt die Familie): Aktionen an Clients (`client.*`: trennen, sperren, umlenken;
`never_client_action`), Firewall (`never_firewall`), VLAN (`never_vlan`), Management-Adresse
(`never_management_ip`), Routing (`never_routing`), Firmware (`never_firmware`),
`network reload` (`never_network_reload`), ein Neustart von `wpad` (`never_wpad_restart`; als
Dienstname von `service.restart` ist `wpad` ebenfalls kein erlaubter Wert), das Löschen von
DHCP-Leases (`dhcp.*`, `never_dhcp_lease_delete`), UCI-Schreiben und Befehle
(`never_config_write`, `never_shell`).

**Vorläufig, nicht entschieden:** Die Auswahl oben (nur `service.restart` für das erste
Schreib-Release; Funk-Neustart, Router-Neustart, Wiederherstellen und Schnittstelle ab/an
modelliert und gesperrt; Auto-Heal nur bis Risiko 1) ist die **strenge Voreinstellung aus dem
Auftrag zu Paket D**. Der Eigentümer hat die offenen Fragen Q5–Q7 (Abschnitt 16) noch nicht
beantwortet; entschieden ist nur, dass 1.53.0 nur beobachtet.

Jeder Eintrag trägt außerdem: Fassung, ob er schreibt, was er unterbricht (`disruption`:
keiner, Dienst, Funk, Schnittstelle, Router), das Zielbauteil, die **Fakten, die die Richtlinie
braucht** (`needs_facts`, Felder von `heal_policy.RiskContext`), die **Prüfungen danach**
(`verification_probes`, z. B. `service_running_new_pid`, `service_stable_two_polls`,
`root_incident_not_reopened`) und die geschätzte Unterbrechung.

**Prüfung** (`validate(action_type, params)` → `ValidatedAction` mit Parametern und Bauteil,
sonst `CatalogError` mit einem Code, der den Wert nie wiederholt): die Kennung muss ein
genaues `str` sein und im Katalog stehen (keine Groß-/Kleinschreibung, keine Leerzeichen, keine
Unterklasse von `str`); Parameter müssen eine Abbildung mit genau den bekannten Namen sein; jeder
Wert muss ein genaues `str` aus der geschlossenen Menge sein bzw. die feste Form `bkp_` + 32 hex
(ganz, `fullmatch`) haben. Jeder Wert wird **genau einmal** gelesen; geprüft und behalten wird
derselbe Wert, als schreibgeschützte Abbildung. Codes: `action_type_invalid`,
`unknown_action`, `never_*`, `params_invalid`, `param_unknown`, `param_missing`,
`param_value_invalid`, `entry_not_in_catalog`, `components_invalid`. Eine gesperrte Aktion
besteht die Prüfung der Form; die Richtlinie lehnt sie als „Nicht unterstützt“ mit ihrem Grund
ab.

**Eine `ValidatedAction` gibt es nur um den Katalogeintrag selbst** (Review PR #77):
`__post_init__` verlangt, dass `entry` **dasselbe Objekt** wie `CATALOG[entry.action_type]` ist
(eine gleiche oder veränderte Kopie wird mit `entry_not_in_catalog` abgelehnt), prüft die
Parameter noch einmal und leitet die Bauteile aus ihnen ab (andere Bauteile:
`components_invalid`). `dataclasses.replace` läuft durch dieselbe Prüfung.

**DECIDED (Paket D):** keine Rollback-Art „heilt sich über den Dienst-Supervisor“. procd startet
einen abgestürzten Dienst zwar neu, aber das ist kein Rollback: kommt `dnsmasq` nach einem
Neustart wegen eines Konfigurationsfehlers nicht hoch, scheitert auch procd. Die Aussage für
`service.restart` ist deshalb die strengere „keine Konfigurationsänderung, sonst manuell“.
**DECIDED:** Funk und Schnittstelle nehmen nur Namen aus einer festen Liste
(`radio0`–`radio3`, `lan`/`wan`/`wan6`), keine vom Router gelieferten Namen – beide Aktionen
sind gesperrt, und eine feste Liste lässt sich nicht einschleusen.

**1.53.0 führt nichts aus, was einen Router aufruft:** `EXECUTABLE_IN_RELEASE` enthält nur
`observe.evaluate` (kein Router-Aufruf). Paket C2 nimmt `service.restart` (nur dnsmasq) auf (Abschnitt 18).

Gemeinsame Vorabprüfungen (jede `pass`, `fail` oder `unknown`; `fail` oder `unknown` einer
kritischen sperrt): Router erreichbar, Identität eindeutig, Aktion unterstützt, Rechte
vorhanden, keine gleichzeitige Reparatur, Wartung beachtet, kein gefährlicher Zustand,
Management-Weg in Ordnung, Bauteile bekannt, Wiederherstellung geklärt (Risiko 3 ohne
Mechanismus → sperren), Freigabe gültig, Schutzschalter geschlossen.

Bestätigtes Commit (`uci apply` mit Rollback) gibt es in rpcd, es ist aber ungenutzt, nicht in
der ACL, deckt nur UCI ab und geht bei einem Neustart von rpcd oder des Routers verloren. Kein
Watchdog, kein zweiter Zugangsweg.

**Stand heute (Paket D):** Katalog, Parameterprüfung, Rollback-Aussagen und die Liste der
nie erlaubten Familien sind gebaut und getestet (`tests/test_heal_catalog_v1530.py`). Kein
Eintrag hat einen Ausführer; `router_call` und `required_acl` sind nur Namen für Erklärung und
Prüfung.

**Stand heute (Paket E):** Die gemeinsamen Vorabprüfungen oben sind gebaut
(`heal_preflight.py`, Abschnitt 7.1). Engine und Routen rufen sie noch nicht auf (Anbindung
im Adapter-Paket bzw. C2); 1.53.0 nutzt sie nur lesend für „was würde sperren“.

### 7.1 Vorabprüfungen (`heal_preflight.py`, Paket E)

Zwei Teile in einer Datei:

- **Der reine Kern** (kein HA-Import auf Modulebene, keine Uhr, kein Router-Aufruf):
  `run_preflight(facts, action_type, params, approval=…, limits=…)` führt die dreizehn
  Prüfungen aus `PREFLIGHT_CHECK_IDS` in dieser Reihenfolge über eine Momentaufnahme
  `PreflightFacts` aus und gibt ein `PreflightResult`. Jede Prüfung meldet `pass`, `fail`,
  `unknown` oder `not_applicable`, ob sie für **diese** Aktion kritisch ist, einen Grundcode,
  weitere Codes (`detail`) und die Fakten, die sie gelesen hat (`facts_used`). Gesamturteil:
  `blocked`, sobald eine kritische Prüfung `fail` **oder `unknown`** ist, sonst `clear`.
  Unbekannt besteht nie eine kritische Prüfung.
- **Der Sammler** (`collect_preflight_facts(hass, router_id)`, darunter
  `facts_from_sources(FactSources(…), router_id, wall_now=…)`): baut die Momentaufnahme **nur
  aus dem, was schon im Speicher liegt** – Coordinator-Daten des letzten Polls, Router Registry,
  Versionsindex und Sperre des Core, Network Intelligence, Security Center, Netzwerkdiagnose,
  Speicher von Self-Healing. Kein Poll, kein Refresh, kein Router-Aufruf, kein Executor-Job,
  kein Abruf des Configuration Managers. Die Module mit HA-Bezug werden erst im Sammler
  importiert. Ohne laufende Engine (ihr Speicher hat die Sicherheitsuhr, Holds, Sperren,
  Wartungsfenster) gibt es `PreflightError`. `preflight_for(hass, router_id, aktion, params,
  record=…)` sammelt und prüft in einem Schritt, speichert nichts, führt nichts aus.

Jeder Fakt (`Fact`) trägt Wert, Quelle (`source`, z. B. `coordinator.data.services`), Alter
(`age_s`; Poll-Fakten mit dem Alter des Polls, Speicher-Fakten 0, Registry-Fakten ohne
Stempel `None`) und bei unbekanntem Wert einen Grund (`reason`, Pflicht). Werte sind nur
Wahrheitswerte, Zahlen, kurze Codes oder Tupel davon; ein Wert, der wie eine IPv4-, IPv6- oder
MAC-Adresse aussieht, wird abgelehnt. Daten eines Polls, der fehlschlug oder älter als zwei
Poll-Intervalle ist, werden nicht benutzt (`poll_failed`, `poll_stale`); dann sind alle
Router-Zustandsfakten unbekannt, nie aus dem alten Poll geraten. Das Alter des Polls ist
Wanduhr minus Wandstempel. Damit ein Zurückstellen der Wanduhr nach dem Poll alte Daten nicht
frisch aussehen lässt, liefert der Sammler den **Rückstand** der Wanduhr hinter der höchsten
Wanduhrzeit, die der Speicher je gesehen hat (`wall_clock_lag_s` = `SafetyClock.high` minus
Wanduhr; bis 1 s Toleranz 0; nie negativ, ein negativer Wert wird abgelehnt). Der Poll ist nur
frisch, wenn **Alter plus Rückstand** höchstens zwei Intervalle ist – das ist das Alter gegen
die Marke des Speichers gemessen –, sonst `wall_clock_set_back`; ist der Rückstand unbekannt,
ist der Poll nicht frisch. Die Frist einer Freigabe wird genauso gemessen (Tabelle,
`approval_valid`). Den Poll auf der Sicherheitsuhr zu altern geht nicht: die Coordinator-Daten
tragen nur den Wandstempel `last_seen`, der Speicher sieht keinen Poll.

**Strenge, die bleibt (zweites Review von PR #80):** Gewünscht war, dass ein Zurückstellen nur
zählt, wenn es **nach** dem Gealterten geschah (nach dem Poll, nach der Entscheidung). Wann es
geschah, weiß der Speicher nicht: er hält nur die Marke `high`, keine Zeit eines Sprungs, und
Paket E ändert `heal_model`/`heal_store` nicht. Deshalb zählt der Rückstand immer, auch wenn
der Sprung vor dem Poll oder vor der Entscheidung lag. Was das heißt:

- Ein kleiner NTP-Schritt kostet nur seine Größe (5 s zurück: ein 10 s alter Poll zählt als
  15 s alt). Vorher sperrte jeder Schritt über 1 s jeden Poll für den ganzen Lauf.
- Ein **großer Abstand sperrt weiter.** Stand die Wanduhr einmal einen Tag vor (die Marke wird
  gespeichert) und wurde dann korrigiert, ist jeder Poll und jede Freigabe einen Tag zu alt:
  `router_reachable` bleibt `unknown wall_clock_set_back` für jede Aktion mit Router-Aufruf,
  jede Freigabe `fail`. In einer laufenden Instanz endet das **nie** – die Marke läuft mit der
  monotonen Uhr weiter, der Abstand bleibt gleich. **Auch ein Neustart beendet es nicht
  sofort:** beim ersten Beobachten nach dem Laden rückt die Marke nicht um die Ausfallzeit vor,
  der Abstand schrumpft also nur um die Zeit, die Home Assistant aus war. Es endet, wenn die
  Ausfallzeiten den Abstand aufgebraucht haben. Abhilfe braucht eine Änderung am Speicher (etwa
  den Abstand beim Start festhalten oder die Sicherheitszeit jedes Sprungs speichern); das ist
  einzuplanen. Bis dahin gilt: lieber sperren als auf Verdacht frisch.
- Reste, die der Rückstand nicht abdeckt: (1) ein Sprung **vor** dem Poll nach vorn, den keine
  Beobachtung des Speichers sah, und danach ein Sprung zurück – der Poll wirkt um den
  Vorwärtssprung jünger (die Marke kannte die vorgestellte Zeit nie; so auch vorher). (2) Stand
  die Engine länger als 900 s (`CLOCK_STEP_MAX_S`, die Marke rückt je Beobachtung höchstens so
  weit vor), geht der Teil des Rückstands verloren, der darüber liegt. (3) Ein Speicher ohne
  monotone Uhr (nur in Tests; im Betrieb hat er immer eine) lässt den Rückstand mit der echten
  Zeit abklingen.

Der Sammler wirft nie wegen dessen, was er liest (Review PR #80): jeder Teil läuft geschützt,
eine Ausnahme macht seine Fakten `unknown collector_error`, ein Wert in falscher Form
`unknown value_unreadable`. Ein Wartungsfenster, dessen Ziel das Modell annimmt, ein Code aber
nicht tragen kann (Großbuchstaben, `@`, Adressform), macht `component_windows` unbekannt
(`window_target_unreadable`); ein Prüfstatus wie „not checked“ wird `unknown`. Er wirft nur für
seine eigenen Eingaben: kein Speicher, falsche Router-Kennung, Wanduhr außerhalb, Sicherheitsuhr
nicht lesbar.

| Prüfung | kritisch für | liest (Quelle) | heute unbekannt / Grenze |
|---|---|---|---|
| `router_reachable` | jede Aktion mit Router-Aufruf oder Schreiben (auch `diag.refresh`); `n/a` für `observe.evaluate`, `diag.ha_probes` | `coordinator.last_update_success`, `data.last_seen`, `update_interval`, `wall_clock_lag_s` (Speicher) | älter als 2 Intervalle (`poll_stale`) oder Alter plus Rückstand der Wanduhr darüber (`wall_clock_set_back`): `unknown` |
| `identity_unique` | schreibende | Registry: Zustand des Datensatzes, Identitätsflags (`primary_identity_status`), Zahl der Datensätze mit dieser Kennung oder diesem Eintrag | – |
| `action_supported` | immer | Katalog (Status, Ablehnung), Fähigkeiten der Registry (`transport.ubus`, `data.services`, `data.wireless`, `config.restore`), `diag_enabled` | gesperrte Katalogeinträge immer `fail` |
| `permissions_present` | schreibende; `n/a` ohne Router-Aufruf bzw. bei HA-seitigen Proben | Cache der von rpcd abgelehnten Methoden der api (`_acl_blocked`, Speicher; api.py hat keinen öffentlichen Zugriff, gelesen hinter `_safe_call`, andere Form → `unknown acl_cache_shape_changed`), Anmeldung als root (`config_ssh_user_is_root`, kein Netz), für `diag.refresh` der frische Poll | **heute nie `pass` für eine schreibende Aktion:** `rc/init` steht nicht in ACL v8 → ohne root `fail acl_does_not_grant`, mit root `unknown root_rights_not_verified`; Rechte aus ACL v8 → `unknown deployed_acl_not_verified` (ob die Datei auf dem Router liegt, ist nicht im Speicher). Füllt: C2 (eine geprüfte Rechteprobe) |
| `no_concurrent_repair` | ab Risiko 1 (`n/a` für `observe.evaluate`) | Speicher: Hold, Flotten-Pause; bei schreibenden zusätzlich Router-Sperre (Engine/extern), offene Reparaturen auf dem Router, auf Routern davor oder dahinter (Topologie von Network Intelligence), in der Flotte (Grenze 1), Schutzschalter/Abklingzeit/Versuche der Schleifenschlüssel der Aktion | Router davor/dahinter ohne Topologie: `unknown topology_unknown`, nie 0 |
| `maintenance_window_ok` | ab Risiko 1, seit C2-D2 **kritisch für Auto-Heal und mit Freigabe** (und bei unbekanntem Weg); in Observe nur angezeigt | `ni.in_maintenance(entry)` (Router oder Flotte), Wartungsfenster des Speichers für das Bauteil (Router-Neustart: jedes), wirksamer Modus | – |
| `no_critical_state` | schreibende | frischer Poll: Speicherdruck (> 85 % oder < 16 MiB frei), CPU-Last (> 100 % der Kerne, nur mit gemessenem Load-Average), Laufzeit (< 600 s, einstellbar 300–3600 s; 0 ist der Vorgabewert vor dem ersten Lesen → `unknown`); Sperre des Configuration Managers; offene Security-Funde (auch flottenweite ohne Router-Kennung); Vorfälle auf dem Uplink und hinter dem Router (Network Intelligence) | Security Center aus → `unknown security_center_off` (ein ausgeschaltetes Modul sagt nicht „nichts gefunden“) |
| `management_path_available` | schreibende mit Unterbrechung | Katalog (`disruption`), frischer Poll, abhängige Router (Topologie), Funk-Uplink (`sta_interfaces`) | Dienst-Neustart `pass` (kein Link, keine Route, keine Adresse fällt weg) nur mit frischem Poll und bekannter Topologie, sonst `unknown`, Router nicht erreichbar `fail router_unreachable`; Router-Neustart `fail cuts_own_management_path`; Funk mit Routern dahinter `unknown` (deren Uplink-Medium ist nicht bekannt); `lan` `fail`, `wan`/`wan6` `unknown`; leere STA-Liste heißt „keine“ **oder** „Erkennung gescheitert“ → `unknown` |
| `components_known` | schreibende | frischer Poll: `services` (`enabled`), Funk (`wifi_radios.phy`), Schnittstellen (`logical_name`); Versionsindex; Registry | **`odhcpd` wird nicht gepollt** (`DEFAULT_SERVICES`) → `unknown service_not_in_poll`; Funk über den iwinfo-Weg trägt andere Namen → `unknown radio_not_identified`; ein absichtlich abgeschalteter Dienst `fail service_disabled_on_purpose` |
| `config_captured` | Konfiguration ändernde Aktionen (Katalog v1: `config.restore`) und gespeicherte Konfiguration anwendende (`CONFIG_APPLYING`: `service.restart`, `router.reboot`), sonst `n/a` | Restore: Versionsindex des Core (Speicher), neueste `ok`/`partial`-Sicherung jünger als 24 h; Dienst- und Router-Neustart: `service_config_unapplied` | **Dienst- und Router-Neustart heute immer `unknown config_drift_not_tracked`**; auch mit der Anbindung aus Paket G bleibt es unbekannt (`running_config_not_tracked`, Abschnitt 7.2: der Configuration Manager kennt die laufende Konfiguration nicht); unbekannt sperrt |
| `backup_present` | wie oben | Versionsindex: `ok`, Prüfstatus `valid`, Prüfsumme vorhanden, jünger als 24 h | `unverified` → `fail backup_not_validated` |
| `recovery_path_checked` | schreibende | Katalog (Rollback-Art, Grundrisiko), Fähigkeit `config.restore`, Sicherungen, Ergebnis von `management_path_available` | Wiederherstellen ist ein Probelauf: **Sicherung vorhanden, aber nicht wiederherstellbar → `fail restore_unavailable_dry_run_only`** (Detail `backup_present_not_restorable`); Risiko 3 → `fail no_recovery_mechanism`; Funk: zweiter Aufruf nur, solange der Weg hält; Dienst-Neustart `pass manual_recovery_statement` (die ehrliche Aussage des Katalogs) **nur, wenn `management_path_available` bestand und eine Freigabe nötig ist**; Router nicht erreichbar (Weg-Prüfung `fail`) → `fail router_unreachable` wie dort; sonst `unknown`; liest dann die Fakten der Weg-Prüfung |
| `approval_valid` | schreibende ab Risiko 2; Risiko 1 außerhalb von Auto-Heal; sonst `n/a` | der übergebene `RemediationAction`-Datensatz: gleicher Router, Aktion, Parameter; **Datensatz im Zustand `approved`** (`EXECUTION_START_STATE`, von dort beginnt die Ausführung; sonst `fail approval_record_state`); Freigabe `approved`; Guard-Kennung; `binding_hash` = `binding_hash(Datensatz mit diesem Fingerabdruck)`; Rückstand der Wanduhr bekannt (`wall_clock_lag_s`, unbekannt → `unknown`), Wanduhr nicht vor der Entscheidung (Zeit des Schritts nach `approved` in der Historie); Frist gegen die Wanduhr der Momentaufnahme (`approval_expired`) **und** gegen Wanduhr plus Rückstand (`wall_clock_set_back`), höchstens 15 min voraus und höchstens 15 min nach der Entscheidung | die Freigabe des Guard selbst prüft C2; über einen Neustart sieht E ein Zurückstellen nicht (Pflichten 4 und 7 unten) |

**Fingerabdruck** (`state_fingerprint`, `PreflightResult.fingerprint`): sha256
(`canonical_sha256`) über die Router-Kennung und die Werte der Fakten in `FINGERPRINT_FACTS`;
statt Alter, Prozentwerten und Client-Zahlen gehen nur ihre Schwellen ein (`poll_fresh`,
`memory_high`, `cpu_overloaded`, `recent_reboot`). Seit dem Review von PR #80 gehen auch
`lease_routers` (ein neuer Router mit Lease hängt nun am Dienst), `service_config_unapplied` und
der Vorfall ein (Typ, Status, Schwere, Wurzel, Ursachenstatus und -stufe; nicht Konfidenz,
Familienzahl, Frische). Der Test pinnt die Liste wörtlich. Gleiche Fakten ergeben denselben Wert, jede
Änderung eines relevanten Fakts (auch bekannt → unbekannt) einen anderen. Keine Adresse,
kein Geheimnis, keine Freigabe (sonst wäre die Bindung zirkulär). Eine Freigabe bindet über
`expected_binding(record, fingerprint)`; ändert sich der Zustand, passt sie nicht mehr.

**Bindung und Frist:** Ein Ergebnis gilt nur für (Router, Aktion, Parameter) und für
`valid_for_s` Sekunden **Sicherheitszeit** ab `facts.safe_at` (Standard 120 s, einstellbar
10–300 s). `result.validity(router_id=…, action_type=…, params=…, safe_now=store.now())`
antwortet `valid`, `blocked`, `expired`, `not_yet`, `other_router`, `other_action` oder
`tampered`. Ein Sprung der Wanduhr bewegt die Sicherheitsuhr nicht (Abschnitt 5.2) und
verlängert oder beendet ein Ergebnis nicht.

**Kein grünes Ergebnis von außen** (wie `gate`): `PreflightResult` nimmt nur Fakten (genau
`PreflightFacts`, jedes Feld genau `Fact`), Aktion, Parameter (einmal gelesen, eingefroren),
den Datensatz mit der Freigabe (genau `RemediationAction`) und Grenzen (genau
`PreflightLimits`). Urteil, Prüfungen, Fingerabdruck und Frist sind `init=False` und werden in
`__post_init__` berechnet; `dataclasses.replace` kann nur Eingaben tauschen und prüft dann neu.
Die Aktion wird erneut gegen den Katalog geprüft (`try_validate`). Das Ergebnis hält eine neu
geprüfte **flache** Kopie der Fakten: das `PreflightFacts`-Objekt ist neu, die einzelnen
`Fact`-Objekte teilt es mit dem Aufrufer (sie sind eingefroren). Ändert jemand ein geteiltes
`Fact` mit Gewalt, hält die Kopie das nicht fern – `validity()` meldet es als `tampered`, weil
die Prüfungen nicht mehr aus den gespeicherten Fakten folgen (Test). Die Grenzen werden bei jedem Ergebnis und bei jeder
Nachprüfung erneut gegen ihre Schranken geprüft, die geteilte Standard-Instanz zusätzlich gegen
die Standardwerte, und die Gültigkeitsdauer wird in ein privates Feld kopiert. `validity()`
rechnet vor `valid` alles aus den gespeicherten Fakten nach (auch `in_release` und
`executable_now`); ein hinter dem Rücken der eingefrorenen Klasse geändertes Feld ergibt
`tampered`.

**Was die Fälschungserkennung kann und was nicht (ehrlich):** Sie hat **kein Geheimnis**. Sie
erkennt nur **widersprüchliche** Änderungen: ein abgeleitetes Feld, das nicht mehr aus den
gespeicherten Eingaben folgt; Grenzen außerhalb ihrer Schranken; die geänderte Standard-Instanz;
eine Dauer, die nicht zur bei der Erzeugung geprüften passt. Wer Eingaben **und** alle
abgeleiteten Felder stimmig ändert (etwa `facts.safe_at`, `safe_at` und `valid_until` gleich
weit nach vorn, oder Grenzen innerhalb der Schranken samt privatem Feld), wird nicht erkannt;
ein Test hält genau diese Grenze fest. Auch geschmiedete Fakten (etwa `wall_clock_lag_s=0`
nach einem Zurückstellen) sieht der Kern nicht. **Und nicht nur geschmiedete:** über einen
Neustart von Home Assistant liefert auch der Sammler selbst ehrliche Fakten, mit denen eine
längst abgelaufene Freigabe besteht (Pflicht 7, mit Beispiel). Deshalb gelten die Pflichten für
C2 unten.

**Verbindliche Pflichten für das Paket, das die Vorabprüfung anbindet (C2):**

1. Die Fakten **selbst mit dem Sammler bauen** (`collect_preflight_facts`), nie von außen
   annehmen (der Kern prüft Form, nicht Herkunft).
2. **Unmittelbar vor dem Router-Aufruf neu sammeln und neu prüfen**; `validity()` vergleicht
   nur mit den eigenen gespeicherten Fakten, nicht mit dem Zustand von jetzt.
3. Die Vorabprüfung **vor dem Nehmen der Reparatur-Sperre** laufen lassen oder die eigene Sperre
   ausnehmen (sonst sperrt sie sich mit `repair_running` selbst).
4. Die **Freigabe des Guard selbst prüfen**: vorhanden, nicht verbraucht, Prüfsumme gleich
   `binding_hash`, nicht abgelaufen – beim Guard, nicht nur im Datensatz.
5. Den **Zustand des Datensatzes prüfen** (die Vorabprüfung verlangt `approved`; C2 hält den
   Übergang `approved → executing` atomar mit der Prüfung).
6. Den **echten Ausführungsweg** übergeben, nicht den eingestellten Modus (davon hängt ab, ob
   `maintenance_window_ok` kritisch ist).
7. **Freigaben überleben keinen Neustart von Home Assistant:** C2 behandelt jede Freigabe,
   die vor dem aktuellen Start entschieden wurde, als abgelaufen, und zählt die vergangene Zeit
   zusätzlich als das Größere aus Wanduhr- und Sicherheitszeit seit der Entscheidung. Grund:
   `Approval` trägt nur die Wanduhrzeit `expires_at`, der Datensatz keine Sicherheitszeit der
   Entscheidung (Paket E ändert `heal_model` nicht), und über einen Neustart sieht der Speicher
   ein Zurückstellen nicht. Beispiel: entschieden um T0 für 600 s, gleich danach die Wanduhr
   eine Stunde zurück, Home Assistant nach 1 h 30 s Ausfall neu gestartet. Die Fakten des
   Sammlers zeigen keinen Rückstand, Wanduhr und Sicherheitsuhr je 50 s seit der Entscheidung –
   die längst abgelaufene Freigabe **besteht** `approval_valid`.
   `test_known_gap_c2_duty_7_approval_survives_restart_clock_set_back` hält dieses heutige
   Verhalten fest; es ist keine Zusage. In einer laufenden Instanz misst E die Frist gegen
   Wanduhr plus Rückstand und sperrt vor der Entscheidung. Das Laden des Speichers bricht
   einen APPROVED-Datensatz bei einem Neustart schon ab (`approval_lost_on_restart`, Tabelle
   in Abschnitt 5); C2 nimmt den Datensatz deshalb nur aus dem Speicher, nie aus einer Kopie,
   die über einen Start gehalten wurde.
8. **Den Fingerabdruck beim Freigeben mit denselben Sammler-Eingaben bilden** wie die letzte
   Vorabprüfung vor dem Router-Aufruf (`incident_id`, `exclude_action_id` an
   `facts_from_sources`/`collect_preflight_facts`). Sonst passt die Bindung nie
   (`approval_bound_to_other_state`: sicher gesperrt, aber nie ausführbar).
9. **Die nicht zutreffenden Prüfungen mit dem Datensatz speichern:** `to_model_checks()` lässt
   sie weg (das Modell kennt kein `not_applicable`), deshalb lässt sich die gespeicherte Liste
   allein nicht nachprüfen – fehlt eine Prüfung, weil sie nicht zutraf oder weil sie verloren
   ging? C2 bzw. das Adapter-Paket speichert die Kennungen (`to_dict()["not_applicable"]`) oder
   den Ausführungsweg, aus dem sie folgen, mit dem Datensatz.

**Fakten für die Richtlinie** (für das Adapter-Paket): `risk_context_for(facts, aktion,
params)` → `heal_policy.RiskContext`, `incident_facts_for(facts, aktion, params)` →
`IncidentFacts` (oder `None` ohne Vorfall). Was die Momentaufnahme nicht weiß, bleibt `None`.
`service_dependant_routers`/`_clients` sind Untergrenzen aus den DHCP-Leases dieses Routers
(Router über die MACs der Registry); 0 gesehene Leases heißt `None`, nicht 0 (statische
Adressen sieht man nicht). `service_config_unapplied` kommt aus der Momentaufnahme (heute
unbekannt, auch mit Paket G, Abschnitt 7.2), `source_families` wird auf 64 begrenzt statt zu werfen,
`clients_on_target` `None` (Clients je Funk sind nicht zugeordnet), `temporal_only` und
`cause_outside_router` bleiben `None` (Paket F); `target_fact` ist `direct` nur, wenn der
Dienst der Aktion im frischen Poll eingeschaltet ist und nicht läuft.

**Heute unbekannt und wer es füllt:** Rechte der Root-Anmeldung und Stand der ACL auf dem
Router (C2); ob die gespeicherte Dienst-Konfiguration geladen ist (auch Paket G weiß es
nicht: es bräuchte einen Blick auf die laufende Konfiguration, Abschnitt 7.2); `odhcpd` im Poll
(eigenes kleines Paket oder C2: `DEFAULT_SERVICES`); Uplink-Medium der abhängigen Router und
Funkname des iwinfo-Wegs (F/C-Funk, gesperrt); ob eine Wiederherstellung ausführbar ist (kein
Ausführer); Ursache außerhalb des Routers, nur zeitliche Nähe (F); Alter der Registry-Fakten
(die Registry stempelt sie nicht); ein öffentlicher Zugriff der api auf den ACL-Cache (späteres
Paket; heute das private `_acl_blocked` hinter `_safe_call`).

**DECIDED (Paket E):**

- `router_reachable` ist für **jede** Aktion mit Router-Aufruf kritisch, auch für den lesenden
  `diag.refresh` (ein Refresh eines ausgefallenen oder veralteten Routers beweist nichts).
- Eine Wartung sperrt Auto-Heal und seit C2-D2 auch den Weg mit Freigabe, ebenso bei
  unbekanntem Weg. In Observe wird sie nur angezeigt.
- `heal_model.CheckOutcome` kennt kein `not_applicable`, und Paket E ändert das Modell nicht
  (Review PR #80): eine nicht zutreffende Prüfung hat **keine** Modellform und wird **nie** als
  `pass` gespeichert. `to_model_checks()` lässt sie weg, `PreflightResult.not_applicable` und
  `to_dict()["not_applicable"]` nennen sie, `CheckResult.to_model()` wirft für sie. Das
  Speicherformat bleibt unverändert (kein neuer Wert). Das Adapter-Paket kann den Wert ergänzen.
- Eine Freigabe zählt nur auf einem Datensatz im Zustand `approved` (`EXECUTION_START_STATE`).
- Ein Dienst-Neustart wendet die gespeicherte Konfiguration an: `config_captured` verlangt
  `service_config_unapplied = false` (heute unbekannt, sperrt; Paket G ändert das nicht). Seit dem zweiten Review von
  PR #80 auch für `router.reboot` (er wendet alle gespeicherte Konfiguration an; zusätzlich
  bleibt er über `no_recovery_mechanism` gesperrt).
- `management_path_available` für den Dienst-Neustart besteht nur mit frischem Poll und
  bekannter Topologie; `recovery_path_checked` dort nur, wenn der Weg bestand und eine Freigabe
  nötig ist; ist der Router nicht erreichbar, scheitern beide (`router_unreachable`).
- Die Wanduhr-Prüfung rechnet mit dem Rückstand hinter der Marke des Speichers statt mit
  „zurückgestellt ja/nein“ (zweites Review von PR #80). Die Zeit eines Sprungs ist im Speicher
  nicht bekannt, also zählt der Rückstand auch für Sprünge vor dem Poll oder der Entscheidung;
  die Strenge bei großem Abstand steht oben („Strenge, die bleibt“).
- Flottenweite Security-Vorfälle (ohne Router-Kennung) zählen für jeden Router.
- Speicherdruck: über der Schwelle ist hoch, auf ihr nicht (`>`, die Regel des Coordinators);
  eine Freigabe mit `expires_at` gleich jetzt ist abgelaufen (die Frist ist exklusiv).
- Als laufende Reparatur zählen offene Datensätze nach der Planung (ab `preflight`, ohne
  Endzustände); für die Flotten-Grenze die, die eine Sperre halten oder freigegeben sind.
- Konfiguration ändernd ist im Katalog v1 nur `config.restore`.

### 7.2 Anbindung an den Configuration Manager (`heal_config_link.py`, Paket G)

**Stand heute:** gebaut und getestet (`tests/test_heal_config_link_v1530.py`), **nicht an die
Engine angebunden** (die Naht `HealFactsProvider` aus Paket X steht in Abschnitt 2.1; wie man
sie füllt, steht unten). Nur lesen: kein Router-Aufruf, kein Wiederherstellen, kein Probelauf,
kein Audit-Eintrag, kein Laden eines Speichers. Ein Test mit dem echten Core und dem
aufzeichnenden api-Objekt des Coordinators weist null Router-Aufrufe nach
(`test_recorded_calls_zero_router_calls`): der einzige Aufruf beim Anbieter ist der Vergleich
zweier gespeicherter Versionen.

**Was der Vergleich doch schreibt (Korrektur, Review PR #82):** die frühere Aussage „nichts wird
geschrieben, kein Bus-Ereignis“ stimmte nur bei unversehrten Artefakten. Ist ein gespeichertes
Artefakt beschädigt (Prüfsumme oder Größe falsch), markiert der Versionsspeicher des Core die
Version beim Vergleich als `corrupt`, ist die Datei gelöscht, als `missing`; er speichert seinen
Index **einmal** (`openwrt_router.config_catalog`) und feuert **ein** Bus-Ereignis
`configuration.integrity_failed` mit `{version_id, status: corrupt|missing}`. Das
geschieht einmal je beschädigter Version, ohne Router-Aufruf; der Fakt ist dann `diff_failed`.
Beim nächsten Lesen ist die Version nicht mehr vergleichbar, es wird nichts mehr geschrieben.
Sonst schreibt die Anbindung nichts. Das ist Verhalten des Core, nicht dieses Moduls; Paket G
ändert es nicht (Test `test_review_compare_over_a_damaged_artifact_writes_once`, beide Fälle).

**Quellen.**

- Der **Versionsindex** des Core im Speicher (`core.versions.records(router_id)`, nur wenn
  `loaded`; ein Core, der nicht geladen oder geschlossen ist, zählt als nicht laufend). Je
  Version: Kennung (`bkp_…`), angelegt und – bei einer Wiederholung desselben Inhalts – zuletzt
  wieder gesehen, Status, Prüfstatus, ob das Archiv eine sha256 trägt, die Prüfsumme des
  UCI-Inhalts und die Art (`full_archive`, `uci_snapshot`, `partial`). Die Prüfsumme des Inhalts
  wird nur verglichen und nie ausgegeben.
- Der **Vergleich zweier gespeicherter Versionen**:
  `ConfigurationApi.async_compare(ConfigRef.backup(a), ConfigRef.backup(b),
  actor=Actor.for_module("self_healing"))`. Beide Verweise sind Sicherungsverweise, also liest
  der Core nur die gespeicherten Artefakte.
- **Nicht benutzt**, weil sie den Router lesen oder schreiben: die Live-Drift-Prüfung
  (`async_detect_drift`, `DriftReport`), der Probelauf des Wiederherstellens
  (`async_prepare_restore`: Router-Verbindung, Audit). Die Drift-Zusammenfassung des
  Router-Zustands nennt keine Bereiche und hilft deshalb nicht.

**Beobachtungen.** Jede vergleichbare Version (Status `ok`, Prüfstatus `valid` oder
`unverified`, mit Inhaltsprüfsumme) ist eine Beobachtung ihres Inhalts beim Anlegen und, wenn
sie wiederholt wurde, beim letzten Wiedersehen. Die Wiederholung einer älteren Version
(Deduplizierung vergleicht nur mit der neuesten Version derselben Art) wird über das
Wiedersehen richtig als Rückkehr zum alten Inhalt erkannt.

**Zeitfenster (DECIDED, Review PR #82).** Feste Konstante `CONFIG_CHANGE_WINDOW_S = 86400`
(24 h). Das Fenster endet am Ende `E` = `before` (Beginn des Vorfalls; ohne Vorfall die
Momentaufnahme `wall_at`) und beginnt bei `S = E − 24 h`. Es zählen nur Beobachtungen **strikt
vor** `E`. Verglichen wird die **neueste Beobachtung bei oder vor `S`** (die Basis) mit der
**neuesten Beobachtung vor `E`**. Der Vergleich zeigt damit die **Vereinigung** aller Änderungen
im Fenster: eine frühere Änderung im Bereich des Vorfalls wird nicht von einer späteren
Änderung anderswo verdeckt (früher wurde nur die letzte Änderung verglichen). Die Regeln, in
dieser Reihenfolge:

| Lage im Speicher | Ergebnis |
|---|---|
| keine vergleichbare Beobachtung vor `E` | unbekannt `no_usable_version` |
| keine Beobachtung bei oder vor `S` | unbekannt `window_base_missing` (**nie** „keine Änderung“) |
| zwei verschiedene Inhalte mit derselben Zeit ab der Basis (auch an der Basis selbst) | unbekannt `ambiguous_order` |
| keine Beobachtung nach der Basis | unbekannt `change_too_old`: die letzte Änderung ist älter als das Fenster oder nicht belegt |
| im Fenster nur der Inhalt der Basis gesehen (gleicher Inhalt an beiden Enden, nichts anderes dazwischen) | unbekannt `no_change_seen` (siehe unten: **nie** ein bekanntes „keine Änderung“) |
| am Ende wieder der Inhalt der Basis, dazwischen ein **gespeicherter** anderer (A→B→A) | unbekannt `changed_and_reverted` |
| der Basis-Inhalt wurde zuletzt **vor** `S` gesehen, bevor der erste andere Inhalt kam | unbekannt `change_may_predate_window`: die erste Änderung kann vor dem Fenster liegen |
| sonst | Paar (`VersionPair`), der Vergleich entscheidet |

**Nie ein bekanntes „keine Änderung“ (DECIDED, zweites Review PR #82).** Der Speicher kann nie
belegen, dass sich nichts geändert hat: eine Änderung kann noch nicht gesichert sein (der alte
Inhalt wurde zuletzt Stunden vor dem Beginn gesehen), ein A→B→A kann ohne eine Version von B
geblieben sein, ein neuer Inhalt kann genau zum Beginn gesichert worden sein (er zählt nicht,
„strikt davor“). In der Simulation der Tests hat rund ein Viertel der Läufe, in denen der
Speicher keine Änderung zeigt, in Wahrheit eine Änderung im Fenster (442 von 1548). Deshalb gibt
diese Anbindung `diff_proven` nur `true` oder unbekannt, **nie `false`** – dieselbe Regel wie für
`config_change_24h`. Auch ein Vergleich, der keine Änderung zeigt, ist `no_change_seen`
(unbekannt). `Selection.no_change_seen` (in `to_dict()` unter `window.no_change_seen`) ist nur
eine Anzeige „im Speicher keine Änderung gesehen“, nie ein Fakt.

Strenge Lesart (DECIDED): „belegt“ heißt, **jede** verglichene Änderung liegt nachweislich im
Fenster (`first_changed_after ≥ S`). Wird nur einmal am Tag gesichert, liegt die Basis oft vor
`S` und der Fakt bleibt `change_may_predate_window` – das ist gewollt: eine ältere Änderung ist
keine Drift dieses Vorfalls. Eine Änderung, die älter ist als das Fenster, macht F also nie
zuständig (Review-Fall „Änderung vor Monaten“).

**Ehrlich: mit einer Sicherung am Tag ist Playbook F fast wirkungslos (akzeptiert für 1.53.0).**
Belegt ist eine Änderung nur, wenn der alte Inhalt **innerhalb** der 24 h vor dem Beginn noch
gesehen wurde und danach ein neuer. Bei einer Sicherung am Tag liegt die letzte Beobachtung des
alten Inhalts meist mehr als 24 h zurück. Das Review hat es nachgemessen: eine Änderung 20 h vor
dem Vorfall, von der nächsten täglichen Sicherung erfasst, für jede der 24 möglichen
Anfangsstunden – **0 von 24** belegt (immer `change_may_predate_window`). F wird damit erst
wirksam, wenn öfter gesichert wird oder eine Sicherung angelegt wird, sobald eine Drift erkannt
ist (beides nicht in Paket G). Bis dahin bleibt der Fakt meist unbekannt; das ist die sichere
Richtung (F schlägt ohnehin nichts vor).

`VersionPair`: Basis, die neueste Version, `first_changed_after` (zuletzt den Basis-Inhalt
gesehen vor dem ersten anderen; ≥ `S`), `changed_after` und `changed_at` der **letzten**
Änderung im Fenster (zuletzt den Inhalt davor gesehen, zuerst den neuen gesehen). Jede Änderung
liegt nach `first_changed_after`, die letzte in `(changed_after, changed_at]` (Zufallstest gegen
simulierte echte Änderungszeiten). Die **Sicherung des Plans** ist das neueste von Hand
wiederherstellbare Archiv (`ok`, gültig oder ungeprüft, mit sha256, `full_archive`) mit dem
Basis-Inhalt unmittelbar vor der ersten Änderung, sonst die Basis selbst (`backup_present` dann
`false`).

**Grenze (bekannt):** der Vergleich zeigt nur die Netto-Änderung zwischen den Enden. Ein Bereich,
der im Fenster geändert und **vor** dem Ende wieder zurückgesetzt wurde, während sich ein anderer
Bereich dauerhaft änderte, erscheint nicht. Ganz zurückgesetzte Fenster (A→B→A) sind nur
erkannt (`changed_and_reverted`), wenn B gespeichert wurde; sonst ist es `no_change_seen`.
Teilweise zurückgesetzte nicht. Dafür müsste man jede
Zwischenversion vergleichen; das tut Paket G nicht.

**Zeitgrenze (DECIDED):** `ConfigFact.changed_at` ist die **spätere** Grenze der **letzten**
Änderung im Fenster, also der Zeitpunkt, an dem sie beobachtet wurde. Playbook F verlangt
`changed_at < started_at`. Weil die wirkliche Änderung ≤ `changed_at` liegt, ist sie dann strikt
vor dem Beginn des Vorfalls; die frühere Grenze könnte eine Änderung als „vorher“ werten, die
erst danach geschah. Für `config_change_24h` gilt dieselbe Fensterlogik mit der Momentaufnahme
als Ende: „ja“ nur, wenn ein belegter Vergleich einen der Bereiche des Ziels nennt, die erste
verglichene Änderung im Fenster der letzten 24 h vor `wall_at` liegt (`first_changed_after ≥
wall_at − 24 h`) und `changed_at` nicht nach `wall_at`.

**Grenze der Uhren (bekannt, nicht erkennbar):** beide Seiten benutzen die Wanduhr (Network
Intelligence Epoch-Sekunden, der Configuration Manager UTC-Zeitstempel). Ging die Uhr beim
Speichern einer Version nach und sprang später vor, ist deren Stempel zu früh; eine Änderung
nach dem Beginn kann dann als „vorher“ erscheinen und Playbook F wählen. Niemand sieht das im
Speicher. Die Richtung ist vorsichtig: F schlägt nichts vor, es ersetzt höchstens einen
Neustart-Vorschlag durch einen Plan, der nie ausführt. Network Intelligence verschiebt seine
Zeiten bei einem Sprung, der Versionsindex nicht.

**Was gefüllt wird und was unbekannt bleibt:**

| Fakt | gefüllt | unbekannt (Grund) |
|---|---|---|
| `ConfigFact.version_known`, `version_id`, `backup_present` | mit Paar: die Sicherung des Plans; ohne Paar: die neueste nutzbare Version; leerer Index: `false`/`false` („keine Sicherung“ ist ein bekanntes Nein) | Index nicht lesbar: `core_not_running`, `versions_not_loaded`, `source_error`, `invalid_router_id` |
| `diff_proven`, `changed_areas`, `change_risk`, `changed_at` | Vergleich des Paars gelesen: `true` mit Bereichen, höchstem Risiko (unbekannt, wenn ein Risiko fehlt) und `changed_at`; **nie `false`** | `no_usable_version`, `window_base_missing`, `change_too_old`, `no_change_seen` (im Fenster nur der Basis-Inhalt gesehen oder der Vergleich zeigt keine Änderung), `changed_and_reverted`, `change_may_predate_window`, `ambiguous_order`, `diff_not_read`, `diff_other_versions`, `diff_failed`, `diff_unreadable`, `diff_truncated`, `diff_area_unknown`, `config_one_sided`, `secrets_not_comparable` |
| `restore_check` | – | **immer** `None` (`restore_dry_run_not_run`: der Probelauf spricht mit dem Router) |
| Vorabprüfung `backups` | auf einem sauberen Speicher dieselben Zeilen wie `heal_preflight._backup_facts` (Test), neueste zuerst, höchstens 64; Abweichungen auf einem seltsamen Speicher siehe unten | wie oben (Index nicht lesbar); Einträge vorhanden, aber keiner lesbar: `source_error` (nicht „keine Sicherung“) |
| Zusammenfassung `config_captured`, `backup_present` | `current`/`outdated`/`none` bzw. `verified`/`unverified`/`outdated`/`none`, nach den Regeln der Prüfungen (Test gegen `run_preflight`) | `snapshot_time_ahead`, `backup_time_ahead` |
| `service_config_unapplied` | – | **immer** `running_config_not_tracked`: der Configuration Manager liest nur die gespeicherte UCI-Konfiguration, nie die laufende. Ein Dienst- oder Router-Neustart bleibt damit gesperrt |
| `config_change_24h` | `true`, wenn ein Vergleich eine Änderung in einem der Bereiche des Ziels im Fenster belegt (Fensterlogik wie oben) | sonst `None`, **nie `false`** (der Speicher kann nicht belegen, dass sich nach seiner neuesten Version nichts geändert hat); ein `str` statt einer Liste von Bereichen gibt `None` |
| Wiederherstellen | – | `restore_executable` immer `false`, `reasons.restore = restore_unsupported_dry_run_only`; `DriftPlan` lehnt jeden anderen Wert ab |

`ConfigLink.reasons` nennt zu jedem unbekannten Fakt den Grund (Codes aus `REASONS`, deutsche
Texte in `REASON_TEXT_DE`). `to_dict()` enthält Kennungen, Codes, Zeiten und Bereiche, keine
Prüfsumme, keine Adresse, keinen Konfigurationsinhalt. Fehler werden nur mit ihrem Typnamen
protokolliert.

**Strenge beim Vergleich (DECIDED):** ein abgeschnittener Vergleich, eine einzige nicht
vergleichbare Änderung oder eine vergleichbare Änderung ohne bekannten Bereich macht den ganzen
Vergleich unbekannt – sonst könnte ein fehlender Bereich F übersehen lassen. Nicht vergleichbar
ist entweder eine Konfiguration, die nur auf einer Seite vorliegt (der Anbieter meldet sie ohne
Abschnitt und Option: `config_one_sided`, eigener neutraler Text), oder ein Geheimnis mit
anderem Installationsschlüssel (`secrets_not_comparable`); kommt beides vor, gilt
`config_one_sided`. Ein Vergleich anderer Versionen als des gewählten Paars (auch ein
Live-Verweis) zählt nicht.

**Gleichheit mit den Vorabprüfungen (abgeschwächt, Review PR #82):** die Sicherungsfakten
(`backups`) stimmen mit dem eigenen Sammler der Vorabprüfungen (`heal_preflight._backup_facts`)
nur auf einem **sauberen** Speicher überein. Auf einem seltsamen Speicher weicht die Anbindung
mit Absicht ab (ein Test hält jede Abweichung fest,
`test_review_parity_with_the_preflight_holds_on_clean_stores_only`):

| Speicher | Anbindung | `heal_preflight._backup_facts` |
|---|---|---|
| doppelte Kennung | einmal (die erste) | beide Zeilen |
| Version eines anderen Routers | weggelassen | behalten |
| Zeit außerhalb `0..TIME_MAX` | weggelassen (ist dann nichts lesbar: `source_error`) | behalten |
| Einträge vorhanden, keiner lesbar (Kennung und Zeit) | unbekannt `source_error` | bekannt `()` („keine Sicherung“) |
| `records()` antwortet `None` | unbekannt `source_error` | unbekannt `versions_unknown` |

Dass `_backup_facts` bei einem nicht iterierbaren Ergebnis oder einem Generator, der mitten im
Lesen scheitert, eine Ausnahme wirft, gehört zu Paket E und ist hier nicht geändert.

**So steckt ein späteres Paket die Anbindung ein** (Paket G verdrahtet nichts; `heal_engine.py`
bleibt unverändert):

1. **In der Faktenquelle** (`HealFactsProvider.facts(context)`, synchron, ohne I/O, in der
   Ereignisschleife):
   `link = heal_config_link.config_link_for(hass, context.router_id, wall_now=time.time(),
   before=<Beginn des Vorfalls>, diff=<StoredDiff aus dem Zwischenspeicher oder None>)`.
   `config_link_for` liest nur den Speicher und wirft nur bei eigenen falschen Eingaben
   (`ConfigLinkError`; die Engine zählt eine Ausnahme der Quelle als „nichts bekannt“).
   `before` ist der Beginn des Vorfalls in Wanduhr-Sekunden von Network Intelligence
   (`first_seen`). Der Datensatz trägt ihn auf Millisekunden gerundet (`params.first_seen`);
   wer diesen Wert nimmt, zieht 0,001 s ab, damit „strikt davor“ nicht durch die Rundung
   aufgeweicht wird.
2. **Den Vergleich außerhalb des Entscheidungswegs lesen**, etwa wenn ein Vorfall gemeldet wird
   oder sich der Versionsindex ändert: `link = await async_config_link_for(hass, router_id,
   wall_now=…, before=…)` (oder `async_read_stored_diff(core.manager.api(1), knowledge,
   before=…)`; dort ist `before` Pflicht, ohne gültigen Wert gibt es `None` und keinen Aufruf)
   und `link.diff` je (Router, `base_id`, `other_id`) zwischenspeichern. Ein veralteter
   Zwischenspeicher ist ungefährlich: passt der Vergleich nicht mehr zum gewählten Paar, ist der
   Fakt `diff_other_versions` (unbekannt).
3. **Playbook F:** `heal_playbooks.Evidence(…, config=link.config_fact)` an `assess` geben.
4. **Richtlinie:** `HealFacts(config_change_24h=link.config_change_24h(bereiche_des_ziels),
   context=replace(risk_context, service_config_unapplied=link.service_config_unapplied.value),
   …)` (der Wert ist heute immer `None`).
5. **Vorabprüfungen:** `dataclasses.replace(collect_preflight_facts(…),
   **link.preflight_overrides())` setzt `backups` und `service_config_unapplied`.
6. **Nie:** einen Live-Verweis vergleichen, `async_prepare_restore` oder `async_detect_drift`
   aus der Faktenquelle rufen, einen anderen Akteur als `self_healing` benutzen oder
   `restore_executable` setzen (der Typ lehnt es ab).

**Pflichtregeln für das Paket, das den Adapter verdrahtet** (Review PR #82, acht aus der
ersten Runde, 9 und 10 aus der zweiten):

1. Dasselbe `before` für das async Lesen (`async_config_link_for` / `async_read_stored_diff`)
   und den synchronen Aufruf (`config_link_for`); sonst gehört der Vergleich zu einem anderen
   Fenster und der Fakt ist `diff_other_versions`.
2. Den Vergleich nach (Router, `base_id`, `other_id`) zwischenspeichern, nicht nach Zeit.
3. Einen Vergleich je Paar höchstens einmal ausführen (über einem beschädigten Artefakt schreibt
   der Core beim ersten Mal, siehe oben).
4. Es gibt aus diesem Modul **kein bekanntes Nein**: `diff_proven` ist `true` oder `None`, nie
   `false`; `None` (auch `no_change_seen`) und ein fehlender Bereich heißen „unbekannt“ und sind
   nie eine Erlaubnis (etwa für einen Neustart). `Selection.no_change_seen` ist nur eine Anzeige.
5. Nie Live-Verweise vergleichen (`ConfigRef.live`); nur zwei Sicherungsverweise.
6. Nie `async_detect_drift` oder `async_prepare_restore` rufen (beide sprechen mit dem Router).
7. `config_change_24h` eine Liste von Bereichen geben, nie einen `str` (ein `str` gibt `None`).
8. Jede Ausnahme aus der Anbindung als „nichts bekannt“ werten, nie als „sicher“.
9. Kommt der Beginn des Vorfalls aus einem auf Millisekunden gerundeten Wert
   (`params.first_seen`), `before` = dieser Wert − 0,001 s; sonst weicht die Rundung „strikt
   davor“ auf.
10. Die Anbindung je Änderung des Versionsindex neu bauen und zwischenspeichern, nicht bei jedem
    Takt: der synchrone Weg kostet etwa 9 µs je Version (gemessen 8–12 µs; höchstens 1000
    Versionen je Router, also rund 10 ms).

### 7.3 Prüfung nach der Reparatur (`heal_verify.py`, Paket H)

**Stand heute:** gebaut als reine Logik mit einem Sammler, der nur liest. Kein HA-Import, kein
Router-Aufruf, keine Zeitquelle (die Zeiten kommen als Sicherheitszeit vom Aufrufer), kein
`await`. Die Engine ruft es noch nicht auf; Modell und Speicher sind unverändert.

**Die fünf Klassen** sind `heal_model.VerificationResult` (gleich Auftrag §11 und Entwurf):
`resolved` (erfolgreich behoben), `partial` (teilweise), `not_resolved` (nicht behoben),
`unknown` (Zustand unbekannt), `new_fault` (neue Störung verursacht). Die Regeln, in dieser
Reihenfolge (`_decide`):

1. **`new_fault`**: irgendein Kriterium ist gemessen **schlechter** (`worse`). Gewinnt immer,
   auch gegen eine Verbesserung und gegen Unbekanntes; `escalate` ist dann wahr und das
   Ergebnis endgültig. Das Modul meldet nur, eskalieren muss I.
2. **`unknown`**: irgendein Kriterium ist unbekannt. Ebenso, wenn die Zeit- oder Beweislage
   kein Urteil erlaubt (Torprüfung unten), und wenn der Vorfall gelöst ist, die **Wirkung** der
   Aktion aber nicht gesehen wurde (`action_effect_not_seen`: nie der Aktion gutgeschrieben).
3. **`not_resolved`**: die Wirkung einer ausgeführten Aktion ist nicht gesehen und der Vorfall
   nicht gelöst; oder weder der Vorfall noch ein Zielzustand hat sich verbessert. Ebenso, wenn
   der Vorfall gelöst ist, ein Wächter aber **auf beiden Seiten schlecht** ist (`not_improved`:
   Verwaltungsweg weg oder WAN `down`, vorher wie nachher) und ein Schreiben ausgeführt wurde;
   ohne Schreiben ist das `unknown` (Review PR #83, P3-10). Ein anderer Vorfall oder ein
   gestörter abhängiger Router, die schon vorher da waren und gleich geblieben sind, sind
   `held` und hindern nichts (Review 2, NEW-3).
4. **`resolved`**: der Vorfall ist **gemessen** gelöst (`incident_cleared` = `improved`) und hat
   300 s gehalten, jeder Zielzustand ist verbessert oder gehalten, jede Wirkung gesehen, kein
   Wächter schlechter oder auf beiden Seiten schlecht, nichts unbekannt.
5. **`partial`**: sonst, wenn der Vorfall oder ein Zielzustand sich verbessert hat.

**Zuordnung** (`attribution`): `action` nur bei einer schreibenden Katalogaktion mit
Aufrufergebnis `ok`; `action_unconfirmed` bei `inconclusive`; `no_write` bei einer lesenden
Aktion, ohne Aufruf (`None`) oder bei `rejected` (vor jeder Änderung abgelehnt). Gutgeschrieben
(`credited_to_action`) wird nur `resolved` mit `action`. **„Von selbst behoben“** ist keine
sechste Klasse, sondern `resolved` mit `no_write` (`verdict_key` `cleared_by_itself`); es ist
das **einzige** gute Ergebnis ohne ausgeführtes Schreiben, und in 1.53.0 (nur
`observe.evaluate` ausführbar) das einzige gute Ergebnis überhaupt (Test).
`verdict_key` ist eine von neun festen Kennungen für die Anzeige: `repaired_by_action`,
`repaired_execution_unconfirmed`, `cleared_by_itself`, `partially_repaired`,
`action_did_not_help`, `not_cleared`, `worse_after_action`, `worse_without_action`,
`cannot_tell`.

**Kriterien** (`criteria_for`). Jedes hat eine Rolle: das Hauptkriterium, Zielzustände,
Wirkungen und Wächter. Ohne ausgeführtes Schreiben (oder bei einer lesenden Aktion) gelten nur
das Hauptkriterium und alle zehn Wächter, und die beiden Client-Wächter
(`CLIENT_CRITERIA`: `clients_within_tolerance`, `radio_clients_within_tolerance`) sind dann
**nur Auskunft** (Review 2, NEW-1a): sie stehen im Vergleich, machen aber nie `new_fault`,
nie `escalate` und verhindern nie „von selbst behoben“. Clients kommen und gehen von selbst.

| Aktion (ausgeführt) | Zielzustand | Wirkung | Wächter |
|---|---|---|---|
| `service.restart` | `service_running` (der Dienst läuft) | `service_restarted` (neue PID, keine alte mehr) | alle zehn; der Zieldienst zählt nicht in `services_still_running` |
| `wifi.radio_restart` | `radio_aps_present` (AP-Schnittstellen nicht weniger) | `radio_restarted`: **immer unbekannt** (nicht messbar) | ohne `ap_interfaces_kept` |
| `interface.cycle` | `interface_up` | `interface_cycled`: **immer unbekannt** | alle zehn; die Zielschnittstelle zählt nicht in `interfaces_still_up` (nur wenn ausgeführt; sonst zählt sie wie jede andere) |
| `router.reboot` | – | `router_rebooted` (Laufzeit kleiner als vorher) | ohne `no_unplanned_reboot` |
| `config.restore` | – | `config_matches_version`: **immer unbekannt** (die geladene Version wird nicht erfasst) | alle zehn |

Hauptkriterium `incident_cleared`: der Ziel-Vorfall war vorher offen (`active` oder
`acknowledged`), ist nachher `resolved`, wurde nicht wieder geöffnet (`reopen_count` gleich),
die Lösung liegt nach dem Start (Sicherheitszeit der Momentaufnahme minus Alter der Lösung ≥
Start) und ist **gemessen**: Grund `cleared`, oder `quiet` nur mit Log-Abdeckung (`log_ok`
wahr; ein Log-Status `error` ist keine Abdeckung). Die Lösung muss **`VERIFY_CLEAR_HOLD_S` =
300 s gehalten** haben, gerechnet bis zum letzten Blick von Network Intelligence (Alter der
Lösung minus Alter des Vorfallzustands ≥ 300 s); vorher ist sie `unknown`
(`clearing_not_held_long_enough`) und nicht endgültig, ein Wiederöffnen in dieser Zeit sieht
der nächste Blick als `not_improved` (Review P2-3). Das Alter der Lösung ist Wanduhr: es zählt
nur, wenn Wanduhr und Sicherheitsuhr zwischen den beiden Momentaufnahmen gleich weit gelaufen
sind (Abweichung ≤ `CLOCK_BACK_TOLERANCE_S` = 1 s), sonst `unknown` (`wall_clock_jump`; fehlt
eine Wandzeit: `wall_time_unknown`; Review P2-5). Das erfasst auch eine HA-Pause zwischen den
Momentaufnahmen, in der die Sicherheitsuhr höchstens 900 s weiterzählt (streng). `no_data`, `router_removed`, jeder andere Grund, ein ignorierter Vorfall oder ein
unbekannter Zustand ergeben `unknown`; noch offen oder wieder geöffnet ergibt `not_improved`;
ein kleinerer `reopen_count` nachher ist `unknown` (`incident_history_inconsistent`).

Die zehn Wächter (schlechter heißt `new_fault`; „beide Seiten schlecht“ heißt `not_improved`
und verhindert `resolved`):

| Wächter | schlechter, wenn |
|---|---|
| `management_path` | vorher erreichbar (frischer, erfolgreicher Poll), nachher nicht, **und der Ausfall dauert schon mindestens `EARLY_LOSS_PERSIST_S` = 120 s** (Alter des fehlgeschlagenen Polls = Zeit seit dem Beginn der Störung; Auftragstest 21). Kürzer, etwa ein einzelner fehlgeschlagener Poll: `unknown` (`management_path_loss_too_short`, Review 2, NEW-2a). Beide Seiten schlecht: vorher und nachher nicht erreichbar |
| `clients_within_tolerance` | Regel `client_loss_worse` (Review P2-6, Review 2 NEW-1b): auf 0 erst ab `CLIENT_ZERO_WORSE_FROM` = 3 Clients vorher; von 1 oder 2 auf 0 ist **nicht zu sagen** (`unknown`, `clients_gone_cannot_tell`: ein Telefon ging oder schläft); unter 7 Clients ein Verlust von mehr als 1; sonst mehr als `max(2, vorher × 30 // 100)` |
| `radio_clients_within_tolerance` | dieselbe Regel **je Funkschnittstelle** (AP-Schnittstelle des Clients, `radio`), aber **nur, wenn auch die Gesamtzahl über ihre Toleranz fiel** (Review 2, NEW-1b): ein Wechsel von 2,4 auf 5 GHz oder eine umbenannte AP-Schnittstelle ist kein Verlust. Fiel die Gesamtzahl darüber, ist eine Schnittstelle, die nachher fehlt, `unknown` (nicht 0). Das Ergebnis trägt nur Zähler (Schnittstellen vorher, davon schlechter bzw. unklar), keine Namen |
| `services_still_running` | ein vorher laufender Dienst (außer dem Ziel) läuft nicht mehr oder fehlt |
| `interfaces_still_up` | eine vorher aktive Schnittstelle (außer dem Ziel) ist ab oder fehlt |
| `wan_not_lost` | WAN vorher `up`, nachher `down` oder `absent`; ist `wan_down_s` bekannt und kürzer als 120 s: `unknown` (`wan_loss_too_short`, Review 3, P2-1); `down` ↔ `absent` ist unbekannt; beide Seiten schlecht: beide Male `down` |
| `ap_interfaces_kept` | weniger AP-Schnittstellen |
| `dependants_not_degraded` | mehr abhängige Router (hinter diesem in der Topologie) mit offenem Wurzelvorfall (`active` oder `acknowledged`) als vorher; gleich viele: `held`; weniger: `improved` (Review 2, NEW-3). Nur ein Zähler: tauscht ein gestörter gegen einen anderen, wird das nicht gesehen (Grenze; Einträge-Kennungen kommen nie in einen Fakt) |
| `no_new_incidents` | eine neue Kennung **oder eine gestiegene Stufe** (`warning` → `critical`) unter den offenen Wurzelvorfällen (`active` oder `acknowledged`) `warning`/`critical` dieses Routers (ohne den Ziel-Vorfall); der Fakt hält (Kennung, Stufe). Vorher schon offen und gleich: `held` (`other_incidents_unchanged`); weg oder niedriger: `improved` (Review 2, NEW-3) |
| `no_unplanned_reboot` | Laufzeit nachher kleiner als vorher (Auftragstest 23; schon 1 s weniger) |

**DECIDED: ein Wächter, der auf beiden Seiten schlecht ist, verhindert `resolved`** —
ausgeführtes Schreiben: `not_resolved` (`action_did_not_help`), ohne Schreiben: `unknown`
(`cannot_tell`), weil nicht zu sagen ist, ob der Router wieder gesund ist (Review P3-10; vorher
ließ Paket H `resolved` zu). Nur zwei Wächter haben einen solchen Zustand (Verwaltungsweg,
WAN); seit Review 2 (NEW-3) sind ein schon vorher offener, gleich gebliebener anderer Vorfall
und gleich viele gestörte abhängige Router `held`: eine richtige Reparatur neben einer
fremden, offenen Störung ist `repaired_by_action` (Test). Bei den Zählern heißt gleich `held`.
`no_new_incidents` vergleicht zwei Momentaufnahmen: ein Vorfall, der **zwischen** ihnen auf-
und wieder zugeht, wird nicht gesehen (Grenze).

**Jedes** Kriterium, dessen Fakt auf einer Seite unbekannt **oder zu alt** ist, ist `unknown`
(Grund `<fakt>_unknown_<seite>` bzw. `<fakt>_stale_<seite>`), und damit die ganze Prüfung
(Test über jedes Kriterium, jede Aktion, beide Seiten und je unbekannt, zu alt und Alter
unbekannt).

**Alter der Fakten** (Review P1-1). Jeder Fakt trägt sein Alter (`age_s`, Wanduhr-Sekunden
zwischen Messung und Momentaufnahme); seine Messzeit ist `taken_at − age_s` auf der
Sicherheitsuhr. Ein Fakt zählt nur, wenn sein Alter bekannt und nicht negativ ist und die
Messzeit passt: **davor** zwischen `started_at − 300 s` und `started_at`, **danach** ab dem
Ende der Wartezeit (`started_at + 600 s`). Sonst ist er unbekannt (`age_unknown`,
`measured_too_early`, `measured_too_late`); eine frische Momentaufnahme alter Daten sind alte
Daten. Ein fehlgeschlagener Poll ist nur dann gemessen, wenn der Coordinator den Beginn der
Störung kennt (`_failure_since`, nur gelesen): sein Alter ist die Zeit seitdem, sonst
unbekannt.

**Früher Verlust** (`EARLY_LOSS`, Review P2-7, Review 2 NEW-2). Ein Verlust des
Verwaltungswegs oder des WAN ist vor der Wartezeit `new_fault` mit `escalate`, wenn er
**alle** diese Bedingungen erfüllt; dann gelten die Torprüfungen „Wartezeit nicht erreicht“ und
„Momentaufnahme zu früh“ nicht:

- er begann **nach dem Start** (Messzeit ab `started_at`);
- er dauert **mindestens `EARLY_LOSS_PERSIST_S` = 120 s**, belegt im Gedächtnis: für den
  Verwaltungsweg der Beginn der Störung aus dem Coordinator (`_failure_since`; das Alter des
  fehlgeschlagenen Polls), für WAN der Fakt `wan_down_s` (wie lange WAN schon weg ist; Beginn
  `taken_at − Alter − wan_down_s` ab dem Start). Ein einzelner fehlgeschlagener Poll ist
  `unknown`;
- bei einem **ausgeführten** Schreiben, dessen Katalogeintrag einen Ausfall ankündigt
  (`heal_catalog` `est_outage_s`, nur gelesen: `service.restart` 5 s, `wifi.radio_restart`
  30 s, `interface.cycle` 30 s, `router.reboot` und `config.restore` 120 s), erst ab
  Aufrufende + `est_outage_s` + 120 s. Ein abgelehnter Aufruf kündigt nichts an.

Ohne ausgeführtes Schreiben wird ein solcher Verlust als `worse_without_action` gemeldet, mit
derselben Dauerregel (eine Zwangstrennung des Providers von 100 s ist `cannot_tell`, nicht
endgültig; nach 130 s `worse_without_action`; Test). Die Momentaufnahme danach muss trotzdem
brauchbar sein (nicht in der Zukunft, nicht nach der Höchstwartezeit, höchstens 180 s alt);
eine zu alte, die den Verlust zeigt, bleibt `unknown`. **Grenze heute:** der Coordinator hält
keinen Zeitpunkt „WAN weg seit“; der Sammler setzt `wan_down_s` deshalb immer unbekannt
(`wan_down_time_not_in_memory`): ein früher WAN-Verlust wird aus dem Gedächtnis nicht erkannt,
ein WAN-Verlust zählt erst nach der Wartezeit. **Nach der Wartezeit** gilt die Dauerregel für
WAN, sobald `wan_down_s` bekannt ist (Review 3, P2-1): ist er nach der Altersregel brauchbar
und kürzer als `EARLY_LOSS_PERSIST_S` = 120 s, ist `wan_not_lost` `unknown`
(`wan_loss_too_short`, wie `management_path_loss_too_short`), also weder
`worse_after_action` noch `worse_without_action` noch ein Hold; ab 120 s bleibt er `worse`.
**Offen:** ist `wan_down_s` unbekannt (heute immer, der Sammler füllt ihn noch nicht) oder nach
der Altersregel unbrauchbar, zählt ein WAN-Verlust nach der Wartezeit wie bisher ohne
Dauerregel (QUESTION unten; entschieden im Paket der Anbindung). Alle anderen
Verschlechterungen (etwa weniger Clients) warten die 600 s ab.

**Zeit** (Sicherheitsuhr, Abschnitt 5.2; das Modul liest keine Uhr). `started_at` ist die
Sicherheitszeit des Endes der Aktion (beim Beobachten: der Beginn).

| Konstante | Wert | Bedeutung |
|---|---|---|
| `VERIFY_SETTLE_S` | 600 s | vor `started_at + 600` gibt es kein Urteil (`settle_time_not_reached`, auch nicht bei einer Verschlechterung, außer einem frühen Verlust); eine Momentaufnahme davor ist `after_snapshot_too_early`; ein Fakt danach muss nach diesem Zeitpunkt gemessen sein |
| `VERIFY_MAX_WAIT_S` | 3600 s | ab `started_at + 3600` wird `unknown`, `not_resolved` und `partial` **endgültig**; eine Momentaufnahme danach ist `after_snapshot_beyond_max_wait` (außer in der einmaligen Verlängerung unten) |
| `VERIFY_LATE_CLEAR_EXTRA_S` | 480 s | eine Lösung mit Beweis aus den letzten 300 s vor der Höchstwartezeit (noch nicht gehalten) verlängert die Wartezeit **einmal** bis Lösung + 480 s (Haltezeit 300 s + ein Alter der Momentaufnahme 180 s), also höchstens 480 s darüber; `max_wait_until` im Ergebnis zeigt das Ende. Eine Lösung nach der Höchstwartezeit verlängert nie (Review 2, NEW-7) |
| `EARLY_LOSS_PERSIST_S` | 120 s | so lange muss ein Verlust des Verwaltungswegs (immer) oder des WAN (früh) schon dauern, bevor er zählt |
| `BEFORE_MAX_AGE_S` | 300 s | die Momentaufnahme davor und jeder ihrer Fakten ist höchstens so alt (bei Start), nie nach dem Start |
| `AFTER_MAX_AGE_S` | 180 s | die Momentaufnahme danach ist beim Urteil höchstens so alt, nie in der Zukunft (in der Zukunft: `after_snapshot_in_future`, **nicht** endgültig, eine spätere kann noch passen) |
| `VERIFY_CLEAR_HOLD_S` | 300 s | so lange muss die Lösung gehalten haben, bevor sie zählt |

Die Grenzen sind getestet (599,999 s / 600 s, 3599,999 s / 3600 s, 180 s / 180,001 s,
300 s / 300,001 s). Ein Sprung der Wanduhr ändert sie nicht: im Lauf zählt nur monotone Zeit
(Test mit `SafetyClock.observe` über Sprünge von Tagen vor und zurück). `final` heißt: ein
späteres Urteil ändert die Klasse nicht mehr; `resolved` und `new_fault` sind sofort
endgültig, die anderen erst mit der Höchstwartezeit (oder wenn die Beweislage es nie mehr
erlaubt, etwa eine fehlende Momentaufnahme davor).

**Bindung und Fälschung.** `VerifyResult` nimmt nur die Eingaben (Aktion, Typ, Parameter,
Aufrufergebnis, beide Momentaufnahmen, Start, Urteilszeit) und leitet alles andere selbst ab
(`init=False`); Parameter werden einmal gelesen und eingefroren, Typen genau geprüft (keine
Unterklassen), Katalog und Parameter über `heal_catalog.try_validate`. `binding` ist sha256
über Eingaben und beide Zeitkonstanten. `check_binding(…)` leitet zuerst neu ab und meldet
`tampered` (Eingabe oder abgeleitetes Feld hinter dem Rücken der eingefrorenen Klasse
geändert, auch nur im **Typ**: `final = 1`, `attribution = "action"` als `str`, ein Kriterium
mit `str` statt `Comparison`, eine Liste statt eines Tupels; ein geteilter `Fact` an Ort und
Stelle geändert, eine Konstante zur Laufzeit geändert), dann `other_action` oder
`other_snapshot`, sonst `valid`. Eine schreibende Aktion ohne Aufrufergebnis (`None`) wird
abgelehnt (`VerifyError`); sie hat immer eines, `rejected`, wenn der Router ablehnte (Review
P3-10). **Gespeichert** wird ein Ergebnis über `to_dict()` (reines JSON) und seine Eingaben,
nie über `pickle` oder `copy.deepcopy`: beim Laden wird es mit `verify(…)` aus den
gespeicherten Eingaben neu gebildet und mit `check_binding(…)` gegen das gespeicherte
`binding` geprüft. **Ehrliche Grenze wie bei
den Vorabprüfungen:** es gibt kein Geheimnis; wer Eingaben und alle abgeleiteten Felder
stimmig zusammen ändert, wird nicht erkannt (Test
`test_known_limit_a_fully_consistent_forgery_is_not_seen`).

**Keine Namen.** Eine Momentaufnahme trägt Dienst- und Schnittstellennamen (nur geprüfte
Codes, keine Adressen) für den Vergleich; ein Ergebnis (`to_dict`, `to_verification`) trägt
nur Kennungen (`rem_`, `rtr_`, Vorfall), Codes, Zähler und Wahrheitswerte. Adressen,
Hostnamen, Client-Namen und Geheimnisse kommen nie hinein (Test mit Daten, die sie enthalten).
**Gespeichert wird eine Momentaufnahme nur in der Form `to_storable()`** (Review 2, NEW-6),
nie über `to_dict()`: jeder Dienst-, Schnittstellen- und AP-Schnittstellenname außerhalb der
festen Namensmengen des Katalogs (`SERVICE_NAMES`, `INTERFACE_NAMES`, `RADIO_NAMES`) wird
durch einen festen, schlüssellosen Kurz-Hash ersetzt (`h_` + 16 Hex-Zeichen von sha256 des
Namens); derselbe Name gibt dasselbe Zeichen, das Alter bleibt genau. `from_storable()` baut
die Momentaufnahme wieder (lehnt jeden Namen ab, der weder in den festen Mengen noch ein
solches Zeichen ist); `verify()` gibt für das wiederhergestellte Paar dasselbe Ergebnis
(Test mit Namen in der Form von Hostnamen und Personen). Ziele einer Aktion sind immer aus
den festen Mengen und bleiben lesbar. Schlüssellos heißt: ein bekannter Name lässt sich durch
Ausprobieren wiederfinden; der Hash verhindert nur, dass Namen im Klartext gespeichert werden.
Ein Zusammenstoß zweier Zeichen in einem Fakt macht ihn unbekannt (`storable_name_clash`).
**`verify()` vergleicht beide Momentaufnahmen in der gehashten Form** (`VerifySnapshot.hashed()`,
dieselbe Ersetzung wie `to_storable()`): die Anbindung speichert die Momentaufnahme davor
gehasht und baut die danach in jedem Takt frisch; ohne das läse sich ein Dienst `dropbear` oder
eine AP-Schnittstelle `phy0-ap0`, die auf einer Seite gehasht ist, als verloren (ein falscher
Alarm; gefunden beim Test der Speicherform). Jede Mischung der Formen gibt dasselbe Ergebnis wie
das ungehashte Paar (Test); die Bindung prüft weiter die Eingaben, wie sie übergeben wurden.

**Sammler** `snapshot_from_sources(src, router_id, incident_id, *, safe_now, wall_now)` (Stil
von `heal_preflight.facts_from_sources`, dieselben `FactSources`): wirft nie, gibt `None` nur
bei unbrauchbaren eigenen Eingaben, jeder Fakt ist bekannt oder unbekannt mit Grund. Quelle
sind der letzte Poll des Coordinators (nur wenn erfolgreich und höchstens zwei Intervalle alt;
ein fehlgeschlagener Poll ist `management_path = False` mit dem Alter seit dem Beginn der
Störung, alle anderen Poll-Fakten `poll_failed`) und Network Intelligence (nur wenn ihr letzter
Lauf höchstens zwei Intervalle zurückliegt). Die Wanduhr dient dem Alter dieser Daten und wird
als `wall_at` in der Momentaufnahme gehalten; eine Wanduhr hinter dem Poll oder Network
Intelligence ist unbekannt. Kein Router-Aufruf, kein Refresh (Test mit der aufgezeichneten
Aufrufliste des echten api und Coordinators).

Strenge beim Lesen (Review P1-1, P1-2):

- **Eine unlesbare oder unvollständige Zeile macht den ganzen Fakt unbekannt**, nie wird sie
  übersprungen: Dienste (`service_row_unreadable`), Dienstinstanzen
  (`service_instance_unreadable`, auch eine laufende Instanz ohne gültige PID),
  Schnittstellen (`interface_row_unreadable`, `interface_status_unreadable`),
  AP-Schnittstellen (`ap_interface_unreadable`), Clients ohne lesbare Funkschnittstelle
  (`client_radio_unreadable`). Namen wie `IoT` oder `4g` sind gültig (`[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}`);
  sie bleiben in der Momentaufnahme.
- **Dienste aus einem früheren Poll:** schlägt `service list` fehl, kopiert der Coordinator
  die Dienste des letzten Polls weiter, während `last_seen` frisch bleibt; `service_instances`
  ist dann `None`. Der Sammler zählt Dienste deshalb nur, wenn `service_instances` in diesem
  Poll eine Zuordnung ist; sonst sind sie unbekannt (`services_freshness_unknown`). Folge:
  auf Routern, deren Dienste über den Weg `rc/list` kommen (ohne Instanzen), sind Dienste
  **immer** unbekannt, also kann dort nichts `resolved` werden, das Dienste liest (streng).
- **Grenzen, die das Gedächtnis nicht unterscheiden kann:** schlägt das Lesen der
  AP-Schnittstellen fehl, setzt der Coordinator `[]` (nicht von 0 zu unterscheiden; ein
  scheinbarer Verlust ist dann `new_fault`, nie ein falscher Erfolg, Review 2 NEW-7). Ohne
  ausgeführtes Schreiben kann das nicht vorkommen, wo es um Clients geht (Auskunft, NEW-1a);
  `ap_interfaces_kept` ist aber ein Wächter für jede Aktion: ein Lesefehler der
  AP-Schnittstellen kann auch beim Beobachten `worse_without_action` mit Hold ergeben (sichere
  Seite, kein Fehlschlag). Beim allerersten Poll setzt eine ACL-Sperre die Clients ebenso auf
  `[]`. Die Client-Zahl je Funkschnittstelle
  kommt aus der Client-Liste des Polls (hostapd/iwinfo, jeder Client nennt seine
  AP-Schnittstelle).
- Offene Vorfälle sind `active` **und** `acknowledged` (ein quittierter Vorfall ist weiter
  eine Störung), für andere Vorfälle wie für abhängige Router.

**Was das Modell nicht hält (für I/C2):** `heal_model.Verification` hält Klasse, `before`,
`after` und `checks`; `to_verification()` füllt sie (`improved`/`held` → `pass`,
`not_improved`/`worse` → `fail`, `unknown` → `unknown`). **Nicht** im Modell und deshalb von
I/C2 zu speichern: `attribution`, `final`, `escalate`, `credited_to_action`, `verdict_key`,
`binding`, `started_at` und `judged_at` (Sicherheitszeiten), dazu die Momentaufnahme davor
selbst (ohne sie ist nach einem Neustart jedes Urteil `unknown`, `before_snapshot_missing`).
`execution.call_finished_at` ist Wanduhr; C2 muss die **Sicherheitszeit** des Aufrufendes
mitgeben.

**Anbindung (später, I/C2; `heal_engine.py` bleibt in Paket H unverändert):**

1. Unmittelbar vor dem Aufruf (nach der letzten Vorabprüfung) baut die Engine die
   Momentaufnahme davor mit `snapshot_from_sources` und speichert **nur** ihre Form
   `to_storable()` mit dem Datensatz (nie `to_dict()`, Review 2 NEW-6); geladen wird sie mit
   `VerifySnapshot.from_storable()`.
2. Nach dem Aufruf: `started_at` = Sicherheitszeit des Aufrufendes, Übergang EXECUTING →
   VERIFYING.
3. **In jedem Takt ab dem Aufrufende** (nicht erst ab `settle_until`, Review 2 NEW-5):
   Momentaufnahme danach, `verify(…)`, dann `check_binding(…)` mit den gespeicherten
   Eingaben (nur `valid` darf angewandt werden). Nur so wird ein früher Verlust gesehen.
   Ergebnisse vor `settle_until` sind **nicht endgültig**, außer einem frühen Verlust
   (`new_fault`, `final`); `planned_end` gibt für sie `None`. Sicherheitszeit (`safe_now`)
   und Wandzeit (`wall_now`) einer Momentaufnahme stammen aus **derselben** Beobachtung
   (ein `SafetyClock.observe(…)`-Aufruf und die Wandzeit, die er bekam), sonst sieht die
   Prüfung einen Wanduhrsprung (`wall_clock_jump`).
4. Solange `final` falsch ist, bleibt der Datensatz in VERIFYING (bis `max_wait_until`, das
   eine junge Lösung einmal verlängern kann).
5. Endgültig: `planned_end(result, from_state=…, interrupted=…)` (Review P2-4) gibt den
   Zielzustand **nach `verdict_key`, nie nach Klasse** (getestet gegen die echte
   Übergangstabelle von `heal_model`, Akteur ENGINE). Jeder Ausgang mit `counts_as_failure`
   geht an `heal_policy.record_outcome` (Schutzschalter, Flotten-Pause; Paket D); `hold` setzt
   den Hold (Abschnitt 5.1). Aus VERIFYING:

   | Aktion | `verdict_key` | Zustand | zählt als Fehlschlag | gutgeschrieben |
   |---|---|---|---|---|
   | schreibend | `repaired_by_action` | RESOLVED | nein | **ja** (nur hier) |
   | schreibend | `repaired_execution_unconfirmed` | MANUAL_RECOVERY_REQUIRED | ja | nein |
   | schreibend | `partially_repaired`, `action_did_not_help`, `not_cleared` | FAILED | ja | nein |
   | schreibend, Aufruf abgelehnt | `cleared_by_itself` | FAILED | ja | nein |
   | schreibend | `worse_after_action`, `worse_without_action` | ESCALATED, mit Hold | ja | nein |
   | schreibend | `cannot_tell` | MANUAL_RECOVERY_REQUIRED | ja | nein |
   | **lesend** | `cleared_by_itself`, `not_cleared`, `cannot_tell` | RESOLVED | **nein** | nein |
   | **lesend** | `worse_without_action` | ESCALATED, mit Hold | **nein** | nein |

   **Eine lesende Aktion** (Katalog: `writes` falsch) zählt **nie** für den Schutzschalter oder
   die Flotten-Pause, was immer der Vorfall tat (Review 2, NEW-4). Aus VERIFYING ist RESOLVED
   der **einzige** Endzustand der Übergangstabelle, der kein Fehlschlag ist (die anderen:
   FAILED, ESCALATED, MANUAL_RECOVERY_REQUIRED; kein CANCELLED aus VERIFYING): eine lesende
   Aktion endet deshalb RESOLVED mit `credited` falsch, auch wenn der Vorfall **nicht** gelöst
   ist oder es nicht zu sagen ist. RESOLVED heißt dort „die lesende Aktion ist fertig“, nicht
   „der Vorfall ist behoben“ (der Vorfall gehört Network Intelligence). **Der Tabelle fehlt ein
   Endzustand „fertig, nicht gelöst, kein Fehlschlag“** (heal_model unverändert; QUESTION
   unten). Ein neuer Fehler hält den Router trotzdem (ESCALATED mit Hold, ohne Fehlschlag). Ein
   **abgelehnter** Aufruf einer **schreibenden** Aktion bleibt ein Fehlschlag (FAILED).
   Weil RESOLVED hier auch ohne Gutschrift vorkommt, darf ein späterer Zähler „Erfolge“ nur
   Datensätze mit `credited` wahr zählen, nie jeden RESOLVED (Review 3).

   FAILED wird bei einem unterbrochenen Datensatz MANUAL_RECOVERY_REQUIRED (VERIFYING → FAILED
   gilt nur ohne Unterbrechung). Aus PROPOSED (Beobachten, nichts ausgeführt): `cleared_by_itself`
   → CANCELLED (der Beobachtungs-Endzustand, wie `_close` der Engine; nie gutgeschrieben, kein
   Fehlschlag); `worse_without_action` → kein Zustandswechsel (PROPOSED → ESCALATED darf nur
   ADMIN), aber Hold; alles andere ändert nichts. Ein nicht endgültiges Ergebnis gibt `None`;
   ein manipuliertes oder ein anderer Ausgangszustand wird abgelehnt (`VerifyError`).
6. Unterbrochen (Neustart in VERIFYING): ohne gespeicherte Momentaufnahme davor ist das
   Urteil `unknown` und endgültig, nie wiederholt.

**DECIDED (Paket H):**

- Die fünf Klassen sind die des Modells; „von selbst behoben“ ist `resolved` + `no_write`,
  keine sechste Klasse (das Modell bleibt unverändert).
- Wartezeit 600 s und Höchstwartezeit 3600 s (Entwurf: zwei stabile Polls; die 600 s stehen
  für „mindestens zwei Polls im Takt von 60 s bis 300 s“, eine echte Stabilität über zwei Polls
  misst das Modul nicht).
- Client-Toleranz 30 %, mindestens 2 (Entwurf: Funk-Clients zurück auf ≥ 70 %); nach dem Review
  (P2-6): unter 7 Clients mehr als 1, und je Funkschnittstelle derselbe Maßstab; nach Review 2
  (NEW-1): auf 0 erst ab 3 schlechter (1 oder 2 auf 0: nicht zu sagen), je Funkschnittstelle
  nur, wenn auch die Gesamtzahl über ihre Toleranz fiel, ohne Schreiben nur Auskunft.
- Fakten davor müssen in den 300 s vor dem Start gemessen sein (nicht nur „vor dem Start“), wie
  die Momentaufnahme selbst (Review P1-1).
- Der Beginn eines fehlgeschlagenen Polls kommt aus `coordinator._failure_since` (privat, nur
  gelesen); fehlt er, ist der Ausfall nicht gemessen.
- Dienste zählen nur mit `service_instances` desselben Polls als frisch (Router mit `rc/list`:
  Dienste unbekannt).
- Früher Verlust nur für Verwaltungsweg und WAN, nur nach 120 s Dauer und nicht im
  angekündigten Ausfall der ausgeführten Aktion (Review 2, NEW-2).
- „Beide Seiten schlecht“ haben nur Verwaltungsweg und WAN (seit Review 2; vorher auch
  abhängige Router und andere Vorfälle); mit Schreiben `not_resolved`, ohne `unknown`; geprüft
  nur, wenn der Vorfall gelöst ist.
- Aus PROPOSED: `cleared_by_itself` → CANCELLED, `worse_without_action` → Hold ohne
  Zustandswechsel. Aus VERIFYING ist `cleared_by_itself` nach einem **abgelehnten Aufruf einer
  schreibenden Aktion** ein Fehlschlag (FAILED); eine **lesende** Aktion ist nie ein
  Fehlschlag (Review 2, NEW-4).
- Ein Wanduhrsprung erfasst auch eine HA-Pause zwischen den Momentaufnahmen (streng).
- Nur Vorfälle `warning`/`critical` zählen als neue Störung (`info` ist Rauschen).
- `quiet` zählt nur mit Log-Abdeckung als gemessen gelöst.
- `escalate` nur bei `new_fault`; `not_resolved` und `partial` werden erst mit der
  Höchstwartezeit endgültig.
- Jeder Wächter gilt für jede Aktion (außer dem, den die Aktion selbst ersetzt).
- Ein Neustart des Routers wird nur erkannt, wenn die Laufzeit zurückgeht (ein Router, der
  zwischen den Momentaufnahmen neu startet und danach länger läuft als vorher, bleibt
  unerkannt; bei 600–3600 s Abstand nur bei sehr kurzer Laufzeit davor möglich).
- Funk → phy ist nicht zugeordnet; `radio_aps_present` zählt alle AP-Schnittstellen des
  Routers.
- „Von selbst behoben“ verlangt bekannte Wächter wie jedes `resolved` (streng; offene Frage
  im Bericht des Pakets) und, seit dem Review, keinen Wächter, der auf beiden Seiten schlecht ist.
  Die Client-Wächter zählen dabei ohne Schreiben nicht mit (Review 2, NEW-1a).
- Beleg für die Dauer eines Verlusts ist nur der Beginn der Störung aus dem Gedächtnis, nicht
  eine Zahl fehlgeschlagener Polls (der Poll-Abstand ist anpassbar, 60–300 s). Für den
  Verwaltungsweg gilt die Dauerregel im frühen wie im endgültigen Vergleich; für WAN seit
  Review 3 (P2-1) auch im endgültigen, aber nur mit bekanntem, brauchbarem `wan_down_s` (unter
  120 s: `unknown`). Offen bleibt der Fall ohne `wan_down_s` (heute immer, der Sammler füllt
  ihn noch nicht): dort zählt ein WAN-Verlust nach der Wartezeit ohne Dauerregel.

**Offene Fragen (Review 2):**

- QUESTION: Soll der Coordinator einen Zeitpunkt „WAN weg seit“ halten, damit `wan_down_s`
  gemessen wird (früher WAN-Verlust, Dauerregel auch nach der Wartezeit)? | ja, im Paket der
  Anbindung / nein, WAN-Verlust erst nach der Wartezeit | Empfehlung: ja, im Paket der Anbindung.
- QUESTION: Braucht die Übergangstabelle einen Endzustand „fertig, nicht gelöst, kein
  Fehlschlag“ für lesende Aktionen? | neuer Zustand in heal_model / RESOLVED mit `credited`
  falsch wie jetzt | Empfehlung: RESOLVED wie jetzt, bis lesende Aktionen verdrahtet werden.
- QUESTION: Soll `cannot_tell` nach einem ausgeführten Schreiben weiter als Fehlschlag zählen
  (MANUAL_RECOVERY_REQUIRED)? | ja, sichere Seite / nein, nur Hold ohne Fehlschlag |
  Empfehlung: ja, weil nach einem Schreiben „nicht zu sagen“ einen Menschen braucht.

## 8. Playbooks A–G

Alle Playbooks arbeiten nur am **Wurzelvorfall** von Network Intelligence; ihre Leseschritte
nutzen Daten, die ohnehin gepollt werden. Kurzüberblick (Einzelheiten in 8.4):

| Playbook | Mögliche Aktion | Harte Regel |
|---|---|---|
| A `dns_recovery` | `service.restart dnsmasq` | kein Neustart, wenn die Ursache außerhalb liegt (WAN aus, Upstream gestört, Gateway nicht erreichbar, Network Intelligence nennt eine äußere Ursache), außen nicht gemessen gesund ist oder dnsmasq absichtlich aus ist |
| B `dhcp_recovery` | `service.restart dnsmasq/odhcpd` nur, wenn der Dienst nicht läuft oder in einer beobachteten Neustart-Schleife steckt, und nur für den Dienst, der DHCP vergibt | nie Leases anfassen; voller Pool (gemessen oder von Network Intelligence genannt), unbekannte Belegung bei „keine Adresse“ oder Konflikt ist eine Empfehlung |
| C `radio_recovery` | `wifi.radio_restart` (nicht verfügbar) | nie auf einem Funk mit STA- oder Mesh-Schnittstelle |
| D `interface_recovery` | keine (Empfehlung) | kein automatisches Ab- und Anschalten einer Uplink-, WAN- oder Management-Schnittstelle oder einer mit unbekannter Rolle |
| E `wan_recovery` | keine (Empfehlung) | kein pauschaler Neustart |
| F `drift_recovery` | keine (Plan mit Version, Bereichen, Prüfergebnis, manuellen Schritten) | kein automatisches Zurücksetzen; Wiederherstellen ist ein **Probelauf** |
| G `client_recovery` | keine | kein Trennen, kein Sperren, kein erzwungenes Umlenken |

**Stand heute (Paket F):** die sieben Playbooks sind als **Daten** gebaut
(`heal_playbooks.py`, Registerversion 1, jedes Playbook Version 1), dazu der Matcher und je
Playbook eine Analyse. Reine Logik: kein HA-Import, keine Uhr, **kein Router-Aufruf**, nichts
wird ausgeführt. Die Engine ruft das Modul noch nicht auf (Anbindung wie bei D über ein
eigenes Paket); wer die Beweisdaten (`Evidence`) aus Coordinator, Network Intelligence,
Netzwerkdiagnose, WiFi RF, Client-Stabilität, Configuration Manager und Topologie füllt, ist
ebenfalls Sache der Anbindung. Das Modell hat die Felder `playbook_id` und `playbook_version`.

### 8.1 Was jedes Playbook als Daten trägt

- Kennung, Version, Rollen (`gateway`, `access_point`), nötige Fähigkeiten des Core
  (`data.services`, `data.wireless`, `config.capture`, `config.diff`), Rechte (die Leserechte
  des Polls plus die ACL der Katalogaktionen, **aus dem Katalog abgeleitet**).
- **Erkennung:** die echten Vorfallarten von Network Intelligence, die passen, und ob die
  Erkennung heute da ist (`available`, `partial`, `not_available`); fehlt etwas, steht dort,
  welche Erkennung fehlt.
- **Risikoklasse:** das Maximum der Grundrisiken der Katalogaktionen, die das Playbook nennt;
  nie eine eigene, niedrigere Zahl. Nennt es keine Aktion, ist sie 0.
- Vorabprüfungen nur mit den Kennungen aus Paket E (`router_reachable`, `identity_unique`,
  `action_supported`, `permissions_present`, `no_concurrent_repair`, `maintenance_window_ok`,
  `no_critical_state`, `management_path_available`, `components_known`, `config_captured`,
  `backup_present`, `recovery_path_checked`, `approval_valid`). Die Playbooks mit möglicher
  Dienst- oder Funkaktion nennen alle außer `backup_present`, E und G nur die drei lesenden
  (`router_reachable`, `identity_unique`, `components_known`), F alle dreizehn.
- **Schritte, typisiert:** Lesen (welche Daten im Speicher, was der Schritt folgert, was er
  heute **nicht** wissen kann), Einordnen, Vorschlagen, und spätere Schritte mit dem Paket, das
  sie bringt (C2 ausführen, H prüfen, K dokumentieren, G Wiederherstellen). Alle lesenden Daten
  werden ohnehin gepollt oder berechnet; ein Schritt ruft nichts ab.
- Prüfproben (die des Katalogs plus eigene Namen), Abbruchbedingungen, Rollback (wörtlich die
  ehrliche Aussage des Katalogs), Eskalation, Nie-Regeln.
- Vorschlagbar ist **nur `service.restart`** (A: nur `dnsmasq`; B: `dnsmasq` oder `odhcpd`),
  über `heal_catalog.validate` gebaut und mit dem eigenen Konstanten-Wert des Playbooks als
  Parameter, nie mit einem Text vom Router. C, D und F nennen ihre Katalogaktion nur als
  **modelliert**; sie schlagen sie nie vor. E und G nennen keine Aktion.

Die Registerprüfung läuft beim Import: unbekannte Katalogaktion, unbekannte
Vorabprüfung, unbekannte Vorfallart, eine Vorfallart in zwei Playbooks, eine Aktion zugleich
vorgeschlagen und verboten oder ein Code ohne deutschen Text – dann lädt das Modul nicht.
Jede Vorfallart von Network Intelligence gehört **genau einem** Playbook oder hat einen Grund
für „kein Playbook“.

### 8.2 Matcher (`match`)

Ein Vorfall ergibt **höchstens ein** Playbook, deterministisch; die erste Regel, die greift,
gilt:

1. unbekannte Vorfallart → kein Playbook;
2. kein Wurzelvorfall (`is_root` False) → kein Playbook (`not_root_incident`); unbekannt
   (`None`) → kein Playbook (`root_unknown`);
3. **nur zeitliche Nähe** (`temporal_only` True) → kein Playbook. Ist außer der Verbindung zur
   Wurzel (`correlation`) **keine** Quellfamilie beobachtet (auch: gar keine), gilt
   `temporal_only` als True, **gleich welcher Wert übergeben wurde** (Review PR #79: ein
   übergebenes False macht eine reine Zeitnähe nicht zum Beweis);
4. Vorfall der ganzen Flotte → kein Playbook;
5. Vorfallart ohne Playbook → ihr Grund (Tabelle unten); `system_service_restart` geht nach
   dem Dienst: `dnsmasq` → A, `odhcpd` → B, `hostapd`/`wpad` → C, `network` oder keiner →
   `service_not_covered`;
6. bekannte Rolle passt nicht, oder eine nötige Fähigkeit fehlt (False; unbekannt zählt nicht
   als fehlend) → **nicht unterstützt** mit Grund (`role_not_supported`,
   `capability_missing`); die Schritte laufen dann nicht. Geprüft wird das Playbook der
   Vorfallart, **bevor** F es überlagern kann;
7. **Drift-Überlagerung** (entschieden vom Koordinator, Review PR #79): F ersetzt das Playbook
   der Vorfallart nur, wenn (a) ein **Vergleich** (nicht nur die Zeit) eine Änderung in einem
   Bereich belegt, den der Vorfall berührt, (b) die **Zeit der Änderung bekannt** ist und
   **vor dem Beginn des Vorfalls** liegt (`ConfigFact.changed_at` < `IncidentInput.started_at`,
   beide als Zeitstempel übergeben, keine Uhr im Modul), (c) F auf diesem Router passt und
   (d) das ursprüngliche Playbook **keinen Hinweis** auf eine Ursache außerhalb gesehen hat
   (`outside_signal`, siehe 8.3; zweite Review-Runde, entschieden vom Koordinator: nicht nur
   ein gemessenes True sperrt, sondern jeder Hinweis). Das prüft schon `match` (entschieden,
   dritte Runde: `match` und `assess` geben dasselbe Ergebnis, `assess` übernimmt das von
   `match` unverändert): sieht das ursprüngliche Playbook einen Hinweis, behält es den Fall,
   sein Befund samt Wert bleibt, die Änderung ist nur ein Hinweis. Schon `match` nennt den
   Grund, und der Befund trägt denselben (dritte Review-Runde): `drift_hint_outside_measured`,
   wenn das Playbook die Ursache außerhalb gemessen hat (True), sonst
   `drift_hint_outside_signal` (etwa WAN aus **und** lokaler Resolver scheitert: A sagt None,
   F übernimmt nicht); Empfehlung `rec_review_diff`. Ist
   die Zeit unbekannt oder liegt sie nicht davor, bleibt das ursprüngliche Playbook, die
   Änderung ist nur ein **Hinweis** (`drift_hint`, `rec_review_diff`).

| Vorfallart ohne Playbook | Grund |
|---|---|
| `system_cpu_high`, `system_ram_high`, `system_conntrack_jump`, `lan_port_load` | `load_not_repairable` |
| `system_clock_skew` | `clock_not_covered` |
| `system_reboot`, `wan_ip_changed`, `wan_gateway_changed`, `dns_server_changed`, `lan_lldp_change` | `event_not_a_fault` |
| `router_unreachable`, `lan_unreachable` | `router_unreachable_no_data` |
| `wifi_weak_clients`, `wifi_channel_busy` | `coverage_not_a_fault` |
| `wifi_auth_wave` | `security_domain` (Security Center) |

### 8.3 Ergebnis (`assess`, `PlaybookFinding`)

`assess(incident, evidence)` gibt Matcher-Ergebnis und, wenn ein Playbook passt, seinen Befund:
eingeordnete Ursache, Schritte mit Ergebnis (`known`, `unknown`, `not_in_release`, `not_run`),
Empfehlungs-Codes, was das System **nicht** tut (immer auch „diese Version führt nichts aus“),
Gründe, ein Vorschlag oder „nur Empfehlung“, zurückgehaltene Katalogaktionen mit Grund, bei F
der Plan. Status: `proposal`, `recommendation_only`, `nothing_to_repair`, `unsupported`.

Der Befund füllt `heal_policy.IncidentFacts`, auch **`cause_outside_router`** (True, False
oder None). Die Quellfamilie `correlation` zählt dabei nicht als Beweis.

**Wo der Fehler liegt – Erlaubnisliste (Review PR #79).** Jedes Playbook leitet seinen Wert
aus den Beweisen ab; danach gleicht `_settle` ihn mit der Ursache ab, die Network Intelligence
nennt: eine Ursache aus `OUTSIDE_CAUSES` des Playbooks ergibt True; **False** bleibt nur, wenn
**keine** Ursache genannt ist oder eine aus der festen Liste `INSIDE_CAUSES`; jede andere
genannte Ursache (von der Wurzel geerbt, am Client, in der Konfiguration) macht aus False ein
None. Die Liste ist im Test festgeschrieben:

| Playbook | `INSIDE_CAUSES` (False erlaubt) | `OUTSIDE_CAUSES` (ergibt True) |
|---|---|---|
| A | – (nur ohne Ursache) | `uplink_down`, `lan_unreachable`, `router_unreachable`, `wan_down` |
| B | `dhcp_server` | die drei Upstream-Ursachen, die Client-Ursachen (`client_side`, `client_driver`, `client_power_save`, `psk_wrong`, `sae_mismatch`, `wrong_network`, `static_ip`, `mac_filter`), `ip_conflict` |
| C | `radio_restart` | `interference`, `power_supply` |
| D, E | – (D und E sagen nie False) | – |
| F | `dhcp_server`, `radio_restart`, `vlan`, `uplink_config` | – |
| G | – (nur ohne Ursache) | die Client-Ursachen |

`dns_resolution` (aus dnsmasq-Logzeilen, nur Hypothese) steht bei A nicht auf der Liste
(entschieden: eine Logzeile ist kein Beleg für „auf diesem Router“).

**Kein False neben einem Hinweis nach außen (zweite und dritte Review-Runde).**
`outside_signals(playbook, incident, evidence)` sammelt jeden genannten oder gemessenen
Hinweis, dass der Fehler außerhalb liegen kann; ein Hinweis ist kein Urteil (äußerer und
innerer Hinweis zusammen ergeben None). `_settle` macht aus False ein None, sobald ein Hinweis
da ist; so steht `cause_outside_router` False bei **keinem** der sieben Playbooks neben einem
Hinweis. Die Hinweise sind **einmal** als gemeinsame Menge festgelegt
(`SHARED_OUTSIDE_SIGNALS`, entschieden vom Koordinator), die **jedes** Playbook prüft; ein
Playbook darf einen gemeinsamen Hinweis nur über einen benannten Eintrag in
`SIGNAL_EXCEPTIONS` übergehen – heute gibt es keinen. F nimmt die Ausnahmen des Playbooks,
das es ersetzt, nicht einen eigenen Eintrag:

| Hinweis | Feld |
|---|---|
| `sig_wan_down` | `Evidence.wan_up` False |
| `sig_wan_link_down` | `WanFact.link_up` False |
| `sig_wan_interface_down` | `WanFact.interface_up` False |
| `sig_wan_no_address` | `WanFact.has_address` False |
| `sig_upstream_router_down` | `InterfaceFact.upstream_router_down` True |
| `sig_uplink_port_down` | `InterfaceFact.role` `uplink` und `link_up` False |
| `sig_chain_stage_not_healthy` | Stufe Gateway, WAN oder Internet `failed` oder `degraded` |
| `sig_upstream_resolver_failing` | `DnsFact.upstream_ok` False |

Dazu je Playbook (`SPECIFIC_OUTSIDE_SIGNALS`): eine genannte Ursache aus `OUTSIDE_CAUSES`;
A `sig_dns_log_hint` (`DnsFact.log_hint` True); B `sig_address_conflict` (Vorfall
`dhcp_conflict`); C `sig_interference` (gemessen); F nimmt die Hinweise des Playbooks der
Vorfallart. **`log_hint`** sind die dnsmasq-Zeilen „no servers“ und „query limit“
(`net_rules`: Ursache `dns_resolution`, nur Hypothese): „keine vorgelagerten Server“ kann
der Upstream oder die Konfiguration sein, „Anfragegrenze“ Last; ein Beleg für einen Fehler
**auf** dem Router ist keins davon, also gilt es als unklar (None, kein Vorschlag;
entschieden vom Koordinator, strenge Lesart). Bewusst **keine** Hinweise für A und B
(entschieden): Interferenz am Funk, die Client-Auffälligkeit `dhcp_dns_anomaly` (sie zeigt
eher auf DHCP/DNS des Routers) und die dnsmasq-Zeilen bei B (sie betreffen DNS, nicht DHCP).

**Gespeicherte Änderung des Dienstes (dritte Runde, entschieden vom Koordinator).** Belegt
ein Vergleich eine Änderung in einem Bereich des Dienstes (dnsmasq: `dns`, `dhcp`,
`services`; odhcpd: `dhcp`, `services`), gleich ob ihre Zeit bekannt ist oder danach liegt,
schlägt A oder B keinen Neustart vor (`drift_in_service_area`,
`wont_restart_unreviewed_change`, `rec_review_diff`): ein Neustart würde die gespeicherte,
nicht geprüfte Änderung übernehmen. Der Befund trägt `service_config_unapplied` als
unbekannt, und `to_decision_input` gibt in diesem Fall nie `service_config_unapplied=False`
weiter, auch wenn der Kontext False sagt.

`to_decision_input`
macht aus einem Vorschlag den `DecisionInput` der Richtlinie; Fakten, die das Playbook
gelesen hat, ergänzen den `RiskContext` nur dort, wo er nichts weiß – widersprechen sie
ihm, wird das Feld unbekannt. Ein Befund ohne Vorschlag ergibt **keinen** `DecisionInput`.
Das Playbook gewährt nie etwas; es entscheidet die Richtlinie (`heal_policy.gate`).

Ein Vorschlag entsteht nur, wenn **alles** stimmt: der Dienst ist eingeschaltet
(`rc list`), er läuft nicht oder steckt in einer **beobachteten** Neustart-Schleife;
`cause_outside_router` ist False; `temporal_only` ist False **und** mindestens eine Familie
außer `correlation` ist beobachtet; die Fähigkeit `data.services` des Routers ist
**ausdrücklich True** (unbekannt: der Treffer bleibt, aber nur Empfehlung,
`wont_restart_capability_unknown`; entschieden vom Koordinator); der Dienst ist bei B der, der
auf diesem Router DHCP vergibt; der Katalog führt die Aktion als bereit. Sonst: nur Empfehlung.

**Neustart-Zähler allein (entschieden vom Koordinator).** `restarts_24h` ist nur zusammen mit
einer beobachteten Schleife (`crash_loop`) oder einem nicht laufenden Dienst ein Fehler-Fakt.
Ein laufender Dienst ohne Schleife mit mindestens `RESTARTS_UNCLEAR` = 2 Neustarts in 24 h ist
„unklar“ (`faulty` None, höchstens Empfehlung); mit weniger gilt er als gesund.

Deutsche Texte stehen als feste Tabelle im Modul (`TEXT_DE`, `strings.json` gehört anderen
Paketen); kein Text setzt Werte ein, Router-Texte erscheinen nie darin.

### 8.4 Die Playbooks

**A `dns_recovery`**

| | |
|---|---|
| Erkennung heute | **teilweise**: `system_service_restart` mit Dienst `dnsmasq` (procd meldet `running=false`, typisch nach einer Neustart-Schleife; ein mit dem Init-Skript gestoppter Dienst verschwindet aus `service list` und wird nicht gemeldet). Seit C2-I kommen Kette, WAN und `temporal_only` aus dem Betrieb, und die Meldung des Routers gilt als bestätigte Ursache; freigabefähig wird der Vorschlag an einem Access Point, am Gateway mit Pool nicht (18.9). Es fehlt eine Prüfung „DNS-Auflösung scheitert bei funktionierender IP-Verbindung“ (`dns_resolution_probe`); die dnsmasq-Zeilen „keine Server“ und „Anfragegrenze“ sind nur Ereignisse, kein Vorfall |
| Rollen, Fähigkeit | Gateway, Access Point; `data.services` |
| Schritte | Dienstzustand (Poll `rc list`/`service list`; nicht bekannt: warum er stoppte) · lokaler Resolver (Probe der Diagnose von HA aus; keine Prüfung auf dem Router) · Upstream (Diagnosekette, WAN) · Konfiguration und Logs (Ereignisse, Configuration Manager; nicht bekannt: ob gespeicherte und laufende Konfiguration abweichen) · betroffene Clients · Vorschlag · kontrollierter Neustart (C2) · DNS erneut prüfen (H) · dokumentieren (K) |
| Darf vorschlagen | `service.restart` mit `dnsmasq`, nur mit Freigabe (Risiko 2) |
| Ursache außerhalb | **True**, wenn nur äußere Hinweise da sind (WAN dieses Routers aus; Stufe Gateway, WAN oder Internet der Kette gescheitert; lokaler Resolver antwortet, der vorgelagerte nicht) oder Network Intelligence `wan_down` oder einen verlorenen Upstream nennt (`uplink_down`, `lan_unreachable`, `router_unreachable`); **False**, wenn nur innere Hinweise da sind (dnsmasq an, aber aus oder in einer Schleife; lokal scheitert, vorgelagert antwortet), keine Ursache genannt ist **und** außen **gemessen** gesund ist: der vorgelagerte Resolver oder die Internet-Stufe antwortet, keine Stufe Gateway/WAN/Internet ist gescheitert **oder „degraded“**, das WAN ist nicht aus. Ein WAN, das nur „oben“ ist, ist keine Messung; sonst **None** |
| Nie | kein Neustart, wenn die Ursache klar außerhalb liegt (`cause_outside_router` True – die Richtlinie sagt dann ohnehin Not Safe); kein Neustart eines absichtlich abgeschalteten dnsmasq (dann „nichts zu reparieren“); nie ein Router-Neustart |
| Abbruch | Ursache außerhalb, Dienst absichtlich aus, Konfiguration nicht übernommen, Router unerreichbar, laufende Reparatur, Vorfall erledigt, neuer Wurzelvorfall, Zustand seit Freigabe geändert |
| Eskalation | Neustart hilft nicht → Administrator, kein zweiter Versuch ohne Bestätigung; Ursache bleibt unklar → von Hand; Schutzschalter offen → nur Administrator |

**B `dhcp_recovery`**

| | |
|---|---|
| Erkennung heute | **teilweise**: `dhcp_pool_full`, `dhcp_conflict`, `wifi_no_ip`, `wifi_dhcp_after_connect`, `system_service_restart` mit `odhcpd`. Es fehlt eine Rate fehlgeschlagener Lease-Vorgänge je Router (`failed_lease_rate`; heute nur je Client). Ein dnsmasq-Neustart-Vorfall geht an A |
| Rollen, Fähigkeit | Gateway, Access Point; `data.services` |
| Schritte | Dienstzustand · Belegung des Adressbereichs (Poll `dhcp_pools`) · Logs und Vorfall · VLAN-Zuordnung (nicht bekannt: in welchem VLAN ein Client landet) · Konfigurationsänderungen · Vorschlag · Neustart nach Freigabe (C2) · Funktion belegen (H) |
| Darf vorschlagen | `service.restart` mit `dnsmasq` oder `odhcpd` – **nur für den Dienst, der auf diesem Router wirklich DHCP vergibt**; ist das unbekannt oder vergeben beide, nur Empfehlung |
| Ursache außerhalb | **True** bei Ursache am Client (siehe Tabelle in 8.3), verlorenem Upstream oder Adresskonflikt; **False**, wenn der vergebende Dienst an, aber aus oder in einer Schleife ist und keine Ursache außer `dhcp_server` genannt ist; jede andere genannte Ursache (etwa `vlan`, `uplink_config`, `ap_full`) → **None**; sonst **None** |
| Nie | nie Leases löschen (es gibt keine solche Aktion, `dhcp.*` steht nicht im Katalog); voller Adressbereich → nur Empfehlung: Vorfall `dhcp_pool_full`, **von Network Intelligence genannte Ursache `pool_exhausted`** (gleich welche Belegung gemessen ist) oder Belegung ≥ 90 % (`POOL_FULL_PCT`, genau 90 % ist voll); bei `wifi_no_ip` und `wifi_dhcp_after_connect` mit **unbekannter** Belegung kein Neustart (`pool_usage_unknown`, nur Empfehlung); kein Neustart bei unbekanntem Dienst; kein Neustart eines absichtlich abgeschalteten Dienstes |
| Abbruch | Adressbereich voll, Dienst absichtlich aus, Dienst unbekannt, Konfiguration nicht übernommen, sowie die allgemeinen Abbrüche wie bei A |
| Eskalation | Neustart hilft nicht → Administrator; voller Adressbereich → Konfiguration durch den Administrator; Schutzschalter offen → nur Administrator |

**C `radio_recovery`**

| | |
|---|---|
| Erkennung heute | **teilweise**: `wifi_mass_disconnect`, `wifi_radio_change`, `system_service_restart` mit `hostapd` oder `wpad`. Es fehlt ein Vorfall „Funk fällt wiederholt aus“ (`radio_failure_counter`) |
| Rollen, Fähigkeit | Gateway, Access Point; `data.wireless` |
| Schritte | Funkzustand · hostapd-Ereignisse (nicht bekannt: Zustand im Treiber) · Funkwerte aus WiFi RF (ohne RF-Modul keine) · betroffene Clients · Uplink und Router (STA-Schnittstellen, Topologie) · Vorschlag · Auswirkung auf Clients · Prüfung (H) |
| Darf vorschlagen | **nichts**. `wifi.radio_restart` ist heute im Katalog gesperrt (`call_unverified_on_fleet`); den Satz „im Katalog gesperrt“ sagt nur die Nicht-Tun-Zeile `wont_restart_radio_disabled`, und nur solange der Katalog die Aktion nicht als bereit führt (aus dem Katalogstatus abgeleitet). Die Empfehlung „von Hand nach Freigabe neu starten“ kommt **nur**, wenn Uplink, Abhängige und Management-Weg als „nein“ bekannt sind und der Funk benannt ist. Liegt der Management-Weg darüber oder ist er unbekannt, sagt der Befund genau das (`rec_radio_carries_mgmt_path`, `rec_radio_mgmt_path_unknown`); ist der Funk nicht benannt, „erst feststellen, welcher Funk“ (`rec_identify_radio`) |
| Ursache außerhalb | **True** bei Interferenz oder Stromversorgung (genannt oder gemessen); **False**, wenn ein Funk- oder hostapd-Neustart die genannte Ursache ist (oder der hostapd/wpad-Dienst des Vorfalls aus oder in einer Schleife ist) und keine andere Ursache genannt ist; sonst **None** |
| Nie | nie ein automatischer Funk-Neustart auf einem WLAN-Uplink; nie, wenn andere Router daran hängen oder der Weg von HA darüber läuft; nie `wpad`. Jeder dieser drei Fakten sperrt **für sich**, auch unbekannt; ein unbekannter Fakt wird als unbekannt genannt („unbekannt, ob …“), nie als Tatsache. Diese Regeln stehen **vor** dem Katalogstatus: sie gelten auch an dem Tag, an dem der Katalog die Aktion freigibt (Test mit gepatchtem Katalog). Ein Kanalwechsel ohne Wiederholung ist „nichts zu reparieren“ |
| Abbruch | WLAN-Uplink, abhängige Router, Management-Weg, sowie die allgemeinen Abbrüche |
| Eskalation | wiederkehrende Ausfälle → von Hand; Schutzschalter offen → nur Administrator |

**D `interface_recovery`**

| | |
|---|---|
| Erkennung heute | **teilweise**: `lan_uplink_down`, `lan_port_flap`, `lan_port_errors`, `lan_port_speed_drop`. Es fehlt ein Vorfall für eine logische Schnittstelle, die unerwartet ausfällt (`logical_interface_down`) |
| Rollen, Fähigkeit | Gateway, Access Point; keine besondere Fähigkeit |
| Schritte | physische Verbindung (nicht unterscheidbar: Kabel oder Gegenstelle) · Fehlerzähler · VLAN-Konfiguration (nicht bekannt: VLAN am Switch) · Uplink-Abhängigkeiten · Ursache eingrenzen · Vorschlag |
| Darf vorschlagen | **nichts**, nur Empfehlung. `interface.cycle` ist modelliert (Risiko 3, im Katalog `recommendation_only_no_acl`) |
| Ursache außerhalb | **True** nur, wenn der vorgelagerte Router als ausgefallen bekannt ist; sonst **None** (am Port lässt sich Kabel und Gegenstelle nicht unterscheiden, False wird nie behauptet) |
| Nie | nie automatisches Ab- und Anschalten einer Uplink-, WAN- oder Management-Schnittstelle; nur eine bekannte LAN-seitige Rolle (`lan`, `other`) kann ein Rand-Port sein: Rolle `uplink`, `management`, `wan` **oder unbekannt** ist kritisch, ebenso ein Management-Weg oder Abhängige, die nicht als „nein“ bekannt sind. Sicher kritisch → `wont_cycle_uplink_or_mgmt`; nur unbekannt → `wont_cycle_role_unknown` („unbekannt, ob …“); nie eine automatische Schnittstellenänderung überhaupt |
| Abbruch | Uplink- oder Management-Schnittstelle, vorgelagerter Router aus, sowie die allgemeinen Abbrüche |
| Eskalation | Kabel und Gegenstelle prüft ein Mensch; Schutzschalter offen → nur Administrator |

**E `wan_recovery`**

| | |
|---|---|
| Erkennung heute | **vorhanden**: `wan_down`, `wan_unstable` |
| Rollen, Fähigkeit | nur Gateway (auf einem Access Point: nicht unterstützt) |
| Schritte | Router und Schnittstellen (Poll WAN, Ports) · Gateway (Diagnosekette; kein Ping vom Router aus) · externe Erreichbarkeit · DNS getrennt · WAN-Zustand und Logs (nicht bekannt: Zustand beim Anbieter) · Anbieter oder lokal · Vorschlag |
| Darf vorschlagen | **nichts**, nur Empfehlung |
| Ursache außerhalb | **True** (Störung beim Anbieter): WAN-Schnittstelle oben **mit Adresse**, aber Gateway- oder Internet-Stufe gescheitert → „am Router ist nichts zu reparieren“; **nie False** (Review PR #79): Leitung oben, Schnittstelle unten, keine Adresse sieht auch bei einer PPPoE-/DHCP-Störung beim Anbieter so aus (`wan_interface_down`, Empfehlung WAN-Einstellungen prüfen); Kabel, Modem, fehlende Adresse → **None** (vom Router aus nicht vom Anbieter zu unterscheiden) |
| Nie | nie ein pauschaler Router-Neustart als Standardantwort (`router.reboot` ist ausdrücklich ausgeschlossen) |
| Abbruch | Störung beim Anbieter, sowie die allgemeinen Abbrüche |
| Eskalation | Anbieter-Störung → Anbieter kontaktieren; lokale WAN-Störung → von Hand |

**F `drift_recovery`**

| | |
|---|---|
| Erkennung heute | **nicht vorhanden**: Network Intelligence meldet keine Konfigurationsabweichung als Vorfall (`drift_incident`). F greift als **Überlagerung** (Regeln in 8.2, Punkt 7): ein Vergleich des Configuration Managers belegt eine Änderung im Bereich des Vorfalls (DHCP, DNS, WLAN, VLAN, Schnittstelle, Routing, Dienste), ihre Zeit ist bekannt und liegt vor dem Vorfall, und das ursprüngliche Playbook hat **keinen Hinweis** auf eine Ursache außerhalb gesehen (nicht nur: nichts gemessen; 8.2 Punkt 7, Hinweise in 8.3). Nur zeitliche Nähe einer Änderung genügt nicht; unbekannte Zeit → nur Hinweis |
| Rollen, Fähigkeit | Gateway, Access Point; `config.capture`, `config.diff` |
| Schritte | letzte bekannte Version · Vergleich · relevante Änderungen · Auswirkung · Kompatibilität der Wiederherstellung (Probelauf; es gibt keinen Ausführer) · Rücksetz-Plan · Freigabe (C2) · gesicherte Wiederherstellung (im Register `deferred_to` „G“; Paket G bringt keinen Ausführer, der Schritt bleibt aufgeschoben, offene Frage in Abschnitt 16) · Prüfung (H) |
| Darf vorschlagen | **nichts**. Ergebnis ist ein Plan: Version, relevante und kritische Bereiche, Risiko der Änderung, Prüfergebnis, Sicherung vorhanden, manuelle Schritte (Vergleich prüfen, Probelauf, ausdrückliche Freigabe, von Hand wiederherstellen, danach prüfen); der Plan führt nie aus und verlangt immer eine ausdrückliche Freigabe (eine andere Einstellung lehnt der Typ ab). Seit Paket G füllt `heal_config_link` die Fakten (Abschnitt 7.2): die Sicherung des Plans ist das neueste wiederherstellbare Archiv mit dem alten Inhalt, der Plan nennt alle geänderten Bereiche (`changed_areas`), sagt `restore_executable: false` und prüft jedes Feld bei jeder Änderung neu (`invalid_plan`, `restore_not_executable`) |
| Ursache außerhalb | **False** nur, wenn ein Vergleich eine Änderung im Bereich belegt **und** die genannte Ursache auf einen Bereich zeigt, der sich wirklich geändert hat (`DRIFT_CAUSE_AREAS`: `dhcp_server` → DHCP, `radio_restart` → WLAN, `vlan` → VLAN, `uplink_config` → Schnittstelle oder WLAN); ohne genannte Ursache, bei einer anderen Ursache und für Vorfälle von D und E (`wan_down`, Ports) nie: **None**. Sieht das ursprüngliche Playbook einen Hinweis nach außen, greift F gar nicht (8.2) |
| Nie | nie eine automatische Wiederherstellung (`config.restore` ist Probelauf, gesperrt); nie eine automatische Rücksetzung kritischer Konfiguration (VLAN, Schnittstelle, Management-IP, Firewall, Routing, SSH, oder Änderungsrisiko hoch/kritisch) |
| Abbruch | Sicherung passt nicht, keine Sicherung, kritischer Bereich, sowie die allgemeinen Abbrüche |
| Eskalation | Wiederherstellen nur von Hand durch den Administrator; Abweichung bestätigen oder von Hand zurücksetzen |

**G `client_recovery`**

| | |
|---|---|
| Erkennung heute | **vorhanden**: `wifi_reconnect_storm`, `wifi_auth_failures`, `wifi_band_flapping`, `wifi_roam_flapping` |
| Rollen, Fähigkeit | Gateway, Access Point; `data.wireless` |
| Schritte | Stabilitätsverlauf (Client-Stabilität) · Signal · Roaming · Roaming-Einstellungen (passen sie zu den anderen Routern, [wifi-roaming.md](wifi-roaming.md); einziger Schritt, den die Laufzeit heute füllt) · Verfügbarkeit des AP · DHCP-/DNS-Auffälligkeiten (nicht bekannt: Zustand im Gerät) · einordnen · Empfehlungen |
| Darf vorschlagen | **nichts**, nur Empfehlung (Abdeckung, Roaming-Schwellen, Roaming-Einstellungen angleichen, AP prüfen, Client prüfen, A/B für DHCP und DNS) |
| Ursache außerhalb | **True** bei Ursache am Client (Treiber, Energiesparen, falsches Passwort, SAE, falsches Netz, feste Adresse, MAC-Filter); **False**, wenn der AP des Clients nicht verfügbar war und keine Ursache genannt ist; voller AP (`ap_full`), schwaches Signal, Roaming, Steering → **None** |
| Nie | nie Deauthentifizierung, Sperre oder erzwungenes Roaming; der Katalog hat keine Client-Aktion (`client.*` steht auf der Nie-Liste) |
| Abbruch | Client nicht mehr da |
| Eskalation | bleibt das Muster, prüft ein Mensch den Client |

### 8.5 Flotte

- Sechs arbeitende Router und ein abgeschalteter Eintrag; drei Access Points hängen hinter
  einem Access Point. Für C und D heißt das: ein Funk oder Port, dessen Abhängige oder
  Management-Weg nicht als „nein“ bekannt sind, gilt als kritisch.
- Zwei Repeater eines anderen Herstellers: Fehlt eine Fähigkeit (`data.services`,
  `data.wireless`, `config.*` als False), ist das Playbook **nicht unterstützt** mit Grund
  `capability_missing`; es wird nie angenommen, dass OpenWrt-Dienste da sind. E passt dort
  schon wegen der Rolle nicht.
- Auf dem kleinsten Access Point sind dnsmasq und odhcpd **absichtlich aus** (`rc list`):
  „läuft nicht“ ist dort der Sollzustand, keine Störung und nie ein Neustart-Kandidat (A und B
  melden „nichts zu reparieren“, genau diesen einen Status – auch wenn die Liste der
  vergebenden Dienste leer oder unbekannt ist: dann zählen beide Dienste als Kandidaten, und
  sind beide absichtlich aus, ist nichts zu reparieren).

## 9. Entscheidung und Konfidenz

Code: `heal_policy.py` (Paket D). Eingaben sind eingefrorene Fakten, **keine Zeit und kein
Router-Aufruf**: `DecisionInput` (Aktion, Parameter, `IncidentFacts`, `RiskContext`, Zahl der
fehlgeschlagenen oder unbekannten Versuche in 24 h, Konfigurationsänderung im selben Bereich in
24 h). Jedes Feld von `RiskContext` und `IncidentFacts` darf `None` sein, ebenso die Zahl der
früheren Versuche – das heißt „unbekannt“ und wird nie als „harmlos“ gelesen (Review PR #77:
kein `or 0`, kein Wahrheitswert-Test auf einem Eingabefakt). `DecisionInput` nimmt nur genau
`IncidentFacts` und `RiskContext` (keine Unterklassen) und hält die Parameter als eingefrorene
Kopie, deren Werte genau einmal gelesen wurden.

### 9.1 Risiko nach Kontext (`classify_risk`)

Ausgang ist das Grundrisiko des Katalogs (Abschnitt 7). Regeln **heben nur an**, keine senkt:

| Regel (Code) | gilt für | Wirkung |
|---|---|---|
| `role_unknown` | schreibende Aktion, Rolle des Routers unbekannt | HOCH |
| `identity_not_confirmed` | schreibende Aktion, Identität nicht bestätigt | HOCH |
| `open_security_finding` | schreibende Aktion, offene Erkennung des Security Centers | HOCH |
| `in_maintenance_window` | schreibende Aktion im Wartungsfenster | mindestens MITTEL |
| `service_disabled_on_purpose` | Dienst-Neustart eines absichtlich abgeschalteten Dienstes (er würde einen zweiten DHCP-/DNS-Server starten) | HOCH |
| `service_config_unapplied` | Dienst-Neustart, während die gespeicherte Konfiguration des Dienstes von der laufenden abweicht (`service_config_unapplied is True`): der Neustart würde diese Änderung in Kraft setzen; richtiger Weg ist das Drift-Playbook | HOCH |
| `service_serves_other_routers` | Dienst-Neustart auf einem Router, dessen DNS/DHCP andere Router bedient (`service_dependant_routers > 0`) | mindestens MITTEL (eigener Regelcode für die Freigabe) |
| `target_on_management_path` | Funk oder Schnittstelle auf HAs Weg zum Router; **jeder** Router-Neustart | HOCH |
| `wireless_uplink_radio` | Funk mit STA- oder Mesh-Schnittstelle | HOCH |
| `uplink_for_other_routers` | Neustart eines Routers, hinter dem andere hängen; Funk/Schnittstelle, die deren Uplink trägt | HOCH |
| `clients_affected` | Unterbrechung mit Clients am Router (Funk: am Funk) | mindestens MITTEL |
| `context_missing` | ein Fakt aus `needs_facts` der Aktion ist unbekannt | HOCH, **nicht bewertet** |

Für `service.restart` sind seit dem Review von PR #77 zusätzlich nötig: `service_enabled`,
`service_config_unapplied`, `clients_on_router`, `dependants` (hinter dem Router hängende
Router), `service_dependant_routers` und `service_dependant_clients` (Router und Clients, die
DNS/DHCP dieses Routers nutzen); fehlt einer, ist das Risiko HOCH und nicht bewertet. Einzige
Ausnahme seit C2-I: ein unbekanntes `service_config_unapplied` zählt bei `service.restart` nicht
als fehlend (`CONFIRMED_AT_APPROVAL`, Pflicht-Häkchen bei der Freigabe, 18.9). Die Rolle
ist für jede schreibende Aktion nötig. `classify_risk` nimmt nur eine echte `ValidatedAction`
und genau `RiskContext`, sonst `PolicyError`.

Beispiele aus der Form dieser Flotte (ein Gateway, mehrere APs; drei APs hängen hinter einem
AP; ein kleiner AP hat dnsmasq und odhcpd absichtlich aus):

- `wifi.radio_restart` (Grundrisiko 2) auf dem AP, hinter dem drei APs hängen: läuft deren
  Uplink über diesen Funk (`target_carries_dependants`), greift `uplink_for_other_routers` →
  HOCH; mit Mesh- oder STA-Schnittstelle zusätzlich `wireless_uplink_radio`. Derselbe Neustart
  an einem AP am Ende der Kette, ohne Uplink und ohne Management-Weg, bleibt 2. Das Ergebnis
  ist heute in beiden Fällen **Unsupported** (`action_disabled`, die Aktion ist gesperrt);
  die Not-Safe-Gründe stehen trotzdem in `hits` und würden auch nach einer Freischaltung
  sperren.
- `service.restart dnsmasq` (Grundrisiko 2) auf dem Gateway, dessen DNS/DHCP fünf Router und
  ihre Clients nutzen → bleibt 2 (Freigabe; **DECIDED** vom Auftraggeber: nicht höher), aber
  mit dem Regelcode `service_serves_other_routers`, und die Freigabe zeigt Zahl der Router und
  Clients (`impact`, siehe 9.3). Derselbe Neustart auf einem AP ohne abhängige Router hat
  diesen Code nicht und eine kleinere Auswirkung; das Risiko sinkt nie unter 2. Auf dem kleinen
  AP, auf dem dnsmasq absichtlich aus ist → `service_disabled_on_purpose` → HOCH, **Not Safe**:
  „läuft nicht“ ist dort der Sollzustand.

### 9.2 Konfidenzwert (`score`)

Ganze Punkte von 0 bis 100 (`ScoreBreakdown.unit` = Punkte/100 für `Decision.score`). Jeder
Beitrag steht mit Code und Grund in `contributions`; ihre Summe ist immer `total` (die
Begrenzung ist eine eigene Zeile).

| Faktor (Code) | Punkte |
|---|---|
| `cause_level` | confirmed 40 · likely 30 · possible 15 · unknown/fehlt 0 |
| `cause_status` | bestätigte Ursache +10, Hypothese 0 |
| `incident_confidence` | 10 × Konfidenz des Vorfalls (0–1), kaufmännisch gerundet; fehlt: 0 |
| `source_families` | 0 Familien 0 · 1 Familie 5 · 2 und mehr 10 |
| `target_fact` | direkter Zustand des Ziels 30 · nur Log-Hinweis 10 · keiner 0 |
| `prior_attempts` | −25 je fehlgeschlagenem oder offenem Versuch desselben Schlüssels in 24 h; **Verlauf unbekannt** (`None`): −25 (`prior_attempts_unknown`) und eine schreibende Aktion ist gesperrt (`history_unknown`) |
| `config_change` | −20 bei einer Konfigurationsänderung im selben Bereich in 24 h **oder wenn unbekannt** |
| `severity` | Schwere `info` −10, **unbekannt** (`None`, `severity_unknown`) ebenfalls −10, sonst 0 |
| `clamp` | was nötig ist, damit die Summe in 0..100 bleibt |

Schwelle für eine schreibende Aktion: **60** (`PolicyLimits.score_min`, nur strenger
einstellbar: 60–100). Ein bestätigter Wurzelvorfall (Konfidenz 1,0, Schwere nicht `info`,
keine Konfigurationsänderung) mit direktem Zielzustand und zwei Quellenfamilien liegt bei
40+10+10+10+30 = 100; derselbe Vorfall mit einem gescheiterten
Versuch in 24 h bei 75, mit zweien bei 50 (unter der Schwelle).

### 9.3 Die fünf Ergebnisse (`decide`)

`decide()` sammelt **jede** Regel, die greift (`hits` mit Code, Ergebnis, sperrend ja/nein,
Einzelheiten ohne Adressen), und nimmt das erste Ergebnis in dieser Reihenfolge:

1. **Unsupported**: Kennung nicht im Katalog oder `never_*`, Parameter abgelehnt, Aktion
   gesperrt (`action_disabled` mit ihrem Grund), schreibende Aktion für einen Folgevorfall
   (`not_root_incident`, repariert wird nur der Wurzelvorfall), Diagnose aus
   (`diagnostics_off`).
2. **Not Safe** (nur schreibende): Router nicht erreichbar, die harten Risikogründe aus 9.1
   (Identität, Rolle, Security, absichtlich aus, ungeladene Dienst-Konfiguration,
   Management-Weg, Funk-Uplink, Uplink anderer Router), offener Schutzschalter, gleichzeitige
   Reparatur, **Ursache sicher außerhalb des Routers** bei einem Dienst-Neustart
   (`cause_outside_router`, Regel von Playbook A), bewertetes Risiko HOCH
   (`risk_high_no_recovery`: es gibt keinen Rollback-Mechanismus).
3. **Insufficient Evidence**: ein nötiger Fakt fehlt (`context_missing`); für schreibende
   außerdem Verlauf der Versuche unbekannt (`history_unknown`), kein Vorfall, Wurzel unbekannt,
   bei einem Dienst-Neustart Ort der Ursache unbekannt (`cause_location_unknown`), **nur
   zeitliche Nähe**
   (`temporal_correlation_only`), veraltete Hinweise, Hypothese mit weniger als zwei
   Quellenfamilien, kein direkter Zielzustand, Wert unter der Schwelle. Nächster Schritt ist
   dann immer `diag.refresh`.
4. **Requires Approval**: schreibende Aktion mit Risiko ≥ 2.
5. **Recommended**: alles andere (Diagnose, Risiko ≤ 1).

Dazu zwei Hinweise, die nie sperren: `impact_summary` (Art der Unterbrechung, Clients am
Router und am Ziel, abhängige Router, **Router und Clients, die DNS/DHCP dieses Routers
nutzen**, geschätzte Unterbrechung) und `recovery_statement` (Rollback-Art und -Aussage aus
dem Katalog). Dieselbe Auswirkung steht in `PolicyDecision.impact` und in der Erklärung;
`to_impact()` liefert den `Impact`-Datensatz des Modells für den Plan (bei einem
Dienst-Neustart sind `clients_on_component` die Clients, die den Dienst nutzen; die Kennungen
der abhängigen Router füllt die Engine). Jeder Code hat einen deutschen Satz in
`REASON_TEXT_DE`; `PolicyDecision.explanation()` liefert Ergebnis, Begründung, Auswirkung und
alle Regeln als Klartext, `to_model()` den `Decision`-Datensatz des Modells.

**Zeitliche Nähe allein führt nie zu einer schreibenden Aktion:** `temporal_only` muss
ausdrücklich `False` sein; `None` zählt wie `True`. Eine lesende Aktion bleibt erlaubt und
bekommt den Hinweis `temporal_link_diagnose_only`.

**DECIDED (Paket D, jeweils die strengere Lesart):** fehlender Kontext → Risiko HOCH,
„nicht bewertet“ und **Insufficient Evidence** (nicht Not Safe: erst nachsehen, dann
entscheiden); unbekannte Frische zählt als veraltet, unbekannte Konfigurationsänderung als
Änderung, unbekannte Wurzel als Insufficient Evidence; jeder Router-Neustart gilt als auf dem
Management-Weg; Schwere `info` kostet 10 Punkte; Requires Approval hängt am Risiko, nicht am
Modus – den Modus prüft erst `gate()` (Abschnitt 10). **DECIDED (Review PR #77):** unbekannter
Verlauf der Versuche kostet 25 Punkte und sperrt jede schreibende Aktion; unbekannte Schwere
zählt wie `info`; unbekannter Ort der Ursache sperrt einen Dienst-Neustart (Insufficient
Evidence), sicher außerhalb heißt Not Safe; eine ungeladene Dienst-Konfiguration heißt Not
Safe für den Neustart, unbekannt Insufficient Evidence, nur sicher `False` lässt ihn weiter.
Die allgemeinen −20 für eine Konfigurationsänderung in 24 h bleiben daneben.

**Stand heute (Paket D, X):** Risiko, Wert, Ergebnis und Erklärung sind gebaut und getestet
(`tests/test_heal_policy_v1530.py`). Seit Paket X füllt die Engine, was sie im Speicher hat
(Abschnitt 2.1); die übrigen Fakten (Security Center, Topologie, Vorabprüfungen) kommen mit E
und F über `HealFactsProvider`. Bis dahin ist jedes unbekannte Feld „unbekannt“ und sperrt
eine schreibende Aktion.

**Anbindung an die Engine (Paket X, gebaut):** `heal_engine.PolicyDecider` (Abschnitt 2.1)
bildet `DecisionContext` auf `DecisionInput` ab und ruft `gate()`; die Fakten, die die Engine
im Speicher hat, sind gefüllt (Rolle, Identität, Wartung, Schutzschalter, Verlauf der
Versuche, Wurzel, Ursache), alle übrigen bleiben unbekannt oder kommen von einer Faktenquelle
(E, F). Der Modus kommt aus `heal_policy.effective_mode`. Eine schreibende Aktion bleibt damit
heute Insufficient Evidence (fehlender Kontext), außer eine Faktenquelle liefert alles; dann
höchstens Requires Approval, nie ausführbar.

## 10. Modi, Wartung, Schleifenschutz

**Modi** je Router: `observe` (analysieren, vorschlagen, nur lesend prüfen), `approval` (dazu
der Freigabe-Ablauf) und `auto_heal` (dazu automatisches Ausführen erlaubter Aktionen nach der
Vorabprüfung; nur ein Administrator kann umschalten, nie eine Automation, ein Dienst oder eine
Entität).

Entscheidungen des Eigentümers, im Modell umgesetzt:

- **Nach dem Update ist das Modul für jeden Router an, im Modus Observe**
  (`DEFAULT_MODULE_ENABLED = True`, `DEFAULT_MODE = observe`; `HealSettings.from_dict({})`
  liefert genau das, ebenso jeder unbekannte Router über `HealSettings.router(rid)`).
- **Auto-Heal ist nie voreingestellt, die Allowlist ist leer.**
- **Vorläufig (Frage Q7, strenge Voreinstellung, bis der Eigentümer entscheidet):** Eine
  Allowlist darf nur Aktionen bis Risiko 1 enthalten (`AUTO_HEAL_MAX_RISK`); Risiko 2 und 3
  lehnt das Modell ab. Höchstens 16 Einträge je Router.

**Wartung:** Netz und Router übernehmen das Wartungsfenster und den Router-Schalter von Network
Intelligence (eine Wahrheit für beide Module). Schnittstellen und Dienste bekommen eigene
Fenster im Speicher (`MaintenanceWindow`: `mtw_`-Kennung, Bereich `interface`/`service`,
Router, Ziel, Beginn, Ende oder offen, Grund, angelegt von `engine` oder `admin`, nie von
`recovery`). In der Wartung kein Auto-Heal; Vorschläge entstehen weiter und sind markiert.

**Schleifenschutz** – als Daten im Speicher (`LoopLimits`, `LoopState`):

| Mechanismus | Standard | Grenzen |
|---|---|---|
| Abklingzeit je (Router, Aktion, Bauteil) | 30 min | 10 min – 24 h |
| Versuche je Schlüssel in **jeder** Spanne von 24 h (gleitendes Fenster) | 2 | 1–3 |
| Wartezeit zwischen Versuchen | 30 min × 2^n | höchstens 24 h |
| Schutzschalter je Schlüssel | schließt nur durch Bestätigung eines Administrators | – |
| Flotten-Pause | ab 3 Fehlschlägen in 24 h, 24 h lang | 1–10; 1 h – 7 Tage |
| gleichzeitig laufende Aktionen in der Flotte | 1 | 1 |
| Mindestabstand je Router und Aktion (Katalog `min_interval_s`) | `diag.refresh`: 5 min | – |
| Doppelte (Review P2-6) | eine offene Aktion je (Router, Aktion, Parameter), **je Wurzelvorfall** (flottenweit) und **je (Router, Bauteil)** über alle Bauteile der Aktion (ohne Bauteil: der Router selbst); sonst wird die vorhandene offene Aktion zurückgegeben | – |
| Router-Sperre | eine laufende Reparatur je Router | – |
| Hold | Router (oder Flotte) nur Observe, Abschnitt 5.1 | – |

Die Schlüssel von Versuchen und Schutzschaltern sind (Router, Aktion, `kind:name` des Bauteils);
eine Aktion mit mehreren Bauteilen zählt bei jedem. Vorfälle nummeriert Network Intelligence
flottenweit (`inc-N`), deshalb genügt die Vorfallkennung allein als Schlüssel.

**Router-Sperre und Schreibzugriffe von außerhalb** (Entscheidung des Eigentümers): Das Modell
hat je Router **eine** Sperre mit genau einem Halter (`LockRecord`: Halter `engine` mit der
Aktionskennung oder `external` mit einer Quelle wie `button.reboot`). **Jeder Halter hat seine
eigene Kennung `lock_id` (`lck_` + 32 hex, Review P1-3):** ein zweiter Druck auf denselben Knopf
ist ein zweiter Halter und wird abgelehnt, solange der erste die Sperre hat, und freigeben kann
nur, wer die Kennung hat – nie über den Namen der Quelle. `LoopState.repair_active(router_id)`
sagt, ob gerade eine Reparatur den Router hält. Die Engine bekommt die Sperre automatisch mit
den Zuständen EXECUTING, VERIFYING, ROLLBACK_PENDING und ROLLING_BACK und gibt sie mit dem
nächsten Zustand wieder ab; ein Übergang in einen dieser Zustände, während ein anderer Halter
die Sperre hat, wird abgelehnt (`router_locked`). Knöpfe und Schalter (später) nehmen die Sperre
mit `try_external_lock(router_id, source, ts)` (gibt die `lock_id` zurück oder `None`), geben sie
mit `release_external_lock(router_id, lock_id)` frei und halten ihren Schreibzugriff mit
`record_external_write()` fest (Router, Quelle, Ziel, Zeitpunkt, Audit-Kennung; die letzten
200). Eine hängende Fremd-Sperre entfernt nur ein Administrator (Abschnitt 5.1). Seit Paket K2
tun die Knöpfe und Schalter genau das, über `heal_guard.py` (Abschnitt 10.3).

### 10.1 Richtlinie: Modus, Freigabe, Auto-Heal (`gate`, Paket D)

`gate(inp, mode=…, allowlist=…, module_enabled=…, held=…, fleet_paused=…, guards_green=…,
limits=…)` sagt, was mit der Aktion eines `DecisionInput` auf einem Router geschehen darf
(`Permission`: `none`, `recommend`, `run_read_only`, `needs_approval`, `auto_run`).

**Der Gate nimmt die Eingabe, nie eine Entscheidung** (Review PR #77, P1): er prüft Aktion und
Parameter selbst gegen den Katalog und ruft `decide()` selbst auf; die Entscheidung, die er
dabei getroffen hat, steht in `GateVerdict.decision`. Eine von außen gebaute, mit
`dataclasses.replace` veränderte oder umetikettierte `PolicyDecision` kann deshalb nichts
freischalten – es gibt keinen Weg, sie dem Gate zu geben (ein anderer Typ als genau
`DecisionInput` ist ein `PolicyError`). `limits` muss genau `PolicyLimits` sein. Ob Wartung
ist, liest der Gate aus `inp.context.in_maintenance` – derselbe Fakt, den `decide()` liest
(eine Quelle). `gate_for_router()` liest Modus, Allowlist, Hold und Pause aus `HealSettings`
und `LoopState`, auf der Sicherheitsuhr. Prüfreihenfolge, die erste passende gewinnt:

1. `module_enabled`, `held` oder `fleet_paused` ist kein echter Wahrheitswert (etwa `None`)
   → `none` (`gate_input_invalid`). Modul aus → `none` (`module_disabled`). Danach prüft der
   Gate seine eingefrorenen Eingaben noch einmal (`replace` von Kontext, Vorfall und Eingabe,
   Paket X, g): ein mit `object.__setattr__` nachträglich gesetzter Wert → `none`
   (`gate_input_invalid`); die Parameter werden dabei genau einmal gelesen, und die Aktion
   nimmt der Gate aus seiner eigenen Entscheidung (`PolicyDecision.refusal`, Katalogeintrag
   und Parameter der Entscheidung), nie ein zweites Mal aus der Eingabe. `decide()` prüft
   ebenso neu und wirft `PolicyError`; `limits` wird auch neu geprüft.
2. Aktion oder Parameter vom Katalog abgelehnt → `none` mit dem Code der Ablehnung; Aktion
   gesperrt (`action_disabled`) oder ihr Risiko **unter** dem Grundrisiko des Katalogs
   (`risk_below_catalog`) → `none`.
3. **Risiko 3 → immer `none`** (`risk_high_never_authorised`) – kein Modus, kein Schalter und
   keine Allowlist ändert das.
4. Entscheidung nicht Recommended oder Requires Approval → `none` (`decision_blocked`).
5. Risiko 0 und nicht schreibend → `run_read_only` in jedem Modus.
6. **Wirksamer Modus** (`effective_mode`): Modul aus → Observe; **gesperrter Router (Hold) oder
   pausierte Flotte → Observe für alles ab Risiko 1** (Entscheidung des Eigentümers); einer der
   drei Schalter kein echter Wahrheitswert → Observe; sonst der eingestellte Modus.
7. Observe → `recommend` (Grund `observe_mode`, `router_held` oder `fleet_paused`).
8. Freigabe → `needs_approval` für alles ab Risiko 1.
9. Auto-Heal → `auto_run` **nur**, wenn die Aktion Risiko ≤ 1 hat, nicht Requires Approval ist,
   ein gültiger Allowlist-Eintrag sie mit genau diesen Parametern deckt, **sicher keine**
   Wartung ist (`inp.context.in_maintenance is False`) und alle Vorabprüfungen **sicher grün** sind
   (`guards_green is True`); sonst `needs_approval` mit allen Gründen (`risk_above_auto_limit`,
   `not_allowlisted`, `in_maintenance`, `guards_not_green`).

Darf etwas laufen (`run_read_only`, `auto_run`), aber das Release kann die Aktion nicht
ausführen, kommt `not_in_release` dazu und `executable_now` bleibt falsch. In 1.53.0 ist nur
`observe.evaluate` ausführbar.

**DECIDED (Paket D):** eine pausierte Flotte heißt in der Richtlinie **Observe** (Regel des
Eigentümers), strenger als `SelfHealingStore.effective_mode()` aus Paket B, der dann Freigabe
liefert. Ein Test hält fest, dass die Richtlinie nie mehr erlaubt als der Speicher; die Engine
benutzt seit Paket X `heal_policy.effective_mode` und `gate`. **DECIDED:** `diag.refresh`
hat Risiko 1, ist also im Modus Observe nur eine Empfehlung und in 1.53.0 nicht ausführbar.
**DECIDED (Review PR #77):** der Gate nimmt den `DecisionInput` und entscheidet selbst
(statt `PolicyDecision` unbaubar zu machen); ein Schalter, der kein echter Wahrheitswert ist,
heißt `none`.

**Allowlist** (`validate_allowlist(vorschlag)` → `AllowlistVerdict`, alles oder nichts):
abgelehnt werden keine Liste (`allowlist_invalid`), mehr als 16 Einträge (`too_many_entries`),
ein Eintrag, den das Modell ablehnt (`entry_invalid`, darunter `max_risk` über 1), unbekannte
und `never_*`-Aktionen, gesperrte Aktionen (`action_disabled`), Parameter außerhalb der
geschlossenen Mengen, Aktionen mit Grundrisiko über 1 (`risk_above_auto_limit`: Risiko 2 und 3
nie), ein `max_risk` unter dem Risiko der Aktion (`max_risk_below_action_risk`, er könnte nie
passen) und Doppelte (`duplicate_entry`). `is_allowlisted()` prüft jeden gespeicherten Eintrag
beim Lesen noch einmal; ein Eintrag, der heute nicht mehr gültig wäre, passt nie. Heute bleibt
damit nur `diag.refresh` und `diag.ha_probes` als möglicher Allowlist-Inhalt.

### 10.2 Schleifenschutz als Entscheidungen (Paket D)

Alle Zeiten sind Zeiten der **Sicherheitsuhr** (`safe_now`, Abschnitt 5.2), nie die Wanduhr;
`safe_now_of(clock)` liest nur `clock.safe`.

- **Gleitendes Fenster** (Review PR #77, **DECIDED** vom Auftraggeber): höchstens N Versuche in
  **jeder** Spanne von 24 h Sicherheitszeit, nicht in einem festen Fenster, das nach 24 h neu
  anfängt. Jeder Versuchsdatensatz hält dafür die Zeitpunkte der letzten (höchstens 3 =
  größtes N) Versuche in `recent`; gezählt werden die, die jünger als 24 h sind
  (`AttemptRecord.times_in_window`). Sind N aufgebraucht, darf der nächste Versuch erst, wenn
  der älteste der N letzten die Spanne verlässt: `retry_at` = dessen Zeit + 24 h.
- **Abklingzeit und Wartezeit** (`cooldown_after`, `backoff_schedule`, `book_attempt`): nach
  Versuch *n* in den letzten 24 h wartet der Schlüssel max(Abklingzeit, min(Basis × 2^(n−1),
  Obergrenze)). Mit den Standards (30 min, Basis 30 min, Obergrenze 24 h, 2 Versuche) heißt das
  **1800 s nach dem ersten, 3600 s nach dem zweiten Versuch**; bei 3 erlaubten Versuchen 1800,
  3600, 7200 s. Eine laufende Abklingzeit wird **nie verkürzt** (`max(alt, neu)`), auch nicht
  wenn ältere Versuche die Spanne verlassen haben. Beim Buchen wird das Ergebnis auf „offen“
  (`None`) gesetzt. `book_attempt` bucht genau wie `heal_store._next_attempts` (ein Test
  vergleicht beide über Zufallsfolgen). Eine Buchung über die Grenze hinaus (die Prüfung
  lehnt sie ab, die Funktion muss aber für sich sicher sein) verdoppelt weiter ab der Stufe
  davor (Paket X, h): `recent` hält nur 3 Zeiten, ohne das würde die Wartezeit kürzer als nach
  der alten festen Regel. Die Fenstergröße `ATTEMPT_WINDOW_S` steht nur in `heal_model.py`
  (Paket X, k).
- **Speicherformat** (`heal_store`, Minor 2, nur hinzugefügt): `recent` ist ein neues Feld des
  Versuchsdatensatzes. Eine Datei des bisherigen Stands (Minor 1, ohne `recent`) lädt weiter;
  ihre Versuche gelten streng als **zum Zeitpunkt des letzten Versuchs** (`last_at`, sonst
  `window_start`) gemacht, so oft wie `count` (höchstens 3) – das zählt nie weniger als vorher.
- **Darf noch ein Versuch laufen** (`loop_verdict`, `loop_verdict_for`), Reihenfolge: offener
  Schutzschalter auf irgendeinem Schlüssel (`breaker_open`, kein Zeitpunkt – nur ein
  Administrator schließt), Flotten-Pause (`fleet_paused`, bis zu ihrem Ende), Abklingzeit
  (`cooling_down`, bis zur spätesten), Versuche in den letzten 24 h aufgebraucht
  (`max_attempts`, bis der älteste zählende die Spanne verlässt). Seit Paket X prüft
  `heal_store._attempt_refusal` beim dauerhaften Schritt nach EXECUTING dieselben Punkte in
  derselben Reihenfolge, auch die Flotten-Pause (vorher fehlte sie dort; ein Zufallstest
  vergleicht beide).
- **Mindestabstand** (`interval_verdict(action, last_run_at=…, safe_now=…)`): eine Aktion mit
  `min_interval_s` im Katalog (heute `diag.refresh`, 300 s) läuft je Router höchstens einmal in
  diesem Abstand; sonst `min_interval` mit `retry_at`. `last_run_at` `None` heißt „unbekannt“:
  eine lesende Aktion darf, eine **schreibende** wird abgelehnt (`interval_unknown`), außer der
  Aufrufer sagt ausdrücklich `never_ran=True` (Paket X, i; `never_ran` zusammen mit einer Zeit
  ist ein `PolicyError`).
- **Schutzschalter** (`record_outcome`, `OutcomeEvent`): **sofort offen** nach jedem Ausgang,
  der den Router sperrt (`not_resolved`, `partial`, `new_fault`, `unknown`, `escalated`,
  `stuck_released`), nach `rolled_back` und nach jedem unterbrochenen Versuch
  (`outcome_event_for` liefert dann `unknown`) – damit sind die beiden Auflagen für Paket I
  aus Abschnitt 15 erfüllt. Eine saubere Ablehnung durch den Router vor jeder Änderung
  (`rejected`) zählt und öffnet nach **1** automatischen oder **2** manuellen Fehlschlägen
  (`PolicyLimits`, nur strenger einstellbar). `resolved` schließt **nie** einen offenen
  Schalter und setzt den Zähler **nicht** zurück (Review PR #77, **DECIDED**: sonst öffnen
  manuelle Ablehnungen im Wechsel mit Erfolgen ihn nie); die Fehlschläge zählen, bis ein
  Administrator bestätigt. Schließen und Zurücksetzen nur `acknowledge_breaker(…, actor=admin)`.
- **Flotten-Pause:** jeder Ausgang außer `resolved` ist ein Fehlschlag; 3 Fehlschläge in 24 h
  (Sicherheitsuhr) pausieren Auto-Heal flottenweit für 24 h (Grund `fleet_failures`); eine
  schon laufende längere Pause bleibt.
- **Doppelte** (`dedupe_verdict`): je (Router, Aktion, Parameter), je Wurzelvorfall und je
  (Router, Bauteil), mit denselben Kennungen wie der Speicher; zurück kommen die Kennung der
  vorhandenen offenen Aktion und die Art (`action`, `incident`, `component`). Aktion,
  Parameter und Bauteile kommen aus der Prüfung des Katalogs, nie vom Aufrufer (eine
  abgelehnte Aktion ist ein `CatalogError`).
- **Konfidenzwert:** `prior_failed_attempts()` zählt für Abschnitt 9.2 die Versuche
  desselben Schlüssels in den letzten 24 h, die nicht sicher erfolgreich waren. Der Speicher
  hält je Schlüssel die Zeitpunkte und nur das Ergebnis des **letzten** Versuchs; nur wenn
  dieser letzte in der Spanne liegt und `resolved` ist, zählt er nicht. Ein Versuch, dessen
  Ausgang noch nicht festgehalten ist, zählt als **offen**, nie als Erfolg (das Buchen setzt
  das Ergebnis zurück). Über mehrere Schlüssel gilt der höchste Wert.

Beispiel aus dem Auftrag: `service.restart dnsmasq` scheitert zweimal am selben Router
(`not_resolved`). Nach dem ersten Mal ist der Schutzschalter des Schlüssels offen; ein zweiter
Versuch kommt ohne Bestätigung eines Administrators gar nicht zustande. Scheitern in 24 h
drei Aktionen irgendwo in der Flotte, pausiert die Flotte 24 h und jeder Router gilt ab Risiko 1
als Observe.

**Stand heute:** Grenzen, Zähler, Sperre, Holds und Fremd-Schreibzugriffe gibt es als Daten mit
Prüfung, Speicherung und Tests. Der Speicher zählt Versuche und hält Abklingzeit, Versuche in
24 h, offene Schutzschalter und Holds beim dauerhaften Schritt nach EXECUTING ein (Abschnitt 5).
**Paket D** liefert die Logik, die einen Schutzschalter öffnet, die Flotte nach Fehlschlägen
pausiert und den Modus wirksam macht – als reine Funktionen, die neue Kopien zurückgeben. Noch
ruft sie niemand auf und nichts schreibt ihr Ergebnis in den Speicher (die Engine aus C1 geht
nur bis PROPOSED; Anbindung als eigenes Paket, Ausgänge mit I). Am Speicher aus Paket B hat Paket D nur das gleitende Fenster, die nie verkürzte
Abklingzeit und das offene Ergebnis beim Buchen geändert (Review PR #77, Punkte 6–8, Minor 2).
Paket X: der dauerhafte Schritt des Speichers lehnt während einer Flotten-Pause ab
(`fleet_paused`, für jedes Risiko, wie `loop_verdict`), und eine Buchung über die Grenze
verkürzt die Wartezeit nicht. Seit Paket K2 benutzen Knöpfe und Schalter die Sperre
(Abschnitt 10.3).

### 10.3 Knöpfe und Schalter: Sperre und Audit (Paket K2)

Entscheidung des Eigentümers zu Q4: **„Sperre und Audit“**. Die vorhandenen Knöpfe und Schalter
beachten die Router-Sperre und schreiben einen Audit-Eintrag; sonst arbeiten sie genau wie
vorher. Code: `heal_guard.async_manual_action` (asynchroner Kontextmanager), benutzt in
`button.py` und `switch.py`. `heal_store.py` und `heal_engine.py` sind unverändert; der Wächter
nimmt nur ihre öffentliche Oberfläche (`async_get_self_healing`, `HealEngine.loaded`,
`module_enabled()`, `router_id_for_entry()`, `store.loop.repair_active()`,
`store.loop.lock_holder()`, `store.get()` mit `flags.interrupted`, `store.router_hold()`,
`try_external_lock()`, `release_external_lock()`, `store.loop.release_lock()`,
`record_external_write()`, `store.clock`), vom Core nur `enterprise_core.async_get_core`,
`loaded`, `closed` und `manager.api(1)`. Er ruft keinen Router auf.

**Welche Knöpfe und Schalter** (die Liste der Analyse, am Code geprüft, keine weiteren gefunden):

| Entität | unique_id | Router-Aufruf (unverändert) | Aktion im Audit | Ziel | Quelle der Sperre |
|---|---|---|---|---|---|
| Knopf WLAN neu laden | `{entry}_reload_wifi` | `network reload` | `wifi.reload` | `wifi` | `button.reload_wifi` |
| Knopf Neustart | `{entry}_reboot` | `system reboot` (SSH-Ausweg wie bisher) | `router.reboot` | `system` | `button.reboot` |
| Knopf Dienst neu starten (dnsmasq, dropbear, firewall, network, uhttpd, wpad) | `{entry}_service_{name}_restart` | `rc init {name, restart}` | `service.restart` | Dienstname | `button.service_restart` |
| Schalter Dienst an/aus (dieselben sechs) | `{entry}_service_{name}` | `rc init {name, start/stop}` | `service.start` / `service.stop` | Dienstname | `switch.service` |
| Schalter WLAN je SSID an/aus | `{entry}_wifi_ssid_{section}` | `uci set` → `uci commit` → `network reload` (Auswege wie bisher) | `wifi.enable` / `wifi.disable` | `wifi` (nie SSID oder UCI-Abschnitt) | `switch.wifi` |

Nicht dabei: der Knopf „Nach Updates suchen“ und der Wartungsschalter von Network Intelligence
(kein Router-Aufruf). **DECIDED (Review PR #85): „Nach Updates suchen“ bleibt ohne Wächter.**
Er lädt über SSH nur die Paketlisten neu (`apk update` / `opkg update`, ein Zwischenspeicher)
und listet aktualisierbare Pakete; er startet, stoppt und lädt keinen Dienst, ändert weder
UCI-Konfiguration noch WLAN oder Netz und berührt nichts, was eine Reparatur ändert oder
prüft. Er hat schon eine eigene Sperre (`update_check_running`, einer zur Zeit) und darf bis
180 s laufen (`UPDATE_CHECK_SSH_TIMEOUT`); die Router-Sperre so lange zu halten, hielte die
Engine minutenlang ohne Grund draußen. Ein WLAN-Schalter ohne bekannten UCI-Abschnitt ruft den Router
nicht auf (Warnung wie bisher) und läuft daher nicht über den Wächter.

**Die fünf Fälle:**

1. **Eine Aktion der Engine hält die Sperre** des Routers (`repair_active`) **und läuft
   wirklich**: der Druck wird abgelehnt mit `HomeAssistantError` (`translation_key`
   `repair_running`, Text in `strings.json`, `en.json`, `de.json`), die Oberfläche zeigt ihn.
   Kein Router-Aufruf, auch kein Nachladen der Daten danach. Ein Audit-Eintrag mit Ergebnis
   `refused_busy`. Die Sperre der Engine bleibt unberührt. **In 1.53.0 führt die Engine nie
   aus; dieser Fall kann im Betrieb noch nicht eintreten.** Die Tests erreichen ihn mit einem
   Stellvertreter: einem echten Speicher, dessen Aktion in EXECUTING steht.
   **DECIDED (Review PR #85): eine unterbrochene Reparatur sperrt nicht.** Nach einem
   HA-Neustart steht eine Aktion, die in EXECUTING, VERIFYING oder ROLLING_BACK war, in
   VERIFYING mit `flags.interrupted` (Abschnitt 5), und der Speicher baut ihre Sperre der Engine
   beim Laden neu auf; keine Engine führt sie aus. Ohne Ausnahme lehnte der Wächter dann jeden
   Druck ab, auch den Neustart des Routers. Darum: gehört die Sperre der Engine einer Aktion mit
   `flags.interrupted` (gelesen über `store.loop.lock_holder(rid).action_id` und
   `store.get(...)`; nur der Neustart setzt diese Marke), läuft der Druck, ohne eigene Sperre
   (`lock: none`, die Sperre der Engine bleibt), und das Audit sagt `interrupted_repair: true`.
   Eine laufende Aktion ohne die Marke lehnt weiter ab. `heal_store.py` und `heal_engine.py`
   sind dafür unverändert.
2. **Router im Hold** (Abschnitt 5.1, etwa `outcome_unknown`): kein Hindernis, der Administrator
   muss eingreifen können. Der Audit-Eintrag sagt `on_hold: true` und den Grund.
3. **Sonst** läuft der Druck wie vorher und hält für seine Dauer die Router-Sperre
   (`try_external_lock`, Halter `external`), damit die Engine nicht mittendrin beginnt (ihr
   dauerhafter Schritt wird dann mit `router_locked` abgelehnt). Gleichzeitige Drücke auf
   demselben Router teilen sich **eine** Sperre (Zähler im Arbeitsspeicher, `lock: joined`); der
   letzte gibt sie frei. Freigegeben wird bei jedem Ausgang: Erfolg, abgelehnter Aufruf,
   Ausnahme, Zeitüberschreitung, abgebrochene Aufgabe. Hat ein Administrator die Sperre
   inzwischen entfernt (`admin_force_release_lock`), gibt der alte Druck nichts frei, was ihm
   nicht gehört. Hält ein anderer externer Halter die Sperre, läuft der Druck ohne eigene Sperre
   (`lock: none`); die Engine bleibt trotzdem draußen. Wirft die Freigabe
   (`release_external_lock`), versucht der Wächter sie **einmal** neu; scheitert auch das, nimmt
   er seine eigene Sperre selbst weg (`store.loop.release_lock(rid, lock_id)`, das nur die Sperre
   mit genau dieser `lock_id` löst, nie eine fremde) und schreibt eine Warnung nur mit dem
   Fehlertyp. Ein späterer Druck nimmt und gibt die Sperre wieder wie gewohnt. Danach hält der
   Speicher den Schreibzugriff fest (`record_external_write`: Router, Quelle, Ziel, Zeit,
   Audit-Kennung).
4. **Ein Audit-Eintrag je Druck** über das Audit des Core: Typ `self_healing.manual.action`,
   Quelle `self_healing`, `actor` aus dem Kontext des Dienstaufrufs (Benutzerkennung, Kontext-
   und Eltern-Kennung; eine Automation ohne Benutzer heißt `automation`), `router_id` des Core,
   `entry_id`, `result` `success`/`denied`/`failure`, `severity` `info`/`warning`. `data` enthält
   genau: `action` (geschlossene Menge oben), `target` (Dienst aus `DEFAULT_SERVICES`, `wifi`,
   `system`, sonst `other`), `result` (`ok`, `refused_busy`, `failed`), `on_hold`,
   `hold_reason`, `lock` (`taken`, `joined`, `none`), `interrupted_repair` (wahr nur bei einer
   unterbrochenen Reparatur, Fall 1). `is_admin` des Akteurs ist nur wahr, wenn die
   Benutzersuche nach dem Aufruf rechtzeitig fertig wurde, sonst bleibt der Akteur
   unbestätigt (Benutzer- und Kontext-Kennung stehen trotzdem drin). Nie Adressen, Hostnamen, SSIDs,
   UCI-Abschnitte, Client-Namen oder Geheimnisse. `failed` heißt: der Aufruf warf, oder die api
   meldete `False` (etwa `rc init` abgelehnt). Ohne `dedup_key`, also nie zusammengefasst.
   **DECIDED (Review 2 von PR #85): Sicherheitsring.** Der Eintrag wird mit
   `security_relevant=True` geschrieben und liegt im Sicherheitsring des Core (500 Einträge des
   Core, `SECURITY_AUDIT_MAX_EVENTS`, dazu höchstens 500 Modul-Einträge,
   `SECURITY_MODULE_MAX_EVENTS`, je Modul höchstens 100, `SECURITY_MODULE_QUOTA`). Im allgemeinen Ring teilte er sich den
   Anteil des Moduls `self_healing` (100 Einträge, `AUDIT_MODULE_SHARE`) mit den
   Observe-Einträgen von Paket K1 (`self_healing.action_proposed` usw.); ein voller Ring hätte
   den ältesten Eintrag des Moduls verdrängt, also zuerst den Eintrag, wer „Neustart“ gedrückt
   hat. K1 schreibt in den Sicherheitsring nur EXECUTING und ROLLING_BACK, die es in 1.53.0 nicht
   gibt. Geprüft, dass die Marke sonst nichts auslöst: sie wählt nur den Ring
   (`CoreEvent.audit_ring`) und zählt `security_relevant_module_events` (nur ein Zähler in den
   Statistiken des Audits, niemand liest ihn). Kein Zuhörer des Core wertet sie aus: das
   Security Center (`_on_core_event`) entscheidet nur nach dem Typ (Drift, kritische Änderung,
   Sicherung, Router vergessen, Traffic-Hinweis) und überspringt alles andere, ebenso Time
   Machine, Configuration Manager, Netzwerkdiagnose und WiFi RF; das Logbuch zeigt jeden
   Core-Eintrag gleich; keine Benachrichtigung und kein Repair-Eintrag hängt am Audit. Lesen
   dürfen beide Ringe dieselben (Time Machine liest beide nur für Administratoren). Ein Druck
   erzeugt also keinen Befund, keinen Alarm und keine Benachrichtigung. Ein Test füllt nach
   einem Druck den Ring mit 5000 Einträgen `self_healing.action_proposed` des Moduls
   `self_healing`; der Eintrag des Drucks bleibt.
5. **Modul aus** (kein laufendes Engine-Objekt, Engine nicht geladen, Schalter in den
   Einstellungen aus, Engine geschlossen) oder Router der Engine unbekannt: keine Sperre, keine
   Ablehnung. **„Genau wie main“ heißt hier: dieselben Router-Aufrufe in derselben Reihenfolge,
   dasselbe Ergebnis, dieselbe Entität** (unique_id, Name, Verfügbarkeit) – **nicht** dasselbe
   Audit. Läuft der Core, wird auch mit ausgeschaltetem Modul ein Audit-Eintrag geschrieben
   (`lock: none`); main schrieb keinen. Ohne geladenen Core wird das Audit still übersprungen.
   Ein Fehler im Audit (Core nicht geladen, `emit` wirft, Präfix abgelehnt, Benutzersuche
   langsam) lässt den Druck nie scheitern. Ein Fehler im Wächter selbst fällt auf das Verhalten
   von vorher zurück (keine Sperre, keine Ablehnung, Warnung im Log; eine schon genommene Sperre
   gibt er sofort zurück); abgelehnt wird nur, wenn eine laufende Aktion der Engine wirklich
   gesehen wurde.

**Kein Warten vor dem Router-Aufruf (Review PR #85).** Vor dem Aufruf wird nichts erwartet:
Prüfung und Sperre sind synchron. Der Core wird nur benutzt, wenn er schon geladen ist
(`async_get_core`, `loaded`, nicht `closed`); der Wächter lädt ihn nie, wartet nie auf ihn und
bricht sein Laden nie ab. Core und Akteur werden erst **nach** dem Aufruf bestimmt, die Sperre
ist dann schon frei: die Kontext-Kennungen sind sofort da, nur die Benutzersuche
(`hass.auth.async_get_user`, nur mit Core und nur mit Benutzer) darf warten, höchstens
`AUDIT_LOOKUP_TIMEOUT_S` = 2 s. Nach einer Ausnahme gilt dasselbe; nach einer Ablehnung und
nach einem Abbruch wird nicht gesucht (Review 2 von PR #85: die Fehlermeldung „Reparatur
läuft“ erreicht den Benutzer sofort statt bis zu 2 s später; der Eintrag nennt Benutzer- und
Kontext-Kennung, `is_admin` bleibt unbestätigt). Wird der Druck während der Suche abgebrochen, wird der
Eintrag trotzdem geschrieben (unbestätigter Akteur) und der Abbruch weitergegeben. Das Nachladen
der Daten (`async_request_refresh`) läuft wie auf main nach dem Aufruf, außerhalb der Sperre.
Ein Test hält fest, dass der Router-Aufruf mit nicht geladenem Core und mit hängender
Benutzersuche nach weniger als 50 ms beginnt (vorher bis zu 2 × 2 s).

Prüfung und Sperre sind **ein Schritt ohne `await`** dazwischen: die Engine kann die Sperre nicht
zwischen „frei?“ und „nehmen“ greifen. Die Reihenfolge der Router-Aufrufe ändert sich nicht;
der Test `tests/test_heal_guard_buttons_v1530.py` hält sie für jeden Knopf und Schalter gegen die
aufgezeichnete Liste von main (1.52.3) fest, ohne `hass`, mit Core und mit Core und Engine.
Keine unique_id, kein Name und keine Verfügbarkeit einer Entität ändert sich.

**Audit-Präfix:** `self_healing.manual.` wird beim ersten Eintrag eines Core von `heal_guard`
registriert (Modul `self_healing`), weil die Präfix-Konstanten des Core in `core_models.py`
liegen und Paket K sie dort anlegt. **DECIDED (K2):** eigener, engerer Präfix, damit er sich mit
einem späteren `self_healing.` desselben Moduls verträgt (eigener Entferner, keine
Überschneidung; ein Test registriert `self_healing.` vorher). Paket K muss die Konstanten
`AUDIT_MODULE`, `AUDIT_PREFIX`, `EVENT_MANUAL_ACTION` aus `heal_guard.py` übernehmen oder
angleichen, und Time Machine ordnet `self_healing.` noch keinem Reiter zu. **Seit K1:**
`heal_journal.MODULE` ist `AUDIT_MODULE`, `AUDIT_PREFIX` liegt unter `heal_journal.EVENT_PREFIX`,
`EVENT_MANUAL_ACTION` ist kein Typ des Journals (Test `test_k2_manual_actions_share_the_module_and_coexist`
liest die Konstanten aus `heal_guard.py`), und Time Machine zeigt `self_healing.` als Audit
(Abschnitt 12.2).

**Stand heute:** gebaut und getestet (Paket K2). Nicht geprüft: in einer laufenden HA-Instanz
(der Kontext kommt dort von `entity_service_call`, der `Entity.async_set_context` aufruft; am
Quelltext von HA 2026.2 und 2026.11 gelesen), auf Routern.

**Offen:**

- „Unterbrochen“ erkennt der Wächter nur an der Marke `flags.interrupted` des Datensatzes
  selbst. Prüft ein späteres Paket eine unterbrochene Aktion erneut, während es die Sperre
  hält, laufen Drücke während dieser Prüfung durch.
- Im Sicherheitsring teilen sich die Einträge der Drücke die 100 Plätze des Moduls
  `self_healing` mit den Einträgen von K1 für EXECUTING und ROLLING_BACK, sobald die Engine
  ausführt. **Entscheidung des Eigentümers (K1-7), umgesetzt mit C2-F:** die Drücke haben einen
  eigenen Modulnamen im Audit (`self_healing_manual`).
- **Schon in 1.53.0 (Paket L1):** alle Drücke zusammen haben im Sicherheitsring nur die 100
  Plätze des Moduls `self_healing` (`SECURITY_MODULE_QUOTA`); der Ring verdrängt den ältesten
  Eintrag des Moduls, nicht nach Art. Häufige Drücke verdrängen deshalb ältere: schaltet eine
  Automation das Gast-WLAN zweimal am Tag, ist der Eintrag, wer „Neustart“ gedrückt hat, nach
  etwa 50 Tagen weg, lange vor den 90 Tagen Aufbewahrung. Für den eigenen Modulnamen (C2-F)
  gilt dann: Neustart und Dienste (Neustart, Start, Stopp) von den WLAN-Schaltern trennen
  (eigene Typen oder Anteile), oder WLAN-Schaltungen zusammenfassen (etwa ein Eintrag je
  Schalter und Tag mit Anzahl), damit ein WLAN-Schalter in einer Automation den Eintrag eines
  Neustarts nicht verdrängt. Nur Text, kein Code in L1.

### 10.4 Eskalation, Schutzschalter, Flotten-Pause (`heal_escalation.py`, Paket I)

Reines Modul (kein HA-Import, keine Uhr, kein Router-Aufruf, kein Schreiben in den Speicher).
Es entscheidet nur aus dem, was schon gespeichert ist: den Datensätzen und dem Schleifenschutz
(`LoopState`: Schutzschalter, Versuche, Flotten-Pause, Holds, `terminal_at`).

- **Was ein Ausgang zählt** (`outcome_of`): `counts_as_failure` nur für eine **schreibende**
  Aktion (Katalog, Abschnitt 7), die EXECUTING erreicht hat und nicht ohne Unterbrechung als
  `resolved` endete (`heal_policy.outcome_event_for`). Eine lesende Aktion, ein Vorschlag, ein
  Fehlalarm, eine Ablehnung durch den Administrator, ein Abbruch zählen **nie**. `credited`
  (ein Erfolg, der der Aktion gehört): `resolved`, schreibend, Aufruf `ok`, Prüfung
  `resolved` – wie `repaired_by_action` in Abschnitt 7.3. Eine Aktion, die der Katalog nicht
  kennt, zählt streng als schreibend, wird aber nie gutgeschrieben. Manuell ist ein Versuch
  nur, wenn ein Administrator WAITING_APPROVAL → APPROVED gegangen ist; sonst gilt er streng
  als automatisch (Schwelle 1 statt 2 für `rejected`).
- **Schutzschalter je Schlüssel** (Router, Aktion, Bauteil): `closed`, `open`, `half_open`.
  Die Sicht spielt die zählenden Ausgänge der Datensätze in der Reihenfolge ihres Endes auf
  der Sicherheitsuhr (`terminal_at`) nach, ab der letzten Bestätigung des Administrators, mit
  den Regeln von `record_outcome` (Abschnitt 10.2): sofort offen bei jedem Ausgang, der den
  Router sperrt, bei `rolled_back` und bei jeder Unterbrechung (`unknown`); `rejected` nach 1
  automatischen oder 2 manuellen Fehlschlägen; `resolved` schließt nie.
  **Abgeleitet und gespeichert:** gilt das Strengere – offen, wenn einer von beiden offen
  ist. Damit öffnet der Schalter nach einer Unterbrechung oder einem unbekannten Ausgang auch
  dann, wenn niemand `record_outcome` aufgerufen hat (Auflage aus Abschnitt 15 und 5) und auch
  nach einem kaputten Abschnitt `loop`. Kein neues Speicherformat; ein Neustart baut aus
  derselben Datei dieselbe Sicht.
- **Halb offen** (**DECIDED**, Paket I): bestätigt ein Administrator (`acknowledge`, nur
  `actor=admin`, über `heal_policy.acknowledge_breaker`), ist der Schalter geschlossen auf
  Probe. Bis zu einem gutgeschriebenen Erfolg desselben Schlüssels öffnet ihn der nächste
  zählende Fehlschlag **sofort**, auch eine manuelle saubere Ablehnung. Halb offen sperrt
  selbst nichts.
- **Keine Erholung nach Zeit** (**DECIDED**, Paket I): ein Schutzschalter öffnet nur durch
  einen zählenden Fehlschlag und schließt nur durch einen Administrator (Abschnitt 10.2).
  Abklingzeit, Versuche in 24 h und Flotten-Pause enden auf der Sicherheitsuhr. Ein Sprung
  der Wanduhr ändert nichts (die Sicht liest keine Uhr); ein Ende ohne bekannte Zeit zählt als
  „jetzt“ (in jedem Fenster, nach jeder Bestätigung), nie als „lange her“.
- **Je Router und je Playbook** nur als Anzeige: die schlechteste Phase ihrer Schlüssel.
  Gesperrt wird weiter je Schlüssel (Abschnitt 10.2).
- **Flotten-Pause:** 3 zählende Fehlschläge in weniger als 24 h (Sicherheitsuhr) pausieren
  für 24 h ab dem dritten (Grund `fleet_failures`); gespeichert und abgeleitet: das spätere
  Ende gilt. Anders als `record_outcome` zählt die Sicht nur `counts_as_failure` (kein
  lesender Ausgang, keine Ablehnung durch den Administrator).
- **Was auf einen Menschen wartet** (`Escalation`, sortiert, höchstens 200, der Rest gezählt):
  offene Schalter, Endzustände mit Hold-Grund (`outcome_unknown`, `outcome_escalated`), die
  noch nicht freigegeben sind, aktive Holds (Router und Flotte), die Flotten-Pause (endet von
  selbst, `admin_only: false`).
- **`verdict(keys)`:** `heal_policy.loop_verdict` auf dem strengeren Stand, dieselben Codes
  (`breaker_open`, `fleet_paused`, `cooling_down`, `max_attempts`).
- **`apply_outcome`** gibt den Schleifenschutz nach einem Ausgang als neue Kopie zurück (für
  C2, das ausführt); ein halb offener Schlüssel bucht wie ein automatischer Versuch.
  **Niemand ruft es in 1.53.0 auf.**

**In der Engine (nur Observe):** `HealEngine.escalation()` baut die Sicht bei jedem Aufruf aus
dem Speicher (`None` bei einem Fehler, Zähler `escalation_failed`; dann gilt „unbekannt“, nie
„nichts sperrt“). Der Kontext des Entscheiders bekommt die strengeren Schutzschalter und die
strengere Flotten-Pause, ebenso `effective_mode`. Die Route `plans` nennt die Codes oben als
Sperrgründe und erklärt sie im Feld `loop` des Plans, neben `explanation` (`blocked_by`,
`retry_in_s`, `admin_only`, `router_phase`, `fleet_paused`); eine unlesbare Sicht sperrt mit
`history_unknown`. `explanation` bleibt wie vor Paket I: `null`, wenn der Entscheider keine
Erklärung gibt oder sie nicht lesbar ist (der Tab zeigt dann „keine Erklärung vom Server“;
Review PR #91, P3-3). `plan_for` baut die Sicht einmal je Plan. Die Übersicht trägt für
Administratoren den Block `escalation` (Zähler, Flotte, Router, Playbooks, Schlüssel, Einträge;
ohne Wanduhr). Neue Codes gibt es nicht, der Tab „Self-Healing“ braucht deshalb keinen neuen
Text und kein neues Bundle. Den Block `escalation` selbst zeigt der Tab in 1.53.0 **nicht** an
(nur die Sperrgründe der Pläne); das hat C2-G nachgezogen (der Tab zeigt den Block `preflight`).

**Endzeiten (Review PR #91, P3-1, P3-5):** der Speicher stempelt jeden beendeten Datensatz
mit seiner Endzeit auf der Sicherheitsuhr (`terminal_at`). Fehlt sie, ist sie kaputt oder liegt
sie **nach jetzt** (die Sicherheitsuhr läuft nie zurück, ein solcher Wert kommt nur aus einer
kaputten oder von Hand bearbeiteten Datei), gilt das Ende als unbekannt und zählt als „jetzt“.
Ein Fehlschlag ohne bekannte Endzeit liegt nie vor einer Bestätigung, eine Bestätigung räumt
ihn also nicht ab. Ruht ein abgeleiteter Schalter oder eine abgeleitete Flotten-Pause auf
einem solchen Fehlschlag, zeigt die Sicht das ehrlich: `end_unknown: true`, keine Restzeit
(`remaining_s: null`), der Eintrag der Pause ist `admin_only: true`; gesperrt wird weiter
(nie lockerer). So zeigt eine Endzeit weit in der Zukunft keine Pause, die „in 500 Millionen
Sekunden von selbst endet“. **Gleiche Endzeiten** (P3-2): bei gleicher Zeit kommt ein
Fehlschlag vor einem Erfolg, nicht die Kennung entscheidet.

**Bekannte Grenze (Review PR #91, P2-1):** ein Schutzschalter, den nur die Datensätze offen
zeigen, endet, wenn sein Datensatz verdrängt wird (`heal_store`, älteste beendete zuerst) oder
nach 90 Tagen wegfällt; ein gespeicherter Schalter bleibt. In 1.53.0 ist das nur Anzeige und
betrifft nur Daten, die ein Downgrade hinterlassen hat (nichts führt aus). Ein Test hält das
als dokumentiertes Verhalten fest.

**Stand heute:** gebaut und angebunden wie oben, mit Tests. Nichts wird gespeichert, nichts
ausgeführt, kein neuer Schreibweg, keine neue Entität, keine Route, die etwas ändert.

**Offen:**

- Der dauerhafte Schritt des Speichers nach EXECUTING (`heal_store._attempt_refusal`) prüft
  nur die gespeicherten Schutzschalter. **C2 muss** `apply_outcome` im **selben dauerhaften
  Schritt** speichern wie den Endzustand des Datensatzes (sonst schließt das Verdrängen den
  Schalter, siehe bekannte Grenze); zusätzlich darf es vor dem Schritt `verdict` der Sicht
  prüfen.
- Die Entitäten aus K1 und der Block `fleet` der Übersicht lesen weiter nur die gespeicherte
  Flotten-Pause. Eine nur abgeleitete Pause kann es in 1.53.0 nicht geben (nichts wird
  ausgeführt), ab C2 schon.
- Bestätigen eines Schutzschalters hat noch keine Route (kommt mit dem Schreibweg).
- Die Sicht wird bei jedem Aufruf neu gebaut (Aufwand linear in der Zahl der Datensätze,
  höchstens die Grenze des Speichers): einmal je Plan, die Route `plans` baut sie also bis zu
  einmal je offenem Datensatz, dazu einmal je Router für `effective_mode` in der Übersicht
  (Review PR #91, P3-4). **C2** baut sie einmal je Anfrage und gibt sie weiter.
- **Seit C2-G erledigt:** der Tab „Self-Healing“ zeigt den Block `escalation` der Übersicht; früher zeigte er ihn nicht
  an (Schutzschalter je Schlüssel, abgeleitete Flotten-Pause, was auf einen Administrator
  wartet). In 1.53.0 sieht ein Administrator davon nur die Sperrgründe im Plan eines
  Datensatzes; der Block steht in der Antwort der Route `overview`. Braucht Texte, einen
  Render-Test und ein neues Bundle mit neuer `_PANEL_VERSION`.

## 11. HTTP-API, Entitäten, Ereignisse, Dienste

Geplant: Routen unter `/api/openwrt_router/enterprise/selfhealing/v1/` (`overview`,
`actions`, `actions/{id}`, `history`, `settings`, `plans`, `…/preflight`,
`…/request-approval`, `…/approve`, `…/reject|defer|cancel|escalate|acknowledge`,
`…/rediagnose`, `…/execute`, `audit`), schreibend nur für Administratoren, Rumpf höchstens
8 KiB, nur bekannte Schlüssel, Fehler wiederholen nie die Eingabe. Kein Endpunkt nimmt einen
Befehl, Pfad, Host oder freien Text an, der den Router erreicht.

Entitäten nur lesend (Flotten-Modus, aktive Aktionen, offene Freigaben, Erfolge und
Fehlschläge 30 Tage, letztes Ergebnis, „Auto-Heal an“ als Binärsensor, Modus je Router); sie
kommen in den unique_id-Snapshot. Ein Bus-Ereignis `openwrt_router_remediation_event` ohne
Adressen. **Keine Dienste.**

**Stand heute (C1):** fünf **lesende** Routen. Keine schreibende Route, kein Dienst. Seit
Paket K1 dazu die lesenden Entitäten und das Bus-Ereignis (Abschnitte 11.1 und 11.2).

| Route (GET) | Recht | Inhalt |
|---|---|---|
| `…/v1/overview` | Administratoren; andere Benutzer nur, solange ein Eintrag das Panel für alle öffnet, und dann nur Zähler | Stand, `release_mode: observe_only`, `write_path: false`, `automatic_rollback: not_available`, Zähler je Zustand, Flotten-Pause und -Hold, `last_activity` (letzter Übergang eines Datensatzes; für andere Benutzer auf die Minute abgerundet); für Administratoren dazu je Router Modus (eingestellt/geltend), `loaded` (in der Engine, aktiviert und `LOADED`), Hold, offene Datensätze und wartende Vorfälle |
| `…/v1/actions` | nur Administratoren | Datensätze, neueste zuerst; Filter `router_id`, `state` (Liste), `open` 0/1; `limit` 1–200 (Standard 50), `offset` bis 10 000 |
| `…/v1/actions/{action_id}` | nur Administratoren | ein Datensatz mit ganzem Verlauf, Hold des Routers, geltender Modus |
| `…/v1/settings` | nur Administratoren | Schalter, Einstellungen des Speichers, feste Grenzen |
| `…/v1/plans` | nur Administratoren | was die Entscheidungsschnittstelle vorschlagen würde und was blockiert (`router_id`, `action_id`); legt nichts an, ändert nichts, keine Freigabe. Geplant werden nur Datensätze der festen Liste `PLANNED_ACTION_TYPES`: `observe.evaluate` und – ab 1.59.9 – `service.restart` (der Neustart, der auf Freigabe wartet; der Tab zeigt „Freigeben …“ nur mit diesem Plan und seinem `blocked_by`) |

Reihenfolge der Prüfungen wie bei den Schwester-Routen: 401 ohne Anmeldung (HA), 403 für
fehlende Rechte (vor allem anderen), 410 solange die Panel-Ansicht aus ist, 503
`not_running` ohne laufende Engine, dann kein Rumpf (4 KiB-Grenze von `read_body`) und die
strenge Abfrage (nur bekannte Schlüssel, je einmal, höchstens 64 Zeichen, Kennungen nach
Muster); ein 400 nennt Feld und Grund, nie die Eingabe. Fehler haben feste Texte und
`Cache-Control: no-store`; ein 500 wird nur mit Typ und Stelle geloggt. Die Routen werden
erst mit dem ersten Start der Engine registriert (Schalter von Anfang an aus: keine Route);
wird später ausgeschaltet, antworten sie 503 und lesen nichts. Zeichenketten von außen
(Vorfallart, Ursachencode) stehen nur als JSON-Daten im Rumpf und nur, wenn das Modell sie
als Code annimmt.

**DECIDED (C1):** Die Übersicht folgt den Rechten der Time-Machine-Zeitleiste und der
Übersicht des Security Centers (maskierte Kurzfassung, Abschnitt 13); alles, was Router,
Vorfälle, Ursachen oder Modi je Router nennt, ist nur für Administratoren, weil es mehr zeigt
als die vorhandenen lesenden Enterprise-Routen Nicht-Administratoren zeigen. Die geplanten
Routen `history` und `…/preflight` sind in C1 in `actions/{id}` (Verlauf) und `plans`
(Vorschau) enthalten.

### 11.1 Entitäten (`heal_entities.py`, Paket K1)

Nur **Sensoren und ein Binärsensor**; kein Knopf, kein Schalter, kein Dienst. Jeder Wert kommt
aus dem Speicher der laufenden Engine (Datensätze, Einstellungen, Schleifenschutz). Kein
Router-Aufruf, kein Lesen von der Platte, keine Änderung am Speicher: die Sicherheitszeit ist die,
die die Engine zuletzt beobachtet hat (`store.loop.clock.safe`), nie ein neues `store.now()`. Die
Entitäten pollen nicht (`should_poll` aus); sie schreiben ihren Zustand, wenn das Journal das
Signal `openwrt_router_self_healing_update` schickt (nach jedem Zustandswechsel, nachdem Router
hinzugekommen sind oder einer entladen wurde, und bei jedem Takt der Engine, also spätestens alle
300 s). Ohne das Signal nach dem Hinzufügen stand der Flotten-Modus nach jedem Start bis zum
nächsten Takt auf unbekannt (Review PR #86, P3-1). Ohne laufende Engine sind sie nicht verfügbar.

| unique_id | Art | Wert |
|---|---|---|
| `openwrt_router_fleet_self_healing_mode` | Sensor, Aufzählung `observe`/`approval`/`auto_heal`/`mixed` | geltender Modus der geladenen Router, `mixed` bei verschiedenen; unbekannt ohne geladenen Router oder wenn ein Router unbekannt ist |
| `openwrt_router_fleet_remediation_active` | Sensor, Zahl | Datensätze nicht im Endzustand |
| `openwrt_router_fleet_remediation_pending` | Sensor, Zahl | Datensätze in WAITING_APPROVAL |
| `openwrt_router_fleet_remediation_succeeded_30d` | Sensor, Zahl, Attribut `window_days: 30` | in den letzten 30 Tagen mit RESOLVED beendet |
| `openwrt_router_fleet_remediation_failed_30d` | Sensor, Zahl, Attribut `window_days: 30` | in den letzten 30 Tagen in einem anderen Endzustand beendet, **nachdem** eine Ausführung begann (abgelehnte oder abgebrochene Vorschläge sind keine Reparatur) |
| `openwrt_router_fleet_remediation_last_result` | Sensor, Aufzählung `resolved`/`rejected`/`cancelled`/`escalated`/`manual_recovery_required`/`rolled_back` | Endzustand des zuletzt beendeten Datensatzes; Attribute `action_id`, `router_id`, `action_type`, `incident_type`, `ended_at` (nicht im Recorder) |
| `openwrt_router_fleet_auto_heal_enabled` | Binärsensor | Auto-Heal gilt auf mindestens einem Router; unbekannt, wenn ein Router unbekannt ist und keiner Auto-Heal hat |
| `<entry_id>_self_healing_mode` | Sensor, Aufzählung `observe`/`approval`/`auto_heal`, Diagnose, am Router-Gerät | geltender Modus dieses Routers; Attribute `router_id`, `configured_mode`, `held`, `fleet_paused`, `module_enabled` |

- Die Flotten-Entitäten haben kein Gerät und gibt es einmal je HA-Instanz. **Gastgeber:** wenn
  die Engine startet (oder der bisherige Gastgeber weg ist), wählt `heal_entities` unter den
  Einträgen, deren Plattform `sensor` (bzw. `binary_sensor`) schon ihr `async_add_entities`
  angeboten hat, den mit der kleinsten Eintragskennung. Dort bleiben sie, bis dieser Eintrag
  entladen wird – auch wenn später ein Eintrag mit kleinerer Kennung dazukommt. Dann übernimmt
  der kleinste übrige anbietende Eintrag (gleiche unique_id). Ein abgeschalteter Eintrag bietet
  nichts an und wird nie Gastgeber.
- Die Präfixe `openwrt_router_fleet_self_healing_*`, `openwrt_router_fleet_remediation_*`,
  `openwrt_router_fleet_auto_heal_*` und das Suffix `_self_healing_mode` kommen sonst nicht vor;
  der Snapshot (`EXPECTED_SELF_HEALING`, 8 Kennungen) hält sie fest, und die 130 vorhandenen
  bleiben unverändert.
- **Lebenslauf:** Die Plattformen `sensor` und `binary_sensor` jedes Eintrags bieten ihr
  `async_add_entities` an; angelegt wird, sobald die Engine läuft (Schalter
  `self_healing_enabled` an, Standard). Ausgeschaltet stoppt die Engine, und die Entitäten werden
  aus dem Entitätsregister entfernt. Mit dem Schalter aus beim Start entsteht keine. Ist der
  Schalter an und die Engine läuft nur noch nicht (Neustart), wird nichts entfernt. Ein fehlendes
  Entitätsregister wird nie angelegt.
- **Unbekannt bleibt unbekannt:** ein Fehler beim Lesen gibt `unknown`, nie einen erfundenen
  Wert; eine unbekannte Sicherheitszeit gibt einen unbekannten Modus.
- **Grenze der 30-Tage-Zähler:** Der Speicher verdrängt die ältesten beendeten Datensätze, wenn
  er voll ist (Abschnitt 5). Hat er das getan und liegt kein behaltener beendeter Datensatz vor dem
  Fenster, sind beide Zähler unbekannt. Der Zähler der Verdrängungen (`evicted_terminal`) wird
  nicht gespeichert: nach einem Neustart weiß die Engine nicht mehr, dass vorher verdrängt wurde,
  und die Zähler können dann zu klein sein (QUESTION K1-5, Abschnitt 16).
- **Sprache:** Namen und Zustandstexte stehen in `strings.json`, `translations/en.json` und
  `translations/de.json` (`translation_key`, `has_entity_name`).

### 11.2 Bus-Ereignis (`heal_journal.py`, Paket K1)

Ein Ereignistyp: `openwrt_router_remediation_event`, gefeuert mit `hass.bus.async_fire` und
`EventOrigin.local`, nur für Übergänge im eigenen Speicher der Engine. Das Journal hört auf kein
Ereignis und feuert nie eines weiter, das von außen kam.

| `state` | Übergang |
|---|---|
| `proposed` | → PROPOSED |
| `approval_required` | → WAITING_APPROVAL |
| `started` | → EXECUTING |
| `succeeded` | → RESOLVED |
| `failed` | → FAILED |
| `rollback_started` | → ROLLING_BACK |
| `rollback_failed` | ROLLING_BACK → MANUAL_RECOVERY_REQUIRED |
| `manual_recovery_required` | → MANUAL_RECOVERY_REQUIRED (von anderswo) |
| `escalated` | → ESCALATED |

Andere Übergänge (DETECTED, ANALYZED, PREFLIGHT, APPROVED, REJECTED, CANCELLED, VERIFYING,
ROLLBACK_PENDING, ROLLED_BACK) feuern kein Ereignis; ob sie einen Audit-Eintrag schreiben, regelt
Abschnitt 12.1. In 1.53.0 (nur Observe) kommt nur `proposed` vor.

Nutzdaten, genau diese 14 Schlüssel: `action_id`, `action_type`, `actor` (Akteursart),
`device_id` (HAs Gerätekennung des Routers, `None` wenn unbekannt), `from_state`, `incident_id`,
`incident_type` (nur ein Typ, den Network Intelligence kennt, zur Laufzeit aus `net_rules`
gelesen: Schwellen mit Regelart plus die zwei Änderungstypen der Netzwerkdiagnose; sonst wörtlich
`unknown_type`, nie durchgereicht; Review PR #86, P3-6; gilt auch für Audit und das Attribut des
letzten Ergebnisses), `outcome` (Ergebnis der Entscheidung, nur beim neuesten Verlaufseintrag),
`reason` (Code des Übergangs), `risk_class` (nur beim neuesten Verlaufseintrag), `router_id`
(Kennung des Core), `state`, `to_state`, `ts` (Zeit des Übergangs). **Nie** eine Adresse, ein
Host- oder Client-Name, ein Geheimnis oder ein Konfigurationsinhalt.

Rate: höchstens **30 Ereignisse in jeder Spanne von 60 s** (gleitendes Fenster auf der
monotonen Uhr); die übrigen werden verworfen und gezählt (`events_suppressed`), ihr
Audit-Eintrag wird trotzdem geschrieben.

**DECIDED (K1):** Das Ereignis trägt `device_id` (HAs undurchsichtige Kennung, wie die
Doku zu Integrations-Ereignissen empfiehlt), nicht die Eintragskennung.

## 12. Time Machine, Audit, Security Center, KI-Berater

Geplant:

- **Audit:** Präfix `self_healing.` mit Modul `self_healing`, Ereignisse für jeden Schritt ab
  dem Vorschlag, Pflichtereignisse ab der Freigabe. Den Anteil am Audit-Kontingent (siebtes
  Modul) und die Gesamtgröße passt ein späteres Paket an (K2, QUESTION K1-2), nicht Paket B
  und nicht K1.
- **Time Machine:** Marken `remediation_event` aus den echten Audit-Zeitpunkten, keine
  erfundenen Ereignisse; „vorher/nachher“ aus den eigenen Messungen der Aktion.
- **Security Center:** eine offene Erkennung am Router oder seinem Management-Weg heißt
  **Not Safe**; das Security Center legt ein Veto ein, nie umgekehrt. Sicherheitsrelevante
  Dienste stehen nicht im Katalog.
- **KI-Berater:** nur eine Schnittstelle; Rat ändert nie Risiko, Richtlinie, Modus, Allowlist
  oder Freigabe.

**Stand heute (Paket K1):** Audit mit eigenem Anteil, Time Machine (über das Audit) und das
Security-Veto sind gebaut; eine eigene Time-Machine-Quelle nicht (QUESTION K1-1, Abschnitt 16);
KI-Berater nicht. In `core_models.py` ändern sich nur `AUDIT_MAX_EVENTS` und
`AUDIT_SHARED_MODULES` (Abschnitt 12.1).

### 12.1 Audit (`heal_journal.py`)

- **Was ins Audit geht** (Review PR #86, P2-1, `AUDITED_STATES`): der Wechsel nach PROPOSED, nach
  WAITING_APPROVAL, jeder Wechsel in einen Pflichtzustand (ab der Freigabe) und jeder Wechsel in
  einen Endzustand – je Übergang genau ein Eintrag. **Nicht** ins Audit gehen DETECTED, ANALYZED
  und PREFLIGHT: sie stehen nur im eigenen Verlauf des Datensatzes (`history`), aus dem die
  Routen `actions/{id}`, die Entitäten und später das Dashboard lesen. Ein Vorfall in Observe
  kostet damit **höchstens zwei Einträge** (Vorschlag und das eine Ende, etwa CANCELLED mit
  `incident_cleared` oder `incident_gone`; Test
  `test_an_observe_incident_writes_at_most_two_audit_entries`). Vorher waren es vier, und jeder
  Audit-Eintrag erzeugt beim Core zusätzlich ein `openwrt_router_core_event` und eine
  Logbuch-Zeile.
- **Wann:** das Journal vergleicht nach jedem Vorfall, jedem Takt, dem Start und jedem
  hinzugekommenen Router die Länge des Verlaufs jedes Datensatzes mit der zuletzt gesehenen und
  behandelt jeden neuen Verlaufseintrag einmal. Ein Takt ohne Übergang und eine Entscheidung, die
  nichts ändert, schreiben nichts. Beim Start gelten die gespeicherten Längen als gesehen; nur den Eintrag, den die
  Neustartregel einem unterbrochenen Datensatz anhängt, schreibt es (`LoadResult.recovered`).
  Neue Einträge werden nach (Zeit, Kennung, Stelle) geordnet geschrieben.
- **Typ** `self_healing.action_<zustand>` (ein Typ je Zustand, 17), Quelle und Modul
  `self_healing`, Akteur `Actor.for_module("self_healing")` (die Akteursart des Übergangs steht
  in den Daten), `correlation_id` die Kennung des Datensatzes, `incident_ref` die Vorfall-Kennung,
  wenn der Core sie als Kennung annimmt.
- **Daten**, genau diese 12 Schlüssel: `action_id`, `action_type`, `actor`, `at` (Zeit des
  Übergangs), `delayed`, `from_state`, `incident_id`, `incident_type`, `outcome`, `reason`,
  `risk_class`, `to_state`. Nur Codes, Kennungen und Zahlen; die Maskierung des Core lässt sie
  stehen (Test). Die Zeit des Audit-Eintrags ist die Zeit des Schreibens (der Core nimmt keine
  andere); die Zeit des Übergangs steht in `at`.
- **Schwere und Ergebnis** je Zustand fest (`AUDIT_LEVEL`): `info` bis APPROVED/RESOLVED,
  `warning` für FAILED, ROLLBACK_PENDING, ROLLING_BACK, ROLLED_BACK, ESCALATED, `critical` für
  MANUAL_RECOVERY_REQUIRED. **Pflichttypen** (nie dedupliziert) sind alle Zustände ab der
  Freigabe (11 Typen); **sicherheitsrelevant** sind EXECUTING und ROLLING_BACK.
- **Präfix:** `self_healing.` wird beim Binden der Engine an den Core registriert
  (`register_event_prefix`, `register_audit_mandatory_types`), beim Stoppen wieder abgemeldet; die
  Einträge bleiben im Audit. **Abstimmung mit Paket K2** (`heal_guard.py`, PR #85, parallel
  gebaut): K2 registriert für **denselben** Modulnamen `self_healing` das engere Präfix
  `self_healing.manual.` und schreibt `self_healing.manual.action` (Drücken eines vorhandenen
  Knopfs oder Schalters). Die Typen von K1 liegen alle unter `self_healing.` außerhalb von
  `.manual.` (Test). Beide Präfixe bestehen nebeneinander, in jeder Reihenfolge; der Entferner des
  einen nimmt dem anderen nichts weg; beide zählen als ein Modul (ein Anteil). Test mit dem echten
  Core: `test_k2_manual_actions_share_the_module_and_coexist`.
- **Ohne Core** (noch nicht da, Präfix abgelehnt) warten Einträge in einer begrenzten Schlange
  (100, die ältesten fallen zuerst, gezählt) und werden beim Binden geschrieben; dann ist
  `delayed` wahr, wenn mehr als 5 s seit dem Übergang vergangen sind. Jeder Fehler wird gezählt
  (`stats()["journal"]`, Diagnose) und nur mit seinem Typ geloggt; nichts wirft in die Engine.
- **Anteil am Kontingent:** Self-Healing ist das siebte Modul im allgemeinen Ring (neben
  config_manager, net_diagnostics, security_center, time_machine, traffic_analytics, wifi_rf).
  Mit 100 je Modul und 400 für den Core hätten die garantierten Anteile 1100 von 1000 Einträgen
  ergeben. **Seit K1:** `AUDIT_MAX_EVENTS` = 1100 und `AUDIT_SHARED_MODULES` = 7
  (`core_models.py`); `AUDIT_MODULE_SHARE` (100) und `AUDIT_CORE_SHARE` (400) bleiben. Kein
  Eigentümer verliert garantierte Einträge; der Ring hält 100 Einträge mehr. Der Sicherheitsring
  ist unverändert (Core 500, je Modul 100, alle Module zusammen 500). Tests:
  `test_the_ring_fits_seven_module_shares_and_the_core` (Konstanten wörtlich) und
  `test_every_owner_keeps_its_full_share_with_self_healing` (alle sieben Module und der Core
  genau an ihrem Anteil füllen den Ring ohne Verdrängung; weitere Einträge von Self-Healing
  kosten nur seine eigenen ältesten).
- **K2s manuelle Einträge** (`self_healing.manual.action`, echte Schreibzugriffe am Router)
  teilen sich den Anteil des Moduls `self_healing` im allgemeinen Ring. Damit Observe-Einträge
  sie nicht verdrängen, schreibt K2 sie sicherheitsrelevant (Sicherheitsring, Entscheidung des
  Koordinators; K2s Code ändert K1 nicht). Test
  `test_a_flood_keeps_every_share_and_the_security_relevant_manual_entry`: ein solcher Eintrag,
  dann 5000 Einträge von K1 auf vollem Ring – der manuelle Eintrag, die 400 des Core und die 100
  jedes anderen Moduls bleiben. **Grenze:** ab dem Schreib-Release schreibt auch K1
  sicherheitsrelevante Einträge (EXECUTING, ROLLING_BACK) unter demselben Modul; sie teilen sich
  dann im Sicherheitsring dessen Quote von 100 mit K2 (K1-7: entschieden und mit C2-F umgesetzt, seitdem haben
  die Drücke einen eigenen Modulnamen). Seit dem Merge von K2 läuft der Druck in diesem Test
  über K2s echten Weg (`heal_guard.async_manual_action`), die Flut über echte Einträge des
  Journals (`self_healing.action_proposed`, `…_cancelled`).

### 12.2 Time Machine

**Wahrheit oder unbekannt:** Die Time Machine zeigt die Audit-Einträge von Self-Healing über ihre
vorhandene Quelle `core_audit` als Marken der Art `audit_event` (nur für Administratoren), mit dem
Titel `core_audit.<typ>` und der Zeit des Audit-Eintrags. Das gilt für die Übergänge der
Datensätze (`self_healing.action_<zustand>`, K1) **und** für das Drücken vorhandener Knöpfe und
Schalter (`self_healing.manual.action`, K2); `tm_sources._MODULE_KINDS` nennt das Präfix
`self_healing.` ausdrücklich mit der Art `audit_event` (der Test nimmt den Typ wörtlich,
`heal_guard.py` wird nicht importiert). Keine
erfundenen Zeiten, keine eigenen Ereignisse; ein Test mit dem echten Core belegt die Marken.
`tm_sources.py` bekommt nur diese Zeile: eine eigene Quelle oder Art `remediation_event` braucht Texte und
Tabellen im Frontend (die Tests `test_tm_panel_texts_v1500` und `test_tm_modules_v1520` binden
beides aneinander), also Paket J (QUESTION K1-1). „Vorher/nachher“ aus den eigenen Messungen
gibt es erst mit Paket H.

### 12.3 Security-Veto (`HealEngine.open_security_findings`)

Die Zahl offener Erkennungen ist ein **Fakt der Engine** (`DecisionContext.open_security_findings`)
und geht in `RiskContext` vor jedem Wert einer Faktenquelle; eine Faktenquelle kann Erkennungen
weder verstecken noch erfinden.

- Gezählt werden Erkennungen mit Status `open` oder `confirmed`, jede Schwere, am Router **und
  alle ohne Router** (Flotte); dieselbe Zählung wie `heal_preflight`, nie lockerer.
  **Funde zu einem einzelnen Client** (`trust_suspicious`, `wifi_multi_ap_auth`) tragen keinen Router,
  weil der Client wandert. Sie sperren deshalb absichtlich an **allen** Routern, auch wenn die
  Reparatur mit dem Client nichts zu tun hat (Entscheidung vom 2026-12-27). Gründe: Der gemeldete
  Router des Clients kann veraltet sein, ein verdächtiges Gerät betrifft das ganze Netz, und eine
  Reparatur könnte Spuren des Problems verwischen. Der Preis ist gering: Die Reparatur wartet,
  bis ein Mensch den Fund im Security Center geprüft und geschlossen hat.
  **K1-6:** der Eigentümer hat die Wahl der Wartungssitzung überlassen; sie hat entschieden:
  seit C2-F sperrt das Veto Schreiben erst ab Schwere `warning` (eine nur informative
  Erkennung sperrt dann nicht mehr); bis dahin sperrt jede Erkennung jeder Schwere, wie gebaut.
- Mehr als 0 → **Not Safe**; der Datensatz bleibt eine Empfehlung (RECOMMENDED, READ_ONLY).
- **Security Center aus**, nicht geladen, nicht bereit, keine lesbare Liste, eine unlesbare
  Erkennung, ein Fehler beim Import oder Lesen → **unbekannt** (`None`, nie 0). Unbekannt zählt
  als hohes Risiko und sperrt damit jedes Schreiben; ein Modul, das aus ist, sagt nicht „nichts
  gefunden“.
- Nur aus dem Speicher des Security Centers, kein Router-Aufruf, wirft nie.

## 13. Dashboard „Self-Healing Center“

Geplant: Tab `selfhealing` mit Übersicht (Modus je Router, laufende Aktionen, offene
Freigaben, Schutzschalter, Flotten-Pause und dauerhaft die Zeile „Automatischer Rollback: auf
dieser Plattform nicht verfügbar“), Warteschlange, Aktionsdetail (Analyse, Plan, Prüfliste,
Sicherungsverweis oder „nicht nötig: keine Konfigurationsänderung“, Risiko, Verlauf, vorher und
nachher, Rollback-Aussage), Freigabe-Ablauf (Knöpfe nur für verfügbare Aktionen) und Verlauf.
Andere Benutzer sehen eine maskierte Kurzfassung ohne Knöpfe.

**Stand heute (Paket J):** der Tab „Self-Healing“ unter Enterprise (Reihenfolge 35, nach
Netzwerkdiagnose, vor WiFi Intelligence), **nur lesend**. Er ruft ausschließlich die fünf
GET-Routen aus Abschnitt 11 auf und hat keinen Knopf, der etwas ändert (kein Freigeben,
Ausführen, Aufheben, Pausieren, kein Moduswechsel); Freigabe-Ablauf und Warteschlange mit
Knöpfen kommen erst mit einem Schreibweg. Code in
`frontend/topology/src/enterprise/selfhealing/`, `_PANEL_VERSION` `20261130-selfhealing2` (Nacharbeiten aus dem zweiten Review von PR #84 und
PR #86; vorher `20261127-selfhealing1`).

Von oben nach unten:

- **Hinweis, immer oben** (auch beim Laden, bei Fehlern und ausgeschaltet): „Nur beobachten –
  diese Version ändert nie etwas an einem Router.“ Meldet der Server je etwas anderes als
  `observe_only` und `write_path: false`, steht das darunter.
- **Übersicht:** Kacheln aus `counts.by_state` (offen, laufend, wartende Freigaben, erfolgreich,
  fehlgeschlagen, ohne Aktion abgeschlossen), letzte Aktivität, Zahl der Datensätze und Router,
  wartende Vorfälle, die Zeile zum automatischen Rollback.
- **Router und Modus:** Flotten-Pause und Flotten-Hold mit Grund und Restzeit; je Router
  eingestellter und geltender Modus (mit dem Grund, den der Server erkennen lässt), Hold mit
  Grund und Ende, geladen, offene Datensätze. Router heißen wie in den anderen Tabs „Router
  xxxxxx“ (die Routen senden nur `rtr_`-Kennungen).
- **Datensätze:** alle Datensätze (höchstens 200, neueste zuerst; Hinweis, wenn es mehr gibt),
  Filter Alle/Offen/Abgeschlossen und Router im Browser. Je Zeile Zeit, Zustand, Vorfallart,
  Router, Ursache, Entscheidung, Aktion und Risikoklasse.
- **Ein Datensatz** (aufgeklappt unter seiner Zeile, lädt `actions/{id}` und
  `plans?action_id=`): Vorfall und Ursache, Entscheidung mit Beiträgen zur Konfidenz,
  Erklärung der Richtlinie (Ergebnis, Gründe, Risiko, Auswirkung, Wiederherstellung, Erlaubnis
  des Gates, unbekannte Fakten), der Kandidat mit dem Etikett **„Kandidat – nicht ausgeführt“**
  (oder der Satz, dass der Server keinen nennt – im Live-Betrieb von 1.53.0 der Normalfall),
  „Was würde blockieren“ (Blocker des Plans, außerhalb der Planung nur `blocked_by`, und
  gespeicherte Vorabprüfungen), während `verifying` der Kasten „Nachprüfung läuft“ (frühestes
  Urteil ab dem Verlaufseintrag, Beginn, Vorher-Messung ja/nein), Zähler
  (Wiederöffnungen, Ausführungsversuche, frühere Versuche laut Richtlinie, Schritte im
  Verlauf), der Verlauf und die übrigen Felder (Freigabe, Sicherung, Rollback, Nachprüfung,
  Bauteile).
- **Einstellungen (nur Anzeige):** Schalter, Modul im Speicher, Grenzen und Aufbewahrung.

Regeln: Was der Server nicht oder nicht als Code sendet, steht als „unbekannt“ (nie 0, „nein“
oder grün). Ein fehlgeschlagener Abruf zeigt einen Fehler mit „Erneut versuchen“. Scheitert ein
späteres Aktualisieren, bleibt die frühere Antwort sichtbar, aber gestrichelt gerahmt und mit
„Veraltet – Aktualisieren fehlgeschlagen (Grund). Die Werte unten sind vom <Stand> und können
veraltet sein.“ – je Teil (Übersicht mit Routern, Liste, Einstellungen, offener Datensatz).
„Noch nichts beobachtet“ ist ein eigener, freundlicher Zustand, aber nur bei `total: 0` und
leerer Liste.

Nie ein ruhiger Zustand aus einer kaputten, unvollständigen oder alten Antwort:

- Eine 2xx-Antwort ohne JSON oder in falscher Form (Übersicht ohne `status`/`counts`, `actions`
  oder `plans` keine Liste, `settings` kein Objekt, ein Datensatz ohne gültige `action_id` oder
  mit fremder Kennung) ist ein Fehler `invalid_body` („Die Antwort … war nicht lesbar“), keine
  leere Antwort.
- Zeilen der Liste ohne gültige Kennung zählt der Tab („n Datensätze nicht lesbar“); passt
  `total` nicht zu den gelieferten Zeilen oder fehlt es, steht das da.
- Fehlt ein Schlüssel ganz (Sperre des Routers, Playbook, Sicherung, Nachprüfung, geplante
  Änderung, Bauteile), heißt es „unbekannt“; „keine“ nur, wenn der Server ausdrücklich `null`
  oder eine leere Liste sendet.
- Liefert `plans` für den Datensatz keinen Plan, heißt es „kein Plan in der Antwort“ (nicht
  „kein Kandidat“); „kein Kandidat“ nur, wenn ein Plan mit Erklärung keinen nennt.
- Ein unbekannter `status` der Übersicht und unbekannte Zustände in `counts.by_state` stehen roh
  mit ihrer Zahl da. Eine Zahl in `counts.by_state`, die keine ganze Zahl ab 0 ist, zählt der Tab
  („n Zahl(en) nach Zustand nicht lesbar“); „(alle anderen: 0)“ und „in keinem Zustand ein
  Datensatz“ nur, wenn alle 17 Zustände gelesen wurden, sonst „unbekannt: …“ mit den Zuständen
  ohne lesbare Zahl. Fehlt einem Administrator die Router-Liste, steht genau das da (nicht „nur
  für Administratoren“).
- Zähler der Übersicht, offene Datensätze je Router und `total` der Liste: eine negative Zahl
  ist unlesbar („unbekannt“). Fehlt `routers_held`, heißt es „davon gesperrt: unbekannt“.
  Router-Zeilen ohne gültige Kennung zählt der Tab wie unlesbare Datensätze („n Router-Zeile(n)
  nicht lesbar“).
- Fehlt `cause`/`cause_code`, heißt die Ursache „unbekannt“; „keine Ursache gemeldet“ nur bei
  `null`. Fehlt `blockers`, steht „unbekannt – nicht in der Antwort“; „Der Server nennt nichts,
  das sperrt.“ nur bei `null` oder leerer Liste; unlesbare Blocker werden gezählt.
- Fehler des Datensatzes und des Plans gelten nur für den Datensatz, zu dem sie kamen; ein
  anderer aufgeklappter Datensatz zeigt „wird geladen“, nie den Fehler des vorigen.
- Scheitert nach einer Antwort „ausgeschaltet“ ein Aktualisieren, bleibt der Kasten
  „ausgeschaltet“ sichtbar, aber als „Veraltet“ markiert; der Grund steht einmal.
- Fehlt der Richtlinie die Angabe `open_security_findings` (Paket K1: das Security Center ist
  aus, nicht bereit oder seine Erkennungen sind nicht lesbar), sagt eine Zeile unter dem Risiko,
  dass vom Security Center keine Antwort vorliegt und der Kandidat deshalb nicht bewertet werden
  kann, und dass eine neue Netzwerkdiagnose daran nichts ändert. Dass es aus ist, behauptet der
  Tab nicht; `next_step` der Richtlinie zeigt er nicht an.
- Jeder Modus außer Beobachten trägt den Zusatz „In dieser Version wird trotzdem nichts
  ausgeführt.“; eine Sperre mit Grund „Ausgang einer Aktion unbekannt“ oder „eskaliert“ den
  Satz, dass diese Version keine Aktion ausgeführt hat und die Sperre aus dem gespeicherten
  Zustand stammt.

Abruf: ein Ladevorgang zur Zeit mit einem `AbortController` (`shLoader.ts`); ein Abruf alle
60 s startet nicht, solange einer läuft; „Aktualisieren“ oder ein neuer Datensatz bricht den
laufenden ab, Verlassen des Tabs bricht ab und meldet nichts mehr. Jede Anfrage endet nach
30 s (`timeout`) – kein anderer Tab hat eine Frist, 30 s ist eine eigene Entscheidung. Modul aus (`module_disabled`), 503 `not_running` und 404 ohne
Route zeigen den Kasten „ausgeschaltet“ mit dem Weg zum Schalter. Nicht-Administratoren sehen
nur die Übersicht der Zahlen (der Tab fragt für sie keine andere Route an); 403 heißt „Nur für
Administratoren“. Alle Gründe kommen aus **einer** Tabelle im Frontend (`shTexts.ts`, Kopie
von `heal_policy.REASON_TEXT_DE` plus Blocker-, Verlaufs-, Hold- und Pausengründe; ein Test
vergleicht sie mit den Python-Quellen); ein unbekannter Code wird roh gezeigt. Die Texte
`texts_de` des Servers nutzt der Tab nicht. Abruf beim Öffnen, mit „Aktualisieren“ und danach
höchstens alle 60 s, nur solange die Seite sichtbar ist; ein anderer Tab ist nicht eingehängt
und fragt nichts. Das Panel ist nur dunkel; ein helles Design gibt es nicht.

**Bekannte Lücken der lesenden Routen** (der Tab zeigt sie als „unbekannt“ oder gar nicht;
geplant für ein späteres Paket): Anzeigenamen der Router, Zahl blockierter riskanter
Aktionen, Versuche je Router in 24 h, Restzeit der Abklingzeit, ein Verlauf mit eigenen
Filtern über alle Datensätze. Den Block `escalation` der Übersicht (Paket I) liefert die Route
schon, der Tab zeigt ihn in 1.53.0 nicht an (seit C2-G angezeigt, Abschnitt 10.4).

Nur lesend ist vierfach geprüft: jede Anfrage ist GET ohne Rumpf; jedes anklickbare Element
aller gerenderten Zustände steht auf einer festen Liste (Aktualisieren, Erneut versuchen,
Details anzeigen/schließen, die drei Filter und die Router-Auswahl); jeder DOM-Ereignis-Handler
in den Quellen des Tabs sitzt an einem Knopf, einem Filter-Chip oder der Router-Auswahl (die
gerenderte Seite verrät einen Handler an `span`, `li` oder `div` nicht; `shApi.test.mjs`); die mitgenutzten Module
(`wifiLogic.ts`, `utils/format.ts`, `registry.ts`) nennen keine schreibende Methode und keinen
Netzaufruf; im gebauten Bundle stehen genau so viele `"POST"`/`"PUT"`/`"DELETE"`/`"PATCH"` wie
auf `main` vor dem Tab (12/0/0/0), dazu zwei `"GET"` des Tabs (`shBundle.test.mjs`).

Die Beispielantworten der Frontend-Tests (`shFixture.json`) erzeugt und prüft
`tests/test_sh_panel_fixture_v1530.py` aus den echten Routen gegen eine Test-Engine
(`SH_WRITE_FIXTURE=1` erzeugt sie neu). Die Konfidenz eines Datensatzes ist die seiner
Entscheidung; die Erklärung in `plans` bewertet mit den Fakten von jetzt und kann davon
abweichen – der Tab beschriftet beides so.

## 14. Bedrohungsmodell

| Bedrohung | Gegenmaßnahme | Stand heute |
|---|---|---|
| Nicht-Administrator oder Automation löst ein Schreiben aus | Guard, schreibende Routen nur für Administratoren, keine Dienste, nur lesende Entitäten | **teilweise**: seit K1 nur Sensoren und ein Binärsensor, kein Knopf, kein Schalter, kein Dienst (statischer Test); schreibende Routen nur für Administratoren mit Login-Sitzung, durch den Riegel gesperrt (C2, Abschnitt 18.3) |
| Freigabe wiederholt, doppelt ausgeführt | einmalige Schreiberlaubnis, Idempotenz, Prüfsumme | **teilweise**: das Modell lässt EXECUTING nur einmal zu; der Speicher gibt bei gleicher Idempotenz-, Aktions-, Vorfall- oder Bauteilkennung die vorhandene Aktion zurück, lehnt eine Idempotenz-Kennung ohne Datensatz ab, und die Eingaben dieser Prüfung sind eingefroren |
| Zustand ändert sich zwischen Freigabe und Ausführung | `binding_hash` mit Fingerabdruck, letzte Vorabprüfung | Funktion `binding_hash()` vorhanden; Bindung und Fingerabdruck sind nach der Planung unveränderlich |
| Engine repariert eigene Nebenwirkungen | Kennzeichnung eigener Aktionen, Schutzschalter, Versuche, Pause, eine Aktion gleichzeitig | **teilweise**: der Speicher hält Abklingzeit, Versuche und offene Schutzschalter beim Ausführen ein; die Logik, die Schutzschalter öffnet und die Flotte pausiert, ist gebaut (`heal_policy.record_outcome`, Paket D), aber noch nicht aufgerufen (Ausgänge mit I); seit Paket X lehnt der dauerhafte Schritt in der Flotten-Pause ab |
| Automatischer Eingriff nur wegen zeitlicher Nähe | `temporal_only` muss ausdrücklich `False` sein, sonst Insufficient Evidence | **gebaut** in der Richtlinie (Abschnitt 9.3) |
| Risiko 3 über einen allgemeinen Schalter oder eine Allowlist erlaubt | Risiko 3 nie erlaubt; Allowlist nur bis Risiko 1; der Gate prüft Katalog und Parameter selbst und trifft die Entscheidung selbst | **gebaut** in der Richtlinie (Abschnitt 10.1) |
| Gefälschte oder veränderte Entscheidung (eigener Konstruktor, `dataclasses.replace`, andere Parameter als geprüft, nachträglich mit `object.__setattr__` geänderte Eingaben) | `gate()` nimmt nur den `DecisionInput`, prüft ihn mit `replace` neu und ruft `decide()` selbst; die Aktion kommt aus seiner eigenen Entscheidung; eine `ValidatedAction` gibt es nur um den Katalogeintrag selbst, mit erneuter Prüfung der Parameter; Parameter werden einmal gelesen und eingefroren | **gebaut** (Review PR #77 und Paket X, Abschnitte 7 und 10.1) |
| Faktenquelle (E/F) liefert falsche Typen oder lügt über Fakten der Engine | Typ genau `HealFacts`, erneute Prüfung, sonst „nichts bekannt“ (gezählt); Fakten der Engine gelten immer, auch unbekannt; tiefe Kopie des Kontexts (auch Hold und Allowlist), Prüfung von Datensatz, Holds und Einstellungen nach der Entscheidung (`decision_tampered`); ihr Kandidat nur in der Erklärung, mit den vom Katalog geprüften Parametern; nichts geht über PROPOSED | **gebaut** (Paket X und beide Reviews von PR #81, Abschnitt 2.1) |
| Gefälschte Meldungen treiben Zähler oder Rechenzeit | Meldung nur Auslöser; Wiederholung einer erfassten Öffnung nicht gezählt; wartende Vorfälle ohne neuen Datensatz je Takt, begrenzte Merkliste | **gebaut** (Paket X, Abschnitt 2.1) |
| Unbekannter Kontext als harmlos gelesen | jedes unbekannte Feld zählt als HOCH und nicht bewertet; unbekannter Verlauf der Versuche sperrt ein Schreiben; Schalter des Gates (`held`, `fleet_paused`, `module_enabled`) müssen echte Wahrheitswerte sein | **gebaut** (Abschnitte 9 und 10.1) |
| Versuchsgrenze am Fensterrand umgangen (zwei Versuche kurz vor und zwei kurz nach dem Ende eines festen Fensters) | gleitendes Fenster: höchstens N Versuche in jeder Spanne von 24 h; Abklingzeit nie verkürzt; offener Ausgang zählt nie als Erfolg | **gebaut** in Richtlinie und Speicher (Abschnitt 10.2) |
| Ergebnis unbekannt, die nächste Aktion verschlimmert es | Hold bis zur Freigabe durch einen Administrator | **gebaut** im Speicher (Abschnitt 5.1) |
| Wanduhr springt (NTP, RTC, Hand) | Sicherheitsuhr: monotone Zeit im Lauf, Höchstmarke der Wanduhr über Starts, im Zweifel länger warten | **gebaut** (Abschnitt 5.2); ein Start kann höchstens 900 s gewinnen |
| Erzwungene Störungen (DNS absichtlich kaputt) | höchstens 2 Versuche in 24 h, Regel „Ursache außerhalb“ | **teilweise**: die Richtlinie sperrt einen Dienst-Neustart bei `cause_outside_router` (sicher außerhalb: Not Safe, unbekannt: Insufficient Evidence); Paket F füllt den Fakt aus den Beweisdaten (Abschnitt 8.4, A) und schlägt bei True nie einen Neustart vor; aufgerufen wird es noch nicht |
| Eingeschleuste Parameter | geschlossener Katalog, geprüfte Parameter, nie SSH für Schreibzugriffe | **teilweise**: das Modell nimmt nur kurze Wörter, Zahlen und Wahrheitswerte und lehnt geheime Schlüsselnamen und schlüsselartige Werte ab; der Katalog (Paket D) nimmt nur genaue `str` aus geschlossenen Mengen, keine Unterklassen, keine Zusatzschlüssel, und wiederholt abgelehnte Werte nie; nie-Familien (Client, Firewall, VLAN, Management, Routing, Firmware, `network`, `wpad`, UCI, Shell) stehen nicht im Katalog. Kein Schreibweg vorhanden |
| HA startet mitten in einer Aktion neu | Schreiben vor dem Handeln, „unbekannt“, nie wiederholen | **gebaut**: Rücklesen, Neustartregel, Tests 22 |
| Router verloren mitten in der Aktion | `inconclusive` → VERIFYING → MANUAL_RECOVERY_REQUIRED, kein Wiederholen | Übergänge vorhanden; seit Paket H ist ein verlorener Verwaltungsweg in der Prüfung `new_fault` (eskalieren), ein `inconclusive` wird nie gutgeschrieben (Abschnitt 7.3) |
| Erfolg ohne Beweis gemeldet (fehlende, veraltete oder unbekannte Daten nach der Aktion; Vorfall „gelöst“ nur weil still oder ohne Daten; Störung, die von selbst verging, der Aktion zugeschrieben; Neustart des Routers während der Aktion) | Unbekanntes ist nie Erfolg, jede gemessene Verschlechterung gewinnt, `resolved` nur bei gemessener Lösung nach dem Start und gesehener Wirkung, Zuordnung nur bei `ok`; Wartezeiten auf der Sicherheitsuhr; Bindung an Aktion und Momentaufnahmen | **gebaut** als Logik (Paket H, Abschnitt 7.3); noch nicht aufgerufen; eine in sich stimmige Fälschung aller Felder wird nicht erkannt |
| Umgehung über vorhandene Knöpfe und Schalter | Sperre beachten, Audit | **gebaut** (Paket K2, Abschnitt 10.3): abgelehnt, solange eine laufende Aktion der Engine die Sperre hält (eine nach einem Neustart unterbrochene nicht); sonst Sperre für die Dauer des Drucks und ein Audit-Eintrag; nur-Administrator bleibt offen (Q4 c) |
| Geheimnisse oder Adressen in Logs, Audit, Speicher | nur Kennungen, Zähler, Codes | **gebaut** für Speicher, Audit und Bus-Ereignis (feste Schlüssellisten, Test mit der Maskierung des Core, Test ohne Adresse, Titel oder Geheimnis in den Nutzdaten) |
| Flut von Bus-Ereignissen treibt Automationen | höchstens 30 Ereignisse in 60 s, nur eigene Übergänge, nie ein Ereignis von außen weiter | **gebaut** (K1, Abschnitt 11.2) |
| Security Center aus oder nicht bereit gilt als „keine Erkennung“ | Fakt der Engine, unbekannt statt 0, unbekannt sperrt jedes Schreiben, Flotten-Erkennungen zählen für jeden Router | **gebaut** (K1, Abschnitt 12.3) |
| Abgeschaltetes Modul hinterlässt Entitäten | Entfernen aus dem Entitätsregister beim Ausschalten, nichts beim Start mit Schalter aus | **gebaut** (K1, Abschnitt 11.1) |
| Speicher manipuliert oder verloren | atomares Schreiben, private Datei; Verlust → Observe, 24 h Flotten-Pause und 24 h Hold der Flotte; kaputter Datensatz → 24 h Hold seines Routers, ohne Ende, wenn er noch eine Ausführung zeigt; Holds aus beendeten Datensätzen werden bei jedem Laden neu gesetzt | **gebaut** |

## 15. Arbeitspakete und Releases

| Paket | Inhalt | Stand |
|---|---|---|
| **B** | Zustandsmaschine, Datenmodell, Speicher, Neustartregel, Grenzen | **gebaut** (PR #75) |
| **C1** | Engine-Gerüst, Modulschalter, Verdrahtung, lesende Routen, Listener | **gebaut** (PR #78; nur Observe, Abschnitt 2.1 und 11) |
| **D** | Katalog (`heal_catalog.py`) und Richtlinie (`heal_policy.py`): Risiko nach Kontext, Konfidenzwert, fünf Ergebnisse, Modi, Allowlist, Abklingzeit, Schutzschalter, Flotten-Pause – reine Logik | **gebaut** (PR #77) |
| **E** | Vorabprüfungen (`heal_preflight.py`, Abschnitt 7.1): dreizehn Prüfungen, Fingerabdruck, Bindung an Router/Aktion/Parameter und Sicherheitszeit, Sammler nur aus dem Speicher, Fakten für `RiskContext`/`IncidentFacts`; nicht angebunden (Adapter-Paket: Engine und Faktenquelle; C2: letzte Vorabprüfung vor dem Ausführen) | **gebaut** (PR #80) |
| **F** | Playbooks A–G als Daten (`heal_playbooks.py`): Register, Matcher, Analyse je Playbook, Nie-Regeln, deutsche Texte; **füllt `IncidentFacts.cause_outside_router`** (True/False/None je Playbook, Abschnitt 8.4; Playbook A: kein DNS-Neustart, wenn die Ursache klar außerhalb des Routers liegt). Reine Logik; die Engine ruft es noch nicht auf (Anbindung über die Faktenquelle `HealFactsProvider`, Abschnitt 2.1), die Beweisdaten füllt die Anbindung | **gebaut** (PR #79) |
| **X** | Richtlinie in der Engine: `PolicyDecider` über `gate`, Fakten der Engine, Naht `HealFactsProvider` für E/F, Modus der Richtlinie in Engine, Routen und Diagnose, Klammer nur noch für Schreibendes, Erklärung in `plans`; Flotten-Pause im dauerhaften Schritt; Review-Punkte a–k | **gebaut** (PR #81) |
| **G** | Anbindung Configuration Manager (`heal_config_link.py`, Abschnitt 7.2): Versionsindex und Vergleich gespeicherter Versionen → Fakten für Playbook F (Sicherungsverweis, Drift-Plan) und Vorabprüfungen; kein Probelauf (er spricht mit dem Router), keine Verdrahtung in die Engine | **gebaut** (PR #82) |
| **H** | Prüfung nach der Reparatur (`heal_verify.py`, Abschnitt 7.3): die fünf Klassen aus zwei Momentaufnahmen, Kriterien je Aktion, zehn Wächter (Clients auch je Funkschnittstelle), „von selbst behoben“, Alter jedes Fakts, 300 s Haltezeit der Lösung, früher Verlust von Verwaltungsweg und WAN, Zielzustand nach `verdict_key` (`planned_end`), Wartezeit 600 s und Höchstwartezeit 3600 s auf der Sicherheitsuhr, Bindung, Sammler nur aus dem Speicher. Reine Logik, nicht angebunden: **I/C2 muss** die Momentaufnahme davor, `attribution`, `final`, `escalate`, `credited_to_action`, `verdict_key`, `binding` und die Sicherheitszeiten `started_at`/`judged_at` speichern (das Modell hat dafür keine Felder), die Sicherheitszeit des Aufrufendes mitgeben und die Prüfung in VERIFYING aufrufen (Ablauf in 7.3) | **gebaut** (PR #83) |
| **I** | Eskalation, Schutzschalter, Flotten-Pause, Rollback-Zustände (nur Modell); die Entscheidungen dazu liefert Paket D (`record_outcome`, `outcome_event_for`), I muss sie nach jedem Ausgang aufrufen und das Ergebnis speichern; **der Schutzschalter muss bei ROLLED_BACK öffnen** – die Kante ROLLED_BACK → ESCALATED des Entwurfs gibt es nicht mehr (Abschnitt 4), über sie geht es also nicht; **der Schutzschalter muss auch öffnen, wenn ein Ausgang unbekannt ist** (`outcome_unknown`, `outcome_escalated`, `stuck_released`): hebt ein Administrator heute den Hold auf (`release_hold`), kann dieselbe Aktion noch einmal laufen, sobald ihre Abklingzeit vorbei ist (Review 2, im Test des Reviewers belegt). **Umgesetzt** in `heal_escalation.py` (Abschnitt 10.4): der Schalter wird aus den Datensätzen abgeleitet (strenger als gespeichert), so öffnet er bei ROLLED_BACK und jedem unbekannten Ausgang ohne Speicheränderung; gespeichert wird erst mit C2 (`apply_outcome`) | **gebaut** (PR #91) |
| **J** | Tab „Self-Healing“ im Panel (Abschnitt 13): nur lesend, nur die fünf GET-Routen, kein Knopf, der etwas ändert; Freigabe-Ablauf mit C2-G (Abschnitt 18) | **gebaut** (PR #84; C2-G PR #138) |
| **K2** | vorhandene Knöpfe und Schalter beachten die Router-Sperre und schreiben ein Audit (`heal_guard.py`, Abschnitt 10.3) | **gebaut** (PR #85); K1 ist darauf abgestimmt (Abschnitt 12.1) |
| **K1** | Entitäten, Ereignis, Audit-Präfix und Pflichttypen, Time Machine über das Audit, Security-Veto, unique_id-Snapshot (Abschnitte 11.1, 11.2, 12) | **gebaut** (PR #86) |
| **J, Nacharbeit** | Tab „Self-Healing“: Nacharbeiten aus dem zweiten Review von PR #84 und PR #86 (unbekannt statt vollständig, Handler nur an Knöpfen, Chips und Auswahl, Fehler nur beim eigenen Datensatz), Bundle neu, `_PANEL_VERSION` `20261130-selfhealing2` (Abschnitt 13) | **gebaut** (PR #87) |
| **L1** | Sicherheits-Review vor 1.53.0: ehrlicher Optionstext, bekannte Grenzen, README-Abschnitt, Versionsliste ohne Liste in der Vorabprüfung, Lesegrenze 10 MB des Speichers | **gebaut** (PR #89) |
| **L2** | Gesamtprüfung und Release 1.53.0: volle Testläufe, Laufzeitprobe, Upgrade-Pfad, Doku, Render-Test für den Plan-Fehler eines anderen Datensatzes, Version, CHANGELOG | **gebaut** (Release-PR 1.53.0) |
| C2 | Schreibweg (`restart_service_typed`, Executor, Freigabe-Routen, Ausführen mit Idempotenz) | **gebaut** (C2-A bis C2-H), durch den Riegel gesperrt (Abschnitt 18) |
| Tab, Eskalation | Block `escalation` der Übersicht im Tab anzeigen (Abschnitt 10.4) | **gebaut** (C2-G) |

**Auflage aus Review PR #77, erledigt mit Paket X:** der dauerhafte Schritt des Speichers nach
EXECUTING (`heal_store._attempt_refusal`) prüft jetzt Hold, Schutzschalter, **Flotten-Pause**,
Abklingzeit und Versuche, in der Reihenfolge von `loop_verdict`; der Speicher ist damit nie
lockerer als die Richtlinie.

Entscheidungen des Eigentümers:

- **1.53.0 ist nur Observe**: kein Router-Schreibweg, keine ACL-Änderung, kein zusätzlicher
  Router-Aufruf. Die erste schreibende Aktion ist mit Paket C2 gebaut und bleibt bis zur Freigabe des Nutzers durch den Riegel gesperrt (Abschnitt 18.4).
- Das Modul ist nach dem Update für jeden Router **an, im Modus Observe**.
- Gemergt wird erst nach einer unabhängigen Prüfung.

**DECIDED (Master, Review 2) für das Paket, das die vorhandenen Knöpfe und Schalter
verdrahtet:** auf einem **gesperrten** Router (Hold, Abschnitt 5.1) bleiben sie erlaubt – der
Administrator stellt dann von Hand wieder her – und schreiben einen Audit-Eintrag. Abgelehnt
werden sie nur, solange eine Aktion der Engine die Router-Sperre hält (`try_external_lock`
gibt dann `None`). Der Speicher setzt das heute schon so um: `try_external_lock` prüft keinen
Hold.

## 16. Entscheidungen des Eigentümers und offene Fragen

| # | Frage | Stand |
|---|---|---|
| Q1 | Schreibweg in Phase 7? | **entschieden:** 1.53.0 nur Observe; der Schreibweg (C2) ist gebaut und wird erst nach der Abnahme über das Panel und der Freigabe des Nutzers geöffnet (Abschnitt 18.4) |
| Q2 | Standard nach dem Update | **entschieden:** an, jeder Router in Observe; Auto-Heal nie voreingestellt, Allowlist leer |
| Q3 | Router-Rechte für `rc init` | offen (Empfehlung des Entwurfs: Root-Anmeldung dokumentieren, später ein eigener rpcd-Benutzer) |
| Q4 | vorhandene Knöpfe und Schalter | **entschieden (b), gebaut mit K2:** „Sperre und Audit“ (Abschnitt 10.3); ob sie nur für Administratoren werden (c), ist offen |
| Q5 | Funk-Neustart | **offen, vorläufig streng** (Voreinstellung aus dem Auftrag zu Paket D, der Eigentümer hat noch nicht geantwortet): modelliert und gesperrt; nur `service.restart` (dnsmasq, odhcpd, Risiko 2, nur mit Freigabe) ist für das erste Schreib-Release vorgesehen |
| Q6 | Router-Neustart als Aktion | **offen, vorläufig streng** (Voreinstellung aus dem Auftrag zu Paket D, der Eigentümer hat noch nicht geantwortet): modelliert und gesperrt, ebenso Wiederherstellen und Schnittstelle ab/an; der vorhandene Knopf bleibt |
| Q7 | Was Auto-Heal enthalten darf | **offen, vorläufig streng** (Voreinstellung aus dem Auftrag zu Paket D, der Eigentümer hat noch nicht geantwortet): nur Risiko ≤ 1; Risiko 3 erlaubt kein allgemeiner Schalter; unbewertetes Risiko zählt als HOCH. Abschnitt 19 ändert diese Regel nicht: Dort ersetzt die Dauerfreigabe eines Administrators die Einzelfreigabe, nur für einen Fall |
| Q8 | Watchdog auf dem Router | offen (Entwurf: keiner) |
| Q9 | Schritt `secured_restore` von Playbook F nennt `deferred_to` „G“, Paket G bringt aber keinen Ausführer | offen (Empfehlung: in einem späteren Paket mit neuer Playbook-Version umbenennen, etwa auf das Paket eines Wiederherstellungs-Ausführers; bis dahin unverändert, der Plan führt ohnehin nie aus) |
| K1-1 | Eigene Time-Machine-Quelle bzw. Art `remediation_event` | offen (Empfehlung: mit Paket J, weil Frontend-Texte und -Tabellen nötig sind; bis dahin über `core_audit`) |
| K1-2 | Anteil eines siebten Moduls im allgemeinen Ring | **entschieden (Koordinator):** Ring auf 1100, sieben Anteile zu 100, Core 400; kein Anteil kleiner (Abschnitt 12.1) |
| K1-3 | Audit-Präfix: `self_healing.` oder `rem_` | **entschieden (Koordinator):** Modulname `self_healing`, Präfix `self_healing.`; `rem_` ist nur die Kennung der Datensätze und nirgends ein Audit-Präfix; `self_healing.manual.` gehört K2 |
| K1-4 | `self_healing` in `core_models.MODULE_EVENT_PREFIXES` aufnehmen | **erledigt (C2-H):** `self_healing` → `self_healing.` steht in `core_models.MODULE_EVENT_PREFIXES`; die Drücke laufen seit C2-F unter `self_healing_manual.`, alte Einträge mit `self_healing.manual.` bleiben in der Time Machine zugeordnet |
| K1-5 | Zähler `evicted_terminal` speichern, damit die 30-Tage-Zähler nach einem Neustart eine Verdrängung erkennen (Review PR #86, P3-7) | offen, **bewusst verschoben** (der Speicher darf sich in K1 nicht ändern; Empfehlung: im nächsten Paket, das `heal_store.py` ändern darf) |
| K1-6 | Security-Veto: sperrt eine offene Erkennung **jeder Schwere** jedes Schreiben, auch eine nur informative? | **entschieden, umgesetzt mit C2-F** (der Eigentümer hat die Wahl der Wartungssitzung überlassen, sie hat gewählt): das Veto sperrt Schreiben ab Schwere `warning`; bis dahin sperrt jede Erkennung, wie gebaut (in 1.53.0 sperrt es nichts, weil nichts schreibt). Nur Text, kein Code in K1 |
| K1-7 | Sicherheitsrelevante Einträge von K1 (EXECUTING, ROLLING_BACK) und K2s manuelle Einträge teilen im Sicherheitsring die Quote von 100 des Moduls `self_healing` | **entschieden (Eigentümer), umgesetzt mit C2-F:** die manuellen Drücke bekommen einen eigenen Modulnamen im Audit (eigene Quote von 100 im Sicherheitsring und eigener Anteil im allgemeinen Ring); bis dahin wie gebaut. Nur Text, kein Code in K1. Verdrängung durch häufige Drücke schon in 1.53.0 und was der eigene Modulname dann trennen soll: Abschnitt 10.3 (Paket L1) |
| I-1 | Soll ein Schutzschalter nach einer Zeit von selbst halb offen werden (Erholung nach Zeit)? | offen, **vorläufig streng** (Paket I): nein – Abschnitt 10.2 sagt „schließt nur durch einen Administrator“; halb offen gibt es nur als Probe nach dessen Bestätigung (Abschnitt 10.4). Empfehlung: so lassen |
| I-2 | Wer speichert den Schleifenschutz nach einem Ausgang? | **entschieden (Review PR #91, P2-1):** C2 speichert `heal_escalation.apply_outcome` im selben dauerhaften Schritt wie den Endzustand; zusätzlich darf es vor dem Schritt nach EXECUTING `verdict` der Sicht prüfen. Bis dahin leitet die Sicht ab |
| I-3 | Zählen für die Flotten-Pause auch Ausgänge lesender Aktionen? | **entschieden (Paket I, streng gegen Fehlalarm):** nein, nur zählende Fehlschläge schreibender Aktionen (Auftrag: „ein Fehlalarm, eine lesende Aktion zählt nie“); `record_outcome` selbst zählt jeden Ausgang außer `resolved`; `apply_outcome` ruft es nur für zählende Fehlschläge und Gutschriften auf |

## 17. Tests und was nicht geprüft ist

- `tests/test_heal_model_v1530.py`: die ganze Matrix Zustand × Zustand × Akteur gegen die
  Tabelle, erschöpfende Suche und Zufallswege (kein zweites EXECUTING, Endzustände bleiben),
  Neustartregel, Verlauf mit den übergebenen Zeitpunkten, Zeitsprung rückwärts,
  Rundreise jedes Feldes, kaputte Datensätze, Doppelt- und Idempotenz-Kennungen, keine
  Zugangsdaten (Maskierung des Core), Schleifenschutz, Einstellungen, Sperre, Wartung.
- `tests/test_heal_store_v1530.py`: erster Start, Rundreise, jeder der 17 Zustände durch den
  Speicher, Neustart während der Ausführung (Auftragstest 22), Verlust, neuere Version,
  kaputte Datei und kaputte Teile, Doppelte über einen Neustart (Auftragstest 32), Grenzen und
  Verdrängung (nie eine offene Aktion), Schreiben vor dem Handeln mit allen Fehlerarten, HAs
  echter Store auf einer temporären Platte, 40 gelenkte Zufallsläufe mit Neustarts (mindestens
  die Hälfte führt wirklich aus), Sperre und Fremd-Schreibzugriffe, keine Zugangsdaten in der
  Datei.
- `tests/test_heal_review_v1530.py`: zu jedem Punkt des Reviews von PR #75 der umgedrehte
  Angriffstest (vor der Korrektur rot): Schließen während des Rücklesens (FakeDisks und HAs
  echter Store), verzögertes Schreiben während des dauerhaften Schritts, eingefrorene
  Doppelt-Felder, ein Halter je Sperre, Feldregeln, Idempotenz nach dem Verdrängen und nach
  Ablauf, Doppelte je Vorfall und Bauteil, Holds bei kaputtem Datensatz, Verlust und
  unbekanntem Ausgang, Sicherheitsuhr, Verdrängen nur wenn es hilft, Auswege des Administrators,
  schlüsselartige Namen; dazu die Breitensuche des Reviews über die Tabelle mit bis zu drei
  Neustarts.
- `tests/test_heal_review2_v1530.py`: die Punkte des zweiten Reviews (vor der Korrektur rot):
  Sicherheitsuhr (falsch vor und zurück, Hin-und-her-Sprünge, Abklingzeit und 24-h-Fenster bei
  springender Wanduhr, monotone Schritte, Höchstmarke über Neustarts), kaputter Abschnitt
  `loop` behält Holds ohne Ende, aufgehobene Holds kommen nicht wieder, kaputter Datensatz mit
  Ausführung im Verlauf sperrt ohne Ende, Aufbewahrung ab dem Sicherheitsstempel, `add()` nur
  für neue Datensätze. Dazu Tests für Schutzmechanismen, die schon da waren, aber ohne Test, der
  scheitert, wenn man sie entfernt (jeder einzeln durch Entfernen geprüft): Hold-Prüfung und
  Versuchsbuchung im dauerhaften Schritt, Sperre von Flush und Schließen, Reservierung der
  Schreibnummer, Nummernprüfung beim Rücklesen, Idempotenz-Kennungen offener Aktionen,
  `audit_refs` nur wachsend.
- `tests/test_heal_review3_v1530.py`: die Punkte des dritten Reviews (vor der Korrektur rot):
  Laufzeit zählt beim nächsten Start nicht doppelt (Modell und Abklingzeit im Speicher), Kappung
  der Höchstmarke, der Datensatz hinter einem Hold bleibt (Verdrängen, Größe, `prune()`), saubere
  Ablehnung nahe `TIME_MAX` (Ausführen und Laden), `release_hold()` ohne Hold ändert nichts. Dazu
  Tests für Schutzmechanismen ohne scheiternden Test: Wartungsfenster nur bei beiden Uhren,
  veraltete Endstempel, Datensätze ohne Stempel, Zurücksetzen der monotonen Bezugszeit beim Laden,
  monotone Uhr rückwärts. Jeder Schutz wurde einzeln entfernt; die Tests scheitern dann.
- `tests/test_heal_catalog_v1530.py` (Paket D, 86 Tests): der Katalog ist genau die Liste des
  Eigentümers, jeder Eintrag ist in sich stimmig (Status mit Grund, Rollback-Art passt zur
  Aktion – schreibende nie `read_only`, Neustart, Wiederherstellen und Dienst-Neustart nur
  manuell; die Fakten sind Felder von `RiskContext`, im Richtlinien-Test), `service.restart` ist
  die einzige bereite schreibende Aktion, 1.53.0 führt nichts aus, was einen Router aufruft,
  der Katalog ist unveränderlich, die Tabelle ist reines JSON; Prüfung gültiger und gesperrter
  Aktionen, jede nie-Familie, Parameterfehler (auch Shell-Zeichen, Groß-/Kleinschreibung,
  Unterklassen von `str`), Fehlermeldungen ohne den Wert; dazu eine Eigenschaftsprüfung mit
  5 Startwerten × 2000 zufälligen Kennungen und Parametern (nur Katalogeinträge kommen durch).
- `tests/test_heal_policy_v1530.py` (Paket D, 141 Tests): Risiko je Rolle und Topologie, jede
  Kontextregel einzeln, fehlender Kontext, Risiko sinkt nie (Zufall); die Regeltabelle des
  Werts, Summe und Wiederholbarkeit; alle fünf Ergebnisse mit Erklärung und deutschem Text;
  nicht erlaubte Aktionen, Risiko 3 über einen allgemeinen Schalter, gefälschtes Risiko (zu
  hoch und unter dem Katalog); jede Not-Safe- und Insufficient-Regel, zeitliche Nähe als
  Eigenschaft, Folgevorfall, Diagnose aus, Grenzen von `PolicyLimits`; Observe, Freigabe,
  Auto-Heal, Hold, Pause, Wartung, Modul aus, `effective_mode`, `gate_for_router`;
  Allowlist-Prüfung und erneute Prüfung gespeicherter Einträge; Wartezeit, Abklingzeit,
  Versuche und Fenster **gegen `heal_store._attempt_refusal` und `_next_attempts`**;
  Schutzschalter je Ausgang, Schwelle für `rejected`, `outcome_event_for` gegen
  `hold_reason_for`, unterbrochen → `unknown`; Flotten-Pause und Fenster, längere Pause
  bleibt, das dnsmasq-Beispiel des Auftrags; Rundreise der Schutzschalter durch `LoopState`;
  nur Sicherheitsuhr (Wanduhr verändert, Ergebnis gleich); Doppelte; Richtlinie nie lockerer als
  `SelfHealingStore.effective_mode`; Reinheit (per AST: kein Import von `homeassistant`,
  `api`, `coordinator`, `heal_store`, `aiohttp`, `asyncssh`, `subprocess`, `socket`, `time`,
  `datetime`).
- **Mutationsprüfung Paket D:** 32 gezielte Änderungen an `heal_catalog.py` und
  `heal_policy.py` (je eine Schutzregel entfernt oder gelockert, etwa `wpad` erlaubt,
  Neustart bereit, keine Begrenzung des Werts, Risiko 3 nicht abgelehnt, Allowlist-Einträge
  nicht neu geprüft, `resolved` schließt den Schutzschalter, Wanduhr statt Sicherheitsuhr);
  alle 32 lassen mindestens einen Test scheitern.
- `tests/test_heal_review_pr77_v1530.py` (Review PR #77, 108 Tests): zu jedem Punkt des
  Reviews der umgedrehte Angriffstest; gegen den Stand vor der Korrektur scheitern 94 davon, die
  übrigen halten Schutz fest, der schon da war, aber ohne Test (etwa `fullmatch`, saubere
  Ablehnungen in der Flotten-Pause). Gate nimmt keine Entscheidung (auch nicht über
  `dataclasses.replace`), erneute Prüfung von Aktion und Parametern, Parameter, die bei jedem
  Lesen etwas anderes liefern; unbekannter Verlauf; `held`/`fleet_paused`/`module_enabled`
  `None`; gefälschte `ValidatedAction`; Rolle, Topologie und Auswirkung des Dienst-Neustarts;
  gleitendes Fenster und Vergleich Richtlinie/Speicher über Zufallsfolgen; Laden einer Datei
  im Format Minor 1; nie verkürzte Abklingzeit; offener Ausgang; ungeladene
  Dienst-Konfiguration; Ursache außerhalb; Prüfung der Sicherungskennung mit `fullmatch`;
  `is_root=None` allein; saubere Ablehnungen in der Flotten-Pause; Schwelle 59/60; Konfidenz
  über 1, negativ, NaN, bool; Typprüfung von `limits`; manuelle Ablehnungen im Wechsel mit
  Erfolgen; `diag.refresh` je 5 min; `dhcp.*`; die Doku nennt Q5–Q7 vorläufig. Dazu je ein
  Test für die zehn Mutationen, die das Review überlebt hatten, und für eigene, die zuerst
  überlebten (Clients am Funk, jeder Neustart auf dem Management-Weg, `max_risk` des Eintrags,
  `risk_high_no_recovery`, Auto-Heal nie bei Requires Approval, Typprüfung vor jeder frühen
  Ablehnung, Wartezeit nach gesenkter Grenze, `resolved` nur für den eigenen Versuch).
- **Mutationsprüfung Review PR #77:** die 32 Mutationen des Reviewers (4 davon an den neuen
  Code angepasst, weil sich die Stelle geändert hat) und 44 eigene an den neuen Regeln (Gate,
  Katalogbindung, None-Regeln, gleitendes Fenster in Richtlinie und Speicher, Abklingzeit,
  offenes Ergebnis, Ursache außerhalb, ungeladene Konfiguration, Auswirkung, Mindestabstand):
  jede der 76 lässt mindestens einen Test scheitern, darunter die zehn, die das Review
  überlebt hatten (M3, M5, M6, M8, M16, M19, M22, M23, M24, M26).

- `tests/test_heal_playbooks_v1530.py` (Paket F, erster Stand 130 Tests): Auftragstests 10 (DNS-Plan:
  Schritte, Vorschlag `service.restart dnsmasq`, durch den Gate nur Empfehlung bzw. Freigabe,
  nie ausführbar), 11 (DHCP: nur der vergebende Dienst, unbekannter oder nicht vergebender
  Dienst, voller Bereich, Konflikt, Ursache am Client), 12 (Funk: Empfehlung mit Grund
  „gesperrt“, Kanalwechsel, Interferenz, einzelner Ausfall), 13 (WAN: Anbieter-Störung „nichts
  zu reparieren“, fünf Einordnungen), 14 (Form des Drift-Plans, Überlagerung nur mit Vergleich),
  34 (nur Wurzelvorfälle; eine Wurzel mit Kindern ergibt genau einen Befund). Jedes Playbook
  gegen den Katalog und nur bekannte Vorabprüfungen; Vorfallarten, Ursachen, Bereiche,
  Familien, Diagnosestufen gegen `net_rules`, `net_events`, `config_const`, `diag_model`; jede
  Nie-Regel einzeln (Ursache außerhalb, keine Lease- und keine Client-Aktion im Katalog, Funk
  auf Uplink – auch mit gepatchtem Katalog, der die Aktion freigibt –, Uplink-/Management-
  Schnittstelle, kein Neustart irgendwo, keine automatische Wiederherstellung, kritische
  Konfiguration); Flotte (kleinster AP mit absichtlich abgeschalteten Diensten, Repeater ohne
  Fähigkeit); unbekannte Beweise → `None` und nur Empfehlung; Matcher deterministisch und
  höchstens ein Playbook, nur zeitliche Nähe ergibt nichts; feindliche Texte (Shell-Zeichen,
  HTML, Nullbyte, Unterklassen von `str`, 5000 Zeichen) erreichen weder Vorschlag noch Text;
  3000 Zufallsfälle durch `heal_policy.gate` in allen drei Modi: `executable_now` immer False,
  höchstens „Freigabe nötig“ und nur für `service.restart`; Reinheit per AST (nur Standard-
  bibliothek, `heal_catalog`, `heal_policy`, `heal_model`; kein HA, keine API, keine Uhr).
- **Mutationsprüfung Paket F, erster Stand:** 38 gezielte Änderungen an `heal_playbooks.py`
  (je eine Nie-Regel, eine Matcher-Regel oder eine Ableitung von `cause_outside_router`
  entfernt oder gelockert) in einer Kopie; im ersten Lauf überlebten fünf (Dienst aus gilt
  als gestört, Ursache am Client bei B, Uplink-Rolle und unbekannte Abhängige bei D, Wert des
  Aufrufers statt Konstante), für jede kam ein Test dazu. **Korrektur (Review PR #79):** die
  frühere Aussage, „Konstante statt Aufruferwert“ sei durch Mutation belegt, stimmte so
  nicht. Belegt ist die **Normalisierung**: `_member` gibt die Konstante der geschlossenen
  Menge zurück und lehnt Unterklassen von `str` ab (Mutanten M23 und M24 scheitern an
  `test_closed_set_members_are_the_modules_constants_not_the_callers` und
  `test_str_subclasses_are_not_catalog_values`). Die zweite Prüfung beim Bauen des Vorschlags
  (`_Run.propose` setzt die Konstante, M30) und die Gegenprüfung in `assess` (M25) erreicht
  **kein Test**: jeder Weg dorthin übergibt schon die Konstante. Sie sind Absicherung in der
  Tiefe, keine geprüfte Eigenschaft.
- **Review PR #79, zweite Runde** (`tests/test_heal_playbooks_v1530.py`, jetzt 320 Tests):
  Regressionstests aus den Proben des Reviews, jeder scheiterte auf dem Stand b32a393 (geprüft
  in einer Kopie mit dem alten Modul und zwei wirkungslosen Feldern `started_at`/`changed_at`,
  69 Tests rot): Erlaubnisliste `INSIDE_CAUSES` festgeschrieben; jede bekannte Ursache außer
  der Liste ergibt bei keinem Playbook False und nie einen Vorschlag; verlorener Upstream bei
  A und B außerhalb; „degraded“ und „nur WAN oben“ bei A nicht gesund; `pool_exhausted`
  genannt, unbekannte Belegung bei „keine Adresse“, Grenze genau 90 %; Drift mit WAN-Ausfall
  oder Anbieter-Störung, Zeit der Änderung bekannt/unbekannt/danach/gleich; E nie False (alle
  Kombinationen), Anbieter-Störung nur mit Adresse; nur `correlation` oder keine Familie bei
  `temporal_only` False, None und True, dazu ein nachträglich gefälschtes Flag; kleinster AP
  mit leerer, unbekannter und gesetzter Dienstliste; C mit Management-Weg ja/unbekannt und
  unbenanntem Funk, jeder Funk-Fakt für sich; D mit Rolle `wan` und unbekannt; Neustart-Zähler
  1 und 2 (`RESTARTS_UNCLEAR`), Fähigkeit `data.services` unbekannt/False; keine
  Tatsachen-Texte bei unbekannten Fakten; der Satz „gesperrt“ nur bei gesperrtem Katalog
  (Test mit gepatchtem Katalog). Der Zufallstest hat jetzt zwei Generatoren (je 3000 Fälle):
  den gleichverteilten und einen nahe am Vorschlag, der höchstens drei Fakten feindlich zieht
  (genannte Ursachen mit gestörtem Dienst, Belegung um 90 %, `temporal_only` False bei nur
  `correlation`, Neustart-Zähler allein, „degraded“, nur WAN oben, Fähigkeit und Drift-Zeit
  unbekannt); für jeden Vorschlag prüft er die nötigen Fakten aus den Eingaben. Gegen das alte Modul fand er 1807 Vorschläge, davon 201 mit Ursache außerhalb der
  Liste (P1-2), 42 ohne gemessenen Upstream (P1-2), 15 bei vollem oder unbekanntem Bereich
  (P1-1) und 92 ohne beobachtete Familie (P1-5); gegen das neue keinen Verstoß (1400
  Vorschläge). Dritte Ergänzung (Entscheidung des Koordinators zur Drift): für **jeden**
  Befund beider Generatoren prüft der Test, dass False nie neben einem Hinweis nach außen
  steht. **Korrektur (dritte Runde):** im Stand e59f754 war das Orakel dafür eine Kopie von
  `outside_signal` und konnte einen fehlenden Hinweis nicht finden. Jetzt ist es eine
  eigene, wörtliche Liste von `Evidence`-Feldern (`OUTSIDE_TROUBLE` im Test: WAN-Fakten,
  vorgelagerter Router, Uplink-Port, Stufen Gateway/WAN/Internet, vorgelagerter Resolver;
  dazu je Playbook `log_hint`, Konflikt, Interferenz) plus jede genannte Ursache außerhalb
  der wörtlich festgeschriebenen Liste `INSIDE_OK`. Was es belegt: kein Befund der
  Zufallsfälle sagt False neben einem dieser Felder. Was es **nicht** belegt: dass die Liste
  vollständig ist – ein Feld, das in beiden fehlt, findet es nicht. Benannte Tests: jeder
  gemeinsame Hinweis in jedem Playbook, das False sagen kann (A, B, C, F, G); die Lücken des
  Reviews (vorgelagerter Router aus, Uplink-Port unten, WAN ohne Adresse, WAN-Leitung
  unten) auf Gateway und AP ohne Vorschlag; die sauberen Fälle von A und B schlagen weiter
  vor; `log_hint`; gespeicherte Änderung im Bereich des Dienstes; F nur mit dem Bereich der
  Ursache; `match` gleich `assess` über 3000 Zufallsfälle; Zeitstempel (unendlich, weit in
  der Zukunft, negativ, bool, Text) für `changed_at` **und** `started_at`. Gegen den Stand
  e59f754 scheitern 72 Tests (die Festschreibungen nur, weil neue Namen fehlen); `fuzz3.py`
  des Reviewers fand dort 15 341 Fälle „Freigabe nötig“ mit äußerem Hinweis, am neuen Stand
  keinen in den vier Lücken-Kategorien (verbleibend: Interferenz, `dhcp_dns_anomaly` und die
  dnsmasq-Zeilen bei B, bewusst keine Hinweise, siehe 8.3).
- **Mutationsprüfung auf grünem Stand (zweite Runde):** zuerst 58 Änderungen – die 35 des Reviewers
  (M01–M35, auf den neuen Code übertragen, M15 getrennt nach Abhängigen und Management-Weg)
  und 22 für die neuen Regeln (N01–N22: Erlaubnisliste, „degraded“, Drift-Zeit und
  -Übergabe, Fähigkeit, beobachtete Familie, kleinster AP, Belegung, C-Empfehlungen,
  D-Rollen, E nie False, Neustart-Zähler), dazu nach der Drift-Entscheidung drei weitere
  (N23 `_settle` ohne Hinweisprüfung, N24 scheiternder Upstream kein Hinweis, N25 F erbt
  die Hinweise nicht; N07 prüft jetzt die Hinweis-Sperre der Überlagerung): 61 Änderungen,
  59 lassen mindestens einen Test scheitern. **Dritte Runde:** 79 Änderungen, dazu die vier
  des Reviewers für Zeitstempel (N21a–c, N22) und je eine für jeden Hinweis (S01–S09), die
  Ausnahmeliste (S10), die Übernahme der Hinweise durch F (S11), die gespeicherte Änderung
  (S12, S13), die Bereiche von F (S14–S16) und die Übergabe in `match` (N07): 77 lassen
  mindestens einen Test scheitern, darunter
  die Überlebenden des Reviews M09 (90 %), M15 (Abhängige und Management-Weg getrennt), M31
  (Anbieter-Störung nur mit Adresse) und M34 (Schwelle der Neustarts). Es überleben **M25**
  und **M30**: Absicherung in der Tiefe, die kein Test erreicht (siehe Korrektur oben).
- **Dritte Review-Runde (drei Kleinigkeiten):** `match` nennt bei der Übergabe selbst
  „gemessen“ oder „nur Hinweis“, der Befund trägt denselben Grund (Test mit beiden Fällen und
  über 3000 Zufallsfälle); F zieht die Ausnahmen des ersetzten Playbooks ab (Test mit
  gepatchter, nicht leerer Ausnahmeliste); der Generator nahe am Vorschlag zieht jetzt auch
  `WanFact` und `InterfaceFact`, sodass das unabhängige Orakel A dort erreicht: nimmt man A
  `sig_wan_link_down`, `sig_upstream_router_down` oder `sig_uplink_port_down` weg, scheitert
  der Zufallstest (je ein Test; mit dem alten Generator scheitert er nicht). Nach dem Merge
  von Paket E vergleicht ein Test die Kennungen der Vorabprüfungen mit `heal_preflight.py`.
  320 Tests im Modul.

Nicht geprüft (Paket F): wer `Evidence` füllt und ob die Werte stimmen (Anbindung); dass die
Vorfallarten und Ursachen von Network Intelligence auf der echten Flotte so auftreten, wie die
Playbooks sie erwarten; die deutschen Texte in einer Oberfläche. Die Kennungen der
Vorabprüfungen sind seit dem Merge von Paket E gegen `heal_preflight.py` geprüft: dieselben
dreizehn in derselben Reihenfolge, und ein echter Lauf von `run_preflight` meldet genau sie
(Test `test_preflight_ids_match_the_real_module_of_package_e`; kein Unterschied gefunden).

Nicht geprüft (Paket D, X): wer die übrigen Fakten von `RiskContext` und `IncidentFacts`
füllt (etwa `service_config_unapplied`, `service_dependant_routers`, `cause_outside_router`)
und ob sie stimmen (Topologie, Security Center, Vorabprüfungen – E, F); die Ausgänge (I); dass die Router-Aufrufe der gesperrten Aktionen auf der Flotte
so funktionieren, wie der Katalog sie benennt; die deutschen Texte in einer Oberfläche.

- `tests/test_heal_engine_v1530.py` (C1): Auftragstest 1 (Observe: ein Datensatz bis
  PROPOSED, nie weiter, kein Plan ausführbar, auch nicht mit einem handelnden Entscheider und
  bestätigter Ursache; kein Dienst, kein Bus-Ereignis, keine Sperre), Auftragstest 34 (eine
  Wurzel des echten Network-Intelligence-Motors ergibt über dessen Bus-Meldung genau einen
  Datensatz, seine Lösung schließt ihn mit der Zeit der Engine; Wiederholung, Kind, Flotte,
  mehrere Router ergeben keinen; zeitliche Nähe allein wird `insufficient_evidence`),
  null zusätzliche Router-Aufrufe (echter api/Coordinator aus `full_router_kit`), Start und
  Stopp mit den Einträgen, Neustart mit Datensätzen auf der Platte (unterbrochene Ausführung
  bleibt unberührt; offene Observe-Datensätze werden nur bei geladenem Network Intelligence
  geschlossen), Hold und Flotten-Pause, Modul aus (nichts entsteht), Takt und Sicherheitsuhr,
  Entscheidungsschnittstelle, Diagnoseblock ohne Kennungen, Optionsschalter.
- `tests/test_heal_views_v1530.py` (C1): Auftragstest 31 (nur GET-Routen in der Tabelle und
  im Router, 405 für jede andere Methode, 401 ohne Anmeldung, 403 für Nicht-Administratoren
  an allen Routen außer der Übersicht, auch bei offenem Panel; Übersicht dann nur Zähler),
  410, 503, Rumpf abgelehnt, strenge Abfrage ohne Echo, Filter und Seiten, Verlauf, `plans`
  ändert nichts, Holds und Pause sichtbar, kein Geheimnis, keine Adresse, kein Name im Rumpf.
- `tests/test_heal_c1_review_v1530.py` (C1): die Punkte des Reviews von PR #78 (vor der
  Korrektur rot): nur `LOADED`-Einträge (Optionsschalter, Engine, Übersicht), der Eintrag in
  seinem eigenen Setup startet die Engine, Schalter in der Sperre neu gelesen, keine Engine
  ohne Konfigurationsverzeichnis, Optionsfluss speichert ohne `heal_engine`, gefälschte
  Meldungen (`resolved` schließt nichts, unbekannter oder nie gemeldeter Vorfall erzeugt nichts
  und blockiert nichts, `remote` ignoriert, ohne Network Intelligence nichts), kaputte
  Meldungen ohne Warnung, `last_activity` für andere Benutzer auf die Minute, Nachholen nach
  einem Neustart und im Takt (begrenzt, ein Datensatz je Öffnung, kein Router-Aufruf). Dazu
  Tests für Schutzmechanismen, die schon da waren, aber ohne scheiternden Test (Mutationen des
  Reviewers M06, M10, M15, M18, M20, M23, M27, M28): Ausnahme im Empfänger, Ausnahme im Takt,
  Obergrenze der Warteliste, Abbruch der Core-Bindung beim Stopp, nur eigene Planungs-
  Datensätze schließen, gescheitertes Entladen.
- `tests/test_heal_preflight_v1530.py` (Paket E, 255 Tests nach dem zweiten Review von PR #80): Auftragstest 8 (eine
  gescheiterte kritische Prüfung sperrt; eine nicht kritische nicht; heute sperrt jede
  schreibende Aktion), 9 (Router offline: `router_reachable` scheitert für jede Aktion mit
  Router-Aufruf, der Zustand des Routers wird nicht aus dem alten Poll gelesen; veraltet,
  Zeit voraus, ohne Intervall: unbekannt), 26 (zweite Aktion auf demselben Router, Reparatur
  auf einem Router dahinter oder davor über die Topologie, Flotten-Grenze, externe Sperre,
  Schutzschalter des Speichers – mit dem echten Speicher und dem Sammler), 27 (Wartung von
  Network Intelligence und Wartungsfenster des Speichers; sperrt Auto-Heal, mit Freigabe nur
  angezeigt). Jede der dreizehn Prüfungen in `pass`/`fail`/`unknown`/`not_applicable`, soweit
  der Katalog es zulässt; Eigenschaftsprüfung „unbekannt besteht nie“: für jede bestandene
  kritische Prüfung und jeden Fakt, den sie las, macht „unbekannt“ sie `unknown` oder `fail`
  und das Urteil `blocked`; ein unbekannter Fakt vermehrt nie die bestandenen Prüfungen.
  Fälschung: kein Urteil als Eingabe, `replace` prüft neu, `object.__setattr__` auf jedes
  abgeleitete Feld und auf die Fakten ergibt `tampered`, Unterklassen und Attrappen werden
  abgelehnt, die Aktion wird gegen den Katalog geprüft, Parameter eingefroren, Adressen als
  Fakt abgelehnt. Fingerabdruck stabil, ändert sich mit jedem relevanten Fakt (auch bekannt →
  unbekannt), nicht mit Alter, Prozenten, Clients. Frist auf der Sicherheitsuhr des echten
  Speichers: Sprünge der Wanduhr (ein Tag vor, zwei zurück) ändern nichts, echte Zeit schon.
  Hold und Flotten-Pause aus dem echten Speicher sperren; `service.restart` eines absichtlich
  abgeschalteten Dienstes (auch die Richtlinie sagt Not Safe); Management-Weg am Access Point
  mit drei Routern dahinter; Sicherung vorhanden, aber nicht wiederherstellbar. Sammler: nach
  zwei Polls des echten api/Coordinator aus `full_router_kit` fügt das Sammeln (auch über
  `collect_preflight_facts` und `preflight_for`) der aufgezeichneten Aufrufliste nichts hinzu
  und ruft keinen Refresh; veralteter oder gescheiterter Poll, fehlender Eintrag, fehlender
  Core, Network Intelligence, Security Center oder Diagnose ergeben „unbekannt“ mit Grund.
  Reinheit per AST (kein `homeassistant`, `api`, `coordinator`, `time`, `datetime`, `socket`,
  `subprocess`, `aiohttp`, `asyncssh` irgendwo; Engine, Speicher, Core, Network Intelligence,
  Security Center und Diagnose nur im Sammler importiert).
- **Mutationsprüfung Paket E:** 97 gezielte Änderungen an `heal_preflight.py` in einer Kopie (je eine Sperrregel jeder der dreizehn Prüfungen entfernt oder gelockert, dazu Urteil, Bindung, Frist, Fälschungsschutz, Fingerabdruck, Adressprüfung und Sammler); auf grüner Grundlinie lässt jede mindestens einen Test scheitern. Im ersten Lauf überlebte eine („eine schreibende Aktion braucht in Auto-Heal keine Freigabe“); dafür kam `test_a_write_needs_an_approval_also_in_auto_heal` dazu.
- **Review von PR #80** (Tests `test_review_<Befund>_…`): jeder Angriff des Reviewers wurde zu
  einem eigenen Regressionstest – Freigabe auf einem Datensatz in jedem Zustand außer
  `approved` (vorgeschlagen, wartend, alle Endzustände, ausführend …), Grenzen und geteilte
  Standard-Grenzen hinter dem Rücken geändert, `executable_now`/`in_release` erzwungen,
  `safe_at` nach vorn (was erkannt wird und die festgehaltene Grenze), abgelaufene Freigabe nach
  Zurückstellen der Wanduhr (Fakten und echter Speicher), veralteter Poll nach Zurückstellen,
  Wartungsfenster mit `LAN`/`eth0@br`/Adressform, api ohne Root-Methode, Topologie-Lauf mit
  Ausnahme, Prüfstatus „not checked“, alle Quellen werfen, Weg und Wiederherstellung des
  Dienst-Neustarts auf nichts, nicht zutreffend nie als `pass` gespeichert,
  `service_config_unapplied`, flottenweite Security-Vorfälle, Fingerabdruck mit
  `lease_routers` und Vorfall (Liste wörtlich gepinnt). Die Eigenschaftsprüfung „unbekannt
  besteht nie“ erreicht nun jede Prüfung außer `permissions_present` (die heute für keine
  schreibende Aktion bestehen kann; ein eigener Test hält das fest).
- **Beweis „scheitert vor der Korrektur“:** 19 Rückbau-Mutanten in einer Kopie nehmen je eine
  Korrektur der Befunde 1–11, 13 und 14 zurück; jeder lässt seine Review-Tests scheitern. Die
  20 Angriffe des Reviewers gegen den neuen Stand: 16 scheitern jetzt; 4 bestehen weiter und
  sind keine Lücke des Kerns (gleicher-Router-Fall und Katalogtabelle sind richtiges Verhalten;
  `validity()` liest nur die eigenen Fakten, Pflicht 2 von C2). **Korrektur (zweites Review):**
  Hier stand, das Wiederaufleben einer abgelaufenen Freigabe gehe nur mit geschmiedeten Fakten
  (Pflicht 1). Das war falsch: über einen Neustart von Home Assistant liefert auch der Sammler
  selbst solche Fakten (Beispiel und Test bei Pflicht 7, Abschnitt 7.1). Pflicht 7 verlangt
  deshalb, dass Freigaben keinen Neustart überleben.
- **Mutationsprüfung nach dem Review** (grüne Grundlinie, Python 3.14): die 36 Mutanten des
  Reviewers M01–M36 alle getötet (drei Muster an den neuen Code angepasst: M19, M25, M33),
  darunter die neun Überlebenden M10, M20, M21, M22, M23, M29, M31, M32, M33; die eigenen 97
  ebenfalls alle (ein Muster angepasst: `mgmt: not critical`).
- **Zweites Review von PR #80** (Tests `test_review2_…`, `test_known_gap_…`): die Uhrprüfung
  mit dem Rückstand statt „zurückgestellt ja/nein“ – NTP-Schritt von 5 s vor dem Poll über einen
  ganzen Tag (frisch), die Uhr einmal einen Tag vor (sperrt weiter, Strenge festgehalten), ein
  Zurückstellen nach dem Poll und nach der Entscheidung (sperrt), negativer Rückstand
  abgelehnt; der Neustart-Fall von Pflicht 7 als bekannte Lücke (der Test hält das heutige
  Bestehen fest, keine Zusage); geteilte `Fact`-Objekte als `tampered`; die nicht zutreffenden
  Kennungen in `to_dict()`; `router.reboot` in `CONFIG_APPLYING`; Wiederherstellung des
  Dienst-Neustarts scheitert bei nicht erreichbarem Router. Dazu Tests für drei Überlebende
  der neuen Reviewer-Mutanten (N11, N20; N06 ist gleichwertig: ein Datensatz ohne Schritt nach
  `approved` wird schon beim Neubau für die Bindung vom Modell abgelehnt, ein Test hält das fest).
- **Beweis und Mutation nach dem zweiten Review** (grüne Grundlinie, Python 3.14): 13
  Rückbau-Mutanten (je einer pro Code-Änderung: alte strenge Regel in Poll und Freigabe,
  Rückstand ignoriert, Grenzen um eins verschoben, unbekannter Rückstand als 0, Sammler ohne
  Rückstand oder ohne Toleranz, negativer Rückstand angenommen, Wiederherstellung wieder
  `unknown`, `router.reboot` aus `CONFIG_APPLYING`) lassen alle ihre Tests scheitern. Die 61
  Reviewer-Mutanten M01–M36 und N01–N25 (sechs Muster an den neuen Code angepasst: M01, N01,
  N02, N04, N05, N21): 60 getötet, N06 gleichwertig (oben). Die eigenen 97: alle getötet.
- Nach dem ganzen Testlauf darf kein Verzeichnis `MagicMock` stehen (Hook
  `pytest_sessionfinish` in `tests/conftest.py`, der Lauf scheitert sonst). Seit Paket X (e)
  nennt ein roter Abschnitt das Verzeichnis, und die letzte Zeile lautet „N passed, 1 stray
  MagicMock directory (run failed)“ statt nur „N passed“.
- `tests/test_heal_x_policy_v1530.py`, `tests/test_heal_x_engine_v1530.py`,
  `tests/test_heal_x_misc_v1530.py` (Paket X): der Gate prüft nachträglich veränderte
  Eingaben neu und liest Parameter genau einmal (g); Buchungen über die Grenze nie kürzer als
  die alte Regel, Zufallsvergleich (h); unbekannter letzter Lauf sperrt Schreibendes (i); die
  drei überlebenden Mutationen des Reviews (gleiche Kopie eines Katalogeintrags,
  `PolicyLimits`-Unterklasse ohne Prüfung, Fensterrand unter einer Sekunde) (j); eine
  Definition von `ATTEMPT_WINDOW_S` per AST (k); Flotten-Pause im dauerhaften Schritt und
  Vergleich mit `loop_verdict` über Zufallsfolgen. Engine mit echter Richtlinie: Standard der
  laufenden Engine, gefüllte und unbekannte Fakten, Fakten der Engine schlagen die Quelle,
  Schutzschalter und Fehlversuche aus dem `LoopState`, günstige Quelle für `service.restart`
  höchstens Requires Approval, 13 feindliche Quellen und 6 Kandidaten (nichts über PROPOSED),
  Rückfall bei Fehler der Richtlinie, Hold und Pause zeigen Observe (Engine, Übersicht,
  Diagnose), die Klammer in beiden Richtungen, die Erklärung in `plans` (und über die echte
  Route) ohne Speichern, echter Network-Intelligence-Motor Ende zu Ende, null zusätzliche
  Router-Aufrufe; Punkte a–d der Engine; Hook (e) in einem Kindprozess; Optionstext (f).
- **Mutationsprüfung Paket X:** 47 gezielte Lockerungen an `heal_policy.py`,
  `heal_store.py` und `heal_engine.py` (Neuprüfung im Gate, Ablehnungsweg, Abklingzeit über
  der Grenze, unbekannter letzter Lauf, Flotten-Pause im Speicher, Vorrang der Engine-Fakten,
  Abbildung der Wartung, Klammer, Punkte a–d, Erklärung). Im ersten Lauf überlebten zehn,
  alle hinter einem zweiten Schutz (z. B. Merkzettel und Vorprüfung des Slots in c, Reconcile
  und `_close_stale` in d, eine Klammer-Bedingung, die der heutige Katalog nie verletzt); für
  jede kam ein eigener Test dazu, danach ließ jede der 47 mindestens einen Test scheitern.
- **Review PR #81** (`tests/test_heal_x_engine_v1530.py`, Abschnitt „Review of PR #81“):
  Faktenquelle und Entscheider verändern nichts am Speicher (Zustand, Vorfallart, Abklingzeit,
  Schutzschalter, auch in der gespeicherten Form); ein Datensatz, der sich während der
  Entscheidung ändert, wird nicht angewandt und wiederhergestellt (`decision_tampered`);
  unbrauchbare Wartungsantworten bleiben unbekannt; der Datensatz trägt nur seine eigene
  Entscheidung, der Kandidat steht gekennzeichnet in der Erklärung; andere Art, anderer
  Router oder ein um 1 s bis 3600 s späteres `first_seen` sind ein anderer Vorfall; Unbekanntes
  der Engine schlägt die Faktenquelle; Schwere aus Network Intelligence, gleichzeitige
  Reparatur aus dem Speicher; eine Wiedereröffnung bekommt ihren eigenen Datensatz; das Gate
  bekommt den Modulschalter und `guards_green=None`; unbekannte Kennungen zählen je Kennung
  einmal; Grenzen der Erklärung (Tiefe 6, 64 Einträge, 256 Zeichen) und der Merklisten (1000,
  Warteliste 200) als feste Zahlen. Die Proben des Reviewers sind darin als Tests aufgegangen.
- **Mutationsprüfung Review PR #81:** 82 Mutationen auf grünem Stand (die 61 des Reviewers,
  an geänderten Stellen sinngleich übertragen, E24 durch E24b ersetzt, und 21 neue). Alle vom
  Review geforderten (E02–E04, E06–E08, E18, E23, E30, E31, E34, E39, E40) scheitern. Von 6
  Überlebenden bekamen 4 einen Test (E35, E41, N19, N21). E36 bleibt gleichwertig, weil der
  Vorab-Check des Slots früher zurückkehrt. P05 war **nicht** gleichwertig (zweites Review):
  ohne die Prüfung der Ablehnung bleibt die Erlaubnis `none`, aber der Grund wird ein anderer
  (`param_missing` statt `param_unknown` oder `param_value_invalid`).
- **Zweites Review PR #81** (`tests/test_heal_x_engine_v1530.py`, Abschnitt „Second review
  of PR #81“, und `tests/test_heal_x_policy_v1530.py`): eine Faktenquelle, die in Hold,
  Allowlist und Ursache ihres Kontexts schreibt, ändert nichts am Speicher, und die Prüfung
  hat nichts zurückzusetzen; ein Entscheider, der den Speicher anders erreicht und einen Hold
  beendet, löscht oder setzt, die Allowlist umschreibt oder die Einstellungen ersetzt, wird
  nicht angewandt, alles wird zurückgesetzt und gezählt; ohne Änderung wird nichts neu
  gebaut; `ROLLBACK_PENDING` zählt als gleichzeitige Reparatur; der Kandidat zeigt nur die
  vom Katalog geprüften Parameter; der Gate nennt den Grund seiner eigenen Ablehnung (P05).
  Mutationsprüfung auf grünem Stand: 93 Mutationen (die 84 des zweiten Reviews, die drei
  zur Prüfung nach der Entscheidung auf die erweiterte Prüfung übertragen, und 9 neue zu
  Holds, Einstellungen und Kandidaten-Parametern); 90 scheitern, darunter N04, N05, N06, P05
  und N13. Drei bleiben gleichwertig: E36 (wie oben), N22 (die eigenen Fakten mit Playbook:
  `decision_input` liest das Playbook nicht, der Vorschlag trägt keines) und X08 (kein
  `schedule()` nach dem Zurücksetzen: das verzögerte Schreiben serialisiert den Speicher erst
  beim Schreiben, und zwischen Schreiben und Zurücksetzen in einer Entscheidung läuft keins).
- **Drittes Review PR #81** (Abschnitt „Third review of PR #81“): ein Datensatz, der während
  der Entscheidung durch ein anderes Objekt ersetzt oder entfernt wird, kommt unter seiner
  Kennung zurück (auch in der gespeicherten Form) und wird im nächsten Takt neu entschieden;
  ein Hold ohne JSON-Form oder Einstellungen falschen Typs zählen als Änderung. Mutationen:
  G01–G13 des Reviewers und drei zur Bedingung des Zurücksetzens; alle scheitern außer G07
  (wie X08) und G11 (die Momentaufnahme nach `context_for`: `context_for` schreibt nichts).
- `tests/test_heal_config_link_v1530.py` (Paket G, 129 Tests): geschlossene Mengen wörtlich
  (Gründe, Werte, Änderungsarten gegen `ChangeKind`, Akteur gegen `heal_engine.MODULE`,
  Schlüssel des Plans, `CONFIG_CHANGE_WINDOW_S = 86400`); Normalisierung (alles Seltsame wird
  unbekannt, nie ein Fehler); Wahl der Versionen im Zeitfenster mit Deduplizierung, beiden
  Fenstergrenzen auf einen Gleitkomma-Schritt genau, Gleichstand (auch auf der Seite der
  Basis), A→B→A, fehlender Basis und Änderung vor dem Fenster; ein Zufallstest mit 8000
  Verläufen gegen simulierte **echte** Änderungszeiten und gegen eine aus den Regeln
  geschriebene Erwartung (jedes Ergebnis mindestens 20-mal); „keine Änderung gesehen“ wird
  gegen die **wahre** Zeitleiste geprüft (442 von 1548 solchen Läufen haben eine echte Änderung
  im Fenster, deshalb unbekannt), und kein Lauf und keine Eingabe ergibt `diff_proven = false`
  (eigener Test über 1500 simulierte Speicher und jede Art von Vergleich); der Vergleich mit echten
  `ConfigDiff`-Objekten und dem echten Anbieter des Configuration Managers; Auftragstests 14,
  18, 19 über `assess` und `run_preflight`; Gleichheit der Sicherungsfakten mit
  `heal_preflight._backup_facts` auf einem sauberen Speicher und jede Abweichung auf einem
  seltsamen; ein Test mit dem echten Core: **null Router-Aufrufe**, nur der Vergleich beim
  Anbieter; ein Test über einem beschädigten und einem gelöschten Artefakt: genau ein Speichern
  des Versionsindex und ein Ereignis `configuration.integrity_failed` (`corrupt` bzw.
  `missing`), beim zweiten Lesen nichts mehr. Die Fälle
  des Reviews von PR #82 (Änderung vor Monaten, verdeckte frühere Änderung, A→B→A und fehlende
  Basis über die Anbindung, einseitige Konfiguration) sind eigene Tests; sie scheitern auf dem
  Stand vor dem Review. Mutationsprüfung auf grünem Stand: zuerst 85 Mutationen von
  `heal_config_link.py` und dem Plan in `heal_playbooks.py`, alle scheitern (zehn erst nach
  neuen Tests: Adresse in einem Code, Live-Verweis mit Sicherungskennung, Grund außerhalb der
  Menge, neueste nutzbare Version, nachträglich veränderter Vergleich, seltsame
  Bereichseinträge, kurze Prüfsumme, geschlossener Core, Grenze im async-Weg, alle geänderten
  Bereiche im Plan; eine elfte, Reihenfolge nach Zeit, fiel vorher nur zufällig). Nach dem
  Review: 111 Mutationen (die 85, zwölf davon an den neuen Code angepasst, und 26 neue, je
  eine für jede geänderte Regel: Konstante, Fensterlänge, Grenze der Basis, fehlende Basis,
  zu alte Änderung, Gleichstand, belegtes „keine Änderung“, A→B→A, Änderung vor dem Fenster,
  Basis und Ende des Vergleichs, Zeitgrenzen, Sicherung des Plans, Ende des Fensters,
  `before` als Pflicht, Anker in `ConfigLink` und im async-Weg, einseitige Konfiguration,
  unlesbare Einträge); 106 scheitern sofort, fünf erst nach neuen Tests (neueste Version
  strikt vor dem Ende, zweimal; Sicherung des Plans im Fakt; erste statt letzter Änderung in
  `config_change_24h`; Markierung einer ganzen Konfiguration ohne Option). Die Prüfung auf
  einen `str` in `config_change_24h` ist gleichwertig ohne sie (die Buchstaben eines `str`
  sind keine Bereiche) und deshalb keine Mutation. Zweites Review: die drei Eingaben des
  Reviewers (noch nicht gesicherte Änderung, A→B→A ohne gespeichertes B, neuer Inhalt genau zum
  Beginn) sind eigene Tests und scheitern auf dem vorigen Stand; 115 Mutationen (vier
  angepasst, darunter die, die `no_change_seen` wieder zu `false` macht – im Fakt und beim
  leeren Vergleich –, und vier neue: Grund, Anzeige-Flag, `to_dict`, `missing` im Docstring),
  alle scheitern.
- `tests/test_heal_verify_v1530.py` (Paket H, 465 Tests nach dem zweiten Review von PR #83): Auftragstests 15 (fehlgeschlagene
  Reparatur: `partial` und `not_resolved`), 16 (erfolgreiche Prüfung), 17 (fehlgeschlagene
  Prüfung), 21 (Verwaltungsweg verloren: `new_fault`, auch ohne Aktion) und 23 (Neustart des
  Routers während der Aktion: `new_fault`; beim geplanten Neustart die Wirkung); jede der fünf
  Klassen; „von selbst behoben“ für jede Aktion ohne Schreiben und als einziges gutes Ergebnis
  in 1.53.0; „unbekannt ist nie Erfolg“ für **jedes** Kriterium, jede Aktion und beide Seiten
  (wörtliche Liste, welcher Fakt welches Kriterium speist) und für jeden Fakt; jeder Wächter
  einzeln schlechter (gewinnt auch gegen Unbekanntes); Grenzen der Client-Toleranz, des WAN
  und des Vorfalls (17 Fälle); alle Zeitgrenzen und ein Wanduhrsprung über `SafetyClock`;
  Bindung (`valid`, `other_action`, `other_snapshot`, `tampered` für jedes abgeleitete Feld,
  jede Eingabe, einen geteilten `Fact`, eine Konstante) und die bekannte Grenze der stimmigen
  Fälschung; genaue Typen und Schranken; keine Namen und Adressen im Ergebnis; 32 000
  Zufallsfälle gegen ein eigenes Orakel aus den Eingaben für **jede** der acht Aktionen, mit
  zufälligen Altern der Fakten, frühen Verlusten, Wanduhrsprüngen und Haltezeiten (jede Klasse,
  die eine Aktion erreichen kann, wird erreicht); „unbekannt ist nie Erfolg“ auch für zu alte
  Fakten und Fakten unbekannten Alters; je ein Test pro Review-Punkt (P1-1 bis P3-10), der auf
  dem Stand 6d6e277 scheitert, außer den Grenztests für die acht Überlebenden des Reviewers,
  die auf dem alten Code schon gelten und die Mutationen töten;
  geschlossene Mengen und Konstanten als wörtliche Listen; Reinheit per AST. Der Sammler:
  jeder Grund für unbekannt, kaputte Quellen ohne Ausnahme, und mit dem echten api und
  Coordinator aus `tests/full_router_kit.py` nach zwei Polls **null zusätzliche
  Router-Aufrufe** (Aufrufliste gleich, kein Refresh) bis zum Ergebnis „von selbst behoben“.
- **Mutationsprüfung Paket H:** 78 gezielte Lockerungen an `heal_verify.py` (Reihenfolge der
  Klassen, Torprüfung und beide Zeitkonstanten, jede Regel des Vorfalls, jeder Wächter, Ziele
  und Wirkungen, Zuordnung, Bindung, Sammler) auf grüner Grundlinie. Im ersten Lauf überlebten
  fünf (und eine passte nicht, falsche Einrückung im Skript): `partial` zu früh endgültig, ein
  vorher fehlender Zieldienst als gehalten, Bindung ohne Parameter, Bindung ohne Wartezeit,
  und „gehalten zählt als gelöst“ für das Hauptkriterium. Für die ersten vier kam je ein Test
  dazu; im zweiten Lauf ließen 77 der 78 mindestens einen Test scheitern. Die letzte ist
  gleichwertig: das Hauptkriterium ist nie `held` (es hat sich geändert oder nicht; der
  Zufallstest hält das fest).
- **Mutationsprüfung nach dem Review von PR #83** (grüne Grundlinie, 424 Tests): die 60
  Mutationen des Reviewers: 50 passen auf den neuen Code und scheitern alle, darunter seine
  acht Überlebenden G7, T2, R1, R3, R4, X3 und S8; die zehn, deren Code sich geändert hat
  (G4, G6, C2, C3, P3, P7, U1, U2, S10, S12), liefen als elf angepasste Mutationen mit gleicher
  Absicht und scheitern alle (U1 eingeschlossen). Neu: 55 Mutationen, mindestens eine je
  geänderter Regel (Alter beider Seiten, unbekanntes und negatives Alter, Beginn des
  Poll-Ausfalls, Frische der Dienste, jede strenge Zeile, Haltezeit, `planned_end`,
  Wanduhr, Client-Regel und Funkwächter, früher Verlust, beide Seiten schlecht, Zukunft nicht
  endgültig, quittierte Vorfälle, `None` beim Schreiben, genaue Typen); 54 scheitern (drei erst
  nach je einem weiteren Test), eine ist gleichwertig: `call_result` aus der Prüfung in
  `_untampered` zu nehmen ändert nichts, weil `call_result` in `binding` steckt. Die 78 eigenen
  Mutationen, angepasst: 72 von 74 scheitern; `held_counts_as_primary` ist gleichwertig wie
  zuvor, `dependants_worse_off` traf toten Code (entfernt; dieselbe Mutation an der neuen Regel
  scheitert).
- **Nach dem zweiten Review von PR #83:** das Orakel ist aus den Regeln neu geschrieben (es
  kennt die Dauerregel, den angekündigten Ausfall, die Client-Regeln ohne und mit Schreiben, die
  Stufen der anderen Vorfälle und die einmalige Verlängerung), mit den 18 Fehlalarmen des
  Reviews als feste Fälle (Wechsel 2,4 → 5 GHz, das einzige Telefon geht, umbenannte
  AP-Schnittstelle, je auch nach einem erfolgreichen Neustart; fremder offener Vorfall;
  einzelner fehlgeschlagener Poll; Neustart bei +30 s; `interface.cycle` auf wan bei +10 s;
  Zwangstrennung 100 s und 130 s). Zwei Eigenschaften über alle Zufallsfälle: unbekannt oder
  veraltet ist nie `resolved`; ohne ausgeführtes Schreiben ist nichts ein Fehlschlag der
  Reparatur, und andere Client-Zahlen ändern das Ergebnis nie. Je ein Test pro Punkt NEW-1 bis
  NEW-8 scheitert auf dem Stand vor dem Review (außer den Grenztests N36 und N43, die auf dem
  alten Stand schon gelten und Mutationen töten); NEW-5 ist nur Doku.
- **Mutationsprüfung nach dem zweiten Review** (grüne Grundlinie, 461 Tests): 158 Mutationen,
  100 aus den Proben beider Reviews (angepasst, wo sich der Code geändert hat) und 58 neue,
  mindestens eine je neuer Regel (Client-Auskunft, Funkregel nur bei Gesamtverlust, 0 erst ab
  3, Dauer 120 s, angekündigter Ausfall, `wan_down_s`, Stufen der Vorfälle, gehaltene
  abhängige Router, lesende Aktionen in `planned_end`, Speicherform, Verlängerung). 155
  scheitern. Überlebt haben drei: N9 ist gleichwertig (der Zweig „Lösung ohne bekannte
  Bestätigungszeit“ ist unerreichbar, weil die Altersregel ihn vorher abfängt); R2l
  (`wan_down_s` ohne Alter oder mit negativem Alter) und R6f (gerundetes Alter in der
  Speicherform) bekamen je einen Test, der sie tötet. Danach kam die gehashte Form im Vergleich
  dazu (oben); ihr Mutant (die Zeile entfernt) scheitert an zwei Tests.
- Der unique_id-Snapshot (`tests/test_unique_ids_snapshot_v1494.py`) ist unverändert grün:
  C1 bringt keine Entität. Seit K1 hält er zusätzlich die 8 Kennungen von Self-Healing fest
  (`EXPECTED_SELF_HEALING`): mit dem Modul an kommen genau sie zu den 130 vorhandenen dazu,
  mit dem Modul aus keine; keine vorhandene ändert sich.
- `tests/test_heal_events_audit_v1530.py` (Paket K1, 95 Tests): Namen, Grenzen, Audit-Typen,
  Pflicht- und Sicherheitszustände, Daten- und Nutzdatenschlüssel als wörtliche Listen; die
  ganze Kantentabelle des Modells (32 Kanten) gegen den Ereigniszustand; genau ein Audit-Eintrag
  je Übergang mit den genauen Daten, keiner je Takt; Abschluss, Neustart (der Eintrag der
  Neustartregel einmal), kürzerer Verlauf, vergessene Datensätze, Zeitordnung; Warteschlange
  ohne Core, Grenze 100, `delayed`, abgelehntes Präfix, fehlschlagendes `emit`, Schließen;
  jede Stelle, an der die Engine das Journal aufruft (Start, hinzugekommene Router, Vorfall,
  Takt, Stopp) schreibt ihre Übergänge sofort; das Signal genau einmal je Durchgang mit
  Änderung; Ereignis mit genau den 14 Schlüsseln, ohne Adresse, Titel oder Geheimnis,
  `EventOrigin.local`, kein Ereignis für eine Meldung von außen, Rate 30/60 s, ein verworfenes
  Ereignis behält seinen Audit-Eintrag, fehlschlagender Bus und Geräteabfrage; eine
  Vorfall-Kennung, die der Core nicht annimmt, fehlt im Eintrag; mit dem **echten Core**:
  gespeicherte Einträge, Maskierung lässt Kennungen stehen, Time-Machine-Marken der Art
  `audit_event` mit der Zeit des Eintrags, nichts für Nicht-Administratoren, die Konstanten
  des allgemeinen Rings wörtlich, der Ring mit 1100 Einträgen für sieben Module und den Core
  ohne Verdrängung, Zusammenleben mit dem Präfix `self_healing.manual.` von K2 und
  Time-Machine-Marken für `self_healing.manual.action`;
  Security-Veto: kein Security Center → unbekannt und vor der
  Faktenquelle, ruhiges Security Center → Freigabe nötig, offene Erkennung → Not Safe (der
  Datensatz bleibt RECOMMENDED/READ_ONLY), eine Faktenquelle kann Erkennungen weder verstecken
  noch erfinden, welche Erkennungen zählen, elf Arten eines unbrauchbaren Security Centers →
  unbekannt, Importfehler → unbekannt, die Kopie des Kontexts behält den Fakt.
- `tests/test_heal_entities_v1530.py` (Paket K1, 33 Tests): unique_ids, Optionen und
  Schlüssel wörtlich; Aufzählungs-Sensoren mit Optionen, eingefrorene Beschreibungen, englische
  und deutsche Texte; statisch: kein Knopf, kein Schalter, kein Dienst, kein `api`, kein
  `store.now(`; Werte (Flotten-Modus mit `mixed`, ein unbekannter Router macht ihn unbekannt,
  unbekannte Sicherheitszeit, Auto-Heal, Modus je Router mit Hold, Zähler, 30-Tage-Fenster mit
  beiden Rändern, Verdrängung und unlesbare Zähler, letztes Ergebnis); Entitäten
  (Verfügbarkeit, auch bei einer Engine, die noch lädt, Werte, Gerät, Kategorie, Fehler beim
  Lesen, Signal); Lebenslauf (einmal angelegt, aus entfernt und an wieder angelegt, aus vor dem
  Speichern der Optionen, aus beim Start, an ohne laufende Engine entfernt nichts, kein
  Entitätsregister wird angelegt, Umzug der Flotte beim Entladen, kaputtes Modul, Plattformen
  bleiben); **null zusätzliche Router-Aufrufe**: zwei Polls mit `full_router_kit`, Modul aus
  gegen Modul an mit allen 9 Entitäten gelesen, dieselbe Aufrufliste.
- Acht vorhandene Tests in `tests/test_heal_x_engine_v1530.py` bekommen ein ruhiges Security
  Center (Fixture `quiet_security`): ihre Faktenquelle meldete „0 Erkennungen“, und seit K1
  gilt der Fakt der Engine.
- Sechs vorhandene Tests des Audit-Logs (`tests/test_core_audit.py::test_case14_rings_are_separate_and_bounded`
  und fünf in `tests/test_core_audit_general_quota.py`) rechnen mit 1100 Einträgen und sieben
  Modulen (die Liste der Module nennt jetzt `time_machine` und `self_healing`, das
  überzählige Modul ist das achte).
- **Mutationsprüfung Paket K1:** 92 gezielte Lockerungen auf grünem Stand (34 am Journal, 25 an
  den Entitäten, 25 an der Engine, 3 an den Plattformen `sensor`/`binary_sensor`, 3 an den
  Anteilen des Audit-Logs, 2 an der Time-Machine-Zuordnung): je eine
  Regel entfernt oder gelockert, etwa kein `rollback_failed`, Eintrag der Neustartregel nicht
  oder alles neu geschrieben, keine Zeitordnung, Entscheidung und Risiko an jedem Eintrag,
  Schlange ohne Grenze oder mit Verlust des neuesten, `delayed` nie, nie sicherheitsrelevant,
  keine Pflichttypen, halbe Registrierung bleibt, Rate 31 oder doppeltes Fenster,
  `EventOrigin.remote`, ein Schlüssel `host` in den Nutzdaten, Fehler von Bus oder `emit`
  werfen; Flotten-Modus ohne `mixed`, Zähler mit Endzuständen, Fensterrand, Fehlschlag ohne
  Ausführung, Verdrängung ignoriert, letztes Ergebnis das älteste, unbekannt als falsch,
  `store.now()`, immer verfügbar, falsches Signal, nicht Diagnose, aus ohne Entfernen, ein
  angelegtes Entitätsregister; Security-Veto nur `open`, ohne Flotten-Erkennungen, ohne
  Prüfung von `loaded`/`enabled`/`ready`, unlesbare Erkennung übersprungen, Fehler als 0,
  Faktenquelle gewinnt; Journal nicht gestartet, gebunden oder geschlossen, je eine fehlende
  Stelle des Journals in der Engine, Engine ohne Journal, keine Entitäten, kein Entfernen beim
  Ausschalten, keine Gerätekennung; Plattformen ohne Self-Healing oder mit einem Fehler, der die
  Plattform scheitern lässt; Ring zurück auf 1000, sechs Anteile, kleinerer Modulanteil; eine
  andere Art oder keine ausdrückliche Zuordnung für `self_healing.`; das Journal mit dem Präfix
  `self_healing.manual.` oder einem anderen Modulnamen. Im ersten Lauf überlebten 13; für 12 kam
  ein Test dazu (Signal je
  Durchgang mit Änderung, abgelehnte Vorfall-Kennung, ein unbekannter Router macht den
  Flotten-Modus unbekannt, APPROVED zählt nicht als offene Freigabe, unlesbare Zähler des
  Speichers, ladende Engine, Neuladen des Gastgebers ohne laufende Engine, sofortiges Journal
  bei Start, hinzugekommenen Routern, Stopp und Takt, ausdrückliche Zuordnung `self_healing.` in
  `_MODULE_KINDS`). Jetzt scheitern 91 von 92. Eine bleibt
  gleichwertig: `_ended_at` prüft, dass der letzte Verlaufseintrag der Zustand des Datensatzes
  ist; das Modell lehnt jeden anderen Datensatz schon beim Bauen ab (`heal_model`, Prüfung
  `history`).

Nicht geprüft (Paket K1): in einer laufenden HA-Instanz (Entitätsregister, Umzug der
Flotten-Entitäten zwischen echten Einträgen, Anzeige im Logbuch, Time Machine im Browser); das
echte Security Center mit echten Erkennungen (die Tests nehmen Attrappen mit denselben
Attributen); die Übergänge ab WAITING_APPROVAL im laufenden Betrieb (es gibt sie in 1.53.0
nicht, geprüft sind sie nur am Journal mit gebauten Datensätzen); die 30-Tage-Zähler nach einem
Neustart mit vorher verdrängten Datensätzen (QUESTION K1-5).

- `tests/test_heal_escalation_v1530.py` (Paket I, 99 Tests nach dem Review von PR #91; dazu
  Verdrängen nimmt den abgeleiteten Schalter mit, unbekannte und künftige Endzeiten ohne
  Restzeit und nur für Administratoren, gleiche Endzeiten, Plan ohne Erklärung bleibt `null`,
  eine Sicht je Plan, die letzten zehn Kennungen, Freiwerden der Versuche, `admin_only` des
  Plans; `tests/test_heal_l1_v1530.py` hält zusätzlich fest, dass `heal_verify`,
  `heal_playbooks` und `heal_config_link` wie `heal_preflight` zur Laufzeit nicht geladen
  werden, `heal_escalation` aber schon): Form des Moduls (per AST rein,
  keine Uhr, kein Async), geschlossene Mengen; Tabellen: was jeder Ausgang einer schreibenden
  und einer lesenden Aktion zählt, nie ausgeführte und offene Datensätze, unbekannte Aktion,
  Bedingungen der Gutschrift, manuell/automatisch, falsche Eingaben; Schutzschalter: sofort
  offen, `rejected` 1 automatisch / 2 manuell, Erfolg schließt nie, gespeichert gewinnt,
  Bestätigung → halb offen → Probe, Fehlschlag zur Bestätigungszeit und unbekannter Zeit zählt,
  Bestätigen nur Administrator und als Kopie, kein Zeitsprung ändert die Phase; Abklingzeit,
  Versuche, Reihenfolge des Urteils; Flotte: 3 in 24 h, Abstand genau 24 h, Fenster des
  Zählers, Lesendes und Gutgeschriebenes zählt nie, gespeichert gegen abgeleitet, unbekannte
  Zeit als jetzt, Grenzen; Einträge, Holds, Pause, Grenzen der Liste, Playbooks; die Sicht
  ändert nichts; Rundreise über einen Neustart; `apply_outcome` stimmt nach dem Speichern mit
  der Sicht überein (Zufall); Zufallsläufe (6 Startwerte × 150) gegen ein unabhängiges
  Bezugsmodell für Phase, Zähler und Flotten-Pause; Anbindung: `plans` mit `explanation.loop`
  und Sperrgründen, abgeleiteter Schalter im Kontext, Flotten-Pause in Kontext, Plan und
  `effective_mode`, Block `escalation` nur für Administratoren, unlesbare Sicht sperrt und
  zählt, Modul aus schreibt nichts.
- **Mutationsprüfung Paket I:** 42 gezielte Lockerungen (36 an `heal_escalation.py`, 6 an der
  Anbindung in `heal_engine.py`). Im ersten Lauf überlebten 5 von 36; für 3 kam ein Test dazu
  (Zählfenster der Flotte am Rand, nie ausgeführter Datensatz ohne Playbook,
  `derived_from_records` bei gespeichert offenem Schalter), dazu einer für die Flotten-Pause in
  `effective_mode` (überlebte unter den 6 der Anbindung). Jetzt scheitern 40 von 42. Zwei
  bleiben gleichwertig: die Prüfung „vom Administrator aus WAITING_APPROVAL“ (das Modell lädt
  keinen anderen Verlauf, ein Test hält das fest) und `remaining_s` einer abgelaufenen Pause
  (`FleetState.paused_until` ist dann schon `None`).

Nicht geprüft (Paket I): in einer laufenden HA-Instanz; mit echten Ausgängen (in 1.53.0 führt
nichts aus, alle Datensätze in den Tests sind gebaut); das Panel zeigt den neuen Block der
Übersicht noch nicht (keine neuen Texte, kein neues Bundle); der Render-Test des Panels lief
lokal nicht (er braucht `esbuild`, nicht installiert), die übrigen 51 Frontend-Tests laufen.

Nicht geprüft (Paket E): ob der Sicherheitsuhr-Stand `high` in einer laufenden Instanz bei
einem echten Zurückstellen der Systemuhr so steht wie im Test (die Tests stellen die Uhr des
Speichers von Hand); die Sicherheitszeit der Entscheidung einer Freigabe (gibt es im Modell
nicht, Pflicht 7 für C2); die Zeit eines Sprungs der Wanduhr (kennt der Speicher nicht; große
Abstände sperren deshalb lange, Abschnitt 7.1 „Strenge, die bleibt“); der Sammler gegen den echten Core, das echte Network Intelligence und
das echte Security Center in einem laufenden HA (die Tests nehmen Attrappen mit denselben
Attributen; nur api, Coordinator und Speicher sind echt); ob `primary_identity_status`,
Fähigkeiten und Versionsindex auf der Flotte die Werte tragen, die die Tabelle in 7.1 annimmt;
der Sammler über `hass.config_entries` mit echten Einträgen; die Aufrufer (Engine, Routen,
Executor), die es noch nicht gibt.

Nicht geprüft (Paket G): der Versionsindex einer echten Flotte (die Tests nehmen den echten
Core mit dem Test-Anbieter und Attrappen der Versionen mit denselben Attributen); die Wahl des
Paars nach einem echten Sprung der Wanduhr (Grenze oben in 7.2); eine Faktenquelle, die die
Anbindung wirklich benutzt (gibt es noch nicht); Laufzeit des Vergleichs bei großen Archiven.

Nicht geprüft (Paket H): die Prüfung gegen echte Router und eine laufende HA-Instanz; ob
Network Intelligence einen Vorfall nach einer echten Reparatur mit `cleared` löst (die Tests
nehmen Attrappen mit denselben Attributen, der Sammler auch das echte api und den echten
Coordinator); ob 600 s auf jeder Flotte für zwei stabile Polls reichen (bei 300 s
Poll-Abstand unter CPU-Last nur knapp); ob PIDs aus `service_instances` auf allen
OpenWrt-Ständen bei einem Neustart wechseln; die Anbindung (Engine, Speicherfelder,
Übergänge), die es noch nicht gibt. Nach dem Review: ob `coordinator._failure_since` in jeder
HA-Version so heißt (privat, nur gelesen; fehlt es, ist ein Ausfall nicht gemessen, streng);
wie viele Router der Flotte Dienste nur über `rc/list` liefern (dort sind Dienste immer
unbekannt); ob jeder Client des echten Coordinators eine Funkschnittstelle trägt (im Code
jeder Weg über hostapd und iwinfo, im Test das echte api; ein Client ohne sie macht den
Funkwächter unbekannt).

- `tests/test_heal_guard_buttons_v1530.py` (Paket K2, 104 Tests): aufgezeichnete Router-Aufrufe
  jedes Knopfes und Schalters gleich denen von main (ohne `hass`, mit Core, mit Core und Engine,
  ohne Core mit Engine, Modul aus in vier Formen, Audit kaputt); Ablehnung je Knopf und Schalter
  (19 Fälle) mit Stellvertreter-Halter, kein Aufruf, ein Eintrag `refused_busy`; Hold blockiert
  nicht; Sperre während des Aufrufs (die Engine bekommt `router_locked`), geteilte Sperre, letzte
  Freigabe, von einem Administrator entfernte Sperre (ein alter Druck tritt nie einer fremden Sperre bei und löscht nie den Anteil der aktuellen); Ziel außerhalb der geschlossenen Menge wird `other`; Freigabe nach Ausnahme,
  Zeitüberschreitung, `False` und Abbruch; Felder des Eintrags ohne Adresse, Name, SSID,
  UCI-Abschnitt, MAC, Passwort (der Titel des Eintrags ist klein geschrieben, damit keine
  zufällige Kennung ihn enthält); Quelltext-Prüfung, dass jeder Schreibaufruf in `button.py` und
  `switch.py` im Wächter steht. Nach dem Review von PR #85: unterbrochene Reparatur nach einem
  Neustart (der Neustart-Knopf und alle 19 Drücke laufen, Audit `interrupted_repair`; eine
  laufende Aktion ohne Marke lehnt weiter ab); Router-Aufruf nach weniger als 50 ms mit nicht
  geladenem Core und mit hängender Benutzersuche, die Suche erst nach dem Aufruf und ohne Sperre,
  Obergrenze 2 s festgehalten, Abbruch während der Suche; Freigabe einmal wiederholt, danach die
  eigene Sperre weg (nie eine fremde), ein späterer Druck sperrt wieder; Fehler im Wächter nach
  genommener Sperre gibt sie zurück und lehnt nie ab; Benutzer und Kontext für jeden der 19
  Drücke; jedes Nachladen nach der Freigabe; Engine ohne Core-Bindung nimmt keine Sperre und
  erfindet keine Router-Kennung. Nach Review 2: der Eintrag eines Drucks überlebt einen vollen
  Ring mit 5000 Einträgen `self_healing.action_proposed` (Sicherheitsring, Datenschutz-Test
  prüft den Ring); eine Ablehnung wartet nicht auf die Benutzersuche (unter 50 ms). Mutationsprüfung auf grünem Stand (CHANGELOG, Paket K2).

Nicht geprüft: auf Routern (es gibt keinen Router-Aufruf), in einer laufenden HA-Instanz
(die C1-Tests laufen mit einem nachgebildeten `hass`, dem echten Network-Intelligence-Motor
und HAs echter View-Hülle auf einem aiohttp-Testserver; Optionsfluss, Neuladen und Diagnose-
Download nicht in echtem HA), mit echten Plattenfehlern außer dem nachgestellten `WriteError`,
mit mehr als einem Prozess auf derselben Datei, und die Größen mit Datensätzen, die alle
Felder bis an ihre Grenzen füllen (gemessen ist nur der Datensatz der Tests).

**Bekannte Grenzen und TODO (Review P3 und Folgen):**

- `binding_hash` und `state_fingerprint` sind sha256-Werte; die Maskierung des Core hält
  64 hex für Schlüsselmaterial. Die Tests nehmen genau diese zwei Felder aus
  (`DIGEST_FIELDS`); wer die Datei später mit der Maskierung des Core anzeigt (Paket J/K), muss
  sie ebenso als Prüfsumme kennzeichnen, sonst werden sie geschwärzt.
- Die Prüfung schlüsselartiger Namen (`_token`) lehnt jetzt auch Abschnitte ab, die wie JWT-,
  API-Schlüssel- oder Base64-Stücke aussehen (ab 12 Zeichen mit Groß-, Kleinbuchstaben und
  Ziffern, oder ab 16 Zeichen mit mindestens 4 Ziffern). Ein echter Router-Name dieser Form
  (etwa `Wohnzimmer12AP`) würde ebenfalls abgelehnt; der Datensatz entsteht dann nicht. Keine
  Heuristik erkennt jeden Schlüssel.
- Zeit, in der HA aus war, zählt auf der Sicherheitsuhr höchstens 900 s (Abschnitt 5.2): nach
  einer langen Pause dauern Abklingzeiten und Holds entsprechend länger. Die Engine fragt die
  Uhr seit C1 alle 300 s ab (Test `test_the_tick_reads_the_safety_clock_every_five_minutes`).
- Ein Start mit einer Wanduhr über der Höchstmarke kann eine Wartezeit um höchstens 900 s
  verkürzen (Abschnitt 5.2); das ist von echter Ausfallzeit nicht zu unterscheiden. Eine Wanduhr,
  die bei jedem Start um weitere 900 s vorgeht, gewinnt 900 s je Start (Test des Reviewers
  `test_restart_loop_with_ever_further_ahead_clock_gains_n_steps`).
- Ein kaputter Datensatz, der beendet ist (etwa RESOLVED oder FAILED), aber im Verlauf
  EXECUTING zeigt, sperrt seinen Router bis zur Freigabe durch einen Administrator (streng
  gewählt, siehe Abschnitt 5). Der
  Modelltest des Reviewers `test_clock_wrong_then_corrected_gains_time` (reine Wanduhr, ohne
  monotone Zeit) bleibt deshalb grün; im Speicher gilt dieser Weg nur für die erste Beobachtung
  nach einem Start.
- Die Freigabe-Frist (`approval.expires_at`) prüft der Guard des Core (Paket C2); dort muss ein
  Sprung der Wanduhr zurück eine Freigabe ebenfalls nicht verlängern.
- Ob ein Administrator wirklich ein HA-Administrator ist, prüfen die Routen (C2); der Speicher
  sieht nur die Akteursart. Das Audit dieser Eingriffe kommt mit Paket F/K.

---

## 18. Der Schreibweg C2 im Überblick

Stand: Paket C2-H (Plan `docs/plans/2026-12-06-self-healing-c2-schreibweg.md`, Status-Kopf).
Alles in diesem Abschnitt ist im Code gebaut und mit Tests geprüft. An einem Router ist nur
geprüft, was in 18.6 als belegt steht. Ausgeliefert wird es mit geschlossenem Riegel (18.4).

### 18.1 Was ausgeführt werden kann

Es gibt genau eine Aktion: `service.restart` mit `service = dnsmasq`.
`heal_catalog.EXECUTABLE_IN_RELEASE` enthält dafür `observe.evaluate` und `service.restart`.

- Sie ändert keine Konfiguration. Ausgeführt wird sie über
  `api.restart_service_typed("dnsmasq")`, also über den ubus-Aufruf `rc init` mit fester
  Dienstliste.
- Einziger Aufrufer ist `heal_executor.py`. Das hält ein statischer Test fest.
- Die Unterbrechung schätzt der Katalog auf 2 s (`est_outage_s`). Gemessen wurde an einem AP
  unter 1 s, die Schätzung ist also konservativ.
- Es gibt keinen Rollback: Ein Fehlschlag endet in ESCALATED oder in
  MANUAL_RECOVERY_REQUIRED.
- Vorgeschlagen wird die Aktion nur vom Playbook A `dns_recovery`. Dafür müssen alle diese
  Bedingungen gelten:
  - Network Intelligence meldet den Vorfall `system_service_restart` für dnsmasq.
  - Der Dienst ist eingeschaltet und läuft nicht oder ist in einer beobachteten
    Neustart-Schleife (`ServiceFact.faulty`).
  - Die Ursache liegt auf diesem Router, nicht an WAN oder Upstream.
  - Der Vorfall hängt nicht nur zeitlich mit etwas zusammen, und mindestens eine
    Quellfamilie hat ihn beobachtet.
  - Die Fähigkeit `data.services` ist ausdrücklich vorhanden.
  - Es gibt keine ungeprüfte gespeicherte Änderung im DHCP/DNS-Bereich.
  - Außen ist **gemessen** gesund: Die Stufe `internet` der Diagnosekette antwortet (seit
    C2-I aus den periodischen HA-Runden, 18.9).
  - Die DHCP-Pool-Bedingung aus C2-H ist **seit C2-I entfallen** (18.5).

### 18.2 Ablauf und Zustände

```
Vorfall (Network Intelligence) → Observe-Datensatz (observe.evaluate)
  → Kandidat als eigener Datensatz (service.restart), der Observe-Datensatz schließt
    mit superseded_by_candidate
  → PROPOSED → [Admin: Vorabprüfung] → PREFLIGHT → WAITING_APPROVAL
  → [Admin: Freigabe mit Häkchen „gespeicherte Konfiguration ist die laufende“]
  → APPROVED → letzte Vorabprüfung, Schleifenprüfung der Engine, authorize+consume
  → EXECUTING (dauerhaft geschrieben, mit Vorher-Schnappschuss) → Gatter → ein Aufruf
  → VERIFYING → RESOLVED | MANUAL_RECOVERY_REQUIRED | FAILED → ESCALATED
```

- **Nur im Modus „Freigabe“.** Ein Router steht standardmäßig auf Observe (E1). Den Modus
  stellt ein Admin je Router um. Auto-Heal ist nicht Teil von C2.
- **Backup:** Vor der ersten Vorabprüfung wird ein Backup über den Configuration Manager
  angelegt, mit einer Gesamtfrist von 420 s. Ist das Modul aus, gilt `backup: not_available`.
  Ein Fehlschlag führt zu CANCELLED `backup_failed`.
- **Eine Freigabe gilt für genau eine Ausführung** (E4). Sie ist an `binding_hash` und
  `preflight_fingerprint` gebunden, und das Ticket an `write_seq` und `attempt_no`.
- **Unmittelbar vor dem Aufruf** prüft das Gatter `_call_gate` diese Punkte:
  - Riegel und Modus;
  - Hold;
  - Wartung (Datensatz und Network Intelligence);
  - bei einem DNS-Neustart die Nachbarn: keiner sperrt (`neighbour_blocks`), und die zu
    bestätigenden sind live genau die bestätigte Menge (`neighbours_changed`, 18.10);
  - Schutzschalter (gespeichert und aus der Schleifenansicht);
  - Security-Veto ab `warning`.

  Ein unbekannter Stand sperrt ebenfalls.
- **Nie gesendet:** Wird der Aufruf nicht gesendet (Sperre, kein API-Objekt, Executor lehnt
  ab), endet der Datensatz als FAILED `call_not_sent_<code>` und danach ESCALATED
  `call_not_sent`. Das zählt nicht für den Schutzschalter. Seit C2-H gilt das auch für eine
  Ablehnung des Executors nach dem dauerhaften EXECUTING. Der Datensatz bleibt nicht in
  EXECUTING hängen.
- **Schleifenprüfung zweimal (C2-H):**
  - Vor dem Einlösen der Freigabe fragt die Engine die Schleifenansicht selbst, zusätzlich
    zum Speicher. Bei unbekannter Ansicht bricht sie mit `loop_view_unknown` ab, bei einer
    Sperre mit deren Grund.
  - Dabei wird nichts eingelöst und nichts verbraucht.
- **Nachprüfung** (`heal_verify`, auf dem Engine-Takt von 300 s):
  - Ein Urteil gibt es frühestens nach `VERIFY_SETTLE_S` = 600 s und spätestens nach
    `VERIFY_MAX_WAIT_S` = 3600 s.
  - Eine Klärung zählt erst, wenn sie `VERIFY_CLEAR_HOLD_S` = 300 s gehalten hat. Bei später
    Klärung kommen einmal 480 s dazu.
  - Am Fensterende plant die Engine zwei Prüfungen, 60 s davor und 30 s danach.
  - Endzustand und `apply_outcome` stehen in einem dauerhaften Schreiben.
- **„Unbekannt“ ist nie Erfolg:**
  - `cannot_tell` und `verify_overdue` enden in MANUAL_RECOVERY_REQUIRED.
  - Ein unbekanntes `call_result` zählt als `inconclusive`.
  - Ein Datensatz, den ein Neustart von HA unterbrochen hat, endet nur in MANUAL oder
    ESCALATED und wird nie der Aktion gutgeschrieben.

### 18.3 Routen und Rechte

Basis: `/api/openwrt_router/enterprise/selfhealing/v1`. Für jede Route ist ein angemeldeter
Nutzer Pflicht; ohne Anmeldung antwortet HA selbst mit 401.

**Lesende Routen (GET):**

| Route | Wer |
|---|---|
| `overview` | Admins. Andere Nutzer nur, solange ein Eintrag das Panel für alle öffnet, und dann nur Zahlen |
| `actions`, `actions/{action_id}`, `settings`, `plans` | nur Admins |
| `facts` (nach 1.59.4, Abschnitt 18.10) | nur Admins |

Was die lesenden Antworten melden:

- `write_path_released` ist der Riegel allein.
- `write_path` heißt eingebaut **und** freigegeben.
- `viewer {admin, session}`.
- Router-Namen nur für Admins. Werte, die wie Adressen, Hostnamen oder IDs aussehen, werden
  verworfen.
- `plans[]` hat die Blöcke `preflight` und `escalation`, die Liste `blockers` und **seit C2-H
  `blocked_by`**. Das ist die Teilmenge, die eine Ausführung ohnehin stoppt:
  `write_path_not_released`, `breaker_open`, `router_held`, `fleet_paused`, `in_maintenance`,
  `cooling_down`, `max_attempts`, `history_unknown` (Schleifenansicht unbekannt) sowie
  `no_active_dhcp_pool` und `dhcp_pool_unknown` (dnsmasq-Neustart ohne aktiven DHCP-Pool;
  seit C2-I nicht mehr ausgelöst, die Codes bleiben gültig).
  Fehlt der Plan, bietet der Tab keine Freigabe an (`plan_unknown`).

**Schreibende Routen (POST):** nur für Admins mit Login-Sitzung (`token_type` normal), ganz
gleich, wie das Panel eingestellt ist.

| Route | Body | Erfolg |
|---|---|---|
| `settings` | `router_id`, `mode` (`observe`/`approval`) | 200 |
| `actions/{id}/preflight` | `{}` | 202 |
| `actions/{id}/approve` | `binding_hash`, `preflight_fingerprint`, `acknowledged: ["saved_config_is_running"]` | 200 |
| `actions/{id}/reject`, `…/cancel`, `…/escalate` | `{}` | 200 |
| `holds/release` | genau eins von `{router_id}` oder `{fleet: true}` (Flottenhalt, C2-H) | 200 `hold_released` / `fleet_hold_released` |
| `breakers/acknowledge` (C2-H) | `router_id`, `action_type`, `component` | 200 `breaker_acknowledged` |
| `actions/{id}/release-stuck` (C2-H) | `{}` | 200 `stuck_released`: Datensatz → MANUAL_RECOVERY_REQUIRED, der Router bleibt gehalten |

**Prüffolge jeder schreibenden Route:**

1. 403 `write_path_not_released`, solange der Riegel zu ist. Das gilt für jeden Aufrufer und
   kommt, bevor Body, Rechte oder Audit angefasst werden.
2. 403 für Nicht-Admins.
3. 403 `token_type_not_allowed`, zum Beispiel für ein Long-Lived-Token.
4. 410, wenn das Modul aus ist.
5. 503, wenn keine Engine läuft.
6. Prüfung des Bodys:
   - höchstens 4 KiB;
   - nur bekannte Schlüssel;
   - seit C2-H ist ein doppelter Schlüssel ein Fehler: 400 `duplicate_key`;
   - Fehler geben 400 oder 413.

**Antworten, wenn die Engine ablehnt:**

| Status | Fall |
|---|---|
| 409 `refused` mit `details.reason` | z. B. `breaker_not_open`, `no_hold`, `no_fleet_hold`, `state_not_allowed`, `action_busy`, `loop_view_unknown`, bei der Vorabprüfung `service_disabled_on_purpose` / `service_enabled_unknown` (`no_active_dhcp_pool` / `dhcp_pool_unknown` nur bis C2-H) |
| 404 | Datensatz oder Router unbekannt |
| 429 `rate_limited`, `details.reason = preflight_rate_limited` | seit C2-H: höchstens eine Vorabprüfung je Router in 30 s (Guard-Aktion `self_healing.preflight`). Vor den Admin-Prüfungen nur gelesen; gebucht wird erst, wenn ein Kandidat da ist. Der Zustand des Datensatzes wird vorher geprüft: Eine zweite Anfrage für einen Datensatz, der schon wartet, bekommt 409 mit `not_in_planning` |

**Rechte in der Engine:**

- Jeder Engine-Einstieg prüft den Riegel, den Schreibweg und die Admin-Sitzung mit
  `token_type` selbst.
- Den geladenen Router prüfen nur die Einstiege, die eine Aktion anstoßen oder freigeben
  (Modus, Vorabprüfung, Freigabe). **Ausnahmen:** Schutzschalter bestätigen, Halt eines Routers
  lösen, Flottenhalt lösen und einen Hängenbleiber lösen prüfen „geladener Router“ nicht. Ein
  Halt, ein offener Schutzschalter oder ein hängender Datensatz darf einen entladenen Router
  nicht überdauern; keiner dieser Schritte ruft den Router.
- Admin-Schritte laufen über die Guard-Aktion `self_healing.decide` (MUTATING, nur
  Admin-Nutzer).
- Die Freigabe läuft über `self_healing.service.restart` (CRITICAL, Prüfsumme =
  `binding_hash`).
- Es gibt keinen Dienst, keine Entität und keinen Knopf, der schreibt.

### 18.4 Der Auslieferungs-Riegel

`heal_engine.WRITE_PATH_RELEASED: Final = False` ist eine Code-Konstante. Keine Option, keine
Route und kein Speicherwert kann sie ändern. Das prüft ein AST-Test: Nur `heal_engine.py`
weist sie zu.

Solange sie aus ist, sperren:

- jede schreibende Route (18.3, Schritt 1);
- jeder Engine-Einstieg mit demselben Code;
- das Gatter vor dem Aufruf;
- seit C2-H der Executor selbst (`ExecutionRefused.NOT_RELEASED`).

Lesen, Beobachten, Entitäten und Speicher bleiben unverändert. Der Tab zeigt dann keine
Bedienelemente, sondern nur den Hinweis, dass Reparaturen noch nicht freigeschaltet sind.

**Bedingung zum Öffnen:**

- Eine Abnahme über das Panel an der echten Instanz. Die Schritte stehen im Plan unter
  „Was fehlt bis zum Öffnen des Riegels“.
- Danach die ausdrückliche Freigabe des Nutzers.

**Was sich beim Öffnen im Code ändert:**

- `WRITE_PATH_RELEASED: Final = True`.
- Die Tests, die den ausgelieferten Standard festhalten, werden bewusst angepasst und im PR
  begründet: `test_the_latch_is_off_by_default` und `…_nothing_assigns` (Quelltext
  `= False`) sowie die Asserts auf `write_path_released is False` in den Tests für Diagnose,
  lesende Routen und Fixtures.
- Das Frontend liest den Riegel zur Laufzeit (`write_path_released`) und braucht keinen
  Umbau.
- `_PANEL_VERSION` bleibt, solange das Bundle gleich bleibt. Ausnahme: Wird die Fixture
  `shFixture.json` (Mock „Riegel zu“) aus den echten Routen neu erzeugt, muss der Generator
  den Riegel für sie ausdrücklich auf zu setzen. Sonst ändert sich das Bundle, und dann ist
  ein neuer `_PANEL_VERSION` nötig.

### 18.5 Vorabprüfungen

`heal_preflight.py` (Abschnitt 7.1) prüft 13 Punkte. Die Fakten kommen nur aus dem Speicher,
es gibt keinen zusätzlichen Router-Aufruf.

Die erste Vorabprüfung gilt als `clear`, wenn allein `approval_valid`/`no_approval` sperrt; die
Freigabe gibt es da noch nicht.

**DHCP-Pool (C2-H, seit C2-I nur noch Auskunft).**

Entscheidung des Nutzers vom 2026-12-06: „Ja, auch ohne Pool“. Seit C2-I ist
`heal_preflight.DHCP_POOL_SERVICES` leer. Ein dnsmasq-Neustart braucht keinen aktiven Pool
mehr; auch ein Access Point, auf dem dnsmasq nur DNS macht, kann einen Vorschlag bekommen. Der
Fakt bleibt im Fingerprint, die Gründe bleiben als Codes gültig. So sah die Regel in C2-H aus:

- Der Fakt `dhcp_pools_active` ist die Zahl der eingerichteten, nicht ignorierten
  IPv4-DHCP-Pools. Er kommt aus dem `uci get dhcp`, das der Poll ohnehin liest
  (`coordinator.active_dhcp_pool_count`), und geht in den Fingerprint ein.
- Die Prüfung `components_known` bewertet ihn nur für einen dnsmasq-Neustart:
  - 0 Pools: FAIL `no_active_dhcp_pool`;
  - unbekannt, zum Beispiel vor dem ersten erfolgreichen Lesen: UNKNOWN `dhcp_pool_unknown`.
    Das sperrt ebenfalls.
- Auch der Vorschlag entsteht nur bei mindestens einem sicher bekannten Pool.
- Grenze: Ein Pool zählt, wenn er eingerichtet ist, ob dnsmasq gerade läuft oder nicht.
  Genau das ist der Fall für einen Neustart. Ob dnsmasq an einem AP ohne eigenen Pool nur DNS
  für Clients macht, wurde nicht erkannt; ein solcher Router bekam keinen Vorschlag.

**Die Sicherheitsbedingung seit C2-I** ist dieselbe wie für jeden Dienst-Neustart
(`components_known`):

- Der Dienst steht im frischen Poll, sonst `service_not_in_poll` (UNKNOWN, sperrt).
- `enabled` ist bekannt, sonst `service_enabled_unknown` (UNKNOWN, sperrt).
- `enabled = false` sperrt mit `service_disabled_on_purpose`. Ein absichtlich abgeschalteter
  dnsmasq (kleinster AP) bekommt also weder Vorschlag noch Ausführung.

Seit C2-I ist beides an Poll-Daten aus dem Router-Modell geprüft
(`tests/test_heal_c2i_live_facts.py`), nicht an echter Hardware.

### 18.6 Hardware-Abnahme vom 2026-12-06

**Belegt:**

- Ein dnsmasq-Neustart an einem Access Point über **denselben ubus-Aufruf**, den der
  Executor sendet. Rückgabe 0.
- Stopp und Start lagen in derselben Sekunde (unter 1 s), danach lief der Dienst stabil.
- Die Rechte kommen über den rpcd-Login (Fakt `session_access`, E2). `acl_granted=False` im
  Katalog heißt „nicht durch die ACL-Datei der Integration erlaubt“. Eine ACL-Änderung ist
  nicht nötig.

**Nicht belegt:**

- die Reaktion der Integration: Nachprüfung, Endzustand, Entitäten, Audit an der echten
  Instanz;
- ein Neustart am Gateway;
- ein Durchlauf über das Panel: Vorabprüfung, Freigabe, Ausführung.

**Folgen in C2-H:**

- Schätzung 5 s → 2 s.
- Neue DHCP-Pool-Prüfung.
- Das Nachprüffenster bleibt. 600 s Settle decken bei jeder Pollrate (60, 120 oder 300 s)
  mindestens zwei Polls ab, und 300 s Clear-Hold decken zwei Polls bei 60 s und 120 s ab.
  Grenze: Im SSH-Fallback (300 s) deckt der Clear-Hold nur einen Poll ab. Das wird bei der
  Abnahme beobachtet.

**Nachtrag: Abnahme über das Panel am 2026-12-22 (ap5, Build 1.59.13 mit offenem Riegel).**

- **Belegt:** Vorabprüfung, Freigabe und Ausführung über das Panel, ein Aufruf, Nachprüfung mit
  `verified_repaired_by_action`, Zustandswechsel im Logbuch.
- **Weiter nicht belegt:** die Entitäten, die Zeitreise, der Hinweis im Panel bei abgewiesener
  Vorabprüfung, ein Neustart am Gateway.
- **Nachgeholt am 2026-12-27, nicht an der echten Anlage:** Long-Lived-Token, Nicht-Admin und die
  Sperre `in_maintenance` im Modus „Freigabe“. Geprüft in einem echten Home Assistant (2026.2.3) mit
  zwei simulierten Routern und einer Kopie der Integration mit offenem Riegel. Die Rechte prüft
  dort derselbe Code von Home Assistant und Integration wie an der echten Anlage.
- Der Build ist seit dem 2026-12-27 zurückgebaut, der Riegel ist zu. Einzelheiten:
  `docs/plans/2026-12-21-pruefliste-1.59.10-abnahme.md`, „Nachtrag: Ergebnis Teil B“.

### 18.7 Audit

Alle Einträge haben das Modul `self_healing` mit dem Präfix `self_healing.`. Seit C2-H steht
es in `core_models.MODULE_EVENT_PREFIXES` (K1-4). Drücke laufen unter `self_healing_manual.`
(K1-7). Kein Eintrag enthält MAC, IP oder Hostname.

- Jeder Zustandswechsel wird festgehalten (K1). EXECUTING steht im Sicherheitsring.
- Eine abgelehnte Admin-Anfrage wird zu `self_healing.admin_step_refused`. Ausgenommen sind
  410 und 503.
- Neu in C2-H, jeweils Pflichttyp und nie dedupliziert:
  - `self_healing.admin_step_done` mit `data.code` `hold_released`, `fleet_hold_released`,
    `breaker_acknowledged` oder `stuck_released`;
  - `self_healing.approval_consumed_unused` (Ergebnis failure, WARNING; der Zähler bleibt);
  - `self_healing.approval_repeated` für ein wiederholtes `approve`.

### 18.8 Grenzen und bewusst offen

- **Kein Rollback.** Kommt dnsmasq nicht wieder, wird der Router gehalten. Den Handgriff macht
  der Nutzer: gespeicherte Konfiguration prüfen, dann `/etc/init.d/dnsmasq restart` oder eine
  Wiederherstellung über den Configuration Manager.
- **Kein sicherer Testweg für einen Vorschlag.** Ohne echten Ausfall von dnsmasq entsteht kein
  Kandidat. Es gibt keine Einspeisung eines Vorfalls im Produktivcode. Für die Abnahme siehe
  den Plan.
- **Am Gateway kein freigabefähiger Vorschlag (C2-I).** Wer den dnsmasq eines Routers mit
  aktivem DHCP-Pool nutzt, lässt sich aus den vorhandenen Daten nicht ableiten. Der Fakt bleibt
  unbekannt und sperrt (Entscheidung des Masters).
- **Ohne gemessene Außenwelt kein Vorschlag (C2-I).** Laufen keine periodischen HA-Runden
  der Netzwerkdiagnose mit einem bestätigten Internet-Ziel, bleibt die Ursache „unbekannt“ und
  es gibt nur eine Empfehlung (18.9).
- **Die 24-h-Sperre `drift_in_service_area` greift im Betrieb nie.** Die Engine baut den
  Config-Link ohne gelesenen Vergleich (`diff_not_read`). Das braucht einen eigenen Faktenweg
  über den Configuration Manager und ist ein eigenes Paket (TODO).
- **Gespeichertes APPROVAL bei geschlossenem Riegel** lässt sich nicht auf Observe
  zurückstellen. Dafür wäre eine schreibende Route trotz Riegel nötig. Keine ausgelieferte
  Installation hat diesen Zustand.
- **Die zeitlich begrenzte Flottenpause** hat keinen Admin-Schritt. Sie endet von selbst über
  die Sicherheitsuhr.
- **Ein Neustart am Gateway** ist nicht an echter Hardware geprüft (18.6). Nachprüfung,
  Endzustand, Logbuch und Panel-Durchlauf sind seit dem 2026-12-22 an einem AP belegt.

### 18.9 Fakten im Betrieb (C2-I)

Bis C2-H konnte Playbook A im Betrieb nie einen Neustart vorschlagen: Die Engine las keine
Diagnosekette, kein WAN und ließ `temporal_only` offen. `dns_cause_outside` blieb damit
unbekannt. C2-I füllt diese Belege aus Daten, die ohnehin da sind. **Kein neuer ubus- oder
SSH-Aufruf.**

| Beleg | Quelle | Unbekannt, wenn |
|---|---|---|
| `chain` (Stufen `router`, `gateway`, `wan`, `internet`, nur IPv4) | `NetDiagnostics.heal_chain`: passive Router-Kette aus dem Poll plus der frische Befund der HA-Runden. Ist eine Stufe doppelt bekannt, gilt der schlechtere Zustand | Diagnose aus, Router unbekannt, Poll veraltet oder gescheitert, keine frische HA-Runde |
| `wan_up` | `wan_status.connected` aus dem Poll | Poll nicht frisch, Router ohne WAN (`wan_found` nicht True) |
| `temporal_only = False` | Wurzelvorfall `system_service_restart` für dnsmasq (`OBSERVED_RESTART_SERVICES`), mit mindestens einer eigenen Quellfamilie außer `correlation` | in jedem anderen Fall, auch bei anderen Diensten |

Die Kette ist leer, solange der Router selbst keinen frischen passiven Befund hat: Eine
HA-Messung sagt ohne eigene Kette nichts über die Außenwelt dieses Routers. Die HA-Messung zählt
für Self-Healing höchstens `HEAL_HA_MAX_AGE_SECONDS` = 900 s (drei Standard-Runden), enger als die
Stunde der Anzeige. Bei einem längeren Intervall entsteht kein Kandidat.

Direkt vor dem Router-Aufruf entscheidet die Engine den Kandidaten noch einmal auf den aktuellen
Belegen (`_still_proposed_now`). Dabei zählt nicht nur dieselbe Aktion mit denselben Parametern,
sondern auch das Ergebnis der Entscheidung: Es muss weiter `requires_approval` sein. Ist die
Ursache seit der Freigabe nach außen gewandert, fehlt der Kandidat oder sagt die Richtlinie jetzt
`insufficient_evidence` oder `not_safe` (z. B. weil ein Nachbar das Ziel inzwischen belegt als
DNS nutzt oder seine Lage nicht mehr lesbar ist), bricht sie mit `last_preflight_blocked` ab
(Review des Fixes in 18.10, P1-1).

**Was ein Kandidat im Betrieb voraussetzt:**

1. dnsmasq ist `enabled` und meldet `running=false` (procd hat nach einer Neustart-Schleife
   aufgegeben). Ein mit `/etc/init.d/dnsmasq stop` gestoppter Dienst wird bewusst nicht
   erkannt.
2. Network Intelligence hat den Vorfall nach der Settle-Zeit angekündigt.
3. Die Netzwerkdiagnose ist an, periodische HA-Runden laufen, und ein bestätigtes Ziel im
   Internet antwortet. Keine Stufe `gateway`, `wan` oder `internet` ist `failed` oder
   `degraded`, und das WAN ist nicht aus.

„WAN an“ allein ist keine Messung. Ein Access Point ohne WAN bekommt den Kandidaten, wenn die
HA-Runde das Internet gesund misst.

**Grenze:** Die HA-Messung gilt für jeden Router mit eigener Kette, auch für ein Gateway mit
eigenem Anschluss, über das HA gar nicht ins Internet geht. Ist dort das WAN-Interface „up“, der
Anbieter aber gestört, sieht C2-I das nicht. Eine Zuordnung über die Topologie fehlt noch.

**Wann die Richtlinie zustimmt (Erweiterung C2-I, 2026-12-06).** Ohne diese Erweiterung
entschied die Richtlinie für jeden Kandidaten `insufficient_evidence` (`context_missing`,
`hypothesis_single_source`, Score 10). Drei Entscheidungen schließen die Lücke; die Schwelle 60
und alle übrigen Regeln bleiben:

| Punkt | Regel | Quelle |
|---|---|---|
| Ursache | `PolicyDecider.decision_input` setzt Ursache und Status auf `confirmed`, wenn `_procd_cause` gilt: `service.restart` eines Dienstes aus `OBSERVED_RESTART_SERVICES`, der frische Poll sagt `enabled` und nicht `running` (`HealFacts.service_fault`), Wurzelvorfall, nicht nur zeitlich, Ursache auf dem Router, direkter Fakt zum Ziel, mindestens eine Quellfamilie. Nennt NI selbst eine Ursache, bleibt deren. Score dann 40 + 10 + 5 + 30 − 20 = 65 | Nutzer: „Ja“ auf die Frage, ob die Meldung des Routers als bestätigte Ursache gelten darf |
| `service_config_unapplied` | Unbekannt zählt nicht als fehlend (`heal_policy.CONFIRMED_AT_APPROVAL`, nur für `service.restart`). Der Mensch muss beim Freigeben „Die gespeicherte Konfiguration ist die laufende“ ankreuzen; ohne Häkchen verweigert `async_approve` mit `config_not_acknowledged`. Ein belegtes „ja, unangewendet“ macht das Risiko weiter HIGH, die Vorabprüfung sperrt mit `saved_config_not_running` | Master |
| `service_dependant_clients` | Nur wenn `service_dependant_routers` als 0 hergeleitet ist (dieselbe strenge Herleitung: frischer Poll, Pools sicher 0 bei gelesener DHCP-Konfiguration, kein anderer Router verteilt diese Adresse als DHCP-DNS-Option; Nachbarn, die der Admin nach 18.10 bestätigt, zählen dabei als „nutzt nicht“, die Bestätigung deckt auch ihre Clients) und der Fakt aus den eigenen Leases nicht bekannt ist, gilt er als 0. Sonst bleibt er unbekannt und sperrt. **Grenze:** Ein Client mit dieser Adresse fest als DNS eingetragen ist unsichtbar; bei 0 Clients sagt das der Freigabe-Dialog in der Zeile „Nicht sichtbar“ | Master, auf Grundlage der Nutzer-Entscheidung „Ja, auch ohne Pool“ |
| `service_dependant_routers` | `_dns_dependant_routers` leitet nur „0“ ab: frischer Poll mit `dhcp_pools_active` = 0, die eigene Adresse ist eine IP, und jeder andere Router-Eintrag hat einen frischen Poll (höchstens `DNS_DEPENDANTS_POLL_MAX_AGE_S` = 600 s) mit gelesener DHCP-Konfiguration, dessen Resolver (`wan_status.diag_facts.dns_servers`) und verteilte DNS-Server (`dhcp_dns_servers`) lesbar sind und diese Adresse nicht enthalten. Ein geladener Eintrag ohne Laufzeitdaten oder mit kurzer Poll-Lücke (unter `NEIGHBOUR_UNREACHABLE_AFTER_S` = 30 min), ein Eintrag in einem Übergangszustand oder eine nicht lesbare Adresse macht den Fakt unbekannt. Ein Eintrag, von dem HA dauerhaft keine Daten hat (deaktiviert oder nicht geladen), und ein geladener, seit 30 Minuten nicht erreichbarer Eintrag mit lesbaren, sauberen letzten Daten sperren seit dem Fix in 18.10 nicht mehr hart, sondern werden im Freigabe-Dialog einzeln bestätigt. Übersprungen werden nur Switch-Einträge (kein Router) und in HA ignorierte Erkennungen (nicht verwaltet, wie jeder Router außerhalb von HA). Sonst bleibt der Fakt unbekannt und sperrt, auch wenn ein Router diesen nachweislich nutzt | Master |

Die übrigen Kontext-Fakten kommen wie bisher aus dem Betrieb, `dependants` (Router hinter
diesem) aus der Topologie von Network Intelligence. Fehlt der Router dort, sperrt auch das.

**Ergebnis:** Ein Access Point ohne DHCP-Pool, den kein anderer Router als DNS nutzt, bekommt
bei einem procd-gemeldeten dnsmasq-Ausfall einen Vorschlag mit `requires_approval`. Im Modus
Beobachten bleibt er ein Vorschlag; im Modus Freigabe erscheint er im Panel. Ausgeführt wird
er nur bei offenem Riegel (`WRITE_PATH_RELEASED`, heute `False`). Am Gateway mit Pool bleibt
`service_dependant_routers` unbekannt, die Richtlinie sagt `insufficient_evidence`.

**Grenzen der Herleitung** (aus dem Review, bewusst so gelassen, weil sie keinen neuen
Router-Aufruf brauchen dürfen):

- Verglichen wird nur die Adresse, über die Home Assistant den Router erreicht. Eine zweite
  Adresse dieses Routers als DNS eines anderen sieht die Herleitung nicht. In der Flotte sind die
  AP-Adressen statisch und die Router nutzen das Gateway als DNS.
- Router, die nicht in Home Assistant eingetragen sind, sieht die Herleitung nicht.
- Was ein Nachbar verteilt oder wohin er weiterleitet, liest `dhcp_health.parse_dns_dependency`
  aus derselben `uci get dhcp`-Abfrage, die der Poll schon macht (kein neuer Aufruf): die
  DNS-Option jeder Sektion (`dhcp`, `tag`, `mac`, `vendorclass` …, auch mehrere Optionen in einem
  Text wie `'3,… 6,…'`), die odhcpd-Liste `dns` der `dhcp`-Sektionen und die `server`- und
  `local`-Regeln der dnsmasq-Sektionen. Ohne Kürzung. Als unbekannt gilt der Nachbar, wenn ein
  Wert nicht lesbar ist (auch ein Optionsfeld, das weder Zahl noch `option:`/`option6:` ist),
  wenn eine `serversfile`, ein `rev_server`, ein odhcpd-`dnr` oder eine andere als die übliche
  `resolvfile` gesetzt ist oder wenn die
  Antwort keine dnsmasq-Sektion enthält. **Nicht gelesen** werden `confdir` und
  `/etc/dnsmasq.conf` (gehören nicht zu `uci get dhcp`): Eine Weiterleitung, die nur dort steht,
  sieht die Herleitung nicht. Zeigt ein Nachbar 8 oder mehr eigene Resolver (Grenze
  `DIAG_MAX_DNS_SERVERS`, die Liste kann gekürzt sein), gilt er ebenfalls als unbekannt.
- `service_dependant_clients` am AP verlangt zusätzlich, dass dort kein odhcpd als RA- oder
  DHCPv6-Server läuft (`ra`/`dhcpv6` = `server` oder `hybrid`, ebenso odhcpd als
  DHCPv4-Server per `dhcpv4`): Dann kündigt der AP sich selbst
  als DNS für die Clients an. Das odhcpd-Verhalten ist aus der Doku, nicht an Hardware geprüft.
- Die DHCP-Konfiguration eines APs ohne Pool liest der Poll etwa einmal pro Stunde
  (`DHCP_CONFIG_RETRY_CYCLES` = 60 Polls). Ein Pool, der in dieser Stunde am AP eingeschaltet
  wurde, ist noch nicht bekannt. Scheitert ein späteres Lesen, ist die DNS-Abhängigkeit bis zum
  nächsten erfolgreichen Lesen unbekannt und sperrt. Die Pool-Zählung behält bei einem
  allgemeinen Fehler den letzten Stand, bis zwei Lesungen hintereinander ausgefallen sind; danach
  ist sie unbekannt, ebenso wenn das Lesen nicht mehr erlaubt ist.
- `enabled` eines Dienstes stammt aus `rc list`, das normal höchstens alle 6 h gelesen wird
  (`RC_LIST_REFRESH_INTERVAL`; Schalten über HA leert den Zwischenspeicher). Ausnahme: Steht dnsmasq,
  obwohl es als eingeschaltet bekannt ist, liest der Poll sofort neu und danach alle 30 Minuten
  (`RC_LIST_DOWN_REFRESH_INTERVAL`). Gelingt das nicht, ist `enabled` unbekannt und es gibt keine
  procd-Ursache. Wird dnsmasq per SSH abgeschaltet, während es schon steht, gilt es noch bis zu
  30 Minuten als „eingeschaltet“. Freigeben muss in jedem Fall ein Mensch.

Die procd-Ursache gilt nur mit dem eigenen `MemoryFactsProvider` der Engine, nie mit einem von
außen gegebenen Faktenlieferanten. Steht wegen einer gespeicherten, ungeprüften Änderung
`drift_in_service_area` im Befund, setzt die Engine `service_config_unapplied` auf `True`
(nicht sicher), nicht auf unbekannt.

**Geprüft:** `tests/test_heal_c2i_live_facts.py` geht vom Router-Modell über echte Network
Intelligence, echte Netzwerkdiagnose, `MemoryFactsProvider` und `PolicyDecider` bis zum
Kandidaten `service.restart dnsmasq`, ohne von Hand gesetzte Fakten und ohne zusätzlichen
Router-Aufruf. Am Access Point endet er bei `requires_approval` und einem Datensatz im Zustand
„vorgeschlagen“; am Gateway mit Pool fehlt nur `service_dependant_routers`. Gegen-Tests: ein
bewusst gestopptes dnsmasq erzeugt nichts, ein abgeschaltetes sperrt (auch am AP), ein Nachbar,
der den AP als DNS nutzt oder verteilt oder dessen Poll veraltet ist, sperrt, eine belegte
unangewendete Konfiguration sperrt. Das fehlende Häkchen prüft
`tests/test_heal_c2_verify_flow.py::test_d_the_approval_needs_the_config_confirmation`. An
echter Hardware ist das nicht geprüft.

### 18.10 Abgeschaltete Router-Einträge (Fix nach C2-I)

**Problem.** Nach dem Review von C2-I (P0-1) machte jeder deaktivierte Router-Eintrag
`service_dependant_routers` aller anderen Router unbekannt. Ein einziger Router, der dauerhaft
abgeschaltet ist, legte Self-Healing damit für die ganze Flotte lahm. Der Grund für P0-1 bleibt
richtig: Von einem abgeschalteten Eintrag weiß HA nichts. Der Router kann trotzdem laufen und
das Ziel als DNS nutzen oder verteilen.

**Lösung.** Ein Nachbar, von dem HA keine Daten hat, bleibt unbekannt. Er sperrt aber nicht
mehr hart, sondern wird wie die unbekannte gespeicherte Konfiguration behandelt: nur auf dem
Freigabeweg, mit einem eigenen Pflicht-Häkchen je Router, das ihn beim Namen nennt.

| Teil | Regel |
|---|---|
| Wer zählt | Eine Stelle entscheidet: `heal_engine.classified_neighbours` teilt jeden Nachbarn über `neighbour_kind` ein (bestätigen, frei, sperrt). Fakt, Herleitung, Freigabe und Route lesen dieselbe Einteilung. **Zu bestätigen** sind (1) `is_unconfirmed_neighbour`: Eintrag deaktiviert (`disabled_by` gesetzt) oder im Zustand `NOT_LOADED`, `SETUP_ERROR`, `SETUP_RETRY` oder `MIGRATION_ERROR` (`CONFIRMABLE_ENTRY_STATES`), und (2) ein `LOADED`-Eintrag ohne erfolgreichen Poll seit mindestens `NEIGHBOUR_UNREACHABLE_AFTER_S` = 1800 s (30 min, gemessen von `data.last_seen` bis zur Wall-Zeit, aber nie unter der Höchstmarke der Sicherheitsuhr `SafetyClock.high`, siehe „Uhr zurückgestellt“), dessen letzte Daten in `coordinator.data` noch lesbar sind (dieselbe Lese-Logik wie für frische Nachbarn) und die Adresse des Ziels nicht nennen. Switch-Einträge und ignorierte Erkennungen zählen wie bisher nicht |
| Was weiter hart sperrt | ein Eintrag im Zustand `SETUP_IN_PROGRESS`, `UNLOAD_IN_PROGRESS`, `FAILED_UNLOAD` oder einem unbekannten Zustand (kein dauerhafter Befund); ein **geladener** Nachbar mit einer Poll-Lücke unter 30 Minuten (vorübergehend: abwarten) oder ohne lesbare letzte Daten; jeder Nachbar, dessen Daten – frisch oder die letzten bekannten – zeigen, dass er die Adresse nutzt, verteilt oder dorthin weiterleitet; eine nicht lesbare Eintragsliste; mehr als `NEIGHBOURS_MAX` = 16 zu bestätigende Einträge |
| Fakt | `PreflightFacts.dns_neighbours_unconfirmed`: die sortierten Nachbar-Kennungen (`heal_preflight.neighbour_token`: „n“ und 16 Hex-Zeichen eines sha256 über die Entry-ID; nie Entry-ID, Adresse oder Name). Die Herleitung zählt einen solchen Nachbarn nur, wenn dieser Fakt ihn nennt |
| Herleitung | `_dns_dependant_routers` liefert (0, n): 0 abhängige Router, n zu bestätigen. Die Kontext-Fakten heißen `service_dependant_routers` = 0 und `service_neighbours_unconfirmed` = n |
| Richtlinie | `service_neighbours_unconfirmed` > 0 hebt einen Dienst-Neustart auf mindestens MEDIUM, Grund `service_neighbours_unconfirmed`. `service.restart` ist ohnehin MEDIUM, Auto-Heal ist höchstens LOW: Ohne Mensch läuft nichts |
| Fingerabdruck | Eine leere Menge bleibt draußen (`_fingerprint_view`), damit bleiben ältere Fingerabdrücke gleich. Eine nicht leere Menge geht sortiert ein, eine unbekannte mit eigener Markierung (`null`). Ändert sich die Menge zwischen Vorabprüfung und Aufruf, bricht die letzte Vorabprüfung in der Regel schon mit `binding_changed` ab |
| Freigabe | `async_approve(…, neighbours_confirmed=…)` gibt einen Neustart eines beobachteten DNS-Dienstes nur frei, wenn die bestätigten Kennungen **genau** die Menge der zu bestätigenden Nachbarn in diesem Moment sind. Sonst `neighbours_not_acknowledged`, nicht lesbar `neighbours_unknown`. Grund im Verlauf: `approved_neighbours_acknowledged` (ohne Nachbarn wie bisher `approved_config_acknowledged`) |
| Bindung an die bestätigte Menge | Die bestätigte Menge steht am Eintrag: `Approval.neighbours_confirmed` (nur Kennungen, sortiert; im Speicher nur geschrieben, wenn nicht leer – ein Eintrag ohne das Feld hat keine bestätigten Nachbarn). Ausgeführt wird nur, wenn (1) die letzte Vorabprüfung die Menge kennt und sie **genau** der bestätigten entspricht und (2) die Prüfung unmittelbar vor dem Aufruf (`_call_gate`, nichts dazwischen abgewartet) live dieselbe Menge findet. Sonst Abbruch mit `neighbours_changed` (vor dem Aufruf; am Gate als `call_not_sent_neighbours_changed`). Unbekannt zählt als ungleich. Damit läuft kein Neustart über einen Router, den der Admin nicht abgehakt hat, auch wenn er zwischen Vorabprüfung und Freigabe kurz wieder da war |
| Routen | `GET …/actions/{id}` liefert `neighbours_to_confirm`: `[{"token", "name"}]` (`name` nur als Anzeigename nach denselben Regeln wie der Router-Name, nie eine Adresse; sonst `null`) oder `null`, wenn nicht lesbar. `POST …/approve` nimmt optional `neighbours_confirmed` (Liste von Kennungen, jede einmal, höchstens 16) |
| Name | Dieselben Quellen wie der Router-Name im Tab, beste zuerst: Name, den der Nutzer dem Gerät gab, Gerätename, Titel des Eintrags – jeweils durch `_plain_name` (keine Adresse, kein Hostname mit Punkt, keine reine Kennung). Tragen mehrere Router der Liste denselben Namen, hängt die Route den Anfang ihrer Kennung an („AP (n1a2b3)“, länger, falls nötig; höchstens 64 Zeichen) |
| Dialog | Je Router ein Häkchen: „Router „X“ ist abgeschaltet oder nutzt die Adresse dieses Routers weder selbst als DNS noch verteilt er sie an seine Geräte.“ Der Knopf ist erst frei, wenn alle Häkchen gesetzt sind |
| Prüfung beim Aufruf | `_still_proposed_now` verlangt zusätzlich, dass die neue Entscheidung `requires_approval` ist (18.9). Ein Nachbar, der seit der Freigabe belegt dahinter hängt oder dessen Lage unlesbar wurde, stoppt den Aufruf so auch dann, wenn der Fingerabdruck gleich blieb |
| Harte Sperre am Gate | `_call_gate` liest unmittelbar vor dem Aufruf (nichts dazwischen abgewartet) die Einteilung `classified_neighbours` erneut (`_neighbour_gate`). Sperrt dort irgendein Nachbar (frischer Poll nennt das Ziel, Übergangszustand, geladen ohne Daten, kurze Lücke …), endet der Datensatz als FAILED `call_not_sent_neighbour_blocks`, auch wenn die zu bestätigende Menge gleich blieb. Ist die Einteilung nicht lesbar oder die Menge eine andere, `call_not_sent_neighbours_changed` |
| Uhr zurückgestellt | Die Poll-Alter der Nachbarn misst `classified_neighbours` gegen `max(Wall-Zeit, SafetyClock.high)` (`_neighbour_now`), so wie das Alter des eigenen Polls über `wall_clock_lag_s` an derselben, nie gesenkten Marke gemessen wird. Wird die Uhr des HA-Hosts zurückgestellt, wirkt ein seit 40 Minuten stummer Nachbar damit nicht wie 5 Minuten alt (sonst wäre er „frei“, ohne Häkchen). Ohne laufende Engine oder ohne Marke ist kein geladener Nachbar frei oder bestätigbar (er sperrt) |

**Abweichung vom Vorschlag des Masters.** Der Vorschlag nannte als harte Sperre ein belegtes
„hängt hinter dem Ziel“, z. B. aus der letzten bekannten Topologie. Eine solche Erinnerung gibt es
nicht: Network Intelligence vergisst die Uplinks eines Eintrags, sobald er entladen wird
(`net_engine`, `_uplinks.pop`), und speichert sie nicht über einen Neustart. Für einen Router, der
seit Wochen aus ist, liegt also nichts vor. Hart sperrt deshalb nur, was die Daten der geladenen
Router zeigen (oben). Der Text des Häkchens fragt nach der DNS-Nutzung, nicht nach der Lage im
Netz, weil nur die für den dnsmasq-Neustart zählt. Außerdem gilt die Bestätigung nur für Einträge
ohne Daten und für geladene Router, die seit mindestens 30 Minuten nicht erreichbar sind und deren
letzte Daten sauber sind (Review P1-2, damit ein dauerhaft ausgefallener, aber geladener Router
nicht ohne Zeitgrenze die Flotte sperrt); ein geladener Router mit kurzer Poll-Lücke sperrt weiter,
statt bestätigt zu werden.

**Grenzen.** Die Bestätigung verlässt sich auf das Wissen des Admins. Ein abgeschalteter
Router, der doch läuft und das Ziel als DNS nutzt, verliert für die Dauer des Neustarts (wenige
Sekunden) die Namensauflösung. Bei einem nicht erreichbaren, geladenen Router zeigen die letzten
Daten den Stand von vor mindestens 30 Minuten; eine Änderung danach sieht die Herleitung nicht.
Die Schwelle misst gegen die Höchstmarke der Sicherheitsuhr: Springt die Uhr vor, kann ein Router
früher als „nicht erreichbar“ gelten, und nach einer Rückstellung gilt ein frisch gepollter Nachbar
bis zum Aufholen der Marke als älter – er wird dann nur zur Bestätigung angeboten oder sperrt, nie
automatisch übergangen. Eine „letzte bekannte Topologie“ je Eintrag wird bewusst nicht gespeichert:
Eine harte Sperre daraus würde die Flotte wieder wegen eines Routers sperren, der für immer weg ist.

**Geprüft:** `tests/test_heal_disabled_neighbour.py`: Herleitung auf dem Live-Weg (deaktiviert,
`setup_retry`, `not_loaded`, `setup_error`, `migration_error` werden bestätigt; Übergangszustände,
ein geladener Nachbar mit kurzer Lücke oder unlesbaren letzten Daten, ein nicht gelisteter und ein
Nachbar, der die Adresse nutzt – auch in seinen letzten Daten –, sperren weiter; ein seit 30
Minuten nicht erreichbarer mit sauberen Daten wird bestätigt, Fakt, Kennungen, Namen und Route
gleich), Fingerabdruck (leer, gesetzt, unbekannt), Richtlinie, Freigabe in der Engine (genau die
Menge, gespeicherte Menge, „B wieder an, nur A bestätigt, B wieder aus“ bricht mit
`neighbours_changed` ab, unbekannte Menge bricht ab, Gate vergleicht live und sperrt bei einem
Nachbarn, der kurz vor dem Aufruf auf „sperrt“ wechselt), zurückgestellte Uhr (ein stummer
Nachbar wird nie „frei“), Namen aus der
Geräteverwaltung und eindeutige Namen, beide Routen. `tests/test_heal_c2i_live_facts.py` prüft,
dass ein nicht mehr freigabefähiger Kandidat (Gateway mit unbekannten Abhängigen) beim Aufruf
nicht zählt. An echter Hardware ist das nicht geprüft.

### 18.11 Fakten vorab sehen (Route `facts`, Diagnose-Block)

Ob ein Router in der Topologie von Network Intelligence steht und welche Fakten Self-Healing für
einen dnsmasq-Neustart daraus ableitet, lässt sich vor einem Vorfall prüfen. **Kein
Router-Aufruf**, kein Datensatz, keine Änderung.

**Route** `GET /api/openwrt_router/enterprise/selfhealing/v1/facts` (View
`SelfHealingFactsView`, Name `api:openwrt_router:enterprise:selfhealing:v1:facts`, Inhalt aus
`heal_preview.facts_preview`). Nur Admins (403 für alle anderen, auch bei offenem Panel; 401
ohne Anmeldung; 410 `integration_not_loaded`, solange die Panel-Ansicht aus ist, weil der letzte
Eintrag entladen wurde; 503 ohne laufende Engine). Abfrage nur `router_id` (optional; unbekannt → 404
`unknown_router`). Antwort:

- `action`: `{"type": "service.restart", "service": "dnsmasq"}`.
- `topology`: `loaded`; bei geladener NI dazu `routers`, `routers_without_place`, `gateways`,
  `routers_without_id`.
- `fleet`: `ni_fleet_maintenance` (Flottenwartung von NI, `"unknown"` ohne NI),
  `self_healing_fleet_paused`.
- `routers[]`: `router_id`, `name` (dieselben Filter wie der Tab, nie eine Adresse),
  `topology` (`known_to_ni`, `in_topology`, `role` gateway/child, `parent` als
  `{router_id, name}`, `edge` observed/inferred/remembered, `depth`, `behind`; `null` ohne
  geladene NI), `facts` und `preflight_blocking` (`check:reason` der Vorabprüfung für
  `service.restart dnsmasq`, Codes).
- `facts`: `dependants`, `upstream_hops`, `related_repairs`, `uplink_incidents`,
  `degraded_dependants`, `ni_maintenance` (Router- oder Flottenwartung), `component_windows`,
  `held`, `fleet_paused`, `service_dependant_routers`, `service_neighbours_unconfirmed`,
  `service_dependant_clients`, `management_path_available`. Jeder Eintrag ist `{"value": …, "reason": null}` oder
  `{"value": "unknown", "reason": <Code>}`; `management_path_available` trägt den Status der
  Prüfung (`pass`/`fail`/`unknown`) und ihren Grund.

Gründe für ein unbekanntes `service_dependant_routers` (`heal_engine._dns_dependants`, eine
Herleitung je Router über `heal_engine.service_dependants`):
`dhcp_pools_unknown`, `dhcp_pool_active`, `poll_not_fresh`, `own_address_unknown`,
`neighbours_unreadable`, `neighbour_blocks` (ein Nachbar sperrt hart, siehe 18.10),
`neighbour_not_listed` (ein zu bestätigender Nachbar fehlt im Fakt `dns_neighbours_unconfirmed`)
oder `source_error`. `service_neighbours_unconfirmed` zeigt, wie viele Router ohne Daten der Admin
bei der Freigabe einzeln bestätigen müsste (18.10).

**Grenzen der Vorschau.**

- Die Vorschau wendet weder die Konfig-Überschreibungen der Engine an
  (`heal_config_link.ConfigLink.preflight_overrides`: `backups`, `service_config_unapplied`) noch
  den Kontext eines Befunds (`drift_in_service_area`, Fakten des Playbooks). `preflight_blocking`
  kann deshalb von der Vorabprüfung der Engine zu einem echten Vorfall abweichen; maßgeblich
  bleibt die Engine.
- Ein Router ohne Platz im Baum (`routers_without_place`) zählt bei keinem Elternteil als
  Abhängiger. `dependants` seines echten Elternteils und aller Router darüber wäre dann zu
  niedrig. Seit 18.12 gilt die Zahl in diesem Fall nur als **Mindestwert**: Ein solcher Router
  muss vor der Freigabe beim Namen bestätigt werden. Unbekannt sind nur die Abhängigen des
  Routers ohne Platz selbst.

**Diagnose-Download** jedes Routers: Block `intelligence.topology` (ohne Kennungen, siehe
[network-intelligence.md](network-intelligence.md#privacy)): je Router `index`,
`this_router`, `in_topology`, `role`, `parent` (Index), `edge`, `depth`, `behind`, dazu
`routers_without_place` und `gateways`.

**Geprüft:** `tests/test_ni_topology_switch_behind_ap.py` mit dem Modell
`tests/fleet_switch_behind_ap_case.py` (sieben Router, ein Managed Switch verdeckt das LLDP des
Gateways): Baum, Diagnose-Block, Route (Admin, Nicht-Admin, keine Adresse, kein Router-Aufruf)
und der Weg eines APs hinter einer abgeleiteten Kante bis `requires_approval` und einer
Vorabprüfung, die nur noch die fehlende Freigabe sperrt.

**Nachtrag (Fix nach 1.59.5):** Am echten Netz stand mit 1.59.5 nur das Gateway im Baum. Ursache: der
Listener von Network Intelligence las die Router-Adresse nur aus einem `dict`, die Daten eines
Config-Eintrags sind aber ein `MappingProxyType`; ohne Adresse nennt weder eine Trunk-Map noch
eine LLDP-Management-IP einen Router (die Board-MACs sind leer). Geprüft mit
`tests/test_ni_topology_real_net.py` und dem Modell `tests/fleet_real_net_case.py` (aus den
gelesenen Rohdaten der Flotte, Werte erfunden): Weg über den echten Listener, Baum, `ap3`
bis `requires_approval` und die facts-Route.

### 18.12 Zahl der Router dahinter: gesichert oder Mindestwert

**Problem.** `dependants` zählt die Router, die der Baum von Network Intelligence hinter dem
Ziel einhängt. Ein Router ohne Platz im Baum oder ein Router, der nur abgeleitet (ARP + FDB,
nicht per LLDP beobachtet) eingehängt ist, kann in Wirklichkeit tiefer hängen, also auch
hinter dem Ziel. Am echten Netz traf das bis 1.59.6 ap4 und ap5 (nur abgeleitet) und ap6 (Mesh,
ohne Platz); seit dem Fix nach 1.59.6 nur noch ap4 (abgeleitet) und ap6 (beobachtet per Mesh, aber hinter
ap4). Ohne Regel wäre die Zahl zu niedrig gewesen, ohne dass es jemand merkt.

**Regel (Entscheidung des Masters nach 1.59.5).**

| Teil | Regel |
|---|---|
| Gesichert | Jeder andere Router der Flotte (alle Router-Einträge außer Switch-Einträgen und ignorierten Erkennungen, `heal_engine.neighbour_entry_ids`) steht entweder im Teilbaum des Ziels (zählt mit) oder hängt nachweislich außerhalb: sein ganzer Weg nach oben bis zum Gateway an der Wurzel des Ziels oder bis zu einem beobachteten Vorfahren des Ziels besteht aus beobachteten Kanten, oder er ist selbst dieses Gateway bzw. so ein Vorfahr (`net_rules.Topology.unsure_of`). Jedes andere Gateway gilt als unsicher: Ein Gateway bekommt nie einen Elternteil, ein kaskadierter Router mit einmal gesehenem WAN könnte also hinter dem Ziel hängen |
| Mindestwert | Jeder andere Router ohne Platz oder mit einer abgeleiteten Kante auf seinem Weg nach oben könnte hinter dem Ziel hängen. Dann ist `dependants` nur ein Mindestwert |
| Fakt | `PreflightFacts.dependants_unconfirmed`: die sortierten Kennungen dieser Router (`neighbour_token`, wie in 18.10). Unbekannt (`placement_unknown`), wenn die Eintragsliste nicht lesbar ist oder der Router selbst keinen Platz hat. Der Fingerabdruck nimmt eine nicht leere oder unbekannte Menge auf, eine leere bleibt draußen (ältere Fingerabdrücke bleiben gleich) |
| Kontext | `RiskContext.dependants_unconfirmed` = Anzahl. Ist die Menge unbekannt, ist auch `dependants` unbekannt (`context_missing`, Risiko HIGH). Ein Mindestwert 0 gilt nie als „trägt keinen Router“ (`target_carries_dependants`, Funk- und Schnittstellenprüfung) |
| Richtlinie | Bei jeder Aktion, die `dependants` braucht, hebt `dependants_unconfirmed` > 0 das Risiko auf mindestens MEDIUM, Grund `dependants_lower_bound`. Keine Automatik, außer beim Neustart von dnsmasq (19.3) |
| Freigabe | Eine gemeinsame Liste „Router, deren Lage oder Zustand ich bestätige“ (`heal_engine.routers_to_confirm`): die Router aus 18.10 (Grund `dns`, nur beim Neustart eines beobachteten DNS-Dienstes) und die Router dieser Regel (Grund `placement`, bei jeder Aktion mit `dependants`). Ein Router mit beiden Gründen steht einmal da. Dieselbe Mechanik wie 18.10: Die Freigabe braucht genau diese Menge (`neighbours_not_acknowledged`), die Menge wird mit der Freigabe gespeichert, die letzte Vorabprüfung und das Gate direkt vor dem Aufruf vergleichen sie neu (`neighbours_changed`). Nicht lesbar: keine Freigabe (`neighbours_unknown`) und kein Aufruf |
| Ohne andere Router | Gibt es keinen anderen Router-Eintrag, ist nichts zu bestätigen (auch ohne Network Intelligence); die Zahl selbst braucht trotzdem den Baum |
| Sichtbar | Aktionsansicht: `neighbours_to_confirm` je Router mit `reasons` (`dns`, `placement`). Das Häkchen heißt „Router „X“ hängt nicht hinter diesem Router.“. Route `facts`: `dependants` (Zahl), `dependants_sure` (`true` gesichert, `false` Mindestwert) und `dependants_unconfirmed` (Kennung und Name je Router). Plan/Begründung: `impact.dependants_unconfirmed` und der Grund `dependants_lower_bound` |
| Bleibt | Ein beobachteter oder abgeleiteter Beleg „hängt hinter dem Ziel“ zählt wie bisher mit und sperrt nach den bestehenden Regeln |

**Am echten Netz (Modell `tests/fleet_real_net_case.py`, Stand nach 1.59.6).** Bei ap3 sind ap2
(beobachteter Vorfahr), das Gateway, ap5 und ap7 (beide beobachtet unter ap2) gesichert.
Abzuhaken sind ap4 (nur abgeleitet am Gateway) und ap6: ap6 hängt beobachtet per Mesh an ap4,
hinge ap4 aber hinter ap3, dann auch ap6. Bei ap2 sind es ebenfalls ap4 und ap6 (ap2 hängt selbst
nur abgeleitet am Gateway), beim Gateway keiner mehr (alle Router haben einen Platz). Bis 1.59.6
waren es bei ap3 und ap2 ap4, ap5 und ap6, beim Gateway ap6.

**Geprüft:** `tests/test_ni_topology_real_net.py` (Regel am Modell, ap3 bis
`requires_approval` mit Grund `dependants_lower_bound`, Häkchen ap4/ap6, Bindung und Gate,
facts-Route), `tests/test_heal_disabled_neighbour.py` (gemeinsame Liste mit 18.10),
`shNeighbours.test.mjs` (Gründe, Häkchentext).

### 18.13 Vorfälle an Routern der Zuleitung (Fix nach der Abnahme vom 2026-12-07)

**Anlass.** Im zweiten Abnahmelauf kam der dnsmasq-Neustart an ap3 nie bis zur Freigabe: Etwa
fünf Sekunden vor der ersten Vorabprüfung öffnete Network Intelligence an ap2 wieder
`wifi_weak_clients` (Schwere info), und `no_critical_state` sperrte mit `incident_on_uplink`.
Solche Hinweise entstehen im echten Netz ständig neu; Self-Healing hätte im Alltag fast nie
ausgeführt.

| Punkt | Regel |
|---|---|
| Was zählt | Aktive Vorfälle ohne `parent_id` an einem Router oberhalb des Ziels (`topology.chain`), wie bisher |
| Ignoriert | Eine Art aus `heal_preflight.UPLINK_INFO_IGNORABLE_TYPES` mit der Schwere genau `info`: `wifi_weak_clients`, `wifi_band_flapping`, `wifi_roam_flapping`, `wifi_no_ip`, `wifi_dhcp_after_connect`, `dhcp_conflict`, `dhcp_pool_full`, `system_clock_skew`. Sie betreffen die Clients des Routers, nicht den Weg zum Ziel |
| Sperrt immer | Die Verwaltungsstrecke (`UPLINK_PATH_INCIDENT_TYPES`), egal welche Schwere: Erreichbarkeit (`router_unreachable`, `lan_unreachable`, `lan_uplink_down`), Ports (`lan_port_*`, `lan_lldp_change`), WAN und Gateway (`wan_*`, `dns_server_changed`), Funk und Backhaul (`wifi_radio_change`, `wifi_channel_busy`, `wifi_mass_disconnect`, `wifi_reconnect_storm`, `wifi_auth_wave`, `wifi_auth_failures` mit `backhaul_auth_failed`) und der Zustand des Routers selbst (`system_reboot`, `system_cpu_high`, `system_ram_high`, `system_service_restart`, `system_conntrack_jump`) |
| Ein einzelnes Gerät (2026-12-29) | `wifi_reconnect_storm` zu **einem** Client (`scope` client, nicht critical) sperrt nicht, wenn der ganze Weg vom Ziel bis zum Gateway belegt am Kabel hängt: An jedem Schritt ist der Port am oberen Router ein Kabel-Port (`lan…`, `eth…`, `wan`), kein Schritt ist Mesh (`_wired_way_up`). Ein Handy mit schwachem Empfang sagt nichts über diesen Weg. Funkweg, Brücke oder unbekannter Port: sperrt wie bisher. Anlass: Ein Gerät am Gateway hielt die Automatik am 2026-12-29 über Stunden an |
| Sperrt weiter | Jede ignorierbare Art mit warning oder critical (von Network Intelligence hochgestuft oder in ihren Einstellungen höher gesetzt) |
| Unbekannt | Eine unbekannte Art, eine fehlende oder unbekannte Schwere sperrt (`uplink_incident_blocks`, fail-closed). Jede Art von Network Intelligence steht in genau einer der beiden Mengen; `tests/test_heal_info_uplink.py` schlägt bei einer neuen Art an |
| Sichtbar | Route `facts`: `uplink_incidents` (Zahl der sperrenden) und `uplink_incidents_ignored` (`art|rtr_…` je ignoriertem Vorfall und Router; nie Eintrags-ID, Adresse oder Name). Plan und gespeicherte Vorabprüfung: `no_critical_state` besteht mit dem Grund `uplink_info_ignored` statt `no_dangerous_state` |
| Fingerabdruck | `uplink_incidents_ignored` ist flüchtig (`VOLATILE_FACTS`): Kommende und gehende Hinweise machen eine Freigabe nicht ungültig. Was sperrt, bleibt über `uplink_incidents` gebunden; wird ein ignorierter Vorfall auf warning hochgestuft, steigt die Zahl, und die Freigabe passt nicht mehr |
| Router dahinter | Dieselbe Regel für `degraded_dependants`, mit der engeren Menge `DEPENDANT_INFO_IGNORABLE_TYPES` (`wifi_weak_clients`, `wifi_band_flapping`, `wifi_roam_flapping`, `system_clock_skew`): DHCP-Arten wie `wifi_no_ip` zählen hinter dem Ziel weiter, weil ein Neustart von dnsmasq/odhcpd am Ziel genau dort Clients ohne Adresse lassen kann. Ein Router hinter dem Ziel gilt nur als beeinträchtigt, wenn einer seiner Vorfälle zählt. Ignorierte stehen in `degraded_dependants_ignored` (flüchtig, Route `facts`). Die Nachprüfung (`heal_verify`, `dependants_degraded` vorher/nachher) zählt genauso |
| Unverändert | Sicherheitsfunde wie bisher; ein Fund ohne Router (etwa zu einem einzelnen Client) zählt weiter für jeden Router (TODO.md) |

**Sperrgrund im Eintrag.** Blockiert die erste Vorabprüfung, endet der Eintrag wie bisher mit
`cancelled`/`preflight_blocked`; jetzt stehen die Prüfungen mit Ergebnis und Grund im Feld
`preflight` des Eintrags (Route `…/actions/{id}`). Der Tab zeigt dann einen roten Hinweis
„Die Vorabprüfung hat blockiert …“ mit den Prüfungen, die nicht bestanden haben (ohne die bei der
ersten Prüfung immer fehlende Freigabe). Ein Grund mit Doppelpunkt (`capability_unavailable:…`)
hat im Eintrag keine Form; die Prüfung steht dann ohne Grund da. Ältere Einträge
ohne gespeicherte Prüfungen sagen, dass der Grund nicht gespeichert wurde.

**Tab nach „Vorabprüfung starten“.** Steht der Eintrag in `preflight`, lädt der Tab ihn alle 2 s
neu, höchstens 2 min lang, bis er auf die Freigabe wartet oder beendet ist. „Freigeben und
ausführen“ gibt es weiterhin nur bei `waiting_approval`; ein offener Dialog sperrt, sobald sich
der Eintrag ändert.

**Wartehinweis nach einem Neustart von Home Assistant.** Direkt nach dem Start ist
`service_dependant_routers` einige Minuten `unknown` (`dhcp_pools_unknown`, danach
`neighbour_blocks`), bis jeder Router seine DNS- und DHCP-Daten neu gelesen hat (im Lauf etwa
3–5 min). Vor einer Vorabprüfung abwarten.

**Geprüft:** `tests/test_heal_info_uplink.py` (Einordnung aller Arten, echter Fall
`wifi_weak_clients`/info an ap2 vor der Vorabprüfung an ap3, Gegenproben warning, Strecke mit
info, unbekannte Art und Schwere, Fingerabdruck, facts-Route, Router dahinter in Vorab- und
Nachprüfung), `tests/test_heal_c2_executor.py`
(Prüfungen im abgebrochenen Eintrag), `shLogic.test.mjs` (Nachladen, Hinweis).

### 18.14 Abgelehnte Vorabprüfung: Grund und Hinweis am Panel (1.59.10)

**Anlass.** Abnahme „Lauf 5“ (2026-12-08): Der erste Klick auf „Vorabprüfung starten“ etwa
fünf Minuten nach dem Neustart von Home Assistant bekam 409 `nothing_executable`, der zweite
eine Minute später ging durch. Am Panel war nichts zu sehen.

**Ursache (belegt).** Die Netzwerkdiagnose plant ihre periodische Runde mit
`first_delay=interval` (`diag_runtime`, 300 s); vorher ist `_ha_last` leer, und
`NetDiagnostics.heal_chain` liefert keine Stufe `internet`. Playbook A
(`heal_playbooks.dns_cause_outside`) braucht für „Ursache auf dem Router“ das Außen als gesund
gemessen (Upstream-DNS oder Stufe `internet`). Ohne Messung bleibt `cause_outside_router`
unbekannt, `_may_restart` schlägt nichts vor, `MemoryExecutionSource.candidate` liefert keinen
Kandidaten, und `async_request_preflight` lehnt mit `nothing_executable` ab. Im Panel ging die
Antwort nur in die unsichtbare Vorlese-Zeile (`.sh-live`).

| Punkt | Regel |
|---|---|
| Code der Ablehnung | `netdiag_not_measured`: Die Netzwerkdiagnose läuft, hat für den Router aber keine aktuelle Messung der Stufe `internet` (kurz nach dem Start, alte oder fehlende Messung). `netdiag_not_running`: Die Netzwerkdiagnose läuft nicht. Nur wenn Playbook A mit gesund gemessener Stufe `internet` einen Vorschlag hätte (Gegenprobe `heal_playbooks.dns_waits_for_internet`, gesammelt in `FactsSnapshot.waits_for_internet`; Review P1-1): Ein absichtlich abgeschalteter Dienst, ein anderes Playbook oder eine Störung, die die Messung nicht klärt, behalten `nothing_executable` (`heal_engine._netdiag_refusal`) |
| Antwort der Route | 409 `refused` mit `details.reason` = Code (wie die DHCP-Pool-Codes) |
| Plan | Der Code steht zusätzlich unter `blockers` (neben `insufficient_evidence_sources` und `nothing_executable`) |
| Prüfung | Unverändert. Der Code sagt nur, was fehlt; ohne Messung gibt es weiter keinen Kandidaten. Eine gemessene Störung außen (Internet fehlgeschlagen) bleibt beim allgemeinen `nothing_executable` |
| Frische | Der Grund kommt aus derselben Sammlung, mit der `candidate()` gerade abgelehnt hat (einmal gelesen), im Plan aus den Fakten seiner Entscheidung; es wird nicht zusätzlich gesammelt (P2-1). Die Messkette wird zur aktuellen Zeit der Engine gelesen: Eine inzwischen eingetroffene Messung zählt |
| Panel | Jede Ablehnung und jeder Fehler eines Schritts erscheint als sichtbarer Hinweis (Titel, Grund, was zu tun ist; schließbar), unter der Schaltfläche des angezeigten Eintrags, sonst oben im Tab. Die Schaltflächen bleiben bedienbar |
| Sprache | Deutsch; bei einem Home Assistant in einer anderen Sprache Englisch (`hass.locale.language`, nur dieser Hinweis). Ein Code ohne englischen Text wird mit dem Code genannt |
| Keine Antwort | Bei Zeitüberschreitung oder Netzfehler heißt der Hinweis „Ergebnis unklar“ (ob der Schritt lief, ist nicht bekannt) |
| Nicht gesendet | Eine Freigabe, deren Eintrag sich seit dem Öffnen des Dialogs geändert hat, wird nicht gesendet und meldet `not_sent_changed` |

**Geprüft:** `tests/test_heal_preflight_refusal_v15910.py` (Lauf 5 nachgestellt mit echtem
Router-Modell, Network Intelligence und Netzwerkdiagnose: abgelehnt mit
`netdiag_not_measured`, nach der ersten Messrunde ein Kandidat; Diagnose aus; gemessene
Störung außen; dnsmasq absichtlich abgeschaltet; Code genau einmal im Plan; Code bis zur 409
der Route), `tests/test_sh_panel_fixture_released_c2g.py`
(aufgezeichnete 409 der echten Route in `shFixtureReleased.json`), `shFlow.test.mjs` und
`shReleased.test.mjs` (Hinweis deutsch und englisch, Ort, Schaltfläche danach bedienbar).
Dev-Mock `?selfhealingmock=released-preflight` (mit `&shlang=en` englisch): Der erste Klick
wird abgelehnt, der zweite startet.

## 19. Eine Wahl für alle und die Automatik

Ziel: Laien und Administratoren bedienen dieselbe Funktion. Was sicher ist, soll von selbst
laufen, bei allem anderen wird gefragt. **Ausgeliefert ist das gesperrt,** außer für
einzelne Router im überwachten Test (19.2): Zu sehen sind die Wahl und ein Probelauf, repariert wird
nichts.

### 19.1 Die drei Stufen

| Wahl im Panel | Modus je Router | Was passiert |
|---|---|---|
| Nur zuschauen (Vorgabe) | `observe` | Störungen werden angezeigt |
| Vorher fragen | `approval` | Knopf „Prüfen und reparieren“, dann eine Frage mit Ja oder Nein |
| Sicheres automatisch reparieren | `auto_heal` | Der eine Fall aus 19.3 läuft ohne Rückfrage, alles andere wie „Vorher fragen“ |

„Einfach“ zeigt eine Wahl für alle geladenen Router. „Experte“ zeigt im Tab „Self-Healing“ dieselbe
Wahl, dazu die Stufe je Router, die Grenzen und den Probelauf mit Gründen. Sind Router verschieden
eingestellt, steht dort „Je Router verschieden“.

### 19.2 Zwei Riegel

- `heal_engine.WRITE_PATH_RELEASED = False` sperrt jeden Schreibweg (18.4).
- `heal_engine.AUTO_HEAL_RELEASED = False` sperrt zusätzlich die Automatik. Beides sind
  Code-Konstanten ohne Option; ein AST-Test hält den zweiten Riegel fest.
- **Ausnahme für einzelne Router:** `heal_engine.HEAL_TRIAL` nennt Router, deren Besitzer einem
  überwachten ersten Lauf zugestimmt hat, als SHA-256 der Eintrags-ID (sie ist zufällig und nennt
  niemanden). Nur für sie gelten beide Riegel als offen. Alle anderen Router lehnen jede Änderung mit
  `write_path_not_released` ab, auch wenn für sie schon eine andere Stufe gespeichert ist. Auch der
  Router auf der Liste bleibt auf „Nur zuschauen“, bis ein Administrator umstellt. „Eine Wahl für alle“
  gilt solange nur für die Router auf der Liste, und das Panel nennt sie.
  Stand 2026-12-27: ein Access Point (ap5), mit Freigabe des Nutzers.

„Vorher fragen“ braucht den ersten Riegel, die Automatik beide. Außerdem braucht sie einen
Administrator mit normaler Anmeldung (kein Long-Lived-Token), der im Panel ausdrücklich zustimmt
(`standing_consent`). **Der Code schaltet die Automatik nie selbst ein.**

### 19.3 Was von selbst laufen darf

Genau eine Reparatur: der Neustart eines stehen gebliebenen dnsmasq (`heal_auto.AUTO_REPAIRS`).
Alle Bedingungen müssen belegt sein. **Ist eine unbekannt, wird gefragt, nie „trotzdem versucht“.**

- Kein aktiver DHCP-Bereich auf dem Router. Ein Gateway mit DHCP ist damit ausgeschlossen.
- Kein anderer Router und kein Gerät braucht ihn. Das muss für jeden Router aus seinen eigenen, frischen
  Daten belegt sein. Ein Router, dessen **Platz im Baum** nur abgeleitet ist (18.12), hält die Automatik nicht
  mehr auf: Ein Neustart von dnsmasq unterbricht keinen Weg, wo der andere Router hängt, ist dafür egal. Ist der
  Baum gar nicht lesbar oder ändert er sich vor dem Aufruf, hält die Automatik weiter an.
- Die Störung besteht seit mindestens 10 Minuten und trifft nur diesen Router.
- Keine Wartung, keine Handbedienung in den letzten 30 Minuten vor der Störung oder danach.
- Keine geänderte, noch nicht aktive Konfiguration; keine offene Warnung im Security Center.
- Ein Versuch je Störung, höchstens 1 je Router und 2 für alle Router in 24 Stunden.
- Keine laufende Reparatur, keine Sperre am Router, keine Pause der Flotte, kein ausgelöster
  Schleifenschutz.
- Alle Vorabprüfungen aus 18.5 sind grün.

Danach läuft derselbe Weg wie nach einer Freigabe (18.2): Sicherung, Prüfung, ein Aufruf,
Nachprüfung. Unmittelbar vor dem Aufruf werden die Bedingungen noch einmal geprüft; Zurückstellen
auf „Nur zuschauen“ hält auch dann noch an. Bleibt die Wirkung unbelegt, wird der Router gesperrt und
die Automatik fasst ihn nicht mehr an.

Das Richtlinien-Gatter und seine Risikoklassen (Abschnitt 9, Q7) sind unverändert. Die Dauerfreigabe
ersetzt nur die Einzelfreigabe.

### 19.4 Probelauf

Auch bei geschlossenen Riegeln entscheidet die Automatik bei jeder passenden Störung und schreibt das
Ergebnis auf: „hätte repariert“, „hätte gefragt“ (mit Gründen), „wartet noch“ oder „von selbst
verschwunden“. Dafür wird kein Router angesprochen. Gespeichert werden die letzten 50 Einträge ohne
Namen und Adressen. So lässt sich vor einer Freigabe sehen, was die Automatik getan hätte.

### 19.5 Route

`GET /api/openwrt_router/enterprise/selfhealing/v1/automation`: Wahl und Anzahlen für alle, die das
Panel lesen dürfen; Router, Störungen, Reparaturen und Probelauf nur für Administratoren. `trial: true`
heißt: Freigegeben sind nur die Router mit `released: true`.

`POST` mit `choice` (`watch`, `ask`, `auto`), wahlweise `router_id`, und bei `auto` mit
`standing_consent: true`: nur Administratoren mit normaler Anmeldung. Bei geschlossenem Riegel
antwortet die Route mit `write_path_not_released` oder `auto_heal_not_released`.

### 19.6 Was vor einer Freigabe fehlt

1. **Überwachter Lauf an einem Access Point** (ap5, über `HEAL_TRIAL`). Der Nutzer hat am 2026-12-27
   zugestimmt und die Wahl von Zeitpunkt und Weg überlassen. Eingeschaltet am 2026-12-28 um 00:11 UTC, nach
   dem OpenWrt-Update dieses Routers. Gelesen um 07:13 UTC: dnsmasq läuft, keine Reparatur, keine Sperre,
   die Einstellung hat mehrere Neustarts von Home Assistant überstanden.
   **Absichtliche Störung am 2026-12-28** (Freigabe des Nutzers; dnsmasq mehrmals beendet, bis procd um
   08:14:26 UTC aufgab): Home Assistant erkannte die Störung nach rund zwei Minuten und **reparierte nicht,
   sondern fragte.** Es gab zwei Ursachen:
   - Zwei andere Router haben im Baum nur einen abgeleiteten Platz. Das ist in diesem Netz immer so, die Automatik
     hätte dort also nie gearbeitet. Behoben, siehe 19.3.
   - Im Security Center stand eine offene Warnung zu einem einzelnen Gerät ohne Router. Sie zählt für alle Router.
     Das ist so gewollt und bleibt (12.3).
     Beendet um 08:28 UTC: dnsmasq von Hand wieder gestartet. Der Router blieb dabei erreichbar.
   **Zweiter Versuch am 2026-12-29** (Freigabe des Nutzers): 10-mal beendet, der Dienst lief weiter. procd gibt erst
   nach dem 7. Absturz des eigentlichen Dienstes auf (dnsmasq hat zwei Prozesse, die Hülle zählt nicht mit) und zählt
   neu, wenn er eine Stunde lief. Der nächste Lauf musste warten, weil sich am Gateway ein einzelnes Gerät ständig neu
   verband (`incident_on_uplink`). Auch das ist enger gefasst, siehe 18.13.
   **Belegt am 2026-12-29 mit 1.82.3** (derselbe Router, Freigabe des Nutzers): dnsmasq stand ab 10:20:40 UTC, nach
   dem 7. Absturz. Home Assistant startete ihn ohne Zutun um 10:33:12 UTC neu, nach 12 Minuten und 32 Sekunden und genau
   einmal. Danach lief er 20 Minuten lang mit derselben Prozessnummer, gelesen direkt am Router. Nachprüfung um
   10:53:08 UTC: `verified_repaired_by_action`. **Das ist die erste automatische Reparatur an echter Hardware.**
2. **Dann die übrigen Access Points,** auf denen dnsmasq läuft, einzeln über dieselbe Liste.
3. **Zuletzt beide Riegel** in einem eigenen Pull-Request. Das Gateway bleibt ausgenommen, solange dort
   kein Neustart abgenommen ist; die Regeln aus 19.3 schließen es ohnehin aus.

**Was der Probelauf gezeigt hat (gelesen am 2026-12-27):** nichts, die Liste ist leer. Er läuft erst seit
diesem Tag, und eine passende Störung gab es seitdem nicht. Auf zwei Access Points ist dnsmasq bewusst
aus, dort gibt es nichts zu reparieren. Echte Ausfälle sind so selten, dass Warten allein wenig
beweist. Deshalb der überwachte Lauf an einem Router statt eines längeren Probelaufs.

**Rechte am Router:** Der Neustart braucht `rc/init`. Das steht nicht in der Rechte-Datei der Integration,
sondern kommt aus LuCI (`luci-mod-system-init` im Paket `luci-mod-system`). Ohne LuCI fehlt es; die
Vorabprüfung fragt es vor jedem Lauf ab und hält dann an (`session_access_denied`).

**Rückweg:** im Panel „Nur zuschauen“ wählen. Das wirkt sofort, auch bei einer schon begonnenen Prüfung.
Ein Neustart des Dienstes selbst lässt sich nicht zurücknehmen.

Erledigt am 2026-12-27: die drei Gegenproben Long-Lived-Token, Nicht-Administrator und
Wartungssperre (18.6), in einem Test-Home-Assistant mit simulierten Routern.

**Tokens:** Für Self-Healing legt niemand ein Token an. Bedient wird im Panel mit der normalen
Anmeldung als Administrator; langlebige Tokens werden bei jeder Änderung abgewiesen.

### 19.7 Grenzen

- Nur dieser eine Fall. Ein Neustart von WLAN, Netz oder ganzem Router ist nicht dabei.
- Kein Rückweg: Ein Neustart lässt sich nicht zurücknehmen.
- Ein Neustart am Gateway ist nicht an echter Hardware geprüft und bleibt gesperrt.
- **An echter Hardware belegt ist genau ein Lauf** an einem Access Point (19.6). Andere Modelle und Access Points mit
  weiteren Routern dahinter sind es nicht.
- **Mit simulierten Routern geprüft:** der Probelauf mit den Fakten des Betriebs und der
  Schreibweg mit vorgegebenen Fakten (`tests/test_heal_auto.py`), dazu beides in einem Stück vom Poll
  bis zum einen Neustart und zur Nachprüfung (`tests/test_heal_auto_live.py`).
- **Durchlauf mit echten Wartezeiten (2026-12-27):** Test-Home-Assistant mit zwei simulierten Routern, beide
  Riegel zu, einer der Router auf der Liste aus 19.2, Automatik im Panel eingeschaltet. dnsmasq dort
  angehalten, nach rund 14 Minuten genau ein Neustart ohne Zutun, 15 Minuten später
  `verified_repaired_by_action`. Der andere Router blieb gesperrt.

**Dev-Mock:** `?healmock=locked|trial|ask|open|auto|manual|off`, mit `&nonadmin` als normaler Benutzer.
