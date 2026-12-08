"""``fleet_trunk_maps``: a router's own bridge FDB plus the fleet's ARP
tables and own MACs (1.59.7). Pure logic; documentation addresses and
locally administered MACs only."""

from __future__ import annotations

from custom_components.openwrt_router.net_rules import fleet_trunk_maps

HOSTS = {"a": "192.0.2.1", "b": "192.0.2.2", "c": "192.0.2.3"}
MAC_B = "02:00:00:00:02:10"
MAC_C = "02:00:00:00:03:10"
CLIENT = "02:00:00:00:99:10"


def _join(
    fdb_a: dict[str, str],
    arps: dict[str, dict[str, str]],
    *,
    trunk_a: dict[str, str] | None = None,
    ids: dict[str, set[str]] | None = None,
) -> dict[str, str]:
    return fleet_trunk_maps(
        {"a": trunk_a or {}},
        {"a": fdb_a},
        arps,
        ids or {},
        HOSTS,
    )["a"]


def test_a_router_named_by_another_routers_arp_table() -> None:
    assert _join({MAC_B: "lan2"}, {"c": {MAC_B: HOSTS["b"]}}) == {HOSTS["b"]: "lan2"}


def test_a_router_named_by_its_own_mac() -> None:
    assert _join({MAC_B.upper(): "lan2"}, {}, ids={"b": {MAC_B}}) == {
        HOSTS["b"]: "lan2"
    }


def test_clients_are_never_added() -> None:
    assert _join({CLIENT: "lan1"}, {"c": {CLIENT: "192.0.2.50"}}) == {}


def test_the_own_map_wins() -> None:
    assert _join(
        {MAC_B: "lan2"}, {"c": {MAC_B: HOSTS["b"]}}, trunk_a={HOSTS["b"]: "wan"}
    ) == {HOSTS["b"]: "wan"}


def test_a_mac_two_addresses_claim_adds_nothing() -> None:
    arps = {"b": {MAC_B: HOSTS["b"]}, "c": {MAC_B: HOSTS["c"]}}
    assert _join({MAC_B: "lan2"}, arps) == {}


def test_one_router_on_two_ports_adds_nothing() -> None:
    arps = {"c": {MAC_B: HOSTS["b"], "02:00:00:00:02:11": HOSTS["b"]}}
    fdb = {MAC_B: "lan2", "02:00:00:00:02:11": "lan3"}
    assert _join(fdb, arps) == {}


def test_the_router_itself_is_never_added() -> None:
    assert (
        _join({"02:00:00:00:01:10": "lan1"}, {"b": {"02:00:00:00:01:10": HOSTS["a"]}})
        == {}
    )


def test_bad_values_are_skipped() -> None:
    assert fleet_trunk_maps(
        {"a": {}},
        {"a": {MAC_B: None, 5: "lan1"}},  # type: ignore[dict-item]
        {"b": {MAC_B: None}},  # type: ignore[dict-item]
        {"b": {None}},  # type: ignore[arg-type]
        {**HOSTS, "d": None},
    ) == {"a": {}}
