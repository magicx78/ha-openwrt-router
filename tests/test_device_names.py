"""Names for devices whose router names none (device_names.py)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from custom_components.openwrt_router import device_names as dn
from custom_components.openwrt_router.placement_model import device_group

MAC = "f0:00:5e:00:53:01"


def _txt(**facts: str) -> Any:
    parts = [f"{key}={value}".encode() for key, value in facts.items()]
    return SimpleNamespace(text=b"".join(bytes([len(p)]) + p for p in parts))


def _hass(records: dict[str, list[Any]] | None = None) -> Any:
    cache = SimpleNamespace(
        entries_with_name=lambda name: (records or {}).get(name, [])
    )
    data = {"zeroconf": SimpleNamespace(zeroconf=SimpleNamespace(cache=cache))}
    api = SimpleNamespace(local_ip="192.0.2.5")
    return SimpleNamespace(data=data, config=SimpleNamespace(api=api))


def _fill(hass: Any, attrs: dict[str, Any], hostname: str | None = None) -> dict:
    live = None if hostname is None else SimpleNamespace(hostname=hostname, ip=None)
    engine = SimpleNamespace(history=SimpleNamespace(live=lambda _mac: live))
    with patch.object(dn, "async_get_client_engine", return_value=engine):
        dn.fill_missing_names(hass, [attrs])
    return attrs


def _cast(name: str, model: str, address: bytes) -> dict[str, list[Any]]:
    service = f"{model}._googlecast._tcp.local."
    return {
        "_googlecast._tcp.local.": [SimpleNamespace(alias=service)],
        service: [_txt(md=model, fn=name), SimpleNamespace(server="x.local.")],
        "x.local.": [SimpleNamespace(address=address)],
    }


def test_the_earlier_host_name_comes_back() -> None:
    assert _fill(_hass(), {"mac": MAC, "hostname": None}, "iPhone")["hostname"] == (
        "iPhone"
    )
    for useless in ("*", MAC, ""):
        assert not _fill(_hass(), {"mac": MAC}, useless).get("hostname")


def test_a_name_that_exists_is_never_touched() -> None:
    hass = _hass(_cast("Küche", "Nest", bytes([192, 0, 2, 9])))
    for attrs in (
        {"mac": MAC, "ip": "192.0.2.9", "hostname": "lampe"},
        {"mac": MAC, "ip": "192.0.2.9", "ha_name": "Meine Lampe"},
    ):
        assert _fill(hass, dict(attrs), "anders") == attrs


def test_a_cast_device_names_itself_and_a_group_names_nobody() -> None:
    attrs = {"mac": MAC, "ip": "192.0.2.9"}
    hass = _hass(_cast("Küche", "Nest", bytes([192, 0, 2, 9])))
    assert _fill(hass, dict(attrs))["ha_name"] == "Küche"
    group = _hass(_cast("Überall", "Google Cast Group", bytes([192, 0, 2, 9])))
    assert "ha_name" not in _fill(group, dict(attrs))


def test_home_assistant_knows_itself() -> None:
    attrs = _fill(_hass(), {"mac": MAC, "ip": "192.0.2.5"})
    assert (attrs["ha_name"], attrs["ha_name_source"]) == ("Home Assistant", "device")


def test_nothing_known_or_an_error_changes_nothing() -> None:
    attrs = {"mac": MAC, "ip": "192.0.2.9"}
    assert _fill(_hass(), dict(attrs)) == attrs
    broken = _hass({"_googlecast._tcp.local.": None})  # type: ignore[dict-item]
    assert _fill(broken, dict(attrs)) == attrs
    dn.fill_missing_names(SimpleNamespace(), [dict(attrs)])  # type: ignore[arg-type]


def test_which_device_is_in_the_hand() -> None:
    def group(name: str | None, agent: str = "", **extra: Any) -> str:
        facts = {"record_kind": None, "private": False, **extra}
        return device_group(name, user_agent=agent, **facts)

    assert group("iPhone", "(iPhone; CPU") == "likely"
    assert group("Mamas iPad", "(iPhone; CPU") == "carried"
    assert group("Galaxy-S24", "(Linux; Android 16)") == "likely"
    assert group("iPhone Apple Watch", "(iPhone; CPU") == "other"
    assert group(None, private=True) == "carried"
    assert group(None) == "other"
    assert group("Speicher", record_kind="phone") == "carried"
    assert group("iPhone", "(iPhone; CPU", record_kind="speaker") == "other"


# --- the same names where rows are built by hand (TODO "Namen in ...") ------------

CAST_IP = "192.0.2.9"


def _cast_hass() -> Any:
    hass = _hass(_cast("Küche", "Nest", bytes([192, 0, 2, 9])))
    hass.config_entries = SimpleNamespace(
        async_get_entry=lambda _i: None, async_loaded_entries=lambda _d: []
    )
    return hass


def test_names_by_ip_reads_once_and_never_raises() -> None:
    assert dn.names_by_ip(_cast_hass()) == {
        CAST_IP: "Küche",
        "192.0.2.5": "Home Assistant",
    }
    assert dn.names_by_ip(SimpleNamespace()) == {}  # type: ignore[arg-type]
    broken = _hass({"_googlecast._tcp.local.": None})  # type: ignore[dict-item]
    assert dn.names_by_ip(broken) == {}


def test_client_stability_names_a_device_without_host_name() -> None:
    from custom_components.openwrt_router import client_views

    cs = SimpleNamespace(hass=SimpleNamespace(data={}))
    by_ip = {CAST_IP: "Küche"}
    silent = SimpleNamespace(mac=MAC, hostname=None, ip=CAST_IP)
    named = SimpleNamespace(mac=MAC, hostname="lampe", ip=CAST_IP)
    assert client_views._device_name(cs, silent, by_ip) == "Küche"
    assert client_views._device_name(cs, named, by_ip) == "lampe"
    assert client_views._device_name(cs, silent, {}) is None


def test_router_choice_names_a_device_without_host_name() -> None:
    from custom_components.openwrt_router import fleet

    mac = MAC.upper()
    captured: dict[str, Any] = {}

    def choice(_views: Any, *, names: dict[str, str]) -> dict[str, Any]:
        captured.update(names)
        return {}

    with (
        patch.object(fleet, "_choice_views", return_value=([], {mac: "Maker"}, {})),
        patch.object(fleet, "fleet_client_names", return_value={mac: (None, CAST_IP)}),
        patch.object(fleet, "router_choice", choice),
    ):
        fleet.router_choice_output(_cast_hass())
        assert captured == {mac: "Küche"}
        captured.clear()
        fleet.router_choice_output(SimpleNamespace(data={}))
        assert captured == {mac: "Maker"}


def test_security_center_names_an_address_but_not_our_own() -> None:
    from custom_components.openwrt_router.security_center import SecurityCenter

    center = SimpleNamespace(hass=_cast_hass(), _entries={}, settings={})
    center._own_router = lambda _ip: None
    center._ip_role = lambda ip: SecurityCenter._ip_role(center, ip)
    center._told_name = lambda ip: SecurityCenter._told_name(center, ip)
    assert SecurityCenter._ip_name(center, CAST_IP) == "Küche"
    assert SecurityCenter._ip_name(center, "192.0.2.5") is None  # role says it
    assert SecurityCenter._ip_name(center, "192.0.2.77") is None


def test_security_center_device_list_shows_the_told_name_to_admins_only() -> None:
    from custom_components.openwrt_router.security_center import SecurityCenter

    state = SimpleNamespace(value="new")
    center = SimpleNamespace(
        trust=SimpleNamespace(state=lambda _mac, _now: state),
        _device_name=lambda _mac: None,
        _module_key=None,
    )
    row = {"mac": MAC, "ip": CAST_IP, "hostname": None}
    by_ip = {CAST_IP: "Küche"}
    admin = SecurityCenter._device_view(center, row, admin=True, now=0, by_ip=by_ip)
    assert (admin["hostname"], admin["name"]) == ("Küche", None)
    kept = {**row, "hostname": "lampe"}
    assert (
        SecurityCenter._device_view(center, kept, admin=True, now=0, by_ip=by_ip)[
            "hostname"
        ]
        == "lampe"
    )
    plain = SecurityCenter._device_view(center, row, admin=False, now=0, by_ip={})
    assert plain["hostname"] is None and plain["name"] is None


def test_router_and_switch_ports_name_home_assistant() -> None:
    from custom_components.openwrt_router import topology_mesh as tm

    hass = _cast_hass()
    ha = {"mac": MAC, "ip": "192.0.2.5", "name": None}
    known = {"mac": MAC, "ip": CAST_IP, "name": "lampe"}
    ap = {"mac": MAC, "ip": CAST_IP, "name": None, "is_router": True}
    ports = [
        {"connected_devices": [ha], "connected_device": MAC},
        {"connected_devices": [known], "connected_device": "lampe"},
        {"connected_devices": [ap], "connected_device": None},
    ]
    tm._apply_port_names(
        hass, [{"type": "router", "attributes": {"port_stats": ports}}]
    )
    assert ports[0]["connected_device"] == ha["name"] == "Home Assistant"
    assert known["name"] == "lampe" and ap["name"] is None

    names: dict[str, dict[str, str | None]] = {
        "a": {"name": None, "ip": "192.0.2.5"},
        "b": {"name": "lampe", "ip": CAST_IP},
        "c": {"name": None, "ip": None},
    }
    tm._name_by_address(hass, names)
    assert [names[k]["name"] for k in "abc"] == ["Home Assistant", "lampe", None]
