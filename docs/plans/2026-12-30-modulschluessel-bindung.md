# Modulschlüssel an die Registrierung binden

Stand: 2026-12-30 · Plan aus dem Code-Audit (P1), **gebaut** (Ergebnis am Ende) · Belegt in
`tests/test_core_module_key_caller.py` und `tests/test_module_key_binding.py`

## Befund

Jedes Enterprise-Modul bekommt vom Core einen eigenen Schlüssel, aus dem es Pseudonyme für Geräte bildet.
`ConfigurationManager.async_get_module_key(module, purpose)` prüft nur, ob das **genannte** Modul angemeldet ist, nicht, wer
fragt. Ein Modul kann also den Schlüssel eines anderen bekommen und dessen Pseudonyme nachrechnen.

**Wirkung:** Das betrifft nur Code, der schon in Home Assistant läuft. Über das Netz, das Panel oder die KI-Anbindung ist die
Funktion nicht erreichbar, der Schlüssel wird nie geloggt oder ausgegeben. Es ist ein Schutz gegen Verwechslungen zwischen
Modulen. Gegen absichtlich bösen Code im selben Prozess schützt auch die Bindung nicht.

## Warum nicht nebenbei

Sieben Module holen einen Schlüssel. Bekommt eines davon nach der Änderung keinen, zeichnet es nichts mehr auf
(`module_key_missing`). Das braucht einen eigenen Pull-Request mit Prüfung jedes Moduls.

## Weg

`register_event_prefix` gibt schon heute eine Funktion zum Abmelden zurück. Sie entsteht je Anmeldung neu, und das Modul hebt
sie auf. Sie dient künftig zugleich als Nachweis:

```python
unregister = api.register_event_prefix("wifi_rf.", module="wifi_rf")
key = await api.async_get_module_key("wifi_rf", purpose, registration=unregister)
```

1. **Core:** Der Audit-Teil merkt sich je Anmeldung Modul und Nachweis. `async_get_module_key` bekommt `registration` als
   freiwillige Angabe. Falsch oder abgemeldet: Ablehnung mit `module_not_owner`, gezählt in `module_keys_refused`.
2. **Module umstellen,** jedes mit seinem Test:

| Modul | Anmeldung | Schlüssel |
|---|---|---|
| Security Center | `security_center.py:1717` | `security_center.py:1843` |
| Netzwerkdiagnose | `diag_core.py:1052` | `diag_core.py:914` |
| Traffic Analytics | `traffic_engine.py:1026` | `traffic_engine.py:1073` |
| Configuration Manager | `config_manager.py:374` | `config_manager.py:404` |
| Network Time Machine | `tm_engine.py:886` | `tm_engine.py:910` |
| WiFi RF Intelligence | `rf_center.py:582` | `rf_privacy.py:120` |
| LLM-Konnektor | `llm_audit.py:102` | `llm_audit.py:123` |

3. **Pflicht:** `registration` wird Pflicht, ohne Nachweis `module_not_owner`. Erst jetzt fällt die Markierung `xfail` am
   zweiten Test weg, und der erste Test, der den heutigen Zustand festhält, wird durch „mit eigenem Nachweis klappt es“ ersetzt.

Alle drei Schritte gehören in **einen** Pull-Request mit drei Commits, damit nie eine Version mit halber Umstellung erscheint.

## Was gleich bleiben muss

- `derive_module_key` und die Namen der Zwecke. Ein Test vergleicht Pseudonyme vor und nach der Umstellung.
- Die Speicherformate. Es gibt nichts zu übertragen.
- Reihenfolge beim Start: Module melden sich an, bevor sie fragen. Startet der Core neu, melden sie sich neu an und benutzen
  den neuen Nachweis; ein alter wird abgelehnt.
- Module mit Anmeldung, aber ohne Schlüssel, bleiben unverändert: `guest_wifi`, `heal_journal`, `heal_guard`, `net_audit`,
  `pause_install`.

## Prüfung

- `tests/test_core_module_key_caller.py` ohne `xfail`; dazu: fremder Nachweis, alter Nachweis nach dem Abmelden, Nachweis nach
  Neustart des Cores, zwei Router-Einträge.
- Die vorhandenen Tests, die einen Schlüssel holen: `test_llm_audit`, `test_rf_core_followup`, `test_tm_views`,
  `test_tm_diagnostics`, `test_diag_core`, `test_core_followup_b1_keys`, `test_security_model`, `test_security_review2`,
  `test_security_review4`, `test_security_low1462`.
- Danach die volle Testreihe. Ein echter Router ist dafür nicht nötig.

Aufwand: im Core klein, der größte Teil ist das Umstellen und Prüfen der sieben Module.

## Ergebnis (2026-12-30)

Gebaut wie geplant, in einem Schritt mit Pflicht. Der Text oben beschreibt den Stand davor.

- **Core:** `AuditLog` merkt sich je Anmeldung die Abmelde-Funktion und das Modul (`owns_registration`).
  `async_get_module_key(module, purpose, *, registration)` lehnt ohne passenden Nachweis mit `module_not_owner` ab.
- **Sieben Module** reichen ihren Nachweis mit. Bei der Netzwerkdiagnose trägt die zusammengesetzte Abmelde-Funktion von
  `register_with_core` den Nachweis des Cores als `registration`, bei WiFi RF nimmt `rf_key_request(api, registration)` ihn an.
- **Abweichung vom Plan:** Meldet sich ein Modul zweimal an, bevor es die erste Anmeldung löst, gelten beide Nachweise, jeder
  bis zu seinem eigenen Abmelden. Sonst könnte ein Neuladen ein laufendes Modul aussperren.
- **Geprüft:** Jedes der sieben Module bekommt am echten Core genau den Schlüssel, den `derive_module_key` schon vorher ergab.
  Ohne die Umstellung der Module scheitern diese sieben Tests. Kein Speicherformat geändert, kein Router nötig.
- **Unabhängige Prüfung (2026-12-30):** nichts Blockierendes. Nachgezogen: Tests für Neustart des Cores, Aus und Ein, erneuten
  Versuch und gleichzeitiges Binden (`tests/test_module_key_rebind.py`); Texte nennen die Grenze genauer: Der
  Installations-Schlüssel steht weiter jedem Modul offen, die Bindung schützt nur gegen Verwechslungen (docs/IDEEN.md).
