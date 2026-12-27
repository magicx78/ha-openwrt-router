# Plan: Self-Healing Paket C2 – der Schreibweg

<!-- Ablage: docs/plans/2026-12-06-self-healing-c2-schreibweg.md · eigener Doku-PR nach der
     Freigabe; spätere Paket-PRs aktualisieren den Status-Kopf. Keine IPs, MACs, Hostnamen echter Geräte, Passwörter oder Tokens. -->

## Status

- **Stand:** 2026-12-06 · **Phase:** freigegeben (Nutzer, 2026-12-06), alle Pakete gebaut,
  Abschluss C2-H in Arbeit · Welle 1 in Release 1.59.0, C2-F in 1.59.1, C2-D1/D2/E und Riegel
  (#131, #133, #134, #135) in 1.59.2 mit Riegel AUS, C2-G (#138) gemergt, noch in keinem
  Release. **Der Riegel bleibt zu.**
- **Nachtrag 2026-12-27:** Abnahme über das Panel an ap5 am 2026-12-22 im Kern bestanden, drei
  Gegenproben dort nicht belegt (am 2026-12-27 im Test-Home-Assistant nachgeholt), Build zurückgebaut. Der Riegel bleibt zu, die Entscheidung des
  Nutzers steht aus. Ergebnis: `docs/plans/2026-12-21-pruefliste-1.59.10-abnahme.md`.
- **Freigabe:** Der Master hat dem Nutzer die Frage „Gibst du den C2-Plan mit den fünf
  Empfehlungen frei?“ vorgelegt. Antwort des Nutzers wörtlich am 2026-12-06: „Ja, so freigeben“.
  Damit sind E1–E5 nach der jeweiligen Empfehlung entschieden (Abschnitt „Entscheidungen E1–E5“).
- **Branch/PR:** Plan auf `claude/self-healing-c2-plan-1d5ff5` (Doku-PR #119) ·
  Umsetzung je Paket auf `feature/self-healing-c2-<paket>` von `origin/main` · Basis: v1.58.1
- **Erledigt (gemergt, Release 1.59.0):** Plan (#119) · C2-A typisierter Router-Aufruf (#124,
  noch ohne Aufrufer) · C2-B Speicher Minor 3 (#122) · C2-C Faktenquelle, `plans` mit Block
  `preflight` (#125). Weiter nur Observe.
- **Erledigt (gemergt, Release 1.59.1):** C2-F (#129): eigener Audit-Modulname
  `self_healing_manual` (K1-7), Ringe 1200 bzw. 500 + 800, Security-Veto ab `warning` (K1-6,
  aus C2-C hierher verschoben). K1-4 nicht umgesetzt, wandert nach C2-H.
- **Erledigt (gemergt, Release 1.59.2):** C2-D1 auf `feature/self-healing-c2-d1` (PR #131). Darin:
  - P2-2 aus dem Review von #125 gelöst: Bei `in_maintenance`, `breaker_open` und
    `concurrent_repair` gilt der strengere Wert aus Engine und Quelle (`heal_engine._stricter`).
  - `heal_executor.py` ist der einzige Ort, der `restart_service_typed` aufruft. Das prüft ein
    statischer Test.
  - Die Engine-Einstiege sind preflight, approve, reject, cancel, escalate, set_mode und
    release_hold.
  - Der Ablauf bis zum einen Aufruf: Backup → erste Vorabprüfung → Guard-Anfrage → Freigabe →
    letzte Vorabprüfung → `authorize`+`consume` → dauerhaft EXECUTING → Aufruf.
  - E3 auf dem Freigabeweg nur für `service.restart`. Fakt `session_access` (E2, flüchtig).
  - `call_result` steht im Audit, nicht im Bus-Ereignis.
  - Der Schreibweg bleibt **abgeschaltet**: `WRITE_PATH_AVAILABLE` und `EXECUTABLE_IN_RELEASE`
    sind unverändert, jeder Einstieg lehnt mit `no_write_path` ab. Nur Tests öffnen ihn durch
    Patchen beider Konstanten.
- **Entscheidungen in C2-D1:**
  - **Der Kandidat wird ein eigener Datensatz.** `action_type` ist ein festes Feld, ein
    `observe.evaluate`-Datensatz kann also kein `service.restart` werden. Der Observe-Datensatz
    schließt mit `superseded_by_candidate`. Solange der Kandidat offen ist, verhindert die
    Dublettensperre des Speichers einen neuen Observe-Datensatz. Danach entsteht für die
    Periode wieder einer.
  - **Die erste Vorabprüfung gilt als `clear`,** wenn nur `approval_valid`/`no_approval`
    blockiert (die Freigabe gibt es da noch nicht).
  - **Backup:** Ist die Fähigkeit `config.backup` `unavailable` (Option aus), wird
    `backup: not_available` gesetzt. Sonst gibt es ein Backup mit 420 s Gesamtfrist. Ein
    Fehlschlag führt zu CANCELLED `backup_failed`.
  - **Admin-Schritte** laufen über die Guard-Aktion `self_healing.decide` (MUTATING, nur
    Admin-Nutzer). Die Freigabe läuft über `self_healing.service.restart` (CRITICAL, Prüfsumme
    = `binding_hash`).
- **Offen für C2-D2:** Nachprüfung planen (VERIFYING → Endzustand mit `apply_outcome`),
  Wiederanlauf-Prüfung nach HA-Neustart, Schutzschalter-Bestätigung durch einen Admin
  (`hx.acknowledge` ohne Store-Funktion), Freigabe des Flotten-Holds, Ratenbegrenzung der
  Vorabprüfung, Doppelprüfung `loop_verdict` vor dem dauerhaften Schritt in der Engine (heute
  prüft der Speicher allein) und `consumed_unused` als eigener Audit-Eintrag (heute Zähler und
  Log).
- **Aus dem Review von C2-D1 behoben:**
  - **P1-1:** Ein Umschalten auf Observe oder ein Hold während des dauerhaften Schritts stoppt
    den Aufruf jetzt. Eine Prüfung direkt vor dem Aufruf ergibt dann FAILED `rejected`
    `mode_changed`.
  - **P2-2:** In jedem Einstieg wird zuerst der Aufrufer als Admin-Benutzer geprüft.
  - **P2-4:** Kein Datensatz bleibt in APPROVED hängen.
  - **P3-5:** Das Ticket wird vor dem dauerhaften Schritt gebaut.
  - **P3-7:** Der Executor fängt jeden Schreibfehler ab.
- **Offen für C2-E/C2-D2:**
  - P2-3: Das Häkchen „gespeicherte Konfiguration ungeprüft“ (E3) als `acknowledged` an
    `approve` mit der Route, und die Bestätigung festhalten.
  - P3-6: `write_seq` im Ticket.
  - P3-8: `set_mode` nur für geladene Router.
- **Erledigt (gemergt, Release 1.59.2):** C2-D2 auf `feature/self-healing-c2-d2` (PR #133). Darin:
  - **Nachprüfung:** VERIFYING wird auf dem Engine-Takt (300 s) mit `heal_verify` beurteilt,
    frühestens nach 600 s, spätestens bis 3600 s (+480 s bei später Klärung). Weil der Takt
    das Fensterende nicht trifft, plant die Engine dann zwei Prüfungen (60 s vor und 30 s nach
    dem Ende) und beurteilt den letzten Schnappschuss aus dem Fenster
    (`VERIFY_END_LEAD_S`/`VERIFY_END_LAG_S`, nur im Speicher).
  - **Vorher-Schnappschuss** mit dem dauerhaften Schritt nach EXECUTING (`verify.before`).
  - **Endzustand und `apply_outcome` in einem dauerhaften Schreiben**
    (`async_apply_durable_end`). Schlägt das Schreiben fehl, bleibt der Datensatz in
    VERIFYING und wird beim nächsten Takt erneut beendet.
  - FAILED ist kein Endzustand: FAILED wird dauerhaft geschrieben, dann
    FAILED → ESCALATED `failed_no_rollback` (es gibt keinen Rollback).
  - **„Unbekannt“ ist nie Erfolg:** `cannot_tell` und „nicht rechtzeitig beurteilt“
    (`verify_overdue`) enden in MANUAL_RECOVERY_REQUIRED. Ein unbekanntes `call_result`
    zählt als `inconclusive`. Ein unterbrochener Datensatz (HA-Neustart) endet nur in MANUAL
    oder ESCALATED und wird nie der Aktion gutgeschrieben.
  - **Neustart:** Beim Start und bei jedem Takt beurteilt die Engine VERIFYING neu, ohne
    erneuten Aufruf. Ohne gespeicherte Startzeit beginnt das Fenster beim ersten Blick nach
    dem Neustart.
  - **E3:** `async_approve(..., config_acknowledged=True)` ist Pflicht (sonst
    `config_not_acknowledged`). Die Bestätigung steht als Grund `approved_config_acknowledged`
    in der Historie (P2-3 aus dem Review von C2-D1).
  - **Schreibweg offen:** `WRITE_PATH_AVAILABLE = True`, `EXECUTABLE_IN_RELEASE` =
    `observe.evaluate` + `service.restart` (nur dnsmasq). Erreichbar ist er nur über die
    Engine-Einstiege. Route, Dienst oder Entität dafür gibt es erst mit C2-E.
  - **Wartung ist auf dem Freigabeweg kritisch** (`_c_maintenance_window_ok`, strenger als
    §6, Bedingung des Masters).
  - Test der Produktiv-Quelle `MemoryExecutionSource` mit dem echten Playbook
    `dns_recovery` (`tests/test_heal_c2_facts.py`).
- **Auslieferungs-Riegel (C2-Riegel):** Branch `feature/self-healing-c2-release-gate` (PR
  #135, gemergt, Release 1.59.2 mit Riegel AUS). `heal_engine.WRITE_PATH_RELEASED: Final = False` ist eine Code-Konstante, keine
  Option, und keine Route und kein Nutzer kann sie zur Laufzeit umlegen. Solange sie aus ist:
  - Jede schreibende Route lehnt jeden Aufruf mit 403 `write_path_not_released` ab, bevor
    Body, Rechte oder Audit angefasst werden.
  - Jeder Engine-Einstieg (Modus, Vorabprüfung, Freigabe, Ablehnen/Abbrechen/Eskalieren,
    Hold-Freigabe) lehnt mit demselben Code ab.
  - Die Prüfung direkt vor dem Router-Aufruf sperrt ebenfalls.
  - Lesende Routen, Beobachten, Entitäten und Speicher bleiben unverändert.
  - **Bedingung zum Öffnen:** erst nach der Hardware-Abnahme mit dem Nutzer und nur mit seiner
    ausdrücklichen Freigabe auf `True` setzen. Der Test `test_the_latch_is_off_by_default`
    hält den Standard fest.
  - **Review des Riegels:** kein Umgehungsweg, keine P0–P2. Offen für C2-G:
    - Lesende Antworten melden weiter `write_path: true`, obwohl der Riegel zu ist.
    - `plan_for` zeigt `write_path_not_released` nicht als Blocker.
    - Ein gespeichertes APPROVAL lässt sich bei zugem Riegel nicht auf Observe zurückstellen.
      Das trifft nur Entwicklerinstallationen, weil #134 nie ausgeliefert wurde.
    - Der Executor prüft den Riegel nicht selbst. Heute sperrt das Gatter, das ihm übergeben
      wird.
- **Erledigt (gemergt, Release 1.59.2):** C2-E auf `feature/self-healing-c2-e` (PR #134). Darin:
  - **Schreibrouten nur für Admins** unter `/api/openwrt_router/self_healing/`: `POST settings`
    (`router_id`, `mode` observe|approval; E1: Standard bleibt Observe), `POST
    actions/{id}/preflight|approve|reject|cancel|escalate`, `POST holds/release`. Prüffolge:
    403 Nicht-Admin (auch wenn das Panel allen offen steht) → 403 `token_type_not_allowed`
    → 410 Modul aus → 503 Engine fehlt → Body höchstens 4 KiB, nur bekannte Schlüssel.
  - **E5/P3-1:** Jeder Engine-Einstieg verlangt `token_type`; nur `normal` (Browser-Sitzung)
    gilt, ein Long-Lived-Token wird abgelehnt. Die Route liest den Typ aus dem Refresh-Token
    der Anfrage und prüft, dass er zum Nutzer gehört.
  - **E3:** `approve` verlangt `binding_hash`, `preflight_fingerprint` und
    `acknowledged: ["saved_config_is_running"]`, sonst 400.
  - **E4:** Eine Freigabe gilt für genau eine Ausführung. Doppelte oder parallele Freigaben
    führen zu genau einem Aufruf.
  - **P3-6:** Das Ticket trägt `write_seq` und `attempt_no` des dauerhaften EXECUTING. Der
    Executor ruft nur, wenn beide zum gespeicherten Stand passen (`ticket_not_bound`).
  - **P3-8:** `set_mode`, Vorabprüfung und Freigabe nur für geladene Router
    (`router_not_loaded`).
  - **P3-4:** Unmittelbar vor dem Aufruf prüft die Engine synchron Wartung (Datensatz und
    Network Intelligence), Schutzschalter (gespeichert und Schleifenansicht) und
    Security-Veto. Ein unbekannter Stand sperrt ebenfalls (`maintenance_unknown`,
    `loop_view_unknown`, `security_unknown`; Review P3-2).
  - **P3-2 (Entscheidung des Masters):** Ein nie gesendeter Aufruf (Sperre, kein API-Objekt,
    `api_closing`, `busy`, `auth_backoff`, `login_failed`) bekommt den Grund
    `call_not_sent_<code>`, endet als ESCALATED `call_not_sent` und zählt **nicht** für den
    Schutzschalter. Ein gesendeter Aufruf mit unklarem Ausgang zählt weiter streng.
  - **Audit:** Jede abgelehnte Admin-Anfrage wird als `self_healing.admin_step_refused`
    (Pflichttyp, nie dedupliziert) festgehalten; Erfolge auditiert der Guard. 410 und 503
    werden nicht auditiert (Modul aus bzw. nicht bereit). Keine MAC, IP oder Hostnamen.
  - **Abweichungen vom Plan:** kein `Idempotency-Key`-Header (die Engine ist selbst
    idempotent), Body-Grenze 4 KiB statt 8 KiB, Schutzschalter- und Hängenbleiber-Bestätigung
    erst mit C2-H.
- **Aus dem Sicherheitsreview von C2-E** (keine P0–P2): behoben P3-2 (Gatter sperrt bei
  unbekanntem Stand) und P3-6 (die Route verlangt das Häkchen selbst, `acknowledged: []` → 400).
  Offen für C2-H: P3-1 ein wiederholtes `approve` (`already_approved`) wird nicht auditiert;
  P3-3 eine Executor-Ablehnung nach dem dauerhaften EXECUTING (z. B. `ticket_not_bound`) lässt
  den Datensatz in EXECUTING (praktisch kaum erreichbar); P3-4 die Engine prüft den Token-Typ
  nicht selbst nach (nur die Route); P3-5 doppelte JSON-Schlüssel nimmt `read_body` still an.
- **Offen für C2-G/H nach C2-E:** Tab-Anzeige und Bedienung der Routen (C2-G), deutscher Text
  für `unknown_action` passt nur zur Katalog-Bedeutung, `release_mode` in `GET settings`
  veraltet; Schutzschalter-Bestätigung, Freigabe des Flotten-Holds über Hängenbleiber,
  Ratenbegrenzung der Vorabprüfung, `loop_verdict`-Doppelprüfung, `consumed_unused` als
  Audit-Eintrag (C2-H).
- **Erledigt (gemergt, noch in keinem Release):** C2-G auf `feature/self-healing-c2-g` (PR
  #138, nach 1.59.2 gemergt). Darin:
  - **Lesende Routen:** Sie melden den Riegel (`write_path_released`; `write_path` nur bei
    eingebautem und freigegebenem Schreibweg), den Betrachter (`viewer {admin, session}`) und
    Router-Namen. Die Namen kommen aus Gerät oder Eintrag, gehen nur an Admins, und Werte,
    die wie Adressen, Hostnamen oder IDs aussehen, werden verworfen.
  - Die Diagnose meldet den Riegel genauso. `plan_for` zeigt `write_path_not_released` als
    Blocker.
  - **Tab:**
    - Der Hinweis oben ist ehrlich und ohne Versionsversprechen.
    - Router erscheinen mit Namen.
    - Modus je Router.
    - Blöcke Vorabprüfung und Eskalation.
    - Die wartende Freigabe zeigt alle Entscheidungsdaten: Router, Aktion, Anlass,
      Vorabprüfung, Sicherung, was passiert, kein Rollback.
    - Pflicht-Häkchen und Bestätigungsdialog: Fokusfalle, Esc, erster Fokus auf
      „Abbrechen“. Gesendet wird nur, wenn Datensatz, Zustand, Hash und Fingerprint noch
      passen.
    - „Wiederherstellung von Hand nötig“ erscheint als Alarm. Unbekannt ist nie grün, und
      Status ist nie nur Farbe.
  - **Riegel zu oder kein Admin:** keine Bedienelemente, nur der Hinweis „Reparaturen sind in
    dieser Version noch nicht freigeschaltet“.
  - POST gibt es nur in `shWriteApi.ts`.
  - **Texte:** Jeder Code aus Vorabprüfung, Eskalation und Routen hat einen deutschen Text.
    `shCodes.json` wird aus dem Python-Quelltext gezogen und vom Test abgeglichen.
  - **Mocks:** `?selfhealingmock` (Riegel zu), `=released`, `=released-user`, `=error`,
    `=empty`.
- **Offen für C2-H nach C2-G (abgearbeitet in C2-H, siehe unten):**
  - Knöpfe für Hold-Freigabe, Abbrechen, Eskalieren und Schutzschalter-Bestätigung im Tab.
  - Den Freigabe-Knopf ausblenden oder mit Hinweis versehen, solange Schutzschalter, Hold oder
    Flottenpause die Ausführung ohnehin sperren. Heute kommt dann eine Ablehnung vom Server.
  - Der Executor prüft den Riegel nicht selbst (siehe Review des Riegels).
  - Gespeichertes APPROVAL bei zugem Riegel zurückstellen (nur Entwicklerinstallationen).
  - **Aus der Hardware-Abnahme vom 2026-12-06** (Neustart lief auf einem AP, Rückgabe 0,
    Unterbrechung unter 1 s, danach stabil; nicht belegt: Reaktion der Integration und
    Gateway):
    - Die Dauerschätzung im Katalog (5 s) an den Messwert anpassen.
    - `acl_granted=False` heißt „nicht durch die ACL-Datei der Integration erlaubt“. Das
      stimmt; die Berechtigung kommt über den rpcd-Login (Fakt `session_access`, E2, keine
      ACL-Änderung).
    - Die Aktion soll nur auf Routern vorgeschlagen werden, auf denen dnsmasq wirklich DHCP
      oder DNS für Clients macht. Heute prüft die Vorabprüfung keinen aktiven DHCP-Pool.
    - `enabled=false` sperrt laut Code (`service_disabled_on_purpose`), unbekannt sperrt
      ebenfalls (`service_enabled_unknown`). An echten Poll-Daten ist das nicht geprüft.
- **In Arbeit:** C2-H auf `feature/self-healing-c2-h` (PR folgt, nicht gemergt; Riegel bleibt
  zu, keine neue Entität und keine neue unique_id). Darin:
  - **Neue Admin-Schritte** (Route, Engine-Einstieg, Guard `self_healing.decide`, Audit
    `self_healing.admin_step_done`):
    - Schutzschalter bestätigen: `POST breakers/acknowledge` mit `router_id`, `action_type`
      und `component`.
    - Flottenhalt lösen: `POST holds/release` mit `{fleet: true}`. Genau eins von
      `router_id` und `fleet` muss im Body stehen.
    - Hängenden Datensatz lösen: `POST actions/{id}/release-stuck`. Erlaubt nur in
      EXECUTING, VERIFYING und ROLLING_BACK, und nur wenn der Schritt in dieser Engine
      nicht mehr läuft. Danach steht der Datensatz auf MANUAL_RECOVERY_REQUIRED, und der
      Router bleibt gehalten.
  - **Ratenbegrenzung der Vorabprüfung:** eine je Router und 30 s (Guard-Aktion
    `self_healing.preflight`). Darüber antwortet die Route mit 429 `rate_limited`, Grund
    `preflight_rate_limited`.
  - **`loop_verdict` doppelt:** Die Engine fragt die Schleifenansicht vor dem Einlösen der
    Freigabe selbst. Ist sie unbekannt, bricht sie mit `loop_view_unknown` ab. Dabei wird
    nichts eingelöst und nichts verbraucht.
  - **Audit:** `self_healing.approval_consumed_unused` ist ein eigener Pflichteintrag, der
    Zähler bleibt. Ein wiederholtes `approve` wird als `self_healing.approval_repeated`
    auditiert (P3-1 aus dem Review von C2-E).
  - **K1-4:** `self_healing.` steht in `core_models.MODULE_EVENT_PREFIXES`. Die Drücke laufen
    seit C2-F unter `self_healing_manual.`.
  - **Weitere P3:**
    - Der Executor prüft den Riegel selbst (`ExecutionRefused.NOT_RELEASED`).
    - Eine Executor-Ablehnung nach dem dauerhaften EXECUTING endet als FAILED
      `call_not_sent_<code>` und dann ESCALATED, ohne Hold und ohne dass der Schutzschalter
      zählt (P3-3 aus dem Review von C2-E).
    - Doppelte JSON-Schlüssel geben 400 `duplicate_key` (P3-5). Das sitzt in
      `security_views.read_body` und gilt damit auch für die RF-, Zeitreise- und
      Traffic-Routen.
    - Der Token-Typ wurde schon in der Engine geprüft (P3-4, bestätigt). `release_mode` ist
      seit C2-G bereinigt.
  - **Neues Lesefeld `plans[].blocked_by`:** die Blocker, die eine Ausführung ohnehin
    stoppen. Damit kann der Tab den Freigabe-Knopf ausblenden.
  - **Hardware-Abnahme:**
    - Neue Vorabprüfung DHCP-Pool, Fakt `dhcp_pools_active` aus dem vorhandenen
      `uci get dhcp` des Polls (kein neuer Router-Aufruf). 0 → `no_active_dhcp_pool`,
      unbekannt → `dhcp_pool_unknown`. Beides sperrt.
    - Ein Vorschlag entsteht nur bei mindestens einem sicher bekannten Pool.
    - Die Schätzung der Unterbrechung sinkt von 5 s auf 2 s.
  - **Texte und Doku:** „ab 1.54.0“ ist aus `heal_*.py` und `docs/self-healing.md` entfernt.
    `docs/self-healing.md` hat den neuen Abschnitt 18 „Der Schreibweg C2 im Überblick“.
- **Entscheidungen in C2-H:**
  - **Schätzung 2 s statt 5 s:** Gemessen wurde am AP unter 1 s (Stopp und Start in derselben
    Sekunde). 2 s lassen doppelten Puffer, weil das Gateway nicht gemessen ist. Die Schätzung
    ist nur Anzeige und Risikoeinstufung, die Nachprüfung wird dadurch nicht kürzer.
  - **Das Nachprüffenster bleibt** (`VERIFY_SETTLE_S` 600, `VERIFY_CLEAR_HOLD_S` 300,
    `VERIFY_MAX_WAIT_S` 3600):
    - „Stabil über zwei Polls“ ist erfüllt. Settle deckt bei 60, 120 und 300 s mindestens
      zwei Polls ab, Clear-Hold bei 60 und 120 s. Ein Invariantentest hält das fest.
    - Ein kürzeres Fenster würde nichts gewinnen und nur die Sicherheit senken.
    - Grenze: Im SSH-Fallback (300 s) deckt Clear-Hold nur einen Poll ab. Das wird bei der
      Abnahme beobachtet und nicht vorab geändert.
  - **Gespeichertes APPROVAL bei zuem Riegel bleibt:** Ein Rücksetzweg wäre eine schreibende
    Route trotz Riegel. Keine ausgelieferte Installation hat diesen Zustand, weil #134 nie
    mit offenem Riegel ausgeliefert wurde.
  - **Die zeitlich begrenzte Flottenpause hat keinen Admin-Schritt.** Sie endet von selbst
    über die Sicherheitsuhr. Lösen lässt sich nur der Flottenhalt (Hold).
  - **DHCP-Pool zählt eingerichtete Pools,** nicht „dnsmasq bedient gerade“. Ein gestoppter
    dnsmasq auf einem Router mit Pool ist genau der Reparaturfall. Ein AP, auf dem dnsmasq nur
    DNS ohne eigenen Pool macht, bekommt keinen Vorschlag. Das ist konservativ.
- **Was ist gebaut (C2 gesamt):**
  - Typisierter Aufruf (`rc init` mit fester Dienstliste).
  - Executor als einziger Aufrufer.
  - Engine mit Kandidat, Backup, Vorabprüfung, Freigabe (E3, E4), Gatter, Nachprüfung und
    dauerhaftem Endzustand.
  - Schleifenschutz und Eskalation.
  - Schreibende Admin-Routen mit Prüffolge und Audit.
  - Tab mit Modus, Vorabprüfung, Eskalation, wartender Freigabe und Bestätigungsdialog.
  - Riegel mit fünf Sperrstellen: Routen, Engine-Einstiege, `plan_for`-Blocker, Gatter und
    Executor.
  - Überblick in `docs/self-healing.md` Abschnitt 18.
- **Was fehlt bis zum Öffnen des Riegels:**
  1. die Abnahme über das Panel an der echten Instanz (unten);
  2. die ausdrückliche Freigabe des Nutzers, den Riegel zu öffnen;
  3. danach ein eigener PR „Riegel öffnen“ und ein Release (siehe „Was sich beim Öffnen
     ändert“).
- **Abnahme über das Panel (Schrittliste, Vorschlag):**
  - **Voraussetzungen an der echten Instanz:**
    - Ein Build mit offenem Riegel nur für die Abnahme: ein Entwicklungsstand mit
      `WRITE_PATH_RELEASED = True`, per HACS oder Dev-Kopie eingespielt, mit Freigabe des
      Nutzers. Ohne offenen Riegel ist kein Schritt bedienbar.
    - Ein HA-Backup und eine Sicherung der Druckerkonfiguration vor dem Einspielen.
    - Module Self-Healing, Network Intelligence und Configuration Manager an. Das Backup vor
      der Vorabprüfung braucht den Configuration Manager.
    - Ein Admin-Nutzer im Browser, kein Long-Lived-Token.
    - Ziel ist ein Router (zuerst ein AP) mit:
      - mindestens einem aktiven DHCP-Pool;
      - `data.services` aktiv;
      - dnsmasq eingeschaltet;
      - keiner ungeprüften Konfigurationsänderung im DHCP/DNS-Bereich;
      - keiner Wartung;
      - keinem offenen Security-Fund ab `warning`.
    - Diesen Router im Tab von Observe auf „Freigabe“ stellen.
  - **Einen passenden Vorschlag bekommen:**
    - **Verifiziert im Code: Es gibt keinen sicheren Testweg ohne echten Ausfall.** Ein
      Kandidat entsteht nur, wenn alles zusammenkommt:
      - Network Intelligence meldet `system_service_restart` für dnsmasq;
      - der Dienst läuft nicht oder ist in einer Neustart-Schleife (`ServiceFact.faulty`);
      - die Ursache liegt auf dem Router (WAN und Upstream gesund);
      - mindestens eine Quellfamilie hat beobachtet;
      - ein Pool ist bekannt.
    - Eine Einspeisung von Vorfällen gibt es im Produktivcode nicht, nur in Tests über
      `HealEngine.execution_source`.
    - **Weg A (empfohlen, ohne Neubau):** ein kontrollierter, kurzer Ausfall.
      - Mit Freigabe des Nutzers auf dem Ziel-AP den dnsmasq-Prozess mehrmals mit `kill -9`
        beenden, bis procd aufgibt (C2-I, Punkt 5). Berichtigt am 2026-12-27: Hier stand
        `/etc/init.d/dnsmasq stop`, das erzeugt keinen Vorschlag.
      - Folge: Die Clients dieses AP bekommen bis zum Neustart kein neues DHCP-Lease und
        kein DNS vom AP. Bestehende Leases laufen weiter.
      - Warten, bis der Poll „läuft nicht“ meldet und Network Intelligence den Vorfall
        öffnet. Das dauert etwa 1–2 Polls; die Regel `system_service_restart` hat ein
        Fenster.
      - Dann erscheint im Tab ein Vorschlag `service.restart dnsmasq`.
      - Rückweg jederzeit: `/etc/init.d/dnsmasq start` von Hand.
    - **Weg B (müsste gebaut werden):** ein Prüf-Einstieg nur für Admins, der für genau einen
      Router einen Kandidaten ohne Vorfall anlegt. Er wäre eine neue schreibende Route und ein
      neuer Missbrauchsweg und braucht ein eigenes Review. Er wird **nicht** empfohlen.
  - **Durchlauf im Panel:**
    1. Den Vorschlag öffnen und „Vorabprüfung“ wählen. Erwartet: 202, dann PREFLIGHT →
       WAITING_APPROVAL, Backup angelegt, Block `preflight` ohne Blocker, `blocked_by` leer.
    2. Die Freigabe prüfen: Router, Aktion, Anlass, Sicherung, „was passiert“, kein Rollback.
       Das Häkchen setzen und im Dialog bestätigen.
    3. Erwartet: EXECUTING, ein Aufruf mit Rückgabe 0, dnsmasq läuft wieder (Poll).
    4. Erwartet: VERIFYING und frühestens nach 600 s RESOLVED. Dabei prüfen:
       - Entitäten;
       - Audit (Zustandswechsel, EXECUTING im Sicherheitsring);
       - Zeitreise;
       - dass kein weiterer Vorschlag entsteht.
    5. Gegenproben:
       - Long-Lived-Token → 403.
       - Nicht-Admin → keine Bedienelemente und 403.
       - Zweite Vorabprüfung innerhalb von 30 s → 409 `not_in_planning` (berichtigt nach der
         Abnahme vom 2026-12-22; 429 nur, solange der Zustand noch passt).
       - Router in Wartung → gesperrt (`preflight_blocking` nur im Modus „Freigabe“,
         `blocked_by` an einem offenen Datensatz in jedem Modus).
    6. Danach den Router zurück auf Observe stellen und den Abnahme-Build gegen den
       ausgelieferten Stand mit geschlossenem Riegel tauschen.
    7. Erst danach entscheidet der Nutzer über das Öffnen. Das Gateway wird getrennt
       abgenommen oder bleibt bis dahin auf Observe.
- **Was sich beim Öffnen im Code ändert (verifiziert):**
  - `heal_engine.WRITE_PATH_RELEASED: Final = True`. Das ist die einzige Zuweisung; ein
    AST-Test lässt nur `heal_engine.py` zu.
  - Bewusst angepasste Tests, im PR begründet:
    - `tests/test_heal_c2_release_gate.py::test_the_latch_is_off_by_default` und
      `…::test_the_latch_is_a_code_constant_nothing_assigns` (prüft den Quelltext `= False`);
    - die Asserts `write_path_released is False` in `tests/test_heal_engine_v1530.py`
      (Diagnose), `tests/test_heal_views_v1530.py`, `tests/test_heal_c2g_read_fields.py` und
      `tests/test_sh_panel_fixture_v1530.py`.
  - Das Frontend liest den Riegel zur Laufzeit (`shLogic.ts`, `write_path_released`) und
    braucht keinen Umbau. `_PANEL_VERSION` bleibt, solange das Bundle gleich bleibt.
  - Wird `shFixture.json` (Mock „Riegel zu“) aus den echten Routen neu erzeugt, muss der
    Generator den Riegel dafür ausdrücklich auf zu patchen. Sonst ändert sich das Bundle, und
    dann ist ein neuer `_PANEL_VERSION` nötig.
  - Dazu CHANGELOG, `docs/self-healing.md` (Kopf und Abschnitt 18.4), Versionsnummer und ein
    Release mit Freigabe des Nutzers.
- **Aus dem Release-Check 1.59.0:** Die Gründe `no_facts_source`, `source_error` und
  `facts_failed` haben mit #128 deutsche Texte (Frontend-Tests wieder 665/665, neuer CI-Job
  `frontend`). Offen für C2-G: rund 100 Check-/Grund-Codes aus `heal_preflight.py` ohne Text,
  sobald der Tab den Block `preflight` anzeigt.
- **C2-I (Nachtrag 2026-12-06, in Arbeit auf `feature/self-healing-c2-i`):** Die
  Vorbereitung der Hardware-Abnahme hat gezeigt, dass die Engine im Betrieb nie einen Vorschlag
  `service.restart dnsmasq` bildet. Der Grund: Die Faktenquelle füllt weder DNS- noch Ketten- noch
  WAN-Fakten, und `temporal_only` bleibt unbekannt. Außerdem hat kein AP einen aktiven DHCP-Pool.
  Der Nutzer hat entschieden: „Erst Code-Paket“, und auf die Frage, ob ein dnsmasq-Neustart auch
  an APs ohne eigenen DHCP-Pool erlaubt sein darf: „Ja, auch ohne Pool“. Umfang und
  Akzeptanzkriterien stehen im Abschnitt „Paket C2-I“. Der Riegel bleibt zu.
- **Blocker:** keiner. Die Lücke der Richtlinie aus dem ersten C2-I-Stand ist entschieden und
  wird in C2-I geschlossen (Abschnitt „Paket C2-I“, Erweiterung). Die Sperren aus „Sperren wegen paralleler Arbeit“ sind aufgehoben:
  der `switch.py`/`follow_*`-Fix ist mit #120 gemergt, die Frontend-Arbeit mit #121 und #126.
- **Nächster Schritt:** C2-H prüfen und mergen (Master). Danach mit dem Nutzer die Abnahme über
  das Panel planen (Weg A, Abnahme-Build). Den Riegel öffnet erst die Freigabe des Nutzers
  nach dieser Abnahme.

Kennzeichnung: **verifiziert** = im Code auf Commit `16451f7` gesehen (`datei:zeile`, Pfade
relativ zu `custom_components/openwrt_router/`, außer `docs/`, `tests/`, `scripts/`);
**Annahme** = nicht belegt, mit Prüfweg; **Vorschlag** = Entwurf dieses Plans.

Zielversion: Der Plan nennt **keine feste Version**. Die Doku und Code-Texte sagen „1.54.0“, das
ist inzwischen der Managed Switch (`const.py:99`, **verifiziert**). C2-H ersetzt alle
„ab 1.54.0“-Stellen durch die tatsächliche Version beim Release (Fundstellen unten, R9).

## Paket C2-I – Fakten im Betrieb (Nachtrag 2026-12-06)

**Anlass (verifiziert auf `origin/main` 543a51d):** `MemoryFactsProvider.evidence`
(`heal_engine.py`) liest keine DNS-Messung, keine Diagnosekette und kein WAN. `incident_input`
lässt `temporal_only` offen. Damit kann `heal_playbooks.dns_cause_outside` nie `False` werden,
und `_may_restart` verlangt genau das. Ein Vorschlag „dnsmasq neu starten“ entsteht im Betrieb
also nie; die Tests erreichen ihn nur mit von Hand gesetzten Fakten (`Diagnosed` in
`tests/test_heal_c2_facts.py`). Dazu sperrt die Vorabprüfung seit C2-H jeden dnsmasq-Neustart an
einem Router ohne aktiven DHCP-Pool, und das betrifft alle APs.

**Entscheidungen des Nutzers (2026-12-06, über den Master):** „Erst Code-Paket“. Auf die Frage
nach APs ohne eigenen Pool: „Ja, auch ohne Pool“.

**Umfang:**

1. **Kette aus der Netzwerkdiagnose (vorhandene Daten, kein Router-Aufruf).** Neu ist
   `NetDiagnostics.heal_chain(router_id, wall)` in `diag_runtime.py`. Die Methode liest nur
   Speicher, löst nie eine Ausnahme aus und liefert je Kettenstufe den IPv4-Zustand:
   - `router`, `gateway`, `wan` aus dem passiven Befund des Routers (Poll-Daten, nur solange
     der Poll frisch ist, wie in `_router_view`);
   - `internet` (und `gateway`/`wan` der HA-Kette) aus dem frischen HA-seitigen Befund
     (`_ha_current`, Messungen der periodischen Runden);
   - ist eine Stufe in beiden Ketten bekannt, gilt der schlechtere Zustand (`failed` vor
     `degraded` vor `healthy`);
   - Modul aus, Router unbekannt, Daten zu alt: leer, also unbekannt.

   `MemoryFactsProvider.evidence` setzt daraus `Evidence.chain`.
2. **WAN aus dem Poll.** `Evidence.wan_up` = `wan_status.connected`, nur wenn der Router ein
   WAN hat (`wan_found` True) und der Poll frisch ist (`heal_preflight._poll_fresh`). Sonst
   bleibt es unbekannt. Ein WAN, das „an“ ist, zählt weiter nicht als Messung der Außenwelt
   (Regel aus Playbook A); ein WAN, das „aus“ ist, ist ein Signal nach außen.
3. **„Mehr als nur zeitlich“.** `incident_input` setzt `temporal_only = False` nur, wenn alle
   diese Bedingungen gelten:
   - der Vorfall ist ein `system_service_restart`;
   - der Vorfall nennt den Dienst selbst als Gegenstand;
   - es ist ein Wurzelvorfall;
   - Network Intelligence hat mindestens eine eigene Quellfamilie außer `correlation`.

   Dann ist der Dienst selbst beobachtet, nicht nur über die Zeit verknüpft. In allen anderen
   Fällen bleibt der Wert unbekannt.
4. **Vorabprüfung ohne Pool.** `DHCP_POOL_SERVICES` wird leer, damit sperren weder
   `no_active_dhcp_pool` noch `dhcp_pool_unknown`. Der Fakt `dhcp_pools_active` bleibt als
   Auskunft erhalten. Die Sicherheitsbedingung dafür gilt bereits für jeden Dienst-Neustart:
   - Der Dienst muss im frischen Poll stehen, sonst `service_not_in_poll` (unbekannt sperrt).
   - `enabled` muss bekannt sein, sonst `service_enabled_unknown` (sperrt).
   - `enabled` muss True sein. Ein absichtlich abgeschalteter dnsmasq (wie am kleinsten AP)
     scheitert mit `service_disabled_on_purpose`, und Playbook A schlägt dort ohnehin nichts
     vor (`never_restart_disabled_service`).
5. **Erkennung bleibt, wie sie ist.** Erkannt wird ein Dienst, der in `service list` bleibt und
   `running=false` meldet, typisch nach procd „crash loop“ (respawn aufgegeben). Ein mit
   `/etc/init.d/dnsmasq stop` bewusst gestoppter Dienst verschwindet aus der Liste und wird
   weiterhin **nicht** gemeldet (`net_rules.detect_services`). Für die Abnahme an einem AP
   genügt das: Wiederholtes `kill -9` des dnsmasq-Prozesses, bis procd aufgibt, erzeugt genau
   diesen Zustand. Es fällt nur das DNS des APs selbst aus, nicht das Haus.

**Voraussetzung im Betrieb (neu, ehrlich benannt):** Ohne eine gemessene, gesunde Außenwelt
entsteht kein Vorschlag. Das heißt:
- Die Netzwerkdiagnose ist an.
- Periodische HA-Runden laufen.
- Mindestens ein bestätigtes Ziel im Internet antwortet; daraus wird die Stufe `internet`
  `healthy`.

Ist das nicht erfüllt, bleibt es bei „nur Empfehlung“ wie bisher. Diese Messung ersetzt nicht
die Regel „Ursache auf dem Router“: dnsmasq muss zusätzlich `enabled` sein und `running=false`
melden, und keine Stufe `gateway`/`wan`/`internet` darf `failed` oder `degraded` sein.

**Nicht in C2-I (TODO):** Die 24-h-Sperre `drift_in_service_area` greift im Betrieb nie, weil
die Engine den Config-Link ohne gelesenen Vergleich baut (`diff_not_read`, `diff_proven` nie
True). Das ist ein anderer Faktenweg (gespeicherter Vergleich des Configuration Managers) und
wird ein eigenes Paket.

**Ergebnis nach Umsetzung und Review (2026-12-06):** Die Belege aus 1–3 sind gefüllt, und Playbook A
liefert im Betrieb den Kandidaten. Die Richtlinie (Paket D) entscheidet aber weiter
`insufficient_evidence`. Grund sind `context_missing` (`service_config_unapplied`,
`service_dependant_routers`), `hypothesis_single_source` (NI nennt keine Ursache) und
`score_below_threshold` (10 < 60). Ein freigabefähiger Vorschlag entsteht also noch nicht. Das
Anlass-Ziel war damit nur zum Teil erreicht; die Entscheidung kam am selben Abend und ist
unten als Erweiterung umgesetzt (freigabefähig am AP). Aus dem ersten Review umgesetzt:
- Kette leer ohne eigenen Router-Befund (P1-1).
- HA-Messung höchstens 900 s (P2-1).
- Neuentscheidung vor dem Aufruf (P2-2).
- `temporal_only` nur für dnsmasq (P3-6).
- Grenze zum Gateway mit eigenem Anschluss dokumentiert (P2-3).

**Erweiterung nach der Entscheidung (2026-12-06 abends, über den Master):**

- **Entscheidung des Nutzers:** Der Master fragte: „Darf die Meldung des Routers ‚dnsmasq
  eingeschaltet, läuft aber nicht' als bestätigte Ursache gelten?“ Antwort: „Ja“.
  - Umsetzung in der Engine (`decision_input`): Nennt NI keine Ursache, gilt der procd-Befund
    als bestätigte Ursache. Dann gelten `cause_level` und `cause_status` `confirmed`, und die
    Zahl der beobachteten Familien kommt aus NI. Der Befund zählt nur, wenn alle diese
    Bedingungen gelten:
    - frischer Poll, dnsmasq `enabled` True und `running` False;
    - Kandidat `service.restart` mit diesem Dienst;
    - `temporal_only` False, Ursache auf dem Router (`cause_outside_router` False);
    - direkter Fakt zum Ziel.
  - Die Schwelle 60 bleibt. Geändert wird nur, was der procd-Beleg zum Score beiträgt.
  - Eine Ursache, die NI selbst nennt, hat immer Vorrang.
- **Master-Entscheidung `service_config_unapplied`:** „unbekannt“ ist für einen Neustart auf dem
  Freigabeweg zulässig, weil der Administrator das Pflicht-Häkchen „Die gespeicherte
  Konfiguration ist die laufende“ setzen muss. Ohne Häkchen gibt es keine Ausführung
  (`config_not_acknowledged`); das bleibt erzwungen und getestet. Ein belegtes „ja,
  unangewendet“ sperrt weiter (Risiko HIGH, Vorabprüfung `saved_config_not_running`). Die
  Vorabprüfung behandelt das schon seit C2 so (E3, `CONFIG_UNKNOWN_CONFIRMABLE`). Neu ist, dass
  die Richtlinie diesen einen Fakt für `service.restart` nicht mehr als fehlend zählt.
  Für alle anderen Aktionen bleibt er Pflicht.
- **Master-Entscheidung `service_dependant_routers`:** Der Fakt wird für einen dnsmasq-Neustart
  aus vorhandenen Daten abgeleitet. Er ist 0, wenn alle diese Bedingungen gelten:
  - Der Router hat sicher keinen aktiven DHCP-Pool.
  - Jeder andere eingeschaltete Router-Eintrag hat einen frischen Poll mit bekannter
    Resolver-Liste (`wan_status.diag_facts.dns_servers`).
  - Kein anderer Router nennt die Adresse dieses Routers als Resolver oder als DHCP-DNS-Option
    (`dhcp_dns_servers`).

  Sonst bleibt er **unbekannt und sperrt**: am Gateway mit Pools immer, und auch dann, wenn ein
  anderer Router diesen Router als Resolver nutzt. Abgeleitet wird nur „keine Abhängigen“. Das
  ist gewollt.
- **Master-Entscheidung `service_dependant_clients`** (nach dem Review, auf Grundlage der
  Nutzer-Entscheidung „Ja, auch ohne Pool“): Ein AP ohne Pool hat keine Leases, der Fakt war
  dort immer unbekannt und machte jeden AP-Vorschlag unmöglich (das Testmodell hatte dem AP die
  Gateway-Leases gelassen). Er gilt jetzt als 0, wenn `service_dependant_routers` als 0
  hergeleitet ist (frischer Poll, Pools sicher 0 bei gelesener DHCP-Konfiguration, kein Nachbar
  verteilt die AP-Adresse als DHCP-DNS-Option) und die eigenen Leases nichts sagen. In jedem
  anderen Fall unbekannt, sperrt. Grenze: Ein Client mit der AP-Adresse als fest eingetragenem
  DNS ist unsichtbar; der Hinweis im Freigabe-Dialog ist TODO (Frontend-Umbau).
- Nicht gelockert werden:
  - die Schwelle;
  - die Belegprüfungen;
  - die Vorabprüfung;
  - der Modus (Standard bleibt „Beobachten“, Ausführung nur nach Freigabe im Panel);
  - der Riegel (`False`).

**Akzeptanzkriterien C2-I:**
- I1: Ein Test zeigt den Weg von Poll-Daten bis zum Vorschlag `service.restart dnsmasq` ohne
  von Hand gesetzte Fakten. **Erreicht** (mit der Erweiterung bis `requires_approval`, I6). Die
  Bausteine sind:
  - Poll-Daten aus dem Router-Modell `tests/full_router_kit.py` (dnsmasq `running=false`);
  - echte Network Intelligence (`net_engine` mit `detect_services`);
  - echte Netzwerkdiagnose (Kette aus dem Poll, HA-Runde mit gemessenem Internet);
  - echte `MemoryFactsProvider` und `PolicyDecider`.
- I2: Ohne HA-Messung, mit `internet` `failed`/`degraded`, mit WAN aus oder mit einer
  Verknüpfung nur über die Zeit entsteht kein Vorschlag.
- I3: Ein AP ohne aktiven Pool, aber mit `enabled` dnsmasq, besteht die Prüfung
  `component_known`. Ein AP mit abgeschaltetem dnsmasq scheitert weiter
  (`service_disabled_on_purpose`); unbekanntes `enabled` sperrt.
- I4: Null Router-Aufrufe durch das Sammeln der Fakten (aufzeichnendes api). Aufrufliste v1492
  und unique_id-Snapshot unverändert.
- I5: `WRITE_PATH_RELEASED` bleibt `False`; keine Änderung an `manifest.json` und `CHANGELOG.md`.
- I6 (Erweiterung): Aus Poll-Daten eines APs entsteht ein **freigabefähiger** Vorschlag. Die
  Richtlinie entscheidet `requires_approval`, der Kandidaten-Datensatz steht auf PROPOSED, und
  die Vorabprüfung auf dem Freigabeweg sperrt die unbekannte Konfiguration nicht. Bei
  geschlossenem Riegel ist er nicht ausführbar. **Erreicht**
  (`test_c2i_an_ap_gets_an_approvable_proposal`). Den Schritt „Prüfen“ → WAITING_APPROVAL mit
  Admin-Sitzung prüfen die Flow-Tests von C2-G/H mit gesetzten Fakten
  (`tests/test_heal_c2_verify_flow.py`), nicht dieser Weg aus Poll-Daten.
- I7: Gegen-Tests ohne Vorschlag bzw. ohne Ausführung:
  - bewusstes `stop` (Dienst verschwindet aus `service list`) erzeugt keinen Vorfall und keinen
    Vorschlag;
  - abgeschalteter dnsmasq sperrt;
  - Gateway mit aktivem Pool sperrt (`service_dependant_routers` unbekannt);
  - ein anderer Router mit diesem AP als Resolver sperrt, ebenso ein deaktivierter
    Router-Eintrag, ein veralteter Nachbar-Poll und eine ungelesene DHCP-Konfiguration;
    ebenso ein Nachbar, der die AP-Adresse per DNS-Option (auch per `tag` oder mehrere Optionen
    in einem Text), per odhcpd-`dns` oder per dnsmasq-`server`/`local` verteilt bzw.
    weiterleitet, eine `serversfile`, eine abweichende `resolvfile`, ein unbekanntes
    Optionsfeld und eine Antwort ohne dnsmasq-Sektion (Review 4); nach einem Lesefehler ist die
    DNS-Abhängigkeit unbekannt;
  - ohne gelesene eigene DHCP-Konfiguration bleiben die abhängigen Clients unbekannt;
  - belegte unangewendete Konfiguration sperrt;
  - fehlendes Häkchen sperrt die Freigabe (`config_not_acknowledged`).

## Problem und Zielverhalten

Self-Healing erkennt, erklärt und schlägt vor, aber es führt nie etwas aus. Jeder Datensatz
bleibt in PROPOSED stehen (`heal_engine.py:1685-1737`, `WRITE_PATH_AVAILABLE = False`
`heal_engine.py:135`, **verifiziert**). Nach C2 kann ein Administrator für **einen** Router, den
er selbst in den Modus „Freigabe“ gestellt hat, einen vorgeschlagenen **Dienst-Neustart**
(`service.restart`, zuerst nur `dnsmasq`) im Panel prüfen lassen, freigeben und ausführen
lassen. Die Engine prüft danach nach festen Regeln, ob der Vorfall gelöst ist. Jeder Schritt
ist auditiert und überlebt einen HA-Neustart ohne doppelte Ausführung. Wenn etwas schiefgeht
(Router weg, HA-Neustart, Ergebnis unklar), wird **nie wiederholt**: Der Router bekommt einen
Hold, der Schutzschalter öffnet, und der Administrator stellt von Hand wieder her.

**Nicht-Ziele:**
- Kein Auto-Heal für schreibende Aktionen. Die Allowlist bleibt auf Risiko ≤ 1 begrenzt
  (`heal_policy` Abschnitt 10.1), `service.restart` hat Risiko 2.
- Keine weiteren Aktionen: `wifi.radio_restart`, `router.reboot`, `config.restore` und
  `interface.cycle` bleiben gesperrt (`heal_catalog.py:316-405`, **verifiziert**).
- Kein Rollback-Mechanismus, kein Watchdog (Q8), kein Wiederherstellen einer Konfiguration.
- Keine neuen Entitäten, Knöpfe, Schalter oder HA-Dienste, also keine neue unique_id.
- Keine Änderung an den Options und der Config-Entry-Version.
- Kein SSH-Weg für das Schreiben.
- Q4 (c), vorhandene Knöpfe nur für Administratoren, gehört nicht zu C2.

## Akzeptanzkriterien

- [ ] **AK1** Nach dem Update ist jeder Router weiter in Observe (E1). Ohne Moduswechsel durch
  einen Administrator erreicht kein Datensatz PREFLIGHT, und es gibt keinen Router-Aufruf.
  Test: Engine-Lauf mit aufzeichnendem api-Objekt, null Schreibaufrufe.
- [ ] **AK2** Nur ein Administrator kann über eine **Browser-Sitzung** (kein Long-Lived-Token,
  E5) Modus, Vorabprüfung, Freigabe, Ablehnen, Abbrechen, Eskalieren, Schutzschalter-Bestätigung
  und Hold-Aufhebung auslösen. Nicht-Admin → 403; Automation/Dienst/Entität → kein Weg vorhanden
  (statischer Test: keine `async_register` für Self-Healing-Dienste, keine Knopf-Entität).
- [ ] **AK3** `service.restart` mit `service=dnsmasq` ruft den Router **genau einmal** mit
  `rc init {name: dnsmasq, action: restart}` auf, und zwar nur, wenn alle der folgenden
  Bedingungen gelten:
  - Router im Modus Freigabe, auch noch bei der letzten Vorabprüfung;
  - erste Vorabprüfung `clear`;
  - Guard-Freigabe gültig (höchstens 15 min) und an `binding_hash` gebunden;
  - letzte Vorabprüfung nach APPROVED `clear`, mit gleichem Fingerabdruck;
  - Guard-Erlaubnis von der Engine eingelöst und verbraucht;
  - Datensatz dauerhaft in EXECUTING geschrieben und zurückgelesen.

  Jede fehlende Bedingung → kein Aufruf, ein fester Fehlercode. Test je Bedingung. Ausdrücklich
  getestet werden außerdem diese Fälle:
  - mit eingeschalteter Sicherung läuft die Ausführung durch (kein falsches `binding_changed`);
  - zweimal Fakten sammeln ohne Änderung ergibt denselben Fingerabdruck;
  - Erlaubnis abgelaufen → Abbruch ohne Aufruf;
  - Admin bricht während der letzten Vorabprüfung ab;
  - Admin stellt zwischen Freigabe und Aufruf auf Observe zurück.
- [ ] **AK4** Eine Wiederholung derselben Freigabe (gleicher `Idempotency-Key`, Doppelklick, zwei
  Tabs) liefert den vorhandenen Datensatz und ruft den Router nie ein zweites Mal auf.
- [ ] **AK5** HA-Neustart in jeder Phase (vor/nach dem dauerhaften Schritt, während des Aufrufs,
  während VERIFYING, auch zwei Neustarts nacheinander in VERIFYING) → kein zweiter Aufruf. Nach
  jeder Unterbrechung ist der Schutzschalter des Schlüssels offen (`unknown`), und der Datensatz
  wird nie gutgeschrieben. Der Endzustand ist MANUAL_RECOVERY_REQUIRED oder ESCALATED mit Hold.
  Das gilt auch dann, wenn die Messung danach gut aussieht: unterbrochen heißt nie `resolved`
  mit Anrechnung. Test mit HAs echtem Store.
- [ ] **AK6** Router weg während des Aufrufs (Timeout, Verbindungsfehler) → `call_result =
  inconclusive` → VERIFYING → nie `resolved` gutgeschrieben, Endzustand mit Hold.
  Router lehnt vor jeder Änderung ab (Permission denied, Not found) → `rejected` → FAILED.
- [ ] **AK7** Nach jedem Endzustand steht das Ergebnis von `heal_escalation.apply_outcome` **im
  selben dauerhaften Schreiben** wie der Endzustand (I-2). Ein Rücklesen ohne den Ausgang ist
  nicht möglich.
- [ ] **AK8** Solange die Engine die Router-Sperre hält, lehnen die vorhandenen Knöpfe und
  Schalter ab (`repair_running`), mit Audit. Damit wird Fall 1 aus Abschnitt 10.3 im Betrieb
  erreichbar. Test mit laufender Engine-Aktion, nicht nur Stellvertreter.
- [ ] **AK9** Jeder Zustandswechsel, jede Guard-Entscheidung und jeder Router-Aufruf steht im
  Audit. Die Einträge enthalten nur Kennungen, Codes und Zähler, keine IP, keinen Hostnamen,
  kein Token. Die Drücke der Knöpfe stehen unter einem eigenen Modulnamen (K1-7).
- [ ] **AK10** Der Tab zeigt den Block `escalation` sowie den Freigabe-Ablauf (Vorabprüfung,
  Rollback-Aussage, Bestätigung) und meldet `write_path: true` ehrlich. Nicht-Admins sehen keine
  Knöpfe.
- [ ] **AK11** Keine neue unique_id (`tests/test_unique_ids_snapshot_v1494.py` unverändert grün),
  keine neue ACL-Version (bei E2 = A), kein zusätzlicher Aufruf im Poll-Pfad (aufgezeichnete
  Aufrufliste `tests/test_wifi_switch_ids_v1492.py` unverändert).

## Befunde im Code (Ist-Stand)

### Was für den Schreibweg schon da ist (verifiziert)

- **Zustandsmaschine:** 17 Zustände, eine Tabelle `TRANSITIONS` (`heal_model.py:477-511`).
  - APPROVED → EXECUTING darf nur die Engine, nur einmal und nur dauerhaft (`:494`).
  - WAITING_APPROVAL → APPROVED darf nur ein Admin (`:490`).
  - PREFLIGHT → APPROVED ist der Auto-Heal-Weg (`:488`).
  - Die Neustartregel steht in `:516-530`.
- **Schreiben vor dem Handeln:** `SelfHealingStore.async_apply_durable` (`heal_store.py:924-1023`)
  schreibt, liest zurück und prüft dabei Hold, Sperre, Schutzschalter, Flotten-Pause, Abklingzeit
  und Versuche (`:966-985`, `:1025-1056`). Es bucht den Versuch im selben Schreiben. Im
  Produktivcode gibt es **keinen Aufrufer**.
- **Katalog:** `service.restart` ist `ready` mit `first_write_release_approval_only`, Risiko 2,
  `service` ∈ {dnsmasq, odhcpd} (`heal_catalog.py:62`, `:280-315`). `EXECUTABLE_IN_RELEASE`
  enthält nur `observe.evaluate` (`:420`). Der Kommentar „C2 adds service.restart here“ steht in
  `:419`.
- **Richtlinie:** `gate` mit Modi, Risiko-3-Sperre und `not_in_release`
  (`heal_policy.py:1333-1385`). Dazu `record_outcome` und `loop_verdict`
  (`heal_policy.py:1535-1750`).
- **Vorabprüfung:** 13 Prüfungen (`heal_preflight.py:103-117`), Ergebnis mit Fingerabdruck und
  Gültigkeit von 120 s (`:121-122`, `:1555-1619`). Die Freigabeprüfung mit `binding_hash` und
  15 min steht in `:1387-1460`. Im Produktivcode nicht aufgerufen, die Engine nutzt
  `UnknownFactsProvider` (`heal_engine.py:515-521`, `:2372`). Die Doku nennt neun Pflichten für C2
  (`docs/self-healing.md:1215-1252`).
- **Nachprüfung:** `heal_verify.py`
  - fünf Klassen;
  - Fristen 600 s bis 3600 s auf der Sicherheitsuhr (`:130-155`);
  - `planned_end` bildet das Urteil auf den Folgezustand ab (`:1916-2005`).

  Nicht angebunden. Das Modell hat **keine Felder** für Vorher-Messung, `attribution`,
  `verdict_key`, `judged_at` (`docs/self-healing.md:3249`, Paket H).
- **Eskalation:** `heal_escalation.apply_outcome` ist ausdrücklich für C2 gebaut
  (`heal_escalation.py:860-883`). Heute leitet die Sicht den Schalter nur ab.
- **Guard (Core):**
  - Aktionsklassen READ/MUTATING/CRITICAL/ACTIVE (`core_models.py:892-906`);
  - eigene Aktionen über `register_action` (`core_guard.py:288-344`);
  - `authorize` und `consume`, einmalig, auf dem Event-Loop (`core_guard.py:348-406`, `:896-973`);
  - Freigabe 15 min, Erlaubnis 5 min, nur im Speicher (`core_models.py:217-218`,
    `core_guard.py:1022-1029`);
  - eine Automation darf nichts CRITICAL anfordern (`core_models.py:1545-1582`);
  - Selbstfreigabe ist erlaubt und wird als `self_approved` auditiert (`core_guard.py:794`).
- **Router-Sperre, Holds, Fremd-Schreiben:** K2 ist gebaut (`heal_guard.py:500`, eingebunden in
  `button.py:205,237,344`, `switch.py:250,273,479,491`, `follow_engine.py:786`).
- **Configuration Manager:** `async_create_backup(router_id, reason=BackupReason.PRE_CHANGE, …)`
  wartet auf das Ende (`config_api.py:2777`, `:1692-1786`). Es braucht `config_backup_enabled`,
  das standardmäßig **aus** ist (`core_models.py:187-188`, `config_api.py:622-628`). Die Grenze
  liegt bei 180 s je Auftrag (`const.py:819`).
- **Audit:**
  - `AuditLog.emit` maskiert `data` (`core_audit.py:422-510`);
  - Präfixe werden registriert (`:307-332`);
  - `self_healing.manual.` liegt heute unter Modul `self_healing` (`heal_guard.py:68-69`, `:412`).
- **Frontend:**
  - Tab `enterprise/selfhealing/` (`SelfHealingView.tsx`), nur GET (`shApi.ts:163-177`);
  - Admin-Erkennung `register.ts:44`;
  - Vorbild für zweistufige Bestätigung im Security-Tab: `useAction` (`securityUi.tsx:94-117`),
    `statusStep` (`securityLogic.ts:198`);
  - Dialog mit Pflicht-Häkchen: `ConfigModal`/`ConfigRestoreCheck.tsx:154-159`.

### Was fehlt (verifiziert)

- Kein `heal_executor.py`, kein `restart_service_typed`, keine schreibende Route
  (`heal_views.py:4-6`, nur GET `:322-461`), kein Aufrufer von `async_apply_durable`.
- `api.control_service` (`api.py:5443-5467`):
  - nimmt **jeden** Dienstnamen und jede Aktion;
  - gibt nur `bool` zurück;
  - fängt nur MethodNotFound/Response ab, Timeout und Verbindungsfehler werfen weiter.

  `rejected` und `inconclusive` (`heal_model.py:318-323`) lassen sich damit nicht unterscheiden.
- **Rechte:** ACL v8 erlaubt `rc` nur `list` (`acl_provisioning.py:141`). Optionale Stufen dürfen
  keine Schreibrechte enthalten (`acl_provisioning.py:723-735`). Der Katalog sagt
  `acl_granted=False`.
- **Vorabprüfung sperrt `service.restart` heute immer:** `config_captured` verlangt
  `service_config_unapplied` (`heal_preflight.py:1249-1260`). Dieser Fakt ist immer unbekannt
  (`heal_config_link.py:63-66`).
- `odhcpd` steht nicht in `DEFAULT_SERVICES` (`const.py:682`), also bleibt `components_known` für
  odhcpd unbekannt.
- Die Engine registriert keine Guard-Aktion `self_healing.*`. `set_settings`
  (`heal_store.py:1400`), `release_hold`, `admin_release_stuck` und `admin_force_release_lock`
  (`heal_store.py:1455-1549`) haben keinen Aufrufer. Damit ist faktisch jeder Router in Observe.
- Zwei Frontend-Tests verbieten jede schreibende Methode im Tab: `shApi.test.mjs:153-158`,
  `:187-201` und die Bundle-Zählung `shBundle.test.mjs:2-22`.
- Code-Texte „ab 1.54.0“: `heal_policy.py:1902`, `heal_catalog.py:419`, `heal_engine.py:134`,
  `heal_preflight.py:38,1440,1650`, `heal_playbooks.py:30,880,963,1207`, `heal_verify.py:1847`,
  `heal_views.py:5`, `heal_escalation.py:27,860`.

### Annahmen

- **A1:** Die vorhandenen Dienst-Knöpfe rufen `rc init` erfolgreich auf. Grund: rpcd gibt der
  root-Anmeldung standardmäßig `write '*'`. Prüfung lesend: `ubus call session access
  '{"ubus_rpc_session":"…","scope":"ubus","object":"rc","function":"init"}'` auf `openwrt`
  (Gateway) und auf einem Dumb-AP, nur mit Freigabe. Alternativ den Audit-Eintrag eines echten
  Drucks lesen.
- **A2:** `session access` darf jede Sitzung für sich selbst aufrufen, ohne eigenes ACL-Recht.
  Prüfung: rpcd-Quelle (`session.c`, Methode `access`) und lesend am Router.
- **A3:** HA lässt im View den Token-Typ der Anfrage erkennen (`KEY_HASS_REFRESH_TOKEN_ID` →
  `refresh_token.token_type`). Prüfung: HA-Quelle der unterstützten Mindestversion (`hacs.json`).
- **A4:** HA erreicht die Router über die IP, nicht über einen Namen, den der Router-eigene
  dnsmasq auflöst. Sonst kann ein dnsmasq-Neustart kurz den Verwaltungsweg treffen. Prüfung:
  Config Entries lesen (Host-Feld), ohne etwas zu ändern.
- **A5:** Ein dnsmasq-Neustart unterbricht DNS und DHCP für wenige Sekunden. Der
  Katalog schätzt die Unterbrechung (`estimated_disruption`). Gemessen wird erst bei der
  Hardware-Probe.

## Komponenten und Datenfluss (Vorschlag)

```mermaid
flowchart TD
  NI["Network Intelligence: Wurzelvorfall"] --> EN["heal_engine: DETECTED→ANALYZED→PROPOSED"]
  PB["heal_playbooks + heal_config_link (HealFactsProvider)"] --> EN
  UI["Tab Self-Healing (Admin, Browser-Sitzung)"] -->|POST preflight| VW["heal_views (POST)"]
  VW --> EN
  EN --> BK["PREFLIGHT: optional Backup PRE_CHANGE (config_api)"]
  BK -->|run_preflight| PF["heal_preflight: 13 Prüfungen"]
  PF -->|clear| WA["WAITING_APPROVAL + Guard-Anfrage der Engine (CRITICAL)"]
  UI -->|POST approve + Idempotency-Key + binding_hash| VW
  VW -->|nur Guard approve| G["core_guard"]
  G --> AP["APPROVED"]
  AP --> LP["letzte Vorabprüfung + Modus, Engine löst ein + consume"]
  LP --> DU["store.async_apply_durable → EXECUTING"]
  DU --> EX["heal_executor (Ticket nur von der Engine)"]
  EX --> API["api.restart_service_typed → ubus rc init"]
  API --> VE["VERIFYING: heal_verify, Fristen 600–3600 s"]
  VE --> END["Endzustand + apply_outcome im selben dauerhaften Schreiben"]
  END --> AU["heal_journal: Audit + Bus-Ereignis"]
```

**Betroffene Dateien (über alle Pakete):**
- Backend: `api.py`, `heal_model.py`, `heal_store.py`, `heal_engine.py`, neu `heal_executor.py`,
  `heal_catalog.py`, `heal_preflight.py`, `heal_views.py`, `heal_guard.py`, `heal_journal.py`,
  `heal_policy.py`, `core_models.py`, `tm_sources.py`, `diagnostics.py`;
- Frontend: `frontend/topology/src/enterprise/selfhealing/*`, `topology_panel.py`, `dist/`;
- Doku: `docs/self-healing.md`, `README.md`, `CHANGELOG.md`, `TODO.md`.

**Poll-Kosten:** keine. Pro Ausführung kommen hinzu: 1 × `session access` (bei der
Vorabprüfung), 1 × `rc init` und, falls die Sicherung an ist, ein Backup-Lauf des Configuration
Managers.

**ACL-Änderung:** keine, wenn E2 = A. Bei E2 = B gilt ACL v9, mit einem rpcd-Neustart auf jedem
Router.

## Entwurf im Einzelnen (Vorschlag)

### 1. Typisierter Router-Aufruf (`api.restart_service_typed`)

- Neue Methode neben `control_service`, die nicht verändert wird. Parameter ist ein **`ServiceName`
  aus der geschlossenen Menge des Katalogs** (`heal_catalog.SERVICE_NAMES`). Die Methode prüft
  selbst noch einmal, mit genauem `str`-Typ und Mitgliedschaft. Ein anderer Wert wirft vor jedem
  Netzwerkzugriff `ValueError`.
- Rückgabe `ServiceCallResult` mit den Feldern `ok` | `rejected` | `inconclusive`, dazu ein fester
  Code. Die Fälle:
  - **`ok`:** ubus-Status 0.
  - **`rejected`:** ubus 2/3/4/6 vor jeder Wirkung (Invalid argument, Method/Object not found,
    Permission denied).
  - **`inconclusive`:** Timeout, Verbindungsabbruch, Token-Erneuerung mitten im Aufruf, unbekannter
    Status. Der Aufruf kann angekommen sein.
- **Kein SSH-Ausweg, kein Retry.** Das gilt auch nicht nach Error 6: Ein Re-Login mit erneutem
  Aufruf wäre ein zweiter Aufruf. Error 6 vor dem Senden heißt neu einloggen, danach genau ein
  Aufruf. Error 6 als Antwort gilt als `rejected`, weil rpcd ohne gültige Sitzung nichts tut
  (**Annahme**, Test gegen das Router-Modell).
- Kurzer, fester Timeout (Vorschlag 15 s). `service_actions[name]` wird gesetzt wie bei
  `control_service`, damit die Dienst-Sensoren den Neustart erkennen.
- Lesend dazu `async_session_access(scope, object, function)` → `True`/`False`/`None`. Damit
  füllt die Vorabprüfung `permissions_present` (A2). Aufgerufen wird es nur bei einer
  Vorabprüfung, nie im Poll.

### 2. Executor (`heal_executor.py`, neu)

- Einzige Stelle, die für Self-Healing schreibend `api` aufruft. Ein statischer Test prüft: Kein
  anderes `heal_*`-Modul importiert `api` oder ruft `restart_service_typed`.
- `ExecutionTicket`: unveränderlich. Bauen kann es nur die Engine über ein modulinternes
  Sentinel, wie bei `ValidatedAction`. Es enthält:
  - `action_id`, Router, `ValidatedAction`;
  - `binding_hash` und den Fingerabdruck der letzten Vorabprüfung;
  - die verbrauchte Guard-Erlaubnis;
  - `write_seq` des dauerhaften Schritts.
- Der Executor prüft das Ticket gegen den Speicher. Datensatz in EXECUTING, `intent_written_at`
  gesetzt, gleiche Bindung, noch kein `call_result`: Erst dann ruft er genau einmal auf. Das
  Ergebnis schreibt er dauerhaft, bevor VERIFYING beginnt.
- Je Aktionstyp eine Funktion aus einer festen Tabelle. Für C2 gilt nur `service.restart` →
  `restart_service_typed`. Jede andere Kennung → `CatalogError`, kein Aufruf.

### 3. Freigabe-Ablauf (wer, wie, Routen)

**Akteure:**
- Der Administrator stellt den Modus um, stößt die Vorabprüfung an, gibt frei, lehnt ab, bricht
  ab, eskaliert, bestätigt den Schutzschalter und hebt Holds auf.
- Die Engine führt aus, prüft nach und schließt ab.
- Automationen, Dienste und Entitäten haben **keinen** Weg.

**Ablauf:**
1. Der Router steht im Modus **Freigabe**: `POST …/v1/settings`, nur `mode` je Router, Werte
   `observe` | `approval`. `auto_heal` lehnt die Route in C2 ab. Guard-Aktion
   `self_healing.settings` ist MUTATING, `admin_user_only`.
2. `POST …/v1/actions/{id}/preflight`, nur aus PROPOSED. Antwort 202, der Rest läuft in der
   Engine:
   1. Der Datensatz geht nach PREFLIGHT.
   2. **Sicherung zuerst** (Abschnitt 4, Schritt 1), damit die neue Version schon im
      Fingerabdruck steht. `backups` zählt zum Fingerabdruck (`heal_preflight.py:512`) und
      dieser zur Bindung (`heal_model.py:1634`). Eine Sicherung erst nach der Freigabe endete
      deshalb **immer** in `binding_changed` (Befund des Planner-Reviews).
   3. Echte Fakten sammeln über `HealFactsProvider` (Playbooks, Config-Link, Security, Sammler
      aus dem Speicher, `session access`).
   4. `run_preflight` ausführen:
      - `blocked` → CANCELLED mit den Gründen. Ein neuer Vorschlag entsteht beim nächsten Takt.
      - `clear` → WAITING_APPROVAL. **Die Engine** legt die Guard-Anfrage
        `self_healing.service.restart` an (CRITICAL, Prüfsumme = `binding_hash`).
3. Der Tab zeigt:
   - Plan, Risiko und Unterbrechung;
   - die Rollback-Aussage `applies_saved_config_no_undo_manual_if_not_back`;
   - den Sicherungsverweis;
   - die Vorabprüfung mit Restgültigkeit.

   Zum Freigeben gibt es einen Dialog mit Pflicht-Häkchen „Mir ist klar: kein automatisches
   Zurück, bei Fehlschlag stelle ich von Hand wieder her“. Bei E3 = A kommt ein zweites Häkchen
   für „gespeicherte Konfiguration wird wirksam (nicht geprüft)“ dazu.
4. `POST …/v1/actions/{id}/approve` mit Rumpf `{binding_hash, preflight_fingerprint,
   acknowledged: [...]}` und Kopfzeile `Idempotency-Key` (24 h, `heal_store`-Idempotenz).
   Ablauf:
   - **Die Route ruft nur `guard.approve`** (Selbstfreigabe erlaubt und auditiert,
     `core_guard.py:794`);
   - WAITING_APPROVAL → APPROVED (Akteur admin);
   - danach löst **die Engine** die Freigabe ein und führt aus (APPROVED → EXECUTING darf nur
     die Engine). Nur wer die Anfrage gestellt hat, darf einlösen (`core_guard.py:636`,
     `core_models.py:3887`). Deshalb muss es die Engine sein, die angefragt hat. Ein Einlösen in
     der Route würde abgelehnt.

   Die Antwort kommt sofort mit dem Datensatz (202). Den Fortschritt liest der Tab über
   `actions/{id}`.
   **Abweichung vom Entwurf** (`docs/self-healing.md` Abschnitt 6): **keine eigene Route
   `…/execute`**. Freigeben heißt ausführen lassen. Das ist eine Angriffsfläche weniger und ein
   Zustand weniger, der eine Freigabe ohne Ausführung bis zum Ablauf offen hält.
5. Weitere Routen: `…/reject`, `…/cancel` (bis APPROVED), `…/escalate` (aus PROPOSED,
   WAITING_APPROVAL, VERIFYING, FAILED), `…/breaker/acknowledge` (Schlüssel aus dem Datensatz,
   nie frei), `…/holds/release` (Router oder Flotte), `…/stuck/release`.

   Jede dieser Routen ist eine eigene Guard-Aktion (MUTATING, `admin_user_only`) und entspricht
   einer vorhandenen Store-Funktion.

**Gemeinsame Regeln für alle POST-Routen:**
- Reihenfolge wie bei den GET-Routen: 401, 403, 410, 503.
- **Zusätzlich 403 `token_type_not_allowed` bei einem Long-Lived-Token** (E5, A3).
- Rumpf höchstens 8 KiB, nur bekannte Schlüssel, Kennungen nach Muster, keine freie Zeichenkette,
  die den Router erreicht.
- Fehler wiederholen nie die Eingabe. `Cache-Control: no-store`.

### 4. Letzte Vorabprüfung, Sicherung und Ausführung (Engine)

Die Schritte verteilen sich auf zwei Zeitpunkte. Alles läuft auf der Sicherheitsuhr.

**In PREFLIGHT** (vor der Freigabe):
1. **Sicherung, wenn möglich:**
   - **Option `config_backup_enabled` an:** `async_create_backup(router_id, reason=PRE_CHANGE,
     actor=module)`. Die 180 s gelten nur fürs Sammeln (`config_api.py:1752-1768`); davor können
     die Flotten-Warteschlange und bis zu 5 min Router-Sperre liegen (`config_api.py:977`,
     `core_models.py:222`). Deshalb gilt eine **Gesamtfrist** mit `asyncio.timeout`
     (Vorschlag 420 s) um den ganzen Aufruf. Der `BackupRef` kommt in den Datensatz.
   - **Fehlschlag oder Zeitüberschreitung:** CANCELLED (`backup_failed`).
   - **Option aus:** Kein Backup. Der Datensatz trägt `backup: not_available`, und der Dialog
     zeigt es.

   Begründung: Die Sicherung macht die gespeicherte Konfiguration, die der Neustart in Kraft
   setzt, nachweisbar und für eine manuelle Wiederherstellung greifbar. Ein Rollback ist sie
   nicht.
2. Danach Fakten sammeln und erste Vorabprüfung (Abschnitt 3, Schritt 2).

**Nach APPROVED** (Engine, ohne längere Wartezeiten dazwischen):
3. **Letzte Vorabprüfung:** Fakten neu sammeln und `run_preflight` mit `approval` ausführen.
   - Fingerabdruck **oder** Bindung anders → CANCELLED `binding_changed`, neu vorschlagen.
     Flüchtige Fakten zählen nicht zum Fingerabdruck (`VOLATILE_FACTS`,
     `heal_preflight.py:524-547`).
   - Eine Freigabe aus der Zeit vor einem HA-Neustart gilt nie (Doku 7.1, Pflicht 9).
   - Zusätzlich den **wirksamen Modus** neu prüfen (`gate_for_router`). Ein Admin, der zwischen
     Freigabe und Aufruf auf Observe zurückstellt, stoppt die Ausführung. `async_apply_durable`
     prüft den Modus nicht (`heal_store.py:963-987`).
4. **Guard einlösen (`authorize` mit der Freigabe) und sofort `consume`** auf dem Event-Loop,
   direkt vor Schritt 5. Die Erlaubnis lebt 5 min und gilt einmal. Zwischen `consume` und dem
   Router-Aufruf liegt nur der dauerhafte Schritt.
5. **`async_apply_durable` → EXECUTING.** Dabei prüft der Speicher Hold, Sperre, Schalter, Pause,
   Abklingzeit und Versuche und bucht den Versuch.
   - Ergebnis nicht `ok`: kein Aufruf, CANCELLED mit dem Code des Speichers.
   - Hat ein Admin inzwischen abgebrochen (`TransitionError`, `heal_store.py:953`): kein Aufruf.
     Die verbrauchte Erlaubnis verfällt ungenutzt, das Audit meldet `consumed_unused`.
6. **Executor ruft auf.** Das `call_result` wird dauerhaft geschrieben, dann geht der Datensatz
   nach VERIFYING (oder bei `rejected` nach FAILED).

Zur Gültigkeit: Die erste Vorabprüfung muss beim **Freigeben** nicht mehr frisch sein. Maßgeblich
ist die Freigabe (höchstens 15 min, an die Bindung gebunden) und die letzte Vorabprüfung nach
APPROVED. So hat der Admin für den Dialog bis zu 15 min.

### 5. Nachprüfung, Schleifenschutz, Eskalation

- Für die Werte aus Paket H bekommt das Modell neue Felder im Datensatz: Vorher-Messung,
  `attribution`, `final`, `escalate`, `credited_to_action`, `verdict_key`, `verify_binding`,
  `verify_started_at`, `judged_at`. Das ist Store-Minor 3, nur hinzugefügt.
- Die Engine plant die Prüfung mit `async_call_later` auf der Sicherheitsuhr. Ablauf:
  1. erste Prüfung frühestens nach 600 s;
  2. weitere Takte, bis `planned_end` endgültig ist, höchstens 3600 s;
  3. der Endzustand folgt `planned_end` (`heal_verify.py:1916-2005`).
- **Endzustand und `apply_outcome` in einem dauerhaften Schreiben** (I-2, AK7). Dafür bekommt
  `async_apply_durable` eine Variante für Endzustände, die `LoopState` aus `apply_outcome`
  mitnimmt.
- Danach gilt: Ein offener Schutzschalter sperrt jeden weiteren Versuch, bis ein Admin bestätigt
  (I-1 bleibt: kein Halb-offen nach Zeit). Flotten-Pause nach 3 zählenden Fehlschlägen in 24 h.
- **Schleifenschutz doppelt:** Die Engine fragt `loop_verdict` und `escalation.verdict` vor dem
  dauerhaften Schritt. Der Speicher prüft beim Schritt noch einmal (zweite Linie).
- **Wiederanlauf nach HA-Neustart:** Die Neustartregel macht aus EXECUTING und VERIFYING ein
  VERIFYING mit `interrupted`. C2 ergänzt, dass die Engine nach dem Laden für solche Datensätze
  die Prüfung **wieder plant**, nur zum Urteilen. Sie wird nie ausgeführt, nie wird ein Versuch
  gebucht. Ohne Vorher-Messung urteilt `planned_end` `cannot_tell` → MANUAL_RECOVERY_REQUIRED +
  Hold `outcome_unknown`.

### 6. Wartungsmodus, Hold, Router-Sperre, alte Knöpfe

- Wartung von Network Intelligence bzw. ein eigenes `service`-Fenster für `dnsmasq` hat diese
  Wirkung:
  - **Überholt seit C2-D2:** Sie sperrt auch auf dem Freigabeweg. Stand davor:
  - Die Vorabprüfung `maintenance_window_ok` ist auf dem Freigabeweg nicht kritisch
    (`heal_preflight.py:1039-1060`, **verifiziert**).
  - **Vorschlag:** Der Freigabe-Dialog zeigt die Wartung deutlich an.
  - Auto-Heal gibt es ohnehin nicht.
  - Fenster anlegen und beenden gehört **nicht** zu C2. Die Wartung kommt von Network
    Intelligence.
- **Hold:** Jeder Schritt zum Schreiben ist gesperrt (`HOLD_BLOCKED_STATES`). Ein Admin hebt ihn
  über die neue Route auf und gibt dabei einen Grund an.
- **Router-Sperre:** Die Engine nimmt sie ab EXECUTING bis zum Endzustand. Die vorhandenen Knöpfe
  und Schalter laufen über `heal_guard` und werden in dieser Zeit abgelehnt (AK8). Q4 (c) bleibt
  offen, ebenso der Knopf „Updates prüfen“ ohne Wächter (DECIDED PR #85).

### 7. Audit

- Guard-Aktionen werden beim Binden der Engine registriert:
  - `self_healing.service.restart` (CRITICAL);
  - `self_healing.settings`, `self_healing.reject`, `self_healing.cancel`,
    `self_healing.escalate`, `self_healing.breaker_ack`, `self_healing.hold_release`,
    `self_healing.stuck_release` (MUTATING, `admin_user_only`);
  - `self_healing.preflight` (ACTIVE, Rate-Limit 1 je Router und 30 s).
- Zusätzlich gilt das K1-Audit je Zustandswechsel (`heal_journal.py:116-120`). EXECUTING steht im
  Sicherheitsring. Die Kennung des Router-Aufrufs, `call_result` und der Code kommen in `data`.
- **K1-7:** Die manuellen Drücke bekommen den Modulnamen `self_healing_manual`, mit eigener
  Quote im Sicherheitsring und eigenem Anteil im allgemeinen Ring. Dafür werden die Ringgrößen
  angepasst (**Vorschlag**, im Paket gegen `core_models.py:229-252` prüfen):
  - allgemeiner Ring 1100 → 1200, acht Anteile zu 100, Core 400 (K1-2);
  - Sicherheitsring: `SECURITY_MODULE_MAX_EVENTS` (heute 500, `core_models.py:238`) auf
    8 × 100 = 800, sonst teilen sich acht Module 500.
- **K1-4:** `self_healing.` kommt in `core_models.MODULE_EVENT_PREFIXES`. **Folge (Befund des
  Planner-Reviews):** Danach wirft `core_audit.py:399-403` für `self_healing.manual.` unter
  einem anderen Modul. Die Drücke werden deshalb in **`self_healing_manual.`** umbenannt.
  Betroffen sind `heal_guard.py:69-70`, die Zuordnung in der Time Machine
  (`tm_sources.py:650-653`), `tests/test_heal_guard_buttons_v1530.py` und
  `tests/test_heal_events_audit_v1530.py`. Die beiden Tests werden **bewusst** angepasst, das
  ist im PR zu begründen. Alte Audit-Einträge mit dem alten Präfix bleiben lesbar: Die Time
  Machine ordnet beide Präfixe zu.
- **K1-6:** Das Security-Veto sperrt erst ab Schwere `warning` (entschieden für das
  Schreib-Release).

### 8. Rückweg (pro Aktion und pro Release)

- **Pro Aktion:** Es gibt kein automatisches Zurück.
  - Kommt dnsmasq nicht wieder: Hold. Der Tab zeigt den Sicherungsverweis und den Handgriff:
    Gespeicherte Konfiguration prüfen und `/etc/init.d/dnsmasq restart` bzw. eine Wiederherstellung
    über den Configuration Manager ausführen, beides durch den Nutzer.
- **Pro Release:**
  - Modus aller Router zurück auf Observe. Das macht ein Admin in der UI. Ein Downgrade liest den
    Store 1.3 nicht, deshalb **muss** C2-B die Minor-Migration so bauen, dass ein älterer Stand
    die zusätzlichen Felder ignoriert. HAs Store lehnt eine höhere Minor-Version nicht ab
    (**Annahme**, prüfen in `homeassistant/helpers/storage.py` der Mindestversion). Sonst gilt
    `store_lost` → Flotten-Hold 24 h, die sichere Richtung.
  - Als Notbremse schaltet `self_healing_enabled = aus` das Modul flottenweit ab.

### 9. Offene Fragen aus Abschnitt 16, wie C2 sie behandelt

| # | Behandlung in diesem Plan |
|---|---|
| Q3 | E2 |
| Q5, Q6 | bleiben streng: gesperrt (Nicht-Ziel), keine Entscheidung nötig für C2 |
| Q7 | bleibt: Auto-Heal nur Risiko ≤ 1, kein schreibendes Auto-Heal in C2 |
| Q8 | kein Watchdog (Nicht-Ziel) |
| Q9 | unverändert bis zu einem Wiederherstellungs-Ausführer; C2 ändert Playbook F nicht |
| K1-1 | bleibt über `core_audit`; eigene Time-Machine-Art später (nicht C2) |
| K1-4 | C2-F |
| K1-5 | C2-B (Zähler `evicted_terminal` im Store-Minor 3) |
| K1-6, K1-7 | C2-C bzw. C2-F |
| I-1 | bleibt: kein Halb-offen nach Zeit |
| I-2 | C2-D2 (AK7) |

## Sicherheit

### Risikoauslöser des Skills, einzeln

- **rpcd-ACL und `ACL_VERSION`:**
  - **E2 = A (Empfehlung):** keine Änderung. `ACL_VERSION` bleibt 8. Die Vorabprüfung fragt das
    Recht über `session access` (`permissions_present` `unknown` → gesperrt).
  - **E2 = B:** Es braucht ACL v9 mit `rc: ["init"]` im Schreib-Abschnitt.
    - rpcd-ACLs können **nicht nach Parameter einschränken**: `rc init` erlaubt jeden Dienst und
      jede Aktion, auch `firewall stop`.
    - Ein Deploy startet rpcd auf jedem Router neu.
    - `_forbidden_optional_right` müsste gelockert werden (`acl_provisioning.py:723-735`).

    Diese Variante erweitert die Rechte also, statt sie zu begrenzen.
- **Neue ubus-/SSH-Aufrufe:** Es gibt zwei neue ubus-Aufrufe, beide außerhalb des Polls:
  `rc init` (schreibend, nur Executor) und `session access` (lesend, nur Vorabprüfung). Kein SSH.
  Tests:
  - neue Aufrufliste je Ausführung;
  - `tests/test_wifi_switch_ids_v1492.py` unverändert;
  - Router-Modell `tests/full_router_kit.py` um `rc init` (Status 0/6/Timeout) und
    `session access` ergänzen.
- **Options-Struktur, Config-Entry-Version:** keine Änderung. Der Modus je Router liegt im
  heal-Speicher (`set_settings`), nicht in den Options.
- **unique_ids/Registry:** keine neue Entität. Der Snapshot-Test bleibt unverändert grün (AK11).
  Ein statischer Test hält fest: kein Knopf, kein Schalter, kein Dienst für Self-Healing.
- **Diagnostics/Logs/Notifications:**
  - `diagnostics["self_healing"]` meldet `write_path: true`, `release_mode: approval_available`
    und Zähler der Ausführungen und Ausgänge. Weiterhin keine Router-, Aktions- oder Entry-IDs
    (`diagnostics.py:670-677`).
  - Logs nennen nur Typ und Code, nie Host oder Token.
  - Das Bus-Ereignis bleibt ohne Adressen.
  - Notifications: keine neuen (Reparaturhinweise sind Nicht-Ziel). **Vorschlag:** Später ein
    HA-Repair bei MANUAL_RECOVERY_REQUIRED, als eigenes Paket.
- **Logik über mehrere Router:** Höchstens eine Aktion gleichzeitig in der Flotte (`LoopLimits`),
  die Flotten-Pause bleibt. Ein dnsmasq-Neustart am Gateway trifft die Clients aller APs. Darum
  `components_known` streng und ausführbar zuerst nur `dnsmasq` (E4).

### Missbrauchswege und Gegenmaßnahmen

| Weg | Gegenmaßnahme |
|---|---|
| Automation oder Skript mit **Long-Lived-Token eines Admins** gibt frei | E5: schreibende Routen nur mit Browser-Sitzung (Token-Typ `normal`), sonst 403. Zusätzlich verlangt die Freigabe `binding_hash` und `preflight_fingerprint` aus einem frischen GET. Ein blindes Wiederholen scheitert an der Gültigkeit von 120 s |
| Nicht-Admin, Automation-Kontext, HA-Dienst | 403 vor allem anderen. Guard prüft den Akteur gegen `hass.auth` neu und lehnt CRITICAL im Automationskontext ab (`core_models.py:1545-1582`). Es gibt keinen Dienst |
| Wiederholte oder doppelte Freigabe | `Idempotency-Key` (24 h), einmalige Guard-Erlaubnis, EXECUTING nur einmal (Modell) |
| Zustand ändert sich zwischen Freigabe und Ausführung | letzte Vorabprüfung + `binding_hash` → `binding_changed`, neu vorschlagen |
| Eingeschleuste Parameter (Dienstname `firewall`, `; reboot`) | geschlossene Menge im Katalog, erneute Prüfung in `ValidatedAction`, Ticket und `restart_service_typed`, kein SSH. Router-Antworten werden nie als Befehl genutzt |
| CSRF | Annahme: HA-API nutzt Bearer-Token, keine Cookie-Session → nicht anwendbar. In C2-E belegen |
| Gefälschter Vorfall treibt Neustarts | Schutzschalter nach 1 Fehlschlag, 2 Versuche/24 h, Abklingzeit 30 min, Flotten-Pause, Freigabe durch einen Menschen je Aktion (E3/E4) |
| Panel für alle geöffnet | schreibende Routen ignorieren `_panel_open_to_all`, immer nur Admins |
| Reparatur verdeckt Angriffsspuren | Security-Veto ab `warning` sperrt das Schreiben, Audit im Sicherheitsring |

### HA-Neustart mitten in einer Aktion

| Zeitpunkt | Ergebnis |
|---|---|
| vor dem dauerhaften Schritt (APPROVED) | Neustartregel: CANCELLED, Freigabe `invalidated`, kein Aufruf |
| dauerhafter Schritt geschrieben, Aufruf nicht gesendet | VERIFYING `interrupted` → Prüfung ohne Wirkung → MANUAL_RECOVERY_REQUIRED + Hold. Streng, weil unklar ist, ob gesendet wurde |
| Aufruf gesendet, Ergebnis nicht geschrieben | wie oben, `call_result` unbekannt → nie gutgeschrieben |
| VERIFYING | Selbstschleife einmal, Prüfung neu geplant, Urteil nach `planned_end` |

In allen Fällen wird nie erneut ausgeführt, und der Schutzschalter ist offen (aus dem Datensatz
abgeleitet und mit C2 gespeichert).

### Router offline mitten in der Aktion

- Timeout oder Verbindungsabbruch beim Aufruf: `inconclusive` → VERIFYING. Bleibt der Router weg,
  ist der Poll veraltet, die Fakten sind unbekannt, und `planned_end` liefert `cannot_tell` nach
  höchstens 3600 s → MANUAL_RECOVERY_REQUIRED + Hold.
- Verlust des Verwaltungswegs nach 120 s → `new_fault` → ESCALATED + Hold.
- Kein Wiederholen, keine Folgeaktion.

## Alternativen

| Option | Vorteile | Nachteile |
|---|---|---|
| A: ein großer PR „C2“ | ein Review | > 3000 Zeilen, Review kaum gründlich, ACL/Store/UI gemischt |
| **B: acht Pakete mit eigenem PR (Empfehlung)** | je Paket ein klarer Risikoauslöser, Review schaffbar, die frühen Pakete ändern für Benutzer nichts | mehr PRs, Reihenfolge wegen gleicher Dateien (`heal_engine.py`) zwingend |
| C: zuerst Auto-Heal für lesende Aktionen, Schreiben später | weniger Risiko | löst die Aufgabe C2 nicht |

**Empfehlung:** B. Wie bei B–L2 gilt: ausführbar wird erst mit C2-D2 (setzt
`EXECUTABLE_IN_RELEASE`), erreichbar erst mit den Routen (C2-E), sichtbar erst mit dem Tab
(C2-G).

## Risiken und Kompatibilität

- **R1 Falscher Erfolg:** Ein Neustart „hilft“ scheinbar, weil die Störung ohnehin verging.
  Gegenmaßnahme: Paket-H-Regeln (`cleared_by_itself`, Wirkung muss gesehen sein).
- **R2 Gespeicherte, nicht laufende Konfiguration wird live:** Dieser Fakt ist unbekannt (E3).
  Gegenmaßnahme: Häkchen im Dialog, Sicherung vorher, Hold bei Fehlschlag.
- **R3 dnsmasq am Gateway weg:** DNS und DHCP fallen für die ganze Flotte aus. procd startet einen
  abgestürzten Dienst neu, aber nicht bei einem Konfigurationsfehler. Gegenmaßnahme: manuelle
  Wiederherstellung, Hold. A4 prüfen (Verwaltungsweg ohne DNS).
- **R4 Rechte:** Fehlt der root-Anmeldung `rc/init`, wird der Aufruf `rejected`. Das ist sauber,
  zählt aber als Fehlschlag (Schutzschalter). Gegenmaßnahme: `session access` in der
  Vorabprüfung, dann `unknown`/`fail` statt Aufruf.
- **R5 Uhrsprung:** Ein großer Rückstand der Wanduhr sperrt jede Freigabe dauerhaft
  (`docs/self-healing.md` 7.1). Das ist die sichere Richtung. Abhilfe im Store-Minor 3
  (C2-B, optional): Abstand beim Start festhalten.
- **R6 Store-Migration 1.2 → 1.3 und Downgrade:** Siehe Abschnitt Rückweg. Eine Rundreise mit dem
  echten Store wird getestet.
- **R7 Guard-Freigaben leben nur im Speicher:** Ein HA-Neustart verwirft offene Freigaben. Das ist
  gewollt (Neustartregel).
- **R8 Frontend-Tests:** Die Tests sperren POST bewusst. Sie werden nur gezielt gelockert: genau
  eine neue Datei `shWriteApi.ts` mit einer Allowlist der Pfade, und die Bundle-Zählung wird neu
  festgelegt. Ein Test verbietet POST in allen anderen Dateien des Tabs.
- **R9 Versionstexte „1.54.0“** in Code, Doku und UI (Fundstellen oben): C2-H ersetzt sie.
- **HA-Floor:** keine neue HA-API außer dem Token-Typ (A3) und `async_call_later` (vorhanden).
- **OpenWrt:** `rc init` gibt es ab 19.x in procd-Systemen (**Annahme**). Auf einem Dumb-AP ist
  dnsmasq oft aus. Dann gilt `components_known`/`service_running` → kein Vorschlag.

## Arbeitspakete

Alle Pakete: eigener Branch `feature/self-healing-c2-<x>` von aktuellem `origin/main`, eigener
PR, `scripts/checks.py` grün, **unabhängiges Review ohne offene P0/P1** (G4), Merge erst nach
grüner CI und ausdrücklicher Freigabe. Keine Versionsnummer, kein CHANGELOG-Eintrag vor C2-H.

| ID | Rolle | Inhalt | Dateien | Hängt ab von | Aufwand | Definition of Done |
|---|---|---|---|---|---|---|
| **C2-A** | OpenWrt | `restart_service_typed` mit `ServiceCallResult`, `async_session_access`, Router-Modell erweitert. Noch kein Aufrufer | `api.py`, `tests/full_router_kit.py`, neu `tests/test_api_service_typed_c2.py` | – | M | ok/rejected/inconclusive je ubus-Status, Timeout, Verbindungsfehler, Error 6. Fremder Name → kein Netzwerkzugriff. Aufrufliste v1492 und unique_id-Snapshot unverändert |
| **C2-F** | HA | K1-7 eigener Audit-Modulname `self_healing_manual` mit Präfix `self_healing_manual.`, Ringgrößen beider Ringe, K1-4 Präfixe | `heal_guard.py`, `core_models.py`, `tm_sources.py`, `core_audit.py` (nur falls nötig), `tests/test_heal_guard_buttons_v1530.py`, `tests/test_heal_events_audit_v1530.py` (bewusst angepasst) | – | M | Drücke unter eigenem Modul, Quoten beider Ringe getestet, Verdrängung durch Drücke trifft die Engine-Einträge nicht, alte Einträge mit `self_healing.manual.` bleiben in der Time Machine zugeordnet |
| **C2-B** | HA | Store-Minor 3: Nachprüfungsfelder, `BackupRef`-Nutzung, `evicted_terminal` (K1-5), dauerhafter Endzustand mit `apply_outcome` (I-2), optional Uhr-Abstand (R5). Migration 1.2 → 1.3 | `heal_model.py`, `heal_store.py`, Tests | – | L | Rundreise jedes neuen Felds, Migration aus 1.2, Downgrade-Verhalten belegt, Zufallstests der Neustartregel weiter grün, kein Aufrufer |
| **C2-C** | HA | Faktenquelle anbinden: `HealFactsProvider` aus Playbooks, Config-Link, Preflight-Sammler; Security-Veto ab `warning` (K1-6). **Weiter nur Observe**, `plans` zeigt echte Sperrgründe | `heal_engine.py`, `heal_preflight.py` (nur Anschluss), `heal_policy.py` (Veto, um `:458`), Tests | – | M | `plans` nennt echte Gründe statt `no_write_path`/unknown. Null Router-Aufrufe (aufzeichnendes api). `config_captured` bleibt streng bis E3 umgesetzt |
| **C2-D1** | HA | `heal_executor.py`, Ticket, Engine-Einstiege für die Routen (preflight, approve, reject, cancel, escalate, Holds, Schalter, Modus), Ablauf PREFLIGHT (mit Sicherung) → WAITING_APPROVAL → APPROVED → letzte Vorabprüfung → Einlösen/`consume` → EXECUTING → Aufruf → VERIFYING/FAILED, Guard-Aktionen, Audit-Inhalte (`call_result`) in `heal_journal.py`, E3/E4. **`EXECUTABLE_IN_RELEASE` und `WRITE_PATH_AVAILABLE` bleiben unverändert**, ausführbar nur im Test über einen Schalter der Testumgebung | neu `heal_executor.py`, `heal_engine.py`, `heal_preflight.py`, `heal_journal.py`, Tests | C2-A, C2-B, C2-C | L | AK3, AK4 (Engine-Seite), AK6, AK8 als Tests. Statischer Test: nur der Executor ruft `restart_service_typed`. Im Produktivpfad weiter null Router-Schreibaufrufe |
| **C2-D2** | HA | VERIFYING mit `heal_verify` und Fristen, Wiederanlauf nach Neustart, Endzustand mit `apply_outcome` in einem dauerhaften Schreiben, **dann** `EXECUTABLE_IN_RELEASE += service.restart` und `WRITE_PATH_AVAILABLE = True`, Diagnose `write_path` | `heal_engine.py`, `heal_catalog.py`, `diagnostics.py`, Tests | C2-D1 | M | AK5, AK7 als Tests mit echtem Store (Neustart in jeder Phase, zwei Neustarts in VERIFYING). Erst dieses Paket macht den Schreibweg erreichbar |
| **C2-E** | HA | schreibende Routen (settings, preflight, approve, reject, cancel, escalate, breaker/acknowledge, holds/release, stuck/release), Token-Typ-Prüfung (E5), Idempotenz. Ruft nur die Engine-Einstiege aus C2-D1 | `heal_views.py`, Tests | C2-D2 | M | AK2, AK4, 401/403/410/503/400-Reihenfolge, 8 KiB, unbekannte Schlüssel, Long-Lived-Token 403, CSRF-Befund dokumentiert |
| **C2-G** | Frontend | Tab: Block `escalation`, Freigabe-Ablauf (zweistufig, Pflicht-Häkchen), Modus je Router, Holds/Schalter bestätigen, Hinweis oben ehrlich. `shWriteApi.ts`, Tests gezielt gelockert, Bundle neu, `_PANEL_VERSION` neu | `frontend/topology/src/enterprise/selfhealing/*`, `dist/topology-bundle.js`, `topology_panel.py` | API-Vertrag aus C2-E | L | AK10. `node --test` grün, Nicht-Admin ohne Knöpfe, POST nur in `shWriteApi.ts`, Handy-Ansicht geprüft (Screenshot) |
| **C2-H** | Doku/Release | `docs/self-healing.md` (Abschnitte 1, 6, 7, 10–16), README, CHANGELOG, TODO, Versionstexte „1.54.0“ ersetzen, Gesamtprüfung, Release-PR | Doku, Texte in `heal_*.py`, `manifest.json` | alle | M | G5. Volle Testläufe, Upgrade-Pfad 1.58.x → neu getestet, Validierungslücken benannt |

**Reihenfolge und Parallelität (gleiche Dateien nie parallel):**
- **Welle 1, parallel:** C2-A (`api.py`), C2-F (`heal_guard.py`, `core_models.py`,
  `tm_sources.py`), C2-B (`heal_model.py`, `heal_store.py`) und C2-C (`heal_engine.py`,
  `heal_preflight.py`, `heal_policy.py`). Die vier haben keine gemeinsame Datei, geprüft im
  Planner-Review. `heal_guard.py` importiert nur `const` (`heal_guard.py:57-60`). Bei zu wenig
  Review-Kapazität gilt die Reihenfolge A → B → C → F.
- **Welle 2:** C2-D1 nach A, B, C (berührt `heal_engine.py` und `heal_preflight.py` wie C2-C →
  nie parallel).
- **Welle 3:** C2-D2 nach C2-D1 (gleiche Datei `heal_engine.py`).
- **Welle 4:** C2-E nach C2-D2. C2-G darf **parallel zu C2-E** laufen (disjunkte Dateien), sobald
  der Routen-Vertrag aus Abschnitt 3 im C2-E-PR festgeschrieben ist. Gemergt wird C2-G erst nach
  C2-E.
- **Welle 5:** C2-H, dann Hardware-Probe (unten), dann Release-Freigabe.

**Sperren wegen paralleler Arbeit (Stand 2026-12-06):** Parallel laufen ein Fix an `switch.py`
und `follow_*.py` (PR folgt) und ein Fix am Frontend.
- **C2-F startet erst nach dem Merge des `switch.py`/`follow_*`-Fixes.** C2-F ändert diese Dateien
  zwar nicht selbst. Es ändert aber `heal_guard.py`, und dessen `async_manual_action` wird aus
  `switch.py:250,273,479,491` und `follow_engine.py:786` aufgerufen. Außerdem passt es Tests der
  Knopfdrücke an. Auf dem gemergten Stand prüfen, ob sich dort Aufrufstellen geändert haben.
- **C2-G startet erst nach dem Merge des Frontend-Fixes.** Es baut das Bundle neu
  (`dist/topology-bundle.js`) und setzt `_PANEL_VERSION` (`topology_panel.py`). Beides
  überschneidet sich zwangsläufig mit jedem anderen Frontend-PR.
- **C2-A, C2-B, C2-C, C2-D1, C2-D2, C2-E** berühren weder `switch.py`, `follow_*.py` noch das
  Frontend. Vor dem Start von C2-A trotzdem prüfen, ob der `switch.py`/`follow_*`-Fix `api.py`
  ändert. Wenn ja, startet C2-A erst nach dessen Merge.
- **C2-H** ändert `heal_*.py`-Texte und Doku und läuft als letztes Paket ohnehin allein.

**Je Paket: Dateien, Akzeptanzkriterien, Tests, nicht parallel zu**

| Paket | Dateien (abschließend; neue Dateien markiert) | AK | Tests (neue Dateien, dazu immer alle `tests/test_heal_*_v1530.py`) | Nicht parallel zu |
|---|---|---|---|---|
| C2-A | `api.py`, `tests/full_router_kit.py`, neu `tests/test_api_service_typed_c2.py` | AK11 (Aufrufliste/unique_ids), Vorstufe zu AK3/AK6 | `test_api_service_typed_c2.py`; unverändert grün: `test_wifi_switch_ids_v1492.py`, `test_unique_ids_snapshot_v1494.py`, `test_api.py` | jedem PR, der `api.py` oder `tests/full_router_kit.py` ändert |
| C2-B | `heal_model.py`, `heal_store.py`, neu `tests/test_heal_c2_store.py` | Vorstufe zu AK5/AK7 (Felder, dauerhafter Endzustand) | `test_heal_c2_store.py` (Rundreise, Migration 1.2 → 1.3 mit echtem Store, Downgrade, `evicted_terminal`); unverändert grün: `test_heal_model_v1530.py`, `test_heal_store_v1530.py` | C2-D1 und C2-D2 (lesen das neue Modell) |
| C2-C | `heal_engine.py`, `heal_preflight.py`, `heal_policy.py`, neu `tests/test_heal_c2_facts.py` | AK1 (null Router-Aufrufe, weiter Observe) | `test_heal_c2_facts.py` (echte Sperrgründe in `plans`, Veto ab `warning`, aufzeichnendes api ohne Aufruf, stabiler Fingerabdruck bei zweimal Sammeln) | C2-D1, C2-D2 (gleiche Dateien) |
| C2-F | `heal_guard.py`, `core_models.py`, `tm_sources.py`, ggf. `core_audit.py`, `tests/test_heal_guard_buttons_v1530.py`, `tests/test_heal_events_audit_v1530.py`, neu `tests/test_heal_c2_audit_module.py` | AK9 (eigener Modulname, Präfixe) | `test_heal_c2_audit_module.py` (Quoten beider Ringe, Verdrängung, alte Präfixe in der Time Machine) | Fix an `switch.py`/`follow_*.py` (erst nach dessen Merge); jedem PR an `core_models.py`/`tm_sources.py` |
| C2-D1 | neu `heal_executor.py`, `heal_engine.py`, `heal_preflight.py`, `heal_journal.py`, neu `tests/test_heal_c2_executor.py` | AK3, AK4 (Engine), AK6, AK8, AK9 (`call_result`) | `test_heal_c2_executor.py` (jede Bedingung aus AK3 einzeln, Sicherung an, Erlaubnis abgelaufen, Abbruch/Moduswechsel dazwischen, `rejected`/`inconclusive`, statischer Test „nur Executor schreibt“) | C2-C, C2-D2 |
| C2-D2 | `heal_engine.py`, `heal_catalog.py`, `diagnostics.py`, neu `tests/test_heal_c2_verify_flow.py` | AK5, AK7, AK1 (Standard bleibt Observe) | `test_heal_c2_verify_flow.py` (HA-Neustart in jeder Phase und zweimal in VERIFYING mit echtem Store, Router offline, `apply_outcome` im selben Schreiben); `test_diagnostics.py` | C2-C, C2-D1 |
| C2-E | `heal_views.py`, neu `tests/test_heal_c2_write_routes.py` | AK2, AK4 (Route) | `test_heal_c2_write_routes.py` (Rechte-Reihenfolge, Long-Lived-Token 403, 8 KiB, Idempotenz, keine Dienste/Knöpfe statisch); `test_heal_views_v1530.py` | jedem PR an `heal_views.py` |
| C2-G | `frontend/topology/src/enterprise/selfhealing/*` (neu `shWriteApi.ts`), `shApi.test.mjs`, `shBundle.test.mjs`, `dist/topology-bundle.js`, `topology_panel.py` | AK10 | `node --test` der Tab-Tests mit gezielter Lockerung (POST nur in `shWriteApi.ts`), Render-Test Freigabe-Dialog und `escalation` | Frontend-Fix (erst nach dessen Merge); jedem anderen PR, der das Bundle baut |
| C2-H | `docs/self-healing.md`, `README.md`, `CHANGELOG.md`, `TODO.md`, Texte in `heal_*.py`, `manifest.json` | G5, alle AK als Gesamtlauf | voller `pytest`-Lauf, `scripts/checks.py --frontend`, Upgrade-Pfad | allen anderen C2-Paketen (läuft zuletzt) |

Alle Pakete brauchen ein unabhängiges Review ohne offene P0/P1-Befunde und grüne CI vor dem
Merge. C2-D1, C2-D2 und C2-E brauchen zusätzlich ein Sicherheits-Review.

## Validierungsplan

- **Lokal (ohne Hardware):**
  - `python ~/.claude/skills/project/scripts/checks.py` (+ `--frontend` für C2-G);
  - `pytest` aller heal-Tests;
  - Zufallswege der Zustandsmaschine mit Executor-Stellvertreter;
  - HAs echter Store für Neustart- und Rücklesefälle;
  - `scripts/mock_router.py` für einen End-zu-End-Lauf: Vorfall → Freigabe → `rc init` am Mock →
    Prüfung mit beschleunigter Sicherheitsuhr.
- **CI:** tests (Py 3.13/3.14), hassfest, hacs je PR.
- **Nur an echter Hardware prüfbar (Validierungslücken bis dahin):**
  - A1 und A2: Rechte der root-Anmeldung, `session access`. **Lesend**, braucht trotzdem die
    Freigabe des Nutzers für den Zugriff.
  - A4: Verwaltungsweg ohne DNS (Config Entries lesen).
  - Echte Unterbrechungsdauer und procd-Verhalten eines dnsmasq-Neustarts (A5).
  - Nachprüfung mit echten Polls und Network-Intelligence-Vorfällen.
- **Hardware-Schritte, die die ausdrückliche Freigabe des Nutzers brauchen** (je Aktion einzeln,
  über den Master mit wörtlichem Zitat):
  1. **Update der Instanz** auf den Release-Kandidaten (HA-Backup vorher, kein Druck läuft).
  2. **Einen** Router in den Modus „Freigabe“ stellen. Vorschlag: zuerst ein Dumb-AP mit
     laufendem dnsmasq, falls vorhanden, sonst `openwrt` (Gateway) in einem Zeitfenster ohne
     Nutzung.
  3. **Eine** Freigabe eines `service.restart dnsmasq` aus einem echten oder künstlich
     ausgelösten Vorfall. Das ist ein Router-Schreibzugriff und braucht die Freigabe genau
     dieser Aktion. Nicht vorher den Vorfall durch einen Eingriff am Router erzeugen.
  4. Danach lesend: Audit, Datensatz, Hold/Schalter, Dienst-PID.

  Rückweg: Modus zurück auf Observe. Bei Fehlschlag `ssh openwrt '/etc/init.d/dnsmasq restart'`
  durch den Nutzer.
- **Review:** je PR unabhängig (frischer Agent bzw. `/code-review` nur mit Diff und den AKs
  dieses Plans). C2-D1, C2-D2 und C2-E zusätzlich ein Sicherheits-Review (`/security-review`).

## Entscheidungen E1–E5 (entschieden 2026-12-06)

**Entschieden durch den Nutzer am 2026-12-06**, jeweils nach der Empfehlung. Vorgelegt hat der
Master die Frage „Gibst du den C2-Plan mit den fünf Empfehlungen frei?“, die Antwort des Nutzers
lautet wörtlich: „Ja, so freigeben“.

| # | Entscheidung |
|---|---|
| E1 | Nach dem Update bleibt jeder Router in Observe. Den Modus „Freigabe“ schaltet ein Admin je Router selbst ein. |
| E2 | Keine ACL-Änderung, `ACL_VERSION` bleibt 8. Der Aufruf läuft über die root-Anmeldung, das Recht wird vor jeder Ausführung per `session access` geprüft. |
| E3 | Ein unbekannter Fakt „gespeicherte Konfiguration läuft“ ist auf dem Freigabeweg nicht kritisch. Dafür gibt es ein Pflicht-Häkchen im Dialog und eine Sicherung vorher, wenn die Option an ist. Für Auto-Heal bleibt er kritisch. |
| E4 | Ausführbar ist zuerst nur `service.restart` für `dnsmasq`. Freigegeben wird je Aktion (Datensatz), höchstens 15 min und einmal. |
| E5 | Schreibende Routen nur aus einer Browser-Sitzung. Long-Lived-Tokens werden abgelehnt, auch die von Admins. |

Die Begründungen stehen unten bei den ursprünglichen Fragen.

1. **E1 – Standard nach dem Update:** Bleibt jeder Router in Observe, und schaltet ein Admin den
   Modus „Freigabe“ je Router selbst ein?
   **Empfehlung: ja.** Das entspricht der Entscheidung Q2. Es gibt keinen Überraschungseffekt
   beim Update, und der Schreibweg wird bewusst Router für Router geöffnet.
2. **E2 – Rechte für `rc init` (Q3):**
   - A: keine ACL-Änderung, Aufruf über die root-Anmeldung wie die vorhandenen Dienst-Knöpfe,
     Recht vor jeder Ausführung per `session access` prüfen;
   - B: ACL v9 mit `rc/init`.

   **Empfehlung: A.** rpcd kann `rc init` nicht auf dnsmasq/odhcpd einschränken, v9 gäbe also
   *mehr* Rechte und kostete einen rpcd-Neustart auf allen sechs Routern. Ein eigener
   rpcd-Benutzer bleibt ein späteres Paket.
3. **E3 – Unbekannter Fakt „gespeicherte Konfiguration läuft“ (`config_captured`):** Er sperrt
   `service.restart` heute immer. Optionen:
   - A: auf dem Freigabeweg als **nicht kritisch** werten. Dafür gibt es ein Pflicht-Häkchen im
     Dialog, eine Sicherung vorher (wenn die Backup-Option an ist), und für Auto-Heal bleibt er
     kritisch;
   - B: streng lassen, dann ist C2 nie ausführbar;
   - C: zuerst eine Erkennung bauen (Vergleich Startzeit des Dienstes gegen die letzte
     gespeicherte `dhcp`-Änderung).

   **Empfehlung: A.** C wäre heuristisch und hielte C2 lange auf. Ein bewusstes Ja des Admins ist
   ehrlicher als eine unsichere Erkennung.
4. **E4 – Welche Aktionen im ersten Schritt:**
   - nur `service.restart` für **`dnsmasq`**;
   - oder auch `odhcpd`. Das braucht eine eigene, lesende Dienstliste für Self-Healing, weil
     `DEFAULT_SERVICES` neue Knöpfe und unique_ids erzeugen würde.

   **Empfehlung: nur dnsmasq.** Playbook A und B decken damit die häufigsten Fälle. odhcpd kommt
   als kleines Folgepaket, wenn die Hardware-Probe gut war. Alles andere bleibt gesperrt (Q5–Q7
   streng). In beiden Fällen gilt: **jede Ausführung braucht eine eigene Freigabe**, keine
   Aktion läuft ohne. Freigegeben wird **je Aktion (Datensatz)**, nicht je Playbook. Die Freigabe
   bindet sich an `binding_hash` und Vorabprüfung, gilt höchstens 15 min und einmal.
5. **E5 – Freigabe nur aus einer Browser-Sitzung:** Sollen die schreibenden Routen Long-Lived-
   Tokens ablehnen, auch die eines Admins?
   **Empfehlung: ja.** Sonst kann eine Automation mit `rest_command` und Admin-Token freigeben und
   so die Regel „nur ein Mensch gibt frei“ umgehen. Kosten: Freigaben gehen nur im Panel, nicht per
   Skript. Das ist gewollt.

## Entscheidungen

- 2026-12-06 – Plan schlägt **keine Route `…/execute`** vor: Freigeben heißt ausführen lassen –
  weniger Angriffsfläche, kein Zustand mit offener, unausgeführter Freigabe – Plan (Vorschlag,
  Teil der Plan-Freigabe).
- 2026-12-06 – Self-Healing schreibt **nie über SSH**, auch nicht als Ausweg – Bedrohungsmodell
  „nie SSH für Schreibzugriffe“ (`docs/self-healing.md` Abschnitt 14) – übernommen.
- Frühere Entscheidungen des Eigentümers gelten weiter: Standard an/Observe (Q2), Knöpfe „Sperre
  und Audit“ (Q4 b), Merge erst nach unabhängigem Review und grüner CI, K1-6/K1-7 für das
  Schreib-Release.

## Prüfprotokoll

- 2026-12-06 `claude/self-healing-c2-plan-1d5ff5@16451f7` – nur Plan, kein Code. Ist-Stand
  durch drei Clawd-Researcher (heal_*, Core/Config/api, Frontend) erhoben und stichprobenartig
  nachgelesen (`heal_engine.py:135`, `heal_catalog.py:418-420`, `heal_preflight.py:1249-1260`,
  `acl_provisioning.py:139-142`, `:723-735`, `api.py:5443-5467`, `const.py:682`,
  `heal_escalation.py:860-868`, `core_guard.py:794`). Keine Tests gelaufen, kein Router- oder
  HA-Zugriff.
- 2026-12-06 – Clawd-Planner-Review des Entwurfs. Eingearbeitet:
  - Sicherung vor WAITING_APPROVAL (sonst immer `binding_changed`);
  - Engine fragt an und löst selbst ein (`core_guard.py:636`);
  - Gesamtfrist der Sicherung;
  - Abbruch oder Moduswechsel zwischen Freigabe und Aufruf;
  - Präfix-Umbenennung bei K1-4/K1-7 mit Folgedateien;
  - Sicherheitsring-Quote;
  - C2-D geteilt in D1/D2;
  - `heal_journal.py` zugeordnet;
  - C2-C in Welle 1;
  - AK5 präzisiert.
- 2026-12-06 – Plan vom Nutzer freigegeben („Ja, so freigeben“, über den Master). E1–E5
  eingetragen, Tabelle „Je Paket“ und Sperren wegen paralleler Arbeit ergänzt. Doku-PR gegen
  `main`, nicht gemergt.
