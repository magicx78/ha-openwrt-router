"""Route "what would stop working without this router" (docs/router-outage.md).

Collects what the last polls and the topology already hold and hands it to
:mod:`whatif_model`. No router call, nothing is changed.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from aiohttp import web
from homeassistant.components import network
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.http import KEY_HASS

from .client_stability import iface_band
from .const import DOMAIN, SWITCH_RUNTIME_ATTR, is_switch_entry
from .firmware_model import Candidate, place
from .fleet import channel_plan_names
from .oui import lookup_vendor
from .topology_diagnostic import router_node_id
from .topology_mesh import (
    _apply_ha_names,
    _build_known_router_index,
    build_mesh_snapshot,
)
from .topology_panel import _IntelView
from .topology_switch import switch_identity
from .whatif_model import Device, Router, best_order, routers_behind, what_if

_LOGGER = logging.getLogger(__name__)

URL: Final = "/api/openwrt_topology/what_if"


def _lower(table: Any) -> dict[str, Any]:
    return {
        str(k).lower(): v
        for k, v in (table if isinstance(table, Mapping) else {}).items()
    }


async def _ha_addresses(hass: HomeAssistant) -> set[str]:
    """IPv4 addresses of the machine Home Assistant runs on."""
    try:
        adapters = await network.async_get_adapters(hass)
    except Exception as err:  # noqa: BLE001 - "not known" is an answer here
        _LOGGER.debug("Own addresses not known (%s)", type(err).__name__)
        return set()
    return {
        ip["address"]
        for adapter in adapters
        if adapter.get("enabled")
        for ip in adapter.get("ipv4") or ()
        if not ip["address"].startswith("127.")
    }


def _router(
    node_id: str, name: str, coordinator: Any, entry: Any, node: Mapping[str, Any]
) -> Router:
    data = coordinator.data
    online = coordinator.last_update_success is True
    stability = getattr(data, "client_stability", None) or {}
    interfaces = {
        str(i["ifname"]): (iface_band(i), i.get("ssid") or None)
        for i in getattr(data, "ap_interfaces", None) or ()
        if i.get("ifname")
    }
    return Router(
        id=node_id,
        name=name,
        online=online,
        main=node.get("role") == "gateway",
        dhcp=bool(getattr(data, "dhcp_leases", None)),
        host=str(entry.data.get("host", "")) or None,
        interfaces=interfaces,
        fdb=_lower(getattr(data, "port_fdb_map", None)),
        # An old list of who hears whom proves nothing about now.
        heard=(getattr(coordinator, "usteer_heard", None) or {}) if online else {},
        sign_ins={
            str(mac).upper(): int(c.get("associations_24h") or 0)
            for mac, c in (stability.get("clients") or {}).items()
        },
    )


@dataclass(frozen=True)
class _Fleet:
    """The routers of the installation as the last polls describe them."""

    routers: list[Router]
    loaded: list[tuple[Any, Any, str]]  # entry, coordinator, node id
    titles: dict[str, str]
    missing: list[str]
    switch_macs: set[str]


def _fleet(hass: HomeAssistant, snapshot: Mapping[str, Any]) -> _Fleet:
    nodes = {str(n["id"]): n for n in snapshot.get("nodes") or ()}
    loaded: list[tuple[Any, Any, str]] = []
    missing: list[str] = []
    switch_macs: set[str] = set()
    entries = hass.config_entries.async_entries(DOMAIN)
    for entry in entries:
        runtime = getattr(entry, "runtime_data", None)
        if is_switch_entry(entry):
            data = getattr(getattr(runtime, SWITCH_RUNTIME_ATTR, None), "data", None)
            if isinstance(data, Mapping):
                switch_macs |= set(switch_identity(data)[0])
            continue
        coordinator = getattr(runtime, "coordinator", None)
        data = getattr(coordinator, "data", None)
        if data is None:
            if not getattr(entry, "disabled_by", None):
                missing.append(str(entry.title))
            continue
        host = str(entry.data.get("host", ""))
        node_id = router_node_id(data.router_info or {}, host)
        if node_id in nodes:
            loaded.append((entry, coordinator, node_id))

    # The names of the topology, so a router is called the same on one page.
    titles = channel_plan_names(
        (n, str(nodes[n].get("label") or n)) for _e, _c, n in loaded
    )
    fleet = [(n, str(e.data.get("host", "")), c.data) for e, c, n in loaded]
    known = _build_known_router_index(fleet)[1]
    routers: list[Router] = []
    for entry, coordinator, node_id in loaded:
        base = _router(node_id, titles[node_id], coordinator, entry, nodes[node_id])
        mesh = getattr(coordinator.data, "mesh_peers", None) or ()
        own = {str(i.get("mac") or "").lower() for i in mesh} - {""}
        routers.append(
            replace(
                base,
                macs=frozenset(known[node_id]["macs"] | own),
                peers=frozenset(p for i in mesh for p in i.get("peers") or ()),
            )
        )
    return _Fleet(routers, loaded, titles, missing, switch_macs)


@callback
def routers_behind_output(
    hass: HomeAssistant, snapshot: Mapping[str, Any]
) -> dict[str, int]:
    """Node id -> how many routers hang on it, for the order of updates."""
    return routers_behind(_fleet(hass, snapshot).routers, snapshot)


@callback
def what_if_output(hass: HomeAssistant, ha_ips: set[str]) -> dict[str, Any]:
    """The answer for every router of the fleet."""
    snapshot = build_mesh_snapshot(hass)
    fleet = _fleet(hass, snapshot)
    routers, loaded, titles = fleet.routers, fleet.loaded, fleet.titles
    missing = fleet.missing

    clients: list[Device] = []
    attrs_of: dict[str, dict[str, Any]] = {}
    for node in snapshot["nodes"]:
        if node.get("type") != "client":
            continue
        attrs = node.get("attributes") or {}
        mac = str(attrs.get("mac") or "").lower()
        router = next((r for r in routers if r.id == attrs.get("ap_mac")), None)
        if not mac or router is None:
            continue
        network_name = (
            attrs.get("ssid")
            or router.interfaces.get(str(attrs.get("radio")), (None, None))[1]
        )
        clients.append(Device(mac, router.id, wifi=True, network=network_name or None))
        attrs_of[mac] = attrs

    names, ha_mac = _names(
        hass,
        hass.config_entries.async_entries(DOMAIN),
        loaded,
        routers,
        attrs_of,
        ha_ips,
    )
    answer = what_if(
        routers,
        snapshot,
        clients,
        names=names,
        skip=fleet.switch_macs,
        ha_mac=ha_mac,
        complete=not missing,
    )
    # The order of the router updates, corrected by the port tables: a router
    # comes after all that hang on it, the main router last.
    order = place(
        [Candidate(n, titles[n], None, None, None) for _e, _c, n in loaded],
        {n: n for _e, _c, n in loaded},
        snapshot,
    )
    return {
        **answer,
        "order": best_order(answer, [item.entry_id for item in order]),
        "order_known": any(item.gateway for item in order),
        "missing": sorted(missing, key=str.casefold),
    }


def _names(
    hass: HomeAssistant,
    entries: list[Any],
    loaded: list[tuple[Any, Any, str]],
    routers: list[Router],
    attrs_of: dict[str, dict[str, Any]],
    ha_ips: set[str],
) -> tuple[dict[str, str], str | None]:
    """MAC -> name as everywhere in the panel, and the MAC of Home Assistant."""
    hosts: dict[str, str] = {}
    ha_mac: str | None = None
    for _entry, coordinator, _node in loaded:
        data = coordinator.data
        for mac, lease in _lower(getattr(data, "dhcp_leases", None)).items():
            if (name := lease.get("hostname")) and name != "*":
                hosts.setdefault(mac, name)
            if lease.get("ip") in ha_ips:
                ha_mac = ha_mac or mac
    # The address table is the present, a lease may be old: it goes first.
    for _entry, coordinator, _node in loaded:
        for mac, ip in _lower(getattr(coordinator.data, "arp_table", None)).items():
            if ip in ha_ips:
                ha_mac = mac
    wired = [
        {"type": "client", "attributes": {"mac": mac, "hostname": hosts.get(mac)}}
        for mac in {m for r in routers for m in r.fdb} - set(attrs_of)
    ]
    _apply_ha_names(hass, wired, entries)
    everyone = attrs_of | {n["attributes"]["mac"]: n["attributes"] for n in wired}
    names: dict[str, str] = {}
    for mac, attrs in everyone.items():
        name = (
            attrs.get("ha_name")
            or attrs.get("hostname")
            or hosts.get(mac)
            or lookup_vendor(mac)
        )
        if name:
            names[mac] = str(name)
    return names, ha_mac


class OpenWrtWhatIfView(_IntelView):
    """What stops working without each router; read rights like the snapshot."""

    url = URL
    name = "api:openwrt_topology:what_if"

    async def get(self, request: web.Request) -> web.Response:
        """Return the preview for all routers (last polls, no router call)."""
        if (blocked := self._check(request)) is not None:
            return blocked
        hass: HomeAssistant = request.app[KEY_HASS]
        return self.json(
            what_if_output(hass, await _ha_addresses(hass)),
            headers={"Cache-Control": "no-store"},
        )
