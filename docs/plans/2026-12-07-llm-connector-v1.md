# Plan: LLM-Konnektor Version 1 (nur lesen)

Stand 2026-12-07, Branch `feature/llm-connector-v1` von `origin/main` (1.59.5).
Konzept: Variante (c) mit den Entscheidungen vom 2026-12-06 (MAC nur als
Pseudonym, Hostname und IP im Klartext, kein Steuern in v1, Fähigkeits-Gate,
Mindestversion der Integration bleibt 2026.2).

## Geprüfte HA-Schnittstelle (2026-12-07)

Am Quellcode HA 2026.12.0 (Testumgebung py314) und an der Doku
(contributors.home-assistant.io/core/internals/llm-api,
home-assistant.io/integrations/mcp_server) geprüft:

- `llm.async_register_api(hass, api)` gibt eine Abmeldefunktion zurück und wirft
  `HomeAssistantError`, wenn die ID schon registriert ist.
- `llm.API` hat `requires_admin` **seit 2026.11**. `llm.async_get_api` prüft es bei
  jedem Abruf einer API-Instanz (kein Kontext, kein `user_id`, kein Admin →
  `Unauthorized`).
- `llm.ToolResult` und `llm.ToolAnnotations` gibt es **seit 2026.10**; ein Dict als
  Rückgabe ist veraltet (Ende 2027.11). `Tool.integration` muss gesetzt sein
  (Warnung, ab 2027.10 Pflicht).
- `Tool.parameters` ist seit 2026.9 ein **probatio**-Schema; der MCP-Server
  übersetzt es mit `probatio.to_openapi`. Ein voluptuous-Schema scheitert dort
  (`TypeError`, lokal geprüft). Weil das Gate erst ab 2026.11 greift, nutzt
  `llm_api.py` immer probatio.
- Der MCP-Server liefert jede registrierte API unter `/api/mcp/<api_id>` aus, dort
  nur für Admins und nie read-only. `/api/mcp` mit „Expose all AI tools“ (Standard
  an) nimmt sie ebenfalls auf. Darum ist der Konnektor standardmäßig aus.
- Lokale Standard-Testumgebung ist HA 2026.2.3 (kein `requires_admin`, kein
  `ToolResult`): dort wird nichts registriert. Adapter-Tests laufen unter
  `HA_OPENWRT_TEST_PY=3.14` (HA 2026.12.0) und in der CI-Spalte 3.14.

## Fähigkeits-Gate

Registriert wird nur, wenn `llm.ToolResult`, `llm.ToolAnnotations` und das Feld
`requires_admin` in `llm.API` vorhanden sind und `probatio` importierbar ist.
`llm_api.py` wird erst danach importiert.

## Module

| Modul | Aufgabe |
|---|---|
| `llm_output.py` | Ausgabeschicht: Hülle `{as_of, sources, gaps, truncated, items}`, `device_ref` (eigener Modulschlüssel, Art `client`), Fremdtext gekürzt (64 Zeichen, ohne Steuerzeichen) und zusätzlich unter `untrusted`, Größe ≤ 6 KB, zum Schluss `mask_for_output(..., macs=True)` und Prüfung „keine MAC übrig“. |
| `llm_tools.py` | Reine Logik ohne `homeassistant.helpers.llm`: je Werkzeug eine Funktion, eigene Parameterprüfung mit harten Grenzen, feste Fehlercodes, Felder nur über Positivlisten. |
| `llm_audit.py` | Zähler pro Werkzeug, Nutzer und Stunde → `llm_connector.usage_hourly`; Einzeleinträge nur für Ablehnungen und Fehler; Rate-Limit 30 Aufrufe/Minute/Nutzer. |
| `llm_api.py` | Dünner HA-Adapter hinter dem Gate: `llm.API` mit `id="openwrt_router"`, `requires_admin=True`; `llm.Tool`-Klassen mit `integration=DOMAIN` und `ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)`; zweite Admin-Prüfung pro Aufruf; Fehler nur als Code. |
| `llm_setup.py` | Flotten-Schalter `llm_connector_enabled` (Standard aus), registrieren/abmelden, wirft nie. |

## Werkzeuge v1

| Werkzeug | Quelle (nur Speicher, kein Router-Aufruf) |
|---|---|
| `network_overview` | `coordinator.data` aller geladenen Router-Einträge, Router-ID/Rolle aus der Core-Registry, Uplinks aus `topology_mesh.build_mesh_snapshot`, Summen aus NI (`net_query.router_badges`), Diagnose (`overview()`), Security (`overview()`) |
| `router_detail` | `coordinator.data` (router_info, port_stats, ap_interfaces, services, wan_status ohne IP), Firmware aus der Registry |
| `find_device` | `clients`, `dhcp_leases`, `arp_table`; Suche nach Name (Teilstring), IP (genau) oder **voller** MAC |
| `list_clients` | `clients` mit Band über `ap_interfaces` |
| `radio_plan` | `fleet.collect_radios` + `channel_plan.analyze` |
| `incidents` | `net_query.incidents_page`, `security_center.overview`, `diag_runtime.overview` |
| `self_healing_status` | `heal_views.overview_body` (nur lesen) |

`device_path`, `device_wifi_history`, `changes_since` und `incident_detail` folgen
in Stufe 2 (Topologie-Kanten werden gerade überarbeitet).

## Gemeinsame Dateien (nur additiv)

`const.py` (Option, Schlüssel), `config_flow.py` (Feld nur bei bestandenem Gate,
Durchschreiben an alle Router, direkt anwenden), `__init__.py` (Wrapper-Block,
Switch-Wrapper bleibt außen), `diagnostics.py` (Block mit Zählern),
`strings.json`, `translations/en.json`, `translations/de.json`.
Nicht angefasst: `api.py`, `net_*`, `heal_*`, `core_models.py`, `manifest.json`,
`CHANGELOG.md`, unique_ids, ACL.

## Tests

- `test_llm_output.py`: Hülle, Kürzung auf 6 KB, Fremdtext, Pseudonym ≠ `tmc_`, keine MAC.
- `test_llm_tools.py`: Grenzen, falsche Argumente, unbekannter Router, abgeschaltete
  Module als `gaps`, **keine Router-Aufrufe** (Aufrufliste aus `tests/full_router_kit.py`
  bleibt leer), kein Refresh, Import-Liste ohne Schreibfunktionen.
- `test_llm_audit.py`: Stundenzusammenfassung, Ablehnungen, Rate-Limit.
- `test_llm_api.py`: unter 2026.2 nichts registriert; unter 2026.12 Option aus → nichts,
  Option an → registriert mit Annotations; Nicht-Admin und fehlender Nutzer abgelehnt;
  `probatio.to_openapi` für alle Werkzeuge.
- Option: Durchschreiben an alle Router; Diagnose-Block.

## Fertig, wenn

`scripts/test.sh` und `HA_OPENWRT_TEST_PY=3.14 scripts/test.sh` grün, Review und
Security-Review ohne offene P0/P1, Doku `docs/llm-connector.md` und README-Abschnitt.
Abnahme an der echten Instanz erst nach Freigabe des Nutzers.
