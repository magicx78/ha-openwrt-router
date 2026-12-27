"""A simulated fleet for the Wi-Fi tuning tests: seven routers, no network.

Stands in for real routers wherever something would be written. Names are
roles, every MAC is made up; there is no address and no SSID.

* gateway, ap2, ap3, ap4, ap7: plain access points;
* ap5: a repeater, its 5 GHz radio ``phy1`` is the link upstream (backhaul);
* ap4 and ap6: joined by an 802.11s mesh on their 2.4 GHz radios.

:class:`SimFleet` is the :class:`wifi_tune_run.RadioWriter` of the tests. It
records every call, and can play a router that does not answer, refuses a
change, takes a change but stays on the old channel, or cannot be restored.
"""

from __future__ import annotations

from dataclasses import replace

from custom_components.openwrt_router.channel_plan import Radio, _derive_center
from custom_components.openwrt_router.channel_suggest import fleet_plan
from custom_components.openwrt_router.wifi_tune import Step, tuning_steps

# (router, phy, band, channel, width, backhaul)
LAYOUT = (
    ("gateway", "phy0", "2.4g", 1, 20, False),
    ("gateway", "phy1", "5g", 36, 80, False),
    ("ap2", "phy0", "2.4g", 1, 20, False),
    ("ap2", "phy1", "5g", 36, 80, False),
    ("ap3", "phy0", "2.4g", 1, 20, False),
    ("ap3", "phy1", "5g", 36, 20, False),
    ("ap4", "phy0", "2.4g", 11, 20, False),
    ("ap5", "phy0", "2.4g", 3, 20, False),
    ("ap5", "phy1", "5g", 36, 80, True),
    ("ap6", "phy0", "2.4g", 11, 20, False),
    ("ap7", "phy0", "2.4g", 6, 20, False),
)
MESH = frozenset({frozenset({("ap4", "phy0"), ("ap6", "phy0")})})
PROTECTED = {("ap4", "phy0"), ("ap6", "phy0"), ("ap5", "phy1")}


def radio(router, phy, band, channel, width=20, backhaul=False) -> Radio:
    center = _derive_center(band, channel, width, None)
    return Radio(router, router, phy, band, channel, width, center, backhaul)


class SimFleet:
    """The simulated routers and the writer of a run."""

    def __init__(self, layout=LAYOUT) -> None:
        self.radios = {(r[0], r[1]): radio(*r) for r in layout}
        self.calls: list[tuple[str, str, str, int | None]] = []
        self.silent: set[str] = set()  # routers that do not answer
        self.refuse: set[str] = set()  # routers that refuse a change
        self.stuck: set[str] = set()  # take the call, keep the channel
        self.no_way_back: set[str] = set()  # accept one change, then stuck

    def list(self) -> list[Radio]:
        return list(self.radios.values())

    def steps(self, **kwargs) -> list[Step]:
        plan = fleet_plan(self.list(), mesh_pairs=MESH)
        return tuning_steps(plan, self.list(), mesh_pairs=MESH, **kwargs)

    def conflicts(self) -> int:
        return fleet_plan(self.list(), mesh_pairs=MESH)["conflicts"]

    @property
    def writes(self) -> list[tuple[str, str, str, int | None]]:
        return [c for c in self.calls if c[0] == "set"]

    async def read_channel(self, entry_id: str, phy: str) -> int | None:
        self.calls.append(("read", entry_id, phy, None))
        if entry_id in self.silent:
            return None
        return self.radios[(entry_id, phy)].channel

    async def set_channel(self, entry_id: str, phy: str, channel: int) -> bool:
        self.calls.append(("set", entry_id, phy, channel))
        if entry_id in self.silent or entry_id in self.refuse:
            return False
        if entry_id in self.stuck:
            return True
        old = self.radios[(entry_id, phy)]
        center = _derive_center(old.band, channel, old.width, None)
        self.radios[(entry_id, phy)] = replace(old, channel=channel, center=center)
        if entry_id in self.no_way_back:
            self.stuck.add(entry_id)
        return True

    async def read_width(self, entry_id: str, phy: str) -> int | None:
        if entry_id in self.silent:
            return None
        return self.radios[(entry_id, phy)].width

    async def set_width(self, entry_id: str, phy: str, width: int) -> bool:
        self.calls.append(("width", entry_id, phy, width))
        if entry_id in self.silent or entry_id in self.refuse:
            return False
        if entry_id in self.stuck:
            return True
        old = self.radios[(entry_id, phy)]
        center = _derive_center(old.band, old.channel, width, None)
        self.radios[(entry_id, phy)] = replace(old, width=width, center=center)
        if entry_id in self.no_way_back:
            self.stuck.add(entry_id)
        return True


# The real installation's channels on 2026-12-27 (roles only): 2.4 GHz is at
# its minimum; on 5 GHz four radios send 160 MHz wide and share two blocks.
LAYOUT_2026_12_27 = (
    ("gateway", "phy0", "2.4g", 1, 20, False),
    ("gateway", "phy1", "5g", 36, 160, False),
    ("ap2", "phy0", "2.4g", 1, 20, False),
    ("ap2", "phy1", "5g", 100, 160, False),
    ("ap3", "phy0", "2.4g", 6, 20, False),
    ("ap3", "phy1", "5g", 60, 160, False),
    ("ap4", "phy0", "2.4g", 11, 20, False),
    ("ap4", "phy1", "5g", 116, 160, False),
    ("ap5", "phy1", "2.4g", 6, 20, False),
    ("ap5", "phy2", "5g", 36, 80, False),
    ("ap5", "phy0", "5g", 149, 80, False),
    ("ap6", "phy1", "2.4g", 11, 20, False),
    ("ap7", "wl1", "2.4g", 1, 20, False),
    ("ap7", "wl0", "5g", 36, 80, False),
)
MESH_2026_12_27 = frozenset({frozenset({("ap4", "phy0"), ("ap6", "phy1")})})
