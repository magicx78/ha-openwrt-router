"""DataUpdateCoordinator for one managed SNMP switch.

``SwitchCoordinator.data`` is the switch snapshot of contract section 7.3
(``docs/plans/2026-11-30-managed-switch.md``), built by the pure
``switch_model.SwitchModel``. All SNMP traffic goes through
``snmp_api.SnmpSwitchClient``; this module opens no socket itself.

Schedule
--------
* First refresh: a static poll, then a counter poll.
* Every ``update_interval`` (option ``scan_interval``, default 30 s, clamped
  to 15-300 s): a counter poll.
* A static poll again when 10 minutes have passed since the last successful
  one, and at once (in the same refresh, after the counter poll) when the
  counter poll found a reboot (sysUpTime) or another set of interfaces than
  the last static poll (renumbering, module plugged in or out).
* While any listed port has only 32-bit octet counters the interval is
  capped at 30 s (logged once): the single-wrap rule of the model can only
  prove a rate for gaps below 34.36 s at 1 Gbit/s.

One poll at a time: a refresh that arrives while a poll runs does not start
a second one; it waits for the running poll and returns its result. Home
Assistant schedules the next refresh only after a refresh has finished, so an
overrunning poll delays the next one instead of piling up. A whole refresh is
bounded by ``POLL_DEADLINE_S``.

Failures
--------
``SnmpTimeoutError`` (no answer: switch down, SNMP off or wrong community -
SNMP v2c cannot tell them apart), any other ``SnmpError`` and the deadline
become ``UpdateFailed``. Its text names host and port and never contains the
community: it is built from our own words plus the client's message (which
never quotes the community, see ``snmp_api``), the community is masked once
more, and the exception is raised outside the ``except`` block, so it carries
no ``__cause__``/``__context__``. Before raising, ``data`` is replaced by a
snapshot with ``reachable: False`` (Home Assistant keeps ``data`` on failure;
the topology reads ``reachable`` from it). Values stay, rates show ``None``.

After a failure the model keeps its counter baseline. The next successful
counter poll is judged by the model's normal rules: a 64-bit delta across the
gap is a true average (unless the window exceeds 900 s), a 32-bit delta only
when the gap is provably below one wrap, and a reboot during the gap is
caught by the sysUpTime check.

The runtime data of a switch entry will carry this coordinator under the
attribute ``switch_coordinator`` (``RUNTIME_ATTR``), never ``coordinator``,
so the routers' fleet loops skip switch entries (contract 7.5). Wiring it
into setup is package 3.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .snmp_api import SnmpError, SnmpSwitchClient, SnmpTimeoutError
from .switch_model import SwitchModel

_LOGGER = logging.getLogger(__name__)

RUNTIME_ATTR: Final = "switch_coordinator"

# Entry keys of contract 7.2 (package 3 moves them to const.py).
KEY_HOST: Final = "host"
KEY_PORT: Final = "port"
KEY_COMMUNITY: Final = "community"
KEY_SCAN_INTERVAL: Final = "scan_interval"

DEFAULT_PORT: Final = 161
DEFAULT_SCAN_INTERVAL_S: Final = 30
MIN_SCAN_INTERVAL_S: Final = 15
MAX_SCAN_INTERVAL_S: Final = 300
MAX_INTERVAL_32BIT_S: Final = 30
STATIC_INTERVAL_S: Final = 600.0
POLL_DEADLINE_S: Final = 45.0
_MASK: Final = "***"


def clamp_scan_interval(value: Any) -> int:
    """The option value as seconds in 15-300; anything unusable is 30."""
    if type(value) not in (int, float) or not math.isfinite(value):  # bool, str, NaN
        return DEFAULT_SCAN_INTERVAL_S
    return int(max(MIN_SCAN_INTERVAL_S, min(MAX_SCAN_INTERVAL_S, value)))


class SwitchCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls one managed switch over SNMP v2c (read-only)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry | None = None,
        *,
        host: str | None = None,
        port: int | None = None,
        community: str | None = None,
        scan_interval: Any = None,
        entry_id: str | None = None,
        timeout: float = 2.0,
        retries: int = 1,
        monotonic: Callable[[], float] = time.monotonic,
        utcnow: Callable[[], datetime] = dt_util.utcnow,
    ) -> None:
        """Build from a config entry, or from explicit values (tests).

        Explicit values win over the entry's ``data`` / ``options``.
        """
        data: Mapping[str, Any] = entry.data if entry is not None else {}
        options: Mapping[str, Any] = entry.options if entry is not None else {}
        host = host if host is not None else data.get(KEY_HOST)
        port = port if port is not None else data.get(KEY_PORT, DEFAULT_PORT)
        secret = community if community is not None else data.get(KEY_COMMUNITY)
        if scan_interval is None:
            scan_interval = options.get(KEY_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_S)
        if entry_id is None:
            entry_id = entry.entry_id if entry is not None else ""
        if not isinstance(host, str) or not isinstance(secret, str):
            raise TypeError("switch host and community must be strings")

        # Raises ValueError/TypeError for a bad host, port or community.
        self._client = SnmpSwitchClient(
            host, port, secret, timeout=timeout, retries=retries
        )
        self.__community = secret  # only used to mask error texts
        self._target = f"{host}:{port}"
        self._configured_s = clamp_scan_interval(scan_interval)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"openwrt_router switch {self._target}",
            update_interval=timedelta(seconds=self._configured_s),
        )
        self._model = SwitchModel(entry_id, host)
        self._monotonic = monotonic
        self._utcnow = utcnow
        self._next_static_at: float | None = None
        self._poll_lock = asyncio.Lock()
        self._last_error: str | None = None
        self._cap_logged = False

    def __repr__(self) -> str:
        return f"SwitchCoordinator({self._target})"

    # -- public --------------------------------------------------------------

    @property
    def client(self) -> SnmpSwitchClient:
        """The SNMP client (for the config flow's connection test)."""
        return self._client

    @property
    def configured_interval(self) -> int:
        """The interval the owner chose (s), before the 32-bit cap."""
        return self._configured_s

    # -- DataUpdateCoordinator -----------------------------------------------

    async def _async_update_data(self) -> dict[str, Any]:
        """One refresh. Never two polls at once (see module docstring)."""
        if self._poll_lock.locked():
            _LOGGER.debug("Switch %s: poll still running, joining it", self._target)
            async with self._poll_lock:
                pass
            error = self._last_error
        else:
            async with self._poll_lock:
                error = await self._async_poll_cycle()
        if error is not None:
            raise UpdateFailed(error)
        return self._model.snapshot()

    # -- internals -----------------------------------------------------------

    async def _async_poll_cycle(self) -> str | None:
        """Run the polls of one refresh; return an error text or None."""
        error: str | None = None
        try:
            async with asyncio.timeout(POLL_DEADLINE_S):
                if self._static_due():
                    await self._async_static_poll()
                outcome = await self._async_counter_poll()
                if outcome.reboot or outcome.interfaces_changed:
                    _LOGGER.debug(
                        "Switch %s: %s, static poll now",
                        self._target,
                        "restarted" if outcome.reboot else "interfaces changed",
                    )
                    await self._async_static_poll()
        except SnmpTimeoutError as err:
            error = (
                f"Switch {self._target} did not answer (switch down, SNMP off "
                f"or wrong community): {err}"
            )
        except SnmpError as err:
            error = f"Switch {self._target}: SNMP error {type(err).__name__}: {err}"
        except TimeoutError:
            error = (
                f"Switch {self._target}: poll took longer than {POLL_DEADLINE_S:g} s"
            )
        except Exception as err:  # noqa: BLE001 - never leak a library text
            error = f"Switch {self._target}: unexpected {type(err).__name__}"
        if error is not None:
            error = self._mask(error)
            self._model.mark_unreachable()
            self.data = self._model.snapshot()
            self._last_error = error
            return error
        self._last_error = None
        self._apply_interval_cap()
        return None

    def _static_due(self) -> bool:
        return self._next_static_at is None or self._monotonic() >= self._next_static_at

    async def _async_static_poll(self) -> None:
        result = await self._client.async_poll(static=True)
        now = self._monotonic()
        self._model.apply_static(result, mono=now, wall=self._utcnow())
        self._next_static_at = now + STATIC_INTERVAL_S

    async def _async_counter_poll(self) -> Any:
        result = await self._client.async_poll(static=False)
        return self._model.apply_counter(
            result, mono=self._monotonic(), wall=self._utcnow()
        )

    def _apply_interval_cap(self) -> None:
        ports = self._model.snapshot()["ports"]
        only_32 = any(port["counter_width"] == 32 for port in ports)
        seconds = self._configured_s
        if only_32 and seconds > MAX_INTERVAL_32BIT_S:
            seconds = MAX_INTERVAL_32BIT_S
            if not self._cap_logged:
                self._cap_logged = True
                _LOGGER.info(
                    "Switch %s has only 32-bit traffic counters: polling every "
                    "%d s instead of %d s so rates stay provable",
                    self._target,
                    seconds,
                    self._configured_s,
                )
        if self.update_interval != timedelta(seconds=seconds):
            self.update_interval = timedelta(seconds=seconds)

    def _mask(self, text: str) -> str:
        secret = self.__community
        return text.replace(secret, _MASK) if secret else text
