# Plan: bringing the managed TL-SG3424 switch into `openwrt_router` (read-only, SNMP v2c)

This plan is based only on reading the code and checking library versions on PyPI. I contacted no device, changed no file, and could not reach the Home Assistant test server (the `ha-dev` connection failed).

## Decision summary

1. The switch becomes **its own config entry inside the `openwrt_router` domain**, marked by `data["device_kind"] = "snmp_switch"`. Entries without that key stay routers. No migration is needed and no existing unique_id changes.
2. One new outermost setup/unload/remove wrapper at the end of `__init__.py` sends switch entries to their own setup. Router entries go through the existing chain unchanged. None of the enterprise modules ever sees a switch entry.
3. The switch's runtime data deliberately has **no `.coordinator` attribute**. About 15 places loop over every entry of the domain; they all use `getattr(runtime, "coordinator", None)` and will therefore skip the switch.
4. **SNMP library: `pysnmp` (LeXtudio)**, declared as `pysnmp>=7.1.27,<8`. It is the same library HA core's own `snmp` integration uses, it is actively released, and it has an asyncio API. All SNMP calls go in a new `snmp_api.py`, which gets the same status as `api.py`; CLAUDE.md is updated to say so.
5. Version 1 entities: link state, RX/TX rate, speed, error and discard counters per port, plus device info. Default poll 30 s. 64-bit counters (`ifHCInOctets`) are used when present. Otherwise 32-bit counters with a provable single-wrap rule, and the rate shows "unknown" when the poll gap is too long.
6. Topology: the switch is a real node. A connection is drawn as a fact only when it is **observed** (the gateway's address table shows the switch's MAC on a port) or **entered by the owner** in the options flow, and it is labelled with which of the two it is. Everything else stays "port unknown". Nothing is guessed.
7. Ten packages; tests come first in each, using a simulated SNMP agent `tests/snmp_switch_kit.py`. Packages 1, 5a and 6a can run in parallel once package 0 has fixed the shared data format.

---

## 1. How the switch enters the integration

### Options weighed

| Option | Verdict |
|---|---|
| **A. Own config entry, same domain** | **Recommended.** HACS allows one integration per repo, so a second domain is not possible. The switch is its own device with its own poll cycle, status and options, and its failure is isolated from the routers. |
| B. Sub-device of the gateway router (SNMP settings in the gateway's options, polled by the gateway's coordinator) | Rejected. The switch would go down whenever the gateway reloads or fails, the poll timing of the two devices would be tied together, and the switch does not belong to a router. |
| C. Separate HA core `snmp` integration plus YAML | Rejected. It is YAML-only per value, has no device model and does not reach the topology panel. |

### Code places it touches

- **Config flow**, `custom_components/openwrt_router/config_flow.py`:
  - Lines 556–575: `VERSION = 2`, `MINOR_VERSION = 2`. Keep both; switch entries are created at 2.2, so `async_migrate_entry` (`__init__.py:168–196`) never runs for them.
  - Lines 614–694: `async_step_user` currently shows the router form directly.
  - Change: `async_step_user(user_input=None)` shows a menu (`router`, `snmp_switch`). The existing form logic moves unchanged into `async_step_router`. **Compatibility shim:** if `async_step_user` is called *with* `user_input`, it forwards to `async_step_router(user_input)`. That keeps the 67 tests in `tests/test_config_flow.py` and any script that posts straight into the user step working. Error re-display then uses `step_id="router"`.
  - New `async_step_snmp_switch` asks for: host (checked by the existing `_validate_host`, `config_flow.py:100ff`), UDP port (default 161), community (password selector; the owner types it himself), SNMP version (only "2c" in version 1, shown fixed).
  - On submit, `snmp_api.async_test_connection` reads `sysDescr`, `sysObjectID`, `sysName`, `sysUpTime` and the number of ports. A confirmation step then shows what was found: model from `sysDescr`, port count, 64-bit counters yes/no.
- **Entry unique_id:** `f"snmp_{host}_{port}"` with the host normalised (`const.normalise_switch_host`: trimmed, no trailing dot, lower case, an IP in canonical form), so `192.0.2.50.` and `2001:DB8:0::1` match `192.0.2.50` and `2001:db8::1`. It cannot collide with router ids of the form `"{host}_{port}"` (`config_flow.py:1056–1080`).
- **Wrong community is the same as no answer.** SNMP v2c silently drops requests with a wrong community, so the flow cannot tell "wrong community" from "unreachable" from "SNMP off". It shows one error (`snmp_no_answer`) whose text names all three causes. There is therefore no reauth path (it can never be triggered reliably; `async_step_reauth` aborts for a switch entry with `switch_reauth_not_supported`). Host, port and community are changed in the switch's options (menu item "Verbindung ändern", step `connection` of `SwitchOptionsFlow`), not in an `async_step_reconfigure`: Home Assistant offers "Reconfigure" on every entry of a domain whose flow has that step, so every router would show it (decided in the fix round of PR #96). Setup raises `ConfigEntryNotReady`.
- **Options flow:** `async_get_options_flow` (around line 577) returns a new `SwitchOptionsFlow` for switch entries. Router entries keep `OpenWrtOptionsFlow` (line 129) untouched. Contents of the switch options flow:
  - poll interval;
  - which switch port faces the gateway;
  - for each router entry, which switch port it is on, or "unknown".
  - New options are merged with the existing ones, like `config_flow.py:136`, because the fleet switches (Time Machine, Self-Healing) are written through to *every* entry of the domain (`config_flow.py:317`, `config_flow.py:373`).
- **Entry dispatch**, `__init__.py`:
  - The current outermost wrappers are the Self-Healing ones at `__init__.py:1129–1174`.
  - Append `_async_setup_entry_router = async_setup_entry`, then a new `async_setup_entry`, `async_unload_entry` and `async_remove_entry` that branch on `is_switch_entry(entry)`. A `@wraps` style wrapper fits the existing pattern.
  - The switch path lives in a new `switch_setup.py`. It forwards only `Platform.SENSOR` and `Platform.BINARY_SENSOR`.
  - Small fix: the poll stagger at `__init__.py:499–509` should skip switch entries, so router poll offsets do not shift when the switch is added.
- **Platforms:** `sensor.py:509`/`1578`, `binary_sensor.py:101` and `diagnostics.py` each get a 3-line branch at the top that sends switch entries to `switch_entities.py` and `switch_diagnostics.py`.
- **Loops over all entries that would see the switch entry** (all checked; all are harmless when the switch has no `.coordinator`):
  - `topology_mesh.py:1571/1588/1600`
  - `fleet.py:405/445/474/494`
  - `device_tracker.py:309`
  - `traffic_topology.py:128`
  - `tm_sources.py:356/390` (the registry has no router id for the switch, so it is skipped)
  - `enterprise_core.py:131` (registry `known` ids; harmless, see `router_registry.py:507–513`)
  - `heal_engine.py:971`, `wifi_rf_entities.py:537`, `traffic_entities.py:613`, `tm_state.py:999`, `tm_query.py:205` (these only read option flags)
  - A dispatch test (package 3) fixes this behaviour in place.
- **Unique_ids:** all new ids start with the new entry's `entry_id`, so none can collide. The router snapshot `tests/test_unique_ids_snapshot_v1494.py` must stay unchanged (130 ids). A new snapshot test fixes the switch ids.

## 2. SNMP client

### Library comparison

| Library | State (checked on PyPI 2026-11-30) | Fit |
|---|---|---|
| **pysnmp (LeXtudio)** | 7.1.34, released 2026-11-24, needs Python ≥3.11.5, depends on `pyasn1>=0.6.4`. HA core `snmp` pins `pysnmp==7.1.27` on dev (7.1.22 in HA 2026.2.3). HA blocks the old `pysnmplib` fork in `package_constraints.txt`. | **Recommended.** Native asyncio API (`pysnmp.hlapi.v3arch.asyncio`: `get_cmd`, `bulk_cmd`/`bulk_walk_cmd`). Same library as core. HA core builds the `SnmpEngine` in the executor because it loads MIBs from disk (`homeassistant/components/snmp/util.py`, `_get_snmp_engine`); we copy that pattern. |
| puresnmp | 2.0.2 (2026-10-27) after a gap from 2024-07; 2.1.0a1 is a pre-release. | Asyncio and light, but irregular maintenance and a second ASN.1 stack (`x690`) next to core's. Second choice. |
| aiosnmp | 0.7.2, 2022-12-05, nothing since. | Rejected: dormant. |
| Own v2c codec (~300 lines BER plus a datagram protocol) | — | No dependency, but we would own a parser for untrusted input (security and maintenance). Fallback only if pysnmp causes install trouble. |

### Placement and behaviour of `snmp_api.py`

- New `custom_components/openwrt_router/snmp_api.py` with the same status as `api.py`; CLAUDE.md "Eiserne Regeln" changes to "api.py (HTTP/SSH) and snmp_api.py (SNMP): all network calls, never anywhere else". There is precedent: `security_syslog.py:303` already opens a UDP endpoint.
- Interface: `class SnmpSwitchClient(host, port, community, *, timeout=2.0, retries=1)` with
  - `async_get(oids)`
  - `async_bulk_walk(base_oid, max_rows)`
  - `async_test_connection()`
  - `async_poll()`, which returns raw varbinds.
- Errors: `SnmpTimeoutError`, `SnmpResponseError`, `SnmpNoSuchObject`.
- Requests run **one after another**, never in parallel, because the 2013 switch CPU is weak. Hard caps: at most 64 rows per table, and a per-poll varbind budget of columns × 65 + scalars (526 for the static poll, 652 for the counter poll; fix round of PR #95, it was a flat 256).
- Only numeric OIDs are used, no MIB lookup. The engine is still created once per HA instance in the executor (singleton like core), and the pysnmp import happens at package import time, which HA already runs in the executor (`__init__.py:71–76`).
- Manifest: add `"pysnmp>=7.1.27,<8"` to `requirements` and `"pysnmp"`, `"pyasn1"` to `loggers` (keep them sorted for hassfest). The range rather than an exact pin keeps us compatible if the owner also uses core `snmp`.

## 3. Entities for version 1

**Polled OIDs:**
- `system` group: sysDescr, sysObjectID, sysUpTime, sysName.
- `ifTable`: ifIndex, ifDescr, ifType, ifAdminStatus, ifOperStatus, ifSpeed, ifInOctets/ifOutOctets, ifInErrors/ifOutErrors, ifInDiscards/ifOutDiscards.
- `ifXTable`: ifName, ifAlias, ifHighSpeed, ifHCInOctets/ifHCOutOctets.
- Ports are rows with `ifType` 6 (ethernetCsmacd), 117 (gigabitEthernet), 62 (fastEther) or 69 (fastEtherFX) whose `ifConnectorPresent` is not false(2). VLAN and CPU interfaces are left out (measured: the TL-SG3424's `Vlan-interface10` has `ifType` 6 but `ifConnectorPresent` 2).

**Per port** (unique_id `f"{entry_id}_swport_{ifIndex}_{metric}"`):

| Entity | Platform | Default |
|---|---|---|
| Link (connectivity) | binary_sensor | **enabled** |
| RX rate, TX rate (bit/s, `data_rate`) | sensor | **enabled** |
| Speed (Mbit/s) | sensor | disabled |
| In/out errors, in/out discards (`total_increasing`) | sensor | disabled |
| Admin state | sensor, diagnostic | disabled |

**Per device:**
- enabled: reachable (binary_sensor, connectivity), uptime, ports up;
- disabled, diagnostic: counter width ("64-bit"/"32-bit"), last poll duration.

**Device info:**
- identifiers `{(DOMAIN, entry_id)}`, the same pattern as routers (`sensor.py:737`);
- model and software version parsed from `sysDescr`;
- manufacturer "TP-Link" when `sysObjectID` is under `1.3.6.1.4.1.11863`;
- `configuration_url` `https://<host>`.
- **No MAC `connections` in version 1.** HA merges devices across config entries by connection, and the switch MAC may already appear as a client device from the routers. I did not check how `device_tracker.py` builds its devices.

**Poll interval:** 30 s for status and counters (about 4–6 GETBULK requests); `ifDescr`/`ifAlias`/`sysDescr` only every 10 minutes. The option allows 15–300 s, but when only 32-bit counters exist it is capped at 25 s (interval plus poll time must stay < 34.36 s).

**Counter wrap:**
- With `ifHCInOctets`, a normal 64-bit delta is used.
- Without them, 32-bit modular arithmetic assumes one wrap. That is provably correct for a 1 Gbit/s port as long as the real gap between polls is under 2³² bytes at line rate, i.e. **< 34.36 s** (34.359738368 s). The 32-bit interval cap is 25 s because the real gap is the interval plus the poll time.
- If the measured gap × port speed ≥ 2³² bytes (a missed poll, HA busy), the rate is **unknown**, not a guess.
- If `sysUpTime` goes backwards (switch rebooted), all rates are unknown for that poll.
- Whether firmware 1.10.3 has `ifXTable` is **unknown**. The JetStream line generally supports RFC 2863, but I have not verified it. It is detected at setup and checked again on every 10-minute static poll.

**Parsing** lives in a pure `switch_model.py` (no HA imports). The coordinator is `switch_coordinator.py` (a `DataUpdateCoordinator`); it raises `UpdateFailed` on timeout. Entities read only `coordinator.data`. The community string is redacted: package 3 adds `"community"` to `DIAGNOSTICS_TO_REDACT` (`const.py:284`); `core_masking.py:371` already masks the key.

## 4. Topology

### What exists today

- `topology_mesh.py:1182–1325`, `_detect_switch_nodes`, already adds an **inferred** node `switch:{gw}:{port}` (`inferred: True`) when two or more APs sit on the same gateway port. Its source is the gateway's address table (`trunk_port_map`, `coordinator.py:505`, from `api.get_bridge_fdb`, `api.py:4787`, plus ARP).
- `_enrich_gateway_ports` (`topology_mesh.py:1328`) assigns APs to gateway ports.
- Frontend: switches are a row without any lines (`TopologyView.tsx:641–656`, labelled "? erkannt"). `layout.ts:42–125` only draws lines to APs. The data format is in `api.ts:924–933` and `types.ts:246–251`.

### Sources, ranked by how true they are

| Source | What it proves | Status in the plan |
|---|---|---|
| Gateway address table (`port_fdb_map`) contains the switch's MAC on `lan2` | "The switch can be reached behind gateway port lan2" (observed fact) | **Version 1, observed.** Switch MAC from SNMP `dot1dBaseBridgeAddress` (1.3.6.1.2.1.17.1.1.0, availability unknown), otherwise `ifPhysAddress`. Caveat: the table only knows the MAC if the switch has recently sent a frame through the gateway; when HA and the switch talk directly in VLAN 10 that may often be "unknown". |
| Owner's entry in the options flow (switch port ↔ router) | Owner statement | **Version 1, labelled "eingetragen"** (`detection_method: "manual"`, `attributes.provenance: "configured"`), never shown as "gemessen". |
| Gateway trunk port map (`trunk_port_map`) entry for the switch IP 10.10.10.10 | The map is the FDB entry of the MAC that answers ARP for that IP (`api.py:4972`): the **location is as strong as `fdb`** (same FDB), the **identity is weaker** (it rests on the ARP answer, not on the switch's own MAC). | **Version 1, observed** (`detection_method: "arp_port"`, see 7.4). Like `fdb` it proves only "reachable behind gateway port P", not "cabled directly to P"; the UI words both as "hinter lan2". |
| Speed match (switch port 1000 vs gateway lan2 1000) | Plausibility only | Version 1, **contradiction check only**: a mismatch marks an entered edge as conflicting, a match proves nothing. |
| Counter comparison (gateway lan2 TX ≈ switch port 1 RX) | Strong hint | Later package L1, only as a confirmation badge or a suggestion the owner can accept, never on its own. |
| LLDP of the routers | — | The switch sends none. **Risk:** an old switch without LLDP often *passes* LLDP frames through. Router-to-router LLDP edges on `lan2` would then appear as "verified direct cable" even though the switch sits in between. When a managed switch is anchored on gateway port P, LLDP edges on P are routed through the switch (the AP-side port stays true, the switch port is unknown). **Check on the real network.** |
| Switch MAC table via CLI/SSH | Fact | Later package L3, only if the owner turns on SSH. |

### Rules (to go into the docs)

- A switch node is always shown when the entry is loaded: `type: "switch"`, `managed: true`, `inferred: false`, with `entry_id`, ports and link states.
- **Gateway → switch edge:**
  - drawn when the address table observes it (`detection_method: "fdb"`, `inferred: False`) or the owner entered it ("configured");
  - otherwise **no edge**; the node shows "Anschluss unbekannt".
- **Switch → AP edge:**
  - with an owner entry: port known, labelled "configured";
  - with only the gateway table (AP on the same gateway port as the switch): edge `inferred: True` with `switch_port: null` ("hinter dem Switch, Port unbekannt");
  - no entry and no observation: the AP stays on its existing edge.
- If the managed switch is anchored on port P, it **replaces** the inferred node `switch:{gw}:{P}` from `_detect_switch_nodes`. If it is not anchored, both stay separate; there is no guessed merge.
- **Contradictions** keep the edge but set `attributes.conflict`:
  - the entered port is down while the router there is online over a wired uplink;
  - the switch port speed differs from the speed of the router's uplink port.
- The logic goes in a new pure module `topology_switch.py` (no `hass`). `build_mesh_snapshot` calls it once after `_detect_switch_nodes` (around `topology_mesh.py:1660–1668`), with the switch entries found through `runtime_data.switch_coordinator`. `meta.inference_used` (`topology_mesh.py:1852`) counts it automatically.

### Frontend

- `types.ts`: extend `SwitchNode` with `managed`, `entryId`, `ports[]`, `uplink {gatewayPort, switchPort, provenance, conflict}`.
- `api.ts:924`: adapter for the new fields.
- `TopologyView.tsx:641`: the managed switch gets its own card with a port strip (reuse `PortStrip`).
- `layout.ts`: new edge kind `switch-uplink`. Line styles: solid = observed, solid with a "eingetragen" badge = configured, dashed with "?" = inferred, red marker = conflict.
- `WiringView.tsx`: rows for switch ports.
- Bump `_PANEL_VERSION` (`topology_panel.py:73`) and check in a rebuilt `dist/topology-bundle.js`.

## 5. Work packages

Each package is one PR with tests first.

| # | Package | Files | Tests (new) | Done when |
|---|---|---|---|---|
| 0 | Contract and guard | `docs/plans/2026-12-xx-managed-switch.md` (data format: switch snapshot, edge fields `provenance`/`conflict`, entry data/options keys), CLAUDE.md iron rule, `tests/conftest.py` (lines 600–692 guard only `connect`; add **`sendto`/`sendmsg` to non-loopback addresses**, because UDP can bypass the guard today) | `test_conftest_udp_guard.py` | A test sending UDP to 10.x fails; the contract doc is merged |
| 1 | SNMP client and simulated agent | `snmp_api.py`, `manifest.json`, `tests/snmp_switch_kit.py`: asyncio UDP agent on 127.0.0.1, OID dictionary, v2c GET/GETNEXT/GETBULK decoded with pysnmp's protocol API. Variants: `tl_sg3424` (24+4 ports, no FDB, **no answer to a wrong community**), `no_ifx` (32-bit only), `slow`, `garbage` | `test_snmp_api.py`: `test_get_system_group`, `test_bulk_walk_if_table_capped`, `test_wrong_community_times_out`, `test_no_such_object_bridge_fdb`, `test_malformed_reply_rejected`, `test_engine_built_in_executor`, `test_requests_sequential` | All green; no call blocks the event loop |
| 2 | Model and coordinator | `switch_model.py`, `switch_coordinator.py` | `test_switch_model.py` (`test_hc_counter_delta`, `test_32bit_single_wrap`, `test_gap_too_long_rate_unknown`, `test_uptime_reset_rates_unknown`, `test_port_filter_iftype`); `test_switch_coordinator.py` (`test_timeout_raises_update_failed`, `test_static_poll_every_10min`) | Rates are unknown in every case where they cannot be proven |
| 3 | Config flow and dispatch | `config_flow.py`, `switch_setup.py`, `__init__.py` (outer wrapper plus stagger filter), `const.py` (keys, and `"community"` in `DIAGNOSTICS_TO_REDACT`: the secret exists from this package on), `strings.json`, `translations/en.json` | `test_config_flow_switch.py` (`test_menu_offers_router_and_switch`, `test_user_with_input_still_router`, `test_switch_entry_created`, `test_switch_no_answer_error`, `test_connection_change_community`, `test_duplicate_switch_aborts`); `test_switch_dispatch.py` (`test_switch_entry_skips_router_chain`, `test_fleet_loops_skip_switch`, `test_router_poll_offsets_unchanged`) | The existing `test_config_flow.py` passes unchanged |
| 4 | Entities and diagnostics | `switch_entities.py`, `sensor.py`/`binary_sensor.py` (branches only; the `diagnostics.py` switch branch came early, in the fix round of package 3), `switch_diagnostics.py` | `test_switch_entities.py`; **`test_unique_ids_snapshot_switch_v1540.py`** (fixes all switch ids and enabled/disabled per id); `test_unique_ids_snapshot_v1494.py` unchanged; `test_switch_diagnostics_redacts_community` | Router snapshot still 130 ids, unchanged |
| 5a | Topology logic (pure) | `topology_switch.py` | `test_topology_switch.py`: `test_no_evidence_no_edge`, `test_fdb_anchors_gateway_port`, `test_manual_map_marked_configured`, `test_speed_mismatch_sets_conflict`, `test_port_down_router_online_conflict`, `test_replaces_inferred_switch_on_same_port`, `test_unanchored_keeps_inferred_switch`, `test_lldp_edge_on_anchored_port_routed_via_switch` | Every edge carries a provenance |
| 5b | Topology wiring and port options | `topology_mesh.py` (one call), `config_flow.py` (`SwitchOptionsFlow` ports step) | Extend `test_topology_mesh.py`: `test_mesh_without_switch_entry_identical` (golden snapshot); `test_switch_options_ports` | The snapshot without a switch is byte-identical to today's |
| 6a | Frontend | `types.ts`, `api.ts`, `TopologyView.tsx`, `layout.ts`, `components/WiringView.tsx`, `topology.css`, `mockData.ts` | `src/topology/switch.test.mjs` (adapter and edge styles, `node --test`), added to `package.json` "test" | `tsc` clean; mock shows all 4 line styles |
| 6b | Bundle | `frontend/dist/topology-bundle.js`, `topology_panel.py:73` `_PANEL_VERSION` | existing panel tests | New version string never shipped before |
| 7 | Docs and release | `docs/managed-switch.md`, README, CHANGELOG, `manifest.json` version (1.54.0) | — | Owner acceptance (below) |

**Order and parallel work:**
- Package 0 first.
- Then **1 ∥ 5a ∥ 6a** in parallel: separate files, connected only through the contract from package 0.
- 2 after 1. 3 after 1.
- 4 after 2 and 3; 4 shares `strings.json`/`const.py` with 3, so they run one after the other.
- 5b after 3 (both touch `config_flow.py`) and after 5a.
- 6b after 5b and 6a. 7 last.

**Later, not in version 1:**
- L1: counter-comparison suggestion.
- L2: optional BRIDGE-/Q-BRIDGE-/LLDP-MIB probes for other switches that do serve them.
- L3: MAC table over SSH CLI (read-only `show mac address-table`; `asyncssh` is already a dependency, but a 2013 SSH server probably needs old algorithms, which is a security trade-off).
- L4: ARP/ping from the gateway to 10.10.10.10 through the network diagnostics, to fill the gateway's address table.

**Real-world check at the end** (needs the owner's go-ahead; read-only, SNMP GET only, nothing written to the switch):
1. The config flow finds the switch; the model shown matches `sysDescr`.
2. 64-bit counters present yes/no.
3. 24 ports with the right link state; port 1 shows 1000 Mbit.
4. RX/TX rates plausible against the gateway's `lan2` sensors.
5. Does the gateway's address table show the switch MAC on `lan2` (yes, or how often unknown)?
6. Does the gateway's `lldpcli` show APs on `lan2` *through* the switch (the LLDP pass-through risk)?
7. Switch poll load: CPU on the switch web UI, no timeouts over 24 h.
8. Router unique_ids and entity count unchanged.
9. Panel shows the switch with correct provenance labels.
10. Diagnostics download contains no community string.

## 6. Risks

- **Wrong community looks like an outage** and cannot be told apart. Handled with the connection step of the switch options and a clear error text.
- **`ifIndex` could change after a firmware update** and orphan the port entities. Mitigation: store a map ifIndex→ifDescr; on mismatch raise a Repairs issue instead of quietly creating new entities.
- **Device merge through MAC connections**: avoided in version 1.
- **pysnmp version conflict with core `snmp`**: handled by the range. pysnmp import time and memory are not measured; check during package 1.
- **The address table may rarely contain the switch MAC**, so the gateway edge may often be unknown. The manual entry carries version 1.
- **LLDP pass-through** may make today's "LLDP-verified" edges on `lan2` wrong. Check on the real network.
- **Fleet switches written into the switch entry's options** (Time Machine, Self-Healing): harmless, because the values stay consistent, but documented.

## What I did not check

- The switch itself and the HA instance (no device access; the `ha-dev` connection failed with EHOSTUNREACH).
- Whether firmware 1.10.3 has `ifXTable` / `dot1dBaseBridgeAddress`, and whether newer firmware for TL-SG3424 v1 exists.
- Whether pysnmp's UDP transport uses `connect` or `sendto`, which decides whether the new test guard catches it.
- How `device_tracker.py` registers devices (MAC connections).
- The full internals of `sensor.py` and `coordinator.py` and the frontend `DetailPanel`/`PortStrip`.
- The pysnmp release history before 7.1.34 (the PyPI page was cut off).
- I ran no tests.

## Questions for the owner

QUESTION: Which model is it really (TL-SG3424 / TL-SG3524 / SG2434)? | read it automatically from the switch / owner types it | recommend: read it automatically from the switch (sysDescr); TL-SG3424 is the only one of the three I know to exist, and the flow shows what it finds.
QUESTION: Support only this switch or any SNMP switch? | generic IF-MIB switch / only TL-SG3424 | recommend: generic IF-MIB with no model-specific code; address-table and LLDP probes later (L2).
QUESTION: Turn on SSH on the switch later, so the integration can read its MAC table? | keep it off, manual port entry only / turn it on later (L3, old SSH algorithms) | recommend: keep it off for version 1; decide after version 1 runs.
QUESTION: Look for a newer firmware for the switch (it may add LLDP)? | owner checks the TP-Link site / leave the 2013 firmware | recommend: owner checks; a change is the owner's own action, the integration stays read-only.
QUESTION: Is a port assignment entered by you acceptable as a topology source, labelled "eingetragen"? | yes, labelled and checked for contradictions / no, only measured edges | recommend: yes, labelled and checked for contradictions.
QUESTION: Which entities on by default? | link plus RX/TX rate per port on, the rest off (about 75 entities) / only link on | recommend: link plus RX/TX rate on.
QUESTION: Default poll interval? | 30 s / 60 s | recommend: 30 s (needed if only 32-bit counters exist).
QUESTION: New dependency pysnmp or own small SNMP code? | pysnmp>=7.1.27,<8 / own v2c codec | recommend: pysnmp.
QUESTION: May I run read-only SNMP queries from HA against 10.10.10.10 for the final acceptance check? | yes, owner present / owner runs them himself | recommend: yes, with the owner present.
QUESTION: Is the community string OK stored in the HA config entry like the router passwords (masked in diagnostics)? | yes / no, read only from a file | recommend: yes.

DECIDED: own config entry in domain `openwrt_router`, `data["device_kind"]="snmp_switch"`; routers without the key — no migration, no unique_id change.
DECIDED: switch runtime data has no `.coordinator` attribute (field `switch_coordinator`) — existing fleet loops skip switch entries without being touched.
DECIDED: outermost dispatch wrapper at the end of `__init__.py` — no enterprise module ever sees a switch entry.
DECIDED: `async_step_user` becomes a menu, router form moves to `async_step_router`, `user` called with input forwards to `router` — existing flow tests keep working.
DECIDED: entry unique_id `snmp_{host}_{port}`; entity unique_id `{entry_id}_swport_{ifIndex}_{metric}` — cannot collide with router ids.
DECIDED: SNMP via pysnmp (LeXtudio) `>=7.1.27,<8` in new `snmp_api.py`, which gets the same status as `api.py` — same library as HA core, maintained, asyncio.
DECIDED: rate rule — 64-bit counters when present, otherwise single-wrap 32-bit; rate unknown when gap × speed ≥ 2³² bytes or sysUpTime went backwards — "truth or unknown".
DECIDED: topology edge provenance `observed` / `configured` / `inferred` plus `conflict` attribute; no edge without evidence — the project's "truth or unknown" principle.
DECIDED: simulated SNMP agent `tests/snmp_switch_kit.py` on loopback, plus a UDP `sendto` guard in `conftest.py` — tests never reach real devices.

### Critical Files for Implementation
- /home/ubuntu/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/vergleich-zustand-widerspruch-b2e2e0/custom_components/openwrt_router/__init__.py
- /home/ubuntu/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/vergleich-zustand-widerspruch-b2e2e0/custom_components/openwrt_router/config_flow.py
- /home/ubuntu/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/vergleich-zustand-widerspruch-b2e2e0/custom_components/openwrt_router/topology_mesh.py
- /home/ubuntu/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/vergleich-zustand-widerspruch-b2e2e0/custom_components/openwrt_router/frontend/topology/src/api.ts
- /home/ubuntu/Entwicklungsprojekte/ha-openwrt-router/.claude/worktrees/vergleich-zustand-widerspruch-b2e2e0/tests/conftest.py

## Measured on the real switch (2026-11-30, read-only SNMP v2c GET/GETNEXT from VM 103)

- `sysName` = `TL-SG3424`, `sysDescr` = `24G Managed Switch`, `sysObjectID` = `1.3.6.1.4.1.11863.1.1.3`. The model is not in `sysDescr`. It is read from `sysObjectID` by a small table (`switch_model.MODELS`); `sysName` is only what the switch is called (the owner can rename it).
- `ifNumber` = 27.
- `ifXTable` exists: `ifName.1` = `port 1: Gigabit Copper`, `ifHCInOctets.1` is a Counter64. 64-bit counters are available.
- Port speed (corrected by a second read-only measurement of all 27 interfaces, 2026-11-30): a down port reports 0; up ports report 100 or 1000 correctly (measured 2026-11-30). Up at 1000 Mbit: ports 2, 4, 10, 11 (`ifHighSpeed` 1000, `ifSpeed` 1 000 000 000); up at 100 Mbit: ports 8, 9, 14 (`ifHighSpeed` 100, `ifSpeed` 100 000 000); every down port 0/0. The earlier note "`ifSpeed.1` = `ifHighSpeed.1` = 0 although port 1 runs at 1000 Mbit" was wrong: port 1 is down (`ifOperStatus` 2). So 0 stays "unknown" (never "0 Mbit/s"), and the speed of an up port may be used for the 32-bit wrap bound, the absurd-rate check and the contradiction check.
- The interfaces are ports 1–24 (`ifIndex` 1–24, all named `port N: Gigabit Copper`, no SFP ifIndexes) plus three non-port interfaces: 52800 `AUX` (`ifType` 23), 52801 `Loopback` (`ifType` 24) and 52804 `Vlan-interface10` (`ifType` **6**, `ifSpeed` 10 000 000, same `ifPhysAddress` as the ports), up with `ifHighSpeed` 0. `ifConnectorPresent` (`1.3.6.1.2.1.31.1.1.1.17`) is 1 on the 24 ports and 2 on the three non-ports. All 27 interfaces have Counter64 `ifHCInOctets` (0 on the non-ports). `ifAlias` is empty on the ports.
- `dot1dBaseBridgeAddress` answers (`c0:4a:00:…`), same value as `ifPhysAddress.1`. The switch MAC for the gateway address-table match is available.

## 7. Contract (package 0)

Later packages build against this section. Where it differs from sections 1–6, this section wins; the measured facts above win over both. All line references are to `main` at 8602c83.

### 7.1 Iron rule (adopted)

The owner approved the rule; the package-1 PR (#90, `snmp_api.py`) adds it to CLAUDE.md "Architektur — Eiserne Regeln":

```
api.py (HTTP/SSH) und snmp_api.py (SNMP)  ← ALLE Netzwerkaufrufe. Nie woanders.
```

English: "api.py (HTTP/SSH) and snmp_api.py (SNMP): all network calls, never anywhere else."

### 7.2 Config entry: data, options, unique_id

`entry.data` (written once by the config flow, changed only by the `connection` step of the switch options):

| Key | Type | Value |
|---|---|---|
| `device_kind` | str | always `"snmp_switch"`. Router entries have no such key; `is_switch_entry(entry)` is `entry.data.get("device_kind") == "snmp_switch"`. |
| `host` | str | IP or host name, checked by `_validate_host` (`config_flow.py:102`). Same key as routers (`CONF_HOST`, `const.py:93`). |
| `port` | int | UDP port, default `161`. Same key as routers (`CONF_PORT`, `const.py:94`). |
| `community` | str | SNMP v2c community; typed by the owner. Added to `DIAGNOSTICS_TO_REDACT` (`const.py:284`) in package 3, together with the config flow that first stores it. |
| `snmp_version` | str | always `"2c"` in version 1. |
| `sys_object_id` | str | optional (package 3): sysObjectID seen at setup / last connection change; absent when not reported. |
| `bridge_mac` | str | optional (package 3): `dot1dBaseBridgeAddress` seen then, `"aa:bb:cc:dd:ee:ff"`; absent when not reported. Redacted in diagnostics. The `connection` step refuses a new address whose device reports another value for a stored key, or no longer reports it (unknown is not "the same"); a key the entry did not know is learned. Both keys are replaced on a change, never carried over. A new switch whose bridge MAC another switch entry stored aborts as `switch_already_configured`. |

`entry.options` (switch options flow; merged into the existing options like `config_flow.py:137–138`, because fleet switches write through to every entry of the domain):

| Key | Type | Default | Meaning |
|---|---|---|---|
| `scan_interval` | int (s) | `30` | 15–300; capped at 25 while only 32-bit counters exist. |
| `switch_port_map` | dict[str, int] | `{}` | router **config entry_id** → switch `ifIndex` the router is plugged into. A router that is not in the map is "unknown"; `None` is never stored. The gateway router in this map names the switch port that faces the gateway; the gateway may appear in the maps of several switches (each names its own gateway-facing port), every other router in at most one (see 7.4). |
| `switch_gateway_port` | str | absent | gateway port name (as in the gateway's `port_stats[].name`, e.g. `"lan2"`) that the owner says the switch hangs on. Absent = unknown. |

The options store router **entry_ids** (stable when a router's MAC or host name changes). Package 5b translates them into router node ids (`router_node_id`, `topology_diagnostic.py:276`) before calling `topology_switch.py`; the pure module only ever sees node ids.

Entry unique_id: `f"snmp_{host.lower()}_{port}"`. Router ids are `"{host}_{port}"` (`config_flow.py:661–664`, `_compute_unique_id`), so the `snmp_` prefix cannot collide.

### 7.3 Switch snapshot (what the switch coordinator delivers)

Source: `SnmpSwitchClient.async_poll` of package 1 (PR #90, `snmp_api.py` on `feature/switch-1-snmp-client`, head 8c26bbb). The client returns raw values (`SnmpPollResult`: `if_table`/`if_x_table` column name → {ifIndex: `SnmpValue`}, `octet_width`, `incomplete_columns`, `truncated`, `bridge_address`); `switch_model.py` (package 2) turns them into this snapshot. This section holds for that head and for the changes announced for it (a walk reports when it was cut off, per-interface octet width with a 32-bit fallback, host resolution, optional ifLastChange/ifCounterDiscontinuityTime).

`switch_coordinator.data` is a plain JSON-able `dict` (no dataclass, so diagnostics and the topology module read it without imports). **Unknown is always `None`, never `0` and never `""`**: the client's `SnmpValue.text()` returns `""` for a missing or empty value; the model layer converts every `""` to `None`.

#### Two poll kinds, one snapshot

| Poll | Interval | Reads (client constants) |
|---|---|---|
| static | about every 10 min | system group, `ifNumber`, `dot1dBaseBridgeAddress`, `ifDescr`, `ifType`, `ifSpeed`, `ifPhysAddress`, `ifName`, `ifHighSpeed`, `ifConnectorPresent`, `ifAlias` (`STATIC_IF_COLUMNS`, `STATIC_IF_X_COLUMNS`) |
| counter | `scan_interval`, about every 30 s | `sysUpTime`, `ifAdminStatus`, `ifOperStatus`, errors, discards, octets (`COUNTER_IF_COLUMNS` plus `OCTETS_64` or `OCTETS_32`) |

- The coordinator runs a **static poll first** (setup and every first refresh), then counter polls; a static poll is due again after 10 min (monotonic clock), and runs at once in the same refresh when the counter poll found a restart. When a counter poll names another set of interfaces than the **previous counter poll**, one extra static poll runs at once, at most one such extra poll per 10 min (a lasting difference between the static and the counter list triggers nothing; a restart always triggers). A failed static poll stays due, also the one a restart asked for. While any listed port has `counter_width` 32 the interval is capped at **25 s** (logged once): the real gap between two counter readings is the interval plus the poll time and must stay < 34.36 s. The counter poll's time stamp for rates is the middle of the poll (end − duration / 2). One poll at a time: a refresh that comes while a poll runs joins it (and fails when that poll's task was cancelled); a whole refresh is bounded by 45 s.
- The snapshot merges the **last successful static poll** (device fields, the port list, names, types, speeds, MACs) with the **last successful counter poll** (states, counters, rates, uptime). Each part keeps its values until the next successful poll of the same kind replaces them.
- The **port list comes from the static poll only**: a port is listed when the last static poll reported its `ifType` as 6, 117, 62 or 69 and its `ifConnectorPresent` not as false(2) (a device without that column, or a row without a value, is judged by `ifType` alone). An ifIndex seen in a counter poll without a static row (no ifType yet, e.g. a module plugged in after the last static poll) is **not listed** until the next static poll.
- Times: `static_polled_at` and `counter_polled_at` are the ISO 8601 UTC end times of the two polls in effect; `polled_at` is the later of the two (the age of the newest data in the snapshot). A time is `None` while that kind has not succeeded yet.

#### Completeness

The client caps each column at **64 rows** (`MAX_ROWS_PER_TABLE`, the guard) and each poll at a varbind budget computed from its column lists: columns × 65 (64 rows + 1 spare row that tells "exactly 64" from "cut off") + scalars (`snmp_api.poll_budget`): **526** for the static poll (8 columns, 6 scalars), **652** for the counter poll (6 state/error columns + both octet pairs, sysUpTime + the 64-bit probe). So the row cap, never the budget, ends a walk: a switch with up to 64 interfaces is read in full, one with more is cut off at row 64 with stop reason `row_cap` (`SnmpPollResult.stop_reasons`). 32 varbinds per request, requests strictly one after another. A walk that hits a cap or a non-advancing agent is reported in `incomplete_columns`. (Fix round of PR #95; before, a flat 256 cut every counter poll off at about 31 interfaces. The open point "scale the budget with `ifNumber`" is closed by this.)

- `complete: bool` is `True` only when a static and a counter poll have both succeeded and neither had an incomplete column or truncation (an unreadable `incomplete_columns` / `truncated` counts as truncated).
- `incomplete: list[str]` names the incomplete columns of those two polls by their MIB names (`"ifOperStatus"`, `"ifHCInOctets"`, ...), sorted; empty when complete.
- Counter poll: a value from an incomplete column is `None` for **every** port, and an incomplete octet column is no baseline for the next rate.
- Static poll (owner decision, fix round of PR #95: keep the last known list and mark it incomplete): rows that were read are taken as they are. A walk is in ifIndex order, so for an ifIndex **beyond the last row read** of a cut-off column the value of the previous static poll is kept (including the port itself when `ifType` was cut off: it stays listed); an ifIndex below that row that is no longer reported is gone. On the very first static poll there is nothing to keep: what was read is listed, the rest is `None` / not listed. `speed_mbps` needs both `ifSpeed` and `ifHighSpeed` read for that row, else the previous value (or `None`).
- In both cases `complete` is `False` and `incomplete` names the cut-off columns, and `rx_bps`/`tx_bps` are `None` for every port while `complete` is `False`.

#### Shape

```python
{
    "entry_id": str,              # the switch config entry
    "host": str,                  # entry.data["host"]
    "reachable": bool,            # False when the last poll failed: no answer, a broken reply, the 45 s deadline or an internal error; port values are then not trusted
    "complete": bool,             # see "Completeness"
    "incomplete": list[str],      # MIB column names, sorted
    "polled_at": str | None,          # later of the two below
    "static_polled_at": str | None,   # ISO 8601 UTC, end of the last successful static poll
    "counter_polled_at": str | None,  # ISO 8601 UTC, end of the last successful counter poll
    "ports_renumbered": bool,     # a port shows another ifName (else ifDescr) than when first seen (package 2)
    "renumbered_if_indexes": list[int],  # those ifIndexes, sorted; [] when ports_renumbered is False
    "device": {
        "sys_name": str | None,       # 1.3.6.1.2.1.1.5.0, what the switch is called (default "TL-SG3424", the owner can rename it)
        "sys_descr": str | None,      # 1.3.6.1.2.1.1.1.0, e.g. "24G Managed Switch"
        "sys_object_id": str | None,  # 1.3.6.1.2.1.1.2.0, dotted, e.g. "1.3.6.1.4.1.11863.1.1.3"
        "enterprise_id": int | None,  # arc after 1.3.6.1.4.1 (11863), generic
        "manufacturer": str | None,   # from enterprise_id by a tiny table ({11863: "TP-Link"}), else None (package 2)
        "model": str | None,          # from sys_object_id by the table switch_model.MODELS ({"1.3.6.1.4.1.11863.1.1.3": "TL-SG3424"}), else None; never from sys_name (the owner can rename the switch)
        "uptime_s": float | None,     # sysUpTime / 100, from the counter poll
        "bridge_mac": str | None,     # dot1dBaseBridgeAddress, else ifPhysAddress of the lowest listed port that has a valid one; "aa:bb:cc:dd:ee:ff"
        "counter_width": 64 | 32 | None,  # client has_hc_counters: True -> 64, False -> 32, None -> None
        "poll_duration_s": float | None,  # duration of the last counter poll (entity `poll_duration`, 7.5) (package 2)
    },
    "ports": [                    # ifType 6/117/62/69 and ifConnectorPresent not false(2), sorted by if_index
        {
            "if_index": int,
            "name": str | None,          # ifName, e.g. "port 1: Gigabit Copper"
            "descr": str | None,         # ifDescr
            "alias": str | None,         # ifAlias
            "if_type": int,              # 6, 117, 62 or 69
            "mac": str | None,           # ifPhysAddress, normalised like bridge_mac
            "admin_state": str | None,   # ifAdminStatus mapping below
            "oper_state": str | None,    # ifOperStatus mapping below
            "speed_mbps": int | None,    # rule below; never 0
            "counter_width": 64 | 32 | None,  # client octet_width[ifIndex]; None when the interface has no octet counters
            "counters": {                # raw counters of the last counter poll, None when not read or incomplete
                "in_octets": int | None, "out_octets": int | None,
                "in_errors": int | None, "out_errors": int | None,
                "in_discards": int | None, "out_discards": int | None,
            },
            "rx_bps": float | None,      # None = unknown (first poll, incomplete, wrap not provable, uptime went back, gap too long)
            "tx_bps": float | None,
        },
    ],
}
```

#### Value rules

- `ifOperStatus` (INTEGER): 1 `"up"`, 2 `"down"`, 3 `"testing"`, 4 `"unknown"`, 5 `"dormant"`, 6 `"not_present"`, 7 `"lower_layer_down"`; any other value or kind → `None`. `ifAdminStatus`: 1 `"up"`, 2 `"down"`, 3 `"testing"`, else `None`.
- `speed_mbps`: `ifHighSpeed` (Mbit/s) when it is > 0; otherwise `ifSpeed` (bit/s) / 1 000 000 when 0 < `ifSpeed` < 4 294 967 295 and the result is ≥ 1; `ifSpeed` = 4 294 967 295 is the "too fast for this column" sentinel and means "use `ifHighSpeed`", so with `ifHighSpeed` 0 or missing the speed is `None` and the port is "too fast for 32-bit": its 32-bit rates are `None`. 0 is always unknown (measured: a down port reports 0; up ports report 100 or 1000 correctly, 2026-11-30).
- `bridge_mac` and `mac`: the client delivers `dot1dBaseBridgeAddress` / `ifPhysAddress` as raw octets (`SnmpValue.kind == "octets"`, `bytes`). Exactly 6 bytes → `"aa:bb:cc:dd:ee:ff"`; any other length, all zero, or another kind → `None`.
- Octet counters per port come from the columns `octet_width` names (64 → `ifHCInOctets`/`ifHCOutOctets`, 32 → `ifInOctets`/`ifOutOctets`); the 32-bit wrap bound is max(known speed, 1 Gbit/s), so a 32-bit rate is only computed when the poll gap is < 34.36 s (less for a faster port), otherwise `None`.
- Kinds: states and `ifType` only as INTEGER; speeds as Gauge32 or INTEGER; error/discard counters as Counter32 or Counter64; octets only in the counter kind of their width (Counter64 for 64, Counter32 for 32); texts only from OCTET STRING; anything else, a negative value or one outside the kind's range is `None`.
- Rates (package 2, `switch_model.py` module docstring holds the full rule): between two consecutive successful counter polls A and B, with the caller's monotonic clock. `None` when: no A; elapsed ≤ 0, not finite or > 900 s; `sysUpTime` missing in A or B; `sysUpTime` went backwards or its advance differs from the elapsed time by more than max(5 s, 10 %) (a restart: every rate `None`, and the coordinator runs a static poll at once; going backwards is no restart when the advance modulo 2³² hundredths matches the elapsed time, i.e. sysUpTime wrapped after ~497 days); the port's octet width changed; a value is not of its width's counter kind or comes from an incomplete column; 64-bit counter went backwards; 32-bit and the port's `oper_state` was not `"up"` in A and in B (a link change can reset a counter); 32-bit and the port is "too fast for 32-bit" (sentinel `ifSpeed`, no `ifHighSpeed`); 32-bit with elapsed × max(port speed, 1 Gbit/s) / 8 ≥ 2³² bytes (elapsed must be < 34.36 s at 1 Gbit/s; RFC 2863 requires 64-bit counters above 650 Mbit/s); the rate exceeds 1.5 × the known port speed or, with unknown speed, 1 Gbit/s for 32-bit counters and 1 Tbit/s for 64-bit counters (nothing is clamped); the ifIndex was renumbered (its name changed between two static polls: the shown rate is dropped at once and the next counter poll has no baseline); the counter poll's complete `ifOperStatus` names another set of interfaces than the previous counter poll's (every rate of that poll); `complete` is `False`; `reachable` is `False`. Limit: counters cleared by hand on an up 32-bit port, with the new value below the old, read as one wrap; the ceiling catches most of them.
- A failed poll keeps the counter baseline. The next successful counter poll is judged by the rules above (a 64-bit delta across a missed poll is a true average; a restart in the gap is caught by `sysUpTime`).
- On a failed poll — no answer, a broken reply (`SnmpError`), the 45 s deadline, or an internal error — the coordinator replaces `data` with a snapshot whose `reachable` is `False` (Home Assistant itself would keep the old `data`), then raises `UpdateFailed`. States, counters and names keep their last values; rates are `None`. The snapshot never holds the error text or the community.
- ifIndex stability: the first static poll that lists a port fixes its name (ifName, else ifDescr). A later static poll with another name for that ifIndex sets `ports_renumbered`; the data stays at its ifIndex (nothing is moved), the index has no rate across the change, and the flag clears when the names match again. An unknown name (column incomplete or empty) is no mismatch; new ports are learned, not flagged. A counter poll whose complete `ifOperStatus` column names another set of interfaces than the previous counter poll's complete column sets `interfaces_changed`; the coordinator then runs a static poll at once, at most once per 10 min. Package 4 raises the Repairs issue from the flag.
- If package 2 adds `ifLastChange` or `ifCounterDiscontinuityTime`, a changed discontinuity time makes that port's rates `None` for that poll; the fields are optional and not part of this contract yet (each would add 65 varbinds to the counter poll's budget).

### 7.4 Topology node and edges (output of `topology_switch.py`)

Field names follow what `topology_mesh.py` emits today and what the frontend adapter reads: node `type: "switch"` and `attributes.gateway_port` / `attributes.ap_count` (`topology_mesh.py:1266–1279`, read in `frontend/topology/src/api.ts:924–933`, type `SwitchNode` in `types.ts:246–251`); edge `relationship`, `inferred`, `attributes.detection_method`, `attributes.gateway_port`, `attributes.ap_port` (`topology_mesh.py:891–908`, read in `api.ts:726–761`); router `attributes.entry_id` (`topology_mesh.py:1651`, **only set when Network Intelligence is on**, line 1648: package 5b must translate option entry_ids with `router_node_id(data.router_info, host)` from each loaded entry, never through this attribute); router `attributes.port_stats[].name/up/speed_mbps` (`topology_diagnostic.py:250–253`); `attributes.node_status` (`topology_mesh.py:1647`). New fields are additive; the current adapter ignores them, so package 5b alone changes nothing visible except the switch row.

Managed switch node (always present when a switch snapshot is given, reachable or not):

```python
{
    "id": "switch:managed:<entry_id>",     # cannot collide with the inferred "switch:<gw-mac>:<port>"
    "type": "switch",
    "label": sys_name or host,
    "source": "ha-openwrt.mesh_aggregator",  # MESH_SOURCE, topology_mesh.py:58
    "inferred": False,
    "inference_reason": None,
    "managed": True,
    "role": "switch",
    "attributes": {
        "entry_id": str,
        "host": str,
        "model": str | None, "sys_name": str | None, "sys_object_id": str | None,
        "bridge_mac": str | None,
        "reachable": bool,
        "node_status": "online" | "offline",   # = reachable
        "gateway_port": str | None,            # anchor port P on the gateway, None = "Anschluss unbekannt"
        "uplink": {                            # None when there is no gateway edge
            "gateway_port": str | None, "switch_port": int | None,
            "provenance": "observed" | "configured", "conflict": [...] | None,
        } | None,
        "ap_count": int,                       # routers with an edge from this switch
        "ports": [                             # same order as the snapshot
            {"if_index": int, "name": str | None, "alias": str | None,
             "oper_up": bool | None, "admin_up": bool | None,
             "speed_mbps": int | None, "rx_bps": float | None, "tx_bps": float | None,
             "routers": [router_node_id, ...]}  # configured on this port, sorted
        ],
    },
}
```

Edges (`relationship: "lan_uplink"` for all of them, so `_is_wired_uplink_edge`, `topology_mesh.py:298`, and the adapter's uplink map, `api.ts:639–644`, accept them):

| Edge | id | `inferred` | `attributes.detection_method` | `attributes.provenance` | `attributes.switch_port` |
|---|---|---|---|---|---|
| gateway → switch, address table | `<gw>--switch--<switch id>` (pattern of `topology_mesh.py:1284`) | `False` | `"fdb"` (switch MAC in `port_fdb_map`) or `"arp_port"` (switch IP in `trunk_port_map`, i.e. the FDB port of the MAC that answered ARP, `api.py:4972`) | `"observed"` | the gateway's port in the owner's map, else `None` |
| gateway → switch, owner only | same | `False` | `"manual"` | `"configured"` | as above |
| switch → router, owner entry | `<switch id>--trunk--<router>` (pattern of `topology_mesh.py:1311`) | `False` | `"manual"` | `"configured"` | `int` |
| switch → router, only the gateway table / LLDP on port P | same | `True` (`inference_reason: "behind_managed_switch"`) | `"gateway_port_shared"` or `"lldp_via_switch"` | `"inferred"` | `None` ("Port unbekannt") |

Both observed methods prove "reachable behind gateway port P", not "cabled directly to P" (another unmanaged switch may sit in between); the UI words them "hinter lan2", never "an lan2".

Every edge produced by `topology_switch.py` carries `link_type: "lan"`, `provenance`, `switch_port` (int or `None`), `gateway_port` (gateway → switch only, else `None`), `ap_port` (router side, `None` when unknown) and `conflict` (`None` or a non-empty list sorted by `reason`).

`ap_port` is copied only from an LLDP edge (`to_port`, the router's own report). `ap_port: "wan"` on the gateway edges from DHCP and ARP (`topology_mesh.py:905`, `:948`) is a hard-coded assumption, not a measured port, so it is not copied and never used for `speed_mismatch`.

Port names keep the spelling of their source (`port_fdb_map`, `port_stats[].name`, the owner's entry); comparisons between them are case-insensitive, so the inferred node `switch:{gw}:LAN2` is replaced by an anchor on `lan2` and `gateway_port` still matches `port_stats`.

Conflict entries are `{"reason": str, ...}`. The complete list of reasons:

| reason | set on | extra keys |
|---|---|---|
| `port_down_router_online` | configured edge (gateway → switch or switch → router) whose switch port has `oper_state` `"down"`, `"lower_layer_down"` or `"not_present"` while the router is `node_status == "online"` and had a wired uplink edge in the input; switch reachable | `if_index` |
| `speed_mismatch` | edge with a configured switch port, when BOTH the switch port speed and the router's port speed are known and non-zero and differ; the router port is the anchor port (gateway) or an LLDP `to_port` (other routers), never the assumed `"wan"` | `switch_mbps`, `router_mbps`, `router_port` |
| `gateway_port_differs` | gateway → switch edge when the owner's `switch_gateway_port` is not among the ports the address tables name for the switch: the one observed port, or the several ports of an ambiguous observation (which then gives no anchor, so the edge is `configured`) | `observed` (sorted list of ports), `configured` |
| `replaces_observed_uplink` | configured switch → router edge that replaced a non-inferred (measured or LLDP-verified) uplink of the router, unless that uplink's gateway port is the switch's anchor port (then the entry only refines it) | `edge_id`, `detection_method`, `gateway_port`, `anchor_port` (the switch's anchor or `None`) |
| `router_has_other_uplink` | configured switch → router edge while the router keeps a wireless uplink (`wifi_uplink`, or `link_type: "wifi"`) or a wired uplink from another router (chain) | `edge_id` |

The owner's entry is never dropped because of a contradiction: it stays drawn as `configured` and the conflict shows what it contradicts.

Resolution rules for the cases the plan leaves open:

- The anchor port P is the observed port when the address tables give exactly one port (case-insensitive); the owner's `switch_gateway_port` only when nothing unambiguous is observed. FDB and trunk map naming different ports, or the switch's MACs on different ports: no observed anchor. A MAC whose spellings in `port_fdb_map` normalise to the same address but name different ports is dropped. A switch MAC that equals a router node id (router ids are MACs) is ignored.
- A configured switch → router edge replaces the router's wired uplink edges from the gateway or from an inferred `switch:{gw}:{port}` node, and any `mesh_member` edge (subnet fallback, an unverified guess): one parent per router. Wireless uplinks and wired uplinks from another router stay and give `router_has_other_uplink`.
- A port map value that is not a positive int, or an ifIndex the switch does not report: the entry is ignored (no fact). A router other than the gateway that the owner put on two switches: ignored on both. The gateway may be on several switches (each names its gateway-facing port). Two snapshot rows with the same ifIndex: both dropped.
- Two managed switches anchored on the same gateway port: both keep their gateway edges, but neither replaces the inferred switch and neither gets inferred router edges.
- With no anchor port, nothing is routed behind the switch; gateway edges without a `gateway_port` are never routed behind a switch.
- Switch not reachable: the node stays (`node_status: "offline"`), its ports show `oper_up`, `admin_up`, `speed_mbps`, `rx_bps`, `tx_bps` as `None`, and no port-based conflict is computed.

LLDP's existing `attributes.conflicts` (plural, `topology_mesh.py:745`) is a different, older field and stays untouched.

`meta.inference_used` (`topology_mesh.py:1851–1854`) picks up the inferred edges automatically.

### 7.5 Entity unique_ids and device

- Port entities: `f"{entry_id}_swport_{if_index}_{metric}"`, metric ∈ `link`, `rx_rate`, `tx_rate`, `speed`, `in_errors`, `out_errors`, `in_discards`, `out_discards`, `admin_state`.
- Device entities: `f"{entry_id}_switch_{metric}"`, metric ∈ `reachable`, `uptime`, `ports_up`, `counter_width`, `poll_duration`.
- Device: identifiers `{(DOMAIN, entry_id)}` (router pattern, `sensor.py:737`), no MAC `connections` in version 1.
- Runtime data: attribute `switch_coordinator`, never `coordinator` (fleet loops such as `topology_mesh.py:1588–1607` use `getattr(runtime, "coordinator", None)` and skip it).

### 7.6 Pure topology module interface (package 5a, called by 5b)

```python
build_switch_topology(
    nodes, edges, *,                  # mesh lists after _detect_switch_nodes (topology_mesh.py:1688–1695); never mutated
    gateway_id: str | None,           # the gw_rid _detect_switch_nodes used
    gateway_fdb: Mapping[str, str] | None,        # gateway port_fdb_map {mac -> port}
    gateway_trunk_map: Mapping[str, str] | None,  # gateway trunk_port_map {ip -> port}
    switches: Sequence[Mapping],      # {"snapshot": <7.3>, "port_map": {router_node_id: if_index}, "gateway_port": str | None}
) -> SwitchTopologyResult(nodes, edges, removed_node_ids, removed_edge_ids)
```

`nodes`/`edges` in the result are complete new lists (kept input items in input order, new items appended sorted by id), so 5b replaces `all_nodes`/`all_edges` with them.

### 7.7 Test guard

`tests/conftest.py` blocks, besides TCP `connect`, every UDP `sendto`/`sendmsg` to a non-loopback address, `send`/`sendall`/`sendmsg` on a UDP socket whose peer is not loopback, and name resolution of a non-loopback host name through `socket.getaddrinfo`/`loop.getaddrinfo` (so `create_datagram_endpoint` with a host name fails before any DNS query). Loopback names and IP literals keep working. Known gaps are listed in the guard's comment (raw `_socket.socket`, `os.write` on a connected socket, a bound method captured before the fixture, the Windows Proactor loop). The simulated SNMP agent of package 1 therefore must listen on 127.0.0.1.

### 7.8 Notes for packages 5b and 6a (review of PR #88/#92)

- **Two incoming uplinks on one AP** (`router_has_other_uplink`): the adapter keeps the last edge per AP (`api.ts:756`, `uplinkMap.set`). 6a must prefer the configured switch edge and show the conflict, or the result depends on edge order.
- **No line to a switch id**: `layout.ts:97` only draws to AP or gateway bounds (`bounds.get(ap.uplinkTo)`), so an AP whose parent is `switch:managed:…` gets no line. 6a adds the `switch-uplink` edge kind.
- **Wiring view parent**: `WiringView.tsx:120` falls back to the gateway's name when the parent id is unknown (`nameById.get(ap.uplinkTo) ?? data.gateway.name`), so an AP behind the switch would read "gateway". 6a adds the switch to `nameById`.
- **Rerouted LLDP edges lose their LLDP details** (neighbour, chassis, capabilities, `conflicts`): the `lldp_via_switch` edge keeps only `ap_port`. 6a shows the AP's LLDP data from the AP node, or a later 5a change copies the LLDP attributes into the new edge.
- **The switch shows up as a client**: its own IP/MAC appear as a gateway client and on the gateway's port strip. 5b filters the switch's `bridge_mac`, port MACs and host IP like the known-router filter (`topology_mesh.py:1697–1715`).
- **Entry ids**: router `attributes.entry_id` exists only with Network Intelligence on (`topology_mesh.py:1648–1651`); 5b translates `switch_port_map` keys with `router_node_id` from each loaded entry.

### 7.9 How package 5b wired it (for 6a/6b)

- `topology_mesh.build_mesh_snapshot` calls `build_switch_topology` once, right after `_detect_switch_nodes`, only when at least one switch entry has a snapshot (`runtime_data.switch_coordinator.data` is a dict; `topology_mesh._switch_inputs`, sorted by entry_id). Without one, nothing of 5b runs: `tests/test_topology_mesh.py::TestManagedSwitchWiring::test_mesh_without_switch_entry_identical` compares the snapshot byte for byte with `tests/fixtures/mesh_no_switch_golden_v1540.json` (recorded on main 8f99ec4 from the fleet in `tests/mesh_switch_kit.py`).
- `gateway_id` is the first gateway of `_ordered_gateways` (the one `_detect_switch_nodes` uses whenever it runs), also when the gateway has no `trunk_port_map`; `gateway_fdb` / `gateway_trunk_map` are that gateway's `port_fdb_map` / `trunk_port_map`.
- `switch_port_map` keys (router entry_ids) are translated with `router_node_id(data.router_info, host)` of every **loaded** router entry; a key of a router that is not loaded, or no router at all, is dropped before the pure module sees it.
- With only switch entries and no loaded router the mesh stays empty (no router, no topology; `test_fleet_loops_skip_switch` of package 3 keeps that).
- The switch is never a client: client entries, client nodes and their `has_client` edges whose MAC is the switch's bridge MAC or a port MAC, or whose node IP is the switch host, are removed. The gateway's port strip (`port_stats[].connected_devices`) is left as it is: the switch really sits behind that port.
- Port options step `ports` of `SwitchOptionsFlow` (menu `switch_menu`: `switch`, `connection`, `ports`): one select per router entry (field key = the router's title made plain; host, then entry_id added on a clash), values `"unknown"` or an ifIndex the switch lists (a stored ifIndex it no longer lists stays selectable as `"<n>: –"`), plus `switch_gateway_port` (gateway port names from `topology_mesh.gateway_port_names`, or typed: `^[A-Za-z0-9][A-Za-z0-9._@:-]{0,31}$`). "unknown" removes the router from the map / removes the gateway port; ids of deleted router entries leave the map on save. The dialog aborts with `switch_ports_unknown` while the switch has no snapshot. No cross-switch check in the dialog: a router other than the gateway that sits on two switches is ignored on both by the pure module (7.4).

### 7.10 How package 6 shows it (6a + 6b, one PR)

- Adapter: `frontend/topology/src/switch/switchModel.ts` (pure, no React) turns `switch:*` nodes and their `lan_uplink` edges into `SwitchNode` (`managed`, `entryId`, `host`, `model`, `reachable`, `uplink`, `ports`). The gateway → switch uplink comes from the edge into the switch, falling back to `attributes.uplink`; an unreachable switch has every port value `null`. A missing or unknown `provenance` counts as `inferred`.
- Several uplinks on one AP (7.8): `api.ts` ranks them with `uplinkRank`; a `configured` edge from a managed switch wins over any other, whatever the edge order (test runs the fixture with the edges reversed).
- Card: `switch/SwitchNodeCard.tsx`; the front panel puts odd ports on top, even below. LED state is told by shape and glyph as well as colour (filled / hollow / × / dashed ?); contrast of every LED, mark and legend icon is ≥ 3:1 on `--bg` and `--bg2` (brand test plus `switch.test.mjs`). The activity blink is CSS only and stops under `prefers-reduced-motion`. No DetailPanel entry: tapping a port shows its details inside the card.
- Lines: `layout.ts` adds `switch-uplink` edges gateway → switch and switch → AP; `ConnectionLayer.tsx` draws solid (observed), solid with "eingetragen" (configured), dashed with "?" (inferred) and a "!" marker for any conflict reason. Lines are static (no flow animation).
- Samples: `switch/switchFixture.json` is generated by `tests/test_switch_panel_fixture_v1540.py` from `mesh_switch_kit` through `build_mesh_snapshot` (scenarios anchored, conflict, unreachable, unanchored, configured_gateway, inferred_only; `SWITCH_WRITE_FIXTURE=1` rewrites it). The dev page shows one with `?switchmock=<scenario>` (DEV only).
- Bundle rebuilt, `_PANEL_VERSION = "20261130-switch6"`, pinned in `tests/test_panel_brand_bundle.py`.
- Known: in the `unanchored` scenario the badge of the inferred switch's line to an AP can sit partly under the managed switch card (cards are drawn above lines).

### 7.11 Switch warnings (1.55.0, plan `docs/plans/2026-12-01-switch-warnungen.md`)

Everything here is **additive**: no field of 7.3 changes its meaning, no unique_id of 7.5 changes. Topology (7.4/7.6) and panel (7.10) are untouched.

#### Poll kinds

| Poll | Interval | Reads | Failure |
|---|---|---|---|
| counter (7.3) | `scan_interval` | plus the in-broadcast/-multicast packet columns: `ifHCInBroadcastPkts` `.31.1.1.1.9` / `ifHCInMulticastPkts` `.8` on a 64-bit switch, else `ifInBroadcastPkts` `.3` / `ifInMulticastPkts` `.2` (`PKTS_64` / `PKTS_32`); budget 12 × 65 + 2 = **782** | as before (`reachable: False`) |
| private `loop_state` | 120 s, and at once when a storm starts (at most once per 60 s) | LoopState `.2.1.5.4.1.5`, BlockState `.6` | own path, see below |
| private `protection` | 600 s | one GET: LD global/interval/recovery `.2.1.5.1–3.0`, `stpEnable`/`rstpEnable`/`mstpEnable` `.4.1.1.1–3.0`, `stpEnableStatus` `.4.1.3.1.0`, `stpMode` `.4.1.3.2.0`, DoS global `.8.4.1.1.0`, `dot1dStpTopChanges` `1.3.6.1.2.1.17.2.4.0`; columns LD State/ProcessMode/RecoverMode `.2.1.5.4.1.2–4`, storm control `.6.2.2.1.1.2–4`, DoS type name/enable `.8.4.2.1.1.2–3` | own path |

Private OIDs are below `1.3.6.1.4.1.11863.1.1.3` and are only read when `sys_object_id` is in `switch_model.PRIVATE_PROFILES` (today only the TL-SG3424). Rules of a private poll (`snmp_api.SnmpSwitchClient.async_poll_private`): only the named scalars and columns, never a subtree; one column per GETBULK with max-repetitions ≤ 10; 0.1 s pause before every private request; at most 32 rows per column; GET/GETBULK only (no SET is encodable at all); a whole private poll ≤ 10 s. A protection GET without any of its objects, or a `loop_state` poll whose LoopState column is empty, means "not supported" (kind off until the entry is reloaded).

Schedule: a refresh runs the static/counter part exactly as in 7.3; then, only when that part succeeded, at least 15 s of the 45 s deadline are left and this is not the first refresh, **at most one** due private kind (`loop_state` before `protection`). A failed private poll never sets `reachable: False` and never raises `UpdateFailed`: the values of that kind become `None`, the kind backs off (2 × its interval, doubling, at most 60 min; one INFO line on the first failure and one on recovery). Crash guard: a kind whose private poll **failed** (no or a broken answer) is a suspect until the next counter poll reaches the switch; when that counter poll finds a restart (7.3), the kind is suspended until the entry is reloaded (Repairs issue R3), any other answer clears the suspicion. (Changed in the implementation from "started at most 120 s before the restart": `loop_state` runs every 120 s, so nearly every unrelated restart would have hit that window.)

#### Snapshot additions

```python
{
    # ... 7.3 ...
    "storm_if_indexes": list[int] | None,   # ports (ifIndex) whose storm state is active; None while no port is active and either no port has a known state or a port with an unknown state has an on streak running (a storm through a restart)
    "device": {
        # ... 7.3 ...
        "private_profile": str | None,   # "tplink_sg3424" or None
    },
    "protection": {
        "supported": bool,               # private_profile is not None
        "polled_at": str | None,         # ISO end of the last good protection poll
        "loop_polled_at": str | None,    # ISO end of the last good loop_state poll
        "complete": bool,                # the last protection poll read every scalar and column in full
        "kinds": {"protection": str, "loop_state": str},  # "pending" | "ok" | "failed" | "unsupported" | "suspended" | "off"
        "loop_detection": {"enabled": bool | None, "interval_s": int | None, "recovery_intervals": int | None},
        "stp": {"enabled": bool | None, "mode": "off" | "stp" | "rstp" | "mstp" | None, "topology_changes": int | None},
        "dos_prevention": {"enabled": bool | None, "types": [{"name": str, "enabled": bool | None}]},
        "ld_if_indexes": list[int] | None,                # ports with loopback detection on
        "storm_control_if_indexes": list[int] | None,     # ports with any storm control level set
        "unprotected_if_indexes_with_link": list[int] | None,  # link up, loopback detection off
        "loop_if_indexes": list[int] | None,              # looped or blocked (R2)
        "loop_detected": bool | None,                     # R2
        "no_loop_protection": bool | None,                # R1
    },
    "ports": [
        {
            # ... 7.3 ...
            "counters": {..., "in_broadcast_pkts": int | None, "in_multicast_pkts": int | None},
            "in_bcast_pps": float | None,   # packets/s, rules of the bit rates (below)
            "in_mcast_pps": float | None,
            "storm": {"active": bool | None, "kinds": list[str], "since": str | None, "peak_pps": float | None,
                      "thresholds": {"broadcast": float, "multicast": float}},  # on thresholds in force (packets/s)
            "protection": None | {          # None without a private profile
                "ld_enabled": bool | None, "ld_mode": "alert" | "port_based" | None, "ld_recover": "auto" | "manual" | None,
                "loop_state": str | None, "block_state": str | None,   # raw text, at most 32 characters
                "looped": bool | None, "blocked": bool | None,
                "storm_control": {"broadcast": int | None, "multicast": int | None, "unknown_unicast": int | None},  # kbit/s, None = off or unknown
            },
        },
    ],
}
```

Value rules:

- Packet rates follow the bit-rate rules of 7.3 (same two counter polls, same uptime/restart/window/renumbering/`complete`/`reachable` rules); the counter kind must match the poll's packet width (Counter64 / Counter32); 64-bit going back → `None`; 32-bit only with the link up in both polls and with at most one provable wrap (`elapsed × max(speed, 1 Gbit/s) / 672 bit < 2³²`); a rate above 1.5 × the line rate in minimal frames (`speed_bps / 672`, unknown speed: 1 Gbit/s) is `None`.
- Storm (`switch_storm.py`): per kind, on when `rate ≥ absolute` or (`baseline` reliable and `rate ≥ 20 × baseline` and `rate ≥ floor`); broadcast absolute 1000/s floor 200/s, multicast 5000/s floor 1000/s. Active after the on condition held over consecutive windows of together ≥ 60 s; inactive after both kinds stayed below `min(absolute / 2, max(5 × baseline, floor / 2))` (just `absolute / 2` without a reliable baseline) over consecutive windows of together ≥ 180 s (5 s slack for the window length). Baseline: exponential average (time constant 1 h) of non-storm windows, reliable after 10 windows. An unknown rate keeps the state for two windows, then `None`; a restart or an unreachable switch makes it `None` (baseline kept). Fixed in code (owner decision F2).
- Port number → ifIndex: the number in a port name `port N: …` (static poll); a number that more than one interface claims is dropped. A private row of an unmapped port is ignored.
- `looped`/`blocked`: text empty, `---` or `N/A` (case-insensitive, trimmed) → `False`; any other text → `True` (assumption A-2 of the plan); unread → `None`. INTEGER only from INTEGER, text only from OCTET STRING, everything else `None`.
- R1 `no_loop_protection` = (`loop_detection.enabled is False` or no port with `ld_enabled is True`) and `stp.enabled is False`, from the last complete protection poll; `None` when a value it needs is unknown. Storm control does not count as loop protection.
- R2 `loop_detected` = any port `looped` or `blocked` is `True`; `False` when at least one port is known and none is `True`; else `None`.

#### Entities (7.5 additions)

Port: `in_bcast_rate`, `in_mcast_rate` (sensor, `p/s`, off), `storm` (binary_sensor problem, off); with a private profile also `loop` (binary_sensor problem, off). Device: `storm` (binary_sensor problem, **on**); with a private profile also `loop_detected` (binary_sensor problem, **on**), `loop_protection` (binary_sensor, diagnostic, **on**, on = R1 does not hold), `stp_mode` (enum, diagnostic, off), `stp_topology_changes` (diagnostic, off). Entities with a private profile are created from the profile (sys_object_id), not from a first successful read, so the set of unique_ids is stable. The TL-SG3424 gets 101 new ids (322 in all, 78 enabled); `tests/test_unique_ids_snapshot_switch_v1540.py` keeps the 221 of 1.54.0 frozen and lists the new ones apart.

#### Alerts (`switch_alerts.py`)

- Event `openwrt_router_switch_storm_event`: `{"entry_id", "type": "started" | "ended", "if_index", "port", "kinds", "rate_pps", "thresholds"}` on the change of a port's storm state between `True` and `False` (`None` in between changes nothing). No MAC, no community, no address.
- Repairs (not fixable, not persistent, `issues.async_raise_issue`): R1 `switch_no_loop_protection_<entry>`, R2 `switch_loop_detected_<entry>`, R3 `switch_private_poll_suspended_<entry>`. Unknown data (`None`) changes nothing; all three are cleared on unload.


### 7.12 Port assignment from the switch's MAC table (1.57.0, plan `docs/plans/2026-12-04-switch-port-assignment.md`)

Everything here is **additive**: no field of 7.3–7.11 changes its meaning, no unique_id of 7.5 changes, no new entity.

#### Poll kind `fdb`

| Poll | Interval | Reads | Failure |
|---|---|---|---|
| private `fdb` | a round every 300 s (aging time of the switch); one page per refresh | only the port column `tpl2BridgeManageDynPort` `1.3.6.1.4.1.11863.1.1.3.2.3.2.2.1.3` (index: six MAC bytes + VLAN); one GETBULK per request, max-repetitions 10, 10, 10, 2 (at most 32 objects per page), 0.1 s pause before every request, a page ≤ 10 s | as the other private kinds; the running round is dropped |

Only with the private profile `tplink_sg3424` and only while the option `switch_fdb_enabled` (switch options, default **on**) is on. The cursor of a page is the OID of the last row read; the client rejects a cursor outside the port column (`ValueError`). Order of the private kinds within one refresh: `loop_state` → `protection` → `fdb`, at most one per refresh (rule of 7.11). A round is complete when its last page reached the end of the column, it took at most 8 pages (256 rows) and at most 600 s from start to end; otherwise it is dropped (`too_large` / `too_slow`). The last complete round is valid for 600 s after its end. An empty column is a complete round with 0 rows (status `ok`), never `unsupported`. No SET is encodable (7.11).

#### Snapshot additions (`coordinator.data`)

```python
"fdb": {
    "supported": bool,            # private_profile is not None
    "status": "pending" | "ok" | "failed" | "too_large" | "too_slow" | "suspended" | "off",
    "polled_at": str | None,      # ISO end of the last complete round
    "valid": bool,                # a complete round younger than 600 s
    "rows": int | None,           # rows of that round
    "macs": int | None,           # distinct MACs
    "unmapped": int | None,       # rows without a valid port (not PORTn, or no ifIndex)
    "ambiguous": int | None,      # MACs on two ports within the round (left out)
    "pages": int | None,
    "per_port": {str(if_index): int} | None,  # MACs per port (keys as text for JSON)
    "busiest_if_index": int | None,           # hint only, never the uplink
    # 1.57.1, additive: reason of the last failed round, text without a MAC;
    # None until a round fails, kept after a later good round
    "last_failure": "not_advancing" | "timeout" | "snmp_error" | "bad_page"
                    | "unexpected" | "too_large" | "too_slow" | None,
}
```

`status` is `off` without a private profile or with the option off.

**Walk order (1.57.1).** The TL-SG3424 walks the port column in its own order, not in lexicographic OID order (78 rows, about 40 steps back, measured 2026-12-01; acceptance 2026-12-05). A row is progress when its OID was not read before in the running round (a set of read OIDs per round, across its pages, outside `coordinator.data`, no repr: it holds MAC bytes). An OID read before, or the OID asked for, ends the round without a result (`status: failed`, `last_failure: "not_advancing"`, backoff, no crash suspect: the switch answered); the last complete round stays for its hold time. The end of the column is the first object outside it or `endOfMibView`, whatever its place in OID order. The cursor is always an OID inside the port column; a page that hands back another one fails the round (`bad_page`). Every limit above is unchanged. The table itself (MAC → ifIndex) is **never** in `data`: the coordinator hands it out through `SwitchCoordinator.fdb_table() -> Mapping[str, int] | None` (`None` = no valid round), so diagnostics, entities and fixtures never see a client MAC.

#### Topology (7.4 / 7.6 additions)

`build_switch_topology` takes per switch item an optional `"fdb": Mapping[str, int] | None` (MAC → ifIndex of the valid round) and on top level `router_macs: Mapping[str, frozenset[str]]` (router node id → its MACs, from `topology_mesh._build_known_router_index`) and `client_parents: Mapping[str, str | None]` (client node id → router node id of its `has_client` edge; `None` when unknown or not unique). **Without a `fdb` mapping the output is exactly the 1.56.0 output** (no new key).

With a `fdb` mapping:

- Uplink port: entered (`port_map[<gateway>]`) before measured (the one port where MACs of the gateway are, over all VLANs). Entered ≠ measured → conflict `uplink_port_differs` {`observed`, `configured`} on the gateway → switch edge; the entry wins. Several ports → no measured uplink, hint `uplink_ambiguous`. The port with the most MACs is a hint (`busiest_if_index` in 7.3), never the uplink.
- Router R: all MACs of R that are in the table on exactly one port n ≠ uplink → R measured behind port n. Only at the uplink → behind the gateway, no switch edge. On n and the uplink, or on two non-uplink ports → hint `router_ambiguous`. Uplink unknown → nothing measured. Several routers on one port: only the topmost (no uplink from another router of that port) gets the port edge; no unique topmost → hint `shared_port`. A router measured on non-uplink ports of two switches is ambiguous on both.
- Merge with the entry: entry n, measured n → edge `observed`, method `switch_fdb`, `configured_matches: true`. Entry n, measured m ≠ n → edge stays `configured`, conflict `fdb_port_differs` {`observed`: m, `configured`: n}. Entry n, measured only at the uplink → stays `configured`, conflict `fdb_seen_at_uplink` {`uplink`}. No entry, measured m → new `observed` edge (method `switch_fdb`, `switch_port: m`) that replaces gateway and inferred edges like an entry, with the same conflicts (`replaces_observed_uplink`, `router_has_other_uplink`, `port_down_router_online`, `speed_mismatch`). A measured edge never replaces an entered one.
- End devices: a client node `client:<mac>` whose MAC is on port n ≠ uplink is listed in that port's `clients`, unless its `has_client` router is measured or entered on the same port. Other MACs on port n (no router, no known client) only count in `unknown_mac_count`. Without a known uplink, end devices are only listed on ports with exactly one MAC.

Output additions (only with a `fdb` mapping):

- switch node `attributes.uplink_if_index: int | None`, `attributes.uplink_provenance: "observed" | "configured" | None`, `attributes.fdb_status` (from `snapshot["fdb"]["status"]`, `None` without the block), `attributes.hints: list[{"reason", ...}]` (sorted, no MAC);
- every port: `uplink: bool`, `clients: list[str]` (sorted node ids), `unknown_mac_count: int | None` (`None` on the uplink), `routers_observed: list[str]`;
- every port (1.57.2): `devices: list[{"name": str | None, "ip": str | None, "client"?: str}]`: the end devices of `clients` and `unknown_mac_count` that the fleet's DHCP leases or ARP tables name (name and/or IP, `client` = node id when it is a client node). Never a MAC; named first, then by name, then by IP; at most 64 per port; `[]` on the uplink. `build_switch_topology` takes the names as `device_names: Mapping[mac, {"name", "ip"}]` (from `topology_mesh._switch_device_names`); without it every list is empty;
- gateway → switch edge: `switch_port_provenance: "observed" | "configured" | None`; when nothing is entered and the uplink is measured, its `switch_port` is the measured uplink;
- switch → router edge with method `switch_fdb`, provenance `observed`, optional `configured_matches: true`.

New conflict reasons: `uplink_port_differs`, `fdb_port_differs`, `fdb_seen_at_uplink`. Hints (no conflict): `uplink_ambiguous`, `router_ambiguous` {`router`}, `shared_port` {`if_index`}.

#### Privacy

No client MAC in `coordinator.data`, diagnostics, logs or events; logs name only counts, pages, duration and status. The topology output only carries router node ids and client node ids that the topology already has.
