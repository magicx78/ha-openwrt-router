"""Device records: rules, store, names in the snapshot, list and routes.

MACs are locally administered or from the documentation range, names invented.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from core_testkit import ADMIN_ID, USER_ID
from core_testkit import make_hass as core_make_hass
from homeassistant.helpers.http import KEY_HASS
from test_traffic_views import _auth_middleware, users

from custom_components.openwrt_router import device_records as dr
from custom_components.openwrt_router import device_views as dv
from custom_components.openwrt_router import topology_mesh as tm
from custom_components.openwrt_router import weekly_views
from custom_components.openwrt_router.const import (
    DATA_DEVICE_RECORDS,
    DATA_SECURITY_CENTER,
)
from custom_components.openwrt_router.security_center import SecurityCenter
from custom_components.openwrt_router.security_trust import TrustBook
from custom_components.openwrt_router.topology_panel import _PANEL_ACCESS_KEY

PHONE = "02:00:00:00:00:01"
PC = "00:00:5e:00:53:02"
OLD = "00:00:5e:00:53:03"
ROUTER = "00:00:5e:00:53:fe"


def fake_hass(**data: Any) -> Any:
    return SimpleNamespace(data=dict(data))


async def make_records(hass: Any, stored: Any = None) -> dr.DeviceRecords:
    store = SimpleNamespace(
        async_load=AsyncMock(return_value=stored), async_save=AsyncMock()
    )
    records = dr.DeviceRecords(hass, store=store, now=lambda: 1000.4)
    await records.async_load()
    hass.data[DATA_DEVICE_RECORDS] = records
    return records


def with_center(hass: Any, *named: tuple[str, str]) -> TrustBook:
    center = object.__new__(SecurityCenter)
    center.trust = TrustBook()
    for mac, name in named:
        center.trust.confirm(mac, 1.0, name=name)
    hass.data[DATA_SECURITY_CENTER] = center
    return center.trust


# --- rules --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("02-00-00-00-00-AB", "02:00:00:00:00:ab"),
        ("0200.0000.00ab", "02:00:00:00:00:ab"),
        ("ff:ff:ff:ff:ff:ff", None),
        ("01:00:5e:00:00:01", None),
        ("00:00:00:00:00:00", None),
        ("02:00", None),
        (None, None),
    ],
)
def test_the_key_is_the_address_of_one_device(raw: Any, key: str | None) -> None:
    assert dr.mac_key(raw) == key


@pytest.mark.parametrize(
    ("field", "value", "clean"),
    [
        ("name", "  Handy Test  ", "Handy Test"),
        ("name", "   ", None),
        ("name", "👩‍💻 Laptop", "👩‍💻 Laptop"),
        ("note", "Zeile 1\r\nZeile 2", "Zeile 1\nZeile 2"),
        ("kind", "", None),
        ("kind", "tv", "tv"),
    ],
)
def test_values_are_cleaned(field: str, value: str, clean: str | None) -> None:
    assert dr.clean_field(field, value) == clean


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("name", "x" * 65, "too_long"),
        ("note", "x" * 501, "too_long"),
        ("name", "zwei\nZeilen", "invalid"),
        ("name", "gedreht\u202etxt", "invalid"),
        ("note", "\x00", "invalid"),
        ("name", 5, "invalid"),
        ("kind", "spaceship", "invalid"),
        ("kind", ["tv"], "invalid"),
    ],
)
def test_bad_values_are_refused(field: str, value: Any, reason: str) -> None:
    with pytest.raises(dr.RecordError) as err:
        dr.clean_field(field, value)
    assert (err.value.field, err.value.reason) == (field, reason)


# --- store --------------------------------------------------------------------


async def test_a_change_keeps_the_other_fields_and_is_written() -> None:
    records = await make_records(fake_hass())
    await records.async_update(PHONE.upper(), {"name": "Handy", "owner": "Test"})
    await records.async_update(PHONE, {"note": "Ersatzgerät"})
    assert records.get(PHONE) == dr.DeviceRecord(
        "Handy", None, "Test", "Ersatzgerät", 1000
    )
    written = records._store.async_save.await_args.args[0]
    again = await make_records(fake_hass(), written)
    assert again.get(PHONE) == records.get(PHONE)


async def test_a_refused_change_changes_nothing() -> None:
    records = await make_records(fake_hass())
    with pytest.raises(dr.RecordError):
        await records.async_update(PHONE, {"name": "ok", "note": "x" * 501})
    assert records.get(PHONE) is None
    records._store.async_save.assert_not_awaited()


async def test_an_emptied_record_is_gone() -> None:
    records = await make_records(fake_hass())
    await records.async_update(PHONE, {"name": "Handy"})
    await records.async_update(PHONE, {"name": ""})
    assert len(records) == 0 and records.macs() == []


async def test_the_number_of_records_is_bounded(monkeypatch) -> None:
    monkeypatch.setattr(dr, "MAX_RECORDS", 1)
    records = await make_records(fake_hass())
    await records.async_update(PHONE, {"name": "a"})
    await records.async_update(PHONE, {"name": "b"})
    with pytest.raises(dr.RecordError, match="too_many"):
        await records.async_update(PC, {"name": "c"})


async def test_a_damaged_store_costs_only_the_damaged_part() -> None:
    records = await make_records(
        fake_hass(),
        {"records": {PHONE: {"name": "Handy", "kind": 7}, "x": {}, PC: "?"}},
    )
    assert records.get(PHONE) == dr.DeviceRecord("Handy")
    assert len(records) == 1


async def test_an_unread_store_is_never_used() -> None:
    hass = fake_hass()
    hass.data[DATA_DEVICE_RECORDS] = dr.DeviceRecords(hass, store=MagicMock())
    assert dr.async_get_device_records(hass) is None
    assert dr.async_get_device_records(SimpleNamespace()) is None


# --- together with the Security Center ------------------------------------------


async def test_a_name_from_the_security_center_counts_until_there_is_a_record() -> None:
    hass = fake_hass()
    with_center(hass, (PHONE, "Aus dem Center"))
    records = await make_records(hass)
    assert records.name_of(PHONE) == "Aus dem Center"
    # a note alone keeps the name ...
    await records.async_update(PHONE, {"note": "n"})
    assert records.name_of(PHONE) == "Aus dem Center"
    # ... and a cleared name does not come back
    await records.async_update(PHONE, {"name": None, "note": None})
    assert records.get(PHONE) is None
    assert records.macs() == []


async def test_the_security_center_shows_and_stores_the_same_name() -> None:
    hass = fake_hass()
    with_center(hass, (PHONE, "Alt"))
    center = hass.data[DATA_SECURITY_CENTER]
    center.hass = hass
    assert center._device_name(PHONE) == "Alt"  # no records yet
    records = await make_records(hass)
    await records.async_update(PHONE, {"name": "Neu"})
    assert center._device_name(PHONE) == "Neu"
    await center._async_store_name(PHONE, "Vom Center")
    assert records.name_of(PHONE) == "Vom Center"


# --- names in the snapshot --------------------------------------------------------


def node(mac: str, **attrs: Any) -> dict[str, Any]:
    return {"type": "client", "attributes": {"mac": mac, **attrs}}


async def test_the_name_reaches_clients_and_ports_but_no_router() -> None:
    hass = fake_hass()
    records = await make_records(hass)
    await records.async_update(PC, {"name": "PC Test"})
    await records.async_update(ROUTER, {"name": "Falsch"})
    client = node(PC.upper(), hostname="pc-1")
    tm._apply_ha_names(hass, [client], [])
    assert client["attributes"]["ha_name"] == "PC Test"
    assert client["attributes"]["ha_name_source"] == "record"
    assert client["attributes"]["hostname"] == "pc-1"

    wired = {"mac": PC, "name": None}
    port = {"connected_devices": [wired], "connected_device": PC}
    trunk = {
        "connected_devices": [{"mac": ROUTER, "name": "ap-1", "is_router": True}],
        "connected_device": "ap-1",
    }
    router = {"type": "router", "attributes": {"port_stats": [port, trunk]}}
    tm._apply_port_names(hass, [router])
    assert wired["name"] == port["connected_device"] == "PC Test"
    assert port["primary_device"]["name"] == "PC Test"
    assert trunk["connected_device"] == "ap-1"


async def test_owner_and_note_only_for_administrators() -> None:
    hass = fake_hass()
    records = await make_records(hass)
    await records.async_update(
        PHONE, {"name": "Handy", "kind": "phone", "owner": "Test", "note": "geheim"}
    )
    seen = dr.annotate_snapshot(hass, {"nodes": [node(PHONE)]}, admin=False)
    assert seen["nodes"][0]["attributes"]["record"] == {
        "name": "Handy",
        "kind": "phone",
    }
    seen = dr.annotate_snapshot(hass, {"nodes": [node(PHONE)]}, admin=True)
    assert seen["nodes"][0]["attributes"]["record"]["note"] == "geheim"
    wired = {"mac": PHONE, "name": "Handy"}
    router = {
        "type": "router",
        "attributes": {"port_stats": [{"connected_devices": [wired]}]},
    }
    dr.annotate_snapshot(hass, {"nodes": [router]}, admin=True)
    assert wired["record"]["owner"] == "Test"  # else a form would clear it
    plain = {"nodes": [node(PC)]}
    assert dr.annotate_snapshot(fake_hass(), plain, admin=True) is plain


async def test_the_weekly_report_uses_the_name_of_today() -> None:
    hass = fake_hass()
    records = await make_records(hass)
    await records.async_update(PHONE, {"name": "Handy"})
    items = [{"mac": PHONE.upper(), "name": None}, {"mac": PC, "name": "pc"}]
    report = {"new_devices": {"count": 2, "items": items}}
    body = {"current": report, "reports": [report]}
    out = weekly_views._with_names(hass, body)
    assert [d["name"] for d in out["reports"][0]["new_devices"]["items"]] == [
        "Handy",
        "pc",
    ]
    assert items[0]["name"] is None  # the stored report is untouched


# --- the list -----------------------------------------------------------------------


def entry(**data: Any) -> Any:
    base = {
        "clients": [],
        "dhcp_leases": {},
        "arp_table": {},
        "port_fdb_map": {},
        "port_stats": [{"name": "lan1"}, {"name": "phy0-ap0", "jack": False}],
        "router_info": {"mac": ROUTER, "hostname": "gw"},
        "network_interfaces": [],
        "ap_interfaces": [],
        "sta_interfaces": [],
    }
    up = data.pop("up", True)
    return SimpleNamespace(
        entry_id="e1",
        title="Router Test",
        data={"host": "192.0.2.1"},
        options={},
        runtime_data=SimpleNamespace(
            coordinator=SimpleNamespace(
                data=SimpleNamespace(**{**base, **data}), last_update_success=up
            )
        ),
    )


def fleet() -> dict[str, Any]:
    return {
        "clients": [{"mac": PHONE.upper(), "hostname": "*", "random_mac": True}],
        "port_fdb_map": {
            PHONE: "phy0-ap0",
            PC: "lan1",
            ROUTER: "lan1",
            "02:00:00:00:00:09": "phy0-ap0",
        },
        "dhcp_leases": {
            PC.upper(): {"ip": "192.0.2.20", "hostname": "pc-1"},
            OLD: {"ip": "192.0.2.30", "hostname": "alt"},
        },
        "arp_table": {PHONE: "192.0.2.10", "02:00:00:00:00:77": "192.0.2.77"},
    }


def test_wifi_cable_and_absent_devices() -> None:
    found = dv.collect_devices([entry(**fleet())])
    assert set(found) == {PHONE, PC, OLD}
    assert found[PHONE] == {
        "random_mac": True,
        "link": "wifi",
        "router": "Router Test",
        "router_id": "e1",
        "ip": "192.0.2.10",
    }
    assert found[PC] == {
        "link": "cable",
        "router": "Router Test",
        "router_id": "e1",
        "hostname": "pc-1",
        "ip": "192.0.2.20",
    }
    assert "link" not in found[OLD]


def test_an_offline_router_proves_no_presence() -> None:
    found = dv.collect_devices([entry(up=False, **fleet())])
    assert all("link" not in device for device in found.values())


@pytest.fixture
async def client():
    hass = core_make_hass([entry(**fleet())])
    hass.is_stopping = False
    users(hass)
    await make_records(hass)
    app = web.Application(middlewares=[_auth_middleware(hass)])
    app[KEY_HASS] = hass
    for view in (dv.DeviceListView(), dv.DeviceRecordView()):
        view.register(hass, app, app.router)
    async with TestClient(TestServer(app)) as test_client:
        test_client.hass = hass
        yield test_client


ADMIN = {"X-Test-User": ADMIN_ID}
USER = {"X-Test-User": USER_ID}


async def test_routes(client) -> None:
    url = f"{dv.URL}/record"
    body = {"mac": PC, "name": "PC Test", "note": "n", "kind": "computer"}
    assert (await client.post(url, json=body, headers=USER)).status == 403
    assert (await client.get(dv.URL, headers=USER)).status == 403
    answer = await client.post(url, json=body, headers=ADMIN)
    assert answer.status == 200
    assert (await answer.json())["record"]["name"] == "PC Test"
    assert answer.headers["Cache-Control"] == "no-store"

    listed = await (await client.get(dv.URL, headers=ADMIN)).json()
    assert listed["can_edit"] is True and listed["total"] == 3
    first = listed["devices"][0]
    assert (first["mac"], first["ha_name"]) == (PC, "PC Test")
    assert first["record"]["note"] == "n"

    client.hass.data[_PANEL_ACCESS_KEY] = {"e1": True}
    listed = await (await client.get(dv.URL, headers=USER)).json()
    assert listed["can_edit"] is False
    assert listed["devices"][0]["record"] == {"name": "PC Test", "kind": "computer"}
    assert (await client.post(url, json=body, headers=USER)).status == 403


async def test_trust_state_for_administrators_while_the_center_is_on(client) -> None:
    def states(listed: dict) -> dict:
        return {d["mac"]: d.get("trust", "missing") for d in listed["devices"]}

    async def ask(headers: dict) -> dict:
        return states(await (await client.get(dv.URL, headers=headers)).json())

    assert set((await ask(ADMIN)).values()) == {None}  # no center
    with_center(client.hass, (PC, "PC"))
    center = client.hass.data[DATA_SECURITY_CENTER]
    center.settings = {"enabled": False}
    assert set((await ask(ADMIN)).values()) == {None}
    center.settings = {"enabled": True}
    got = await ask(ADMIN)
    assert got.pop(PC) == "known"
    assert set(got.values()) == {"unrecognized"}
    client.hass.data[_PANEL_ACCESS_KEY] = {"e1": True}
    assert set((await ask(USER)).values()) == {"missing"}


@pytest.mark.parametrize(
    ("body", "details"),
    [
        ({"name": "x"}, {"field": "mac", "reason": "missing"}),
        ({"mac": PC}, {"field": "body", "reason": "empty"}),
        ({"mac": "x", "name": "x"}, {"field": "mac", "reason": "invalid"}),
        ({"mac": PC, "name": "x" * 65}, {"field": "name", "reason": "too_long"}),
        ({"mac": PC, "colour": "x"}, {"field": "body", "reason": "unknown_key"}),
    ],
)
async def test_bad_requests(client, body: dict, details: dict) -> None:
    answer = await client.post(f"{dv.URL}/record", json=body, headers=ADMIN)
    assert answer.status == 400
    assert (await answer.json())["details"] == details


async def test_not_read_yet_is_a_503(client) -> None:
    client.hass.data.pop(DATA_DEVICE_RECORDS)
    assert (await client.get(dv.URL, headers=ADMIN)).status == 503
