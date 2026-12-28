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
