"""Internet pause per device: the runtime controller (plan 2026-12-27).

One :class:`PauseController` per gateway entry with the option on. It keeps
the wishes ("this device is paused") in a small store, sends them to the rpcd
plugin through ``api.async_internet_pause`` and renews them after a poll.
The rules live in :mod:`pause_model`; the entities only call
:meth:`PauseController.async_set` and read :meth:`PauseController.state`.

What holds in every case:

* **It fails open.** A pause ends on the router by itself after at most 30
  minutes. Home Assistant only renews while the wish stands, so a crash, a
  lost connection or a removed entry gives the internet back.
* **Never a guess.** "Paused" and "online" are shown only when the router
  confirmed them; anything else is "unknown".
* **A failed pause is no wish.** When the router does not confirm a pause, the
  wish is dropped and the person sees the error; the device cannot fall into
  a pause later without anyone asking.
* **Lifting always counts.** The wish goes first, then the router call. When
  that call fails, nothing renews the pause and every poll tries again.
* **Protected addresses** (Home Assistant, routers, switches) are checked on
  every call, not only when the device was chosen.

Off (the default) there is no controller, no store access and no router call.
:data:`PAUSE_RELEASED` is the delivery latch: while it is False the option
does nothing, whatever is stored.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .api import (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from .change_log import KIND_INTERNET, Change
from .const import (
    DATA_INTERNET_PAUSE,
    DOMAIN,
    OPTION_INTERNET_PAUSE_DEVICES,
    OPTION_INTERNET_PAUSE_ENABLED,
    OPTION_INTERNET_PAUSE_OWN_MACS,
)
from .discovery_model import build_known_fleet
from .heal_guard import TARGET_INTERNET, ManualAction, async_manual_action
from .pause_model import (
    PAUSE_SECONDS,
    PauseDevice,
    PauseReply,
    PauseState,
    device_state,
    is_pausable_mac,
    parse_devices,
    parse_reply,
    plan_sync,
    reply_error,
    wanted_macs,
)

_LOGGER = logging.getLogger(__name__)

# The delivery latch, as heal_engine.WRITE_PATH_RELEASED: a code constant, no
# option or user can flip it. Switched on only after the acceptance on a real
# gateway and with the user's explicit approval.
PAUSE_RELEASED: Final = False

PAUSE_STORE_VERSION: Final = 1
# While something is or should be paused, an answer older than this proves
# nothing (three of the longest poll intervals).
REPLY_MAX_AGE_S: Final = 900.0

_API_ERRORS = (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)


class PauseError(Exception):
    """The router did not confirm; ``reason`` is a fixed code."""

    def __init__(self, reason: str) -> None:
        """Keep the code; the text carries nothing else."""
        super().__init__(reason)
        self.reason = reason


def pause_released() -> bool:
    """The delivery latch, read at call time."""
    return PAUSE_RELEASED is True


def pause_installed(entry: Any) -> bool:
    """Set up on this gateway, also when a later version is locked again."""
    options = getattr(entry, "options", None) or {}
    return options.get(OPTION_INTERNET_PAUSE_ENABLED) is True


def pause_enabled(entry: Any) -> bool:
    """The gateway's option, only while the feature is released."""
    return pause_released() and pause_installed(entry)


def local_macs(net: Path = Path("/sys/class/net")) -> frozenset[str]:
    """The network cards of the computer Home Assistant runs on (blocking).

    Empty in a container without the host's network; then the address the
    gateway saw at the installation stands in (OPTION_INTERNET_PAUSE_OWN_MACS).
    """
    found: set[str] = set()
    try:
        for card in net.iterdir():
            try:
                text = (card / "address").read_text(encoding="ascii").strip()
            except (OSError, ValueError):
                continue
            if mac := is_pausable_mac(text):
                found.add(mac)
    except OSError:
        pass
    return frozenset(found)


def protected_macs(hass: HomeAssistant, own: frozenset[str]) -> frozenset[str]:
    """Addresses that may never be paused: Home Assistant itself (``own``) and
    every device of this integration."""
    fleet = build_known_fleet(hass.config_entries.async_entries(DOMAIN))
    return own | frozenset(fleet.macs)


async def async_own_macs(hass: HomeAssistant, entry: Any) -> frozenset[str]:
    """Home Assistant's own addresses: local ones and those the gateway saw."""
    stored = (getattr(entry, "options", None) or {}).get(OPTION_INTERNET_PAUSE_OWN_MACS)
    seen = {is_pausable_mac(v) for v in stored} if isinstance(stored, list) else set()
    local = await hass.async_add_executor_job(local_macs)
    return local | frozenset(mac for mac in seen if mac)


def _store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, PAUSE_STORE_VERSION, f"{DOMAIN}.internet_pause.{entry_id}")


async def async_forget_wishes(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the stored wishes (plugin or entry removed)."""
    await _store(hass, entry_id).async_remove()


class PauseController:
    """The pauses of one gateway."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        api: Any,
        devices: tuple[PauseDevice, ...],
        *,
        protected: Callable[[], frozenset[str]],
        store: Any = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        """Nothing is read or sent before :meth:`async_load`."""
        self.hass = hass
        self.entry_id = entry_id
        self.devices = {d.device_id: d for d in devices}
        self.last_error: str | None = None
        self._api = api
        self._protected = protected
        self._store = store or _store(hass, entry_id)
        self._now = now
        self._wishes: set[str] = set()
        self._reply: PauseReply | None = None
        self._reply_at = 0.0
        self._lock = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []

    # --- reading ----------------------------------------------------------

    def state(self, device_id: str) -> PauseState:
        """The confirmed state of a device."""
        device = self.devices.get(device_id)
        if device is None:
            return PauseState.UNKNOWN
        return device_state(device, device_id in self._wishes, self._current_reply())

    def wished(self, device_id: str) -> bool:
        """True while Home Assistant keeps the device paused."""
        return device_id in self._wishes

    def _current_reply(self) -> PauseReply | None:
        reply = self._reply
        if reply is None:
            return None
        if not self._wishes and not reply.paused:
            return reply  # nobody but this controller can start a pause
        return reply if self._now() - self._reply_at <= REPLY_MAX_AGE_S else None

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every change; returns the remover."""
        self._listeners.append(listener)

        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def _changed(self) -> None:
        for listener in list(self._listeners):
            listener()

    # --- store ------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the wishes back (after a restart the pauses go on)."""
        try:
            raw = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 - fail open: no wish
            _LOGGER.warning("Internet pause: store unreadable (%s)", type(err).__name__)
            raw = None
        stored = raw.get("paused") if isinstance(raw, dict) else None
        if isinstance(stored, list):
            self._wishes = {d for d in stored if isinstance(d, str)} & set(self.devices)

    async def _async_save(self) -> None:
        try:
            await self._store.async_save({"paused": sorted(self._wishes)})
        except Exception as err:  # noqa: BLE001 - the running wish still counts
            _LOGGER.warning("Internet pause: not saved (%s)", type(err).__name__)

    # --- router calls -----------------------------------------------------

    async def _async_call(self, method: str, **args: Any) -> PauseReply:
        """One plugin call; a good answer is remembered."""
        try:
            raw = await self._api.async_internet_pause(method, **args)
        except OpenWrtMethodNotFoundError as err:
            raise PauseError("not_installed") from err
        except _API_ERRORS as err:
            _LOGGER.debug("Internet pause %s failed: %s", method, err)
            raise PauseError("no_answer") from err
        if (error := reply_error(raw)) is not None:
            raise PauseError(error)
        reply = parse_reply(raw)
        if reply is None:
            raise PauseError("bad_answer")
        self._reply, self._reply_at = reply, self._now()
        return reply

    async def async_set(
        self, device_id: str, paused: bool, context: Context | None = None
    ) -> None:
        """Pause a device or give its internet back; audited with ``context``.

        Raises:
            PauseError: the router did not confirm it.
            HomeAssistantError: a repair of Self-Healing runs on the gateway
                (only when pausing; giving back is never refused).
        """
        device = self.devices.get(device_id)
        if device is None:
            raise PauseError("unknown_device")
        action = ManualAction.INTERNET_PAUSE if paused else ManualAction.INTERNET_RESUME
        async with (
            async_manual_action(
                self.hass, self.entry_id, action, TARGET_INTERNET, context
            ) as outcome,
            self._lock,
        ):
            outcome.note(self._change(device, on=not paused))
            try:
                if paused:
                    await self._async_pause(device)
                else:
                    await self._async_resume(device)
                self.last_error = None
            except PauseError as err:
                self.last_error = err.reason
                raise
            finally:
                self._changed()

    def _change(self, device: PauseDevice, *, on: bool) -> Change:
        """For the list of changes: the switch says whether internet is on."""
        from .pause_entities import unique_id

        return Change(
            kind=KIND_INTERNET,
            ref=unique_id(self.entry_id, device.device_id),
            name=device.name,
            before=device.device_id not in self._wishes,
            after=on,
        )

    async def _async_pause(self, device: PauseDevice) -> None:
        if set(device.macs) & self._protected():
            raise PauseError("protected")
        try:
            for mac in device.macs:
                reply = await self._async_call("pause", mac=mac, seconds=PAUSE_SECONDS)
            if not all(mac in reply.paused for mac in device.macs):
                raise PauseError("not_confirmed")
        except (PauseError, asyncio.CancelledError):
            # The router may have carried it out all the same. Not renewed, it
            # ends by itself; the next poll lifts it earlier.
            self._wishes.discard(device.device_id)
            self._reply = None
            await self._async_save()
            raise
        self._wishes.add(device.device_id)
        await self._async_save()

    async def _async_resume(self, device: PauseDevice) -> None:
        self._wishes.discard(device.device_id)
        await self._async_save()
        try:
            for mac in device.macs:
                reply = await self._async_call("resume", mac=mac)
        except PauseError:
            self._reply = None
            raise
        if any(mac in reply.paused for mac in device.macs):
            raise PauseError("not_confirmed")

    async def async_clear(self, context: Context | None = None) -> None:
        """Lift everything at once ("Alle Pausen aufheben")."""
        async with (
            async_manual_action(
                self.hass,
                self.entry_id,
                ManualAction.INTERNET_RESUME,
                TARGET_INTERNET,
                context,
            ) as outcome,
            self._lock,
        ):
            for device_id in sorted(self._wishes & set(self.devices)):
                outcome.note(self._change(self.devices[device_id], on=True))
            self._wishes.clear()
            await self._async_save()
            try:
                await self._async_call("clear")
                self.last_error = None
            except PauseError as err:
                self._reply = None
                self.last_error = err.reason
                raise
            finally:
                self._changed()

    async def async_sync(self) -> None:
        """After a poll: renew, repair and lift; never raises.

        With no wish and nothing left on the router there is no call.
        """
        async with self._lock:
            reply = self._reply
            if reply is not None and not self._wishes and not reply.paused:
                return
            try:
                reply = await self._async_call("status")
                plan = plan_sync(
                    wanted_macs(self.devices.values(), self._wishes, self._protected()),
                    reply,
                )
                for mac in plan.resume:
                    await self._async_call("resume", mac=mac)
                for mac in plan.pause:
                    await self._async_call("pause", mac=mac, seconds=PAUSE_SECONDS)
                self.last_error = None
            except PauseError as err:
                if self.last_error != err.reason:
                    _LOGGER.warning(
                        "Internet pause: router not in line (%s)", err.reason
                    )
                self.last_error = err.reason
            finally:
                self._changed()


# --- wiring (called by the switch platform) ---------------------------------


def async_get_pause_controller(
    hass: HomeAssistant, entry_id: str
) -> PauseController | None:
    """The controller of a gateway, None while the feature is off."""
    return hass.data.get(DATA_INTERNET_PAUSE, {}).get(entry_id)


async def async_setup_pause(hass: HomeAssistant, entry: Any) -> PauseController | None:
    """Start the controller of a gateway entry when its option is on."""
    if not pause_enabled(entry):
        return None
    coordinator = entry.runtime_data.coordinator
    own = await async_own_macs(hass, entry)
    controller = PauseController(
        hass,
        entry.entry_id,
        coordinator.api,
        parse_devices(entry.options.get(OPTION_INTERNET_PAUSE_DEVICES)),
        protected=lambda: protected_macs(hass, own),
    )
    await controller.async_load()
    hass.data.setdefault(DATA_INTERNET_PAUSE, {})[entry.entry_id] = controller
    task: asyncio.Task[None] | None = None

    @callback
    def polled() -> None:
        nonlocal task
        if not coordinator.last_update_success or (task and not task.done()):
            return
        task = hass.async_create_background_task(
            controller.async_sync(), f"{DOMAIN} internet pause {entry.entry_id}"
        )

    entry.async_on_unload(coordinator.async_add_listener(polled))

    @callback
    def release() -> None:
        if task is not None:
            task.cancel()
        hass.data.get(DATA_INTERNET_PAUSE, {}).pop(entry.entry_id, None)

    entry.async_on_unload(release)
    polled()
    return controller
