"""Port forwards as switches (docs/remote-access.md, option ``port_switches``).

Off by default. Switched on, the internet router's firewall settings are read
every ten minutes, and each existing port forward gets a switch. A press reads
the settings again, finds the entry by what it is, changes only its
``enabled`` and checks the result. New ones, changes and removals: port_edit.py.

With every reading Home Assistant opens a TCP connection to the devices behind
the forwards and closes it again. A service that answered before and is silent
twice in a row is a problem; one that never answered is not known.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any, Final

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval

from .api import OpenWrtResponseError
from .change_log import KIND_PORT, Change
from .const import DOMAIN, OPTION_PORT_SWITCHES
from .heal_guard import ManualAction, async_manual_action
from .port_openings import switchable
from .port_openings_views import async_forget_openings
from .remote_model import (
    NO_ANSWER,
    OFF,
    PROBLEM,
    RUNNING,
    ServiceState,
    combine,
)

_LOGGER = logging.getLogger(__name__)

READ_EVERY: Final = timedelta(minutes=10)
READ_TIMEOUT_S: Final = 40
PROBE_TIMEOUT_S: Final = 3.0
FAILS_FOR_PROBLEM: Final = 2
TARGET_FIREWALL: Final = "firewall"
_DATA_KEY: Final = f"{DOMAIN}_port_switches"


class PortRuleGoneError(OpenWrtResponseError):
    """The port forward is no longer on the router as it was."""


def firewall_on_trial(hass: HomeAssistant, entry_id: str) -> bool:
    """A change of the firewall (fw_engine.py) is tried out on this router.

    Its way back fails when somebody else writes the file meanwhile. The
    commands over SSH look for themselves; over ubus nobody can.
    """
    run = getattr(hass.data.get(f"{DOMAIN}_firewall"), "run", None)
    return getattr(run, "state", None) == "running" and any(
        r.entry_id == entry_id for r in run.routers
    )


def ports_allowed_signal(entry_id: str) -> str:
    """Sent when the panel switched the option on for a running router."""
    return f"{_DATA_KEY}_allowed_{entry_id}"


def ports_enabled(options: Any) -> bool:
    """Whether an administrator wants the switches for this router."""
    return (options or {}).get(OPTION_PORT_SWITCHES) is True


async def _answers(address: str, port: int) -> bool:
    """Whether something accepts a TCP connection there."""
    try:
        async with asyncio.timeout(PROBE_TIMEOUT_S):
            _, writer = await asyncio.open_connection(address, port)
    except (TimeoutError, OSError):
        return False
    writer.close()
    with contextlib.suppress(Exception):
        async with asyncio.timeout(PROBE_TIMEOUT_S):
            await writer.wait_closed()
    return True


class PortController:
    """The port forwards of one router."""

    def __init__(self, hass: HomeAssistant, entry_id: str, api: Any) -> None:
        """No router call yet."""
        self.hass = hass
        self.entry_id = entry_id
        self._api = api
        self.rows: dict[str, dict[str, Any]] = {}
        self.readable = False
        # At least one good reading: only then an entry can count as gone.
        self.known = False
        self._fails: dict[str, int] = {}  # key -> silent checks since an answer
        self._listeners: list[Callable[[], None]] = []
        self._lock = asyncio.Lock()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every reading."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _notify(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    async def _read(self) -> None:
        """Rows from the router; raises when it does not give them."""
        try:
            async with asyncio.timeout(READ_TIMEOUT_S):
                raw = await self._api.async_read_firewall()
        except BaseException:
            self.readable = False
            raise
        rows = switchable(raw["firewall"], raw["interfaces"])
        self.rows = {row["key"]: row for row in rows}
        self.readable = self.known = True

    async def async_refresh(self, *_: Any) -> None:
        """The regular reading; never raises."""
        async with self._lock:
            try:
                await self._read()
            except Exception as err:  # noqa: BLE001 - shown as "not available"
                _LOGGER.debug("Port forwards not read (%s)", type(err).__name__)
            else:
                await self._probe()
        self._notify()

    async def _probe(self) -> None:
        asked = {
            key: row["probe"]
            for key, row in self.rows.items()
            if row["enabled"] and row["probe"]
        }
        results = await asyncio.gather(*(_answers(*p) for p in asked.values()))
        for key in set(self._fails) - set(asked):
            del self._fails[key]
        for key, answered in zip(asked, results, strict=True):
            if answered:
                self._fails[key] = 0
            elif key in self._fails:
                self._fails[key] += 1

    def state(self, key: str) -> ServiceState:
        """State of one port forward."""
        row = self.rows.get(key)
        if row is None or not self.readable:
            return ServiceState(None)
        if not row["enabled"]:
            return ServiceState(OFF)
        if self._fails.get(key, 0) >= FAILS_FOR_PROBLEM:
            return ServiceState(PROBLEM, NO_ANSWER)
        return ServiceState(RUNNING)

    def overall(self) -> ServiceState:
        """All port forwards together."""
        return combine(self.state(key) for key in self.rows)

    def panel_rows(self) -> list[dict[str, Any]]:
        """What the panel needs to switch: name, state and the entity."""
        from .port_edit import edit_row
        from .remote_entities import open_until, port_uid, switch_entity_id

        return [
            {
                "key": key,
                "origin": row["kind"],
                "section": row["section"],
                "name": row["name"],
                "enabled": row["enabled"],
                **edit_row(row["section"], row["values"]),
                "silent": self.state(key).state == PROBLEM,
                "switch": switch_entity_id(self.hass, port_uid(self.entry_id, key)),
                "open_until": open_until(
                    self.hass, port_uid(self.entry_id, key), row["enabled"]
                ),
            }
            for key, row in self.rows.items()
        ]

    async def async_edit(self, work: Callable[[], Awaitable[int]]) -> int:
        """Run ``work``, which changes port forwards, and read them again."""
        try:
            async with self._lock:
                rc = await work()
                with contextlib.suppress(Exception):
                    await self._read()
                return rc
        finally:
            async_forget_openings(self.hass, self.entry_id)
            self._notify()

    async def async_set(self, key: str, enabled: bool, context: Context | None) -> None:
        """Turn one port forward on or off and check it on the router."""
        if firewall_on_trial(self.hass, self.entry_id):
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="firewall_trial"
            )
        from .remote_entities import port_uid

        action = ManualAction.PORT_OPEN if enabled else ManualAction.PORT_CLOSE
        try:
            async with (
                async_manual_action(
                    self.hass, self.entry_id, action, TARGET_FIREWALL, context
                ) as outcome,
                self._lock,
            ):
                await self._read()
                row = self._row(key)
                outcome.note(
                    Change(
                        kind=KIND_PORT,
                        ref=port_uid(self.entry_id, key),
                        name=row["name"],
                        before=row["enabled"],
                        after=enabled,
                    )
                )
                if row["enabled"] is not enabled:
                    await self._api.async_set_firewall_enabled(row["section"], enabled)
                    await self._read()
                    if self._row(key)["enabled"] is not enabled:
                        raise OpenWrtResponseError("the router kept the old value")
        finally:
            async_forget_openings(self.hass, self.entry_id)
            self._notify()

    def _row(self, key: str) -> dict[str, Any]:
        if (row := self.rows.get(key)) is None:
            raise PortRuleGoneError("port forward not found")
        return row


def async_get_ports(hass: HomeAssistant, entry_id: str) -> PortController | None:
    """The running controller of a router."""
    return hass.data.get(_DATA_KEY, {}).get(entry_id)


@callback
def async_setup_ports(hass: HomeAssistant, entry: Any) -> PortController | None:
    """Start the readings of a router whose option is on; no waiting."""
    if not ports_enabled(entry.options):
        return None
    if (running := async_get_ports(hass, entry.entry_id)) is not None:
        return running
    controller = PortController(hass, entry.entry_id, entry.runtime_data.api)
    hass.data.setdefault(_DATA_KEY, {})[entry.entry_id] = controller
    entry.async_on_unload(
        async_track_time_interval(hass, controller.async_refresh, READ_EVERY)
    )

    @callback
    def _gone() -> None:
        hass.data.get(_DATA_KEY, {}).pop(entry.entry_id, None)

    entry.async_on_unload(_gone)
    entry.async_create_background_task(
        hass, controller.async_refresh(), f"{DOMAIN} port forwards"
    )
    return controller
