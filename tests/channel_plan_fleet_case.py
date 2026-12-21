"""The real fleet's Wi-Fi channels of 2026-12-21, as the channel plan sees them.

Taken from the channel plan sensors of the seven routers (plan
``docs/plans/2026-12-21-wlan-funkanalyse-last.md``, section 4.2). Only
channels, widths, radio names and role names are real; every MAC here is
made up (locally administered), there is no address and no SSID.

* 2.4 GHz: gateway and ap2 and aP7 on channel 1, ap3 and ap5 on 6, ap4 and
  ap6 on 11. ap4 and ap6 are linked by an 802.11s mesh on that radio
  (interface ``mesh-laden``, both sides see the other as an established
  peer); the mesh section sits on the same UCI radio as the access point.
* 5 GHz: gateway 36/160, ap2 100/160, ap3 60/160, ap4 116/160, ap5 has two
  5 GHz radios (phy2 36/80, phy0 149/80), aP7 36/80; ap6 has no 5 GHz AP.

Before 1.59.12 the Repairs issue listed 12 conflicts: 5 on 2.4 GHz (one of
them the mesh pair ap4/ap6) and 7 on 5 GHz.

``wifi_radios`` has the shape of the UCI path (``_parse_uci_wireless``): one
entry per wifi-iface with the UCI radio name, the configured mode and no
channel, so the mesh radio is found through the UCI radio name only.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

# role -> [(phy, band, channel, htmode, center_chan1)]
RADIOS: dict[str, list[tuple[str, str, int, str, int]]] = {
    "gateway": [("phy0", "2.4g", 1, "HE20", 1), ("phy1", "5g", 36, "HE160", 50)],
    "ap2": [("phy0", "2.4g", 1, "HE20", 1), ("phy1", "5g", 100, "HE160", 114)],
    "ap3": [("phy0", "2.4g", 6, "HE20", 6), ("phy1", "5g", 60, "HE160", 50)],
    "ap4": [("phy0", "2.4g", 11, "HE20", 11), ("phy1", "5g", 116, "HE160", 114)],
    "ap5": [
        ("phy1", "2.4g", 6, "HT20", 6),
        ("phy2", "5g", 36, "VHT80", 42),
        ("phy0", "5g", 149, "VHT80", 155),
    ],
    "ap6": [("phy1", "2.4g", 11, "HT20", 11)],
    "aP7": [("wl1", "2.4g", 1, "HT20", 1), ("wl0", "5g", 36, "VHT80", 42)],
}

# UCI radio name of each phy (wifi_radios carries these, not the phy)
UCI_RADIO: dict[str, dict[str, str]] = {
    "gateway": {"phy0": "radio0", "phy1": "radio1"},
    "ap2": {"phy0": "radio0", "phy1": "radio1"},
    "ap3": {"phy0": "radio0", "phy1": "radio1"},
    "ap4": {"phy0": "radio0", "phy1": "radio1"},
    "ap5": {"phy1": "radio1", "phy2": "radio2", "phy0": "radio0"},
    "ap6": {"phy1": "radio1"},
    "aP7": {"wl1": "radio1", "wl0": "radio0"},
}

MESH_MAC = {"ap4": "02:00:00:00:04:0b", "ap6": "02:00:00:00:06:0b"}
MESH_RADIO = {"ap4": "radio0", "ap6": "radio1"}
MESH_IFNAME = "mesh-laden"

ROUTERS = tuple(RADIOS)

# Conflicts the Repairs issue counted before 1.59.12 (mesh pair included)
CONFLICTS_BEFORE = 12
MESH_PAIR = ("ap4", "ap6")


def _freq(band: str, channel: int) -> int:
    return 2407 + 5 * channel if band == "2.4g" else 5000 + 5 * channel


def ap_interfaces(role: str) -> list[dict[str, Any]]:
    """iwinfo AP interfaces of one router (one per radio)."""
    return [
        {
            "ifname": f"{phy}-ap0" if phy.startswith("phy") else phy,
            "mode": "Master",
            "channel": channel,
            "frequency": _freq(band, channel),
            "htmode": htmode,
            "phy": phy,
            "center_chan1": center,
            "band": band,
        }
        for phy, band, channel, htmode, center in RADIOS[role]
    ]


def wifi_radios(role: str, *, mesh: bool = True) -> list[dict[str, Any]]:
    """UCI-path ``wifi_radios``: one AP section per radio, plus the mesh one."""
    out: list[dict[str, Any]] = [
        {
            "name": UCI_RADIO[role][phy],
            "ifname": "",
            "band": band,
            "enabled": True,
            "uci_section": f"default_{UCI_RADIO[role][phy]}",
            "mode": "ap",
        }
        for phy, band, _ch, _ht, _c in RADIOS[role]
    ]
    if mesh and role in MESH_RADIO:
        out.append(
            {
                "name": MESH_RADIO[role],
                "ifname": "",
                "band": "2.4g",
                "enabled": True,
                "uci_section": "mesh",
                "mode": "mesh",
                "mesh_id": "made-up",
            }
        )
    return out


def mesh_peers(role: str) -> list[dict[str, Any]]:
    """``api.get_mesh_peers`` of one router: ap4 and ap6 see each other."""
    if role not in MESH_MAC:
        return []
    other = "ap6" if role == "ap4" else "ap4"
    return [{"ifname": MESH_IFNAME, "mac": MESH_MAC[role], "peers": [MESH_MAC[other]]}]


def poll_data(role: str, *, mesh: bool = True, cpu: float = 5.0) -> Any:
    """What a router's coordinator holds after a poll (channel plan fields)."""
    sta = (
        [{"ifname": "mesh", "mode": "mesh", "device": MESH_IFNAME, "mac": ""}]
        if mesh and role in MESH_MAC
        else []
    )
    return SimpleNamespace(
        ap_interfaces=ap_interfaces(role),
        sta_interfaces=sta,
        wifi_radios=wifi_radios(role, mesh=mesh),
        mesh_peers=mesh_peers(role) if mesh else [],
        cpu_load=cpu,
        cpu_load_5min=cpu,
    )
