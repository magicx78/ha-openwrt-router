"""The real fleet of the 1.59.5 check, as Network Intelligence receives it.

Rebuilt from raw data read on seven routers (ARP, ``br-lan`` brforward,
``lldpcli -f json show neighbors``; only read, every value here is made up:
documentation addresses, locally administered MACs, role names). Same
structure and the same gaps as the real data:

* ``gw``: the gateway. Trunk map (ARP + bridge FDB): ``ap2``, ``ap5`` and
  ``ap7`` on ``lan1`` (a managed switch without LLDP sits there), ``ap4`` on
  ``lan2``. ``ap3`` and ``ap6`` are in its ARP table but not in its FDB (no
  trunk entry). LLDP: an upstream box on ``wan`` (no router), two records
  without a name or management IP on ``lan3`` (nobody's identity).
* ``ap2``: trunk map ``gw -> wan`` only (``ap3``, ``ap5``, ``ap7`` are not in
  its ARP table). LLDP: ``ap7`` on ``lan1`` and ``ap3`` on ``lan3``, both with
  their management IP and a chassis MAC no router claims.
* ``ap3``: trunk map ``gw -> wan``; LLDP: ``ap2`` on ``wan``.
* ``ap4``: trunk map ``gw -> wan``; no LLDP neighbour (``ap6`` hangs on it by
  802.11s mesh, which neither side shows).
* ``ap5``: trunk map ``gw -> lan1``; LLDP: ``ap2`` on ``lan1`` (``ap2`` has no
  record of ``ap5``).
* ``ap6``: empty bridge FDB, no LLDP neighbour: no trace at all.
* ``ap7``: trunk map ``gw -> lan1``; LLDP: ``ap2`` on ``lan1``.

Every router's board MAC is empty; its own MACs (what ``collect_own_macs``
finds) are its Wi-Fi BSSIDs, which no LLDP record carries. So an LLDP record
names a router only through its management IP, that is the address of the
router's entry in Home Assistant (``CONF_HOST``), and the trunk maps are
keyed by that address too. In 1.59.5 and earlier that address never reached Network
Intelligence (the listener read it only from a ``dict``, a config entry's
data is a ``MappingProxyType``): the tree had the gateway only.

Expected tree: ``ap2 -> gw`` and ``ap4 -> gw`` (inferred), ``ap3 -> ap2`` and
``ap7 -> ap2`` (observed, ``ap2``'s LLDP ports), ``ap6`` without a place.
``ap5 -> gw`` (inferred) is the known limit, one level too high: really it
hangs on ``ap2``'s ``lan2``, but only ``ap5``'s own LLDP says so, and that
is no proof of the direction (``ap2`` and ``ap5`` could sit side by side
behind the switch on the gateway's ``lan1``, which may pass LLDP on; review
P1-2 of 1.59.5). ``ap2``'s bridge FDB does show ``ap5``'s MAC on ``lan2``,
but its trunk map lacks ``ap5`` (not in ``ap2``'s ARP table), so ``ap2``'s
dependants count ``ap3`` and ``ap7`` only. That count is therefore a lower
bound (docs/self-healing.md 18.12): for ``ap3`` and ``ap2`` the routers
``ap4``, ``ap5`` (inferred) and ``ap6`` (no place) are confirmed by name.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from custom_components.openwrt_router.net_rules import RouterLinks

GW, AP2, AP3, AP4, AP5, AP6, AP7 = "gw", "ap2", "ap3", "ap4", "ap5", "ap6", "ap7"
ROUTERS = (GW, AP2, AP3, AP4, AP5, AP6, AP7)
HOST = {r: f"192.0.2.{i + 1}" for i, r in enumerate(ROUTERS)}
# the chassis MAC each router sends in LLDP; no router claims it
CHASSIS = {r: f"02:00:00:00:{i + 1:02x}:01" for i, r in enumerate(ROUTERS)}
# the router's own MACs as NI collects them: two BSSIDs, board MAC empty
BSSIDS = {
    r: (f"02:00:00:00:{i + 1:02x}:a0", f"02:00:00:00:{i + 1:02x}:a1")
    for i, r in enumerate(ROUTERS)
}
UPSTREAM_BOX = "198.51.100.1"  # the box on the gateway's wan, no router
UPSTREAM_CHASSIS = "02:00:00:00:f0:01"
NAMELESS = ("02:00:00:00:f1:01", "02:00:00:00:f2:01")


def _lldp(port: str, of: str) -> dict[str, Any]:
    """An LLDP neighbour record as the coordinator keeps it (a router of
    the fleet, with its management IP)."""
    return {
        "local_interface": port,
        "chassis_name": f"router-{of}",
        "chassis_id": CHASSIS[of],
        "management_ip": HOST[of],
        "port_id": "lan",
        "port_descr": None,
        "capabilities": ["bridge", "router", "wlan"],
    }


LLDP: dict[str, list[dict[str, Any]]] = {
    GW: [
        {
            "local_interface": "wan",
            "chassis_name": "upstream",
            "chassis_id": UPSTREAM_CHASSIS,
            "management_ip": UPSTREAM_BOX,
            "port_id": "lan1",
            "port_descr": None,
            "capabilities": ["bridge", "router"],
        },
        *(
            {
                "local_interface": "lan3",
                "chassis_name": None,
                "chassis_id": chassis,
                "management_ip": None,
                "port_id": None,
                "port_descr": None,
                "capabilities": [],
            }
            for chassis in NAMELESS
        ),
    ],
    AP2: [_lldp("lan1", AP7), _lldp("lan3", AP3)],
    AP3: [_lldp("wan", AP2)],
    AP4: [],
    AP5: [_lldp("lan1", AP2)],
    AP6: [],
    AP7: [_lldp("lan1", AP2)],
}
# trunk maps: router addresses as read, plus one client each where the real
# map had clients (they lead to no router)
TRUNK: dict[str, dict[str, str]] = {
    GW: {
        HOST[AP2]: "lan1",
        HOST[AP5]: "lan1",
        HOST[AP7]: "lan1",
        HOST[AP4]: "lan2",
        "192.0.2.100": "lan1",
    },
    AP2: {HOST[GW]: "wan", "192.0.2.101": "lan2"},
    AP3: {HOST[GW]: "wan"},
    AP4: {HOST[GW]: "wan", "192.0.2.102": "lan1"},
    AP5: {HOST[GW]: "lan1"},
    AP6: {},
    AP7: {HOST[GW]: "lan1"},
}

# child -> (parent, parent's port, child's port, observed)
EXPECTED: dict[str, tuple[str, str | None, str | None, bool]] = {
    AP2: (GW, "lan1", "wan", False),
    AP3: (AP2, "lan3", "wan", True),
    AP4: (GW, "lan2", "wan", False),
    AP5: (GW, "lan1", "lan1", False),  # the known limit, see above
    AP7: (AP2, "lan1", "lan1", True),
}


def ap_interfaces(router: str) -> list[dict[str, Any]]:
    """The router's AP interfaces as the poll keeps them (own MACs)."""
    return [
        {"ifname": f"phy{i}-ap0", "bssid": mac, "mac": mac}
        for i, mac in enumerate(BSSIDS[router])
    ]


def entry_data(router: str) -> MappingProxyType[str, Any]:
    """A config entry's data as Home Assistant hands it out (read only)."""
    return MappingProxyType(
        {"host": HOST[router], "port": 443, "username": "root", "protocol": "https"}
    )


def router_links(ids: dict[str, str] | None = None) -> dict[str, RouterLinks]:
    """The ``build_topology`` input with the address known; ``ids`` maps a
    role to the key used (an entry id), default the role itself."""
    key = ids or {r: r for r in ROUTERS}
    return {
        key[r]: RouterLinks(
            ids=frozenset({*BSSIDS[r], HOST[r]}),
            host=HOST[r],
            lldp=tuple(LLDP[r]),
            trunk=dict(TRUNK[r]),
            gateway=r == GW,
        )
        for r in ROUTERS
    }
