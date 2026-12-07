"""A fleet of seven routers where a managed switch hides the gateway's LLDP.

Rebuilt from a real fleet that was only read (every value here is made up:
documentation addresses, locally administered MACs, role names):

* ``gw``: the gateway. Its trunk map (ARP + bridge FDB) shows ``ap-a``,
  ``ap-c`` and ``ap-d`` on ``lan1`` and ``ap-e`` on ``lan2``; ``ap-b`` and
  ``ap-f`` aged out of its FDB. No LLDP neighbour is a router (a managed
  switch sits between the gateway and ``ap-a``).
* ``ap-a``: trunk map ``gw -> wan``. LLDP: ``ap-c`` on ``lan1`` and ``ap-b``
  on ``lan3``, each with a chassis MAC Network Intelligence does not know
  (the board MAC is empty) and the management IP Home Assistant uses for
  that router.
* ``ap-b``: trunk map ``gw -> wan`` (no ARP entry of ``ap-a``). LLDP:
  ``ap-a`` on ``wan``, only a chassis MAC nobody claims, no management IP:
  that record identifies nobody.
* ``ap-c``: trunk map ``gw -> wan``, no LLDP data.
* ``ap-d`` (really behind ``ap-a``'s ``lan2``, no LLDP), ``ap-e`` (on the
  gateway's ``lan2``), ``ap-f`` (no traces at all).

Expected tree: ``ap-a -> gw`` (inferred), ``ap-b -> ap-a`` and ``ap-c ->
ap-a`` (observed, LLDP ports), ``ap-d -> gw`` and ``ap-e -> gw`` (inferred;
``ap-d`` is the known limit: no evidence puts it behind ``ap-a``), ``ap-f``
without a place. Before the fixpoint walk ``ap-b`` had no place and ``ap-c``
hung on the gateway.
"""

from __future__ import annotations

from typing import Any

from custom_components.openwrt_router.net_rules import RouterLinks

GW, AP_A, AP_B, AP_C, AP_D, AP_E, AP_F = (
    "gw",
    "ap-a",
    "ap-b",
    "ap-c",
    "ap-d",
    "ap-e",
    "ap-f",
)
ROUTERS = (GW, AP_A, AP_B, AP_C, AP_D, AP_E, AP_F)
HOST = {
    GW: "192.0.2.1",
    AP_A: "192.0.2.2",
    AP_B: "192.0.2.3",
    AP_C: "192.0.2.4",
    AP_D: "192.0.2.5",
    AP_E: "192.0.2.6",
    AP_F: "192.0.2.7",
}
# chassis MACs the LLDP records carry; no router claims them (board MAC
# empty), so they identify nobody
CHASSIS = {
    AP_A: "02:00:00:00:a0:01",
    AP_B: "02:00:00:00:b0:01",
    AP_C: "02:00:00:00:c0:01",
}


def _lldp(port: str, of: str, *, with_ip: bool = True) -> dict[str, Any]:
    """An LLDP neighbour record as the coordinator keeps it."""
    out: dict[str, Any] = {
        "local_interface": port,
        "chassis_id": CHASSIS[of],
        "port_id": "wan" if with_ip else "lan3",
        "capabilities": ["bridge", "router"],
    }
    if with_ip:
        out["management_ip"] = HOST[of]
    return out


LLDP: dict[str, list[dict[str, Any]]] = {
    GW: [],
    AP_A: [_lldp("lan1", AP_C), _lldp("lan3", AP_B)],
    AP_B: [_lldp("wan", AP_A, with_ip=False)],
    AP_C: [],
    AP_D: [],
    AP_E: [],
    AP_F: [],
}
TRUNK: dict[str, dict[str, str]] = {
    GW: {
        HOST[AP_A]: "lan1",
        HOST[AP_C]: "lan1",
        HOST[AP_D]: "lan1",
        HOST[AP_E]: "lan2",
    },
    AP_A: {HOST[GW]: "wan"},
    AP_B: {HOST[GW]: "wan"},
    AP_C: {HOST[GW]: "wan"},
    AP_D: {HOST[GW]: "wan"},
    AP_E: {HOST[GW]: "wan"},
    AP_F: {},
}

# child -> (parent, parent's port, child's port, observed)
EXPECTED: dict[str, tuple[str, str, str, bool]] = {
    AP_A: (GW, "lan1", "wan", False),
    AP_B: (AP_A, "lan3", "wan", True),
    AP_C: (AP_A, "lan1", "wan", True),
    AP_D: (GW, "lan1", "wan", False),
    AP_E: (GW, "lan2", "wan", False),
}


def router_links(ids: dict[str, str] | None = None) -> dict[str, RouterLinks]:
    """The ``build_topology`` input; ``ids`` maps a role to the key used
    (an entry id), default the role itself. Identity: the host only (the
    board MAC is empty)."""
    key = ids or {r: r for r in ROUTERS}
    return {
        key[r]: RouterLinks(
            ids=frozenset({HOST[r]}),
            host=HOST[r],
            lldp=tuple(LLDP[r]),
            trunk=dict(TRUNK[r]),
            gateway=r == GW,
        )
        for r in ROUTERS
    }
