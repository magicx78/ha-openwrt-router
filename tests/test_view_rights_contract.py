"""Rights of every panel address (contract, section 3 of the status audit).

Every HTTP view of the integration is called as a normal user, with the panel
opened to all users (the widest setting there is). A method that changes
something must answer 401 or 403. The few that a normal user may call are
listed in ``OPEN_WRITES`` with the reason; a new one has to be added there on
purpose. Switching the view ("Einfach"/"Experte") is no request at all and
cannot change rights.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.exceptions import Unauthorized

import custom_components.openwrt_router as package
from custom_components.openwrt_router.topology_panel import (
    _PANEL_ACCESS_KEY,
    KEY_HASS_USER,
)

WRITES = ("post", "put", "delete", "patch")

# POST addresses a normal user may call, why, and what a normal user gets
# while the panel is *not* shared with all users.
OPEN_WRITES: dict[str, tuple[str, int]] = {
    "internet_help.OpenWrtInternetHelpView": (
        "'Mein Internet geht nicht' only reads; every reader of the panel may ask",
        403,
    ),
    "guest_wifi.OpenWrtGuestWifiShowView": (
        "shows the guest password only of a network an administrator released for all",
        403,
    ),
    "pause_views.OpenWrtInternetPauseSwitchView": (
        "switches only devices an administrator chose, and only with his 'all users'",
        403,
    ),
    "traffic_views.TrafficCollectorIngestView": (
        "the collector's own non-admin user and token; 503 while the module is off",
        503,
    ),
}


def _views() -> list[type[HomeAssistantView]]:
    found: dict[str, type[HomeAssistantView]] = {}
    for info in pkgutil.iter_modules(package.__path__):
        try:
            module = importlib.import_module(f"{package.__name__}.{info.name}")
        except ImportError:
            continue  # needs a newer Home Assistant (llm_api); it has no view
        for _name, cls in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(cls, HomeAssistantView)
                and cls.__module__ == module.__name__
                and isinstance(getattr(cls, "url", None), str)
            ):
                found[f"{cls.__module__}.{cls.__name__}"] = cls
    return [found[key] for key in sorted(found)]


class _Request(dict):
    def __init__(self, hass: Any, *, admin: bool) -> None:
        super().__init__()
        self.app = {KEY_HASS: hass}
        self[KEY_HASS_USER] = SimpleNamespace(
            is_admin=admin, id="u1", name="Test", is_owner=False
        )
        self.query: dict[str, str] = {}
        self.match_info: dict[str, str] = {}
        self.remote = "192.0.2.77"
        self.headers: dict[str, str] = {}
        self.json = AsyncMock(return_value={})
        self.text = AsyncMock(return_value="{}")
        self.read = AsyncMock(return_value=b"{}")


def _hass(shared: bool = True) -> MagicMock:
    hass = MagicMock()
    # shared: the panel is open to every user, the widest setting there is
    hass.data = {_PANEL_ACCESS_KEY: {"e1": shared}}
    return hass


def _make(cls: type[HomeAssistantView]) -> HomeAssistantView:
    params = [
        p
        for p in inspect.signature(cls.__init__).parameters.values()
        if p.name != "self"
        and p.default is p.empty
        and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
    ]
    return cls(*(MagicMock() for _ in params))


async def _call(
    view: HomeAssistantView, method: str, *, shared: bool = True
) -> int | str:
    handler = getattr(view, method)
    names = [p for p in inspect.signature(handler).parameters if p != "request"]
    try:
        response = await handler(
            _Request(_hass(shared), admin=False), **dict.fromkeys(names, "x")
        )
    except Unauthorized:
        return 403
    except web.HTTPException as err:
        return err.status
    return getattr(response, "status", "no response")


def _cases() -> list[tuple[str, str]]:
    return [
        (f"{cls.__module__.rsplit('.', 1)[-1]}.{cls.__name__}", method)
        for cls in _views()
        for method in WRITES
        if callable(getattr(cls, method, None))
    ]


def test_the_views_are_found() -> None:
    assert len(_views()) > 90
    assert len(_cases()) > 60


@pytest.mark.parametrize(("name", "method"), _cases())
async def test_a_normal_user_cannot_change_anything(name: str, method: str) -> None:
    cls = next(c for c in _views() if name.endswith(f".{c.__name__}"))
    if name in OPEN_WRITES:
        reason, closed = OPEN_WRITES[name]
        status = await _call(_make(cls), method, shared=False)
        assert status == closed, f"{name} ({reason}) answered {status}"
        return
    status = await _call(_make(cls), method)
    assert status in (401, 403), f"{name}.{method} answered {status} to a normal user"


def test_every_open_write_still_exists() -> None:
    names = {name for name, _method in _cases()}
    assert set(OPEN_WRITES) <= names


# GET addresses that answer a normal user although the panel is not shared.
OPEN_READS: dict[str, str] = {}


def _reads() -> list[str]:
    return [
        f"{cls.__module__.rsplit('.', 1)[-1]}.{cls.__name__}"
        for cls in _views()
        if callable(getattr(cls, "get", None))
    ]


@pytest.mark.parametrize("name", _reads())
async def test_without_the_shared_panel_a_normal_user_reads_nothing(name: str) -> None:
    cls = next(c for c in _views() if name.endswith(f".{c.__name__}"))
    status = await _call(_make(cls), "get", shared=False)
    if name in OPEN_READS:
        assert status not in (401, 403), OPEN_READS[name]
        return
    assert status in (401, 403), f"{name}.get answered {status} to a normal user"
